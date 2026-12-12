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
from workflow.helpers import integrity, tool_obligations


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
    (uc / "USER_PREFERENCES.json").write_text('{"schema_version":1,"guidance_level":"standard"}\n', encoding="utf-8")
    # Seal SYSTEM_VERSIONS.json for ws
    tracked = cm.collect_tracked_core_files(ws)
    sv = {
        "schema_version": 1,
        "release_version": "1.6.0",
        "rules_version": 21,
        "core_manifest_sha256": cm.compute_core_manifest_sha(tracked),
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


if __name__ == "__main__":
    unittest.main()
