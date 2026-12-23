"""Local short-time Fourier analysis, onset markers, local tempo segments and cut suggestions."""
import math
from bisect import bisect_left, bisect_right
import subprocess

import numpy as np

SR, N, HOP = 22050, 1024, 128
STEP = HOP / SR
EDGES = (22, 65, 145, 310, 1210, 3900, 10900)
BANDS = ('sub', 'bass', 'low_mid', 'mid', 'presence', 'high')

PACING_DEFAULTS = {
    'fast': {'min_cut': 0.22, 'strength': 0.22, 'period_scale': 0.45},
    'balanced': {'min_cut': 0.55, 'strength': 0.30, 'period_scale': 1.15},
    'long': {'min_cut': 1.35, 'strength': 0.45, 'period_scale': 2.55},
}

REASONS = {
    'downbeat_entry': (
        'Phrase entry / strong accent after break — clear cut anchor',
        'ブレイク後の入り・強いアクセント — 明確なカット起点',
        '停顿或乐句进入后的强起音 — 明确的切镜落点',
    ),
    'dense_burst': (
        'Dense percussion accent — quick-cut candidate',
        '密集した打音アクセント — クイックカット候補',
        '密集鼓点重音 — 适合快切卡点',
    ),
    'focus_accent': (
        'Strong accent in selected frequency focus — cut candidate',
        '指定帯域の強いアクセント — カット候補',
        '所选偏重频段的清晰重拍 — 切镜候选',
    ),
    'strong_beat': (
        'On-beat strong onset — steady cut point',
        '拍に合う強い立ち上がり — 安定したカット位置',
        '落拍强起音 — 稳定的卡点切镜位置',
    ),
    'pause_hold': (
        'Pause / breath interval — hold shot before next entry',
        '休止・余白区間 — 次の入りまでカットを保持',
        '停顿与留白区间 — 保持画面呼吸，等待下一次进入',
    ),
    'sustained_hold': (
        'Sustained tone — hold for expression/motion; optional slow-motion test window (audio hint only, verify source frames)',
        '持続音区間 — 表情や動きを残す保持候補。スロー再生の試用候補区間（音声の目安のみ、元映像の作画枚数を要確認）',
        '持续音段 — 建议保持镜头给表情或动作；可试慢放区间（仅音频提示，需复核原片帧数与运动是否适合慢放）',
    ),
    'weak_pickup_review': (
        'Weak pickup / soft onset — audition before cutting',
        '弱起・小さな立ち上がり — カット前に試聴して確認',
        '弱起或轻起音 — 证据偏弱，建议试听后再决定是否切镜',
    ),
    'unmetered_review': (
        'Unmetered or low-confidence beat region — listen to confirm timing',
        '拍が不確定または信頼度が低い区間 — 試聴して位置を確認',
        '无明确节拍或低置信区间 — 建议复听确认切镜时机',
    ),
    'tempo_change_review': (
        'Tempo transition boundary — audition to confirm pacing shift',
        'テンポ変化の境界付近 — 切り替わりを試聴して確認',
        '变速过渡边界附近 — 建议复听确认节奏切换点',
    ),
    'syncopated_review': (
        'Off-grid syncopated accent — audition before cutting',
        '拍から外れたシンコペーション — 試聴して判断',
        '切分或偏离拍格的重音 — 建议复听后再决定是否切镜',
    ),
}

SCORE_GUIDE = {
    'tempo_confidence': (
        '0..1 combining phase coherence, beat-grid coverage, matched onset strength and onset count; null BPM indicates silence, sustained tone, or insufficient rhythmic evidence.',
        '0〜1。位相の一致度、拍グリッドのカバー率、一致した打音の強さ、打音数から算出。BPM が null の区間は休止・持続音・根拠不足を示します。',
        '0 至 1，综合相位一致性、拍格覆盖率、匹配起音能量占比与起音数量；BPM 为 null 表示静音、延音或节拍证据不足。',
    ),
    'cut_strength': (
        '0..1 relative onset novelty strength (or sustained RMS ratio for holds) normalized within this analyzed interval.',
        '0〜1。解析区間内で正規化した立ち上がり強度（保持区間は相対 RMS 比）。',
        '0 至 1，相对本次分析区间的起音显著度（保持段为相对 RMS 能量比）。',
    ),
}


def _reason(code, lang):
    k = ('en', 'ja', 'zh').index(lang)
    return REASONS[code][k]


