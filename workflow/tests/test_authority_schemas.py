"""Unit tests for WP_AUTHORITY schemas, live templates, and synthetic positive/negative fixtures."""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

from workflow.tests.validate_schemas import (
    is_safe_id,
    is_safe_relative_path,
    load_schema,
    strict_json_loads,
    validate_active_batches_invariants,
    validate_batch_glossary_invariants,
    validate_batch_state_invariants,
    validate_chapter_map_csv,
    validate_issues_lessons_csv,
    validate_json_schema,
    validate_novel_profile_invariants,
    validate_qa_ledger_record_invariants,
    validate_release_manifest_invariants,
    validate_style_yaml,
    validate_system_versions_invariants,
    validate_task_result_invariants,
    validate_workspace_invariants,
)

NWU_ROOT = Path(__file__).resolve().parents[2]
SCHEMAS_DIR = NWU_ROOT / "workflow" / "schemas"
FIXTURES_DIR = NWU_ROOT / "workflow" / "tests" / "fixtures" / "authority"
POS_DIR = FIXTURES_DIR / "positive"
NEG_DIR = FIXTURES_DIR / "negative"
TRAPS_DIR = FIXTURES_DIR / "traps"


def _load_json(path: Path):
    return strict_json_loads(path.read_bytes().decode("utf-8"))


def _load_jsonl(path: Path):
    return [strict_json_loads(ln) for ln in path.read_bytes().decode("utf-8").splitlines() if ln.strip()]


def _read_raw_utf8(path: Path) -> str:
    # Preserve exact raw line endings (\r\n / \r / \n) without universal-newline translation.
    return path.read_bytes().decode("utf-8")


