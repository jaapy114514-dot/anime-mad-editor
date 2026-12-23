"""Unified Rational Timebase, Interval Conversion & Evidence/Override Core (v1.7.0-rc.1).

Provides exact integer/Fraction arithmetic for long timelines without cumulative rounding drift:
  - Supports 23.976 (24000/1001), 24, 25, 29.97 (30000/1001), 30, 50, 59.94 (60000/1001), 60,
    explicit VFR PTS tables, non-zero container start times, audio offsets, overlaps, gaps,
    missing source frames, and negative time validation.
  - Explicitly distinguishes `frame_reinterpret` (1:1 source frame conform) vs
    `duration_preserving` (exact rational time sampling).
  - Never silently guesses when mapping is ambiguous/invalid: emits status='unknown' + reasons.
  - Provides unified Evidence/Suggestion schema with manual lock, exclude_ranges, keep_ranges
    priority enforcement, reversible override/undo, and zero legacy cache-key pollution.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
import copy
import csv
from fractions import Fraction
import json
import math
from pathlib import Path
import sys
from typing import Any

TIMEBASE_VERSION = "1.7.0-rc.1"

KNOWN_STANDARD_RATES: dict[str, tuple[int, int]] = {
    "23.976": (24000, 1001),
    "23.98": (24000, 1001),
    "24000/1001": (24000, 1001),
    "24": (24, 1),
    "24/1": (24, 1),
    "25": (25, 1),
    "25/1": (25, 1),
    "29.97": (30000, 1001),
    "29.970": (30000, 1001),
    "30000/1001": (30000, 1001),
    "30": (30, 1),
    "30/1": (30, 1),
    "50": (50, 1),
    "50/1": (50, 1),
    "59.94": (60000, 1001),
    "59.940": (60000, 1001),
    "60000/1001": (60000, 1001),
    "60": (60, 1),
    "60/1": (60, 1),
}

MAPPING_MODES = ("frame_reinterpret", "duration_preserving")

# Keys strictly belonging to diagnostic/evidence overlays that must NEVER alter legacy clip cache keys
DIAGNOSTIC_ONLY_KEYS = frozenset({
    "evidence",
    "suggestions",
    "readability_review",
    "mix_audit",
    "action_annotations",
    "editorial_notes",
    "diagnostic_meta",
    "human_override_log",
})


def parse_rational_rate(rate: Any) -> Fraction | None:
    """Parse an exact positive rational frame rate or timebase. Returns None if invalid/non-finite."""
    if rate is None or isinstance(rate, bool):
        return None
    if isinstance(rate, Fraction):
        return rate if rate > 0 else None
    if isinstance(rate, int):
        return Fraction(rate, 1) if rate > 0 else None
    if isinstance(rate, (tuple, list)) and len(rate) == 2:
        num, den = rate
        if isinstance(num, bool) or isinstance(den, bool):
            return None
        try:
            n_i, d_i = int(num), int(den)
        except (TypeError, ValueError):
            return None
        if n_i <= 0 or d_i <= 0:
            return None
        return Fraction(n_i, d_i)
    if isinstance(rate, str):
        s = rate.strip()
        if not s:
            return None
        if s in KNOWN_STANDARD_RATES:
            n, d = KNOWN_STANDARD_RATES[s]
            return Fraction(n, d)
        if "/" in s:
            parts = s.split("/", 1)
            try:
                n_i, d_i = int(parts[0].strip()), int(parts[1].strip())
            except ValueError:
                return None
            return Fraction(n_i, d_i) if (n_i > 0 and d_i > 0) else None
        try:
            f = float(s)
        except ValueError:
            return None
        rate = f
    if isinstance(rate, float):
        if not math.isfinite(rate) or rate <= 0.0:
            return None
        # Snap common NTSC float approximations cleanly to exact broadcast rationals
        for num, den in ((24000, 1001), (30000, 1001), (60000, 1001)):
            if abs(rate - (num / den)) <= 1e-4:
                return Fraction(num, den)
        # Integer float rates
        if abs(rate - round(rate)) <= 1e-9:
            return Fraction(int(round(rate)), 1)
        return Fraction(rate).limit_denominator(1000000)
    return None


def parse_rational_time(val: Any) -> Fraction | None:
    """Parse an exact rational time in seconds (allows 0 and negative for validation)."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, Fraction):
        return val
    if isinstance(val, int):
        return Fraction(val, 1)
    if isinstance(val, (tuple, list)) and len(val) == 2:
        try:
            n, d = int(val[0]), int(val[1])
            return Fraction(n, d) if d > 0 else None
        except (TypeError, ValueError):
            return None
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return None
        try:
            return Fraction(s)
        except (ValueError, ZeroDivisionError):
            return None
    if isinstance(val, float):
        if not math.isfinite(val):
            return None
        return Fraction(str(val))
    return None


