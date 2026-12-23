"""Apply explicit output-frame edits to an independent timeline. No inferred drum hits."""
import copy
import math
import effects
from director_craft import _protected, _digest

MODES = {"drum_hard_cut", "action_sync", "velocity_edit", "emotional_montage",
         "dreamlike_montage", "kinetic_typography", "match_cut", "negative_space"}


def _index(x):
    if type(x) is not int or x < 0:
        raise ValueError("Expected a nonnegative integer frame")
    return x


def _validate(tl):
    fps = float(tl["fps"])
    if not 0 < fps <= 240 or not math.isfinite(float(tl["window_start"])):
        raise ValueError("Invalid timebase")
    cursor = 0
    for c in tl["clips"]:
        if _index(c["out_frame_start"]) != cursor or _index(c["frames"]) == 0:
            raise ValueError("Noncontiguous edit")
        cursor += c["frames"]
        if _index(c["out_frame_end"]) != cursor or not 0 <= c["src_start"] < c["src_end"] < math.inf:
            raise ValueError("Bad source or output range")
    if not cursor or cursor != _index(tl["total_frames"]):
        raise ValueError("Bad total length")
    return fps


def apply_segments(timeline, instructions):
    """Retarget boundaries simultaneously. Each segment commits in full or is rejected.

    Frame numbers are zero-based in the rendered window. An edit names the original
    right-hand cut explicitly. Source handles in seconds must be verified by the caller.
    """
    fps = _validate(timeline)
    if instructions.get("timeline_sha256", _digest(timeline)) != _digest(timeline):
        raise ValueError("This decision sheet belongs to a different timeline")
    clip_ids = [str(item["clip_id"]) for item in timeline["clips"]]
    if len(set(clip_ids)) != len(clip_ids):
        raise ValueError("Duplicate clip identifiers")
    result = copy.deepcopy(timeline)
    log, rejected = [], []
    specs = instructions.get("segments", [])
    total = timeline["total_frames"]
    last = 0
    if not isinstance(specs, list):
        raise ValueError("Segments must be a list")
    for seg in specs:
        lo, hi = _index(seg["first"]), _index(seg["end"])
        if not last <= lo < hi <= total or seg["mode"] not in MODES:
            raise ValueError("Expected ordered, disjoint, half-open segments and a supported mode")
        last = hi
        if seg["mode"] != "drum_hard_cut" and seg.get("cuts"):
            raise ValueError("Cut targets require drum_hard_cut")
    for n, seg in enumerate(specs):
        if seg["mode"] != "drum_hard_cut":
            log.append(dict(segment=n, mode=seg["mode"], status="preserve_picture", cuts=[]))
            continue
        trial = copy.deepcopy(result)
        try:
            changes = _edit(trial, seg, instructions.get("source_bounds", {}), fps)
            _validate(trial)
        except ValueError as exc:
            rejected.append({"segment": n, "reason": str(exc)})
            continue
        log.append(dict(segment=n, mode=seg["mode"], status="preview", cuts=changes))
        result = trial
    return dict(timeline=result, segments=log, conflicts=rejected, input_sha256=_digest(timeline),
                output_sha256=_digest(result), total_frames=total, audio_window_unchanged=True)


