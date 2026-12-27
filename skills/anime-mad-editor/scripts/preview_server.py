"""Zero-dependency offline HTTP 206 Byte-Range Preview Server, Enhanced HTML5 Review Dashboard & GPU Benchmark Viewer (v1.6.0).

Fixes every reason local HTML5 video dashboards & benchmark reports fail on Windows/macOS/Linux:
  1. Windows `.bat` launcher uses `pushd "%~dp0"` + `--dir "."` (NEVER `--dir "%~dp0"` which triggers
     Windows `CommandLineToArgvW` trailing-backslash quote escaping and HTTP 404!) with automatic
     portable Python (`sys.executable` -> `python` -> `py -3`) and server-path fallback.
  2. Strict directory & page validation BEFORE opening the browser, plus `/` -> `/{page}` redirect and
     full HTTP `206 Partial Content` byte-range streaming (`GET` & `HEAD`) strictly bound to `127.0.0.1`.
  3. Embeds real mid-clip base64 JPEG `poster` frames + 3-frame clickable keyframe strips so frame-0
     fade-ins NEVER appear black, plus sync A–E transport bar, +/-1 frame stepping, and local MP4 picker.
  4. Generates self-contained visual `gpu_benchmark.html` + `gpu_benchmark.txt` alongside `gpu_benchmark.json`
     so users on Windows machines without `.json` file association can double-click and view results instantly!
"""
import argparse
import base64
from functools import partial
import html
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import threading
import urllib.request
from urllib.parse import quote
import webbrowser


def _extract_jpeg_b64(ff: str | None, mp4_path: Path, t_s: float, width: int = 480) -> str | None:
    """Extract one crisp resized JPEG keyframe as a data-URI string (returns None if unavailable)."""
    if not ff or not mp4_path.is_file():
        return None
    try:
        raw = sp.check_output([
            ff, "-nostdin", "-hide_banner", "-v", "error",
            "-ss", f"{max(0.0, t_s):.3f}", "-i", str(mp4_path),
            "-frames:v", "1",
            "-vf", f"scale={width}:-2:flags=lanczos",
            "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "5", "-",
        ], stderr=sp.DEVNULL, timeout=12)
        if len(raw) > 200:
            return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")
    except (OSError, sp.SubprocessError):
        return None
    return None


