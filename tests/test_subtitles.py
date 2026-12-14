"""Subtitle checks on generated fixtures only. No downloads or user media."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/anime-mad-editor/scripts/subtitles.py"
FF = os.environ.get("FFMPEG_BINARY") or shutil.which("ffmpeg")
if not FF:
    from imageio_ffmpeg import get_ffmpeg_exe
    FF = get_ffmpeg_exe()


class Subtitles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.video = self.root / "影片 1.mkv"
        self.sidecar = self.video.with_suffix(".srt")
        self.muxed = self.root / "字幕付き.mkv"
        self.output = self.root / "edit.mkv"

    def ff(self, *args):
        return subprocess.check_output([FF, "-nostdin", "-v", "error", "-n", *map(str, args)])

    def fixture(self):
        self.sidecar.write_text("1\n00:00:00,100 --> 00:00:00,800\nCaption\n", encoding="utf8")
        # Draw a permanent mark in the lower frame to model text baked into pixels.
        self.ff("-f", "lavfi", "-i", "color=blue:s=160x90:r=24:d=1,drawbox=x=55:y=78:w=50:h=4:c=white:t=fill",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-map", "0:V", "-map", "1:a",
                "-c:v", "ffv1", "-c:a", "pcm_s16le", self.video)
        self.ff("-i", self.video, "-i", self.sidecar, "-map", "0", "-map", "1:s", "-map", "1:s",
                "-metadata:s:s:0", "language=eng", "-disposition:s:1", "forced", "-c", "copy", self.muxed)

    def cli(self, mode, source, *args, rc=0, approved=True):
        cmd = [sys.executable, "-B", str(SCRIPT), mode, str(source), "--ffmpeg", FF]
        if mode == "strip":
            cmd.extend(["--out", str(self.output)])
        if approved:
            cmd.extend(["--approved", mode])
        env = dict(os.environ, PYTHONUTF8="1")
        run = subprocess.run(cmd + list(args), capture_output=True, stdin=subprocess.DEVNULL, env=env)
        self.assertEqual(run.returncode, rc, run.stderr.decode("utf8", "replace"))
        return run.stdout.decode("utf8")

    def test_declined_or_mismatched_mode(self):
        self.cli("check", self.video, rc=3, approved=False)
        self.cli("strip", self.video, "--approved", "check", rc=3, approved=False)
        self.assertFalse(self.output.exists())

    def test_check_forced_and_no_write(self):
        self.fixture()
        before = sorted(self.root.iterdir())
        r = self.cli("check", self.muxed, "--lang", "zh")
        self.assertIn("独立字幕轨数 2", r)
        self.assertIn("强制显示的字幕轨数 1", r)
        self.assertEqual(before, sorted(self.root.iterdir()))

    def test_stream_copy_preserves_pixels_audio_and_source(self):
        self.fixture()
        before = hashlib.sha256(self.muxed.read_bytes()).digest()
        result = self.cli("strip", self.muxed, "--lang", "ja")
        self.assertIn("焼き付け字幕は残ります", result)
        self.assertEqual(before, hashlib.sha256(self.muxed.read_bytes()).digest())
        self.assertIn("tracks 0", self.cli("check", self.output))
        for selector in ["0:v:0", "0:a:0"]:
            def digest(file):
                return self.ff("-i", file, "-map", selector, "-f", "hash", "-hash", "sha256", "-")
            self.assertEqual(digest(self.muxed), digest(self.output))

    def test_no_tracks_sidecar_and_baked_mark(self):
        self.fixture()
        before = self.sidecar.read_bytes()
        r = self.cli("strip", self.video, "--lang", "zh")
        self.assertIn("请客户提供无字幕版", r)
        self.assertIn("未创建副本", r)
        self.assertFalse(self.output.exists())
        self.assertEqual(before, self.sidecar.read_bytes())

    def test_no_overwrite_or_invalid_input(self):
        self.fixture()
        self.output.write_bytes(b"keep me")
        self.cli("strip", self.muxed, rc=2)
        self.assertEqual(self.output.read_bytes(), b"keep me")
        self.cli("check", self.sidecar, rc=2)
        self.output = self.muxed
        self.cli("strip", self.muxed, rc=2)

    def test_inspect_parses_ffmpeg_6_and_7_layouts(self):
        import importlib.util
        from unittest.mock import patch
        spec = importlib.util.spec_from_file_location("subtitles", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ff6_log = (
            "Input #0, matroska,webm, from 'a.mkv':\n"
            "  Metadata:\n    title : Stream #0:9: Subtitle: fake\n"
            "Output #0, null, to 'pipe:':\n"
            "  Stream #0:0: Video: ffv1\n"
            "  Stream #0:1: Audio: pcm_s16le\n"
            "  Stream #0:2(eng): Subtitle: subrip (forced)\n"
            "Stream mapping:\n"
            "  Stream #0:0 -> #0:0 (copy)\n"
            "  Stream #0:1 -> #0:1 (copy)\n"
            "  Stream #0:2 -> #0:2 (copy)\n"
            "[out#0/null @ 0x1] video:0kB\n"
        ).encode("utf8")
        ff9_log = (
            "Input #0, matroska,webm, from 'a.mkv':\n"
            "Stream mapping:\n"
            "  Stream #0:0 -> #0:0 (copy)\n"
            "  Stream #0:1 -> #0:1 (copy)\n"
            "  Stream #0:2 -> #0:2 (copy)\n"
            "Output #0, null, to 'pipe:':\n"
            "  Stream #0:0: Video: ffv1\n"
            "  Stream #0:1: Audio: pcm_s16le\n"
            "  Stream #0:2(eng): Subtitle: subrip (forced)\n"
            "[out#0/null @ 0x1] video:0kB\n"
        ).encode("utf8")
        for label, payload in (("ffmpeg6", ff6_log), ("ffmpeg9", ff9_log)):
            with self.subTest(layout=label), patch.object(
                subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"", payload)
            ):
                counts = mod.inspect("ffmpeg", self.video)
                self.assertEqual((counts["Video"], counts["Audio"], counts["Subtitle"], counts["Forced"]), (1, 1, 1, 1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
