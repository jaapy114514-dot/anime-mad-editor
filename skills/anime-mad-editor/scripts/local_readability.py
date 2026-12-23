"""Anime MAD Editor — Opt-in local per-glyph/region subtitle readability diagnostic (v1.6.2-rc3).

Diagnostic-only module (default OFF):
- Never mutates layout, ink selection, outline width, rendered frames, ASS output, or legacy QC reports.
- Separates core, outline/shadow, raw background, final composited output, and foreground occlusion.
- Uses exact full-canvas phase-aligned composite-then-BOX resampling for 360px mobile evaluation.
- Implements UAX #29 Extended Grapheme Cluster segmentation (Unicode 17.0.0 core property tables;
  verified 766/766 against official GraphemeBreakTest.txt, with explicit scope disclosure).
- Enforces strict source_indices validation, granular observation/coverage accounting (separating
  total cue frames, visible frames, decoded frames, full composite tap vs primary-source-only,
  and exact uncovered/timeline-missing gaps), and byte-bounded order-invariant caching.
"""
from __future__ import annotations

from collections import OrderedDict
import copy
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess as sp
import time
import unicodedata

import numpy as np
from PIL import Image, ImageFilter

ANALYZER_VERSION = "1.7.0-rc.1"
REPORT_SCHEMA = "local_contrast_review.v2"
FAILURE_CATEGORIES = (
    "none",
    "unmeasurable",
    "thin_stroke",
    "outline_lost",
    "isoluminant_colored_bg",
    "low_contrast",
    "fg_occlusion",
)
LUMINANCE_UNIT = "relative_luminance_bt709_sdr_srgb_wcag21"
GRAPHEME_SUPPORT_SCOPE = (
    "uax29_unicode17_core_tables (GB1-GB999 incl. CR/LF/Control, Hangul L/V/T/LV/LVT, "
    "Extend/ZWJ/SpacingMark/Prepend, GB9c Indic Conjunct Break, GB11 Extended_Pictographic ZWJ, "
    "GB12/13 Regional Indicator pairs; uses Python unicodedata + compact Unicode 17.0 tables)"
)
DEFAULT_MAX_FRAMES_PER_CUE = 240


def resolve_review_flags(
    local_contrast_review: bool,
    local_contrast_full_scan: bool,
    max_frames_per_cue: int | None = None,
) -> tuple[bool, bool, int]:
    """Unify CLI/API flag semantics across lyrics_cli.py and editor.py.

    Passing --local-contrast-full-scan alone automatically enables local_contrast_review.
    """
    full_scan = bool(local_contrast_full_scan)
    enabled = bool(local_contrast_review or full_scan)
    cap = DEFAULT_MAX_FRAMES_PER_CUE if max_frames_per_cue is None else int(max_frames_per_cue)
    if cap < 1:
        raise ValueError("--local-contrast-max-frames must be >= 1")
    return enabled, full_scan, cap


# ---------- 1. Unicode 17.0.0 UAX #29 Extended Grapheme Cluster Segmentation ----------

_PREPEND_RANGES = (
    (0x0600, 0x0605), (0x06DD, 0x06DD), (0x070F, 0x070F), (0x0890, 0x0891),
    (0x08E2, 0x08E2), (0x0D4E, 0x0D4E), (0x110BD, 0x110BD), (0x110CD, 0x110CD),
    (0x111C2, 0x111C3), (0x1193F, 0x1193F), (0x11941, 0x11941), (0x11A3A, 0x11A3A),
    (0x11A84, 0x11A89), (0x11D46, 0x11D46), (0x11F02, 0x11F02),
)
_EXTRA_EXTEND = (
    (0x09BE, 0x09BE), (0x09D7, 0x09D7), (0x0B3E, 0x0B3E), (0x0B57, 0x0B57),
    (0x0BBE, 0x0BBE), (0x0BD7, 0x0BD7), (0x0CC2, 0x0CC2), (0x0CD5, 0x0CD6),
    (0x0D3E, 0x0D3E), (0x0D57, 0x0D57), (0x0DCF, 0x0DCF), (0x0DDF, 0x0DDF),
    (0x1B44, 0x1B44),
    (0x200C, 0x200C), (0x302E, 0x302F), (0xFF9E, 0xFF9F),
    (0x1D165, 0x1D165), (0x1D16E, 0x1D172), (0x1F3FB, 0x1F3FF),
    (0xE0020, 0xE007F),
)
_NOT_SPACING_MARK = {
    0x102B, 0x102C, 0x1038, 0x1062, 0x1063, 0x1064, 0x1067, 0x1068,
    0x1069, 0x106A, 0x106B, 0x106C, 0x106D, 0x1083, 0x1087, 0x1088,
    0x1089, 0x108A, 0x108B, 0x108C, 0x108F, 0x109A, 0x109B, 0x109C,
    0x19B0, 0x19B1, 0x19B2, 0x19B3, 0x19B4, 0x19B8, 0x19B9, 0x19BB,
    0x19BC, 0x19BD, 0x19BE, 0x19BF, 0x19C0, 0x19C8, 0x19C9, 0x1A61,
    0x1A63, 0x1A64, 0xAA7B, 0xAA7D, 0x11720, 0x11721,
}
_INCB_LINKER = {
    0x094D, 0x09CD, 0x0ACD, 0x0B4D, 0x0C4D, 0x0D4D,
    0x1039, 0x17D2, 0x1B44,
}
_INCB_CONSONANT_RANGES = (
    (0x0915, 0x0939), (0x0958, 0x095F), (0x0979, 0x097A),
    (0x0995, 0x09A8), (0x09AA, 0x09B0), (0x09B2, 0x09B2), (0x09B6, 0x09B9),
    (0x09DC, 0x09DD), (0x09DF, 0x09DF), (0x09F0, 0x09F1),
    (0x0A95, 0x0AA8), (0x0AAA, 0x0AB0), (0x0AB2, 0x0AB3), (0x0AB5, 0x0AB9), (0x0AF9, 0x0AF9),
    (0x0B15, 0x0B28), (0x0B2A, 0x0B30), (0x0B32, 0x0B33), (0x0B35, 0x0B39),
    (0x0B5C, 0x0B5D), (0x0B5F, 0x0B5F), (0x0B71, 0x0B71),
    (0x0C15, 0x0C28), (0x0C2A, 0x0C39), (0x0C58, 0x0C5A),
    (0x0D15, 0x0D3A),
    (0x1000, 0x1021), (0x1023, 0x1027), (0x1029, 0x102A), (0x103F, 0x103F),
    (0x1780, 0x17B3),
    (0x1B0B, 0x1B0C), (0x1B13, 0x1B33), (0x1B45, 0x1B4C),
)
_EXT_PICTO_RANGES = (
    (0x00A9, 0x00A9), (0x00AE, 0x00AE), (0x203C, 0x203C), (0x2049, 0x2049),
    (0x2122, 0x2122), (0x2139, 0x2139), (0x2194, 0x2199), (0x21A9, 0x21AA),
    (0x231A, 0x231B), (0x2328, 0x2328), (0x2388, 0x2388), (0x23CF, 0x23CF),
    (0x23E9, 0x23F3), (0x23F8, 0x23FA), (0x24C2, 0x24C2), (0x25AA, 0x25AB),
    (0x25B6, 0x25B6), (0x25C0, 0x25C0), (0x25FB, 0x25FE), (0x2600, 0x2700),
    (0x2702, 0x2705), (0x2708, 0x2712), (0x2714, 0x2714), (0x2716, 0x2716),
    (0x271D, 0x271D), (0x2721, 0x2721), (0x2728, 0x2728), (0x2733, 0x2734),
    (0x2744, 0x2744), (0x2747, 0x2747), (0x274C, 0x274C), (0x274E, 0x274E),
    (0x2753, 0x2755), (0x2757, 0x2757), (0x2763, 0x2767), (0x2795, 0x2797),
    (0x27A1, 0x27A1), (0x27B0, 0x27B0), (0x27BF, 0x27BF),
    (0x2934, 0x2935), (0x2B05, 0x2B07), (0x2B1B, 0x2B1C), (0x2B50, 0x2B50),
    (0x2B55, 0x2B55), (0x3030, 0x3030), (0x303D, 0x303D), (0x3297, 0x3297),
    (0x3299, 0x3299),
    (0x1F000, 0x1F1E5), (0x1F200, 0x1FAFF), (0x1FC00, 0x1FFFD),
)