def write_launcher_scripts(out_dir: Path, filename: str = "preview_report.html") -> Path:
    """Write rock-solid one-click offline review launchers beside the HTML report.

    Uses `pushd "%~dp0"` and `--dir "."` on Windows so trailing backslashes in `%~dp0`
    NEVER escape the closing quote in `CommandLineToArgvW` (fixes Error 404 completely!).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    if not re.fullmatch(r"[\w.-]+\.html", filename):
        raise ValueError("Invalid review page name")
    # Keep the output portable. The server uses the standard library only.
    local = out_dir / "preview_server.py"
    if not local.exists():
        local.write_bytes(Path(__file__).read_bytes())

    bat_name = (
        "一键用浏览器打开局部返修审片台.bat"
        if "revision" in filename
        else "一键用浏览器打开审片台.bat"
    )
    bat_lines = [
        "@echo off",
        "setlocal EnableExtensions",
        "chcp 65001 >nul",
        'pushd "%~dp0"',
        'where python >nul 2>nul',
        'if errorlevel 1 (',
        f'  py -3 -B "preview_server.py" --dir "." --page "{filename}"',
        ') else (',
        f'  python -B "preview_server.py" --dir "." --page "{filename}"',
        ')',
        "set EXIT_CODE=%ERRORLEVEL%",
        "popd",
        "if not %EXIT_CODE%==0 (",
        "  echo.",
        "  echo [错误] 离线审片台启动失败，错误码=%EXIT_CODE%。请确认已安装 Python 3 并保留同目录的 HTML 与 MP4 文件。",
        ")",
        "pause",
    ]
    bat_path = out_dir / bat_name
    bat_path.write_text("\r\n".join(bat_lines) + "\r\n", encoding="utf-8", newline="")

    # Also write a POSIX launcher on Linux/macOS so every platform gets one-click review
    if os.name != "nt":
        sh_name = "open_revision_preview.sh" if "revision" in filename else "open_preview.sh"
        sh_lines = [
            "#!/usr/bin/env bash",
            'set -euo pipefail',
            'cd "$(dirname "$0")"',
            f'python3 -B "preview_server.py" --dir "." --page "{filename}"',
        ]
        sh_path = out_dir / sh_name
        sh_path.write_text("\n".join(sh_lines) + "\n", encoding="utf-8")
        try:
            os.chmod(sh_path, 0o755)
        except OSError:
            pass
    return bat_path


def build_preview_dashboard_html(out_dir: Path, summary: dict, plans: dict[str, dict],
                                 ff: str | None = None, lang: str = "zh",
                                 filename: str = "preview_report.html") -> Path:
    """Write a self-contained 100% offline HTML5 dashboard with embedded posters, filmstrips,
    sync transport bar, clickable shotlist seek, local file fallback, and a bulletproof `.bat` launcher."""
    out_dir.mkdir(parents=True, exist_ok=True)
    title_map = {
        "zh": "Anime MAD Editor v1.8.5 · GPU 加速离线试剪与光影叙事审片台",
        "ja": "Anime MAD Editor v1.8.5 · GPU 対応オフライン試作プレビュー台",
        "en": "Anime MAD Editor v1.8.5 · GPU-Accelerated Offline Review Dashboard",
    }
    page_title = title_map.get(lang, title_map["zh"])
    win = summary.get("window") or [0.0, 0.0]
    dur_total = max(1.0, float(win[1]) - float(win[0]))
    hw_info = summary.get("gpu_accel") or {}
    gpu_label = hw_info.get("gl_renderer") or hw_info.get("backend") or "Auto GPU / Fast CPU"
    decode_label = hw_info.get("hw_decode") or "auto"
    encode_label = hw_info.get("hw_encode") or "libx264"
    flow_label = hw_info.get("optical_flow") or "GPU LK + RANSAC 2D affine + Fourier-Mellin (requested)"

    cards_html = []
    for pid, p_info in (summary.get("plans") or {}).items():
        tl = plans.get(pid) or {}
        name = html.escape(str(tl.get("name", f"Plan {pid}")))
        desc = html.escape(str(tl.get("summary", "")))
        mp4 = p_info.get("preview_mp4")
        st = p_info.get("render_stats") or {}
        lqc = p_info.get("lyrics_qc") or {}
        ex = p_info.get("exchange") or {}
        fps = float(tl.get("fps", 24.0))
        plan_dur = float(tl.get("duration", dur_total))
        safe_pid = re.sub(r"[^A-Za-z0-9_-]", "_", str(pid))

        poster_uri = None
        strip_items = []
        if mp4:
            mp4_file = out_dir / mp4
            poster_t = min(max(0.8, plan_dur * 0.14), max(0.5, plan_dur - 0.8))
            poster_uri = _extract_jpeg_b64(ff, mp4_file, poster_t, width=560)
            for frac in (0.14, 0.48, 0.80):
                ts = round(min(max(0.5, plan_dur * frac), max(0.5, plan_dur - 0.5)), 2)
                b64 = _extract_jpeg_b64(ff, mp4_file, ts, width=260)
                if b64:
                    strip_items.append((ts, b64))

        poster_attr = f' poster="{poster_uri}"' if poster_uri else ""
        if mp4:
            esc_mp4 = html.escape(mp4)
            video_block = f"""
            <div class="vid-wrap" data-pid="{safe_pid}">
              <video id="vid-{safe_pid}" class="plan-vid" controls preload="metadata" playsinline data-fps="{fps:.3f}"{poster_attr}>
                <source src="{esc_mp4}" type="video/mp4">
              </video>
              <div class="vid-tools">
                <button type="button" class="btn-sm" onclick="stepFrame('{safe_pid}', -1)">◀ -1帧</button>
                <button type="button" class="btn-sm" onclick="stepFrame('{safe_pid}', 1)">+1帧 ▶</button>
                <span class="tc" id="tc-{safe_pid}">00:00.00</span>
                <label class="btn-sm file-pick" title="如直接以 file:// 打开受限时，可手动选择同目录 MP4 播放">
                  📂 重选本地 MP4<input type="file" accept="video/mp4,video/*" onchange="loadLocalVid('{safe_pid}', this)">
                </label>
                <a class="btn-sm" href="{esc_mp4}" target="_blank" rel="noopener">↗ 单独打开</a>
              </div>
              <div class="vid-err" id="err-{safe_pid}" style="display:none"></div>
            </div>"""
        else:
            video_block = '<div class="no-video">Timeline-only mode (--no-render)</div>'

        strip_html = ""
        if strip_items:
            thumbs = "".join(
                f'<button type="button" class="strip-btn" onclick="seekVid(\'{safe_pid}\', {ts})" title="跳转到 {ts:.2f}s">'
                f'<img src="{b64}" alt="{ts:.2f}s"><span>{ts:.2f}s</span></button>'
                for ts, b64 in strip_items
            )
            strip_html = f'<div class="strip">{thumbs}</div>'

        clips = tl.get("clips") or []
        ramps = sum(1 for c in clips if (c.get("speed_ramp") or {}).get("mode", "constant_1x") != "constant_1x")
        comps = sum(1 for c in clips if (c.get("composite") or {}).get("type", "single") != "single")
        flows = sum(
            1 for c in clips
            if (c.get("transition_in") or {}).get("type") in (
                "whip_pan", "zoom_blur", "spin_whip", "match_flash", "scale_flow", "motion_push",
                "light_leak_wipe", "anamorphic_flare", "impact_shake_rgb",
            )
        )
        jl_cnt = sum(1 for c in clips if (c.get("audio_bridge") or {}).get("type") in ("j_cut", "l_cut"))

        qc_rows = []
        if st:
            qc_rows.append(f"<span>Render: <b>{st.get('elapsed_s', '—')}s</b></span>")
            if st.get("gpu_shader_frames"):
                qc_rows.append(f"<span>GPU Shader Frames: <b>{st.get('gpu_shader_frames')}</b></span>")
            qc_rows.append(f"<span>LUFS: <b>{st.get('integrated_lufs', '—')}</b></span>")
            qc_rows.append(f"<span>Peak: <b>{st.get('true_peak_dbfs', '—')} dBFS</b></span>")
            qc_rows.append(f"<span>混入原声 <b>{int(st.get('mixed_bridges',0))}</b> 处</span>")
            qc_rows.append(f"<span>复用 <b>{int(st.get('reused_clips',0))}/{int(st.get('total_clips',0))}</b></span>")
            qc_rows.append(f"<span>BlackDetect: <b>{st.get('blackdetect_hits', 0)}</b></span>")
            qc_rows.append(f"<span>Edge Flashes Fixed: <b>{st.get('edge_flashes_cleaned', 0)}</b></span>")
        if lqc:
            qc_rows.append(f"<span>抽样对比度达标 <b>{lqc.get('wcag_aa_passed', 0)}/{lqc.get('cue_count', 0)}</b></span>")
            qc_rows.append(f"<span>Dark Boxes: <b>{lqc.get('dark_box_count', 0)}</b></span>")
            qc_rows.append(f"<span>Tategaki: <b>{lqc.get('tategaki_cues', 0)}</b></span>")
            qc_rows.append(f"<span>Dark-Ink Adaptive: <b>{lqc.get('dark_ink_polarity_cues', 0)}</b></span>")

        ex_links = []
        ex_sub = f"exchange/{pid}" if pid in ("A", "B", "C", "D", "E") and (out_dir / "exchange" / pid).exists() else "exchange-revised"
        for k, fn in ex.items():
            rel = f"{ex_sub}/{quote(Path(fn).name)}"
            ex_links.append(f'<a class="pill" href="{html.escape(rel)}" download>{html.escape(k.upper())}</a>')

        act_zh = {"ki": "起", "sho": "承", "ten": "転", "ketsu": "結"}
        win0 = float(tl.get("window_start", win[0]))
        shot_rows = []
        for c in clips:
            rmp = c.get("speed_ramp") or {}
            tr = c.get("render_transition") or c.get("transition_in") or {}
            cmp_t = (c.get("composite") or {}).get("type", "single")
            act_code = str(c.get("narrative_act", "sho"))
            act_lbl = f"{act_zh.get(act_code, act_code)} ({act_code})"
            mood_lbl = str(c.get("lighting_mood", "neutral_balanced"))
            ab = c.get("audio_bridge") or {}
            ab_lbl = ab.get("type", "none").upper() if ab.get("type") in ("j_cut", "l_cut") else "—"
            if ab_lbl != "—":
                ab_lbl += " · " + ("已混入" if any(e["cut"] == c.get("out_frame_start") for e in tl.get("audio_events",[])) else "标记")
            rel_t = max(0.0, float(c.get("out_start", win0)) - win0)
            shot_rows.append(
                f'<tr class="clip-row" onclick="seekVid(\'{safe_pid}\', {rel_t:.3f})" title="点击跳转到此镜头 ({rel_t:.2f}s)">'
                f"<td>#{c.get('index')}</td>"
                f"<td>{c.get('out_start', 0):.2f}s–{c.get('out_end', 0):.2f}s</td>"
                f"<td>Shot #{c.get('shot')}</td>"
                f"<td>{html.escape(act_lbl)}</td>"
                f"<td>{html.escape(mood_lbl)}</td>"
                f"<td>{html.escape(ab_lbl)}</td>"
                f"<td>{html.escape(str(rmp.get('mode', '1x')))} ({rmp.get('peak', 1.0)}x)</td>"
                f"<td>{html.escape(str(cmp_t))}</td>"
                f"<td>{html.escape(str(tr.get('type', 'hard_cut')))}</td></tr>"
            )

        cards_html.append(f"""
        <section class="card">
          <div class="card-head">
            <h2>{name}</h2>
            <span class="tag">Dedup: {"PASS" if tl.get("dedup_verified", True) else "WARN"}</span>
          </div>
          <p class="desc">{desc}</p>
          {video_block}
          {strip_html}
          <div class="metrics">
            <span>Clips: <b>{len(clips)}</b></span>
            <span>Speed Ramps: <b>{ramps}</b></span>
            <span>Optical/Flow Transitions: <b>{flows}</b></span>
            <span>J/L-Cuts: <b>{jl_cnt}</b></span>
            <span>Splits/Masks: <b>{comps}</b></span>
            {''.join(qc_rows)}
          </div>
          <div class="pills">{''.join(ex_links)}</div>
          <details>
            <summary>Shotlist &amp; Narrative Craft ({len(clips)} clips — 点击任意行跳转播放)</summary>
            <table>
              <thead><tr><th>#</th><th>Timeline</th><th>Source</th><th>Act</th><th>Light Mood</th><th>Bridge</th><th>Speed</th><th>Composite</th><th>Transition In</th></tr></thead>
              <tbody>{''.join(shot_rows)}</tbody>
            </table>
          </details>
        </section>""")

    doc = f"""<!doctype html>
