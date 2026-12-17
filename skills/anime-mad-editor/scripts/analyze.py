"""Opt-in local MAD media analysis. No media or visual model is opened before confirmations."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def parse_range_spec(spec):
    m = re.fullmatch(r'\s*([0-9]+(?:\.[0-9]+)?)\s*(?:-|to|:)\s*([0-9]+(?:\.[0-9]+)?)\s*', spec or '')
    if not m:
        raise ValueError(f"Invalid time range '{spec}'. Use START-END in seconds (e.g. 10-20).")
    lo, hi = float(m.group(1)), float(m.group(2))
    if not (math.isfinite(lo) and math.isfinite(hi) and 0 <= lo < hi <= 1e8):
        raise ValueError(f"Invalid time range '{spec}'. Require 0 <= start < end.")
    return (lo, hi)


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
    # Music options
    p.add_argument("--focus", choices=("all", "bass", "high"), help="Music onset weighting")
    p.add_argument("--gap", type=float, help="Minimum gap in seconds between music events")
    p.add_argument("--timeline-fps", type=float, help="Editing fps for music markers")
    p.add_argument("--pacing", choices=("fast", "balanced", "long"), help="Cut suggestion density preference")
    p.add_argument("--min-cut", type=float, help="Minimum spacing in seconds between suggested cuts")
    # Shots & retrieval options
    p.add_argument("--sample-fps", type=int, help="Shot sampling rate, default 12")
    p.add_argument("--min-shot", type=float, help="Minimum cut spacing in seconds")
    p.add_argument("--labels", type=Path, help="Optional user-supplied UTF-8 CSV with start,end,label")
    p.add_argument("--review", type=Path, help="Optional human review override CSV exported from report or edited locally")
    p.add_argument("--find", action="append", help="Repeatable required concept/tag (ALL --find terms must match)")
    p.add_argument("--exclude", action="append", help="Repeatable excluded visual concept/tag (ANY hit excludes the shot)")
    p.add_argument("--exclude-range", action="append", help="Omit interval START-END from frame analysis. Codec seeking may still read nearby data.")
    p.add_argument("--motion", action="append", choices=("still", "gentle", "dynamic"), help="Repeatable allowed motion class filter")
    p.add_argument("--min-duration", type=float, help="Minimum shot duration in seconds for matches")
    p.add_argument("--max-duration", type=float, help="Maximum shot duration in seconds for matches")
    p.add_argument("--min-confidence", type=float, help="0..1 confidence threshold for semantic candidates, default 0.55")
    p.add_argument("--include-review", action="store_true", help="Include needs_review items in matches (default keeps them separate)")
    p.add_argument("--verify-frames", type=int, help="1..9 frames inspected on long shots when verifying content, default 3")
    # Optional strictly-local visual classification options (off by default, separately confirmed)
    p.add_argument("--vision-backend", choices=("none", "transformers", "open_clip", "onnx_clip", "mock"),
                   help="Optional local visual model backend (default: none)")
    p.add_argument("--vision-model", type=Path, help="Local model directory or checkpoint path (no network download)")
    p.add_argument("--vision-arch", help="Optional OpenCLIP architecture name, default ViT-B-32")
    p.add_argument("--vision-device", help="Device for local vision backend (default: cpu)")
    p.add_argument("--vision-labels", action="append", help="Repeatable custom concept labels for local visual classification")
    p.add_argument("--approved-vision", action="store_true", help="Separate explicit opt-in required when --vision-backend is enabled")
    return p


def consent(a):
    k = ("en", "ja", "zh").index(a.lang)
    prompts = {
        "music": ["Analyze spectrum, tempo segments and cut candidates?",
                  "音楽の周波数解析・区間テンポ推定とカット候補検出を使いますか？",
                  "是否启用音乐频谱、分段节拍与卡点建议分析？"],
        "shots": ["Detect shots, classify visual features and save thumbnails?",
                  "カット検出・特徴分類を行い、サムネイルを保存しますか？",
                  "是否启用自动分镜、视觉特征索引并保留缩略图？"],
        "vision": ["Load the selected local visual model on authorized frames? (Strictly offline, no downloads)",
                   "許可区間のフレームに対して指定のローカル視覚モデルを読み込みますか？（オフライン実行・自動ダウンロードなし）",
                   "是否对授权区间的画面载入所选本地视觉模型？（仅离线运行，不联网下载）"],
        "limits": ["Any requirements? Check the settings. Type OK if they match, otherwise stop and change the flags.",
                   "ご要望はありますか？ 設定を確認し、合っていれば OK と入力してください。変更する場合は中止してください。",
                   "有无特别要求？请核对范围、类别、排除项和参数。符合要求请输入 OK，否则停止并修改选项。"]}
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
        shown = {n: str(v) for n, v in vars(a).items()
                 if v is not None and v is not False and n not in ('approved', 'approved_vision', 'ffmpeg')}
        print("settings", shown)
        if input(prompts['limits'][k] + " ").strip().lower() != "ok":
            return False
        a.requirements = a.requirements or "confirmed settings"
    # Separate explicit confirmation whenever a local visual model backend is enabled.
    if a.mode == "shots" and a.vision_backend != "none":
        if not a.approved_vision:
            if not sys.stdin.isatty():
                return False
            print("vision", {
                "backend": a.vision_backend,
                "model": a.vision_model.name if a.vision_model else None,
                "find": a.find,
                "exclude": a.exclude,
                "vision_labels": a.vision_labels,
                "exclude_range": a.exclude_range,
            })
            if input(prompts["vision"][k] + " [y/N] ").strip().lower() not in ("y", "yes", "是", "はい"):
                return False
            a.approved_vision = True
    return True


def validate(p, a):
    def between(x, low, high):
        return math.isfinite(x) and low <= x <= high

    if not between(a.start, 0, 1e8) or (a.end is not None and not (a.start < a.end <= 1e8)):
        p.error("Use 0 <= start < end (seconds)")
    if not between(a.sensitivity, 0, 1):
        p.error("Sensitivity must be in [0,1]")

    shot_only = (a.labels, a.review, a.min_shot, a.sample_fps, a.find, a.exclude,
                 a.exclude_range, a.motion, a.min_duration, a.max_duration,
                 a.min_confidence, a.verify_frames, a.vision_backend, a.vision_model,
                 a.vision_arch, a.vision_device, a.vision_labels)
    music_only = (a.focus, a.gap, a.timeline_fps, a.pacing, a.min_cut)

    if a.mode == 'music':
        if any(q is not None for q in shot_only) or a.include_review or a.approved_vision:
            p.error("Shot options cannot be used in music mode")
        a.focus = a.focus or "all"
        a.gap = 0.09 if a.gap is None else a.gap
        a.timeline_fps = 24 if a.timeline_fps is None else a.timeline_fps
        a.pacing = a.pacing or "balanced"
        if not between(a.gap, 0.03, 2) or not between(a.timeline_fps, 1, 240):
            p.error("Use 0.03..2 for gap and 1..240 for editing fps")
        if a.min_cut is not None and not between(a.min_cut, 0.05, 30):
            p.error("Use 0.05..30 for min-cut")
    else:
        if any(q is not None for q in music_only):
            p.error("Music options cannot be used in shots mode")
        a.sample_fps = 12 if a.sample_fps is None else a.sample_fps
        a.min_shot = 0.16 if a.min_shot is None else a.min_shot
        a.min_confidence = 0.55 if a.min_confidence is None else a.min_confidence
        a.verify_frames = 3 if a.verify_frames is None else a.verify_frames
        a.vision_backend = a.vision_backend or "none"
        a.vision_arch = a.vision_arch or "ViT-B-32"
        a.vision_device = a.vision_device or "cpu"
        for option in ('find', 'exclude', 'vision_labels'):
            if any(not value.strip() for value in (getattr(a, option) or [])):
                p.error('Empty search, exclusion or model label')
        a.find = [s.strip() for s in (a.find or []) if s and s.strip()]
        a.exclude = [s.strip() for s in (a.exclude or []) if s and s.strip()]
        a.vision_labels = [s.strip() for s in (a.vision_labels or []) if s and s.strip()]
        a.motion = list(dict.fromkeys(a.motion or []))
        if not between(a.sample_fps, 1, 60) or not between(a.min_shot, 0, 600):
            p.error("Use 1..60 for sample fps and 0..600 for min-shot")
        if not between(a.min_confidence, 0, 1):
            p.error("min-confidence must be in [0,1]")
        if not between(a.verify_frames, 1, 9):
            p.error("verify-frames must be in [1,9]")
        if a.min_duration is not None and not between(a.min_duration, 0, 1e6):
            p.error("min-duration must be in [0, 1e6]")
        if a.max_duration is not None and not between(a.max_duration, 0, 1e6):
            p.error("max-duration must be in [0, 1e6]")
        if (a.min_duration is not None and a.max_duration is not None
                and a.min_duration > a.max_duration):
            p.error("min-duration must be <= max-duration")
        parsed_ranges = []
        for spec in (a.exclude_range or []):
            try:
                parsed_ranges.append(parse_range_spec(spec))
            except ValueError as exc:
                p.error(str(exc))
        a.excluded_ranges = parsed_ranges


def ffmpeg_command(a):
    ff = a.ffmpeg or os.environ.get('FFMPEG_BINARY') or shutil.which('ffmpeg')
    if not ff:
        try:
            from imageio_ffmpeg import get_ffmpeg_exe
            ff = get_ffmpeg_exe()
        except (ImportError, RuntimeError):
            raise ValueError("FFmpeg missing. Supply --ffmpeg PATH or put ffmpeg on PATH.")
    if not a.source.is_file():
        raise ValueError("Select a local media file.")
    cmd = [ff, '-nostdin', '-hide_banner', '-v', 'error', '-xerror', '-protocol_whitelist', 'file,pipe',
           '-ss', str(a.start), '-i', str(a.source.resolve())]
    if a.end is not None:
        cmd.extend(['-t', str(a.end - a.start)])
    return cmd + ['-sn', '-dn', '-filter_threads', '2']


def csv_out(path, rows, fields):
    with path.open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            def clean(x):
                if x is None:
                    return ""
                if isinstance(x, list):
                    x = " | ".join(str(item) for item in x)
                if isinstance(x, str) and x.lstrip().startswith(('=', '+', '-', '@')):
                    return "'" + x
                return x
            w.writerow({k: clean(r.get(k)) for k in fields})


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure') and not stream.isatty():
            # A redirected Windows console may not support every character
            # in a Japanese or Chinese file name.
            stream.reconfigure(errors='backslashreplace')
    p = parser()
    a = p.parse_args()
    validate(p, a)
    try:
        try:
            enabled = consent(a)
        except (EOFError, KeyboardInterrupt):
            enabled = False
        if not enabled:
            print("Skipped. No media or model opened. Confirm module, preferences, and optional vision model first.", file=sys.stderr)
            return 3
        a.source = a.source.expanduser()
        a.out = a.out.expanduser()
        if a.labels is not None:
            a.labels = a.labels.expanduser()
        if a.review is not None:
            a.review = a.review.expanduser()
        if a.vision_model is not None:
            a.vision_model = a.vision_model.expanduser()
        if a.out.exists():
            raise ValueError("Output directory already exists. Choose a new path.")
        cmd = ffmpeg_command(a)
        if a.mode == 'music':
            from music import analyze
        else:
            from shots import analyze
        a.out.mkdir(parents=True, exist_ok=False)
        marker = a.out / 'INCOMPLETE'
        marker.write_text("Analysis not completed.", encoding='utf-8')
        data = analyze(a, cmd, csv_out)
        data.update(schema=1, version="1.6.0", mode=a.mode, start=a.start, lang=a.lang,
                    preferences=a.requirements, sensitivity=a.sensitivity)
        data["time_basis"] = "absolute_seconds_half_open"
        data["source_bytes"] = a.source.stat().st_size
        raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        (a.out / 'analysis.json').write_text(raw, encoding='utf8')
        page = Path(__file__).with_name('report.html').read_text(encoding='utf8')
        safe = (raw.replace('<', r'\u003c').replace('&', r'\u0026')
                   .replace('\u2028', r'\u2028').replace('\u2029', r'\u2029'))
        page = page.replace('__ANALYSIS_JSON__', safe)
        (a.out / 'report.html').write_text(page, encoding='utf8', newline='\n')
        marker.unlink()
        print(a.out / 'report.html')
        return 0
    except (ValueError, OSError, ImportError, subprocess.CalledProcessError) as exc:
        print('Analysis stopped:', exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
