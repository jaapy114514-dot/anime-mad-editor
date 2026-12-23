"""Sentence-Level Subtitle Layout Candidates with Temporal Avoidance & Intra-Cue Stability (v1.7.0-rc.1).

Strictly non-destructive & opt-in:
  - Avoids subject eyes, mouth, hands, key objects, original hard-coded subtitles, safe-area edges,
    bilingual line collisions, and vertical punctuation (`tategaki`).
  - NEVER fabricates automatic face/body detection: when no reliable subject annotations exist,
    accepts manual rectangles / keyframe trajectories (`manual_avoid_tracks`) and marks source honestly.
  - Emits 3 comparable candidates (`keep_original`, `reposition_avoidance`, `adjust_weight_outline`)
    with explicit before/after overlap & visual cost metrics.
  - Enforces intra-cue stability lock (zero per-frame color flip, zero per-frame pixel jitter).
  - Writes a revised subtitle plan ONLY when explicitly chosen by the user (`apply_layout_selection`).
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys
from typing import Any

import timebase

LAYOUT_ENGINE_VERSION = "1.7.0-rc.1"

VERTICAL_PUNCT_MAP = {
    "「": "﹁", "」": "﹂", "『": "﹃", "』": "﹄",
    "（": "︵", "）": "︶", "—": "︱", "…": "⋮",
    "ー": "丨", "〜": "⌇",
}

DEFAULT_SAFE_MARGINS = {"left": 0.05, "right": 0.05, "top": 0.06, "bottom": 0.06}

ZONE_RECTS_NORM: dict[str, tuple[float, float, float, float]] = {
    "bottom_cinema": (0.10, 0.80, 0.90, 0.93),
    "top_sky_strip": (0.10, 0.07, 0.90, 0.19),
    "right_tategaki": (0.85, 0.10, 0.95, 0.86),
    "left_tategaki": (0.05, 0.10, 0.15, 0.86),
}

PRIORITY_WEIGHTS: dict[str, float] = {
    "eyes": 5.0,
    "mouth": 4.0,
    "hands": 3.0,
    "key_object": 3.5,
    "original_subtitle": 4.5,
    "manual_avoid": 4.0,
}


def _rect_iou_and_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> tuple[float, float]:
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
    area_a = max(1e-9, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1e-9, (b[2] - b[0]) * (b[3] - b[1]))
    union = max(1e-9, area_a + area_b - inter)
    return inter / area_a, inter / union


def interpolate_avoid_boxes_over_cue(
    tracks: list[dict] | None,
    cue_start: float,
    cue_end: float,
    samples: int = 5,
) -> list[dict]:
    """Sample manual or provided temporal avoidance rectangles across [cue_start, cue_end]."""
    if not tracks:
        return []
    ts = [cue_start + (cue_end - cue_start) * i / max(1, samples - 1) for i in range(samples)]
    boxes: list[dict] = []
    for tr in tracks:
        kind = str(tr.get("kind") or "manual_avoid")
        if "keyframes" in tr and tr["keyframes"]:
            kfs = sorted(tr["keyframes"], key=lambda k: float(k["t"]))
            for t in sorted(set(ts + [float(k["t"]) for k in kfs if cue_start <= float(k["t"]) < cue_end])):
                if t < float(kfs[0]["t"]) - 1e-6 or t > float(kfs[-1]["t"]) + 1e-6:
                    continue
                if len(kfs) == 1 or t <= float(kfs[0]["t"]):
                    bx = [float(v) for v in kfs[0]["box_norm"]]
                elif t >= float(kfs[-1]["t"]):
                    bx = [float(v) for v in kfs[-1]["box_norm"]]
                else:
                    bx = [float(v) for v in kfs[0]["box_norm"]]
                    for k0, k1 in zip(kfs, kfs[1:]):
                        t0, t1 = float(k0["t"]), float(k1["t"])
                        if t0 <= t <= t1:
                            u = (t - t0) / max(1e-9, t1 - t0)
                            bx = [float(a) * (1.0 - u) + float(b) * u for a, b in zip(k0["box_norm"], k1["box_norm"])]
                            break
                boxes.append({"kind": kind, "t": round(t, 4), "box_norm": tuple(bx)})
        elif "box_norm" in tr:
            t0 = float(tr.get("start", cue_start))
            t1 = float(tr.get("end", cue_end))
            if t1 > cue_start and t0 < cue_end:
                bx = tuple(float(v) for v in tr["box_norm"])
                boxes.append({"kind": kind, "t": round((max(t0, cue_start) + min(t1, cue_end)) * 0.5, 4), "box_norm": bx})
    return boxes


def _check_safe_area_and_bilingual(
    zone_rect: tuple[float, float, float, float],
    zone_name: str,
    cue: dict,
    safe_margins: dict[str, float],
) -> dict:
    x0, y0, x1, y1 = zone_rect
    safe_ok = (
        x0 >= safe_margins["left"] - 1e-6
        and x1 <= 1.0 - safe_margins["right"] + 1e-6
        and y0 >= safe_margins["top"] - 1e-6
        and y1 <= 1.0 - safe_margins["bottom"] + 1e-6
    )
    langs = cue.get("langs") or {}
    active_langs = [k for k, v in langs.items() if str(v or "").strip()]
    is_bilingual = len(active_langs) >= 2
    is_vertical = "tategaki" in zone_name
    text_all = "".join(str(langs.get(k, "")) for k in active_langs)
    punct_needed = [ch for ch in VERTICAL_PUNCT_MAP if ch in text_all] if is_vertical else []
    min_bilingual_gap_px_1080 = 14 if is_bilingual else 0
    return {
        "safe_area_ok": safe_ok,
        "edge_clearance_norm": round(min(x0, 1.0 - x1, y0, 1.0 - y1), 4),
        "is_bilingual": is_bilingual,
        "bilingual_line_spacing_px_1080": min_bilingual_gap_px_1080,
        "vertical_layout": is_vertical,
        "vertical_punct_mapped": {ch: VERTICAL_PUNCT_MAP[ch] for ch in punct_needed},
    }


def _score_zone(
    zone_name: str,
    avoid_boxes: list[dict],
    cue: dict,
    safe_margins: dict[str, float],
    orig_zone: str,
    prev_zone: str | None = None,
) -> dict:
    rect = ZONE_RECTS_NORM[zone_name]
    weighted_pen = 0.0
    hits: list[dict] = []
    max_ov = 0.0
    for ab in avoid_boxes:
        ov_frac, iou = _rect_iou_and_overlap(rect, ab["box_norm"])
        if ov_frac > 1e-4:
            w = PRIORITY_WEIGHTS.get(ab["kind"], 3.0)
            weighted_pen += ov_frac * w
            max_ov = max(max_ov, ov_frac)
            hits.append({"kind": ab["kind"], "t": ab["t"], "overlap_fraction": round(ov_frac, 4), "iou": round(iou, 4)})
    geo = _check_safe_area_and_bilingual(rect, zone_name, cue, safe_margins)
    if not geo["safe_area_ok"]:
        weighted_pen += 5.0
    # Continuity penalty when switching away from previous cue column unnecessarily
    continuity_cost = 0.0 if (prev_zone is None or prev_zone == zone_name) else 0.35
    return {
        "zone": zone_name,
        "box_norm": list(rect),
        "max_avoid_overlap_fraction": round(max_ov, 4),
        "avoid_hits": hits,
        "weighted_collision_cost": round(weighted_pen, 4),
        "continuity_cost": continuity_cost,
        "total_cost": round(weighted_pen + continuity_cost, 4),
        **geo,
    }


def generate_sentence_layout_candidates(
    cues: list[dict],
    *,
    manual_avoid_tracks: list[dict] | None = None,
    readability_cues: dict[str, dict] | None = None,
    safe_margins: dict[str, float] | None = None,
    locked_cue_ids: set[str] | None = None,
    keep_ranges: list[dict] | None = None,
) -> dict:
    """Generate 3 traceable, intra-cue-stable layout options per cue without mutating source cues."""
    margins = dict(DEFAULT_SAFE_MARGINS)
    if safe_margins:
        margins.update(safe_margins)
    has_manual = bool(manual_avoid_tracks)
    prev_selected_zone: str | None = None
    out_cues: list[dict] = []

    for idx, cue in enumerate(cues):
        cid = str(cue.get("id", f"cue_{idx}"))
        c0, c1 = float(cue.get("start", 0.0)), float(cue.get("end", 0.0))
        orig_zone = str((cue.get("layout_info") or {}).get("layout_zone") or cue.get("layout") or "bottom_cinema")
        if orig_zone not in ZONE_RECTS_NORM:
            orig_zone = "bottom_cinema"
        orig_stroke = int(cue.get("stroke_width", 2))
        orig_weight = int(cue.get("font_weight", 500))

        avoid_boxes = interpolate_avoid_boxes_over_cue(manual_avoid_tracks, c0, c1)
        orig_eval = _score_zone(orig_zone, avoid_boxes, cue, margins, orig_zone, prev_selected_zone)

        # Evaluate alternative zones for `reposition_avoidance`
        alt_evals = [
            _score_zone(z, avoid_boxes, cue, margins, orig_zone, prev_selected_zone)
            for z in ZONE_RECTS_NORM
            if z != orig_zone
        ]
        # A vertical rail must be drawable by the actual renderer.
        langs = cue.get("langs") or cue
        lang = cue.get("primary_lang") or next((k for k in ("ja","zh","en") if langs.get(k)), "zh")
        if lang == "en" or len(str(langs.get(lang, ""))) > 20:
            alt_evals = [e for e in alt_evals if "tategaki" not in e["zone"]]
        if cue.get("reserve_bottom"):
            alt_evals = [e for e in alt_evals if e["zone"] != "bottom_cinema"]
        if not alt_evals:
            alt_evals = [orig_eval]
        alt_evals.sort(key=lambda d: (d["weighted_collision_cost"], d["total_cost"], d["zone"]))
        best_alt = alt_evals[0]

        # Option 1: keep_original
        opt_keep = {
            "option_id": "keep_original",
            "label": "原位保持",
            "zone": orig_zone,
            "stroke_width": orig_stroke,
            "font_weight": orig_weight,
            "intra_cue_stable": True,
            "per_frame_color_flip": False,
            "per_frame_pixel_jitter": False,
            "before_cost": orig_eval["total_cost"],
            "after_cost": orig_eval["total_cost"],
            "collision_delta": 0.0,
            "tradeoff": "Zero layout disruption; retains original collision/contrast risks if any.",
            "metrics": orig_eval,
        }

        # Option 2: reposition_avoidance (strictly locked to one static zone for the entire cue!)
        opt_repo = {
            "option_id": "reposition_avoidance",
            "label": "换位避让",
            "zone": best_alt["zone"],
            "stroke_width": orig_stroke,
            "font_weight": orig_weight,
            "intra_cue_stable": True,
            "per_frame_color_flip": False,
            "per_frame_pixel_jitter": False,
            "before_cost": orig_eval["total_cost"],
            "after_cost": best_alt["total_cost"],
            "collision_delta": round(best_alt["weighted_collision_cost"] - orig_eval["weighted_collision_cost"], 4),
            "tradeoff": (
                f"Moves sentence statically from {orig_zone} -> {best_alt['zone']} at cue boundary only; "
                f"collision cost {orig_eval['weighted_collision_cost']} -> {best_alt['weighted_collision_cost']} "
                f"(eye-travel shift cost +{best_alt['continuity_cost']})."
            ),
            "metrics": best_alt,
        }

        # Option 3: adjust_weight_outline (keeps column steady, boosts legibility weight/contour)
        rd_info = (readability_cues or {}).get(cid) or {}
        new_stroke = max(orig_stroke, min(6, max(orig_stroke + 2, 3)))
        new_weight = max(orig_weight, min(800, max(orig_weight + 150, 650)))
        if rd_info.get("affected_frames_mobile_360w",0) > 1:
            new_weight = max(new_weight,800)
        opt_weight = {
            "option_id": "adjust_weight_outline",
            "label": "调整字重与轮廓",
            "zone": orig_zone,
            "stroke_width": new_stroke,
            "font_weight": new_weight,
            "intra_cue_stable": True,
            "per_frame_color_flip": False,
            "per_frame_pixel_jitter": False,
            "before_cost": orig_eval["total_cost"],
            "after_cost": orig_eval["total_cost"],
            "collision_delta": 0.0,
            "tradeoff": (
                f"Preserves {orig_zone} anchor; increases stroke {orig_stroke}->{new_stroke}px and weight "
                f"{orig_weight}->{new_weight} for 360px legibility (does not resolve direct eye/subtitle overlap; "
                f"slight increase in visual heaviness)."
            ),
            "readability_trigger": rd_info.get("status_mobile_360w") or rd_info.get("status_native") or "none_supplied",
            "metrics": orig_eval,
        }

        rec = timebase.make_evidence_record(
            source="subtitle_layout",
            object_id=cid,
            suggestion_type="sentence_layout_candidates",
            proposed_value={
                "recommended_preview_only": (
                    "reposition_avoidance" if best_alt["weighted_collision_cost"] + 0.5 < orig_eval["weighted_collision_cost"]
                    else ("adjust_weight_outline" if rd_info.get("status_mobile_360w") == "review" else "keep_original")
                ),
                "options": [opt_keep, opt_repo, opt_weight],
            },
            output_interval={"start_s": c0, "end_s": c1},
            observation_mode="manual_avoid_tracks" if has_manual else "geometry_safe_area_only",
            confidence_range=None,
            missing_items=[] if has_manual else ["subject_avoid_annotations_not_provided"],
            rationale="Non-destructive 3-option sentence layout comparison; requires explicit selection to write.",
        )
        rec = timebase.enforce_priority_constraints(
            rec,
            locked_ids=locked_cue_ids,
            keep_ranges=keep_ranges,
        )
        prev_selected_zone = orig_zone
        out_cues.append({
            "cue_id": cid,
            "start": c0,
            "end": c1,
            "orig_zone": orig_zone,
            "intra_cue_stability_enforced": True,
            "blocked_by_priority_constraint": rec["blocked_by_priority_constraint"],
            "constraint_reasons": rec["constraint_reasons"],
            "options": [opt_keep, opt_repo, opt_weight],
            "evidence": rec,
        })

    return {
        "schema": "subtitle_layout_candidates.v1",
        "version": LAYOUT_ENGINE_VERSION,
        "subject_annotations_source": "manual_tracks" if has_manual else "none_manual_required",
        "auto_mutation_applied": False,
        "cues": out_cues,
    }


def apply_layout_selection(
    cues: list[dict],
    candidates_report: dict,
    selections: dict[str, str],
) -> dict:
    """Explicitly apply user-chosen option_id per cue_id, honoring priority locks and returning a new plan."""
    cand_map = {str(c["cue_id"]): c for c in candidates_report.get("cues", [])}
    new_cues = copy.deepcopy(cues)
    applied_log: list[dict] = []
    skipped_locked: list[dict] = []

    for idx, cue in enumerate(new_cues):
        cid = str(cue.get("id", f"cue_{idx}"))
        chosen = selections.get(cid)
        if not chosen or cid not in cand_map:
            continue
        centry = cand_map[cid]
        if any(cue.get(k) for k in ("locked", "artistic_expression_protected", "intentional_negative_space", "user_locked")):
            skipped_locked.append({"cue_id": cid, "requested": chosen, "reasons": ["current_cue_locked"]})
            continue
        if (any(k in centry and centry[k] != cue.get(k) for k in ("start","end"))
                or cue.get("keep_ranges") or cue.get("role") == "accent"):
            skipped_locked.append({"cue_id":cid,"requested":chosen,"reasons":["stale_or_protected"]})
            continue
        if centry.get("blocked_by_priority_constraint"):
            skipped_locked.append({"cue_id": cid, "requested": chosen, "reasons": centry["constraint_reasons"]})
            continue
        opt = next((o for o in centry["options"] if o["option_id"] == chosen), None)
        if opt is None:
            raise ValueError(f"Unknown option_id {chosen!r} for cue {cid!r}")
        if chosen == "keep_original":
            continue
        if chosen == "reposition_avoidance":
            zone = opt["zone"]
            if zone == centry.get("orig_zone"):
                continue
            vertical = "tategaki" in zone
            cue["layout"] = zone
            cue["transform"] = "tategaki" if vertical else "none"
            if isinstance(cue.get("layout_info"), dict):
                anchor = {"bottom_cinema": [.50,.865], "top_sky_strip": [.50,.095],
                          "left_tategaki": [.085,.45], "right_tategaki": [.915,.45]}[zone]
                cue["layout_info"].update(layout_zone=zone, anchor_norm=anchor,
                                          orientation="vertical" if vertical else "horizontal")
        elif chosen == "adjust_weight_outline":
            cue["stroke_width"] = opt["stroke_width"]
            cue["font_weight"] = opt["font_weight"]
        cue["intra_cue_stable"] = True
        applied_log.append({"cue_id": cid, "selected_option": chosen, "zone": opt["zone"],
                            "stroke_width": opt["stroke_width"], "font_weight": opt["font_weight"]})

    return {
        "schema": "subtitle_layout_applied.v1",
        "version": LAYOUT_ENGINE_VERSION,
        "applied_count": len(applied_log),
        "skipped_locked_count": len(skipped_locked),
        "applied": applied_log,
        "skipped_locked": skipped_locked,
        "cues": new_cues,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Sentence-level subtitle layout candidate generator (opt-in)")
    ap.add_argument("--lyrics", type=Path, required=True)
    ap.add_argument("--avoid-tracks", type=Path, default=None, help="Optional manual avoid rectangles/trajectories JSON")
    ap.add_argument("--readability-json", type=Path, default=None, help="Optional local_contrast_review.json")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--apply-choice", type=Path, default=None, help="Optional explicit {cue_id: option_id} JSON to emit revised plan")
    ns = ap.parse_args(argv)

    lyr = json.loads(ns.lyrics.read_text("utf-8"))
    cues = list(lyr.get("cues") or [])
    tracks = json.loads(ns.avoid_tracks.read_text("utf-8")) if ns.avoid_tracks else None
    rd_map = None
    if ns.readability_json and ns.readability_json.is_file():
        rd = json.loads(ns.readability_json.read_text("utf-8"))
        rd_map = {str(c.get("cue_id", i)): c for i, c in enumerate(rd.get("cues") or [])}

    rep = generate_sentence_layout_candidates(cues, manual_avoid_tracks=tracks, readability_cues=rd_map)
    ns.out.mkdir(parents=True, exist_ok=True)
    (ns.out / "layout_candidates.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if ns.apply_choice:
        sel = json.loads(ns.apply_choice.read_text("utf-8"))
        applied = apply_layout_selection(cues, rep, sel)
        (ns.out / "lyrics_revised_selected.json").write_text(json.dumps(applied, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"cues": len(rep["cues"]), "applied": bool(ns.apply_choice)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