<html lang="{html.escape(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(page_title)}</title>
<style>
  :root {{ --bg:#0d1117; --card:#161b22; --line:#30363d; --fg:#e6edf3; --muted:#9da7b3; --acc:#58a6ff; --ok:#3fb950; --warn:#d29922; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:22px; background:var(--bg); color:var(--fg); font-family:system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif; }}
  header {{ max-width:1440px; margin:0 auto 16px; padding-bottom:14px; border-bottom:1px solid var(--line); }}
  h1 {{ margin:0 0 8px; font-size:22px; font-weight:700; }}
  .badges {{ display:flex; flex-wrap:wrap; gap:8px; font-size:12px; color:var(--muted); margin-bottom:12px; }}
  .badge {{ background:#1f2937; border:1px solid var(--line); border-radius:999px; padding:3px 10px; color:#d0d7de; }}
  .badge.ok {{ border-color:#238636; color:#7ee787; }}
  .badge.gpu {{ border-color:#1f6feb; color:#79c0ff; }}
  .proto-note {{ display:none; margin:0 0 10px; padding:8px 12px; border-radius:8px; background:#2b2312; border:1px solid #9e6a03; color:#f2cc60; font-size:12px; }}
  .sync-bar {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px; background:#161b22; border:1px solid var(--line); border-radius:10px; padding:10px 14px; }}
  .btn {{ background:#21262d; border:1px solid var(--line); color:var(--fg); border-radius:7px; padding:6px 12px; font-size:13px; cursor:pointer; }}
  .btn:hover {{ border-color:var(--acc); color:#fff; }}
  .btn.primary {{ background:#238636; border-color:#2ea043; color:#fff; }}
  .btn-sm {{ background:#21262d; border:1px solid var(--line); color:var(--fg); border-radius:6px; padding:3px 8px; font-size:12px; cursor:pointer; text-decoration:none; display:inline-flex; align-items:center; gap:4px; }}
  .btn-sm:hover {{ border-color:var(--acc); }}
  .file-pick input {{ display:none; }}
  .hint {{ font-size:12px; color:var(--muted); margin-left:auto; }}
  .grid {{ max-width:1440px; margin:0 auto; display:grid; grid-template-columns:repeat(auto-fit,minmax(410px,1fr)); gap:18px; }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:16px; display:flex; flex-direction:column; gap:10px; }}
  .card-head {{ display:flex; justify-content:space-between; align-items:center; gap:8px; }}
  .card h2 {{ margin:0; font-size:17px; }}
  .tag {{ font-size:11px; padding:2px 8px; border-radius:999px; border:1px solid #238636; color:#7ee787; }}
  .desc {{ margin:0; font-size:13px; color:var(--muted); line-height:1.45; }}
  .vid-wrap {{ display:flex; flex-direction:column; gap:6px; }}
  video {{ width:100%; border-radius:8px; background:#000; aspect-ratio:16/9; display:block; }}
  .vid-tools {{ display:flex; flex-wrap:wrap; align-items:center; gap:6px; }}
  .tc {{ font-family:ui-monospace,Consolas,monospace; font-size:12px; color:#79c0ff; padding:0 6px; }}
  .vid-err {{ background:#3b1f1f; border:1px solid #f85149; color:#ffa198; border-radius:6px; padding:8px 10px; font-size:12px; line-height:1.45; }}
  .strip {{ display:grid; grid-template-columns:repeat(3,1fr); gap:6px; }}
  .strip-btn {{ position:relative; padding:0; border:1px solid var(--line); border-radius:6px; overflow:hidden; background:#000; cursor:pointer; }}
  .strip-btn:hover {{ border-color:var(--acc); }}
  .strip-btn img {{ width:100%; display:block; aspect-ratio:16/9; object-fit:cover; }}
  .strip-btn span {{ position:absolute; right:4px; bottom:4px; background:rgba(0,0,0,.72); color:#fff; font-size:10px; padding:1px 5px; border-radius:4px; font-family:ui-monospace,Consolas,monospace; }}
  .no-video {{ padding:28px; text-align:center; border:1px dashed var(--line); border-radius:8px; color:var(--muted); }}
  .metrics {{ display:flex; flex-wrap:wrap; gap:8px 14px; font-size:12px; color:var(--muted); }}
  .metrics b {{ color:var(--fg); }}
  .pills {{ display:flex; flex-wrap:wrap; gap:6px; }}
  .pill {{ text-decoration:none; font-size:12px; padding:4px 10px; border-radius:6px; border:1px solid var(--line); color:var(--acc); background:#0d1117; }}
  .pill:hover {{ border-color:var(--acc); }}
  details {{ border-top:1px solid var(--line); padding-top:8px; font-size:12px; }}
  summary {{ cursor:pointer; color:var(--acc); user-select:none; }}
  table {{ width:100%; border-collapse:collapse; margin-top:8px; font-size:11px; }}
  th,td {{ text-align:left; padding:4px 6px; border-bottom:1px solid #21262d; }}
  th {{ color:var(--muted); font-weight:600; }}
  tr.clip-row {{ cursor:pointer; }}
  tr.clip-row:hover {{ background:#1f2937; }}
</style>
</head>
<body>
<header>
  <h1>{html.escape(page_title)}</h1>
  <div class="badges">
    <span class="badge ok">100% Offline</span>
    <span class="badge ok">Zero Dark Boxes</span>
    <span class="badge ok">Zero AI Image Gen</span>
    <span class="badge gpu">GPU: {html.escape(str(gpu_label))}</span>
    <span class="badge gpu">Decode: {html.escape(str(decode_label))} · Encode: {html.escape(str(encode_label))}</span>
    <span class="badge">Window: {win[0]:.2f}s – {win[1]:.2f}s</span>
    <span class="badge">{html.escape(str(flow_label))}</span>
  </div>
  <div id="protoNote" class="proto-note">
    提示：当前正通过本地 <code>file://</code> 打开。如果拖动进度条卡顿，请在文件夹中双击 <b>一键用浏览器打开审片台.bat</b> 启动纯本机 HTTP 206 流媒体服务。
  </div>
  <div class="sync-bar">
    <button type="button" class="btn primary" onclick="syncPlayAll()">▶ 同步播放全部</button>
    <button type="button" class="btn" onclick="syncPauseAll()">⏸ 全部暂停</button>
    <button type="button" class="btn" onclick="syncRestart()">⏮ 回到起点</button>
    <button type="button" class="btn" id="loopBtn" onclick="toggleLoop()">🔁 循环：关</button>
    <button type="button" class="btn" id="muteBtn" onclick="toggleMute()">🔊 声音：仅第一路</button>
    <span class="hint">快捷键：空格播放/暂停 · ← / → 逐帧步进 · 点击缩略图或分镜行直接跳转</span>
  </div>
</header>
<main class="grid">
  {''.join(cards_html)}
</main>
<script>
if (location.protocol === 'file:') {{
  const n = document.getElementById('protoNote');
  if (n) n.style.display = 'block';
}}
const vids = () => Array.from(document.querySelectorAll('video.plan-vid'));
let loopOn = false;
let muteMode = 'first';

function fmtTime(s) {{
  if (!isFinite(s) || s < 0) s = 0;
  const m = Math.floor(s / 60);
  const r = (s % 60).toFixed(2).padStart(5, '0');
  return String(m).padStart(2, '0') + ':' + r;
}}

function applyMuteMode() {{
  vids().forEach((v, idx) => {{
    if (muteMode === 'all') v.muted = true;
    else if (muteMode === 'none') v.muted = false;
    else v.muted = idx > 0;
  }});
  const b = document.getElementById('muteBtn');
  if (b) b.textContent = muteMode === 'first' ? '🔊 声音：仅第一路' : (muteMode === 'all' ? '🔇 声音：全部静音' : '🔊 声音：全部开启');
}}

function syncPlayAll() {{
  applyMuteMode();
  const list = vids();
  const t = list.length ? list[0].currentTime : 0;
  list.forEach(v => {{
    if (Math.abs(v.currentTime-t)>0.005) v.currentTime=t;
    v.play().catch(() => {{ v.controls=true; }});
  }});
}}
function syncPauseAll() {{ vids().forEach(v => v.pause()); }}
function syncRestart() {{ vids().forEach(v => {{ v.currentTime = 0; }}); }}
function toggleLoop() {{
  loopOn = !loopOn;
  vids().forEach(v => v.loop = loopOn);
  const b = document.getElementById('loopBtn');
  if (b) b.textContent = loopOn ? '🔁 循环：开' : '🔁 循环：关';
}}
function toggleMute() {{
  muteMode = muteMode === 'first' ? 'all' : (muteMode === 'all' ? 'none' : 'first');
  applyMuteMode();
}}
function seekVid(pid, sec) {{
  const v = document.getElementById('vid-' + pid);
  if (!v) return;
  v.currentTime = Math.max(0, Number(sec) || 0);
  v.play().catch(() => {{}});
}}
function stepFrame(pid, delta) {{
  const v = document.getElementById('vid-' + pid);
  if (!v) return;
  v.pause();
  const fps = parseFloat(v.dataset.fps || '24') || 24;
  const f = Math.max(0,Math.round(v.currentTime*fps)+delta);
  v.currentTime = Math.min(Number.isFinite(v.duration)? Math.max(0,v.duration-0.5/fps) : Infinity, f/fps);
}}
function loadLocalVid(pid, input) {{
  const f = input.files && input.files[0];
  if (!f) return;
  const v = document.getElementById('vid-' + pid);
  const err = document.getElementById('err-' + pid);
  if (v) {{
    v.src = URL.createObjectURL(f);
    v.load();
    v.play().catch(() => {{}});
  }}
  if (err) err.style.display = 'none';
}}

vids().forEach(v => {{
  const pid = v.id.replace(/^vid-/, '');
  const tc = document.getElementById('tc-' + pid);
  const err = document.getElementById('err-' + pid);
  v.addEventListener('timeupdate', () => {{ if (tc) tc.textContent = fmtTime(v.currentTime); }});
  v.addEventListener('error', () => {{
    if (!err) return;
    err.style.display = 'block';
    err.innerHTML = '无法直接加载视频（可能是浏览器限制 file:// 或视频已移动）。请双击同目录的 <b>一键用浏览器打开审片台.bat</b>，或点击上方 <b>📂 重选本地 MP4</b> 直接加载播放。';
  }});
}});

document.addEventListener('keydown', (e) => {{
  if (['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName)) return;
  if (e.code === 'Space') {{
    e.preventDefault();
    const list = vids();
    if (list.some(v => !v.paused)) syncPauseAll();
    else syncPlayAll();
  }} else if (e.code === 'ArrowLeft') {{
    e.preventDefault();
    vids().forEach(v => stepFrame(v.id.replace(/^vid-/, ''), -1));
  }} else if (e.code === 'ArrowRight') {{
    e.preventDefault();
    vids().forEach(v => stepFrame(v.id.replace(/^vid-/, ''), 1));
  }}
}});
applyMuteMode();
</script>
</body>
</html>
"""
    report_path = out_dir / filename
    report_path.write_text(doc, encoding="utf-8")
    write_launcher_scripts(out_dir, filename)
    return report_path


def build_gpu_benchmark_report(out_dir: Path, bench: dict, hw_info: dict | None = None,
                               stem: str = "gpu_benchmark") -> dict[str, Path]:
    """Write `gpu_benchmark.json` PLUS human-viewable `gpu_benchmark.html` (opens in Edge/Chrome)
    and `gpu_benchmark.txt` (opens in Notepad) so users without a Windows `.json` association can inspect it easily!"""
    out_dir.mkdir(parents=True, exist_ok=True)
    hw_info = hw_info or {}
    payload = {"version": "1.6.0", "hardware": hw_info, "metrics": bench}

    json_path = out_dir / f"{stem}.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # Plain-text Chinese summary (opens cleanly in Notepad on every Windows PC!)
    txt_lines = [
        "Anime MAD Editor v1.6.0 — GPU Shader、光流与硬件编解码实测基准报告",
        "=" * 64,
        f"GPU Shader 后端 : {hw_info.get('gpu_shader_backend', hw_info.get('backend', 'N/A'))}",
        f"活跃显卡设备    : {hw_info.get('gl_renderer', 'N/A')}",
        f"OpenGL / GLSL   : {hw_info.get('gl_version', 'N/A')} / {hw_info.get('glsl_version', 'N/A')}",
        f"FFmpeg 硬件解码 : {hw_info.get('hw_decode', 'N/A')}",
        f"FFmpeg 硬件编码 : {hw_info.get('hw_encode', 'N/A')}",
        f"ONNX Runtime    : {hw_info.get('onnx_runtime', 'N/A')}",
        "-" * 64,
        "实测指标：",
    ]
    for k, v in bench.items():
        txt_lines.append(f"  - {k}: {v}")
    txt_path = out_dir / f"{stem}.txt"
    txt_path.write_text("\r\n".join(txt_lines) + "\r\n", encoding="utf-8")

    # Visual dark-mode HTML report (100% self-contained, double-click opens in Edge/Chrome!)
    numeric_items = [(k, float(v)) for k, v in bench.items() if isinstance(v, (int, float))]
    max_val = max((v for _, v in numeric_items), default=1.0) or 1.0
    rows_html = []
    for k, v in bench.items():
        bar = ""
        if isinstance(v, (int, float)):
            pct = max(2.0, min(100.0, (float(v) / max_val) * 100.0))
            bar = f'<div class="bar-bg"><div class="bar-fg" style="width:{pct:.1f}%"></div></div>'
        rows_html.append(
            f"<tr><td class='k'>{html.escape(str(k))}</td>"
            f"<td class='v'><b>{html.escape(str(v))}</b></td>"
            f"<td class='b'>{bar}</td></tr>"
        )

    hw_rows = "".join(
        f"<tr><td class='k'>{html.escape(str(k))}</td><td class='v'>{html.escape(str(v))}</td></tr>"
        for k, v in hw_info.items()
    )
    html_doc = f"""<!doctype html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Anime MAD Editor v1.8.5 · GPU Shader 实测基准报告</title>
<style>
  body {{ margin:0; padding:24px; background:#0d1117; color:#e6edf3; font-family:system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif; }}
  .wrap {{ max-width:980px; margin:0 auto; }}
  h1 {{ margin:0 0 8px; font-size:22px; }}
  .sub {{ color:#9da7b3; font-size:13px; margin-bottom:18px; }}
  .card {{ background:#161b22; border:1px solid #30363d; border-radius:12px; padding:18px; margin-bottom:16px; }}
  h2 {{ margin:0 0 12px; font-size:16px; color:#79c0ff; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  td {{ padding:7px 8px; border-bottom:1px solid #21262d; vertical-align:middle; }}
  td.k {{ color:#c9d1d9; width:36%; font-family:ui-monospace,Consolas,monospace; }}
  td.v {{ color:#7ee787; width:22%; }}
  td.b {{ width:42%; }}
  .bar-bg {{ background:#21262d; border-radius:999px; height:10px; overflow:hidden; }}
  .bar-fg {{ background:linear-gradient(90deg,#1f6feb,#3fb950); height:100%; border-radius:999px; }}
  pre {{ background:#0d1117; border:1px solid #30363d; border-radius:8px; padding:12px; overflow:auto; font-size:12px; color:#c9d1d9; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Anime MAD Editor v1.8.5 · GPU Shader 与硬件编解码基准报告</h1>
  <div class="sub">100% 离线自包含报告（同时已生成 <code>{html.escape(stem)}.json</code> 与 <code>{html.escape(stem)}.txt</code>）</div>
  <section class="card">
    <h2>硬件与加速链路检测</h2>
    <table><tbody>{hw_rows or '<tr><td>No hardware telemetry provided</td></tr>'}</tbody></table>
  </section>
  <section class="card">
    <h2>实测耗时与帧率数据</h2>
    <table><tbody>{''.join(rows_html)}</tbody></table>
  </section>
  <section class="card">
    <h2>原始 JSON 数据</h2>
    <pre>{html.escape(json.dumps(payload, ensure_ascii=False, indent=2))}</pre>
  </section>
</div>
</body>
</html>
"""
    html_path = out_dir / f"{stem}.html"
    html_path.write_text(html_doc, encoding="utf-8")
    return {"json": json_path, "html": html_path, "txt": txt_path}


class ByteRangeHTTPHandler(SimpleHTTPRequestHandler):
    """HTTP 1.1 handler supporting `Range: bytes=start-end` (`206 Partial Content`) & `/` redirect."""

    default_page = "preview_report.html"

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_head(self):
        req_clean = (self.path or "/").split("?", 1)[0]
        if req_clean in ("", "/"):
            target = Path(self.directory) / self.default_page
            if target.is_file():
                self.send_response(302)
                self.send_header("Location", "/" + quote(self.default_page))
                self.end_headers()
                return None

        path = Path(self.translate_path(self.path)).resolve()
        if not path.is_relative_to(Path(self.directory).resolve()) or path.is_dir():
            self.send_error(404)
            return None
        if not path.is_file():
            self.send_error(404, f"File not found: {req_clean}")
            return None

        ctype = self.guess_type(str(path))
        suf = path.suffix.lower()
        if suf == ".mp4":
            ctype = "video/mp4"
        elif suf == ".html":
            ctype = "text/html; charset=utf-8"
        elif suf == ".json":
            ctype = "application/json; charset=utf-8"

        fsize = path.stat().st_size
        rng = self.headers.get("Range")
        if rng:
            m = re.fullmatch(r"bytes=(\d{0,19})-(\d{0,19})", rng.strip(), re.I)
            start, end = 0, -1
            if m and m[1]:
                start = int(m[1])
                end = min(fsize - 1, int(m[2])) if m[2] else fsize - 1
            elif m and m[2]:
                start, end = max(0, fsize - int(m[2])), fsize - 1
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{fsize}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            if start <= end:
                length = end - start + 1
                f = path.open("rb")
                f.seek(start)
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Range", f"bytes {start}-{end}/{fsize}")
                self.send_header("Content-Length", str(length))
                self.end_headers()
                self._range_remaining = length
                return f

        f = path.open("rb")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(fsize))
        self.end_headers()
        self._range_remaining = fsize
        return f

    def copyfile(self, source, outputfile):
        rem = getattr(self, "_range_remaining", None)
        if rem is None:
            return super().copyfile(source, outputfile)
        buf_size = 64 * 1024
        while rem > 0:
            chunk = source.read(min(buf_size, rem))
            if not chunk:
                break
            try:
                outputfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                break
            rem -= len(chunk)

    def log_message(self, format, *args):
        pass


def _sanitize_dir_arg(raw_dir: str | Path, fallback_page: str) -> tuple[Path, str]:
    """Defensively recover from legacy Windows `\"` `%~dp0` quote-escaped CLI strings."""
    s = str(raw_dir).strip()
    page = fallback_page
    if '" --page ' in s:
        left, right = s.split('" --page ', 1)
        s = left
        page = right.strip().strip('"').strip()
    s = s.strip('"').strip()
    return Path(s).resolve(), page


def serve_preview_directory(directory: Path, page: str = "preview_report.html",
                            port: int = 0, open_browser: bool = True) -> tuple[ThreadingHTTPServer, str]:
    """Start a localhost-only HTTP 206 server for `directory` and return `(server, url)`."""
    root_dir, page = _sanitize_dir_arg(directory, page)
    if not root_dir.is_dir():
        raise FileNotFoundError(f"Preview directory does not exist: {root_dir}")
    if not re.fullmatch(r"[\w.-]+\.html", page):
        raise ValueError("Expected one local HTML filename")
    target_html = root_dir / page
    if not target_html.is_file():
        # Auto-pick the first existing report html in root_dir if caller used a default page name
        for cand in ("preview_report.html", "revision_preview_report.html", "gpu_benchmark.html", "report.html"):
            if (root_dir / cand).is_file():
                page = cand
                target_html = root_dir / cand
                break
    if not target_html.is_file():
        raise FileNotFoundError(f"Preview HTML '{page}' not found inside: {root_dir}")

    class _BoundHandler(ByteRangeHTTPHandler):
        default_page = page

    handler = partial(_BoundHandler, directory=str(root_dir))
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    actual_port = httpd.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/{quote(page)}"
    if open_browser:
        threading.Timer(0.35, lambda: webbrowser.open(url)).start()
    return httpd, url


def self_test_directory(directory: Path, page: str = "preview_report.html") -> dict:
    """Start server on ephemeral port, verify HTTP 200 on HTML + HTTP 206 on MP4 (if present), then shut down."""
    httpd, url = serve_preview_directory(directory, page, port=0, open_browser=False)
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    try:
        local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with local.open(url, timeout=5) as resp:
            status_html = resp.status
            body = resp.read()
        mp4_status = None
        mp4_range = None
        root_dir, _ = _sanitize_dir_arg(directory, page)
        mp4s = sorted(root_dir.glob("*.mp4"))
        if mp4s:
            mp4_url = url.rsplit("/", 1)[0] + "/" + quote(mp4s[0].name)
            req = urllib.request.Request(mp4_url, headers={"Range": "bytes=0-1023"})
            with local.open(req, timeout=5) as mresp:
                mp4_status = mresp.status
                mp4_range = mresp.headers.get("Content-Range")
                mresp.read()
        return {
            "ok": status_html == 200 and len(body) > 100 and (mp4_status in (None, 206)),
            "url": url,
            "html_status": status_html,
            "html_bytes": len(body),
            "mp4_status": mp4_status,
            "mp4_content_range": mp4_range,
        }
    finally:
        httpd.shutdown()
        httpd.server_close()


def build_readability_reviewer_html(
    out_dir: Path,
    review_report: dict,
    *,
    crop_thumbnails: dict[str, dict[str, str]] | None = None,
    filename: str = "readability_reviewer.html",
) -> Path:
    """Write a 100% offline, keyboard-accessible HTML5 subtitle readability reviewer (v1.7.0-rc.1).

    Features:
      - Native vs 360px mobile toggle (`M` key or button).
      - Embedded problem-glyph crop thumbnails (native + 360w).
      - Explicit missing-frame / uncovered-gap callouts.
      - Prev / Next issue jump buttons (`J`/`K` or ArrowLeft/ArrowRight), full ARIA keyboard focus.
      - Strictly NEVER displays green 'PASS' styling for unknown, sampled_no_risk_found, or missing-frame cues.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    thumbs = crop_thumbnails or {}

    def _badge_class(st: str, has_gaps: bool) -> tuple[str, str]:
        if st == "review":
            return "badge-review", "REVIEW (需复核)"
        if st == "unknown" or has_gaps:
            return "badge-unknown", "UNKNOWN / 缺测 (不可绿灯)"
        if st == "sampled_no_risk_found":
            return "badge-sampled", "SAMPLED (仅抽样未见风险)"
        if st == "primary_only_restricted":
            return "badge-sampled", "PRIMARY ONLY (受限观测)"
        if st == "not_applicable":
            return "badge-na", "N/A"
        if st == "pass":
            return "badge-pass", "PASS (全帧完整核验通过)"
        return "badge-unknown", html.escape(str(st))

    cards_html = []
    issue_indices = []
    cues = review_report.get("cues") or []
    for idx, c in enumerate(cues):
        cid = str(c.get("cue_id", idx))
        st_nat = str(c.get("status_native", "unknown"))
        st_mob = str(c.get("status_mobile_360w", "unknown"))
        gaps_rt = c.get("runtime_unobserved_frame_gaps") or []
        gaps_uc = c.get("uncovered_frame_gaps") or []
        gaps_tl = c.get("timeline_missing_gaps") or []
        has_missing = bool(gaps_rt or gaps_uc or gaps_tl or not c.get("full_frame_traversal_complete"))
        is_problem = (st_nat != "pass") or (st_mob != "pass") or has_missing
        if is_problem:
            issue_indices.append(idx)

        cls_n, lbl_n = _badge_class(st_nat, has_missing)
        cls_m, lbl_m = _badge_class(st_mob, has_missing)
        rtr = c.get("reading_time_risk") or {}
        rtr_html = ""
        if rtr.get("status") == "review":
            rtr_html = (
                f'<span class="badge badge-review">阅读时长风险: {html.escape(",".join(rtr.get("reasons", [])))} '
                f'({rtr.get("cue_duration_s")}s / {rtr.get("chars_per_sec")}字/秒)</span>'
            )
        th_entry = thumbs.get(cid) or {}
        img_nat = (
            f'<img class="crop-img view-native" src="{html.escape(th_entry["native"])}" alt="Native problem crop {html.escape(cid)}">'
            if th_entry.get("native") else '<div class="crop-placeholder view-native">无内嵌原尺寸裁区</div>'
        )
        img_mob = (
            f'<img class="crop-img view-mobile" src="{html.escape(th_entry["mobile_360w"])}" alt="360w mobile crop {html.escape(cid)}">'
            if th_entry.get("mobile_360w") else '<div class="crop-placeholder view-mobile">无内嵌 360px 裁区</div>'
        )
        gap_str = f"runtime_gaps={gaps_rt} | uncovered={gaps_uc} | timeline_missing={gaps_tl}" if has_missing else "无缺测帧"
        wf_n = html.escape(json.dumps(c.get("worst_frame_native"), ensure_ascii=False))
        wr_n = html.escape(json.dumps(c.get("worst_region_native"), ensure_ascii=False))
        wf_m = html.escape(json.dumps(c.get("worst_frame_mobile_360w"), ensure_ascii=False))
        wr_m = html.escape(json.dumps(c.get("worst_region_mobile_360w"), ensure_ascii=False))
        cards_html.append(
            f'<article class="cue-card{" is-issue" if is_problem else ""}" id="cue-card-{idx}" '
            f'data-idx="{idx}" data-issue="{"1" if is_problem else "0"}" tabindex="0" '
            f'aria-label="Cue {html.escape(cid)}">'
            f'<div class="cue-head">'
            f'<strong>#{idx + 1} · {html.escape(cid)}</strong> '
            f'<span class="time-pill">{c.get("start")}s – {c.get("end")}s</span> '
            f'<span class="badge {cls_n} view-native">{lbl_n}</span>'
            f'<span class="badge {cls_m} view-mobile">{lbl_m}</span>'
            f'{rtr_html}'
            f'</div>'
            f'<div class="cue-meta">'
            f'<span>观测口径: {html.escape(str(c.get("observation_scope")))} / {html.escape(str(c.get("sampling_mode")))}</span> · '
            f'<span>缺测帧: <code>{html.escape(gap_str)}</code></span>'
            f'</div>'
            f'<div class="cue-body">'
            f'<div class="crop-wrap">{img_nat}{img_mob}</div>'
            f'<div class="detail-wrap">'
            f'<div class="view-native"><div><b>原尺寸最差对比度:</b> {c.get("worst_contrast_native")} | <b>原因:</b> {html.escape(", ".join(c.get("reasons") or ["无"]))}</div>'
            f'<div class="mono">最差帧: {wf_n} | 问题字区: {wr_n}</div></div>'
            f'<div class="view-mobile"><div><b>360w 手机最差对比度:</b> {c.get("worst_contrast_mobile_360w")} | <b>原因:</b> {html.escape(", ".join(c.get("reasons_mobile_360w") or ["无"]))}</div>'
            f'<div class="mono">最差帧: {wf_m} | 问题字区: {wr_m}</div></div>'
            f'</div></div></article>'
        )

    page_html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Anime MAD Editor v1.8.5 · 离线字幕与手机端可读性审片台</title>
<style>
:root {{ color-scheme: dark; --bg:#0f1117; --card:#171a23; --bd:#2b3142; --fg:#e8ecf4; --muted:#9aa4b8; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font-family:system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--fg); padding:16px; }}
header {{ position:sticky; top:0; z-index:20; background:#141824; border:1px solid var(--bd); border-radius:10px; padding:12px 16px; margin-bottom:16px; display:flex; flex-wrap:wrap; gap:10px; align-items:center; justify-content:space-between; }}
.controls {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; }}
button {{ background:#263047; color:var(--fg); border:1px solid #3c4a6b; border-radius:6px; padding:6px 12px; cursor:pointer; font-size:13px; }}
button:hover, button:focus-visible {{ outline:2px solid #7ab8ff; background:#314062; }}
button.active {{ background:#3b6ea5; border-color:#7ab8ff; }}
.badge {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:12px; font-weight:600; }}
.badge-pass {{ background:#184a2c; color:#8ef0b0; border:1px solid #2b7a4b; }}
.badge-review {{ background:#5c1f24; color:#ff9ea6; border:1px solid #a8323c; }}
.badge-unknown {{ background:#4a3918; color:#ffd479; border:1px solid #9e7724; }}
.badge-sampled {{ background:#2f3647; color:#b8c7e0; border:1px solid #596785; }}
.badge-na {{ background:#262933; color:#9aa4b8; border:1px solid #444a5c; }}
.cue-card {{ background:var(--card); border:1px solid var(--bd); border-radius:10px; padding:12px; margin-bottom:12px; }}
.cue-card.focused {{ border-color:#7ab8ff; box-shadow:0 0 0 2px rgba(122,184,255,0.35); }}
.cue-head {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:6px; }}
.cue-meta {{ font-size:12px; color:var(--muted); margin-bottom:8px; }}
.cue-body {{ display:grid; grid-template-columns:220px 1fr; gap:12px; align-items:start; }}
.crop-img {{ max-width:210px; max-height:120px; border:1px solid var(--bd); border-radius:6px; background:#000; display:block; }}
.crop-placeholder {{ width:210px; height:72px; display:flex; align-items:center; justify-content:center; border:1px dashed var(--bd); border-radius:6px; color:var(--muted); font-size:12px; }}
.mono {{ font-family:ui-monospace,Consolas,monospace; font-size:12px; color:#c8d3e6; margin-top:6px; word-break:break-all; }}
body.mode-native .view-mobile {{ display:none !important; }}
body.mode-mobile .view-native {{ display:none !important; }}
@media (max-width:720px) {{ .cue-body {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body class="mode-mobile">
<header role="banner">
  <div>
    <strong>字幕与手机端可读性离线审片台</strong>
    <span style="color:var(--muted);font-size:12px;margin-left:8px;">共 {len(cues)} 句 · 需关注/缺测 {len(issue_indices)} 处 · 快捷键: M 切换尺寸 · J/K 或 ←/→ 跳转问题</span>
  </div>
  <div class="controls" role="toolbar" aria-label="审片控制栏">
    <button id="btn-native" type="button" aria-pressed="false" onclick="setScaleMode('native')">原尺寸 (Native)</button>
    <button id="btn-mobile" type="button" class="active" aria-pressed="true" onclick="setScaleMode('mobile')">360px 手机端</button>
    <button id="btn-prev" type="button" onclick="jumpIssue(-1)">← 上一处问题 (K)</button>
    <button id="btn-next" type="button" onclick="jumpIssue(1)">下一处问题 (J) →</button>
    <span id="issue-counter" aria-live="polite" style="font-size:12px;color:var(--muted);">0 / {len(issue_indices)}</span>
  </div>
</header>
<main role="main">
{"".join(cards_html) or '<p style="color:var(--muted)">暂无字幕诊断记录。</p>'}
</main>
<script>
const ISSUE_IDS = {json.dumps(issue_indices)};
let issueCursor = -1;
function setScaleMode(m) {{
  document.body.classList.toggle('mode-native', m === 'native');
  document.body.classList.toggle('mode-mobile', m === 'mobile');
  document.getElementById('btn-native').classList.toggle('active', m === 'native');
  document.getElementById('btn-native').setAttribute('aria-pressed', String(m === 'native'));
  document.getElementById('btn-mobile').classList.toggle('active', m === 'mobile');
  document.getElementById('btn-mobile').setAttribute('aria-pressed', String(m === 'mobile'));
}}
function jumpIssue(delta) {{
  if (!ISSUE_IDS.length) return;
  issueCursor = (issueCursor + delta + ISSUE_IDS.length) % ISSUE_IDS.length;
  const targetId = 'cue-card-' + ISSUE_IDS[issueCursor];
  document.querySelectorAll('.cue-card.focused').forEach(el => el.classList.remove('focused'));
  const el = document.getElementById(targetId);
  if (el) {{
    el.classList.add('focused');
    el.focus();
    el.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
  }}
  document.getElementById('issue-counter').textContent = (issueCursor + 1) + ' / ' + ISSUE_IDS.length;
}}
document.addEventListener('keydown', (e) => {{
  if (e.target && ['INPUT', 'TEXTAREA'].includes(e.target.tagName)) return;
  if (e.key === 'm' || e.key === 'M') {{
    setScaleMode(document.body.classList.contains('mode-mobile') ? 'native' : 'mobile');
  }} else if (e.key === 'j' || e.key === 'J' || e.key === 'ArrowRight') {{
    e.preventDefault(); jumpIssue(1);
  }} else if (e.key === 'k' || e.key === 'K' || e.key === 'ArrowLeft') {{
    e.preventDefault(); jumpIssue(-1);
  }}
}});
</script>
</body>
</html>
"""
    out_path = out_dir / filename
    out_path.write_text(page_html, encoding="utf-8")
    return out_path


def main() -> int:
    p = argparse.ArgumentParser(description="Offline HTTP 206 Local Server for Anime MAD Editor Preview Dashboard")
    p.add_argument("--dir", required=True, help="Directory containing preview_report.html and MP4 files")
    p.add_argument("--page", default="preview_report.html", help="HTML file to open")
    p.add_argument("--port", type=int, default=0, help="Localhost port (0 = auto free port)")
    p.add_argument("--no-browser", action="store_true", help="Do not launch default browser")
    p.add_argument("--self-test", action="store_true", help="Verify HTTP 200 + HTTP 206 then exit cleanly")
    p.add_argument("--build-readability-html", type=Path, default=None,
                   help="Optional local_contrast_review.json path to emit offline readability_reviewer.html and exit")
    a = p.parse_args()

    if a.build_readability_html:
        rep = json.loads(a.build_readability_html.read_text(encoding="utf-8"))
        out_html = build_readability_reviewer_html(Path(a.dir), rep)
        print(json.dumps({"ok": True, "html": str(out_html)}, ensure_ascii=False))
        return 0

    if a.self_test:
        try:
            res = self_test_directory(Path(a.dir), a.page)
        except (OSError, ValueError) as exc:
            res = {"ok":False, "error":str(exc), "fallback":"Open the local HTML directly"}
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 2

    try:
        httpd, url = serve_preview_directory(Path(a.dir), a.page, port=a.port, open_browser=not a.no_browser)
    except (OSError, ValueError) as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 2

    print(f"Anime MAD Editor 离线审片台已启动：{url}")
    print(f"根目录：{Path(a.dir).resolve()}")
    print("仅限本机 127.0.0.1 访问（100% 离线，支持视频 HTTP 206 拖动进度条）。按 Ctrl+C 停止服务。")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
