"""Auto-generate five distinct MAD editing timelines (A–E) with Kishotenketsu 4-act narrative pacing,
Eye-Trace visual focal continuity, lighting-mood continuity, J-Cut/L-Cut audio bridge planning,
11 optical/action-match transitions, C^2 speed ramps, split-screens/masks, strict shot deduplication,
and surgical partial revisions with cross-plan remixing (v1.6.0).
"""
from bisect import bisect_left, bisect_right
import copy
import hashlib
import json
import math
from pathlib import Path

import effects
import re

import numpy as np
from PIL import Image

import optical_flow


PLAN_PROFILES = {
    "A": {
        "id": "A",
        "code": "narrative",
        "name": {"en": "Plan A · Character Narrative", "ja": "案 A・人物叙事", "zh": "A 方案 · 人物叙事"},
        "subtitle_style": "minimal_cinema",
        "min_clip_s": 0.95,
        "max_clip_s": 3.40,
        "target_cut_s": 1.65,
        "prefer_motion": ("still", "gentle"),
        "ramp_ratio": 0.18,
        "composite_ratio": 0.08,
        "transition_bias": ("light_leak_wipe", "luma_dissolve", "anamorphic_flare", "optical_bloom", "hard_cut"),
        "summary": {
            "en": "Follow a character through four phrases. Give reactions time, preserve gaze continuity and mark possible sound bridges.",
            "ja": "人物の反応に間を置き、視線のつながりと音の受け渡し候補を四つの楽節で組み立てます。",
            "zh": "沿四段乐句跟随人物，给反应镜头留时间，优先衔接视线，标记原声可提前或延续的位置。",
        },
    },
    "B": {
        "id": "B",
        "code": "rhythm",
        "name": {"en": "Plan B · Action & Beat Sync", "ja": "案 B・アクション＆ビート重視", "zh": "B 方案 · 动作卡点与变速"},
        "subtitle_style": "kinetic_impact",
        "min_clip_s": 0.35,
        "max_clip_s": 1.85,
        "target_cut_s": 0.78,
        "prefer_motion": ("dynamic", "gentle"),
        "ramp_ratio": 0.42,
        "composite_ratio": 0.22,
        "transition_bias": ("hard_cut", "whip_pan", "impact_shake_rgb", "zoom_blur", "anamorphic_flare", "spin_whip", "scale_flow"),
        "summary": {
            "en": "Compare complete gestures with cuts on stronger hits. Shape movement with original-frame speed ramps and directional cuts.",
            "ja": "強い打音に動きをつなぎます。原画の五次曲線変速と方向の合うカットを使います。",
            "zh": "按动作选择强拍，比较完整动作和接触帧切换。用原帧五次曲线变速，沿动作方向切换镜头。",
        },
    },
    "C": {
        "id": "C",
        "code": "typography",
        "name": {"en": "Plan C · Typography & Visual Design", "ja": "案 C・歌詞演出＆ビジュアル設計", "zh": "C 方案 · 动态歌词与几何视效"},
        "subtitle_style": "kinetic_design",
        "min_clip_s": 0.65,
        "max_clip_s": 2.60,
        "target_cut_s": 1.20,
        "prefer_motion": ("gentle", "still", "dynamic"),
        "ramp_ratio": 0.28,
        "composite_ratio": 0.30,
        "transition_bias": ("light_leak_wipe", "anamorphic_flare", "optical_bloom", "whip_pan", "zoom_blur", "motion_push"),
        "summary": {
            "en": "Choose open space and consistent light for text. With lyrics, keep the main column steady across cuts.",
            "ja": "余白と光のつながりを重視し、歌詞がある場合はカットをまたぐ縦組みの位置を安定させます。",
            "zh": "优先挑选光影呼应、有留白的构图。提供歌词时，让主字列跨镜头保持位置，给译文留出次要空间。",
        },
    },
    "D": {
        "id": "D", "code": "memory",
        "name": {"zh": "D 方案 · 意境意识流", "en": "Plan D · Associative Memory", "ja": "案 D・心象と記憶"},
        "subtitle_style": "minimal_cinema", "min_clip_s": 1.30, "max_clip_s": 5.6,
        "target_cut_s": 2.95, "prefer_motion": ("still", "gentle"),
        "ramp_ratio": 0, "composite_ratio": 0, "transition_bias": ("hard_cut",),
        "summary": {"zh": "用相近光色、意象或平静的动作连接记忆。复看时检查同一意象再出现时意义是否改变。",
                    "en": "Link calm movement, light and motifs. Review what changes on each return.",
                    "ja": "光とモチーフで記憶をつなぎ、反復による意味の変化を確かめます。"},
    },
    "E": {
        "id": "E", "code": "build_release",
        "name": {"zh": "E 方案 · 蓄力宣泄", "en": "Plan E · Build and Release", "ja": "案 E・蓄積と解放"},
        "subtitle_style": "kinetic_impact", "min_clip_s": 0.4, "max_clip_s": 4.3,
        "target_cut_s": 1.8, "prefer_motion": ("gentle", "dynamic"),
        "ramp_ratio": 0, "composite_ratio": 0, "transition_bias": ("hard_cut",),
        "summary": {"zh": "先看清人物付出的代价，再对比动作与后果。密度变化仅供试剪，按人物反应确认高点。",
                    "en": "Test the cost, the action and its aftermath. Review peaks against performance.",
                    "ja": "行動の重みとその結果を対比し、表情で感情の頂点を確認します。"},
    },
}


class ShotLedger:
    """Tracks used source intervals to prevent accidental shot repetition across timelines or partial revisions."""

    def __init__(self, min_gap_s: float = 0.08):
        self.min_gap_s = float(min_gap_s)
        self.used: list[tuple[str, float, float]] = []

    def is_available(self, source_id: str, start: float, end: float) -> bool:
        for sid, u0, u1 in self.used:
            if sid != source_id:
                continue
            if end > u0 - self.min_gap_s and start < u1 + self.min_gap_s:
                return False
        return True

    def reserve(self, source_id: str, start: float, end: float) -> bool:
        if not self.is_available(source_id, start, end):
            return False
        self.used.append((source_id, float(start), float(end)))
        return True

    def release_interval(self, source_id: str, start: float, end: float):
        self.used = [
            item for item in self.used
            if not (item[0] == source_id and abs(item[1] - start) < 1e-4 and abs(item[2] - end) < 1e-4)
        ]

    def reserve_clip(self, clip: dict):
        src_id = str(clip.get("source_id", "primary"))
        self.reserve(src_id, float(clip["src_start"]), float(clip["src_end"]))
        for sub in clip.get("composite_sources") or []:
            self.reserve(str(sub.get("source_id", src_id)), float(sub["src_start"]), float(sub["src_end"]))

    def clone(self) -> "ShotLedger":
        out = ShotLedger(self.min_gap_s)
        out.used = list(self.used)
        return out


def _classify_shot_lighting_mood(shot: dict) -> tuple[str, float]:
    """Classify shot lighting mood & warmth from precomputed pixel metrics or metadata tags."""
    if shot.get("lighting_mood") and shot.get("warmth") is not None:
        return str(shot["lighting_mood"]), float(shot["warmth"])
    tags = set(shot.get("tags") or [])
    luma = float(shot.get("luma", 0.5))
    if "dark" in tags or luma < 0.28:
        return "night_shadow", -0.18 if "cool" in tags else -0.05
    if "warm" in tags:
        return "golden_warm", 0.32
    if "cool" in tags:
        return "twilight_cool", -0.30
    if "bright" in tags or luma >= 0.66:
        return "daylight_bright", 0.12
    return "neutral_balanced", 0.0


def enrich_shots_focus_and_lighting(shots_data: dict, shots_base_dir: Path | None = None) -> dict:
    """Attach real thumbnail-derived Eye-Trace `(focus_x, focus_y)` and scene `lighting_mood`/`warmth`
    when thumbnail JPEGs exist on disk (takes ~1-2ms per shot), gracefully falling back to metadata tags."""
    raw = shots_data.get("shots") or []
    for s in raw:
        if s.get("focus_x") is not None and s.get("lighting_mood"):
            continue
        thumb = s.get("thumb")
        used_img = False
        if shots_base_dir and thumb:
            tp = (shots_base_dir / str(thumb)).resolve()
            if tp.is_relative_to(shots_base_dir.resolve()) and tp.is_file():
                try:
                    with Image.open(tp) as im:
                        arr = np.asarray(im.convert("RGB"), dtype=np.uint8)
                    info = optical_flow.estimate_visual_focus_and_lighting(arr)
                    s["focus_x"] = info["focus_x"]
                    s["focus_y"] = info["focus_y"]
                    s["warmth"] = info["warmth"]
                    s["lighting_mood"] = info["lighting_mood"]
                    used_img = True
                except OSError:
                    pass
        if not used_img:
            mood, wrm = _classify_shot_lighting_mood(s)
            s.setdefault("focus_x", 0.5)
            s.setdefault("focus_y", 0.48)
            s.setdefault("warmth", wrm)
            s.setdefault("lighting_mood", mood)
    return shots_data