def fraction_to_dict(q: Fraction | None) -> dict | None:
    if q is None:
        return None
    return {"num": int(q.numerator), "den": int(q.denominator), "float": round(float(q), 9)}


def frame_to_time_exact(
    frame_index: int,
    fps: Any,
    *,
    container_start: Any = 0,
    pts_table: list[Any] | None = None,
    is_vfr: bool = False,
) -> dict:
    """Convert an integer frame index to an exact rational PTS (supports CFR & VFR + non-zero start)."""
    if isinstance(frame_index, bool) or not isinstance(frame_index, int):
        return {"status": "unknown", "reasons": ["non_integer_frame_index"], "pts": None}
    c_start = parse_rational_time(container_start)
    if c_start is None:
        return {"status": "unknown", "reasons": ["invalid_container_start"], "pts": None}
    if frame_index < 0:
        return {"status": "unknown", "reasons": ["negative_frame_index"], "pts": None}

    if is_vfr or pts_table is not None:
        if not pts_table:
            return {"status": "unknown", "reasons": ["vfr_missing_pts_table"], "pts": None}
        if frame_index >= len(pts_table):
            return {"status": "unknown", "reasons": ["missing_source_frame"], "pts": None}
        pt = parse_rational_time(pts_table[frame_index])
        if pt is None:
            return {"status": "unknown", "reasons": ["invalid_vfr_pts_entry"], "pts": None}
        if pt < 0:
            return {"status": "unknown", "reasons": ["negative_time"], "pts": None}
        # Validate monotonic around frame_index
        if frame_index > 0:
            prev_pt = parse_rational_time(pts_table[frame_index - 1])
            if prev_pt is None or pt <= prev_pt:
                return {"status": "unknown", "reasons": ["non_monotonic_vfr_pts"], "pts": None}
        pts = c_start + pt
        if pts < 0:
            return {"status": "unknown", "reasons": ["negative_time"], "pts": None}
        return {
            "status": "ok",
            "reasons": [],
            "mode": "vfr_pts_table",
            "frame_index": frame_index,
            "pts": pts,
            "pts_exact": fraction_to_dict(pts),
            "container_start": fraction_to_dict(c_start),
        }

    rate = parse_rational_rate(fps)
    if rate is None:
        return {"status": "unknown", "reasons": ["invalid_fps"], "pts": None}
    pts = c_start + Fraction(frame_index, 1) / rate
    if pts < 0:
        return {"status": "unknown", "reasons": ["negative_time"], "pts": None}
    return {
        "status": "ok",
        "reasons": [],
        "mode": "cfr_rational",
        "frame_index": frame_index,
        "fps_exact": {"num": int(rate.numerator), "den": int(rate.denominator)},
        "timebase_exact": {"num": int(rate.denominator), "den": int(rate.numerator)},
        "pts": pts,
        "pts_exact": fraction_to_dict(pts),
        "container_start": fraction_to_dict(c_start),
    }


