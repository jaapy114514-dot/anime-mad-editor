"""Export editable NLE project exchange files with zero third-party dependencies:
  - OpenTimelineIO JSON (.otio, schema Timeline.1)
  - Final Cut Pro 7 / Premiere Pro / DaVinci Resolve XML (.xml, xmeml v4)
  - CMX 3600 EDL (.edl, SMPTE HH:MM:SS:FF)
  - Human-readable CSV shotlist (.csv, formula-injection safe)
"""
import csv
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from xml.dom import minidom


def smpte_tc(frames: int, fps: float) -> str:
    """Convert integer frame offset to SMPTE HH:MM:SS:FF timecode."""
    tb = max(1, int(round(fps)))
    f = max(0, int(frames))
    ff = f % tb
    tot_s = f // tb
    ss = tot_s % 60
    tot_m = tot_s // 60
    mm = tot_m % 60
    hh = tot_m // 60
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def _rational_time(value: float, rate: float) -> dict:
    return {"OTIO_SCHEMA": "RationalTime.1", "rate": float(rate), "value": round(float(value), 4)}


def _time_range(start_val: float, dur_val: float, rate: float) -> dict:
    return {
        "OTIO_SCHEMA": "TimeRange.1",
        "start_time": _rational_time(start_val, rate),
        "duration": _rational_time(dur_val, rate),
    }


def _file_uri(path_str: str | None) -> str:
    if not path_str:
        return ""
    try:
        return Path(path_str).resolve().as_uri()
    except OSError:
        return str(path_str)


def _event_uri(event, original):
    if event.get("mode") != "stem":
        return original
    uri = event.get("media_uri","")
    if not uri.startswith("file:///"):
        raise ValueError("Missing local stem reference. Use the rendered rehearsal timeline")
    return uri


def _lanes(timeline):
    """Partition overlapping split edits so clip start times survive sequential OTIO tracks."""
    lanes = []
    for event in sorted(timeline.get("audio_events", []), key=lambda e: e["start"]):
        for lane in lanes:
            if lane[-1]["start"] + lane[-1]["frames"] <= event["start"]:
                lane.append(event)
                break
        else:
            lanes.append([event])
    return lanes


def _timed_track(name, kind, entries, fps, uri):
    items = []
    cursor = 0
    for start, frames, source, label, data in entries:
        if start > cursor:
            items.append({"OTIO_SCHEMA":"Gap.1", "source_range":_time_range(0,start-cursor,fps)})
        items.append({"OTIO_SCHEMA":"Clip.1", "name":label,
                      "source_range":_time_range(round(source*fps),frames,fps),
                      "media_reference":{"OTIO_SCHEMA":"ExternalReference.1","target_url":uri},
                      "metadata":{"anime_mad_editor":data}})
        cursor = start + frames
    return {"OTIO_SCHEMA":"Track.1","name":name,"kind":kind,"children":items}



