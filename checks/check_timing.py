"""Offline timing check for the handoff. Uses only clicks made in a temporary folder."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

import numpy as np


def require(condition, why):
    if not condition:
        raise ValueError(why)


def run(tool, ffmpeg):
    # Absolute seconds. Discard clicks outside [3, 31). The pause is intentional.
    rate = 22050
    beats = [3.25 + n * 2 / 3 for n in range(18)] + [19.25 + n / 2 for n in range(24)]
    samples = np.zeros(rate * 32)
    t = np.arange(1800) / rate
    for i, at in enumerate([1] + beats + [31.5]):
        k = round(at * rate)
        hit = np.sin(2 * np.pi * (75 if i % 2 else 6500) * t) * np.exp(-45 * t)
        samples[k:k+len(hit)] = hit
    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder)
        source, output = home / 'test.wav', home / 'result'
        with wave.open(str(source), 'wb') as f:
            f.setparams((1, 2, rate, len(samples), 'NONE', ''))
            f.writeframes((samples * 29000).astype('<i2').tobytes())
        cmd = [sys.executable, '-B', str(tool), 'music', str(source), '--out', str(output),
               '--approved', 'music', '--requirements', 'synthetic test only, 3-31s, 24fps',
               '--start', '3', '--end', '31', '--timeline-fps', '24']
        if ffmpeg:
            cmd += ['--ffmpeg', ffmpeg]
        subprocess.run(cmd, stdin=subprocess.DEVNULL, check=True)
        data = json.loads((output / 'analysis.json').read_text(encoding='utf-8'))
    hits = data['hits']
    require(len(hits) == len(beats), 'Expected 42 onsets on this clean fixture')
    for h, t0 in zip(hits, beats):
        require(abs(h['time'] - t0) <= 0.024, 'Onset drift over 24 ms')
        require(abs(h['frame'] - math.floor(t0 * 24 + 0.5)) <= 1, 'Frame drift over one frame')
    print('onsets:', len(hits), 'global estimate:', data.get('tempo'))
    print('v1.0-compatible timing OK. Local tempo segments:', len(data.get('tempo_segments', [])))
    return data


def check_v11(d):
    segments = d.get('tempo_segments')
    require(isinstance(segments, list) and segments, 'Missing tempo_segments')
    last = 3
    for seg in segments:
        require(last <= seg['start'] < seg['end'] <= 31, 'Invalid time range or overlap')
        last = seg['end']
        require(0 <= seg['confidence'] <= 1, 'Expected confidence in [0,1]')
        if seg['bpm'] is not None:
            require(seg['bpm'] > 0 and math.isfinite(seg['bpm']), 'Invalid BPM')
            require(seg['end'] <= 16 or seg['start'] >= 18, 'Tempo invented in pause')
    for lo, hi, target in [(5, 13, 90), (21, 29, 120)]:
        correct = sum(max(0, min(hi, s['end']) - max(lo, s['start'])) for s in segments
                      if s['bpm'] is not None and abs(s['bpm'] - target) <= 2)
        require(correct >= 6, f'Expected >=6s of {target} +/-2 BPM in [{lo},{hi})')
    require('cut_suggestions' in d and isinstance(d['cut_suggestions'], list), 'Missing suggestions')
    cuts = d['cut_suggestions']
    require(any(c['action'] == 'cut' for c in cuts), 'No cut candidate on click track')
    for c in cuts:
        t = c['time']
        require(3 <= t < 31 and c['action'] in ('cut', 'hold', 'review'), 'Bad cue')
        require(abs(c['frame'] - math.floor(t * 24 + 0.5)) <= 1, 'Wrong absolute frame')
        require(isinstance(c['reason'], str) and c['reason'].strip(), 'Missing cue explanation')
        if c['action'] == 'cut':
            require(any(abs(t - h['time']) <= 1/24 for h in d['hits']), 'Unsupported cut')
    print('v1.1 synthetic timing check OK. This does not establish performance on real songs.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, default=Path(__file__).resolve().parent / 'anime-mad-editor')
    p.add_argument('--ffmpeg')
    p.add_argument('--check-v11', action='store_true', help='Require the new v1.1 fields')
    args = p.parse_args()
    result = run(args.repo / 'skills/anime-mad-editor/scripts/analyze.py', args.ffmpeg)
    if args.check_v11:
        check_v11(result)
