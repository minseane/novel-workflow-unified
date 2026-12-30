"""Synthetic checks for file isolation, interrupted writes, source, upgrade and terminology."""
from __future__ import annotations

import contextlib
import errno
import hashlib
import importlib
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
        shutil.copy2(REPO_ROOT / "workflow" / "__init__.py", ws / "workflow" / "__init__.py")
        (ws / "workflow" / "tests").mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / "workflow" / "tests" / "__init__.py", ws / "workflow" / "tests" / "__init__.py")


        shutil.copy2(REPO_ROOT/"workflow/tests/validate_schemas.py", ws/"workflow/tests/validate_schemas.py")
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

    def setup_w2_and_raw0(
        self,
        novel_id: str = "SYNTH_ALPHA",
        batch_range: str = "1-3",
        *,
        session: str = "SES_001",
    ) -> tuple[Path, Path, str, str]:
        """Helper to bootstrap novel + batch + verified Direct/W2 + bound manual RAW0."""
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
        from workflow.helpers import terms as th
        mg_v2 = th.live_glossary(cm.read_json_file(ndir / "MASTER_GLOSSARY.json"))
        mg_v2["schema_version"] = 2
        for old_t, new_t in zip(terms, mg_v2["terms"]):
            if old_t.get("target_lock") == "ceo_lock" or old_t.get("authority_tier") == "ceo_locked":
                new_t["locked"] = True
            if new_t.get("decision_status", "").startswith("branch_") and not new_t.get("usage_note"):
                new_t["usage_note"] = "Watch conditional sense"
        _write_json(ndir / "MASTER_GLOSSARY.json", mg_v2)
        _write_json(ndir / "CAST_RELATIONS.json", {"schema_version": 1, "novel_id": novel_id, "relations": []})
        rc, out, err = self.run_cli("batch.py", ["start", "--novel", novel_id, "--range", batch_range])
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
            ["check-source", "--build-map", "--novel", novel_id, "--batch", batch_id, "--source", str(bdir / "SOURCE_CLEAN.txt")],
        )
        self.assertEqual(rc_cs, 0, (out_cs, err_cs))

        rc, out, err = self.run_cli("integrity.py", ["verify-w2-delivery", "--novel", novel_id, "--batch", batch_id])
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
            ["intake-raw0", "--novel", novel_id, "--batch", batch_id, "--raw0", str(raw0_ext), "--origin", "manual"],
        )
        self.assertEqual(rc, 0, (out, err))
        return ndir, bdir, batch_id, out["raw0_sha"]