def frame_interval_to_samples(
    first_frame: int,
    end_frame_excl: int,
    fps: Any,
    sample_rate: int = 48000,
    *,
    audio_offset_s: Any = 0,
    audio_offset_samples: int | None = None,
) -> dict:
    """Convert half-open output frame interval [first_frame, end_frame_excl) to exact integer audio samples."""
    if (isinstance(first_frame, bool) or isinstance(end_frame_excl, bool)
            or not isinstance(first_frame, int) or not isinstance(end_frame_excl, int)):
        return {"status": "unknown", "reasons": ["non_integer_frame_bounds"]}
    if first_frame < 0 or end_frame_excl < first_frame:
        return {"status": "unknown", "reasons": ["invalid_frame_interval"]}
    if isinstance(sample_rate, bool) or not isinstance(sample_rate, int) or sample_rate <= 0:
        return {"status": "unknown", "reasons": ["invalid_sample_rate"]}
    rate = parse_rational_rate(fps)
    if rate is None:
        return {"status": "unknown", "reasons": ["invalid_fps"]}

    if audio_offset_samples is not None:
        if isinstance(audio_offset_samples, bool) or not isinstance(audio_offset_samples, int):
            return {"status": "unknown", "reasons": ["invalid_audio_offset"]}
        off_q = Fraction(audio_offset_samples, 1)
    else:
        off_t = parse_rational_time(audio_offset_s)
        if off_t is None:
            return {"status": "unknown", "reasons": ["invalid_audio_offset"]}
        off_q = off_t * sample_rate

    s0_q = Fraction(first_frame * sample_rate, 1) / rate + off_q
    s1_q = Fraction(end_frame_excl * sample_rate, 1) / rate + off_q
    if s0_q < 0 or s1_q < 0:
        return {
            "status": "unknown",
            "reasons": ["negative_audio_sample_position"],
            "raw_sample_in_exact": fraction_to_dict(s0_q),
            "raw_sample_end_excl_exact": fraction_to_dict(s1_q),
        }
    # Use half-to-even rounding on the exact rational boundary (never accumulating segment-by-segment!)
    s0 = int(round(s0_q))
    s1 = int(round(s1_q))
    return {
        "status": "ok",
        "reasons": [],
        "first_frame": first_frame,
        "end_frame_excl": end_frame_excl,
        "sample_rate": sample_rate,
        "sample_in": s0,
        "sample_end_excl": s1,
        "sample_count": s1 - s0,
        "exact_integer_boundaries": (s0_q.denominator == 1 and s1_q.denominator == 1),
        "sample_in_exact": fraction_to_dict(s0_q),
        "sample_end_excl_exact": fraction_to_dict(s1_q),
        "audio_offset_samples_exact": fraction_to_dict(off_q),
    }


