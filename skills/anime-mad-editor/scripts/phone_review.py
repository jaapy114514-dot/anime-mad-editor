"""Optional device-size stress probes and manual-anchor tracking for SDR rehearsals."""
import math
import subprocess
import numpy as np
from PIL import Image
import local_readability as lr

WIDTHS = (320, 360, 390, 414, 540)
FILTERS = ("BOX", "BILINEAR", "BICUBIC", "LANCZOS")
PHASES = ((0., 0.), (.5, 0.), (0., .5), (.5, .5))


def _probe(bg, picture, core, outline, foreground):
    """Coverage-weighted visible strokes. This is diagnostic evidence, not a reading score."""
    mask = core >= 56
    if not mask.any():
        return {"status":"unknown", "reason":"no_visible_core"}
    real = lr.sdr_relative_luminance(picture)
    paper = lr.sdr_relative_luminance(bg)
    # Compare against the actual underlying picture plus any visible border.
    # Keep opposite-polarity outlines from looking identical to the background.
    surround = lr._dilate_square(mask, 1) & ~mask
    border = surround & (outline >= 28)
    surrounding = np.where(border, real, np.nan)
    padded = np.pad(surrounding,1,constant_values=np.nan)
    ratio = (np.maximum(real,paper)+.05)/(np.minimum(real,paper)+.05)
    neighbours = np.zeros_like(mask)
    for dy, dx in ((0,1),(2,1),(1,0),(1,2)):
        other = padded[dy:dy+mask.shape[0],dx:dx+mask.shape[1]]
        valid = np.isfinite(other)
        neighbours |= valid
        other = np.where(valid, other, real)
        ratio = np.maximum(ratio, (np.maximum(real,other)+.05)/(np.minimum(real,other)+.05))
    weight = core[mask].astype(float)
    retained = float(np.average(ratio[mask] >= 2., weights=weight))
    strong = float(np.average(ratio[mask] >= 4.5, weights=weight))
    rim = mask & ~np.logical_and.reduce([
        np.pad(mask,1)[dy:dy+mask.shape[0],dx:dx+mask.shape[1]]
        for dy,dx in ((0,1),(2,1),(1,0),(1,2))])
    continuity = float(neighbours[rim].mean()) if rim.any() and outline.any() else None
    hidden = float(np.average(foreground[mask] >= 89, weights=weight)) if foreground is not None else 0.
    flags = []
    # A global average can hide loss of one character or part of a moving line.
    # Two offset grids avoid making a tile boundary the only test.
    ys,xs = np.nonzero(mask)
    bad_local = False
    for delta in (0, 4):
        tile = ((ys+delta)//8)*((mask.shape[1]+15)//8) + (xs+delta)//8
        full = np.bincount(tile,weights=weight)
        weak = np.bincount(tile,weights=weight*(ratio[mask]<2.))
        if np.any((full>=255*10) & (weak>.80*full)):
            bad_local = True
            break
    if bad_local:
        flags.append("local_ink_loss")
    if retained < .70 or strong < .35:
        flags.append("weak_strokes")
    if continuity is not None and continuity < .4 and retained < .85:
        flags.append("broken_outline")
    if hidden >= .15:
        flags.append("occlusion")
    return dict(status="review" if flags else "pass", reasons=flags, ink_pixels=int(mask.sum()),
                stroke_retention=round(retained,4), strong_ink_fraction=round(strong,4),
                outline_continuity=None if continuity is None else round(continuity,4),
                covered_fraction=round(hidden,4))


def _codec(frame, ffmpeg, codec):
    h,w = frame.shape[:2]
    common = [ffmpeg, "-nostdin","-v","error","-threads","1"]
    args = common + ["-f","rawvideo","-pixel_format","rgb24","-video_size",f"{w}x{h}",
                     "-i","-","-frames:v","1","-pix_fmt","yuv420p","-c:v",codec,"-crf","25","-threads","1"]
    if codec == "libx265":
        args += ["-x265-params","pools=none:frame-threads=1:log-level=error"]
    data = subprocess.run(args+["-f","matroska","-"], input=frame.tobytes(),capture_output=True,
                          check=True,timeout=20).stdout
    raw = subprocess.run(common+["-i","-","-pix_fmt","rgb24","-f","rawvideo","-"],input=data,
                         capture_output=True,check=True,timeout=20).stdout
    return np.frombuffer(raw,np.uint8).reshape(h,w,3)


def sweep(background, rendered, core, outline, *, matte=None, ffmpeg=None,
          widths=WIDTHS, filters=FILTERS, phases=PHASES):
    """Measure the full composite at multiple device widths. Phase units are output pixels."""
    h,w = background.shape[:2]
    planes = [background,rendered,core,outline] + ([] if matte is None else [matte])
    if any(x.shape[:2] != (h,w) or x.dtype != np.uint8 for x in planes):
        raise ValueError("Expected aligned uint8 SDR arrays and masks")
    if not widths or not filters or not phases or min(widths) < 2:
        raise ValueError("Missing device parameters")
    pad = math.ceil(w/min(widths))+2
    images = [Image.fromarray(np.pad(x,((pad,pad),(pad,pad))+((0,0),)*(x.ndim-2),mode="edge")) for x in planes]
    checks = []
    for width in widths:
        height = max(2,2*round(h*width/w/2))
        for kernel in filters:
            for dx,dy in phases:
                l,t = pad + dx*w/width, pad + dy*h/height
                small = [np.asarray(im.resize((width,height),Image.Resampling[kernel],box=(l,t,l+w,t+h))) for im in images]
                if matte is None:
                    small.append(None)
                at = dict(width=width,height=height,kernel=kernel,phase_xy=[dx,dy])
                checks.append(dict(**at,codec="raw",**_probe(*small)))
                if ffmpeg and (width,kernel,dx,dy)==(360,"BICUBIC",0,0):
                    for codec in ("libx264","libx265"):
                        try:
                            decoded = _codec(small[1],ffmpeg,codec)
                            result = _probe(small[0],decoded,*small[2:])
                        except (OSError,subprocess.SubprocessError,ValueError) as exc:
                            result = dict(status="unknown",reason=type(exc).__name__)
                        checks.append(dict(**at,codec=codec,**result))
    return dict(scope="single_sdr_frame_device_simulation", checks=checks,
                review=sum(x["status"]=="review" for x in checks),
                unknown=sum(x["status"]=="unknown" for x in checks))


def advance_box(previous, current, box):
    """Move a supplied subject box one step. Reject cuts, occlusions and flat regions."""
    import optical_flow as flow
    if flow._is_hard_cut_pair(previous,current):
        return None
    w,h=160,90
    u,v,tex,_=flow.compute_dense_flow(previous,current,width=w,height=h,use_gpu=False)
    ru,rv,_,_=flow.compute_dense_flow(current,previous,width=w,height=h,use_gpu=False)
    ok,_=flow.compute_fb_occlusion_mask(u,v,ru,rv)
    x,y,r,b=box
    sl=np.s_[int(y*h):math.ceil(b*h),int(x*w):math.ceil(r*w)]
    valid=ok[sl] & (tex[sl]>1.)
    if valid.sum()<max(8,.18*valid.size):
        return None
    du,dv=u[sl][valid],v[sl][valid]
    mx,my=float(np.median(du)),float(np.median(dv))
    if not np.isfinite(mx+my) or np.median(np.hypot(du-mx,dv-my))>1.8:
        return None
    res=[x+mx/w,y+my/h,r+mx/w,b+my/h]
    return res if min(res)>=0 and max(res)<=1 else None
