"""Unit tests for WP_AUTHORITY schemas, live templates, and synthetic positive/negative fixtures."""

from __future__ import annotations

import ast
import copy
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
    validate_batch_glossary_invariants,
    validate_batch_state_invariants,
    validate_chapter_map_csv,
    validate_json_schema,
    validate_novel_profile_invariants,
    validate_release_manifest_invariants,
    validate_style_yaml,
    validate_system_versions_invariants,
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


def _valid_release_manifest() -> dict:
    return {
        "schema_version": 1,
        "version": "v1.6.0",
        "candidate_commit": "ce5d7b5",
        "generated_at": "2026-12-16T00:00:00Z",
        "core_files": {
            "AGENTS.md": {
                "sha256": "a" * 64,
                "bytes": 9935,
            }
        },
    }



class TestV2Projection(unittest.TestCase):
    def test_arc_legacy_and_chapter_edition(self):
        from workflow.helpers.terms import project, term_issues
        row = dict(canonical_id="F", source="Flora", target="Rose", category="entity.character",
                   decision_status="approved", scope="arc")
        self.assertEqual(project([row],"s",[3]), [row])  # v1 had no mandatory range
        self.assertTrue(list(term_issues(dict(terms=[row]), {"s"})))
        row.update(scope="chapter", uses=[dict(edition_id="s", from_chapter=3, through_chapter=3, target="Rosa")])
        self.assertEqual(list(term_issues(dict(terms=[row]), {"s","alt"})), [])
        self.assertEqual(project([row],"s",[4]), [])
        self.assertEqual(project([row],"alt",[3]), [])
        self.assertEqual(project([row],"s",[3])[0]["target"], "Rosa")
        self.assertEqual(project([row],"s",[3,4])[0]["decision_status"], "branch_c_watchlist")
        self.assertEqual(row["target"], "Rose")

    def test_relation_cutover_and_pin(self):
        import tempfile, json
        from pathlib import Path
        from workflow.helpers.terms import relations_for
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            rel = dict(id="R", from_ch=198, through_ch=198, pin=True,
                       **{"from":{"triggers":["Ann"]}, "to":{"triggers":["Joe"]}})
            doc = dict(schema_version=1, novel_id=d.name, relations=[rel, dict(rel,id="S",from_ch=199,through_ch=None)])
            (d/"CAST_RELATIONS.json").write_text(json.dumps(doc) + " "*4100,encoding="utf-8")
            for chapter, key in ((198,"R"),(199,"S")):
                self.assertEqual([x["id"] for x in relations_for(d,[],"main",[chapter])], [key])


class TestLiveRepoSchemasAndTemplates(unittest.TestCase):
    def test_all_supported_schemas_present_and_parseable(self):
        expected = {
            "WORKSPACE.schema.json",
            "NOVEL_PROFILE.schema.json",
            "BATCH_STATE.schema.json",
            "MASTER_GLOSSARY.schema.json",
            "MASTER_GLOSSARY.v2.schema.json",
            "CAST_RELATIONS.schema.json",
            "BATCH_GLOSSARY.schema.json",
            "NEGATIVE_KEEP.schema.json",
            "SYSTEM_VERSIONS.schema.json",
            "RELEASE_MANIFEST.schema.json",
            "WORKSPACE.v2.schema.json",
            "NOVEL_PROFILE.v2.schema.json",
        }
        retired = {
            "QA_LEDGER.schema.json",
            "QA_LEDGER.v2.schema.json",
            "TASK_RESULT.schema.json",
            "BATCH_STATE.v2.schema.json",
        }
        actual = {p.name for p in SCHEMAS_DIR.glob("*.schema.json")}
        self.assertEqual(actual, expected)
        self.assertEqual(actual & retired, set())
        for name in expected:
            doc = load_schema(SCHEMAS_DIR, name)
            self.assertIn("$schema", doc)
            self.assertIn("type", doc)

        # Verify loader selection matches schema_version for v1/v2 schemas and unified BATCH_STATE.
        self.assertTrue(
            load_schema(SCHEMAS_DIR, "WORKSPACE.schema.json", document={"schema_version": 2})["$id"].endswith(
                "WORKSPACE.v2.schema.json"
            )
        )
        self.assertTrue(
            load_schema(SCHEMAS_DIR, "WORKSPACE.schema.json", document={"schema_version": 1})["$id"].endswith(
                "WORKSPACE.schema.json"
            )
        )
        self.assertTrue(
            load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json", document={"schema_version": 2})["$id"].endswith(
                "NOVEL_PROFILE.v2.schema.json"
            )
        )
        self.assertTrue(
            load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json", document={"schema_version": 1})["$id"].endswith(
                "NOVEL_PROFILE.schema.json"
            )
        )
        self.assertTrue(
            load_schema(SCHEMAS_DIR, "BATCH_STATE.schema.json", document={"schema_version": 2})["$id"].endswith(
                "BATCH_STATE.schema.json"
            )
        )

    def test_live_workspace_and_system_versions_valid(self):
        ws = _load_json(NWU_ROOT / "WORKSPACE.json")
        ws_schema = load_schema(SCHEMAS_DIR, "WORKSPACE.schema.json", document=ws)
        self.assertEqual(validate_json_schema(ws, ws_schema), [])
        self.assertEqual(validate_workspace_invariants(ws, workspace_root=NWU_ROOT), [])

        sv_doc = _load_json(NWU_ROOT / "shared" / "system_patches" / "SYSTEM_VERSIONS.json")
        sv_schema = load_schema(SCHEMAS_DIR, "SYSTEM_VERSIONS.schema.json")
        self.assertEqual(validate_json_schema(sv_doc, sv_schema), [])
        self.assertEqual(validate_system_versions_invariants(sv_doc), [])

    def test_live_novel_template_files_valid(self):
        tpl = NWU_ROOT / "novels" / "_template"
        np_doc = _load_json(tpl / "NOVEL_PROFILE.json")
        np_schema = load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json", document=np_doc)
        self.assertEqual(validate_json_schema(np_doc, np_schema), [])
        self.assertEqual(validate_novel_profile_invariants(np_doc), [])


        self.assertEqual(
            validate_json_schema(
                _load_json(tpl / "MASTER_GLOSSARY.json"),
                load_schema(SCHEMAS_DIR, "MASTER_GLOSSARY.schema.json", _load_json(tpl / "MASTER_GLOSSARY.json")),
            ),
            [],
        )
        nk_schema = load_schema(SCHEMAS_DIR, "NEGATIVE_KEEP.schema.json")
        for rec in _load_jsonl(tpl / "NEGATIVE_KEEP.jsonl"):
            self.assertEqual(validate_json_schema(rec, nk_schema), [])
        self.assertEqual(validate_chapter_map_csv(_read_raw_utf8(tpl / "CHAPTER_MAP.csv")), [])



