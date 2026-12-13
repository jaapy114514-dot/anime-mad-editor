"""Opt-in local MAD media analysis. No media is opened before both confirmations."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("music", "shots"))
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path, required=True, help="New, private directory")
    p.add_argument("--lang", choices=("en", "ja", "zh"), default="en")
    p.add_argument("--start", type=float, default=0, help="Source seconds inclusive")
    p.add_argument("--end", type=float, help="Source seconds exclusive")
    p.add_argument("--ffmpeg", help="Path to FFmpeg, otherwise FFMPEG_BINARY or PATH")
    p.add_argument("--approved", choices=("music", "shots"), help="Only after explicit opt-in for this input")
    p.add_argument("--requirements", help="Confirmed preferences or 'none'. Apply preferences via flags.")
    p.add_argument("--sensitivity", type=float, default=0.5, help="0..1, higher detects more")
    p.add_argument("--focus", choices=("all", "bass", "high"), help="Music onset weighting")
    p.add_argument("--gap", type=float, help="Minimum gap in seconds between music events")
    p.add_argument("--timeline-fps", type=float, help="Editing fps for music markers")
    p.add_argument("--sample-fps", type=int, help="Shot sampling rate, default 12")
    p.add_argument("--min-shot", type=float, help="Minimum cut spacing in seconds")
    p.add_argument("--labels", type=Path, help="Optional user-supplied UTF-8 CSV with start,end,label")
    return p


def consent(a):
    k = ("en", "ja", "zh").index(a.lang)
    prompts = {
        "music": ["Analyze spectrum and drum candidates?", "音楽の周波数解析と打点検出を使いますか？", "是否启用音乐频谱分析与鼓点检测？"],
        "shots": ["Detect shots, classify and save thumbnails?", "カット検出・分類を行い、サムネイルを保存しますか？", "是否启用自动分镜、分类并保留缩略图？"],
        "limits": ["Any requirements? Check the settings. Type OK if they match, otherwise stop and change the flags.",
                   "ご要望はありますか？ 設定を確認し、合っていれば OK と入力してください。変更する場合は中止してください。",
                   "有无特别要求？请核对范围和参数。符合要求请输入 OK，否则停止并修改选项。"]}
    if a.approved is not None and a.approved != a.mode:
        return False
    if a.approved is None:
        if not sys.stdin.isatty():
            return False
        print(a.source)
        if input(prompts[a.mode][k] + " [y/N] ").strip().lower() not in ("y", "yes", "是", "はい"):
            return False
    if a.approved is None or not (a.requirements or "").strip():
        if not sys.stdin.isatty():
            return False
        print("settings", {n:str(v) for n,v in vars(a).items() if v is not None and n not in ('approved','ffmpeg')})
        if input(prompts['limits'][k]+" ").strip().lower() != "ok":
            return False
        a.requirements = a.requirements or "confirmed settings"
    return True


def validate(p,a):
    def between(x,low,high):
        return math.isfinite(x) and low <= x <= high
    if not between(a.start,0,1e8) or (a.end is not None and not (a.start < a.end <= 1e8)):
        p.error("Use 0 <= start < end (seconds)")
    if not between(a.sensitivity,0,1):
        p.error("Sensitivity must be in [0,1]")
    if a.mode == 'music':
        if any(q is not None for q in (a.labels,a.min_shot,a.sample_fps)):
            p.error("Shot options cannot be used in music mode")
        a.focus = a.focus or "all"
        a.gap = 0.09 if a.gap is None else a.gap
        a.timeline_fps = 24 if a.timeline_fps is None else a.timeline_fps
        if not between(a.gap,0.03,2) or not between(a.timeline_fps,1,240):
            p.error("Use 0.03..2 for gap and 1..240 for editing fps")
    else:
        if any(q is not None for q in (a.focus,a.gap,a.timeline_fps)):
            p.error("Music options cannot be used in shots mode")
        a.sample_fps = 12 if a.sample_fps is None else a.sample_fps
        a.min_shot = 0.16 if a.min_shot is None else a.min_shot
        if not between(a.sample_fps,1,60) or not between(a.min_shot,0,600):
            p.error("Use 1..60 for sample fps and 0..600 for min-shot")


def ffmpeg_command(a):
    ff = a.ffmpeg or os.environ.get('FFMPEG_BINARY') or shutil.which('ffmpeg')
    if not ff:
        try:
            from imageio_ffmpeg import get_ffmpeg_exe
            ff = get_ffmpeg_exe()
        except (ImportError,RuntimeError):
            raise ValueError("FFmpeg missing. Supply --ffmpeg PATH or put ffmpeg on PATH.")
    if not a.source.is_file():
        raise ValueError("Select a local media file.")
    cmd = [ff,'-nostdin','-hide_banner','-v','error','-xerror','-protocol_whitelist','file,pipe',
           '-ss',str(a.start),'-i',str(a.source.resolve())]
    if a.end is not None:
        cmd.extend(['-t',str(a.end-a.start)])
    return cmd + ['-sn','-dn','-filter_threads','2']


def csv_out(path,rows,fields):
    with path.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore")
        w.writeheader()
        for r in rows:
            def clean(x):
                if isinstance(x,list):
                    x=" | ".join(x)
                if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')):
                    return "'"+x
                return x
            w.writerow({k:clean(r[k]) for k in fields})


def main():
    p=parser()
    a=p.parse_args()
    validate(p,a)
    try:
        try:
            enabled=consent(a)
        except (EOFError,KeyboardInterrupt):
            enabled=False
        if not enabled:
            print("Skipped. No media opened. Confirm module and preferences first.",file=sys.stderr)
            return 3
        a.source=a.source.expanduser()
        a.out=a.out.expanduser()
        if a.labels is not None:
            a.labels=a.labels.expanduser()
        if a.out.exists():
            raise ValueError("Output directory already exists. Choose a new path.")
        cmd=ffmpeg_command(a)
        if a.mode=='music':
            from music import analyze
        else:
            from shots import analyze
        a.out.mkdir(parents=True,exist_ok=False)
        marker=a.out/'INCOMPLETE'
        marker.write_text("Analysis not completed.",encoding='utf-8')
        data=analyze(a,cmd,csv_out)
        data.update(schema=1, mode=a.mode, start=a.start, lang=a.lang,
                    preferences=a.requirements, sensitivity=a.sensitivity)
        raw=json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False)
        (a.out/'analysis.json').write_text(raw,encoding='utf8')
        page=Path(__file__).with_name('report.html').read_text(encoding='utf8')
        page=page.replace('__ANALYSIS_JSON__',raw.replace('<',r'\u003c').replace('&',r'\u0026'))
        (a.out/'report.html').write_text(page,encoding='utf8')
        marker.unlink()
        print(a.out/'report.html')
        return 0
    except (ValueError,OSError,ImportError,subprocess.CalledProcessError) as exc:
        print('Analysis stopped:',exc,file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())
