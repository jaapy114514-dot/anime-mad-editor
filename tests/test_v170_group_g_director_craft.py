"""Group G tests (v1.7.0-dev.1): Mandatory 6-doc craft recall, structured knowledge base,
multi-technique recommendation & taboo guards, 9-section Director Plan, 11-item no-single-score
aesthetic self-review, reversible artistic-intent-guarded secondary revision, and isolated
candidate knowledge staging.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = REPO_ROOT / "skills" / "anime-mad-editor"
SCRIPTS_DIR = SKILL_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import director_craft as dc  # noqa: E402


class TestGroupGDirectorCraft(unittest.TestCase):
    def test_g1_mandatory_six_docs_recall_and_skill_md_enforcement(self):
        # Missing docs must be reported explicitly
        partial = dc.verify_mandatory_knowledge_recall(
            SKILL_ROOT,
            loaded_docs=["references/editing.md", "references/sources.md"],
            project_needs={"source_subtitles": True, "quality_or_hdr": True, "director_workflow": True},
        )
        self.assertTrue(partial["all_present_on_disk"])
        self.assertFalse(partial["all_mandatory_loaded"])
        self.assertFalse(partial["ready_for_full_mad_production"])
        self.assertEqual(len(partial["missing_loaded"]), len(dc.MANDATORY_CORE_DOCS) - 2)
        self.assertIn("references/subtitles.md", partial["recommended_supplemental_docs"])
        self.assertIn("references/quality.md", partial["recommended_supplemental_docs"])
        self.assertIn("references/director_workflow.md", partial["recommended_supplemental_docs"])

        # Complete load passes when core docs and all interview page notes are recorded
        full_notes = {k: f"Reviewed {k} page in unit test." for k in dc.INTERVIEW_PAGES}
        full = dc.verify_mandatory_knowledge_recall(
            SKILL_ROOT,
            loaded_docs=list(dc.MANDATORY_CORE_DOCS),
            interview_notes=full_notes,
        )
        self.assertTrue(full["all_present_on_disk"])
        self.assertTrue(full["all_mandatory_loaded"])
        self.assertEqual(full["missing_interview_pages"], [])
        self.assertTrue(full["structured_kb_present"])
        self.assertTrue(full["ready_for_full_mad_production"])
        self.assertFalse(full["responsibility_boundary"]["python_can_replace_director_judgment"])

        # SKILL.md delegates the full core doc list to read_all.py & MANDATORY_CORE_DOCS
        skill_txt = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("scripts/read_all.py", skill_txt)
        self.assertIn("MANDATORY_CORE_DOCS", skill_txt)
        self.assertIn("references/director_workflow.md", skill_txt)
        self.assertIn("scripts/director_craft.py", skill_txt)

    def test_g2_knowledge_base_schema_multi_technique_recommendation_and_taboos(self):
        kb = dc.load_knowledge_base(SKILL_ROOT / "references" / "craft_knowledge_base.json")
        self.assertGreaterEqual(len(kb["techniques"]), 12)
        for entry in kb["techniques"]:
            for field in dc.REQUIRED_KB_ENTRY_FIELDS:
                self.assertIn(field, entry)
            self.assertTrue(entry["reference_works_with_timecodes"])

        rec = dc.recommend_techniques(
            kb,
            music_profile={"genre": "ballad pop", "mood": ["nostalgic", "melancholic", "lyrical"]},
            visual_profile={"scenes": ["narrative", "bright_grass_or_sky", "pre_chorus", "ending"], "camera": ["wide_establishing", "matched_framing_callback"]},
            project_constraints={
                "functional_subtitles_required": True,
                "no_manual_roto_budget": True,
                "has_clean_source_audio": False,
            },
        )
        self.assertTrue(rec["template_blind_apply_forbidden"])
        self.assertTrue(rec["requires_director_scene_verification"])
        self.assertGreaterEqual(len(rec["recommended_techniques"]), 4)
        self.assertGreaterEqual(len(rec["recommended_combinations"]), 1)
        self.assertGreaterEqual(len(rec["recommended_combinations"][0]["categories_covered"]), 2)

        # Verify do_not_automate & functional-subtitle conflict entries were routed to cautioned_or_blocked
        blocked_ids = {c["id"] for c in rec["cautioned_or_blocked"]}
        self.assertIn("artistic_foreground_text_occlusion", blocked_ids)
        self.assertIn("multi_source_roto_compositing", blocked_ids)

        # Verify default safe policy flags all OFF
        for k, v in rec["default_safe_policy"].items():
            self.assertFalse(v, f"Default safe policy flag must stay OFF: {k}")

    def test_g2_reference_timecode_targeted_query_without_rescanning_all(self):
        kb = dc.load_knowledge_base(SKILL_ROOT / "references" / "craft_knowledge_base.json")
        q_b07 = dc.query_reference_timecodes(kb, work_id="B07")
        self.assertGreaterEqual(q_b07["hit_count"], 3)
        joined = json.dumps(q_b07["hits"], ensure_ascii=False)
        self.assertIn("03:18.5", joined)
        self.assertIn("04:19.5", joined)
        self.assertIn("05:20.6", joined)
        self.assertEqual(
            q_b07["hits"][0]["reinspection_policy"],
            "reopen_targeted_window_only_when_authorized_never_rescan_all_films",
        )

        q_a06 = dc.query_reference_timecodes(kb, work_id="A06")
        self.assertGreaterEqual(q_a06["hit_count"], 1)
        self.assertIn("02:05.3", json.dumps(q_a06["hits"], ensure_ascii=False))

    def test_g3_director_plan_nine_sections_and_execution_authority(self):
        brief = {
            "project_title": "Summer Farewell Demo",
            "theme": "Quiet summer memory evolving into warm acceptance",
            "music_profile": {"genre": "lyrical ballad", "mood": ["summer", "nostalgic", "bittersweet"]},
            "visual_profile": {"scenes": ["narrative", "memory", "ending"]},
            "constraints": {"functional_subtitles_required": True, "no_manual_roto_budget": True},
            "motifs": ["train_platform", "sunset_sky"],
            "emotion_choice": 1,
            "emotion_intent": "Gradual build toward warm acceptance without forced shock.",
            "directions": ["A", "D"],
            "interview_notes": {k: f"Reviewed {k} page in unit test." for k in dc.INTERVIEW_PAGES},
        }
        plan_auto = dc.build_director_plan(
            brief,
            skill_root=SKILL_ROOT,
            loaded_docs=list(dc.MANDATORY_CORE_DOCS),
            execution_authority="autonomous_authorized",
        )
        self.assertTrue(plan_auto["proceed_directly_within_authorization"])
        self.assertFalse(plan_auto["requires_repeated_confirmation"])
        self.assertEqual(set(plan_auto["sections"].keys()), set(dc.REQUIRED_DIRECTOR_PLAN_SECTIONS))
        self.assertEqual(len(plan_auto["sections"]), 9)
        self.assertFalse(plan_auto["responsibility_boundary"]["python_can_replace_director_judgment"])
        self.assertEqual(plan_auto["default_safe_policy"], dc.DEFAULT_SAFE_POLICY)

        md = dc.format_director_plan_markdown(plan_auto)
        self.assertIn("# 导演方案：Summer Farewell Demo", md)
        self.assertIn("主动留白的位置及理由", md)

        plan_confirm = dc.build_director_plan(
            brief,
            skill_root=SKILL_ROOT,
            loaded_docs=list(dc.MANDATORY_CORE_DOCS),
            execution_authority="confirm_before_edit",
        )
        self.assertFalse(plan_confirm["proceed_directly_within_authorization"])
        self.assertTrue(plan_confirm["requires_repeated_confirmation"])

    def test_g4_aesthetic_self_review_eleven_checks_no_single_score_and_boundary(self):
        timeline = {
            "fps": 24,
            "audio_sample_rate": 48000,
            "clips": [
                {"frames": 24, "transition_in": {"type": "hard_cut", "frames": 0}},
                {"frames": 24, "transition_in": {"type": "whip_pan", "frames": 6}},
                {"frames": 24, "transition_in": {"type": "whip_pan", "frames": 6}},
                {"frames": 24, "transition_in": {"type": "whip_pan", "frames": 6}, "artistic_expression_protected": True},
                {"frames": 12, "transition_in": {"type": "hard_cut", "frames": 0}},
            ],
        }
        readability = {"cues": [{"cue_index": 0, "text": "Bright white text", "native_status": "fail", "mobile_360w_status": "fail"}]}
        layout = {"cues": [{"cue_index": 1, "eyes_mouth_hands_collision": True}]}
        sound_audit = {
            "rapid_consecutive_ducking_pairs": [{"pair": [0, 1], "gap_s": 0.12}],
            "foreground_inversion_windows": [],
            "conditions": {"mono_folddown": {"phase_cancel_risk": False}},
        }
        action_sync = {"cut_on_beat_sync": {"hit_rate": 0.8}, "in_shot_contact_sync": {"hit_rate": 0.35}}
        director_notes = {
            "opening_hook_appeal": {
                "status": "reviewed_ok",
                "observation": "Opening gaze holds clear focal attention.",
                "evidence_timecodes": ["00:00.0-00:01.0"],
            }
        }

        rev = dc.run_aesthetic_self_review(
            timeline,
            readability_report=readability,
            layout_report=layout,
            sound_audit=sound_audit,
            action_sync_report=action_sync,
            director_notes=director_notes,
        )
        self.assertEqual(rev["check_count"], 11)
        self.assertIsNone(rev["single_aesthetic_score"])
        self.assertTrue(rev["single_aesthetic_score_forbidden"])
        self.assertFalse(rev["python_can_replace_director_judgment"])

        flagged = set(rev["summary"]["machine_flagged_ids"])
        self.assertIn("meaningless_gimmick_or_repeated_transitions", flagged)
        self.assertIn("subtitle_design_and_reading_stability", flagged)
        self.assertIn("no_occlusion_of_eyes_expression_key_action", flagged)
        self.assertIn("sound_overducking_conflict_inversion", flagged)
        self.assertIn("action_contact_on_music_accent", flagged)
        self.assertIn("ending_memorability", flagged)

        # Director aesthetic checks without manual notes MUST stay pending visual audition
        pending = set(rev["summary"]["pending_director_audition_ids"])
        self.assertNotIn("opening_hook_appeal", pending)
        self.assertIn("ending_memorability", pending)
        self.assertIn("emotion_progression_and_dynamic_contrast", pending)

    def test_g5_proactive_secondary_revision_artistic_guard_and_lossless_rollback(self):
        timeline = {
            "fps": 24,
            "audio_sample_rate": 48000,
            "clips": [
                {"frames": 36, "transition_in": {"type": "hard_cut", "frames": 0}},
                {"frames": 24, "transition_in": {"type": "whip_pan", "frames": 6}},
                {"frames": 24, "transition_in": {"type": "whip_pan", "frames": 6}},
                {"frames": 24, "transition_in": {"type": "whip_pan", "frames": 6}, "artistic_expression_protected": True},
            ],
        }
        sound_events = [
            {"sample_in": 48000, "sample_end_excl": 72000, "fade_out_samples": 1200},
            {"sample_in": 78000, "sample_end_excl": 100000, "fade_out_samples": 1200},
        ]
        subtitle_cues = [
            {"cue_index": 0, "text": "Line A", "layout": "right_tategaki"},
            {"cue_index": 1, "text": "Line B collides eyes", "layout": "bottom_cinema"},
            {"cue_index": 2, "text": "Protected title", "layout": "center_art", "artistic_expression_protected": True},
        ]
        review = dc.run_aesthetic_self_review(
            timeline,
            readability_report={"cues": [
                {"cue_index": 0, "text": "Line A", "native_status": "fail", "mobile_360w_status": "fail"},
                {"cue_index": 2, "text": "Protected title", "native_status": "review", "mobile_360w_status": "review"},
            ]},
            layout_report={"cues": [{"cue_index": 1, "eyes_mouth_hands_collision": True}]},
            sound_audit={"rapid_consecutive_ducking_pairs": [{"pair": [0, 1]}]},
        )

        # Authorized autonomous secondary revision
        rev_rec = dc.plan_and_apply_secondary_revision(
            timeline,
            review,
            sound_events=sound_events,
            subtitle_cues=subtitle_cues,
            execution_authority="autonomous_authorized",
        )
        self.assertTrue(rev_rec["applied_automatically"])
        self.assertTrue(rev_rec["artistic_intent_preserved"])
        self.assertTrue(rev_rec["rollback_available"])
        # Clip 2 pruned to hard_cut, Clip 3 preserved via artistic_expression_protected!
        self.assertEqual(rev_rec["revised_version"]["timeline"]["clips"][2]["transition_in"]["type"], "hard_cut")
        self.assertEqual(rev_rec["revised_version"]["timeline"]["clips"][3]["transition_in"]["type"], "whip_pan")
        # Rapid ducking gap bridged
        self.assertEqual(rev_rec["revised_version"]["sound_events"][0]["sample_end_excl"], 78000)
        # Cues 0 and 1 relocated, protected Cue 2 preserved!
        self.assertEqual(rev_rec["revised_version"]["subtitle_cues"][0]["layout"], "reposition_avoidance_candidate")
        self.assertEqual(rev_rec["revised_version"]["subtitle_cues"][1]["layout"], "reposition_avoidance_candidate")
        self.assertEqual(rev_rec["revised_version"]["subtitle_cues"][2]["layout"], "center_art")
        self.assertGreaterEqual(len(rev_rec["skipped_artistic_guards"]), 2)
        self.assertGreater(len(rev_rec["comparison"]["picture_diffs"]), 0)
        self.assertGreater(len(rev_rec["comparison"]["sound_diffs"]), 0)
        self.assertGreater(len(rev_rec["comparison"]["timeline_diffs"]), 0)

        # Lossless rollback restores exact original state
        rb = dc.rollback_secondary_revision(rev_rec)
        self.assertTrue(rb["rolled_back"])
        self.assertEqual(rb["restored_state"]["timeline"], timeline)
        self.assertEqual(rb["restored_state"]["sound_events"], sound_events)
        self.assertEqual(rb["restored_state"]["subtitle_cues"], subtitle_cues)

        # Non-autonomous authority produces proposal without mutating revised_version
        rev_prop = dc.plan_and_apply_secondary_revision(
            timeline, review, sound_events=sound_events, subtitle_cues=subtitle_cues,
            execution_authority="confirm_before_edit",
        )
        self.assertFalse(rev_prop["applied_automatically"])
        self.assertEqual(rev_prop["revised_version"]["timeline"], timeline)
        self.assertNotEqual(rev_prop["proposed_version"]["timeline"], timeline)

    def test_g6_candidate_knowledge_staging_blocks_active_skill_overwrite(self):
        lesson = {
            "id": "cand_dawn_horizon_hold",
            "technique_name": "晨光地平线呼吸停顿",
            "observed_evidence": "Verified 1.8s still hold before chorus drop improved perceived impact.",
            "source_project_or_ref": "demo_project_cut_v2",
        }
        # Attempting to write into active Skill paths must raise PermissionError
        for forbidden_target in (
            SKILL_ROOT / "references" / "craft_knowledge_base.json",
            SKILL_ROOT / "SKILL.md",
            Path("/tmp/.codex/skills/anime-mad-editor/candidate.json"),
            Path("/tmp/.gemini/config/skills/anime-mad-editor/candidate.json"),
        ):
            with self.assertRaises(PermissionError):
                dc.stage_candidate_lesson(forbidden_target, lesson)

        with tempfile.TemporaryDirectory() as td:
            store_p = Path(td) / "candidate_lessons.json"
            prop_p = Path(td) / "promotion_proposal.json"
            st = dc.stage_candidate_lesson(store_p, lesson)
            self.assertTrue(st["staged"])
            self.assertEqual(st["status"], "candidate_unverified")
            self.assertFalse(st["active_skill_modified"])

            # Empty verification evidence must be rejected
            with self.assertRaises(ValueError):
                dc.export_verified_promotion_proposal(
                    store_p, "cand_dawn_horizon_hold", prop_p, verified_by="director", verification_evidence="   "
                )

            prop = dc.export_verified_promotion_proposal(
                store_p,
                "cand_dawn_horizon_hold",
                prop_p,
                verified_by="independent_reviewer",
                verification_evidence="Reproduced across 2 clips with muted gaze check and real-speed audio audition.",
            )
            self.assertEqual(prop["status"], "verified_proposal_pending_human_merge")
            self.assertFalse(prop["active_skill_modified"])
            self.assertTrue(prop["auto_overwrite_active_skill_forbidden"])
            self.assertTrue(prop_p.is_file())

    def test_g7_cli_end_to_end_smoke(self):
        script = SCRIPTS_DIR / "director_craft.py"
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            brief_p = tdp / "brief.json"
            plan_p = tdp / "plan.json"
            plan_md = tdp / "plan.md"
            tl_p = tdp / "tl.json"
            rev_p = tdp / "review.json"
            fix_p = tdp / "revision.json"
            les_p = tdp / "lesson.json"
            store_p = tdp / "cand_store.json"

            brief_p.write_text(json.dumps({
                "project_title": "CLI Demo",
                "music_profile": {"genre": "pop", "mood": ["nostalgic"]},
                "visual_profile": {"scenes": ["narrative", "ending"]},
                "constraints": {"functional_subtitles_required": True},
                "read_docs": list(dc.MANDATORY_CORE_DOCS),
                "interview_notes": {k: f"Reviewed {k} page in unit test." for k in dc.INTERVIEW_PAGES},
            }), encoding="utf-8")
            tl_p.write_text(json.dumps({
                "fps": 24,
                "clips": [
                    {"frames": 30, "transition_in": {"type": "hard_cut", "frames": 0}},
                    {"frames": 24, "transition_in": {"type": "whip_pan", "frames": 6}},
                    {"frames": 24, "transition_in": {"type": "whip_pan", "frames": 6}},
                ],
            }), encoding="utf-8")
            les_p.write_text(json.dumps({
                "id": "cli_lesson_1",
                "technique_name": "CLI Staging Test",
                "observed_evidence": "Measured in unit test.",
                "source_project_or_ref": "unit_test",
            }), encoding="utf-8")

            for args in (
                ["check-kb", "--brief", str(brief_p)],
                ["recommend", "--brief", str(brief_p)],
                ["plan", "--brief", str(brief_p), "--out", str(plan_p), "--out-md", str(plan_md)],
                ["review", "--timeline", str(tl_p), "--out", str(rev_p)],
                ["revise", "--timeline", str(tl_p), "--review", str(rev_p), "--out", str(fix_p)],
                ["query-refs", "--work-id", "B07"],
                ["stage-lesson", "--store", str(store_p), "--lesson", str(les_p)],
            ):
                r = sp.run([sys.executable, "-B", str(script), *args], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 0, f"CLI failed for {args}: {r.stderr}")

            self.assertTrue(plan_p.is_file() and plan_md.is_file())
            self.assertTrue(rev_p.is_file() and fix_p.is_file() and store_p.is_file())
            rev_obj = json.loads(rev_p.read_text("utf-8"))
            self.assertIsNone(rev_obj["single_aesthetic_score"])
            self.assertEqual(rev_obj["check_count"], 11)


if __name__ == "__main__":
    unittest.main()
