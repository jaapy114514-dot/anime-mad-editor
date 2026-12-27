"""Read-only local video timestamp and packet burst audit. Requires ffprobe."""
import argparse
from collections import deque
from fractions import Fraction
import json
from pathlib import Path
import subprocess

def measure(rows, fps, tick, start=0, end=None):
    if fps <= 0 or tick <= 0 or start < 0 or (end is not None and end <= start):
        raise ValueError("Check fps, stream time base and requested range")
    step = 1.0 / fps
    rows = sorted(rows, key=lambda row: row[0])
    if not rows:
        raise ValueError("No timestamped video packets")
    origin = rows[0][0]
    rows = [(t-origin, s) for t,s in rows if (t-origin)+1.e-8 >= start and (end is None or (t-origin)+1.e-8 < end)]
    if not rows:
        raise ValueError("No packets in this window")
    q = deque()
    buf = 0
    peak = (0,None,None)
    count = 0
    flagged = []
    prev = None
    for t,size in rows:
        if prev is not None and abs(t-prev-step) > max(tick*1.01, 1.e-7):
            count += 1
            if count <= 24:
                flagged.append([round(t,6), round(t-prev,6)])
        prev = t
        q.append((t,size))
        buf += size
        while q and t - q[0][0] >= 1 - 1.e-8:
            buf -= q.popleft()[1]
        if buf > peak[0]:
            peak = (buf,q[0][0],t)
    return dict(packets=len(rows), assumed_cfr_fps=fps,
                pts_interval_flags=count, first_flags_time_and_delta_s=flagged,
                peak_Mbit_in_1s_window=round(peak[0]*8/1.e6,3),
                peak_first_last_pts_s=[round(x,5) for x in peak[1:]],
                sampled_duration_s=round(rows[-1][0]-rows[0][0]+step,6),
                warning="Presentation timestamps only. VFR, holds, decoder load and perceived stutter require separate review.")

def audit(path, start=0, end=None, fps=None):
    if not path.is_file():
        raise ValueError("Supply an existing local video")
    cmd = ["ffprobe","-v","error","-select_streams","v:0","-show_entries",
           "stream=avg_frame_rate,time_base:packet=pts,size","-of","json",str(path.resolve())]
    info = json.loads(subprocess.check_output(cmd))
    stream = info["streams"][0]
    tick = float(Fraction(stream["time_base"]))
    rate = float(Fraction(fps if fps else stream["avg_frame_rate"]))
    all_packets = info.get("packets", [])
    rows = [(int(p["pts"])*tick,int(p["size"])) for p in all_packets if p.get("pts") not in (None,"N/A")]
    result = measure(rows,rate,tick,start,end)
    result["whole_file_packets_without_pts"] = len(all_packets)-len(rows)
    return result

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("--start", type=float,default=0,help="First included second relative to first PTS")
    p.add_argument("--end", type=float,help="First excluded second")
    p.add_argument("--fps",help="Expected CFR such as 30 or 24000/1001. Default uses stream average.")
    args = p.parse_args()
    try:
        print(json.dumps(audit(args.video,args.start,args.end,args.fps),ensure_ascii=False,indent=2))
    except (IndexError,ValueError,ZeroDivisionError,OSError,KeyError,subprocess.CalledProcessError) as exc:
        p.error(str(exc))
