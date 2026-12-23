"""Opt-in offline rehearsal: real A/B/C renders, guarded choices and reversible edit files."""
from __future__ import annotations

import copy
import json
import html
import math
from pathlib import Path
import shutil
import subprocess
import numpy as np
from PIL import Image

import director_actions
import beat_edit
import director_craft as dc
import editor
import effects
import local_readability as lr
import lyrics_engine as lyrics
import phone_review as phone
import subtitle_layout as layouts


def _load(path):
    return Path(path).read_text("utf-8-sig")


def _write(path, obj):
    dc._atomic_text(path, json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+"\n")


def _protected(cue):
    return dc._protected(cue) or cue.get("role") == "accent" or bool(cue.get("occlude"))


def _frame_boxes(tracks, t):
    return layouts.interpolate_avoid_boxes_over_cue(tracks, t, t+1.e-7, samples=1)


class Evidence:
    """Observe the same pre/post pair that goes into the editor's master encoder."""
    def __init__(self, tap, tracks, settings, folder, ff, fps, t0, cuts):
        self.tap, self.folder, self.ff = tap, folder, ff
        self.fps, self.t0, self.cuts = fps,t0,cuts
        self.track = copy.deepcopy(tracks)
        self.options = settings
        self.prev = None
        self.results = {}
        self.failures = []
        self.follow = []
        for tr in self.track:
            if tr.get("follow"):
                if tr.get("keyframes") or "box_norm" not in tr:
                    raise ValueError("Flow needs one initial box, not an interpolated track")
                self.follow.append((tr, []))

    def _observe_tracks(self, frame, t, num):
        if not self.follow:
            return
        small = np.asarray(Image.fromarray(frame).resize((240,135),Image.Resampling.BILINEAR))
        for tr, keys in self.follow:
            if not tr.get("start",self.t0) <= t < tr.get("end",math.inf):
                continue
            box = tr["box_norm"]
            if keys:
                box = None if num in self.cuts else phone.advance_box(self.prev,small,keys[-1]["box_norm"])
                if box is None:
                    self.failures.append(dict(frame=num,kind=tr.get("kind"),reason="cut_or_uncertain_flow"))
                    tr["end"] = t
                    continue
            keys.append(dict(t=t,box_norm=box))
            tr["keyframes"] = keys
        self.prev = small

    def observe_frame(self, num, before, after, t, state):
        # Reuse the exact diagnostic layers calculated by the full-frame tap.
        layers = {}
        renderer = self.tap.render_diagnostic_fn
        def observe(cue, *args, **kwargs):
            pack = renderer(cue,*args,**kwargs)
            layers[id(cue)] = pack
            return pack
        self.tap.render_diagnostic_fn = observe
        try:
            self.tap.observe_frame(num,before,after,t,state)
        finally:
            self.tap.render_diagnostic_fn = renderer
        self._observe_tracks(before,t,num)
        for cue in self.tap.aligned_cues:
            if not cue["start"] <= t < cue["end"]:
                continue
            key = str(cue["id"])
            r = self.results.setdefault(key,dict(collision_frames=[],edge_frames=[],visible=0,probe=None))
            if not state or id(cue) not in state:
                continue
            rt = state[id(cue)]
            dy = float(rt["dy"])
            w,h = self.tap.width,self.tap.height
            pack = layers.get(id(cue)) or lyrics.render_kinetic_cue_diagnostic(cue,t,w,h,self.tap.font_map)
            def alpha(layer):
                p = lr._sample_rgba_shifted(pack[layer],0,0,w,h,dy,h)
                return p[:,:,3]
            core = alpha("core_rgba")
            mask = core >= 80
            if not mask.any():
                continue
            r["visible"] += 1
            if (mask[0].any() or mask[-1].any() or mask[:,0].any() or mask[:,-1].any()):
                r["edge_frames"].append(num)
            for area in _frame_boxes(self.track,t):
                x,y,z,b = area["box_norm"]
                if mask[int(y*h):math.ceil(b*h),int(x*w):math.ceil(z*w)].any():
                    r["collision_frames"].append(num)
                    break
            mid = (cue["start"] + cue["end"])/2
            if r["probe"] is None and t >= mid:
                matte = rt.get("fg_matte")
                if matte is not None:
                    matte = np.clip(255*matte,0,255).astype(np.uint8)
                info = phone.sweep(before,after,core,alpha("outline_rgba"),matte=matte,
                                   ffmpeg=self.ff if self.options.get("codec_probes") else None)
                r["probe"] = dict(frame=num, **info)
                Image.fromarray(after).resize((360,round(h*360/w)),Image.Resampling.LANCZOS).save(
                    self.folder/f"phone-frame-{num}.png")

    def finish(self):
        self.tap.finalize()
        report = json.loads(_load(self.folder/"local_contrast_review.json"))
        metrics = {}
        for index, item in enumerate(report["cues"]):
            cue = self.tap.aligned_cues[index]
            key = str(cue["id"])
            r = self.results.get(key,{})
            probe = r.get("probe") or {}
            rt = lr.assess_reading_time_risk(cue["end"]-cue["start"],cue["langs"][cue["primary_lang"]],fps=self.fps)
            metrics[key] = dict(
                collisions=len(r.get("collision_frames",[])), edge=len(r.get("edge_frames",[])),
                native=item["affected_frames_native"], phone=item["affected_frames_mobile_360w"],
                unknown=item["unknown_frames_native"]+item["unknown_frames_mobile_360w"]+probe.get("unknown",1),
                device_flags=probe.get("review",0), read_time=rt["status"],
                complete=bool(r.get("visible") and item["full_frame_traversal_complete"] and probe),
                zone=cue["layout_info"]["layout_zone"])
        _write(self.folder/"phone.json",dict(cues=self.results,metrics=metrics,track_failures=self.failures))
        return report,metrics


