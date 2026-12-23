"""Local test only. Run this in separate processes for forced CPU and automatic selection."""
import argparse
import json
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if args.cpu:
        os.environ.update(MAD_DISABLE_GPU="1", MAD_DISABLE_HW="1")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/anime-mad-editor/scripts"))
    import gpu_shader, effects
    binary = shutil.which("ffmpeg")
    service = gpu_shader.get_gpu_service()
    gpu = bool(service.available)
    if args.cpu and gpu:
        raise RuntimeError("GPU not disabled")
    rng = np.random.default_rng(2047)
    frames = rng.integers(0,256,(3,15,72,128,3),dtype=np.uint8)
    results = {}
    for kind, n in dict(split_2h=1,split_2v=1,split_3v=2,mask_diag=1,mask_circle=0,mask_letterbox=0).items():
        layers = list(frames[1:1+n])
        ref = effects.apply_composite(frames[0],layers,kind,use_gpu=False)
        full = service.render_composite(frames[0],layers,kind,pixel_aligned=True) if gpu else ref
        if full is None:
            raise RuntimeError("GPU enabled but cannot render "+kind)
        chunks = []
        for lo,hi in [(0,2),(2,7),(7,8),(8,15)]:
            part=effects.apply_composite(frames[0,lo:hi],[x[lo:hi] for x in layers],kind,
                                         params={"pixel_aligned":True},use_gpu=gpu,offset=lo,span=15)
            chunks.append(part)
        if not np.array_equal(np.concatenate(chunks),full):
            raise RuntimeError("Composite restarted at chunk boundary: "+kind)
        if kind.startswith("split_") and not np.array_equal(ref, full):
            raise RuntimeError("Incorrect aligned split geometry: "+kind)
        results[kind] = {"frames":15, "chunk_identity":True,
                         "cpu_difference_mean_rgb8":round(float(np.abs(ref.astype(np.int16)-full).mean()),4)}
    summary=dict(os=platform.system(),machine=platform.machine(),python=platform.python_version(),
                 numpy=np.__version__,forced_cpu=args.cpu,active=gpu,results=results)
    if binary:
        flags=gpu_shader.detect_hw_pipeline(binary,disable_hw=args.cpu)
        summary.update(decode=flags.get("hw_decode"),encode=flags.get("hw_encode"),
                       ffmpeg=subprocess.check_output([binary,"-version"],text=True).splitlines()[0])
    args.out.parent.mkdir(exist_ok=True,parents=True)
    with args.out.open("x",encoding="utf8") as f:
        json.dump(summary,f,ensure_ascii=False,indent=2)
    print(summary["os"],gpu,len(results))


if __name__=="__main__":
    main()
