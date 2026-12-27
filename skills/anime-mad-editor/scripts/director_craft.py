"""Group G (v1.8.5): Editing Knowledge Base Auto-Recall, Director Decision,
Aesthetic Self-Review, Proactive Secondary Revision & Candidate Knowledge Staging.

Design Red Lines:
  - Explicitly separates Agent/Director aesthetic & narrative judgment from Python
    objective checks and structured decision support (`python_can_replace_director_judgment = False`).
  - Forbids collapsing aesthetic self-review into a single numeric score
    (`single_aesthetic_score = None`, `single_aesthetic_score_forbidden = True`).
  - Protects artistic intent & intentional negative space against metric-chasing edits.
  - Never auto-overwrites active Skill files; new lessons enter candidate staging first.
  - Keeps AI image generation, AI frame interpolation, quality enhancement, and extra
    atmosphere glow strictly OFF by default.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import os
import re
import tempfile
import json
from pathlib import Path
from typing import Any


ENGINE_VERSION = "1.8.5"

MANDATORY_CORE_DOCS: tuple[str, ...] = (
    "SKILL.md",
    "references/analysis.md",
    "references/arc.md",
    "references/craft_knowledge_base.json",
    "references/director_workflow.md",
    "references/editing.md",
    "references/editing_engine.md",
    "references/emotion.md",
    "references/impact_editing.md",
    "references/kinetic_lyrics.md",
    "references/learning/abc.md",
    "references/learning/rapid_memory.md",
    "references/learning/cases.json",
    "references/learning/interviews.md",
    "references/learning/montage.md",
    "references/learning/narrative.md",
    "references/learning/sources.md",
    "references/phrase_design.md",
    "references/production.md",
    "references/quality.md",
    "references/rehearsal.md",
    "references/sources.md",
    "references/subtitles.md",
    "references/vision.md",
    "templates/client-brief.txt",
    "templates/proposal.txt",
    "templates/review.md",
    "LICENSE.md",
    "requirements.txt",
    "requirements-vision.txt",
)
INTERVIEW_PAGES = {
    "wells_1": "https://theplaylist.net/director-charlotte-wells-on-aftersun-and-the-accumulation-artifacts-of-memory-nyff-20221021/",
    "wells_2": "https://theplaylist.net/director-charlotte-wells-on-aftersun-and-the-accumulation-artifacts-of-memory-nyff-20221021/2/",
    "tamano": "https://note.com/monotype_japan/n/nb69a95c42408",
    "rogers": "https://blog.frame.io/2022/04/13/art-of-the-cut-everything-everywhere-all-at-once/",
    "murch": "https://www.moviemaker.com/walter-murch-cutting-from-the-heart-3217/"
}
EMOTION_MODES = {
    "1": "自然铺垫后释放",
    "2": "铺垫后以骤静或顿悟转折",
    "3": "直接爆发，随后补足原因",
    "4": "持续积累，保留余韵，不集中爆发",
    "5": "不预设铺垫或爆发，靠设计或沉浸形成体验变化",
    "custom": "按自定义意愿处理",
}


def reading_inventory(root: Path, *, include_deep: bool = False) -> list[str]:
    """Return mandatory core documents (excluding on-demand references/kb_deep/ by default)."""
    extra = {
        p.relative_to(root).as_posix()
        for name in ("references", "templates")
        for p in (root / name).rglob("*")
        if p.is_file()
        and p.suffix.lower() in (".md", ".txt", ".json", ".yaml", ".yml", ".csv", ".jsonl")
        and (include_deep or not p.relative_to(root).as_posix().startswith("references/kb_deep/"))
    }
    return list(MANDATORY_CORE_DOCS) + sorted(extra.difference(MANDATORY_CORE_DOCS))


SUPPLEMENTAL_DOCS_BY_NEED: dict[str, str] = {
    "source_subtitles": "references/subtitles.md",
    "quality_or_hdr": "references/quality.md",
    "media_analysis": "references/analysis.md",
    "local_vision_model": "references/vision.md",
    "director_workflow": "references/director_workflow.md",
    "structured_kb": "references/craft_knowledge_base.json",
    "rehearsal": "references/rehearsal.md",
}

REQUIRED_KB_ENTRY_FIELDS: tuple[str, ...] = (
    "id",
    "technique_name",
    "applicable_scenes",
    "music_types_and_moods",
    "camera_language",
    "motion_direction_and_action_phases",
    "subtitle_typography_and_motion",
    "transitions_and_sound_design",
    "conditions_counterexamples_and_taboos",
)

REQUIRED_DIRECTOR_PLAN_SECTIONS: tuple[str, ...] = (
    "core_concept",
    "opening_hook_design",
    "emotion_curve_and_narrative_structure",
    "music_sections_and_in_shot_beats",
    "visual_key_and_color_language",
    "camera_motion_and_gaze_continuity",
    "creative_subtitles_and_kinetic_typography",
    "motif_callbacks_and_ending_design",
    "intentional_negative_space_and_rationale",
)

AESTHETIC_REVIEW_CHECK_IDS: tuple[tuple[str, str], ...] = (
    ("opening_hook_appeal", "开场是否具有吸引力"),
    ("beat_sync_accuracy_and_impact", "卡点是否既准确又具有冲击力"),
    ("action_contact_on_music_accent", "动作接触帧是否真正落在音乐重音上"),
    ("shot_transition_naturalness", "镜头衔接是否自然"),
    ("speed_curve_smoothness", "速度曲线是否流畅"),
    ("meaningless_gimmick_or_repeated_transitions", "是否存在无意义的炫技或重复转场"),
    ("subtitle_design_and_reading_stability", "字幕是否具备设计美感和阅读稳定性"),
    ("no_occlusion_of_eyes_expression_key_action", "是否遮挡人物眼睛、表情和关键动作"),
    ("emotion_progression_and_dynamic_contrast", "情绪是否有递进和高低反差"),
    ("sound_overducking_conflict_inversion", "声音是否存在过度压低、素材冲突和主次倒挂"),
    ("ending_memorability", "结尾是否形成记忆点"),
)

RESPONSIBILITY_BOUNDARY: dict[str, Any] = {
    "python_can_replace_director_judgment": False,
    "agent_director_owns": [
        "creative_concept_and_narrative_meaning",
        "watching_actual_frames_at_playback_speed",
        "listening_to_music_and_mix_balance",
        "aesthetic_self_review_of_opening_emotion_and_ending",
        "deciding_whether_to_preserve_artistic_intent_over_metrics",
        "approving_verified_candidate_lessons_for_human_review",
    ],
    "python_engine_owns": [
        "verifying_mandatory_knowledge_base_loaded",
        "structured_technique_retrieval_and_taboo_filtering",
        "director_plan_and_review_schema_enforcement",
        "objective_timing_readability_occlusion_cadence_and_mix_checks",
        "localized_before_after_diff_generation_and_lossless_rollback",
        "candidate_lesson_staging_isolated_from_active_skill",
    ],
}

DEFAULT_SAFE_POLICY: dict[str, bool] = {
    "ai_image_generation": False,
    "ai_frame_interpolation": False,
    "auto_quality_enhancement": False,
    "extra_atmosphere_glow": False,
}


def default_skill_root() -> Path:
    return Path(__file__).resolve().parents[1]


def default_kb_path(skill_root: Path | None = None) -> Path:
    root = skill_root or default_skill_root()
    return root / "references" / "craft_knowledge_base.json"


# ---------- G.1 Mandatory Knowledge Base Recall ----------

def verify_mandatory_knowledge_recall(
    skill_root: Path | str | None = None,
    loaded_docs: list[str] | set[str] | None = None,
    project_needs: dict[str, bool] | None = None,
    *, production: bool = False, interview_notes: dict | None = None,
) -> dict[str, Any]:
    """Check the full reading inventory and explicit operator declarations for this invocation."""
    notes = interview_notes if isinstance(interview_notes, dict) else {}
    missing_pages = [k for k in INTERVIEW_PAGES if not isinstance(notes.get(k), str) or
                     not notes[k].strip() or notes[k].strip().casefold() in
                     {"done", "ok", "read", "true", "已读", "未读", "不可用", "未核实", "略"}]
    root = Path(skill_root) if skill_root else default_skill_root()
    norm_loaded = {str(Path(d)).replace("\\", "/") for d in (loaded_docs or [])}
    digests = {}

    missing_on_disk: list[str] = []
    missing_loaded: list[str] = []
    present_docs: list[str] = []

    required = reading_inventory(root)
    for rel in required:
        p = root / rel
        if p.is_file() and p.resolve().is_relative_to(root.resolve()) and p.read_text("utf-8-sig").strip():
            digests[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
            present_docs.append(rel)
        else:
            missing_on_disk.append(rel)
        if rel not in norm_loaded:
            missing_loaded.append(rel)

    supp_recommended: list[str] = []
    for need_key, rel in SUPPLEMENTAL_DOCS_BY_NEED.items():
        if (project_needs or {}).get(need_key) and (root / rel).is_file():
            supp_recommended.append(rel)

    kb_file = default_kb_path(root)
    kb_error = None
    try:
        techniques = load_knowledge_base(kb_file)["techniques"]
        digests["references/craft_knowledge_base.json"] = hashlib.sha256(kb_file.read_bytes()).hexdigest()
    except (ValueError, OSError, TypeError, AttributeError) as error:
        kb_error = str(error)
    return {
        "schema": "mandatory_knowledge_recall.v1",
        "version": ENGINE_VERSION,
        "skill_root": str(root.name),
        "mandatory_docs": required,
        "check_scope": "complete_every_invocation",
        "required_interview_pages": INTERVIEW_PAGES,
        "missing_interview_pages": missing_pages,
        "reading_is_self_reported": True,
        "technique_count": len(techniques) if kb_error is None else 0,
        "all_present_on_disk": len(missing_on_disk) == 0,
        "missing_on_disk": missing_on_disk,
        "all_mandatory_loaded": len(missing_loaded) == 0,
        "missing_loaded": missing_loaded,
        "recommended_supplemental_docs": supp_recommended,
        "structured_kb_present": kb_file.is_file(),
        "ready_for_full_mad_production": not missing_on_disk and not missing_loaded and not missing_pages and not kb_error,
        "verified_file_sha256": digests,
        "knowledge_base_error": kb_error,
        "acknowledgement_scope": "File content checked. Agent reading is self-reported, not inferred.",
        "responsibility_boundary": RESPONSIBILITY_BOUNDARY,
    }


# ---------- G.2 Structured Editing Knowledge Index & Technique Selection ----------

def load_techniques(kb_path: Path | str | None = None) -> dict[str, Any]:
    """Use only methods. Neither production nor recommendation needs the case archive."""
    p = Path(kb_path) if kb_path else default_kb_path()
    data = json.loads(p.read_text(encoding="utf-8"))
    entries = data.get("techniques")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Knowledge base must contain a non-empty 'techniques' list.")
    seen = set()
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"].strip() or entry["id"] in seen:
            raise ValueError(f"Missing or duplicate technique id at {idx}")
        seen.add(entry["id"])
        if data.get("schema") == "craft_knowledge_base.v2" and (
                "reference_works_with_timecodes" in entry or "collection" in entry):
            raise ValueError("Move case data out of the technique index")
        entry.pop("reference_works_with_timecodes", None)  # accept older project indexes
        entry.pop("collection", None)
        risks = entry.get("conditions_counterexamples_and_taboos")
        if not isinstance(risks, dict) or risks.get("automation_suitability") not in ("assisted", "director_led", "do_not_automate"):
            raise ValueError("Missing automation policy")
        missing = [f for f in REQUIRED_KB_ENTRY_FIELDS if not entry.get(f)]
        if missing:
            raise ValueError(f"KB entry[{idx}] ({entry.get('id', '?')}) missing fields: {missing}")
    return data


def load_knowledge_base(kb_path: Path | str | None = None) -> dict[str, Any]:
    """Legacy combined view for query-refs and v1 Python consumers only."""
    p = Path(kb_path) if kb_path else default_kb_path()
    data = load_techniques(p)
    if data.get("schema") == "craft_knowledge_base.v2":
        archive = json.loads((p.parent / "learning" / "cases.json").read_text("utf-8"))
        records = archive.get("by_technique")
        if (archive.get("schema") != "learning_cases.v1" or not isinstance(records, dict)
                or set(records) != {e["id"] for e in data["techniques"]}):
            raise ValueError("Learning archive does not match the technique IDs")
    else:
        records = {e["id"]: e.get("reference_works_with_timecodes")
                   for e in json.loads(p.read_text("utf-8"))["techniques"]}
    for entry in data["techniques"]:
        refs = records[entry["id"]]
        if not isinstance(refs, list) or not refs or any(
                not isinstance(r, dict) or not r.get("work_id") or not isinstance(r.get("timecodes"), list)
                or not r["timecodes"] or not all(isinstance(t, str) and t.strip() for t in r["timecodes"]) for r in refs):
            raise ValueError("Missing reference timecodes")
        entry["reference_works_with_timecodes"] = refs
    data["schema"] = "craft_knowledge_base.v1"
    return data


def read_craft(kb: dict[str, Any], ids=()) -> str:
    """Show every technique once or open named cards, without case metadata."""
    wanted = set(ids)
    unknown = wanted.difference(t["id"] for t in kb["techniques"])
    if unknown:
        raise ValueError("Unknown technique IDs: " + ", ".join(sorted(unknown)))
    lines = []
    for t in kb["techniques"]:
        if wanted and t["id"] not in wanted:
            continue
        policy = t["conditions_counterexamples_and_taboos"]
        lines.append(f'{t["id"]} | {t["technique_name"]} | {policy["automation_suitability"]}')
        lines.append(t["motion_direction_and_action_phases"]["guidance"])
        lines.append("适用条件 " + policy["applicable_conditions"])
        lines.append("退回条件 " + policy["counterexamples"])
        if wanted:
            for key in ("subtitle_typography_and_motion", "transitions_and_sound_design"):
                lines.append(json.dumps(t[key], ensure_ascii=False))
            lines.append("禁忌 " + "、".join(policy["taboos"]))
            if t.get("guide_ref") or t.get("extended_kb_ref"):
                lines.append(f'深度文档 {t.get("guide_ref", "")} | 30维数据 {t.get("extended_kb_ref", "")}')
    lines.append(f"本次列出 {len(wanted) or len(kb['techniques'])} 条，手法库共 {len(kb['techniques'])} 条。")
    return "\n".join(lines)


def read_dimensions(root: Path, ids: list[str], dims: list[int]) -> dict[str, Any]:
    """Return selected fields only, keyed by the stable craft ID."""
    kb = load_techniques(default_kb_path(root))
    if not ids or not dims:
        raise ValueError("Use --dims with --ids and at least one dimension (1..30).")
    by_id = {entry["id"]: entry for entry in kb["techniques"]}
    unknown = sorted(set(ids) - by_id.keys())
    if unknown:
        raise ValueError("Unknown craft ID: " + ", ".join(unknown) + ". Use motion_prompt.py for MP numbers.")
    deep = json.loads((root / "references/kb_deep/techniques_30d.json").read_text("utf-8-sig"))
    entries = {entry["id"]: entry for entry in deep["techniques"]}
    if deep["version"] != kb["version"] or entries.keys() != by_id.keys():
        raise ValueError("Core and deep knowledge bases do not match.")
    result = {}
    for name in dict.fromkeys(ids):
        row = entries[name]
        fields = {int(k[1:3]): k for k in row if re.match(r"^d\d{2}_", k)}
        if not set(dims) <= fields.keys():
            raise ValueError("Missing dimension in " + name)
        result[name] = {
            "technique_name": by_id[name]["technique_name"],
            "guide_ref": by_id[name]["guide_ref"],
            "dimensions": {fields[d]: row[fields[d]] for d in dims},
        }
    return result


def _token_set(obj: Any) -> set[str]:
    tokens: set[str] = set()
    if isinstance(obj, str):
        for tok in obj.lower().replace("/", " ").replace(",", " ").replace("、", " ").replace("|", " ").split():
            if tok:
                tokens.add(tok)
        tokens.add(obj.lower().strip())
    elif isinstance(obj, (list, tuple, set)):
        for item in obj:
            tokens |= _token_set(item)
    elif isinstance(obj, dict):
        for v in obj.values():
            tokens |= _token_set(v)
    return tokens


def recommend_techniques(
    kb: dict[str, Any],
    music_profile: dict[str, Any],
    visual_profile: dict[str, Any],
    *,
    project_constraints: dict[str, Any] | None = None,
    max_results: int = 6,
) -> dict[str, Any]:
    """Recommend multi-technique editing combinations from actual music + visual traits.

    Avoids mechanical template application: flags taboo conflicts, exposes counterexamples,
    and builds combinable multi-technique sets across narrative/rhythm/typography/sound.
    """
    constraints = project_constraints or {}
    m_tokens = _token_set(music_profile)
    v_tokens = _token_set(visual_profile)
    query_tokens = m_tokens | v_tokens
    # Only match curated short Chinese cues in free prose. Never mine case notes or long guidance.
    phrases = [s for s in query_tokens if re.search(r"[\u3400-\u9fff]", s) and not _NEGATIVE.search(s)]

    blocked_tags = _token_set(constraints.get("forbidden_techniques") or [])
    # Group exclusions cover all three overlay routes even if a profile mentions memories.
    overlay_ids = {"one_fixed_plane", "memory_plane_handoff", "memory_resolve_face", "overlay_attention"}
    if (constraints.get("allow_overlays") is False or
            blocked_tags.intersection({"叠画", "叠化", "叠印", "双重曝光", "overlay", "overlays"})):
        blocked_tags.update(overlay_ids)
    functional_subs_required = bool(constraints.get("functional_subtitles_required", False))
    has_clean_source_audio = bool(constraints.get("has_clean_source_audio", False))

    # Keep the user's positive phrasing distinct from broad analysis labels.
    asks = (visual_profile.get("style_cues") or []) if isinstance(visual_profile, dict) else []
    asks = [asks] if isinstance(asks, str) else asks
    if isinstance(visual_profile, dict) and visual_profile.get("exclude_overlays"):
        blocked_tags.update(overlay_ids)
    direct_hits = {}
    ranked: list[dict[str, Any]] = []
    cautioned: list[dict[str, Any]] = []

    for entry in kb.get("techniques", []):
        tid = str(entry["id"])
        cat = str(entry.get("category", "general"))
        entry_music = _token_set(entry["music_types_and_moods"])
        entry_scene = _token_set(entry["applicable_scenes"])
        entry_cam = _token_set(entry["camera_language"])
        entry_mot = _token_set(entry["motion_direction_and_action_phases"])
        entry_sub = _token_set(entry["subtitle_typography_and_motion"])
        entry_snd = _token_set(entry["transitions_and_sound_design"])

        matched_dims: list[str] = []
        evidence_hits = 0

        cues = sorted(tag for tag in entry.get("style_tags", []) if len(tag) >= 2 and
                      any(tag in phrase for phrase in phrases))
        # An explicit request to keep A dominant takes precedence over general overlap cues.
        if tid in {"memory_plane_handoff", "memory_resolve_face"} and any(
                word in phrase for word in ("一主一淡", "一清一淡", "一个明显", "一个不明显", "一层淡", "只叠一点")
                for phrase in phrases):
            cues = [s for s in cues if s not in {"叠画", "叠化", "叠印", "双重曝光", "记忆交叠"}]
        precise = {tag for tag in cues if
                   (len(tag) >= 3 or tag in {"叠画", "叠印", "短音", "连切", "快切", "群像", "大字", "镂空", "排版", "排盘", "字幕", "环境", "硬切"})
                   and any(isinstance(ask, str) and tag in ask for ask in asks)}
        direct_hits[tid] = sum(not any(tag != other and tag in other for other in precise)
                               for tag in precise)
        if cues:
            matched_dims.append("style:" + ",".join(cues[:3]))
            evidence_hits += len(cues)

        for dim_name, e_toks, q_toks in (
            ("music_mood", entry_music, m_tokens | query_tokens),
            ("scene_fit", entry_scene, query_tokens),
            ("camera_language", entry_cam, v_tokens | query_tokens),
            ("motion_phase", entry_mot, v_tokens | query_tokens),
            ("subtitle_style", entry_sub, query_tokens),
            ("transition_sound", entry_snd, query_tokens),
        ):
            overlap = sorted(t for t in (e_toks & q_toks) if len(t) >= 2)
            if overlap:
                matched_dims.append(f"{dim_name}:{','.join(overlap[:3])}")
                evidence_hits += len(overlap)

        # Evaluate taboos and hard project constraints
        cautions: list[str] = []
        taboo_info = entry["conditions_counterexamples_and_taboos"]
        auto_risk = str(taboo_info.get("automation_suitability", "assisted"))

        if (tid.lower() in blocked_tags or _token_set(entry["technique_name"]) & blocked_tags
                or set(entry.get("style_tags", ())) & blocked_tags):
            cautions.append("explicitly_forbidden_by_project_constraints")
        if auto_risk == "do_not_automate":
            cautions.append("requires_manual_art_direction_not_safe_for_automation")
        if functional_subs_required and entry.get("may_reduce_functional_legibility"):
            cautions.append("conflicts_with_functional_subtitle_legibility")
        if entry.get("requires_clean_source_audio") and not has_clean_source_audio:
            cautions.append("no_clean_source_audio_proposal_position_only")

        rec = {
            "id": tid,
            "technique_name": entry["technique_name"],
            "category": cat,
            "matched_dimensions": matched_dims,
            "match_breadth": len(matched_dims),
            "evidence_hits": evidence_hits,
            "automation_suitability": auto_risk,
            "action_guidance": entry["motion_direction_and_action_phases"]["guidance"],
            "subtitle_guidance": entry["subtitle_typography_and_motion"].get("style", ""),
            "conditions_counterexamples_and_taboos": taboo_info,
            "cautions": cautions,
        }
        if any(c.startswith(("explicitly_forbidden", "requires_manual_art_direction", "conflicts_with_functional")) for c in cautions):
            cautioned.append(rec)
        else:
            if matched_dims:
                ranked.append(rec)

    ranked.sort(key=lambda r: (direct_hits[r["id"]], r["match_breadth"],
                               r["evidence_hits"], r["id"]), reverse=True)
    selected = ranked[: max(0, int(max_results))]

    # Build multi-technique combination covering distinct categories (never single mechanical template)
    by_cat: dict[str, dict[str, Any]] = {}
    for item in selected:
        c = item["category"]
        if c not in by_cat:
            by_cat[c] = item
    combo_ids = [v["id"] for v in by_cat.values()]
    combinations = []
    if len(combo_ids) >= 2:
        combinations.append({
            "combination_name": "cross_craft_synergy_set",
            "technique_ids": combo_ids,
            "categories_covered": sorted(by_cat.keys()),
            "rationale": (
                "Combines complementary techniques across separate craft layers "
                "(pacing/action, visual/motif, typography, sound) instead of repeating one gimmick."
            ),
        })

    return {
        "schema": "technique_recommendation.v1",
        "version": ENGINE_VERSION,
        "template_blind_apply_forbidden": True,
        "requires_director_scene_verification": True,
        "recommended_techniques": selected,
        "recommended_combinations": combinations,
        "cautioned_or_blocked": cautioned,
        "default_safe_policy": DEFAULT_SAFE_POLICY.copy(),
    }


def query_reference_timecodes(
    kb: dict[str, Any],
    *,
    query: str | None = None,
    work_id: str | None = None,
) -> dict[str, Any]:
    """Retrieve verified reference timecodes on demand without re-watching the whole library."""
    q = (query or "").strip().lower()
    w = (work_id or "").strip().lower()
    hits: list[dict[str, Any]] = []
    skip_keys = {"reference_works_with_timecodes", "extended_kb_ref", "guide_ref", "confidence_level", "evidence_level"}
    for entry in kb.get("techniques", []):
        blob = json.dumps({k: v for k, v in entry.items() if k not in skip_keys}, ensure_ascii=False).lower()
        for ref in entry.get("reference_works_with_timecodes", []):
            ref_id = str(ref.get("work_id", "")).lower()
            ref_blob = json.dumps(ref, ensure_ascii=False).lower()
            if w and w != ref_id and w not in re.split(r"[^a-z0-9]+", ref_id):
                continue
            if q and q not in blob and q not in ref_blob:
                continue
            hits.append({
                "technique_id": entry["id"],
                "technique_name": entry["technique_name"],
                "work_id": ref.get("work_id"),
                "title": ref.get("title"),
                "timecodes": ref.get("timecodes"),
                "observation_scope": ref.get("observation_scope"),
                "evidence_note": ref.get("evidence_note"),
                "creator": ref.get("creator"),
                "source_url": ref.get("source_url"),
                "reinspection_policy": "reopen_targeted_window_only_when_authorized_never_rescan_all_films",
            })
    return {
        "schema": "reference_timecode_query.v1",
        "query": query,
        "work_id": work_id,
        "hit_count": len(hits),
        "hits": hits,
    }


# ---------- G.3 Director Plan Mechanism ----------

def drum_cut_policy(brief):
    """Structured instruction wins. Only infer from a direct, affirmative request."""
    rule = (brief.get("constraints") or {}).get("drum_hard_cut", brief.get("drum_hard_cut"))
    if rule is not None:
        if type(rule) is not bool:
            raise ValueError("drum_hard_cut must be boolean")
        return rule
    request = " ".join(str(brief.get(k, "")) for k in
                       ("request", "user_request", "editing_style", "style", "instructions", "theme"))
    return any(re.search(r"(?:根据|按|跟随|跟着|踩着)鼓点(?:逐拍|全部|进行|做)?硬切", phrase)
               and not re.search(r"不要|禁止|取消|别|不能|不想|无需|避免|勿|不按|不根据", phrase)
               for phrase in re.split(r"[，。！？,;\n]", request))


def _protected(item):
    return any(item.get(k) for k in ("locked", "artistic_expression_protected",
                "intentional_negative_space", "user_locked", "keep_ranges", "drum_cut_protected"))


def bind_drum_hard_cuts(timeline, drum_frames):
    """Apply only at selected output boundaries. Never invent a beat, move a shot or shorten a hold."""
    plan = copy.deepcopy(timeline)
    targets = list(drum_frames)
    if not all(type(f) is int and f > 0 for f in targets):
        raise ValueError("Expected positive integer output frame numbers")
    targets = set(targets)
    clips = plan.get("clips") or []
    applied, conflicts = [], []
    for i, clip in enumerate(clips):
        frame = clip.get("out_frame_start")
        if i == 0 or frame not in targets:
            continue
        if _protected(plan) or _protected(clip) or _protected(clips[i-1]):
            conflicts.append(frame)
            continue
        applied.append(frame)
        clip.pop("render_transition", None)
        clip["transition_in"] = dict(type="hard_cut", frames=0, direction="none")
    for clip in clips:
        if clip.get("out_frame_start") in applied:
            clip["drum_cut_protected"] = True
    return dict(timeline=plan, applied_frames=applied, protected_conflicts=conflicts,
                unaligned_frames=sorted(targets.difference(applied, conflicts)))


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


_NEGATIVE = re.compile(r"不要|不使用|禁用|禁止|取消|别用|不用|不能|不想|无需|避免|勿|不按|不根据|不加|去掉|不做|不允许|不需要|拒绝|别加|别做")


_OVERLAY_NOUN = r"(?:叠画|叠化|叠印|双重曝光|双曝|叠影|重叠画面)(?:效果|转场)?"
_OVERLAY_BAN = re.compile(
    r"(?:请|麻烦)?(?:全片|全程|整首|整片|所有镜头)?(?:都)?(?:请)?"
    r"(?:不要|禁用|禁止|别用|不用|不加|去掉|不做|无需|取消|不允许|拒绝|避免|不能|不准|不可|别|不)"
    r"(?:再)?(?:使用|做|加|用|出现|安排|采用|有)?(?:任何|所有)?"
    + _OVERLAY_NOUN + r"(?:(?:和|、|与|或|以及|/)" + _OVERLAY_NOUN + r")*(?:了|吧)?"
)


def visual_profile_with_request(brief: dict[str, Any]) -> dict[str, Any]:
    """Include positive style cues only. No work titles, song names or archive lookups."""
    exclude_overlays = False
    phrases = []
    for key in ("request", "user_request", "editing_style", "style", "instructions", "theme"):
        if isinstance(brief.get(key), str):
            clean = re.sub(r"《[^》]*》", "", brief[key])
            clean = clean.replace("不要破坏", "保留").replace("不要打破", "保留")
            clean = re.sub(r"(字幕|歌词)(?:字)?不要(?:移动|变位置|动)", r"固定\1", clean)
            # Only infer unscoped prohibitions. Segment restrictions belong in a local brief.
            if any(_OVERLAY_BAN.fullmatch(re.sub(r"\s+", "", part))
                   for part in re.split(r"[，。！？,;；\n]", clean)):
                exclude_overlays = True
            phrases.extend(p.strip() for p in re.split(r"[，。！？,;；\n]", clean) if p.strip()
                           and not _NEGATIVE.search(p))
    return {"profile": brief.get("visual_profile") or {}, "style_cues": phrases, "exclude_overlays": exclude_overlays}


def build_director_plan(
    project_brief: dict[str, Any],
    *,
    kb: dict[str, Any] | None = None,
    skill_root: Path | str | None = None,
    loaded_docs: list[str] | None = None,
    music_summary: dict[str, Any] | None = None,
    shots_summary: dict[str, Any] | None = None,
    execution_authority: str = "confirm_before_edit",
    production: bool = False,
) -> dict[str, Any]:
    """Build a complete 9-section Director Plan before editing.

    When execution_authority == 'autonomous_authorized', marks requires_repeated_confirmation=False
    so the agent executes cleanly within authorized scope without nagging the user.
    """
    if execution_authority not in ("autonomous_authorized", "confirm_before_edit"):
        raise ValueError("execution_authority must be 'autonomous_authorized' or 'confirm_before_edit'")

    root = Path(skill_root) if skill_root else default_skill_root()
    kb_data = kb or load_techniques(default_kb_path(root))
    recall = verify_mandatory_knowledge_recall(
        root, loaded_docs=loaded_docs or project_brief.get("read_docs"), project_needs=project_brief.get("project_needs"),
        interview_notes=project_brief.get("interview_notes"),
        production=production,
    )

    music_prof = project_brief.get("music_profile") or {}
    vis_prof = visual_profile_with_request(project_brief)
    constraints = project_brief.get("constraints") or {}
    recs = recommend_techniques(kb_data, music_prof, vis_prof, project_constraints=constraints)

    # Extract machine context if analysis summaries were provided
    sections_list = (music_summary or {}).get("sections") or project_brief.get("music_sections") or []
    shot_count = (shots_summary or {}).get("shot_count") or len((shots_summary or {}).get("shots") or [])

    intent = project_brief.get("emotion_intent")
    intent = intent.strip() if isinstance(intent, str) else ""
    mode = str(project_brief.get("emotion_choice", "")).strip()
    directions = project_brief.get("directions") or []
    if not isinstance(directions, list) or any(pid not in tuple("ABCDE") for pid in directions):
        raise ValueError("directions must be a list of A to E")
    decided = mode in EMOTION_MODES and bool(intent) and bool(directions)
    pending = "先确认剪法、是否铺垫、是否爆发以及体验落点。"
    arc_text = ("、".join(directions) + " · " + EMOTION_MODES[mode] + "。" + intent) if decided else pending
    ready = recall["ready_for_full_mad_production"] and decided
    overrides = project_brief.get("director_overrides") or {}
    top_ids = [t["id"] for t in recs["recommended_techniques"][:4]]

    plan_sections: dict[str, dict[str, Any]] = {
        "core_concept": {
            "title_zh": "核心创作概念",
            "summary": overrides.get("core_concept") or project_brief.get("theme") or "围绕曲目情绪与核心人物关系建立单一清晰的情感主轴（待导演结合实片确认）。",
            "selected_techniques": top_ids,
            "director_editable": True,
        },
        "opening_hook_design": {
            "title_zh": "开场抓眼设计",
            "summary": overrides.get("opening_hook_design") or "根据开场乐句和已确认的方向，写下观众第一眼要辨认什么、接着期待什么。",
            "target_hook_window_s": project_brief.get("opening_hook_window_s"),
            "director_editable": True,
        },
        "emotion_curve_and_narrative_structure": {
            "title_zh": "情绪曲线与叙事结构",
            "summary": overrides.get("emotion_curve_and_narrative_structure") or arc_text,
            "intent": intent, "mode": mode, "directions": directions,
            "sections_reference": sections_list,
            "director_editable": True,
        },
        "music_sections_and_in_shot_beats": {
            "title_zh": "音乐段落与镜内重拍",
            "summary": overrides.get("music_sections_and_in_shot_beats") or "主强拍按乐句决定切镜或保留长镜，次重音交由镜内动作接触帧（落脚、抬眼、触物）与文字落稳承接，绝不把每个 onset 1:1 切成碎镜。",
            "music_section_count": len(sections_list),
            "director_editable": True,
        },
        "visual_key_and_color_language": {
            "title_zh": "主视觉与色彩语言",
            "summary": overrides.get("visual_key_and_color_language") or "以原片真实光色构建冷暖段落反差（如暗冷过渡→日光/暖暮释放），默认不加额外氛围光与 AI 增强，高光场景严格保护人物眼神与暗线。",
            "color_arc": project_brief.get("color_arc") or ["unspecified_inspect_footage"],
            "director_editable": True,
        },
        "camera_motion_and_gaze_continuity": {
            "title_zh": "镜头运动与视线衔接",
            "summary": overrides.get("camera_motion_and_gaze_continuity") or "按入出方向、视线落点与动作预备→接触→反应→离场四相选镜；切点后先确保观众立即找到主角，再考虑匹配运动转场。",
            "available_shot_count": shot_count,
            "director_editable": True,
        },
        "creative_subtitles_and_kinetic_typography": {
            "title_zh": "创意字幕与动态排版",
            "summary": overrides.get("creative_subtitles_and_kinetic_typography") or "先定最难摆字帧与跨镜稳定阅读栏，避开眼睛/嘴型/手部接触点与原字幕；原文承节奏、译文保持稳定，360w 手机端可读性必检且禁逐帧闪色。",
            "subtitle_policy": project_brief.get("subtitle_policy") or "functional_readable_first",
            "director_editable": True,
        },
        "motif_callbacks_and_ending_design": {
            "title_zh": "意象回环与结尾设计",
            "summary": overrides.get("motif_callbacks_and_ending_design") or "关键意象或物件在后半段回返时必须伴随动作、关系或声音状态变化；尾声留足收束呼吸与高辨识度记忆画面。",
            "motifs": project_brief.get("motifs") or [],
            "director_editable": True,
        },
        "intentional_negative_space_and_rationale": {
            "title_zh": "主动留白的位置及理由",
            "slots": overrides.get("intentional_negative_space_slots", project_brief.get("intentional_negative_space_slots") or []),
            "summary": "仅在角色反应、声音延续或阅读需要时保留。无相应证据无需安排。",
            "director_editable": True,
        },
    }

    hard = drum_cut_policy(project_brief)
    if hard:
        plan_sections["music_sections_and_in_shot_beats"].update(
            summary="根据鼓点硬切。按用户给定范围标出鼓击帧，逐拍核对切口，保留指定硬切和锁镜。冲突单列复核。",
            targets=project_brief.get("drum_frames", []), intervention="explicit_only")
    autonomous = execution_authority == "autonomous_authorized" and ready
    return {
        "schema": "director_plan.v1",
        "version": ENGINE_VERSION,
        "project_title": str(project_brief.get("project_title") or "Untitled MAD Project"),
        "execution_authority": execution_authority,
        "requires_repeated_confirmation": execution_authority == "confirm_before_edit",
        "draft_only": not ready,
        "emotion_decision_pending": not decided,
        "reading_or_intent_pending": not ready,
        "user_drum_hard_cut": hard,
        "proceed_directly_within_authorization": autonomous,
        "mandatory_knowledge_recall": recall,
        "technique_recommendations": recs,
        "sections": plan_sections,
        "default_safe_policy": DEFAULT_SAFE_POLICY.copy(),
        "responsibility_boundary": RESPONSIBILITY_BOUNDARY,
    }


def format_director_plan_markdown(plan: dict[str, Any]) -> str:
    lines = [
        f"# 导演方案：{plan['project_title']}（v{plan['version']}）",
        "",
        f"- 授权模式：`{plan['execution_authority']}`（允许直接执行：`{plan['proceed_directly_within_authorization']}`，反复确认：`{plan['requires_repeated_confirmation']}`）",
        f"- 仅供草案 {plan['draft_only']}。尚未登记 {plan['mandatory_knowledge_recall']['missing_loaded']}。文件缺失 {plan['mandatory_knowledge_recall']['missing_on_disk']}。",
        f"- 缺少原文阅读记录 {plan['mandatory_knowledge_recall'].get('missing_interview_pages', [])}。待确认创作意愿 {plan.get('emotion_decision_pending', False)}。",
        f"- 安全底线：AI生图=`False`、AI补帧=`False`、画质增强=`False`、额外氛围光=`False`",
        "",
    ]
    for idx, key in enumerate(REQUIRED_DIRECTOR_PLAN_SECTIONS, 1):
        sec = plan["sections"][key]
        lines.append(f"## {idx}. {sec['title_zh']} (`{key}`)")
        if "summary" in sec:
            lines.append(sec["summary"])
        if "slots" in sec:
            for sl in sec["slots"]:
                lines.append(f"- 位置：`{sl.get('position')}` — 理由：{sl.get('reason')}")
        lines.append("")
    lines.append("## 推荐剪辑手法组合（非机械模板）")
    for rec in plan["technique_recommendations"]["recommended_techniques"]:
        lines.append(f"- **{rec['technique_name']}** (`{rec['id']}`, 自动化适宜度 `{rec['automation_suitability']}`) — 匹配：{'; '.join(rec['matched_dimensions']) or '通用基准'}")
        lines.append(f"  - {rec['action_guidance']}")
        if rec.get("subtitle_guidance"):
            lines.append(f"  - 字幕与排版 {rec['subtitle_guidance']}")
        lines.append(f"  - 退回条件 {rec['conditions_counterexamples_and_taboos']['counterexamples']}")
    if plan["technique_recommendations"]["cautioned_or_blocked"]:
        lines.append("\n### 已触发禁忌/谨慎提示")
        for c in plan["technique_recommendations"]["cautioned_or_blocked"]:
            lines.append(f"- `{c['id']}` ({c['technique_name']})：{', '.join(c['cautions'])}")
    return "\n".join(lines) + "\n"


# ---------- G.4 Aesthetic Self-Review (11 Checks, No Single Score) ----------

def run_aesthetic_self_review(
    timeline: dict[str, Any],
    *,
    director_plan: dict[str, Any] | None = None,
    readability_report: dict[str, Any] | None = None,
    layout_report: dict[str, Any] | None = None,
    sound_audit: dict[str, Any] | None = None,
    action_sync_report: dict[str, Any] | None = None,
    cadence_reports: list[dict[str, Any]] | None = None,
    director_notes: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run all 11 mandatory post-rough-cut aesthetic self-review items.

    Strictly separates:
      - `machine_objective_check`: objective signals computed by Python
      - `director_aesthetic_judgment`: requires actual watching/listening by Codex/human
    Forbids single aesthetic summary scores (`single_aesthetic_score = None`).
    """
    clips = timeline.get("clips") or []
    fps = float(timeline.get("fps") or 24.0)
    notes = director_notes or {}

    # Compute objective helper metrics once
    clip_durs_s = [float(c.get("frames", 0)) / max(1.0, fps) for c in clips]
    opening_dur = clip_durs_s[0] if clip_durs_s else 0.0
    ending_dur = clip_durs_s[-1] if clip_durs_s else 0.0

    # Transition repetition / gimmick check
    tr_seq = [
        str((c.get("render_transition") or c.get("transition_in") or {}).get("type", "hard_cut"))
        for c in clips[1:]
    ]
    non_hard = [t for t in tr_seq if t not in ("hard_cut", "none", "")]
    consec_repeats = [
        {"clip_index": i + 1, "transition": tr_seq[i]}
        for i in range(1, len(tr_seq))
        if tr_seq[i] == tr_seq[i - 1] and tr_seq[i] not in ("hard_cut", "luma_dissolve", "none")
    ]
    gimmick_ratio = round(len(non_hard) / max(1, len(tr_seq)), 3) if tr_seq else 0.0

    # Speed-curve smoothness from cadence_reports
    cad_issues = []
    for cr in cadence_reports or []:
        if cr.get("single_frame_extensions", 0) > 0 or cr.get("max_position_error", 0.0) > 1.5:
            cad_issues.append(cr)

    # Readability & layout occlusion metrics
    sub_issues = []
    if readability_report and not readability_report.get("cues"):
        sub_issues.append({"cue_index": None, "reason": "missing_cues"})
    if readability_report:
        for cue_slot, cue in enumerate(readability_report.get("cues", [])):
            if (cue.get("native_status", cue.get("status_native")) != "pass"
                    or cue.get("mobile_360w_status", cue.get("status_mobile_360w")) != "pass"):
                sub_issues.append({"cue_index": cue.get("cue_index"), "cue_id": cue.get("cue_id"), "text": (cue.get("text") or "")[:32]})
    occ_issues = []
    if layout_report:
        for item in layout_report.get("cues", layout_report.get("items", [])):
            original = next((o for o in item.get("options", []) if o.get("option_id") == "keep_original"), {})
            hits = (original.get("metrics") or {}).get("avoid_hits") or item.get("occlusion_hits")
            if hits or item.get("eyes_mouth_hands_collision"):
                occ_issues.append({"cue_index": item.get("cue_index"), "cue_id": item.get("cue_id"),
                                   "occlusion_hits": hits})

    # Sound audit objective findings
    sound_issues: list[str] = []
    if sound_audit:
        if sound_audit.get("rapid_consecutive_ducking_pairs"):
            sound_issues.append(f"rapid_consecutive_ducking:{len(sound_audit['rapid_consecutive_ducking_pairs'])}")
        if sound_audit.get("foreground_inversion_windows"):
            sound_issues.append(f"foreground_inversion:{len(sound_audit['foreground_inversion_windows'])}")
        for cname, cdata in (sound_audit.get("conditions") or {}).items():
            if cdata.get("phase_cancel_risk"):
                sound_issues.append(f"phase_cancel_risk:{cname}")

    # Action contact vs cut sync
    in_shot_rate = (action_sync_report or {}).get("in_shot_contact_sync", {}).get("hit_rate")
    cut_rate = (action_sync_report or {}).get("cut_on_beat_sync", {}).get("hit_rate")

    # Dynamic ASL contrast (max vs min shot duration spread)
    dur_spread_s = round(max(clip_durs_s) - min(clip_durs_s), 3) if len(clip_durs_s) >= 2 else 0.0
    uniform_pacing_flag = bool(len(clip_durs_s) >= 4 and dur_spread_s < 0.35)

    # Build objective check payloads per required item
    machine_map: dict[str, dict[str, Any]] = {
        "opening_hook_appeal": {
            "status": "flag_review" if (not clips or opening_dur > 6.5 or opening_dur < 0.25) else "objective_ok_needs_watch",
            "metrics": {"first_clip_duration_s": round(opening_dur, 3), "clip_count": len(clips)},
            "note": "Machine checks opening duration bounds only; actual hook appeal requires watching first 3 seconds.",
        },
        "beat_sync_accuracy_and_impact": {
            "status": "objective_ok_needs_watch" if action_sync_report else "no_sync_data_supplied",
            "metrics": {"cut_on_beat_hit_rate": cut_rate, "in_shot_contact_hit_rate": in_shot_rate},
            "note": "Alignment proximity alone never proves perceptual impact; audition at real speed.",
        },
        "action_contact_on_music_accent": {
            "status": (
                "flag_review" if (in_shot_rate is not None and in_shot_rate < 0.5)
                else ("objective_ok_needs_watch" if in_shot_rate is not None else "no_action_contact_data")
            ),
            "metrics": {"in_shot_contact_hit_rate": in_shot_rate},
            "note": "Verify contact frame lands on intended musical accent (or deliberate anticipation/delay).",
        },
        "shot_transition_naturalness": {
            "status": "flag_review" if any(c.get("review_keep") for c in clips) else "objective_ok_needs_watch",
            "metrics": {"review_keep_flags": sum(len(c.get("review_keep") or []) for c in clips)},
            "note": "Check gaze/entry-exit flow muted across every cut.",
        },
        "speed_curve_smoothness": {
            "status": "flag_review" if cad_issues else ("objective_ok_needs_watch" if cadence_reports else "no_ramp_cadence_data"),
            "metrics": {"cadence_flag_count": len(cad_issues)},
            "note": "Verify 24fps original drawings show no stutter or lost 1-frame accents.",
        },
        "meaningless_gimmick_or_repeated_transitions": {
            "status": "flag_review" if (consec_repeats or gimmick_ratio > 0.65) else "objective_ok",
            "metrics": {
                "consecutive_repeated_gimmick_transitions": consec_repeats,
                "non_hard_cut_ratio": gimmick_ratio,
            },
            "note": "Consecutive identical flashy transitions or >65% non-hard-cut ratio flagged for pruning.",
        },
        "subtitle_design_and_reading_stability": {
            "status": "flag_review" if sub_issues else ("objective_ok_needs_watch" if readability_report else "no_subtitle_report"),
            "metrics": {"flagged_cues": sub_issues},
            "note": "Verify native + 360w readability, reading-time adequacy, and zero intra-cue color/pixel jitter.",
        },
        "no_occlusion_of_eyes_expression_key_action": {
            "status": "flag_review" if occ_issues else (
                "manual_subject_annotations_missing" if (layout_report or {}).get("subject_annotations_source") == "none_manual_required"
                else "objective_ok_needs_watch" if layout_report else "no_layout_occlusion_report"),
            "metrics": {
                "occlusion_collision_count": len(occ_issues),
                "occlusion_collisions": occ_issues,
            },
            "note": "Machine checks supplied bounding boxes only; inspect eyes, mouth & hands on rendered frames.",
        },
        "emotion_progression_and_dynamic_contrast": {
            "status": "flag_review" if uniform_pacing_flag else "objective_ok_needs_watch",
            "metrics": {"clip_duration_spread_s": dur_spread_s, "clip_count": len(clips)},
            "note": "Flat shot durations suggest missing breathing contrast; confirm emotional arc by watching.",
        },
        "sound_overducking_conflict_inversion": {
            "status": "flag_review" if sound_issues else ("objective_ok_needs_audition" if sound_audit else "no_sound_audit"),
            "metrics": {"sound_flags": sound_issues, "pairs": (sound_audit or {}).get("rapid_consecutive_ducking_pairs", [])},
            "note": "Audition stereo, mono fold-down, and 300Hz-4kHz phone band before sign-off.",
        },
        "ending_memorability": {
            "status": "flag_review" if (clips and ending_dur < 0.75) else "objective_ok_needs_watch",
            "metrics": {"last_clip_duration_s": round(ending_dur, 3)},
            "note": "Machine checks ending tail duration only; memorability & motif closure require director watching.",
        },
    }

    checks: list[dict[str, Any]] = []
    machine_flagged_ids: list[str] = []
    director_flagged_ids: list[str] = []
    pending_director_ids: list[str] = []

    for cid, label_zh in AESTHETIC_REVIEW_CHECK_IDS:
        m_chk = machine_map[cid]
        if m_chk["status"] == "flag_review":
            machine_flagged_ids.append(cid)

        d_note = notes.get(cid)
        if d_note is not None:
            d_status = str(d_note.get("status", "reviewed"))
            if d_status in ("needs_revision", "fail", "issue"):
                director_flagged_ids.append(cid)
            d_block = {
                "status": d_status,
                "observation": str(d_note.get("observation", "")),
                "evidence_timecodes": d_note.get("evidence_timecodes") or [],
                "machine_cannot_certify": True,
            }
        else:
            pending_director_ids.append(cid)
            d_block = {
                "status": "requires_director_visual_audition",
                "observation": "Pending Codex/human frame watching and real-speed audio audition.",
                "evidence_timecodes": [],
                "machine_cannot_certify": True,
            }

        checks.append({
            "id": cid,
            "question_zh": label_zh,
            "machine_objective_check": m_chk,
            "director_aesthetic_judgment": d_block,
        })

    return {
        "timeline_sha256": _digest(timeline),
        "layout_options": copy.deepcopy((layout_report or {}).get("cues", [])),
        "schema": "aesthetic_self_review.v1",
        "version": ENGINE_VERSION,
        "single_aesthetic_score": None,
        "single_aesthetic_score_forbidden": True,
        "python_can_replace_director_judgment": False,
        "check_count": len(checks),
        "checks": checks,
        "summary": {
            "machine_flagged_ids": machine_flagged_ids,
            "director_flagged_ids": director_flagged_ids,
            "pending_director_audition_ids": pending_director_ids,
            "actionable_revision_targets": sorted(set(machine_flagged_ids) | set(director_flagged_ids)),
        },
        "director_plan_linked": bool(director_plan is not None),
        "responsibility_boundary": RESPONSIBILITY_BOUNDARY,
    }


