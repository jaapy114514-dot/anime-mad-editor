"""v1.5.2 regression suite: complex-motion optical flow, 24fps drawing-aware cadence, and split_3v parity.

All inputs are synthetic and self-contained. Zero network access, zero pretrained model downloads,
zero AI frame interpolation.
"""
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "anime-mad-editor" / "scripts"))

import effects
import gpu_shader
import optical_flow as flow
import timelines


def _make_cel_clip(pattern: list[int], h: int = 36, w: int = 64) -> np.ndarray:
    """Build a synthetic anime clip whose i-th distinct drawing is held for pattern[i] frames."""
    frames = []
    for d, cnt in enumerate(pattern):
        r = int((d * 47 + 20) % 215) + 20
        g = int((d * 83 + 55) % 215) + 20
        b = int((240 - d * 39) % 215) + 20
        fr = np.full((h, w, 3), (r, g, b), dtype=np.uint8)
        # Put a distinct moving marker bar per drawing so distinct_drawings detects every cel cleanly
        x0 = (d * 5) % max(1, w - 10)
        fr[8:h - 8, x0:x0 + 8] = (255 - r, 255 - g, 255 - b)
        for _ in range(cnt):
            frames.append(fr.copy())
    return np.stack(frames)


class V152ComplexOpticalFlowTests(unittest.TestCase):
    def test_large_displacement_hold3_pan_no_saturation_or_wrap(self):
        """A 12px/frame fast tilt becomes 36px/step on hold3 (40% of 90px height!).
        v1.5.2 zero-padded coarse pre-warp must classify pan_down without wrapping or opposing_multi."""
        rng = np.random.default_rng(152)
        big = np.repeat(np.repeat(rng.integers(25, 235, (60, 54, 3), dtype=np.uint8), 6, axis=0), 6, axis=1)
        # 10 frames moving downward by 22px/frame at 320x180 (= 11px/frame at 160x90 -> 33px on hold3!)
        raw = []
        for f in range(10):
            y0 = max(0, big.shape[0] - 180 - f * 22)
            raw.append(big[y0:y0 + 180, :320].copy())
        raw_arr = np.stack(raw)
        hold2 = np.stack([raw[(i // 2) * 2] for i in range(10)])
        hold3 = np.stack([raw[(i // 3) * 3] for i in range(10)])

        for tag, seq in (("sample", raw_arr), ("hold2", hold2), ("hold3", hold3)):
            res = flow.analyze_clip_motion(seq, use_gpu=False)
            self.assertEqual(res["motion_class"], "pan_down", f"{tag}: {res}")
            self.assertGreater(res["dy"], 6.0, f"{tag} velocity collapsed: {res}")
            self.assertFalse(res["opposing_motion"], f"{tag}: {res}")

    def test_shot_cut_inside_sample_window_is_isolated(self):
        """A hard cut between frame 0 and frame 1..9 (including hold3) must be detected and never
        pollute a static shot into opposing_multi."""
        rng = np.random.default_rng(153)
        shot_a = np.repeat(np.repeat(rng.integers(10, 70, (18, 32, 3), dtype=np.uint8), 10, axis=0), 10, axis=1)
        shot_a[:, :, 2] = np.clip(shot_a[:, :, 2].astype(int) + 150, 0, 255).astype(np.uint8)
        shot_b = np.repeat(np.repeat(rng.integers(170, 245, (18, 32, 3), dtype=np.uint8), 10, axis=0), 10, axis=1)
        shot_b[:, :, 2] = np.clip(shot_b[:, :, 2].astype(int) - 140, 0, 255).astype(np.uint8)
        # Slight breathing noise on shot_b so distinct_drawings finds multiple frames after the cut
        seq = [shot_a]
        for k in range(1, 10):
            fb = shot_b.copy()
            fb[80:95, 140 + (k % 2):160 + (k % 2)] = (40, 30, 20)
            seq.append(fb)
        arr = np.stack(seq)
        hold3 = np.stack([arr[(i // 3) * 3] for i in range(10)])

        for tag, clip in (("sample", arr), ("hold3", hold3)):
            res = flow.analyze_clip_motion(clip, use_gpu=False)
            self.assertTrue(res["shot_cut_detected"], f"{tag}: {res}")
            self.assertEqual(res["motion_class"], "static", f"{tag}: {res}")
            self.assertFalse(res["opposing_motion"], f"{tag}: {res}")

    def test_diagonal_stripe_split_screen_pan_not_misclassified_opposing(self):
        """Opposite diagonal stripes in left/right halves both scrolling downward must classify as
        pan_down, not opposing_multi caused by diagonal-line aperture residuals."""
        yy, xx = np.mgrid[0:260, 0:320].astype(np.float32)
        canvas = np.zeros((260, 320, 3), dtype=np.uint8)
        left_pat = ((np.sin((xx * 0.16 - yy * 0.14)) * 0.5 + 0.5) * 190 + 30).astype(np.uint8)
        right_pat = ((np.sin((xx * 0.16 + yy * 0.14)) * 0.5 + 0.5) * 190 + 30).astype(np.uint8)
        canvas[:, :160, 0] = left_pat[:, :160]
        canvas[:, :160, 1] = left_pat[:, :160] // 2 + 40
        canvas[:, :160, 2] = 200
        canvas[:, 160:, 0] = right_pat[:, 160:]
        canvas[:, 160:, 1] = right_pat[:, 160:]
        canvas[:, 160:, 2] = right_pat[:, 160:] // 2 + 50
        # Add sparse horizontal marks so downward motion is well-defined
        canvas[::24, :] = (230, 225, 220)

        frames = []
        for f in range(8):
            y0 = 70 - f * 7
            frames.append(canvas[y0:y0 + 180, :].copy())
        res = flow.analyze_clip_motion(np.stack(frames), use_gpu=False)
        self.assertEqual(res["motion_class"], "pan_down", res)
        self.assertFalse(res["opposing_motion"], res)

    def test_static_cityscape_with_blinking_traffic_light_is_static(self):
        """A 96%-static textured scene with a small alternating blinking lamp must classify as static."""
        rng = np.random.default_rng(154)
        base = np.repeat(np.repeat(rng.integers(30, 190, (30, 54, 3), dtype=np.uint8), 6, axis=0), 6, axis=1)[:180, :320]
        frames = []
        for f in range(10):
            fr = base.copy()
            if f % 2 == 0:
                fr[36:48, 72:84] = (255, 65, 55)
            else:
                fr[36:48, 92:104] = (65, 255, 190)
            frames.append(fr)
        res = flow.analyze_clip_motion(np.stack(frames), use_gpu=False)
        self.assertEqual(res["motion_class"], "static", res)
        self.assertFalse(res["opposing_motion"], res)


class V152CadenceAndSplitTests(unittest.TestCase):
    def test_on3s_and_mixed_cadence_recovers_skipped_drawings_and_removes_judder(self):
        """Without AI interpolation, v1.5.2 rescues skipped original drawings (including on-3s/on-4s
        and 1-frame sakuga impacts) and eliminates >=2-frame exposure judder."""
        # Mixed sakuga cadence [4,1,4,1,...]: v1.5.1 suffered 6 judder jumps (max_jump=3)
        sakuga = _make_cel_clip([4, 1, 4, 1, 4, 1, 4, 1, 4, 4])
        ev = effects.evaluate_ramp_cadence(sakuga, 20, "impact_breath", 1.85)
        self.assertFalse(ev["ai_interpolation"])
        self.assertEqual(ev["skipped_drawings"], 0, ev)
        self.assertEqual(ev["judder_events"], 0, ev)
        self.assertLessEqual(ev["max_run_jump"], 1, ev)

        # Direct skipped-drawing rescue on on-3s + 1-frame impact drawing
        on3_mix = _make_cel_clip([3, 3, 1, 3, 3, 1, 3, 3, 3, 3])
        ev2 = effects.evaluate_ramp_cadence(on3_mix, 18, "fast_in", 1.85)
        self.assertEqual(ev2["skipped_drawings"], 0, ev2)
        self.assertEqual(ev2["judder_events"], 0, ev2)

        # Every output frame must be an exact unmodified source drawing (zero ghosting/blending)
        out = effects.apply_speed_ramp(sakuga, 20, "impact_breath", 1.85)
        self.assertEqual(out.shape[0], 20)
        for i in range(20):
            matched = any(np.array_equal(out[i], sakuga[j]) for j in range(len(sakuga)))
            self.assertTrue(matched, f"Output frame {i} is not an exact original drawing!")

    def test_ultra_sparse_clip_attenuates_peak_cleanly(self):
        """A clip with <=3 distinct drawings must attenuate speed ramp to 1.0x instead of distorting holds."""
        sparse = _make_cel_clip([12, 12, 12])
        ev = effects.evaluate_ramp_cadence(sparse, 24, "fast_in", 1.55)
        self.assertEqual(ev["effective_peak"], 1.0, ev)
        self.assertEqual(ev["judder_events"], 0, ev)
        self.assertEqual(ev["exposure_runs"], [12, 12], ev)

    def test_shared_budget_coeff_and_low_motion_speed_ramp_gate(self):
        self.assertAlmostEqual(effects.speed_ramp_budget_coeff("impact_breath"), 0.42)
        self.assertAlmostEqual(effects.speed_ramp_budget_coeff("fast_in"), 0.34)
        self.assertAlmostEqual(effects.speed_ramp_budget_coeff("fast_out"), 0.34)
        self.assertEqual(effects.speed_ramp_budget_coeff("constant_1x"), 0.0)

        seg = {"frames": 24, "beat_strength": 0.9, "sustained_hint": False, "breath_before_drop": False}
        static_shot = {"duration": 3.0, "motion": 0.001, "tags": []}
        ramp = timelines._plan_speed_ramp(seg, static_shot, "B", 24.0, 1)
        self.assertEqual(ramp["mode"], "constant_1x")

    def test_split_3v_zero_primary_duplication_cpu_and_gpu(self):
        """split_3v must show full primary at stage 0 (i=0,1), clean 50/50 split of primary+sec1
        at stage 1 (i=2,3), and clean 3-panel split at stage 2 (i=4,5), on BOTH CPU and GPU."""
        rng = np.random.default_rng(2026)
        primary = np.repeat(rng.integers(140, 250, (1, 90, 160, 3), dtype=np.uint8), 6, axis=0)
        primary[:, :, :, 1:] = 25  # Distinct bright RED primary
        sec1 = np.full((6, 90, 160, 3), (20, 210, 40), dtype=np.uint8)  # Distinct GREEN sec1
        sec2 = np.full((6, 90, 160, 3), (25, 45, 225), dtype=np.uint8)  # Distinct BLUE sec2

        for use_gpu in (False, True):
            out = effects.apply_composite(primary, [sec1, sec2], "split_3v", params={"animate": True}, use_gpu=use_gpu)
            # Stage 0 (i=0, 1): full-frame primary, zero divider, zero duplication
            np.testing.assert_allclose(out[0].astype(float), primary[0].astype(float), atol=1.0)
            np.testing.assert_allclose(out[1].astype(float), primary[1].astype(float), atol=1.0)
            # Stage 1 (i=2, 3): left half RED (primary), right half GREEN (sec1) — NO RED duplication on right!
            left_g = float(out[2, :, 10:65, 0].mean())
            right_g = float(out[2, :, 95:150, 1].mean())
            right_r = float(out[2, :, 95:150, 0].mean())
            self.assertGreater(left_g, 140.0, f"use_gpu={use_gpu}")
            self.assertGreater(right_g, 190.0, f"use_gpu={use_gpu}")
            self.assertLess(right_r, 35.0, f"Primary leaked into right half at stage 1 (use_gpu={use_gpu})")
            # Stage 2 (i=4, 5): left RED, middle GREEN, right BLUE
            self.assertGreater(float(out[4, :, 10:40, 0].mean()), 140.0)
            self.assertGreater(float(out[4, :, 65:95, 1].mean()), 190.0)
            self.assertGreater(float(out[4, :, 120:150, 2].mean()), 200.0)

        val = gpu_shader.validate_glsl_with_glslang()
        if val["available"]:
            self.assertTrue(val["validated"], val)


if __name__ == "__main__":
    unittest.main()