def _edit(tl, seg, bounds, fps):
    lo, hi = seg["first"], seg["end"]
    if _protected(tl) or _protected(seg):
        raise ValueError("protected_segment")
    clips = tl["clips"]
    edges = [c["out_frame_start"] for c in clips] + [tl["total_frames"]]
    proposed = edges.copy()
    targets = {}
    if not seg.get("cuts"):
        raise ValueError("missing_explicit_targets")
    for edit in seg["cuts"]:
        old, target = _index(edit["from"]), _index(edit["to"])
        if not lo <= old < hi or not lo <= target < hi or old not in edges[1:-1]:
            raise ValueError("unaligned_or_outside_segment")
        i = edges.index(old)
        if i in targets or abs(old-target) > _index(edit.get("max_shift", seg.get("max_shift", 6))):
            raise ValueError("duplicate_or_excessive_shift")
        if any(_protected(obj) for obj in (edit, clips[i].get("transition_in") or {},
                clips[i].get("render_transition") or {})):
            raise ValueError("protected_transition")
        targets[i] = edit
        proposed[i] = target
    if any(e <= b for b, e in zip(proposed, proposed[1:])):
        raise ValueError("collapsed_or_crossed_cuts")
    changed = set()
    for i, clip in enumerate(clips):
        if i not in targets and i+1 not in targets:
            continue
        if (_protected(clip) or clip.get("exclude_ranges") or clip.get("audio_locked")
                or clip.get("speed_ramp", {}).get("locked")):
            raise ValueError("protected_clip")
        start, end = proposed[i:i+2]
        if start == edges[i] and end == edges[i+1]:
            continue
        if (i+1 < len(clips) and (clips[i+1].get("audio_bridge") or {}).get("type","none") != "none"):
            raise ValueError("adjacent_audio_bridge")
        if ((clip.get("audio_bridge") or {}).get("type", "none") != "none"
                or (clip.get("composite") or {}).get("type", "single") != "single"
                or clip.get("composite_sources") or tl.get("audio_events") or tl.get("exclude_ranges")):
            raise ValueError("layered_or_audio_linked_edit_needs_review")
        size = end - start
        if size < max(1, _index(seg.get("min_clip_frames", 2))):
            raise ValueError("clip_too_short")
        if edges[i] < lo or edges[i+1] > hi:
            raise ValueError("clip_crosses_segment")
        ramp = clip.get("speed_ramp") or {}
        mode = ramp.get("mode","constant_1x")
        peak = float(ramp.get("peak",1))
        if mode not in ("constant_1x","fast_in","fast_out","impact_breath") or not 1 <= peak <= 8:
            raise ValueError("unsupported_ramp")
        take = size + math.ceil(effects.ramp_budget(size,mode,peak))
        origin, stop = float(clip["src_start"]), float(clip["src_end"])
        # Keep the handle opposite a changed edge fixed. For internal slides
        # the source timing remains aligned to the unchanged music.
        source = origin if start == edges[i] else (
            stop-take/fps if end == edges[i+1] else origin+(start-edges[i])/fps)
        finish = source + take/fps
        begin, limit = bounds.get(str(clip["clip_id"]), (origin,stop))
        if not (0 <= begin <= origin < stop <= limit < math.inf
                and source >= begin-1e-6 and finish <= limit+1e-6):
            raise ValueError("insufficient_verified_handles:" + str(clip["clip_id"]))
        if not math.isfinite(finish) or source < -1.e-6:
            raise ValueError("bad_source_span")
        clip.update(out_frame_start=start, out_frame_end=end, frames=size, take_frames=take,
                    src_start=max(0.,source), src_end=finish, source_shortfall=0,
                    out_start=tl["window_start"]+start/fps, out_end=tl["window_start"]+end/fps)
        if "duration" in clip:
            clip["duration"] = size/fps
        for key in ("frame_indices", "source_indices", "layer_source_indices", "render_transition", "motion_probe", "review_keep"):
            clip.pop(key, None)
        changed.add(i)
    for i, edit in targets.items():
        clip = clips[i]
        clip.pop("render_transition", None)
        clip.pop("motion_probe", None)
        clip.update(transition_in=dict(type="hard_cut",frames=0,direction="none"),
                    drum_cut_protected=True,beat_reason="explicit_drum", drum_target_frame=proposed[i])
    for i in changed:
        c = clips[i]
        for j, other in enumerate(clips):
            if i == j:
                continue
            for layer in [other, *(other.get("composite_sources") or [])]:
                if c.get("source_id","primary") == layer.get("source_id","primary") and (
                        min(c["src_end"],layer["src_end"])-max(c["src_start"],layer["src_start"]) > 1e-5):
                    raise ValueError("source_reuse")
        for k in (i,i+1):
            if 0 < k < len(clips):
                tr = clips[k].get("transition_in") or {}
                if tr.get("frames",0) > min(clips[k-1]["frames"],clips[k]["frames"]):
                    raise ValueError("adjacent_transition_too_long")
    return [{"from":edges[i],"to":proposed[i],"delta":proposed[i]-edges[i],
             "clip_id":clips[i]["clip_id"],"tag":targets[i].get("tag","drum")}
            for i in sorted(targets)]
