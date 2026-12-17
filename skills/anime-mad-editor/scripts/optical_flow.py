"""Next-Gen Anime Optical Flow & Camera-vs-Foreground Motion Decomposition Engine (v1.6.0).

Goes far beyond plain 2D FFT global phase correlation — even without external pretrained neural weights —
while ALSO supporting all major open-source ONNX deep optical flow models (NeuFlow v2, RAFT-Small, SEA-RAFT, GMFlow/UniMatch):
  1. Zero-Padded Photometrically-Verified Coarse Translation Pre-Warp (`_estimate_coarse_translation`) +
     Lucas-Kanade with brightness and gradient constancy (`gpu_shader.OPTICAL_FLOW_LK_FRAG_GLSL` & 4-level NumPy Pyramid):
     tracks ultra-fast whip-pans & `hold2`/`hold3` multi-frame displacements (up to ~60px on 160x90) without pyramid saturation
     or circular FFT wrap-around, while staying locked onto anime ink outlines through sudden lens flares and flashes!
  2. Shot-Cut Pair Guard (`_is_hard_cut_pair`) & Per-Pair Reliability-Weighted Fusion: never computes optical flow across
     a hard cut inside the sample window and downweights heavily disoccluded/non-overlapping pairs automatically.
  3. Edge-Preserving Bilateral Flow Regularization (`_edge_preserving_smooth`) + Per-Pair Forward-Backward Consistency
     Occlusion Check (`compute_fb_occlusion_mask`).
  4. RANSAC 2D affine Camera Ego-Motion Decomposition + Residual Foreground Multi-Body Clustering
     (`decompose_camera_and_foreground`) with dynamic speed bounds, diagonal-line aperture-drift rejection, and
     static-background tiny-flicker gating.
  5. Eye-Trace Visual Focal Point & Lighting-Mood Extractor (`estimate_visual_focus_and_lighting`) for smooth cut continuity!
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image

import gpu_shader
import ort_bridge


# ---------- 1. Fast Grayscale, Edge-Preserving Bilateral Smoothing & Warping Utilities ----------

def _to_gray(rgb: np.ndarray, w: int, h: int) -> np.ndarray:
    im = Image.fromarray(rgb, mode="RGB").resize((w, h), Image.Resampling.BILINEAR)
    arr = np.asarray(im, dtype=np.float32)
    return 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]


def _box_sum(arr: np.ndarray, radius: int) -> np.ndarray:
    r = max(1, int(radius))
    p_x = np.pad(arr, ((0, 0), (r + 1, r)), mode="edge")
    cs_x = np.cumsum(p_x, axis=1, dtype=np.float64)
    h_sum = (cs_x[:, 2 * r + 1:] - cs_x[:, :-2 * r - 1]).astype(np.float32)
    p_y = np.pad(h_sum, ((r + 1, r), (0, 0)), mode="edge")
    cs_y = np.cumsum(p_y, axis=0, dtype=np.float64)
    return (cs_y[2 * r + 1:, :] - cs_y[:-2 * r - 1, :]).astype(np.float32)


def _box_blur(arr: np.ndarray, radius: int) -> np.ndarray:
    area = float((2 * max(1, int(radius)) + 1) ** 2)
    return _box_sum(arr, radius) / area


def _edge_preserving_smooth(flow: np.ndarray, guide_gray: np.ndarray, sigma_r: float = 18.0) -> np.ndarray:
    """Fast vectorized 3x3 cross/box edge-preserving bilateral flow smoothing guided by anime ink contours.
    Prevents motion vectors of opposing crossing characters from smearing across sharp cel outlines!"""
    f_pad = np.pad(flow, ((1, 1), (1, 1)), mode="edge")
    g_pad = np.pad(guide_gray, ((1, 1), (1, 1)), mode="edge")
    g_c = guide_gray
    inv_2s2 = 1.0 / max(1.0, 2.0 * sigma_r * sigma_r)

    acc = flow * 1.25
    wsum = np.full_like(flow, 1.25, dtype=np.float32)
    for dy, dx, sp_w in (
        (-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
        (-1, -1, 0.7), (-1, 1, 0.7), (1, -1, 0.7), (1, 1, 0.7),
    ):
        g_n = g_pad[1 + dy:1 + dy + g_c.shape[0], 1 + dx:1 + dx + g_c.shape[1]]
        f_n = f_pad[1 + dy:1 + dy + g_c.shape[0], 1 + dx:1 + dx + g_c.shape[1]]
        w = sp_w * np.exp(-((g_n - g_c) ** 2) * inv_2s2).astype(np.float32)
        acc += f_n * w
        wsum += w
    return acc / np.maximum(wsum, 1e-5)


def _bilinear_sample(img: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    h, w = img.shape
    xc = np.clip(x, 0.0, float(w - 1) - 1e-4)
    yc = np.clip(y, 0.0, float(h - 1) - 1e-4)
    x0 = np.floor(xc).astype(np.int32)
    y0 = np.floor(yc).astype(np.int32)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    wx = (xc - x0).astype(np.float32)
    wy = (yc - y0).astype(np.float32)
    return (
        (img[y0, x0] * (1.0 - wx) + img[y0, x1] * wx) * (1.0 - wy)
        + (img[y1, x0] * (1.0 - wx) + img[y1, x1] * wx) * wy
    )


def _structure_texture_energy(gray: np.ndarray, radius: int = 3) -> np.ndarray:
    ix = np.zeros_like(gray, dtype=np.float32)
    iy = np.zeros_like(gray, dtype=np.float32)
    ix[:, 1:-1] = 0.5 * (gray[:, 2:] - gray[:, :-2])
    iy[1:-1, :] = 0.5 * (gray[2:, :] - gray[:-2, :])
    return _box_sum(ix * ix + iy * iy, radius)


def _phase_corr_2d(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    h, w = a.shape
    fa = np.fft.rfft2(a)
    fb = np.fft.rfft2(b)
    cross = fb * np.conj(fa)
    cps = cross / np.maximum(np.abs(cross), 1e-6)
    corr = np.fft.irfft2(cps, s=(h, w))
    flat = int(np.argmax(corr))
    py, px = divmod(flat, w)
    peak = float(corr[py, px])
    dy = float(py if py <= h // 2 else py - h)
    dx = float(px if px <= w // 2 else px - w)
    if 0 < px < w - 1:
        l, c, r = float(corr[py, px - 1]), peak, float(corr[py, px + 1])
        denom = l - 2.0 * c + r
        if abs(denom) > 1e-6:
            dx += max(-0.5, min(0.5, 0.5 * (l - r) / denom))
    if 0 < py < h - 1:
        u, c, d = float(corr[py - 1, px]), peak, float(corr[py + 1, px])
        denom = u - 2.0 * c + d
        if abs(denom) > 1e-6:
            dy += max(-0.5, min(0.5, 0.5 * (u - d) / denom))
    return dx, dy, peak


def _still_border(ga, gb):
    """A fixed textured surround contradicts a global pan, even with a large moving centre."""
    h, w = ga.shape
    rim = np.ones_like(ga, bool)
    rim[h//8:h-h//8, w//8:w-w//8] = False
    delta = np.abs(gb - ga)
    return (float(ga[rim].std()) > 4.5 and float(np.mean(delta[rim] <= 1.5)) > .90
            and float(np.mean(delta[~rim] > 6.)) > .12)


def _estimate_coarse_translation(ga: np.ndarray, gb: np.ndarray) -> tuple[float, float, bool]:
    """Propose large translations by padded FFT. Confirm on overlapping real pixels."""
    h, w = ga.shape
    if min(float(ga.std()), float(gb.std())) < .8 or _still_border(ga, gb):
        return 0.0, 0.0, False

    # 2x downsampled anti-aliased arrays zero-padded to (2*sh, 2*sw) -> zero circular wrap-around!
    sh, sw = max(16, h // 2), max(24, w // 2)
    ba = _box_blur(ga, 1)
    bb = _box_blur(gb, 1)
    ys_s = np.linspace(0.0, h - 1.0, sh, dtype=np.float32)[:, None]
    xs_s = np.linspace(0.0, w - 1.0, sw, dtype=np.float32)[None, :]
    sa = _bilinear_sample(ba, xs_s, ys_s)
    sb = _bilinear_sample(bb, xs_s, ys_s)

    win_y = np.hanning(sh).astype(np.float32)[:, None]
    win_x = np.hanning(sw).astype(np.float32)[None, :]
    win2 = win_y * win_x
    za = np.zeros((sh * 2, sw * 2), dtype=np.float32)
    zb = np.zeros((sh * 2, sw * 2), dtype=np.float32)
    za[:sh, :sw] = (sa - float(sa.mean())) * win2
    zb[:sh, :sw] = (sb - float(sb.mean())) * win2

    fa = np.fft.rfft2(za)
    fb = np.fft.rfft2(zb)
    cross = fb * np.conj(fa)
    mag = np.abs(cross)
    reg = 0.05 * float(mag.mean()) + 1e-6
    corr_reg = np.fft.irfft2(cross / (mag + reg), s=(sh * 2, sw * 2))
    corr_raw = np.fft.irfft2(cross, s=(sh * 2, sw * 2))

    sx_scale = float(w) / float(sw)
    sy_scale = float(h) / float(sh)
    ph, pw = sh * 2, sw * 2

    def _top_peaks(cmap: np.ndarray, k: int = 3) -> list[tuple[float, float]]:
        work = cmap.copy()
        out = []
        for _ in range(k):
            flat = int(np.argmax(work))
            py, px = divmod(flat, pw)
            dy_s = float(py if py <= ph // 2 else py - ph)
            dx_s = float(px if px <= pw // 2 else px - pw)
            # Suppress a 5x5 neighborhood around each extracted peak
            # The zero-lag neighbourhood straddles both edges of an FFT array.
            work[np.ix_((np.arange(py-2, py+3) % ph), (np.arange(px-2, px+3) % pw))] = -np.inf
            out.append((dx_s * sx_scale, dy_s * sy_scale))
        return out

    candidates = _top_peaks(corr_reg, 3) + _top_peaks(corr_raw, 2)
    best_dx, best_dy, best_gain, best_ok = 0., 0., 0., False
    seen = set()
    for dx_c, dy_c in candidates:
        if math.hypot(dx_c, dy_c) < 4.0:
            continue
        # Probe whole-pixel neighbours of the half-resolution peak, including odd shifts.
        for dy in range(round(dy_c)-1, round(dy_c)+2):
            for dx in range(round(dx_c)-1, round(dx_c)+2):
                if (dx,dy) in seen or abs(dx) > .72*w or abs(dy) > .72*h:
                    continue
                seen.add((dx,dy))
                x0, x1 = max(0,-dx), min(w,w-dx)
                y0, y1 = max(0,-dy), min(h,h-dy)
                if (y1-y0)*(x1-x0) < .22*h*w:
                    continue
                a = ga[y0:y1,x0:x1]
                raw = float(np.mean(np.abs(gb[y0:y1,x0:x1] - a)))
                shifted = float(np.mean(np.abs(gb[y0+dy:y1+dy,x0+dx:x1+dx] - a)))
                gain = raw - shifted
                # Rank by reduction in total error, not just the easiest overlap.
                score = gain * (a.size / ga.size)
                if score <= best_gain or shifted > 34:
                    continue
                contrast = float(a.std())
                if contrast < .8:
                    continue
                # Demand a stronger relative win at low signal, not a fixed 2.2 code values.
                if gain < max(min(2.2, .4*contrast), raw*(.35 if contrast < 5 else .12)):
                    continue
                best_gain, best_dx, best_dy, best_ok = score, float(dx), float(dy), True

    return best_dx, best_dy, best_ok


def _is_hard_cut_pair(frame_a: np.ndarray, frame_b: np.ndarray) -> bool:
    """Pairwise cut candidate. Transient flashes require the adjacent frame as context."""
    sa = np.asarray(Image.fromarray(frame_a, mode="RGB").resize((80, 45), Image.Resampling.BILINEAR), dtype=np.float32)
    sb = np.asarray(Image.fromarray(frame_b, mode="RGB").resize((80, 45), Image.Resampling.BILINEAR), dtype=np.float32)
    # Compensate global exposure flashes before comparing color distributions
    shift = float(sb.mean() - sa.mean())
    # Black or white frames have no motion correspondences.
    def blank(x):
        return float(x.std()) < 3 and (float(x.mean()) < 8 or float(x.mean()) > 247)
    if blank(sa) != blank(sb):
        return True
    if abs(shift) >= 3.0:
        sb = np.clip(sb - shift, 0.0, 255.0)

    hist_l1 = 0.0
    for ch in range(3):
        ha, _ = np.histogram(sa[:, :, ch], bins=16, range=(0.0, 256.0))
        hb, _ = np.histogram(sb[:, :, ch], bins=16, range=(0.0, 256.0))
        ha = ha.astype(np.float32) / max(1.0, float(ha.sum()))
        hb = hb.astype(np.float32) / max(1.0, float(hb.sum()))
        hist_l1 += float(np.abs(ha - hb).sum()) * 0.5
    hist_dist = hist_l1 / 3.0
    ga = 0.2126 * sa[:, :, 0] + 0.7152 * sa[:, :, 1] + 0.0722 * sa[:, :, 2]
    gb = 0.2126 * sb[:, :, 0] + 0.7152 * sb[:, :, 1] + 0.0722 * sb[:, :, 2]
    mad = float(np.mean(np.abs(gb - ga)))
    a_blk = ga.reshape(9, 5, 16, 5).mean(axis=(1, 3)).ravel()
    b_blk = gb.reshape(9, 5, 16, 5).mean(axis=(1, 3)).ravel()
    a_c = a_blk - float(a_blk.mean())
    b_c = b_blk - float(b_blk.mean())
    corr = float(np.dot(a_c, b_c) / max(1e-6, float(np.linalg.norm(a_c) * np.linalg.norm(b_c))))
    candidate = ((hist_dist >= .58 and mad >= 18.) or (hist_dist >= .42 and mad >= 30.)
                 or (hist_dist >= .34 and corr <= .22 and mad >= 14.))
    # Detect a rearrangement of the same palette. Keep a veto for translated shots.
    if not candidate and mad >= 14.:
        a0, b0 = ga - ga.mean(), gb - gb.mean()
        denom = float(np.linalg.norm(a0)*np.linalg.norm(b0))
        if denom > 1e-6:
            peak = np.fft.irfft2(np.fft.rfft2(a0).conj()*np.fft.rfft2(b0), s=a0.shape).max()
            candidate = float(peak)/denom < .20
    return bool(candidate and not _estimate_coarse_translation(ga, gb)[2])


# ---------- 2. Log-Polar Fourier-Mellin Transform (Large-Angle Rotation & Zoom Anchor) ----------

def estimate_rotation_and_zoom(frame_a: np.ndarray, frame_b: np.ndarray, size: int = 128) -> dict:
    ga = _to_gray(frame_a, size, size)
    gb = _to_gray(frame_b, size, size)
    if float(np.std(ga)) < 2.0 or float(np.std(gb)) < 2.0:
        return {"rotation_deg": 0.0, "zoom_scale": 1.0, "confidence": 0.0}

    win1 = np.hanning(size).astype(np.float32)
    win2 = np.outer(win1, win1)
    a_w = (ga - float(np.mean(ga))) * win2
    b_w = (gb - float(np.mean(gb))) * win2

    mag_a = np.log1p(np.abs(np.fft.fftshift(np.fft.fft2(a_w)))).astype(np.float32)
    mag_b = np.log1p(np.abs(np.fft.fftshift(np.fft.fft2(b_w)))).astype(np.float32)

    yy, xx = np.mgrid[0:size, 0:size]
    cy, cx = size * 0.5, size * 0.5
    rad_grid = np.hypot(xx - cx, yy - cy)
    hp = np.clip((rad_grid - 3.5) / 6.0, 0.0, 1.0).astype(np.float32)
    mag_a *= hp
    mag_b *= hp

    n_theta, n_rho = size, size
    r_min, r_max = 4.0, size * 0.46
    thetas = np.linspace(0.0, math.pi, n_theta, endpoint=False, dtype=np.float32)[:, None]
    log_rs = np.linspace(math.log(r_min), math.log(r_max), n_rho, dtype=np.float32)[None, :]
    rs = np.exp(log_rs)
    lp_a = _bilinear_sample(mag_a, cx + rs * np.cos(thetas), cy + rs * np.sin(thetas))
    lp_b = _bilinear_sample(mag_b, cx + rs * np.cos(thetas), cy + rs * np.sin(thetas))
    r_win = np.hanning(n_rho).astype(np.float32)[None, :]
    lp_a = (lp_a - float(np.mean(lp_a))) * r_win
    lp_b = (lp_b - float(np.mean(lp_b))) * r_win

    d_rho, d_theta, conf = _phase_corr_2d(lp_a, lp_b)
    rot_deg = float(d_theta * (180.0 / float(n_theta)))
    if rot_deg > 90.0:
        rot_deg -= 180.0
    elif rot_deg < -90.0:
        rot_deg += 180.0

    log_step = (math.log(r_max) - math.log(r_min)) / float(max(1, n_rho - 1))
    zoom_scale = float(math.exp(max(-0.5, min(0.5, -d_rho * log_step))))
    if conf < 0.045:
        return {"rotation_deg": 0.0, "zoom_scale": 1.0, "confidence": round(conf, 4)}
    return {"rotation_deg": round(rot_deg, 3), "zoom_scale": round(zoom_scale, 4), "confidence": round(conf, 4)}


# ---------- 3. Dense Optical Flow Backends (ONNX NeuFlow/RAFT/SEA-RAFT/UniMatch -> DIS -> GPU LK -> NumPy LK) ----------

def _build_pyramid(gray_a: np.ndarray, gray_b: np.ndarray, levels: int = 4) -> tuple[list[np.ndarray], list[np.ndarray]]:
    pyr_a = [gray_a.astype(np.float32)]
    pyr_b = [gray_b.astype(np.float32)]
    for _ in range(1, levels):
        prev_a, prev_b = pyr_a[-1], pyr_b[-1]
        nh, nw = max(12, prev_a.shape[0] // 2), max(16, prev_a.shape[1] // 2)
        if nh == prev_a.shape[0] and nw == prev_a.shape[1]:
            break
        ba = _box_blur(prev_a, 1)
        bb = _box_blur(prev_b, 1)
        ys = np.linspace(0.0, prev_a.shape[0] - 1.0, nh, dtype=np.float32)[:, None]
        xs = np.linspace(0.0, prev_a.shape[1] - 1.0, nw, dtype=np.float32)[None, :]
        pyr_a.append(_bilinear_sample(ba, xs, ys))
        pyr_b.append(_bilinear_sample(bb, xs, ys))
    return pyr_a, pyr_b


def compute_dense_flow_gpu_pyramid(gray_a: np.ndarray, gray_b: np.ndarray,
                                   levels: int = 4, iters_per_level: int = 2,
                                   gamma: float = 0.45) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """Default-ON OpenGL GLSL 4-level pyramidal LK (Brightness + Gradient Constancy) dense optical flow
    paired with contour-respecting bilateral edge-preserving smoothing!"""
    gpu = gpu_shader.get_gpu_service()
    if not gpu.available:
        return None
    pyr_a, pyr_b = _build_pyramid(gray_a, gray_b, levels=levels)
    u = np.zeros_like(pyr_a[-1], dtype=np.float32)
    v = np.zeros_like(pyr_a[-1], dtype=np.float32)
    tex_e = np.zeros_like(pyr_a[-1], dtype=np.float32)

    for lvl in range(len(pyr_a) - 1, -1, -1):
        ia_f = pyr_a[lvl]
        ia_u8 = np.clip(ia_f, 0, 255).astype(np.uint8)
        ib_u8 = np.clip(pyr_b[lvl], 0, 255).astype(np.uint8)
        h, w = ia_u8.shape
        if u.shape != (h, w):
            sy = float(h) / max(1, u.shape[0])
            sx = float(w) / max(1, u.shape[1])
            ys = np.linspace(0.0, u.shape[0] - 1.0, h, dtype=np.float32)[:, None]
            xs = np.linspace(0.0, u.shape[1] - 1.0, w, dtype=np.float32)[None, :]
            u = _bilinear_sample(u, xs, ys) * sx
            v = _bilinear_sample(v, xs, ys) * sy

        for _ in range(iters_per_level):
            res = gpu.run_flow_lk_step(ia_u8, ib_u8, (u, v), reg=180.0, gamma=gamma)
            if res is None:
                return None
            u, v, tex_e = res
            u = _edge_preserving_smooth(u, ia_f, sigma_r=18.0)
            v = _edge_preserving_smooth(v, ia_f, sigma_r=18.0)
    return u, v, tex_e


def compute_dense_flow_numpy_pyramid(gray_a: np.ndarray, gray_b: np.ndarray,
                                     levels: int = 4, win_radius: int = 4,
                                     iters_per_level: int = 2,
                                     gamma: float = 0.45) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Pure-NumPy 4-level coarse-to-fine LK (Brightness + Gradient Constancy) + Edge-Preserving Bilateral Optical Flow."""
    pyr_a, pyr_b = _build_pyramid(gray_a, gray_b, levels=levels)
    u = np.zeros_like(pyr_a[-1], dtype=np.float32)
    v = np.zeros_like(pyr_a[-1], dtype=np.float32)
    tex_e = np.zeros_like(pyr_a[-1], dtype=np.float32)

    for lvl in range(len(pyr_a) - 1, -1, -1):
        ia, ib = pyr_a[lvl], pyr_b[lvl]
        h, w = ia.shape
        if u.shape != (h, w):
            sy = float(h) / max(1, u.shape[0])
            sx = float(w) / max(1, u.shape[1])
            ys = np.linspace(0.0, u.shape[0] - 1.0, h, dtype=np.float32)[:, None]
            xs = np.linspace(0.0, u.shape[1] - 1.0, w, dtype=np.float32)[None, :]
            u = _bilinear_sample(u, xs, ys) * sx
            v = _bilinear_sample(v, xs, ys) * sy

        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        ix = np.zeros_like(ia)
        iy = np.zeros_like(ia)
        ix[:, 1:-1] = 0.5 * (ia[:, 2:] - ia[:, :-2])
        iy[1:-1, :] = 0.5 * (ia[2:, :] - ia[:-2, :])

        # Second spatial derivatives for Gradient-constancy LK gradient constancy
        ixx = np.zeros_like(ia)
        iyy = np.zeros_like(ia)
        ixy = np.zeros_like(ia)
        ixx[:, 1:-1] = 0.5 * (ix[:, 2:] - ix[:, :-2])
        iyy[1:-1, :] = 0.5 * (iy[2:, :] - iy[:-2, :])
        ixy[1:-1, :] = 0.5 * (ix[2:, :] - ix[:-2, :])

        sxx_b = _box_sum(ix * ix, win_radius)
        syy_b = _box_sum(iy * iy, win_radius)
        sxy_b = _box_sum(ix * iy, win_radius)
        tex_e = sxx_b + syy_b

        sxx = sxx_b + gamma * _box_sum(ixx * ixx + ixy * ixy, win_radius)
        syy = syy_b + gamma * _box_sum(ixy * ixy + iyy * iyy, win_radius)
        sxy = sxy_b + gamma * _box_sum(ixx * ixy + ixy * iyy, win_radius)

        reg = 180.0
        a11 = sxx + reg
        a22 = syy + reg
        inv_det = 1.0 / np.maximum(a11 * a22 - sxy * sxy, 1e-4)

        for _ in range(iters_per_level):
            ib_w = _bilinear_sample(ib, xx + u, yy + v)
            it = ib_w - ia
            sxt = _box_sum(ix * it, win_radius)
            syt = _box_sum(iy * it, win_radius)
            if gamma > 1e-4:
                ibx = np.zeros_like(ib_w)
                iby = np.zeros_like(ib_w)
                ibx[:, 1:-1] = 0.5 * (ib_w[:, 2:] - ib_w[:, :-2])
                iby[1:-1, :] = 0.5 * (ib_w[2:, :] - ib_w[:-2, :])
                gxt, gyt = ibx - ix, iby - iy
                sxt = sxt + gamma * _box_sum(ixx * gxt + ixy * gyt, win_radius)
                syt = syt + gamma * _box_sum(ixy * gxt + iyy * gyt, win_radius)
            du = np.clip(-(a22 * sxt - sxy * syt) * inv_det, -4.5, 4.5)
            dv = np.clip(-(-sxy * sxt + a11 * syt) * inv_det, -4.5, 4.5)
            u = _edge_preserving_smooth(np.clip(u + du, -24.0, 24.0), ia, sigma_r=18.0)
            v = _edge_preserving_smooth(np.clip(v + dv, -24.0, 24.0), ia, sigma_r=18.0)

    return u, v, tex_e


