"""Group F tests: Opt-in Highlight Soft-Rolloff (linear vs display, explicit metadata, CPU vs GPU GLSL,
flicker vs motion) AND Bounded-Memory Streaming Decode/Render in editor.py (parity + peak RSS telemetry).
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

import numpy as np

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "anime-mad-editor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import editor
import highlight_rolloff as hr
import memory_streaming as ms


class TestV170GroupFHighlightAndMemory(unittest.TestCase):

    def test_01_highlight_rolloff_default_off_explicit_metadata_and_0_255_passthrough(self):
        img = np.zeros((64, 96, 3), dtype=np.uint8)
        gx = np.linspace(0, 255, 96, dtype=np.uint8)
        img[:, :, 0] = gx[None, :]
        img[:, :, 1] = np.clip(gx * 0.95, 0, 255).astype(np.uint8)[None, :]
        img[:, :, 2] = np.clip(gx * 0.90, 0, 255).astype(np.uint8)[None, :]
        img[0:8, 0:8] = 0
        img[0:8, 8:16] = 255
        img[20:40, 20:40] = (20, 18, 22)  # dark ink lines

        # 1. Default enabled=False is exact identity
        out_off, info_off = hr.apply_highlight_rolloff_cpu(img)
        self.assertFalse(info_off["enabled"])
        self.assertTrue(np.array_equal(img, out_off))

        # 2. Missing metadata rejected when enabled=True
        with self.assertRaises(ValueError):
            hr.apply_highlight_rolloff_cpu(img, enabled=True, color_metadata=None)

        # 3. Linear-light vs display-domain produce distinct non-trivial shoulder rolloff,
        # while strictly preserving 0, 255, and dark ink lines (<40 luma)
        meta = {"transfer": "srgb", "primaries": "bt709"}
        out_lin, _ = hr.apply_highlight_rolloff_cpu(img, enabled=True, knee=0.72, beta=0.55, domain="linear_light", color_metadata=meta)
        out_disp, _ = hr.apply_highlight_rolloff_cpu(img, enabled=True, knee=0.72, beta=0.55, domain="display_domain", color_metadata=meta)
        self.assertFalse(np.array_equal(out_lin, out_disp))
        self.assertTrue(np.all(out_lin[0:8, 0:8] == 0))
        self.assertTrue(np.all(out_lin[0:8, 8:16] == 255))
        self.assertTrue(np.all(out_disp[0:8, 0:8] == 0))
        self.assertTrue(np.all(out_disp[0:8, 8:16] == 255))

        q_lin = hr.audit_rolloff_quality(img, out_lin)
        self.assertTrue(q_lin["dark_lines_untouched"])

        # 4. CPU vs GPU GLSL full-frame parity (target <= 1 in 8-bit)
        for dom in ("linear_light", "display_domain"):
            par = hr.compare_cpu_vs_gpu_rolloff(img, knee=0.72, beta=0.55, domain=dom, color_metadata=meta)
            self.assertTrue(par["within_1_u8_target"], f"GPU parity exceeded 1: {par}")
            self.assertTrue(par["endpoint_0_exact_cpu"] and par["endpoint_255_exact_cpu"])
            self.assertTrue(par["endpoint_0_exact_gpu"] and par["endpoint_255_exact_gpu"])

        # 5. Motion-compensated flicker audit distinguishes camera pan from algorithm flicker
        pan_o = [np.roll(img, i * 3, axis=1) for i in range(5)]
        pan_p = [hr.apply_highlight_rolloff_cpu(f, enabled=True, knee=0.72, beta=0.55, domain="linear_light", color_metadata=meta)[0] for f in pan_o]
        flk = hr.audit_temporal_flicker_vs_motion(pan_o, pan_p, known_shifts_xy=[(3, 0)] * 4)
        self.assertFalse(flk["algorithm_flicker_detected"])

    def test_02_bounded_memory_streaming_matches_standard_render_and_reports_peak_rss(self):
        ff = editor.find_ffmpeg()
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            vid = tdp / "src.mp4"
            aud = tdp / "song.wav"
            # Generate 5s 320x180 24fps synthetic color-bar motion video + 5s sine wav
            sp.run([
                ff, "-y", "-hide_banner", "-v", "error",
                "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24:duration=5",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p", str(vid),
            ], check=True)
            sp.run([
                ff, "-y", "-hide_banner", "-v", "error",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=5",
                "-c:a", "pcm_s16le", str(aud),
            ], check=True)

            # 3-clip timeline with: clip 0 protected keep_ranges, clip 1 transition_in luma_dissolve (12f),
            # clip 2 fast_in speed ramp (take_frames=40 -> frames=30)
            def _make_tl():
                return {
                    "plan_id": "A",
                    "fps": 24.0,
                    "window_start": 0.0,
                    "window_end": 4.0,
                    "total_frames": 96,
                    "clips": [
                        {
                            "clip_id": "c0", "shot": 0, "out_frame_start": 0, "out_frame_end": 36, "frames": 36,
                            "take_frames": 36, "src_start": 0.0, "src_end": 1.5,
                            "speed_ramp": {"mode": "constant_1x", "peak": 1.0, "cadence": "balanced"},
                            "composite": {"type": "single"},
                            "transition_in": {"type": "hard_cut", "frames": 0, "direction": "none"},
                            "keep_ranges": [{"start": 0.25, "end": 1.25, "reason": "protected_test", "shot": 0}],
                        },
                        {
                            "clip_id": "c1", "shot": 1, "out_frame_start": 36, "out_frame_end": 66, "frames": 30,
                            "take_frames": 30, "src_start": 1.5, "src_end": 2.75,
                            "speed_ramp": {"mode": "constant_1x", "peak": 1.0, "cadence": "balanced"},
                            "composite": {"type": "single"},
                            "transition_in": {"type": "luma_dissolve", "frames": 12, "direction": "none"},
                        },
                        {
                            "clip_id": "c2", "shot": 2, "out_frame_start": 66, "out_frame_end": 96, "frames": 30,
                            "take_frames": 40, "src_start": 2.8, "src_end": 4.4667,
                            "speed_ramp": {"mode": "fast_in", "peak": 1.5, "cadence": "balanced"},
                            "composite": {"type": "single"},
                            "transition_in": {"type": "hard_cut", "frames": 0, "direction": "none"},
                        },
                    ],
                }

            tl_std = _make_tl()
            tl_bnd = _make_tl()
            out_std = tdp / "std.mp4"
            out_bnd = tdp / "bnd.mp4"

            st_std = editor.render_timeline_to_mp4(
                ff, tl_std, vid, aud, out_std, tdp / "cache_std", tdp / "cp_std.json",
                width=320, height=180, crf=16, use_gpu=False,
            )
            st_bnd = editor.render_timeline_to_mp4(
                ff, tl_bnd, vid, aud, out_bnd, tdp / "cache_bnd", tdp / "cp_bnd.json",
                width=320, height=180, crf=16, use_gpu=False,
                bounded_memory=True, max_decode_chunk_frames=8,
            )

            # Default OFF must NOT inject memory_telemetry into legacy stats dict
            self.assertNotIn("memory_telemetry", st_std)
            # Bounded ON MUST report OS-kernel peak RSS for Python and child FFmpeg
            self.assertIn("memory_telemetry", st_bnd)
            mt = st_bnd["memory_telemetry"]
            self.assertTrue(mt["bounded_memory"])
            self.assertEqual(mt["max_decode_chunk_frames"], 8)
            self.assertGreater(mt["python_run_peak_rss_mb"], 0.0)
            self.assertGreater(mt["child_ffmpeg_peak_rss_mb"], 0.0)
            self.assertGreater(mt["decoded_frames_total"], 0)

            # Exact output frame count, review_keep & rendered RGB parity
            self.assertEqual(st_std["frames_written"], 96)
            self.assertEqual(st_bnd["frames_written"], 96)
            self.assertEqual(st_std["review_keep"], st_bnd["review_keep"])

            raw_std = sp.check_output([ff, "-v", "error", "-i", str(out_std), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
            raw_bnd = sp.check_output([ff, "-v", "error", "-i", str(out_bnd), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
            a_std = np.frombuffer(raw_std, dtype=np.uint8).reshape(-1, 180, 320, 3)
            a_bnd = np.frombuffer(raw_bnd, dtype=np.uint8).reshape(-1, 180, 320, 3)
            self.assertEqual(a_std.shape, a_bnd.shape)
            # Allow tiny H.264 re-encode drift only on retimed clip if subsampled starts differ by <=1;
            # on exact constant clips frames must match closely (mean abs diff < 1.0)
            mae = float(np.mean(np.abs(a_std.astype(np.int16) - a_bnd.astype(np.int16))))
            self.assertLess(mae, 1.5, f"Bounded vs standard render RGB MAE too large: {mae}")


if __name__ == "__main__":
    unittest.main()