def _normalize_shots(shots_data: dict, source_id: str = "primary") -> list[dict]:
    """Return usable authorized shots (never excluded shots!) with normalized lighting & eye-trace fields."""
    raw = shots_data.get("shots") or []
    out = []
    query = shots_data.get("query") or {}
    included = {m["shot"] for m in shots_data.get("matches", []) if m.get("review_state") != "needs_review"}
    pending = {m["shot"] for m in shots_data.get("review_queue", [])}
    for s in raw:
        hr = s.get("human_review") or {}
        if (s.get("review_decision") in {"exclude", "review"} or hr.get("decision") in {"exclude", "review"}
                or s.get("shot") in pending or (query.get("active") and s.get("shot") not in included)):
            continue
        start = float(s["start"])
        end = float(s["end"])
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
            continue
        if any(start < b and end > a for a, b in shots_data.get("excluded_ranges", [])):
            continue
        if shots_data.get("allowed_ranges") and not any(
                start >= a and (b is None or end <= b) for a, b in shots_data["allowed_ranges"]):
            continue
        dur = end - start
        if dur < 0.25:
            continue
        item = dict(s)
        item["source_id"] = str(s.get("source_id", source_id))
        item["start"] = start
        item["end"] = end
        item["duration"] = dur
        item["tags"] = list(s.get("tags") or [])
        item["review_decision"] = s.get("review_decision") or hr.get("decision", "")
        rejected = set(hr.get("rejected_labels") or [])
        item["labels"] = list(dict.fromkeys(x for x in
            [*(s.get("labels") or []), *(hr.get("confirmed_labels") or [])] if x not in rejected))
        item["motion"] = float(s.get("motion", 0.02))
        item["motion12"] = item["motion"] * float(shots_data.get("sample_fps", 12)) / 12.
        item["luma"] = float(s.get("luma", 0.5))
        item["saturation"] = float(s.get("saturation", 0.2))
        mood, wrm = _classify_shot_lighting_mood(item)
        item["lighting_mood"] = mood
        item["warmth"] = round(float(item.get("warmth", wrm)), 3)
        item["focus_x"] = round(float(item.get("focus_x", 0.5)), 3)
        item["focus_y"] = round(float(item.get("focus_y", 0.48)), 3)
        out.append(item)
    return out


def choose_audition_window(music_data: dict, duration: float = 15.0) -> tuple[float, float]:
    """Select the richest 15-second musical audition window (contrasting hits, strong beats & breathing phrasing)."""
    m_start = float(music_data.get("start", 0.0))
    m_end = float(music_data.get("end", m_start + duration))
    span = max(0.0, m_end - m_start)
    if span <= duration + 0.05:
        return round(m_start, 3), round(m_end, 3)

    hits = music_data.get("hits") or []
    sugs = music_data.get("cut_suggestions") or []
    hit_times = [float(h["time"]) for h in hits]
    hit_str = [float(h.get("strength", 0.5)) for h in hits]
    cut_times = [float(c["time"]) for c in sugs if c.get("action") == "cut"]
    hold_spans = [(float(c["time"]), float(c.get("end_time") or c["time"])) for c in sugs if c.get("action") == "hold"]

    best_score = -1.0
    best_t0 = m_start
    step = 0.5
    cur = m_start
    while cur + duration <= m_end + 1e-6:
        t1 = cur + duration
        i0 = bisect_left(hit_times, cur)
        i1 = bisect_right(hit_times, t1)
        n_hits = i1 - i0
        str_sum = sum(hit_str[i0:i1])
        c0 = bisect_left(cut_times, cur)
        c1 = bisect_right(cut_times, t1)
        n_cuts = c1 - c0
        # Reward contrast: strong beats + at least one short breath/hold + moderate density (avoid dead silence).
        has_hold = any(h1 > cur and h0 < t1 and (min(h1, t1) - max(h0, cur)) >= 1.0 for h0, h1 in hold_spans)
        # Penalize extreme intro silence
        density_score = min(1.0, n_cuts / 14.0) * 2.2 + min(1.0, str_sum / 10.0) * 1.8
        contrast_bonus = 0.75 if has_hold else 0.0
        # Slight preference for energetic mid/chorus sections rather than 0.0s fade-in
        pos_bonus = 0.25 if (cur - m_start) >= min(15.0, span * 0.15) else 0.0
        score = density_score + contrast_bonus + pos_bonus + (0.02 * min(n_hits, 45))
        if score > best_score:
            best_score = score
            best_t0 = cur
        cur += step
    return round(best_t0, 3), round(min(m_end, best_t0 + duration), 3)


def _compute_energy_arc(music_data: dict, win_start: float, win_end: float) -> list[tuple[float, float, float, str]]:
    """Compute relative macro musical energy arc across [win_start, win_end] in 1.5s buckets.

    Returns list of `(t0, t1, energy_0_to_1, band)` where band is `'quiet'`, `'build'`, or `'climax'`.
    """
    hits = music_data.get("hits") or []
    sugs = music_data.get("cut_suggestions") or []
    bucket_s = 1.5
    buckets = []
    cur = win_start
    raw_vals = []
    while cur < win_end - 1e-4:
        nxt = min(win_end, cur + bucket_s)
        span = max(0.25, nxt - cur)
        h_sum = sum(float(h.get("strength", 0.5)) for h in hits if cur <= float(h["time"]) < nxt)
        c_sum = sum(float(c.get("strength", 0.7)) for c in sugs if c.get("action") == "cut" and cur <= float(c["time"]) < nxt)
        val = (h_sum + 0.8 * c_sum) / span
        raw_vals.append(val)
        buckets.append((cur, nxt, val))
        cur = nxt

    if not raw_vals:
        return [(win_start, win_end, 0.5, "build")]
    mx = max(raw_vals)
    mn = min(raw_vals)
    rng = max(0.35, mx - mn)
    out = []
    for t0, t1, v in buckets:
        norm = max(0.0, min(1.0, (v - mn) / rng)) if mx > 0.05 else 0.25
        if norm >= 0.68:
            band = "climax"
        elif norm >= 0.34:
            band = "build"
        else:
            band = "quiet"
        out.append((t0, t1, round(norm, 3), band))
    return out


def _energy_at(arc: list[tuple[float, float, float, str]], t: float) -> tuple[float, str]:
    for t0, t1, val, band in arc:
        if t0 - 1e-4 <= t <= t1 + 1e-4:
            return val, band
    return (arc[-1][2], arc[-1][3]) if arc else (0.5, "build")


def _narrative_act_for_pos(pos_frac: float, energy_band: str) -> str:
    """Assign Kishotenketsu 4-Act narrative phase (`ki` 起 / `sho` 承 / `ten` 転 / `ketsu` 結)."""
    if pos_frac < 0.22:
        return "ki"
    if pos_frac >= 0.82:
        return "ketsu"
    if pos_frac >= 0.56 or (energy_band == "climax" and pos_frac >= 0.45):
        return "ten"
    return "sho"


def _keep_windows(ranges, start, fps, total):
    """Quantize song seconds once. Cut boundaries at either end are legal."""
    if ranges is None:
        return []
    if not isinstance(ranges, list):
        raise ValueError("keep_ranges must be a JSON array")
    result = []
    for item in ranges:
        if not isinstance(item, dict) or set(item) - {"start", "end", "reason", "shot"}:
            raise ValueError("Expected start, end, optional reason and optional shot")
        a, b = item.get("start"), item.get("end")
        reason = item.get("reason", "")
        if (not all(type(v) in (int, float) and 0 <= v <= start + (total + .5) / fps
                    for v in (a, b)) or not isinstance(reason, str)):
            raise ValueError("Expected finite song seconds in the edit window and a text reason")
        lo, hi = (round((v - start) * fps) for v in (a, b))
        if not 0 <= lo < hi <= total:
            raise ValueError("Keep range must cover at least one frame inside the edit window")
        # Store the snapped seconds. A subsequent revision may start on a different frame.
        snapped = {"start": start + lo / fps, "end": start + hi / fps, "reason": reason.strip()}
        if "shot" in item:
            if type(item["shot"]) is not int or item["shot"] < 0:
                raise ValueError("shot must be a nonnegative integer from the shot analysis")
            snapped["shot"] = item["shot"]
        result.append((lo, hi, snapped))
    return result


