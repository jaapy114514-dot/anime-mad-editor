"""Local synthetic tests. No user files, network, display or model needed."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
TOOL=ROOT/'skills'/'anime-mad-editor'/'scripts'/'analyze.py'
if str(TOOL.parent) not in sys.path:
    sys.path.insert(0, str(TOOL.parent))
FF=os.environ.get("FFMPEG_BINARY") or shutil.which("ffmpeg")
if not FF:
    from imageio_ffmpeg import get_ffmpeg_exe
    FF=get_ffmpeg_exe()


class LocalAnalysis(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name)
        self.out=self.home/'测 定'
        self.audio=self.home/'音楽.wav'
        self.movie=self.home/'shots.mkv'

    def cli(self,mode,src,*args,rc=0,consent=True):
        cmd=[sys.executable,'-B',str(TOOL),mode,str(src),'--out',str(self.out),'--ffmpeg',FF]
        if consent:cmd+=['--approved',mode,'--requirements','none']
        run=subprocess.run(cmd+list(args),stdin=subprocess.DEVNULL,capture_output=True)
        self.assertEqual(run.returncode,rc,run.stderr.decode('utf8','replace'))
        if rc:return
        self.assertFalse((self.out/'INCOMPLETE').exists())
        data=json.loads((self.out/'analysis.json').read_text('utf8'))
        self.assertNotIn(str(self.home),str(data))
        self.assertIn('application/json',(self.out/'report.html').read_text('utf8'))
        return data

    def wav(self,times,seconds=9.0):
        rate=22050
        samples=np.zeros(round(rate*seconds))
        t=np.arange(1800)/rate
        for i,onset in enumerate(times):
            start=round(onset*rate)
            freq=75 if i%2==0 else 6500
            hit=np.sin(t*freq*2*np.pi)*np.exp(-45*t)
            samples[start:start+len(t)]=hit
        with wave.open(str(self.audio),'wb') as f:
            f.setparams((1,2,rate,len(samples),'NONE',''))
            f.writeframes((samples*29000).astype('<i2').tobytes())

    def video(self):
        # Three one-second shots; white exposure flash in the first.
        frames=[bytes(c)*(160*90) for c in ((240,50,30),(15,40,240),(70,218,55))]
        raw=frames[0]*6+b'\xff'*(160*90*3)+frames[0]*5+frames[1]*12+frames[2]*12
        subprocess.run([FF,'-v','error','-nostdin','-f','rawvideo','-pix_fmt','rgb24',
                        '-s','160x90','-framerate','12','-i','-','-c:v','ffv1',str(self.movie)],input=raw,check=True)

    def test_no_consent(self):
        for m in ['music','shots']:
            self.cli(m,self.home/'absent',rc=3,consent=False)
            self.cli(m,self.home/'absent','--approved',m,rc=3,consent=False)
            self.cli(m,self.home/'absent','--requirements','none',rc=3,consent=False)
        self.cli('shots',self.movie,'--approved','music','--requirements','none',rc=3,consent=False)
        self.assertFalse(self.out.exists())

    def test_interactive_choices(self):
        spec=importlib.util.spec_from_file_location("analyze",TOOL)
        cli=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        for lang,mode,yes in [('en','music','y'),('ja','shots','はい'),('zh','music','是')]:
            args=['analyze.py',mode,str(self.home/'absent'),'--out',str(self.out),'--lang',lang]
            for answers,accepted in [(['n'],False),([yes,'change'],False),([yes,'OK'],True)]:
                with self.subTest(lang=lang,answers=answers), patch.object(sys,'argv',args), \
                     patch.object(sys,'stdin',io.StringIO()), patch.object(sys.stdin,'isatty',return_value=True), \
                     patch('builtins.input',side_effect=answers) as prompt, \
                     patch.object(cli,'ffmpeg_command',side_effect=ValueError('test stop')) as open_media, \
                     contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(cli.main(),2 if accepted else 3)
                    self.assertEqual(prompt.call_count,len(answers))
                    self.assertEqual(open_media.call_count,int(accepted))
                    self.assertFalse(self.out.exists())

    def test_bad_range(self):
        self.cli('music',self.audio,'--start','2','--end','2',rc=2)
        self.cli('shots',self.movie,'--sensitivity','nan',rc=2)
        self.assertFalse(self.out.exists())

    def test_120(self):
        times=np.arange(.25,8.5,.5)
        self.wav(times)
        d=self.cli('music',self.audio,'--timeline-fps','30','--lang','ja')
        self.assertLess(abs(d['tempo']['bpm']-120),.6)
        self.assertEqual(len(d['hits']),len(times))
        for t,h in zip(times,d['hits']):
            self.assertLess(abs(t-h['time']),.024)
            self.assertLessEqual(abs(t*30-h['frame']),1)
        self.assertTrue({'kick-like','hat-like'}<=set(h['candidate'] for h in d['hits']))
        self.assertTrue((self.out/'spectrum.csv').exists())

    def test_90_and_offsets(self):
        self.wav(np.arange(.25,8.6,60/90))
        d=self.cli('music',self.audio,'--start','1.1','--end','7.5','--focus','bass')
        self.assertLess(abs(d['tempo']['bpm']-90),.6)
        self.assertTrue(all(1.1<=h['time']<7.5 for h in d['hits']+d['pulse']))

    def test_silence_and_no_overwrite(self):
        self.wav([])
        d=self.cli('music',self.audio)
        self.assertEqual((d['hits'],d['tempo'],d['pulse']),([],None,[]))
        self.cli('music',self.audio,rc=2)
        self.assertEqual(d,json.loads((self.out/'analysis.json').read_text('utf8')))

    def test_cuts_labels_and_flash(self):
        self.video()
        lab=self.home/'labels.csv'
        lab.write_text('start,end,label\n0,1.0,舞台\n1,2,=label\n2,3,</script>\n',encoding='utf8')
        d=self.cli('shots',self.movie,'--labels',str(lab),'--lang','zh')
        self.assertEqual([s['start'] for s in d['shots']],[0,1,2])
        self.assertEqual(d['suppressed_flashes'],1)
        self.assertIn('warm',d['shots'][0]['tags'])
        self.assertIn('cool',d['shots'][1]['tags'])
        self.assertEqual(d['shots'][0]['labels'],['舞台'])
        self.assertTrue(all((self.out/s['thumb']).exists() for s in d['shots']))
        self.assertIn("'=label",(self.out/'shots.csv').read_text('utf-8-sig'))
        self.assertNotIn('["</script>"]',(self.out/'report.html').read_text('utf8'))

    def test_video_range(self):
        self.video()
        d=self.cli('shots',self.movie,'--start','1.25','--end','2.8','--sample-fps','12')
        self.assertEqual(d['shots'][0]['start'],1.25)
        self.assertAlmostEqual(d['shots'][-1]['end'],2.8,places=3)
        self.assertTrue(all(1.25<=s['key_time']<2.8 for s in d['shots']))

    def test_same_palette_cut_and_pan(self):
        # Swap two halves without changing the histogram, then pan gradually.
        a=np.full((90,160,3),80,dtype='uint8')
        a[:,80:]=142
        b=a[:,::-1].copy()
        pan=b''.join(np.roll(b,i,axis=1).tobytes() for i in range(2,80,2))
        raw=a.tobytes()*12+b.tobytes()*12+pan
        subprocess.run([FF,'-v','error','-nostdin','-f','rawvideo','-pix_fmt','rgb24',
                        '-s','160x90','-framerate','12','-i','-','-c:v','ffv1',str(self.movie)],input=raw,check=True)
        d=self.cli('shots',self.movie)
        self.assertEqual([s['start'] for s in d['shots']],[0,1])
        self.assertLess(d['shots'][1]['cut_score'],d['cut_threshold'])

    def test_missing_stream(self):
        self.wav([])
        self.cli('shots',self.audio,rc=2)
        self.assertFalse((self.out/'report.html').exists())

    def wav_samples(self,samples,path=None,rate=22050):
        target=path or self.audio
        clipped=np.clip(samples,-1.0,1.0)
        with wave.open(str(target),'wb') as f:
            f.setparams((1,2,rate,len(clipped),'NONE',''))
            f.writeframes((clipped*29000).astype('<i2').tobytes())

    def add_hit(self,buf,at,freq=75,amp=0.95,decay=45,rate=22050):
        t=np.arange(1800)/rate
        k=round(at*rate)
        end=min(len(buf),k+len(t))
        if end>k>=0:
            buf[k:end]+=amp*np.sin(2*np.pi*freq*t[:end-k])*np.exp(-decay*t[:end-k])

    def cli_to(self,out_dir,mode,src,*args,rc=0):
        cmd=[sys.executable,'-B',str(TOOL),mode,str(src),'--out',str(out_dir),'--ffmpeg',FF,
             '--approved',mode,'--requirements','v1.1 test']
        run=subprocess.run(cmd+list(args),stdin=subprocess.DEVNULL,capture_output=True)
        self.assertEqual(run.returncode,rc,run.stderr.decode('utf8','replace'))
        if rc:return None
        self.assertFalse((out_dir/'INCOMPLETE').exists())
        return json.loads((out_dir/'analysis.json').read_text('utf8'))

    def test_v11_constant_tempo_subdivision_densification(self):
        # Constant 92 BPM: quarter notes -> equal-amplitude 8th notes -> quarter notes.
        sr=22050
        buf=np.zeros(sr*22)
        per=60/92
        t0=0.4
        for i in range(10):self.add_hit(buf,t0+i*per,75,0.9)
        t1=t0+10*per
        for i in range(20):self.add_hit(buf,t1+i*(per/2),75,0.9)
        t2=t1+20*(per/2)
        for i in range(10):self.add_hit(buf,t2+i*per,75,0.9)
        self.wav_samples(buf)
        d=self.cli('music',self.audio)
        metered=[s for s in d['tempo_segments'] if s['bpm'] is not None]
        self.assertTrue(metered)
        for seg in metered:
            self.assertLessEqual(abs(seg['bpm']-92.0),2.0,f'Unexpected octave jump: {seg}')
        self.assertTrue((self.out/'tempo_segments.csv').exists())
        self.assertTrue((self.out/'cut_suggestions.csv').exists())

    def test_v11_weak_pickup_and_sustained_note(self):
        sr=22050
        buf=np.zeros(sr*18)
        # Weak off-grid pickup before 110 BPM section, followed by 4s sustained chord, then 110 BPM again.
        self.add_hit(buf,0.18,6500,0.12)
        per=60/110
        for i in range(10):self.add_hit(buf,0.45+i*per,75,0.95)
        t_pad=np.arange(int(4.0*sr))/sr
        env_pad=np.minimum(1.0,t_pad/0.15)*np.minimum(1.0,(4.0-t_pad)/0.15)
        pad=0.28*env_pad*(np.sin(2*np.pi*330*t_pad)+0.5*np.sin(2*np.pi*495*t_pad))
        buf[int(6.2*sr):int(6.2*sr)+len(pad)]+=pad
        for i in range(12):self.add_hit(buf,10.6+i*per,75,0.95)
        self.wav_samples(buf)
        d=self.cli('music',self.audio,'--lang','zh')
        # Weak pickup should be marked review rather than hard cut; main meter remains ~110 BPM.
        reviews=[c for c in d['cut_suggestions'] if c['action']=='review']
        self.assertTrue(any(c['reason_code']=='weak_pickup_review' for c in reviews))
        # Sustained interior has no invented BPM and produces a hold cue with slowmo review hint.
        sustained_segs=[s for s in d['tempo_segments'] if s['bpm'] is None and s['state']=='sustained']
        self.assertTrue(sustained_segs,d['tempo_segments'])
        holds=[c for c in d['cut_suggestions'] if c['action']=='hold' and c.get('slowmo_candidate')]
        self.assertTrue(holds,d['cut_suggestions'])
        self.assertTrue(any('复核' in h['reason'] for h in holds))
        # No cut invented inside the sustained hold interior.
        h0=holds[0]
        self.assertFalse(any(c['action']=='cut' and h0['time']+0.2<c['time']<h0['end_time']-0.2 for c in d['cut_suggestions']))

    def test_v11_translation_invariance_and_after_90s_tempo_change(self):
        # Build a 22s fixture (95 BPM for 10s -> immediate 130 BPM for 12s) at two offsets: 5s and 85s (crossing 90s).
        sr=22050
        def build(offset):
            buf=np.zeros(sr*(offset+24))
            t=offset+0.25
            while t<offset+10.0:
                self.add_hit(buf,t,75,0.95)
                t+=60/95
            while t<offset+21.6:
                self.add_hit(buf,t,75,0.95)
                t+=60/130
            return buf
        w1,w2=self.home/'shift_a.wav',self.home/'shift_b.wav'
        self.wav_samples(build(5),w1)
        self.wav_samples(build(85),w2)
        d1=self.cli_to(self.home/'out_a','music',w1,'--start','5','--end','27','--timeline-fps','24')
        d2=self.cli_to(self.home/'out_b','music',w2,'--start','85','--end','107','--timeline-fps','24')
        m1=[s for s in d1['tempo_segments'] if s['bpm'] is not None]
        m2=[s for s in d2['tempo_segments'] if s['bpm'] is not None]
        self.assertEqual(len(m1),2)
        self.assertEqual(len(m2),2)
        self.assertLessEqual(abs(m1[0]['bpm']-95),2.0)
        self.assertLessEqual(abs(m1[1]['bpm']-130),2.0)
        self.assertLessEqual(abs(m2[0]['bpm']-95),2.0)
        self.assertLessEqual(abs(m2[1]['bpm']-130),2.0)
        # Relative segment boundaries and BPMs match across time translation.
        for s1,s2 in zip(m1,m2):
            self.assertAlmostEqual(s1['start']-5,s2['start']-85,delta=0.15)
            self.assertAlmostEqual(s1['end']-5,s2['end']-85,delta=0.15)
            self.assertAlmostEqual(s1['bpm'],s2['bpm'],delta=0.5)
        self.assertEqual(len(d1['hits']),len(d2['hits']))
        self.assertEqual(len(d1['cut_suggestions']),len(d2['cut_suggestions']))

    def test_v11_fps_variants_and_27_41_bass_focus(self):
        sr=22050
        buf=np.zeros(sr*44)
        # 27-41s section with heavy bass kicks on 120 BPM + quiet high hats in between.
        for i in range(26):
            t=27.25+i*0.5
            self.add_hit(buf,t,68,0.95)
            if i%2==0:
                self.add_hit(buf,t+0.25,7200,0.35)
        self.wav_samples(buf)
        for idx,fps in enumerate((24000/1001,24,30,60)):
            d=self.cli_to(self.home/f'fps_{idx}','music',self.audio,
                          '--start','27','--end','41','--focus','bass','--timeline-fps',str(fps))
            self.assertTrue(all(27<=h['time']<41 for h in d['hits']))
            for c in d['cut_suggestions']:
                expected_f=int(np.floor(c['time']*fps+0.5))
                self.assertEqual(c['frame'],expected_f)
                if c['action']=='cut':
                    self.assertTrue(any(abs(c['time']-h['time'])<=1/fps for h in d['hits']))

    def test_v11_pacing_density_min_cut_independence_and_reproducibility(self):
        sr=22050
        buf=np.zeros(sr*16)
        for i in range(12):self.add_hit(buf,0.25+i*0.5,75 if i%2==0 else 6500,0.95)
        for i in range(16):self.add_hit(buf,6.25+i*0.25,75 if i%2==0 else 6500,0.95 if i%2==0 else 0.7)
        for i in range(10):self.add_hit(buf,10.25+i*0.5,75 if i%2==0 else 6500,0.95)
        self.wav_samples(buf)
        d_fast=self.cli_to(self.home/'p_fast','music',self.audio,'--pacing','fast')
        d_bal=self.cli_to(self.home/'p_bal','music',self.audio,'--pacing','balanced')
        d_long=self.cli_to(self.home/'p_long','music',self.audio,'--pacing','long')
        d_long2=self.cli_to(self.home/'p_long2','music',self.audio,'--pacing','long')
        d_min=self.cli_to(self.home/'p_min','music',self.audio,'--pacing','fast','--min-cut','1.0','--gap','0.08')
        # Pacing and min-cut must never alter observed hits.
        self.assertEqual(d_fast['hits'],d_bal['hits'])
        self.assertEqual(d_bal['hits'],d_long['hits'])
        # Reproducibility: identical input and flags -> identical output.
        self.assertEqual(d_long,d_long2)
        # Cut density decreases from fast -> balanced -> long.
        n_fast=sum(1 for c in d_fast['cut_suggestions'] if c['action']=='cut')
        n_bal=sum(1 for c in d_bal['cut_suggestions'] if c['action']=='cut')
        n_long=sum(1 for c in d_long['cut_suggestions'] if c['action']=='cut')
        self.assertGreater(n_fast,n_bal)
        self.assertGreater(n_bal,n_long)
        # Explicit --min-cut enforces spacing independently of --gap.
        min_cuts=[c['time'] for c in d_min['cut_suggestions'] if c['action']=='cut']
        self.assertTrue(len(min_cuts)>=2)
        self.assertTrue(all(b-a>=1.0-1e-5 for a,b in zip(min_cuts,min_cuts[1:])))
        # Reject music-only v1.1 flags in shots mode.
        self.cli_to(self.home/'bad_mode','shots',self.audio,'--pacing','fast',rc=2)
        self.cli_to(self.home/'bad_mincut','music',self.audio,'--min-cut','0.01',rc=2)

    def test_subsecond_bounds_and_unique_cut_frames(self):
        self.wav(np.arange(.25,8.5,.25))
        d=self.cli('music',self.audio,'--start','0.1321','--end','7.876543',
                   '--timeline-fps','2','--min-cut','.05','--pacing','fast')
        self.assertLessEqual(d['end'],7.876543)
        for row in d['hits']+d['pulse']+d['cut_suggestions']:
            self.assertTrue(d['start'] <= row['time'] < d['end'])
        frames=[c['frame'] for c in d['cut_suggestions'] if c['action']=='cut']
        self.assertTrue(frames)
        self.assertEqual(len(frames),len(set(frames)))
        for p in d['pulse']:
            self.assertTrue(any(s['bpm'] and s['start']<=p['time']<s['end'] for s in d['tempo_segments']))



    def test_v11_report_html_trilingual_and_layers(self):
        import ort_bridge
        node=ort_bridge.find_node_exe()
        if not node:
            self.skipTest('Node.js not available for report.html script check')
        self.wav(np.arange(.25,8.5,.5))
        self.cli('music',self.audio,'--lang','zh')
        html=(self.out/'report.html').read_text('utf8')
        js_harness=r'''
const fs=require("fs"),vm=require("vm");
const html=fs.readFileSync(process.argv[1],"utf8");
const dataMatch=html.match(/<script type="application\/json" id="data">([\s\S]*?)<\/script>/);
const codeMatch=html.match(/<script>\r?\n("use strict";[\s\S]*?)<\/script>/);
if(!dataMatch||!codeMatch)throw new Error("Missing scripts");
class Elem{
  constructor(tag){this.tagName=tag;this.children=[];this.textContent="";this.value="";this.hidden=false;this.disabled=false;this.checked=false;this.className="";this.width=1320;this.height=282;this.clientWidth=1320;this.options=[];if(tag==="table"){this.tBodies=[new Elem("tbody")];this.tHead=new Elem("thead")}}
  append(...xs){this.children.push(...xs)}
  replaceChildren(...xs){this.children=[...xs]}
  add(opt){this.options.push(opt);this.children.push(opt)}
  getContext(){return {clearRect(){},fillRect(){},strokeRect(){},fillText(){},set fillStyle(_){},set strokeStyle(_){},set font(_){}}}
  click(){if(this.onclick)this.onclick({offsetX:400})}
}
const ids={};
for(const k of ["data","lang","title","stats","note","choose","file","status","player","layers","chart","legend","scorenote","tabs","filter","query","count","grid","table","prev","next","page"]){ids[k]=new Elem(k)}
ids.data.textContent=dataMatch[1];
const sandbox={
  document:{getElementById:k=>ids[k],createElement:t=>new Elem(t),documentElement:{lang:"en"}},
  Option:function(t,v){let o=new Elem("option");o.textContent=t;o.value=v;return o},
  URL:{createObjectURL:()=>"blob:test",revokeObjectURL(){}},
  Math,Array,Object,JSON,String,Number,Boolean
};
vm.runInNewContext(codeMatch[1],sandbox);
for(const lg of ["en","ja","zh"]){
  ids.lang.value=lg;ids.lang.onchange();
  if(!ids.title.textContent)throw new Error("Empty title for "+lg);
  if(ids.tabs.children.length!==4)throw new Error("Expected 4 tabs");
  if(ids.layers.children.length!==4)throw new Error("Expected 4 layer toggles");
}
// Toggle each tab and click a row without loaded media -> status still displays time and frame.
for(const btn of ids.tabs.children){
  btn.click();
  const rows=ids.table.tBodies[0].children;
  if(rows.length){rows[0].click();if(!ids.status.textContent.includes(":"))throw new Error("Seek status missing timecode");}
}
// Toggle a layer off and verify no error.
const cb=ids.layers.children[0].children[0];cb.checked=false;cb.onchange();
console.log("REPORT_HTML_OK");
'''
        run=subprocess.run([node,'-e',js_harness,str(self.out/'report.html')],capture_output=True,text=True)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertIn('REPORT_HTML_OK',run.stdout)

    def make_color_video(self,segments,path=None,fps=12):
        # segments: list of (rgb_tuple, seconds) or ('pan', rgb_a, rgb_b, seconds)
        target=path or self.movie
        chunks=[]
        for seg in segments:
            if seg[0]=='pan':
                _,c1,c2,sec=seg
                n_frames=round(sec*fps)
                base=np.zeros((90,160,3),dtype='uint8')
                base[:,:80]=c1; base[:,80:]=c2
                for k in range(n_frames):
                    chunks.append(np.roll(base,k*6,axis=1).tobytes())
            else:
                rgb,sec=seg
                chunks.append(bytes(rgb)*(160*90*round(sec*fps)))
        subprocess.run([FF,'-v','error','-nostdin','-f','rawvideo','-pix_fmt','rgb24',
                        '-s','160x90','-framerate',str(fps),'-i','-','-c:v','ffv1',str(target)],
                       input=b''.join(chunks),check=True)

    def test_v12_vision_consent_required_never_loads_model(self):
        self.video()
        # Non-interactive: --vision-backend without --approved-vision must stop (exit 3) and not open media.
        self.cli_to(self.home/'no_vis_ok','shots',self.movie,'--vision-backend','onnx_clip',rc=3)
        self.assertFalse((self.home/'no_vis_ok').exists())
        # Interactive: accept shots + OK, then decline vision model -> exit 3, never calls load_backend or ffmpeg.
        spec=importlib.util.spec_from_file_location("analyze_v12",TOOL)
        cli=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        args=['analyze.py','shots',str(self.movie),'--out',str(self.home/'declined_vis'),
              '--lang','zh','--vision-backend','transformers','--vision-model',str(self.home/'m')]
        with patch.object(sys,'argv',args), \
             patch.object(sys,'stdin',io.StringIO()), patch.object(sys.stdin,'isatty',return_value=True), \
             patch('builtins.input',side_effect=['是','OK','n']) as prompt, \
             patch.object(cli,'ffmpeg_command',side_effect=AssertionError('must not open media')) as open_media, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(),3)
            self.assertEqual(prompt.call_count,3)
            self.assertEqual(open_media.call_count,0)
            self.assertFalse((self.home/'declined_vis').exists())

    def test_v12_missing_dependency_and_missing_weights_offline_fallback(self):
        self.video()
        lab=self.home/'labels.csv'
        lab.write_text('start,end,label\n0,1,吉他\n',encoding='utf8')
        # Case 1: missing local weights path -> keeps offline base features, never leaks parent path.
        d1=self.cli_to(self.home/'miss_w','shots',self.movie,'--labels',str(lab),'--find','吉他',
                       '--vision-backend','onnx_clip','--vision-model',str(self.home/'absent_weights'),
                       '--approved-vision')
        self.assertEqual(d1['vision_status']['state'],'missing_weights')
        self.assertFalse(d1['vision_status']['enabled'])
        self.assertEqual([m['shot'] for m in d1['matches']],[1])
        self.assertTrue(all(not s['semantic_candidates'] for s in d1['shots']))
        self.assertNotIn(str(self.home),json.dumps(d1,ensure_ascii=False))
        # Case 2: missing optional dependency (e.g. transformers or open_clip with an existing dir).
        fake_dir=self.home/'local_openclip_dir'
        fake_dir.mkdir()
        d2=self.cli_to(self.home/'miss_dep','shots',self.movie,'--labels',str(lab),'--find','吉他',
                       '--vision-backend','open_clip','--vision-model',str(fake_dir),
                       '--approved-vision')
        self.assertIn(d2['vision_status']['state'],('missing_dependency','missing_weights'))
        self.assertFalse(d2['vision_status']['enabled'])
        self.assertEqual([m['shot'] for m in d2['matches']],[1])
        self.assertNotIn(str(self.home),json.dumps(d2,ensure_ascii=False))

    def test_v12_zero_matches_never_relaxes_exclude_and_unread_exclude_range(self):
        self.make_color_video([((230,30,30),1),((30,40,230),1),((30,220,40),1),((235,215,30),1)])
        lab=self.home/'labels.csv'
        lab.write_text('start,end,label\n0,1,吉他\n0,1,太阳\n3,4,舞台\n',encoding='utf8')
        # Shot 1 has 吉他 and 太阳; excluding 太阳 must yield 0 matches (never relax exclude!).
        d_zero=self.cli_to(self.home/'zero_m','shots',self.movie,'--labels',str(lab),
                           '--find','吉他','--exclude','太阳')
        self.assertEqual(len(d_zero['shots']),4)
        self.assertEqual(d_zero['matches'],[])
        self.assertTrue((self.home/'zero_m'/'matches.csv').exists())
        # Verify only frames in [0,1) and [3,4) reach the index. Video seeking can require preroll.
        d_rng=self.cli_to(self.home/'ex_rng','shots',self.movie,'--exclude-range','1-3')
        self.assertEqual(len(d_rng['shots']),2)
        self.assertAlmostEqual(d_rng['shots'][0]['start'],0.0,places=2)
        self.assertAlmostEqual(d_rng['shots'][0]['end'],1.0,places=2)
        self.assertAlmostEqual(d_rng['shots'][1]['start'],3.0,places=2)
        self.assertAlmostEqual(d_rng['shots'][1]['end'],4.0,places=2)
        self.assertEqual(d_rng['excluded_ranges'],[[1.0,3.0]])
        # Excluding entire requested range stops cleanly with rc=2.
        self.cli_to(self.home/'all_ex','shots',self.movie,'--start','1','--end','3','--exclude-range','0-4',rc=2)

    def test_v12_quiet_empty_stage_motion_and_duration_filter(self):
        # Shot 1: 3.0s still empty stage; Shot 2: 3.0s dynamic pan; Shot 3: 0.7s short still.
        self.make_color_video([
            ((60,75,110),3.0),
            ('pan',(220,40,40),(30,220,180),3.0),
            ((190,180,90),0.7),
        ])
        lab=self.home/'stage_labels.csv'
        lab.write_text('start,end,label\n0,3,舞台空镜\n3,6,舞台空镜\n6,6.7,舞台空镜\n',encoding='utf8')
        d=self.cli_to(self.home/'quiet_stage','shots',self.movie,'--labels',str(lab),
                      '--find','舞台空镜','--motion','still','--min-duration','2.5','--lang','zh')
        self.assertEqual(len(d['shots']),3)
        self.assertEqual([m['shot'] for m in d['matches']],[1])
        self.assertGreaterEqual(d['matches'][0]['duration'],2.5)

    def test_v12_mock_vision_low_score_conflict_borderline_exclude_and_human_override(self):
        # 4 shots:
        # Shot 1 (0..1s): confident guitar + hand close-up -> match!
        # Shot 2 (1..3.5s, 2.5s long): frame near 1.0s has guitar 0.86, later frames 0.10 -> multi-frame conflict -> review_queue!
        # Shot 3 (3.5..4.5s): low score guitar 0.42 + hand close-up 0.85 -> review_queue!
        # Shot 4 (4.5..5.5s): confident guitar + hand close-up + borderline sun 0.40 -> NOT in matches, in review_queue!
        self.make_color_video([
            ((230,30,30),1.0),
            ((30,30,230),2.5),
            ((30,220,40),1.0),
            ((235,215,30),1.0),
        ])
        mock_spec=self.home/'mock_vision.json'
        mock_spec.write_text(json.dumps({
            'rules':[
                {'start':0.0,'end':1.0,'scores':{'吉他':0.88,'手部特写':0.82}},
                {'start':1.0,'end':1.8,'scores':{'吉他':0.86,'手部特写':0.80}},
                {'start':1.8,'end':3.5,'scores':{'吉他':0.10,'手部特写':0.80}},
                {'start':3.5,'end':4.5,'scores':{'吉他':0.42,'手部特写':0.85}},
                {'start':4.5,'end':5.5,'scores':{'吉他':0.90,'手部特写':0.85,'太阳':0.40}},
            ]
        },ensure_ascii=False),encoding='utf8')
        d1=self.cli_to(
            self.home/'vis_run1','shots',self.movie,'--lang','zh',
            '--find','吉他','--find','手部特写','--exclude','太阳',
            '--verify-frames','3','--min-confidence','0.55',
            '--vision-backend','mock','--vision-model',str(mock_spec),'--approved-vision'
        )
        self.assertTrue(d1['vision_status']['enabled'])
        self.assertEqual([m['shot'] for m in d1['matches']],[1])
        rev_by_shot={r['shot']:r for r in d1['review_queue']}
        self.assertEqual(set(rev_by_shot.keys()),{2,3,4})
        self.assertEqual(rev_by_shot[4]['match_status'],'borderline_excluded')
        # Verify multi-frame conflict flag on Shot 2.
        s2_cands={c['label']:c for c in d1['shots'][1]['semantic_candidates']}
        self.assertTrue(s2_cands['吉他']['conflict'])
        self.assertEqual(s2_cands['吉他']['review_status'],'needs_review')
        self.assertGreaterEqual(d1['shots'][1]['sampled_frames'],2)

        # Now apply human review overrides and rerun with the SAME vision model:
        # - Shot 1: human vetoes 吉他 -> must NOT match anymore, candidate status stays 'rejected'!
        # - Shot 3: human confirms 吉他 -> promoted into matches!
        # - Shot 4: human vetoes 太阳 (false alarm) -> promoted into matches!
        rev_csv=self.home/'review.csv'
        rev_csv.write_text(
            'start,end,shot,decision,confirmed_labels,rejected_labels,note\n'
            '0,1,1,, ,吉他,非吉他镜头\n'
            '3.5,4.5,3,,吉他,,人工确认有吉他\n'
            '4.5,5.5,4,,,太阳,只是舞台灯非太阳\n',
            encoding='utf-8-sig'
        )
        d2=self.cli_to(
            self.home/'vis_run2','shots',self.movie,'--lang','zh',
            '--find','吉他','--find','手部特写','--exclude','太阳',
            '--verify-frames','3','--min-confidence','0.55',
            '--review',str(rev_csv),
            '--vision-backend','mock','--vision-model',str(mock_spec),'--approved-vision'
        )
        self.assertEqual([m['shot'] for m in d2['matches']],[3,4])
        s1_guitar=next(c for c in d2['shots'][0]['semantic_candidates'] if c['label']=='吉他')
        self.assertEqual(s1_guitar['review_status'],'rejected')
        s3_guitar=next(c for c in d2['shots'][2]['semantic_candidates'] if c['label']=='吉他')
        self.assertEqual(s3_guitar['review_status'],'confirmed')

    def test_keep_is_not_evidence_and_overlapping_exclusion_wins(self):
        self.video()
        labels = self.home/'labels.csv'
        labels.write_text('start,end,label\n0,1,吉他\n1,2,吉他\n1,2,手部特写\n2,3,吉他\n2,3,手部特写\n',encoding='utf8')
        rev=self.home/'review.csv'
        rev.write_text('start,end,decision\n1,2,exclude\n0,3,keep\n',encoding='utf8')
        d=self.cli('shots',self.movie,'--labels',str(labels),'--review',str(rev),
                   '--find','guitar','--find','hand close-up','--lang','zh')
        self.assertEqual([x['shot'] for x in d['matches']],[3])
        self.assertEqual(d['shots'][1]['review_decision'],'exclude')
        self.assertEqual(d['shots'][0]['review_decision'],'keep')

    def test_unknown_exclusion_no_false_clearance(self):
        self.video()
        d=self.cli('shots',self.movie,'--exclude','太阳','--lang','zh','--include-review')
        self.assertEqual(d['matches'],[])
        self.assertEqual(len(d['review_queue']),3)
        for r in d['review_queue']:
            self.assertEqual(r['match_status'],'unchecked_exclusion')
            self.assertIn('未对',r['reason'])
            self.assertNotIn('已抽查',r['reason'])

    def test_keep_cannot_release_possible_exclusion(self):
        self.video()
        spec=self.home/'mock.json'
        spec.write_text(json.dumps({'rules':[{'scores':{'sun':0.45}}]}),encoding='utf8')
        rev=self.home/'review.csv'
        rev.write_text('start,end,decision\n0,3,keep\n',encoding='utf8')
        d=self.cli('shots',self.movie,'--vision-backend','mock','--vision-model',str(spec),
                   '--approved-vision','--review',str(rev),'--include-review','--exclude','太阳')
        self.assertEqual(d['matches'],[])
        self.assertTrue(all(x['match_status']=='borderline_excluded' for x in d['review_queue']))
        self.assertEqual(len(d['review_queue']),3)

    def test_review_csv_escape_and_single_frame_ranges(self):
        self.video()
        rev=self.home/'review.csv'
        rev.write_text("start,end,confirmed_labels,note\n0,3,'=A%7CB%25,'+Info\n",encoding='utf-8-sig')
        d=self.cli('shots',self.movie,'--exclude-range','0.25-1','--exclude-range','1-2.75',
                   '--review',str(rev),'--find','=A|B%')
        self.assertEqual([x['shot'] for x in d['matches']],[1,2])
        self.assertEqual(d['shots'][0]['human_review']['note'],'+Info')
        self.assertEqual(d['allowed_ranges'],[[0.0,0.25],[2.75,None]])
        self.assertTrue(all(t<.25 or t>=2.75 for s in d['shots'] for t in s['sampled_times']))

    def test_failed_prediction_keeps_basic_index(self):
        self.video()
        spec=self.home/'bad.json'
        spec.write_text(json.dumps({'rules':[{'scores':{'sun':2.0}}]}),encoding='utf8')
        d=self.cli('shots',self.movie,'--vision-backend','mock','--vision-model',str(spec),
                   '--approved-vision','--exclude','太阳')
        self.assertEqual(d['vision_status']['state'],'inference_error')
        self.assertEqual(len(d['shots']),3)
        self.assertEqual(d['matches'],[])
        self.assertEqual(d['vision_status']['failed_at_shot'],1)
        self.assertFalse((self.out/'INCOMPLETE').exists())

    def test_bass_is_distinct_from_guitar(self):
        self.video()
        lab=self.home/'instruments.csv'
        lab.write_text('start,end,label\n0,1,ベース\n1,2,木吉他\n',encoding='utf8')
        d=self.cli('shots',self.movie,'--labels',str(lab),'--find','guitar')
        self.assertEqual([s['shot'] for s in d['matches']],[2])

    def test_empty_exclusion_rejected(self):
        self.cli('shots',self.movie,'--exclude','   ',rc=2)
        self.assertFalse(self.out.exists())

    def test_low_explicit_threshold_and_exact_ending(self):
        self.video()
        spec=self.home/'low.json'
        spec.write_text(json.dumps({'rules':[{'start':0,'end':1,'scores':{'guitar':0.15}}]}),encoding='utf8')
        d=self.cli('shots',self.movie,'--vision-backend','mock','--vision-model',str(spec),
                   '--approved-vision','--min-confidence','0.1','--find','吉他')
        self.assertEqual([x['shot'] for x in d['matches']],[1])

    def test_v12_real_onnx_runtime_backend_smoke(self):
        import ort_bridge
        if not ort_bridge.probe_onnx_runtime()['available']:
            self.skipTest('Optional onnxruntime not installed')
        # Build a valid minimal local ONNX visual encoder (GlobalAveragePool -> Flatten -> RGB [B,3]).
        def varint(n):
            out=bytearray()
            while n>=0x80:
                out.append((n&0x7f)|0x80); n>>=7
            out.append(n)
            return bytes(out)
        fv=lambda num,val: varint((num<<3)|0)+varint(val)
        fb=lambda num,data: varint((num<<3)|2)+varint(len(data))+data
        fs=lambda num,s: fb(num,s.encode('utf-8'))
        def vi(name,dims):
            sh=b''.join(fb(1,fs(2,d) if isinstance(d,str) else fv(1,d)) for d in dims)
            return fs(1,name)+fb(2,fb(1,fv(1,1)+fb(2,sh)))
        n1=fs(1,'x')+fs(2,'p')+fs(4,'GlobalAveragePool')
        n2=fs(1,'p')+fs(2,'emb')+fs(4,'Flatten')
        g=fb(1,n1)+fb(1,n2)+fs(2,'tiny_rgb')+fb(11,vi('x',['B',3,16,16]))+fb(12,vi('emb',['B',3]))
        onnx_bytes=fv(1,7)+fb(7,g)+fb(8,fs(1,'')+fv(2,11))

        model_dir=self.home/'local_onnx_clip'
        model_dir.mkdir()
        (model_dir/'visual.onnx').write_bytes(onnx_bytes)
        (model_dir/'config.json').write_text(json.dumps({
            'image_size':16,'mean':[0.0,0.0,0.0],'std':[1.0,1.0,1.0],'logit_scale':10.0
        }),encoding='utf8')
        # Shot 1 is red (matches guitar embedding [1,0,0]); Shot 2 is blue (matches sun [0,0,1]).
        np.savez(model_dir/'label_embeddings.npz',
                 guitar=np.array([1.0,0.0,0.0],dtype='float32'),
                 sun=np.array([0.0,0.0,1.0],dtype='float32'),
                 _neutral=np.array([[0.33,0.33,0.33]],dtype='float32'))
        self.make_color_video([((240,10,10),1.0),((10,10,240),1.0)])
        d=self.cli_to(
            self.home/'onnx_out','shots',self.movie,'--lang','en',
            '--find','guitar','--exclude','sun','--min-confidence','0.55',
            '--vision-backend','onnx_clip','--vision-model',str(model_dir),'--approved-vision'
        )
        self.assertTrue(d['vision_status']['enabled'])
        self.assertEqual(d['vision_status']['backend'],'onnx_clip')
        self.assertEqual([m['shot'] for m in d['matches']],[1])
        self.assertTrue(any(c['source']=='vision:onnx_clip' for c in d['shots'][0]['semantic_candidates']))

        # Repeat with a fixed batch dimension and three frames in a single call.
        fixed=fs(2,'fixed_rgb')+fb(1,n1)+fb(1,n2)+fb(11,vi('x',[1,3,16,16]))+fb(12,vi('emb',[1,3]))
        (model_dir/'visual.onnx').write_bytes(fv(1,7)+fb(7,fixed)+fb(8,fs(1,'')+fv(2,11)))
        long_src=self.home/'long.mkv'
        self.make_color_video([((240,10,10),3.0)],path=long_src)
        d2=self.cli_to(self.home/'fixed','shots',long_src,'--find','吉他','--verify-frames','3',
                       '--vision-backend','onnx_clip','--vision-model',str(model_dir),'--approved-vision')
        self.assertTrue(d2['vision_status']['enabled'])
        self.assertEqual(d2['shots'][0]['sampled_frames'],3)
        self.assertEqual([m['shot'] for m in d2['matches']],[1])

    def test_v12_trilingual_paths_special_chars_and_report_html_review(self):
        import ort_bridge
        node=ort_bridge.find_node_exe()
        if not node:
            self.skipTest('Node.js not available for shots report.html check')
        tri_dir=self.home/'映画 & 电影 review (v1.2)'
        tri_dir.mkdir()
        tri_vid=tri_dir/'テスト 映像.mkv'
        self.make_color_video([((230,30,30),1.0),((30,40,230),1.0)],path=tri_vid)
        lab=tri_dir/'ラベル 标签.csv'
        lab.write_text('start,end,label\n0,1,=BAD_FORMULA\n0,1,吉他\n1,2,</script><b>太阳</b>\n',encoding='utf-8-sig')
        out_dir=tri_dir/'出力 结果'
        d=self.cli_to(out_dir,'shots',tri_vid,'--labels',str(lab),'--find','吉他','--exclude','太阳','--lang','ja')
        self.assertEqual([m['shot'] for m in d['matches']],[1])
        self.assertIn("'=BAD_FORMULA",(out_dir/'shots.csv').read_text('utf-8-sig'))
        html_text=(out_dir/'report.html').read_text('utf8')
        self.assertNotIn('</script><b>太阳</b>',html_text)
        # Verify shots review UI (tabs, multi-condition filters, Keep/Exclude, CSV export) in Node VM.
        js_harness=r'''
const fs=require("fs"),vm=require("vm");
const html=fs.readFileSync(process.argv[1],"utf8");
const dataMatch=html.match(/<script type="application\/json" id="data">([\s\S]*?)<\/script>/);
const codeMatch=html.match(/<script>\r?\n("use strict";[\s\S]*?)<\/script>/);
let exports=[];
class Elem{
  constructor(tag){this.tagName=tag;this.children=[];this.textContent="";this.value="";this.hidden=false;this.disabled=false;this.checked=false;this.className="";this.width=1320;this.height=282;this.clientWidth=1320;this.options=[];if(tag==="table"){this.tBodies=[new Elem("tbody")];this.tHead=new Elem("thead")}}
  append(...xs){this.children.push(...xs)}
  replaceChildren(...xs){this.children=[...xs]}
  add(opt){this.options.push(opt);this.children.push(opt)}
  getContext(){return {clearRect(){},fillRect(){},strokeRect(){},fillText(){},set fillStyle(_){},set strokeStyle(_){},set font(_){}}}
  click(){if(this.tagName==="a"&&this.download){exports.push({name:this.download,href:this.href});} if(this.onclick)this.onclick({offsetX:400})}
}
const ids={};
for(const k of ["data","lang","title","stats","note","visionbanner","choose","file","status","player","layers","chart","legend","scorenote","tabs","shotfilters","incQuery","excQuery","minDur","revFilter","exportShots","exportReview","filter","query","count","grid","table","prev","next","page"]){ids[k]=new Elem(k)}
ids.data.textContent=dataMatch[1];
let blobs=[];
const sandbox={
  document:{getElementById:k=>ids[k],createElement:t=>new Elem(t),documentElement:{lang:"en"}},
  Option:function(t,v){let o=new Elem("option");o.textContent=t;o.value=v;return o},
  Blob:function(parts){this.text=parts.join("");blobs.push(this.text)},
  URL:{createObjectURL:b=>"blob:"+blobs.length,revokeObjectURL(){}},
  setTimeout:fn=>fn(),
  Math,Array,Object,JSON,String,Number,Boolean,Map,Set,parseFloat
};
vm.runInNewContext(codeMatch[1],sandbox);
// Switch all 3 languages without errors.
for(const lg of ["en","ja","zh"]){ids.lang.value=lg;ids.lang.onchange();if(!ids.visionbanner.textContent)throw new Error("Missing vision banner");}
// Initial tab is Matches with 1 shot card.
if(ids.grid.children.length!==1)throw new Error("Expected 1 match card, got "+ids.grid.children.length);
// Switch to All Shots tab -> 2 cards.
ids.tabs.children[2].click();
if(ids.grid.children.length!==2)throw new Error("Expected 2 all-shot cards");
// Click Exclude on Shot 1 -> verify Export Review CSV captures decision=exclude and protects formulas.
const card1=ids.grid.children[0];
const actions=card1.children[card1.children.length-1];
actions.children[1].click(); // Exclude button
ids.exportReview.click();
ids.exportShots.click();
if(exports.length!==2)throw new Error("Expected 2 CSV exports");
if(!blobs[0].includes('"exclude"'))throw new Error("Review CSV missing exclude decision: "+blobs[0]);
if(blobs[1].includes("BAD_FORMULA"))throw new Error("Vetoed shot leaked into export");
const card2=ids.grid.children[1];
card2.children[card2.children.length-1].children[0].click();
ids.tabs.children[0].click();
if(ids.grid.children.length!==0)throw new Error("Keep bypassed required query tags");
ids.tabs.children[2].click();
const resetCard=ids.grid.children[0];
resetCard.children[resetCard.children.length-1].children[2].click();
ids.incQuery.value="guitar";ids.incQuery.oninput();
if(ids.grid.children.length!==1)throw new Error("Trilingual live filter failed");
ids.exportShots.click();
if(!blobs[2].includes("'=BAD_FORMULA"))throw new Error("Formula escaping or valid export failed");
ids.excQuery.value="ギター";ids.excQuery.oninput();
if(ids.grid.children.length!==0)throw new Error("Exclusion alias missed");
console.log("SHOTS_REPORT_HTML_OK");
'''
        run=subprocess.run([node,'-e',js_harness,str(out_dir/'report.html')],capture_output=True,text=True)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertIn('SHOTS_REPORT_HTML_OK',run.stdout)


if __name__=='__main__':unittest.main(verbosity=2)
