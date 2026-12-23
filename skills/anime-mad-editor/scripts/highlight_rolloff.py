"""Group F.1 (v1.7.0-rc.1): Isolated, Opt-In Highlight Soft-Rolloff Module (Default OFF).

Strictly separate from the default render pipeline (NEVER enabled unless explicitly requested).
Separates linear-light vs display-domain rolloff, enforces explicit color metadata
(SDR sRGB/BT.709, Display-P3 PQ ST.2084, HLG ARIB STD-B67), preserves 0 and 1 endpoints
EXACTLY (bit-identical shadows/dark ink lines below knee and 0/255 passthrough), and provides:
  - CPU reference implementation (NumPy float32 matching GLSL 330 Core)
  - GLSL 330 Core Fragment Shader parity check (target max 8-bit diff <= 1, listing all >1 samples)
  - Quality safety audit: local face/eye regions, dark line-art, hue shift, gradient smoothness,
    and motion-compensated temporal flicker vs camera-motion separation.
"""
from __future__ import annotations

from typing import Any

import numpy as np

import gpu_shader


SUPPORTED_TRANSFERS = ("srgb", "bt709", "pq", "hlg")
SUPPORTED_PRIMARIES = ("bt709", "display_p3")
SUPPORTED_DOMAINS = ("linear_light", "display_domain")


HIGHLIGHT_ROLLOFF_FRAG_GLSL = gpu_shader.HIGHLIGHT_ROLLOFF_FRAG_GLSL


def srgb_to_linear(x: np.ndarray) -> np.ndarray:
    x = np.clip(x.astype(np.float32), 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4)).astype(np.float32)


def linear_to_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x.astype(np.float32), 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1.0 / 2.4) - 0.055).astype(np.float32)


def pq_to_linear_nits(pq: np.ndarray) -> np.ndarray:
    """ST.2084 PQ EOTF returning absolute luminance in nits [0, 10000]."""
    m1 = 2610.0 / 16384.0
    m2 = (2523.0 / 4096.0) * 128.0
    c1 = 3424.0 / 4096.0
    c2 = (2413.0 / 4096.0) * 32.0
    c3 = (2392.0 / 4096.0) * 32.0
    v = np.clip(pq.astype(np.float64), 0.0, 1.0)
    vp = np.power(v, 1.0 / m2)
    num = np.maximum(vp - c1, 0.0)
    den = np.maximum(c2 - c3 * vp, 1e-12)
    return 10000.0 * np.power(num / den, 1.0 / m1)


def linear_nits_to_pq(nits: np.ndarray) -> np.ndarray:
    """Inverse ST.2084 PQ OETF from nits [0, 10000] to [0, 1]."""
    m1 = 2610.0 / 16384.0
    m2 = (2523.0 / 4096.0) * 128.0
    c1 = 3424.0 / 4096.0
    c2 = (2413.0 / 4096.0) * 32.0
    c3 = (2392.0 / 4096.0) * 32.0
    y = np.clip(nits.astype(np.float64) / 10000.0, 0.0, 1.0)
    ym = np.power(y, m1)
    return np.power((c1 + c2 * ym) / (1.0 + c3 * ym), m2)


def hlg_to_linear(e: np.ndarray) -> np.ndarray:
    """ARIB STD-B67 HLG inverse OETF to relative scene linear [0, 1]."""
    a, b, c = 0.17883277, 0.28466892, 0.55991073
    x = np.clip(e.astype(np.float64), 0.0, 1.0)
    return np.where(x <= 0.5, (x * x) / 3.0, (np.exp((x - c) / a) + b) / 12.0)


def linear_to_hlg(lin: np.ndarray) -> np.ndarray:
    """ARIB STD-B67 HLG OETF from relative scene linear [0, 1] to [0, 1]."""
    a, b, c = 0.17883277, 0.28466892, 0.55991073
    x = np.clip(lin.astype(np.float64), 0.0, 1.0)
    return np.where(x <= 1.0 / 12.0, np.sqrt(3.0 * x), a * np.log(np.maximum(12.0 * x - b, 1e-12)) + c)