def export_otio(timeline: dict, out_path: Path, video_source: str = "", audio_source: str = "",
                subtitle_ass: str = "") -> Path:
    """Export an OpenTimelineIO (.otio) compliant timeline JSON editable in Resolve, Kdenlive, and OTIO tools."""
    fps = float(timeline["fps"])
    v_items = []
    overlays = {}
    v_uri = _file_uri(video_source)
    a_uri = _file_uri(audio_source)

    for c in timeline["clips"]:
        tr = c.get("render_transition") or c.get("transition_in") or {}
        if tr.get("type") not in (None, "hard_cut") and int(tr.get("frames", 0)) > 0 and v_items:
            tf = int(tr["frames"])
            half_in = tf // 2
            half_out = tf - half_in
            v_items.append({
                "OTIO_SCHEMA": "Transition.1",
                "name": f"{tr['type']}:{tr.get('direction', 'none')}",
                "transition_type": "SMPTE_Dissolve" if "dissolve" in tr["type"] else "Custom_Transition",
                "in_offset": _rational_time(half_in, fps),
                "out_offset": _rational_time(half_out, fps),
                "metadata": {"anime_mad_editor": tr},
            })

        effects = []
        rmp = c.get("speed_ramp") or {}
        used = c["source_indices"][-1] + 1 if c.get("source_indices") else c["take_frames"]
        if used != c["frames"] or rmp.get("mode") not in (None, "constant_1x"):
            avg_scale = round(float(used) / max(1, int(c["frames"])), 6)
            effects.append({
                "OTIO_SCHEMA": "LinearTimeWarp.1",
                "name": f"SpeedRamp:{rmp['mode']}",
                "effect_name": "LinearTimeWarp",
                "time_scalar": avg_scale,
                "metadata": {"anime_mad_editor": rmp},
            })

        src_start_f = int(round(float(c["src_start"]) * fps))
        clip_node = {
            "OTIO_SCHEMA": "Clip.1",
            "name": f"{c['clip_id']} (shot #{c['shot']})",
            "source_range": _time_range(src_start_f, int(c["frames"]), fps),
            "media_reference": {
                "OTIO_SCHEMA": "ExternalReference.1",
                "target_url": v_uri,
                "name": Path(video_source).name if video_source else "source_video",
            },
            "effects": effects,
            "markers": [{
                "OTIO_SCHEMA": "Marker.2",
                "name": (
                    f"{c.get('narrative_act', 'sho').upper()} | {c.get('lighting_mood', 'neutral_balanced')} | "
                    f"{c.get('beat_reason', '')} ({c.get('beat_strength', 0)})"
                    + (f" | {c['audio_bridge']['type'].upper()}({c['audio_bridge']['offset_s']:+.2f}s)"
                       if (c.get('audio_bridge') or {}).get('type') in ('j_cut', 'l_cut') else "")
                ),
                "color": "CYAN" if c.get("revised") else ("ORANGE" if (c.get("audio_bridge") or {}).get("type") in ("j_cut", "l_cut") else "GREEN"),
                "marked_range": _time_range(src_start_f, 1, fps),
            }],
            "metadata": {
                "anime_mad_editor": {
                    "shot": c["shot"],
                    "take_frames": c["take_frames"],
                    "source_indices": c.get("source_indices", []),
                    "lighting_applied": c.get("lighting_applied", False),
                    "composite": c.get("composite"),
                    "narrative_act": c.get("narrative_act", "sho"),
                    "lighting_mood": c.get("lighting_mood", "neutral_balanced"),
                    "focus_xy": c.get("focus_xy", [0.5, 0.48]),
                    "audio_bridge": c.get("audio_bridge", {"type": "none", "offset_s": 0.0}),
                    "lighting_fx": c.get("lighting_fx", {}),
                    "revised": bool(c.get("revised", False)),
                }
            },
        }
        v_items.append(clip_node)

        # Populate V2 track for multi-source split-screens / masks so NLE editors can tweak layers!
        for layer, ex in enumerate(c.get("composite_sources") or [], 2):
            overlays.setdefault(layer, []).append((
                c["out_frame_start"], c["frames"], ex["src_start"], f"{c['clip_id']}-V{layer}",
                {"composite":c.get("composite"), "source":ex}))

    tracks = [
        {"OTIO_SCHEMA": "Track.1", "name": "V1 Primary", "kind": "Video", "children": v_items},
    ]
    for layer, entries in overlays.items():
        tracks.append(_timed_track(f"V{layer} Split-Mask Overlay", "Video", entries, fps, v_uri))

    a_start_f = int(round(float(timeline["window_start"]) * fps))
    tracks.append({
        "OTIO_SCHEMA": "Track.1",
        "name": "A1 Music",
        "kind": "Audio",
        "children": [{
            "OTIO_SCHEMA": "Clip.1",
            "name": Path(audio_source).name if audio_source else "music_track",
            "source_range": _time_range(a_start_f, int(timeline["total_frames"]), fps),
            "media_reference": {
                "OTIO_SCHEMA": "ExternalReference.1",
                "target_url": a_uri,
                "name": Path(audio_source).name if audio_source else "music_track",
            },
        }],
    })
    for lane, events in enumerate(_lanes(timeline), 2):
        entries = [(e["start"], e["frames"], e["source"], e["kind"], e) for e in events]
        track = _timed_track(f"A{lane} Original sound", "Audio", entries, fps, v_uri)
        for event,child in zip(events,(k for k in track["children"] if k.get("OTIO_SCHEMA")=="Clip.1")):
            if event.get("mode") == "stem":
                track["name"] = f"A{lane} Rehearsal sound"
                child["media_reference"]["target_url"] = _event_uri(event,v_uri)
        tracks.append(track)

    doc = {
        "OTIO_SCHEMA": "Timeline.1",
        "name": f"AnimeMADEditor_{timeline['plan_id']}",
        "global_start_time": _rational_time(0, fps),
        "metadata": {
            "anime_mad_editor": {
                "version": timeline.get("version", "1.6.0"),
                "plan_id": timeline["plan_id"],
                "story_plan": timeline.get("story_plan"),
                "rhythm_plan": timeline.get("rhythm_plan"),
                "subtitle_plan": timeline.get("subtitle_plan"),
                "subtitle_ass": Path(subtitle_ass).name if subtitle_ass else "",
                "dedup_verified": timeline.get("dedup_verified", True),
            }
        },
        "tracks": {
            "OTIO_SCHEMA": "Stack.1",
            "name": "tracks",
            "children": tracks,
        },
    }
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def export_fcp7_xml(timeline: dict, out_path: Path, video_source: str = "", audio_source: str = "",
                    width: int = 1920, height: int = 1080) -> Path:
    """Export Final Cut Pro 7 XML (xmeml v4) directly importable into Premiere Pro & DaVinci Resolve."""
    fps = float(timeline["fps"])
    tb = max(1, int(round(fps)))
    ntsc = "TRUE" if tb in (24,30,60,120) and abs(fps - tb*1000/1001) < .005 else "FALSE"
    total_f = int(timeline["total_frames"])

    root = ET.Element("xmeml", version="4")
    seq = ET.SubElement(root, "sequence", id=f"seq-{timeline['plan_id']}")
    ET.SubElement(seq, "name").text = f"AnimeMADEditor_{timeline['plan_id']}"
    ET.SubElement(seq, "duration").text = str(total_f)

    rate = ET.SubElement(seq, "rate")
    ET.SubElement(rate, "timebase").text = str(tb)
    ET.SubElement(rate, "ntsc").text = ntsc

    media = ET.SubElement(seq, "media")
    video = ET.SubElement(media, "video")
    vfmt = ET.SubElement(video, "format")
    sc = ET.SubElement(vfmt, "samplecharacteristics")
    ET.SubElement(sc, "width").text = str(width)
    ET.SubElement(sc, "height").text = str(height)
    sc_rate = ET.SubElement(sc, "rate")
    ET.SubElement(sc_rate, "timebase").text = str(tb)
    ET.SubElement(sc_rate, "ntsc").text = ntsc

    v_track1 = ET.SubElement(video, "track")
    extra_tracks = {}
    v_uri = _file_uri(video_source)
    v_name = Path(video_source).name if video_source else "source_video.mkv"

    for idx, c in enumerate(timeline["clips"], 1):
        f0 = int(c["out_frame_start"])
        f1 = int(c["out_frame_end"])
        in_f = int(round(float(c["src_start"]) * fps))
        out_f = in_f + int(c["take_frames"])

        ci = ET.SubElement(v_track1, "clipitem", id=f"v1-clip-{idx}")
        ET.SubElement(ci, "name").text = f"{c['clip_id']}_shot{c['shot']}"
        ET.SubElement(ci, "duration").text = str(int(c["frames"]))
        cr = ET.SubElement(ci, "rate")
        ET.SubElement(cr, "timebase").text = str(tb)
        ET.SubElement(cr, "ntsc").text = ntsc
        ET.SubElement(ci, "start").text = str(f0)
        ET.SubElement(ci, "end").text = str(f1)
        ET.SubElement(ci, "in").text = str(in_f)
        ET.SubElement(ci, "out").text = str(out_f)

        fl = ET.SubElement(ci, "file", id="file-video-1")
        if idx == 1:
            ET.SubElement(fl, "name").text = v_name
            ET.SubElement(fl, "pathurl").text = v_uri

        # Marker with narrative act, lighting mood, audio bridge (J/L-cut), speed-ramp & transition metadata
        mk = ET.SubElement(ci, "marker")
        ab = c.get("audio_bridge") or {}
        ET.SubElement(mk, "name").text = f"{c.get('narrative_act', 'sho').upper()} | {c['speed_ramp']['mode']} | {c['composite']['type']}"
        ET.SubElement(mk, "comment").text = (
            f"beat={c.get('beat_reason')} trans={c['transition_in']['type']} "
            f"mood={c.get('lighting_mood', 'neutral_balanced')} bridge={ab.get('type', 'none')}({ab.get('offset_s', 0.0):+.2f}s)"
        )
        ET.SubElement(mk, "in").text = str(in_f)
        ET.SubElement(mk, "out").text = "-1"

        for level, ex in enumerate(c.get("composite_sources") or [], 2):
            if level not in extra_tracks:
                extra_tracks[level] = ET.SubElement(video, "track")
            ex_in = round(ex["src_start"] * fps)
            ci2 = ET.SubElement(extra_tracks[level], "clipitem", id=f"v{level}-clip-{idx}")
            for key, value in dict(name=f"{c['clip_id']}_L{level}", duration=c["frames"],
                                   start=f0, end=f1, **{"in": ex_in, "out":ex_in+ex["take_frames"]}).items():
                ET.SubElement(ci2, key).text = str(value)
            ET.SubElement(ci2, "file", id="file-video-1")

    audio = ET.SubElement(media, "audio")
    a_track = ET.SubElement(audio, "track")
    aci = ET.SubElement(a_track, "clipitem", id="a1-music-1")
    ET.SubElement(aci, "name").text = Path(audio_source).name if audio_source else "music.wav"
    ET.SubElement(aci, "duration").text = str(total_f)
    ET.SubElement(aci, "start").text = "0"
    ET.SubElement(aci, "end").text = str(total_f)
    a_in = int(round(float(timeline["window_start"]) * fps))
    ET.SubElement(aci, "in").text = str(a_in)
    ET.SubElement(aci, "out").text = str(a_in + total_f)
    afl = ET.SubElement(aci, "file", id="file-audio-1")
    ET.SubElement(afl, "name").text = Path(audio_source).name if audio_source else "music.wav"
    ET.SubElement(afl, "pathurl").text = _file_uri(audio_source)
    for lane, events in enumerate(_lanes(timeline), 2):
        track = ET.SubElement(audio, "track")
        for i, e in enumerate(events):
            ci = ET.SubElement(track, "clipitem", id=f"a{lane}-bridge-{i}")
            src = round(e["source"]*fps)
            for key, val in (("name",e["kind"]), ("duration",e["frames"]), ("start",e["start"]),
                             ("end",e["start"]+e["frames"]), ("in",src), ("out",src+e["frames"])):
                ET.SubElement(ci,key).text = str(val)
            if e.get("mode") == "stem":
                ref = ET.SubElement(ci,"file",id=f"stem-{lane}-{i}")
                ET.SubElement(ref,"name").text = str(e["stem"])
                ET.SubElement(ref,"pathurl").text = _event_uri(e,v_uri)
            else:
                ET.SubElement(ci,"file",id="file-video-1")
            source = ET.SubElement(ci, "sourcetrack")
            ET.SubElement(source, "mediatype").text = "audio"
            ET.SubElement(source, "trackindex").text = "1"

    pretty = minidom.parseString(ET.tostring(root, encoding="utf-8")).toprettyxml(indent="  ", encoding="utf-8")
    out_path.write_bytes(pretty)
    return out_path


