import json
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/anime-mad-editor/scripts"))
import beat_edit
import director_actions as actions
import director_session as ds
import memory_streaming as memory
import phone_review
import effects
import exchange
import sound
import blender_conform as conform


def simple():
    clip = dict(clip_id="X",shot=1,frames=24,take_frames=24,out_frame_start=0,out_frame_end=24,
                src_start=0.,src_end=1.,composite={"type":"single"},speed_ramp={"mode":"constant_1x"},
                transition_in={"type":"hard_cut","frames":0})
    return dict(plan_id="A",fps=24.,total_frames=24,window_start=0.,window_end=1.,clips=[clip])


class RC(unittest.TestCase):
    def setUp(self):
        self.t = simple()
        self.sheet = dict(segments=[dict(first=0,end=24,mode="action_sync")],
            shot_pool=[dict(shot=3,approved=True,start=2,end=4,tags=["wet"],contact_s=3.),
                       dict(shot=2,approved=True,start=5,end=8,tags=["wet","night"],contact_s=6.)],
            replace_shots=[dict(clip_id="X",require=["wet"],prefer=["night"],contact_frame=12)])

    def choose(self):
        return actions.select_shots(beat_edit.apply_segments(self.t,self.sheet),self.sheet)

    def test_contact(self):
        result=self.choose()
        chosen=result["timeline"]["clips"][0]
        self.assertEqual((chosen["shot"],chosen["src_start"]),(2,5.5))
        self.assertEqual(self.t,simple())

    def test_locked(self):
        self.t["clips"][0]["locked"]=True
        with self.assertRaises(ValueError): self.choose()

    def test_avoid(self):
        self.sheet["replace_shots"][0]["avoid"]=["night"]
        self.assertEqual(self.choose()["shot_decisions"][0]["chosen"],3)

    def test_insufficient_pool(self):
        for p in self.sheet["shot_pool"]:p["approved"]=False
        with self.assertRaises(ValueError):self.choose()

    def test_negative_space(self):
        self.sheet["segments"][0]["mode"]="negative_space"
        with self.assertRaises(ValueError):self.choose()

    def test_source_reuse(self):
        for p in self.sheet["shot_pool"]:p.update(start=0,end=1,contact_s=.5)
        with self.assertRaises(ValueError):self.choose()

    def test_bad_focus(self):
        self.sheet["replace_shots"][0]["contact_frame"]=24
        with self.assertRaises(ValueError):self.choose()

    def test_no_implicit_media(self):
        with self.assertRaises(ValueError):
            actions.prepare_stems([], [{"stem":"a"}], self.t, "unused")

    def test_mapped_chunks(self):
        blocks=(x for x in (np.arange(2),np.arange(2,6)))
        self.assertEqual(list(memory._mapped_frames(blocks,[1,1,2,4,4])),[1,1,2,4,4])

    def test_underrun(self):
        with self.assertRaises(ValueError):list(memory._mapped_frames((x for x in [np.arange(4)]),[4]))

    def test_shapes(self):
        a=np.random.default_rng(42).integers(0,254,(3,13,38,68,3),dtype=np.uint8)
        for kind,n in (("split_2h",1),("split_2v",1),("split_3v",2),("mask_diag",1),
                       ("mask_circle",0),("mask_letterbox",0)):
            def render(lo,hi):
                return effects.apply_composite(a[0,lo:hi],list(a[1:1+n,lo:hi]),kind,use_gpu=False,
                                               offset=lo,span=13)
            np.testing.assert_array_equal(render(0,13),np.concatenate([render(0,3),render(3,5),render(5,13)]))

    def test_span(self):
        with self.assertRaises(ValueError):
            effects.apply_composite(np.zeros((3,8,8,3),np.uint8),[],"single",offset=1,span=3)

    def test_lost_partial_line(self):
        paper=np.zeros((24,128,3),np.uint8)
        core=np.zeros(paper.shape[:2],np.uint8)
        core[8:16,8:120]=255
        text=paper.copy()
        text[core>0]=255
        good=phone_review._probe(paper,text,core,core*0,None)
        self.assertEqual(good["status"],"pass")
        text[:,40:48]=0
        weak=phone_review._probe(paper,text,core,core*0,None)
        self.assertGreater(weak["stroke_retention"],.90)
        self.assertIn("local_ink_loss",weak["reasons"])

    def test_size_choice(self):
        base=dict(complete=True,unknown=0,native=4,phone=7,collisions=0,edge=0,device_flags=0)
        data={k:{"1":dict(base,phone=n)} for k,n in zip("ACD",[7,5,1])}
        self.assertEqual(ds._select(data,"1",["C","D"]),"D")
        data["D"]["1"]["collisions"]=1
        self.assertEqual(ds._select(data,"1",["C","D"]),"C")

    def test_mix_delay(self):
        e=dict(start=12,frames=12,mode="stem",stem="e",source=0,gain_db=-8,duck=False)
        cmd=sound.mix_args(Path("unused"),[e],24.,1.,stems={"e":Path("sample.wav")})
        self.assertIn("adelay=24000S",str(cmd))
        self.assertIn("atrim=end_sample=24000",str(cmd))

    def test_audio_uri(self):
        self.t["audio_events"]=[dict(mode="stem",kind="dialogue",stem="line",start=0,source=0,frames=11,media_uri="file:///local.wav")]
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"a.xml"
            exchange.export_fcp7_xml(self.t,f)
            self.assertIn("file:///local.wav", f.read_text("utf8"))
            exchange.export_otio(self.t,f)
            self.assertIn("file:///local.wav", f.read_text("utf8"))
            self.t["audio_events"][0].pop("media_uri")
            with self.assertRaises(ValueError): exchange.export_otio(self.t,f)

    def test_fractional_conform(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d);x=path/"test.xml";v=path/"x.mp4";m=path/"y.wav"
            v.touch();m.touch();self.t["fps"]=24000/1001
            exchange.export_fcp7_xml(self.t,x,str(v),str(m))
            self.assertEqual(conform.load_edit(x,v,m)[0:3],(24,1.001,24))
            with self.assertRaises(ValueError):conform.load_edit(x,m,v)
            self.t["clips"][0]["transition_in"]["type"]="luma_dissolve"
            exchange.export_fcp7_xml(self.t,x,str(v),str(m))
            with self.assertRaises(ValueError):conform.load_edit(x,v,m)
