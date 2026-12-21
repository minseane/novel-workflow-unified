"""Adaptive Harness & Core maintenance tests: upgrade-zip/upgrade-recover, core-hydration-zip, split-source & current W2/W4 guards."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

NWU_ROOT = Path(__file__).resolve().parents[2]
if str(NWU_ROOT) not in sys.path:
    sys.path.insert(0, str(NWU_ROOT))

from workflow.helpers import _common as cm
from workflow.helpers import batch, integrity


def _copy_min_workspace(tmp: Path) -> Path:
    ws = Path(os.path.realpath(tmp)) / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    for rel in (
        "WORKSPACE.json",
        "AGENTS.md",
        "CLAUDE.md",
        "nwu.py",
        "README.md",
        "START_HERE.md",
        "UPGRADE.md",
        "CHANGELOG.md",
        "LICENSE",
        "NOTICE",
        "CONTRIBUTING.md",
        "THIRD_PARTY_LICENSES.md",
        "THIRD_PARTY_NOTICES.json",
        "pyproject.toml",
    ):
        src = NWU_ROOT / rel
        if src.is_file():
            shutil.copy2(src, ws / rel)
    for drel in (".agents", "assets", "capabilities", "presets", "workflow", "novels/_template", "docs"):
        src_d = NWU_ROOT / drel
        if src_d.is_dir():
            shutil.copytree(
                src_d,
                ws / drel,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".tmp.*"),
            )
    for extra_rel in ("tools/export_public_nwu.py",):
        src_e = NWU_ROOT / extra_rel
        if src_e.is_file():
            dst_e = ws / extra_rel
            dst_e.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_e, dst_e)
    sp = ws / "shared" / "system_patches"
    for sub in ("pending", "backups", "applied"):
        (sp / sub).mkdir(parents=True, exist_ok=True)
    (sp / "CHANGELOG.jsonl").write_text("", encoding="utf-8")
    # Seed a private novel + user_config to prove 0 bytes touched
    nd = ws / "novels" / "DEMO_NOVEL"
    nd.mkdir(parents=True, exist_ok=True)
    ab_tpl = {"active_batches":[]}
    ab_tpl["novel_id"] = "DEMO_NOVEL"
    (nd / "ACTIVE_BATCHES.json").write_text(json.dumps(ab_tpl, indent=2) + "\n", encoding="utf-8")
    (nd / "KEEP_ME.txt").write_text("private novel data\n", encoding="utf-8")
    uc = ws / "user_config"
    uc.mkdir(parents=True, exist_ok=True)
    (uc / "USER_PREFERENCES.json").write_text('{"schema_version":1,"lang_proficiency":"basic"}\n', encoding="utf-8")
    # Seal SYSTEM_VERSIONS.json for ws
    tracked = cm.collect_tracked_core_files(ws)
    sv = {
        "schema_version": 1,
        "rules_version": 21,
        "updated_at": "2026-12-13",
        "tracked_files": tracked,
    }
    (sp / "SYSTEM_VERSIONS.json").write_text(json.dumps(sv, indent=2) + "\n", encoding="utf-8")
    return ws


def _build_upgrade_zip(ws: Path, zip_path: Path) -> dict[str, str]:
    """Build a valid Release ZIP that updates 1 Core file + 1 tracked doc file, adds 1 Core file, and retires 1 obsolete Core file."""
    # Add an obsolete file in ws first so upgrade retires it
    obs_rel = "presets/genres/_obsolete_test_preset.md"
    (ws / obs_rel).write_text("# Obsolete preset\n", encoding="utf-8")
    # Re-seal ws SYSTEM_VERSIONS.json with obsolete file included
    tracked_pre = cm.collect_tracked_core_files(ws)
    sv_pre = {
        "schema_version": 1,
        "updated_at": "2026-12-12",
        "rules_version": 21,
        "tracked_files": tracked_pre,
    }
    (ws / "shared" / "system_patches" / "SYSTEM_VERSIONS.json").write_text(
        json.dumps(sv_pre, indent=2) + "\n", encoding="utf-8"
    )

    # Construct incoming payloads (docs/GEMINI_TASK_USER_SKILL.md is in CORE_TRACKED_ROOTS)
    inc_tracked = dict(tracked_pre)
    inc_tracked.pop(obs_rel)
    upd_rel = "CLAUDE.md"
    upd_bytes = b"# CLAUDE.md upgraded v1.6.1\n"
    inc_tracked[upd_rel] = {"sha256": hashlib.sha256(upd_bytes).hexdigest(), "bytes": len(upd_bytes)}
    add_rel = "presets/genres/_added_test_preset.md"
    add_bytes = b"# Added preset v1.6.1\n"
    inc_tracked[add_rel] = {"sha256": hashlib.sha256(add_bytes).hexdigest(), "bytes": len(add_bytes)}
    doc_rel = "docs/GEMINI_TASK_USER_SKILL.md"
    doc_bytes = b"# Upgraded skill doc v1.6.1\n"
    inc_tracked[doc_rel] = {"sha256": hashlib.sha256(doc_bytes).hexdigest(), "bytes": len(doc_bytes)}

    base = zip_path.parent / "previous"
    for rel in ("shared/system_patches/SYSTEM_VERSIONS.json", doc_rel):
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_bytes((ws / rel).read_bytes())

    inc_sv = {
        "schema_version": 1,
        "updated_at": "2026-12-14",
        "rules_version": 22,
        "tracked_files": dict(sorted(inc_tracked.items())),
    }
    sv_bytes = (json.dumps(inc_sv, indent=2) + "\n").encode("utf-8")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in sorted(inc_tracked):
            if rel == upd_rel:
                zf.writestr(f"NWU-1.6.1/{rel}", upd_bytes)
            elif rel == add_rel:
                zf.writestr(f"NWU-1.6.1/{rel}", add_bytes)
            elif rel == doc_rel:
                zf.writestr(f"NWU-1.6.1/{rel}", doc_bytes)
            else:
                zf.writestr(f"NWU-1.6.1/{rel}", (ws / rel).read_bytes())
        zf.writestr("NWU-1.6.1/shared/system_patches/SYSTEM_VERSIONS.json", sv_bytes)

    return {
        "pre_manifest_sha": cm.compute_core_manifest_sha(tracked_pre),
        "post_manifest_sha": cm.compute_core_manifest_sha(inc_tracked),
        "obs_rel": obs_rel,
        "upd_rel": upd_rel,
        "add_rel": add_rel,
        "doc_rel": doc_rel,
    }


class TestAdaptiveHarnessBlock1(unittest.TestCase):
    def test_pin_source_uses_observed_line_format_before_w1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_min_workspace(Path(tmp).resolve())
            src = ws / "river.txt"
            for name, text, eol, trailing, spacing in (
                ("RIVER", "第1章 河岸\r\n\r\n阿宁在门外。", "CRLF", False, "single_blank_between_paragraphs"),
                ("BANK", "第1章 河岸\n阿宁在门外。\n", "LF", True, "zero_blank_lines"),
            ):
                src.write_bytes(text.encode("utf-8"))
                batch._dispatch(["--workspace", str(ws), "init-novel", "--novel", name,
                                 "--pin-primary-source", "--primary-source-file", str(src)])
                nd = ws / "novels" / name
                profile = json.loads((nd / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
                self.assertEqual((profile["source_eol"], profile["trailing_eol"], profile["blank_line_policy"]),
                                 (eol, trailing, spacing))
                self.assertEqual(batch._check_profile_format(text, profile), [])
                self.assertTrue(batch._check_profile_format(text + "\r\n\n", profile))
                self.assertEqual((nd / "SOURCE/ORIGINAL/river.txt").read_bytes(), src.read_bytes())

    def test_workspace_recovery_rejects_drift_and_supports_old_journals(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            saved = ws / "backup"
            saved.mkdir()
            self.assertEqual(integrity._workspace_recovery(ws, saved, {}), (True, None))
            path = ws / integrity._WORKSPACE_REL
            path.parent.mkdir(exist_ok=True)
            backup = saved / integrity._WORKSPACE_BACKUP
            backup.write_bytes(b"base")
            log = dict(workspace_base_sha256=hashlib.sha256(b"base").hexdigest(),
                       workspace_result_sha256=hashlib.sha256(b"new").hexdigest(),
                       workspace_backup_relpath=backup.name)
            path.write_bytes(b"base")
            self.assertFalse(integrity._workspace_recovery(ws, saved, log)[0])
            path.write_bytes(b"local edit")
            with self.assertRaises(ValueError):
                integrity._workspace_recovery(ws, saved, log)
            self.assertEqual(path.read_bytes(), b"local edit")
            path.write_bytes(b"new")
            backup.write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                integrity._workspace_recovery(ws, saved, log)

    def test_upgrade_zip_crash_rollback_and_finalize_and_emergency_stdlib(self) -> None:
        for stage, expected_status in (
            ("after_added", "RECOVERED_ROLLED_BACK"),
            ("before_workspace", "RECOVERED_ROLLED_BACK"),
            ("before_sv", "RECOVERED_ROLLED_BACK"),
            ("before_journal_unlink", "RECOVERED_FINALIZED"),
        ):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as tmp:
                tmp_real = Path(os.path.realpath(tmp))
                ws = _copy_min_workspace(tmp_real)
                zip_p = tmp_real / "release.zip"
                info = _build_upgrade_zip(ws, zip_p)
                pre_novel = (ws / "novels" / "DEMO_NOVEL" / "KEEP_ME.txt").read_bytes()
                pre_prefs = (ws / "user_config" / "USER_PREFERENCES.json").read_bytes()
                pre_doc = (ws / info["doc_rel"]).read_bytes()
                pre_sv = (ws / "shared" / "system_patches" / "SYSTEM_VERSIONS.json").read_bytes()

                marker = ws / "WORKSPACE.json"
                old = json.loads(marker.read_bytes())
                old["novel_isolation"]["registered_novels"] = ["keep"]
                expected = json.loads(json.dumps(old))
                expected["release"]["candidate_release"] = expected["release"]["active_version"]
                old["release"].update(active_version="v0.8.0", candidate_release="v0.8.0")
                original = json.dumps(old).encode()
                marker.write_bytes(original)
                env = os.environ.copy()
                env["NWU_TEST_MODE"] = "1"
                env["NWU_TEST_UPGRADE_CRASH_STAGE"] = stage
                env["PYTHONDONTWRITEBYTECODE"] = "1"
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(ws / "workflow" / "helpers" / "integrity.py"),
                        "--workspace",
                        str(ws),
                        "upgrade-zip",
                        "--zip",
                        str(zip_p),
                        "--base-dir",
                        str(zip_p.parent / "previous"),
                        "--allow-retire",
                        "--json",
                    ],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc.returncode, 99, proc.stderr)

                jpath = ws / "shared" / "system_patches" / "pending" / ".tier3_swap_journal.json"
                self.assertTrue(jpath.is_file())
                jdoc = json.loads(jpath.read_text(encoding="utf-8"))
                self.assertEqual(jdoc["kind"], "upgrade_zip")
                pid = jdoc["patch_id"]
                self.assertEqual(jdoc["workspace_base_sha256"], hashlib.sha256(original).hexdigest())
                self.assertFalse(any(x["target_relpath"].endswith("WORKSPACE.json") for x in jdoc["changes"]))
                self.assertEqual(json.loads(marker.read_bytes()), expected if stage in ("before_sv", "before_journal_unlink") else old)

                # diagnose reports upgrade_recovery_pending + UPGRADE_SWAP_JOURNAL_PENDING
                diag = subprocess.run(
                    [sys.executable, "-B", str(ws / "nwu.py"), "diagnose", "--workspace", str(ws), "--json"],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(diag.returncode, 0, diag.stderr)
                diag_doc = json.loads(diag.stdout)
                self.assertTrue(diag_doc["upgrade_recovery_pending"])
                self.assertIn("UPGRADE_SWAP_JOURNAL_PENDING", diag_doc["issues"])

                # Normal upgrade-zip fails closed while journal pending
                blocked = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(ws / "workflow" / "helpers" / "integrity.py"),
                        "--workspace",
                        str(ws),
                        "upgrade-zip",
                        "--zip",
                        str(zip_p),
                        "--json",
                    ],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(blocked.returncode, cm.EXIT_LOCK_BUSY)

                # Recover via normal upgrade-recover (and test stdlib emergency path on before_sv)
                if stage == "before_sv":
                    rec = integrity._emergency_stdlib_system_recover(
                        ["upgrade-recover", "--workspace", str(ws), "--patch-id", pid]
                    )
                else:
                    rec, _ = integrity._dispatch(
                        ["--workspace", str(ws), "upgrade-recover", "--patch-id", pid]
                    )
                self.assertEqual(rec["status"], expected_status)
                if expected_status == "RECOVERED_FINALIZED":
                    self.assertEqual(json.loads(marker.read_bytes()), expected)
                    before = set(jpath.parent.parent.joinpath("backups").iterdir())
                    result = subprocess.run([sys.executable, "-B", str(ws / "nwu.py"),
                                             "upgrade", "--zip", str(zip_p), "--json"],
                                            cwd=ws, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout)["status"], "NOOP")
                    self.assertEqual(set(jpath.parent.parent.joinpath("backups").iterdir()), before)
                else:
                    self.assertEqual(marker.read_bytes(), original)
                self.assertFalse(jpath.exists())

                # User data & novels 100% untouched
                self.assertEqual((ws / "novels" / "DEMO_NOVEL" / "KEEP_ME.txt").read_bytes(), pre_novel)
                self.assertEqual((ws / "user_config" / "USER_PREFERENCES.json").read_bytes(), pre_prefs)

                if expected_status == "RECOVERED_ROLLED_BACK":
                    self.assertEqual(cm.compute_core_manifest_sha(cm.collect_tracked_core_files(ws)), info["pre_manifest_sha"])
                    self.assertTrue((ws / info["obs_rel"]).is_file())
                    self.assertFalse((ws / info["add_rel"]).exists())
                    self.assertEqual((ws / info["doc_rel"]).read_bytes(), pre_doc)
                    self.assertEqual((ws / "shared" / "system_patches" / "SYSTEM_VERSIONS.json").read_bytes(), pre_sv)
                else:
                    self.assertEqual(cm.compute_core_manifest_sha(cm.collect_tracked_core_files(ws)), info["post_manifest_sha"])
                    self.assertFalse((ws / info["obs_rel"]).exists())
                    self.assertTrue((ws / info["add_rel"]).is_file())
                    self.assertEqual((ws / info["doc_rel"]).read_bytes(), b"# Upgraded skill doc v1.6.1\n")

    def test_upgrade_zip_data_loss_guards_paused_batch_and_hydration_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_real = Path(os.path.realpath(tmp))
            ws = _copy_min_workspace(tmp_real)
            zip_p = tmp_real / "release.zip"
            info = _build_upgrade_zip(ws, zip_p)

            # A cleanly paused active batch (no live helper, no pending WAL intent) must NOT block upgrade
            ab_path = ws / "novels" / "DEMO_NOVEL" / "ACTIVE_BATCHES.json"
            ab_doc = json.loads(ab_path.read_text(encoding="utf-8"))
            ab_doc["active_batches"] = [
                {"batch_id": "C1_2", "edition_id": "default", "reserved_range": {"start": 1, "end": 2}}
            ]
            ab_path.write_text(json.dumps(ab_doc, indent=2) + "\n", encoding="utf-8")
            pre_ab = ab_path.read_bytes()
            pre_novel = (ws / "novels" / "DEMO_NOVEL" / "KEEP_ME.txt").read_bytes()
            pre_prefs = (ws / "user_config" / "USER_PREFERENCES.json").read_bytes()

            # Read-only --check-only previews changes with 0 disk writes
            chk, _ = integrity._dispatch([
                "--workspace", str(ws), "upgrade-zip",
                "--zip", str(zip_p), "--check-only",
            ])
            self.assertEqual(chk["status"], "OK")
            self.assertTrue(chk["check_only"])
            self.assertEqual(chk["removed_files"], [info["obs_rel"]])
            self.assertEqual(chk["added_files"], [info["add_rel"]])

            # Retiring obsolete managed files requires explicit --allow-retire
            with self.assertRaises(cm.NWUError) as e_retire:
                integrity._dispatch(["--workspace", str(ws), "upgrade-zip", "--zip", str(zip_p)])
            self.assertEqual(e_retire.exception.code, "UPGRADE_RETIRE_CONFIRMATION")
            self.assertTrue((ws / info["obs_rel"]).is_file())

            # Local customization conflict fails closed and preserves local edits
            claude_p = ws / "CLAUDE.md"
            orig_claude = claude_p.read_bytes()
            claude_p.write_bytes(b"# Local custom CLAUDE\n")
            try:
                with self.assertRaises(cm.NWUError) as e_conf:
                    integrity._dispatch([
                        "--workspace", str(ws), "upgrade-zip",
                        "--zip", str(zip_p), "--allow-retire",
                    ])
                self.assertEqual(e_conf.exception.code, "UPGRADE_LOCAL_CONFLICT")
                self.assertIn("CLAUDE.md", e_conf.exception.details.get("conflicts", []))
                self.assertEqual(claude_p.read_bytes(), b"# Local custom CLAUDE\n")
            finally:
                claude_p.write_bytes(orig_claude)

            # Pending WAL intent blocks upgrade fail-closed
            hist_dir = ws / "novels" / "DEMO_NOVEL" / "history"
            hist_dir.mkdir(parents=True, exist_ok=True)
            intent_p = hist_dir / "intent_OP_TEST_01.json"
            intent_p.write_text("{}\n", encoding="utf-8")
            try:
                with self.assertRaises(cm.NWUError) as e_wal:
                    integrity._dispatch([
                        "--workspace", str(ws), "upgrade-zip",
                        "--zip", str(zip_p), "--allow-retire",
                    ])
                self.assertEqual(e_wal.exception.code, "UPGRADE_QUIESCENCE_BLOCKED")
                self.assertTrue(e_wal.exception.details.get("pending_wal_intents"))
            finally:
                if intent_p.exists():
                    intent_p.unlink()

            # Live helper lease blocks upgrade fail-closed
            lease_path = cm.get_os_lock_dir(ws) / "active_helpers.json"
            lease_path.write_text(
                json.dumps({"leases": [{"pid": os.getpid(), "role": "helper", "command": "test", "started_at": cm.utc_now_iso()}]}),
                encoding="utf-8",
            )
            try:
                with self.assertRaises(cm.NWUError) as e_lease:
                    integrity._dispatch(["--workspace", str(ws), "upgrade-zip", "--zip", str(zip_p), "--allow-retire"])
                self.assertEqual(e_lease.exception.code, "UPGRADE_QUIESCENCE_BLOCKED")
                self.assertTrue(e_lease.exception.details.get("live_helper_leases"))
            finally:
                if lease_path.exists():
                    lease_path.unlink()

            # Cleanly paused batch upgrades cleanly and refreshes _gemini_tasks/CORE_HYDRATION.zip when present
            (ws / "_gemini_tasks").mkdir()
            upg_res, _ = integrity._dispatch([
                "--workspace", str(ws), "upgrade-zip",
                "--zip", str(zip_p), "--allow-retire",
            ])
            self.assertEqual(upg_res["status"], "UPGRADED_VERIFIED")
            self.assertEqual(upg_res["novels_copied"], 0)
            self.assertTrue(upg_res["user_data_untouched"])
            self.assertTrue(upg_res["core_hydration_zip_refresh"]["refreshed"])
            self.assertEqual(upg_res["core_hydration_zip_refresh"]["rules_version"], 22)
            self.assertTrue((ws / "_gemini_tasks" / "CORE_HYDRATION.zip").is_file())
            self.assertEqual(ab_path.read_bytes(), pre_ab)
            self.assertEqual((ws / "novels" / "DEMO_NOVEL" / "KEEP_ME.txt").read_bytes(), pre_novel)
            self.assertEqual((ws / "user_config" / "USER_PREFERENCES.json").read_bytes(), pre_prefs)

    def test_drive_superseded_exclusion_and_stdlib_manifest_parity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_real = Path(os.path.realpath(tmp))
            ws = _copy_min_workspace(tmp_real)
            sup = ws / "workflow" / "_drive_superseded"
            sup.mkdir(parents=True, exist_ok=True)
            (sup / "old.py").write_text("# superseded\n", encoding="utf-8")
            tracked_main = cm.collect_tracked_core_files(ws)
            tracked_std = integrity._stdlib_collect_tracked_core_files(ws)
            self.assertEqual(tracked_main, tracked_std)
            self.assertFalse(any("_drive_superseded" in k for k in tracked_main))

    def test_skill_headers(self):
        for path in (NWU_ROOT/".agents/skills").glob("*/SKILL.md"):
            start,header,_ = path.read_text(encoding="utf8").split("---",2)
            self.assertFalse(start.strip())
            self.assertIn("name: "+path.parent.name,header.splitlines())
            self.assertRegex(header,r"(?m)^description: +\S")
            for line in header.splitlines():
                if line.strip():
                    self.assertRegex(line,r"^(?:[\w-]+:|#|\s)")

    def test_block1_doc_hygiene_and_skill_contract(self) -> None:
        agents_p = NWU_ROOT / "AGENTS.md"
        self.assertIn("workflow/stages/W1_SOURCE.md", agents_p.read_text(encoding="utf-8"))
        w1 = (NWU_ROOT / "workflow" / "stages" / "W1_SOURCE.md").read_text(encoding="utf-8")
        self.assertNotIn("bridge receipt", w1.lower())
        w6 = (NWU_ROOT / "workflow" / "stages" / "W6_LEARNING.md").read_text(encoding="utf-8")
        self.assertNotIn("shared/system_patches/.system.lock", w6)
        skill = (NWU_ROOT / "docs" / "GEMINI_TASK_USER_SKILL.md").read_text(encoding="utf-8")
        for tok in (
            "Variant A",
            "Variant B",
            "application/octet-stream",
            "integrity core-hydration-zip",
            "integrity upgrade-zip",
            "without unpacking directly into Drive",
        ):
            self.assertIn(tok, skill)

    def test_split_source_encodings_prologue_staleness_and_data_loss_guards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_real = Path(os.path.realpath(tmp))
            ws = _copy_min_workspace(tmp_real)
            nd = ws / "novels" / "SPLIT_N"
            batch._dispatch(["--workspace", str(ws), "init-novel", "--novel", "SPLIT_N", "--primary-genre", "xianxia_cultivation"])
            ch_blocks = [f"第{i}章 测试标题{i}\n" + ("正文内容测试。" * 40) + "\n" for i in range(1, 7)]
            raw_text = "\n".join(ch_blocks)
            corr_dir = nd / "SOURCE" / "CORRECTED"
            corr_dir.mkdir(parents=True, exist_ok=True)

            for enc_name, enc_py in (("utf-8-sig", "utf-8-sig"), ("gb18030", "gb18030"), ("utf-16-bom", "utf-16")):
                src_p = corr_dir / f"src_{enc_name}.txt"
                src_p.write_bytes(raw_text.encode(enc_py))
                out_dir = corr_dir / f"parts_{enc_name}"
                res, _ = batch._dispatch([
                    "--workspace", str(ws), "split-source",
                    "--source", str(src_p),
                    "--out-dir", str(out_dir),
                    "--chapters-per-part", "2",
                    "--max-part-mb", "8.0",
                ])
                self.assertEqual(res["status"], "OK")
                self.assertEqual(len(res["parts"]), 3)
                # Freshness check-only -> FRESH
                chk, _ = batch._dispatch([
                    "--workspace", str(ws), "split-source",
                    "--source", str(src_p),
                    "--out-dir", str(out_dir),
                    "--chapters-per-part", "2",
                    "--check-only",
                ])
                self.assertEqual(chk["status"], "FRESH")
                # Exact range slice preserves chapter ordinals & BOM/encoding and reports exclusions
                rng_out = corr_dir / f"range_{enc_name}.txt"
                rng_res, _ = batch._dispatch([
                    "--workspace", str(ws), "split-source",
                    "--source", str(src_p),
                    "--range", "3-4",
                    "--out", str(rng_out),
                ])
                self.assertEqual(rng_res["chapter_count"], 2)
                self.assertEqual(rng_res["excluded_chapters"], 4)
                self.assertGreater(rng_res["excluded_bytes"], 0)
                dec = rng_out.read_bytes().decode(enc_py)
                self.assertIn("第3章", dec)
                self.assertIn("第4章", dec)
                self.assertNotIn("第2章", dec)
                # Mutate source -> STALE
                src_p.write_bytes((raw_text + "\n第7章 新章\n新增。\n").encode(enc_py))
                chk_stale, _ = batch._dispatch([
                    "--workspace", str(ws), "split-source",
                    "--source", str(src_p),
                    "--out-dir", str(out_dir),
                    "--chapters-per-part", "2",
                    "--check-only",
                ])
                self.assertEqual(chk_stale["status"], "STALE")

            # Prologue/preamble preservation: Mode B keeps prologue in part_001 (0 bytes lost); Mode A reports excluded_preamble_bytes
            prologue = "楔子 序幕\n这是序章内容。\n\n"
            pro_raw = (prologue + raw_text).encode("utf-8")
            pro_src = corr_dir / "src_prologue.txt"
            pro_src.write_bytes(pro_raw)
            pro_dir = corr_dir / "parts_prologue"
            pro_res, _ = batch._dispatch([
                "--workspace", str(ws), "split-source",
                "--source", str(pro_src),
                "--out-dir", str(pro_dir),
                "--chapters-per-part", "3",
            ])
            self.assertEqual(pro_res["status"], "OK")
            joined_parts = b"".join((pro_dir / p["filename"]).read_bytes() for p in pro_res["parts"])
            self.assertEqual(joined_parts, pro_raw)
            pro_rng_out = corr_dir / "range_prologue.txt"
            pro_rng, _ = batch._dispatch([
                "--workspace", str(ws), "split-source",
                "--source", str(pro_src),
                "--range", "2-3",
                "--out", str(pro_rng_out),
            ])
            self.assertEqual(pro_rng["excluded_preamble_bytes"], len(prologue.encode("utf-8")))
            self.assertNotIn("楔子 序幕", pro_rng_out.read_text(encoding="utf-8"))

            # T1-F01 & T1-F03: truncated manifest (parts:[]) -> STALE; user-edited stale part is preserved while unedited stale part is cleaned
            sp_src = corr_dir / "src_guard.txt"
            sp_src.write_text(raw_text, encoding="utf-8")
            sp_dir = corr_dir / "split_qa"
            batch._dispatch(["--workspace", str(ws), "split-source", "--source", str(sp_src), "--out-dir", str(sp_dir), "--chapters-per-part", "1"])
            sp_man = sp_dir / "source_parts_manifest.json"
            mdoc = json.loads(sp_man.read_text(encoding="utf-8"))
            mdoc["parts"] = []
            sp_man.write_text(json.dumps(mdoc, indent=2) + "\n", encoding="utf-8")
            chk_trunc, _ = batch._dispatch(["--workspace", str(ws), "split-source", "--source", str(sp_src), "--out-dir", str(sp_dir), "--chapters-per-part", "1", "--check-only"])
            self.assertEqual(chk_trunc["status"], "STALE")

            batch._dispatch(["--workspace", str(ws), "split-source", "--source", str(sp_src), "--out-dir", str(sp_dir), "--chapters-per-part", "1"])
            p1_path = sp_dir / "part_001_O0001_0001_C0001_0001.txt"
            p2_path = sp_dir / "part_002_O0002_0002_C0002_0002.txt"
            self.assertTrue(p1_path.is_file())
            self.assertTrue(p2_path.is_file())
            p2_path.write_text("USER EDITED", encoding="utf-8")
            batch._dispatch(["--workspace", str(ws), "split-source", "--source", str(sp_src), "--out-dir", str(sp_dir), "--chapters-per-part", "2"])
            self.assertFalse(p1_path.exists())
            self.assertTrue(p2_path.is_file())
            self.assertEqual(p2_path.read_text(encoding="utf-8"), "USER EDITED")

            # Protected-path guard: cannot write into SOURCE/ORIGINAL/ or overwrite --source in place
            orig = nd / "SOURCE" / "ORIGINAL" / "orig.txt"
            orig.parent.mkdir(parents=True, exist_ok=True)
            orig.write_text(raw_text, encoding="utf-8")
            with self.assertRaises(cm.NWUError) as e_prot:
                batch._dispatch([
                    "--workspace", str(ws), "split-source",
                    "--source", str(orig),
                    "--range", "1-2",
                    "--out", str(nd / "SOURCE" / "ORIGINAL" / "overwrite.txt"),
                ])
            self.assertEqual(e_prot.exception.code, "FORBIDDEN_OUTPUT_PATH")
            with self.assertRaises(cm.NWUError) as e_inplace:
                batch._dispatch([
                    "--workspace", str(ws), "split-source",
                    "--source", str(sp_src),
                    "--range", "1-2",
                    "--out", str(sp_src),
                ])
            self.assertEqual(e_inplace.exception.code, "INPLACE_OVERWRITE_FORBIDDEN")

            # 0 batches opened
            self.assertFalse(list((nd/"batches").glob("*/BATCH_STATE.json")))

    def test_core_hydration_zip_integrity_and_anti_mixed_generation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_real = Path(os.path.realpath(tmp))
            ws_src = _copy_min_workspace(tmp_real)
            _sv, _sv_sha, live_entries, tr_cnt, extra_cnt = integrity.collect_core_hydration_files(ws_src)
            self.assertEqual(set(live_entries), set(_sv["tracked_files"]) | {"shared/system_patches/SYSTEM_VERSIONS.json"})
            self.assertEqual((tr_cnt, extra_cnt), (len(_sv["tracked_files"]), 1))

            # Plant non-Core and excluded files/directories to prove exclusion
            (ws_src / "personal.md").write_text("private", encoding="utf-8")
            (ws_src / "_drive_superseded").mkdir(parents=True, exist_ok=True)
            (ws_src / "_drive_superseded" / "old.txt").write_text("old", encoding="utf-8")
            (ws_src / "novels" / "PRIVATE_STORY").mkdir(parents=True, exist_ok=True)
            (ws_src / "novels" / "PRIVATE_STORY" / "secret.txt").write_text("secret", encoding="utf-8")

            self.assertFalse(integrity._cache_path_allowed("Workspace.JSON"))
            backup = ws_src / "previous.zip"
            backup.write_bytes(b"retained")
            with self.assertRaises(cm.NWUError) as collision:
                integrity.build_core_hydration_zip(ws_src, backup)
            self.assertEqual(collision.exception.code, "OUTPUT_ALREADY_EXISTS")
            self.assertEqual(backup.read_bytes(), b"retained")

            zip_out = ws_src / "_gemini_tasks" / "CORE_HYDRATION.zip"
            build_res, _ = integrity._dispatch([
                "--workspace", str(ws_src),
                "core-hydration-zip", "--action", "build",
                "--zip", str(zip_out),
            ])
            self.assertEqual(build_res["total_files"], len(live_entries))
            self.assertTrue(zip_out.is_file())
            with zipfile.ZipFile(zip_out, "r") as zf:
                names = zf.namelist()
                self.assertEqual(
                    set(names),
                    set(_sv["tracked_files"]) | {"shared/system_patches/SYSTEM_VERSIONS.json", "_CORE_HYDRATION_META.json"},
                )
                self.assertFalse(any("_gemini_tasks/" in n or "_drive_superseded/" in n or n.startswith("user_config/") for n in names))
                self.assertFalse(any(n.startswith("novels/") and not n.startswith("novels/_template/") for n in names))
                self.assertNotIn("WORKSPACE.json", names)
                self.assertNotIn("personal.md", names)

            # Extract into clean sandbox with live SYSTEM_VERSIONS.json parity (Point-1)
            sandbox = tmp_real / "sandbox"
            sandbox.mkdir(parents=True, exist_ok=True)
            live_sv = ws_src / "shared" / "system_patches" / "SYSTEM_VERSIONS.json"
            ext_res, _ = integrity._dispatch([
                "core-hydration-zip", "--action", "extract",
                "--zip", str(zip_out),
                "--target-dir", str(sandbox),
                "--live-system-versions", str(live_sv),
            ])
            self.assertEqual(ext_res["status"], "OK")
            self.assertEqual(ext_res["extracted_files"], len(live_entries))
            self.assertFalse((sandbox / "WORKSPACE.json").exists())
            shutil.copy2(ws_src / "WORKSPACE.json", sandbox / "WORKSPACE.json")

            # Point-2 check-live-manifest passes
            chk_res, _ = integrity._dispatch([
                "--workspace", str(sandbox),
                "core-hydration-zip", "--action", "check-live-manifest",
                "--live-system-versions", str(live_sv),
            ])
            self.assertEqual(chk_res["status"], "MATCH")

            # Non-empty target dir fails closed without overwriting existing files
            with self.assertRaises(cm.NWUError) as busy:
                integrity.extract_core_hydration_zip(zip_out, sandbox, live_system_versions_path=live_sv)
            self.assertEqual(busy.exception.code, "CORE_ZIP_TARGET_NOT_EMPTY")

            # Rogue extra member rejected before touching target dir
            rogue = tmp_real / "extra.zip"
            shutil.copy2(zip_out, rogue)
            with zipfile.ZipFile(rogue, "a") as zf:
                zf.writestr("rogue.py", b"unexpected")
            untouched = tmp_real / "untouched"
            with self.assertRaises(cm.NWUError) as extra:
                integrity.extract_core_hydration_zip(rogue, untouched, live_system_versions_path=live_sv)
            self.assertEqual(extra.exception.code, "CORE_ZIP_INCOMPLETE_OR_DRIFT")
            self.assertFalse(untouched.exists())

            # Same-version tampered file content rejected fail-closed
            tampered = tmp_real / "tampered_same_ver.zip"
            with zipfile.ZipFile(zip_out, "r") as src, zipfile.ZipFile(tampered, "w", compression=zipfile.ZIP_DEFLATED) as dst:
                for name in src.namelist():
                    dst.writestr(name, b"# tampered same version\n" if name == "CLAUDE.md" else src.read(name))
            with self.assertRaises(cm.NWUError) as e_tamp:
                integrity.extract_core_hydration_zip(tampered, untouched, live_system_versions_path=live_sv)
            self.assertEqual(e_tamp.exception.code, "CORE_ZIP_INCOMPLETE_OR_DRIFT")
            self.assertFalse(untouched.exists())

            # Corrupt metadata object rejected before touching target dir
            malformed = tmp_real / "metadata.zip"
            with zipfile.ZipFile(zip_out, "r") as src, zipfile.ZipFile(malformed, "w") as dst:
                for name in src.namelist():
                    dst.writestr(name, b"[]" if name == "_CORE_HYDRATION_META.json" else src.read(name))
            with self.assertRaises(cm.NWUError) as bad_meta:
                integrity.extract_core_hydration_zip(malformed, untouched, live_system_versions_path=live_sv)
            self.assertEqual(bad_meta.exception.code, "CORE_ZIP_CORRUPT")
            self.assertFalse(untouched.exists())

            # Post-extraction runtime drift detected by check-live-manifest
            runtime = sandbox / "nwu.py"
            original = runtime.read_bytes()
            runtime.write_bytes(original + b"# drift")
            with self.assertRaises(cm.NWUError) as e_drift:
                integrity._dispatch([
                    "--workspace", str(sandbox),
                    "core-hydration-zip", "--action", "check-live-manifest",
                    "--live-system-versions", str(live_sv),
                ])
            self.assertEqual(e_drift.exception.code, "SYSTEM_MANIFEST_DRIFT")
            runtime.write_bytes(original)

            # diagnose OK inside fresh hydrated sandbox
            diag = subprocess.run(
                [sys.executable, "-B", str(sandbox / "nwu.py"), "diagnose", "--workspace", str(sandbox), "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(diag.returncode, 0, diag.stderr)
            self.assertEqual(json.loads(diag.stdout)["status"], "OK")

            # Point-1 & Point-2 fail closed on drifted live manifest (both version bump and same-version content drift)
            drifted_sv = tmp_real / "drifted_sv.json"
            sv_obj = json.loads(live_sv.read_text(encoding="utf-8"))
            sv_obj["rules_version"] = int(sv_obj["rules_version"]) + 99
            drifted_sv.write_text(json.dumps(sv_obj, indent=2) + "\n", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as e_p1:
                integrity._dispatch([
                    "core-hydration-zip", "--action", "extract",
                    "--zip", str(zip_out),
                    "--target-dir", str(tmp_real / "sb2"),
                    "--live-system-versions", str(drifted_sv),
                ])
            self.assertEqual(e_p1.exception.code, "MIXED_GENERATION_CACHE_STALE")
            with self.assertRaises(cm.NWUError) as e_p2:
                integrity._dispatch([
                    "--workspace", str(sandbox),
                    "core-hydration-zip", "--action", "check-live-manifest",
                    "--live-system-versions", str(drifted_sv),
                ])
            self.assertEqual(e_p2.exception.code, "MIXED_GENERATION_DRIFT")

            # Path traversal zip rejected
            bad_zip = tmp_real / "evil.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.writestr("../escape.txt", "boom")
                zf.writestr("shared/system_patches/SYSTEM_VERSIONS.json", live_sv.read_bytes())
            with self.assertRaises(cm.NWUError) as e_trav:
                integrity._dispatch([
                    "core-hydration-zip", "--action", "extract",
                    "--zip", str(bad_zip),
                    "--target-dir", str(tmp_real / "sb3"),
                    "--live-system-versions", str(live_sv),
                ])
            self.assertEqual(e_trav.exception.code, "CORE_ZIP_UNSAFE_PATH")

            # T1-F02: Case-insensitive duplicate ZIP member rejected on Windows
            case_zip = tmp_real / "case_collision.zip"
            with zipfile.ZipFile(case_zip, "w") as zf:
                zf.writestr("A.txt", "1")
                zf.writestr("a.txt", "2")
                zf.writestr("shared/system_patches/SYSTEM_VERSIONS.json", live_sv.read_bytes())
            with self.assertRaises(cm.NWUError) as e_cc:
                integrity._dispatch([
                    "core-hydration-zip", "--action", "extract",
                    "--zip", str(case_zip),
                    "--target-dir", str(tmp_real / "sb_cc"),
                    "--live-system-versions", str(live_sv),
                ])
            self.assertEqual(e_cc.exception.code, "CORE_ZIP_DUPLICATE_MEMBER")

            # PC-only zero impact: maybe_refresh_core_hydration_zip does NOT create _gemini_tasks/
            self.assertFalse((sandbox / "_gemini_tasks").exists())
            r_skip = integrity.maybe_refresh_core_hydration_zip(sandbox)
            self.assertFalse(r_skip["refreshed"])
            self.assertEqual(r_skip["reason"], "pc_only_no_gemini_tasks_dir")
            self.assertFalse((sandbox / "_gemini_tasks").exists())
            # When _gemini_tasks/ exists -> refreshes ZIP non-fatally
            (sandbox / "_gemini_tasks").mkdir()
            r_ref = integrity.maybe_refresh_core_hydration_zip(sandbox)
            self.assertTrue(r_ref["refreshed"])
            self.assertTrue((sandbox / "_gemini_tasks" / "CORE_HYDRATION.zip").is_file())

    def test_current_w2_delivery_reduce_staging_and_w4_slice_guards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_real = Path(os.path.realpath(tmp))
            ws = _copy_min_workspace(tmp_real)
            nd = ws / "novels" / "FLOW_N"
            batch._dispatch(["--workspace", str(ws), "init-novel", "--novel", "FLOW_N", "--primary-genre", "xianxia_cultivation"])
            batch._dispatch(["--workspace", str(ws), "start", "--novel", "FLOW_N", "--range", "1-2", "--w3-lane", "external_tbl"])
            bd = nd / "batches" / "C1_2"
            stg = bd / "staging"
            stg.mkdir(parents=True, exist_ok=True)

            src = nd / "SOURCE" / "ORIGINAL" / "src.txt"
            src.write_text("第1章 开端\n\n星核出现于此。\n\n第2章 继续\n\n第二章正文。\n", encoding="utf-8", newline="\n")
            batch._dispatch(["--workspace", str(ws), "check-source", "--novel", "FLOW_N", "--batch", "C1_2", "--source", str(src), "--build-map"])

            # reduce-staging: rejects non-dict rows; surfaces W2 conflicts/unknown ops without silent drop; refuses overwrite
            bad_item = stg / "bad_item.jsonl"
            bad_item.write_text('["not_a_dict"]\n', encoding="utf-8")
            with self.assertRaises(cm.NWUError) as e_item:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging",
                    "--novel", "FLOW_N", "--batch", "C1_2", "--stage", "w2",
                    "--inputs", str(bad_item), "--out", str(stg / "bad_out.jsonl"),
                ])
            self.assertEqual(e_item.exception.code, "INVALID_ITEM")

            w2_in = stg / "w2_in.jsonl"
            w2_in.write_text(
                "\n".join([
                    json.dumps({"op": "new_term", "term_cn": "星核", "proposed_target": "Tinh Hạch"}),
                    json.dumps({"op": "master_adjustment", "term_cn": "星核", "proposed_target": "Hạch Sao"}),
                    json.dumps({"op": "unknown_op", "term_cn": "玄门"}),
                ]) + "\n",
                encoding="utf-8",
            )
            w2_chk, _ = batch._dispatch([
                "--workspace", str(ws), "reduce-staging",
                "--novel", "FLOW_N", "--batch", "C1_2", "--stage", "w2",
                "--inputs", str(w2_in), "--check-only",
            ])
            self.assertFalse(w2_chk["written"])
            self.assertEqual(w2_chk["items"], 3)
            issues = w2_chk["resolve_first"]
            self.assertEqual([x.get("missing") for x in issues if "missing" in x], [["canonical_id"]])
            self.assertIn({"source": "星核", "alternatives": ["Tinh Hạch", "Hạch Sao"]}, issues)
            self.assertEqual([x["unknown"]["op"] for x in issues if "unknown" in x], ["unknown_op"])

            w2_out = stg / "w2_reduced.jsonl"
            w2_res, _ = batch._dispatch([
                "--workspace", str(ws), "reduce-staging",
                "--novel", "FLOW_N", "--batch", "C1_2", "--stage", "w2",
                "--inputs", str(w2_in), "--out", str(w2_out),
            ])
            self.assertTrue(w2_res["written"])
            self.assertEqual(w2_res["resolve_first"], issues)
            reduced_rows = [json.loads(ln) for ln in w2_out.read_text(encoding="utf-8").splitlines() if ln.strip()]
            self.assertEqual(reduced_rows[1]["op"], "adjust_master")
            # create_only=True prevents silent overwrite of existing staging output
            with self.assertRaises(cm.NWUError) as e_overwrite:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging",
                    "--novel", "FLOW_N", "--batch", "C1_2", "--stage", "w2",
                    "--inputs", str(w2_in), "--out", str(w2_out),
                ])
            self.assertEqual(e_overwrite.exception.code, "ATOMIC_WRITE_ERROR")

            # Current project-w2-delivery + verify-w2-delivery (no delivery receipt) + honest app_import status
            ddir = bd / "deliveries" / "DEL_TBL_01"
            proj_res, _ = integrity._dispatch([
                "--workspace", str(ws), "project-w2-delivery",
                "--novel", "FLOW_N", "--batch", "C1_2",
                "--out-dir", str(ddir),
            ])
            self.assertEqual(proj_res["adapter_id"], "tbl")
            self.assertEqual(proj_res["external_gui_status"], "App import unverified")

            ver_res, _ = integrity._dispatch([
                "--workspace", str(ws), "verify-w2-delivery",
                "--novel", "FLOW_N", "--batch", "C1_2",
                "--out-dir", str(ddir),
                "--out-zip", str(bd / "deliveries" / "DEL_TBL_01.zip"),
            ])
            self.assertEqual(ver_res["delivery_id"], "DEL_TBL_01")
            self.assertEqual(ver_res["app_import"], "unverified")
            self.assertEqual(sorted(ver_res["files"]), ["BATCH_GLOSSARY.json", "SOURCE_CLEAN.txt", "STYLE.yaml"])
            bs = json.loads((bd / "BATCH_STATE.json").read_text(encoding="utf-8"))
            self.assertEqual(bs.get("delivery_id"), "DEL_TBL_01")
            self.assertEqual(bs.get("stage"), "W3")

            # Tampered delivery file blocks intake-raw0 fail-closed
            cand_raw0 = stg / "raw0_in.txt"
            cand_raw0.write_text(
                "Chương 1: Khởi đầu\n\nTinh Hạch xuất hiện tại đây một cách rõ ràng và đầy đủ chi tiết.\n\n"
                "Chương 2: Tiếp tục\n\nNội dung chương hai kể tiếp diễn biến câu chuyện rất tự nhiên.\n",
                encoding="utf-8",
                newline="\n",
            )
            style_p = ddir / "STYLE.yaml"
            orig_style = style_p.read_bytes()
            style_p.write_bytes(orig_style + b"  - tampered\n")
            try:
                with self.assertRaises(cm.NWUError) as e_del:
                    integrity._dispatch([
                        "--workspace", str(ws), "intake-raw0",
                        "--novel", "FLOW_N", "--batch", "C1_2",
                        "--delivery-id", "DEL_TBL_01",
                        "--raw0", str(cand_raw0),
                    ])
                self.assertEqual(e_del.exception.code, "DELIVERY_CHANGED")
            finally:
                style_p.write_bytes(orig_style)

            # Clean intake-raw0 binds RAW0.txt without mutating/creating Reader_CURRENT.txt
            raw_res, _ = integrity._dispatch([
                "--workspace", str(ws), "intake-raw0",
                "--novel", "FLOW_N", "--batch", "C1_2",
                "--delivery-id", "DEL_TBL_01",
                "--raw0", str(cand_raw0),
            ])
            self.assertTrue(raw_res["reader_unchanged"])
            self.assertTrue((bd / "RAW0.txt").is_file())
            self.assertFalse((bd / "Reader_CURRENT.txt").exists())

            # slice-window w4-semantic requires active staging/W4.txt draft (begin-w4); retired w4-blind-vi rejected
            with self.assertRaises(cm.NWUError) as e_nodraft:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window",
                    "--novel", "FLOW_N", "--batch", "C1_2",
                    "--mode", "w4-semantic", "--chapters", "1-2",
                    "--out-dir", str(stg / "w4_before_begin"),
                ])
            self.assertEqual(e_nodraft.exception.code, "NO_W4_DRAFT")

            batch._dispatch(["--workspace", str(ws), "begin-w4", "--novel", "FLOW_N", "--batch", "C1_2"])
            self.assertTrue((stg / "W4.txt").is_file())
            self.assertFalse((bd / "Reader_CURRENT.txt").exists())

            sl_w4, _ = batch._dispatch([
                "--workspace", str(ws), "slice-window",
                "--novel", "FLOW_N", "--batch", "C1_2",
                "--mode", "w4-semantic", "--chapters", "1-2",
                "--out-dir", str(stg / "w4_sl_ok"),
            ])
            w4_pack = json.loads(Path(sl_w4["out"]).read_text(encoding="utf-8"))
            self.assertEqual(sorted(w4_pack["chapters"].keys()), ["1", "2"])
            self.assertIn("target", w4_pack["chapters"]["1"])
            self.assertIn("source", w4_pack["chapters"]["1"])

            sl_w2, _ = batch._dispatch([
                "--workspace", str(ws), "slice-window",
                "--novel", "FLOW_N", "--batch", "C1_2",
                "--mode", "w2-source", "--chapters", "1-2",
                "--out-dir", str(stg / "w2_sl_ok"),
            ])
            w2_pack = json.loads(Path(sl_w2["out"]).read_text(encoding="utf-8"))
            self.assertNotIn("target", w2_pack["chapters"]["1"])

            with self.assertRaises(cm.NWUError) as e_oob:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window",
                    "--novel", "FLOW_N", "--batch", "C1_2",
                    "--mode", "w4-semantic", "--chapters", "1-3",
                    "--out-dir", str(stg / "w4_sl_oob"),
                ])
            self.assertEqual(e_oob.exception.code, "CHAPTER_NOT_IN_BATCH")

            with self.assertRaises(cm.NWUError) as e_retired_mode:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window",
                    "--novel", "FLOW_N", "--batch", "C1_2",
                    "--mode", "w4-blind-vi", "--chapters", "1-2",
                    "--out-dir", str(stg / "w4_sl_retired"),
                ])
            self.assertEqual(e_retired_mode.exception.code, "CLI_USAGE_ERROR")


if __name__ == "__main__":
    unittest.main()