# ---------- G.5 Proactive Secondary Revision (Reversible & Artistic-Intent Guarded) ----------

def plan_and_apply_secondary_revision(
    timeline: dict[str, Any],
    review_report: dict[str, Any],
    *,
    sound_events: list[dict[str, Any]] | None = None,
    subtitle_cues: list[dict[str, Any]] | None = None,
    execution_authority: str = "confirm_before_edit",
    protected_clip_indices: set[int] | list[int] | None = None,
) -> dict[str, Any]:
    """Generate and (when authorized) apply surgical secondary revisions with full before/after diffs
    across picture, sound, and timeline while preserving original state, rationale, rollback & artistic intent.
    """
    orig_state = {
        "timeline": copy.deepcopy(timeline),
        "sound_events": copy.deepcopy(sound_events or []),
        "subtitle_cues": copy.deepcopy(subtitle_cues or []),
    }
    rev_state = copy.deepcopy(orig_state)
    protected = set(int(i) for i in (protected_clip_indices or []))
    for idx, c in enumerate(rev_state["timeline"].get("clips") or []):
        if _protected(c) or _protected(c.get("transition_in") or {}):
            protected.add(idx)

    if execution_authority not in ("confirm_before_edit", "autonomous_authorized"):
        raise ValueError("Unknown authority")
    if review_report.get("timeline_sha256") != _digest(timeline):
        raise ValueError("Missing or stale review. Review the current timeline first.")
    checks_by_id = {c["id"]: c for c in review_report.get("checks", [])}
    picture_diffs: list[dict[str, Any]] = []
    sound_diffs: list[dict[str, Any]] = []
    timeline_diffs: list[dict[str, Any]] = []
    skipped_artistic_guards: list[dict[str, Any]] = []
    rationales: list[str] = []

    # 1. Prune consecutive repeated gimmick transitions unless clip is artistically protected
    g_chk = checks_by_id.get("meaningless_gimmick_or_repeated_transitions", {})
    repeats = (g_chk.get("machine_objective_check") or {}).get("metrics", {}).get("consecutive_repeated_gimmick_transitions") or []
    clips = rev_state["timeline"].get("clips") or []
    for rep in repeats:
        cidx = int(rep["clip_index"])
        if not (0 <= cidx < len(clips)):
            continue
        if cidx in protected or cidx - 1 in protected or _protected(timeline):
            skipped_artistic_guards.append({
                "clip_index": cidx,
                "issue": "repeated_gimmick_transition",
                "reason": "Skipped auto-pruning to preserve locked/artistic_expression_protected intent.",
            })
            continue
        old_tr = copy.deepcopy(clips[cidx].get("transition_in") or clips[cidx].get("render_transition") or {})
        new_tr = {"type": "hard_cut", "frames": 0, "direction": "none"}
        clips[cidx]["transition_in"] = new_tr
        if "render_transition" in clips[cidx]:
            clips[cidx]["render_transition"] = copy.deepcopy(new_tr)
        timeline_diffs.append({
            "clip_index": cidx,
            "field": "transition_in",
            "before": old_tr,
            "after": new_tr,
        })
        picture_diffs.append({
            "clip_index": cidx,
            "change": f"Replaced consecutive repeated '{old_tr.get('type')}' with clean 'hard_cut' to remove transition fatigue.",
        })
        rationales.append(f"Clip {cidx}: pruned repeated gimmick transition '{old_tr.get('type')}'.")

    # 2. Ease rapid consecutive ducking pairs in sound_events (without hardcoding fixed dB!)
    s_chk = checks_by_id.get("sound_overducking_conflict_inversion", {})
    s_flags = (s_chk.get("machine_objective_check") or {}).get("metrics", {}).get("sound_flags") or []
    if any("rapid_consecutive_ducking" in str(f) for f in s_flags) and len(rev_state["sound_events"]) >= 2:
        evs = rev_state["sound_events"]
        sr = int(timeline.get("audio_sample_rate") or 48000)
        for i in range(len(evs) - 1):
            e0, e1 = evs[i], evs[i + 1]
            if not any(entry.get("pair") == [i, i + 1] for entry in
                       s_chk["machine_objective_check"]["metrics"].get("pairs", [])):
                continue
            if any(e.get("role", "ducking_envelope") != "ducking_envelope" for e in (e0, e1)):
                continue
            # Bridging different depths or overlapping ramps changes the intended envelope.
            if e0.get("duck_db") != e1.get("duck_db") or e1.get("fade_in_samples", 0):
                continue
            if "sample_in" in e0 and "sample_end_excl" in e0 and "sample_in" in e1:
                gap_s = (int(e1["sample_in"]) - int(e0["sample_end_excl"])) / float(sr)
                if 0.0 <= gap_s < 0.35:
                    if _protected(e0) or _protected(e1) or _protected(timeline):
                        skipped_artistic_guards.append({
                            "sound_event_pair": [i, i + 1],
                            "issue": "rapid_consecutive_ducking",
                            "reason": "Preserved deliberate pumping/artistic sound envelope.",
                        })
                        continue
                    old_e0 = copy.deepcopy(e0)
                    # Smoothly bridge the short gap by holding level cleanly rather than pumping up & down
                    e0["fade_out_samples"] = 0
                    e0["sample_end_excl"] = int(e1["sample_in"])
                    sound_diffs.append({
                        "event_index": i,
                        "change": "Bridged <0.35s gap between adjacent ducking windows to eliminate pumping artifact.",
                        "before": old_e0,
                        "after": copy.deepcopy(e0),
                    })
                    rationales.append(f"Sound events {i}->{i+1}: bridged {gap_s:.3f}s gap to stop rapid ducking pumping.")

    # 3. Subtitle readability/occlusion localized layout candidate shift (only on flagged non-protected cues)
    sub_chk = checks_by_id.get("subtitle_design_and_reading_stability", {})
    occ_chk = checks_by_id.get("no_occlusion_of_eyes_expression_key_action", {})
    flagged_cue_ids = {
        int(x["cue_index"])
        for x in ((sub_chk.get("machine_objective_check") or {}).get("metrics", {}).get("flagged_cues") or [])
        if x.get("cue_index") is not None
    }
    for item in (occ_chk.get("machine_objective_check") or {}).get("metrics", {}).get("occlusion_collisions", []):
        if item.get("cue_index") is not None:
            flagged_cue_ids.add(int(item["cue_index"]))

    flagged_ids = {str(x["cue_id"]) for x in
                   (sub_chk.get("machine_objective_check") or {}).get("metrics", {}).get("flagged_cues", [])
                   if x.get("cue_id") is not None}
    flagged_ids.update(str(x["cue_id"]) for x in
                       (occ_chk.get("machine_objective_check") or {}).get("metrics", {}).get("occlusion_collisions", [])
                       if x.get("cue_id") is not None)
    for slot, cue in enumerate(rev_state["subtitle_cues"]):
        cidx = cue.get("cue_index")
        by_id = cue.get("id", cue.get("cue_id"))
        if (cidx is not None and int(cidx) in flagged_cue_ids) or (by_id is not None and str(by_id) in flagged_ids):
            cidx = slot if cidx is None else cidx
            if _protected(cue) or _protected(timeline) or cue.get("layout") == "reposition_avoidance_candidate":
                skipped_artistic_guards.append({
                    "cue_index": int(cidx),
                    "issue": "subtitle_readability_or_occlusion",
                    "reason": "Preserved explicit director/artistic typography placement.",
                })
                continue
            old_lay = cue.get("layout", "default")
            # Full layout reports can produce a concrete, renderable choice.
            # Retain the legacy suggestion for minimal evidence-only reports.
            entries = review_report.get("layout_options") or []
            entry = next((e for e in entries if by_id is not None and str(e.get("cue_id")) == str(by_id)), None)
            if entry and len(entry.get("options", [])) >= 3:
                import subtitle_layout
                if (any(k in entry and cue.get(k) != entry[k] for k in ("start", "end"))
                        or cue.get("role") == "accent" or cue.get("occlude")):
                    skipped_artistic_guards.append({"cue_index": int(cidx), "reason":"stale_or_protected_layout"})
                    continue
                selected = "reposition_avoidance" if (entry["options"][0].get("metrics") or {}).get("avoid_hits") else "adjust_weight_outline"
                result = subtitle_layout.apply_layout_selection([cue], {"cues":[entry]}, {str(by_id):selected})
                if result["applied_count"]:
                    item = result["cues"][0]
                    rev_state["subtitle_cues"][slot] = item
                    picture_diffs.append(dict(cue_index=int(cidx), change=selected, before=old_lay, after=item.get("layout")))
                    rationales.append("Concrete edit. Use rehearse to verify rendered frames.")
                continue
            new_lay = "reposition_avoidance_candidate"
            cue["layout"] = new_lay
            cue["revision_note"] = "Layout candidate only. Verify position and legibility on rendered frames."
            picture_diffs.append({
                "cue_index": int(cidx),
                "change": f"Subtitle cue {cidx}: layout '{old_lay}' -> '{new_lay}' (intra-cue stable).",
            })
            rationales.append(f"Subtitle cue {cidx}: proposed safe-rail relocation for readability/occlusion fix.")

    applied = execution_authority == "autonomous_authorized" and bool(picture_diffs or sound_diffs or timeline_diffs)
    return {
        "schema": "secondary_revision_record.v1",
        "version": ENGINE_VERSION,
        "execution_authority": execution_authority,
        "applied_automatically": applied,
        "artistic_intent_preserved": True,
        "skipped_artistic_guards": skipped_artistic_guards,
        "comparison": {
            "picture_diffs": picture_diffs,
            "sound_diffs": sound_diffs,
            "timeline_diffs": timeline_diffs,
            "total_changes": len(picture_diffs) + len(sound_diffs) + len(timeline_diffs),
        },
        "revision_rationale": rationales,
        "original_version": orig_state,
        "rollback_sha256": _digest(orig_state),
        "scope": "edit_decisions_only_no_media_render",
        "revised_version": rev_state if applied else copy.deepcopy(orig_state),
        "proposed_version": rev_state,
        "rollback_available": True,
    }


