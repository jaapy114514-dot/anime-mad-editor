"""Group F.2 (v1.7.0-rc.1): Bounded-Memory 4K Chunked Decode/Render & OS-Kernel Peak RSS Telemetry.

Strictly opt-in (`--bounded-memory`, default OFF so legacy default path stays 100% untouched).
Eliminates full-clip RGB stack allocation in Stage 1 and Stage 2 for long 4K shots while preserving:
  - Long transitions (exact incoming seam + outgoing tail buffer)
  - Protected `keep_ranges` frames & incremental `_review_keep` discontinuity detection
  - Monotonic speed-ramp `source_indices` re-indexing
  - Exact output frame count & audio alignment
  - Real OS-kernel peak working-set RSS for BOTH Python and spawned child FFmpeg processes.
"""
from __future__ import annotations

import ctypes
from contextlib import ExitStack, closing
import os
from pathlib import Path
import subprocess as sp
import sys
import threading
import tempfile
from typing import Any, Iterator

import numpy as np

import effects
import gpu_shader
import optical_flow


# ---------- 1. Real OS-Kernel Peak RSS Telemetry (Python + Child FFmpeg PIDs) ----------

if sys.platform == "win32":
    class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", ctypes.c_uint32),
            ("PageFaultCount", ctypes.c_uint32),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    _kernel32 = ctypes.windll.kernel32
    _psapi = ctypes.windll.psapi
    _kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    _kernel32.OpenProcess.restype = ctypes.c_void_p
    _kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    _kernel32.CloseHandle.restype = ctypes.c_int
    _kernel32.GetCurrentProcess.argtypes = []
    _kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    _psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PROCESS_MEMORY_COUNTERS), ctypes.c_uint32]
    _psapi.GetProcessMemoryInfo.restype = ctypes.c_int


def get_process_rss_bytes(pid: int | None = None) -> tuple[int, int]:
    """Return (current_rss_bytes, peak_rss_bytes) from the OS kernel for current process or child PID."""
    if sys.platform == "win32":
        pmc = _PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(pmc)
        if pid is None or pid == os.getpid():
            h = _kernel32.GetCurrentProcess()
            if _psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                return int(pmc.WorkingSetSize), int(pmc.PeakWorkingSetSize)
            return 0, 0
        # PROCESS_QUERY_LIMITED_INFORMATION (0x1000) | PROCESS_VM_READ (0x0010)
        h = _kernel32.OpenProcess(0x1010, 0, int(pid))
        if not h:
            h = _kernel32.OpenProcess(0x1000, 0, int(pid))
        if not h:
            return 0, 0
        try:
            if _psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                return int(pmc.WorkingSetSize), int(pmc.PeakWorkingSetSize)
            return 0, 0
        finally:
            _kernel32.CloseHandle(h)
    if pid is not None and pid != os.getpid():
        try:
            fields = {}
            for line in Path(f"/proc/{pid}/status").read_text().splitlines():
                if line.startswith(("VmRSS:", "VmHWM:")):
                    fields[line.split(":")[0]] = int(line.split()[1]) * 1024
            return fields.get("VmRSS", 0), fields.get("VmHWM", 0)
        except OSError:
            return 0, 0  # unavailable, never report the parent as the encoder
    try:
        import resource
        r_self = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        mult = 1 if sys.platform == "darwin" else 1024
        return int(r_self * mult), int(r_self * mult)
    except Exception:
        return 0, 0