class TestPathContainmentAndTier1Batch(HelperTestBase):
    def test_identifier_safety_path_containment_and_windows_junction_escape(self) -> None:
        ndir = self.create_novel("SYNTH_ALPHA")
        other = self.create_novel("SYNTH_BETA")
        rc, out, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_ALPHA", "--range", "1-2"])
        self.assertEqual(rc, 0, out)
        bdir = ndir / "batches" / "C1_2"
        src = bdir / "SOURCE_CLEAN.txt"
        _write_bytes(src, "第1章 一\n\n青云剑宗青云剑宗\n\n第2章 二\n\n青云剑宗\n".encode("utf-8"))

        # Unsafe identifiers -> exit 5
        for bad_id in ("CON", "NUL", "a..b", "C1_2.", "../evil"):
            rc, _, _ = self.run_cli("batch.py", ["start", "--novel", bad_id, "--range", "1-2"])
            self.assertEqual(rc, 5, bad_id)

        # Edition > 40 chars -> exit 5
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_ALPHA", "--range", "3-4", "--edition", "e" * 41])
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

    def test_range_normalization_disjoint_overlap_and_multi_edition(self) -> None:
        for expr in ("201-300", "c201-300", "chương 201-300", "C201_300"):
            rc, out, _ = self.run_cli("batch.py", ["parse-range", "--expr", expr])
            self.assertEqual(rc, 0)
            self.assertEqual(out["canonical"], "C201_300")
        rc, _, _ = self.run_cli("batch.py", ["parse-range", "--expr", "300-201"])
        self.assertEqual(rc, 2)


        # Multi-edition disjoint vs overlap + duplicate closed dir guard
        eds = [
            {"edition_id": "ed_a", "label": "Edition A", "source_relpath": "SOURCE/ORIGINAL/", "status": "PRIMARY"},
            {"edition_id": "ed_b", "label": "Edition B", "source_relpath": "SOURCE/WITNESSES/", "status": "WITNESS"},
        ]
        ndir_m = self.create_novel("SYNTH_MULTI", editions=eds)
        rc, o1, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_MULTI", "--edition", "ed_a", "--range", "201-400"])
        self.assertEqual(rc, 0, o1)
        self.assertEqual(o1["batch_id"], "ed_a__C201_400")

        # Adjacent disjoint 401-600 succeeds
        rc, o2, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_MULTI", "--edition", "ed_a", "--range", "401-600"])
        self.assertEqual(rc, 0, o2)

        # Same range on different edition (ed_b WITNESS with direct override) succeeds cleanly
        rc, o3, _ = self.run_cli(
            "batch.py",
            ["start", "--novel", "SYNTH_MULTI", "--edition", "ed_b", "--range", "201-400"],
        )
        self.assertEqual(rc, 0, o3)
        self.assertEqual(o3["batch_id"], "ed_b__C201_400")

        rc, _, _ = self.run_cli("batch.py", ["close","--novel","SYNTH_MULTI","--batch","ed_a__C201_400","--completed","preparation"])
        self.assertEqual(rc,0)
        rc, _, _ = self.run_cli("batch.py", ["start","--novel","SYNTH_MULTI","--edition","ed_a","--range","201-400"])
        self.assertEqual(rc,5)
    def test_check_source_gb18030_body_missing_exclude_and_slice_modes(self) -> None:
        ndir = self.create_novel("SYNTH_GB", source_encoding="gb18030", source_eol="CRLF", blank_line_policy="zero_blank_lines")
        rc, _, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_GB", "--range", "1-3"])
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
        self.assertFalse((bdir/"SOURCE_CLEAN.txt").exists())

        # With direct --exclude-chapters --reason for Ch2 -> PASS (exit 0) and active_chapters becomes [1, 3]
        rc, out2, _ = self.run_cli(
            "batch.py",
            ["check-source", "--novel", "SYNTH_GB", "--batch", "C1_3", "--source", str(gb_src), "--build-map", "--exclude-chapters", "2", "--reason", "Owner confirmed Ch2 missing in raw"],
        )
        self.assertEqual(rc, 0, out2)
        self.assertEqual(out2["active_chapters"], [1, 3])
        self.assertTrue((bdir / "SOURCE_CLEAN.txt").is_file())

        # slice-window default contract emits read_parts without window.json (out -> read_parts[0])
        win_default = bdir / "staging" / "win_w2_default"
        rc_w1, out_w1, err_w1 = self.run_cli(
            "batch.py",
            ["slice-window", "--novel", "SYNTH_GB", "--batch", "C1_3", "--chapters", "1,3", "--mode", "w2-source", "--out-dir", str(win_default)],
        )
        self.assertEqual(rc_w1, 0, (out_w1, err_w1))
        self.assertTrue(out_w1["read_parts"])
        self.assertEqual(out_w1["out"], out_w1["read_parts"][0])
        self.assertEqual(out_w1["json_bytes"], 0)
        self.assertGreater(out_w1["reading_bytes"], 0)
        self.assertFalse((win_default / "window.json").exists())
        self.assertIn("第1章 开始", Path(out_w1["read_parts"][0]).read_text(encoding="utf-8"))

        # slice-window --debug-json also writes window.json and points out to it
        win_debug = bdir / "staging" / "win_w2_debug"
        rc_w2, out_w2, err_w2 = self.run_cli(
            "batch.py",
            ["slice-window", "--novel", "SYNTH_GB", "--batch", "C1_3", "--chapters", "1,3", "--mode", "w2-source", "--out-dir", str(win_debug), "--debug-json"],
        )
        self.assertEqual(rc_w2, 0, (out_w2, err_w2))
        self.assertTrue(out_w2["read_parts"])
        self.assertEqual(Path(out_w2["out"]).name, "window.json")
        self.assertGreater(out_w2["json_bytes"], 0)
        self.assertTrue((win_debug / "window.json").is_file())
        self.assertEqual(sorted(json.loads((win_debug / "window.json").read_text(encoding="utf-8"))["chapters"].keys()), ["1", "3"])

    def test_direct_manual_intake_and_read_parts_windows(self) -> None:
        ndir, bdir, bid, raw0_sha = self.setup_w2_and_raw0("SYNTH_DM")
        bs = cm.load_batch_state(self.ws, bdir)
        self.assertEqual(bs["stage"], "W4")
        self.assertEqual(bs["raw0_origin"], "manual")
        self.assertIn("w2_verified", bs)
        self.assertNotIn("w3_lane", bs)
        self.assertNotIn("w3_adapter", bs)

        raw0_ext = bdir / "staging" / "translated (Vietnamese).txt"
        # Same bytes + same origin -> NOOP with reader_unchanged
        rc_noop, out_noop, err_noop = self.run_cli(
            "integrity.py",
            ["intake-raw0", "--novel", "SYNTH_DM", "--batch", bid, "--raw0", str(raw0_ext), "--origin", "manual"],
        )
        self.assertEqual(rc_noop, 0, (out_noop, err_noop))
        self.assertEqual(out_noop["status"], "NOOP")
        self.assertEqual(out_noop["raw0_sha"], raw0_sha)
        self.assertEqual(out_noop["raw0_origin"], "manual")
        self.assertTrue(out_noop["reader_unchanged"])

        # Same bytes + different origin -> RAW0_ORIGIN_MISMATCH (no silent relabel)
        rc_rel, out_rel, _ = self.run_cli(
            "integrity.py",
            ["intake-raw0", "--novel", "SYNTH_DM", "--batch", bid, "--raw0", str(raw0_ext), "--origin", "w3_direct"],
        )
        self.assertEqual(rc_rel, cm.EXIT_CONFLICT, out_rel)
        self.assertEqual(out_rel["code"], "RAW0_ORIGIN_MISMATCH")

        # Different bytes -> RAW0_ALREADY_BOUND_CONFLICT
        raw0_mod = bdir / "staging" / "modified.txt"
        _write_bytes(raw0_mod, raw0_ext.read_bytes() + b"\n")
        rc_mod, out_mod, _ = self.run_cli(
            "integrity.py",
            ["intake-raw0", "--novel", "SYNTH_DM", "--batch", bid, "--raw0", str(raw0_mod), "--origin", "manual"],
        )
        self.assertEqual(rc_mod, cm.EXIT_CONFLICT, out_mod)
        self.assertEqual(out_mod["code"], "RAW0_ALREADY_BOUND_CONFLICT")

        # W4 slice-window read_parts contract for w4-semantic, w4-native, and w4-verify
        rc_bw4, out_bw4, err_bw4 = self.run_cli("batch.py", ["begin-w4", "--novel", "SYNTH_DM", "--batch", bid])
        self.assertEqual(rc_bw4, 0, (out_bw4, err_bw4))

        sem_dir = bdir / "staging" / "win_sem"
        rc_sem, out_sem, err_sem = self.run_cli(
            "batch.py",
            ["slice-window", "--novel", "SYNTH_DM", "--batch", bid, "--chapters", "1-2", "--mode", "w4-semantic", "--out-dir", str(sem_dir)],
        )
        self.assertEqual(rc_sem, 0, (out_sem, err_sem))
        self.assertTrue(out_sem["read_parts"])
        self.assertEqual(out_sem["out"], out_sem["read_parts"][0])
        self.assertEqual(out_sem["json_bytes"], 0)
        self.assertFalse((sem_dir / "window.json").exists())
        self.assertTrue(out_sem["draft_sha256"])

        nat_dir = bdir / "staging" / "win_nat"
        rc_nat, out_nat, err_nat = self.run_cli(
            "batch.py",
            ["slice-window", "--novel", "SYNTH_DM", "--batch", bid, "--chapters", "1-2", "--mode", "w4-native", "--out-dir", str(nat_dir)],
        )
        self.assertEqual(rc_nat, 0, (out_nat, err_nat))
        self.assertEqual(out_nat["out"], out_nat["read_parts"][0])
        nat_text = Path(out_nat["read_parts"][0]).read_text(encoding="utf-8")
        self.assertIn("Thanh Vân Kiếm Tông", nat_text)
        self.assertNotIn("青云剑宗", nat_text)

        ver_bad = bdir / "staging" / "win_ver_bad"
        rc_vb, _, _ = self.run_cli(
            "batch.py",
            ["slice-window", "--novel", "SYNTH_DM", "--batch", bid, "--chapters", "1", "--mode", "w4-verify", "--lines", "1", "--draft-sha", "0" * 64, "--out-dir", str(ver_bad)],
        )
        self.assertNotEqual(rc_vb, 0)

        ver_ok = bdir / "staging" / "win_ver_ok"
        rc_vo, out_vo, err_vo = self.run_cli(
            "batch.py",
            ["slice-window", "--novel", "SYNTH_DM", "--batch", bid, "--chapters", "1", "--mode", "w4-verify", "--lines", "1", "--draft-sha", out_nat["draft_sha256"], "--out-dir", str(ver_ok)],
        )
        self.assertEqual(rc_vo, 0, (out_vo, err_vo))
        self.assertEqual(out_vo["out"], out_vo["read_parts"][0])
        self.assertFalse((ver_ok / "window.json").exists())

        # Separate batch: Direct default rejects unmerged SHA, and manual rejects when Direct chunks exist
        rc_s2, out_s2, err_s2 = self.run_cli("batch.py", ["start", "--novel", "SYNTH_DM", "--range", "4-5"])
        self.assertEqual(rc_s2, 0, (out_s2, err_s2))
        bid2 = out_s2["batch_id"]
        bdir2 = ndir / "batches" / bid2
        _write_bytes(bdir2 / "SOURCE_CLEAN.txt", "第4章 四\n\n内容四。\n\n第5章 五\n\n内容五。\n".encode("utf-8"))
        rc_cs2, out_cs2, err_cs2 = self.run_cli(
            "batch.py",
            ["check-source", "--build-map", "--novel", "SYNTH_DM", "--batch", bid2, "--source", str(bdir2 / "SOURCE_CLEAN.txt")],
        )
        self.assertEqual(rc_cs2, 0, (out_cs2, err_cs2))
        rc_v2, out_v2, err_v2 = self.run_cli("integrity.py", ["verify-w2-delivery", "--novel", "SYNTH_DM", "--batch", bid2])
        self.assertEqual(rc_v2, 0, (out_v2, err_v2))

        raw2 = bdir2 / "staging" / "manual45.txt"
        _write_bytes(raw2, "Chương 4: Bốn\n\nNội dung chương bốn tiếng Việt.\n\nChương 5: Năm\n\nNội dung chương năm tiếng Việt.\n".encode("utf-8"))
        rc_dir_fail, out_dir_fail, _ = self.run_cli(
            "integrity.py",
            ["intake-raw0", "--novel", "SYNTH_DM", "--batch", bid2, "--raw0", str(raw2)],
        )
        self.assertEqual(rc_dir_fail, cm.EXIT_CONFLICT, out_dir_fail)
        self.assertEqual(out_dir_fail["code"], "W3_MERGED_RAW0_SHA_MISMATCH")

        bs2 = cm.load_batch_state(self.ws, bdir2)
        bs2["w3_chunks"] = [{"chunk_id": "c1", "chapters": [4], "status": "assigned"}]
        _write_json(bdir2 / "BATCH_STATE.json", bs2)
        rc_man_blk, out_man_blk, _ = self.run_cli(
            "integrity.py",
            ["intake-raw0", "--novel", "SYNTH_DM", "--batch", bid2, "--raw0", str(raw2), "--origin", "manual"],
        )
        self.assertEqual(rc_man_blk, cm.EXIT_CONFLICT, out_man_blk)
        self.assertEqual(out_man_blk["code"], "DIRECT_IN_PROGRESS")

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
            rc, out, _ = self.run_cli("batch.py", ["begin-w4", "--novel", "SYNTH_ALPHA", "--batch", bid])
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
        rc, out2, _ = self.run_cli("batch.py", ["begin-w4", "--novel", "SYNTH_ALPHA", "--batch", bid])
        self.assertEqual(rc, 0, out2)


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

        lease_path = cm._active_helpers_path(self.ws)
        _write_bytes(lease_path, b'{"schema_version": 1, "leases": [], "leases": []}')
        rc_lh, out_lh, _ = self.run_cli("batch.py", ["parse-range", "--expr", "1-2"])
        self.assertEqual(rc_lh, 0, out_lh)
        rc_lh, out_lh, _ = self.run_cli("batch.py", ["check-source","--novel","SYNTH_HARD","--batch",bid,"--source",str(bdir/"SOURCE_CLEAN.txt")])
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


        # [A1-13] radar.py sweep-family rejects boolean/float/zero chapters cleanly
        for bad_chs in ([True, 1], [1.9], [0]):
            bad_p = bdir / "staging" / "bad_ch_pat.json"
            _write_json(bad_p, {"family_id": "F1", "patterns": [{"pattern_id": "P1", "mode": "literal", "pattern": "x", "chapters": bad_chs}]})
            rc_bc, out_bc, _ = self.run_cli(
                "radar.py", ["sweep-family", "--novel", "SYNTH_HARD", "--batch", bid, "--pattern-file", str(bad_p), "--out", str(bdir / "staging" / "bc_hits.jsonl")]
            )
            self.assertEqual(rc_bc, 2, (bad_chs, out_bc))
            self.assertEqual(out_bc["code"], "INVALID_PATTERN_CHAPTERS")

    def test_zip_bomb_limits_and_w2_member_precheck(self) -> None:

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


    def test_rule_rollback_and_process_env(self):
        ndir,bdir,bid,_=self.setup_w2_and_raw0("SYNTH_MIX")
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
            sv_sha = _write_bytes(bkp_dir / "sv", (bkp_dir.parents[1] / "SYSTEM_VERSIONS.json").read_bytes())
            jpath = ws / "shared" / "system_patches" / "pending" / ".tier3_swap_journal.json"
            jpath.parent.mkdir(parents=True, exist_ok=True)
            _write_bytes(ag_path, b"# CORRUPTED\n")
            journal = {
                "schema_version": 1,
                "kind":"upgrade_zip","sv_existed_before":True,"sv_base_sha256":sv_sha,"sv_backup_relpath":"sv","patch_id":"P_SHORT",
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
            }
            _write_json(jpath, journal)

            # Force short 3-byte chunks from os.write and verify exact byte restoration + manifest match
            real_write = os.write

            def _chunked_write(fd: int, data: Any) -> int:
                mv = memoryview(data)
                return real_write(fd, mv[:3])

            with mock.patch.object(h_int.os, "write", side_effect=_chunked_write):
                res = h_int._emergency_stdlib_system_recover(["--workspace", str(ws), "upgrade-recover", "--patch-id", "P_SHORT"])
            self.assertEqual(res["status"], "RECOVERED_ROLLED_BACK")
            self.assertEqual(res["manifest_sha256"], pre_manifest_sha)
            self.assertEqual(ag_path.read_bytes(), orig_ag)
            self.assertFalse(jpath.exists())

            # Full manifest mismatch (an unlisted tracked Core file drifted) blocks unlinking journal
            _write_bytes(ag_path, b"# CORRUPTED\n")
            _write_bytes(ws / "capabilities" / "SKILL_ROUTER.md", b"# UNLISTED DRIFT\n")
            _write_json(jpath, journal)
            with self.assertRaises(h_int._EmergencyRecoverError) as ctx_mm:
                h_int._emergency_stdlib_system_recover(["--workspace", str(ws), "upgrade-recover", "--patch-id", "P_SHORT"])
            self.assertEqual(ctx_mm.exception.code, "UPGRADE_RECOVERY_MANIFEST_MISMATCH")
            self.assertTrue(jpath.exists())

            # Pre-replace temp SHA mismatch fails cleanly before overwriting target and cleans temp file
            (ws / "capabilities" / "SKILL_ROUTER.md").unlink()
            _write_bytes(ag_path, orig_ag)
            pre_manifest_sha = cm.compute_core_manifest_sha(cm.collect_tracked_core_files(ws))
            _write_bytes(bkp_dir / "AGENTS.md", orig_ag)
            sv_sha = _write_bytes(bkp_dir / "sv", (bkp_dir.parents[1] / "SYSTEM_VERSIONS.json").read_bytes())
            _write_bytes(ag_path, b"# CORRUPTED\n")
            _write_json(jpath, journal)
            with mock.patch.object(h_int.hashlib, "sha256", wraps=hashlib.sha256) as m_sha:
                # Corrupt write via monkeypatched os.write writing wrong bytes of same length
                def _bad_write(fd: int, data: Any) -> int:
                    mv = memoryview(data)
                    return real_write(fd, b"X" * len(mv))

                with mock.patch.object(h_int.os, "write", side_effect=_bad_write):
                    with self.assertRaises(h_int._EmergencyRecoverError) as ctx_tsha:
                        h_int._emergency_stdlib_system_recover(["--workspace", str(ws), "upgrade-recover", "--patch-id", "P_SHORT"])
                self.assertEqual(ctx_tsha.exception.code, "UPGRADE_TEMP_SHA_MISMATCH")
            self.assertEqual(ag_path.read_bytes(), b"# CORRUPTED\n")
            self.assertEqual(list(ag_path.parent.glob(".tmp.AGENTS.md.*")), [])

            # Finalize parity: match both the post image and the installed version manifest
            _write_bytes(ag_path, orig_ag)
            _write_json(
                jpath,
                {
                    "schema_version": 1,
                    "kind":"upgrade_zip","sv_existed_before":True,"sv_base_sha256":sv_sha,"sv_backup_relpath":"sv","patch_id":"P_SHORT",
                    "pre_patch_manifest_sha256": "1" * 64,
                    "post_patch_manifest_sha256": pre_manifest_sha,
                    "backups_relpath": "shared/system_patches/backups/P_SHORT",
                    "changes": [],
                },
            )
            with self.assertRaises(h_int._EmergencyRecoverError) as ctx_fin_req:
                h_int._emergency_stdlib_system_recover(["--workspace", str(ws), "upgrade-recover", "--patch-id", "P_SHORT"])
            self.assertEqual(ctx_fin_req.exception.code, "UPGRADE_RECOVERY_MANIFEST_MISMATCH")
            _write_json(jpath, dict(cm.read_json_file(jpath),sv_result_sha256=sv_sha))
            res_fin = h_int._emergency_stdlib_system_recover(["--workspace", str(ws), "upgrade-recover", "--patch-id", "P_SHORT"])
            self.assertEqual(res_fin["status"], "RECOVERED_FINALIZED")
            self.assertFalse(jpath.exists())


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
            sv_sha = _write_bytes(bkp_d / "sv", (bkp_d.parents[1] / "SYSTEM_VERSIONS.json").read_bytes())
            _write_bytes(ag_p, b"# BROKEN\n")
            jp = ws_emg / "shared" / "system_patches" / "pending" / ".tier3_swap_journal.json"
            _write_json(
                jp,
                {
                    "schema_version": 1,
                    "kind":"upgrade_zip","sv_existed_before":True,"sv_base_sha256":sv_sha,"sv_backup_relpath":"sv","patch_id":"P_REP",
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
                    h_int._emergency_stdlib_system_recover(["--workspace", str(ws_emg), "upgrade-recover", "--patch-id", "P_REP"])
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


    def test_prerelease_cross_os_and_core_hardening_regressions(self) -> None:
        """Regression proofs for pre-release cross-OS, zero-write probe, DOCX dedup & scope guards."""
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


    def test_g01_vip_paywall_stub_before_prior_excluded_and_dialogue_ok(self) -> None:
        ndir = self.create_novel("SYNTH_G01")
        rc_s, out_s, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_G01", "--range", "1-3"])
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
        bs_doc["chapters"]["3"] = dict(state="excluded")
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
        rc_s2, out_s2, _ = self.run_cli("batch.py", ["start", "--novel", "SYNTH_G01B", "--range", "1-3"])
        self.assertEqual(rc_s2, 0, out_s2)
        bid2 = out_s2["batch_id"]
        src_p2 = ndir2 / "SOURCE" / "ORIGINAL" / "g01_src.txt"
        _write_bytes(src_p2, src_txt.encode("utf-8"))
        rc_blk, out_blk, _ = self.run_cli("batch.py", ["check-source", "--novel", "SYNTH_G01B", "--batch", bid2, "--source", str(src_p2), "--build-map"])
        self.assertEqual(rc_blk, cm.EXIT_GATE_BLOCKED)
        self.assertEqual(out_blk["details"]["vip_paywall_stub_chapters"], [3])
        self.assertEqual(out_blk["details"]["body_missing_active"], [3])


    def test_json_xml_adoption_term_norm(self) -> None:
        """Verify UNTW->NWU bidirectional parity: JSON/XML adoption sniff + XXE block, minimal adopted term norm, EPUB3 gate & Chapter Range pronoun extraction."""
        from workflow.helpers import export as nwu_export

        # 1. Chapter Range pronoun matrix preserved cleanly and filtered by chapter_bounds
        canon_tpl = '## Legacy pronouns\n| Speaker | Addressee | Chapter Range | Self-Reference | Address Form | Shift Trigger / Context |\n|---|---|---|---|---|---|\n| *(Narrator)* | *(Reader)* | `C1+` | — | — | Giọng kể nền & ngôi kể (tùy chỉnh theo truyện; ghi rõ mốc chương như `C1–C120` -> `C121+` khi quan hệ đổi) |'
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

        # 3. Only the explicitly attributed legacy row inherits adoption provenance.
        rc_i, out_i, err_i = self.run_cli("batch.py", ["init-novel", "--novel", "SYNTH_ADNORM", "--title", "Adopt Norm"])
        self.assertEqual(rc_i, 0, (out_i, err_i))
        nd = self.ws / "novels" / "SYNTH_ADNORM"
        prof = cm.read_json_file(nd / "NOVEL_PROFILE.json")
        deltas_p = nd / "staging" / "ad_norm_deltas.jsonl"
        deltas_p.parent.mkdir(parents=True, exist_ok=True)
        delta_lines = [
            json.dumps({"target": "MASTER_GLOSSARY.json", "op": "upsert", "term": {"source": "青云宗", "target": "Thanh Vân Tông", "category": "organization", "provenance": "adopted_legacy"}}, ensure_ascii=False),
            json.dumps({"target": "MASTER_GLOSSARY.json", "op": "upsert", "term": {"source": "玄天剑", "target": "Huyền Thiên Kiếm", "category": "item"}}, ensure_ascii=False),
        ]
        _write_bytes(deltas_p, ("\n".join(delta_lines) + "\n").encode("utf-8"))

        rc_c, out_c, err_c = self.run_cli(
            "guarded_patch.py",
            ["term","--add","--novel","SYNTH_ADNORM","--patch-file", str(deltas_p)],
        )
        self.assertEqual(rc_c, 0, (out_c, err_c))
        mg_after = cm.read_json_file(nd / "MASTER_GLOSSARY.json")
        self.assertEqual(len(mg_after["terms"]), 2)
        cids = {t["canonical_id"] for t in mg_after["terms"]}
        self.assertEqual(len(cids), 2)
        self.assertEqual(mg_after["terms"][0]["category"], "entity.organization")
        self.assertEqual(mg_after["terms"][0]["provenance"], "adopted_legacy")
        self.assertEqual(mg_after["terms"][1]["provenance"], "manual_patch")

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
            sv_new = {
                "schema_version": 1,
                "updated_at": "2026-12-14",
                "rules_version": 99,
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



class TestDecisionContext(unittest.TestCase):
    def test_resume_compacts_only_finished_json(self):
        from types import SimpleNamespace
        from workflow.helpers import batch

        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            bd = root / "novels" / "demo" / "batches" / "C1_2"
            bd.mkdir(parents=True)
            schemas = root / "workflow" / "schemas"
            schemas.mkdir(parents=True)
            shutil.copyfile(Path(__file__).resolve().parents[1] / "schemas" / "BATCH_STATE.schema.json",
                            schemas / "BATCH_STATE.schema.json")
            args = SimpleNamespace(novel="demo", batch=bd.name, json=True, verbose=False)
            chunks = [dict(chunk_id=f"c{i}", chapters=[i], status="validated") for i in (1, 2)]
            state = dict(schema_version=1, novel_id="demo", batch_id=bd.name, edition_id="main",
                         active_chapters=[1, 2], chapter_range=dict(start=1, end=2), w3_chunks=chunks)
            path = bd / "BATCH_STATE.json"
            path.write_bytes(json.dumps(state).encode())
            self.assertEqual(batch.cmd_resume(root, args)["chunks"], chunks)
            (bd / "RAW0.txt").write_bytes(b"draft")
            summary = batch.cmd_resume(root, args)
            self.assertNotIn("chunks", summary)
            self.assertEqual((summary["chunk_count"], summary["validated_count"], summary["pending_intents"]), (2, 2, 0))
            args.verbose = True
            self.assertEqual(batch.cmd_resume(root, args)["chunks"], chunks)
            args.verbose = False
            chunks[1]["status"] = "pending"
            path.write_bytes(json.dumps(state).encode())
            self.assertEqual(batch.cmd_resume(root, args)["chunks"], chunks)
            chunks.clear()
            path.write_bytes(json.dumps(state).encode())
            self.assertEqual(batch.cmd_resume(root, args)["chunks"], [])

    def test_window_keeps_conditions_and_history(self):
        from workflow.helpers import batch
        term = dict(source="星", source_variants=["辰"], target="Tinh", canonical_id="t01",
                    scope="global", remark="Prior edition: Astral. Keep ordinary stars literal.",
                    negative_guards=["not starlight"], target_lock="ceo_lock")
        long = dict(source="星港", target="Cảng Sao", canonical_id="t02")
        item = dict(term_cn="星", branch="C", expected_target="Tinh", ordinary_senses_note="a star in the sky")
        rows, hits, checks = batch._window_glossary([term, long], [item, item], "星港看星")
        self.assertEqual((hits, checks), (2, 1))
        self.assertIn("Cảng Sao", rows[0])
        self.assertIn("xét đúng nghĩa trong cảnh", rows[1])
        for value in ["t01", "a star in the sky", "not starlight", term["remark"]]:
            self.assertIn(value, rows[1])
        self.assertNotIn("→ Tinh", rows[1])
        self.assertNotIn("辰", rows[1])
        aliases, _, _ = batch._window_glossary([term], [item], "辰")
        self.assertIn("a star in the sky", aliases[0])
        self.assertNotIn("辰 → Tinh", aliases[0])
        item["expected_target"] = "Aster"
        self.assertIn("Đích mâu thuẫn", batch._window_glossary([term], [item], "星")[0][0])
        self.assertEqual(batch._window_glossary([term], [item], "月")[0], [])

    def test_style_preserves_legacy_and_conditional_scope(self):
        from workflow.helpers import _common as style
        text = ("## S01 Voice\n- old scene\n- [status: candidate] speculation\n  hidden continuation\n"
                "- [status: imported] undecided\n- [status: active] [scope: C9] new voice\n  after the reveal")
        actual = style.extract_pronoun_matrix_from_canon(text)
        for kept in ("old scene", "C9", "new voice", "after the reveal"):
            self.assertIn(kept, actual)
        for rejected in ("speculation", "hidden continuation", "undecided"):
            self.assertNotIn(rejected, actual)
