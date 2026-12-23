"""Synthetic regression & holdout test suite for Anime MAD Editor v1.6.2 local readability diagnostic.

Purely synthetic inputs (zero real footage, zero local paths, zero network access).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "anime-mad-editor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import editor
import local_readability
import lyrics_engine


def _make_18_synthetic_case(ink_mode: str, variant: str):
    """Build exact 600x200 synthetic geometric case per v1.6.2 specification.

    Check box: [41, 50, 521, 150).
    10 solid 12x48 vertical bars at x = 59 + 48*j, y = 74 (j = 0..9), alpha = 255.
    """
    w, h = 600, 200
    is_light = (ink_mode == "light_on_dark")
    fg_col = (255, 255, 255) if is_light else (0, 0, 0)
    bg_col = (0, 0, 0) if is_light else (255, 255, 255)

    frame = np.full((h, w, 3), bg_col, dtype=np.uint8)
    core_mask = np.zeros((h, w), dtype=bool)
    bar_boxes = []
    for j in range(10):
        x0 = 59 + 48 * j
        core_mask[74:122, x0:x0 + 12] = True
        bar_boxes.append((x0, 74, x0 + 12, 122))

    stroke_px = 0
    expected_affected = 0
    if variant.startswith("cover_"):
        k = int(variant.split("_")[1])
        expected_affected = k
        for j in range(k):
            bx0 = 41 + 48 * j
            frame[50:150, bx0:bx0 + 48] = fg_col
    elif variant == "outline_3px":
        frame[50:150, 41:521] = fg_col
        stroke_px = 3
        expected_affected = 0
    elif variant == "outline_4px":
        frame[50:150, 41:521] = fg_col
        stroke_px = 4
        expected_affected = 0
    elif variant == "gap_only":
        frame[50:150, 80:95] = fg_col
        expected_affected = 0
    else:
        raise ValueError(f"Unknown variant: {variant}")

    ov = np.zeros((h, w, 4), dtype=np.uint8)
    if stroke_px > 0:
        dil = local_readability._dilate_square(core_mask, stroke_px)
        ov[dil] = (*bg_col, 255)
    ov[core_mask] = (*fg_col, 255)

    cue = {
        "id": 1,
        "start": 0.0,
        "end": 2.0,
        "primary_lang": "en",
        "langs": {"en": "IIIIIIIIII"},
        "ink_mode": ink_mode,
    }
    return frame, Image.fromarray(ov, mode="RGBA"), (41, 50, 521, 150), cue, bar_boxes, expected_affected


class TestV162LocalReadability(unittest.TestCase):

    def test_01_reproduce_18_synthetic_cases_native_and_mobile(self):
        variants = [
            "cover_0", "cover_1", "cover_3", "cover_6", "cover_7", "cover_10",
            "outline_3px", "outline_4px", "gap_only",
        ]
        positives = 0
        negatives = 0
        for ink_mode in ("light_on_dark", "dark_on_light"):
            for var in variants:
                frame, ov_im, bbox, cue, bar_boxes, exp_k = _make_18_synthetic_case(ink_mode, var)
                # Verify legacy quirk on cover_1/3/6 (legacy still reports 21:1!)
                old = lyrics_engine.measure_cue_readability(frame, ov_im, bbox, cue)
                if var in ("cover_1", "cover_3", "cover_6"):
                    self.assertGreaterEqual(old["contrast_ratio"], 20.0,
                                            f"Legacy baseline expectation changed for {ink_mode}/{var}")

                res = local_readability.evaluate_overlay_on_frame(
                    frame, ov_im, bbox, ink_mode=ink_mode, min_contrast=4.5,
                )
                nat = res["native"]
                # No ambiguity allowed on clean synthetic native inputs
                self.assertNotEqual(nat["status"], "unknown", f"Unexpected unknown on {ink_mode}/{var}")
                self.assertEqual(nat["region_count"], 10, f"Expected 10 bar regions on {ink_mode}/{var}")
                self.assertEqual(nat["affected_region_count"], exp_k,
                                 f"Mismatch affected count on {ink_mode}/{var}: got {nat['affected_region_count']}")

                if exp_k > 0:
                    positives += 1
                    self.assertEqual(nat["status"], "review", f"Missed positive {ink_mode}/{var}")
                    bad_boxes = [tuple(r["bbox_canvas"]) for r in nat["regions"] if r["status"] == "review"]
                    self.assertEqual(bad_boxes, bar_boxes[:exp_k],
                                     f"Located boxes mismatch on {ink_mode}/{var}")
                    # Verify box P90 stays low (~0.10) when only 1 bar is covered — proving P90 alone cannot decide!
                    if var == "cover_1" and ink_mode == "light_on_dark":
                        self.assertLessEqual(nat["box_bg_luma"]["p90"], 0.15)
                else:
                    negatives += 1
                    self.assertEqual(nat["status"], "pass", f"False positive on {ink_mode}/{var}: {nat['reasons']}")

                # 360px mobile result must always be present and computed honestly
                mob = res["mobile_360w"]
                self.assertEqual(mob["canvas_size"][0], 360)
                self.assertIn(mob["status"], ("pass", "review", "unknown"))

        self.assertEqual(positives, 10)
        self.assertEqual(negatives, 8)

    def test_02_holdout_sub10pct_hotspot_and_dark_on_dark(self):
        # Sub-10% localized white circle swallowing ONE glyph in a 1280x720 black scene
        w, h = 640, 360
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        # Put a small bright spot (24x24 = 576 px << 10% of 500x80 box = 40000 px) directly under bar #2
        frame[285:318, 220:250] = (255, 255, 255)
        ov = np.zeros((h, w, 4), dtype=np.uint8)
        for j in range(6):
            x0 = 120 + j * 55
            ov[290:314, x0:x0 + 14] = (255, 255, 255, 255)
        res = local_readability.evaluate_overlay_on_frame(
            frame, Image.fromarray(ov, mode="RGBA"), (100, 270, 520, 340), ink_mode="light_on_dark",
        )
        self.assertEqual(res["native"]["status"], "review")
        self.assertEqual(res["native"]["affected_region_count"], 1)
        self.assertLess(res["native"]["box_bg_luma"]["p90"], 0.05)

        # Dark-on-dark mirror: white canvas with small black shadow patch under bar #3
        frame2 = np.full((h, w, 3), 255, dtype=np.uint8)
        frame2[285:318, 275:305] = (0, 0, 0)
        ov2 = np.zeros((h, w, 4), dtype=np.uint8)
        for j in range(6):
            x0 = 120 + j * 55
            ov2[290:314, x0:x0 + 14] = (10, 10, 10, 255)
        res2 = local_readability.evaluate_overlay_on_frame(
            frame2, Image.fromarray(ov2, mode="RGBA"), (100, 270, 520, 340), ink_mode="dark_on_light",
        )
        self.assertEqual(res2["native"]["status"], "review")
        self.assertIn("dark_ink_on_dark_bg", res2["native"]["reasons"])
        self.assertEqual(res2["native"]["affected_region_count"], 1)

    def test_03_holdout_grapheme_combining_marks_and_dual_color(self):
        # NFD voiced kana か + U+3099 must stay 1 cluster; emoji ZWJ must stay 1 cluster
        nfd = "か\u3099は\u309aあ"
        cl = local_readability.split_grapheme_clusters(nfd)
        self.assertEqual(cl, ["か\u3099", "は\u309a", "あ"])
        zwj = "👨\u200d👩\u200d👧"
        self.assertEqual(len(local_readability.split_grapheme_clusters(zwj)), 1)

        # Dual-color translation: primary light bar on dark top + secondary dark bar on dark bottom (swallowed!)
        w, h = 400, 200
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        ov = np.zeros((h, w, 4), dtype=np.uint8)
        ov[40:70, 100:130] = (255, 255, 255, 255)   # primary white on black -> pass
        ov[110:140, 100:130] = (12, 12, 12, 255)    # secondary black on black -> review!
        m1 = np.zeros((h, w), dtype=bool)
        m1[40:70, 100:130] = True
        m2 = np.zeros((h, w), dtype=bool)
        m2[110:140, 100:130] = True
        regs = [
            {"region_kind": "grapheme_cluster", "region_id": "P0", "cluster_index": 0, "text_span": "光",
             "lang": "ja", "line_role": "primary", "ink_polarity": "light_on_dark", "bbox": (100, 40, 130, 70), "core_mask": m1},
            {"region_kind": "grapheme_cluster", "region_id": "S0", "cluster_index": 0, "text_span": "光",
             "lang": "zh", "line_role": "secondary", "ink_polarity": "dark_on_light", "bbox": (100, 110, 130, 140), "core_mask": m2},
        ]
        res = local_readability.evaluate_overlay_on_frame(
            frame, Image.fromarray(ov, mode="RGBA"), (90, 30, 150, 150),
            ink_mode="light_on_dark", regions=regs,
        )
        self.assertEqual(res["native"]["status"], "review")
        self.assertEqual(res["native"]["affected_region_count"], 1)
        by_id = {r["region_id"]: r for r in res["native"]["regions"]}
        self.assertEqual(by_id["P0"]["status"], "pass")
        self.assertEqual(by_id["S0"]["status"], "review")
        self.assertIn("dark_ink_on_dark_bg", by_id["S0"]["reasons"])

    def test_04_holdout_fade_in_occlusion_hdr_and_cache_invalidation(self):
        frame_dark = np.zeros((200, 300, 3), dtype=np.uint8)
        frame_bright = np.full((200, 300, 3), 255, dtype=np.uint8)
        ov = np.zeros((200, 300, 4), dtype=np.uint8)
        ov[80:120, 120:140] = (255, 255, 255, 255)
        ov_im = Image.fromarray(ov, mode="RGBA")
        bb = (100, 60, 180, 140)

        # 1) Deliberate fade-in on good dark bg -> pass (distinguished from swallowing)
        r_fade_ok = local_readability.evaluate_overlay_on_frame(
            frame_dark, ov_im, bb, ink_mode="light_on_dark", env_alpha=0.35, phase="fade_in",
        )
        self.assertEqual(r_fade_ok["native"]["status"], "pass")

        # 2) Deliberate fade-in on white bg -> still caught as review!
        r_fade_bad = local_readability.evaluate_overlay_on_frame(
            frame_bright, ov_im, bb, ink_mode="light_on_dark", env_alpha=0.35, phase="fade_in",
        )
        self.assertEqual(r_fade_bad["native"]["status"], "review")

        # 3) Foreground character occlusion matte covering core -> flagged distinctly
        matte = np.zeros((200, 300), dtype=np.float32)
        matte[80:120, 120:140] = 0.95
        r_occ = local_readability.evaluate_overlay_on_frame(
            frame_dark, ov_im, bb, ink_mode="light_on_dark", fg_matte=matte,
        )
        self.assertEqual(r_occ["native"]["status"], "review")
        self.assertIn("foreground_occlusion_severe", r_occ["native"]["reasons"])

        # 4) Unmapped HDR -> unknown (never fake pass)
        r_hdr = local_readability.evaluate_overlay_on_frame(
            frame_dark, ov_im, bb, ink_mode="light_on_dark", color_space="unmapped_hdr",
        )
        self.assertEqual(r_hdr["native"]["status"], "unknown")
        self.assertIn("unmapped_hdr_color_space", r_hdr["native"]["reasons"])

        # 5) Cache hit on repeated identical frame+overlay, MUST invalidate when overlay shifts on same source frame!
        cache = local_readability.LocalReadabilityCache(max_entries=16)
        r1 = local_readability.evaluate_overlay_on_frame(frame_dark, ov_im, bb, ink_mode="light_on_dark", cache=cache)
        r2 = local_readability.evaluate_overlay_on_frame(frame_dark, ov_im, bb, ink_mode="light_on_dark", cache=cache)
        self.assertFalse(r1["native"]["cache_hit"])
        self.assertTrue(r2["native"]["cache_hit"])
        # Shift overlay right onto a white stripe placed at x=150..176 (separated from x=120..140 by 10px!)
        frame_split = frame_dark.copy()
        frame_split[:, 150:178] = 255
        ov_shifted = np.zeros((200, 300, 4), dtype=np.uint8)
        ov_shifted[80:120, 154:174] = (255, 255, 255, 255)
        r_a = local_readability.evaluate_overlay_on_frame(frame_split, ov_im, bb, ink_mode="light_on_dark", cache=cache)
        r_b = local_readability.evaluate_overlay_on_frame(frame_split, Image.fromarray(ov_shifted, mode="RGBA"), bb,
                                                          ink_mode="light_on_dark", cache=cache)
        self.assertEqual(r_a["native"]["status"], "pass")
        self.assertEqual(r_b["native"]["status"], "review")
        self.assertFalse(r_b["native"]["cache_hit"])

    def test_05_schedule_single_frame_flash_coverage_and_gaps(self):
        tl = {
            "fps": 24.0,
            "window_start": 0.0,
            "clips": [
                {"clip_id": "c1", "out_start": 0.0, "out_end": 2.0, "out_frame_start": 0,
                 "frames": 48, "take_frames": 48, "src_start": 0.0, "src_end": 2.0,
                 "speed_ramp": {"mode": "constant_1x"}},
            ],
        }
        s_sampled = local_readability.plan_cue_review_schedule(tl, 0.0, 2.0, full_scan=False)
        self.assertFalse(s_sampled["all_single_frame_flashes_guaranteed"])
        self.assertTrue(len(s_sampled["uncovered_frame_gaps"]) > 0)

        s_full = local_readability.plan_cue_review_schedule(tl, 0.0, 2.0, full_scan=True, max_frames=100)
        self.assertTrue(s_full["all_single_frame_flashes_guaranteed"])
        self.assertEqual(s_full["planned_frames"], 48)
        self.assertEqual(s_full["uncovered_frame_gaps"], [])

        s_capped = local_readability.plan_cue_review_schedule(tl, 0.0, 2.0, full_scan=True, max_frames=12)
        self.assertTrue(s_capped["budget_capped"])
        self.assertFalse(s_capped["all_single_frame_flashes_guaranteed"])
        self.assertIn("frame_budget_exceeded", s_capped["coverage_reasons"])

    def test_06_tategaki_2digit_and_off_vs_on_byte_parity(self):
        # Verify vertical 2-digit + mixed CJK diagnostic rendering & strict OFF vs ON output parity
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            lyr_path = td_p / "lyrics.json"
            lyr_path.write_text(json.dumps({
                "cues": [
                    {"start": 0.2, "end": 1.8, "ja": "24時の空に", "zh": "24点的天空", "en": "Sky at 24h", "layout": "right_tategaki"},
                    {"start": 2.0, "end": 3.6, "ja": "風が吹く", "zh": "风吹过", "layout": "bottom_cinema"},
                ]
            }, ensure_ascii=False), encoding="utf-8")
            music_data = {"mode": "music", "start": 0.0, "end": 4.0, "hits": [{"time": 0.5, "strength": 0.8, "candidate": "kick-like"}]}
            tl = {
                "fps": 24.0, "window_start": 0.0, "window_end": 4.0,
                "clips": [
                    {"clip_id": "c1", "out_start": 0.0, "out_end": 4.0, "out_frame_start": 0,
                     "frames": 96, "take_frames": 96, "src_start": 0.0, "src_end": 4.0,
                     "speed_ramp": {"mode": "constant_1x"}},
                ],
            }
            out_off = td_p / "off"
            out_on = td_p / "on"
            res_off = lyrics_engine.build_kinetic_lyrics_package(
                lyr_path, music_data, None, None, tl, out_off,
                width=640, height=360, style_preset="kinetic_design",
                local_contrast_review=False,
            )
            res_on = lyrics_engine.build_kinetic_lyrics_package(
                lyr_path, music_data, None, None, tl, out_on,
                width=640, height=360, style_preset="kinetic_design",
                local_contrast_review=True,
            )
            self.assertNotIn("local_contrast_review", res_off)
            self.assertFalse((out_off / "local_contrast_review.json").exists())
            self.assertFalse((out_off / "local_contrast_review.csv").exists())

            self.assertIn("local_contrast_review", res_on)
            self.assertTrue((out_on / "local_contrast_review.json").exists())
            self.assertTrue((out_on / "local_contrast_review.csv").exists())

            # Every legacy artifact MUST be 100% byte-for-byte identical between OFF and ON!
            for fname in ("lyrics_kinetic.ass", "lyrics_aligned.json", "font_license_report.json",
                          "readability_qc.csv", "lyrics_qc_summary.json"):
                self.assertEqual(
                    (out_off / fname).read_bytes(),
                    (out_on / fname).read_bytes(),
                    f"Legacy file {fname} mutated when --local-contrast-review was enabled!",
                )
            # Without source video, local_contrast_review must report unknown (never fake pass!)
            rep = json.loads((out_on / "local_contrast_review.json").read_text(encoding="utf-8"))
            self.assertTrue(rep["diagnostic_only"])
            self.assertFalse(rep["mutated_render_or_ink"])
            self.assertEqual(rep["summary"]["native_unknown"], 2)

            # Verify layout-origin tracked regions on vertical 2-digit cue
            cue0 = res_on["aligned_cues"][0]
            diag_pack = lyrics_engine.render_kinetic_cue_diagnostic(cue0, 1.0, 640, 360, res_on["font_map"])
            spans = [r["text_span"] for r in diag_pack["regions"] if r["line_role"] == "primary"]
            self.assertIn("24", spans)

    def test_07_cli_local_contrast_review_and_real_1frame_flash_detection(self):
        # Synthesize a tiny 2-second 24fps dark video with ONE blinding white flash frame at frame 24!
        ff = editor.find_ffmpeg()
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            vid = td_p / "flash_test.mp4"
            frames = np.full((48, 360, 640, 3), (12, 16, 26), dtype=np.uint8)
            frames[24] = (255, 255, 255)  # single 1-frame bright flash right mid-cue!
            p = sp.Popen([
                ff, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "640x360", "-r", "24", "-i", "-",
                "-c:v", "libx264", "-crf", "0", "-pix_fmt", "yuv420p", str(vid),
            ], stdin=sp.PIPE)
            p.stdin.write(frames.tobytes())
            p.stdin.close()
            self.assertEqual(p.wait(), 0)

            lyr_path = td_p / "lyr.json"
            lyr_path.write_text(json.dumps({
                "cues": [{"start": 0.2, "end": 1.8, "ja": "光の中", "zh": "光之中", "layout": "bottom_cinema"}]
            }, ensure_ascii=False), encoding="utf-8")
            mus_path = td_p / "music.json"
            mus_path.write_text(json.dumps({"mode": "music", "start": 0.0, "end": 2.0, "hits": []}), encoding="utf-8")
            tl_path = td_p / "tl.json"
            tl_path.write_text(json.dumps({
                "fps": 24.0, "window_start": 0.0, "window_end": 2.0,
                "clips": [{"clip_id": "c1", "out_start": 0.0, "out_end": 2.0, "out_frame_start": 0,
                           "frames": 48, "take_frames": 48, "src_start": 0.0, "src_end": 2.0,
                           "speed_ramp": {"mode": "constant_1x"}}],
            }), encoding="utf-8")

            out_cli = td_p / "cli_out"
            cmd = [
                sys.executable, "-B", str(SCRIPTS_DIR / "lyrics_cli.py"), "design",
                "--lyrics", str(lyr_path), "--music-analysis", str(mus_path),
                "--video", str(vid), "--timeline", str(tl_path),
                "--out", str(out_cli), "--width", "640", "--height", "360",
                "--approved", "lyrics", "--local-contrast-review", "--local-contrast-full-scan",
            ]
            run = sp.run(cmd, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(run.returncode, 0, msg=run.stderr)
            rep = json.loads((out_cli / "local_contrast_review.json").read_text(encoding="utf-8"))
            c0 = rep["cues"][0]
            self.assertTrue(c0["all_single_frame_flashes_guaranteed"])
            # Frame 24 MUST be present and have peak bright box_bg_p90 near 1.0!
            f24 = next((fr for fr in c0["frames"] if fr["out_frame"] == 24), None)
            self.assertIsNotNone(f24)
            self.assertGreater(f24["native"]["box_bg_luma"]["p90"], 0.90)
            # Verify CSV readable with valid header
            with (out_cli / "local_contrast_review.csv").open("r", encoding="utf-8-sig") as f_csv:
                rows = list(csv.DictReader(f_csv))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["flashes_guaranteed"], "True")


if __name__ == "__main__":
    unittest.main()