class MemoryTelemetry:
    """Thread-safe tracker for Python & child-FFmpeg peak RSS, decoded frames, cache stats & fallback reasons."""

    def __init__(self, bounded_memory: bool = False, max_decode_chunk_frames: int = 24):
        self._lock = threading.Lock()
        self.bounded_memory = bool(bounded_memory)
        self.max_decode_chunk_frames = max(1, int(max_decode_chunk_frames))
        cur, peak = get_process_rss_bytes()
        self.python_start_rss_bytes = cur
        self.python_peak_rss_bytes = cur
        self.python_process_os_peak_rss_bytes = peak
        self.child_ffmpeg_peak_rss_bytes = 0
        self.children_sampled = 0
        self.decoded_frames_total = 0
        self.encoded_frames_total = 0
        self.fallback_reasons: list[str] = []

    def sample_python(self):
        cur, peak = get_process_rss_bytes()
        with self._lock:
            if cur > self.python_peak_rss_bytes:
                self.python_peak_rss_bytes = cur
            if peak > self.python_process_os_peak_rss_bytes:
                self.python_process_os_peak_rss_bytes = peak

    def sample_child_pid(self, pid: int | None):
        if not pid:
            return
        cur, peak = get_process_rss_bytes(pid)
        val = max(cur, peak)
        with self._lock:
            if val > 0:
                self.children_sampled += 1
                if val > self.child_ffmpeg_peak_rss_bytes:
                    self.child_ffmpeg_peak_rss_bytes = val

    def add_decoded(self, n: int):
        with self._lock:
            self.decoded_frames_total += int(n)

    def add_encoded(self, n: int):
        with self._lock:
            self.encoded_frames_total += int(n)

    def add_fallback(self, reason: str):
        with self._lock:
            if reason not in self.fallback_reasons:
                self.fallback_reasons.append(str(reason))

    def to_dict(self, *, cache_hits: int = 0, cache_misses: int = 0) -> dict[str, Any]:
        self.sample_python()
        with self._lock:
            return {
                "schema": "memory_streaming_telemetry.v1",
                "bounded_memory": self.bounded_memory,
                "max_decode_chunk_frames": self.max_decode_chunk_frames,
                "python_start_rss_mb": round(self.python_start_rss_bytes / (1024 * 1024), 2),
                "python_run_peak_rss_mb": round(self.python_peak_rss_bytes / (1024 * 1024), 2),
                "python_process_os_peak_rss_mb": round(self.python_process_os_peak_rss_bytes / (1024 * 1024), 2),
                "child_ffmpeg_peak_rss_mb": round(self.child_ffmpeg_peak_rss_bytes / (1024 * 1024), 2),
                "children_sampled": self.children_sampled,
                "decoded_frames_total": self.decoded_frames_total,
                "encoded_frames_total": self.encoded_frames_total,
                "cache_hits": int(cache_hits),
                "cache_misses": int(cache_misses),
                "fallback_reasons": list(self.fallback_reasons),
            }