class OnnxOpticalFlowBackend:
    """Offline Deep Optical Flow runner for exported NeuFlow v2 / RAFT-Small / SEA-RAFT / GMFlow / UniMatch `.onnx` models.

    Upgrades (v1.5.1):
      - Persistent DirectML GPU / CUDA / CoreML / CPU worker (loads model ONCE per run).
      - Auto-detects static model input dimensions `(H, W)` & rescales flow vectors proportionally.
      - Auto-selects exact preprocessing per architecture:
          * `raft` / `sea_raft` / `searaft` -> `neg_one_one` (`[-1, 1]`, Torchvision / Princeton SEA-RAFT spec)
          * `gmflow` / `unimatch` / `raw255` -> `raw_255` (`[0, 255]`)
          * `neuflow` / default -> `zero_one` (`[0, 1]`, `ibaiGorordo/ONNX-NeuFlowV2-Optical-Flow` spec)
      - Handles multi-output models like SEA-RAFT `(flow, uncertainty_info)` cleanly by picking the 2-channel flow tensor!
    """

    def __init__(self, model_path: Path, prefer_gpu: bool = True, input_norm: str = "auto"):
        self.model_path = Path(model_path).resolve()
        self.sess = ort_bridge.UnifiedOnnxSession(self.model_path, prefer_gpu=prefer_gpu)
        self.provider = self.sess.active_provider
        self.runtime = self.sess.backend

        low = self.model_path.name.lower()
        if input_norm == "auto":
            if "raft" in low:
                self.input_norm = "neg_one_one"
            elif any(tok in low for tok in ("gmflow", "unimatch", "raw255")):
                self.input_norm = "raw_255"
            else:
                self.input_norm = "zero_one"
        else:
            self.input_norm = input_norm

        self.fixed_hw: tuple[int, int] | None = None
        if self.sess.input_names:
            sh = self.sess.input_shapes.get(self.sess.input_names[0]) or []
            if len(sh) == 4 and sh[2] > 0 and sh[3] > 0:
                self.fixed_hw = (int(sh[2]), int(sh[3]))

    def _normalize_rgb(self, arr_f32: np.ndarray) -> np.ndarray:
        if self.input_norm == "neg_one_one":
            return (arr_f32 / 255.0) * 2.0 - 1.0
        if self.input_norm == "raw_255":
            return arr_f32
        return arr_f32 / 255.0

    def compute_flow(self, frame_a: np.ndarray, frame_b: np.ndarray,
                     width: int = 160, height: int = 96) -> tuple[np.ndarray, np.ndarray]:
        if self.fixed_hw is not None:
            mh, mw = self.fixed_hw
        else:
            mw = max(32, int(round(width / 8.0)) * 8)
            mh = max(32, int(round(height / 8.0)) * 8)

        a_im = np.asarray(Image.fromarray(frame_a, mode="RGB").resize((mw, mh), Image.Resampling.BILINEAR), dtype=np.float32)
        b_im = np.asarray(Image.fromarray(frame_b, mode="RGB").resize((mw, mh), Image.Resampling.BILINEAR), dtype=np.float32)
        t_a = np.transpose(self._normalize_rgb(a_im), (2, 0, 1))[None, ...]
        t_b = np.transpose(self._normalize_rgb(b_im), (2, 0, 1))[None, ...]

        if len(self.sess.input_names) >= 2:
            feeds = {self.sess.input_names[0]: t_a, self.sess.input_names[1]: t_b}
        else:
            feeds = {self.sess.input_names[0]: np.concatenate([t_a, t_b], axis=1)}
        outs = self.sess.run(feeds)

        # Pick the 2-channel flow tensor (handles SEA-RAFT multi-output [flow, info] cleanly!)
        flow = None
        for cand in outs:
            arr = np.asarray(cand, dtype=np.float32)
            if (arr.ndim == 4 and (arr.shape[1] == 2 or arr.shape[-1] == 2)) or (arr.ndim == 3 and arr.shape[0] == 2):
                flow = arr
                break
        if flow is None or not np.isfinite(flow).all() or (flow.ndim == 4 and flow.shape[0] != 1):
            raise ValueError("Expected one finite two-channel flow field")

        if flow.ndim == 4 and flow.shape[1] == 2:
            u, v = flow[0, 0], flow[0, 1]
        elif flow.ndim == 4 and flow.shape[-1] == 2:
            u, v = flow[0, :, :, 0], flow[0, :, :, 1]
        elif flow.ndim == 3 and flow.shape[0] == 2:
            u, v = flow[0], flow[1]
        else:
            raise ValueError(f"Unsupported ONNX optical flow output shape: {flow.shape}")

        if (u.shape[1], u.shape[0]) != (width, height):
            sx = float(width) / max(1.0, float(u.shape[1]))
            sy = float(height) / max(1.0, float(u.shape[0]))
            ys = np.linspace(0.0, u.shape[0] - 1.0, height, dtype=np.float32)[:, None]
            xs = np.linspace(0.0, u.shape[1] - 1.0, width, dtype=np.float32)[None, :]
            u = _bilinear_sample(u, xs, ys) * sx
            v = _bilinear_sample(v, xs, ys) * sy
        return u.astype(np.float32), v.astype(np.float32)

    def close(self):
        self.sess.close()


