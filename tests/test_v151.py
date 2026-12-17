"""v1.5.1 regressions. All inputs are synthetic. No downloads or pre-trained models."""
import json
import math
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills"/"anime-mad-editor"/"scripts"))
import editor
import effects
import exchange
import gpu_shader
import lyrics_engine as lyrics
import optical_flow as flow
import preview_server
import shots
import sound
import timelines


def row(i):
    return dict(shot=i, start=4*i, end=4*i+3, motion=.04, luma=.4, labels=[], tags=["gentle"])


def plan():
    return timelines.build_plan_timeline("A", {}, {"shots":[row(i) for i in range(20)]}, 12., 24., 24.)


class Analysis(unittest.TestCase):
    def test_no_match_does_not_reopen_pool(self):
        data = dict(query={"active":True}, matches=[], shots=[row(1)])
        self.assertEqual(timelines._normalize_shots(data), [])

    def test_review_and_exclusion_cannot_leak(self):
        data = dict(shots=[row(i) for i in range(5)], query={"active":True},
                    matches=[row(i) for i in range(4)], excluded_ranges=[[5.,6.]],
                    review_queue=[row(2)])
        data["shots"][3]["human_review"] = {"decision":"exclude"}
        self.assertEqual([s["shot"] for s in timelines._normalize_shots(data)], [0])

    def test_user_cast_tags(self):
        s = row(2)
        s.update(labels=["cast:A","cast:B"],human_review={"rejected_labels":["cast:A"],
                  "confirmed_labels":["scale:wide"]})
        item = timelines._normalize_shots(dict(shots=[s]))[0]
        self.assertEqual(item["labels"], ["cast:B","scale:wide"])

    def test_bad_ppm_size(self):
        import io
        with self.assertRaises(ValueError):
            shots.read_frame(io.BytesIO(b"P6\n0 0\n255\n"))

    def test_tiny_grid_keeps_duration(self):
        segs = timelines._extract_cut_grid({}, 10.,10.125,"A",24)
        self.assertEqual(sum(s["frames"] for s in segs), 3)
        with self.assertRaises(ValueError):
            timelines._extract_cut_grid({},10.,9.9,"B",24)

    def test_arc_does_not_run_backwards(self):
        music = dict(hits=[{"time":t,"strength":.99} for t in np.arange(0,16,.3) if int(t)%2])
        grid = timelines._extract_cut_grid(music,0.,16.,"B",24)
        acts = [["ki","sho","ten","ketsu"].index(s["narrative_act"]) for s in grid]
        self.assertEqual(acts,sorted(acts))


class Optical(unittest.TestCase):
    def test_repeat_normalizes_motion(self):
        rng = np.random.default_rng(13)
        src = rng.integers(0,255,(90,160,3),dtype=np.uint8)
        seq = np.repeat(np.stack([np.roll(src,6*i,axis=1) for i in range(4)]),3,axis=0)
        def dense(*args,**kwargs):
            arr = np.ones((90,160),np.float32)
            return 6*arr,arr*0,arr*512,"synthetic"
        with patch.object(flow,"compute_dense_flow",dense):
            mv=flow.analyze_clip_motion(seq,use_gpu=False,check_fb_occlusion=False)
        self.assertEqual(mv["sample_pairs"],[(0,3),(3,6),(6,9)])
        self.assertAlmostEqual(mv["dx"],2.)

    def test_no_static_inference(self):
        frames = np.zeros((8,90,160,3),np.uint8)
        with patch.object(flow, "compute_dense_flow", side_effect=AssertionError):
            self.assertEqual(flow.analyze_clip_motion(frames)["unique_frames"],1)

    def test_corrupt_flow(self):
        backend = flow.OnnxOpticalFlowBackend.__new__(flow.OnnxOpticalFlowBackend)
        backend.fixed_hw = (32,32)
        backend.input_norm = "zero_one"
        class Fake:
            input_names = ["a","b"]
            def run(self,feeds):
                return [np.full((1,2,32,32),np.nan)]
        backend.sess = Fake()
        im = np.zeros((32,32,3),np.uint8)
        with self.assertRaises(ValueError):
            backend.compute_flow(im,im)


