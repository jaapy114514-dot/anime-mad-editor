"""Opt-in local MAD auto-editing, 3x15s GPU-accelerated preview renderer, surgical partial revision,
checkpoint/resume engine, enhanced offline HTML5 review dashboard, and editable NLE exchange exporter (v1.6.0).

Respects all anime-mad-editor boundaries:
  - Opt-in consent required before reading media or rendering.
  - AI image generation disabled by default.
  - Quality enhancement off by default (auto HDR->Rec.709 SDR tonemap only on HDR sources;
    clip-wide Halation Glow lighting atmosphere is opt-in via `--lighting-fx`).
  - Default-ON Cross-Platform OpenGL GLSL GPU Shader (Win32 WGL / Linux EGL / macOS CGL / ModernGL, 6 shaders)
    + Gradient-constancy LK + RANSAC 2D affine Optical Flow
    + Universal FFmpeg hardware decode/encode acceleration (graceful CPU fallback).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import time

import numpy as np

import effects
import exchange
import gpu_shader
import optical_flow
import sound
import math
import preview_server
import timebase
import timelines


def find_ffmpeg(explicit: str | None = None) -> str:
    ff = explicit or os.environ.get("FFMPEG_BINARY") or shutil.which("ffmpeg")
    if not ff:
        try:
            from imageio_ffmpeg import get_ffmpeg_exe
            ff = get_ffmpeg_exe()
        except (ImportError, RuntimeError) as exc:
            raise ValueError("FFmpeg missing. Pass --ffmpeg PATH or set FFMPEG_BINARY.") from exc
    return ff


def _atomic_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.json")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _load_checkpoint(cp_path: Path) -> dict:
    if cp_path.exists():
        try:
            data = json.loads(cp_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("completed_clips"), dict):
                if not isinstance(data.get("completed_outputs"), dict):
                    data["completed_outputs"] = {}
                data["completed_clips"] = {
                    k: v for k, v in data["completed_clips"].items()
                    if isinstance(v, dict) and isinstance(v.get("source_indices"), list)
                    and isinstance(v.get("sha256"), str)
                }
                return data
        except (OSError, ValueError):
            pass
    return {"schema": 1, "completed_clips": {}, "completed_outputs": {}, "history": []}


def file_digest(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        return digest.hexdigest()


def seam_inputs(left, right, before):
    """Hold hidden edge handles. Never replay an already emitted source interval."""
    after = len(left) - before
    return (np.concatenate([left[-before:], np.repeat(left[-1:], after, axis=0)]),
            np.concatenate([np.repeat(right[:1], before, axis=0), right[:after]]))


def effective_transition(clip, lighting):
    tr = clip.get("transition_in") or {}
    if not lighting_enabled(clip, lighting) and tr.get("type") in {
            "light_leak_wipe", "optical_bloom", "anamorphic_flare", "match_flash"}:
        if tr.get("type") == "match_flash":
            return {"type":"hard_cut", "frames":0, "direction":"none"}
        return {"type":"luma_dissolve", "frames":tr["frames"], "direction":"none"}
    return tr


def lighting_enabled(clip, requested):
    return bool(requested and clip.get("revised", True))


def check_timeline(tl, width, height):
    if min(width, height) < 2 or width % 2 or height % 2:
        raise ValueError("H.264 dimensions must be positive and even")
    if not 0 < float(tl["fps"]) <= 240 or not tl["clips"]:
        raise ValueError("Invalid fps or empty timeline")
    cursor = 0
    for clip in tl["clips"]:
        if type(clip["frames"]) is not int or clip["out_frame_start"] != cursor or clip["frames"] < 1:
            raise ValueError("Non-contiguous edit")
        cursor += clip["frames"]
        if clip.get("keep_ranges"):
            windows = timelines._keep_windows(clip["keep_ranges"], tl["window_start"], tl["fps"], tl["total_frames"])
            if (not all(clip["out_frame_start"] <= lo < hi <= cursor for lo, hi, _ in windows)
                    or any("shot" in r and r["shot"] != clip["shot"] for _, _, r in windows)
                    or clip["frames"] != clip["take_frames"]
                    or clip["speed_ramp"]["mode"] != "constant_1x"
                    or clip["composite"]["type"] != "single"):
                raise ValueError("Invalid protected clip. Rebuild this plan with --keep-ranges.")
        if clip["out_frame_end"] != cursor:
            raise ValueError("Clip end does not match duration")
        for layer in [clip, *(clip.get("composite_sources") or [])]:
            if (type(layer["take_frames"]) is not int or layer["take_frames"] < 1
                    or not 0 <= layer["src_start"] < layer["src_end"] < float("inf")):
                raise ValueError("Invalid source span")
    if cursor != tl["total_frames"]:
        raise ValueError("Timeline frame count mismatch")



def _review_keep(clip, frames, win_start, fps):
    """Flag discontinuities already present in the footage. Never cut or rewrite them."""
    if not clip.get("keep_ranges"):
        return []
    start = clip["out_frame_start"]
    review = []
    for local in range(1, len(frames)):
        if optical_flow._is_hard_cut_pair(frames[local - 1], frames[local]):
            frame = start + local
            inside = any(round((r["start"] - win_start) * fps) < frame <
                         round((r["end"] - win_start) * fps) for r in clip["keep_ranges"])
            review.append({"shot": clip["shot"], "out_frame": frame,
                           "song_s": round(win_start + frame / fps, 5), "inside_range": inside})
    return review


def _index_digest(indices):
    return hashlib.sha256(json.dumps(indices, separators=(",", ":")).encode("ascii")).hexdigest()


def _cache_valid(entry, clip, path):
    idx = entry.get("source_indices")
    n, m = clip["frames"], clip["take_frames"]
    if not isinstance(idx, list) or not idx or len(idx) != n or entry.get("frames") != n:
        return False
    if any(type(i) is not int or i < 0 or i >= m for i in idx) or idx[0] or any(a>b for a,b in zip(idx,idx[1:])):
        return False
    if n == m and idx != list(range(n)):
        return False
    return (entry.get("index_digest") == _index_digest(idx) and path.is_file()
            and file_digest(path) == entry.get("sha256"))


def _override_cadence(timeline, choice):
    if choice:
        for clip in timeline["clips"]:
            if clip.get("revised", True):
                ramp = clip.get("speed_ramp") or {}
                clip["speed_ramp"] = dict(ramp, cadence=choice)
                for field in ("source_indices", "layer_source_indices", "sampling_revision"):
                    clip.pop(field, None)



def _clip_cache_key(clip: dict, video_src: Path, width: int, height: int, fps: float, crf: int,
                    lighting_fx: bool = False, pipeline: str = "") -> str:
    st = video_src.stat()
    clean_clip = timebase.strip_diagnostic_keys_for_cache(clip)
    payload = {
        "sig": timelines.clip_signature(clean_clip),
        "revision": 160 if clip.get("keep_ranges") else 153, "pipeline": pipeline,
        "source_path": str(video_src.resolve()), "mtime": st.st_mtime_ns,
        "src_size": st.st_size,
        "w": width,
        "h": height,
        "fps": float(fps),
        "crf": crf,
        "lighting_fx": (clip.get("lighting_fx") or {}) if lighting_enabled(clip, lighting_fx) else None,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:20]


def _render_clip_frames(ff: str, video_src: Path, clip: dict, width: int, height: int,
                        fps: float, meta: dict, use_gpu: bool = True,
                        lighting_fx: bool = False) -> tuple[np.ndarray, int]:
    """Decode & process one clip (HW decode + stray edge-flash cleaning + speed ramp + GPU split-screen/mask + opt-in Halation)."""
    take_f = max(1, int(clip["take_frames"]))
    out_f = max(1, int(clip["frames"]))
    raw_frames = effects.decode_frames_rgb24(
        ff, video_src, float(clip["src_start"]), take_f, fps, width, height, meta, use_hw_decode=use_gpu,
        pad_short=not bool(clip.get("keep_ranges")),
    )
    # A one-frame expression at a protected edge is intentional until reviewed.
    edge_flashes = 0
    if not clip.get("keep_ranges"):
        raw_frames, edge_flashes = effects.clean_clip_edges(raw_frames)
    rmp = clip.get("speed_ramp") or {}
    indices = effects.frame_indices(out_f, len(raw_frames), str(rmp.get("mode", "constant_1x")),
                                    float(rmp.get("peak", 1.0)), raw_frames, cadence=rmp.get("cadence", "balanced"))
    clip["source_indices"] = indices.tolist()
    primary = raw_frames if len(raw_frames) == out_f else raw_frames[indices]
    del raw_frames  # A retime can leave a second full UHD stack alive.
    comp = clip.get("composite") or {"type": "single"}
    comp_type = str(comp.get("type", "single"))
    extras_frames = []
    if comp_type != "single":
        for ex in clip.get("composite_sources") or []:
            ef = effects.decode_frames_rgb24(
                ff, video_src, float(ex["src_start"]), max(1, int(ex.get("take_frames", out_f))),
                fps, width, height, meta, use_hw_decode=use_gpu
            )
            ef, ex_flashes = effects.clean_clip_edges(ef)
            edge_flashes += ex_flashes
            extras_frames.append(effects.apply_speed_ramp(ef, out_f, "constant_1x", 1.0))
            del ef
        primary = effects.apply_composite(primary, extras_frames, comp_type, comp.get("params"), use_gpu=use_gpu)
        extras_frames.clear()
    if lighting_enabled(clip, lighting_fx):
        lfx = clip.get("lighting_fx") or {}
        primary = effects.apply_atmosphere_light(
            primary,
            halation=float(lfx.get("halation", 0.18)),
            vignette=float(lfx.get("vignette", 0.08)),
            warmth=float(lfx.get("warmth", 0.15)),
            use_gpu=use_gpu,
        )
    return primary, edge_flashes


def render_timeline_to_mp4(ff: str, timeline: dict, video_src: Path, audio_src: Path,
                           out_mp4: Path, cache_dir: Path, cp_path: Path,
                           width: int = 1280, height: int = 720, crf: int = 16,
                           resume: bool = False, lyrics_ass: Path | None = None,
                           lyrics_overlay_fn=None, dialogue_duck_spans: list[tuple[float, float]] | None = None,
                           simulate_interrupt_after: int | None = None,
                           use_gpu: bool = True, onnx_flow_backend=None,
                           lighting_fx: bool = False, source_audio: str = "off", proxy=None,
                           bounded_memory: bool = False, max_decode_chunk_frames: int = 24,
                           collect_memory_telemetry: bool = False, stem_mix=None) -> dict:
    """Render a timeline with default-ON OpenGL GLSL GPU Shader + HW decode/encode acceleration,
    clip-level SHA-256 caching, checkpointing/resume, multi-body/rotational optical-flow transitions,
    non-blocking kinetic lyrics, audio sync + ducking, and post-render QC."""
    tic = time.time()
    check_timeline(timeline, width, height)
    if out_mp4.resolve() in (video_src.resolve(), audio_src.resolve()):
        raise ValueError("Output must differ from input")
    fps = float(timeline["fps"])
    events = sound.bridge_events(timeline, source_audio)
    if stem_mix:
        events.extend(dict(e, media_uri=stem_mix[0][e["stem"]].resolve().as_uri()) for e in stem_mix[1])
    timeline["audio_events"] = events
    clips = timeline["clips"]
    clips_cache = cache_dir / "clips"
    clips_cache.mkdir(parents=True, exist_ok=True)
    meta = effects.probe_video_meta(ff, video_src)
    meta["proxy"] = proxy
    timeline["preview_proxy"] = bool(proxy)
    hw_pipe = gpu_shader.detect_hw_pipeline(ff, disable_hw=not use_gpu)
    gpu_svc = gpu_shader.get_gpu_service() if use_gpu else None
    gpu_frames_start = gpu_svc.frames_processed if (gpu_svc and gpu_svc.available) else 0

    cp = _load_checkpoint(cp_path) if resume else {"schema": 1, "completed_clips": {}, "completed_outputs": {}, "history": []}
    if not resume and cp_path.exists():
        # Reuse existing content-addressed clip cache across partial revisions!
        old_cp = _load_checkpoint(cp_path)
        cp["completed_clips"] = dict(old_cp.get("completed_clips") or {})

    reused_clips = 0
    rebuilt_clips = 0
    edge_flashes_cleaned = 0
    auto_flow_transitions = 0
    rendered_paths: list[Path] = []
    mem_tracker = None
    if bounded_memory or collect_memory_telemetry:
        import memory_streaming
        mem_tracker = memory_streaming.MemoryTelemetry(
            bounded_memory=bounded_memory, max_decode_chunk_frames=max_decode_chunk_frames
        )

    # Stage 1: Materialize every clip into content-addressed cache (parallel 4-worker decode/encode for speed,
    # sequential only when testing deterministic --simulate-interrupt-after!).
    missing_jobs = []
    queued = set()
    pipeline = "|".join([hw_pipe["hw_decode"], hw_pipe["hw_encode"], hw_pipe["gpu_shader"]["backend"]])
    if bounded_memory:
        if max_decode_chunk_frames < 1:
            raise ValueError("Expected a positive decode chunk size")
        # A proxy may choose different cels. Never import these decisions into a full render.
        pipeline += "|bounded-probe-v2"
    rendered_paths = [Path()] * len(clips)
    if proxy:
        pipeline += "|" + proxy["path"].name
    for idx, c in enumerate(clips):
        c["lighting_applied"] = lighting_enabled(c, lighting_fx)
        namespace = pipeline
        if bounded_memory and (c.get("composite") or {}).get("type","single") != "single":
            namespace += "|layer-stream-v1"
        ckey = _clip_cache_key(c, video_src, width, height, fps, crf, lighting_fx, namespace)
        cpath = clips_cache / f"clip-{ckey}.mp4"
        rendered_paths[idx] = cpath
        entry = cp["completed_clips"].get(ckey, {})
        if ckey in queued or _cache_valid(entry, c, cpath):
            reused_clips += 1
        else:
            queued.add(ckey)
            missing_jobs.append((idx, c, ckey, cpath))

    def save_clip(result):
        nonlocal edge_flashes_cleaned, rebuilt_clips
        idx, c, ckey, cpath, flashes = result
        edge_flashes_cleaned += flashes
        rebuilt_clips += 1
        cp["completed_clips"][ckey] = {
            "clip_id": c["clip_id"], "shot": c["shot"], "path": cpath.name,
            "frames": int(c["frames"]), "sha256": file_digest(cpath), "source_indices": c["source_indices"],
            "index_digest": _index_digest(c["source_indices"])}
        cp["status"] = "in_progress"
        _atomic_json(cp_path, cp)

    def build_one(job):
        idx, c, ckey, cpath = job
        if bounded_memory:
            import memory_streaming
            flashes, used_bounded = memory_streaming.build_clip_bounded(
                ff, video_src, c, width, height, fps, meta, cpath, crf,
                use_gpu=use_gpu, lighting_fx=lighting_fx,
                chunk_frames=max_decode_chunk_frames, tracker=mem_tracker,
            )
            if used_bounded:
                return idx, c, ckey, cpath, flashes
        frames, flashes = _render_clip_frames(
            ff, video_src, c, width, height, fps, meta, use_gpu=use_gpu, lighting_fx=lighting_fx)
        if mem_tracker is not None:
            mem_tracker.add_decoded(len(frames))
            mem_tracker.sample_python()
        effects.encode_rgb_clip_atomic(ff, frames, cpath, fps=fps, crf=crf, use_hw_encode=use_gpu)
        if mem_tracker is not None:
            mem_tracker.add_encoded(len(frames))
            mem_tracker.sample_python()
        return idx, c, ckey, cpath, flashes

    if missing_jobs:
        if simulate_interrupt_after is not None:
            for job in missing_jobs:
                if rebuilt_clips >= simulate_interrupt_after:
                    cp.update(status="interrupted", pending_clip_index=job[0])
                    _atomic_json(cp_path, cp)
                    raise InterruptedError("Checkpoint interruption. Re-run with --resume.")
                save_clip(build_one(job))
        elif bounded_memory:
            for job in missing_jobs:
                save_clip(build_one(job))
        else:
            # Bound concurrent full RGB stacks. UHD and long cuts serialize.
            peak = max(max(c["take_frames"], c["frames"]) *
                       (4 + len(c.get("composite_sources") or [])) for _, c, _, _ in missing_jobs)
            workers = max(1, min(4, len(missing_jobs), (1536 << 20) // (width * height * 3 * peak)))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                for future in as_completed([pool.submit(build_one, job) for job in missing_jobs]):
                    save_clip(future.result())
    for c, path in zip(clips, rendered_paths):
        c.pop("motion_probe", None)
        c["source_indices"] = cp["completed_clips"][path.stem[5:]]["source_indices"]
        c["layer_source_indices"] = [
            effects.frame_indices(c["frames"], ex["take_frames"], "constant_1x", 1.).tolist()
            for ex in (c.get("composite_sources") or [])]
        c["sampling_revision"] = 160 if c.get("keep_ranges") else 153
        c["render_transition"] = {"type": "hard_cut", "frames": 0, "direction": "none"}

    # Keep transitions clean & exact frame-preserving (overlap trimmed from clip A tail & clip B head -> exact total_frames).
    win_start = float(timeline["window_start"])
    win_dur = timeline["total_frames"] / fps
    total_frames = int(timeline["total_frames"])

    # Stream directly into FFmpeg master encoder via rawvideo pipe (low peak memory + zero chroma-siting glitches!)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_mp4 = out_mp4.with_suffix(".tmp.mp4")

    # Audio filter: exact window extract + smooth optional dialogue ducking + clean fades
    manual = [(max(0., a-win_start), min(win_dur, b-win_start)) for a, b in (dialogue_duck_spans or [])
              if a < b and b > win_start and a < win_start + win_dur]
    if source_audio == "center" and events:
        probe = sp.run([ff, "-hide_banner", "-protocol_whitelist", "file,pipe", "-i", str(video_src.resolve())],
                       stderr=sp.PIPE)
        first = next((x for x in probe.stderr.decode("utf8", "replace").splitlines() if "Audio:" in x), "")
        if not any(x in first for x in ("5.1", "7.1", "3.0", "3.1", "FC")):
            raise ValueError("No verified center channel on the first audio stream. Use --source-audio mix.")
    mix_args = sound.mix_args(video_src, events, fps, win_dur, manual, stems=stem_mix[0] if stem_mix else None)

    use_hw_master = bool(use_gpu and width >= 640 and height >= 360 and hw_pipe["hw_encode"] != "libx264")
    master_enc_name = hw_pipe["hw_encode"] if use_hw_master else "libx264"
    master_enc_args = (
        list(hw_pipe["hw_encode_args"])
        if use_hw_master else ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf)]
    )
    master_pix = hw_pipe.get("hw_encode_pix_fmt", "yuv420p") if use_hw_master else "yuv420p"

    vf_parts = [
        "scale=in_range=full:out_range=tv:out_color_matrix=bt709",
    ]
    if lyrics_ass is not None and lyrics_ass.exists():
        ass_esc = lyrics_ass.resolve().as_posix().replace(":", r"\:")
        vf_parts.append(f"ass='{ass_esc}'")
    fade_n = min(10, max(2, total_frames // 20))
    vf_parts.append(f"fade=t=in:n={fade_n},fade=t=out:s={max(0, total_frames - fade_n)}:n={fade_n}")
    vf_parts.append(f"format={master_pix},setsar=1")
    vf = ",".join(vf_parts)

    enc_cmd = [
        ff, "-y", "-hide_banner", "-loglevel", "error", "-nostdin",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", f"{fps:.6f}", "-i", "-",
        "-protocol_whitelist", "file,pipe", "-ss", f"{win_start:.5f}", "-t", f"{win_dur:.7f}", "-i", str(audio_src.resolve()),
        *mix_args, "-vf", vf, "-r", f"{fps:.6f}",
        *master_enc_args, "-g", str(max(24, int(round(fps * 4)))),
        "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709", "-color_range", "tv",
        "-video_track_timescale", str(int(round(fps * 1000))),
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
        "-movflags", "+faststart",
        str(tmp_mp4),
    ]

    def _read_cached_rgb(p: Path, expect_n: int) -> np.ndarray:
        raw = sp.check_output([
            ff, "-nostdin", "-hide_banner", "-v", "error", "-i", str(p),
            "-vf", f"scale={width}:{height},format=rgb24", "-frames:v", str(expect_n),
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ])
        fb = width * height * 3
        got = len(raw) // fb
        if got != expect_n:
            raise ValueError(f"Incomplete clip cache {p.name}: {got}/{expect_n}")
        return np.frombuffer(raw, dtype=np.uint8).reshape(got, height, width, 3)

    # Pre-load sliding pair of clips so transitions blend seamlessly without holding whole movie in RAM!
    def stream_master(command):
        nonlocal auto_flow_transitions
        auto_flow_transitions = 0
        proc = sp.Popen(command, stdin=sp.PIPE)
        written_frames = 0
        prev_tail: np.ndarray | None = None
        prev_withheld = 0
        last_emitted_frame: np.ndarray | None = None

        def _emit_frame(frame_rgb: np.ndarray):
            nonlocal written_frames, last_emitted_frame
            out_fr = frame_rgb
            if lyrics_overlay_fn is not None:
                t_abs = win_start + written_frames / fps
                prev_ref = last_emitted_frame if last_emitted_frame is not None else out_fr
                out_fr = lyrics_overlay_fn(out_fr, prev_ref, t_abs, written_frames)
            proc.stdin.write(memoryview(np.ascontiguousarray(out_fr)).cast("B"))
            last_emitted_frame = frame_rgb
            written_frames += 1

        try:
            if bounded_memory:
                import memory_streaming
                for idx, (c, cp_file) in enumerate(zip(clips, rendered_paths)):
                    clip_n = int(c["frames"])
                    in_tr = effective_transition(c, lighting_fx)
                    has_in_tr = bool(prev_tail is not None and prev_withheld > 0 and in_tr.get("type") not in (None, "hard_cut"))
                    in_tr_len = min(len(prev_tail), clip_n) if has_in_tr else 0
                    body_start = max(0, in_tr_len - prev_withheld) if has_in_tr else 0
                    post_len = clip_n - body_start

                    if not has_in_tr and prev_tail is not None and prev_withheld > 0:
                        for fi in range(prev_withheld):
                            _emit_frame(prev_tail[-prev_withheld + fi])
                        prev_tail = None
                        prev_withheld = 0

                    next_tr = effective_transition(clips[idx + 1], lighting_fx) if idx + 1 < len(clips) else None
                    next_tr_f = 0
                    if next_tr and next_tr.get("type") not in (None, "hard_cut"):
                        next_tr_f = min(int(next_tr.get("frames", 0)), post_len // 2, int(clips[idx + 1]["frames"]) // 3)
                    use_next_tr = bool(next_tr_f >= 2 and post_len > next_tr_f)
                    half_a = (next_tr_f // 2) if use_next_tr else 0
                    emit_limit = (post_len - half_a) if use_next_tr else post_len
                    tail_keep_from = (post_len - next_tr_f) if use_next_tr else post_len

                    dec_cmd = [
                        ff, "-nostdin", "-hide_banner", "-v", "error", "-i", str(cp_file),
                        "-vf", f"scale={width}:{height},format=rgb24", "-frames:v", str(clip_n),
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
                    ]
                    head_arr = np.empty((body_start, height, width, 3), dtype=np.uint8)
                    seam_emitted = not has_in_tr
                    tail_buf = np.empty((next_tr_f, height, width, 3), dtype=np.uint8) if use_next_tr else None
                    keep_review: list[dict] = []
                    prev_raw_for_keep: np.ndarray | None = None
                    raw_i = 0

                    def _process_post_frame(post_idx: int, fr: np.ndarray):
                        if post_idx < emit_limit:
                            _emit_frame(fr)
                        if use_next_tr and post_idx >= tail_keep_from:
                            tail_buf[post_idx - tail_keep_from] = fr

                    for chunk in memory_streaming.iter_decoded_rgb_chunks(
                        dec_cmd, width, height, clip_n,
                        chunk_frames=max_decode_chunk_frames, tracker=mem_tracker, pad_short=False,
                    ):
                        for fi in range(len(chunk)):
                            fr = chunk[fi]
                            if c.get("keep_ranges"):
                                if prev_raw_for_keep is not None and optical_flow._is_hard_cut_pair(prev_raw_for_keep, fr):
                                    g_frame = c["out_frame_start"] + raw_i
                                    inside = any(
                                        round((r["start"] - win_start) * fps) < g_frame < round((r["end"] - win_start) * fps)
                                        for r in c["keep_ranges"]
                                    )
                                    keep_review.append({
                                        "shot": c["shot"], "out_frame": g_frame,
                                        "song_s": round(win_start + g_frame / fps, 5), "inside_range": inside,
                                    })
                                prev_raw_for_keep = fr

                            if not seam_emitted:
                                head_arr[raw_i] = fr
                                if raw_i + 1 == body_start:
                                    tr_type = str(in_tr.get("type", "luma_dissolve"))
                                    tr_dir = str(in_tr.get("direction", "left"))
                                    if tr_dir == "auto":
                                        mv = optical_flow.analyze_clip_motion(
                                            prev_tail[-in_tr_len:], onnx_backend=onnx_flow_backend, use_gpu=use_gpu
                                        )
                                        mc = mv["motion_class"]
                                        if mc in ("rotate_cw", "rotate_ccw"):
                                            tr_type, tr_dir = "spin_whip", mv["direction"]
                                        elif mc in ("zoom_in", "zoom_out"):
                                            tr_type, tr_dir = "zoom_blur", mv["direction"]
                                        elif mc == "opposing_multi":
                                            tr_type, tr_dir = "motion_push", "diag"
                                        else:
                                            tr_dir = mv["direction"] if mv["direction"] in ("left", "right", "up", "down") else ("left" if idx % 2 == 0 else "right")
                                        auto_flow_transitions += 1
                                        c["motion_probe"] = mv
                                        if mv["confidence"] < 0.12:
                                            tr_type, tr_dir = "luma_dissolve", "none"
                                    c["render_transition"] = dict(type=tr_type, direction=tr_dir, frames=in_tr_len)
                                    # Same hidden handles and shutter phase as seam_inputs, one pair at a time.
                                    for si in range(in_tr_len):
                                        li = min(in_tr_len - 1, in_tr_len - prev_withheld + si)
                                        ri = max(0, si - prev_withheld)
                                        seam = effects.apply_transition_seam(
                                            prev_tail[li:li+1], head_arr[ri:ri+1],
                                            tr_type, tr_dir, use_gpu=use_gpu,
                                            onnx_flow_backend=onnx_flow_backend,
                                            phase_start=si, phase_count=in_tr_len,
                                        )
                                        _emit_frame(seam[0])
                                    seam_emitted = True
                                    prev_tail = None
                                    prev_withheld = 0
                                    del head_arr, seam
                            else:
                                _process_post_frame(raw_i - body_start, fr)
                            raw_i += 1
                        if mem_tracker is not None:
                            mem_tracker.sample_child_pid(proc.pid)
                            mem_tracker.sample_python()

                    if c.get("keep_ranges"):
                        c["review_keep"] = keep_review
                    if use_next_tr and tail_buf is not None:
                        prev_tail = tail_buf
                        prev_withheld = half_a
                    else:
                        prev_tail = None
                        prev_withheld = 0
                    prev_raw_for_keep = None

                if prev_tail is not None and prev_withheld > 0:
                    for fi in range(prev_withheld):
                        _emit_frame(prev_tail[-prev_withheld + fi])
            else:
                for idx, (c, cp_file) in enumerate(zip(clips, rendered_paths)):
                    cur = _read_cached_rgb(cp_file, int(c["frames"]))
                    if mem_tracker is not None:
                        mem_tracker.add_decoded(len(cur))
                        mem_tracker.sample_child_pid(proc.pid)
                        mem_tracker.sample_python()
                    if c.get("keep_ranges"):
                        c["review_keep"] = _review_keep(c, cur, win_start, fps)
                    in_tr = effective_transition(c, lighting_fx)
                    emit_chunks = []
                    if prev_tail is not None and prev_withheld > 0 and in_tr.get("type") not in (None, "hard_cut"):
                        tr_len = min(len(prev_tail), len(cur))
                        tr_type = str(in_tr.get("type", "luma_dissolve"))
                        tr_dir = str(in_tr.get("direction", "left"))
                        if tr_dir == "auto":
                            mv = optical_flow.analyze_clip_motion(prev_tail[-tr_len:], onnx_backend=onnx_flow_backend, use_gpu=use_gpu)
                            mc = mv["motion_class"]
                            if mc in ("rotate_cw", "rotate_ccw"):
                                tr_type, tr_dir = "spin_whip", mv["direction"]
                            elif mc in ("zoom_in", "zoom_out"):
                                tr_type, tr_dir = "zoom_blur", mv["direction"]
                            elif mc == "opposing_multi":
                                tr_type, tr_dir = "motion_push", "diag"
                            else:
                                tr_dir = mv["direction"] if mv["direction"] in ("left", "right", "up", "down") else ("left" if idx % 2 == 0 else "right")
                            auto_flow_transitions += 1
                            c["motion_probe"] = mv
                            if mv["confidence"] < 0.12:
                                tr_type, tr_dir = "luma_dissolve", "none"
                        c["render_transition"] = dict(type=tr_type, direction=tr_dir, frames=tr_len)
                        seam = effects.apply_transition_seam(
                            *seam_inputs(prev_tail, cur, prev_withheld),
                            tr_type, tr_dir, use_gpu=use_gpu, onnx_flow_backend=onnx_flow_backend,
                        )
                        emit_chunks.append(seam)
                        body_start = max(0, tr_len - prev_withheld)
                        cur = cur[body_start:]
                        prev_tail = None
                        prev_withheld = 0
                    elif prev_tail is not None and prev_withheld > 0:
                        emit_chunks.append(prev_tail[-prev_withheld:])
                        prev_tail = None
                        prev_withheld = 0

                    next_tr = effective_transition(clips[idx + 1], lighting_fx) if idx + 1 < len(clips) else None
                    next_tr_f = 0
                    if next_tr and next_tr.get("type") not in (None, "hard_cut"):
                        next_tr_f = min(int(next_tr.get("frames", 0)), len(cur) // 2, int(clips[idx + 1]["frames"]) // 3)

                    if next_tr_f >= 2 and len(cur) > next_tr_f:
                        half_a = next_tr_f // 2
                        emit_chunks.append(cur[:-half_a])
                        prev_tail = cur[-next_tr_f:].copy()
                        prev_withheld = half_a
                    else:
                        emit_chunks.append(cur)
                        prev_tail = None
                        prev_withheld = 0

                    for blk in emit_chunks:
                        for fi in range(len(blk)):
                            frame_rgb = blk[fi]
                            if lyrics_overlay_fn is not None:
                                t_abs = win_start + written_frames / fps
                                prev_ref = blk[fi - 1] if fi > 0 else frame_rgb
                                frame_rgb = lyrics_overlay_fn(frame_rgb, prev_ref, t_abs, written_frames)
                            proc.stdin.write(memoryview(np.ascontiguousarray(frame_rgb)).cast("B"))
                            written_frames += 1
                    cur = blk = frame_rgb = prev_ref = seam = None
                    emit_chunks.clear()

                if prev_tail is not None and prev_withheld > 0:
                    rem = prev_tail[-prev_withheld:]
                    for fi in range(len(rem)):
                        frame_rgb = rem[fi]
                        if lyrics_overlay_fn is not None:
                            t_abs = win_start + written_frames / fps
                            prev_ref = rem[fi - 1] if fi > 0 else frame_rgb
                            frame_rgb = lyrics_overlay_fn(frame_rgb, prev_ref, t_abs, written_frames)
                        proc.stdin.write(memoryview(np.ascontiguousarray(frame_rgb)).cast("B"))
                        written_frames += 1
        except BrokenPipeError:
            pass
        finally:
            if mem_tracker is not None:
                mem_tracker.sample_child_pid(proc.pid)
                mem_tracker.sample_python()
            try:
                proc.stdin.close()
            except BrokenPipeError:
                pass
            rc = proc.wait()
        return rc, written_frames

    rc, written_frames = stream_master(enc_cmd)
    retry = bool(rc and use_hw_master)
    if retry:
        first_arg = enc_cmd.index("-c:v")
        enc_cmd[first_arg:enc_cmd.index("-g", first_arg)] = ["-c:v","libx264","-preset","veryfast","-crf",str(crf)]
        enc_cmd[enc_cmd.index("-vf")+1] = vf.replace("format="+master_pix, "format=yuv420p")
        master_enc_name = "libx264"
        rc, written_frames = stream_master(enc_cmd)
    if rc or written_frames != total_frames or not tmp_mp4.exists():
        tmp_mp4.unlink(missing_ok=True)
        raise RuntimeError(f"Master failed rc={rc}, frames={written_frames}/{total_frames}")

    # Post-render QC: -xerror decode + blackdetect + ebur128 loudness
    qc_run = sp.run([
        ff, "-hide_banner", "-xerror", "-nostdin", "-i", str(tmp_mp4),
        "-vf", "scale=160:90:flags=area,blackdetect=d=0.35:pic_th=0.98:pix_th=0.05",
        "-af", "ebur128=peak=true:framelog=verbose", "-nostats", "-f", "null", "-",
    ], stderr=sp.PIPE, check=True)
    os.replace(tmp_mp4, out_mp4)
    qc_log = qc_run.stderr.decode("utf-8", errors="replace")
    blacks = [ln for ln in qc_log.splitlines() if "blackdetect" in ln]
    lufs = None
    peak_db = None
    for ln in qc_log.splitlines():
        if "I:" in ln and "LUFS" in ln:
            try:
                lufs = float(ln.split("I:")[1].split("LUFS")[0].strip())
            except ValueError:
                pass
        if "Peak:" in ln and "dBFS" in ln:
            try:
                peak_db = float(ln.split("Peak:")[1].split("dBFS")[0].strip())
            except ValueError:
                pass

    gpu_frames_done = (gpu_svc.frames_processed - gpu_frames_start) if (gpu_svc and gpu_svc.available) else 0
    j_l_cuts = sum(1 for c in clips if (c.get("audio_bridge") or {}).get("type") in ("j_cut", "l_cut"))
    stats = {
        "output": str(out_mp4.name),
        "frames_written": written_frames,
        "expected_frames": total_frames,
        "duration_s": round(written_frames / fps, 4),
        "reused_clips": reused_clips,
        "rebuilt_clips": rebuilt_clips,
        "edge_flashes_cleaned": edge_flashes_cleaned,
        "review_keep": [row for c in clips for row in c.get("review_keep", [])],
        "auto_flow_transitions": auto_flow_transitions,
        "j_l_cut_bridges": j_l_cuts,
        "mixed_bridges": len(events) - (len(stem_mix[1]) if stem_mix else 0), "source_audio": source_audio,
        "lighting_fx_enabled": any(c["lighting_applied"] for c in clips),
        "lit_clips": sum(c["lighting_applied"] for c in clips),
        "master_cpu_retry": retry, "decode_cpu_retries": meta.get("cpu_retries", 0),
        "gpu_shader_backend": gpu_svc.info.get("backend", "cpu_fallback") if gpu_svc else "cpu_disabled",
        "gpu_renderer": gpu_svc.info.get("gl_renderer", "") if gpu_svc else "",
        "gpu_shader_frames": gpu_frames_done,
        "hw_decode": "proxy_cpu" if proxy else hw_pipe["hw_decode"],
        "preview_proxy": bool(proxy), "proxy_reused": bool(proxy and proxy["reused"]),
        "hw_encode": master_enc_name,
        "auto_flow_probes": sorted({c["motion_probe"]["backend"] for c in clips if c.get("motion_probe")}),
        "optical_flow_backend": (
            f"onnx_{onnx_flow_backend.runtime}_{onnx_flow_backend.provider}"
            if onnx_flow_backend
            else ("gpu_glsl_lk_ransac+fourier_mellin" if (gpu_svc and gpu_svc.available) else "numpy_lk_ransac+fourier_mellin")
        ),
        "total_clips": len(clips),
        "blackdetect_hits": len(blacks),
        "integrated_lufs": lufs,
        "true_peak_dbfs": peak_db,
        "elapsed_s": round(time.time() - tic, 2),
        "size_bytes": out_mp4.stat().st_size,
    }
    if mem_tracker is not None:
        stats["memory_telemetry"] = mem_tracker.to_dict(cache_hits=reused_clips, cache_misses=rebuilt_clips)
    cp["status"] = "completed"
    cp["completed_outputs"][out_mp4.name] = stats
    _atomic_json(cp_path, cp)
    return stats


def generate_preview_report_html(out_dir: Path, summary: dict, plans: dict[str, dict],
                                 lang: str = "zh", filename: str = "preview_report.html",
                                 ff: str | None = None) -> Path:
    """Delegate cleanly to `preview_server.build_preview_dashboard_html` (posters, filmstrips, sync bar & `.bat` launcher)."""
    return preview_server.build_preview_dashboard_html(
        out_dir, summary, plans, ff=ff, lang=lang, filename=filename
    )


def _consent(a) -> bool:
    if a.approved == "edit":
        return True
    if not sys.stdin.isatty():
        return False
    prompts = {
        "en": "Run local MAD timeline planning and video rendering on the authorized files? (No AI image gen, no quality enhancement) [y/N] ",
        "ja": "許可された素材でローカル編集・試作レンダリングを実行しますか？（AI 画像生成・画質補正はオフ）[y/N] ",
        "zh": "是否对已授权的本地素材执行自动剪辑与预览渲染？（默认禁用 AI 生图与画质增强）[y/N] ",
    }
    try:
        ans = input(prompts[a.lang]).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return ans in ("y", "yes", "是", "はい")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Anime MAD Editor v1.6.0 GPU-Accelerated Auto-Edit, LK+RANSAC Optical Flow, Narrative Pacing & Lighting Craft Engine")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_common(sp_p):
        sp_p.add_argument("--music-analysis", type=Path, required=True, help="Path to music analysis.json")
        sp_p.add_argument("--shots-analysis", type=Path, required=True, help="Path to shots analysis.json")
        sp_p.add_argument("--video", type=Path, required=True, help="Authorized local video source")
        sp_p.add_argument("--audio", type=Path, required=True, help="Authorized local music source")
        sp_p.add_argument("--out", type=Path, required=True, help="Project output directory")
        sp_p.add_argument("--fps", type=float, default=24.0)
        sp_p.add_argument("--width", type=int, default=1280)
        sp_p.add_argument("--height", type=int, default=720)
        sp_p.add_argument("--crf", type=int, default=16)
        sp_p.add_argument("--lang", choices=("en", "ja", "zh"), default="zh")
        sp_p.add_argument("--ffmpeg", help="Explicit FFmpeg binary path")
        sp_p.add_argument("--approved", choices=("edit",), help="Explicit opt-in approval")
        sp_p.add_argument("--resume", action="store_true", help="Resume from checkpoint.json skipping completed cached clips")
        sp_p.add_argument("--lyrics", type=Path, help="Optional lyrics file (.lrc/.srt/.json) for non-blocking kinetic lyrics")
        sp_p.add_argument("--reserve-bottom", action="store_true", help="Reserve the bottom band for existing captions")
        sp_p.add_argument("--occlusion", action="store_true", help="Enable offline foreground subject occlusion for lyrics")
        sp_p.add_argument("--local-contrast-review", action="store_true",
                          help="Export opt-in per-glyph/region local readability diagnostic (report-only, does not alter render)")
        sp_p.add_argument("--local-contrast-full-scan", action="store_true",
                          help="Automatically enables --local-contrast-review and scans every output frame per cue up to --local-contrast-max-frames (gaps beyond budget reported explicitly)")
        sp_p.add_argument("--local-contrast-max-frames", type=int, default=240,
                          help="Per-cue frame budget for local readability review (default 240; exceeded frames logged in uncovered_frame_gaps)")
        sp_p.add_argument("--lighting-fx", action="store_true", help="Enable opt-in non-destructive GPU highlight Halation Glow & subtle vignette")
        sp_p.add_argument("--preview-proxy", action="store_true",
                          help="Build/reuse a local SDR proxy of the entire indexed range for review only")
        sp_p.add_argument("--source-audio", choices=("off", "mix", "center"), default="off",
                          help="Opt into real split edits from first source audio track (downmix or center)")
        sp_p.add_argument("--cadence", choices=("balanced", "preserve"),
                          help="Override retiming cadence (preserve protects one-frame cels, balanced evens holds)")
        sp_p.add_argument("--no-gpu", action="store_true", help="Disable default-ON OpenGL GLSL GPU Shader & FFmpeg hardware acceleration")
        sp_p.add_argument("--bounded-memory", action="store_true",
                          help="Enable opt-in bounded-memory chunked decode/render for long 4K shots (default OFF)")
        sp_p.add_argument("--max-decode-chunk-frames", type=int, default=24,
                          help="Chunk frame budget when --bounded-memory is active (default 24)")
        sp_p.add_argument("--flow-model", type=Path, help="Optional local ONNX deep optical flow model (NeuFlow v2 / RAFT / SEA-RAFT / GMFlow .onnx)")
        sp_p.add_argument("--flow-norm", choices=("auto", "zero_one", "neg_one_one", "raw_255"), default="auto",
                          help="Input normalization for --flow-model (auto: RAFT/SEA-RAFT->[-1,1], GMFlow->[0,255], NeuFlow->[0,1])")
        sp_p.add_argument("--simulate-interrupt-after", type=int, help=argparse.SUPPRESS)

    # 1. propose: generate A/B/C timelines + 3x15s sound previews + exchange files
    p_prop = sub.add_parser("propose", help="Auto-generate A/B/C timelines and render 3x15s sound previews")
    add_common(p_prop)
    p_prop.add_argument("--start", type=float, help="Optional audition start second")
    p_prop.add_argument("--end", type=float, help="Optional audition end second")
    p_prop.add_argument("--plans", nargs="+", choices=("A", "B", "C"), default=["A", "B", "C"])
    p_prop.add_argument("--no-render", action="store_true", help="Write timelines, text proposals & exchange files without rendering MP4")

    # 2. render: render one specific plan (A/B/C) or existing timeline JSON over custom/full range
    p_ren = sub.add_parser("render", help="Render a single plan or saved timeline JSON with checkpoint/resume")
    add_common(p_ren)
    p_ren.add_argument("--plan", choices=("A", "B", "C"), default="A")
    p_ren.add_argument("--timeline", type=Path, help="Existing timeline JSON to render")
    p_ren.add_argument("--start", type=float, help="Optional start second")
    p_ren.add_argument("--end", type=float, help="Optional end second")
    p_ren.add_argument("--output-name", default="render.mp4")

    for planner in (p_prop, p_ren):
        planner.add_argument("--keep-ranges", type=Path,
                             help="JSON array of uncut intervals (start/end in song seconds, optional reason and shot). New plans only.")

    # 3. revise: surgical partial revision & cross-plan hybrid remix!
    p_rev = sub.add_parser("revise", help="Surgical partial revision mixing A/B/C story, rhythm & subtitles")
    add_common(p_rev)
    p_rev.add_argument("--timeline", type=Path, required=True, help="Existing timeline JSON to revise")
    p_rev.add_argument("--revise-range", help="START-END seconds to rebuild (e.g. 30-45)")
    p_rev.add_argument("--story-plan", choices=("A", "B", "C"), help="Story/shot selection plan for revised range")
    p_rev.add_argument("--rhythm-plan", choices=("A", "B", "C"), help="Beat-cut & speed-ramp plan for revised range")
    p_rev.add_argument("--subtitle-plan", choices=("A", "B", "C"), help="Subtitle/lyric preset plan for revised range")
    p_rev.add_argument("--directive", help="Optional natural-language remix directive (ZH/JA/EN)")
    p_rev.add_argument("--output-name", default="revised.mp4")

    # 4. export-exchange: export .otio, .xml, .edl, .csv from an existing timeline JSON
    p_ex = sub.add_parser("export-exchange", help="Export editable .otio, .xml (FCP7/Premiere/Resolve), .edl, .csv")
    p_ex.add_argument("--timeline", type=Path, required=True)
    p_ex.add_argument("--out", type=Path, required=True)
    p_ex.add_argument("--video", default="")
    p_ex.add_argument("--audio", default="")
    p_ex.add_argument("--width", type=int, default=1920)
    p_ex.add_argument("--height", type=int, default=1080)
    p_ex.add_argument("--lang", choices=("en", "ja", "zh"), default="zh")
    p_ex.add_argument("--approved", choices=("edit",))

    # 5. check-gpu: zero-media live hardware diagnostic for Codex / Antigravity / CLI users!
    p_gpu = sub.add_parser("check-gpu", help="Verify live OpenGL GLSL GPU Shader, FFmpeg HW decode/encode, Optical Flow & ONNX Runtime")
    p_gpu.add_argument("--ffmpeg", help="Optional explicit FFmpeg binary path")
    p_gpu.add_argument("--out", type=Path, help="Optional directory to write viewable gpu_benchmark.html / .json / .txt")

    return p


def _prepare_v14_lyrics(a, timeline: dict, music_data: dict, out_dir: Path, ff: str, use_gpu: bool = True,
                        will_render: bool = True):
    """Integrate v1.6.0 GPU-accelerated non-blocking kinetic lyrics engine cleanly when --lyrics is supplied."""
    check_timeline(timeline, a.width, a.height)
    if a.proxy and abs(a.proxy["fps"] - timeline["fps"]) > .0001:
        raise ValueError("Use the timeline fps for --preview-proxy")
    if any(ch in str(timeline.get("plan_id","")) for ch in ("/", "\\", ":")):
        raise ValueError("Invalid plan identifier")
    if not getattr(a, "lyrics", None):
        timeline.pop("subtitle_ass", None)
        return None, None, None
    import local_readability
    import lyrics_engine
    rev_on, rev_full, rev_cap = local_readability.resolve_review_flags(
        getattr(a, "local_contrast_review", False),
        getattr(a, "local_contrast_full_scan", False),
        getattr(a, "local_contrast_max_frames", local_readability.DEFAULT_MAX_FRAMES_PER_CUE),
    )
    lyr_dir = out_dir / f"lyrics-{timeline['plan_id']}"
    lyr_dir.mkdir(parents=True, exist_ok=True)
    result = lyrics_engine.build_kinetic_lyrics_package(
        lyrics_path=a.lyrics,
        music_data=music_data,
        audio_path=a.audio,
        video_path=a.video,
        timeline=timeline,
        out_dir=lyr_dir,
        ffmpeg=ff,
        width=a.width,
        height=a.height,
        style_preset=timeline.get("subtitle_style", "kinetic_design"),
        reserve_bottom=a.reserve_bottom, use_gpu=use_gpu, proxy=a.proxy,
        enable_occlusion=bool(a.occlusion),
        lang=a.lang,
        local_contrast_review=rev_on,
        local_contrast_full_scan=rev_full,
        local_contrast_max_frames=rev_cap,
        defer_local_contrast_to_render_tap=bool(rev_on and will_render),
    )
    timeline["subtitle_ass"] = Path(result["ass_path"]).name
    ass_path = Path(result["ass_path"]) if result.get("ass_path") else None
    overlay_fn = None
    render_tap = None
    if rev_on and will_render and result.get("use_pixel_renderer"):
        render_tap = local_readability.LocalContrastRenderTap(
            result["aligned_cues"],
            timeline=timeline,
            width=a.width,
            height=a.height,
            font_map=result["font_map"],
            meta=result.get("video_meta"),
            enable_occlusion=bool(a.occlusion),
            out_dir=lyr_dir,
            render_diagnostic_fn=lyrics_engine.render_kinetic_cue_diagnostic,
            smootherstep_fn=effects.smootherstep,
            full_scan=rev_full,
            max_frames_per_cue=rev_cap,
        )
        result["_render_tap"] = render_tap
    elif rev_on and will_render and not result.get("use_pixel_renderer"):
        # Fallback if pixel renderer was inactive (e.g. empty cues)
        result["local_contrast_review"] = local_readability.run_local_contrast_review(
            result["aligned_cues"],
            video_path=a.video, timeline=timeline, ffmpeg=ff,
            width=a.width, height=a.height, font_map=result["font_map"],
            meta=result.get("video_meta"), enable_occlusion=bool(a.occlusion),
            out_dir=lyr_dir, render_diagnostic_fn=lyrics_engine.render_kinetic_cue_diagnostic,
            fg_mask_fn=lyrics_engine.compute_foreground_subject_mask,
            decode_frame_fn=effects.decode_frames_rgb24, smootherstep_fn=effects.smootherstep,
            full_scan=rev_full, max_frames_per_cue=rev_cap,
        )
    if result.get("use_pixel_renderer"):
        overlay_fn = lyrics_engine.create_frame_overlay_compositor(
            result["aligned_cues"],
            width=a.width,
            height=a.height,
            enable_occlusion=bool(a.occlusion),
            font_map=result["font_map"],
            use_gpu=use_gpu,
            render_tap=render_tap,
        )
        ass_path = None
    return ass_path, overlay_fn, result


def main() -> int:
    p = build_parser()
    a = p.parse_args()

    if a.cmd == "check-gpu":
        import ort_bridge
        gpu_svc = gpu_shader.get_gpu_service()
        ff = None
        try:
            ff = find_ffmpeg(getattr(a, "ffmpeg", None))
        except ValueError:
            ff = None
        hw_pipe = gpu_shader.detect_hw_pipeline(ff) if ff else {"hw_decode": "ffmpeg_missing", "hw_encode": "ffmpeg_missing", "gpu_shader": gpu_svc.info}
        glsl_val = gpu_shader.validate_glsl_with_glslang()
        ort_info = ort_bridge.probe_onnx_runtime()
        # Run a quick 20-frame 720p live GPU Shader smoke benchmark!
        bench = {}
        if gpu_svc.available:
            f0 = np.full((720, 1280, 3), (45, 70, 110), dtype=np.uint8)
            f1 = np.full((720, 1280, 3), (180, 110, 75), dtype=np.uint8)
            ov = np.zeros((720, 1280, 4), dtype=np.uint8)
            ov[560:640, 260:1020] = (255, 255, 255, 230)
            gpu_svc.blend_lyric(f0, ov, lyric_cache_key="chk", opacity=1.0)
            t0 = time.perf_counter()
            for _ in range(20):
                gpu_svc.blend_lyric(f0, ov, lyric_cache_key="chk", opacity=0.95)
            dt_lyr = max(1e-4, time.perf_counter() - t0)
            t1 = time.perf_counter()
            for _ in range(10):
                gpu_svc.render_transition_seam(f0[None], f1[None], "light_leak_wipe", "warm")
            dt_tr = max(1e-4, time.perf_counter() - t1)
            t2 = time.perf_counter()
            for _ in range(10):
                gpu_svc.render_atmosphere(f0, halation=0.24, vignette=0.10, warmth=0.25)
            dt_at = max(1e-4, time.perf_counter() - t2)
            bench = {
                "gpu_lyric_blend_720p_fps": round(20.0 / dt_lyr, 1),
                "gpu_light_leak_transition_720p_fps": round(10.0 / dt_tr, 1),
                "gpu_halation_atmosphere_720p_fps": round(10.0 / dt_at, 1),
            }
        diag = {
            "version": "1.6.0",
            "gpu_shader_active": bool(gpu_svc.available),
            "gpu_shader": gpu_svc.info,
            "glsl_shaders_count": 6,
            "transitions_count": len(gpu_shader.GPUShaderService.TRANSITION_MODES),
            "skill_version": "1.7.0-rc.1",
            "glsl_validation": {
                "available": glsl_val["available"], "validated": glsl_val["validated"],
                "checked_shader_count": len(glsl_val.get("shaders", {})),
                "checked_shaders": sorted(glsl_val.get("shaders", {})),
                "optional_shaders": ["highlight_rolloff.frag"],
                "count_scope": "glsl_shaders_count counts legacy core shaders only",
            },
            "ffmpeg_hw_decode": hw_pipe["hw_decode"],
            "ffmpeg_hw_encode": hw_pipe["hw_encode"],
            "ffmpeg_hw_encode_pix_fmt": hw_pipe.get("hw_encode_pix_fmt", "yuv420p"),
            "optical_flow_default": "gpu_glsl_lk_ransac+fourier_mellin" if gpu_svc.available else "numpy_lk_ransac+fourier_mellin",
            "onnx_runtime": ort_info,
            "live_smoke_benchmark": bench,
        }
        if getattr(a, "out", None):
            hw_flat = {
                "gpu_shader_backend": gpu_svc.info.get("backend", "cpu_fallback"),
                "gl_renderer": gpu_svc.info.get("gl_renderer", "N/A"),
                "gl_version": gpu_svc.info.get("gl_version", "N/A"),
                "glsl_version": gpu_svc.info.get("glsl_version", "N/A"),
                "hw_decode": hw_pipe["hw_decode"],
                "hw_encode": hw_pipe["hw_encode"],
                "onnx_runtime": f"{ort_info.get('runtime')} ({', '.join(ort_info.get('providers') or [])})",
            }
            files = preview_server.build_gpu_benchmark_report(a.out.expanduser(), bench, hw_flat)
            diag["written_files"] = {k: str(v) for k, v in files.items()}
        print(json.dumps(diag, ensure_ascii=False, indent=2))
        return 0

    if a.cmd == "export-exchange":
        tl = json.loads(a.timeline.read_text(encoding="utf-8"))
        files = exchange.export_all_exchange(tl, a.out, a.video, a.audio, width=a.width, height=a.height)
        print(json.dumps({k: str(v) for k, v in files.items()}, ensure_ascii=False, indent=2))
        return 0

    if not _consent(a):
        print("Skipped. Explicit edit approval (--approved edit) required before opening media.", file=sys.stderr)
        return 3

    flow_backend = None
    try:
        if getattr(a, "output_name", None) and (Path(a.output_name).name != a.output_name or
                                               not a.output_name.lower().endswith(".mp4")):
            raise ValueError("--output-name must be a local .mp4 filename")
        if not math.isfinite(a.fps) or not 0 < a.fps <= 240:
            raise ValueError("Invalid fps")
        for req_p, lbl in ((a.music_analysis, "music analysis"), (a.shots_analysis, "shots analysis"),
                           (a.video, "video"), (a.audio, "audio")):
            if not Path(req_p).is_file():
                raise ValueError(f"Missing {lbl} file: {req_p}")
        ff = find_ffmpeg(a.ffmpeg)
        use_gpu = not bool(getattr(a, "no_gpu", False))
        hw_pipe = gpu_shader.detect_hw_pipeline(ff, disable_hw=not use_gpu)
        if getattr(a, "flow_model", None):
            flow_backend = optical_flow.OnnxOpticalFlowBackend(
                a.flow_model, prefer_gpu=use_gpu, input_norm=getattr(a, "flow_norm", "auto")
            )
        flow_label = (
            f"ONNX ({flow_backend.runtime}/{flow_backend.provider})"
            if flow_backend
            else ("GPU GLSL LK + RANSAC 2D affine + Fourier-Mellin (requested)" if (use_gpu and gpu_shader.get_gpu_service().available) else "NumPy LK Pyramid + RANSAC 2D affine + Fourier-Mellin (requested)")
        )
        gpu_meta = {
            "backend": hw_pipe["gpu_shader"].get("backend", "cpu_fallback"),
            "gl_renderer": hw_pipe["gpu_shader"].get("gl_renderer", ""),
            "hw_decode": hw_pipe["hw_decode"],
            "hw_encode": hw_pipe["hw_encode"],
            "optical_flow": flow_label,
        }
        use_lighting_fx = bool(getattr(a, "lighting_fx", False))
        print(
            f"[Anime MAD Editor v1.6.0 GPU] shader={gpu_meta['backend']} ({gpu_meta['gl_renderer'] or 'CPU'}) "
            f"| decode={gpu_meta['hw_decode']} | encode={gpu_meta['hw_encode']} | flow={flow_label} | lighting_fx={use_lighting_fx}",
            file=sys.stderr,
        )
        music_data = json.loads(a.music_analysis.read_text(encoding="utf-8"))
        shots_data = json.loads(a.shots_analysis.read_text(encoding="utf-8"))
        for data, source, kind in ((music_data, a.audio, "music"), (shots_data, a.video, "shots")):
            if data.get("mode", kind) != kind or data.get("source_bytes", source.stat().st_size) != source.stat().st_size:
                raise ValueError(f"{kind} analysis does not match this source")
        keep_ranges = None
        if getattr(a, "keep_ranges", None):
            if getattr(a, "timeline", None):
                raise ValueError("--keep-ranges only applies to new plans. Saved timelines carry their own ranges.")
            keep_ranges = json.loads(a.keep_ranges.read_text(encoding="utf-8-sig"))
            if not isinstance(keep_ranges, list):
                raise ValueError("--keep-ranges requires a JSON array")
        timelines.enrich_shots_focus_and_lighting(shots_data, a.shots_analysis.parent)
        out_dir = a.out.expanduser()
        out_dir.mkdir(parents=True, exist_ok=True)
        cache_dir = out_dir / "cache"
        a.proxy = None
        if a.preview_proxy and not getattr(a,"no_render",False):
            a.proxy = effects.preview_proxy(ff, a.video, shots_data, cache_dir / "proxy",
                                            a.width, a.height, a.fps, use_gpu)
        cp_path = out_dir / "checkpoint.json"

        if a.cmd == "propose":
            w0, w1 = (a.start, a.end) if (a.start is not None and a.end is not None) else timelines.choose_audition_window(music_data, 15.0)
            plans = {pid: timelines.build_plan_timeline(pid, music_data, shots_data, w0, w1,
                                                        fps=a.fps, lang=a.lang, keep_ranges=keep_ranges)
                     for pid in a.plans}
            (out_dir / "proposals-ABC.txt").write_text(timelines.format_proposals_text(plans, a.lang), encoding="utf-8")
            summary = {"window": [w0, w1], "gpu_accel": gpu_meta, "plans": {}}

            for pid in a.plans:
                tl = plans[pid]
                _override_cadence(tl, a.cadence)
                _atomic_json(out_dir / f"plan-{pid}.json", tl)
                p_info = {"timeline": f"plan-{pid}.json"}
                if not a.no_render:
                    ass_p, ov_fn, lyr_res = _prepare_v14_lyrics(a, tl, music_data, out_dir, ff, use_gpu=use_gpu)
                    mp4_path = out_dir / f"{pid}-v01.mp4"
                    st = render_timeline_to_mp4(
                        ff, tl, a.video, a.audio, mp4_path, cache_dir, cp_path,
                        width=a.width, height=a.height, crf=a.crf, resume=a.resume,
                        lyrics_ass=ass_p, lyrics_overlay_fn=ov_fn,
                        simulate_interrupt_after=a.simulate_interrupt_after,
                        use_gpu=use_gpu, onnx_flow_backend=flow_backend,
                        lighting_fx=use_lighting_fx, source_audio=a.source_audio, proxy=a.proxy,
                        bounded_memory=bool(getattr(a, "bounded_memory", False)),
                        max_decode_chunk_frames=int(getattr(a, "max_decode_chunk_frames", 24)),
                    )
                    p_info["preview_mp4"] = mp4_path.name
                    p_info["render_stats"] = st
                    if lyr_res:
                        if "_render_tap" in lyr_res:
                            lyr_res["local_contrast_review"] = lyr_res.pop("_render_tap").finalize()
                        p_info["lyrics_qc"] = lyr_res.get("qc_summary")
                        if "local_contrast_review" in lyr_res:
                            p_info["local_contrast_review"] = lyr_res["local_contrast_review"]["report"]["summary"]
                _atomic_json(out_dir / f"plan-{pid}.json", tl)
                ex_files = exchange.export_all_exchange(tl, out_dir / "exchange" / pid, str(a.video), str(a.audio),
                                                        width=a.width, height=a.height)
                p_info["exchange"] = {k: v.name for k, v in ex_files.items()}
                summary["plans"][pid] = p_info

            _atomic_json(out_dir / "propose_summary.json", summary)
            rep_html = generate_preview_report_html(out_dir, summary, plans, lang=a.lang, filename="preview_report.html", ff=ff)
            summary["preview_report_html"] = rep_html.name
            _atomic_json(out_dir / "propose_summary.json", summary)
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 0

        if a.cmd == "render":
            if a.timeline:
                tl = json.loads(a.timeline.read_text(encoding="utf-8"))
            else:
                w0 = float(music_data.get("start", 0.0)) if a.start is None else a.start
                w1 = float(music_data.get("end", w0 + 15.0)) if a.end is None else a.end
                tl = timelines.build_plan_timeline(a.plan, music_data, shots_data, w0, w1, fps=a.fps, lang=a.lang, keep_ranges=keep_ranges)
            _override_cadence(tl, a.cadence)
            if not a.timeline:
                _atomic_json(out_dir / f"timeline-{a.plan}.json", tl)
            ass_p, ov_fn, lyr_res = _prepare_v14_lyrics(a, tl, music_data, out_dir, ff, use_gpu=use_gpu)
            mp4_path = out_dir / a.output_name
            st = render_timeline_to_mp4(
                ff, tl, a.video, a.audio, mp4_path, cache_dir, cp_path,
                width=a.width, height=a.height, crf=a.crf, resume=a.resume,
                lyrics_ass=ass_p, lyrics_overlay_fn=ov_fn,
                simulate_interrupt_after=a.simulate_interrupt_after,
                use_gpu=use_gpu, onnx_flow_backend=flow_backend,
                lighting_fx=use_lighting_fx, source_audio=a.source_audio, proxy=a.proxy,
                bounded_memory=bool(getattr(a, "bounded_memory", False)),
                max_decode_chunk_frames=int(getattr(a, "max_decode_chunk_frames", 24)),
            )
            _atomic_json(out_dir / "timeline-rendered.json", tl)
            ex_files = exchange.export_all_exchange(
                tl, out_dir / "exchange", str(a.video), str(a.audio), width=a.width, height=a.height
            )
            res = {"render_stats": st, "exchange": {k: str(v) for k, v in ex_files.items()}}
            if lyr_res:
                if "_render_tap" in lyr_res:
                    lyr_res["local_contrast_review"] = lyr_res.pop("_render_tap").finalize()
                res["lyrics_qc"] = lyr_res.get("qc_summary")
                if "local_contrast_review" in lyr_res:
                    res["local_contrast_review"] = lyr_res["local_contrast_review"]["report"]["summary"]
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0

        if a.cmd == "revise":
            base_tl = json.loads(a.timeline.read_text(encoding="utf-8"))
            parsed = timelines.parse_remix_directive(a.directive) if a.directive else {}
            story_p = a.story_plan or parsed.get("story_plan")
            rhythm_p = a.rhythm_plan or parsed.get("rhythm_plan")
            sub_p = a.subtitle_plan or parsed.get("subtitle_plan")
            if a.revise_range:
                parts = a.revise_range.replace("to", "-").split("-")
                r0, r1 = float(parts[0].strip()), float(parts[1].strip())
            elif "revise_range" in parsed:
                r0, r1 = parsed["revise_range"]
            else:
                raise ValueError("Provide --revise-range START-END or include a time range in --directive.")

            new_tl, rev_report = timelines.remix_and_revise(
                base_tl, music_data, shots_data, r0, r1,
                story_plan=story_p, rhythm_plan=rhythm_p, subtitle_plan=sub_p, lang=a.lang,
            )
            tl_out = out_dir / "timeline-revised.json"
            _override_cadence(new_tl, a.cadence)
            _atomic_json(tl_out, new_tl)
            ass_p, ov_fn, lyr_res = _prepare_v14_lyrics(a, new_tl, music_data, out_dir, ff, use_gpu=use_gpu)
            mp4_path = out_dir / a.output_name
            st = render_timeline_to_mp4(
                ff, new_tl, a.video, a.audio, mp4_path, cache_dir, cp_path,
                width=a.width, height=a.height, crf=a.crf, resume=True,
                lyrics_ass=ass_p, lyrics_overlay_fn=ov_fn,
                simulate_interrupt_after=a.simulate_interrupt_after,
                use_gpu=use_gpu, onnx_flow_backend=flow_backend,
                lighting_fx=use_lighting_fx, source_audio=a.source_audio, proxy=a.proxy,
                bounded_memory=bool(getattr(a, "bounded_memory", False)),
                max_decode_chunk_frames=int(getattr(a, "max_decode_chunk_frames", 24)),
            )
            _atomic_json(tl_out, new_tl)
            ex_files = exchange.export_all_exchange(
                new_tl, out_dir / "exchange-revised", str(a.video), str(a.audio), width=a.width, height=a.height
            )
            full_report = {
                "revision": rev_report,
                "render_stats": st,
                "timeline": str(tl_out),
                "exchange": {k: str(v) for k, v in ex_files.items()},
            }
            if lyr_res:
                if "_render_tap" in lyr_res:
                    lyr_res["local_contrast_review"] = lyr_res.pop("_render_tap").finalize()
                full_report["lyrics_qc"] = lyr_res.get("qc_summary")
                if "local_contrast_review" in lyr_res:
                    full_report["local_contrast_review"] = lyr_res["local_contrast_review"]["report"]["summary"]
            rev_summary = {
                "window": [new_tl["window_start"], new_tl["window_end"]],
                "gpu_accel": gpu_meta,
                "plans": {
                    new_tl["plan_id"]: {
                        "preview_mp4": mp4_path.name,
                        "render_stats": st,
                        "lyrics_qc": lyr_res.get("qc_summary") if lyr_res else None,
                        "exchange": {k: str(v.name) for k, v in ex_files.items()},
                    }
                },
            }
            rep_html = generate_preview_report_html(
                out_dir, rev_summary, {new_tl["plan_id"]: new_tl}, lang=a.lang,
                filename="revision_preview_report.html", ff=ff,
            )
            full_report["preview_report_html"] = rep_html.name
            _atomic_json(out_dir / "revision_report.json", full_report)
            print(json.dumps(full_report, ensure_ascii=False, indent=2))
            return 0

    except InterruptedError as exc:
        print("Checkpoint saved:", exc, file=sys.stderr)
        return 4
    except (ValueError, OSError, RuntimeError, sp.CalledProcessError) as exc:
        print("Edit stopped:", exc, file=sys.stderr)
        return 2
    finally:
        if flow_backend is not None:
            flow_backend.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