def compute_dense_flow(frame_a: np.ndarray, frame_b: np.ndarray,
                       width: int = 160, height: int = 90,
                       onnx_backend: OnnxOpticalFlowBackend | None = None,
                       use_gpu: bool = True) -> tuple[np.ndarray, np.ndarray, np.ndarray, str]:
    ga = _to_gray(frame_a, width, height)
    gb = _to_gray(frame_b, width, height)

    if onnx_backend is not None:
        u, v = onnx_backend.compute_flow(frame_a, frame_b, width=width, height=height)
        return u, v, _structure_texture_energy(ga, 3), f"onnx_{onnx_backend.runtime}_{onnx_backend.provider}"

    # Global exposure-step pre-compensation (handles sudden anime flash / brightness jumps cleanly
    # alongside Brox gradient constancy for spatially varying flares!)
    luma_shift = float(gb.mean() - ga.mean())
    if abs(luma_shift) >= 3.0:
        gb = np.clip(gb - luma_shift, 0.0, 255.0)

    try:
        import cv2
        dis = cv2.DISOpticalFlow_create(cv2.DISOpticalFlow_PRESET_FAST)
        dis.setUseSpatialPropagation(True)
        flow = dis.calc(ga.astype(np.uint8), gb.astype(np.uint8), None)
        return flow[:, :, 0].astype(np.float32), flow[:, :, 1].astype(np.float32), _structure_texture_energy(ga, 3), "opencv_dis"
    except (ImportError, AttributeError, OSError):
        pass
    except Exception as exc:
        if exc.__class__.__module__ != "cv2":
            raise

    # Coarse zero-padded global translation pre-warp for fast pans & hold2/hold3 shifts (>4px)
    tx0, ty0, has_coarse = _estimate_coarse_translation(ga, gb)
    if has_coarse:
        yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
        gb_work = _bilinear_sample(gb, xx + tx0, yy + ty0)
    else:
        gb_work = gb

    if use_gpu:
        gpu_res = compute_dense_flow_gpu_pyramid(ga, gb_work, levels=4, iters_per_level=2, gamma=0.45)
        if gpu_res is not None:
            u, v, tex_e = gpu_res
            if has_coarse:
                u = u + np.float32(tx0)
                v = v + np.float32(ty0)
            return u, v, tex_e, f"gpu_glsl_lk_{gpu_shader.get_gpu_service().info.get('backend', 'opengl')}"

    u, v, tex_e = compute_dense_flow_numpy_pyramid(ga, gb_work, levels=4, win_radius=4, iters_per_level=2, gamma=0.45)
    if has_coarse:
        u = u + np.float32(tx0)
        v = v + np.float32(ty0)
    return u, v, tex_e, "numpy_lk_pyramid"


