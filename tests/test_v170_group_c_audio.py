"""Group C tests: Independent audio tracks, integer-sample union null, J/L handles, listening conditions & codec recheck."""
from __future__ import annotations

import math
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

import numpy as np

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "anime-mad-editor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import sound


def _sine(sr: int, dur_s: float, freq_hz: float, amp: float = 0.25) -> np.ndarray:
    t = np.arange(int(round(sr * dur_s)), dtype=np.float64) / float(sr)
    s = (amp * np.sin(2.0 * math.pi * freq_hz * t)).astype(np.float32)
    return np.stack([s, s], axis=1)


class TestV170GroupCAudioMixAndAudit(unittest.TestCase):

    def test_01_integer_sample_union_complement_exact_zero_and_direction(self):
        sr = 48000
        music = _sine(sr, 4.0, 220.0, 0.35)
        dlg = np.zeros_like(music)
        # Active dialogue strictly inside [48000, 96000)
        dlg[48000:96000] = _sine(sr, 1.0, 1000.0, 0.20)
        duck_evs = [{"sample_in": 48000, "sample_end_excl": 96000, "fade_in_samples": 4800, "fade_out_samples": 4800, "duck_db": -6.0}]

        audit = sound.audit_multitrack_mix({"music": music, "dialogue": dlg}, sample_rate=sr, ducking_events=duck_evs)
        self.assertFalse(audit["fixed_db_or_50ms_scoring_used"])
        comp = audit["complement_outside_union_float_check"]
        self.assertTrue(comp["exact_zero"])
        self.assertEqual(comp["max_abs_diff"], 0.0)
        # Union is [43200, 100800) = 57600 samples -> complement is 192000 - 57600 = 134400 exact integer samples!
        self.assertEqual(comp["union_samples"], 57600)
        self.assertEqual(comp["complement_samples"], 134400)

        # Verify explicit residual compensation direction (var_to_ref vs ref_to_var)
        r_ref = sound.render_multitrack_mix({"music": music, "dialogue": dlg}, sample_rate=sr, ducking_events=duck_evs)
        scaled_var = r_ref["audio"] * 0.98855  # ~-0.1 dB
        d_vr = sound.compare_wav_residual_with_direction(r_ref["audio"], scaled_var, ~r_ref["active_union_mask"], direction="var_to_ref")
        d_rv = sound.compare_wav_residual_with_direction(r_ref["audio"], scaled_var, ~r_ref["active_union_mask"], direction="ref_to_var")
        self.assertGreater(d_vr["fitted_gain_db"], 0.0)
        self.assertLess(d_rv["fitted_gain_db"], 0.0)
        self.assertLess(d_vr["residual_rms_dBFS"], -90.0)

    def test_02_solo_mute_listening_conditions_and_phase_cancellation_detection(self):
        sr = 48000
        # Inverted-phase L/R stereo music -> triggers mono phase_cancel_risk!
        s = _sine(sr, 2.0, 440.0, 0.30)
        anti = np.stack([s[:, 0], -s[:, 1]], axis=1)
        m_anti = sound.measure_mix_metrics(anti, sr)
        self.assertTrue(m_anti["phase_cancel_risk"])
        self.assertLess(m_anti["stereo_correlation"], -0.99)

        # Solo dialogue mutes music completely; phone band reports explicit filter order
        music = _sine(sr, 2.0, 110.0, 0.40)  # 110 Hz is below 300 Hz phone high-pass!
        dlg = _sine(sr, 2.0, 1500.0, 0.25)   # 1500 Hz is inside 300-4000 Hz phone band!
        r_solo = sound.render_multitrack_mix({"music": music, "dialogue": dlg}, sample_rate=sr, solo_role="dialogue")
        self.assertEqual(r_solo["active_roles"], ["dialogue"])
        self.assertTrue(np.allclose(r_solo["audio"], dlg, atol=1e-6))

        r_phone = sound.render_multitrack_mix({"music": music}, sample_rate=sr, condition="phone_band_300_4000hz")
        self.assertIn("fft_bandpass_300hz_4000hz", r_phone["filter_order"])
        # 110 Hz tone must be strongly attenuated by 300-4000 Hz band
        self.assertLess(float(np.max(np.abs(r_phone["audio"]))), 0.05)

    def test_03_jl_cut_traceable_handles_forbid_fabricating_audio(self):
        tl = {
            "fps": 24, "sample_rate": 48000,
            "clips": [
                {"clip_id": "c1", "film": "filmA", "out_frame_start": 0, "frames": 48, "take_frames": 48, "src_start": 10.0, "src_end": 12.0},
                {"clip_id": "c2", "film": "filmB", "out_frame_start": 48, "frames": 48, "take_frames": 48, "src_start": 20.0, "src_end": 22.0,
                 "audio_bridge": {"type": "j_cut", "offset_s": 0.5}},
            ],
        }
        # Without verified clean source -> proposal_only_no_clean_source!
        p_no = sound.plan_jl_cut_handles(tl)
        self.assertEqual(len(p_no), 1)
        self.assertEqual(p_no[0]["mode"], "proposal_only_no_clean_source")
        self.assertTrue(p_no[0]["fabricate_sound_forbidden"])
        self.assertFalse(p_no[0]["source_handle"]["clean_source_verified"])

        # With verified clean source handle -> verified_source_handle with integer sample bounds!
        p_ok = sound.plan_jl_cut_handles(tl, source_audio_inventory={"filmB": {"clean_audio_available": True, "audio_path": "clean.wav", "stream_index": 0}})
        self.assertEqual(p_ok[0]["mode"], "verified_source_handle")
        self.assertTrue(p_ok[0]["source_handle"]["clean_source_verified"])
        self.assertEqual(p_ok[0]["out_sample_in"], 72000)  # frame 36 @ 24fps @ 48kHz

    def test_04_foreground_inversion_and_rapid_ducking_detection_plus_codec_recheck(self):
        sr = 48000
        music = _sine(sr, 2.0, 2500.0, 0.50)  # Loud music drowning dialogue in consonant band!
        dlg = _sine(sr, 2.0, 2500.0, 0.08)
        evs = [
            {"sample_in": 4800, "sample_end_excl": 14400, "fade_in_samples": 1200, "fade_out_samples": 1200, "duck_db": -3.0},
            {"sample_in": 19200, "sample_end_excl": 28800, "fade_in_samples": 1200, "fade_out_samples": 1200, "duck_db": -3.0},
        ]
        aud = sound.audit_multitrack_mix({"music": music, "dialogue": dlg}, sample_rate=sr, ducking_events=evs)
        self.assertTrue(len(aud["rapid_consecutive_ducking_pairs"]) >= 1)
        self.assertTrue(len(aud["foreground_inversion_windows"]) >= 1)
        self.assertGreater(aud["consonant_masking_music_minus_dialogue_2k_6k_db"], 5.0)

        ff = shutil.which("ffmpeg") or r"D:\Antigravity\tools\ffmpeg\bin\ffmpeg.exe"
        if Path(ff).exists() or shutil.which("ffmpeg"):
            with tempfile.TemporaryDirectory() as td:
                src_w = Path(td) / "src.wav"
                sound._write_wav_int24(src_w, music, sr)
                hc = sound.verify_codec_headroom_chain(ff, src_w, gain_db=-1.5)
                self.assertFalse(hc["hardcoded_default_gain_used"])
                self.assertEqual(hc["gain_db_tested"], -1.5)
                self.assertIsNotNone(hc["post_aac_ebur128"]["TP_dBTP"])


if __name__ == "__main__":
    unittest.main()