def _extract_cut_grid(music_data: dict, win_start: float, win_end: float, plan_id: str, fps: float,
                      keep_ranges=None) -> list[dict]:
    """Convert real music analysis hits/suggestions/holds into exact frame-aligned edit segments
    with Kishotenketsu ASL pacing acceleration and Pre-Climax Breath Hold before drops (v1.5.1)."""
    prof = PLAN_PROFILES[plan_id]
    if not (0 < fps <= 240 and 0 <= win_start < win_end and math.isfinite(win_end)):
        raise ValueError("Require a finite increasing range and 0 < fps <= 240")
    arc = _compute_energy_arc(music_data, win_start, win_end)
    win_span = win_end - win_start
    # Only a reviewed hold can request a pre-drop pause. Loudness is not a direction.
    first_climax_t = next((float(c["end_time"]) for c in music_data.get("cut_suggestions", [])
                            if c.get("action") == "hold" and c.get("breath_before_drop")
                            and c.get("end_time") is not None
                            and win_start < float(c["end_time"]) < win_end), None)
    spans = music_data.get("emotion_spans") or []
    last_end = 0.0
    for span in spans:
        start, end = float(span["start"]), float(span["end"])
        if not (last_end <= start < end and math.isfinite(end) and
                span.get("role") in ("setup", "release", "reaction")):
            raise ValueError("Use sorted non-overlapping emotion_spans with setup, release or reaction")
        last_end = end
    def role_at(t):
        for span in spans:
            if float(span["start"]) <= t < float(span["end"]):
                return span["role"]
        return ""
    total_frames = max(1, int(round(win_span * fps)))
    sugs = music_data.get("cut_suggestions") or []
    hits = music_data.get("hits") or []
    pulse = music_data.get("pulse") or []

    # Gather holds inside window
    holds = []
    for c in sugs:
        if c.get("action") == "hold":
            h0 = max(win_start, float(c["time"]))
            h1 = min(win_end, float(c.get("end_time") or h0))
            if h1 - h0 >= 0.8:
                holds.append((h0, h1, bool(c.get("slowmo_candidate", False))))

    def in_hold(t_abs: float) -> bool:
        return any(h0 + 0.15 < t_abs < h1 - 0.15 for h0, h1, _ in holds)

    # Candidate cut anchors weighted by musical strength
    cands: list[tuple[float, float, str]] = []
    for c in sugs:
        if c.get("action") == "cut":
            t = float(c["time"])
            if win_start < t < win_end:
                cands.append((t, float(c.get("strength", 0.7)) + 0.35, str(c.get("reason_code", "strong_beat"))))
    for h in hits:
        t = float(h["time"])
        if win_start < t < win_end:
            st = float(h.get("strength", 0.5))
            if plan_id == "B" and st >= 0.28:
                cands.append((t, st + (0.2 if h.get("candidate") in ("kick-like", "snare-like") else 0.0), str(h.get("candidate", "onset"))))
            elif plan_id == "C" and st >= 0.42:
                cands.append((t, st, str(h.get("candidate", "onset"))))
            elif plan_id == "D" and st >= 0.79:
                cands.append((t, 0.6 * st, str(h.get("candidate", "onset"))))
            elif plan_id == "E" and st >= (0.32 if role_at(t) == "release" else 0.56):
                cands.append((t, st, str(h.get("candidate", "onset"))))
            elif plan_id == "A" and st >= 0.62:
                cands.append((t, st, str(h.get("candidate", "onset"))))
    for p in pulse:
        t = float(p["time"])
        reliable = not music_data.get("tempo_segments") or any(
            seg["start"] <= t < seg["end"] and seg.get("bpm") and seg.get("confidence", 0) >= 0.45
            for seg in music_data.get("tempo_segments", []))
        if reliable and win_start < t < win_end:
            cands.append((t, 0.28 if plan_id == "B" else 0.18, "beat_grid"))

    if plan_id == "E":
        for span in spans:
            t = float(span["start"])
            if win_start < t < win_end:
                cands.append((t, 1.6, "reviewed_" + span["role"]))
    # Deduplicate candidates within 0.09s keeping highest strength
    cands.sort(key=lambda x: x[0])
    merged: list[tuple[float, float, str]] = []
    for t, w, rc in cands:
        if merged and abs(t - merged[-1][0]) <= 0.09:
            if w > merged[-1][1]:
                merged[-1] = (t, w, rc)
        else:
            merged.append((t, w, rc))

    # Generate editable cut candidates. A loud section alone does not justify a pause.
    min_d = prof["min_clip_s"]
    max_d = prof["max_clip_s"]
    target_d = prof["target_cut_s"]
    cut_points: list[tuple[float, float, str]] = [(win_start, 1.0, "window_start")]

    cur_t = win_start
    while cur_t + min_d < win_end - 0.18:
        pos_frac = max(0.0, min(1.0, (cur_t - win_start) / win_span))
        _e_cur, band_cur = _energy_at(arc, cur_t)
        act_cur = _narrative_act_for_pos(pos_frac, band_cur)
        asl_mul = {"ki": 1.14, "sho": 0.96, "ten": 0.80, "ketsu": 1.20}.get(act_cur, 1.0)
        # Pre-drop holds are opt-in, based on a reviewed cue.
        is_pre_drop = (
            first_climax_t is not None
            and cur_t < first_climax_t
            and (first_climax_t - cur_t) <= max(1.4, target_d * 1.25)
            and (cur_t - win_start) >= 1.2
        )
        local_target = max(min_d, min(max_d, target_d * (1.22 if is_pre_drop else asl_mul)))

        if plan_id == "D":
            local_target = target_d
        elif plan_id == "E":
            # Local pacing candidates only. A labelled reaction wins over dense onsets.
            role = role_at(cur_t)
            local_target = {"release": 0.78, "reaction": 2.9, "setup": 2.0}.get(
                role, target_d if spans else {"quiet": 2.3, "build": 1.7, "climax": 1.1}[band_cur])
        lo = cur_t + min_d
        if plan_id in ("D", "E"):
            lo = max(lo, cur_t + local_target * 0.52)
            if plan_id == "E":
                edges = [float(span["start"]) for span in spans if cur_t + min_d <= float(span["start"]) < lo]
                if edges:
                    lo = min(edges)
        hi = min(win_end - min_d * 0.65, cur_t + max_d)
        if hi <= lo:
            break
        window_cands = [x for x in merged if lo <= x[0] <= hi]
        if plan_id in ("D", "E"):
            hi = min(hi, cur_t + local_target * 1.50)
            window_cands = [x for x in window_cands if x[0] <= hi and not in_hold(x[0])]
        if plan_id == "A":
            non_hold = [x for x in window_cands if not in_hold(x[0])]
            if non_hold:
                window_cands = non_hold
        if window_cands:
            best = max(
                window_cands,
                key=lambda x: x[1] - 0.34 * abs((x[0] - cur_t) - local_target) / max(0.3, local_target),
            )
            cut_points.append(best)
            cur_t = best[0]
        else:
            nxt = min(win_end, cur_t + local_target)
            if plan_id in ("D", "E") and in_hold(nxt):
                nxt = max(b for a, b, _ in holds if a < nxt < b)
            if win_end - nxt < min_d * 0.7:
                break
            cut_points.append((nxt, 0.25, "structural_hold"))
            cur_t = nxt

    # Snap timestamps to exact integer frame boundaries [0..total_frames]
    windows = _keep_windows(keep_ranges, win_start, fps, total_frames)
    frame_bounds = [0]
    beat_meta = [("window_start", 1.0)]
    min_f = max(4, int(round(min_d * fps)))
    for t_abs, strength, rc in cut_points[1:]:
        f = int(round((t_abs - win_start) * fps))
        if any(lo < f < hi for lo, hi, _ in windows):
            continue
        if f - frame_bounds[-1] >= min_f and total_frames - f >= min_f:
            frame_bounds.append(f)
            beat_meta.append((rc, round(min(1.0, strength), 3)))
    frame_bounds.append(total_frames)

    last_act = "ki"
    stages = ("ki", "sho", "ten", "ketsu")
    segs = []
    for i in range(len(frame_bounds) - 1):
        f0, f1 = frame_bounds[i], frame_bounds[i + 1]
        t0 = win_start + f0 / fps
        t1 = win_start + f1 / fps
        t_mid = 0.5 * (t0 + t1)
        rc, st = beat_meta[i]
        is_sust = any(h0 <= t_mid <= h1 and sm for h0, h1, sm in holds)
        e_lvl, e_band = _energy_at(arc, t_mid)
        pos_frac = max(0.0, min(1.0, (t_mid - win_start) / win_span))
        act = _narrative_act_for_pos(pos_frac, e_band)
        act = stages[max(stages.index(last_act), stages.index(act))]
        last_act = act
        breath = bool(first_climax_t is not None and t0 < first_climax_t <= t1 + 0.35 and act != "ten")
        segs.append({
            "index": i + 1,
            "out_frame_start": f0,
            "out_frame_end": f1,
            "frames": f1 - f0,
            "out_start": round(t0, 5),
            "out_end": round(t1, 5),
            "duration": round((f1 - f0) / fps, 5),
            "beat_reason": rc,
            "beat_strength": st,
            "sustained_hint": is_sust,
            "energy_level": e_lvl,
            "energy_band": e_band,
            "emotion_role": role_at(t_mid),
            "narrative_act": act,
            "breath_before_drop": breath,
        })
        protected = [r for lo, hi, r in windows if f0 < hi and f1 > lo]
        if protected:
            segs[-1]["keep_ranges"] = protected
    return segs


