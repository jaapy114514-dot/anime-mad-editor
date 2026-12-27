"""Group E (v1.7.0-rc.1): Shot language annotations, pre-filtered explainable matching,
boundary event classification, five traceable paper-edits, local lock/replace/rollback,
and structural paper-edit validation.

All algorithms are domain-agnostic (zero hardcoded film/song/shot identifiers).
Missing annotations remain explicitly 'unknown'. No fixed long-shot quota, cut-density
target, or opaque aesthetic total score is imposed.
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
from pathlib import Path
from typing import Any

import timebase


ANNOTATION_FIELDS = (
    "character",
    "relationship",
    "action",
    "gaze",
    "entry_dir",
    "exit_dir",
    "color_light",
    "shot_size",
    "negative_space",
    "motif",
    "narrative_constraints",
    "diegetic_audio_source",
    "letterbox_bars",
    "visual_audit_status",
)


def _norm_field(val: Any) -> Any:
    if val is None:
        return "unknown"
    if isinstance(val, str):
        s = val.strip()
        return s if s else "unknown"
    return val


def build_shot_annotation(
    raw: dict[str, Any],
    *,
    annotation_source: str = "manual",
) -> dict[str, Any]:
    """Normalize a shot record with local manual/feature annotations.

    Any missing or blank field stays explicitly 'unknown' — never guessed.
    """
    shot_id = str(raw.get("shot_id") or raw.get("id") or "unknown")
    source_id = str(raw.get("source_id") or raw.get("film") or "primary")
    out: dict[str, Any] = {
        "shot_id": shot_id,
        "source_id": source_id,
        "native_fps": float(raw["native_fps"]) if raw.get("native_fps") not in (None, "") else None,
        "true_cut_in_frame": int(raw["true_cut_in_frame"]) if raw.get("true_cut_in_frame") not in (None, "") else int(raw.get("src_start_frame", 0)),
        "true_cut_out_frame_excl": int(raw["true_cut_out_frame_excl"]) if raw.get("true_cut_out_frame_excl") not in (None, "") else int(raw.get("src_end_exclusive", 0)),
        "use_in_frame": int(raw["use_in_frame"]) if raw.get("use_in_frame") not in (None, "") else int(raw.get("true_cut_in_frame", raw.get("src_start_frame", 0))),
        "use_out_frame_excl": int(raw["use_out_frame_excl"]) if raw.get("use_out_frame_excl") not in (None, "") else int(raw.get("true_cut_out_frame_excl", raw.get("src_end_exclusive", 0))),
        "window_clipped_edges": int(raw.get("window_clipped_edges", 0) or 0),
        "internal_mean_mae": float(raw["internal_mean_mae"]) if raw.get("internal_mean_mae") not in (None, "") else None,
        "internal_max_mae": float(raw["internal_max_mae"]) if raw.get("internal_max_mae") not in (None, "") else None,
        "letterbox_bars_misread": bool(raw.get("letterbox_bars_misread", False)),
        "annotation_source": str(annotation_source),
        "annotations": {},
        "missing_fields": [],
    }
    nested = raw.get("annotations") if isinstance(raw.get("annotations"), dict) else {}
    for field in ANNOTATION_FIELDS:
        v = nested.get(field, raw.get(field))
        normed = _norm_field(v)
        out["annotations"][field] = normed
        if normed == "unknown":
            out["missing_fields"].append(field)
    out["usable_frames"] = max(0, out["use_out_frame_excl"] - out["use_in_frame"])
    out["true_span_frames"] = max(0, out["true_cut_out_frame_excl"] - out["true_cut_in_frame"])
    return out


def classify_shot_boundary_event(
    mae_series: list[float],
    event_index: int,
    *,
    luma_series: list[float] | None = None,
    pre_post_hist_diff: float | None = None,
    window_clipped_edges: int = 0,
    cut_mae_threshold: float = 12.0,
    flash_luma_jump: float = 35.0,
) -> dict[str, Any]:
    """Distinguish hard_cut, flash, action_peak, and search_window_truncated.

    Never equates lowest MAE with the best editorial cut.
    """
    n = len(mae_series)
    if window_clipped_edges > 0 and (event_index <= 0 or event_index >= max(0, n - 1)):
        return {
            "event_type": "search_window_truncated",
            "confirmed_cut": False,
            "lowest_mae_is_not_best_cut": True,
            "event_index": int(event_index),
            "reason": "Search reached window edge before closing; boundary is not a confirmed cut.",
        }
    if n == 0 or event_index < 0 or event_index >= n:
        return {
            "event_type": "unknown",
            "confirmed_cut": False,
            "lowest_mae_is_not_best_cut": True,
            "event_index": int(event_index),
            "reason": "Event index outside supplied MAE series.",
        }

    peak_mae = float(mae_series[event_index])
    baseline_vals = [float(x) for i, x in enumerate(mae_series) if abs(i - event_index) > 2]
    baseline_mae = float(sum(baseline_vals) / len(baseline_vals)) if baseline_vals else 0.0

    # Check flash: strong transient luminance jump that reverts shortly afterward
    if luma_series is not None and len(luma_series) > event_index + 1 and event_index >= 1:
        pre_luma = float(luma_series[max(0, event_index - 1)])
        cur_luma = float(luma_series[event_index])
        post_idx = min(len(luma_series) - 1, event_index + 2)
        post_luma = float(luma_series[post_idx])
        luma_spike = abs(cur_luma - pre_luma)
        reverts_luma = abs(post_luma - pre_luma) < 0.35 * max(luma_spike, 1.0)
        if luma_spike >= flash_luma_jump and reverts_luma:
            if pre_post_hist_diff is None or float(pre_post_hist_diff) < 0.25:
                return {
                    "event_type": "flash",
                    "confirmed_cut": False,
                    "lowest_mae_is_not_best_cut": True,
                    "event_index": int(event_index),
                    "peak_mae": round(peak_mae, 4),
                    "luma_spike": round(luma_spike, 3),
                    "reason": "Transient luminance flash that returns to pre-flash scene continuity.",
                }

    # Check hard cut vs intra-shot action peak
    hist_d = float(pre_post_hist_diff) if pre_post_hist_diff is not None else None
    if peak_mae >= cut_mae_threshold:
        if hist_d is not None and hist_d < 0.22:
            return {
                "event_type": "action_peak",
                "confirmed_cut": False,
                "lowest_mae_is_not_best_cut": True,
                "event_index": int(event_index),
                "peak_mae": round(peak_mae, 4),
                "baseline_mae": round(baseline_mae, 4),
                "pre_post_hist_diff": round(hist_d, 4),
                "reason": "High pixel MAE with preserved scene histogram continuity indicates fast intra-shot action rather than a cut.",
            }
        return {
            "event_type": "hard_cut",
            "confirmed_cut": True,
            "lowest_mae_is_not_best_cut": True,
            "event_index": int(event_index),
            "peak_mae": round(peak_mae, 4),
            "baseline_mae": round(baseline_mae, 4),
            "pre_post_hist_diff": round(hist_d, 4) if hist_d is not None else None,
            "reason": "Sharp MAE discontinuity paired with persistent visual change confirms a hard cut.",
        }

    return {
        "event_type": "action_peak" if peak_mae > max(2.5 * baseline_mae, 3.0) else "continuous_motion",
        "confirmed_cut": False,
        "lowest_mae_is_not_best_cut": True,
        "event_index": int(event_index),
        "peak_mae": round(peak_mae, 4),
        "baseline_mae": round(baseline_mae, 4),
        "reason": "Below hard-cut threshold; treated as continuous intra-shot motion/action peak.",
    }


def _intervals_overlap(a0: int, a1: int, b0: int, b1: int) -> bool:
    return a0 < b1 and b0 < a1


def _find_free_subinterval(
    use_in: int,
    use_out: int,
    needed_frames: int,
    used_for_source: list[tuple[int, int]],
    excluded_for_source: list[tuple[int, int]],
) -> tuple[int, int] | None:
    """Locate the earliest non-overlapping [start, start + needed_frames) inside [use_in, use_out)."""
    if needed_frames <= 0 or use_out - use_in < needed_frames:
        return None
    blocked = sorted(used_for_source + excluded_for_source)
    cursor = use_in
    for b0, b1 in blocked:
        if b1 <= cursor:
            continue
        if b0 - cursor >= needed_frames:
            return (cursor, cursor + needed_frames)
        cursor = max(cursor, b1)
        if use_out - cursor < needed_frames:
            return None
    if use_out - cursor >= needed_frames:
        return (cursor, cursor + needed_frames)
    return None


def filter_and_rank_candidates(
    slot: dict[str, Any],
    shots_pool: list[dict[str, Any]],
    *,
    used_source_intervals: list[dict[str, Any]] | None = None,
    locked_slots: dict[int, dict[str, Any]] | None = None,
    exclude_ranges: list[dict[str, Any]] | None = None,
    prev_shot: dict[str, Any] | None = None,
    style: str = "narrative_coherent",
    max_fallbacks: int = 3,
) -> dict[str, Any]:
    """Pre-filter invalid candidates strictly BEFORE explainable ranking.

    Hard filters:
      - rejected visual_audit_status
      - lock_conflict
      - letterbox_misread
      - dialogue_unavailable (when slot requires dialogue)
      - out_of_bounds (usable_frames < needed_frames)
      - source_interval_overlap / exclude_range conflict
    """
    needed_frames = int(slot["frames"])
    slot_idx = int(slot.get("slot_index", 0))
    require_dialogue = bool(slot.get("require_dialogue", False))
    target_color = _norm_field(slot.get("target_color_light"))
    target_motif = _norm_field(slot.get("target_motif"))
    prefer_neg_space = bool(slot.get("prefer_negative_space", False))

    used_by_src: dict[str, list[tuple[int, int]]] = {}
    for iv in used_source_intervals or []:
        sid = str(iv.get("source_id", "primary"))
        used_by_src.setdefault(sid, []).append((int(iv["src_start_frame"]), int(iv["src_end_exclusive"])))

    excl_by_src: dict[str, list[tuple[int, int]]] = {}
    for ex in exclude_ranges or []:
        sid = str(ex.get("source_id", "primary"))
        excl_by_src.setdefault(sid, []).append((int(ex["start_frame"]), int(ex["end_frame_excl"])))

    lock_info = (locked_slots or {}).get(slot_idx)
    rejected: list[dict[str, Any]] = []
    valid: list[dict[str, Any]] = []

    for raw_shot in shots_pool:
        shot = raw_shot if "annotations" in raw_shot else build_shot_annotation(raw_shot)
        ann = shot["annotations"]
        sid = shot["source_id"]
        reasons: list[str] = []

        # 1. Human audit status
        status = str(ann.get("visual_audit_status", "unknown"))
        if status.lower().startswith("rejected"):
            reasons.append(f"rejected_visual_audit:{status}")

        # 2. Manual slot lock conflict
        if lock_info is not None and str(lock_info.get("shot_id")) != shot["shot_id"]:
            reasons.append(f"lock_conflict:slot_{slot_idx}_locked_to_{lock_info.get('shot_id')}")

        # 3. Letterbox misread guard
        if shot.get("letterbox_bars_misread") or str(ann.get("letterbox_bars", "")).lower() == "misread":
            reasons.append("letterbox_misread")

        # 4. Dialogue availability guard
        if require_dialogue:
            da = str(ann.get("diegetic_audio_source", "unknown"))
            if da in ("unknown", "none", "none_music_only", "none_no_click_confirmed") or da.startswith("none_"):
                reasons.append(f"dialogue_unavailable:{da}")

        # 5. Out-of-bounds duration guard
        if not (0 <= shot["true_cut_in_frame"] <= shot["use_in_frame"] < shot["use_out_frame_excl"] <= shot["true_cut_out_frame_excl"]):
            reasons.append("invalid_audited_range")
        if shot["usable_frames"] < needed_frames:
            reasons.append(f"out_of_bounds:usable_{shot['usable_frames']}_lt_needed_{needed_frames}")

        # 6. Source interval overlap / exclusion guard
        free_span = None
        if not reasons:
            free_span = _find_free_subinterval(
                shot["use_in_frame"],
                shot["use_out_frame_excl"],
                needed_frames,
                used_by_src.get(sid, []),
                excl_by_src.get(sid, []),
            )
            if free_span is None:
                reasons.append("source_interval_overlap_or_excluded")

        if reasons:
            rejected.append({
                "shot_id": shot["shot_id"],
                "source_id": sid,
                "rejection_reasons": reasons,
            })
            continue

        assert free_span is not None
        # Explainable factor checklist (no opaque total aesthetic score!)
        factors: list[str] = []
        rank_tuple_parts: list[float] = []

        # Continuity / semantic fit
        color_match = 1 if (target_color != "unknown" and ann.get("color_light") == target_color) else 0
        if color_match:
            factors.append(f"color_light_matches:{target_color}")
        motif_match = 1 if (target_motif != "unknown" and ann.get("motif") == target_motif) else 0
        if motif_match:
            factors.append(f"motif_matches:{target_motif}")

        gaze_flow = 0
        if prev_shot is not None:
            p_ann = prev_shot.get("annotations", {})
            if p_ann.get("exit_dir") not in ("unknown", None) and ann.get("entry_dir") == p_ann.get("exit_dir"):
                gaze_flow += 1
                factors.append(f"direction_flow:{ann.get('entry_dir')}")
            if p_ann.get("character") not in ("unknown", None) and ann.get("character") == p_ann.get("character"):
                gaze_flow += 1
                factors.append(f"character_continuity:{ann.get('character')}")
            elif p_ann.get("color_light") not in ("unknown", None) and ann.get("color_light") == p_ann.get("color_light"):
                factors.append(f"adjacent_color_continuity:{ann.get('color_light')}")

        neg_ok = 1 if (prefer_neg_space and str(ann.get("negative_space", "unknown")) in ("high", "wide", "open", "clean")) else 0
        if neg_ok:
            factors.append(f"negative_space:{ann.get('negative_space')}")

        motion_mae = float(shot["internal_mean_mae"]) if shot["internal_mean_mae"] is not None else 1.0
        headroom = shot["usable_frames"] - needed_frames

        if style == "narrative_coherent":
            # Prefer character/gaze continuity, motif fit, moderate motion, clean headroom
            priority_key = (motif_match, gaze_flow, color_match, 1 if motion_mae < 3.0 else 0, headroom)
            factors.append("style_bias:narrative_continuity_over_flashy_motion")
        elif style == "rhythm_emphasis":
            # Prefer stronger intra-shot action energy & clear directional flow
            high_motion = 1 if motion_mae >= 1.5 else 0
            priority_key = (high_motion, gaze_flow, color_match, motif_match, round(motion_mae, 3))
            factors.append(f"style_bias:action_energy_mae_{round(motion_mae, 2)}")
        elif style == "visual_typography":
            priority_key = (neg_ok, headroom, 1 if motion_mae < 2.0 else 0, gaze_flow, color_match)
            factors.append("style_bias:stable_text_region")
        elif style == "build_release":
            role = slot.get("emotion_role")
            fit = int(motion_mae >= 1.5) if role == "release" else int(motion_mae < 1.5)
            priority_key = (fit, gaze_flow, motif_match, color_match, headroom)
            factors.append("style_bias:reviewed_role_" + str(role or "unspecified"))
        else:  # light_stream_of_consciousness
            # Prefer open negative space, atmospheric color/motif resonance, calm/breathing takes
            calm = 1 if motion_mae <= 1.2 else 0
            priority_key = (neg_ok, color_match, motif_match, calm, headroom)
            factors.append("style_bias:atmosphere_negative_space_and_breath")

        if not factors:
            factors.append("valid_unconflicted_candidate")

        valid.append({
            "shot_id": shot["shot_id"],
            "source_id": sid,
            "src_start_frame": free_span[0],
            "src_end_exclusive": free_span[1],
            "headroom_frames": headroom,
            "annotations": ann,
            "missing_fields": shot["missing_fields"],
            "rationale_factors": factors,
            "_sort_key": priority_key,
        })

    valid.sort(key=lambda item: (item["_sort_key"], item["shot_id"]), reverse=True)
    for item in valid:
        item.pop("_sort_key", None)

    return {
        "slot_index": slot_idx,
        "style": style,
        "primary": valid[0] if valid else None,
        "fallbacks": valid[1 : 1 + max_fallbacks],
        "valid_count": len(valid),
        "rejected_count": len(rejected),
        "rejected": rejected,
        "aesthetic_total_score": None,
    }


def audit_motif_returns(plan_clips: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Whenever a motif returns later in a timeline, verify whether action, relationship, or sound changed."""
    seen: dict[str, dict[str, Any]] = {}
    audits: list[dict[str, Any]] = []
    for clip in plan_clips:
        ann = clip.get("annotations") or {}
        motif = _norm_field(ann.get("motif"))
        if motif == "unknown":
            continue
        cur_sig = {
            "slot_index": clip["slot_index"],
            "shot_id": clip["shot_id"],
            "action": _norm_field(ann.get("action")),
            "relationship": _norm_field(ann.get("relationship")),
            "sound": _norm_field(clip.get("audio_state") or ann.get("diegetic_audio_source")),
        }
        if motif in seen:
            prev = seen[motif]
            changed_dims = [
                dim for dim in ("action", "relationship", "sound")
                if prev[dim] != cur_sig[dim] and not (prev[dim] == "unknown" and cur_sig[dim] == "unknown")
            ]
            audits.append({
                "motif": motif,
                "first_slot": prev["slot_index"],
                "return_slot": cur_sig["slot_index"],
                "first_shot_id": prev["shot_id"],
                "return_shot_id": cur_sig["shot_id"],
                "changed_dimensions": changed_dims,
                "has_meaningful_delta": len(changed_dims) > 0,
                "status": "ok_evolved_return" if changed_dims else "warning_static_motif_repeat",
            })
        else:
            seen[motif] = cur_sig
    return audits


