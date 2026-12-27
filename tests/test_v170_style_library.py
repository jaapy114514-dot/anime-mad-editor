"""Offline behavior checks for the style library and the production plan."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]/"skills"/"anime-mad-editor"
sys.path.insert(0, str(ROOT/"scripts"))
import director_craft as dc


class StyleLibrary(unittest.TestCase):
    def test_method_only_copy_works_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"methods.json"
            path.write_bytes(dc.default_kb_path().read_bytes())
            kb = dc.load_techniques(path)
            self.assertGreaterEqual(len(kb['techniques']), 23)
            text = dc.read_craft(kb)
            for item in kb["techniques"]:
                self.assertNotIn("reference_works_with_timecodes", item)
                self.assertNotIn("collection", item)
                self.assertIn(item["id"], text)
                self.assertIn(item["conditions_counterexamples_and_taboos"]["counterexamples"], text)
            self.assertNotIn('http', text)
            with self.assertRaises(ValueError):
                dc.read_craft(kb, ["missing"])

    def test_legacy_query_and_clean_results(self):
        kb = dc.load_knowledge_base()
        self.assertEqual({x["technique_id"] for x in dc.query_reference_timecodes(kb)["hits"]},
                         {t["id"] for t in kb["techniques"]})
        plan = dc.build_director_plan({"request":"车窗倒影与往事交错"}, kb=kb)
        self.assertIn("one_fixed_plane", plan["sections"]["core_concept"]["selected_techniques"])
        # Recommendations & plan sections stay free of historical case URLs/work IDs
        # (mandatory_knowledge_recall intentionally lists required_interview_pages URLs in v1.8.x).
        clean_payload = {
            "technique_recommendations": plan["technique_recommendations"],
            "sections": plan["sections"],
        }
        for txt in [json.dumps(clean_payload, ensure_ascii=False), dc.format_director_plan_markdown(plan)]:
            for token in ("work_id", "source_url", "reference_works_with_timecodes", "https://"):
                self.assertNotIn(token, txt)

    def test_no_case_access_during_production(self):
        # verify_mandatory_knowledge_recall loads craft_knowledge_base.json only to validate
        # technique count/schema; ensure plan output still exposes zero historical cases.
        plan = dc.build_director_plan({"request":"保持动作落地"}, production=True)
        for txt in [
            json.dumps(plan["technique_recommendations"], ensure_ascii=False),
            json.dumps(plan["sections"], ensure_ascii=False),
        ]:
            for token in ("work_id", "source_url", "reference_works_with_timecodes"):
                self.assertNotIn(token, txt)

    def test_production_checks_requested_guides(self):
        notes = {k: f"Reviewed {k} page in unit test." for k in dc.INTERVIEW_PAGES}
        brief = {
            "request": "按鼓点硬切",
            "project_needs": {"rehearsal": True},
            "emotion_choice": 1,
            "emotion_intent": "Cut hard on verified drum hits.",
            "directions": ["B"],
            "interview_notes": notes,
        }
        core_targets = ["director_workflow.md", "craft_knowledge_base.json", "rehearsal.md"]
        docs = [d for d in dc.MANDATORY_CORE_DOCS if d not in {"references/" + m for m in core_targets}]
        for missing in [*core_targets, None]:
            p = dc.build_director_plan(brief, loaded_docs=docs, production=True,
                                       execution_authority="autonomous_authorized")
            self.assertEqual(p["draft_only"], bool(missing))
            self.assertEqual(p["proceed_directly_within_authorization"], not missing)
            self.assertTrue(p["user_drum_hard_cut"])
            if missing:
                self.assertIn("references/"+missing, p["mandatory_knowledge_recall"]["missing_loaded"])
                docs.append("references/"+missing)

    def test_generic_cues_and_blocking(self):
        for request, expected in [
            ("开场让两人握手，先不展示结局","question_or_answer_open"),
            ("第一声唱起时主标题退开","title_shrink_vocal_release"),
            ("同一句试试动静对照的两种剪法","one_phrase_two_routes"),
            ("用闪回表现碎片记忆","memory_shutters"),
            ("保留玻璃倒影做双重曝光","one_fixed_plane"),
            ("尾奏渐弱，留一个空镜","dropout_three_exits"),
            ("重访空座位让人感觉到缺席","return_by_subtraction"),
            ("沿着动作余势转焦到前景","attention_relay"),
            ("短句单独做字卡，然后给反打","text_pause_return"),
        ]:
            p = dc.build_director_plan({"request":request})
            self.assertIn(expected, p["sections"]["core_concept"]["selected_techniques"])
        for brief in [{"request":"不要叠化"}, {"request":"《车窗倒影》"},
                      {"request":"用叠化", "constraints":{"forbidden_techniques":["叠化"]}}]:
            p = dc.build_director_plan(brief)
            self.assertNotIn("one_fixed_plane", p["sections"]["core_concept"]["selected_techniques"])

    def test_bad_archive_keeps_methods_available(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"library.json"
            p.write_bytes(dc.default_kb_path().read_bytes())
            (p.parent/'learning').mkdir()
            (p.parent/'learning'/'cases.json').write_text('{"schema":"learning_cases.v1","by_technique":{}}')
            self.assertTrue(dc.load_techniques(p))
            with self.assertRaises(ValueError):
                dc.load_knowledge_base(p)
