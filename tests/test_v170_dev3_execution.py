"""Dev.3 adversarial checks. No downloads, user footage or installed Skill required."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills"/"anime-mad-editor"/"scripts"))
import beat_edit as be
import director_craft as dc
import director_session as ds
import lyrics_engine as le
import local_readability as lr
import phone_review as phone
import subtitle_layout as sl


def make_timeline():
    tl = dict(fps=24.,total_frames=72,window_start=8.,window_end=11.,clips=[])
    for idx,(lo,hi) in enumerate(((0,27),(27,48),(48,72))):
        tl["clips"].append(dict(clip_id=str(idx),out_frame_start=lo,out_frame_end=hi,
            frames=hi-lo,take_frames=hi-lo,src_start=idx*3+1,src_end=idx*3+1+(hi-lo)/24,
            speed_ramp={"mode":"constant_1x","peak":1.},transition_in=dict(type="luma_dissolve",frames=6)))
    return tl


def instructions():
    return dict(segments=[dict(first=0,end=72,mode="drum_hard_cut",cuts=[{"from":27,"to":24}])],
                source_bounds={"1":[3,6],"2":[6,9]})


class Beat(unittest.TestCase):
    def setUp(self):
        self.t,self.cfg=make_timeline(),instructions()

    def test_exact_frame_with_nonzero_song_time(self):
        r=be.apply_segments(self.t,self.cfg)
        self.assertFalse(r["conflicts"])
        a,b,c=r["timeline"]["clips"]
        self.assertEqual(a["out_end"],9.)
        self.assertEqual(b["out_start"],9.)
        self.assertEqual(b["src_start"],3.875)
        self.assertEqual(b["take_frames"],24)
        self.assertEqual(b["transition_in"]["frames"],0)
        self.assertTrue(b["drum_cut_protected"])
        self.assertEqual(c,self.t["clips"][2])
        self.assertEqual(self.t,make_timeline())

    def test_speed_budget(self):
        self.t["clips"][1]["speed_ramp"]=dict(mode="fast_in",peak=1.38)
        r=be.apply_segments(self.t,self.cfg)
        self.assertFalse(r["conflicts"])
        self.assertGreater(r["timeline"]["clips"][1]["take_frames"],24)

    def test_two_adjacent_targets(self):
        self.cfg["segments"][0]["cuts"].append({"from":48,"to":49})
        r=be.apply_segments(self.t,self.cfg)
        self.assertFalse(r["conflicts"])
        self.assertEqual([c["frames"] for c in r["timeline"]["clips"]],[24,25,23])

    def test_insufficient_handle(self):
        del self.cfg["source_bounds"]
        self.assertTrue(be.apply_segments(self.t,self.cfg)["conflicts"])

    def test_segment_atomic_if_later_clip_locked(self):
        self.t["clips"][2]["artistic_expression_protected"]=True
        self.cfg["segments"][0]["cuts"].append({"from":48,"to":49})
        r=be.apply_segments(self.t,self.cfg)
        self.assertEqual(r["timeline"],self.t)
        self.assertTrue(r["conflicts"])

    def test_unsafe_variations(self):
        for change in [dict(keep_ranges=[1]), dict(locked=True),dict(composite=dict(type="split_3v")),
                       dict(audio_bridge=dict(type="j_cut")),dict(speed_ramp=dict(locked=True))]:
            t=make_timeline()
            t["clips"][1].update(change)
            self.assertTrue(be.apply_segments(t,self.cfg)["conflicts"])

    def test_invalid_frame_numbers(self):
        for target in (True,-1,1.5,99,0,18):
            self.cfg["segments"][0]["cuts"][0]["to"]=target
            self.assertTrue(be.apply_segments(self.t,self.cfg)["conflicts"])

    def test_reject_reused_source(self):
        self.t["clips"][2].update(src_start=3.86,src_end=3.99)
        self.assertTrue(be.apply_segments(self.t,self.cfg)["conflicts"])

    def test_duplicate_clip_id(self):
        self.t["clips"][1]["clip_id"]="0"
        with self.assertRaises(ValueError):
            be.apply_segments(self.t,self.cfg)

    def test_no_unrequested_cut(self):
        self.assertEqual(be.apply_segments(self.t,{"segments":[dict(first=0,end=72,mode="negative_space")]} )["timeline"],self.t)
        self.cfg["segments"][0]["mode"]="match_cut"
        with self.assertRaises(ValueError):
            be.apply_segments(self.t,self.cfg)

    def test_stale_and_overlap(self):
        with self.assertRaises(ValueError):
            be.apply_segments(self.t,dict(self.cfg,timeline_sha256="stale"))
        self.cfg["segments"].append(dict(first=20,end=60,mode="action_sync"))
        with self.assertRaises(ValueError):
            be.apply_segments(self.t,self.cfg)


class Phone(unittest.TestCase):
    def setUp(self):
        self.bg=np.full((120,200,3),18,np.uint8)
        self.pic=self.bg.copy()
        self.core=np.zeros((120,200),np.uint8)
        self.core[30:70,110:120]=255
        self.pic[self.core>0]=255
        self.empty=np.zeros_like(self.core)

    def test_all_scales(self):
        r=phone.sweep(self.bg,self.pic,self.core,self.empty)
        self.assertEqual(len(r["checks"]),80)
        self.assertEqual((r["review"],r["unknown"]),(0,0))
        self.assertEqual(len({tuple(v["phase_xy"]) for v in r["checks"]}),4)

    def test_invisible_and_unknown(self):
        for core,k in [(self.core,"review"),(self.empty,"unknown")]:
            r=phone.sweep(self.bg,self.bg,core,self.empty,widths=(100,))
            self.assertEqual(r[k],16)

    def test_covered_text(self):
        r=phone.sweep(self.bg,self.pic,self.core,self.empty,matte=self.core,widths=(100,))
        self.assertEqual(r["review"],16)

    def test_mixed_background(self):
        self.bg[:,:118]=255
        self.pic=self.bg.copy()
        self.pic[self.core>0]=255
        r=phone.sweep(self.bg,self.pic,self.core,self.empty,widths=(100,))
        self.assertGreater(r["review"],0)

    def test_known_flow_and_cut(self):
        u=np.full((90,160),4.,np.float32)
        v=np.zeros_like(u)
        with patch("optical_flow._is_hard_cut_pair",return_value=False), patch("optical_flow.compute_dense_flow",side_effect=[(u,v,u,"cpu"),(-u,v,u,"cpu")]):
            box=phone.advance_box(self.bg,self.bg,[.2,.1,.4,.7])
            self.assertAlmostEqual(box[0],.225)
        with patch("optical_flow._is_hard_cut_pair",return_value=True):
            self.assertIsNone(phone.advance_box(self.bg,self.pic,[.2,.1,.4,.7]))

    def test_anchor_between_samples(self):
        boxes=sl.interpolate_avoid_boxes_over_cue([dict(kind="eyes",keyframes=[
            dict(t=.17,box_norm=[.1,.1,.2,.2]),dict(t=.19,box_norm=[.2,.2,.3,.3])])],0,2)
        self.assertTrue(any(b["t"]==.17 for b in boxes))

    def test_conflict_requires_review(self):
        ov=Image.fromarray(np.dstack((self.pic,self.core)))
        rr=lr.evaluate_overlay_on_frame(self.bg,ov,ov.getbbox(),core_rgba=ov,fg_matte=self.core,mobile_width=100)
        self.assertEqual(rr["mobile_status"],"review")
        self.assertNotIn("rechecked_regions",rr["mobile_360w"])


class Layout(unittest.TestCase):
    def setUp(self):
        self.cue={"id":"alpha","start":0.,"end":2.,"zh":"微光","layout":"bottom_cinema"}
        self.candidates=sl.generate_sentence_layout_candidates([self.cue],
            manual_avoid_tracks=[{"kind":"eyes","box_norm":[.3,.78,.7,.96]}])

    def test_concrete_revise_and_restore(self):
        t=make_timeline()
        rv=dc.run_aesthetic_self_review(t,layout_report=self.candidates)
        rec=dc.plan_and_apply_secondary_revision(t,rv,subtitle_cues=[self.cue],execution_authority="autonomous_authorized")
        edited=rec["revised_version"]["subtitle_cues"][0]
        self.assertIn(edited["layout"],sl.ZONE_RECTS_NORM)
        self.assertNotEqual(edited["layout"],self.cue["layout"])
        self.assertEqual(dc.rollback_secondary_revision(rec)["restored_state"]["subtitle_cues"],[self.cue])
        rec["original_version"]["subtitle_cues"][0]["id"]="oops"
        with self.assertRaises(ValueError):
            dc.rollback_secondary_revision(rec)

    def test_keep_stale_and_lock(self):
        for cue,option in [(self.cue,"keep_original"),(dict(self.cue,locked=True),"reposition_avoidance"),
                           (dict(self.cue,end=5),"adjust_weight_outline")]:
            self.assertEqual(sl.apply_layout_selection([cue],self.candidates,{"alpha":option})["cues"],[cue])

    def test_style_round_trip(self):
        revised=sl.apply_layout_selection([self.cue],self.candidates,{"alpha":"adjust_weight_outline"})
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"lyrics.json"
            f.write_text(json.dumps(revised),encoding="utf-8")
            cue=le.parse_lyrics_file(f)[0]
            self.assertEqual((cue["id"],cue["stroke_width"],cue["font_weight"]),("alpha",4,650))
            for row in [[self.cue,self.cue],[dict(self.cue,font_weight=True)],[dict(self.cue,stroke_width=4000)]]:
                f.write_text(json.dumps(row),encoding="utf-8")
                with self.assertRaises(ValueError):
                    le.parse_lyrics_file(f)

    def test_safe_candidate_only(self):
        a=dict(complete=True,unknown=0,edge=0,native=1,phone=2,collisions=1,device_flags=0)
        b=dict(a,collisions=0)
        for change in [dict(unknown=1),dict(complete=False),dict(edge=1),dict(phone=3),dict(device_flags=1)]:
            self.assertFalse(ds._better(a,dict(b,**change)))
        self.assertTrue(ds._better(a,b))
        self.assertFalse(ds._better(a,a))