class TestLiveRepoSchemasAndTemplates(unittest.TestCase):
    def test_all_11_schemas_present_and_parseable(self):
        expected = {
            "WORKSPACE.schema.json",
            "NOVEL_PROFILE.schema.json",
            "ACTIVE_BATCHES.schema.json",
            "BATCH_STATE.schema.json",
            "MASTER_GLOSSARY.schema.json",
            "BATCH_GLOSSARY.schema.json",
            "NEGATIVE_KEEP.schema.json",
            "QA_LEDGER.schema.json",
            "SYSTEM_VERSIONS.schema.json",
            "RELEASE_MANIFEST.schema.json",
            "TASK_RESULT.schema.json",
        }
        actual = {p.name for p in SCHEMAS_DIR.glob("*.schema.json")}
        self.assertEqual(actual, expected)
        for name in expected:
            doc = load_schema(SCHEMAS_DIR, name)
            self.assertIn("$schema", doc)
            self.assertIn("type", doc)

    def test_live_workspace_and_system_versions_valid(self):
        ws = _load_json(NWU_ROOT / "WORKSPACE.json")
        self.assertEqual(validate_json_schema(ws, load_schema(SCHEMAS_DIR, "WORKSPACE.schema.json")), [])
        self.assertEqual(validate_workspace_invariants(ws, workspace_root=NWU_ROOT), [])

        sv_doc = _load_json(NWU_ROOT / "shared" / "system_patches" / "SYSTEM_VERSIONS.json")
        sv_schema = load_schema(SCHEMAS_DIR, "SYSTEM_VERSIONS.schema.json")
        self.assertEqual(validate_json_schema(sv_doc, sv_schema), [])
        self.assertEqual(validate_system_versions_invariants(sv_doc), [])

    def test_live_novel_template_files_valid(self):
        tpl = NWU_ROOT / "novels" / "_template"
        np_doc = _load_json(tpl / "NOVEL_PROFILE.json")
        self.assertEqual(validate_json_schema(np_doc, load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json")), [])
        self.assertEqual(validate_novel_profile_invariants(np_doc), [])

        ab_doc = _load_json(tpl / "ACTIVE_BATCHES.json")
        self.assertEqual(validate_json_schema(ab_doc, load_schema(SCHEMAS_DIR, "ACTIVE_BATCHES.schema.json")), [])
        self.assertEqual(validate_active_batches_invariants(ab_doc), [])

        self.assertEqual(
            validate_json_schema(_load_json(tpl / "MASTER_GLOSSARY.json"), load_schema(SCHEMAS_DIR, "MASTER_GLOSSARY.schema.json")),
            [],
        )
        self.assertEqual(validate_chapter_map_csv(_read_raw_utf8(tpl / "CHAPTER_MAP.csv")), [])
        self.assertEqual(validate_issues_lessons_csv(_read_raw_utf8(tpl / "ISSUES_AND_LESSONS.csv")), [])


class TestPositiveSyntheticFixtures(unittest.TestCase):
    def test_novel_profiles_positive(self):
        schema = load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json")
        for fname in ("novel_profile_lf.json", "novel_profile_crlf_gb18030.json"):
            doc = _load_json(POS_DIR / fname)
            self.assertEqual(validate_json_schema(doc, schema), [], fname)
            self.assertEqual(validate_novel_profile_invariants(doc), [], fname)

    def test_active_batches_disjoint_positive(self):
        schema = load_schema(SCHEMAS_DIR, "ACTIVE_BATCHES.schema.json")
        doc = _load_json(POS_DIR / "active_batches_disjoint.json")
        self.assertEqual(validate_json_schema(doc, schema), [])
        self.assertEqual(validate_active_batches_invariants(doc), [])

    def test_batch_state_positive(self):
        schema = load_schema(SCHEMAS_DIR, "BATCH_STATE.schema.json")
        doc = _load_json(POS_DIR / "batch_state_valid.json")
        self.assertEqual(validate_json_schema(doc, schema), [])
        self.assertEqual(validate_batch_state_invariants(doc, live_master_sha=doc["master_sha256"]), [])

    def test_master_and_batch_glossary_positive(self):
        m_schema = load_schema(SCHEMAS_DIR, "MASTER_GLOSSARY.schema.json")
        b_schema = load_schema(SCHEMAS_DIR, "BATCH_GLOSSARY.schema.json")
        self.assertEqual(validate_json_schema(_load_json(POS_DIR / "master_glossary_valid.json"), m_schema), [])
        bg_doc = _load_json(POS_DIR / "batch_glossary_valid.json")
        self.assertEqual(validate_json_schema(bg_doc, b_schema), [])
        self.assertEqual(validate_batch_glossary_invariants(bg_doc), [])

    def test_style_yaml_positive(self):
        self.assertEqual(validate_style_yaml(_read_raw_utf8(POS_DIR / "style_valid.yaml")), [])

    def test_negative_keep_and_qa_ledger_positive(self):
        nk_schema = load_schema(SCHEMAS_DIR, "NEGATIVE_KEEP.schema.json")
        for rec in _load_jsonl(POS_DIR / "negative_keep_valid.jsonl"):
            self.assertEqual(validate_json_schema(rec, nk_schema), [])

        ql_schema = load_schema(SCHEMAS_DIR, "QA_LEDGER.schema.json")
        for rec in _load_jsonl(POS_DIR / "qa_ledger_valid.jsonl"):
            self.assertEqual(validate_json_schema(rec, ql_schema), [])
            self.assertEqual(validate_qa_ledger_record_invariants(rec), [])

    def test_csv_release_and_task_result_positive(self):
        self.assertEqual(validate_chapter_map_csv(_read_raw_utf8(POS_DIR / "chapter_map_valid.csv")), [])
        self.assertEqual(validate_issues_lessons_csv(_read_raw_utf8(POS_DIR / "issues_lessons_valid.csv")), [])

        # Valid multiline quoted cell in both CSV validators
        multiline_cm = (
            "canonical_chapter,physical_index,logical_index,publish_index,edition_id,title,status,posted,posted_reader_relpath,chapter_byte_sha256,notes\n"
            '241,241,241,241,ed_main,"Ch 241\nLine 2",NORMAL,false,,,"Multi\nline note"\n'
        )
        self.assertEqual(validate_chapter_map_csv(multiline_cm), [])
        multiline_iss = (
            "issue_id,stage,root_cause_type,owner_job,consumer,status,rule_or_guard_ref,summary,created_at,updated_at\n"
            'ISS_002,W4,MISSING_RULE,JOB2_TERMINOLOGY,W4_radar_scan,CLOSED,D02-R02,"Line 1\nLine 2",2026-12-01,2026-12-01\n'
        )
        self.assertEqual(validate_issues_lessons_csv(multiline_iss), [])

        rm_doc = _load_json(POS_DIR / "release_manifest_valid.json")
        self.assertEqual(validate_json_schema(rm_doc, load_schema(SCHEMAS_DIR, "RELEASE_MANIFEST.schema.json")), [])
        self.assertEqual(validate_release_manifest_invariants(rm_doc), [])
        # Pending candidate manifest with all flags false is valid
        rm_pending = copy.deepcopy(rm_doc)
        rm_pending["gates_verified"]["g5c_helpers_windows"] = "PENDING"
        rm_pending["post_build_qa_report_sha256"] = None
        self.assertEqual(validate_release_manifest_invariants(rm_pending), [])

        tr_doc = _load_json(POS_DIR / "task_result_valid.json")
        self.assertEqual(validate_json_schema(tr_doc, load_schema(SCHEMAS_DIR, "TASK_RESULT.schema.json")), [])
        self.assertEqual(validate_task_result_invariants(tr_doc), [])

    def test_synthetic_text_traps_present_and_lossless(self):
        raw_false_h = (TRAPS_DIR / "false_heading_in_body.txt").read_bytes()
        self.assertIn(b"\r\n", raw_false_h)
        decoded = raw_false_h.decode("utf-8")
        self.assertIn("第一章", decoded)
        self.assertEqual(decoded.encode("gb18030").decode("gb18030"), decoded)

        trap_p = _read_raw_utf8(TRAPS_DIR / "prefix_attached_and_section_marker.txt")
        self.assertIn("【前情提要】第2章", trap_p)
        self.assertIn("第3节", trap_p)
        self.assertIn("*** Chương 1:", trap_p)

        mm = _load_json(TRAPS_DIR / "paragraph_mismatch_pair.json")
        self.assertNotEqual(len(mm["source_paragraphs"]), len(mm["raw0_paragraphs"]))


class TestNegativeSyntheticFixtures(unittest.TestCase):
    def test_every_negative_fixture_file_fails_with_expected_code(self):
        # Data-driven 100% coverage of EVERY file under workflow/tests/fixtures/authority/negative/
        def run_neg(fname: str) -> list[str]:
            p = NEG_DIR / fname
            if fname.startswith("master_glossary_"):
                return validate_json_schema(_load_json(p), load_schema(SCHEMAS_DIR, "MASTER_GLOSSARY.schema.json"))
            if fname.startswith("batch_glossary_"):
                doc = _load_json(p)
                return validate_json_schema(doc, load_schema(SCHEMAS_DIR, "BATCH_GLOSSARY.schema.json")) + validate_batch_glossary_invariants(doc)
            if fname.startswith("style_yaml_"):
                return validate_style_yaml(_read_raw_utf8(p))
            if fname.startswith("batch_state_"):
                doc = _load_json(p)
                return validate_json_schema(doc, load_schema(SCHEMAS_DIR, "BATCH_STATE.schema.json")) + validate_batch_state_invariants(doc)
            if fname.startswith("task_result_"):
                doc = _load_json(p)
                return validate_json_schema(doc, load_schema(SCHEMAS_DIR, "TASK_RESULT.schema.json")) + validate_task_result_invariants(doc)
            if fname.startswith("qa_ledger_"):
                errs: list[str] = []
                for rec in _load_jsonl(p):
                    errs.extend(validate_json_schema(rec, load_schema(SCHEMAS_DIR, "QA_LEDGER.schema.json")))
                    errs.extend(validate_qa_ledger_record_invariants(rec))
                return errs
            if fname.startswith("active_batches_"):
                doc = _load_json(p)
                return validate_json_schema(doc, load_schema(SCHEMAS_DIR, "ACTIVE_BATCHES.schema.json")) + validate_active_batches_invariants(doc)
            if fname.startswith("chapter_map_"):
                return validate_chapter_map_csv(_read_raw_utf8(p))
            if fname.startswith("negative_keep_"):
                errs = []
                for rec in _load_jsonl(p):
                    errs.extend(validate_json_schema(rec, load_schema(SCHEMAS_DIR, "NEGATIVE_KEEP.schema.json")))
                return errs
            raise AssertionError(f"Unmapped negative fixture: {fname}")

        expected_codes = {
            "master_glossary_missing_senses.json": "MIN_ITEMS",
            "master_glossary_dirty_category.json": "PATTERN_MISMATCH",
            "batch_glossary_extra_metadata.json": "ADDITIONAL_PROPERTY_FORBIDDEN",
            "style_yaml_level2_key.yaml": "STYLE_TOP_KEYS_MUST_BE_ONLY_TRANSLATION",
            "style_yaml_nested_mapping.yaml": "STYLE_LEVEL2_KEY_FORBIDDEN",
            "style_yaml_banned_tokens.yaml": "STYLE_BANNED_SHA256",
            "batch_state_unproven_lineage.json": "BATCH_STATE_LINEAGE_NOT_PROVEN",
            "batch_state_style_mutated_after_raw0.json": "BATCH_STATE_STYLE_MUTATED_AFTER_RAW0",
            "batch_state_bad_watchlist.json": "ENUM_MISMATCH",
            "task_result_invalid_status.json": "ENUM_MISMATCH",
            "qa_ledger_self_review_blocking.jsonl": "QA_LEDGER_BLOCKING_NOT_INDEPENDENT",
            "active_batches_overlap.json": "ACTIVE_BATCH_RANGE_OVERLAP",
            "active_batches_dup_dir.json": "ACTIVE_BATCH_DUPLICATE_CANONICAL_DIR",
            "chapter_map_dup_edition_chapter.csv": "CHAPTER_MAP_DUPLICATE_EDITION_CHAPTER",
            "chapter_map_posted_bad_sha.csv": "CHAPTER_MAP_POSTED_INVALID_SHA",
            "negative_keep_bad_coord.jsonl": "ENUM_MISMATCH",
        }
        actual_files = {p.name for p in NEG_DIR.iterdir() if p.is_file() and p.name.lower() not in {"desktop.ini", "thumbs.db", ".ds_store"}}
        self.assertEqual(actual_files, set(expected_codes.keys()))
        for fname, code in expected_codes.items():
            with self.subTest(fixture=fname):
                errs = run_neg(fname)
                self.assertTrue(any(code in e for e in errs), f"{fname}: expected {code}, got {errs}")

    def test_post_g5b_hardened_invariants(self):
        # 1. WORKSPACE activation blocked when gates false + GLOSSARY.json blocked when tbl_verified=false + core_helpers identity
        ws_act = copy.deepcopy(_load_json(NWU_ROOT / "WORKSPACE.json"))
        ws_act["gates"]["final_independent_qa_a55_passed"] = False
        ws_act["gates"]["runtime_activation_authorized"] = True
        self.assertTrue(any("WORKSPACE_GATE_NOT_PASSED" in e for e in validate_workspace_invariants(ws_act)))

        # Locked after G5b: GLOSSARY.json rejected even when verified=True, G5b flag mismatch rejected, non-str member safe
        ws_gl = copy.deepcopy(_load_json(NWU_ROOT / "WORKSPACE.json"))
        ws_gl["external_translation_lane"]["input_zip_members"] = ["SOURCE_CLEAN.txt", "GLOSSARY.json", "STYLE.yaml"]
        self.assertTrue(any("ENUM_MISMATCH" in e for e in validate_json_schema(ws_gl, load_schema(SCHEMAS_DIR, "WORKSPACE.schema.json"))))
        self.assertTrue(any("WORKSPACE_INVALID_W2_ZIP_MEMBERS" in e for e in validate_workspace_invariants(ws_gl)))

        ws_g5b_bad = copy.deepcopy(_load_json(NWU_ROOT / "WORKSPACE.json"))
        ws_g5b_bad["external_translation_lane"]["glossary_member_name_tbl_verified"] = False
        self.assertIn("WORKSPACE_G5B_VERIFIED_FLAG_MISMATCH", validate_workspace_invariants(ws_g5b_bad))

        ws_unhashable = copy.deepcopy(_load_json(NWU_ROOT / "WORKSPACE.json"))
        ws_unhashable["external_translation_lane"]["input_zip_members"] = [[], "BATCH_GLOSSARY.json", "STYLE.yaml"]
        self.assertTrue(any("WORKSPACE_INVALID_W2_ZIP_MEMBERS" in e for e in validate_workspace_invariants(ws_unhashable)))

        ws_hlp = copy.deepcopy(_load_json(NWU_ROOT / "WORKSPACE.json"))
        ws_hlp["core_helpers"] = ["", "", "", "", ""]
        self.assertTrue(any("CONST_MISMATCH" in e for e in validate_json_schema(ws_hlp, load_schema(SCHEMAS_DIR, "WORKSPACE.schema.json"))))

        # 2. RELEASE_MANIFEST empty core_files & private novel path blocked
        rm_empty = copy.deepcopy(_load_json(POS_DIR / "release_manifest_valid.json"))
        rm_empty["runtime_release"] = True
        rm_empty["core_files"] = {}
        self.assertIn("RELEASE_MANIFEST_EMPTY_CORE_FILES", validate_release_manifest_invariants(rm_empty))

        rm_priv = copy.deepcopy(_load_json(POS_DIR / "release_manifest_valid.json"))
        rm_priv["core_files"] = {"novels/SYNTH_ALPHA/SOURCE/ORIGINAL/source.txt": {"sha256": "a" * 64, "bytes": 10}}
        self.assertTrue(any("RELEASE_MANIFEST_NON_CORE_PATH" in e for e in validate_release_manifest_invariants(rm_priv)))

        # 3. Trailing dot Windows dir collision & edition_id > 40 chars rejected
        self.assertFalse(is_safe_id("C201_400."))
        self.assertFalse(is_safe_id("e" * 41, max_edition=True))
        self.assertTrue(is_safe_id("e" * 40, max_edition=True))

        # 4. BATCH_STATE excluded in active/releasable, verified missing input_sha256, future authority version
        bs_ex = copy.deepcopy(_load_json(POS_DIR / "batch_state_valid.json"))
        bs_ex["chapters"]["1"]["state"] = "excluded"
        bs_ex["chapters"]["2"]["input_sha256"] = None
        bs_ex["chapters"]["2"]["reviewed_authority_version"] = 999
        bs_errs = validate_batch_state_invariants(bs_ex)
        self.assertTrue(any("BATCH_STATE_EXCLUDED_IN_ACTIVE_OR_RELEASABLE:1" in e for e in bs_errs), bs_errs)
        self.assertTrue(any("BATCH_STATE_CHAPTER_MISSING_INPUT_SHA:2" in e for e in bs_errs), bs_errs)
        self.assertTrue(any("BATCH_STATE_CHAPTER_FUTURE_AUTHORITY_VERSION:2" in e for e in bs_errs), bs_errs)

        # 5. QA_LEDGER verified missing chapter_id & unresolved_receipted missing evidence_ref
        ql_nc = copy.deepcopy(_load_jsonl(POS_DIR / "qa_ledger_valid.jsonl")[1])
        ql_nc["chapter_id"] = None
        self.assertTrue(any("QA_LEDGER_MISSING_CHAPTER_ID" in e for e in validate_qa_ledger_record_invariants(ql_nc)))

        ql_ur = copy.deepcopy(_load_jsonl(POS_DIR / "qa_ledger_valid.jsonl")[0])
        ql_ur["action"] = "UNRESOLVED"
        ql_ur["action_status"] = "unresolved_receipted"
        ql_ur["evidence_ref"] = None
        self.assertTrue(any("QA_LEDGER_MISSING_RECEIPT_EVIDENCE" in e for e in validate_qa_ledger_record_invariants(ql_ur)))

        # 6. Case-insensitive duplicate editions in NOVEL_PROFILE
        np_dup = copy.deepcopy(_load_json(POS_DIR / "novel_profile_crlf_gb18030.json"))
        np_dup["editions"][1]["edition_id"] = "ED_GB"
        self.assertTrue(any("NOVEL_PROFILE_DUPLICATE_EDITION_ID" in e for e in validate_novel_profile_invariants(np_dup)))

        # 7. TASK_RESULT canonical file rejected, STYLE NUL rejected, Windows '?' path rejected, impossible calendar date rejected
        tr_can = copy.deepcopy(_load_json(POS_DIR / "task_result_valid.json"))
        tr_can["staging_outputs"][0]["path"] = "AGENTS.md"
        self.assertTrue(any("TASK_RESULT_NOT_IN_STAGING" in e for e in validate_task_result_invariants(tr_can)))

        self.assertIn("STYLE_FORBIDDEN_CONTROL_CHAR", validate_style_yaml("translation: |-\n  text\x00text\n"))
        self.assertFalse(is_safe_relative_path("reader?.txt"))
        self.assertTrue(is_safe_relative_path("batches/C001_010/Bản_dịch.txt"))

        iss_date = (
            "issue_id,stage,root_cause_type,owner_job,consumer,status,rule_or_guard_ref,summary,created_at,updated_at\n"
            "ISS_DATE,W4,MISSING_RULE,JOB2_TERMINOLOGY,W4_radar_scan,CLOSED,D02-R01,Bad date,2026-02-31,2026-12-01\n"
        )
        self.assertTrue(any("ISSUES_CSV_INVALID_CREATED_AT" in e for e in validate_issues_lessons_csv(iss_date)))

    def test_master_glossary_negatives(self):
        schema = load_schema(SCHEMAS_DIR, "MASTER_GLOSSARY.schema.json")
        errs_senses = validate_json_schema(_load_json(NEG_DIR / "master_glossary_missing_senses.json"), schema)
        self.assertTrue(any("MIN_ITEMS" in e and "senses" in e for e in errs_senses), errs_senses)

        errs_cat = validate_json_schema(_load_json(NEG_DIR / "master_glossary_dirty_category.json"), schema)
        self.assertTrue(any("PATTERN_MISMATCH" in e and "category" in e for e in errs_cat), errs_cat)

        # CEO Q2: trailing-dot novel_id and occurrences_by_batch keys rejected by schema
        mg_dot_id = copy.deepcopy(_load_json(POS_DIR / "master_glossary_valid.json"))
        mg_dot_id["novel_id"] = "SYNTH_NOVEL."
        errs_dot_id = validate_json_schema(mg_dot_id, schema)
        self.assertTrue(any("PATTERN_MISMATCH" in e and "novel_id" in e for e in errs_dot_id), errs_dot_id)

        mg_dot_occ = copy.deepcopy(_load_json(POS_DIR / "master_glossary_valid.json"))
        mg_dot_occ["terms"][0]["occurrences_by_batch"] = {"C001_010.": [1]}
        errs_dot_occ = validate_json_schema(mg_dot_occ, schema)
        self.assertTrue(any("PATTERN_MISMATCH" in e and "occurrences_by_batch" in e for e in errs_dot_occ), errs_dot_occ)

    def test_batch_glossary_negatives(self):
        schema = load_schema(SCHEMAS_DIR, "BATCH_GLOSSARY.schema.json")
        errs = validate_json_schema(_load_json(NEG_DIR / "batch_glossary_extra_metadata.json"), schema)
        self.assertTrue(any("ADDITIONAL_PROPERTY_FORBIDDEN" in e and "GUI_IMPORTED" in e for e in errs), errs)
        self.assertTrue(any("ADDITIONAL_PROPERTY_FORBIDDEN" in e and "enforcement" in e for e in errs), errs)

        bg_meta = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
        bg_meta["name"] = "GUI_IMPORTED"
        self.assertTrue(any("BATCH_GLOSSARY_BANNED_META_GUI_STATE" in e for e in validate_batch_glossary_invariants(bg_meta)))

        bg_dirty = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
        bg_dirty["terms"][0]["category"] = "CEO_LOCKED_SCOPED"
        self.assertTrue(any("ENUM_MISMATCH" in e for e in validate_json_schema(bg_dirty, schema)))

        # Gate G5b TBL v1.9.2 locked invariants: dotted MASTER category rejected, capitalized Gender/Male rejected,
        # unknown gender rejected, malformed/duplicate pipe aliases rejected.
        bg_dotted = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
        bg_dotted["terms"][0]["category"] = "entity.organization"
        self.assertTrue(any("ENUM_MISMATCH" in e for e in validate_json_schema(bg_dotted, schema)))

        bg_cap_gender = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
        bg_cap_gender["terms"][0]["Gender"] = "Male"
        self.assertTrue(any("ADDITIONAL_PROPERTY_FORBIDDEN" in e and "Gender" in e for e in validate_json_schema(bg_cap_gender, schema)))

        bg_unk_gender = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
        bg_unk_gender["terms"][0]["gender"] = "unknown"
        self.assertTrue(any("ENUM_MISMATCH" in e for e in validate_json_schema(bg_unk_gender, schema)))

        for bad_pipe in ("|青云宗", "青云宗|", "青云剑宗||青云宗", "青云剑宗 | 青云宗"):
            bg_pipe = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
            bg_pipe["terms"][0]["source"] = bad_pipe
            self.assertTrue(
                any("BATCH_GLOSSARY_INVALID_PIPE_ALIAS" in e for e in validate_batch_glossary_invariants(bg_pipe)),
                bad_pipe,
            )

        bg_dup_pipe = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
        bg_dup_pipe["terms"][0]["source"] = "青云宗|青云宗"
        self.assertTrue(any("BATCH_GLOSSARY_DUPLICATE_PIPE_ALIAS" in e for e in validate_batch_glossary_invariants(bg_dup_pipe)))

        bg_cross_dup = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
        bg_cross_dup["terms"][1]["source"] = "青云宗"
        self.assertTrue(any("BATCH_GLOSSARY_DUPLICATE_SOURCE_VARIANT" in e for e in validate_batch_glossary_invariants(bg_cross_dup)))

        # Post-G5b T11 counter-examples: whitespace-only target, workflow stage/state & relative path leak,
        # NBSP-before-pipe & multiline source rejected by BOTH schema AND invariant, non-dict term returns structured error.
        bg_ws_target = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
        bg_ws_target["terms"][0]["target"] = " \u3000\t"
        self.assertTrue(any("PATTERN_MISMATCH" in e for e in validate_json_schema(bg_ws_target, schema)))
        self.assertTrue(any("BATCH_GLOSSARY_INVALID_TARGET" in e for e in validate_batch_glossary_invariants(bg_ws_target)))

        for leaked_target, exp_code in (
            ("NWU stage W4: FILE_READY", "BATCH_GLOSSARY_BANNED_META_WORKFLOW_STATE"),
            ("../private/authority.json", "BATCH_GLOSSARY_BANNED_META_PATH"),
            ("甲GUI_IMPORTED", "BATCH_GLOSSARY_BANNED_META_GUI_STATE"),
            ("ceo_lock=true", "BATCH_GLOSSARY_BANNED_META_WORKFLOW_STATE"),
            ("POSTED=true", "BATCH_GLOSSARY_BANNED_META_WORKFLOW_STATE"),
        ):
            bg_leak = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
            bg_leak["terms"][0]["target"] = leaked_target
            self.assertTrue(any(exp_code in e for e in validate_batch_glossary_invariants(bg_leak)), leaked_target)

        for bad_src in ("A\u00A0|B", "A\n", "A\nB", "A\u2028B", "A\u2029B", "A\u0085B", "A|\ufeffB"):
            bg_src = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
            bg_src["terms"][0]["source"] = bad_src
            self.assertTrue(any("PATTERN_MISMATCH" in e for e in validate_json_schema(bg_src, schema)), repr(bad_src))
            inv_errs = validate_batch_glossary_invariants(bg_src)
            self.assertTrue(
                any("BATCH_GLOSSARY_INVALID_PIPE_ALIAS" in e or "BATCH_GLOSSARY_MULTILINE_OR_BOM_SOURCE" in e for e in inv_errs),
                (repr(bad_src), inv_errs),
            )

        bg_u2028_target = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
        bg_u2028_target["terms"][0]["target"] = "A\u2028B"
        self.assertTrue(any("PATTERN_MISMATCH" in e for e in validate_json_schema(bg_u2028_target, schema)))
        self.assertTrue(any("BATCH_GLOSSARY_INVALID_TARGET" in e for e in validate_batch_glossary_invariants(bg_u2028_target)))

        bg_null_term = copy.deepcopy(_load_json(POS_DIR / "batch_glossary_valid.json"))
        bg_null_term["terms"] = [None]
        self.assertTrue(any("TYPE_MISMATCH" in e for e in validate_json_schema(bg_null_term, schema)))
        self.assertTrue(any("BATCH_GLOSSARY_TERM_NOT_OBJECT" in e for e in validate_batch_glossary_invariants(bg_null_term)))

    def test_style_yaml_negatives(self):
        errs_l2 = validate_style_yaml(_read_raw_utf8(NEG_DIR / "style_yaml_level2_key.yaml"))
        self.assertTrue(any("STYLE_TOP_KEYS_MUST_BE_ONLY_TRANSLATION" in e for e in errs_l2), errs_l2)

        errs_nested = validate_style_yaml(_read_raw_utf8(NEG_DIR / "style_yaml_nested_mapping.yaml"))
        self.assertTrue(any("STYLE_TRANSLATION_MUST_BE_LITERAL_STRIP" in e for e in errs_nested), errs_nested)
        self.assertTrue(any("STYLE_LEVEL2_KEY_FORBIDDEN" in e for e in errs_nested), errs_nested)

        errs_ban = validate_style_yaml(_read_raw_utf8(NEG_DIR / "style_yaml_banned_tokens.yaml"))
        self.assertTrue(any("STYLE_BANNED_SHA256" in e for e in errs_ban), errs_ban)
        self.assertTrue(any("STYLE_BANNED_WORKFLOW_META" in e for e in errs_ban), errs_ban)

        # Reject |+, bare CR, CRLF, Core repo paths, and NWU IDs
        self.assertTrue(any("STYLE_TRANSLATION_MUST_BE_LITERAL_STRIP" in e for e in validate_style_yaml("translation: |+\n  - Rule\n")))
        self.assertIn("STYLE_CR_OR_CRLF_FORBIDDEN", validate_style_yaml("translation: |-\r  - Rule\r"))
        self.assertIn("STYLE_CR_OR_CRLF_FORBIDDEN", validate_style_yaml("translation: |-\r\n  - Rule\r\n"))
        self.assertIn("STYLE_BANNED_PATH", validate_style_yaml("translation: |-\n  - See workflow/helpers/batch.py\n"))
        self.assertIn("STYLE_BANNED_WORKFLOW_META", validate_style_yaml("# ISS_001 note\ntranslation: |-\n  - Clean rule\n"))
        self.assertEqual(validate_style_yaml("# Clean header\ntranslation: |-\n  - Good rule\n"), [])

    def test_novel_profile_bridge_guard_and_regex_negatives(self):
        # PINNED_PRIMARY pointing to WITNESS fails
        p_wit = copy.deepcopy(_load_json(POS_DIR / "novel_profile_lf.json"))
        p_wit["editions"][0]["status"] = "WITNESS"
        self.assertTrue(any("NOVEL_PROFILE_PINNED_PRIMARY_MISMATCH" in e for e in validate_novel_profile_invariants(p_wit)))

        # Two PRIMARY editions fails
        p_two = copy.deepcopy(_load_json(POS_DIR / "novel_profile_crlf_gb18030.json"))
        p_two["editions"][1]["status"] = "PRIMARY"
        self.assertTrue(any("NOVEL_PROFILE_PINNED_PRIMARY_MISMATCH" in e for e in validate_novel_profile_invariants(p_two)))

        # Broken regex in heading and false_heading_guards fails; string guard entry returns error (never AttributeError)
        p_rx = copy.deepcopy(_load_json(POS_DIR / "novel_profile_crlf_gb18030.json"))
        p_rx["chapter_heading_regex"] = "["
        p_rx["false_heading_guards"][0]["pattern"] = "("
        errs = validate_novel_profile_invariants(p_rx)
        self.assertTrue(any("NOVEL_PROFILE_INVALID_REGEX:chapter_heading_regex" in e for e in errs), errs)
        self.assertTrue(any("NOVEL_PROFILE_INVALID_REGEX:false_heading_guards[0]" in e for e in errs), errs)

        p_str_guard = copy.deepcopy(_load_json(POS_DIR / "novel_profile_crlf_gb18030.json"))
        p_str_guard["false_heading_guards"] = ["^第3章 秘录$"]
        errs_sg = validate_novel_profile_invariants(p_str_guard)
        self.assertTrue(any("NOVEL_PROFILE_INVALID_GUARD_OBJECT:false_heading_guards[0]" in e for e in errs_sg), errs_sg)

    def test_batch_state_and_raw0_pin_negatives(self):
        schema = load_schema(SCHEMAS_DIR, "BATCH_STATE.schema.json")
        self.assertIn("BATCH_STATE_LINEAGE_NOT_PROVEN", validate_batch_state_invariants(_load_json(NEG_DIR / "batch_state_unproven_lineage.json")))
        self.assertIn("BATCH_STATE_STYLE_MUTATED_AFTER_RAW0", validate_batch_state_invariants(_load_json(NEG_DIR / "batch_state_style_mutated_after_raw0.json")))

        errs3 = validate_json_schema(_load_json(NEG_DIR / "batch_state_bad_watchlist.json"), schema)
        self.assertTrue(any("ENUM_MISMATCH" in e for e in errs3), errs3)
        self.assertTrue(any("MISSING_REQUIRED" in e and "ordinary_senses_note" in e for e in errs3), errs3)

        # Missing chapter entry while chapters_hold=[3] MUST fail unconditionally
        bs_hold = copy.deepcopy(_load_json(POS_DIR / "batch_state_valid.json"))
        del bs_hold["chapters"]["3"]
        h_errs = validate_batch_state_invariants(bs_hold)
        self.assertTrue(any("BATCH_STATE_ACTIVE_CHAPTER_MISSING_ENTRY:3" in e for e in h_errs), h_errs)
        self.assertTrue(any("BATCH_STATE_HOLD_LIST_MISMATCH" in e for e in h_errs), h_errs)

        # RAW0 bound while losing glossary/master/lineage/reader pins MUST fail
        bs_raw = copy.deepcopy(_load_json(POS_DIR / "batch_state_valid.json"))
        bs_raw["batch_glossary_sha"] = None
        bs_raw["master_sha256"] = None
        bs_raw["reader_current_sha"] = None
        bs_raw["lineage_proven"] = False
        r_errs = validate_batch_state_invariants(bs_raw)
        self.assertIn("BATCH_STATE_RAW0_MISSING_BATCH_GLOSSARY_SHA", r_errs)
        self.assertIn("BATCH_STATE_RAW0_MISSING_MASTER_SHA", r_errs)
        self.assertIn("BATCH_STATE_RAW0_LINEAGE_NOT_PROVEN", r_errs)
        self.assertIn("BATCH_STATE_RAW0_MISSING_READER_CURRENT_SHA", r_errs)

        # CEO Q2: trailing-dot delivery_id rejected by schema
        bs_dot_del = copy.deepcopy(_load_json(POS_DIR / "batch_state_valid.json"))
        bs_dot_del["delivery_id"] = "DEL_001."
        errs_dot_del = validate_json_schema(bs_dot_del, schema)
        self.assertTrue(any("PATTERN_MISMATCH" in e and "delivery_id" in e for e in errs_dot_del), errs_dot_del)

    def test_qa_ledger_and_release_manifest_negatives(self):
        ql_recs = _load_jsonl(NEG_DIR / "qa_ledger_self_review_blocking.jsonl")
        ql_errs = validate_qa_ledger_record_invariants(ql_recs[0])
        self.assertTrue(any("QA_LEDGER_BLOCKING_NOT_INDEPENDENT" in e for e in ql_errs), ql_errs)
        self.assertTrue(any("QA_LEDGER_BLOCKING_VERDICT_NOT_PASS" in e for e in ql_errs), ql_errs)

        # radar_done missing chapter_id/input_sha256 fails
        ql_r = copy.deepcopy(_load_jsonl(POS_DIR / "qa_ledger_valid.jsonl")[0])
        ql_r["chapter_id"] = None
        ql_r["input_sha256"] = None
        self.assertTrue(any("QA_LEDGER_STATE_MISSING_CHAPTER_OR_INPUT_SHA" in e for e in validate_qa_ledger_record_invariants(ql_r)))

        # applied_verified missing readback_sha (even level C) + fix_loop_count>0 missing key pair fails
        ql_c = copy.deepcopy(_load_jsonl(POS_DIR / "qa_ledger_valid.jsonl")[1])
        ql_c["blocking_level"] = "C"
        ql_c["readback_sha"] = None
        ql_c["root_issue_id"] = None
        ql_c["candidate_key"] = None
        c_errs = validate_qa_ledger_record_invariants(ql_c)
        self.assertIn("QA_LEDGER_APPLIED_VERIFIED_MISSING_READBACK_SHA", c_errs)
        self.assertIn("QA_LEDGER_FIX_LOOP_MISSING_KEY_PAIR", c_errs)

        # Release manifest with failed gate + activation=True MUST fail
        rm_bad = copy.deepcopy(_load_json(POS_DIR / "release_manifest_valid.json"))
        rm_bad["gates_verified"]["g5c_helpers_windows"] = "FAIL"
        rm_bad["post_build_qa_report_sha256"] = None
        rm_bad["runtime_release"] = True
        rm_bad["runtime_activation_authorized"] = True
        rm_errs = validate_release_manifest_invariants(rm_bad)
        self.assertTrue(any("RELEASE_MANIFEST_GATE_NOT_PASSED:g5c_helpers_windows" in e for e in rm_errs), rm_errs)
        self.assertIn("RELEASE_MANIFEST_MISSING_QA_REPORT_SHA", rm_errs)

        # Release manifest with all gates PASS + QA SHA present but missing A56 receipt when flag enabled MUST fail
        rm_no_a56 = copy.deepcopy(_load_json(POS_DIR / "release_manifest_valid.json"))
        rm_no_a56["gates_verified"] = {
            "g5b_tbl_fixture": "PASS",
            "g5c_helpers_windows": "PASS",
            "g5d_product_root_e2e": "PASS",
            "a55_blind_context_qa": "PASS",
        }
        rm_no_a56["post_build_qa_report_sha256"] = "a" * 64
        rm_no_a56["migration_allowed"] = True
        a56_errs = validate_release_manifest_invariants(rm_no_a56)
        self.assertIn("RELEASE_MANIFEST_MISSING_A56_RECEIPT_REF", a56_errs)
        self.assertIn("RELEASE_MANIFEST_MISSING_A56_RECEIPT_SHA", a56_errs)

        # Release / migration activation in WORKSPACE requires candidate_release, and omitted releasable_chapters is rejected
        ws_mig = copy.deepcopy(_load_json(NWU_ROOT / "WORKSPACE.json"))
        ws_mig["gates"]["tbl_fixture_g5b_passed"] = True
        ws_mig["gates"]["product_root_e2e_g5d_passed"] = True
        ws_mig["gates"]["final_independent_qa_a55_passed"] = True
        ws_mig["gates"]["migration_allowed"] = True
        ws_mig["release"]["candidate_release"] = None
        self.assertIn("WORKSPACE_MISSING_CANDIDATE_RELEASE", validate_workspace_invariants(ws_mig))

        bs_omit = copy.deepcopy(_load_json(POS_DIR / "batch_state_valid.json"))
        bs_omit["releasable_chapters"] = [1]  # omits active non-hold chapter 2
        self.assertTrue(
            any("BATCH_STATE_RELEASABLE_MISMATCH" in e for e in validate_batch_state_invariants(bs_omit))
        )

    def test_windows_case_collision_paths_workspace_and_strict_csv_negatives(self):
        # Case-insensitive dir collision on Windows
        ab_case = copy.deepcopy(_load_json(POS_DIR / "active_batches_disjoint.json"))
        ab_case["active_batches"][1]["batch_id"] = "ed_main__c201_400"
        ab_case["active_batches"][1]["canonical_dir"] = "batches/ed_main__c201_400"
        ab_case["active_batches"][1]["reserved_range"] = {"start": 401, "end": 600}
        self.assertTrue(any("ACTIVE_BATCH_DUPLICATE_CANONICAL_DIR" in e for e in validate_active_batches_invariants(ab_case)))

        # Path traversal & Windows reserved device names
        self.assertFalse(is_safe_id("CON"))
        self.assertFalse(is_safe_id("a..b"))
        self.assertFalse(is_safe_relative_path("../other"))
        self.assertFalse(is_safe_relative_path("batches/NUL/out.txt"))
        tr_bad = copy.deepcopy(_load_json(POS_DIR / "task_result_valid.json"))
        tr_bad["staging_outputs"][0]["path"] = "../other"
        self.assertTrue(any("PATTERN_MISMATCH" in e for e in validate_json_schema(tr_bad, load_schema(SCHEMAS_DIR, "TASK_RESULT.schema.json"))))
        self.assertTrue(any("TASK_RESULT_UNSAFE_STAGING_PATH" in e for e in validate_task_result_invariants(tr_bad)))

        # Workspace duplicate ZIP members & activating migration without approved manifest rejected
        ws_bad = copy.deepcopy(_load_json(NWU_ROOT / "WORKSPACE.json"))
        ws_bad["external_translation_lane"]["input_zip_members"] = ["STYLE.yaml", "STYLE.yaml", "STYLE.yaml"]
        self.assertTrue(any("UNIQUE_ITEMS" in e for e in validate_json_schema(ws_bad, load_schema(SCHEMAS_DIR, "WORKSPACE.schema.json"))))
        self.assertTrue(any("WORKSPACE_INVALID_W2_ZIP_MEMBERS" in e for e in validate_workspace_invariants(ws_bad)))

        ws_unapproved = copy.deepcopy(_load_json(NWU_ROOT / "WORKSPACE.json"))
        ws_unapproved["gates"]["final_independent_qa_a55_passed"] = True
        ws_unapproved["gates"]["migration_allowed"] = True
        cand_ver = str(ws_unapproved["release"]["candidate_release"])
        with tempfile.TemporaryDirectory() as tmp_unapp:
            unapp_root = Path(tmp_unapp)
            man_dir = unapp_root / "releases" / cand_ver
            man_dir.mkdir(parents=True, exist_ok=True)
            rcpt_rel = f"releases/{cand_ver}/RELEASE_ACCEPTANCE_RECEIPT.md"
            rcpt_bytes = b"# Synthetic Acceptance Receipt\n"
            (unapp_root / rcpt_rel).write_bytes(rcpt_bytes)
            unapp_man = copy.deepcopy(_load_json(POS_DIR / "release_manifest_valid.json"))
            unapp_man["version"] = cand_ver
            unapp_man["acceptance_receipt_ref"] = rcpt_rel
            unapp_man["acceptance_receipt_sha256"] = hashlib.sha256(rcpt_bytes).hexdigest()
            unapp_man["gates_verified"]["a55_blind_context_qa"] = "FAIL"
            unapp_man["migration_allowed"] = False
            (man_dir / "RELEASE_MANIFEST.json").write_text(json.dumps(unapp_man), encoding="utf-8")
            errs_unapp = validate_workspace_invariants(ws_unapproved, workspace_root=unapp_root)
            self.assertTrue(
                any("WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:a55='FAIL'" in e for e in errs_unapp),
                errs_unapp,
            )

        # Strict CSV unclosed quote + NUL posted path + CLOSED issue missing evidence
        cm_unclosed = (
            "canonical_chapter,physical_index,logical_index,publish_index,edition_id,title,status,posted,posted_reader_relpath,chapter_byte_sha256,notes\n"
            '241,241,241,241,ed_main,Ch 241,NORMAL,false,,,"unfinished\n'
        )
        self.assertTrue(any("CHAPTER_MAP_CSV_PARSE_ERROR" in e for e in validate_chapter_map_csv(cm_unclosed)))
        cm_nul = (
            "canonical_chapter,physical_index,logical_index,publish_index,edition_id,title,status,posted,posted_reader_relpath,chapter_byte_sha256,notes\n"
            f"241,241,241,241,ed_main,Ch 241,NORMAL,true,NUL,{'a'*64},Bad device\n"
        )
        self.assertTrue(any("CHAPTER_MAP_POSTED_INVALID_RELPATH" in e for e in validate_chapter_map_csv(cm_nul)))

        iss_bad = (
            "issue_id,stage,root_cause_type,owner_job,consumer,status,rule_or_guard_ref,summary,created_at,updated_at\n"
            "ISS_BAD,W4,MISSING_RULE,JOB2_TERMINOLOGY,   ,CLOSED,,,,\n"
        )
        i_errs = validate_issues_lessons_csv(iss_bad)
        self.assertTrue(any("ISSUES_CSV_MISSING_CONSUMER" in e for e in i_errs), i_errs)
        self.assertTrue(any("ISSUES_CSV_CLOSED_MISSING_RULE_REF" in e for e in i_errs), i_errs)
        self.assertTrue(any("ISSUES_CSV_INVALID_CREATED_AT" in e for e in i_errs), i_errs)

    def test_core_allowlist_purity_and_stdlib_only_imports(self):
        # Scan STRICTLY the Core allowlist + novels/_template/ (never user novels/<id>/).
        core_targets = [
            NWU_ROOT / "AGENTS.md",
            NWU_ROOT / "CLAUDE.md",
            NWU_ROOT / "nwu.py",
            NWU_ROOT / "START_HERE.md",
            NWU_ROOT / "UPGRADE.md",
            NWU_ROOT / "CHANGELOG.md",
            NWU_ROOT / "pyproject.toml",
            NWU_ROOT / "WORKSPACE.json",
            NWU_ROOT / "assets",
            NWU_ROOT / "presets",
            NWU_ROOT / ".agents",
            NWU_ROOT / "capabilities",
            NWU_ROOT / "workflow",
            NWU_ROOT / "shared",
            NWU_ROOT / "novels" / "_template",
        ]
        prohibited = [
            r"(?<![A-Za-z0-9_])[A-Za-z]:[/\\](?!\])",
            r"\bK\s*=\s*5\b",
            r"6/10/12/28",
            r"W3_TRANSLATION",
            r"JOB3\s+TRANSLATE",
            r"\[\[FILL:",
            r"\bTODO\b",
            r"\bTBD\b",
        ]
        files_to_scan: list[Path] = []
        for t in core_targets:
            if t.is_file():
                files_to_scan.append(t)
            elif t.is_dir():
                for p in t.rglob("*"):
                    if not p.is_file() or "__pycache__" in p.parts or p.name == ".gitkeep":
                        continue
                    rel_parts = p.relative_to(NWU_ROOT).parts
                    if (
                        len(rel_parts) >= 3
                        and rel_parts[0] == "shared"
                        and rel_parts[1] == "system_patches"
                        and (rel_parts[2] in {"pending", "backups", "applied", ".system.lock", ".active_helpers.json"})
                    ):
                        continue
                    files_to_scan.append(p)

        for p in files_to_scan:
            if p.name == Path(__file__).name or p.name == "validate_schemas.py":
                # Skip regex-definition files; validate their AST imports below.
                pass
            elif p.suffix in {".md", ".json", ".jsonl", ".csv", ".yaml", ".txt", ".py"}:
                txt = _read_raw_utf8(p)
                for pat in prohibited:
                    self.assertIsNone(re.search(pat, txt), f"Prohibited {pat} in {p.relative_to(NWU_ROOT)}")

            # Verify 100% Python stdlib-only imports across all Core .py files
            if p.suffix == ".py":
                tree = ast.parse(_read_raw_utf8(p), filename=str(p))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            top = alias.name.split(".")[0]
                            self.assertTrue(
                                top in sys.stdlib_module_names or top == "workflow",
                                f"Non-stdlib import '{alias.name}' in {p.relative_to(NWU_ROOT)}",
                            )
                    elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                        top = node.module.split(".")[0]
                        self.assertTrue(
                            top in sys.stdlib_module_names or top == "workflow",
                            f"Non-stdlib import '{node.module}' in {p.relative_to(NWU_ROOT)}",
                        )


class TestV101NovelProfileOptionalFields(unittest.TestCase):
    def test_post_w4_mode_and_export_profile_validation(self) -> None:
        schema = load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json")
        base_doc = json.loads((NWU_ROOT / "novels" / "_template" / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
        base_doc["novel_id"] = "TEST_V101"
        base_doc["display_title"] = "Test Novel"
        base_doc["post_w4_mode"] = "fast_publish_after_w4"
        base_doc["export_profile"] = {
            "publish_format": "epub",
            "full_reader_format": "markdown",
            "source_input_format": "docx",
        }
        self.assertEqual(validate_json_schema(base_doc, schema), [])
        self.assertEqual(validate_novel_profile_invariants(base_doc), [])

        bad_doc = json.loads(json.dumps(base_doc))
        bad_doc["post_w4_mode"] = "skip_everything"
        self.assertTrue(validate_json_schema(bad_doc, schema))

        bad_fmt = json.loads(json.dumps(base_doc))
        bad_fmt["export_profile"]["publish_format"] = "pdf_invalid"
        self.assertTrue(validate_json_schema(bad_fmt, schema))

    def test_v102_hybrid_genre_mixins_and_pyproject_metadata_parity(self) -> None:
        import tomllib

        schema = load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json")
        # 1. Backward compatibility: legacy profile lacking primary_genre & secondary_mixins MUST PASS
        legacy_doc = _load_json(POS_DIR / "novel_profile_lf.json")
        self.assertNotIn("primary_genre", legacy_doc)
        self.assertNotIn("secondary_mixins", legacy_doc)
        self.assertEqual(validate_json_schema(legacy_doc, schema), [])
        self.assertEqual(validate_novel_profile_invariants(legacy_doc), [])

        # 2. Valid 1 primary_genre + 0, 1, or 2 distinct secondary_mixins PASS
        for mixins in ([], ["game_fanfic_system"], ["game_fanfic_system", "mystery_forensic_crime"]):
            ok_doc = copy.deepcopy(legacy_doc)
            ok_doc["primary_genre"] = "xianxia_cultivation"
            if mixins:
                ok_doc["secondary_mixins"] = mixins
            self.assertEqual(validate_json_schema(ok_doc, schema), [], mixins)
            self.assertEqual(validate_novel_profile_invariants(ok_doc), [], mixins)

        # 3. > 2 secondary_mixins MUST FAIL both schema & invariants
        too_many = copy.deepcopy(legacy_doc)
        too_many["primary_genre"] = "xianxia_cultivation"
        too_many["secondary_mixins"] = ["game_fanfic_system", "mystery_forensic_crime", "historical_scitech"]
        self.assertTrue(any("MAX_ITEMS" in e for e in validate_json_schema(too_many, schema)))
        self.assertIn("NOVEL_PROFILE_TOO_MANY_SECONDARY_MIXINS", validate_novel_profile_invariants(too_many))

        # 4. secondary_mixins duplicating primary_genre (case-insensitive) MUST FAIL
        dup_primary = copy.deepcopy(legacy_doc)
        dup_primary["primary_genre"] = "xianxia_cultivation"
        dup_primary["secondary_mixins"] = ["xianxia_cultivation"]
        self.assertTrue(
            any("NOVEL_PROFILE_MIXIN_DUPLICATES_PRIMARY_GENRE" in e for e in validate_novel_profile_invariants(dup_primary))
        )
        dup_primary_ci = copy.deepcopy(legacy_doc)
        dup_primary_ci["primary_genre"] = "xianxia_cultivation"
        dup_primary_ci["secondary_mixins"] = ["XIANXIA_CULTIVATION"]
        self.assertTrue(
            any("NOVEL_PROFILE_MIXIN_DUPLICATES_PRIMARY_GENRE" in e for e in validate_novel_profile_invariants(dup_primary_ci))
        )

        # 5. Duplicate elements inside secondary_mixins MUST FAIL
        dup_inner = copy.deepcopy(legacy_doc)
        dup_inner["primary_genre"] = "xianxia_cultivation"
        dup_inner["secondary_mixins"] = ["game_fanfic_system", "game_fanfic_system"]
        self.assertTrue(any("UNIQUE_ITEMS" in e for e in validate_json_schema(dup_inner, schema)))
        self.assertTrue(
            any("NOVEL_PROFILE_DUPLICATE_SECONDARY_MIXIN" in e for e in validate_novel_profile_invariants(dup_inner))
        )

        # 6. Non-empty secondary_mixins without primary_genre MUST FAIL
        no_primary = copy.deepcopy(legacy_doc)
        no_primary["secondary_mixins"] = ["game_fanfic_system"]
        self.assertIn("NOVEL_PROFILE_MIXINS_REQUIRE_PRIMARY_GENRE", validate_novel_profile_invariants(no_primary))

        # 7. pyproject.toml stdlib-only & AGPL-3.0-only metadata parity with WORKSPACE.json
        pyp = tomllib.loads((NWU_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        proj = pyp.get("project", {})
        self.assertEqual(proj.get("dependencies"), [])
        self.assertEqual(proj.get("license"), "AGPL-3.0-only")
        ws_doc = _load_json(NWU_ROOT / "WORKSPACE.json")
        self.assertEqual(f"v{proj.get('version')}", ws_doc["release"]["active_version"])


class TestStrictJsonAndReleaseContainment(unittest.TestCase):
    def test_strict_json_loads_rejects_duplicate_keys_and_typed_bool_int_equality(self) -> None:
        with self.assertRaises(ValueError):
            strict_json_loads('{"a": 1, "a": 2}')
        with self.assertRaises(ValueError):
            strict_json_loads('{"nested": {"k": true, "k": false}}')
        for bad_const in ("NaN", "Infinity", "-Infinity", "1e400"):
            with self.assertRaises(ValueError):
                strict_json_loads(bad_const)

        # const / enum / uniqueItems must distinguish bool vs int (True != 1, False != 0) while preserving 1 == 1.0
        self.assertEqual(validate_json_schema(1.0, {"const": 1}), [])
        self.assertTrue(validate_json_schema(True, {"const": 1}))
        self.assertTrue(validate_json_schema(1, {"const": True}))
        self.assertTrue(validate_json_schema(True, {"enum": [0, 1]}))
        self.assertEqual(validate_json_schema([1, True], {"type": "array", "uniqueItems": True}), [])
        self.assertTrue(validate_json_schema([True, True], {"type": "array", "uniqueItems": True}))

    def test_workspace_release_manifest_fail_closed_and_schema_validation(self) -> None:
        ws_base = _load_json(NWU_ROOT / "WORKSPACE.json")
        ws_bad_rdir = copy.deepcopy(ws_base)
        ws_bad_rdir["release"]["releases_dir"] = "../outside"
        self.assertIn("WORKSPACE_INVALID_RELEASES_DIR:'../outside'", validate_workspace_invariants(ws_bad_rdir))

        ws_bad_cand = copy.deepcopy(ws_base)
        ws_bad_cand["release"]["candidate_release"] = "../v1.0"
        self.assertIn("WORKSPACE_INVALID_CANDIDATE_RELEASE:'../v1.0'", validate_workspace_invariants(ws_bad_cand))

        with tempfile.TemporaryDirectory() as tmp_ws:
            root = Path(tmp_ws)
            man_dir = root / "releases" / "v1.0.1"
            man_dir.mkdir(parents=True, exist_ok=True)
            rcpt_rel = "releases/v1.0.1/RELEASE_ACCEPTANCE_RECEIPT.md"
            rcpt_bytes = b"# Synthetic Acceptance Receipt\n"
            (root / rcpt_rel).write_bytes(rcpt_bytes)
            rcpt_sha = hashlib.sha256(rcpt_bytes).hexdigest()
            ws_test = copy.deepcopy(ws_base)
            ws_test["release"]["candidate_release"] = "v1.0.1"

            # String "false" instead of boolean must fail schema + invariant flag type checks specifically
            man_str_flag = copy.deepcopy(_load_json(POS_DIR / "release_manifest_valid.json"))
            man_str_flag["version"] = "v1.0.1"
            man_str_flag["acceptance_receipt_ref"] = rcpt_rel
            man_str_flag["acceptance_receipt_sha256"] = rcpt_sha
            man_str_flag["migration_allowed"] = "false"
            (man_dir / "RELEASE_MANIFEST.json").write_text(json.dumps(man_str_flag), encoding="utf-8")
            errs_str = validate_workspace_invariants(ws_test, workspace_root=root)
            self.assertTrue(any("RELEASE_MANIFEST_INVALID_FLAG_TYPE:migration_allowed" in e for e in errs_str), errs_str)

            # Schema-invalid extra key must be caught specifically inside validate_workspace_invariants
            man_extra = copy.deepcopy(_load_json(POS_DIR / "release_manifest_valid.json"))
            man_extra["version"] = "v1.0.1"
            man_extra["acceptance_receipt_ref"] = rcpt_rel
            man_extra["acceptance_receipt_sha256"] = rcpt_sha
            man_extra["unexpected_field"] = 123
            (man_dir / "RELEASE_MANIFEST.json").write_text(json.dumps(man_extra), encoding="utf-8")
            errs_extra = validate_workspace_invariants(ws_test, workspace_root=root)
            self.assertTrue(any("WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:schema:" in e for e in errs_extra), errs_extra)

            # Null core_files & gates_verified must fail with diagnostics (no uncaught TypeError/AttributeError)
            man_null = copy.deepcopy(_load_json(POS_DIR / "release_manifest_valid.json"))
            man_null["version"] = "v1.0.1"
            man_null["core_files"] = None
            man_null["gates_verified"] = None
            inv_null = validate_release_manifest_invariants(man_null)
            self.assertIn("RELEASE_MANIFEST_INVALID_CORE_FILES", inv_null)
            self.assertIn("RELEASE_MANIFEST_INVALID_GATES_VERIFIED", inv_null)
            (man_dir / "RELEASE_MANIFEST.json").write_text(json.dumps(man_null), encoding="utf-8")
            errs_null = validate_workspace_invariants(ws_test, workspace_root=root)
            self.assertTrue(any("RELEASE_MANIFEST_INVALID_CORE_FILES" in e for e in errs_null), errs_null)

            # Unhashable non-string gates_verified.a55_blind_context_qa ([]) must return errors cleanly without TypeError
            man_unhash = copy.deepcopy(_load_json(POS_DIR / "release_manifest_valid.json"))
            man_unhash["version"] = "v1.0.1"
            man_unhash["runtime_release"] = True
            man_unhash["gates_verified"]["a55_blind_context_qa"] = []
            inv_unhash = validate_release_manifest_invariants(man_unhash)
            self.assertTrue(any("RELEASE_MANIFEST_A55_NOT_PASSED" in e for e in inv_unhash), inv_unhash)
            (man_dir / "RELEASE_MANIFEST.json").write_text(json.dumps(man_unhash), encoding="utf-8")
            errs_unhash = validate_workspace_invariants(ws_test, workspace_root=root)
            self.assertTrue(any("WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:a55=[]" in e for e in errs_unhash), errs_unhash)


class TestV110SchemasW3DirectAndAdoptionInvariants(unittest.TestCase):
    """Schema & invariant proofs for NWU v1.1.0 W3_DIRECT, ADOPTED_EXTERNAL_POSTED, and preset snapshot fields."""

    def test_v110_batch_state_w3_direct_and_task_result_schemas(self) -> None:
        bs_schema = load_schema(SCHEMAS_DIR, "BATCH_STATE.schema.json")
        bs = copy.deepcopy(_load_json(POS_DIR / "batch_state_valid.json"))
        # Legacy v1.0.4 batch_state without any v1.1.0 optional fields MUST remain 100% valid
        self.assertEqual(validate_json_schema(bs, bs_schema), [])
        self.assertEqual(validate_batch_state_invariants(bs), [])

        # W3_DIRECT Lane B populated fields MUST pass cleanly
        bs["stage"] = "W3_DIRECT"
        bs["w3_lane"] = "agent_direct"
        bs["w3_lane_generation"] = 2
        bs["raw0_origin"] = "w3_direct"
        bs["w3_merged_raw0_sha"] = "a" * 64
        bs["w3_translator_sessions"] = ["S_W3_01"]
        bs["w3_contamination_flag"] = "CLEAN"
        bs["w3_chunks"] = [
            {
                "chunk_id": "chunk_001a",
                "chapters": [1],
                "is_subchunk": True,
                "subchunk_index": 0,
                "subchunk_total": 2,
                "cjk_chars": 4100,
                "status": "validated",
                "attempt_id": 1,
                "lane_generation": 2,
                "execution_mode": "sequential",
                "source_slice_relpath": "staging/w3_chunks/sources/chunk_001a_g2.src.txt",
                "source_slice_sha256": "b" * 64,
                "input_pack_sha256": "c" * 64,
                "output_relpath": "staging/w3_chunks/chunk_001a_g2_a1.txt",
                "output_sha256": "d" * 64,
                "newterms_relpath": None,
                "newterms_sha256": None,
                "task_result_relpath": "staging/w3_chunks/chunk_001a.g2.a1.task_result.json",
                "worker_session_ref": "S_W3_01",
                "feedback_emitted": False,
                "metrics": {"ratio": 3.12},
                "updated_at": "2026-12-07T00:00:00Z",
            }
        ]
        self.assertEqual(validate_json_schema(bs, bs_schema), [])
        self.assertEqual(validate_batch_state_invariants(bs), [])

        # Banned legacy stage token W3_TRANSLATION MUST fail schema validation
        bs_bad = copy.deepcopy(bs)
        bs_bad["stage"] = "W3_TRANSLATION"
        self.assertTrue(validate_json_schema(bs_bad, bs_schema))

        # TASK_RESULT w3-chunk-translator role + integer attempt_id / w3_lane_generation
        tr_schema = load_schema(SCHEMAS_DIR, "TASK_RESULT.schema.json")
        tr_ok = {
            "schema_version": 1,
            "work_order_id": "WO_W3_01",
            "role": "w3-chunk-translator",
            "status": "DONE",
            "staging_outputs": [{"path": "staging/w3_chunks/chunk_001a_g2_a1.txt", "sha256": "d" * 64}],
            "summary_lines": 4,
            "blocking_count": 0,
            "non_blocking_count": 0,
            "escalate_reason": None,
            "w3_lane_generation": 2,
            "attempt_id": 1,
            "chunk_id": "chunk_001a",
            "input_pack_sha256": "c" * 64,
        }
        self.assertEqual(validate_json_schema(tr_ok, tr_schema), [])

    def test_v110_adopted_external_posted_and_novel_profile_effective_config(self) -> None:
        # ADOPTED_EXTERNAL_POSTED allows empty posted_reader_relpath & chapter_byte_sha256 with adopted_external: proof
        hdr = "canonical_chapter,physical_index,logical_index,publish_index,edition_id,title,status,posted,posted_reader_relpath,chapter_byte_sha256,notes\n"
        csv_ok = (
            hdr
            + "1,1,1,1,default,第1章 一,ADOPTED_EXTERNAL_POSTED,true,,,adopted_external:hako_live_2026\n"
            + "2,2,2,2,default,第2章 二,NORMAL,false,,,pending\n"
            + "3,3,3,3,default,第3章 三,ADOPTED_EXTERNAL_POSTED,true,,,adopted_external:hako_live_2026\n"
        )
        self.assertEqual(validate_chapter_map_csv(csv_ok), [])

        # ADOPTED_EXTERNAL_POSTED with posted=false OR missing adopted_external: note MUST fail
        csv_bad_posted = hdr + "1,1,1,1,default,第1章 一,ADOPTED_EXTERNAL_POSTED,false,,,adopted_external:proof\n"
        self.assertTrue(validate_chapter_map_csv(csv_bad_posted))

        csv_bad_note = hdr + "1,1,1,1,default,第1章 一,ADOPTED_EXTERNAL_POSTED,true,,,no_prefix\n"
        self.assertTrue(validate_chapter_map_csv(csv_bad_note))

        # NOVEL_PROFILE optional default_w3_lane, preset_snapshot_sha256, effective_config
        np_schema = load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json")
        prof = copy.deepcopy(_load_json(POS_DIR / "novel_profile_lf.json"))
        prof["default_w3_lane"] = "agent_direct"
        prof["preset_snapshot_sha256"] = "e" * 64
        prof["effective_config"] = {
            "seeded_from": {
                "primary_genre": "xianxia_cultivation",
                "secondary_mixins": [],
                "preset_origin": "tracked",
                "preset_release_version": "v1.1.0",
                "preset_snapshot_sha256": "e" * 64,
                "baseline_mode": "init_seeded",
                "seeded_files": [
                    {
                        "slug": "xianxia_cultivation",
                        "origin": "tracked",
                        "relpath": "presets/genres/xianxia_cultivation.md",
                        "sha256": "f" * 64,
                    }
                ],
            },
            "zh_hygiene_max_line_chars": 200,
            "dialogue_openers": ["“", "「"],
            "noise_line_patterns": ["^求月票"],
            "future_batch_overrides": {"note": "future_only"},
        }
        self.assertEqual(validate_json_schema(prof, np_schema), [])
        self.assertEqual(validate_novel_profile_invariants(prof), [])

        # Workspace keeps external_translation_lane AND adds direct_translation_lane + W3_DIRECT + 6 core skills
        ws_doc = _load_json(NWU_ROOT / "WORKSPACE.json")
        self.assertIn("external_translation_lane", ws_doc)
        self.assertIn("direct_translation_lane", ws_doc)
        self.assertIn("W3_DIRECT", ws_doc["stages"])
        self.assertIn(".agents/skills/nwu-direct-translate/SKILL.md", ws_doc["core_skills"])
        self.assertEqual(len(ws_doc["core_skills"]), 6)


if __name__ == "__main__":
    unittest.main()
