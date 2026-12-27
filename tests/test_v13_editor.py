"""Automated tests for Anime MAD Editor v1.3.0:
3-proposal timelines, 15s sound previews, action-match transitions, Bezier speed ramps,
split-screens/masks, shot deduplication, surgical partial revision + hybrid remix,
checkpoint/resume, and editable NLE exchange (.otio/.xml/.edl/.csv).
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
import xml.etree.ElementTree as ET

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "anime-mad-editor" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import effects
import exchange
import timelines

ANALYZE = SCRIPTS / "analyze.py"
EDITOR = SCRIPTS / "editor.py"
FF = os.environ.get("FFMPEG_BINARY") or shutil.which("ffmpeg")
if not FF:
    from imageio_ffmpeg import get_ffmpeg_exe
    FF = get_ffmpeg_exe()


def _make_synth_wav(path: Path, seconds: float = 24.0, bpm: float = 120.0):
    sr = 22050
    n = int(round(sr * seconds))
    sig = np.zeros(n, dtype=np.float64)
    t_hit = np.arange(1600) / sr
    beat = 60.0 / bpm
    k = 0
    while k * beat + 0.25 < seconds - 0.2:
        t0 = k * beat + 0.25
        # Leave a brief sustained breath around 6.0-7.8s for contrast
        if 6.0 <= t0 <= 7.6:
            k += 1
            continue
        i0 = int(round(t0 * sr))
        freq = 72.0 if k % 2 == 0 else 4800.0
        amp = 0.85 if k % 4 == 0 else 0.55
        hit = amp * np.sin(2.0 * np.pi * freq * t_hit) * np.exp(-38.0 * t_hit)
        ln = min(len(hit), n - i0)
        sig[i0:i0 + ln] += hit[:ln]
        k += 1
    # Soft warm pad in 6.0..7.8s
    s0, s1 = int(6.0 * sr), min(n, int(7.8 * sr))
    tp = np.arange(s1 - s0) / sr
    sig[s0:s1] += 0.22 * np.sin(2.0 * np.pi * 330.0 * tp)
    pcm = np.clip(sig * 28000.0, -32767, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setparams((1, 2, sr, n, "NONE", ""))
        wf.writeframes(pcm.tobytes())


def _make_synth_multishot_video(path: Path, n_shots: int = 18, shot_sec: float = 1.8, fps: int = 24):
    """Create a rich multi-shot 320x180 video with distinct colors & motion per shot."""
    w, h = 320, 180
    palette = [
        (210, 75, 65), (50, 130, 225), (65, 195, 130), (235, 175, 55),
        (165, 85, 215), (45, 185, 200), (225, 110, 145), (120, 150, 70),
        (85, 95, 205), (200, 135, 80), (40, 165, 145), (185, 65, 125),
    ]
    n_f = int(round(shot_sec * fps))
    cmd = [
        FF, "-y", "-v", "error", "-nostdin",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-framerate", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p", str(path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for si in range(n_shots):
            base = palette[si % len(palette)]
            for fi in range(n_f):
                fr = np.full((h, w, 3), base, dtype=np.uint8)
                # Moving bright rectangle creates genuine optical motion on odd shots
                speed = 6 if (si % 2 == 1) else 1
                x0 = (si * 29 + fi * speed) % (w - 60)
                y0 = 35 + ((si * 17) % 60)
                fr[y0:y0 + 55, x0:x0 + 55] = (245, 245, 245) if si % 3 == 0 else (25, 35, 55)
                proc.stdin.write(fr.tobytes())
    finally:
        proc.stdin.close()
    assert proc.wait() == 0


class V13EditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls._tmp.name)
        cls.wav = cls.base / "song.wav"
        cls.vid = cls.base / "anime.mp4"
        cls.m_dir = cls.base / "music_an"
        cls.s_dir = cls.base / "shots_an"
        _make_synth_wav(cls.wav, seconds=24.0, bpm=120.0)
        _make_synth_multishot_video(cls.vid, n_shots=26, shot_sec=1.6, fps=24)

        subprocess.run([
            sys.executable, "-B", str(ANALYZE), "music", str(cls.wav),
            "--out", str(cls.m_dir), "--ffmpeg", FF,
            "--approved", "music", "--requirements", "test v13", "--timeline-fps", "24",
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run([
            sys.executable, "-B", str(ANALYZE), "shots", str(cls.vid),
            "--out", str(cls.s_dir), "--ffmpeg", FF,
            "--approved", "shots", "--requirements", "test v13", "--sample-fps", "12",
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.music_json = cls.m_dir / "analysis.json"
        cls.shots_json = cls.s_dir / "analysis.json"
        cls.music_data = json.loads(cls.music_json.read_text("utf-8"))
        cls.shots_data = json.loads(cls.shots_json.read_text("utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_consent_required(self):
        out = self.base / "no_consent_out"
        run = subprocess.run([
            sys.executable, "-B", str(EDITOR), "propose",
            "--music-analysis", str(self.music_json),
            "--shots-analysis", str(self.shots_json),
            "--video", str(self.vid), "--audio", str(self.wav),
            "--out", str(out), "--ffmpeg", FF,
        ], stdin=subprocess.DEVNULL, capture_output=True)
        self.assertEqual(run.returncode, 3)
        self.assertFalse(out.exists())

    def test_three_timelines_distinct_and_deduplicated(self):
        plans = timelines.build_three_timelines(self.music_data, self.shots_data, 2.0, 17.0, fps=24.0, lang="zh")
        self.assertEqual(set(plans.keys()), {"A", "B", "C"})
        for pid, tl in plans.items():
            self.assertEqual(tl["total_frames"], 360, f"Plan {pid} must be exact 15s = 360f")
            self.assertTrue(tl["dedup_verified"], f"Plan {pid} should not duplicate shots")
            # Check strict non-overlap across all clip source intervals
            intervals = []
            for c in tl["clips"]:
                intervals.append((c["src_start"], c["src_end"]))
                for ex in c.get("composite_sources") or []:
                    intervals.append((ex["src_start"], ex["src_end"]))
            intervals.sort()
            for (a0, a1), (b0, b1) in zip(intervals, intervals[1:]):
                self.assertLessEqual(a1, b0 + 1e-4, f"Plan {pid} overlapped shot reuse: {(a0, a1)} vs {(b0, b1)}")

        # Plan B (rhythm) should cut faster than Plan A (narrative)
        self.assertGreater(plans["B"]["clip_count"], plans["A"]["clip_count"])
        self.assertEqual(plans["A"]["subtitle_style"], "minimal_cinema")
        self.assertEqual(plans["B"]["subtitle_style"], "kinetic_impact")
        self.assertEqual(plans["C"]["subtitle_style"], "kinetic_design")

        # Tiny 2-shot pool must honestly report dedup_verified=False rather than silently hiding reuse
        tiny_shots = {"shots": self.shots_data["shots"][:2]}
        tiny_tl = timelines.build_plan_timeline("B", self.music_data, tiny_shots, 2.0, 17.0, fps=24.0)
        self.assertFalse(tiny_tl["dedup_verified"])
        self.assertGreater(tiny_tl["forced_reuse_count"], 0)

    def test_speed_ramp_curves_monotonic_and_1x_anchored(self):
        for mode in ("constant_1x", "fast_in", "fast_out", "impact_breath"):
            pos, vel = effects.compute_speed_ramp_curve(out_frames=36, take_frames=48, mode=mode, peak=1.55)
            self.assertEqual(len(pos), 36)
            self.assertTrue(np.all(np.diff(pos) >= -1e-9), f"{mode} must be monotonic")
            self.assertGreaterEqual(pos[0], 0.0)
            self.assertLessEqual(pos[-1], 47.0 + 1e-6)
            if mode == "fast_in":
                # Tail 40% anchored calmly near 1.00x
                self.assertLess(abs(float(np.mean(vel[-12:])) - 1.0), 0.12)
                self.assertGreater(float(vel[0]), float(vel[-1]))
            if mode == "fast_out":
                self.assertLess(abs(float(np.mean(vel[:12])) - 1.0), 0.12)
                self.assertGreater(float(vel[-2]), float(vel[0]))

    def test_all_composites_and_transitions_clean(self):
        f1 = np.full((12, 180, 320, 3), (220, 60, 60), dtype=np.uint8)
        f2 = np.full((12, 180, 320, 3), (50, 140, 230), dtype=np.uint8)
        f3 = np.full((12, 180, 320, 3), (60, 210, 120), dtype=np.uint8)
        for cmode in ("split_2h", "split_2v", "split_3v", "mask_diag", "mask_circle", "mask_letterbox"):
            res = effects.apply_composite(f1, [f2, f3], cmode)
            self.assertEqual(res.shape, f1.shape)
            # Mid-animation or final frame should clearly differ from plain f1
            probe_idx = 2 if cmode == "mask_circle" else -1
            self.assertGreater(float(np.abs(res[probe_idx].astype(float) - f1[probe_idx].astype(float)).mean()), 4.0, cmode)

        for tr in ("whip_pan", "zoom_blur", "match_flash", "scale_flow", "motion_push", "optical_bloom", "luma_dissolve"):
            seam = effects.apply_transition_seam(f1[:6], f2[:6], tr, direction="auto" if tr == "whip_pan" else "diag")
            self.assertEqual(seam.shape, (6, 180, 320, 3))
            # Midpoint must be distinct from both pure f1 and pure f2
            mid = seam[2].astype(float)
            self.assertGreater(float(np.abs(mid - f1[2]).mean()), 5.0, tr)
            self.assertGreater(float(np.abs(mid - f2[2]).mean()), 5.0, tr)

    def test_clean_clip_edges_removes_stray_flash_frames(self):
        # 12-frame calm blue shot with 1 stray red head flash + 2 stray bright green tail flashes
        base = np.full((12, 180, 320, 3), (40, 80, 160), dtype=np.uint8)
        base[0] = (240, 30, 30)     # stray 1-frame previous-shot flash
        base[-2] = (30, 235, 60)    # stray 2-frame next-shot flash
        base[-1] = (30, 235, 60)
        cleaned, trimmed = effects.clean_clip_edges(base)
        self.assertEqual(cleaned.shape, base.shape)
        self.assertEqual(trimmed, 3)
        self.assertTrue(np.array_equal(cleaned[0], base[1]))
        self.assertTrue(np.array_equal(cleaned[-1], base[-3]))
        self.assertTrue(np.array_equal(cleaned[-2], base[-3]))

    def test_estimate_motion_direction_2d_fft_phase_correlation(self):
        # Textured checkerboard + geometric scene translating strictly RIGHT (+6px/f) and strictly UP (-6px/f)
        rng = np.random.default_rng(42)
        tex = rng.integers(30, 230, size=(180, 320, 3), dtype=np.uint8)
        # Smooth blocks so downsampled 128x72 keeps crisp phase features
        tex = np.repeat(np.repeat(tex[::6, ::6], 6, axis=0), 6, axis=1)
        seq_right = np.stack([np.roll(tex, shift=i * 8, axis=1) for i in range(6)], axis=0)
        mv_r = effects.estimate_motion_direction(seq_right)
        self.assertEqual(mv_r["direction"], "right", f"Expected right motion, got {mv_r}")
        self.assertGreater(mv_r["dx"], 1.5)

        seq_up = np.stack([np.roll(tex, shift=-i * 8, axis=0) for i in range(6)], axis=0)
        mv_u = effects.estimate_motion_direction(seq_up)
        self.assertEqual(mv_u["direction"], "up", f"Expected up motion, got {mv_u}")
        self.assertLess(mv_u["dy"], -1.5)

    def test_hdr_auto_tonemap_only_when_hdr(self):
        vf_sdr = effects.build_scale_tonemap_vf({"is_hdr": False}, 1280, 720)
        vf_hdr = effects.build_scale_tonemap_vf({"is_hdr": True}, 1280, 720)
        self.assertNotIn("tonemap=", vf_sdr)
        self.assertIn("tonemap=tonemap=mobius", vf_hdr)

    def test_propose_3x15s_previews_and_exchange_formats(self):
        out = self.base / "propose_run"
        run = subprocess.run([
            sys.executable, "-B", str(EDITOR), "propose",
            "--music-analysis", str(self.music_json),
            "--shots-analysis", str(self.shots_json),
            "--video", str(self.vid), "--audio", str(self.wav),
            "--out", str(out), "--width", "320", "--height", "180",
            "--start", "2.0", "--end", "17.0",
            "--plans", "A", "B", "C",
            "--ffmpeg", FF, "--approved", "edit", "--lang", "zh",
        ], stdin=subprocess.DEVNULL, capture_output=True)
        self.assertEqual(run.returncode, 0, run.stderr.decode("utf-8", "replace"))
        self.assertTrue((out / "proposals-ABC.txt").is_file())
        rep_html = out / "preview_report.html"
        self.assertTrue(rep_html.is_file(), "Missing offline preview_report.html")
        rep_txt = rep_html.read_text("utf-8")
        self.assertNotIn("http://", rep_txt)
        self.assertNotIn("https://", rep_txt)
        self.assertIn("A-v01.mp4", rep_txt)
        self.assertIn("Zero Dark Boxes", rep_txt)

        for pid in ("A", "B", "C"):
            mp4 = out / f"{pid}-v01.mp4"
            self.assertTrue(mp4.is_file() and mp4.stat().st_size > 10000, f"Missing preview {mp4}")
            # Verify all 4 editable exchange files!
            ex_dir = out / "exchange" / pid
            otio = json.loads((ex_dir / f"timeline-{pid}.otio").read_text("utf-8"))
            self.assertEqual(otio["OTIO_SCHEMA"], "Timeline.1")
            xml_root = ET.fromstring((ex_dir / f"timeline-{pid}.xml").read_bytes())
            self.assertEqual(xml_root.tag, "xmeml")
            edl_txt = (ex_dir / f"timeline-{pid}.edl").read_text("utf-8")
            self.assertIn("TITLE: AnimeMADEditor_", edl_txt)
            self.assertTrue((ex_dir / f"timeline-{pid}.csv").is_file())

    def test_directive_parsing_partial_revision_and_cache_reuse(self):
        # 1. Verify natural-language ZH/EN directive parser
        zh_dir = timelines.parse_remix_directive("保留 A 方案的剧情，使用 B 方案的卡点和 C 方案的字幕，重新制作第 30 到 45 秒")
        self.assertEqual(zh_dir, {"story_plan": "A", "rhythm_plan": "B", "subtitle_plan": "C", "revise_range": (30.0, 45.0)})
        en_dir = timelines.parse_remix_directive("Keep plan A story, use plan B rhythm and plan C subtitles, revise 12 to 20s")
        self.assertEqual(en_dir, {"story_plan": "A", "rhythm_plan": "B", "subtitle_plan": "C", "revise_range": (12.0, 20.0)})

        # 2. Render full 20s Plan A first, then surgically revise ONLY 6-14s with A story + B rhythm + C subtitles!
        out = self.base / "revise_run"
        r1 = subprocess.run([
            sys.executable, "-B", str(EDITOR), "render",
            "--music-analysis", str(self.music_json),
            "--shots-analysis", str(self.shots_json),
            "--video", str(self.vid), "--audio", str(self.wav),
            "--out", str(out), "--plan", "A", "--start", "1.0", "--end", "21.0",
            "--width", "320", "--height", "180", "--output-name", "base-A.mp4",
            "--ffmpeg", FF, "--approved", "edit",
        ], stdin=subprocess.DEVNULL, capture_output=True)
        self.assertEqual(r1.returncode, 0, r1.stderr.decode("utf-8", "replace"))

        r2 = subprocess.run([
            sys.executable, "-B", str(EDITOR), "revise",
            "--music-analysis", str(self.music_json),
            "--shots-analysis", str(self.shots_json),
            "--video", str(self.vid), "--audio", str(self.wav),
            "--out", str(out), "--timeline", str(out / "timeline-A.json"),
            "--directive", "保留 A 方案的剧情，使用 B 方案的卡点和 C 方案的字幕，重新制作第 7 到 14 秒",
            "--width", "320", "--height", "180", "--output-name", "revised-ABC.mp4",
            "--ffmpeg", FF, "--approved", "edit",
        ], stdin=subprocess.DEVNULL, capture_output=True)
        self.assertEqual(r2.returncode, 0, r2.stderr.decode("utf-8", "replace"))
        rep = json.loads((out / "revision_report.json").read_text("utf-8"))
        # Untouched prefix & suffix clips MUST be reused straight from cache!
        self.assertGreaterEqual(rep["revision"]["untouched_prefix_clips"], 1)
        self.assertGreaterEqual(rep["revision"]["untouched_suffix_clips"], 1)
        self.assertGreaterEqual(rep["render_stats"]["reused_clips"], 2)
        self.assertGreater(rep["render_stats"]["rebuilt_clips"], 0)
        self.assertEqual(rep["render_stats"]["frames_written"], 480)  # exact 20s @ 24fps!
        self.assertEqual(rep["revision"]["story_plan"], "A")
        self.assertEqual(rep["revision"]["rhythm_plan"], "B")
        self.assertEqual(rep["revision"]["subtitle_plan"], "C")
        self.assertTrue((out / "revised-ABC.mp4").is_file())

    def test_checkpoint_interrupt_and_resume(self):
        out = self.base / "resume_run"
        # First run simulates interruption after 2 newly rendered clips -> exit code 4
        r_int = subprocess.run([
            sys.executable, "-B", str(EDITOR), "render",
            "--music-analysis", str(self.music_json),
            "--shots-analysis", str(self.shots_json),
            "--video", str(self.vid), "--audio", str(self.wav),
            "--out", str(out), "--plan", "B", "--start", "2.0", "--end", "10.0",
            "--width", "320", "--height", "180", "--output-name", "resumed.mp4",
            "--simulate-interrupt-after", "2",
            "--ffmpeg", FF, "--approved", "edit",
        ], stdin=subprocess.DEVNULL, capture_output=True)
        self.assertEqual(r_int.returncode, 4, r_int.stderr.decode("utf-8", "replace"))
        cp = json.loads((out / "checkpoint.json").read_text("utf-8"))
        self.assertEqual(cp["status"], "interrupted")
        self.assertEqual(len(cp["completed_clips"]), 2)
        self.assertFalse((out / "resumed.mp4").exists())

        # Second run resumes from checkpoint.json -> reuses the 2 completed clips and finishes cleanly!
        r_res = subprocess.run([
            sys.executable, "-B", str(EDITOR), "render",
            "--music-analysis", str(self.music_json),
            "--shots-analysis", str(self.shots_json),
            "--video", str(self.vid), "--audio", str(self.wav),
            "--out", str(out), "--timeline", str(out / "timeline-B.json"),
            "--width", "320", "--height", "180", "--output-name", "resumed.mp4",
            "--resume", "--ffmpeg", FF, "--approved", "edit",
        ], stdin=subprocess.DEVNULL, capture_output=True)
        self.assertEqual(r_res.returncode, 0, r_res.stderr.decode("utf-8", "replace"))
        res_data = json.loads(r_res.stdout.decode("utf-8"))
        self.assertGreaterEqual(res_data["render_stats"]["reused_clips"], 2)
        self.assertEqual(res_data["render_stats"]["frames_written"], 192)  # exact 8s @ 24fps
        self.assertTrue((out / "resumed.mp4").is_file())


if __name__ == "__main__":
    unittest.main()