def build_cut_subtraction_counterfactuals(
    plan_clips: list[dict[str, Any]],
    shots_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """At high-emotion moments, provide at least one counterfactual removing a cut (holding continuous shot)."""
    counterfactuals: list[dict[str, Any]] = []
    for i in range(len(plan_clips) - 1):
        c0 = plan_clips[i]
        c1 = plan_clips[i + 1]
        if c0.get("emotion_intensity") != "high" and c1.get("emotion_intensity") != "high":
            continue
        combined_frames = int(c0["frames"]) + int(c1["frames"])
        s0 = shots_by_id.get(c0["shot_id"])
        can_extend_prev = bool(
            s0 is not None
            and (int(c0["src_start_frame"]) + combined_frames) <= int(s0["use_out_frame_excl"])
        )
        counterfactuals.append({
            "removed_cut_frame": int(c0["exclusive_end"]),
            "merged_slots": [int(c0["slot_index"]), int(c1["slot_index"])],
            "original_shots": [c0["shot_id"], c1["shot_id"]],
            "proposed_continuous_shot_id": c0["shot_id"],
            "proposed_frames": combined_frames,
            "feasible_from_existing_headroom": can_extend_prev,
            "tradeoff": (
                "Holding the single shot across the emotional peak preserves breath and performance continuity, "
                "trading away the second angle's visual accent."
                if can_extend_prev
                else "Hold counterfactual proposed for emotional breath, but current shot lacks tail headroom; requires choosing a longer take or shifting cut earlier."
            ),
        })
    return counterfactuals


def generate_three_paper_edits(slots, shots_pool, **kw):
    """Maintain the RC2 three-key API for existing projects."""
    return generate_paper_edits(slots, shots_pool, legacy=True, **kw)


def generate_paper_edits(
    slots: list[dict[str, Any]],
    shots_pool: list[dict[str, Any]],
    *,
    locked_slots: dict[int, dict[str, Any]] | None = None,
    exclude_ranges: list[dict[str, Any]] | None = None,
    action_delivery_preferences: dict[int, str] | None = None,
    legacy: bool = False,
) -> dict[str, Any]:
    """Generate five traceable paper-edits simultaneously with per-diff tradeoffs:
      1. narrative_coherent
      2. rhythm_emphasis
      3. visual_typography
      4. light_stream_of_consciousness
      5. build_release

    No fixed long-shot quota, no fixed cut-density target, no aesthetic total score,
    and no forced templated three-cut rule.
    """
    norm_shots = [s if "annotations" in s else build_shot_annotation(s) for s in shots_pool]
    shots_by_id = {s["shot_id"]: s for s in norm_shots}
    styles = ("narrative_coherent", "rhythm_emphasis", "visual_typography",
              "light_stream_of_consciousness", "build_release")
    if legacy:
        styles = (styles[0], styles[1], styles[3])
    plans: dict[str, dict[str, Any]] = {}

    for style in styles:
        used_intervals: list[dict[str, Any]] = []
        clips: list[dict[str, Any]] = []
        prev_shot: dict[str, Any] | None = None
        cursor = 0
        for idx, raw_slot in enumerate(slots):
            slot = dict(raw_slot)
            slot["slot_index"] = idx
            frames = int(slot["frames"])
            res = filter_and_rank_candidates(
                slot,
                norm_shots,
                used_source_intervals=used_intervals,
                locked_slots=locked_slots,
                exclude_ranges=exclude_ranges,
                prev_shot=prev_shot,
                style=style,
            )
            chosen = res["primary"]
            if chosen is None:
                clips.append({
                    "slot_index": idx,
                    "section": str(slot.get("section", "unknown")),
                    "first": cursor,
                    "exclusive_end": cursor + frames,
                    "frames": frames,
                    "shot_id": None,
                    "source_id": None,
                    "src_start_frame": None,
                    "src_end_exclusive": None,
                    "status": "unresolved_no_valid_candidate",
                    "rejected_count": res["rejected_count"],
                    "emotion_intensity": str(slot.get("emotion_intensity", "normal")),
                    "audio_state": str(slot.get("audio_state", "unknown")),
                    "action_delivery_mode": "unknown",
                    "rationale_factors": [],
                    "fallbacks": [],
                })
                cursor += frames
                prev_shot = None
                continue

            used_intervals.append({
                "source_id": chosen["source_id"],
                "src_start_frame": chosen["src_start_frame"],
                "src_end_exclusive": chosen["src_end_exclusive"],
            })
            # Action delivery choice: complete vs truncate_on_beat (never templated 3-cut)
            pref = (action_delivery_preferences or {}).get(idx)
            if pref in ("complete", "truncate_on_beat"):
                action_mode = pref
            elif style == "rhythm_emphasis":
                action_mode = "truncate_on_beat"
            else:
                action_mode = "complete"

            clip_rec = {
                "slot_index": idx,
                "section": str(slot.get("section", "unknown")),
                "first": cursor,
                "exclusive_end": cursor + frames,
                "frames": frames,
                "shot_id": chosen["shot_id"],
                "source_id": chosen["source_id"],
                "src_start_frame": chosen["src_start_frame"],
                "src_end_exclusive": chosen["src_end_exclusive"],
                "status": "selected",
                "locked": idx in (locked_slots or {}),
                "emotion_intensity": str(slot.get("emotion_intensity", "normal")),
                "audio_state": str(slot.get("audio_state", "unknown")),
                "action_delivery_mode": action_mode,
                "annotations": chosen["annotations"],
                "rationale_factors": chosen["rationale_factors"],
                "fallbacks": [
                    {
                        "shot_id": fb["shot_id"],
                        "src_start_frame": fb["src_start_frame"],
                        "src_end_exclusive": fb["src_end_exclusive"],
                        "rationale_factors": fb["rationale_factors"],
                    }
                    for fb in res["fallbacks"]
                ],
                "rejected_count": res["rejected_count"],
            }
            clips.append(clip_rec)
            prev_shot = shots_by_id.get(chosen["shot_id"])
            cursor += frames

        motif_audits = audit_motif_returns(clips)
        counterfactuals = build_cut_subtraction_counterfactuals(clips, shots_by_id)
        plans[style] = {
            "style": style,
            "total_frames": cursor,
            "clips": clips,
            "motif_return_audit": motif_audits,
            "cut_subtraction_counterfactuals": counterfactuals,
            "constraints_policy": {
                "fixed_long_shot_quota": None,
                "fixed_cut_density_target": None,
                "aesthetic_total_score": None,
                "templated_three_cut_enforced": False,
            },
        }

    # Build per-slot cross-plan diff & tradeoff ledger
    diffs: list[dict[str, Any]] = []
    for idx in range(len(slots)):
        choices = {st: plans[st]["clips"][idx] for st in styles}
        shot_ids = {choices[st]["shot_id"] for st in styles}
        modes = {choices[st]["action_delivery_mode"] for st in styles}
        if len(shot_ids) > 1 or len(modes) > 1:
            diffs.append({
                "slot_index": idx,
                "section": choices["narrative_coherent"]["section"],
                "frame_range": [choices["narrative_coherent"]["first"], choices["narrative_coherent"]["exclusive_end"]],
                "choices": {
                    st: {
                        "shot_id": choices[st]["shot_id"],
                        "action_delivery_mode": choices[st]["action_delivery_mode"],
                        "rationale_factors": choices[st]["rationale_factors"],
                    }
                    for st in styles
                },
                "tradeoff_summary": (
                    "narrative_coherent favors character/gaze continuity and completed gestures; "
                    "rhythm_emphasis trades continuity for stronger motion impact/truncated beat cuts; "
                    "light_stream_of_consciousness prioritizes open negative space and tonal breath."
                    + ("" if legacy else " visual_typography favors reading stability. "
                       "build_release compares annotated release against setup and reaction.")
                ),
            })

    return {
        "schema_version": "1.8.5",
        "plans": plans,
        "plan_diffs": diffs,
        "fixed_long_shot_quota": None,
        "fixed_cut_density_target": None,
        "aesthetic_total_score": None,
        "templated_three_cut_enforced": False,
    }


class PaperEditSession:
    """Interactive local revision session supporting human slot locks, local replacement
    (recomputing ONLY the modified clip + adjacent transitions), reversible rollback,
    and CSV/JSON export.
    """

    def __init__(
        self,
        clips: list[dict[str, Any]],
        shots_pool: list[dict[str, Any]],
        *,
        fps: float = 24.0,
    ):
        self.fps = float(fps)
        self.shots_by_id: dict[str, dict[str, Any]] = {
            (s["shot_id"] if "annotations" in s else build_shot_annotation(s)["shot_id"]):
            (copy.deepcopy(s) if "annotations" in s else build_shot_annotation(s))
            for s in shots_pool
        }
        self.clips: list[dict[str, Any]] = copy.deepcopy(clips)
        self.transitions: list[dict[str, Any]] = [
            self._build_transition(i) for i in range(max(0, len(self.clips) - 1))
        ]
        self.locked_slots: dict[int, str] = {
            int(c["slot_index"]): "initial_lock"
            for c in self.clips
            if c.get("locked")
        }
        self.history: list[dict[str, Any]] = []
        self.revision_log: list[dict[str, Any]] = []
        for c in self.clips:
            c["clip_fingerprint"] = self._clip_fingerprint(c)

    @staticmethod
    def _clip_fingerprint(clip: dict[str, Any]) -> str:
        core = {
            "shot_id": clip.get("shot_id"),
            "source_id": clip.get("source_id"),
            "src_start_frame": clip.get("src_start_frame"),
            "src_end_exclusive": clip.get("src_end_exclusive"),
            "first": clip.get("first"),
            "exclusive_end": clip.get("exclusive_end"),
            "action_delivery_mode": clip.get("action_delivery_mode"),
        }
        return json.dumps(core, sort_keys=True)

    def _build_transition(self, left_idx: int) -> dict[str, Any]:
        c0 = self.clips[left_idx]
        c1 = self.clips[left_idx + 1]
        return {
            "boundary_index": left_idx,
            "cut_frame": int(c0["exclusive_end"]),
            "from_shot_id": c0.get("shot_id"),
            "to_shot_id": c1.get("shot_id"),
            "transition_type": "hard_cut",
            "recompute_gen": 0,
        }

    def lock_slot(self, slot_index: int, reason: str = "human_locked") -> dict[str, Any]:
        if slot_index < 0 or slot_index >= len(self.clips):
            raise IndexError(f"slot_index out of range: {slot_index}")
        self.locked_slots[slot_index] = str(reason)
        self.clips[slot_index]["locked"] = True
        return {"slot_index": slot_index, "locked": True, "reason": str(reason)}

    def unlock_slot(self, slot_index: int) -> dict[str, Any]:
        self.locked_slots.pop(slot_index, None)
        if 0 <= slot_index < len(self.clips):
            self.clips[slot_index]["locked"] = False
        return {"slot_index": slot_index, "locked": False}

    def replace_slot(
        self,
        slot_index: int,
        new_shot_id: str,
        new_src_start_frame: int,
        new_src_end_exclusive: int,
        *,
        reason: str = "human_local_replace",
        override_lock: bool = False,
    ) -> dict[str, Any]:
        """Replace a single slot cleanly, recomputing ONLY that clip and adjacent transitions."""
        if slot_index < 0 or slot_index >= len(self.clips):
            raise IndexError(f"slot_index out of range: {slot_index}")
        if slot_index in self.locked_slots and not override_lock:
            return {
                "accepted": False,
                "reason": f"slot_locked:{self.locked_slots[slot_index]}",
                "recomputed_clip_indices": [],
                "recomputed_transition_indices": [],
            }
        shot = self.shots_by_id.get(new_shot_id)
        if shot is None:
            return {"accepted": False, "reason": f"unknown_shot_id:{new_shot_id}"}

        cur = self.clips[slot_index]
        if cur.get("keep_ranges") or cur.get("artistic_expression_protected") or cur.get("drum_cut_protected"):
            return {"accepted": False, "reason": "protected_slot"}
        if type(new_src_start_frame) is not int or type(new_src_end_exclusive) is not int:
            return {"accepted": False, "reason": "non_integer_frame_bounds"}
        if (str(shot.get("annotations", {}).get("visual_audit_status", "")).lower().startswith("rejected")
                or shot.get("letterbox_bars_misread")
                or new_src_start_frame < shot["use_in_frame"]
                or new_src_end_exclusive > shot["use_out_frame_excl"]):
            return {"accepted": False, "reason": "outside_audited_range_or_rejected"}
        needed = int(cur["frames"])
        if (new_src_end_exclusive - new_src_start_frame) != needed:
            return {
                "accepted": False,
                "reason": f"frame_count_mismatch:expected_{needed}_got_{new_src_end_exclusive - new_src_start_frame}",
            }
        if new_src_start_frame < shot["true_cut_in_frame"] or new_src_end_exclusive > shot["true_cut_out_frame_excl"]:
            return {
                "accepted": False,
                "reason": (
                    f"out_of_bounds:[{new_src_start_frame},{new_src_end_exclusive}) "
                    f"outside [{shot['true_cut_in_frame']},{shot['true_cut_out_frame_excl']})"
                ),
            }

        # Check source-interval overlap against all OTHER slots
        new_src_id = shot["source_id"]
        for i, other in enumerate(self.clips):
            if i == slot_index or other.get("shot_id") is None:
                continue
            if other.get("source_id") == new_src_id:
                if _intervals_overlap(
                    new_src_start_frame,
                    new_src_end_exclusive,
                    int(other["src_start_frame"]),
                    int(other["src_end_exclusive"]),
                ):
                    return {
                        "accepted": False,
                        "reason": f"source_interval_overlap_with_slot_{i}({other['shot_id']})",
                    }

        # Push snapshot before mutating for reversible rollback
        self.history.append({
            "clips": copy.deepcopy(self.clips),
            "transitions": copy.deepcopy(self.transitions),
            "locked_slots": copy.deepcopy(self.locked_slots),
        })

        updated = copy.deepcopy(cur)
        updated["shot_id"] = new_shot_id
        updated["source_id"] = new_src_id
        updated["src_start_frame"] = int(new_src_start_frame)
        updated["src_end_exclusive"] = int(new_src_end_exclusive)
        updated["annotations"] = copy.deepcopy(shot["annotations"])
        updated["replace_reason"] = str(reason)
        updated["clip_fingerprint"] = self._clip_fingerprint(updated)
        self.clips[slot_index] = updated

        recomputed_transitions: list[int] = []
        for t_idx in (slot_index - 1, slot_index):
            if 0 <= t_idx < len(self.transitions):
                prev_gen = int(self.transitions[t_idx].get("recompute_gen", 0))
                nt = self._build_transition(t_idx)
                nt["recompute_gen"] = prev_gen + 1
                self.transitions[t_idx] = nt
                recomputed_transitions.append(t_idx)

        reused_clips = [i for i in range(len(self.clips)) if i != slot_index]
        rec = {
            "accepted": True,
            "slot_index": slot_index,
            "old_shot_id": cur.get("shot_id"),
            "new_shot_id": new_shot_id,
            "recomputed_clip_indices": [slot_index],
            "reused_clip_indices": reused_clips,
            "recomputed_transition_indices": recomputed_transitions,
            "history_depth": len(self.history),
        }
        self.revision_log.append(rec)
        return rec

    def rollback(self, steps: int = 1) -> dict[str, Any]:
        if steps <= 0 or steps > len(self.history):
            return {"rolled_back": False, "reason": "insufficient_history", "history_depth": len(self.history)}
        snap = None
        for _ in range(steps):
            snap = self.history.pop()
        assert snap is not None
        self.clips = snap["clips"]
        self.transitions = snap["transitions"]
        self.locked_slots = snap["locked_slots"]
        return {"rolled_back": True, "steps": steps, "history_depth": len(self.history)}

    def export_json(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": "1.8.5",
            "fps": self.fps,
            "clips": self.clips,
            "transitions": self.transitions,
            "locked_slots": {str(k): v for k, v in self.locked_slots.items()},
            "revision_log": self.revision_log,
        }
        p.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return p

    def export_csv(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        fields = [
            "slot_index", "section", "first", "exclusive_end", "frames",
            "shot_id", "source_id", "src_start_frame", "src_end_exclusive",
            "locked", "action_delivery_mode",
        ]
        with p.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            for c in self.clips:
                w.writerow(c)
        return p


def _read_csv_rows(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def validate_paper_edit_structure(
    plan_a_rows: list[dict[str, Any]],
    *,
    plan_b_rows: list[dict[str, Any]] | None = None,
    segments_rows: list[dict[str, Any]] | None = None,
    shots_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Domain-agnostic structural validator for half-open frame-indexed paper-edit tables.

    Verifies:
      - Contiguous half-open [first, exclusive_end) coverage with zero gaps/overlaps
      - Source bounds against shots catalog (if supplied)
      - Zero source-frame overlap within the same (film/source_id) across picture rows
      - Plan A vs Plan B diff localization and audio sample-interval invariance
      - Music-aligned segment consistency (including continuous shots spanning a music boundary)
    """
    errors: list[str] = []

    def _check_plan(rows: list[dict[str, Any]], label: str) -> dict[str, Any]:
        plan_errors: list[str] = []
        cursor = 0
        used_by_src: dict[str, list[tuple[int, int, str, int]]] = {}
        shots_map = {}
        if not rows:
            plan_errors.append(f"{label}: empty_plan")
        last_sample = None
        check_audio = any("sample_in_48k" in r or "sample_end_excl_48k" in r for r in rows)
        for sr in shots_rows or []:
            if str(sr["shot_id"]) in shots_map:
                plan_errors.append(f"{label}: duplicate_shot_id")
            shots_map[str(sr["shot_id"])] = sr

        for idx, r in enumerate(rows):
            f0 = int(r["first"])
            f1 = int(r["exclusive_end"])
            fr = int(r["frames"])
            if f1 - f0 != fr or fr <= 0:
                plan_errors.append(f"{label}[{idx}]: bad_frames ({f0}..{f1} != {fr})")
            if f0 != cursor:
                plan_errors.append(f"{label}[{idx}]: gap_or_overlap expected_first={cursor} got={f0}")
            cursor = f1

            sid = str(r.get("source_id") or r.get("film") or "primary")
            shot_id = str(r.get("shot_id", ""))
            s0 = int(r["src_start_frame"])
            s1 = int(r["src_end_exclusive"])
            if s1 - s0 != fr:
                plan_errors.append(f"{label}[{idx}]({shot_id}): src_span_{s1 - s0}_ne_output_{fr}")

            if s0 < 0:
                plan_errors.append(f"{label}[{idx}]: negative_source_frame")
            if check_audio:
                try:
                    start, end = int(r["sample_in_48k"]), int(r["sample_end_excl_48k"])
                    if start < 0 or end <= start or (last_sample is not None and last_sample != start):
                        plan_errors.append(f"{label}[{idx}]: audio_gap_or_overlap")
                    last_sample = end
                except (KeyError, ValueError, TypeError):
                    plan_errors.append(f"{label}[{idx}]: missing_audio_sample_range")
            if shots_rows is not None and shot_id not in shots_map:
                plan_errors.append(f"{label}[{idx}]: unknown_shot_id:{shot_id}")
            # Check bounds against shots catalog if supplied
            if shot_id in shots_map:
                cat = shots_map[shot_id]
                catalog_source = cat.get("source_id") or cat.get("film")
                if catalog_source and str(catalog_source) != sid:
                    plan_errors.append(f"{label}[{idx}]: wrong_source:{shot_id}")
                c_in = int(cat["true_cut_in_frame"])
                c_out = int(cat["true_cut_out_frame_excl"])
                u_in = int(cat["use_in_frame"])
                u_out = int(cat["use_out_frame_excl"])
                if s0 < c_in or s1 > c_out:
                    plan_errors.append(f"{label}[{idx}]({shot_id}): src_oob_true_cut [{s0},{s1}) outside [{c_in},{c_out})")
                if s0 < u_in or s1 > u_out:
                    plan_errors.append(f"{label}[{idx}]({shot_id}): src_oob_usable [{s0},{s1}) outside [{u_in},{u_out})")

            # Check overlap against already-used source intervals in the same source
            for p0, p1, p_shot, p_idx in used_by_src.get(sid, []):
                if _intervals_overlap(s0, s1, p0, p1):
                    plan_errors.append(
                        f"{label}[{idx}]({shot_id} {sid}[{s0},{s1})) overlaps "
                        f"[{p_idx}]({p_shot} {sid}[{p0},{p1}))"
                    )
            used_by_src.setdefault(sid, []).append((s0, s1, shot_id, idx))

        return {
            "label": label,
            "picture_interval_count": len(rows),
            "total_frames": cursor,
            "errors": plan_errors,
            "ok": len(plan_errors) == 0,
        }

    a_res = _check_plan(plan_a_rows, "plan_a")
    errors.extend(a_res["errors"])

    ab_diff: dict[str, Any] | None = None
    b_res: dict[str, Any] | None = None
    if plan_b_rows is not None:
        b_res = _check_plan(plan_b_rows, "plan_b")
        errors.extend(b_res["errors"])
        diff_rows: list[dict[str, Any]] = []
        audio_diffs: list[dict[str, Any]] = []
        if len(plan_a_rows) != len(plan_b_rows):
            errors.append(f"plan_ab_row_count_mismatch:{len(plan_a_rows)}_vs_{len(plan_b_rows)}")
        else:
            for idx, (ra, rb) in enumerate(zip(plan_a_rows, plan_b_rows)):
                a_key = (int(ra["first"]), int(ra["exclusive_end"]), str(ra["shot_id"]),
                         int(ra["src_start_frame"]), int(ra["src_end_exclusive"]))
                b_key = (int(rb["first"]), int(rb["exclusive_end"]), str(rb["shot_id"]),
                         int(rb["src_start_frame"]), int(rb["src_end_exclusive"]))
                a_key += (ra.get("film") or ra.get("source_id"),)
                b_key += (rb.get("film") or rb.get("source_id"),)
                if a_key != b_key:
                    diff_rows.append({
                        "row_index": idx,
                        "first": int(ra["first"]),
                        "exclusive_end": int(ra["exclusive_end"]),
                        "plan_a_shot_id": str(ra["shot_id"]),
                        "plan_b_shot_id": str(rb["shot_id"]),
                    })
                keys = ("sample_in_48k", "sample_end_excl_48k")
                if any(str(ra.get(key, "")) != str(rb.get(key, "")) for key in keys):
                    audio_diffs.append({"row_index": idx})
        if a_res["total_frames"] != b_res["total_frames"]:
            errors.append("plan_ab_duration_mismatch")
        if audio_diffs:
            errors.append("plan_ab_audio_range_mismatch")
        audio_available = bool(plan_a_rows and plan_b_rows and
                               all(r.get(key) not in ("", None) for r in [*plan_a_rows, *plan_b_rows]
                                   for key in ("sample_in_48k", "sample_end_excl_48k")))
        ab_diff = {
            "total_frames_match": a_res["total_frames"] == b_res["total_frames"],
            "differing_rows": diff_rows,
            "differing_frame_ranges": [[d["first"], d["exclusive_end"]] for d in diff_rows],
            "audio_sample_ranges_identical": not audio_diffs if audio_available else None,
            "audio_diffs": audio_diffs,
        }

    seg_res: dict[str, Any] | None = None
    if segments_rows is not None:
        # Separate primary full-song segments from optional control rows (e.g., B_only_shot1_control)
        primary_segs = [r for r in segments_rows if "control" not in str(r.get("plan", "")).lower()]
        control_segs = [r for r in segments_rows if "control" in str(r.get("plan", "")).lower()]
        seg_errors: list[str] = []
        cursor = 0
        continuous_cross_boundary: list[dict[str, Any]] = []
        for idx, r in enumerate(primary_segs):
            f0, f1, fr = int(r["first"]), int(r["exclusive_end"]), int(r["frames"])
            if f0 != cursor or fr <= 0 or (f1 - f0) != fr:
                seg_errors.append(f"segment[{idx}]: non_contiguous ({f0}..{f1}, expected {cursor})")
            cursor = f1
            if idx > 0:
                prev = primary_segs[idx - 1]
                if (
                    str(prev["shot_id"]) == str(r["shot_id"])
                    and str(prev.get("film", prev.get("source_id", ""))) == str(r.get("film", r.get("source_id", "")))
                    and int(prev["src_end_exclusive"]) == int(r["src_start_frame"])
                    and str(prev["section"]) != str(r["section"])
                ):
                    continuous_cross_boundary.append({
                        "shot_id": str(r["shot_id"]),
                        "boundary_frame": f0,
                        "from_section": str(prev["section"]),
                        "to_section": str(r["section"]),
                        "source_frame_continuous": True,
                    })
        if cursor != a_res["total_frames"]:
            seg_errors.append(f"segments_total_frames_{cursor}_ne_plan_a_{a_res['total_frames']}")
        errors.extend(seg_errors)
        seg_res = {
            "primary_music_segment_count": len(primary_segs),
            "control_segment_count": len(control_segs),
            "total_frames": cursor,
            "continuous_shots_crossing_music_boundary": continuous_cross_boundary,
            "errors": seg_errors,
            "ok": len(seg_errors) == 0,
        }

    return {
        "schema_version": "1.8.5",
        "ok": len(errors) == 0,
        "errors": errors,
        "plan_a": a_res,
        "plan_b": b_res,
        "ab_diff": ab_diff,
        "segments": seg_res,
    }


def _main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="editorial_planner.py",
        description="Anime MAD Editor v1.8.5 — Shot annotations, 5 paper-edits, local revisions & structural audit.",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate-paper-edit", help="Validate CSV paper-edit structure (Plan A/B, segments, shots).")
    p_val.add_argument("--plan-a", required=True)
    p_val.add_argument("--plan-b", default=None)
    p_val.add_argument("--segments", default=None)
    p_val.add_argument("--shots", default=None)
    p_val.add_argument("--out", default=None)

    p_gen = sub.add_parser("generate-plans", help="Generate 5 traceable paper-edits from shots + slots JSON.")
    p_gen.add_argument("--shots", required=True)
    p_gen.add_argument("--slots", required=True)
    p_gen.add_argument("--out", required=True)

    args = ap.parse_args(argv)
    if args.cmd == "validate-paper-edit":
        res = validate_paper_edit_structure(
            _read_csv_rows(args.plan_a),
            plan_b_rows=_read_csv_rows(args.plan_b) if args.plan_b else None,
            segments_rows=_read_csv_rows(args.segments) if args.segments else None,
            shots_rows=_read_csv_rows(args.shots) if args.shots else None,
        )
        txt = json.dumps(res, indent=2, ensure_ascii=False)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(txt, encoding="utf-8")
        print(txt)
        return 0 if res["ok"] else 1

    if args.cmd == "generate-plans":
        shots_data = json.loads(Path(args.shots).read_text(encoding="utf-8"))
        slots_data = json.loads(Path(args.slots).read_text(encoding="utf-8"))
        res = generate_paper_edits(slots_data, shots_data)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({"ok": True, "diffs": len(res["plan_diffs"]), "out": args.out}, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(_main())