def _score_shot_for_segment(shot: dict, seg: dict, plan_id: str, prev_shot: dict | None) -> float:
    """Rank candidate shots for a specific timeline slot according to plan aesthetics and continuity."""
    prof = PLAN_PROFILES[plan_id]
    dur_need = seg["duration"]
    avail = shot["duration"]
    score = 0.0

    # 1. Source duration margin (avoid starved shots that would force stuttery slow-mo)
    if avail >= dur_need * 1.45:
        score += 1.4
    elif avail >= dur_need * 1.05:
        score += 1.0
    else:
        score -= 2.5 * (1.0 - avail / max(0.05, dur_need))

    # 2. Plan-specific motion & composition preferences
    tags = set(shot["tags"])
    if plan_id == "A":
        if tags & {"still", "gentle"}:
            score += 1.15
        if seg["sustained_hint"] and avail >= dur_need * 1.1:
            score += 0.65
    elif plan_id == "B":
        if "dynamic" in tags and seg["beat_strength"] >= 0.65:
            score += 1.45
        elif "gentle" in tags:
            score += 0.75
        if avail >= dur_need * 1.65:
            score += 0.55  # headroom for clean quintic speed ramps
    elif plan_id == "D":
        score += 1.3 * bool(tags & {"still", "gentle"}) + 0.5 * ("simple" in tags)
        if prev_shot:
            common = set(shot.get("labels") or []) & set(prev_shot.get("labels") or [])
            score += 1.0 * any(x.startswith("motif:") for x in common)
    elif plan_id == "E":
        role = seg.get("emotion_role")
        labels_here = set(shot.get("labels") or [])
        active = role == "release" or (not role and seg.get("energy_band") == "climax")
        score += 1.4 * bool(tags & ({"dynamic"} if active else {"gentle", "still"}))
        if role and "role:" + role in labels_here:
            score += 2.0
    else:  # Plan C typography & visual design
        if "simple" in tags:
            score += 1.15
        if tags & {"midtone", "dark"}:
            score += 0.65  # high contrast headroom for luminous typography
        if tags & {"gentle", "still"}:
            score += 0.55

    # 3. Human labels / bookmarks bonus
    if shot.get("labels"):
        score += 0.45
    if shot.get("review_decision") == "keep":
        score += 0.8

    # 4. Visual continuity, Eye-Trace gaze proximity & lighting-mood arc relative to previous shot (v1.5.1)
    act = str(seg.get("narrative_act", "sho"))
    # Only explicit labels describe shot scale or movement. "medium" is a duration tag.
    labels = set(shot.get("labels") or [])
    scale = {"ki": "wide", "sho": "medium", "ten": "close", "ketsu": "wide"}[act]
    if "scale:" + scale in labels:
        score += 0.65
    if prev_shot:
        prev_labels = set(prev_shot.get("labels") or [])
        if any(x.startswith("move:") for x in prev_labels & labels):
            score += 0.40
        if any(x.startswith("cast:") for x in prev_labels & labels):
            score += 0.35 if plan_id == "A" else 0.15
        if act != "ten" and ({"exit:left", "enter:right"} <= prev_labels | labels or
                {"exit:right", "enter:left"} <= prev_labels | labels):
            if ("exit:left" in prev_labels and "enter:right" in labels or
                    "exit:right" in prev_labels and "enter:left" in labels):
                score += 0.40
    if prev_shot is not None:
        luma_diff = abs(shot["luma"] - prev_shot["luma"])
        if plan_id in ("A", "D"):
            score += 0.55 - min(0.8, luma_diff)
        else:
            score += 0.35 if 0.10 <= luma_diff <= 0.48 else 0.0

        # Eye-Trace focal continuity: reward smooth gaze flow across cuts in ki/sho/ketsu!
        d_eye = math.hypot(
            float(shot.get("focus_x", 0.5)) - float(prev_shot.get("focus_x", 0.5)),
            float(shot.get("focus_y", 0.48)) - float(prev_shot.get("focus_y", 0.48)),
        )
        if act in ("ki", "sho", "ketsu"):
            if d_eye <= 0.22:
                score += 0.42
            elif d_eye > 0.42:
                score -= 0.30

        # Lighting mood coherence vs dramatic turning-point reveal at `ten` (転)!
        mood_cur = str(shot.get("lighting_mood", "neutral_balanced"))
        mood_prev = str(prev_shot.get("lighting_mood", "neutral_balanced"))
        if act == "ten":
            if mood_cur != mood_prev and (
                {mood_cur, mood_prev} & {"golden_warm", "daylight_bright"}
                and {mood_cur, mood_prev} & {"twilight_cool", "night_shadow"}
            ):
                score += 0.40
        else:
            if mood_cur == mood_prev:
                score += 0.30

        # Avoid back-to-back near-identical timestamps in source film
        if shot["source_id"] == prev_shot["source_id"] and abs(shot["start"] - prev_shot["start"]) < 2.0:
            score -= 0.75

    return score


def _plan_speed_ramp(seg: dict, shot: dict, plan_id: str, fps: float, idx: int) -> dict:
    """Design a true 1.00x-anchored quintic speed ramp strictly bounded by real available source frames."""
    prof = PLAN_PROFILES[plan_id]
    out_f = seg["frames"]
    # Trim 2 safety frames from shot edges to avoid source cut flash leaks!
    safe_margin_s = min(0.08, shot["duration"] * 0.12)
    usable_s = max(0., shot["duration"] - 2 * safe_margin_s)
    avail_f = max(1, int(math.floor(usable_s * fps)))

    # Default constant 1.00x when insufficient extra real frames, near-static motion, or low-energy segment
    if (
        avail_f <= out_f
        or out_f < 10
        or "still" in shot.get("tags", [])
        or float(shot.get("motion12", shot.get("motion", 0.02))) < 0.0025
        or seg.get("keep_ranges")
        or seg.get("breath_before_drop")
    ):
        take_f = min(avail_f, out_f)
        return {"mode": "constant_1x", "peak": 1.0, "take_frames": take_f, "safe_offset_s": round(safe_margin_s, 4)}

    want_ramp = False
    mode = "constant_1x"
    peak = 1.0
    if plan_id == "B":
        if seg["beat_strength"] >= 0.55 or (idx % 2 == 1):
            want_ramp = True
            mode = "fast_in" if idx % 3 != 2 else "fast_out"
            peak = 1.55 if seg["beat_strength"] >= 0.75 else 1.38
    elif plan_id == "C":
        if idx % 3 == 0 and seg["beat_strength"] >= 0.45:
            want_ramp = True
            mode = "impact_breath" if out_f >= 24 else "fast_in"
            peak = 1.35
    elif plan_id == "A":
        if idx % 5 == 0 and seg["beat_strength"] >= 0.65 and not seg["sustained_hint"]:
            want_ramp = True
            mode = "fast_in"
            peak = 1.24

    if not want_ramp:
        take_f = min(avail_f, out_f)
        return {"mode": "constant_1x", "peak": 1.0, "take_frames": take_f, "safe_offset_s": round(safe_margin_s, 4)}

    # Sum the actual N-1 velocity samples used by the renderer.
    budget = effects.ramp_budget(out_f, mode, peak)
    desired_take = out_f + math.ceil(budget)
    if desired_take > avail_f:
        # Round down so the nominal peak never promises more than the actual handle.
        peak = 1. + math.floor(100 * (avail_f - out_f) / effects.ramp_budget(out_f, mode, 2.)) / 100
        desired_take = avail_f

    return {
        "mode": mode,
        "peak": round(peak, 2),
        "take_frames": max(out_f, min(avail_f, desired_take)),
        "safe_offset_s": round(safe_margin_s, 4),
    }


