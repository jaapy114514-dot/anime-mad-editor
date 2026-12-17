"""Frame-addressed local split edits. No original sound is opened without opt-in."""
from pathlib import Path


def bridge_events(timeline, mode):
    """Use only selected source spans. An editorial offset can shift lip sync."""
    if mode == "off":
        return []
    if mode not in {"mix", "center"}:
        raise ValueError("Choose off, mix or center")
    fps = float(timeline["fps"])
    clips = timeline["clips"]
    events = []
    for prev, cur in zip(clips, clips[1:]):
        marker = cur.get("audio_bridge") or {}
        kind = marker.get("type")
        if kind not in {"j_cut", "l_cut"}:
            continue
        lead = kind == "j_cut"
        owner, other = (cur, prev) if lead else (prev, cur)
        cut = int(cur["out_frame_start"])
        length = min(round(1.65 * fps), owner["frames"], owner["take_frames"])
        over = min(round(abs(marker["offset_s"]) * fps), length // 2, other["frames"])
        if over < 1 or length / fps < .16:
            continue
        start = cut - over if lead else cut + over - length
        source = owner["src_start"] if lead else max(owner["src_start"], owner["src_end"] - length/fps)
        events.append(dict(kind=kind, mode=mode, clip_id=owner["clip_id"], cut=cut,
                           start=start, frames=length, source=round(source, 6)))
    return events


def mix_args(video: Path, events, fps, duration, manual_spans=()):
    """Create a 48 kHz stereo bus with eased ducking, equal-time ramps and delay compensation."""
    extra, graph = [], []
    spans = list(manual_spans)
    for i, e in enumerate(events, 2):
        t, d = e["start"]/fps, e["frames"]/fps
        extra.extend(["-protocol_whitelist", "file,pipe", "-ss", f"{e['source']:.7f}",
                      "-t", f"{d:.7f}", "-i", str(video.resolve())])
        channel = "pan=stereo|c0=FC|c1=FC," if e["mode"] == "center" else ""
        graph.append(f"[{i}:a:0]asetpts=PTS-STARTPTS,{channel}aresample=48000,"
                     "aformat=channel_layouts=stereo,volume=0.8,"
                     f"afade=t=in:d=0.05,afade=t=out:st={max(0,d-.1):.7f}:d=0.10,"
                     f"adelay={round(t*48000)}S:all=1[s{i}]")
        spans.append((t, t+d))
    # Merge overlapping holds so back-to-back events do not pump the music.
    merged = []
    for lo, hi in sorted(spans):
        if merged and lo <= merged[-1][1] + .22:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    fades = [f"clip((t-({lo-.12:.6f}))/.12,0,1)*clip(({hi+.18:.6f}-t)/.18,0,1)"
             for lo, hi in merged]
    duck = ("volume='1-0.60*clip(" + "+".join(fades) + ",0,1)':eval=frame,") if fades else ""
    graph.append("[1:a:0]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
                 + duck + f"apad,atrim=duration={duration:.7f}[bg]")
    buses = "[bg]" + "".join(f"[s{i+2}]" for i in range(len(events)))
    combine = f"amix=inputs={len(events)+1}:duration=first:normalize=0," if events else ""
    fade = min(duration/3, .35)
    graph.append(buses + combine + f"afade=t=in:d={min(.12,fade):.7f},"
                 f"afade=t=out:st={duration-fade:.7f}:d={fade:.7f},"
                 "volume=0.68,alimiter=limit=0.70:attack=3:release=40:level=disabled:latency=1[master]")
    return extra + ["-filter_complex", ";".join(graph), "-map", "0:v:0", "-map", "[master]"]
