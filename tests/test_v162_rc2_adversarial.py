"""Adversarial regression suite for Anime MAD Editor v1.6.2 RC2.

Created RED-first against RC1 to lock in fixes for every independent review counterexample:
1. Empty bbox / blank text / transparent / decode RuntimeError / mobile-unknown unified schema.
2. Cache isolation across position, text metadata, fade phase, and call order.
3. Granular observation/coverage separation (split_3v, transition_in, timeline hole, no_timeline, sampled, mobile CSV).
4. Strict source_indices validation (length, type, finiteness, range, non-integer fps).
5. Exact full-canvas phase-aligned composite-then-BOX 360w mobile pixel chain (all 5 reference cases + edge cases).
6. Full Unicode 17.0.0 UAX #29 Extended Grapheme Cluster regression (766 official cases when available + built-in core vectors).
7. Unified standalone --local-contrast-full-scan & budget gap reporting in both CLIs.
8. Real render-tap observation on split/transition frames and OFF/ON --resume toggle cleanliness.
"""
from __future__ import annotations

import copy
import csv
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "anime-mad-editor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import editor
import local_readability
import lyrics_engine


def _strip_cache_hit(obj):
    if isinstance(obj, dict):
        return {k: _strip_cache_hit(v) for k, v in obj.items() if k != "cache_hit"}
    if isinstance(obj, list):
        return [_strip_cache_hit(v) for v in obj]
    return obj


def _make_rect_layer(x: int = 30, txt: str = "A", w: int = 800, h: int = 100, color=(255, 255, 255, 255)):
    ov = np.zeros((h, w, 4), dtype=np.uint8)
    ov[25:70, x:x + 15] = color
    mask = ov[:, :, 3] > 0
    reg = {
        "region_kind": "grapheme_cluster",
        "region_id": txt,
        "cluster_index": 0,
        "text_span": txt,
        "lang": "en",
        "line_role": "primary",
        "ink_polarity": "light_on_dark" if color[0] >= 128 else "dark_on_light",
        "bbox": (x, 25, x + 15, 70),
        "core_mask": mask,
    }
    return {"overlay_rgba": ov, "bbox": reg["bbox"], "regions": [reg], "ink_mode": reg["ink_polarity"]}


