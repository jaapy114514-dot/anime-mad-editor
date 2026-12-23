"""Default-ON Cross-Platform GPU-Accelerated FFmpeg + OpenGL GLSL Shader + NumPy/Pillow Frame Engine (v1.6.0):
  - Default-ON Native OpenGL 3.3+/4.6 GLSL Fragment Shaders (`gpu_shader.py`, 6 shaders) across Windows/Linux/macOS
    for 11 transitions, 6 composites, kinetic lyrics, LK GPU optical flow & opt-in Halation Glow lighting,
    with seamless zero-crash CPU fallback when headless.
  - Default-ON Live-Probed Hardware Video Decode (`cuda`/`d3d11va`/`dxva2`/`videotoolbox`/`vaapi`) & Hardware H.264 Encode
    (`h264_nvenc`/`h264_amf`/`h264_qsv`/`h264_videotoolbox`/`h264_mf`) with Rec.709 color fidelity & `libx264` fallback.
  - Auto HDR (PQ/HLG) -> Rec.709 SDR safe tonemap detection (SDR untouched)
  - Automatic stray 1-2 frame neighbor-shot flash cleaner (`clean_clip_edges`)
  - Gradient-constancy LK + RANSAC 2D affine camera-vs-foreground optical flow (`optical_flow.py`)
  - True 1.00x-anchored quintic velocity speed ramping (zero AI frame interpolation)
  - 11 Pro AMV/MAD Transitions: `whip_pan`, `zoom_blur` (in/out), `spin_whip` (cw/ccw), `match_flash`,
    `scale_flow`, `motion_push`, `optical_bloom`, `luma_dissolve`, PLUS v1.5.1 `light_leak_wipe` (warm/cool),
    `anamorphic_flare` (warm/cool), and `impact_shake_rgb` (damped spring shake + radial RGB dispersion)
  - Non-destructive opt-in highlight-thresholded film Halation Glow & beat-breathing vignette (`apply_atmosphere_light`)
  - Multi-source split-screen & geometric mask compositing (`split_2h`, `split_2v`, `split_3v`, `mask_diag`, `mask_circle`, `mask_letterbox`)
  - Atomic crash-safe clip encoding (*.tmp -> rename)
"""
import hashlib
import math
import tempfile
import os
from pathlib import Path
import re
import subprocess as sp

import numpy as np
from PIL import Image

import gpu_shader
import optical_flow


def probe_video_meta(ff: str, src: Path) -> dict:
    """Inspect source video dimensions, fps, and HDR color transfer using FFmpeg alone."""
    cmd = [ff, "-nostdin", "-hide_banner", "-protocol_whitelist", "file,pipe", "-i", str(src.resolve())]
    run = sp.run(cmd, stdout=sp.DEVNULL, stderr=sp.PIPE)
    log = run.stderr.decode("utf-8", errors="replace")
    v_line = ""
    for ln in log.splitlines():
        if "Video:" in ln and "Stream #" in ln:
            v_line = ln
            break
    width, height = 1920, 1080
    m_wh = re.search(r",\s*(\d{2,5})x(\d{2,5})(?:\s|\[|,)", v_line)
    if m_wh:
        width, height = int(m_wh.group(1)), int(m_wh.group(2))
    fps = 24.0
    m_fps = re.search(r"(\d+(?:\.\d+)?)\s*fps", v_line)
    if m_fps:
        fps = float(m_fps.group(1))
    is_hdr = any(tok in v_line.lower() for tok in ("smpte2084", "arib-std-b67"))
    return {"width": width, "height": height, "fps": fps, "is_hdr": is_hdr, "raw": v_line.strip()}


def build_scale_tonemap_vf(meta: dict, width: int, height: int) -> str:
    """Aspect-ratio-preserving center-fill scale + safe Rec.709 tonemap ONLY when source is HDR."""
    scale_part = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={width}:{height},setsar=1"
    )
    if meta.get("is_hdr"):
        return (
            f"{scale_part},"
            "zscale=t=linear:npl=115,format=gbrpf32le,"
            "zscale=p=bt709,tonemap=tonemap=mobius:desat=0:peak=5.2:param=0.40,"
            "zscale=t=bt709:m=bt709:r=tv,format=rgb24"
        )
    return f"{scale_part},format=rgb24"


def preview_proxy(ff, video, shots, directory, width, height, fps, use_gpu):
    """Cache one continuous, explicitly indexed SDR review range with one-second GOPs."""
    spans = shots.get("allowed_ranges") or []
    if len(spans) != 1 or shots.get("excluded_ranges") or (shots.get("query") or {}).get("active"):
        raise ValueError("Preview proxy requires a single unfiltered analysis range without exclusions")
    start = float(spans[0][0])
    stop = min(float(shots["end"]), float(spans[0][1] or shots["end"]))
    if not 0 <= start < stop or not math.isfinite(stop) or not 0 < fps <= 240:
        raise ValueError("Invalid proxy range or frame rate")
    if width % 2 or height % 2 or min(width,height)<2 or height > 1080 or width>1920:
        raise ValueError("Use even preview dimensions up to 1920x1080")
    stat = video.stat()
    signature = (str(video.resolve()),stat.st_size,stat.st_mtime_ns,start,stop,width,height,fps,151)
    key = hashlib.sha256(repr(signature).encode()).hexdigest()[:24]
    directory.mkdir(parents=True,exist_ok=True)
    dest = directory / f"review-{key}.mp4"
    spec = dict(path=dest, start=start, end=stop, fps=fps, width=width, height=height)
    if dest.is_file() and dest.stat().st_size > 1024:
        return dict(spec, reused=True)
    vf = (f"fps={fps:.6f}," + build_scale_tonemap_vf(probe_video_meta(ff,video),width,height)
          + ",scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p")
    hw = gpu_shader.detect_hw_pipeline(ff,disable_hw=not use_gpu)["hw_decode_args"]
    with tempfile.TemporaryDirectory(dir=directory) as td:
        tmp = Path(td)/"proxy.mp4"
        for flags in ([hw, []] if hw else [[]]):
            cmd = [ff, "-nostdin", "-hide_banner", "-y", "-v","error","-xerror","-protocol_whitelist","file,pipe",
                   *flags, "-ss",str(start),"-t",str(stop-start),"-i",str(video.resolve()),
                   "-map","0:V:0","-an","-sn","-dn","-vf",vf,"-c:v","libx264","-preset","veryfast",
                   "-crf","15","-g",str(max(1,round(fps))),"-color_trc","bt709","-colorspace","bt709",
                   "-color_primaries","bt709","-color_range","tv",str(tmp)]
            if sp.run(cmd).returncode == 0 and tmp.is_file() and tmp.stat().st_size > 1024:
                os.replace(tmp,dest)
                return dict(spec,reused=False)
    raise RuntimeError("Failed to build preview proxy. Retry without --preview-proxy.")