def _render(work, name, args, timeline, cues, tracks, config, ff):
    folder = work/name
    folder.mkdir()
    tl = copy.deepcopy(timeline)
    _write(folder/"lyrics.json",dict(cues=cues))
    _write(folder/"timeline.json",timeline)
    pack = lyrics.build_kinetic_lyrics_package(
        folder/"lyrics.json", json.loads(_load(args.music_analysis)), args.audio, args.video, tl,
        folder, ffmpeg=ff, width=args.width,height=args.height,
        style_preset=tl.get("subtitle_style","minimal_cinema"),use_gpu=False)
    aligned = pack["aligned_cues"]
    tap = lr.LocalContrastRenderTap(aligned,timeline=tl,width=args.width,height=args.height,
        font_map=pack["font_map"], meta=pack.get("video_meta"), enable_occlusion=False,
        out_dir=folder, render_diagnostic_fn=lyrics.render_kinetic_cue_diagnostic,
        smootherstep_fn=effects.smootherstep,full_scan=True)
    observer = Evidence(tap,tracks,config,folder,ff,tl["fps"],tl["window_start"],
                        {c["out_frame_start"] for c in tl["clips"]})
    overlay = lyrics.create_frame_overlay_compositor(aligned,args.width,args.height,False,pack["font_map"],
                                                     use_gpu=False,render_tap=observer)
    movie = folder/"preview.mp4"
    stats = editor.render_timeline_to_mp4(ff,tl,args.video,args.audio,movie,work/"cache",work/"checkpoint.json",
        width=args.width,height=args.height,lyrics_overlay_fn=overlay,use_gpu=False,resume=True,
        source_audio=args.source_audio,stem_mix=args.stem_mix,bounded_memory=args.bounded_memory)
    if stats["frames_written"] != tl["total_frames"]:
        raise ValueError("Unexpected number of output frames")
    def digest(opts):
        return subprocess.check_output([ff,"-nostdin","-v","error","-i",str(movie),*opts,
            "-f","hash","-hash","sha256","-"],text=True).strip()
    stats["rgb"] = digest(["-an","-pix_fmt","rgb24"])
    stats["pcm"] = digest(["-vn","-c:a","pcm_s16le"])
    _write(folder/"render-stats.json",stats)
    _write(folder/"rendered.json",tl)
    if args.stem_mix or args.source_audio != "off":
        import exchange
        exchange.export_otio(tl,folder/"audition.otio",str(args.video),str(args.audio))
        exchange.export_fcp7_xml(tl,folder/"audition.xml",str(args.video),str(args.audio),args.width,args.height)
    if not aligned:
        return dict(metrics={},stats=stats,tracks=[],failures=[],aligned=[],review={})
    report,metrics = observer.finish()
    _write(folder/"tracking.json",dict(tracks=observer.track,failures=observer.failures))
    lay = layouts.generate_sentence_layout_candidates(aligned,manual_avoid_tracks=observer.track)
    review = dc.run_aesthetic_self_review(tl,readability_report=report,layout_report=lay)
    _write(folder/"review.json",review)
    return dict(metrics=metrics,stats=stats,tracks=observer.track,failures=observer.failures,
                aligned=aligned,review=review)


