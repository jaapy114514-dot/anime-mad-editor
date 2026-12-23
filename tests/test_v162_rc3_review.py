"""Independent regressions for coverage honesty and scale-local region loss."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "anime-mad-editor" / "scripts"))
import local_readability as lr


def clip(**kw):
    return dict(dict(out_start=0., out_end=1., frames=24, src_start=0., src_end=1.), **kw)


def plan(*clips, start=0., end=1., **kw):
    return lr.plan_cue_review_schedule(dict(fps=24, clips=list(clips)), start, end, full_scan=True, **kw)


def render(regions=None, **kw):
    bg = np.zeros((320, 1920, 3), np.uint8)
    ov = np.zeros((320, 1920, 4), np.uint8)
    ov[101:171, 201:261] = 255
    ov[120, 340] = 255
    return lr.evaluate_overlay_on_frame(bg, ov, (201, 101, 341, 171), regions=regions, **kw)


def region(x=201, y=101, w=60, h=70):
    return dict(region_id=str(x), mask_space="bbox_local", bbox=(x, y, x+w, y+h),
                core_mask=np.ones((h, w), bool))


def report(sched, missing=False):
    cue = dict(id=1, primary_lang="en", langs={"en": "Sea"}, start=0., end=1.)
    ev = render([region()])
    obs = [dict(**p, **ev, visibility_state="visible", decoded_ok=True)
           for p in sched["points"]]
    errors = []
    if missing:
        obs.pop()
        errors.append(dict(out_frame=23, error="test"))
    with tempfile.TemporaryDirectory() as tmp:
        data = lr._aggregate_and_export_review(
            [cue], [(cue, sched, obs, errors)], width=1920, height=320, color_space="bt709_sdr",
            full_scan=True, max_frames_per_cue=60, min_contrast=4.5, out_dir=Path(tmp),
            cache=lr.LocalReadabilityCache(), observation_scope="primary_source_only", perf_stats={})
        return data["report"]["cues"][0]


class CoverageTests(unittest.TestCase):
    def test_short_unmapped(self):
        s = plan(start=0., end=.001)
        self.assertEqual(s["points"], [])
        self.assertEqual(s["uncovered_frame_gaps"], s["timeline_missing_gaps"])
        self.assertEqual(report(s)["status_native"], "unknown")

    def test_invalid_rate_without_indices(self):
        for rate in (0, -1, float("nan"), True, "bad"):
            s = plan(clip(src_fps=rate))
            self.assertEqual(len(s["invalid_mapping_frames"]), 24)
            self.assertFalse(s["all_single_frame_flashes_guaranteed"])

    def test_output_range(self):
        for rate in (0, float("inf"), -2):
            with self.assertRaises(ValueError):
                lr.plan_cue_review_schedule({"fps": rate}, 0., 1.)

    def test_overlap_collision(self):
        s = plan(clip(), clip(out_start=.5, out_end=1.5))
        self.assertEqual(s["timeline_covered_frames"], 24)
        self.assertEqual(s["invalid_mapping_frames"], list(range(12, 24)))
        self.assertFalse(s["all_single_frame_flashes_guaranteed"])

    def test_frame_clipping(self):
        s = plan(clip(out_frame_start=-1))
        self.assertTrue(all(0 <= pt["out_frame"] < 24 for pt in s["points"]))
        self.assertEqual(len(s["points"]), 23)

    def test_transition_tail(self):
        nxt = clip(out_start=1., out_end=2., transition_in=dict(type="luma_dissolve", frames=6))
        s = plan(clip(), nxt)
        self.assertIn("transition_out_present", s["coverage_reasons"])
        self.assertFalse(s["all_single_frame_flashes_guaranteed"])
        self.assertTrue(plan(clip(), nxt, end=.5)["all_single_frame_flashes_guaranteed"])
        self.assertTrue(plan(clip(), nxt, has_render_tap=True)["all_single_frame_flashes_guaranteed"])

    def test_estimated_not_exact(self):
        row = report(plan(clip(take_frames=25)))
        self.assertEqual(row["status_native"], "unknown")
        self.assertEqual(row["affected_duration_method"], "observed_frames_lower_bound_only")
        self.assertEqual(report(plan(clip()))["status_native"], "pass")

    def test_missing_decode(self):
        row = report(plan(clip()), True)
        self.assertEqual(row["affected_duration_method"], "observed_frames_lower_bound_only")
        self.assertTrue(row["runtime_unobserved_frame_gaps"])
        self.assertFalse(row["all_single_frame_flashes_guaranteed"])

    def test_transfer(self):
        for tag in ("smpte2084", "arib-std-b67", "HLG"):
            self.assertEqual(lr._resolve_color_space(dict(color_transfer=tag))[0], "unmapped_hdr")
            self.assertEqual(lr._resolve_color_space(dict(color_transfer=tag, hdr_tonemapped=True))[0], "bt709_sdr")

    def test_mobile_dropped(self):
        result = render([region(), region(340, 120, 1, 1)])
        self.assertEqual(result["mobile_status"], "unknown")
        self.assertEqual(result["mobile_360w"]["unmeasured_region_ids"], ["340"])

    def test_incomplete_no_cache_poisoning(self):
        cache = lr.LocalReadabilityCache()
        ok = region()
        for box in (None, 1, (1, 0, float("nan"), 1), (200, 100, 310, 140)):
            bad = dict(region(), bbox=box, core_mask=np.ones((2, 2), bool))
            self.assertEqual(render([ok, bad], cache=cache)["status"], "unknown")
            self.assertEqual(render([ok], cache=cache)["status"], "pass")

    def test_threshold_precision(self):
        cache = lr.LocalReadabilityCache()
        self.assertEqual(render([region()], cache=cache, min_contrast=20.99999)["status"], "pass")
        self.assertEqual(render([region()], cache=cache, min_contrast=21.00001)["status"], "review")