def _plan_transition(prev_clip: dict, cur_clip: dict, plan_id: str, idx: int) -> dict:
    """Choose from 11 optical/action-match transitions based on Kishotenketsu act boundaries,
    lighting mood temperature, macro energy band, and beat strength (v1.5.1)."""
    if prev_clip.get("keep_ranges") or cur_clip.get("keep_ranges"):
        return {"type": "hard_cut", "frames": 0, "direction": "none", "reason": "protected_action"}
    if plan_id in ("D", "E"):
        return {"type": "hard_cut", "frames": 0, "direction": "none",
                "reason": "motif_continuity" if plan_id == "D" else "action_and_response"}
    if prev_clip["frames"] < 10 or cur_clip["frames"] < 10:
        return {"type": "hard_cut", "frames": 0, "direction": "none", "reason": "short_clip_clean_cut"}

    luma_jump = abs(cur_clip["luma"] - prev_clip["luma"])
    high_motion = (prev_clip["motion"] >= 0.018 or cur_clip["motion"] >= 0.018)
    strong_beat = cur_clip["beat_strength"] >= 0.62
    peak_beat = cur_clip["beat_strength"] >= 0.76
    e_band = str(cur_clip.get("energy_band", "build"))
    prev_act = str(prev_clip.get("narrative_act", "sho"))
    cur_act = str(cur_clip.get("narrative_act", "sho"))
    act_boundary = (prev_act != cur_act)
    mood = str(cur_clip.get("lighting_mood", "neutral_balanced"))
    light_temp = "cool" if mood in ("twilight_cool", "night_shadow") else "warm"

    if plan_id == "A":
        if act_boundary and cur_act in ("sho", "ketsu"):
            return {"type": "light_leak_wipe", "frames": 8, "direction": light_temp, "reason": f"act_{prev_act}_to_{cur_act}_light_leak"}
        if cur_act == "ten" and (strong_beat or luma_jump >= 0.16):
            return {"type": "anamorphic_flare", "frames": 7, "direction": light_temp, "reason": "climax_anamorphic_flare"}
        if luma_jump >= 0.25:
            return {"type": "optical_bloom", "frames": 8, "direction": "none", "reason": "luma_contrast_bloom"}
        if e_band == "climax" and peak_beat and idx % 4 == 0:
            return {"type": "match_flash", "frames": 5, "direction": "none", "reason": "climax_emotional_flash"}
        if idx % 3 == 0:
            return {"type": "luma_dissolve", "frames": 8, "direction": "none", "reason": "emotional_continuity"}
        return {"type": "hard_cut", "frames": 0, "direction": "none", "reason": "clean_narrative_cut"}

    if plan_id == "B":
        # Pro AMV Flow-Motion + damped RGB impact shake + anamorphic flare on climax/turning-point hits!
        if (e_band == "climax" or cur_act == "ten") and (strong_beat or high_motion):
            pick = idx % 4
            if pick == 0:
                return {"type": "impact_shake_rgb", "frames": 6, "direction": "none", "reason": "beat_impact_shake_rgb"}
            if pick == 1:
                return {"type": "whip_pan", "frames": 6, "direction": "auto", "reason": "optical_flow_whip_pan"}
            if pick == 2:
                return {"type": "zoom_blur", "frames": 6, "direction": "in", "reason": "radial_zoom_blur_impact"}
            return {"type": "anamorphic_flare", "frames": 6, "direction": light_temp, "reason": "climax_anamorphic_flare"}
        if strong_beat and high_motion:
            return {"type": "zoom_blur", "frames": 6, "direction": "in", "reason": "action_radial_zoom"}
        if (high_motion or strong_beat) and idx % 2 == 0:
            return {"type": "whip_pan", "frames": 6, "direction": "auto", "reason": "directional_whip_flow"}
        if idx % 3 == 1:
            return {"type": "scale_flow", "frames": 6, "direction": "in", "reason": "action_match_scale_flow"}
        return {"type": "hard_cut", "frames": 0, "direction": "none", "reason": "impact_hard_cut"}

    # Plan C: visual geometry, film light leaks, anamorphic flares & kinetic flow transitions
    if act_boundary and cur_act in ("sho", "ketsu"):
        return {"type": "light_leak_wipe", "frames": 8, "direction": light_temp, "reason": "act_boundary_light_leak"}
    if luma_jump >= 0.22:
        return {"type": "anamorphic_flare", "frames": 7, "direction": light_temp, "reason": "palette_anamorphic_flare"}
    if e_band == "climax" and strong_beat:
        if idx % 2 == 0:
            return {"type": "zoom_blur", "frames": 6, "direction": "in", "reason": "climax_design_zoom_blur"}
        return {"type": "whip_pan", "frames": 6, "direction": "auto", "reason": "climax_design_whip_pan"}
    if idx % 2 == 0:
        direction = ("diag", "auto", "up")[idx % 3]
        return {"type": "motion_push", "frames": 7, "direction": direction, "reason": "geometric_wipe_flow"}
    if strong_beat:
        return {"type": "scale_flow", "frames": 6, "direction": "in", "reason": "kinetic_scale_bridge"}
    return {"type": "hard_cut", "frames": 0, "direction": "none", "reason": "clean_beat_cut"}


def _plan_audio_bridge(prev_clip: dict | None, cur_clip: dict, idx: int) -> dict:
    """Plan cinematic J-Cut (audio leads picture) / L-Cut (audio lingers over next picture) audio bridges."""
    if prev_clip is None:
        return {"type": "none", "offset_s": 0.0, "reason": "opening_clip"}
    prev_act = str(prev_clip.get("narrative_act", "sho"))
    cur_act = str(cur_clip.get("narrative_act", "sho"))
    dur = float(cur_clip.get("out_end", 0.0)) - float(cur_clip.get("out_start", 0.0))
    if prev_act != cur_act and cur_act in ("sho", "ten") and dur >= 0.75:
        return {"type": "j_cut", "offset_s": -0.38, "reason": f"pre_entry_audio_{prev_act}_to_{cur_act}"}
    if prev_act == "ten" and cur_act == "ketsu" and dur >= 0.85:
        return {"type": "l_cut", "offset_s": 0.42, "reason": "climax_afterglow_linger"}
    if cur_clip.get("breath_before_drop") and dur >= 0.85:
        return {"type": "j_cut", "offset_s": -0.30, "reason": "breath_before_drop_anticipation"}
    return {"type": "none", "offset_s": 0.0, "reason": "direct_cut"}


def _plan_lighting_fx(cur_clip: dict, plan_id: str) -> dict:
    """Plan opt-in non-destructive Halation Glow & subtle vignette parameters matched to act & lighting mood."""
    act = str(cur_clip.get("narrative_act", "sho"))
    mood = str(cur_clip.get("lighting_mood", "neutral_balanced"))
    base_hal = {"ki": 0.14, "sho": 0.18, "ten": 0.28, "ketsu": 0.22}.get(act, 0.16)
    if plan_id == "B":
        base_hal *= 0.85
    base_vig = {"ki": 0.08, "sho": 0.09, "ten": 0.13, "ketsu": 0.10}.get(act, 0.08)
    warmth = 0.35 if mood == "golden_warm" else (-0.35 if mood == "twilight_cool" else (0.12 if mood == "daylight_bright" else -0.10))
    return {"halation": round(base_hal, 3), "vignette": round(base_vig, 3), "warmth": round(warmth, 3)}


def _pick_unique_shot(shots: list[dict], seg: dict, plan_id: str, prev_shot: dict | None,
                      ledger: ShotLedger) -> tuple[dict, bool]:
    """Select the best unused shot from `shots`; strictly prevents duplicate reuse when alternatives exist."""
    def rank(cand):
        safe = cand["duration"] - 2 * min(0.08, cand["duration"] * .12)
        return (safe + 1e-5 >= seg["duration"], _score_shot_for_segment(cand, seg, plan_id, prev_shot))
    unused = [s for s in shots if ledger.is_available(s["source_id"], s["start"], s["end"])]
    if unused:
        return max(unused, key=rank), False
    # If pool is exhausted, try slicing a non-overlapping sub-interval inside a long shot!
    need = seg["duration"] + 0.16
    for cand in sorted(shots, key=lambda s: -s["duration"]):
        if cand["duration"] < need * 2.1:
            continue
        # Test 4 offsets inside long shot
        for frac in (0.52, 0.25, 0.72, 0.10):
            s0 = cand["start"] + frac * (cand["duration"] - need)
            s1 = s0 + need
            if s1 <= cand["end"] and ledger.is_available(cand["source_id"], s0, s1):
                sub = dict(cand)
                sub["start"] = round(s0, 5)
                sub["end"] = round(s1, 5)
                sub["duration"] = round(s1 - s0, 5)
                return sub, False
    # Truly exhausted authorized pool — flag explicitly (never silently hide reuse!)
    return max(shots, key=rank), True