def features(x, with_rms=False):
    blocks = np.lib.stride_tricks.sliding_window_view(np.pad(x, N // 2), N)[::HOP]
    window = np.hanning(N).astype('f')
    freq = np.fft.rfftfreq(N, 1 / SR)
    ranges = [np.where((freq >= lo) & (freq < hi))[0] for lo, hi in zip(EDGES, EDGES[1:])]
    amps, flux, rms_chunks = [], [], []
    prev = np.zeros((2, len(freq)), dtype='f')
    for i in range(0, len(blocks), 512):
        chunk = blocks[i:i + 512]
        if with_rms:
            rms_chunks.append(np.sqrt(np.mean(chunk * chunk, axis=1)).astype('f'))
        mag = np.abs(np.fft.rfft(chunk * window, axis=1)).astype('f') * (2 / window.sum())
        log = np.concatenate((prev, np.log1p(60 * mag)))
        change = np.maximum(log[2:] - log[:-2], 0)
        prev = log[-2:].copy()
        amps.append(np.stack([np.sqrt((mag[:, k] ** 2).sum(1)) for k in ranges], axis=1))
        flux.append(np.stack([np.linalg.norm(change[:, k], axis=1) for k in ranges], axis=1))
    amps_arr, flux_arr = np.vstack(amps), np.vstack(flux)
    if with_rms:
        return amps_arr, flux_arr, np.concatenate(rms_chunks)
    return amps_arr, flux_arr


def detect(amps, flux, a):
    weights = {'all': [1, 1, .95, .9, .85, .8], 'bass': [1.7, 1.8, 1.3, .55, .25, .12],
               'high': [.16, .25, .48, .9, 1.4, 1.6]}[a.focus]
    scale = np.maximum(np.percentile(flux, 99, axis=0), np.maximum(.10, flux.max(0) * .12))
    novelty = flux / scale * np.array(weights)
    env = np.linalg.norm(novelty, axis=1)
    env = np.convolve(np.pad(env, 1), [.25, .5, .25], mode='valid')
    # A local threshold prevents loud choruses from masking quieter verses.
    near = np.lib.stride_tricks.sliding_window_view(np.pad(env, 24), 49)
    median = np.median(near, axis=1)
    mad = np.median(np.abs(near - median[:, None]), axis=1)
    threshold = median + (3.1 - 2 * a.sensitivity) * mad + max(.07, .11 * np.percentile(env, 97)) * (1.6 - 1.25 * a.sensitivity)
    peaks = np.flatnonzero((env >= np.r_[0, env[:-1]]) & (env > np.r_[env[1:], 0]) &
                           (env > threshold) & (amps.max(axis=1) > .0005))
    blocked = np.zeros(len(env), dtype=bool)
    radius = max(1, math.ceil(a.gap / STEP))
    indices = []
    for i in peaks[np.argsort(-env[peaks])]:
        if blocked[i]:
            continue
        indices.append(int(i))
        blocked[max(0, i - radius + 1):i + radius] = True
    return sorted(indices), env


def _score_grid(times, weights, bpms, allowed_mults=(1, 2)):
    """Vectorized beat-grid phase-locking fit across candidate BPMs."""
    n = len(times)
    if n < 4 or times[-1] - times[0] < 1.0:
        z = np.zeros(len(bpms), dtype=float)
        return z, z, np.ones(len(bpms), dtype=int), z
    wsum = float(weights.sum())
    if wsum <= 1e-12:
        z = np.zeros(len(bpms), dtype=float)
        return z, z, np.ones(len(bpms), dtype=int), z
    span_t = float(times[-1] - times[0])
    per = 60.0 / bpms[:, None]
    phases = (times[None, :] / per) % 1.0
    best_score = np.zeros(len(bpms), dtype=float)
    best_raw = np.zeros(len(bpms), dtype=float)
    best_mult = np.ones(len(bpms), dtype=int)
    best_offset = np.zeros(len(bpms), dtype=float)

    for mult in allowed_mults:
        z = (weights[None, :] * np.exp(2j * np.pi * mult * phases)).sum(axis=1) / wsum
        abs_z = np.abs(z)
        offset = ((np.angle(z) / (2 * np.pi)) % 1.0) / mult
        tol = 0.118 if mult == 1 else (0.125 if mult == 2 else 0.13)
        resid = np.abs((mult * (phases - offset[:, None]) + 0.5) % 1.0 - 0.5)
        matched = resid < tol
        n_matched = matched.sum(axis=1)
        min_need = 4 if mult == 1 else (5 if mult == 2 else 7)
        span_slots = np.maximum(1.0, np.round(span_t * mult / per[:, 0]) + 1.0)
        coverage = np.minimum(1.0, n_matched / span_slots)
        fit = (weights[None, :] * matched).sum(axis=1) / wsum
        raw = abs_z * np.sqrt(coverage) * fit
        valid = (abs_z >= 0.28) & (n_matched >= min_need)
        if mult == 4:
            valid &= (bpms <= 130.0)
        raw = np.where(valid, raw, 0.0)

        if mult == 1:
            adj = raw
            chosen_off = offset
        elif mult == 2:
            # Measure on-beat vs off-beat accent contrast to favor true subdivision
            # over spurious double-time while keeping equal-amplitude 120 BPM intact.
            m0 = (weights[None, :] * (np.abs((phases - offset[:, None] + 0.5) % 1.0 - 0.5) < 0.11)).sum(axis=1)
            other = (offset + 0.5) % 1.0
            m1 = (weights[None, :] * (np.abs((phases - other[:, None] + 0.5) % 1.0 - 0.5) < 0.11)).sum(axis=1)
            chosen_off = np.where(m1 > m0, other, offset)
            asym = np.abs(m0 - m1) / np.maximum(m0 + m1, 1e-9)
            both_present = (np.minimum(m0, m1) / np.maximum(m0 + m1, 1e-9)) > 0.10
            # Modest bonus when alternating hits show clear strong/weak accent hierarchy.
            factor = np.where(both_present & (asym > 0.12),
                              0.86 + 0.13 * np.minimum(1.0, (asym - 0.12) / 0.30),
                              0.83)
            adj = raw * factor
        else:
            # Rapid 16th-note subdivisions (fills/rolls) at moderate tempo.
            chosen_off = offset
            best_m = np.full(len(bpms), -1.0)
            for s in range(4):
                cand = (offset + s * 0.25) % 1.0
                ms = (weights[None, :] * (np.abs((phases - cand[:, None] + 0.5) % 1.0 - 0.5) < 0.08)).sum(axis=1)
                better = ms > best_m
                chosen_off = np.where(better, cand, chosen_off)
                best_m = np.where(better, ms, best_m)
            adj = raw * 0.78

        better = adj > best_score
        best_score = np.where(better, adj, best_score)
        best_raw = np.where(better, raw, best_raw)
        best_mult = np.where(better, mult, best_mult)
        best_offset = np.where(better, chosen_off, best_offset)

    return best_score, best_raw, best_mult, best_offset


def _eval_single_bpm(times, weights, bpm, mult=1):
    """Evaluate phase-locking fit and beat phase for one specific (bpm, mult)."""
    if len(times) < 4 or times[-1] - times[0] < 1.0:
        return 0.0, 0.0, 0, 0.0
    wsum = float(weights.sum())
    if wsum <= 1e-12:
        return 0.0, 0.0, 0, 0.0
    per = 60.0 / bpm
    phases = (times / per) % 1.0
    z = float(np.abs(np.dot(weights, np.exp(2j * np.pi * mult * phases)) / wsum))
    ang = float(np.angle(np.dot(weights, np.exp(2j * np.pi * mult * phases))))
    offset = ((ang / (2 * np.pi)) % 1.0) / mult
    tol = 0.118 if mult == 1 else (0.125 if mult == 2 else 0.13)
    resid = np.abs((mult * (phases - offset) + 0.5) % 1.0 - 0.5)
    matched = resid < tol
    n_matched = int(matched.sum())
    span_slots = max(1.0, round((times[-1] - times[0]) * mult / per) + 1.0)
    coverage = min(1.0, n_matched / span_slots)
    fit = float(weights[matched].sum() / wsum)
    if mult > 1:
        best_mass = -1.0
        best_off = offset
        for s in range(mult):
            cand = (offset + s / mult) % 1.0
            mass = float(weights[np.abs((phases - cand + 0.5) % 1.0 - 0.5) < 0.10].sum())
            if mass > best_mass:
                best_mass = mass
                best_off = cand
        offset = best_off
    raw = z * math.sqrt(coverage) * fit
    conf = min(1.0, max(0.0, raw * min(1.0, n_matched / 6.0)))
    return raw, conf, n_matched, offset


def pulse(indices, env, duration):
    # Require actual repeating onsets. Never create a fallback tempo for silence.
    if len(indices) < 5 or duration < 2.0:
        return None, []
    times = np.asarray(indices, dtype=float) * STEP
    strengths = np.sqrt(np.maximum(env[indices], 1e-12) / max(float(env[indices].max()), 1e-12))
    bpms = np.arange(60.0, 201.0, 0.25)
    scores, _, mults, offsets = _score_grid(times, strengths, bpms, allowed_mults=(1, 2))
    best = int(np.argmax(scores))
    score = float(scores[best])
    if score < 0.34:
        return None, []
    bpm = float(bpms[best])
    phase = float(offsets[best])
    mult = int(mults[best])
    period = 60.0 / bpm
    if phase > 0.975:
        phase = 0.0
    return {'bpm': bpm, 'fit': round(score, 3), 'subdivision': mult}, np.arange(phase * period, duration, period).tolist()


def _gap_state(rms, peak_rms, g_start, g_end):
    """Classify an onset-free interval as pause, sustained tone, or unmetered."""
    i0 = max(0, int(round((g_start + 0.12) / STEP)))
    i1 = min(len(rms), int(round((g_end - 0.08) / STEP)))
    if i1 <= i0:
        i0 = max(0, int(round(g_start / STEP)))
        i1 = min(len(rms), int(round(g_end / STEP)))
    if i1 <= i0 or peak_rms < 1e-4:
        return 'pause', 0.0
    seg = rms[i0:i1]
    med = float(np.median(seg))
    active_thresh = max(0.025 * peak_rms, 0.002)
    active_frac = float((seg >= active_thresh).mean())
    if active_frac >= 0.65 and med >= active_thresh:
        return 'sustained', min(1.0, med / peak_rms)
    if med < max(0.015 * peak_rms, 0.0008):
        return 'pause', 0.0
    return 'unmetered', min(1.0, med / peak_rms)


def _split_islands(times):
    """Partition onset indices into rhythmic islands separated by clear pauses."""
    n = len(times)
    if n == 0:
        return []
    if n == 1:
        return [(0, 1)]
    dts = np.diff(times)
    cuts = [0]
    for k, dt in enumerate(dts):
        left = dts[max(0, k - 4):k]
        right = dts[k + 1:min(len(dts), k + 5)]
        near = np.concatenate([left, right])
        near = near[near <= 1.35]
        local_ioi = float(np.median(near)) if len(near) else 0.60
        if dt >= 2.2 or dt >= max(1.55, 2.45 * local_ioi):
            cuts.append(k + 1)
    cuts.append(n)
    return [(cuts[j], cuts[j + 1]) for j in range(len(cuts) - 1)]


def _segment_island(times, strengths):
    """Track local tempo inside one rhythmic island via sliding-window Viterbi decoding."""
    n = len(times)
    span = float(times[-1] - times[0]) if n >= 2 else 0.0
    if n < 4 or span < 1.5:
        return []

    bpms = np.arange(60.0, 200.5, 0.5)
    nb = len(bpms)
    # Mild perceptual prior centered near 115 BPM to break octave ties without
    # suppressing legitimate slow (60-75 BPM) or fast (165-195 BPM) rhythms.
    prior = 0.25 + 0.75 * np.exp(-0.5 * (np.log2(bpms / 115.0) / 0.85) ** 2)

    win = 4.0
    hop = 0.5
    if span <= win + 0.5:
        windows = [(0, n, 0.5 * (times[0] + times[-1]))]
    else:
        c0 = times[0] + 1.5
        c1 = times[-1] - 1.5
        n_win = max(2, int(round((c1 - c0) / hop)) + 1)
        centers = np.linspace(c0, c1, n_win)
        windows = []
        for c in centers:
            lo_t = max(times[0], c - win / 2)
            hi_t = min(times[-1], c + win / 2)
            if hi_t - lo_t < 2.6:
                if lo_t == times[0]:
                    hi_t = min(times[-1], lo_t + 3.0)
                else:
                    lo_t = max(times[0], hi_t - 3.0)
            i0 = int(np.searchsorted(times, lo_t, side='left'))
            i1 = int(np.searchsorted(times, hi_t, side='right'))
            windows.append((i0, i1, float(c)))

    # Emission matrix: states 0..nb-1 are BPMs, state nb is UNMETERED.
    unmetered_state = nb
    nw = len(windows)
    emit = np.zeros((nw, nb + 1), dtype=float)
    win_mults = np.ones((nw, nb), dtype=int)
    emit[:, unmetered_state] = 0.36

    for w_idx, (i0, i1, _) in enumerate(windows):
        if i1 - i0 < 4:
            continue
        scores, _, mults, _ = _score_grid(times[i0:i1], strengths[i0:i1], bpms, allowed_mults=(1, 2, 4))
        emit[w_idx, :nb] = scores * prior
        win_mults[w_idx] = mults

    # Precompute transition cost matrix (nb+1 x nb+1).
    diff = np.abs(bpms[:, None] - bpms[None, :])
    log_ratio = np.abs(np.log2(bpms[None, :] / bpms[:, None]))
    trans = np.full((nb + 1, nb + 1), 0.28, dtype=float)
    trans[:nb, :nb] = np.where(
        diff <= 1.5, 0.0,
        np.where(diff <= 4.0, 0.03 * (diff - 1.5),
                 np.where(np.abs(log_ratio - 1.0) <= 0.08, 0.50, 0.28))
    )
    trans[:nb, unmetered_state] = 0.16
    trans[unmetered_state, :nb] = 0.16
    trans[unmetered_state, unmetered_state] = 0.0

    # Viterbi decoding.
    dp = np.zeros((nw, nb + 1), dtype=float)
    back = np.zeros((nw, nb + 1), dtype=int)
    dp[0] = emit[0]
    for w_idx in range(1, nw):
        cand = dp[w_idx - 1][:, None] - trans
        best_prev = np.argmax(cand, axis=0)
        back[w_idx] = best_prev
        dp[w_idx] = emit[w_idx] + cand[best_prev, np.arange(nb + 1)]

    path = np.zeros(nw, dtype=int)
    path[-1] = int(np.argmax(dp[-1]))
    for w_idx in range(nw - 2, -1, -1):
        path[w_idx] = back[w_idx + 1, path[w_idx + 1]]

    # Group consecutive windows with matching tempo (within +/-2.5 BPM).
    runs = []
    for w_idx, st in enumerate(path):
        bpm = None if st == unmetered_state else float(bpms[st])
        mult = 1 if st == unmetered_state else int(win_mults[w_idx, st])
        center = windows[w_idx][2]
        if runs and ((bpm is None and runs[-1]['bpm'] is None) or
                     (bpm is not None and runs[-1]['bpm'] is not None and
                      abs(bpm - runs[-1]['bpm']) <= 2.5)):
            runs[-1]['w_end'] = w_idx
            runs[-1]['c_end'] = center
            if bpm is not None:
                runs[-1]['bpms'].append(bpm)
                runs[-1]['mults'].append(mult)
                runs[-1]['bpm'] = float(np.median(runs[-1]['bpms']))
        else:
            runs.append({
                'bpm': bpm,
                'bpms': [] if bpm is None else [bpm],
                'mults': [] if bpm is None else [mult],
                'w_start': w_idx,
                'w_end': w_idx,
                'c_start': center,
                'c_end': center,
            })

    # Absorb isolated 1-window metered/unmetered flicker between identical neighbors.
    if len(runs) >= 3:
        cleaned = [runs[0]]
        for j in range(1, len(runs) - 1):
            cur = runs[j]
            prev_r = cleaned[-1]
            next_r = runs[j + 1]
            if (cur['w_end'] == cur['w_start'] and prev_r['bpm'] is not None and
                    next_r['bpm'] is not None and abs(prev_r['bpm'] - next_r['bpm']) <= 2.5):
                prev_r['w_end'] = cur['w_end']
                prev_r['c_end'] = cur['c_end']
                continue
            cleaned.append(cur)
        cleaned.append(runs[-1])
        # Re-merge neighbors that became adjacent.
        merged = []
        for r in cleaned:
            if merged and ((r['bpm'] is None and merged[-1]['bpm'] is None) or
                           (r['bpm'] is not None and merged[-1]['bpm'] is not None and
                            abs(r['bpm'] - merged[-1]['bpm']) <= 2.5)):
                merged[-1]['w_end'] = r['w_end']
                merged[-1]['c_end'] = r['c_end']
                merged[-1]['bpms'].extend(r['bpms'])
                merged[-1]['mults'].extend(r['mults'])
                if merged[-1]['bpms']:
                    merged[-1]['bpm'] = float(np.median(merged[-1]['bpms']))
            else:
                merged.append(r)
        runs = merged

    # Assign exact onset index boundaries [idx_lo, idx_hi) to each run.
    bounds = [0]
    for j in range(len(runs) - 1):
        left_r, right_r = runs[j], runs[j + 1]
        mid_t = 0.5 * (left_r['c_end'] + right_r['c_start'])
        split = int(np.searchsorted(times, mid_t))
        if left_r['bpm'] is not None and right_r['bpm'] is not None:
            # Refine direct tempo changepoint to the exact onset maximizing combined fit.
            search_lo = max(bounds[-1] + 4, int(np.searchsorted(times, left_r['c_end'] - 2.0)))
            search_hi = min(n - 4, int(np.searchsorted(times, right_r['c_start'] + 2.0)))
            if search_lo <= search_hi:
                # Both fits are local to this transition, even in a long medley.
                local_lo = max(bounds[-1], min(search_lo - 4, bisect_left(times, mid_t - 8)))
                local_hi = min(n, max(search_hi + 4, bisect_right(times, mid_t + 8)))
                best_val = -1.0
                best_k = split
                m_left = int(np.median(left_r['mults'])) if left_r['mults'] else 1
                m_right = int(np.median(right_r['mults'])) if right_r['mults'] else 1
                for k in range(search_lo, search_hi + 1):
                    rl, _, _, _ = _eval_single_bpm(times[local_lo:k], strengths[local_lo:k], left_r['bpm'], m_left)
                    rr, _, _, _ = _eval_single_bpm(times[k:local_hi], strengths[k:local_hi], right_r['bpm'], m_right)
                    val = rl * (k - local_lo) + rr * (local_hi - k)
                    if val > best_val:
                        best_val = val
                        best_k = k
                split = best_k
        split = max(bounds[-1], min(n, split))
        bounds.append(split)
    bounds.append(n)

    # Post-Viterbi octave-continuity check: merge contiguous subdivision densification
    # (e.g. 90 BPM quarter notes -> 90 BPM 8th notes) instead of jumping 2x.
    segs = []
    for j, r in enumerate(runs):
        i0, i1 = bounds[j], bounds[j + 1]
        if i1 <= i0:
            continue
        segs.append({'i0': i0, 'i1': i1, 'bpm': r['bpm'], 'mults': list(r['mults'])})

    changed = True
    while changed and len(segs) >= 2:
        changed = False
        for j in range(len(segs) - 1):
            a_seg, b_seg = segs[j], segs[j + 1]
            if a_seg['bpm'] is None or b_seg['bpm'] is None:
                continue
            ratio = b_seg['bpm'] / a_seg['bpm']
            if abs(math.log2(ratio) - 1.0) <= 0.07 and 65.0 <= a_seg['bpm'] <= 145.0:
                raw2, _, _, _ = _eval_single_bpm(times[b_seg['i0']:b_seg['i1']], strengths[b_seg['i0']:b_seg['i1']], a_seg['bpm'], mult=2)
                if raw2 >= 0.72:
                    a_seg['i1'] = b_seg['i1']
                    a_seg['mults'].append(2)
                    segs.pop(j + 1)
                    changed = True
                    break
            elif abs(math.log2(ratio) + 1.0) <= 0.07 and 65.0 <= b_seg['bpm'] <= 145.0:
                raw2, _, _, _ = _eval_single_bpm(times[a_seg['i0']:a_seg['i1']], strengths[a_seg['i0']:a_seg['i1']], b_seg['bpm'], mult=2)
                if raw2 >= 0.72:
                    a_seg['i1'] = b_seg['i1']
                    a_seg['bpm'] = b_seg['bpm']
                    a_seg['mults'] = [2] + b_seg['mults']
                    segs.pop(j + 1)
                    changed = True
                    break

    # Fine-tune BPM, subdivision, phase and confidence on each segment's exact onsets.
    refined = []
    for s in segs:
        st = times[s['i0']:s['i1']]
        sw = strengths[s['i0']:s['i1']]
        if s['bpm'] is None or len(st) < 4 or (st[-1] - st[0]) < 1.5:
            continue
        fine_lo = max(60.0, s['bpm'] - 2.5)
        fine_hi = min(200.0, s['bpm'] + 2.5)
        fine_grid = np.arange(fine_lo, fine_hi + 0.05, 0.1)
        pref_mults = tuple(sorted(set(s['mults']) | {1, 2}))
        best_tuple = None
        for m in pref_mults:
            for cand_bpm in fine_grid:
                raw, conf, n_match, off = _eval_single_bpm(st, sw, float(cand_bpm), mult=m)
                # Keep preference for mult=1 unless subdivision genuinely explains more hits.
                eff = raw * (1.0 if m == 1 else (0.93 if m == 2 else 0.85))
                if best_tuple is None or eff > best_tuple[0]:
                    best_tuple = (eff, float(cand_bpm), conf, n_match, m, off)
        _, best_bpm, conf, n_match, best_mult, best_off = best_tuple
        if conf < 0.36 or n_match < 4:
            continue
        refined.append({
            'i0': s['i0'],
            'i1': s['i1'],
            't_first': float(st[0]),
            't_last': float(st[-1]),
            'bpm': round(best_bpm, 2),
            'confidence': round(conf, 3),
            'subdivision': int(best_mult),
            'phase': float(best_off),
            'beat_count': int(n_match),
        })
    return refined


def segment_tempo(indices, env, amps, rms, duration, start=0.0):
    """Estimate local non-overlapping tempo segments and segmented beat grid."""
    if len(indices) < 4 or duration < 1.5:
        return [], [], None

    times = np.asarray(indices, dtype=float) * STEP
    strengths = np.sqrt(np.maximum(env[indices], 1e-12) / max(float(env[indices].max()), 1e-12))
    peak_rms = max(float(rms.max()) if len(rms) else 0.0, 1e-10)

    islands = _split_islands(times)
    metered = []
    for a0, a1 in islands:
        sub = _segment_island(times[a0:a1], strengths[a0:a1])
        for seg in sub:
            seg['i0'] += a0
            seg['i1'] += a0
            metered.append(seg)

    if not metered:
        return [], [], None

    # Compute non-overlapping [seg_start, seg_end) bounds for every metered segment.
    for idx, seg in enumerate(metered):
        per = 60.0 / seg['bpm']
        seg['rel_start'] = max(0.0, seg['t_first'] - 0.5 * per)
        seg['rel_end'] = min(duration, seg['t_last'] + 0.5 * per)
        if idx == 0 and seg['rel_start'] < 0.35:
            seg['rel_start'] = 0.0
        if idx == len(metered) - 1 and duration - seg['rel_end'] < 0.35:
            seg['rel_end'] = duration

    # Resolve touching or overlapping neighbors cleanly at midpoint of boundary onsets.
    for idx in range(len(metered) - 1):
        left, right = metered[idx], metered[idx + 1]
        if left['rel_end'] > right['rel_start']:
            mid = 0.5 * (left['t_last'] + right['t_first'])
            mid = max(left['rel_start'] + 0.1, min(right['rel_end'] - 0.1, mid))
            left['rel_end'] = mid
            right['rel_start'] = mid

    # Build final contiguous non-overlapping tempo_segments list (absolute seconds)
    # and segmented pulse grid strictly inside metered segments.
    segments = []
    pulse_rel = []
    cursor = 0.0

    def add_unmetered(u0, u1):
        if u1 - u0 < 0.4:
            return
        state, _ = _gap_state(rms, peak_rms, u0, u1)
        s0 = round(start + u0, 5)
        s1 = round(start + u1, 5)
        if segments:
            s0 = max(s0, segments[-1]['end'])
        if s1 > s0:
            segments.append({
                'start': s0,
                'end': s1,
                'bpm': None,
                'confidence': 0.0,
                'state': state,
                'beat_count': 0,
                'subdivision': None,
            })

    for seg in metered:
        if seg['rel_start'] - cursor >= 0.4:
            add_unmetered(cursor, seg['rel_start'])
            seg_lo = seg['rel_start']
        else:
            seg_lo = cursor if segments else seg['rel_start']
        seg_hi = seg['rel_end']
        s0 = round(start + seg_lo, 5)
        s1 = round(start + seg_hi, 5)
        if segments:
            s0 = max(s0, segments[-1]['end'])
        s1 = min(s1, round(start + duration, 6))
        if s1 <= s0:
            continue
        segments.append({
            'start': s0,
            'end': s1,
            'bpm': seg['bpm'],
            'confidence': seg['confidence'],
            'state': 'steady',
            'beat_count': seg['beat_count'],
            'subdivision': seg['subdivision'],
        })
        cursor = seg_hi

        # Generate phase-locked beat grid strictly inside [seg_lo, seg_hi).
        per = 60.0 / seg['bpm']
        phase = seg['phase']
        if phase > 0.975:
            phase = 0.0
        k0 = math.ceil((seg_lo - phase * per) / per - 1e-9)
        t_beat = (k0 + phase) * per
        while t_beat < seg_hi - 1e-6:
            if t_beat >= seg_lo - 1e-6 and 0.0 <= t_beat < duration:
                pulse_rel.append(t_beat)
            t_beat += per

    if duration - cursor >= 0.4:
        add_unmetered(cursor, duration)

    # Summarize dominant tempo for backward-compatible top-level `tempo` field.
    metered_out = [s for s in segments if s['bpm'] is not None]
    if not metered_out:
        return segments, [], None
    bpms_found = [s['bpm'] for s in metered_out]
    weights_dur = [(s['end'] - s['start']) * max(0.1, s['confidence']) for s in metered_out]
    uniform = (max(bpms_found) - min(bpms_found)) <= 2.5
    if uniform:
        w_tot = sum(weights_dur)
        avg_bpm = round(sum(b * w for b, w in zip(bpms_found, weights_dur)) / w_tot, 2)
        avg_conf = round(sum(s['confidence'] * w for s, w in zip(metered_out, weights_dur)) / w_tot, 3)
        dom_sub = max(metered_out, key=lambda s: (s['end'] - s['start']) * s['confidence'])['subdivision']
        global_tempo = {'bpm': avg_bpm, 'fit': avg_conf, 'subdivision': dom_sub, 'segmented': False}
    else:
        dom = max(metered_out, key=lambda s: (s['end'] - s['start']) * s['confidence'])
        global_tempo = {
            'bpm': dom['bpm'],
            'fit': dom['confidence'],
            'subdivision': dom['subdivision'],
            'segmented': True,
            'bpm_range': [round(min(bpms_found), 2), round(max(bpms_found), 2)],
        }
    return segments, pulse_rel, global_tempo


def suggest_cuts(hits, segments, pulse_grid, env, amps, rms, duration, a):
    """Build audio-grounded cut, hold and review suggestions without altering detected hits."""
    peak_rms = max(float(rms.max()) if len(rms) else 0.0, 1e-10)
    fps = a.timeline_fps
    start = a.start
    end_abs = round(start + duration, 6)

    def frame_of(abs_t):
        return math.floor(abs_t * fps + 0.5)

    preset = PACING_DEFAULTS[a.pacing]
    min_cut = preset['min_cut'] if a.min_cut is None else float(a.min_cut)
    str_floor = preset['strength']
    period_scale = preset['period_scale']
    explicit_min = a.min_cut is not None

    suggestions = []

    # 1. Detect pause / silence holds and sustained-note holds across onset-free spans.
    hit_rel = [h['time'] - start for h in hits]
    boundaries = [0.0] + hit_rel + [duration]
    has_signal = peak_rms >= 1e-4

    if has_signal:
        for b_idx in range(len(boundaries) - 1):
            g0, g1 = boundaries[b_idx], boundaries[b_idx + 1]
            span = g1 - g0
            if span < 1.2:
                continue
            # Avoid emitting a pause hold on pure silence tracks with zero audio signal.
            state, rel_rms = _gap_state(rms, peak_rms, g0, g1)
            if state == 'sustained':
                t0 = round(start + g0, 5)
                t1 = round(min(end_abs, start + g1), 5)
                if t1 > t0 and t0 < start + duration:
                    suggestions.append({
                        'time': t0,
                        'end_time': t1,
                        'frame': frame_of(t0),
                        'end_frame': frame_of(t1),
                        'action': 'hold',
                        'strength': round(rel_rms, 4),
                        'slowmo_candidate': True,
                        'reason_code': 'sustained_hold',
                        'reason': _reason('sustained_hold', a.lang),
                    })
            elif state == 'pause' and hits:
                # Only mark interior or post-music pauses when there is actual music.
                if b_idx > 0 or span >= 1.5:
                    t0 = round(start + g0, 5)
                    t1 = round(min(end_abs, start + g1), 5)
                    if t1 > t0 and t0 < start + duration:
                        suggestions.append({
                            'time': t0,
                            'end_time': t1,
                            'frame': frame_of(t0),
                            'end_frame': frame_of(t1),
                            'action': 'hold',
                            'strength': 0.0,
                            'slowmo_candidate': False,
                            'reason_code': 'pause_hold',
                            'reason': _reason('pause_hold', a.lang),
                        })

    if not hits:
        suggestions.sort(key=lambda c: (c['time'], 0 if c['action'] == 'cut' else 1))
        return suggestions

    # Helper: locate tempo segment and beat-grid alignment for each hit.
    pulse_arr = np.asarray([p['time'] for p in pulse_grid], dtype=float) if pulse_grid else np.array([], dtype=float)
    seg_boundaries = []
    for j in range(len(segments) - 1):
        if segments[j]['bpm'] is not None and segments[j + 1]['bpm'] is not None:
            if abs(segments[j]['bpm'] - segments[j + 1]['bpm']) > 2.5:
                seg_boundaries.append(segments[j]['end'])

    segment_starts = [s['start'] for s in segments]

    def find_seg(t_abs):
        idx = bisect_right(segment_starts, t_abs) - 1
        return segments[idx] if idx >= 0 and t_abs < segments[idx]['end'] else None

    # Compute local onset density, acoustic energy ratio, and focus alignment for each hit.
    hit_times = np.asarray([h['time'] for h in hits], dtype=float)
    hit_energy = []
    for h in hits:
        fi = max(0, min(len(rms) - 1, int(round((h['time'] - start) / STEP))))
        local_e = float(rms[max(0, fi - 2):min(len(rms), fi + 8)].max()) if len(rms) else 0.0
        hit_energy.append(min(1.0, local_e / peak_rms))
    last_cut_time = -1e9
    last_review_time = -1e9
    prev_was_pickup = False

    for idx, h in enumerate(hits):
        t = h['time']
        s_val = float(h['strength'])
        e_val = hit_energy[idx]
        seg = find_seg(t)
        metered = seg is not None and seg['bpm'] is not None and seg['confidence'] >= 0.45
        per = (60.0 / seg['bpm']) if (seg is not None and seg['bpm'] is not None) else 0.55

        # Check distance to inferred pulse grid (beat and regular eighth-note subdivision).
        if len(pulse_arr):
            at = bisect_left(pulse_arr, t)
            nearest_beat = min(abs(float(pulse_arr[j]) - t)
                               for j in (at - 1, at) if 0 <= j < len(pulse_arr))
            on_beat = nearest_beat <= max(0.055, 0.14 * per)
            on_half_beat = abs(nearest_beat - 0.5 * per) <= max(0.055, 0.14 * per)
        else:
            on_beat = False
            on_half_beat = False

        # Check phrase entry after pause/sustain, clip start, or weak pickup.
        dt_prev = (t - hit_times[idx - 1]) if idx > 0 else (t - start)
        is_entry = prev_was_pickup or (idx == 0 and s_val >= str_floor) or (dt_prev >= max(1.1, 1.9 * per))

        # Check dense percussion cluster around t (+/- 0.65 s).
        near_count = bisect_right(hit_times, t + 0.65) - bisect_left(hit_times, t - 0.65)
        beat_rate = (1.0 / per) if metered else 2.0
        local_rate = near_count / 1.3
        is_dense = near_count >= 4 and local_rate >= max(2.6, 1.45 * beat_rate)

        # Focus preference bonus.
        focus_match = (
            (a.focus == 'bass' and (h['band'] == 'low' or h['candidate'] == 'kick-like')) or
            (a.focus == 'high' and (h['band'] == 'high' or h['candidate'] == 'hat-like'))
        )

        # Tempo transition boundary check.
        near_tempo_change = bisect_left(seg_boundaries, t - 0.35) < bisect_right(seg_boundaries, t + 0.35)

        # Effective spacing between cuts depends on pacing, burst density, and --min-cut.
        if explicit_min:
            req_gap = min_cut
        elif is_dense and a.pacing == 'fast':
            req_gap = min_cut
        elif is_entry:
            req_gap = min_cut
        else:
            req_gap = max(min_cut, period_scale * per)
            if focus_match and a.pacing != 'long':
                req_gap = max(min_cut, 0.85 * per)

        # Weak pickup / anacrusis detection using both novelty strength and acoustic RMS.
        next_close = (idx + 1 < len(hits) and (hit_times[idx + 1] - t) <= max(0.65, 1.15 * per))
        next_stronger_novelty = next_close and hits[idx + 1]['strength'] >= max(0.45, s_val * 1.45)
        next_stronger_rms = next_close and hit_energy[idx + 1] >= max(0.45, e_val * 2.0)
        soft_novelty = s_val < max(0.32, str_floor * 0.95) and next_stronger_novelty
        soft_acoustic = e_val < 0.30 and next_stronger_rms
        is_weak_pickup = (soft_novelty or soft_acoustic) and (idx == 0 or dt_prev >= 0.9 or not on_beat)
        prev_was_pickup = False

        # Decide action: cut vs review vs skip.
        if not metered:
            # Insufficient rhythmic evidence -> never force an unsupported cut; flag for review.
            if s_val >= 0.22 and (t - last_review_time) >= max(0.45, min_cut):
                suggestions.append({
                    'time': t,
                    'end_time': None,
                    'frame': h['frame'],
                    'end_frame': None,
                    'action': 'review',
                    'strength': round(s_val, 4),
                    'slowmo_candidate': False,
                    'reason_code': 'unmetered_review',
                    'reason': _reason('unmetered_review', a.lang),
                })
                last_review_time = t
            continue

        if is_weak_pickup:
            prev_was_pickup = True
            if (t - last_review_time) >= 0.35:
                suggestions.append({
                    'time': t,
                    'end_time': None,
                    'frame': h['frame'],
                    'end_frame': None,
                    'action': 'review',
                    'strength': round(min(s_val, max(e_val, 0.05)), 4),
                    'slowmo_candidate': False,
                    'reason_code': 'weak_pickup_review',
                    'reason': _reason('weak_pickup_review', a.lang),
                })
                last_review_time = t
            continue

        # Score eligibility for a grounded cut on this observed onset.
        eff_strength = s_val + (0.08 if focus_match else 0.0) + (0.10 if is_entry else 0.0)
        can_cut = (t - last_cut_time) >= req_gap - 1e-6

        if near_tempo_change and (t - last_review_time) >= 0.45 and not is_entry:
            suggestions.append({
                'time': t,
                'end_time': None,
                'frame': h['frame'],
                'end_frame': None,
                'action': 'review',
                'strength': round(s_val, 4),
                'slowmo_candidate': False,
                'reason_code': 'tempo_change_review',
                'reason': _reason('tempo_change_review', a.lang),
            })
            last_review_time = t
            continue

        if can_cut and eff_strength >= str_floor and (on_beat or is_entry or is_dense or focus_match):
            if is_entry:
                code = 'downbeat_entry'
            elif is_dense and a.pacing != 'long':
                code = 'dense_burst'
            elif focus_match and a.focus != 'all':
                code = 'focus_accent'
            else:
                code = 'strong_beat'
            suggestions.append({
                'time': t,
                'end_time': None,
                'frame': h['frame'],
                'end_frame': None,
                'action': 'cut',
                'strength': round(s_val, 4),
                'slowmo_candidate': False,
                'reason_code': code,
                'reason': _reason(code, a.lang),
            })
            last_cut_time = t
        elif (not on_beat and not on_half_beat) and s_val >= max(0.35, str_floor) and (t - last_review_time) >= max(0.5, min_cut) and (t - last_cut_time) >= 0.25:
            suggestions.append({
                'time': t,
                'end_time': None,
                'frame': h['frame'],
                'end_frame': None,
                'action': 'review',
                'strength': round(s_val, 4),
                'slowmo_candidate': False,
                'reason_code': 'syncopated_review',
                'reason': _reason('syncopated_review', a.lang),
            })
            last_review_time = t

    suggestions.sort(key=lambda c: (c['time'], 0 if c['action'] == 'cut' else (1 if c['action'] == 'review' else 2)))
    return suggestions


def transient(amps, i):
    # Compare the attack with the preceding ~40 ms. These are spectral
    # candidates rather than a trained source separator.
    before = amps[max(0, i - 9):max(0, i - 3)]
    floor = before.mean(0) if len(before) else np.zeros(6)
    gain = np.maximum(0, amps[i:i + 8].max(0) - floor)
    low, body, top = (float(np.linalg.norm(gain[u:v])) for u, v in [(0, 2), (2, 4), (4, 6)])
    if low > max(.006, body * 1.65, top * 1.8):
        return 'kick-like'
    if top > max(.003, body * 1.20, low * 1.7):
        return 'hat-like'
    if body > .005 and top > body * .31 and low < body * .9:
        return 'snare-like'
    return 'other'


def analyze(a, cmd, write):
    raw = subprocess.check_output(cmd + ['-map', '0:a:0', '-vn', '-ar', str(SR), '-ac', '1', '-f', 'f32le', '-'])
    x = np.frombuffer(raw, dtype='<f4')
    if not np.isfinite(x).all():
        raise ValueError("Decoded music contains non-finite samples.")
    if a.end is not None:
        # FFmpeg rounds a requested duration to whole samples.
        x = x[:math.ceil((a.end - a.start) * SR)]
    if not len(x):
        raise ValueError("No audio samples in the selected interval.")
    duration = len(x) / SR
    if a.end is not None:
        duration = min(duration, a.end - a.start)
    amps, flux, rms = features(x, with_rms=True)
    del raw, x
    indices, env = detect(amps, flux, a)
    indices = [i for i in indices if i * STEP < duration]
    segments, beats, tempo = segment_tempo(indices, env, amps, rms, duration, start=a.start)

    hits = []
    peak = max(float(env.max()), 1e-10)

    def mark(t):
        return dict(time=round(a.start + t, 5), frame=math.floor((a.start + t) * a.timeline_fps + .5))

    for i in indices:
        # Classify the changing spectrum, not the identity of an instrument.
        q = flux[i]
        power = np.array([np.linalg.norm(q[:2]), np.linalg.norm(q[2:4]), np.linalg.norm(q[4:])])
        label = ('low', 'mid', 'high')[int(power.argmax())]
        if power.max() / max(float(power.sum()), 1e-10) < .52:
            label = 'mixed'
        hits.append(dict(**mark(i * STEP), candidate=transient(amps, i), band=label, strength=round(float(env[i]) / peak, 4)))

    # A displayed event always belongs to the half-open interval it is in.
    stop = min(round(a.start + duration, 6), a.end if a.end is not None else math.inf)
    hits = [h for h in hits if a.start <= h['time'] < stop]
    for s in segments:
        s['start'] = max(a.start, s['start'])
        s['end'] = min(stop, s['end'])
    segments = [s for s in segments if s['end'] > s['start']]
    grid = []
    seen_frames = set()
    si = 0
    for t in beats:
        item = mark(t)
        while si < len(segments) and segments[si]['end'] <= item['time']:
            si += 1
        if si < len(segments) and segments[si]['start'] <= item['time'] and segments[si]['bpm'] is not None:
            if a.start <= item['time'] < stop and item['frame'] not in seen_frames:
                grid.append(item)
                seen_frames.add(item['frame'])
    cuts = suggest_cuts(hits, segments, grid, env, amps, rms, duration, a)

    # A pause or sustain starts at its anchor transient. Avoid conflicting
    # same-frame instructions and redundant changes at very low editing rates.
    cut_frames = set()
    held = {c['frame'] for c in cuts if c['action'] == 'hold'}
    clean = []
    for cue in cuts:
        if cue['time'] < a.start or cue['time'] >= stop:
            continue
        if cue['action'] == 'cut':
            if cue['frame'] in cut_frames:
                continue
            cut_frames.add(cue['frame'])
        elif cue['action'] == 'review' and cue['frame'] in held:
            continue
        elif cue['action'] == 'hold':
            cue['end_time'] = min(cue['end_time'], stop)
            cue['end_frame'] = math.floor(cue['end_time'] * a.timeline_fps + .5)
            cue['anchor_cut'] = cue['frame'] in cut_frames
        clean.append(cue)
    cuts = clean

    write(a.out / 'hits.csv', hits, ['time', 'frame', 'candidate', 'band', 'strength'])
    write(a.out / 'pulse.csv', grid, ['time', 'frame'])
    write(a.out / 'tempo_segments.csv', segments, ['start', 'end', 'bpm', 'confidence', 'state', 'beat_count', 'subdivision'])
    write(a.out / 'cut_suggestions.csv', cuts,
          ['time', 'end_time', 'frame', 'end_frame', 'action', 'strength', 'slowmo_candidate', 'reason_code', 'reason'])

    # Aggregate ~46 ms per row. The reported levels are relative to the largest band.
    stride = 8
    bands = np.maximum.reduceat(amps, np.arange(0, len(amps), stride), axis=0)
    levels = np.maximum(-90, 20 * np.log10(np.maximum(bands, 1.e-10) / max(float(amps.max()), 1.e-6)))
    if amps.max() < 1.e-6:
        levels.fill(-90.)
    matrix = []
    for i, v in enumerate(levels):
        if i * stride * STEP >= duration:
            break
        matrix.append([round(a.start + i * stride * STEP, 5), *np.round(v.astype(float), 1).tolist()])
    names = ['time'] + [k + '_db_rel' for k in BANDS]
    write(a.out / 'spectrum.csv', (dict(zip(names, row)) for row in matrix), names)

    lang_idx = ('en', 'ja', 'zh').index(a.lang)
    eff_min_cut = PACING_DEFAULTS[a.pacing]['min_cut'] if a.min_cut is None else float(a.min_cut)
    print(len(hits), 'onset candidates,', len(segments), 'tempo segments,', len(cuts), 'cut cues, tempo:', tempo)
    return dict(
        end=stop,
        hits=hits,
        pulse=grid,
        tempo=tempo,
        tempo_segments=segments,
        cut_suggestions=cuts,
        bands=list(BANDS),
        hz=EDGES,
        spectrum=matrix,
        focus=a.focus,
        gap=a.gap,
        pacing=a.pacing,
        min_cut=eff_min_cut,
        timeline_fps=a.timeline_fps,
        hop_seconds=STEP,
        score_notes={k: v[lang_idx] for k, v in SCORE_GUIDE.items()},
    )


# ---------- Group D (v1.7.0-rc.1): Layered Music Structure, Editable Anchors, Multi-Version Align & HarmonixSet ----------

def build_layered_music_structure(
    music_report: dict,
    *,
    manual_section_anchors: list[dict] | None = None,
) -> dict:
    """Build compatible layered music structure on top of music.py output.

    Explicitly separates transients, main_beats, phrases, editable sections (with multiple candidates),
    vocal entry/exit/breath/space hints, and density/tonal shifts. NEVER converts every onset into a cut.
    """
    hits = list(music_report.get("hits") or [])
    pulse = list(music_report.get("pulse") or [])
    cuts = list(music_report.get("cut_suggestions") or [])
    spectrum = list(music_report.get("spectrum") or [])
    end_s = float(music_report.get("end") or (pulse[-1]["time"] if pulse else (hits[-1]["time"] if hits else 0.0)))

    # 1. Transients (onset candidates — explicitly NOT 1:1 cut points!)
    transients = [
        {"time": float(h["time"]), "strength": float(h.get("strength", 0.0)), "candidate": h.get("candidate", "onset")}
        for h in hits
    ]

    # 2. Main beats & 4-beat downbeats
    main_beats = [
        {"index": i, "time": float(p["time"]), "is_downbeat_est": (i % 4 == 0)}
        for i, p in enumerate(pulse)
    ]

    # 3. Phrases (grouped every 8 beats, or 8-second fallback when unmetered)
    phrases: list[dict] = []
    if len(main_beats) >= 8:
        for i in range(0, len(main_beats), 8):
            p0 = main_beats[i]["time"]
            p1 = main_beats[min(i + 8, len(main_beats) - 1)]["time"] if i + 8 < len(main_beats) else end_s
            if p1 > p0:
                phrases.append({"phrase_index": len(phrases), "start": round(p0, 4), "end": round(p1, 4), "beats": min(8, len(main_beats) - i)})
    elif end_s > 0:
        cur = 0.0
        while cur < end_s - 0.5:
            nxt = min(end_s, cur + 8.0)
            phrases.append({"phrase_index": len(phrases), "start": round(cur, 4), "end": round(nxt, 4), "beats": None})
            cur = nxt

    # 4. Vocal entry/exit, breath candidates, silence/space, and tonal/density shifts from spectrum matrix
    vocal_events: list[dict] = []
    density_tonal_shifts: list[dict] = []
    if spectrum and len(spectrum[0]) >= 7:
        # Columns: [time, sub, bass, low_mid, mid, presence, high]
        arr = np.array(spectrum, dtype=np.float64)
        ts = arr[:, 0]
        # Presence (3.9kHz) + mid (1.2kHz) proxy for vocal prominence; overall mean for silence/space
        vocal_proxy = 0.55 * arr[:, 5] + 0.45 * arr[:, 4]
        full_e = np.mean(arr[:, 1:7], axis=1)
        thr_v = float(np.percentile(vocal_proxy, 45))
        in_vocal = False
        for i in range(len(ts)):
            if not in_vocal and vocal_proxy[i] >= thr_v + 4.0:
                in_vocal = True
                vocal_events.append({"kind": "vocal_entry_hint", "time": round(float(ts[i]), 3), "source": "spectral_presence_proxy"})
            elif in_vocal and vocal_proxy[i] <= thr_v - 4.0:
                in_vocal = False
                vocal_events.append({"kind": "vocal_exit_hint", "time": round(float(ts[i]), 3), "source": "spectral_presence_proxy"})
            if full_e[i] <= -42.0 and (not vocal_events or vocal_events[-1]["kind"] != "silence_space" or ts[i] - vocal_events[-1]["time"] > 1.0):
                vocal_events.append({"kind": "silence_space", "time": round(float(ts[i]), 3), "level_db_rel": round(float(full_e[i]), 1)})
        # Detect spectral tilt / density jumps across 2-second windows
        win_rows = max(4, int(round(2.0 / max(0.01, float(ts[1] - ts[0]))))) if len(ts) > 1 else 4
        for i in range(win_rows, len(ts) - win_rows, win_rows):
            left_spec = np.mean(arr[i - win_rows:i, 1:7], axis=0)
            right_spec = np.mean(arr[i:i + win_rows, 1:7], axis=0)
            spec_delta = float(np.linalg.norm(right_spec - left_spec))
            t_cur = float(ts[i])
            d_left = sum(1 for h in transients if t_cur - 2.0 <= h["time"] < t_cur)
            d_right = sum(1 for h in transients if t_cur <= h["time"] < t_cur + 2.0)
            if spec_delta >= 12.0 or abs(d_right - d_left) >= 4:
                density_tonal_shifts.append({
                    "time": round(t_cur, 3),
                    "spectral_shift_db": round(spec_delta, 2),
                    "onset_density_delta": int(d_right - d_left),
                })

    # Include pause/breath holds already flagged in cut_suggestions
    for c in cuts:
        if c.get("reason_code") == "pause_hold":
            vocal_events.append({
                "kind": "breath_or_pause_hold",
                "time": float(c["time"]),
                "end_time": float(c.get("end_time", c["time"])),
                "source": "music_cut_hold",
            })

    # 5. Editable section anchors + multiple candidates per boundary (manual overrides take priority!)
    sections: list[dict] = []
    if manual_section_anchors:
        ordered = sorted(manual_section_anchors, key=lambda s: float(s["start"]))
        for idx, s in enumerate(ordered):
            t0 = float(s["start"])
            t1 = float(s.get("end", ordered[idx + 1]["start"] if idx + 1 < len(ordered) else end_s))
            # Provide nearby beat/shift alternatives as candidates while keeping human anchor primary
            nearby = sorted({
                round(b["time"], 3) for b in main_beats if abs(b["time"] - t0) <= 1.2
            } | {round(t0, 3)})
            sections.append({
                "section_id": str(s.get("id") or f"S{idx + 1:02d}"),
                "label": str(s.get("label") or f"section_{idx + 1}"),
                "start": round(t0, 4),
                "end": round(t1, 4),
                "source": "manual_anchor",
                "human_editable": True,
                "boundary_candidates_s": nearby[:5],
            })
    else:
        # Derive coarse multi-candidate sections from density/tonal shifts + tempo segments (never 1:1 with onsets!)
        cand_times = [0.0]
        for sh in density_tonal_shifts:
            if sh["time"] - cand_times[-1] >= 8.0 and end_s - sh["time"] >= 4.0:
                cand_times.append(sh["time"])
        if not cand_times or end_s - cand_times[-1] > 0.1:
            cand_times.append(end_s)
        for idx, (t0, t1) in enumerate(zip(cand_times, cand_times[1:])):
            nearby = sorted({
                round(b["time"], 3) for b in main_beats if abs(b["time"] - t0) <= 1.2
            } | {round(t0, 3)})
            sections.append({
                "section_id": f"A{idx + 1:02d}",
                "label": f"auto_section_{idx + 1}",
                "start": round(float(t0), 4),
                "end": round(float(t1), 4),
                "source": "auto_shift_candidate",
                "human_editable": True,
                "boundary_candidates_s": nearby[:5],
            })

    return {
        "schema": "layered_music_structure.v1",
        "onsets_auto_converted_to_cuts": False,
        "layers": {
            "transients": transients,
            "main_beats": main_beats,
            "phrases": phrases,
            "sections": sections,
            "vocal_events": vocal_events,
            "density_and_tonal_shifts": density_tonal_shifts,
        },
        "counts": {
            "transients": len(transients),
            "main_beats": len(main_beats),
            "phrases": len(phrases),
            "sections": len(sections),
            "vocal_events": len(vocal_events),
            "density_and_tonal_shifts": len(density_tonal_shifts),
            "suggested_cuts": len(cuts),
        },
    }


def parse_harmonixset_annotations(seg_path, beat_path=None) -> dict:
    """Parse HarmonixSet text annotations and validate timing logic only (never claims audio accuracy)."""
    from pathlib import Path as _P
    sp_f = _P(seg_path)
    segments = []
    for ln in sp_f.read_text("utf-8", errors="replace").splitlines():
        parts = ln.strip().split()
        if len(parts) >= 2:
            segments.append({"time": float(parts[0]), "label": " ".join(parts[1:]).lower()})
    seg_mono = all(segments[i]["time"] >= segments[i - 1]["time"] for i in range(1, len(segments)))

    beats = []
    beat_mono = True
    if beat_path is not None and _P(beat_path).is_file():
        for ln in _P(beat_path).read_text("utf-8", errors="replace").splitlines():
            parts = ln.strip().split()
            if parts:
                beats.append({
                    "time": float(parts[0]),
                    "beat_in_bar": int(float(parts[1])) if len(parts) >= 2 else None,
                })
        beat_mono = all(beats[i]["time"] >= beats[i - 1]["time"] for i in range(1, len(beats)))

    return {
        "schema": "harmonixset_parsed.v1",
        "track_id": sp_f.stem,
        "audio_present": False,
        "observation_mode": "annotations_only",
        "audio_accuracy_claimed": False,
        "segments_monotonic": seg_mono,
        "beats_monotonic": beat_mono,
        "segment_count": len(segments),
        "beat_count": len(beats),
        "segments": segments,
        "beats": beats,
    }


def align_song_versions(
    ref_env: np.ndarray,
    alt_env: np.ndarray,
    *,
    hop_s: float = 0.01,
    win_s: float = 8.0,
    step_s: float = 4.0,
    min_ncc: float = 0.45,
) -> dict:
    """Align two versions of a song across sliding windows to expose local splices and arrangement diffs.

    Explicitly rejects forcing a single global offset when matched window offsets diverge.
    """
    e_ref = np.asarray(ref_env, dtype=np.float64)
    e_alt = np.asarray(alt_env, dtype=np.float64)
    if not (hop_s > 0 and win_s > 0 and step_s > 0 and 0 < min_ncc <= 1) or any(
            arr.ndim != 1 or not np.isfinite(arr).all() for arr in (e_ref, e_alt)):
        raise ValueError("Invalid alignment input or window")
    e_ref = e_ref - np.mean(e_ref) if len(e_ref) else e_ref
    e_alt = e_alt - np.mean(e_alt) if len(e_alt) else e_alt
    win = max(16, int(round(win_s / hop_s)))
    step = max(8, int(round(step_s / hop_s)))
    if len(e_ref) < win or len(e_alt) < win:
        return {"schema": "song_version_alignment.v1", "single_global_offset_valid": False, "windows": [], "splices_detected": []}

    n_fft = 1 << int(math.ceil(math.log2(len(e_ref) + win)))
    F_ref = np.fft.rfft(e_ref, n=n_fft)
    def sums(values):
        integral = np.r_[0., np.cumsum(values)]
        return integral[win:] - integral[:-win]

    energy = np.maximum(0., sums(e_ref ** 2) - sums(e_ref) ** 2 / win)
    windows = []
    starts = list(range(0, len(e_alt) - win + 1, step))
    if starts[-1] != len(e_alt) - win:
        starts.append(len(e_alt) - win)
    for s_idx in starts:
        seg = e_alt[s_idx:s_idx + win]
        seg = seg - np.mean(seg)
        seg_n = float(np.linalg.norm(seg))
        corr = np.fft.irfft(F_ref * np.conj(np.fft.rfft(seg, n=n_fft)), n=n_fft)[:len(energy)]
        denom = np.sqrt(energy) * seg_n
        ncc = np.clip(np.divide(corr, denom, out=np.zeros_like(corr), where=denom > 1e-10), -1., 1.)
        best_r = int(np.argmax(ncc))
        distant = ncc[np.abs(np.arange(len(ncc)) - best_r) * hop_s > .25]
        ambiguous = bool(seg_n < 1e-10 or (distant.size and ncc[best_r] - distant.max() < .015))
        windows.append({
            "ambiguous": ambiguous,
            "alt_start_s": round(s_idx * hop_s, 3),
            "ref_start_s": round(best_r * hop_s, 3),
            "offset_ref_minus_alt_s": round((best_r - s_idx) * hop_s, 3),
            "ncc": round(float(ncc[best_r]), 4),
        })

    strong = [w for w in windows if w["ncc"] >= min_ncc and not w["ambiguous"]]
    splices = []
    for w0, w1 in zip(strong, strong[1:]):
        jump = round(w1["offset_ref_minus_alt_s"] - w0["offset_ref_minus_alt_s"], 3)
        if abs(jump) > 0.25:
            splices.append({
                "between_alt_s": [w0["alt_start_s"], w1["alt_start_s"]],
                "offset_jump_s": jump,
            })
    offsets = [w["offset_ref_minus_alt_s"] for w in strong]
    spread = round(max(offsets) - min(offsets), 3) if offsets else None
    single_ok = bool(spread is not None and spread <= 0.15 and not splices
                     and len(strong) >= max(2, math.ceil(len(windows) * 0.6)))
    return {
        "schema": "song_version_alignment.v1",
        "ref_duration_s": round(len(e_ref) * hop_s, 3),
        "alt_duration_s": round(len(e_alt) * hop_s, 3),
        "strong_window_count": len(strong),
        "total_window_count": len(windows),
        "offset_spread_s": spread,
        "single_global_offset_valid": single_ok,
        "splices_detected": splices,
        "windows": windows,
    }
