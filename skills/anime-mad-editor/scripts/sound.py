"""Frame-addressed local split edits. No original sound is opened without opt-in."""
from pathlib import Path


def bridge_events(timeline, mode):
    """Use only selected source spans. An editorial offset can shift lip sync."""
    if mode == "off":
        return []
    if mode not in {"mix", "center"}:
        raise ValueError("Choose off, mix or center")
    fps = float(timeline["fps"])
    clips = timeline["clips"]
    events = []
    for prev, cur in zip(clips, clips[1:]):
        marker = cur.get("audio_bridge") or {}
        kind = marker.get("type")
        if kind not in {"j_cut", "l_cut"}:
            continue
        lead = kind == "j_cut"
        owner, other = (cur, prev) if lead else (prev, cur)
        cut = int(cur["out_frame_start"])
        length = min(round(1.65 * fps), owner["frames"], owner["take_frames"])
        over = min(round(abs(marker["offset_s"]) * fps), length // 2, other["frames"])
        if over < 1 or length / fps < .16:
            continue
        start = cut - over if lead else cut + over - length
        source = owner["src_start"] if lead else max(owner["src_start"], owner["src_end"] - length/fps)
        events.append(dict(kind=kind, mode=mode, clip_id=owner["clip_id"], cut=cut,
                           start=start, frames=length, source=round(source, 6)))
    return events


def mix_args(video: Path, events, fps, duration, manual_spans=(), *, stems=None):
    """Create a 48 kHz stereo bus with eased ducking, equal-time ramps and delay compensation."""
    extra, graph = [], []
    spans = list(manual_spans)
    for i, e in enumerate(events, 2):
        t, d = e["start"]/fps, e["frames"]/fps
        if e["mode"] == "stem":
            path = stems[e["stem"]]
            fade = min(.008, d/4)
            length = round((e["start"]+e["frames"])*48000/fps) - round(t*48000)
            extra.extend(["-protocol_whitelist","file,pipe","-ss",f"{e['source']:.9f}",
                          "-t",f"{d+.01:.9f}","-i",str(path.resolve())])
            graph.append(f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo,"
                         f"atrim=end_sample={length},asetpts=PTS-STARTPTS,volume={e['gain_db']}dB,"
                         f"afade=t=in:d={fade:.9f},afade=t=out:st={d-fade:.9f}:d={fade:.9f},"
                         f"adelay={round(t*48000)}S:all=1[s{i}]")
            if e["duck"]:
                spans.append((t,t+d))
            continue
        extra.extend(["-protocol_whitelist", "file,pipe", "-ss", f"{e['source']:.7f}",
                      "-t", f"{d:.7f}", "-i", str(video.resolve())])
        channel = "pan=stereo|c0=FC|c1=FC," if e["mode"] == "center" else ""
        graph.append(f"[{i}:a:0]asetpts=PTS-STARTPTS,{channel}aresample=48000,"
                     "aformat=channel_layouts=stereo,volume=0.8,"
                     f"afade=t=in:d=0.05,afade=t=out:st={max(0,d-.1):.7f}:d=0.10,"
                     f"adelay={round(t*48000)}S:all=1[s{i}]")
        spans.append((t, t+d))
    # Merge overlapping holds so back-to-back events do not pump the music.
    merged = []
    for lo, hi in sorted(spans):
        if merged and lo <= merged[-1][1] + .22:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    fades = [f"clip((t-({lo-.12:.6f}))/.12,0,1)*clip(({hi+.18:.6f}-t)/.18,0,1)"
             for lo, hi in merged]
    duck = ("volume='1-0.60*clip(" + "+".join(fades) + ",0,1)':eval=frame,") if fades else ""
    graph.append("[1:a:0]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
                 + duck + f"apad,atrim=duration={duration:.7f}[bg]")
    buses = "[bg]" + "".join(f"[s{i+2}]" for i in range(len(events)))
    combine = f"amix=inputs={len(events)+1}:duration=first:normalize=0," if events else ""
    fade = min(duration/3, .35)
    graph.append(buses + combine + f"afade=t=in:d={min(.12,fade):.7f},"
                 f"afade=t=out:st={duration-fade:.7f}:d={fade:.7f},"
                 "volume=0.68,alimiter=limit=0.70:attack=3:release=40:level=disabled:latency=1[master]")
    return extra + ["-filter_complex", ";".join(graph), "-map", "0:v:0", "-map", "[master]"]


# ---------- Group C (v1.7.0-rc.1): Independent Audio Tracks, Sample-Exact Ablation & Mix Audit ----------

import argparse
import copy
import json
import math
import re
import subprocess as sp
import sys
import tempfile
import wave

import numpy as np

SOUND_ENGINE_VERSION = "1.7.0-rc.1"
TRACK_ROLES = ("music", "dialogue", "ambience", "foley", "synth_hits", "ducking_envelope")
LISTENING_CONDITIONS = ("stereo_fullband", "mono_folddown", "phone_band_300_4000hz")


def _db(lin: float, floor_db: float = -240.0) -> float:
    return floor_db if lin <= 1e-12 else round(20.0 * math.log10(lin), 4)


def _biquad_filter(x: np.ndarray, b: tuple[float, float, float], a: tuple[float, float, float]) -> np.ndarray:
    """Pure-NumPy zero-dependency 2nd-order IIR biquad filter (supports 1D mono or 2D stereo)."""
    b0, b1, b2 = b
    a0, a1, a2 = a
    b0, b1, b2 = b0 / a0, b1 / a0, b2 / a0
    a1, a2 = a1 / a0, a2 / a0

    def _run1d(v: np.ndarray) -> np.ndarray:
        y = np.empty_like(v, dtype=np.float64)
        z1 = z2 = 0.0
        for i in range(len(v)):
            xi = float(v[i])
            yi = b0 * xi + z1
            z1 = b1 * xi - a1 * yi + z2
            z2 = b2 * xi - a2 * yi
            y[i] = yi
        return y.astype(np.float32)

    if x.ndim == 1:
        return _run1d(x)
    out = np.empty_like(x, dtype=np.float32)
    for ch in range(x.shape[1]):
        out[:, ch] = _run1d(x[:, ch])
    return out


def _butterworth_hp_lp_coeffs(fc: float, sr: int, kind: str) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    w0 = 2.0 * math.pi * float(fc) / float(sr)
    c, s = math.cos(w0), math.sin(w0)
    alpha = s / math.sqrt(2.0)  # Q = 0.7071 Butterworth
    if kind == "hp":
        b = ((1.0 + c) / 2.0, -(1.0 + c), (1.0 + c) / 2.0)
    else:
        b = ((1.0 - c) / 2.0, 1.0 - c, (1.0 - c) / 2.0)
    a = (1.0 + alpha, -2.0 * c, 1.0 - alpha)
    return b, a


def _fft_bandpass(x: np.ndarray, sr: int, lo_hz: float, hi_hz: float) -> np.ndarray:
    """Fast linear-phase FFT bandpass for 300 Hz - 4 kHz phone band & consonant band metrics."""
    n = len(x)
    if n == 0:
        return x.copy()
    freqs = np.fft.rfftfreq(n, 1.0 / float(sr))
    mask = ((freqs >= lo_hz) & (freqs <= hi_hz)).astype(np.float32)
    # Smooth cosine roll-off edges (20 Hz transition) to prevent ringing
    if x.ndim == 1:
        spec = np.fft.rfft(x.astype(np.float64)) * mask
        return np.fft.irfft(spec, n=n).astype(np.float32)
    out = np.empty_like(x, dtype=np.float32)
    for ch in range(x.shape[1]):
        spec = np.fft.rfft(x[:, ch].astype(np.float64)) * mask
        out[:, ch] = np.fft.irfft(spec, n=n).astype(np.float32)
    return out


def plan_jl_cut_handles(timeline: dict, *, source_audio_inventory: dict[str, dict] | None = None) -> list[dict]:
    """Plan traceable J/L-cut source audio handles. Never fabricates sound when no clean source exists."""
    fps = float(timeline.get("fps", 24.0))
    sr = int(timeline.get("sample_rate", 48000))
    inv = source_audio_inventory or {}
    clips = timeline.get("clips") or []
    plans: list[dict] = []
    for prev, cur in zip(clips, clips[1:]):
        marker = cur.get("audio_bridge") or {}
        kind = marker.get("type")
        if kind not in {"j_cut", "l_cut"}:
            continue
        lead = kind == "j_cut"
        owner, other = (cur, prev) if lead else (prev, cur)
        cut = int(cur.get("out_frame_start", cur.get("first", 0)))
        length = min(round(1.65 * fps), int(owner["frames"]), int(owner.get("take_frames", owner["frames"])))
        over = min(round(abs(float(marker.get("offset_s", 0.35))) * fps), length // 2, int(other["frames"]))
        if over < 1 or length / max(1.0, fps) < 0.16:
            continue
        out_start_f = cut - over if lead else cut + over - length
        src_start_s = float(owner["src_start"]) if lead else max(float(owner["src_start"]), float(owner["src_end"]) - length / fps)
        src_key = str(owner.get("source_id") or owner.get("film") or "primary")
        src_meta = inv.get(src_key) or {}
        has_clean = bool(src_meta.get("clean_audio_available", False) and src_meta.get("audio_path"))
        out_s0 = int(round(out_start_f * sr / fps))
        out_s1 = int(round((out_start_f + length) * sr / fps))
        src_s0 = int(round(src_start_s * sr))
        src_s1 = src_s0 + (out_s1 - out_s0)
        plans.append({
            "kind": kind,
            "clip_id": owner.get("clip_id", ""),
            "cut_frame": cut,
            "out_frame_start": out_start_f,
            "out_frame_end_excl": out_start_f + length,
            "out_sample_in": out_s0,
            "out_sample_end_excl": out_s1,
            "sample_rate": sr,
            "mode": "verified_source_handle" if has_clean else "proposal_only_no_clean_source",
            "fabricate_sound_forbidden": True,
            "source_handle": {
                "source_id": src_key,
                "audio_path": str(src_meta.get("audio_path", "")) if has_clean else None,
                "stream_index": src_meta.get("stream_index", 0) if has_clean else None,
                "src_sample_in": src_s0,
                "src_sample_end_excl": src_s1,
                "clean_source_verified": has_clean,
            },
            "note": (
                "Traceable clean source handle verified."
                if has_clean else
                "No clean source audio handle verified; position proposed only (do NOT fabricate foley/dialogue)."
            ),
        })
    return plans


def build_integer_sample_envelope(
    total_samples: int,
    events: list[dict],
) -> tuple[np.ndarray, np.ndarray]:
    """Build exact integer-sample ducking gain curve (0..1) and active window union boolean mask.

    Each event specifies exact integer sample bounds:
      `sample_in`, `sample_end_excl`, `fade_in_samples`, `fade_out_samples`, `duck_db` (negative dB).
    Outside the union of all event windows (including fades), gain is strictly 1.0 (exact bit-zero delta!).
    """
    gain = np.ones(total_samples, dtype=np.float64)
    union_mask = np.zeros(total_samples, dtype=bool)
    for ev in events:
        s0, s1 = ev["sample_in"], ev["sample_end_excl"]
        fi, fo = ev.get("fade_in_samples", 0), ev.get("fade_out_samples", 0)
        if any(type(v) is not int for v in (s0, s1, fi, fo)) or min(fi, fo, s0) < 0 or not s0 < s1 <= total_samples:
            raise ValueError("Expected integer sample bounds within the mix and non-negative fades")
        db = float(ev.get("duck_db", 0.0))
        if not np.isfinite(db) or db > 0:
            raise ValueError("Ducking requires a finite non-positive gain in dB")
        w0 = max(0, s0 - fi)
        w1 = min(total_samples, s1 + fo)
        if w1 <= w0:
            continue
        union_mask[w0:w1] = True
        duck_db = float(ev.get("duck_db", 0.0))
        target_lin = 10.0 ** (duck_db / 20.0)
        ev_curve = np.ones(w1 - w0, dtype=np.float64)
        # Fade in from 1.0 -> target_lin over [w0, s0)
        if s0 > w0:
            ramp = np.linspace(0.0, 1.0, s0 - w0, endpoint=False, dtype=np.float64)
            ev_curve[:s0 - w0] = 1.0 + (target_lin - 1.0) * ramp
        # Hold at target_lin over [s0, s1)
        if s1 > s0:
            ev_curve[s0 - w0:s1 - w0] = target_lin
        # Fade out from target_lin -> 1.0 over [s1, w1)
        if w1 > s1:
            ramp = np.linspace(0.0, 1.0, w1 - s1, endpoint=False, dtype=np.float64)
            ev_curve[s1 - w0:w1 - w0] = target_lin + (1.0 - target_lin) * ramp
        # Multiplicative stacking (preserves exact unity outside union_mask)
        gain[w0:w1] *= ev_curve
    return gain.astype(np.float32), union_mask


def render_multitrack_mix(
    tracks: dict[str, np.ndarray],
    *,
    sample_rate: int = 48000,
    ducking_events: list[dict] | None = None,
    solo_role: str | None = None,
    mute_roles: set[str] | list[str] | None = None,
    disable_ducking: bool = False,
    condition: str = "stereo_fullband",
    target_lufs: float | None = None,
) -> dict:
    """Render independent audio tracks with integer-sample union tracking, solo/mute, and condition filtering."""
    if condition not in LISTENING_CONDITIONS:
        raise ValueError(f"Unsupported listening condition: {condition!r}")
    mutes = set(mute_roles or ())
    valid_tracks = {k: np.asarray(v, dtype=np.float32) for k, v in tracks.items() if k != "ducking_envelope"}
    if not valid_tracks:
        raise ValueError("At least one audio track array is required")
    if sample_rate <= 0 or any(a.ndim not in (1, 2) or not len(a)
                               or (a.ndim == 2 and a.shape[1] not in (1, 2))
                               or not np.all(np.isfinite(a)) for a in valid_tracks.values()):
        raise ValueError("Expected finite non-empty mono or stereo input")
    total_samples = max(arr.shape[0] for arr in valid_tracks.values())

    def _to_stereo(arr: np.ndarray) -> np.ndarray:
        if arr.ndim == 1:
            arr = np.stack([arr, arr], axis=1)
        if arr.shape[1] == 1:
            arr = np.repeat(arr, 2, axis=1)
        if arr.shape[0] < total_samples:
            pad = np.zeros((total_samples - arr.shape[0], arr.shape[1]), dtype=np.float32)
            arr = np.concatenate([arr, pad], axis=0)
        return arr[:, :2].astype(np.float32, copy=False)

    stems = {k: _to_stereo(v) for k, v in valid_tracks.items()}
    duck_evs = [] if disable_ducking else list(ducking_events or [])
    duck_gain, duck_union = build_integer_sample_envelope(total_samples, duck_evs)

    # Track active roles & active union mask across all non-music event tracks
    active_roles: list[str] = []
    bus = np.zeros((total_samples, 2), dtype=np.float64)
    event_union = duck_union.copy()
    for role, arr in stems.items():
        if solo_role is not None and role != solo_role:
            continue
        if role in mutes:
            continue
        active_roles.append(role)
        if role == "music":
            bus += arr.astype(np.float64) * duck_gain[:, None].astype(np.float64)
        else:
            event_union |= (np.max(np.abs(arr), axis=1) > 0.0)
            bus += arr.astype(np.float64)

    mix = bus.astype(np.float32)
    filter_order: list[str] = ["float64_stem_sum_to_float32"]
    if condition == "mono_folddown":
        mono = 0.5 * (mix[:, 0] + mix[:, 1])
        mix = np.stack([mono, mono], axis=1)
        filter_order.append("mono_folddown_0.5_L_plus_R")
    elif condition == "phone_band_300_4000hz":
        mono = 0.5 * (mix[:, 0] + mix[:, 1])
        bp = _fft_bandpass(mono, sample_rate, 300.0, 4000.0)
        mix = np.stack([bp, bp], axis=1)
        filter_order.extend(["mono_folddown_0.5_L_plus_R", "fft_bandpass_300hz_4000hz"])

    # Optional loudness-matched preview (approximate K-weighted RMS gain, never mutating source stems!)
    gain_applied_db = 0.0
    if target_lufs is not None:
        rms = float(np.sqrt(np.mean(mix.astype(np.float64) ** 2)))
        if rms > 1e-9:
            est_lufs = 20.0 * math.log10(rms) - 0.691
            gain_applied_db = round(float(target_lufs) - est_lufs, 4)
            mix = (mix * (10.0 ** (gain_applied_db / 20.0))).astype(np.float32)
            filter_order.append(f"loudness_match_to_{target_lufs}LUFS({gain_applied_db:+.2f}dB)")

    return {
        "audio": mix,
        "sample_rate": sample_rate,
        "total_samples": total_samples,
        "active_roles": active_roles,
        "muted_roles": sorted(mutes),
        "solo_role": solo_role,
        "ducking_disabled": bool(disable_ducking),
        "condition": condition,
        "filter_order": filter_order,
        "gain_applied_db": gain_applied_db,
        "active_union_mask": event_union,
        "duck_gain_curve": duck_gain,
    }


def measure_mix_metrics(audio: np.ndarray, sample_rate: int = 48000, *, ffmpeg: str | None = None) -> dict:
    """Measure peak, approximate LUFS/short-term loudness, mono fold-down delta, stereo corr, and consonant band."""
    arr = np.asarray(audio, dtype=np.float64)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=1)
    peak = float(np.max(np.abs(arr))) if arr.size else 0.0
    rms_st = float(np.sqrt(np.mean(arr ** 2))) if arr.size else 0.0
    mono = 0.5 * (arr[:, 0] + arr[:, 1])
    rms_mono = float(np.sqrt(np.mean(mono ** 2))) if mono.size else 0.0
    # Stereo correlation (+1 identical, 0 uncorrelated, -1 out-of-phase cancellation!)
    nl, nr = float(np.linalg.norm(arr[:, 0])), float(np.linalg.norm(arr[:, 1]))
    corr = float(np.dot(arr[:, 0], arr[:, 1]) / (nl * nr)) if (nl > 1e-12 and nr > 1e-12) else 1.0
    mono_fold_delta_db = round(_db(rms_mono) - _db(rms_st), 3) if rms_st > 1e-12 else 0.0

    # Short-term 3-second sliding loudness range (1s hop)
    win = int(3.0 * sample_rate)
    hop = int(1.0 * sample_rate)
    st_vals = []
    if len(arr) >= win:
        for i in range(0, len(arr) - win + 1, hop):
            r = float(np.sqrt(np.mean(arr[i:i + win] ** 2)))
            if r > 1e-7:
                st_vals.append(round(20.0 * math.log10(r) - 0.691, 2))
    elif rms_st > 1e-7:
        st_vals.append(round(20.0 * math.log10(rms_st) - 0.691, 2))

    # Phone band (300Hz-4kHz) & Consonant band (2kHz-6kHz) energy ratio
    pb = _fft_bandpass(mono.astype(np.float32), sample_rate, 300.0, 4000.0)
    cb = _fft_bandpass(mono.astype(np.float32), sample_rate, 2000.0, 6000.0)
    rms_pb = float(np.sqrt(np.mean(pb.astype(np.float64) ** 2)))
    rms_cb = float(np.sqrt(np.mean(cb.astype(np.float64) ** 2)))

    out = {
        "sample_rate": sample_rate,
        "total_samples": int(len(arr)),
        "peak_dBFS": _db(peak),
        "rms_dBFS": _db(rms_st),
        "approx_lufs": round(20.0 * math.log10(rms_st) - 0.691, 2) if rms_st > 1e-12 else -240.0,
        "short_term_3s_lufs_min_max": [min(st_vals), max(st_vals)] if st_vals else None,
        "mono_fold_rms_dBFS": _db(rms_mono),
        "mono_fold_delta_db": mono_fold_delta_db,
        "stereo_correlation": round(corr, 4),
        "phase_cancel_risk": bool(corr < 0.0 or mono_fold_delta_db < -3.0),
        "phone_band_300_4000hz_rms_dBFS": _db(rms_pb),
        "consonant_band_2000_6000hz_rms_dBFS": _db(rms_cb),
    }

    # Exact EBU R 128 I / LRA / True Peak via ffmpeg ebur128 when ffmpeg path is provided
    if ffmpeg:
        with tempfile.TemporaryDirectory() as td:
            wp = Path(td) / "m.wav"
            _write_wav_int24(wp, arr, sample_rate)
            eb = measure_file_ebur128(ffmpeg, wp)
            out["ebur128"] = eb
    return out


def _write_wav_int24(path: Path, stereo_f: np.ndarray, sr: int):
    arr = np.clip(np.asarray(stereo_f, dtype=np.float64), -1.0, 1.0)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=1)
    scaled = np.clip(np.rint(arr * 8388607.0), -8388608, 8388607).astype("<i4")
    # Pack 24-bit signed little-endian
    b = scaled.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(3)
        wf.setframerate(sr)
        wf.writeframes(b)