def _not_worse(old, new):
    return (old["complete"] and new["complete"] and not new["unknown"] and
            all(new[k] <= old[k] for k in ("native","phone","edge","collisions","device_flags")))


def _better(old, new):
    return (_not_worse(old,new) and not new["edge"] and not new["collisions"]
            and any(new[k] < old[k] for k in ("native","phone","collisions","device_flags")))


def _select(metrics, cue_id, options, choice=None):
    before = metrics["A"][cue_id]
    if choice is not None:
        if choice != "A" and choice not in options:
            raise ValueError("Expected an available layout")
        options = [choice]
    eligible = [op for op in options if cue_id in metrics[op] and _better(before,metrics[op][cue_id])]
    if not eligible:
        return "A"
    # Prefer the first solution unless a later one strictly dominates it.
    best = eligible[0]
    for op in eligible[1:]:
        if _better(metrics[best][cue_id],metrics[op][cue_id]):
            best = op
    return best


def _raw_cues(path):
    if not path:
        return []
    obj = json.loads(_load(path))
    raw = obj["cues"] if isinstance(obj,dict) else obj
    data = copy.deepcopy(raw)
    for i,row in enumerate(data,1):
        row.setdefault("id",i)
    return data


def _check_tracks(tracks):
    for track in tracks:
        for node in track.get("keyframes") or [track]:
            x,y,r,b = node["box_norm"]
            if not (0 <= x < r <= 1 and 0 <= y < b <= 1):
                raise ValueError("Invalid tracking bounds")
            if "t" in node and not math.isfinite(node["t"]):
                raise ValueError("Invalid timestamp")


