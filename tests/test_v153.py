"""Offline adversarial tests for flow, timing, rendering and resume."""
import itertools
import math
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "anime-mad-editor" / "scripts"))

import editor
import effects
import gpu_shader
import optical_flow as flow
import timelines


def cels(pattern):
    x = np.repeat(np.arange(len(pattern)) % 2, pattern).astype("uint8") * 160 + 32
    return np.broadcast_to(x[:, None, None, None], (len(x), 36, 64, 3)).copy()


class TimeTest(unittest.TestCase):
    def test_identity_authored_accent(self):
        x = cels([3, 1] * 3)
        for mode in ("balanced", "preserve"):
            ids = effects.frame_indices(12, 12, "fast_in", 1.85, x, cadence=mode)
            np.testing.assert_array_equal(ids, np.arange(12))
            np.testing.assert_array_equal(effects.apply_speed_ramp(x, 12, "fast_in", 1.85, cadence=mode), x[ids])

    def test_long_final_hold_and_unused_handle(self):
        x = cels([13, 23])
        idx = effects.frame_indices(24, 36, "fast_in", 1.65, x)
        self.assertEqual(idx.tolist(), list(range(24)))
        y = cels([12, 12, 8, 1, 1, 1, 1])
        info = effects.evaluate_ramp_cadence(y, 24, "fast_in", 1.65)
        self.assertEqual(info["effective_peak"], 1.)
        self.assertEqual(info["unused_tail_drawings"], 5)
        self.assertLess(info["source_coverage_ratio"], info["drawing_preservation_ratio"])

    def test_short(self):
        for n, m, want in ((1, 1, [0]), (1, 4, [0]), (2, 1, [0, 0]), (3, 2, [0, 1, 1])):
            self.assertEqual(effects.frame_indices(n, m, "constant_1x", 1.).tolist(), want)

    def test_reject_invalid(self):
        for n, m, mode, peak in ((0, 1, "fast_in", 1.), (2, 0, "fast_in", 1.), (1, 1, "typo", 1.),
                                  (2, 3, "fast_in", math.nan), (True, 1, "fast_in", 1.)):
            with self.assertRaises(ValueError):
                effects.frame_indices(n, m, mode, peak)
        with self.assertRaises(ValueError):
            effects.frame_indices(2, 5, "fast_in", 1., cels([3]))
        with self.assertRaises(ValueError):
            effects.frame_indices(1, 1, "fast_out", 1., cadence="bad")

    def test_discrete_budget(self):
        for n in (2, 3, 7, 10, 24, 101):
            for mode in ("fast_in", "fast_out", "impact_breath", "constant_1x"):
                t, _ = effects.compute_speed_ramp_curve(n, 3*n, mode, 1.65)
                self.assertAlmostEqual(t[-1]+1, n + effects.ramp_budget(n, mode, 1.65))
                self.assertTrue((np.diff(t) >= .99999).all())

    def test_small_budget_and_static(self):
        seg = dict(frames=24, beat_strength=.8)
        shot = dict(duration=1.21, motion=.03, motion12=.001)
        self.assertEqual(timelines._plan_speed_ramp(seg, shot, "B", 24., 2)["mode"], "constant_1x")
        shot["motion12"] = .03
        r = timelines._plan_speed_ramp(seg, shot, "B", 24., 2)
        self.assertEqual(r["take_frames"], 25)
        self.assertLessEqual(effects.ramp_budget(24, r["mode"], r["peak"]), 1.)

    def test_preserve_and_error_bound(self):
        rng = np.random.default_rng(91)
        for i in range(40):
            holds = rng.integers(1, 5, 12)
            x = cels(holds)
            n = int(rng.integers(2, len(x)))
            for policy in ("balanced", "preserve"):
                mode = ["fast_in", "fast_out", "impact_breath"][i%3]
                info = effects.evaluate_ramp_cadence(x, n, mode, 1.9, cadence=policy)
                self.assertLessEqual(info["max_position_error"], 1.5)
                if policy == "preserve":
                    self.assertEqual(info["single_frame_extensions"], 0)
                idx = effects.frame_indices(n, len(x), mode, 1.9, x, cadence=policy)
                self.assertEqual(len(idx), n)
                self.assertTrue((np.diff(idx) >= 0).all())
                np.testing.assert_array_equal(effects.apply_speed_ramp(x, n, mode, 1.9, cadence=policy), x[idx])

    def test_banded_dp_vs_bruteforce(self):
        for holds in ([3, 1, 2, 1, 2], [1, 2, 1, 1, 1, 3], [2, 2, 1, 3, 1]):
            starts = np.r_[0, np.cumsum(holds)[:-1]]
            labels = np.repeat(np.arange(len(holds)), holds)
            pos = np.array([0., 1.8, 3.7, 5.3, 6.6, 8.])
            candidates = [np.flatnonzero(abs(np.arange(9)-p) <= 1.5) for p in pos[1:-1]]
            for policy in ("preserve", "balanced"):
                def score(ids):
                    runs = np.bincount(labels[list(ids)], minlength=len(holds))
                    if policy == "preserve" and np.any((runs > 1) & (np.array(holds) == 1)):
                        return (math.inf, 0, 0.)
                    jumps = sum(abs(np.diff(runs[runs > 0])) >= 2) if policy == "balanced" else 0
                    return (sum(runs == 0), jumps, round(float(sum((ids-pos)**2)), 7))
                paths = ((0, *v, 8) for v in itertools.product(*candidates) if tuple(sorted(v)) == v)
                want = min(score(v) for v in paths)
                self.assertEqual(score(effects._assign_drawings(pos, starts, 9, policy)), want)


class FlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {k: (x, target) for k, x, target in synthetic()}

    def test_flash_or_cut(self):
        for key in ("same_palette_cut", "white_flash", "black_flash", "one_way_black", "ending_cut"):
            x, target = self.cases[key]
            r = flow.analyze_clip_motion(x, use_gpu=False)
            self.assertEqual(r["motion_class"], target, key)
            self.assertEqual(r["shot_cut_detected"], "flash" not in key, key)

    def test_dim_pan(self):
        x, target = self.cases["pan_24_34"]
        r = flow.analyze_clip_motion(x, use_gpu=False)
        self.assertEqual(r["motion_class"], target)
        self.assertAlmostEqual(r["dx"], 17., delta=.6)

    def test_small_runners_or_lights(self):
        for key in ("opp_12", "opp_18", "opp_24", "alternating_lights", "central_motion"):
            x, target = self.cases[key]
            r = flow.analyze_clip_motion(x, use_gpu=False)
            self.assertEqual(r["motion_class"], target, key)
            self.assertEqual(r["micro_opposing"], key.startswith("opp_"), key)
            if key == "alternating_lights":
                self.assertTrue(r["alternating"])
            if key.startswith("opp_") or key in ("central_motion", "alternating_lights"):
                self.assertTrue(r["review_motion"])
                self.assertEqual(r["confidence"], 0.)

    def test_flow_policy(self):
        x, _ = self.cases["pan_225_12"]
        full = flow.analyze_clip_motion(x, use_gpu=False)
        fast = flow.analyze_clip_motion(x, use_gpu=False, fb_policy="adaptive")
        self.assertEqual(full["fb_checks"], 3)
        self.assertTrue(1 <= fast["fb_checks"] <= 3)
        self.assertEqual(flow.analyze_clip_motion(x, use_gpu=False, check_fb_occlusion=False)["fb_checks"], 0)
        with self.assertRaises(ValueError):
            flow.analyze_clip_motion(x, fb_policy="unknown")


class CompositeTest(unittest.TestCase):
    def test_short_final_stage(self):
        for n in range(1, 7):
            a, b, c = [np.full((n, 6, 11, 3), value, dtype=np.uint8) for value in (10, 40, 70)]
            out = effects.apply_composite(a, [b, c], "split_3v", {"divider_px": 0}, use_gpu=False)
            self.assertEqual(out[-1, 0, :, 0].tolist(), [10]*3 + [40]*3 + [70]*5)
            if n > 1:
                np.testing.assert_array_equal(out[0], a[0])

    def test_bad_layers(self):
        x = cels([3])
        with self.assertRaises(ValueError):
            effects.apply_composite(x, [x, x[:, :, :5]], "split_3v")
        with self.assertRaises(ValueError):
            effects.apply_composite(x, [x, x[:0]], "split_3v")

    def test_shader_textured(self):
        gpu = gpu_shader.get_gpu_service()
        if not gpu.available:
            self.skipTest("No local OpenGL backend")
        x, y, z = np.random.default_rng(4).integers(0, 256, (3, 6, 30, 161, 3), dtype=np.uint8)
        cpu = effects.apply_composite(x, [y, z], "split_3v", {"divider_px": 3}, use_gpu=False)
        actual = gpu.render_composite(x, [y, z], "split_3v", divider_px=3, animate=True)
        np.testing.assert_array_equal(cpu, actual)


