"""Plan a two-layer dissolve on output-frame indices. No decoding or file replacement."""
from __future__ import annotations
import argparse
import csv
import math
from pathlib import Path


def envelope(mode: str, frames: int, keys: list[tuple[int, float]]) -> list[float]:
    """Return B weights. Keys use local zero-based output frames, endpoints held."""
    if mode not in ("echo", "handoff", "resolve"):
        raise ValueError("Expected echo, handoff or resolve")
    if type(frames) is not int or frames < 2 or len(keys) < 2:
        raise ValueError("Use at least two frames and two keyframes")
    prev = -1
    for i, w in keys:
        if type(i) is not int or not prev < i < frames:
            raise ValueError("Frame indices must increase within [0, frames)")
        if not math.isfinite(w) or not 0 <= w <= 1:
            raise ValueError("B weights must be finite and in [0, 1]")
        prev = i
    weights = [w for _, w in keys]
    if mode == "echo":
        if weights[0] != 0 or weights[-1] != 0 or not 0 < max(weights) < .5:
            raise ValueError("Echo starts and ends on A. Keep B below 0.5 and above zero at its peak")
    else:
        if (weights[-1] != 1 or weights[0] >= 1 or
                (mode == "handoff" and weights[0] != 0) or
                any(a > b for a, b in zip(weights, weights[1:]))):
            raise ValueError("Rise to B without reversing. Handoff starts on pure A")
    result = [weights[0]] * keys[0][0]
    for (i, w), (j, v) in zip(keys, keys[1:]):
        for f in range(i, j):
            t = (f - i) / (j - i)
            result.append(w + (v - w) * t * t * (3 - 2 * t))
    result.extend([weights[-1]] * (frames - keys[-1][0]))
    if mode != "echo" and not any(0 < w < 1 for w in result):
        raise ValueError("No overlap frame. Use a plain cut or space keyframes apart")
    return result


def mix_frame(a, b, weight: float, *, mode: str, protect_a=None):
    """Preview aligned SDR RGB8 arrays in display space. 255 mask preserves A, 0 mixes normally."""
    import numpy as np
    if (a.shape != b.shape or a.ndim != 3 or a.shape[-1] != 3 or
            a.dtype != np.uint8 or b.dtype != np.uint8):
        raise ValueError("A and B must be matching H x W x 3 uint8 RGB frames")
    if (mode not in ("echo", "handoff", "resolve") or
            not 0 <= weight <= 1 or (mode == "echo" and weight >= .5)):
        raise ValueError("Invalid mode or B weight")
    w = np.float32(weight)
    if protect_a is not None:
        if mode != "echo" or protect_a.shape != a.shape[:2] or protect_a.dtype != np.uint8:
            raise ValueError("Only echo allows an H x W uint8 A-protection mask")
        w = w * (1 - protect_a[..., None].astype(np.float32) / 255)
    if weight == 0 or weight == 1:
        return (a if weight == 0 else b).copy()
    blend = a.astype(np.float32) + (b.astype(np.float32) - a) * w
    return np.rint(blend).clip(0, 255).astype(np.uint8)


def parse_key(token):
    try:
        frame, value = token.split(":")
        return int(frame), float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Key format is frame:B_weight") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("echo", "handoff", "resolve"))
    parser.add_argument("--frames", required=True, type=int, help="Number of output frames in this section")
    parser.add_argument("--keys", required=True, nargs="+", type=parse_key, help="Ordered frame:B_weight pairs")
    parser.add_argument("--out", required=True, type=Path, help="New CSV file")
    args = parser.parse_args()
    try:
        weights = envelope(args.mode, args.frames, args.keys)
        with args.out.open("x", newline="", encoding="utf-8") as stream:
            rows = csv.writer(stream)
            rows.writerow(("frame", "a_weight", "b_weight"))
            for i, w in enumerate(weights):
                rows.writerow((i, f"{1-w:.9f}", f"{w:.9f}"))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