def iter_decoded_rgb_chunks(
    cmd: list[str],
    width: int,
    height: int,
    expect_n: int,
    chunk_frames: int = 16,
    *,
    tracker: MemoryTelemetry | None = None,
    pad_short: bool = False,
) -> Iterator[np.ndarray]:
    """Stream raw RGB24 frames from an FFmpeg Popen pipe in bounded chunks (<= chunk_frames in RAM)."""
    fb = width * height * 3
    c_n = max(1, int(chunk_frames))
    # Allocate the destination once per block. Limit concurrent buffers at UHD.
    c_n = min(c_n, max(1, (32 << 20) // fb))
    with tempfile.TemporaryFile() as err:
        proc = sp.Popen(cmd, stdout=sp.PIPE, stderr=err)
        got_total = 0
        last_frame = None
        try:
            with proc.stdout as stream:
                while got_total < expect_n:
                    want = min(c_n, expect_n - got_total)
                    arr = np.empty((want, height, width, 3), dtype=np.uint8)
                    buf = memoryview(arr).cast("B")
                    n = 0
                    while n < len(buf):
                        size = stream.readinto(buf[n:])
                        if not size:
                            break
                        n += size
                    del buf
                    if n % fb:
                        raise ValueError("Partial RGB frame in bounded decoder")
                    got = n // fb
                    if not got:
                        break
                    if tracker is not None:
                        tracker.sample_child_pid(proc.pid)
                        tracker.sample_python()
                        tracker.add_decoded(got)
                    got_total += got
                    if pad_short:
                        last_frame = arr[got - 1]
                    yield arr[:got]
                    del arr
        finally:
            if tracker is not None:
                tracker.sample_child_pid(proc.pid)
            proc.wait()
        if proc.returncode or (got_total < expect_n and (not pad_short or last_frame is None)):
            err.seek(0)
            raise ValueError(f"Bounded decode produced {got_total}/{expect_n} frames, rc={proc.returncode}: "
                             + err.read(240).decode("utf8", "replace"))

    if got_total < expect_n:
        rem = expect_n - got_total
        while rem > 0:
            k = min(c_n, rem)
            yield np.repeat(last_frame[None], k, axis=0)
            rem -= k


def _build_decode_cmd(
    ff: str, src: Path, start_s: float, n_frames: int, fps: float,
    width: int, height: int, meta: dict, use_hw_decode: bool,
) -> tuple[list[str], list[str]]:
    proxy = meta.get("proxy")
    if proxy:
        if not proxy["start"] <= start_s < proxy["end"] or start_s + (n_frames - 1) / fps >= proxy["end"]:
            raise ValueError("Clip falls outside the indexed proxy range")
        src, start_s = proxy["path"], start_s - proxy["start"]
        meta = {"is_hdr": False, "width": proxy["width"], "height": proxy["height"]}
        use_hw_decode = False
    dur_s = (n_frames + 3) / max(1.0, fps)
    vf = f"fps={fps:.6f}," + effects.build_scale_tonemap_vf(meta, width, height)
    hw_args: list[str] = []
    if use_hw_decode and max(meta.get("width", 0), meta.get("height", 0)) >= 640:
        hw = gpu_shader.detect_hw_pipeline(ff)
        hw_args = list(hw.get("hw_decode_args") or [])

    def _mk(extra_hw: list[str]) -> list[str]:
        if start_s > 1.2:
            pre = max(0.0, start_s - 0.6)
            fine = start_s - pre
            return [
                ff, "-nostdin", "-hide_banner", "-v", "error", "-protocol_whitelist", "file,pipe",
                *extra_hw, "-ss", f"{pre:.5f}", "-i", str(src.resolve()),
                "-ss", f"{fine:.5f}", "-t", f"{dur_s:.5f}",
                "-map", "0:V:0", "-an", "-sn", "-dn",
                "-vf", vf, "-frames:v", str(n_frames),
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
            ]
        return [
            ff, "-nostdin", "-hide_banner", "-v", "error", "-protocol_whitelist", "file,pipe",
            *extra_hw, "-i", str(src.resolve()),
            "-ss", f"{max(0.0, start_s):.5f}", "-t", f"{dur_s:.5f}",
            "-map", "0:V:0", "-an", "-sn", "-dn",
            "-vf", vf, "-frames:v", str(n_frames),
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ]

    return _mk(hw_args), _mk([])


def _build_clip_encoder_cmd(
    ff: str, tmp_out: Path, width: int, height: int, fps: float, crf: int, use_hw_encode: bool,
) -> tuple[list[str], list[str]]:
    hw = gpu_shader.detect_hw_pipeline(ff, disable_hw=not use_hw_encode)
    use_hw = bool(use_hw_encode and width >= 640 and height >= 360 and hw["hw_encode"] != "libx264")
    base = [
        ff, "-y", "-hide_banner", "-loglevel", "error", "-nostdin",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", f"{fps:.6f}", "-i", "-",
        "-vf", f"scale=in_range=full:out_range=tv:out_color_matrix=bt709,format={hw['hw_encode_pix_fmt'] if use_hw else 'yuv420p'},setsar=1",
        "-r", f"{fps:.6f}",
    ]
    tail = [
        "-g", str(max(24, int(round(fps * 2)))),
        "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709", "-color_range", "tv",
        "-movflags", "+faststart", str(tmp_out),
    ]
    hw_cmd = base + (list(hw["hw_encode_args"]) if use_hw else ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf)]) + tail
    cpu_cmd = [
        ff, "-y", "-hide_banner", "-loglevel", "error", "-nostdin",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", f"{fps:.6f}", "-i", "-",
        "-vf", "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,setsar=1",
        "-r", f"{fps:.6f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        *tail,
    ]
    return hw_cmd, cpu_cmd


