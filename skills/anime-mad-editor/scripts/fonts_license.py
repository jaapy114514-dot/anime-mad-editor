"""Offline TrueType/OpenType/TTC font metadata, license & script coverage inspector (v1.4.0).

Pure Python standard-library binary parser (`struct`) — zero third-party font packages, zero network calls.
Reads real embedded OpenType `name` and `cmap` tables to audit:
  - Font family, subfamily, copyright, trademark, license description, license URL
  - Commercial/open-source license risk tier (`open_commercial_ok`, `system_bundled_check_required`, `proprietary_or_unknown`)
  - Verified glyph coverage for Simplified Chinese (`zh`), Japanese Kana/Kanji (`ja`), and Latin (`en`)
"""
import os
from pathlib import Path
import struct


# Representative test codepoints per script to verify real cmap coverage (no tofu boxes!)
SCRIPT_PROBES = {
    "en": [ord(c) for c in "ABCXYZabcxyz0123456789"],
    "zh": [ord(c) for c in "你的名字时间星光梦想心"],
    "ja": [ord(c) for c in "あいうえおカキクケコ君名時空"],
}

OPEN_LICENSE_PATTERNS = (
    ("SIL OFL", ("sil open font license", "open font license", "scripts.sil.org/ofl", "ofl-1.1", "ofl 1.1")),
    ("Apache-2.0", ("apache license, version 2.0", "apache.org/licenses/license-2.0")),
    ("MIT", ("mit license", "permission is hereby granted, free of charge")),
    ("CC0 / Public Domain", ("public domain", "cc0", "unlicense")),
    ("Ubuntu Font Licence", ("ubuntu font licence",)),
)

SYSTEM_BUNDLED_HINTS = (
    "microsoft", "monotype", "founder", "fzyao", "yu gothic", "meiryo", "simhei", "simsun",
    "yahei", "apple", "hiragino", "pingfang", "segoe", "calibri", "arial", "times new roman",
    "dengxian", "kaiti", "fangsong", "heiti",
)


def _read_sfnt_tables(data: bytes, font_offset: int) -> dict[bytes, tuple[int, int]]:
    """Read table directory of one SFNT face starting at `font_offset`."""
    if font_offset + 12 > len(data):
        return {}
    sfnt_ver, num_tables = struct.unpack_from(">4sH", data, font_offset)
    if sfnt_ver not in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1"):
        return {}
    tables = {}
    pos = font_offset + 12
    for _ in range(min(num_tables, 128)):
        if pos + 16 > len(data):
            break
        tag, _, offset, length = struct.unpack_from(">4sIII", data, pos)
        tables[tag] = (offset, length)
        pos += 16
    return tables


def _parse_name_table(data: bytes, offset: int, length: int) -> dict[int, str]:
    """Decode key OpenType `name` IDs (0=copyright, 1=family, 2=subfamily, 4=full, 7=trademark, 13=license, 14=license_url)."""
    out: dict[int, str] = {}
    if offset + 6 > len(data):
        return out
    _, count, str_offset = struct.unpack_from(">HHH", data, offset)
    storage_base = offset + str_offset
    rec_pos = offset + 6
    target_ids = {0, 1, 2, 4, 7, 8, 13, 14, 16}

    # Prefer Windows Unicode BMP (platform 3, enc 1/10) or Unicode (platform 0)
    scored: dict[int, tuple[int, str]] = {}
    for _ in range(min(count, 512)):
        if rec_pos + 12 > len(data):
            break
        plat, enc, lang, nid, slen, soff = struct.unpack_from(">HHHHHH", data, rec_pos)
        rec_pos += 12
        if nid not in target_ids or slen == 0:
            continue
        s0 = storage_base + soff
        s1 = s0 + slen
        if s1 > len(data):
            continue
        raw = data[s0:s1]
        try:
            if plat in (0, 3):
                txt = raw.decode("utf-16-be", errors="ignore").strip("\x00 ").strip()
                prio = 3 if (plat == 3 and lang in (0x0409, 0x0804, 0x0411)) else 2
            elif plat == 1 and enc == 0:
                txt = raw.decode("mac_roman", errors="ignore").strip("\x00 ").strip()
                prio = 1
            else:
                continue
        except Exception:
            continue
        if not txt:
            continue
        if nid not in scored or prio > scored[nid][0]:
            scored[nid] = (prio, txt)

    for nid, (_, txt) in scored.items():
        out[nid] = txt
    return out