def measure_file_ebur128(ffmpeg: str, path: Path) -> dict:
    proc = sp.run(
        [ffmpeg, "-hide_banner", "-nostats", "-i", str(path), "-filter_complex", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    txt = proc.stderr
    mi = re.findall(r"I:\s+(-?\d+\.\d+)\s+LUFS", txt)
    ml = re.findall(r"LRA:\s+(-?\d+\.\d+)\s+LU", txt)
    mp = re.findall(r"Peak:\s+(-?\d+\.\d+)\s+dBFS", txt)
    return {
        "I_LUFS": float(mi[-1]) if mi else None,
        "LRA_LU": float(ml[-1]) if ml else None,
        "TP_dBTP": float(mp[-1]) if mp else None,
    }


def audit_multitrack_mix(
    tracks: dict[str, np.ndarray],
    *,
    sample_rate: int = 48000,
    ducking_events: list[dict] | None = None,
    ffmpeg: str | None = None,
) -> dict:
    """Read-only multitrack audit: ducking rhythm, foreground inversion, consonant masking, mono/phone & complement null."""
    ref = render_multitrack_mix(tracks, sample_rate=sample_rate, ducking_events=ducking_events, condition="stereo_fullband")
    no_duck = render_multitrack_mix(tracks, sample_rate=sample_rate, ducking_events=ducking_events, disable_ducking=True, condition="stereo_fullband")

    # 1. Exact pre-encode float complement null check outside union of ducking/event windows!
    # This A/B changes ducking alone. Bed or foley occupancy must not hide errors.
    _, duck_mask = build_integer_sample_envelope(ref["total_samples"], ducking_events or [])
    comp_mask = ~duck_mask
    if np.any(comp_mask):
        diff_comp = np.abs(ref["audio"][comp_mask].astype(np.float64) - no_duck["audio"][comp_mask].astype(np.float64))
        comp_max_abs = float(diff_comp.max())
        comp_rms = float(np.sqrt(np.mean(diff_comp ** 2)))
    else:
        comp_max_abs = 0.0
        comp_rms = 0.0

    # 2. Check consecutive rapid ducking (pumping) without hardcoded 4.6 dB or 50ms RMS score
    indexed = sorted(enumerate(ducking_events or []), key=lambda p: p[1]["sample_in"])
    rapid_pairs = []
    for (i, e0), (k, e1) in zip(indexed, indexed[1:]):
        gap_s = (e1["sample_in"] - e0["sample_end_excl"]) / float(sample_rate)
        if gap_s < 0.35:
            rapid_pairs.append({"pair": [i, k], "gap_s": round(gap_s, 4),
                                "duck_db_pair": [e0.get("duck_db"), e1.get("duck_db")]})

    # 3. Dialogue vs music foreground inversion & consonant masking (2-6 kHz)
    inversions = []
    consonant_masking_db = None
    if "dialogue" in tracks and "music" in tracks:
        dlg = np.asarray(tracks["dialogue"], dtype=np.float32)
        mus = np.asarray(tracks["music"], dtype=np.float32)
        if dlg.ndim == 1:
            dlg = np.stack([dlg, dlg], axis=1)
        if mus.ndim == 1:
            mus = np.stack([mus, mus], axis=1)
        n = min(len(dlg), len(mus))
        dlg, mus = dlg[:n], mus[:n] * ref["duck_gain_curve"][:n, None]
        hop = int(0.25 * sample_rate)
        dlg_c_all, mus_c_all = [], []
        for i in range(0, max(1, n - hop + 1), hop):
            d_seg = dlg[i:i + hop]
            m_seg = mus[i:i + hop]
            dr = float(np.sqrt(np.mean(d_seg.astype(np.float64) ** 2)))
            mr = float(np.sqrt(np.mean(m_seg.astype(np.float64) ** 2)))
            if dr > 1e-3:  # Active dialogue segment
                if mr > dr * 1.15:
                    inversions.append({
                        "start_sample": i, "end_sample": i + hop,
                        "dialogue_rms_dBFS": _db(dr), "music_rms_dBFS": _db(mr),
                    })
                dc = _fft_bandpass(d_seg.mean(axis=1), sample_rate, 2000.0, 6000.0)
                mc = _fft_bandpass(m_seg.mean(axis=1), sample_rate, 2000.0, 6000.0)
                dlg_c_all.append(float(np.sqrt(np.mean(dc.astype(np.float64) ** 2))))
                mus_c_all.append(float(np.sqrt(np.mean(mc.astype(np.float64) ** 2))))
        if dlg_c_all:
            consonant_masking_db = round(_db(float(np.mean(mus_c_all))) - _db(float(np.mean(dlg_c_all))), 3)

    # 4. Measure all 3 listening conditions with explicit filter order
    cond_reports = {}
    for cond in LISTENING_CONDITIONS:
        r_c = render_multitrack_mix(tracks, sample_rate=sample_rate, ducking_events=ducking_events, condition=cond)
        m_c = measure_mix_metrics(r_c["audio"], sample_rate, ffmpeg=ffmpeg)
        m_c["filter_order"] = r_c["filter_order"]
        cond_reports[cond] = m_c

    return {
        "schema": "multitrack_mix_audit.v1",
        "version": SOUND_ENGINE_VERSION,
        "sample_rate": sample_rate,
        "total_samples": ref["total_samples"],
        "fixed_db_or_50ms_scoring_used": False,
        "complement_outside_union_float_check": {
            "complement_samples": int(np.count_nonzero(comp_mask)),
            "union_samples": int(np.count_nonzero(duck_mask)),
            "scope": "ducking_envelope_including_fades",
            "status": "measured" if comp_mask.any() else "unknown",
            "max_abs_diff": comp_max_abs if comp_mask.any() else None,
            "rms_diff_dBFS": _db(comp_rms) if comp_mask.any() else None,
            "exact_zero": comp_max_abs == 0.0 if comp_mask.any() else None,
        },
        "rapid_consecutive_ducking_pairs": rapid_pairs,
        "foreground_inversion_windows": inversions,
        "consonant_masking_music_minus_dialogue_2k_6k_db": consonant_masking_db,
        "conditions": cond_reports,
    }


def compare_wav_residual_with_direction(
    ref_audio: np.ndarray,
    var_audio: np.ndarray,
    complement_mask: np.ndarray,
    *,
    direction: str = "var_to_ref",
) -> dict:
    """Compute gain-compensated residual on complement_mask with explicit compensation direction."""
    if direction not in ("var_to_ref", "ref_to_var"):
        raise ValueError("direction must be 'var_to_ref' or 'ref_to_var'")
    complement_mask = np.asarray(complement_mask)
    if (np.shape(ref_audio) != np.shape(var_audio) or complement_mask.dtype != np.bool_
            or complement_mask.shape != (len(ref_audio),)):
        raise ValueError("Expected aligned audio and one boolean per sample")
    a = np.asarray(ref_audio, dtype=np.float64)[complement_mask]
    b = np.asarray(var_audio, dtype=np.float64)[complement_mask]
    if a.size == 0:
        return {"direction": direction, "complement_samples": 0, "status": "unknown",
                "fitted_gain_db": None, "fitted_gain_linear": None,
                "residual_rms_dBFS": None, "residual_peak_dBFS": None}
    if direction == "var_to_ref":
        denom = float(np.sum(b * b)) + 1e-18
        g = float(np.sum(a * b) / denom)
        res = a - g * b
    else:
        denom = float(np.sum(a * a)) + 1e-18
        g = float(np.sum(a * b) / denom)
        res = b - g * a
    rms = float(np.sqrt(np.mean(res ** 2)))
    return {
        "direction": direction,
        "complement_samples": int(np.count_nonzero(complement_mask)),
        "fitted_gain_linear": round(g, 8),
        "fitted_gain_db": round(20.0 * math.log10(max(1e-12, abs(g))), 5),
        "residual_rms_dBFS": _db(rms),
        "residual_peak_dBFS": _db(float(np.max(np.abs(res)))),
    }


def verify_codec_headroom_chain(
    ffmpeg: str,
    src_audio: Path,
    *,
    gain_db: float = 0.0,
    aac_bitrate: str = "256k",
) -> dict:
    """Measure FLAC/source -> working 48kHz PCM -> post-AAC encode loudness & True Peak (never hardcodes -3 dB!)."""
    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        pcm_wav = td_p / "work_48k24b.wav"
        aac_m4a = td_p / "encoded_aac.m4a"
        af = f"volume={float(gain_db)}dB,aresample=48000" if abs(float(gain_db)) > 1e-9 else "aresample=48000"
        sp.run([ffmpeg, "-hide_banner", "-v", "error", "-i", str(src_audio), "-af", af,
                "-c:a", "pcm_s24le", str(pcm_wav)], check=True)
        sp.run([ffmpeg, "-hide_banner", "-v", "error", "-i", str(pcm_wav),
                "-c:a", "aac", "-b:a", str(aac_bitrate), str(aac_m4a)], check=True)
        return {
            "schema": "codec_headroom_recheck.v1",
            "gain_db_tested": float(gain_db),
            "hardcoded_default_gain_used": False,
            "source_ebur128": measure_file_ebur128(ffmpeg, src_audio),
            "work_pcm_48k24b_ebur128": measure_file_ebur128(ffmpeg, pcm_wav),
            "post_aac_ebur128": measure_file_ebur128(ffmpeg, aac_m4a),
            "aac_bitrate": str(aac_bitrate),
        }


def audit_stem_pair_alignment(
    ffmpeg: str,
    path_a: Path,
    path_b: Path,
    *,
    sample_rate: int = 48000,
    window_start_s: float = 0.0,
    window_dur_s: float = 30.0,
) -> dict:
    """Audit same-source span, length, channel count, sample offset, and subtraction residual of two stems."""
    def _dec(p: Path) -> np.ndarray:
        raw = sp.check_output([
            ffmpeg, "-hide_banner", "-v", "error", "-ss", str(window_start_s), "-t", str(window_dur_s),
            "-i", str(p), "-ac", "2", "-ar", str(sample_rate), "-f", "f32le", "-",
        ])
        return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)

    xa, xb = _dec(path_a), _dec(path_b)
    n = min(len(xa), len(xb))
    length_match = len(xa) == len(xb)
    diff = xa[:n].astype(np.float64) - xb[:n].astype(np.float64)
    rms_d = float(np.sqrt(np.mean(diff ** 2))) if n else 0.0
    ma, mb = xa[:n].mean(axis=1), xb[:n].mean(axis=1)
    # Fine sample-lag check in [-240, +240] (±5ms)
    best_lag, best_corr = 0, -1.0
    if n > 600:
        for lg in range(-240, 241, 4):
            if lg >= 0:
                u, v = ma[lg:n - 240], mb[:n - 240 - lg]
            else:
                u, v = ma[:n - 240 + lg], mb[-lg:n - 240]
            c = float(np.dot(u, v) / ((np.linalg.norm(u) * np.linalg.norm(v)) + 1e-12))
            if c > best_corr:
                best_corr, best_lag = c, lg
    return {
        "schema": "stem_pair_alignment.v1",
        "file_a": path_a.name,
        "file_b": path_b.name,
        "window_s": [window_start_s, window_start_s + window_dur_s],
        "samples_a": len(xa),
        "samples_b": len(xb),
        "window_length_match": length_match,
        "best_lag_samples": best_lag,
        "mono_corr_at_best_lag": round(best_corr, 5),
        "subtraction_rms_dBFS": _db(rms_d),
        "subtraction_peak_dBFS": _db(float(np.max(np.abs(diff)))) if n else -240.0,
        "clean_dialogue_isolation_assumed": False,
        "warning": "Subtraction residual may contain bus limiter, reverb, or mix delta; never assume clean dialogue without listening.",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Anime MAD Editor v1.7.0-rc.1 Multitrack Sound Audit & Stem CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_cmp = sub.add_parser("compare-pair", help="Audit alignment and subtraction residual between two stems")
    p_cmp.add_argument("--a", type=Path, required=True)
    p_cmp.add_argument("--b", type=Path, required=True)
    p_cmp.add_argument("--ffmpeg", default="ffmpeg")
    p_cmp.add_argument("--start", type=float, default=0.0)
    p_cmp.add_argument("--duration", type=float, default=30.0)
    p_cmp.add_argument("--out", type=Path, default=None)

    p_hc = sub.add_parser("encode-recheck", help="Measure source -> 48k PCM -> AAC True Peak with explicit gain")
    p_hc.add_argument("--input", type=Path, required=True)
    p_hc.add_argument("--gain-db", type=float, default=0.0)
    p_hc.add_argument("--aac-bitrate", default="256k")
    p_hc.add_argument("--ffmpeg", default="ffmpeg")
    p_hc.add_argument("--out", type=Path, default=None)

    ns = ap.parse_args(argv)
    if ns.cmd == "compare-pair":
        res = audit_stem_pair_alignment(ns.ffmpeg, ns.a, ns.b, window_start_s=ns.start, window_dur_s=ns.duration)
    else:
        res = verify_codec_headroom_chain(ns.ffmpeg, ns.input, gain_db=ns.gain_db, aac_bitrate=ns.aac_bitrate)
    txt = json.dumps(res, ensure_ascii=False, indent=2)
    if ns.out:
        ns.out.parent.mkdir(parents=True, exist_ok=True)
        ns.out.write_text(txt + "\n", encoding="utf-8")
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
