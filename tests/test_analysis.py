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


if __name__=='__main__':unittest.main(verbosity=2)
