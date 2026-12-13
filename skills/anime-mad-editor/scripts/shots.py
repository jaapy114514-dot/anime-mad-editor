"""Sample a local video, suppress one-frame flashes, and index visual properties."""
import csv
from collections import deque
import math
import subprocess

import numpy as np
from PIL import Image


def read_labels(p):
    if not p:return []
    with p.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not {'start','end','label'}<=set(reader.fieldnames or ()):
            raise ValueError('Labels CSV requires start,end,label')
        rows=[]
        for row in reader:
            lo,hi=float(row.get('start') or 'nan'),float(row.get('end') or 'nan')
            name=(row.get('label') or '').strip()
            if not (0<=lo<hi and math.isfinite(hi) and name):
                raise ValueError(f'Invalid tag at CSV line {reader.line_num}')
            rows.append((lo,hi,name))
    return rows


def read_frame(stream):
    # PPM keeps the true thumbnail aspect ratio, even with non-16:9 video.
    magic=stream.readline()
    if not magic:return None
    if magic.strip()!=b'P6':raise ValueError('Expected PPM frames')
    sizes=stream.readline().split()
    if len(sizes)!=2 or stream.readline().strip()!=b'255':
        raise ValueError('Invalid PPM header')
    w,h=map(int,sizes)
    buf=stream.read(3*w*h)
    if len(buf)!=3*w*h:raise ValueError('Truncated frame')
    im=Image.frombytes('RGB',(w,h),buf)
    small=np.asarray(im.resize((64,36),Image.Resampling.BILINEAR),dtype='f')/255.
    bins=(small*7.999).astype('i')
    hist=np.bincount((bins[:,:,0]*64+bins[:,:,1]*8+bins[:,:,2]).ravel(),minlength=512)
    y=small@np.array([.2126,.7152,.0722],dtype='f')
    return (im,small,hist/hist.sum(),y)


def delta(left,right):
    pixel=float(np.abs(left[1]-right[1]).mean())
    hist=float(np.abs(left[2]-right[2]).sum()*.5)
    # Histograms alone can jump across a bin boundary under small exposure changes.
    score=pixel*(.85+.85*hist)+.15*hist*min(1.,pixel*12)
    move=float(np.abs(left[3]-right[3]).mean())
    return score,move


class Shot:
    def __init__(self,first,score):
        self.first=first
        self.cut=score
        self.best=None
        self.best_score=-1.
        self.movements=[]
        self.metrics=[]
        self.recent=deque(maxlen=3)

    def add(self,index,frame,motion):
        im,small,_,y=frame
        light=float(y.mean())
        saturation=float((small.max(2)-small.min(2)).mean())
        warmth=float((small[:,:,0]-small[:,:,2]).mean())
        detail=float(np.abs(np.diff(y,axis=0)).mean()+np.abs(np.diff(y,axis=1)).mean())
        self.metrics.append((light,saturation,warmth,detail))
        if index>self.first:self.movements.append(motion)
        rating=detail+.23*min(light,1-light)-.2*motion
        if self.best is None or rating>self.best_score:
            self.best=(index,im)
            self.best_score=rating

    def finish(self,n,stop,a,labels):
        start=a.start+self.first/a.sample_fps
        frame,im=self.best
        path=f'thumbs/shot-{n:05d}.jpg'
        im.save(a.out/path,quality=87,optimize=True)
        light,saturation,warmth,detail=np.median(self.metrics,axis=0)
        motion=float(np.mean(self.movements)) if self.movements else 0.
        motion12=motion*a.sample_fps/12
        dur=stop-start
        tags=['dark' if light<.28 else 'bright' if light>.70 else 'midtone',
              'warm' if warmth>.065 else 'cool' if warmth<-.065 else 'neutral',
              'muted' if saturation<.10 else 'vivid' if saturation>.33 else 'soft',
              'unknown' if not self.movements else 'still' if motion12<.013 else 'dynamic' if motion12>.060 else 'gentle',
              'detailed' if detail>.10 else 'simple',
              'short' if dur<.8 else 'long' if dur>=3 else 'medium']
        custom=list(dict.fromkeys(label for lo,hi,label in labels if hi>start+1e-7 and lo<stop-1e-7))
        return dict(shot=n,start=round(start,5),end=round(stop,5),duration=round(dur,5),
                    key_time=round(a.start+frame/a.sample_fps,5),thumb=path,tags=tags,
                    labels=custom,cut_score=round(self.cut,4),motion=round(motion,4),
                    luma=round(float(light),4),saturation=round(float(saturation),4))


def analyze(a,cmd,write):
    labels=read_labels(a.labels)
    (a.out/'thumbs').mkdir()
    fps=a.sample_fps
    limit=.41-.33*a.sensitivity
    filters=f"fps=fps={fps}:start_time=0:round=up,scale=320:-2:flags=fast_bilinear,format=rgb24"
    cmd=cmd+['-map','0:V:0','-an','-vf',filters,'-threads','1','-c:v','ppm','-f','image2pipe','-']
    rows=[]
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE)
    try:
        one=read_frame(proc.stdout)
        if one is None:raise ValueError("No video frames in the selected interval.")
        selected=Shot(0,0)
        selected.add(0,one,0.)
        prev=one
        current=read_frame(proc.stdout)
        i=1
        suppressed=0
        while current is not None:
            future=read_frame(proc.stdout)
            t=a.start+i/fps
            if a.end is not None and t>=a.end:
                current=future
                continue
            score,motion=delta(prev,current)
            can_cut=(i-selected.first)/fps+1e-8>=a.min_shot
            # A hard cut can keep the same palette. Accept a smaller jump only
            # between quiet frames, with a persistent change in spatial layout.
            weak=False
            if (can_cut and .78*limit<=score<limit and future is not None
                    and len(selected.recent)==3 and max(selected.recent)<.35*limit):
                weak=(float(np.std(prev[3]-current[3]))>.04
                      and delta(current,future)[0]<.35*limit
                      and delta(prev,future)[0]>.70*limit)
            if score>=limit and future is not None and delta(prev,future)[0]<limit*.6:
                # A -> flash -> A. Keep the previous image as the comparison frame.
                suppressed+=1
            else:
                if (score>=limit or weak) and can_cut:
                    rows.append(selected.finish(len(rows)+1,t,a,labels))
                    selected=Shot(i,score)
                    motion=0.
                else:
                    selected.recent.append(score)
                selected.add(i,current,motion)
                prev=current
            i+=1
            current=future
        proc.stdout.close()
        if proc.wait()!=0:raise ValueError("FFmpeg could not decode the selected video.")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdout.close()
    end=a.start+i/fps
    if a.end is not None:end=min(end,a.end)
    rows.append(selected.finish(len(rows)+1,end,a,labels))
    write(a.out/'shots.csv',rows,list(rows[0]))
    print(len(rows),'shots,',suppressed,'isolated flashes skipped')
    return dict(end=round(end,6),sample_fps=fps,min_shot=a.min_shot,
                cut_threshold=round(limit,4),suppressed_flashes=suppressed,shots=rows)