def _compute_edge_clean_plan(small_frames: np.ndarray, threshold: float = 28.0) -> tuple[dict[int, int], int]:
    """Compute exact head/tail replacement index map matching effects.clean_clip_edges using tiny thumbnails."""
    n = len(small_frames)
    if n < 6:
        return {}, 0
    f32 = small_frames.astype(np.float32)
    diffs = np.mean(np.abs(np.diff(f32, axis=0)), axis=(1, 2, 3))
    interior = diffs[2:-2] if len(diffs) > 4 else diffs
    med = float(np.median(interior)) if len(interior) else 4.0
    cut_th = max(float(threshold), med * 3.8 + 14.0)
    if max(diffs[0], diffs[1], diffs[-1], diffs[-2]) <= cut_th:
        return {}, 0
    remap: dict[int, int] = {}
    trimmed = 0
    if diffs[0] > cut_th and diffs[1] < cut_th * 0.65:
        remap[0] = 1
        trimmed += 1
    elif len(diffs) >= 3 and diffs[1] > cut_th and diffs[2] < cut_th * 0.65:
        remap[0] = 2
        remap[1] = 2
        trimmed += 2
    if diffs[-1] > cut_th and diffs[-2] < cut_th * 0.65:
        remap[n - 1] = n - 2
        trimmed += 1
    elif len(diffs) >= 3 and diffs[-2] > cut_th and diffs[-3] < cut_th * 0.65:
        remap[n - 1] = n - 3
        remap[n - 2] = n - 3
        trimmed += 2
    return remap, trimmed


def _mapped_frames(chunks, indices):
    """Monotonic source selection, including holds. A partial decode fails closed."""
    pos = src = 0
    with closing(chunks):
        for block in chunks:
            for fr in block:
                while pos < len(indices) and indices[pos] == src:
                    yield fr
                    pos += 1
                src += 1
    if pos != len(indices):
        raise ValueError("Invalid or incomplete bounded source map")


