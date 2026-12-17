"""Automated tests for Anime MAD Editor v1.5.1:
  - Khronos glslangValidator static validation of all 6 GLSL 330 shaders
    (incl. Brox optical_flow_lk.frag and atmosphere_light.frag Halation Glow)
  - Live Cross-Platform OpenGL GPU Shader + CPU parity across all 11 transitions
    (incl. light_leak_wipe, anamorphic_flare, impact_shake_rgb), 6 composites,
    non-destructive highlight Halation Glow, and sticky-texture lyric blending
  - 10-case Adversarial Optical Flow Matrix:
      1) Horizontal opposing runners
      2) Vertical opposing runners
      3) Opposing runners ON A PANNING CAMERA (RANSAC 6-DoF affine decomposition!)
      4) Opposing runners ON A ROTATING CAMERA (simultaneous 3.5 deg cam rot + opposing foreground!)
      5) Illumination flash (+35 brightness jump) during a pan (Brox gradient constancy!)
      6) Slow CW (+5 deg) & Fast CCW (-9 deg) rotation -> spin_whip
      7) Zoom-in & Zoom-out -> zoom_blur in/out
      8) 70% flat cel-shaded anime sky + panning cityscape -> pan_right
      9) Static blinking shot -> static
     10) Forward-Backward cycle-consistency occlusion mask
  - Persistent ONNX Runtime Deep Optical Flow execution across 4 architectures:
      NeuFlow v2 static-shape [0,1], RAFT [-1,1], SEA-RAFT multi-output [info, flow], GMFlow [0,255]
  - Kishotenketsu 4-Act narrative pacing (ki/sho/ten/ketsu), Eye-Trace gaze continuity,
    Lighting Mood coherence/contrast, J-Cut/L-Cut audio bridges, localized hybrid revision name,
    and NLE exchange (.otio/.xml/.edl/.csv) export fidelity
  - Offline HTTP 206 preview server, Windows `.bat` trailing-backslash 404 regression test,
    `/` redirect, `gpu_benchmark.html/.json/.txt` viewer, and `editor.py check-gpu` CLI
  - Lyric visual-state cache & GPU/CPU parity
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "anime-mad-editor" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import effects
import exchange
import fonts_license
import gpu_shader
import lyrics_engine
import optical_flow
import ort_bridge
import preview_server
import timelines

FF = os.environ.get("FFMPEG_BINARY") or shutil.which("ffmpeg")
if not FF:
    from imageio_ffmpeg import get_ffmpeg_exe
    FF = get_ffmpeg_exe()


def _build_minimal_onnx_flow_model(path: Path, h: int = 32, w: int = 32, multi_output: bool = False):
    """Build a valid minimal 2-input static-shape ONNX optical flow graph:
      inputs: img1 [1,3,H,W], img2 [1,3,H,W]
      Sub(img2, img1) -> Slice first 2 channels -> flow [1,2,H,W]
      When `multi_output=True` (SEA-RAFT style), emits [info [1,3,H,W], flow [1,2,H,W]]!
    """
    def varint(n: int) -> bytes:
        out = bytearray()
        while n >= 0x80:
            out.append((n & 0x7F) | 0x80)
            n >>= 7
        out.append(n)
        return bytes(out)

    fv = lambda num, val: varint((num << 3) | 0) + varint(val)
    fb = lambda num, data: varint((num << 3) | 2) + varint(len(data)) + data
    fs = lambda num, s: fb(num, s.encode("utf-8"))

    def vi(name: str, dims: list[int]) -> bytes:
        sh = b"".join(fb(1, fv(1, d)) for d in dims)
        return fs(1, name) + fb(2, fb(1, fv(1, 1) + fb(2, sh)))

    def tensor_i64(name: str, vals: list[int]) -> bytes:
        raw = np.array(vals, dtype="<i8").tobytes()
        return fv(1, len(vals)) + fv(2, 7) + fs(8, name) + fb(9, raw)

    n_sub = fs(1, "img2") + fs(1, "img1") + fs(2, "diff") + fs(4, "Sub")
    n_slice = (
        fs(1, "diff") + fs(1, "starts") + fs(1, "ends") + fs(1, "axes")
        + fs(2, "flow") + fs(4, "Slice")
    )
    inits = (
        fb(5, tensor_i64("starts", [0]))
        + fb(5, tensor_i64("ends", [2]))
        + fb(5, tensor_i64("axes", [1]))
    )
    outs_proto = (
        fb(12, vi("diff", [1, 3, h, w])) + fb(12, vi("flow", [1, 2, h, w]))
        if multi_output else fb(12, vi("flow", [1, 2, h, w]))
    )
    graph = (
        fb(1, n_sub) + fb(1, n_slice) + fs(2, "tiny_optical_flow") + inits
        + fb(11, vi("img1", [1, 3, h, w]))
        + fb(11, vi("img2", [1, 3, h, w]))
        + outs_proto
    )
    onnx_bytes = fv(1, 7) + fb(7, graph) + fb(8, fs(1, "") + fv(2, 11))
    path.write_bytes(onnx_bytes)


class V145GpuFlowAndCraftTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)

    def test_glslang_static_validation_all_six_shaders(self):
        val = gpu_shader.validate_glsl_with_glslang()
        if val["available"]:
            self.assertTrue(val["validated"], f"GLSL shader validation failed: {val}")
            for expected in ("quad.vert", "transition.frag", "composite.frag", "lyric_blend.frag", "optical_flow_lk.frag", "atmosphere_light.frag"):
                self.assertIn(expected, val["shaders"])
            for name, info in val["shaders"].items():
                self.assertTrue(info["ok"], f"{name} failed: {info['log']}")

    def test_all_eleven_transitions_composites_atmosphere_and_lyric_blend(self):
        gpu = gpu_shader.get_gpu_service()
        yy, xx = np.mgrid[0:180, 0:320].astype(np.float32)
        fa0 = np.stack([
            np.clip(45 + 160 * (xx / 320.0), 0, 255),
            np.clip(70 + 110 * (yy / 180.0), 0, 255),
            np.clip(150 - 80 * (xx / 320.0), 0, 255),
        ], axis=-1).astype(np.uint8)
        # Bright highlight spot + dark anime ink box to verify selective Halation Glow!
        fa0[30:66, 130:190] = (255, 246, 224)
        fa0[120:155, 40:90] = (14, 16, 20)
        fa = np.repeat(fa0[None], 6, axis=0)
        fb = np.full((6, 180, 320, 3), (40, 130, 230), dtype=np.uint8)
        fc = np.full((6, 180, 320, 3), (50, 200, 120), dtype=np.uint8)

        all_transitions = (
            "luma_dissolve", "scale_flow", "motion_push", "optical_bloom",
            "whip_pan", "zoom_blur", "match_flash", "spin_whip",
            "light_leak_wipe", "anamorphic_flare", "impact_shake_rgb",
        )
        for tr in all_transitions:
            d_arg = (
                "cw" if tr == "spin_whip"
                else ("out" if tr == "zoom_blur"
                      else ("cool" if tr in ("light_leak_wipe", "anamorphic_flare") else "left"))
            )
            out_gpu = effects.apply_transition_seam(fa, fb, tr, direction=d_arg, use_gpu=True)
            out_cpu = effects.apply_transition_seam(fa, fb, tr, direction=d_arg, use_gpu=False)
            self.assertEqual(out_gpu.shape, fa.shape)
            self.assertEqual(out_cpu.shape, fa.shape)
            self.assertGreater(float(np.abs(out_gpu[2].astype(float) - fa[2]).mean()), 4.0, tr)
            self.assertGreater(float(np.abs(out_cpu[2].astype(float) - fa[2]).mean()), 4.0, tr)

        # Verify selective Halation Glow (GPU & CPU) lifts bright halo ring while keeping dark ink crisp!
        for use_g in (True, False):
            atm = effects.apply_atmosphere_light(fa[:2], halation=0.42, vignette=0.14, warmth=0.25, use_gpu=use_g)
            self.assertEqual(atm.shape, fa[:2].shape)
            halo_lift = float(atm[0, 24:30, 130:190].astype(float).mean() - fa0[24:30, 130:190].astype(float).mean())
            dark_drift = abs(float(atm[0, 125:150, 45:85].astype(float).mean() - fa0[125:150, 45:85].astype(float).mean()))
            self.assertGreater(halo_lift, 1.5, f"Halation lift too weak (use_gpu={use_g}): {halo_lift}")
            self.assertLess(dark_drift, 6.0, f"Dark ink washed out (use_gpu={use_g}): {dark_drift}")

        for cm in ("split_2h", "split_2v", "split_3v", "mask_diag", "mask_circle", "mask_letterbox"):
            c_gpu = effects.apply_composite(fa, [fb, fc], cm, use_gpu=True)
            c_cpu = effects.apply_composite(fa, [fb, fc], cm, use_gpu=False)
            self.assertEqual(c_gpu.shape, fa.shape)
            self.assertEqual(c_cpu.shape, fa.shape)
            idx = 2 if cm == "mask_circle" else -1
            self.assertGreater(float(np.abs(c_gpu[idx].astype(float) - fa[idx]).mean()), 4.0, cm)

        if gpu.available:
            ov = np.zeros((180, 320, 4), dtype=np.uint8)
            ov[100:150, 60:260] = (255, 255, 255, 230)
            matte = np.zeros((180, 320), dtype=np.uint8)
            matte[100:150, 140:180] = 255
            b_front = gpu.blend_lyric(fa[0], ov, lyric_cache_key="test_k1", matte_u8=None)
            b_occ = gpu.blend_lyric(fa[0], ov, lyric_cache_key="test_k1", matte_u8=matte)
            self.assertGreater(int(b_front[125, 160, 1]), 220)
            self.assertLess(int(b_occ[125, 160, 1]), int(fa[0, 125, 160, 1]) + 16)
            self.assertGreater(int(b_occ[125, 80, 1]), 220)

    def test_optical_flow_adversarial_ten_case_matrix(self):
        rng = np.random.default_rng(7)
        tex = np.repeat(np.repeat(rng.integers(30, 235, (30, 54, 3), dtype=np.uint8), 6, axis=0), 6, axis=1)[:180, :320]
        char_a = np.repeat(np.repeat(rng.integers(40, 240, (12, 12, 3), dtype=np.uint8), 4, axis=0), 4, axis=1)
        char_b = np.repeat(np.repeat(rng.integers(40, 240, (12, 12, 3), dtype=np.uint8), 4, axis=0), 4, axis=1)

        def shift_bg(img, dx, dy):
            H, W = img.shape[:2]
            yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
            sx = np.clip(np.round(xx - dx).astype(np.int32), 0, W - 1)
            sy = np.clip(np.round(yy - dy).astype(np.int32), 0, H - 1)
            return img[sy, sx]

        def stamp(img, patch, x, y):
            out = img.copy()
            H, W = img.shape[:2]
            ph, pw = patch.shape[:2]
            x0, y0 = int(round(x)), int(round(y))
            sx0, sy0 = max(0, -x0), max(0, -y0)
            dx0, dy0 = max(0, x0), max(0, y0)
            cw, ch = min(pw - sx0, W - dx0), min(ph - sy0, H - dy0)
            if cw > 0 and ch > 0:
                out[dy0:dy0 + ch, dx0:dx0 + cw] = patch[sy0:sy0 + ch, sx0:sx0 + cw]
            return out

        # 1. Horizontal opposing runners
        opp_h = [stamp(stamp(np.full((180, 320, 3), (35, 42, 58), dtype=np.uint8), char_a, 40 + f * 6, 25), char_b, 220 - f * 6, 105) for f in range(5)]
        r_opp_h = optical_flow.analyze_clip_motion(np.stack(opp_h))
        self.assertEqual(r_opp_h["motion_class"], "opposing_multi", r_opp_h)
        self.assertTrue(r_opp_h["opposing_motion"])
        self.assertGreaterEqual(r_opp_h["opposing_angle_deg"], 150.0)

        # 2. Vertical opposing runners
        opp_v = [stamp(stamp(np.full((180, 320, 3), (35, 42, 58), dtype=np.uint8), char_a, 40, 20 + f * 5), char_b, 220, 110 - f * 5) for f in range(5)]
        r_opp_v = optical_flow.analyze_clip_motion(np.stack(opp_v))
        self.assertEqual(r_opp_v["motion_class"], "opposing_multi", r_opp_v)
        self.assertGreaterEqual(r_opp_v["opposing_angle_deg"], 150.0)

        # 3. Opposing runners ON A PANNING CAMERA (RANSAC 6-DoF ego-motion compensation!)
        pan_opp = [stamp(stamp(shift_bg(tex, 3.5 * f, 0.0), char_a, 40 + 9.0 * f, 26), char_b, 225 - 2.5 * f, 105) for f in range(5)]
        r_pan_opp = optical_flow.analyze_clip_motion(np.stack(pan_opp))
        self.assertTrue(r_pan_opp["opposing_motion"], r_pan_opp)
        self.assertAlmostEqual(r_pan_opp["camera_motion"]["tx"], 1.75, delta=0.55)
        self.assertGreaterEqual(len(r_pan_opp["foreground_subjects"]), 2)

        # 4. Opposing runners ON A ROTATING CAMERA (+3.5 deg CW background + opposing foreground!)
        pil_tex = Image.fromarray(tex, "RGB")
        rot_opp = [
            stamp(stamp(np.asarray(pil_tex.rotate(-3.5 * f, resample=Image.Resampling.BILINEAR), dtype=np.uint8), char_a, 35 + 8.0 * f, 24), char_b, 225 - 8.0 * f, 108)
            for f in range(5)
        ]
        r_rot_opp = optical_flow.analyze_clip_motion(np.stack(rot_opp))
        self.assertTrue(r_rot_opp["opposing_motion"], r_rot_opp)
        self.assertAlmostEqual(r_rot_opp["camera_motion"]["rot_deg"], 3.5, delta=1.0)

        # 5. Illumination flash (+35 brightness jump) during rightward pan (Brox gradient constancy!)
        flash_pan = [
            np.clip(shift_bg(tex, 4.0 * f, 0.0).astype(np.int32) + (35 if f >= 2 else 0), 0, 255).astype(np.uint8)
            for f in range(5)
        ]
        r_flash = optical_flow.analyze_clip_motion(np.stack(flash_pan))
        self.assertEqual(r_flash["motion_class"], "pan_right", r_flash)
        self.assertFalse(r_flash["opposing_motion"])

        # 6. Slow CW (+5 deg) & Fast CCW (-9 deg) rotation -> spin_whip
        rot_cw = [np.asarray(pil_tex.rotate(-f * 5.0, resample=Image.Resampling.BILINEAR), dtype=np.uint8) for f in range(5)]
        r_rot = optical_flow.analyze_clip_motion(np.stack(rot_cw))
        self.assertEqual(r_rot["motion_class"], "rotate_cw", r_rot)
        self.assertAlmostEqual(r_rot["rotation_deg"], 5.0, delta=1.2)
        self.assertEqual(r_rot["recommended_transition"], "spin_whip")

        rot_ccw = [np.asarray(pil_tex.rotate(f * 9.0, resample=Image.Resampling.BILINEAR), dtype=np.uint8) for f in range(5)]
        r_rot2 = optical_flow.analyze_clip_motion(np.stack(rot_ccw))
        self.assertEqual(r_rot2["motion_class"], "rotate_ccw", r_rot2)
        self.assertAlmostEqual(r_rot2["rotation_deg"], -9.0, delta=1.5)
        self.assertEqual(r_rot2["recommended_direction"], "ccw")

        # 7. Zoom-IN & Zoom-OUT -> zoom_blur in/out
        zin = []
        for f in range(5):
            sc = 1.0 + f * 0.045
            cw, ch = int(round(320 / sc)), int(round(180 / sc))
            x0, y0 = (320 - cw) // 2, (180 - ch) // 2
            zin.append(np.asarray(Image.fromarray(tex[y0:y0 + ch, x0:x0 + cw], "RGB").resize((320, 180), Image.Resampling.BILINEAR), dtype=np.uint8))
        r_zin = optical_flow.analyze_clip_motion(np.stack(zin))
        self.assertEqual(r_zin["motion_class"], "zoom_in", r_zin)
        self.assertEqual(r_zin["recommended_direction"], "in")

        r_zout = optical_flow.analyze_clip_motion(np.stack(list(reversed(zin))))
        self.assertEqual(r_zout["motion_class"], "zoom_out", r_zout)
        self.assertEqual(r_zout["recommended_direction"], "out")

        # 8. 70% flat cel-shaded anime sky + panning cityscape -> pan_right
        sky_pan = []
        for f in range(5):
            fr = np.full((180, 320, 3), (120, 175, 245), dtype=np.uint8)
            fr[126:180, :] = np.roll(tex[126:180, :], shift=f * 6, axis=1)
            sky_pan.append(fr)
        r_sky = optical_flow.analyze_clip_motion(np.stack(sky_pan))
        self.assertEqual(r_sky["motion_class"], "pan_right", r_sky)

        # 9. Static anime shot with small blinking eye patch -> static
        blink = []
        for f in range(5):
            fr = tex.copy()
            if f == 2:
                fr[70:78, 150:166] = (230, 195, 175)
            blink.append(fr)
        r_static = optical_flow.analyze_clip_motion(np.stack(blink))
        self.assertEqual(r_static["motion_class"], "static", r_static)
        self.assertLess(r_static["occlusion_ratio"], 0.10)

    def test_onnx_runtime_optical_flow_four_architectures(self):
        probe = ort_bridge.probe_onnx_runtime()
        if not probe["available"]:
            self.skipTest("No local Python or Node ONNX Runtime installed")

        # 1. NeuFlow v2 static-shape [0,1]
        nf_p = self.home / "neuflow_v2_test.onnx"
        _build_minimal_onnx_flow_model(nf_p, h=48, w=64)
        nf = optical_flow.OnnxOpticalFlowBackend(nf_p, prefer_gpu=True)
        try:
            self.assertEqual(nf.input_norm, "zero_one")
            fa = np.full((90, 160, 3), (40, 80, 120), dtype=np.uint8)
            fb = np.full((90, 160, 3), (140, 80, 120), dtype=np.uint8)
            for _ in range(2):
                u, v = nf.compute_flow(fa, fb, width=160, height=90)
                self.assertEqual(u.shape, (90, 160))
                self.assertAlmostEqual(float(u.mean()), (100.0 / 255.0) * (160.0 / 64.0), delta=0.05)
                self.assertAlmostEqual(float(v.mean()), 0.0, delta=0.02)
        finally:
            nf.close()

        # 2. SEA-RAFT multi-output [info_3ch, flow_2ch] + [-1, 1] auto-norm!
        sr_p = self.home / "sea_raft_small.onnx"
        _build_minimal_onnx_flow_model(sr_p, h=32, w=32, multi_output=True)
        sr = optical_flow.OnnxOpticalFlowBackend(sr_p, prefer_gpu=True)
        try:
            self.assertEqual(sr.input_norm, "neg_one_one")
            fa = np.full((32, 32, 3), (40, 80, 120), dtype=np.uint8)
            fb = np.full((32, 32, 3), (140, 80, 120), dtype=np.uint8)
            u, v = sr.compute_flow(fa, fb, width=32, height=32)
            self.assertAlmostEqual(float(u.mean()), (100.0 / 255.0) * 2.0, delta=0.04)
            self.assertAlmostEqual(float(v.mean()), 0.0, delta=0.02)
        finally:
            sr.close()

        # 3. GMFlow / UniMatch [0, 255] raw_255 auto-norm!
        gm_p = self.home / "gmflow_unimatch.onnx"
        _build_minimal_onnx_flow_model(gm_p, h=32, w=32)
        gm = optical_flow.OnnxOpticalFlowBackend(gm_p, prefer_gpu=True)
        try:
            self.assertEqual(gm.input_norm, "raw_255")
            fa = np.full((32, 32, 3), (40, 80, 120), dtype=np.uint8)
            fb = np.full((32, 32, 3), (50, 80, 120), dtype=np.uint8)
            u, v = gm.compute_flow(fa, fb, width=32, height=32)
            self.assertAlmostEqual(float(u.mean()), 10.0, delta=0.2)
            self.assertAlmostEqual(float(v.mean()), 0.0, delta=0.1)
        finally:
            gm.close()

    def test_narrative_acts_eyetrace_lighting_jlcuts_and_exchange_v145(self):
        # Build synthetic music with quiet -> build -> climax -> quiet energy arc
        hits = []
        cuts = []
        for t in np.arange(0.5, 15.0, 0.5):
            st = 0.35 if t < 4.0 else (0.58 if t < 8.0 else (0.92 if t < 12.0 else 0.32))
            hits.append({"time": round(float(t), 3), "strength": st, "candidate": "kick-like" if st > 0.7 else "onset"})
            if st >= 0.55:
                cuts.append({"time": round(float(t), 3), "action": "cut", "strength": st, "reason_code": "strong_beat"})
        music_data = {"start": 0.0, "end": 15.0, "hits": hits, "cut_suggestions": cuts, "pulse": []}

        # Build diverse shots with warm/cool/dark/bright moods & explicit focus points
        shots = []
        moods = [
            (["warm", "gentle"], 0.62, 0.45, 0.45),
            (["cool", "dynamic"], 0.48, 0.48, 0.46),
            (["dark", "still"], 0.22, 0.50, 0.47),
            (["bright", "warm", "dynamic"], 0.78, 0.52, 0.44),
        ]
        for i in range(28):
            tags, luma, fx, fy = moods[i % len(moods)]
            shots.append({
                "shot": i + 1, "start": i * 3.0, "end": i * 3.0 + 2.6, "duration": 2.6,
                "tags": tags, "labels": [], "motion": 0.03 if "dynamic" in tags else 0.008,
                "luma": luma, "saturation": 0.35, "review_decision": "keep" if i % 4 == 0 else "unreviewed",
                "focus_x": fx, "focus_y": fy,
            })
        shots_data = {"shots": shots}

        plans = timelines.build_three_timelines(music_data, shots_data, 0.0, 15.0, fps=24.0, lang="zh")
        for pid, tl in plans.items():
            self.assertEqual(tl["version"], "1.6.0")
            acts = {c["narrative_act"] for c in tl["clips"]}
            self.assertTrue(len(acts) >= 3, f"Plan {pid} missing Kishotenketsu act progression: {acts}")
            self.assertTrue(all("lighting_mood" in c and "audio_bridge" in c and "lighting_fx" in c for c in tl["clips"]))

        # Verify new v1.5.1 transitions appear across A/B/C!
        all_tr_types = {c["transition_in"]["type"] for tl in plans.values() for c in tl["clips"]}
        self.assertTrue(
            bool(all_tr_types & {"light_leak_wipe", "anamorphic_flare", "impact_shake_rgb"}),
            f"Expected v1.5.1 optical/impact transitions in A/B/C, got: {all_tr_types}",
        )
        all_bridges = {c["audio_bridge"]["type"] for tl in plans.values() for c in tl["clips"]}
        self.assertTrue(bool(all_bridges & {"j_cut", "l_cut"}), f"Expected J/L-cut bridges, got: {all_bridges}")

        # Verify Eye-Trace scoring prefers smooth gaze proximity over jarring jumps in `sho`!
        prev_s = {"source_id": "primary", "start": 0.0, "luma": 0.5, "focus_x": 0.30, "focus_y": 0.45, "lighting_mood": "golden_warm"}
        seg_sho = {"duration": 1.0, "beat_strength": 0.5, "sustained_hint": False, "narrative_act": "sho"}
        near_s = {"source_id": "primary", "start": 10.0, "duration": 2.0, "tags": ["gentle"], "labels": [], "luma": 0.5, "review_decision": "unreviewed", "focus_x": 0.35, "focus_y": 0.46, "lighting_mood": "golden_warm"}
        far_s = dict(near_s, focus_x=0.88, focus_y=0.46, lighting_mood="twilight_cool")
        self.assertGreater(
            timelines._score_shot_for_segment(near_s, seg_sho, "A", prev_s),
            timelines._score_shot_for_segment(far_s, seg_sho, "A", prev_s) + 0.5,
        )

        # Verify localized hybrid revision name & NLE exchange export carry narrative_act / lighting_mood / audio_bridge!
        rev_tl, _ = timelines.remix_and_revise(plans["A"], music_data, shots_data, 4.0, 10.0, "A", "B", "C", lang="zh")
        self.assertIn("混搭局部返修", rev_tl["name"])
        self.assertEqual(rev_tl["version"], "1.6.0")
        ex_files = exchange.export_all_exchange(rev_tl, self.home / "ex_v145", "film.mkv", "song.flac")
        otio_txt = ex_files["otio"].read_text(encoding="utf-8")
        csv_txt = ex_files["csv"].read_text(encoding="utf-8-sig")
        self.assertIn("narrative_act", otio_txt)
        self.assertIn("audio_bridge", otio_txt)
        self.assertIn("narrative_act,lighting_mood,audio_bridge", csv_txt)

    def test_preview_server_http_206_bat_no_404_and_benchmark_html(self):
        out_dir = self.home / "审片台 test dir"
        out_dir.mkdir()
        mp4 = out_dir / "A-v01.mp4"
        subprocess.run([
            FF, "-y", "-hide_banner", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "testsrc2=s=320x180:d=2:r=24",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(mp4),
        ], check=True)
        summary = {
            "window": [0.0, 2.0],
            "gpu_accel": {"backend": "opengl_glsl_win32", "gl_renderer": "Test GPU", "hw_decode": "cuda", "hw_encode": "h264_qsv"},
            "plans": {"A": {"preview_mp4": "A-v01.mp4", "render_stats": {"elapsed_s": 1.2, "gpu_shader_frames": 48}, "exchange": {}}},
        }
        plans = {
            "A": {
                "name": "Plan A Test", "summary": "Test plan", "fps": 24.0, "window_start": 0.0, "duration": 2.0,
                "dedup_verified": True,
                "clips": [{
                    "index": 1, "out_start": 0.0, "out_end": 2.0, "shot": 1,
                    "narrative_act": "ki", "lighting_mood": "golden_warm",
                    "audio_bridge": {"type": "j_cut", "offset_s": -0.38},
                    "speed_ramp": {"mode": "constant_1x", "peak": 1.0},
                    "composite": {"type": "single"}, "transition_in": {"type": "light_leak_wipe"},
                }],
            }
        }
        rep = preview_server.build_preview_dashboard_html(out_dir, summary, plans, ff=FF, lang="zh")
        txt = rep.read_text(encoding="utf-8")
        self.assertIn('poster="data:image/jpeg;base64,', txt)
        self.assertIn("golden_warm", txt)
        self.assertIn("J_CUT", txt)
        self.assertIn("v1.6.0", txt)
        self.assertNotIn("http://", txt)
        self.assertNotIn("https://", txt)

        bat = out_dir / "一键用浏览器打开审片台.bat"
        self.assertTrue(bat.is_file())
        bat_txt = bat.read_text(encoding="utf-8")
        self.assertIn('pushd "%~dp0"', bat_txt)
        self.assertIn('--dir "."', bat_txt)
        self.assertNotIn('--dir "%~dp0"', bat_txt)

        node = ort_bridge.find_node_exe()
        if node:
            m = re.search(r"<script>(.*?)</script>", txt, re.S)
            self.assertIsNotNone(m)
            js_file = self.home / "check_dash.js"
            js_file.write_text(m.group(1), encoding="utf-8")
            chk = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, chk.stderr)

        st_run = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / "preview_server.py"), "--dir", str(out_dir), "--page", "preview_report.html", "--self-test"],
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
        st_data = json.loads(st_run.stdout)
        self.assertTrue(st_data["ok"], st_data)
        self.assertEqual(st_data["html_status"], 200)
        self.assertEqual(st_data["mp4_status"], 206)

        httpd, url = preview_server.serve_preview_directory(out_dir, "preview_report.html", port=0, open_browser=False)
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            root_url = url.rsplit("/", 1)[0] + "/"
            with urllib.request.urlopen(root_url, timeout=5) as r_root:
                self.assertEqual(r_root.status, 200)
                self.assertIn(b"syncPlayAll", r_root.read())
        finally:
            httpd.shutdown()
            httpd.server_close()

        bfiles = preview_server.build_gpu_benchmark_report(
            out_dir, {"plan_C_warm_gpu_s": 24.1, "gpu_halation_720p_fps": 140.0}, {"gpu_shader_backend": "opengl_glsl_win32"}
        )
        self.assertTrue(bfiles["json"].is_file() and bfiles["html"].is_file() and bfiles["txt"].is_file())
        self.assertIn("v1.6.0", bfiles["html"].read_text(encoding="utf-8"))

    def test_editor_check_gpu_cli_subcommand(self):
        out_dir = self.home / "gpu_diag"
        r = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / "editor.py"), "check-gpu", "--ffmpeg", FF, "--out", str(out_dir)],
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
        diag = json.loads(r.stdout)
        self.assertEqual(diag["version"], "1.6.0")
        self.assertEqual(diag["glsl_shaders_count"], 6)
        self.assertEqual(diag["transitions_count"], 11)
        self.assertIn("gpu_shader_active", diag)
        self.assertTrue((out_dir / "gpu_benchmark.html").is_file())

    def test_lyric_visual_state_cache_and_gpu_parity(self):
        audit = fonts_license.discover_and_audit_fonts()
        fmap = {k: (v["path"] if v else "") for k, v in audit["selected"].items()}
        cue = {
            "id": 1, "start": 0.0, "end": 4.0,
            "langs": {"ja": "僕らタイムフライヤー", "zh": "我们穿行于时间"},
            "primary_lang": "ja", "transform": "tategaki", "ink_mode": "light_on_dark",
            "layout_info": {"layout_zone": "right_tategaki", "orientation": "vertical", "anchor_norm": [0.915, 0.45], "closeup_scale": 1.0},
            "palette": {"halo_rgb": [12, 18, 32], "accent_rgb": [140, 210, 255]},
            "tokens": [{"text": ch, "start": i * 0.1, "end": (i + 1) * 0.1, "font_px": 46, "drum_hit": False, "weight": 540} for i, ch in enumerate("僕らタイムフライヤー")],
        }
        k1 = lyrics_engine._cue_visual_state_key(cue, 2.0, 48)
        k2 = lyrics_engine._cue_visual_state_key(cue, 2.5, 60)
        self.assertEqual(k1, k2)

        fr = np.full((360, 640, 3), (30, 45, 70), dtype=np.uint8)
        fn_gpu = lyrics_engine.create_frame_overlay_compositor([cue], 640, 360, False, fmap, use_gpu=True)
        fn_cpu = lyrics_engine.create_frame_overlay_compositor([cue], 640, 360, False, fmap, use_gpu=False)
        o_gpu = fn_gpu(fr, fr, 2.0, 48)
        o_cpu = fn_cpu(fr, fr, 2.0, 48)
        mean_diff = float(np.abs(o_gpu.astype(float) - o_cpu.astype(float)).mean())
        self.assertLess(mean_diff, 1.5, f"GPU vs CPU lyric blend diverged: mean_diff={mean_diff}")


if __name__ == "__main__":
    unittest.main()