def rollback_secondary_revision(revision_record: dict[str, Any]) -> dict[str, Any]:
    """Losslessly restore original timeline, sound events, and subtitle cues from a revision record."""
    if not revision_record.get("rollback_available") or "original_version" not in revision_record:
        raise ValueError("Revision record does not contain a valid rollback snapshot.")
    if revision_record.get("rollback_sha256") != _digest(revision_record["original_version"]):
        raise ValueError("Rollback snapshot changed")
    return {
        "rolled_back": True,
        "restored_state": copy.deepcopy(revision_record["original_version"]),
    }


# ---------- G.6 Candidate Knowledge Staging (Never Auto-Overwrites Active Skill) ----------

def _assert_not_active_skill_path(target: Path):
    dest = target.resolve()
    if dest.is_relative_to(default_skill_root().resolve()) or any(
            (folder / "SKILL.md").is_file() for folder in dest.parents):
        raise PermissionError("Use an isolated project folder outside the Skill")
    norm = str(dest).replace("\\", "/").lower()
    forbidden_markers = (
        "/.codex/skills/anime-mad-editor",
        "/.gemini/config/skills/anime-mad-editor",
        "/skills/anime-mad-editor/references/craft_knowledge_base.json",
        "/skills/anime-mad-editor/skill.md",
    )
    for m in forbidden_markers:
        if m in norm:
            raise PermissionError(
                f"Refusing to write candidate knowledge into active Skill path: {target}. "
                "New lessons must stage in an external candidate file first."
            )


