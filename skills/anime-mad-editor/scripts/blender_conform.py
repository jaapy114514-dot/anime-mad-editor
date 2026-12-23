"""Local Blender 4.5 VSE conform for Anime MAD Editor FCP7 XML hard-cut exports.
Run in a new background instance with --factory-startup and --disable-autoexec.
Only the two explicitly named files are opened. No XML paths are followed.
"""
import argparse
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def load_edit(xml, video, music):
    seq = ET.parse(xml).find("sequence")
    if seq is None:
        raise ValueError("Missing sequence")
    nominal = int(seq.findtext("rate/timebase"))
    scale = 1.001 if seq.findtext("rate/ntsc") == "TRUE" else 1.
    length = int(seq.findtext("duration"))
    if not 1 <= nominal <= 240 or length < 1:
        raise ValueError("Invalid edit rate or duration")
    result = []
    for kind, allowed in (("video",video),("audio",music)):
        tracks = seq.findall("media/"+kind+"/track")
        if len(tracks) != 1 or tracks[0].find("transitionitem") is not None:
            raise ValueError("Use a baked reference for layers or transitions")
        clips = tracks[0].findall("clipitem")
        if not clips or (kind == "audio" and len(clips) != 1):
            raise ValueError("Expected picture and a single continuous music track")
        source = clips[0].find("file")
        if not allowed.is_file() or source.findtext("pathurl") != allowed.resolve().as_uri():
            raise ValueError("Media mismatch. Re-export with the verified local paths")
        cursor = 0
        for clip in clips:
            a, b, start, end = [int(clip.findtext(k)) for k in ("start","end","in","out")]
            if (a != cursor or b <= a or start < 0 or b-a != end-start or
                    clip.find("file").get("id") != source.get("id") or clip.find("filter") is not None):
                raise ValueError("Unsupported clip, retime, gap or relink")
            if kind == "video":
                comment = clip.findtext("marker/comment","").split()
                marker = clip.findtext("marker/name","")
                if ("trans=hard_cut" not in comment or not marker.endswith(" | constant_1x | single")
                        or not any(x.startswith("bridge=none(") for x in comment)):
                    raise ValueError("Transitions, masks, ramps or sound bridges require baking")
            result.append(dict(kind=kind, name=clip.get("id"), first=a, end=b, source=start))
            cursor=b
        if cursor != length:
            raise ValueError("Incomplete track")
    size=[int(seq.findtext("media/video/format/samplecharacteristics/"+x)) for x in ("width","height")]
    return nominal, scale, length, size, result


def main(argv):
    import bpy
    ap=argparse.ArgumentParser()
    for arg in ("xml","video","music","out"):
        ap.add_argument("--"+arg,type=Path,required=True)
    args=ap.parse_args(argv)
    if not bpy.app.background or bpy.data.filepath or args.out.exists():
        raise ValueError("Use an empty background process and a fresh directory")
    rate,base,n,size,items=load_edit(args.xml,args.video,args.music)
    folder=args.out.resolve()
    folder.mkdir(parents=True)
    sc=bpy.context.scene
    sc.render.fps=rate
    sc.render.fps_base=base
    sc.frame_start=1
    sc.frame_end=n
    sc.render.resolution_percentage=100
    sc.render.resolution_x,sc.render.resolution_y=size
    strips=sc.sequence_editor_create().strips
    for item in items:
        video=item["kind"]=="video"
        make=strips.new_movie if video else strips.new_sound
        file=(args.video if video else args.music).resolve()
        strip=make(item["name"],str(file),2 if video else 1,1+item["first"]-item["source"])
        if video and (not math.isclose(strip.fps,rate/base,abs_tol=.0002)
                       or [strip.elements[0].orig_width,strip.elements[0].orig_height]!=size):
            raise ValueError("Conform media resolution and frame rate first")
        if item["source"]+item["end"]-item["first"]>strip.frame_duration:
            raise ValueError("Source shorter than XML")
        strip.frame_offset_start=item["source"]
        strip.frame_final_end=1+item["end"]
    blend=folder/"edit.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend),relative_remap=True)
    bpy.ops.wm.open_mainfile(filepath=str(blend),load_ui=False,use_scripts=False)
    sc=bpy.context.scene
    observed=[]
    for st in sc.sequence_editor.strips:
        video=st.type=="MOVIE"
        src=st.filepath if video else st.sound.filepath
        if Path(bpy.path.abspath(src)).resolve()!=(args.video if video else args.music).resolve():
            raise ValueError("Media relink failed")
        observed.append(dict(name=st.name,kind="video" if video else "audio",first=st.frame_final_start-1,
                             end=st.frame_final_end-1,source=st.frame_offset_start))
    key=lambda row:row["name"]
    actual=sc.render.fps/sc.render.fps_base
    if (sorted(items,key=key)!=sorted(observed,key=key) or sc.frame_end!=n or
            not math.isclose(rate/base,actual,abs_tol=.0002)):
        raise ValueError("Saved edit does not match the XML")
    report=dict(application=bpy.app.version_string,frame_count=n,fps=actual,strips=observed,
                scope="single track CFR cuts and music, no lyric, grading or effects parity")
    (folder/"readback.json").write_text(json.dumps(report,indent=2),encoding="utf8")


if __name__=="__main__":
    main(sys.argv[sys.argv.index("--")+1:])
