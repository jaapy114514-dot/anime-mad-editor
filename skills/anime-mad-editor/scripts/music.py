"""Local short-time Fourier analysis, onset markers and an optional pulse estimate."""
import math
import subprocess

import numpy as np

SR, N, HOP = 22050, 1024, 128
STEP = HOP / SR
EDGES = (22, 65, 145, 310, 1210, 3900, 10900)
BANDS = ('sub','bass','low_mid','mid','presence','high')


def features(x):
    blocks = np.lib.stride_tricks.sliding_window_view(np.pad(x,N//2),N)[::HOP]
    window = np.hanning(N).astype('f')
    freq = np.fft.rfftfreq(N,1/SR)
    ranges = [np.where((freq>=lo)&(freq<hi))[0] for lo,hi in zip(EDGES, EDGES[1:])]
    amps, flux=[],[]
    prev=np.zeros((2,len(freq)),dtype='f')
    for i in range(0,len(blocks),512):
        mag=np.abs(np.fft.rfft(blocks[i:i+512]*window,axis=1)).astype('f')*(2/window.sum())
        log=np.concatenate((prev,np.log1p(60*mag)))
        change=np.maximum(log[2:]-log[:-2],0)
        prev=log[-2:].copy()
        amps.append(np.stack([np.sqrt((mag[:,k]**2).sum(1)) for k in ranges],axis=1))
        flux.append(np.stack([np.linalg.norm(change[:,k],axis=1) for k in ranges],axis=1))
    return np.vstack(amps),np.vstack(flux)


def detect(amps,flux,a):
    weights={'all':[1,1,.95,.9,.85,.8], 'bass':[1.7,1.8,1.3,.55,.25,.12],
             'high':[.16,.25,.48,.9,1.4,1.6]}[a.focus]
    scale=np.maximum(np.percentile(flux,99,axis=0),np.maximum(.10,flux.max(0)*.12))
    novelty=flux/scale*np.array(weights)
    env=np.linalg.norm(novelty,axis=1)
    env=np.convolve(np.pad(env,1),[.25,.5,.25],mode='valid')
    # A local threshold prevents loud choruses from masking quieter verses.
    near=np.lib.stride_tricks.sliding_window_view(np.pad(env,24),49)
    median=np.median(near,axis=1)
    mad=np.median(np.abs(near-median[:,None]),axis=1)
    threshold=median+(3.1-2*a.sensitivity)*mad+max(.07,.11*np.percentile(env,97))*(1.6-1.25*a.sensitivity)
    peaks=np.flatnonzero((env>=np.r_[0,env[:-1]]) & (env>np.r_[env[1:],0]) &
                         (env>threshold) & (amps.max(axis=1)>.0005))
    blocked=np.zeros(len(env),dtype=bool)
    radius=max(1,math.ceil(a.gap/STEP))
    indices=[]
    for i in peaks[np.argsort(-env[peaks])]:
        if blocked[i]:continue
        indices.append(int(i))
        blocked[max(0,i-radius+1):i+radius]=True
    return sorted(indices),env


def pulse(indices,env,duration):
    # Require actual repeating onsets. Never create a fallback tempo for silence.
    if len(indices)<5 or duration<2.0:return None,[]
    times=np.asarray(indices)*STEP
    strengths=np.sqrt(env[indices]/max(env[indices]))
    votes=[]
    # Test both the beat and its eighth-note subdivision. A nearly even
    # alternation can cancel at the fundamental while agreeing at twice the rate.
    for bpm in np.arange(60.,201.,.25):
        per=60/bpm
        phases=(times/per)%1
        for mult in (1,2):
            z=np.dot(strengths,np.exp(2j*np.pi*mult*phases))/strengths.sum()
            if abs(z)<.28:continue
            offset=(np.angle(z)/(2*np.pi))%1/mult
            residual=np.abs((mult*(phases-offset)+.5)%1-.5)
            matched=residual < .115
            if matched.sum()<5:continue
            span=max(1,round((times[-1]-times[0])*mult/per)+1)
            coverage=min(1.,float(matched.sum())/span)
            fit=float(strengths[matched].sum()/strengths.sum())
            if mult==2:
                other=offset+.5
                mass=lambda phase:strengths[np.abs((phases-phase+.5)%1-.5)<.1].sum()
                if mass(other)>mass(offset):offset=other
            score=abs(z)*math.sqrt(coverage)*fit*(1. if mult==1 else .83)
            votes.append((score, float(bpm),float(offset),mult))
    if not votes:return None,[]
    score,bpm,phase,mult=max(votes)
    if score<.34:return None,[]
    period=60/bpm
    if phase>.975:phase=0.
    return {'bpm':bpm,'fit':round(float(score),3),'subdivision':mult},np.arange(phase*period,duration,period).tolist()


def transient(amps,i):
    # Compare the attack with the preceding ~40 ms. These are spectral
    # candidates rather than a trained source separator.
    before=amps[max(0,i-9):max(0,i-3)]
    floor=before.mean(0) if len(before) else np.zeros(6)
    gain=np.maximum(0,amps[i:i+8].max(0)-floor)
    low,body,top=(float(np.linalg.norm(gain[u:v])) for u,v in [(0,2),(2,4),(4,6)])
    if low>max(.006,body*1.65,top*1.8):return 'kick-like'
    if top>max(.003,body*1.20,low*1.7):return 'hat-like'
    if body>.005 and top>body*.31 and low<body*.9:return 'snare-like'
    return 'other'


def analyze(a,cmd,write):
    raw=subprocess.check_output(cmd+['-map','0:a:0','-vn','-ar',str(SR),'-ac','1','-f','f32le','-'])
    x=np.frombuffer(raw,dtype='<f4')
    if not len(x):raise ValueError("No audio samples in the selected interval.")
    duration=len(x)/SR
    amps,flux=features(x)
    indices,env=detect(amps,flux,a)
    indices=[i for i in indices if i*STEP<duration]
    tempo,beats=pulse(indices,env,duration)
    hits=[]
    peak=max(float(env.max()),1e-10)
    def mark(t):
        return dict(time=round(a.start+t,5),frame=math.floor((a.start+t)*a.timeline_fps+.5))
    for i in indices:
        # Classify the changing spectrum, not the identity of an instrument.
        q=flux[i]
        power=np.array([np.linalg.norm(q[:2]),np.linalg.norm(q[2:4]),np.linalg.norm(q[4:])])
        label=('low','mid','high')[int(power.argmax())]
        if power.max()/max(float(power.sum()),1e-10)<.52:label='mixed'
        hits.append(dict(**mark(i*STEP),candidate=transient(amps,i),band=label,strength=round(float(env[i])/peak,4)))
    grid=[mark(t) for t in beats]
    write(a.out/'hits.csv',hits,['time','frame','candidate','band','strength'])
    write(a.out/'pulse.csv',grid,['time','frame'])
    # Aggregate ~46 ms per row. The reported levels are relative to the largest band.
    stride=8
    bands=np.maximum.reduceat(amps,np.arange(0,len(amps),stride),axis=0)
    levels=np.maximum(-90,20*np.log10(np.maximum(bands,1.e-10)/max(float(amps.max()),1.e-6)))
    if amps.max()<1.e-6:levels.fill(-90.)
    matrix=[]
    for i,v in enumerate(levels):
        if i*stride*STEP>=duration:break
        matrix.append([round(a.start+i*stride*STEP,5),*np.round(v.astype(float),1).tolist()])
    names=['time']+[k+'_db_rel' for k in BANDS]
    write(a.out/'spectrum.csv',(dict(zip(names,row)) for row in matrix),names)
    print(len(hits),'onset candidates, estimated tempo:',tempo)
    return dict(end=round(a.start+duration,6),hits=hits,pulse=grid,tempo=tempo,
                bands=list(BANDS),hz=EDGES, spectrum=matrix,focus=a.focus,gap=a.gap,
                timeline_fps=a.timeline_fps,hop_seconds=STEP)