def _atomic_text(path, text):
    _assert_not_active_skill_path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def stage_candidate_lesson(
    candidate_store_path: Path | str,
    lesson: dict[str, Any],
) -> dict[str, Any]:
    """Append a new project experience entry into an isolated candidate knowledge file.

    Strictly forbids overwriting active Skill files; entry starts as 'candidate_unverified'.
    """
    store_p = Path(candidate_store_path)
    _assert_not_active_skill_path(store_p)

    required = ("id", "technique_name", "observed_evidence", "source_project_or_ref")
    missing = [k for k in required if not lesson.get(k)]
    if missing:
        raise ValueError(f"Candidate lesson missing required fields: {missing}")

    if store_p.is_file():
        data = json.loads(store_p.read_text(encoding="utf-8"))
    else:
        data = {
            "schema": "candidate_knowledge_store.v1",
            "auto_overwrite_active_skill_forbidden": True,
            "candidates": [],
        }

    if data.get("schema") != "candidate_knowledge_store.v1" or not isinstance(data.get("candidates"), list):
        raise ValueError("Not a candidate knowledge store")
    if data.get("store_role") == "read_only_seed_archive":
        raise PermissionError("Read-only candidate seed. Stage the lesson in a new project store.")
    if any(row.get("id") == lesson["id"] for row in data["candidates"]):
        raise ValueError("Duplicate candidate id")
    entry = copy.deepcopy(lesson)
    entry["status"] = "candidate_unverified"
    entry["auto_overwrite_active_skill_forbidden"] = True
    entry["verification_required_before_promotion"] = True
    data["candidates"].append(entry)
    store_p.parent.mkdir(parents=True, exist_ok=True)
    _atomic_text(store_p, json.dumps(data, indent=2, ensure_ascii=False))
    return {
        "staged": True,
        "status": "candidate_unverified",
        "active_skill_modified": False,
        "candidate_count": len(data["candidates"]),
        "store_path": str(store_p),
    }