class ResumeTest(unittest.TestCase):
    def test_policy_and_precision(self):
        c = dict(src_start=.1, src_end=1., frames=3, take_frames=4)
        def key(clip, fps=24.):
            return editor._clip_cache_key(clip, Path(__file__), 80, 60, fps, 17)
        k = key(c)
        self.assertNotEqual(k, key(c, 24.00001))
        self.assertNotEqual(k, key(dict(c, src_start=.100001)))
        self.assertNotEqual(k, key(dict(c, speed_ramp={"cadence": "preserve"})))
        self.assertEqual(k, key(dict(c, source_indices=[0, 1, 3], sampling_revision=153)))

    def test_checkpoint_indices(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"clip"
            path.write_bytes(b"cached")
            c = dict(frames=3, take_frames=4)
            entry = dict(frames=3, sha256=editor.file_digest(path))
            for ids in ([0, 1, 3], [0, 1], [0, 2, 1], [0, 1, 4], [0, True, 2], [1, 2, 3]):
                entry.update(source_indices=ids, index_digest=editor._index_digest(ids))
                self.assertEqual(editor._cache_valid(entry, c, path), ids == [0, 1, 3])
            entry.update(source_indices=[0, 1, 2])
            self.assertFalse(editor._cache_valid(entry, c, path))

    def test_partial_edit(self):
        a = {"source_indices": [0], "revised": False}
        b = {"source_indices": [0], "revised": True, "sampling_revision": 152}
        editor._override_cadence({"clips": [a, b]}, "preserve")
        self.assertNotIn("speed_ramp", a)
        self.assertEqual(b["speed_ramp"]["cadence"], "preserve")
        self.assertNotIn("source_indices", b)
        self.assertNotIn("sampling_revision", b)



def block(seed=420, low=25,hi=225):
 r=np.random.default_rng(seed)
 return np.repeat(np.repeat(r.integers(low,hi,(35,64,3),dtype=np.uint8),6,0),6,1)[:180,:320].copy()
def synthetic():
 a=block();b=block(1102)
 yield 'same_palette_cut',np.stack([a]*4+[b]*6),'static'
 yield 'white_flash',np.stack([a]*4+[np.full_like(a,255)]+[a]*5),'static'
 yield 'black_flash',np.stack([a]*4+[np.zeros_like(a)]+[a]*5),'static'
 yield 'one_way_black',np.stack([a]*4+[np.zeros_like(a)]*6),'static'
 yield 'ending_cut',np.stack([np.roll(a,6*i,axis=1) for i in range(7)]+[255-b]*3),'static'
 for lo,hi in [(25,225),(13,24)]:
  y=block(762,lo,hi)
  for step in (12,34):
   yield f'pan_{hi}_{step}',np.stack([np.roll(y,step*i,axis=1) for i in range(10)]),'pan_right'
 for size in (12,18,24):
  seq=[]
  for k in range(10):
   f=a.copy()
   for x,y,dir_ in ((55,48,1),(235,106,-1)):
    left=x+4*dir_*k
    f[y:y+size,left:left+size]=b[0:size,0:size]
   seq.append(f)
  yield f'opp_{size}',np.stack(seq),'opposing_multi'
 seq=[]
 for k in range(10):
  f=a.copy();f[38:142,38:282]=np.roll(b[38:142,38:282],14*k,axis=1);seq.append(f)
 yield 'central_motion',np.stack(seq),'static'
 seq=[]
 for k in range(10):
  f=a.copy()
  if k%2:f[40:58,60:78]=[255,90,20]
  else:f[40:58,278:296]=[20,90,255]
  seq.append(f)
 yield 'alternating_lights',np.stack(seq),'static'



if __name__ == "__main__":
    unittest.main()
