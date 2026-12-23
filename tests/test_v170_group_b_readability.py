"""Group B tests: 6-way failure taxonomy, grapheme aggregation, reading-time risk, layout candidates & offline reviewer."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

import numpy as np

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "anime-mad-editor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import local_readability as lr
import preview_server
import subtitle_layout


class TestV170GroupBReadabilityAndLayout(unittest.TestCase):

    def test_01_six_failure_categories_and_global_p90_hint_only(self):
        # 1) Isoluminant colored background (saturated red fg on isoluminant saturated green/gray bg!)
        # Green (0, 128, 0) has BT.709 Y ≈ 0.154; Red (215, 0, 0) has BT.709 Y ≈ 0.145 -> near-identical luma, huge chroma delta!
        bg_iso = np.full((120, 400, 3), (0, 130, 0), dtype=np.uint8)
        ov_iso = np.zeros((120, 400, 4), dtype=np.uint8)
        ov_iso[30:80, 100:200] = (218, 0, 0, 255)
        reg_iso = [{"region_id": "ISO", "bbox": (100, 30, 200, 80), "mask_space": "bbox_local",
                    "core_mask": np.ones((50, 100), dtype=bool), "ink_polarity": "light_on_dark"}]
        r_iso = lr.evaluate_overlay_on_frame(bg_iso, ov_iso, (100, 30, 200, 80), "light_on_dark", regions=reg_iso)
        self.assertEqual(r_iso["status"], "review")
        self.assertEqual(r_iso["native"]["regions"][0]["failure_category"], "isoluminant_colored_bg")
        self.assertTrue(r_iso["native"]["global_p90_hint_only"]["hint_only"])
        self.assertTrue(r_iso["native"]["global_p90_hint_only"]["auto_ink_mutation_forbidden"])

        # 2) Foreground occlusion -> fg_occlusion
        bg_dark = np.full((120, 400, 3), 15, dtype=np.uint8)
        ov_w = np.zeros((120, 400, 4), dtype=np.uint8)
        ov_w[30:80, 100:200] = (255, 255, 255, 255)
        matte = np.zeros((120, 400), dtype=np.float32)
        matte[30:80, 100:200] = 0.90
        r_occ = lr.evaluate_overlay_on_frame(bg_dark, ov_w, (100, 30, 200, 80), "light_on_dark", regions=reg_iso, fg_matte=matte)
        self.assertEqual(r_occ["native"]["regions"][0]["failure_category"], "fg_occlusion")

        # 3) Shadow-only halo distinguished from crisp outline
        sh_only = np.zeros((120, 400, 4), dtype=np.uint8)
        sh_only[25:85, 95:205] = (0, 0, 0, 180)
        r_sh = lr.evaluate_overlay_on_frame(
            np.full((120, 400, 3), 235, dtype=np.uint8), ov_w, (100, 30, 200, 80), "light_on_dark",
            regions=reg_iso, core_rgba=ov_w, shadow_rgba=sh_only,
        )
        self.assertTrue(r_sh["native"]["regions"][0]["shadow_only_no_crisp_outline"])

    def test_02_grapheme_fragment_aggregation_and_short_exposure_reading_risk(self):
        # 1) Grapheme with 1 main passing stroke (80px) + 1 tiny AA dot (1px failing) -> significant stroke governs
        regs = [
            {"region_id": "g0_a", "cluster_index": 0, "lang": "ja", "line_role": "primary", "text_span": "夏",
             "core_pixels": 80, "bbox_canvas": [10, 10, 30, 30], "contrast_ratio": 8.5, "status": "pass", "failure_category": "none"},
            {"region_id": "g0_dot", "cluster_index": 0, "lang": "ja", "line_role": "primary", "text_span": "夏",
             "core_pixels": 1, "bbox_canvas": [31, 10, 32, 11], "contrast_ratio": 1.2, "status": "review", "failure_category": "thin_stroke"},
        ]
        agg = lr.aggregate_grapheme_fragments(regs, min_significant_px=3)
        self.assertEqual(agg["grapheme_count"], 1)
        self.assertEqual(agg["overall_status"], "pass")
        self.assertEqual(agg["graphemes"][0]["ignored_tiny_aa_fragments"], 1)

        # 2) Conversely, 1 significant failing stroke (30px) + 1 significant passing stroke (40px) -> MUST review!
        regs2 = [
            {"region_id": "g1_a", "cluster_index": 1, "lang": "ja", "line_role": "primary", "text_span": "記",
             "core_pixels": 40, "bbox_canvas": [40, 10, 55, 30], "contrast_ratio": 9.0, "status": "pass", "failure_category": "none"},
            {"region_id": "g1_b", "cluster_index": 1, "lang": "ja", "line_role": "primary", "text_span": "記",
             "core_pixels": 30, "bbox_canvas": [56, 10, 70, 30], "contrast_ratio": 1.8, "status": "review", "failure_category": "low_contrast"},
        ]
        agg2 = lr.aggregate_grapheme_fragments(regs2, min_significant_px=3)
        self.assertEqual(agg2["overall_status"], "review")

        # 3) Short-exposure reading-time risk: 2 frames (0.083s) fails reading-time check regardless of high static CR
        rt = lr.assess_reading_time_risk(2.0 / 24.0, "夏の記憶を忘れない", fps=24.0)
        self.assertEqual(rt["status"], "review")
        self.assertIn("short_exposure_reading_risk", rt["reasons"])
        self.assertIn("reading_speed_too_fast", rt["reasons"])
        self.assertTrue(rt["independent_of_static_contrast"])

    def test_03_sentence_layout_candidates_temporal_avoidance_and_explicit_apply(self):
        cues = [
            {"id": "c0", "start": 1.0, "end": 3.0, "layout": "bottom_cinema", "langs": {"ja": "「夏の記憶」", "zh": "夏天的记忆"}},
            {"id": "c1", "start": 3.5, "end": 5.0, "layout": "bottom_cinema", "langs": {"ja": "君の名前", "zh": "你的名字"}},
        ]
        # Manual trajectory: eyes & original hard subtitle occupy bottom zone during c0!
        tracks = [
            {"kind": "original_subtitle", "start": 0.5, "end": 3.2, "box_norm": [0.15, 0.81, 0.85, 0.92]},
            {"kind": "eyes", "keyframes": [{"t": 1.0, "box_norm": [0.35, 0.78, 0.65, 0.88]}, {"t": 3.0, "box_norm": [0.40, 0.78, 0.70, 0.88]}]},
        ]
        rep = subtitle_layout.generate_sentence_layout_candidates(
            cues, manual_avoid_tracks=tracks, locked_cue_ids={"c1"},
        )
        self.assertFalse(rep["auto_mutation_applied"])
        self.assertEqual(rep["subject_annotations_source"], "manual_tracks")
        c0_opts = {o["option_id"]: o for o in rep["cues"][0]["options"]}
        self.assertEqual(set(c0_opts.keys()), {"keep_original", "reposition_avoidance", "adjust_weight_outline"})
        # Reposition reduces collision cost to 0.0 and stays intra-cue stable (no per-frame flip/jitter)
        self.assertLess(c0_opts["reposition_avoidance"]["after_cost"], c0_opts["keep_original"]["after_cost"])
        self.assertTrue(all(o["intra_cue_stable"] and not o["per_frame_color_flip"] and not o["per_frame_pixel_jitter"] for o in c0_opts.values()))

        # Without tracks, must honestly report none_manual_required (never fabricate detection!)
        rep_no = subtitle_layout.generate_sentence_layout_candidates(cues)
        self.assertEqual(rep_no["subject_annotations_source"], "none_manual_required")

        # Explicit selection applies to c0, skips human-locked c1!
        applied = subtitle_layout.apply_layout_selection(cues, rep, {"c0": "reposition_avoidance", "c1": "reposition_avoidance"})
        self.assertEqual(applied["applied_count"], 1)
        self.assertEqual(applied["skipped_locked_count"], 1)
        self.assertEqual(applied["cues"][0]["layout"], c0_opts["reposition_avoidance"]["zone"])
        self.assertEqual(applied["cues"][1]["layout"], "bottom_cinema")

    def test_04_offline_readability_reviewer_html_never_shows_green_pass_for_unknown(self):
        fake_report = {
            "cues": [
                {
                    "cue_id": "cue_ok", "start": 0.0, "end": 2.0,
                    "observation_scope": "final_composited_tap", "sampling_mode": "full_scan",
                    "full_frame_traversal_complete": True,
                    "runtime_unobserved_frame_gaps": [], "uncovered_frame_gaps": [], "timeline_missing_gaps": [],
                    "status_native": "pass", "status_mobile_360w": "pass",
                    "worst_contrast_native": 12.1, "worst_contrast_mobile_360w": 8.4,
                    "reasons": [], "reasons_mobile_360w": [],
                },
                {
                    "cue_id": "cue_gap_unknown", "start": 2.0, "end": 4.0,
                    "observation_scope": "primary_source_only", "sampling_mode": "sampled",
                    "full_frame_traversal_complete": False,
                    "runtime_unobserved_frame_gaps": [[50, 52]], "uncovered_frame_gaps": [], "timeline_missing_gaps": [],
                    "status_native": "sampled_no_risk_found", "status_mobile_360w": "unknown",
                    "worst_contrast_native": 9.0, "worst_contrast_mobile_360w": None,
                    "reasons": ["sampled_only"], "reasons_mobile_360w": ["region_lost_at_mobile_scale"],
                    "reading_time_risk": {"status": "review", "reasons": ["short_exposure_reading_risk"], "cue_duration_s": 0.08, "chars_per_sec": 60.0},
                },
            ]
        }
        with tempfile.TemporaryDirectory() as td:
            out_h = preview_server.build_readability_reviewer_html(Path(td), fake_report)
            body = out_h.read_text("utf-8")
            self.assertNotIn("http://", body)
            self.assertNotIn("https://", body)
            self.assertIn("jumpIssue(-1)", body)
            self.assertIn("jumpIssue(1)", body)
            self.assertIn("setScaleMode('mobile')", body)
            # cue_gap_unknown MUST NOT have badge-pass anywhere inside its card!
            card2 = body.split('id="cue-card-1"', 1)[1].split("</article>", 1)[0]
            self.assertNotIn("badge-pass", card2)
            self.assertIn("badge-unknown", card2)
            self.assertIn("[[50, 52]]", card2)


if __name__ == "__main__":
    unittest.main()
