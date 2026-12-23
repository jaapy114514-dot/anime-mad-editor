"""Explicit shot pools and external sound cues for a local rehearsal."""
import copy
import math
import hashlib
from pathlib import Path
import subprocess
from director_craft import _protected, _digest


def _number(n):
    if type(n) not in (int, float) or not math.isfinite(n):
        raise ValueError("Expected a finite number")
    return n


def _tags(row, field):
    labels = row.get(field, [])
    if not isinstance(labels, list) or not all(isinstance(t,str) and t.strip() for t in labels):
        raise ValueError("Invalid shot labels")
    return set(labels)


def select_shots(plan, sheet):
    """Pick unused handles for requested slots, prioritizing protected edit decisions."""
    pool = sheet.get("shot_pool", [])
    wants = sheet.get("replace_shots", [])
    if not wants:
        return plan
    if not isinstance(pool,list) or not isinstance(wants,list) or plan["conflicts"]:
        raise ValueError("Resolve cut conflicts before shot replacement")
    out = copy.deepcopy(plan)
    tl = out["timeline"]
    fps = tl["fps"]
    used = [(e["src_start"], e["src_end"]) for c in tl["clips"]
            for e in [c, *(c.get("composite_sources") or [])]]
    slots = {str(c["clip_id"]):c for c in tl["clips"]}
    taken = set()
    decisions = []
    if len({str(p["shot"]) for p in pool}) != len(pool):
        raise ValueError("Duplicate pool shots")
    for req in wants:
        key = str(req["clip_id"])
        clip = slots.get(key)
        if not clip or key in taken or _protected(clip) or _protected(tl) or clip.get("keep_ranges"):
            raise ValueError("Missing, locked or duplicate target slot")
        seg = next((x for x in sheet.get("segments",[]) if x["first"] <= clip["out_frame_start"]
                    and clip["out_frame_end"] <= x["end"]), None)
        if not seg or seg["mode"] == "negative_space" or _protected(seg):
            raise ValueError("Replacement must stay inside an editable segment")
        if ((clip.get("composite") or {}).get("type","single") != "single" or
                clip.get("composite_sources") or clip.get("source_id","primary") != "primary"):
            raise ValueError("Only single-source slots can be replaced")
        need = clip["take_frames"]/fps
        focus = req.get("contact_frame")
        if focus is not None and (type(focus) is not int or not clip["out_frame_start"] <= focus < clip["out_frame_end"]
                or clip["frames"] != clip["take_frames"] or (clip.get("speed_ramp") or {}).get("mode","constant_1x") != "constant_1x"):
            raise ValueError("Contact alignment needs a 1x slot and an in-range frame")
        required, avoid, prefer = (_tags(req,k) for k in ("require","avoid","prefer"))
        ranked = []
        for item in pool:
            if (item.get("approved") is not True or _protected(item)
                    or str(item["shot"]) in {str(r["chosen"]) for r in decisions}
                    or str(item["shot"]) in {str(c["shot"]) for c in tl["clips"]}):
                continue
            tags = _tags(item,"tags")
            if not required <= tags or tags & avoid:
                continue
            left,right = (_number(item[k]) for k in ("start","end"))
            if not 0 <= left < right:
                raise ValueError("Bad approved source bounds")
            if focus is not None:
                if "contact_s" not in item:
                    continue
                pos = _number(item["contact_s"]) - (focus-clip["out_frame_start"])/fps
            else:
                pos = (left+right-need)/2
            end = pos+need
            if pos < left-1e-7 or end > right+1e-7 or any(min(end,y)-max(pos,x)>1e-7 for x,y in used):
                continue
            # Lexicographic priorities, deterministic even when candidates tie.
            rank = (-len(tags & prefer), abs(_number(req.get("motion",0)) -
                    _number(item.get("motion",0))) if "motion" in req else 0, str(item["shot"]))
            ranked.append((rank, item, max(left,pos)))
        if not ranked:
            raise ValueError("No authorized unused shot fits "+key)
        _, choice, start = min(ranked,key=lambda v:v[0])
        taken.add(key)
        used.append((start,start+need))
        # Guard the unused handles too. Do not select a second view of the same shot.
        used.append((choice["start"],choice["end"]))
        decisions.append(dict(clip_id=key,original=clip["shot"],chosen=choice["shot"],
                              eligible=len(ranked),contact_frame=focus,src_start=start))
        for k in ("motion_probe","render_transition","source_indices","layer_source_indices","review_keep",
                  "frame_indices","lighting_applied","sampling_revision"):
            clip.pop(k,None)
        clip.update(shot=choice["shot"],src_start=start,src_end=start+need,source_shortfall=0)
    out.update(shot_decisions=decisions,output_sha256=_digest(tl))
    return out


def prepare_stems(specs, cues, tl, probe):
    """Paths come exclusively from CLI arguments. Sheet entries address IDs only."""
    paths, fingerprints = {}, {}
    for spec in specs:
        name, sep, path = spec.partition("=")
        f = Path(path).resolve()
        if not sep or not name or name in paths or not f.is_file():
            raise ValueError("Provide unique --stem id=local_file arguments")
        paths[name] = f
    if not isinstance(cues,list) or len(cues)>32 or set(paths) != {r["stem"] for r in cues}:
        raise ValueError("Declare exactly the referenced stems, up to 32 cues")
    durations = {}
    for key, path in paths.items():
        sec = subprocess.check_output([probe,"-v","error","-protocol_whitelist","file,pipe",
            "-select_streams","a:0","-show_entries","stream=duration","-of","csv=p=0",str(path)],text=True)
        durations[key] = _number(float(sec.strip()))
        with path.open("rb") as f:
            digest = hashlib.sha256()
            for block in iter(lambda:f.read(1024*1024),b""):
                digest.update(block)
            fingerprints[key] = digest.hexdigest()
    events = []
    for r in cues:
        start, end, name, role = (r[k] for k in ("first","end","stem","role"))
        gain = _number(r.get("gain_db",-6.))
        src = _number(r.get("source_s",0.))
        duck = r.get("duck",False)
        if (role not in ("dialogue","fx","ambience") or type(start) is not int or type(end) is not int
                or not 0 <= start < end <= tl["total_frames"] or not -96 <= gain <= 0 or type(duck) is not bool
                or src < 0 or src+(end-start)/tl["fps"] > durations[name]+1/48000):
            raise ValueError("Bad sound event range, role or gain")
        events.append(dict(kind=role, mode="stem", stem=name, start=start,frames=end-start, source=src,
                           gain_db=gain,duck=duck))
    return paths, events, fingerprints