class TestPositiveSyntheticFixtures(unittest.TestCase):
    def test_novel_profiles_positive(self):
        for fname in ("novel_profile_lf.json", "novel_profile_crlf_gb18030.json"):
            doc = _load_json(POS_DIR / fname)
            schema = load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json", document=doc)
            self.assertEqual(validate_json_schema(doc, schema), [], fname)
            self.assertEqual(validate_novel_profile_invariants(doc), [], fname)


    def test_batch_state_positive(self):
        schema = load_schema(SCHEMAS_DIR, "BATCH_STATE.schema.json")
        doc = _load_json(POS_DIR / "batch_state_valid.json")
        self.assertEqual(validate_json_schema(doc, schema), [])
        self.assertEqual(validate_batch_state_invariants(doc, live_master_sha=doc["master_sha256"]), [])

        # Minimal current BATCH_STATE (schema_version 2/3) with unfinished work & holds only.
        for ver in (2, 3):
            minimal_bs = {
                "schema_version": ver,
                "novel_id": "SYNTH_ALPHA",
                "batch_id": "C001_005",
                "edition_id": "ed_main",
                "chapter_range": {"start": 1, "end": 5},
                "active_chapters": [1, 2, 3, 4, 5],
                "stage": "W4",
                "w3_chunks": [
                    {"chunk_id": "chunk_001", "chapters": [1, 2], "status": "validated"},
                    {"chunk_id": "chunk_002", "chapters": [3, 4, 5], "status": "pending"},
                ],
            }
            self.assertEqual(validate_json_schema(minimal_bs, schema), [], ver)
            self.assertEqual(validate_batch_state_invariants(minimal_bs), [], ver)

    def test_master_and_batch_glossary_positive(self):
        m_schema = load_schema(SCHEMAS_DIR, "MASTER_GLOSSARY.schema.json")
        b_schema = load_schema(SCHEMAS_DIR, "BATCH_GLOSSARY.schema.json")
        self.assertEqual(validate_json_schema(_load_json(POS_DIR / "master_glossary_valid.json"), m_schema), [])
        bg_doc = _load_json(POS_DIR / "batch_glossary_valid.json")
        self.assertEqual(validate_json_schema(bg_doc, b_schema), [])
        self.assertEqual(validate_batch_glossary_invariants(bg_doc), [])

    def test_style_yaml_positive(self):
        self.assertEqual(validate_style_yaml(_read_raw_utf8(POS_DIR / "style_valid.yaml")), [])

    def test_negative_keep_positive(self):
        nk_schema = load_schema(SCHEMAS_DIR, "NEGATIVE_KEEP.schema.json")
        for rec in _load_jsonl(POS_DIR / "negative_keep_valid.jsonl"):
            self.assertEqual(validate_json_schema(rec, nk_schema), [])

    def test_csv_and_release_manifest_positive(self):
        self.assertEqual(validate_chapter_map_csv(_read_raw_utf8(POS_DIR / "chapter_map_valid.csv")), [])

        # Current 8-column CHAPTER_MAP.csv and multiline quoted cells in both map formats.
        current_cm = (
            "canonical_chapter,physical_index,logical_index,publish_index,edition_id,title,status,notes\n"
            '241,241,241,241,ed_main,"Ch 241\nLine 2",NORMAL,"Multi\nline note"\n'
            "242,242,242,242,ed_main,Ch 242,ADOPTED_EXTERNAL_POSTED,adopted_external:hako_live_2026\n"
        )
        self.assertEqual(validate_chapter_map_csv(current_cm), [])

        multiline_cm_legacy = (
            "canonical_chapter,physical_index,logical_index,publish_index,edition_id,title,status,posted,posted_reader_relpath,chapter_byte_sha256,notes\n"
            '241,241,241,241,ed_main,"Ch 241\nLine 2",NORMAL,false,,,"Multi\nline note"\n'
        )
        self.assertEqual(validate_chapter_map_csv(multiline_cm_legacy), [])

        rm_doc = _valid_release_manifest()
        self.assertEqual(validate_json_schema(rm_doc, load_schema(SCHEMAS_DIR, "RELEASE_MANIFEST.schema.json")), [])
        self.assertEqual(validate_release_manifest_invariants(rm_doc), [])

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
    def test_every_active_negative_fixture_file_fails_with_expected_code(self):
        # Data-driven 100% coverage of every active data-protection fixture under negative/.
        # Retired mechanism fixtures (QA_LEDGER, TASK_RESULT, old BATCH_STATE gate/lineage checks)
        # are excluded so deleting them later never breaks this suite.
        retired_fixtures = {
            "batch_state_unproven_lineage.json",
            "batch_state_style_mutated_after_raw0.json",
            "batch_state_bad_watchlist.json",
            "task_result_invalid_status.json",
            "qa_ledger_self_review_blocking.jsonl",
        }

        def run_neg(fname: str) -> list[str]:
            p = NEG_DIR / fname
            if fname.startswith("master_glossary_"):
                return validate_json_schema(_load_json(p), load_schema(SCHEMAS_DIR, "MASTER_GLOSSARY.schema.json"))
            if fname.startswith("batch_glossary_"):
                doc = _load_json(p)
                return validate_json_schema(doc, load_schema(SCHEMAS_DIR, "BATCH_GLOSSARY.schema.json")) + validate_batch_glossary_invariants(doc)
            if fname.startswith("style_yaml_"):
                return validate_style_yaml(_read_raw_utf8(p))
            if fname.startswith("chapter_map_"):
                return validate_chapter_map_csv(_read_raw_utf8(p))
            if fname.startswith("negative_keep_"):
                errs: list[str] = []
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
            "chapter_map_dup_edition_chapter.csv": "CHAPTER_MAP_DUPLICATE_EDITION_CHAPTER",
            "chapter_map_posted_bad_sha.csv": "CHAPTER_MAP_POSTED_INVALID_SHA",
            "negative_keep_bad_coord.jsonl": "ENUM_MISMATCH",
        }
        actual_files = {
            p.name
            for p in NEG_DIR.iterdir()
            if p.is_file() and p.name.lower() not in {"desktop.ini", "thumbs.db", ".ds_store"}
        }
        self.assertEqual(actual_files - retired_fixtures, set(expected_codes.keys()))
        for fname, code in expected_codes.items():
            with self.subTest(fixture=fname):
                errs = run_neg(fname)
                self.assertTrue(any(code in e for e in errs), f"{fname}: expected {code}, got {errs}")

    def test_hardened_data_protection_invariants(self):
        # 1. WORKSPACE W2 ZIP triplet protection + retired fields rejected by v2 schema.
        ws_live = _load_json(NWU_ROOT / "WORKSPACE.json")
        ws_schema = load_schema(SCHEMAS_DIR, "WORKSPACE.schema.json", document=ws_live)
        self.assertNotIn("gates", ws_live)
        self.assertNotIn("glossary_member_name_tbl_verified", ws_live["external_translation_lane"])
        self.assertNotIn("default_cjk_budget", ws_live["direct_translation_lane"])
        self.assertNotIn("w4_isolation_policy", ws_live["direct_translation_lane"])

        ws_retired_gates = copy.deepcopy(ws_live)
        ws_retired_gates["gates"] = {}
        self.assertTrue(any("ADDITIONAL_PROPERTY_FORBIDDEN" in e and "gates" in e for e in validate_json_schema(ws_retired_gates, ws_schema)))

        ws_retired_tbl = copy.deepcopy(ws_live)
        ws_retired_tbl["external_translation_lane"]["glossary_member_name_tbl_verified"] = True
        self.assertTrue(
            any("ADDITIONAL_PROPERTY_FORBIDDEN" in e and "glossary_member_name_tbl_verified" in e for e in validate_json_schema(ws_retired_tbl, ws_schema))
        )

        ws_retired_budget = copy.deepcopy(ws_live)
        ws_retired_budget["direct_translation_lane"]["default_cjk_budget"] = {"soft_min": 3800, "soft_max": 4500, "hard_split_chapter_cjk": 7500}
        self.assertTrue(
            any("ADDITIONAL_PROPERTY_FORBIDDEN" in e and "default_cjk_budget" in e for e in validate_json_schema(ws_retired_budget, ws_schema))
        )

        ws_retired_iso = copy.deepcopy(ws_live)
        ws_retired_iso["direct_translation_lane"]["w4_isolation_policy"] = "fresh_context_blind_review_mandatory"
        self.assertTrue(
            any("ADDITIONAL_PROPERTY_FORBIDDEN" in e and "w4_isolation_policy" in e for e in validate_json_schema(ws_retired_iso, ws_schema))
        )

        ws_gl = copy.deepcopy(ws_live)
        ws_gl["external_translation_lane"]["input_zip_members"] = ["SOURCE_CLEAN.txt", "GLOSSARY.json", "STYLE.yaml"]
        self.assertTrue(any("ENUM_MISMATCH" in e for e in validate_json_schema(ws_gl, ws_schema)))
        self.assertTrue(any("WORKSPACE_INVALID_W2_ZIP_MEMBERS" in e for e in validate_workspace_invariants(ws_gl)))

        ws_unhashable = copy.deepcopy(ws_live)
        ws_unhashable["external_translation_lane"]["input_zip_members"] = [[], "BATCH_GLOSSARY.json", "STYLE.yaml"]
        self.assertTrue(any("WORKSPACE_INVALID_W2_ZIP_MEMBERS" in e for e in validate_workspace_invariants(ws_unhashable)))

        ws_bad_lane = copy.deepcopy(ws_live)
        ws_bad_lane["external_translation_lane"] = None
        self.assertEqual(validate_workspace_invariants(ws_bad_lane), ["WORKSPACE_INVALID_LANE"])
        self.assertEqual(validate_workspace_invariants("not_an_object"), ["WORKSPACE_NOT_OBJECT"])  # type: ignore[arg-type]

        # 2. RELEASE_MANIFEST & SYSTEM_VERSIONS core-only allowlist and structural safety.
        rm_schema = load_schema(SCHEMAS_DIR, "RELEASE_MANIFEST.schema.json")
        rm_base = _valid_release_manifest()

        rm_empty = copy.deepcopy(rm_base)
        rm_empty["core_files"] = {}
        self.assertIn("RELEASE_MANIFEST_EMPTY_CORE_FILES", validate_release_manifest_invariants(rm_empty))

        rm_priv = copy.deepcopy(rm_base)
        rm_priv["core_files"] = {"novels/SYNTH_ALPHA/SOURCE/ORIGINAL/source.txt": {"sha256": "a" * 64, "bytes": 10}}
        self.assertTrue(any("RELEASE_MANIFEST_NON_CORE_PATH" in e for e in validate_release_manifest_invariants(rm_priv)))

        rm_escape = copy.deepcopy(rm_base)
        rm_escape["core_files"] = {"../outside.py": {"sha256": "a" * 64, "bytes": 10}}
        self.assertTrue(any("PATTERN_MISMATCH" in e for e in validate_json_schema(rm_escape, rm_schema)))
        self.assertTrue(any("RELEASE_MANIFEST_NON_CORE_PATH" in e for e in validate_release_manifest_invariants(rm_escape)))

        rm_null_cf = copy.deepcopy(rm_base)
        rm_null_cf["core_files"] = None
        self.assertIn("RELEASE_MANIFEST_INVALID_CORE_FILES", validate_release_manifest_invariants(rm_null_cf))
        self.assertEqual(validate_release_manifest_invariants("not_an_object"), ["RELEASE_MANIFEST_NOT_OBJECT"])  # type: ignore[arg-type]

        sv_priv = copy.deepcopy(_load_json(NWU_ROOT / "shared" / "system_patches" / "SYSTEM_VERSIONS.json"))
        sv_priv["tracked_files"] = {"novels/SYNTH_ALPHA/MASTER_GLOSSARY.json": {"sha256": "a" * 64, "bytes": 12}}
        self.assertTrue(any("SYSTEM_VERSIONS_NON_CORE_PATH" in e for e in validate_system_versions_invariants(sv_priv)))

        # 3. Trailing dot Windows dir collision & edition_id > 40 chars rejected.
        self.assertFalse(is_safe_id("C201_400."))
        self.assertFalse(is_safe_id("e" * 41, max_edition=True))
        self.assertTrue(is_safe_id("e" * 40, max_edition=True))

        # 4. Case-insensitive duplicate editions in NOVEL_PROFILE.
        np_dup = copy.deepcopy(_load_json(POS_DIR / "novel_profile_crlf_gb18030.json"))
        np_dup["editions"][1]["edition_id"] = "ED_GB"
        self.assertTrue(any("NOVEL_PROFILE_DUPLICATE_EDITION_ID" in e for e in validate_novel_profile_invariants(np_dup)))

        # 5. STYLE NUL rejected, Windows '?' path rejected, impossible calendar date rejected.
        self.assertIn("STYLE_FORBIDDEN_CONTROL_CHAR", validate_style_yaml("translation: |-\n  text\x00text\n"))
        self.assertFalse(is_safe_relative_path("reader?.txt"))
        self.assertTrue(is_safe_relative_path("batches/C001_010/Bản_dịch.txt"))

    def test_master_glossary_negatives(self):
        schema = load_schema(SCHEMAS_DIR, "MASTER_GLOSSARY.schema.json")
        errs_senses = validate_json_schema(_load_json(NEG_DIR / "master_glossary_missing_senses.json"), schema)
        self.assertTrue(any("MIN_ITEMS" in e and "senses" in e for e in errs_senses), errs_senses)

        errs_cat = validate_json_schema(_load_json(NEG_DIR / "master_glossary_dirty_category.json"), schema)
        self.assertTrue(any("PATTERN_MISMATCH" in e and "category" in e for e in errs_cat), errs_cat)

        # Trailing-dot novel_id rejected by schema.
        mg_dot_id = copy.deepcopy(_load_json(POS_DIR / "master_glossary_valid.json"))
        mg_dot_id["novel_id"] = "SYNTH_NOVEL."
        errs_dot_id = validate_json_schema(mg_dot_id, schema)
        self.assertTrue(any("PATTERN_MISMATCH" in e and "novel_id" in e for e in errs_dot_id), errs_dot_id)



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

        # Flat TBL categories only, lowercase gender only, pipe alias hygiene.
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

        # Whitespace-only target, workflow/path leaks, NBSP/newline/BOM source/target, non-dict term.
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

        # Reject |+, bare CR, CRLF, Core repo paths, and NWU IDs.
        self.assertTrue(any("STYLE_TRANSLATION_MUST_BE_LITERAL_STRIP" in e for e in validate_style_yaml("translation: |+\n  - Rule\n")))
        self.assertIn("STYLE_CR_OR_CRLF_FORBIDDEN", validate_style_yaml("translation: |-\r  - Rule\r"))
        self.assertIn("STYLE_CR_OR_CRLF_FORBIDDEN", validate_style_yaml("translation: |-\r\n  - Rule\r\n"))
        self.assertIn("STYLE_BANNED_PATH", validate_style_yaml("translation: |-\n  - See workflow/helpers/batch.py\n"))
        self.assertIn("STYLE_BANNED_WORKFLOW_META", validate_style_yaml("# ISS_001 note\ntranslation: |-\n  - Clean rule\n"))
        self.assertEqual(validate_style_yaml("# Clean header\ntranslation: |-\n  - Good rule\n"), [])

    def test_novel_profile_edition_and_regex_negatives(self):
        # PINNED_PRIMARY pointing to WITNESS fails.
        p_wit = copy.deepcopy(_load_json(POS_DIR / "novel_profile_lf.json"))
        p_wit["editions"][0]["status"] = "WITNESS"
        self.assertTrue(any("NOVEL_PROFILE_PINNED_PRIMARY_MISMATCH" in e for e in validate_novel_profile_invariants(p_wit)))

        # Two PRIMARY editions fails.
        p_two = copy.deepcopy(_load_json(POS_DIR / "novel_profile_crlf_gb18030.json"))
        p_two["editions"][1]["status"] = "PRIMARY"
        self.assertTrue(any("NOVEL_PROFILE_PINNED_PRIMARY_MISMATCH" in e for e in validate_novel_profile_invariants(p_two)))

        # Broken regex in heading and false_heading_guards fails; string guard entry returns error (never AttributeError).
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

        # w3_chunk_config ordering and zero-width noise pattern rejected.
        p_cfg = copy.deepcopy(_load_json(POS_DIR / "novel_profile_lf.json"))
        p_cfg["w3_chunk_config"] = {"soft_min_cjk": 5000, "soft_max_cjk": 4000, "hard_split_chapter_cjk": 3000}
        p_cfg["effective_config"] = {"noise_line_patterns": [".*"]}
        cfg_errs = validate_novel_profile_invariants(p_cfg)
        self.assertIn("NOVEL_PROFILE_W3_CHUNK_MIN_EXCEEDS_MAX", cfg_errs)
        self.assertIn("NOVEL_PROFILE_W3_CHUNK_MAX_EXCEEDS_HARD_SPLIT", cfg_errs)
        self.assertIn("NOVEL_PROFILE_ZERO_WIDTH_REGEX:noise_line_patterns[0]", cfg_errs)

    def test_batch_state_schema_and_invariant_negatives(self):
        schema = load_schema(SCHEMAS_DIR, "BATCH_STATE.schema.json")
        base_bs = {
            "schema_version": 2,
            "novel_id": "SYNTH_ALPHA",
            "batch_id": "C001_003",
            "edition_id": "ed_main",
            "chapter_range": {"start": 1, "end": 3},
            "active_chapters": [1, 2, 3],
            "w3_chunks": [{"chunk_id": "chunk_001", "chapters": [1, 2]}],
        }
        self.assertEqual(validate_json_schema(base_bs, schema), [])
        self.assertEqual(validate_batch_state_invariants(base_bs), [])

        # Unsafe IDs (trailing dot, Windows reserved name, oversized edition_id).
        bs_ids = copy.deepcopy(base_bs)
        bs_ids["novel_id"] = "CON"
        bs_ids["batch_id"] = "C001_003."
        bs_ids["edition_id"] = "e" * 41
        id_errs = validate_batch_state_invariants(bs_ids)
        self.assertIn("BATCH_STATE_UNSAFE_ID:novel_id", id_errs)
        self.assertIn("BATCH_STATE_UNSAFE_ID:batch_id", id_errs)
        self.assertIn("BATCH_STATE_UNSAFE_ID:edition_id", id_errs)

        # Invalid chapter_range (start > end).
        bs_rng = copy.deepcopy(base_bs)
        bs_rng["chapter_range"] = {"start": 5, "end": 3}
        self.assertIn("BATCH_STATE_INVALID_RANGE", validate_batch_state_invariants(bs_rng))

        # Unsorted / duplicate / out-of-range / non-int chapters.
        bs_ch = copy.deepcopy(base_bs)
        bs_ch["active_chapters"] = [1, 3, 2]
        ch_errs = validate_batch_state_invariants(bs_ch)
        self.assertIn("BATCH_STATE_INVALID_CHAPTERS:active_chapters", ch_errs)

        bs_bool_ch = copy.deepcopy(base_bs)
        bs_bool_ch["active_chapters"] = [True, 2, 3]
        self.assertIn("BATCH_STATE_INVALID_CHAPTERS:active_chapters", validate_batch_state_invariants(bs_bool_ch))

        # Invalid/duplicate chunk_id and chunk chapter outside active_chapters.
        bs_chunks = copy.deepcopy(base_bs)
        bs_chunks["w3_chunks"] = [
            {"chunk_id": "chunk_001", "chapters": [1, 99]},
            {"chunk_id": "chunk_001", "chapters": [2]},
            {"chunk_id": "../bad", "chapters": [3]},
        ]
        ck_errs = validate_batch_state_invariants(bs_chunks)
        self.assertIn("CHUNK_OUTSIDE_SCOPE", ck_errs)
        self.assertEqual(ck_errs.count("INVALID_CHUNK_ID"), 2)

        # Schema constraints: bad schema_version, duplicate active_chapters, extra key in chapter_range.
        bs_ver = copy.deepcopy(base_bs)
        bs_ver["schema_version"] = 99
        self.assertTrue(any("ENUM_MISMATCH" in e for e in validate_json_schema(bs_ver, schema)))

        bs_dup_ch = copy.deepcopy(base_bs)
        bs_dup_ch["active_chapters"] = [1, 1, 2]
        self.assertTrue(any("UNIQUE_ITEMS" in e for e in validate_json_schema(bs_dup_ch, schema)))

        bs_extra_rng = copy.deepcopy(base_bs)
        bs_extra_rng["chapter_range"]["extra"] = 1
        self.assertTrue(any("ADDITIONAL_PROPERTY_FORBIDDEN" in e for e in validate_json_schema(bs_extra_rng, schema)))

    def test_release_manifest_schema_negatives(self):
        schema = load_schema(SCHEMAS_DIR, "RELEASE_MANIFEST.schema.json")
        base = _valid_release_manifest()

        rm_bad_ver = copy.deepcopy(base)
        rm_bad_ver["version"] = "1.0.0"
        self.assertTrue(any("PATTERN_MISMATCH" in e and "version" in e for e in validate_json_schema(rm_bad_ver, schema)))

        rm_bad_sha = copy.deepcopy(base)
        rm_bad_sha["core_files"]["AGENTS.md"]["sha256"] = "not_a_sha256"
        self.assertTrue(any("PATTERN_MISMATCH" in e and "sha256" in e for e in validate_json_schema(rm_bad_sha, schema)))

        rm_neg_bytes = copy.deepcopy(base)
        rm_neg_bytes["core_files"]["AGENTS.md"]["bytes"] = -1
        self.assertTrue(any("MINIMUM" in e and "bytes" in e for e in validate_json_schema(rm_neg_bytes, schema)))

        rm_extra = copy.deepcopy(base)
        rm_extra["unexpected_field"] = 123
        self.assertTrue(any("ADDITIONAL_PROPERTY_FORBIDDEN" in e for e in validate_json_schema(rm_extra, schema)))

        # Retired gates/receipt/status fields must be rejected by RELEASE_MANIFEST.schema.json.
        for retired_key, retired_val in (
            ("gates_verified", {}),
            ("post_build_qa_report_sha256", None),
            ("acceptance_receipt_required", True),
            ("migration_allowed", False),
            ("runtime_release", False),
            ("runtime_activation_authorized", False),
        ):
            rm_ret = copy.deepcopy(base)
            rm_ret[retired_key] = retired_val
            self.assertTrue(
                any("ADDITIONAL_PROPERTY_FORBIDDEN" in e and retired_key in e for e in validate_json_schema(rm_ret, schema)),
                retired_key,
            )

    def test_windows_case_collision_paths_workspace_and_strict_csv_negatives(self):
        # Case-insensitive dir collision on Windows.

        # Path traversal & Windows reserved device names.
        self.assertFalse(is_safe_id("CON"))
        self.assertFalse(is_safe_id("a..b"))
        self.assertFalse(is_safe_relative_path("../other"))
        self.assertFalse(is_safe_relative_path("batches/NUL/out.txt"))
        self.assertFalse(is_safe_relative_path("batches/COM1/out.txt"))
        self.assertFalse(is_safe_relative_path("batches/trailing /out.txt"))

        # Workspace duplicate ZIP members rejected by schema and invariants.
        ws_bad = copy.deepcopy(_load_json(NWU_ROOT / "WORKSPACE.json"))
        ws_bad["external_translation_lane"]["input_zip_members"] = ["STYLE.yaml", "STYLE.yaml", "STYLE.yaml"]
        ws_schema = load_schema(SCHEMAS_DIR, "WORKSPACE.schema.json", document=ws_bad)
        self.assertTrue(any("UNIQUE_ITEMS" in e for e in validate_json_schema(ws_bad, ws_schema)))
        self.assertTrue(any("WORKSPACE_INVALID_W2_ZIP_MEMBERS" in e for e in validate_workspace_invariants(ws_bad)))

        # Strict CSV unclosed quote + NUL posted path + current 8-col duplicate/missing-proof + CLOSED issue missing evidence.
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

        cm_cur_bad = (
            "canonical_chapter,physical_index,logical_index,publish_index,edition_id,title,status,notes\n"
            "1,1,1,1,ed_main,Ch 1,ADOPTED_EXTERNAL_POSTED,no_proof_prefix\n"
            "1,1,1,1,ED_MAIN,Ch 1 dup,NORMAL,dup\n"
        )
        cur_errs = validate_chapter_map_csv(cm_cur_bad)
        self.assertTrue(any("CHAPTER_MAP_ADOPTED_EXTERNAL_MISSING_PROOF" in e for e in cur_errs), cur_errs)
        self.assertTrue(any("CHAPTER_MAP_DUPLICATE_EDITION_CHAPTER" in e for e in cur_errs), cur_errs)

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

            # Verify 100% Python stdlib-only imports across all Core .py files.
            if p.suffix == ".py":
                tree = ast.parse(_read_raw_utf8(p), filename=str(p))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            top = alias.name.split(".")[0]
                            self.assertTrue(
                                top in sys.stdlib_module_names or top == "workflow" or (p.parent == NWU_ROOT/"workflow/tests" and top in {"nwu","tools"}),
                                f"Non-stdlib import '{alias.name}' in {p.relative_to(NWU_ROOT)}",
                            )
                    elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                        top = node.module.split(".")[0]
                        self.assertTrue(
                            top in sys.stdlib_module_names or top == "workflow" or (p.parent == NWU_ROOT/"workflow/tests" and top in {"nwu","tools"}),
                            f"Non-stdlib import '{node.module}' in {p.relative_to(NWU_ROOT)}",
                        )



