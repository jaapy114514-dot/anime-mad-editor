"""Group A tests: Unified Rational Timebase, Interval Validation & Evidence/Override Priority (v1.7.0-dev.1)."""
from __future__ import annotations

from fractions import Fraction
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "anime-mad-editor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import editor
import timebase


class TestV170GroupATimebaseAndEvidence(unittest.TestCase):

    def test_01_all_standard_frame_rates_exact_rational_no_drift(self):
        expected = {
            "23.976": Fraction(24000, 1001),
            "24": Fraction(24, 1),
            "25": Fraction(25, 1),
            "29.97": Fraction(30000, 1001),
            "30": Fraction(30, 1),
            "50": Fraction(50, 1),
            "59.94": Fraction(60000, 1001),
            "60": Fraction(60, 1),
            23.976024: Fraction(24000, 1001),
            (24000, 1001): Fraction(24000, 1001),
        }
        for raw, exp_q in expected.items():
            q = timebase.parse_rational_rate(raw)
            self.assertEqual(q, exp_q, f"Failed rate parse for {raw!r}")
            # Long-timeline exact rational test (100,000 frames -> zero drift!)
            r = timebase.frame_to_time_exact(100000, raw, container_start="0")
            self.assertEqual(r["status"], "ok")
            self.assertEqual(r["pts"], Fraction(100000, 1) / exp_q)
            self.assertEqual(r["timebase_exact"]["num"], exp_q.denominator)
            self.assertEqual(r["timebase_exact"]["den"], exp_q.numerator)

        # Invalid rates must return None / unknown
        for bad in (0, -24, float("nan"), float("inf"), "abc", True, None):
            self.assertIsNone(timebase.parse_rational_rate(bad))
            self.assertEqual(timebase.frame_to_time_exact(10, bad)["status"], "unknown")

    def test_02_long_song_sample_alignment_and_audio_offset(self):
        # 6049 frames @ 24fps @ 48kHz = exact 12,098,000 samples (no per-segment rounding drift!)
        s_full = timebase.frame_interval_to_samples(0, 6049, 24, 48000)
        self.assertEqual(s_full["status"], "ok")
        self.assertEqual(s_full["sample_in"], 0)
        self.assertEqual(s_full["sample_end_excl"], 12098000)
        self.assertTrue(s_full["exact_integer_boundaries"])

        # Partition 6049 frames into 57 chunks at 23.976 -> sum of exact boundaries has 0 drift vs total!
        cuts = [0, 32, 76, 132, 242, 493, 1756, 3565, 6049]
        total_by_parts = sum(
            timebase.frame_interval_to_samples(a, b, "24000/1001", 48000)["sample_count"]
            for a, b in zip(cuts, cuts[1:])
        )
        whole = timebase.frame_interval_to_samples(0, 6049, "24000/1001", 48000)["sample_count"]
        self.assertEqual(total_by_parts, whole)

        # Positive audio offset shifts samples cleanly; negative offset pushing before 0 returns unknown
        s_pos = timebase.frame_interval_to_samples(0, 24, 24, 48000, audio_offset_s="0.5")
        self.assertEqual(s_pos["status"], "ok")
        self.assertEqual(s_pos["sample_in"], 24000)
        self.assertEqual(s_pos["sample_end_excl"], 72000)

        s_neg = timebase.frame_interval_to_samples(0, 24, 24, 48000, audio_offset_s="-0.5")
        self.assertEqual(s_neg["status"], "unknown")
        self.assertIn("negative_audio_sample_position", s_neg["reasons"])

    def test_03_frame_reinterpret_vs_duration_preserving_and_vfr_nonzero_start(self):
        # 23.976 source conformed to 24fps output:
        # frame_reinterpret -> 1:1 source frames; duration_preserving -> exact rational floor!
        clip_23976 = {
            "first": 0, "exclusive_end": 1001, "src_start_frame": 100, "src_end_exclusive": 1200,
            "src_fps": "24000/1001", "container_start_s": "10.5",
        }
        m_re = timebase.map_output_frame_to_source(1000, clip_23976, 24, mapping_mode="frame_reinterpret")
        self.assertEqual(m_re["status"], "ok")
        self.assertEqual(m_re["source_frame"], 1100)
        self.assertAlmostEqual(m_re["effective_speed_ratio"]["float"], 1001 / 1000, places=6)
        # Non-zero container start reflected in exact source PTS
        exp_pts = Fraction("10.5") + Fraction(1100, 1) / Fraction(24000, 1001)
        self.assertEqual(Fraction(m_re["source_pts_exact"]["num"], m_re["source_pts_exact"]["den"]), exp_pts)

        # 24fps source conformed to 60fps output in duration_preserving mode -> floor(k * 24 / 60)
        clip_24 = {"first": 0, "exclusive_end": 15, "src_start_frame": 1000, "src_end_exclusive": 1020, "src_fps": 24}
        mapped_60 = [
            timebase.map_output_frame_to_source(k, clip_24, 60, mapping_mode="duration_preserving")["source_frame"]
            for k in range(15)
        ]
        self.assertEqual(mapped_60, [1000 + (k * 24) // 60 for k in range(15)])

        # VFR with explicit PTS table works; VFR without PTS table returns unknown!
        vfr_pts = [Fraction(0), Fraction(1, 30), Fraction(1, 15), Fraction(1, 6), Fraction(1, 2)]
        clip_vfr_ok = {
            "first": 0, "exclusive_end": 10, "src_start_frame": 0, "src_end_exclusive": 5,
            "is_vfr": True, "vfr_pts_table": vfr_pts, "container_start_s": "2.0",
        }
        mv = timebase.map_output_frame_to_source(5, clip_vfr_ok, 24, mapping_mode="duration_preserving")
        self.assertEqual(mv["status"], "ok")
        # 5/24 = 0.2083s -> falls in [1/6=0.1667, 1/2=0.5) -> source_frame 3
        self.assertEqual(mv["source_frame"], 3)
        self.assertEqual(Fraction(mv["source_pts_exact"]["num"], mv["source_pts_exact"]["den"]), Fraction(2) + Fraction(1, 6))

        clip_vfr_no_tbl = {"first": 0, "exclusive_end": 10, "src_start_frame": 0, "is_vfr": True}
        mv_bad = timebase.map_output_frame_to_source(0, clip_vfr_no_tbl, 24, mapping_mode="duration_preserving")
        self.assertEqual(mv_bad["status"], "unknown")
        self.assertIn("vfr_missing_pts_table", mv_bad["reasons"])

    def test_04_validate_gaps_overlaps_missing_source_and_negative_time(self):
        # Clean contiguous timeline
        clean = [
            {"clip_id": "c1", "film": "F1", "first": 0, "exclusive_end": 24, "src_start_frame": 10, "src_end_exclusive": 34, "src_fps": 24, "mapping_mode": "frame_reinterpret"},
            {"clip_id": "c2", "film": "F1", "first": 24, "exclusive_end": 48, "src_start_frame": 50, "src_end_exclusive": 74, "src_fps": 24, "mapping_mode": "frame_reinterpret"},
        ]
        v_ok = timebase.validate_timeline_intervals(clean, 24, expected_total_frames=48)
        self.assertTrue(v_ok["valid"])
        self.assertEqual(v_ok["status"], "ok")

        # Gap + output overlap + source overlap + missing source frame + negative start
        broken = [
            {"clip_id": "neg", "film": "F1", "first": -2, "exclusive_end": 5, "src_start_frame": 0, "src_end_exclusive": 10},
            {"clip_id": "c1", "film": "F1", "first": 4, "exclusive_end": 20, "src_start_frame": 100, "src_end_exclusive": 110, "src_fps": 24, "mapping_mode": "frame_reinterpret"},
            {"clip_id": "c2", "film": "F1", "first": 16, "exclusive_end": 30, "src_start_frame": 105, "src_end_exclusive": 130, "src_fps": 24, "mapping_mode": "frame_reinterpret"},
        ]
        v_bad = timebase.validate_timeline_intervals(broken, 24, expected_total_frames=40)
        self.assertFalse(v_bad["valid"])
        self.assertEqual(v_bad["status"], "unknown")
        self.assertTrue(v_bad["gaps"])
        self.assertTrue(v_bad["output_overlaps"])
        self.assertTrue(v_bad["source_overlaps"])
        self.assertTrue(any(it.get("reason") == "end_frame_mapping_unknown" for it in v_bad["issues"]))

    def test_05_evidence_priority_override_undo_and_zero_cache_key_pollution(self):
        rec = timebase.make_evidence_record(
            source="local_readability",
            object_id="clip_01",
            suggestion_type="subtitle_reposition",
            proposed_value={"zone": "top_sky_strip"},
            source_interval={"start_frame": 100, "end_frame_excl": 148, "start_s": 4.1667, "end_s": 6.1667},
            output_interval={"first_frame": 0, "end_frame_excl": 48, "start_s": 0.0, "end_s": 2.0},
            observation_mode="final_composited_tap",
            confidence_range=(0.72, 0.91),
            missing_items=[],
            rationale="Bottom band overlaps character eyes",
        )
        # Priority: manual lock, exclude_ranges, keep_ranges block automatic override
        c1 = timebase.enforce_priority_constraints(rec, locked_ids={"clip_01"})
        self.assertTrue(c1["blocked_by_priority_constraint"])
        self.assertIn("manual_locked_object_id", c1["constraint_reasons"])

        c2 = timebase.enforce_priority_constraints(rec, exclude_ranges=[(4.5, 5.0)])
        self.assertTrue(c2["blocked_by_priority_constraint"])

        c3 = timebase.enforce_priority_constraints(rec, keep_ranges=[{"start": 0.5, "end": 1.5}])
        self.assertTrue(c3["blocked_by_priority_constraint"])

        # Apply & undo human override cleanly
        ov = timebase.apply_human_override(rec, override_value={"zone": "bottom_cinema"}, lock=True, reason="Director keeps bottom rail")
        self.assertTrue(ov["human_override"]["applied"])
        self.assertTrue(ov["human_override"]["locked"])
        self.assertEqual(ov["effective_value"], {"zone": "bottom_cinema"})
        undone = timebase.undo_human_override(ov)
        self.assertFalse(undone["human_override"]["applied"])
        self.assertFalse(undone["human_override"]["locked"])
        self.assertEqual(undone["effective_value"], {"zone": "top_sky_strip"})

        # Cache-key isolation: adding evidence/diagnostic keys MUST NOT change editor._clip_cache_key!
        with tempfile.TemporaryDirectory() as td:
            dummy = Path(td) / "dummy.mp4"
            dummy.write_bytes(b"0" * 64)
            base_clip = {
                "clip_id": "c1", "shot": 1, "src_start": 1.0, "src_end": 3.0,
                "frames": 48, "take_frames": 48,
                "speed_ramp": {"mode": "constant_1x", "peak": 1.0},
                "composite": {"type": "single"},
                "transition_in": {"type": "hard_cut", "frames": 0},
            }
            diag_clip = dict(base_clip, evidence=[rec], suggestions=[ov], mix_audit={"status": "ok"}, editorial_notes="keep eyes")
            k1 = editor._clip_cache_key(base_clip, dummy, 640, 360, 24.0, 18)
            k2 = editor._clip_cache_key(diag_clip, dummy, 640, 360, 24.0, 18)
            self.assertEqual(k1, k2, "Diagnostic metadata polluted legacy clip cache key!")

    def test_06_cli_validate_intervals_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            tp = Path(td) / "tl.json"
            outp = Path(td) / "out.json"
            tp.write_text(json.dumps({
                "fps": "24000/1001",
                "clips": [
                    {"clip_id": "c1", "first": 0, "exclusive_end": 24, "src_start_frame": 0, "src_end_exclusive": 24, "src_fps": "24000/1001", "mapping_mode": "frame_reinterpret"}
                ],
            }), encoding="utf-8")
            r = sp.run([sys.executable, "-B", str(SCRIPTS_DIR / "timebase.py"), "validate-intervals",
                        "--input", str(tp), "--expected-frames", "24", "--out", str(outp)],
                       capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, msg=r.stderr)
            rep = json.loads(outp.read_text("utf-8"))
            self.assertTrue(rep["valid"])
            self.assertEqual(rep["out_fps_exact"], {"num": 24000, "den": 1001})


if __name__ == "__main__":
    unittest.main()
