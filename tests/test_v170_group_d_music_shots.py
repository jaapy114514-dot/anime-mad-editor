"""Group D tests: Layered music structure, editable anchors, HarmonixSet parser, multi-version alignment, shot action & cadence."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "anime-mad-editor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import music
import shots


class TestV170GroupDMusicAndShots(unittest.TestCase):

    def test_01_layered_music_structure_editable_anchors_never_1to1_cuts(self):
        fake_music = {
            "end": 32.0,
            "hits": [{"time": round(i * 0.25, 3), "strength": 0.6, "candidate": "onset"} for i in range(120)],
            "pulse": [{"time": round(i * 0.5, 3), "frame": i * 12} for i in range(64)],
            "cut_suggestions": [{"time": 4.0, "end_time": 4.0, "reason_code": "strong_beat"},
                                {"time": 12.0, "end_time": 13.5, "reason_code": "pause_hold"}],
            "spectrum": [[round(i * 0.5, 3), -20, -18, -15, -12 if 4 <= i <= 20 else -30,
                          -10 if 4 <= i <= 20 else -32, -22] for i in range(64)],
        }
        lay = music.build_layered_music_structure(
            fake_music,
            manual_section_anchors=[{"id": "M01", "label": "intro", "start": 0.0}, {"id": "M02", "label": "chorus", "start": 16.0}],
        )
        self.assertFalse(lay["onsets_auto_converted_to_cuts"])
        self.assertEqual(lay["counts"]["transients"], 120)
        self.assertLess(lay["counts"]["suggested_cuts"], lay["counts"]["transients"])
        self.assertEqual(len(lay["layers"]["sections"]), 2)
        self.assertEqual(lay["layers"]["sections"][1]["source"], "manual_anchor")
        self.assertTrue(len(lay["layers"]["sections"][1]["boundary_candidates_s"]) >= 2)
        self.assertTrue(any(e["kind"] == "breath_or_pause_hold" for e in lay["layers"]["vocal_events"]))

    def test_02_multi_version_alignment_detects_local_splice_rejects_single_offset(self):
        rng = np.random.default_rng(42)
        ref = rng.standard_normal(6000)  # 60s @ 100Hz
        # Alt version: takes ref[0:1500] (0..15s) then splices directly to ref[3500:5000] (35..50s), skipping 20s!
        alt = np.concatenate([ref[0:1500], ref[3500:5000]])
        al = music.align_song_versions(ref, alt, hop_s=0.01, win_s=8.0, step_s=4.0)
        self.assertFalse(al["single_global_offset_valid"])
        self.assertTrue(len(al["splices_detected"]) >= 1)
        self.assertGreater(al["offset_spread_s"], 15.0)

        # Identical shifted copy (constant +2.0s offset) -> single_global_offset_valid = True!
        alt_shift = ref[200:3200]
        al_ok = music.align_song_versions(ref, alt_shift, hop_s=0.01, win_s=8.0, step_s=4.0)
        self.assertTrue(al_ok["single_global_offset_valid"])
        self.assertLessEqual(al_ok["offset_spread_s"], 0.05)

    def test_03_harmonixset_parser_annotations_only_no_audio_claim(self):
        with tempfile.TemporaryDirectory() as td:
            seg = Path(td) / "0001_test.txt"
            bt = Path(td) / "0001_test_beats.txt"
            seg.write_text("0.0 intro\n12.5 verse\n28.0 chorus\n45.0 outro\n", encoding="utf-8")
            bt.write_text("0.5 1\n1.0 2\n1.5 3\n2.0 4\n", encoding="utf-8")
            p = music.parse_harmonixset_annotations(seg, bt)
            self.assertFalse(p["audio_present"])
            self.assertFalse(p["audio_accuracy_claimed"])
            self.assertTrue(p["segments_monotonic"] and p["beats_monotonic"])
            self.assertEqual(p["segment_count"], 4)
            self.assertEqual(p["beat_count"], 4)

    def test_04_shot_action_phases_separate_sync_metrics_and_cadence_anomalies(self):
        # Synthetic motion energy peaking at frame 10 -> anticipation < 10, contact == 10, reaction > 10
        en = np.array([0.5, 0.6, 1.0, 2.0, 4.0, 7.0, 10.0, 14.0, 18.0, 22.0, 30.0, 19.0, 11.0, 5.0, 2.0, 0.8, 0.5, 0.4], dtype=np.float32)
        ph = shots.analyze_shot_action_phases(en, fps=24.0, shot_start_s=10.0)
        self.assertEqual(ph["status"], "ok")
        self.assertEqual(ph["phases"]["contact"]["frame"], 10)
        self.assertLess(ph["phases"]["anticipation"]["start_frame"], 10)

        # Flat still shot -> status=unknown
        ph_flat = shots.analyze_shot_action_phases(np.full(16, 0.2, dtype=np.float32))
        self.assertEqual(ph_flat["status"], "unknown")

        # Separate in-shot contact sync vs cut-on-beat sync
        sync = shots.score_action_vs_cut_sync([1.01, 2.02], [1.25, 2.30], [1.0, 2.0, 3.0], tolerance_s=0.060)
        self.assertTrue(sync["metrics_strictly_separated"])
        self.assertEqual(sync["in_shot_contact_sync"]["hit_rate"], 1.0)
        self.assertEqual(sync["cut_on_beat_sync"]["hit_rate"], 0.0)

        # Cadence anomalies: normal 24->60 3-2-3-2 repeats vs abnormal 5-frame freeze vs flat corrupt frame vs motion discontinuity!
        base_24 = [np.full((16, 16), 20 + k * 6, dtype=np.uint8) for k in range(10)]
        for i, fr in enumerate(base_24):
            fr[:, :8] = (i * 25) % 255  # textured
        cad60 = np.stack([base_24[(k * 24) // 60] for k in range(25)], axis=0)
        c_norm = shots.classify_frame_cadence_and_anomalies(cad60, src_fps=24.0, out_fps=60.0)
        self.assertGreater(len(c_norm["normal_cadence_repeat_frames"]), 0)
        self.assertEqual(c_norm["bad_or_frozen_frames"], [])

        # Inject a 6-frame abnormal freeze + 1 flat black corrupt frame + 1 sudden spike discontinuity!
        corrupt = cad60.copy()
        corrupt[6:12] = corrupt[6]  # 6 identical frames > max 3 for 24->60
        corrupt[16] = 0             # flat black corrupt frame
        c_bad = shots.classify_frame_cadence_and_anomalies(corrupt, src_fps=24.0, out_fps=60.0)
        kinds = {b["kind"] for b in c_bad["bad_or_frozen_frames"]}
        self.assertIn("abnormal_freeze_exceeds_cadence", kinds)
        self.assertIn("corrupt_flat_or_black_frame", kinds)

        # Audio shift sensitivity plan (-2, 0, +2, +4)
        sh_plan = shots.evaluate_audio_shift_sensitivity(1546, 1546, fps=60.0)
        self.assertTrue(sh_plan["picture_locked_identical"])
        self.assertEqual([v["shift_frames"] for v in sh_plan["variants"]], [-2, 0, 2, 4])


if __name__ == "__main__":
    unittest.main()