def decode_frames_rgb24(ff: str, src: Path, start_s: float, n_frames: int, fps: float,
                        width: int, height: int, meta: dict | None = None,
                        use_hw_decode: bool = True, *, pad_short: bool = True) -> np.ndarray:
    """Decode exact `n_frames` RGB24 frames cleanly at target `(width, height)`.
    Uses default-ON CUDA NVDEC / D3D11VA hardware decode on real HD/4K sources with automatic CPU retry."""
    meta = meta or probe_video_meta(ff, src)
    proxy = meta.get("proxy")
    if proxy:
        if not proxy["start"] <= start_s < proxy["end"] or start_s + (n_frames-1)/fps >= proxy["end"]:
            raise ValueError("Clip falls outside the indexed proxy range")
        src, start_s = proxy["path"], start_s - proxy["start"]
        meta = {"is_hdr":False, "width":proxy["width"], "height":proxy["height"]}
        use_hw_decode = False  # Short GOP, local CPU seek avoids GPU setup per clip.
    n_frames = max(1, int(n_frames))
    dur_s = (n_frames + 3) / max(1.0, fps)
    vf = f"fps={fps:.6f}," + build_scale_tonemap_vf(meta, width, height)

    hw_args: list[str] = []
    if use_hw_decode and max(meta.get("width", 0), meta.get("height", 0)) >= 640:
        hw = gpu_shader.detect_hw_pipeline(ff)
        hw_args = list(hw.get("hw_decode_args") or [])

    def _build_cmd(extra_hw: list[str]) -> list[str]:
        if start_s > 1.2:
            pre = max(0.0, start_s - 0.6)
            fine = start_s - pre
            return [
                ff, "-nostdin", "-hide_banner", "-v", "error", "-protocol_whitelist", "file,pipe",
                *extra_hw,
                "-ss", f"{pre:.5f}", "-i", str(src.resolve()),
                "-ss", f"{fine:.5f}", "-t", f"{dur_s:.5f}",
                "-map", "0:V:0", "-an", "-sn", "-dn",
                "-vf", vf, "-frames:v", str(n_frames),
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
            ]
        return [
            ff, "-nostdin", "-hide_banner", "-v", "error", "-protocol_whitelist", "file,pipe",
            *extra_hw,
            "-i", str(src.resolve()),
            "-ss", f"{max(0.0, start_s):.5f}", "-t", f"{dur_s:.5f}",
            "-map", "0:V:0", "-an", "-sn", "-dn",
            "-vf", vf, "-frames:v", str(n_frames),
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ]

    raw = b""
    if hw_args:
        try:
            raw = sp.check_output(_build_cmd(hw_args), stderr=sp.DEVNULL)
        except sp.CalledProcessError:
            raw = b""
    if len(raw) < width * height * 3 * n_frames:
        if hw_args:
            meta["cpu_retries"] = meta.get("cpu_retries", 0) + 1
        raw = sp.check_output(_build_cmd([]))

    frame_bytes = width * height * 3
    got = len(raw) // frame_bytes
    if got <= 0:
        raise ValueError(f"Could not decode frames from {src.name} at {start_s:.3f}s")
    arr = np.frombuffer(raw, dtype=np.uint8, count=got * frame_bytes).reshape(got, height, width, 3)
    if got < n_frames:
        if not pad_short:
            raise ValueError(f"Protected clip decoded {got}/{n_frames} frames. Check source handles.")
        pad = np.repeat(arr[-1:], n_frames - got, axis=0)
        arr = np.concatenate([arr, pad], axis=0)
    return arr[:n_frames]