def export_edl(timeline: dict, out_path: Path, video_source: str = "") -> Path:
    """Export universal CMX 3600 EDL with SMPTE timecodes, transitions, and clip notes."""
    fps = float(timeline["fps"])
    reel = "AX"
    src_name = Path(video_source).name if video_source else "SOURCE"
    lines = [
        f"TITLE: AnimeMADEditor_{timeline['plan_id']}",
        "FCM: NON-DROP FRAME",
        "",
    ]
    for idx, c in enumerate(timeline["clips"], 1):
        src_in_f = int(round(float(c["src_start"]) * fps))
        src_out_f = src_in_f + int(c["take_frames"])
        rec_in_f = int(c["out_frame_start"])
        rec_out_f = int(c["out_frame_end"])
        tr = c.get("render_transition") or c.get("transition_in") or {}
        edit_code = "C       "  # No invented handles for custom composites.
        lines.append(
            f"{idx:03d}  {reel:<8} V     {edit_code} "
            f"{smpte_tc(src_in_f, fps)} {smpte_tc(src_out_f, fps)} "
            f"{smpte_tc(rec_in_f, fps)} {smpte_tc(rec_out_f, fps)}"
        )
        lines.append(f"* FROM CLIP NAME: {src_name} | {c['clip_id']} SHOT#{c['shot']}")
        if tr.get("type") not in (None, "hard_cut"):
            lines.append(f"* TRANSITION: {tr['type']} {tr.get('frames',0)} frames")
        rmp = c.get("speed_ramp") or {}
        cmp_d = c.get("composite") or {}
        ab = c.get("audio_bridge") or {}
        if rmp.get("mode") != "constant_1x" or cmp_d.get("type") != "single" or ab.get("type") in ("j_cut", "l_cut"):
            lines.append(
                f"* EFFECT: act={c.get('narrative_act', 'sho')} mood={c.get('lighting_mood', 'neutral_balanced')} "
                f"ramp={rmp.get('mode')}({rmp.get('peak')}x) composite={cmp_d.get('type')} bridge={ab.get('type', 'none')}"
            )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def export_timeline_csv(timeline: dict, out_path: Path) -> Path:
    """Export spreadsheet-safe UTF-8-SIG timeline shotlist CSV."""
    fields = [
        "index", "clip_id", "shot", "narrative_act", "lighting_mood", "audio_bridge",
        "out_start", "out_end", "frames",
        "src_start", "src_end", "take_frames", "speed_ramp", "speed_peak",
        "composite", "transition_in", "transition_frames", "beat_reason", "beat_strength", "revised",
    ]
    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for c in timeline["clips"]:
            ab = c.get("audio_bridge") or {}
            row = {
                "index": c["index"],
                "clip_id": c["clip_id"],
                "shot": c["shot"],
                "narrative_act": c.get("narrative_act", "sho"),
                "lighting_mood": c.get("lighting_mood", "neutral_balanced"),
                "audio_bridge": ab.get("type", "none"),
                "out_start": c["out_start"],
                "out_end": c["out_end"],
                "frames": c["frames"],
                "src_start": c["src_start"],
                "src_end": c["src_end"],
                "take_frames": c["take_frames"],
                "speed_ramp": c["speed_ramp"]["mode"],
                "speed_peak": c["speed_ramp"]["peak"],
                "composite": c["composite"]["type"],
                "transition_in": c["transition_in"]["type"],
                "transition_frames": c["transition_in"]["frames"],
                "beat_reason": c.get("beat_reason", ""),
                "beat_strength": c.get("beat_strength", 0.0),
                "revised": bool(c.get("revised", False)),
            }
            for k, v in list(row.items()):
                if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")):
                    row[k] = "'" + v
            w.writerow(row)
    return out_path


