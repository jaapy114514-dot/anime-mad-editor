"""Group E tests: Shot annotations, pre-filters, boundary event classification,
3 traceable paper-edits, local lock/replace/rollback, EVA structural check & unrelated short-clip generality.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "anime-mad-editor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import editorial_planner as ep


def _synthetic_shots() -> list[dict]:
    return [
        {
            "shot_id": "SYN01", "source_id": "reel_a", "native_fps": 24.0,
            "true_cut_in_frame": 100, "true_cut_out_frame_excl": 340,
            "use_in_frame": 104, "use_out_frame_excl": 336,
            "internal_mean_mae": 0.6,
            "character": "alice", "relationship": "alone", "action": "looking_out",
            "gaze": "right", "entry_dir": "left", "exit_dir": "right",
            "color_light": "warm_dusk", "shot_size": "medium", "negative_space": "high",
            "motif": "window_light", "diegetic_audio_source": "clean_room_tone",
            "visual_audit_status": "approved",
        },
        {
            "shot_id": "SYN02", "source_id": "reel_a", "native_fps": 24.0,
            "true_cut_in_frame": 400, "true_cut_out_frame_excl": 640,
            "use_in_frame": 404, "use_out_frame_excl": 636,
            "internal_mean_mae": 4.2,
            "character": "alice", "relationship": "with_bob", "action": "running_fast",
            "gaze": "right", "entry_dir": "right", "exit_dir": "right",
            "color_light": "bright_day", "shot_size": "wide", "negative_space": "low",
            "motif": "window_light", "diegetic_audio_source": "none_music_only",
            "visual_audit_status": "approved",
        },
        {
            "shot_id": "SYN03", "source_id": "reel_b", "native_fps": 24.0,
            "true_cut_in_frame": 50, "true_cut_out_frame_excl": 350,
            "use_in_frame": 54, "use_out_frame_excl": 346,
            "internal_mean_mae": 0.4,
            "character": "bob", "relationship": "together", "action": "hand_reach",
            "gaze": "left", "entry_dir": "right", "exit_dir": "left",
            "color_light": "cool_blue", "shot_size": "close_up", "negative_space": "open",
            "motif": "sky_reflection", "diegetic_audio_source": "clean_dialogue_stem",
            "visual_audit_status": "approved",
        },
        {
            "shot_id": "SYN04_BAD_LB", "source_id": "reel_b", "native_fps": 24.0,
            "true_cut_in_frame": 500, "true_cut_out_frame_excl": 700,
            "use_in_frame": 504, "use_out_frame_excl": 696,
            "internal_mean_mae": 0.9,
            "letterbox_bars_misread": True,
            "visual_audit_status": "approved",
        },
        {
            "shot_id": "SYN05_SHORT", "source_id": "reel_b", "native_fps": 24.0,
            "true_cut_in_frame": 800, "true_cut_out_frame_excl": 820,
            "use_in_frame": 802, "use_out_frame_excl": 818,
            "internal_mean_mae": 1.0,
            "visual_audit_status": "approved",
        },
    ]


class TestV170GroupEEditorialPlanner(unittest.TestCase):

    def test_01_annotations_keep_unknown_and_prefilter_rejects_invalid_candidates(self):
        raw = {"shot_id": "X1", "source_id": "s1", "use_in_frame": 0, "use_out_frame_excl": 120, "character": "kai"}
        ann = ep.build_shot_annotation(raw)
        self.assertEqual(ann["annotations"]["character"], "kai")
        self.assertEqual(ann["annotations"]["gaze"], "unknown")
        self.assertIn("gaze", ann["missing_fields"])
        self.assertIn("motif", ann["missing_fields"])

        shots = _synthetic_shots()
        res = ep.filter_and_rank_candidates(
            {"slot_index": 0, "frames": 60, "require_dialogue": True},
            shots,
            used_source_intervals=[{"source_id": "reel_a", "src_start_frame": 100, "src_end_exclusive": 340}],
        )
        rej_map = {r["shot_id"]: r["rejection_reasons"] for r in res["rejected"]}
        self.assertIn("SYN01", rej_map)  # overlaps reel_a [100,340)
        self.assertIn("SYN02", rej_map)  # dialogue unavailable
        self.assertIn("SYN04_BAD_LB", rej_map)  # letterbox_misread
        self.assertIn("SYN05_SHORT", rej_map)  # out_of_bounds
        self.assertEqual(res["primary"]["shot_id"], "SYN03")
        self.assertIsNone(res["aesthetic_total_score"])

    def test_02_boundary_classifier_distinguishes_cut_flash_action_and_truncated(self):
        # Truncated search window at edge
        r_trunc = ep.classify_shot_boundary_event([1.0, 2.0, 14.0], 2, window_clipped_edges=1)
        self.assertEqual(r_trunc["event_type"], "search_window_truncated")
        self.assertFalse(r_trunc["confirmed_cut"])
        self.assertTrue(r_trunc["lowest_mae_is_not_best_cut"])

        # Luminance flash reverting to same scene
        r_flash = ep.classify_shot_boundary_event(
            [0.8, 0.9, 25.0, 22.0, 0.9, 0.7], 2,
            luma_series=[60.0, 61.0, 235.0, 63.0, 61.0, 60.0],
            pre_post_hist_diff=0.05,
        )
        self.assertEqual(r_flash["event_type"], "flash")
        self.assertFalse(r_flash["confirmed_cut"])

        # High MAE action peak inside continuous shot (low histogram diff)
        r_act = ep.classify_shot_boundary_event(
            [1.0, 1.2, 16.5, 2.0, 1.1], 2, pre_post_hist_diff=0.10
        )
        self.assertEqual(r_act["event_type"], "action_peak")
        self.assertFalse(r_act["confirmed_cut"])

        # True hard cut (high MAE + persistent histogram shift)
        r_cut = ep.classify_shot_boundary_event(
            [0.6, 0.7, 24.0, 0.8, 0.7], 2, pre_post_hist_diff=0.65
        )
        self.assertEqual(r_cut["event_type"], "hard_cut")
        self.assertTrue(r_cut["confirmed_cut"])

    def test_03_three_paper_edits_motif_delta_cut_subtraction_and_local_revision(self):
        shots = _synthetic_shots()[:3]
        slots = [
            {"section": "intro", "frames": 48, "target_color_light": "warm_dusk", "emotion_intensity": "normal", "audio_state": "piano_solo"},
            {"section": "chorus_peak", "frames": 48, "target_motif": "window_light", "emotion_intensity": "high", "audio_state": "full_band"},
            {"section": "outro", "frames": 48, "prefer_negative_space": True, "emotion_intensity": "normal", "audio_state": "fade_strings"},
        ]
        gen = ep.generate_three_paper_edits(slots, shots)
        self.assertIsNone(gen["fixed_long_shot_quota"])
        self.assertIsNone(gen["fixed_cut_density_target"])
        self.assertIsNone(gen["aesthetic_total_score"])
        self.assertFalse(gen["templated_three_cut_enforced"])
        self.assertEqual(set(gen["plans"].keys()), {"narrative_coherent", "rhythm_emphasis", "light_stream_of_consciousness"})
        self.assertTrue(len(gen["plan_diffs"]) >= 1)

        # High-emotion cut subtraction counterfactual present
        narr = gen["plans"]["narrative_coherent"]
        self.assertTrue(len(narr["cut_subtraction_counterfactuals"]) >= 1)

        # Motif return audit checks changed dimensions (window_light returns with action/relationship/sound change)
        self.assertTrue(len(narr["motif_return_audit"]) >= 1)
        self.assertTrue(narr["motif_return_audit"][0]["has_meaningful_delta"])

        # Session: lock, local replace (recomputing ONLY modified clip + adjacent transitions), rollback, export
        sess = ep.PaperEditSession(narr["clips"], shots, fps=24.0)
        sess.lock_slot(0, "director_opening_lock")
        blocked = sess.replace_slot(0, "SYN03", 54, 102)
        self.assertFalse(blocked["accepted"])
        self.assertIn("slot_locked", blocked["reason"])

        fp0_before = sess.clips[0]["clip_fingerprint"]
        fp2_before = sess.clips[2]["clip_fingerprint"]
        # Replace slot 1 with non-overlapping slice of SYN03 (slot 2 used [54,102), so [120,168) is free)
        rep = sess.replace_slot(1, "SYN03", 120, 168, reason="test_local_swap")
        self.assertTrue(rep["accepted"])
        self.assertEqual(rep["recomputed_clip_indices"], [1])
        self.assertEqual(rep["reused_clip_indices"], [0, 2])
        self.assertEqual(rep["recomputed_transition_indices"], [0, 1])
        self.assertEqual(sess.clips[0]["clip_fingerprint"], fp0_before)
        self.assertEqual(sess.clips[2]["clip_fingerprint"], fp2_before)

        # Overlap rejection (deliberately collide with slot 2's actual reserved source interval)
        c2 = sess.clips[2]
        ov = sess.replace_slot(1, c2["shot_id"], c2["src_start_frame"], c2["src_end_exclusive"])
        self.assertFalse(ov["accepted"])
        self.assertIn("source_interval_overlap", ov["reason"])

        # Rollback restores slot 1 losslessly
        rb = sess.rollback(1)
        self.assertTrue(rb["rolled_back"])
        self.assertEqual(sess.clips[1]["shot_id"], narr["clips"][1]["shot_id"])

        with tempfile.TemporaryDirectory() as td:
            j_path = sess.export_json(Path(td) / "edit.json")
            c_path = sess.export_csv(Path(td) / "edit.csv")
            self.assertTrue(j_path.exists() and c_path.exists())
            with c_path.open("r", encoding="utf-8") as cf:
                rows = list(csv.DictReader(cf))
            self.assertEqual(len(rows), 3)

    def test_04_structural_validation_unrelated_short_clip_and_eva_readonly_fixture(self):
        # 1. Unrelated synthetic short-clip generality check (2 plans differing only on slot 1)
        plan_a = [
            {"first": 0, "exclusive_end": 24, "frames": 24, "shot_id": "U1", "source_id": "clipX",
             "src_start_frame": 10, "src_end_exclusive": 34, "sample_in_48k": 0, "sample_end_excl_48k": 48000},
            {"first": 24, "exclusive_end": 72, "frames": 48, "shot_id": "U2", "source_id": "clipX",
             "src_start_frame": 100, "src_end_exclusive": 148, "sample_in_48k": 48000, "sample_end_excl_48k": 144000},
        ]
        plan_b = [
            plan_a[0],
            {"first": 24, "exclusive_end": 72, "frames": 48, "shot_id": "U3", "source_id": "clipY",
             "src_start_frame": 20, "src_end_exclusive": 68, "sample_in_48k": 48000, "sample_end_excl_48k": 144000},
        ]
        res_syn = ep.validate_paper_edit_structure(plan_a, plan_b_rows=plan_b)
        self.assertTrue(res_syn["ok"])
        self.assertEqual(res_syn["plan_a"]["total_frames"], 72)
        self.assertEqual(res_syn["ab_diff"]["differing_frame_ranges"], [[24, 72]])
        self.assertTrue(res_syn["ab_diff"]["audio_sample_ranges_identical"])

        # Deliberate overlap must fail validation
        bad_overlap = [
            plan_a[0],
            {"first": 24, "exclusive_end": 48, "frames": 24, "shot_id": "U1_dup", "source_id": "clipX",
             "src_start_frame": 20, "src_end_exclusive": 44},
        ]
        res_bad = ep.validate_paper_edit_structure(bad_overlap)
        self.assertFalse(res_bad["ok"])
        self.assertTrue(any("overlaps" in e for e in res_bad["errors"]))

        # 2. Optional read-only structural check when local EVA fixture dir exists (never hardcoded into engine!)
        eva_dir = Path(__file__).resolve().parents[3] / "GPT-final-v162" / "EVA"
        if (eva_dir / "picture-A.csv").exists():
            res_eva = ep.validate_paper_edit_structure(
                ep._read_csv_rows(eva_dir / "picture-A.csv"),
                plan_b_rows=ep._read_csv_rows(eva_dir / "picture-B.csv"),
                segments_rows=ep._read_csv_rows(eva_dir / "segments-corrected.csv"),
                shots_rows=ep._read_csv_rows(eva_dir / "shots-corrected.csv"),
            )
            self.assertTrue(res_eva["ok"], f"EVA validation errors: {res_eva['errors']}")
            self.assertEqual(res_eva["plan_a"]["total_frames"], 6049)
            self.assertEqual(res_eva["plan_b"]["total_frames"], 6049)
            self.assertEqual(res_eva["plan_a"]["picture_interval_count"], 57)
            self.assertEqual(res_eva["ab_diff"]["differing_frame_ranges"], [[0, 32]])
            self.assertTrue(res_eva["ab_diff"]["audio_sample_ranges_identical"])
            self.assertEqual(res_eva["segments"]["primary_music_segment_count"], 58)
            cross = res_eva["segments"]["continuous_shots_crossing_music_boundary"]
            self.assertEqual(len(cross), 1)
            self.assertEqual(cross[0]["boundary_frame"], 1955)


if __name__ == "__main__":
    unittest.main()