def _index_html(names, chosen, accepted, sheet, report, fps):
    sheet_text = html.escape(json.dumps(sheet,ensure_ascii=False,indent=2))
    rows = []
    for label, cues in report["measurements"].items():
        for key, m in cues.items():
            cells = (label, key, m["zone"], m["collisions"],m["native"],m["phone"],
                     m["device_flags"],m["unknown"],m["read_time"])
            rows.append("<tr>"+"".join("<td>"+html.escape(str(x))+"</td>" for x in cells)+"</tr>")
    warnings = html.escape(" · ".join(report["blocked_by"]))
    jumps = "".join(f'<button onclick="jump({int(cut["to"])})">第 {int(cut["to"])} 帧</button> '
                    for seg in sheet.get("segments",[]) for cut in seg.get("cuts",[]))
    frame_rate = float(fps)
    cards = "".join(f'<article><h2>{name}　{title}</h2><video preload="metadata" controls playsinline src="{name}/preview.mp4"></video></article>'
                    for name,title in names.items())
    banner = "已写入独立副本" if accepted else "仅供预览，保留原方案"
    return f"""<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>剪辑对照 · 审片</title><style>body{{margin:4vw;background:#101418;color:#eee;font:16px system-ui}}small,a{{color:#8cddcd}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:24px}}
h1{{font-size:32px}}h2{{font-size:17px}}video{{width:100%;background:black}}button{{padding:10px 18px;background:#183b38;color:white;border:1px solid #49877e;border-radius:6px}}
textarea{{display:block;box-sizing:border-box;width:100%;min-height:20em;background:#141d26;color:#def;border:1px solid #345;padding:15px;margin:1em 0}}
td,th{{padding:.7em;text-align:left;border-bottom:1px solid #345}}
table{{border-collapse:collapse;font-variant-numeric:tabular-nums}}button{{cursor:pointer;margin:.25em}}button:hover{{background:#24665a}}
.mini video{{max-width:360px}}.warning{{color:#ffba87}}
</style><small>ANIME MAD EDITOR　/　1.7.0 DEV.3</small><h1>剪辑与字形对照</h1>
<p>{banner}　·　建议版本 {chosen}　·　<a href="decision.json">逐句证据与回滚记录</a></p>
<p>点击任意一段播放时，其余窗口暂停。可先拖动到某个切口，再同步所有窗口。</p>
<button onclick="sync()">跟随当前时间</button> <button onclick="sync(-1)">上一帧</button> <button onclick="sync(1)">下一帧</button>
<button onclick="document.body.classList.toggle('mini')">360 像素宽</button> {jumps}
<p class="warning">{warnings}</p>
<main>{cards}</main>
<h2>逐句检测</h2><p>冲突、原生与手机列按帧统计。缩放风险按句中抽帧的模拟组合统计。未知列合计缺测帧和缺测组合。</p>
<section style="overflow:auto"><table><thead><tr><th>方案</th><th>字幕</th><th>位置</th><th>冲突</th><th>原生</th><th>手机</th><th>缩放风险</th><th>未知</th><th>读时</th></tr></thead><tbody>{"".join(rows)}</tbody></table></section>
<details><summary>编辑鼓击和逐句选择</summary><p>修改 cuts 中的 to 指定目标帧。layout_choices 的键是字幕编号，值选 A、B 或 C。开启 phone_fit 可增加 D 放大方案。下载后用新文件重新运行 rehearse。此页不会直接修改工程。</p>
<textarea id="sheet" spellcheck="false">{sheet_text}</textarea>
<button onclick="saveSheet()">下载修改后的决策单</button><output id="msg"></output></details>
<script>
function saveSheet() {{
 const status=document.getElementById("msg");
 try {{
 const data=JSON.parse(document.getElementById("sheet").value);
 if(!Array.isArray(data.segments)) throw Error("缺少 segments");
 const blob=new Blob([JSON.stringify(data,null,2)],{{type:"application/json"}});
 const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download="rehearsal-edits.json";a.click();
 setTimeout(()=>URL.revokeObjectURL(a.href),5000);status.textContent="已生成 JSON，实际切口需重新校验。";
 }}catch(e){{status.textContent=e.message}}
}}
function jump(n){{vs.forEach(q=>{{q.pause();q.currentTime=(n+.1)/{frame_rate}}})}}</script>
<script>const vs=Array.from(document.querySelectorAll('video'));let current=vs[0];
vs.forEach(v=>{{v.onplay=()=>{{current=v;vs.forEach(q=>{{if(q!==v)q.pause()}})}};v.onpointerdown=()=>current=v}});
function sync(d=0){{const t=current.currentTime+d/{frame_rate};vs.forEach(v=>{{v.pause();v.currentTime=Math.max(0,t)}})}}</script></html>"""