def export_all_exchange(timeline: dict, out_dir: Path, video_source: str = "", audio_source: str = "",
                        subtitle_ass: str = "", width: int = 1920, height: int = 1080) -> dict[str, Path]:
    """Write .otio, .xml, .edl, and .csv into `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    subtitle_ass = subtitle_ass or timeline.get("subtitle_ass", "")
    stem = f"timeline-{timeline['plan_id']}"
    if Path(stem).name != stem:
        raise ValueError("Invalid plan name")
    sidecar = out_dir / f"{stem}.recipe.json"
    recipe = {"schema": 1, "fps": timeline["fps"], "window_start":timeline["window_start"],
              "total_frames":timeline["total_frames"], "clips": timeline["clips"],
              "audio_events": timeline.get("audio_events", []),
              "subtitle_overrides":timeline.get("subtitle_overrides", []),
              "subtitle_ass":Path(subtitle_ass).name if subtitle_ass else "",
              "sampling_revisions":sorted({int(c["sampling_revision"]) for c in timeline["clips"] if c.get("sampling_revision")}),
              "frame_basis":"source_indices from src_start after CFR conversion and edge cleanup (skipped for protected clips)",
              "layer_frame_basis":"layer_source_indices parallels composite_sources; all indices are pre-transition"}
    sidecar.write_text(json.dumps(recipe, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")
    return {
        "recipe": sidecar,
        "otio": export_otio(timeline, out_dir / f"{stem}.otio", video_source, audio_source, subtitle_ass),
        "xml": export_fcp7_xml(timeline, out_dir / f"{stem}.xml", video_source, audio_source, width, height),
        "edl": export_edl(timeline, out_dir / f"{stem}.edl", video_source),
        "csv": export_timeline_csv(timeline, out_dir / f"{stem}.csv"),
    }
