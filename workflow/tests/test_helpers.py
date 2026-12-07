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
import copy
import errno
import hashlib
import io
import json
import os
import queue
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

    def _seed_workspace(self, ws: Path, include_mini_test_helpers: bool = False) -> None:
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
        for fname in (
            "AGENTS.md",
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
    ) -> tuple[int, dict[str, Any] | None, str]:
        ws = workspace or self.ws
        script = ws / "workflow" / "helpers" / helper_name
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

        # Wrong range receipt fails (exit 3); valid scoped receipt passes (exit 0)
        bad_rcpt = ndir_u / "history" / "bridge_bad.json"
        _write_json(bad_rcpt, {"ceo_approved": True, "novel_id": "SYNTH_UNRES", "edition_id": "ed_main", "chapter_range": "1-5"})
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_UNRES", "--range", "1-10", "--session", "S1", "--bridge-receipt", str(bad_rcpt)])
        self.assertEqual(rc, 3)

        ok_rcpt = ndir_u / "history" / "bridge_ok.json"
        _write_json(ok_rcpt, {"ceo_approved": True, "novel_id": "SYNTH_UNRES", "edition_id": "ed_main", "chapter_range": "1-10"})
        rc, out, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_UNRES", "--range", "1-10", "--session", "S1", "--bridge-receipt", str(ok_rcpt)])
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

        # Same range on different edition (ed_b WITNESS with bridge receipt) succeeds cleanly
        rcpt_b = ndir_m / "history" / "bridge_b.json"
        _write_json(rcpt_b, {"ceo_approved": True, "novel_id": "SYNTH_MULTI", "edition_id": "ed_b", "chapter_range": "201-400"})
        rc, o3, _ = self.run_cli(
            "batch.py",
            ["start", "--novel", "SYNTH_MULTI", "--edition", "ed_b", "--range", "201-400", "--session", "SB1", "--bridge-receipt", str(rcpt_b)],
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

        # With CEO exclude receipt for Ch2 -> PASS (exit 0) and active_chapters becomes [1, 3]
        ex_rcpt = bdir / "deliveries" / "exclude_c2.json"
        _write_json(ex_rcpt, {"ceo_approved": True, "novel_id": "SYNTH_GB", "batch_id": "C1_3", "edition_id": "ed_main", "excluded_chapters": [2]})
        rc, out2, _ = self.run_cli(
            "batch.py",
            ["check-source", "--novel", "SYNTH_GB", "--batch", "C1_3", "--source", str(gb_src), "--ceo-exclude-receipt", str(ex_rcpt)],
        )
        self.assertEqual(rc, 0, out2)
        self.assertEqual(out2["active_chapters"], [1, 3])

        # Test slice-window modes on standard W4 batch
        ndir2, bdir2, bid2, _ = self.setup_w2_and_raw0("SYNTH_SLICE")
        for mode, expected_files in (
            ("w2-source", {"SOURCE_CLEAN_slice.txt", "MASTER_GLOSSARY_slice.json", "PREVIOUS_READER_excerpt.txt", "slice_manifest.json"}),
            ("w4-semantic", {"SOURCE_CLEAN_slice.txt", "RAW0_slice.txt", "Reader_CURRENT_slice.txt", "BATCH_GLOSSARY_slice.json", "NEGATIVE_KEEP_slice.jsonl", "slice_manifest.json"}),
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

        # Put Ch 3 on HOLD with CEO receipt binding FND_HOLD_3
        hold_rcpt = bdir / "deliveries" / "hold_c3.json"
        _write_json(
            hold_rcpt,
            {"ceo_approved": True, "novel_id": "SYNTH_ALPHA", "batch_id": bid, "chapters": [3], "blocking_finding_ids": ["FND_HOLD_3"]},
        )
        rc, out, _ = self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "3", "--ceo-hold-receipt", str(hold_rcpt)])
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
        lock_file = ndir / cm.NOVEL_LOCK_FILE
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

        lease_file = self.ws / "shared" / "system_patches" / cm.ACTIVE_HELPERS_FILE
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
        rc, out_p, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_ALPHA", "--batch", bid, "--range", "1-1", "--reader", str(reader)])
        self.assertEqual(rc, 0, out_p)
        ch1_posted_sha = out_p["updated_chapters"][0]["chapter_byte_sha256"]

        # Re-mark Ch 1 identical -> NOOP (exit 0)
        rc, out_np, _ = self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_ALPHA", "--batch", bid, "--range", "1-1", "--reader", str(reader)])
        self.assertEqual(rc, 0)
        self.assertEqual(out_np["status"], "NOOP")

        hold_rcpt = bdir / "deliveries" / "hold_c3.json"
        _write_json(hold_rcpt, {"ceo_approved": True, "novel_id": "SYNTH_ALPHA", "batch_id": bid, "chapters": [3], "blocking_finding_ids": []})
        rc, _, _ = self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "3", "--ceo-hold-receipt", str(hold_rcpt)])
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

        # Receipt alone WITHOUT --ceo-override-posted MUST ALSO FAIL (exit 5)!
        prof = cm.load_novel_profile(self.ws, ndir)
        new_ch1_sha = {s.chapter_num: s for s in cm.parse_chapters_from_bytes(reader.read_bytes(), prof, mode="reader")}[1].sha256
        repub_rcpt = bdir / "deliveries" / "repub_c1.json"
        _write_json(
            repub_rcpt,
            {"ceo_approved": True, "novel_id": "SYNTH_ALPHA", "edition_id": "ed_main", "chapters": {"1": {"expected_new_sha": new_ch1_sha}}},
        )
        rc_no_ov, out_no_ov, _ = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", "SYNTH_ALPHA", "--batch", bid, "--hako-range", "1-2", "--out-zip", str(out_zip), "--ceo-republish-receipt", str(repub_rcpt)],
        )
        self.assertEqual(rc_no_ov, 5, out_no_ov)
        self.assertEqual(out_no_ov["code"], "POSTED_FULL_READER_BYTE_DRIFT")

        # BOTH --ceo-override-posted AND matching --ceo-republish-receipt unlock export cleanly!
        rc, out_rp, err_rp = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", "SYNTH_ALPHA", "--batch", bid, "--hako-range", "1-2", "--out-zip", str(out_zip), "--ceo-override-posted", "--ceo-republish-receipt", str(repub_rcpt)],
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
            _write_json(signoff, {"ceo_approved": True, "patch_id": "PATCH_MD_01"})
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
            rc, ap_md, err_ap = self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_MD_01", "--qa-receipt", str(qa_self)], workspace=t3_ws)
            self.assertEqual(rc, 0, (ap_md, err_ap))
            self.assertEqual(ap_md["rules_version"], 2)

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
                t3_ws / "shared" / "system_patches" / cm.ACTIVE_HELPERS_FILE,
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

        # 3. check-source re-run without --ceo-exclude-receipt after prior exclusion MUST NOT brick BATCH_STATE.json!
        ndir_ex = self.create_novel("SYNTH_EX_RERUN")
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_EX_RERUN", "--range", "1-2", "--session", "S1"])
        self.assertEqual(rc, 0)
        b_ex = ndir_ex / "batches" / "C1_2"
        src_miss = b_ex / "staging" / "miss.txt"
        _write_bytes(src_miss, "第1章 一\n\n正文。\n\n第2章 二\n".encode("utf-8"))
        ex_r = b_ex / "deliveries" / "ex2.json"
        _write_json(ex_r, {"ceo_approved": True, "novel_id": "SYNTH_EX_RERUN", "batch_id": "C1_2", "edition_id": "ed_main", "excluded_chapters": [2]})
        rc, _, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_EX_RERUN", "--batch", "C1_2", "--source", str(src_miss), "--ceo-exclude-receipt", str(ex_r)])
        self.assertEqual(rc, 0)
        # Re-run WITHOUT --ceo-exclude-receipt: preserves exclusion and keeps BATCH_STATE valid!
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
        hold_r = bdir / "deliveries" / "hold_c3.json"
        _write_json(hold_r, {"ceo_approved": True, "novel_id": "SYNTH_ALPHA", "batch_id": bid, "chapters": [3], "blocking_finding_ids": []})
        rc, _, _ = self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "3", "--ceo-hold-receipt", str(hold_r)])
        self.assertEqual(rc, 0)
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
        hold_r2 = bdir / "deliveries" / "hold_c2.json"
        _write_json(hold_r2, {"ceo_approved": True, "novel_id": "SYNTH_ALPHA", "batch_id": bid, "chapters": [2], "blocking_finding_ids": []})
        rc_hp, out_hp, _ = self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_ALPHA", "--batch", bid, "--chapters", "2", "--ceo-hold-receipt", str(hold_r2)])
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

        # 5. P1-2: Bridge Guard on NOVEL_PROFILE authority promotion UNRESOLVED -> PINNED_PRIMARY without bridge_receipt -> exit 3!
        ndir_u = self.create_novel("SYNTH_PROMOTE_BG", authority_state="UNRESOLVED")
        ok_rcpt = ndir_u / "history" / "br_start.json"
        _write_json(ok_rcpt, {"ceo_approved": True, "novel_id": "SYNTH_PROMOTE_BG", "edition_id": "ed_main", "chapter_range": "1-2"})
        rc, _, err = self.run_cli("batch.py", ["start", "--novel", "SYNTH_PROMOTE_BG", "--range", "1-2", "--session", "SU1", "--bridge-receipt", str(ok_rcpt)])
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

        # Foreign hold_receipt_ref in A51 -> rejected
        hold_bad = bdir / "deliveries" / "hold_foreign.json"
        _write_json(hold_bad, {"ceo_approved": True, "novel_id": "OTHER_NOVEL", "batch_id": "OTHER_BATCH", "chapters": [3], "blocking_finding_ids": []})
        self.assertEqual(self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_R2", "--batch", bid, "--chapters", "3", "--ceo-hold-receipt", str(hold_bad)])[0], 3)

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
                        "scope": "chapter", "provenance": "test", "unchanged_verified": True,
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

        # 3. mark-hold with 80 chapters from external receipt stays within Windows path limit
        self.assertEqual(self.run_cli("batch.py", ["start", "--novel", "SYNTH_R6", "--range", "101-180", "--session", "S101"])[0], 0)
        hold_ext = ndir / "hold_ext_80.json"
        _write_json(hold_ext, {"ceo_approved": True, "novel_id": "SYNTH_R6", "batch_id": "C101_180", "chapters": list(range(101, 181)), "blocking_finding_ids": []})
        rc_mh, out_mh, err_mh = self.run_cli("batch.py", ["mark-hold", "--novel", "SYNTH_R6", "--batch", "C101_180", "--chapters", "101-180", "--ceo-hold-receipt", str(hold_ext)])
        self.assertEqual(rc_mh, 0, (out_mh, err_mh))

        # 4. CHAPTER_MAP POSTED row status mutation blocked; NEGATIVE_KEEP delete rejects stale expected_before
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
                for d in ("AGENTS.md", ".agents", "capabilities", "workflow", "novels/_template", "shared/system_patches/pending", "shared/system_patches/applied", "shared/system_patches/backups", "shared/system_patches/SYSTEM_VERSIONS.json"):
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
        self.assertEqual(self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_PC", "--batch", bid, "--range", "1-1", "--reader", str(reader)])[0], 0)
        self._make_w4_a51_ready("SYNTH_PC", bid, [1, 2, 3], cm.sha256_file(bdir / "RAW0.txt"), cm.sha256_file(reader))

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

        self.assertEqual(self.run_cli("batch.py", ["mark-posted", "--novel", "SYNTH_FMT", "--batch", bid, "--range", "1-1", "--reader", str(reader)])[0], 0)
        self._make_w4_a51_ready("SYNTH_FMT", bid, [1, 2, 3], bs_cur["raw0_sha"], bs_cur["reader_current_sha"])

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

        lease_path = self.ws / "shared" / "system_patches" / cm.ACTIVE_HELPERS_FILE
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
        for rt in (sys_dir / cm.ACTIVE_HELPERS_FILE, sys_dir / cm.SYSTEM_LOCK_FILE):
            if rt.exists():
                rt.unlink()
        sample_src = self.ws / "novels" / "_template" / "_tmp_probe.txt"
        _write_bytes(sample_src, "第1章 开端\n\n测试正文。\n".encode("utf-8"))
        try:
            rc_p, out_p, err_p = self.run_cli("batch.py", ["probe-source", "--source", str(sample_src)])
            self.assertEqual(rc_p, 0, (out_p, err_p))
            rc_c, out_c, err_c = self.run_cli("batch.py", ["init-novel", "--novel", "SYNTH_ZERO_WRITE", "--check-only"])
            self.assertEqual(rc_c, 0, (out_c, err_c))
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


if __name__ == "__main__":
    unittest.main()
