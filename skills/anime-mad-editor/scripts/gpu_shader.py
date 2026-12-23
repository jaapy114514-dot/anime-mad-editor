"""Default-ON Cross-Platform OpenGL 3.3+/4.6 GLSL GPU Shader & Universal FFmpeg Hardware Acceleration Engine (v1.6.0).

Universal GPU design — ensures EVERY user across Windows, Linux, and macOS (NVIDIA / AMD / Intel / Apple Silicon)
and across Codex / Antigravity / CLI gets hardware acceleration out of the box with ZERO extra `pip` packages:
  1. GPU Shader Backends (priority order, single-owner dedicated GPU worker thread):
       - Windows : Native zero-pip Win32 WGL OpenGL 3.3+/4.6 (`ctypes` `opengl32.dll`, works on NVIDIA / AMD / Intel)
       - Linux   : Native zero-pip Headless EGL OpenGL 3.3+ (`ctypes` `libEGL.so.1` + `libOpenGL.so.0`, rejects llvmpipe)
       - macOS   : Native zero-pip Headless CGL OpenGL 3.2/3.3 Core (`ctypes` `OpenGL.framework`, Apple Silicon & Intel)
       - Fallback: Optional `moderngl` standalone context when installed, then clean fast ROI-cropped CPU NumPy.
  2. 6 Real compiled GLSL 330 Core Shaders (statically validated with Khronos `glslangValidator`):
       - `VERTEX_GLSL`               : Zero-VBO full-screen triangle.
       - `TRANSITION_FRAG_GLSL`      : 11 pro AMV transitions — whip_pan, zoom_blur (in/out), spin_whip (cw/ccw),
                                       match_flash, scale_flow, motion_push, optical_bloom, luma_dissolve,
                                       **light_leak_wipe** (NEW v1.5.1!), **anamorphic_flare** (NEW v1.5.1!),
                                       **impact_shake_rgb** (NEW v1.5.1!).
       - `COMPOSITE_FRAG_GLSL`       : split_2h, split_2v, split_3v, mask_diag, mask_circle, mask_letterbox.
       - `LYRIC_BLEND_FRAG_GLSL`     : sticky-VRAM RGBA lyric blend + GPU `u_opacity` fade + optional occlusion matte.
       - `OPTICAL_FLOW_LK_FRAG_GLSL` : GPU 7x7 Gradient-constancy LK (Brightness + Gradient Constancy)
                                       structure-tensor dense optical flow + anime texture energy map!
       - `ATMOSPHERE_LIGHT_FRAG_GLSL`: NEW v1.5.1! Non-destructive highlight-thresholded film Halation Glow
                                       + subtle beat-breathing cinematic vignette (preserves dark anime line-art).
  3. Universal Live-Probed FFmpeg Hardware Decode & Encode (`detect_hw_pipeline`):
       - Live-tests hardware decode on a real synthetic H.264 stream (never blindly assumes CUDA on AMD/Intel PCs!).
       - Live-tests hardware H.264 encode (`h264_nvenc` / `h264_amf` / `h264_qsv` / `h264_videotoolbox` / `h264_mf` / `libx264`).
"""
import atexit
import ctypes
from ctypes import c_char_p, c_float, c_int, c_uint, c_void_p
import ctypes.util
import os
from pathlib import Path
import queue
import shutil
import subprocess as sp
import sys
import tempfile
import threading

import numpy as np