def _parse_cmap_codepoints(data: bytes, offset: int, length: int, probes: set[int]) -> set[int]:
    """Check which probe Unicode codepoints exist in the font's `cmap` table (formats 4 and 12)."""
    found: set[int] = set()
    if offset + 4 > len(data):
        return found
    _, num_sub = struct.unpack_from(">HH", data, offset)
    pos = offset + 4
    subtables = []
    for _ in range(min(num_sub, 64)):
        if pos + 8 > len(data):
            break
        plat, enc, rel_off = struct.unpack_from(">HHI", data, pos)
        pos += 8
        if plat in (0, 3):
            subtables.append(offset + rel_off)

    for st_off in subtables:
        if st_off + 4 > len(data):
            continue
        fmt = struct.unpack_from(">H", data, st_off)[0]
        if fmt == 4 and st_off + 14 <= len(data):
            seg_x2 = struct.unpack_from(">H", data, st_off + 6)[0]
            seg_n = seg_x2 // 2
            end_pos = st_off + 14
            start_pos = end_pos + seg_x2 + 2
            if start_pos + seg_x2 > len(data):
                continue
            ends = struct.unpack_from(f">{seg_n}H", data, end_pos)
            starts = struct.unpack_from(f">{seg_n}H", data, start_pos)
            for cp in probes:
                if cp > 0xFFFF or cp in found:
                    continue
                for s_lo, s_hi in zip(starts, ends):
                    if s_lo <= cp <= s_hi and s_hi != 0xFFFF:
                        found.add(cp)
                        break
        elif fmt == 12 and st_off + 16 <= len(data):
            n_groups = struct.unpack_from(">I", data, st_off + 12)[0]
            g_pos = st_off + 16
            if g_pos + n_groups * 12 > len(data):
                continue
            for _ in range(min(n_groups, 65536)):
                s_lo, s_hi, _ = struct.unpack_from(">III", data, g_pos)
                g_pos += 12
                for cp in probes:
                    if s_lo <= cp <= s_hi:
                        found.add(cp)
    return found


def inspect_font_file(path: Path) -> dict:
    """Parse one .ttf/.otf/.ttc file and return license classification + script coverage."""
    p = Path(path)
    if not p.is_file():
        return {"path": str(p), "exists": False, "status": "missing"}
    try:
        data = p.read_bytes()
    except OSError as exc:
        return {"path": str(p), "exists": False, "status": "unreadable", "error": str(exc)}

    # Support TTC font collections by inspecting face 0
    face_offset = 0
    if data[:4] == b"ttcf" and len(data) >= 16:
        face_offset = struct.unpack_from(">I", data, 12)[0]

    tables = _read_sfnt_tables(data, face_offset)
    if b"name" not in tables:
        return {"path": str(p), "file": p.name, "exists": True, "status": "unparsed_format"}

    names = _parse_name_table(data, *tables[b"name"])
    family = names.get(16) or names.get(1) or p.stem
    subfamily = names.get(2, "Regular")
    copyright_txt = names.get(0, "")
    license_desc = names.get(13, "")
    license_url = names.get(14, "")
    manufacturer = names.get(8, "")

    all_meta = " ".join([family, copyright_txt, license_desc, license_url, manufacturer]).lower()
    primary_lic_meta = " ".join([license_desc, license_url]).lower()
    explicit_proprietary_eula = any(
        tok in primary_lic_meta or tok in copyright_txt.lower()[:120]
        for tok in (
            "microsoft supplied font",
            "microsoft.com/en-us/typography",
            "microsoft.com/typography",
            "microsoft corporation. all rights reserved",
            "apple inc. all rights reserved",
            "monotype imaging",
            "founder electronics",
        )
    )

    # Classify license honestly: proprietary OS vendor EULAs take precedence over appended third-party
    # sub-component notices (e.g., Biblical Hebrew MIT layout code bundled inside Microsoft Segoe UI!).
    detected_license = "Unknown / Check Vendor EULA"
    tier = "proprietary_or_unknown"
    commercial_safe = False
    advice = "Verify font EULA before commercial redistribution or embedding."

    if not explicit_proprietary_eula:
        search_target = primary_lic_meta
        for lic_name, needles in OPEN_LICENSE_PATTERNS:
            if any(nd in search_target for nd in needles):
                detected_license = lic_name
                tier = "open_commercial_ok"
                commercial_safe = True
                advice = "Open-license metadata match only. Verify the actual font and license before release."
                break

    if not commercial_safe:
        if explicit_proprietary_eula or any(h in all_meta for h in SYSTEM_BUNDLED_HINTS):
            detected_license = "OS / Vendor System Font (Proprietary EULA)"
            tier = "system_bundled_check_required"
            commercial_safe = False
            advice = (
                "Preinstalled OS/vendor font. Personal playback is normally fine, but commercial video publishing or "
                "redistributing the font file requires checking the vendor EULA. Prefer SIL OFL fonts (e.g. Noto Serif SC / Noto Sans SC) for worry-free publishing."
            )

    # Probe Unicode coverage for EN / ZH / JA
    all_probes = set().union(*SCRIPT_PROBES.values())
    found = _parse_cmap_codepoints(data, *tables[b"cmap"], all_probes) if b"cmap" in tables else set()
    coverage = {}
    for lang_k, cps in SCRIPT_PROBES.items():
        hit = sum(1 for cp in cps if cp in found)
        coverage[lang_k] = round(hit / max(1, len(cps)), 2)

    return {
        "file": p.name,
        "path": str(p),
        "exists": True,
        "status": "ok",
        "family": family,
        "subfamily": subfamily,
        "license_detected": detected_license,
        "license_tier": tier, "evidence_only": True,
        "collection_first_face_only": data[:4] == b"ttcf",
        "open_commercial_ok": commercial_safe,
        "license_url": license_url[:180],
        "copyright": copyright_txt[:180],
        "coverage": coverage,
        "supports_trilingual": all(coverage[k] >= 0.85 for k in ("en", "zh", "ja")),
        "advice": advice,
    }


