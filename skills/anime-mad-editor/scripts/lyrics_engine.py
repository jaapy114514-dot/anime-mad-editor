"""Anime MAD Editor v1.6.0 — Kinetic lyrics with sampled layout and legibility checks.

Score up to four primary backgrounds per cue, report missing clips and
choose one stable ink treatment. Saliency, audio alignment and contrast
are estimates. Verify timing and glyph placement on the final render.
"""
from bisect import bisect_left, bisect_right
import csv
import json
import math
from pathlib import Path
import re
import subprocess as sp

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import effects
import fonts_license
import gpu_shader
import local_readability


# Authentic vertical punctuation mapping for Japanese/Chinese Tategaki (縦書き)
VERTICAL_PUNCT_MAP = {
    "ー": "｜", "—": "｜", "―": "｜", "-": "｜", "～": "⌇", "〜": "⌇",
    "…": "⋮", "「": "﹁", "」": "﹂", "『": "﹃", "』": "﹄",
    "（": "︵", "）": "︶", "(": "︵", ")": "︶", "【": "︻", "】": "︼",
    "《": "︽", "》": "︾", "、": "︑", "。": "︒",
}


# ---------- 1. Multilingual Parsing & Script Classification ----------

def detect_line_lang(text: str) -> str:
    """Classify one lyric line as 'ja', 'zh', or 'en' from Unicode character blocks."""
    has_kana = any(("\u3040" <= c <= "\u30ff") or ("\u31f0" <= c <= "\u31ff") for c in text)
    if has_kana:
        return "ja"
    cjk_count = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
    latin_count = sum(1 for c in text if ("a" <= c.lower() <= "z"))
    if cjk_count >= max(1, latin_count // 2):
        return "zh"
    return "en"


def _parse_ts(ts: str) -> float:
    ts = ts.strip().replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600.0 + int(parts[1]) * 60.0 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60.0 + float(parts[1])
    return float(ts)


def _tokenize_for_alignment(text: str, lang: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if lang == "en":
        tokens = re.findall(r"\S+\s*", text)
        return tokens or [text]
    tokens = re.findall(r"[A-Za-z0-9']+|\s+|.", text)
    return [t for t in tokens if t]


def parse_lyrics_file(path: Path) -> list[dict]:
    """Parse JSON, Enhanced/Standard LRC, or multilingual SRT into normalized lyric cue dicts."""
    p = Path(path)
    raw = p.read_text(encoding="utf-8-sig")
    ext = p.suffix.lower()

    if ext == ".json":
        data = json.loads(raw)
        items = data.get("cues", data) if isinstance(data, dict) else data
        cues = []
        for idx, it in enumerate(items, 1):
            start = float(it["start"])
            end = float(it["end"])
            if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
                raise ValueError(f"Invalid lyric time at cue {idx}")
            langs = {}
            for lk in ("ja", "zh", "en"):
                if it.get(lk):
                    langs[lk] = str(it[lk]).strip()
            if not langs and it.get("text"):
                lk = detect_line_lang(str(it["text"]))
                langs[lk] = str(it["text"]).strip()
            if not langs:
                continue
            primary_lang = it.get("primary_lang") or next((k for k in ("ja", "zh", "en") if k in langs), "zh")
            if primary_lang not in langs:
                raise ValueError(f"Missing primary language at cue {idx}")
            overrides = {}
            for field, lo, hi in (("font_weight", 100, 900), ("stroke_width", 1, 8), ("font_scale_pct", 100, 135)):
                if field in it:
                    if type(it[field]) is not int or not lo <= it[field] <= hi:
                        raise ValueError(f"Invalid {field} for cue {idx}")
                    overrides[field] = it[field]
            for field in ("locked", "user_locked", "artistic_expression_protected", "intentional_negative_space"):
                if it.get(field):
                    overrides[field] = True
            cues.append({
                **overrides,
                "id": it.get("id", idx),
                "start": round(start, 4),
                "end": round(end, 4),
                "langs": langs,
                "primary_lang": primary_lang,
                "words": it.get("words") or [],
                "transform": str(it.get("transform", "auto")),
                "occlude": bool(it.get("occlude", False)),
                "layout": str(it.get("layout", "auto")),
                "role": str(it.get("role", "lyric")),
            })
        if any(type(c["id"]) not in (str, int) or not str(c["id"]).strip() for c in cues) or len({str(c["id"]) for c in cues}) != len(cues):
            raise ValueError("Missing or duplicate cue ID")
        return sorted(cues, key=lambda c: c["start"])

    if ext == ".srt":
        blocks = re.split(r"\r?\n\s*\r?\n", raw.strip())
        cues = []
        for idx, blk in enumerate(blocks, 1):
            lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
            if len(lines) < 2:
                continue
            ts_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), -1)
            if ts_idx < 0:
                continue
            a_str, b_str = lines[ts_idx].split("-->", 1)
            start, end = _parse_ts(a_str), _parse_ts(b_str.split()[0])
            if end <= start:
                continue
            text_lines = lines[ts_idx + 1:]
            langs = {}
            for tl in text_lines:
                lk = detect_line_lang(tl)
                langs[lk] = (langs[lk] + " " + tl) if lk in langs else tl
            if not langs:
                continue
            primary = next((k for k in ("ja", "zh", "en") if k in langs), "zh")
            cues.append({
                "id": idx, "start": round(start, 4), "end": round(end, 4),
                "langs": langs, "primary_lang": primary, "words": [],
                "transform": "auto", "occlude": False, "layout": "auto", "role": "lyric",
            })
        return sorted(cues, key=lambda c: c["start"])

    # LRC / Enhanced LRC
    grouped: list[tuple[float, str, list[dict]]] = []
    for ln in raw.splitlines():
        m_tags = list(re.finditer(r"\[(\d{1,2}:\d{2}(?:\.\d{1,3})?)\]", ln))
        if not m_tags:
            continue
        body = ln[m_tags[-1].end():].strip()
        if not body:
            continue
        w_matches = list(re.finditer(r"<(\d{1,2}:\d{2}(?:\.\d{1,3})?)>([^<]+)", body))
        words = []
        if w_matches:
            plain = ""
            for wi, wm in enumerate(w_matches):
                wt0 = _parse_ts(wm.group(1))
                wtxt = wm.group(2)
                wt1 = _parse_ts(w_matches[wi + 1].group(1)) if wi + 1 < len(w_matches) else (wt0 + 0.35)
                words.append({"text": wtxt, "start": round(wt0, 4), "end": round(wt1, 4)})
                plain += wtxt
            body = plain.strip()
        for mt in m_tags:
            shift = _parse_ts(mt.group(1)) - _parse_ts(m_tags[0].group(1))
            grouped.append((_parse_ts(mt.group(1)), body, [
                dict(t, start=t["start"]+shift, end=t["end"]+shift) for t in words]))

    grouped.sort(key=lambda x: x[0])
    merged: list[dict] = []
    for t0, text, words in grouped:
        lk = detect_line_lang(text)
        if merged and abs(t0 - merged[-1]["start"]) <= 0.03 and lk not in merged[-1]["langs"]:
            merged[-1]["langs"][lk] = text
            if words and not merged[-1]["words"]:
                merged[-1]["words"] = words
                merged[-1]["primary_lang"] = lk
        else:
            merged.append({
                "id": len(merged) + 1, "start": round(t0, 4), "end": round(t0 + 3.2, 4),
                "langs": {lk: text}, "primary_lang": lk, "words": words,
                "transform": "auto", "occlude": False, "layout": "auto", "role": "lyric",
            })
    for i in range(len(merged) - 1):
        next_start = merged[i+1]["start"]
        if next_start > merged[i]["start"]:
            merged[i]["end"] = min(merged[i]["end"]+2.3, next_start)
    return merged


# ---------- 2. Audio Energy Alignment, Volume Font Size & Drum Weight ----------

