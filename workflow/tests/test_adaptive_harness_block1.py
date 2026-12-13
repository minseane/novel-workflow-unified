"""Block 1 Adaptive Harness tests: crash-safe upgrade-zip, seeded_from quiescence, aliases, Drive hygiene & CEO Delta docs."""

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
from workflow.helpers import batch, export, integrity, tool_obligations


def _copy_min_workspace(tmp: Path) -> Path:
    ws = tmp / "ws"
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
        "pyproject.toml",
    ):
        src = NWU_ROOT / rel
        if src.is_file():
            shutil.copy2(src, ws / rel)
    for drel in (".agents", "capabilities", "presets", "workflow", "novels/_template", "docs"):
        src_d = NWU_ROOT / drel
        if src_d.is_dir():
            shutil.copytree(
                src_d,
                ws / drel,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".tmp.*"),
            )
    sp = ws / "shared" / "system_patches"
    for sub in ("pending", "backups", "applied"):
        (sp / sub).mkdir(parents=True, exist_ok=True)
    (sp / "CHANGELOG.jsonl").write_text("", encoding="utf-8")
    # Seed a private novel + user_config to prove 0 bytes touched
    nd = ws / "novels" / "DEMO_NOVEL"
    nd.mkdir(parents=True, exist_ok=True)
    ab_tpl = json.loads((NWU_ROOT / "novels" / "_template" / "ACTIVE_BATCHES.json").read_text(encoding="utf-8"))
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
    """Build a valid Release ZIP that updates 1 Core file + 1 docs/* file, adds 1 Core file, and removes 1 obsolete Core file."""
    tracked = cm.collect_tracked_core_files(ws)
    # Add an obsolete file in ws first so upgrade removes it
    obs_rel = "presets/genres/_obsolete_test_preset.md"
    (ws / obs_rel).write_text("# Obsolete preset\n", encoding="utf-8")
    # Re-seal ws SYSTEM_VERSIONS.json with obsolete file included
    tracked_pre = cm.collect_tracked_core_files(ws)
    sv_pre = {
        "schema_version": 1,
        "release_version": "1.6.0",
        "rules_version": 21,
        "core_manifest_sha256": cm.compute_core_manifest_sha(tracked_pre),
        "tracked_files": tracked_pre,
    }
    (ws / "shared" / "system_patches" / "SYSTEM_VERSIONS.json").write_text(
        json.dumps(sv_pre, indent=2) + "\n", encoding="utf-8"
    )

    # Construct incoming payloads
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

    inc_sv = {
        "schema_version": 1,
        "release_version": "1.6.1",
        "rules_version": 22,
        "core_manifest_sha256": cm.compute_core_manifest_sha(inc_tracked),
        "tracked_files": dict(sorted(inc_tracked.items())),
    }
    sv_bytes = (json.dumps(inc_sv, indent=2) + "\n").encode("utf-8")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in sorted(inc_tracked):
            if rel == upd_rel:
                zf.writestr(f"NWU-1.6.1/{rel}", upd_bytes)
            elif rel == add_rel:
                zf.writestr(f"NWU-1.6.1/{rel}", add_bytes)
            else:
                zf.writestr(f"NWU-1.6.1/{rel}", (ws / rel).read_bytes())
        zf.writestr(f"NWU-1.6.1/{doc_rel}", doc_bytes)
        zf.writestr("NWU-1.6.1/shared/system_patches/SYSTEM_VERSIONS.json", sv_bytes)

    return {
        "pre_manifest_sha": sv_pre["core_manifest_sha256"],
        "post_manifest_sha": inc_sv["core_manifest_sha256"],
        "obs_rel": obs_rel,
        "upd_rel": upd_rel,
        "add_rel": add_rel,
        "doc_rel": doc_rel,
    }


