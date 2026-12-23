"""Standalone CLI for Anime MAD Editor v1.6.0 GPU-Accelerated Non-Blocking Kinetic Lyrics, Visual Design, Readability QC & Font License Audit."""
import argparse
import json
from pathlib import Path
import sys

import editor
import fonts_license
import local_readability
import lyrics_engine


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    p_f = sub.add_parser("check-fonts", help="Audit local fonts for commercial/open-source licenses and ZH/JA/EN coverage")
    p_f.add_argument("--font-dir", type=Path, action="append", help="Extra font directories to scan")
    p_f.add_argument("--out", type=Path, help="Optional JSON output path")

    p_l = sub.add_parser("design", help="Align lyrics, modulate by volume/drums, auto-layout, estimate contrast & export ASS/JSON")
    p_l.add_argument("--lyrics", type=Path, required=True, help="Input lyrics (.json, .lrc, .srt)")
    p_l.add_argument("--music-analysis", type=Path, required=True, help="Path to music analysis.json")
    p_l.add_argument("--audio", type=Path, help="Optional local audio for 10ms vocal RMS alignment")
    p_l.add_argument("--video", type=Path, help="Optional local video for subject auto-layout, palette & contrast QC")
    p_l.add_argument("--timeline", type=Path, help="Optional timeline JSON to map clip timestamps")
    p_l.add_argument("--out", type=Path, required=True, help="Output directory")
    p_l.add_argument("--width", type=int, default=1280)
    p_l.add_argument("--height", type=int, default=720)
    p_l.add_argument("--style", choices=("minimal_cinema", "kinetic_impact", "kinetic_design"), default="kinetic_design")
    p_l.add_argument("--reserve-bottom", action="store_true", help="Keep the lower subtitle band clear")
    p_l.add_argument("--occlusion", action="store_true", help="Enable offline foreground subject occlusion checks")
    p_l.add_argument("--local-contrast-review", action="store_true",
                     help="Export opt-in per-glyph/region local readability diagnostic (local_contrast_review.json/.csv; report-only)")
    p_l.add_argument("--local-contrast-full-scan", action="store_true",
                     help="Automatically enables --local-contrast-review and scans every output frame per cue up to --local-contrast-max-frames (gaps beyond budget reported explicitly)")
    p_l.add_argument("--local-contrast-max-frames", type=int, default=local_readability.DEFAULT_MAX_FRAMES_PER_CUE,
                     help=f"Per-cue frame budget for local readability review (default {local_readability.DEFAULT_MAX_FRAMES_PER_CUE}; exceeded frames logged in uncovered_frame_gaps)")
    p_l.add_argument("--lang", choices=("en", "ja", "zh"), default="zh")
    p_l.add_argument("--ffmpeg", help="Explicit FFmpeg path")
    p_l.add_argument("--approved", choices=("lyrics",), help="Required when reading media files (--audio/--video)")
    return p


def main() -> int:
    p = parser()
    a = p.parse_args()

    if a.cmd == "check-fonts":
        audit = fonts_license.discover_and_audit_fonts(extra_dirs=a.font_dir)
        if a.out:
            a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
        summary = {
            "scanned_count": audit["scanned_count"],
            "open_license_metadata_matches": len(audit["open_commercial_fonts"]),
            "open_commercial_count": len(audit["open_commercial_fonts"]),  # legacy metadata count
            "evidence_only": True,
            "selected": {
                k: ({"family": v["family"], "license": v["license_detected"], "tier": v["license_tier"], "coverage": v["coverage"]} if v else None)
                for k, v in audit["selected"].items()
            },
            "warnings": audit["warnings"],
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if (a.audio or a.video) and a.approved != "lyrics":
        print("Skipped. Pass --approved lyrics to inspect local audio/video frames.", file=sys.stderr)
        return 3

    try:
        ff = editor.find_ffmpeg(a.ffmpeg) if (a.audio or a.video) else None
        music_data = json.loads(a.music_analysis.read_text(encoding="utf-8"))
        tl = json.loads(a.timeline.read_text(encoding="utf-8")) if a.timeline else None
        rev_on, rev_full, rev_cap = local_readability.resolve_review_flags(
            a.local_contrast_review, a.local_contrast_full_scan, a.local_contrast_max_frames,
        )
        res = lyrics_engine.build_kinetic_lyrics_package(
            lyrics_path=a.lyrics,
            music_data=music_data,
            audio_path=a.audio,
            video_path=a.video,
            timeline=tl,
            out_dir=a.out.expanduser(),
            ffmpeg=ff,
            width=a.width,
            height=a.height,
            style_preset=a.style,
            enable_occlusion=bool(a.occlusion),
            lang=a.lang, reserve_bottom=a.reserve_bottom,
            local_contrast_review=rev_on,
            local_contrast_full_scan=rev_full,
            local_contrast_max_frames=rev_cap,
        )
        out_payload = {"ass_path": res["ass_path"], "qc_summary": res["qc_summary"]}
        if "local_contrast_review" in res:
            out_payload["local_contrast_review"] = {
                "json_path": res["local_contrast_review"]["json_path"],
                "csv_path": res["local_contrast_review"]["csv_path"],
                "summary": res["local_contrast_review"]["report"]["summary"],
            }
        print(json.dumps(out_payload, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print("Lyrics design stopped:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