# ---------- 4. Forward-Backward Consistency & RANSAC 2D affine Camera vs Multi-Body Foreground Decomposition ----------

def compute_fb_occlusion_mask(u_fwd: np.ndarray, v_fwd: np.ndarray,
                              u_bwd: np.ndarray, v_bwd: np.ndarray) -> tuple[np.ndarray, float]:
    """Compute Forward-Backward cycle-consistency mask (True = reliable non-occluded pixel)."""
    h, w = u_fwd.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u_back_w = _bilinear_sample(u_bwd, xx + u_fwd, yy + v_fwd)
    v_back_w = _bilinear_sample(v_bwd, xx + u_fwd, yy + v_fwd)
    fb_err = np.hypot(u_fwd + u_back_w, v_fwd + v_back_w)
    mag_sq = u_fwd * u_fwd + v_fwd * v_fwd + u_back_w * u_back_w + v_back_w * v_back_w
    thresh = 0.04 * np.sqrt(mag_sq) + 1.35
    inside = (xx + u_fwd >= 0) & (xx + u_fwd <= w-1) & (yy + v_fwd >= 0) & (yy + v_fwd <= h-1)
    reliable = (fb_err <= thresh) & inside
    return reliable, float(1.0 - reliable.mean())


def decompose_camera_and_foreground(u: np.ndarray, v: np.ndarray, valid_mask: np.ndarray,
                                    inlier_thresh: float = 0.85, n_iters: int = 85) -> dict:
    """RANSAC 2D affine Camera Ego-Motion Fit + Residual Independent Multi-Body Foreground Segmentation!

    Fits `u_cam = a1*xn + a2*yn + tx`, `v_cam = a3*xn + a4*yn + ty` on normalized centered coordinates `(xn, yn)`,
    then subtracts `(u_cam, v_cam)` to isolate independent moving characters even during simultaneous pan/zoom/rotation!
    """
    h, w = u.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w * 0.5, h * 0.5
    s_norm = float(max(h, w)) * 0.5
    xn = (xx - cx) / s_norm
    yn = (yy - cy) / s_norm

    ys, xs = np.nonzero(valid_mask)
    if len(xs) < 24:
        return {
            "cam_tx": 0.0, "cam_ty": 0.0, "cam_rot_deg": 0.0, "cam_zoom": 1.0,
            "inlier_ratio": 1.0, "u_res": np.zeros_like(u), "v_res": np.zeros_like(v),
            "foreground_subjects": [], "residual_opposing": False, "residual_opposing_angle": 0.0,
        }

    # Subsample deterministically to max 500 points for millisecond RANSAC speed
    rng = np.random.default_rng(145)
    if len(xs) > 500:
        pick = rng.choice(len(xs), size=500, replace=False)
        ys_s, xs_s = ys[pick], xs[pick]
    else:
        ys_s, xs_s = ys, xs

    x_pts = xn[ys_s, xs_s]
    y_pts = yn[ys_s, xs_s]
    u_pts = u[ys_s, xs_s]
    v_pts = v[ys_s, xs_s]
    M_all = np.stack([x_pts, y_pts, np.ones_like(x_pts)], axis=1)

    mags_pts = np.hypot(u_pts, v_pts)
    med_mag = float(np.median(mags_pts))
    max_affine = max(24.0, float(np.percentile(mags_pts, 95)) * 1.6 + 6.0)
    eff_thresh = max(inlier_thresh, 0.85 + 0.05 * med_mag)
    eff_thresh_sq = eff_thresh * eff_thresh

    best_pu = np.array([0.0, 0.0, float(np.median(u_pts))], dtype=np.float64)
    best_pv = np.array([0.0, 0.0, float(np.median(v_pts))], dtype=np.float64)
    eu0 = best_pu[2] - u_pts
    ev0 = best_pv[2] - v_pts
    best_inliers = (eu0 * eu0 + ev0 * ev0) <= eff_thresh_sq
    best_count = int(best_inliers.sum())

    n_pts = len(xs_s)
    for _ in range(n_iters):
        idx3 = rng.choice(n_pts, size=3, replace=False)
        A3 = M_all[idx3]
        if abs(float(np.linalg.det(A3))) < 0.025:
            continue
        try:
            pu = np.linalg.solve(A3, u_pts[idx3])
            pv = np.linalg.solve(A3, v_pts[idx3])
        except np.linalg.LinAlgError:
            continue
        if max(abs(pu[0]), abs(pu[1]), abs(pv[0]), abs(pv[1]), abs(pu[2]), abs(pv[2])) > max_affine:
            continue
        eu = M_all @ pu - u_pts
        ev = M_all @ pv - v_pts
        inl = (eu * eu + ev * ev) <= eff_thresh_sq
        cnt = int(inl.sum())
        if cnt > best_count:
            best_count = cnt
            best_inliers = inl
            best_pu, best_pv = pu, pv

    # Least-squares refinement on all RANSAC background inliers (with physical bounds guard)
    if best_inliers is not None and best_count >= 12:
        M_in = M_all[best_inliers]
        pu_ref, _, _, _ = np.linalg.lstsq(M_in, u_pts[best_inliers], rcond=None)
        pv_ref, _, _, _ = np.linalg.lstsq(M_in, v_pts[best_inliers], rcond=None)
        if max(abs(pu_ref[0]), abs(pu_ref[1]), abs(pv_ref[0]), abs(pv_ref[1]), abs(pu_ref[2]), abs(pv_ref[2])) <= max_affine:
            best_pu, best_pv = pu_ref, pv_ref

    # Score the actual refined fit rather than the earlier three-point hypothesis.
    fit_err2 = (M_all @ best_pu-u_pts)**2 + (M_all @ best_pv-v_pts)**2
    inlier_ratio = float(np.mean(fit_err2 <= eff_thresh_sq))
    if inlier_ratio < 0.30:
        best_pu = np.array([0.0, 0.0, float(np.median(u_pts))], dtype=np.float64)
        best_pv = np.array([0.0, 0.0, float(np.median(v_pts))], dtype=np.float64)
        fit_err2 = (best_pu[2]-u_pts)**2 + (best_pv[2]-v_pts)**2
        inlier_ratio = float(np.mean(fit_err2 <= eff_thresh_sq))
    u_cam = (best_pu[0] * xn + best_pu[1] * yn + best_pu[2]).astype(np.float32)
    v_cam = (best_pv[0] * xn + best_pv[1] * yn + best_pv[2]).astype(np.float32)

    # Convert normalized affine Jacobian back to exact pixel-coordinate scale & rotation!
    j00 = 1.0 + float(best_pu[0]) / s_norm
    j01 = float(best_pu[1]) / s_norm
    j10 = float(best_pv[0]) / s_norm
    j11 = 1.0 + float(best_pv[1]) / s_norm
    cam_rot_deg = math.degrees(math.atan2(j10 - j01, j00 + j11))
    det_j = max(0.25, j00 * j11 - j01 * j10)
    cam_zoom = math.sqrt(det_j)

    u_res = u - u_cam
    v_res = v - v_cam

    # Segment independent moving foreground subjects on residual flow over a 4x3 interior spatial grid,
    # excluding dynamic pan/scroll disocclusion margins around the image borders!
    pad_x = min(w // 5, max(12, int(round(abs(float(best_pu[2])) * 1.7)) + 8))
    pad_y = min(h // 5, max(10, int(round(abs(float(best_pv[2])) * 1.7)) + 6))
    ur_in = u_res[pad_y:h - pad_y, pad_x:w - pad_x]
    vr_in = v_res[pad_y:h - pad_y, pad_x:w - pad_x]
    vm_in = valid_mask[pad_y:h - pad_y, pad_x:w - pad_x]
    ih, iw = ur_in.shape
    ch, cw = ih // 3, iw // 4
    fg_subjects = []
    raw_vectors = {}
    for r in range(3):
        for c in range(4):
            ru = ur_in[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
            rv = vr_in[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
            rm = vm_in[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
            rmag = np.hypot(ru, rv)
            active = rm & (rmag >= 1.15)
            if int(active.sum()) < max(8, int(rmag.size * 0.06)):
                continue
            vx = float(np.mean(ru[active]))
            vy = float(np.mean(rv[active]))
            spd = math.hypot(vx, vy)
            if spd >= 1.25:
                area = np.s_[pad_y+r*ch:pad_y+(r+1)*ch, pad_x+c*cw:pad_x+(c+1)*cw]
                raw_vectors[r,c] = (float(u[area][active].mean()), float(v[area][active].mean()))
                fg_subjects.append({
                    "cell": [r, c],
                    "centroid_norm": [round((c + 0.5) / 4.0, 3), round((r + 0.5) / 3.0, 3)],
                    "vx": round(vx, 3),
                    "vy": round(vy, 3),
                    "speed": round(spd, 3),
                    "angle_deg": round(math.degrees(math.atan2(vy, vx)), 1),
                    "pixels": int(active.sum()),
                })

    cam_tx_f = float(best_pu[2])
    cam_ty_f = float(best_pv[2])
    cam_spd = math.hypot(cam_tx_f, cam_ty_f)
    min_fg_px = max(10, int(ch * cw * 0.08))

    res_opp = False
    res_opp_ang = 0.0
    for i in range(len(fg_subjects)):
        for j in range(i + 1, len(fg_subjects)):
            a, b = fg_subjects[i], fg_subjects[j]
            if min(a["pixels"], b["pixels"]) < min_fg_px:
                continue
            cs = max(-1.0, min(1.0, (a["vx"] * b["vx"] + a["vy"] * b["vy"]) / max(1e-6, a["speed"] * b["speed"])))
            ang = math.degrees(math.acos(cs))
            if ang < 122.0:
                continue
            # Reject diagonal-line aperture / split-screen drift on a coherent global pan:
            # if both regions still travel in the same world hemisphere as the camera pan, require
            # strong independent foreground residual speeds rather than small perpendicular residuals.
            arx, ary = raw_vectors[tuple(a["cell"])]
            brx, bry = raw_vectors[tuple(b["cell"])]
            am, bm = math.hypot(arx, ary), math.hypot(brx, bry)
            raw_ang = 0.0
            if am >= 0.25 and bm >= 0.25:
                rcs = max(-1.0, min(1.0, (arx * brx + ary * bry) / max(1e-6, am * bm)))
                raw_ang = math.degrees(math.acos(rcs))
            if cam_spd >= 1.2 and raw_ang < 95.0:
                if min(a["speed"], b["speed"]) < max(1.65, 0.78 * cam_spd) or len(fg_subjects) > 5:
                    continue
            if ang > res_opp_ang:
                res_opp_ang = ang
    if res_opp_ang >= 122.0 and len(fg_subjects) >= 2:
        res_opp = True

    return {
        "cam_tx": round(float(best_pu[2]), 3),
        "cam_ty": round(float(best_pv[2]), 3),
        "cam_rot_deg": round(float(cam_rot_deg), 3),
        "cam_zoom": round(float(cam_zoom), 4),
        "inlier_ratio": round(inlier_ratio, 3),
        "u_res": u_res,
        "v_res": v_res,
        "foreground_subjects": fg_subjects,
        "residual_opposing": res_opp,
        "residual_opposing_angle": round(res_opp_ang, 1),
    }


def estimate_visual_focus_and_lighting(frame_rgb: np.ndarray) -> dict:
    """Estimate Eye-Trace focal center `(focus_x, focus_y)` and scene lighting mood/warmth in <2ms."""
    small = np.asarray(Image.fromarray(frame_rgb, mode="RGB").resize((80, 45), Image.Resampling.BILINEAR), dtype=np.float32)
    r, g, b = small[:, :, 0], small[:, :, 1], small[:, :, 2]
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    gx = np.abs(np.diff(y, axis=1, append=y[:, -1:]))
    gy = np.abs(np.diff(y, axis=0, append=y[-1:, :]))
    edge = np.clip((gx + gy) / 45.0, 0.0, 1.0)
    hi = np.clip((y - 120.0) / 135.0, 0.0, 1.0)
    sal = 0.65 * edge + 0.35 * hi + 1e-4
    yy, xx = np.mgrid[0:45, 0:80].astype(np.float32)
    tot = float(sal.sum())
    fx = float((sal * xx).sum() / tot) / 80.0
    fy = float((sal * yy).sum() / tot) / 45.0

    mean_luma = float(y.mean()) / 255.0
    warmth = float(np.clip((r.mean() - b.mean()) / 85.0, -1.0, 1.0))
    if mean_luma < 0.28:
        mood = "night_shadow"
    elif warmth >= 0.16:
        mood = "golden_warm"
    elif warmth <= -0.14:
        mood = "twilight_cool"
    elif mean_luma >= 0.65:
        mood = "daylight_bright"
    else:
        mood = "neutral_balanced"
    return {
        "focus_x": round(fx, 3),
        "focus_y": round(fy, 3),
        "luma": round(mean_luma, 3),
        "warmth": round(warmth, 3),
        "lighting_mood": mood,
    }


# ---------- 5. Complete v1.5.1 Clip Motion Analysis ----------

def distinct_drawings(frames: np.ndarray) -> list[int]:
    """Hold the *first* exposure of a drawing. Compare against it to retain slow drift."""
    if not len(frames):
        return []
    keep = [0]
    ref = _to_gray(frames[0], 128, 72)
    for k in range(1, len(frames)):
        cur = _to_gray(frames[k], 128, 72)
        delta = np.abs(cur - ref)
        if delta.mean() >= 0.45 or np.count_nonzero(delta > 9) >= 24:
            keep.append(k)
            ref = cur
    return keep



def _small_opposed_tracks(frames, pairs):
    """Two compact, separated change tracks moving apart/together in a fixed shot.

    A blinking light changes at the same coordinates each time. Require motion of
    both change centroids over three intervals, with consistent opposite directions.
    """
    if len(pairs) < 3:
        return False
    boxes = []
    for a,b in pairs:
        delta = np.abs(_to_gray(frames[b],160,90) - _to_gray(frames[a],160,90))
        ys, xs = np.nonzero(delta > 9)
        if not 12 <= len(xs) <= delta.size*.10:
            return False
        boxes.append(np.stack([xs,ys],axis=1))
    for axis in range(2):
        pts = []
        for xy in boxes:
            vals = np.sort(xy[:,axis])
            split = int(np.argmax(np.diff(vals)))
            if vals[split+1] - vals[split] < 8:
                break
            left = xy[:,axis] <= vals[split]
            if min(left.sum(), (~left).sum()) < 6:
                break
            parts = (xy[left],xy[~left])
            if any(np.max(np.ptp(p,axis=0)) > 40 for p in parts):
                break
            pts.append([p.mean(axis=0) for p in parts])
        if len(pts) == len(pairs):
            vel = np.diff(np.asarray(pts),axis=0)
            length = np.linalg.norm(vel,axis=2)
            if np.min(length) < 1.:
                continue
            dirs = vel/length[:,:,None]
            if ((dirs[:,0]*dirs[:,1]).sum(axis=1) < -.75).all() and (dirs[0]*dirs[1]).sum(axis=1).min() > .8:
                return True
    return False


def analyze_clip_motion(frames: np.ndarray, onnx_backend: OnnxOpticalFlowBackend | None = None,
                        use_gpu: bool = True, check_fb_occlusion: bool = True, *,
                        fb_policy: str = "full") -> dict:
    """Estimate motion of the shot touching the outgoing seam. Unknown direction is reviewable."""
    if fb_policy not in ("full", "adaptive"):
        raise ValueError("FB policy must be full or adaptive")
    unique = distinct_drawings(frames)
    flashes = []
    if len(unique) >= 3:
        filtered = [unique[0]]
        for a,b,c in zip(unique,unique[1:],unique[2:]):
            mid = _to_gray(frames[b],80,45)
            if c-b <= 2 and (mid.mean() < 10 or mid.mean() > 245) and mid.std() < 6:
                left, right = _to_gray(frames[a],80,45), _to_gray(frames[c],80,45)
                if abs(float(left.mean()-mid.mean())) > 30 and float(np.abs(left-right).mean()) < 10:
                    flashes.append(b)
                    continue
            filtered.append(b)
        filtered.append(unique[-1])
        unique = filtered
    cuts = [i for i in range(1,len(unique)) if _is_hard_cut_pair(frames[unique[i-1]],frames[unique[i]])]
    shot_cut_detected = bool(cuts)
    best_run = unique[cuts[-1]:] if cuts else unique
    def stationary(review=False, checks=0, occ=0., backend="none"):
        return {
            "motion_class": "static", "direction": "none",
            "dx": 0.0, "dy": 0.0, "magnitude": 0.0,
            "rotation_deg": 0.0, "zoom_scale": 1.0,
            "divergence": 0.0, "curl": 0.0,
            "opposing_motion": False, "opposing_angle_deg": 0.0,
            "camera_motion": {"tx": 0.0, "ty": 0.0, "rot_deg": 0.0, "zoom": 1.0, "inlier_ratio": 1.0},
            "foreground_subjects": [], "occlusion_ratio": round(occ,3),
            "active_regions": 0, "textured_ratio": 0.0, "backend": backend,
            "recommended_transition": "hard_cut", "recommended_direction": "none",
            "sample_pairs": [], "unique_frames": len(unique), "confidence": 0.0,
            "shot_cut_detected": shot_cut_detected, "flash_frames": flashes,
            "moving_textured_ratio": 0., "fb_checks": checks, "review_motion": review,
            "valid_fraction": 0., "micro_opposing": False, "localized_motion": False,
            "pan_coherent": False, "alternating": False,
        }
    if len(best_run) < 2 or (flashes and len(best_run)==2 and np.array_equal(frames[best_run[0]],frames[best_run[1]])):
        return stationary(shot_cut_detected)
    count = len(best_run) - 1
    idxs = [(best_run[i - 1], best_run[i]) for i in
            np.ceil(np.linspace(0, count, min(count, 3) + 1)[1:]).astype(int).tolist()]

    u_acc, v_acc, tex_acc = None, None, None
    rel_acc = None
    w_sum = 0.0
    occ_num = occ_den = 0.
    checked = localized = 0
    fmt_rots, fmt_zooms, fmt_confs = [], [], []
    backend_used = "numpy_lk_pyramid"
    fh, fw = 90, 160
    yy_f, xx_f = np.mgrid[0:fh, 0:fw].astype(np.float32)

    for idx in idxs:
        a, b = idx
        fa, fb = frames[a], frames[b]
        gap = b - a
        u, v, tex_e, backend_used = compute_dense_flow(fa, fb, width=fw, height=fh, onnx_backend=onnx_backend, use_gpu=use_gpu)
        ga = _to_gray(fa, fw, fh)
        gb = _to_gray(fb, fw, fh)
        lshift = float(gb.mean() - ga.mean())
        if abs(lshift) >= 3.0:
            gb = np.clip(gb - lshift, 0.0, 255.0)

        in_bounds = (xx_f + u >= 1.0) & (xx_f + u <= fw - 2.0) & (yy_f + v >= 1.0) & (yy_f + v <= fh - 2.0)
        if int(in_bounds.sum()) >= 120:
            gb_w = _bilinear_sample(gb, xx_f + u, yy_f + v)
            warp_err = float(np.mean(np.abs(gb_w[in_bounds] - ga[in_bounds])))
        else:
            warp_err = 45.0
        w_phot = math.exp(-max(0.0, warp_err - 8.0) / 20.0)

        localized += int(_still_border(ga,gb))
        # Keep full validation by default. The opt-in fast path always checks the seam.
        run_reverse = (check_fb_occlusion and (fb_policy == "full" or idx == idxs[-1]
                       or warp_err > 8. or float(in_bounds.mean()) < .9))
        if run_reverse:
            ub, vb, _, _ = compute_dense_flow(fb, fa, width=fw, height=fh, onnx_backend=onnx_backend, use_gpu=use_gpu)
            rel_fb, _ = compute_fb_occlusion_mask(u, v, ub, vb)
            rel_pair = rel_fb & in_bounds
            checked += 1
        else:
            rel_pair = in_bounds
        occ_pair = float(1. - rel_pair.mean())
        # Do not downweight the reported failure rate by its own reliability.
        occ_num += occ_pair
        occ_den += 1.
        w_pair = max(.08, (1. - .85*occ_pair)*w_phot)
        weight = rel_pair.astype(np.float32) * w_pair
        u_vel, v_vel = u * (weight/gap), v * (weight/gap)
        u_acc = u_vel if u_acc is None else u_acc + u_vel
        v_acc = v_vel if v_acc is None else v_acc + v_vel
        tex_acc = tex_e * weight if tex_acc is None else tex_acc + tex_e * weight
        rel_acc = weight if rel_acc is None else rel_acc + weight
        w_sum += w_pair

        fmt = estimate_rotation_and_zoom(fa, fb, size=128)
        if fmt["confidence"] >= 0.05:
            fmt_rots.append(fmt["rotation_deg"] / gap)
            fmt_zooms.append(max(0.01, fmt["zoom_scale"]) ** (1.0 / gap))
            fmt_confs.append(fmt["confidence"])

    valid_weight = np.maximum(rel_acc, 1e-8)
    u_avg, v_avg, tex_avg = u_acc / valid_weight, v_acc / valid_weight, tex_acc / valid_weight
    rel_mask_fused = (rel_acc / max(1e-6, w_sum)) >= 0.45
    h, w = u_avg.shape

    interior = np.zeros((h, w), dtype=bool)
    interior[8:h - 8, 8:w - 8] = True
    tex_th = max(220.0, float(np.percentile(tex_avg[interior], 35)))
    tex_mask = interior & (tex_avg >= tex_th)
    tex_ratio = float(tex_mask.sum()) / max(1.0, float(interior.sum()))
    if int(tex_mask.sum()) < 80:
        tex_mask = interior

    valid_mask = tex_mask & rel_mask_fused
    occ_mean = occ_num / max(1., occ_den)
    if int(valid_mask.sum()) < 60:
        return stationary(True, checked, occ_mean, backend_used)
    valid_fraction = float(valid_mask.sum() / max(1,tex_mask.sum()))

    # 1. RANSAC 2D affine Camera Ego-Motion vs Independent Foreground Multi-Body Decomposition!
    decomp = decompose_camera_and_foreground(u_avg, v_avg, valid_mask)
    dx = float(np.median(u_avg[valid_mask]))
    dy = float(np.median(v_avg[valid_mask]))
    mag = math.hypot(dx, dy)

    # Reject gradients next to invalid (zero-filled) flow.
    neighbors = interior & (_box_sum(rel_mask_fused.astype(np.float32), 1) >= 8.99) & valid_mask
    du_dy, du_dx = np.gradient(u_avg)
    dv_dy, dv_dx = np.gradient(v_avg)
    def avg_grad(values):
        return float(np.mean(values[neighbors])) if np.any(neighbors) else 0.
    du_dx_m, dv_dy_m = avg_grad(du_dx), avg_grad(dv_dy)
    divergence = du_dx_m + dv_dy_m
    curl = avg_grad(dv_dx - du_dy)
    zoom_isotropic = (du_dx_m * dv_dy_m > 0.0) and (min(abs(du_dx_m), abs(dv_dy_m)) >= 0.005)

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rx = xx - w * 0.5
    ry = yy - h * 0.5
    r_norm = np.maximum(np.hypot(rx, ry), 1.0)
    radial_vel = ((u_avg - dx) * rx + (v_avg - dy) * ry) / r_norm
    tang_vel = ((v_avg - dy) * rx - (u_avg - dx) * ry) / (r_norm * r_norm)
    ring_mask = (r_norm >= min(h, w) * 0.16) & (r_norm <= min(h, w) * 0.48) & valid_mask
    rad_score = float(np.mean(radial_vel[ring_mask])) if np.any(ring_mask) else 0.0
    ang_deg_flow = float(math.degrees(np.mean(tang_vel[ring_mask]))) if np.any(ring_mask) else 0.0

    q_tangs, q_rads = [], []
    for qm in (
        (rx >= 0) & (ry >= 0) & ring_mask,
        (rx < 0) & (ry >= 0) & ring_mask,
        (rx < 0) & (ry < 0) & ring_mask,
        (rx >= 0) & (ry < 0) & ring_mask,
    ):
        q_tangs.append(float(np.mean(tang_vel[qm])) if int(qm.sum()) >= 6 else 0.0)
        q_rads.append(float(np.mean(radial_vel[qm])) if int(qm.sum()) >= 6 else 0.0)
    rot_quad_consistent = (sum(1 for q in q_tangs if q > 0.014) >= 3 or sum(1 for q in q_tangs if q < -0.014) >= 3)
    zoom_quad_consistent = (sum(1 for q in q_rads if q > 0.25) >= 3 or sum(1 for q in q_rads if q < -0.25) >= 3)

    fmt_rot = float(np.mean(fmt_rots)) if fmt_rots else 0.0
    fmt_zoom = float(np.mean(fmt_zooms)) if fmt_zooms else 1.0
    fmt_conf = float(np.mean(fmt_confs)) if fmt_confs else 0.0

    # Fuse RANSAC 2D affine camera rotation + Fourier-Mellin + 4-quadrant curl!
    strong_fmt_rot = (fmt_conf >= 0.15 and abs(fmt_rot) >= 3.5 and (rot_quad_consistent or abs(fmt_rot) >= 6.0))
    if strong_fmt_rot or (fmt_conf >= 0.11 and abs(fmt_rot) >= 1.8 and rot_quad_consistent):
        rot_deg = fmt_rot
    elif abs(decomp["cam_rot_deg"]) >= 1.8 and rot_quad_consistent and decomp["inlier_ratio"] >= 0.45:
        rot_deg = decomp["cam_rot_deg"]
    elif rot_quad_consistent:
        rot_deg = ang_deg_flow
    else:
        rot_deg = 0.0

    strong_fmt_zoom = (
        fmt_conf >= 0.14 and abs(fmt_zoom - 1.0) >= 0.022 and (zoom_quad_consistent or (zoom_isotropic and abs(rad_score) >= 0.35))
    )
    if strong_fmt_zoom or (fmt_conf >= 0.11 and abs(fmt_zoom - 1.0) >= 0.015 and zoom_quad_consistent):
        zoom_scale = fmt_zoom
    elif abs(decomp["cam_zoom"] - 1.0) >= 0.020 and zoom_quad_consistent and decomp["inlier_ratio"] >= 0.45:
        zoom_scale = decomp["cam_zoom"]
    elif zoom_isotropic and zoom_quad_consistent:
        zoom_scale = round(1.0 + rad_score * 0.02, 4)
    else:
        zoom_scale = 1.0

    # 3. Raw 4x3 interior spatial grid + RANSAC camera-compensated residual opposing detection!
    m_pad = 6
    u_in = u_avg[m_pad:h - m_pad, m_pad:w - m_pad]
    v_in = v_avg[m_pad:h - m_pad, m_pad:w - m_pad]
    vm_in = valid_mask[m_pad:h - m_pad, m_pad:w - m_pad]
    ih, iw = u_in.shape
    ch, cw = ih // 3, iw // 4
    region_vecs = []
    for r in range(3):
        for c in range(4):
            ru = u_in[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
            rv = v_in[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
            rvm = vm_in[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
            rmag = np.hypot(ru, rv)
            active = (rmag >= max(0.75, float(np.percentile(rmag, 70)))) & rvm
            if int(active.sum()) < max(8, int(rmag.size * 0.07)):
                continue
            vx = float(np.mean(ru[active]))
            vy = float(np.mean(rv[active]))
            vm = math.hypot(vx, vy)
            if vm >= 0.85:
                region_vecs.append({
                    "cell": [r, c], "vx": round(vx, 3), "vy": round(vy, 3),
                    "mag": round(vm, 3), "pixels": int(active.sum()),
                })

    min_raw_opp_px = max(12, int(ch * cw * 0.09))
    max_opp_angle = 0.0
    opp_pair = None
    for i in range(len(region_vecs)):
        for j in range(i + 1, len(region_vecs)):
            a, b = region_vecs[i], region_vecs[j]
            if min(a["pixels"], b["pixels"]) < min_raw_opp_px:
                continue
            lo_m, hi_m = min(a["mag"], b["mag"]), max(a["mag"], b["mag"])
            if lo_m < 1.20 or lo_m < 0.35 * hi_m:
                continue
            cs = max(-1.0, min(1.0, (a["vx"] * b["vx"] + a["vy"] * b["vy"]) / max(1e-6, a["mag"] * b["mag"])))
            ang = math.degrees(math.acos(cs))
            if ang > max_opp_angle:
                max_opp_angle = ang
                opp_pair = (a, b)

    # The fastest cells alone over-represent diagonal strokes. Check the
    # support of actual vectors travelling against the median translation.
    one_way_pan = False
    if mag >= 1.2:
        forward = (u_avg[valid_mask]*dx + v_avg[valid_mask]*dy) / mag
        one_way_pan = (np.median(forward) >= 0.75*mag and
                       np.count_nonzero(forward <= -0.75) < min_raw_opp_px)
    global_pan_coherent = bool(one_way_pan)
    if mag >= 1.2 and len(region_vecs) >= 4:
        aligned_cells = sum(
            1 for rv_it in region_vecs
            if (rv_it["vx"] * dx + rv_it["vy"] * dy) / max(1e-6, rv_it["mag"] * mag) >= 0.72
        )
        global_pan_coherent |= (aligned_cells / float(len(region_vecs))) >= 0.75

    # Sparse opposing objects can mimic tangential rotation in empty quadrants, and very fast pans
    # or heavily occluded frames (>65% FB failure) should not hallucinate rotation or zoom.
    pan_dominant_weak_fit = (mag >= 3.5 and decomp["inlier_ratio"] < 0.35)
    spectral_rot_lock = (strong_fmt_rot and fmt_conf >= 0.18)
    spectral_zoom_lock = (strong_fmt_zoom and fmt_conf >= 0.18)
    rotation_evidence = spectral_rot_lock or (
        occ_mean < 0.65 and not pan_dominant_weak_fit and (
            strong_fmt_rot
            or abs(curl) >= 0.035
            or (rot_quad_consistent and abs(decomp["cam_rot_deg"]) >= 1.8 and tex_ratio > 0.30)
        )
    )
    is_pure_rot = abs(rot_deg) >= 2.0 and rotation_evidence and (spectral_rot_lock or mag < 3.5 or abs(rot_deg) >= 3.5)
    if not is_pure_rot and max_opp_angle >= 122:
        rot_deg = 0.0
    is_pure_zoom = (
        (zoom_quad_consistent or strong_fmt_zoom)
        and (not global_pan_coherent or spectral_zoom_lock)
        and (spectral_zoom_lock or (occ_mean < 0.65 and not pan_dominant_weak_fit))
        and abs(rad_score) >= 0.30
        and (abs(zoom_scale - 1.0) >= 0.020 or abs(divergence) >= 0.020)
        and (spectral_zoom_lock or mag < 3.5 or abs(zoom_scale - 1.0) >= 0.035)
    )

    # Combine camera-compensated RANSAC residual multi-body opposition (works EVEN under pan/rotation/zoom!)
    # with raw multi-body opposition when background is static, gated by moving-area support so a tiny
    # blinking traffic light or edge-occluded hair poke on a 95%-static background never fires opposing_multi!
    moving_tex_ratio = float(((np.hypot(u_avg, v_avg) >= 0.85) & valid_mask).sum()) / max(1.0, float(valid_mask.sum()))
    tiny_static_flicker = (decomp["inlier_ratio"] >= 0.90 and moving_tex_ratio < 0.08) or (moving_tex_ratio < 0.045)

    opposing_motion = False
    if not one_way_pan and decomp["residual_opposing"] and (0.38 <= decomp["inlier_ratio"] <= 0.88) and occ_mean < 0.55 and moving_tex_ratio >= 0.045:
        opposing_motion = True
        max_opp_angle = max(max_opp_angle, decomp["residual_opposing_angle"])
    elif (
        max_opp_angle >= 122.0
        and not tiny_static_flicker
        and not is_pure_rot
        and not is_pure_zoom
        and not global_pan_coherent
        and occ_mean < 0.55
    ):
        opposing_motion = True

    micro = bool(tiny_static_flicker and mag < .55 and not is_pure_rot and not is_pure_zoom
                 and occ_mean < .20 and _small_opposed_tracks(frames,idxs))
    # A fixed camera and lower change over two drawing intervals than
    # over one suggest alternating lights. Never infer two runners from
    # opposing spatial blocks alone in this case.
    alternating = False
    if mag < .55 and decomp["inlier_ratio"] >= .90 and len(best_run) >= 4:
        gray = np.stack([_to_gray(frames[i], 80, 45) for i in best_run[-6:]])
        alternating = bool(np.mean(np.abs(gray[2:]-gray[:-2])) < np.mean(np.abs(np.diff(gray, axis=0))))
        if alternating:
            opposing_motion = False
    if micro:
        opposing_motion = True
    localized_motion = localized*2 > len(idxs)
    if localized_motion and not (opposing_motion or is_pure_rot or is_pure_zoom):
        dx = dy = mag = 0.
    if is_pure_rot and not (opposing_motion and abs(rot_deg) < 4.5 and decomp["inlier_ratio"] < 0.85):
        m_class = "rotate_cw" if rot_deg > 0 else "rotate_ccw"
        direction = "cw" if rot_deg > 0 else "ccw"
        rec_tr, rec_dir = "spin_whip", direction
    elif is_pure_zoom and not (opposing_motion and abs(zoom_scale - 1.0) < 0.04 and decomp["inlier_ratio"] < 0.85):
        zin = (zoom_scale > 1.0) if abs(zoom_scale - 1.0) >= 0.018 else (rad_score > 0)
        m_class = "zoom_in" if zin else "zoom_out"
        direction = "in" if zin else "out"
        rec_tr, rec_dir = "zoom_blur", direction
    elif opposing_motion:
        m_class = "opposing_multi"
        direction = "diag"
        rec_tr, rec_dir = "motion_push", "diag"
    elif mag >= 0.55:
        if abs(dx) >= abs(dy) * 1.12:
            direction = "right" if dx > 0 else "left"
        else:
            direction = "down" if dy > 0 else "up"
        m_class = f"pan_{direction}"
        rec_tr, rec_dir = "whip_pan", direction
    else:
        m_class = "static"
        direction = "none"
        rec_tr, rec_dir = "hard_cut", "none"

    review = bool(occ_mean >= .65 or valid_fraction < .25 or localized_motion or micro or alternating)
    confidence = min(1., tex_ratio*3) * (1-occ_mean) * min(1.,len(idxs)/2)
    if review:
        rec_tr, rec_dir, confidence = "hard_cut", "none", 0.
    return {
        "fb_checks":checked, "valid_fraction":round(valid_fraction,3), "review_motion":review,
        "micro_opposing":micro, "localized_motion":localized_motion, "flash_frames":flashes,
        "sample_pairs": idxs, "unique_frames": len(unique),
        "shot_cut_detected": shot_cut_detected,
        "confidence": round(confidence, 3),
        "motion_class": m_class,
        "direction": direction,
        "dx": round(dx, 3),
        "dy": round(dy, 3),
        "magnitude": round(mag, 3),
        "rotation_deg": round(rot_deg, 3),
        "zoom_scale": round(zoom_scale, 4),
        "divergence": round(divergence, 5),
        "curl": round(curl, 5),
        "radial_vel": round(rad_score, 3),
        "pan_coherent": bool(global_pan_coherent), "alternating": alternating,
        "opposing_motion": opposing_motion,
        "opposing_angle_deg": round(max_opp_angle, 1),
        "opposing_pair": opp_pair,
        "camera_motion": {
            "tx": decomp["cam_tx"],
            "ty": decomp["cam_ty"],
            "rot_deg": decomp["cam_rot_deg"],
            "zoom": decomp["cam_zoom"],
            "inlier_ratio": decomp["inlier_ratio"],
        },
        "foreground_subjects": decomp["foreground_subjects"],
        "occlusion_ratio": round(occ_mean, 3),
        "active_regions": len(region_vecs),
        "textured_ratio": round(tex_ratio, 3),
        "moving_textured_ratio": round(moving_tex_ratio, 3),
        "backend": backend_used,
        "recommended_transition": rec_tr,
        "recommended_direction": rec_dir,
    }