def export_verified_promotion_proposal(
    candidate_store_path: Path | str,
    candidate_id: str,
    proposal_out_path: Path | str,
    *,
    verified_by: str,
    verification_evidence: str,
) -> dict[str, Any]:
    """Export a reviewable promotion proposal ONLY when explicit verification evidence is provided.

    Never mutates active Skill files; human/independent reviewer decides whether to merge.
    """
    store_p = Path(candidate_store_path)
    out_p = Path(proposal_out_path)
    _assert_not_active_skill_path(out_p)
    if not verified_by.strip() or not verification_evidence.strip():
        raise ValueError("Promotion proposal requires non-empty verified_by and verification_evidence.")

    data = json.loads(store_p.read_text(encoding="utf-8"))
    if store_p.resolve() == out_p.resolve() or data.get("schema") != "candidate_knowledge_store.v1":
        raise ValueError("Promotion requires an isolated source store and distinct output")
    target = next((c for c in data.get("candidates", []) if c.get("id") == candidate_id), None)
    if target is None:
        raise KeyError(f"Candidate lesson not found: {candidate_id}")

    proposal = {
        "schema": "knowledge_promotion_proposal.v1",
        "candidate_id": candidate_id,
        "status": "verified_proposal_pending_human_merge",
        "active_skill_modified": False,
        "auto_overwrite_active_skill_forbidden": True,
        "verified_by": verified_by,
        "verification_evidence": verification_evidence,
        "proposed_entry": target,
    }
    out_p.parent.mkdir(parents=True, exist_ok=True)
    _atomic_text(out_p, json.dumps(proposal, indent=2, ensure_ascii=False))
    return proposal