def build_plan_timeline(plan_id: str, music_data: dict, shots_data: dict,
                        win_start: float, win_end: float, fps: float = 24.0,
                        seed_ledger: ShotLedger | None = None,
                        story_plan_override: str | None = None,
                        rhythm_plan_override: str | None = None,
                        subtitle_plan_override: str | None = None,
                        lang: str = "zh", keep_ranges: list[dict] | None = None) -> dict:
    """Build one complete deterministic timeline dict ready for rendering, exchange export, and revision."""
    story_id = (story_plan_override or plan_id).upper()
    rhythm_id = (rhythm_plan_override or plan_id).upper()
    sub_id = (subtitle_plan_override or plan_id).upper()
    for pid in (story_id, rhythm_id, sub_id):
        if pid not in PLAN_PROFILES:
            raise ValueError(f"Unknown plan '{pid}'. Choose A through E.")

    shots = _normalize_shots(shots_data)
    if not shots:
        raise ValueError("No usable authorized shots available to build a timeline.")

    ledger = seed_ledger.clone() if seed_ledger is not None else ShotLedger()
    segments = _extract_cut_grid(music_data, win_start, win_end, rhythm_id, fps, keep_ranges)

    clips = []
    prev_shot = None
    reused_warning_count = 0

    reserved = {r["shot"] for seg in segments for r in seg.get("keep_ranges", []) if "shot" in r}
    general = [c for c in shots if c["shot"] not in reserved] or shots
    for idx, seg in enumerate(segments):
        pool = general
        pinned = {r["shot"] for r in seg.get("keep_ranges", []) if "shot" in r}
        if len(pinned) > 1:
            raise ValueError("Conflicting shot numbers in a single uninterrupted clip")
        if seg.get("keep_ranges"):
            # Do not silently fill an expressive pause by stretching a short shot.
            candidates = [c for c in shots if c["shot"] in pinned] if pinned else shots
            if pinned and len(candidates) != 1:
                raise ValueError("Requested shot must identify one authorized, usable shot")
            pool = [c for c in candidates if _plan_speed_ramp(seg, c, rhythm_id, fps, idx)["take_frames"] == seg["frames"]]
            if not pinned:
                pool = [c for c in pool if c["shot"] not in reserved] or pool
            if not pool:
                raise ValueError(f"Plan {plan_id}: no shot long enough for protected clip "
                                 f'{seg["out_start"]}–{seg["out_end"]}s ({seg["frames"]} frames plus margins)')
        if pinned:
            chosen = pool[0]  # A reviewed span must not silently slide to a different sub-shot.
            forced_reuse = not ledger.is_available(chosen["source_id"], chosen["start"], chosen["end"])
        else:
            chosen, forced_reuse = _pick_unique_shot(pool, seg, story_id, prev_shot, ledger)
        if forced_reuse:
            reused_warning_count += 1
        ramp = _plan_speed_ramp(seg, chosen, rhythm_id, fps, idx)
        src_start = round(chosen["start"] + ramp["safe_offset_s"], 5)
        take_s = ramp["take_frames"] / fps
        src_end = round(min(chosen["end"], src_start + take_s), 5)
        actual_take_f = max(1, int(round((src_end - src_start) * fps)))
        ledger.reserve(chosen["source_id"], src_start, src_end)

        # Optional split-screen / geometric mask composite on accent beats!
        composite = {"type": "single", "params": {}}
        comp_sources = []
        want_comp = (
            (rhythm_id == "B" and seg["frames"] >= 16 and idx > 0 and idx % 4 == 2) or
            (story_id == "C" and seg["frames"] >= 18 and idx > 0 and idx % 3 == 1) or
            (story_id == "A" and seg["frames"] >= 28 and idx > 0 and idx % 6 == 3)
        )
        if want_comp and not seg.get("keep_ranges") and len(general) >= 3:
            comp_modes_by_plan = {
                "A": ("mask_circle", "split_2h"),
                "B": ("split_2v", "mask_diag", "split_3v"),
                "C": ("mask_diag", "split_2h", "mask_circle", "split_2v"),
            }
            modes = comp_modes_by_plan.get(story_id, comp_modes_by_plan["B"])
            cmode = modes[idx % len(modes)]
            extra_needed = 2 if cmode == "split_3v" else (1 if cmode in ("split_2h", "split_2v", "mask_diag") else 0)
            # Only spend extra shots on split-screen if unused pool still covers all remaining primary cuts!
            unused_pool = sum(1 for s in general if ledger.is_available(s["source_id"], s["start"], s["end"]))
            remaining_primary = len(segments) - idx - 1
            if extra_needed > 0 and unused_pool < remaining_primary + extra_needed:
                # Fall back cleanly to single-source geometric mask (mask_circle / mask_letterbox) so zero shot starvation!
                cmode = "mask_circle" if idx % 2 == 0 else "mask_letterbox"
                extra_needed = 0
            extras = []
            ok_extras = True
            temp_ledger = ledger.clone()
            for _ in range(extra_needed):
                ex_shot, ex_reuse = _pick_unique_shot(general, seg, story_id, chosen, temp_ledger)
                if ex_reuse:
                    ok_extras = False
                    break
                es0 = round(ex_shot["start"] + min(0.06, ex_shot["duration"] * 0.1), 5)
                es1 = round(min(ex_shot["end"], es0 + seg["duration"]), 5)
                if es1 - es0 < 0.25:
                    ok_extras = False
                    break
                temp_ledger.reserve(ex_shot["source_id"], es0, es1)
                extras.append({
                    "shot": ex_shot["shot"],
                    "source_id": ex_shot["source_id"],
                    "src_start": es0,
                    "src_end": es1,
                    "take_frames": max(1, int(round((es1 - es0) * fps))),
                })
            if ok_extras and (extra_needed == 0 or len(extras) == extra_needed):
                ledger = temp_ledger
                composite = {"type": cmode, "params": {"divider_px": 4, "animate": True}}
                comp_sources = extras

        clip = {
            "clip_id": f"{plan_id}-{idx + 1:04d}",
            "index": idx + 1,
            "shot": chosen["shot"],
            "source_id": chosen["source_id"],
            "out_frame_start": seg["out_frame_start"],
            "out_frame_end": seg["out_frame_end"],
            "frames": seg["frames"],
            "out_start": seg["out_start"],
            "out_end": seg["out_end"],
            "src_start": src_start,
            "src_end": src_end,
            "take_frames": actual_take_f,
            "beat_reason": seg["beat_reason"],
            "beat_strength": seg["beat_strength"],
            "energy_level": seg.get("energy_level", 0.5),
            "energy_band": seg.get("energy_band", "build"),
            "emotion_role": seg.get("emotion_role", ""),
            "narrative_act": seg.get("narrative_act", "sho"),
            "breath_before_drop": bool(seg.get("breath_before_drop", False)),
            "lighting_mood": chosen.get("lighting_mood", "neutral_balanced"),
            "focus_xy": [chosen.get("focus_x", 0.5), chosen.get("focus_y", 0.48)],
            "speed_ramp": {
                "mode": ramp["mode"],
                "peak": ramp["peak"],
                "cadence": "preserve",
            },
            "composite": composite,
            "composite_sources": comp_sources,
            "transition_in": {"type": "hard_cut", "frames": 0, "direction": "none", "reason": "clip_start"},
            "audio_bridge": {"type": "none", "offset_s": 0.0, "reason": "opening_clip"},
            "lighting_fx": {},
            "tags": chosen["tags"],
            "labels": chosen["labels"],
            "motion": chosen["motion"],
            "luma": chosen["luma"],
            "forced_reuse": forced_reuse,
            "source_shortfall": max(0, seg["frames"] - actual_take_f),
        }
        if seg.get("keep_ranges"):
            if actual_take_f != seg["frames"]:
                raise ValueError("Insufficient source frames for protected clip")
            clip["keep_ranges"] = seg["keep_ranges"]
        clip["lighting_fx"] = _plan_lighting_fx(clip, story_id)
        if clips:
            clip["transition_in"] = _plan_transition(clips[-1], clip, rhythm_id, idx)
            clip["audio_bridge"] = _plan_audio_bridge(clips[-1], clip, idx)
            left = clips[-1]["speed_ramp"]
            right = clip["speed_ramp"]
            if left["mode"] == "fast_out" and right["mode"] == "fast_in":
                left["peak"] = right["peak"] = min(left["peak"], right["peak"])
        clips.append(clip)
        prev_shot = chosen

    # Verify exact frame continuity and deduplication status
    dedup_ok = (reused_warning_count == 0)
    total_frames = sum(c["frames"] for c in clips)
    prof = PLAN_PROFILES[plan_id]
    k_lang = ("en", "ja", "zh").index(lang if lang in ("en", "ja", "zh") else "zh")
    lang_key = ("en", "ja", "zh")[k_lang]

    return {
        "schema": 1,
        "version": "1.6.0",
        "plan_id": plan_id,
        "name": prof["name"][lang_key],
        "summary": prof["summary"][lang_key],
        "story_plan": story_id,
        "rhythm_plan": rhythm_id,
        "subtitle_plan": sub_id,
        "subtitle_style": PLAN_PROFILES[sub_id]["subtitle_style"],
        "fps": fps,
        "window_start": round(win_start, 5),
        "window_end": round(win_end, 5),
        "duration": round(total_frames / fps, 5),
        "total_frames": total_frames,
        "clip_count": len(clips),
        "dedup_verified": dedup_ok,
        "forced_reuse_count": reused_warning_count,
        "clips": clips,
    }


