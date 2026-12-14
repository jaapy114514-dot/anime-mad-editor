"""Offline retrieval check. The colors are placeholders. All content labels are human-supplied."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def require(condition, why):
    if not condition:
        raise ValueError(why)


def run(tool, ff, check_v12):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        movie, labels, output = root / 'toy.mkv', root / 'labels.csv', root / 'out'
        colors = [(241, 23, 42), (19, 28, 255), (10, 230, 65), (248, 235, 10)]
        raw = b''.join(bytes(c) * (160 * 90 * 12) for c in colors)
        subprocess.run([ff, '-nostdin', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                        '-s', '160x90', '-framerate', '12', '-i', '-', '-c:v', 'ffv1', str(movie)],
                       input=raw, check=True)
        tags = [['吉他', '手部特写'], ['吉他', '手部特写', '太阳'], ['吉他'], ['手部特写']]
        with labels.open('w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(['start', 'end', 'label'])
            for i, group in enumerate(tags):
                for tag in group:
                    writer.writerow([i, i+1, tag])
        cmd = [sys.executable, '-B', str(tool), 'shots', str(movie), '--out', str(output),
               '--ffmpeg', ff, '--approved', 'shots', '--requirements',
               'synthetic 4 shots with supplied labels only', '--lang', 'zh', '--labels', str(labels)]
        if check_v12:
            cmd += ['--find', '吉他', '--find', '手部特写', '--exclude', '太阳']
        subprocess.run(cmd, stdin=subprocess.DEVNULL, check=True)
        data = json.loads((output / 'analysis.json').read_text(encoding='utf-8'))
    rows = data['shots']
    require([r['shot'] for r in rows] == [1, 2, 3, 4], 'Keep the full shot index')
    require([sorted(r['labels']) for r in rows] == [sorted(t) for t in tags], 'Preserve labels')
    print('v1.0-compatible check OK. Four synthetic shots, supplied labels only.')
    if check_v12:
        require([r['shot'] for r in data['matches']] == [1], 'Expected only shot 1')
        match = data['matches'][0]
        require(match['start'] == 0 and match['end'] == 1, 'Wrong source interval')
        require(isinstance(match['reason'], str) and match['reason'].strip(), 'Missing reason')
        require(all(not r.get('semantic_candidates') for r in rows), 'Model was not enabled')
        print('v1.2 supplied-label retrieval OK. No visual model tested.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, default=Path(__file__).resolve().parent / 'anime-mad-editor')
    p.add_argument('--ffmpeg')
    p.add_argument('--check-v12', action='store_true', help='Require the new v1.2 query options')
    args = p.parse_args()
    ff = args.ffmpeg or os.environ.get('FFMPEG_BINARY') or shutil.which('ffmpeg')
    if not ff:
        from imageio_ffmpeg import get_ffmpeg_exe
        ff = get_ffmpeg_exe()
    run(args.repo / 'skills/anime-mad-editor/scripts/analyze.py', ff, args.check_v12)