class TestAdaptiveHarnessBlock1(unittest.TestCase):
    def test_upgrade_zip_crash_rollback_and_finalize_and_emergency_stdlib(self) -> None:
        for stage, expected_status in (
            ("after_added", "RECOVERED_ROLLED_BACK"),
            ("before_sv", "RECOVERED_ROLLED_BACK"),
            ("before_journal_unlink", "RECOVERED_FINALIZED"),
        ):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as tmp:
                ws = _copy_min_workspace(Path(tmp))
                zip_p = Path(tmp) / "release.zip"
                info = _build_upgrade_zip(ws, zip_p)
                pre_novel = (ws / "novels" / "DEMO_NOVEL" / "KEEP_ME.txt").read_bytes()
                pre_prefs = (ws / "user_config" / "USER_PREFERENCES.json").read_bytes()
                pre_doc = (ws / info["doc_rel"]).read_bytes()
                pre_sv = (ws / "shared" / "system_patches" / "SYSTEM_VERSIONS.json").read_bytes()

                env = os.environ.copy()
                env["NWU_TEST_MODE"] = "1"
                env["NWU_TEST_UPGRADE_CRASH_STAGE"] = stage
                env["PYTHONDONTWRITEBYTECODE"] = "1"
                proc = subprocess.run(
                    [sys.executable, "-B", str(ws / "workflow" / "helpers" / "integrity.py"),
                     "--workspace", str(ws), "upgrade-zip", "--zip", str(zip_p), "--json"],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc.returncode, 99)

                jpath = ws / "shared" / "system_patches" / "pending" / ".tier3_swap_journal.json"
                self.assertTrue(jpath.is_file())
                jdoc = json.loads(jpath.read_text(encoding="utf-8"))
                self.assertEqual(jdoc["kind"], "upgrade_zip")
                pid = jdoc["patch_id"]

                # diagnose reports tier3_recovery_pending + TIER3_SWAP_JOURNAL_PENDING
                diag = subprocess.run(
                    [sys.executable, "-B", str(ws / "nwu.py"), "diagnose", "--workspace", str(ws), "--json"],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(diag.returncode, 0, diag.stderr)
                diag_doc = json.loads(diag.stdout)
                self.assertTrue(diag_doc["tier3_recovery_pending"])
                self.assertIn("TIER3_SWAP_JOURNAL_PENDING", diag_doc["issues"])

                # Normal upgrade-zip fails closed while journal pending
                blocked = subprocess.run(
                    [sys.executable, "-B", str(ws / "workflow" / "helpers" / "integrity.py"),
                     "--workspace", str(ws), "upgrade-zip", "--zip", str(zip_p), "--json"],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(blocked.returncode, cm.EXIT_LOCK_BUSY)

                # Recover via normal system-recover (and test stdlib emergency path on before_sv)
                if stage == "before_sv":
                    rec = integrity._emergency_stdlib_system_recover(
                        ["system-recover", "--workspace", str(ws), "--patch-id", pid]
                    )
                else:
                    rec, _ = integrity._dispatch(
                        ["--workspace", str(ws), "system-recover", "--patch-id", pid]
                    )
                self.assertEqual(rec["status"], expected_status)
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

    def test_upgrade_zip_blocked_by_live_helper_lease(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_min_workspace(Path(tmp))
            zip_p = Path(tmp) / "release.zip"
            _build_upgrade_zip(ws, zip_p)
            # Register a live helper lease in OS-local lock dir
            lease_path = cm.get_os_lock_dir(ws) / "active_helpers.json"
            lease_path.write_text(
                json.dumps({"leases": [{"pid": os.getpid(), "role": "helper", "command": "test", "started_at": cm.utc_now_iso()}]}),
                encoding="utf-8",
            )
            try:
                with self.assertRaises(cm.NWUError) as ctx:
                    integrity._dispatch(["--workspace", str(ws), "upgrade-zip", "--zip", str(zip_p)])
                self.assertEqual(ctx.exception.code, "UPGRADE_QUIESCENCE_BLOCKED")
                self.assertTrue(ctx.exception.details.get("live_helper_leases"))
            finally:
                if lease_path.exists():
                    lease_path.unlink()

    def test_tool_obligations_new_aliases_and_drive_superseded_exclusion(self) -> None:
        self.assertEqual(tool_obligations.normalize_tool_id("gemini-tasks"), "gemini-tasks")
        self.assertEqual(tool_obligations.normalize_tool_id("gemini_tasks"), "gemini-tasks")
        self.assertEqual(tool_obligations.normalize_tool_id("google-gemini-tasks"), "gemini-tasks")
        self.assertEqual(tool_obligations.normalize_tool_id("antigravity-remote-control"), "antigravity-remote-control")
        self.assertEqual(tool_obligations.normalize_tool_id("remote-control"), "antigravity-remote-control")
        self.assertEqual(tool_obligations.normalize_tool_id("agy-remote"), "antigravity-remote-control")

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_min_workspace(Path(tmp))
            sup = ws / "workflow" / "_drive_superseded"
            sup.mkdir(parents=True, exist_ok=True)
            (sup / "old.py").write_text("# superseded\n", encoding="utf-8")
            tracked_main = cm.collect_tracked_core_files(ws)
            tracked_std = integrity._stdlib_collect_tracked_core_files(ws)
            self.assertEqual(tracked_main, tracked_std)
            self.assertFalse(any("_drive_superseded" in k for k in tracked_main))

    def test_block1_doc_drifts_fixed_and_ceo_delta_present(self) -> None:
        agents_p = NWU_ROOT / "AGENTS.md"
        self.assertLessEqual(agents_p.stat().st_size, 24000)
        w1 = (NWU_ROOT / "workflow" / "stages" / "W1_SOURCE.md").read_text(encoding="utf-8")
        self.assertNotIn("bridge receipt", w1.lower())
        self.assertIn("Antigravity và Gemini", w1)
        w6 = (NWU_ROOT / "workflow" / "stages" / "W6_LEARNING.md").read_text(encoding="utf-8")
        self.assertNotIn("shared/system_patches/.system.lock", w6)
        self.assertIn("effective_config.seeded_from", w6)
        skill = (NWU_ROOT / "docs" / "GEMINI_TASK_USER_SKILL.md").read_text(encoding="utf-8")
        for tok in ("Variant A", "Variant B", "application/octet-stream", "_drive_superseded/", "NEVER trust `readOnly`"):
            self.assertIn(tok, skill)
        readme = (NWU_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Mobile-Only", readme)

    def test_r10_code_fixes_c04_c06_c07_c08_and_retired_prefs(self) -> None:
        # C-08: retired preference keys stripped even on corrupt-date fallback
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_min_workspace(Path(tmp))
            prefs_p = ws / "user_config" / "USER_PREFERENCES.json"
            prefs_p.write_text(
                json.dumps({
                    "schema_version": 1,
                    "adaptive_level": "veteran",
                    "guidance_level": "beginner",
                    "lang_proficiency": "basic",
                    "last_update_check_utc": "NOT_A_DATE",
                }),
                encoding="utf-8",
            )
            loaded = cm.load_user_preferences(ws)
            self.assertNotIn("adaptive_level", loaded)
            self.assertNotIn("guidance_level", loaded)
            self.assertEqual(loaded["lang_proficiency"], "basic")
            rem = cm.check_offline_update_reminder(ws)
            self.assertIn("should_remind", rem)
            self.assertNotIn("adaptive_level", rem)
            self.assertNotIn("guidance_level", rem)
            # Corrupt field triggers except NWUError fallback in check_offline_update_reminder — must STILL exclude retired keys
            prefs_p.write_text(
                json.dumps({
                    "schema_version": 1,
                    "adaptive_level": "veteran",
                    "guidance_level": "beginner",
                    "lang_proficiency": 999,
                    "last_update_reminder_at": "2020-01-01",
                }),
                encoding="utf-8",
            )
            rem_fb = cm.check_offline_update_reminder(ws)
            self.assertIn("should_remind", rem_fb)
            prefs_after_fb = json.loads(prefs_p.read_text(encoding="utf-8"))
            self.assertNotIn("adaptive_level", prefs_after_fb)
            self.assertNotIn("guidance_level", prefs_after_fb)
            with self.assertRaises((SystemExit, cm.NWUError)):
                batch._dispatch(["--workspace", str(ws), "prefs-set", "--guidance-level", "veteran"])

            # C-04: reduce-staging fail-closed on semantic_reviewed, conflicting type/record_type, bad task_result, and line_anchor < 1
            nd = ws / "novels" / "R10_N"
            batch._dispatch(["--workspace", str(ws), "init-novel", "--novel", "R10_N", "--primary-genre", "xianxia_cultivation"])
            src = nd / "SOURCE" / "ORIGINAL" / "src.txt"
            src.parent.mkdir(parents=True, exist_ok=True)
            src.write_text("第1章 开端\n第一行内容。\n\n第2章 继续\n第二行内容。\n", encoding="utf-8")
            batch._dispatch(["--workspace", str(ws), "start", "--novel", "R10_N", "--range", "1-2", "--session", "s1", "--allow-unresolved-source", "--reason", "r10 unit test"])
            bd = nd / "batches" / "C1_2"
            stg = bd / "staging"
            stg.mkdir(parents=True, exist_ok=True)

            bad_sem = stg / "bad_sem.jsonl"
            bad_sem.write_text(json.dumps({"record_type": "semantic_reviewed", "chapter": 1, "status": "PASS"}) + "\n", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as e1:
                batch._dispatch(["--workspace", str(ws), "reduce-staging", "--novel", "R10_N", "--batch", "C1_2", "--stage", "w4-qa", "--inputs", str(bad_sem), "--out", str(stg / "out1.json")])
            self.assertEqual(e1.exception.code, "INVALID_RECORD_TYPE")

            bad_conflict = stg / "bad_conflict.jsonl"
            bad_conflict.write_text(json.dumps({"record_type": "finding", "type": "task_result", "chapter": 1}) + "\n", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as e2:
                batch._dispatch(["--workspace", str(ws), "reduce-staging", "--novel", "R10_N", "--batch", "C1_2", "--stage", "w4-qa", "--inputs", str(bad_conflict), "--out", str(stg / "out2.json")])
            self.assertEqual(e2.exception.code, "INVALID_RECORD_TYPE")

            bad_tr = stg / "bad_tr.jsonl"
            bad_tr.write_text(json.dumps({"record_type": "TASK_RESULT", "task_id": "t1"}) + "\n", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as e3:
                batch._dispatch(["--workspace", str(ws), "reduce-staging", "--novel", "R10_N", "--batch", "C1_2", "--stage", "w4-qa", "--inputs", str(bad_tr), "--out", str(stg / "out3.json")])
            self.assertEqual(e3.exception.code, "INVALID_TASK_RESULT")

            bad_anchor = stg / "bad_anchor.jsonl"
            bad_anchor.write_text(
                json.dumps({"record_type": "finding", "session_id": "s1", "finding_id": "F1", "chapter": 1, "line_anchor": 0, "severity": "P1", "category": "meaning", "message": "bad"}) + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(cm.NWUError) as e4:
                batch._dispatch(["--workspace", str(ws), "reduce-staging", "--novel", "R10_N", "--batch", "C1_2", "--stage", "w4-qa", "--inputs", str(bad_anchor), "--out", str(stg / "out4.json")])
            self.assertIn("ANCHOR", e4.exception.code)

            # C-06: verify-w2-delivery writes delivery_id, delivery_dir_relpath, and member relpath
            (bd / "SOURCE_CLEAN.txt").write_text("第1章 开端\n\n第一行内容。\n\n第2章 继续\n\n第二行内容。\n", encoding="utf-8", newline="\n")
            batch._dispatch(["--workspace", str(ws), "check-source", "--novel", "R10_N", "--batch", "C1_2", "--source", str(bd / "SOURCE_CLEAN.txt")])
            (bd / "BATCH_GLOSSARY.json").write_text(json.dumps({"name": "R10_N_C1_2", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []}) + "\n", encoding="utf-8", newline="\n")
            (bd / "STYLE.yaml").write_text("translation: |-\n  - Giu giong van tu nhien.\n", encoding="utf-8", newline="\n")
            dec_p = stg / "w2_decisions.json"
            dec_p.write_text(json.dumps({"decisions": []}) + "\n", encoding="utf-8")
            rcpt_p = bd / "deliveries" / "DEL_R10_01_receipt.json"
            rcpt_p.parent.mkdir(parents=True, exist_ok=True)
            rcpt_p.write_text(
                json.dumps({
                    "delivery_id": "DEL_R10_01",
                    "novel_id": "R10_N",
                    "edition_id": "default",
                    "batch_id": "C1_2",
                    "lineage_proven": True,
                    "verified_pass": False,
                    "master_sha256": cm.sha256_file(nd / "MASTER_GLOSSARY.json"),
                    "source_clean_sha": cm.sha256_file(bd / "SOURCE_CLEAN.txt"),
                    "batch_glossary_sha": cm.sha256_file(bd / "BATCH_GLOSSARY.json"),
                    "style_yaml_sha": cm.sha256_file(bd / "STYLE.yaml"),
                    "w4_watchlist": [],
                }) + "\n",
                encoding="utf-8",
            )
            ddir = bd / "deliveries" / "DEL_R10_01"
            res_del, _ = integrity._dispatch([
                "--workspace", str(ws), "verify-w2-delivery",
                "--novel", "R10_N", "--batch", "C1_2",
                "--out-dir", str(ddir),
                "--delivery-receipt", str(rcpt_p),
                "--w2-decisions", str(dec_p),
            ])
            self.assertEqual(res_del["delivery_id"], "DEL_R10_01")
            self.assertIn("deliveries/DEL_R10_01", res_del["delivery_dir_relpath"])
            for member_info in res_del["delivered_files"].values():
                self.assertIn("relpath", member_info)
            bs = json.loads((bd / "BATCH_STATE.json").read_text(encoding="utf-8"))
            self.assertEqual(bs.get("delivery_id"), "DEL_R10_01")

            # C-07: verify export.py does not conflate CEO_ADJUDICATED_OVERRIDE with independent_verified
            exp_src = (NWU_ROOT / "workflow" / "helpers" / "export.py").read_text(encoding="utf-8")
            self.assertIn('verification_level_exp == "INDEPENDENT_VERIFIED"', exp_src)
            self.assertNotIn('in {"INDEPENDENT_VERIFIED", "CEO_ADJUDICATED_OVERRIDE"}', exp_src)

    def test_r10_split_source_wp_d(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_min_workspace(Path(tmp))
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
                # Exact range slice preserves chapter ordinals & BOM/encoding
                rng_out = corr_dir / f"range_{enc_name}.txt"
                rng_res, _ = batch._dispatch([
                    "--workspace", str(ws), "split-source",
                    "--source", str(src_p),
                    "--range", "3-4",
                    "--out", str(rng_out),
                ])
                self.assertEqual(rng_res["chapter_count"], 2)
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

            # Protected-path guard: cannot write into SOURCE/ORIGINAL/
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
            # 0 batches opened
            ab = json.loads((nd / "ACTIVE_BATCHES.json").read_text(encoding="utf-8"))
            self.assertEqual(ab["active_batches"], [])

    def test_r10_core_hydration_zip_wp_e(self) -> None:
        # Live repo root operational count must be exact 158 (135 tracked + 23 non-manifest operational)
        _sv, _sv_sha, live_entries, tr_cnt, extra_cnt = integrity.collect_core_hydration_files(NWU_ROOT)
        self.assertEqual((len(live_entries), tr_cnt, extra_cnt), (158, 135, 23))

        with tempfile.TemporaryDirectory() as tmp:
            # Build clean copy of all 158 operational files into a temp workspace so --zip stays inside workspace (F14)
            ws_src = Path(tmp) / "ws_src"
            for rel in sorted(live_entries):
                dst = ws_src / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(NWU_ROOT / rel, dst)
            # Also plant excluded directories to prove exclusion
            (ws_src / "_drive_superseded").mkdir(parents=True, exist_ok=True)
            (ws_src / "_drive_superseded" / "old.txt").write_text("old", encoding="utf-8")
            (ws_src / "user_config").mkdir(parents=True, exist_ok=True)
            (ws_src / "user_config" / "USER_PREFERENCES.json").write_text('{"schema_version":1}\n', encoding="utf-8")
            (ws_src / "novels" / "PRIVATE_STORY").mkdir(parents=True, exist_ok=True)
            (ws_src / "novels" / "PRIVATE_STORY" / "secret.txt").write_text("secret", encoding="utf-8")

            zip_out = ws_src / "_gemini_tasks" / "CORE_HYDRATION.zip"
            build_res, _ = integrity._dispatch([
                "--workspace", str(ws_src),
                "core-hydration-zip", "--action", "build",
                "--zip", str(zip_out),
            ])
            self.assertEqual(build_res["total_files"], 158)
            self.assertTrue(zip_out.is_file())
            with zipfile.ZipFile(zip_out, "r") as zf:
                names = zf.namelist()
                self.assertFalse(any("_gemini_tasks/" in n or "_drive_superseded/" in n or n.startswith("user_config/") for n in names))
                self.assertFalse(any(n.startswith("novels/") and not n.startswith("novels/_template/") for n in names))

            # Extract into clean sandbox with live SYSTEM_VERSIONS.json parity (Point-1)
            sandbox = Path(tmp) / "sandbox"
            sandbox.mkdir(parents=True, exist_ok=True)
            live_sv = ws_src / "shared" / "system_patches" / "SYSTEM_VERSIONS.json"
            ext_res, _ = integrity._dispatch([
                "core-hydration-zip", "--action", "extract",
                "--zip", str(zip_out),
                "--target-dir", str(sandbox),
                "--live-system-versions", str(live_sv),
            ])
            self.assertEqual(ext_res["status"], "OK")
            self.assertEqual(ext_res["extracted_files"], 158)
            # Point-2 check-live-manifest passes
            chk_res, _ = integrity._dispatch([
                "--workspace", str(sandbox),
                "core-hydration-zip", "--action", "check-live-manifest",
                "--live-system-versions", str(live_sv),
            ])
            self.assertEqual(chk_res["status"], "MATCH")
            # diagnose OK (9/9) inside fresh hydrated sandbox
            diag = subprocess.run(
                [sys.executable, "-B", str(sandbox / "nwu.py"), "diagnose", "--workspace", str(sandbox), "--json"],
                capture_output=True, text=True,
            )
            self.assertEqual(diag.returncode, 0, diag.stderr)
            self.assertEqual(json.loads(diag.stdout)["status"], "OK")

            # Point-1 & Point-2 fail closed on drifted live manifest
            drifted_sv = Path(tmp) / "drifted_sv.json"
            sv_obj = json.loads(live_sv.read_text(encoding="utf-8"))
            sv_obj["rules_version"] = int(sv_obj["rules_version"]) + 99
            drifted_sv.write_text(json.dumps(sv_obj, indent=2) + "\n", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as e_p1:
                integrity._dispatch([
                    "core-hydration-zip", "--action", "extract",
                    "--zip", str(zip_out),
                    "--target-dir", str(Path(tmp) / "sb2"),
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
            bad_zip = Path(tmp) / "evil.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.writestr("../escape.txt", "boom")
                zf.writestr("shared/system_patches/SYSTEM_VERSIONS.json", live_sv.read_bytes())
            with self.assertRaises(cm.NWUError):
                integrity._dispatch([
                    "core-hydration-zip", "--action", "extract",
                    "--zip", str(bad_zip),
                    "--target-dir", str(Path(tmp) / "sb3"),
                    "--live-system-versions", str(live_sv),
                ])

            # T1-F02: Case-insensitive duplicate ZIP member rejected on Windows
            case_zip = Path(tmp) / "case_collision.zip"
            with zipfile.ZipFile(case_zip, "w") as zf:
                zf.writestr("A.txt", "1")
                zf.writestr("a.txt", "2")
                zf.writestr("shared/system_patches/SYSTEM_VERSIONS.json", live_sv.read_bytes())
            with self.assertRaises(cm.NWUError) as e_cc:
                integrity._dispatch([
                    "core-hydration-zip", "--action", "extract",
                    "--zip", str(case_zip),
                    "--target-dir", str(Path(tmp) / "sb_cc"),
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

    def test_r10_s1_hardening_and_schema_parity(self) -> None:
        # Schema parity: NWU TASK_RESULT.schema.json includes all 7 roles incl. w4-blind-reader
        tr_schema = json.loads((NWU_ROOT / "workflow" / "schemas" / "TASK_RESULT.schema.json").read_text(encoding="utf-8"))
        roles = tr_schema["properties"]["role"]["enum"]
        self.assertEqual(len(roles), 7)
        self.assertIn("w4-blind-reader", roles)

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_min_workspace(Path(tmp))
            nd = ws / "novels" / "R10S1_N"
            batch._dispatch(["--workspace", str(ws), "init-novel", "--novel", "R10S1_N", "--primary-genre", "xianxia_cultivation"])
            batch._dispatch(["--workspace", str(ws), "start", "--novel", "R10S1_N", "--range", "1-2", "--session", "s1", "--allow-unresolved-source", "--reason", "r10-s1 unit test"])
            bd = nd / "batches" / "C1_2"
            stg = bd / "staging"
            stg.mkdir(parents=True, exist_ok=True)
            (bd / "SOURCE_CLEAN.txt").write_text("第1章 开端\n\n星核出现于此。\n\n第2章 继续\n\n第二章正文。\n", encoding="utf-8", newline="\n")
            batch._dispatch(["--workspace", str(ws), "check-source", "--novel", "R10S1_N", "--batch", "C1_2", "--source", str(bd / "SOURCE_CLEAN.txt")])
            rdr_txt = "Chương 1: Khởi đầu\n\nTinh Hạch xuất hiện tại đây.\n\nChương 2: Tiếp tục\n\nNội dung chương hai.\n"
            (bd / "RAW0.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")
            (bd / "Reader_CURRENT.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")
            (bd / "BATCH_GLOSSARY.json").write_text(json.dumps({"name": "R10S1", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []}) + "\n", encoding="utf-8", newline="\n")

            # --- W2 positive: valid proposal ("1-2" chapters, int chapter, HOLD, needs_research:true, empty+populated variants, zero-term window) ---
            w2_win = stg / "w2_ok"
            w2_win.mkdir(parents=True, exist_ok=True)
            w2_in = w2_win / "w2.jsonl"
            w2_in.write_text(
                "\n".join([
                    json.dumps({"op": "new_term", "term_cn": "星核", "proposed_target": "Tinh Hạch", "branch": "A", "chapters": "1-2", "variants": [], "source_variants": ["星核体"], "needs_research": False, "anchor": "L3", "anchor_quote": "星核出现于此。"}),
                    json.dumps({"op": "new_term", "term_cn": "玄门", "branch": "HOLD", "chapters": 2}),
                    json.dumps({"op": "new_term", "term_cn": "古神", "needs_research": True, "chapter_id": 1}),
                    json.dumps({"record_type": "task_result", "work_order_id": "WO_W2_1", "role": "w2-glossary-miner", "status": "DONE", "covered_scope": "1-2"}),
                ]) + "\n",
                encoding="utf-8",
            )
            w2_out = stg / "w2_reduced.json"
            w2_res, _ = batch._dispatch(["--workspace", str(ws), "reduce-staging", "--novel", "R10S1_N", "--batch", "C1_2", "--stage", "w2", "--inputs", str(w2_in), "--out", str(w2_out)])
            self.assertEqual(w2_res["summary"]["total_new_term_rows"], 3)
            self.assertEqual(w2_res["summary"]["needs_research_count"], 2)
            self.assertEqual(w2_res["summary"]["single_window_count"], 1)
            w2_doc = json.loads(w2_out.read_text(encoding="utf-8"))
            sw_item = w2_doc["single_window"][0]
            self.assertEqual(sw_item["chapters"], [1, 2])
            self.assertEqual(sw_item["variants"], ["星核体"])

            # Zero-term W2 window
            w2_zero = stg / "w2_zero.jsonl"
            w2_zero.write_text(json.dumps({"record_type": "task_result", "work_order_id": "WO_W2_Z", "role": "w2-glossary-miner", "status": "DONE", "covered_scope": "1-2"}) + "\n", encoding="utf-8")
            w2_zout = stg / "w2_zero_out.json"
            w2_zres, _ = batch._dispatch(["--workspace", str(ws), "reduce-staging", "--novel", "R10S1_N", "--batch", "C1_2", "--stage", "w2", "--inputs", str(w2_zero), "--out", str(w2_zout)])
            self.assertEqual(w2_zres["summary"]["total_new_term_rows"], 0)
            w2_zdoc = json.loads(w2_zout.read_text(encoding="utf-8"))
            self.assertEqual(w2_zdoc["covered_scope"], [1, 2])

            # Round-trip --provisional from reduce-staging -> slice-window
            sl_w2_res, _ = batch._dispatch(["--workspace", str(ws), "slice-window", "--novel", "R10S1_N", "--batch", "C1_2", "--mode", "w2-source", "--chapters", "1-2", "--out-dir", str(stg / "w2_sl_ok"), "--provisional", str(w2_out)])
            self.assertEqual(sl_w2_res["provisional_handoff"]["matched_count"], 1)

            # Malformed nested provisional_handoff & _validate_provisional_terms conflicts
            bad_prov_env = stg / "bad_prov_env.json"
            bad_prov_env.write_text(json.dumps({"novel_id": "R10S1_N", "batch_id": "C1_2", "authority_sha256": cm.sha256_file(nd / "MASTER_GLOSSARY.json"), "provisional_handoff": "not_a_dict", "terms": []}), encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ep_env:
                batch._dispatch(["--workspace", str(ws), "slice-window", "--novel", "R10S1_N", "--batch", "C1_2", "--mode", "w2-source", "--chapters", "1-2", "--out-dir", str(stg / "w2_sl_b1"), "--provisional", str(bad_prov_env)])
            self.assertEqual(ep_env.exception.code, "INVALID_PROVISIONAL_FORMAT")

            with self.assertRaises(cm.NWUError) as ep_src:
                batch._validate_provisional_terms([{"term_cn": "甲", "source": "乙"}])
            self.assertEqual(ep_src.exception.code, "INVALID_PROVISIONAL_FORMAT")
            with self.assertRaises(cm.NWUError) as ep_var:
                batch._validate_provisional_terms([{"term_cn": "甲", "variants": ["X"], "source_variants": ["Y"]}])
            self.assertEqual(ep_var.exception.code, "INVALID_PROVISIONAL_FORMAT")
            with self.assertRaises(cm.NWUError) as ep_vt:
                batch._validate_provisional_terms([{"term_cn": "甲", "variants": [], "source_variants": "bad"}])
            self.assertEqual(ep_vt.exception.code, "INVALID_PROVISIONAL_FORMAT")
            ok_prov = batch._validate_provisional_terms([{"term_cn": "甲", "variants": [], "source_variants": ["X"]}])
            self.assertEqual(ok_prov[0]["variants"], ["X"])

            # --- W2 negative controls ---
            w2_neg_cases = [
                ("bad_rt.jsonl", {"record_type": 123}, "INVALID_RECORD_TYPE"),
                ("bad_op.jsonl", {"op": 123, "term_cn": "甲"}, "INVALID_W2_PROPOSAL_FIELD"),
                ("bad_src_conf.jsonl", {"op": "new_term", "term_cn": "甲", "source": "乙"}, "INVALID_W2_PROPOSAL_FIELD"),
                ("bad_tvi.jsonl", {"op": "new_term", "term_cn": "甲", "target_vi": "Giáp"}, "INVALID_W2_PROPOSAL_FIELD"),
                ("bad_tvi_conf.jsonl", {"op": "new_term", "term_cn": "甲", "proposed_target": "Giáp", "target_vi": "Ất"}, "INVALID_W2_PROPOSAL_FIELD"),
                ("bad_tgt_conf.jsonl", {"op": "new_term", "term_cn": "甲", "proposed_target": "Giáp", "target": "Ất"}, "INVALID_W2_PROPOSAL_FIELD"),
                ("bad_var_str.jsonl", {"op": "new_term", "term_cn": "甲", "proposed_target": "Giáp", "variants": "A|B"}, "INVALID_W2_PROPOSAL_FIELD"),
                ("bad_var_conf.jsonl", {"op": "new_term", "term_cn": "甲", "proposed_target": "Giáp", "variants": ["A"], "source_variants": ["B"]}, "INVALID_W2_PROPOSAL_FIELD"),
                ("bad_nr_str.jsonl", {"op": "new_term", "term_cn": "甲", "needs_research": "false"}, "INVALID_W2_PROPOSAL_FIELD"),
                ("bad_br.jsonl", {"op": "new_term", "term_cn": "甲", "branch": 99}, "INVALID_W2_PROPOSAL_FIELD"),
                ("bad_ch_bool.jsonl", {"op": "new_term", "term_cn": "甲", "proposed_target": "Giáp", "chapters": True}, "INVALID_COVERED_SCOPE"),
            ]
            for fn, row_obj, exp_code in w2_neg_cases:
                fp = stg / fn
                fp.write_text(
                    json.dumps(row_obj) + "\n" + json.dumps({"record_type": "task_result", "work_order_id": "WO_N", "role": "w2-glossary-miner", "status": "DONE", "covered_scope": "1"}) + "\n",
                    encoding="utf-8",
                )
                with self.assertRaises(cm.NWUError, msg=fn) as exc_ctx:
                    batch._dispatch(["--workspace", str(ws), "reduce-staging", "--novel", "R10S1_N", "--batch", "C1_2", "--stage", "w2", "--inputs", str(fp), "--out", str(stg / f"out_{fn}.json")])
                self.assertEqual(exc_ctx.exception.code, exp_code, fn)

            # --- W4 positive: anchor+anchor_quote+reason+evidence preserved + zero-finding + wave-hints round-trip ---
            w4_in = stg / "w4_ok.jsonl"
            w4_in.write_text(
                "\n".join([
                    json.dumps({"record_type": "chapter_done", "chapter_id": 1, "state": "semantic_reviewed"}),
                    json.dumps({"record_type": "finding", "finding_id": "F1", "chapter_id": 1, "coord_mode": "abs_line", "anchor": "L3", "anchor_quote": "Tinh Hạch xuất hiện tại đây.", "before": "Tinh Hạch xuất hiện tại đây.", "after": "Tinh Hạch hiện ra tại đây.", "reason": "Natural phrasing", "evidence": "Source line 3", "family_id": "FAM_STYLE", "blocking_level": "C"}),
                    json.dumps({"record_type": "task_result", "work_order_id": "WO_W4_1", "role": "w4-chunk-semantic-reviewer", "status": "DONE", "covered_scope": "1-2"}),
                ]) + "\n",
                encoding="utf-8",
            )
            w4_out = stg / "w4_reduced.json"
            w4_res, _ = batch._dispatch(["--workspace", str(ws), "reduce-staging", "--novel", "R10S1_N", "--batch", "C1_2", "--stage", "w4", "--inputs", str(w4_in), "--out", str(w4_out)])
            w4_doc = json.loads(w4_out.read_text(encoding="utf-8"))
            locus0 = w4_doc["families"][0]["loci"][0]
            self.assertEqual(locus0["anchor"], "L3")
            self.assertEqual(locus0["anchor_quote"], "Tinh Hạch xuất hiện tại đây.")
            self.assertEqual(locus0["reason"], "Natural phrasing")

            # Zero-finding W4 window
            w4_zero = stg / "w4_zero.jsonl"
            w4_zero.write_text(
                json.dumps({"record_type": "chapter_done", "chapter_id": 1, "state": "semantic_reviewed"}) + "\n"
                + json.dumps({"record_type": "task_result", "work_order_id": "WO_W4_Z", "role": "w4-chunk-semantic-reviewer", "status": "DONE", "covered_scope": "1"}) + "\n",
                encoding="utf-8",
            )
            w4_zout = stg / "w4_zero_out.json"
            w4_zres, _ = batch._dispatch(["--workspace", str(ws), "reduce-staging", "--novel", "R10S1_N", "--batch", "C1_2", "--stage", "w4", "--inputs", str(w4_zero), "--out", str(w4_zout)])
            self.assertEqual(w4_zres["summary"]["total_findings"], 0)
            w4_zdoc = json.loads(w4_zout.read_text(encoding="utf-8"))
            self.assertEqual(w4_zdoc["wave_hints_handoff"]["families"], [])

            # Wave-hints round-trip + explicit families: [] + missing families + malformed nested envelope + blind guard
            sl_w4_ok, _ = batch._dispatch(["--workspace", str(ws), "slice-window", "--novel", "R10S1_N", "--batch", "C1_2", "--mode", "w4-semantic", "--chapters", "1-2", "--out-dir", str(stg / "w4_sl_ok"), "--wave-hints", str(w4_out)])
            self.assertEqual(sl_w4_ok["wave_hints"]["family_count"], 1)

            rdr_sha = cm.sha256_file(bd / "Reader_CURRENT.txt")
            wh_empty = stg / "wh_empty.json"
            wh_empty.write_text(json.dumps({"novel_id": "R10S1_N", "batch_id": "C1_2", "authority_version": 1, "reader_sha256": rdr_sha, "families": []}), encoding="utf-8")
            sl_w4_emp, _ = batch._dispatch(["--workspace", str(ws), "slice-window", "--novel", "R10S1_N", "--batch", "C1_2", "--mode", "w4-semantic", "--chapters", "1-2", "--out-dir", str(stg / "w4_sl_emp"), "--wave-hints", str(wh_empty)])
            self.assertEqual(sl_w4_emp["wave_hints"]["family_count"], 0)

            wh_nofam = stg / "wh_nofam.json"
            wh_nofam.write_text(json.dumps({"novel_id": "R10S1_N", "batch_id": "C1_2", "authority_version": 1, "reader_sha256": rdr_sha}), encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ew_nf:
                batch._dispatch(["--workspace", str(ws), "slice-window", "--novel", "R10S1_N", "--batch", "C1_2", "--mode", "w4-semantic", "--chapters", "1-2", "--out-dir", str(stg / "w4_sl_nf"), "--wave-hints", str(wh_nofam)])
            self.assertEqual(ew_nf.exception.code, "INVALID_WAVE_HINTS_FORMAT")
            self.assertIn("reduce-staging --stage w4", str(ew_nf.exception))

            wh_badenv = stg / "wh_badenv.json"
            wh_badenv.write_text(json.dumps({"novel_id": "R10S1_N", "batch_id": "C1_2", "authority_version": 1, "reader_sha256": rdr_sha, "wave_hints_handoff": "bad", "families": []}), encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ew_be:
                batch._dispatch(["--workspace", str(ws), "slice-window", "--novel", "R10S1_N", "--batch", "C1_2", "--mode", "w4-semantic", "--chapters", "1-2", "--out-dir", str(stg / "w4_sl_be"), "--wave-hints", str(wh_badenv)])
            self.assertEqual(ew_be.exception.code, "INVALID_WAVE_HINTS_FORMAT")

            with self.assertRaises(cm.NWUError) as ew_bl:
                batch._dispatch(["--workspace", str(ws), "slice-window", "--novel", "R10S1_N", "--batch", "C1_2", "--mode", "w4-blind-vi", "--chapters", "1-2", "--out-dir", str(stg / "w4_sl_blind"), "--wave-hints", str(w4_out)])
            self.assertEqual(ew_bl.exception.code, "BLIND_CONTEXT_CONTAMINATED")

            # --- W4 negative controls (verbatim before/before_line, after/after_line, non-str family_id, chapter_done.state, T1-F04/F05/F06) ---
            w4_neg_cases = [
                ("bad_rt_null.jsonl", {"record_type": None, "chapter_id": 1}, "INVALID_RECORD_TYPE"),
                ("bad_type_cd_state.jsonl", {"type": "chapter_done", "chapter_id": 1, "state": []}, "INVALID_RECORD_TYPE"),
                ("bad_cd_state.jsonl", {"record_type": "chapter_done", "chapter_id": 1, "state": 123}, "INVALID_RECORD_TYPE"),
                ("bad_ch_list.jsonl", {"record_type": "finding", "chapter_id": [1], "reason": "x"}, "INVALID_W4_FINDING_FIELD"),
                ("bad_bef_ws.jsonl", {"record_type": "finding", "chapter_id": 1, "before": " abc", "before_line": "abc"}, "INVALID_W4_FINDING_FIELD"),
                ("bad_aft_conf.jsonl", {"record_type": "finding", "chapter_id": 1, "after": "x", "after_line": "y"}, "INVALID_W4_FINDING_FIELD"),
                ("bad_fam_int.jsonl", {"record_type": "finding", "chapter_id": 1, "family_id": 42}, "INVALID_W4_FINDING_FIELD"),
            ]
            for fn, row_obj, exp_code in w4_neg_cases:
                fp = stg / fn
                fp.write_text(
                    json.dumps(row_obj) + "\n" + json.dumps({"record_type": "task_result", "work_order_id": "WO_4N", "role": "w4-chunk-semantic-reviewer", "status": "DONE", "covered_scope": "1"}) + "\n",
                    encoding="utf-8",
                )
                with self.assertRaises(cm.NWUError, msg=fn) as exc_ctx:
                    batch._dispatch(["--workspace", str(ws), "reduce-staging", "--novel", "R10S1_N", "--batch", "C1_2", "--stage", "w4", "--inputs", str(fp), "--out", str(stg / f"out_{fn}.json")])
                self.assertEqual(exc_ctx.exception.code, exp_code, fn)

            # T1-F01 & T1-F03: split-source rejects truncated manifest (parts:[]) as STALE and preserves user-edited stale part
            sp_dir = stg / "split_qa"
            sp_src = bd / "SOURCE_CLEAN.txt"
            batch._dispatch(["--workspace", str(ws), "split-source", "--source", str(sp_src), "--out-dir", str(sp_dir), "--chapters-per-part", "1"])
            sp_man = sp_dir / "source_parts_manifest.json"
            mdoc = json.loads(sp_man.read_text(encoding="utf-8"))
            mdoc["parts"] = []
            sp_man.write_text(json.dumps(mdoc, indent=2) + "\n", encoding="utf-8")
            chk_trunc, _ = batch._dispatch(["--workspace", str(ws), "split-source", "--source", str(sp_src), "--out-dir", str(sp_dir), "--chapters-per-part", "1", "--check-only"])
            self.assertEqual(chk_trunc["status"], "STALE")
            # Re-generate cleanly with 1 ch/part, edit part_002, then regenerate with 2 ch/part -> edited part_002 MUST NOT be deleted
            batch._dispatch(["--workspace", str(ws), "split-source", "--source", str(sp_src), "--out-dir", str(sp_dir), "--chapters-per-part", "1"])
            p2_path = sp_dir / "part_002_O0002_0002_C0002_0002.txt"
            self.assertTrue(p2_path.is_file())
            p2_path.write_text("USER EDITED", encoding="utf-8")
            batch._dispatch(["--workspace", str(ws), "split-source", "--source", str(sp_src), "--out-dir", str(sp_dir), "--chapters-per-part", "2"])
            self.assertTrue(p2_path.is_file())
            self.assertEqual(p2_path.read_text(encoding="utf-8"), "USER EDITED")


if __name__ == "__main__":
    unittest.main()
