"""Protection and lyric review tests. All stimuli are local and synthetic."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "anime-mad-editor" / "scripts"))

import editor
import effects
import lyrics_engine as lyrics
import timelines


SHOTS = {"shots": [dict(shot=i+1, start=i*14, end=i*14+12) for i in range(30)]}
RANGES = [dict(start=12.2, end=14.6, reason="let the gaze settle")]


def plan(ranges=None, fps=24, pid="B"):
    return timelines.build_plan_timeline(pid, {}, SHOTS, 10, 22, fps=fps, keep_ranges=ranges)


class Holds(unittest.TestCase):
    def test_defaults_and_empty(self):
        self.assertEqual(plan(), plan([]))
        self.assertFalse(any("keep_ranges" in c for c in plan()["clips"]))

    def test_bad_input(self):
        for ranges in (1, [{}], [None], [dict(start=True, end=11)], [dict(start=11, end=float("nan"))],
                       [dict(start=10, end=10.00005)], [dict(start=11, end=23)],
                       [dict(start=9, end=11)], [dict(start=11, end=12, reason=False)],
                       [dict(start=11, end=12, typo="no")]):
            with self.subTest(ranges=ranges), self.assertRaises(ValueError):
                plan(ranges)

    def test_protected_action_all_plans(self):
        for fps in (24, 24000/1001, 60):
            for pid in "ABC":
                tl = plan(RANGES, fps, pid)
                editor.check_timeline(tl, 640, 360)
                self.assertEqual(tl["total_frames"], round(12*fps))
                c, = [clip for clip in tl["clips"] if clip.get("keep_ranges")]
                self.assertLessEqual(c["out_frame_start"], round(2.2*fps))
                self.assertGreaterEqual(c["out_frame_end"], round(4.6*fps))
                self.assertEqual(c["take_frames"], c["frames"])
                self.assertEqual(c["speed_ramp"]["mode"], "constant_1x")
                self.assertEqual(c["composite"]["type"], "single")
                self.assertEqual(c["transition_in"]["frames"], 0)
                self.assertEqual(tl["clips"][c["index"]]["transition_in"]["frames"], 0)
                self.assertIn(RANGES[0]["reason"], timelines.format_proposals_text({pid:tl}))

    def test_exact_boundary_and_overlap(self):
        old = plan()
        lo, hi = [c["out_start"] for c in old["clips"][2:4]]
        tl = plan([dict(start=lo, end=hi)])
        self.assertEqual([c["out_start"] for c in old["clips"]], [c["out_start"] for c in tl["clips"]])
        merged = plan(RANGES + [dict(start=14., end=16.)])
        c, = [x for x in merged["clips"] if x.get("keep_ranges")]
        self.assertEqual(len(c["keep_ranges"]), 2)

    def test_revision_inside_and_outside(self):
        tl = plan(RANGES, 24000/1001)
        for a, b in [(17.,18.), (12.5,13.), (10.,22.)]:
            tl, _ = timelines.remix_and_revise(tl, {}, SHOTS, a, b, rhythm_plan="C")
            editor.check_timeline(tl, 640, 360)
            c, = [x for x in tl["clips"] if x.get("keep_ranges")]
            self.assertEqual(c["keep_ranges"][0]["reason"], RANGES[0]["reason"])
            self.assertLessEqual(c["out_start"], 12.23)
            self.assertGreaterEqual(c["out_end"], 14.57)

    def test_short_and_forbidden(self):
        pool = {"shots": [dict(shot=1, start=0., end=.5), dict(shot=2, start=2., end=22., review_decision="exclude")]}
        with self.assertRaisesRegex(ValueError, "no shot long enough"):
            timelines.build_plan_timeline("A", {}, pool, 10, 22, keep_ranges=RANGES)

    def test_saved_plan_and_cache(self):
        tl = plan(RANGES)
        c = next(x for x in tl["clips"] if x.get("keep_ranges"))
        other = copy.deepcopy(c)
        del other["keep_ranges"]
        def key(x):
            return editor._clip_cache_key(x, Path(__file__), 320, 180, 24, 18)
        self.assertNotEqual(key(c), key(other))
        c["take_frames"] -= 1
        with self.assertRaisesRegex(ValueError, "protected clip"):
            editor.check_timeline(tl, 640, 360)

    def test_pin_and_revise(self):
        tl = plan([dict(RANGES[0], shot=1)])
        self.assertTrue(all(c["shot"] != 1 for c in tl["clips"] if not c.get("keep_ranges")))
        for _ in range(2):
            c, = [c for c in tl["clips"] if c.get("keep_ranges")]
            self.assertEqual(c["shot"], 1)
            self.assertAlmostEqual(c["src_start"], .08)
            editor.check_timeline(tl, 320, 180)
            tl, _ = timelines.remix_and_revise(tl, {}, SHOTS, 12.3, 14.3, story_plan="A")

    def test_pin_respects_exclusions(self):
        for shot in [True, -1, "1", 999]:
            with self.assertRaises(ValueError):
                plan([dict(RANGES[0], shot=shot)])
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            plan([dict(RANGES[0], shot=1), dict(RANGES[0], shot=2)])
        pool = copy.deepcopy(SHOTS)
        pool["excluded_ranges"] = [(0., 13.)]
        with self.assertRaisesRegex(ValueError, "authorized"):
            timelines.build_plan_timeline("B", {}, pool, 10, 22, keep_ranges=[dict(RANGES[0], shot=1)])

    def test_source_jump_is_flagged(self):
        clip = dict(out_frame_start=12, shot=7, keep_ranges=[dict(start=10.5, end=10.75)])
        pixels = np.zeros((10, 48, 80, 3), np.uint8)
        pixels[3:7] = np.arange(80).reshape(1, 1, 80, 1)*3
        rows = editor._review_keep(clip, pixels, 10., 24.)
        self.assertEqual([r["out_frame"] for r in rows], [15, 19])
        self.assertEqual([r["inside_range"] for r in rows], [True, False])
        self.assertEqual(editor._review_keep({}, pixels, 10., 24.), [])

    def test_no_padded_end(self):
        with patch.object(effects.sp, "check_output", return_value=bytes(12)):
            with self.assertRaisesRegex(ValueError, "Protected clip decoded"):
                effects.decode_frames_rgb24("test", Path("dummy"), 0., 2, 24., 2, 2,
                                            {"width": 2, "height": 2, "is_hdr": False},
                                            use_hw_decode=False, pad_short=False)

    def test_protected_first_frame_survives(self):
        c = next(x for x in plan(RANGES)["clips"] if x.get("keep_ranges"))
        pixels = np.zeros((c["frames"], 12, 16, 3), np.uint8)
        pixels[0] = 255
        with patch.object(effects, "decode_frames_rgb24", return_value=pixels):
            output, cleaned = editor._render_clip_frames("test", Path("dummy"), c, 16, 12, 24, {}, use_gpu=False)
        self.assertEqual(cleaned, 0)
        self.assertTrue(output[0].all())


def scene(n=1):
    return {"fps": 24., "clips": [dict(out_start=i, out_end=i+1, src_start=10+i,
                                       src_end=11+i, frames=24) for i in range(n)]}


class Typography(unittest.TestCase):
    def test_endpoints_and_authorized_indices(self):
        t = scene()
        t["clips"][0]["source_indices"] = [i//2 for i in range(24)]
        pts, ids, reasons = lyrics._cue_samples(t, .25, .75)
        self.assertEqual(ids, [1])
        self.assertEqual(pts, [(1, 10+i/24) for i in (3, 5, 8)])
        self.assertFalse(reasons)
        self.assertEqual(len(lyrics._cue_samples(t, .25, .251)[0]), 1)
        with self.assertRaises(ValueError):
            lyrics._cue_samples(t, 1, 2)

    def test_four_sample_budget(self):
        for n in range(1, 9):
            pts, ids, reasons = lyrics._cue_samples(scene(n), 0., n)
            self.assertLessEqual(len(pts), 4)
            self.assertEqual(len(ids), n)
            self.assertEqual(len(set(i for i, _ in pts)), min(4,n))
            self.assertEqual("sample_cap" in reasons, n > 4)
            self.assertTrue(all(9+i <= t < 10+i for i,t in pts))

    def test_decode_failures_visible(self):
        stat = {}
        black = np.zeros((1, 8, 8, 3), np.uint8)
        with patch.object(effects, "decode_frames_rgb24", side_effect=[black, OSError(), black, black]):
            lyrics._sample_cue_frames_multi(Path(__file__), scene(6), 0, 6, "test", 8, 8, {}, coverage=stat)
        self.assertEqual(stat["frames_checked"], 3)
        self.assertEqual(len(stat["missed_clips"]), 3)
        self.assertIn("decode_failed", stat["review_reasons"])
        self.assertIn("sample_cap", stat["review_reasons"])
        with patch.object(effects, "decode_frames_rgb24", side_effect=ValueError()):
            with self.assertRaisesRegex(ValueError, "No source"):
                lyrics._sample_cue_frames_multi(Path(__file__), scene(), 0, 1, "test", 8, 8, {})

    def test_placeholder_does_not_count(self):
        stat = {}
        lyrics._sample_cue_frames_multi(None, scene(2), 0, 2, None, 16, 8, {}, coverage=stat)
        self.assertEqual(stat["frames_checked"], 0)
        self.assertEqual(stat["missed_clips"], [1, 2])
        self.assertIn("no_background", stat["review_reasons"])

    def test_layer_and_retime_are_flagged(self):
        t = scene()
        t["clips"][0].update(composite={"type":"split_2h"}, take_frames=35, transition_in={"frames":8})
        self.assertEqual(set(lyrics._cue_samples(t, 0, 1)[2]), {"estimated_retime", "composite", "transition"})

    def test_manual_zones_and_reserved_band(self):
        frame = np.zeros((20, 20, 3), np.uint8)
        sal = np.zeros((20,20))
        sal[15:,:10] = 1.
        with patch.object(lyrics, "_skin_and_saliency_map", return_value=sal):
            info = lyrics.detect_subject_and_auto_layout(frame, "lower_left")
            self.assertGreater(info["subject_overlap"], .9)
            with self.assertRaisesRegex(ValueError, "reserve-bottom"):
                lyrics.detect_subject_and_auto_layout(frame, "bottom_center", reserve_bottom=True)

    def test_one_ink_based_on_worst_background(self):
        cue = {}
        def measure(i, overlay, bb, c):
            ratio = ([3., 10.] if c["ink_mode"] == "light_on_dark" else [6., 5.])[i]
            return dict(contrast_ratio=ratio, safe_margin_ok=True, local_bg_luma=.5, wcag_aa_pass=ratio>=4.5)
        with patch.object(lyrics, "render_kinetic_cue_rgba", return_value=(None, None)), \
                patch.object(lyrics, "measure_cue_readability", side_effect=measure):
            before, after = lyrics._select_readable_ink(cue, [0,1], 0, 16, 8, {})
        self.assertEqual((before["contrast_ratio"], after["contrast_ratio"]), (3.,5.))
        self.assertEqual(cue["ink_mode"], "dark_on_light")