# ---------- CLI Entrypoint ----------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="director_craft.py",
        description="Anime MAD Editor v1.8.5 — Mandatory Knowledge Recall, Technique Selection, Director Plan, 11-Item Aesthetic Self-Review & Candidate Staging.",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_read = sub.add_parser("read-craft", help="Read the complete methods overview or selected cards.")
    p_read.add_argument("--index", action="store_true",
                        help="List core numbers, stable IDs, names, and handbook links.")
    p_read.add_argument("--ids", nargs="+", default=[])
    p_read.add_argument("--dims", type=int, choices=range(1, 31), nargs="+", metavar="N",
                        help="Only the requested deep fields (1..30), as JSON. Requires --ids.")
    p_kb = sub.add_parser("check-kb", help="Verify all local reading declarations and page notes in --brief.")
    p_kb.add_argument("--brief", type=Path)
    p_kb.add_argument("--skill-root", type=Path, default=None)
    p_kb.add_argument("--loaded", nargs="*", default=[])

    p_rec = sub.add_parser("recommend", help="Recommend multi-technique combinations for a project brief JSON.")
    p_rec.add_argument("--brief", type=Path, required=True)
    p_rec.add_argument("--kb", type=Path, default=None)
    p_rec.add_argument("--out", type=Path, default=None)

    p_plan = sub.add_parser("plan", help="Generate 9-section Director Plan (JSON + optional Markdown).")
    p_plan.add_argument("--brief", type=Path, required=True)
    p_plan.add_argument("--loaded", nargs="*", default=[])
    p_plan.add_argument("--authority", choices=("autonomous_authorized", "confirm_before_edit"), default="confirm_before_edit")
    p_plan.add_argument("--out", type=Path, required=True)
    p_plan.add_argument("--out-md", type=Path, default=None)

    p_rev = sub.add_parser("review", help="Run 11-item post-rough-cut aesthetic self-review (no single aesthetic score).")
    p_rev.add_argument("--timeline", type=Path, required=True)
    p_rev.add_argument("--readability", type=Path, default=None)
    p_rev.add_argument("--layout", type=Path, default=None)
    p_rev.add_argument("--sound-audit", type=Path, default=None)
    p_rev.add_argument("--action-sync", type=Path, default=None)
    p_rev.add_argument("--director-notes", type=Path, default=None)
    p_rev.add_argument("--out", type=Path, default=None)

    p_fix = sub.add_parser("revise", help="Plan and apply (when authorized) reversible secondary revision with diffs.")
    p_fix.add_argument("--timeline", type=Path, required=True)
    p_fix.add_argument("--review", type=Path, required=True)
    p_fix.add_argument("--sound-events", type=Path, default=None)
    p_fix.add_argument("--subtitles", type=Path, default=None)
    p_fix.add_argument("--authority", choices=("autonomous_authorized", "confirm_before_edit"), default="confirm_before_edit")
    p_fix.add_argument("--out", type=Path, required=True)

    p_q = sub.add_parser("query-refs", help="Query verified reference work timecodes without re-watching all films.")
    p_q.add_argument("--query", default=None)
    p_q.add_argument("--work-id", default=None)
    p_q.add_argument("--kb", type=Path, default=None)

    p_st = sub.add_parser("stage-lesson", help="Stage a new project experience into an isolated candidate file.")
    p_st.add_argument("--store", type=Path, required=True)
    p_st.add_argument("--lesson", type=Path, required=True)

    bind = sub.add_parser("bind-drums", help="Bind selected output-frame drum hits on a copy")
    bind.add_argument("--timeline", required=True, type=Path)
    bind.add_argument("--frames", type=int, nargs="+", required=True)
    bind.add_argument("--out", required=True, type=Path)
    session = sub.add_parser("rehearse", help="Render a local window with reversible cut and lyric variants")
    for field in ("timeline","video","audio","music-analysis","decisions","out"):
        session.add_argument("--"+field, required=True, type=Path)
    session.add_argument("--lyrics", type=Path)
    session.add_argument("--stem", action="append", default=[], metavar="ID=FILE",
                         help="Allow this local dialogue, ambience or FX track for the rehearsal")
    session.add_argument("--source-audio",choices=("off","mix","center"),default="off")
    session.add_argument("--bounded-memory",action="store_true")
    session.add_argument("--width", type=int, default=1280)
    session.add_argument("--height", type=int, default=720)
    session.add_argument("--authority", choices=("confirm_before_edit","autonomous_authorized"), default="confirm_before_edit")
    restore = sub.add_parser("restore",help="Recover the original edit into a new folder")
    restore.add_argument("--record",type=Path,required=True)
    restore.add_argument("--out",type=Path,required=True)
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    a = ap.parse_args(argv)

    for output in (getattr(a, "out", None), getattr(a, "out_md", None)):
        if output:
            _assert_not_active_skill_path(output)
    if a.cmd in ("rehearse","restore"):
        import director_session
        return director_session.rehearse(a) if a.cmd == "rehearse" else director_session.restore(a.record,a.out)
    if a.cmd == "read-craft":
        if a.index:
            if a.ids or a.dims:
                ap.error("Use --index alone. For selected fields use --ids ID --dims 07 15 25.")
            for n, row in enumerate(load_techniques()["techniques"], 1):
                print(f"本库 {n:02d} | {row['id']} | {row['technique_name']} | {row['guide_ref']}")
            return 0
        for key in a.ids:
            number = re.fullmatch(r"#?([0-9]{1,3})", key)
            if number:
                n = int(number[1])
                entries = load_techniques()["techniques"]
                if 1 <= n <= len(entries):
                    row = entries[n-1]
                    ap.error(f"本库第 {n} 项为「{row['technique_name']}」，请用 read-craft --ids {row['id']}。"
                             f"外部动效 MP-{n:03d} 属于另一套编号。")
                ap.error("本库用 read-craft --index 查英文 ID。外部示范请用 motion_prompt.py。")
            if re.fullmatch(r"(?i)mp[- ]?[0-9]+|[a-z0-9]+:[0-9]+", key):
                ap.error(f"外部动效请用 python scripts/motion_prompt.py {key}。本库手法请查 read-craft --index。")
        if a.dims:
            try:
                selected = read_dimensions(default_skill_root(), a.ids, a.dims)
            except (OSError, ValueError, KeyError) as error:
                ap.error(str(error))
            print(json.dumps(selected, ensure_ascii=False, indent=2))
            return 0
        try:
            print(read_craft(load_techniques(), a.ids))
        except ValueError as error:
            ap.error(f"{error}. See read-craft --index.")
        if a.ids:
            index = default_skill_root() / "references" / "kb_deep" / "motion_prompt.json"
            if index.is_file():
                entries = json.loads(index.read_text("utf-8-sig"))["entries"]
                for key in dict.fromkeys(a.ids):
                    related = ["#" + e["id"] + " " + e["zh"] for e in entries if key in e.get("craft", ())]
                    if related:
                        print(f"Motion Prompt 动效参考 {key}  " + " / ".join(related))
                        print(f"适用条件和退路  python scripts/motion_prompt.py --craft {key} --full")
        return 0
    if a.cmd == "check-kb":
        brief = json.loads(a.brief.read_text("utf-8-sig")) if a.brief else {}
        res = verify_mandatory_knowledge_recall(
            a.skill_root, loaded_docs=a.loaded or brief.get("read_docs"),
            project_needs=brief.get("project_needs"), production=bool(a.brief),
            interview_notes=brief.get("interview_notes"))
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["ready_for_full_mad_production"] else 1

    if a.cmd == "bind-drums":
        if a.timeline.resolve() == a.out.resolve():
            raise ValueError("Use a separate output file")
        rec = bind_drum_hard_cuts(json.loads(a.timeline.read_text("utf-8")), a.frames)
        _atomic_text(a.out, json.dumps(rec, ensure_ascii=False, indent=2))
        return int(bool(rec["unaligned_frames"] or rec["protected_conflicts"]))
    if a.cmd == "recommend":
        brief = json.loads(a.brief.read_text("utf-8-sig"))
        kb = load_techniques(a.kb)
        res = recommend_techniques(
            kb, brief.get("music_profile") or {}, visual_profile_with_request(brief),
            project_constraints=brief.get("constraints"),
        )
        txt = json.dumps(res, indent=2, ensure_ascii=False)
        if a.out:
            a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(txt, encoding="utf-8")
        print(txt)
        return 0

    if a.cmd == "plan":
        brief = json.loads(a.brief.read_text("utf-8-sig"))
        res = build_director_plan(brief, loaded_docs=a.loaded, execution_authority=a.authority,
                                  production=True)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
        if a.out_md:
            a.out_md.parent.mkdir(parents=True, exist_ok=True)
            a.out_md.write_text(format_director_plan_markdown(res), encoding="utf-8")
        print(json.dumps({"ok": True, "draft_only": res["draft_only"], "out": str(a.out), "sections": len(res["sections"])}, ensure_ascii=False))
        return 0

    if a.cmd == "review":
        tl = json.loads(a.timeline.read_text("utf-8"))
        rd = json.loads(a.readability.read_text("utf-8")) if a.readability else None
        ly = json.loads(a.layout.read_text("utf-8")) if a.layout else None
        sa = json.loads(a.sound_audit.read_text("utf-8")) if a.sound_audit else None
        asyn = json.loads(a.action_sync.read_text("utf-8")) if a.action_sync else None
        dn = json.loads(a.director_notes.read_text("utf-8")) if a.director_notes else None
        res = run_aesthetic_self_review(
            tl, readability_report=rd, layout_report=ly, sound_audit=sa, action_sync_report=asyn, director_notes=dn
        )
        txt = json.dumps(res, indent=2, ensure_ascii=False)
        if a.out:
            a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(txt, encoding="utf-8")
        print(txt)
        return 0

    if a.cmd == "revise":
        tl = json.loads(a.timeline.read_text("utf-8"))
        rv = json.loads(a.review.read_text("utf-8"))
        se = json.loads(a.sound_events.read_text("utf-8")) if a.sound_events else None
        sc = json.loads(a.subtitles.read_text("utf-8")) if a.subtitles else None
        if isinstance(sc, dict):
            sc = sc["cues"]
        res = plan_and_apply_secondary_revision(
            tl, rv, sound_events=se, subtitle_cues=sc, execution_authority=a.authority
        )
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({
            "ok": True,
            "applied_automatically": res["applied_automatically"],
            "total_changes": res["comparison"]["total_changes"],
            "skipped_artistic_guards": len(res["skipped_artistic_guards"]),
            "out": str(a.out),
        }, ensure_ascii=False))
        return 0

    if a.cmd == "query-refs":
        kb = load_knowledge_base(a.kb)
        res = query_reference_timecodes(kb, query=a.query, work_id=a.work_id)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if a.cmd == "stage-lesson":
        les = json.loads(a.lesson.read_text("utf-8"))
        res = stage_candidate_lesson(a.store, les)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