def build_clip_bounded(
    ff: str,
    video_src: Path,
    clip: dict,
    width: int,
    height: int,
    fps: float,
    meta: dict,
    cpath: Path,
    crf: int,
    *,
    use_gpu: bool = True,
    lighting_fx: bool = False,
    chunk_frames: int = 16,
    tracker: MemoryTelemetry | None = None,
) -> tuple[int, bool]:
    """Stream-decode and atomically encode one clip with strictly bounded peak RAM.

    Returns (edge_flashes_cleaned, used_bounded_streaming).
    Synchronize layers by output index, keeping at most a chunk per decoder.
    """
    comp = clip.get("composite") or {"type":"single"}
    kind = comp.get("type", "single")
    layers = list(clip.get("composite_sources") or []) if kind != "single" else []
    required = {"split_2h":1, "split_2v":1, "split_3v":2, "mask_diag":1,
                "single":0, "mask_letterbox":0, "mask_circle":0}
    if kind not in required or len(layers) != required[kind]:
        raise ValueError("Invalid bounded composite layer count")
    take_f = max(1, int(clip["take_frames"]))
    out_f = max(1, int(clip["frames"]))
    rmp = clip.get("speed_ramp") or {}
    mode = str(rmp.get("mode", "constant_1x"))
    peak = float(rmp.get("peak", 1.0))
    cadence = str(rmp.get("cadence", "balanced"))
    protected = bool(clip.get("keep_ranges"))

    # Proxy decisions are approximate. Cache namespace is separate from full-size processing.
    edge_remap: dict[int, int] = {}
    edge_flashes = 0
    if not protected or (mode != "constant_1x" and peak > 1.0 and take_f > out_f):
        small_w, small_h = 96, 54
        small_frames = effects.decode_frames_rgb24(
            ff, video_src, float(clip["src_start"]), take_f, fps, small_w, small_h,
            dict(meta), use_hw_decode=False, pad_short=not protected,
        )
        if not protected:
            edge_remap, edge_flashes = _compute_edge_clean_plan(small_frames)
            if edge_remap:
                small_frames = small_frames.copy()
                for dst_i, src_i in edge_remap.items():
                    small_frames[dst_i] = small_frames[src_i]
        indices = effects.frame_indices(out_f, len(small_frames), mode, peak, small_frames, cadence=cadence)
        del small_frames
    else:
        indices = effects.frame_indices(out_f, take_f, mode, peak, None, cadence=cadence)

    # Apply edge remap into effective source index list (preserving monotonic chunk streaming!)
    eff_indices = [edge_remap.get(int(i), int(i)) for i in indices.tolist()]
    clip["source_indices"] = indices.tolist()

    extra_plans = []
    for layer in layers:
        count = max(1, int(layer.get("take_frames", out_f)))
        start = float(layer["src_start"])
        remap = {}
        if not layer.get("keep_ranges"):
            probe = effects.decode_frames_rgb24(ff, video_src, start, count, fps, 96, 54,
                                                dict(meta), use_hw_decode=False, pad_short=True)
            remap, flashes = _compute_edge_clean_plan(probe)
            edge_flashes += flashes
            del probe
        mapping = effects.frame_indices(out_f, count, "constant_1x", 1.).tolist()
        cmds = _build_decode_cmd(ff, video_src, start, count, fps, width, height, meta, use_gpu)
        extra_plans.append((cmds, count, [remap.get(i,i) for i in mapping], not layer.get("keep_ranges")))
    tmp_mp4 = cpath.with_suffix(".tmp.mp4")
    cpath.parent.mkdir(parents=True, exist_ok=True)
    hw_dec, cpu_dec = _build_decode_cmd(ff, video_src, float(clip["src_start"]), take_f, fps, width, height, meta, use_gpu)
    hw_enc, cpu_enc = _build_clip_encoder_cmd(ff, tmp_mp4, width, height, fps, crf, use_gpu)

    def _stream_encode(dec_cmd, enc_cmd, retry=False):
        enc_proc = sp.Popen(enc_cmd, stdin=sp.PIPE)
        lfx = clip.get("lighting_fx") or {}
        cursor = 0
        try:
            with ExitStack() as stack:
                def stream(cmd, count, mapping, pad):
                    chunks = iter_decoded_rgb_chunks(cmd, width, height, count, chunk_frames=chunk_frames,
                                                     tracker=tracker, pad_short=pad)
                    return stack.enter_context(closing(_mapped_frames(chunks, mapping)))
                readers = [stream(dec_cmd, take_f, eff_indices, not protected)]
                readers.extend(stream(cmds[int(retry)], count, mapping, pad)
                               for cmds, count, mapping, pad in extra_plans)
                for i in range(out_f):
                    frame = next(readers[0])
                    if kind != "single":
                        secondary = [next(r)[None] for r in readers[1:]]
                        frame = effects.apply_composite(frame[None], secondary, kind, comp.get("params"),
                                                        use_gpu=use_gpu and not retry, offset=i, span=out_f)[0]
                        del secondary
                    if lighting_fx and clip.get("revised", True):
                        frame = effects.apply_atmosphere_light(
                            frame[None], halation=float(lfx.get("halation", .18)),
                            vignette=float(lfx.get("vignette", .08)), warmth=float(lfx.get("warmth", .15)),
                            use_gpu=use_gpu and not retry)[0]
                    enc_proc.stdin.write(memoryview(frame).cast("B"))
                    del frame
                    cursor += 1
                    if tracker is not None:
                        tracker.add_encoded(1)
                        tracker.sample_child_pid(enc_proc.pid)
                # Drain skipped final source frames and verify every decoder's exit status.
                for reader in readers:
                    if next(reader, None) is not None:
                        raise ValueError("Unexpected trailing sample")
        finally:
            try:
                enc_proc.stdin.close()
            except BrokenPipeError:
                pass
            rc = enc_proc.wait()
        return rc if cursor == out_f else (rc or 1)

    try:
        try:
            rc = _stream_encode(hw_dec, hw_enc)
        except (OSError, ValueError):
            if hw_dec == cpu_dec and hw_enc == cpu_enc:
                raise
            rc = 1
        if rc and (hw_dec != cpu_dec or hw_enc != cpu_enc):
            if tracker is not None:
                tracker.add_fallback(f"clip_{clip.get('clip_id')}_hw_stream_retry_cpu")
            meta["cpu_retries"] = meta.get("cpu_retries", 0) + 1
            rc = _stream_encode(cpu_dec, cpu_enc, True)
        if rc or not tmp_mp4.is_file() or not tmp_mp4.stat().st_size:
            raise RuntimeError(f"Bounded clip encode failed for {cpath.name} (rc={rc})")
        os.replace(tmp_mp4, cpath)
    finally:
        tmp_mp4.unlink(missing_ok=True)
    return edge_flashes, True
