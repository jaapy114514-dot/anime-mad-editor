"""Inspect selectable subtitle streams or make a separate A/V editing copy.

No OCR, image editing, scanning of adjacent files or network access.
"""
import argparse
from collections import Counter
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


MESSAGES = {
    "check": ("Inspect local stream headers only?", "この素材のトラック構成だけを確認しますか？", "只检查这份片源的音视频与字幕轨吗？"),
    "strip": ("Make a new MKV without ANY subtitle tracks, including forced subtitles? Keep the original.",
              "強制字幕を含むすべての字幕トラックを外して、編集用 MKV を別に作りますか？ 元ファイルは残ります。",
              "另存剪辑用 MKV，排除全部字幕轨，包括强制字幕，保留原件。确认吗？"),
    "skip": ("Skipped. No file opened.", "中止しました。素材は開いていません。", "已跳过，未读取素材。"),
    "tracks": ("Selectable subtitle tracks", "字幕トラック数", "独立字幕轨数"),
    "forced": ("Forced tracks", "強制字幕の数", "标为强制显示的字幕轨数"),
    "review": ("Check the picture with subtitles off. If text remains, ask for a clean source or confirm the intended look. Disable any external subtitle files separately.",
               "字幕をオフにして映像を確認してください。文字が残る場合は字幕なしの素材を依頼するか、演出として残すか確認します。外部字幕は別途オフにします。",
               "请关闭外挂和内封字幕，回看有对白的画面。若字仍在，优先请客户提供无字幕版，或确认是否有意保留这种风格。"),
    "none": ("No separate track to remove. No copy created.", "外せる字幕トラックがないため、コピーは作成していません。", "没有可排除的独立字幕轨，未创建副本。"),
    "done": ("A/V copy saved. Burned-in text is unchanged.", "編集用コピーを保存しました。焼き付け字幕は残ります。", "已保存音视频副本。压进画面的字仍会保留。")
}


def executable(explicit):
    path = explicit or os.environ.get("FFMPEG_BINARY") or shutil.which("ffmpeg")
    if not path:
        try:
            from imageio_ffmpeg import get_ffmpeg_exe
            path = get_ffmpeg_exe()
        except (ImportError, RuntimeError) as exc:
            raise ValueError("FFmpeg missing. Set --ffmpeg PATH.") from exc
    return path


def command(ff, path):
    return [ff, "-nostdin", "-nostats", "-hide_banner", "-n", "-xerror",
            "-protocol_whitelist", "file", "-i", str(path.resolve()),
            "-map", "0:V", "-map", "0:a?"]


def inspect(ff, source):
    # Zero-frame mapping works with a standalone FFmpeg binary. Count only
    # mapped streams, never metadata fields that happen to say "Subtitle".
    args = command(ff, source) + ["-map", "0:s?", "-c", "copy", "-t", "0",
                                  "-frames:v", "0", "-frames:a", "0", "-frames:s", "0",
                                  "-f", "null", "-"]
    run = subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if run.returncode:
        raise ValueError("Cannot inspect video. Check the source and FFmpeg support.")
    log = run.stderr.decode("utf8", "replace").replace("\r", "")
    # FFmpeg 7+/9+ prints "Stream mapping:" before "Output #0, null,", while
    # FFmpeg 6.x prints "Output #0, null," before "Stream mapping:".
    out_match = list(re.finditer(r"(?m)^Output #0, null,[^\n]*\n", log))
    map_match = list(re.finditer(r"(?m)^Stream mapping:\n", log))
    if not out_match or not map_match:
        raise ValueError("Unrecognized FFmpeg stream listing. Check the tracks manually.")
    out_start = out_match[-1].end()
    map_start = map_match[-1].end()
    out_end = map_match[-1].start() if map_match[-1].start() > out_start else len(log)
    map_end = out_match[-1].start() if out_match[-1].start() > map_start else len(log)
    output_block = log[out_start:out_end]
    # Stop output_block at any trailing non-indented section header (e.g. "[out#0/null ...]").
    trailer = re.search(r"(?m)^(?![ \t])", output_block)
    if trailer:
        output_block = output_block[:trailer.start()]
    mapping_block = log[map_start:map_end]
    map_trailer = re.search(r"(?m)^(?![ \t])", mapping_block)
    if map_trailer:
        mapping_block = mapping_block[:map_trailer.start()]
    ids = re.findall(r"(?m)^\s*Stream #0:\d+[^\n]*? -> #0:(\d+)", mapping_block)
    rows = re.findall(r"(?m)^[ \t]+Stream #0:(\d+)[^:\n]*: (Video|Audio|Subtitle): ([^\n]*)", output_block)
    if not ids or sorted(ids) != sorted(i for i, _, _ in rows):
        raise ValueError("Unrecognized FFmpeg stream listing. Check the tracks manually.")
    counts = Counter(kind for _, kind, _ in rows)
    if not counts["Video"]:
        raise ValueError("A movie with a video stream is required.")
    counts["Forced"] = sum(kind == "Subtitle" and "(forced)" in info for _, kind, info in rows)
    counts["SubtitleCodecs"] = tuple(info.split(",", 1)[0].split()[0]
                                      for _, kind, info in rows if kind == "Subtitle")
    return counts