def system_font_dirs(extra_dirs: list[Path] | None = None) -> list[Path]:
    dirs: list[Path] = []
    if extra_dirs:
        dirs.extend(Path(d) for d in extra_dirs)
    if os.name == "nt":
        win_dir = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
        if win_dir:
            dirs.append(Path(win_dir) / "Fonts")
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            dirs.append(Path(local_app) / "Microsoft" / "Windows" / "Fonts")
    else:
        dirs.extend([
            Path("/usr/share/fonts"),
            Path("/usr/local/share/fonts"),
            Path.home() / ".local" / "share" / "fonts",
            Path("/System/Library/Fonts"),
            Path("/Library/Fonts"),
            Path.home() / "Library" / "Fonts",
        ])
    return [d for d in dirs if d.is_dir()]


def discover_and_audit_fonts(preferred_names: list[str] | None = None,
                             extra_dirs: list[Path] | None = None) -> dict:
    """Scan local font directories, audit preferred fonts, and pick the best verified OFL + fallback fonts per script."""
    dirs = system_font_dirs(extra_dirs)
    candidates: list[Path] = []
    preferred_low = [n.lower() for n in (preferred_names or []) if n]
    priority_needles = (
        "noto", "sourcehan", "source_han", "sarasa", "wenquanyi", "wqy", "harmony",
        "msyh", "yugoth", "meiryo", "simhei", "deng", "segoe", "consola", "inter", "dejavu",
    )

    seen_files = set()
    for d in dirs:
        try:
            for p in d.rglob("*"):
                if p.suffix.lower() not in (".ttf", ".otf", ".ttc") or not p.is_file():
                    continue
                low = p.name.lower()
                if low in seen_files:
                    continue
                if any(k in low for k in priority_needles) or any(k in low for k in preferred_low):
                    seen_files.add(low)
                    candidates.append(p)
        except OSError:
            continue

    audited = [inspect_font_file(p) for p in sorted(candidates, key=lambda x: x.name.lower())]
    ok_fonts = [f for f in audited if f.get("status") == "ok"]

    def pick_best(lang_code: str, prefer_serif: bool = False, prefer_bold: bool = False) -> dict | None:
        pool = [f for f in ok_fonts if f["coverage"].get(lang_code, 0.0) >= 0.85]
        if not pool:
            pool = [f for f in ok_fonts if f["coverage"].get(lang_code, 0.0) > 0.0]
        if not pool:
            return None

        def rank(f: dict):
            name_low = (f["family"] + " " + f["file"]).lower()
            is_open = 1 if f["open_commercial_ok"] else 0
            is_serif = 1 if ("serif" in name_low or "song" in name_low or "mincho" in name_low) else 0
            is_bold = 1 if ("bold" in name_low or "bd." in name_low or "b.ttc" in name_low) else 0
            # Note: avoid variable NotoSansSC-VF when static bold/yahei is preferred for Pillow unless no other open font
            is_vf = 1 if "-vf" in name_low else 0
            return (
                f["coverage"].get(lang_code, 0.0),
                is_open,
                (1 if (is_serif == int(prefer_serif)) else 0) * 3,
                (1 if (is_bold == int(prefer_bold)) else 0) * 2,
                -is_vf if (not prefer_serif) else 0,
            )

        return max(pool, key=rank)

    selected = {
        "zh_serif": pick_best("zh", prefer_serif=True, prefer_bold=False),
        "zh_sans": pick_best("zh", prefer_serif=False, prefer_bold=False),
        "zh_bold": pick_best("zh", prefer_serif=False, prefer_bold=True),
        "ja_serif": pick_best("ja", prefer_serif=True, prefer_bold=False),
        "ja_sans": pick_best("ja", prefer_serif=False, prefer_bold=False),
        "ja_bold": pick_best("ja", prefer_serif=False, prefer_bold=True),
        "en_sans": pick_best("en", prefer_serif=False, prefer_bold=False),
        "en_bold": pick_best("en", prefer_serif=False, prefer_bold=True),
    }

    warnings = []
    for role, info in selected.items():
        if info is None:
            warnings.append(f"No verified font found for role '{role}'.")
        elif not info["open_commercial_ok"]:
            warnings.append(
                f"Role '{role}' fell back to '{info['family']}' ({info['license_detected']}). "
                "Install an SIL OFL CJK font (e.g. Noto Serif SC / Noto Sans SC) and check its license."
            )

    return {
        "scanned_count": len(ok_fonts),
        "selected": selected,
        "open_commercial_fonts": [f for f in ok_fonts if f["open_commercial_ok"]],
        "all_audited": ok_fonts,
        "warnings": warnings,
    }