def split_stage(index, count, animate):
    """Retain the 2+2 frame reveal, compressing it for short inserts."""
    if not animate or count <= 1:
        return 2
    if count < 5:
        return min(2, (2 * index) // (count - 1))
    return min(2, index // 2)



# ---------- 1. Six GLSL 330 Core Shaders (Validated with Khronos glslangValidator) ----------

VERTEX_GLSL = """#version 330 core
out vec2 v_uv;
void main() {
    vec2 pos = vec2((gl_VertexID == 1) ? 3.0 : -1.0, (gl_VertexID == 2) ? 3.0 : -1.0);
    gl_Position = vec4(pos, 0.0, 1.0);
    v_uv = 0.5 * pos + 0.5;
}
"""

TRANSITION_FRAG_GLSL = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_texA;
uniform sampler2D u_texB;
// 0=luma_dissolve, 1=scale_flow, 2=motion_push, 3=optical_bloom, 4=whip_pan, 5=zoom_blur,
// 6=match_flash, 7=spin_whip, 8=light_leak_wipe, 9=anamorphic_flare, 10=impact_shake_rgb
uniform int u_mode;
uniform float u_u;        // linear progress (0..1)
uniform float u_dt;
uniform float u_dir;      // 0=left/in/cw/warm, 1=right, 2=up, 3=down, 4=diag, 5=out/ccw/cool
uniform vec2 u_res;

vec2 mirrorUV(vec2 uv) {
    vec2 m = mod(abs(uv), 2.0);
    return vec2(m.x > 1.0 ? 2.0 - m.x : m.x, m.y > 1.0 ? 2.0 - m.y : m.y);
}

vec3 sampleZoom(sampler2D tex, vec2 uv, float sc) {
    vec2 zuv = (uv - 0.5) / max(0.25, sc) + 0.5;
    return texture(tex, mirrorUV(zuv)).rgb;
}

vec3 dirBlur(sampler2D tex, vec2 uv, vec2 step_uv) {
    vec3 acc = vec3(0.0);
    acc += texture(tex, mirrorUV(uv - step_uv * 1.00)).rgb * 0.06;
    acc += texture(tex, mirrorUV(uv - step_uv * 0.72)).rgb * 0.10;
    acc += texture(tex, mirrorUV(uv - step_uv * 0.45)).rgb * 0.13;
    acc += texture(tex, mirrorUV(uv - step_uv * 0.20)).rgb * 0.15;
    acc += texture(tex, mirrorUV(uv)).rgb                  * 0.16;
    acc += texture(tex, mirrorUV(uv + step_uv * 0.20)).rgb * 0.15;
    acc += texture(tex, mirrorUV(uv + step_uv * 0.45)).rgb * 0.13;
    acc += texture(tex, mirrorUV(uv + step_uv * 0.72)).rgb * 0.10;
    acc += texture(tex, mirrorUV(uv + step_uv * 1.00)).rgb * 0.06;
    return acc / 1.04;
}

vec3 radialZoomBlur(sampler2D tex, vec2 uv, float baseSc, float spread) {
    vec3 acc = vec3(0.0);
    float wsum = 0.0;
    for (int k = -4; k <= 4; ++k) {
        float t = float(k) / 4.0;
        float w = 1.0 - 0.65 * abs(t);
        float sc = max(0.70, baseSc + t * spread);
        acc += sampleZoom(tex, uv, sc) * w;
        wsum += w;
    }
    return acc / wsum;
}

vec3 spinBlur(sampler2D tex, vec2 uv, float baseAngle, float spreadRad) {
    float aspect = u_res.x / max(1.0, u_res.y);
    vec2 p = uv - 0.5;
    p.x *= aspect;
    vec3 acc = vec3(0.0);
    float wsum = 0.0;
    for (int k = -5; k <= 5; ++k) {
        float t = float(k) / 5.0;
        float w = 1.0 - 0.60 * abs(t);
        float ang = baseAngle + t * spreadRad;
        float c = cos(ang);
        float sn = sin(ang);
        vec2 rp = vec2(p.x * c - p.y * sn, p.x * sn + p.y * c);
        rp.x /= aspect;
        acc += texture(tex, mirrorUV(rp + 0.5)).rgb * w;
        wsum += w;
    }
    return acc / wsum;
}

vec3 screenBlend(vec3 base, vec3 light) {
    return 1.0 - (1.0 - clamp(base, 0.0, 1.0)) * (1.0 - clamp(light, 0.0, 1.0));
}

void main() {
    float u = clamp(u_u, 0.0, 1.0);
    float s = u*u*u*(10.0+u*(6.0*u-15.0));
    vec3 col = vec3(0.0);

    if (u_mode == 1) {
        vec3 fa = sampleZoom(u_texA, v_uv, 1.0 + 0.060 * s);
        vec3 fb = sampleZoom(u_texB, v_uv, 1.060 - 0.060 * s);
        col = mix(fa, fb, s);
    } else if (u_mode == 2) {
        float coord = v_uv.x;
        vec2 shAxis = vec2(1.0, 0.0);
        float signDir = 1.0;
        if (u_dir > 0.5 && u_dir < 1.5) { coord = 1.0 - v_uv.x; signDir = -1.0; }
        else if (u_dir >= 1.5 && u_dir < 2.5) { coord = 1.0 - v_uv.y; shAxis = vec2(0.0, 1.0); signDir = 1.0; }
        else if (u_dir >= 2.5 && u_dir < 3.5) { coord = v_uv.y; shAxis = vec2(0.0, 1.0); signDir = -1.0; }
        else if (u_dir >= 3.5) { coord = 0.65 * v_uv.x + 0.35 * v_uv.y; signDir = 1.0; }
        float mask = clamp((s * 1.18 - 0.09 - coord) / 0.14 + 0.5, 0.0, 1.0);
        vec2 off = shAxis * (signDir * (1.0 - s) * (32.0 / max(1.0, u_res.x)));
        vec3 fa = texture(u_texA, v_uv).rgb;
        vec3 fb = texture(u_texB, mirrorUV(v_uv - off)).rgb;
        col = mix(fa, fb, mask);
    } else if (u_mode == 3) {
        vec3 base = mix(texture(u_texA, v_uv).rgb, texture(u_texB, v_uv).rgb, s);
        float bell = pow(sin(u * 3.14159265), 1.6);
        vec3 tint = vec3(1.05, 0.98, 0.90);
        vec3 glow = max(base, vec3(45.0 / 255.0)) * (0.48 * bell) * tint;
        col = clamp(base + glow, 0.0, 1.0);
    } else if (u_mode == 4) {
        bool horiz = (u_dir < 1.5 || u_dir >= 3.5);
        float signDir = (u_dir < 0.5 || (u_dir >= 1.5 && u_dir < 2.5) || u_dir >= 3.5) ? -1.0 : 1.0;
        vec2 axisVec = horiz ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
        float v = u * (1.0 - u);
        float span = horiz ? u_res.x : u_res.y;
        float blurAmp = min(min(0.032, 34.0/span), 7.5 * v * v * u_dt);
        float offA = signDir * s;
        float offB = -signDir * (1.0 - s);
        vec3 fa = dirBlur(u_texA, v_uv - axisVec * offA, axisVec * blurAmp);
        vec3 fb = dirBlur(u_texB, v_uv - axisVec * offB, axisVec * blurAmp);
        float bl = clamp((u - 0.34) / 0.32, 0.0, 1.0);
        float bls = bl * bl * (3.0 - 2.0 * bl);
        col = mix(fa, fb, bls);
    } else if (u_mode == 5) {
        float bell = pow(sin(u * 3.14159265), 1.35);
        bool zoomOut = (u_dir > 4.5);
        float scA = zoomOut ? (1.0 / (1.0 + 0.24 * pow(u, 1.7))) : (1.0 + 0.28 * pow(u, 1.7));
        float scB = zoomOut ? (1.0 + 0.22 * pow(1.0 - u, 1.7)) : (1.0 + 0.24 * pow(1.0 - u, 1.7));
        float spread = min(0.085, 0.119 * u_dt) * bell;
        vec3 fa = radialZoomBlur(u_texA, v_uv, scA, spread);
        vec3 fb = radialZoomBlur(u_texB, v_uv, scB, spread);
        float bl = clamp((u - 0.30) / 0.40, 0.0, 1.0);
        float bls = bl * bl * (3.0 - 2.0 * bl);
        col = clamp(mix(fa, fb, bls) * (1.0 + 0.08 * bell), 0.0, 1.0);
    } else if (u_mode == 6) {
        float bell = pow(sin(u * 3.14159265), 2.1);
        float sc = 1.0 + 0.032 * bell;
        vec3 base = (u < 0.5) ? sampleZoom(u_texA, v_uv, sc) : sampleZoom(u_texB, v_uv, sc);
        vec3 tint = vec3(1.0, 248.0 / 255.0, 236.0 / 255.0);
        col = mix(base, tint, 0.58 * bell);
    } else if (u_mode == 7) {
        float bell = pow(sin(u * 3.14159265), 1.30);
        float sgn = (u_dir > 4.5) ? -1.0 : 1.0;
        float angA = sgn * 0.42 * pow(u, 2.0);
        float angB = -sgn * 0.42 * pow(1.0 - u, 2.0);
        float spread = 0.14 * bell;
        vec3 fa = spinBlur(u_texA, v_uv, angA, spread);
        vec3 fb = spinBlur(u_texB, v_uv, angB, spread);
        float bl = clamp((u - 0.32) / 0.36, 0.0, 1.0);
        float bls = bl * bl * (3.0 - 2.0 * bl);
        col = clamp(mix(fa, fb, bls) * (1.0 + 0.06 * bell), 0.0, 1.0);
    } else if (u_mode == 8) {
        // light_leak_wipe (NEW v1.5.1!): Procedural organic golden-hour / twilight film light-leak sweep!
        float bell = pow(sin(u * 3.14159265), 1.25);
        float sweepX = mix(-0.25, 1.25, s);
        float wave = 0.07 * sin(v_uv.y * 6.2 + u * 5.0) + 0.04 * cos(v_uv.y * 11.0 - u * 3.5);
        float dist = v_uv.x - (sweepX + wave);
        float cutMask = smoothstep(-0.22, 0.22, -dist);
        vec3 base = mix(texture(u_texA, v_uv).rgb, texture(u_texB, v_uv).rgb, cutMask);
        float band1 = exp(-pow(dist / 0.24, 2.0));
        float band2 = exp(-pow((dist + 0.16) / 0.16, 2.0));
        float cornerGlow = exp(-pow(length(v_uv - vec2(sweepX, 0.22)) / 0.42, 2.0));
        bool coolTone = (u_dir > 4.5);
        vec3 c1 = coolTone ? vec3(0.45, 0.78, 1.00) : vec3(1.00, 0.62, 0.24);
        vec3 c2 = coolTone ? vec3(0.75, 0.60, 1.00) : vec3(1.00, 0.36, 0.42);
        vec3 leak = (c1 * band1 * 0.72 + c2 * band2 * 0.48 + vec3(1.0, 0.94, 0.85) * cornerGlow * 0.35) * bell;
        col = screenBlend(base, leak);
    } else if (u_mode == 9) {
        // anamorphic_flare (NEW v1.5.1!): Highlight-extracted horizontal cinema anamorphic lens flare cut!
        float bell = pow(sin(u * 3.14159265), 1.65);
        vec3 base = mix(texture(u_texA, v_uv).rgb, texture(u_texB, v_uv).rgb, smoothstep(0.32, 0.68, u));
        vec3 streak = vec3(0.0);
        for (int k = -6; k <= 6; ++k) {
            float fk = float(k) / 6.0;
            vec2 suv = mirrorUV(v_uv + vec2(fk * 0.18 * bell, 0.0));
            vec3 sa = texture(u_texA, suv).rgb;
            vec3 sb = texture(u_texB, suv).rgb;
            vec3 sm = mix(sa, sb, s);
            float lum = dot(sm, vec3(0.2126, 0.7152, 0.0722));
            float hi = smoothstep(0.55, 0.95, lum);
            float w = 1.0 - 0.75 * abs(fk);
            streak += sm * hi * w;
        }
        streak /= 6.5;
        float horizBand = exp(-pow((v_uv.y - 0.48) / 0.065, 2.0)) * exp(-pow((v_uv.x - 0.5) / 0.52, 2.0));
        bool coolTone = (u_dir > 4.5);
        vec3 flareTint = coolTone ? vec3(0.55, 0.82, 1.0) : vec3(1.0, 0.84, 0.58);
        vec3 optical = (streak * 1.15 * flareTint + flareTint * horizBand * 0.52) * bell;
        col = screenBlend(base, optical);
    } else if (u_mode == 10) {
        // impact_shake_rgb (NEW v1.5.1!): Beat-impact damped spring camera shake + subtle radial RGB split!
        float bell = pow(sin(u * 3.14159265), 1.35);
        float decay = exp(-abs(u - 0.5) * 4.5);
        float sx = sin(u * 28.0) * 0.016 * decay * bell;
        float sy = cos(u * 34.0 + 1.1) * 0.013 * decay * bell;
        float sc = 1.0 + 0.048 * bell;
        vec2 baseUV = (v_uv - 0.5) / sc + 0.5 + vec2(sx, sy);
        vec2 rad = (v_uv - 0.5) * (0.012 * bell);
        if (u < 0.5) {
            float r = texture(u_texA, mirrorUV(baseUV + rad)).r;
            float g = texture(u_texA, mirrorUV(baseUV)).g;
            float b = texture(u_texA, mirrorUV(baseUV - rad)).b;
            col = vec3(r, g, b);
        } else {
            float r = texture(u_texB, mirrorUV(baseUV + rad)).r;
            float g = texture(u_texB, mirrorUV(baseUV)).g;
            float b = texture(u_texB, mirrorUV(baseUV - rad)).b;
            col = vec3(r, g, b);
        }
        col = clamp(col * (1.0 + 0.14 * bell), 0.0, 1.0);
    } else {
        col = mix(texture(u_texA, v_uv).rgb, texture(u_texB, v_uv).rgb, s);
    }

    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
"""

COMPOSITE_FRAG_GLSL = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_tex0;
uniform sampler2D u_tex1;
uniform sampler2D u_tex2;
uniform int u_mode;       // 0=split_2h, 1=split_2v, 2=split_3v, 3=mask_diag, 4=mask_circle, 5=mask_letterbox
uniform float u_p;        // animation ease progress (0..1)
uniform float u_divider;  // divider thickness in normalized coords
uniform vec2 u_res;
uniform int u_stage;      // for split_3v staged reveal (0,1,2)

vec3 sampleFit(sampler2D tex, vec2 panelUV, float panelAspect) {
    float srcAspect = u_res.x / max(1.0, u_res.y);
    vec2 uv = panelUV;
    if (srcAspect > panelAspect) {
        float scale = panelAspect / srcAspect;
        uv.x = (uv.x - 0.5) * scale + 0.5;
    } else {
        float scale = srcAspect / max(0.05, panelAspect);
        uv.y = (uv.y - 0.5) * scale + 0.5;
    }
    return texture(tex, clamp(uv, 0.0, 1.0)).rgb;
}

void main() {
    float t = clamp(u_p, 0.0, 1.0);
    float ease = t*t*t*(10.0+t*(6.0*t-15.0));
    float aspect = u_res.x / max(1.0, u_res.y);
    vec3 divCol = vec3(238.0 / 255.0, 244.0 / 255.0, 252.0 / 255.0);
    vec3 col = texture(u_tex0, v_uv).rgb;

    if ((u_mode == 0 || u_mode == 1) && u_stage < 0) {
        // An opt-in integer cut has the same centre crop and half-open divider as CPU.
        ivec2 q = ivec2(gl_FragCoord.xy);
        int extent = int(u_mode == 0 ? u_res.y : u_res.x);
        int split = -u_stage-1;
        int coord = u_mode == 0 ? q.y : q.x;
        int width = int(round(u_divider*float(extent)));
        int line = max(0, split-width/2);
        int j = coord < split ? coord+(extent-split)/2 : coord-split+(extent/2)/2;
        if (u_mode == 0) q.y = j; else q.x = j;
        col = coord < split ? texelFetch(u_tex0,q,0).rgb : texelFetch(u_tex1,q,0).rgb;
        if (split < extent && coord >= line && coord < line+width) col = divCol;
    } else if (u_mode == 0) {
        float splitY = 1.0 - 0.5 * ease;
        if (v_uv.y < splitY) {
            col = sampleFit(u_tex0, vec2(v_uv.x, v_uv.y / splitY), aspect / splitY);
        }
        if (v_uv.y >= splitY) {
            col = sampleFit(u_tex1, vec2(v_uv.x, (v_uv.y - splitY) * 2.0), aspect * 2.0);
        }
        if (abs(v_uv.y - splitY) < u_divider * 0.5 && splitY < 0.999) {
            col = divCol;
        }
    } else if (u_mode == 1) {
        float splitX = 1.0 - 0.5 * ease;
        if (v_uv.x < splitX) {
            col = sampleFit(u_tex0, vec2(v_uv.x / splitX, v_uv.y), aspect * splitX);
        }
        if (v_uv.x >= splitX) {
            col = sampleFit(u_tex1, vec2((v_uv.x - splitX) * 2.0, v_uv.y), aspect * 0.5);
        }
        if (abs(v_uv.x - splitX) < u_divider * 0.5 && splitX < 0.999) {
            col = divCol;
        }
    } else if (u_mode == 2) {
        // Render the same integer crop and half-open divider as the CPU, even at odd widths.
        ivec2 p = ivec2(gl_FragCoord.xy);
        int w = int(u_res.x);
        int a = u_stage == 1 ? w/2 : w/3;
        int b = u_stage == 1 ? w : 2*a;
        int line = int(round(u_divider * u_res.x));
        int x = p.x;
        if (u_stage > 0) {
            int lo = x < a ? 0 : (x < b ? a : b);
            int hi = x < a ? a : (x < b ? b : w);
            p.x = x - lo + (w - (hi-lo))/2;
            col = x < a ? texelFetch(u_tex0,p,0).rgb :
                  (x < b ? texelFetch(u_tex1,p,0).rgb : texelFetch(u_tex2,p,0).rgb);
            int da = max(0,a-line/2);
            int db = max(0,b-line/2);
            if ((x >= da && x < da+line) || (u_stage == 2 && x >= db && x < db+line)) {
                col = divCol;
            }
        }
    } else if (u_mode == 3) {
        float diag = v_uv.x + (v_uv.y - 0.5) * 0.34;
        float thresh = 1.15 - ease * 0.65;
        float a = clamp((diag - thresh) / 0.008 + 0.5, 0.0, 1.0);
        float glow = exp(-pow((diag - thresh) / 0.0035, 2.0)) * (210.0 / 255.0);
        vec3 b = texture(u_tex1, v_uv).rgb;
        col = clamp(mix(col, b, a) + vec3(glow), 0.0, 1.0);
    } else if (u_mode == 4) {
        vec2 d = vec2((v_uv.x - 0.5) * aspect, v_uv.y - 0.5);
        float dist = length(d);
        float maxR = length(vec2(0.5 * aspect, 0.5)) * 1.05;
        float rad = 0.16 + ease * (maxR - 0.16);
        float m = clamp((rad - dist) / 0.015 + 0.5, 0.0, 1.0);
        float ring = exp(-pow((dist - rad) / 0.006, 2.0)) * (1.0 - ease * 0.8) * (160.0 / 255.0);
        col = clamp(mix(col * 0.22, col, m) + vec3(ring), 0.0, 1.0);
    } else if (u_mode == 5) {
        float bh = 0.11 * ease;
        if (v_uv.y < bh || v_uv.y > 1.0 - bh) {
            col = vec3(0.0);
        }
    }

    fragColor = vec4(col, 1.0);
}
"""

LYRIC_BLEND_FRAG_GLSL = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_frame;
uniform sampler2D u_lyric;
uniform sampler2D u_matte;
uniform int u_use_matte;
uniform float u_opacity;
uniform vec2 u_offset_px;
void main() {
    vec3 base = texture(u_frame, v_uv).rgb;
    // Raster is straight alpha. Filter premultiplied samples to avoid dark fringes.
    vec2 size = vec2(textureSize(u_lyric, 0));
    vec2 pixel = v_uv * size - 0.5 - u_offset_px;
    vec2 f = fract(pixel);
    vec4 acc = vec4(0.0);
    for (int y=0; y<2; ++y) for (int x=0; x<2; ++x) {
        vec2 p = floor(pixel) + vec2(x,y);
        if (any(lessThan(p,vec2(0))) || any(greaterThanEqual(p,size))) continue;
        vec4 c = texelFetch(u_lyric, ivec2(p), 0);
        acc += vec4(c.rgb*c.a, c.a) * (x==0?1.0-f.x:f.x) * (y==0?1.0-f.y:f.y);
    }
    vec4 ov = vec4(acc.rgb / max(1e-6,acc.a),acc.a);
    float a = ov.a * clamp(u_opacity, 0.0, 1.0);
    if (u_use_matte != 0) {
        float m = texture(u_matte, v_uv).r;
        a = a * (1.0 - m * 0.94);
    }
    vec3 outCol = mix(base, ov.rgb, a);
    fragColor = vec4(clamp(outCol, 0.0, 1.0), 1.0);
}
"""

# 5th Shader (Upgraded v1.5.1!): Gradient-constancy LK (Brightness + Gradient Constancy)
# GPU 7x7 structure-tensor dense optical flow + anime texture energy map!
OPTICAL_FLOW_LK_FRAG_GLSL = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_grayA;
uniform sampler2D u_grayB;
uniform sampler2D u_prevFlow;
uniform vec2 u_res;
uniform float u_reg;
uniform float u_gamma;   // Brox gradient-constancy weight (illumination invariance under anime flashes!)

vec2 gradOf(sampler2D tex, vec2 p, vec2 texel) {
    float l = texture(tex, clamp(p - vec2(texel.x, 0.0), vec2(0.0), vec2(1.0))).r * 255.0;
    float r = texture(tex, clamp(p + vec2(texel.x, 0.0), vec2(0.0), vec2(1.0))).r * 255.0;
    float u = texture(tex, clamp(p - vec2(0.0, texel.y), vec2(0.0), vec2(1.0))).r * 255.0;
    float d = texture(tex, clamp(p + vec2(0.0, texel.y), vec2(0.0), vec2(1.0))).r * 255.0;
    return vec2(0.5 * (r - l), 0.5 * (d - u));
}

void main() {
    vec2 texel = 1.0 / max(u_res, vec2(1.0));
    vec2 prev = texture(u_prevFlow, v_uv).xy;

    float sxx = 0.0;
    float syy = 0.0;
    float sxy = 0.0;
    float sxt = 0.0;
    float syt = 0.0;
    float texEnergy = 0.0;

    for (int dy = -3; dy <= 3; ++dy) {
        for (int dx = -3; dx <= 3; ++dx) {
            vec2 p = clamp(v_uv + vec2(float(dx), float(dy)) * texel, vec2(0.0), vec2(1.0));
            vec2 gA = gradOf(u_grayA, p, texel);
            float aC = texture(u_grayA, p).r * 255.0;
            vec2 pb = clamp(p + prev * texel, vec2(0.0), vec2(1.0));
            float bW = texture(u_grayB, pb).r * 255.0;
            float it = bW - aC;

            // Brightness constancy normal equations
            sxx += gA.x * gA.x;
            syy += gA.y * gA.y;
            sxy += gA.x * gA.y;
            sxt += gA.x * it;
            syt += gA.y * it;
            texEnergy += gA.x * gA.x + gA.y * gA.y;

            // Brox Gradient Constancy (2nd-order derivatives keep ink contours locked during exposure/flare flashes!)
            if (u_gamma > 0.001) {
                vec2 gB = gradOf(u_grayB, pb, texel);
                vec2 gAL = gradOf(u_grayA, clamp(p - vec2(texel.x, 0.0), vec2(0.0), vec2(1.0)), texel);
                vec2 gAR = gradOf(u_grayA, clamp(p + vec2(texel.x, 0.0), vec2(0.0), vec2(1.0)), texel);
                vec2 gAU = gradOf(u_grayA, clamp(p - vec2(0.0, texel.y), vec2(0.0), vec2(1.0)), texel);
                vec2 gAD = gradOf(u_grayA, clamp(p + vec2(0.0, texel.y), vec2(0.0), vec2(1.0)), texel);
                float ixx = 0.5 * (gAR.x - gAL.x);
                float ixy = 0.5 * (gAD.x - gAU.x);
                float iyy = 0.5 * (gAD.y - gAU.y);
                vec2 gt = gB - gA;
                sxx += u_gamma * (ixx * ixx + ixy * ixy);
                syy += u_gamma * (ixy * ixy + iyy * iyy);
                sxy += u_gamma * (ixx * ixy + ixy * iyy);
                sxt += u_gamma * (ixx * gt.x + ixy * gt.y);
                syt += u_gamma * (ixy * gt.x + iyy * gt.y);
            }
        }
    }

    float a11 = sxx + u_reg;
    float a22 = syy + u_reg;
    float det = a11 * a22 - sxy * sxy;
    vec2 delta = vec2(0.0);
    if (det > 1e-4) {
        float invDet = 1.0 / det;
        delta.x = -(a22 * sxt - sxy * syt) * invDet;
        delta.y = -(-sxy * sxt + a11 * syt) * invDet;
    }
    delta = clamp(delta, vec2(-4.5), vec2(4.5));
    vec2 nextFlow = clamp(prev + delta, vec2(-24.0), vec2(24.0));
    fragColor = vec4(nextFlow.x, nextFlow.y, texEnergy, 1.0);
}
"""

# 6th Shader (NEW v1.5.1!): Non-destructive highlight-thresholded film Halation Glow & subtle vignette
ATMOSPHERE_LIGHT_FRAG_GLSL = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_frame;
uniform vec2 u_res;
uniform float u_halation;  // 0..0.45 soft highlight halation strength
uniform float u_vignette;  // 0..0.25 subtle cinematic edge framing
uniform float u_warmth;    // -1 (cool twilight) .. +1 (warm golden hour)

void main() {
    vec3 base = texture(u_frame, v_uv).rgb;
    vec2 stepUV = 5.0 / max(u_res, vec2(1.0));
    vec3 bloom = vec3(0.0);
    float wsum = 0.0;
    for (int dy = -2; dy <= 2; ++dy) {
        for (int dx = -2; dx <= 2; ++dx) {
            float w = exp(-0.35 * float(dx * dx + dy * dy));
            vec2 suv = clamp(v_uv + vec2(float(dx), float(dy)) * stepUV, vec2(0.0), vec2(1.0));
            vec3 c = texture(u_frame, suv).rgb;
            float lum = dot(c, vec3(0.2126, 0.7152, 0.0722));
            float hi = smoothstep(0.72, 0.98, lum);
            bloom += c * hi * w;
            wsum += w;
        }
    }
    bloom /= max(1e-4, wsum);
    vec3 tint = mix(vec3(0.86, 0.94, 1.08), vec3(1.08, 0.94, 0.82), clamp(0.5 + 0.5 * u_warmth, 0.0, 1.0));
    vec3 hal = bloom * tint * clamp(u_halation, 0.0, 0.50);
    hal *= clamp((dot(base,vec3(0.2126,0.7152,0.0722))-0.08)/0.22,0.0,1.0);
    vec3 col = 1.0 - (1.0 - base) * (1.0 - clamp(hal, 0.0, 0.65));

    vec2 p = (v_uv - 0.5) * vec2(1.15, 1.0);
    float vmask = 1.0 - clamp(u_vignette, 0.0, 0.30) * smoothstep(0.38, 0.85, length(p));
    col *= vmask;
    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
"""

# 7th Shader (NEW v1.7.0-rc.1, opt-in isolated): Highlight Soft-Rolloff (exact 0/1 endpoint passthrough)
HIGHLIGHT_ROLLOFF_FRAG_GLSL = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_frame;
uniform float u_knee;      // e.g. 0.72
uniform float u_beta;      // e.g. 0.55 (0..1.2); 0 = identity
uniform int u_domain;      // 0 = display_domain, 1 = sRGB, 2 = BT.709

float srgbToLinear(float c) {
    if (u_domain == 2) return c < 0.081 ? c/4.5 : pow((c+0.099)/1.099, 1.0/0.45);
    return (c <= 0.04045) ? (c / 12.92) : pow((c + 0.055) / 1.055, 2.4);
}
float linearToSrgb(float c) {
    if (u_domain == 2) return c < 0.018 ? c*4.5 : 1.099*pow(c, 0.45)-0.099;
    float x = clamp(c, 0.0, 1.0);
    return (x <= 0.0031308) ? (x * 12.92) : (1.055 * pow(x, 1.0 / 2.4) - 0.055);
}

float rolloffCurve(float v, float k, float beta) {
    if (v <= k || v >= 1.0 || beta <= 0.0) {
        return v;
    }
    float span = max(1e-6, 1.0 - k);
    float t = clamp((v - k) / span, 0.0, 1.0);
    float h = t - beta * t * t * (1.0 - t);
    return k + span * h;
}

void main() {
    vec3 col = texture(u_frame, v_uv).rgb;
    if (u_beta <= 0.0) {
        fragColor = vec4(col, 1.0);
        return;
    }
    if (u_domain != 0) {
        vec3 lin = vec3(srgbToLinear(col.r), srgbToLinear(col.g), srgbToLinear(col.b));
        float peak = max(lin.r, max(lin.g, lin.b));
        if (peak > u_knee && peak < 1.0) {
            float newPeak = rolloffCurve(peak, u_knee, u_beta);
            lin = lin * (newPeak / max(peak, 1e-6));
        } else { fragColor = vec4(col, 1.0); return; }
        vec3 outC = vec3(linearToSrgb(lin.r), linearToSrgb(lin.g), linearToSrgb(lin.b));
        fragColor = vec4(clamp(outC, 0.0, 1.0), 1.0);
    } else {
        float peak = max(col.r, max(col.g, col.b));
        if (peak > u_knee && peak < 1.0) {
            float newPeak = rolloffCurve(peak, u_knee, u_beta);
            col = col * (newPeak / max(peak, 1e-6));
        }
        fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
    }
}
"""


def validate_glsl_with_glslang(glslang_path: str | None = None) -> dict:
    """Optionally validate all bundled GLSL 330 shaders, including optional highlight rolloff, with Khronos `glslangValidator`."""
    exe = glslang_path or os.environ.get("MAD_GLSLANG_BIN") or shutil.which("glslangValidator")
    if not exe:
        vk = os.environ.get("VULKAN_SDK")
        if vk:
            cand = Path(vk) / "Bin" / ("glslangValidator.exe" if os.name == "nt" else "glslangValidator")
            if cand.is_file():
                exe = str(cand)
    if not exe:
        return {"available": False, "validated": False, "shaders": {}}
    results = {}
    all_ok = True
    with tempfile.TemporaryDirectory() as td:
        specs = [
            ("quad.vert", VERTEX_GLSL),
            ("transition.frag", TRANSITION_FRAG_GLSL),
            ("composite.frag", COMPOSITE_FRAG_GLSL),
            ("lyric_blend.frag", LYRIC_BLEND_FRAG_GLSL),
            ("optical_flow_lk.frag", OPTICAL_FLOW_LK_FRAG_GLSL),
            ("atmosphere_light.frag", ATMOSPHERE_LIGHT_FRAG_GLSL),
            ("highlight_rolloff.frag", HIGHLIGHT_ROLLOFF_FRAG_GLSL),
        ]
        for fname, src in specs:
            p = Path(td) / fname
            p.write_text(src, encoding="utf-8")
            r = sp.run([exe, str(p)], capture_output=True, text=True, encoding="utf-8", errors="replace")
            ok = (r.returncode == 0)
            all_ok = all_ok and ok
            results[fname] = {"ok": ok, "log": (r.stdout + r.stderr).strip()}
    return {"available": True, "validated": all_ok, "exe": exe, "shaders": results}


# ---------- 2. OpenGL Constants & Shared GLSL 330 Pipeline Core ----------

_GL_VENDOR = 0x1F00
_GL_RENDERER = 0x1F01
_GL_VERSION = 0x1F02
_GL_SHADING_LANGUAGE_VERSION = 0x8B8C
_GL_FRAGMENT_SHADER = 0x8B30
_GL_VERTEX_SHADER = 0x8B31
_GL_COMPILE_STATUS = 0x8B81
_GL_LINK_STATUS = 0x8B82
_GL_TEXTURE_2D = 0x0DE1
_GL_TEXTURE0 = 0x84C0
_GL_TEXTURE_MIN_FILTER = 0x2801
_GL_TEXTURE_MAG_FILTER = 0x2800
_GL_TEXTURE_WRAP_S = 0x2802
_GL_TEXTURE_WRAP_T = 0x2803
_GL_LINEAR = 0x2601
_GL_CLAMP_TO_EDGE = 0x812F
_GL_RGB = 0x1907
_GL_RGBA = 0x1908
_GL_RED = 0x1903
_GL_RGB8 = 0x8051
_GL_RGBA8 = 0x8058
_GL_R8 = 0x8229
_GL_RGBA32F = 0x8814
_GL_UNSIGNED_BYTE = 0x1401
_GL_FLOAT = 0x1406
_GL_UNPACK_ALIGNMENT = 0x0CF5
_GL_PACK_ALIGNMENT = 0x0D05
_GL_FRAMEBUFFER = 0x8D40
_GL_COLOR_ATTACHMENT0 = 0x8CE0
_GL_FRAMEBUFFER_COMPLETE = 0x8CD5
_GL_TRIANGLES = 0x0004


def _is_software_renderer(renderer: str) -> bool:
    low = (renderer or "").lower()
    return any(tok in low for tok in ("gdi generic", "llvmpipe", "softpipe", "swrast", "microsoft basic render"))


class _BaseNativeGLPipeline:
    """Shared OpenGL 3.3+ FBO/Shader/Texture pipeline used identically by Windows WGL, Linux EGL, and macOS CGL."""

    backend_name = "opengl_glsl"

    def _init_gl_resources(self, gl_lib, proc_loader, call_conv):
        self.gl = gl_lib
        self._proc_loader = proc_loader
        self._call_conv = call_conv

        self.gl.glGetString.argtypes = [c_uint]
        self.gl.glGetString.restype = c_char_p

        self.vendor = (self.gl.glGetString(_GL_VENDOR) or b"").decode("utf-8", "replace")
        self.renderer = (self.gl.glGetString(_GL_RENDERER) or b"").decode("utf-8", "replace")
        self.version = (self.gl.glGetString(_GL_VERSION) or b"").decode("utf-8", "replace")
        self.glsl_version = (self.gl.glGetString(_GL_SHADING_LANGUAGE_VERSION) or b"").decode("utf-8", "replace")

        if _is_software_renderer(self.renderer) or not self.glsl_version:
            self.close()
            raise RuntimeError(f"Software/legacy OpenGL renderer skipped: {self.renderer!r}")

        self._bind_gl_functions()
        self.gl.glPixelStorei(_GL_UNPACK_ALIGNMENT, 1)
        self.gl.glPixelStorei(_GL_PACK_ALIGNMENT, 1)

        vao = c_uint(0)
        self.glGenVertexArrays(1, ctypes.byref(vao))
        self.vao = vao.value
        self.glBindVertexArray(self.vao)

        self.prog_transition = self._build_program(VERTEX_GLSL, TRANSITION_FRAG_GLSL, "transition")
        self.prog_composite = self._build_program(VERTEX_GLSL, COMPOSITE_FRAG_GLSL, "composite")
        self.prog_lyric = self._build_program(VERTEX_GLSL, LYRIC_BLEND_FRAG_GLSL, "lyric_blend")
        self.prog_flow_lk = self._build_program(VERTEX_GLSL, OPTICAL_FLOW_LK_FRAG_GLSL, "optical_flow_lk")
        self.prog_atmo = self._build_program(VERTEX_GLSL, ATMOSPHERE_LIGHT_FRAG_GLSL, "atmosphere_light")
        self.prog_rolloff = self._build_program(VERTEX_GLSL, HIGHLIGHT_ROLLOFF_FRAG_GLSL, "highlight_rolloff")

        fbos = (c_uint * 2)()
        self.glGenFramebuffers(2, fbos)
        self.fbo = fbos[0]
        self.flow_fbo = fbos[1]

        tex_ids = (c_uint * 10)()
        self.gl.glGenTextures(10, tex_ids)
        self.out_tex = tex_ids[0]
        self.in_tex = [tex_ids[1], tex_ids[2], tex_ids[3]]
        self.lyric_tex = tex_ids[4]
        self.matte_tex = tex_ids[5]
        self.flow_gray_a = tex_ids[6]
        self.flow_gray_b = tex_ids[7]
        self.flow_prev_tex = tex_ids[8]
        self.flow_out_tex = tex_ids[9]

        self._cur_size = (0, 0)
        self._flow_size = (0, 0)
        self._last_lyric_key = None
        self._out_buf = None
        self._flow_out_buf = None

    def _load(self, name: str, restype, argtypes):
        addr = self._proc_loader(name)
        if not addr:
            raise RuntimeError(f"Missing OpenGL proc: {name}")
        return self._call_conv(restype, *argtypes)(addr)

    def _bind_gl_functions(self):
        self.gl.glViewport.argtypes = [c_int, c_int, c_int, c_int]
        self.gl.glPixelStorei.argtypes = [c_uint, c_int]
        self.gl.glGenTextures.argtypes = [c_int, ctypes.POINTER(c_uint)]
        self.gl.glBindTexture.argtypes = [c_uint, c_uint]
        self.gl.glTexParameteri.argtypes = [c_uint, c_uint, c_int]
        self.gl.glTexImage2D.argtypes = [c_uint, c_int, c_int, c_int, c_int, c_int, c_uint, c_uint, c_void_p]
        self.gl.glTexSubImage2D.argtypes = [c_uint, c_int, c_int, c_int, c_int, c_int, c_uint, c_uint, c_void_p]
        self.gl.glReadPixels.argtypes = [c_int, c_int, c_int, c_int, c_uint, c_uint, c_void_p]
        self.gl.glDrawArrays.argtypes = [c_uint, c_int, c_int]
        self.gl.glDeleteTextures.argtypes = [c_int, ctypes.POINTER(c_uint)]

        self.glCreateShader = self._load("glCreateShader", c_uint, [c_uint])
        self.glShaderSource = self._load("glShaderSource", None, [c_uint, c_int, ctypes.POINTER(c_char_p), ctypes.POINTER(c_int)])
        self.glCompileShader = self._load("glCompileShader", None, [c_uint])
        self.glGetShaderiv = self._load("glGetShaderiv", None, [c_uint, c_uint, ctypes.POINTER(c_int)])
        self.glGetShaderInfoLog = self._load("glGetShaderInfoLog", None, [c_uint, c_int, ctypes.POINTER(c_int), c_char_p])
        self.glDeleteShader = self._load("glDeleteShader", None, [c_uint])
        self.glCreateProgram = self._load("glCreateProgram", c_uint, [])
        self.glAttachShader = self._load("glAttachShader", None, [c_uint, c_uint])
        self.glLinkProgram = self._load("glLinkProgram", None, [c_uint])
        self.glGetProgramiv = self._load("glGetProgramiv", None, [c_uint, c_uint, ctypes.POINTER(c_int)])
        self.glGetProgramInfoLog = self._load("glGetProgramInfoLog", None, [c_uint, c_int, ctypes.POINTER(c_int), c_char_p])
        self.glUseProgram = self._load("glUseProgram", None, [c_uint])
        self.glDeleteProgram = self._load("glDeleteProgram", None, [c_uint])
        self.glGetUniformLocation = self._load("glGetUniformLocation", c_int, [c_uint, c_char_p])
        self.glUniform1i = self._load("glUniform1i", None, [c_int, c_int])
        self.glUniform1f = self._load("glUniform1f", None, [c_int, c_float])
        self.glUniform2f = self._load("glUniform2f", None, [c_int, c_float, c_float])
        self.glActiveTexture = self._load("glActiveTexture", None, [c_uint])
        self.glGenFramebuffers = self._load("glGenFramebuffers", None, [c_int, ctypes.POINTER(c_uint)])
        self.glBindFramebuffer = self._load("glBindFramebuffer", None, [c_uint, c_uint])
        self.glFramebufferTexture2D = self._load("glFramebufferTexture2D", None, [c_uint, c_uint, c_uint, c_uint, c_int])
        self.glCheckFramebufferStatus = self._load("glCheckFramebufferStatus", c_uint, [c_uint])
        self.glDeleteFramebuffers = self._load("glDeleteFramebuffers", None, [c_int, ctypes.POINTER(c_uint)])
        self.glGenVertexArrays = self._load("glGenVertexArrays", None, [c_int, ctypes.POINTER(c_uint)])
        self.glBindVertexArray = self._load("glBindVertexArray", None, [c_uint])
        self.glDeleteVertexArrays = self._load("glDeleteVertexArrays", None, [c_int, ctypes.POINTER(c_uint)])

    def _compile_shader(self, stage: int, src: str, label: str) -> int:
        sh = self.glCreateShader(stage)
        b_src = src.encode("utf-8")
        ptr = c_char_p(b_src)
        self.glShaderSource(sh, 1, ctypes.byref(ptr), None)
        self.glCompileShader(sh)
        ok = c_int(0)
        self.glGetShaderiv(sh, _GL_COMPILE_STATUS, ctypes.byref(ok))
        if not ok.value:
            buf = ctypes.create_string_buffer(2048)
            self.glGetShaderInfoLog(sh, 2048, None, buf)
            self.glDeleteShader(sh)
            raise RuntimeError(f"GLSL compile failed ({label}): {buf.value.decode('utf-8', 'replace')}")
        return sh

    def _build_program(self, vsrc: str, fsrc: str, label: str) -> int:
        vs = self._compile_shader(_GL_VERTEX_SHADER, vsrc, f"{label}.vert")
        fs = self._compile_shader(_GL_FRAGMENT_SHADER, fsrc, f"{label}.frag")
        prog = self.glCreateProgram()
        self.glAttachShader(prog, vs)
        self.glAttachShader(prog, fs)
        self.glLinkProgram(prog)
        self.glDeleteShader(vs)
        self.glDeleteShader(fs)
        ok = c_int(0)
        self.glGetProgramiv(prog, _GL_LINK_STATUS, ctypes.byref(ok))
        if not ok.value:
            buf = ctypes.create_string_buffer(2048)
            self.glGetProgramInfoLog(prog, 2048, None, buf)
            self.glDeleteProgram(prog)
            raise RuntimeError(f"GLSL link failed ({label}): {buf.value.decode('utf-8', 'replace')}")
        return prog

    def _setup_tex(self, tid: int, w: int, h: int, internal_fmt: int, fmt: int, pix_type: int = _GL_UNSIGNED_BYTE):
        self.gl.glBindTexture(_GL_TEXTURE_2D, tid)
        self.gl.glTexParameteri(_GL_TEXTURE_2D, _GL_TEXTURE_MIN_FILTER, _GL_LINEAR)
        self.gl.glTexParameteri(_GL_TEXTURE_2D, _GL_TEXTURE_MAG_FILTER, _GL_LINEAR)
        self.gl.glTexParameteri(_GL_TEXTURE_2D, _GL_TEXTURE_WRAP_S, _GL_CLAMP_TO_EDGE)
        self.gl.glTexParameteri(_GL_TEXTURE_2D, _GL_TEXTURE_WRAP_T, _GL_CLAMP_TO_EDGE)
        self.gl.glTexImage2D(_GL_TEXTURE_2D, 0, internal_fmt, w, h, 0, fmt, pix_type, None)

    def _ensure_size(self, w: int, h: int):
        if self._cur_size == (w, h):
            return
        self._cur_size = (w, h)
        self._last_lyric_key = None
        self._setup_tex(self.out_tex, w, h, _GL_RGB8, _GL_RGB)
        for tid in self.in_tex:
            self._setup_tex(tid, w, h, _GL_RGB8, _GL_RGB)
        self._setup_tex(self.lyric_tex, w, h, _GL_RGBA8, _GL_RGBA)
        self._setup_tex(self.matte_tex, w, h, _GL_R8, _GL_RED)
        self.glBindFramebuffer(_GL_FRAMEBUFFER, self.fbo)
        self.glFramebufferTexture2D(_GL_FRAMEBUFFER, _GL_COLOR_ATTACHMENT0, _GL_TEXTURE_2D, self.out_tex, 0)
        status = self.glCheckFramebufferStatus(_GL_FRAMEBUFFER)
        if status != _GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError(f"OpenGL FBO incomplete: 0x{status:x}")
        self.gl.glViewport(0, 0, w, h)
        self._out_buf = np.empty((h, w, 3), dtype=np.uint8)

    def _ensure_flow_size(self, w: int, h: int):
        if self._flow_size == (w, h):
            return
        self._flow_size = (w, h)
        self._setup_tex(self.flow_gray_a, w, h, _GL_R8, _GL_RED, _GL_UNSIGNED_BYTE)
        self._setup_tex(self.flow_gray_b, w, h, _GL_R8, _GL_RED, _GL_UNSIGNED_BYTE)
        self._setup_tex(self.flow_prev_tex, w, h, _GL_RGBA32F, _GL_RGBA, _GL_FLOAT)
        self._setup_tex(self.flow_out_tex, w, h, _GL_RGBA32F, _GL_RGBA, _GL_FLOAT)
        self.glBindFramebuffer(_GL_FRAMEBUFFER, self.flow_fbo)
        self.glFramebufferTexture2D(_GL_FRAMEBUFFER, _GL_COLOR_ATTACHMENT0, _GL_TEXTURE_2D, self.flow_out_tex, 0)
        status = self.glCheckFramebufferStatus(_GL_FRAMEBUFFER)
        if status != _GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError(f"OpenGL Float Flow FBO incomplete: 0x{status:x}")
        self._flow_out_buf = np.empty((h, w, 4), dtype=np.float32)

    def _upload_rgb(self, slot: int, tid: int, arr: np.ndarray):
        c_arr = np.ascontiguousarray(arr, dtype=np.uint8)
        h, w = c_arr.shape[:2]
        self.glActiveTexture(_GL_TEXTURE0 + slot)
        self.gl.glBindTexture(_GL_TEXTURE_2D, tid)
        self.gl.glTexSubImage2D(_GL_TEXTURE_2D, 0, 0, 0, w, h, _GL_RGB, _GL_UNSIGNED_BYTE, c_arr.ctypes.data)

    def _draw_and_read(self, w: int, h: int) -> np.ndarray:
        self.glBindFramebuffer(_GL_FRAMEBUFFER, self.fbo)
        self.gl.glViewport(0, 0, w, h)
        self.gl.glDrawArrays(_GL_TRIANGLES, 0, 3)
        self.gl.glReadPixels(0, 0, w, h, _GL_RGB, _GL_UNSIGNED_BYTE, self._out_buf.ctypes.data)
        return self._out_buf.copy()

    def render_transition_frame(self, fa: np.ndarray, fb: np.ndarray, mode_id: int, u: float, dir_id: float, dt: float = 0.125) -> np.ndarray:
        h, w = fa.shape[:2]
        self._ensure_size(w, h)
        self._upload_rgb(0, self.in_tex[0], fa)
        self._upload_rgb(1, self.in_tex[1], fb)
        prog = self.prog_transition
        self.glUseProgram(prog)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_texA"), 0)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_texB"), 1)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_mode"), int(mode_id))
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_u"), float(u))
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_dt"), float(dt))
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_dir"), float(dir_id))
        self.glUniform2f(self.glGetUniformLocation(prog, b"u_res"), float(w), float(h))
        return self._draw_and_read(w, h)

    def render_composite_frame(self, f0: np.ndarray, f1: np.ndarray | None, f2: np.ndarray | None,
                               mode_id: int, p: float, divider_px: int, stage: int) -> np.ndarray:
        h, w = f0.shape[:2]
        self._ensure_size(w, h)
        self._upload_rgb(0, self.in_tex[0], f0)
        self._upload_rgb(1, self.in_tex[1], f1 if f1 is not None else f0)
        self._upload_rgb(2, self.in_tex[2], f2 if f2 is not None else f0)
        prog = self.prog_composite
        self.glUseProgram(prog)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_tex0"), 0)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_tex1"), 1)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_tex2"), 2)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_mode"), int(mode_id))
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_p"), float(p))
        div_norm = float(divider_px) / float(h if mode_id == 0 else w)
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_divider"), div_norm)
        self.glUniform2f(self.glGetUniformLocation(prog, b"u_res"), float(w), float(h))
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_stage"), int(stage))
        return self._draw_and_read(w, h)

    def blend_lyric_frame(self, frame_rgb: np.ndarray, lyric_rgba: np.ndarray,
                          lyric_cache_key=None, matte_u8: np.ndarray | None = None,
                          opacity: float = 1.0, offset_px=(0.0, 0.0)) -> np.ndarray:
        h, w = frame_rgb.shape[:2]
        self._ensure_size(w, h)
        self._upload_rgb(0, self.in_tex[0], frame_rgb)

        if lyric_cache_key is None or lyric_cache_key != self._last_lyric_key:
            ov = np.ascontiguousarray(lyric_rgba, dtype=np.uint8)
            self.glActiveTexture(_GL_TEXTURE0 + 1)
            self.gl.glBindTexture(_GL_TEXTURE_2D, self.lyric_tex)
            self.gl.glTexSubImage2D(_GL_TEXTURE_2D, 0, 0, 0, w, h, _GL_RGBA, _GL_UNSIGNED_BYTE, ov.ctypes.data)
            self._last_lyric_key = lyric_cache_key
        else:
            self.glActiveTexture(_GL_TEXTURE0 + 1)
            self.gl.glBindTexture(_GL_TEXTURE_2D, self.lyric_tex)

        use_matte = 0
        if matte_u8 is not None:
            m = np.ascontiguousarray(matte_u8, dtype=np.uint8)
            self.glActiveTexture(_GL_TEXTURE0 + 2)
            self.gl.glBindTexture(_GL_TEXTURE_2D, self.matte_tex)
            self.gl.glTexSubImage2D(_GL_TEXTURE_2D, 0, 0, 0, w, h, _GL_RED, _GL_UNSIGNED_BYTE, m.ctypes.data)
            use_matte = 1

        prog = self.prog_lyric
        self.glUseProgram(prog)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_frame"), 0)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_lyric"), 1)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_matte"), 2)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_use_matte"), use_matte)
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_opacity"), float(opacity))
        self.glUniform2f(self.glGetUniformLocation(prog, b"u_offset_px"), *offset_px)
        return self._draw_and_read(w, h)

    def render_atmosphere_frame(self, frame_rgb: np.ndarray, halation: float = 0.22,
                                vignette: float = 0.10, warmth: float = 0.25) -> np.ndarray:
        """Apply non-destructive GPU highlight Halation Glow + whisper-subtle cinematic vignette."""
        h, w = frame_rgb.shape[:2]
        self._ensure_size(w, h)
        self._upload_rgb(0, self.in_tex[0], frame_rgb)
        prog = self.prog_atmo
        self.glUseProgram(prog)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_frame"), 0)
        self.glUniform2f(self.glGetUniformLocation(prog, b"u_res"), float(w), float(h))
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_halation"), float(halation))
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_vignette"), float(vignette))
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_warmth"), float(warmth))
        return self._draw_and_read(w, h)

    def render_highlight_rolloff_frame(self, frame_rgb: np.ndarray, knee: float = 0.72,
                                       beta: float = 0.55, domain_mode: int = 1) -> np.ndarray:
        """Opt-in isolated highlight soft-rolloff shader (v1.7.0-rc.1, never called by default)."""
        h, w = frame_rgb.shape[:2]
        self._ensure_size(w, h)
        self._upload_rgb(0, self.in_tex[0], frame_rgb)
        prog = self.prog_rolloff
        self.glUseProgram(prog)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_frame"), 0)
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_knee"), float(knee))
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_beta"), float(beta))
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_domain"), int(domain_mode))
        return self._draw_and_read(w, h)

    def run_flow_lk_step(self, gray_a_u8: np.ndarray, gray_b_u8: np.ndarray,
                         prev_uv: np.ndarray, reg: float = 160.0,
                         gamma: float = 0.45) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Run one GPU 7x7 LK Brightness + Gradient Constancy refinement pass."""
        h, w = gray_a_u8.shape[:2]
        self._ensure_flow_size(w, h)
        ga = np.ascontiguousarray(gray_a_u8, dtype=np.uint8)
        gb = np.ascontiguousarray(gray_b_u8, dtype=np.uint8)
        pf = np.zeros((h, w, 4), dtype=np.float32)
        pf[:, :, 0] = prev_uv[0]
        pf[:, :, 1] = prev_uv[1]
        pf = np.ascontiguousarray(pf, dtype=np.float32)

        self.glActiveTexture(_GL_TEXTURE0 + 0)
        self.gl.glBindTexture(_GL_TEXTURE_2D, self.flow_gray_a)
        self.gl.glTexSubImage2D(_GL_TEXTURE_2D, 0, 0, 0, w, h, _GL_RED, _GL_UNSIGNED_BYTE, ga.ctypes.data)

        self.glActiveTexture(_GL_TEXTURE0 + 1)
        self.gl.glBindTexture(_GL_TEXTURE_2D, self.flow_gray_b)
        self.gl.glTexSubImage2D(_GL_TEXTURE_2D, 0, 0, 0, w, h, _GL_RED, _GL_UNSIGNED_BYTE, gb.ctypes.data)

        self.glActiveTexture(_GL_TEXTURE0 + 2)
        self.gl.glBindTexture(_GL_TEXTURE_2D, self.flow_prev_tex)
        self.gl.glTexSubImage2D(_GL_TEXTURE_2D, 0, 0, 0, w, h, _GL_RGBA, _GL_FLOAT, pf.ctypes.data)

        prog = self.prog_flow_lk
        self.glUseProgram(prog)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_grayA"), 0)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_grayB"), 1)
        self.glUniform1i(self.glGetUniformLocation(prog, b"u_prevFlow"), 2)
        self.glUniform2f(self.glGetUniformLocation(prog, b"u_res"), float(w), float(h))
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_reg"), float(reg))
        self.glUniform1f(self.glGetUniformLocation(prog, b"u_gamma"), float(gamma))

        self.glBindFramebuffer(_GL_FRAMEBUFFER, self.flow_fbo)
        self.gl.glViewport(0, 0, w, h)
        self.gl.glDrawArrays(_GL_TRIANGLES, 0, 3)
        self.gl.glReadPixels(0, 0, w, h, _GL_RGBA, _GL_FLOAT, self._flow_out_buf.ctypes.data)
        out = self._flow_out_buf.copy()
        return out[:, :, 0], out[:, :, 1], out[:, :, 2]

    def close(self):
        pass


class _Win32GLContext(_BaseNativeGLPipeline):
    """Pure-ctypes hidden Win32 WGL OpenGL 3.3+/4.6 host (NVIDIA, AMD Radeon, Intel UHD/Iris/Arc)."""

    backend_name = "opengl_glsl_win32"

    def __init__(self):
        self.hwnd = self.hdc = self.hrc = self._window_class = None
        try:
            self._open()
        except Exception:
            self.close()
            raise

    def _open(self):
        from ctypes import wintypes
        self.user32 = ctypes.windll.user32
        self.gdi32 = ctypes.windll.gdi32
        gl = ctypes.windll.opengl32
        self.kernel32 = ctypes.windll.kernel32

        # Use the native window procedure directly so the window class
        # cannot outlive a Python callback.
        WNDPROC = ctypes.c_void_p
        _wp = ctypes.cast(self.user32.DefWindowProcW, WNDPROC)
        self.user32.DestroyWindow.argtypes = [wintypes.HWND]
        self.user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        self.user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [
                ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", c_int),
                ("cbWndExtra", c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HANDLE),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
            ]

        class PFD(ctypes.Structure):
            _fields_ = [
                ("nSize", wintypes.WORD), ("nVersion", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("iPixelType", wintypes.BYTE), ("cColorBits", wintypes.BYTE), ("cRedBits", wintypes.BYTE),
                ("cRedShift", wintypes.BYTE), ("cGreenBits", wintypes.BYTE), ("cGreenShift", wintypes.BYTE),
                ("cBlueBits", wintypes.BYTE), ("cBlueShift", wintypes.BYTE), ("cAlphaBits", wintypes.BYTE),
                ("cAlphaShift", wintypes.BYTE), ("cAccumBits", wintypes.BYTE), ("cAccumRedBits", wintypes.BYTE),
                ("cAccumGreenBits", wintypes.BYTE), ("cAccumBlueBits", wintypes.BYTE), ("cAccumAlphaBits", wintypes.BYTE),
                ("cDepthBits", wintypes.BYTE), ("cStencilBits", wintypes.BYTE), ("cAuxBuffers", wintypes.BYTE),
                ("iLayerType", wintypes.BYTE), ("bReserved", wintypes.BYTE), ("dwLayerMask", wintypes.DWORD),
                ("dwVisibleMask", wintypes.DWORD), ("dwDamageMask", wintypes.DWORD),
            ]

        self.kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        self.kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        self.user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
            wintypes.DWORD, c_int, c_int, c_int, c_int, wintypes.HWND, wintypes.HMENU,
            wintypes.HINSTANCE, wintypes.LPVOID]
        hinst = self.kernel32.GetModuleHandleW(None)
        cls_name = f"MadGLShaderHost_{os.getpid()}_{id(self)}"
        wc = WNDCLASSW(style=0x20, lpfnWndProc=_wp, hInstance=hinst, lpszClassName=cls_name)
        self.user32.RegisterClassW.argtypes = [ctypes.c_void_p]
        self.user32.RegisterClassW.restype = wintypes.WORD
        if not self.user32.RegisterClassW(ctypes.byref(wc)):
            raise RuntimeError("Win32 RegisterClassW failed")
        self._window_class = cls_name, hinst
        self.user32.CreateWindowExW.restype = wintypes.HWND
        self.hwnd = self.user32.CreateWindowExW(0, cls_name, "mad_gl", 0, 0, 0, 1, 1, None, None, hinst, None)
        if not self.hwnd:
            raise RuntimeError("Win32 CreateWindowExW blocked (headless/sandboxed session)")
        self.user32.GetDC.argtypes = [wintypes.HWND]
        self.user32.GetDC.restype = wintypes.HDC
        self.hdc = self.user32.GetDC(self.hwnd)
        if not self.hdc:
            raise RuntimeError("Win32 GetDC failed")
        pfd = PFD(nSize=ctypes.sizeof(PFD), nVersion=1, dwFlags=0x25, iPixelType=0, cColorBits=32, cAlphaBits=8, cDepthBits=24)
        self.gdi32.ChoosePixelFormat.argtypes = [wintypes.HDC, ctypes.POINTER(PFD)]
        self.gdi32.SetPixelFormat.argtypes = [wintypes.HDC, c_int, ctypes.POINTER(PFD)]
        pf = self.gdi32.ChoosePixelFormat(self.hdc, ctypes.byref(pfd))
        if pf == 0 or not self.gdi32.SetPixelFormat(self.hdc, pf, ctypes.byref(pfd)):
            raise RuntimeError("Win32 OpenGL SetPixelFormat failed")

        gl.wglCreateContext.argtypes = [wintypes.HDC]
        gl.wglCreateContext.restype = wintypes.HANDLE
        gl.wglMakeCurrent.argtypes = [wintypes.HDC, wintypes.HANDLE]
        gl.wglMakeCurrent.restype = wintypes.BOOL
        gl.wglDeleteContext.argtypes = [wintypes.HANDLE]
        gl.wglGetProcAddress.argtypes = [c_char_p]
        gl.wglGetProcAddress.restype = c_void_p

        self.gl = gl
        self.hrc = gl.wglCreateContext(self.hdc)
        if not self.hrc or not gl.wglMakeCurrent(self.hdc, self.hrc):
            raise RuntimeError("Win32 wglCreateContext / wglMakeCurrent failed")

        self._init_gl_resources(gl, lambda n: gl.wglGetProcAddress(n.encode("ascii")), ctypes.WINFUNCTYPE)

    def close(self):
        """Tear down on the creating thread, including partial init failures."""
        if self.hrc:
            self.gl.wglMakeCurrent(None, None)
            self.gl.wglDeleteContext(self.hrc)
            self.hrc = None
        if self.hdc:
            self.user32.ReleaseDC(self.hwnd, self.hdc)
            self.hdc = None
        if self.hwnd:
            self.user32.DestroyWindow(self.hwnd)
            self.hwnd = None
        if self._window_class:
            self.user32.UnregisterClassW(*self._window_class)
            self._window_class = None


class _LinuxEGLContext(_BaseNativeGLPipeline):
    """Pure-ctypes Headless Linux EGL OpenGL 3.3+ host (NVIDIA, AMD Mesa, Intel Mesa — zero X11, zero pip)."""

    backend_name = "opengl_glsl_egl"

    def __init__(self):
        egl_path = ctypes.util.find_library("EGL") or "libEGL.so.1"
        gl_path = ctypes.util.find_library("OpenGL") or ctypes.util.find_library("GL") or "libGL.so.1"
        self.egl = ctypes.CDLL(egl_path)
        gl = ctypes.CDLL(gl_path)

        self.egl.eglGetDisplay.argtypes = [c_void_p]
        self.egl.eglGetDisplay.restype = c_void_p
        self.egl.eglInitialize.argtypes = [c_void_p, ctypes.POINTER(c_int), ctypes.POINTER(c_int)]
        self.egl.eglInitialize.restype = c_int
        self.egl.eglChooseConfig.argtypes = [c_void_p, ctypes.POINTER(c_int), ctypes.POINTER(c_void_p), c_int, ctypes.POINTER(c_int)]
        self.egl.eglChooseConfig.restype = c_int
        self.egl.eglBindAPI.argtypes = [c_uint]
        self.egl.eglBindAPI.restype = c_int
        self.egl.eglCreateContext.argtypes = [c_void_p, c_void_p, c_void_p, ctypes.POINTER(c_int)]
        self.egl.eglCreateContext.restype = c_void_p
        self.egl.eglCreatePbufferSurface.argtypes = [c_void_p, c_void_p, ctypes.POINTER(c_int)]
        self.egl.eglCreatePbufferSurface.restype = c_void_p
        self.egl.eglMakeCurrent.argtypes = [c_void_p, c_void_p, c_void_p, c_void_p]
        self.egl.eglMakeCurrent.restype = c_int
        self.egl.eglGetProcAddress.argtypes = [c_char_p]
        self.egl.eglGetProcAddress.restype = c_void_p
        self.egl.eglDestroySurface.argtypes = [c_void_p, c_void_p]
        self.egl.eglDestroyContext.argtypes = [c_void_p, c_void_p]
        self.egl.eglTerminate.argtypes = [c_void_p]

        self.dpy = self.egl.eglGetDisplay(c_void_p(0))
        if not self.dpy:
            raise RuntimeError("EGL eglGetDisplay failed")
        maj, mn = c_int(0), c_int(0)
        if not self.egl.eglInitialize(self.dpy, ctypes.byref(maj), ctypes.byref(mn)):
            raise RuntimeError("EGL eglInitialize failed")

        cfg_attr = (c_int * 13)(0x3033, 0x0001, 0x3024, 8, 0x3023, 8, 0x3022, 8, 0x3025, 24, 0x3040, 0x0008, 0x3038)
        cfgs = (c_void_p * 1)()
        ncfg = c_int(0)
        if not self.egl.eglChooseConfig(self.dpy, cfg_attr, cfgs, 1, ctypes.byref(ncfg)) or ncfg.value == 0:
            raise RuntimeError("EGL eglChooseConfig failed for desktop OpenGL Pbuffer")
        if not self.egl.eglBindAPI(0x30A2):
            raise RuntimeError("EGL eglBindAPI(EGL_OPENGL_API) failed")

        ctx_attr = (c_int * 7)(0x3098, 3, 0x3099, 3, 0x30FD, 1, 0x3038)
        self.ctx = self.egl.eglCreateContext(self.dpy, cfgs[0], c_void_p(0), ctx_attr)
        if not self.ctx:
            raise RuntimeError("EGL eglCreateContext (OpenGL 3.3 Core) failed")
        pb_attr = (c_int * 5)(0x3057, 16, 0x3056, 16, 0x3038)
        self.surf = self.egl.eglCreatePbufferSurface(self.dpy, cfgs[0], pb_attr)
        if not self.surf or not self.egl.eglMakeCurrent(self.dpy, self.surf, self.surf, self.ctx):
            raise RuntimeError("EGL pbuffer / MakeCurrent failed")

        self._init_gl_resources(gl, lambda name: self.egl.eglGetProcAddress(name.encode("ascii")), ctypes.CFUNCTYPE)

    def close(self):
        try:
            if getattr(self, "dpy", None):
                self.egl.eglMakeCurrent(self.dpy, c_void_p(0), c_void_p(0), c_void_p(0))
                if getattr(self, "surf", None):
                    self.egl.eglDestroySurface(self.dpy, self.surf)
                if getattr(self, "ctx", None):
                    self.egl.eglDestroyContext(self.dpy, self.ctx)
                self.egl.eglTerminate(self.dpy)
        except Exception:
            pass


class _MacOSCGLContext(_BaseNativeGLPipeline):
    """Pure-ctypes Headless macOS CGL OpenGL 3.2/3.3 Core host (Apple Silicon & Intel Macs — zero pip)."""

    backend_name = "opengl_glsl_cgl"

    def __init__(self):
        gl_path = ctypes.util.find_library("OpenGL")
        if not gl_path:
            raise RuntimeError("macOS OpenGL.framework not found")
        gl = ctypes.CDLL(gl_path)

        gl.CGLChoosePixelFormat.argtypes = [ctypes.POINTER(c_int), ctypes.POINTER(c_void_p), ctypes.POINTER(c_int)]
        gl.CGLChoosePixelFormat.restype = c_int
        gl.CGLCreateContext.argtypes = [c_void_p, c_void_p, ctypes.POINTER(c_void_p)]
        gl.CGLCreateContext.restype = c_int
        gl.CGLSetCurrentContext.argtypes = [c_void_p]
        gl.CGLSetCurrentContext.restype = c_int
        gl.CGLDestroyPixelFormat.argtypes = [c_void_p]
        gl.CGLDestroyContext.argtypes = [c_void_p]

        attrs = (c_int * 4)(99, 0x3200, 73, 0)
        pix = c_void_p(0)
        npix = c_int(0)
        if gl.CGLChoosePixelFormat(attrs, ctypes.byref(pix), ctypes.byref(npix)) != 0 or not pix.value:
            raise RuntimeError("macOS CGLChoosePixelFormat failed")
        self.cgl_ctx = c_void_p(0)
        err = gl.CGLCreateContext(pix, c_void_p(0), ctypes.byref(self.cgl_ctx))
        gl.CGLDestroyPixelFormat(pix)
        if err != 0 or not self.cgl_ctx.value:
            raise RuntimeError("macOS CGLCreateContext failed")
        if gl.CGLSetCurrentContext(self.cgl_ctx) != 0:
            raise RuntimeError("macOS CGLSetCurrentContext failed")

        def _cgl_load(name: str):
            fn = getattr(gl, name, None)
            return ctypes.cast(fn, c_void_p).value if fn is not None else None

        self._init_gl_resources(gl, _cgl_load, ctypes.CFUNCTYPE)

    def close(self):
        try:
            if getattr(self, "gl", None) and getattr(self, "cgl_ctx", None):
                self.gl.CGLSetCurrentContext(c_void_p(0))
                self.gl.CGLDestroyContext(self.cgl_ctx)
        except Exception:
            pass


class _ModernGLContext:
    """Optional cross-platform `moderngl` standalone GPU backend."""

    backend_name = "moderngl_glsl"

    def __init__(self):
        import moderngl
        self._mgl = moderngl
        self.ctx = moderngl.create_standalone_context(require=330)
        info = self.ctx.info
        self.vendor = str(info.get("GL_VENDOR", ""))
        self.renderer = str(info.get("GL_RENDERER", ""))
        self.version = str(info.get("GL_VERSION", ""))
        self.glsl_version = str(info.get("GL_SHADING_LANGUAGE_VERSION", "330"))
        if _is_software_renderer(self.renderer):
            self.ctx.release()
            raise RuntimeError(f"Software ModernGL renderer skipped: {self.renderer}")

        self.prog_transition = self.ctx.program(vertex_shader=VERTEX_GLSL, fragment_shader=TRANSITION_FRAG_GLSL)
        self.prog_composite = self.ctx.program(vertex_shader=VERTEX_GLSL, fragment_shader=COMPOSITE_FRAG_GLSL)
        self.prog_lyric = self.ctx.program(vertex_shader=VERTEX_GLSL, fragment_shader=LYRIC_BLEND_FRAG_GLSL)
        self.prog_flow_lk = self.ctx.program(vertex_shader=VERTEX_GLSL, fragment_shader=OPTICAL_FLOW_LK_FRAG_GLSL)
        self.prog_atmo = self.ctx.program(vertex_shader=VERTEX_GLSL, fragment_shader=ATMOSPHERE_LIGHT_FRAG_GLSL)
        self.prog_rolloff = self.ctx.program(vertex_shader=VERTEX_GLSL, fragment_shader=HIGHLIGHT_ROLLOFF_FRAG_GLSL)
        self.vao_tr = self.ctx.vertex_array(self.prog_transition, [])
        self.vao_cp = self.ctx.vertex_array(self.prog_composite, [])
        self.vao_ly = self.ctx.vertex_array(self.prog_lyric, [])
        self.vao_fl = self.ctx.vertex_array(self.prog_flow_lk, [])
        self.vao_at = self.ctx.vertex_array(self.prog_atmo, [])
        self.vao_ro = self.ctx.vertex_array(self.prog_rolloff, [])

        self._cur_size = (0, 0)
        self._flow_size = (0, 0)
        self._last_lyric_key = None
        self._tex = {}
        self.fbo = None
        self.flow_fbo = None

    def _ensure_size(self, w: int, h: int):
        if self._cur_size == (w, h):
            return
        self._cur_size = (w, h)
        self._last_lyric_key = None
        for k in ("out", "in0", "in1", "in2", "lyric", "matte"):
            if k in self._tex:
                self._tex[k].release()
        if self.fbo is not None:
            self.fbo.release()
        self._tex["out"] = self.ctx.texture((w, h), 3)
        for k in ("in0", "in1", "in2"):
            self._tex[k] = self.ctx.texture((w, h), 3)
        self._tex["lyric"] = self.ctx.texture((w, h), 4)
        self._tex["matte"] = self.ctx.texture((w, h), 1)
        for t in self._tex.values():
            t.repeat_x = False
            t.repeat_y = False
        self.fbo = self.ctx.framebuffer(color_attachments=[self._tex["out"]])

    def _ensure_flow_size(self, w: int, h: int):
        if self._flow_size == (w, h):
            return
        self._flow_size = (w, h)
        for k in ("fg_a", "fg_b", "fp", "fo"):
            if k in self._tex:
                self._tex[k].release()
        if self.flow_fbo is not None:
            self.flow_fbo.release()
        self._tex["fg_a"] = self.ctx.texture((w, h), 1)
        self._tex["fg_b"] = self.ctx.texture((w, h), 1)
        self._tex["fp"] = self.ctx.texture((w, h), 4, dtype="f4")
        self._tex["fo"] = self.ctx.texture((w, h), 4, dtype="f4")
        self.flow_fbo = self.ctx.framebuffer(color_attachments=[self._tex["fo"]])

    def render_transition_frame(self, fa: np.ndarray, fb: np.ndarray, mode_id: int, u: float, dir_id: float, dt: float = 0.125) -> np.ndarray:
        h, w = fa.shape[:2]
        self._ensure_size(w, h)
        self._tex["in0"].write(np.ascontiguousarray(fa, dtype=np.uint8))
        self._tex["in1"].write(np.ascontiguousarray(fb, dtype=np.uint8))
        self._tex["in0"].use(0)
        self._tex["in1"].use(1)
        p = self.prog_transition
        p["u_texA"].value, p["u_texB"].value = 0, 1
        p["u_mode"].value, p["u_u"].value, p["u_dir"].value = int(mode_id), float(u), float(dir_id)
        p["u_dt"].value = float(dt)
        p["u_res"].value = (float(w), float(h))
        self.fbo.use()
        self.vao_tr.render(self._mgl.TRIANGLES, vertices=3)
        return np.frombuffer(self.fbo.read(components=3), dtype=np.uint8).reshape(h, w, 3).copy()

    def render_composite_frame(self, f0: np.ndarray, f1: np.ndarray | None, f2: np.ndarray | None,
                               mode_id: int, p_val: float, divider_px: int, stage: int) -> np.ndarray:
        h, w = f0.shape[:2]
        self._ensure_size(w, h)
        self._tex["in0"].write(np.ascontiguousarray(f0, dtype=np.uint8))
        self._tex["in1"].write(np.ascontiguousarray(f1 if f1 is not None else f0, dtype=np.uint8))
        self._tex["in2"].write(np.ascontiguousarray(f2 if f2 is not None else f0, dtype=np.uint8))
        self._tex["in0"].use(0)
        self._tex["in1"].use(1)
        self._tex["in2"].use(2)
        p = self.prog_composite
        p["u_tex0"].value, p["u_tex1"].value, p["u_tex2"].value = 0, 1, 2
        p["u_mode"].value, p["u_p"].value = int(mode_id), float(p_val)
        p["u_divider"].value = float(divider_px) / float(h if mode_id == 0 else w)
        p["u_res"].value, p["u_stage"].value = (float(w), float(h)), int(stage)
        self.fbo.use()
        self.vao_cp.render(self._mgl.TRIANGLES, vertices=3)
        return np.frombuffer(self.fbo.read(components=3), dtype=np.uint8).reshape(h, w, 3).copy()

    def blend_lyric_frame(self, frame_rgb: np.ndarray, lyric_rgba: np.ndarray,
                          lyric_cache_key=None, matte_u8: np.ndarray | None = None,
                          opacity: float = 1.0, offset_px=(0.0, 0.0)) -> np.ndarray:
        h, w = frame_rgb.shape[:2]
        self._ensure_size(w, h)
        self._tex["in0"].write(np.ascontiguousarray(frame_rgb, dtype=np.uint8))
        if lyric_cache_key is None or lyric_cache_key != self._last_lyric_key:
            self._tex["lyric"].write(np.ascontiguousarray(lyric_rgba, dtype=np.uint8))
            self._last_lyric_key = lyric_cache_key
        use_matte = 0
        if matte_u8 is not None:
            self._tex["matte"].write(np.ascontiguousarray(matte_u8, dtype=np.uint8))
            use_matte = 1
        self._tex["in0"].use(0)
        self._tex["lyric"].use(1)
        self._tex["matte"].use(2)
        p = self.prog_lyric
        p["u_frame"].value, p["u_lyric"].value, p["u_matte"].value = 0, 1, 2
        p["u_use_matte"].value, p["u_opacity"].value = use_matte, float(opacity)
        p["u_offset_px"].value = tuple(offset_px)
        self.fbo.use()
        self.vao_ly.render(self._mgl.TRIANGLES, vertices=3)
        return np.frombuffer(self.fbo.read(components=3), dtype=np.uint8).reshape(h, w, 3).copy()

    def render_atmosphere_frame(self, frame_rgb: np.ndarray, halation: float = 0.22,
                                vignette: float = 0.10, warmth: float = 0.25) -> np.ndarray:
        h, w = frame_rgb.shape[:2]
        self._ensure_size(w, h)
        self._tex["in0"].write(np.ascontiguousarray(frame_rgb, dtype=np.uint8))
        self._tex["in0"].use(0)
        p = self.prog_atmo
        p["u_frame"].value = 0
        p["u_res"].value = (float(w), float(h))
        p["u_halation"].value, p["u_vignette"].value, p["u_warmth"].value = float(halation), float(vignette), float(warmth)
        self.fbo.use()
        self.vao_at.render(self._mgl.TRIANGLES, vertices=3)
        return np.frombuffer(self.fbo.read(components=3), dtype=np.uint8).reshape(h, w, 3).copy()

    def render_highlight_rolloff_frame(self, frame_rgb: np.ndarray, knee: float = 0.72,
                                       beta: float = 0.55, domain_mode: int = 1) -> np.ndarray:
        h, w = frame_rgb.shape[:2]
        self._ensure_size(w, h)
        self._tex["in0"].write(np.ascontiguousarray(frame_rgb, dtype=np.uint8))
        self._tex["in0"].use(0)
        p = self.prog_rolloff
        p["u_frame"].value = 0
        p["u_knee"].value, p["u_beta"].value, p["u_domain"].value = float(knee), float(beta), int(domain_mode)
        self.fbo.use()
        self.vao_ro.render(self._mgl.TRIANGLES, vertices=3)
        return np.frombuffer(self.fbo.read(components=3), dtype=np.uint8).reshape(h, w, 3).copy()

    def run_flow_lk_step(self, gray_a_u8: np.ndarray, gray_b_u8: np.ndarray,
                         prev_uv: np.ndarray, reg: float = 160.0,
                         gamma: float = 0.45) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        h, w = gray_a_u8.shape[:2]
        self._ensure_flow_size(w, h)
        self._tex["fg_a"].write(np.ascontiguousarray(gray_a_u8, dtype=np.uint8))
        self._tex["fg_b"].write(np.ascontiguousarray(gray_b_u8, dtype=np.uint8))
        pf = np.zeros((h, w, 4), dtype=np.float32)
        pf[:, :, 0], pf[:, :, 1] = prev_uv[0], prev_uv[1]
        self._tex["fp"].write(np.ascontiguousarray(pf, dtype=np.float32))
        self._tex["fg_a"].use(0)
        self._tex["fg_b"].use(1)
        self._tex["fp"].use(2)
        p = self.prog_flow_lk
        p["u_grayA"].value, p["u_grayB"].value, p["u_prevFlow"].value = 0, 1, 2
        p["u_res"].value, p["u_reg"].value, p["u_gamma"].value = (float(w), float(h)), float(reg), float(gamma)
        self.flow_fbo.use()
        self.vao_fl.render(self._mgl.TRIANGLES, vertices=3)
        out = np.frombuffer(self.flow_fbo.read(components=4, dtype="f4"), dtype=np.float32).reshape(h, w, 4).copy()
        return out[:, :, 0], out[:, :, 1], out[:, :, 2]

    def close(self):
        try:
            self.ctx.release()
        except Exception:
            pass


def _create_best_gl_context():
    attempts = (
        [_Win32GLContext, _ModernGLContext]
        if sys.platform == "win32"
        else ([_MacOSCGLContext, _ModernGLContext] if sys.platform == "darwin" else [_LinuxEGLContext, _ModernGLContext])
    )
    errors = []
    for cls in attempts:
        try:
            return cls()
        except Exception as exc:
            errors.append(f"{cls.backend_name}: {exc}")
    raise RuntimeError("; ".join(errors) if errors else "No GPU OpenGL backend available")


class GPUShaderService:
    """Thread-safe singleton GPU Shader accelerator (Windows WGL / Linux EGL / macOS CGL / ModernGL)."""

    TRANSITION_MODES = {
        "luma_dissolve": 0, "scale_flow": 1, "motion_push": 2, "optical_bloom": 3,
        "whip_pan": 4, "zoom_blur": 5, "match_flash": 6, "spin_whip": 7,
        "light_leak_wipe": 8, "anamorphic_flare": 9, "impact_shake_rgb": 10,
    }
    DIRECTION_IDS = {
        "left": 0.0, "right": 1.0, "up": 2.0, "down": 3.0, "diag": 4.0,
        "in": 0.0, "cw": 0.0, "warm": 0.0, "out": 5.0, "ccw": 5.0, "cool": 5.0, "none": 0.0,
    }
    COMPOSITE_MODES = {
        "split_2h": 0, "split_2v": 1, "split_3v": 2,
        "mask_diag": 3, "mask_circle": 4, "mask_letterbox": 5,
    }

    def __init__(self):
        self.available = False
        self.info = {"backend": "cpu_fallback", "gl_vendor": "", "gl_renderer": "", "gl_version": "", "glsl_version": ""}
        self.frames_processed = 0
        self._q: queue.Queue = queue.Queue()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None

        if os.environ.get("MAD_DISABLE_GPU", "").strip().lower() in ("1", "true", "yes"):
            self.info["reason"] = "disabled_by_env"
            return

        self._thread = threading.Thread(target=self._worker_loop, name="MadGPUShaderThread", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=4.5)

    def _worker_loop(self):
        ctx = None
        try:
            ctx = _create_best_gl_context()
            self.available = True
            self.info = {
                "backend": ctx.backend_name,
                "gl_vendor": ctx.vendor,
                "gl_renderer": ctx.renderer,
                "gl_version": ctx.version,
                "glsl_version": ctx.glsl_version,
                "platform": sys.platform,
            }
        except Exception as exc:
            self.available = False
            self.info = {"backend": "cpu_fallback", "platform": sys.platform, "reason": str(exc)}
            self._ready.set()
            return

        self._ready.set()
        while True:
            item = self._q.get()
            if item is None:
                break
            op, args, res_box, ev = item
            try:
                if op == "transition":
                    res_box["val"] = ctx.render_transition_frame(*args)
                elif op == "composite":
                    res_box["val"] = ctx.render_composite_frame(*args)
                elif op == "lyric":
                    res_box["val"] = ctx.blend_lyric_frame(*args)
                elif op == "atmosphere":
                    res_box["val"] = ctx.render_atmosphere_frame(*args)
                elif op == "highlight_rolloff":
                    res_box["val"] = ctx.render_highlight_rolloff_frame(*args)
                elif op == "flow_lk":
                    res_box["val"] = ctx.run_flow_lk_step(*args)
            except Exception as exc:
                res_box["err"] = exc
            finally:
                ev.set()
        ctx.close()

    def _call(self, op: str, args: tuple):
        if not self.available:
            return None
        res_box: dict = {}
        ev = threading.Event()
        self._q.put((op, args, res_box, ev))
        if not ev.wait(30) or "err" in res_box:
            self.available = False
            self.info.update(backend="cpu_fallback", reason=str(res_box.get("err", "GL timeout")))
            self._q.put(None)
            return None
        self.frames_processed += 1
        return res_box.get("val")

    def render_transition_seam(self, tail_a: np.ndarray, head_b: np.ndarray, tr_type: str, direction: str, *, phase_start=0, phase_count=None) -> np.ndarray | None:
        if not self.available or tr_type not in self.TRANSITION_MODES:
            return None
        m = min(len(tail_a), len(head_b))
        mode_id = self.TRANSITION_MODES[tr_type]
        dir_id = self.DIRECTION_IDS.get(direction, 0.0)
        h, w = tail_a.shape[1], tail_a.shape[2]
        out = np.empty((m, h, w, 3), dtype=np.uint8)
        for i in range(m):
            duration = m if phase_count is None else phase_count
            u = (phase_start + i + 1) / float(duration + 1)
            frame = self._call("transition", (tail_a[i], head_b[i], mode_id, u, dir_id, 1.0/(duration+1)))
            if frame is None:
                return None
            out[i] = frame
        return out

    def render_composite(self, primary: np.ndarray, extras: list[np.ndarray], comp_type: str,
                         divider_px: int = 4, animate: bool = True, *, offset: int = 0, span: int | None = None, pixel_aligned: bool = False) -> np.ndarray | None:
        if not self.available or comp_type not in self.COMPOSITE_MODES:
            return None
        total = len(primary) if span is None else span
        mode_id = self.COMPOSITE_MODES[comp_type]
        if mode_id in (0, 1, 3) and not extras:
            return None
        if mode_id == 2 and len(extras) < 2:
            return None
        n, h, w, _ = primary.shape
        out = np.empty((n, h, w, 3), dtype=np.uint8)
        dur_anim = 10 if mode_id == 4 else (6 if mode_id == 5 else 8)
        for i in range(n):
            p = min(1.0, (i + offset) / max(1, min(dur_anim, total - 1))) if animate else 1.0
            f1 = extras[0][min(i, len(extras[0]) - 1)] if extras else None
            f2 = extras[1][min(i, len(extras[1]) - 1)] if len(extras) >= 2 else None
            stage = split_stage(i + offset, total, animate)
            if pixel_aligned and mode_id in (0,1):
                size = h if mode_id == 0 else w
                ease = p*p*p*(10.+p*(6.*p-15.))
                stage = -round(size-ease*(size//2))-1
            frame = self._call("composite", (primary[i], f1, f2, mode_id, p, divider_px, stage))
            if frame is None:
                return None
            out[i] = frame
        return out

    def blend_lyric(self, frame_rgb: np.ndarray, lyric_rgba: np.ndarray,
                    lyric_cache_key=None, matte_u8: np.ndarray | None = None,
                    opacity: float = 1.0, offset_px=(0.0, 0.0)) -> np.ndarray | None:
        if not self.available:
            return None
        return self._call("lyric", (frame_rgb, lyric_rgba, lyric_cache_key, matte_u8, opacity, offset_px))

    def render_atmosphere(self, frame_rgb: np.ndarray, halation: float = 0.22,
                          vignette: float = 0.10, warmth: float = 0.25) -> np.ndarray | None:
        if not self.available:
            return None
        return self._call("atmosphere", (frame_rgb, halation, vignette, warmth))

    def render_highlight_rolloff(self, frame_rgb: np.ndarray, knee: float = 0.72,
                                 beta: float = 0.55, domain_mode: int = 1) -> np.ndarray | None:
        if not self.available:
            return None
        return self._call("highlight_rolloff", (frame_rgb, knee, beta, domain_mode))

    def run_flow_lk_step(self, gray_a_u8: np.ndarray, gray_b_u8: np.ndarray,
                         prev_uv: np.ndarray, reg: float = 160.0,
                         gamma: float = 0.45) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
        if not self.available:
            return None
        return self._call("flow_lk", (gray_a_u8, gray_b_u8, prev_uv, reg, gamma))

    def shutdown(self):
        if self.available and self._thread and self._thread.is_alive():
            self._q.put(None)
            self._thread.join(timeout=1.5)
            self.available = False


_GLOBAL_GPU: GPUShaderService | None = None
_GPU_INIT_LOCK = threading.Lock()


def get_gpu_service() -> GPUShaderService:
    """Return the process-wide default-ON cross-platform OpenGL GLSL GPU Shader service."""
    global _GLOBAL_GPU
    with _GPU_INIT_LOCK:
        if _GLOBAL_GPU is None:
            _GLOBAL_GPU = GPUShaderService()
            atexit.register(_GLOBAL_GPU.shutdown)
        return _GLOBAL_GPU


# ---------- 3. Universal Live-Probed FFmpeg Hardware Decode / Encode Pipeline ----------

_HW_CACHE: dict[str, dict] = {}


def detect_hw_pipeline(ff: str, disable_hw: bool = False) -> dict:
    """Live-probe BOTH hardware decode AND hardware encode on real synthetic video clips so EVERY GPU
    vendor (NVIDIA, AMD, Intel, Apple Silicon) works reliably without assuming CUDA on AMD/Intel PCs!"""
    if disable_hw or os.environ.get("MAD_DISABLE_HW", "").strip().lower() in ("1", "true", "yes"):
        return {
            "hw_decode": "cpu",
            "hw_decode_args": [],
            "hw_encode": "libx264",
            "hw_encode_args": ["-c:v", "libx264", "-preset", "veryfast"],
            "hw_encode_pix_fmt": "yuv420p",
            "gpu_shader": {"backend": "cpu_disabled"} if disable_hw else get_gpu_service().info,
        }
    if ff in _HW_CACHE:
        res = dict(_HW_CACHE[ff])
        res["gpu_shader"] = get_gpu_service().info
        return res

    hw_decode = "cpu"
    hw_decode_args: list[str] = []
    decode_order = (
        ("cuda", "d3d11va", "dxva2", "qsv")
        if sys.platform == "win32"
        else (("videotoolbox",) if sys.platform == "darwin" else ("cuda", "vaapi", "qsv"))
    )

    try:
        out = sp.check_output([ff, "-hide_banner", "-hwaccels"], stderr=sp.STDOUT, timeout=6).decode("utf-8", "replace").lower()
        avail = set(ln.strip() for ln in out.splitlines() if ln.strip())
        cands = [c for c in decode_order if c in avail]
        if cands:
            with tempfile.TemporaryDirectory() as td:
                probe_mp4 = Path(td) / "probe.mp4"
                gen = sp.run([
                    ff, "-y", "-hide_banner", "-v", "error", "-nostdin",
                    "-f", "lavfi", "-i", "color=c=navy:s=320x180:d=0.12:r=24",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(probe_mp4),
                ], stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=8)
                if gen.returncode == 0 and probe_mp4.is_file():
                    for cand in cands:
                        extra = ["-hwaccel", cand]
                        if cand == "vaapi" and Path("/dev/dri/renderD128").exists():
                            extra = ["-hwaccel", "vaapi", "-hwaccel_device", "/dev/dri/renderD128"]
                        try:
                            r = sp.run([
                                ff, "-hide_banner", "-v", "error", "-nostdin",
                                *extra, "-i", str(probe_mp4), "-frames:v", "2", "-f", "null", "-",
                            ], stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=6)
                            if r.returncode == 0:
                                hw_decode = cand
                                hw_decode_args = extra
                                break
                        except (OSError, sp.SubprocessError):
                            continue
    except (OSError, sp.SubprocessError):
        pass

    hw_encode = "libx264"
    hw_encode_args = ["-c:v", "libx264", "-preset", "veryfast"]
    hw_encode_pix_fmt = "yuv420p"

    if sys.platform == "win32":
        encoder_probes = [
            ("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "18", "-b:v", "0"], "yuv420p"),
            ("h264_amf", ["-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "18", "-qp_p", "18"], "yuv420p"),
            ("h264_qsv", ["-c:v", "h264_qsv", "-preset", "medium", "-global_quality", "18"], "nv12"),
            ("h264_mf", ["-c:v", "h264_mf", "-rate_control", "quality", "-quality", "85"], "nv12"),
        ]
    elif sys.platform == "darwin":
        encoder_probes = [
            ("h264_videotoolbox", ["-c:v", "h264_videotoolbox", "-q:v", "68"], "yuv420p"),
        ]
    else:
        encoder_probes = [
            ("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "18", "-b:v", "0"], "yuv420p"),
            ("h264_qsv", ["-c:v", "h264_qsv", "-preset", "medium", "-global_quality", "18"], "nv12"),
        ]

    with tempfile.TemporaryDirectory() as td_enc:
        probe_out = Path(td_enc) / "enc_probe.mp4"
        for name, enc_args, pix in encoder_probes:
            try:
                if probe_out.exists():
                    probe_out.unlink(missing_ok=True)
                r = sp.run([
                    ff, "-y", "-hide_banner", "-v", "error", "-nostdin",
                    "-f", "lavfi", "-i", "color=c=blue:s=640x360:d=0.12:r=24",
                    "-vf", f"setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709,format={pix}",
                    *enc_args,
                    "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709", "-color_range", "tv",
                    "-movflags", "+faststart", str(probe_out),
                ], stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=8)
                if r.returncode == 0 and probe_out.is_file() and probe_out.stat().st_size > 500:
                    hw_encode = name
                    hw_encode_args = enc_args
                    hw_encode_pix_fmt = pix
                    break
            except (OSError, sp.SubprocessError):
                continue

    info = {
        "hw_decode": hw_decode,
        "hw_decode_args": hw_decode_args,
        "hw_encode": hw_encode,
        "hw_encode_args": hw_encode_args,
        "hw_encode_pix_fmt": hw_encode_pix_fmt,
    }
    _HW_CACHE[ff] = info
    out_info = dict(info)
    out_info["gpu_shader"] = get_gpu_service().info
    return out_info
