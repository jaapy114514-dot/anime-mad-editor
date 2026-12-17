"""Automated tests for Anime MAD Editor v1.4.0:
Word/char alignment, volume-driven font size, drum-driven font weight, subject-aware layout,
curved/rotated/3D-perspective typography, foreground subject occlusion, ZH/JA/EN multilingual
subtitles, dominant scene palette matching, WCAG 2.1 readability QC + remediation, and
offline OpenType font license inspection.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "anime-mad-editor" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import fonts_license
import lyrics_engine

LYRICS_CLI = SCRIPTS / "lyrics_cli.py"
EDITOR = SCRIPTS / "editor.py"
ANALYZE = SCRIPTS / "analyze.py"
FF = os.environ.get("FFMPEG_BINARY") or shutil.which("ffmpeg")
if not FF:
    from imageio_ffmpeg import get_ffmpeg_exe
    FF = get_ffmpeg_exe()


def _make_dynamic_wav(path: Path, seconds: float = 10.0):
    """Quiet verse (0-5s) followed by loud chorus with strong drum kicks (5-10s)."""
    sr = 16000
    n = int(sr * seconds)
    t = np.arange(n, dtype=np.float64) / sr
    sig = np.zeros(n, dtype=np.float64)
    # Quiet vocal-band tone 0.5..4.5s
    m_q = (t >= 0.5) & (t <= 4.5)
    sig[m_q] = 0.08 * np.sin(2.0 * np.pi * 520.0 * t[m_q])
    # Loud vocal-band chorus 5.2..9.5s + strong 70Hz kick drums every 0.5s
    m_l = (t >= 5.2) & (t <= 9.5)
    sig[m_l] = 0.55 * np.sin(2.0 * np.pi * 660.0 * t[m_l])
    th = np.arange(1200) / sr
    for bt in np.arange(5.25, 9.4, 0.5):
        i0 = int(bt * sr)
        hit = 0.90 * np.sin(2.0 * np.pi * 70.0 * th) * np.exp(-32.0 * th)
        ln = min(len(hit), n - i0)
        sig[i0:i0 + ln] += hit[:ln]
    pcm = np.clip(sig * 28000.0, -32767, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setparams((1, 2, sr, n, "NONE", ""))
        wf.writeframes(pcm.tobytes())


class V14LyricsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)

    def test_font_license_binary_audit_and_coverage(self):
        audit = fonts_license.discover_and_audit_fonts()
        self.assertGreater(audit["scanned_count"], 0)
        # Every parsed font must report structured coverage & license_tier
        for f in audit["all_audited"][:10]:
            self.assertIn(f["license_tier"], ("open_commercial_ok", "system_bundled_check_required", "proprietary_or_unknown"))
            self.assertIn("zh", f["coverage"])
            self.assertIn("ja", f["coverage"])
            self.assertIn("en", f["coverage"])
        # System bundled fonts (if Microsoft YaHei present on Windows) must NOT be falsely marked open_commercial_ok
        for f in audit["all_audited"]:
            if "yahei" in f["family"].lower() or "microsoft" in f["copyright"].lower():
                self.assertFalse(f["open_commercial_ok"], f"System font {f['family']} should require EULA check")

    def test_trilingual_parsers_json_srt_enhanced_lrc(self):
        # 1. JSON with ZH + JA + EN
        j_p = self.home / "tri.json"
        j_p.write_text(json.dumps([
            {"start": 1.0, "end": 4.2, "ja": "君の名前は", "zh": "你的名字是", "en": "What is your name?", "transform": "arc_up", "occlude": True}
        ], ensure_ascii=False), encoding="utf-8")
        cj = lyrics_engine.parse_lyrics_file(j_p)
        self.assertEqual(len(cj), 1)
        self.assertEqual(set(cj[0]["langs"].keys()), {"ja", "zh", "en"})
        self.assertEqual(cj[0]["transform"], "arc_up")
        self.assertTrue(cj[0]["occlude"])

        # 2. Multilingual SRT auto-detection
        s_p = self.home / "tri.srt"
        s_p.write_text(
            "1\n00:00:01,000 --> 00:00:04,200\nなんでもないや\n没什么大不了\nIt's nothing at all\n\n",
            encoding="utf-8",
        )
        cs = lyrics_engine.parse_lyrics_file(s_p)
        self.assertEqual(set(cs[0]["langs"].keys()), {"ja", "zh", "en"})

        # 3. Enhanced LRC with per-word timestamps + stacked translation
        l_p = self.home / "enh.lrc"
        l_p.write_text(
            "[00:01.00]<00:01.00>君<00:01.50>の<00:02.00>名<00:02.50>前\n"
            "[00:01.00]你的名字\n"
            "[00:01.00]Your Name\n",
            encoding="utf-8",
        )
        cl = lyrics_engine.parse_lyrics_file(l_p)
        self.assertEqual(len(cl), 1)
        self.assertEqual(set(cl[0]["langs"].keys()), {"ja", "zh", "en"})
        self.assertEqual(len(cl[0]["words"]), 4)

    def test_char_alignment_volume_font_size_and_drum_weight(self):
        wav = self.home / "dyn.wav"
        _make_dynamic_wav(wav, seconds=10.0)
        # Synthesize matching music_data with strong drum hits during chorus 5.25..9.25s
        music_data = {
            "start": 0.0, "end": 10.0,
            "hits": [{"time": float(t), "strength": 0.85, "candidate": "kick-like", "band": "low"}
                     for t in np.arange(5.25, 9.4, 0.5)],
            "spectrum": [],
        }
        cues = [
            {"id": 1, "start": 0.8, "end": 4.0, "langs": {"zh": "微风轻轻吹过夜空", "en": "A soft breeze"}, "primary_lang": "zh", "words": [], "transform": "none", "occlude": False, "layout": "auto"},
            {"id": 2, "start": 5.2, "end": 8.8, "langs": {"zh": "我们穿行于时间之中", "en": "We are time flyers"}, "primary_lang": "zh", "words": [], "transform": "none", "occlude": False, "layout": "auto"},
        ]
        aligned = lyrics_engine.align_and_modulate_cues(cues, music_data, wav, FF, 0.0, 10.0, base_font_px=50)
        self.assertEqual(len(aligned), 2)
        q_cue, l_cue = aligned[0], aligned[1]

        # Word/char alignment spans full cue monotonically
        for c in aligned:
            self.assertGreaterEqual(len(c["tokens"]), 6)
            starts = [t["start"] for t in c["tokens"]]
            self.assertEqual(starts, sorted(starts))
            self.assertAlmostEqual(c["tokens"][0]["start"], c["start"], delta=0.05)
            self.assertAlmostEqual(c["tokens"][-1]["end"], c["end"], delta=0.05)

        # Loud chorus MUST have strictly larger volume-driven font size than quiet verse!
        self.assertGreater(l_cue["size_scale"], q_cue["size_scale"])
        self.assertGreater(l_cue["font_px"], q_cue["font_px"])

        # Chorus tokens hitting drums MUST have elevated weight (>= 700), while quiet verse has 0 drum hits!
        self.assertEqual(q_cue["drum_accent_count"], 0)
        self.assertGreaterEqual(l_cue["drum_accent_count"], 3)
        self.assertTrue(any(t["weight"] >= 700 for t in l_cue["tokens"]))

    def test_subject_aware_layout_and_palette_matching(self):
        # Frame 1: Clean dark blue sky except warm anime skin-colored character portrait right in bottom-center!
        fr_bot = np.full((360, 640, 3), (22, 38, 78), dtype=np.uint8)
        fr_bot[255:355, 190:450] = (238, 194, 168)  # warm anime skin face in bottom_cinema
        fr_bot[275:292, 240:400] = (30, 25, 45)     # eyes / crisp high-contrast features
        lay1 = lyrics_engine.detect_subject_and_auto_layout([fr_bot], "auto", "kinetic_design")
        self.assertNotEqual(lay1["layout_zone"], "bottom_cinema", f"Should avoid subject in bottom_cinema: {lay1}")
        self.assertIn(lay1["layout_zone"], ("right_tategaki", "left_tategaki", "top_sky_strip"))

        # Multi-frame shot-boundary union test (reproduces the exact mid-lyric cut bug onto Taki's face!):
        # Shot 1: totally clear sky; Shot 2: large character close-up filling center & upper-right!
        fr_clear = np.full((360, 640, 3), (38, 62, 110), dtype=np.uint8)
        fr_taki = np.full((360, 640, 3), (95, 102, 118), dtype=np.uint8)
        fr_taki[30:260, 230:530] = (234, 186, 156)  # face filling center + upper_right
        fr_taki[90:120, 290:470] = (30, 38, 65)     # eyes right in upper_right
        lay_multi = lyrics_engine.detect_subject_and_auto_layout([fr_clear, fr_taki], "auto", "kinetic_design")
        self.assertNotIn(lay_multi["layout_zone"], ("upper_right", "upper_left", "center_stage"))
        self.assertIn(lay_multi["layout_zone"], ("bottom_cinema", "left_tategaki", "right_tategaki"))
        self.assertGreaterEqual(lay_multi["frames_sampled"], 2)

        # Frame 2: Warm golden sunset sky -> palette accent should be warm (R > B) vs cool night (B > R)
        fr_warm = np.full((360, 640, 3), (235, 145, 72), dtype=np.uint8)
        pal_cool = lyrics_engine.match_scene_palette(fr_bot)
        pal_warm = lyrics_engine.match_scene_palette(fr_warm)
        self.assertGreater(pal_cool["accent_rgb"][2], pal_cool["accent_rgb"][0])
        self.assertGreater(pal_warm["accent_rgb"][0], pal_warm["accent_rgb"][2])

    def test_tategaki_vertical_japanese_layout_and_punctuation(self):
        audit = fonts_license.discover_and_audit_fonts()
        fmap = {k: (v["path"] if v else "") for k, v in audit["selected"].items()}
        for zone in ("right_tategaki", "left_tategaki"):
            cue = {
                "id": 1, "start": 0.0, "end": 4.0,
                "langs": {"ja": "僕らタイムフライヤー「君の名は…」", "zh": "我们穿行于时间", "en": "We are time flyers"},
                "primary_lang": "ja",
                "transform": "none",
                "layout_info": {
                    "layout_zone": zone, "orientation": "vertical",
                    "anchor_norm": [0.915 if zone == "right_tategaki" else 0.085, 0.46],
                    "closeup_scale": 0.92,
                },
                "palette": {"halo_rgb": [12, 18, 32], "accent_rgb": [140, 210, 255]},
                "ink_mode": "light_on_dark",
                "halo_boost": 1.0,
                "tokens": [
                    {"text": ch, "start": i * 0.25, "end": (i + 1) * 0.25, "font_px": 46, "drum_hit": i == 4, "weight": 800 if i == 4 else 520}
                    for i, ch in enumerate("僕らタイムフライヤー「君の名は…」")
                ],
            }
            ov, bb = lyrics_engine.render_kinetic_cue_rgba(cue, 2.5, 1280, 720, fmap)
            self.assertGreater(bb[3] - bb[1], 180, f"{zone} vertical column should span vertically")
            # Outer rail must stay clear of the central face zone [30%..70%] for primary text!
            arr = np.asarray(ov)
            center_alpha = float(arr[80:560, 400:880, 3].mean())
            self.assertLess(center_alpha, 0.5, f"{zone} must keep center 70% clear of text, got {center_alpha}")
        # Verify vertical punctuation mapping
        self.assertEqual(lyrics_engine.VERTICAL_PUNCT_MAP["ー"], "｜")
        self.assertEqual(lyrics_engine.VERTICAL_PUNCT_MAP["「"], "﹁")
        self.assertEqual(lyrics_engine.VERTICAL_PUNCT_MAP["…"], "⋮")

    def test_curved_rotated_perspective_and_occlusion_rendering(self):
        audit = fonts_license.discover_and_audit_fonts()
        fmap = {k: (v["path"] if v else "") for k, v in audit["selected"].items()}
        cue = {
            "id": 1, "start": 0.0, "end": 4.0,
            "langs": {"ja": "君の名は", "zh": "你的名字", "en": "Your Name"},
            "primary_lang": "ja",
            "layout_info": {"anchor_norm": [0.5, 0.52]},
            "palette": {"halo_rgb": [12, 18, 32], "accent_rgb": [130, 225, 255]},
            "halo_boost": 1.0, "use_scrim": False,
            "tokens": [
                {"text": ch, "start": i * 0.4, "end": (i + 1) * 0.4, "font_px": 74, "drum_hit": i == 2, "weight": 800 if i == 2 else 450}
                for i, ch in enumerate("君の名は")
            ],
        }
        renders = {}
        for tr in ("none", "arc_up", "arc_down", "wave", "rotate", "perspective_left", "perspective_right", "perspective_tilt"):
            c_tr = dict(cue, transform=tr)
            ov, bb = lyrics_engine.render_kinetic_cue_rgba(c_tr, 2.0, 640, 360, fmap)
            self.assertGreater(bb[2] - bb[0], 40, f"{tr} produced empty bbox")
            renders[tr] = np.asarray(ov)
        # Curved & 3D perspective renders must visibly differ from flat 'none'
        for tr in ("arc_up", "rotate", "perspective_left", "perspective_tilt"):
            diff = float(np.abs(renders[tr].astype(float) - renders["none"].astype(float)).mean())
            self.assertGreater(diff, 0.5, f"{tr} should produce distinct transformed pixels")

        # Foreground subject occlusion test: clear bright sky + crisp dark/skin figure standing in center!
        sky = np.full((360, 640, 3), (125, 190, 245), dtype=np.uint8)
        # Central character silhouette (head + shoulders in center x=275..365, y=95..355)
        sky[100:185, 290:350] = (240, 198, 174)  # face
        sky[185:358, 265:375] = (34, 42, 68)     # jacket
        matte, conf = lyrics_engine.compute_foreground_subject_mask(sky)
        self.assertGreaterEqual(conf, 0.42, f"Expected clean sky/character separation, got conf={conf}")
        self.assertGreater(float(matte[230:300, 300:340].mean()), 0.65)  # center body opaque
        self.assertLess(float(matte[20:100, 20:120].mean()), 0.15)       # corner sky background

        cue_occ = dict(cue, transform="none", occlusion_enabled=True, occlusion_active=True)
        comp_fn = lyrics_engine.create_frame_overlay_compositor([cue_occ], 640, 360, True, fmap)
        out_occ = comp_fn(sky, sky, 2.0, 48)
        comp_front_fn = lyrics_engine.create_frame_overlay_compositor([cue_occ], 640, 360, False, fmap)
        out_front = comp_front_fn(sky, sky, 2.0, 48)
        # Center character pixels MUST stay closer to original jacket color when occluded than when text sits in front!
        err_occ = float(np.abs(out_occ[185:260, 285:355].astype(float) - sky[185:260, 285:355].astype(float)).mean())
        err_front = float(np.abs(out_front[185:260, 285:355].astype(float) - sky[185:260, 285:355].astype(float)).mean())
        self.assertLess(err_occ, err_front * 0.5, f"Character should occlude lyric pixels! occ={err_occ} vs front={err_front}")

    def test_wcag_readability_qc_and_auto_remediation_on_bright_white(self):
        # Pure blinding white frame -> v1.4.1 switches to Adaptive Dark-Ink Polarity with ZERO dark boxes!
        white_vid = self.home / "white.mp4"
        raw = bytes((248, 248, 248)) * (320 * 180) * 48
        subprocess.run([
            FF, "-y", "-v", "error", "-nostdin",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "320x180", "-framerate", "24", "-i", "-",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(white_vid),
        ], input=raw, check=True)
        lyr = self.home / "bright.json"
        lyr.write_text(json.dumps([
            {"start": 0.2, "end": 1.8, "zh": "纯白背景自适应深墨字测试", "en": "Bright white adaptive ink QC"}
        ], ensure_ascii=False), encoding="utf-8")
        music_data = {"start": 0.0, "end": 2.0, "hits": [], "spectrum": []}
        res = lyrics_engine.build_kinetic_lyrics_package(
            lyr, music_data, None, white_vid, None, self.home / "qc_out",
            ffmpeg=FF, width=640, height=360, style_preset="minimal_cinema",
        )
        cue0 = res["aligned_cues"][0]
        c0 = cue0["readability_qc"]
        self.assertTrue(res["qc_summary"]["no_dark_box_enforced"])
        self.assertEqual(res["qc_summary"]["dark_box_count"], 0)
        self.assertFalse(cue0.get("use_scrim", False))
        self.assertEqual(cue0["ink_mode"], "dark_on_light", f"Blinding white should switch to dark_on_light ink: {cue0}")
        self.assertGreaterEqual(c0["contrast_after"], 4.5, f"Adaptive dark ink on white must pass WCAG AA: {c0}")
        self.assertTrue(c0["wcag_aa_pass"])
        self.assertTrue((self.home / "qc_out" / "readability_qc.csv").is_file())
        self.assertTrue((self.home / "qc_out" / "font_license_report.json").is_file())
        self.assertTrue((self.home / "qc_out" / "lyrics_kinetic.ass").is_file())

    def test_lyrics_cli_check_fonts_and_consent(self):
        r_f = subprocess.run([sys.executable, "-B", str(LYRICS_CLI), "check-fonts"], capture_output=True)
        self.assertEqual(r_f.returncode, 0, r_f.stderr.decode("utf-8", "replace"))
        data = json.loads(r_f.stdout.decode("utf-8"))
        self.assertGreater(data["scanned_count"], 0)

        # Design mode with --audio requires --approved lyrics
        m_p = self.home / "m.json"
        m_p.write_text('{"start":0,"end":5,"hits":[],"spectrum":[]}', encoding="utf-8")
        l_p = self.home / "l.srt"
        l_p.write_text("1\n00:00:00,500 --> 00:00:03,000\n测试字幕\n", encoding="utf-8")
        r_nc = subprocess.run([
            sys.executable, "-B", str(LYRICS_CLI), "design",
            "--lyrics", str(l_p), "--music-analysis", str(m_p),
            "--audio", str(self.home / "missing.wav"), "--out", str(self.home / "d_out"),
        ], capture_output=True)
        self.assertEqual(r_nc.returncode, 3)


if __name__ == "__main__":
    unittest.main()