def _in_ranges(cp: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    for lo, hi in ranges:
        if lo <= cp <= hi:
            return True
    return False


def _gcb_prop(ch: str) -> str:
    cp = ord(ch)
    if cp == 0x000D:
        return "CR"
    if cp == 0x000A:
        return "LF"
    if cp == 0x200D:
        return "ZWJ"
    if 0x1F1E6 <= cp <= 0x1F1FF:
        return "RI"
    if _in_ranges(cp, _PREPEND_RANGES):
        return "Prepend"
    if _in_ranges(cp, _EXTRA_EXTEND):
        return "Extend"
    if (0x1100 <= cp <= 0x115F) or (0xA960 <= cp <= 0xA97C):
        return "L"
    if (0x1160 <= cp <= 0x11A7) or (0xD7B0 <= cp <= 0xD7C6):
        return "V"
    if (0x11A8 <= cp <= 0x11FF) or (0xD7CB <= cp <= 0xD7FB):
        return "T"
    if 0xAC00 <= cp <= 0xD7A3:
        return "LV" if ((cp - 0xAC00) % 28 == 0) else "LVT"
    cat = unicodedata.category(ch)
    if cat in ("Mn", "Me"):
        return "Extend"
    if cat == "Mc":
        return "Other" if cp in _NOT_SPACING_MARK else "SpacingMark"
    if cat in ("Cc", "Zl", "Zp") or (cat == "Cf" and cp not in (0x200C, 0x200D)):
        return "Control"
    if cp in (0x0E33, 0x0EB3):
        return "SpacingMark"
    return "Other"


def _incb_prop(ch: str) -> str:
    cp = ord(ch)
    if cp in _INCB_LINKER:
        return "Linker"
    if _in_ranges(cp, _INCB_CONSONANT_RANGES):
        return "Consonant"
    if cp in (0x200C, 0x200D) or unicodedata.category(ch) in ("Mn", "Me"):
        return "Extend"
    return "None"


def split_grapheme_clusters(text: str) -> list[str]:
    """Segment ``text`` into UAX #29 Extended Grapheme Clusters (Unicode 17.0.0 GB1-GB999)."""
    if not text:
        return []
    n = len(text)
    gcbs = [_gcb_prop(c) for c in text]
    incbs = [_incb_prop(c) for c in text]
    ext_p = [_in_ranges(ord(c), _EXT_PICTO_RANGES) for c in text]

    clusters: list[str] = []
    start = 0
    ri_odd = gcbs[0] == "RI"
    extpic_state = 1 if ext_p[0] else 0
    incb_state = 1 if incbs[0] == "Consonant" else 0

    for i in range(1, n):
        prev_g, cur_g = gcbs[i - 1], gcbs[i]
        brk = True
        if prev_g == "CR" and cur_g == "LF":
            brk = False
        elif prev_g in ("Control", "CR", "LF") or cur_g in ("Control", "CR", "LF"):
            brk = True
        elif prev_g == "L" and cur_g in ("L", "V", "LV", "LVT"):
            brk = False
        elif prev_g in ("LV", "V") and cur_g in ("V", "T"):
            brk = False
        elif prev_g in ("LVT", "T") and cur_g == "T":
            brk = False
        elif cur_g in ("Extend", "ZWJ"):
            brk = False
        elif cur_g == "SpacingMark":
            brk = False
        elif prev_g == "Prepend":
            brk = False
        elif incb_state == 2 and incbs[i] == "Consonant":
            brk = False
        elif extpic_state == 2 and ext_p[i]:
            brk = False
        elif cur_g == "RI" and ri_odd:
            brk = False

        if brk:
            clusters.append(text[start:i])
            start = i
            ri_odd = cur_g == "RI"
            extpic_state = 1 if ext_p[i] else 0
            incb_state = 1 if incbs[i] == "Consonant" else 0
        else:
            ri_odd = (not ri_odd) if cur_g == "RI" else False
            if extpic_state == 1:
                if cur_g == "Extend":
                    extpic_state = 1
                elif cur_g == "ZWJ":
                    extpic_state = 2
                else:
                    extpic_state = 1 if ext_p[i] else 0
            else:
                extpic_state = 1 if ext_p[i] else 0
            ic = incbs[i]
            if ic == "Consonant":
                incb_state = 1
            elif incb_state in (1, 2):
                if ic == "Linker":
                    incb_state = 2
                elif ic == "Extend":
                    pass
                else:
                    incb_state = 0
            else:
                incb_state = 0
    clusters.append(text[start:])
    return clusters


# ---------- 2. WCAG 2.1 SDR Relative Luminance & Exact Phase-Aligned BOX Downscale ----------

def sdr_relative_luminance(rgb: np.ndarray) -> np.ndarray:
    """Compute WCAG 2.1 / BT.709 relative luminance in [0, 1] from display-referred sRGB8."""
    c = np.clip(rgb.astype(np.float32) / 255.0, 0.0, 1.0)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def contrast_ratio(l1: float, l2: float) -> float:
    hi = max(float(l1), float(l2))
    lo = min(float(l1), float(l2))
    return (hi + 0.05) / (lo + 0.05)


def downscale_roi_full_canvas_box(
    roi: np.ndarray,
    roi_origin: tuple[int, int],
    full_size: tuple[int, int],
    out_size: tuple[int, int],
    out_grid: tuple[int, int, int, int] | None = None,
) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Downscale an ROI with Pillow BOX using exact full-canvas (0, 0) sampling phase.

    Matches ``Image.fromarray(full).resize(out_size, Image.Resampling.BOX)[my0:my1, mx0:mx1]``
    bit-for-bit across odd ROI origins and non-integer scales while operating strictly in O(ROI area).
    """
    ox, oy = int(roi_origin[0]), int(roi_origin[1])
    fw, fh = int(full_size[0]), int(full_size[1])
    mw, mh = int(out_size[0]), int(out_size[1])
    rh, rw = roi.shape[:2]
    sx = fw / float(mw)
    sy = fh / float(mh)

    if out_grid is not None:
        mx0, my0, mx1, my1 = out_grid
    else:
        mx0 = max(0, int(math.ceil(ox / sx - 1e-9)))
        my0 = max(0, int(math.ceil(oy / sy - 1e-9)))
        mx1 = min(mw, int(math.floor((ox + rw) / sx + 1e-9)))
        my1 = min(mh, int(math.floor((oy + rh) / sy + 1e-9)))
        if mx1 <= mx0:
            mx0 = max(0, min(mw - 1, int(math.floor(ox / sx))))
            mx1 = min(mw, mx0 + 1)
        if my1 <= my0:
            my0 = max(0, min(mh - 1, int(math.floor(oy / sy))))
            my1 = min(mh, my0 + 1)

    bx0 = max(0.0, mx0 * sx - ox)
    by0 = max(0.0, my0 * sy - oy)
    bx1 = min(float(rw), mx1 * sx - ox)
    by1 = min(float(rh), my1 * sy - oy)
    if bx1 <= bx0:
        bx1 = min(float(rw), bx0 + 1e-3)
    if by1 <= by0:
        by1 = min(float(rh), by0 + 1e-3)

    if roi.ndim == 2:
        mode = "L"
    elif roi.shape[2] == 3:
        mode = "RGB"
    else:
        mode = "RGBA"
    im = Image.fromarray(np.ascontiguousarray(roi), mode=mode).resize(
        (mx1 - mx0, my1 - my0), Image.Resampling.BOX, box=(bx0, by0, bx1, by1),
    )
    return np.asarray(im, dtype=np.uint8), (mx0, my0, mx1, my1)


def compute_lyric_vertical_offset(cue: dict, t_abs: float, height: int, smootherstep_fn) -> float:
    """Match create_frame_overlay_compositor vertical entry/exit drift & drum-hit bounce offset."""
    a, b = float(cue["start"]), float(cue["end"])
    fade_in = min(1.0, max(0.0, (t_abs - a) / 0.18))
    fade_out = min(1.0, max(0.0, (b - t_abs) / 0.22))
    drift = 0.012 * height * (1.0 - float(smootherstep_fn(fade_in)) - (1.0 - float(smootherstep_fn(fade_out))))
    phase = max(
        (math.sin(math.pi * (t_abs - float(tk["start"])) / 0.21) ** 2
         for tk in (cue.get("tokens") or [])
         if tk.get("drum_hit") and 0.0 <= t_abs - float(tk["start"]) < 0.21),
        default=0.0,
    )
    dy = drift - height * 0.0025 * phase
    return 0.0 if abs(dy) < 0.01 else float(dy)


def _sample_rgba_shifted(src: Image.Image | np.ndarray | None, rx0: int, ry0: int, rx1: int, ry1: int, dy: float, fh: int) -> np.ndarray | None:
    """Crop [rx0:rx1, ry0:ry1] from full-canvas RGBA source shifted vertically by +dy (dest y reads src y - dy)."""
    if src is None:
        return None
    if abs(dy) < 0.01:
        if isinstance(src, Image.Image):
            return np.asarray(src.crop((rx0, ry0, rx1, ry1)), dtype=np.uint8)
        return np.ascontiguousarray(src[ry0:ry1, rx0:rx1], dtype=np.uint8)
    # Only convert the needed source y-band into numpy (never whole 4K frame!)
    row = np.arange(ry0, ry1, dtype=np.float32) - float(dy)
    low = np.floor(row).astype(int)
    s_y0 = max(0, int(low.min()))
    s_y1 = min(fh, int(low.max()) + 2)
    rw, rh = rx1 - rx0, ry1 - ry0
    if s_y1 <= s_y0:
        return np.zeros((rh, rw, 4), dtype=np.uint8)
    if isinstance(src, Image.Image):
        band = np.asarray(src.crop((rx0, s_y0, rx1, s_y1)), dtype=np.float32)
    else:
        band = src[s_y0:s_y1, rx0:rx1].astype(np.float32)
    bh = band.shape[0]
    f = (row - low).astype(np.float32)[:, None, None]

    def _samp(yy: np.ndarray) -> np.ndarray:
        loc = yy - s_y0
        c = band[np.clip(loc, 0, bh - 1)].copy()
        c[(yy < 0) | (yy >= fh) | (loc < 0) | (loc >= bh)] = 0.0
        c[:, :, :3] *= c[:, :, 3:]
        return c

    out = (1.0 - f) * _samp(low) + f * _samp(low + 1)
    out[:, :, :3] /= np.maximum(0.001, out[:, :, 3:])
    return np.clip(np.rint(out), 0.0, 255.0).astype(np.uint8)


def _shift_mask_vertical(mask: np.ndarray, dy: float) -> np.ndarray:
    if abs(dy) < 0.01 or not np.any(mask):
        return mask
    shift = int(round(dy))
    if shift == 0:
        return mask
    rh, rw = mask.shape
    out = np.zeros_like(mask)
    if shift > 0:
        if shift < rh:
            out[shift:, :] = mask[:rh - shift, :]
    else:
        s = -shift
        if s < rh:
            out[:rh - s, :] = mask[s:, :]
    return out


# ---------- 3. Pure-NumPy Connected Components & Square Morphological Dilation ----------

def _dilate_square(mask: np.ndarray, radius: int) -> np.ndarray:
    r = max(0, int(radius))
    if r == 0 or not np.any(mask):
        return mask.copy()
    im = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    cur = im
    rem = r
    while rem > 0:
        step = min(rem, 7)
        cur = cur.filter(ImageFilter.MaxFilter(2 * step + 1))
        rem -= step
    return np.asarray(cur, dtype=np.uint8) > 128


def _connected_regions(mask: np.ndarray, min_pixels: int = 4) -> list[tuple[np.ndarray, tuple[int, int, int, int]]]:
    h, w = mask.shape
    ys, xs = np.nonzero(mask)
    if len(ys) == 0:
        return []
    visited = np.zeros((h, w), dtype=np.uint8)
    regions: list[tuple[np.ndarray, tuple[int, int, int, int]]] = []
    fg = mask.astype(np.uint8)
    for y0, x0 in zip(ys.tolist(), xs.tolist()):
        if visited[y0, x0]:
            continue
        stack = [(y0, x0)]
        visited[y0, x0] = 1
        pts_y: list[int] = []
        pts_x: list[int] = []
        min_x = max_x = x0
        min_y = max_y = y0
        while stack:
            cy, cx = stack.pop()
            pts_y.append(cy)
            pts_x.append(cx)
            if cx < min_x:
                min_x = cx
            if cx > max_x:
                max_x = cx
            if cy < min_y:
                min_y = cy
            if cy > max_y:
                max_y = cy
            y_lo = cy - 1 if cy > 0 else 0
            y_hi = cy + 1 if cy + 1 < h else h - 1
            x_lo = cx - 1 if cx > 0 else 0
            x_hi = cx + 1 if cx + 1 < w else w - 1
            for ny in range(y_lo, y_hi + 1):
                for nx in range(x_lo, x_hi + 1):
                    if fg[ny, nx] and not visited[ny, nx]:
                        visited[ny, nx] = 1
                        stack.append((ny, nx))
        if len(pts_y) < min_pixels:
            continue
        sub = np.zeros((h, w), dtype=bool)
        sub[np.asarray(pts_y), np.asarray(pts_x)] = True
        regions.append((sub, (min_x, min_y, max_x + 1, max_y + 1)))
    regions.sort(key=lambda item: (item[1][1] // max(8, h // 12), item[1][0], item[1][1]))
    return regions


# ---------- 4. Byte-Bounded Order-Invariant Diagnostic Cache ----------

class LocalReadabilityCache:
    """Byte-bounded LRU cache keyed on ALL semantic, pixel, origin, phase, and region dependencies."""

    def __init__(self, max_entries: int = 64, max_bytes: int = 32 * 1024 * 1024):
        self.max_entries = max(4, int(max_entries))
        self.max_bytes = max(256 * 1024, int(max_bytes))
        self._store: OrderedDict[str, tuple[dict, int]] = OrderedDict()
        self.current_bytes = 0
        self.hits = 0
        self.misses = 0

    @staticmethod
    def build_key(
        bg_u8: np.ndarray,
        comp_u8: np.ndarray,
        comp_steady_u8: np.ndarray | None,
        outline_mask: np.ndarray | None,
        shadow_mask: np.ndarray | None,
        matte_u8: np.ndarray | None,
        regions: list[dict] | None,
        roi_origin: tuple[int, int],
        full_size: tuple[int, int],
        scale_tag: str,
        ink_mode: str,
        phase: str,
        env_alpha: float,
        min_contrast: float,
        color_space: str,
    ) -> str:
        h = hashlib.blake2b(digest_size=24)
        h.update(f"{roi_origin}|{full_size}|{scale_tag}|{ink_mode}|{phase}|{env_alpha!r}|{min_contrast!r}|{color_space}".encode("utf-8"))
        for tag, arr in (
            (b"|BG|", bg_u8),
            (b"|CP|", comp_u8),
            (b"|CS|", comp_steady_u8),
            (b"|OU|", outline_mask),
            (b"|SH|", shadow_mask),
            (b"|MT|", matte_u8),
        ):
            if arr is not None:
                h.update(tag)
                h.update(repr(arr.shape).encode("ascii"))
                h.update(np.ascontiguousarray(arr).tobytes())
        if regions:
            h.update(b"|REGS|")
            for reg in regions:
                meta_s = (
                    f"{reg.get('region_kind')}|{reg.get('region_id')}|{reg.get('cluster_index')}|"
                    f"{reg.get('text_span')}|{reg.get('lang')}|{reg.get('line_role')}|"
                    f"{reg.get('ink_polarity')}|{reg.get('bbox')}|"
                )
                h.update(meta_s.encode("utf-8"))
                cm = reg.get("core_mask")
                if cm is not None:
                    h.update(repr(cm.shape).encode("ascii"))
                    h.update(np.packbits(np.ascontiguousarray(cm, dtype=np.uint8)).tobytes())
                fp = reg.get("footprint_mask")
                if fp is not None:
                    h.update(b"|FP|")
                    h.update(np.packbits(np.ascontiguousarray(fp, dtype=np.uint8)).tobytes())
        return h.hexdigest()

    def get(self, key: str) -> dict | None:
        item = self._store.get(key)
        if item is not None:
            self._store.move_to_end(key)
            self.hits += 1
            return copy.deepcopy(item[0])
        self.misses += 1
        return None

    def put(self, key: str, value: dict) -> None:
        est_bytes = len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        if key in self._store:
            _, old_sz = self._store.pop(key)
            self.current_bytes -= old_sz
        if est_bytes > self.max_bytes:
            return
        self._store[key] = (copy.deepcopy(value), est_bytes)
        self.current_bytes += est_bytes
        self._store.move_to_end(key)
        while len(self._store) > self.max_entries or self.current_bytes > self.max_bytes:
            _, (_, sz) = self._store.popitem(last=False)
            self.current_bytes -= sz

    def clear(self) -> None:
        self._store.clear()
        self.current_bytes = 0

    def stats(self) -> dict:
        return {
            "entries": len(self._store),
            "max_entries": self.max_entries,
            "current_bytes": self.current_bytes,
            "max_bytes": self.max_bytes,
            "hits": self.hits,
            "misses": self.misses,
            "depends_on": [
                "background_roi_pixels",
                "composited_roi_pixels",
                "steady_composited_roi_pixels",
                "outline_and_shadow_masks",
                "foreground_occlusion_matte_roi",
                "roi_origin_and_full_canvas_size",
                "region_ids_text_spans_bboxes_and_masks",
                "render_scale_tag",
                "fade_phase_and_envelope_alpha",
                "ink_mode_and_min_contrast_ratio",
                "color_space_state",
            ],
            "invalidation_scope": (
                "Automatic miss on any change to background, composited pixels, ROI origin, canvas size, "
                "region text/id/mask, phase, opacity, occlusion matte, or scale; deep-copied on hit; "
                "isolated from clip and RGBA render caches."
            ),
            "fallback_mode": "Pass cache=None to bypass cache completely without altering diagnostic outputs.",
        }


# ---------- 5. Core Single-Scale Evaluator (Operating on Already-Composited Display RGB!) ----------

def _infer_ring_radius(region_bbox: tuple[int, int, int, int], scale_factor: float = 1.0) -> int:
    rx0, ry0, rx1, ry1 = region_bbox
    ref = max(max(1, ry1 - ry0), max(1, rx1 - rx0))
    return max(1, min(6, int(round(ref * 0.0625 * scale_factor))))


def _extract_fallback_regions(ov_roi: np.ndarray, ink_mode: str, env_alpha: float) -> tuple[np.ndarray, np.ndarray, list[dict]]:
    alpha = ov_roi[:, :, 3]
    luma_ov = sdr_relative_luminance(ov_roi[:, :, :3])
    alpha_th = max(32, int(round(180 * max(0.25, min(1.0, env_alpha)))))
    if ink_mode == "dark_on_light":
        core_all = (alpha >= alpha_th) & (luma_ov <= 0.14)
    elif ink_mode == "light_on_dark":
        core_all = (alpha >= alpha_th) & (luma_ov >= 0.55)
    else:
        opaque = alpha >= alpha_th
        if not np.any(opaque):
            return np.zeros(alpha.shape, dtype=bool), np.zeros(alpha.shape, dtype=bool), []
        med_l = float(np.median(luma_ov[opaque]))
        if med_l >= 0.5:
            core_all = opaque & (luma_ov >= 0.55)
            ink_mode = "light_on_dark"
        else:
            core_all = opaque & (luma_ov <= 0.14)
            ink_mode = "dark_on_light"

    outline_all = (alpha >= max(16, int(round(40 * max(0.25, min(1.0, env_alpha)))))) & (~core_all)
    comps = _connected_regions(core_all, min_pixels=4)
    regions: list[dict] = []
    for idx, (sub_mask, rbox) in enumerate(comps):
        regions.append({
            "region_kind": "local_region",
            "region_id": f"R{idx}",
            "cluster_index": None,
            "text_span": None,
            "lang": None,
            "line_role": "unknown",
            "ink_polarity": ink_mode,
            "bbox": rbox,
            "core_mask": sub_mask,
        })
    return core_all, outline_all, regions


def _make_empty_scale_result(
    scale_tag: str,
    full_size: tuple[int, int],
    status: str,
    reasons: list[str],
    *,
    phase: str = "hold",
    env_alpha: float = 1.0,
    box_bg_luma: dict | None = None,
) -> dict:
    return {
        "scale": scale_tag,
        "canvas_size": [int(full_size[0]), int(full_size[1])],
        "status": status,
        "reasons": sorted(set(reasons)),
        "luminance_unit": LUMINANCE_UNIT,
        "sdr_assumption": True,
        "phase": phase,
        "env_alpha": round(float(env_alpha), 4),
        "box_bg_luma": box_bg_luma,
        "region_count": 0,
        "affected_region_count": 0,
        "affected_region_ratio": 0.0,
        "worst_contrast_ratio": None,
        "regions": [],
        "cache_hit": False,
    }


def _evaluate_composited_scale(
    bg_u8: np.ndarray,
    comp_u8: np.ndarray,
    roi_origin: tuple[int, int],
    full_size: tuple[int, int],
    ink_mode: str,
    *,
    env_alpha: float = 1.0,
    regions: list[dict],
    outline_all: np.ndarray,
    shadow_all: np.ndarray,
    comp_steady_u8: np.ndarray | None = None,
    matte_u8: np.ndarray | None = None,
    min_contrast: float = 4.5,
    color_space: str = "bt709_sdr",
    phase: str = "hold",
    scale_tag: str = "native",
    missing_reason: str = "missing_core_glyph_mask",
    cache: LocalReadabilityCache | None = None,
) -> dict:
    """Evaluate per-region readability from display-referred background & composited RGB."""
    rh, rw = bg_u8.shape[:2]
    ox, oy = int(roi_origin[0]), int(roi_origin[1])
    fw, fh = int(full_size[0]), int(full_size[1])

    if color_space != "bt709_sdr":
        return _make_empty_scale_result(
            scale_tag, (fw, fh), "unknown", ["unmapped_hdr_color_space"], phase=phase, env_alpha=env_alpha,
        )
    if rh <= 0 or rw <= 0:
        return _make_empty_scale_result(
            scale_tag, (fw, fh), "unknown", ["empty_roi"], phase=phase, env_alpha=env_alpha,
        )

    ckey = None
    if cache is not None:
        ckey = cache.build_key(
            bg_u8, comp_u8, comp_steady_u8, outline_all, shadow_all, matte_u8,
            regions, (ox, oy), (fw, fh), scale_tag, ink_mode, phase, env_alpha, min_contrast, color_space + ("-outline" if any(r.get("separate_outline") for r in regions) else ""),
        )
        hit = cache.get(ckey)
        if hit is not None:
            hit["cache_hit"] = True
            return hit

    l_bg = sdr_relative_luminance(bg_u8)
    l_comp = sdr_relative_luminance(comp_u8)
    l_comp_steady = sdr_relative_luminance(comp_steady_u8) if comp_steady_u8 is not None else None
    matte_f = (matte_u8.astype(np.float32) / 255.0) if matte_u8 is not None else None

    box_bg_stats = {
        "p10": round(float(np.percentile(l_bg, 10)), 4),
        "p50": round(float(np.percentile(l_bg, 50)), 4),
        "p90": round(float(np.percentile(l_bg, 90)), 4),
        "candidate_signal_only": True,
    }

    core_all = np.zeros((rh, rw), dtype=bool)
    footprint_all = np.zeros((rh, rw), dtype=bool)
    for reg in regions:
        core_all |= reg["core_mask"]
        footprint_all |= reg.get("footprint_mask", reg["core_mask"])

    if not regions or not np.any(core_all):
        res = _make_empty_scale_result(
            scale_tag, (fw, fh), "unknown", [missing_reason],
            phase=phase, env_alpha=env_alpha, box_bg_luma=box_bg_stats,
        )
        if cache is not None and ckey is not None:
            cache.put(ckey, res)
        return res

    region_reports: list[dict] = []
    affected = 0
    unknown_regs = 0
    worst_cr = 21.0
    all_reasons: set[str] = set()

    for reg in regions:
        cmask = reg["core_mask"]
        n_core = int(np.count_nonzero(cmask))
        if n_core == 0:
            continue
        rx0, ry0, rx1, ry1 = reg["bbox"]
        pol = reg.get("ink_polarity") or ink_mode
        if pol not in ("light_on_dark", "dark_on_light"):
            core_l_raw = float(np.median(l_comp[cmask]))
            pol = "light_on_dark" if core_l_raw >= 0.45 else "dark_on_light"

        if matte_f is not None:
            occ_mask = cmask & (matte_f >= 0.35)
            occ_frac = float(np.count_nonzero(occ_mask)) / float(n_core)
            vis_core = cmask & (matte_f < 0.35)
        else:
            occ_frac = 0.0
            vis_core = cmask

        ring_r = _infer_ring_radius((rx0, ry0, rx1, ry1))
        pad = ring_r + 2
        sx0, sy0 = max(0, rx0 - pad), max(0, ry0 - pad)
        sx1, sy1 = min(rw, rx1 + pad), min(rh, ry1 + pad)
        sub_core = cmask[sy0:sy1, sx0:sx1]
        sub_fp = reg.get("footprint_mask", cmask)[sy0:sy1, sx0:sx1]
        sub_all_fp = footprint_all[sy0:sy1, sx0:sx1]
        sub_dil = _dilate_square(sub_fp, ring_r)
        sub_ring = sub_dil & (~sub_all_fp)
        if not np.any(sub_ring):
            sub_ring = _dilate_square(sub_fp, ring_r + 1) & (~sub_fp)
        if not np.any(sub_ring):
            sub_ring = _dilate_square(sub_core, ring_r + 1) & (~sub_core)

        sub_bg_l = l_bg[sy0:sy1, sx0:sx1]
        sub_comp_l = l_comp[sy0:sy1, sx0:sx1]
        sub_outline = outline_all[sy0:sy1, sx0:sx1]
        sub_shadow = shadow_all[sy0:sy1, sx0:sx1]

        ring_bg_vals = sub_bg_l[sub_ring] if np.any(sub_ring) else sub_bg_l[sub_core]
        ring_comp_vals = sub_comp_l[sub_ring] if np.any(sub_ring) else sub_comp_l[sub_core]
        bg_p10 = float(np.percentile(ring_bg_vals, 10))
        bg_p50 = float(np.percentile(ring_bg_vals, 50))
        bg_p90 = float(np.percentile(ring_bg_vals, 90))
        ring_px = max(1.0, float(np.count_nonzero(sub_ring)))
        outline_cov = float(np.count_nonzero(sub_outline & sub_ring)) / ring_px
        shadow_cov = float(np.count_nonzero(sub_shadow & sub_ring)) / ring_px

        # Estimate stroke thickness (2 * area / boundary_px) & RGB chromatic separation vs local ring
        sub_core_pad = np.pad(sub_core, 1, mode="constant", constant_values=False)
        interior = (
            sub_core_pad[1:-1, 1:-1] & sub_core_pad[:-2, 1:-1] & sub_core_pad[2:, 1:-1]
            & sub_core_pad[1:-1, :-2] & sub_core_pad[1:-1, 2:]
        )
        perim_px = max(1, int(np.count_nonzero(sub_core & (~interior))))
        stroke_width_est = round(2.0 * float(n_core) / float(perim_px), 3)
        sub_comp_rgb = comp_u8[sy0:sy1, sx0:sx1].astype(np.float32) / 255.0
        sub_bg_rgb = bg_u8[sy0:sy1, sx0:sx1].astype(np.float32) / 255.0
        core_rgb_med = np.median(sub_comp_rgb[sub_core], axis=0)
        ring_rgb_med = np.median(sub_bg_rgb[sub_ring] if np.any(sub_ring) else sub_bg_rgb[sub_core], axis=0)
        chroma_delta = round(float(np.linalg.norm(core_rgb_med - ring_rgb_med)), 4)
        # Chroma saturation of background ring (high chroma + close luma => isoluminant_colored_bg)
        bg_chroma = float(np.max(ring_rgb_med) - np.min(ring_rgb_med))
        fg_chroma = float(np.max(core_rgb_med) - np.min(core_rgb_med))

        reg_reasons: list[str] = []
        if occ_frac >= 0.70 or not np.any(vis_core):
            reg_status = "review"
            reg_reasons.append("foreground_occlusion_severe")
            cr_val = 1.0
            core_l_val = float(np.median(l_comp[cmask]))
            ring_l_worst = float(np.percentile(ring_comp_vals, 80 if pol == "light_on_dark" else 20))
        else:
            core_vals = l_comp[vis_core]
            if pol == "light_on_dark":
                core_l_val = float(np.percentile(core_vals, 40))
                ring_l_worst = float(np.percentile(ring_comp_vals, 80))
            else:
                core_l_val = float(np.percentile(core_vals, 60))
                ring_l_worst = float(np.percentile(ring_comp_vals, 20))

            cr_val = contrast_ratio(core_l_val, ring_l_worst)
            if occ_frac >= 0.25:
                reg_reasons.append("foreground_occlusion_partial")

            if cr_val < min_contrast:
                if phase in ("fade_in", "fade_out") and env_alpha < 0.75 and l_comp_steady is not None:
                    sub_steady = l_comp_steady[sy0:sy1, sx0:sx1]
                    st_ring = sub_steady[sub_ring] if np.any(sub_ring) else sub_steady[sub_core]
                    if pol == "light_on_dark":
                        st_core_l = float(np.percentile(l_comp_steady[vis_core], 40))
                        st_ring_l = float(np.percentile(st_ring, 80))
                    else:
                        st_core_l = float(np.percentile(l_comp_steady[vis_core], 60))
                        st_ring_l = float(np.percentile(st_ring, 20))
                    cr_steady = contrast_ratio(st_core_l, st_ring_l)
                    reg_reasons.append("fade_envelope_low_alpha")
                    reg_status = "pass" if cr_steady >= min_contrast else "review"
                    if reg_status == "review":
                        reg_reasons.append("light_ink_on_bright_bg" if pol == "light_on_dark" else "dark_ink_on_dark_bg")
                else:
                    reg_status = "review"
                    reg_reasons.append("light_ink_on_bright_bg" if pol == "light_on_dark" else "dark_ink_on_dark_bg")
                    if outline_cov > 0.15:
                        reg_reasons.append("insufficient_outline_separation")
            else:
                reg_status = "review" if occ_frac >= 0.25 else "pass"

        # A one-pixel anti-aliased shoulder can be counted as the outline.
        # Re-sample beyond it only with a separate outline, substantial ink,
        # clear underlying background and intact coverage. Never rescue small/mobile glyphs.
        if (reg_status == "review" and reg.get("separate_outline") and fw >= 720
                and occ_frac == 0 and env_alpha >= .95 and n_core >= 16
                and outline_cov >= .8 and stroke_width_est >= 2
                and phase not in ("fade_in", "fade_out")):
            inner = _dilate_square(sub_core, 1)
            outer = _dilate_square(sub_core, 2) & ~inner & ~sub_all_fp
            if np.count_nonzero(outer) >= 8 and sub_outline[outer].mean() >= .8:
                pct = 90 if pol == "light_on_dark" else 10
                outer_l = float(np.percentile(sub_comp_l[outer], pct))
                bg_l = bg_p90 if pol == "light_on_dark" else bg_p10
                separation = min(contrast_ratio(core_l_val, lv) for lv in (outer_l, bg_l))
                correct_side = max(bg_l, outer_l) < core_l_val if pct == 90 else min(bg_l, outer_l) > core_l_val
                if correct_side and separation >= min_contrast:
                    ring_l_worst = outer_l
                    cr_val = contrast_ratio(core_l_val, outer_l)
                    reg_status = "pass"
                    reg_reasons = ["confirmed_second_outline_ring"]
        if reg_status == "review" and "foreground_occlusion_severe" not in reg_reasons:
            light = pol == "light_on_dark"
            background_cr = contrast_ratio(1.0 if light else 0.0, bg_p90 if light else bg_p10)
            conflict = "light_ink_on_bright_bg" if light else "dark_ink_on_dark_bg"
            if conflict in reg_reasons and background_cr >= min_contrast:
                reg_reasons.remove(conflict)
                reg_reasons.append("low_composited_stroke_separation")
            if "insufficient_outline_separation" in reg_reasons:
                reg_reasons.remove("insufficient_outline_separation")
                reg_reasons.append("check_outline_or_antialiasing")
        if reg_status == "review":
            affected += 1
        elif reg_status == "unknown":
            unknown_regs += 1
        if cr_val < worst_cr:
            worst_cr = cr_val
        all_reasons.update(reg_reasons)

        # Classify into 6 explicit diagnostic failure categories (separate from legacy reasons)
        if reg_status == "unknown":
            fail_cat = "unmeasurable"
        elif reg_status == "pass":
            fail_cat = "none"
        elif occ_frac >= 0.25 or "foreground_occlusion_severe" in reg_reasons:
            fail_cat = "fg_occlusion"
        elif abs(core_l_val - ring_l_worst) < 0.12 and chroma_delta >= 0.25 and (bg_chroma >= 0.22 or fg_chroma >= 0.22):
            fail_cat = "isoluminant_colored_bg"
        elif outline_cov >= 0.15 and cr_val < min_contrast:
            fail_cat = "outline_lost"
        elif stroke_width_est <= 2.1 and ("low_composited_stroke_separation" in reg_reasons or scale_tag.startswith("mobile")):
            fail_cat = "thin_stroke"
        else:
            fail_cat = "low_contrast"

        region_reports.append({
            "region_kind": reg.get("region_kind", "local_region"),
            "region_id": reg.get("region_id"),
            "cluster_index": reg.get("cluster_index"),
            "text_span": reg.get("text_span"),
            "lang": reg.get("lang"),
            "line_role": reg.get("line_role", "unknown"),
            "ink_polarity": pol,
            "bbox_canvas": [int(ox + rx0), int(oy + ry0), int(ox + rx1), int(oy + ry1)],
            "crop_bbox_canvas": [int(max(0, ox + rx0 - 8)), int(max(0, oy + ry0 - 8)),
                                 int(min(fw, ox + rx1 + 8)), int(min(fh, oy + ry1 + 8))],
            "core_pixels": n_core,
            "stroke_width_est_px": stroke_width_est,
            "chroma_delta": chroma_delta,
            "ring_radius_px": ring_r,
            "outline_ring_coverage": round(outline_cov, 3),
            "shadow_ring_coverage": round(shadow_cov, 3),
            "shadow_only_no_crisp_outline": bool(shadow_cov >= 0.15 and outline_cov < 0.05),
            "occluded_fraction": round(occ_frac, 3),
            "core_luma": round(core_l_val, 4),
            "ring_comp_luma_worst": round(ring_l_worst, 4),
            "local_bg_luma": {"p10": round(bg_p10, 4), "p50": round(bg_p50, 4), "p90": round(bg_p90, 4)},
            "contrast_ratio": round(cr_val, 2),
            "status": reg_status,
            "failure_category": fail_cat,
            "reasons": reg_reasons,
        })

    n_reg = len(region_reports)
    if n_reg == 0:
        overall = "unknown"
        all_reasons.add("no_valid_regions")
    elif affected > 0:
        overall = "review"
    elif unknown_regs > 0:
        overall = "unknown"
    else:
        overall = "pass"

    fail_cats = sorted({r["failure_category"] for r in region_reports if r["failure_category"] != "none"})
    if overall == "unknown" and "unmeasurable" not in fail_cats:
        fail_cats.append("unmeasurable")

    res = {
        "scale": scale_tag,
        "canvas_size": [fw, fh],
        "status": overall,
        "reasons": sorted(all_reasons),
        "failure_categories": fail_cats,
        "luminance_unit": LUMINANCE_UNIT,
        "sdr_assumption": True,
        "phase": phase,
        "env_alpha": round(float(env_alpha), 4),
        "box_bg_luma": box_bg_stats,
        "global_p90_hint_only": {
            "value": box_bg_stats.get("p90"),
            "hint_only": True,
            "auto_ink_mutation_forbidden": True,
        },
        "region_count": n_reg,
        "affected_region_count": affected,
        "affected_region_ratio": round(affected / max(1, n_reg), 4),
        "worst_contrast_ratio": round(worst_cr, 2) if n_reg > 0 else None,
        "regions": region_reports,
        "cache_hit": False,
    }
    if cache is not None and ckey is not None:
        cache.put(ckey, res)
    return res


# ---------- 6. Dual-Scale Evaluator (Native + Exact Composite-then-BOX 360px Mobile) ----------

def _unpack_region_to_roi(
    reg: dict,
    rx0: int,
    ry0: int,
    rw: int,
    rh: int,
    fw: int,
    fh: int,
    dy: float = 0.0,
) -> dict | None:
    """Unpack either a compact bbox-local mask or a legacy full-canvas mask into shifted ROI coordinates."""
    if not isinstance(reg, dict) or "bbox" not in reg:
        return None
    cm = reg.get("core_mask")
    if cm is None or not isinstance(cm, np.ndarray) or cm.ndim != 2:
        return None
    raw_box = reg["bbox"]
    try:
        bx0, by0, bx1, by1 = map(int, raw_box)
    except (ValueError, TypeError, OverflowError):
        return None
    if bx1 <= bx0 or by1 <= by0 or (reg.get("mask_space") == "bbox_local"
                                     and cm.shape != (by1 - by0, bx1 - bx0)):
        return None
    shift = int(round(dy)) if abs(dy) >= 0.01 else 0
    if reg.get("mask_space") == "bbox_local":
        sub_cm = np.zeros((rh, rw), dtype=bool)
        d_by0, d_by1 = by0 + shift, by1 + shift
        ix0, iy0 = max(rx0, bx0), max(ry0, d_by0)
        ix1, iy1 = min(rx0 + rw, bx1), min(ry0 + rh, d_by1)
        if ix1 > ix0 and iy1 > iy0:
            sub_cm[iy0 - ry0:iy1 - ry0, ix0 - rx0:ix1 - rx0] = cm[iy0 - d_by0:iy1 - d_by0, ix0 - bx0:ix1 - bx0]
    elif cm.shape == (fh, fw):
        sub_cm = np.zeros((rh, rw), dtype=bool)
        # dest y in [ry0, ry0+rh) reads src y = y - shift in [0, fh)
        iy0 = max(ry0, shift)
        iy1 = min(ry0 + rh, fh + shift)
        ix0 = max(rx0, 0)
        ix1 = min(rx0 + rw, fw)
        if ix1 > ix0 and iy1 > iy0:
            sub_cm[iy0 - ry0:iy1 - ry0, ix0 - rx0:ix1 - rx0] = cm[iy0 - shift:iy1 - shift, ix0:ix1]
    elif cm.shape == (rh, rw):
        sub_cm = _shift_mask_vertical(cm, dy) if shift else cm
    else:
        return None

    ys, xs = np.nonzero(sub_cm)
    if len(ys) == 0:
        return None
    sub_box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    out = {k: v for k, v in reg.items() if k not in ("core_mask", "bbox", "mask_space")}
    out["core_mask"] = sub_cm
    out["bbox"] = sub_box
    return out


def _compose_native_u8(
    bg_roi: np.ndarray,
    ov_roi: np.ndarray,
    env_alpha: float,
    matte_f: np.ndarray | None,
) -> np.ndarray:
    bg_f = bg_roi.astype(np.float32)
    ov_f = ov_roi.astype(np.float32)
    eff_a = (ov_f[:, :, 3:4] / 255.0) * float(env_alpha)
    if matte_f is not None:
        eff_a = eff_a * (1.0 - matte_f[:, :, None] * 0.94)
    return np.clip(np.rint(bg_f * (1.0 - eff_a) + ov_f[:, :, :3] * eff_a), 0.0, 255.0).astype(np.uint8)


def _verify_mobile_fragments(native, mobile, bg, comp, regs, polarity, threshold):
    """Distinguish a small, partially sampled component from an entire lost word.

    Require visible ink in the suspect component AND a local majority of
    sufficiently contrasting samples. Do not vote across known graphemes.
    No exceptions for occlusion, fades, illumination changes or missing data.
    """
    if (native["status"] != "pass" or mobile["status"] != "review"
            or len(regs) != len(mobile["regions"]) or not regs):
        return
    luma = sdr_relative_luminance(comp)
    base = sdr_relative_luminance(bg)
    union = np.logical_or.reduce([reg["core_mask"] for reg in regs])
    full_coverage = np.maximum.reduce([reg["ink_coverage"] for reg in regs])
    changed = []
    for index, (reg, info) in enumerate(zip(regs, mobile["regions"])):
        if info["status"] != "review" or info["failure_category"] not in ("outline_lost", "thin_stroke", "low_contrast"):
            continue
        if info["occluded_fraction"] or not 2 <= info["core_pixels"] <= 40:
            continue
        light = info["ink_polarity"] == "light_on_dark"
        mask = reg["core_mask"]
        x0, y0, x1, y1 = reg["bbox"]
        if max(x1 - x0, y1 - y0) > 14:
            continue
        ys = slice(max(0,y0-4), y1+4)
        xs = slice(max(0,x0-4), x1+4)
        area = base[ys,xs]
        if np.ptp(area) > .035:
            continue
        local = mask[ys,xs]
        if reg.get("cluster_index") is None and reg.get("region_kind") == "local_region":
            local = union[ys,xs] & _dilate_square(local, 4)
        if local.sum() < 8:
            continue
        paper = float(area.max() if light else area.min())
        ring = info["ring_comp_luma_worst"]
        limit = max(ring,paper) if light else min(ring,paper)
        def ratios(ink):
            return ((ink+.05)/(limit+.05) if light else (limit+.05)/(ink+.05))
        strokes = ratios(luma[mask])
        # Count independent stroke centre samples. Anti-aliased shoulders
        # must not get the same vote as full coverage pixels.
        coverage = full_coverage[ys,xs]
        centres = local & (coverage >= .72 * coverage[local].max())
        if centres.sum() < 5:
            continue
        nearby = ratios(luma[ys,xs][centres])
        fraction = float(np.mean(nearby >= threshold))
        info["local_strong_ink_fraction"] = round(fraction, 4)
        # Preserve weak, isolated strokes and faint dots for manual review.
        if (fraction < .60 or np.median(strokes) < 2.5
                or np.min(strokes) < 1.45 or np.median(nearby) < threshold):
            continue
        info["raw_mobile_contrast"] = info["contrast_ratio"]
        info["raw_mobile_reasons"] = info["reasons"]
        info.update(status="pass", failure_category="none", reasons=["verified_local_stroke_support"],
                    contrast_ratio=round(float(np.median(nearby)),2))
        changed.append(index)
    if changed:
        rr = mobile["regions"]
        mobile["rechecked_regions"] = changed
        mobile["raw_worst_contrast_ratio"] = mobile["worst_contrast_ratio"]
        mobile["worst_contrast_ratio"] = min(x["contrast_ratio"] for x in rr)
        mobile["reasons"] = sorted({k for x in rr for k in x["reasons"]})
        mobile["failure_categories"] = sorted({x["failure_category"] for x in rr if x["status"] != "pass"})
        count = sum(x["status"] == "review" for x in rr)
        mobile["affected_region_count"] = count
        mobile["affected_region_ratio"] = round(count / len(rr), 4)
        if all(x["status"] == "pass" for x in rr):
            mobile["status"] = "pass"


def evaluate_overlay_on_frame(
    frame_rgb: np.ndarray,
    overlay_rgba: Image.Image | np.ndarray,
    bbox: tuple[int, int, int, int],
    ink_mode: str = "light_on_dark",
    *,
    env_alpha: float = 1.0,
    regions: list[dict] | None = None,
    core_rgba: Image.Image | np.ndarray | None = None,
    outline_rgba: Image.Image | np.ndarray | None = None,
    shadow_rgba: Image.Image | np.ndarray | None = None,
    fg_matte: np.ndarray | None = None,
    dy_offset: float = 0.0,
    composited_frame_rgb: np.ndarray | None = None,
    min_contrast: float = 4.5,
    color_space: str = "bt709_sdr",
    phase: str = "hold",
    mobile_width: int = 360,
    cache: LocalReadabilityCache | None = None,
) -> dict:
    """Evaluate local readability at BOTH native resolution and full-canvas phase-aligned 360px mobile width."""
    fh, fw = frame_rgb.shape[:2]
    mw = int(mobile_width)
    mh = max(2, int(round(fh * float(mw) / float(max(1, fw))))) if fw > mw else fh

    if float(env_alpha) <= 0.01:
        nat_nv = _make_empty_scale_result(
            "native", (fw, fh), "not_applicable", ["not_visible_alpha_zero"], phase=phase, env_alpha=env_alpha,
        )
        mob_nv = _make_empty_scale_result(
            f"mobile_{mw}w", (min(fw, mw), mh), "not_applicable", ["not_visible_alpha_zero"], phase=phase, env_alpha=env_alpha,
        )
        return {
            "native": nat_nv,
            "mobile_360w": mob_nv,
            "status": "not_applicable",
            "mobile_status": "not_applicable",
            "reasons": ["not_visible_alpha_zero"],
            "mobile_reasons": ["not_visible_alpha_zero"],
        }

    try:
        x0, y0, x1, y1 = map(int, bbox)
    except (ValueError, TypeError, OverflowError):
        x0 = y0 = x1 = y1 = 0
    if abs(dy_offset) >= 0.01:
        y0 = y0 + math.floor(dy_offset) - 1
        y1 = y1 + math.ceil(dy_offset) + 1
    x0 = max(0, min(fw, x0))
    y0 = max(0, min(fh, y0))
    x1 = max(x0, min(fw, x1))
    y1 = max(y0, min(fh, y1))

    if x1 <= x0 or y1 <= y0:
        nat_e = _make_empty_scale_result(
            "native", (fw, fh), "unknown", ["empty_bbox"], phase=phase, env_alpha=env_alpha,
        )
        mob_e = _make_empty_scale_result(
            f"mobile_{mw}w", (min(fw, mw), mh), "unknown", ["empty_bbox"], phase=phase, env_alpha=env_alpha,
        )
        return {
            "native": nat_e,
            "mobile_360w": mob_e,
            "status": "unknown",
            "mobile_status": "unknown",
            "reasons": ["empty_bbox"],
            "mobile_reasons": ["empty_bbox"],
        }

    # Pad ROI generously so full-canvas mobile BOX support + outer perimeter ring stay strictly inside ROI
    scale_ratio = max(1.0, float(fw) / float(max(1, mw)))
    pad = max(8, int(round(min(fw, fh) * 0.02)), int(math.ceil(scale_ratio * 3.0)) + 2)
    rx0, ry0 = max(0, x0 - pad), max(0, y0 - pad)
    rx1, ry1 = min(fw, x1 + pad), min(fh, y1 + pad)
    rw, rh = rx1 - rx0, ry1 - ry0

    bg_roi = np.ascontiguousarray(frame_rgb[ry0:ry1, rx0:rx1], dtype=np.uint8)
    ov_roi = _sample_rgba_shifted(overlay_rgba, rx0, ry0, rx1, ry1, dy_offset, fh)
    co_roi = _sample_rgba_shifted(core_rgba, rx0, ry0, rx1, ry1, dy_offset, fh)
    ou_roi = _sample_rgba_shifted(outline_rgba, rx0, ry0, rx1, ry1, dy_offset, fh)
    sh_roi = _sample_rgba_shifted(shadow_rgba, rx0, ry0, rx1, ry1, dy_offset, fh)
    mt_raw = fg_matte[ry0:ry1, rx0:rx1] if fg_matte is not None else None
    mt_u8 = None
    mt_f = None
    if mt_raw is not None:
        if mt_raw.dtype == np.uint8:
            mt_u8 = np.ascontiguousarray(mt_raw)
            mt_f = mt_u8.astype(np.float32) / 255.0
        else:
            mt_f = np.clip(mt_raw.astype(np.float32), 0.0, 1.0)
            mt_u8 = np.clip(np.rint(mt_f * 255.0), 0.0, 255.0).astype(np.uint8)

    # Composite at native resolution FIRST (strictly matching real render order!)
    if composited_frame_rgb is not None:
        comp_native_u8 = np.ascontiguousarray(composited_frame_rgb[ry0:ry1, rx0:rx1], dtype=np.uint8)
    else:
        comp_native_u8 = _compose_native_u8(bg_roi, ov_roi, env_alpha, mt_f)

    comp_steady_u8 = None
    if phase in ("fade_in", "fade_out") and env_alpha < 0.75:
        comp_steady_u8 = _compose_native_u8(bg_roi, ov_roi, 1.0, mt_f)

    # Resolve native regions & core/outline/shadow separation masks
    roi_regions: list[dict] = []
    missing_regions = []
    if regions:
        for number, reg in enumerate(regions):
            u = _unpack_region_to_roi(reg, rx0, ry0, rw, rh, fw, fh, dy=dy_offset)
            if u is not None:
                roi_regions.append(u)
            else:
                missing_regions.append(str(reg.get("region_id", number) if isinstance(reg, dict) else number))

    if roi_regions:
        core_all = np.zeros((rh, rw), dtype=bool)
        for reg in roi_regions:
            core_all |= reg["core_mask"]
        outline_all = ((ou_roi[:, :, 3] >= 32) if ou_roi is not None else (ov_roi[:, :, 3] >= 32)) & (~core_all)
        shadow_all = ((sh_roi[:, :, 3] >= 24) if sh_roi is not None else np.zeros((rh, rw), dtype=bool)) & (~core_all) & (~outline_all)
    elif co_roi is not None:
        core_all = co_roi[:, :, 3] >= max(32, int(round(160 * max(0.25, env_alpha))))
        outline_all = ((ou_roi[:, :, 3] >= 32) if ou_roi is not None else (ov_roi[:, :, 3] >= 32)) & (~core_all)
        shadow_all = ((sh_roi[:, :, 3] >= 24) if sh_roi is not None else np.zeros((rh, rw), dtype=bool)) & (~core_all) & (~outline_all)
        comps = _connected_regions(core_all, min_pixels=4)
        roi_regions = [{
            "region_kind": "local_region",
            "region_id": f"R{i}",
            "cluster_index": None,
            "text_span": None,
            "lang": None,
            "line_role": "unknown",
            "ink_polarity": ink_mode,
            "bbox": rb,
            "core_mask": sm,
            "separate_outline": ou_roi is not None,
        } for i, (sm, rb) in enumerate(comps)]
    else:
        core_all, outline_all, roi_regions = _extract_fallback_regions(ov_roi, ink_mode, env_alpha)
        shadow_all = np.zeros((rh, rw), dtype=bool)

    native = _evaluate_composited_scale(
        bg_roi, comp_native_u8, (rx0, ry0), (fw, fh), ink_mode,
        env_alpha=env_alpha, regions=roi_regions, outline_all=outline_all, shadow_all=shadow_all,
        comp_steady_u8=comp_steady_u8, matte_u8=mt_u8,
        min_contrast=min_contrast, color_space=color_space, phase=phase,
        scale_tag="native", cache=cache,
    )

    def mark_partial(result, ids, reason):
        if ids:
            result.setdefault("unmeasured_region_ids", []).extend(ids)
            result["reasons"] = sorted(set(result["reasons"]) | {reason})
            if result["status"] != "review":
                result["status"] = "unknown"

    # Do this outside the cache. The same measured subset may be complete for a different cue.
    mark_partial(native, missing_regions, "invalid_or_clipped_region")
    # Full-canvas phase-aligned composite-then-BOX 360px mobile preview evaluation
    if fw > mw:
        bg_m, m_grid = downscale_roi_full_canvas_box(bg_roi, (rx0, ry0), (fw, fh), (mw, mh))
        mx0, my0, mx1, my1 = m_grid
        comp_m, _ = downscale_roi_full_canvas_box(comp_native_u8, (rx0, ry0), (fw, fh), (mw, mh), out_grid=m_grid)
        comp_steady_m = (
            downscale_roi_full_canvas_box(comp_steady_u8, (rx0, ry0), (fw, fh), (mw, mh), out_grid=m_grid)[0]
            if comp_steady_u8 is not None else None
        )
        mt_m = (
            downscale_roi_full_canvas_box(mt_u8, (rx0, ry0), (fw, fh), (mw, mh), out_grid=m_grid)[0]
            if mt_u8 is not None else None
        )
        ou_m = downscale_roi_full_canvas_box((outline_all.astype(np.uint8) * 255), (rx0, ry0), (fw, fh), (mw, mh), out_grid=m_grid)[0] >= 32
        sh_m = downscale_roi_full_canvas_box((shadow_all.astype(np.uint8) * 255), (rx0, ry0), (fw, fh), (mw, mh), out_grid=m_grid)[0] >= 24

        m_regs: list[dict] = []
        lost_mobile = []
        for reg in roi_regions:
            dm_u8, _ = downscale_roi_full_canvas_box(
                (reg["core_mask"].astype(np.uint8) * 255), (rx0, ry0), (fw, fh), (mw, mh), out_grid=m_grid,
            )
            mx_val = int(dm_u8.max())
            if mx_val < 16:
                lost_mobile.append(str(reg.get("region_id", len(m_regs))))
                continue
            th = max(48, int(round(mx_val * 0.55))) if mx_val >= 80 else max(16, int(round(mx_val * 0.75)))
            dm = dm_u8 >= th
            ys, xs = np.nonzero(dm)
            if len(ys) == 0:
                lost_mobile.append(str(reg.get("region_id", len(m_regs))))
                continue
            mbox = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
            m_reg = {k: v for k, v in reg.items() if k not in ("core_mask", "footprint_mask", "bbox")}
            m_reg["core_mask"] = dm
            m_reg["ink_coverage"] = dm_u8
            # Exclude BOX anti-aliased glyph boundary pixels from sampling as "background" on odd-offset scales!
            m_reg["footprint_mask"] = dm_u8 >= 16
            m_reg["bbox"] = mbox
            m_regs.append(m_reg)

        mobile = _evaluate_composited_scale(
            bg_m, comp_m, (mx0, my0), (mw, mh), ink_mode,
            env_alpha=env_alpha, regions=m_regs, outline_all=ou_m, shadow_all=sh_m,
            comp_steady_u8=comp_steady_m, matte_u8=mt_m,
            min_contrast=min_contrast, color_space=color_space, phase=phase,
            scale_tag=f"mobile_{mw}w", missing_reason="no_measurable_mobile_core", cache=cache,
        )
        if (not missing_regions and not lost_mobile and phase == "hold" and env_alpha >= .99
                and co_roi is not None and mt_u8 is None and mw <= 540):
            _verify_mobile_fragments(native, mobile, bg_m, comp_m, m_regs, ink_mode, min_contrast)
        mark_partial(mobile, missing_regions, "invalid_or_clipped_region")
        mark_partial(mobile, lost_mobile, "region_lost_at_mobile_scale")
    else:
        mobile = copy.deepcopy(native)
        mobile["scale"] = f"mobile_{mw}w_native_small"

    return {
        "native": native,
        "mobile_360w": mobile,
        "status": native["status"],
        "mobile_status": mobile["status"],
        "reasons": list(native["reasons"]),
        "mobile_reasons": list(mobile["reasons"]),
    }


# ---------- 7. Strict Schedule Planner (Exact source_indices Validation & Timeline Hole Tracking) ----------

def _compress_frame_gaps(frame_nums: list[int]) -> list[list[int]]:
    if not frame_nums:
        return []
    ordered = sorted(set(frame_nums))
    gaps: list[list[int]] = []
    gs = prev = ordered[0]
    for f in ordered[1:]:
        if f == prev + 1:
            prev = f
        else:
            gaps.append([gs, prev])
            gs = prev = f
    gaps.append([gs, prev])
    return gaps


def _validate_clip_source_indices(clip: dict, n: int, src0: float, src1: float, src_fps: float) -> tuple[list[int] | None, str | None]:
    """Validate clip['source_indices'] exhaustively (type, finiteness, length, range). Never clamp silently."""
    if not (math.isfinite(src0) and math.isfinite(src1) and src0 >= 0.0 and src1 > src0 and math.isfinite(src_fps) and src_fps > 0.0):
        return None, "invalid_source_interval"
    if "source_indices" not in clip or clip["source_indices"] is None:
        return None, None
    raw = clip["source_indices"]
    if not isinstance(raw, (list, tuple)) or len(raw) != n:
        return None, "invalid_source_indices_length"
    parsed: list[int] = []
    eps = 1e-4
    for v in raw:
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)):
            return None, "invalid_source_indices_type"
        iv = int(v)
        if iv < 0:
            return None, "invalid_source_indices_negative"
        st = src0 + iv / src_fps
        if not (src0 - eps <= st < src1 + eps and st < src1):
            return None, "invalid_source_indices_out_of_range"
        parsed.append(iv)
    return parsed, None


def plan_cue_review_schedule(
    timeline: dict | None,
    cue_start: float,
    cue_end: float,
    *,
    full_scan: bool = False,
    max_frames: int = DEFAULT_MAX_FRAMES_PER_CUE,
    has_render_tap: bool = False,
    color_space: str = "bt709_sdr",
) -> dict:
    """Build an auditable frame schedule separating cue span, timeline coverage, invalid indices, and gaps."""
    fps = float((timeline or {}).get("fps", 24.0))
    win_start = float((timeline or {}).get("window_start", 0.0))
    clips = (timeline or {}).get("clips") or []

    if not (0 < fps <= 240 and math.isfinite(win_start) and math.isfinite(cue_start)
            and math.isfinite(cue_end) and cue_end > cue_start and max_frames > 0):
        raise ValueError("Invalid cue interval, output FPS, window start or review budget")
    # True cue output-frame span independent of whether timeline clips cover all of it!
    cue_f0 = int(math.floor((cue_start - win_start) * fps + 1e-3))
    cue_f1 = max(cue_f0 + 1, int(math.ceil((cue_end - win_start) * fps - 1e-3)))
    expected_cue_frames = list(range(cue_f0, cue_f1))
    total_cue_frames = len(expected_cue_frames)

    if not clips:
        # With no mapping there is no source PTS. Never count fictitious samples as covered.
        points = []
        uncovered = _compress_frame_gaps(expected_cue_frames)
        return {
            "sampling_mode": "no_timeline",
            "fps": fps,
            "observation_scope": "final_composited_tap" if has_render_tap else "no_timeline_primary_only",
            "total_output_frames_in_cue": total_cue_frames,
            "timeline_covered_frames": 0,
            "planned_frames": len(points),
            "budget_capped": False,
            "full_frame_traversal_complete": False,
            "all_single_frame_flashes_guaranteed": False,
            "timeline_missing_gaps": _compress_frame_gaps(expected_cue_frames),
            "invalid_mapping_frames": [],
            "uncovered_frame_gaps": uncovered,
            "coverage_reasons": ["no_timeline"],
            "points": points,
        }

    all_out_points: list[dict] = []
    covered_out_frames: set[int] = set()
    invalid_mapping_frames: list[int] = []
    reasons: set[str] = set()
    has_unobserved_composite = False

    for clip_num, clip in enumerate(clips, 1):
        c0, c1 = float(clip["out_start"]), float(clip["out_end"])
        if c1 <= cue_start or c0 >= cue_end:
            continue
        n = int(clip.get("frames") or max(1, round((c1 - c0) * fps)))
        out_f0 = int(clip.get("out_frame_start", round((c0 - win_start) * fps)))
        lo, hi = max(0, cue_f0 - out_f0), min(n, cue_f1 - out_f0) - 1
        if lo > hi:
            continue

        def source_number(name, default=None):
            val = clip.get(name, default)
            try:
                return float(val) if not isinstance(val, bool) else math.nan
            except (TypeError, ValueError, OverflowError):
                return math.nan

        src0, src1 = source_number("src_start"), source_number("src_end")
        src_fps = source_number("src_fps", fps)
        retime_mode = str((clip.get("speed_ramp") or {}).get("mode", "constant_1x"))

        comp_type = str((clip.get("composite") or {}).get("type", "single"))
        tr_in_frames = int((clip.get("transition_in") or {}).get("frames", 0))
        if comp_type != "single" and not has_render_tap:
            reasons.add("composite_primary_only_without_render_tap")
            has_unobserved_composite = True
        if tr_in_frames > 0 and not has_render_tap:
            reasons.add("transition_in_present")
            has_unobserved_composite = True

        if not has_render_tap and clip_num < len(clips):
            nxt = clips[clip_num]
            tr = nxt.get("transition_in") or {}
            seam = min(int(tr.get("frames", 0)), n // 2, int(nxt.get("frames", 0)) // 3)
            if tr.get("type") not in (None, "hard_cut") and hi >= n - seam // 2:
                reasons.add("transition_out_present")
                has_unobserved_composite = True

        validated_indices, idx_err = _validate_clip_source_indices(clip, n, src0, src1, src_fps)
        if idx_err is not None:
            reasons.add("invalid_source_indices")
            reasons.add(idx_err)
        elif not has_render_tap and validated_indices is None and (
            clip.get("take_frames", n) != n or retime_mode != "constant_1x"
            or abs((src1 - src0) * src_fps - n) > 0.5
        ):
            reasons.add("estimated_retime")

        for f_local in range(lo, hi + 1):
            out_f = out_f0 + f_local
            covered_out_frames.add(out_f)
            t_song = win_start + out_f / fps
            at_cut = (f_local in (0, 1, n - 2, n - 1)) or (f_local in (lo, hi))
            if idx_err is not None:
                invalid_mapping_frames.append(out_f)
                all_out_points.append({
                    "out_frame": out_f,
                    "song_s": round(t_song, 5),
                    "clip_id": clip.get("clip_id") or f"clip_{clip_num}",
                    "clip_index": clip_num,
                    "src_frame": None,
                    "src_pts_s": None,
                    "retime_mode": retime_mode,
                    "at_cut_edge": at_cut,
                    "mapping_valid": False,
                    "mapping_error": idx_err,
                })
                continue
            if validated_indices is not None:
                src_idx = validated_indices[f_local]
                st = src0 + src_idx / src_fps
            else:
                src_idx = int(round((src1 - src0) * src_fps * f_local / max(1, n)))
                st = src0 + (src1 - src0) * f_local / max(1, n)
            all_out_points.append({
                "out_frame": out_f,
                "song_s": round(t_song, 5),
                "clip_id": clip.get("clip_id") or f"clip_{clip_num}",
                "clip_index": clip_num,
                "src_frame": src_idx,
                "src_pts_s": round(st, 5),
                "retime_mode": retime_mode,
                "at_cut_edge": at_cut,
                "mapping_valid": True,
                "mapping_error": None,
            })

    # One observation per output frame. Ambiguous primary clips have no trustworthy mapping.
    keyed = {}
    for point in all_out_points:
        frame = point["out_frame"]
        if frame in keyed:
            invalid_mapping_frames.append(frame)
            reasons.add("overlapping_output_clips")
            keyed[frame].update(src_frame=None, src_pts_s=None, mapping_valid=False,
                                mapping_error="overlapping_output_clips")
        else:
            keyed[frame] = point
    all_out_points = [keyed[f] for f in sorted(keyed)]
    invalid_mapping_frames = sorted(set(invalid_mapping_frames))
    timeline_missing = [f for f in expected_cue_frames if f not in covered_out_frames]
    timeline_missing_gaps = _compress_frame_gaps(timeline_missing)
    if timeline_missing:
        reasons.add("timeline_incomplete_coverage")

    total_covered = len(all_out_points)
    if total_covered == 0:
        return {
            "sampling_mode": "empty_overlap",
            "fps": fps,
            "observation_scope": "final_composited_tap" if has_render_tap else "primary_source_only",
            "total_output_frames_in_cue": total_cue_frames,
            "timeline_covered_frames": 0,
            "planned_frames": 0,
            "budget_capped": False,
            "full_frame_traversal_complete": False,
            "all_single_frame_flashes_guaranteed": False,
            "timeline_missing_gaps": timeline_missing_gaps,
            "invalid_mapping_frames": [],
            "uncovered_frame_gaps": timeline_missing_gaps,
            "coverage_reasons": sorted(reasons | {"no_overlapping_clip"}),
            "points": [],
        }

    budget_capped = False
    if full_scan:
        if total_covered <= max_frames:
            chosen = all_out_points
            mode = "full_output_frame_scan"
        else:
            chosen = all_out_points[:max_frames]
            budget_capped = True
            mode = "full_output_frame_scan_budget_capped"
            reasons.add("frame_budget_exceeded")
    else:
        chosen_idx: set[int] = set()
        by_clip: dict[int, list[int]] = {}
        for k, pt in enumerate(all_out_points):
            by_clip.setdefault(pt["clip_index"], []).append(k)
        for idxs in by_clip.values():
            m = len(idxs)
            for pick in (0, min(1, m - 1), m // 2, max(0, m - 2), m - 1):
                chosen_idx.add(idxs[pick])
        for target_t in (cue_start + 0.08, cue_start + 0.22, 0.5 * (cue_start + cue_end), cue_end - 0.10):
            best_k = min(range(total_covered), key=lambda k: abs(all_out_points[k]["song_s"] - target_t))
            chosen_idx.add(best_k)
        ordered = sorted(chosen_idx)
        if len(ordered) > max_frames:
            step = len(ordered) / float(max_frames)
            ordered = [ordered[int(i * step)] for i in range(max_frames)]
            budget_capped = True
            reasons.add("frame_budget_exceeded")
        chosen = [all_out_points[k] for k in ordered]
        mode = "full_output_frame_scan" if (len(chosen) == total_cue_frames and not timeline_missing) else "cut_edge_and_envelope_sampled"

    chosen_valid_frames = {pt["out_frame"] for pt in chosen if pt.get("mapping_valid", True)}
    uncovered_gaps = _compress_frame_gaps([f for f in expected_cue_frames if f not in chosen_valid_frames])
    full_traversal = (
        len(uncovered_gaps) == 0
        and len(timeline_missing_gaps) == 0
        and len(invalid_mapping_frames) == 0
        and not budget_capped
    )
    flash_guarantee = bool(
        full_traversal
        and not has_unobserved_composite
        and color_space == "bt709_sdr"
        and "estimated_retime" not in reasons
    )

    return {
        "sampling_mode": mode,
        "fps": fps,
        "observation_scope": "final_composited_tap" if has_render_tap else "primary_source_only",
        "total_output_frames_in_cue": total_cue_frames,
        "timeline_covered_frames": total_covered,
        "planned_frames": len(chosen),
        "budget_capped": budget_capped,
        "full_frame_traversal_complete": full_traversal,
        "all_single_frame_flashes_guaranteed": flash_guarantee,
        "timeline_missing_gaps": timeline_missing_gaps,
        "invalid_mapping_frames": sorted(set(invalid_mapping_frames)),
        "uncovered_frame_gaps": uncovered_gaps,
        "coverage_reasons": sorted(reasons),
        "points": chosen,
    }


# ---------- 8. Shared Cue Aggregator & JSON/CSV Writer ----------

def _resolve_color_space(meta: dict | None) -> tuple[str, list[str]]:
    if not meta:
        return "bt709_sdr", []
    if str(meta.get("color_space", "")).lower() == "unmapped_hdr":
        return "unmapped_hdr", ["unmapped_hdr_color_space"]
    hdr_tags = {"smpte2084", "arib-std-b67", "pq", "hlg", "hdr10", "st2084"}
    if bool(meta.get("is_hdr")) or any(str(meta.get(k, "")).strip().lower() in hdr_tags
                                       for k in ("color_transfer", "transfer", "color_trc", "color_space")):
        # Strict: do NOT assume HDR was tonemapped unless explicitly confirmed True!
        if meta.get("hdr_tonemapped") is True:
            return "bt709_sdr", []
        return "unmapped_hdr", ["unmapped_hdr_color_space"]
    return "bt709_sdr", []


def _cue_has_visible_text(cue: dict) -> bool:
    langs = cue.get("langs") or {}
    if any(str(v).strip() for v in langs.values()):
        return True
    toks = cue.get("tokens") or []
    return any(str(t.get("text", "")).strip() for t in toks)


def _worst_frame_and_region(frames: list[dict], scale_key: str, status_key: str) -> tuple[str, str]:
    rev = [fr for fr in frames if fr.get(status_key) == "review"]
    if not rev:
        return "", ""
    wf = min(
        rev,
        key=lambda f: (
            f[scale_key]["worst_contrast_ratio"]
            if (f.get(scale_key) and f[scale_key].get("worst_contrast_ratio") is not None)
            else 99.0
        ),
    )
    frame_num = str(wf.get("out_frame", ""))
    bad_regs = [r for r in (wf[scale_key]["regions"] if wf.get(scale_key) else []) if r["status"] == "review"]
    note = ""
    if bad_regs:
        br = min(bad_regs, key=lambda r: r["contrast_ratio"])
        lbl = br["text_span"] if br.get("text_span") is not None else br["region_id"]
        note = f"{br['region_kind']}:{lbl}@{br['bbox_canvas']}(CR={br['contrast_ratio']})"
    return frame_num, note


def _aggregate_and_export_review(
    aligned_cues: list[dict],
    per_cue_data: list[tuple[dict, dict, list[dict], list[dict]]],
    *,
    width: int,
    height: int,
    color_space: str,
    full_scan: bool,
    max_frames_per_cue: int,
    min_contrast: float,
    out_dir: Path,
    cache: LocalReadabilityCache,
    observation_scope: str,
    perf_stats: dict,
) -> dict:
    cue_reports: list[dict] = []
    csv_rows: list[dict] = []

    for cue, sched, frame_results, decode_errors in per_cue_data:
        a, b = float(cue["start"]), float(cue["end"])
        fps = float(sched["fps"])
        zone_name = str(cue.get("layout_info", {}).get("layout_zone", ""))
        is_outer_rail = zone_name in ("bottom_cinema", "right_tategaki", "left_tategaki", "top_sky_strip")
        want_occ = bool(cue.get("_diag_want_occ", False))
        has_text = _cue_has_visible_text(cue)

        visible_frames = [fr for fr in frame_results if fr.get("visibility_state") != "not_visible_alpha_zero"]
        invisible_frames = [fr for fr in frame_results if fr.get("visibility_state") == "not_visible_alpha_zero"]
        eval_native = [fr["native"] for fr in visible_frames if fr.get("native") is not None]
        eval_mobile = [fr["mobile_360w"] for fr in visible_frames if fr.get("mobile_360w") is not None]

        review_native = [fr for fr in visible_frames if fr.get("status") == "review"]
        review_mobile = [fr for fr in visible_frames if fr.get("mobile_status") == "review"]
        unknown_native = [fr for fr in visible_frames if fr.get("status") == "unknown"]
        unknown_mobile = [fr for fr in visible_frames if fr.get("mobile_status") == "unknown"]
        decoded_cnt = sum(1 for fr in frame_results if fr.get("decoded_ok"))
        composited_cnt = sum(1 for fr in frame_results if fr.get("full_composite_observed"))

        worst_native_cr = min(
            (x["worst_contrast_ratio"] for x in eval_native if x.get("worst_contrast_ratio") is not None),
            default=None,
        )
        worst_mobile_cr = min(
            (x["worst_contrast_ratio"] for x in eval_mobile if x.get("worst_contrast_ratio") is not None),
            default=None,
        )
        max_aff_ratio_native = max((x["affected_region_ratio"] for x in eval_native), default=0.0)
        max_aff_ratio_mobile = max((x["affected_region_ratio"] for x in eval_mobile), default=0.0)
        box_p10_min = min((x["box_bg_luma"]["p10"] for x in eval_native if x.get("box_bg_luma")), default=None)
        box_p50_med = (
            float(np.median([x["box_bg_luma"]["p50"] for x in eval_native if x.get("box_bg_luma")]))
            if any(x.get("box_bg_luma") for x in eval_native) else None
        )
        box_p90_max = max((x["box_bg_luma"]["p90"] for x in eval_native if x.get("box_bg_luma")), default=None)

        reasons_native: set[str] = set(sched["coverage_reasons"])
        reasons_mobile: set[str] = set(sched["coverage_reasons"])
        for fr in frame_results:
            reasons_native.update(fr.get("reasons") or [])
            reasons_mobile.update(fr.get("mobile_reasons") or [])
        if decode_errors:
            reasons_native.add("decode_failed")
            reasons_mobile.add("decode_failed")
        if not has_text:
            reasons_native.add("blank_text_not_applicable")
            reasons_mobile.add("blank_text_not_applicable")

        restricted_primary_only = (
            "composite_primary_only_without_render_tap" in sched["coverage_reasons"]
            or "transition_in_present" in sched["coverage_reasons"]
            or "transition_out_present" in sched["coverage_reasons"]
        )
        has_gaps = bool(
            sched["uncovered_frame_gaps"]
            or sched["timeline_missing_gaps"]
            or sched["invalid_mapping_frames"]
            or sched["budget_capped"]
            or "no_timeline" in sched["coverage_reasons"]
        )
        observed = {fr["out_frame"] for fr in frame_results if fr.get("decoded_ok")}
        runtime_gaps = _compress_frame_gaps([pt["out_frame"] for pt in sched["points"]
                                             if pt["out_frame"] not in observed])
        incomplete_regions = any(res.get("unmeasured_region_ids") for res in eval_native + eval_mobile)
        flash_guaranteed = bool(
            not runtime_gaps and not incomplete_regions and bool(visible_frames)
            and sched["all_single_frame_flashes_guaranteed"]
            and not decode_errors
            and not unknown_native
            and not unknown_mobile
            and has_text
            and color_space == "bt709_sdr"
        )

        def _decide_cue_status(eval_list, rev_list, unk_list) -> str:
            if not has_text:
                return "not_applicable"
            if not visible_frames:
                return ("not_applicable" if invisible_frames and not has_gaps and not decode_errors
                        and not restricted_primary_only and "estimated_retime" not in sched["coverage_reasons"]
                        else "unknown")
            if rev_list:
                return "review"
            if runtime_gaps or "estimated_retime" in sched["coverage_reasons"]:
                return "unknown"
            if unk_list or not eval_list or decode_errors or sched["budget_capped"] or sched["invalid_mapping_frames"] or sched["timeline_missing_gaps"] or "no_timeline" in sched["coverage_reasons"] or color_space != "bt709_sdr":
                return "unknown"
            if restricted_primary_only:
                return "primary_only_restricted"
            if has_gaps:
                return "sampled_no_risk_found"
            return "pass"

        cue_status_native = _decide_cue_status(eval_native, review_native, unknown_native)
        cue_status_mobile = _decide_cue_status(eval_mobile, review_mobile, unknown_mobile)

        # Do NOT extrapolate uneven sampling ratios into fake full-cue seconds!
        affected_dur_native = round(len(review_native) / fps, 4)
        affected_dur_mobile = round(len(review_mobile) / fps, 4)
        dur_method = "exact_full_frame_count" if flash_guaranteed else "observed_frames_lower_bound_only"

        wf_nat, wr_nat = _worst_frame_and_region(visible_frames, "native", "status")
        wf_mob, wr_mob = _worst_frame_and_region(visible_frames, "mobile_360w", "mobile_status")

        ass_parity_notes: list[str] = []
        if cue.get("layout_info", {}).get("orientation") == "vertical" or cue.get("transform") == "tategaki":
            ass_parity_notes.append("ass_horizontal_fallback_differs_from_pixel_tategaki")
        if want_occ:
            ass_parity_notes.append("ass_has_no_foreground_occlusion_matte")
        if cue.get("transform") in ("arc_up", "arc_down", "wave"):
            ass_parity_notes.append("ass_approximates_curved_path")

        compact_frames = []
        for fr in frame_results:
            cf = dict(fr)
            if cf.get("status") == "pass" and cf.get("native") and len(cf["native"].get("regions") or []) > 24:
                cf["native"] = dict(cf["native"], regions=cf["native"]["regions"][:4], regions_truncated=True)
            if cf.get("mobile_status") == "pass" and cf.get("mobile_360w") and len(cf["mobile_360w"].get("regions") or []) > 24:
                cf["mobile_360w"] = dict(cf["mobile_360w"], regions=cf["mobile_360w"]["regions"][:4], regions_truncated=True)
            compact_frames.append(cf)

        total_cue_f = max(1, sched["total_output_frames_in_cue"])
        cue_rep = {
            "cue_id": cue["id"],
            "start": a,
            "end": b,
            "primary_lang": cue["primary_lang"],
            "languages": sorted((cue.get("langs") or {}).keys()),
            "role": cue.get("role", "lyric"),
            "layout_zone": zone_name,
            "transform": cue.get("transform", "none"),
            "ink_mode": cue.get("ink_mode", "light_on_dark"),
            "occlusion_active": want_occ,
            "observation_scope": sched["observation_scope"],
            "sampling_mode": sched["sampling_mode"],
            "total_output_frames_in_cue": sched["total_output_frames_in_cue"],
            "timeline_covered_frames": sched["timeline_covered_frames"],
            "visible_frames_observed": len(visible_frames),
            "invisible_alpha_zero_frames": len(invisible_frames),
            "frames_evaluated": len(frame_results),
            "frames_decoded": decoded_cnt,
            "composited_frames_observed": composited_cnt,
            "frames_failed": len(decode_errors),
            "coverage_ratio": round(decoded_cnt / float(total_cue_f), 4),
            "full_frame_traversal_complete": bool(sched["full_frame_traversal_complete"] and not decode_errors and not runtime_gaps),
            "all_single_frame_flashes_guaranteed": flash_guaranteed,
            "timeline_missing_gaps": sched["timeline_missing_gaps"],
            "invalid_mapping_frames": sched["invalid_mapping_frames"],
            "uncovered_frame_gaps": sched["uncovered_frame_gaps"],
            "runtime_unobserved_frame_gaps": runtime_gaps,
            "status_native": cue_status_native,
            "status_mobile_360w": cue_status_mobile,
            "worst_contrast_native": worst_native_cr,
            "worst_contrast_mobile_360w": worst_mobile_cr,
            "worst_frame_native": wf_nat,
            "worst_region_native": wr_nat,
            "worst_frame_mobile_360w": wf_mob,
            "worst_region_mobile_360w": wr_mob,
            "max_affected_region_ratio": round(max_aff_ratio_native, 4),
            "max_affected_region_ratio_mobile_360w": round(max_aff_ratio_mobile, 4),
            "affected_frames_native": len(review_native),
            "affected_frames_mobile_360w": len(review_mobile),
            "unknown_frames_native": len(unknown_native),
            "unknown_frames_mobile_360w": len(unknown_mobile),
            "affected_duration_s_est": affected_dur_native,
            "affected_duration_s_mobile_360w_est": affected_dur_mobile,
            "affected_duration_method": dur_method,
            "box_bg_luma_summary": {
                "p10_min": round(box_p10_min, 4) if box_p10_min is not None else None,
                "p50_median": round(box_p50_med, 4) if box_p50_med is not None else None,
                "p90_max": round(box_p90_max, 4) if box_p90_max is not None else None,
                "candidate_signal_only": True,
            },
            "reasons": sorted(reasons_native),
            "reasons_mobile_360w": sorted(reasons_mobile),
            "reading_time_risk": assess_reading_time_risk(
                max(0.0, b - a),
                " ".join(str(v) for v in (cue.get("langs") or {}).values() if v),
                fps=float(sched.get("fps", 24.0) or 24.0),
            ),
            "decode_errors": decode_errors[:16],
            "ass_parity_notes": ass_parity_notes,
            "frames": compact_frames,
        }
        cue_reports.append(cue_rep)

        csv_rows.append({
            "cue_id": cue["id"],
            "start": a,
            "end": b,
            "primary_lang": cue["primary_lang"],
            "languages": "|".join(sorted((cue.get("langs") or {}).keys())),
            "role": cue.get("role", "lyric"),
            "layout_zone": zone_name,
            "ink_mode": cue.get("ink_mode", "light_on_dark"),
            "observation_scope": sched["observation_scope"],
            "sampling_mode": sched["sampling_mode"],
            "frames_evaluated": len(frame_results),
            "visible_frames_observed": len(visible_frames),
            "total_frames_in_cue": sched["total_output_frames_in_cue"],
            "coverage_ratio": cue_rep["coverage_ratio"],
            "flashes_guaranteed": flash_guaranteed,
            "status_native": cue_status_native,
            "status_mobile_360w": cue_status_mobile,
            "worst_contrast_native": worst_native_cr if worst_native_cr is not None else "",
            "worst_contrast_mobile_360w": worst_mobile_cr if worst_mobile_cr is not None else "",
            "max_affected_region_ratio": cue_rep["max_affected_region_ratio"],
            "affected_frames_native": len(review_native),
            "affected_frames_mobile_360w": len(review_mobile),
            "affected_duration_s_est": affected_dur_native,
            "affected_duration_method": dur_method,
            "box_bg_p10_min": cue_rep["box_bg_luma_summary"]["p10_min"] if box_p10_min is not None else "",
            "box_bg_p50_med": cue_rep["box_bg_luma_summary"]["p50_median"] if box_p50_med is not None else "",
            "box_bg_p90_max": cue_rep["box_bg_luma_summary"]["p90_max"] if box_p90_max is not None else "",
            "worst_frame": wf_nat,
            "worst_region": wr_nat,
            "worst_frame_mobile_360w": wf_mob,
            "worst_region_mobile_360w": wr_mob,
            "reasons": "|".join(sorted(reasons_native)),
            "reasons_mobile_360w": "|".join(sorted(reasons_mobile)),
            "ass_parity_notes": "|".join(ass_parity_notes),
        })

    def _count(field: str, val: str) -> int:
        return sum(1 for c in cue_reports if c[field] == val)

    report = {
        "schema": REPORT_SCHEMA,
        "analyzer_version": ANALYZER_VERSION,
        "diagnostic_only": True,
        "mutated_render_or_ink": False,
        "observation_scope": observation_scope,
        "luminance_unit": LUMINANCE_UNIT,
        "grapheme_support_scope": GRAPHEME_SUPPORT_SCOPE,
        "sdr_assumption": True,
        "color_space_evaluated": color_space,
        "min_contrast_ratio": min_contrast,
        "canvas_size": [int(width), int(height)],
        "mobile_check_width": 360,
        "mobile_resample_method": "composite_native_then_full_canvas_phase_box",
        "full_scan_requested": bool(full_scan),
        "max_frames_per_cue": int(max_frames_per_cue),
        "summary": {
            "cue_count": len(cue_reports),
            "native_pass": _count("status_native", "pass"),
            "native_review": _count("status_native", "review"),
            "native_unknown": _count("status_native", "unknown"),
            "native_sampled_no_risk": _count("status_native", "sampled_no_risk_found"),
            "native_primary_only_restricted": _count("status_native", "primary_only_restricted"),
            "native_not_applicable": _count("status_native", "not_applicable"),
            "mobile_360w_pass": _count("status_mobile_360w", "pass"),
            "mobile_360w_review": _count("status_mobile_360w", "review"),
            "mobile_360w_unknown": _count("status_mobile_360w", "unknown"),
            "mobile_360w_sampled_no_risk": _count("status_mobile_360w", "sampled_no_risk_found"),
            "mobile_360w_primary_only_restricted": _count("status_mobile_360w", "primary_only_restricted"),
            "mobile_360w_not_applicable": _count("status_mobile_360w", "not_applicable"),
            "review_cue_ids": [c["cue_id"] for c in cue_reports if c["status_native"] == "review" or c["status_mobile_360w"] == "review"],
            "unknown_cue_ids": [c["cue_id"] for c in cue_reports if c["status_native"] == "unknown" or c["status_mobile_360w"] == "unknown"],
        },
        "performance": perf_stats,
        "cache": cache.stats(),
        "cues": cue_reports,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "local_contrast_review.json"
    csv_path = out_dir / "local_contrast_review.csv"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if csv_rows:
        with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
            w_csv = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
            w_csv.writeheader()
            w_csv.writerows(csv_rows)
    else:
        csv_path.write_text("cue_id,status_native,status_mobile_360w\n", encoding="utf-8-sig")

    return {"json_path": str(json_path), "csv_path": str(csv_path), "report": report}


# ---------- 9. Standalone Runner (with Batched Sequential Decoding & Byte-Bounded Source Cache) ----------

def run_local_contrast_review(
    aligned_cues: list[dict],
    *,
    video_path: Path | None,
    timeline: dict | None,
    ffmpeg: str | None,
    width: int,
    height: int,
    font_map: dict[str, str],
    meta: dict | None,
    enable_occlusion: bool,
    out_dir: Path,
    render_diagnostic_fn,
    fg_mask_fn,
    decode_frame_fn,
    smootherstep_fn,
    full_scan: bool = False,
    max_frames_per_cue: int = DEFAULT_MAX_FRAMES_PER_CUE,
    min_contrast: float = 4.5,
) -> dict:
    """Run opt-in local per-glyph/region contrast review from primary source frames (report-only)."""
    t_start = time.perf_counter()
    cache = LocalReadabilityCache(max_entries=64, max_bytes=32 * 1024 * 1024)
    has_source = bool(video_path and Path(video_path).is_file() and ffmpeg)
    color_space, _ = _resolve_color_space(meta)
    fps = float((timeline or {}).get("fps", 24.0))

    # Byte-bounded source frame LRU (~64 MiB cap so 4K never spikes to 759 MiB!)
    frame_bytes = max(1, int(width) * int(height) * 3)
    max_cached_src_frames = min(32, (64 << 20) // frame_bytes)
    decoded_src_cache: OrderedDict[float, np.ndarray] = OrderedDict()
    decode_calls = 0
    frames_decoded_total = 0

    def _cache_put_src(pts_k: float, fr: np.ndarray) -> None:
        decoded_src_cache[pts_k] = fr
        decoded_src_cache.move_to_end(pts_k)
        while len(decoded_src_cache) > max_cached_src_frames:
            decoded_src_cache.popitem(last=False)

    def _stream_span_ffmpeg(run_pts: list[tuple[dict, float]]):
        """Stream-decode a monotonic span via ONE FFmpeg pipe, keeping <= 1 4K frame in flight."""
        nonlocal decode_calls, frames_decoded_total
        import effects as _fx
        import gpu_shader as _gpu

        pts0 = run_pts[0][1]
        pts1 = run_pts[-1][1]
        span_n = max(1, int(round((pts1 - pts0) * fps)) + 1)
        src_p = Path(video_path)
        meta_eff = meta or _fx.probe_video_meta(ffmpeg, src_p)
        proxy = meta_eff.get("proxy")
        use_hw = bool(meta_eff.get("allow_hw", True))
        start_s = pts0
        if proxy:
            if not proxy["start"] <= start_s < proxy["end"] or start_s + (span_n - 1) / fps >= proxy["end"]:
                for pt, kp in run_pts:
                    fr, err, exc_msg = _get_source_frame(kp)
                    yield (pt, fr, err, exc_msg)
                return
            src_p, start_s = proxy["path"], start_s - proxy["start"]
            meta_eff = {"is_hdr": False, "width": proxy["width"], "height": proxy["height"]}
            use_hw = False
        dur_s = (span_n + 3) / max(1.0, fps)
        vf = f"fps={fps:.6f}," + _fx.build_scale_tonemap_vf(meta_eff, width, height)
        hw_args: list[str] = []
        if use_hw and max(meta_eff.get("width", 0), meta_eff.get("height", 0)) >= 640:
            hw_args = list((_gpu.detect_hw_pipeline(ffmpeg).get("hw_decode_args")) or [])

        def _make_cmd(extra_hw: list[str]) -> list[str]:
            if start_s > 1.2:
                pre = max(0.0, start_s - 0.6)
                fine = start_s - pre
                return [
                    ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-protocol_whitelist", "file,pipe",
                    *extra_hw, "-ss", f"{pre:.5f}", "-i", str(src_p.resolve()),
                    "-ss", f"{fine:.5f}", "-t", f"{dur_s:.5f}",
                    "-map", "0:V:0", "-an", "-sn", "-dn", "-vf", vf,
                    "-frames:v", str(span_n), "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
                ]
            return [
                ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-protocol_whitelist", "file,pipe",
                *extra_hw, "-i", str(src_p.resolve()),
                "-ss", f"{max(0.0, start_s):.5f}", "-t", f"{dur_s:.5f}",
                "-map", "0:V:0", "-an", "-sn", "-dn", "-vf", vf,
                "-frames:v", str(span_n), "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
            ]

        # Build index -> list of (pt, key_pts) needed from this sequential pipe
        needed: dict[int, list[tuple[dict, float]]] = {}
        for pt, kp in run_pts:
            idx = max(0, min(span_n - 1, int(round((kp - pts0) * fps))))
            needed.setdefault(idx, []).append((pt, kp))

        # Try HW pipe first if available, else CPU pipe; yield frames sequentially without storing whole span in RAM!
        attempts = [hw_args, []] if hw_args else [[]]
        for att_i, extra_hw in enumerate(attempts):
            decode_calls += 1
            try:
                proc = sp.Popen(_make_cmd(extra_hw), stdout=sp.PIPE, stderr=sp.DEVNULL)
            except OSError:
                if att_i + 1 < len(attempts):
                    continue
                for pt, kp in run_pts:
                    yield (pt, *_get_source_frame(kp))
                return
            delivered = 0
            yielded_pts: set[int] = set()
            try:
                assert proc.stdout is not None
                for f_idx in range(span_n):
                    try:
                        buf = proc.stdout.read(frame_bytes)
                    except OSError:
                        break
                    if len(buf) < frame_bytes:
                        break
                    frames_decoded_total += 1
                    if f_idx in needed:
                        fr = np.frombuffer(buf, dtype=np.uint8).reshape(height, width, 3)
                        for pt, kp in needed[f_idx]:
                            _cache_put_src(kp, fr)
                            delivered += 1
                            yielded_pts.add(id(pt))
                            yield (pt, fr, None, None)
            finally:
                try:
                    if proc.stdout:
                        proc.stdout.close()
                except OSError:
                    pass
                try:
                    proc.terminate()
                    proc.wait(timeout=5)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
            if delivered == len(run_pts):
                return
            if delivered == 0 and att_i == 0 and len(attempts) > 1:
                continue
            # Partial shortfall: fall back per remaining point so exact error localizes cleanly
            for pt, kp in run_pts:
                if id(pt) not in yielded_pts:
                    fr, err, exc_msg = _get_source_frame(kp)
                    yield (pt, fr, err, exc_msg)
            return

    def _iter_cue_points_with_frames(points: list[dict], has_text: bool):
        """Yield (pt, frame_rgb, err, exc_msg) in schedule order using streaming sequential spans."""
        can_stream = (
            has_source and has_text
            and getattr(decode_frame_fn, "__name__", "") == "decode_frames_rgb24"
        )
        i = 0
        n_pts = len(points)
        while i < n_pts:
            pt = points[i]
            if not has_text or not pt.get("mapping_valid", True) or pt.get("src_pts_s") is None:
                yield (pt, None, None, None)
                i += 1
                continue
            kp = round(float(pt["src_pts_s"]), 5)
            if not can_stream or kp in decoded_src_cache:
                fr, err, exc_msg = _get_source_frame(kp)
                yield (pt, fr, err, exc_msg)
                i += 1
                continue
            # Collect monotonic non-decreasing span up to 160 source frames (~6.67s @ 24fps) with gap <= 0.75s
            run: list[tuple[dict, float]] = [(pt, kp)]
            j = i + 1
            while j < n_pts:
                pt_j = points[j]
                if not pt_j.get("mapping_valid", True) or pt_j.get("src_pts_s") is None:
                    break
                kp_j = round(float(pt_j["src_pts_s"]), 5)
                offset = (kp_j - kp) * fps
                if pt_j.get("clip_index") != pt.get("clip_index") or abs(offset - round(offset)) > 1e-5 * fps + 1e-6:
                    break
                if kp_j < run[-1][1] - 1e-5 or (kp_j - run[-1][1]) > 0.75:
                    break
                if int(round((kp_j - run[0][1]) * fps)) + 1 > 160:
                    break
                run.append((pt_j, kp_j))
                j += 1
            if len(run) >= 2 and (run[-1][1] - run[0][1]) > 1e-4:
                yield from _stream_span_ffmpeg(run)
                i = j
            else:
                fr, err, exc_msg = _get_source_frame(kp)
                yield (pt, fr, err, exc_msg)
                i += 1

    def _get_source_frame(src_pts_s: float) -> tuple[np.ndarray | None, str | None, str | None]:
        nonlocal decode_calls, frames_decoded_total
        if not has_source:
            return None, "no_background", None
        key_pts = round(float(src_pts_s), 5)
        if key_pts in decoded_src_cache:
            decoded_src_cache.move_to_end(key_pts)
            return decoded_src_cache[key_pts], None, None
        try:
            decode_calls += 1
            arr = decode_frame_fn(
                ffmpeg, Path(video_path), key_pts, 1, fps, width, height, meta,
                use_hw_decode=(meta or {}).get("allow_hw", True),
            )
            fr = arr[0]
            frames_decoded_total += 1
            _cache_put_src(key_pts, fr)
            return fr, None, None
        except (ValueError, OSError, sp.SubprocessError, IndexError, RuntimeError) as exc:
            return None, "decode_failed", str(exc)

    per_cue_data: list[tuple[dict, dict, list[dict], list[dict]]] = []
    for cue in aligned_cues:
        a, b = float(cue["start"]), float(cue["end"])
        sched = plan_cue_review_schedule(
            timeline, a, b, full_scan=full_scan, max_frames=max_frames_per_cue,
            has_render_tap=False, color_space=color_space,
        )
        zone_name = str(cue.get("layout_info", {}).get("layout_zone", ""))
        is_outer_rail = zone_name in ("bottom_cinema", "right_tategaki", "left_tategaki", "top_sky_strip")
        want_occ = bool(enable_occlusion and cue.get("occlusion_active") and not is_outer_rail)
        cue_copy = dict(cue, _diag_want_occ=want_occ)
        has_text = _cue_has_visible_text(cue)

        frame_results: list[dict] = []
        decode_errors: list[dict] = []
        prev_rgb: np.ndarray | None = None

        for pt, frame_rgb, err, exc_msg in _iter_cue_points_with_frames(sched["points"], has_text):
            t_abs = float(pt["song_s"])
            fade_in = min(1.0, max(0.0, (t_abs - a) / 0.18))
            fade_out = min(1.0, max(0.0, (b - t_abs) / 0.22))
            env_alpha = float(smootherstep_fn(fade_in) * smootherstep_fn(fade_out))
            phase = "fade_in" if fade_in < 0.99 else ("fade_out" if fade_out < 0.99 else "hold")

            if not pt.get("mapping_valid", True) or pt.get("src_pts_s") is None:
                m_err = pt.get("mapping_error") or "invalid_source_mapping"
                frame_results.append({
                    **pt, "phase": phase, "env_alpha": round(env_alpha, 4),
                    "visibility_state": "invalid_mapping",
                    "decoded_ok": False, "full_composite_observed": False,
                    "status": "unknown", "mobile_status": "unknown",
                    "reasons": [m_err], "mobile_reasons": [m_err],
                    "native": None, "mobile_360w": None,
                })
                continue

            if not has_text:
                frame_results.append({
                    **pt, "phase": phase, "env_alpha": round(env_alpha, 4),
                    "visibility_state": "not_applicable_blank_text",
                    "decoded_ok": False, "full_composite_observed": False,
                    "status": "not_applicable", "mobile_status": "not_applicable",
                    "reasons": ["blank_text_not_applicable"], "mobile_reasons": ["blank_text_not_applicable"],
                    "native": None, "mobile_360w": None,
                })
                continue

            if frame_rgb is None:
                if err == "decode_failed":
                    decode_errors.append({
                        "file": str(video_path) if video_path else None,
                        "out_frame": pt.get("out_frame"),
                        "src_pts_s": pt.get("src_pts_s"),
                        "error": exc_msg or err,
                    })
                frame_results.append({
                    **pt, "phase": phase, "env_alpha": round(env_alpha, 4),
                    "visibility_state": err or "missing_background",
                    "decoded_ok": False, "full_composite_observed": False,
                    "status": "unknown", "mobile_status": "unknown",
                    "reasons": [err or "missing_background"], "mobile_reasons": [err or "missing_background"],
                    "native": None, "mobile_360w": None,
                })
                continue

            if env_alpha <= 0.01:
                frame_results.append({
                    **pt, "phase": phase, "env_alpha": round(env_alpha, 4),
                    "visibility_state": "not_visible_alpha_zero",
                    "decoded_ok": True, "full_composite_observed": False,
                    "status": "not_applicable", "mobile_status": "not_applicable",
                    "reasons": ["not_visible_alpha_zero"], "mobile_reasons": ["not_visible_alpha_zero"],
                    "native": None, "mobile_360w": None,
                })
                prev_rgb = frame_rgb
                continue

            diag_pack = render_diagnostic_fn(cue, t_abs, width, height, font_map, override_env_alpha=1.0)
            fg_matte = None
            if want_occ and fg_mask_fn is not None:
                matte, conf = fg_mask_fn(frame_rgb, prev_rgb)
                if conf >= 0.42:
                    fg_matte = matte
            dy = compute_lyric_vertical_offset(cue, t_abs, height, smootherstep_fn)

            ev = evaluate_overlay_on_frame(
                frame_rgb,
                diag_pack["composed_rgba"],
                diag_pack["bbox"],
                ink_mode=str(cue.get("ink_mode", "light_on_dark")),
                env_alpha=env_alpha,
                regions=diag_pack["regions"],
                core_rgba=diag_pack["core_rgba"],
                outline_rgba=diag_pack["outline_rgba"],
                shadow_rgba=diag_pack["shadow_rgba"],
                fg_matte=fg_matte,
                dy_offset=dy,
                min_contrast=min_contrast,
                color_space=color_space,
                phase=phase,
                mobile_width=360,
                cache=cache,
            )
            frame_results.append({
                **pt,
                "phase": phase,
                "env_alpha": round(env_alpha, 4),
                "dy_offset_px": round(dy, 3),
                "visibility_state": "visible",
                "decoded_ok": True,
                "full_composite_observed": False,
                **ev,
            })
            prev_rgb = frame_rgb

        per_cue_data.append((cue_copy, sched, frame_results, decode_errors))

    perf_stats = {
        "elapsed_s": round(time.perf_counter() - t_start, 4),
        "decode_calls": decode_calls,
        "frames_decoded_total": frames_decoded_total,
        "source_cache_max_frames": max_cached_src_frames,
    }
    return _aggregate_and_export_review(
        aligned_cues, per_cue_data,
        width=width, height=height, color_space=color_space,
        full_scan=full_scan, max_frames_per_cue=max_frames_per_cue,
        min_contrast=min_contrast, out_dir=out_dir, cache=cache,
        observation_scope="primary_source_only", perf_stats=perf_stats,
    )


# ---------- 10. Real Render-Tap Observer (Zero Extra Decoding, Observes Final Split/Transition Composite!) ----------

class LocalContrastRenderTap:
    """Diagnostic observer tapped directly into editor.py's stream_master / lyric compositor.

    Observes the EXACT pre-lyric composited frame (including split screens, transitions, and lighting_fx),
    the EXACT post-lyric composited frame, and the EXACT vertical drift/bounce dy and foreground matte,
    without mutating a single rendered pixel or spawning extra FFmpeg decoders.
    """

    def __init__(
        self,
        aligned_cues: list[dict],
        *,
        timeline: dict,
        width: int,
        height: int,
        font_map: dict[str, str],
        meta: dict | None,
        enable_occlusion: bool,
        out_dir: Path,
        render_diagnostic_fn,
        smootherstep_fn,
        full_scan: bool = False,
        max_frames_per_cue: int = DEFAULT_MAX_FRAMES_PER_CUE,
        min_contrast: float = 4.5,
    ):
        self.t_start = time.perf_counter()
        self.aligned_cues = aligned_cues
        self.timeline = timeline
        self.width = int(width)
        self.height = int(height)
        self.font_map = font_map
        self.color_space, _ = _resolve_color_space(meta)
        self.enable_occlusion = bool(enable_occlusion)
        self.out_dir = Path(out_dir)
        self.render_diagnostic_fn = render_diagnostic_fn
        self.smootherstep_fn = smootherstep_fn
        self.full_scan = bool(full_scan)
        self.max_frames_per_cue = int(max_frames_per_cue)
        self.min_contrast = float(min_contrast)
        self.cache = LocalReadabilityCache(max_entries=64, max_bytes=32 * 1024 * 1024)

        self._schedules: dict[int, dict] = {}
        self._wanted_by_frame: dict[int, list[tuple[int, dict]]] = {}
        self._results_by_cue: dict[int, dict[int, dict]] = {}
        self._tapped_frames = 0

        for c_idx, cue in enumerate(aligned_cues):
            a, b = float(cue["start"]), float(cue["end"])
            sched = plan_cue_review_schedule(
                timeline, a, b, full_scan=self.full_scan, max_frames=self.max_frames_per_cue,
                has_render_tap=True, color_space=self.color_space,
            )
            self._schedules[c_idx] = sched
            self._results_by_cue[c_idx] = {}
            for pt in sched["points"]:
                of = int(pt["out_frame"])
                self._wanted_by_frame.setdefault(of, []).append((c_idx, pt))

    def observe_frame(
        self,
        out_frame: int,
        pre_lyric_rgb: np.ndarray,
        post_lyric_rgb: np.ndarray,
        t_abs: float,
        cue_runtime_state: dict[int, dict] | None = None,
    ) -> None:
        targets = self._wanted_by_frame.get(int(out_frame))
        if not targets:
            return
        self._tapped_frames += 1
        rt_map = cue_runtime_state or {}
        for c_idx, pt in targets:
            cue = self.aligned_cues[c_idx]
            a, b = float(cue["start"]), float(cue["end"])
            fade_in = min(1.0, max(0.0, (t_abs - a) / 0.18))
            fade_out = min(1.0, max(0.0, (b - t_abs) / 0.22))
            env_alpha = float(self.smootherstep_fn(fade_in) * self.smootherstep_fn(fade_out))
            phase = "fade_in" if fade_in < 0.99 else ("fade_out" if fade_out < 0.99 else "hold")

            if not _cue_has_visible_text(cue):
                self._results_by_cue[c_idx][int(out_frame)] = {
                    **pt, "phase": phase, "env_alpha": round(env_alpha, 4),
                    "visibility_state": "not_applicable_blank_text",
                    "decoded_ok": True, "full_composite_observed": True,
                    "status": "not_applicable", "mobile_status": "not_applicable",
                    "reasons": ["blank_text_not_applicable"], "mobile_reasons": ["blank_text_not_applicable"],
                    "native": None, "mobile_360w": None,
                }
                continue

            if env_alpha <= 0.01:
                self._results_by_cue[c_idx][int(out_frame)] = {
                    **pt, "phase": phase, "env_alpha": round(env_alpha, 4),
                    "visibility_state": "not_visible_alpha_zero",
                    "decoded_ok": True, "full_composite_observed": True,
                    "status": "not_applicable", "mobile_status": "not_applicable",
                    "reasons": ["not_visible_alpha_zero"], "mobile_reasons": ["not_visible_alpha_zero"],
                    "native": None, "mobile_360w": None,
                }
                continue

            rt = rt_map.get(id(cue)) or {}
            dy = float(rt.get("dy", compute_lyric_vertical_offset(cue, t_abs, self.height, self.smootherstep_fn)))
            fg_matte = rt.get("fg_matte")
            diag_pack = self.render_diagnostic_fn(cue, t_abs, self.width, self.height, self.font_map, override_env_alpha=1.0)
            ev = evaluate_overlay_on_frame(
                pre_lyric_rgb,
                diag_pack["composed_rgba"],
                diag_pack["bbox"],
                ink_mode=str(cue.get("ink_mode", "light_on_dark")),
                env_alpha=env_alpha,
                regions=diag_pack["regions"],
                core_rgba=diag_pack["core_rgba"],
                outline_rgba=diag_pack["outline_rgba"],
                shadow_rgba=diag_pack["shadow_rgba"],
                fg_matte=fg_matte,
                dy_offset=dy,
                composited_frame_rgb=post_lyric_rgb,
                min_contrast=self.min_contrast,
                color_space=self.color_space,
                phase=phase,
                mobile_width=360,
                cache=self.cache,
            )
            self._results_by_cue[c_idx][int(out_frame)] = {
                **pt,
                "phase": phase,
                "env_alpha": round(env_alpha, 4),
                "dy_offset_px": round(dy, 3),
                "visibility_state": "visible",
                "decoded_ok": True,
                "full_composite_observed": True,
                **ev,
            }

    def finalize(self) -> dict:
        per_cue_data: list[tuple[dict, dict, list[dict], list[dict]]] = []
        for c_idx, cue in enumerate(self.aligned_cues):
            sched = self._schedules[c_idx]
            zone_name = str(cue.get("layout_info", {}).get("layout_zone", ""))
            is_outer_rail = zone_name in ("bottom_cinema", "right_tategaki", "left_tategaki", "top_sky_strip")
            want_occ = bool(self.enable_occlusion and cue.get("occlusion_active") and not is_outer_rail)
            cue_copy = dict(cue, _diag_want_occ=want_occ)
            frame_results: list[dict] = []
            missing_tap: list[dict] = []
            obs_map = self._results_by_cue[c_idx]
            for pt in sched["points"]:
                of = int(pt["out_frame"])
                if of in obs_map:
                    frame_results.append(obs_map[of])
                else:
                    missing_tap.append({"out_frame": of, "error": "frame_not_observed_in_render_tap"})
                    frame_results.append({
                        **pt, "phase": "unknown", "env_alpha": 0.0,
                        "visibility_state": "tap_missed",
                        "decoded_ok": False, "full_composite_observed": False,
                        "status": "unknown", "mobile_status": "unknown",
                        "reasons": ["render_tap_frame_not_observed"],
                        "mobile_reasons": ["render_tap_frame_not_observed"],
                        "native": None, "mobile_360w": None,
                    })
            per_cue_data.append((cue_copy, sched, frame_results, missing_tap))

        perf_stats = {
            "elapsed_s": round(time.perf_counter() - self.t_start, 4),
            "decode_calls": 0,
            "frames_decoded_total": 0,
            "render_tap_frames_observed": self._tapped_frames,
        }
        return _aggregate_and_export_review(
            self.aligned_cues, per_cue_data,
            width=self.width, height=self.height, color_space=self.color_space,
            full_scan=self.full_scan, max_frames_per_cue=self.max_frames_per_cue,
            min_contrast=self.min_contrast, out_dir=self.out_dir, cache=self.cache,
            observation_scope="final_composited_tap", perf_stats=perf_stats,
        )


# ---------- 10. Group B Helpers: Grapheme Fragment Aggregation & Reading-Time Risk (v1.7.0-rc.1) ----------

def aggregate_grapheme_fragments(region_reports: list[dict], *, min_significant_px: int = 3) -> dict:
    """Aggregate fragmented strokes per grapheme cluster so a 1-2px AA speck cannot hijack cue verdict.

    - Groups by (lang, line_role, cluster_index) when cluster_index is present; otherwise groups by region_id.
    - Separates tiny antialiasing specks (< min_significant_px) from primary strokes so neither a single
      lucky pixel passes a failing grapheme nor a tiny detached AA dot alone fails a solid grapheme.
    """
    groups: dict[tuple, list[dict]] = {}
    for r in region_reports:
        if r.get("cluster_index") is not None:
            key = ("cluster", r.get("lang"), r.get("line_role"), int(r["cluster_index"]))
        else:
            key = ("region", r.get("region_id"))
        groups.setdefault(key, []).append(r)

    aggregated: list[dict] = []
    any_review = False
    any_unknown = False
    for key, parts in groups.items():
        total_px = sum(int(p.get("core_pixels", 0)) for p in parts)
        sig_parts = [p for p in parts if int(p.get("core_pixels", 0)) >= min_significant_px]
        tiny_parts = [p for p in parts if int(p.get("core_pixels", 0)) < min_significant_px]
        eval_parts = sig_parts if sig_parts else parts

        # Area-weighted contrast & worst significant contrast (prevents 1 bright dot from masking dark glyph!)
        crs = [float(p["contrast_ratio"]) for p in eval_parts if p.get("contrast_ratio") is not None]
        worst_cr = round(min(crs), 2) if crs else None
        statuses = [p.get("status", "unknown") for p in eval_parts]
        cats = sorted({p.get("failure_category", "none") for p in eval_parts if p.get("failure_category", "none") != "none"})
        if not sig_parts and tiny_parts:
            grp_status = "unknown"
            cats = sorted(set(cats) | {"unmeasurable"})
        elif any(s == "review" for s in statuses):
            grp_status = "review"
        elif any(s == "unknown" for s in statuses):
            grp_status = "unknown"
        else:
            grp_status = "pass"

        if grp_status == "review":
            any_review = True
        elif grp_status == "unknown":
            any_unknown = True

        x0 = min(int(p["bbox_canvas"][0]) for p in parts)
        y0 = min(int(p["bbox_canvas"][1]) for p in parts)
        x1 = max(int(p["bbox_canvas"][2]) for p in parts)
        y1 = max(int(p["bbox_canvas"][3]) for p in parts)
        aggregated.append({
            "group_key": list(key),
            "text_span": parts[0].get("text_span"),
            "fragment_count": len(parts),
            "significant_fragment_count": len(sig_parts),
            "ignored_tiny_aa_fragments": len(tiny_parts) if sig_parts else 0,
            "total_core_pixels": total_px,
            "bbox_canvas": [x0, y0, x1, y1],
            "worst_contrast_ratio": worst_cr,
            "status": grp_status,
            "failure_categories": cats,
        })

    overall = "unknown" if not aggregated else ("review" if any_review else ("unknown" if any_unknown else "pass"))
    return {
        "schema": "grapheme_fragment_aggregation.v1",
        "grapheme_count": len(aggregated),
        "overall_status": overall,
        "graphemes": aggregated,
    }


def assess_reading_time_risk(cue_duration_s: float, text: str, *, fps: float = 24.0) -> dict:
    """Assess human reading-time risk separately from static frame contrast.

    High static contrast NEVER implies an 83ms (2-frame) flash caption is human-readable.
    """
    dur = max(0.0, float(cue_duration_s))
    clusters = [g for g in split_grapheme_clusters(text or "") if g.strip()]
    n_clusters = len(clusters)
    cjk_count = sum(
        1 for g in clusters
        if any("\u3000" <= ch <= "\u9fff" or "\uf900" <= ch <= "\ufaff" for ch in g)
    )
    frames_est = int(round(dur * float(fps))) if fps > 0 else 0
    if n_clusters == 0:
        return {
            "status": "not_applicable",
            "reasons": ["blank_text_not_applicable"],
            "cue_duration_s": round(dur, 4),
            "frames_est": frames_est,
            "grapheme_count": 0,
            "chars_per_sec": 0.0,
            "note": "Reading-time risk is evaluated independently of static luminance contrast.",
        }
    cps = n_clusters / max(1e-6, dur)
    max_cps = 14.0 if cjk_count >= max(1, n_clusters // 2) else 24.0
    reasons: list[str] = []
    if dur < 0.35 or frames_est < 8:
        reasons.append("short_exposure_reading_risk")
    if cps > max_cps:
        reasons.append("reading_speed_too_fast")
    return {
        "status": "review" if reasons else "pass",
        "reasons": reasons,
        "cue_duration_s": round(dur, 4),
        "frames_est": frames_est,
        "grapheme_count": n_clusters,
        "cjk_grapheme_count": cjk_count,
        "chars_per_sec": round(cps, 2),
        "recommended_max_cps": max_cps,
        "independent_of_static_contrast": True,
        "note": "Static contrast pass does not override short-exposure reading-time risk.",
    }