class TestV162RC2Adversarial(unittest.TestCase):

    def test_01_empty_bbox_blank_transparent_and_decode_runtime_error(self):
        bg = np.zeros((100, 800, 3), dtype=np.uint8)
        empty_ev = local_readability.evaluate_overlay_on_frame(
            bg, np.zeros((100, 800, 4), dtype=np.uint8), (0, 0, 0, 0), ink_mode="light_on_dark",
        )
        for req_k in ("native", "mobile_360w", "status", "mobile_status", "reasons", "mobile_reasons"):
            self.assertIn(req_k, empty_ev, f"Missing unified key {req_k} on empty bbox")
        self.assertEqual(empty_ev["status"], "unknown")
        self.assertEqual(empty_ev["mobile_status"], "unknown")

        tl = {"fps": 24.0, "window_start": 0.0, "clips": [
            {"clip_id": "c1", "src_start": 10.0, "src_end": 11.0, "out_start": 0.0, "out_end": 1.0,
             "out_frame_start": 0, "frames": 24, "source_indices": list(range(24))}
        ]}
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            dummy_vid = td_p / "dummy.mp4"
            dummy_vid.write_bytes(b"0")

            # 1) Empty visible bbox MUST NOT raise KeyError('mobile_status') and must return unknown
            def _empty_pack(*args, **kwargs):
                return {"composed_rgba": np.zeros((100, 800, 4), dtype=np.uint8),
                        "bbox": (0, 0, 0, 0), "regions": [],
                        "core_rgba": None, "outline_rgba": None, "shadow_rgba": None}

            res_empty = local_readability.run_local_contrast_review(
                [{"start": 0.0, "end": 1.0, "id": "empty_cue", "primary_lang": "en", "langs": {"en": "A"}}],
                video_path=dummy_vid, timeline=tl, ffmpeg="mock", width=800, height=100,
                font_map={}, meta={}, enable_occlusion=False, out_dir=td_p / "o_empty",
                render_diagnostic_fn=_empty_pack, fg_mask_fn=None,
                decode_frame_fn=lambda *a, **k: np.array([bg]),
                smootherstep_fn=lambda v: v * v * v * (10 - 15 * v + 6 * v * v),
                full_scan=True,
            )
            c_emp = res_empty["report"]["cues"][0]
            self.assertEqual(c_emp["status_native"], "unknown")
            self.assertEqual(c_emp["status_mobile_360w"], "unknown")
            self.assertFalse(c_emp["all_single_frame_flashes_guaranteed"])

            # 2) Blank whitespace text -> not_applicable (not pass, not crash)
            res_blank = local_readability.run_local_contrast_review(
                [{"start": 0.0, "end": 1.0, "id": "blank_cue", "primary_lang": "en", "langs": {"en": "   "}}],
                video_path=dummy_vid, timeline=tl, ffmpeg="mock", width=800, height=100,
                font_map={}, meta={}, enable_occlusion=False, out_dir=td_p / "o_blank",
                render_diagnostic_fn=_empty_pack, fg_mask_fn=None,
                decode_frame_fn=lambda *a, **k: np.array([bg]),
                smootherstep_fn=lambda v: v * v * v * (10 - 15 * v + 6 * v * v),
                full_scan=True,
            )
            c_blk = res_blank["report"]["cues"][0]
            self.assertEqual(c_blk["status_native"], "not_applicable")
            self.assertEqual(c_blk["status_mobile_360w"], "not_applicable")

            # 3) RuntimeError from decode callback -> caught cleanly, recorded with localization, status=unknown
            def _boom(*args, **kwargs):
                raise RuntimeError("corrupt frame packet")

            res_err = local_readability.run_local_contrast_review(
                [{"start": 0.0, "end": 1.0, "id": "err_cue", "primary_lang": "en", "langs": {"en": "A"}}],
                video_path=dummy_vid, timeline=tl, ffmpeg="mock", width=800, height=100,
                font_map={}, meta={}, enable_occlusion=False, out_dir=td_p / "o_err",
                render_diagnostic_fn=lambda *a, **k: {**_make_rect_layer(), "composed_rgba": _make_rect_layer()["overlay_rgba"],
                                                      "core_rgba": None, "outline_rgba": None, "shadow_rgba": None},
                fg_mask_fn=None, decode_frame_fn=_boom,
                smootherstep_fn=lambda v: v * v * v * (10 - 15 * v + 6 * v * v),
                full_scan=True,
            )
            c_err = res_err["report"]["cues"][0]
            self.assertEqual(c_err["status_native"], "unknown")
            self.assertEqual(c_err["status_mobile_360w"], "unknown")
            self.assertIn("decode_failed", c_err["reasons"])

    def test_02_cache_isolation_position_text_phase_and_order_invariance(self):
        bg = np.zeros((100, 800, 3), dtype=np.uint8)
        cache = local_readability.LocalReadabilityCache()
        _ = local_readability.evaluate_overlay_on_frame(bg, **_make_rect_layer(30, "A"), cache=cache)
        warm_b = local_readability.evaluate_overlay_on_frame(bg, **_make_rect_layer(530, "B"), cache=cache)
        cold_b = local_readability.evaluate_overlay_on_frame(bg, **_make_rect_layer(530, "B"), cache=None)
        self.assertEqual(_strip_cache_hit(warm_b), _strip_cache_hit(cold_b))
        self.assertEqual(warm_b["native"]["regions"][0]["text_span"], "B")
        self.assertEqual(warm_b["native"]["regions"][0]["bbox_canvas"], [530, 25, 545, 70])
        self.assertGreater(warm_b["mobile_360w"]["regions"][0]["bbox_canvas"][0], 200)

        # Phase isolation: fade_in(0.30) MUST NOT poison hold(0.30)
        cache2 = local_readability.LocalReadabilityCache()
        _ = local_readability.evaluate_overlay_on_frame(bg, **_make_rect_layer(30, "A"), phase="fade_in", env_alpha=0.30, cache=cache2)
        hold_warm = local_readability.evaluate_overlay_on_frame(bg, **_make_rect_layer(30, "A"), phase="hold", env_alpha=0.30, cache=cache2)
        hold_cold = local_readability.evaluate_overlay_on_frame(bg, **_make_rect_layer(30, "A"), phase="hold", env_alpha=0.30, cache=None)
        self.assertEqual(hold_cold["native"]["status"], "review")
        self.assertEqual(hold_warm["native"]["status"], "review")
        self.assertEqual(_strip_cache_hit(hold_warm), _strip_cache_hit(hold_cold))

        # Order invariance across shuffled sequence
        inputs = [
            (_make_rect_layer(30, "A"), "hold", 1.0),
            (_make_rect_layer(530, "B"), "hold", 1.0),
            (_make_rect_layer(30, "A"), "fade_in", 0.30),
            (_make_rect_layer(30, "A"), "hold", 0.30),
        ]
        cold_all = [_strip_cache_hit(local_readability.evaluate_overlay_on_frame(bg, **ly, phase=ph, env_alpha=ea)) for ly, ph, ea in inputs]
        c_fwd = local_readability.LocalReadabilityCache()
        fwd_all = [_strip_cache_hit(local_readability.evaluate_overlay_on_frame(bg, **ly, phase=ph, env_alpha=ea, cache=c_fwd)) for ly, ph, ea in inputs]
        c_rev = local_readability.LocalReadabilityCache()
        rev_all = [_strip_cache_hit(local_readability.evaluate_overlay_on_frame(bg, **ly, phase=ph, env_alpha=ea, cache=c_rev)) for ly, ph, ea in reversed(inputs)][::-1]
        self.assertEqual(cold_all, fwd_all)
        self.assertEqual(cold_all, rev_all)

    def test_03_coverage_split_transition_timeline_hole_and_mobile_csv(self):
        bg = np.zeros((100, 800, 3), dtype=np.uint8)
        tl_comp = {"fps": 24.0, "window_start": 0.0, "clips": [
            {"clip_id": "c1", "src_start": 10.0, "src_end": 11.0, "out_start": 0.0, "out_end": 1.0,
             "out_frame_start": 0, "frames": 24, "source_indices": list(range(24)),
             "composite": {"type": "split_3v"}, "transition_in": {"type": "optical_bloom", "frames": 5}}
        ]}

        def _rect_pack(*args, **kwargs):
            l = _make_rect_layer()
            return {"composed_rgba": l["overlay_rgba"], "bbox": l["bbox"], "regions": l["regions"],
                    "core_rgba": None, "outline_rgba": None, "shadow_rgba": None}

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            dummy = td_p / "d.mp4"
            dummy.write_bytes(b"0")
            common = dict(video_path=dummy, ffmpeg="mock", width=800, height=100, font_map={}, meta={},
                          enable_occlusion=False, render_diagnostic_fn=_rect_pack, fg_mask_fn=None,
                          decode_frame_fn=lambda *a, **k: np.array([bg]),
                          smootherstep_fn=lambda v: v * v * v * (10 - 15 * v + 6 * v * v))

            # 1) split_3v + transition_in without render tap -> NO full pass, NO flash guarantee!
            r_comp = local_readability.run_local_contrast_review(
                [{"start": 0.0, "end": 1.0, "id": "comp", "primary_lang": "en", "langs": {"en": "A"}}],
                timeline=tl_comp, out_dir=td_p / "comp", full_scan=True, **common,
            )["report"]["cues"][0]
            self.assertFalse(r_comp["all_single_frame_flashes_guaranteed"])
            self.assertNotEqual(r_comp["status_native"], "pass")
            self.assertEqual(r_comp["observation_scope"], "primary_source_only")

            # 2) Cue [0, 2) on timeline [0, 1) -> denominator must be 48 frames, timeline hole reported!
            r_part = local_readability.run_local_contrast_review(
                [{"start": 0.0, "end": 2.0, "id": "part", "primary_lang": "en", "langs": {"en": "A"}}],
                timeline=tl_comp, out_dir=td_p / "part", full_scan=True, **common,
            )["report"]["cues"][0]
            self.assertEqual(r_part["total_output_frames_in_cue"], 48)
            self.assertTrue(len(r_part["timeline_missing_gaps"]) > 0)
            self.assertFalse(r_part["all_single_frame_flashes_guaranteed"])
            self.assertNotEqual(r_part["status_native"], "pass")

            # 3) Sampled (non-full-scan) clean cue -> must NOT claim full pass
            tl_clean = {"fps": 24.0, "window_start": 0.0, "clips": [
                {"clip_id": "c1", "src_start": 10.0, "src_end": 11.0, "out_start": 0.0, "out_end": 1.0,
                 "out_frame_start": 0, "frames": 24, "source_indices": list(range(24))}
            ]}
            r_samp = local_readability.run_local_contrast_review(
                [{"start": 0.0, "end": 1.0, "id": "samp", "primary_lang": "en", "langs": {"en": "A"}}],
                timeline=tl_clean, out_dir=td_p / "samp", full_scan=False, **common,
            )["report"]["cues"][0]
            self.assertFalse(r_samp["all_single_frame_flashes_guaranteed"])
            self.assertNotEqual(r_samp["status_native"], "pass")

            # 4) Native pass vs Mobile-360w review -> CSV must localize mobile worst frame independently!
            # Thin 1px white stroke on black bg surrounded by 1px white checkerboard or thin white on grey
            bg_m = np.full((360, 1440, 3), 18, dtype=np.uint8)
            ov_m = np.zeros((360, 1440, 4), dtype=np.uint8)
            # 1px wide vertical stroke at 1440w -> shrinks to 0.25px at 360w (luma drops massively -> mobile review while native is 20:1!)
            ov_m[120:200, 600:601] = (255, 255, 255, 255)
            reg_thin = {
                "region_kind": "grapheme_cluster", "region_id": "T0", "cluster_index": 0,
                "text_span": "I", "lang": "en", "line_role": "primary", "ink_polarity": "light_on_dark",
                "bbox": (600, 120, 601, 200), "core_mask": ov_m[:, :, 3] > 0,
            }
            r_mob_out = local_readability.run_local_contrast_review(
                [{"start": 0.0, "end": 1.0, "id": "mob_only", "primary_lang": "en", "langs": {"en": "I"}}],
                video_path=dummy, timeline=tl_clean, ffmpeg="mock", width=1440, height=360,
                font_map={}, meta={}, enable_occlusion=False, out_dir=td_p / "mob",
                render_diagnostic_fn=lambda *a, **k: {"composed_rgba": ov_m, "bbox": (600, 120, 601, 200),
                                                      "regions": [reg_thin], "core_rgba": None, "outline_rgba": None, "shadow_rgba": None},
                fg_mask_fn=None, decode_frame_fn=lambda *a, **k: np.array([bg_m]),
                smootherstep_fn=lambda v: v * v * v * (10 - 15 * v + 6 * v * v), full_scan=True,
            )
            c_mob = r_mob_out["report"]["cues"][0]
            self.assertEqual(c_mob["status_native"], "pass")
            self.assertEqual(c_mob["status_mobile_360w"], "review")
            with Path(r_mob_out["csv_path"]).open("r", encoding="utf-8-sig") as f:
                csv_row = list(csv.DictReader(f))[0]
            self.assertIn("worst_frame_mobile_360w", csv_row)
            self.assertNotEqual(csv_row["worst_frame_mobile_360w"], "")

    def test_04_source_indices_strict_validation(self):
        # Out-of-range index 50 in [10, 11) @ 24fps MUST be rejected, never producing src_pts_s=12.08333
        tl_oor = {"fps": 24.0, "window_start": 0.0, "clips": [
            {"clip_id": "c1", "src_start": 10.0, "src_end": 11.0, "out_start": 0.0, "out_end": 1.0,
             "out_frame_start": 0, "frames": 24, "source_indices": [0, 1, 50] + list(range(3, 24))}
        ]}
        s_oor = local_readability.plan_cue_review_schedule(tl_oor, 0.0, 1.0, full_scan=True)
        self.assertIn("invalid_source_indices", s_oor["coverage_reasons"])
        self.assertFalse(s_oor["all_single_frame_flashes_guaranteed"])
        for pt in s_oor["points"]:
            if pt.get("src_pts_s") is not None:
                self.assertLess(pt["src_pts_s"], 11.0)

        # Length mismatch MUST be flagged invalid_source_indices, never silently estimated
        tl_len = {"fps": 24.0, "window_start": 0.0, "clips": [
            {"clip_id": "c1", "src_start": 10.0, "src_end": 11.0, "out_start": 0.0, "out_end": 1.0,
             "out_frame_start": 0, "frames": 24, "source_indices": [0, 1]}
        ]}
        s_len = local_readability.plan_cue_review_schedule(tl_len, 0.0, 1.0, full_scan=True)
        self.assertIn("invalid_source_indices", s_len["coverage_reasons"])
        self.assertFalse(s_len["all_single_frame_flashes_guaranteed"])

        # Bad types (bool, NaN, negative, float)
        for bad_val in (True, -1, 1.5, float("nan"), "3"):
            tl_bad = {"fps": 24.0, "window_start": 0.0, "clips": [
                {"clip_id": "c1", "src_start": 10.0, "src_end": 11.0, "out_start": 0.0, "out_end": 1.0,
                 "out_frame_start": 0, "frames": 4, "source_indices": [0, 1, bad_val, 3]}
            ]}
            sb = local_readability.plan_cue_review_schedule(tl_bad, 0.0, 1.0, full_scan=True)
            self.assertIn("invalid_source_indices", sb["coverage_reasons"], f"Failed to reject {bad_val!r}")

    def test_05_mobile_pixel_chain_exact_5_samples_and_phase_alignment(self):
        # Verify exact 5 pixel cases from GPT review pixels.json using RC2's phase-aligned downscaler!
        self.assertTrue(hasattr(local_readability, "downscale_roi_full_canvas_box"),
                        "Missing phase-aligned full-canvas BOX downscaler helper")
        cases = [(128, 255, 0, 64), (255, 255, 255, 255), (255, 255, 0, 128), (155, 128, 0, 39), (0, 255, 255, 128)]
        for ink, alpha, other_bg, expected in cases:
            bg = np.zeros((2, 2, 3), dtype=np.uint8)
            bg[:, 1, :] = other_bg
            ov = np.zeros((2, 2, 4), dtype=np.uint8)
            ov[:, 0, :] = [ink, ink, ink, alpha]
            comp = np.asarray(Image.alpha_composite(
                Image.fromarray(bg, mode="RGB").convert("RGBA"),
                Image.fromarray(ov, mode="RGBA"),
            ).convert("RGB"), dtype=np.uint8)
            got_roi, _ = local_readability.downscale_roi_full_canvas_box(comp, (0, 0), (2, 2), (1, 1))
            self.assertEqual(int(got_roi[0, 0, 0]), expected, f"Mismatch for {(ink, alpha, other_bg)}")

        # Odd-offset + non-integer scale (1920x1080 -> 360x203) phase match vs full-canvas Pillow BOX!
        rng = np.random.default_rng(42)
        fw, fh = 800, 450
        mw, mh = 360, int(round(450 * 360 / 800))
        full_rgb = rng.integers(0, 256, size=(fh, fw, 3), dtype=np.uint8)
        ref_full_m = np.asarray(Image.fromarray(full_rgb, mode="RGB").resize((mw, mh), Image.Resampling.BOX), dtype=np.uint8)
        rx0, ry0, rx1, ry1 = 131, 97, 479, 253  # odd offsets!
        got_m, (mx0, my0, mx1, my1) = local_readability.downscale_roi_full_canvas_box(
            full_rgb[ry0:ry1, rx0:rx1], (rx0, ry0), (fw, fh), (mw, mh),
        )
        # Interior pixels fully supported inside [rx0, rx1) x [ry0, ry1) must match full-canvas BOX within <= 1/255!
        ref_crop = ref_full_m[my0:my1, mx0:mx1]
        self.assertEqual(got_m.shape, ref_crop.shape)
        max_diff = int(np.abs(got_m.astype(np.int16) - ref_crop.astype(np.int16)).max())
        self.assertLessEqual(max_diff, 1, f"Phase-aligned ROI BOX drifted from full-canvas BOX by {max_diff}")

        # Mobile edge-case battery: occlusion, colored ink, diagonal edge, odd offset, and vertical scroll (dy_offset)
        w2, h2 = 720, 360
        bg_diag = np.zeros((h2, w2, 3), dtype=np.uint8)
        yy, xx = np.mgrid[0:h2, 0:w2]
        bg_diag[xx + yy > 540] = (235, 225, 210)  # bright diagonal lower-right half
        ov_col = np.zeros((h2, w2, 4), dtype=np.uint8)
        # Colored gold ink (235, 190, 50) placed at odd coordinates (311, 211..271) crossing the diagonal!
        ov_col[211:271, 311:343] = (235, 190, 50, 255)
        reg_col = {
            "region_kind": "grapheme_cluster", "region_id": "G0", "cluster_index": 0,
            "text_span": "金", "lang": "zh", "line_role": "primary", "ink_polarity": "light_on_dark",
            "bbox": (311, 211, 343, 271), "core_mask": ov_col[:, :, 3] > 0,
        }
        # 1) Colored ink on bright diagonal -> caught on mobile too!
        ev_diag = local_readability.evaluate_overlay_on_frame(
            bg_diag, ov_col, (305, 205, 355, 280), ink_mode="light_on_dark", regions=[reg_col],
        )
        self.assertEqual(ev_diag["mobile_360w"]["status"], "review")

        # 2) Mobile foreground occlusion matte covering the glyph on dark bg -> flagged on mobile!
        bg_blk = np.zeros((h2, w2, 3), dtype=np.uint8)
        matte_occ = np.zeros((h2, w2), dtype=np.float32)
        matte_occ[208:275, 308:348] = 0.95
        ev_occ = local_readability.evaluate_overlay_on_frame(
            bg_blk, ov_col, (305, 205, 355, 280), ink_mode="light_on_dark", regions=[reg_col], fg_matte=matte_occ,
        )
        self.assertEqual(ev_occ["mobile_360w"]["status"], "review")
        self.assertIn("foreground_occlusion_severe", ev_occ["mobile_360w"]["reasons"])

        # 3) Vertical scroll (dy_offset = -50) moves glyph from white bottom strip into clean dark top -> pass on both!
        bg_band = np.zeros((h2, w2, 3), dtype=np.uint8)
        bg_band[205:285, :] = 250  # bright band at resting y=211..271
        ev_rest = local_readability.evaluate_overlay_on_frame(
            bg_band, ov_col, (305, 205, 355, 280), ink_mode="light_on_dark", regions=[reg_col], dy_offset=0.0,
        )
        ev_scroll = local_readability.evaluate_overlay_on_frame(
            bg_band, ov_col, (305, 205, 355, 280), ink_mode="light_on_dark", regions=[reg_col], dy_offset=-90.0,
        )
        self.assertEqual(ev_rest["mobile_360w"]["status"], "review")
        self.assertEqual(ev_scroll["native"]["status"], "pass")
        self.assertEqual(ev_scroll["mobile_360w"]["status"], "pass")

    def test_06_unicode_17_grapheme_break_regression(self):
        # Built-in hard UAX #29 vectors (CRLF, Control+Extend, Hangul, GB9c Indic Conjunct, GB11 ZWJ, GB12 RI)
        hard_cases = [
            ("\r\n", ["\r\n"]),
            ("\r\u0308\r", ["\r", "\u0308", "\r"]),
            ("\n\u0308\n", ["\n", "\u0308", "\n"]),
            ("\x00\u0308\x00", ["\x00", "\u0308", "\x00"]),
            ("\u1100\u1161\u11a8", ["\u1100\u1161\u11a8"]),  # Hangul L+V+T
            ("\U0001f1ef\U0001f1f5\U0001f1fa\U0001f1f8", ["\U0001f1ef\U0001f1f5", "\U0001f1fa\U0001f1f8"]),  # JP + US flags
            ("\u0915\u094d\u0937", ["\u0915\u094d\u0937"]),  # Devanagari GB9c Consonant + Virama + Consonant
            ("\U0001f468\u200d\U0001f469\u200d\U0001f467", ["\U0001f468\u200d\U0001f469\u200d\U0001f467"]),
            ("か\u3099は\u309a", ["か\u3099", "は\u309a"]),
        ]
        for text, expected in hard_cases:
            self.assertEqual(local_readability.split_grapheme_clusters(text), expected, f"Failed UAX #29 on {text!r}")

        # When official Unicode 17.0.0 GraphemeBreakTest.txt is supplied via env var, assert 766/766 ZERO failures!
        gt_env = os.environ.get("ANIME_MAD_UNICODE_GRAPHEME_TEST")
        cand_gt = Path(gt_env) if gt_env else None
        if cand_gt and cand_gt.is_file():
            failed = []
            total = 0
            for ln_no, raw in enumerate(cand_gt.read_text(encoding="utf-8-sig").splitlines(), 1):
                line = raw.split("#")[0].strip()
                if not line:
                    continue
                total += 1
                expected = ["".join(chr(int(cp, 16)) for cp in grp.split() if cp != "×")
                            for grp in line.strip("÷ ").split("÷")]
                got = local_readability.split_grapheme_clusters("".join(expected))
                if got != expected:
                    failed.append((ln_no, expected, got))
            self.assertEqual(total, 766)
            self.assertEqual(len(failed), 0, f"Unicode 17 GraphemeBreakTest failures: {len(failed)}/766, first={failed[:3]}")

    def test_08_editor_render_tap_split_flash_and_resume_toggle(self):
        ff = editor.find_ffmpeg()
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            vid = td_p / "split_flash.mp4"
            aud = td_p / "tone.wav"
            # 48 frames at 24fps: clip 1 [0..1s) dark, clip 2 [1..2s) has a blinding white flash at local frame 12!
            frames = np.full((48, 360, 640, 3), (16, 20, 32), dtype=np.uint8)
            frames[36] = (255, 255, 255)  # frame 12 of second segment [1..2s)
            p = sp.Popen([
                ff, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "640x360", "-r", "24", "-i", "-",
                "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(vid),
            ], stdin=sp.PIPE)
            p.stdin.write(frames.tobytes())
            p.stdin.close()
            self.assertEqual(p.wait(), 0)

            import wave
            with wave.open(str(aud), "wb") as wf:
                wf.setparams((2, 2, 48000, 0, "NONE", ""))
                t = np.arange(96000) / 48000.0
                s = (np.sin(2 * np.pi * 440.0 * t) * 8000).astype("<i2")
                wf.writeframes(np.repeat(s, 2).tobytes())

            mus = td_p / "mus.json"
            mus.write_text(json.dumps({"mode": "music", "source_bytes": aud.stat().st_size, "start": 0.0, "end": 2.0, "bpm": 120.0, "hits": []}), encoding="utf-8")
            sh = td_p / "shots.json"
            sh.write_text(json.dumps({"mode": "shots", "source_bytes": vid.stat().st_size, "fps": 24.0, "shots": [
                {"shot": 1, "start": 0.0, "end": 1.0, "duration": 1.0, "motion": 0.1, "brightness": 0.1},
                {"shot": 2, "start": 1.0, "end": 2.0, "duration": 1.0, "motion": 0.1, "brightness": 0.5},
            ]}), encoding="utf-8")
            lyr = td_p / "lyr.json"
            lyr.write_text(json.dumps({"cues": [
                {"start": 0.1, "end": 0.9, "ja": "光の中", "zh": "光之中", "layout": "bottom_cinema"}
            ]}, ensure_ascii=False), encoding="utf-8")
            # Primary clip uses dark [0..1s), secondary split_2h panel uses [1..2s) containing the 1-frame flash at frame 12!
            tl = td_p / "tl.json"
            tl.write_text(json.dumps({
                "plan_id": "A", "fps": 24.0, "window_start": 0.0, "window_end": 1.0, "total_frames": 24,
                "subtitle_style": "minimal_cinema",
                "clips": [{
                    "index": 1, "clip_id": "c1", "shot": 1, "out_start": 0.0, "out_end": 1.0,
                    "out_frame_start": 0, "out_frame_end": 24, "frames": 24, "take_frames": 24,
                    "src_start": 0.0, "src_end": 1.0, "speed_ramp": {"mode": "constant_1x", "peak": 1.0},
                    "composite": {"type": "split_2h"},
                    "composite_sources": [{"shot": 2, "src_start": 1.0, "src_end": 2.0, "take_frames": 24}],
                    "transition_in": {"type": "hard_cut", "frames": 0},
                }],
            }), encoding="utf-8")

            out_dir = td_p / "render_out"
            base_cmd = [
                sys.executable, "-B", str(SCRIPTS_DIR / "editor.py"), "render",
                "--music-analysis", str(mus), "--shots-analysis", str(sh),
                "--video", str(vid), "--audio", str(aud), "--timeline", str(tl),
                "--lyrics", str(lyr), "--out", str(out_dir), "--width", "640", "--height", "360",
                "--approved", "edit", "--no-gpu", "--output-name", "out.mp4",
            ]
            # 1) Standalone --local-contrast-full-scan on editor.py must tap final composite and catch the secondary-panel flash!
            r1 = sp.run([*base_cmd, "--local-contrast-full-scan"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r1.returncode, 0, msg=r1.stderr)
            jpath = out_dir / "lyrics-A" / "local_contrast_review.json"
            self.assertTrue(jpath.exists(), "Standalone --local-contrast-full-scan did not write diagnostic in editor.py")
            rep = json.loads(jpath.read_text(encoding="utf-8"))
            c0 = rep["cues"][0]
            self.assertEqual(c0["observation_scope"], "final_composited_tap")
            f12 = next((f for f in c0["frames"] if f["out_frame"] == 12), None)
            self.assertIsNotNone(f12)
            # Secondary panel flash at frame 12 appears in the tapped composited frame!
            self.assertGreater(f12["native"]["box_bg_luma"]["p90"], 0.80)

            # 2) Re-run with --resume and OFF -> clips reused, stale diagnostic files MUST be cleaned up!
            r2 = sp.run([*base_cmd, "--resume"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r2.returncode, 0, msg=r2.stderr)
            self.assertFalse(jpath.exists(), "Stale local_contrast_review.json remained after OFF run!")
            self.assertFalse((out_dir / "lyrics-A" / "local_contrast_review.csv").exists())

    def test_07_standalone_full_scan_flag_unified_in_both_clis(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            lyr = td_p / "l.json"
            lyr.write_text(json.dumps({"cues": [{"start": 0.2, "end": 1.2, "ja": "光", "zh": "光"}]}), encoding="utf-8")
            mus = td_p / "m.json"
            mus.write_text(json.dumps({"mode": "music", "start": 0.0, "end": 2.0, "hits": []}), encoding="utf-8")
            tl = td_p / "t.json"
            tl.write_text(json.dumps({"fps": 24.0, "window_start": 0.0, "window_end": 2.0, "clips": [
                {"clip_id": "c1", "out_start": 0.0, "out_end": 2.0, "out_frame_start": 0, "frames": 48,
                 "src_start": 0.0, "src_end": 2.0, "speed_ramp": {"mode": "constant_1x"}}
            ]}), encoding="utf-8")
            out_cli = td_p / "out_cli"
            run = sp.run([
                sys.executable, "-B", str(SCRIPTS_DIR / "lyrics_cli.py"), "design",
                "--lyrics", str(lyr), "--music-analysis", str(mus), "--timeline", str(tl),
                "--out", str(out_cli), "--local-contrast-full-scan",
            ], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(run.returncode, 0, msg=run.stderr)
            self.assertTrue((out_cli / "local_contrast_review.json").exists(),
                            "Standalone --local-contrast-full-scan did not trigger review in lyrics_cli.py")

    def test_09_direct_call_none_bbox_zero_alpha_and_malformed_region(self):
        bg = np.full((120, 400, 3), 100, dtype=np.uint8)
        ov = np.zeros((120, 400, 4), dtype=np.uint8)
        ov[20:40, 20:50] = 255

        # 1) bbox=None (e.g. direct Image.getbbox() on empty overlay) must not raise TypeError
        r_none = local_readability.evaluate_overlay_on_frame(bg, ov, None, ink_mode="light_on_dark")
        self.assertEqual(r_none["status"], "unknown")
        self.assertEqual(r_none["mobile_status"], "unknown")
        self.assertIn("empty_bbox", r_none["reasons"])

        # 2) Direct call with env_alpha=0.0 must classify as not_applicable / not_visible_alpha_zero (never review)
        r_zero_a = local_readability.evaluate_overlay_on_frame(
            bg, ov, (20, 20, 50, 40), ink_mode="light_on_dark", env_alpha=0.0,
        )
        self.assertEqual(r_zero_a["status"], "not_applicable")
        self.assertEqual(r_zero_a["mobile_status"], "not_applicable")
        self.assertIn("not_visible_alpha_zero", r_zero_a["reasons"])
        self.assertIn("not_visible_alpha_zero", r_zero_a["mobile_reasons"])

        # 3) Malformed region dict missing/None core_mask must fall back safely instead of KeyError/AttributeError
        r_bad_reg = local_readability.evaluate_overlay_on_frame(
            bg, ov, (20, 20, 50, 40), ink_mode="light_on_dark",
            regions=[{"bbox": [20, 20, 50, 40]}, {"bbox": [20, 20, 50, 40], "core_mask": None}],
        )
        self.assertIn(r_bad_reg["status"], ("pass", "review", "unknown"))
        self.assertIn(r_bad_reg["mobile_status"], ("pass", "review", "unknown"))


if __name__ == "__main__":
    unittest.main()