def editing_copy(ff, src, dest, original):
    # The temporary file is private to this run. Publish only a verified copy
    # and never replace a file that already exists, even if it appeared mid-run.
    with TemporaryDirectory(prefix="mad-subs-", dir=dest.parent) as folder:
        tmp = Path(folder) / "edit.mkv"
        args = command(ff, src) + ["-loglevel", "error", "-map_chapters", "-1",
                                  "-sn", "-dn", "-c", "copy", str(tmp)]
        subprocess.run(args, check=True)
        result = inspect(ff, tmp)
        if result["Subtitle"] or any(result[k] != original[k] for k in ("Video", "Audio")):
            raise ValueError("Output stream check failed.")
        if os.name == "nt":
            tmp.rename(dest)  # On Windows rename fails if dest exists.
        else:
            os.link(tmp, dest)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("check", "strip"))
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path, help="New .mkv in an existing folder, strip mode only")
    p.add_argument("--lang", choices=("en", "ja", "zh"), default="en")
    p.add_argument("--ffmpeg")
    p.add_argument("--approved", choices=("check", "strip"), help="Only after the user chose this operation")
    a = p.parse_args()
    if (a.mode == "strip") != bool(a.out):
        p.error("Only strip requires --out NEW.mkv")
    lang = ("en", "ja", "zh").index(a.lang)

    def msg(key):
        return MESSAGES[key][lang]

    try:
        ok = a.approved == a.mode
        if a.approved is None and sys.stdin.isatty():
            print(a.source, "->", a.out or a.mode)
            ok = input(msg(a.mode) + " [y/N] ").strip().lower() in ("y", "yes", "是", "はい")
    except (EOFError, KeyboardInterrupt):
        ok = False
    if not ok:
        print(msg("skip"), file=sys.stderr)
        return 3
    try:
        src = a.source.expanduser()
        if a.out:
            dest = a.out.expanduser()
            if dest.suffix.lower() != ".mkv":
                raise ValueError("Choose a new .mkv file.")
            if dest.exists() or dest.is_symlink() or not dest.parent.is_dir():
                raise ValueError("Use a new output path in an existing directory.")
        if not src.is_file():
            raise ValueError("Select a local video file.")
        ff = executable(a.ffmpeg)
        tracks = inspect(ff, src)
        print(msg("tracks"), tracks["Subtitle"], "·", msg("forced"), tracks["Forced"])
        if tracks["SubtitleCodecs"]:
            print(" · ".join(f"S{i+1} {codec}" for i, codec in enumerate(tracks["SubtitleCodecs"])))
        print(msg("review"))
        if a.mode == "strip":
            if not tracks["Subtitle"]:
                print(msg("none"))
                return 0
            editing_copy(ff, src, dest, tracks)
            print(msg("done"), dest)
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print("Stopped.", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