def map_output_frame_to_source(
    out_frame: int,
    clip_spec: dict,
    out_fps: Any,
    *,
    mapping_mode: str | None = None,
) -> dict:
    """Map one output frame to its exact source frame and rational source PTS.

    Explicitly separates:
      - `frame_reinterpret`: 1:1 source frame indexing (e.g. 23.976 -> 24 conform without audio stretch).
      - `duration_preserving`: exact rational time mapping `floor(local_out * src_fps / out_fps)` or VFR PTS lookup.
    """
    if isinstance(out_frame, bool) or not isinstance(out_frame, int):
        return {"status": "unknown", "reasons": ["non_integer_output_frame"]}
    if out_frame < 0:
        return {"status": "unknown", "reasons": ["negative_time"]}

    of0 = clip_spec.get("first", clip_spec.get("out_frame_start"))
    of1 = clip_spec.get("exclusive_end", clip_spec.get("out_frame_end"))
    if (isinstance(of0, bool) or isinstance(of1, bool)
            or not isinstance(of0, int) or not isinstance(of1, int) or of1 <= of0):
        return {"status": "unknown", "reasons": ["invalid_output_interval"]}
    if not (of0 <= out_frame < of1):
        return {"status": "unknown", "reasons": ["out_frame_outside_clip"]}

    out_rate = parse_rational_rate(out_fps)
    if out_rate is None:
        return {"status": "unknown", "reasons": ["invalid_output_fps"]}

    mode = mapping_mode or str(clip_spec.get("mapping_mode") or "frame_reinterpret")
    if mode not in MAPPING_MODES:
        return {"status": "unknown", "reasons": [f"unsupported_mapping_mode:{mode}"]}

    is_vfr = bool(clip_spec.get("is_vfr", False))
    pts_table = clip_spec.get("vfr_pts_table")
    src_rate = parse_rational_rate(clip_spec.get("src_fps", clip_spec.get("native_fps", out_fps)))
    if not is_vfr and src_rate is None:
        return {"status": "unknown", "reasons": ["invalid_source_fps"]}

    c_start = parse_rational_time(clip_spec.get("container_start_s", 0))
    if c_start is None:
        return {"status": "unknown", "reasons": ["invalid_container_start"]}

    src_start_frame = clip_spec.get("src_start_frame")
    src_end_excl = clip_spec.get("src_end_exclusive")
    src_total_frames = clip_spec.get("src_total_frames")
    if any(v is not None and (type(v) is not int or v < 0) for v in (src_total_frames, src_end_excl)):
        return {"status": "unknown", "reasons": ["invalid_source_bounds"]}
    local_out = out_frame - of0
    out_dur_frames = of1 - of0

    if src_start_frame is None:
        if "src_start" in clip_spec and src_rate is not None:
            st_q = parse_rational_time(clip_spec["src_start"])
            if st_q is None or st_q < 0:
                return {"status": "unknown", "reasons": ["negative_time" if (st_q is not None and st_q < 0) else "invalid_src_start"]}
            src_start_frame = int(round(st_q * src_rate))
        else:
            return {"status": "unknown", "reasons": ["missing_source_start"]}
    if isinstance(src_start_frame, bool) or not isinstance(src_start_frame, int) or src_start_frame < 0:
        return {"status": "unknown", "reasons": ["negative_source_frame" if isinstance(src_start_frame, int) and src_start_frame < 0 else "invalid_source_start"]}

    if mode == "frame_reinterpret":
        if is_vfr and not pts_table:
            return {"status": "unknown", "reasons": ["vfr_missing_pts_table"]}
        src_f = src_start_frame + local_out
        if src_end_excl is not None and src_f >= int(src_end_excl):
            return {"status": "unknown", "reasons": ["missing_source_frame", "exceeds_src_end_exclusive"]}
        if src_total_frames is not None and src_f >= int(src_total_frames):
            return {"status": "unknown", "reasons": ["missing_source_frame", "exceeds_source_total_frames"]}
        pts_info = frame_to_time_exact(src_f, src_rate, container_start=c_start, pts_table=pts_table, is_vfr=is_vfr)
        if pts_info["status"] != "ok":
            return {"status": "unknown", "reasons": pts_info["reasons"]}
        speed_ratio = (out_rate / src_rate) if (src_rate is not None) else None
        return {
            "status": "ok",
            "reasons": [],
            "mapping_mode": "frame_reinterpret",
            "out_frame": out_frame,
            "out_pts_exact": fraction_to_dict(Fraction(out_frame, 1) / out_rate),
            "source_frame": src_f,
            "source_pts_exact": pts_info["pts_exact"],
            "effective_speed_ratio": fraction_to_dict(speed_ratio),
        }

    # duration_preserving mode
    local_time_q = Fraction(local_out, 1) / out_rate
    if is_vfr:
        if not pts_table:
            return {"status": "unknown", "reasons": ["vfr_missing_pts_table"]}
        # Parse & verify table up to needed span
        parsed_pts = []
        for idx, v in enumerate(pts_table):
            q = parse_rational_time(v)
            if q is None or q < 0:
                return {"status": "unknown", "reasons": ["invalid_vfr_pts_entry"]}
            if idx > 0 and q <= parsed_pts[-1]:
                return {"status": "unknown", "reasons": ["non_monotonic_vfr_pts"]}
            parsed_pts.append(q)
        if src_start_frame >= len(parsed_pts):
            return {"status": "unknown", "reasons": ["missing_source_frame"]}
        target_rel_pts = parsed_pts[src_start_frame] + local_time_q
        if target_rel_pts > parsed_pts[-1]:
            return {"status": "unknown", "reasons": ["missing_source_frame", "vfr_past_end"]}
        pos = bisect_right(parsed_pts, target_rel_pts) - 1
        src_f = max(src_start_frame, pos)
        if src_end_excl is not None and src_f >= int(src_end_excl):
            return {"status": "unknown", "reasons": ["missing_source_frame", "exceeds_src_end_exclusive"]}
        if src_total_frames is not None and src_f >= src_total_frames:
            return {"status": "unknown", "reasons": ["missing_source_frame", "exceeds_source_total_frames"]}
        pts = c_start + parsed_pts[src_f]
        return {
            "status": "ok",
            "reasons": [],
            "mapping_mode": "duration_preserving",
            "out_frame": out_frame,
            "out_pts_exact": fraction_to_dict(Fraction(out_frame, 1) / out_rate),
            "source_frame": src_f,
            "source_pts_exact": fraction_to_dict(pts),
            "target_source_pts_exact": fraction_to_dict(c_start + target_rel_pts),
            "effective_speed_ratio": {"num": 1, "den": 1, "float": 1.0},
        }

    # CFR duration_preserving: exact floor(local_out * src_rate / out_rate)
    assert src_rate is not None
    src_delta = int((Fraction(local_out, 1) * src_rate) // out_rate)
    src_f = src_start_frame + src_delta
    if src_end_excl is not None and src_f >= int(src_end_excl):
        return {"status": "unknown", "reasons": ["missing_source_frame", "exceeds_src_end_exclusive"]}
    if src_total_frames is not None and src_f >= int(src_total_frames):
        return {"status": "unknown", "reasons": ["missing_source_frame", "exceeds_source_total_frames"]}
    pts_info = frame_to_time_exact(src_f, src_rate, container_start=c_start)
    if pts_info["status"] != "ok":
        return {"status": "unknown", "reasons": pts_info["reasons"]}
    return {
        "status": "ok",
        "reasons": [],
        "mapping_mode": "duration_preserving",
        "out_frame": out_frame,
        "out_pts_exact": fraction_to_dict(Fraction(out_frame, 1) / out_rate),
        "source_frame": src_f,
        "source_pts_exact": pts_info["pts_exact"],
        "effective_speed_ratio": {"num": 1, "den": 1, "float": 1.0},
    }


def validate_timeline_intervals(
    clips: list[dict],
    out_fps: Any,
    *,
    expected_total_frames: int | None = None,
    sample_rate: int = 48000,
    audio_offset_s: Any = 0,
    check_source_overlaps: bool = True,
) -> dict:
    """Validate half-open [first, exclusive_end) output intervals, gaps, overlaps, negative time, and source reuse."""
    out_rate = parse_rational_rate(out_fps)
    if out_rate is None:
        return {"status": "unknown", "valid": False, "reasons": ["invalid_output_fps"]}

    issues: list[dict] = []
    gaps: list[dict] = []
    out_overlaps: list[dict] = []
    src_overlaps: list[dict] = []
    unknown_clips: list[str] = []

    indexed = []
    for i, c in enumerate(clips):
        cid = str(c.get("clip_id") or c.get("shot_id") or f"clip_{i}")
        f0 = c.get("first", c.get("out_frame_start"))
        f1 = c.get("exclusive_end", c.get("out_frame_end"))
        if isinstance(f0, bool) or isinstance(f1, bool) or not isinstance(f0, int) or not isinstance(f1, int):
            issues.append({"clip_id": cid, "reason": "non_integer_output_bounds"})
            unknown_clips.append(cid)
            continue
        if f0 < 0 or f1 <= f0:
            issues.append({"clip_id": cid, "reason": "negative_or_empty_output_interval", "interval": [f0, f1]})
            unknown_clips.append(cid)
            continue
        c_start = parse_rational_time(c.get("container_start_s", 0))
        if c_start is None or c_start < 0:
            issues.append({"clip_id": cid, "reason": "invalid_or_negative_container_start"})
            unknown_clips.append(cid)
        indexed.append((f0, f1, i, cid, c))

    indexed.sort(key=lambda x: (x[0], x[1], x[2]))
    cursor = 0
    for f0, f1, _, cid, c in indexed:
        if f0 > cursor:
            gaps.append({"gap_start_frame": cursor, "gap_end_excl": f0, "missing_frames": f0 - cursor})
        elif f0 < cursor:
            out_overlaps.append({"clip_id": cid, "overlap_start_frame": f0, "overlap_end_excl": min(cursor, f1)})
        cursor = max(cursor, f1)

        # Validate boundary mapping for first & last frame of clip
        m_mode = c.get("mapping_mode")
        if m_mode or c.get("is_vfr") or ("src_start_frame" in c):
            m0 = map_output_frame_to_source(f0, c, out_rate, mapping_mode=m_mode)
            m1 = map_output_frame_to_source(f1 - 1, c, out_rate, mapping_mode=m_mode)
            if m0["status"] != "ok":
                issues.append({"clip_id": cid, "frame": f0, "reason": "start_frame_mapping_unknown", "detail": m0["reasons"]})
                unknown_clips.append(cid)
            if m1["status"] != "ok":
                issues.append({"clip_id": cid, "frame": f1 - 1, "reason": "end_frame_mapping_unknown", "detail": m1["reasons"]})
                unknown_clips.append(cid)

    if expected_total_frames is not None and cursor != expected_total_frames:
        if cursor < expected_total_frames:
            gaps.append({"gap_start_frame": cursor, "gap_end_excl": expected_total_frames, "missing_frames": expected_total_frames - cursor})
        else:
            issues.append({"reason": "exceeds_expected_total_frames", "actual_end": cursor, "expected": expected_total_frames})

    if check_source_overlaps:
        by_src: dict[str, list[tuple[int, int, str]]] = {}
        for _, _, _, cid, c in indexed:
            s0 = c.get("src_start_frame")
            s1 = c.get("src_end_exclusive")
            if isinstance(s0, int) and isinstance(s1, int) and not isinstance(s0, bool) and not isinstance(s1, bool):
                src_key = str(c.get("film") or c.get("source_id") or "primary")
                by_src.setdefault(src_key, []).append((s0, s1, cid))
        for src_key, spans in by_src.items():
            spans.sort()
            active = []
            for b0, b1, cb in spans:
                active = [(end, label) for end, label in active if end > b0]
                for a1, ca in active:
                    src_overlaps.append({"source_id": src_key, "clip_a": ca, "clip_b": cb,
                                         "overlap_src_frames": [b0, min(a1, b1)]})
                active.append((b1, cb))

    samp_info = frame_interval_to_samples(0, cursor, out_rate, sample_rate=sample_rate, audio_offset_s=audio_offset_s)
    if samp_info["status"] != "ok":
        issues.append({"reason": "audio_sample_mapping_failed", "detail": samp_info["reasons"]})

    valid = not (issues or gaps or out_overlaps or src_overlaps)
    reasons = []
    if gaps:
        reasons.append("timeline_gaps_detected")
    if out_overlaps:
        reasons.append("output_interval_overlap")
    if src_overlaps:
        reasons.append("source_frame_overlap")
    if unknown_clips:
        reasons.append("clip_mapping_unknown")
    if issues and not reasons:
        reasons.append("validation_issues")

    return {
        "schema": "timebase_validation.v1",
        "version": TIMEBASE_VERSION,
        "status": "ok" if valid else "unknown",
        "valid": valid,
        "reasons": reasons,
        "clip_count": len(clips),
        "total_output_frames": cursor,
        "out_fps_exact": {"num": int(out_rate.numerator), "den": int(out_rate.denominator)},
        "total_duration_exact": fraction_to_dict(Fraction(cursor, 1) / out_rate),
        "audio_samples": samp_info,
        "gaps": gaps,
        "output_overlaps": out_overlaps,
        "source_overlaps": src_overlaps,
        "issues": issues,
    }


# ---------- Unified Evidence, Suggestion & Human Override / Lock Priority Engine ----------

def make_evidence_record(
    *,
    source: str,
    object_id: str,
    suggestion_type: str,
    proposed_value: Any,
    source_interval: dict | None = None,
    output_interval: dict | None = None,
    observation_mode: str = "measured",
    confidence_range: tuple[float, float] | list[float] | None = None,
    missing_items: list[str] | None = None,
    rationale: str = "",
) -> dict:
    """Create a standardized, traceable suggestion/evidence item with reversible override fields."""
    conf = None
    if confidence_range is not None:
        lo, hi = float(confidence_range[0]), float(confidence_range[1])
        conf = [round(max(0.0, min(1.0, lo)), 4), round(max(0.0, min(1.0, hi)), 4)]
    return {
        "schema": "evidence_record.v1",
        "source": str(source),
        "object_id": str(object_id),
        "suggestion_type": str(suggestion_type),
        "proposed_value": copy.deepcopy(proposed_value),
        "effective_value": copy.deepcopy(proposed_value),
        "source_interval": copy.deepcopy(source_interval),
        "output_interval": copy.deepcopy(output_interval),
        "observation_mode": str(observation_mode),
        "confidence_range": conf,
        "missing_items": list(missing_items or []),
        "rationale": str(rationale),
        "blocked_by_priority_constraint": False,
        "constraint_reasons": [],
        "human_override": {
            "applied": False,
            "locked": False,
            "override_value": None,
            "reason": "",
            "history": [],
        },
    }


def enforce_priority_constraints(
    record: dict,
    *,
    locked_ids: set[str] | None = None,
    exclude_ranges: list[tuple[float, float]] | None = None,
    keep_ranges: list[dict] | None = None,
) -> dict:
    """Enforce human lock, exclude_ranges, and keep_ranges priority over any automated suggestion."""
    rec = copy.deepcopy(record)
    reasons: list[str] = []

    if rec.get("human_override", {}).get("locked"):
        reasons.append("human_locked_record")
    if locked_ids and rec["object_id"] in locked_ids:
        reasons.append("manual_locked_object_id")

    src_iv = rec.get("source_interval") or {}
    s0, s1 = src_iv.get("start_s"), src_iv.get("end_s")
    if exclude_ranges and s0 is not None and s1 is not None:
        for ex0, ex1 in exclude_ranges:
            if float(s1) > float(ex0) and float(s0) < float(ex1):
                reasons.append(f"intersects_exclude_range:[{ex0},{ex1})")
                break

    out_iv = rec.get("output_interval") or {}
    o0, o1 = out_iv.get("start_s"), out_iv.get("end_s")
    if keep_ranges and o0 is not None and o1 is not None:
        for kr in keep_ranges:
            k0, k1 = float(kr.get("start", 0.0)), float(kr.get("end", 0.0))
            if float(o1) > k0 and float(o0) < k1:
                reasons.append(f"protected_by_keep_range:[{k0},{k1})")
                break

    rec["blocked_by_priority_constraint"] = bool(reasons)
    rec["constraint_reasons"] = reasons
    return rec


def apply_human_override(record: dict, *, override_value: Any, lock: bool = True, reason: str = "") -> dict:
    """Apply a reversible human override to an evidence/suggestion record."""
    rec = copy.deepcopy(record)
    ho = rec["human_override"]
    ho["history"].append({
        "prev_effective": copy.deepcopy(rec["effective_value"]),
        "prev_applied": bool(ho["applied"]),
        "prev_locked": bool(ho["locked"]),
        "prev_reason": str(ho["reason"]),
    })
    rec["effective_value"] = copy.deepcopy(override_value)
    ho["applied"] = True
    ho["locked"] = bool(lock)
    ho["override_value"] = copy.deepcopy(override_value)
    ho["reason"] = str(reason)
    return rec


def undo_human_override(record: dict) -> dict:
    """Revert the most recent human override cleanly."""
    rec = copy.deepcopy(record)
    ho = rec["human_override"]
    if not ho["history"]:
        return rec
    prev = ho["history"].pop()
    rec["effective_value"] = copy.deepcopy(prev["prev_effective"])
    ho["applied"] = bool(prev["prev_applied"])
    ho["locked"] = bool(prev["prev_locked"])
    ho["reason"] = str(prev["prev_reason"])
    ho["override_value"] = copy.deepcopy(rec["effective_value"]) if ho["applied"] else None
    return rec


def strip_diagnostic_keys_for_cache(clip: dict) -> dict:
    """Return a copy of clip stripped of diagnostic-only keys so diagnostics NEVER pollute legacy cache keys."""
    return {k: v for k, v in clip.items() if k not in DIAGNOSTIC_ONLY_KEYS}


# ---------- CLI Entry Point ----------

def _load_clips_from_file(path: Path) -> tuple[list[dict], Any]:
    if path.suffix.lower() == ".csv":
        clips = []
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            for idx, r in enumerate(csv.DictReader(f)):
                clips.append({
                    "clip_id": r.get("clip_id") or f"{r.get('shot_id', 'S')}_{idx}",
                    "shot_id": r.get("shot_id", ""),
                    "film": r.get("film", "primary"),
                    "first": int(r["first"]),
                    "exclusive_end": int(r["exclusive_end"]),
                    "src_start_frame": int(r["src_start_frame"]) if r.get("src_start_frame") else None,
                    "src_end_exclusive": int(r["src_end_exclusive"]) if r.get("src_end_exclusive") else None,
                    "native_fps": r.get("native_fps", "24"),
                    "mapping_mode": "frame_reinterpret",
                })
        return clips, 24
    data = json.loads(path.read_text("utf-8"))
    return list(data.get("clips") or []), data.get("fps", 24)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Anime MAD Editor v1.7.0-rc.1 Rational Timebase & Evidence CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate-intervals", help="Validate timeline JSON or paper-edit CSV intervals")
    p_val.add_argument("--input", type=Path, required=True)
    p_val.add_argument("--fps", default=None, help="Output fps (integer, float, or rational e.g. 24000/1001)")
    p_val.add_argument("--expected-frames", type=int, default=None)
    p_val.add_argument("--sample-rate", type=int, default=48000)
    p_val.add_argument("--audio-offset-s", default="0")
    p_val.add_argument("--out", type=Path, default=None)

    ns = ap.parse_args(argv)
    if ns.cmd == "validate-intervals":
        clips, file_fps = _load_clips_from_file(ns.input)
        res = validate_timeline_intervals(
            clips,
            ns.fps if ns.fps is not None else file_fps,
            expected_total_frames=ns.expected_frames,
            sample_rate=ns.sample_rate,
            audio_offset_s=ns.audio_offset_s,
        )
        txt = json.dumps(res, ensure_ascii=False, indent=2)
        if ns.out:
            ns.out.parent.mkdir(parents=True, exist_ok=True)
            ns.out.write_text(txt + "\n", encoding="utf-8")
        print(txt)
        return 0 if res["valid"] else 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