class TestV101NovelProfileOptionalFields(unittest.TestCase):
    def test_post_w4_mode_and_export_profile_validation(self) -> None:
        base_doc = copy.deepcopy(_load_json(POS_DIR / "novel_profile_lf.json"))
        schema = load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json", document=base_doc)
        current = _load_json(NWU_ROOT / "novels" / "_template" / "NOVEL_PROFILE.json")
        current["post_w4_mode"] = "fast_publish_after_w4"
        self.assertTrue(
            validate_json_schema(current, load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json", document=current))
        )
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

        # 1. Backward compatibility: legacy profile lacking primary_genre & secondary_mixins MUST PASS.
        legacy_doc = _load_json(POS_DIR / "novel_profile_lf.json")
        schema = load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json", document=legacy_doc)
        self.assertNotIn("primary_genre", legacy_doc)
        self.assertNotIn("secondary_mixins", legacy_doc)
        self.assertEqual(validate_json_schema(legacy_doc, schema), [])
        self.assertEqual(validate_novel_profile_invariants(legacy_doc), [])

        # 2. Valid 1 primary_genre + 0, 1, or 2 distinct secondary_mixins PASS.
        for mixins in ([], ["game_fanfic_system"], ["game_fanfic_system", "mystery_forensic_crime"]):
            ok_doc = copy.deepcopy(legacy_doc)
            ok_doc["primary_genre"] = "xianxia_cultivation"
            if mixins:
                ok_doc["secondary_mixins"] = mixins
            self.assertEqual(validate_json_schema(ok_doc, schema), [], mixins)
            self.assertEqual(validate_novel_profile_invariants(ok_doc), [], mixins)

        # 3. > 2 secondary_mixins MUST FAIL both schema & invariants.
        too_many = copy.deepcopy(legacy_doc)
        too_many["primary_genre"] = "xianxia_cultivation"
        too_many["secondary_mixins"] = ["game_fanfic_system", "mystery_forensic_crime", "historical_scitech"]
        self.assertTrue(any("MAX_ITEMS" in e for e in validate_json_schema(too_many, schema)))
        self.assertIn("NOVEL_PROFILE_TOO_MANY_SECONDARY_MIXINS", validate_novel_profile_invariants(too_many))

        # 4. secondary_mixins duplicating primary_genre (case-insensitive) MUST FAIL.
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

        # 5. Duplicate elements inside secondary_mixins MUST FAIL.
        dup_inner = copy.deepcopy(legacy_doc)
        dup_inner["primary_genre"] = "xianxia_cultivation"
        dup_inner["secondary_mixins"] = ["game_fanfic_system", "game_fanfic_system"]
        self.assertTrue(any("UNIQUE_ITEMS" in e for e in validate_json_schema(dup_inner, schema)))
        self.assertTrue(
            any("NOVEL_PROFILE_DUPLICATE_SECONDARY_MIXIN" in e for e in validate_novel_profile_invariants(dup_inner))
        )

        # 6. Non-empty secondary_mixins without primary_genre MUST FAIL.
        no_primary = copy.deepcopy(legacy_doc)
        no_primary["secondary_mixins"] = ["game_fanfic_system"]
        self.assertIn("NOVEL_PROFILE_MIXINS_REQUIRE_PRIMARY_GENRE", validate_novel_profile_invariants(no_primary))

        # 7. pyproject.toml stdlib-only & AGPL-3.0-only metadata parity with WORKSPACE.json.
        pyp = tomllib.loads((NWU_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        proj = pyp.get("project", {})
        self.assertEqual(proj.get("dependencies"), [])
        self.assertEqual(proj.get("license"), "AGPL-3.0-only")
        ws_doc = _load_json(NWU_ROOT / "WORKSPACE.json")
        self.assertEqual(f"v{proj.get('version')}", ws_doc["release"]["active_version"])



class TestStrictJsonAndContainment(unittest.TestCase):
    def test_strict_json_loads_rejects_duplicate_keys_and_typed_bool_int_equality(self) -> None:
        with self.assertRaises(ValueError):
            strict_json_loads('{"a": 1, "a": 2}')
        with self.assertRaises(ValueError):
            strict_json_loads('{"nested": {"k": true, "k": false}}')
        for bad_const in ("NaN", "Infinity", "-Infinity", "1e400"):
            with self.assertRaises(ValueError):
                strict_json_loads(bad_const)

        # const / enum / uniqueItems must distinguish bool vs int (True != 1, False != 0) while preserving 1 == 1.0.
        self.assertEqual(validate_json_schema(1.0, {"const": 1}), [])
        self.assertTrue(validate_json_schema(True, {"const": 1}))
        self.assertTrue(validate_json_schema(1, {"const": True}))
        self.assertTrue(validate_json_schema(True, {"enum": [0, 1]}))
        self.assertEqual(validate_json_schema([1, True], {"type": "array", "uniqueItems": True}), [])
        self.assertTrue(validate_json_schema([True, True], {"type": "array", "uniqueItems": True}))

    def test_tempfile_roundtrip_and_fail_closed_validation(self) -> None:
        rm_schema = load_schema(SCHEMAS_DIR, "RELEASE_MANIFEST.schema.json")
        rm_valid = _valid_release_manifest()
        ws_live = _load_json(NWU_ROOT / "WORKSPACE.json")
        ws_schema = load_schema(SCHEMAS_DIR, "WORKSPACE.schema.json", document=ws_live)

        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir).resolve()

            # Duplicate-key JSON on disk must fail strict_json_loads.
            dup_path = root / "dup.json"
            dup_path.write_text('{"version": "v1.6.0", "version": "v1.6.1"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                _load_json(dup_path)

            # Valid WORKSPACE & RELEASE_MANIFEST round-trip cleanly inside a temporary workspace.
            ws_path = root / "WORKSPACE.json"
            ws_path.write_text(json.dumps(ws_live), encoding="utf-8")
            ws_loaded = _load_json(ws_path)
            self.assertEqual(validate_json_schema(ws_loaded, ws_schema), [])
            self.assertEqual(validate_workspace_invariants(ws_loaded, workspace_root=root), [])

            man_path = root / "RELEASE_MANIFEST.json"
            man_path.write_text(json.dumps(rm_valid), encoding="utf-8")
            man_loaded = _load_json(man_path)
            self.assertEqual(validate_json_schema(man_loaded, rm_schema), [])
            self.assertEqual(validate_release_manifest_invariants(man_loaded), [])

            # Non-core private path written to manifest fails closed on reload.
            man_priv = copy.deepcopy(rm_valid)
            man_priv["core_files"] = {"novels/PRIVATE/SOURCE/ORIGINAL/raw.txt": {"sha256": "b" * 64, "bytes": 42}}
            man_path.write_text(json.dumps(man_priv), encoding="utf-8")
            self.assertTrue(
                any("RELEASE_MANIFEST_NON_CORE_PATH" in e for e in validate_release_manifest_invariants(_load_json(man_path)))
            )



class TestV110SchemasW3DirectAndAdoptionInvariants(unittest.TestCase):
    """Schema & invariant proofs for W3_DIRECT, ADOPTED_EXTERNAL_POSTED, and preset snapshot fields."""

    def test_v110_batch_state_w3_direct_schema_and_invariants(self) -> None:
        bs_schema = load_schema(SCHEMAS_DIR, "BATCH_STATE.schema.json")
        bs = copy.deepcopy(_load_json(POS_DIR / "batch_state_valid.json"))
        # Legacy batch_state without W3_DIRECT fields remains valid.
        self.assertEqual(validate_json_schema(bs, bs_schema), [])
        self.assertEqual(validate_batch_state_invariants(bs), [])

        # W3_DIRECT Lane B single chunk list in BATCH_STATE passes cleanly.
        bs["stage"] = "W3_DIRECT"
        bs["w3_lane"] = "agent_direct"
        bs["raw0_origin"] = "w3_direct"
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
                "execution_mode": "sequential",
                "source_slice_relpath": "staging/w3_chunks/sources/chunk_001a.src.txt",
                "source_slice_sha256": "b" * 64,
                "output_relpath": "staging/w3_chunks/chunk_001a_a1.txt",
                "output_sha256": "d" * 64,
                "updated_at": "2026-12-07T00:00:00Z",
            }
        ]
        self.assertEqual(validate_json_schema(bs, bs_schema), [])
        self.assertEqual(validate_batch_state_invariants(bs), [])

        # Chunk referencing a chapter outside active_chapters must fail invariant check.
        bs_oos = copy.deepcopy(bs)
        bs_oos["w3_chunks"][0]["chapters"] = [1, 99]
        self.assertIn("CHUNK_OUTSIDE_SCOPE", validate_batch_state_invariants(bs_oos))

    def test_v110_adopted_external_posted_and_novel_profile_effective_config(self) -> None:
        # Legacy 11-column ADOPTED_EXTERNAL_POSTED allows empty relpath & sha with adopted_external: proof.
        hdr = "canonical_chapter,physical_index,logical_index,publish_index,edition_id,title,status,posted,posted_reader_relpath,chapter_byte_sha256,notes\n"
        csv_ok = (
            hdr
            + "1,1,1,1,default,第1章 一,ADOPTED_EXTERNAL_POSTED,true,,,adopted_external:hako_live_2026\n"
            + "2,2,2,2,default,第2章 二,NORMAL,false,,,pending\n"
            + "3,3,3,3,default,第3章 三,ADOPTED_EXTERNAL_POSTED,true,,,adopted_external:hako_live_2026\n"
        )
        self.assertEqual(validate_chapter_map_csv(csv_ok), [])

        # Historic status does not grant authority; a v2 writer can append an external
        # reference to a legacy-width map without reactivating the retired flag.
        ref = hdr + "1,1,1,1,default,第1章 一,ADOPTED_EXTERNAL_POSTED,false,,,adopted_external:proof\n"
        self.assertEqual(validate_chapter_map_csv(ref), [])
        self.assertTrue(validate_chapter_map_csv(ref.replace(",false,", ",invalid,")))
        self.assertTrue(validate_chapter_map_csv(ref.replace(",false,,,", ",false,bogus,,")))

        csv_bad_note = hdr + "1,1,1,1,default,第1章 一,ADOPTED_EXTERNAL_POSTED,true,,,no_prefix\n"
        self.assertTrue(validate_chapter_map_csv(csv_bad_note))

        # Current 8-column CHAPTER_MAP also requires adopted_external: proof.
        hdr_cur = "canonical_chapter,physical_index,logical_index,publish_index,edition_id,title,status,notes\n"
        self.assertEqual(
            validate_chapter_map_csv(hdr_cur + "1,1,1,1,default,第1章 一,ADOPTED_EXTERNAL_POSTED,adopted_external:proof\n"),
            [],
        )
        self.assertTrue(
            validate_chapter_map_csv(hdr_cur + "1,1,1,1,default,第1章 一,ADOPTED_EXTERNAL_POSTED,missing_prefix\n")
        )

        # NOVEL_PROFILE optional default_w3_lane, preset_snapshot_sha256, effective_config (v1 and v2).
        for base_path in (POS_DIR / "novel_profile_lf.json", NWU_ROOT / "novels" / "_template" / "NOVEL_PROFILE.json"):
            prof = copy.deepcopy(_load_json(base_path))
            np_schema = load_schema(SCHEMAS_DIR, "NOVEL_PROFILE.schema.json", document=prof)
            prof["default_w3_lane"] = "agent_direct"
            prof["preset_snapshot_sha256"] = "e" * 64
            prof["effective_config"] = {
                "seeded_from": {
                    "primary_genre": "xianxia_cultivation",
                    "secondary_mixins": [],
                    "preset_origin": "tracked",
                    "preset_release_version": "v1.6.0",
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
            self.assertEqual(validate_json_schema(prof, np_schema), [], base_path.name)
            self.assertEqual(validate_novel_profile_invariants(prof), [], base_path.name)

            # Mismatched preset_snapshot_sha256 between top-level and seeded_from must fail.
            prof_bad = copy.deepcopy(prof)
            prof_bad["effective_config"]["seeded_from"]["preset_snapshot_sha256"] = "0" * 64
            self.assertIn("NOVEL_PROFILE_PRESET_SNAPSHOT_SHA_MISMATCH", validate_novel_profile_invariants(prof_bad))

        # Check the two real entry points in WORKSPACE.json without asserting retired fields.
        ws_doc = _load_json(NWU_ROOT / "WORKSPACE.json")
        self.assertIn("external_translation_lane", ws_doc)
        self.assertIn("direct_translation_lane", ws_doc)
        direct = ws_doc["direct_translation_lane"]
        self.assertEqual(direct["stage_id"], "W3_DIRECT")
        self.assertEqual(direct["skill_path"], "workflow/stages/W3_DIRECT.md")
        for key in ("skill_path", "worker_brief"):
            self.assertTrue((NWU_ROOT / direct[key]).is_file(), direct[key])


if __name__ == "__main__":
    unittest.main()