def _rolloff_scalar_f32(v: np.ndarray, knee: float, beta: float) -> np.ndarray:
    """C1-smooth monotonic highlight shoulder with exact 0, <=knee, and 1.0 passthrough."""
    v32 = v.astype(np.float32)
    k = np.float32(knee)
    b = np.float32(beta)
    if beta <= 0.0:
        return v32
    span = np.float32(max(1e-6, 1.0 - knee))
    mask = (v32 > k) & (v32 < np.float32(1.0))
    t = np.clip((v32 - k) / span, np.float32(0.0), np.float32(1.0))
    h = t - b * t * t * (np.float32(1.0) - t)
    rolled = k + span * h
    return np.where(mask, rolled, v32).astype(np.float32)


def validate_color_metadata(color_metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Require explicit transfer & primaries metadata so HDR PQ/HLG/P3 is never silently misread as SDR."""
    if not isinstance(color_metadata, dict):
        raise ValueError("Explicit color_metadata dict with 'transfer' and 'primaries' is required.")
    transfer = str(color_metadata.get("transfer", "")).lower()
    primaries = str(color_metadata.get("primaries", "")).lower()
    if transfer not in SUPPORTED_TRANSFERS:
        raise ValueError(f"Unsupported transfer '{transfer}'. Expected one of {SUPPORTED_TRANSFERS}.")
    if primaries not in SUPPORTED_PRIMARIES:
        raise ValueError(f"Unsupported primaries '{primaries}'. Expected one of {SUPPORTED_PRIMARIES}.")
    for key in ("peak_nits", "nominal_white_nits"):
        value = float(color_metadata.get(key, 1.0))
        if not np.isfinite(value) or value <= 0:
            raise ValueError("Invalid luminance metadata")
    return {
        "transfer": transfer,
        "primaries": primaries,
        "peak_nits": float(color_metadata.get("peak_nits", 10000.0 if transfer == "pq" else 100.0)),
        "nominal_white_nits": float(color_metadata.get("nominal_white_nits", 203.0 if transfer in ("pq", "hlg") else 100.0)),
    }


def apply_highlight_rolloff_cpu(
    img_u8: np.ndarray,
    *,
    enabled: bool = False,
    knee: float = 0.72,
    beta: float = 0.55,
    domain: str = "linear_light",
    color_metadata: dict[str, Any] | None = None,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Apply opt-in highlight soft-rolloff on CPU (float32 matching GLSL 330 Core).

    Default enabled=False returns img_u8 untouched (exact identity).
    """
    if domain not in SUPPORTED_DOMAINS:
        raise ValueError(f"Unsupported domain '{domain}'. Expected one of {SUPPORTED_DOMAINS}.")
    meta = validate_color_metadata(color_metadata) if enabled else (color_metadata or {"transfer": "unspecified", "primaries": "unspecified"})
    if not enabled or beta == 0.0:
        return img_u8.copy(), {
            "enabled": False,
            "domain": domain,
            "knee": float(knee),
            "beta": float(beta),
            "color_metadata": meta,
            "backend": "bypass_disabled",
        }
    if not (0.01 <= knee < 0.99):
        raise ValueError(f"knee must be in [0.01, 0.99), got {knee}")
    if not (0.0 <= beta <= 1.2):
        raise ValueError(f"beta must be in [0.0, 1.2], got {beta}")

    if img_u8.dtype not in (np.uint8, np.uint16) or img_u8.ndim != 3 or img_u8.shape[2] != 3:
        raise ValueError("Expected an RGB uint8 or uint16 image")
    max_code = np.iinfo(img_u8.dtype).max
    rgb = img_u8.astype(np.float32) / np.float32(max_code)
    transfer = meta["transfer"]

    if domain == "linear_light":
        if transfer in ("srgb", "bt709"):
            if transfer == "bt709":
                lin = np.where(rgb < .081, rgb / 4.5, ((rgb + .099) / 1.099) ** (1 / .45))
            else:
                lin = srgb_to_linear(rgb)
            peak = np.max(lin, axis=-1, keepdims=True)
            new_peak = _rolloff_scalar_f32(peak, knee, beta)
            scale = np.where((peak > np.float32(knee)) & (peak < np.float32(1.0)), new_peak / np.maximum(peak, np.float32(1e-6)), np.float32(1.0))
            if transfer == "bt709":
                y = lin * scale
                out_rgb = np.where(y < .018, 4.5 * y, 1.099 * y ** .45 - .099)
            else:
                out_rgb = linear_to_srgb(lin * scale)
        elif transfer == "pq":
            nits = pq_to_linear_nits(rgb)
            norm = np.clip(nits / max(meta["peak_nits"], 1.0), 0.0, 1.0).astype(np.float32)
            peak = np.max(norm, axis=-1, keepdims=True)
            new_peak = _rolloff_scalar_f32(peak, knee, beta)
            scale = np.where((peak > np.float32(knee)) & (peak < np.float32(1.0)), new_peak / np.maximum(peak, np.float32(1e-6)), np.float32(1.0))
            out_rgb = linear_nits_to_pq(norm * scale * max(meta["peak_nits"], 1.0)).astype(np.float32)
        else:  # hlg
            lin = hlg_to_linear(rgb).astype(np.float32)
            peak = np.max(lin, axis=-1, keepdims=True)
            new_peak = _rolloff_scalar_f32(peak, knee, beta)
            scale = np.where((peak > np.float32(knee)) & (peak < np.float32(1.0)), new_peak / np.maximum(peak, np.float32(1e-6)), np.float32(1.0))
            out_rgb = linear_to_hlg(lin * scale).astype(np.float32)
    else:
        peak = np.max(rgb, axis=-1, keepdims=True)
        new_peak = _rolloff_scalar_f32(peak, knee, beta)
        scale = np.where((peak > np.float32(knee)) & (peak < np.float32(1.0)), new_peak / np.maximum(peak, np.float32(1e-6)), np.float32(1.0))
        out_rgb = np.clip(rgb * scale, np.float32(0.0), np.float32(1.0))

    out_u8 = np.clip(np.rint(out_rgb * np.float32(max_code)), 0, max_code).astype(img_u8.dtype)
    np.copyto(out_u8, img_u8, where=(scale == 1.0))
    return out_u8, {
        "enabled": True,
        "domain": domain,
        "knee": float(knee),
        "beta": float(beta),
        "color_metadata": meta,
        "backend": "cpu_numpy_f32",
    }


def apply_highlight_rolloff_gpu(
    img_u8: np.ndarray,
    *,
    enabled: bool = False,
    knee: float = 0.72,
    beta: float = 0.55,
    domain: str = "linear_light",
    color_metadata: dict[str, Any] | None = None,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Run GLSL 330 Core highlight rolloff via GPUShaderService when available (SDR sRGB/BT.709);
    explicitly falls back to CPU with clear reason when GPU is unavailable or HDR PQ/HLG 16-bit is used.
    """
    if not enabled or beta == 0.0:
        return apply_highlight_rolloff_cpu(
            img_u8, enabled=enabled, knee=knee, beta=beta, domain=domain, color_metadata=color_metadata
        )
    meta = validate_color_metadata(color_metadata)
    if domain not in SUPPORTED_DOMAINS or not (0.01 <= knee < .99 and 0 <= beta <= 1.2):
        raise ValueError("Invalid domain, knee or strength")
    if img_u8.ndim != 3 or img_u8.shape[-1] != 3:
        raise ValueError("Expected an RGB image")
    if img_u8.dtype != np.uint8 or meta["transfer"] not in ("srgb", "bt709"):
        out, info = apply_highlight_rolloff_cpu(
            img_u8, enabled=True, knee=knee, beta=beta, domain=domain, color_metadata=meta
        )
        info["fallback_reason"] = f"gpu_8bit_shader_limited_to_srgb_bt709_transfer_was_{meta['transfer']}"
        return out, info

    gpu = gpu_shader.get_gpu_service()
    if gpu.available and hasattr(gpu, "render_highlight_rolloff"):
        dom_int = (2 if meta["transfer"] == "bt709" else 1) if domain == "linear_light" else 0
        res = gpu.render_highlight_rolloff(img_u8, knee=float(knee), beta=float(beta), domain_mode=dom_int)
        if res is not None:
            return res, {
                "enabled": True,
                "domain": domain,
                "knee": float(knee),
                "beta": float(beta),
                "color_metadata": meta,
                "backend": gpu.info.get("backend", "opengl_glsl"),
                "gl_renderer": gpu.info.get("gl_renderer", ""),
            }
    out, info = apply_highlight_rolloff_cpu(
        img_u8, enabled=True, knee=knee, beta=beta, domain=domain, color_metadata=meta
    )
    info["fallback_reason"] = "gpu_service_unavailable"
    return out, info


def compare_cpu_vs_gpu_rolloff(
    img_u8: np.ndarray,
    *,
    knee: float = 0.72,
    beta: float = 0.55,
    domain: str = "linear_light",
    color_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Full-frame per-channel CPU vs GLSL parity check (target 8-bit max_diff <= 1; 0/255 exact passthrough)."""
    meta = validate_color_metadata(color_metadata or {"transfer": "srgb", "primaries": "bt709"})
    cpu_out, cpu_info = apply_highlight_rolloff_cpu(
        img_u8, enabled=True, knee=knee, beta=beta, domain=domain, color_metadata=meta
    )
    gpu_out, gpu_info = apply_highlight_rolloff_gpu(
        img_u8, enabled=True, knee=knee, beta=beta, domain=domain, color_metadata=meta
    )
    gpu_executed = bool(gpu_info.get("enabled") and "fallback_reason" not in gpu_info and gpu_info["backend"] != "cpu_numpy_f32")

    diff = np.abs(cpu_out.astype(np.int32) - gpu_out.astype(np.int32))
    per_ch_max = [int(diff[:, :, c].max()) for c in range(3)]
    max_diff = int(diff.max())
    gt1_coords = np.argwhere(np.any(diff > 1, axis=-1))
    samples_gt1 = [
        {
            "y": int(y), "x": int(x),
            "in_rgb": [int(v) for v in img_u8[y, x]],
            "cpu_rgb": [int(v) for v in cpu_out[y, x]],
            "gpu_rgb": [int(v) for v in gpu_out[y, x]],
            "abs_diff": [int(v) for v in diff[y, x]],
        }
        for y, x in gt1_coords[:20]
    ]

    # Exact 0 and 255 endpoint passthrough check on both CPU & GPU outputs
    zero_mask = np.all(img_u8 == 0, axis=-1)
    white = np.iinfo(img_u8.dtype).max
    one_mask = np.all(img_u8 == white, axis=-1)
    zero_ok_cpu = bool(np.all(cpu_out[zero_mask] == 0)) if np.any(zero_mask) else None
    one_ok_cpu = bool(np.all(cpu_out[one_mask] == white)) if np.any(one_mask) else None
    zero_ok_gpu = bool(np.all(gpu_out[zero_mask] == 0)) if np.any(zero_mask) else None
    one_ok_gpu = bool(np.all(gpu_out[one_mask] == white)) if np.any(one_mask) else None

    return {
        "gpu_executed": gpu_executed,
        "gpu_backend": gpu_info.get("backend"),
        "gl_renderer": gpu_info.get("gl_renderer", ""),
        "domain": domain,
        "knee": float(knee),
        "beta": float(beta),
        "max_abs_diff_rgb": per_ch_max,
        "max_abs_diff_overall": max_diff,
        "within_1_u8_target": max_diff <= 1,
        "pixels_exceeding_1_count": int(len(gt1_coords)),
        "samples_exceeding_1": samples_gt1,
        "endpoint_0_exact_cpu": zero_ok_cpu,
        "endpoint_255_exact_cpu": one_ok_cpu,
        "endpoint_0_exact_gpu": zero_ok_gpu,
        "endpoint_255_exact_gpu": one_ok_gpu,
    }


def _rgb_hue_deg(rgb_u8: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    f = rgb_u8.astype(np.float32) / 255.0
    mx = np.max(f, axis=-1)
    mn = np.min(f, axis=-1)
    d = mx - mn
    sat = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0.0)
    h = np.zeros_like(mx)
    nz = d > 1e-5
    r, g, b = f[:, :, 0], f[:, :, 1], f[:, :, 2]
    m_r = nz & (mx == r)
    m_g = nz & (mx == g) & (~m_r)
    m_b = nz & (~m_r) & (~m_g)
    h[m_r] = (60.0 * ((g[m_r] - b[m_r]) / d[m_r])) % 360.0
    h[m_g] = (60.0 * ((b[m_g] - r[m_g]) / d[m_g]) + 120.0) % 360.0
    h[m_b] = (60.0 * ((r[m_b] - g[m_b]) / d[m_b]) + 240.0) % 360.0
    return h, sat


def audit_rolloff_quality(
    orig_u8: np.ndarray,
    proc_u8: np.ndarray,
    *,
    regions: dict[str, tuple[int, int, int, int]] | None = None,
) -> dict[str, Any]:
    """Inspect dark lines, face/eye regions, hue drift, gradient smoothness, and highlight fraction."""
    l_orig = 0.2126 * orig_u8[:, :, 0] + 0.7152 * orig_u8[:, :, 1] + 0.0722 * orig_u8[:, :, 2]
    l_proc = 0.2126 * proc_u8[:, :, 0] + 0.7152 * proc_u8[:, :, 1] + 0.0722 * proc_u8[:, :, 2]
    abs_diff = np.abs(orig_u8.astype(np.int16) - proc_u8.astype(np.int16))

    # Dark ink lines (luma < 40)
    dark_mask = l_orig < 40.0
    dark_max_diff = int(abs_diff[dark_mask].max()) if np.any(dark_mask) else 0

    # Hue shift on saturated pixels (sat >= 0.25 and luma >= 40)
    h0, s0 = _rgb_hue_deg(orig_u8)
    h1, _ = _rgb_hue_deg(proc_u8)
    sat_mask = (s0 >= 0.25) & (l_orig >= 40.0)
    if np.any(sat_mask):
        dh = np.abs(h1[sat_mask] - h0[sat_mask])
        dh = np.minimum(dh, 360.0 - dh)
        hue_p95_deg = round(float(np.percentile(dh, 95)), 3)
        hue_max_deg = round(float(np.max(dh)), 3)
    else:
        hue_p95_deg, hue_max_deg = 0.0, 0.0

    # Gradient smoothness (second derivative along x in highlight band)
    d2_orig = np.abs(np.diff(l_orig, n=2, axis=1))
    d2_proc = np.abs(np.diff(l_proc, n=2, axis=1))
    grad_smooth_ratio = round(float(np.mean(d2_proc) / max(float(np.mean(d2_orig)), 1e-6)), 4)

    region_metrics: dict[str, Any] = {}
    for name, (x0, y0, x1, y1) in (regions or {}).items():
        ro = l_orig[y0:y1, x0:x1]
        rp = l_proc[y0:y1, x0:x1]
        rd = abs_diff[y0:y1, x0:x1]
        region_metrics[name] = {
            "mean_luma_orig": round(float(np.mean(ro)), 3),
            "mean_luma_proc": round(float(np.mean(rp)), 3),
            "mean_luma_delta": round(float(np.mean(rp - ro)), 3),
            "max_rgb_abs_diff": int(rd.max()) if rd.size else 0,
            "performance_preserved": abs(float(np.mean(rp - ro))) <= 4.0,
        }

    return {
        "dark_lines_max_rgb_diff": dark_max_diff,
        "dark_lines_untouched": dark_max_diff == 0,
        "hue_shift_p95_deg": hue_p95_deg,
        "hue_shift_max_deg": hue_max_deg,
        "gradient_d2_ratio_proc_over_orig": grad_smooth_ratio,
        "highlight_ge235_orig_pct": round(float(np.mean(l_orig >= 235.0) * 100.0), 3),
        "highlight_ge235_proc_pct": round(float(np.mean(l_proc >= 235.0) * 100.0), 3),
        "regions": region_metrics,
    }


def audit_temporal_flicker_vs_motion(
    orig_seq: list[np.ndarray],
    proc_seq: list[np.ndarray],
    *,
    known_shifts_xy: list[tuple[int, int]] | None = None,
) -> dict[str, Any]:
    """Separate camera/subject motion from algorithm-induced temporal flicker using motion compensation."""
    if len(orig_seq) < 2 or len(orig_seq) != len(proc_seq):
        return {"status": "insufficient_frames"}

    raw_orig_diffs: list[float] = []
    raw_proc_diffs: list[float] = []
    mc_orig_diffs: list[float] = []
    mc_proc_diffs: list[float] = []

    for i in range(1, len(orig_seq)):
        o0, o1 = orig_seq[i - 1].astype(np.float32), orig_seq[i].astype(np.float32)
        p0, p1 = proc_seq[i - 1].astype(np.float32), proc_seq[i].astype(np.float32)
        raw_orig_diffs.append(float(np.mean(np.abs(o1 - o0))))
        raw_proc_diffs.append(float(np.mean(np.abs(p1 - p0))))

        dx, dy = (known_shifts_xy[i - 1] if known_shifts_xy and i - 1 < len(known_shifts_xy) else (0, 0))
        if dx != 0 or dy != 0:
            # Align frame i-1 onto frame i and crop interior to avoid wrap artifacts
            o0_al = np.roll(np.roll(o0, dx, axis=1), dy, axis=0)
            p0_al = np.roll(np.roll(p0, dx, axis=1), dy, axis=0)
            mx, my = abs(dx) + 1, abs(dy) + 1
            o_mc = float(np.mean(np.abs(o1[my:-my, mx:-mx] - o0_al[my:-my, mx:-mx])))
            p_mc = float(np.mean(np.abs(p1[my:-my, mx:-mx] - p0_al[my:-my, mx:-mx])))
        else:
            o_mc = raw_orig_diffs[-1]
            p_mc = raw_proc_diffs[-1]
        mc_orig_diffs.append(o_mc)
        mc_proc_diffs.append(p_mc)

    alg_flicker_excess = round(float(np.mean(mc_proc_diffs) - np.mean(mc_orig_diffs)), 4)
    return {
        "frames_compared": len(orig_seq) - 1,
        "raw_mean_diff_orig": round(float(np.mean(raw_orig_diffs)), 4),
        "raw_mean_diff_proc": round(float(np.mean(raw_proc_diffs)), 4),
        "motion_compensated_diff_orig": round(float(np.mean(mc_orig_diffs)), 4),
        "motion_compensated_diff_proc": round(float(np.mean(mc_proc_diffs)), 4),
        "algorithm_flicker_excess_u8": alg_flicker_excess,
        "algorithm_flicker_detected": alg_flicker_excess > 0.25,
    }