class Timing(unittest.TestCase):
    def test_chunked_digest_and_invalid_checkpoint(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "entry"
            data = b"z" * (1024 * 1024) + b"tail"
            path.write_bytes(data)
            with patch.object(hashlib, "file_digest", None, create=True):
                self.assertEqual(editor.file_digest(path), hashlib.sha256(data).hexdigest())
            for raw in ("null", "[]", '{"completed_clips":{"bad":{},"other":1}}'):
                path.write_text(raw, encoding="utf-8")
                self.assertEqual(editor._load_checkpoint(path)["completed_clips"], {})
                self.assertEqual(editor._load_checkpoint(path)["completed_outputs"], {})

    def test_speed_cap_and_reference_frames(self):
        raw=np.arange(62,dtype=np.uint8)[:,None,None,None]*np.ones((62,8,8,3),np.uint8)
        for n in (2,3,9,16,35,48):
            for mode in ("fast_in","fast_out","impact_breath"):
                p,v=effects.compute_speed_ramp_curve(n,62,mode,1.38)
                self.assertLessEqual(float(v.max()),1.380001)
                np.testing.assert_allclose(np.diff(p),v[:-1])
                self.assertTrue(np.all(np.diff(p) > .99999))
                out=effects.apply_speed_ramp(raw,n,mode,1.38)
                self.assertTrue(np.all(np.diff(out[:,0,0,0].astype(int))>=1))

    def test_cut_cannot_replay_tail(self):
        for size in (4,5,8):
            left,right=editor.seam_inputs(np.arange(size),100+np.arange(size),size//2)
            self.assertEqual(left[0],size-size//2)
            self.assertEqual(right[-1],100+size-size//2-1)
            self.assertEqual(len(left),len(right))

    def test_light_is_opt_in(self):
        c={"transition_in":{"type":"light_leak_wipe","frames":6}}
        self.assertEqual(editor.effective_transition(c,False)["type"],"luma_dissolve")
        self.assertEqual(editor.effective_transition(c,True)["type"],"light_leak_wipe")
        c["revised"]=False
        self.assertEqual(editor.effective_transition(c,True)["type"],"luma_dissolve")

    def test_same_size_replacement_and_local_fx(self):
        c=plan()["clips"][0]
        c["revised"]=False
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/"video"
            f.write_bytes(b"test")
            def key(on):
                return editor._clip_cache_key(c,f,640,360,24,17,on)
            old=key(False)
            self.assertEqual(old,key(True))
            c["revised"]=True
            self.assertNotEqual(old,key(True))
            import os
            os.utime(f,(100,100))
            self.assertNotEqual(old,key(False))

    def test_no_gpu_means_no_gl_initialization(self):
        with patch.object(gpu_shader,"get_gpu_service",side_effect=AssertionError):
            hw = gpu_shader.detect_hw_pipeline("ffmpeg",disable_hw=True)
            self.assertEqual(hw["hw_decode"],"cpu")

    def test_no_proxy_if_excluded(self):
        with self.assertRaises(ValueError):
            effects.preview_proxy("ffmpeg",Path("none"),{"allowed_ranges":[[1,8]],
                "excluded_ranges":[[5,6]]},None,320,180,24,False)

    def test_hdr_transfer(self):
        with patch.object(effects.sp,"run") as run:
            run.return_value.stderr=b"Stream #0:0: Video: hevc, yuv420p10le(bt2020nc/bt2020/bt709), 3840x2160, 24 fps"
            self.assertFalse(effects.probe_video_meta("ffmpeg",Path("."))["is_hdr"])

    def test_split_at_zero(self):
        raw = np.random.default_rng(99).integers(0,255,(4,48,96,3),dtype=np.uint8)
        for mode in ("split_2h","split_2v"):
            res=effects.apply_composite(raw,[255-raw],mode,use_gpu=False)
            np.testing.assert_array_equal(res[0],raw[0])


class Typography(unittest.TestCase):
    def test_vertical_numbers(self):
        t=[dict(text="朝12時123",start=0,end=2)]
        self.assertEqual([x["text"] for x in lyrics.vertical_cells(t)],list("朝")+["12"]+list("時123"))

    def test_missing_core_is_not_a_pass(self):
        im=Image.new("RGBA",(40,40))
        r=lyrics.measure_cue_readability(np.zeros((40,40,3),np.uint8),im,(2,2,38,38),
                dict(start=0,end=2,langs={"ja":"朝"},primary_lang="ja"))
        self.assertFalse(r["wcag_aa_pass"])

    def test_short_cue_order(self):
        c=dict(start=0,end=.12,primary_lang="ja",langs={"ja":"夜空の向こうまで"})
        result=lyrics.align_and_modulate_cues([c],{},None,None,0,2)[0]
        self.assertTrue(all(0<=x["start"]<x["end"]<=.12 for x in result["tokens"]))

    def test_invalid_override(self):
        c=dict(start=0,end=1,primary_lang="ja",langs={"ja":"朝"},
               words=[dict(start=.7,end=.6,text="朝")])
        with self.assertRaises(ValueError):
            lyrics.align_and_modulate_cues([c],{},None,None,0,2)

    def test_reserved_band(self):
        im=np.zeros((180,320,3),np.uint8)
        zone=lyrics.detect_subject_and_auto_layout(im,primary_lang="en",reserve_bottom=True)
        self.assertEqual(zone["layout_zone"],"top_sky_strip")


class Interchange(unittest.TestCase):
    def test_split_sound(self):
        t=plan()
        for c in t["clips"]:
            c["audio_bridge"]={}
        for i,kind in enumerate(("j_cut","l_cut"),1):
            t["clips"][i]["audio_bridge"]={"type":kind,"offset_s":.4}
        self.assertFalse(sound.bridge_events(t,"off"))
        events=sound.bridge_events(t,"center")
        self.assertEqual(len(events),2)
        for e in events:
            self.assertLess(e["start"],e["cut"])
            self.assertGreater(e["start"]+e["frames"],e["cut"])
        t["audio_events"]=events
        with tempfile.TemporaryDirectory() as d:
            out=exchange.export_all_exchange(t,Path(d))
            doc=json.loads(out["otio"].read_text())
            self.assertGreaterEqual(sum(x["kind"]=="Audio" for x in doc["tracks"]["children"]),2)
            self.assertEqual(json.loads(out["recipe"].read_text())["audio_events"],events)
            self.assertNotIn('"Marker.1"',out["otio"].read_text())

    def test_ranges_and_localized_names(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/"report.html").write_text("a"*150)
            (root/"片 1.mp4").write_bytes(b"123456789")
            self.assertTrue(preview_server.self_test_directory(root,"report.html")["ok"])
            server,url=preview_server.serve_preview_directory(root,"report.html",open_browser=False)
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            def req(value):
                return client.open(urllib.request.Request(url,headers={"Range":"bytes="+value}),timeout=4)
            try:
                with req("-4") as r:
                    self.assertEqual(r.headers["Content-Range"],"bytes 146-149/150")
                    self.assertEqual(len(r.read()),4)
                for invalid in ("999-","-0","6-2","1-4,6-8"):
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        req(invalid)
                    self.assertEqual(ctx.exception.code,416)
                    ctx.exception.close()
            finally:
                server.shutdown()
                server.server_close()
                worker.join()