def _extract_audio_vocal_envelope(music_data: dict, audio_path: Path | None, ffmpeg: str | None,
                                  win_start: float, win_end: float) -> tuple[np.ndarray, float, float]:
    if audio_path and Path(audio_path).is_file() and ffmpeg:
        sr = 16000
        dur = max(0.01, win_end - win_start)
        cmd = [
            ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-protocol_whitelist", "file,pipe",
            "-ss", f"{max(0.0, win_start):.4f}", "-t", f"{dur:.4f}", "-i", str(Path(audio_path).resolve()),
            "-map", "0:a:0", "-vn", "-af", "highpass=f=150,lowpass=f=4200",
            "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
        ]
        raw = sp.check_output(cmd)
        sig = np.frombuffer(raw, dtype="<f4")
        if len(sig) >= 320:
            hop = 160
            n_bins = max(1, len(sig) // hop)
            trimmed = sig[: n_bins * hop].reshape(n_bins, hop)
            rms = np.sqrt(np.mean(trimmed * trimmed, axis=1)).astype(np.float32)
            p95 = float(np.percentile(rms, 95)) + 1e-6
            return np.clip(rms / p95, 0.0, 1.0), win_start, hop / float(sr)

    spec = music_data.get("spectrum") or []
    if spec:
        t0, t1 = float(spec[0][0]), float(spec[-1][0])
        step = (t1 - t0) / max(1, len(spec) - 1) if len(spec) > 1 else 0.05
        vals = [10.0 ** (max(-80.0, 0.5 * (float(r[4]) + float(r[5])) if len(r) >= 6 else float(r[1])) / 20.0) for r in spec]
        arr = np.asarray(vals, dtype=np.float32)
        return np.clip(arr / (float(np.percentile(arr, 95)) + 1e-6), 0.0, 1.0), t0, max(0.01, step)

    return np.full(100, 0.5, dtype=np.float32), win_start, max(0.01, (win_end - win_start) / 100.0)


def align_and_modulate_cues(cues: list[dict], music_data: dict, audio_path: Path | None = None,
                            ffmpeg: str | None = None, win_start: float = 0.0,
                            win_end: float = 600.0, base_font_px: int = 44) -> list[dict]:
    """Perform character/word time alignment, volume-driven font size, and drum-driven font weight."""
    rms_env, env_t0, env_step = _extract_audio_vocal_envelope(music_data, audio_path, ffmpeg, win_start, win_end)
    hits = music_data.get("hits") or []
    drum_hits = [
        (float(h["time"]), float(h.get("strength", 0.5)), str(h.get("candidate", "other")))
        for h in hits if float(h.get("strength", 0.0)) >= 0.42
    ]
    drum_hits.sort()
    drum_times = [h[0] for h in drum_hits]

    def sample_rms(t0: float, t1: float) -> float:
        i0 = max(0, min(len(rms_env) - 1, int(round((t0 - env_t0) / env_step))))
        i1 = max(i0 + 1, min(len(rms_env), int(round((t1 - env_t0) / env_step))))
        return float(np.mean(rms_env[i0:i1]))

    def nearest_drum(t0: float, t1: float) -> tuple[bool, float, str]:
        if not drum_times:
            return False, 0.0, ""
        lo = bisect_left(drum_times, t0 - 0.045)
        hi = bisect_right(drum_times, t1 + 0.035)
        if hi <= lo:
            return False, 0.0, ""
        best = max(drum_hits[lo:hi], key=lambda x: x[1])
        return (best[2] in ("kick-like", "snare-like") or best[1] >= 0.62), best[1], best[2]

    aligned_out = []
    for cue in cues:
        a, b = float(cue["start"]), float(cue["end"])
        if b <= win_start or a >= win_end:
            continue
        prim_lang = cue["primary_lang"]
        prim_text = cue["langs"].get(prim_lang, "")
        if not prim_text:
            continue

        if cue.get("words"):
            tokens_timed = [dict(w) for w in cue["words"]]
            last = a
            for word in tokens_timed:
                t0, t1 = float(word["start"]), float(word["end"])
                if not (last <= t0 < b and t0 < t1 and math.isfinite(t1)):
                    raise ValueError(f"Invalid or overlapping word timings at {a}s")
                word.update(start=t0, end=min(t1, b))
                last = word["end"]
        else:
            raw_toks = _tokenize_for_alignment(prim_text, prim_lang)
            n_t = len(raw_toks)
            dur = max(0.15, b - a)
            weights = []
            for idx, tok in enumerate(raw_toks):
                est_t0 = a + (idx / max(1, n_t)) * dur
                est_t1 = a + ((idx + 1) / max(1, n_t)) * dur
                e = sample_rms(est_t0, est_t1)
                if tok.strip() in ("、", "，", "。", ",", ".", "…", "!", "?", "！", "？", "—"):
                    w = 0.65
                elif not tok.strip():
                    w = 0.35
                else:
                    w = 0.72 + 0.65 * e + (0.08 * min(6, len(tok.strip())) if prim_lang == "en" else 0.0)
                weights.append(w)
            w_sum = sum(weights) or 1.0
            tokens_timed = []
            cur_t = a
            for idx, (tok, w) in enumerate(zip(raw_toks, weights)):
                seg_d = dur * (w / w_sum)
                t_start = cur_t
                if idx > 0 and drum_times:
                    pos = bisect_left(drum_times, t_start)
                    for j in (pos - 1, pos):
                        if 0 <= j < len(drum_times):
                            cand_t = drum_times[j]
                            if abs(cand_t - t_start) <= 0.035 and cand_t > tokens_timed[-1]["start"] + 0.035:
                                t_start = cand_t
                                tokens_timed[-1]["end"] = round(t_start, 4)
                                break
                t_end = b if idx == n_t - 1 else min(b, t_start + seg_d)
                tokens_timed.append({"text": tok, "start": round(t_start, 4), "end": round(max(t_start + 0.03, t_end), 4)})
                cur_t = t_end

            # Project heuristic boundaries into the cue, preserving token order.
            minimum = min(0.03, (b-a)/len(tokens_timed))
            edge = a
            for j, token in enumerate(tokens_timed):
                token["start"] = edge
                left = len(tokens_timed) - j - 1
                edge = min(b - minimum * left, max(edge + minimum, token["end"])) if left else b
                token["end"] = edge
        cue_rms = sample_rms(a, b)
        cue_size_scale = round(0.86 + 0.34 * cue_rms, 3)  # refined [0.86x .. 1.20x]
        font_factor = cue.get("font_scale_pct", 100) / 100.
        cue_drum_count = 0

        enriched_tokens = []
        for tk in tokens_timed:
            t0, t1 = float(tk["start"]), float(tk["end"])
            t_rms = sample_rms(t0, t1)
            v_scale = round(0.85 + 0.36 * (0.55 * t_rms + 0.45 * cue_rms), 3)
            font_px = max(24, int(round(base_font_px * v_scale * font_factor)))
            drum_hit, drum_str, drum_kind = nearest_drum(t0, t1)
            if drum_hit:
                cue_drum_count += 1
            weight = 820 if (drum_hit and drum_str >= 0.65) else (720 if drum_hit else 500)
            enriched_tokens.append({
                "text": tk["text"], "start": t0, "end": t1, "rms": round(t_rms, 3),
                "size_scale": v_scale, "font_px": font_px, "drum_hit": drum_hit,
                "drum_strength": round(drum_str, 3), "drum_kind": drum_kind, "weight": weight,
            })

        item = dict(cue)
        item["alignment"] = "provided" if cue.get("words") else "estimated_energy"
        item["review_alignment"] = not bool(cue.get("words"))
        item["cue_rms"] = round(cue_rms, 3)
        item["size_scale"] = cue_size_scale
        item["font_px"] = max(26, int(round(base_font_px * cue_size_scale * font_factor)))
        item["drum_accent_count"] = cue_drum_count
        item["cue_weight"] = 740 if cue_drum_count >= max(1, len(enriched_tokens) // 3) else 500
        item["tokens"] = enriched_tokens
        aligned_out.append(item)
    return aligned_out


# ---------- 3. Multi-Frame Union Subject Detection, Non-Blocking Outer Channels & Palette ----------

def _skin_and_saliency_map(frame_rgb: np.ndarray) -> np.ndarray:
    """Fast pure-offline character/face saliency map in [0..1] (anime skin + facial line-art + border contrast)."""
    small = np.asarray(Image.fromarray(frame_rgb, mode="RGB").resize((160, 90), Image.Resampling.BILINEAR), dtype=np.float32)
    r, g, b = small[:, :, 0], small[:, :, 1], small[:, :, 2]

    # Broadened anime skin detector (handles warm indoor sunset lighting like Taki's bedroom/classroom!)
    cb = 128.0 - 0.168736 * r - 0.331264 * g + 0.500000 * b
    cr = 128.0 + 0.500000 * r - 0.418688 * g - 0.081312 * b
    skin = ((cb >= 72.0) & (cb <= 132.0) & (cr >= 130.0) & (cr <= 178.0) & (r > 70.0) & (r > b * 1.04)).astype(np.float32)

    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    gx = np.abs(np.diff(y, axis=1, append=y[:, -1:]))
    gy = np.abs(np.diff(y, axis=0, append=y[-1:, :]))
    edge = np.clip((gx + gy) / 60.0, 0.0, 1.0)

    border = np.concatenate([small[0, :], small[-1, :], small[:, 0], small[:, -1]], axis=0)
    bg_med = np.median(border, axis=0)
    cdist = np.clip(np.linalg.norm(small - bg_med[None, None, :], axis=2) / 135.0, 0.0, 1.0)

    # Strong upper-center portrait/head prior so character heads & eyes ALWAYS register high saliency!
    yy = np.linspace(0.0, 1.0, 90, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, 160, dtype=np.float32)[None, :]
    center_w = np.exp(-(((xx - 0.5) / 0.44) ** 2 + ((yy - 0.38) / 0.44) ** 2))

    sal = np.clip(0.50 * skin + 0.30 * edge + 0.20 * cdist, 0.0, 1.0) * (0.50 + 0.50 * center_w)
    return sal


def detect_subject_and_auto_layout(frames_or_frame, requested_layout: str = "auto",
                                   prefer_style: str = "kinetic_design",
                                   primary_lang: str = "ja",
                                   allow_vertical: bool = True, reserve_bottom: bool = False,
                                   previous_zone: str = "") -> dict:
    """Score sample saliency by zone. Explicit positions still require visual review."""
    frames = frames_or_frame if isinstance(frames_or_frame, list) else [frames_or_frame]
    sal_maps = [_skin_and_saliency_map(fr) for fr in frames]
    # Max pooling keeps a brief obstruction in any sampled background visible.
    sal = np.max(np.stack(sal_maps, axis=0), axis=0)
    h_s, w_s = sal.shape

    total = float(sal.sum()) + 1e-6
    yy, xx = np.mgrid[0:h_s, 0:w_s]
    cx = float((sal * xx).sum() / total) / w_s
    cy = float((sal * yy).sum() / total) / h_s
    # Detect tight character close-up in central upper region
    center_face_sal = float(sal[int(0.10 * h_s):int(0.68 * h_s), int(0.22 * w_s):int(0.78 * w_s)].mean())
    is_closeup = center_face_sal >= 0.20

    # Prefer outer channels. Actual glyphs and motion still need a playback check.
    channels = {
        "bottom_cinema":  {"box": (0.14, 0.80, 0.86, 0.95), "anchor": (0.50, 0.865), "orientation": "horizontal"},
        "right_tategaki": {"box": (0.83, 0.10, 0.96, 0.82), "anchor": (0.915, 0.45), "orientation": "vertical"},
        "left_tategaki":  {"box": (0.04, 0.10, 0.17, 0.82), "anchor": (0.085, 0.45), "orientation": "vertical"},
        "top_sky_strip":  {"box": (0.18, 0.04, 0.82, 0.16), "anchor": (0.50, 0.095), "orientation": "horizontal"},
    }
    # Support explicit legacy/custom zones only if explicitly requested by user
    legacy_zones = {
        "bottom_center": channels["bottom_cinema"],
        "top_center": channels["top_sky_strip"],
        "lower_left":  {"box": (0.05, 0.76, 0.46, 0.94), "anchor": (0.25, 0.85), "orientation": "horizontal"},
        "lower_right": {"box": (0.54, 0.76, 0.95, 0.94), "anchor": (0.75, 0.85), "orientation": "horizontal"},
        "upper_left":  {"box": (0.05, 0.06, 0.44, 0.22), "anchor": (0.24, 0.13), "orientation": "horizontal"},
        "upper_right": {"box": (0.56, 0.06, 0.95, 0.22), "anchor": (0.76, 0.13), "orientation": "horizontal"},
    }

    raw_overlap = {}
    penalized = {}
    can_tategaki = allow_vertical and (primary_lang in ("ja", "zh"))

    if reserve_bottom and requested_layout in ("bottom_cinema", "bottom_center", "lower_left", "lower_right"):
        raise ValueError("Explicit lower layout conflicts with --reserve-bottom. Use auto or an upper zone.")

    for zname, cfg in {**channels, **legacy_zones}.items():
        x0, y0, x1, y1 = cfg["box"]
        r0, r1 = int(y0 * h_s), max(int(y0 * h_s) + 1, int(y1 * h_s))
        c0, c1 = int(x0 * w_s), max(int(x0 * w_s) + 1, int(x1 * w_s))
        ov = float(sal[r0:r1, c0:c1].mean())
        raw_overlap[zname] = round(ov, 4)
        if zname in legacy_zones:
            continue  # Score manual placements, but don't offer them as automatic candidates.

        score = ov - (0.035 if previous_zone == zname else 0.)
        if reserve_bottom and zname == "bottom_cinema":
            score += 12.
        if cfg["orientation"] == "vertical" and not can_tategaki:
            score += 9.0  # English stays horizontal
        if zname == "top_sky_strip":
            # Penalize busy upper strips.
            if ov >= 0.09:
                score += 0.55
            else:
                score += 0.03
        elif zname == "bottom_cinema":
            # Classic non-blocking cinema bottom band is strongly preferred for clean reading
            score += (-0.06 if prefer_style != "kinetic_design" else -0.02)
        elif zname in ("right_tategaki", "left_tategaki"):
            # Prefer outer rails for Plan C and close-ups.
            if prefer_style == "kinetic_design":
                score += -0.045 if zname == "right_tategaki" else -0.035
            elif is_closeup:
                score += -0.03
            else:
                score += 0.02
        penalized[zname] = round(score, 4)

    if requested_layout != "auto":
        if requested_layout in channels:
            chosen = requested_layout
            cfg = channels[chosen]
        elif requested_layout in legacy_zones:
            chosen = requested_layout
            cfg = legacy_zones[chosen]
        else:
            chosen = min(penalized.keys(), key=lambda k: penalized[k])
            cfg = channels[chosen]
    else:
        chosen = min(penalized.keys(), key=lambda k: penalized[k])
        cfg = channels[chosen]

    return {
        "subject_center": [round(cx, 3), round(cy, 3)],
        "layout_zone": chosen,
        "orientation": cfg["orientation"],
        "anchor_norm": [round(cfg["anchor"][0], 3), round(cfg["anchor"][1], 3)],
        "zone_box_norm": list(cfg["box"]),
        "subject_overlap": raw_overlap[chosen],
        "is_closeup": is_closeup,
        "closeup_scale": 0.86 if is_closeup else 1.0,
        "frames_sampled": len(frames),
        "all_zone_scores": raw_overlap,
    }


def match_scene_palette(frame_rgb: np.ndarray) -> dict:
    """Extract dominant backdrop & vivid accent colors for harmonious no-box contour & accent lines."""
    small = np.asarray(Image.fromarray(frame_rgb, mode="RGB").resize((80, 45), Image.Resampling.BILINEAR), dtype=np.float32)
    flat = small.reshape(-1, 3)
    mean_rgb = flat.mean(axis=0)
    mx = flat.max(axis=1)
    mn = flat.min(axis=1)
    sat = (mx - mn) / (mx + 1e-4)
    luma = (0.2126 * flat[:, 0] + 0.7152 * flat[:, 1] + 0.0722 * flat[:, 2]) / 255.0
    vivid_mask = (sat >= 0.28) & (luma >= 0.08) & (luma <= 0.88)
    if np.any(vivid_mask):
        accent = np.median(flat[vivid_mask], axis=0) * 0.65 + mean_rgb * 0.35
    else:
        accent = np.clip(mean_rgb * 1.15 + 35.0, 90.0, 240.0)

    glow_rgb = np.clip(accent * 0.65 + np.array([255.0, 255.0, 255.0]) * 0.35, 110.0, 255.0).astype(int)
    dom_rgb = np.clip(mean_rgb, 0, 255).astype(int)
    halo_rgb = np.clip(mean_rgb * 0.14 + np.array([6.0, 9.0, 16.0]), 5.0, 32.0).astype(int)

    def to_hex(rgb):
        return f"#{int(rgb[0]):02X}{int(rgb[1]):02X}{int(rgb[2]):02X}"

    def to_ass_bgr(rgb):
        return f"&H{int(rgb[2]):02X}{int(rgb[1]):02X}{int(rgb[0]):02X}&"

    return {
        "dominant_rgb": [int(x) for x in dom_rgb],
        "dominant_hex": to_hex(dom_rgb),
        "accent_rgb": [int(x) for x in glow_rgb],
        "accent_hex": to_hex(glow_rgb),
        "accent_ass_bgr": to_ass_bgr(glow_rgb),
        "halo_rgb": [int(x) for x in halo_rgb],
        "halo_ass_bgr": to_ass_bgr(halo_rgb),
        "scene_luma": round(float(luma.mean()), 3),
    }


def compute_foreground_subject_mask(frame_rgb: np.ndarray, prev_rgb: np.ndarray | None = None) -> tuple[np.ndarray, float]:
    """Pure-offline multi-cue foreground subject segmentation for character-occludes-subtitle effects."""
    h, w = frame_rgb.shape[:2]
    sw, sh = 240, max(90, int(round(240 * h / max(1, w))))
    small = np.asarray(Image.fromarray(frame_rgb, mode="RGB").resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.float32)

    top_strip = small[: max(4, sh // 9), :, :].reshape(-1, 3)
    left_strip = small[: sh * 2 // 3, : max(4, sw // 14), :].reshape(-1, 3)
    right_strip = small[: sh * 2 // 3, -max(4, sw // 14):, :].reshape(-1, 3)
    bg_samples = np.concatenate([top_strip, left_strip, right_strip], axis=0)
    bg_med = np.median(bg_samples, axis=0)
    bg_mad = np.median(np.abs(bg_samples - bg_med[None, :]), axis=0) + 12.0

    z_dist = np.linalg.norm((small - bg_med[None, None, :]) / bg_mad[None, None, :], axis=2)
    fg_color = np.clip((z_dist - 1.45) / 2.2, 0.0, 1.0)

    fg_motion = np.zeros((sh, sw), dtype=np.float32)
    if prev_rgb is not None and prev_rgb.shape == frame_rgb.shape:
        p_small = np.asarray(Image.fromarray(prev_rgb, mode="RGB").resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.float32)
        diff = np.mean(np.abs(small - p_small), axis=2)
        diff = np.maximum(0.0, diff - float(np.median(diff)) * 1.35)
        fg_motion = np.clip(diff / 22.0, 0.0, 1.0)

    r, g, b = small[:, :, 0], small[:, :, 1], small[:, :, 2]
    cb = 128.0 - 0.168736 * r - 0.331264 * g + 0.500000 * b
    cr = 128.0 + 0.500000 * r - 0.418688 * g - 0.081312 * b
    skin = ((cb >= 74.0) & (cb <= 130.0) & (cr >= 131.0) & (cr <= 176.0) & (r > 75.0)).astype(np.float32)

    yy = np.linspace(0.0, 1.0, sh, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, sw, dtype=np.float32)[None, :]
    portrait_prior = np.clip(1.0 - 1.15 * ((xx - 0.5) ** 2) - 0.55 * ((yy - 0.62) ** 2), 0.15, 1.0)

    prob = np.clip(fg_color * 0.68 + fg_motion * 0.25 + skin * 0.42, 0.0, 1.0) * portrait_prior
    mask_im = Image.fromarray((prob * 255.0).clip(0, 255).astype(np.uint8), mode="L")
    mask_im = mask_im.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    mask_im = mask_im.filter(ImageFilter.GaussianBlur(radius=1.6))
    arr_m = np.asarray(mask_im, dtype=np.float32) / 255.0
    matte_s = np.clip((arr_m - 0.36) / 0.26, 0.0, 1.0)

    fg_area = float((matte_s > 0.5).mean())
    border_purity = float(1.0 - np.clip(float(np.mean(bg_mad)) / 65.0, 0.0, 1.0))
    if 0.05 <= fg_area <= 0.62:
        area_score = 1.0 - abs(fg_area - 0.26) / 0.45
        confidence = round(float(np.clip(0.55 * border_purity + 0.45 * max(0.0, area_score), 0.0, 1.0)), 3)
    else:
        confidence = round(float(border_purity * 0.25), 3)

    full_matte = np.asarray(
        Image.fromarray((matte_s * 255.0).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    return full_matte, confidence


# ---------- 4. No-Box 3-Layer Glyph Renderer (Horizontal + Vertical Tategaki + Curved/3D Perspective) ----------

def _perspective_coeffs(src_pts: list[tuple[float, float]], dst_pts: list[tuple[float, float]]) -> list[float]:
    matrix, rhs = [], []
    for (sx, sy), (dx, dy) in zip(src_pts, dst_pts):
        matrix.append([dx, dy, 1.0, 0.0, 0.0, 0.0, -sx * dx, -sx * dy])
        rhs.append(sx)
        matrix.append([0.0, 0.0, 0.0, dx, dy, 1.0, -sy * dx, -sy * dy])
        rhs.append(sy)
    sol = np.linalg.solve(np.asarray(matrix, dtype=np.float64), np.asarray(rhs, dtype=np.float64))
    return [float(x) for x in sol]


_FONT_CACHE: dict[tuple[str, int, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def _load_pil_font(font_path: str | None, size: int, weight: int = 520) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    sz = max(12, int(size))
    wt = int(weight)
    key = (str(font_path or ""), sz, wt)
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    if font_path and Path(font_path).is_file():
        try:
            fnt = ImageFont.truetype(font_path, sz)
            try:
                axes = fnt.get_variation_axes()
                if axes:
                    vals = []
                    for ax in axes:
                        tag = ax.get("tag")
                        if not tag and ax.get("name") in (b"Weight", "Weight"):
                            tag = "wght"
                        if isinstance(tag, bytes):
                            tag = tag.decode("ascii", errors="ignore")
                        lo, hi, default = float(ax["minimum"]), float(ax["maximum"]), float(ax["default"])
                        vals.append(max(lo, min(hi, float(wt))) if tag == "wght" else default)
                    fnt.set_variation_by_axes(vals)
            except Exception:
                pass
            if len(_FONT_CACHE) < 256:
                _FONT_CACHE[key] = fnt
            return fnt
        except OSError:
            pass
    return ImageFont.load_default()


def _polarity_colors(cue: dict) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    """Return `(core_fill_rgb, contour_rgb, accent_rgb)` using Adaptive Ink Polarity — ZERO dark boxes!"""
    pal = cue.get("palette", {})
    accent_rgb = tuple(pal.get("accent_rgb", [160, 230, 255]))
    if cue.get("ink_mode") == "dark_on_light":
        # Crisp deep charcoal ink + clean luminous white contour on blinding snow/paper/sky!
        return (18, 25, 42), (255, 255, 255), (42, 95, 165)
    # Classic Japanese PV luminous white core + tight dark scene-tinted indigo contour
    halo_rgb = tuple(pal.get("halo_rgb", [10, 14, 24]))
    return (255, 255, 255), halo_rgb, accent_rgb


def _draw_layered_glyph(sp_shadow: Image.Image, sp_contour: Image.Image, sp_glow: Image.Image, sp_core: Image.Image,
                        pos: tuple[int, int], ch: str, fnt, core_rgb, contour_rgb, accent_rgb,
                        al: int, heavy: bool, is_active: bool, scale_res: float, contour_boost: float, stroke_1080=None):
    """Draw one character across 3 crisp glyph-hugging no-box layers (shadow, crisp contour, luminous core).

    Draws the core at clean full saturation relative to the contour so semi-transparent fade/unsung glyphs
    NEVER bleed dark contour fill through the letter interior (eliminating muddy gray glyphs!).
    """
    x, y = pos
    sh_dx, sh_dy = max(1, int(round(1.5 * scale_res))), max(1, int(round(2.0 * scale_res)))
    sw_c = max(1, int(round((2.2 if heavy else 1.7) * scale_res * contour_boost)))
    if stroke_1080 is not None:
        sw_c = max(1, int(round(stroke_1080 * scale_res)))
    sw_sh = max(2, int(round(2.6 * scale_res * contour_boost)))
    sh_a = min(255, int(round(al * min(0.88, 0.68 * contour_boost))))
    c_a = min(255, int(round(al * min(0.96, 0.88 * contour_boost))))

    ImageDraw.Draw(sp_shadow).text(
        (x + sh_dx, y + sh_dy), ch, font=fnt, anchor="mm",
        fill=(contour_rgb[0], contour_rgb[1], contour_rgb[2], sh_a),
        stroke_width=sw_sh, stroke_fill=(contour_rgb[0], contour_rgb[1], contour_rgb[2], sh_a),
    )
    ImageDraw.Draw(sp_contour).text(
        (x, y), ch, font=fnt, anchor="mm",
        fill=(contour_rgb[0], contour_rgb[1], contour_rgb[2], c_a),
        stroke_width=sw_c, stroke_fill=(contour_rgb[0], contour_rgb[1], contour_rgb[2], c_a),
    )
    if heavy and is_active:
        gl_a = int(round(al * 0.48))
        ImageDraw.Draw(sp_glow).text(
            (x, y), ch, font=fnt, anchor="mm",
            fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], gl_a),
            stroke_width=max(1, int(round(1.8 * scale_res))),
            stroke_fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], gl_a),
        )
    # Keep core slightly brighter than contour alpha so white glyphs stay razor-crisp white even mid-fade!
    core_a = min(255, int(round(al * 1.08)))
    ImageDraw.Draw(sp_core).text((x, y), ch, font=fnt, anchor="mm", fill=(core_rgb[0], core_rgb[1], core_rgb[2], core_a))


def _blur_roi_in_place(img: Image.Image, radius: float) -> Image.Image:
    """Fast tight-bbox GaussianBlur: blurs ONLY the active glyph bounding box (+/-16px),
    yielding 6x-10x speedup on 720p/1080p canvases with bit-identical pixels!"""
    bb = img.getbbox()
    if not bb:
        return img
    pad = max(12, int(math.ceil(radius * 4.0)) + 2)
    x0 = max(0, bb[0] - pad)
    y0 = max(0, bb[1] - pad)
    x1 = min(img.width, bb[2] + pad)
    y1 = min(img.height, bb[3] + pad)
    sub = img.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(radius=radius))
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(sub, (x0, y0))
    return out


def vertical_cells(tokens):
    """Group exactly two ASCII numerals into one horizontal cell. Keep longer numbers upright."""
    chars = [dict(tk, text=ch) for tk in tokens for ch in tk["text"] if ch.strip()]
    i = 0
    while i < len(chars):
        j = i
        while j < len(chars) and chars[j]["text"] in "0123456789":
            j += 1
        if j - i == 2:
            yield dict(chars[i], text=chars[i]["text"]+chars[i+1]["text"], end=chars[i+1]["end"])
        else:
            yield from chars[i:max(i+1, j)]
        i = max(i+1, j)



def _render_tategaki_rgba(cue: dict, t_abs: float, width: int, height: int,
                          font_map: dict[str, str], env_alpha: float,
                          _diag_out: dict | None = None) -> tuple[Image.Image, tuple[int, int, int, int]]:
    """Outer-margin vertical text, subject to review at the delivery aspect ratio."""
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    scale_res = height / 1080.0
    core_rgb, contour_rgb, accent_rgb = _polarity_colors(cue)
    contour_boost = float(cue.get("contour_boost", 1.0))
    cu_scale = float(cue.get("layout_info", {}).get("closeup_scale", 1.0))

    zone = cue.get("layout_info", {}).get("layout_zone", "right_tategaki")
    on_right = (zone == "right_tategaki")
    prim_lang = cue.get("primary_lang", "ja")
    tokens = list(vertical_cells(cue.get("tokens") or []))

    # Outer rail X coordinate (strictly in outer 8% margin!)
    col_x = int(round((0.925 if on_right else 0.075) * width))
    margin_y = int(round(0.08 * height))
    avail_h = int(round(0.76 * height))

    # Measure vertical character cells so even 14-char lines fit comfortably inside the vertical column
    n_toks = max(1, len(tokens))
    max_step = max(12, avail_h // n_toks)
    cells = []
    tot_h = 0
    for tk in tokens:
        t0 = float(tk["start"])
        is_active = t_abs >= t0
        fpx = min(int(max_step/1.12), max(16, round(tk["font_px"]*scale_res*cu_scale*1.08)))
        heavy = bool(tk.get("drum_hit") or int(tk.get("weight", 500)) >= 700)
        fkey = f"{prim_lang}_bold" if heavy else f"{prim_lang}_serif"
        fpath = font_map.get(fkey) or font_map.get(f"{prim_lang}_sans") or font_map.get("zh_sans")
        cell_px = round(.76*fpx) if len(tk["text"]) == 2 else fpx
        fnt = _load_pil_font(fpath, cell_px, weight=cue.get("font_weight", 760 if heavy else 520))
        ch = VERTICAL_PUNCT_MAP.get(tk["text"], tk["text"])
        step_y = min(max_step, round(fpx * 1.12))
        cells.append((tk, ch, fnt, fpx, heavy, is_active, step_y))
        tot_h += step_y

    start_y = max(margin_y, (height - tot_h) // 2)
    l_sh = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    l_ct = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    l_gl = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    l_co = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    cur_y = start_y
    diag_regions = [] if _diag_out is not None else None
    prim_pol = ("light_on_dark" if float(local_readability.sdr_relative_luminance(np.array(core_rgb, dtype=np.float32))) >= 0.45 else "dark_on_light") if _diag_out is not None else None
    for c_idx, (tk, ch, fnt, fpx, heavy, is_active, step_y) in enumerate(cells):
        t0 = float(tk["start"])
        ch_a = 0.84 if t_abs < t0 else (0.84 + 0.16 * min(1.0, (t_abs - t0) / 0.10))
        al = int(round(255 * env_alpha * ch_a))
        _draw_layered_glyph(l_sh, l_ct, l_gl, l_co, (col_x, cur_y + step_y // 2), ch, fnt,
                            core_rgb, contour_rgb, accent_rgb, al, heavy, is_active, scale_res, contour_boost, cue.get("stroke_width"))
        if diag_regions is not None:
            pad_g = max(8, fpx)
            gx0, gy0 = max(0, col_x - pad_g), max(0, cur_y + step_y // 2 - pad_g)
            gx1, gy1 = min(width, col_x + pad_g), min(height, cur_y + step_y // 2 + pad_g)
            cm_im = Image.new("L", (max(1, gx1 - gx0), max(1, gy1 - gy0)), 0)
            ImageDraw.Draw(cm_im).text((col_x - gx0, cur_y + step_y // 2 - gy0), ch, font=fnt, anchor="mm", fill=255)
            lbb = cm_im.getbbox()
            if lbb:
                cbb = (gx0 + lbb[0], gy0 + lbb[1], gx0 + lbb[2], gy0 + lbb[3])
                diag_regions.append({
                    "region_kind": "grapheme_cluster",
                    "region_id": f"P{c_idx}",
                    "cluster_index": c_idx,
                    "text_span": tk["text"],
                    "lang": prim_lang,
                    "line_role": "primary",
                    "ink_polarity": prim_pol,
                    "bbox": cbb,
                    "mask_space": "bbox_local",
                    "core_mask": np.asarray(cm_im.crop(lbb), dtype=np.uint8) >= 96,
                })
        cur_y += step_y

    # Thin vertical scene-accent hairline & secondary vertical ZH/JA column (RTL: to the left of right rail!)
    sec_cjk = next((lk for lk in ("zh", "ja") if lk != prim_lang and cue["langs"].get(lk)), None)
    if sec_cjk:
        stxt = cue["langs"][sec_cjk]
        dir_sign = -1 if on_right else 1
        bar_x = col_x + dir_sign * int(round(36 * scale_res))
        ImageDraw.Draw(l_co).line(
            [(bar_x, start_y + 8), (bar_x, min(height - margin_y, start_y + tot_h - 8))],
            fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], int(175 * env_alpha)),
            width=max(1, int(round(1.5 * scale_res))),
        )
        sec_x = bar_x + dir_sign * int(round(28 * scale_res))
        sec_chars = [VERTICAL_PUNCT_MAP.get(c, c) for c in stxt if c.strip()]
        if sec_chars:
            sfpx = min(int(avail_h / len(sec_chars) / 1.12), max(13, round(31*scale_res*cu_scale)))
            sfpath = font_map.get(f"{sec_cjk}_serif") or font_map.get(f"{sec_cjk}_sans") or font_map.get("zh_sans")
            sfnt = _load_pil_font(sfpath, sfpx, weight=cue.get("font_weight", 560))
            s_step = int(round(sfpx * 1.12))
            sy0 = max(margin_y, min(start_y + round(12*scale_res), int(height*.87)-len(sec_chars)*s_step))
            al_s = int(round(240 * env_alpha))
            for si, sc in enumerate(sec_chars):
                py = sy0 + si * s_step + s_step // 2
                if py > height - margin_y:
                    break
                _draw_layered_glyph(l_sh, l_ct, l_gl, l_co, (sec_x, py), sc, sfnt,
                                    core_rgb, contour_rgb, accent_rgb, al_s, False, True, scale_res, contour_boost, cue.get("stroke_width"))
                if diag_regions is not None:
                    pad_s = max(8, sfpx)
                    sx0_g, sy0_g = max(0, sec_x - pad_s), max(0, py - pad_s)
                    sx1_g, sy1_g = min(width, sec_x + pad_s), min(height, py + pad_s)
                    cm_im = Image.new("L", (max(1, sx1_g - sx0_g), max(1, sy1_g - sy0_g)), 0)
                    ImageDraw.Draw(cm_im).text((sec_x - sx0_g, py - sy0_g), sc, font=sfnt, anchor="mm", fill=255)
                    lbb = cm_im.getbbox()
                    if lbb:
                        cbb = (sx0_g + lbb[0], sy0_g + lbb[1], sx0_g + lbb[2], sy0_g + lbb[3])
                        diag_regions.append({
                            "region_kind": "grapheme_cluster",
                            "region_id": f"S_{sec_cjk}_{si}",
                            "cluster_index": si,
                            "text_span": sc,
                            "lang": sec_cjk,
                            "line_role": "secondary",
                            "ink_polarity": prim_pol,
                            "bbox": cbb,
                            "mask_space": "bbox_local",
                            "core_mask": np.asarray(cm_im.crop(lbb), dtype=np.uint8) >= 96,
                        })

    # Optional English translation tucked cleanly horizontally in matching bottom corner (strictly inside safe margin!)
    en_txt = cue["langs"].get("en") if prim_lang != "en" else None
    if en_txt:
        efpx = max(14, int(round(21 * scale_res * cu_scale)))
        efnt = _load_pil_font(font_map.get("en_sans") or font_map.get("zh_sans"), efpx, weight=cue.get("font_weight", 540))
        bb_e = efnt.getbbox(en_txt)
        ew = int(bb_e[2] - bb_e[0])
        pad_edge = max(24, int(round(width * 0.045)))
        if on_right:
            ex = max(pad_edge + ew // 2, width - pad_edge - ew // 2)
        else:
            ex = min(width - pad_edge - ew // 2, pad_edge + ew // 2)
        ey = int(round(height * (0.075 if cue.get("reserve_bottom") else 0.925)))
        _draw_layered_glyph(l_sh, l_ct, l_gl, l_co, (ex, ey), en_txt, efnt,
                            core_rgb, contour_rgb, accent_rgb, int(238 * env_alpha), False, True, scale_res, contour_boost, cue.get("stroke_width"))
        if diag_regions is not None:
            ew_pad = max(ew // 2 + efpx + 8, efpx * 2)
            eh_pad = max(efpx + 8, 24)
            ex0, ey0 = max(0, ex - ew_pad), max(0, ey - eh_pad)
            ex1, ey1 = min(width, ex + ew_pad), min(height, ey + eh_pad)
            cm_im = Image.new("L", (max(1, ex1 - ex0), max(1, ey1 - ey0)), 0)
            ImageDraw.Draw(cm_im).text((ex - ex0, ey - ey0), en_txt, font=efnt, anchor="mm", fill=255)
            lbb = cm_im.getbbox()
            if lbb:
                cbb = (ex0 + lbb[0], ey0 + lbb[1], ex0 + lbb[2], ey0 + lbb[3])
                diag_regions.append({
                    "region_kind": "local_region",
                    "region_id": "S_en_line",
                    "cluster_index": None,
                    "text_span": en_txt,
                    "lang": "en",
                    "line_role": "secondary",
                    "ink_polarity": prim_pol,
                    "bbox": cbb,
                    "mask_space": "bbox_local",
                    "core_mask": np.asarray(cm_im.crop(lbb), dtype=np.uint8) >= 96,
                })

    l_sh = _blur_roi_in_place(l_sh, max(1.5, 3.0 * scale_res))
    l_gl = _blur_roi_in_place(l_gl, max(1.2, 2.4 * scale_res))
    overlay.alpha_composite(l_sh)
    overlay.alpha_composite(l_ct)
    overlay.alpha_composite(l_gl)
    overlay.alpha_composite(l_co)
    bbox = overlay.getbbox() or (0, 0, 0, 0)
    if _diag_out is not None:
        _diag_out.update(
            core_rgba=l_co, outline_rgba=l_ct, shadow_rgba=l_sh, glow_rgba=l_gl,
            composed_rgba=overlay, bbox=bbox, regions=diag_regions,
        )
    return overlay, bbox


def _accent_card(cue, t_abs, width, height, font_map, alpha, _diag_out: dict | None = None):
    """Short editorial title. Keep the reading column fixed across a cut."""
    info = cue["layout_info"]
    side = 1 if info["layout_zone"] == "left_tategaki" else -1
    lang = cue["primary_lang"]
    cells = list(vertical_cells(cue["tokens"]))
    px = round(min(height * .125, width * .087, height * .63 / max(1,len(cells))))
    x = round((.125 if side > 0 else .875) * width)
    y = round(height * .46 - (len(cells)-1)*px*.55)
    core, edge, accent = _polarity_colors(cue)
    overlay = Image.new("RGBA",(width,height))
    draw = ImageDraw.Draw(overlay)
    stroke = max(1, round(height / 480)) if "stroke_width" not in cue else max(1,round(height * cue["stroke_width"]/1080))
    diag_regions = [] if _diag_out is not None else None
    l_co = Image.new("RGBA", (width, height)) if _diag_out is not None else None
    l_ct = Image.new("RGBA", (width, height)) if _diag_out is not None else None
    prim_pol = ("light_on_dark" if float(local_readability.sdr_relative_luminance(np.array(core, dtype=np.float32))) >= 0.45 else "dark_on_light") if _diag_out is not None else None
    for i, cell in enumerate(cells):
        active = t_abs >= cell["start"]
        size = round(px * (.76 if len(cell["text"]) == 2 else 1.0))
        font = _load_pil_font(font_map.get(lang+"_serif") or font_map.get(lang+"_sans"),size)
        ch = VERTICAL_PUNCT_MAP.get(cell["text"],cell["text"])
        cy = round(y+i*px*1.1)
        # A thin outline remains in reserve until its measured/estimated onset.
        if active:
            draw.text((x,cy),ch,font=font,anchor="mm",fill=(*core,round(255*alpha)),
                      stroke_width=stroke,stroke_fill=(*edge,round(188*alpha)))
        else:
            draw.text((x,cy),ch,font=font,anchor="mm",fill=(*core,0),
                      stroke_width=stroke,stroke_fill=(*core,round(205*alpha)))
        if diag_regions is not None:
            pad_a = max(12, size + stroke * 2)
            ax0, ay0 = max(0, x - pad_a), max(0, cy - pad_a)
            ax1, ay1 = min(width, x + pad_a), min(height, cy + pad_a)
            cm_im = Image.new("L", (max(1, ax1 - ax0), max(1, ay1 - ay0)), 0)
            if active:
                ImageDraw.Draw(cm_im).text((x - ax0, cy - ay0), ch, font=font, anchor="mm", fill=255)
                ImageDraw.Draw(l_co).text((x, cy), ch, font=font, anchor="mm", fill=(*core, round(255 * alpha)))
                ImageDraw.Draw(l_ct).text((x, cy), ch, font=font, anchor="mm", fill=(*edge, round(188 * alpha)),
                                          stroke_width=stroke, stroke_fill=(*edge, round(188 * alpha)))
            else:
                ImageDraw.Draw(cm_im).text((x - ax0, cy - ay0), ch, font=font, anchor="mm", fill=0, stroke_width=stroke, stroke_fill=255)
                ImageDraw.Draw(l_co).text((x, cy), ch, font=font, anchor="mm", fill=(*core, 0),
                                          stroke_width=stroke, stroke_fill=(*core, round(205 * alpha)))
            lbb = cm_im.getbbox()
            if lbb:
                cbb = (ax0 + lbb[0], ay0 + lbb[1], ax0 + lbb[2], ay0 + lbb[3])
                diag_regions.append({
                    "region_kind": "grapheme_cluster",
                    "region_id": f"A{i}",
                    "cluster_index": i,
                    "text_span": cell["text"],
                    "lang": lang,
                    "line_role": "accent",
                    "ink_polarity": prim_pol,
                    "bbox": cbb,
                    "mask_space": "bbox_local",
                    "core_mask": np.asarray(cm_im.crop(lbb), dtype=np.uint8) >= 96,
                })
    bar_x = x + round(side * .72*px)
    draw.line((bar_x,y-px*.44,bar_x,y+px*(1.1*len(cells)-.62)),
              fill=(*accent,round(220*alpha)),width=stroke)
    for i, key in enumerate(k for k in ("zh","ja","en") if k != lang and k in cue["langs"]):
        txt = cue["langs"][key]
        size = max(12,round(height*(.035 if i==0 else .029)))
        font = _load_pil_font(font_map.get(key+"_sans"),size)
        if font.getlength(txt) > .65*width:
            raise ValueError("Shorten the accent translation or use a reading cue")
        pos = (round(width*(.075 if side>0 else .925)), round(height*(.84+i*.05)))
        anch = "lm" if side>0 else "rm"
        draw.text(pos, txt, font=font, anchor=anch, fill=(*core,round(245*alpha)),
                  stroke_width=stroke, stroke_fill=(*edge,round(200*alpha)))
        if diag_regions is not None:
            tw_est = int(math.ceil(font.getlength(txt))) + size + 16
            th_est = size * 2 + 16
            tx0 = max(0, pos[0] - 8) if side > 0 else max(0, pos[0] - tw_est)
            tx1 = min(width, pos[0] + tw_est) if side > 0 else min(width, pos[0] + 8)
            ty0, ty1 = max(0, pos[1] - th_est // 2), min(height, pos[1] + th_est // 2)
            cm_im = Image.new("L", (max(1, tx1 - tx0), max(1, ty1 - ty0)), 0)
            ImageDraw.Draw(cm_im).text((pos[0] - tx0, pos[1] - ty0), txt, font=font, anchor=anch, fill=255)
            ImageDraw.Draw(l_co).text(pos, txt, font=font, anchor=anch, fill=(*core, round(245 * alpha)))
            ImageDraw.Draw(l_ct).text(pos, txt, font=font, anchor=anch, fill=(*edge, round(200 * alpha)),
                                      stroke_width=stroke, stroke_fill=(*edge, round(200 * alpha)))
            lbb = cm_im.getbbox()
            if lbb:
                cbb = (tx0 + lbb[0], ty0 + lbb[1], tx0 + lbb[2], ty0 + lbb[3])
                diag_regions.append({
                    "region_kind": "local_region",
                    "region_id": f"AS_{key}_{i}",
                    "cluster_index": None,
                    "text_span": txt,
                    "lang": key,
                    "line_role": "secondary",
                    "ink_polarity": prim_pol,
                    "bbox": cbb,
                    "mask_space": "bbox_local",
                    "core_mask": np.asarray(cm_im.crop(lbb), dtype=np.uint8) >= 96,
                })
    bbox = overlay.getbbox() or (0,0,0,0)
    if _diag_out is not None:
        _diag_out.update(
            core_rgba=l_co, outline_rgba=l_ct, shadow_rgba=Image.new("RGBA", (width, height)),
            glow_rgba=Image.new("RGBA", (width, height)), composed_rgba=overlay, bbox=bbox, regions=diag_regions,
        )
    return overlay, bbox


def render_kinetic_cue_rgba(cue: dict, t_abs: float, width: int, height: int,
                            font_map: dict[str, str],
                            override_env_alpha: float | None = None,
                            _diag_out: dict | None = None) -> tuple[Image.Image, tuple[int, int, int, int]]:
    """Render one non-blocking kinetic lyric cue (horizontal cinema OR authentic Japanese vertical tategaki).
    ZERO dark boxes or dark ovals — pure 3-layer glyph-hugging contour & adaptive ink polarity!
    """
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    a, b = float(cue["start"]), float(cue["end"])
    if not (a <= t_abs <= b):
        if _diag_out is not None:
            _diag_out.update(core_rgba=overlay, outline_rgba=overlay, shadow_rgba=overlay,
                             glow_rgba=overlay, composed_rgba=overlay, bbox=(0, 0, 0, 0), regions=[])
        return overlay, (0, 0, 0, 0)

    if override_env_alpha is not None:
        env_alpha = float(override_env_alpha)
    else:
        fade_in = min(1.0, max(0.0, (t_abs - a) / 0.18))
        fade_out = min(1.0, max(0.0, (b - t_abs) / 0.22))
        env_alpha = effects.smootherstep(fade_in) * effects.smootherstep(fade_out)
    if env_alpha <= 0.01:
        if _diag_out is not None:
            _diag_out.update(core_rgba=overlay, outline_rgba=overlay, shadow_rgba=overlay,
                             glow_rgba=overlay, composed_rgba=overlay, bbox=(0, 0, 0, 0), regions=[])
        return overlay, (0, 0, 0, 0)

    # Dispatch to authentic Japanese vertical Tategaki renderer when assigned to left/right vertical rails!
    if cue.get("role") == "accent":
        return _accent_card(cue, t_abs, width, height, font_map, env_alpha, _diag_out=_diag_out)
    orient = cue.get("layout_info", {}).get("orientation", "horizontal")
    transform = str(cue.get("transform", "none"))
    if orient == "vertical" and transform in ("none", "auto", "tategaki"):
        return _render_tategaki_rgba(cue, t_abs, width, height, font_map, env_alpha, _diag_out=_diag_out)

    tokens = cue.get("tokens") or []
    prim_lang = cue.get("primary_lang", "zh")
    scale_res = height / 1080.0
    cu_scale = float(cue.get("layout_info", {}).get("closeup_scale", 1.0))
    core_rgb, contour_rgb, accent_rgb = _polarity_colors(cue)
    contour_boost = float(cue.get("contour_boost", 1.0))

    ax_n, ay_n = cue.get("layout_info", {}).get("anchor_norm", [0.5, 0.865])
    if orient == "vertical":
        # Defensive guard: horizontal transforms never anchor on a mid-height side rail!
        ax_n, ay_n = 0.50, 0.865
    cx = int(round(ax_n * width))
    cy = int(round(ay_n * height))

    tok_metrics = []
    total_w, max_h = 0.0, 0.0
    for tk in tokens:
        t0 = float(tk["start"])
        is_active = t_abs >= t0
        # Accent via ink and a tiny layer offset. Do not reflow neighbors on a beat.
        fpx = max(16, round(tk["font_px"] * scale_res * cu_scale * 1.14))
        heavy = bool(tk.get("drum_hit") or int(tk.get("weight", 500)) >= 700)
        fkey = f"{prim_lang}_bold" if heavy else f"{prim_lang}_serif"
        fpath = font_map.get(fkey) or font_map.get(f"{prim_lang}_sans") or font_map.get("zh_sans")
        fnt = _load_pil_font(fpath, fpx, weight=cue.get("font_weight", 820 if heavy else 540))
        txt = tk["text"]
        bb = fnt.getbbox(txt)
        tw = max(4.0, float(bb[2] - bb[0]) + max(2.0, fpx * 0.06))
        th = max(float(fpx), float(bb[3] - bb[1]))
        tok_metrics.append((tk, fnt, fpx, heavy, is_active, tw, th))
        total_w += tw
        max_h = max(max_h, th)

    pad_x = max(110, int(width * 0.10))
    pad_y = max(95, int(height * 0.12))
    lw = max(240, int(math.ceil(total_w)) + pad_x * 2)
    if lw > width * 6:
        raise ValueError("Lyric too long. Split it at a phrase boundary.")
    lh = min(height, max(150, int(math.ceil(max_h)) + pad_y * 2))
    l_sh = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    l_ct = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    l_gl = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    l_co = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))

    start_x = (lw - total_w) * 0.5
    base_y = lh * 0.5
    cur_x = start_x
    prim_tok_masks = [] if _diag_out is not None else None
    prim_pol = ("light_on_dark" if float(local_readability.sdr_relative_luminance(np.array(core_rgb, dtype=np.float32))) >= 0.45 else "dark_on_light") if _diag_out is not None else None

    for tk_idx, (tk, fnt, fpx, heavy, is_active, tw, th) in enumerate(tok_metrics):
        u = ((cur_x + tw * 0.5) - start_x) / max(1.0, total_w) - 0.5
        angle, dy = 0.0, 0.0
        if transform == "arc_up":
            dy = (u * u) * (height * 0.075)
            angle = -u * 24.0
        elif transform == "arc_down":
            dy = -(u * u) * (height * 0.075)
            angle = u * 24.0
        elif transform == "wave":
            dy = math.sin(u * math.pi * 2.0 + t_abs * 3.0) * (height * 0.022)
            angle = math.cos(u * math.pi * 2.0 + t_abs * 3.0) * 8.0

        t0 = float(tk["start"])
        ch_a = 0.84 if t_abs < t0 else (0.84 + 0.16 * min(1.0, (t_abs - t0) / 0.10))
        al = int(round(255 * env_alpha * ch_a))

        cw = max(32, int(tw + fpx * 1.1))
        ch_h = max(32, int(th + fpx * 1.1))
        sp_sh = Image.new("RGBA", (cw, ch_h), (0, 0, 0, 0))
        sp_ct = Image.new("RGBA", (cw, ch_h), (0, 0, 0, 0))
        sp_gl = Image.new("RGBA", (cw, ch_h), (0, 0, 0, 0))
        sp_co = Image.new("RGBA", (cw, ch_h), (0, 0, 0, 0))
        _draw_layered_glyph(sp_sh, sp_ct, sp_gl, sp_co, (cw // 2, ch_h // 2), tk["text"], fnt,
                            core_rgb, contour_rgb, accent_rgb, al, heavy, is_active, scale_res, contour_boost, cue.get("stroke_width"))

        if abs(angle) > 0.3:
            sp_sh = sp_sh.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
            sp_ct = sp_ct.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
            sp_gl = sp_gl.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
            sp_co = sp_co.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)

        px = int(round(cur_x + tw * 0.5 - sp_co.width * 0.5))
        py = int(round(base_y + dy - sp_co.height * 0.5))
        l_sh.alpha_composite(sp_sh, (px, py))
        l_ct.alpha_composite(sp_ct, (px, py))
        l_gl.alpha_composite(sp_gl, (px, py))
        l_co.alpha_composite(sp_co, (px, py))
        if prim_tok_masks is not None and tk["text"].strip():
            # Track this token's exact core silhouette on the pre-warp (lw, lh) canvas
            tm_im = Image.new("L", (lw, lh), 0)
            tm_im.paste(sp_co.split()[3], (px, py))
            prim_tok_masks.append((tk_idx, tk["text"], tm_im))
        cur_x += tw

    l_sh = _blur_roi_in_place(l_sh, max(1.5, 3.2 * scale_res))
    l_gl = _blur_roi_in_place(l_gl, max(1.0, 2.2 * scale_res))
    composed = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    composed.alpha_composite(l_sh)
    composed.alpha_composite(l_ct)
    composed.alpha_composite(l_gl)
    composed.alpha_composite(l_co)

    def _warp_img(im: Image.Image, coeffs_p=None) -> Image.Image:
        if transform == "rotate":
            return im.rotate(-7.5, resample=Image.Resampling.BICUBIC, expand=True)
        if coeffs_p is not None:
            return im.transform(im.size, Image.Transform.PERSPECTIVE, coeffs_p, resample=Image.Resampling.BICUBIC)
        return im

    persp_coeffs = None
    if transform == "rotate":
        composed = composed.rotate(-7.5, resample=Image.Resampling.BICUBIC, expand=True)
    elif transform in ("perspective_left", "perspective_right", "perspective_tilt"):
        cw_p, ch_p = composed.size
        src_quad = [(0.0, 0.0), (float(cw_p), 0.0), (float(cw_p), float(ch_p)), (0.0, float(ch_p))]
        if transform == "perspective_left":
            dst_quad = [(cw_p * 0.04, ch_p * 0.13), (cw_p * 0.96, ch_p * 0.02), (cw_p * 0.96, ch_p * 0.98), (cw_p * 0.04, ch_p * 0.87)]
        elif transform == "perspective_right":
            dst_quad = [(cw_p * 0.04, ch_p * 0.02), (cw_p * 0.96, ch_p * 0.13), (cw_p * 0.96, ch_p * 0.87), (cw_p * 0.04, ch_p * 0.98)]
        else:
            dst_quad = [(cw_p * 0.09, ch_p * 0.10), (cw_p * 0.91, ch_p * 0.10), (cw_p * 0.98, ch_p * 0.94), (cw_p * 0.02, ch_p * 0.94)]
        persp_coeffs = _perspective_coeffs(src_quad, dst_quad)
        composed = composed.transform((cw_p, ch_p), Image.Transform.PERSPECTIVE, persp_coeffs, resample=Image.Resampling.BICUBIC)

    sec_langs = [lk for lk in ("zh", "en", "ja") if lk != prim_lang and cue["langs"].get(lk)]
    # Pre-measure exact secondary line heights so ZH + EN NEVER collide or clamp onto the same y!
    sec_specs = []
    sec_gap = max(4, int(round(6 * scale_res)))
    for s_idx, lk in enumerate(sec_langs):
        stxt = cue["langs"][lk]
        sfpx = max(15, int(round((30 if s_idx == 0 else 22) * scale_res * cu_scale)))
        sfpath = font_map.get(f"{lk}_serif") or font_map.get(f"{lk}_sans") or font_map.get("zh_sans")
        sfnt = _load_pil_font(sfpath, sfpx, weight=cue.get("font_weight",580 if s_idx == 0 else 540))
        bb = sfnt.getbbox(stxt)
        stw = int(bb[2] - bb[0] + 28)
        sth = max(sfpx + 8, int(bb[3] - bb[1] + 14))
        sec_specs.append((s_idx, lk, stxt, sfnt, stw, sth))

    sec_reserve_h = (
        int(round(14 * scale_res)) + sum(sp[5] for sp in sec_specs) + max(0, len(sec_specs) - 1) * sec_gap
    ) if sec_specs else 0
    margin_x = int(width * 0.045)
    margin_y = int(height * 0.040)
    tight = composed.getbbox()
    if tight:
        composed = composed.crop(tight)
    resized_size = None
    if composed.width > width - 2*margin_x:
        target = max(1, width - 2*margin_x)
        resized_size = (target, max(1, round(composed.height*target/composed.width)))
        composed = composed.resize(resized_size, Image.Resampling.LANCZOS)
    ox = max(margin_x, min(width - margin_x - composed.width, cx - composed.width // 2))
    oy = max(margin_y, min(height - margin_y - composed.height - sec_reserve_h, cy - composed.height // 2))
    prim_cx = ox + composed.width // 2

    # ZERO DARK BOX / ZERO DARK OVAL! Paste pure crisp glyph layers directly onto transparent overlay!
    overlay.alpha_composite(composed, (ox, oy))

    diag_core = Image.new("RGBA", (width, height), (0, 0, 0, 0)) if _diag_out is not None else None
    diag_outline = Image.new("RGBA", (width, height), (0, 0, 0, 0)) if _diag_out is not None else None
    diag_shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0)) if _diag_out is not None else None
    diag_glow = Image.new("RGBA", (width, height), (0, 0, 0, 0)) if _diag_out is not None else None
    diag_regions = [] if _diag_out is not None else None

    if _diag_out is not None:
        def _map_primary_layer(im: Image.Image) -> Image.Image:
            w_im = _warp_img(im, persp_coeffs)
            if tight:
                w_im = w_im.crop(tight)
            if resized_size is not None:
                w_im = w_im.resize(resized_size, Image.Resampling.LANCZOS)
            return w_im

        diag_shadow.alpha_composite(_map_primary_layer(l_sh), (ox, oy))
        diag_outline.alpha_composite(_map_primary_layer(l_ct), (ox, oy))
        diag_glow.alpha_composite(_map_primary_layer(l_gl), (ox, oy))
        diag_core.alpha_composite(_map_primary_layer(l_co), (ox, oy))
        for tk_idx, tk_txt, tm_im in (prim_tok_masks or []):
            mapped = _map_primary_layer(tm_im)
            mbb = mapped.getbbox()
            if mbb:
                # Clip token bbox to canvas bounds and store compact bbox-local mask (never full 4K array!)
                cx0 = max(0, ox + mbb[0])
                cy0 = max(0, oy + mbb[1])
                cx1 = min(width, ox + mbb[2])
                cy1 = min(height, oy + mbb[3])
                if cx1 > cx0 and cy1 > cy0:
                    crop_im = mapped.crop((cx0 - ox, cy0 - oy, cx1 - ox, cy1 - oy))
                    m_sub = np.asarray(crop_im, dtype=np.uint8) >= 96
                    ys, xs = np.nonzero(m_sub)
                    if len(ys) > 0:
                        lx0, ly0, lx1, ly1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
                        diag_regions.append({
                            "region_kind": "grapheme_cluster",
                            "region_id": f"P{tk_idx}",
                            "cluster_index": tk_idx,
                            "text_span": tk_txt,
                            "lang": prim_lang,
                            "line_role": "primary",
                            "ink_polarity": prim_pol,
                            "bbox": (cx0 + lx0, cy0 + ly0, cx0 + lx1, cy0 + ly1),
                            "mask_space": "bbox_local",
                            "core_mask": np.ascontiguousarray(m_sub[ly0:ly1, lx0:lx1]),
                        })

    sec_y = oy + composed.height + int(round(8 * scale_res))
    al_sec = int(round(248 * env_alpha))

    if sec_specs and composed.width >= 70:
        bar_w = int(min(composed.width * 0.48, width * 0.24))
        bx0 = prim_cx - bar_w // 2
        ImageDraw.Draw(overlay).line(
            [(bx0, sec_y - int(round(3 * scale_res))), (bx0 + bar_w, sec_y - int(round(3 * scale_res)))],
            fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], int(185 * env_alpha)),
            width=max(1, int(round(1.6 * scale_res))),
        )
        sec_y += int(round(4 * scale_res))

    for s_idx, lk, stxt, sfnt, stw, sth in sec_specs:
        s_sh = Image.new("RGBA", (stw, sth), (0, 0, 0, 0))
        s_ct = Image.new("RGBA", (stw, sth), (0, 0, 0, 0))
        s_gl = Image.new("RGBA", (stw, sth), (0, 0, 0, 0))
        s_co = Image.new("RGBA", (stw, sth), (0, 0, 0, 0))
        c_fill = core_rgb if s_idx == 0 else tuple(int(v * 0.94 + 12) if core_rgb[0] < 100 else int(v * 0.95) for v in core_rgb)
        _draw_layered_glyph(s_sh, s_ct, s_gl, s_co, (stw // 2, sth // 2), stxt, sfnt,
                            c_fill, contour_rgb, accent_rgb, al_sec, False, True, scale_res, contour_boost, cue.get("stroke_width"))
        s_sh = s_sh.filter(ImageFilter.GaussianBlur(radius=max(1.2, 2.4 * scale_res)))
        sx = max(margin_x, min(width - margin_x - stw, prim_cx - stw // 2))
        sy = sec_y  # Exact non-overlapping vertical progression guaranteed by pre-measured sec_reserve_h!
        overlay.alpha_composite(s_sh, (sx, sy))
        overlay.alpha_composite(s_ct, (sx, sy))
        overlay.alpha_composite(s_co, (sx, sy))
        if _diag_out is not None:
            diag_shadow.alpha_composite(s_sh, (sx, sy))
            diag_outline.alpha_composite(s_ct, (sx, sy))
            diag_core.alpha_composite(s_co, (sx, sy))
            sec_pol = "light_on_dark" if float(local_readability.sdr_relative_luminance(np.array(c_fill, dtype=np.float32))) >= 0.45 else "dark_on_light"
            # Slice secondary line into per-grapheme horizontal spans using exact prefix advances (compact bbox-local masks!)
            clusters = local_readability.split_grapheme_clusters(stxt)
            sec_local = np.asarray(s_co.split()[3], dtype=np.uint8) >= 96
            ys_s, xs_s = np.nonzero(sec_local)
            if len(ys_s) > 0:
                x_left_s, x_right_s = int(xs_s.min()), int(xs_s.max()) + 1
                total_adv = max(1.0, float(sfnt.getlength(stxt)))
                span_w = float(x_right_s - x_left_s)
                pref = ""
                prev_px = x_left_s
                for g_i, cl in enumerate(clusters):
                    pref += cl
                    cur_px = x_left_s + int(round(span_w * min(1.0, float(sfnt.getlength(pref)) / total_adv)))
                    if cl.strip() and cur_px > prev_px:
                        sl = sec_local[:, prev_px:cur_px]
                        y_sub, x_sub = np.nonzero(sl)
                        if len(y_sub) > 0:
                            ly0, ly1 = int(y_sub.min()), int(y_sub.max()) + 1
                            lx0, lx1 = int(x_sub.min()), int(x_sub.max()) + 1
                            gx0 = max(0, sx + prev_px + lx0)
                            gy0 = max(0, sy + ly0)
                            gx1 = min(width, sx + prev_px + lx1)
                            gy1 = min(height, sy + ly1)
                            if gx1 > gx0 and gy1 > gy0:
                                sub_m = sl[gy0 - sy:gy1 - sy, gx0 - (sx + prev_px):gx1 - (sx + prev_px)]
                                if np.any(sub_m):
                                    diag_regions.append({
                                        "region_kind": "grapheme_cluster",
                                        "region_id": f"S_{lk}_{s_idx}_{g_i}",
                                        "cluster_index": g_i,
                                        "text_span": cl,
                                        "lang": lk,
                                        "line_role": "secondary",
                                        "ink_polarity": sec_pol,
                                        "bbox": (gx0, gy0, gx1, gy1),
                                        "mask_space": "bbox_local",
                                        "core_mask": np.ascontiguousarray(sub_m),
                                    })
                    prev_px = cur_px
        sec_y = sy + sth + sec_gap

    bbox = overlay.getbbox() or (0, 0, 0, 0)
    if _diag_out is not None:
        _diag_out.update(
            core_rgba=diag_core, outline_rgba=diag_outline, shadow_rgba=diag_shadow,
            glow_rgba=diag_glow, composed_rgba=overlay, bbox=bbox, regions=diag_regions,
        )
    return overlay, bbox


def render_kinetic_cue_diagnostic(cue: dict, t_abs: float, width: int, height: int,
                                  font_map: dict[str, str],
                                  override_env_alpha: float | None = 1.0) -> dict:
    """Render cue with separated core/outline/shadow layers and layout-tracked cluster masks (diagnostic-only)."""
    pack: dict = {}
    render_kinetic_cue_rgba(cue, t_abs, width, height, font_map,
                            override_env_alpha=override_env_alpha, _diag_out=pack)
    return pack


# ---------- 5. Stroke-Perimeter WCAG 2.1 Readability QC (No-Box Aware!) ----------

def _wcag_luminance(rgb: np.ndarray) -> np.ndarray:
    c = np.clip(rgb.astype(np.float32) / 255.0, 0.0, 1.0)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def measure_cue_readability(frame_rgb: np.ndarray, overlay_rgba: Image.Image, bbox: tuple[int, int, int, int],
                            cue: dict) -> dict:
    """Sampled glyph/outline contrast estimate, not a WCAG certification."""
    h, w = frame_rgb.shape[:2]
    x0, y0, x1, y1 = bbox
    dur = max(0.1, float(cue["end"]) - float(cue["start"]))
    prim_txt = cue["langs"].get(cue["primary_lang"], "")
    cps = round(len(prim_txt.strip()) / dur, 2)
    cps_limit = 26.0 if cue["primary_lang"] == "en" else 16.0
    cps_ok = cps <= cps_limit

    if x1 <= x0 or y1 <= y0:
        return {"contrast_ratio": 1.0, "wcag_aa_pass": False, "safe_margin_ok": True, "cps": cps, "cps_ok": cps_ok, "local_bg_luma": 0.5}

    margin_x, margin_y = int(w * 0.035), int(h * 0.035)
    safe_margin_ok = (x0 >= margin_x and y0 >= margin_y and x1 <= w - margin_x and y1 <= h - margin_y)

    ov_arr = np.asarray(overlay_rgba.crop((x0, y0, x1, y1)), dtype=np.float32)
    bg_crop = frame_rgb[y0:y1, x0:x1].astype(np.float32)
    local_bg_luma = float(np.mean(_wcag_luminance(bg_crop)))
    alpha = ov_arr[:, :, 3:4] / 255.0
    comp_rgb = bg_crop * (1.0 - alpha) + ov_arr[:, :, :3] * alpha

    dark_ink = (cue.get("ink_mode") == "dark_on_light")
    if dark_ink:
        text_mask = (ov_arr[:, :, 3] >= 190) & (ov_arr[:, :, :3].mean(axis=2) <= 75)
    else:
        text_mask = (ov_arr[:, :, 3] >= 190) & (ov_arr[:, :, :3].mean(axis=2) >= 210)

    if not np.any(text_mask):
        return {"contrast_ratio": 1., "wcag_aa_pass": False, "safe_margin_ok": safe_margin_ok,
                "cps": cps, "cps_ok": cps_ok, "local_bg_luma": round(local_bg_luma, 3), "reason":"missing_core"}

    # Build immediate 5px perimeter ring right around the glyph strokes (measuring real contour separation!)
    tm_im = Image.fromarray((text_mask.astype(np.uint8) * 255), mode="L")
    dil = np.asarray(tm_im.filter(ImageFilter.MaxFilter(7)), dtype=np.uint8) > 128
    ring_mask = dil & (~text_mask)
    if not np.any(ring_mask):
        return {"contrast_ratio": 1., "wcag_aa_pass": False, "safe_margin_ok": safe_margin_ok,
                "cps": cps, "cps_ok": cps_ok, "local_bg_luma": round(local_bg_luma, 3), "reason":"missing_ring"}

    l_comp = _wcag_luminance(comp_rgb)
    if dark_ink:
        l_fg = float(np.percentile(l_comp[text_mask], 15))
        l_bg = float(np.percentile(l_comp[ring_mask], 65))
    else:
        l_fg = float(np.percentile(l_comp[text_mask], 85))
        l_bg = float(np.percentile(l_comp[ring_mask], 35))
    ratio = (max(l_fg, l_bg) + 0.05) / (min(l_fg, l_bg) + 0.05)
    return {
        "contrast_ratio": round(ratio, 2),
        "wcag_aa_pass": bool(ratio >= 4.5),
        "safe_margin_ok": bool(safe_margin_ok),
        "cps": cps,
        "cps_ok": bool(cps_ok),
        "local_bg_luma": round(local_bg_luma, 3),
    }


# ---------- 6. ASS Generator (No-Box 2-Layer Optical Contour + Adaptive Polarity) ----------

def _ass_ts(sec: float) -> str:
    cs = max(0, int(round(sec * 100.0)))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, cc = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cc:02d}"


def export_kinetic_ass(aligned_cues: list[dict], out_ass: Path, width: int, height: int,
                       font_families: dict[str, str], time_offset_s: float = 0.0) -> Path:
    prim_font = font_families.get("primary", "Noto Serif SC")
    sec_font = font_families.get("secondary", "Noto Sans SC")
    header = f"""[Script Info]
Title: Anime MAD Editor v1.6.0 Non-Blocking Kinetic Multilingual Lyrics
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: K_Shadow,{prim_font},{int(46 * height / 1080)},&HFF000000,&HFF000000,&H38080C18,&HFF000000,0,0,0,0,100,100,3.2,0,1,3.2,0,5,40,40,0,1
Style: K_Main,{prim_font},{int(46 * height / 1080)},&H00FFFFFF,&H55DCE6F2,&H140A0E1A,&H55080C14,0,0,0,0,100,100,3.2,0,1,1.8,1.2,5,40,40,0,1
Style: K_Sub,{sec_font},{int(28 * height / 1080)},&H00F4F8FF,&H00FFFFFF,&H160A0E1A,&H55080C14,0,0,0,0,100,100,1.8,0,1,1.7,1.0,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def plain(text):
        return str(text).translate(str.maketrans({"\\":"＼", "{":"｛", "}":"｝", "\n":" ", "\r":" "}))
    lines = [header]
    for cue in aligned_cues:
        a = max(0.0, float(cue["start"]) - time_offset_s)
        b = max(a + 0.05, float(cue["end"]) - time_offset_s)
        ax_n, ay_n = cue.get("layout_info", {}).get("anchor_norm", [0.5, 0.87])
        cx, cy = int(round(ax_n * width)), int(round(ay_n * height))
        pal = cue.get("palette", {})
        dark_ink = (cue.get("ink_mode") == "dark_on_light")
        fill_tag = r"\1c&H2A1912&" if dark_ink else r"\1c&HFFFFFF&"
        bord_col = "&HFFFFFF&" if dark_ink else pal.get("halo_ass_bgr", "&H180E0A&")
        tr = cue.get("transform", "none")

        tr_tag = ""
        if tr == "rotate":
            tr_tag = r"\frz7.5"
        elif tr == "perspective_left":
            tr_tag = r"\fry-16\frx4"
        elif tr == "perspective_right":
            tr_tag = r"\fry16\frx4"
        elif tr == "perspective_tilt":
            tr_tag = r"\frx20"

        tok_str = []
        consumed = 0
        for tk in cue.get("tokens") or []:
            edge = round((float(tk["end"]) - max(float(cue["start"]), time_offset_s))*100)
            cs_dur = max(0, edge - consumed)
            consumed += cs_dur
            sc_pct = int(round(float(tk["size_scale"]) * 100.0))
            b_flag = 1 if tk.get("drum_hit") else 0
            tok_str.append(rf"{{\kf{cs_dur}\fscx{sc_pct}\fscy{sc_pct}\b{b_flag}}}{plain(tk['text'])}")
        body = "".join(tok_str) if tok_str else cue["langs"].get(cue["primary_lang"], "")

        lines.append(f"Dialogue: 1,{_ass_ts(a)},{_ass_ts(b)},K_Shadow,,0,0,0,,{{\\pos({cx+2},{cy+2}){tr_tag}\\3c{bord_col}\\blur3.2\\fad(140,180)}}{body}\n")
        lines.append(f"Dialogue: 2,{_ass_ts(a)},{_ass_ts(b)},K_Main,,0,0,0,,{{\\pos({cx},{cy}){tr_tag}{fill_tag}\\3c{bord_col}\\blur0.2\\fad(140,180)}}{body}\n")

        sec_langs = [lk for lk in ("zh", "en", "ja") if lk != cue["primary_lang"] and cue["langs"].get(lk)]
        for si, lk in enumerate(sec_langs):
            sy = min(height - 30, cy + int((46 + si * 30) * height / 1080))
            lines.append(
                f"Dialogue: 2,{_ass_ts(a)},{_ass_ts(b)},K_Sub,,0,0,0,,{{\\pos({cx},{sy}){fill_tag}\\3c{bord_col}\\blur0.2\\fad(160,180)}}{plain(cue['langs'][lk])}\n"
            )

    out_ass.write_text("".join(lines), encoding="utf-8-sig")
    return out_ass


# ---------- 7. Multi-Frame Cue Sampling & End-to-End v1.4.1 Package Builder ----------

def _select_readable_ink(cue, frames, mid_t, width, height, fonts):
    """Compare candidate styles on the same worst-case basis without switching ink mid-line."""
    def evaluate(ink, boost):
        cue.update(ink_mode=ink, contour_boost=boost)
        overlay, box = render_kinetic_cue_rgba(cue, mid_t, width, height, fonts)
        checks = [measure_cue_readability(frame, overlay, box, cue) for frame in frames]
        worst = dict(min(checks, key=lambda row: row["contrast_ratio"]))
        worst["safe_margin_ok"] = all(row["safe_margin_ok"] for row in checks)
        return worst, ink, boost

    normal = evaluate("light_on_dark", 1.)
    choices = [normal]
    if not normal[0]["wcag_aa_pass"] or normal[0]["local_bg_luma"] >= .78:
        choices.append(evaluate("dark_on_light", 1.25))
    if not any(row["wcag_aa_pass"] for row, _, _ in choices):
        choices.extend(evaluate(ink, 1.45) for ink in ("light_on_dark", "dark_on_light"))
    best, ink, boost = max(choices, key=lambda item: (item[0]["safe_margin_ok"],
                                                       item[0]["wcag_aa_pass"], item[0]["contrast_ratio"]))
    cue.update(ink_mode=ink, contour_boost=boost)
    return normal[0], best


def _cue_samples(timeline, a, b):
    """Pick up to four backgrounds. Times refer to primary footage, before compositing."""
    fps = float((timeline or {}).get("fps", 24.))
    clips = (timeline or {}).get("clips") or []
    if not clips:
        return [(None, max(0., a + (b - a) * pos)) for pos in (.2, .5, .8)], [], ["no_timeline"]

    spans, reasons = [], set()
    for i, clip in enumerate(clips, 1):
        c0, c1 = float(clip["out_start"]), float(clip["out_end"])
        if c1 <= a or c0 >= b:
            continue
        n = int(clip.get("frames") or max(1, round((c1 - c0) * fps)))
        # Cover only displayed frames. End seconds are exclusive and rounded in saved plans.
        lo = max(0, math.floor((max(a, c0) - c0) * fps + 1e-3))
        hi = min(n, math.ceil((min(b, c1) - c0) * fps - 1e-3)) - 1
        lo = min(n - 1, lo)
        spans.append((i, clip, n, lo, max(lo, hi)))
        if (clip.get("composite") or {}).get("type", "single") != "single":
            reasons.add("composite")
        if (clip.get("transition_in") or {}).get("frames", 0) > 0:
            reasons.add("transition")
        if not clip.get("source_indices") and (
                clip.get("take_frames", n) != n or
                (clip.get("speed_ramp") or {}).get("mode", "constant_1x") != "constant_1x"):
            reasons.add("estimated_retime")
    if not spans:
        raise ValueError("No authorized clip intersects this cue")
    ids = [span[0] for span in spans]
    if len(spans) > 4:
        spans = [spans[round(j * (len(spans) - 1) / 3)] for j in range(4)]
        reasons.add("sample_cap")

    samples = []
    for j, (i, clip, n, lo, hi) in enumerate(spans):
        mid = (lo + hi) // 2
        if len(spans) == 1:
            slots = [lo, mid, hi]
        elif len(spans) == 2:
            slots = [lo, mid] if j == 0 else [mid, hi]
        elif len(spans) == 3 and j == 0:
            slots = [lo, mid]
        else:
            slots = [mid]
        src0, src1 = float(clip["src_start"]), float(clip["src_end"])
        indices = clip.get("source_indices")
        if indices and len(indices) != n:
            raise ValueError("source_indices length does not match clip frames")
        for f in sorted(set(slots)):
            st = src0 + (indices[f] / fps if indices else (src1 - src0) * f / n)
            if not src0 <= st < src1 or src0 < 0:
                raise ValueError("Lyric sample outside authorized source interval")
            if not samples or samples[-1] != (i, st):
                samples.append((i, st))
    return samples, ids, sorted(reasons)


def _sample_cue_frames_multi(video_path: Path | None, timeline: dict | None, a: float, b: float,
                             ffmpeg: str | None, width: int, height: int, meta: dict | None,
                             *, coverage: dict | None = None) -> list[np.ndarray]:
    """Return backgrounds plus optional audit data. A placeholder is never counted as footage."""
    samples, ids, reasons = _cue_samples(timeline, a, b)
    frames, decoded, failed = [], [], []
    has_source = bool(video_path and Path(video_path).is_file() and ffmpeg)
    if has_source:
        for i, st in samples:
            try:
                arr = effects.decode_frames_rgb24(ffmpeg, Path(video_path), st, 1, (timeline or {}).get("fps", 24.),
                                                 width, height, meta, use_hw_decode=(meta or {}).get("allow_hw", True))
                frames.append(arr[0])
                decoded.append((i, st))
            except (ValueError, OSError, sp.SubprocessError, IndexError):
                failed.append((i, st))
        if not frames:
            raise ValueError("No source frames decoded for lyric review")
        if failed:
            reasons.append("decode_failed")
    else:
        frames.append(np.full((height, width, 3), (24, 34, 52), dtype=np.uint8))
        reasons.append("no_background")
    if (meta or {}).get("proxy"):
        reasons.append("proxy")
    if coverage is not None:
        seen = {i for i, _ in decoded if i is not None}
        coverage.update(total_clips=len(ids), sampled_clips=len(seen),
                        missed_clips=[i for i in ids if i not in seen],
                        planned_samples=len(samples), frames_checked=len(decoded),
                        source_samples=decoded, failed_samples=failed, review_reasons=reasons)
    return frames


def build_kinetic_lyrics_package(lyrics_path: Path, music_data: dict, audio_path: Path | None,
                                 video_path: Path | None, timeline: dict | None, out_dir: Path,
                                 ffmpeg: str | None = None, width: int = 1280, height: int = 720,
                                 style_preset: str = "kinetic_design", enable_occlusion: bool = False,
                                 lang: str = "zh", extra_font_dirs: list[Path] | None = None,
                                 reserve_bottom: bool = False, use_gpu: bool = True, proxy=None,
                                 local_contrast_review: bool = False,
                                 local_contrast_full_scan: bool = False,
                                 local_contrast_max_frames: int = 240,
                                 defer_local_contrast_to_render_tap: bool = False) -> dict:
    """Run complete v1.4.1 non-blocking kinetic typography pipeline."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cues = parse_lyrics_file(lyrics_path)
    win_start = float(timeline["window_start"]) if timeline else float(music_data.get("start", 0.0))
    win_end = float(timeline["window_end"]) if timeline else float(music_data.get("end", 600.0))

    font_audit = fonts_license.discover_and_audit_fonts(extra_dirs=extra_font_dirs)
    sel = font_audit["selected"]
    font_map = {k: (v["path"] if v else "") for k, v in sel.items()}
    font_families = {
        "primary": (sel.get("zh_serif") or sel.get("zh_sans") or {}).get("family", "Noto Serif SC"),
        "secondary": (sel.get("zh_sans") or sel.get("en_sans") or {}).get("family", "Noto Sans SC"),
    }

    base_px = 46 if style_preset == "kinetic_design" else (45 if style_preset == "kinetic_impact" else 42)
    aligned = align_and_modulate_cues(cues, music_data, audio_path, ffmpeg, win_start, win_end, base_font_px=base_px)
    meta = effects.probe_video_meta(ffmpeg, video_path) if (video_path and ffmpeg and Path(video_path).is_file()) else None
    if meta:
        meta["allow_hw"] = use_gpu
        meta["proxy"] = proxy
        # effects.decode_frames_rgb24 explicitly tonemaps HDR streams via zscale/tonemap to BT.709 SDR
        if meta.get("is_hdr"):
            meta["hdr_tonemapped"] = True
    qc_rows = []
    use_pixel_renderer = bool(aligned)
    remediated_count = 0
    occlusion_active_count = 0
    tategaki_count = 0
    dark_ink_count = 0

    previous_zone = ""
    for idx, cue in enumerate(aligned):
        a, b = float(cue["start"]), float(cue["end"])
        mid_t = 0.5 * (a + b)
        active_preset = style_preset
        if timeline and timeline.get("subtitle_overrides"):
            for ov in reversed(timeline["subtitle_overrides"]):
                if float(ov["start"]) <= mid_t < float(ov["end"]):
                    active_preset = ov["subtitle_style"]

        coverage = {}
        overlapped_frames = _sample_cue_frames_multi(video_path, timeline, a, b, ffmpeg, width, height, meta,
                                                     coverage=coverage)
        cue["layout_coverage"] = coverage
        cue["review_layout"] = bool(coverage["review_reasons"])
        rep_frame = overlapped_frames[len(overlapped_frames) // 2]

        req_tr = str(cue.get("transform", "auto"))
        allow_vert = (req_tr in ("auto", "none", "tategaki") and
                      len(list(vertical_cells(cue["tokens"]))) <= int(height*.74/15))
        cue["reserve_bottom"] = reserve_bottom
        cue["active_preset"] = active_preset
        cue["layout_info"] = detect_subject_and_auto_layout(
            overlapped_frames, cue.get("layout", "auto"), active_preset, cue["primary_lang"],
            allow_vertical=allow_vert, reserve_bottom=reserve_bottom, previous_zone=previous_zone
        )
        if cue.get("role") == "accent":
            if (cue["primary_lang"] == "en" or not 1 <= len(list(vertical_cells(cue["tokens"]))) <= 5
                    or reserve_bottom):
                raise ValueError("Accent needs 1–5 CJK cells and a free lower margin")
            sides = ("left_tategaki","right_tategaki")
            side = cue.get("layout")
            if side not in sides:
                side = min(sides, key=cue["layout_info"]["all_zone_scores"].get)
            cue["layout_info"] = detect_subject_and_auto_layout(overlapped_frames,side,
                active_preset, cue["primary_lang"])
            req_tr = "tategaki"
            cue["transform"] = req_tr
        cue["layout_info"]["frames_sampled"] = coverage["frames_checked"]
        previous_zone = cue["layout_info"]["layout_zone"]
        cue["palette"] = match_scene_palette(rep_frame)

        # Assign expressive non-blocking transform aligned with chosen outer channel
        if req_tr == "auto":
            if cue["layout_info"]["orientation"] == "vertical":
                cue["transform"] = "tategaki"
            elif active_preset == "kinetic_design":
                cue["transform"] = "arc_up" if cue["drum_accent_count"] >= 2 and not cue["layout_info"]["is_closeup"] else "none"
            elif active_preset == "kinetic_impact":
                cue["transform"] = "rotate" if cue["drum_accent_count"] >= 2 else "none"
            else:
                cue["transform"] = "none"

        if cue["layout_info"]["orientation"] == "vertical" and cue["transform"] in ("none", "auto", "tategaki"):
            tategaki_count += 1
        if cue["transform"] in ("tategaki", "arc_up", "arc_down", "wave", "perspective_left", "perspective_right", "perspective_tilt") or enable_occlusion or cue.get("occlude"):
            use_pixel_renderer = True

        # Check foreground occlusion confidence (only for center/stage display titles; never chew holes in outer reading rails!)
        cue["occlusion_enabled"] = bool(enable_occlusion or cue.get("occlude"))
        z_cur = str(cue["layout_info"].get("layout_zone", ""))
        is_outer_rail = z_cur in ("bottom_cinema", "right_tategaki", "left_tategaki", "top_sky_strip")
        if cue["occlusion_enabled"] and not is_outer_rail:
            _, occ_conf = compute_foreground_subject_mask(rep_frame)
            cue["occlusion_confidence"] = occ_conf
            cue["occlusion_active"] = bool(occ_conf >= 0.44)
            if cue["occlusion_active"]:
                occlusion_active_count += 1
        else:
            cue["occlusion_confidence"] = 0.0
            cue["occlusion_active"] = False

        # Compare like with like: same held glyphs, same backgrounds, one ink for the whole cue.
        qc_before, qc_after = _select_readable_ink(cue, overlapped_frames, mid_t, width, height, font_map)
        remediated = cue["contour_boost"] != 1.
        dark_ink_count += int(cue["ink_mode"] == "dark_on_light")
        remediated_count += int(remediated)
        cue["readability_qc"] = {
            "contrast_before": qc_before["contrast_ratio"],
            "contrast_after": qc_after["contrast_ratio"],
            "wcag_aa_pass": qc_after["wcag_aa_pass"],
            "safe_margin_ok": qc_after["safe_margin_ok"],
            "cps": qc_after["cps"],
            "cps_ok": qc_after["cps_ok"],
            "ink_mode": cue["ink_mode"],
            "no_dark_box": True,
            "remediated": remediated,
        }
        qc_rows.append({
            "cue_id": cue["id"], "start": cue["start"], "end": cue["end"],
            "primary_lang": cue["primary_lang"], "languages": "|".join(sorted(cue["langs"].keys())),
            "layout_zone": cue["layout_info"]["layout_zone"],
            "orientation": cue["layout_info"]["orientation"],
            "frames_checked": coverage["frames_checked"],
            "total_clips": coverage["total_clips"], "sampled_clips": coverage["sampled_clips"],
            "missed_clips": "|".join(map(str, coverage["missed_clips"])),
            "review_layout": cue["review_layout"], "review_alignment": cue.get("review_alignment", False),
            "review_reasons": "|".join(coverage["review_reasons"]),
            "transform": cue["transform"], "ink_mode": cue["ink_mode"],
            "size_scale": cue["size_scale"], "drum_accents": cue["drum_accent_count"],
            "accent_hex": cue["palette"]["accent_hex"],
            "occlusion_active": cue["occlusion_active"], "occlusion_confidence": cue["occlusion_confidence"],
            "contrast_before": qc_before["contrast_ratio"], "contrast_after": qc_after["contrast_ratio"],
            "wcag_aa_pass": qc_after["wcag_aa_pass"], "safe_margin_ok": qc_after["safe_margin_ok"],
            "cps": qc_after["cps"], "cps_ok":qc_after["cps_ok"], "alignment":cue["alignment"],
            "remediated": remediated,
        })

    ass_path = export_kinetic_ass(aligned, out_dir / "lyrics_kinetic.ass", width, height, font_families, time_offset_s=win_start)
    (out_dir / "lyrics_aligned.json").write_text(json.dumps(aligned, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "font_license_report.json").write_text(json.dumps(font_audit, ensure_ascii=False, indent=2), encoding="utf-8")

    qc_csv = out_dir / "readability_qc.csv"
    if qc_rows:
        with qc_csv.open("w", newline="", encoding="utf-8-sig") as f:
            w_csv = csv.DictWriter(f, fieldnames=list(qc_rows[0].keys()))
            w_csv.writeheader()
            w_csv.writerows(qc_rows)

    pass_count = sum(1 for r in qc_rows if r["wcag_aa_pass"])
    qc_summary = {
        "cue_count": len(aligned),
        "wcag_aa_passed": pass_count,
        "remediated_cues": remediated_count,
        "tategaki_cues": tategaki_count,
        "dark_ink_polarity_cues": dark_ink_count,
        "dark_box_count": 0,
        "no_dark_box_enforced": True,
        "occlusion_active_cues": occlusion_active_count,
        "min_contrast_after": min((r["contrast_after"] for r in qc_rows), default=0.0),
        "all_safe_margins_ok": bool(qc_rows) and all(r["safe_margin_ok"] for r in qc_rows),
        "review_cues": [r["cue_id"] for r in qc_rows if not (
            r["wcag_aa_pass"] and r["cps_ok"] and r["safe_margin_ok"]
            and not r["review_layout"] and not r["review_alignment"])],
        "review_layout": [r["cue_id"] for r in qc_rows if r["review_layout"]],
        "background_verified": bool(qc_rows) and all(not r["review_layout"] for r in qc_rows),
        "open_commercial_fonts_found": len(font_audit["open_commercial_fonts"]),
        "font_license_warnings": font_audit["warnings"],
        "use_pixel_renderer": use_pixel_renderer,
    }
    (out_dir / "lyrics_qc_summary.json").write_text(json.dumps(qc_summary, ensure_ascii=False, indent=2), encoding="utf-8")

    result = {
        "ass_path": str(ass_path),
        "aligned_cues": aligned,
        "font_map": font_map,
        "font_audit": font_audit,
        "qc_summary": qc_summary,
        "use_pixel_renderer": use_pixel_renderer,
        "video_meta": meta,
    }
    rev_on, rev_full, rev_cap = local_readability.resolve_review_flags(
        local_contrast_review, local_contrast_full_scan, local_contrast_max_frames,
    )
    if rev_on and not defer_local_contrast_to_render_tap:
        result["local_contrast_review"] = local_readability.run_local_contrast_review(
            aligned,
            video_path=video_path,
            timeline=timeline,
            ffmpeg=ffmpeg,
            width=width,
            height=height,
            font_map=font_map,
            meta=meta,
            enable_occlusion=enable_occlusion,
            out_dir=out_dir,
            render_diagnostic_fn=render_kinetic_cue_diagnostic,
            fg_mask_fn=compute_foreground_subject_mask,
            decode_frame_fn=effects.decode_frames_rgb24,
            smootherstep_fn=effects.smootherstep,
            full_scan=rev_full,
            max_frames_per_cue=rev_cap,
        )
    elif not rev_on:
        # Prevent stale opt-in diagnostic reports from surviving when toggling ON -> OFF on same out_dir
        for stale in ("local_contrast_review.json", "local_contrast_review.csv"):
            (out_dir / stale).unlink(missing_ok=True)
    return result


def _cue_visual_state_key(cue: dict, t_abs: float, frame_idx: int):
    """Compact deterministic visual state key (decoupled from fade env_alpha so GPU shader handles fades at 240 FPS!)."""
    a, b = float(cue["start"]), float(cue["end"])
    if not (a <= t_abs <= b):
        return None
    fade_in = min(1.0, max(0.0, (t_abs - a) / 0.18))
    fade_out = min(1.0, max(0.0, (b - t_abs) / 0.22))
    if fade_in * fade_out <= 0.01:
        return None
    tr = str(cue.get("transform", "none"))
    if tr == "wave":
        return (cue.get("id", 0), "wave", frame_idx)
    tok_state = []
    for tk in cue.get("tokens") or []:
        t0 = float(tk["start"])
        dt = t_abs - t0
        if dt < 0.0:
            st = 0
        elif dt < .10:
            st = 10 + round(dt * 1000)
        else:
            st = 1  # revealed state
        tok_state.append(st)
    return (cue.get("id", 0), tr, tuple(tok_state))


def create_frame_overlay_compositor(aligned_cues: list[dict], width: int, height: int,
                                    enable_occlusion: bool, font_map: dict[str, str],
                                    use_gpu: bool = True, render_tap=None):
    """Per-frame GPU-Shader-accelerated non-blocking kinetic lyric compositor with sticky texture caching
    and GPU-side `u_opacity` fade modulation (zero Pillow re-renders during fade-in/fade-out!)."""
    cues = sorted(aligned_cues, key=lambda c: float(c["start"]))
    gpu = gpu_shader.get_gpu_service() if use_gpu else None
    rgba_cache = {}
    namespace = object()
    max_layers = max(1, min(12, (48 << 20) // (4 * width * height)))

    def composite_frame(frame_rgb: np.ndarray, prev_rgb: np.ndarray, t_abs: float, frame_idx: int) -> np.ndarray:
        active = [c for c in cues if float(c["start"]) <= t_abs <= float(c["end"])]
        if not active:
            if render_tap is not None:
                render_tap.observe_frame(frame_idx, frame_rgb, frame_rgb, t_abs, None)
            return frame_rgb

        cur_rgb = frame_rgb
        fg_matte_f: np.ndarray | None = None
        fg_matte_u8: np.ndarray | None = None
        fg_checked = False
        rt_state = {} if render_tap is not None else None

        for cue in active:
            a, b = float(cue["start"]), float(cue["end"])
            fade_in = min(1.0, max(0.0, (t_abs - a) / 0.18))
            fade_out = min(1.0, max(0.0, (b - t_abs) / 0.22))
            env_alpha = effects.smootherstep(fade_in) * effects.smootherstep(fade_out)
            if env_alpha <= 0.01:
                continue

            skey = _cue_visual_state_key(cue, t_abs, frame_idx)
            if skey is None:
                continue
            skey = (namespace, id(cue), skey)
            cached = rgba_cache.get(skey)
            if len(rgba_cache) >= max_layers and cached is None:
                rgba_cache.pop(next(iter(rgba_cache)))
            if cached is None:
                # Render once at full opacity (1.0) so GPU shader modulates fade smoothly via u_opacity!
                ov_im, bb = render_kinetic_cue_rgba(cue, t_abs, width, height, font_map, override_env_alpha=1.0)
                if bb == (0, 0, 0, 0):
                    rgba_cache[skey] = (None, (0, 0, 0, 0))
                    continue
                ov_u8 = np.ascontiguousarray(np.asarray(ov_im, dtype=np.uint8))
                rgba_cache[skey] = (ov_u8, bb)
            else:
                ov_u8, bb = cached
                if ov_u8 is None or bb == (0, 0, 0, 0):
                    continue

            zone_name = str(cue.get("layout_info", {}).get("layout_zone", ""))
            is_outer_reading_rail = zone_name in ("bottom_cinema", "right_tategaki", "left_tategaki", "top_sky_strip")
            want_occ = bool(enable_occlusion and cue.get("occlusion_active") and not is_outer_reading_rail)
            if want_occ and not fg_checked:
                fg_checked = True
                matte, conf = compute_foreground_subject_mask(frame_rgb, prev_rgb)
                if conf >= 0.42:
                    fg_matte_f = matte
                    fg_matte_u8 = np.clip(matte * 255.0, 0, 255).astype(np.uint8)

            # Default-ON OpenGL GLSL Shader blending with sticky VRAM texture upload + GPU u_opacity fade!
            # Resting pixels remain exactly aligned. Subpixel motion only during entry/exit and accents.
            drift = .012 * height * (1 - effects.smootherstep(fade_in) - (1 - effects.smootherstep(fade_out)))
            phase = max((math.sin(math.pi * (t_abs-tk["start"]) / .21) ** 2
                         for tk in cue["tokens"] if tk.get("drum_hit") and 0 <= t_abs-tk["start"] < .21), default=0.)
            dy = drift - height * .0025 * phase
            if abs(dy) < .01:
                dy = 0.
            if rt_state is not None:
                rt_state[id(cue)] = {"dy": dy, "fg_matte": fg_matte_f if want_occ else None}
            if gpu is not None and gpu.available:
                blended = gpu.blend_lyric(
                    cur_rgb, ov_u8,
                    lyric_cache_key=(skey, width, height),
                    matte_u8=fg_matte_u8 if want_occ else None,
                    opacity=env_alpha, offset_px=(0., dy),
                )
                if blended is not None:
                    cur_rgb = blended
                    continue

            # Fast ROI-cropped CPU fallback (blends ONLY inside tight glyph bbox!)
            x0, y0, x1, y1 = bb
            if dy:
                y0, y1 = max(0, y0-1+math.floor(dy)), min(height, y1+1+math.ceil(dy))
                row = np.arange(y0, y1) - dy
                low = np.floor(row).astype(int)
                f = (row-low).astype(np.float32)[:,None,None]
                def sample(yy):
                    colors = ov_u8[np.clip(yy,0,height-1),x0:x1].astype(np.float32)
                    colors[(yy < 0) | (yy >= height)] = 0
                    colors[:,:,:3] *= colors[:,:,3:]
                    return colors
                roi_ov = (1-f)*sample(low) + f*sample(low+1)
                roi_ov[:,:,:3] /= np.maximum(.001, roi_ov[:,:,3:])
            else:
                roi_ov = ov_u8[y0:y1,x0:x1].astype(np.float32)
            out_rgb = cur_rgb.copy()
            roi_bg = out_rgb[y0:y1, x0:x1].astype(np.float32)
            roi_a = (roi_ov[:, :, 3:4] / 255.0) * env_alpha
            if want_occ and fg_matte_f is not None:
                roi_a = roi_a * (1.0 - fg_matte_f[y0:y1, x0:x1, None] * 0.94)
            out_rgb[y0:y1, x0:x1] = np.clip(roi_bg * (1.0 - roi_a) + roi_ov[:, :, :3] * roi_a, 0.0, 255.0).astype(np.uint8)
            cur_rgb = out_rgb

        if render_tap is not None:
            render_tap.observe_frame(frame_idx, frame_rgb, cur_rgb, t_abs, rt_state)
        return cur_rgb

    return composite_frame