def rehearse(args):
    ff = shutil.which("ffmpeg")
    if not ff:
        raise ValueError("Local FFmpeg is required")
    tl = json.loads(_load(args.timeline))
    config = json.loads(_load(args.decisions))
    raw = _raw_cues(args.lyrics)
    tracks = config.get("tracks",[])
    _check_tracks(tracks)
    editor.check_timeline(tl,args.width,args.height)
    if type(config.get("phone_fit",False)) is not bool:
        raise ValueError("phone_fit must be boolean")
    available = ["B","C"] + (["D"] if config.get("phone_fit") else [])
    if len({str(cue["id"]) for cue in raw}) != len(raw):
        raise ValueError("Duplicate normalized cue IDs")
    if any(str(k) not in {str(cue["id"]) for cue in raw} or v not in ["A",*available]
           for k,v in config.get("layout_choices",{}).items()):
        raise ValueError("Invalid subtitle choice or missing cue")
    if any(any(not isinstance(row.get(field), (int,float)) or not math.isfinite(row[field])
               for field in ("start","end")) or not (0 <= row["start"] < row["end"])
               or not any(row.get(k) for k in ("zh","ja","en","text")) for row in raw):
        raise ValueError("Use original JSON with text and valid absolute timestamps")
    if any(not isinstance(x.get("id"), (int,str)) or "start" not in x or "end" not in x for x in raw):
        raise ValueError("Expected source JSON lyrics, with absolute start/end times")
    if tl.get("audio_events"):
        raise ValueError("Use the input edit, not an already mixed render report")
    if args.source_audio == "off" and any((cl.get("audio_bridge") or {}).get("type","none") != "none"
                                    for cl in tl["clips"]):
        raise ValueError("Source bridges require --source-audio mix or center")
    if config.get("lyrics_sha256",dc._digest(raw)) != dc._digest(raw):
        raise ValueError("Stale lyric decisions")
    plan = director_actions.select_shots(beat_edit.apply_segments(tl,config),config)
    stems, mixes, hashes = director_actions.prepare_stems(
        args.stem, config.get("mix_events",[]), tl, shutil.which("ffprobe") or "ffprobe")
    if config.get("stem_sha256", hashes) != hashes:
        raise ValueError("Stem content changed. Review the inputs again")
    args.stem_mix = (stems,mixes) if mixes else None
    # Extra frames are not free handles. Verify the physical length separately
    # from the supplied usable range before allowing a clip to grow.
    if plan["timeline"] != tl:
        probe = shutil.which("ffprobe")
        if not probe:
            raise ValueError("ffprobe is required for moving cuts")
        duration = subprocess.check_output([probe,"-v","error","-select_streams","v:0",
            "-show_entries","stream=duration","-of","default=nw=1:nk=1",str(args.video.resolve())], text=True)
        if not duration.strip() or duration.strip() == "N/A":
            raise ValueError("Source duration unavailable. Verify a time-indexed working copy first.")
        if not (0 < float(duration) < math.inf) or any(
                cl["src_end"] > float(duration)+1e-5 for cl in plan["timeline"]["clips"]):
            raise ValueError("Source range beyond the physical stream")
    work = args.out
    dc._assert_not_active_skill_path(work)
    work.mkdir(parents=True,exist_ok=False)
    sheet = dict(config,timeline_sha256=dc._digest(tl),lyrics_sha256=dc._digest(raw))
    if hashes:
        sheet["stem_sha256"] = hashes
    sheet.setdefault("layout_choices",{})
    sheet.setdefault("segments",[])
    _write(work/"instructions.json",sheet)
    _write(work/"cuts.json",plan)
    rendered = {}
    names = {}
    def render(name,title,timeline,rows,boxes):
        names[name] = title
        rendered[name] = _render(work,name,args,timeline,rows,boxes,config,ff)
        return rendered[name]
    original = dict(timeline=tl,subtitle_cues=raw,sound_events=[])
    if args.lyrics:
        original["input_lyrics"] = json.loads(_load(args.lyrics))
    new = plan["timeline"]
    if new != tl:
        render("source","原切口",tl,raw,tracks)
    base = render("A","鼓点方案 · 保留排版",new,raw,tracks)
    original_name = "source" if "source" in rendered else "A"
    revised = copy.deepcopy(raw)
    choices = {}
    metrics = {"A":base["metrics"]}
    winner = "A"
    if base["aligned"]:
        aligns = {str(c["id"]):c for c in base["aligned"]}
        for cue in raw:
            key = str(cue["id"])
            if key not in aligns:
                continue
            mapped = aligns[key]
            if (_protected(cue) or dc._protected(tl) or any(
                    (seg["mode"] == "negative_space" or dc._protected(seg))
                    and seg["first"]/tl["fps"]+tl["window_start"] < cue["end"]
                    and seg["end"]/tl["fps"]+tl["window_start"] > cue["start"]
                    for seg in config.get("segments", [])) or any(
                    dc._protected(clip) and clip["out_frame_start"]/tl["fps"]+tl["window_start"] < cue["end"]
                    and clip["out_frame_end"]/tl["fps"]+tl["window_start"] > cue["start"]
                    for clip in tl["clips"])):
                mapped["locked"] = True
        locked = {k for k,v in aligns.items() if _protected(v)}
        rd = {str(c["cue_id"]):c for c in json.loads(_load(work/"A"/"local_contrast_review.json"))["cues"]}
        options = layouts.generate_sentence_layout_candidates(base["aligned"],manual_avoid_tracks=base["tracks"],
                                                              readability_cues=rd,
                                                              locked_cue_ids=locked)
        _write(work/"layout.json",options)
        variants = {"A":raw}
        for name,option,title in [("B","reposition_avoidance","换位避让"),("C","adjust_weight_outline","字重与描边")]:
            selection = {cid:option for cid in aligns if cid not in locked}
            rows = layouts.apply_layout_selection(raw,options,selection)["cues"]
            variants[name] = rows
            boxes = [dict(tr,follow=False) for tr in base["tracks"]]
            metrics[name] = render(name,title,new,rows,boxes)["metrics"]
        if "D" in available:
            rows = copy.deepcopy(variants["C"])
            for row in rows:
                key = str(row["id"])
                if key not in locked and key in aligns:
                    row["font_scale_pct"] = max(row.get("font_scale_pct",100),125)
            variants["D"] = rows
            metrics["D"] = render("D","手机放大与描边",new,rows,boxes)["metrics"]
        for i,cue in enumerate(raw):
            key = str(cue["id"])
            if key not in aligns:
                continue
            preference = config.get("layout_choices",{}).get(key)
            label = "A" if key in locked or base["failures"] else _select(metrics,key,available,preference)
            if label=="B" and not _frame_boxes(base["tracks"],(cue["start"]+cue["end"])/2) and not preference and metrics["A"][key]["collisions"]==0:
                label="A"
            revised[i] = copy.deepcopy(variants[label][i])
            choices[key] = label
        winner = next((k for k,v in variants.items() if revised==v), "mix")
        if winner=="mix":
            metrics[winner] = render(winner,"逐句合并复核",new,revised,boxes)["metrics"]
    gates = []
    if any(set(r["metrics"]) != set(metrics["A"]) for r in rendered.values()):
        raise ValueError("Inconsistent cue coverage across variants")
    if plan["conflicts"]:
        gates.append("unresolved_cut_conflicts")
    if any(conf.get("follow") for conf in tracks) and any(
            k.get("follow") and not k.get("keyframes") for k in base["tracks"]):
        gates.append("tracking_anchor_not_observed")
    if base["failures"] or rendered[original_name]["failures"]:
        gates.append("tracking_requires_new_anchor")
    if any(r["stats"]["pcm"] != base["stats"]["pcm"] for r in rendered.values()):
        gates.append("audio_changed")
    if winner != "A" and any(not _not_worse(m,metrics[winner][key])
                             for key,m in metrics["A"].items() if choices[key]!="A"):
        gates.append("post_merge_regression")
    prior = rendered[original_name]["metrics"]
    if original_name != "A" and any(not _not_worse(m,metrics[winner][key])
                                     for key,m in prior.items()):
        gates.append("recheck_after_moving_cuts")
    if winner != "A" and any(any(metrics[winner][key][k]>before[k] for k in ("phone","native","unknown","collisions","edge","device_flags"))
                             for key,before in metrics["A"].items()):
        gates.append("neighbour_regression")
    proposed = dict(timeline=new,subtitle_cues=revised,sound_events=mixes)
    if mixes or args.source_audio != "off":
        # Stems are auditioned across every picture candidate, never silently committed.
        _write(work/"audio-preview.json",dict(events=mixes,stem_sha256=hashes,
            source_audio=args.source_audio,mode="audition_only"))

    changed = new != tl or raw != revised
    accept = bool(changed and args.authority=="autonomous_authorized" and not gates and not mixes)
    record = dict(schema="director_session.v1",version=dc.ENGINE_VERSION,original_version=original,
        proposed_version=proposed,revised_version=proposed if accept else original,
        rollback_available=True,rollback_sha256=dc._digest(original),applied_automatically=accept,
        authority=args.authority,blocked_by=gates,proposed_preview=winner,
        selected_preview=winner if accept else original_name,subtitle_choices=choices,
        measurements={n:data["metrics"] for n,data in rendered.items()},
        render_stats={n:data["stats"] for n,data in rendered.items()})
    _write(work/"decision.json",record)
    _write(work/"timeline.json",record["revised_version"]["timeline"])
    _write(work/"lyrics.json",dict(cues=record["revised_version"]["subtitle_cues"]))
    dc._atomic_text(work/"index.html",_index_html(names,winner,accept,sheet,record,tl["fps"]))
    print(json.dumps({k:record[k] for k in ("applied_automatically","blocked_by","proposed_preview",
                                            "selected_preview","subtitle_choices")},ensure_ascii=False))
    return int(bool(gates))


def restore(path, folder):
    state = dc.rollback_secondary_revision(json.loads(_load(path)))["restored_state"]
    dc._assert_not_active_skill_path(folder)
    folder.mkdir(parents=True,exist_ok=False)
    _write(folder/"timeline.json",state["timeline"])
    _write(folder/"lyrics.json",state.get("input_lyrics",dict(cues=state["subtitle_cues"])))
    _write(folder/"state.json",state)
    return 0
