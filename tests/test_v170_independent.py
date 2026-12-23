"""Independent dev.2 adversarial regression tests. No downloads or user media."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "anime-mad-editor" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import director_craft as dc
import effects
import highlight_rolloff as hr
import memory_streaming as ms
import music
import shots
import sound
import subtitle_layout
import timebase


class Audit(unittest.TestCase):
    def test_confirmation_and_missing_docs(self):
        d = dc.build_director_plan({}, execution_authority="autonomous_authorized")
        self.assertFalse(d["proceed_directly_within_authorization"])
        self.assertTrue(d["draft_only"])

    def test_no_fictitious_match(self):
        r = dc.recommend_techniques(dc.load_knowledge_base(), {}, {})
        self.assertEqual(r["recommended_techniques"], [])

    def test_manual_stays_manual_even_with_budget(self):
        r = dc.recommend_techniques(dc.load_knowledge_base(), {"genre":"pop"}, {"scene":"action"},
            project_constraints={"no_manual_roto_budget":False}, max_results=99)
        self.assertFalse(any(t["automation_suitability"] == "do_not_automate" for t in r["recommended_techniques"]))

    def test_drum_instruction_and_dissent(self):
        p = dc.build_director_plan({"request":"请根据鼓点硬切"}, loaded_docs=list(dc.MANDATORY_CORE_DOCS))
        self.assertTrue(p["user_drum_hard_cut"])
        self.assertIn("根据鼓点硬切", dc.format_director_plan_markdown(p))
        self.assertFalse(dc.drum_cut_policy({"request":"不要根据鼓点硬切"}))
        self.assertFalse(dc.drum_cut_policy({"request":"根据鼓点硬切","constraints":{"drum_hard_cut":False}}))

    def test_drum_targets_only_existing_boundaries(self):
        tl = {"clips":[{"out_frame_start":0},{"out_frame_start":5},{"out_frame_start":11,"locked":True}]}
        r = dc.bind_drum_hard_cuts(tl, [5, 6, 11])
        self.assertEqual(r["unaligned_frames"], [6])
        self.assertEqual(r["protected_conflicts"], [11])
        self.assertTrue(r["timeline"]["clips"][1]["drum_cut_protected"])
        self.assertNotIn("transition_in", tl["clips"][1])

    def test_stale_review_rejected(self):
        tl = {"clips":[{"frames":10}]}
        rv = dc.run_aesthetic_self_review(tl)
        tl["clips"][0]["frames"] += 1
        with self.assertRaises(ValueError):
            dc.plan_and_apply_secondary_revision(tl, rv, execution_authority="autonomous_authorized")

    def test_review_real_status(self):
        rv = dc.run_aesthetic_self_review({"clips":[]}, readability_report={"cues":[
            {"cue_index":1,"status_native":"pass","status_mobile_360w":"review"}]})
        self.assertIn("subtitle_design_and_reading_stability", rv["summary"]["machine_flagged_ids"])

    def test_sound_only_named_unlocked_pair(self):
        tl = {"clips":[{"frames":10}]}
        ev = [{"sample_in":i*100,"sample_end_excl":i*100+50,"locked":i==0} for i in range(3)]
        rv = dc.run_aesthetic_self_review(tl, sound_audit={"rapid_consecutive_ducking_pairs":[{"pair":[0,1]}]})
        r = dc.plan_and_apply_secondary_revision(tl, rv, sound_events=ev,execution_authority="autonomous_authorized")
        self.assertEqual(r["revised_version"]["sound_events"],ev)

    def test_candidate_id_unique(self):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "c.json"
            lesson = dict(id="A", technique_name="B", observed_evidence="C", source_project_or_ref="D")
            dc.stage_candidate_lesson(path,lesson)
            with self.assertRaises(ValueError):
                dc.stage_candidate_lesson(path,lesson)

    def test_recheck_current_lock(self):
        r = subtitle_layout.apply_layout_selection([{"id":"x","locked":True}],
            {"cues":[{"cue_id":"x","options":[dict(option_id="a",zone="left",stroke_width=3,font_weight=500)]}]},{"x":"a"})
        self.assertEqual(r["applied_count"],0)

    def test_integer_duck(self):
        for lo,hi,db in [(1.2,4,-2),(2,1,-2),(2,4,4),(2,4,float("nan"))]:
            with self.assertRaises(ValueError):
                sound.build_integer_sample_envelope(12,[dict(sample_in=lo,sample_end_excl=hi,duck_db=db)])

    def test_ambiguous_repeated_music(self):
        a = np.tile(np.arange(100.),60)
        r = music.align_song_versions(a,a)
        self.assertTrue(all(w["ambiguous"] for w in r["windows"]))
        self.assertFalse(r["single_global_offset_valid"])

    def test_sync_on_boundary(self):
        r = shots.score_action_vs_cut_sync([10.06],[],[10.])
        self.assertEqual(r["in_shot_contact_sync"]["hits"],1)

    def test_vfr_duplicate(self):
        self.assertEqual(timebase.frame_to_time_exact(1,24,pts_table=[0,0],is_vfr=True)["status"],"unknown")

    def test_genuine_16_bit(self):
        image = np.array([[[0,5,120],[59000,50000,40000],[65535,1,8]]],dtype=np.uint16)
        out, _ = hr.apply_highlight_rolloff_cpu(image,enabled=True,knee=.1,beta=.7,
            color_metadata={"transfer":"pq","primaries":"display_p3"})
        self.assertEqual(out.dtype,image.dtype)
        self.assertTrue(np.array_equal(image[:,[0,2]],out[:,[0,2]]))
        self.assertLess(out[0,1,0],59000)
        self.assertGreater(out[0,1,0],40000)

    def test_negative_beta(self):
        with self.assertRaises(ValueError):
            hr.apply_highlight_rolloff_cpu(np.zeros((2,2,3),np.uint8), enabled=True,beta=-1,
                color_metadata={"transfer":"srgb","primaries":"bt709"})

    def test_malformed_decoder(self):
        for code in ["import sys;sys.stdout.buffer.write(bytes(4))","import sys;sys.stdout.buffer.write(bytes(6));sys.exit(2)"]:
            with self.assertRaises(ValueError):
                list(ms.iter_decoded_rgb_chunks([sys.executable,"-c",code],1,1,2,pad_short=True))

    def test_seam_substeps(self):
        rng = np.random.default_rng(10)
        a,b = rng.integers(0,256,(2,7,48,96,3),dtype=np.uint8)
        for kind in ("luma_dissolve","whip_pan","zoom_blur","motion_push"):
            ref = effects.apply_transition_seam(a,b,kind,use_gpu=False)
            step = np.concatenate([effects.apply_transition_seam(a[i:i+1],b[i:i+1],kind,use_gpu=False,
                                  phase_start=i,phase_count=7) for i in range(7)])
            np.testing.assert_array_equal(ref,step)

    def test_audio_null_when_no_complement(self):
        ev = [dict(sample_in=0,sample_end_excl=1000,duck_db=-2)]
        comp = sound.audit_multitrack_mix({"music":np.ones(1000)},ducking_events=ev)["complement_outside_union_float_check"]
        self.assertIsNone(comp["exact_zero"])

    def test_ambience_does_not_cancel_ducking_check(self):
        ev = [dict(sample_in=250,sample_end_excl=500,duck_db=-2)]
        comp = sound.audit_multitrack_mix({"music":np.ones(1000),"ambience":np.ones(1000)},ducking_events=ev)["complement_outside_union_float_check"]
        self.assertEqual(comp["complement_samples"],750)
        self.assertTrue(comp["exact_zero"])

    def test_cue_id_and_layout_options(self):
        tl = {"clips":[{"frames":25}]}
        layout = {"cues":[{"cue_id":"t1","options":[{"option_id":"keep_original","metrics":{"avoid_hits":[{"kind":"eyes"}]}}]}]}
        rv = dc.run_aesthetic_self_review(tl, layout_report=layout)
        rec = dc.plan_and_apply_secondary_revision(tl,rv,subtitle_cues=[{"id":"t1"}],execution_authority="autonomous_authorized")
        self.assertEqual(rec["revised_version"]["subtitle_cues"][0]["layout"],"reposition_avoidance_candidate")

    def test_empty_plan_or_missing_catalog_entry(self):
        import editorial_planner as ep
        self.assertFalse(ep.validate_paper_edit_structure([])["ok"])
        row = dict(first=0,exclusive_end=2,frames=2,shot_id="missing",src_start_frame=1,src_end_exclusive=3)
        self.assertFalse(ep.validate_paper_edit_structure([row],shots_rows=[])["ok"])

    def test_ab_audio_mismatch(self):
        import editorial_planner as ep
        row = dict(first=0,exclusive_end=2,frames=2,shot_id="s",src_start_frame=1,src_end_exclusive=3,sample_in_48k=0,sample_end_excl_48k=4000)
        self.assertFalse(ep.validate_paper_edit_structure([row],plan_b_rows=[dict(row,sample_end_excl_48k=4100)])["ok"])

    def test_drum_global_lock_and_bad_alias(self):
        tl = {"user_locked": True, "clips": [{"out_frame_start": 0}, {"out_frame_start": 1}]}
        rec = dc.bind_drum_hard_cuts(tl, [1])
        self.assertEqual(rec["protected_conflicts"], [1])
        self.assertEqual(rec["timeline"], tl)
        with self.assertRaises(ValueError):
            dc.bind_drum_hard_cuts(tl, [1, True])