def clean_clip_edges(frames: np.ndarray, threshold: float = 28.0) -> tuple[np.ndarray, int]:
    """Detect and eliminate stray 1-2 frame neighbor-shot flash leaks at clip head/tail."""
    n = len(frames)
    if n < 6:
        return frames, 0
    sy = max(1, frames.shape[1] // 54)
    sx = max(1, frames.shape[2] // 96)
    small = frames[:, ::sy, ::sx, :].astype(np.float32)
    diffs = np.mean(np.abs(np.diff(small, axis=0)), axis=(1, 2, 3))
    interior = diffs[2:-2] if len(diffs) > 4 else diffs
    med = float(np.median(interior)) if len(interior) else 4.0
    cut_th = max(float(threshold), med * 3.8 + 14.0)

    if max(diffs[0], diffs[1], diffs[-1], diffs[-2]) <= cut_th:
        return frames, 0
    out = frames.copy()
    trimmed = 0
    if diffs[0] > cut_th and diffs[1] < cut_th * 0.65:
        out[0] = out[1]
        trimmed += 1
    elif len(diffs) >= 3 and diffs[1] > cut_th and diffs[2] < cut_th * 0.65:
        out[0] = out[2]
        out[1] = out[2]
        trimmed += 2

    if diffs[-1] > cut_th and diffs[-2] < cut_th * 0.65:
        out[-1] = out[-2]
        trimmed += 1
    elif len(diffs) >= 3 and diffs[-2] > cut_th and diffs[-3] < cut_th * 0.65:
        out[-1] = out[-3]
        out[-2] = out[-3]
        trimmed += 2

    return out, trimmed


def estimate_motion_direction(frames: np.ndarray, onnx_backend=None, use_gpu: bool = True) -> dict:
    """Full v1.5.1 Gradient-constancy LK + RANSAC 2D affine multi-body/rotational/zoom motion estimator."""
    return optical_flow.analyze_clip_motion(frames, onnx_backend=onnx_backend, use_gpu=use_gpu)


def apply_atmosphere_light(frames: np.ndarray, halation: float = 0.18,
                           vignette: float = 0.08, warmth: float = 0.20,
                           use_gpu: bool = True) -> np.ndarray:
    """Apply non-destructive highlight-thresholded film Halation Glow (luma > 0.72 only, Screen blend)
    + whisper-subtle cinematic vignette. Keeps dark anime ink lines sharp and unwashed!"""
    hal = max(0.0, min(0.65, float(halation)))
    vig = max(0.0, min(0.35, float(vignette)))
    wrm = max(-1.0, min(1.0, float(warmth)))
    if hal < 0.005 and vig < 0.005:
        return frames

    n, h, w, _ = frames.shape
    if use_gpu:
        gpu = gpu_shader.get_gpu_service()
        if gpu.available:
            out = np.empty_like(frames)
            ok = True
            for i in range(n):
                res = gpu.render_atmosphere(frames[i], halation=hal, vignette=vig, warmth=wrm)
                if res is None:
                    ok = False
                    break
                out[i] = res
            if ok:
                return out

    # Pure-CPU fallback (matching ATMOSPHERE_LIGHT_FRAG_GLSL highlight-only Screen blend)
    out = np.empty_like(frames)
    yy = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    r2 = xx * xx * 0.78 + yy * yy
    vig_mul = (1.0 - vig * np.clip((r2 - 0.42) / 0.85, 0.0, 1.0))[:, :, None]
    tint = (
        np.array([1.05, 0.72, 0.42], dtype=np.float32) * max(0.0, wrm)
        + np.array([0.45, 0.78, 1.08], dtype=np.float32) * max(0.0, -wrm)
        + np.array([0.96, 0.90, 0.84], dtype=np.float32) * (1.0 - abs(wrm))
    )
    sw, sh = max(24, w // 6), max(14, h // 6)
    for i in range(n):
        f = frames[i].astype(np.float32) / 255.0
        luma = 0.2126 * f[:, :, 0] + 0.7152 * f[:, :, 1] + 0.0722 * f[:, :, 2]
        hi_mask = np.clip((luma - 0.72) / 0.28, 0.0, 1.0) ** 1.4
        hi_rgb = np.clip(f * hi_mask[:, :, None] * 255.0, 0, 255).astype(np.uint8)
        small = Image.fromarray(hi_rgb, mode="RGB").resize((sw, sh), Image.Resampling.BILINEAR)
        blur = np.asarray(small.resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
        ink_guard = np.clip((luma - 0.08) / 0.22, 0, 1)[:, :, None]
        glow = blur * tint * (hal * 0.82) * ink_guard
        col = 1.0 - (1.0 - f) * (1.0 - np.clip(glow, 0.0, 0.85))
        col = col * vig_mul
        out[i] = np.clip(col * 255.0, 0, 255).astype(np.uint8)
    return out


def smootherstep(t):
    """Unit quintic with zero first and second derivatives at both ends."""
    return t * t * t * (10 + t * (6 * t - 15))


def speed_ramp_budget_coeff(mode: str) -> float:
    """Analytical average extra-frame budget coefficient `int_0^1 bump(t) dt` shared by timelines & effects."""
    if mode == "impact_breath":
        return 0.42
    if mode in {"fast_in", "fast_out"}:
        return 0.34
    return 0.0


def _ramp_envelope(n: int, mode: str) -> np.ndarray:
    """Midpoint samples of the velocity excess over the n-1 actual intervals."""
    if mode not in {"constant_1x", "fast_in", "fast_out", "impact_breath"}:
        raise ValueError("Unknown speed ramp")
    t = (np.arange(n - 1, dtype=float) + .5) / max(1, n - 1)
    if mode == "constant_1x":
        return np.zeros_like(t)
    if mode == "fast_out":
        t = 1 - t
    if mode == "impact_breath":
        t = np.minimum(t, 1 - t)
    width = speed_ramp_budget_coeff(mode) * (1 if mode == "impact_breath" else 2)
    return 1. - smootherstep(np.minimum(1., t / width))


def ramp_budget(n: int, mode: str, peak: float) -> float:
    """Extra frames, before rounding, for this particular output length."""
    return float(_ramp_envelope(n, mode).sum()) * max(0., peak - 1.)


def _counts(n, m, mode, peak):
    if any(isinstance(x, (bool, np.bool_)) or not isinstance(x, (int, np.integer)) or x < 1 for x in (n, m)):
        raise ValueError("Frame counts must be positive integers")
    if mode not in {"fast_in", "fast_out", "impact_breath", "constant_1x"}:
        raise ValueError("Unknown speed ramp")
    if not math.isfinite(peak) or peak <= 0:
        raise ValueError("Expected a finite, positive peak speed")
    return int(n), int(m)


def compute_speed_ramp_curve(out_frames: int, take_frames: int, mode: str = "constant_1x",
                             peak: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """Integrate velocity on N-1 intervals. Excess source media remains a handle."""
    n, m = _counts(out_frames, take_frames, mode, peak)
    if n == 1:
        return np.zeros(1), np.ones(1)
    if m <= n:
        return np.linspace(0., m - 1, n), np.full(n, (m - 1) / (n - 1))
    if mode == "constant_1x" or peak <= 1.:
        return np.arange(n, dtype=float), np.ones(n)
    bump = _ramp_envelope(n, mode)
    delta = min(peak - 1., (m - n) / max(1e-9, bump.sum()))
    velocity = 1. + bump * delta
    return np.minimum(m - 1, np.r_[0., np.cumsum(velocity)]), np.r_[velocity, velocity[-1]]


def _effective_drawing_peak(n_drawings: int, take_frames: int, mode: str, peak: float) -> float:
    """Conservative policy on the requested span. Full density at one drawing per four frames."""
    if mode == "constant_1x" or peak <= 1 or n_drawings <= 3:
        return 1.
    support = min(1., (n_drawings - 3) / 3.)
    density = min(1., 4. * n_drawings / take_frames)
    return 1. + (peak - 1.) * support * density


def _assign_drawings(pos, starts, m, policy):
    """Banded shortest path. Lock endpoints. Never expand a held cel outside the time budget.

    A state holds the cel and its current and preceding run lengths. Minimise
    (missed cels, abrupt exposure changes, squared timing error), in that order.
    Preserve mode forbids extending a one-frame cel and ignores run smoothness.
    For each candidate cel the closest actual frame dominates all other choices.
    """
    nearest = np.floor(pos + .5).astype(int)
    if len(starts) in (1, m) or len(pos) <= 2:
        return nearest
    labels = np.searchsorted(starts, np.arange(m), side="right") - 1
    last = int(nearest[-1])
    # No skipped drawings means the nearest path is already optimal in preserve mode.
    if policy == "preserve" and np.all(np.diff(labels[nearest]) <= 1):
        return nearest
    ends = np.r_[starts[1:] - 1, m - 1]
    def penalty(prev, length):
        return int(policy == "balanced" and prev > 0 and abs(length - prev) >= 2)
    costs = {(0, 1, 0): (0, 0, 0.)}
    links = []
    for i in range(1, len(pos)):
        t = float(pos[i])
        lo, hi = max(0, math.ceil(t - 1.5)), min(last, math.floor(t + 1.5))
        if i == len(pos) - 1:
            lo = hi = last
        nxt, trace = {}, {}
        for d in range(int(labels[lo]), int(labels[hi]) + 1):
            j = max(lo, int(starts[d]), min(hi, int(ends[d]), int(nearest[i])))
            err = (j - t) ** 2
            for state, (lost, jumps, error) in costs.items():
                a, length, prev = state
                if d < a:
                    continue
                if d == a:
                    if policy == "preserve" and starts[d] == ends[d]:
                        continue
                    dest = (d, length + 1, prev)
                    score = (lost, jumps, error + err)
                else:
                    dest = (d, 1, length)
                    score = (lost + d-a-1, jumps + penalty(prev, length), error + err)
                if dest not in nxt or score < nxt[dest]:
                    nxt[dest] = score
                    trace[dest] = (state, j)
        links.append(trace)
        costs = nxt
    def finish(state):
        lost, jumps, error = costs[state]
        return lost, jumps + penalty(state[2], state[1]), error
    state = min(costs, key=finish)
    out = nearest.copy()
    for i in range(len(links), 0, -1):
        state, out[i] = links[i-1][state]
    return out


def _sample_plan(n, m, mode, peak, frames, cadence, starts=None):
    n, m = _counts(n, m, mode, peak)
    if cadence not in ("balanced", "preserve"):
        raise ValueError("Unknown cadence policy")
    if frames is not None and len(frames) != m:
        raise ValueError("take_frames must equal the decoded frame count")
    pos, _ = compute_speed_ramp_curve(n, m, mode, peak)
    idx = np.floor(pos + .5).astype(int)
    if frames is None or n < 2 or m <= n or mode == "constant_1x" or peak <= 1:
        return idx, pos, (peak if m > n and mode != "constant_1x" and n > 1 else 1.)
    if starts is None:
        starts = np.asarray(optical_flow.distinct_drawings(frames), dtype=int)
    span = int(idx[-1]) + 1
    count = int(np.searchsorted(starts, span))
    eff = _effective_drawing_peak(count, span, mode, peak)
    pos, _ = compute_speed_ramp_curve(n, m, mode, eff)
    if eff == 1.:
        return np.arange(n), pos, eff
    return _assign_drawings(pos, starts, m, cadence), pos, eff


def frame_indices(out_frames, take_frames, mode, peak, frames=None, *, cadence="balanced"):
    return _sample_plan(out_frames, take_frames, mode, peak, frames, cadence)[0]


def evaluate_ramp_cadence(frames: np.ndarray, out_frames: int, mode: str = "constant_1x",
                          peak: float = 1.0, *, cadence="balanced") -> dict:
    """Separate hold-length changes from skipped drawings and unused source handles."""
    m = len(frames)
    starts = np.asarray(optical_flow.distinct_drawings(frames), dtype=int)
    idx, pos, eff_peak = _sample_plan(out_frames, m, mode, peak, frames, cadence, starts)
    k_draw = len(starts)
    lbl = np.searchsorted(starts, idx, side="right") - 1
    in_span = int(lbl[-1] - lbl[0] + 1)
    runs = np.diff(np.r_[0, np.flatnonzero(np.diff(lbl)) + 1, len(lbl)]).tolist()
    preserved = len(runs)
    skipped = in_span - preserved
    jumps = np.abs(np.diff(runs)).tolist() or [0]
    exposures = np.bincount(lbl, minlength=k_draw)
    single = np.diff(np.r_[starts, m]) == 1
    return {
        "cadence": cadence, "max_position_error": round(float(np.max(np.abs(idx-pos))), 6),
        "single_frame_extensions": int(np.count_nonzero(single & (exposures > 1))),
        "source_coverage_ratio": round(preserved / k_draw, 4),
        "unused_tail_drawings": int(k_draw - in_span),
        "source_frames": m,
        "out_frames": int(out_frames),
        "unique_drawings_source": k_draw,
        "unique_drawings_in_span": in_span,
        "unique_drawings_preserved": preserved,
        "skipped_drawings": skipped,
        "drawing_preservation_ratio": round(preserved / float(in_span), 4),
        "exposure_runs": runs,
        "max_run_jump": int(max(jumps)),
        "judder_events": int(sum(1 for x in jumps if x >= 2)),
        "effective_peak": round(eff_peak, 3),
        "ai_interpolation": False,
    }


def apply_speed_ramp(frames: np.ndarray, out_frames: int, mode: str = "constant_1x", peak: float = 1.0,
                     *, cadence="balanced") -> np.ndarray:
    """Sample actual drawings only, without temporal RGB ghosting."""
    idx = frame_indices(out_frames, len(frames), mode, peak, frames, cadence=cadence)
    return frames if out_frames == len(frames) else frames[idx]


def _fit_panel(frame: np.ndarray, pw: int, ph: int) -> np.ndarray:
    h, w = frame.shape[:2]
    if h == ph and 0 < pw <= w:
        x = (w - pw) // 2
        return frame[:, x:x+pw]
    src_ar = w / max(1, h)
    dst_ar = pw / max(1, ph)
    if src_ar > dst_ar:
        crop_w = max(2, int(round(h * dst_ar)))
        x0 = (w - crop_w) // 2
        sub = frame[:, x0:x0 + crop_w]
    else:
        crop_h = max(2, int(round(w / dst_ar)))
        y0 = (h - crop_h) // 2
        sub = frame[y0:y0 + crop_h, :]
    return np.asarray(Image.fromarray(sub, mode="RGB").resize((pw, ph), Image.Resampling.BILINEAR), dtype=np.uint8)


def apply_composite(primary: np.ndarray, extras: list[np.ndarray], comp_type: str,
                    params: dict | None = None, use_gpu: bool = True, *, offset: int = 0, span: int | None = None) -> np.ndarray:
    """Compose multi-source split-screens and geometric masks (GPU GLSL Shader default-ON, clean CPU fallback)."""
    params = params or {}
    total = len(primary) if span is None else span
    if offset < 0 or offset + len(primary) > total:
        raise ValueError("Invalid composite frame range")
    if comp_type == "single":
        return primary.copy()
    divider = int(params.get("divider_px", 4))
    animate = bool(params.get("animate", True))
    if comp_type == "split_3v":
        if primary.ndim != 4 or primary.shape[-1] != 3 or primary.shape[2] < 3 or len(extras) != 2:
            raise ValueError("split_3v needs two auxiliary clips and at least three columns")
        if any(not len(x) or x.shape[1:] != primary.shape[1:] or x.dtype != np.uint8 for x in (primary, *extras)):
            raise ValueError("split_3v requires nonempty, equally sized RGB24 layers")
        divider = max(0, min(divider, primary.shape[2] // 3 - 1))

    # Default-ON OpenGL GLSL Fragment Shader acceleration!
    if use_gpu:
        gpu = gpu_shader.get_gpu_service()
        if gpu.available:
            gpu_res = gpu.render_composite(primary, extras, comp_type, divider_px=divider, animate=animate, offset=offset, span=total,
                                           pixel_aligned=bool(params.get("pixel_aligned", False)))
            if gpu_res is not None:
                return gpu_res

    # Pure-CPU fallback (identical visual geometry)
    n, h, w, _ = primary.shape
    out = primary.copy()
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    if comp_type == "split_2h" and extras:
        sec = extras[0]
        half_h = h // 2
        for i in range(n):
            p = min(1.0, ((i + offset) / max(1, min(8, total - 1)))) if animate else 1.0
            ease = smootherstep(p)
            split_y = int(round(h - ease * half_h))
            out[i, :split_y] = _fit_panel(primary[i], w, split_y)
            if split_y < h:
                vis_h = h - split_y
                out[i, split_y:h] = _fit_panel(sec[min(i, len(sec) - 1)], w, h - half_h)[:vis_h]
                d0 = max(0, split_y - divider // 2)
                out[i, d0:min(h, d0 + divider)] = (238, 244, 252)
        return out

    if comp_type == "split_2v" and extras:
        sec = extras[0]
        half_w = w // 2
        for i in range(n):
            p = min(1.0, ((i + offset) / max(1, min(8, total - 1)))) if animate else 1.0
            ease = smootherstep(p)
            split_x = int(round(w - ease * half_w))
            out[i, :, :split_x] = _fit_panel(primary[i], split_x, h)
            if split_x < w:
                vis_w = w - split_x
                out[i, :, split_x:w] = _fit_panel(sec[min(i, len(sec) - 1)], w - half_w, h)[:, :vis_w]
                d0 = max(0, split_x - divider // 2)
                out[i, :, d0:min(w, d0 + divider)] = (238, 244, 252)
        return out

    if comp_type == "split_3v" and len(extras) >= 2:
        half_w = w // 2
        p1_w = w // 3
        p2_w = w // 3
        p3_w = w - p1_w - p2_w
        sec1, sec2 = extras[0], extras[1]
        for i in range(n):
            stage = gpu_shader.split_stage(i + offset, total, animate)
            if stage == 0:
                out[i] = primary[i]
            elif stage == 1:
                out[i, :, :half_w] = _fit_panel(primary[i], half_w, h)
                out[i, :, half_w:] = _fit_panel(sec1[min(i, len(sec1) - 1)], w - half_w, h)
                d0 = max(0, half_w - divider // 2)
                out[i, :, d0:min(w, d0 + divider)] = (238, 244, 252)
            else:
                out[i, :, :p1_w] = _fit_panel(primary[i], p1_w, h)
                out[i, :, p1_w:p1_w + p2_w] = _fit_panel(sec1[min(i, len(sec1) - 1)], p2_w, h)
                out[i, :, p1_w + p2_w:] = _fit_panel(sec2[min(i, len(sec2) - 1)], p3_w, h)
                for sx in (p1_w, p1_w + p2_w):
                    d0 = max(0, sx - divider // 2)
                    out[i, :, d0:min(w, d0 + divider)] = (238, 244, 252)
        return out

    if comp_type == "mask_diag" and extras:
        sec = extras[0]
        diag_field = xx + (yy - 0.5) * 0.34
        for i in range(n):
            p = min(1.0, (i + offset) / max(1, min(8, total - 1))) if animate else 1.0
            ease = smootherstep(p)
            thresh = 1.15 - ease * 0.65
            alpha = np.clip((diag_field - thresh) / 0.008 + 0.5, 0.0, 1.0)[:, :, None]
            line = np.exp(-((diag_field - thresh) / 0.0035) ** 2)[:, :, None]
            mix = primary[i].astype(np.float32) * (1.0 - alpha) + sec[min(i, len(sec) - 1)].astype(np.float32) * alpha
            out[i] = np.clip(mix + line * 210.0, 0, 255).astype(np.uint8)
        return out

    if comp_type == "mask_circle":
        aspect = w / max(1.0, float(h))
        dist = np.sqrt(((xx - 0.5) * aspect) ** 2 + (yy - 0.5) ** 2)
        max_r = math.hypot(0.5 * aspect, 0.5) * 1.05
        for i in range(n):
            p = min(1.0, (i + offset) / max(1, min(10, total - 1))) if animate else 1.0
            ease = smootherstep(p)
            rad = 0.16 + ease * (max_r - 0.16)
            mask = np.clip((rad - dist) / 0.015 + 0.5, 0.0, 1.0)[:, :, None]
            ring = np.exp(-((dist - rad) / 0.006) ** 2)[:, :, None] * (1.0 - ease * 0.8)
            f = primary[i].astype(np.float32)
            out[i] = np.clip((f * 0.22) * (1.0 - mask) + f * mask + ring * 160.0, 0, 255).astype(np.uint8)
        return out

    if comp_type == "mask_letterbox":
        bar_h = max(4, int(round(h * 0.11)))
        for i in range(n):
            p = min(1.0, (i + offset) / max(1, min(6, total - 1))) if animate else 1.0
            bh = int(round(bar_h * (smootherstep(p))))
            if bh > 0:
                out[i, :bh] = 0
                out[i, h - bh:] = 0
        return out

    return out


def _zoom_frame(frame: np.ndarray, scale: float) -> np.ndarray:
    if abs(scale - 1.0) < 0.002:
        return frame
    h, w = frame.shape[:2]
    cw = max(2, int(round(w / scale)))
    ch = max(2, int(round(h / scale)))
    x0 = (w - cw) // 2
    y0 = (h - ch) // 2
    crop = frame[y0:y0 + ch, x0:x0 + cw]
    return np.asarray(Image.fromarray(crop, mode="RGB").resize((w, h), Image.Resampling.BILINEAR), dtype=np.uint8)


def _rotate_frame(frame: np.ndarray, angle_deg: float) -> np.ndarray:
    if abs(angle_deg) < 0.1:
        return frame
    return np.asarray(Image.fromarray(frame, mode="RGB").rotate(angle_deg, resample=Image.Resampling.BILINEAR), dtype=np.uint8)


def _shift_reflect(frame: np.ndarray, shift_px: int, axis: int) -> np.ndarray:
    if shift_px == 0:
        return frame
    h, w = frame.shape[:2]
    lim = w - 1 if axis == 1 else h - 1
    s = max(-lim, min(lim, int(shift_px)))
    mag = abs(s)
    if axis == 1:
        padded = np.pad(frame, ((0, 0), (mag, mag), (0, 0)), mode="reflect")
        start = mag - s
        return padded[:, start:start + w, :]
    padded = np.pad(frame, ((mag, mag), (0, 0), (0, 0)), mode="reflect")
    start = mag - s
    return padded[start:start + h, :, :]


def _directional_motion_blur(frame: np.ndarray, radius_px: int, axis: int) -> np.ndarray:
    r = max(0, int(radius_px))
    if r < 2:
        return frame.astype(np.float32)
    taps = (-r, -int(round(r * 0.66)), -int(round(r * 0.33)), 0,
            int(round(r * 0.33)), int(round(r * 0.66)), r)
    weights = (0.08, 0.13, 0.18, 0.22, 0.18, 0.13, 0.08)
    acc = np.zeros(frame.shape, dtype=np.float32)
    for sh, wt in zip(taps, weights):
        acc += _shift_reflect(frame, sh, axis).astype(np.float32) * wt
    return acc


def _radial_zoom_blur(frame: np.ndarray, base_scale: float, spread: float) -> np.ndarray:
    if spread < 0.008:
        return _zoom_frame(frame, base_scale).astype(np.float32)
    scales = (
        max(1.0, base_scale - spread * 0.55),
        max(1.0, base_scale - spread * 0.18),
        base_scale + spread * 0.22,
        base_scale + spread * 0.62,
    )
    weights = (0.18, 0.32, 0.32, 0.18)
    acc = np.zeros(frame.shape, dtype=np.float32)
    for sc, wt in zip(scales, weights):
        acc += _zoom_frame(frame, sc).astype(np.float32) * wt
    return acc


def apply_transition_seam(tail_a: np.ndarray, head_b: np.ndarray, tr_type: str,
                          direction: str = "left", use_gpu: bool = True,
                          onnx_flow_backend=None, *, phase_start=0, phase_count=None) -> np.ndarray:
    """Blend `tail_a` (M frames) and `head_b` (M frames) into M seamless pro AMV transition frames.
    Runs via default-ON OpenGL GLSL Shaders when GPU is available, with automatic CPU fallback."""
    m = min(len(tail_a), len(head_b))
    duration = phase_count if phase_count is not None else m
    if phase_start < 0 or phase_start + m > duration:
        raise ValueError("Invalid transition phase")
    if m <= 0 or tr_type == "hard_cut":
        return head_b[:m].copy()

    eff_tr = tr_type
    eff_dir = direction
    if eff_dir == "auto":
        mv = optical_flow.analyze_clip_motion(tail_a, onnx_backend=onnx_flow_backend, use_gpu=use_gpu)
        m_class = mv["motion_class"]
        if mv.get("review_motion") or mv["confidence"] < .12:
            eff_tr, eff_dir = "luma_dissolve", "none"
        elif m_class in ("rotate_cw", "rotate_ccw"):
            eff_tr = "spin_whip"
            eff_dir = mv["direction"]
        elif m_class in ("zoom_in", "zoom_out"):
            eff_tr = "zoom_blur"
            eff_dir = mv["direction"]
        elif m_class == "opposing_multi":
            eff_tr = "motion_push"
            eff_dir = "diag"
        else:
            eff_dir = mv["direction"] if mv["direction"] in ("left", "right", "up", "down") else "left"

    # Default-ON OpenGL GLSL Fragment Shader execution!
    if use_gpu:
        gpu = gpu_shader.get_gpu_service()
        if gpu.available:
            gpu_res = gpu.render_transition_seam(tail_a[:m], head_b[:m], eff_tr, eff_dir,
                                                  phase_start=phase_start, phase_count=duration)
            if gpu_res is not None:
                return gpu_res

    # Pure-CPU fallback
    h, w = tail_a.shape[1], tail_a.shape[2]
    out = np.empty((m, h, w, 3), dtype=np.uint8)
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    for i in range(m):
        u = (phase_start + i + 1) / float(duration + 1)
        s = smootherstep(u)

        if eff_tr == "whip_pan":
            axis = 1 if eff_dir in ("left", "right", "diag") else 0
            sign = -1 if eff_dir in ("left", "up", "diag") else 1
            span = w if axis == 1 else h
            # Half of a 180-degree shutter interval, capped to protect fine ink.
            radius = 0.25 * 30 * (u * (1-u)) ** 2 / (duration + 1)
            blur_r = round(min(34., span * min(.032, radius)))
            shift_a = round(sign * span * s)
            shift_b = round(-sign * span * (1. - s))
            fa = _directional_motion_blur(_shift_reflect(tail_a[i], shift_a, axis), blur_r, axis)
            fb = _directional_motion_blur(_shift_reflect(head_b[i], shift_b, axis), blur_r, axis)
            blend = max(0.0, min(1.0, (u - 0.34) / 0.32))
            blend_s = blend * blend * (3.0 - 2.0 * blend)
            out[i] = np.clip(fa * (1.0 - blend_s) + fb * blend_s, 0, 255).astype(np.uint8)

        elif eff_tr == "zoom_blur":
            bell = math.sin(u * math.pi) ** 1.35
            zoom_out = (eff_dir == "out")
            sc_a = (1.0 / (1.0 + 0.24 * (u ** 1.7))) if zoom_out else (1.0 + 0.28 * (u ** 1.7))
            sc_b = (1.0 + 0.22 * ((1.0 - u) ** 1.7)) if zoom_out else (1.0 + 0.24 * ((1.0 - u) ** 1.7))
            spread = min(0.085, 0.25 * 1.7 * .28 / (duration + 1)) * bell
            fa = _radial_zoom_blur(tail_a[i], max(1.0, sc_a), spread)
            fb = _radial_zoom_blur(head_b[i], max(1.0, sc_b), spread)
            blend = max(0.0, min(1.0, (u - 0.30) / 0.40))
            blend_s = blend * blend * (3.0 - 2.0 * blend)
            out[i] = np.clip((fa * (1.0 - blend_s) + fb * blend_s) * (1.0 + 0.08 * bell), 0, 255).astype(np.uint8)

        elif eff_tr == "spin_whip":
            bell = math.sin(u * math.pi) ** 1.30
            sgn = -1.0 if eff_dir == "ccw" else 1.0
            fa = _rotate_frame(tail_a[i], sgn * 22.0 * (u ** 2)).astype(np.float32)
            fb = _rotate_frame(head_b[i], -sgn * 22.0 * ((1.0 - u) ** 2)).astype(np.float32)
            blend = max(0.0, min(1.0, (u - 0.32) / 0.36))
            blend_s = blend * blend * (3.0 - 2.0 * blend)
            out[i] = np.clip((fa * (1.0 - blend_s) + fb * blend_s) * (1.0 + 0.06 * bell), 0, 255).astype(np.uint8)

        elif eff_tr == "match_flash":
            bell = math.sin(u * math.pi) ** 2.1
            src_f = tail_a[i] if u < 0.5 else head_b[i]
            base = _zoom_frame(src_f, 1.0 + 0.032 * bell).astype(np.float32)
            flash_tint = np.array([255.0, 248.0, 236.0], dtype=np.float32)
            out[i] = np.clip(base * (1.0 - 0.58 * bell) + flash_tint * (0.58 * bell), 0, 255).astype(np.uint8)

        elif eff_tr == "scale_flow":
            fa = _zoom_frame(tail_a[i], 1.0 + 0.060 * s).astype(np.float32)
            fb = _zoom_frame(head_b[i], 1.060 - 0.060 * s).astype(np.float32)
            out[i] = np.clip(fa * (1.0 - s) + fb * s, 0, 255).astype(np.uint8)

        elif eff_tr == "motion_push":
            if eff_dir == "right":
                coord = 1.0 - xx
            elif eff_dir == "up":
                coord = 1.0 - yy
            elif eff_dir == "down":
                coord = yy
            elif eff_dir == "diag":
                coord = 0.65 * xx + 0.35 * yy
            else:
                coord = xx
            mask = np.clip((s * 1.18 - 0.09 - coord) / 0.14 + 0.5, 0.0, 1.0)[:, :, None]
            axis = 1 if eff_dir in ("left", "right", "diag") else 0
            sh = int(round((1.0 - s) * 32))
            fb = _shift_reflect(head_b[i], sh if eff_dir in ("left", "up", "diag") else -sh, axis)
            out[i] = np.clip(tail_a[i].astype(np.float32) * (1.0 - mask) + fb.astype(np.float32) * mask, 0, 255).astype(np.uint8)

        elif eff_tr == "optical_bloom":
            fa = tail_a[i].astype(np.float32)
            fb = head_b[i].astype(np.float32)
            bell = math.sin(u * math.pi) ** 1.6
            tint = np.array([1.05, 0.98, 0.90], dtype=np.float32)
            base = fa * (1.0 - s) + fb * s
            glow = np.maximum(base, 45.0) * (0.48 * bell) * tint
            out[i] = np.clip(base + glow, 0, 255).astype(np.uint8)

        elif eff_tr == "light_leak_wipe":
            # Organic warm golden-hour / cool twilight film light-leak sweep in Screen blend!
            fa = tail_a[i].astype(np.float32) / 255.0
            fb = head_b[i].astype(np.float32) / 255.0
            sweep = 0.72 * xx + 0.28 * yy
            edge = s * 1.24 - 0.12
            mix_m = np.clip((edge - sweep) / 0.18 + 0.5, 0.0, 1.0)[:, :, None]
            base = fa * (1.0 - mix_m) + fb * mix_m
            bell = math.sin(u * math.pi) ** 1.25
            band = np.exp(-((sweep - edge) / 0.19) ** 2)
            sec_band = 0.45 * np.exp(-((sweep - (edge - 0.16)) / 0.28) ** 2)
            leak_m = np.clip((band + sec_band) * bell * 0.88, 0.0, 0.90)[:, :, None]
            if eff_dir == "cool":
                c1 = np.array([0.42, 0.76, 1.00], dtype=np.float32)
                c2 = np.array([0.78, 0.88, 1.00], dtype=np.float32)
            else:
                c1 = np.array([1.00, 0.62, 0.26], dtype=np.float32)
                c2 = np.array([1.00, 0.88, 0.58], dtype=np.float32)
            leak_rgb = (c1 * (1.0 - yy[:, :, None]) + c2 * yy[:, :, None]) * leak_m
            col = 1.0 - (1.0 - base) * (1.0 - np.clip(leak_rgb, 0.0, 0.92))
            out[i] = np.clip(col * 255.0, 0, 255).astype(np.uint8)

        elif eff_tr == "anamorphic_flare":
            # Cinema horizontal anamorphic lens flare streak extracted from bright highlights + optical core!
            fa = tail_a[i].astype(np.float32) / 255.0
            fb = head_b[i].astype(np.float32) / 255.0
            base = fa * (1.0 - s) + fb * s
            bell = math.sin(u * math.pi) ** 1.45
            luma = 0.2126 * base[:, :, 0] + 0.7152 * base[:, :, 1] + 0.0722 * base[:, :, 2]
            hi = np.clip((luma - 0.65) / 0.35, 0.0, 1.0)
            streak = np.zeros_like(hi)
            for sh in (-26, -16, -8, 0, 8, 16, 26):
                streak += np.roll(hi, sh, axis=1) * (0.20 if sh == 0 else (0.16 if abs(sh) == 8 else (0.13 if abs(sh) == 16 else 0.11)))
            core_y = np.exp(-((yy - 0.48) / 0.032) ** 2)
            core_x = np.exp(-((xx - (0.22 + 0.56 * u)) / 0.42) ** 2)
            flare_tint = (
                np.array([0.45, 0.78, 1.00], dtype=np.float32)
                if eff_dir == "cool"
                else np.array([1.00, 0.78, 0.48], dtype=np.float32)
            )
            flare_rgb = (streak[:, :, None] * 0.58 + (core_y * core_x)[:, :, None] * 0.72) * bell * flare_tint
            col = 1.0 - (1.0 - base) * (1.0 - np.clip(flare_rgb, 0.0, 0.92))
            out[i] = np.clip(col * 255.0, 0, 255).astype(np.uint8)

        elif eff_tr == "impact_shake_rgb":
            # Beat-impact exponentially damped spring camera shake + radial RGB chromatic dispersion!
            bell = math.sin(u * math.pi) ** 1.3
            src_f = tail_a[i] if u < 0.46 else head_b[i]
            t_hit = abs(u - 0.46) * 2.0
            damp = math.exp(-3.4 * t_hit)
            sx = int(round(math.sin(t_hit * 26.0) * damp * max(3.0, w * 0.016)))
            sy = int(round(math.cos(t_hit * 21.0) * damp * max(2.0, h * 0.012)))
            shaken = _zoom_frame(_shift_reflect(_shift_reflect(src_f, sx, 1), sy, 0), 1.0 + 0.042 * bell)
            rgb_shift = max(1, int(round(damp * bell * max(2.0, w * 0.007))))
            r_ch = _shift_reflect(shaken, rgb_shift, 1)[:, :, 0]
            g_ch = shaken[:, :, 1]
            b_ch = _shift_reflect(shaken, -rgb_shift, 1)[:, :, 2]
            out[i] = np.clip(
                np.stack([r_ch, g_ch, b_ch], axis=-1).astype(np.float32) * (1.0 + 0.08 * bell), 0, 255
            ).astype(np.uint8)

        else:
            out[i] = np.clip(tail_a[i].astype(np.float32) * (1.0 - s) + head_b[i].astype(np.float32) * s, 0, 255).astype(np.uint8)

    return out


def encode_rgb_clip_atomic(ff: str, frames: np.ndarray, out_path: Path, fps: float, crf: int = 16,
                           use_hw_encode: bool = True):
    """Encode RGB24 numpy frames cleanly to H.264 Rec.709 MP4 via atomic temp-file rename.
    Uses default-ON hardware H.264 encoder (NVENC / AMF / Intel QSV) on >=480p clips with instant `libx264` fallback."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp.mp4")
    n, h, w, _ = frames.shape

    hw_enc = None
    if use_hw_encode and w >= 640 and h >= 360:
        hw = gpu_shader.detect_hw_pipeline(ff)
        if hw["hw_encode"] != "libx264":
            hw_enc = hw

    def _run_encode(use_hw: dict | None) -> int:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        if use_hw:
            enc_args = list(use_hw["hw_encode_args"])
            out_pix = use_hw.get("hw_encode_pix_fmt", "yuv420p")
            vf_enc = f"scale=in_range=full:out_range=tv:out_color_matrix=bt709,format={out_pix}"
        else:
            enc_args = ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf)]
            vf_enc = "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p"

        cmd = [
            ff, "-y", "-hide_banner", "-loglevel", "error", "-nostdin",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", f"{fps:.6f}", "-i", "-",
            "-vf", vf_enc,
            *enc_args,
            "-g", str(max(12, int(round(fps * 2)))),
            "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709", "-color_range", "tv",
            "-video_track_timescale", str(int(round(fps * 1000))),
            "-movflags", "+faststart",
            str(tmp),
        ]
        proc = sp.Popen(cmd, stdin=sp.PIPE)
        assert proc.stdin is not None
        try:
            for i in range(n):
                proc.stdin.write(memoryview(np.ascontiguousarray(frames[i])).cast("B"))
        except BrokenPipeError:
            pass
        finally:
            proc.stdin.close()
        return proc.wait()

    rc = _run_encode(hw_enc) if hw_enc else 1
    if rc != 0 or not tmp.exists() or tmp.stat().st_size == 0:
        rc = _run_encode(None)
    if rc != 0 or not tmp.exists() or tmp.stat().st_size == 0:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise RuntimeError(f"FFmpeg clip encode failed (rc={rc}) for {out_path.name}")
    os.replace(tmp, out_path)
