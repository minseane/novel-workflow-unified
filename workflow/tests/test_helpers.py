"""Comprehensive Windows Gate G5c Unit & Integration Test Suite for NWU 5 Helpers.

100% Python 3 stdlib, explicit UTF-8, novel-agnostic synthetic fixtures.
Covers all 5 helpers (batch.py, integrity.py, guarded_patch.py, export.py, radar.py):
- Global path containment, identifier safety & Windows junction escape (exit 5)
- Tier-1 concurrency (disjoint parallel batches, overlap rejection, multi-edition, session handover)
- W1 source check (GB18030 lossless, CRLF/LF, BODY_MISSING, CEO exclude, staged chapter map delta)
- W2->ZIP gate (flat 3-file ZIP, STYLE.yaml, BATCH_GLOSSARY, ceo_lock, lineage, Branch B/C watchlist)
- W4 RAW0 intake (verified delivery receipt, Chinese-over-filename guard, parity, idempotent retry)
- Gate A51 (radar+semantic, stale/authority parity, open warnings, INDEPENDENT vs SELF_REVIEW/BLIND_VI, fix-loop cap)
- Tier-2 7-file transactional commit, diff-master selective stale invalidation, msvcrt non-blocking lock
- Guarded reader patching (3 coord modes, NEGATIVE_KEEP, ceo_lock, POSTED) & 3-case rollback
- Multi-target write-ahead crash-between-writes recovery (start, commit-deltas, mark-posted)
- W5 1-ZIP / 2-TXT export (POSTED byte preservation, --ceo-override-posted vs scoped republish receipt, HOLD omission)
- Layer-1 radar (all 12 detectors + longest-match + MANUAL_ALIGN_REQUIRED) & Layer-3 family sweeper
- Tier-3 system-stage, system-apply (isolated staging unittest + __file__ check, quiescent boundary, dead-PID reaping, TOCTOU) & system-recover
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import errno
import hashlib
import importlib
import io
import json
import os
import queue
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflow.helpers import _common as cm  # noqa: E402

_INPROCESS_HELPER_MODULES: dict[str, str] = {
    "batch.py": "workflow.helpers.batch",
    "integrity.py": "workflow.helpers.integrity",
    "guarded_patch.py": "workflow.helpers.guarded_patch",
    "export.py": "workflow.helpers.export",
    "radar.py": "workflow.helpers.radar",
}
_REPO_HELPER_BYTES: dict[str, bytes] = {
    name: (REPO_ROOT / "workflow" / "helpers" / name).read_bytes()
    for name in _INPROCESS_HELPER_MODULES
}
_REPO_SHARED_DEP_BYTES: dict[str, bytes] = {
    rel.as_posix(): (REPO_ROOT / rel).read_bytes()
    for rel in sorted(
        [
            *(p.relative_to(REPO_ROOT) for p in (REPO_ROOT / "workflow" / "helpers").glob("*.py")),
            *(p.relative_to(REPO_ROOT) for p in (REPO_ROOT / "workflow" / "adapters").glob("*.py")),
            Path("workflow/tests/validate_schemas.py"),
        ]
    )
    if (REPO_ROOT / rel).is_file()
}
_LOADED_HELPER_MODS: dict[str, Any] = {}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, obj: Any) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    path.write_bytes(raw)
    return _sha256(raw)


def _write_bytes(path: Path, data: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return _sha256(data)


def _make_master_term(
    canonical_id: str,
    source: str,
    target: str,
    *,
    variants: list[str] | None = None,
    scope: str = "global",
    target_lock: str = "open",
    decision_status: str = "approved",
    category: str = "entity.organization",
    gender: str = "not_applicable",
    occurrences: dict[str, list[int]] | None = None,
    version: int = 1,
) -> dict[str, Any]:
    return {
        "canonical_id": canonical_id,
        "source": source,
        "source_variants": variants or [],
        "target": target,
        "senses": [{"sense_id": "S1", "meaning": f"Proper meaning for {target}", "usage_type": "proper"}],
        "category": category,
        "subcategory": "",
        "gender": gender,
        "scope": scope,
        "authority_tier": "ceo_locked" if target_lock == "ceo_lock" else "canon_verified",
        "target_lock": target_lock,
        "first_use": "C1_3:Ch1",
        "occurrences_by_batch": occurrences or {},
        "witness": "ed_main",
        "source_context_short": f"Context for {source}",
        "negative_guards": [],
        "source_version": "v1",
        "decision_status": decision_status,
        "owner": "CEO" if target_lock == "ceo_lock" else "JOB2_TERMINOLOGY",
        "provenance": "synthetic_test",
        "version": version,
        "change_history": [
            {
                "version": version,
                "timestamp": "2026-12-01T00:00:00Z",
                "actor": "TEST",
                "delta_id": "DLT_INIT",
                "summary": "Initial seed",
            }
        ],
        "remark": "",
    }


def _make_ledger_record(
    op_id: str,
    chapter_id: int | None,
    state: str,
    *,
    input_sha: str | None = None,
    action: str = "SUMMARY",
    action_status: str = "summary_recorded",
    finding_id: str | None = None,
    root_issue_id: str | None = None,
    candidate_key: str | None = None,
    review_mode: str = "N/A",
    verdict: str = "N/A",
    review_package_sha: str | None = None,
    reader_readback_sha: str | None = None,
    blocking_level: str = "NONE",
    fix_loop_count: int = 0,
    evidence_ref: str | None = "staging/radar.jsonl",
    readback_sha: str | None = None,
) -> dict[str, Any]:
    return {
        "operation_id": op_id,
        "pass_id": "P_TEST",
        "chapter_id": chapter_id,
        "state": state,
        "input_sha256": input_sha,
        "coord_mode": "absolute_line" if chapter_id is not None else None,
        "action": action,
        "family_id": None,
        "finding_id": finding_id,
        "root_issue_id": root_issue_id,
        "candidate_key": candidate_key,
        "owner_job": "JOB3_REVIEW_ONLY",
        "consumer": "W4_A51",
        "action_status": action_status,
        "review_mode": review_mode,
        "verdict": verdict,
        "review_package_sha256": review_package_sha,
        "reader_readback_sha": reader_readback_sha,
        "blocking_level": blocking_level,
        "fix_loop_count": fix_loop_count,
        "scope_expansion_reason": None,
        "evidence_ref": evidence_ref,
        "readback_sha": readback_sha,
        "session_id": "SES_001",
        "timestamp": "2026-12-01T04:00:00Z",
    }


class HelperTestBase(unittest.TestCase):
    """Creates a clean isolated synthetic NWU workspace for each test."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="nwu_g5c_")
        self.ws = Path(os.path.realpath(self._tmp.name))
        self._seed_workspace(self.ws)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _mark_batch_postable(self, bdir: Path, reader_path: Path | None = None) -> None:
        """Mark a synthetic test batch post-A51 verified with live reader_current_sha."""
        bs_p = bdir / "BATCH_STATE.json"
        bs = cm.read_json_file(bs_p)
        bs["stage"] = "W5"
        bs["lifecycle_flags"]["semantic_verified"] = True
        rp = reader_path or (bdir / "Reader_CURRENT.txt")
        if rp.is_file():
            bs["reader_current_sha"] = cm.sha256_file(rp)
        _write_json(bs_p, bs)

    def _seed_workspace(self, ws: Path, include_mini_test_helpers: bool = False) -> None:
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
        for fname in (
            "AGENTS.md",
            "CLAUDE.md",
            "nwu.py",
            "README.md",
            "START_HERE.md",
            "UPGRADE.md",
            "CHANGELOG.md",
            "CONTRIBUTING.md",
            "LICENSE",
            "NOTICE",
            "THIRD_PARTY_LICENSES.md",
            "THIRD_PARTY_NOTICES.json",
            "pyproject.toml",
            "WORKSPACE.json",
        ):
            if (REPO_ROOT / fname).is_file():
                shutil.copy2(REPO_ROOT / fname, ws / fname)
        for dname in (".agents", "assets", "capabilities", "presets", "novels/_template"):
            if (REPO_ROOT / dname).is_dir():
                shutil.copytree(REPO_ROOT / dname, ws / dname, ignore=ignore)
        shutil.copytree(REPO_ROOT / "workflow" / "schemas", ws / "workflow" / "schemas", ignore=ignore)
        shutil.copytree(REPO_ROOT / "workflow" / "helpers", ws / "workflow" / "helpers", ignore=ignore)
        if (REPO_ROOT / "workflow" / "adapters").is_dir():
            shutil.copytree(REPO_ROOT / "workflow" / "adapters", ws / "workflow" / "adapters", ignore=ignore)
        shutil.copy2(REPO_ROOT / "workflow" / "__init__.py", ws / "workflow" / "__init__.py")
        (ws / "workflow" / "tests").mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / "workflow" / "tests" / "__init__.py", ws / "workflow" / "tests" / "__init__.py")
        shutil.copy2(REPO_ROOT / "workflow" / "tests" / "validate_schemas.py", ws / "workflow" / "tests" / "validate_schemas.py")
        if include_mini_test_helpers:
            mini = (
                "import os, unittest\n"
                "from pathlib import Path\n"
                "from workflow.helpers import batch, integrity, guarded_patch, export, radar\n"
                "class MiniStageCheck(unittest.TestCase):\n"
                "    def test_imports_and_range(self):\n"
                "        self.assertEqual(batch.cm.parse_chapter_range('1-2')['canonical'], 'C1_2')\n"
                "        for m in (batch, integrity, guarded_patch, export, radar):\n"
                "            self.assertTrue(Path(m.__file__).is_file())\n"
                "if __name__ == '__main__':\n"
                "    unittest.main()\n"
            )
            (ws / "workflow" / "tests" / "test_helpers.py").write_text(mini, encoding="utf-8")
            mini_schema = (
                "import unittest\n"
                "from pathlib import Path\n"
                "from workflow.tests import validate_schemas as vs\n"
                "class MiniSchemaStageCheck(unittest.TestCase):\n"
                "    def test_validate_schemas_in_staging(self):\n"
                "        self.assertTrue(Path(vs.__file__).is_file())\n"
                "if __name__ == '__main__':\n"
                "    unittest.main()\n"
            )
            (ws / "workflow" / "tests" / "test_authority_schemas.py").write_text(mini_schema, encoding="utf-8")
            for extra_mod, cls_name in (
                ("test_e05_evolution.py", "MiniE05StageCheck"),
                ("test_build2_parity.py", "MiniParityStageCheck"),
                ("test_e2e_integration.py", "MiniE2EStageCheck"),
                ("test_wave1_foundation.py", "MiniWave1StageCheck"),
                ("test_wave2_qa_topology_and_dispatch.py", "MiniWave2StageCheck"),
            ):
                stub = (
                    "import unittest\n"
                    "from pathlib import Path\n"
                    "from workflow.helpers import _common as cm\n"
                    f"class {cls_name}(unittest.TestCase):\n"
                    "    def test_module_in_staging(self):\n"
                    "        self.assertTrue(Path(cm.__file__).is_file())\n"
                    "if __name__ == '__main__':\n"
                    "    unittest.main()\n"
                )
                (ws / "workflow" / "tests" / extra_mod).write_text(stub, encoding="utf-8")

        sp = ws / "shared" / "system_patches"
        for sub in ("pending", "applied", "backups"):
            (sp / sub).mkdir(parents=True, exist_ok=True)
        (sp / "CHANGELOG.jsonl").write_bytes(b"")
        tracked = cm.collect_tracked_core_files(ws)
        _write_json(
            sp / "SYSTEM_VERSIONS.json",
            {"schema_version": 1, "rules_version": 1, "updated_at": "2026-12-01", "tracked_files": tracked},
        )

    def create_novel(
        self,
        novel_id: str = "SYNTH_ALPHA",
        *,
        authority_state: str = "PINNED_PRIMARY",
        editions: list[dict[str, Any]] | None = None,
        source_encoding: str = "utf-8",
        source_eol: str = "LF",
        blank_line_policy: str = "single_blank_between_paragraphs",
        strip_for_hako: bool = True,
        separator_patterns: list[str] | None = None,
        false_heading_guards: list[dict[str, str]] | None = None,
        master_terms: list[dict[str, Any]] | None = None,
    ) -> Path:
        ndir = self.ws / "novels" / novel_id
        shutil.copytree(self.ws / "novels" / "_template", ndir)
        eds = editions or [
            {"edition_id": "ed_main", "label": "Primary", "source_relpath": "SOURCE/ORIGINAL/", "status": "PRIMARY" if authority_state == "PINNED_PRIMARY" else "UNRESOLVED"}
        ]
        prof = {
            "schema_version": 1,
            "novel_id": novel_id,
            "display_title": f"Synthetic {novel_id}",
            "source_authority_state": authority_state,
            "primary_edition_id": eds[0]["edition_id"],
            "editions": eds,
            "source_encoding": source_encoding,
            "source_eol": source_eol,
            "trailing_eol": True,
            "blank_line_policy": blank_line_policy,
            "coord_mode": "absolute_line",
            "chapter_heading_regex": r"^第[0-9一二三四五六七八九十百千万零两]+章(?:\s+.*)?$",
            "false_heading_guards": false_heading_guards or [
                {"guard_id": "FG_QUOTE", "pattern": r"^「", "reason": "Quoted dialogue line is not a chapter heading"}
            ],
            "reader_prefix_rule": {
                "reader_has_triple_star_prefix": False,
                "hako_prefix": "*** ",
                "distinguish_reader_vs_hako_by_prefix_alone": False,
            },
            "author_note_policy": {
                "strip_for_hako": strip_for_hako,
                "separator_patterns": separator_patterns if separator_patterns is not None else [r"^PS[:：]"],
                "preserve_in_full_reader": True,
            },
            "q1_editorial_allowed": False,
            "legacy_source_inventory_ref": None,
            "notes": "Synthetic test novel",
        }
        _write_json(ndir / "NOVEL_PROFILE.json", prof)
        _write_json(
            ndir / "ACTIVE_BATCHES.json",
            {"schema_version": 1, "novel_id": novel_id, "updated_at": None, "active_batches": []},
        )
        _write_json(
            ndir / "MASTER_GLOSSARY.json",
            {"schema_version": 1, "novel_id": novel_id, "updated_at": "2026-12-01T00:00:00Z", "terms": master_terms or []},
        )
        return ndir

    def run_cli(
        self,
        helper_name: str,
        args: list[str],
        *,
        env_extra: dict[str, str] | None = None,
        workspace: Path | None = None,
        force_subprocess: bool = False,
    ) -> tuple[int, dict[str, Any] | None, str]:
        ws = workspace or self.ws
        script = ws / "workflow" / "helpers" / helper_name
        use_inprocess = (
            not force_subprocess
            and workspace is None
            and not env_extra
            and "NWU_ASSERT_MODULE_ROOT" not in os.environ
            and os.environ.get("NWU_FORCE_SUBPROCESS_TESTS") != "1"
            and threading.current_thread() is threading.main_thread()
            and helper_name in _INPROCESS_HELPER_MODULES
            and script.is_file()
            and script.read_bytes() == _REPO_HELPER_BYTES[helper_name]
            and all(
                (ws / rel).is_file() and (ws / rel).read_bytes() == expected_b
                for rel, expected_b in _REPO_SHARED_DEP_BYTES.items()
            )
        )
        if use_inprocess:
            self._last_run_cli_backend = "inprocess"
            mod = _LOADED_HELPER_MODS.get(helper_name)
            if mod is None:
                mod = importlib.import_module(_INPROCESS_HELPER_MODULES[helper_name])
                _LOADED_HELPER_MODS[helper_name] = mod
            argv = ["--workspace", str(ws), "--json", *args]
            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            old_cwd = os.getcwd()
            env_keys = ("NWU_LOCK_RETRIES", "NWU_LOCK_DELAY_MS", "NWU_ROOT", "NWU_TEST_MODE")
            old_env = {k: os.environ.get(k) for k in env_keys}
            try:
                os.chdir(str(ws))
                os.environ["NWU_LOCK_RETRIES"] = "3"
                os.environ["NWU_LOCK_DELAY_MS"] = "25"
                os.environ.pop("NWU_ROOT", None)
                os.environ.pop("NWU_TEST_MODE", None)
                with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
                    try:
                        rc = int(mod.main(argv))
                    except SystemExit as exc:
                        code = exc.code
                        rc = int(code) if isinstance(code, int) else (0 if code is None else 1)
            finally:
                os.chdir(old_cwd)
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
            out_s = stdout_buf.getvalue()
            err_s = stderr_buf.getvalue()
            parsed = None
            if out_s.strip():
                try:
                    parsed = json.loads(out_s)
                except json.JSONDecodeError:
                    parsed = None
            return rc, parsed, err_s

        self._last_run_cli_backend = "subprocess"
        extra_env: dict[str, str] = {
            "NWU_LOCK_RETRIES": "3",
            "NWU_LOCK_DELAY_MS": "25",
            "PYTHONPATH": str(ws),
        }
        if "NWU_ASSERT_MODULE_ROOT" in os.environ:
            extra_env["NWU_ASSERT_MODULE_ROOT"] = str(ws)
        if env_extra:
            extra_env.update(env_extra)
        env = cm.build_clean_subprocess_env(extra_env)
        proc = subprocess.run(
            [sys.executable, str(script), "--workspace", str(ws), "--json", *args],
            cwd=str(ws),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        parsed = None
        if proc.stdout.strip():
            try:
                parsed = json.loads(proc.stdout)
            except json.JSONDecodeError:
                parsed = None
        return proc.returncode, parsed, proc.stderr

    def _make_w4_a51_ready(
        self,
        novel_id: str,
        batch_id: str,
        chapters: list[int],
        raw0_sha: str,
        reader_sha: str,
        *,
        hold_chapters: list[int] = (),
        extra_records: list[dict[str, Any]] | None = None,
        session_id: str | None = None,
    ) -> None:
        bdir = self.ws / "novels" / novel_id / "batches" / batch_id
        recs: list[dict[str, Any]] = []
        for idx, ch in enumerate(chapters, 1):
            recs.append(_make_ledger_record(f"OP_R_{idx}", ch, "radar_done", input_sha=raw0_sha))
            recs.append(_make_ledger_record(f"OP_S_{idx}", ch, "semantic_reviewed", input_sha=raw0_sha))
        for h_idx, hch in enumerate(hold_chapters, 1):
            recs.append(
                _make_ledger_record(
                    f"OP_H_{h_idx}", hch, "hold", input_sha=raw0_sha,
                    action="UNRESOLVED", action_status="hold_receipted",
                )
            )
        if extra_records:
            recs.extend(extra_records)
        recs.append(_make_ledger_record("OP_SUM_W4", None, "summary", action="SUMMARY", action_status="summary_recorded"))
        if session_id is not None:
            for r in recs:
                r["session_id"] = session_id
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(recs))
        rc_dm, out_dm, err_dm = self.run_cli("batch.py", ["diff-master", "--novel", novel_id, "--batch", batch_id])
        self.assertEqual(rc_dm, 0, (out_dm, err_dm))
        if chapters:
            ch_arg = ",".join(str(c) for c in chapters)
            rc_mr, out_mr, err_mr = self.run_cli(
                "batch.py",
                ["mark-reviewed", "--novel", novel_id, "--batch", batch_id, "--chapters", ch_arg, "--input-sha", raw0_sha],
            )
            self.assertEqual(rc_mr, 0, (out_mr, err_mr))

    def setup_w2_and_raw0(
        self,
        novel_id: str = "SYNTH_ALPHA",
        batch_range: str = "1-3",
        *,
        session: str = "SES_001",
    ) -> tuple[Path, Path, str, str]:
        """Helper to bootstrap novel + batch + verified W2 ZIP + bound RAW0."""
        terms = [
            _make_master_term(
                "T_SECT",
                "青云剑宗",
                "Thanh Vân Kiếm Tông",
                variants=["青云宗"],
                target_lock="ceo_lock",
                category="entity.organization",
                occurrences={"C1_3": [1, 2]},
            ),
            _make_master_term(
                "T_SHADOW",
                "虚影",
                "Hư Ảnh",
                decision_status="branch_b_watchlist",
                category="lore.phenomenon",
                occurrences={"C1_3": [1]},
            ),
            _make_master_term(
                "T_SHORT",
                "青云",
                "Thanh Vân",
                decision_status="branch_c_watchlist",
                category="entity.organization",
                occurrences={"C1_3": [2]},
            ),
        ]
        ndir = self.create_novel(novel_id, master_terms=terms)
        rc, out, err = self.run_cli("batch.py", ["start", "--novel", novel_id, "--range", batch_range, "--session", session])
        self.assertEqual(rc, 0, (out, err))
        batch_id = out["batch_id"]
        bdir = ndir / "batches" / batch_id

        src_text = (
            "第1章 初见\n\n"
            "林风来到青云剑宗，看见一道虚影，共有100名弟子。\n\n"
            "第2章 试炼\n\n"
            "青云宗门前风声呼啸，青云之上白云缭绕。\n\n"
            "第3章 归途\n\n"
            "夕阳西下，山路宁静。\n"
        )
        src_sha = _write_bytes(bdir / "SOURCE_CLEAN.txt", src_text.encode("utf-8"))
        rc_cs, out_cs, err_cs = self.run_cli(
            "batch.py",
            ["check-source", "--novel", novel_id, "--batch", batch_id, "--source", str(bdir / "SOURCE_CLEAN.txt")],
        )
        self.assertEqual(rc_cs, 0, (out_cs, err_cs))

        bg_doc = {
            "name": f"{novel_id}_{batch_id}",
            "source_lang": "zh-CN",
            "target_lang": "vi-VN",
            "terms": [
                {"category": "organization", "source": "青云剑宗|青云宗", "target": "Thanh Vân Kiếm Tông"},
                {"category": "other", "source": "虚影", "target": "Hư Ảnh"},
            ],
        }
        bg_sha = _write_json(bdir / "BATCH_GLOSSARY.json", bg_doc)

        style_text = "translation: |-\n  - Giữ văn phong tự nhiên, dịch sát nghĩa nguồn.\n"
        style_sha = _write_bytes(bdir / "STYLE.yaml", style_text.encode("utf-8"))

        zip_path = bdir / "deliveries" / f"{batch_id}_W2.zip"
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(bdir / "SOURCE_CLEAN.txt", arcname="SOURCE_CLEAN.txt")
            zf.write(bdir / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(bdir / "STYLE.yaml", arcname="STYLE.yaml")

        master_sha = cm.sha256_file(ndir / "MASTER_GLOSSARY.json")
        receipt_path = bdir / "deliveries" / "DEL_001.json"
        _write_json(
            receipt_path,
            {
                "delivery_id": "DEL_001",
                "novel_id": novel_id,
                "edition_id": "ed_main",
                "batch_id": batch_id,
                "source_clean_sha": src_sha,
                "batch_glossary_sha": bg_sha,
                "style_yaml_sha": style_sha,
                "master_sha256": master_sha,
                "lineage_proven": True,
                "verified_pass": False,
                "w4_watchlist": [
                    {
                        "term_cn": "虚影",
                        "branch": "B",
                        "expected_target": "Hư Ảnh",
                        "ordinary_senses_note": "Giữ bóng mờ nếu là bóng bình thường.",
                    },
                    {
                        "term_cn": "青云",
                        "branch": "C",
                        "expected_target": "Thanh Vân",
                        "ordinary_senses_note": "Bỏ dạng ngắn khỏi BATCH; kiểm tra mây xanh.",
                    },
                ],
            },
        )
        dec_path = bdir / "staging" / "w2_decisions.json"
        _write_json(
            dec_path,
            {
                "decisions": [
                    {"term_cn": "虚影", "branch": "B", "approved": True},
                    {"term_cn": "青云", "branch": "C", "short_form": "青云", "approved": True},
                ]
            },
        )
        rc, out, err = self.run_cli(
            "integrity.py",
            [
                "verify-w2-zip",
                "--novel", novel_id,
                "--batch", batch_id,
                "--zip", str(zip_path),
                "--delivery-receipt", str(receipt_path),
                "--w2-decisions", str(dec_path),
            ],
        )
        self.assertEqual(rc, 0, (out, err))

        raw0_ext = bdir / "staging" / "translated (Vietnamese).txt"
        raw0_text = (
            "Chương 1: Sơ kiến\n\n"
            "Lâm Phong tới Thanh Vân Kiếm Tông, nhìn thấy một đạo Hư Ảnh, tổng cộng có 100 đệ tử.\n"
            "PS: Cảm ơn độc giả ủng hộ.\n\n"
            "Chương 2: Thí luyện\n\n"
            "Trước cổng Thanh Vân Kiếm Tông gió thổi vi vu, trên mây xanh mây trắng lượn lờ.\n\n"
            "Chương 3: Đường về\n\n"
            "Hoàng hôn buông xuống, đường núi tĩnh lặng.\n"
        )
        _write_bytes(raw0_ext, raw0_text.encode("utf-8"))
        rc, out, err = self.run_cli(
            "integrity.py",
            ["intake-raw0", "--novel", novel_id, "--batch", batch_id, "--raw0", str(raw0_ext), "--delivery-id", "DEL_001"],
        )
        self.assertEqual(rc, 0, (out, err))
        return ndir, bdir, batch_id, out["raw0_sha"]


class TestPathContainmentAndTier1Batch(HelperTestBase):
    def test_identifier_safety_path_containment_and_windows_junction_escape(self) -> None:
        ndir = self.create_novel("SYNTH_ALPHA")
        other = self.create_novel("SYNTH_BETA")
        rc, out, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_ALPHA", "--range", "1-2", "--session", "S1"])
        self.assertEqual(rc, 0, out)
        bdir = ndir / "batches" / "C1_2"
        src = bdir / "SOURCE_CLEAN.txt"
        _write_bytes(src, "第1章 一\n\n青云剑宗青云剑宗\n\n第2章 二\n\n青云剑宗\n".encode("utf-8"))

        # Unsafe identifiers -> exit 5
        for bad_id in ("CON", "NUL", "a..b", "C1_2.", "../evil"):
            rc, _, _ = self.run_cli("batch.py", ["start", "--novel", bad_id, "--range", "1-2", "--session", "S1"])
            self.assertEqual(rc, 5, bad_id)

        # Edition > 40 chars -> exit 5
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_ALPHA", "--range", "3-4", "--edition", "e" * 41, "--session", "S1"])
        self.assertEqual(rc, 5)

        # Output outside staging / aliasing input / targeting canonical -> exit 5
        for bad_out in (
            bdir / "BATCH_STATE.json",
            src,
            ndir / "MASTER_GLOSSARY.json",
            ndir / "SOURCE" / "ORIGINAL" / "evil.json",
            bdir / "staging" / ".." / "escape.json",
        ):
            rc, _, _ = self.run_cli(
                "batch.py",
                ["pending-terms", "--novel", "SYNTH_ALPHA", "--batch", "C1_2", "--source-clean", str(src), "--out", str(bad_out)],
            )
            self.assertEqual(rc, 5, str(bad_out))

        # Cross-novel input path -> exit 5
        other_src = other / "SOURCE" / "ORIGINAL" / "leak.txt"
        _write_bytes(other_src, "第1章 密\n\n内容\n".encode("utf-8"))
        rc, _, _ = self.run_cli(
            "batch.py",
            ["pending-terms", "--novel", "SYNTH_ALPHA", "--batch", "C1_2", "--source-clean", str(other_src), "--out", str(bdir / "staging" / "p.json")],
        )
        self.assertEqual(rc, 5)

        # Real Windows directory junction inside staging pointing outside staging -> exit 5
        if os.name == "nt":
            outside_dir = self.ws / "outside_escape_target"
            outside_dir.mkdir(parents=True, exist_ok=True)
            junc = bdir / "staging" / "junc_escape"
            mk = subprocess.run(["cmd", "/c", "mklink", "/J", str(junc), str(outside_dir)], capture_output=True, text=True)
            self.assertEqual(mk.returncode, 0, mk.stderr)
            rc, _, _ = self.run_cli(
                "batch.py",
                ["pending-terms", "--novel", "SYNTH_ALPHA", "--batch", "C1_2", "--source-clean", str(src), "--out", str(junc / "escaped.json")],
            )
            self.assertEqual(rc, 5)

    def test_range_normalization_bridge_guard_disjoint_overlap_and_multi_edition(self) -> None:
        for expr in ("201-300", "c201-300", "chương 201-300", "C201_300"):
            rc, out, _ = self.run_cli("batch.py", ["parse-range", "--expr", expr])
            self.assertEqual(rc, 0)
            self.assertEqual(out["canonical"], "C201_300")
        rc, _, _ = self.run_cli("batch.py", ["parse-range", "--expr", "300-201"])
        self.assertEqual(rc, 2)

        # Bridge Guard on UNRESOLVED novel
        ndir_u = self.create_novel("SYNTH_UNRES", authority_state="UNRESOLVED")
        rc, _, _ = self.run_cli("integrity.py", ["bridge-guard", "--novel", "SYNTH_UNRES", "--range", "1-10"])
        self.assertEqual(rc, 3)
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_UNRES", "--range", "1-10", "--session", "S1"])
        self.assertEqual(rc, 3)
        self.assertFalse((ndir_u / "batches" / "C1_10").exists())

        # Missing --reason with --allow-unresolved-source fails (exit 3); direct --allow-unresolved-source --reason passes (exit 0)
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_UNRES", "--range", "1-10", "--session", "S1", "--allow-unresolved-source"])
        self.assertEqual(rc, 3)

        rc, out, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_UNRES", "--range", "1-10", "--session", "S1", "--allow-unresolved-source", "--reason", "Owner approved unresolved draft"])
        self.assertEqual(rc, 0, out)

        # Multi-edition disjoint vs overlap + duplicate closed dir guard
        eds = [
            {"edition_id": "ed_a", "label": "Edition A", "source_relpath": "SOURCE/ORIGINAL/", "status": "PRIMARY"},
            {"edition_id": "ed_b", "label": "Edition B", "source_relpath": "SOURCE/WITNESSES/", "status": "WITNESS"},
        ]
        ndir_m = self.create_novel("SYNTH_MULTI", editions=eds)
        rc, o1, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_MULTI", "--edition", "ed_a", "--range", "201-400", "--session", "SA1"])
        self.assertEqual(rc, 0, o1)
        self.assertEqual(o1["batch_id"], "ed_a__C201_400")

        # Adjacent disjoint 401-600 succeeds
        rc, o2, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_MULTI", "--edition", "ed_a", "--range", "401-600", "--session", "SA2"])
        self.assertEqual(rc, 0, o2)

        # Overlapping 350-450 fails (exit 5)
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_MULTI", "--edition", "ed_a", "--range", "350-450", "--session", "SA3"])
        self.assertEqual(rc, 5)

        # Same range on different edition (ed_b WITNESS with direct override) succeeds cleanly
        rc, o3, _ = self.run_cli(
            "batch.py",
            ["start", "--novel", "SYNTH_MULTI", "--edition", "ed_b", "--range", "201-400", "--session", "SB1", "--allow-unresolved-source", "--reason", "Owner approved witness edition"],
        )
        self.assertEqual(rc, 0, o3)
        self.assertEqual(o3["batch_id"], "ed_b__C201_400")

        # Close SA1 with --force-abandon, then restarting same range fails because dir exists on disk (exit 5)
        rc, _, _ = self.run_cli("batch.py", ["close", "--novel", "SYNTH_MULTI", "--batch", "ed_a__C201_400", "--session", "WRONG", "--force-abandon"])
        self.assertEqual(rc, 5)  # Ownership required even on --force-abandon!
        rc, _, _ = self.run_cli("batch.py", ["close", "--novel", "SYNTH_MULTI", "--batch", "ed_a__C201_400", "--session", "SA1", "--force-abandon"])
        self.assertEqual(rc, 0)
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_MULTI", "--edition", "ed_a", "--range", "201-400", "--session", "SA4"])
        self.assertEqual(rc, 5)

    def test_resume_handover_ledger_truncation_and_rules_version_alert(self) -> None:
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0()
        # Append 1 valid line + 1 partial trailing crash line to QA_LEDGER.jsonl
        rec1 = _make_ledger_record("OP_1", 1, "radar_done", input_sha=raw0_sha)
        (bdir / "QA_LEDGER.jsonl").write_bytes((json.dumps(rec1) + "\n{\"broken_partial_crash").encode("utf-8"))

        # Bump SYSTEM_VERSIONS.json rules_version
        sv_path = self.ws / "shared" / "system_patches" / "SYSTEM_VERSIONS.json"
        sv = json.loads(sv_path.read_text(encoding="utf-8"))
        sv["rules_version"] = 2
        _write_json(sv_path, sv)

        # Unauthorized session blocked (exit 5)
        rc, _, _ = self.run_cli("batch.py", ["resume", "--novel", "SYNTH_ALPHA", "--batch", bid, "--session", "SES_INTRUDER"])
        self.assertEqual(rc, 5)

        # Clean wave handover with --from-session rotates session & increments slot_generation + truncates partial line
        rc, out, err = self.run_cli(
            "batch.py",
            ["resume", "--novel", "SYNTH_ALPHA", "--batch", bid, "--session", "SES_002", "--from-session", "SES_001"],
        )
        self.assertEqual(rc, 0, (out, err))
        self.assertTrue(out["session_rotated"])
        self.assertEqual(out["slot_generation"], 2)
        self.assertTrue(out["truncated_trailing_ledger_line"])
        self.assertTrue(out["system_rules_changed"])
        self.assertEqual(len((bdir / "QA_LEDGER.jsonl").read_text(encoding="utf-8").splitlines()), 1)

        # CEO force takeover receipt
        tk_path = bdir / "deliveries" / "takeover.json"
        _write_json(tk_path, {"ceo_approved": True, "novel_id": "SYNTH_ALPHA", "batch_id": bid, "new_session_id": "SES_003"})
        rc, out2, _ = self.run_cli(
            "batch.py",
            ["resume", "--novel", "SYNTH_ALPHA", "--batch", bid, "--session", "SES_003", "--ceo-force-session-takeover", str(tk_path)],
        )
        self.assertEqual(rc, 0, out2)
        self.assertEqual(out2["slot_generation"], 3)

    def test_check_source_gb18030_body_missing_exclude_and_slice_modes(self) -> None:
        ndir = self.create_novel("SYNTH_GB", source_encoding="gb18030", source_eol="CRLF", blank_line_policy="zero_blank_lines")
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_GB", "--range", "1-3", "--session", "S1"])
        self.assertEqual(rc, 0)
        bdir = ndir / "batches" / "C1_3"

        # Invalid GB18030 byte sequence -> exit 6
        bad_gb = bdir / "staging" / "bad.txt"
        _write_bytes(bad_gb, b"\xff\xfe\x80\x80")
        rc, _, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_GB", "--batch", "C1_3", "--source", str(bad_gb)])
        self.assertEqual(rc, 6)

        # Valid GB18030 CRLF with Ch2 BODY_MISSING -> exit 3 + staged delta emitted without touching canonical CHAPTER_MAP.csv
        cm_before_sha = cm.sha256_file(ndir / "CHAPTER_MAP.csv")
        gb_text = "第1章 开始\r\n这是正文。\r\n第2章 缺失\r\n第3章 结束\r\n这是第三章正文。\r\n"
        gb_src = bdir / "staging" / "raw_gb.txt"
        _write_bytes(gb_src, gb_text.encode("gb18030"))
        rc, out, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_GB", "--batch", "C1_3", "--source", str(gb_src), "--build-map"])
        self.assertEqual(rc, 3, out)
        self.assertEqual(cm.sha256_file(ndir / "CHAPTER_MAP.csv"), cm_before_sha)  # Canonical untouched!
        self.assertTrue((bdir / "staging" / "chapter_map_delta.jsonl").is_file())

        # With direct --exclude-chapters --reason for Ch2 -> PASS (exit 0) and active_chapters becomes [1, 3]
        rc, out2, _ = self.run_cli(
            "batch.py",
            ["check-source", "--novel", "SYNTH_GB", "--batch", "C1_3", "--source", str(gb_src), "--exclude-chapters", "2", "--reason", "Owner confirmed Ch2 missing in raw"],
        )
        self.assertEqual(rc, 0, out2)
        self.assertEqual(out2["active_chapters"], [1, 3])

        # Test slice-window modes on standard W4 batch (E05: RAW0 == Reader omits RAW0_slice.txt; emitted when differing)
        ndir2, bdir2, bid2, _ = self.setup_w2_and_raw0("SYNTH_SLICE")
        for mode, expected_files in (
            ("w2-source", {"SOURCE_CLEAN_slice.txt", "MASTER_GLOSSARY_slice.json", "PREVIOUS_READER_excerpt.txt", "slice_manifest.json"}),
            ("w4-semantic", {"SOURCE_CLEAN_slice.txt", "Reader_CURRENT_slice.txt", "BATCH_GLOSSARY_slice.json", "NEGATIVE_KEEP_slice.jsonl", "slice_manifest.json"}),
            ("w4-blind-vi", {"Reader_CURRENT_slice.txt", "slice_manifest.json"}),
        ):
            sdir = bdir2 / "staging" / f"win_{mode}"
            rc, out_s, err_s = self.run_cli(
                "batch.py",
                ["slice-window", "--novel", "SYNTH_SLICE", "--batch", bid2, "--chapters", "1-2", "--mode", mode, "--out-dir", str(sdir)],
            )
            self.assertEqual(rc, 0, (out_s, err_s))
            actual_files = {p.name for p in sdir.iterdir()}
            self.assertEqual(actual_files, expected_files, mode)
            if mode == "w4-semantic":
                self.assertTrue(out_s["raw0_identical_to_reader"])
                self.assertTrue(cm.HEX64_RE.match(out_s["raw0_slice_sha256"]))


class TestIntegrityW2W4AndA51Gates(HelperTestBase):
    def test_w2_zip_and_intake_raw0_negative_and_idempotent_guards(self) -> None:
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0()

        # Verify verify-w2-zip NEVER auto-sets gui_imported=True
        bs = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        self.assertFalse(bs["lifecycle_flags"]["gui_imported"])
        self.assertTrue(bs["lifecycle_flags"]["file_ready"])

        # Idempotent RAW0 retry -> NOOP (exit 0); different SHA -> exit 5
        raw0_file = bdir / "RAW0.txt"
        rc, out, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_ALPHA", "--batch", bid, "--raw0", str(raw0_file), "--delivery-id", "DEL_001"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(out["status"], "NOOP")

        alt_raw0 = bdir / "staging" / "alt_raw0.txt"
        _write_bytes(alt_raw0, (raw0_file.read_text(encoding="utf-8") + "\nDòng thêm.\n").encode("utf-8"))
        rc, _, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_ALPHA", "--batch", bid, "--raw0", str(alt_raw0), "--delivery-id", "DEL_001"])
        self.assertEqual(rc, 5)

        # Fresh batch for W2 & RAW0 negative traps
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_ALPHA", "--range", "4-5", "--session", "S4"])
        self.assertEqual(rc, 0)
        bdir4 = ndir / "batches" / "C4_5"
        s_sha = _write_bytes(bdir4 / "SOURCE_CLEAN.txt", "第4章 四\n\n青云剑宗。\n\n第5章 五\n\n青云。\n".encode("utf-8"))
        bg_bad_branch_c = {
            "name": "SYNTH_ALPHA_C4_5",
            "source_lang": "zh-CN",
            "target_lang": "vi-VN",
            "terms": [
                {"category": "organization", "source": "青云剑宗", "target": "SAI TEN LOCKED"},
                {"category": "organization", "source": "青云", "target": "Thanh Vân"},
            ],
        }
        bg_sha = _write_json(bdir4 / "BATCH_GLOSSARY.json", bg_bad_branch_c)
        st_sha = _write_bytes(bdir4 / "STYLE.yaml", b"translation: |-\n  - OK\n")
        z4 = bdir4 / "deliveries" / "bad.zip"
        z4.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(z4, "w") as zf:
            zf.write(bdir4 / "SOURCE_CLEAN.txt", arcname="sub/SOURCE_CLEAN.txt")  # subfolder trap!
            zf.write(bdir4 / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(bdir4 / "STYLE.yaml", arcname="STYLE.yaml")
        r4 = bdir4 / "deliveries" / "DEL_004.json"
        _write_json(
            r4,
            {
                "delivery_id": "DEL_004",
                "novel_id": "SYNTH_ALPHA",
                "edition_id": "ed_main",
                "batch_id": "C4_5",
                "source_clean_sha": s_sha,
                "batch_glossary_sha": bg_sha,
                "style_yaml_sha": st_sha,
                "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"),
                "lineage_proven": True,
                "verified_pass": False,
                "w4_watchlist": [],
            },
        )
        d4 = bdir4 / "staging" / "dec4.json"
        _write_json(d4, {"decisions": [{"term_cn": "青云", "branch": "C", "short_form": "青云", "approved": True}]})
        rc, out4, _ = self.run_cli(
            "integrity.py",
            ["verify-w2-zip", "--novel", "SYNTH_ALPHA", "--batch", "C4_5", "--zip", str(z4), "--delivery-receipt", str(r4), "--w2-decisions", str(d4)],
        )
        self.assertEqual(rc, 3)
        viols = out4["details"]["violations"]
        self.assertTrue(any("SUBFOLDER" in v for v in viols), viols)
        self.assertTrue(any("CEO_LOCK_VIOLATION" in v for v in viols), viols)
        self.assertTrue(any("BRANCH_C_SHORT_FORM" in v for v in viols), viols)

        # Unverified delivery_id blocks intake-raw0 (exit 3)
        cn_disguised = bdir4 / "staging" / "chapters (Vietnamese).txt"
        _write_bytes(cn_disguised, "第4章 四\n\n这是纯中文内容，不是越南语翻译文本。\n\n第5章 五\n\n继续纯中文内容。\n".encode("utf-8"))
        rc, _, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_ALPHA", "--batch", "C4_5", "--raw0", str(cn_disguised), "--delivery-id", "DEL_004"])
        self.assertEqual(rc, 3)

        # Even if delivery receipt is verified, Chinese content named *(Vietnamese).txt MUST fail with exit 3!
        rcpt_doc = json.loads(r4.read_text(encoding="utf-8"))
        rcpt_doc["verified_pass"] = True
        _write_json(r4, rcpt_doc)
        rc, out_cn, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_ALPHA", "--batch", "C4_5", "--raw0", str(cn_disguised), "--delivery-id", "DEL_004"])
        self.assertEqual(rc, 3)
        self.assertEqual(out_cn["code"], "CHINESE_RAW0_DETECTED")

    def test_gate_a51_positive_and_all_negative_counter_examples(self) -> None:
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0()
        reader_sha = cm.sha256_file(bdir / "Reader_CURRENT.txt")
        pkg_file = bdir / "staging" / "independent_qa_01.jsonl"
        pkg_sha = _write_bytes(
            pkg_file,
            json.dumps(
                {
                    "finding_id": "FND_001",
                    "review_mode": "INDEPENDENT",
                    "verdict": "PASS",
                    "input_sha256": raw0_sha,
                    "reader_readback_sha": reader_sha,
                }
            ).encode("utf-8") + b"\n",
        )

        # Put Ch 3 on HOLD via direct --reason (auto-writes hold audit record under deliveries/)
        rc, out, _ = self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "3", "--reason", "Hold Ch 3 pending source check", "--blocking-findings", "FND_HOLD_3"])
        self.assertEqual(rc, 0, out)

        valid_records = [
            _make_ledger_record("OP_R1", 1, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S1", 1, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R2", 2, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S2", 2, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record(
                "OP_B1", 1, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified",
                finding_id="FND_001", root_issue_id="ROOT_1", candidate_key="C1:L3",
                review_mode="INDEPENDENT", verdict="PASS", review_package_sha=pkg_sha,
                reader_readback_sha=reader_sha, blocking_level="A", fix_loop_count=1,
                evidence_ref="staging/independent_qa_01.jsonl", readback_sha=reader_sha,
            ),
            _make_ledger_record(
                "OP_H3", 3, "hold", input_sha=raw0_sha, action="UNRESOLVED", action_status="hold_receipted",
                finding_id="FND_HOLD_3", blocking_level="B", evidence_ref="deliveries/hold_c3.json",
            ),
            _make_ledger_record("OP_SUM", None, "summary", action="SUMMARY", action_status="summary_recorded"),
        ]
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(valid_records))
        self.assertEqual(
            self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "1-2", "--input-sha", raw0_sha])[0],
            0,
        )

        # Positive A51 PASS
        rc, out, err = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc, 0, (out, err))

        # Negative 0: Forged/mismatched review_package_sha256 vs on-disk evidence file -> exit 3!
        bad0 = copy.deepcopy(valid_records)
        bad0[4]["review_package_sha256"] = "1" * 64
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(bad0))
        rc, out0, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc, 3, out0)
        self.assertTrue(any("REVIEW_PKG_SHA_MISMATCH" in v for v in out0["details"]["violations"]))

        # Negative 1: SELF_REVIEW substitution on Blocking finding -> exit 3
        bad1 = copy.deepcopy(valid_records)
        bad1[4]["review_mode"] = "SELF_REVIEW"
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(bad1))
        rc, _, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc, 3)

        # Negative 2: BLIND_CONTEXT_CONTAMINATED anywhere -> exit 3
        bad2 = copy.deepcopy(valid_records)
        bad2.append(_make_ledger_record("OP_CONTAM", 2, "verified", input_sha=raw0_sha, verdict="BLIND_CONTEXT_CONTAMINATED"))
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(bad2))
        rc, _, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc, 3)

        # Negative 3: Unresolved fix_loop_count == 2 -> exit 3
        bad3 = copy.deepcopy(valid_records)
        bad3.append(
            _make_ledger_record(
                "OP_LOOP", 2, "patched", input_sha=raw0_sha, action="FIX", action_status="open",
                finding_id="FND_LOOP", root_issue_id="ROOT_2", candidate_key="C2:L2",
                review_mode="INDEPENDENT", verdict="FAIL", blocking_level="B", fix_loop_count=2,
            )
        )
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(bad3))
        rc, _, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc, 3)

        # Negative 4: Missing W1-W4 summary -> exit 3
        bad4 = [r for r in valid_records if r["state"] != "summary"]
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(bad4))
        rc, _, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc, 3)

        # Restore valid ledger and verify batch.py close succeeds with A51 verified!
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(valid_records))
        rc, out_c, err_c = self.run_cli("batch.py", ["close", "--novel", "SYNTH_ALPHA", "--batch", bid, "--session", "SES_001"])
        self.assertEqual(rc, 0, (out_c, err_c))
        self.assertTrue(out_c["a51_verified"])


class TestTier2GuardedPatchRollbackAndCrashRecovery(HelperTestBase):
    def test_msvcrt_non_blocking_lock_busy_and_release(self) -> None:
        ndir, bdir, bid, _ = self.setup_w2_and_raw0()
        lock_file = cm.get_os_lock_dir(self.ws) / f"novel_{ndir.name}.lock"
        holder_code = (
            "import os, sys\n"
            "p = sys.argv[1]\n"
            "fd = os.open(p, os.O_RDWR | os.O_CREAT | getattr(os, 'O_BINARY', 0), 0o666)\n"
            "if os.fstat(fd).st_size == 0: os.write(fd, b'\\0')\n"
            "os.lseek(fd, 0, os.SEEK_SET)\n"
            "if os.name == 'nt':\n"
            "    import msvcrt\n"
            "    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)\n"
            "else:\n"
            "    import fcntl\n"
            "    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
            "sys.stdout.write('LOCKED\\n'); sys.stdout.flush()\n"
            "sys.stdin.readline()\n"
            "os.lseek(fd, 0, os.SEEK_SET)\n"
            "if os.name == 'nt':\n"
            "    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)\n"
            "else:\n"
            "    fcntl.flock(fd, fcntl.LOCK_UN)\n"
            "os.close(fd)\n"
        )
        proc = subprocess.Popen(
            [sys.executable, "-c", holder_code, str(lock_file)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=cm.build_clean_subprocess_env(),
        )
        try:
            q: queue.Queue[str] = queue.Queue()

            def _reader() -> None:
                try:
                    if proc.stdout:
                        q.put(proc.stdout.readline().strip())
                except Exception as exc:
                    q.put(f"ERR:{exc}")

            t = threading.Thread(target=_reader, daemon=True)
            t.start()
            self.assertEqual(q.get(timeout=10), "LOCKED")
            rc, out, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_ALPHA", "--batch", bid])
            self.assertEqual(rc, 4, out)
            self.assertEqual(out["code"], "LOCK_BUSY")
        finally:
            if proc.stdin:
                try:
                    proc.stdin.write("release\n")
                    proc.stdin.flush()
                except OSError:
                    pass
                try:
                    proc.stdin.close()
                except OSError:
                    pass
            if proc.stdout:
                try:
                    proc.stdout.close()
                except OSError:
                    pass
            if proc.stderr:
                try:
                    proc.stderr.close()
                except OSError:
                    pass
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)

        # Immediately after child releases lock, diff-master succeeds
        rc, out2, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc, 0, out2)

    def test_apply_reader_guards_and_3_case_rollback(self) -> None:
        ndir, bdir, bid, _ = self.setup_w2_and_raw0()
        # Add NEGATIVE_KEEP guard on Ch 2
        nk_rec = {
            "keep_id": "NK_01", "type": "usage_correct", "chapter_id": 2,
            "source_exact": "gió thổi vi vu", "coord_mode": "absolute_line",
            "anchor_ref": "L8", "verdict_tag": "KEEP", "reason": "Verified prose",
            "scope": "chapter", "provenance": "test", "unchanged_verified": True,
        }
        _write_bytes(ndir / "NEGATIVE_KEEP.jsonl", cm.dump_jsonl_bytes([nk_rec]))

        reader = bdir / "Reader_CURRENT.txt"
        orig_sha = cm.sha256_file(reader)

        # Guard 1: NEGATIVE_KEEP violation -> exit 5
        p_nk = bdir / "staging" / "p_nk.json"
        _write_json(p_nk, {
            "expected_before_sha": orig_sha, "coord_mode": "anchor_quote",
            "edits": [{"chapter_id": 2, "anchor": "gió thổi vi vu", "expected_before": "gió thổi vi vu", "replacement": "gió thổi mạnh"}],
        })
        rc, out, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_ALPHA", "--batch", bid, "--patch-file", str(p_nk)])
        self.assertEqual(rc, 5)
        self.assertEqual(out["code"], "NEGATIVE_KEEP_VIOLATION")

        # Guard 2: ceo_lock target violation -> exit 5
        p_lock = bdir / "staging" / "p_lock.json"
        _write_json(p_lock, {
            "expected_before_sha": orig_sha, "coord_mode": "anchor_quote",
            "edits": [{"chapter_id": 1, "anchor": "Thanh Vân Kiếm Tông", "expected_before": "Thanh Vân Kiếm Tông", "replacement": "Thanh Vân Phái"}],
        })
        rc, out, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_ALPHA", "--batch", bid, "--patch-file", str(p_lock)])
        self.assertEqual(rc, 5)
        self.assertEqual(out["code"], "CEO_LOCK_VIOLATION")

        # Commit A on Ch 1 (anchor_quote) -> OK
        p_a = bdir / "staging" / "p_a.json"
        _write_json(p_a, {
            "delta_id": "DLT_R_A", "expected_before_sha": orig_sha, "coord_mode": "anchor_quote",
            "edits": [{"chapter_id": 1, "anchor": "tổng cộng có 100 đệ tử", "expected_before": "100 đệ tử", "replacement": "một trăm đệ tử", "reason": "polish"}],
        })
        rc, out_a, err_a = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_ALPHA", "--batch", bid, "--patch-file", str(p_a)])
        self.assertEqual(rc, 0, (out_a, err_a))
        sha_after_a = out_a["after_sha"]

        # Case 1 Rollback (no intervening commit) -> exact 100% byte restoration
        rc, rb1, _ = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_ALPHA", "--batch", bid, "--delta-id", "DLT_R_A"])
        self.assertEqual(rc, 0, rb1)
        self.assertTrue(rb1["exact_byte_restored"])
        self.assertEqual(cm.sha256_file(reader), orig_sha)

        # Re-apply A2 on Ch 1 + Intervening commit B on unrelated Ch 3 (nonempty_index)
        p_a2 = bdir / "staging" / "p_a2.json"
        _write_json(p_a2, {
            "delta_id": "DLT_R_A2", "expected_before_sha": orig_sha, "coord_mode": "absolute_line",
            "edits": [{"line": 3, "chapter_id": 1, "expected_before": "100 đệ tử", "replacement": "một trăm đệ tử"}],
        })
        rc, out_a2, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_ALPHA", "--batch", bid, "--patch-file", str(p_a2)])
        self.assertEqual(rc, 0, out_a2)

        p_b = bdir / "staging" / "p_b.json"
        _write_json(p_b, {
            "delta_id": "DLT_R_B", "expected_before_sha": out_a2["after_sha"], "coord_mode": "anchor_quote",
            "edits": [{"chapter_id": 3, "anchor": "đường núi tĩnh lặng", "expected_before": "đường núi tĩnh lặng", "replacement": "con đường núi yên ả"}],
        })
        rc, out_b, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_ALPHA", "--batch", bid, "--patch-file", str(p_b)])
        self.assertEqual(rc, 0, out_b)

        # Case 2 Rollback A2 with unrelated B -> preserves B (Ch 3), reverts A2 (Ch 1)!
        rc, rb2, _ = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_ALPHA", "--batch", bid, "--delta-id", "DLT_R_A2"])
        self.assertEqual(rc, 0, rb2)
        self.assertTrue(rb2["intervening_commits_preserved"])
        live_txt = reader.read_text(encoding="utf-8")
        self.assertIn("100 đệ tử", live_txt)
        self.assertIn("con đường núi yên ả", live_txt)

        # Case 3 Rollback conflict when intervening commit C overwrote B's SAME span -> exit 5
        p_c = bdir / "staging" / "p_c.json"
        _write_json(p_c, {
            "delta_id": "DLT_R_C", "expected_before_sha": cm.sha256_file(reader), "coord_mode": "anchor_quote",
            "edits": [{"chapter_id": 3, "anchor": "con đường núi yên ả", "expected_before": "con đường núi yên ả", "replacement": "đường núi vắng lặng"}],
        })
        rc, _, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_ALPHA", "--batch", bid, "--patch-file", str(p_c)])
        self.assertEqual(rc, 0)
        rc, rb3, _ = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_ALPHA", "--batch", bid, "--delta-id", "DLT_R_B"])
        self.assertEqual(rc, 5)
        self.assertEqual(rb3["code"], "ROLLBACK_CONFLICT_OVERWRITTEN")

        # Mark Ch 3 POSTED -> rollback of DLT_R_C blocked (exit 5) unless --ceo-override-posted
        self._mark_batch_postable(bdir, reader)
        rc, _, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_ALPHA", "--batch", bid, "--range", "3-3", "--reader", str(reader)])
        self.assertEqual(rc, 0)
        rc, rb_post, _ = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_ALPHA", "--batch", bid, "--delta-id", "DLT_R_C"])
        self.assertEqual(rc, 5)
        self.assertEqual(rb_post["code"], "POSTED_CHAPTER_GUARD")

    def test_tier2_7file_commit_diff_master_selective_stale_and_tier2_rollback(self) -> None:
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0()
        # Commit delta A touching all 7 Tier-2 files (adding term matching Ch 1, rule, profile key, etc.)
        deltas_a = bdir / "staging" / "deltas_a.jsonl"
        ops_a = [
            {
                "delta_id": "DLT_T2_A",
                "target": "MASTER_GLOSSARY.json",
                "op": "add",
                "term": _make_master_term("T_LINFENG", "林风", "Lâm Phong", category="entity.character", gender="male", occurrences={bid: [1]}),
            },
            {
                "target": "NEGATIVE_KEEP.jsonl",
                "op": "add",
                "record": {
                    "keep_id": "NK_A1", "type": "usage_correct", "chapter_id": 1,
                    "source_exact": "đạo Hư Ảnh", "coord_mode": "anchor_quote",
                    "anchor_ref": "đạo Hư Ảnh", "verdict_tag": "KEEP", "reason": "Confirmed",
                    "scope": "chapter", "provenance": "test", "unchanged_verified": True,
                },
            },
            {
                "target": "ISSUES_AND_LESSONS.csv",
                "op": "add",
                "affected_chapters": [1],
                "row": {
                    "issue_id": "ISS_001", "stage": "W4", "root_cause_type": "MISSING_RULE",
                    "owner_job": "JOB2_TERMINOLOGY", "consumer": "W4_radar", "status": "CLOSED",
                    "rule_or_guard_ref": "S01-R01", "summary": "Test lesson",
                    "created_at": "2026-12-01", "updated_at": "2026-12-01",
                },
            },
            {
                "target": "CHAPTER_MAP.csv",
                "op": "add",
                "row": {
                    "canonical_chapter": "1", "physical_index": "1", "logical_index": "1", "publish_index": "1",
                    "edition_id": "ed_main", "title": "Ch 1", "status": "NORMAL", "posted": "false",
                    "posted_reader_relpath": "", "chapter_byte_sha256": "", "notes": "",
                },
            },
            {
                "target": "CANON_STYLE.md",
                "mode": "append_rule",
                "section_id": "S01_VOICE_AND_PRONOUNS",
                "rule_id": "S01-R01",
                "content": "`[status: active]` `[scope: global]` Keep Lâm Phong register crisp.",
                "scan_tokens": ["Lâm Phong"],
            },
            {
                "target": "DOMAIN_ERRORS_AND_LORE.md",
                "mode": "append_rule",
                "section_id": "D02_TRANSLATION_FAILURE_FAMILIES",
                "rule_id": "D02-R01",
                "content": "Watch 林风 pronoun drift.",
                "scan_tokens": ["林风"],
            },
            {
                "target": "NOVEL_PROFILE.json",
                "mode": "patch_keys",
                "key_patches": {"q1_editorial_allowed": {"expected_before": False, "after": True}},
            },
        ]
        _write_bytes(deltas_a, cm.dump_jsonl_bytes(ops_a))
        rc, out_a, err_a = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(deltas_a)])
        self.assertEqual(rc, 0, (out_a, err_a))
        self.assertEqual(len(out_a["modified_files"]), 7)
        self.assertEqual(out_a["authority_version"], 2)

        # Idempotent re-commit -> NOOP
        rc, out_noop, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(deltas_a)])
        self.assertEqual(rc, 0, out_noop)
        self.assertEqual(out_noop["status"], "NOOP")

        # Mark Ch 1, 2, 3 reviewed at authority_version 2 first, then commit targeted glossary addition matching ONLY Ch 2!
        rc, _, _ = self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])
        self.assertEqual(rc, 0)

        deltas_b = bdir / "staging" / "deltas_b.jsonl"
        ops_b = [
            {
                "delta_id": "DLT_T2_B",
                "target": "MASTER_GLOSSARY.json",
                "op": "add",
                "term": _make_master_term("T_CLOUD", "白云", "Bạch Vân", category="lore.phenomenon"),
            }
        ]
        _write_bytes(deltas_b, cm.dump_jsonl_bytes(ops_b))
        rc, out_b, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(deltas_b)])
        self.assertEqual(rc, 0, out_b)
        self.assertEqual(out_b["authority_version"], 3)

        # diff-master MUST mark ONLY Ch 2 stale (where 白云 appears) and advance unaffected Ch 1 & Ch 3 to version 3!
        rc, dm, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc, 0, dm)
        self.assertEqual(list(dm["marked_stale"].keys()), ["2"])
        self.assertEqual(dm["advanced_unaffected"], [1, 3])

        # Mark Ch 2 reviewed -> subsequent diff-master MUST NOT re-stale Ch 2 (zero infinite re-staling!)
        rc, _, _ = self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "2", "--input-sha", raw0_sha])
        self.assertEqual(rc, 0)
        rc, dm2, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc, 0, dm2)
        self.assertEqual(dm2["marked_stale"], {})

        # Novel-level Tier-2 rollback of DLT_T2_A (without --batch) while preserving intervening commit DLT_T2_B (T_CLOUD)!
        rc, rb_t2, err_rb = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_ALPHA", "--delta-id", "DLT_T2_A"])
        self.assertEqual(rc, 0, (rb_t2, err_rb))
        mg_now = json.loads((ndir / "MASTER_GLOSSARY.json").read_text(encoding="utf-8"))
        sources_now = {t["source"] for t in mg_now["terms"]}
        self.assertNotIn("林风", sources_now)  # Reverted from DLT_T2_A
        self.assertIn("白云", sources_now)     # Preserved from intervening DLT_T2_B!

    def test_crash_between_writes_recovery_start_and_commit_deltas(self) -> None:
        ndir, bdir, bid, _ = self.setup_w2_and_raw0()

        # 1. Crash during batch.py start strictly after target 1 (ACTIVE_BATCHES + BATCH_STATE written, batches/C10_12 created, snapshot not yet written)
        ab_before = cm.sha256_file(ndir / "ACTIVE_BATCHES.json")
        rc_crash, _, _ = self.run_cli(
            "batch.py",
            ["start", "--novel", "SYNTH_ALPHA", "--range", "10-12", "--session", "S_CRASH"],
            env_extra={"NWU_TEST_MODE": "1", "NWU_TEST_CRASH_AFTER_TARGET_INDEX": "1"},
        )
        self.assertEqual(rc_crash, 99)
        self.assertTrue((ndir / "batches" / "C10_12").exists())  # Partially created before crash
        self.assertNotEqual(cm.sha256_file(ndir / "ACTIVE_BATCHES.json"), ab_before)

        # Next novel-locked command recovers intent, rolls back ACTIVE_BATCHES.json AND deletes orphaned batches/C10_12!
        rc_rec, out_rec, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc_rec, 0, out_rec)
        self.assertEqual(cm.sha256_file(ndir / "ACTIVE_BATCHES.json"), ab_before)
        self.assertFalse((ndir / "batches" / "C10_12").exists())

        # 2. Crash during guarded_patch.py commit-deltas between MASTER_GLOSSARY.json and CHAPTER_MAP.csv
        mg_before = cm.sha256_file(ndir / "MASTER_GLOSSARY.json")
        cm_before = cm.sha256_file(ndir / "CHAPTER_MAP.csv")
        d_crash = bdir / "staging" / "d_crash.jsonl"
        _write_bytes(
            d_crash,
            cm.dump_jsonl_bytes(
                [
                    {"target": "MASTER_GLOSSARY.json", "op": "add", "term": _make_master_term("T_CR", "铁剑", "Thiết Kiếm", category="object.weapon")},
                    {
                        "target": "CHAPTER_MAP.csv", "op": "add",
                        "row": {
                            "canonical_chapter": "1", "physical_index": "1", "logical_index": "1", "publish_index": "1",
                            "edition_id": "ed_main", "title": "Ch 1", "status": "NORMAL", "posted": "false",
                            "posted_reader_relpath": "", "chapter_byte_sha256": "", "notes": "",
                        },
                    },
                ]
            ),
        )
        rc_c2, _, _ = self.run_cli(
            "guarded_patch.py",
            ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(d_crash)],
            env_extra={"NWU_TEST_MODE": "1", "NWU_TEST_CRASH_AFTER_TARGET_INDEX": "0"},
        )
        self.assertEqual(rc_c2, 99)
        self.assertNotEqual(cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), mg_before)

        # Recovery restores BOTH files to exact pre-crash SHAs!
        rc_r2, out_r2, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc_r2, 0, out_r2)
        self.assertEqual(cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), mg_before)
        self.assertEqual(cm.sha256_file(ndir / "CHAPTER_MAP.csv"), cm_before)

        # 3. Corrupted intent file & corrupted .active_helpers.json MUST fail closed (never silently deleted/ignored!)
        corrupt_intent = ndir / "history" / "intent_OP_CORRUPT.json"
        _write_bytes(corrupt_intent, b"{broken_intent_json")
        rc_ci, out_ci, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc_ci, 6, out_ci)
        self.assertTrue(corrupt_intent.exists())
        corrupt_intent.unlink()

        lease_file = cm._active_helpers_path(self.ws)
        _write_bytes(lease_file, b"{corrupt_lease_registry")
        rc_cl, out_cl, _ = self.run_cli("batch.py", ["parse-range", "--expr", "1-2"])
        self.assertEqual(rc_cl, 4, out_cl)
        self.assertEqual(out_cl["code"], "ACTIVE_HELPERS_REGISTRY_CORRUPT")
        lease_file.unlink()

        # 4. Duplicate delta_id rejected with exit 5
        p_dup = bdir / "staging" / "p_dup.json"
        _write_json(p_dup, {
            "delta_id": "DLT_DUP_1",
            "expected_before_sha": cm.sha256_file(bdir / "Reader_CURRENT.txt"),
            "coord_mode": "anchor_quote",
            "edits": [{"chapter_id": 1, "anchor": "100 đệ tử", "expected_before": "100 đệ tử", "replacement": "100 môn đồ"}],
        })
        rc_d1, _, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_ALPHA", "--batch", bid, "--patch-file", str(p_dup)])
        self.assertEqual(rc_d1, 0)
        _write_json(p_dup, {
            "delta_id": "DLT_DUP_1",
            "expected_before_sha": cm.sha256_file(bdir / "Reader_CURRENT.txt"),
            "coord_mode": "anchor_quote",
            "edits": [{"chapter_id": 1, "anchor": "100 môn đồ", "expected_before": "100 môn đồ", "replacement": "100 đệ tử"}],
        })
        rc_d2, out_d2, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_ALPHA", "--batch", bid, "--patch-file", str(p_dup)])
        self.assertEqual(rc_d2, 5, out_d2)
        self.assertEqual(out_d2["code"], "DUPLICATE_DELTA_ID")


class TestW5ExportRadarAndTier3SystemPatches(HelperTestBase):
    def test_w5_export_posted_byte_guard_republish_receipt_and_hold_omission(self) -> None:
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0()
        reader = bdir / "Reader_CURRENT.txt"

        # Mark Ch 1 POSTED and Ch 3 HOLD
        self._mark_batch_postable(bdir, reader)
        rc, out_p, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_ALPHA", "--batch", bid, "--range", "1-1", "--reader", str(reader)])
        self.assertEqual(rc, 0, out_p)
        ch1_posted_sha = out_p["updated_chapters"][0]["chapter_byte_sha256"]

        # Re-mark Ch 1 identical -> NOOP (exit 0)
        rc, out_np, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_ALPHA", "--batch", bid, "--range", "1-1", "--reader", str(reader)])
        self.assertEqual(rc, 0)
        self.assertEqual(out_np["status"], "NOOP")

        rc, _, _ = self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "3", "--reason", "Hold Ch 3"])
        self.assertEqual(rc, 0)

        self._make_w4_a51_ready("SYNTH_ALPHA", bid, [1, 2], raw0_sha, cm.sha256_file(reader), hold_chapters=[3])

        out_zip = bdir / "exports" / "release_c2.zip"
        # HOLD chapter in Hako -> exit 3
        rc, _, _ = self.run_cli("export.py", ["w5-zip", "--novel", "SYNTH_ALPHA", "--batch", bid, "--hako-range", "2-3", "--out-zip", str(out_zip)])
        self.assertEqual(rc, 3)

        # POSTED chapter in Hako without override -> exit 5
        rc, _, _ = self.run_cli("export.py", ["w5-zip", "--novel", "SYNTH_ALPHA", "--batch", bid, "--hako-range", "1-2", "--out-zip", str(out_zip)])
        self.assertEqual(rc, 5)

        # Positive export of Hako Ch 2: 1 flat ZIP / 2 TXT, Ch 1 exact POSTED SHA preserved in FULL Reader, Ch 3 HOLD omitted!
        rc, out_z, err_z = self.run_cli("export.py", ["w5-zip", "--novel", "SYNTH_ALPHA", "--batch", bid, "--hako-range", "2-2", "--out-zip", str(out_zip)])
        self.assertEqual(rc, 0, (out_z, err_z))
        with zipfile.ZipFile(out_zip, "r") as zf:
            self.assertIsNone(zf.testzip())
            names = zf.namelist()
            self.assertEqual(len(names), 2)
            self.assertTrue(all("/" not in n and "\\" not in n for n in names))
            full_name = [n for n in names if "FULL_Reader" in n][0]
            hako_name = [n for n in names if "Hako" in n][0]
            full_bytes = zf.read(full_name)
            hako_text = zf.read(hako_name).decode("utf-8")
            self.assertNotIn("Chương 3:", full_bytes.decode("utf-8"))  # HOLD prose omitted!
            self.assertIn("PS: Cảm ơn", full_bytes.decode("utf-8"))    # Preserved in FULL Reader
            self.assertIn("*** Chương 2:", hako_text)
            # Verify Ch 1 slice inside FULL Reader has 100% identical byte SHA!
            prof = cm.load_novel_profile(self.ws, ndir)
            full_slices = {s.chapter_num: s for s in cm.parse_chapters_from_bytes(full_bytes, prof, mode="reader")}
            self.assertEqual(full_slices[1].sha256, ch1_posted_sha)

        # 1. Raw out-of-band drift in Reader_CURRENT.txt -> fails with exit 5 (READER_CURRENT_SHA_MISMATCH)
        orig_reader_bytes = reader.read_bytes()
        drifted = reader.read_text(encoding="utf-8").replace("100 đệ tử", "101 đệ tử")
        _write_bytes(reader, drifted.encode("utf-8"))
        rc_raw_d, out_raw_d, _ = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", "SYNTH_ALPHA", "--batch", bid, "--hako-range", "2-2", "--out-zip", str(out_zip), "--ceo-override-posted"],
        )
        self.assertEqual(rc_raw_d, 5, out_raw_d)
        self.assertEqual(out_raw_d["code"], "READER_CURRENT_SHA_MISMATCH")

        # 2. Legitimate guarded_patch apply-reader --ceo-override-posted + W5 verification ->
        #    export.py --ceo-override-posted WITHOUT republish receipt MUST FAIL (POSTED_FULL_READER_BYTE_DRIFT, exit 5)!
        _write_bytes(reader, orig_reader_bytes)
        p_c1 = bdir / "staging" / "p_c1_override.json"
        _write_json(
            p_c1,
            {
                "delta_id": "DLT_OV_C1",
                "expected_before_sha": cm.sha256_file(reader),
                "coord_mode": "anchor_quote",
                "edits": [{"chapter_id": 1, "anchor": "100 đệ tử", "expected_before": "100 đệ tử", "replacement": "101 đệ tử"}],
            },
        )
        rc_ap, out_ap, err_ap = self.run_cli(
            "guarded_patch.py",
            ["apply-reader", "--novel", "SYNTH_ALPHA", "--batch", bid, "--patch-file", str(p_c1), "--ceo-override-posted"],
        )
        self.assertEqual(rc_ap, 0, (out_ap, err_ap))
        new_r_sha = out_ap["after_sha"]
        self._make_w4_a51_ready(
            "SYNTH_ALPHA", bid, [1, 2], raw0_sha, new_r_sha, hold_chapters=[3],
            extra_records=[
                _make_ledger_record(
                    "OP_W5_OV1", 1, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified",
                    readback_sha=new_r_sha, blocking_level="NONE",
                )
            ],
        )

        rc, out_d, _ = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", "SYNTH_ALPHA", "--batch", bid, "--hako-range", "2-2", "--out-zip", str(out_zip), "--ceo-override-posted"],
        )
        self.assertEqual(rc, 5, out_d)
        self.assertEqual(out_d["code"], "POSTED_FULL_READER_BYTE_DRIFT")

        # --reason alone WITHOUT --ceo-override / --ceo-override-posted MUST ALSO FAIL (exit 5)!
        rc_no_ov, out_no_ov, _ = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", "SYNTH_ALPHA", "--batch", bid, "--hako-range", "1-2", "--out-zip", str(out_zip), "--reason", "No override flag"],
        )
        self.assertEqual(rc_no_ov, 5, out_no_ov)
        self.assertEqual(out_no_ov["code"], "POSTED_FULL_READER_BYTE_DRIFT")

        # Unified --ceo-override --reason unlocks export cleanly!
        rc, out_rp, err_rp = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", "SYNTH_ALPHA", "--batch", bid, "--hako-range", "1-2", "--out-zip", str(out_zip), "--ceo-override", "--reason", "Owner approved errata republish"],
        )
        self.assertEqual(rc, 0, (out_rp, err_rp))

    def test_radar_scan_all_detectors_and_sweep_family(self) -> None:
        ndir, bdir, bid, _ = self.setup_w2_and_raw0()
        # Craft Reader_CURRENT with intentional radar triggers (leftover CJK, broken placeholder, stray, number mismatch, reverse leak, alignment drift)
        trapped_reader = (
            "Chương 1: Sơ kiến\n\n"
            "Lâm Phong tới Thanh Vân Kiếm Tông, gặp một bóng 虚影 với [[broken và XYZSTRAY, có 999 đệ tử.\n\n"
            "Chương 2: Thí luyện\n\n"
            "Trước cổng Thanh Vân Kiếm Tông gió thổi, có Hư Ảnh tự dưng xuất hiện.\n\n"
            "Đoạn thừa 1.\n\nĐoạn thừa 2.\n\nĐoạn thừa 3.\n\nĐoạn thừa 4.\n\nĐoạn thừa 5.\n\n"
            "Chương 3: Đường về\n\n"
            "Hoàng hôn buông xuống, đường núi tĩnh lặng.\n"
        )
        reader_before_sha = _write_bytes(bdir / "Reader_CURRENT.txt", trapped_reader.encode("utf-8"))

        radar_out = bdir / "staging" / "radar.jsonl"
        rc, out, err = self.run_cli("radar.py", ["scan", "--novel", "SYNTH_ALPHA", "--batch", bid, "--out", str(radar_out)])
        self.assertEqual(rc, 0, (out, err))
        self.assertEqual(cm.sha256_file(bdir / "Reader_CURRENT.txt"), reader_before_sha)  # Never mutates!

        recs = [json.loads(ln) for ln in radar_out.read_text(encoding="utf-8").splitlines() if ln.strip()]
        kinds = {r["kind"] for r in recs}
        self.assertIn("leftover_cjk", kinds)
        self.assertIn("broken_placeholder", kinds)
        self.assertIn("watchlist_hit", kinds)
        self.assertIn("terms", kinds)
        self.assertIn("strays", kinds)
        self.assertIn("MANUAL_ALIGN_REQUIRED", kinds)
        self.assertTrue(all(r["semantic_verdict"] is None for r in recs))

        # Empty input fails closed with exit 6
        _write_bytes(bdir / "Reader_CURRENT.txt", b"")
        rc, _, _ = self.run_cli("radar.py", ["scan", "--novel", "SYNTH_ALPHA", "--batch", bid, "--out", str(radar_out)])
        self.assertEqual(rc, 6)

        # Restore and test sweep-family (literal + regex + vi_to_cn_reverse)
        _write_bytes(bdir / "Reader_CURRENT.txt", trapped_reader.encode("utf-8"))
        pat_file = bdir / "staging" / "patterns.json"
        _write_json(
            pat_file,
            {
                "family_id": "FAM_TEST",
                "patterns": [
                    {"id": "P_LIT", "mode": "literal", "target_file": "reader", "pattern": "Thanh Vân Kiếm Tông"},
                    {"id": "P_REV", "mode": "vi_to_cn_reverse", "vi_pattern": "Hư Ảnh", "cn_expected": "虚影"},
                ],
            },
        )
        fam_out = bdir / "staging" / "family_hits.jsonl"
        rc, out_f, err_f = self.run_cli("radar.py", ["sweep-family", "--novel", "SYNTH_ALPHA", "--batch", bid, "--pattern-file", str(pat_file), "--out", str(fam_out)])
        self.assertEqual(rc, 0, (out_f, err_f))
        hits = [json.loads(ln) for ln in fam_out.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertTrue(any(h["pattern_id"] == "P_LIT" for h in hits))
        self.assertTrue(any(h["pattern_id"] == "P_REV" and "source_context_sentences" in h for h in hits))

    def test_tier3_system_stage_apply_quiescent_dead_pid_reap_and_crash_recover(self) -> None:
        # Build isolated workspace with lightweight non-recursive test_helpers.py for real staging unittest verification
        with tempfile.TemporaryDirectory(prefix="nwu_t3_ws_") as t3_tmp:
            t3_ws = Path(os.path.realpath(t3_tmp))
            self._seed_workspace(t3_ws, include_mini_test_helpers=True)

            # Create a novel with an active in_progress batch to test quiescent boundary
            ndir = t3_ws / "novels" / "SYNTH_T3"
            shutil.copytree(t3_ws / "novels" / "_template", ndir)
            prof = json.loads((ndir / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
            prof["novel_id"] = "SYNTH_T3"
            prof["display_title"] = "T3 Test"
            prof["source_authority_state"] = "PINNED_PRIMARY"
            prof["editions"][0]["status"] = "PRIMARY"
            _write_json(ndir / "NOVEL_PROFILE.json", prof)
            _write_json(ndir / "ACTIVE_BATCHES.json", {"schema_version": 1, "novel_id": "SYNTH_T3", "updated_at": None, "active_batches": []})
            _write_json(ndir / "MASTER_GLOSSARY.json", {"schema_version": 1, "novel_id": "SYNTH_T3", "updated_at": None, "terms": []})

            rc, out_s, err_s = self.run_cli("batch.py", ["start", "--novel", "SYNTH_T3", "--range", "1-2", "--session", "S_T3"], workspace=t3_ws)
            self.assertEqual(rc, 0, (out_s, err_s))

            # 1. Markdown-only patch succeeds EVEN WHILE batch is in_progress!
            agents_orig = (t3_ws / "AGENTS.md").read_bytes()
            agents_cand = t3_ws / "shared" / "system_patches" / "pending" / "_cand_agents.md"
            agents_new = agents_orig + b"\n<!-- Tier-3 doc note -->\n"
            res_sha_md = _write_bytes(agents_cand, agents_new)
            prop_md = t3_ws / "shared" / "system_patches" / "pending" / "_prop_md.json"
            _write_json(
                prop_md,
                {
                    "patch_id": "PATCH_MD_01",
                    "summary": "Doc-only Tier-3 note",
                    "changes": [
                        {
                            "target_relpath": "AGENTS.md",
                            "base_sha256": _sha256(agents_orig),
                            "result_sha256": res_sha_md,
                            "candidate_relpath": "shared/system_patches/pending/_cand_agents.md",
                        }
                    ],
                },
            )
            rc, st_md, err_md = self.run_cli("integrity.py", ["system-stage", "--proposal", str(prop_md)], workspace=t3_ws)
            self.assertEqual(rc, 0, (st_md, err_md))

            # SELF_REVIEW without ceo_fallback_signoff_ref fails (exit 3)
            qa_bad = t3_ws / "shared" / "system_patches" / "pending" / "_qa_bad.json"
            _write_json(qa_bad, {"patch_id": "PATCH_MD_01", "candidate_bundle_sha256": st_md["candidate_bundle_sha256"], "review_mode": "SELF_REVIEW", "verdict": "PASS"})
            rc, _, _ = self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_MD_01", "--qa-receipt", str(qa_bad)], workspace=t3_ws)
            self.assertEqual(rc, 3)

            # SELF_REVIEW WITH valid CEO signoff succeeds even while batch is in_progress!
            signoff = t3_ws / "shared" / "system_patches" / "pending" / "_ceo_signoff.json"
            _write_json(signoff, {"ceo_approved": True, "patch_id": "PATCH_MD_01", "candidate_bundle_sha256": st_md["candidate_bundle_sha256"]})
            qa_self = t3_ws / "shared" / "system_patches" / "pending" / "_qa_self.json"
            _write_json(
                qa_self,
                {
                    "patch_id": "PATCH_MD_01",
                    "candidate_bundle_sha256": st_md["candidate_bundle_sha256"],
                    "review_mode": "SELF_REVIEW",
                    "verdict": "PASS",
                    "ceo_fallback_signoff_ref": "shared/system_patches/pending/_ceo_signoff.json",
                },
            )
            # 1a. Level-2 behavioral doc (AGENTS.md) IS BLOCKED while batch is in_progress (Adaptive Harness 3-level Tier-3 quiescence)!
            rc_beh, out_beh, _ = self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_MD_01", "--qa-receipt", str(qa_self)], workspace=t3_ws)
            self.assertEqual(rc_beh, 3, out_beh)
            self.assertEqual(out_beh["code"], "TIER3_QUIESCENT_BOUNDARY_BLOCKED")
            self.assertEqual(out_beh["details"]["quiescence_level"], "LEVEL_2_BEHAVIORAL_DOC")

            # 1b. Level-1 pure descriptive doc (workflow/helpers/CLI_INTERFACE.md) succeeds EVEN WHILE batch is in_progress!
            cli_orig = (t3_ws / "workflow" / "helpers" / "CLI_INTERFACE.md").read_bytes()
            cli_cand = t3_ws / "shared" / "system_patches" / "pending" / "_cand_cli.md"
            res_sha_l1 = _write_bytes(cli_cand, cli_orig + b"\n<!-- Tier-3 level-1 doc note -->\n")
            prop_l1 = t3_ws / "shared" / "system_patches" / "pending" / "_prop_l1.json"
            _write_json(
                prop_l1,
                {
                    "patch_id": "PATCH_L1_01",
                    "summary": "Level-1 descriptive doc note",
                    "changes": [
                        {
                            "target_relpath": "workflow/helpers/CLI_INTERFACE.md",
                            "base_sha256": _sha256(cli_orig),
                            "result_sha256": res_sha_l1,
                            "candidate_relpath": "shared/system_patches/pending/_cand_cli.md",
                        }
                    ],
                },
            )
            rc_s1, st_l1, err_s1 = self.run_cli("integrity.py", ["system-stage", "--proposal", str(prop_l1)], workspace=t3_ws)
            self.assertEqual(rc_s1, 0, (st_l1, err_s1))
            signoff_l1 = t3_ws / "shared" / "system_patches" / "pending" / "_ceo_signoff_l1.json"
            _write_json(signoff_l1, {"ceo_approved": True, "patch_id": "PATCH_L1_01", "candidate_bundle_sha256": st_l1["candidate_bundle_sha256"]})
            qa_l1 = t3_ws / "shared" / "system_patches" / "pending" / "_qa_l1.json"
            _write_json(
                qa_l1,
                {
                    "patch_id": "PATCH_L1_01",
                    "candidate_bundle_sha256": st_l1["candidate_bundle_sha256"],
                    "review_mode": "SELF_REVIEW",
                    "verdict": "PASS",
                    "ceo_fallback_signoff_ref": "shared/system_patches/pending/_ceo_signoff_l1.json",
                },
            )
            rc, ap_md, err_ap = self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_L1_01", "--qa-receipt", str(qa_l1)], workspace=t3_ws)
            self.assertEqual(rc, 0, (ap_md, err_ap))
            self.assertEqual(ap_md["rules_version"], 2)
            self.assertEqual(ap_md["quiescence_level"], "LEVEL_1_NON_BLOCKING")

            # 2. Multi-file .py + test_helpers.py patch BLOCKED while batch is in_progress (exit 3)
            init_orig = (t3_ws / "workflow" / "helpers" / "__init__.py").read_bytes()
            th_orig = (t3_ws / "workflow" / "tests" / "test_helpers.py").read_bytes()
            cand_init = t3_ws / "shared" / "system_patches" / "pending" / "_cand_init.py"
            cand_th = t3_ws / "shared" / "system_patches" / "pending" / "_cand_th.py"
            sha_init_new = _write_bytes(cand_init, init_orig + b"\nHELPER_PATCH_TAG = 'v2'\n")
            sha_th_new = _write_bytes(cand_th, th_orig + b"\n# regression marker\n")
            prop_py = t3_ws / "shared" / "system_patches" / "pending" / "_prop_py.json"
            _write_json(
                prop_py,
                {
                    "patch_id": "PATCH_PY_02",
                    "summary": "Atomic .py + test_helpers patch",
                    "changes": [
                        {
                            "target_relpath": "workflow/helpers/__init__.py",
                            "base_sha256": _sha256(init_orig),
                            "result_sha256": sha_init_new,
                            "candidate_relpath": "shared/system_patches/pending/_cand_init.py",
                        },
                        {
                            "target_relpath": "workflow/tests/test_helpers.py",
                            "base_sha256": _sha256(th_orig),
                            "result_sha256": sha_th_new,
                            "candidate_relpath": "shared/system_patches/pending/_cand_th.py",
                        },
                    ],
                },
            )
            rc, st_py, err_py = self.run_cli("integrity.py", ["system-stage", "--proposal", str(prop_py)], workspace=t3_ws)
            self.assertEqual(rc, 0, (st_py, err_py))
            qa_ind = t3_ws / "shared" / "system_patches" / "pending" / "_qa_ind.json"
            _write_json(qa_ind, {"patch_id": "PATCH_PY_02", "candidate_bundle_sha256": st_py["candidate_bundle_sha256"], "review_mode": "INDEPENDENT", "verdict": "PASS"})

            rc, blk, _ = self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_PY_02", "--qa-receipt", str(qa_ind)], workspace=t3_ws)
            self.assertEqual(rc, 3)
            self.assertEqual(blk["code"], "TIER3_QUIESCENT_BOUNDARY_BLOCKED")

            # Close active batch -> inject a dead-PID stale helper lease (spawn & wait short process)
            rc, _, _ = self.run_cli("batch.py", ["close", "--novel", "SYNTH_T3", "--batch", "C1_2", "--session", "S_T3", "--force-abandon"], workspace=t3_ws)
            self.assertEqual(rc, 0)
            dead_proc = subprocess.Popen([sys.executable, "-c", "pass"])
            dead_pid = dead_proc.pid
            dead_proc.wait(timeout=10)
            _write_json(
                cm._active_helpers_path(t3_ws),
                {"schema_version": 1, "updated_at": cm.utc_now_iso(), "leases": [{"lease_id": "LSE_DEAD", "pid": dead_pid, "start_time": 12345, "role": "helper", "command": "stale"}]},
            )

            # 3. Simulate mid-swap crash on target 0 -> normal helper MUST fail closed with exit 4 -> system-recover rolls back!
            pre_manifest_sha = cm.compute_core_manifest_sha(cm.collect_tracked_core_files(t3_ws))
            rc_t3_crash, _, _ = self.run_cli(
                "integrity.py",
                ["system-apply", "--patch-id", "PATCH_PY_02", "--qa-receipt", str(qa_ind)],
                workspace=t3_ws,
                env_extra={"NWU_TEST_MODE": "1", "NWU_TEST_T3_CRASH_AFTER_INDEX": "0"},
            )
            self.assertEqual(rc_t3_crash, 99)

            # Normal helper fails closed with exit 4 (TIER3_RECOVERY_PENDING)
            rc_blk, out_blk, _ = self.run_cli("batch.py", ["parse-range", "--expr", "1-2"], workspace=t3_ws)
            self.assertEqual(rc_blk, 4)
            self.assertEqual(out_blk["code"], "TIER3_RECOVERY_PENDING")

            # system-recover rolls back to exact pre_manifest_sha and unblocks helpers!
            rc_rec, out_rec, err_rec = self.run_cli("integrity.py", ["system-recover", "--patch-id", "PATCH_PY_02"], workspace=t3_ws)
            self.assertEqual(rc_rec, 0, (out_rec, err_rec))
            self.assertEqual(out_rec["action"], "rolled_back")
            self.assertEqual(cm.compute_core_manifest_sha(cm.collect_tracked_core_files(t3_ws)), pre_manifest_sha)

            # Normal helper now succeeds (exit 0)!
            rc_ok, _, _ = self.run_cli("batch.py", ["parse-range", "--expr", "1-2"], workspace=t3_ws)
            self.assertEqual(rc_ok, 0)

            # 4. Now apply PATCH_PY_02 cleanly (verifying staging unittest + __file__ check + dead-PID reap + idempotent NOOP)
            rc_ap, out_ap, err_ap = self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_PY_02", "--qa-receipt", str(qa_ind)], workspace=t3_ws)
            self.assertEqual(rc_ap, 0, (out_ap, err_ap))
            self.assertEqual(out_ap["status"], "APPLIED_VERIFIED")
            self.assertTrue(out_ap["staging_tests"]["imports_verified_in_staging"])

            # Idempotent re-apply returns NOOP (exit 0)
            rc_noop, out_np, _ = self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_PY_02", "--qa-receipt", str(qa_ind)], workspace=t3_ws)
            self.assertEqual(rc_noop, 0, out_np)
            self.assertEqual(out_np["status"], "NOOP")


class TestBlindQAFalsificationRegressions(HelperTestBase):
    """Regression proofs for every P1/P2 counter-example from T11 Blind-Context QA."""

    def test_p1_nonempty_index_roundtrip_radar_to_guarded_patch(self) -> None:
        ndir, bdir, bid, _ = self.setup_w2_and_raw0()
        # Switch NOVEL_PROFILE + BATCH_STATE coord_mode to nonempty_index
        for fp in (ndir / "NOVEL_PROFILE.json", bdir / "BATCH_STATE.json"):
            doc = json.loads(fp.read_text(encoding="utf-8"))
            doc["coord_mode"] = "nonempty_index"
            _write_json(fp, doc)
        reader = bdir / "Reader_CURRENT.txt"
        txt = (
            "Chương 1: Sơ kiến\n\n"
            "Nội dung một.\n\n"
            "Chương 2: Thí luyện\n\n"
            "Nội dung hai với XYZSTRAY.\n\n"
            "Chương 3: Đường về\n\n"
            "Nội dung ba.\n"
        )
        rsha = _write_bytes(reader, txt.encode("utf-8"))
        bs = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs["reader_current_sha"] = rsha
        _write_json(bdir / "BATCH_STATE.json", bs)

        out_r = bdir / "staging" / "r_ne.jsonl"
        rc, _, err = self.run_cli("radar.py", ["scan", "--novel", "SYNTH_ALPHA", "--batch", bid, "--out", str(out_r)])
        self.assertEqual(rc, 0, err)
        recs = [json.loads(ln) for ln in out_r.read_text(encoding="utf-8").splitlines() if ln.strip()]
        stray_c2 = [r for r in recs if r["kind"] == "strays" and r["chapter_id"] == 2]
        self.assertTrue(stray_c2, recs)
        # File-global nonempty_index for Ch 2 body line is 4 (Ch1 heading=1, Ch1 body=2, Ch2 heading=3, Ch2 body=4)!
        self.assertEqual(stray_c2[0]["anchor"], "P4")

        # Also verify chapter-level watchlist_hit on Ch 2 uses file-global P3 (NOT hardcoded P1)!
        wl_c2 = [r for r in recs if r["kind"] == "watchlist_hit" and r["chapter_id"] == 2]
        self.assertTrue(wl_c2, recs)
        self.assertEqual(wl_c2[0]["anchor"], "P3")

        # Feed radar's exact nonempty_index=4 directly into guarded_patch.py apply-reader!
        p_ne = bdir / "staging" / "p_ne.json"
        _write_json(p_ne, {
            "expected_before_sha": rsha,
            "coord_mode": "nonempty_index",
            "edits": [{"chapter_id": 2, "nonempty_index": 4, "expected_before": "XYZSTRAY", "replacement": "sạch đẹp"}],
        })
        rc_p, out_p, err_p = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_ALPHA", "--batch", bid, "--patch-file", str(p_ne)])
        self.assertEqual(rc_p, 0, (out_p, err_p))
        self.assertIn("Nội dung hai với sạch đẹp.", reader.read_text(encoding="utf-8"))

    def test_p1_posted_deleted_from_reader_ceo_lock_hijack_and_check_source_rerun(self) -> None:
        ndir, bdir, bid, _ = self.setup_w2_and_raw0()
        reader = bdir / "Reader_CURRENT.txt"

        # 1. Mark Ch 1 POSTED, then delete Ch 1 from Reader_CURRENT.txt -> w5-zip MUST fail with exit 5!
        self._mark_batch_postable(bdir, reader)
        rc, _, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_ALPHA", "--batch", bid, "--range", "1-1", "--reader", str(reader)])
        self.assertEqual(rc, 0)
        only_c2_c3 = "Chương 2: Thí luyện\n\nNội dung hai.\n\nChương 3: Đường về\n\nNội dung ba.\n"
        new_r_sha = _write_bytes(reader, only_c2_c3.encode("utf-8"))
        bs_1 = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs_1["reader_current_sha"] = new_r_sha
        _write_json(bdir / "BATCH_STATE.json", bs_1)
        rc_exp, out_exp, _ = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", "SYNTH_ALPHA", "--batch", bid, "--hako-range", "2-2", "--out-zip", str(bdir / "exports" / "missing_posted.zip")],
        )
        self.assertEqual(rc_exp, 5, out_exp)
        self.assertEqual(out_exp["code"], "POSTED_CHAPTER_MISSING_IN_READER")

        # 2. Two-step ceo_lock hijack inside one novel_deltas.jsonl MUST fail with exit 5!
        hijack = bdir / "staging" / "hijack.jsonl"
        t_unlock = _make_master_term("T_SECT", "青云剑宗", "Thanh Vân Kiếm Tông", variants=["青云宗"], target_lock="open")
        t_steal = _make_master_term("T_SECT", "青云剑宗", "HIJACKED", variants=["青云宗"], target_lock="open")
        _write_bytes(
            hijack,
            cm.dump_jsonl_bytes([
                {"target": "MASTER_GLOSSARY.json", "op": "upsert", "term": t_unlock},
                {"target": "MASTER_GLOSSARY.json", "op": "upsert", "term": t_steal},
            ]),
        )
        rc_hj, out_hj, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(hijack)])
        self.assertEqual(rc_hj, 5, out_hj)
        self.assertEqual(out_hj["code"], "CEO_LOCK_VIOLATION")

        # Unauthenticated inline ceo_lock_override=true in patch.json or deltas.jsonl MUST be rejected (exit 5)!
        p_fake = bdir / "staging" / "p_fake_override.json"
        _write_json(p_fake, {
            "expected_before_sha": cm.sha256_file(reader),
            "coord_mode": "anchor_quote",
            "edits": [{"chapter_id": 2, "anchor": "Nội dung hai", "expected_before": "Nội dung hai", "replacement": "Nội dung 2"}],
        })
        # Test unauthenticated ceo_lock_override on MASTER_GLOSSARY delete -> exit 5
        d_fake = bdir / "staging" / "d_fake_override.jsonl"
        _write_bytes(d_fake, cm.dump_jsonl_bytes([{"target": "MASTER_GLOSSARY.json", "op": "delete", "source": "青云剑宗", "scope": "global", "ceo_lock_override": True}]))
        rc_fk, out_fk, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(d_fake)])
        self.assertEqual(rc_fk, 5, out_fk)
        self.assertEqual(out_fk["code"], "CEO_LOCK_VIOLATION")

        # 3. check-source re-run without --exclude-chapters after prior exclusion MUST NOT brick BATCH_STATE.json!
        ndir_ex = self.create_novel("SYNTH_EX_RERUN")
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_EX_RERUN", "--range", "1-2", "--session", "S1"])
        self.assertEqual(rc, 0)
        b_ex = ndir_ex / "batches" / "C1_2"
        src_miss = b_ex / "staging" / "miss.txt"
        _write_bytes(src_miss, "第1章 一\n\n正文。\n\n第2章 二\n".encode("utf-8"))
        rc, _, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_EX_RERUN", "--batch", "C1_2", "--source", str(src_miss), "--exclude-chapters", "2", "--reason", "Ch2 missing"])
        self.assertEqual(rc, 0)
        # Re-run WITHOUT --exclude-chapters: preserves exclusion and keeps BATCH_STATE valid!
        rc_re, out_re, err_re = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_EX_RERUN", "--batch", "C1_2", "--source", str(src_miss)])
        self.assertEqual(rc_re, 0, (out_re, err_re))
        self.assertEqual(out_re["active_chapters"], [1])
        # Verify subsequent command loads BATCH_STATE cleanly (not bricked)
        rc_dm, _, err_dm = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_EX_RERUN", "--batch", "C1_2"])
        self.assertEqual(rc_dm, 0, err_dm)

    def test_p1_a51_blind_vi_open_closed_by_independent_and_p2_guards(self) -> None:
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0()
        reader_sha = cm.sha256_file(bdir / "Reader_CURRENT.txt")
        pkg_file = bdir / "staging" / "independent_qa_vi.jsonl"
        pkg_sha = _write_bytes(
            pkg_file,
            json.dumps(
                {
                    "finding_id": "FND_VI_1",
                    "review_mode": "INDEPENDENT",
                    "verdict": "PASS",
                    "input_sha256": raw0_sha,
                    "reader_readback_sha": reader_sha,
                }
            ).encode("utf-8") + b"\n",
        )

        # BLIND_VI_READER opens Blocking finding FND_VI_1 -> closed by INDEPENDENT PASS -> A51 MUST PASS!
        recs = [
            _make_ledger_record("OP_R1", 1, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S1", 1, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R2", 2, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S2", 2, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R3", 3, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S3", 3, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record(
                "OP_VI_OPEN", 1, "patched", input_sha=raw0_sha, action="FIX", action_status="open",
                finding_id="FND_VI_1", review_mode="BLIND_VI_READER", verdict="N/A", blocking_level="B",
            ),
            _make_ledger_record(
                "OP_IND_CLOSE", 1, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified",
                finding_id="FND_VI_1", review_mode="INDEPENDENT", verdict="PASS",
                review_package_sha=pkg_sha, reader_readback_sha=reader_sha, blocking_level="B",
                evidence_ref="staging/independent_qa_vi.jsonl", readback_sha=reader_sha,
            ),
            _make_ledger_record("OP_SUM", None, "summary", action="SUMMARY", action_status="summary_recorded"),
        ]
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(recs))
        self.assertEqual(
            self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])[0],
            0,
        )
        rc, out, err = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc, 0, (out, err))

        # mark-posted rejects HOLD chapter (exit 3)
        rc, _, _ = self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "3", "--reason", "Hold Ch 3"])
        self.assertEqual(rc, 0)
        self._mark_batch_postable(bdir)
        rc_mp, out_mp, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_ALPHA", "--batch", bid, "--range", "3-3", "--reader", str(bdir / "Reader_CURRENT.txt")])
        self.assertEqual(rc_mp, 3, out_mp)
        self.assertEqual(out_mp["code"], "POST_NON_RELEASABLE_CHAPTER")

        # mark-posted crash-between-writes recovery between CHAPTER_MAP.csv and BATCH_STATE.json
        cm_before = cm.sha256_file(ndir / "CHAPTER_MAP.csv")
        bs_before = cm.sha256_file(bdir / "BATCH_STATE.json")
        rc_cr, _, _ = self.run_cli(
            "batch.py",
            ["mark-posted", "--novel", "SYNTH_ALPHA", "--batch", bid, "--range", "1-1", "--reader", str(bdir / "Reader_CURRENT.txt")],
            env_extra={"NWU_TEST_MODE": "1", "NWU_TEST_CRASH_AFTER_TARGET_INDEX": "0"},
        )
        self.assertEqual(rc_cr, 99)
        self.assertNotEqual(cm.sha256_file(ndir / "CHAPTER_MAP.csv"), cm_before)
        rc_rec, _, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc_rec, 0)
        self.assertEqual(cm.sha256_file(ndir / "CHAPTER_MAP.csv"), cm_before)
        self.assertEqual(cm.sha256_file(bdir / "BATCH_STATE.json"), bs_before)

        # Tier-2 rollback Case 3 conflict when same key was overwritten by intervening commit -> exit 5
        d1 = bdir / "staging" / "d_ov1.jsonl"
        _write_bytes(d1, cm.dump_jsonl_bytes([{"delta_id": "DLT_OV1", "target": "MASTER_GLOSSARY.json", "op": "add", "term": _make_master_term("T_OV", "雷电", "Lôi Điện", version=1)}]))
        rc, _, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(d1)])
        self.assertEqual(rc, 0)
        d2 = bdir / "staging" / "d_ov2.jsonl"
        _write_bytes(d2, cm.dump_jsonl_bytes([{"delta_id": "DLT_OV2", "target": "MASTER_GLOSSARY.json", "op": "update", "expected_version": 1, "term": _make_master_term("T_OV", "雷电", "Sấm Sét", version=2)}]))
        rc, _, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(d2)])
        self.assertEqual(rc, 0)
        rc_c3, out_c3, _ = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_ALPHA", "--delta-id", "DLT_OV1"])
        self.assertEqual(rc_c3, 5, out_c3)
        self.assertEqual(out_c3["code"], "ROLLBACK_CONFLICT_OVERWRITTEN")

        # mark-hold rejects already-POSTED chapter (exit 5)
        rc_mp1, _, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_ALPHA", "--batch", bid, "--range", "2-2", "--reader", str(bdir / "Reader_CURRENT.txt")])
        self.assertEqual(rc_mp1, 0)
        rc_hp, out_hp, _ = self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "2", "--reason", "Try hold posted"])
        self.assertEqual(rc_hp, 5, out_hp)
        self.assertEqual(out_hp["code"], "CANNOT_HOLD_POSTED_CHAPTER")

        # Custom hako_prefix parsing & radar NO_CHAPTERS_PARSED fail-closed
        prof = json.loads((ndir / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
        prof["reader_prefix_rule"]["hako_prefix"] = "### "
        slices_custom = cm.parse_chapters_from_bytes("### Chương 1: Khởi đầu\n\nNội dung.\n".encode("utf-8"), prof, mode="reader")
        self.assertEqual([s.chapter_num for s in slices_custom], [1])

        _write_bytes(bdir / "Reader_CURRENT.txt", b"Plain text with zero chapter headings\n")
        rc_z, out_z, _ = self.run_cli("radar.py", ["scan", "--novel", "SYNTH_ALPHA", "--batch", bid, "--out", str(bdir / "staging" / "r_zero.jsonl")])
        self.assertEqual(rc_z, 6, out_z)
        self.assertEqual(out_z["code"], "NO_CHAPTERS_PARSED")

        # P1-18: sweep-family also fails closed (exit 6) when 0 chapters parsed
        pat_z = bdir / "staging" / "pat_z.json"
        _write_json(pat_z, {"family_id": "FAM_Z", "patterns": [{"pattern_id": "PZ", "mode": "literal", "pattern": "text"}]})
        rc_sz, out_sz, _ = self.run_cli("radar.py", ["sweep-family", "--novel", "SYNTH_ALPHA", "--batch", bid, "--pattern-file", str(pat_z), "--out", str(bdir / "staging" / "sf_zero.jsonl")])
        self.assertEqual(rc_sz, 6, out_sz)
        self.assertEqual(out_sz["code"], "NO_CHAPTERS_PARSED")

    def test_blind_qa_p1_regressions(self) -> None:
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0()

        # 1. P1-6: w4-blind-vi reusing non-empty w4-semantic dir fails with exit 5 (BLIND_DIR_NOT_EMPTY)
        shared_dir = bdir / "staging" / "shared_win"
        rc, _, err = self.run_cli("batch.py", ["slice-window", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "1-2", "--mode", "w4-semantic", "--out-dir", str(shared_dir)])
        self.assertEqual(rc, 0, err)
        rc_bl, out_bl, _ = self.run_cli("batch.py", ["slice-window", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "1-2", "--mode", "w4-blind-vi", "--out-dir", str(shared_dir)])
        self.assertEqual(rc_bl, 5, out_bl)
        self.assertEqual(out_bl["code"], "BLIND_DIR_NOT_EMPTY")

        # 2. P1-9: Stale session ID reuse A -> B -> A fails with exit 5 (STALE_SESSION_REUSE)
        rc, _, _ = self.run_cli("batch.py", ["resume", "--novel", "SYNTH_ALPHA", "--batch", bid, "--session", "SES_B", "--from-session", "SES_001"])
        self.assertEqual(rc, 0)
        rc_st, out_st, _ = self.run_cli("batch.py", ["resume", "--novel", "SYNTH_ALPHA", "--batch", bid, "--session", "SES_001", "--from-session", "SES_B"])
        self.assertEqual(rc_st, 5, out_st)
        self.assertEqual(out_st["code"], "STALE_SESSION_REUSE")

        # 3. P1-10: diff-master honors new after.occurrences_by_batch link even when text doesn't contain token
        rc, _, _ = self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])
        self.assertEqual(rc, 0)
        d_link = bdir / "staging" / "d_after_link.jsonl"
        _write_bytes(
            d_link,
            cm.dump_jsonl_bytes([
                {
                    "delta_id": "DLT_AFTER_LINK",
                    "target": "MASTER_GLOSSARY.json",
                    "op": "add",
                    "term": _make_master_term("T_LINKONLY", "玄冥剑诀", "Huyền Minh Kiếm Quyết", occurrences={bid: [2]}),
                }
            ]),
        )
        rc, _, err = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(d_link)])
        self.assertEqual(rc, 0, err)
        rc, dm, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc, 0, dm)
        self.assertIn("2", dm["marked_stale"])

        # 4. P1-8: export.py w5-zip blocks missing releasable Ch 3 even when Hako only requests Ch 1!
        reader_no_c3 = "Chương 1: Sơ kiến\n\nNội dung một.\n\nChương 2: Thí luyện\n\nNội dung hai.\n"
        no_c3_sha = _write_bytes(bdir / "Reader_CURRENT.txt", reader_no_c3.encode("utf-8"))
        bs_no_c3 = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs_no_c3["reader_current_sha"] = no_c3_sha
        _write_json(bdir / "BATCH_STATE.json", bs_no_c3)
        rc_ex, out_ex, _ = self.run_cli("export.py", ["w5-zip", "--novel", "SYNTH_ALPHA", "--batch", bid, "--hako-range", "1-1", "--out-zip", str(bdir / "exports" / "missing_c3.zip")])
        self.assertEqual(rc_ex, 3, out_ex)
        self.assertEqual(out_ex["code"], "FULL_READER_MISSING_CHAPTERS")

        # 5. P1-2: Bridge Guard on NOVEL_PROFILE authority promotion UNRESOLVED -> PINNED_PRIMARY without --ceo-override --reason -> exit 3!
        ndir_u = self.create_novel("SYNTH_PROMOTE_BG", authority_state="UNRESOLVED")
        rc, _, err = self.run_cli("batch.py", ["start", "--novel", "SYNTH_PROMOTE_BG", "--range", "1-2", "--session", "SU1", "--allow-unresolved-source", "--reason", "Owner allowed start"])
        self.assertEqual(rc, 0, err)
        b_u = ndir_u / "batches" / "C1_2"
        prof_u = json.loads((ndir_u / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
        prof_promoted = copy.deepcopy(prof_u)
        prof_promoted["source_authority_state"] = "PINNED_PRIMARY"
        prof_promoted["editions"][0]["status"] = "PRIMARY"
        d_bg = b_u / "staging" / "d_bg.jsonl"
        _write_bytes(d_bg, cm.dump_jsonl_bytes([{"target": "NOVEL_PROFILE.json", "mode": "replace_full", "base_sha256": cm.sha256_file(ndir_u / "NOVEL_PROFILE.json"), "content": prof_promoted}]))
        rc_bg, out_bg, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_PROMOTE_BG", "--batch", "C1_2", "--deltas", str(d_bg)])
        self.assertEqual(rc_bg, 3, out_bg)
        self.assertEqual(out_bg["code"], "BRIDGE_GUARD_BLOCKED")

        # 6. P1-4: Vietnamese heading masking Chinese body -> intake-raw0 MUST reject with exit 3 (CHINESE_RAW0_DETECTED)!
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_ALPHA", "--range", "20-20", "--session", "S20"])
        self.assertEqual(rc, 0)
        b20 = ndir / "batches" / "C20_20"
        s20 = _write_bytes(b20 / "SOURCE_CLEAN.txt", "第20章 测\n\n天地山河。\n".encode("utf-8"))
        rc, _, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_ALPHA", "--batch", "C20_20", "--source", str(b20 / "SOURCE_CLEAN.txt")])
        self.assertEqual(rc, 0)
        bg20 = _write_json(b20 / "BATCH_GLOSSARY.json", {"name": "A", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []})
        st20 = _write_bytes(b20 / "STYLE.yaml", b"translation: |-\n  - OK\n")
        z20 = b20 / "deliveries" / "w2.zip"
        with zipfile.ZipFile(z20, "w") as zf:
            zf.write(b20 / "SOURCE_CLEAN.txt", arcname="SOURCE_CLEAN.txt")
            zf.write(b20 / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(b20 / "STYLE.yaml", arcname="STYLE.yaml")
        r20 = b20 / "deliveries" / "DEL_20.json"
        _write_json(r20, {"delivery_id": "DEL_20", "novel_id": "SYNTH_ALPHA", "edition_id": "ed_main", "batch_id": "C20_20", "source_clean_sha": s20, "batch_glossary_sha": bg20, "style_yaml_sha": st20, "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
        dec20 = b20 / "staging" / "dec20.json"
        _write_json(dec20, {"decisions": []})
        rc, _, err = self.run_cli("integrity.py", ["verify-w2-zip", "--novel", "SYNTH_ALPHA", "--batch", "C20_20", "--zip", str(z20), "--delivery-receipt", str(r20), "--w2-decisions", str(dec20)])
        self.assertEqual(rc, 0, err)
        masked_cn = b20 / "staging" / "masked (Vietnamese).txt"
        _write_bytes(masked_cn, "Chương 20: Buổi sáng trên con đường dài rực nắng mùa thu\n\n天地山河。\n".encode("utf-8"))
        rc_m, out_m, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_ALPHA", "--batch", "C20_20", "--raw0", str(masked_cn), "--delivery-id", "DEL_20"])
        self.assertEqual(rc_m, 3, out_m)
        self.assertEqual(out_m["code"], "CHINESE_RAW0_DETECTED")

    def test_a55_r1_blind_qa_remediations(self) -> None:
        # 1. VI_CHAPTER_HEADING_RE ignores Vietnamese prose phrases starting with Hồi/Chương + number
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0()
        prof = cm.load_novel_profile(self.ws, ndir)
        prose_vi = (
            "Chương 1: Mở đầu\n\n"
            "Hồi 18 tuổi, tôi từng đi qua khu rừng này.\n"
            "Chương 5 năm sau, mọi thứ đều đã thay đổi.\n\n"
            "Chương 2: Tiếp theo\n\nNội dung chương hai.\n\n"
            "Chương 3: Kết thúc\n\nNội dung chương ba.\n"
        ).encode("utf-8")
        self.assertEqual([s.chapter_num for s in cm.parse_chapters_from_bytes(prose_vi, prof, mode="reader")], [1, 2, 3])

        # 2. A51: rejects mismatched review_package inner finding_id/verdict, tampered RAW0.txt, and unverified patched/unlogged apply-reader
        reader_path = bdir / "Reader_CURRENT.txt"
        reader_sha = cm.sha256_file(reader_path)
        bad_pkg = bdir / "staging" / "bad_pkg.jsonl"
        bad_pkg_sha = _write_bytes(bad_pkg, b'{"finding_id":"FND_OTHER","verdict":"FAIL"}\n')
        recs = [
            _make_ledger_record("OP_R1", 1, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S1", 1, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R2", 2, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S2", 2, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R3", 3, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S3", 3, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record(
                "OP_B1", 1, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified",
                finding_id="FND_THIS", review_mode="INDEPENDENT", verdict="PASS",
                review_package_sha=bad_pkg_sha, reader_readback_sha=reader_sha, blocking_level="A",
                evidence_ref="staging/bad_pkg.jsonl", readback_sha=reader_sha,
            ),
            _make_ledger_record("OP_SUM", None, "summary", action="SUMMARY", action_status="summary_recorded"),
        ]
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(recs))
        rc_pkg, out_pkg, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc_pkg, 3, out_pkg)
        self.assertTrue(any("A51_BLOCKING_REVIEW_PKG_CONTENT_MISMATCH" in v for v in out_pkg["details"]["violations"]))

        # Fix package content, then tamper RAW0.txt -> A51_RAW0_SHA_DRIFT
        self.assertEqual(
            self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])[0],
            0,
        )
        good_pkg_sha = _write_bytes(
            bad_pkg,
            json.dumps(
                {
                    "finding_id": "FND_THIS",
                    "review_mode": "INDEPENDENT",
                    "verdict": "PASS",
                    "input_sha256": raw0_sha,
                    "reader_readback_sha": reader_sha,
                }
            ).encode("utf-8") + b"\n",
        )
        recs[6]["review_package_sha256"] = good_pkg_sha
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(recs))
        orig_raw0 = (bdir / "RAW0.txt").read_bytes()
        _write_bytes(bdir / "RAW0.txt", orig_raw0 + b"\ntampered\n")
        rc_r0, out_r0, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc_r0, 3, out_r0)
        self.assertTrue(any("A51_RAW0_SHA_DRIFT" in v for v in out_r0["details"]["violations"]))
        _write_bytes(bdir / "RAW0.txt", orig_raw0)

        # apply-reader on Ch.2 without FIX record or mark-reviewed -> A51_UNVERIFIED_PATCHED_CHAPTER & A51_UNLOGGED_READER_PATCH
        p_unver = bdir / "staging" / "p_unver.json"
        _write_json(p_unver, {
            "delta_id": "DLT_UNVER_2",
            "expected_before_sha": reader_sha,
            "coord_mode": "anchor_quote",
            "edits": [{"chapter_id": 2, "anchor": "gió thổi vi vu", "expected_before": "gió thổi vi vu", "replacement": "gió thổi nhẹ"}],
        })
        self.assertEqual(self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_ALPHA", "--batch", bid, "--patch-file", str(p_unver)])[0], 0)
        rc_uv, out_uv, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc_uv, 3, out_uv)
        self.assertTrue(any("A51_UNVERIFIED_PATCHED_CHAPTER:2" in v for v in out_uv["details"]["violations"]))
        self.assertTrue(any("A51_UNLOGGED_READER_PATCH:2:DLT_UNVER_2" in v for v in out_uv["details"]["violations"]))

        # 3. export.py w5-zip rejects out-of-batch chapter even if BATCH_STATE.reader_current_sha matches
        out_batch_txt = reader_path.read_text(encoding="utf-8") + "\nChương 4: Ngoài dải\n\nNội dung ngoài batch.\n"
        ob_sha = _write_bytes(reader_path, out_batch_txt.encode("utf-8"))
        bs_ob = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs_ob["reader_current_sha"] = ob_sha
        _write_json(bdir / "BATCH_STATE.json", bs_ob)
        rc_ob, out_ob, _ = self.run_cli("export.py", ["w5-zip", "--novel", "SYNTH_ALPHA", "--batch", bid, "--hako-range", "1-2", "--out-zip", str(bdir / "exports" / "ob.zip")])
        self.assertEqual(rc_ob, 5, out_ob)
        self.assertEqual(out_ob["code"], "OUT_OF_BATCH_CHAPTER_IN_READER")

        # Duplicate chapter heading rejected in slice-window, mark-posted, and radar.py sweep-family
        dup_txt = "Chương 1: A\n\nMột.\n\nChương 1: B\n\nHai.\n\nChương 2: C\n\nBa.\n\nChương 3: D\n\nBốn.\n"
        dup_sha = _write_bytes(reader_path, dup_txt.encode("utf-8"))
        bs_ob["reader_current_sha"] = dup_sha
        _write_json(bdir / "BATCH_STATE.json", bs_ob)
        rc_sw, out_sw, _ = self.run_cli("batch.py", ["slice-window", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "1-2", "--mode", "w4-blind-vi", "--out-dir", str(bdir / "staging" / "dup_win")])
        self.assertEqual(rc_sw, 5, out_sw)
        self.assertEqual(out_sw["code"], "DUPLICATE_CHAPTER_HEADING")
        self._mark_batch_postable(bdir, reader_path)
        rc_mp, out_mp, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_ALPHA", "--batch", bid, "--range", "1-1", "--reader", str(reader_path)])
        self.assertEqual(rc_mp, 5, out_mp)
        self.assertEqual(out_mp["code"], "DUPLICATE_CHAPTER_HEADING")

        # 4. batch.py check-source blocked after RAW0 intake (exit 5), rejects BOM & extra chapters
        rc_cs_post, out_cs_post, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_ALPHA", "--batch", bid, "--source", str(bdir / "SOURCE_CLEAN.txt")])
        self.assertEqual(rc_cs_post, 5, out_cs_post)
        self.assertEqual(out_cs_post["code"], "SOURCE_IMMUTABLE_AFTER_RAW0")

        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_ALPHA", "--range", "30-30", "--session", "S30"])[0], 0)
        b30 = ndir / "batches" / "C30_30"
        bom_src = b30 / "staging" / "bom.txt"
        _write_bytes(bom_src, b"\xef\xbb\xbf" + "第30章 三十\n\n正文。\n".encode("utf-8"))
        rc_bom, out_bom, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_ALPHA", "--batch", "C30_30", "--source", str(bom_src)])
        self.assertEqual(rc_bom, 3, out_bom)
        self.assertIn("UTF8_BOM_FORBIDDEN", out_bom["details"]["errors"])

        extra_src = b30 / "staging" / "extra.txt"
        _write_bytes(extra_src, "第30章 三十\n\n正文。\n\n第31章 多余\n\n多余正文。\n".encode("utf-8"))
        rc_ext, out_ext, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_ALPHA", "--batch", "C30_30", "--source", str(extra_src)])
        self.assertEqual(rc_ext, 3, out_ext)
        self.assertTrue(any("EXTRA_CHAPTERS_OUTSIDE_RANGE" in e for e in out_ext["details"]["errors"]))

        # 5. NEGATIVE_KEEP ceo_lock delete/overwrite blocked without ceo_lock_receipt, CHAPTER_MAP lost-update blocked
        nk_ceo = {
            "keep_id": "NK_CEO_1", "type": "ceo_lock", "chapter_id": 1, "source_exact": "Cấm thuật",
            "coord_mode": "anchor_quote", "anchor_ref": "Cấm thuật", "verdict_tag": "KEEP",
            "reason": "CEO lock", "scope": "chapter", "provenance": "test", "unchanged_verified": True,
        }
        _write_bytes(ndir / "NEGATIVE_KEEP.jsonl", cm.dump_jsonl_bytes([nk_ceo]))
        d_nk_del = bdir / "staging" / "d_nk_del.jsonl"
        _write_bytes(d_nk_del, cm.dump_jsonl_bytes([{"target": "NEGATIVE_KEEP.jsonl", "op": "delete", "chapter_id": 1, "source_exact": "Cấm thuật"}]))
        rc_nkd, out_nkd, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(d_nk_del)])
        self.assertEqual(rc_nkd, 5, out_nkd)
        self.assertEqual(out_nkd["code"], "CEO_LOCK_VIOLATION")

        d_cm1 = bdir / "staging" / "d_cm1.jsonl"
        _write_bytes(d_cm1, cm.dump_jsonl_bytes([{"target": "CHAPTER_MAP.csv", "op": "upsert", "row": {"canonical_chapter": "1", "physical_index": "1", "logical_index": "1", "publish_index": "1", "edition_id": "ed_main", "title": "Title A", "status": "NORMAL", "posted": "false", "posted_reader_relpath": "", "chapter_byte_sha256": "", "notes": ""}}]))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(d_cm1)])[0], 0)
        d_cm2 = bdir / "staging" / "d_cm2.jsonl"
        _write_bytes(d_cm2, cm.dump_jsonl_bytes([{"target": "CHAPTER_MAP.csv", "op": "upsert", "expected_before": {"canonical_chapter": "1", "physical_index": "1", "logical_index": "1", "publish_index": "1", "edition_id": "ed_main", "title": "Stale Title", "status": "NORMAL", "posted": "false", "posted_reader_relpath": "", "chapter_byte_sha256": "", "notes": ""}, "row": {"canonical_chapter": "1", "physical_index": "1", "logical_index": "1", "publish_index": "1", "edition_id": "ed_main", "title": "Title B", "status": "NORMAL", "posted": "false", "posted_reader_relpath": "", "chapter_byte_sha256": "", "notes": "note B"}}]))
        rc_cm2, out_cm2, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(d_cm2)])
        self.assertEqual(rc_cm2, 5, out_cm2)
        self.assertEqual(out_cm2["code"], "MERGE_CONFLICT")

        # 6. WAL unexpected live SHA fail-closed (P0-3) & Tier-3 _find_in_progress_batches fail-closed
        # Crash a commit-deltas on MASTER_GLOSSARY then mutate MASTER_GLOSSARY out-of-band -> recovery MUST fail closed!
        d_wal = bdir / "staging" / "d_wal.jsonl"
        _write_bytes(d_wal, cm.dump_jsonl_bytes([{"delta_id": "DLT_WAL_3", "target": "MASTER_GLOSSARY.json", "op": "add", "term": _make_master_term("T_WAL", "金丹", "Kim Đan")}]))
        rc_wcr, _, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_ALPHA", "--batch", bid, "--deltas", str(d_wal)], env_extra={"NWU_TEST_MODE": "1", "NWU_TEST_CRASH_AFTER_TARGET_INDEX": "0"})
        self.assertEqual(rc_wcr, 99)
        mg_live = json.loads((ndir / "MASTER_GLOSSARY.json").read_text(encoding="utf-8"))
        mg_live["updated_at"] = "2026-12-01T12:00:00Z"
        _write_json(ndir / "MASTER_GLOSSARY.json", mg_live)
        rc_wrec, out_wrec, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc_wrec, 5, out_wrec)
        self.assertEqual(out_wrec["code"], "INTENT_RECOVERY_UNEXPECTED_LIVE_SHA")
        # Clear pending intent so further clean tests on SYNTH_ALPHA aren't blocked
        for ip in (ndir / "history").glob("intent_*.json"):
            ip.unlink()

        # 7. POSTED_BOUNDARY_DRIFT (editing Ch.2 heading line breaks Ch.1->Ch.2 span when Ch.1 POSTED),
        #    verify-w2-zip missing delivery_id/ceo_lock, intake-raw0 empty NORMAL body, Bridge Guard on new edition
        ndir_pb, bdir_pb, bid_pb, _ = self.setup_w2_and_raw0("SYNTH_PB")
        r_pb = bdir_pb / "Reader_CURRENT.txt"
        self._mark_batch_postable(bdir_pb, r_pb)
        self.assertEqual(self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_PB", "--batch", bid_pb, "--range", "1-1", "--reader", str(r_pb)])[0], 0)
        p_drift = bdir_pb / "staging" / "p_drift.json"
        _write_json(p_drift, {
            "delta_id": "DLT_DRIFT",
            "expected_before_sha": cm.sha256_file(r_pb),
            "coord_mode": "anchor_quote",
            "edits": [{"chapter_id": 2, "anchor": "Chương 2: Thí luyện", "expected_before": "Chương 2: Thí luyện", "replacement": "Bình luận ngoài lề"}],
        })
        rc_dr, out_dr, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_PB", "--batch", bid_pb, "--patch-file", str(p_drift)])
        self.assertEqual(rc_dr, 5, out_dr)
        self.assertEqual(out_dr["code"], "POSTED_BOUNDARY_DRIFT")

        # Bridge Guard on brand-new promoted edition (previously unseen in profile_doc)
        prof_pb = json.loads((ndir_pb / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
        prof_new_ed = copy.deepcopy(prof_pb)
        prof_new_ed["editions"].append({"edition_id": "ed_v2", "label": "V2", "source_relpath": "SOURCE/WITNESSES/", "status": "PRIMARY"})
        prof_new_ed["editions"][0]["status"] = "WITNESS"
        prof_new_ed["primary_edition_id"] = "ed_v2"
        d_new_ed = bdir_pb / "staging" / "d_new_ed.jsonl"
        _write_bytes(d_new_ed, cm.dump_jsonl_bytes([{"target": "NOVEL_PROFILE.json", "mode": "replace_full", "base_sha256": cm.sha256_file(ndir_pb / "NOVEL_PROFILE.json"), "content": prof_new_ed}]))
        rc_ne, out_ne, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_PB", "--batch", bid_pb, "--deltas", str(d_new_ed)])
        self.assertEqual(rc_ne, 3, out_ne)
        self.assertEqual(out_ne["code"], "BRIDGE_GUARD_BLOCKED")

        # 8. verify-w2-zip rejects missing delivery_id and omitted active ceo_lock term; intake-raw0 rejects empty NORMAL body
        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_PB", "--range", "10-10", "--session", "S10"])[0], 0)
        b10 = ndir_pb / "batches" / "C10_10"
        s10_sha = _write_bytes(b10 / "SOURCE_CLEAN.txt", "第10章 十\n\n青云剑宗正文。\n".encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_PB", "--batch", "C10_10", "--source", str(b10 / "SOURCE_CLEAN.txt")])[0], 0)
        bg10_sha = _write_json(b10 / "BATCH_GLOSSARY.json", {"name": "PB_10", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []})
        st10_sha = _write_bytes(b10 / "STYLE.yaml", b"translation: |-\n  - OK\n")
        z10 = b10 / "deliveries" / "w2_10.zip"
        with zipfile.ZipFile(z10, "w") as zf:
            zf.write(b10 / "SOURCE_CLEAN.txt", arcname="SOURCE_CLEAN.txt")
            zf.write(b10 / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(b10 / "STYLE.yaml", arcname="STYLE.yaml")
        r10 = b10 / "deliveries" / "DEL_10.json"
        _write_json(r10, {"novel_id": "SYNTH_PB", "edition_id": "ed_main", "batch_id": "C10_10", "source_clean_sha": s10_sha, "batch_glossary_sha": bg10_sha, "style_yaml_sha": st10_sha, "master_sha256": cm.sha256_file(ndir_pb / "MASTER_GLOSSARY.json"), "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
        dec10 = b10 / "staging" / "dec10.json"
        _write_json(dec10, {"decisions": []})
        rc_w2b, out_w2b, _ = self.run_cli("integrity.py", ["verify-w2-zip", "--novel", "SYNTH_PB", "--batch", "C10_10", "--zip", str(z10), "--delivery-receipt", str(r10), "--w2-decisions", str(dec10)])
        self.assertEqual(rc_w2b, 3, out_w2b)
        v_w2b = out_w2b["details"]["violations"]
        self.assertTrue(any("W2_RECEIPT_MISSING_OR_INVALID_DELIVERY_ID" in v for v in v_w2b), v_w2b)
        self.assertTrue(any("W2_CEO_LOCK_TERM_OMITTED" in v for v in v_w2b), v_w2b)

        # Fix delivery_id and include ceo_lock term -> verify PASS, then intake-raw0 empty NORMAL body -> exit 3
        bg10_sha = _write_json(b10 / "BATCH_GLOSSARY.json", {"name": "PB_10", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": [{"category": "organization", "source": "青云剑宗|青云宗", "target": "Thanh Vân Kiếm Tông"}]})
        with zipfile.ZipFile(z10, "w") as zf:
            zf.write(b10 / "SOURCE_CLEAN.txt", arcname="SOURCE_CLEAN.txt")
            zf.write(b10 / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(b10 / "STYLE.yaml", arcname="STYLE.yaml")
        _write_json(r10, {"delivery_id": "DEL_10", "novel_id": "SYNTH_PB", "edition_id": "ed_main", "batch_id": "C10_10", "source_clean_sha": s10_sha, "batch_glossary_sha": bg10_sha, "style_yaml_sha": st10_sha, "master_sha256": cm.sha256_file(ndir_pb / "MASTER_GLOSSARY.json"), "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
        self.assertEqual(self.run_cli("integrity.py", ["verify-w2-zip", "--novel", "SYNTH_PB", "--batch", "C10_10", "--zip", str(z10), "--delivery-receipt", str(r10), "--w2-decisions", str(dec10)])[0], 0)
        empty_body_r0 = b10 / "staging" / "empty_body (Vietnamese).txt"
        _write_bytes(empty_body_r0, "Chương 10: Trống\n\n".encode("utf-8"))
        rc_eb, out_eb, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_PB", "--batch", "C10_10", "--raw0", str(empty_body_r0), "--delivery-id", "DEL_10"])
        self.assertEqual(rc_eb, 3, out_eb)
        self.assertEqual(out_eb["code"], "RAW0_EMPTY_CHAPTER_BODY")

        # 9. Tier-3 _find_in_progress_batches fails closed on missing ACTIVE_BATCHES.json
        ndir_bad = self.create_novel("SYNTH_NO_AB")
        (ndir_bad / "ACTIVE_BATCHES.json").unlink()
        from workflow.helpers import integrity as h_int
        with self.assertRaises(cm.NWUError) as ctx_ab:
            h_int._find_in_progress_batches(self.ws)
        self.assertEqual(ctx_ab.exception.code, "MISSING_ACTIVE_BATCHES")

        # 10. Tier-3 _run_staging_test_suite catches broken TASK_RESULT.schema.json when test_authority_schemas.py is present
        with tempfile.TemporaryDirectory(prefix="nwu_t3_sch_") as st_tmp:
            st_ws = Path(os.path.realpath(st_tmp))
            self._seed_workspace(st_ws, include_mini_test_helpers=True)
            shutil.copy2(REPO_ROOT / "workflow" / "tests" / "test_authority_schemas.py", st_ws / "workflow" / "tests" / "test_authority_schemas.py")
            shutil.copytree(REPO_ROOT / "workflow" / "tests" / "fixtures", st_ws / "workflow" / "tests" / "fixtures")
            tr_sch = st_ws / "workflow" / "schemas" / "TASK_RESULT.schema.json"
            bad_tr = json.loads(tr_sch.read_text(encoding="utf-8"))
            bad_tr["required"].append("nonexistent_broken_field")
            _write_json(tr_sch, bad_tr)
            with self.assertRaises(cm.NWUError) as ctx_st:
                h_int._run_staging_test_suite(st_ws)
            self.assertEqual(ctx_st.exception.code, "STAGING_TESTS_FAILED")

    def test_a55_r2_blind_qa_remediations(self) -> None:
        from workflow.helpers import integrity as h_int, radar as h_rad

        # 1. WAL recovery created_dirs refuses destructive rmtree when an unexpected note file exists
        ndir_w = self.create_novel("SYNTH_WAL_SAFE")
        rc_cr, _, _ = self.run_cli(
            "batch.py",
            ["start", "--novel", "SYNTH_WAL_SAFE", "--range", "1-2", "--session", "SW1"],
            env_extra={"NWU_TEST_MODE": "1", "NWU_TEST_CRASH_AFTER_TARGET_INDEX": "1"},
        )
        self.assertEqual(rc_cr, 99)
        extra_note = ndir_w / "batches" / "C1_2" / "editor_note.txt"
        extra_note.write_text("Keep this note!", encoding="utf-8")
        rc_rec, out_rec, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_WAL_SAFE", "--range", "3-4", "--session", "SW2"])
        self.assertEqual(rc_rec, 5, out_rec)
        self.assertEqual(out_rec["code"], "INTENT_RECOVERY_UNEXPECTED_FILE_IN_DIR")
        self.assertTrue(extra_note.is_file())
        self.assertEqual(extra_note.read_text(encoding="utf-8"), "Keep this note!")

        # 2. Cross-batch POSTED isolation: Ch.1 POSTED in C1_2 must NOT block apply-reader or rollback in C3_4
        ndir_iso, bdir_12, bid_12, _ = self.setup_w2_and_raw0("SYNTH_ISO", "1-3", session="S12")
        self._mark_batch_postable(bdir_12)
        self.assertEqual(
            self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_ISO", "--batch", bid_12, "--range", "1-1", "--reader", str(bdir_12 / "Reader_CURRENT.txt")])[0],
            0,
        )
        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_ISO", "--range", "4-5", "--session", "S45"])[0], 0)
        bdir_45 = ndir_iso / "batches" / "C4_5"
        r45_sha = _write_bytes(
            bdir_45 / "Reader_CURRENT.txt",
            "Chương 4: Bốn\n\nNội dung bốn cũ.\n\nChương 5: Năm\n\nNội dung năm.\n".encode("utf-8"),
        )
        bs45 = json.loads((bdir_45 / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs45["reader_current_sha"] = r45_sha
        _write_json(bdir_45 / "BATCH_STATE.json", bs45)
        p45 = bdir_45 / "staging" / "p45.json"
        _write_json(
            p45,
            {
                "delta_id": "DLT_ISO_45",
                "expected_before_sha": r45_sha,
                "coord_mode": "anchor_quote",
                "edits": [{"chapter_id": 4, "anchor": "Nội dung bốn cũ.", "expected_before": "cũ", "replacement": "mới"}],
            },
        )
        rc_a45, out_a45, err_a45 = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_ISO", "--batch", "C4_5", "--patch-file", str(p45)])
        self.assertEqual(rc_a45, 0, (out_a45, err_a45))
        rc_rb45, out_rb45, err_rb45 = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_ISO", "--batch", "C4_5", "--delta-id", "DLT_ISO_45"])
        self.assertEqual(rc_rb45, 0, (out_rb45, err_rb45))

        # 3. Cross-novel read bypass blocked (Windows \\?\ prefix on NT, parent traversal on POSIX) & output ADS (:stream) blocked
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0("SYNTH_R2", "1-3", session="SR2")
        ndir_other = self.create_novel("SYNTH_R2_OTHER")
        cross_probe = (
            ("\\\\?\\" + str(ndir_other / "MASTER_GLOSSARY.json"))
            if os.name == "nt"
            else str(ndir / ".." / "SYNTH_R2_OTHER" / "MASTER_GLOSSARY.json")
        )
        with self.assertRaises(cm.NWUError) as ctx_ext:
            cm.check_input_path(cross_probe, self.ws, novel_id="SYNTH_R2")
        self.assertEqual(ctx_ext.exception.code, "CROSS_NOVEL_PATH_VIOLATION")
        with self.assertRaises(cm.NWUError) as ctx_ads:
            cm.check_output_path(bdir / "staging" / "out.json:evil", bdir / "staging", self.ws, novel_id="SYNTH_R2")
        self.assertEqual(ctx_ads.exception.code, "PATH_CONTAINMENT_VIOLATION")

        # 4. mark-reviewed binds --input-sha to raw0_sha; A51 validates input_sha256, review_package reader_readback_sha, hold_receipt_ref scope, and finding_id=None resolution
        reader_path = bdir / "Reader_CURRENT.txt"
        reader_sha = cm.sha256_file(reader_path)
        rc_mr_bad, out_mr_bad, _ = self.run_cli(
            "batch.py",
            ["mark-reviewed", "--novel", "SYNTH_R2", "--batch", bid, "--chapters", "1-3", "--input-sha", "b" * 64],
        )
        self.assertEqual(rc_mr_bad, 5, out_mr_bad)
        self.assertEqual(out_mr_bad["code"], "INPUT_SHA_RAW0_MISMATCH")

        # export.py w5-zip blocked before W4 verification completes
        rc_w5_early, out_w5_early, _ = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", "SYNTH_R2", "--batch", bid, "--hako-range", "1-2", "--out-zip", str(bdir / "exports" / "early.zip")],
        )
        self.assertEqual(rc_w5_early, 3, out_w5_early)
        self.assertEqual(out_w5_early["code"], "W5_CHAPTER_NOT_VERIFIED")

        # Empty --reason on mark-hold -> rejected (exit 2)
        self.assertEqual(self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_R2", "--batch", bid, "--chapters", "3", "--reason", "   "])[0], 2)

        # Mark 1-3 reviewed, then forge input_sha256 in BATCH_STATE directly -> check-a51 rejects
        self.assertEqual(
            self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_R2", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])[0],
            0,
        )
        bs_f = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs_f["chapters"]["1"]["input_sha256"] = "b" * 64
        _write_json(bdir / "BATCH_STATE.json", bs_f)
        pkg_file = bdir / "staging" / "r2_pkg.jsonl"
        pkg_bad_r_sha = _write_bytes(
            pkg_file,
            json.dumps(
                {
                    "finding_id": "FND_R2",
                    "review_mode": "INDEPENDENT",
                    "verdict": "PASS",
                    "input_sha256": raw0_sha,
                    "reader_readback_sha": "c" * 64,
                }
            ).encode("utf-8") + b"\n",
        )
        recs_bad = [
            _make_ledger_record("OP_R1", 1, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S1", 1, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R2", 2, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S2", 2, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R3", 3, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S3", 3, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record(
                "OP_B1", 1, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified",
                finding_id="FND_R2", review_mode="INDEPENDENT", verdict="PASS",
                review_package_sha=pkg_bad_r_sha, reader_readback_sha=reader_sha, blocking_level="A",
                evidence_ref="staging/r2_pkg.jsonl", readback_sha=reader_sha,
            ),
            # Non-blocking warning with finding_id=None opened and then resolved via same candidate_key!
            _make_ledger_record("OP_W_OPEN", 2, "patched", input_sha=raw0_sha, action="NO_PROMOTION", action_status="open", candidate_key="cand_nb_1"),
            _make_ledger_record("OP_W_FIX", 2, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified", candidate_key="cand_nb_1", readback_sha=reader_sha),
            _make_ledger_record("OP_SUM", None, "summary", action="SUMMARY", action_status="summary_recorded"),
        ]
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(recs_bad))
        rc_a51_b, out_a51_b, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_R2", "--batch", bid])
        self.assertEqual(rc_a51_b, 3, out_a51_b)
        v_list = out_a51_b["details"]["violations"]
        self.assertIn("A51_CHAPTER_INPUT_SHA_RAW0_MISMATCH:1", v_list)
        self.assertIn("A51_BLOCKING_REVIEW_PKG_CONTENT_MISMATCH:1:FND_R2", v_list)
        self.assertFalse(any("A51_OPEN_WARNING_UNRESOLVED:2:cand_nb_1" in v for v in v_list))

        # Fix input_sha256 and pkg reader_readback_sha -> non-blocking warning resolution PASSES A51!
        bs_f["chapters"]["1"]["input_sha256"] = raw0_sha
        _write_json(bdir / "BATCH_STATE.json", bs_f)
        pkg_good_sha = _write_bytes(
            pkg_file,
            json.dumps(
                {
                    "finding_id": "FND_R2",
                    "review_mode": "INDEPENDENT",
                    "verdict": "PASS",
                    "input_sha256": raw0_sha,
                    "reader_readback_sha": reader_sha,
                }
            ).encode("utf-8") + b"\n",
        )
        recs_bad[6]["review_package_sha256"] = pkg_good_sha
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(recs_bad))
        rc_a51_ok, out_a51_ok, err_a51_ok = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_R2", "--batch", bid])
        self.assertEqual(rc_a51_ok, 0, (out_a51_ok, err_a51_ok))

        # 5. MASTER_GLOSSARY update without expected_version/expected_before fails with MERGE_CONFLICT
        d_nolock = bdir / "staging" / "d_nolock.jsonl"
        _write_bytes(
            d_nolock,
            cm.dump_jsonl_bytes([
                {"target": "MASTER_GLOSSARY.json", "op": "upsert", "term": _make_master_term("T_SHADOW", "虚影", "Bóng Mờ", version=2)},
            ]),
        )
        rc_nl, out_nl, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R2", "--batch", bid, "--deltas", str(d_nolock)])
        self.assertEqual(rc_nl, 5, out_nl)
        self.assertEqual(out_nl["code"], "MERGE_CONFLICT")

        # 6. NEGATIVE_KEEP / ceo_lock rejects dropping 1 of 2 occurrences on same line
        double_reader = (
            "Chương 1: Sơ kiến\n\n"
            "Lâm Phong tới Thanh Vân Kiếm Tông rồi lại nhìn Thanh Vân Kiếm Tông, gặp một đạo Hư Ảnh, có 100 đệ tử.\n\n"
            "PS: Cảm ơn đã đọc.\n\n"
            "Chương 2: Thí luyện\n\nTrước cổng Thanh Vân Kiếm Tông gió thổi vi vu.\n\nChương 3: Đường về\n\nHoàng hôn buông xuống.\n"
        )
        dr_sha = _write_bytes(reader_path, double_reader.encode("utf-8"))
        bs_dr = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs_dr["reader_current_sha"] = dr_sha
        _write_json(bdir / "BATCH_STATE.json", bs_dr)
        p_dup = bdir / "staging" / "p_dup_drop.json"
        _write_json(
            p_dup,
            {
                "expected_before_sha": dr_sha,
                "coord_mode": "anchor_quote",
                "edits": [{"chapter_id": 1, "anchor": "lại nhìn Thanh Vân Kiếm Tông", "expected_before": "lại nhìn Thanh Vân Kiếm Tông", "replacement": "lại nhìn ngọn núi"}],
            },
        )
        rc_dd, out_dd, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_R2", "--batch", bid, "--patch-file", str(p_dup)])
        self.assertEqual(rc_dd, 5, out_dd)
        self.assertEqual(out_dd["code"], "CEO_LOCK_VIOLATION")

        # 7. diff-master detects MISSING_DELTA_VERSION_GAP
        _write_json(ndir / "history" / "authority_meta.json", {"authority_version": 9})
        rc_gap, out_gap, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_R2", "--batch", bid])
        self.assertEqual(rc_gap, 5, out_gap)
        self.assertEqual(out_gap["code"], "MISSING_DELTA_VERSION_GAP")

        # 8. verify-w2-zip rejects missing source-present ceo_lock variant even if primary source exists in BATCH_GLOSSARY
        bdir_z = ndir / "batches" / bid
        src_z = "第1章 初见\n\n青云剑宗与青云宗。\n\n第2章 二\n\n正文。\n\n第3章 三\n\n正文。\n"
        sz_sha = _write_bytes(bdir_z / "SOURCE_CLEAN.txt", src_z.encode("utf-8"))
        bgz_sha = _write_json(bdir_z / "BATCH_GLOSSARY.json", {"name": "Z", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": [{"category": "entity.organization", "source": "青云剑宗", "target": "Thanh Vân Kiếm Tông"}]})
        stz_sha = cm.sha256_file(bdir_z / "STYLE.yaml")
        zz = bdir_z / "deliveries" / "w2_var_miss.zip"
        with zipfile.ZipFile(zz, "w") as zf:
            zf.write(bdir_z / "SOURCE_CLEAN.txt", arcname="SOURCE_CLEAN.txt")
            zf.write(bdir_z / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(bdir_z / "STYLE.yaml", arcname="STYLE.yaml")
        rz = bdir_z / "deliveries" / "DEL_VAR_MISS.json"
        _write_json(rz, {"delivery_id": "DEL_VAR_MISS", "novel_id": "SYNTH_R2", "edition_id": "ed_main", "batch_id": bid, "source_clean_sha": sz_sha, "batch_glossary_sha": bgz_sha, "style_yaml_sha": stz_sha, "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
        decz = bdir_z / "staging" / "dec_z.json"
        _write_json(decz, {"decisions": []})
        rc_vz, out_vz, _ = self.run_cli("integrity.py", ["verify-w2-zip", "--novel", "SYNTH_R2", "--batch", bid, "--zip", str(zz), "--delivery-receipt", str(rz), "--w2-decisions", str(decz)])
        self.assertEqual(rc_vz, 3, out_vz)
        self.assertTrue(any("missing=青云宗" in v for v in out_vz["details"]["violations"]))

        # 9. intake-raw0 rejects English-only body (NON_VIETNAMESE_RAW0_DETECTED)
        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R2", "--range", "10-10", "--session", "S10"])[0], 0)
        b10 = ndir / "batches" / "C10_10"
        s10_sha = _write_bytes(b10 / "SOURCE_CLEAN.txt", "第10章 晨\n\n列车清晨出发。\n".encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_R2", "--batch", "C10_10", "--source", str(b10 / "SOURCE_CLEAN.txt")])[0], 0)
        bg10_sha = _write_json(b10 / "BATCH_GLOSSARY.json", {"name": "G10", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []})
        st10_sha = _write_bytes(b10 / "STYLE.yaml", b"translation: |-\n  - OK\n")
        z10 = b10 / "deliveries" / "w2_10.zip"
        with zipfile.ZipFile(z10, "w") as zf:
            zf.write(b10 / "SOURCE_CLEAN.txt", arcname="SOURCE_CLEAN.txt")
            zf.write(b10 / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(b10 / "STYLE.yaml", arcname="STYLE.yaml")
        r10 = b10 / "deliveries" / "DEL_R2_10.json"
        _write_json(r10, {"delivery_id": "DEL_R2_10", "novel_id": "SYNTH_R2", "edition_id": "ed_main", "batch_id": "C10_10", "source_clean_sha": s10_sha, "batch_glossary_sha": bg10_sha, "style_yaml_sha": st10_sha, "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
        dec10 = b10 / "staging" / "dec10.json"
        _write_json(dec10, {"decisions": []})
        self.assertEqual(self.run_cli("integrity.py", ["verify-w2-zip", "--novel", "SYNTH_R2", "--batch", "C10_10", "--zip", str(z10), "--delivery-receipt", str(r10), "--w2-decisions", str(dec10)])[0], 0)
        en_raw0 = b10 / "staging" / "en (Vietnamese).txt"
        _write_bytes(en_raw0, "Chương 10: Bình minh\n\nThe train left at dawn toward the misty northern mountain valley.\n".encode("utf-8"))
        rc_en, out_en, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_R2", "--batch", "C10_10", "--raw0", str(en_raw0), "--delivery-id", "DEL_R2_10"])
        self.assertEqual(rc_en, 3, out_en)
        self.assertEqual(out_en["code"], "NON_VIETNAMESE_RAW0_DETECTED")

        # 10. check-source detects missing blank line under single_blank_between_paragraphs
        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R2", "--range", "11-11", "--session", "S11"])[0], 0)
        b11 = ndir / "batches" / "C11_11"
        noblank = b11 / "staging" / "noblank.txt"
        _write_bytes(noblank, "第11章 测试\nDòng một.\nDòng hai.\n".encode("utf-8"))
        rc_nb, out_nb, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_R2", "--batch", "C11_11", "--source", str(noblank)])
        self.assertEqual(rc_nb, 3, out_nb)
        self.assertTrue(any("PROFILE_MISSING_BLANK_LINE" in e for e in out_nb["details"]["errors"]))

        # 11. radar.py exact line context on duplicate hits + exact span protection
        dup_ctx = h_rad._extract_context_sentences(
            "One.\nBlue bird at the gate.\nThree.\nFour.\nFive.\nBlue bird inside the hall.\nSeven.",
            needle="Blue bird",
            target_line_idx=5,
        )
        self.assertEqual(dup_ctx, ["Five.", "Blue bird inside the hall.", "Seven."])
        line_mix = "Lâm Phong giữ 虚影 trong tay nhưng còn sót 虚影 ngoài lệ."
        keep_spans = ["giữ 虚影 trong"]
        hits_unprot = [
            m.group(0)
            for m in h_rad._CJK_SPAN_RE.finditer(line_mix)
            if not h_rad._is_protected(keep_spans, line_mix, m.group(0), match_span=(m.start(), m.end()))
        ]
        self.assertEqual(hits_unprot, ["虚影"])

        # 12. Tier-3 _verify_qa_receipt rejects proposal bundle digest mismatch, and retry NOOP succeeds after independent patch B
        with tempfile.TemporaryDirectory(prefix="nwu_t3_r2_") as t3_tmp:
            t3_ws = Path(os.path.realpath(t3_tmp))
            self._seed_workspace(t3_ws, include_mini_test_helpers=True)
            ag_orig = (t3_ws / "AGENTS.md").read_bytes()
            ag_new = ag_orig + b"\n<!-- Patch A -->\n"
            st_orig = (t3_ws / "capabilities" / "SKILL_ROUTER.md").read_bytes()
            st_new = st_orig + b"\n<!-- Patch B -->\n"
            _write_bytes(t3_ws / "shared" / "system_patches" / "pending" / "_cand_a.md", ag_new)
            _write_bytes(t3_ws / "shared" / "system_patches" / "pending" / "_cand_b.md", st_new)
            prop_a = t3_ws / "shared" / "system_patches" / "pending" / "_prop_a.json"
            _write_json(prop_a, {"patch_id": "PATCH_A", "summary": "A", "changes": [{"target_relpath": "AGENTS.md", "base_sha256": _sha256(ag_orig), "result_sha256": _sha256(ag_new), "candidate_relpath": "shared/system_patches/pending/_cand_a.md"}]})
            prop_b = t3_ws / "shared" / "system_patches" / "pending" / "_prop_b.json"
            _write_json(prop_b, {"patch_id": "PATCH_B", "summary": "B", "changes": [{"target_relpath": "capabilities/SKILL_ROUTER.md", "base_sha256": _sha256(st_orig), "result_sha256": _sha256(st_new), "candidate_relpath": "shared/system_patches/pending/_cand_b.md"}]})
            rc_sa, st_a, _ = self.run_cli("integrity.py", ["system-stage", "--proposal", str(prop_a)], workspace=t3_ws)
            self.assertEqual(rc_sa, 0)
            rc_sb, st_b, _ = self.run_cli("integrity.py", ["system-stage", "--proposal", str(prop_b)], workspace=t3_ws)
            self.assertEqual(rc_sb, 0)
            qa_a = t3_ws / "shared" / "system_patches" / "pending" / "_qa_a.json"
            _write_json(qa_a, {"patch_id": "PATCH_A", "candidate_bundle_sha256": st_a["candidate_bundle_sha256"], "review_mode": "INDEPENDENT", "verdict": "PASS"})
            qa_b = t3_ws / "shared" / "system_patches" / "pending" / "_qa_b.json"
            _write_json(qa_b, {"patch_id": "PATCH_B", "candidate_bundle_sha256": st_b["candidate_bundle_sha256"], "review_mode": "INDEPENDENT", "verdict": "PASS"})
            # Tamper staged candidate_bundle_sha256 mismatching changes[] -> STAGED_PROPOSAL_DIGEST_TAMPERED
            staged_prop_a = t3_ws / "shared" / "system_patches" / "pending" / "PATCH_A" / "proposal.json"
            sp_doc = json.loads(staged_prop_a.read_text(encoding="utf-8"))
            orig_bundle = sp_doc["candidate_bundle_sha256"]
            sp_doc["candidate_bundle_sha256"] = "0" * 64
            _write_json(staged_prop_a, sp_doc)
            rc_tam, out_tam, _ = self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_A", "--qa-receipt", str(qa_a)], workspace=t3_ws)
            self.assertEqual(rc_tam, 3, out_tam)
            self.assertEqual(out_tam["code"], "STAGED_PROPOSAL_DIGEST_TAMPERED")
            # Restore, apply A then B, then retry A -> NOOP!
            sp_doc["candidate_bundle_sha256"] = orig_bundle
            _write_json(staged_prop_a, sp_doc)
            self.assertEqual(self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_A", "--qa-receipt", str(qa_a)], workspace=t3_ws)[0], 0)
            self.assertEqual(self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_B", "--qa-receipt", str(qa_b)], workspace=t3_ws)[0], 0)
            rc_retry_a, out_retry_a, err_retry_a = self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_A", "--qa-receipt", str(qa_a)], workspace=t3_ws)
            self.assertEqual(rc_retry_a, 0, (out_retry_a, err_retry_a))
            self.assertEqual(out_retry_a["status"], "NOOP")
            self.assertEqual(len(h_int.collect_tracked_core_files(t3_ws)), len(cm.collect_tracked_core_files(t3_ws)))

    def test_a55_r3_blind_qa_remediations(self) -> None:
        from workflow.tests import validate_schemas as vs

        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0("SYNTH_R3", "1-3", session="SR3")
        reader_path = bdir / "Reader_CURRENT.txt"
        reader_sha = cm.sha256_file(reader_path)
        pkg_file = bdir / "staging" / "r3_pkg.jsonl"
        pkg_sha = _write_bytes(
            pkg_file,
            json.dumps(
                {
                    "finding_id": "FND_DOWN",
                    "review_mode": "INDEPENDENT",
                    "verdict": "PASS",
                    "input_sha256": raw0_sha,
                    "reader_readback_sha": reader_sha,
                }
            ).encode("utf-8") + b"\n",
        )

        # 1. check-a51 rejects pending state + drifted SOURCE_CLEAN / STYLE.yaml, and PASSES when closing INDEPENDENT PASS lowers blocking_level to "NONE"
        recs_r3 = [
            _make_ledger_record("OP_R1", 1, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S1", 1, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R2", 2, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S2", 2, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R3", 3, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_S3", 3, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record(
                "OP_D_OPEN", 2, "patched", input_sha=raw0_sha, action="FIX", action_status="open",
                finding_id="FND_DOWN", review_mode="INDEPENDENT", verdict="FAIL",
                reader_readback_sha=reader_sha, blocking_level="B",
            ),
            _make_ledger_record(
                "OP_D_CLOSE", 2, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified",
                finding_id="FND_DOWN", review_mode="INDEPENDENT", verdict="PASS",
                review_package_sha=pkg_sha, reader_readback_sha=reader_sha, blocking_level="NONE",
                evidence_ref="staging/r3_pkg.jsonl", readback_sha=reader_sha,
            ),
            _make_ledger_record("OP_SUM", None, "summary", action="SUMMARY", action_status="summary_recorded"),
        ]
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(recs_r3))

        # Pending state rejected (A51_CHAPTER_NOT_VERIFIED)
        rc_pend, out_pend, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_R3", "--batch", bid])
        self.assertEqual(rc_pend, 3, out_pend)
        self.assertIn("A51_CHAPTER_NOT_VERIFIED:1:pending", out_pend["details"]["violations"])

        # mark-reviewed -> blocking_level downgrade to "NONE" PASSES A51 cleanly!
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_R3", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])[0], 0)
        rc_dn, out_dn, err_dn = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_R3", "--batch", bid])
        self.assertEqual(rc_dn, 0, (out_dn, err_dn))

        # Mutate SOURCE_CLEAN.txt or STYLE.yaml -> check-a51 detects drift
        orig_sc = (bdir / "SOURCE_CLEAN.txt").read_bytes()
        _write_bytes(bdir / "SOURCE_CLEAN.txt", orig_sc + b"\ndrift\n")
        rc_scd, out_scd, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_R3", "--batch", bid])
        self.assertEqual(rc_scd, 3, out_scd)
        self.assertTrue(any("A51_SOURCE_CLEAN_SHA_DRIFT" in v for v in out_scd["details"]["violations"]))
        _write_bytes(bdir / "SOURCE_CLEAN.txt", orig_sc)

        # 2. releasable_chapters omission rejected by validator AND never leaks into FULL Reader
        bs_omit = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs_omit["releasable_chapters"] = [1, 3]
        self.assertTrue(any("BATCH_STATE_RELEASABLE_MISMATCH" in e for e in vs.validate_batch_state_invariants(bs_omit)))
        bs_omit_valid = copy.deepcopy(bs_omit)
        _write_json(bdir / "BATCH_STATE.json", bs_omit_valid)
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_R3", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])[0], 2)
        # Restore valid BATCH_STATE
        bs_omit["releasable_chapters"] = [1, 2, 3]
        _write_json(bdir / "BATCH_STATE.json", bs_omit)

        # 3. apply-reader blocks chapter heading renumbering (READER_CHAPTER_SET_DRIFT)
        p_renum = bdir / "staging" / "p_renum.json"
        _write_json(
            p_renum,
            {
                "expected_before_sha": reader_sha,
                "coord_mode": "anchor_quote",
                "edits": [{"chapter_id": 1, "anchor": "Chương 1: Sơ kiến", "expected_before": "Chương 1: Sơ kiến", "replacement": "Chương 9: Đổi số"}],
            },
        )
        rc_rn, out_rn, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_R3", "--batch", bid, "--patch-file", str(p_renum)])
        self.assertEqual(rc_rn, 5, out_rn)
        self.assertEqual(out_rn["code"], "READER_CHAPTER_SET_DRIFT")

        # 4. ISSUES_AND_LESSONS.csv update without expected_before rejected; delete preserves affected_chapters for diff-master
        iss_add = bdir / "staging" / "iss_add.jsonl"
        row1 = {
            "issue_id": "ISS_R3_1", "stage": "W4", "root_cause_type": "MISSING_RULE",
            "owner_job": "JOB2_TERMINOLOGY", "consumer": "W4_radar", "status": "OPEN",
            "rule_or_guard_ref": "S01-BASE-01", "summary": "Initial",
            "created_at": "2026-12-01", "updated_at": "2026-12-01",
        }
        _write_bytes(iss_add, cm.dump_jsonl_bytes([{"delta_id": "DLT_IR3_1", "target": "ISSUES_AND_LESSONS.csv", "op": "add", "affected_chapters": [2], "row": row1}]))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R3", "--batch", bid, "--deltas", str(iss_add)])[0], 0)
        iss_bad_upd = bdir / "staging" / "iss_upd_nobefore.jsonl"
        row2 = dict(row1, summary="Modified")
        _write_bytes(iss_bad_upd, cm.dump_jsonl_bytes([{"target": "ISSUES_AND_LESSONS.csv", "op": "upsert", "expected_status": "OPEN", "row": row2}]))
        rc_iu, out_iu, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R3", "--batch", bid, "--deltas", str(iss_bad_upd)])
        self.assertEqual(rc_iu, 5, out_iu)
        self.assertEqual(out_iu["code"], "MERGE_CONFLICT")

        # Mark Ch 1-3 reviewed cleanly, then delete ISS_R3_1 with affected_chapters=[2] -> diff-master marks ONLY Ch 2 stale!
        self.assertEqual(self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_R3", "--batch", bid])[0], 0)
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_R3", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])[0], 0)
        iss_del = bdir / "staging" / "iss_del.jsonl"
        _write_bytes(iss_del, cm.dump_jsonl_bytes([{"delta_id": "DLT_IR3_DEL", "target": "ISSUES_AND_LESSONS.csv", "op": "delete", "issue_id": "ISS_R3_1", "expected_before": row1, "affected_chapters": [2]}]))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R3", "--batch", bid, "--deltas", str(iss_del)])[0], 0)
        rc_dm_del, out_dm_del, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_R3", "--batch", bid])
        self.assertEqual(rc_dm_del, 0, out_dm_del)
        self.assertIn("2", out_dm_del["marked_stale"])
        self.assertNotIn("1", out_dm_del["marked_stale"])

        # 5. mark-posted rejects --reader inside a DIFFERENT batch dir of same novel
        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R3", "--range", "4-5", "--session", "S45"])[0], 0)
        b45 = ndir / "batches" / "C4_5"
        r45 = b45 / "Reader_CURRENT.txt"
        _write_bytes(r45, reader_path.read_bytes())
        rc_mp_cross, out_mp_cross, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_R3", "--batch", bid, "--range", "1-1", "--reader", str(r45)])
        self.assertEqual(rc_mp_cross, 5, out_mp_cross)
        self.assertEqual(out_mp_cross["code"], "READER_OUTSIDE_BATCH")

        # 6. sweep-family reports exact inspected chapters_scanned
        pat_c1 = bdir / "staging" / "pat_c1.json"
        _write_json(pat_c1, {"family_id": "FAM_C1", "patterns": [{"pattern_id": "PC1", "mode": "literal", "pattern": "Lâm Phong", "chapters": [1]}]})
        sf_out = bdir / "staging" / "sf_c1.jsonl"
        rc_sf1, out_sf1, _ = self.run_cli("radar.py", ["sweep-family", "--novel", "SYNTH_R3", "--batch", bid, "--pattern-file", str(pat_c1), "--out", str(sf_out)])
        self.assertEqual(rc_sf1, 0, out_sf1)
        self.assertEqual(out_sf1["chapters_scanned"], [1])

        # 7. verify-w2-zip rejects {} schema-invalid MASTER_GLOSSARY.json; intake-raw0 rejects reversed chapter order
        _write_json(ndir / "MASTER_GLOSSARY.json", {})
        rc_mgb, out_mgb, _ = self.run_cli(
            "integrity.py",
            [
                "verify-w2-zip", "--novel", "SYNTH_R3", "--batch", bid,
                "--zip", str(bdir / "deliveries" / f"{bid}_W2.zip"),
                "--delivery-receipt", str(bdir / "deliveries" / "DEL_001.json"),
                "--w2-decisions", str(bdir / "staging" / "w2_decisions.json"),
            ],
        )
        self.assertEqual(rc_mgb, 3, out_mgb)
        self.assertTrue(any("W2_MASTER_GLOSSARY_INVALID" in v for v in out_mgb["details"]["violations"]))

        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R3", "--range", "20-21", "--session", "S2021"])[0], 0)
        b20 = ndir / "batches" / "C20_21"
        s20_sha = _write_bytes(b20 / "SOURCE_CLEAN.txt", "第20章 一\n\n正文。\n\n第21章 二\n\n正文。\n".encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_R3", "--batch", "C20_21", "--source", str(b20 / "SOURCE_CLEAN.txt")])[0], 0)
        bg20_sha = _write_json(b20 / "BATCH_GLOSSARY.json", {"name": "G20", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []})
        st20_sha = _write_bytes(b20 / "STYLE.yaml", b"translation: |-\n  - OK\n")
        z20 = b20 / "deliveries" / "w2_20.zip"
        with zipfile.ZipFile(z20, "w") as zf:
            zf.write(b20 / "SOURCE_CLEAN.txt", arcname="SOURCE_CLEAN.txt")
            zf.write(b20 / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(b20 / "STYLE.yaml", arcname="STYLE.yaml")
        _write_json(ndir / "MASTER_GLOSSARY.json", {"schema_version": 1, "novel_id": "SYNTH_R3", "updated_at": None, "terms": []})
        r20 = b20 / "deliveries" / "DEL_2021.json"
        _write_json(r20, {"delivery_id": "DEL_2021", "novel_id": "SYNTH_R3", "edition_id": "ed_main", "batch_id": "C20_21", "source_clean_sha": s20_sha, "batch_glossary_sha": bg20_sha, "style_yaml_sha": st20_sha, "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
        dec20 = b20 / "staging" / "dec20.json"
        _write_json(dec20, {"decisions": []})
        self.assertEqual(self.run_cli("integrity.py", ["verify-w2-zip", "--novel", "SYNTH_R3", "--batch", "C20_21", "--zip", str(z20), "--delivery-receipt", str(r20), "--w2-decisions", str(dec20)])[0], 0)
        rev_r0 = b20 / "staging" / "rev_order (Vietnamese).txt"
        _write_bytes(rev_r0, "Chương 21: Hai\n\nNội dung hai mươi mốt.\n\nChương 20: Một\n\nNội dung hai mươi.\n".encode("utf-8"))
        rc_rev, out_rev, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_R3", "--batch", "C20_21", "--raw0", str(rev_r0), "--delivery-id", "DEL_2021"])
        self.assertEqual(rc_rev, 3, out_rev)
        self.assertEqual(out_rev["code"], "RAW0_CHAPTER_PARITY_MISMATCH")

        # 8. Real 2-file Tier-3 mid-swap crash -> ImportError + TIER3_RECOVERY_PENDING -> emergency stdlib recovery (--workspace=...) -> patch_id replay blocked
        with tempfile.TemporaryDirectory(prefix="nwu_t3_emg_") as emg_tmp:
            emg_ws = Path(os.path.realpath(emg_tmp))
            self._seed_workspace(emg_ws, include_mini_test_helpers=True)
            cm_path = emg_ws / "workflow" / "helpers" / "_common.py"
            int_path = emg_ws / "workflow" / "helpers" / "integrity.py"
            orig_cm_bytes = cm_path.read_bytes()
            orig_int_bytes = int_path.read_bytes()

            cand_cm = emg_ws / "shared" / "system_patches" / "pending" / "_cand_cm.py"
            cand_int = emg_ws / "shared" / "system_patches" / "pending" / "_cand_int.py"
            cm_new_sha = _write_bytes(cand_cm, orig_cm_bytes + b"\nTIER3_CANARY_FLAG = True\n")
            int_new_bytes = orig_int_bytes.replace(
                b"    today_iso,",
                b"    TIER3_CANARY_FLAG,\n    today_iso,",
                1,
            )
            self.assertIn(b"TIER3_CANARY_FLAG", int_new_bytes)
            int_new_sha = _write_bytes(cand_int, int_new_bytes)

            prop_cr = emg_ws / "shared" / "system_patches" / "pending" / "_prop_cr.json"
            _write_json(
                prop_cr,
                {
                    "patch_id": "PATCH_REAL_CR",
                    "summary": "Real 2-file Tier-3 mid-swap crash test",
                    "changes": [
                        {
                            "target_relpath": "workflow/helpers/integrity.py",
                            "base_sha256": _sha256(orig_int_bytes),
                            "result_sha256": int_new_sha,
                            "candidate_relpath": "shared/system_patches/pending/_cand_int.py",
                        },
                        {
                            "target_relpath": "workflow/helpers/_common.py",
                            "base_sha256": _sha256(orig_cm_bytes),
                            "result_sha256": cm_new_sha,
                            "candidate_relpath": "shared/system_patches/pending/_cand_cm.py",
                        },
                    ],
                },
            )
            rc_sc, out_sc, err_sc = self.run_cli("integrity.py", ["system-stage", "--proposal", str(prop_cr)], workspace=emg_ws)
            self.assertEqual(rc_sc, 0, (out_sc, err_sc))
            qa_cr = emg_ws / "shared" / "system_patches" / "pending" / "_qa_cr.json"
            _write_json(
                qa_cr,
                {"patch_id": "PATCH_REAL_CR", "candidate_bundle_sha256": out_sc["candidate_bundle_sha256"], "review_mode": "INDEPENDENT", "verdict": "PASS"},
            )
            rc_cr, _, _ = self.run_cli(
                "integrity.py",
                ["system-apply", "--patch-id", "PATCH_REAL_CR", "--qa-receipt", str(qa_cr)],
                workspace=emg_ws,
                env_extra={"NWU_TEST_MODE": "1", "NWU_TEST_T3_CRASH_AFTER_INDEX": "0"},
            )
            self.assertEqual(rc_cr, 99)
            self.assertTrue((emg_ws / "shared" / "system_patches" / "pending" / ".tier3_swap_journal.json").is_file())

            emg_env = cm.build_clean_subprocess_env({"PYTHONPATH": str(emg_ws)})
            # Confirm broken import on half-swapped integrity.py + normal helper lease blocked
            proc_brk = subprocess.run(
                [sys.executable, str(int_path), "sha256", "--file", str(emg_ws / "AGENTS.md"), "--workspace", str(emg_ws), "--json"],
                cwd=str(emg_ws), env=emg_env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertNotEqual(proc_brk.returncode, 0)
            self.assertIn("TIER3_CANARY_FLAG", proc_brk.stderr)
            rc_bl, out_bl, _ = self.run_cli("batch.py", ["parse-range", "--expr", "1-2"], workspace=emg_ws)
            self.assertEqual(rc_bl, 4, out_bl)
            self.assertEqual(out_bl["code"], "TIER3_RECOVERY_PENDING")

            # Emergency stdlib fallback requires --patch-id (exit 2)
            proc_nopid = subprocess.run(
                [sys.executable, str(int_path), f"--workspace={emg_ws}", "system-recover", "--json"],
                cwd=str(emg_ws), env=emg_env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc_nopid.returncode, 2, (proc_nopid.stdout, proc_nopid.stderr))
            self.assertEqual(json.loads(proc_nopid.stdout)["code"], "MISSING_PATCH_ID")

            # Emergency stdlib recovery with pre-subcommand --workspace=... succeeds & restores exact bytes
            proc_emg = subprocess.run(
                [sys.executable, str(int_path), f"--workspace={emg_ws}", "system-recover", "--patch-id", "PATCH_REAL_CR", "--json"],
                cwd=str(emg_ws), env=emg_env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc_emg.returncode, 0, (proc_emg.stdout, proc_emg.stderr))
            emg_res = json.loads(proc_emg.stdout)
            self.assertTrue(emg_res["emergency_stdlib"])
            self.assertEqual(emg_res["status"], "RECOVERED_ROLLED_BACK")
            self.assertEqual(int_path.read_bytes(), orig_int_bytes)
            self.assertEqual(cm_path.read_bytes(), orig_cm_bytes)
            self.assertFalse((emg_ws / "shared" / "system_patches" / "pending" / ".tier3_swap_journal.json").exists())
            self.assertEqual(self.run_cli("batch.py", ["parse-range", "--expr", "1-2"], workspace=emg_ws)[0], 0)

            # Re-using an already-applied patch_id is rejected by system-stage
            _write_json(emg_ws / "shared" / "system_patches" / "applied" / "PATCH_OLD.json", {"patch_id": "PATCH_OLD", "changes": []})
            ag_b = (emg_ws / "AGENTS.md").read_bytes()
            ag_n = ag_b + b"\n<!-- new -->\n"
            _write_bytes(emg_ws / "shared" / "system_patches" / "pending" / "_cand_old.md", ag_n)
            prop_old = emg_ws / "shared" / "system_patches" / "pending" / "_prop_old.json"
            _write_json(prop_old, {"patch_id": "PATCH_OLD", "summary": "Replay", "changes": [{"target_relpath": "AGENTS.md", "base_sha256": _sha256(ag_b), "result_sha256": _sha256(ag_n), "candidate_relpath": "shared/system_patches/pending/_cand_old.md"}]})
            rc_rp, out_rp, _ = self.run_cli("integrity.py", ["system-stage", "--proposal", str(prop_old)], workspace=emg_ws)
            self.assertEqual(rc_rp, 5, out_rp)
            self.assertEqual(out_rp["code"], "PATCH_ID_ALREADY_APPLIED")

    def test_a55_r4_blind_qa_remediations(self) -> None:
        # 1. Closed/abandoned batch cannot run check-source; out-of-order source & trailing_eol=false blocked; BODY_MISSING preserved over bare [TITLE_ONLY]
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0("SYNTH_R4")
        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R4", "--range", "10-11", "--session", "S1011"])[0], 0)
        b10 = ndir / "batches" / "C10_11"
        _write_bytes(b10 / "SOURCE_CLEAN.txt", "第10章 一\n\n正文。\n\n第11章 二\n\n正文。\n".encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["close", "--novel", "SYNTH_R4", "--batch", "C10_11", "--session", "S1011", "--force-abandon"])[0], 0)
        rc_ab, out_ab, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_R4", "--batch", "C10_11", "--source", str(b10 / "SOURCE_CLEAN.txt")])
        self.assertEqual(rc_ab, 5, out_ab)
        self.assertEqual(out_ab["code"], "BATCH_NOT_ACTIVE")

        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R4", "--range", "12-13", "--session", "S1213"])[0], 0)
        b12 = ndir / "batches" / "C12_13"
        _write_bytes(b12 / "SOURCE_CLEAN.txt", "第13章 Hai\n\n正文。\n\n第12章 Một\n\n正文。\n".encode("utf-8"))
        rc_ord, out_ord, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_R4", "--batch", "C12_13", "--source", str(b12 / "SOURCE_CLEAN.txt")])
        self.assertEqual(rc_ord, 3, out_ord)
        self.assertTrue(any("SOURCE_CHAPTER_ORDER_MISMATCH" in e for e in out_ord["details"]["errors"]), out_ord)

        # trailing_eol=false rejects trailing LF; BODY_MISSING row cannot be downgraded by bare [TITLE_ONLY]
        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R4", "--range", "14-14", "--session", "S14"])[0], 0)
        b14 = ndir / "batches" / "C14_14"
        prof = json.loads((ndir / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
        prof["trailing_eol"] = False
        _write_json(ndir / "NOVEL_PROFILE.json", prof)
        _write_bytes(b14 / "SOURCE_CLEAN.txt", "第14章 十四\n\n[TITLE_ONLY]\n".encode("utf-8"))
        with (ndir / "CHAPTER_MAP.csv").open("a", encoding="utf-8", newline="") as fh:
            fh.write("14,14,14,14,ed_main,Chapter 14,BODY_MISSING,false,,,\n")
        rc_t14, out_t14, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_R4", "--batch", "C14_14", "--source", str(b14 / "SOURCE_CLEAN.txt")])
        self.assertEqual(rc_t14, 3, out_t14)
        self.assertTrue(any("PROFILE_UNEXPECTED_TRAILING_EOL" in e for e in out_t14["details"]["errors"]), out_t14)
        self.assertIn(14, out_t14["details"]["body_missing_active"])
        prof["trailing_eol"] = True
        _write_json(ndir / "NOVEL_PROFILE.json", prof)

        # 2. MASTER_GLOSSARY auto-version bump prevents same-version lost update; delete enforces expected_before; NOVEL_PROFILE novel_id immutable
        t_dup1 = _make_master_term("T_MG_V", "灵石", "Linh Thạch", version=1)
        d_mg1 = bdir / "staging" / "d_mg1.jsonl"
        _write_bytes(d_mg1, cm.dump_jsonl_bytes([{"delta_id": "DLT_R4_MG1", "target": "MASTER_GLOSSARY.json", "op": "add", "term": t_dup1}]))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R4", "--batch", bid, "--deltas", str(d_mg1)])[0], 0)
        d_mg2 = bdir / "staging" / "d_mg2.jsonl"
        _write_bytes(
            d_mg2,
            cm.dump_jsonl_bytes(
                [
                    {"target": "MASTER_GLOSSARY.json", "op": "update", "expected_version": 1, "term": {**t_dup1, "target": "Linh Thạch A"}},
                    {"target": "MASTER_GLOSSARY.json", "op": "update", "expected_version": 1, "term": {**t_dup1, "target": "Linh Thạch B"}},
                ]
            ),
        )
        rc_mg2, out_mg2, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R4", "--batch", bid, "--deltas", str(d_mg2)])
        self.assertEqual(rc_mg2, 5, out_mg2)
        self.assertEqual(out_mg2["code"], "MERGE_CONFLICT")

        d_del_bad = bdir / "staging" / "d_del_bad.jsonl"
        _write_bytes(d_del_bad, cm.dump_jsonl_bytes([{"target": "MASTER_GLOSSARY.json", "op": "delete", "source": "灵石", "scope": "global", "expected_before": {**t_dup1, "target": "Wrong"}}]))
        rc_db, out_db, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R4", "--batch", bid, "--deltas", str(d_del_bad)])
        self.assertEqual(rc_db, 5, out_db)
        self.assertEqual(out_db["code"], "MERGE_CONFLICT")

        d_nid = bdir / "staging" / "d_nid.jsonl"
        _write_bytes(d_nid, cm.dump_jsonl_bytes([{"target": "NOVEL_PROFILE.json", "mode": "patch_keys", "key_patches": {"novel_id": {"expected_before": "SYNTH_R4", "after": "OTHER_NOVEL"}}}]))
        rc_nid, out_nid, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R4", "--batch", bid, "--deltas", str(d_nid)])
        self.assertEqual(rc_nid, 5, out_nid)
        self.assertEqual(out_nid["code"], "NOVEL_ID_IMMUTABLE")

        # 3. verify-w2-zip rejects zero-hit term & non-ceo_lock MASTER target drift; intake-raw0 rejects cross-delivery filename conflict
        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R4", "--range", "15-15", "--session", "S15"])[0], 0)
        b15 = ndir / "batches" / "C15_15"
        s15_sha = _write_bytes(b15 / "SOURCE_CLEAN.txt", "第15章 十五\n\n虚影重现，没有灵石。\n".encode("utf-8"))
        # Write SOURCE without 灵石 by removing "灵石": make CLEAN strictly say "虚影重现。"
        s15_sha = _write_bytes(b15 / "SOURCE_CLEAN.txt", "第15章 十五\n\n虚影重现。\n".encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_R4", "--batch", "C15_15", "--source", str(b15 / "SOURCE_CLEAN.txt")])[0], 0)
        bg15_sha = _write_json(
            b15 / "BATCH_GLOSSARY.json",
            {
                "name": "G15", "source_lang": "zh-CN", "target_lang": "vi-VN",
                "terms": [
                    {"category": "other", "source": "虚影", "target": "Bóng Sai"},
                    {"category": "item", "source": "玄铁", "target": "Huyền Thiết"},
                ],
            },
        )
        st15_sha = _write_bytes(b15 / "STYLE.yaml", b"translation: |-\n  - OK\n")
        z15 = b15 / "deliveries" / "w2_15.zip"
        with zipfile.ZipFile(z15, "w") as zf:
            zf.write(b15 / "SOURCE_CLEAN.txt", arcname="SOURCE_CLEAN.txt")
            zf.write(b15 / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(b15 / "STYLE.yaml", arcname="STYLE.yaml")
        r15_a = b15 / "deliveries" / "DEL_A.json"
        _write_json(r15_a, {"delivery_id": "DEL_A", "novel_id": "SYNTH_R4", "edition_id": "ed_main", "batch_id": "C15_15", "source_clean_sha": s15_sha, "batch_glossary_sha": bg15_sha, "style_yaml_sha": st15_sha, "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
        dec15 = b15 / "staging" / "dec15.json"
        _write_json(dec15, {"decisions": []})
        rc_z15, out_z15, _ = self.run_cli("integrity.py", ["verify-w2-zip", "--novel", "SYNTH_R4", "--batch", "C15_15", "--zip", str(z15), "--delivery-receipt", str(r15_a), "--w2-decisions", str(dec15)])
        self.assertEqual(rc_z15, 3, out_z15)
        viols15 = out_z15["details"]["violations"]
        self.assertTrue(any("W2_MASTER_TARGET_DRIFT" in v for v in viols15), viols15)
        self.assertTrue(any("W2_ZERO_HIT_TERM_IN_BATCH_GLOSSARY" in v for v in viols15), viols15)

        bg15_ok_sha = _write_json(b15 / "BATCH_GLOSSARY.json", {"name": "G15", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": [{"category": "other", "source": "虚影", "target": "Hư Ảnh"}]})
        with zipfile.ZipFile(z15, "w") as zf:
            zf.write(b15 / "SOURCE_CLEAN.txt", arcname="SOURCE_CLEAN.txt")
            zf.write(b15 / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(b15 / "STYLE.yaml", arcname="STYLE.yaml")
        _write_json(r15_a, {"delivery_id": "DEL_A", "novel_id": "SYNTH_R4", "edition_id": "ed_main", "batch_id": "C15_15", "source_clean_sha": s15_sha, "batch_glossary_sha": bg15_ok_sha, "style_yaml_sha": st15_sha, "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
        r15_b = b15 / "deliveries" / "DEL_B.json"
        _write_json(r15_b, {"delivery_id": "DEL_B", "novel_id": "SYNTH_R4", "edition_id": "ed_main", "batch_id": "C15_15", "source_clean_sha": s15_sha, "batch_glossary_sha": bg15_ok_sha, "style_yaml_sha": st15_sha, "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
        self.assertEqual(self.run_cli("integrity.py", ["verify-w2-zip", "--novel", "SYNTH_R4", "--batch", "C15_15", "--zip", str(z15), "--delivery-receipt", str(r15_a), "--w2-decisions", str(dec15)])[0], 0)
        self.assertEqual(self.run_cli("integrity.py", ["verify-w2-zip", "--novel", "SYNTH_R4", "--batch", "C15_15", "--zip", str(z15), "--delivery-receipt", str(r15_b), "--w2-decisions", str(dec15)])[0], 0)
        raw0_b = b15 / "staging" / "DEL_B_raw (Vietnamese).txt"
        _write_bytes(raw0_b, "Chương 15: Mười lăm\n\nNội dung tiếng Việt đầy đủ.\n".encode("utf-8"))
        rc_mix, out_mix, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_R4", "--batch", "C15_15", "--raw0", str(raw0_b), "--delivery-id", "DEL_A"])
        self.assertEqual(rc_mix, 5, out_mix)
        self.assertEqual(out_mix["code"], "RAW0_DELIVERY_ID_FILENAME_CONFLICT")

        # 4. A51 unresolved_receipted rejects wrong-chapter receipt; W5 export preserves pre-heading preamble
        self.assertEqual(self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_R4", "--batch", bid])[0], 0)
        rc_rad, _, err_rad = self.run_cli("radar.py", ["scan", "--novel", "SYNTH_R4", "--batch", bid, "--out", str(bdir / "staging" / "radar_r4.jsonl")])
        self.assertEqual(rc_rad, 0, err_rad)
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_R4", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])[0], 0)
        radar_base_recs = [
            _make_ledger_record(f"OP_R4_R{c}", c, "radar_done", input_sha=raw0_sha)
            for c in (1, 2, 3)
        ]
        sem_base_recs = [
            _make_ledger_record(f"OP_R4_S{c}", c, "semantic_reviewed", input_sha=raw0_sha)
            for c in (1, 2, 3)
        ]
        sum_rec = _make_ledger_record("OP_R4_SUM", None, "summary", action="SUMMARY", action_status="summary_recorded")
        wrong_ev = bdir / "staging" / "ev_ch1.json"
        _write_json(wrong_ev, {"ceo_approved": True, "chapter_id": 1, "finding_id": "W_OTHER"})
        _write_bytes(
            bdir / "QA_LEDGER.jsonl",
            cm.dump_jsonl_bytes(
                radar_base_recs
                + sem_base_recs
                + [
                    sum_rec,
                    _make_ledger_record(
                        "OP_R4_W2_BAD", 2, "semantic_reviewed", input_sha=raw0_sha,
                        action="UNRESOLVED", action_status="unresolved_receipted", finding_id="W_WARN_C2",
                        review_mode="INDEPENDENT", verdict="FAIL", blocking_level="C", evidence_ref="staging/ev_ch1.json",
                    ),
                ]
            ),
        )
        rc_a51, out_a51, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_R4", "--batch", bid])
        self.assertEqual(rc_a51, 3, out_a51)
        self.assertTrue(any("A51_UNRESOLVED_RECEIPT_SCOPE_MISMATCH:2:W_WARN_C2" in v for v in out_a51["details"]["violations"]), out_a51)

        right_ev = bdir / "staging" / "ev_ch2.json"
        _write_json(right_ev, {"ceo_approved": True, "chapter_id": 2, "finding_id": "W_WARN_C2"})
        _write_bytes(
            bdir / "QA_LEDGER.jsonl",
            cm.dump_jsonl_bytes(
                radar_base_recs
                + sem_base_recs
                + [
                    sum_rec,
                    _make_ledger_record(
                        "OP_R4_W2_OK", 2, "semantic_reviewed", input_sha=raw0_sha,
                        action="UNRESOLVED", action_status="unresolved_receipted", finding_id="W_WARN_C2",
                        review_mode="INDEPENDENT", verdict="FAIL", blocking_level="C", evidence_ref="staging/ev_ch2.json",
                    ),
                ]
            ),
        )
        rc_a51_ok, out_a51_ok, err_a51_ok = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_R4", "--batch", bid])
        self.assertEqual(rc_a51_ok, 0, (out_a51_ok, err_a51_ok))

        # W5 export preserves pre-heading preamble in FULL_Reader.txt while keeping POSTED chapter SHA exact
        rdr_pre = "Lời tựa của dịch giả.\n\n".encode("utf-8") + (bdir / "Reader_CURRENT.txt").read_bytes()
        pre_sha = _write_bytes(bdir / "Reader_CURRENT.txt", rdr_pre)
        bs_pre = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs_pre["reader_current_sha"] = pre_sha
        _write_json(bdir / "BATCH_STATE.json", bs_pre)
        with (bdir / "QA_LEDGER.jsonl").open("ab") as lf:
            lf.write(
                cm.dump_jsonl_bytes(
                    [
                        _make_ledger_record(
                            "OP_R4_FIX_PRE", 1, "verified", input_sha=raw0_sha,
                            action="FIX", action_status="applied_verified", finding_id=None,
                            review_mode="INDEPENDENT", verdict="PASS",
                            reader_readback_sha=pre_sha, readback_sha=pre_sha, evidence_ref=None,
                        )
                    ]
                )
            )
        self.assertEqual(self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_R4", "--batch", bid, "--range", "1-1", "--reader", str(bdir / "Reader_CURRENT.txt")])[0], 0)
        z_exp = bdir / "exports" / "SYNTH_R4_C1_3.zip"
        rc_ex, out_ex, err_ex = self.run_cli("export.py", ["w5-zip", "--novel", "SYNTH_R4", "--batch", bid, "--hako-range", "2-3", "--out-zip", str(z_exp)])
        self.assertEqual(rc_ex, 0, (out_ex, err_ex))
        with zipfile.ZipFile(z_exp, "r") as zf:
            full_txt = zf.read(f"SYNTH_R4_{bid}_FULL_Reader.txt").decode("utf-8")
            self.assertTrue(full_txt.startswith("Lời tựa của dịch giả."), full_txt[:40])

        # 5. NEGATIVE_KEEP line-anchored allows non-anchored line edit & radar flags drift when anchored line drops term; sweep unaligned returns ([], False)
        ndir_nk, bdir_nk, bid_nk, _ = self.setup_w2_and_raw0("SYNTH_R4_NK")
        _write_bytes(
            bdir_nk / "Reader_CURRENT.txt",
            (
                "Chương 1: Sơ kiến\n\nLâm Phong tới Thanh Vân Kiếm Tông.\n\n"
                "Chương 2: Thí luyện\n\nTrước cổng Thanh Vân Kiếm Tông gió thổi vi vu.\nNgoài sân cũng có gió thổi nhẹ.\n\n"
                "Chương 3: Đường về\n\nHoàng hôn buông xuống, đường núi tĩnh lặng.\n"
            ).encode("utf-8"),
        )
        rdr2_text = (bdir_nk / "Reader_CURRENT.txt").read_text(encoding="utf-8")
        anch_idx = next(i for i, ln in enumerate(rdr2_text.splitlines(), 1) if "gió thổi vi vu" in ln)
        other_idx = next(i for i, ln in enumerate(rdr2_text.splitlines(), 1) if "gió thổi nhẹ" in ln)
        _write_bytes(
            ndir_nk / "NEGATIVE_KEEP.jsonl",
            cm.dump_jsonl_bytes(
                [
                    {
                        "keep_id": "NK_LINE_ANCH", "type": "usage_correct", "chapter_id": 2,
                        "source_exact": "gió thổi", "coord_mode": "absolute_line",
                        "anchor_ref": f"L{anch_idx}", "verdict_tag": "KEEP", "reason": "Line-anchored keep",
                        "scope": "line", "provenance": "test", "unchanged_verified": True,
                    }
                ]
            ),
        )
        bs2 = json.loads((bdir_nk / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs2["reader_current_sha"] = cm.sha256_file(bdir_nk / "Reader_CURRENT.txt")
        _write_json(bdir_nk / "BATCH_STATE.json", bs2)
        # Re-edit allowed on non-anchored line (other_idx)
        p_other = bdir_nk / "staging" / "p_other.json"
        _write_json(p_other, {"expected_before_sha": cm.sha256_file(bdir_nk / "Reader_CURRENT.txt"), "coord_mode": "absolute_line", "edits": [{"line": other_idx, "expected_before": "Ngoài sân cũng có gió thổi nhẹ.", "replacement": "Ngoài sân lặng gió."}]})
        self.assertEqual(self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_R4_NK", "--batch", bid_nk, "--patch-file", str(p_other)])[0], 0)
        # Editing anchored line without protected span is STILL blocked
        p_anch = bdir_nk / "staging" / "p_anch.json"
        _write_json(p_anch, {"expected_before_sha": cm.sha256_file(bdir_nk / "Reader_CURRENT.txt"), "coord_mode": "absolute_line", "edits": [{"line": anch_idx, "expected_before": "Trước cổng Thanh Vân Kiếm Tông gió thổi vi vu.", "replacement": "Trước cổng Thanh Vân Kiếm Tông yên ả."}]})
        rc_pa, out_pa, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_R4_NK", "--batch", bid_nk, "--patch-file", str(p_anch)])
        self.assertEqual(rc_pa, 5, out_pa)
        self.assertEqual(out_pa["code"], "NEGATIVE_KEEP_VIOLATION")

        # Put "gió thổi" ONLY on other_idx (not anchored line) -> radar.py flags negative_keep_drift
        cur_txt = (bdir_nk / "Reader_CURRENT.txt").read_text(encoding="utf-8").replace("gió thổi vi vu", "yên ả").replace("lặng gió", "có gió thổi")
        _write_bytes(bdir_nk / "Reader_CURRENT.txt", cur_txt.encode("utf-8"))
        rad_nk = bdir_nk / "staging" / "rad_nk.jsonl"
        self.assertEqual(self.run_cli("radar.py", ["scan", "--novel", "SYNTH_R4_NK", "--batch", bid_nk, "--out", str(rad_nk)])[0], 0)
        rad_recs = [json.loads(ln) for ln in rad_nk.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertTrue(any(r["kind"] == "negative_keep_drift" and r["detail"]["keep_id"] == "NK_LINE_ANCH" for r in rad_recs), rad_recs)

        # Unaligned sweep-family (cn_expected absent + unequal paragraph counts) -> source_context_sentences=[] & source_context_aligned=False
        pat_un = bdir_nk / "staging" / "pat_un.json"
        _write_json(pat_un, {"family_id": "FAM_UN", "patterns": [{"id": "P_UN", "mode": "vi_to_cn_reverse", "vi_pattern": "tĩnh lặng", "cn_expected": "不存在的词", "chapters": [3]}]})
        out_un = bdir_nk / "staging" / "out_un.jsonl"
        _write_bytes(bdir_nk / "Reader_CURRENT.txt", (cur_txt + "\nĐoạn thêm làm lệch số đoạn chương 3.\n").encode("utf-8"))
        self.assertEqual(self.run_cli("radar.py", ["sweep-family", "--novel", "SYNTH_R4_NK", "--batch", bid_nk, "--pattern-file", str(pat_un), "--out", str(out_un)])[0], 0)
        un_hits = [json.loads(ln) for ln in out_un.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertTrue(un_hits and un_hits[0]["source_context_sentences"] == [] and un_hits[0]["source_context_aligned"] is False, un_hits)

        # 6. W2 slice-window does NOT pick future closed batch C20_25 when slicing earlier C18_19
        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R4", "--range", "20-21", "--session", "S2021"])[0], 0)
        b20 = ndir / "batches" / "C20_21"
        _write_bytes(b20 / "Reader_CURRENT.txt", "Chương 20: Tương lai\n\nDữ liệu tương lai.\n\nChương 21: Sau\n\nSau.\n".encode("utf-8"))
        bs20 = json.loads((b20 / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs20["stage"] = "CLOSED"
        bs20["current_gate"] = "CLOSED"
        bs20["lifecycle_flags"]["semantic_verified"] = True
        _write_json(b20 / "BATCH_STATE.json", bs20)

        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R4", "--range", "18-18", "--session", "S18"])[0], 0)
        b18 = ndir / "batches" / "C18_18"
        _write_bytes(b18 / "SOURCE_CLEAN.txt", "第18章 十八\n\n正文。\n".encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_R4", "--batch", "C18_18", "--source", str(b18 / "SOURCE_CLEAN.txt")])[0], 0)
        sl18 = b18 / "staging" / "w2_18"
        self.assertEqual(self.run_cli("batch.py", ["slice-window", "--novel", "SYNTH_R4", "--batch", "C18_18", "--chapters", "18", "--mode", "w2-source", "--out-dir", str(sl18)])[0], 0)
        ex18 = (sl18 / "PREVIOUS_READER_excerpt.txt").read_text(encoding="utf-8")
        self.assertNotIn("Dữ liệu tương lai", ex18)

        # 7. Malformed NOVEL_PROFILE.json returns exit 2 INVALID_NOVEL_PROFILE (never exit 6 AttributeError)
        bad_prof = json.loads((ndir / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
        bad_prof["false_heading_guards"] = ["^第3章 秘录$"]
        _write_json(ndir / "NOVEL_PROFILE.json", bad_prof)
        rc_bp, out_bp, _ = self.run_cli("batch.py", ["parse-range", "--expr", "1-2"])
        self.assertEqual(rc_bp, 0)
        rc_bprof, out_bprof, _ = self.run_cli("integrity.py", ["bridge-guard", "--novel", "SYNTH_R4"])
        self.assertEqual(rc_bprof, 2, out_bprof)
        self.assertEqual(out_bprof["code"], "INVALID_NOVEL_PROFILE")

    def test_a55_r5_blind_qa_remediations(self) -> None:
        # 1. W4 -> POSTED Ch 1 (with verified Blocking finding FND_CH1) -> W5 Mode A edit unposted Ch 2 -> mark-reviewed -> w5-zip PASSES!
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0("SYNTH_R5")
        reader = bdir / "Reader_CURRENT.txt"
        pkg_ch1 = bdir / "staging" / "pkg_ch1.jsonl"
        r0_sha = cm.sha256_file(reader)
        _write_bytes(
            pkg_ch1,
            cm.dump_jsonl_bytes(
                [{"finding_id": "FND_CH1", "review_mode": "INDEPENDENT", "verdict": "PASS", "input_sha256": raw0_sha, "reader_readback_sha": r0_sha}]
            ),
        )
        base_ledger = [
            _make_ledger_record("OP_R5_R1", 1, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_R5_R2", 2, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_R5_R3", 3, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_R5_S1", 1, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R5_S2", 2, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R5_S3", 3, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record(
                "OP_R5_B1", 1, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified",
                finding_id="FND_CH1", root_issue_id="ROOT_R5_1", candidate_key="C1:L3",
                review_mode="INDEPENDENT", verdict="PASS", review_package_sha=cm.sha256_file(pkg_ch1),
                reader_readback_sha=r0_sha, blocking_level="A", fix_loop_count=1,
                evidence_ref="staging/pkg_ch1.jsonl", readback_sha=r0_sha,
            ),
            # 2. Candidate-key non-blocking warning escalated and resolved under finding_id -> must NOT deadlock check-a51
            _make_ledger_record(
                "OP_R5_OPEN_CK", 2, "semantic_reviewed", input_sha=raw0_sha,
                action="NO_PROMOTION", action_status="open", finding_id=None, candidate_key="CK_ESC",
                review_mode="INDEPENDENT", verdict="FAIL", blocking_level="C", evidence_ref=None,
            ),
            _make_ledger_record(
                "OP_R5_ESC_FIX", 2, "verified", input_sha=raw0_sha,
                action="FIX", action_status="applied_verified", finding_id="FND_ESC",
                root_issue_id="ROOT_ESC", candidate_key="CK_ESC",
                review_mode="INDEPENDENT", verdict="PASS", review_package_sha=cm.sha256_file(pkg_ch1),
                reader_readback_sha=r0_sha, blocking_level="NONE", evidence_ref=None, readback_sha=r0_sha,
            ),
            _make_ledger_record("OP_R5_SUM", None, "summary", action="SUMMARY", action_status="summary_recorded"),
        ]
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(base_ledger))
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_R5", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])[0], 0)
        self.assertEqual(self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_R5", "--batch", bid])[0], 0)
        self.assertEqual(self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_R5", "--batch", bid, "--range", "1-1", "--reader", str(reader)])[0], 0)

        # Now apply a W5 Mode A edit on unposted Ch 2
        p_c2 = bdir / "staging" / "p_c2.json"
        _write_json(p_c2, {"expected_before_sha": r0_sha, "coord_mode": "anchor_quote", "edits": [{"chapter_id": 2, "anchor": "mây trắng lượn lờ", "expected_before": "mây trắng lượn lờ", "replacement": "mây trắng bồng bềnh"}]})
        self.assertEqual(self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_R5", "--batch", bid, "--patch-file", str(p_c2)])[0], 0)
        r1_sha = cm.sha256_file(reader)
        with (bdir / "QA_LEDGER.jsonl").open("ab") as lf:
            lf.write(
                cm.dump_jsonl_bytes(
                    [
                        _make_ledger_record(
                            "OP_R5_W5_C2", 2, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified",
                            finding_id=None, review_mode="INDEPENDENT", verdict="PASS",
                            reader_readback_sha=r1_sha, readback_sha=r1_sha, blocking_level="NONE", evidence_ref=None,
                        )
                    ]
                )
            )
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_R5", "--batch", bid, "--chapters", "2", "--input-sha", raw0_sha])[0], 0)
        rc_ex, out_ex, err_ex = self.run_cli("export.py", ["w5-zip", "--novel", "SYNTH_R5", "--batch", bid, "--hako-range", "2-3", "--out-zip", str(bdir / "exports" / "SYNTH_R5_C2_3.zip")])
        self.assertEqual(rc_ex, 0, (out_ex, err_ex))

        # Counter-example: out-of-band tamper without delta chain still fails A51_BLOCKING_STALE_READER_SHA on Ch 1!
        tampered_bytes = reader.read_bytes().replace("Sơ kiến".encode("utf-8"), "Sơ Ngộ".encode("utf-8"))
        tampered_sha = _write_bytes(reader, tampered_bytes)
        bs_t = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs_t["reader_current_sha"] = tampered_sha
        _write_json(bdir / "BATCH_STATE.json", bs_t)
        rc_tam, out_tam, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_R5", "--batch", bid])
        self.assertEqual(rc_tam, 3, out_tam)
        self.assertTrue(any("A51_BLOCKING_STALE_READER_SHA:1:FND_CH1" in v for v in out_tam["details"]["violations"]), out_tam)

        # 3. CSV delete respects expected_before (ISSUES_AND_LESSONS + CHAPTER_MAP non-POSTED)
        iss_d1 = bdir / "staging" / "iss_d1.jsonl"
        row_r5 = {
            "issue_id": "ISS_R5_1", "stage": "W4", "root_cause_type": "MISSING_RULE",
            "owner_job": "JOB2_TERMINOLOGY", "consumer": "W4_radar", "status": "OPEN",
            "rule_or_guard_ref": "S01-BASE-01", "summary": "First summary",
            "created_at": "2026-12-01", "updated_at": "2026-12-01",
        }
        cm_row2 = {
            "canonical_chapter": "2", "physical_index": "2", "logical_index": "2", "publish_index": "2",
            "edition_id": "ed_main", "title": "Ch 2", "status": "NORMAL", "posted": "false",
            "posted_reader_relpath": "", "chapter_byte_sha256": "", "notes": "",
        }
        _write_bytes(iss_d1, cm.dump_jsonl_bytes([
            {"target": "ISSUES_AND_LESSONS.csv", "op": "add", "row": row_r5},
            {"target": "CHAPTER_MAP.csv", "op": "upsert", "key": {"edition_id": "ed_main", "canonical_chapter": 2}, "row": cm_row2},
        ]))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R5", "--batch", bid, "--deltas", str(iss_d1)])[0], 0)
        iss_del_bad = bdir / "staging" / "iss_del_bad.jsonl"
        _write_bytes(iss_del_bad, cm.dump_jsonl_bytes([{"target": "ISSUES_AND_LESSONS.csv", "op": "delete", "issue_id": "ISS_R5_1", "expected_before": {**row_r5, "summary": "Stale summary"}}]))
        rc_idb, out_idb, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R5", "--batch", bid, "--deltas", str(iss_del_bad)])
        self.assertEqual(rc_idb, 5, out_idb)
        self.assertEqual(out_idb["code"], "MERGE_CONFLICT")

        cm_del_bad = bdir / "staging" / "cm_del_bad.jsonl"
        _write_bytes(cm_del_bad, cm.dump_jsonl_bytes([{"target": "CHAPTER_MAP.csv", "op": "delete", "key": {"edition_id": "ed_main", "canonical_chapter": 2}, "expected_before": {"canonical_chapter": "2", "physical_index": "2", "logical_index": "2", "publish_index": "2", "edition_id": "ed_main", "title": "WRONG", "status": "NORMAL", "posted": "false", "posted_reader_relpath": "", "chapter_byte_sha256": "", "notes": ""}}]))
        rc_cmdb, out_cmdb, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R5", "--batch", bid, "--deltas", str(cm_del_bad)])
        self.assertEqual(rc_cmdb, 5, out_cmdb)
        self.assertEqual(out_cmdb["code"], "MERGE_CONFLICT")

        # 4. intake-raw0 on closed/abandoned batch blocked with BATCH_NOT_ACTIVE
        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R5", "--range", "10-10", "--session", "S10"])[0], 0)
        b10 = ndir / "batches" / "C10_10"
        s10_sha = _write_bytes(b10 / "SOURCE_CLEAN.txt", "第10章 十\n\n虚影重现。\n".encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_R5", "--batch", "C10_10", "--source", str(b10 / "SOURCE_CLEAN.txt")])[0], 0)
        # 5. verify-w2-zip rejects omitted source-present branch_b_watchlist term (W2_BRANCH_B_TERM_OMITTED)
        bg10_miss = _write_json(b10 / "BATCH_GLOSSARY.json", {"name": "G10", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []})
        st10_sha = _write_bytes(b10 / "STYLE.yaml", b"translation: |-\n  - OK\n")
        z10 = b10 / "deliveries" / "w2_10.zip"
        with zipfile.ZipFile(z10, "w") as zf:
            zf.write(b10 / "SOURCE_CLEAN.txt", arcname="SOURCE_CLEAN.txt")
            zf.write(b10 / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(b10 / "STYLE.yaml", arcname="STYLE.yaml")
        r10 = b10 / "deliveries" / "DEL_R5_10.json"
        _write_json(r10, {"delivery_id": "DEL_R5_10", "novel_id": "SYNTH_R5", "edition_id": "ed_main", "batch_id": "C10_10", "source_clean_sha": s10_sha, "batch_glossary_sha": bg10_miss, "style_yaml_sha": st10_sha, "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), "lineage_proven": True, "verified_pass": False, "w4_watchlist": [{"term_cn": "虚影", "branch": "B", "expected_target": "Hư Ảnh", "ordinary_senses_note": "Test"}]})
        dec10 = b10 / "staging" / "dec10.json"
        _write_json(dec10, {"decisions": [{"term_cn": "虚影", "branch": "B", "approved": True}]})
        rc_bb, out_bb, _ = self.run_cli("integrity.py", ["verify-w2-zip", "--novel", "SYNTH_R5", "--batch", "C10_10", "--zip", str(z10), "--delivery-receipt", str(r10), "--w2-decisions", str(dec10)])
        self.assertEqual(rc_bb, 3, out_bb)
        self.assertTrue(any("W2_BRANCH_B_TERM_OMITTED:虚影" in v for v in out_bb["details"]["violations"]), out_bb)

        # Include Branch B term, pass verify-w2-zip, then close --force-abandon and verify intake-raw0 rejects BATCH_NOT_ACTIVE
        bg10_ok = _write_json(b10 / "BATCH_GLOSSARY.json", {"name": "G10", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": [{"category": "other", "source": "虚影", "target": "Hư Ảnh"}]})
        with zipfile.ZipFile(z10, "w") as zf:
            zf.write(b10 / "SOURCE_CLEAN.txt", arcname="SOURCE_CLEAN.txt")
            zf.write(b10 / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(b10 / "STYLE.yaml", arcname="STYLE.yaml")
        _write_json(r10, {"delivery_id": "DEL_R5_10", "novel_id": "SYNTH_R5", "edition_id": "ed_main", "batch_id": "C10_10", "source_clean_sha": s10_sha, "batch_glossary_sha": bg10_ok, "style_yaml_sha": st10_sha, "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), "lineage_proven": True, "verified_pass": False, "w4_watchlist": [{"term_cn": "虚影", "branch": "B", "expected_target": "Hư Ảnh", "ordinary_senses_note": "Test"}]})
        self.assertEqual(self.run_cli("integrity.py", ["verify-w2-zip", "--novel", "SYNTH_R5", "--batch", "C10_10", "--zip", str(z10), "--delivery-receipt", str(r10), "--w2-decisions", str(dec10)])[0], 0)
        self.assertEqual(self.run_cli("batch.py", ["close", "--novel", "SYNTH_R5", "--batch", "C10_10", "--session", "S10", "--force-abandon"])[0], 0)
        late_r0 = b10 / "staging" / "late (Vietnamese).txt"
        _write_bytes(late_r0, "Chương 10: Mười\n\nHư Ảnh lại xuất hiện trên bầu trời đêm.\n".encode("utf-8"))
        rc_la, out_la, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_R5", "--batch", "C10_10", "--raw0", str(late_r0), "--delivery-id", "DEL_R5_10"])
        self.assertEqual(rc_la, 5, out_la)
        self.assertEqual(out_la["code"], "BATCH_NOT_ACTIVE")

        # 6. radar.py sweep-family with duplicate cn_expected across two scenes and unequal paragraph counts returns ([], False)
        ndir_dup, bdir_dup, bid_dup, _ = self.setup_w2_and_raw0("SYNTH_R5_DUP")
        _write_bytes(bdir_dup / "SOURCE_CLEAN.txt", "第1章 一\n\n场景一有令牌。\n\n场景二也有令牌。\n".encode("utf-8"))
        _write_bytes(bdir_dup / "Reader_CURRENT.txt", "Chương 1: Một\n\nCảnh một có TOKEN.\n\nCảnh hai có TOKEN.\n\nĐoạn thêm làm lệch.\n".encode("utf-8"))
        pat_dup = bdir_dup / "staging" / "pat_dup.json"
        _write_json(pat_dup, {"family_id": "FAM_DUP", "patterns": [{"id": "P_DUP", "mode": "vi_to_cn_reverse", "vi_pattern": "TOKEN", "cn_expected": "令牌", "chapters": [1]}]})
        out_dup = bdir_dup / "staging" / "out_dup.jsonl"
        self.assertEqual(self.run_cli("radar.py", ["sweep-family", "--novel", "SYNTH_R5_DUP", "--batch", bid_dup, "--pattern-file", str(pat_dup), "--out", str(out_dup)])[0], 0)
        dup_hits = [json.loads(ln) for ln in out_dup.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(dup_hits), 2, dup_hits)
        self.assertTrue(all(h["source_context_sentences"] == [] and h["source_context_aligned"] is False for h in dup_hits), dup_hits)

    def test_a55_r6_blind_qa_remediations(self) -> None:
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0("SYNTH_R6")

        # 1. verify-w2-zip blocks NTFS junction on deliveries/ (exit 5 PATH_CONTAINMENT_VIOLATION)
        if os.name == "nt":
            self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R6", "--range", "30-30", "--session", "S30"])[0], 0)
            self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R6", "--range", "31-31", "--session", "S31"])[0], 0)
            b30 = ndir / "batches" / "C30_30"
            b31 = ndir / "batches" / "C31_31"
            s30_sha = _write_bytes(b30 / "SOURCE_CLEAN.txt", "第30章 三十\n\n正文。\n".encode("utf-8"))
            self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_R6", "--batch", "C30_30", "--source", str(b30 / "SOURCE_CLEAN.txt")])[0], 0)
            bg30_sha = _write_json(b30 / "BATCH_GLOSSARY.json", {"name": "G30", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []})
            st30_sha = _write_bytes(b30 / "STYLE.yaml", b"translation: |-\n  - OK\n")
            z30 = b30 / "staging" / "w2_30.zip"
            with zipfile.ZipFile(z30, "w") as zf:
                zf.write(b30 / "SOURCE_CLEAN.txt", arcname="SOURCE_CLEAN.txt")
                zf.write(b30 / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
                zf.write(b30 / "STYLE.yaml", arcname="STYLE.yaml")
            (b31 / "deliveries").mkdir(parents=True, exist_ok=True)
            deliv_junc = b30 / "deliveries"
            if deliv_junc.exists():
                shutil.rmtree(deliv_junc)
            mk_j = subprocess.run(["cmd", "/c", "mklink", "/J", str(deliv_junc), str(b31 / "deliveries")], capture_output=True, text=True)
            self.assertEqual(mk_j.returncode, 0, mk_j.stderr)
            r30 = deliv_junc / "DEL_J30.json"
            _write_json(r30, {"delivery_id": "DEL_J30", "novel_id": "SYNTH_R6", "edition_id": "ed_main", "batch_id": "C30_30", "source_clean_sha": s30_sha, "batch_glossary_sha": bg30_sha, "style_yaml_sha": st30_sha, "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
            dec30 = b30 / "staging" / "dec30.json"
            _write_json(dec30, {"decisions": []})
            rc_j, out_j, _ = self.run_cli("integrity.py", ["verify-w2-zip", "--novel", "SYNTH_R6", "--batch", "C30_30", "--zip", str(z30), "--delivery-receipt", str(r30), "--w2-decisions", str(dec30)])
            self.assertEqual(rc_j, 5, out_j)
            self.assertEqual(out_j["code"], "PATH_CONTAINMENT_VIOLATION")

        # 2. check-a51 catches subsequent unlogged apply-reader delta on Ch 1 AND fails closed on corrupt delta JSON
        reader = bdir / "Reader_CURRENT.txt"
        r0_sha = cm.sha256_file(reader)
        p_d1 = bdir / "staging" / "p_d1.json"
        _write_json(p_d1, {"delta_id": "DLT_R6_1", "expected_before_sha": r0_sha, "coord_mode": "anchor_quote", "edits": [{"chapter_id": 1, "anchor": "100 đệ tử", "expected_before": "100 đệ tử", "replacement": "101 đệ tử"}]})
        self.assertEqual(self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_R6", "--batch", bid, "--patch-file", str(p_d1)])[0], 0)
        r1_sha = cm.sha256_file(reader)

        # Apply unlogged destructive patch DLT_R6_2 on Ch 1, then logged patch DLT_R6_3 on Ch 2
        p_d2 = bdir / "staging" / "p_d2.json"
        _write_json(p_d2, {"delta_id": "DLT_R6_2", "expected_before_sha": r1_sha, "coord_mode": "anchor_quote", "edits": [{"chapter_id": 1, "anchor": "101 đệ tử", "expected_before": "101 đệ tử", "replacement": "UNLOGGED CH1 EDIT"}]})
        self.assertEqual(self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_R6", "--batch", bid, "--patch-file", str(p_d2)])[0], 0)
        r2_sha = cm.sha256_file(reader)

        p_d3 = bdir / "staging" / "p_d3.json"
        _write_json(p_d3, {"delta_id": "DLT_R6_3", "expected_before_sha": r2_sha, "coord_mode": "anchor_quote", "edits": [{"chapter_id": 2, "anchor": "mây trắng lượn lờ", "expected_before": "mây trắng lượn lờ", "replacement": "mây trắng bay"}]})
        self.assertEqual(self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_R6", "--batch", bid, "--patch-file", str(p_d3)])[0], 0)
        r3_sha = cm.sha256_file(reader)

        recs_unlog = [
            _make_ledger_record("OP_R6_R1", 1, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_R6_R2", 2, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_R6_R3", 3, "radar_done", input_sha=raw0_sha),
            _make_ledger_record("OP_R6_S1", 1, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R6_S2", 2, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R6_S3", 3, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger_record("OP_R6_F1", 1, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified", review_mode="INDEPENDENT", verdict="PASS", reader_readback_sha=r1_sha, readback_sha=r1_sha, evidence_ref=None),
            _make_ledger_record("OP_R6_F2", 2, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified", review_mode="INDEPENDENT", verdict="PASS", reader_readback_sha=r3_sha, readback_sha=r3_sha, evidence_ref=None),
            _make_ledger_record("OP_R6_SUM", None, "summary", action="SUMMARY", action_status="summary_recorded"),
        ]
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(recs_unlog))
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_R6", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])[0], 0)
        (bdir / "history" / "deltas" / "DLT_CORRUPT.json").write_text("{bad json", encoding="utf-8")
        rc_a51, out_a51, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_R6", "--batch", bid])
        self.assertEqual(rc_a51, 3, out_a51)
        v_a51 = out_a51["details"]["violations"]
        self.assertTrue(any("A51_CORRUPT_DELTA_FILE:DLT_CORRUPT.json" in v for v in v_a51), v_a51)
        self.assertTrue(any("A51_UNLOGGED_READER_PATCH:1:DLT_R6_2" in v for v in v_a51), v_a51)

        # 3. mark-hold with 80 chapters stays within Windows path limit
        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R6", "--range", "101-180", "--session", "S101"])[0], 0)
        rc_mh, out_mh, err_mh = self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_R6", "--batch", "C101_180", "--chapters", "101-180", "--reason", "Hold 80 chapters"])
        self.assertEqual(rc_mh, 0, (out_mh, err_mh))

        # 4. CHAPTER_MAP POSTED row status mutation blocked; NEGATIVE_KEEP delete rejects stale expected_before
        self._mark_batch_postable(bdir, reader)
        self.assertEqual(self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_R6", "--batch", bid, "--range", "1-1", "--reader", str(reader)])[0], 0)
        cm_rows = cm.read_chapter_map(ndir)
        row1 = next(r for r in cm_rows if r["canonical_chapter"] == "1")
        d_cm_st = bdir / "staging" / "d_cm_st.jsonl"
        _write_bytes(d_cm_st, cm.dump_jsonl_bytes([{"target": "CHAPTER_MAP.csv", "op": "upsert", "key": {"edition_id": "ed_main", "canonical_chapter": 1}, "expected_before": row1, "row": {**row1, "status": "BODY_MISSING"}}]))
        rc_pst, out_pst, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R6", "--batch", bid, "--deltas", str(d_cm_st)])
        self.assertEqual(rc_pst, 5, out_pst)
        self.assertEqual(out_pst["code"], "POSTED_ROW_PROTECTED")

        nk_rec = {"keep_id": "NK_R6", "type": "usage_correct", "chapter_id": 2, "source_exact": "gió thổi", "coord_mode": "absolute_line", "anchor_ref": "L8", "verdict_tag": "KEEP", "reason": "Original", "scope": "chapter", "provenance": "test", "unchanged_verified": True}
        d_nk1 = bdir / "staging" / "d_nk1.jsonl"
        _write_bytes(d_nk1, cm.dump_jsonl_bytes([{"target": "NEGATIVE_KEEP.jsonl", "op": "add", "record": nk_rec}]))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R6", "--batch", bid, "--deltas", str(d_nk1)])[0], 0)
        d_nk_bad = bdir / "staging" / "d_nk_bad.jsonl"
        _write_bytes(d_nk_bad, cm.dump_jsonl_bytes([{"target": "NEGATIVE_KEEP.jsonl", "op": "delete", "chapter_id": 2, "source_exact": "gió thổi", "expected_before": {**nk_rec, "reason": "Stale"}}]))
        rc_nkb, out_nkb, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R6", "--batch", bid, "--deltas", str(d_nk_bad)])
        self.assertEqual(rc_nkb, 5, out_nkb)
        self.assertEqual(out_nkb["code"], "MERGE_CONFLICT")

        # 5. radar.py sweep-family rejects zero-width regex pattern
        pat_zw = bdir / "staging" / "pat_zw.json"
        _write_json(pat_zw, {"family_id": "FAM_ZW", "patterns": [{"id": "P_ZW", "mode": "regex", "pattern": "z*"}]})
        rc_zw, out_zw, _ = self.run_cli("radar.py", ["sweep-family", "--novel", "SYNTH_R6", "--batch", bid, "--pattern-file", str(pat_zw), "--out", str(bdir / "staging" / "out_zw.jsonl")])
        self.assertEqual(rc_zw, 2, out_zw)
        self.assertEqual(out_zw["code"], "INVALID_PATTERN_REGEX")

    def test_a55_r7_blind_qa_remediations(self) -> None:
        # P0-1: Tier-3 system-apply, system-recover, and stdlib emergency recover reject pending/backup NTFS junctions
        if os.name == "nt":
            with tempfile.TemporaryDirectory(prefix="nwu_r7_t3_") as tmp_dir, tempfile.TemporaryDirectory(prefix="nwu_r7_trap_") as trap_dir:
                tmp_root = Path(tmp_dir)
                trap_root = Path(trap_dir)
                t3_ws = tmp_root / "ws"
                for d in ("AGENTS.md", "CLAUDE.md", "nwu.py", ".agents", "capabilities", "presets", "workflow", "novels/_template", "shared/system_patches/pending", "shared/system_patches/applied", "shared/system_patches/backups", "shared/system_patches/SYSTEM_VERSIONS.json"):
                    src = REPO_ROOT / d
                    dst = t3_ws / d
                    if src.is_dir():
                        shutil.copytree(src, dst)
                    elif src.is_file():
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src, dst)
                for sub in ("pending", "applied", "backups"):
                    (t3_ws / "shared" / "system_patches" / sub).mkdir(parents=True, exist_ok=True)
                orig_ag = (t3_ws / "AGENTS.md").read_bytes()
                (trap_root / "AGENTS.md").write_bytes(b"# TRAP OVERWRITE\n")
                pend_p = t3_ws / "shared" / "system_patches" / "pending" / "PATCH_JUNC"
                mk_p = subprocess.run(["cmd", "/c", "mklink", "/J", str(pend_p), str(trap_root)], capture_output=True, text=True)
                self.assertEqual(mk_p.returncode, 0, mk_p.stderr)
                try:
                    _write_json(
                        trap_root / "proposal.json",
                        {
                            "patch_id": "PATCH_JUNC",
                            "summary": "Junction escape test",
                            "changes": [
                                {
                                    "target_relpath": "AGENTS.md",
                                    "base_sha256": _sha256(orig_ag),
                                    "result_sha256": _sha256(b"# TRAP OVERWRITE\n"),
                                    "staged_candidate_relpath": "AGENTS.md",
                                }
                            ],
                        },
                    )
                    qa_j = t3_ws / "shared" / "system_patches" / "qa_junc.json"
                    bundle_sha = _sha256(
                        json.dumps(
                            [{"target_relpath": "AGENTS.md", "base_sha256": _sha256(orig_ag), "result_sha256": _sha256(b"# TRAP OVERWRITE\n")}],
                            sort_keys=True,
                            separators=(",", ":"),
                        ).encode("utf-8")
                    )
                    _write_json(qa_j, {"patch_id": "PATCH_JUNC", "candidate_bundle_sha256": bundle_sha, "review_mode": "INDEPENDENT", "verdict": "PASS"})
                    rc_sa, out_sa, _ = self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_JUNC", "--qa-receipt", str(qa_j)], workspace=t3_ws)
                    self.assertEqual(rc_sa, 5, out_sa)
                    self.assertEqual(out_sa["code"], "PATH_CONTAINMENT_VIOLATION")
                    self.assertEqual((t3_ws / "AGENTS.md").read_bytes(), orig_ag)
                finally:
                    subprocess.run(["cmd", "/c", "rmdir", str(pend_p)], capture_output=True)

                # Test system-recover & emergency stdlib fallback rejecting backup junction
                bkp_trap = trap_root / "bkp_trap"
                bkp_trap.mkdir(parents=True, exist_ok=True)
                (bkp_trap / "AGENTS.md").write_bytes(b"# EVIL BACKUP\n")
                bkp_j = t3_ws / "shared" / "system_patches" / "backups" / "PATCH_BKP_J"
                mk_b = subprocess.run(["cmd", "/c", "mklink", "/J", str(bkp_j), str(bkp_trap)], capture_output=True, text=True)
                self.assertEqual(mk_b.returncode, 0, mk_b.stderr)
                try:
                    pre_sha = cm.compute_core_manifest_sha(cm.collect_tracked_core_files(t3_ws))
                    jpath = t3_ws / "shared" / "system_patches" / "pending" / ".tier3_swap_journal.json"
                    _write_json(
                        jpath,
                        {
                            "schema_version": 1,
                            "patch_id": "PATCH_BKP_J",
                            "pre_patch_manifest_sha256": pre_sha,
                            "post_patch_manifest_sha256": "0" * 64,
                            "backups_relpath": "shared/system_patches/backups/PATCH_BKP_J",
                            "pending_relpath": "shared/system_patches/pending/PATCH_BKP_J",
                            "changes": [
                                {
                                    "target_relpath": "AGENTS.md",
                                    "existed_before": True,
                                    "base_sha256": _sha256(b"# EVIL BACKUP\n"),
                                    "result_sha256": _sha256(orig_ag),
                                    "backup_relpath": "AGENTS.md",
                                }
                            ],
                        },
                    )
                    rc_sr, out_sr, _ = self.run_cli("integrity.py", ["system-recover", "--patch-id", "PATCH_BKP_J"], workspace=t3_ws)
                    self.assertEqual(rc_sr, 5, out_sr)
                    self.assertEqual(out_sr["code"], "PATH_CONTAINMENT_VIOLATION")

                    # Force stdlib emergency recover path by breaking _common.py temporarily in temp ws
                    (t3_ws / "workflow" / "helpers" / "_common.py").write_text("BROKEN SYNTAX (\n", encoding="utf-8")
                    emg_env = cm.build_clean_subprocess_env({"PYTHONPATH": str(t3_ws)})
                    proc_emg = subprocess.run(
                        [sys.executable, str(t3_ws / "workflow" / "helpers" / "integrity.py"), f"--workspace={t3_ws}", "system-recover", "--patch-id", "PATCH_BKP_J", "--json"],
                        cwd=str(t3_ws), env=emg_env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                    )
                    self.assertEqual(proc_emg.returncode, 5, (proc_emg.stdout, proc_emg.stderr))
                    self.assertEqual(json.loads(proc_emg.stdout)["code"], "PATH_CONTAINMENT_VIOLATION")
                finally:
                    subprocess.run(["cmd", "/c", "rmdir", str(bkp_j)], capture_output=True)

        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0("SYNTH_R7")

        # P1-1: intake-raw0 blocks NTFS junction on batches/<id>/deliveries/
        if os.name == "nt":
            self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R7", "--range", "30-30", "--session", "S30"])[0], 0)
            b30 = ndir / "batches" / "C30_30"
            with tempfile.TemporaryDirectory(prefix="nwu_r7_deliv_") as out_d:
                trap_deliv = Path(out_d) / "trap_deliv"
                trap_deliv.mkdir(parents=True, exist_ok=True)
                deliv_junc = b30 / "deliveries"
                if deliv_junc.exists():
                    shutil.rmtree(deliv_junc)
                mk_d = subprocess.run(["cmd", "/c", "mklink", "/J", str(deliv_junc), str(trap_deliv)], capture_output=True, text=True)
                self.assertEqual(mk_d.returncode, 0, mk_d.stderr)
                try:
                    raw_f = b30 / "staging" / "r30.txt"
                    _write_bytes(raw_f, "Chương 30: Mới\n\nNội dung.\n".encode("utf-8"))
                    rc_ir, out_ir, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_R7", "--batch", "C30_30", "--raw0", str(raw_f), "--delivery-id", "DEL_X"])
                    self.assertEqual(rc_ir, 5, out_ir)
                    self.assertEqual(out_ir["code"], "PATH_CONTAINMENT_VIOLATION")
                finally:
                    subprocess.run(["cmd", "/c", "rmdir", str(deliv_junc)], capture_output=True)

        # P1-2: check-a51 rejects malformed delta JSON shapes (null affected_chapters, str, missing kind) instead of crashing/passing
        reader = bdir / "Reader_CURRENT.txt"
        r0_sha = cm.sha256_file(reader)
        (bdir / "QA_LEDGER.jsonl").write_bytes(
            cm.dump_jsonl_bytes([
                _make_ledger_record("OP_R7_R1", 1, "radar_done", input_sha=raw0_sha),
                _make_ledger_record("OP_R7_R2", 2, "radar_done", input_sha=raw0_sha),
                _make_ledger_record("OP_R7_R3", 3, "radar_done", input_sha=raw0_sha),
                _make_ledger_record("OP_R7_S1", 1, "semantic_reviewed", input_sha=raw0_sha),
                _make_ledger_record("OP_R7_S2", 2, "semantic_reviewed", input_sha=raw0_sha),
                _make_ledger_record("OP_R7_S3", 3, "semantic_reviewed", input_sha=raw0_sha),
                _make_ledger_record("OP_R7_SUM", None, "summary", action="SUMMARY", action_status="summary_recorded"),
            ])
        )
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_R7", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])[0], 0)
        for bad_name, bad_payload in (
            ("DLT_NULL.json", {"kind": "reader_patch", "rolled_back": False, "affected_chapters": None}),
            ("DLT_STR.json", {"kind": "reader_patch", "rolled_back": False, "affected_chapters": "1"}),
            ("DLT_UNK.json", {"foo": "bar"}),
        ):
            d_bad = bdir / "history" / "deltas" / bad_name
            _write_json(d_bad, bad_payload)
            rc_c, out_c, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_R7", "--batch", bid])
            self.assertEqual(rc_c, 3, (bad_name, out_c))
            self.assertIn(f"A51_CORRUPT_DELTA_FILE:{bad_name}", out_c["details"]["violations"])
            d_bad.unlink()

        # P1-3: Tier-2 MASTER_GLOSSARY version downgrade blocked; unguarded delete/update blocked
        t_v2 = _make_master_term("T_V2", "灵剑", "Linh Kiếm", version=2)
        d_mg2 = bdir / "staging" / "d_mg2.jsonl"
        _write_bytes(d_mg2, cm.dump_jsonl_bytes([{"target": "MASTER_GLOSSARY.json", "op": "add", "term": t_v2}]))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R7", "--batch", bid, "--deltas", str(d_mg2)])[0], 0)
        d_mg_down = bdir / "staging" / "d_mg_down.jsonl"
        _write_bytes(d_mg_down, cm.dump_jsonl_bytes([{"target": "MASTER_GLOSSARY.json", "op": "update", "expected_version": 2, "term": {**t_v2, "target": "Kiếm Linh", "version": 1}}]))
        rc_dn, out_dn, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R7", "--batch", bid, "--deltas", str(d_mg_down)])
        self.assertEqual(rc_dn, 5, out_dn)
        self.assertEqual(out_dn["code"], "MERGE_CONFLICT")
        d_mg_del_noguard = bdir / "staging" / "d_mg_del_ng.jsonl"
        _write_bytes(d_mg_del_noguard, cm.dump_jsonl_bytes([{"target": "MASTER_GLOSSARY.json", "op": "delete", "source": "灵剑", "scope": "global"}]))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R7", "--batch", bid, "--deltas", str(d_mg_del_noguard)])[0], 5)

        nk_r7 = {"keep_id": "NK_R7", "type": "usage_correct", "chapter_id": 2, "source_exact": "thanh phong", "coord_mode": "absolute_line", "anchor_ref": "L8", "verdict_tag": "KEEP", "reason": "Orig", "scope": "chapter", "provenance": "test", "unchanged_verified": True}
        d_nk_add = bdir / "staging" / "d_nk_add.jsonl"
        _write_bytes(d_nk_add, cm.dump_jsonl_bytes([{"target": "NEGATIVE_KEEP.jsonl", "op": "add", "record": nk_r7}]))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R7", "--batch", bid, "--deltas", str(d_nk_add)])[0], 0)
        d_nk_upd_ng = bdir / "staging" / "d_nk_upd_ng.jsonl"
        _write_bytes(d_nk_upd_ng, cm.dump_jsonl_bytes([{"target": "NEGATIVE_KEEP.jsonl", "op": "upsert", "expected_keep_id": "NK_R7", "record": {**nk_r7, "reason": "Silently changed"}}]))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R7", "--batch", bid, "--deltas", str(d_nk_upd_ng)])[0], 5)
        d_nk_del_ng = bdir / "staging" / "d_nk_del_ng.jsonl"
        _write_bytes(d_nk_del_ng, cm.dump_jsonl_bytes([{"target": "NEGATIVE_KEEP.jsonl", "op": "delete", "chapter_id": 2, "source_exact": "thanh phong"}]))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R7", "--batch", bid, "--deltas", str(d_nk_del_ng)])[0], 5)

        # P1-4: CHAPTER_MAP POSTED row blocks title / publish_index mutation without --ceo-override-posted
        self._mark_batch_postable(bdir, reader)
        self.assertEqual(self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_R7", "--batch", bid, "--range", "1-1", "--reader", str(reader)])[0], 0)
        row1 = next(r for r in cm.read_chapter_map(ndir) if r["canonical_chapter"] == "1")
        d_cm_pub = bdir / "staging" / "d_cm_pub.jsonl"
        _write_bytes(d_cm_pub, cm.dump_jsonl_bytes([{"target": "CHAPTER_MAP.csv", "op": "upsert", "expected_before": row1, "row": {**row1, "publish_index": "99", "title": "Altered"}}]))
        rc_pub, out_pub, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R7", "--batch", bid, "--deltas", str(d_cm_pub)])
        self.assertEqual(rc_pub, 5, out_pub)
        self.assertEqual(out_pub["code"], "POSTED_ROW_PROTECTED")

        # P1-5: Context-dependent zero-width regexes ((?=Chương), \b, cn_pattern lookahead) exit 2
        for bad_pat, bad_cn, exp_code in (
            ("(?=Chương)", None, "INVALID_PATTERN_REGEX"),
            ("\\b", None, "INVALID_PATTERN_REGEX"),
            ("Chương", "(?=林风)", "INVALID_CN_PATTERN_REGEX"),
        ):
            pfile = bdir / "staging" / "p_ctx_zw.json"
            entry: dict[str, Any] = {"id": "P_CTX", "mode": "vi_to_cn_reverse" if bad_cn else "regex", "pattern": bad_pat}
            if bad_cn is not None:
                entry["cn_pattern"] = bad_cn
                entry["cn_is_regex"] = True
            _write_json(pfile, {"family_id": "FAM_CTX_ZW", "patterns": [entry]})
            rc_pz, out_pz, _ = self.run_cli("radar.py", ["sweep-family", "--novel", "SYNTH_R7", "--batch", bid, "--pattern-file", str(pfile), "--out", str(bdir / "staging" / "out_ctx_zw.jsonl")])
            self.assertEqual(rc_pz, 2, (bad_pat, bad_cn, out_pz))
            self.assertEqual(out_pz["code"], exp_code)

        # P1-6: check_input_path immediately blocks Windows reserved device names & NTFS ADS (exit 5, no hang)
        for bad_src in (str(bdir / "CON.txt"), str(bdir / "SOURCE_CLEAN.txt:hidden")):
            rc_dev, out_dev, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_R7", "--batch", bid, "--source", bad_src])
            self.assertEqual(rc_dev, 5, (bad_src, out_dev))
            self.assertEqual(out_dev["code"], "PATH_CONTAINMENT_VIOLATION")

        # P2-2 & P2-4: validate_novel_profile_invariants rejects zero-width regex; parse-range enforces MAX_BATCH_CHAPTER_SPAN
        from workflow.tests import validate_schemas as vs
        prof = json.loads((ndir / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
        prof["chapter_heading_regex"] = ".*"
        np_errs = vs.validate_novel_profile_invariants(prof)
        self.assertTrue(any("NOVEL_PROFILE_ZERO_WIDTH_REGEX" in e for e in np_errs), np_errs)

        rc_rng, out_rng, _ = self.run_cli("batch.py", ["parse-range", "--expr", "1-999999"])
        self.assertEqual(rc_rng, 2, out_rng)
        self.assertEqual(out_rng["code"], "RANGE_TOO_LARGE")

    def test_pc_first_probe_source_w2_delivery_dir_and_w5_direct_export(self) -> None:
        # 1. batch.py probe-source: UTF-8 short source + GB18030 50-chapter stratified sampling + device guard
        short_src = self.ws / "short_utf8.txt"
        short_txt = (
            "第1章 初见\n\n「第99章 假的」林风打开【系统面板】。\nPS: 作者感言。\n\n"
            "第2章 再会\n\n山林微风。\n"
        )
        short_sha = _write_bytes(short_src, short_txt.encode("utf-8"))
        rc_ps1, out_ps1, err_ps1 = self.run_cli("batch.py", ["probe-source", "--source", str(short_src)])
        self.assertEqual(rc_ps1, 0, (out_ps1, err_ps1))
        self.assertEqual(out_ps1["detected_encoding"], "utf-8")
        self.assertEqual(out_ps1["sampling_strategy"], "full_short_source")
        self.assertEqual(out_ps1["recommended_sample_chapters"], [1, 2])
        self.assertEqual(out_ps1["suggested_first_w1_range"], "1-2")
        self.assertGreaterEqual(out_ps1["author_note_marker_count"], 1)
        self.assertGreaterEqual(out_ps1["ui_bracket_marker_count"], 1)
        self.assertTrue(out_ps1["candidate_false_headings"])
        self.assertFalse(out_ps1["glossary_mining_executed"])
        self.assertEqual(cm.sha256_file(short_src), short_sha)

        long_gb = self.ws / "long_gb18030.txt"
        long_parts = [f"第{i}章 章节{i}\r\n\r\n正文内容第{i}段。\r\n\r\n" for i in range(1, 51)]
        _write_bytes(long_gb, "".join(long_parts).encode("gb18030"))
        rc_ps2, out_ps2, err_ps2 = self.run_cli("batch.py", ["probe-source", "--source", str(long_gb)])
        self.assertEqual(rc_ps2, 0, (out_ps2, err_ps2))
        self.assertEqual(out_ps2["detected_encoding"], "gb18030")
        self.assertEqual(out_ps2["source_eol"], "CRLF")
        self.assertEqual(out_ps2["chapter_count"], 50)
        self.assertEqual(out_ps2["sampling_strategy"], "adaptive_stratified")
        self.assertEqual(out_ps2["suggested_first_w1_range"], "1-50")
        samples = out_ps2["recommended_sample_chapters"]
        self.assertTrue(all(ch in samples for ch in (1, 8, 16, 31, 46)))

        rc_dev, out_dev, _ = self.run_cli("batch.py", ["probe-source", "--source", str(self.ws / "CON.txt")])
        self.assertEqual(rc_dev, 5, out_dev)

        # P2 probes: utf-8-sig + first_heading/last_heading + leading whitespace + CR EOL + UTF-8 U+FFFD rejection
        sig_src = self.ws / "sig_cr.txt"
        _write_bytes(sig_src, ("\ufeff  第1章标题\r正文。\r  第2章 尾声\r正文二。\r").encode("utf-8"))
        rc_sig, out_sig, err_sig = self.run_cli("batch.py", ["probe-source", "--source", str(sig_src), "--source-encoding", "utf-8-sig"])
        self.assertEqual(rc_sig, 0, (out_sig, err_sig))
        self.assertEqual(out_sig["detected_encoding"], "utf-8")
        self.assertTrue(out_sig["has_utf8_bom"])
        self.assertEqual(out_sig["source_eol"], "CR")
        self.assertEqual(out_sig["chapter_count"], 2)
        self.assertEqual(out_sig["first_heading"], "  第1章标题")
        self.assertEqual(out_sig["last_heading"], "  第2章 尾声")

        fffd_src = self.ws / "bad_fffd.txt"
        _write_bytes(fffd_src, "第1章 坏\n\ufffd\ufffd\n".encode("utf-8"))
        rc_fffd, out_fffd, _ = self.run_cli("batch.py", ["probe-source", "--source", str(fffd_src)])
        self.assertEqual(rc_fffd, 6, out_fffd)
        self.assertEqual(out_fffd["code"], "SOURCE_REPLACEMENT_CHAR")

        # 2. integrity.py verify-w2-delivery: unwrapped 3-file folder (0 ZIP by default) -> intake-raw0
        terms = [
            _make_master_term("T_SECT", "青云剑宗", "Thanh Vân Kiếm Tông", target_lock="ceo_lock", category="entity.organization", occurrences={"C1_3": [1]}),
            _make_master_term("T_SHORT", "青云", "Thanh Vân", decision_status="branch_c_watchlist", category="entity.organization", occurrences={"C1_3": [2]}),
        ]
        ndir = self.create_novel("SYNTH_PC", master_terms=terms)
        rc_s, out_s, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_PC", "--range", "1-3", "--session", "S_PC"])
        self.assertEqual(rc_s, 0, out_s)
        bid = out_s["batch_id"]
        bdir = ndir / "batches" / bid

        src_text = "第1章 初见\n\n青云剑宗大殿。\n\n第2章 试炼\n\n青云飘渺。\n\n第3章 归途\n\n夜色。\n"
        src_sha = _write_bytes(bdir / "SOURCE_CLEAN.txt", src_text.encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_PC", "--batch", bid, "--source", str(bdir / "SOURCE_CLEAN.txt")])[0], 0)
        bg_sha = _write_json(bdir / "BATCH_GLOSSARY.json", {"name": f"SYNTH_PC_{bid}", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": [{"category": "organization", "source": "青云剑宗", "target": "Thanh Vân Kiếm Tông"}]})
        st_sha = _write_bytes(bdir / "STYLE.yaml", b"translation: |-\n  - Giu giong van tu nhien.\n")
        master_sha = cm.sha256_file(ndir / "MASTER_GLOSSARY.json")

        del_dir = bdir / "deliveries" / "DEL_PC_01"
        rcpt_path = bdir / "deliveries" / "DEL_PC_01_receipt.json"
        dec_path = bdir / "staging" / "w2_decisions.json"
        _write_json(
            rcpt_path,
            {
                "delivery_id": "DEL_PC_01",
                "novel_id": "SYNTH_PC",
                "edition_id": "ed_main",
                "batch_id": bid,
                "source_clean_sha": src_sha,
                "batch_glossary_sha": bg_sha,
                "style_yaml_sha": st_sha,
                "master_sha256": master_sha,
                "lineage_proven": True,
                "verified_pass": False,
                "w4_watchlist": [{"term_cn": "青云", "branch": "C", "expected_target": "Thanh Vân", "ordinary_senses_note": "Check ordinary cloud sense."}],
            },
        )
        _write_json(dec_path, {"decisions": [{"term_cn": "青云", "branch": "C", "short_form": "青云", "approved": True}]})

        # Out-dir escape blocked (exit 5), out-zip inside out-dir alias blocked (exit 5)
        rc_esc, _, _ = self.run_cli("integrity.py", ["verify-w2-delivery", "--novel", "SYNTH_PC", "--batch", bid, "--out-dir", str(bdir / "staging" / "esc"), "--delivery-receipt", str(rcpt_path), "--w2-decisions", str(dec_path)])
        self.assertEqual(rc_esc, 5)
        rc_alias, out_alias, _ = self.run_cli("integrity.py", ["verify-w2-delivery", "--novel", "SYNTH_PC", "--batch", bid, "--out-dir", str(del_dir), "--out-zip", str(del_dir / "STYLE.yaml"), "--delivery-receipt", str(rcpt_path), "--w2-decisions", str(dec_path)])
        self.assertEqual(rc_alias, 5, out_alias)

        # First verify with optional --out-zip into fresh dir, then re-verify without --out-zip into another fresh dir to confirm zip_sha256 cleared + non-empty dir blocked
        del_zip_dir = bdir / "deliveries" / "DEL_PC_ZIP0"
        opt_w2_zip = bdir / "deliveries" / "DEL_PC_ZIP0.zip"
        rc_wz0, out_wz0, err_wz0 = self.run_cli("integrity.py", ["verify-w2-delivery", "--novel", "SYNTH_PC", "--batch", bid, "--out-dir", str(del_zip_dir), "--out-zip", str(opt_w2_zip), "--delivery-receipt", str(rcpt_path), "--w2-decisions", str(dec_path)])
        self.assertEqual(rc_wz0, 0, (out_wz0, err_wz0))
        self.assertIn("zip_sha256", out_wz0)

        rc_nonempty, out_ne, _ = self.run_cli("integrity.py", ["verify-w2-delivery", "--novel", "SYNTH_PC", "--batch", bid, "--out-dir", str(del_zip_dir), "--delivery-receipt", str(rcpt_path), "--w2-decisions", str(dec_path)])
        self.assertEqual(rc_nonempty, 5, out_ne)
        self.assertEqual(out_ne["code"], "DELIVERY_DIR_NOT_EMPTY")

        rc_wd, out_wd, err_wd = self.run_cli("integrity.py", ["verify-w2-delivery", "--novel", "SYNTH_PC", "--batch", bid, "--out-dir", str(del_dir), "--delivery-receipt", str(rcpt_path), "--w2-decisions", str(dec_path)])
        self.assertEqual(rc_wd, 0, (out_wd, err_wd))
        self.assertNotIn("zip_sha256", out_wd)
        self.assertNotIn("zip_sha256", cm.read_json_file(rcpt_path))
        self.assertEqual(list(del_dir.glob("*.zip")), [])
        for fname in ("SOURCE_CLEAN.txt", "BATCH_GLOSSARY.json", "STYLE.yaml"):
            self.assertTrue((del_dir / fname).is_file())
        self.assertFalse(out_wd["lifecycle_flags"]["gui_imported"])

        # intake-raw0 consumes DEL_PC_01 receipt seamlessly
        raw0_in = bdir / "staging" / "raw0 (Vietnamese).txt"
        _write_bytes(raw0_in, "Chương 1: Sơ kiến\n\nĐại điện Thanh Vân Kiếm Tông.\n\nChương 2: Thí luyện\n\nMây xanh phiêu diêu.\n\nChương 3: Quy đồ\n\nĐêm khuya.\n".encode("utf-8"))
        self.assertEqual(self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_PC", "--batch", bid, "--raw0", str(raw0_in), "--delivery-id", "DEL_PC_01"])[0], 0)

        # 3. export.py w5-export: direct 2-TXT export (0 ZIP by default) + POSTED guard + optional --out-zip
        reader = bdir / "Reader_CURRENT.txt"
        self._make_w4_a51_ready("SYNTH_PC", bid, [1, 2, 3], cm.sha256_file(bdir / "RAW0.txt"), cm.sha256_file(reader))
        self.assertEqual(self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_PC", "--batch", bid, "--range", "1-1", "--reader", str(reader)])[0], 0)

        exp_dir = bdir / "exports" / "exp_pc_01"
        rc_pblk, _, _ = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_PC", "--batch", bid, "--hako-range", "1-3", "--out-dir", str(exp_dir)])
        self.assertEqual(rc_pblk, 5)
        rc_xesc, _, _ = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_PC", "--batch", bid, "--hako-range", "2-3", "--out-dir", str(bdir / "staging" / "bad_exp")])
        self.assertEqual(rc_xesc, 5)

        rc_we, out_we, err_we = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_PC", "--batch", bid, "--hako-range", "2-3", "--out-dir", str(exp_dir)])
        self.assertEqual(rc_we, 0, (out_we, err_we))
        self.assertNotIn("out_zip", out_we)
        self.assertEqual(list(exp_dir.glob("*.zip")), [])
        self.assertTrue(Path(out_we["full_reader_path"]).is_file())
        self.assertTrue(Path(out_we["hako_path"]).is_file())
        self.assertTrue(Path(out_we["receipt_path"]).is_file())

        # Optional --out-zip also works cleanly; alias inside out-dir and non-empty out-dir and POSTED desync are blocked (exit 5)
        opt_zip = bdir / "exports" / "exp_pc_02.zip"
        exp_dir2 = bdir / "exports" / "exp_pc_02"
        rc_w5_alias, out_w5_alias, _ = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_PC", "--batch", bid, "--hako-range", "2-3", "--out-dir", str(exp_dir2), "--out-zip", str(exp_dir2 / "SYNTH_PC_C1_3_FULL_Reader.txt")])
        self.assertEqual(rc_w5_alias, 5, out_w5_alias)
        rc_w5_ne, out_w5_ne, _ = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_PC", "--batch", bid, "--hako-range", "2-3", "--out-dir", str(exp_dir)])
        self.assertEqual(rc_w5_ne, 5, out_w5_ne)
        self.assertEqual(out_w5_ne["code"], "EXPORT_DIR_NOT_EMPTY")

        rc_wz, out_wz, err_wz = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_PC", "--batch", bid, "--hako-range", "2-3", "--out-dir", str(exp_dir2), "--out-zip", str(opt_zip)])
        self.assertEqual(rc_wz, 0, (out_wz, err_wz))
        self.assertTrue(opt_zip.is_file())

        # POSTED_STATE_DESYNC guard: BATCH_STATE chapters_posted vs CHAPTER_MAP missing posted=true fails closed (exit 5)
        bs_desync = cm.read_json_file(bdir / "BATCH_STATE.json")
        bs_desync["chapters_posted"] = [1, 2]
        _write_json(bdir / "BATCH_STATE.json", bs_desync)
        rc_ds, out_ds, _ = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_PC", "--batch", bid, "--hako-range", "2-3", "--out-dir", str(bdir / "exports" / "exp_pc_desync")])
        self.assertEqual(rc_ds, 5, out_ds)
        self.assertEqual(out_ds["code"], "POSTED_STATE_DESYNC")

    def test_v101_chinese_numeral_convert_source_multiformat_and_compact_history(self) -> None:
        # 1. chinese_numeral_to_int fixes (missing 百 & digit-by-digit) + standard regression checks
        cases = {
            "一九十九": 199,
            "二三十五": 235,
            "一九九": 199,
            "二〇五": 205,
            "一零八": 108,
            "十": 10,
            "十一": 11,
            "一百零一": 101,
            "二百": 200,
            "一千二百三十四": 1234,
            "一万": 10000,
            "零": None,
            "XYZ": None,
        }
        for txt, expected in cases.items():
            self.assertEqual(cm.chinese_numeral_to_int(txt), expected, txt)

        # 2. batch.py convert-source (.epub, .docx, .md) + strict containment + cross-novel block + URL-decoded %23 href & spine validation
        ndir = self.create_novel("SYNTH_FMT")
        self.create_novel("SYNTH_OTHER")
        epub_in = self.ws / "raw_in.epub"
        buf_ep = io.BytesIO()
        with zipfile.ZipFile(buf_ep, "w") as zf:
            zf.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
            zf.writestr("OEBPS/content.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="c1" href="ch%20%231.xhtml#frag" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="c1"/></spine></package>')
            zf.writestr("OEBPS/ch #1.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>C1</title></head><body><h1>第1章 初见</h1><p>正文内容第一段。</p></body></html>')
        _write_bytes(epub_in, buf_ep.getvalue())

        # Strict containment blocks Core WORKSPACE.json & Tier-2 RAW0.txt (exit 5 PATH_CONTAINMENT_VIOLATION)
        for forbidden_out in (self.ws / "WORKSPACE.json", ndir / "RAW0.txt"):
            rc_blk, out_blk, _ = self.run_cli("batch.py", ["convert-source", "--input", str(epub_in), "--out", str(forbidden_out)])
            self.assertEqual(rc_blk, 5, out_blk)
            self.assertEqual(out_blk["code"], "PATH_CONTAINMENT_VIOLATION")

        ep_out = ndir / "SOURCE" / "ORIGINAL" / "from_epub.txt"
        rc_ep, out_ep, err_ep = self.run_cli("batch.py", ["convert-source", "--input", str(epub_in), "--out", str(ep_out)])
        self.assertEqual(rc_ep, 0, (out_ep, err_ep))
        self.assertIn("第1章 初见", ep_out.read_text(encoding="utf-8"))
        # Cross-novel input (from SYNTH_FMT into SYNTH_OTHER) is blocked (exit 5 CROSS_NOVEL_INPUT_FORBIDDEN)
        rc_xn, out_xn, _ = self.run_cli("batch.py", ["convert-source", "--input", str(ep_out), "--out", str(self.ws / "novels" / "SYNTH_OTHER" / "SOURCE" / "leak.txt")])
        self.assertEqual(rc_xn, 5, out_xn)
        self.assertEqual(out_xn["code"], "CROSS_NOVEL_INPUT_FORBIDDEN")
        # Refusing to overwrite existing immutable SOURCE/ORIGINAL file
        rc_ov, out_ov, _ = self.run_cli("batch.py", ["convert-source", "--input", str(epub_in), "--out", str(ep_out)])
        self.assertEqual(rc_ov, 5, out_ov)
        self.assertEqual(out_ov["code"], "FORBIDDEN_SOURCE_WRITE")

        # EPUB missing spine HTML chapter & image-only empty linear spine chapter fail explicitly (exit 6)
        bad_epub = self.ws / "missing_spine.epub"
        buf_bad_ep = io.BytesIO()
        with zipfile.ZipFile(buf_bad_ep, "w") as zf:
            zf.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
            zf.writestr("OEBPS/content.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="c1" href="missing.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="c1"/></spine></package>')
        _write_bytes(bad_epub, buf_bad_ep.getvalue())
        rc_mep, out_mep, _ = self.run_cli("batch.py", ["convert-source", "--input", str(bad_epub), "--out", str(ndir / "SOURCE" / "mep.txt")])
        self.assertEqual(rc_mep, 6, out_mep)
        self.assertEqual(out_mep["code"], "EPUB_SPINE_MISSING_CHAPTER")

        img_epub = self.ws / "img_only_spine.epub"
        buf_img_ep = io.BytesIO()
        with zipfile.ZipFile(buf_img_ep, "w") as zf:
            zf.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
            zf.writestr("OEBPS/content.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="c1"/></spine></package>')
            zf.writestr("OEBPS/c1.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml"><body><img src="p1.jpg"/></body></html>')
        _write_bytes(img_epub, buf_img_ep.getvalue())
        rc_iep, out_iep, _ = self.run_cli("batch.py", ["convert-source", "--input", str(img_epub), "--out", str(ndir / "SOURCE" / "iep.txt")])
        self.assertEqual(rc_iep, 6, out_iep)
        self.assertEqual(out_iep["code"], "EPUB_EMPTY_SPINE_CHAPTER")

        # EPUB <itemref/> missing idref & image/svg+xml named .xhtml fail explicitly
        no_idref_epub = self.ws / "no_idref.epub"
        buf_nid = io.BytesIO()
        with zipfile.ZipFile(buf_nid, "w") as zf:
            zf.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
            zf.writestr("OEBPS/content.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="c1"/><itemref/></spine></package>')
            zf.writestr("OEBPS/c1.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml"><body><p>Text</p></body></html>')
        _write_bytes(no_idref_epub, buf_nid.getvalue())
        rc_nid, out_nid, _ = self.run_cli("batch.py", ["convert-source", "--input", str(no_idref_epub), "--out", str(ndir / "SOURCE" / "nid.txt")])
        self.assertEqual(rc_nid, 6, out_nid)
        self.assertEqual(out_nid["code"], "EPUB_SPINE_MISSING_CHAPTER")

        svg_epub = self.ws / "svg_xhtml.epub"
        buf_svg = io.BytesIO()
        with zipfile.ZipFile(buf_svg, "w") as zf:
            zf.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
            zf.writestr("OEBPS/content.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="f1" href="fig.xhtml" media-type="image/svg+xml"/></manifest><spine><itemref idref="f1"/></spine></package>')
            zf.writestr("OEBPS/fig.xhtml", '<svg xmlns="http://www.w3.org/2000/svg"><text>Figure</text></svg>')
        _write_bytes(svg_epub, buf_svg.getvalue())
        rc_svg, out_svg, _ = self.run_cli("batch.py", ["convert-source", "--input", str(svg_epub), "--out", str(ndir / "SOURCE" / "svg.txt")])
        self.assertEqual(rc_svg, 6, out_svg)
        self.assertEqual(out_svg["code"], "EPUB_UNSUPPORTED_SPINE_ITEM")

        param_mime_epub = self.ws / "param_mime.epub"
        buf_pm = io.BytesIO()
        with zipfile.ZipFile(buf_pm, "w") as zf:
            zf.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
            zf.writestr("OEBPS/content.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="z1" href="c1.xhtml" media-type="application/zip; name=x.html"/></manifest><spine><itemref idref="z1"/></spine></package>')
            zf.writestr("OEBPS/c1.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml"><body><p>Text</p></body></html>')
        _write_bytes(param_mime_epub, buf_pm.getvalue())
        rc_pm, out_pm, _ = self.run_cli("batch.py", ["convert-source", "--input", str(param_mime_epub), "--out", str(ndir / "SOURCE" / "pm.txt")])
        self.assertEqual(rc_pm, 6, out_pm)
        self.assertEqual(out_pm["code"], "EPUB_UNSUPPORTED_SPINE_ITEM")

        docx_in = self.ws / "raw_in.docx"
        buf_dx = io.BytesIO()
        with zipfile.ZipFile(buf_dx, "w") as zf:
            zf.writestr("word/document.xml", '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>第1章 DOCX</w:t></w:r></w:p><w:p><w:r><w:t>段落内容。</w:t></w:r></w:p></w:body></w:document>')
        _write_bytes(docx_in, buf_dx.getvalue())
        dx_out = ndir / "SOURCE" / "from_docx.txt"
        rc_dx, out_dx, err_dx = self.run_cli("batch.py", ["convert-source", "--input", str(docx_in), "--out", str(dx_out)])
        self.assertEqual(rc_dx, 0, (out_dx, err_dx))
        self.assertIn("段落内容。", dx_out.read_text(encoding="utf-8"))

        # 3. Multi-format export (plain_txt, markdown, epub) + POSTED SHA guard preserved under epub
        rc_s, out_s, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_FMT", "--range", "1-3", "--session", "S_F1"])
        self.assertEqual(rc_s, 0, out_s)
        bid = out_s["batch_id"]
        bdir = ndir / "batches" / bid
        src_sha = _write_bytes(bdir / "SOURCE_CLEAN.txt", "第1章 一\n\n林秋在此。\n\n第2章 二\n\n内容二。\n\n第3章 三\n\n内容三。\n".encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_FMT", "--batch", bid, "--source", str(bdir / "SOURCE_CLEAN.txt")])[0], 0)
        bg_sha = _write_json(bdir / "BATCH_GLOSSARY.json", {"name": f"SYNTH_FMT_{bid}", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": [{"category": "character", "source": "林秋", "target": "Lâm Thu"}]})
        st_sha = _write_bytes(bdir / "STYLE.yaml", b"translation: |-\n  - Giu van phong tu nhien.\n")
        master_sha = cm.sha256_file(ndir / "MASTER_GLOSSARY.json")
        del_dir = bdir / "deliveries" / "DEL_F1"
        rcpt_f1 = bdir / "deliveries" / "DEL_F1_receipt.json"
        dec_f1 = bdir / "staging" / "w2_decisions.json"
        _write_json(rcpt_f1, {"delivery_id": "DEL_F1", "novel_id": "SYNTH_FMT", "edition_id": "ed_main", "batch_id": bid, "source_clean_sha": src_sha, "batch_glossary_sha": bg_sha, "style_yaml_sha": st_sha, "master_sha256": master_sha, "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
        _write_json(dec_f1, {"decisions": []})
        rc_w2f, out_w2f, err_w2f = self.run_cli("integrity.py", ["verify-w2-delivery", "--novel", "SYNTH_FMT", "--batch", bid, "--out-dir", str(del_dir), "--delivery-receipt", str(rcpt_f1), "--w2-decisions", str(dec_f1)])
        self.assertEqual(rc_w2f, 0, (out_w2f, err_w2f))
        raw0_in = bdir / "staging" / "raw0 (Vietnamese).txt"
        _write_bytes(raw0_in, "Chương 1: Một\n\nNội dung một.\n\nChương 2: Hai\n\nNội dung\x07 hai.\n\nChương 3: Ba\n\nNội dung ba.\n".encode("utf-8"))
        self.assertEqual(self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_FMT", "--batch", bid, "--raw0", str(raw0_in), "--delivery-id", "DEL_F1"])[0], 0)
        reader = bdir / "Reader_CURRENT.txt"
        bs_cur = cm.read_json_file(bdir / "BATCH_STATE.json")

        self._make_w4_a51_ready("SYNTH_FMT", bid, [1, 2, 3], bs_cur["raw0_sha"], bs_cur["reader_current_sha"])
        self.assertEqual(self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_FMT", "--batch", bid, "--range", "1-1", "--reader", str(reader)])[0], 0)

        # Export 1 (older, pointed by CHAPTER_MAP ch1 posted_reader_relpath): plain_txt
        e1 = bdir / "exports" / "exp_1"
        rc_e1, out_e1, err_e1 = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_FMT", "--batch", bid, "--hako-range", "2-3", "--out-dir", str(e1), "--publish-format", "plain_txt"])
        self.assertEqual(rc_e1, 0, (out_e1, err_e1))
        self.assertEqual(out_e1["publish_format"], "plain_txt")
        self.assertTrue(Path(out_e1["hako_path"]).name.endswith(".txt"))

        # Export pre-post (ch2 exported BEFORE mark-posted 2-2) -> proves export->mark-posted preservation!
        e_pre = bdir / "exports" / "exp_pre_post"
        rc_epre, out_epre, err_epre = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_FMT", "--batch", bid, "--hako-range", "2-2", "--out-dir", str(e_pre)])
        self.assertEqual(rc_epre, 0, (out_epre, err_epre))

        # Export 2 (markdown companion reader + epub publish alongside canonical FULL_Reader.txt + companion --out-zip)
        e2 = bdir / "exports" / "exp_2"
        e2_zip = bdir / "exports" / "exp_2.zip"
        rc_e2, out_e2, err_e2 = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_FMT", "--batch", bid, "--hako-range", "3-3", "--out-dir", str(e2), "--out-zip", str(e2_zip), "--publish-format", "epub", "--reader-format", "markdown"])
        self.assertEqual(rc_e2, 0, (out_e2, err_e2))
        pub_ep = Path(out_e2["hako_path"])
        self.assertEqual(Path(out_e2["full_reader_path"]).suffix, ".txt")
        self.assertTrue(Path(out_e2["full_reader_path"]).is_file())
        self.assertTrue(e2_zip.is_file())
        comp_md = Path(out_e2["companion_reader_path"])
        self.assertEqual(pub_ep.suffix, ".epub")
        self.assertEqual(comp_md.suffix, ".md")
        self.assertTrue(comp_md.is_file())
        with zipfile.ZipFile(pub_ep, "r") as zf:
            self.assertEqual(zf.namelist()[0], "mimetype")
            self.assertEqual(zf.getinfo("mimetype").compress_type, zipfile.ZIP_STORED)
            self.assertEqual(zf.read("mimetype"), b"application/epub+zip")
            self.assertIn("OEBPS/content.opf", zf.namelist())
            ET.fromstring(zf.read("OEBPS/ch_0001.xhtml"))

        # Nested archive bundles + shared --out-zip reuse: archive/a (unposted) pruned without touching archive/b (ch2 posted), archive/manual.txt, or shared.zip
        shared_zip = bdir / "exports" / "shared.zip"
        e_arch_a = bdir / "exports" / "archive" / "exp_a"
        self.assertEqual(self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_FMT", "--batch", bid, "--hako-range", "3-3", "--out-dir", str(e_arch_a), "--out-zip", str(shared_zip)])[0], 0)
        e_arch_b = bdir / "exports" / "archive" / "exp_b"
        self.assertEqual(self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_FMT", "--batch", bid, "--hako-range", "2-2", "--out-dir", str(e_arch_b)])[0], 0)
        arch_manual = bdir / "exports" / "archive" / "manual.txt"
        _write_bytes(arch_manual, b"archive manual note kept\n")

        # Manually edited loose export file & w5-zip subdir receipt beside loose FULL_Reader.txt must never prune modified/non-owned loose files
        e_mod = bdir / "exports" / "exp_mod"
        rc_em, out_em, err_em = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_FMT", "--batch", bid, "--hako-range", "3-3", "--out-dir", str(e_mod)])
        self.assertEqual(rc_em, 0, (out_em, err_em))
        _write_bytes(Path(out_em["full_reader_path"]), Path(out_em["full_reader_path"]).read_bytes() + b"\nmanual edit\n")

        zip_sub = bdir / "exports" / "zip_sub"
        zip_sub_zip = zip_sub / "old.zip"
        rc_w5z, out_w5z, err_w5z = self.run_cli("export.py", ["w5-zip", "--novel", "SYNTH_FMT", "--batch", bid, "--hako-range", "3-3", "--out-zip", str(zip_sub_zip)])
        self.assertEqual(rc_w5z, 0, (out_w5z, err_w5z))
        zip_sub_loose = zip_sub / f"SYNTH_FMT_{bid}_FULL_Reader.txt"
        _write_bytes(zip_sub_loose, b"manual loose file beside w5-zip kept\n")

        # Export 3 (newest, epub companion reader + canonical FULL_Reader.txt + shared.zip overwritten) + manual note ignored by prune
        e3 = bdir / "exports" / "exp_3"
        rc_e3, out_e3, err_e3 = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_FMT", "--batch", bid, "--hako-range", "3-3", "--out-dir", str(e3), "--out-zip", str(shared_zip), "--reader-format", "epub"])
        self.assertEqual(rc_e3, 0, (out_e3, err_e3))
        self.assertEqual(Path(out_e3["full_reader_path"]).suffix, ".txt")
        self.assertEqual(Path(out_e3["companion_reader_path"]).suffix, ".epub")
        self.assertTrue(Path(out_e3["companion_reader_path"]).is_file())
        self.assertTrue(shared_zip.is_file())
        manual_exp_note = bdir / "exports" / "manual_note.txt"
        _write_bytes(manual_exp_note, b"manual export note kept\n")

        # Mark ch2 POSTED after e_pre was exported
        self.assertEqual(self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_FMT", "--batch", bid, "--range", "2-2", "--reader", str(reader)])[0], 0)

        # Tampered/drifted POSTED SHA still blocks --publish-format epub (exit 5 POSTED_FULL_READER_BYTE_DRIFT)
        orig_cm_bytes = (ndir / "CHAPTER_MAP.csv").read_bytes()
        bad_cm_rows = cm.read_chapter_map(ndir)
        for row in bad_cm_rows:
            if row["canonical_chapter"] == "1":
                row["chapter_byte_sha256"] = "0" * 64
        _write_bytes(ndir / "CHAPTER_MAP.csv", cm.serialize_chapter_map(bad_cm_rows))
        rc_dr, out_dr, _ = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_FMT", "--batch", bid, "--hako-range", "2-3", "--out-dir", str(bdir / "exports" / "exp_drift"), "--publish-format", "epub"])
        self.assertEqual(rc_dr, 5, out_dr)
        self.assertEqual(out_dr["code"], "POSTED_FULL_READER_BYTE_DRIFT")
        _write_bytes(ndir / "CHAPTER_MAP.csv", orig_cm_bytes)

        # Point CHAPTER_MAP ch1 posted_reader_relpath at e1's FULL Reader file to prove compact-history preserves POSTED export + receipt!
        cm_rows = cm.read_chapter_map(ndir)
        for row in cm_rows:
            if row["canonical_chapter"] == "1":
                row["posted_reader_relpath"] = str(Path(out_e1["full_reader_path"]).relative_to(ndir)).replace("\\", "/")
        _write_bytes(ndir / "CHAPTER_MAP.csv", cm.serialize_chapter_map(cm_rows))

        # 4. Commit 3 Tier-2 deltas (including replace_full on CANON_STYLE.md) -> close batch -> test compact-history & DELTA_SNAPSHOT_COMPACTED
        d1_file = bdir / "staging" / "d1.jsonl"
        _write_bytes(d1_file, (json.dumps({"delta_id": "DLT_COMP_1", "target": "CANON_STYLE.md", "mode": "replace_full", "base_sha256": cm.sha256_file(ndir / "CANON_STYLE.md"), "content": "# CANON_STYLE\n\n## Section `S01_CUSTOM` — Style\n- `[rule_id: S01-TEST-01]` Rule 1\n"}) + "\n").encode("utf-8"))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_FMT", "--batch", bid, "--deltas", str(d1_file)])[0], 0)

        d2_file = bdir / "staging" / "d2.jsonl"
        _write_bytes(d2_file, (json.dumps({"delta_id": "DLT_COMP_2", "target": "MASTER_GLOSSARY.json", "op": "add", "entry": _make_master_term("T_D2", "古剑", "Cổ Kiếm")}) + "\n").encode("utf-8"))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_FMT", "--batch", bid, "--deltas", str(d2_file)])[0], 0)

        d3_file = bdir / "staging" / "d3.jsonl"
        _write_bytes(d3_file, (json.dumps({"delta_id": "DLT_COMP_3", "target": "MASTER_GLOSSARY.json", "op": "add", "entry": _make_master_term("T_D3", "灵石", "linh thạch")}) + "\n").encode("utf-8"))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_FMT", "--batch", bid, "--deltas", str(d3_file)])[0], 0)

        # Refresh A51 reviewed_authority_version cleanly and close batch
        self.assertEqual(self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_FMT", "--batch", bid])[0], 0)
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_FMT", "--batch", bid, "--chapters", "1-3", "--input-sha", bs_cur["raw0_sha"]])[0], 0)
        self.assertEqual(self.run_cli("batch.py", ["close", "--novel", "SYNTH_FMT", "--batch", bid, "--session", "S_F1"])[0], 0)

        # Stage closed artifacts: ephemeral radar.jsonl + real slice_manifest.json + unmanifested extra note in slice dir + pending feedback queue
        _write_bytes(bdir / "staging" / "radar.jsonl", b'{"test": 1}\n')
        slice_sha = _write_bytes(bdir / "staging" / "w4_slices" / "ch1.txt", b"slice\n")
        _write_json(bdir / "staging" / "w4_slices" / "slice_manifest.json", {"schema_version": 1, "novel_id": "SYNTH_FMT", "batch_id": bid, "files": {"ch1.txt": {"sha256": slice_sha, "bytes": 6}}})
        _write_bytes(bdir / "staging" / "w4_slices" / "extra_qa_note.txt", b"unmanifested note\n")
        # Modified slice whose bytes/SHA mismatch slice_manifest.json MUST be kept!
        tampered_slice_sha = _write_bytes(bdir / "staging" / "w4_slices_tampered" / "ch1.txt", b"orig\n")
        _write_json(bdir / "staging" / "w4_slices_tampered" / "slice_manifest.json", {"schema_version": 1, "novel_id": "SYNTH_FMT", "batch_id": bid, "files": {"ch1.txt": {"sha256": tampered_slice_sha, "bytes": 5}}})
        _write_bytes(bdir / "staging" / "w4_slices_tampered" / "ch1.txt", b"modified QA slice content\n")
        _write_bytes(bdir / "staging" / "manual_notes" / "keep.txt", b"important note\n")
        _write_bytes(bdir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl", b'{"id": "FB1", "status": "PENDING"}\n')

        # Dry-run compact-history must make 0 mutations AND leave no .active_helpers.json lock file
        lease_file = self.ws / "shared" / "locks" / ".active_helpers.json"
        if lease_file.exists():
            lease_file.unlink()
        rc_dry, out_dry, err_dry = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_FMT", "--keep-recent", "1", "--prune-closed-staging", "--prune-old-exports"])
        self.assertEqual(rc_dry, 0, (out_dry, err_dry))
        self.assertEqual(out_dry["mode"], "dry_run")
        self.assertEqual(len(out_dry["deltas_compacted"]), 2)
        self.assertFalse(lease_file.exists())
        self.assertTrue((bdir / "staging" / "radar.jsonl").is_file())
        self.assertTrue(e2.is_dir())

        # Failure in planning/validation (corrupt CHAPTER_MAP) must leave ALL delta snapshots untouched on --apply (2-phase invariant)
        cm_bak = (ndir / "CHAPTER_MAP.csv").read_bytes()
        _write_bytes(ndir / "CHAPTER_MAP.csv", b"corrupt,header\n1,bad\n")
        rc_fail, out_fail, _ = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_FMT", "--keep-recent", "1", "--prune-closed-staging", "--prune-old-exports", "--apply"])
        self.assertNotEqual(rc_fail, 0, out_fail)
        d1_live = cm.read_json_file(ndir / "history" / "deltas" / "DLT_COMP_1.json")
        self.assertTrue(bool(d1_live.get("file_before_snapshots")))
        _write_bytes(ndir / "CHAPTER_MAP.csv", cm_bak)

        # Apply compaction
        rc_app, out_app, err_app = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_FMT", "--keep-recent", "1", "--prune-closed-staging", "--prune-old-exports", "--apply"])
        self.assertEqual(rc_app, 0, (out_app, err_app))
        self.assertEqual(out_app["mode"], "applied")
        self.assertEqual(out_app["deltas_kept"], 1)
        # Keep e1 (POSTED ref + receipt), e_pre, e_arch_b (ch2 posted), archive/manual.txt, e3 (newest), shared_zip, manual_note.txt; prune e2 + e2_zip & leaf e_arch_a
        self.assertTrue(e1.is_dir())
        self.assertTrue((e1 / f"SYNTH_FMT_{bid}_export_receipt.json").is_file())
        self.assertTrue(e_pre.is_dir())
        self.assertFalse(e2.exists())
        self.assertFalse(e2_zip.exists())
        self.assertFalse(e_arch_a.exists())
        self.assertTrue(e_arch_b.is_dir())
        self.assertTrue(arch_manual.is_file())
        self.assertTrue(shared_zip.is_file())
        self.assertTrue(e_mod.is_dir())
        self.assertTrue(zip_sub_loose.is_file())
        self.assertFalse(zip_sub_zip.exists())
        self.assertTrue(e3.is_dir())
        self.assertTrue(manual_exp_note.is_file())
        # Keep modified w4_slices_tampered, unmanifested extra_qa_note.txt, manual_notes, pending feedback queue & QA_LEDGER; remove manifested slice files & radar.jsonl
        self.assertFalse((bdir / "staging" / "radar.jsonl").exists())
        self.assertFalse((bdir / "staging" / "w4_slices" / "ch1.txt").exists())
        self.assertFalse((bdir / "staging" / "w4_slices" / "slice_manifest.json").exists())
        self.assertTrue((bdir / "staging" / "w4_slices" / "extra_qa_note.txt").is_file())
        self.assertTrue((bdir / "staging" / "w4_slices_tampered" / "ch1.txt").is_file())
        self.assertTrue((bdir / "staging" / "w4_slices_tampered" / "slice_manifest.json").is_file())
        self.assertTrue((bdir / "staging" / "manual_notes" / "keep.txt").is_file())
        self.assertTrue((bdir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl").is_file())
        self.assertTrue((bdir / "QA_LEDGER.jsonl").is_file())

        # Attempting rollback on compacted replace_full OR untouched MASTER_GLOSSARY delta returns clear DELTA_SNAPSHOT_COMPACTED (exit 3)
        rc_rbc, out_rbc, _ = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_FMT", "--delta-id", "DLT_COMP_1"])
        self.assertEqual(rc_rbc, 3, out_rbc)
        self.assertEqual(out_rbc["code"], "DELTA_SNAPSHOT_COMPACTED")

        # Start bid2 early, temporarily move its BATCH_STATE.json to simulate active batch missing BATCH_STATE.json -> blocks ALL snapshot compaction safely
        rc_s2, out_s2, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_FMT", "--range", "4-6", "--session", "S_F2"])
        self.assertEqual(rc_s2, 0, out_s2)
        bid2 = out_s2["batch_id"]
        bs2_path = ndir / "batches" / bid2 / "BATCH_STATE.json"
        bs2_bak = bs2_path.read_bytes()
        bs2_path.unlink()
        rc_ph, out_ph, err_ph = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_FMT", "--keep-recent", "0"])
        self.assertEqual(rc_ph, 0, (out_ph, err_ph))
        self.assertEqual(out_ph["deltas_compacted"], [])
        _write_bytes(bs2_path, bs2_bak)

        rc_c0, out_c0, err_c0 = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_FMT", "--keep-recent", "0", "--apply"])
        self.assertEqual(rc_c0, 0, (out_c0, err_c0))
        rc_rbc3, out_rbc3, _ = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_FMT", "--delta-id", "DLT_COMP_3"])
        self.assertEqual(rc_rbc3, 3, out_rbc3)
        self.assertEqual(out_rbc3["code"], "DELTA_SNAPSHOT_COMPACTED")

        # diff-master on bid2 works with 0 MISSING_DELTA_VERSION_GAP
        _write_bytes(ndir / "batches" / bid2 / "SOURCE_CLEAN.txt", "第4章 四\n\n内容。\n".encode("utf-8"))
        rc_dm2, out_dm2, err_dm2 = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_FMT", "--batch", bid2])
        self.assertEqual(rc_dm2, 0, (out_dm2, err_dm2))


class TestV101PatchHardeningAndWaveB1(HelperTestBase):
    """Regression coverage for Giỏ A hardening items + [A2-2] authority pin + [A2-3] W4 feedback queue gate."""

    def test_posix_fsync_dir_pid_liveness_and_case_isolation_mocked(self) -> None:
        # [A1-1] _fsync_dir is a no-op on Windows and opens+fsyncs+closes parent dir on POSIX
        with mock.patch.object(cm.os, "name", "nt"), mock.patch.object(cm.os, "open") as m_open:
            cm._fsync_dir(self.ws)
            m_open.assert_not_called()
        with (
            mock.patch.object(cm.os, "name", "posix"),
            mock.patch.object(cm.os, "open", return_value=77) as m_open,
            mock.patch.object(cm.os, "fsync") as m_fsync,
            mock.patch.object(cm.os, "close") as m_close,
        ):
            cm._fsync_dir(self.ws)
            m_open.assert_called_once()
            m_fsync.assert_called_once_with(77)
            m_close.assert_called_once_with(77)
        with (
            mock.patch.object(cm.os, "name", "posix"),
            mock.patch.object(cm.os, "open", return_value=78),
            mock.patch.object(cm.os, "fsync", side_effect=OSError(errno.EINVAL, "einval ignored")),
            mock.patch.object(cm.os, "close"),
        ):
            cm._fsync_dir(self.ws)
        with (
            mock.patch.object(cm.os, "name", "posix"),
            mock.patch.object(cm.os, "open", return_value=79),
            mock.patch.object(cm.os, "fsync", side_effect=OSError(errno.EIO, "io error")),
            mock.patch.object(cm.os, "close"),
        ):
            with self.assertRaises(cm.NWUError) as ctx_fs:
                cm._fsync_dir(self.ws)
            self.assertEqual(ctx_fs.exception.code, "DIR_FSYNC_ERROR")

        # [A1-3] POSIX PID liveness: ESRCH -> dead (None), EPERM -> alive (-1), /proc/<pid>/stat -> field 22 ticks
        # (Route via _get_posix_process_start_time_ticks without mutating os.name so Windows Python 3.11 Path() stays valid.)
        with mock.patch.object(cm, "get_process_start_time_ticks", side_effect=cm._get_posix_process_start_time_ticks):
            with mock.patch.object(cm.os, "kill", side_effect=OSError(errno.ESRCH, "no such process")):
                self.assertIsNone(cm.get_process_start_time_ticks(4242))
                self.assertFalse(cm.is_process_lease_alive(4242, None))
            with (
                mock.patch.object(cm.os, "kill", side_effect=OSError(errno.EPERM, "denied")),
                mock.patch("pathlib.Path.read_text", side_effect=OSError("no proc")),
            ):
                self.assertEqual(cm.get_process_start_time_ticks(4242), -1)
                self.assertTrue(cm.is_process_lease_alive(4242, 999999))
            fake_fields = " ".join(["0"] * 16 + ["123456", "0"])
            fake_stat = f"4242 (my (proc) worker) S 1 4242 {fake_fields}"
            with (
                mock.patch.object(cm.os, "kill", return_value=None),
                mock.patch("pathlib.Path.read_text", return_value=fake_stat),
            ):
                self.assertEqual(cm.get_process_start_time_ticks(4242), 123456)
                self.assertTrue(cm.is_process_lease_alive(4242, 123456))
                self.assertTrue(cm.is_process_lease_alive(4242, -1))
                self.assertFalse(cm.is_process_lease_alive(4242, 654321))

        # [A1-6] POSIX check_input_path / _is_allowed_novel_segment rejects case-differing novel dir when not samefile
        n_a = self.create_novel("NovelA")
        novels_root = cm.resolve_real(self.ws / "novels")
        with (
            mock.patch.object(cm.os, "name", "posix"),
            mock.patch.object(cm.os.path, "samefile", return_value=False),
        ):
            self.assertFalse(cm._is_allowed_novel_segment("novela", novels_root, "NovelA"))
            self.assertTrue(cm._is_allowed_novel_segment("NovelA", novels_root, "NovelA"))
            self.assertTrue(cm._is_allowed_novel_segment("_template", novels_root, "NovelA"))
        with self.assertRaises(cm.NWUError) as ctx:
            cm.check_input_path(self.ws / "novels" / "NovelB" / "NOVEL_PROFILE.json", self.ws, novel_id="NovelA")
        self.assertEqual(ctx.exception.code, "CROSS_NOVEL_PATH_VIOLATION")
        self.assertTrue(str(cm.check_input_path(n_a / "NOVEL_PROFILE.json", self.ws, novel_id="NovelA")))

    def test_duplicate_json_keys_boolean_authority_meta_and_radar_strict_ints(self) -> None:
        ndir, bdir, bid, _ = self.setup_w2_and_raw0("SYNTH_HARD")

        # [A1-4] Duplicate JSON keys rejected in active_batches, active_helpers, QA_LEDGER, and radar pattern
        dup_ab = '{"schema_version": 1, "novel_id": "SYNTH_HARD", "updated_at": "2026-12-05T00:00:00Z", "active_batches": [], "active_batches": []}'
        ab_path = ndir / "ACTIVE_BATCHES.json"
        ab_orig = ab_path.read_bytes()
        _write_bytes(ab_path, dup_ab.encode("utf-8"))
        rc_ab, out_ab, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_HARD", "--range", "10-12", "--session", "S_DUP"])
        self.assertEqual(rc_ab, 2, out_ab)
        self.assertEqual(out_ab["code"], "JSON_PARSE_ERROR")
        _write_bytes(ab_path, ab_orig)

        lease_path = cm._active_helpers_path(self.ws)
        _write_bytes(lease_path, b'{"schema_version": 1, "leases": [], "leases": []}')
        rc_lh, out_lh, _ = self.run_cli("batch.py", ["parse-range", "--expr", "1-2"])
        self.assertEqual(rc_lh, 4, out_lh)
        self.assertEqual(out_lh["code"], "ACTIVE_HELPERS_REGISTRY_CORRUPT")
        lease_path.unlink()

        dup_pat = b'{"family_id": "F1", "patterns": [{"pattern_id": "P1", "mode": "regex", "pattern": "abc", "pattern": "def"}]}'
        pat_path = bdir / "staging" / "dup_pat.json"
        _write_bytes(pat_path, dup_pat)
        rc_dp, out_dp, _ = self.run_cli(
            "radar.py", ["sweep-family", "--novel", "SYNTH_HARD", "--batch", bid, "--pattern-file", str(pat_path), "--out", str(bdir / "staging" / "dup_hits.jsonl")]
        )
        self.assertEqual(rc_dp, 2, out_dp)
        self.assertEqual(out_dp["code"], "INVALID_PATTERN_JSON")

        # Duplicate JSON key inside QA_LEDGER.jsonl & non-strict NEGATIVE_KEEP delete / MASTER_GLOSSARY expected_version
        ledger_p = bdir / "QA_LEDGER.jsonl"
        orig_ledger = ledger_p.read_bytes() if ledger_p.is_file() else b""
        _write_bytes(ledger_p, b'{"finding_id": "F_DUP", "finding_id": "F_DUP2", "severity": "C"}\n')
        rc_ql, out_ql, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_HARD", "--batch", bid])
        self.assertEqual(rc_ql, 2, out_ql)
        self.assertEqual(out_ql["code"], "QA_LEDGER_PARSE_ERROR")
        if orig_ledger:
            _write_bytes(ledger_p, orig_ledger)
        elif ledger_p.exists():
            ledger_p.unlink()

        bad_del_nk = bdir / "staging" / "bad_del_nk.jsonl"
        _write_bytes(bad_del_nk, b'{"target": "NEGATIVE_KEEP.jsonl", "delta_id": "D_BAD_NK", "op": "delete", "chapter_id": true, "source_exact": "x", "allow_overwrite": true}\n')
        rc_bnk, out_bnk, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_HARD", "--batch", bid, "--deltas", str(bad_del_nk)])
        self.assertEqual(rc_bnk, 2, out_bnk)
        self.assertEqual(out_bnk["code"], "INVALID_DELTA")

        add_mg = bdir / "staging" / "add_mg_for_ev.jsonl"
        _write_bytes(
            add_mg,
            (json.dumps({"target": "MASTER_GLOSSARY.json", "delta_id": "D_ADD_EV", "op": "add", "term": _make_master_term("T_EV_1", "林风", "Lâm Phong", category="entity.person", gender="male", version=1)}) + "\n").encode("utf-8"),
        )
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_HARD", "--batch", bid, "--deltas", str(add_mg)])[0], 0)
        bad_ev_mg = bdir / "staging" / "bad_ev_mg.jsonl"
        _write_bytes(
            bad_ev_mg,
            (json.dumps({"target": "MASTER_GLOSSARY.json", "delta_id": "D_BAD_EV", "op": "update", "expected_version": True, "term": _make_master_term("T_EV_1", "林风", "Lâm Phong mới", category="entity.person", gender="male", version=2)}) + "\n").encode("utf-8"),
        )
        rc_bmg, out_bmg, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_HARD", "--batch", bid, "--deltas", str(bad_ev_mg)])
        self.assertEqual(rc_bmg, 2, out_bmg)
        self.assertEqual(out_bmg["code"], "INVALID_DELTA")

        # [A1-13] radar.py sweep-family rejects boolean/float/zero chapters cleanly
        for bad_chs in ([True, 1], [1.9], [0]):
            bad_p = bdir / "staging" / "bad_ch_pat.json"
            _write_json(bad_p, {"family_id": "F1", "patterns": [{"pattern_id": "P1", "mode": "literal", "pattern": "x", "chapters": bad_chs}]})
            rc_bc, out_bc, _ = self.run_cli(
                "radar.py", ["sweep-family", "--novel", "SYNTH_HARD", "--batch", bid, "--pattern-file", str(bad_p), "--out", str(bdir / "staging" / "bc_hits.jsonl")]
            )
            self.assertEqual(rc_bc, 2, (bad_chs, out_bc))
            self.assertEqual(out_bc["code"], "INVALID_PATTERN_CHAPTERS")

        # [A1-5] Boolean or corrupt authority_meta.json fails closed instead of falling back to 1
        meta_path = ndir / "history" / "authority_meta.json"
        _write_bytes(meta_path, b'{"schema_version": 1, "novel_id": "SYNTH_HARD", "authority_version": true}')
        rc_bm, out_bm, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_HARD", "--batch", bid])
        self.assertEqual(rc_bm, 2, out_bm)
        self.assertEqual(out_bm["code"], "CORRUPT_AUTHORITY_META")

        _write_bytes(meta_path, b"{corrupt json")
        rc_cm, out_cm, _ = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_HARD", "--batch", bid])
        self.assertEqual(rc_cm, 2, out_cm)
        self.assertEqual(out_cm["code"], "CORRUPT_AUTHORITY_META")

    def test_zip_bomb_limits_and_w2_member_precheck(self) -> None:
        from workflow.helpers import integrity as h_int

        # [A1-7] + [A3-9] Real high-ratio deflate bomb on DOCX (member > 64 MiB)
        ndir = self.create_novel("SYNTH_BOMB")
        bomb_chunk = b"A" * (1024 * 1024)  # 1 MiB compresses to ~1 KiB
        big_xml = b"<w:document>" + (bomb_chunk * 65) + b"</w:document>"  # > 64 MiB uncompressed
        docx_bomb = ndir / "SOURCE" / "ORIGINAL" / "bomb.docx"
        docx_bomb.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(docx_bomb, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("word/document.xml", big_xml)
        rc_db, out_db, _ = self.run_cli("batch.py", ["convert-source", "--input", str(docx_bomb), "--out", str(ndir / "SOURCE" / "CORRECTED" / "out.txt")])
        self.assertEqual(rc_db, 6, out_db)
        self.assertEqual(out_db["code"], "SOURCE_ZIP_DECOMPRESSION_LIMIT_EXCEEDED")

        # Real cumulative EPUB bomb (3 x 45 MiB = 135 MiB > 128 MiB cumulative cap, each < 64 MiB)
        epub_bomb = ndir / "SOURCE" / "ORIGINAL" / "bomb.epub"
        part_xhtml = b"<html><body><p>" + (bomb_chunk * 45) + b"</p></body></html>"
        with zipfile.ZipFile(epub_bomb, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("META-INF/container.xml", '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
            zf.writestr(
                "OEBPS/content.opf",
                '<package xmlns="http://www.idpf.org/2007/opf" version="3.0"><manifest>'
                '<item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/>'
                '<item id="c2" href="c2.xhtml" media-type="application/xhtml+xml"/>'
                '<item id="c3" href="c3.xhtml" media-type="application/xhtml+xml"/>'
                '</manifest><spine><itemref idref="c1"/><itemref idref="c2"/><itemref idref="c3"/></spine></package>',
            )
            zf.writestr("OEBPS/c1.xhtml", part_xhtml)
            zf.writestr("OEBPS/c2.xhtml", part_xhtml)
            zf.writestr("OEBPS/c3.xhtml", part_xhtml)
        rc_eb, out_eb, _ = self.run_cli("batch.py", ["convert-source", "--input", str(epub_bomb), "--out", str(ndir / "SOURCE" / "CORRECTED" / "out_epub.txt")])
        self.assertEqual(rc_eb, 6, out_eb)
        self.assertEqual(out_eb["code"], "SOURCE_ZIP_DECOMPRESSION_LIMIT_EXCEEDED")

        # W2 ZIP: 4-member/subfolder archive fails fast on structure BEFORE reading members
        rc_s, out_s, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_BOMB", "--range", "1-1", "--session", "S_ZB"])
        self.assertEqual(rc_s, 0, out_s)
        bid = out_s["batch_id"]
        bdir = ndir / "batches" / bid
        src_clean = bdir / "SOURCE_CLEAN.txt"
        _write_bytes(src_clean, "第1章 一\n\n测试。\n".encode("utf-8"))
        _write_json(bdir / "BATCH_GLOSSARY.json", {"name": "SYNTH_BOMB", "source_lang": "zh", "target_lang": "vi", "terms": []})
        _write_bytes(bdir / "STYLE.yaml", b"translation: |-\n  Clear prose.\n")
        rc_cs, out_cs, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_BOMB", "--batch", bid, "--source", str(src_clean)])
        self.assertEqual(rc_cs, 0, out_cs)
        del_id = "DEL_BOMB"
        rcpt_p = bdir / "deliveries" / f"{del_id}_receipt.json"
        _write_json(
            rcpt_p,
            {
                "delivery_id": del_id,
                "novel_id": "SYNTH_BOMB",
                "edition_id": "ed_main",
                "batch_id": bid,
                "source_clean_sha": _sha256(src_clean.read_bytes()),
                "batch_glossary_sha": _sha256((bdir / "BATCH_GLOSSARY.json").read_bytes()),
                "style_yaml_sha": _sha256((bdir / "STYLE.yaml").read_bytes()),
                "lineage_proven": True,
                "master_sha256": _sha256((ndir / "MASTER_GLOSSARY.json").read_bytes()),
                "w4_watchlist": [],
            },
        )
        dec_p = bdir / "staging" / "w2_decisions.json"
        _write_json(dec_p, {"decisions": []})

        bad_w2_zip = bdir / "deliveries" / "extra_member.zip"
        with zipfile.ZipFile(bad_w2_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("SOURCE_CLEAN.txt", src_clean.read_bytes())
            zf.writestr("BATCH_GLOSSARY.json", (bdir / "BATCH_GLOSSARY.json").read_bytes())
            zf.writestr("STYLE.yaml", (bdir / "STYLE.yaml").read_bytes())
            zf.writestr("sub/evil.txt", b"A" * (65 * 1024 * 1024))
        with mock.patch.object(h_int, "safe_zip_read") as m_szr:
            rc_wz, out_wz, _ = self.run_cli(
                "integrity.py",
                ["verify-w2-zip", "--novel", "SYNTH_BOMB", "--batch", bid, "--zip", str(bad_w2_zip), "--delivery-receipt", str(rcpt_p), "--w2-decisions", str(dec_p)],
            )
            self.assertEqual(rc_wz, 3, out_wz)
            self.assertTrue(any("W2_ZIP_SUBFOLDER_OR_DIR_FORBIDDEN" in v for v in out_wz["details"]["violations"]))
            m_szr.assert_not_called()

        # 3-member W2 ZIP with > 64 MiB member fails with W2_ZIP_DECOMPRESSION_LIMIT_EXCEEDED
        bomb_w2_zip = bdir / "deliveries" / "bomb_w2.zip"
        with zipfile.ZipFile(bomb_w2_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("SOURCE_CLEAN.txt", bomb_chunk * 65)
            zf.writestr("BATCH_GLOSSARY.json", (bdir / "BATCH_GLOSSARY.json").read_bytes())
            zf.writestr("STYLE.yaml", (bdir / "STYLE.yaml").read_bytes())
        rc_wb, out_wb, _ = self.run_cli(
            "integrity.py",
            ["verify-w2-zip", "--novel", "SYNTH_BOMB", "--batch", bid, "--zip", str(bomb_w2_zip), "--delivery-receipt", str(rcpt_p), "--w2-decisions", str(dec_p)],
        )
        self.assertEqual(rc_wb, 3, out_wb)
        self.assertEqual(out_wb["code"], "W2_ZIP_DECOMPRESSION_LIMIT_EXCEEDED")

    def test_w5_atomic_out_zip_crlf_rollback_non_dict_feedback_and_clean_env(self) -> None:
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0("SYNTH_MIX")
        reader_sha = _sha256((bdir / "Reader_CURRENT.txt").read_bytes())
        self._make_w4_a51_ready("SYNTH_MIX", bid, [1, 2, 3], raw0_sha, reader_sha)
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_MIX", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])[0], 0)

        # [A1-8] Non-empty --out-dir must fail BEFORE creating optional --out-zip
        non_empty_dir = bdir / "exports" / "exp_existing"
        _write_bytes(non_empty_dir / "keep.txt", b"existing\n")
        orphan_zip = bdir / "exports" / "should_not_exist.zip"
        rc_ex, out_ex, _ = self.run_cli(
            "export.py",
            ["w5-export", "--novel", "SYNTH_MIX", "--batch", bid, "--hako-range", "1-3", "--out-dir", str(non_empty_dir), "--out-zip", str(orphan_zip)],
        )
        self.assertEqual(rc_ex, 5, out_ex)
        self.assertEqual(out_ex["code"], "EXPORT_DIR_NOT_EMPTY")
        self.assertFalse(orphan_zip.exists(), "Optional --out-zip must NEVER be created when out-dir fails validation")

        from workflow.helpers import export as h_exp
        # Mid-publish failure on second os.replace(staged_zip, out_zip_path) cleans out_dir_path so retry succeeds cleanly
        retry_dir = bdir / "exports" / "exp_retry"
        retry_zip = bdir / "exports" / "exp_retry.zip"
        real_replace = h_exp.os.replace

        def _fail_zip_replace(src: Any, dst: Any) -> None:
            if str(dst).endswith("exp_retry.zip"):
                raise OSError("simulated zip replace failure")
            real_replace(src, dst)

        with mock.patch.object(h_exp.os, "replace", side_effect=_fail_zip_replace):
            with self.assertRaises(OSError):
                h_exp.cmd_w5_export(
                    self.ws,
                    argparse.Namespace(
                        novel="SYNTH_MIX",
                        batch=bid,
                        hako_range="1-3",
                        out_dir=str(retry_dir),
                        out_zip=str(retry_zip),
                        publish_format=None,
                        reader_format=None,
                        ceo_override_posted=False,
                        ceo_republish_receipt=None,
                    ),
                )
        self.assertFalse(retry_dir.exists(), "Partial out_dir must be cleaned up when optional --out-zip replace fails")
        real_sha_file = h_exp.cm.sha256_file

        def _fail_zip_readback(p: Any) -> str:
            if str(p).endswith("exp_retry.zip"):
                return "0" * 64
            return real_sha_file(p)

        with mock.patch.object(h_exp.cm, "sha256_file", side_effect=_fail_zip_readback):
            with self.assertRaises(cm.NWUError) as ctx_zrb:
                h_exp.cmd_w5_export(
                    self.ws,
                    argparse.Namespace(
                        novel="SYNTH_MIX",
                        batch=bid,
                        hako_range="1-3",
                        out_dir=str(retry_dir),
                        out_zip=str(retry_zip),
                        publish_format=None,
                        reader_format=None,
                        ceo_override_posted=False,
                        ceo_republish_receipt=None,
                    ),
                )
            self.assertEqual(ctx_zrb.exception.code, "READBACK_SHA_MISMATCH")
        self.assertFalse(retry_dir.exists(), "out_dir must be cleaned up on post-zip-replace failure")
        self.assertFalse(retry_zip.exists(), "out_zip must be cleaned up on post-zip-replace failure")
        rc_rt, out_rt, err_rt = self.run_cli(
            "export.py",
            ["w5-export", "--novel", "SYNTH_MIX", "--batch", bid, "--hako-range", "1-3", "--out-dir", str(retry_dir), "--out-zip", str(retry_zip)],
        )
        self.assertEqual(rc_rt, 0, (out_rt, err_rt))
        self.assertTrue(retry_zip.is_file())

        # [A1-10] append_rule + rollback after intervening commit preserves CRLF line endings
        cs_path = ndir / "CANON_STYLE.md"
        orig_crlf = b"# Style\r\n\r\n## Section `S01` -- Voice\r\n- Existing rule A\r\n\r\n## Section `S02` -- Terms\r\n- Existing rule B\r\n"
        _write_bytes(cs_path, orig_crlf)
        d_a = bdir / "staging" / "d_a.jsonl"
        d_b = bdir / "staging" / "d_b.jsonl"
        _write_bytes(d_a, (json.dumps({"target": "CANON_STYLE.md", "delta_id": "DLT_CRLF_A", "mode": "append_rule", "section_id": "S01", "rule_id": "R_A", "content": "Rule A added"}) + "\n").encode("utf-8"))
        _write_bytes(d_b, (json.dumps({"target": "CANON_STYLE.md", "delta_id": "DLT_CRLF_B", "mode": "append_rule", "section_id": "S02", "rule_id": "R_B", "content": "Rule B added"}) + "\n").encode("utf-8"))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_MIX", "--batch", bid, "--deltas", str(d_a)])[0], 0)
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_MIX", "--batch", bid, "--deltas", str(d_b)])[0], 0)
        self.assertEqual(self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_MIX", "--batch", bid, "--delta-id", "DLT_CRLF_A"])[0], 0)
        live_cs = cs_path.read_bytes()
        self.assertIn(b"- Existing rule A\r\n", live_cs)
        self.assertIn(b"- `[rule_id: R_B]` Rule B added\r\n", live_cs)
        self.assertNotIn(b"R_A", live_cs)
        self.assertEqual(live_cs.count(b"\n"), live_cs.count(b"\r\n"))

        # [A1-12] _has_pending_feedback guards non-dict JSONL lines and tracks stage-scoped IDs (W4 PENDING + W6 DONE)
        fb_q = bdir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
        _write_bytes(fb_q, b"null\n[]\n")
        from workflow.helpers import guarded_patch as h_gp
        self.assertTrue(h_gp._has_pending_feedback(fb_q))
        _write_bytes(
            fb_q,
            (
                json.dumps({"id": "FB_STG", "target_stage": "W4", "status": "PENDING"}) + "\n"
                + json.dumps({"id": "FB_STG", "target_stage": "W6", "status": "DONE"}) + "\n"
            ).encode("utf-8"),
        )
        self.assertTrue(h_gp._has_pending_feedback(fb_q))

        # [A1-11] + [A3-6] Clean subprocess env strips parent IDE/token vars
        with mock.patch.dict(os.environ, {"GITHUB_PERSONAL_ACCESS_TOKEN": "ghp_fake_token_123", "ANTIGRAVITY_AGENT": "1"}):
            clean = cm.build_clean_subprocess_env()
            self.assertNotIn("GITHUB_PERSONAL_ACCESS_TOKEN", clean)
            self.assertNotIn("ANTIGRAVITY_AGENT", clean)

    def test_emergency_recovery_short_write_temp_sha_and_manifest_check(self) -> None:
        from workflow.helpers import integrity as h_int

        # [A1-2] + [A1-9] Short os.write loop + pre-replace temp SHA mismatch + full manifest mismatch
        with tempfile.TemporaryDirectory(prefix="nwu_emg_h_") as tmp_dir:
            ws = Path(os.path.realpath(tmp_dir))
            self._seed_workspace(ws, include_mini_test_helpers=True)
            ag_path = ws / "AGENTS.md"
            orig_ag = ag_path.read_bytes()
            pre_manifest_sha = cm.compute_core_manifest_sha(cm.collect_tracked_core_files(ws))
            bkp_dir = ws / "shared" / "system_patches" / "backups" / "P_SHORT"
            bkp_dir.mkdir(parents=True, exist_ok=True)
            _write_bytes(bkp_dir / "AGENTS.md", orig_ag)
            jpath = ws / "shared" / "system_patches" / "pending" / ".tier3_swap_journal.json"
            jpath.parent.mkdir(parents=True, exist_ok=True)
            _write_bytes(ag_path, b"# CORRUPTED\n")
            _write_json(
                jpath,
                {
                    "schema_version": 1,
                    "patch_id": "P_SHORT",
                    "pre_patch_manifest_sha256": pre_manifest_sha,
                    "post_patch_manifest_sha256": "0" * 64,
                    "backups_relpath": "shared/system_patches/backups/P_SHORT",
                    "changes": [
                        {
                            "target_relpath": "AGENTS.md",
                            "existed_before": True,
                            "base_sha256": _sha256(orig_ag),
                            "result_sha256": _sha256(b"# CORRUPTED\n"),
                            "backup_relpath": "AGENTS.md",
                        }
                    ],
                },
            )

            # Force short 3-byte chunks from os.write and verify exact byte restoration + manifest match
            real_write = os.write

            def _chunked_write(fd: int, data: Any) -> int:
                mv = memoryview(data)
                return real_write(fd, mv[:3])

            with mock.patch.object(h_int.os, "write", side_effect=_chunked_write):
                res = h_int._emergency_stdlib_system_recover(["--workspace", str(ws), "system-recover", "--patch-id", "P_SHORT"])
            self.assertEqual(res["status"], "RECOVERED_ROLLED_BACK")
            self.assertEqual(res["manifest_sha256"], pre_manifest_sha)
            self.assertEqual(ag_path.read_bytes(), orig_ag)
            self.assertFalse(jpath.exists())

            # Full manifest mismatch (an unlisted tracked Core file drifted) blocks unlinking journal
            _write_bytes(ag_path, b"# CORRUPTED\n")
            _write_bytes(ws / "capabilities" / "SKILL_ROUTER.md", b"# UNLISTED DRIFT\n")
            _write_json(
                jpath,
                {
                    "schema_version": 1,
                    "patch_id": "P_SHORT",
                    "pre_patch_manifest_sha256": pre_manifest_sha,
                    "post_patch_manifest_sha256": "0" * 64,
                    "backups_relpath": "shared/system_patches/backups/P_SHORT",
                    "changes": [
                        {
                            "target_relpath": "AGENTS.md",
                            "existed_before": True,
                            "base_sha256": _sha256(orig_ag),
                            "result_sha256": _sha256(b"# CORRUPTED\n"),
                            "backup_relpath": "AGENTS.md",
                        }
                    ],
                },
            )
            with self.assertRaises(h_int._EmergencyRecoverError) as ctx_mm:
                h_int._emergency_stdlib_system_recover(["--workspace", str(ws), "system-recover", "--patch-id", "P_SHORT"])
            self.assertEqual(ctx_mm.exception.code, "TIER3_RECOVERY_MANIFEST_MISMATCH")
            self.assertTrue(jpath.exists())

            # Pre-replace temp SHA mismatch fails cleanly before overwriting target and cleans temp file
            shutil.copy2(REPO_ROOT / "capabilities" / "SKILL_ROUTER.md", ws / "capabilities" / "SKILL_ROUTER.md")
            _write_bytes(ag_path, orig_ag)
            pre_manifest_sha = cm.compute_core_manifest_sha(cm.collect_tracked_core_files(ws))
            _write_bytes(bkp_dir / "AGENTS.md", orig_ag)
            _write_bytes(ag_path, b"# CORRUPTED\n")
            _write_json(
                jpath,
                {
                    "schema_version": 1,
                    "patch_id": "P_SHORT",
                    "pre_patch_manifest_sha256": pre_manifest_sha,
                    "post_patch_manifest_sha256": "0" * 64,
                    "backups_relpath": "shared/system_patches/backups/P_SHORT",
                    "changes": [
                        {
                            "target_relpath": "AGENTS.md",
                            "existed_before": True,
                            "base_sha256": _sha256(orig_ag),
                            "result_sha256": _sha256(b"# CORRUPTED\n"),
                            "backup_relpath": "AGENTS.md",
                        }
                    ],
                },
            )
            with mock.patch.object(h_int.hashlib, "sha256", wraps=hashlib.sha256) as m_sha:
                # Corrupt write via monkeypatched os.write writing wrong bytes of same length
                def _bad_write(fd: int, data: Any) -> int:
                    mv = memoryview(data)
                    return real_write(fd, b"X" * len(mv))

                with mock.patch.object(h_int.os, "write", side_effect=_bad_write):
                    with self.assertRaises(h_int._EmergencyRecoverError) as ctx_tsha:
                        h_int._emergency_stdlib_system_recover(["--workspace", str(ws), "system-recover", "--patch-id", "P_SHORT"])
                self.assertEqual(ctx_tsha.exception.code, "TIER3_TEMP_SHA_MISMATCH")
            self.assertEqual(ag_path.read_bytes(), b"# CORRUPTED\n")
            self.assertEqual(list(ag_path.parent.glob(".tmp.AGENTS.md.*")), [])

            # Finalize parity: live == post without applied receipt refuses blind rollback; with applied receipt finalizes cleanly
            _write_bytes(ag_path, orig_ag)
            _write_json(
                jpath,
                {
                    "schema_version": 1,
                    "patch_id": "P_SHORT",
                    "pre_patch_manifest_sha256": "1" * 64,
                    "post_patch_manifest_sha256": pre_manifest_sha,
                    "backups_relpath": "shared/system_patches/backups/P_SHORT",
                    "changes": [],
                },
            )
            with self.assertRaises(h_int._EmergencyRecoverError) as ctx_fin_req:
                h_int._emergency_stdlib_system_recover(["--workspace", str(ws), "system-recover", "--patch-id", "P_SHORT"])
            self.assertEqual(ctx_fin_req.exception.code, "TIER3_EMERGENCY_FINALIZE_REQUIRED")
            applied_p = ws / "shared" / "system_patches" / "applied" / "P_SHORT.json"
            _write_json(applied_p, {"schema_version": 1, "patch_id": "P_SHORT", "status": "APPLIED_VERIFIED"})
            res_fin = h_int._emergency_stdlib_system_recover(["--workspace", str(ws), "system-recover", "--patch-id", "P_SHORT"])
            self.assertEqual(res_fin["status"], "RECOVERED_FINALIZED")
            self.assertFalse(jpath.exists())

    def test_a2_2_authority_pin_and_a2_3_check_a51_feedback_queue_gate(self) -> None:
        # [A2-2] Pin worker authority_version in slice-window + mark-reviewed --authority-version
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0("SYNTH_WB1")
        reader_sha = _sha256((bdir / "Reader_CURRENT.txt").read_bytes())
        self._make_w4_a51_ready("SYNTH_WB1", bid, [1, 2, 3], raw0_sha, reader_sha)

        # Pre-slice MASTER_GLOSSARY update must appear directly in BATCH_GLOSSARY_slice.json + pin new authority_version
        mg_live_upd = bdir / "staging" / "pre_slice_mg.jsonl"
        _write_bytes(
            mg_live_upd,
            (json.dumps({
                "target": "MASTER_GLOSSARY.json",
                "delta_id": "DLT_PRE_SLICE_MG",
                "op": "add",
                "term": _make_master_term("T_PRE_SLICE", "林风", "Lâm Phong thượng phẩm", variants=["林公子"], category="entity.person", gender="male"),
            }) + "\n").encode("utf-8"),
        )
        rc_mg, out_mg, err_mg = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_WB1", "--batch", bid, "--deltas", str(mg_live_upd)])
        self.assertEqual(rc_mg, 0, (out_mg, err_mg))

        slice_dir = bdir / "staging" / "w4_pin"
        rc_sw, out_sw, err_sw = self.run_cli(
            "batch.py", ["slice-window", "--novel", "SYNTH_WB1", "--batch", bid, "--chapters", "1-3", "--mode", "w4-semantic", "--out-dir", str(slice_dir)]
        )
        self.assertEqual(rc_sw, 0, (out_sw, err_sw))
        self.assertEqual(out_sw["authority_version"], 2)
        slice_man = cm.read_json_file(slice_dir / "slice_manifest.json")
        self.assertEqual(slice_man["authority_version"], 2)
        bg_sliced = cm.read_json_file(slice_dir / "BATCH_GLOSSARY_slice.json")
        self.assertTrue(any(t.get("target") == "Lâm Phong thượng phẩm" for t in bg_sliced.get("terms", [])), bg_sliced)

        # Concurrent Tier-2 delta touches Ch 1 only (authority_version -> 3) while worker is reviewing v2 slice
        nk_delta = bdir / "staging" / "concurrent_nk.jsonl"
        _write_bytes(
            nk_delta,
            (json.dumps({
                "target": "NEGATIVE_KEEP.jsonl",
                "delta_id": "DLT_CONC_NK",
                "op": "add",
                "entry": {
                    "keep_id": "NK_CONC_1", "type": "usage_correct", "chapter_id": 1,
                    "source_exact": "linh khi", "coord_mode": "absolute_line", "anchor_ref": "L3",
                    "verdict_tag": "KEEP", "reason": "Concurrent guard", "scope": "chapter",
                    "provenance": "test", "unchanged_verified": True,
                },
            }) + "\n").encode("utf-8"),
        )
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_WB1", "--batch", bid, "--deltas", str(nk_delta)])[0], 0)

        # Invalid/future --authority-version rejected
        rc_iv0, out_iv0, _ = self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_WB1", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha, "--authority-version", "0"])
        self.assertEqual(rc_iv0, 2, out_iv0)
        self.assertEqual(out_iv0["code"], "INVALID_AUTHORITY_VERSION")
        rc_fut, out_fut, _ = self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_WB1", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha, "--authority-version", "99"])
        self.assertEqual(rc_fut, 5, out_fut)
        self.assertEqual(out_fut["code"], "AUTHORITY_VERSION_IN_FUTURE")

        # Worker pins authority_version=2 -> diff-master catches Ch 1 stale and advances unaffected Ch 2-3 to v3!
        rc_mr, out_mr, err_mr = self.run_cli(
            "batch.py", ["mark-reviewed", "--novel", "SYNTH_WB1", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha, "--authority-version", "2"]
        )
        self.assertEqual(rc_mr, 0, (out_mr, err_mr))
        self.assertEqual(out_mr["reviewed_authority_version"], 2)
        self.assertEqual(out_mr["live_authority_version"], 3)

        rc_a51_pre, out_a51_pre, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_WB1", "--batch", bid])
        self.assertEqual(rc_a51_pre, 3, out_a51_pre)
        self.assertTrue(any("A51_DIFF_MASTER_OUTDATED" in v for v in out_a51_pre["details"]["violations"]))

        rc_dm, out_dm, err_dm = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_WB1", "--batch", bid])
        self.assertEqual(rc_dm, 0, (out_dm, err_dm))
        self.assertIn("1", out_dm["marked_stale"])
        self.assertEqual(out_dm["advanced_unaffected"], [2, 3])

        # Re-review stale Ch 1 at live authority_version -> A51 passes
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_WB1", "--batch", bid, "--chapters", "1", "--input-sha", raw0_sha])[0], 0)
        rc_ok, out_ok, err_ok = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_WB1", "--batch", bid])
        self.assertEqual(rc_ok, 0, (out_ok, err_ok))

        # [A2-3] Deterministic 0 PENDING W4 feedback queue gate in check-a51 across BOTH batch & novel queues
        b_q = bdir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
        n_q = ndir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
        _write_bytes(b_q, (json.dumps({"id": "FB_W4_1", "target_stage": "W4", "status": "PENDING", "note": "check style"}) + "\n").encode("utf-8"))
        rc_fb1, out_fb1, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_WB1", "--batch", bid])
        self.assertEqual(rc_fb1, 3, out_fb1)
        self.assertTrue(any("A51_W4_FEEDBACK_PENDING:batch:FB_W4_1:PENDING" in v for v in out_fb1["details"]["violations"]))

        # Append-only DONE ack resolves batch queue; now put PENDING target_stage=W4 in novel queue
        _write_bytes(b_q, b_q.read_bytes() + (json.dumps({"id": "FB_W4_1", "status": "DONE", "note": "resolved"}) + "\n").encode("utf-8"))
        _write_bytes(n_q, (json.dumps({"id": "FB_NOVEL_1", "target_stage": "W4", "status": "PENDING"}) + "\n").encode("utf-8"))
        rc_fb2, out_fb2, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_WB1", "--batch", bid])
        self.assertEqual(rc_fb2, 3, out_fb2)
        self.assertTrue(any("A51_W4_FEEDBACK_PENDING:novel:FB_NOVEL_1:PENDING" in v for v in out_fb2["details"]["violations"]))

        # Corrupt / non-dict JSONL line fails closed
        _write_bytes(n_q, b"null\n")
        rc_fbc, out_fbc, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_WB1", "--batch", bid])
        self.assertEqual(rc_fbc, 3, out_fbc)
        self.assertTrue(any("A51_FEEDBACK_QUEUE_CORRUPT:novel:L1" in v for v in out_fbc["details"]["violations"]))

        # DEFERRED W4 item + PENDING W6 item allow check-a51 to PASS
        _write_bytes(
            n_q,
            (
                json.dumps({"id": "FB_NOVEL_1", "target_stage": "W4", "status": "DEFERRED"}) + "\n"
                + json.dumps({"id": "FB_W6_1", "target_stage": "W6", "status": "PENDING"}) + "\n"
            ).encode("utf-8"),
        )
        rc_fb_pass, out_fb_pass, err_fb_pass = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_WB1", "--batch", bid])
        self.assertEqual(rc_fb_pass, 0, (out_fb_pass, err_fb_pass))
        self.assertEqual(out_fb_pass["w4_feedback_queues_checked"], ["batch", "novel"])

    def test_windows_atomic_replace_transient_retry_and_permanent_fail_fast(self) -> None:
        from workflow.helpers import integrity as h_int

        def _make_win_err(exc_cls: type[OSError], winerr: int, msg: str) -> OSError:
            err = exc_cls(errno.EACCES if exc_cls is PermissionError else errno.EXDEV, msg)
            err.winerror = winerr  # type: ignore[attr-defined]
            return err

        target = self.ws / "transient_target.json"
        target.write_bytes(b'{"v": 0}\n')
        real_replace = cm.os.replace

        # 1. Transient WinError 32 & WinError 5 clearing after 2 retries succeeds cleanly (exact 0.025s sleeps)
        for winerr in (32, 5):
            calls = {"n": 0}
            sleeps: list[float] = []

            def _transient_replace(src: Any, dst: Any, _we: int = winerr) -> None:
                calls["n"] += 1
                if calls["n"] <= 2:
                    raise _make_win_err(PermissionError, _we, "transient sharing lock")
                real_replace(src, dst)

            payload = f'{{"v": {winerr}}}\n'.encode("utf-8")
            with (
                mock.patch.object(cm, "_is_windows_os", return_value=True),
                mock.patch.object(cm.os, "replace", side_effect=_transient_replace),
                mock.patch.object(cm.time, "sleep", side_effect=sleeps.append),
            ):
                sha = cm.atomic_write_bytes(target, payload)
            self.assertEqual(sha, _sha256(payload))
            self.assertEqual(target.read_bytes(), payload)
            self.assertEqual(calls["n"], 3)
            self.assertEqual(sleeps, [cm.WIN_REPLACE_RETRY_DELAY_SEC, cm.WIN_REPLACE_RETRY_DELAY_SEC])
            self.assertEqual(list(self.ws.glob(".transient_target.json.tmp.*")), [])

        # Standalone _stdlib_atomic_replace in integrity.py recovers from 2 transient WinError 32 failures
        emg_src = self.ws / "emg_src.tmp"
        emg_dst = self.ws / "emg_dst.txt"
        emg_src.write_bytes(b"recovered-ok\n")
        emg_dst.write_bytes(b"old\n")
        emg_calls = {"n": 0}
        emg_sleeps: list[float] = []

        def _emg_transient(src: Any, dst: Any) -> None:
            emg_calls["n"] += 1
            if emg_calls["n"] <= 2:
                raise _make_win_err(PermissionError, 32, "transient sharing lock")
            real_replace(src, dst)

        with (
            mock.patch.object(h_int, "_stdlib_is_windows_os", return_value=True),
            mock.patch.object(h_int.os, "replace", side_effect=_emg_transient),
            mock.patch.object(h_int.time, "sleep", side_effect=emg_sleeps.append),
        ):
            h_int._stdlib_atomic_replace(emg_src, emg_dst)
        self.assertEqual(emg_dst.read_bytes(), b"recovered-ok\n")
        self.assertEqual(emg_calls["n"], 3)
        self.assertEqual(emg_sleeps, [h_int._STDLIB_WIN_REPLACE_RETRY_DELAY_SEC] * 2)

        # 2. Hard lock held past retry budget raises ATOMIC_WRITE_ERROR (exit 6) and cleans temp file
        before_bytes = target.read_bytes()
        hard_calls = {"n": 0}
        hard_sleeps: list[float] = []

        def _always_locked(src: Any, dst: Any) -> None:
            hard_calls["n"] += 1
            raise _make_win_err(PermissionError, 32, "hard lock")

        with (
            mock.patch.object(cm, "_is_windows_os", return_value=True),
            mock.patch.object(cm.os, "replace", side_effect=_always_locked),
            mock.patch.object(cm.time, "sleep", side_effect=hard_sleeps.append),
        ):
            with self.assertRaises(cm.NWUError) as ctx_hard:
                cm.atomic_write_bytes(target, b'{"v": 999}\n')
        self.assertEqual(ctx_hard.exception.exit_code, cm.EXIT_IO)
        self.assertEqual(ctx_hard.exception.code, "ATOMIC_WRITE_ERROR")
        self.assertEqual(hard_calls["n"], cm.WIN_REPLACE_MAX_RETRIES + 1)
        self.assertEqual(hard_sleeps, [cm.WIN_REPLACE_RETRY_DELAY_SEC] * cm.WIN_REPLACE_MAX_RETRIES)
        self.assertEqual(target.read_bytes(), before_bytes)
        self.assertEqual(list(self.ws.glob(".transient_target.json.tmp.*")), [])

        # Emergency recovery cleans up .tmp file and raises _EmergencyRecoverError(6, "ATOMIC_WRITE_ERROR") when replace exhausts retries
        with tempfile.TemporaryDirectory(prefix="nwu_emg_rep_") as tmp_dir:
            ws_emg = Path(os.path.realpath(tmp_dir))
            self._seed_workspace(ws_emg, include_mini_test_helpers=True)
            ag_p = ws_emg / "AGENTS.md"
            orig_ag = ag_p.read_bytes()
            pre_sha = cm.compute_core_manifest_sha(cm.collect_tracked_core_files(ws_emg))
            bkp_d = ws_emg / "shared" / "system_patches" / "backups" / "P_REP"
            bkp_d.mkdir(parents=True, exist_ok=True)
            _write_bytes(bkp_d / "AGENTS.md", orig_ag)
            _write_bytes(ag_p, b"# BROKEN\n")
            jp = ws_emg / "shared" / "system_patches" / "pending" / ".tier3_swap_journal.json"
            _write_json(
                jp,
                {
                    "schema_version": 1,
                    "patch_id": "P_REP",
                    "pre_patch_manifest_sha256": pre_sha,
                    "post_patch_manifest_sha256": "0" * 64,
                    "backups_relpath": "shared/system_patches/backups/P_REP",
                    "changes": [
                        {
                            "target_relpath": "AGENTS.md",
                            "existed_before": True,
                            "base_sha256": _sha256(orig_ag),
                            "result_sha256": _sha256(b"# BROKEN\n"),
                            "backup_relpath": "AGENTS.md",
                        }
                    ],
                },
            )
            emg_hard_sleeps: list[float] = []
            with (
                mock.patch.object(h_int, "_stdlib_is_windows_os", return_value=True),
                mock.patch.object(h_int.os, "replace", side_effect=lambda s, d: (_ for _ in ()).throw(_make_win_err(PermissionError, 32, "hard lock"))),
                mock.patch.object(h_int.time, "sleep", side_effect=emg_hard_sleeps.append),
            ):
                with self.assertRaises(h_int._EmergencyRecoverError) as ctx_er:
                    h_int._emergency_stdlib_system_recover(["--workspace", str(ws_emg), "system-recover", "--patch-id", "P_REP"])
            self.assertEqual(ctx_er.exception.exit_code, 6)
            self.assertEqual(ctx_er.exception.code, "ATOMIC_WRITE_ERROR")
            self.assertEqual(emg_hard_sleeps, [h_int._STDLIB_WIN_REPLACE_RETRY_DELAY_SEC] * h_int._STDLIB_WIN_REPLACE_MAX_RETRIES)
            self.assertEqual(list(ws_emg.glob(".tmp.AGENTS.md.*")), [])

        # 3. Permanent / non-Windows denials fail fast with 0 sleeps (POSIX, non-5/32 winerror, file-vs-dir, read-only)
        posix_sleeps: list[float] = []
        posix_calls = {"n": 0}

        def _posix_perm(src: Any, dst: Any) -> None:
            posix_calls["n"] += 1
            raise _make_win_err(PermissionError, 32, "posix no retry")

        with (
            mock.patch.object(cm, "_is_windows_os", return_value=False),
            mock.patch.object(cm.os, "replace", side_effect=_posix_perm),
            mock.patch.object(cm.time, "sleep", side_effect=posix_sleeps.append),
        ):
            with self.assertRaises(cm.NWUError) as ctx_px:
                cm.atomic_write_bytes(target, b'{"v": "posix"}\n')
        self.assertEqual(ctx_px.exception.code, "ATOMIC_WRITE_ERROR")
        self.assertEqual(posix_calls["n"], 1)
        self.assertEqual(posix_sleeps, [])

        perm_sleeps: list[float] = []
        perm_calls = {"n": 0}

        def _non_retryable(src: Any, dst: Any) -> None:
            perm_calls["n"] += 1
            raise _make_win_err(OSError, 17, "cross-device")

        with (
            mock.patch.object(cm, "_is_windows_os", return_value=True),
            mock.patch.object(cm.os, "replace", side_effect=_non_retryable),
            mock.patch.object(cm.time, "sleep", side_effect=perm_sleeps.append),
        ):
            with self.assertRaises(cm.NWUError) as ctx_nr:
                cm.atomic_write_bytes(target, b'{"v": 17}\n')
        self.assertEqual(ctx_nr.exception.code, "ATOMIC_WRITE_ERROR")
        self.assertEqual(perm_calls["n"], 1)
        self.assertEqual(perm_sleeps, [])

        # File-vs-directory mismatch fails fast with 0 sleeps even on WinError 5
        dst_dir = self.ws / "conflict_dir_target"
        dst_dir.mkdir(exist_ok=True)
        fvd_sleeps: list[float] = []
        fvd_calls = {"n": 0}

        def _dir_mismatch(src: Any, dst: Any) -> None:
            fvd_calls["n"] += 1
            raise _make_win_err(PermissionError, 5, "file over dir")

        with (
            mock.patch.object(cm, "_is_windows_os", return_value=True),
            mock.patch.object(cm.os, "replace", side_effect=_dir_mismatch),
            mock.patch.object(cm.time, "sleep", side_effect=fvd_sleeps.append),
        ):
            with self.assertRaises(cm.NWUError) as ctx_fvd:
                cm.atomic_write_bytes(dst_dir, b"file-bytes\n")
        self.assertEqual(ctx_fvd.exception.code, "ATOMIC_WRITE_ERROR")
        self.assertEqual(fvd_calls["n"], 1)
        self.assertEqual(fvd_sleeps, [])

        if os.name == "nt":
            ro_target = self.ws / "readonly_target.txt"
            ro_target.write_bytes(b"immutable\n")
            os.chmod(ro_target, stat.S_IREAD)
            ro_sleeps: list[float] = []
            try:
                with mock.patch.object(cm.time, "sleep", side_effect=ro_sleeps.append):
                    with self.assertRaises(cm.NWUError) as ctx_ro:
                        cm.atomic_write_bytes(ro_target, b"overwrite\n")
                self.assertEqual(ctx_ro.exception.code, "ATOMIC_WRITE_ERROR")
                self.assertEqual(ro_sleeps, [], "Permanent FILE_ATTRIBUTE_READONLY must fail fast with 0 sleeps")
                self.assertEqual(ro_target.read_bytes(), b"immutable\n")
            finally:
                os.chmod(ro_target, stat.S_IWRITE | stat.S_IREAD)


class TestV102SelectiveUpgrades(HelperTestBase):
    """Regression coverage for v1.0.2: /new EXISTING_NOVEL_DISPATCH, hybrid mixins, Level-3 frozen exports, and EPUB polish."""

    def test_existing_novel_dispatch_never_overwrites_existing_profile(self) -> None:
        # 1. Invalid secondary_mixins on init-novel MUST fail fast with exit 2 and create nothing
        rc_bad, out_bad, _ = self.run_cli(
            "batch.py",
            [
                "init-novel",
                "--novel",
                "SYNTH_BAD_MIX",
                "--primary-genre",
                "xianxia_cultivation",
                "--secondary-mixin",
                "xianxia_cultivation",
            ],
        )
        self.assertEqual(rc_bad, 2, out_bad)
        self.assertEqual(out_bad["code"], "INVALID_NOVEL_PROFILE_INIT")
        self.assertFalse((self.ws / "novels" / "SYNTH_BAD_MIX").exists())

        # 2. --check-only on brand-new novel reports NEW_NOVEL with 0 writes
        rc_chk0, out_chk0, err_chk0 = self.run_cli("batch.py", ["init-novel", "--novel", "SYNTH_EXIST", "--check-only"])
        self.assertEqual(rc_chk0, 0, (out_chk0, err_chk0))
        self.assertEqual(out_chk0["triage"], "NEW_NOVEL")
        self.assertFalse((self.ws / "novels" / "SYNTH_EXIST").exists())

        # 3. Clean NEW_NOVEL initialization with 1 primary_genre + 2 secondary_mixins
        rc_new, out_new, err_new = self.run_cli(
            "batch.py",
            [
                "init-novel",
                "--novel",
                "SYNTH_EXIST",
                "--title",
                "Truyen Lai Synthetic",
                "--primary-genre",
                "xianxia_cultivation",
                "--secondary-mixin",
                "game_fanfic_system",
                "--secondary-mixin",
                "historical_scitech",
                "--post-w4-mode",
                "full_w5_w6",
                "--publish-format",
                "epub",
            ],
        )
        self.assertEqual(rc_new, 0, (out_new, err_new))
        self.assertEqual(out_new["triage"], "NEW_NOVEL")
        ndir = self.ws / "novels" / "SYNTH_EXIST"
        prof = cm.read_json_file(ndir / "NOVEL_PROFILE.json")
        self.assertEqual(prof["primary_genre"], "xianxia_cultivation")
        self.assertEqual(prof["secondary_mixins"], ["game_fanfic_system", "historical_scitech"])
        self.assertEqual(prof["export_profile"]["publish_format"], "epub")

        # Customize profile, canon style, and CHAPTER_MAP.csv (with posted=true up to chapter 2)
        prof["notes"] = "CUSTOM_CANON_KEEP_INTACT"
        _write_json(ndir / "NOVEL_PROFILE.json", prof)
        _write_bytes(ndir / "CANON_STYLE.md", b"# Custom Canon Style\nKeep exact bytes.\n")
        _write_bytes(
            ndir / "CHAPTER_MAP.csv",
            (
                "canonical_chapter,physical_index,logical_index,publish_index,edition_id,title,status,posted,posted_reader_relpath,chapter_byte_sha256,notes\n"
                f"1,1,1,1,default,Ch1,NORMAL,true,batches/C1_2/Reader_CURRENT.txt,{'a'*64},\n"
                f"2,2,2,2,default,Ch2,NORMAL,true,batches/C1_2/Reader_CURRENT.txt,{'b'*64},\n"
                "3,3,3,3,default,Ch3,NORMAL,false,,,\n"
            ).encode("utf-8"),
        )
        pre_shas = {
            fname: cm.sha256_file(ndir / fname)
            for fname in ("NOVEL_PROFILE.json", "CANON_STYLE.md", "MASTER_GLOSSARY.json", "CHAPTER_MAP.csv")
        }

        # 4. --check-only on existing novel returns EXISTING_NOVEL_DISPATCH with max_posted_chapter=2 and 3 routes
        rc_chk1, out_chk1, err_chk1 = self.run_cli("batch.py", ["init-novel", "--novel", "SYNTH_EXIST", "--check-only"])
        self.assertEqual(rc_chk1, 0, (out_chk1, err_chk1))
        self.assertEqual(out_chk1["triage"], "EXISTING_NOVEL_DISPATCH")
        self.assertEqual(out_chk1["max_posted_chapter"], 2)
        self.assertEqual(out_chk1["max_mapped_chapter"], 3)
        routes = [opt["route"] for opt in out_chk1["dispatch_options"]]
        self.assertEqual(routes, ["next_batch", "incremental_source", "w5_maintenance"])

        # 5. Attempting init-novel without --check-only (exact AND case-variant) MUST fail closed (exit 5) with 0 bytes changed
        for attempt_id in ("SYNTH_EXIST", "synth_exist"):
            rc_ov, out_ov, _ = self.run_cli(
                "batch.py",
                ["init-novel", "--novel", attempt_id, "--title", "OVERWRITE_ATTEMPT", "--primary-genre", "urban_modern_romance"],
            )
            self.assertEqual(rc_ov, 5, (attempt_id, out_ov))
            self.assertEqual(out_ov["code"], "EXISTING_NOVEL_DISPATCH")
            self.assertEqual(out_ov["details"]["max_posted_chapter"], 2)
        post_shas = {
            fname: cm.sha256_file(ndir / fname)
            for fname in ("NOVEL_PROFILE.json", "CANON_STYLE.md", "MASTER_GLOSSARY.json", "CHAPTER_MAP.csv")
        }
        self.assertEqual(post_shas, pre_shas, "EXISTING_NOVEL_DISPATCH must never overwrite existing novel files")

        # 6. Legacy user_config/registered_novels.json (using "novels" key) preserves existing IDs on --register-local
        uc_dir = self.ws / "user_config"
        uc_dir.mkdir(parents=True, exist_ok=True)
        _write_json(uc_dir / "registered_novels.json", {"novels": ["LEGACY_A"]})
        rc_reg, out_reg, err_reg = self.run_cli("batch.py", ["init-novel", "--novel", "SYNTH_REG2", "--register-local"])
        self.assertEqual(rc_reg, 0, (out_reg, err_reg))
        reg_after = cm.read_json_file(uc_dir / "registered_novels.json")
        self.assertEqual(reg_after.get("novels"), ["LEGACY_A", "SYNTH_REG2"])
        self.assertNotIn("registered_novels", reg_after)

    def test_level3_canon_revision_freezes_and_preserves_prior_exports(self) -> None:
        ndir = self.create_novel("SYNTH_L3")
        rc_s, out_s, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_L3", "--range", "1-2", "--session", "S_L3"])
        self.assertEqual(rc_s, 0, out_s)
        bid = out_s["batch_id"]
        bdir = ndir / "batches" / bid
        src_sha = _write_bytes(bdir / "SOURCE_CLEAN.txt", "第1章 一\n\n内容一。\n\n第2章 二\n\n内容二。\n".encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_L3", "--batch", bid, "--source", str(bdir / "SOURCE_CLEAN.txt")])[0], 0)
        bg_sha = _write_json(bdir / "BATCH_GLOSSARY.json", {"name": f"SYNTH_L3_{bid}", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []})
        st_sha = _write_bytes(bdir / "STYLE.yaml", b"translation: |-\n  - Giu van phong tu nhien.\n")
        master_sha = cm.sha256_file(ndir / "MASTER_GLOSSARY.json")
        del_dir = bdir / "deliveries" / "DEL_L3"
        rcpt_w2 = bdir / "deliveries" / "DEL_L3_receipt.json"
        dec_w2 = bdir / "staging" / "w2_decisions.json"
        _write_json(rcpt_w2, {"delivery_id": "DEL_L3", "novel_id": "SYNTH_L3", "edition_id": "ed_main", "batch_id": bid, "source_clean_sha": src_sha, "batch_glossary_sha": bg_sha, "style_yaml_sha": st_sha, "master_sha256": master_sha, "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
        _write_json(dec_w2, {"decisions": []})
        self.assertEqual(self.run_cli("integrity.py", ["verify-w2-delivery", "--novel", "SYNTH_L3", "--batch", bid, "--out-dir", str(del_dir), "--delivery-receipt", str(rcpt_w2), "--w2-decisions", str(dec_w2)])[0], 0)
        raw0_in = bdir / "staging" / "raw0 (Vietnamese).txt"
        _write_bytes(raw0_in, "Chương 1: Một\n\nĐoạn một.\n\nChương 2: Hai\n\nĐoạn hai.\n".encode("utf-8"))
        self.assertEqual(self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_L3", "--batch", bid, "--raw0", str(raw0_in), "--delivery-id", "DEL_L3"])[0], 0)
        bs_cur = cm.read_json_file(bdir / "BATCH_STATE.json")
        self._make_w4_a51_ready("SYNTH_L3", bid, [1, 2], bs_cur["raw0_sha"], bs_cur["reader_current_sha"])

        # Export v1 (NOT marked POSTED yet) + companion ZIP
        exp_v1 = bdir / "exports" / "exp_v1"
        exp_v1_zip = bdir / "exports" / "exp_v1.zip"
        rc_e1, out_e1, err_e1 = self.run_cli(
            "export.py",
            ["w5-export", "--novel", "SYNTH_L3", "--batch", bid, "--hako-range", "1-2", "--out-dir", str(exp_v1), "--out-zip", str(exp_v1_zip), "--maintenance-tier", "micro_fix"],
        )
        self.assertEqual(rc_e1, 0, (out_e1, err_e1))
        self.assertEqual(out_e1["maintenance_tier"], "micro_fix")
        v1_full_sha = cm.sha256_file(Path(out_e1["full_reader_path"]))
        v1_zip_sha = cm.sha256_file(exp_v1_zip)

        # Also export a standalone w5-zip bundle BEFORE freeze to verify w5-zip frozen survival & receipt guard
        legacy_zip = bdir / "exports" / "legacy_v1.zip"
        rc_lz, out_lz, err_lz = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", "SYNTH_L3", "--batch", bid, "--hako-range", "1-2", "--out-zip", str(legacy_zip)],
        )
        self.assertEqual(rc_lz, 0, (out_lz, err_lz))
        legacy_zip_sha = cm.sha256_file(legacy_zip)

        # Level 3 (Canon/Arc Revision) trying to overwrite exp_v1.zip MUST freeze exp_v1 + legacy_v1.zip & fail closed (exit 5)
        rc_blk_zip, out_blk_zip, _ = self.run_cli(
            "export.py",
            ["w5-export", "--novel", "SYNTH_L3", "--batch", bid, "--hako-range", "1-2", "--out-dir", str(bdir / "exports" / "exp_v2_blocked"), "--out-zip", str(exp_v1_zip), "--maintenance-tier", "canon_revision"],
        )
        self.assertEqual(rc_blk_zip, 5, out_blk_zip)
        self.assertEqual(out_blk_zip["code"], "FROZEN_EXPORT_IMMUTABLE")
        self.assertEqual(cm.sha256_file(exp_v1_zip), v1_zip_sha)
        self.assertTrue((exp_v1 / ".frozen_export.json").is_file())
        self.assertTrue((bdir / "exports" / ".frozen_exports.json").is_file())

        # Same-stem w5-zip targeting frozen receipt MUST fail closed with FROZEN_EXPORT_IMMUTABLE
        rc_blk_rcpt, out_blk_rcpt, _ = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", "SYNTH_L3", "--batch", bid, "--hako-range", "1-2", "--out-zip", str(bdir / "exports" / "legacy_v1.zip2")],
        )
        self.assertEqual(rc_blk_rcpt, 5, out_blk_rcpt)
        self.assertEqual(out_blk_rcpt["code"], "FROZEN_EXPORT_IMMUTABLE")

        # Attempting to export into frozen exp_v1 dir MUST also fail closed with FROZEN_EXPORT_IMMUTABLE
        rc_blk_dir, out_blk_dir, _ = self.run_cli(
            "export.py",
            ["w5-export", "--novel", "SYNTH_L3", "--batch", bid, "--hako-range", "1-2", "--out-dir", str(exp_v1)],
        )
        self.assertEqual(rc_blk_dir, 5, out_blk_dir)
        self.assertEqual(out_blk_dir["code"], "FROZEN_EXPORT_IMMUTABLE")

        # Exporting Level-3 revision into a fresh sibling directory exp_v2 succeeds while exp_v1 remains intact
        exp_v2 = bdir / "exports" / "exp_v2"
        rc_e2, out_e2, err_e2 = self.run_cli(
            "export.py",
            ["w5-export", "--novel", "SYNTH_L3", "--batch", bid, "--hako-range", "1-2", "--out-dir", str(exp_v2), "--maintenance-tier", "canon_revision"],
        )
        self.assertEqual(rc_e2, 0, (out_e2, err_e2))
        self.assertEqual(out_e2["maintenance_tier"], "canon_revision")
        self.assertEqual(cm.sha256_file(Path(out_e1["full_reader_path"])), v1_full_sha)

        # Close batch and run compact-history --prune-old-exports --apply -> frozen exp_v1, exp_v1.zip & legacy_v1.zip MUST survive intact!
        self.assertEqual(self.run_cli("batch.py", ["close", "--novel", "SYNTH_L3", "--batch", bid, "--session", "S_L3"])[0], 0)
        rc_ch, out_ch, err_ch = self.run_cli(
            "guarded_patch.py",
            ["compact-history", "--novel", "SYNTH_L3", "--prune-old-exports", "--apply"],
        )
        self.assertEqual(rc_ch, 0, (out_ch, err_ch))
        self.assertTrue(Path(out_e1["full_reader_path"]).is_file(), "Frozen Level-3 export folder must survive compact-history")
        self.assertEqual(cm.sha256_file(Path(out_e1["full_reader_path"])), v1_full_sha)
        self.assertTrue(exp_v1_zip.is_file(), "Frozen Level-3 export ZIP must survive compact-history")
        self.assertEqual(cm.sha256_file(exp_v1_zip), v1_zip_sha)
        self.assertTrue(legacy_zip.is_file(), "Frozen standalone w5-zip must survive compact-history")
        self.assertEqual(cm.sha256_file(legacy_zip), legacy_zip_sha)

        # Corrupt .frozen_exports.json MUST fail closed in compact-history --prune-old-exports (never silently prune)
        _write_bytes(bdir / "exports" / ".frozen_exports.json", b"{corrupt json")
        rc_cor, out_cor, _ = self.run_cli(
            "guarded_patch.py",
            ["compact-history", "--novel", "SYNTH_L3", "--prune-old-exports", "--apply"],
        )
        self.assertNotEqual(rc_cor, 0, out_cor)
        self.assertTrue(legacy_zip.is_file())

    def test_epub_scene_break_roundtrip_css_and_ncx(self) -> None:
        ndir = self.create_novel("SYNTH_EPUB")
        epub_in = self.ws / "scene_break_in.epub"
        buf_ep = io.BytesIO()
        with zipfile.ZipFile(buf_ep, "w") as zf:
            zf.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
            zf.writestr("OEBPS/content.opf", '<package><manifest><item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="c1"/></spine></package>')
            zf.writestr("OEBPS/ch1.xhtml", "<html><body><h1>第1章 转折</h1><p>第一段内容。</p><hr/><p>第二段内容。</p></body></html>")
        _write_bytes(epub_in, buf_ep.getvalue())

        ep_out = ndir / "SOURCE" / "ORIGINAL" / "scene_epub.txt"
        rc_ep, out_ep, err_ep = self.run_cli("batch.py", ["convert-source", "--input", str(epub_in), "--out", str(ep_out)])
        self.assertEqual(rc_ep, 0, (out_ep, err_ep))
        converted = ep_out.read_text(encoding="utf-8")
        self.assertIn("第一段内容。\n\n***\n\n第二段内容。", converted)

        # Verify EPUB export emits style.css, toc.ncx, nav.xhtml, and <hr class="scene-break" />
        rc_s, out_s, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_EPUB", "--range", "1-1", "--session", "S_EP"])
        self.assertEqual(rc_s, 0, out_s)
        bid = out_s["batch_id"]
        bdir = ndir / "batches" / bid
        src_sha = _write_bytes(bdir / "SOURCE_CLEAN.txt", converted.encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_EPUB", "--batch", bid, "--source", str(bdir / "SOURCE_CLEAN.txt")])[0], 0)
        bg_sha = _write_json(bdir / "BATCH_GLOSSARY.json", {"name": f"SYNTH_EPUB_{bid}", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []})
        st_sha = _write_bytes(bdir / "STYLE.yaml", b"translation: |-\n  - Giu van phong tu nhien.\n")
        master_sha = cm.sha256_file(ndir / "MASTER_GLOSSARY.json")
        del_dir = bdir / "deliveries" / "DEL_EP"
        rcpt_w2 = bdir / "deliveries" / "DEL_EP_receipt.json"
        dec_w2 = bdir / "staging" / "w2_decisions.json"
        _write_json(rcpt_w2, {"delivery_id": "DEL_EP", "novel_id": "SYNTH_EPUB", "edition_id": "ed_main", "batch_id": bid, "source_clean_sha": src_sha, "batch_glossary_sha": bg_sha, "style_yaml_sha": st_sha, "master_sha256": master_sha, "lineage_proven": True, "verified_pass": False, "w4_watchlist": []})
        _write_json(dec_w2, {"decisions": []})
        self.assertEqual(self.run_cli("integrity.py", ["verify-w2-delivery", "--novel", "SYNTH_EPUB", "--batch", bid, "--out-dir", str(del_dir), "--delivery-receipt", str(rcpt_w2), "--w2-decisions", str(dec_w2)])[0], 0)
        raw0_in = bdir / "staging" / "raw0 (Vietnamese).txt"
        _write_bytes(raw0_in, "Chương 1: Chuyển cảnh\n\nCảnh một mở ra.\n\n***\n\nCảnh hai nối tiếp.\n".encode("utf-8"))
        self.assertEqual(self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_EPUB", "--batch", bid, "--raw0", str(raw0_in), "--delivery-id", "DEL_EP"])[0], 0)
        bs_cur = cm.read_json_file(bdir / "BATCH_STATE.json")
        self._make_w4_a51_ready("SYNTH_EPUB", bid, [1], bs_cur["raw0_sha"], bs_cur["reader_current_sha"])

        exp_ep = bdir / "exports" / "exp_epub"
        rc_ex, out_ex, err_ex = self.run_cli(
            "export.py",
            ["w5-export", "--novel", "SYNTH_EPUB", "--batch", bid, "--hako-range", "1-1", "--out-dir", str(exp_ep), "--publish-format", "epub"],
        )
        self.assertEqual(rc_ex, 0, (out_ex, err_ex))
        epub_out = Path(out_ex["hako_path"])
        with zipfile.ZipFile(epub_out, "r") as zf:
            names = zf.namelist()
            self.assertEqual(names[0], "mimetype")
            self.assertEqual(zf.getinfo("mimetype").compress_type, zipfile.ZIP_STORED)
            self.assertIn("OEBPS/style.css", names)
            self.assertIn("OEBPS/toc.ncx", names)
            self.assertIn("OEBPS/nav.xhtml", names)
            css_txt = zf.read("OEBPS/style.css").decode("utf-8")
            self.assertIn("hr.scene-break", css_txt)
            ncx_root = ET.fromstring(zf.read("OEBPS/toc.ncx"))
            opf_root = ET.fromstring(zf.read("OEBPS/content.opf"))
            ncx_srcs = [el.attrib.get("src") for el in ncx_root.iter() if el.tag.endswith("content")]
            manifest_hrefs = {
                el.attrib["id"]: el.attrib["href"]
                for el in opf_root.iter()
                if el.tag.endswith("item") and "id" in el.attrib and "href" in el.attrib
            }
            spine_hrefs = [
                manifest_hrefs[el.attrib["idref"]]
                for el in opf_root.iter()
                if el.tag.endswith("itemref") and el.attrib.get("idref") in manifest_hrefs
            ]
            self.assertEqual(ncx_srcs, spine_hrefs)
            ch_xml = zf.read("OEBPS/ch_0001.xhtml").decode("utf-8")
            ET.fromstring(ch_xml.encode("utf-8"))
            self.assertIn('href="style.css"', ch_xml)
            self.assertIn('<hr class="scene-break" />', ch_xml)


class TestV103SelfPruningRolloverAndPunctRadar(HelperTestBase):
    """Regression coverage for NWU v1.0.3: >100 PENDING-safe rollover & CJK punct / empty-parens radar."""

    def test_issues_rollover_never_hides_unresolved_rows(self) -> None:
        ndir = self.create_novel("SYNTH_ROLL_ISS")
        rows: list[dict[str, str]] = []
        # 25 non-CLOSED rows (OPEN, IN_PROGRESS, DEFERRED, ERRATA) interleaved at the front + 90 CLOSED rows = 115 total
        statuses = ["OPEN", "IN_PROGRESS", "DEFERRED", "ERRATA"]
        for i in range(1, 26):
            rows.append({
                "issue_id": f"ISS_ACT_{i:03d}",
                "stage": "W4",
                "root_cause_type": "MISSING_RULE",
                "owner_job": "JOB2_TERMINOLOGY",
                "consumer": "MASTER_GLOSSARY.json",
                "status": statuses[(i - 1) % len(statuses)],
                "rule_or_guard_ref": "",
                "summary": f"Active unresolved item {i}",
                "created_at": "2026-12-01",
                "updated_at": "2026-12-01",
            })
        for i in range(1, 91):
            rows.append({
                "issue_id": f"ISS_CLS_{i:03d}",
                "stage": "W4",
                "root_cause_type": "BLIND_DETECTOR",
                "owner_job": "JOB3_REVIEW_ONLY",
                "consumer": "DOMAIN_ERRORS_AND_LORE.md",
                "status": "CLOSED",
                "rule_or_guard_ref": f"D02-R{i:03d}",
                "summary": f"Closed item {i}",
                "created_at": "2026-12-02",
                "updated_at": "2026-12-02",
            })
        _write_bytes(ndir / "ISSUES_AND_LESSONS.csv", cm.serialize_issues_lessons(rows))

        # Dry-run makes 0 mutations and plans rolling over exactly 15 oldest CLOSED rows
        rc_dry, out_dry, err_dry = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_ROLL_ISS"])
        self.assertEqual(rc_dry, 0, (out_dry, err_dry))
        self.assertEqual(len(out_dry["issues_rolled_over"]), 15)
        self.assertEqual(out_dry["issues_rolled_over"][0], "ISS_CLS_001")
        self.assertEqual(out_dry["issues_rolled_over"][-1], "ISS_CLS_015")
        self.assertFalse((ndir / "history" / "ISSUES_AND_LESSONS_ARCHIVE.csv").exists())
        self.assertEqual(len(cm.read_issues_lessons(ndir)), 115)

        # Active batch MUST block Tier-2 ISSUES_AND_LESSONS.csv rollover
        rc_s, out_s, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_ROLL_ISS", "--range", "1-1", "--session", "S_RI"])
        self.assertEqual(rc_s, 0, out_s)
        rc_blk, out_blk, _ = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_ROLL_ISS", "--apply"])
        self.assertEqual(rc_blk, 0, out_blk)
        self.assertEqual(out_blk["issues_rolled_over"], [])
        self.assertEqual(len(cm.read_issues_lessons(ndir)), 115)
        self.assertEqual(self.run_cli("batch.py", ["close", "--novel", "SYNTH_ROLL_ISS", "--batch", out_s["batch_id"], "--session", "S_RI", "--force-abandon"])[0], 0)

        # Apply rollover once quiescent: keeps 100 rows (all 25 unresolved + 75 newest CLOSED), archives 15 oldest CLOSED
        rc_app, out_app, err_app = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_ROLL_ISS", "--apply"])
        self.assertEqual(rc_app, 0, (out_app, err_app))
        self.assertEqual(len(out_app["issues_rolled_over"]), 15)
        kept = cm.read_issues_lessons(ndir)
        self.assertEqual(len(kept), 100)
        kept_ids = {r["issue_id"] for r in kept}
        for i in range(1, 26):
            self.assertIn(f"ISS_ACT_{i:03d}", kept_ids)
        self.assertNotIn("ISS_CLS_001", kept_ids)
        self.assertIn("ISS_CLS_016", kept_ids)
        import csv as csv_mod
        from workflow.tests import validate_schemas as vs_mod
        arc_text = (ndir / "history" / "ISSUES_AND_LESSONS_ARCHIVE.csv").read_text(encoding="utf-8")
        self.assertEqual(vs_mod.validate_issues_lessons_csv(arc_text), [])
        arc_rows = list(csv_mod.DictReader(io.StringIO(arc_text, newline="")))
        self.assertEqual([r["issue_id"] for r in arc_rows], [f"ISS_CLS_{i:03d}" for i in range(1, 16)])

        # Rollover delta explicitly rejects destructive rollback with ROLLOVER_NOT_ROLLBACKABLE (exit 3)
        roll_deltas = sorted((ndir / "history" / "deltas").glob("ROLL_*.json"))
        self.assertEqual(len(roll_deltas), 1)
        rc_rb, out_rb, _ = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_ROLL_ISS", "--delta-id", roll_deltas[0].stem])
        self.assertEqual(rc_rb, 3, out_rb)
        self.assertEqual(out_rb["code"], "ROLLOVER_NOT_ROLLBACKABLE")

        # 105 unresolved OPEN/DEFERRED rows -> rolls over 0 rows (never hides unresolved items)
        all_open = [
            {
                "issue_id": f"ISS_OPEN_{i:03d}",
                "stage": "W5",
                "root_cause_type": "MISSING_RULE",
                "owner_job": "JOB1_SOURCE",
                "consumer": "NOVEL_PROFILE.json",
                "status": "OPEN" if i % 2 == 0 else "DEFERRED",
                "rule_or_guard_ref": "",
                "summary": f"Unresolved {i}",
                "created_at": "2026-12-03",
                "updated_at": "2026-12-03",
            }
            for i in range(1, 106)
        ]
        _write_bytes(ndir / "ISSUES_AND_LESSONS.csv", cm.serialize_issues_lessons(all_open))
        rc_none, out_none, _ = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_ROLL_ISS", "--apply"])
        self.assertEqual(rc_none, 0, out_none)
        self.assertEqual(out_none["issues_rolled_over"], [])
        self.assertEqual(len(cm.read_issues_lessons(ndir)), 105)

    def test_feedback_queue_rollover_pins_pending_deferred_and_corrupt(self) -> None:
        ndir = self.create_novel("SYNTH_ROLL_FB")
        nq = ndir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
        lines: list[str] = []
        # 5 PENDING items + 5 DEFERRED items at the very front (MUST stay pinned!)
        for i in range(1, 6):
            lines.append(json.dumps({"id": f"FB_PEND_{i}", "target_stage": "W6", "status": "PENDING"}))
        for i in range(1, 6):
            lines.append(json.dumps({"id": f"FB_DEF_{i}", "target_stage": "W6", "status": "DEFERRED"}))
        # 5 append-ack chains (PENDING -> DONE) + 95 DONE / NO_PROMOTION = 110 logical items total
        for i in range(1, 6):
            lines.append(json.dumps({"id": f"FB_ACK_{i}", "target_stage": "W4", "status": "PENDING"}))
            lines.append(json.dumps({"id": f"FB_ACK_{i}", "status": "DONE"}))
        for i in range(1, 96):
            st = "DONE" if i % 2 == 0 else "NO_PROMOTION"
            lines.append(json.dumps({"id": f"FB_TERM_{i:03d}", "target_stage": "W6", "status": st}))
        _write_bytes(nq, ("\n".join(lines) + "\n").encode("utf-8"))

        # Dry-run checks count without writing
        rc_dry, out_dry, err_dry = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_ROLL_FB"])
        self.assertEqual(rc_dry, 0, (out_dry, err_dry))
        self.assertEqual(len(out_dry["feedback_items_rolled_over"]), 10)
        self.assertFalse((ndir / "history" / "WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl").exists())

        # Apply: rolls over 10 oldest terminal items (FB_ACK_1..5 + FB_TERM_001..005), keeping ALL PENDING & DEFERRED
        rc_app, out_app, err_app = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_ROLL_FB", "--apply"])
        self.assertEqual(rc_app, 0, (out_app, err_app))
        self.assertEqual(len(out_app["feedback_items_rolled_over"]), 10)
        active_objs = [json.loads(ln) for ln in nq.read_text(encoding="utf-8").splitlines() if ln.strip()]
        active_ids = {o["id"] for o in active_objs}
        for i in range(1, 6):
            self.assertIn(f"FB_PEND_{i}", active_ids)
            self.assertIn(f"FB_DEF_{i}", active_ids)
            self.assertNotIn(f"FB_ACK_{i}", active_ids)
        self.assertEqual(len(active_ids), 100)
        arc_objs = [json.loads(ln) for ln in (ndir / "history" / "WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
        # 5 append-ack chains (2 lines each = 10 lines) + 5 single-line terminal items = 15 lines
        self.assertEqual(len(arc_objs), 15)

        # Corrupt JSONL line (>100 lines) MUST fail closed untouched (0 rolled over)
        corrupt_lines = [json.dumps({"id": f"FB_C_{i:03d}", "target_stage": "W6", "status": "DONE"}) for i in range(1, 106)]
        corrupt_lines.append("{not valid json")
        raw_corrupt = ("\n".join(corrupt_lines) + "\n").encode("utf-8")
        _write_bytes(nq, raw_corrupt)
        rc_c, out_c, _ = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_ROLL_FB", "--apply"])
        self.assertEqual(rc_c, 0, out_c)
        self.assertEqual(out_c["feedback_items_rolled_over"], [])
        self.assertEqual(nq.read_bytes(), raw_corrupt)

    def test_radar_detects_fullwidth_cjk_punct_and_empty_parens_respecting_negative_keep(self) -> None:
        ndir = self.create_novel("SYNTH_PUNCT")
        rc_s, out_s, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_PUNCT", "--range", "1-1", "--session", "S_P"])
        self.assertEqual(rc_s, 0, out_s)
        bid = out_s["batch_id"]
        bdir = ndir / "batches" / bid
        src_b = "第1章 测试\n\n「？」他说。\n\n真厉害！\n\n江湖经验。\n\n保留？\n".encode("utf-8")
        rdr_b = (
            "Chương 1: Kiểm thử\n\n"
            "「？」Hắn nói.\n\n"
            "Lợi hại thật！\n\n"
            "Kinh nghiệm giang hồ ()\n\n"
            "Giữ nguyên？\n"
        ).encode("utf-8")
        src_sha = _write_bytes(bdir / "SOURCE_CLEAN.txt", src_b)
        rdr_sha = _write_bytes(bdir / "Reader_CURRENT.txt", rdr_b)
        _write_bytes(bdir / "RAW0.txt", rdr_b)
        bg_sha = _write_json(bdir / "BATCH_GLOSSARY.json", {"name": "P", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []})
        bs = cm.read_json_file(bdir / "BATCH_STATE.json")
        dummy_sha = "0" * 64
        bs.update({
            "source_clean_sha": src_sha,
            "raw0_sha": rdr_sha,
            "reader_current_sha": rdr_sha,
            "batch_glossary_sha": bg_sha,
            "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"),
            "lineage_proven": True,
            "delivery_id": "DEL_PUNCT",
            "style_yaml_sha": dummy_sha,
            "style_yaml_sha_at_raw0": dummy_sha,
        })
        _write_json(bdir / "BATCH_STATE.json", bs)
        # Protect line "Giữ nguyên？" via NEGATIVE_KEEP.jsonl
        _write_bytes(
            ndir / "NEGATIVE_KEEP.jsonl",
            (json.dumps({
                "keep_id": "NK_PUNCT_1",
                "type": "intentional_fragment",
                "chapter_id": 1,
                "source_exact": "Giữ nguyên？",
                "coord_mode": "anchor_quote",
                "anchor_ref": "Giữ nguyên？",
                "verdict_tag": "KEEP_INTENTIONAL_PUNCT",
                "reason": "Intentional test guard",
                "scope": "line",
                "provenance": "W4_ADJUDICATION_C001",
                "unchanged_verified": True,
            }, ensure_ascii=False) + "\n").encode("utf-8"),
        )
        out_r = bdir / "staging" / "radar.jsonl"
        rc_r, res_r, err_r = self.run_cli("radar.py", ["scan", "--novel", "SYNTH_PUNCT", "--batch", bid, "--out", str(out_r)])
        self.assertEqual(rc_r, 0, (res_r, err_r))
        hits = [json.loads(ln) for ln in out_r.read_text(encoding="utf-8").splitlines() if ln.strip()]
        bp_markers = [m for h in hits if h["kind"] == "broken_placeholder" for m in h["detail"]["markers"]]
        self.assertIn("fullwidth_cjk_punct:？", bp_markers)
        self.assertIn("fullwidth_cjk_punct:！", bp_markers)
        self.assertIn("empty_parens_artifact:()", bp_markers)
        # Protected line "Giữ nguyên？" must NOT emit broken_placeholder
        protected_hits = [h for h in hits if h["kind"] == "broken_placeholder" and "Giữ nguyên？" in h["detail"].get("line_text", "")]
        self.assertEqual(protected_hits, [])

    def test_v103_qa_remediation_rollover_chains_archive_guards_and_partial_keep(self) -> None:
        # 1. Shared multi-stage ack chain MUST NOT split; anonymous id:null vs real "L1" fails closed; CRLF + U+FFFD + corrupt archive
        ndir = self.create_novel("SYNTH_V103_REM")
        nq = ndir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
        chain_lines = [
            json.dumps({"id": "A", "target_stage": "W4", "status": "DONE"}) + "\r\n",
            "\r\n",
            json.dumps({"id": "X", "target_stage": "W4", "status": "PENDING"}) + "\r\n",
            json.dumps({"id": "X", "target_stage": "W6", "status": "PENDING"}) + "\r\n",
            json.dumps({"id": "X", "status": "DONE"}) + "\r\n",
        ] + [
            json.dumps({"id": f"T_{i:03d}", "target_stage": "W6", "status": "DONE"}) + "\r\n"
            for i in range(1, 100)
        ]  # 102 logical keys: excess=2; A (size 1) fits, X component (size 2) does NOT fit in remaining 1 slot!
        _write_bytes(nq, "".join(chain_lines).encode("utf-8"))
        rc_ch, out_ch, err_ch = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_V103_REM", "--apply"])
        self.assertEqual(rc_ch, 0, (out_ch, err_ch))
        # A (1) + T_001 (1) rolled over; ALL 3 lines of X MUST remain intact in live queue (zero split!)
        self.assertEqual(out_ch["feedback_items_rolled_over"], ["novel:W4:A", "novel:W6:T_001"])
        live_raw = nq.read_bytes()
        self.assertTrue(live_raw.startswith(b"\r\n"))  # Preserves CRLF & leading blank line after A archived
        self.assertIn(b"}\r\n{", live_raw)
        live_objs = [json.loads(ln) for ln in live_raw.decode("utf-8").splitlines() if ln.strip()]
        x_live = [o for o in live_objs if o.get("id") == "X"]
        self.assertEqual(len(x_live), 3)
        arc_path = ndir / "history" / "WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl"
        arc_raw = arc_path.read_bytes()
        self.assertIn(b"\r\n", arc_raw)
        arc_ids = [json.loads(ln)["id"] for ln in arc_raw.decode("utf-8").splitlines() if ln.strip()]
        self.assertEqual(arc_ids, ["A", "T_001"])

        # Corrupt existing feedback archive -> exit 2 INVALID_FEEDBACK_ARCHIVE, live queue untouched
        _write_bytes(arc_path, b"{invalid\n")
        more_lines = [json.dumps({"id": f"M_{i:03d}", "target_stage": "W6", "status": "DONE"}) for i in range(1, 105)]
        more_raw = ("\n".join(more_lines) + "\n").encode("utf-8")
        _write_bytes(nq, more_raw)
        rc_ba, out_ba, _ = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_V103_REM", "--apply"])
        self.assertEqual(rc_ba, 6, out_ba)
        self.assertEqual(out_ba["code"], "INVALID_FEEDBACK_ARCHIVE")
        self.assertEqual(nq.read_bytes(), more_raw)
        arc_path.unlink()

        # Anonymous id:null colliding with real id:"L1" -> fail-closed zero rollover
        anon_lines = [
            json.dumps({"id": None, "target_stage": "W4", "status": "PENDING"}),
            json.dumps({"id": "L1", "target_stage": "W4", "status": "DONE"}),
        ] + [json.dumps({"id": f"Z_{i:03d}", "target_stage": "W6", "status": "DONE"}) for i in range(1, 103)]
        anon_raw = ("\n".join(anon_lines) + "\n").encode("utf-8")
        _write_bytes(nq, anon_raw)
        rc_an, out_an, _ = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_V103_REM", "--apply"])
        self.assertEqual(rc_an, 0, out_an)
        self.assertEqual(out_an["feedback_items_rolled_over"], [])
        self.assertEqual(nq.read_bytes(), anon_raw)
        # Also verify integrity.py check-a51 typed-key isolation keeps anonymous L1 W4/PENDING flagged!
        rc_sa, out_sa, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_V103_REM", "--range", "10-10", "--session", "S_A51"])
        self.assertEqual(rc_sa, 0, out_sa)
        bdir_a51 = ndir / "batches" / out_sa["batch_id"]
        _write_bytes(bdir_a51 / "QA_LEDGER.jsonl", b"")
        _write_bytes(bdir_a51 / "Reader_CURRENT.txt", b"Chuong 1\n")
        _rc_a51, out_a51, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_V103_REM", "--batch", out_sa["batch_id"]])
        viols = out_a51.get("violations") or (out_a51.get("details") or {}).get("violations") or []
        self.assertTrue(any("A51_W4_FEEDBACK_PENDING:novel:L1:PENDING" in str(v) for v in viols), out_a51)
        self.assertEqual(self.run_cli("batch.py", ["close", "--novel", "SYNTH_V103_REM", "--batch", out_sa["batch_id"], "--session", "S_A51", "--force-abandon"])[0], 0)

        # U+FFFD inside valid JSON string -> fail-closed zero rollover
        fffd_lines = [json.dumps({"id": "BAD_CHAR", "target_stage": "W6", "status": "DONE", "note": "a\ufffdb"}, ensure_ascii=False)] + [
            json.dumps({"id": f"U_{i:03d}", "target_stage": "W6", "status": "DONE"}) for i in range(1, 104)
        ]
        fffd_raw = ("\n".join(fffd_lines) + "\n").encode("utf-8")
        _write_bytes(nq, fffd_raw)
        rc_ff, out_ff, _ = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_V103_REM", "--apply"])
        self.assertEqual(rc_ff, 0, out_ff)
        self.assertEqual(out_ff["feedback_items_rolled_over"], [])
        nq.unlink()

        # 2. CSV oldest created_at ordering, DUPLICATE_ARCHIVED_ISSUE_ID on commit-deltas & rollback delete,
        #    --keep-recent 1 slot preservation across tier2_rollover, and directory archive rejection
        def _iss(iid: str, cdate: str, status: str = "CLOSED", ref: str = "D01") -> dict[str, str]:
            return {
                "issue_id": iid,
                "stage": "W4",
                "root_cause_type": "BLIND_DETECTOR",
                "owner_job": "JOB3_REVIEW_ONLY",
                "consumer": "DOMAIN_ERRORS_AND_LORE.md",
                "status": status,
                "rule_or_guard_ref": ref,
                "summary": f"Issue {iid}",
                "created_at": cdate,
                "updated_at": cdate,
            }

        # Start batch, commit delta A adding & delta B deleting ISS_OLD so we can test rollback delete conflict later
        rc_s, out_s, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_V103_REM", "--range", "2-2", "--session", "S_R"])
        self.assertEqual(rc_s, 0, out_s)
        bid = out_s["batch_id"]
        bdir = ndir / "batches" / bid
        d_add = bdir / "staging" / "d_add.jsonl"
        old_row = _iss("ISS_OLD", "2026-01-01")
        _write_bytes(d_add, (json.dumps({"target": "ISSUES_AND_LESSONS.csv", "op": "add", "row": old_row}) + "\n").encode("utf-8"))
        rc_c1, out_c1, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_V103_REM", "--batch", bid, "--deltas", str(d_add)])
        self.assertEqual(rc_c1, 0, out_c1)
        d_del = bdir / "staging" / "d_del.jsonl"
        _write_bytes(d_del, (json.dumps({"target": "ISSUES_AND_LESSONS.csv", "op": "delete", "issue_id": "ISS_OLD", "expected_before": old_row}) + "\n").encode("utf-8"))
        rc_c2, out_c2, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_V103_REM", "--batch", bid, "--deltas", str(d_del)])
        self.assertEqual(rc_c2, 0, out_c2)
        del_delta_id = out_c2["delta_id"]
        self.assertEqual(self.run_cli("batch.py", ["close", "--novel", "SYNTH_V103_REM", "--batch", bid, "--session", "S_R", "--force-abandon"])[0], 0)

        # Seed 102 CLOSED rows with NEWER date first and ISS_OLD ("2026-01-01") last!
        csv_rows = [_iss(f"ISS_NEW_{i:03d}", "2026-12-05") for i in range(1, 102)] + [old_row]
        _write_bytes(ndir / "ISSUES_AND_LESSONS.csv", cm.serialize_issues_lessons(csv_rows))
        # Directory at archive path -> exit 2 INVALID_ISSUES_ARCHIVE on dry-run
        iss_arc_dir = ndir / "history" / "ISSUES_AND_LESSONS_ARCHIVE.csv"
        iss_arc_dir.mkdir(parents=True, exist_ok=True)
        rc_dir, out_dir, _ = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_V103_REM"])
        self.assertEqual(rc_dir, 6, out_dir)
        self.assertEqual(out_dir["code"], "INVALID_ISSUES_ARCHIVE")
        iss_arc_dir.rmdir()

        # Apply rollover: ISS_OLD (2026-01-01) MUST roll over BEFORE ISS_NEW_001 (2026-12-05)!
        rc_ra, out_ra, err_ra = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_V103_REM", "--keep-recent", "1", "--apply"])
        self.assertEqual(rc_ra, 0, (out_ra, err_ra))
        self.assertEqual(out_ra["issues_rolled_over"], ["ISS_OLD", "ISS_NEW_001"])
        # Second compact --keep-recent 1 MUST NOT evict del_delta_id's snapshot because tier2_rollover doesn't consume a slot!
        rc_ra2, out_ra2, _ = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_V103_REM", "--keep-recent", "1", "--apply"])
        self.assertEqual(rc_ra2, 0, out_ra2)
        self.assertNotIn(del_delta_id, out_ra2["deltas_compacted"])
        del_doc = cm.read_json_file(ndir / "history" / "deltas" / f"{del_delta_id}.json")
        self.assertTrue(bool(del_doc.get("file_before_snapshots")))

        # Rollback of delete delta MUST fail closed with DUPLICATE_ARCHIVED_ISSUE_ID (exit 5)
        rc_rbd, out_rbd, _ = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_V103_REM", "--delta-id", del_delta_id])
        self.assertEqual(rc_rbd, 5, out_rbd)
        self.assertEqual(out_rbd["code"], "DUPLICATE_ARCHIVED_ISSUE_ID")

        # commit-deltas re-adding case-variant "iss_old" MUST fail closed with DUPLICATE_ARCHIVED_ISSUE_ID (exit 5)
        rc_s2, out_s2, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_V103_REM", "--range", "3-3", "--session", "S_R2"])
        self.assertEqual(rc_s2, 0, out_s2)
        bid2 = out_s2["batch_id"]
        d_re = ndir / "batches" / bid2 / "staging" / "d_re.jsonl"
        _write_bytes(d_re, (json.dumps({"target": "ISSUES_AND_LESSONS.csv", "op": "add", "row": _iss("iss_old", "2026-12-07", "OPEN", "")}) + "\n").encode("utf-8"))
        rc_re, out_re, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_V103_REM", "--batch", bid2, "--deltas", str(d_re)])
        self.assertEqual(rc_re, 5, out_re)
        self.assertEqual(out_re["code"], "DUPLICATE_ARCHIVED_ISSUE_ID")

        # diff-master cleanly traverses tier2_rollover with zero gap/stale!
        bs2_p = ndir / "batches" / bid2 / "BATCH_STATE.json"
        bs2 = cm.read_json_file(bs2_p)
        bs2["chapters"]["3"]["reviewed_authority_version"] = 1
        _write_json(bs2_p, bs2)
        rc_dm, out_dm, err_dm = self.run_cli("batch.py", ["diff-master", "--novel", "SYNTH_V103_REM", "--batch", bid2])
        self.assertEqual(rc_dm, 0, (out_dm, err_dm))
        self.assertEqual(out_dm["marked_stale"], {})
        self.assertEqual(self.run_cli("batch.py", ["close", "--novel", "SYNTH_V103_REM", "--batch", bid2, "--session", "S_R2", "--force-abandon"])[0], 0)

        # 3. Radar partial NEGATIVE_KEEP on "Giữ nguyên？！" (only "Giữ nguyên？" kept) + Unicode fn "λ()" skipped
        rc_sp, out_sp, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_V103_REM", "--range", "1-1", "--session", "S_RP"])
        self.assertEqual(rc_sp, 0, out_sp)
        bidp = out_sp["batch_id"]
        bdirp = ndir / "batches" / bidp
        src_p = "第1章 测试\n\n保留？！\n\n公式。\n".encode("utf-8")
        rdr_p = "Chương 1: Kiểm thử\n\nGiữ nguyên？！\n\nHàm λ() hợp lệ.\n".encode("utf-8")
        src_psha = _write_bytes(bdirp / "SOURCE_CLEAN.txt", src_p)
        rdr_psha = _write_bytes(bdirp / "Reader_CURRENT.txt", rdr_p)
        _write_bytes(bdirp / "RAW0.txt", rdr_p)
        bg_psha = _write_json(bdirp / "BATCH_GLOSSARY.json", {"name": "P", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []})
        bsp = cm.read_json_file(bdirp / "BATCH_STATE.json")
        bsp.update({
            "source_clean_sha": src_psha,
            "raw0_sha": rdr_psha,
            "reader_current_sha": rdr_psha,
            "batch_glossary_sha": bg_psha,
            "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"),
            "lineage_proven": True,
            "delivery_id": "DEL_P2",
            "style_yaml_sha": "0" * 64,
            "style_yaml_sha_at_raw0": "0" * 64,
        })
        _write_json(bdirp / "BATCH_STATE.json", bsp)
        _write_bytes(
            ndir / "NEGATIVE_KEEP.jsonl",
            (json.dumps({
                "keep_id": "NK_PARTIAL_1",
                "type": "intentional_fragment",
                "chapter_id": 1,
                "source_exact": "Giữ nguyên？",
                "coord_mode": "anchor_quote",
                "anchor_ref": "Giữ nguyên？",
                "verdict_tag": "KEEP_INTENTIONAL_PUNCT",
                "reason": "Partial span test",
                "scope": "line",
                "provenance": "W4_ADJUDICATION_C001",
                "unchanged_verified": True,
            }, ensure_ascii=False) + "\n").encode("utf-8"),
        )
        out_rp = bdirp / "staging" / "radar_partial.jsonl"
        rc_rp, res_rp, err_rp = self.run_cli("radar.py", ["scan", "--novel", "SYNTH_V103_REM", "--batch", bidp, "--out", str(out_rp)])
        self.assertEqual(rc_rp, 0, (res_rp, err_rp))
        phits = [json.loads(ln) for ln in out_rp.read_text(encoding="utf-8").splitlines() if ln.strip()]
        pmarkers = [m for h in phits if h["kind"] == "broken_placeholder" for m in h["detail"]["markers"]]
        self.assertIn("fullwidth_cjk_punct:！", pmarkers)
        self.assertNotIn("fullwidth_cjk_punct:？", pmarkers)
        self.assertFalse(any(m.startswith("empty_parens_artifact") for m in pmarkers), pmarkers)
        self.assertEqual(self.run_cli("batch.py", ["close", "--novel", "SYNTH_V103_REM", "--batch", bidp, "--session", "S_RP", "--force-abandon"])[0], 0)

        # 4. Closed-batch feedback queue rollover alongside --prune-closed-staging (missing bdir/history created cleanly)
        shutil.rmtree(bdirp / "history", ignore_errors=True)
        bq = bdirp / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
        bq_lines = [json.dumps({"id": f"BQ_{i:03d}", "target_stage": "W4", "status": "DONE"}) for i in range(1, 103)]
        _write_bytes(bq, ("\n".join(bq_lines) + "\n").encode("utf-8"))
        rc_bq, out_bq, err_bq = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_V103_REM", "--prune-closed-staging", "--apply"])
        self.assertEqual(rc_bq, 0, (out_bq, err_bq))
        self.assertEqual(out_bq["feedback_items_rolled_over"], [f"batch:{bidp}:W4:BQ_001", f"batch:{bidp}:W4:BQ_002"])
        self.assertTrue((bdirp / "history" / "WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl").is_file())
        self.assertTrue(bq.is_file())

    def test_prerelease_cross_os_and_core_hardening_regressions(self) -> None:
        """Regression proofs for pre-release cross-OS, zero-write probe, DOCX dedup, W2 ZIP & scope guards."""
        import ast

        # 1. _common.py guards `from ctypes import wintypes` inside `if os.name == "nt":` (no Linux/macOS import crash)
        tree = ast.parse((REPO_ROOT / "workflow" / "helpers" / "_common.py").read_text(encoding="utf-8"))
        top_wintypes = [
            node for node in tree.body
            if isinstance(node, ast.ImportFrom) and node.module == "ctypes" and any(a.name == "wintypes" for a in node.names)
        ]
        self.assertEqual(top_wintypes, [])

        # macOS ps fallback parses lstart into integer epoch when /proc is absent (safe on Windows Py 3.11 without mutating os.name)
        fake_ps = mock.Mock(returncode=0, stdout="Mon Dec  7 12:00:00 2026\n")
        with (
            mock.patch.object(cm.sys, "platform", "darwin"),
            mock.patch.object(cm.os, "kill", return_value=None),
            mock.patch("pathlib.Path.read_text", side_effect=OSError("no proc")),
            mock.patch("subprocess.run", return_value=fake_ps),
        ):
            ticks = cm._get_posix_process_start_time_ticks(4242)
            self.assertIsInstance(ticks, int)
            self.assertGreater(ticks, 0)

        # 2. True zero-write probe-source & init-novel --check-only leave zero lock/lease files
        sys_dir = self.ws / "shared" / "system_patches"
        for rt in (
            cm._active_helpers_path(self.ws),
            cm._system_lock_path(self.ws),
            sys_dir / cm.ACTIVE_HELPERS_FILE,
            sys_dir / cm.SYSTEM_LOCK_FILE,
        ):
            if rt.exists():
                rt.unlink()
        sample_src = self.ws / "novels" / "_template" / "_tmp_probe.txt"
        _write_bytes(sample_src, "第1章 开端\n\n测试正文。\n".encode("utf-8"))
        try:
            rc_p, out_p, err_p = self.run_cli("batch.py", ["probe-source", "--source", str(sample_src)])
            self.assertEqual(rc_p, 0, (out_p, err_p))
            rc_c, out_c, err_c = self.run_cli("batch.py", ["init-novel", "--novel", "SYNTH_ZERO_WRITE", "--check-only"])
            self.assertEqual(rc_c, 0, (out_c, err_c))
            self.assertFalse(cm._active_helpers_path(self.ws).exists())
            self.assertFalse(cm._system_lock_path(self.ws).exists())
            self.assertFalse((sys_dir / cm.ACTIVE_HELPERS_FILE).exists())
            self.assertFalse((sys_dir / cm.SYSTEM_LOCK_FILE).exists())
        finally:
            sample_src.unlink(missing_ok=True)

        # 3. DOCX nested <w:txbxContent>/<w:p> + multi-<mc:Choice>/<mc:Fallback> (inline & textbox) extracted ONCE without duplication
        nested_docx_buf = io.BytesIO()
        doc_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
            '<w:body><w:p><w:r><w:t>Outer </w:t></w:r>'
            '<mc:AlternateContent>'
            '<mc:Choice><w:r><w:t>inline</w:t></w:r></mc:Choice>'
            '<mc:Choice><w:r><w:t>inline</w:t></w:r></mc:Choice>'
            '<mc:Fallback><w:r><w:t>inline</w:t></w:r></mc:Fallback>'
            '</mc:AlternateContent>'
            '<mc:AlternateContent>'
            '<mc:Choice><w:drawing><w:txbxContent><w:p><w:r><w:t>Inner box</w:t></w:r></w:p></w:txbxContent></w:drawing></mc:Choice>'
            '<mc:Choice><w:drawing><w:txbxContent><w:p><w:r><w:t>Inner box</w:t></w:r></w:p></w:txbxContent></w:drawing></mc:Choice>'
            '<mc:Fallback><w:pict><w:txbxContent><w:p><w:r><w:t>Inner box</w:t></w:r></w:p></w:txbxContent></w:pict></mc:Fallback>'
            '</mc:AlternateContent>'
            '</w:p></w:body></w:document>'
        ).encode("utf-8")
        with zipfile.ZipFile(nested_docx_buf, "w") as zf:
            zf.writestr("word/document.xml", doc_xml)
        from workflow.helpers import batch as h_batch_mod
        self.assertEqual(h_batch_mod._extract_docx_paragraphs(nested_docx_buf.getvalue()), ["Outer inline", "Inner box"])

        # 4. convert-source rejects uninitialized novel AND case-insensitive SOURCE/original overwrite
        ndir = self.create_novel("SYNTH_HARD2")
        ext_raw = self.ws / "_tmp_raw_uninit.txt"
        _write_bytes(ext_raw, "第1章 一\n\n正文。\n".encode("utf-8"))
        try:
            rc_uninit, out_uninit, _ = self.run_cli(
                "batch.py",
                ["convert-source", "--input", str(ext_raw), "--out", str(self.ws / "novels" / "SYNTH_UNINIT" / "SOURCE" / "ORIGINAL" / "b.txt")],
            )
            self.assertEqual(rc_uninit, cm.EXIT_GATE_BLOCKED)
            self.assertEqual(out_uninit["code"], "NOVEL_NOT_INITIALIZED")
            self.assertFalse((self.ws / "novels" / "SYNTH_UNINIT").exists())
        finally:
            ext_raw.unlink(missing_ok=True)

        raw_in = ndir / "SOURCE" / "raw_in.txt"
        _write_bytes(raw_in, "第1章 一\n\n正文。\n".encode("utf-8"))

        # Cross-OS case-insensitive immutable check: target exact lowercase SOURCE/original/book.txt so test works on both Ubuntu & macOS/Windows!
        orig_ci_f = ndir / "SOURCE" / "original" / "book.txt"
        _write_bytes(orig_ci_f, "第1章 原\n\n原文。\n".encode("utf-8"))
        rc_ci, out_ci, _ = self.run_cli(
            "batch.py",
            ["convert-source", "--input", str(raw_in), "--out", str(orig_ci_f)],
        )
        self.assertEqual(rc_ci, cm.EXIT_CONFLICT)
        self.assertEqual(out_ci["code"], "FORBIDDEN_SOURCE_WRITE")

        # 5. apply-reader rejects editing chapter outside active_chapters & sweep-family rejects missing chapter
        rc_st, out_st, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_HARD2", "--range", "1-1", "--session", "S_H2"])
        self.assertEqual(rc_st, 0)
        bid = out_st["batch_id"]
        bdir = ndir / "batches" / bid
        _write_bytes(bdir / "SOURCE_CLEAN.txt", "第1章 一\n\n正文一。\n".encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_HARD2", "--batch", bid, "--source", str(bdir / "SOURCE_CLEAN.txt")])[0], 0)
        rdr_p = bdir / "Reader_CURRENT.txt"
        _write_bytes(rdr_p, "Chương 1: Một\n\nNội dung một.\n\nChương 99: Lạc\n\nNgoài phạm vi.\n".encode("utf-8"))
        pf_oob = bdir / "staging" / "oob_patch.json"
        _write_json(pf_oob, {
            "delta_id": "DLT_OOB",
            "expected_before_sha": cm.sha256_file(rdr_p),
            "coord_mode": "anchor_quote",
            "edits": [{"chapter_id": 99, "anchor": "Ngoài phạm vi", "expected_before": "Ngoài phạm vi", "replacement": "Đã sửa"}],
        })
        rc_oob, out_oob, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_HARD2", "--batch", bid, "--patch-file", str(pf_oob)])
        self.assertEqual(rc_oob, cm.EXIT_CONFLICT)
        self.assertEqual(out_oob["code"], "CHAPTER_NOT_IN_BATCH")

        pat_miss = bdir / "staging" / "pat_miss.json"
        _write_json(pat_miss, {"patterns": [{"family_id": "F1", "pattern_id": "P1", "mode": "literal", "pattern": "Nội dung", "chapters": [1, 77]}]})
        rc_sm, out_sm, _ = self.run_cli("radar.py", ["sweep-family", "--novel", "SYNTH_HARD2", "--batch", bid, "--pattern-file", str(pat_miss), "--out", str(bdir / "staging" / "sm.jsonl")])
        self.assertEqual(rc_sm, cm.EXIT_CONFLICT)
        self.assertEqual(out_sm["code"], "SWEEP_CHAPTER_NOT_FOUND")

        # 6. verify-w2-delivery refuses overwriting an existing --out-zip (preserving its bytes!)
        existing_zip = bdir / "deliveries" / "existing.zip"
        _write_bytes(existing_zip, b"KEEP_EXISTING_ZIP")
        rcpt_z = bdir / "deliveries" / "rcpt_z.json"
        dec_z = bdir / "staging" / "dec_z.json"
        _write_json(rcpt_z, {"delivery_id": "DEL_Z", "lineage_proven": True, "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json")})
        _write_json(dec_z, {"w4_watchlist": []})
        rc_z, out_z, _ = self.run_cli(
            "integrity.py",
            ["verify-w2-delivery", "--novel", "SYNTH_HARD2", "--batch", bid, "--out-dir", str(bdir / "deliveries" / "d_z"), "--out-zip", str(existing_zip), "--delivery-receipt", str(rcpt_z), "--w2-decisions", str(dec_z)],
        )
        self.assertEqual(rc_z, cm.EXIT_CONFLICT)
        self.assertEqual(out_z["code"], "DELIVERY_ZIP_ALREADY_EXISTS")
        self.assertEqual(existing_zip.read_bytes(), b"KEEP_EXISTING_ZIP")

        # 7. Interrupted-Dispatch Reconciliation (RESUME FIRST — RE-DISPATCH LAST): TASK_RESULT optional handle/scope + batch.py resume reconciliation view
        from workflow.tests import validate_schemas as vs

        tr_schema = vs.load_schema(REPO_ROOT / "workflow" / "schemas", "TASK_RESULT.schema.json")
        tr_doc = {
            "schema_version": 1,
            "work_order_id": "WO_W4_QA_01",
            "role": "independent-qa-reviewer",
            "status": "DONE",
            "staging_outputs": [],
            "summary_lines": 4,
            "blocking_count": 0,
            "non_blocking_count": 0,
            "escalate_reason": None,
            "session_handle": "sess_blind_qa_01",
            "covered_scope": ["C1_1:ch1"],
        }
        self.assertEqual(vs.validate_json_schema(tr_doc, tr_schema), [])
        _write_bytes(bdir / "staging" / "valid_stage.jsonl", b'{"ch": 1}\n')
        _write_bytes(bdir / "staging" / "corrupt_stage.jsonl", b'{"ch": 1\n')
        rdr_sha_live = cm.sha256_file(rdr_p)
        _write_bytes(
            bdir / "QA_LEDGER.jsonl",
            (
                json.dumps({"chapter_id": 1, "review_mode": "BLIND_VI_READER", "state": "semantic_reviewed", "verdict": "PASS", "input_sha256": rdr_sha_live}) + "\n"
                + json.dumps({"chapter_id": 1, "review_mode": "N/A", "state": "radar_done", "verdict": "N/A", "input_sha256": rdr_sha_live}) + "\n"
                + json.dumps({"chapter_id": 1, "review_mode": "INDEPENDENT", "state": "semantic_reviewed", "input_sha256": rdr_sha_live}) + "\n"
                + json.dumps({"chapter_id": 1, "review_mode": "BLIND_VI_READER", "state": "finding", "action_status": "open", "verdict": "FAIL", "finding_id": "F_CLOSED_1", "input_sha256": rdr_sha_live}) + "\n"
                + json.dumps({"chapter_id": 1, "review_mode": "BLIND_VI_READER", "state": "verified", "action_status": "applied_verified", "verdict": "PASS", "finding_id": "F_CLOSED_1", "input_sha256": rdr_sha_live}) + "\n"
                + json.dumps({"chapter_id": 1, "review_mode": "INDEPENDENT", "state": "finding", "action_status": "open", "verdict": "FAIL", "finding_id": "F_INC_1", "input_sha256": rdr_sha_live}) + "\n"
            ).encode("utf-8"),
        )
        rc_rr, out_rr, err_rr = self.run_cli("batch.py", ["resume", "--novel", "SYNTH_HARD2", "--batch", bid, "--session", "S_H2_R", "--from-session", "S_H2"])
        self.assertEqual(rc_rr, 0, (out_rr, err_rr))
        rec_view = out_rr["reconciliation"]
        self.assertEqual(rec_view["policy"], "RESUME_FIRST_REDISPATCH_LAST")
        self.assertEqual(rec_view["order"], ["1_native_runtime_sessions", "2_readonly_transcripts", "3_disk_state_and_receipts"])
        art_map = {a["name"]: a["parseable"] for a in rec_view["staging_artifacts"]}
        self.assertIs(art_map.get("valid_stage.jsonl"), True)
        self.assertIs(art_map.get("corrupt_stage.jsonl"), False)
        self.assertEqual(rec_view["ledger_coverage_by_review_mode"], {"BLIND_VI_READER": [1], "N/A": [1]})
        self.assertNotIn("INDEPENDENT", rec_view["ledger_coverage_by_review_mode"])
        self.assertEqual(rec_view["open_or_incomplete_ledger_chapters"], {"1": ["F_INC_1"]})


class TestV110W3DirectAdoptionAndPresetLifecycle(HelperTestBase):
    """Comprehensive WP1.2/WP1.4 regression tests for NWU v1.1.0:
    - W3_DIRECT Lane B: mega-chapter multi-piece split (NO ***), KV-cache static-top pack,
      sequential vs parallel_frozen, validate-w3-chunk calibrated ratio/CJK/source-aware repetition/newterms/ceo_lock,
      3-layer RESUME FIRST, switch-w3-lane B->A->B & post-RAW0 lock, merge-w3-direct TOCTOU + idempotent queue,
      Lane B intake-raw0 (gui_imported=False valid + CONTAMINATED guard).
    - Project Adoption: scan-adoption-inputs 4 buckets, new-adoption one-time admission + idempotent retry,
      gapped ADOPTED_EXTERNAL_POSTED overwrite/rollback blocks + republish upgrade + prev_scene fallback.
    - Personal presets (user > tracked, slug traversal & --scope tracked blocked), zh hygiene <=200 & dialogue guard,
      reproducible seeded_preset_snapshot at init-novel, legacy fail-closed MISSING_PRESET_SNAPSHOT_BASELINE,
      init-preset-snapshot (0 locked mutations), preset-refresh + forbidden target blocks + rollback,
      Tier-3 presets/** --human-review-receipt gate.
    - Legacy v1.0.4 compatibility fixture smoke.
    """

    def _setup_w2_verified_batch(
        self,
        novel_id: str,
        src_text: str,
        *,
        range_expr: str = "1-2",
        w3_lane: str = "agent_direct",
        session_id: str = "S_W3_TEST",
        master_terms: list[dict[str, Any]] | None = None,
        batch_terms: list[dict[str, Any]] | None = None,
        watchlist: list[dict[str, Any]] | None = None,
        style_body: str | None = None,
    ) -> tuple[Path, Path, str]:
        terms = master_terms or [
            _make_master_term("T_SECT", "九霄青莲剑阵", "Cửu Tiêu Thanh Liên Kiếm Trận", target_lock="ceo_lock", category="mechanic.skill"),
            _make_master_term("T_SHORT", "九霄", "Cửu Tiêu", category="lore.realm"),
            _make_master_term("T_HERO", "陆昭", "Lục Chiêu", target_lock="ceo_lock", category="entity.character", gender="male"),
            _make_master_term("T_ABYSS", "深渊", "Vực Sâu", category="entity.location"),
        ]
        ndir = self.create_novel(novel_id, master_terms=terms)
        canon_p = ndir / "CANON_STYLE.md"
        canon_p.write_text(
            canon_p.read_text(encoding="utf-8")
            + "\n- `[rule_id: S01-PAIR-01]` `[status: active]` `[scope: global]` Pair-Wise Pronoun Matrix: `陆昭 <-> 沈砚` uses `ta / ngươi` then `huynh / đệ`.\n",
            encoding="utf-8",
        )
        rc_s, out_s, err_s = self.run_cli("batch.py", ["start", "--novel", novel_id, "--range", range_expr, "--w3-lane", w3_lane, "--session", session_id])
        self.assertEqual(rc_s, 0, (out_s, err_s))
        bid = out_s["batch_id"]
        bdir = ndir / "batches" / bid
        src_p = ndir / "SOURCE" / "ORIGINAL" / f"{novel_id}_{bid}.txt"
        _write_bytes(src_p, src_text.encode("utf-8"))
        rc_cs, out_cs, err_cs = self.run_cli("batch.py", ["check-source", "--novel", novel_id, "--batch", bid, "--source", str(src_p), "--build-map"])
        self.assertEqual(rc_cs, 0, (out_cs, err_cs))

        bg_terms = batch_terms or [
            {"source": "九霄青莲剑阵", "target": "Cửu Tiêu Thanh Liên Kiếm Trận", "category": "skill"},
            {"source": "九霄", "target": "Cửu Tiêu", "category": "location"},
            {"source": "陆昭", "target": "Lục Chiêu", "category": "character", "gender": "male"},
            {"source": "深渊", "target": "Vực Sâu", "category": "location"},
        ]
        _write_json(bdir / "BATCH_GLOSSARY.json", {"name": f"{novel_id}_{bid}", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": bg_terms})
        style_yaml = style_body or "translation: |-\n  Dịch tự nhiên, giữ đúng xưng hô và thuật ngữ khóa.\n"
        _write_bytes(bdir / "STYLE.yaml", style_yaml.encode("utf-8"))

        wl = watchlist if watchlist is not None else [
            {"term_cn": "深渊", "branch": "B", "expected_target": "Vực Sâu", "ordinary_senses_note": "ordinary abyss -> vực thẳm"},
            {"term_cn": "有毒", "branch": "C", "expected_target": "quái đản", "ordinary_senses_note": "literal poison -> có độc"},
        ]
        dec_p = bdir / "staging" / "w2_dec.json"
        _write_json(dec_p, {"w4_watchlist": wl})
        rcpt_p = bdir / "deliveries" / "DEL_W3_receipt.json"
        _write_json(
            rcpt_p,
            {
                "delivery_id": "DEL_W3",
                "novel_id": novel_id,
                "edition_id": "ed_main",
                "batch_id": bid,
                "lineage_proven": True,
                "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"),
                "source_clean_sha": cm.sha256_file(bdir / "SOURCE_CLEAN.txt"),
                "batch_glossary_sha": cm.sha256_file(bdir / "BATCH_GLOSSARY.json"),
                "style_yaml_sha": cm.sha256_file(bdir / "STYLE.yaml"),
                "w4_watchlist": wl,
            },
        )
        rc_v, out_v, err_v = self.run_cli(
            "integrity.py",
            [
                "verify-w2-delivery",
                "--novel", novel_id,
                "--batch", bid,
                "--out-dir", str(bdir / "deliveries" / "DEL_W3"),
                "--delivery-receipt", str(rcpt_p),
                "--w2-decisions", str(dec_p),
            ],
        )
        self.assertEqual(rc_v, 0, (out_v, err_v))
        return ndir, bdir, bid

    def test_w3_direct_mega_chapter_split_kv_pack_validate_resume_merge_and_intake(self) -> None:
        # Build Ch1 > 7,800 CJK with ZERO "***" dividers + Ch2 (~500 CJK) with intentional 2x source repetition!
        p_unit = "陆昭立于九霄青莲剑阵之外，凝望脚下深渊与漫天飞雪，心中暗自推演古碑残文与三万灵石阵眼之玄机，步步谨慎不敢有丝毫大意。"
        ch1_paras = [f"第{i}段：{p_unit}{p_unit}" for i in range(1, 76)]
        ch2_repeat = "凡入秘境者须守本心勿忘初心违者必遭反噬永世沉沦幽冥深处。"
        ch2_body = "\n\n".join([
            "陆昭踏入石殿，环顾四周古老灯火与壁画铭文。",
            ch2_repeat,
            ch2_repeat,
            "两人确认秘境回音恰好重复了两遍，随后收好残图退入通道。",
        ])
        src_text = "第1章 超长禁地\n\n" + "\n\n".join(ch1_paras) + "\n\n第2章 秘境回响\n\n" + ch2_body + "\n"
        self.assertNotIn("***", src_text)
        self.assertGreater(cm.count_cjk_chars(src_text.split("第2章")[0]), 7800)

        ndir, bdir, bid = self._setup_w2_verified_batch("SYNTH_W3", src_text)

        # Tier2-P1-1: w3-next without --session MUST fail closed (MISSING_W3_TRANSLATOR_SESSION)!
        rc_nosess, out_nosess, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_W3", "--batch", bid, "--mode", "sequential"])
        self.assertEqual(rc_nosess, cm.EXIT_USAGE, out_nosess)
        self.assertEqual(out_nosess["code"], "MISSING_W3_TRANSLATOR_SESSION")

        # 1. w3-next auto-splits mega-chapter Ch1 (>7500 CJK) into chunk_001a/b/... with NO "***"
        rc1, nxt1, err1 = self.run_cli(
            "batch.py",
            ["w3-next", "--novel", "SYNTH_W3", "--batch", bid, "--session", "S_W3_TEST", "--mode", "sequential"],
        )
        self.assertEqual(rc1, 0, (nxt1, err1))
        c1 = nxt1["claimed_chunks"][0]
        # Attach a worker session_ref cleanly for resumable-session guard proof
        bs_tmp = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs_tmp["w3_chunks"][0]["worker_session_ref"] = "sess_worker_1"
        _write_json(bdir / "BATCH_STATE.json", bs_tmp)
        self.assertEqual(c1["chunk_id"], "chunk_001a")
        self.assertTrue(c1["is_subchunk"])
        self.assertGreaterEqual(c1["subchunk_total"], 2)
        pack1_txt = (bdir / c1["input_pack_relpath"]).read_text(encoding="utf-8")
        # KV-cache static-top invariants: clean STYLE.yaml, 0 [rule_id], longest-match compound before shorter stem, watchlist present
        self.assertNotIn("[rule_id:", pack1_txt)
        self.assertIn("九霄青莲剑阵", pack1_txt)
        self.assertIn("深渊", pack1_txt)
        self.assertLess(pack1_txt.index("`九霄青莲剑阵` ->"), pack1_txt.index("`九霄` ->"))

        # 2. 3-Layer RESUME FIRST guards: W3_PRIOR_CHUNK_NOT_VALIDATED, ATTEMPT_ID_REQUIRED_TO_REPLACE_SESSION, CHUNK_HAS_RESUMABLE_SESSION, CHUNK_OUTPUT_EXISTS_VALIDATE_FIRST
        rc_prior, out_prior, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_W3", "--batch", bid, "--session", "S_W3_TEST"])
        self.assertEqual(rc_prior, cm.EXIT_CONFLICT)
        self.assertEqual(out_prior["code"], "W3_PRIOR_CHUNK_NOT_VALIDATED")

        # Replacing an existing worker_session_ref without --attempt-id -> ATTEMPT_ID_REQUIRED_TO_REPLACE_SESSION
        rc_need_att, out_need_att, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_W3", "--batch", bid, "--session", "S_W3_TEST", "--chunk-id", c1["chunk_id"], "--session-ref", "sess_worker_2"])
        self.assertEqual(rc_need_att, cm.EXIT_CONFLICT)
        self.assertEqual(out_need_att["code"], "ATTEMPT_ID_REQUIRED_TO_REPLACE_SESSION")

        # Reclaiming a chunk with resumable worker_session_ref -> CHUNK_HAS_RESUMABLE_SESSION
        rc_res_sess, out_res_sess, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_W3", "--batch", bid, "--session", "S_W3_TEST", "--chunk-id", c1["chunk_id"], "--reclaim"])
        self.assertEqual(rc_res_sess, cm.EXIT_CONFLICT)
        self.assertEqual(out_res_sess["code"], "CHUNK_HAS_RESUMABLE_SESSION")

        # Write a synthetic output for chunk_001a and test CHUNK_OUTPUT_EXISTS_VALIDATE_FIRST + validate-w3-chunk guards
        out1_p = bdir / c1["output_relpath"]
        _write_bytes(out1_p, "Chương 1: Siêu dài cấm địa\n\nQuá ngắn.\n".encode("utf-8"))
        rc_exists, out_exists, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_W3", "--batch", bid, "--session", "S_W3_TEST", "--chunk-id", c1["chunk_id"], "--reclaim", "--attempt-id", str(c1["attempt_id"])])
        self.assertEqual(rc_exists, cm.EXIT_CONFLICT)
        self.assertEqual(out_exists["code"], "CHUNK_OUTPUT_EXISTS_VALIDATE_FIRST")

        # Ratio hard-fail (<2.15)
        rc_low, out_low, _ = self.run_cli(
            "integrity.py",
            ["validate-w3-chunk", "--novel", "SYNTH_W3", "--batch", bid, "--chunk-id", c1["chunk_id"], "--output", str(out1_p), "--lane-generation", "1", "--attempt-id", str(c1["attempt_id"])],
        )
        self.assertEqual(rc_low, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("W3_RATIO_OUT_OF_HARD_BOUNDS" in e for e in out_low["details"]["errors"]), out_low)

        # Leftover CJK hard-fail & ceo_lock violation in newterms TSV hard-fail
        good_para = "Lục Chiêu đứng ngoài Cửu Tiêu Thanh Liên Kiếm Trận, lặng lẽ nhìn xuống vực thẳm mờ sương giữa cơn gió tuyết lạnh giá, trong lòng cẩn trọng suy diễn từng đường văn cổ trên tấm bia đá cùng trận nhãn cần tới ba vạn linh thạch."
        good_body_1a = "Chương 1: Siêu dài cấm địa\n\n" + "\n\n".join(f"Đoạn {i}: {good_para} {good_para}" for i in range(1, 35)) + "\n"
        _write_bytes(out1_p, (good_body_1a + "\nSót chữ 汉字 ở cuối.\n").encode("utf-8"))
        rc_cjk, out_cjk, _ = self.run_cli(
            "integrity.py",
            ["validate-w3-chunk", "--novel", "SYNTH_W3", "--batch", bid, "--chunk-id", c1["chunk_id"], "--output", str(out1_p), "--lane-generation", "1", "--attempt-id", str(c1["attempt_id"])],
        )
        self.assertEqual(rc_cjk, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("W3_LEFTOVER_CJK" in e for e in out_cjk["details"]["errors"]), out_cjk)

        # Clean output + bad ceo_lock override in newterms
        _write_bytes(out1_p, good_body_1a.encode("utf-8"))
        nt1_p = bdir / c1["newterms_relpath"]
        _write_bytes(nt1_p, "source\ttarget\tcategory\n陆昭\tTên Sai Bị Khóa\tcharacter\n".encode("utf-8"))
        rc_lock, out_lock, _ = self.run_cli(
            "integrity.py",
            ["validate-w3-chunk", "--novel", "SYNTH_W3", "--batch", bid, "--chunk-id", c1["chunk_id"], "--output", str(out1_p), "--lane-generation", "1", "--attempt-id", str(c1["attempt_id"]), "--newterms", str(nt1_p)],
        )
        self.assertEqual(rc_lock, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("NEWTERMS_CEO_LOCK_CONFLICT" in e for e in out_lock["details"]["errors"]), out_lock)

        # P1-2: w3-record --status validated MUST fail closed if chunk has NOT passed validate-w3-chunk (no self-certification!)
        rc_self, out_self, _ = self.run_cli(
            "batch.py",
            [
                "w3-record", "--novel", "SYNTH_W3", "--batch", bid, "--chunk-id", c1["chunk_id"],
                "--session", "S_W3_TEST", "--lane-generation", "1", "--attempt-id", str(c1["attempt_id"]),
                "--input-pack-sha", c1["input_pack_sha256"], "--output-sha", cm.sha256_file(out1_p), "--status", "validated",
            ],
        )
        self.assertEqual(rc_self, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_self["code"], "W3_CHUNK_NOT_VALIDATED_BY_GATE")

        # P2-1: Concurrent --reclaim requires exact --attempt-id under lock (missing -> ATTEMPT_ID_REQUIRED_TO_REPLACE_SESSION; stale -> STALE_ATTEMPT_REJECTED)
        rc_recl_noatt, out_recl_noatt, _ = self.run_cli(
            "batch.py",
            ["w3-next", "--novel", "SYNTH_W3", "--batch", bid, "--session", "S_W3_TEST", "--chunk-id", c1["chunk_id"], "--reclaim", "--force-reclaim"],
        )
        self.assertEqual(rc_recl_noatt, cm.EXIT_CONFLICT)
        self.assertEqual(out_recl_noatt["code"], "ATTEMPT_ID_REQUIRED_TO_REPLACE_SESSION")
        rc_recl_ok, out_recl_ok, _ = self.run_cli(
            "batch.py",
            ["w3-next", "--novel", "SYNTH_W3", "--batch", bid, "--session", "S_W3_TEST", "--chunk-id", c1["chunk_id"], "--reclaim", "--force-reclaim", "--attempt-id", str(c1["attempt_id"]), "--session-ref", "sess_worker_reclaimed"],
        )
        self.assertEqual(rc_recl_ok, 0, out_recl_ok)
        self.assertEqual(out_recl_ok["claimed_chunks"][0]["attempt_id"], c1["attempt_id"] + 1)
        rc_recl_stale, out_recl_stale, _ = self.run_cli(
            "batch.py",
            ["w3-next", "--novel", "SYNTH_W3", "--batch", bid, "--session", "S_W3_TEST", "--chunk-id", c1["chunk_id"], "--reclaim", "--force-reclaim", "--attempt-id", str(c1["attempt_id"])],
        )
        self.assertEqual(rc_recl_stale, cm.EXIT_CONFLICT)
        self.assertEqual(out_recl_stale["code"], "STALE_ATTEMPT_REJECTED")
        # P1-1: worker_session_ref passed on reclaim is recorded in w3_translator_sessions!
        bs_recl = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        self.assertIn("sess_worker_reclaimed", bs_recl["w3_translator_sessions"])

        # 3. switch-w3-lane NOOP on same lane preserves chunks & generation (Tier2-P2-1), while B -> A -> B increments lane_generation to 3 and rejects late attempt from gen 1!
        rc_noop_sw, out_noop_sw, _ = self.run_cli("batch.py", ["switch-w3-lane", "--novel", "SYNTH_W3", "--batch", bid, "--lane", "agent_direct", "--session", "S_W3_TEST"])
        self.assertEqual(rc_noop_sw, 0, out_noop_sw)
        self.assertEqual(out_noop_sw["status"], "NOOP")
        self.assertEqual(out_noop_sw["w3_lane_generation"], 1)
        bs_after_noop = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        self.assertTrue(bs_after_noop["w3_chunks"], "NOOP switch-w3-lane must preserve live w3_chunks")

        self.assertEqual(self.run_cli("batch.py", ["switch-w3-lane", "--novel", "SYNTH_W3", "--batch", bid, "--lane", "external_tbl", "--session", "S_W3_TEST"])[0], 0)
        rc_sw, out_sw, _ = self.run_cli("batch.py", ["switch-w3-lane", "--novel", "SYNTH_W3", "--batch", bid, "--lane", "agent_direct", "--session", "S_W3_TEST"])
        self.assertEqual(rc_sw, 0, out_sw)
        self.assertEqual(out_sw["w3_lane_generation"], 3)

        rc_stale, out_stale, _ = self.run_cli(
            "batch.py",
            [
                "w3-record", "--novel", "SYNTH_W3", "--batch", bid, "--chunk-id", "chunk_001a",
                "--session", "S_W3_TEST", "--lane-generation", "1", "--attempt-id", "1",
                "--input-pack-sha", c1["input_pack_sha256"], "--output-sha", cm.sha256_file(out1_p), "--status", "validated",
            ],
        )
        self.assertEqual(rc_stale, cm.EXIT_CONFLICT)
        self.assertEqual(out_stale["code"], "STALE_ATTEMPT_REJECTED")

        # 4. Run full clean generation-3 sequential loop -> verify subchunk b duplicate-heading block -> verify Ch2 2x source repeat (0 FP) + 3x loop hard-fail -> merge -> idempotent queue -> W4 intake
        while True:
            rc_n, nxt, err_n = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_W3", "--batch", bid, "--session", "S_W3_TEST", "--mode", "sequential"])
            self.assertEqual(rc_n, 0, (nxt, err_n))
            if nxt.get("ready_for_merge"):
                break
            ci = nxt["claimed_chunks"][0]
            cid = ci["chunk_id"]
            lgen = ci["lane_generation"]
            att = ci["attempt_id"]
            op = bdir / ci["output_relpath"]
            ntp = bdir / ci["newterms_relpath"]
            is_cont = bool(ci["is_subchunk"] and ci["subchunk_index"] > 0)

            if is_cont:
                # Continuation subchunk b immediately follows chunk_001a -> seam provisional term MUST be forwarded!
                if ci["subchunk_index"] == 1:
                    p1b_txt = (bdir / ci["input_pack_relpath"]).read_text(encoding="utf-8")
                    self.assertIn("玄微秘库", p1b_txt)
                # Continuation subchunk b/c MUST hard-fail if it duplicates chapter heading!
                _write_bytes(op, ("Chương 1: Trùng tiêu đề\n\n" + "\n\n".join(f"Tiếp {i}: {good_para} {good_para}" for i in range(1, 35)) + "\n").encode("utf-8"))
                rc_dup, out_dup, _ = self.run_cli(
                    "integrity.py",
                    ["validate-w3-chunk", "--novel", "SYNTH_W3", "--batch", bid, "--chunk-id", cid, "--output", str(op), "--lane-generation", str(lgen), "--attempt-id", str(att)],
                )
                self.assertEqual(rc_dup, cm.EXIT_GATE_BLOCKED)
                self.assertTrue(any("W3_SUBCHUNK_DUPLICATE_HEADING" in e for e in out_dup["details"]["errors"]), out_dup)
                # Write clean continuation body (ratio ~3.1)
                n_paras = max(1, int(ci["cjk_chars"] // 125))
                _write_bytes(op, ("\n\n".join(f"Tiếp theo đoạn {i}: {good_para} {good_para}" for i in range(1, n_paras + 1)) + "\n").encode("utf-8"))
                nt_args: list[str] = []
            elif ci["chapters"] == [1]:
                n_paras = max(1, int(ci["cjk_chars"] // 125))
                _write_bytes(op, ("Chương 1: Siêu dài cấm địa\n\n" + "\n\n".join(f"Đoạn {i}: {good_para} {good_para}" for i in range(1, n_paras + 1)) + "\n").encode("utf-8"))
                _write_bytes(ntp, "source\ttarget\tcategory\n玄微秘库\tHuyền Vi Bí Khố\tlocation\n".encode("utf-8"))
                nt_args = ["--newterms", str(ntp)]
            else:
                # Ch2: E05 filters non-matching older provisional_newterms from rendered text while S1 keeps O(1) SHA digest!
                p2_txt = (bdir / ci["input_pack_relpath"]).read_text(encoding="utf-8")
                self.assertIn("(Read-Only Advisory, Subordinate to Glossary: 0/1)", p2_txt)
                self.assertIn('"provisional_newterms_count":2', p2_txt)
                self.assertIn('"provisional_newterms_pinned_up_to":"chunk_001b"', p2_txt)
                self.assertIn('"provisional_newterms_digest_sha256":"', p2_txt)
                rep_vi = "Phàm kẻ bước vào bí cảnh đều phải giữ vững bản tâm chớ quên sơ tâm, kẻ trái lời tất chịu phản phệ vĩnh viễn đọa lạc chốn u minh sâu thẳm."
                ch2_vi = (
                    "Chương 2: Bí cảnh hồi âm\n\n"
                    "Lục Chiêu bước vào thạch điện, chậm rãi quan sát những ngọn đèn cổ và bức họa khắc chữ quanh tường.\n\n"
                    f"{rep_vi}\n\n"
                    f"{rep_vi}\n\n"
                    "Hai người xác nhận tiếng vọng cổ xưa trong bí cảnh lặp lại đúng hai lần, bèn cất kỹ mảnh đồ rồi rút lui vào lối ngầm.\n"
                )
                # Negative test: 3x non-source degradation loop MUST hard-fail!
                loop_vi = "Bóng tối dày đặc tràn ngập khắp thạch điện khiến bước chân hai người bỗng trở nên nặng trĩu lạ thường và lạnh buốt tận xương tủy."
                bad_p = bdir / "staging" / "w3_chunks" / "_bad_loop.txt"
                _write_bytes(bad_p, (ch2_vi + f"\n{loop_vi}\n{loop_vi}\n{loop_vi}\n").encode("utf-8"))
                rc_lp, out_lp, _ = self.run_cli(
                    "integrity.py",
                    ["validate-w3-chunk", "--novel", "SYNTH_W3", "--batch", bid, "--chunk-id", cid, "--output", str(bad_p), "--lane-generation", str(lgen), "--attempt-id", str(att)],
                )
                self.assertEqual(rc_lp, cm.EXIT_GATE_BLOCKED)
                self.assertTrue(any("W3_REPETITION_LOOP_FAIL" in e for e in out_lp["details"]["errors"]), out_lp)
                bad_p.unlink(missing_ok=True)
                _write_bytes(op, ch2_vi.encode("utf-8"))
                nt_args = []

            rc_val, out_val, err_val = self.run_cli(
                "integrity.py",
                ["validate-w3-chunk", "--novel", "SYNTH_W3", "--batch", bid, "--chunk-id", cid, "--output", str(op), "--lane-generation", str(lgen), "--attempt-id", str(att), *nt_args],
            )
            self.assertEqual(rc_val, 0, (cid, out_val, err_val))
            # P2-4: Attempt-scoped TASK_RESULT with canonical batch-relative staging/w3_chunks/... path & session_handle!
            tr_p = bdir / ci["task_result_relpath"]
            _write_json(
                tr_p,
                {
                    "schema_version": 1,
                    "work_order_id": f"WO_W3_{cid}",
                    "role": "w3-chunk-translator",
                    "status": "DONE",
                    "staging_outputs": [{"path": ci["output_relpath"], "sha256": cm.sha256_file(op)}],
                    "summary_lines": 3,
                    "blocking_count": 0,
                    "non_blocking_count": 0,
                    "escalate_reason": None,
                    "session_handle": f"S_TR_HANDLE_{cid}",
                    "w3_lane_generation": lgen,
                    "attempt_id": att,
                    "chunk_id": cid,
                    "input_pack_sha256": ci["input_pack_sha256"],
                },
            )
            rc_rec, out_rec, err_rec = self.run_cli(
                "batch.py",
                [
                    "w3-record", "--novel", "SYNTH_W3", "--batch", bid, "--chunk-id", cid,
                    "--session", "S_W3_TEST", "--lane-generation", str(lgen), "--attempt-id", str(att),
                    "--input-pack-sha", ci["input_pack_sha256"], "--output-sha", cm.sha256_file(op),
                    "--status", "validated", "--task-result", str(tr_p),
                ],
            )
            self.assertEqual(rc_rec, 0, (out_rec, err_rec))
            # Tier2-P1-3: Tampering with validated chunk output OR planned source slice on disk MUST fail next w3-next pack build!
            if cid == "chunk_001a":
                orig_1a = op.read_bytes()
                _write_bytes(op, orig_1a + b"\nTAMPERED_AFTER_VALIDATION\n")
                rc_td, out_td, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_W3", "--batch", bid, "--session", "S_W3_TEST", "--mode", "sequential"])
                self.assertEqual(rc_td, cm.EXIT_CONFLICT, out_td)
                self.assertEqual(out_td["code"], "CHUNK_SHA_DRIFT")
                _write_bytes(op, orig_1a)
                bs_sl_chk = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
                nxt_sl_p = bdir / bs_sl_chk["w3_chunks"][1]["source_slice_relpath"]
                orig_sl = nxt_sl_p.read_bytes()
                _write_bytes(nxt_sl_p, orig_sl + b"\nTAMPERED_SLICE\n")
                rc_sd, out_sd, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_W3", "--batch", bid, "--session", "S_W3_TEST", "--mode", "sequential"])
                self.assertEqual(rc_sd, cm.EXIT_CONFLICT, out_sd)
                self.assertEqual(out_sd["code"], "CHUNK_SOURCE_SLICE_DRIFT")
                _write_bytes(nxt_sl_p, orig_sl)

        # Merge twice -> verify 0 duplicate headings on Ch1 AND idempotent WORKFLOW_FEEDBACK_QUEUE (no dup lines on 2nd merge!)
        rc_m1, out_m1, err_m1 = self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_W3", "--batch", bid])
        self.assertEqual(rc_m1, 0, (out_m1, err_m1))
        merged_p = bdir / "staging" / "W3_DIRECT_MERGED_RAW0.txt"
        stale_merged_copy = bdir / "staging" / "STALE_MERGED_COPY.txt"
        _write_bytes(stale_merged_copy, merged_p.read_bytes())
        merged_txt = merged_p.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"(?m)^Chương\s+\d+", merged_txt)), 2)
        q_p = bdir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
        q_lines_1 = [ln for ln in q_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(q_lines_1), 1)
        rc_m2, out_m2, _ = self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_W3", "--batch", bid])
        self.assertEqual(rc_m2, 0, out_m2)
        q_lines_2 = [ln for ln in q_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(q_lines_2), 1)

        # P1-4: Re-validating a modified chunk MUST invalidate w3_merged_raw0_sha & w3_merged_chunks_fingerprint so stale merged copy is rejected!
        bs_pre_reval = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        last_ch = bs_pre_reval["w3_chunks"][-1]
        last_op = bdir / last_ch["output_relpath"]
        _write_bytes(last_op, last_op.read_bytes() + b"\n")
        rc_reval, out_reval, _ = self.run_cli(
            "integrity.py",
            [
                "validate-w3-chunk", "--novel", "SYNTH_W3", "--batch", bid, "--chunk-id", last_ch["chunk_id"],
                "--output", str(last_op), "--lane-generation", str(last_ch["lane_generation"]), "--attempt-id", str(last_ch["attempt_id"]),
            ],
        )
        self.assertEqual(rc_reval, 0, out_reval)
        rc_stale_in, out_stale_in, _ = self.run_cli(
            "integrity.py",
            ["intake-raw0", "--novel", "SYNTH_W3", "--batch", bid, "--raw0", str(stale_merged_copy), "--delivery-id", "DEL_W3", "--origin", "w3_direct", "--session", "S_W4_FRESH"],
        )
        self.assertEqual(rc_stale_in, cm.EXIT_CONFLICT, out_stale_in)
        self.assertEqual(out_stale_in["code"], "W3_MERGED_RAW0_SHA_MISMATCH")
        # Tier2-P1-1 re-check: merging after validate-w3-chunk WITHOUT w3-record per-attempt attribution MUST fail closed!
        rc_noattr_m, out_noattr_m, _ = self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_W3", "--batch", bid])
        self.assertEqual(rc_noattr_m, cm.EXIT_GATE_BLOCKED, out_noattr_m)
        self.assertEqual(out_noattr_m["code"], "W3_CHUNK_MISSING_TRANSLATOR_ATTRIBUTION")
        # Re-record attribution & re-merge cleanly after chunk change
        rc_rerec, out_rerec, _ = self.run_cli(
            "batch.py",
            [
                "w3-record", "--novel", "SYNTH_W3", "--batch", bid, "--chunk-id", last_ch["chunk_id"],
                "--session", "S_W3_TEST", "--lane-generation", str(last_ch["lane_generation"]), "--attempt-id", str(last_ch["attempt_id"]),
                "--input-pack-sha", last_ch["input_pack_sha256"], "--output-sha", cm.sha256_file(last_op), "--status", "validated",
            ],
        )
        self.assertEqual(rc_rerec, 0, out_rerec)
        self.assertEqual(self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_W3", "--batch", bid])[0], 0)

        # Lane B intake-raw0 with translator TASK_RESULT session_handle -> marks w3_contamination_flag == "CONTAMINATED" & gui_imported == False!
        rc_in, out_in, err_in = self.run_cli(
            "integrity.py",
            ["intake-raw0", "--novel", "SYNTH_W3", "--batch", bid, "--raw0", str(merged_p), "--delivery-id", "DEL_W3", "--origin", "w3_direct", "--session", f"S_TR_HANDLE_{last_ch['chunk_id']}"],
        )
        self.assertEqual(rc_in, 0, (out_in, err_in))
        bs_after = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        self.assertEqual(bs_after["raw0_origin"], "w3_direct")
        self.assertIs(bs_after["lifecycle_flags"]["gui_imported"], False)
        self.assertEqual(bs_after["w3_contamination_flag"], "CONTAMINATED")

        # P1-1: A51 MUST block contaminated W3_DIRECT batch if QA_LEDGER uses a translator session OR lacks fresh non-translator INDEPENDENT PASS!
        raw0_sha = bs_after["raw0_sha"]
        reader_sha = bs_after["reader_current_sha"]
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_W3", "--batch", bid, "--chapters", "1-2", "--input-sha", raw0_sha])[0], 0)
        # Clear pending W4 feedback item so only P1-1 contamination is tested
        _write_bytes(q_p, q_p.read_bytes() + (json.dumps({"feedback_id": f"W3NT_{bid}_g3_chunk_001a", "target_stage": "W4", "status": "DONE"}) + "\n").encode("utf-8"))
        # Ledger with translator session doing semantic_reviewed -> BLOCKED!
        self._make_w4_a51_ready("SYNTH_W3", bid, [1, 2], raw0_sha, reader_sha, session_id="S_W3_TEST")
        rc_a51_bad, out_a51_bad, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_W3", "--batch", bid])
        self.assertEqual(rc_a51_bad, cm.EXIT_GATE_BLOCKED, out_a51_bad)
        self.assertTrue(any("A51_W3_TRANSLATOR_SESSION_CONTAMINATED_QA" in v for v in out_a51_bad["details"]["violations"]), out_a51_bad)
        self.assertTrue(any("A51_W3_CONTAMINATED_MISSING_FRESH_INDEPENDENT_QA" in v for v in out_a51_bad["details"]["violations"]), out_a51_bad)
        # Ledger with FRESH non-translator session + verified artifact-backed INDEPENDENT PASS per releasable chapter -> PASSES A51!
        self._make_w4_a51_ready("SYNTH_W3", bid, [1, 2], raw0_sha, reader_sha, session_id="S_W4_FRESH_CLEAN")
        fresh_art_p = bdir / "staging" / "fresh_ind_qa.jsonl"
        fresh_art_rows = [
            {
                "chapter_id": ch_i, "review_mode": "INDEPENDENT", "verdict": "PASS",
                "input_sha256": raw0_sha, "reader_readback_sha": reader_sha, "session_id": "S_W4_FRESH_CLEAN",
            }
            for ch_i in (1, 2)
        ]
        fresh_art_sha = _write_bytes(fresh_art_p, cm.dump_jsonl_bytes(fresh_art_rows))
        extra_ind = []
        for ch_i in (1, 2):
            extra_ind.append(
                {
                    "operation_id": f"OP_FRESH_IND_{ch_i}", "pass_id": "P_IND_CLEAN", "chapter_id": ch_i,
                    "state": "verified", "input_sha256": raw0_sha, "coord_mode": "absolute_line",
                    "action": "KEEP", "family_id": None, "finding_id": None, "root_issue_id": None,
                    "candidate_key": None, "owner_job": "JOB3_REVIEW_ONLY", "consumer": "Reader_CURRENT.txt",
                    "action_status": "kept", "review_mode": "INDEPENDENT", "verdict": "PASS",
                    "review_package_sha256": fresh_art_sha, "reader_readback_sha": reader_sha,
                    "blocking_level": "NONE", "fix_loop_count": 0, "scope_expansion_reason": None,
                    "evidence_ref": "staging/fresh_ind_qa.jsonl", "readback_sha": reader_sha, "session_id": "S_W4_FRESH_CLEAN",
                    "timestamp": "2026-12-07T00:00:00Z",
                }
            )
        _write_bytes(bdir / "QA_LEDGER.jsonl", (bdir / "QA_LEDGER.jsonl").read_bytes() + cm.dump_jsonl_bytes(extra_ind))
        rc_a51_ok, out_a51_ok, err_a51_ok = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_W3", "--batch", bid])
        self.assertEqual(rc_a51_ok, 0, (out_a51_ok, err_a51_ok))

        # Tier2-P1-1: Clearing per-chunk attribution & w3_translator_sessions on a w3_direct batch MUST fail A51 closed!
        bs_saved_bytes = (bdir / "BATCH_STATE.json").read_bytes()
        bs_empty_ts = json.loads(bs_saved_bytes.decode("utf-8"))
        bs_empty_ts["w3_translator_sessions"] = []
        for ch_i in bs_empty_ts.get("w3_chunks") or []:
            ch_i["worker_session_ref"] = None
            if isinstance(ch_i.get("metrics"), dict):
                ch_i["metrics"].pop("translator_attribution", None)
        _write_json(bdir / "BATCH_STATE.json", bs_empty_ts)
        rc_a51_notr, out_a51_notr, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_W3", "--batch", bid])
        self.assertEqual(rc_a51_notr, cm.EXIT_GATE_BLOCKED, out_a51_notr)
        self.assertTrue(any("A51_W3_MISSING_TRANSLATOR_SESSION_PROVENANCE" in v for v in out_a51_notr["details"]["violations"]), out_a51_notr)
        self.assertTrue(any("A51_W3_CHUNK_MISSING_TRANSLATOR_SESSION" in v for v in out_a51_notr["details"]["violations"]), out_a51_notr)
        _write_bytes(bdir / "BATCH_STATE.json", bs_saved_bytes)

        # Hard-locked switch-w3-lane once raw0_sha != None!
        rc_lk, out_lk, _ = self.run_cli("batch.py", ["switch-w3-lane", "--novel", "SYNTH_W3", "--batch", bid, "--lane", "external_tbl", "--session", "S_W3_TEST"])
        self.assertEqual(rc_lk, cm.EXIT_CONFLICT)
        self.assertEqual(out_lk["code"], "W3_LANE_LOCKED_AFTER_RAW0")

        # P2-2: Single-line 18,000-CJK punctuation-less mega-chapter splits into >= 4 pieces, every piece <= 4,500 CJK!
        wall_parts = cm.split_mega_chapter_text("第99章 无标点长壁", "剑" * 18000, target_cjk=4500)
        self.assertGreaterEqual(len(wall_parts), 4)
        for wp in wall_parts:
            self.assertLessEqual(cm.count_cjk_chars(wp), 4520)

        # P2-3: Multi-chapter chunk enforces per-chapter ratio & per-chapter source-aware repetition!
        ch1_m = "\n\n".join(
            f"第{i}段，陆昭立于九霄青莲剑阵之外，凝望深渊并仔细查验第{i}块古碑残文与灵石阵眼。"
            for i in range(1, 21)
        )  # ~680 CJK, 0 source repeats!
        ch2_rep = "凡入秘境者须守本心勿忘初心违者必遭反噬永世沉沦幽冥深处。"
        ch2_m = "\n\n".join(["陆昭步入秘殿。", ch2_rep, ch2_rep, ch2_rep, "回音三遍而止。"] + ["沈砚仔细记下铭文细节并查验四周机关。" * 10] * 3)
        multi_src = f"第1章 多章一\n\n{ch1_m}\n\n第2章 多章二\n\n{ch2_m}\n"
        _, bdir_m, bid_m = self._setup_w2_verified_batch("SYNTH_W3_MULTI", multi_src, range_expr="1-2")
        rc_mn, out_mn, err_mn = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_W3_MULTI", "--batch", bid_m, "--session", "S_M1"])
        self.assertEqual(rc_mn, 0, (out_mn, err_mn))
        cm_info = out_mn["claimed_chunks"][0]
        self.assertEqual(cm_info["chapters"], [1, 2])
        op_m = bdir_m / cm_info["output_relpath"]
        # Case A: Ch1 truncated to 1 sentence while Ch2 padded to mask aggregate ratio -> MUST fail per-chapter ratio!
        ch2_long = "Thẩm Nghiên cẩn thận ghi chép chi tiết minh văn và kiểm tra kỹ cơ quan xung quanh đại điện cổ xưa này." * 35
        _write_bytes(op_m, f"Chương 1: Một\n\nRất ngắn.\n\nChương 2: Hai\n\n{ch2_long}\n".encode("utf-8"))
        rc_mr1, out_mr1, _ = self.run_cli(
            "integrity.py",
            ["validate-w3-chunk", "--novel", "SYNTH_W3_MULTI", "--batch", bid_m, "--chunk-id", cm_info["chunk_id"], "--output", str(op_m), "--lane-generation", "1", "--attempt-id", "1"],
        )
        self.assertEqual(rc_mr1, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("W3_CHAPTER_RATIO_OUT_OF_HARD_BOUNDS:ch=1" in e for e in out_mr1["details"]["errors"]), out_mr1)
        # Case B: Ch2 has legitimate 3x source repeat, but Ch1 has unrelated 3x Vietnamese loop -> MUST still fail Ch1!
        ch1_loop = "Lục Chiêu đứng ngoài Cửu Tiêu Thanh Liên Kiếm Trận cẩn thận kiểm tra văn khắc cổ xưa trên tấm bia đá phủ đầy tuyết trắng."
        ch1_ok_body = "\n\n".join([f"Đoạn {i}: Lục Chiêu quan sát kỹ bia cổ cùng trận nhãn linh thạch xung quanh sơn cốc u tịch." for i in range(1, 22)] + [ch1_loop, ch1_loop, ch1_loop])
        ch2_ok_rep = "Phàm kẻ bước vào bí cảnh đều phải giữ vững bản tâm chớ quên sơ tâm kẻ trái lời tất chịu phản phệ vĩnh viễn trầm luân."
        ch2_ok_body = "\n\n".join(["Lục Chiêu bước vào bí điện.", ch2_ok_rep, ch2_ok_rep, ch2_ok_rep, "Tiếng vọng dừng sau ba lượt."] + [f"Ghi chú {i}: Thẩm Nghiên kiểm tra tỉ mỉ từng hàng chữ khắc và cơ quan xung quanh đại điện." for i in range(1, 18)])
        _write_bytes(op_m, f"Chương 1: Một\n\n{ch1_ok_body}\n\nChương 2: Hai\n\n{ch2_ok_body}\n".encode("utf-8"))
        rc_mr2, out_mr2, _ = self.run_cli(
            "integrity.py",
            ["validate-w3-chunk", "--novel", "SYNTH_W3_MULTI", "--batch", bid_m, "--chunk-id", cm_info["chunk_id"], "--output", str(op_m), "--lane-generation", "1", "--attempt-id", "1"],
        )
        self.assertEqual(rc_mr2, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("W3_REPETITION_LOOP_FAIL:ch=1" in e for e in out_mr2["details"]["errors"]), out_mr2)

    def test_project_adoption_scan_new_adoption_and_adopted_external_posted_guards(self) -> None:
        # 1. Read-only scan-adoption-inputs 4-bucket triage
        drop_dir = self.ws / "_adopt_drop"
        drop_dir.mkdir(parents=True, exist_ok=True)
        _write_bytes(drop_dir / "posted_chapters.txt", "Chương 1: Sơ ngộ\n\nNội dung tiếng Việt chương một.\n\nChương 2: Giao phong\n\nNội dung tiếng Việt chương hai.\n".encode("utf-8"))
        _write_bytes(drop_dir / "lore_wiki.md", "# World lore reference\n".encode("utf-8"))
        _write_bytes(drop_dir / "old_notes.bak", b"backup junk")
        rc_sc, out_sc, err_sc = self.run_cli("batch.py", ["scan-adoption-inputs", "--paths", str(drop_dir)])
        self.assertEqual(rc_sc, 0, (out_sc, err_sc))
        self.assertTrue(out_sc["read_only"])
        self.assertEqual(out_sc["file_count"], 3)
        self.assertGreaterEqual(out_sc["bucket_counts"]["ADOPT"], 1)
        self.assertGreaterEqual(out_sc["bucket_counts"]["QUARANTINE_REFERENCE"], 1)
        self.assertGreaterEqual(out_sc["bucket_counts"]["DISCARD_NOISE"], 1)

        # 2. init-novel + one-time new-adoption with gapped ADOPTED_EXTERNAL_POSTED (Ch1 & Ch3 posted, Ch2 normal)
        rc_in, out_in, err_in = self.run_cli("batch.py", ["init-novel", "--novel", "SYNTH_ADOPT", "--title", "Adopted Novel", "--primary-genre", "xianxia_cultivation"])
        self.assertEqual(rc_in, 0, (out_in, err_in))
        ndir = self.ws / "novels" / "SYNTH_ADOPT"
        prof_p = ndir / "NOVEL_PROFILE.json"
        prof = json.loads(prof_p.read_text(encoding="utf-8"))
        prof["source_authority_state"] = "PINNED_PRIMARY"
        prof["editions"][0]["status"] = "PRIMARY"
        _write_json(prof_p, prof)

        adopt_deltas = ndir / "staging" / "adopt_deltas.jsonl"
        adopt_deltas_bytes = cm.dump_jsonl_bytes(
            [
                {
                    "delta_id": "DLT_ADOPT_01",
                    "target": "CHAPTER_MAP.csv",
                    "op": "add",
                    "row": {
                        "canonical_chapter": "1", "physical_index": "1", "logical_index": "1", "publish_index": "1",
                        "edition_id": "default", "title": "第1章 一",
                        "status": "ADOPTED_EXTERNAL_POSTED", "posted": "true",
                        "posted_reader_relpath": "", "chapter_byte_sha256": "", "notes": "adopted_external:hako_ch1",
                    },
                },
                {
                    "delta_id": "DLT_ADOPT_01",
                    "target": "CHAPTER_MAP.csv",
                    "op": "add",
                    "row": {
                        "canonical_chapter": "2", "physical_index": "2", "logical_index": "2", "publish_index": "2",
                        "edition_id": "default", "title": "第2章 二",
                        "status": "NORMAL", "posted": "false",
                        "posted_reader_relpath": "", "chapter_byte_sha256": "", "notes": "unposted_gap",
                    },
                },
                {
                    "delta_id": "DLT_ADOPT_01",
                    "target": "CHAPTER_MAP.csv",
                    "op": "add",
                    "row": {
                        "canonical_chapter": "3", "physical_index": "3", "logical_index": "3", "publish_index": "3",
                        "edition_id": "default", "title": "第3章 三",
                        "status": "ADOPTED_EXTERNAL_POSTED", "posted": "true",
                        "posted_reader_relpath": "", "chapter_byte_sha256": "", "notes": "adopted_external:hako_ch3",
                    },
                },
            ]
        )
        _write_bytes(adopt_deltas, adopt_deltas_bytes)
        adopt_deltas_sha = _sha256(adopt_deltas_bytes)

        # P1-5: Missing deltas_sha256 or tampered deltas payload MUST be rejected!
        adopt_rcpt = ndir / "staging" / "adoption_manifest.json"
        _write_json(
            adopt_rcpt,
            {
                "ceo_approved": True,
                "novel_id": "SYNTH_ADOPT",
                "primary_edition_id": "default",
                "initial_authority_version": 1,
                "input_manifest_sha256": out_sc["input_manifest_sha256"],
            },
        )
        rc_nodsha, out_nodsha, _ = self.run_cli(
            "guarded_patch.py",
            ["commit-deltas", "--novel", "SYNTH_ADOPT", "--stage-context", "new-adoption", "--adoption-receipt", str(adopt_rcpt), "--deltas", str(adopt_deltas)],
        )
        self.assertEqual(rc_nodsha, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_nodsha["code"], "INVALID_ADOPTION_RECEIPT")

        _write_json(
            adopt_rcpt,
            {
                "ceo_approved": True,
                "novel_id": "SYNTH_ADOPT",
                "primary_edition_id": "default",
                "initial_authority_version": 1,
                "input_manifest_sha256": out_sc["input_manifest_sha256"],
                "deltas_sha256": "f" * 64,
            },
        )
        rc_baddsha, out_baddsha, _ = self.run_cli(
            "guarded_patch.py",
            ["commit-deltas", "--novel", "SYNTH_ADOPT", "--stage-context", "new-adoption", "--adoption-receipt", str(adopt_rcpt), "--deltas", str(adopt_deltas)],
        )
        self.assertEqual(rc_baddsha, cm.EXIT_CONFLICT)
        self.assertEqual(out_baddsha["code"], "ADOPTION_DELTAS_SHA_MISMATCH")

        _write_json(
            adopt_rcpt,
            {
                "ceo_approved": True,
                "novel_id": "SYNTH_ADOPT",
                "primary_edition_id": "default",
                "initial_authority_version": 1,
                "input_manifest_sha256": out_sc["input_manifest_sha256"],
                "deltas_sha256": adopt_deltas_sha,
            },
        )
        rc_ad, out_ad, err_ad = self.run_cli(
            "guarded_patch.py",
            ["commit-deltas", "--novel", "SYNTH_ADOPT", "--stage-context", "new-adoption", "--adoption-receipt", str(adopt_rcpt), "--deltas", str(adopt_deltas)],
        )
        self.assertEqual(rc_ad, 0, (out_ad, err_ad))
        # Idempotent crash-retry with exact (delta_id, input_manifest_sha256, deltas_sha256) returns NOOP (exit 0)
        rc_retry, out_retry, _ = self.run_cli(
            "guarded_patch.py",
            ["commit-deltas", "--novel", "SYNTH_ADOPT", "--stage-context", "new-adoption", "--adoption-receipt", str(adopt_rcpt), "--deltas", str(adopt_deltas)],
        )
        self.assertEqual(rc_retry, 0, out_retry)
        self.assertEqual(out_retry["status"], "NOOP")

        # Tampered retry reusing same delta_id with modified JSONL MUST NOT return NOOP!
        adopt_deltas_tamp = ndir / "staging" / "adopt_deltas_tamp.jsonl"
        tamp_bytes = cm.dump_jsonl_bytes([{"delta_id": "DLT_ADOPT_01", "target": "MASTER_GLOSSARY.json", "op": "add", "term": _make_master_term("T_TAMP", "刀", "Đao")}])
        _write_bytes(adopt_deltas_tamp, tamp_bytes)
        adopt_rcpt_tamp = ndir / "staging" / "adoption_manifest_tamp.json"
        _write_json(
            adopt_rcpt_tamp,
            {
                "ceo_approved": True,
                "novel_id": "SYNTH_ADOPT",
                "primary_edition_id": "default",
                "initial_authority_version": 1,
                "input_manifest_sha256": out_sc["input_manifest_sha256"],
                "deltas_sha256": _sha256(tamp_bytes),
            },
        )
        rc_tamp, out_tamp, _ = self.run_cli(
            "guarded_patch.py",
            ["commit-deltas", "--novel", "SYNTH_ADOPT", "--stage-context", "new-adoption", "--adoption-receipt", str(adopt_rcpt_tamp), "--deltas", str(adopt_deltas_tamp)],
        )
        self.assertEqual(rc_tamp, cm.EXIT_CONFLICT)
        self.assertEqual(out_tamp["code"], "ADOPTION_RECEIPT_ALREADY_CONSUMED")

        # Second distinct adoption on mature novel MUST fail closed (ADOPTION_RECEIPT_ALREADY_CONSUMED)
        adopt_deltas2 = ndir / "staging" / "adopt_deltas2.jsonl"
        ad2_bytes = cm.dump_jsonl_bytes([{"delta_id": "DLT_ADOPT_02", "target": "MASTER_GLOSSARY.json", "op": "add", "term": _make_master_term("T_LATE", "剑", "Kiếm")}])
        _write_bytes(adopt_deltas2, ad2_bytes)
        adopt_rcpt2 = ndir / "staging" / "adoption_manifest2.json"
        _write_json(
            adopt_rcpt2,
            {
                "ceo_approved": True,
                "novel_id": "SYNTH_ADOPT",
                "primary_edition_id": "default",
                "initial_authority_version": 1,
                "input_manifest_sha256": out_sc["input_manifest_sha256"],
                "deltas_sha256": _sha256(ad2_bytes),
            },
        )
        rc_ad2, out_ad2, _ = self.run_cli(
            "guarded_patch.py",
            ["commit-deltas", "--novel", "SYNTH_ADOPT", "--stage-context", "new-adoption", "--adoption-receipt", str(adopt_rcpt2), "--deltas", str(adopt_deltas2)],
        )
        self.assertEqual(rc_ad2, cm.EXIT_CONFLICT)
        self.assertEqual(out_ad2["code"], "ADOPTION_RECEIPT_ALREADY_CONSUMED")

        # Rolling back ADOPTED_EXTERNAL_POSTED row MUST be blocked by POSTED guard!
        rc_rb, out_rb, _ = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_ADOPT", "--delta-id", "DLT_ADOPT_01"])
        self.assertEqual(rc_rb, cm.EXIT_CONFLICT)
        self.assertEqual(out_rb["code"], "POSTED_CHAPTER_GUARD")

        # mark-posted on ADOPTED_EXTERNAL_POSTED without republish receipt fails CONFLICT; with receipt upgrades to NORMAL + SHA!
        rc_st, out_st, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_ADOPT", "--range", "1-3", "--session", "S_AD"])
        self.assertEqual(rc_st, 0)
        bdir = ndir / "batches" / out_st["batch_id"]
        # Tier2-P1-2: Normal batch stage-context MUST NOT be able to introduce ADOPTED_EXTERNAL_POSTED rows!
        bad_batch_adopt = bdir / "staging" / "bad_batch_adopt.jsonl"
        _write_bytes(
            bad_batch_adopt,
            cm.dump_jsonl_bytes(
                [
                    {
                        "delta_id": "DLT_BAD_BATCH_ADOPT",
                        "target": "CHAPTER_MAP.csv",
                        "op": "add",
                        "row": {
                            "canonical_chapter": "4", "physical_index": "4", "logical_index": "4", "publish_index": "4",
                            "edition_id": "default", "title": "第4章 四",
                            "status": "ADOPTED_EXTERNAL_POSTED", "posted": "true",
                            "posted_reader_relpath": "", "chapter_byte_sha256": "", "notes": "adopted_external:forged",
                        },
                    }
                ]
            ),
        )
        rc_bba, out_bba, _ = self.run_cli(
            "guarded_patch.py",
            ["commit-deltas", "--novel", "SYNTH_ADOPT", "--batch", out_st["batch_id"], "--deltas", str(bad_batch_adopt)],
        )
        self.assertEqual(rc_bba, cm.EXIT_GATE_BLOCKED, out_bba)
        self.assertEqual(out_bba["code"], "ADOPTED_EXTERNAL_POSTED_ONLY_IN_NEW_ADOPTION")
        rdr_p = bdir / "Reader_CURRENT.txt"
        _write_bytes(rdr_p, "Chương 1: Một\n\nNội dung 1.\n\nChương 2: Hai\n\nNội dung 2.\n\nChương 3: Ba\n\nNội dung 3.\n".encode("utf-8"))
        self._mark_batch_postable(bdir, rdr_p)
        rc_mp_no, out_mp_no, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_ADOPT", "--batch", out_st["batch_id"], "--range", "1-1", "--reader", str(rdr_p)])
        self.assertEqual(rc_mp_no, cm.EXIT_CONFLICT)
        rc_mp_ok, out_mp_ok, err_mp_ok = self.run_cli(
            "batch.py",
            ["mark-posted", "--novel", "SYNTH_ADOPT", "--batch", out_st["batch_id"], "--range", "1-1", "--reader", str(rdr_p), "--ceo-override", "--reason", "Republish adopted ch1"],
        )
        self.assertEqual(rc_mp_ok, 0, (out_mp_ok, err_mp_ok))
        cm_txt = (ndir / "CHAPTER_MAP.csv").read_text(encoding="utf-8")
        self.assertIn("1,1,1,1,default,第1章 一,NORMAL,true,", cm_txt)
        self.assertIn("adopted_external:", cm_txt)
        self.assertIn("3,3,3,3,default,第3章 三,ADOPTED_EXTERNAL_POSTED,true,", cm_txt)

    def test_personal_presets_snapshot_legacy_init_preset_refresh_rollback_and_tier3_human_gate(self) -> None:
        # 1. zh hygiene <= 200 char & non-dialogue opener guard
        self.assertTrue(cm.is_zh_hygiene_noise_line("求月票！"))
        self.assertTrue(cm.is_zh_hygiene_noise_line("（本章完）"))
        self.assertFalse(cm.is_zh_hygiene_noise_line("“求月票什么的，书铺掌柜才不在乎。”"))
        self.assertFalse(cm.is_zh_hygiene_noise_line("请点击下一页继续阅读" + "正文描写" * 60))

        # 2. preset-list & preset-scaffold (--scope tracked blocked, slug traversal blocked, user > tracked wins!)
        rc_blk, out_blk, _ = self.run_cli("batch.py", ["preset-scaffold", "--slug", "my_custom", "--scope", "tracked"])
        self.assertEqual(rc_blk, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_blk["code"], "TRACKED_PRESET_REQUIRES_TIER3_HUMAN_REVIEW")

        rc_trav, _, _ = self.run_cli("batch.py", ["preset-scaffold", "--slug", "../escape", "--scope", "user"])
        self.assertNotEqual(rc_trav, 0)

        rc_sc, out_sc, err_sc = self.run_cli("batch.py", ["preset-scaffold", "--slug", "xianxia_cultivation", "--scope", "user", "--from", "xianxia_cultivation"])
        self.assertEqual(rc_sc, 0, (out_sc, err_sc))
        rc_pl, out_pl, _ = self.run_cli("batch.py", ["preset-list"])
        self.assertEqual(rc_pl, 0)
        xx_entry = [p for p in out_pl["presets"] if p["slug"] == "xianxia_cultivation"][0]
        self.assertEqual(xx_entry["active_origin"], "user")
        self.assertTrue(xx_entry["overrides_tracked"])

        # 3. init-novel seals reproducible staging/seeded_preset_snapshot/ + preset_snapshot_sha256
        rc_in, out_in, err_in = self.run_cli("batch.py", ["init-novel", "--novel", "SYNTH_SNAP", "--primary-genre", "xianxia_cultivation"])
        self.assertEqual(rc_in, 0, (out_in, err_in))
        ndir_s = self.ws / "novels" / "SYNTH_SNAP"
        prof_s = json.loads((ndir_s / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
        self.assertRegex(prof_s["preset_snapshot_sha256"], r"^[0-9a-f]{64}$")
        self.assertTrue((ndir_s / "staging" / "seeded_preset_snapshot" / "snapshot_manifest.json").is_file())

        # 4. Legacy novel missing snapshot fails closed MISSING_PRESET_SNAPSHOT_BASELINE -> init-preset-snapshot -> preset-refresh + forbidden target block + rollback!
        ndir_leg = self.create_novel("SYNTH_LEG_SNAP")
        live_preset = self.ws / "presets" / "genres" / "mystery_forensic_crime.md"
        live_p_sha = cm.sha256_file(live_preset)

        # 4a. Missing snapshot baseline fails closed
        ref_d = ndir_leg / "staging" / "ref.jsonl"
        _write_bytes(
            ref_d,
            cm.dump_jsonl_bytes(
                [
                    {
                        "delta_id": "DLT_PREF_01",
                        "target": "NOVEL_PROFILE.json",
                        "mode": "patch_keys",
                        "rule_action": "replace_future_config",
                        "operator_approved": True,
                        "preset_relpath": "presets/genres/mystery_forensic_crime.md",
                        "old_sha256": None,
                        "new_sha256": live_p_sha,
                        "key_patches": {
                            "effective_config.zh_hygiene_max_line_chars": {"expected_before": 200, "after": 180},
                            "effective_config.future_batch_overrides": {"expected_before": None, "after": {"note": "preset_v110"}},
                        },
                    }
                ]
            ),
        )
        rc_miss, out_miss, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_LEG_SNAP", "--stage-context", "preset-refresh", "--deltas", str(ref_d)])
        self.assertEqual(rc_miss, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_miss["code"], "MISSING_PRESET_SNAPSHOT_BASELINE")

        # 4b. init-preset-snapshot with primary + secondary mixin seals baseline without mutating locked authority files
        cm_sha_before = cm.sha256_file(ndir_leg / "CHAPTER_MAP.csv")
        mg_sha_before = cm.sha256_file(ndir_leg / "MASTER_GLOSSARY.json")
        mixin_preset = self.ws / "presets" / "genres" / "hybrid_rulebreaker.md"
        mixin_base_sha = cm.sha256_file(mixin_preset)
        rc_ips, out_ips, err_ips = self.run_cli(
            "batch.py",
            ["init-preset-snapshot", "--novel", "SYNTH_LEG_SNAP", "--primary-genre", "mystery_forensic_crime", "--secondary-mixin", "hybrid_rulebreaker"],
        )
        self.assertEqual(rc_ips, 0, (out_ips, err_ips))
        self.assertEqual(cm.sha256_file(ndir_leg / "CHAPTER_MAP.csv"), cm_sha_before)
        self.assertEqual(cm.sha256_file(ndir_leg / "MASTER_GLOSSARY.json"), mg_sha_before)
        snap_sha_before = json.loads((ndir_leg / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))["preset_snapshot_sha256"]

        # 4c. Forbidden targets (CHAPTER_MAP.csv, MASTER_GLOSSARY.json, NEGATIVE_KEEP.jsonl) hard-blocked!
        for bad_tgt in ("CHAPTER_MAP.csv", "MASTER_GLOSSARY.json", "NEGATIVE_KEEP.jsonl"):
            bad_d = ndir_leg / "staging" / f"bad_{bad_tgt}.jsonl"
            _write_bytes(
                bad_d,
                cm.dump_jsonl_bytes(
                    [
                        {
                            "target": bad_tgt,
                            "op": "add",
                            "rule_action": "additive_rule",
                            "operator_approved": True,
                            "preset_relpath": "presets/genres/mystery_forensic_crime.md",
                            "old_sha256": live_p_sha,
                            "new_sha256": live_p_sha,
                        }
                    ]
                ),
            )
            rc_bt, out_bt, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_LEG_SNAP", "--stage-context", "preset-refresh", "--deltas", str(bad_d)])
            self.assertEqual(rc_bt, cm.EXIT_GATE_BLOCKED)
            self.assertEqual(out_bt["code"], "PRESET_REFRESH_FORBIDDEN_TARGET")

        # P2-6: Whole-object effective_config replacement MUST be blocked (only child effective_config.<subkey> allowed!)
        bad_whole = ndir_leg / "staging" / "bad_whole_eff.jsonl"
        _write_bytes(
            bad_whole,
            cm.dump_jsonl_bytes(
                [
                    {
                        "delta_id": "DLT_BAD_WHOLE",
                        "target": "NOVEL_PROFILE.json",
                        "mode": "patch_keys",
                        "rule_action": "replace_future_config",
                        "operator_approved": True,
                        "preset_relpath": "presets/genres/mystery_forensic_crime.md",
                        "old_sha256": live_p_sha,
                        "new_sha256": live_p_sha,
                        "key_patches": {"effective_config": {"expected_before": None, "after": {"zh_hygiene_max_line_chars": 180}}},
                    }
                ]
            ),
        )
        rc_bw, out_bw, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_LEG_SNAP", "--stage-context", "preset-refresh", "--deltas", str(bad_whole)])
        self.assertEqual(rc_bw, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_bw["code"], "PRESET_REFRESH_PROFILE_SCOPE_VIOLATION")

        # P2-5: Modify BOTH primary preset AND an unapproved secondary mixin on disk, verify bogus old_sha256 fails AND refreshing primary leaves unapproved mixin snapshot UNCHANGED!
        user_mfc = self.ws / "user_config" / "presets" / "genres" / "mystery_forensic_crime.md"
        _write_bytes(user_mfc, live_preset.read_bytes() + b"\n- [STYLE_OPTION] Updated personal forensic rhythm.\n")
        new_user_sha = cm.sha256_file(user_mfc)
        user_mixin_unapproved = self.ws / "user_config" / "presets" / "genres" / "hybrid_rulebreaker.md"
        _write_bytes(user_mixin_unapproved, mixin_preset.read_bytes() + b"\n- [UNAPPROVED_MIXIN_DRIFT] Do not absorb!\n")

        bad_oldsha = ndir_leg / "staging" / "bad_oldsha.jsonl"
        _write_bytes(
            bad_oldsha,
            cm.dump_jsonl_bytes(
                [
                    {
                        "delta_id": "DLT_BAD_OLD",
                        "target": "NOVEL_PROFILE.json",
                        "mode": "patch_keys",
                        "rule_action": "replace_future_config",
                        "operator_approved": True,
                        "preset_relpath": "user_config/presets/genres/mystery_forensic_crime.md",
                        "old_sha256": "0" * 64,
                        "new_sha256": new_user_sha,
                        "key_patches": {"effective_config.zh_hygiene_max_line_chars": {"expected_before": 200, "after": 180}},
                    }
                ]
            ),
        )
        rc_bo, out_bo, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_LEG_SNAP", "--stage-context", "preset-refresh", "--deltas", str(bad_oldsha)])
        self.assertEqual(rc_bo, cm.EXIT_CONFLICT)
        self.assertEqual(out_bo["code"], "PRESET_REFRESH_BASELINE_SHA_MISMATCH")

        # Tier2-P2-2: Tracked preset shadowed by active user_config override MUST be rejected!
        bad_shadow = ndir_leg / "staging" / "bad_shadow.jsonl"
        _write_bytes(
            bad_shadow,
            cm.dump_jsonl_bytes(
                [
                    {
                        "delta_id": "DLT_BAD_SHADOW",
                        "target": "NOVEL_PROFILE.json",
                        "mode": "patch_keys",
                        "rule_action": "replace_future_config",
                        "operator_approved": True,
                        "preset_relpath": "presets/genres/mystery_forensic_crime.md",
                        "old_sha256": live_p_sha,
                        "new_sha256": live_p_sha,
                        "key_patches": {"effective_config.zh_hygiene_max_line_chars": {"expected_before": 200, "after": 180}},
                    }
                ]
            ),
        )
        rc_bs, out_bs, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_LEG_SNAP", "--stage-context", "preset-refresh", "--deltas", str(bad_shadow)])
        self.assertEqual(rc_bs, cm.EXIT_CONFLICT, out_bs)
        self.assertEqual(out_bs["code"], "PRESET_REFRESH_SHADOWED_BY_USER_OVERRIDE")

        ref_d_ok = ndir_leg / "staging" / "ref_ok.jsonl"
        _write_bytes(
            ref_d_ok,
            cm.dump_jsonl_bytes(
                [
                    {
                        "delta_id": "DLT_PREF_01",
                        "target": "NOVEL_PROFILE.json",
                        "mode": "patch_keys",
                        "rule_action": "replace_future_config",
                        "operator_approved": True,
                        "preset_relpath": "user_config/presets/genres/mystery_forensic_crime.md",
                        "old_sha256": live_p_sha,
                        "new_sha256": new_user_sha,
                        "key_patches": {
                            "effective_config.zh_hygiene_max_line_chars": {"expected_before": 200, "after": 180},
                            "effective_config.future_batch_overrides": {"expected_before": None, "after": {"note": "preset_v110"}},
                        },
                    }
                ]
            ),
        )
        rc_ok, out_ok, err_ok = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_LEG_SNAP", "--stage-context", "preset-refresh", "--deltas", str(ref_d_ok)])
        self.assertEqual(rc_ok, 0, (out_ok, err_ok))
        prof_after = json.loads((ndir_leg / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
        self.assertEqual(prof_after["effective_config"]["zh_hygiene_max_line_chars"], 180)
        self.assertNotEqual(prof_after["preset_snapshot_sha256"], snap_sha_before)
        # Verify unapproved mixin kept its EXACT baseline SHA and origin ("tracked") in seeded_from!
        seeded_by_slug = {f["slug"]: f for f in prof_after["effective_config"]["seeded_from"]["seeded_files"]}
        self.assertEqual(seeded_by_slug["mystery_forensic_crime"]["sha256"], new_user_sha)
        self.assertEqual(seeded_by_slug["hybrid_rulebreaker"]["sha256"], mixin_base_sha)
        self.assertEqual(seeded_by_slug["hybrid_rulebreaker"]["origin"], "tracked")

        # P2-7: Verify effective_config.zh_hygiene_max_line_chars (180 vs 200) ACTUALLY governs probe-source --novel AND check-source on a 190-char noise line!
        noise_190 = "请点击下一页继续阅读" + ("填充" * 90)  # 10 + 180 = 190 chars (between 180 and 200!)
        self.assertEqual(len(noise_190), 190)
        hyg_src = ndir_leg / "SOURCE" / "ORIGINAL" / "hyg_190.txt"
        _write_bytes(hyg_src, f"第1章 卫生测试\n\n正文内容完整。\n\n{noise_190}\n".encode("utf-8"))
        rc_ps180, out_ps180, err_ps180 = self.run_cli("batch.py", ["probe-source", "--source", str(hyg_src), "--novel", "SYNTH_LEG_SNAP"])
        self.assertEqual(rc_ps180, 0, (out_ps180, err_ps180))
        self.assertEqual(out_ps180["zh_hygiene_max_line_chars"], 180)
        self.assertEqual(out_ps180["zh_hygiene_noise_line_count"], 0)

        # Also test P2-6 rollback after an unrelated profile edit (notes) succeeds cleanly!
        prof_edit_notes = copy.deepcopy(prof_after)
        prof_edit_notes["notes"] = "unrelated concurrent note edit"
        _write_json(ndir_leg / "NOVEL_PROFILE.json", prof_edit_notes)

        rc_rb, out_rb, err_rb = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_LEG_SNAP", "--delta-id", "DLT_PREF_01"])
        self.assertEqual(rc_rb, 0, (out_rb, err_rb))
        prof_rb = json.loads((ndir_leg / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
        self.assertEqual(prof_rb["preset_snapshot_sha256"], snap_sha_before)
        self.assertEqual(prof_rb["effective_config"]["zh_hygiene_max_line_chars"], 200)
        self.assertEqual(prof_rb["notes"], "unrelated concurrent note edit")
        self.assertNotIn("future_batch_overrides", prof_rb["effective_config"])

        # After rollback back to 200, the exact same 190-char noise line IS flagged in probe-source --novel & check-source!
        rc_ps200, out_ps200, err_ps200 = self.run_cli("batch.py", ["probe-source", "--source", str(hyg_src), "--novel", "SYNTH_LEG_SNAP"])
        self.assertEqual(rc_ps200, 0, (out_ps200, err_ps200))
        self.assertEqual(out_ps200["zh_hygiene_max_line_chars"], 200)
        self.assertEqual(out_ps200["zh_hygiene_noise_line_count"], 1)
        rc_st_h, out_st_h, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_LEG_SNAP", "--range", "1-1", "--session", "S_HYG"])
        self.assertEqual(rc_st_h, 0, out_st_h)
        rc_cs_h, out_cs_h, err_cs_h = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_LEG_SNAP", "--batch", out_st_h["batch_id"], "--source", str(hyg_src)])
        self.assertEqual(rc_cs_h, 0, (out_cs_h, err_cs_h))
        self.assertEqual(out_cs_h["zh_hygiene_max_line_chars"], 200)
        self.assertEqual(out_cs_h["zh_hygiene_noise_line_count"], 1)

        # 5. Tier-3 system-apply targeting presets/** requires --human-review-receipt!
        with tempfile.TemporaryDirectory(prefix="nwu_t3_preset_") as t3_tmp:
            t3_ws = Path(os.path.realpath(t3_tmp))
            self._seed_workspace(t3_ws, include_mini_test_helpers=True)
            t_rel = "presets/genres/hybrid_rulebreaker.md"
            orig_b = (t3_ws / t_rel).read_bytes()
            cand_p = t3_ws / "shared" / "system_patches" / "pending" / "_cand_preset.md"
            res_sha = _write_bytes(cand_p, orig_b + b"\n<!-- Tier-3 preset test -->\n")
            prop_p = t3_ws / "shared" / "system_patches" / "pending" / "_prop_preset.json"
            _write_json(
                prop_p,
                {
                    "patch_id": "PATCH_PRESET_01",
                    "summary": "Tier-3 preset test",
                    "changes": [{"target_relpath": t_rel, "base_sha256": _sha256(orig_b), "result_sha256": res_sha, "candidate_relpath": "shared/system_patches/pending/_cand_preset.md"}],
                },
            )
            rc_st, out_st, err_st = self.run_cli("integrity.py", ["system-stage", "--proposal", str(prop_p)], workspace=t3_ws)
            self.assertEqual(rc_st, 0, (out_st, err_st))
            qa_p = t3_ws / "shared" / "system_patches" / "pending" / "_qa_preset.json"
            _write_json(qa_p, {"patch_id": "PATCH_PRESET_01", "candidate_bundle_sha256": out_st["candidate_bundle_sha256"], "review_mode": "INDEPENDENT", "verdict": "PASS"})

            # Without --approve-presets --reason -> blocked!
            rc_no_hr, out_no_hr, _ = self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_PRESET_01", "--qa-receipt", str(qa_p)], workspace=t3_ws)
            self.assertEqual(rc_no_hr, cm.EXIT_GATE_BLOCKED)
            self.assertEqual(out_no_hr["code"], "PRESET_HUMAN_REVIEW_REQUIRED")

            # With valid --approve-presets --reason -> APPLIED_VERIFIED!
            rc_yes_hr, out_yes_hr, err_yes_hr = self.run_cli(
                "integrity.py",
                ["system-apply", "--patch-id", "PATCH_PRESET_01", "--qa-receipt", str(qa_p), "--approve-presets", "--reason", "Owner approved preset refinement"],
                workspace=t3_ws,
            )
            self.assertEqual(rc_yes_hr, 0, (out_yes_hr, err_yes_hr))
            self.assertEqual(out_yes_hr["status"], "APPLIED_VERIFIED")
            self.assertEqual(out_yes_hr["quiescence_level"], "LEVEL_1_NON_BLOCKING")

    def test_legacy_v104_backward_compatibility_fixture_smoke(self) -> None:
        # Legacy v1.0.4 novel & batch missing ALL v1.1.0 optional keys runs full Lane A + hard-locks switch-w3-lane after RAW0!
        src_txt = "第1章 旧版测试\n\n陆昭立于九霄青莲剑阵之前，俯视脚下深渊，正文内容非常完整，用于验证向后兼容性。\n"
        ndir, bdir, bid = self._setup_w2_verified_batch("SYNTH_V104", src_txt, range_expr="1-1", w3_lane="external_tbl", session_id="S_LEG")

        # Strip ALL v1.1.0 optional keys from NOVEL_PROFILE.json & BATCH_STATE.json to simulate pure v1.0.4 on disk!
        bs_p = bdir / "BATCH_STATE.json"
        bs_leg = json.loads(bs_p.read_text(encoding="utf-8"))
        for k in ("w3_lane", "w3_lane_generation", "raw0_origin", "w3_merged_raw0_sha", "w3_chunks", "w3_translator_sessions", "w3_contamination_flag"):
            bs_leg.pop(k, None)
        _write_json(bs_p, bs_leg)

        # Pre-RAW0 legacy batch CAN switch freely to Lane B and back to Lane A
        self.assertEqual(self.run_cli("batch.py", ["switch-w3-lane", "--novel", "SYNTH_V104", "--batch", bid, "--lane", "agent_direct", "--session", "S_LEG"])[0], 0)
        self.assertEqual(self.run_cli("batch.py", ["switch-w3-lane", "--novel", "SYNTH_V104", "--batch", bid, "--lane", "external_tbl", "--session", "S_LEG"])[0], 0)

        # Strip again & bind RAW0 via Lane A (no --origin passed) -> verify switch-w3-lane is hard-locked even if raw0_origin is absent!
        bs_leg2 = json.loads(bs_p.read_text(encoding="utf-8"))
        bs_leg2.pop("raw0_origin", None)
        _write_json(bs_p, bs_leg2)

        raw0_in = bdir / "staging" / "tbl_raw0.txt"
        _write_bytes(raw0_in, "Chương 1: Kiểm thử bản cũ\n\nNội dung bản dịch tiếng Việt hoàn chỉnh để xác minh tương thích ngược.\n".encode("utf-8"))
        rc_in, out_in, err_in = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_V104", "--batch", bid, "--raw0", str(raw0_in), "--delivery-id", "DEL_W3"])
        self.assertEqual(rc_in, 0, (out_in, err_in))

        # Manually remove raw0_origin to simulate a pre-v1.1.0 batch that already had raw0_sha bound before upgrading!
        bs_leg3 = json.loads(bs_p.read_text(encoding="utf-8"))
        bs_leg3.pop("raw0_origin", None)
        _write_json(bs_p, bs_leg3)
        rc_sw, out_sw, _ = self.run_cli("batch.py", ["switch-w3-lane", "--novel", "SYNTH_V104", "--batch", bid, "--lane", "agent_direct", "--session", "S_LEG"])
        self.assertEqual(rc_sw, cm.EXIT_CONFLICT)
        self.assertEqual(out_sw["code"], "W3_LANE_LOCKED_AFTER_RAW0")


class TestV111R15Fixes(HelperTestBase):
    """Comprehensive positive & negative regression coverage for R15/v1.1.1 fixes and features."""

    def _w2_setup(
        self,
        novel_id: str,
        src_text: str,
        *,
        range_expr: str = "1-2",
        master_terms: list[dict[str, Any]] | None = None,
        batch_terms: list[dict[str, Any]] | None = None,
        w3_lane: str = "external_tbl",
    ) -> tuple[Path, Path, str]:
        ndir = self.create_novel(novel_id, master_terms=master_terms or [])
        rc_s, out_s, err_s = self.run_cli("batch.py", ["start", "--novel", novel_id, "--range", range_expr, "--w3-lane", w3_lane, "--session", "S_TEST"])
        self.assertEqual(rc_s, 0, (out_s, err_s))
        bid = out_s["batch_id"]
        bdir = ndir / "batches" / bid
        src_p = ndir / "SOURCE" / "ORIGINAL" / f"{novel_id}_{bid}.txt"
        _write_bytes(src_p, src_text.encode("utf-8"))
        rc_cs, out_cs, err_cs = self.run_cli("batch.py", ["check-source", "--novel", novel_id, "--batch", bid, "--source", str(src_p), "--build-map"])
        self.assertEqual(rc_cs, 0, (out_cs, err_cs))
        bg_terms = batch_terms if batch_terms is not None else [{"source": "陆昭", "target": "Lục Chiêu", "category": "character"}]
        _write_json(bdir / "BATCH_GLOSSARY.json", {"name": f"{novel_id}_{bid}", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": bg_terms})
        _write_bytes(bdir / "STYLE.yaml", b"translation: |-\n  Natural Vietnamese prose.\n")
        dec_p = bdir / "staging" / "w2_dec.json"
        _write_json(dec_p, {"w4_watchlist": []})
        rcpt_p = bdir / "deliveries" / "DEL_OK_receipt.json"
        _write_json(
            rcpt_p,
            {
                "delivery_id": "DEL_OK",
                "novel_id": novel_id,
                "edition_id": "ed_main",
                "batch_id": bid,
                "lineage_proven": True,
                "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"),
                "source_clean_sha": cm.sha256_file(bdir / "SOURCE_CLEAN.txt"),
                "batch_glossary_sha": cm.sha256_file(bdir / "BATCH_GLOSSARY.json"),
                "style_yaml_sha": cm.sha256_file(bdir / "STYLE.yaml"),
                "w4_watchlist": [],
            },
        )
        rc_v, out_v, err_v = self.run_cli(
            "integrity.py",
            [
                "verify-w2-delivery",
                "--novel", novel_id,
                "--batch", bid,
                "--out-dir", str(bdir / "deliveries" / "DEL_OK"),
                "--delivery-receipt", str(rcpt_p),
                "--w2-decisions", str(dec_p),
            ],
        )
        self.assertEqual(rc_v, 0, (out_v, err_v))
        return ndir, bdir, bid

    def test_g01_vip_paywall_stub_before_prior_excluded_and_dialogue_ok(self) -> None:
        ndir = self.create_novel("SYNTH_G01")
        rc_s, out_s, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_G01", "--range", "1-3", "--session", "S_G01"])
        self.assertEqual(rc_s, 0)
        bid = out_s["batch_id"]
        bdir = ndir / "batches" / bid

        src_txt = (
            "第1章 包厢\n\n"
            "他压低声音说：“VIP包厢在三楼，你先上去。”\n\n"
            "第2章 短章\n\n"
            "他收好VIP卡，推门走进夜色。\n\n"
            "第3章 付费\n\n"
            "本章为VIP章节，请订阅正版后继续阅读。\n"
        )
        src_p = ndir / "SOURCE" / "ORIGINAL" / "g01_src.txt"
        _write_bytes(src_p, src_txt.encode("utf-8"))

        # Simulate Ch3 previously marked excluded; VIP paywall stub MUST NOT auto-restore Ch3 to NORMAL!
        bs_p = bdir / "BATCH_STATE.json"
        bs_doc = json.loads(bs_p.read_text(encoding="utf-8"))
        bs_doc["chapters"]["3"]["state"] = "excluded"
        bs_doc["active_chapters"] = [1, 2]
        bs_doc["releasable_chapters"] = [1, 2]
        _write_json(bs_p, bs_doc)

        rc_excl, out_excl, err_excl = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_G01", "--batch", bid, "--source", str(src_p), "--build-map"])
        self.assertEqual(rc_excl, 0, (out_excl, err_excl))
        self.assertEqual(out_excl["active_chapters"], [1, 2])
        self.assertEqual(out_excl["excluded_chapters"], [3])
        self.assertEqual(out_excl["vip_paywall_stub_chapters"], [3])

        # Fresh active batch on separate novel (Ch3 not excluded) MUST hard-block VIP stub as BODY_MISSING (exit 3)
        ndir2 = self.create_novel("SYNTH_G01B")
        rc_s2, out_s2, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_G01B", "--range", "1-3", "--session", "S_G01_2"])
        self.assertEqual(rc_s2, 0, out_s2)
        bid2 = out_s2["batch_id"]
        src_p2 = ndir2 / "SOURCE" / "ORIGINAL" / "g01_src.txt"
        _write_bytes(src_p2, src_txt.encode("utf-8"))
        rc_blk, out_blk, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_G01B", "--batch", bid2, "--source", str(src_p2), "--build-map"])
        self.assertEqual(rc_blk, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_blk["details"]["vip_paywall_stub_chapters"], [3])
        self.assertEqual(out_blk["details"]["body_missing_active"], [3])

    def test_g03_line_keep_scoped_ceo_lock_receipt_multilocus_and_downgrade(self) -> None:
        terms = [_make_master_term("T_SWORD", "魔剑", "Ma Kiếm", target_lock="ceo_lock", category="entity.item")]
        src = "第1章 试炼\n\n旧词一出现。\n\n旧词二出现。\n\n魔剑出鞘。\n\n第2章 归途\n\n风起。\n"
        ndir, bdir, bid = self._w2_setup("SYNTH_G03", src, master_terms=terms, batch_terms=[{"source": "魔剑", "target": "Ma Kiếm", "category": "item"}])
        raw0_in = bdir / "staging" / "raw0.txt"
        raw0_text = (
            "Chương 1: Thử Luyện\n\n"
            "Bản dịch 旧 một xuất hiện.\n\n"
            "Bản dịch 旧 hai xuất hiện.\n\n"
            "Ma Kiếm xuất vỏ.\n\n"
            "Chương 2: Quy Đồ\n\n"
            "Gió nổi.\n"
        )
        _write_bytes(raw0_in, raw0_text.encode("utf-8"))
        rc_in, out_in, err_in = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_G03", "--batch", bid, "--raw0", str(raw0_in), "--delivery-id", "DEL_OK"])
        self.assertEqual(rc_in, 0, (out_in, err_in))

        # Add 2 distinct NEGATIVE_KEEP loci with identical (chapter_id=1, source_exact="旧")
        nk1 = {"keep_id": "KEEP_L3", "chapter_id": 1, "scope": "line", "coord_mode": "absolute_line", "anchor_ref": "L3", "source_exact": "旧", "verdict_tag": "KEEP_INTENTIONAL", "type": "usage_correct", "reason": "Keep L3 only", "provenance": "test", "unchanged_verified": True}
        nk2 = {"keep_id": "KEEP_P2", "chapter_id": 1, "scope": "line", "coord_mode": "nonempty_index", "anchor_ref": "P2:Bản dịch 旧 một", "source_exact": "旧", "verdict_tag": "CEO_LOCK_KEEP", "type": "ceo_lock", "reason": "Locked at P2", "provenance": "test", "unchanged_verified": True}
        d_nk = bdir / "staging" / "nk_multi.jsonl"
        d_nk.write_text(
            json.dumps({"delta_id": "DLT_NK_2", "target": "NEGATIVE_KEEP.jsonl", "op": "upsert", "record": nk1}, ensure_ascii=False) + "\n"
            + json.dumps({"delta_id": "DLT_NK_2", "target": "NEGATIVE_KEEP.jsonl", "op": "upsert", "record": nk2}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        rc_dnk, out_dnk, err_dnk = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_G03", "--batch", bid, "--deltas", str(d_nk)])
        self.assertEqual(rc_dnk, 0, (out_dnk, err_dnk))
        nk_live = cm.read_negative_keep(self.ws, ndir)
        self.assertEqual(len(nk_live), 2)

        # Sibling line L5 cleanly allowed; anchored line L3 blocked!
        rsha = cm.sha256_file(bdir / "Reader_CURRENT.txt")
        p_sib = bdir / "staging" / "p_sib.json"
        _write_json(p_sib, {"expected_before_sha": rsha, "coord_mode": "absolute_line", "edits": [{"line": 5, "expected_before": "Bản dịch 旧 hai xuất hiện.", "replacement": "Bản dịch cựu hai xuất hiện."}]})
        rc_ps, out_ps, err_ps = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_G03", "--batch", bid, "--patch-file", str(p_sib)])
        self.assertEqual(rc_ps, 0, (out_ps, err_ps))

        rsha2 = cm.sha256_file(bdir / "Reader_CURRENT.txt")
        p_hit = bdir / "staging" / "p_hit.json"
        _write_json(p_hit, {"expected_before_sha": rsha2, "coord_mode": "absolute_line", "edits": [{"line": 3, "expected_before": "Bản dịch 旧 một xuất hiện.", "replacement": "Bản dịch cựu một xuất hiện."}]})
        rc_ph, out_ph, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_G03", "--batch", bid, "--patch-file", str(p_hit)])
        self.assertEqual(rc_ph, cm.EXIT_CONFLICT, out_ph)
        self.assertEqual(out_ph["code"], "NEGATIVE_KEEP_VIOLATION")

        # Ambiguous NEGATIVE_KEEP delete fails closed
        d_amb = bdir / "staging" / "nk_amb.jsonl"
        d_amb.write_text(json.dumps({"delta_id": "DLT_AMB", "target": "NEGATIVE_KEEP.jsonl", "op": "delete", "chapter_id": 1, "source_exact": "旧", "allow_overwrite": True}, ensure_ascii=False) + "\n", encoding="utf-8")
        rc_amb, out_amb, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_G03", "--batch", bid, "--deltas", str(d_amb)])
        self.assertEqual(rc_amb, cm.EXIT_CONFLICT)
        self.assertEqual(out_amb["code"], "AMBIGUOUS_NEGATIVE_KEEP_DELETE")

        # ceo_lock edit blocked without --ceo-override --reason; unlocked cleanly WITH --ceo-override --reason!
        before_l7 = "Ma Kiếm xuất vỏ."
        after_l7 = "Thần Kiếm xuất vỏ."
        p_lock = bdir / "staging" / "p_lock.json"
        _write_json(p_lock, {"expected_before_sha": rsha2, "coord_mode": "absolute_line", "edits": [{"line": 7, "expected_before": before_l7, "replacement": after_l7}]})
        rc_lb, out_lb, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_G03", "--batch", bid, "--patch-file", str(p_lock)])
        self.assertEqual(rc_lb, cm.EXIT_CONFLICT)
        self.assertEqual(out_lb["code"], "CEO_LOCK_VIOLATION")

        rc_lok, out_lok, err_lok = self.run_cli(
            "guarded_patch.py",
            ["apply-reader", "--novel", "SYNTH_G03", "--batch", bid, "--patch-file", str(p_lock), "--ceo-override", "--reason", "Owner changed Ma Kiem to Than Kiem"],
        )
        self.assertEqual(rc_lok, 0, (out_lok, err_lok))

        # ceo_lock downgrade in MASTER_GLOSSARY without --ceo-override --reason blocked; mismatched op_item edition_id also blocked!
        cur_t = json.loads((ndir / "MASTER_GLOSSARY.json").read_text(encoding="utf-8"))["terms"][0]
        bad_t = dict(cur_t, target_lock="none")
        d_dg = bdir / "staging" / "dg.jsonl"
        d_dg.write_text(json.dumps({"delta_id": "DLT_DG", "target": "MASTER_GLOSSARY.json", "op": "update", "term": bad_t, "allow_overwrite": True}, ensure_ascii=False) + "\n", encoding="utf-8")
        rc_dg, out_dg, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_G03", "--batch", bid, "--deltas", str(d_dg)])
        self.assertEqual(rc_dg, cm.EXIT_CONFLICT)
        self.assertEqual(out_dg["code"], "CEO_LOCK_VIOLATION")

        upd_t = dict(cur_t, target="Thần Kiếm X")
        d_wed = bdir / "staging" / "d_wed.jsonl"
        d_wed.write_text(
            json.dumps({"delta_id": "DLT_WED", "target": "MASTER_GLOSSARY.json", "op": "update", "edition_id": "ed_foreign", "term": upd_t, "allow_overwrite": True}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        rc_wed, out_wed, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_G03", "--batch", bid, "--deltas", str(d_wed), "--ceo-override", "--reason", "Wrong edition test"])
        self.assertEqual(rc_wed, cm.EXIT_CONFLICT)
        self.assertEqual(out_wed["code"], "CEO_LOCK_VIOLATION")

    def test_g04_a51_latest_verdict_release_hold_mid_hold_and_heading_lock(self) -> None:
        src = "第1章 第一\n\n第一段。\n\n第2章 第二\n\n第二段。\n\n第3章 第三\n\n第三段。\n"
        ndir, bdir, bid = self._w2_setup("SYNTH_G04", src, range_expr="1-3", batch_terms=[])
        raw0_in = bdir / "staging" / "raw0.txt"
        raw0_txt = "Chương 1: Một\n\nĐoạn một.\n\nChương 2: Hai\n\nĐoạn hai.\n\nChương 3: Ba\n\nĐoạn ba.\n"
        _write_bytes(raw0_in, raw0_txt.encode("utf-8"))
        self.assertEqual(self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_G04", "--batch", bid, "--raw0", str(raw0_in), "--delivery-id", "DEL_OK"])[0], 0)
        in_sha = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))["raw0_sha"]
        rsha = cm.sha256_file(bdir / "Reader_CURRENT.txt")

        # Heading edit blocked unless allow_heading_edit=true
        p_hdr = bdir / "staging" / "p_hdr.json"
        _write_json(p_hdr, {"expected_before_sha": rsha, "coord_mode": "absolute_line", "edits": [{"line": 1, "expected_before": "Chương 1: Một", "replacement": "Chương 1: Đổi Tiêu Đề"}]})
        rc_hdr, out_hdr, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_G04", "--batch", bid, "--patch-file", str(p_hdr)])
        self.assertEqual(rc_hdr, cm.EXIT_CONFLICT)
        self.assertEqual(out_hdr["code"], "CHAPTER_HEADING_LOCKED")

        # PASS followed by FAIL in QA_LEDGER must NOT clear clean_independent_by_ch!
        ledger_p = bdir / "QA_LEDGER.jsonl"
        recs = []
        for ch in (1, 2, 3):
            recs.append(_make_ledger_record(f"OP_R_{ch}", ch, "radar_done", input_sha=in_sha))
            recs.append(_make_ledger_record(f"OP_S_{ch}", ch, "semantic_reviewed", input_sha=in_sha))
        recs.append(_make_ledger_record("OP_IND_1P", 1, "verified", input_sha=in_sha, review_mode="INDEPENDENT", verdict="PASS", reader_readback_sha=rsha, readback_sha=rsha))
        recs.append(_make_ledger_record("OP_IND_1F", 1, "semantic_reviewed", input_sha=in_sha, action="FIX", action_status="open", finding_id="F1", blocking_level="C", review_mode="INDEPENDENT", verdict="FAIL", reader_readback_sha=rsha, evidence_ref="staging/radar.jsonl"))
        recs.append(_make_ledger_record("OP_IND_1P2", 1, "verified", input_sha=in_sha, finding_id="F2", review_mode="INDEPENDENT", verdict="PASS", reader_readback_sha=rsha, readback_sha=rsha))
        clean_pkg_p = bdir / "staging" / "pkg_clean_ch23.jsonl"
        clean_pkg_sha = _write_bytes(
            clean_pkg_p,
            cm.dump_jsonl_bytes([
                {"chapter_id": ch_clean, "review_mode": "INDEPENDENT", "verdict": "PASS", "input_sha256": in_sha, "reader_readback_sha": rsha, "session_id": "S_QA"}
                for ch_clean in (2, 3)
            ]),
        )
        for ch_clean in (2, 3):
            recs.append(_make_ledger_record(f"OP_IND_{ch_clean}", ch_clean, "verified", input_sha=in_sha, review_mode="INDEPENDENT", verdict="PASS", review_package_sha=clean_pkg_sha, reader_readback_sha=rsha, readback_sha=rsha, evidence_ref="staging/pkg_clean_ch23.jsonl"))
        recs.append(_make_ledger_record("OP_SUM", None, "summary", action="SUMMARY", action_status="summary_recorded"))
        for rec_s in recs:
            if rec_s.get("review_mode") == "INDEPENDENT":
                rec_s["session_id"] = "S_QA"
        _write_bytes(ledger_p, cm.dump_jsonl_bytes(recs))

        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_G04", "--batch", bid, "--chapters", "1-3", "--input-sha", in_sha])[0], 0)
        rc_a51_fail, out_a51_fail, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G04", "--batch", bid])
        self.assertEqual(rc_a51_fail, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("A51_OPEN_WARNING_UNRESOLVED:1:F1" in v for v in out_a51_fail["details"]["violations"]), out_a51_fail)

        # Also prove PASS -> FAIL(F1) -> PASS(F2) revokes clean_independent_by_ch on contaminated w3_direct until F1 receives INDEPENDENT PASS
        bs_g04_orig = (bdir / "BATCH_STATE.json").read_bytes()
        bs_w3c = json.loads(bs_g04_orig.decode("utf-8"))
        bs_w3c.update({
            "w3_lane": "agent_direct",
            "raw0_origin": "w3_direct",
            "w3_contamination_flag": "CONTAMINATED",
            "w3_lane_generation": 1,
            "w3_translator_sessions": ["S_TR"],
            "w3_chunks": [
                {
                    "chunk_id": "chunk_001",
                    "chapters": [1, 2, 3],
                    "status": "validated",
                    "attempt_id": 1,
                    "lane_generation": 1,
                    "output_sha256": in_sha,
                    "worker_session_ref": "S_TR",
                    "metrics": {
                        "translator_attribution": {
                            "lane_generation": 1,
                            "attempt_id": 1,
                            "output_sha256": in_sha,
                            "sessions": ["S_TR"],
                        }
                    },
                }
            ],
        })
        _write_json(bdir / "BATCH_STATE.json", bs_w3c)
        rc_w3c_fail, out_w3c_fail, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G04", "--batch", bid])
        self.assertEqual(rc_w3c_fail, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("A51_W3_CONTAMINATED_MISSING_FRESH_INDEPENDENT_QA:1" in v for v in out_w3c_fail["details"]["violations"]), out_w3c_fail)

        # Resolve F1 via KEEP+PASS backed by pkg.jsonl having PASS followed by REJECT -> MUST fail A51_BLOCKING_REVIEW_PKG_CONTENT_MISMATCH
        pkg_p = bdir / "staging" / "pkg.jsonl"
        pkg_lines = [
            {"finding_id": "F1", "review_mode": "INDEPENDENT", "verdict": "PASS", "input_sha256": in_sha, "reader_readback_sha": rsha, "session_id": "S_QA"},
            {"finding_id": "F1", "review_mode": "INDEPENDENT", "verdict": "REJECT", "input_sha256": in_sha, "reader_readback_sha": rsha, "session_id": "S_QA"},
        ]
        _write_bytes(pkg_p, "".join(json.dumps(x) + "\n" for x in pkg_lines).encode("utf-8"))
        pkg_sha = cm.sha256_file(pkg_p)
        pass_rec = _make_ledger_record("OP_IND_F1_PASS", 1, "verified", input_sha=in_sha, action="KEEP", action_status="kept", finding_id="F1", blocking_level="A", review_mode="INDEPENDENT", verdict="PASS", review_package_sha=pkg_sha, reader_readback_sha=rsha, evidence_ref="staging/pkg.jsonl")
        pass_rec["session_id"] = "S_QA"
        recs.append(pass_rec)
        _write_bytes(ledger_p, cm.dump_jsonl_bytes(recs))
        rc_rej, out_rej, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G04", "--batch", bid])
        self.assertEqual(rc_rej, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("A51_BLOCKING_REVIEW_PKG_CONTENT_MISMATCH:1:F1" in v for v in out_rej["details"]["violations"]), out_rej)

        # Clean pkg_p -> PASS (both contaminated w3_direct check and Lane A check!)
        _write_bytes(pkg_p, (json.dumps(pkg_lines[0]) + "\n").encode("utf-8"))
        pkg_sha_ok = cm.sha256_file(pkg_p)
        recs[-1]["review_package_sha256"] = pkg_sha_ok
        _write_bytes(ledger_p, cm.dump_jsonl_bytes(recs))
        rc_ok_w3c, out_ok_w3c, err_ok_w3c = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G04", "--batch", bid])
        self.assertEqual(rc_ok_w3c, 0, (out_ok_w3c, err_ok_w3c))

        # Regression guard: clean v1.1.0 legacy w3_direct packages omitting per-line session_id PASS when ledger session_id is non-translator,
        # while CONTAMINATED w3_direct without per-line session_id OR mismatched pkg session_id MUST fail closed!
        legacy_pkg_line = {k: v for k, v in pkg_lines[0].items() if k != "session_id"}
        _write_bytes(pkg_p, (json.dumps(legacy_pkg_line) + "\n").encode("utf-8"))
        recs[-1]["review_package_sha256"] = cm.sha256_file(pkg_p)
        _write_bytes(ledger_p, cm.dump_jsonl_bytes(recs))
        rc_contam_nosess, out_contam_nosess, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G04", "--batch", bid])
        self.assertEqual(rc_contam_nosess, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("A51_BLOCKING_REVIEW_PKG_CONTENT_MISMATCH:1:F1" in v for v in out_contam_nosess["details"]["violations"]), out_contam_nosess)

        bs_w3_clean = dict(bs_w3c)
        bs_w3_clean["w3_contamination_flag"] = "CLEAN"
        _write_json(bdir / "BATCH_STATE.json", bs_w3_clean)
        rc_clean_leg, out_clean_leg, err_clean_leg = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G04", "--batch", bid])
        self.assertEqual(rc_clean_leg, 0, (out_clean_leg, err_clean_leg))

        mismatch_pkg_line = dict(pkg_lines[0], session_id="S_OTHER")
        _write_bytes(pkg_p, (json.dumps(mismatch_pkg_line) + "\n").encode("utf-8"))
        recs[-1]["review_package_sha256"] = cm.sha256_file(pkg_p)
        _write_bytes(ledger_p, cm.dump_jsonl_bytes(recs))
        rc_mis_sess, out_mis_sess, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G04", "--batch", bid])
        self.assertEqual(rc_mis_sess, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("A51_BLOCKING_REVIEW_PKG_CONTENT_MISMATCH:1:F1" in v for v in out_mis_sess["details"]["violations"]), out_mis_sess)

        _write_bytes(pkg_p, (json.dumps(pkg_lines[0]) + "\n").encode("utf-8"))
        recs[-1]["review_package_sha256"] = cm.sha256_file(pkg_p)
        _write_bytes(ledger_p, cm.dump_jsonl_bytes(recs))
        _write_bytes(bdir / "BATCH_STATE.json", bs_g04_orig)
        rc_ok_la, out_ok_la, err_ok_la = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G04", "--batch", bid])
        self.assertEqual(rc_ok_la, 0, (out_ok_la, err_ok_la))

        # HOLD Ch2 -> release-hold after Tier-2 authority bump -> Ch2 marks stale! Also test mid-HOLD export omission
        self.assertEqual(self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_G04", "--batch", bid, "--chapters", "2", "--reason", "Hold Ch 2"])[0], 0)
        exp_mid = bdir / "exports" / "mid_hold"
        rc_ex_blk, out_ex_blk, _ = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_G04", "--batch", bid, "--hako-range", "1-3", "--out-dir", str(bdir / "exports" / "mid_hold_blk")])
        self.assertEqual(rc_ex_blk, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_ex_blk["code"], "HAKO_CHAPTER_NOT_RELEASABLE")
        rc_ex, out_ex, err_ex = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_G04", "--batch", bid, "--hako-range", "1-1", "--out-dir", str(exp_mid)])
        self.assertEqual(rc_ex, 0, (out_ex, err_ex))
        full_mid = Path(out_ex["full_reader_path"]).read_text(encoding="utf-8")
        self.assertIn("Chương 1: Một", full_mid)
        self.assertIn("Chương 3: Ba", full_mid)
        self.assertNotIn("Chương 2: Hai", full_mid)

        # Bump Tier-2 version -> release-hold Ch2 -> state must become stale!
        t_new = _make_master_term("T_EXTRA", "新词", "Từ Mới")
        d_bump = bdir / "staging" / "bump.jsonl"
        d_bump.write_text(json.dumps({"delta_id": "DLT_BUMP", "target": "MASTER_GLOSSARY.json", "op": "add", "term": t_new}, ensure_ascii=False) + "\n", encoding="utf-8")
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_G04", "--batch", bid, "--deltas", str(d_bump)])[0], 0)
        rc_rel, out_rel, err_rel = self.run_cli("batch.py", ["release-hold", "--novel", "SYNTH_G04", "--batch", bid, "--chapters", "2"])
        self.assertEqual(rc_rel, 0, (out_rel, err_rel))
        self.assertEqual(out_rel["stale_chapters"], [2])

    def test_g05_predecessor_w3_receipt_shared_global_abs_lines_and_glossary_query(self) -> None:
        terms = [
            _make_master_term("T_G1", "青云", "Thanh Vân", scope="global"),
            _make_master_term("T_C1", "陆昭", "Lục Chiêu", scope="contextual"),
        ]
        ndir, bdir1, bid1 = self._w2_setup("SYNTH_G05", "第1章 初\n\n青云与陆昭出场，内容完整。\n", range_expr="1-1", master_terms=terms)
        r1_in = bdir1 / "staging" / "r1.txt"
        _write_bytes(r1_in, "Chương 1: Sơ\n\nThanh Vân và Lục Chiêu xuất hiện.\n".encode("utf-8"))
        self.assertEqual(self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_G05", "--batch", bid1, "--raw0", str(r1_in), "--delivery-id", "DEL_OK"])[0], 0)
        in1_sha = json.loads((bdir1 / "BATCH_STATE.json").read_text(encoding="utf-8"))["raw0_sha"]
        r1_sha = cm.sha256_file(bdir1 / "Reader_CURRENT.txt")
        l1_recs = [
            _make_ledger_record("R1", 1, "radar_done", input_sha=in1_sha),
            _make_ledger_record("S1", 1, "semantic_reviewed", input_sha=in1_sha),
            _make_ledger_record("I1", 1, "verified", input_sha=in1_sha, review_mode="INDEPENDENT", verdict="PASS", reader_readback_sha=r1_sha, readback_sha=r1_sha),
            _make_ledger_record("SUM1", None, "summary", action="SUMMARY", action_status="summary_recorded"),
        ]
        _write_bytes(bdir1 / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(l1_recs))
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_G05", "--batch", bid1, "--chapters", "1", "--input-sha", in1_sha])[0], 0)
        rc_cl1, out_cl1, err_cl1 = self.run_cli("batch.py", ["close", "--novel", "SYNTH_G05", "--batch", bid1, "--session", "S_TEST"])
        self.assertEqual(rc_cl1, 0, (out_cl1, err_cl1))

        # Open batch 2 (Ch2) -> slice-window with valid predecessor + --shared-global
        rc_s2, out_s2, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_G05", "--range", "2-2", "--w3-lane", "agent_direct", "--session", "S_W3_2"])
        self.assertEqual(rc_s2, 0)
        bid2 = out_s2["batch_id"]
        bdir2 = ndir / "batches" / bid2
        src2_p = ndir / "SOURCE" / "ORIGINAL" / "g05_2.txt"
        _write_bytes(src2_p, "第2章 续\n\n陆昭独自上路，正文完整用于测试上下文。\n".encode("utf-8"))
        self.assertEqual(self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_G05", "--batch", bid2, "--source", str(src2_p), "--build-map"])[0], 0)

        sw_out = bdir2 / "staging" / "w2_win"
        rc_sw, out_sw, err_sw = self.run_cli("batch.py", ["slice-window", "--novel", "SYNTH_G05", "--batch", bid2, "--chapters", "2", "--mode", "w2-source", "--out-dir", str(sw_out), "--shared-global"])
        self.assertEqual(rc_sw, 0, (out_sw, err_sw))
        self.assertEqual(out_sw["predecessor_state"], "APPROVED_EXCERPT")
        self.assertEqual(out_sw["source_start_abs_line"], 1)
        sg_rel = out_sw.get("shared_global_relpath")
        self.assertTrue(sg_rel and (bdir2 / sg_rel).is_file(), out_sw)
        mg_sl = json.loads((sw_out / "MASTER_GLOSSARY_slice.json").read_text(encoding="utf-8"))
        self.assertEqual([t["canonical_id"] for t in mg_sl["terms"]], ["T_C1"])

        # Corrupt predecessor BATCH_STATE -> INVALID_PREDECESSOR_STATE fail-closed!
        orig_bs1 = (bdir1 / "BATCH_STATE.json").read_bytes()
        (bdir1 / "BATCH_STATE.json").write_bytes(b"{corrupt json")
        rc_badp, out_badp, _ = self.run_cli("batch.py", ["slice-window", "--novel", "SYNTH_G05", "--batch", bid2, "--chapters", "2", "--mode", "w2-source", "--out-dir", str(bdir2 / "staging" / "w2_bad")])
        self.assertEqual(rc_badp, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_badp["code"], "INVALID_PREDECESSOR_STATE")
        (bdir1 / "BATCH_STATE.json").write_bytes(orig_bs1)

        # w3-next must re-verify delivery receipt on disk even if delivery_id="DEL_ZZZ" is set
        _write_json(bdir2 / "BATCH_GLOSSARY.json", {"name": f"SYNTH_G05_{bid2}", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": [{"source": "陆昭", "target": "Lục Chiêu", "category": "character"}]})
        _write_bytes(bdir2 / "STYLE.yaml", b"translation: |-\n  Clean style.\n")
        dec2 = bdir2 / "staging" / "d2.json"
        _write_json(dec2, {"w4_watchlist": []})
        rcpt2 = bdir2 / "deliveries" / "DEL_2_receipt.json"
        _write_json(rcpt2, {"delivery_id": "DEL_2", "novel_id": "SYNTH_G05", "edition_id": "ed_main", "batch_id": bid2, "lineage_proven": True, "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), "source_clean_sha": cm.sha256_file(bdir2 / "SOURCE_CLEAN.txt"), "batch_glossary_sha": cm.sha256_file(bdir2 / "BATCH_GLOSSARY.json"), "style_yaml_sha": cm.sha256_file(bdir2 / "STYLE.yaml"), "w4_watchlist": []})
        self.assertEqual(self.run_cli("integrity.py", ["verify-w2-delivery", "--novel", "SYNTH_G05", "--batch", bid2, "--out-dir", str(bdir2 / "deliveries" / "DEL_2"), "--delivery-receipt", str(rcpt2), "--w2-decisions", str(dec2)])[0], 0)
        bs2 = json.loads((bdir2 / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs2["delivery_id"] = "DEL_ZZZ"
        _write_json(bdir2 / "BATCH_STATE.json", bs2)
        rc_zzz, out_zzz, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G05", "--batch", bid2, "--session", "S_W3_2"])
        self.assertEqual(rc_zzz, cm.EXIT_GATE_BLOCKED)

        # Also block receipt with delivered_files={} even if delivery_id matches!
        bs2["delivery_id"] = "DEL_2"
        _write_json(bdir2 / "BATCH_STATE.json", bs2)
        rc2_orig = (bdir2 / "deliveries" / "DEL_2_receipt.json").read_bytes()
        rc2_doc = json.loads(rc2_orig.decode("utf-8"))
        rc2_doc["delivered_files"] = {}
        _write_json(bdir2 / "deliveries" / "DEL_2_receipt.json", rc2_doc)
        rc_nomem, out_nomem, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G05", "--batch", bid2, "--session", "S_W3_2"])
        self.assertEqual(rc_nomem, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_nomem["code"], "W3_REQUIRES_VERIFIED_W2")
        _write_bytes(bdir2 / "deliveries" / "DEL_2_receipt.json", rc2_orig)

        # glossary-query tests: cross-novel block, STALE, NO_HIT, pagination cursor
        self.create_novel("SYNTH_OTHER_Q")
        other_f = self.ws / "novels" / "SYNTH_OTHER_Q" / "CANON_STYLE.md"
        rc_xn, out_xn, _ = self.run_cli("batch.py", ["glossary-query", "--novel", "SYNTH_G05", "--text-file", str(other_f)])
        self.assertEqual(rc_xn, cm.EXIT_CONFLICT)
        self.assertEqual(out_xn["code"], "CROSS_NOVEL_PATH_VIOLATION")

        rc_stale, out_stale, _ = self.run_cli("batch.py", ["glossary-query", "--novel", "SYNTH_G05", "--query", "陆昭", "--expected-authority-sha", "0" * 64])
        self.assertEqual(rc_stale, cm.EXIT_CONFLICT)
        self.assertEqual(out_stale["code"], "STALE_AUTHORITY")

        rc_nh, out_nh, _ = self.run_cli("batch.py", ["glossary-query", "--novel", "SYNTH_G05", "--query", "NONEXISTENT_XYZ"])
        self.assertEqual(rc_nh, 0)
        self.assertEqual(out_nh["query_status"], "NO_HIT")

        rc_p1, out_p1, _ = self.run_cli("batch.py", ["glossary-query", "--novel", "SYNTH_G05", "--limit", "1"])
        self.assertEqual(rc_p1, 0)
        self.assertEqual(out_p1["query_status"], "PARTIAL_CURSOR")
        self.assertTrue(out_p1["truncated"])
        rc_p2, out_p2, _ = self.run_cli("batch.py", ["glossary-query", "--novel", "SYNTH_G05", "--limit", "1", "--cursor", out_p1["next_cursor"]])
        self.assertEqual(rc_p2, 0)
        self.assertEqual(out_p2["query_status"], "OK")
        self.assertFalse(out_p2["truncated"])
        rc_cur_bad, out_cur_bad, _ = self.run_cli("batch.py", ["glossary-query", "--novel", "SYNTH_G05", "--cursor", "0" * 16 + ":1"])
        self.assertEqual(rc_cur_bad, cm.EXIT_CONFLICT)
        self.assertEqual(out_cur_bad["code"], "INVALID_OR_STALE_CURSOR")

    def test_g07_per_chapter_cjk_vi_density_uncertain_and_short_chapter(self) -> None:
        ndir, bdir, bid = self._w2_setup(
            "SYNTH_G07",
            "第1章 短章甲\n\n陆昭缓慢拔出长剑，清冷月色下微风轻轻吹过古树苍老枝梢与石阶。\n\n第2章 短章乙\n\n他踏上青石长阶，回头望向远山。\n",
            range_expr="1-2",
            w3_lane="agent_direct",
        )
        # Add Ch1-only NEGATIVE_KEEP "古" + line-scoped KEEP on nonexistent L999
        d_nk = bdir / "staging" / "nk_g07.jsonl"
        d_nk.write_text(
            json.dumps({"delta_id": "DLT_G07_1", "target": "NEGATIVE_KEEP.jsonl", "op": "upsert", "record": {"keep_id": "K_CH1", "chapter_id": 1, "scope": "chapter", "coord_mode": "nonempty_index", "anchor_ref": "P1:Lục", "source_exact": "古", "verdict_tag": "KEEP_INTENTIONAL", "type": "usage_correct", "reason": "Ch1 keep", "provenance": "test", "unchanged_verified": True}}, ensure_ascii=False) + "\n"
            + json.dumps({"delta_id": "DLT_G07_1", "target": "NEGATIVE_KEEP.jsonl", "op": "upsert", "record": {"keep_id": "K_LINE_MISS", "chapter_id": 2, "scope": "line", "coord_mode": "absolute_line", "anchor_ref": "L999", "source_exact": "山", "verdict_tag": "KEEP_LINE", "type": "usage_correct", "reason": "Miss L999", "provenance": "test", "unchanged_verified": True}}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_G07", "--batch", bid, "--deltas", str(d_nk)])[0], 0)
        rc_nx, out_nx, err_nx = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G07", "--batch", bid, "--session", "S_G07"])
        self.assertEqual(rc_nx, 0, (out_nx, err_nx))
        cobj = out_nx["claimed_chunks"][0]

        # Ch1 keeps 古 cleanly, but Ch2 leaves 古 & 山 (L999 must NOT excuse Ch2!) -> MUST fail W3_LEFTOVER_CJK:ch=2
        out_p = bdir / "staging" / "w3_chunks" / "g07_cjk.txt"
        _write_bytes(out_p, "Chương 1: Chương ngắn A\n\nLục Chiêu rút kiếm, gió nhẹ dưới trăng thổi qua ngọn cây 古 già cỗi.\n\nChương 2: Chương ngắn B\n\nHắn bước lên bậc đá xanh dài, ngoái nhìn Cổ 山 xa xăm.\n".encode("utf-8"))
        rc_cjk, out_cjk, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G07", "--batch", bid, "--chunk-id", cobj["chunk_id"], "--output", str(out_p), "--lane-generation", "1", "--attempt-id", str(cobj["attempt_id"])])
        self.assertEqual(rc_cjk, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("W3_LEFTOVER_CJK:ch=2" in e for e in out_cjk["details"]["errors"]), out_cjk)

        # English prose (>=25 words) padded with 1 Vietnamese diacritic word -> W3_NON_VIETNAMESE_OUTPUT
        _write_bytes(out_p, "Chương 1: Short A\n\nVà this is entirely English narrative text written without any real Vietnamese translation anywhere inside chapter one prose body across many ordinary words today.\n\nChương 2: Short B\n\nHắn bước lên bậc đá xanh dài, ngoái nhìn về phía ngọn núi xa mờ sương.\n".encode("utf-8"))
        rc_nv, out_nv, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G07", "--batch", bid, "--chunk-id", cobj["chunk_id"], "--output", str(out_p), "--lane-generation", "1", "--attempt-id", str(cobj["attempt_id"])])
        self.assertEqual(rc_nv, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("W3_NON_VIETNAMESE_OUTPUT:ch=1" in e for e in out_nv["details"]["errors"]), out_nv)

        # Bilingual code-switch (~15% VI words, >=20 words -> UNCERTAIN warning only, passes!)
        _write_bytes(out_p, "Chương 1: Ca khúc\n\nLời bài hát vang lên: Silver Moon Rise Over Dark Forest Wind Blow Soft Every Dark Cold Night In Silence Now Forever Today Always.\n\nChương 2: Ngắn B\n\nHắn bước lên bậc đá xanh dài, lặng lẽ ngoái nhìn về phía ngọn núi xa.\n".encode("utf-8"))
        rc_uc, out_uc, err_uc = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G07", "--batch", bid, "--chunk-id", cobj["chunk_id"], "--output", str(out_p), "--lane-generation", "1", "--attempt-id", str(cobj["attempt_id"])])
        self.assertEqual(rc_uc, 0, (out_uc, err_uc))
        self.assertTrue(any("W3_LANGUAGE_DENSITY_UNCERTAIN" in w for w in out_uc["metrics"]["warnings"]), out_uc)

        # Truncated short chapter (< 300 CJK) -> W3_SHORT_CHAPTER_TRUNCATED
        _write_bytes(out_p, "Chương 1: A\n\nRút.\n\nChương 2: B\n\nHắn bước lên bậc đá xanh dài, ngoái nhìn về phía ngọn núi xa.\n".encode("utf-8"))
        rc_tr, out_tr, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G07", "--batch", bid, "--chunk-id", cobj["chunk_id"], "--output", str(out_p), "--lane-generation", "1", "--attempt-id", str(cobj["attempt_id"])])
        self.assertEqual(rc_tr, cm.EXIT_GATE_BLOCKED)
        self.assertTrue(any("W3_SHORT_CHAPTER_TRUNCATED:ch=1" in e for e in out_tr["details"]["errors"]), out_tr)

        # Numeric-only nonws >= 20 -> W3_LANGUAGE_DENSITY_UNCERTAIN (never silent VI_PASS!)
        _write_bytes(out_p, "Chương 1: A\n\n1234567890123456789012345678901234567890\n\nChương 2: B\n\nHắn bước lên bậc đá xanh dài, ngoái nhìn về phía ngọn núi xa.\n".encode("utf-8"))
        rc_num, out_num, err_num = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G07", "--batch", bid, "--chunk-id", cobj["chunk_id"], "--output", str(out_p), "--lane-generation", "1", "--attempt-id", str(cobj["attempt_id"])])
        self.assertEqual(rc_num, 0, (out_num, err_num))
        self.assertTrue(any("W3_LANGUAGE_DENSITY_UNCERTAIN" in w for w in out_num["metrics"]["warnings"]), out_num)

    def test_g09_g10_q4_maintenance_and_hako_split(self) -> None:
        # G10: mythology_cthulhu has zero % Han-Viet quotas & init-novel projects S00_SEEDED_GENRE_RULES
        preset_txt = (REPO_ROOT / "presets" / "genres" / "mythology_cthulhu.md").read_text(encoding="utf-8")
        self.assertNotIn("25–35%", preset_txt)
        self.assertNotIn("15–22%", preset_txt)
        rc_in, out_in, err_in = self.run_cli("batch.py", ["init-novel", "--novel", "SYNTH_GENRE", "--primary-genre", "mythology_cthulhu"])
        self.assertEqual(rc_in, 0, (out_in, err_in))
        canon_seeded = (self.ws / "novels" / "SYNTH_GENRE" / "CANON_STYLE.md").read_text(encoding="utf-8")
        self.assertIn("S00_SEEDED_GENRE_RULES", canon_seeded)

        # G09 + Q4 + maintenance + --hako-split-chapters 2 across 5 chapters
        src5 = "".join(f"第{i}章 测试{i}\n\n陆昭看向前方第{i}段正文。\n\n" for i in range(1, 6))
        ndir, bdir, bid = self._w2_setup("SYNTH_R15", src5, range_expr="1-5")

        # maintenance MUST block while batch is active!
        d_m = bdir / "staging" / "maint.jsonl"
        d_m.write_text(json.dumps({"delta_id": "DLT_MAINT_1", "target": "MASTER_GLOSSARY.json", "op": "add", "term": _make_master_term("T_M1", "星海", "Tinh Hải")}, ensure_ascii=False) + "\n", encoding="utf-8")
        rc_mb, out_mb, _ = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R15", "--stage-context", "maintenance", "--deltas", str(d_m)])
        self.assertEqual(rc_mb, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_mb["code"], "MAINTENANCE_REQUIRES_QUIESCENCE")

        # G09 render-gate-report verbatim roundtrip + UNCHANGED no fake BEFORE/AFTER
        gate_items_p = bdir / "staging" / "gate_items.json"
        _write_json(
            gate_items_p,
            [
                {"id": "FIND:01", "status": "FIX", "location": "Ch1 L3 | panel", "before": "Line 1 `code`\n```\npipe | bar\n```", "after": "Line 1 fixed\nnext line", "reason": "Pipe | & ``` backticks"},
                {"id": "KEEP_02", "status": "UNCHANGED", "location": "Ch2 L10", "before": "SHOULD_NOT_APPEAR", "after": "SHOULD_NOT_APPEAR", "reason": "No edit required"},
            ],
        )
        rep_out = bdir / "staging" / "gate_report.md"
        rc_rep, out_rep, err_rep = self.run_cli("batch.py", ["render-gate-report", "--novel", "SYNTH_R15", "--batch", bid, "--stage", "w4", "--items", str(gate_items_p), "--out", str(rep_out)])
        self.assertEqual(rc_rep, 0, (out_rep, err_rep))
        self.assertTrue(out_rep["verified"])
        rep_txt = rep_out.read_text(encoding="utf-8")
        self.assertIn("### ITEM FIND:01 [status=PROPOSED_CHANGE]", rep_txt)
        self.assertIn("### ITEM KEEP_02 [status=UNCHANGED]", rep_txt)
        self.assertNotIn("SHOULD_NOT_APPEAR", rep_txt)

        # Q4 build-review-pkg: rejects max-concurrent 3, strips non-blind, keeps chapters whole, dedups raw0
        pkg_items_p = bdir / "staging" / "pkg_items.jsonl"
        pkg_items = [
            {"finding_id": "F1", "chapter_id": 1, "line": 3, "category": "polysemy", "raw0": "Same", "reader": "Same", "translator_note": "SECRET_RATIONALE", "custom_leak": "UNLISTED_SECRET"},
            {"finding_id": "F2", "chapter_id": 1, "line": 4, "category": "typo", "raw0": "Old", "reader": "New", "self_review": "LEAK"},
            {"finding_id": "F3", "chapter_id": 2, "line": 9, "category": "pronoun", "raw0": "Hắn", "reader": "Ngươi"},
        ]
        pkg_items_p.write_text("".join(json.dumps(x) + "\n" for x in pkg_items), encoding="utf-8")
        rc_mc3, out_mc3, _ = self.run_cli("batch.py", ["build-review-pkg", "--novel", "SYNTH_R15", "--batch", bid, "--items", str(pkg_items_p), "--out-dir", str(bdir / "staging" / "rpkg_bad"), "--max-concurrent", "3"])
        self.assertEqual(rc_mc3, cm.EXIT_USAGE)

        rpkg_dir = bdir / "staging" / "rpkg"
        rc_mc2, out_mc2, _ = self.run_cli("batch.py", ["build-review-pkg", "--novel", "SYNTH_R15", "--batch", bid, "--items", str(pkg_items_p), "--out-dir", str(bdir / "staging" / "rpkg_mc2"), "--max-concurrent", "2", "--wave-max-items", "2"])
        self.assertEqual(rc_mc2, cm.EXIT_USAGE)
        self.assertEqual(out_mc2["code"], "QA2_RETIRED")

        rc_rpkg, out_rpkg, err_rpkg = self.run_cli("batch.py", ["build-review-pkg", "--novel", "SYNTH_R15", "--batch", bid, "--items", str(pkg_items_p), "--out-dir", str(rpkg_dir), "--max-concurrent", "1", "--wave-max-items", "2"])
        self.assertEqual(rc_rpkg, 0, (out_rpkg, err_rpkg))
        self.assertEqual(out_rpkg["baseline_status"], "PROVISIONAL_EMPIRICAL_BASELINE")
        self.assertEqual(out_rpkg["recommended_topology"], "1_SERIAL_WAVES")
        self.assertEqual(out_rpkg["expected_reviewers"], 1)
        self.assertEqual(out_rpkg["wave_count"], 2)
        w1_txt = (rpkg_dir / "wave_01.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("SECRET_RATIONALE", w1_txt)
        self.assertNotIn("UNLISTED_SECRET", w1_txt)
        self.assertNotIn("LEAK", w1_txt)
        self.assertIn('"raw0_same_as_reader":true', w1_txt)
        rpkg_man = cm.read_json_file(rpkg_dir / "review_pkg_manifest.json")
        self.assertEqual(rpkg_man["waves"][0]["shared_authority_compact_sha256"], rpkg_man["shared_authority_compact_sha256"])

        # Step 4 QA regression checks: non-dict item JSON array rejection, limit 0 rejection, strict allow_heading_edit, w3-next delivered_files guard
        bad_gate_arr = bdir / "staging" / "bad_arr.json"
        _write_json(bad_gate_arr, [{"id": "OK1", "status": "KEEP", "location": "L1", "reason": "ok"}, "NOT_A_DICT"])
        rc_ba, out_ba, _ = self.run_cli("batch.py", ["render-gate-report", "--novel", "SYNTH_R15", "--batch", bid, "--stage", "w4", "--items", str(bad_gate_arr), "--out", str(bdir / "staging" / "bad_rep.md")])
        self.assertEqual(rc_ba, cm.EXIT_USAGE)
        self.assertEqual(out_ba["code"], "INVALID_ITEMS_FILE")

        rc_lim0, out_lim0, _ = self.run_cli("batch.py", ["glossary-query", "--novel", "SYNTH_R15", "--limit", "0"])
        self.assertEqual(rc_lim0, cm.EXIT_USAGE)
        self.assertEqual(out_lim0["code"], "INVALID_LIMIT")

        # Complete W4 + export with --hako-split-chapters 2 -> 3 Hako parts + 1 FULL_Reader
        raw5 = "".join(f"Chương {i}: Thử nghiệm {i}\n\nLục Chiêu nhìn về đoạn văn thứ {i}.\n\n" for i in range(1, 6))
        r5_p = bdir / "staging" / "raw5.txt"
        _write_bytes(r5_p, raw5.encode("utf-8"))
        self.assertEqual(self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_R15", "--batch", bid, "--raw0", str(r5_p), "--delivery-id", "DEL_OK"])[0], 0)
        r5_cur_sha = cm.sha256_file(bdir / "Reader_CURRENT.txt")
        p_hdr_str = bdir / "staging" / "p_hdr_str.json"
        _write_json(p_hdr_str, {"expected_before_sha": r5_cur_sha, "coord_mode": "absolute_line", "allow_heading_edit": "false", "edits": [{"line": 1, "expected_before": "Chương 1: Thử nghiệm 1", "replacement": "Chương 1: Đổi Sai"}]})
        rc_hs, out_hs, _ = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_R15", "--batch", bid, "--patch-file", str(p_hdr_str)])
        self.assertEqual(rc_hs, cm.EXIT_CONFLICT)
        self.assertEqual(out_hs["code"], "CHAPTER_HEADING_LOCKED")
        in5_sha = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))["raw0_sha"]
        r5_sha = cm.sha256_file(bdir / "Reader_CURRENT.txt")
        l5 = []
        for i in range(1, 6):
            l5.append(_make_ledger_record(f"R{i}", i, "radar_done", input_sha=in5_sha))
            l5.append(_make_ledger_record(f"S{i}", i, "semantic_reviewed", input_sha=in5_sha))
            l5.append(_make_ledger_record(f"I{i}", i, "verified", input_sha=in5_sha, review_mode="INDEPENDENT", verdict="PASS", reader_readback_sha=r5_sha, readback_sha=r5_sha))
        l5.append(_make_ledger_record("SUM5", None, "summary", action="SUMMARY", action_status="summary_recorded"))
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(l5))
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_R15", "--batch", bid, "--chapters", "1-5", "--input-sha", in5_sha])[0], 0)
        rc_a51, out_a51, err_a51 = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_R15", "--batch", bid])
        self.assertEqual(rc_a51, 0, (out_a51, err_a51))

        exp_split = bdir / "exports" / "split_e"
        exp_zip = bdir / "exports" / "split_e.zip"
        rc_sp, out_sp, err_sp = self.run_cli("export.py", ["w5-export", "--novel", "SYNTH_R15", "--batch", bid, "--hako-range", "1-5", "--hako-split-chapters", "2", "--out-dir", str(exp_split), "--out-zip", str(exp_zip)])
        self.assertEqual(rc_sp, 0, (out_sp, err_sp))
        self.assertEqual(len(out_sp["hako_parts"]), 3)
        self.assertEqual([p["chapters"] for p in out_sp["hako_parts"]], [[1, 2], [3, 4], [5]])
        self.assertTrue(Path(out_sp["full_reader_path"]).is_file())
        for p in out_sp["hako_parts"]:
            self.assertTrue(Path(p["path"]).is_file())

        # Close batch -> quiescent maintenance commit + rollback MUST succeed!
        self.assertEqual(self.run_cli("batch.py", ["close", "--novel", "SYNTH_R15", "--batch", bid, "--session", "S_TEST"])[0], 0)
        rc_mok, out_mok, err_mok = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", "SYNTH_R15", "--stage-context", "maintenance", "--deltas", str(d_m)])
        self.assertEqual(rc_mok, 0, (out_mok, err_mok))
        rc_mrb, out_mrb, err_mrb = self.run_cli("guarded_patch.py", ["rollback", "--novel", "SYNTH_R15", "--delta-id", "DLT_MAINT_1"])
        self.assertEqual(rc_mrb, 0, (out_mrb, err_mrb))
        self.assertEqual(len(cm.read_json_file(ndir / "MASTER_GLOSSARY.json")["terms"]), 0)

    def test_a51_fail_closed_line_scoped_evidence_inheritance(self) -> None:
        src = "第1章 第一\n\n第一行正文。\n\n第二行正文。\n"
        ndir, bdir, bid = self._w2_setup("SYNTH_INH", src, range_expr="1-1", batch_terms=[])
        raw0_txt = (
            "Chương 1: Thứ nhất\n\n"
            "Dòng một đã sửa xong.\n\n"
            "Dòng hai cũ cần chỉnh.\n"
        )
        raw0_p = bdir / "staging" / "raw_inh.txt"
        _write_bytes(raw0_p, raw0_txt.encode("utf-8"))
        self.assertEqual(self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_INH", "--batch", bid, "--raw0", str(raw0_p), "--delivery-id", "DEL_OK"])[0], 0)
        bs0 = cm.read_json_file(bdir / "BATCH_STATE.json")
        in_sha = bs0["raw0_sha"]
        r0_sha = cm.sha256_file(bdir / "Reader_CURRENT.txt")
        lines0 = (bdir / "Reader_CURRENT.txt").read_text(encoding="utf-8").splitlines()
        l_a = next(i for i, ln in enumerate(lines0, 1) if "Dòng một" in ln)
        l_other = next(i for i, ln in enumerate(lines0, 1) if "Dòng hai" in ln)

        ev_p = bdir / "staging" / "indep_inh.jsonl"
        ev_sha = _write_bytes(
            ev_p,
            cm.dump_jsonl_bytes([{"finding_id": "FND_LINE_A", "chapter_id": 1, "review_mode": "INDEPENDENT", "verdict": "PASS", "input_sha256": in_sha, "reader_readback_sha": r0_sha, "session_id": "SES_001"}]),
        )
        _write_bytes(
            bdir / "QA_LEDGER.jsonl",
            cm.dump_jsonl_bytes(
                [
                    _make_ledger_record("R1", 1, "radar_done", input_sha=in_sha),
                    _make_ledger_record("S1", 1, "semantic_reviewed", input_sha=in_sha),
                    _make_ledger_record(
                        "I1", 1, "verified", input_sha=in_sha, action="FIX", action_status="applied_verified",
                        finding_id="FND_LINE_A", candidate_key=f"C1:L{l_a}:FND_LINE_A",
                        review_mode="INDEPENDENT", verdict="PASS", review_package_sha=ev_sha,
                        reader_readback_sha=r0_sha, blocking_level="B", evidence_ref="staging/indep_inh.jsonl", readback_sha=r0_sha,
                    ),
                    _make_ledger_record("SUM1", None, "summary", action="SUMMARY", action_status="summary_recorded"),
                ]
            ),
        )
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_INH", "--batch", bid, "--chapters", "1", "--input-sha", in_sha])[0], 0)

        # Positive: 1-to-1 edit on a different line l_other in Ch1 preserves FND_LINE_A valid evidence -> check-a51 passes!
        p_other = bdir / "staging" / "p_other.json"
        _write_json(p_other, {"expected_before_sha": r0_sha, "coord_mode": "absolute_line", "edits": [{"line": l_other, "expected_before": "Dòng hai cũ cần chỉnh.", "replacement": "Dòng hai đã mượt hơn."}]})
        rc_p1, out_p1, err_p1 = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_INH", "--batch", bid, "--patch-file", str(p_other)])
        self.assertEqual(rc_p1, 0, (out_p1, err_p1))
        r1_sha = out_p1["after_sha"]
        fix_p1_rec = _make_ledger_record(
            "FIX_OTHER", 1, "verified", input_sha=in_sha, action="FIX", action_status="applied_verified",
            finding_id="FND_OTHER_C", candidate_key=f"C1:L{l_other}:FND_OTHER_C",
            blocking_level="C", evidence_ref=f"history/deltas/{out_p1['delta_id']}.json", readback_sha=r1_sha,
        )
        with (bdir / "QA_LEDGER.jsonl").open("ab") as lf:
            lf.write(cm.dump_jsonl_bytes([fix_p1_rec]))
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_INH", "--batch", bid, "--chapters", "1", "--input-sha", in_sha])[0], 0)
        rc_ok, out_ok, err_ok = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_INH", "--batch", bid])
        self.assertEqual(rc_ok, 0, (out_ok, err_ok))

        # Negative 3: Finding without C<ch>:L<n> candidate_key still fails A51_BLOCKING_STALE_READER_SHA when Ch1 was edited
        _write_bytes(
            ev_p,
            cm.dump_jsonl_bytes(
                [
                    {"finding_id": "FND_LINE_A", "chapter_id": 1, "review_mode": "INDEPENDENT", "verdict": "PASS", "input_sha256": in_sha, "reader_readback_sha": r0_sha, "session_id": "SES_001"},
                    {"finding_id": "FND_NO_LINE", "chapter_id": 1, "review_mode": "INDEPENDENT", "verdict": "PASS", "input_sha256": in_sha, "reader_readback_sha": r0_sha, "session_id": "SES_001"},
                ]
            ),
        )
        ev2_sha = cm.sha256_file(ev_p)
        _write_bytes(
            bdir / "QA_LEDGER.jsonl",
            cm.dump_jsonl_bytes(
                [
                    _make_ledger_record("R1", 1, "radar_done", input_sha=in_sha),
                    _make_ledger_record("S1", 1, "semantic_reviewed", input_sha=in_sha),
                    _make_ledger_record(
                        "I1", 1, "verified", input_sha=in_sha, action="FIX", action_status="applied_verified",
                        finding_id="FND_LINE_A", candidate_key=f"C1:L{l_a}:FND_LINE_A",
                        review_mode="INDEPENDENT", verdict="PASS", review_package_sha=ev2_sha,
                        reader_readback_sha=r0_sha, blocking_level="B", evidence_ref="staging/indep_inh.jsonl", readback_sha=r0_sha,
                    ),
                    _make_ledger_record(
                        "I_NOLINE", 1, "verified", input_sha=in_sha, action="FIX", action_status="applied_verified",
                        finding_id="FND_NO_LINE", candidate_key="FND_NO_LINE",
                        review_mode="INDEPENDENT", verdict="PASS", review_package_sha=ev2_sha,
                        reader_readback_sha=r0_sha, blocking_level="B", evidence_ref="staging/indep_inh.jsonl", readback_sha=r0_sha,
                    ),
                    fix_p1_rec,
                    _make_ledger_record("SUM1", None, "summary", action="SUMMARY", action_status="summary_recorded"),
                ]
            ),
        )
        rc_nl, out_nl, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_INH", "--batch", bid])
        self.assertEqual(rc_nl, 3, out_nl)
        self.assertTrue(any("A51_BLOCKING_STALE_READER_SHA:1:FND_NO_LINE" in v for v in out_nl["details"]["violations"]), out_nl)
        self.assertFalse(any("FND_LINE_A" in v for v in out_nl["details"]["violations"]), out_nl)

        # Negative 2: Synthetic multi-line/line-shifting reader_patch delta invalidates line-scoped FND_LINE_A too!
        ev3_sha = _write_bytes(
            ev_p,
            cm.dump_jsonl_bytes([{"finding_id": "FND_LINE_A", "chapter_id": 1, "review_mode": "INDEPENDENT", "verdict": "PASS", "input_sha256": in_sha, "reader_readback_sha": r0_sha, "session_id": "SES_001"}]),
        )
        shifted_bytes = (bdir / "Reader_CURRENT.txt").read_bytes().replace("Dòng hai đã mượt hơn.".encode("utf-8"), "Dòng hai\nThêm dòng làm dịch số dòng.".encode("utf-8"))
        shifted_sha = _write_bytes(bdir / "Reader_CURRENT.txt", shifted_bytes)
        _write_json(
            bdir / "history" / "deltas" / "DLT_SYNTH_SHIFT.json",
            {
                "schema_version": 1,
                "kind": "reader_patch",
                "delta_id": "DLT_SYNTH_SHIFT",
                "novel_id": "SYNTH_INH",
                "batch_id": bid,
                "edition_id": "ed_main",
                "coord_mode": "absolute_line",
                "before_sha": r1_sha,
                "after_sha": shifted_sha,
                "affected_chapters": [1],
                "edits": [{"line": l_other, "chapter_id": 1, "before_line": "Dòng hai đã mượt hơn.", "after_line": "Dòng hai\nThêm dòng làm dịch số dòng.", "reason": "shift test", "evidence": ""}],
            },
        )
        bs_sh = cm.read_json_file(bdir / "BATCH_STATE.json")
        bs_sh["reader_current_sha"] = shifted_sha
        _write_json(bdir / "BATCH_STATE.json", bs_sh)
        _write_bytes(
            bdir / "QA_LEDGER.jsonl",
            cm.dump_jsonl_bytes(
                [
                    _make_ledger_record("R1", 1, "radar_done", input_sha=in_sha),
                    _make_ledger_record("S1", 1, "semantic_reviewed", input_sha=in_sha),
                    _make_ledger_record(
                        "I1", 1, "verified", input_sha=in_sha, action="FIX", action_status="applied_verified",
                        finding_id="FND_LINE_A", candidate_key=f"C1:L{l_a}:FND_LINE_A",
                        review_mode="INDEPENDENT", verdict="PASS", review_package_sha=ev3_sha,
                        reader_readback_sha=r0_sha, blocking_level="B", evidence_ref="staging/indep_inh.jsonl", readback_sha=r0_sha,
                    ),
                    fix_p1_rec,
                    _make_ledger_record("FIX_SHIFT", 1, "verified", input_sha=in_sha, action="FIX", action_status="applied_verified", finding_id="FND_SHIFT_C", candidate_key=f"C1:L{l_other}:FND_SHIFT_C", blocking_level="C", evidence_ref="history/deltas/DLT_SYNTH_SHIFT.json", readback_sha=shifted_sha),
                    _make_ledger_record("SUM1", None, "summary", action="SUMMARY", action_status="summary_recorded"),
                ]
            ),
        )
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_INH", "--batch", bid, "--chapters", "1", "--input-sha", in_sha])[0], 0)
        rc_sh, out_sh, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_INH", "--batch", bid])
        self.assertEqual(rc_sh, 3, out_sh)
        self.assertTrue(any("A51_BLOCKING_STALE_READER_SHA:1:FND_LINE_A" in v for v in out_sh["details"]["violations"]), out_sh)

        # Negative 1: Direct edit on exact line l_a (isolated fresh patch from r0_sha) also invalidates FND_LINE_A!
        ndir2, bdir2, bid2 = self._w2_setup("SYNTH_INH2", src, range_expr="1-1", batch_terms=[])
        _write_bytes(bdir2 / "staging" / "raw_inh.txt", raw0_txt.encode("utf-8"))
        self.assertEqual(self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_INH2", "--batch", bid2, "--raw0", str(bdir2 / "staging" / "raw_inh.txt"), "--delivery-id", "DEL_OK"])[0], 0)
        in2_sha = cm.read_json_file(bdir2 / "BATCH_STATE.json")["raw0_sha"]
        r2_0_sha = cm.sha256_file(bdir2 / "Reader_CURRENT.txt")
        ev2p = bdir2 / "staging" / "indep_inh.jsonl"
        ev2p_sha = _write_bytes(ev2p, cm.dump_jsonl_bytes([{"finding_id": "FND_LINE_A", "chapter_id": 1, "review_mode": "INDEPENDENT", "verdict": "PASS", "input_sha256": in2_sha, "reader_readback_sha": r2_0_sha, "session_id": "SES_001"}]))
        _write_bytes(
            bdir2 / "QA_LEDGER.jsonl",
            cm.dump_jsonl_bytes(
                [
                    _make_ledger_record("R1", 1, "radar_done", input_sha=in2_sha),
                    _make_ledger_record("S1", 1, "semantic_reviewed", input_sha=in2_sha),
                    _make_ledger_record(
                        "I1", 1, "verified", input_sha=in2_sha, action="FIX", action_status="applied_verified",
                        finding_id="FND_LINE_A", candidate_key=f"C1:L{l_a}:FND_LINE_A",
                        review_mode="INDEPENDENT", verdict="PASS", review_package_sha=ev2p_sha,
                        reader_readback_sha=r2_0_sha, blocking_level="B", evidence_ref="staging/indep_inh.jsonl", readback_sha=r2_0_sha,
                    ),
                    _make_ledger_record("SUM1", None, "summary", action="SUMMARY", action_status="summary_recorded"),
                ]
            ),
        )
        p_same = bdir2 / "staging" / "p_same.json"
        _write_json(p_same, {"expected_before_sha": r2_0_sha, "coord_mode": "absolute_line", "edits": [{"line": l_a, "expected_before": "Dòng một đã sửa xong.", "replacement": "Dòng một sửa đè lại."}]})
        rc_sm_ap, out_sm_ap, err_sm_ap = self.run_cli("guarded_patch.py", ["apply-reader", "--novel", "SYNTH_INH2", "--batch", bid2, "--patch-file", str(p_same)])
        self.assertEqual(rc_sm_ap, 0, (out_sm_ap, err_sm_ap))
        with (bdir2 / "QA_LEDGER.jsonl").open("ab") as lf:
            lf.write(cm.dump_jsonl_bytes([_make_ledger_record("FIX_SAME", 1, "verified", input_sha=in2_sha, action="FIX", action_status="applied_verified", finding_id="FND_SAME_C", candidate_key=f"C1:L{l_a}:FND_SAME_C", blocking_level="C", evidence_ref=f"history/deltas/{out_sm_ap['delta_id']}.json", readback_sha=out_sm_ap["after_sha"])]))
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_INH2", "--batch", bid2, "--chapters", "1", "--input-sha", in2_sha])[0], 0)
        rc_same, out_same, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_INH2", "--batch", bid2])
        self.assertEqual(rc_same, 3, out_same)
        self.assertTrue(any("A51_BLOCKING_STALE_READER_SHA:1:FND_LINE_A" in v for v in out_same["details"]["violations"]), out_same)


class TestV120G08AndG12(HelperTestBase):
    """Positive and fail-closed adversarial coverage for NWU v1.2.0 G08 and G12."""

    def _setup_w3_multi_ch(self, novel_id: str, num_ch: int) -> tuple[Path, Path, str, str]:
        p_unit = "陆昭立于九霄青莲剑阵之外，凝望脚下深渊与漫天飞雪，心中推演古碑玄机。"
        src_parts = [f"第{i}章 试炼第{i}关\n\n{p_unit}{p_unit}" for i in range(1, num_ch + 1)]
        src_text = "\n\n".join(src_parts) + "\n"
        terms = [
            _make_master_term("T_SECT", "九霄青莲剑阵", "Cửu Tiêu Thanh Liên Kiếm Trận", target_lock="ceo_lock", category="mechanic.skill"),
            _make_master_term("T_HERO", "陆昭", "Lục Chiêu", target_lock="ceo_lock", category="entity.character", gender="male"),
            _make_master_term("T_ABYSS", "深渊", "Vực Sâu", category="entity.location"),
        ]
        ndir = self.create_novel(novel_id, master_terms=terms)
        canon_p = ndir / "CANON_STYLE.md"
        canon_p.write_text(
            canon_p.read_text(encoding="utf-8")
            + "\n- `[rule_id: S01-PAIR-01]` `[status: active]` `[scope: global]` Pair-Wise Pronoun Matrix: `陆昭 <-> 沈砚` uses `ta / ngươi`.\n",
            encoding="utf-8",
        )
        rc_s, out_s, err_s = self.run_cli("batch.py", ["start", "--novel", novel_id, "--range", f"1-{num_ch}", "--w3-lane", "agent_direct", "--session", "S_W3_MAIN"])
        self.assertEqual(rc_s, 0, (out_s, err_s))
        bid = out_s["batch_id"]
        bdir = ndir / "batches" / bid
        src_p = ndir / "SOURCE" / "ORIGINAL" / f"{novel_id}_{bid}.txt"
        _write_bytes(src_p, src_text.encode("utf-8"))
        rc_cs, out_cs, err_cs = self.run_cli("batch.py", ["check-source", "--novel", novel_id, "--batch", bid, "--source", str(src_p), "--build-map"])
        self.assertEqual(rc_cs, 0, (out_cs, err_cs))

        bg_terms = [
            {"source": "九霄青莲剑阵", "target": "Cửu Tiêu Thanh Liên Kiếm Trận", "category": "skill"},
            {"source": "陆昭", "target": "Lục Chiêu", "category": "character", "gender": "male"},
            {"source": "深渊", "target": "Vực Sâu", "category": "location"},
        ]
        _write_json(bdir / "BATCH_GLOSSARY.json", {"name": f"{novel_id}_{bid}", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": bg_terms})
        _write_bytes(bdir / "STYLE.yaml", "translation: |-\n  Dịch tự nhiên, giữ đúng xưng hô và thuật ngữ khóa.\n".encode("utf-8"))
        dec_p = bdir / "staging" / "w2_dec.json"
        wl = [{"term_cn": "深渊", "branch": "B", "expected_target": "Vực Sâu", "ordinary_senses_note": "ordinary abyss -> vực thẳm"}]
        _write_json(dec_p, {"w4_watchlist": wl})
        deliv_id = "DEL_G08"
        rcpt_p = bdir / "deliveries" / f"{deliv_id}_receipt.json"
        _write_json(
            rcpt_p,
            {
                "delivery_id": deliv_id,
                "novel_id": novel_id,
                "edition_id": "ed_main",
                "batch_id": bid,
                "lineage_proven": True,
                "master_sha256": cm.sha256_file(ndir / "MASTER_GLOSSARY.json"),
                "source_clean_sha": cm.sha256_file(bdir / "SOURCE_CLEAN.txt"),
                "batch_glossary_sha": cm.sha256_file(bdir / "BATCH_GLOSSARY.json"),
                "style_yaml_sha": cm.sha256_file(bdir / "STYLE.yaml"),
                "w4_watchlist": wl,
            },
        )
        rc_v, out_v, err_v = self.run_cli(
            "integrity.py",
            [
                "verify-w2-delivery",
                "--novel", novel_id,
                "--batch", bid,
                "--out-dir", str(bdir / "deliveries" / deliv_id),
                "--delivery-receipt", str(rcpt_p),
                "--w2-decisions", str(dec_p),
            ],
        )
        self.assertEqual(rc_v, 0, (out_v, err_v))
        return ndir, bdir, bid, deliv_id

    @staticmethod
    def _vi_text_for_chapter(ch_num: int, variant: str = "A") -> str:
        tail = "cẩn trọng quan sát từng biến hóa." if variant == "A" else "lặng lẽ ghi nhớ từng dấu vết cổ."
        return (
            f"Chương {ch_num}: Thử thách thứ {ch_num}\n\n"
            "Lục Chiêu đứng ngoài Cửu Tiêu Thanh Liên Kiếm Trận, nhìn xuống Vực Sâu dưới chân giữa màn tuyết trắng bay lượn, "
            f"âm thầm suy diễn từng đường vân cổ xưa trên tấm bia đá trước mắt rồi {tail}\n"
        )

    def test_g08_continuous_work_order_shared_prefix_check_only_and_resume_guard(self) -> None:
        _, bdir, bid, _ = self._setup_w3_multi_ch("SYNTH_G08C", 4)
        # 1. Claim 4 contiguous chunks (>3 cap) via --mode continuous_work_order + --work-order-id
        rc1, out1, err1 = self.run_cli(
            "batch.py",
            [
                "w3-next", "--novel", "SYNTH_G08C", "--batch", bid,
                "--session", "S_W3_MAIN", "--mode", "continuous_work_order",
                "--max-chunks", "4", "--work-order-id", "wo_batch_c", "--soft-max-cjk", "80",
            ],
        )
        self.assertEqual(rc1, 0, (out1, err1))
        self.assertEqual(out1["execution_mode"], "continuous_work_order")
        self.assertEqual(out1["work_order_id"], "wo_batch_c")
        self.assertEqual(len(out1["claimed_chunks"]), 4)
        sp_rel = out1["static_prefix_relpath"]
        self.assertEqual(sp_rel, "staging/w3_chunks/packs/wo_batch_c_static_prefix.md")
        sp_bytes = (bdir / sp_rel).read_bytes()
        self.assertEqual(cm.sha256_bytes(sp_bytes), out1["static_prefix_sha256"])
        for idx, ci in enumerate(out1["claimed_chunks"]):
            pack_txt = (bdir / ci["input_pack_relpath"]).read_text(encoding="utf-8")
            self.assertIn("wo_batch_c_static_prefix.md", pack_txt)
            self.assertIn(out1["static_prefix_sha256"], pack_txt)
            self.assertNotIn("Dịch tự nhiên, giữ đúng xưng hô", pack_txt)
            expected_seam = "batch_start" if idx == 0 else "continuous_session_in_order"
            self.assertEqual(ci["pack_meta"]["continuity_pin"]["seam_mode"], expected_seam)
            self.assertFalse(ci["pack_meta"]["continuity_pin"]["w4_seam_check_required"])
            self.assertIn("`continuity_pin`:", pack_txt)
            self.assertIn(f'"seam_mode":"{expected_seam}"', pack_txt)

        # RESUME FIRST: re-calling continuous_work_order while earlier claimed chunks remain unvalidated fails closed
        rc_blk, out_blk, _ = self.run_cli(
            "batch.py",
            ["w3-next", "--novel", "SYNTH_G08C", "--batch", bid, "--session", "S_W3_MAIN", "--mode", "continuous_work_order", "--max-chunks", "2"],
        )
        self.assertEqual(rc_blk, cm.EXIT_CONFLICT, out_blk)
        self.assertEqual(out_blk["code"], "W3_PRIOR_CHUNK_NOT_VALIDATED")

        # 2. Write outputs for chunks 1..4 (+ newterms TSV for chunk 1) & run --check-only read-only worker validation
        c1, c2, c3, c4 = out1["claimed_chunks"]
        for ch_idx, ci in enumerate([c1, c2, c3, c4], 1):
            _write_bytes(bdir / ci["output_relpath"], self._vi_text_for_chapter(ch_idx).encode("utf-8"))
        nt1_p = bdir / c1["newterms_relpath"]
        _write_bytes(nt1_p, "source\ttarget\tcategory\n玄微秘库\tHuyền Vi Bí Khố\tlocation\n".encode("utf-8"))

        bs_before = cm.sha256_file(bdir / "BATCH_STATE.json")
        rc_co1, out_co1, err_co1 = self.run_cli(
            "integrity.py",
            [
                "validate-w3-chunk", "--novel", "SYNTH_G08C", "--batch", bid,
                "--chunk-id", c1["chunk_id"], "--output", str(bdir / c1["output_relpath"]),
                "--newterms", str(nt1_p), "--lane-generation", str(c1["lane_generation"]),
                "--attempt-id", str(c1["attempt_id"]), "--check-only",
            ],
        )
        self.assertEqual(rc_co1, 0, (out_co1, err_co1))
        self.assertEqual(out_co1["gate"], "W3_CHUNK_VALIDATE_CHECK_ONLY")
        rc_co2, out_co2, err_co2 = self.run_cli(
            "integrity.py",
            [
                "validate-w3-chunk", "--novel", "SYNTH_G08C", "--batch", bid,
                "--chunk-id", c2["chunk_id"], "--output", str(bdir / c2["output_relpath"]),
                "--lane-generation", str(c2["lane_generation"]), "--attempt-id", str(c2["attempt_id"]), "--check-only",
            ],
        )
        self.assertEqual(rc_co2, 0, (out_co2, err_co2))
        self.assertEqual(cm.sha256_file(bdir / "BATCH_STATE.json"), bs_before)

        # Out-of-order canonical validation (without --check-only) on chunk 2 before chunk 1 fails closed
        rc_ooo, out_ooo, _ = self.run_cli(
            "integrity.py",
            [
                "validate-w3-chunk", "--novel", "SYNTH_G08C", "--batch", bid,
                "--chunk-id", c2["chunk_id"], "--output", str(bdir / c2["output_relpath"]),
                "--lane-generation", str(c2["lane_generation"]), "--attempt-id", str(c2["attempt_id"]),
            ],
        )
        self.assertEqual(rc_ooo, cm.EXIT_CONFLICT, out_ooo)
        self.assertEqual(out_ooo["code"], "W3_CONTINUITY_PREREQ_UNVALIDATED")

        # 3. Validate & record chunk 1 -> chunk 2 -> chunk 3 -> chunk 4 sequentially
        for idx, ci in enumerate([c1, c2, c3, c4]):
            extra = ["--newterms", str(nt1_p)] if idx == 0 else []
            rc_v, out_v, err_v = self.run_cli(
                "integrity.py",
                [
                    "validate-w3-chunk", "--novel", "SYNTH_G08C", "--batch", bid,
                    "--chunk-id", ci["chunk_id"], "--output", str(bdir / ci["output_relpath"]),
                    "--lane-generation", str(ci["lane_generation"]), "--attempt-id", str(ci["attempt_id"]),
                    *extra,
                ],
            )
            self.assertEqual(rc_v, 0, (ci["chunk_id"], out_v, err_v))
            rc_r, out_r, err_r = self.run_cli(
                "batch.py",
                [
                    "w3-record", "--novel", "SYNTH_G08C", "--batch", bid, "--chunk-id", ci["chunk_id"],
                    "--session", "S_W3_WORKER", "--lane-generation", str(ci["lane_generation"]),
                    "--attempt-id", str(ci["attempt_id"]), "--input-pack-sha", ci["input_pack_sha256"],
                    "--output-sha", out_v["output_sha256"], "--status", "validated",
                ],
            )
            self.assertEqual(rc_r, 0, (ci["chunk_id"], out_r, err_r))

        bs_done = cm.read_json_file(bdir / "BATCH_STATE.json")
        c2_pin = bs_done["w3_chunks"][1]["metrics"]["continuity_pin"]
        self.assertEqual(c2_pin["prev_chunk_output_sha256"], bs_done["w3_chunks"][0]["output_sha256"])
        self.assertNotIn("provisional_newterms_pins", c2_pin)
        self.assertEqual(c2_pin["provisional_newterms_count"], 1)
        self.assertEqual(c2_pin["provisional_newterms_pinned_up_to"], "chunk_001")
        self.assertEqual(
            c2_pin["provisional_newterms_digest_sha256"],
            cm.sha256_bytes(json.dumps([["chunk_001", 1, cm.sha256_file(nt1_p)]], separators=(",", ":")).encode("utf-8")),
        )

        rc_m, out_m, err_m = self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_G08C", "--batch", bid])
        self.assertEqual(rc_m, 0, (out_m, err_m))
        q_items = [json.loads(ln) for ln in (bdir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual([it["feedback_id"] for it in q_items], [f"W3NT_{bid}_g1_chunk_001"])
        self.assertTrue(isinstance(q_items[0].get("summary"), str) and "candidate term(s)" in q_items[0]["summary"], q_items[0])

        # 4. Incremental pin check: chunk_001 pre-validated -> WO claims chunk_002 + chunk_003 (with nt2 on chunk_002) -> chunk_003 pins BOTH!
        _, bdir_inc, bid_inc, _ = self._setup_w3_multi_ch("SYNTH_G08INC", 3)
        rc_i1, out_i1, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08INC", "--batch", bid_inc, "--session", "S_INC", "--mode", "sequential", "--soft-max-cjk", "80"])
        self.assertEqual(rc_i1, 0, out_i1)
        ic1 = out_i1["claimed_chunks"][0]
        _write_bytes(bdir_inc / ic1["output_relpath"], self._vi_text_for_chapter(1).encode("utf-8"))
        int1 = bdir_inc / ic1["newterms_relpath"]
        _write_bytes(int1, "source\ttarget\tcategory\n玄微库A\tHuyền Vi Khố A\tlocation\n".encode("utf-8"))
        rc_iv1, ov_iv1, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08INC", "--batch", bid_inc, "--chunk-id", ic1["chunk_id"], "--output", str(bdir_inc / ic1["output_relpath"]), "--newterms", str(int1), "--lane-generation", "1", "--attempt-id", "1"])
        self.assertEqual(rc_iv1, 0, ov_iv1)
        self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08INC", "--batch", bid_inc, "--chunk-id", ic1["chunk_id"], "--session", "S_INC", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", ic1["input_pack_sha256"], "--output-sha", ov_iv1["output_sha256"], "--status", "validated"])[0], 0)

        rc_i23, out_i23, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08INC", "--batch", bid_inc, "--session", "S_INC", "--mode", "continuous_work_order", "--max-chunks", "2", "--soft-max-cjk", "80"])
        self.assertEqual(rc_i23, 0, out_i23)
        ic2, ic3 = out_i23["claimed_chunks"]
        _write_bytes(bdir_inc / ic2["output_relpath"], self._vi_text_for_chapter(2).encode("utf-8"))
        int2 = bdir_inc / ic2["newterms_relpath"]
        _write_bytes(int2, "source\ttarget\tcategory\n玄微库B\tHuyền Vi Khố B\tlocation\n".encode("utf-8"))
        _write_bytes(bdir_inc / ic3["output_relpath"], self._vi_text_for_chapter(3).encode("utf-8"))
        rc_iv2, ov_iv2, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08INC", "--batch", bid_inc, "--chunk-id", ic2["chunk_id"], "--output", str(bdir_inc / ic2["output_relpath"]), "--newterms", str(int2), "--lane-generation", "1", "--attempt-id", "1"])
        self.assertEqual(rc_iv2, 0, ov_iv2)
        self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08INC", "--batch", bid_inc, "--chunk-id", ic2["chunk_id"], "--session", "S_INC", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", ic2["input_pack_sha256"], "--output-sha", ov_iv2["output_sha256"], "--status", "validated"])[0], 0)
        rc_iv3, ov_iv3, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08INC", "--batch", bid_inc, "--chunk-id", ic3["chunk_id"], "--output", str(bdir_inc / ic3["output_relpath"]), "--lane-generation", "1", "--attempt-id", "1"])
        self.assertEqual(rc_iv3, 0, ov_iv3)
        c3_pin = ov_iv3["metrics"]["continuity_pin"]
        self.assertNotIn("provisional_newterms_pins", c3_pin)
        self.assertEqual(c3_pin["provisional_newterms_count"], 2)
        self.assertEqual(c3_pin["provisional_newterms_pinned_up_to"], "chunk_002")
        self.assertEqual(
            c3_pin["provisional_newterms_digest_sha256"],
            cm.sha256_bytes(
                json.dumps(
                    [
                        ["chunk_001", 1, cm.sha256_file(int1)],
                        ["chunk_002", 1, cm.sha256_file(int2)],
                    ],
                    separators=(",", ":"),
                ).encode("utf-8")
            ),
        )

        # 5. P1 #1 / #3 / #4 guards: out-of-order --chunk-id, --work-order-id static prefix conflict, and invalid seam_mode pin
        _, bdir_ord, bid_ord, _ = self._setup_w3_multi_ch("SYNTH_G08ORD", 3)
        rc_ooo_cid, out_ooo_cid, _ = self.run_cli(
            "batch.py",
            ["w3-next", "--novel", "SYNTH_G08ORD", "--batch", bid_ord, "--session", "S_ORD", "--mode", "continuous_work_order", "--chunk-id", "chunk_002", "--soft-max-cjk", "80"],
        )
        self.assertEqual(rc_ooo_cid, cm.EXIT_CONFLICT, out_ooo_cid)
        self.assertEqual(out_ooo_cid["code"], "W3_PRIOR_CHUNK_NOT_VALIDATED")

        # Validate chunk_001 with --work-order-id wo_fixed, then chunk_002 idempotently, then mutate CANON_STYLE.md -> CONFLICT
        rc_wo1, out_wo1, _ = self.run_cli(
            "batch.py",
            ["w3-next", "--novel", "SYNTH_G08ORD", "--batch", bid_ord, "--session", "S_ORD", "--mode", "continuous_work_order", "--max-chunks", "1", "--work-order-id", "wo_fixed", "--soft-max-cjk", "80"],
        )
        self.assertEqual(rc_wo1, 0, out_wo1)
        woc1 = out_wo1["claimed_chunks"][0]
        sp_fixed_p = bdir_ord / out_wo1["static_prefix_relpath"]
        orig_sp_sha = cm.sha256_file(sp_fixed_p)
        _write_bytes(bdir_ord / woc1["output_relpath"], self._vi_text_for_chapter(1).encode("utf-8"))
        rv_wo1, ov_wo1, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08ORD", "--batch", bid_ord, "--chunk-id", woc1["chunk_id"], "--output", str(bdir_ord / woc1["output_relpath"]), "--lane-generation", "1", "--attempt-id", "1"])
        self.assertEqual(rv_wo1, 0, ov_wo1)
        self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08ORD", "--batch", bid_ord, "--chunk-id", woc1["chunk_id"], "--session", "S_ORD", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", woc1["input_pack_sha256"], "--output-sha", ov_wo1["output_sha256"], "--status", "validated"])[0], 0)

        rc_wo2, out_wo2, _ = self.run_cli(
            "batch.py",
            ["w3-next", "--novel", "SYNTH_G08ORD", "--batch", bid_ord, "--session", "S_ORD", "--mode", "continuous_work_order", "--max-chunks", "1", "--work-order-id", "wo_fixed", "--soft-max-cjk", "80"],
        )
        self.assertEqual(rc_wo2, 0, out_wo2)
        self.assertEqual(cm.sha256_file(sp_fixed_p), orig_sp_sha)
        woc2 = out_wo2["claimed_chunks"][0]
        _write_bytes(bdir_ord / woc2["output_relpath"], self._vi_text_for_chapter(2).encode("utf-8"))
        rv_wo2, ov_wo2, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08ORD", "--batch", bid_ord, "--chunk-id", woc2["chunk_id"], "--output", str(bdir_ord / woc2["output_relpath"]), "--lane-generation", "1", "--attempt-id", "1"])
        self.assertEqual(rv_wo2, 0, ov_wo2)
        self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08ORD", "--batch", bid_ord, "--chunk-id", woc2["chunk_id"], "--session", "S_ORD", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", woc2["input_pack_sha256"], "--output-sha", ov_wo2["output_sha256"], "--status", "validated"])[0], 0)

        canon_ord = self.ws / "novels" / "SYNTH_G08ORD" / "CANON_STYLE.md"
        canon_ord.write_text(canon_ord.read_text(encoding="utf-8") + "\n## Pair-Wise Pronoun Override\n- `陆昭 <-> 沈砚` uses `huynh / đệ`.\n", encoding="utf-8")
        rc_wo_conf, out_wo_conf, _ = self.run_cli(
            "batch.py",
            ["w3-next", "--novel", "SYNTH_G08ORD", "--batch", bid_ord, "--session", "S_ORD", "--mode", "continuous_work_order", "--max-chunks", "1", "--work-order-id", "wo_fixed", "--soft-max-cjk", "80"],
        )
        self.assertEqual(rc_wo_conf, cm.EXIT_CONFLICT, out_wo_conf)
        self.assertEqual(out_wo_conf["code"], "WORK_ORDER_STATIC_PREFIX_CONFLICT")
        self.assertEqual(cm.sha256_file(sp_fixed_p), orig_sp_sha)

        # P1 #4b: Deleting static_prefix.md while earlier .pack.md exists MUST still reject drifted authority on same --work-order-id
        sp_fixed_p.unlink()
        rc_wo_del, out_wo_del, _ = self.run_cli(
            "batch.py",
            ["w3-next", "--novel", "SYNTH_G08ORD", "--batch", bid_ord, "--session", "S_ORD", "--mode", "continuous_work_order", "--max-chunks", "1", "--work-order-id", "wo_fixed", "--soft-max-cjk", "80"],
        )
        self.assertEqual(rc_wo_del, cm.EXIT_CONFLICT, out_wo_del)
        self.assertEqual(out_wo_del["code"], "WORK_ORDER_STATIC_PREFIX_CONFLICT")
        self.assertFalse(sp_fixed_p.exists())

        # Stripping static_prefix_sha256 from existing .pack.md header while keeping work_order_id MUST ALSO fail closed
        pk1_p = bdir_ord / woc1["input_pack_relpath"]
        orig_pk1_bytes = pk1_p.read_bytes()
        pk1_stripped = "\n".join(
            ln for ln in orig_pk1_bytes.decode("utf-8").splitlines() if not ln.startswith("- `static_prefix_sha256`:")
        ) + "\n"
        _write_bytes(pk1_p, pk1_stripped.encode("utf-8"))
        rc_wo_strip, out_wo_strip, _ = self.run_cli(
            "batch.py",
            ["w3-next", "--novel", "SYNTH_G08ORD", "--batch", bid_ord, "--session", "S_ORD", "--mode", "continuous_work_order", "--max-chunks", "1", "--work-order-id", "wo_fixed", "--soft-max-cjk", "80"],
        )
        self.assertEqual(rc_wo_strip, cm.EXIT_CONFLICT, out_wo_strip)
        self.assertEqual(out_wo_strip["code"], "WORK_ORDER_STATIC_PREFIX_CONFLICT")
        _write_bytes(pk1_p, orig_pk1_bytes)

        # P1 #3: --reclaim on chunk_002 while chunk_001 is still claimed MUST fail closed in both in-order modes
        _, _, bid_recl, _ = self._setup_w3_multi_ch("SYNTH_G08RECL", 2)
        self.assertEqual(self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08RECL", "--batch", bid_recl, "--session", "S_REC", "--mode", "sequential", "--soft-max-cjk", "80"])[0], 0)
        for bad_mode in ("sequential", "continuous_work_order"):
            rc_rc_blk, out_rc_blk, _ = self.run_cli(
                "batch.py",
                ["w3-next", "--novel", "SYNTH_G08RECL", "--batch", bid_recl, "--session", "S_REC", "--mode", bad_mode, "--chunk-id", "chunk_002", "--reclaim"],
            )
            self.assertEqual(rc_rc_blk, cm.EXIT_CONFLICT, (bad_mode, out_rc_blk))
            self.assertEqual(out_rc_blk["code"], "W3_PRIOR_CHUNK_NOT_VALIDATED")

        from workflow.tests import validate_schemas as vs

        bad_bs = cm.read_json_file(bdir_ord / "BATCH_STATE.json")
        bad_cases = [
            ("sequential", {"seam_mode": "typo", "w4_seam_check_required": False}),
            ("sequential", {"seam_mode": [], "w4_seam_check_required": False}),
            ("sequential", {}),
            ("parallel_frozen", {"seam_mode": "parallel_frozen_source_tail", "w4_seam_check_required": False}),
            ("continuous_work_order", {"seam_mode": "unvalidated_prior", "w4_seam_check_required": False}),
            ([], {"seam_mode": "unvalidated_prior", "w4_seam_check_required": False}),
        ]
        for ex_mode, bad_pin in bad_cases:
            bad_chunk = copy.deepcopy(bad_bs["w3_chunks"][0])
            bad_chunk["execution_mode"] = ex_mode
            bad_chunk["metrics"] = {"continuity_pin": bad_pin}
            self.assertTrue(cm.check_w3_continuity_stale([bad_chunk], 0, 1)[0], (ex_mode, bad_pin))
            bad_bs["w3_chunks"][0] = bad_chunk
            self.assertTrue(
                any("BATCH_STATE_W3_INVALID_CONTINUITY_PIN:chunk_001" in e for e in vs.validate_batch_state_invariants(bad_bs)),
                (ex_mode, bad_pin),
            )

    def test_g08_upstream_retry_failure_and_newterms_drift_trigger_continuity_stale_and_recovery(self) -> None:
        _, bdir, bid, _ = self._setup_w3_multi_ch("SYNTH_G08S", 3)
        rc_n, out_n, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08S", "--batch", bid, "--session", "S_W3_S", "--mode", "continuous_work_order", "--max-chunks", "3", "--soft-max-cjk", "80"])
        self.assertEqual(rc_n, 0, out_n)
        c1, c2, c3 = out_n["claimed_chunks"]
        nt1_p = bdir / c1["newterms_relpath"]
        _write_bytes(nt1_p, "source\ttarget\tcategory\n古碑残纹\tCổ Bi Tàn Văn\tartifact\n".encode("utf-8"))
        for idx, ci in enumerate([c1, c2, c3], 1):
            _write_bytes(bdir / ci["output_relpath"], self._vi_text_for_chapter(idx, "A").encode("utf-8"))
            extra = ["--newterms", str(nt1_p)] if idx == 1 else []
            rv, ov, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08S", "--batch", bid, "--chunk-id", ci["chunk_id"], "--output", str(bdir / ci["output_relpath"]), "--lane-generation", "1", "--attempt-id", "1", *extra])
            self.assertEqual(rv, 0, ov)
            rr, orr, _ = self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08S", "--batch", bid, "--chunk-id", ci["chunk_id"], "--session", "S_W3_S", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", ci["input_pack_sha256"], "--output-sha", ov["output_sha256"], "--status", "validated"])
            self.assertEqual(rr, 0, orr)

        # Subcase A: Change upstream c1 output after validation & re-validate c1 -> c2 & c3 fail closed (W3_CONTINUITY_STALE)
        _write_bytes(bdir / c1["output_relpath"], self._vi_text_for_chapter(1, "B").encode("utf-8"))
        rv_re, ov_re, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08S", "--batch", bid, "--chunk-id", "chunk_001", "--output", str(bdir / c1["output_relpath"]), "--newterms", str(nt1_p), "--lane-generation", "1", "--attempt-id", "1"])
        self.assertEqual(rv_re, 0, ov_re)
        self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08S", "--batch", bid, "--chunk-id", "chunk_001", "--session", "S_W3_S", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", c1["input_pack_sha256"], "--output-sha", ov_re["output_sha256"], "--status", "validated"])[0], 0)

        for cmd_tool, argv in (
            ("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08S", "--batch", bid, "--chunk-id", "chunk_002", "--output", str(bdir / c2["output_relpath"]), "--lane-generation", "1", "--attempt-id", "1"]),
            ("batch.py", ["w3-record", "--novel", "SYNTH_G08S", "--batch", bid, "--chunk-id", "chunk_002", "--session", "S_W3_S", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", c2["input_pack_sha256"], "--output-sha", cm.sha256_file(bdir / c2["output_relpath"]), "--status", "validated"]),
            ("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_G08S", "--batch", bid]),
        ):
            rc_st, out_st, _ = self.run_cli(cmd_tool, argv)
            self.assertEqual(rc_st, cm.EXIT_CONFLICT, (cmd_tool, out_st))
            self.assertEqual(out_st["code"], "W3_CONTINUITY_STALE")

        # Recovery: w3-next claims stale chunk_002 + chunk_003 (must NOT falsely return ALL_DONE!)
        rc_rec_wo, out_rec_wo, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08S", "--batch", bid, "--session", "S_W3_S", "--mode", "continuous_work_order", "--max-chunks", "2"])
        self.assertEqual(rc_rec_wo, 0, out_rec_wo)
        self.assertEqual([x["chunk_id"] for x in out_rec_wo["claimed_chunks"]], ["chunk_002", "chunk_003"])
        for ch_idx, rci in enumerate(out_rec_wo["claimed_chunks"], 2):
            _write_bytes(bdir / rci["output_relpath"], self._vi_text_for_chapter(ch_idx, "B").encode("utf-8"))
            rv_rec, ov_rec, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08S", "--batch", bid, "--chunk-id", rci["chunk_id"], "--output", str(bdir / rci["output_relpath"]), "--lane-generation", "1", "--attempt-id", str(rci["attempt_id"])])
            self.assertEqual(rv_rec, 0, ov_rec)
            self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08S", "--batch", bid, "--chunk-id", rci["chunk_id"], "--session", "S_W3_S", "--lane-generation", "1", "--attempt-id", str(rci["attempt_id"]), "--input-pack-sha", rci["input_pack_sha256"], "--output-sha", ov_rec["output_sha256"], "--status", "validated"])[0], 0)
        rc_m_ok, out_m_ok, _ = self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_G08S", "--batch", bid])
        self.assertEqual(rc_m_ok, 0, out_m_ok)

        # Subcase B: w3-record --status failed + retry with drifted newterms_sha256 triggers W3_CONTINUITY_STALE until recovered via --reclaim
        _, bdir2, bid2, _ = self._setup_w3_multi_ch("SYNTH_G08N", 2)
        rc_n2, out_n2, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08N", "--batch", bid2, "--session", "S_W3_N", "--mode", "continuous_work_order", "--max-chunks", "2", "--soft-max-cjk", "80"])
        self.assertEqual(rc_n2, 0, out_n2)
        nc1, nc2 = out_n2["claimed_chunks"]
        nnt1 = bdir2 / nc1["newterms_relpath"]
        _write_bytes(nnt1, "source\ttarget\tcategory\n秘库\tBí Khố Một\tlocation\n".encode("utf-8"))
        for idx, ci in enumerate([nc1, nc2], 1):
            _write_bytes(bdir2 / ci["output_relpath"], self._vi_text_for_chapter(idx, "A").encode("utf-8"))
            extra = ["--newterms", str(nnt1)] if idx == 1 else []
            rv, ov, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08N", "--batch", bid2, "--chunk-id", ci["chunk_id"], "--output", str(bdir2 / ci["output_relpath"]), "--lane-generation", "1", "--attempt-id", "1", *extra])
            self.assertEqual(rv, 0, ov)
            self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08N", "--batch", bid2, "--chunk-id", ci["chunk_id"], "--session", "S_W3_N", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", ci["input_pack_sha256"], "--output-sha", ov["output_sha256"], "--status", "validated"])[0], 0)

        rc_fail1, out_fail1, _ = self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08N", "--batch", bid2, "--chunk-id", "chunk_001", "--session", "S_W3_N", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", nc1["input_pack_sha256"], "--status", "failed"])
        self.assertEqual(rc_fail1, 0, out_fail1)
        rc_r1, out_r1, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08N", "--batch", bid2, "--session", "S_W3_N", "--chunk-id", "chunk_001"])
        self.assertEqual(rc_r1, 0, out_r1)
        rc1_att2 = out_r1["claimed_chunks"][0]
        _write_bytes(bdir2 / rc1_att2["output_relpath"], self._vi_text_for_chapter(1, "A").encode("utf-8"))
        nnt1_v2 = bdir2 / rc1_att2["newterms_relpath"]
        _write_bytes(nnt1_v2, "source\ttarget\tcategory\n秘库\tBí Khố Hai\tlocation\n".encode("utf-8"))
        rv_a2, ov_a2, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08N", "--batch", bid2, "--chunk-id", "chunk_001", "--output", str(bdir2 / rc1_att2["output_relpath"]), "--newterms", str(nnt1_v2), "--lane-generation", "1", "--attempt-id", "2"])
        self.assertEqual(rv_a2, 0, ov_a2)
        self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08N", "--batch", bid2, "--chunk-id", "chunk_001", "--session", "S_W3_N", "--lane-generation", "1", "--attempt-id", "2", "--input-pack-sha", rc1_att2["input_pack_sha256"], "--output-sha", ov_a2["output_sha256"], "--status", "validated"])[0], 0)

        rc_stale_nt, out_stale_nt, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08N", "--batch", bid2, "--chunk-id", "chunk_002", "--output", str(bdir2 / nc2["output_relpath"]), "--lane-generation", "1", "--attempt-id", "1"])
        self.assertEqual(rc_stale_nt, cm.EXIT_CONFLICT, out_stale_nt)
        self.assertEqual(out_stale_nt["code"], "W3_CONTINUITY_STALE")

        # Reclaim stale validated chunk_002 cleanly via --reclaim --attempt-id 1 and complete merge!
        rc_rc2, out_rc2, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08N", "--batch", bid2, "--session", "S_W3_N", "--chunk-id", "chunk_002", "--reclaim", "--attempt-id", "1"])
        self.assertEqual(rc_rc2, 0, out_rc2)
        nc2_a2 = out_rc2["claimed_chunks"][0]
        _write_bytes(bdir2 / nc2_a2["output_relpath"], self._vi_text_for_chapter(2, "A").encode("utf-8"))
        rv_c2a2, ov_c2a2, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08N", "--batch", bid2, "--chunk-id", "chunk_002", "--output", str(bdir2 / nc2_a2["output_relpath"]), "--lane-generation", "1", "--attempt-id", "2"])
        self.assertEqual(rv_c2a2, 0, ov_c2a2)
        self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08N", "--batch", bid2, "--chunk-id", "chunk_002", "--session", "S_W3_N", "--lane-generation", "1", "--attempt-id", "2", "--input-pack-sha", nc2_a2["input_pack_sha256"], "--output-sha", ov_c2a2["output_sha256"], "--status", "validated"])[0], 0)
        self.assertEqual(self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_G08N", "--batch", bid2])[0], 0)

    def test_g08_parallel_frozen_w3seam_a51_enforcement_and_g12_contracts(self) -> None:
        # 1. parallel_frozen emits idempotent W3SEAM_* and blocks check-a51 until acked DONE
        _, bdir, bid, deliv_id = self._setup_w3_multi_ch("SYNTH_G08P", 2)
        rc_pf, out_pf, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08P", "--batch", bid, "--session", "S_W3_P", "--mode", "parallel_frozen", "--max-chunks", "2", "--soft-max-cjk", "80"])
        self.assertEqual(rc_pf, 0, out_pf)
        pc1, pc2 = out_pf["claimed_chunks"]
        self.assertEqual(pc2["pack_meta"]["continuity_pin"]["seam_mode"], "parallel_frozen_source_tail")
        self.assertTrue(pc2["pack_meta"]["continuity_pin"]["w4_seam_check_required"])
        for idx, ci in enumerate([pc1, pc2], 1):
            _write_bytes(bdir / ci["output_relpath"], self._vi_text_for_chapter(idx).encode("utf-8"))
            rv, ov, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08P", "--batch", bid, "--chunk-id", ci["chunk_id"], "--output", str(bdir / ci["output_relpath"]), "--lane-generation", "1", "--attempt-id", "1"])
            self.assertEqual(rv, 0, ov)
            self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08P", "--batch", bid, "--chunk-id", ci["chunk_id"], "--session", "S_W3_P", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", ci["input_pack_sha256"], "--output-sha", ov["output_sha256"], "--status", "validated"])[0], 0)

        self.assertEqual(self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_G08P", "--batch", bid])[0], 0)
        self.assertEqual(self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_G08P", "--batch", bid])[0], 0)
        q_p = bdir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
        q_items = [json.loads(ln) for ln in q_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(q_items), 1)
        self.assertEqual(q_items[0]["feedback_id"], f"W3SEAM_{bid}_g1")
        self.assertEqual(q_items[0]["status"], "PENDING")

        rc_in, out_in, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_G08P", "--batch", bid, "--raw0", str(bdir / "staging" / "W3_DIRECT_MERGED_RAW0.txt"), "--delivery-id", deliv_id, "--origin", "w3_direct", "--session", "S_W4_FRESH"])
        self.assertEqual(rc_in, 0, out_in)
        in_sha = out_in["raw0_sha"]
        _write_bytes(
            bdir / "QA_LEDGER.jsonl",
            cm.dump_jsonl_bytes(
                [
                    _make_ledger_record("R1", 1, "radar_done", input_sha=in_sha),
                    _make_ledger_record("S1", 1, "semantic_reviewed", input_sha=in_sha),
                    _make_ledger_record("R2", 2, "radar_done", input_sha=in_sha),
                    _make_ledger_record("S2", 2, "semantic_reviewed", input_sha=in_sha),
                    _make_ledger_record("SUM1", None, "summary", action="SUMMARY", action_status="summary_recorded"),
                ]
            ),
        )
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_G08P", "--batch", bid, "--chapters", "1-2", "--input-sha", in_sha])[0], 0)
        rc_a51_fail, out_a51_fail, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G08P", "--batch", bid])
        self.assertEqual(rc_a51_fail, cm.EXIT_GATE_BLOCKED, out_a51_fail)
        self.assertTrue(any("A51_W4_FEEDBACK_PENDING" in v and f"W3SEAM_{bid}_g1" in v for v in out_a51_fail["details"]["violations"]), out_a51_fail)

        q_items[0]["status"] = "DONE"
        _write_bytes(q_p, cm.dump_jsonl_bytes(q_items))
        rc_a51_ok, out_a51_ok, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G08P", "--batch", bid])
        self.assertEqual(rc_a51_ok, 0, out_a51_ok)

        # P0 #2a: Deleting WORKFLOW_FEEDBACK_QUEUE.jsonl despite w4_seam_check_required=true MUST fail check-a51
        saved_q = q_p.read_bytes()
        q_p.unlink()
        rc_a51_miss, out_a51_miss, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G08P", "--batch", bid])
        self.assertEqual(rc_a51_miss, cm.EXIT_GATE_BLOCKED, out_a51_miss)
        self.assertTrue(any("A51_W4_SEAM_FEEDBACK_MISSING:chunk_002" in v for v in out_a51_miss["details"]["violations"]), out_a51_miss)
        _write_bytes(q_p, saved_q)

        # P1-reg: Terminal W3SEAM_* rolled over into history/WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl keeps check-a51 PASS
        (bdir / "history").mkdir(parents=True, exist_ok=True)
        _write_bytes(bdir / "history" / "WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl", saved_q)
        _write_bytes(q_p, b"")
        rc_a51_arch, out_a51_arch, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G08P", "--batch", bid])
        self.assertEqual(rc_a51_arch, 0, out_a51_arch)
        _write_bytes(q_p, saved_q)

        # P0 #2b: Re-merging in same lane_generation with expanded seam_chunks emits a new PENDING W3SEAM_<batch>_g<gen>_<sig8>
        _, bdir2, bid2, deliv2 = self._setup_w3_multi_ch("SYNTH_G08P2", 3)
        rc_p2_1, out_p2_1, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08P2", "--batch", bid2, "--session", "S_P2", "--mode", "sequential", "--soft-max-cjk", "80"])
        self.assertEqual(rc_p2_1, 0, out_p2_1)
        p2c1 = out_p2_1["claimed_chunks"][0]
        # Claim chunk_002 in parallel_frozen while chunk_001 is still claimed -> chunk_002 gets parallel_frozen_source_tail
        rc_p2_2, out_p2_2, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08P2", "--batch", bid2, "--session", "S_P2", "--mode", "parallel_frozen", "--chunk-id", "chunk_002"])
        self.assertEqual(rc_p2_2, 0, out_p2_2)
        p2c2 = out_p2_2["claimed_chunks"][0]
        self.assertTrue(p2c2["pack_meta"]["continuity_pin"]["w4_seam_check_required"])
        for ch_idx, p2ci in ((1, p2c1), (2, p2c2)):
            _write_bytes(bdir2 / p2ci["output_relpath"], self._vi_text_for_chapter(ch_idx).encode("utf-8"))
            rv_i, ov_i, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08P2", "--batch", bid2, "--chunk-id", p2ci["chunk_id"], "--output", str(bdir2 / p2ci["output_relpath"]), "--lane-generation", "1", "--attempt-id", "1"])
            self.assertEqual(rv_i, 0, ov_i)
            self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08P2", "--batch", bid2, "--chunk-id", p2ci["chunk_id"], "--session", "S_P2", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", p2ci["input_pack_sha256"], "--output-sha", ov_i["output_sha256"], "--status", "validated"])[0], 0)

        rc_p2_3, out_p2_3, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08P2", "--batch", bid2, "--session", "S_P2", "--mode", "sequential", "--soft-max-cjk", "80"])
        self.assertEqual(rc_p2_3, 0, out_p2_3)
        p2c3 = out_p2_3["claimed_chunks"][0]
        _write_bytes(bdir2 / p2c3["output_relpath"], self._vi_text_for_chapter(3).encode("utf-8"))
        rv3, ov3, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08P2", "--batch", bid2, "--chunk-id", p2c3["chunk_id"], "--output", str(bdir2 / p2c3["output_relpath"]), "--lane-generation", "1", "--attempt-id", "1"])
        self.assertEqual(rv3, 0, ov3)
        self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08P2", "--batch", bid2, "--chunk-id", p2c3["chunk_id"], "--session", "S_P2", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", p2c3["input_pack_sha256"], "--output-sha", ov3["output_sha256"], "--status", "validated"])[0], 0)

        self.assertEqual(self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_G08P2", "--batch", bid2])[0], 0)
        qp2 = bdir2 / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
        q2_items = [json.loads(ln) for ln in qp2.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual([x["feedback_id"] for x in q2_items], [f"W3SEAM_{bid2}_g1"])
        q2_items[0]["status"] = "DONE"
        _write_bytes(qp2, cm.dump_jsonl_bytes(q2_items))

        # Reclaim chunk_003 in parallel_frozen while chunk_002 is temporarily failed -> expanded seam_chunks = [chunk_002, chunk_003]
        self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08P2", "--batch", bid2, "--chunk-id", "chunk_001", "--session", "S_P2", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", p2c1["input_pack_sha256"], "--status", "failed"])[0], 0)
        self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08P2", "--batch", bid2, "--chunk-id", "chunk_002", "--session", "S_P2", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", p2c2["input_pack_sha256"], "--status", "failed"])[0], 0)
        self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08P2", "--batch", bid2, "--chunk-id", "chunk_003", "--session", "S_P2", "--lane-generation", "1", "--attempt-id", "1", "--input-pack-sha", p2c3["input_pack_sha256"], "--status", "failed"])[0], 0)
        rc_p2_1r, out_p2_1r, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08P2", "--batch", bid2, "--session", "S_P2", "--chunk-id", "chunk_001", "--mode", "sequential"])
        self.assertEqual(rc_p2_1r, 0, out_p2_1r)
        p2c1_a2 = out_p2_1r["claimed_chunks"][0]
        rc_p2_2r, out_p2_2r, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08P2", "--batch", bid2, "--session", "S_P2", "--chunk-id", "chunk_002", "--mode", "parallel_frozen"])
        self.assertEqual(rc_p2_2r, 0, out_p2_2r)
        p2c2_a2 = out_p2_2r["claimed_chunks"][0]
        rc_p2_3r, out_p2_3r, _ = self.run_cli("batch.py", ["w3-next", "--novel", "SYNTH_G08P2", "--batch", bid2, "--session", "S_P2", "--chunk-id", "chunk_003", "--mode", "parallel_frozen"])
        self.assertEqual(rc_p2_3r, 0, out_p2_3r)
        p2c3_a2 = out_p2_3r["claimed_chunks"][0]
        for ch_idx, p2ci in ((1, p2c1_a2), (2, p2c2_a2), (3, p2c3_a2)):
            _write_bytes(bdir2 / p2ci["output_relpath"], self._vi_text_for_chapter(ch_idx).encode("utf-8"))
            rv_a2, ov_a2, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08P2", "--batch", bid2, "--chunk-id", p2ci["chunk_id"], "--output", str(bdir2 / p2ci["output_relpath"]), "--lane-generation", "1", "--attempt-id", "2"])
            self.assertEqual(rv_a2, 0, ov_a2)
            self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08P2", "--batch", bid2, "--chunk-id", p2ci["chunk_id"], "--session", "S_P2", "--lane-generation", "1", "--attempt-id", "2", "--input-pack-sha", p2ci["input_pack_sha256"], "--output-sha", ov_a2["output_sha256"], "--status", "validated"])[0], 0)

        rc_m_exp, out_m_exp, _ = self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_G08P2", "--batch", bid2])
        self.assertEqual(rc_m_exp, 0, out_m_exp)
        self.assertEqual(out_m_exp["feedback_items_added"], 1)
        rc_m_dup, out_m_dup, _ = self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_G08P2", "--batch", bid2])
        self.assertEqual(rc_m_dup, 0, out_m_dup)
        self.assertEqual(out_m_dup["feedback_items_added"], 0)
        q2_after = [json.loads(ln) for ln in qp2.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(q2_after), 2)
        self.assertTrue(q2_after[1]["feedback_id"].startswith(f"W3SEAM_{bid2}_g1_"))
        self.assertEqual(q2_after[1]["status"], "PENDING")

        # Mark item 2 DONE, then alter chunk_003 output with SAME seam list -> MUST emit a 3rd PENDING W3SEAM bound to new fingerprint!
        q2_after[1]["status"] = "DONE"
        _write_bytes(qp2, cm.dump_jsonl_bytes(q2_after))
        _write_bytes(bdir2 / p2c3_a2["output_relpath"], self._vi_text_for_chapter(3, "B").encode("utf-8"))
        rv3_b, ov3_b, _ = self.run_cli("integrity.py", ["validate-w3-chunk", "--novel", "SYNTH_G08P2", "--batch", bid2, "--chunk-id", "chunk_003", "--output", str(bdir2 / p2c3_a2["output_relpath"]), "--lane-generation", "1", "--attempt-id", "2"])
        self.assertEqual(rv3_b, 0, ov3_b)
        self.assertEqual(self.run_cli("batch.py", ["w3-record", "--novel", "SYNTH_G08P2", "--batch", bid2, "--chunk-id", "chunk_003", "--session", "S_P2", "--lane-generation", "1", "--attempt-id", "2", "--input-pack-sha", p2c3_a2["input_pack_sha256"], "--output-sha", ov3_b["output_sha256"], "--status", "validated"])[0], 0)
        rc_m_same_seam, out_m_same_seam, _ = self.run_cli("integrity.py", ["merge-w3-direct", "--novel", "SYNTH_G08P2", "--batch", bid2])
        self.assertEqual(rc_m_same_seam, 0, out_m_same_seam)
        self.assertEqual(out_m_same_seam["feedback_items_added"], 1)
        q2_three = [json.loads(ln) for ln in qp2.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(q2_three), 3)

        rc_in2, out_in2, _ = self.run_cli("integrity.py", ["intake-raw0", "--novel", "SYNTH_G08P2", "--batch", bid2, "--raw0", str(bdir2 / "staging" / "W3_DIRECT_MERGED_RAW0.txt"), "--delivery-id", deliv2, "--origin", "w3_direct", "--session", "S_W4_FRESH2"])
        self.assertEqual(rc_in2, 0, out_in2)
        in2_sha = out_in2["raw0_sha"]
        _write_bytes(
            bdir2 / "QA_LEDGER.jsonl",
            cm.dump_jsonl_bytes(
                [
                    _make_ledger_record("R1", 1, "radar_done", input_sha=in2_sha),
                    _make_ledger_record("S1", 1, "semantic_reviewed", input_sha=in2_sha),
                    _make_ledger_record("R2", 2, "radar_done", input_sha=in2_sha),
                    _make_ledger_record("S2", 2, "semantic_reviewed", input_sha=in2_sha),
                    _make_ledger_record("R3", 3, "radar_done", input_sha=in2_sha),
                    _make_ledger_record("S3", 3, "semantic_reviewed", input_sha=in2_sha),
                    _make_ledger_record("SUM1", None, "summary", action="SUMMARY", action_status="summary_recorded"),
                ]
            ),
        )
        self.assertEqual(self.run_cli("batch.py", ["mark-reviewed", "--novel", "SYNTH_G08P2", "--batch", bid2, "--chapters", "1-3", "--input-sha", in2_sha])[0], 0)
        rc_a51_blk2, out_a51_blk2, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G08P2", "--batch", bid2])
        self.assertEqual(rc_a51_blk2, cm.EXIT_GATE_BLOCKED, out_a51_blk2)
        self.assertTrue(any("A51_W4_FEEDBACK_PENDING" in v and q2_three[2]["feedback_id"] in v for v in out_a51_blk2["details"]["violations"]), out_a51_blk2)

        # Removing the latest W3SEAM item while leaving older DONE W3SEAM items MUST STILL fail check-a51 (fingerprint mismatch)
        _write_bytes(qp2, cm.dump_jsonl_bytes(q2_three[:2]))
        rc_a51_stale_ack, out_a51_stale_ack, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G08P2", "--batch", bid2])
        self.assertEqual(rc_a51_stale_ack, cm.EXIT_GATE_BLOCKED, out_a51_stale_ack)
        self.assertTrue(any("A51_W4_SEAM_FEEDBACK_MISSING" in v for v in out_a51_stale_ack["details"]["violations"]), out_a51_stale_ack)

        q2_three[2]["status"] = "DONE"
        _write_bytes(qp2, cm.dump_jsonl_bytes(q2_three))
        self.assertEqual(self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G08P2", "--batch", bid2])[0], 0)

        # Nullifying w3_merged_chunks_fingerprint while w4_seam_check_required=true MUST fail check-a51 even with DONE items
        bs_p2 = cm.read_json_file(bdir2 / "BATCH_STATE.json")
        orig_fp2 = bs_p2["w3_merged_chunks_fingerprint"]
        bs_p2["w3_merged_chunks_fingerprint"] = None
        _write_json(bdir2 / "BATCH_STATE.json", bs_p2)
        rc_a51_nfp, out_a51_nfp, _ = self.run_cli("integrity.py", ["check-a51", "--novel", "SYNTH_G08P2", "--batch", bid2])
        self.assertEqual(rc_a51_nfp, cm.EXIT_GATE_BLOCKED, out_a51_nfp)
        self.assertTrue(any("A51_W4_SEAM_FEEDBACK_MISSING" in v for v in out_a51_nfp["details"]["violations"]), out_a51_nfp)
        bs_p2["w3_merged_chunks_fingerprint"] = orig_fp2
        _write_json(bdir2 / "BATCH_STATE.json", bs_p2)

        # 2. G12 RARE_CASE_INDEX.md & G08 BENCHMARK_PROTOCOL_G08.md contracts
        rci_text = (REPO_ROOT / "presets" / "RARE_CASE_INDEX.md").read_text(encoding="utf-8")
        for rc_tag in ("RC-01", "RC-02", "RC-03", "RC-04", "RC-05", "RC-06", "NEVER_COLD_SHELF"):
            self.assertIn(rc_tag, rci_text)
        for field in ("Trigger:", "Evidence Required:", "Handling Protocol:", "Negative Example:", "Active Consumer:"):
            self.assertGreaterEqual(rci_text.count(field), 6, field)
        for safety_tok in ("POSTED", "NEGATIVE_KEEP", "ceo_lock", "A51", "WORKFLOW_FEEDBACK_QUEUE"):
            self.assertIn(safety_tok, rci_text)
        for bad_tok in ("litrpg_system.yaml", "genres/*.yaml"):
            self.assertNotIn(bad_tok, rci_text)
        self.assertIsNone(
            re.search(r"\bnovels/(?!_template\b|<[A-Za-z0-9_]+>)[A-Za-z0-9_.-]+", rci_text),
            "RARE_CASE_INDEX.md must stay 100% novel-agnostic (no concrete novels/<id> path)",
        )
        self.assertIn("NEVER mutate locked `STYLE.yaml`", rci_text)
        self.assertIn("W3_W2_ARTIFACT_DRIFT", rci_text)

        bm_text = (REPO_ROOT / "workflow" / "BENCHMARK_PROTOCOL_G08.md").read_text(encoding="utf-8")
        self.assertIn("ADOPT_EXPERIMENTAL", bm_text)
        for unit in ("Batch", "Work Order", "Agent Session", "Model Generation", "Persistence Unit", "Canonical Acceptance"):
            self.assertIn(unit, bm_text)
        for tier in ("Tier 1", "Tier 2", "Tier 3"):
            self.assertIn(tier, bm_text)
        self.assertIn("`W4` `Reader_CURRENT.txt`", bm_text)
        for bad_thresh in ("65%", "12,000"):
            self.assertNotIn(bad_thresh, bm_text)


class TestBuild1WP0WP2Regressions(HelperTestBase):
    """Positive & negative regressions for BUILD 1 (WP0 + WP1 + WP2) hardening."""

    def test_wp0_doc_only_tier3_classifier_and_invariant_guard(self) -> None:
        from workflow.helpers import integrity as h_int

        self.assertTrue(h_int._is_pure_doc_tier3_patch([{"target_relpath": "workflow/WORK_ORDER_TEMPLATE.md"}]))
        self.assertTrue(h_int._is_pure_doc_tier3_patch([{"target_relpath": "AGENTS.md"}, {"target_relpath": "workflow/stages/W4_READER_QA.md"}]))
        for must_full in (
            [],
            [{"target_relpath": "workflow/helpers/batch.py"}],
            [{"target_relpath": "workflow/schemas/BATCH_STATE.schema.json"}],
            [{"target_relpath": "presets/genres/fantasy_xianxia.md"}],
            [{"target_relpath": "presets/RARE_CASE_INDEX.md"}],
            [{"target_relpath": "novels/_template/CANON_STYLE.md"}],
            [{"target_relpath": "workflow/BENCHMARK_PROTOCOL_G08.md"}],
            [{"target_relpath": "AGENTS.md"}, {"target_relpath": "workflow/helpers/radar.py"}],
        ):
            self.assertFalse(h_int._is_pure_doc_tier3_patch(must_full), must_full)

        # Doc-only staging wrapper MUST catch AGENTS.md > 24000 bytes!
        with tempfile.TemporaryDirectory(prefix="nwu_doc_inv_") as tmp_d:
            st_ws = Path(os.path.realpath(tmp_d))
            self._seed_workspace(st_ws, include_mini_test_helpers=True)
            shutil.copy2(REPO_ROOT / "workflow" / "tests" / "test_authority_schemas.py", st_ws / "workflow" / "tests" / "test_authority_schemas.py")
            shutil.copytree(REPO_ROOT / "workflow" / "tests" / "fixtures", st_ws / "workflow" / "tests" / "fixtures")
            (st_ws / "AGENTS.md").write_bytes(b"# AGENTS\n" + (b"x" * 24500))
            with self.assertRaises(cm.NWUError) as ctx_sz:
                h_int._run_staging_test_suite(st_ws, doc_only=True)
            self.assertEqual(ctx_sz.exception.code, "STAGING_TESTS_FAILED")
            self.assertIn("24000", ctx_sz.exception.details.get("stderr_tail", ""))

    def test_wp1_decimal_subchapter_egress_consent_and_compact_history(self) -> None:
        # 1. NEW-05 + Chinese numeral fix: decimal sub-chapter headings (incl. space before dot) never truncate to integer 98
        profile = cm.read_json_file(REPO_ROOT / "novels" / "_template" / "NOVEL_PROFILE.json")
        self.assertEqual(cm.chinese_numeral_to_int("一百十"), 110)
        self.assertEqual(cm.chinese_numeral_to_int("一百十五"), 115)
        vi_txt = (
            "Chương 98: Chính văn\n\nNội dung chín mươi tám.\n\n"
            "Chương 98.5: Ngoại truyện\n\nNội dung phụ lục.\n\n"
            "Chương 98 .5: Phụ lục 2\n\nNội dung hai.\n\n"
            "*** Chương 99. Tiêu đề có dấu chấm\n\nNội dung chín chín.\n"
        )
        slices = cm.parse_chapters_from_bytes(vi_txt.encode("utf-8"), profile, mode="reader")
        self.assertEqual([s.chapter_num for s in slices], [98, 99])
        self.assertIn("Chương 98.5: Ngoại truyện", slices[0].body_text)
        self.assertIn("Chương 98 .5: Phụ lục 2", slices[0].body_text)
        sub_hits = cm.detect_decimal_subchapter_headings(vi_txt + "\n第101.5章 番外\n")
        self.assertEqual([(h["major_num"], h["sub_part"]) for h in sub_hits], [(98, "5"), (98, "5"), (101, "5")])

        # 2. P13 + R05-04: check-egress-consent missing, scope mismatch, non-empty dir blocked, --clean-stage works
        ndir = self.create_novel("SYNTH_EG")
        src_f = ndir / "SOURCE" / "ORIGINAL" / "ch1.txt"
        src_f.parent.mkdir(parents=True, exist_ok=True)
        _write_bytes(src_f, "第1章 开端\n正文内容。\n".encode("utf-8"))
        rc_miss, out_miss, _ = self.run_cli("integrity.py", ["check-egress-consent", "--novel", "SYNTH_EG", "--service", "nlm", "--files", str(src_f)])
        self.assertEqual(rc_miss, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_miss["code"], "EGRESS_CONSENT_REQUIRED")

        consent_p = ndir / "staging" / "egress_consent.json"
        _write_json(consent_p, {
            "schema_version": 1, "novel_id": "SYNTH_EG", "approved": True, "service": "nlm",
            "approved_at": "2026-12-09T00:00:00Z", "purpose": "lore check",
            "allowed_files": [{"relpath": "SOURCE/ORIGINAL/ch1.txt", "sha256": "0" * 64}],
        })
        rc_bad, out_bad, _ = self.run_cli("integrity.py", ["check-egress-consent", "--novel", "SYNTH_EG", "--service", "nlm", "--files", str(src_f)])
        self.assertEqual(rc_bad, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_bad["code"], "EGRESS_SCOPE_MISMATCH")

        _write_json(consent_p, {
            "schema_version": 1, "novel_id": "SYNTH_EG", "approved": True, "service": "nlm",
            "approved_at": "2026-12-09T00:00:00Z", "purpose": "lore check",
            "allowed_files": [{"relpath": "SOURCE/ORIGINAL/ch1.txt", "sha256": cm.sha256_file(src_f)}],
        })
        # Staging root itself rejected
        rc_root, out_root, _ = self.run_cli("integrity.py", ["check-egress-consent", "--novel", "SYNTH_EG", "--service", "nlm", "--files", str(src_f), "--stage-chunks-dir", str(ndir / "staging")])
        self.assertEqual(rc_root, cm.EXIT_USAGE)
        self.assertEqual(out_root["code"], "EGRESS_STAGE_DIR_INVALID")

        # Non-empty leftover file blocked without --clean-stage
        sdir = ndir / "staging" / "nlm_out"
        sdir.mkdir(parents=True, exist_ok=True)
        leftover = sdir / "unapproved_secret.txt"
        leftover.write_text("stale leak\n", encoding="utf-8")
        rc_ne, out_ne, _ = self.run_cli("integrity.py", ["check-egress-consent", "--novel", "SYNTH_EG", "--service", "nlm", "--files", str(src_f), "--stage-chunks-dir", str(sdir)])
        self.assertEqual(rc_ne, cm.EXIT_CONFLICT)
        self.assertEqual(out_ne["code"], "EGRESS_STAGE_DIR_NOT_EMPTY")

        # Reserved binding & binding-inside-stage-dir blocked BEFORE mutating stage dir!
        rc_res, out_res, _ = self.run_cli(
            "integrity.py",
            ["check-egress-consent", "--novel", "SYNTH_EG", "--service", "nlm", "--files", str(src_f), "--write-binding", str(ndir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl")],
        )
        self.assertEqual(rc_res, cm.EXIT_CONFLICT)
        self.assertEqual(out_res["code"], "EGRESS_BINDING_OVERWRITES_PROTECTED")
        rc_ins, out_ins, _ = self.run_cli(
            "integrity.py",
            ["check-egress-consent", "--novel", "SYNTH_EG", "--service", "nlm", "--files", str(src_f), "--stage-chunks-dir", str(sdir), "--clean-stage", "--write-binding", str(sdir / "ch1.txt")],
        )
        self.assertEqual(rc_ins, cm.EXIT_CONFLICT)
        self.assertEqual(out_ins["code"], "EGRESS_BINDING_INSIDE_STAGE_DIR")
        self.assertTrue(leftover.is_file())

        # Explicit --clean-stage removes leftover and writes verified chunk + binding
        bind_p = ndir / "staging" / "nlm_bind.json"
        rc_ok, out_ok, err_ok = self.run_cli(
            "integrity.py",
            ["check-egress-consent", "--novel", "SYNTH_EG", "--service", "nlm", "--files", str(src_f), "--stage-chunks-dir", str(sdir), "--clean-stage", "--write-binding", str(bind_p)],
        )
        self.assertEqual(rc_ok, 0, (out_ok, err_ok))
        self.assertFalse(leftover.exists())
        self.assertTrue((sdir / "ch1.txt").is_file())
        self.assertTrue(bind_p.is_file())
        self.assertEqual(len(out_ok["staged_manifest"]), 1)

        # 3. NEW-08 + --prune-w3-chunks: manifest-pinned outputs/packs only (keeps sources/* & notes.md),
        #    fb_pending keyed by (target_stage, feedback_id) protects W4 PENDING ref even when W6 DONE shares ID!
        ndir_c, bdir_c, bid_c, raw0_sha_c = self.setup_w2_and_raw0("SYNTH_CMP", session="SES_1")
        self.assertEqual(self.run_cli("batch.py", ["close", "--novel", "SYNTH_CMP", "--batch", bid_c, "--session", "SES_1", "--force-abandon"])[0], 0)
        bs_c = cm.read_json_file(bdir_c / "BATCH_STATE.json")
        bs_c["stage"] = "CLOSED"
        bs_c["current_gate"] = "CLOSED"
        bs_c["w3_lane"] = "agent_direct"
        bs_c["w3_merged_raw0_sha"] = raw0_sha_c
        _write_json(bdir_c / "BATCH_STATE.json", bs_c)
        w3d = bdir_c / "staging" / "w3_chunks"
        (w3d / "sources").mkdir(parents=True, exist_ok=True)
        c_txt = w3d / "chunk_001_1.txt"
        c_md = w3d / "pack_chunk_001.md"
        c_src = w3d / "sources" / "chunk_001_g1.src.txt"
        c_note = w3d / "notes.md"
        c_man = w3d / "W3_MANIFEST.json"
        c_rcpt = w3d / "chunk_001_validation_receipt.json"
        c_nt = w3d / "newterms_chunk_001_1.tsv"
        c_ev = w3d / "chunk_002_evidence.txt"
        for fp, content in [(c_txt, "chunk text"), (c_md, "pack"), (c_src, "source slice"), (c_note, "manual note"), (c_rcpt, "{}"), (c_nt, "a\tb\tc\n"), (c_ev, "keep me")]:
            fp.write_text(content, encoding="utf-8")
        _write_json(c_man, {
            "schema_version": 1,
            "chunks": [
                {
                    "chunk_id": "chunk_001", "status": "validated",
                    "output_relpath": "staging/w3_chunks/chunk_001_1.txt", "output_sha256": cm.sha256_file(c_txt),
                    "input_pack_relpath": "staging/w3_chunks/pack_chunk_001.md", "input_pack_sha256": cm.sha256_file(c_md),
                },
                {"chunk_id": "chunk_002", "status": "validated", "output_relpath": "staging/w3_chunks/chunk_002_evidence.txt", "output_sha256": cm.sha256_file(c_ev)},
            ],
        })
        # Same feedback_id across W4 PENDING (with evidence_ref -> staging/patch.json) + W6 DONE MUST protect patch.json!
        patch_ev = bdir_c / "staging" / "patch.json"
        patch_ev.write_text('{"ops": []}\n', encoding="utf-8")
        q_c = bdir_c / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
        _write_bytes(q_c, ("\n".join([
            json.dumps({"feedback_id": "FB1", "target_stage": "W4", "status": "PENDING", "evidence_ref": "staging/patch.json"}),
            json.dumps({"feedback_id": "FB1", "target_stage": "W6", "status": "DONE"}),
        ]) + "\n").encode("utf-8"))
        rc_p1, out_p1, _ = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_CMP", "--prune-closed-staging", "--prune-w3-chunks", "--apply"])
        self.assertEqual(rc_p1, 0)
        self.assertIn(bid_c, out_p1["staging_skipped_pending_feedback"])
        self.assertTrue(patch_ev.is_file())
        self.assertTrue(c_txt.is_file())
        # Resolve FB1 to DEFERRED referencing chunk_002_evidence.txt -> prunes chunk_001_1.txt & pack_chunk_001.md ONLY;
        # strictly preserves sources/*, notes.md, manifest, receipt, newterms, and evidence!
        _write_bytes(q_c, (json.dumps({"feedback_id": "FB1", "target_stage": "W4", "status": "DEFERRED", "evidence_ref": "staging/w3_chunks/chunk_002_evidence.txt"}) + "\n").encode("utf-8"))
        rc_p2, out_p2, err_p2 = self.run_cli("guarded_patch.py", ["compact-history", "--novel", "SYNTH_CMP", "--prune-closed-staging", "--prune-w3-chunks", "--apply"])
        self.assertEqual(rc_p2, 0, (out_p2, err_p2))
        self.assertFalse(c_txt.exists())
        self.assertFalse(c_md.exists())
        self.assertTrue(c_src.is_file() and c_note.is_file() and c_man.is_file() and c_rcpt.is_file() and c_nt.is_file() and c_ev.is_file())

    def test_wp2_mark_posted_blocks_unverified_and_staging_allows_closed_semantic_verified(self) -> None:
        # 1. W1 / unverified W4 blocked
        ndir, bdir, bid, _ = self.setup_w2_and_raw0("SYNTH_MP_GATE")
        rdr = bdir / "Reader_CURRENT.txt"
        rc_u, out_u, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_MP_GATE", "--batch", bid, "--range", "1-1", "--reader", str(rdr)])
        self.assertEqual(rc_u, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_u["code"], "BATCH_NOT_VERIFIED_FOR_POSTING")

        # 2. Verified CLOSED batch (release_ready=False, semantic_verified=True — mirroring legacy closed batches!)
        bs = cm.read_json_file(bdir / "BATCH_STATE.json")
        bs["stage"] = "CLOSED"
        bs["current_gate"] = "CLOSED"
        bs["lifecycle_flags"]["semantic_verified"] = True
        bs["lifecycle_flags"]["release_ready"] = False
        bs["reader_current_sha"] = cm.sha256_file(rdr)
        _write_json(bdir / "BATCH_STATE.json", bs)

        # Stray file in staging/ MUST still be rejected!
        stray = bdir / "staging" / "stray_reader.txt"
        _write_bytes(stray, rdr.read_bytes())
        rc_st, out_st, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_MP_GATE", "--batch", bid, "--range", "1-1", "--reader", str(stray)])
        self.assertEqual(rc_st, cm.EXIT_CONFLICT)
        self.assertEqual(out_st["code"], "UNTRUSTED_POST_READER")

        # Canonical Reader_CURRENT.txt on CLOSED semantic_verified batch succeeds!
        rc_ok, out_ok, err_ok = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_MP_GATE", "--batch", bid, "--range", "1-1", "--reader", str(rdr)])
        self.assertEqual(rc_ok, 0, (out_ok, err_ok))

        # Forged draft.txt + fake receipt (missing reader_current_sha OR altered chapter bytes) MUST be rejected!
        exp_bad = bdir / "exports" / "EXP_FORGED"
        exp_bad.mkdir(parents=True, exist_ok=True)
        forged_draft = exp_bad / "draft.txt"
        forged_sha = _write_bytes(forged_draft, rdr.read_bytes().replace(b"Ch", b"X_Ch", 1))
        _write_json(exp_bad / "SYNTH_MP_GATE_export_receipt.json", {
            "novel_id": "SYNTH_MP_GATE", "batch_id": bid, "edition_id": bs["edition_id"],
            "reader_current_sha": bs["reader_current_sha"], "hako_member": "draft.txt", "hako_sha256": forged_sha,
        })
        rc_fg, out_fg, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_MP_GATE", "--batch", bid, "--range", "1-1", "--reader", str(forged_draft)])
        self.assertEqual(rc_fg, cm.EXIT_CONFLICT)
        self.assertEqual(out_fg["code"], "UNTRUSTED_POST_READER")

        # Receipt-verified file inside exports/ matching exact (member, sha) & canonical chapter bytes succeeds!
        exp_sub = bdir / "exports" / "EXP_CLOSED_01"
        exp_sub.mkdir(parents=True, exist_ok=True)
        exp_full = exp_sub / "FULL_Reader.txt"
        exp_sha = _write_bytes(exp_full, rdr.read_bytes())
        _write_json(exp_sub / "SYNTH_MP_GATE_export_receipt.json", {
            "novel_id": "SYNTH_MP_GATE", "batch_id": bid, "edition_id": bs["edition_id"],
            "reader_current_sha": bs["reader_current_sha"], "full_reader_member": "FULL_Reader.txt", "full_reader_sha256": exp_sha,
        })
        rc_ex, out_ex, err_ex = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_MP_GATE", "--batch", bid, "--range", "2-2", "--reader", str(exp_full)])
        self.assertEqual(rc_ex, 0, (out_ex, err_ex))

        # ABANDONED batch blocked even if semantic_verified was True!
        bs["current_gate"] = "ABANDONED"
        _write_json(bdir / "BATCH_STATE.json", bs)
        rc_ab, out_ab, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_MP_GATE", "--batch", bid, "--range", "3-3", "--reader", str(rdr)])
        self.assertEqual(rc_ab, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_ab["code"], "BATCH_NOT_VERIFIED_FOR_POSTING")

    def test_q3_real_subprocess_cli_smoke_all_5_helpers(self) -> None:
        """Preserve real cold-subprocess CLI verification across all 5 helpers alongside fast in-process mode."""
        smoke_cases = [
            ("batch.py", ["parse-range", "--expr", "1-10"], 0),
            ("batch.py", ["preset-list"], 0),
            ("integrity.py", ["sha256", "--file", str(self.ws / "WORKSPACE.json")], 0),
            ("guarded_patch.py", ["rollback", "--novel", "NO_SUCH", "--delta-id", "D1"], cm.EXIT_IO),
            ("export.py", ["freeze-exports", "--novel", "NO_SUCH", "--batch", "B1"], cm.EXIT_IO),
            ("radar.py", ["sweep-posted", "--novel", "NO_SUCH", "--pattern-file", str(self.ws / "WORKSPACE.json")], cm.EXIT_IO),
        ]
        expect_inp_backend = (
            "subprocess"
            if ("NWU_ASSERT_MODULE_ROOT" in os.environ or os.environ.get("NWU_FORCE_SUBPROCESS_TESTS") == "1")
            else "inprocess"
        )
        for hname, hargs, exp_rc in smoke_cases:
            r_sub = self.run_cli(hname, hargs, force_subprocess=True)
            self.assertEqual(self._last_run_cli_backend, "subprocess")
            r_inp = self.run_cli(hname, hargs, force_subprocess=False)
            self.assertEqual(self._last_run_cli_backend, expect_inp_backend)
            self.assertEqual(r_sub[0], exp_rc, (hname, r_sub))
            self.assertEqual(r_inp[0], exp_rc, (hname, r_inp))
            self.assertEqual(r_sub[1], r_inp[1], (hname, r_sub[1], r_inp[1]))

    def test_bidirectional_parity_json_xml_adoption_term_norm_epub3_gate_and_chapter_range(self) -> None:
        """Verify UNTW->NWU bidirectional parity: JSON/XML adoption sniff + XXE block, minimal adopted term norm, EPUB3 gate & Chapter Range pronoun extraction."""
        from workflow.helpers import export as nwu_export

        # 1. Chapter Range pronoun matrix preserved cleanly and filtered by chapter_bounds
        canon_tpl = (self.ws / "novels" / "_template" / "CANON_STYLE.md").read_text(encoding="utf-8")
        extracted = cm.extract_pronoun_matrix_from_canon(canon_tpl)
        self.assertIn("Chapter Range", extracted)
        self.assertIn("`C1+`", extracted)
        multi_canon = canon_tpl.replace(
            "| *(Narrator)* | *(Reader)* | `C1+` | — | — | Giọng kể nền & ngôi kể (tùy chỉnh theo truyện; ghi rõ mốc chương như `C1–C120` -> `C121+` khi quan hệ đổi) |",
            "| *(Narrator)* | *(Reader)* | `C1+` | — | — | Giọng kể nền & ngôi kể (tùy chỉnh theo truyện; ghi rõ mốc chương như `C1–C120` -> `C121+` khi quan hệ đổi) |\n| A | B | `C1-C50` | ta | ngươi | early |\n| A | B | `C51-C100` | huynh | đệ | mid |",
        )
        ex_mid = cm.extract_pronoun_matrix_from_canon(multi_canon, chapter_bounds=(60, 80))
        self.assertIn("C51-C100", ex_mid)
        self.assertNotIn("C1-C50", ex_mid)
        self.assertIn("`C1+`", ex_mid)

        # Tier-1 P2-2: _normalize_adopted_term rejects null target and string source_variants
        from workflow.helpers import guarded_patch as nwu_gp
        with self.assertRaises(cm.NWUError):
            nwu_gp._normalize_adopted_term({"source": "青云宗", "target": None}, 0)
        with self.assertRaises(cm.NWUError):
            nwu_gp._normalize_adopted_term({"source": "青云宗", "target": "Thanh Vân Tông", "source_variants": "青云"}, 0)

        # 2. Arbitrary JSON & XML glossary/continuity adoption scan + XXE rejection
        drop_dir = self.ws / "staging_ad_parity"
        drop_dir.mkdir(parents=True, exist_ok=True)
        (drop_dir / "legacy_terms.xml").write_text(
            '<?xml version="1.0" encoding="utf-8"?><termbase><entry><source>青云宗</source><target>Thanh Vân Tông</target></entry></termbase>',
            encoding="utf-8",
        )
        (drop_dir / "continuity_export.json").write_text(
            json.dumps({"characters": [{"name": "Lâm Phong"}], "relationships": [{"speaker": "A", "addressee": "B", "chapter_range": "C1-C120", "pronoun": "ta/ngươi"}]}),
            encoding="utf-8",
        )
        (drop_dir / "bad_xxe.xml").write_text(
            '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><r>&e;</r>',
            encoding="utf-8",
        )
        rc_s, out_s, err_s = self.run_cli("batch.py", ["scan-adoption-inputs", "--paths", str(drop_dir)])
        self.assertEqual(rc_s, 0, (out_s, err_s))
        by_name = {rec["name"]: rec for rec in out_s["files"]}
        self.assertEqual(by_name["legacy_terms.xml"]["recommended_bucket"], "ADOPT")
        self.assertEqual(by_name["legacy_terms.xml"]["artifact_type"], "glossary")
        self.assertIn("MASTER_GLOSSARY.json", by_name["legacy_terms.xml"]["mapping_targets"])
        self.assertEqual(by_name["continuity_export.json"]["recommended_bucket"], "ADOPT")
        self.assertEqual(by_name["continuity_export.json"]["artifact_type"], "continuity_json")
        self.assertIn("CANON_STYLE.md", by_name["continuity_export.json"]["mapping_targets"])
        self.assertIn("DOMAIN_ERRORS_AND_LORE.md", by_name["continuity_export.json"]["mapping_targets"])
        self.assertEqual(by_name["bad_xxe.xml"]["recommended_bucket"], "CONFLICT_REVIEW")
        self.assertEqual(by_name["bad_xxe.xml"]["artifact_type"], "xml_unsafe_dtd")
        self.assertIn("XML_DOCTYPE_OR_ENTITY_REJECTED", by_name["bad_xxe.xml"]["warnings"])

        # 3. Minimal adopted legacy term auto-normalizes cleanly under --stage-context new-adoption (distinct ADOPT_0001/0002 & preserved ID on update)
        rc_i, out_i, err_i = self.run_cli("batch.py", ["init-novel", "--novel", "SYNTH_ADNORM", "--title", "Adopt Norm"])
        self.assertEqual(rc_i, 0, (out_i, err_i))
        nd = self.ws / "novels" / "SYNTH_ADNORM"
        prof = cm.read_json_file(nd / "NOVEL_PROFILE.json")
        deltas_p = nd / "staging" / "ad_norm_deltas.jsonl"
        deltas_p.parent.mkdir(parents=True, exist_ok=True)
        delta_lines = [
            json.dumps({"target": "MASTER_GLOSSARY.json", "op": "upsert", "term": {"source": "青云宗", "target": "Thanh Vân Tông", "category": "organization"}}, ensure_ascii=False),
            json.dumps({"target": "MASTER_GLOSSARY.json", "op": "upsert", "term": {"source": "玄天剑", "target": "Huyền Thiên Kiếm", "category": "item"}}, ensure_ascii=False),
        ]
        _write_bytes(deltas_p, ("\n".join(delta_lines) + "\n").encode("utf-8"))
        rcpt_p = nd / "staging" / "ad_norm_manifest.json"
        _write_json(rcpt_p, {
            "ceo_approved": True,
            "novel_id": "SYNTH_ADNORM",
            "primary_edition_id": prof["primary_edition_id"],
            "initial_authority_version": 1,
            "input_manifest_sha256": out_s["input_manifest_sha256"],
            "deltas_sha256": cm.sha256_file(deltas_p),
        })
        rc_c, out_c, err_c = self.run_cli(
            "guarded_patch.py",
            ["commit-deltas", "--novel", "SYNTH_ADNORM", "--stage-context", "new-adoption", "--adoption-receipt", str(rcpt_p), "--deltas", str(deltas_p)],
        )
        self.assertEqual(rc_c, 0, (out_c, err_c))
        mg_after = cm.read_json_file(nd / "MASTER_GLOSSARY.json")
        self.assertEqual(len(mg_after["terms"]), 2)
        cids = {t["canonical_id"] for t in mg_after["terms"]}
        self.assertEqual(len(cids), 2)
        self.assertEqual(mg_after["terms"][0]["category"], "entity.organization")
        self.assertEqual(mg_after["terms"][0]["provenance"], "adopted_legacy")

        # 4. EPUB 3 Export Gate validates clean EPUB & rejects corrupted mimetype and duplicate spine hrefs
        good_epub = nwu_export._build_epub_bytes("Test Title", "SYNTH_EP", [(1, "Chương 1: Khởi đầu\n\nNội dung chương một.\n".encode("utf-8"))])
        nwu_export.verify_epub3_export_gate(good_epub, expected_chapter_count=1, expected_lang="vi")
        bad_buf = io.BytesIO()
        with zipfile.ZipFile(bad_buf, "w") as zf_bad:
            zf_bad.writestr("mimetype", b"application/epub+zip", compress_type=zipfile.ZIP_DEFLATED)
        with self.assertRaises(cm.NWUError) as ctx_ep:
            nwu_export.verify_epub3_export_gate(bad_buf.getvalue(), expected_chapter_count=1, expected_lang="vi")
        self.assertEqual(ctx_ep.exception.code, "EPUB3_MIMETYPE_INVALID")
        # Tier-2 P2-10: Duplicate spine href in content.opf must be rejected
        dup_buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(good_epub), "r") as zin, zipfile.ZipFile(dup_buf, "w") as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename.endswith("content.opf"):
                    txt = data.decode("utf-8").replace("</spine>", '<itemref idref="ch_0001"/></spine>', 1)
                    data = txt.encode("utf-8")
                zout.writestr(item, data, compress_type=item.compress_type)
        with self.assertRaises(cm.NWUError) as ctx_dup_sp:
            nwu_export.verify_epub3_export_gate(dup_buf.getvalue(), expected_chapter_count=2, expected_lang="vi")
        self.assertEqual(ctx_dup_sp.exception.code, "EPUB3_SPINE_DUPLICATE")


class TestAdaptiveHarnessWave1A(HelperTestBase):
    def test_bulk_replace_sync_manual_edit_override_and_scoped_publish_only(self) -> None:
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0("SYNTH_AH1")
        reader = bdir / "Reader_CURRENT.txt"
        orig_bytes = reader.read_bytes()

        # 1. bulk-replace dry-run (--check-only) does 0 writes; apply replaces deterministically + rolls back cleanly!
        rc_chk, out_chk, err_chk = self.run_cli(
            "guarded_patch.py",
            ["bulk-replace", "--novel", "SYNTH_AH1", "--batch", bid, "--find", "Lâm Phong", "--replace", "Lâm Hạo", "--check-only"],
        )
        self.assertEqual(rc_chk, 0, (out_chk, err_chk))
        self.assertTrue(out_chk["check_only"])
        self.assertGreaterEqual(out_chk["matched_lines"], 1)
        self.assertEqual(reader.read_bytes(), orig_bytes)

        rc_ap, out_ap, err_ap = self.run_cli(
            "guarded_patch.py",
            ["bulk-replace", "--novel", "SYNTH_AH1", "--batch", bid, "--find", "Lâm Phong", "--replace", "Lâm Hạo", "--chapters", "1-2", "--reason", "Owner renamed MC"],
        )
        self.assertEqual(rc_ap, 0, (out_ap, err_ap))
        self.assertIn("Lâm Hạo", reader.read_text(encoding="utf-8"))
        delta_id = out_ap["delta_id"]

        rc_rb, out_rb, err_rb = self.run_cli(
            "guarded_patch.py",
            ["rollback", "--novel", "SYNTH_AH1", "--batch", bid, "--delta-id", delta_id],
        )
        self.assertEqual(rc_rb, 0, (out_rb, err_rb))
        self.assertEqual(reader.read_bytes(), orig_bytes)

        # 2. Mark Ch 1 POSTED, edit Ch 1 manually -> sync-manual-edit blocks without override, succeeds WITH --ceo-override --reason!
        self._make_w4_a51_ready("SYNTH_AH1", bid, [1, 2, 3], raw0_sha, cm.sha256_file(reader))
        rc_mp, out_mp, err_mp = self.run_cli(
            "batch.py",
            ["mark-posted", "--novel", "SYNTH_AH1", "--batch", bid, "--range", "1-1", "--reader", str(reader)],
        )
        self.assertEqual(rc_mp, 0, (out_mp, err_mp))

        # Manual edit on POSTED Ch 1
        edited_txt = reader.read_text(encoding="utf-8").replace("100 đệ tử", "108 đệ tử")
        _write_bytes(reader, edited_txt.encode("utf-8"))
        rc_s_blk, out_s_blk, _ = self.run_cli("guarded_patch.py", ["sync-manual-edit", "--novel", "SYNTH_AH1", "--batch", bid])
        self.assertEqual(rc_s_blk, cm.EXIT_CONFLICT)
        self.assertEqual(out_s_blk["code"], "POSTED_CHAPTER_MODIFIED")

        rc_s_ok, out_s_ok, err_s_ok = self.run_cli(
            "guarded_patch.py",
            ["sync-manual-edit", "--novel", "SYNTH_AH1", "--batch", bid, "--ceo-override", "--chapters", "1", "--reason", "Owner manual fix on Ch 1"],
        )
        self.assertEqual(rc_s_ok, 0, (out_s_ok, err_s_ok))
        self.assertEqual(out_s_ok["overridden_posted_chapters"], [1])
        self.assertTrue(out_s_ok["posted_backup_relpath"])
        self.assertTrue((ndir / out_s_ok["posted_backup_relpath"]).is_file())

        # 3. Scoped --publish-only --chapters 2 succeeds even while Ch 1 is in 'patched' (unverified) state, without blocking!
        exp_sc = bdir / "exports" / "scoped_ch2"
        rc_sc, out_sc, err_sc = self.run_cli(
            "export.py",
            ["w5-export", "--novel", "SYNTH_AH1", "--batch", bid, "--chapters", "2", "--publish-only", "--out-dir", str(exp_sc)],
        )
        self.assertEqual(rc_sc, 0, (out_sc, err_sc))
        self.assertEqual(out_sc["export_scope"], "SCOPED_PUBLISH_ONLY")
        self.assertTrue(any(w["chapter"] == 1 for w in out_sc["unrelated_batch_warnings"]), out_sc)

    def test_init_novel_pin_primary_source_and_reduce_staging_egress_trust_chain(self) -> None:
        raw_src = self.ws / "staging_pin_src.txt"
        raw_sha = _write_bytes(raw_src, "第1章 开始\n\n这是原文内容。\n".encode("utf-8"))
        rc_in, out_in, err_in = self.run_cli(
            "batch.py",
            ["init-novel", "--novel", "SYNTH_PIN", "--pin-primary-source", "--primary-source-file", str(raw_src)],
        )
        self.assertEqual(rc_in, 0, (out_in, err_in))
        prof = cm.read_json_file(self.ws / "novels" / "SYNTH_PIN" / "NOVEL_PROFILE.json")
        self.assertEqual(prof["source_authority_state"], "PINNED_PRIMARY")
        self.assertEqual(prof["editions"][0]["source_sha256"], raw_sha)
        self.assertIn("init_novel_pin:", prof["editions"][0]["pinned_provenance"])

        # reduce-staging egress trust-chain: fail without consent/binding, PASS with USER_PREFERENCES consent + binding + verified connector receipt
        ndir, bdir, bid, _ = self.setup_w2_and_raw0("SYNTH_EG")
        tr_file = bdir / "staging" / "w2_worker_eg.jsonl"
        _write_bytes(
            tr_file,
            (
                json.dumps(
                    {
                        "record_type": "task_result",
                        "work_order_id": "WO_EG_1",
                        "role": "w2-term-miner",
                        "status": "DONE",
                        "covered_scope": [1],
                        "selected_tools": [
                            {
                                "tool_id": "notebooklm",
                                "capability": "research",
                                "scope": "nb_eg",
                                "expected_evidence": "nb_eg:src1",
                                "consent_ref": "CONSENT_EG_01",
                                "requires_egress": True,
                            }
                        ],
                        "tool_receipts": [
                            {
                                "tool_id": "notebooklm",
                                "status": "EXECUTED",
                                "locator": "nb_eg:src1",
                                "command_preview": "nlm query nb_eg",
                                "exit_code": 0,
                                "output_sha256": "a" * 64,
                                "primary_verified": True,
                            }
                        ],
                    }
                )
                + "\n"
            ).encode("utf-8"),
        )
        rc_fail, out_fail, _ = self.run_cli(
            "batch.py",
            ["reduce-staging", "--novel", "SYNTH_EG", "--batch", bid, "--stage", "w2", "--inputs", str(tr_file), "--check-only"],
        )
        self.assertEqual(rc_fail, cm.EXIT_CONFLICT, out_fail)
        self.assertEqual(out_fail["code"], "INVALID_TOOL_OBLIGATIONS")

        # Grant consent in USER_PREFERENCES + authoritative binding -> PASS!
        self.assertEqual(self.run_cli("batch.py", ["prefs-set", "--tool-decision", "notebooklm=project_only:SYNTH_EG"])[0], 0)
        bind_p = bdir / "staging" / "egress_bindings.json"
        _write_json(
            bind_p,
            {
                "novel_id": "SYNTH_EG",
                "batch_id": bid,
                "bindings": [
                    {
                        "tool_id": "notebooklm",
                        "consent_ref": "CONSENT_EG_01",
                        "verified_connector_receipts": {"nb_eg:src1": "a" * 64},
                    }
                ],
            },
        )
        rc_ok, out_ok, err_ok = self.run_cli(
            "batch.py",
            ["reduce-staging", "--novel", "SYNTH_EG", "--batch", bid, "--stage", "w2", "--inputs", str(tr_file), "--check-only"],
        )
        self.assertEqual(rc_ok, 0, (out_ok, err_ok))
        self.assertEqual(out_ok["tool_obligations_checked"], 1)

    def test_in_place_upgrade_zip_zero_novel_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="nwu_upg_") as upg_tmp:
            upg_ws = Path(os.path.realpath(upg_tmp)) / "ws"
            upg_ws.mkdir(parents=True, exist_ok=True)
            self._seed_workspace(upg_ws, include_mini_test_helpers=True)
            # Plant a real user novel file that MUST stay byte-identical
            user_novel = upg_ws / "novels" / "MY_LIVE_NOVEL"
            user_novel.mkdir(parents=True)
            _write_json(user_novel / "ACTIVE_BATCHES.json", {"schema_version": 1, "novel_id": "MY_LIVE_NOVEL", "active_batches": [], "updated_at": cm.utc_now_iso()})
            user_txt = user_novel / "Reader_PRECIOUS.txt"
            precious_sha = _write_bytes(user_txt, "Chương 1: Báu vật không bao giờ được đụng.\n".encode("utf-8"))

            # Build an incoming Release ZIP with a wrapped top-level folder and an updated AGENTS.md
            zip_out = Path(os.path.realpath(upg_tmp)) / "NWU_v1.7.0.zip"
            tracked_map = cm.collect_tracked_core_files(upg_ws)
            new_agents_bytes = (upg_ws / "AGENTS.md").read_bytes() + b"\n<!-- upgraded_v170 -->\n"
            tracked_map["AGENTS.md"] = {"sha256": _sha256(new_agents_bytes), "bytes": len(new_agents_bytes)}
            new_manifest_sha = cm.compute_core_manifest_sha(tracked_map)
            sv_new = {
                "schema_version": 1,
                "release_version": "1.7.0-test",
                "rules_version": 99,
                "core_manifest_sha256": new_manifest_sha,
                "tracked_files": tracked_map,
            }
            with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for rel in sorted(tracked_map):
                    data = new_agents_bytes if rel == "AGENTS.md" else (upg_ws / rel).read_bytes()
                    zf.writestr(f"Novel_Workflow_Unified-1.7.0/{rel}", data)
                zf.writestr(
                    "Novel_Workflow_Unified-1.7.0/shared/system_patches/SYSTEM_VERSIONS.json",
                    cm.dump_json_bytes(sv_new),
                )

            rc_dry, out_dry, err_dry = self.run_cli("integrity.py", ["upgrade-zip", "--zip", str(zip_out), "--check-only"], workspace=upg_ws)
            self.assertEqual(rc_dry, 0, (out_dry, err_dry))
            self.assertEqual(out_dry["updated_count"], 1)
            self.assertEqual(out_dry["novels_copied"], 0)

            rc_u, out_u, err_u = self.run_cli("integrity.py", ["upgrade-zip", "--zip", str(zip_out)], workspace=upg_ws)
            self.assertEqual(rc_u, 0, (out_u, err_u))
            self.assertEqual(out_u["status"], "UPGRADED_VERIFIED")
            self.assertEqual(out_u["novels_copied"], 0)
            self.assertTrue(out_u["user_data_untouched"])
            self.assertEqual(cm.sha256_file(user_txt), precious_sha)
            self.assertIn(b"upgraded_v170", (upg_ws / "AGENTS.md").read_bytes())


if __name__ == "__main__":
    unittest.main()