def build_five_timelines(music_data, shots_data, win_start=None, win_end=None, fps=24.0, lang="zh"):
    """Offer all five creative directions over a shared window. Legacy three-plan API stays available."""
    if win_start is None or win_end is None:
        win_start, win_end = choose_audition_window(music_data, duration=15.0)
    return {pid: build_plan_timeline(pid, music_data, shots_data, win_start, win_end, fps=fps, lang=lang)
            for pid in PLAN_PROFILES}


def build_three_timelines(music_data: dict, shots_data: dict,
                          win_start: float | None = None, win_end: float | None = None,
                          fps: float = 24.0, lang: str = "zh") -> dict[str, dict]:
    """Auto-generate Plans A, B, and C over the same music window for apples-to-apples 15s comparison."""
    if win_start is None or win_end is None:
        win_start, win_end = choose_audition_window(music_data, duration=15.0)
    plans = {}
    for pid in ("A", "B", "C"):
        plans[pid] = build_plan_timeline(pid, music_data, shots_data, win_start, win_end, fps=fps, lang=lang)
    return plans


def clip_signature(clip: dict) -> str:
    """Stable content hash of a clip's standalone visual recipe (decoupled from seam transition_in so
    partial revisions reuse 100% of untouched boundary clips straight from cache!)."""
    payload = {
        "source_id": clip.get("source_id"),
        "src_start": float(clip["src_start"]),
        "src_end": float(clip["src_end"]),
        "frames": int(clip["frames"]),
        "take_frames": int(clip["take_frames"]),
        "speed_ramp": clip.get("speed_ramp"),
        "composite": clip.get("composite"),
        "composite_sources": clip.get("composite_sources"),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def parse_remix_directive(text: str) -> dict:
    """Parse natural-language client hybrid-remix directives in ZH/JA/EN.

    Example:
      '保留 A 方案的剧情，使用 B 方案的卡点和 C 方案的字幕，重新制作第 30 到 45 秒'
      -> {'story_plan': 'A', 'rhythm_plan': 'B', 'subtitle_plan': 'C', 'revise_range': (30.0, 45.0)}
    """
    t = text or ""
    out: dict = {}

    def find_plan(patterns):
        for pat in patterns:
            m = re.search(pat, t, flags=re.IGNORECASE)
            if m:
                return m.group(1).upper()
        return None

    story = find_plan([
        r"(?<![a-zA-Z])([ABCDE])(?![a-zA-Z])\s*(?:方案|案|plan)?\s*(?:的)?\s*(?:剧情|叙事|故事|选镜|story|narrative|構成)",
        r"(?:剧情|叙事|故事|story|narrative)\s*(?:保留|使用|用|from|:)?\s*(?<![a-zA-Z])([ABCDE])(?![a-zA-Z])",
    ])
    rhythm = find_plan([
        r"(?<![a-zA-Z])([ABCDE])(?![a-zA-Z])\s*(?:方案|案|plan)?\s*(?:的)?\s*(?:卡点|节奏|鼓点|切点|rhythm|beat|cut|テンポ|カット)",
        r"(?:卡点|节奏|rhythm|beats?)\s*(?:保留|使用|用|from|:)?\s*(?<![a-zA-Z])([ABCDE])(?![a-zA-Z])",
    ])
    subtitle = find_plan([
        r"(?<![a-zA-Z])([ABCDE])(?![a-zA-Z])\s*(?:方案|案|plan)?\s*(?:的)?\s*(?:字幕|歌词|文字|排版|subtitle|lyric|typography|字幕演出)",
        r"(?:字幕|歌词|subtitles?|lyrics?)\s*(?:保留|使用|用|from|:)?\s*(?<![a-zA-Z])([ABCDE])(?![a-zA-Z])",
    ])
    if story:
        out["story_plan"] = story
    if rhythm:
        out["rhythm_plan"] = rhythm
    if subtitle:
        out["subtitle_plan"] = subtitle

    # Time range: "第 30 到 45 秒", "30-45s", "00:30 to 00:45", "30秒〜45秒"
    m_hms = re.search(r"(\d{1,2}):(\d{2}(?:\.\d+)?)\s*(?:-|–|—|to|到|至|〜|~)\s*(\d{1,2}):(\d{2}(?:\.\d+)?)", t, re.I)
    if m_hms:
        lo = int(m_hms.group(1)) * 60.0 + float(m_hms.group(2))
        hi = int(m_hms.group(3)) * 60.0 + float(m_hms.group(4))
        if hi > lo >= 0:
            out["revise_range"] = (lo, hi)
    else:
        m_sec = re.search(r"(?:第\s*)?(\d+(?:\.\d+)?)\s*(?:秒|s)?\s*(?:-|–|—|to|到|至|〜|~)\s*(\d+(?:\.\d+)?)\s*(?:秒|s)?", t, re.I)
        if m_sec:
            lo, hi = float(m_sec.group(1)), float(m_sec.group(2))
            if hi > lo >= 0:
                out["revise_range"] = (lo, hi)
    return out


def remix_and_revise(base_timeline: dict, music_data: dict, shots_data: dict,
                     revise_start: float, revise_end: float,
                     story_plan: str | None = None,
                     rhythm_plan: str | None = None,
                     subtitle_plan: str | None = None,
                     lang: str = "zh") -> tuple[dict, dict]:
    """Surgically revise ONLY [revise_start, revise_end] inside `base_timeline`.

    Untouched clips outside the revised range keep their exact frames, source intervals,
    transitions, and clip hashes — zero unnecessary re-processing, zero shot duplication!
    """
    fps = float(base_timeline["fps"])
    w0 = float(base_timeline["window_start"])
    w1 = float(base_timeline["window_end"])
    r0 = max(w0, float(revise_start))
    r1 = min(w1, float(revise_end))
    if r1 <= r0 + 0.1:
        raise ValueError(f"Revision range [{revise_start}, {revise_end}] does not overlap timeline [{w0}, {w1}].")

    story_id = (story_plan or base_timeline.get("story_plan") or base_timeline["plan_id"]).upper()
    rhythm_id = (rhythm_plan or base_timeline.get("rhythm_plan") or base_timeline["plan_id"]).upper()
    sub_id = (subtitle_plan or base_timeline.get("subtitle_plan") or base_timeline["plan_id"]).upper()

    rf0 = int(round((r0 - w0) * fps))
    rf1 = int(round((r1 - w0) * fps))
    if rf1 <= rf0:
        raise ValueError("Revision must contain at least one timeline frame")
    # Partition existing clips into untouched prefix, affected middle, untouched suffix.
    prefix = []
    suffix = []
    untouched_ledger = ShotLedger()
    untouched_sigs = set()

    for c in base_timeline["clips"]:
        cf0 = int(c["out_frame_start"])
        cf1 = int(c["out_frame_end"])
        if cf1 <= rf0:
            cp = copy.deepcopy(c)
            cp["revised"] = False
            prefix.append(cp)
            untouched_ledger.reserve_clip(cp)
            untouched_sigs.add(clip_signature(cp))
        elif cf0 >= rf1:
            cp = copy.deepcopy(c)
            cp["revised"] = False
            suffix.append(cp)
            untouched_ledger.reserve_clip(cp)
            untouched_sigs.add(clip_signature(cp))

    # Snap actual surgical revision boundaries to exact untouched clip boundaries
    # so untouched prefix and suffix frames remain 100% intact without ragged partial cuts!
    actual_f0 = prefix[-1]["out_frame_end"] if prefix else 0
    actual_f1 = suffix[0]["out_frame_start"] if suffix else int(base_timeline["total_frames"])
    actual_t0 = w0 + actual_f0 / fps
    actual_t1 = w0 + actual_f1 / fps

    # Rebuild ONLY [actual_t0, actual_t1] using hybrid plans & untouched ledger for deduplication!
    sub_tl = build_plan_timeline(
        plan_id=story_id,
        music_data=music_data,
        shots_data=shots_data,
        win_start=actual_t0,
        win_end=actual_t1,
        fps=fps,
        seed_ledger=untouched_ledger,
        story_plan_override=story_id,
        rhythm_plan_override=rhythm_id,
        subtitle_plan_override=sub_id,
        lang=lang,
        keep_ranges=[r for c in base_timeline["clips"] if actual_f0 <= c["out_frame_start"] < actual_f1
                     for r in c.get("keep_ranges", [])],
    )

    revised_mid = []
    for mc in sub_tl["clips"]:
        mc_copy = copy.deepcopy(mc)
        mc_copy["out_frame_start"] = actual_f0 + int(mc["out_frame_start"])
        mc_copy["out_frame_end"] = actual_f0 + int(mc["out_frame_end"])
        mc_copy["revised"] = True
        revised_mid.append(mc_copy)

    # Re-verify boundary transitions only at prefix->mid and mid->suffix seams
    if prefix and revised_mid:
        revised_mid[0]["transition_in"] = _plan_transition(prefix[-1], revised_mid[0], rhythm_id, 1)
        revised_mid[0]["audio_bridge"] = _plan_audio_bridge(prefix[-1], revised_mid[0], 1)
    if revised_mid and suffix:
        # Keep suffix[0] source clip unchanged; only update transition_in if its incoming neighbor changed
        suffix[0]["transition_in"] = _plan_transition(revised_mid[-1], suffix[0], rhythm_id, 2)
        suffix[0]["audio_bridge"] = _plan_audio_bridge(revised_mid[-1], suffix[0], 2)
        suffix[0]["boundary_updated"] = True

    combined = prefix + revised_mid + suffix
    for i, c in enumerate(combined, 1):
        c["index"] = i
        c["clip_id"] = f"R-{i:04d}"

    # Verify exact total frame preservation!
    total_f = sum(c["frames"] for c in combined)
    assert total_f == int(base_timeline["total_frames"]), (
        f"Partial revision frame mismatch: {total_f} != {base_timeline['total_frames']}"
    )

    rev_name_map = {
        "zh": f"混搭局部返修 ({story_id}剧情 + {rhythm_id}卡点 + {sub_id}字幕)",
        "ja": f"ハイブリッド部分修正 ({story_id}構成 + {rhythm_id}ビート + {sub_id}字幕)",
        "en": f"Hybrid Partial Revision ({story_id} Story + {rhythm_id} Rhythm + {sub_id} Subtitles)",
    }
    rev_sum_map = {
        "zh": f"重建 {actual_t0:.2f}s–{actual_t1:.2f}s，缓存命中和重复情况见渲染报告。",
        "ja": f"{actual_t0:.2f}s–{actual_t1:.2f}s を再編集。再利用数はレポートを参照。",
        "en": f"Rebuilt {actual_t0:.2f}s–{actual_t1:.2f}s. See render statistics for reuse.",
    }
    lang_key = lang if lang in ("en", "ja", "zh") else "zh"

    out_tl = copy.deepcopy(base_timeline)
    out_tl.update({
        "version": "1.6.0",
        "plan_id": f"MIX-{story_id}{rhythm_id}{sub_id}",
        "name": rev_name_map[lang_key],
        "summary": rev_sum_map[lang_key],
        "story_plan": story_id,
        "rhythm_plan": rhythm_id,
        "subtitle_plan": sub_id,
        "subtitle_style": base_timeline.get("subtitle_style", PLAN_PROFILES[story_id]["subtitle_style"]),
        "clip_count": len(combined),
        "dedup_verified": not any(c.get("forced_reuse") for c in combined),
        "forced_reuse_count": sum(bool(c.get("forced_reuse")) for c in combined),
        "clips": combined,
        "revision_history": list(base_timeline.get("revision_history") or []) + [{
            "requested_range": [round(r0, 4), round(r1, 4)],
            "actual_range": [round(actual_t0, 4), round(actual_t1, 4)],
            "story_plan": story_id,
            "rhythm_plan": rhythm_id,
            "subtitle_plan": sub_id,
            "subtitle_ranges": [
                {"start": round(actual_t0, 4), "end": round(actual_t1, 4), "style": PLAN_PROFILES[sub_id]["subtitle_style"]}
            ],
        }],
    })

    # Track per-range subtitle overrides so C's subtitle style applies ONLY inside the revised window!
    sub_overrides = list(base_timeline.get("subtitle_overrides") or [])
    sub_overrides.append({
        "start": round(actual_t0, 5),
        "end": round(actual_t1, 5),
        "subtitle_plan": sub_id,
        "subtitle_style": PLAN_PROFILES[sub_id]["subtitle_style"],
    })
    out_tl["subtitle_overrides"] = sub_overrides

    report = {
        "requested_range": [round(r0, 4), round(r1, 4)],
        "actual_frame_range": [actual_f0, actual_f1],
        "actual_time_range": [round(actual_t0, 4), round(actual_t1, 4)],
        "story_plan": story_id,
        "rhythm_plan": rhythm_id,
        "subtitle_plan": sub_id,
        "untouched_prefix_clips": len(prefix),
        "revised_clips": len(revised_mid),
        "untouched_suffix_clips": len(suffix),
        "total_clips": len(combined),
        "total_frames": total_f,
        "dedup_verified": out_tl["dedup_verified"],
    }
    return out_tl, report


def format_proposals_text(plans: dict[str, dict], lang: str = "zh") -> str:
    """Format human-readable plain-text proposals summary matching SKILL.md client-facing rules."""
    lines = []
    lines.append({"zh": f"剪辑方案（共 {len(plans)} 案）", "ja": f"編集企画（{len(plans)} 案）"}.get(
        lang, f"MAD Editing Treatments ({len(plans)})"))
    lines.append("=" * 56)
    for pid in PLAN_PROFILES:
        if pid not in plans:
            continue
        p = plans[pid]
        ramps = sum(1 for c in p["clips"] if c["speed_ramp"]["mode"] != "constant_1x")
        comps = sum(1 for c in p["clips"] if c["composite"]["type"] != "single")
        trans = sum(1 for c in p["clips"] if c["transition_in"]["type"] != "hard_cut")
        lines.append(f"\n[{p['name']}]  ({p['window_start']:.2f}s - {p['window_end']:.2f}s, {p['duration']:.2f}s)")
        lines.append(f"  {p['summary']}")
        lines.append(
            f"  Clips: {p['clip_count']} | Speed ramps: {ramps} | Split/Mask: {comps} | "
            f"Transitions: {trans} | Subtitle preset: {p['subtitle_style']} | Dedup OK: {p['dedup_verified']}"
        )
        for c in p["clips"]:
            for r in c.get("keep_ranges", []):
                lines.append(f'    KEEP {r["start"]:.3f}–{r["end"]:.3f}s | '
                             f'#{c["index"]:02d} {c["out_start"]:.3f}–{c["out_end"]:.3f}s | {r["reason"]}')
        for c in p["clips"][:8]:
            t_in = c["transition_in"]["type"]
            rmp = f"{c['speed_ramp']['mode']}({c['speed_ramp']['peak']}x)"
            cmp_t = c["composite"]["type"]
            lines.append(
                f"    #{c['index']:02d} {c['out_start']:6.2f}-{c['out_end']:6.2f}s | shot #{c['shot']:04d} "
                f"({c['src_start']:.2f}-{c['src_end']:.2f}s) | {rmp} | {cmp_t} | in:{t_in}"
            )
        if len(p["clips"]) > 8:
            lines.append(f"    ... ({len(p['clips']) - 8} more clips)")
    return "\n".join(lines) + "\n"
