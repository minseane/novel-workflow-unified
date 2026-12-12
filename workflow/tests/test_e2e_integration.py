"""Gate G5d End-to-End Integration & IDE Discovery Test Suite for NWU.

100% Python 3 standard library, explicit UTF-8, novel-agnostic synthetic fixtures.
All write/runtime tests execute exclusively inside isolated TemporaryDirectory
sandboxes (never mutating live novels/ or shared/ in the repository).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflow.helpers import _common as cm  # noqa: E402
from workflow.helpers import batch as h_batch  # noqa: E402
from workflow.helpers import export as h_export  # noqa: E402
from workflow.helpers import guarded_patch as h_patch  # noqa: E402
from workflow.helpers import integrity as h_integrity  # noqa: E402
from workflow.helpers import radar as h_radar  # noqa: E402
from workflow.tests import validate_schemas as vs  # noqa: E402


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


def _make_term(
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
) -> dict[str, Any]:
    return {
        "canonical_id": canonical_id,
        "source": source,
        "source_variants": variants or [],
        "target": target,
        "senses": [{"sense_id": "S1", "meaning": f"Synthetic meaning for {target}", "usage_type": "proper"}],
        "category": category,
        "subcategory": "",
        "gender": gender,
        "scope": scope,
        "authority_tier": "ceo_locked" if target_lock == "ceo_lock" else "canon_verified",
        "target_lock": target_lock,
        "first_use": "C1_4:Ch1",
        "occurrences_by_batch": occurrences or {},
        "witness": "ed_main",
        "source_context_short": f"Context for {source}",
        "negative_guards": [],
        "source_version": "v1",
        "decision_status": decision_status,
        "owner": "CEO" if target_lock == "ceo_lock" else "JOB2_TERMINOLOGY",
        "provenance": "synthetic_e2e",
        "version": 1,
        "change_history": [
            {
                "version": 1,
                "timestamp": "2026-12-01T00:00:00Z",
                "actor": "E2E_TEST",
                "delta_id": "DLT_SEED",
                "summary": "Initial E2E seed",
            }
        ],
        "remark": "",
    }


def _make_ledger(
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
        "pass_id": "P_E2E",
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
        "session_id": "SESS_E2E",
        "timestamp": "2026-12-01T05:00:00Z",
    }


class TestProductRootIDEDiscoveryAndParity(unittest.TestCase):
    """Read-only verification of IDE discovery, docs<->schemas<->helpers parity, and Core manifest."""

    def test_ide_entrypoints_rules_skills_briefs_and_stages_present(self) -> None:
        agents_md = REPO_ROOT / "AGENTS.md"
        rule_md = REPO_ROOT / ".agents" / "rules" / "nwu-safety-invariants.md"
        for req_file in (
            agents_md,
            REPO_ROOT / "START_HERE.md",
            REPO_ROOT / "UPGRADE.md",
            REPO_ROOT / "CHANGELOG.md",
            REPO_ROOT / "pyproject.toml",
            REPO_ROOT / "WORKSPACE.json",
            REPO_ROOT / "assets" / "nwu-workflow-hero.svg",
            rule_md,
            REPO_ROOT / "capabilities" / "SKILL_ROUTER.md",
            REPO_ROOT / "workflow" / "WORK_ORDER_TEMPLATE.md",
            REPO_ROOT / "workflow" / "helpers" / "CLI_INTERFACE.md",
        ):
            self.assertTrue(req_file.is_file(), f"Missing IDE entrypoint: {req_file}")
            raw = req_file.read_bytes()
            text = raw.decode("utf-8", errors="strict")
            self.assertNotIn("\ufffd", text)

        # Pure-XML hero SVG validation (GitHub Light/Dark parity, no bitmaps/scripts/foreignObject, embedded in README.md)
        hero_svg = REPO_ROOT / "assets" / "nwu-workflow-hero.svg"
        svg_txt = hero_svg.read_text(encoding="utf-8", errors="strict")
        svg_root = ET.fromstring(svg_txt.encode("utf-8"))
        self.assertTrue(svg_root.tag.endswith("svg"), svg_root.tag)
        self.assertTrue(svg_root.attrib.get("viewBox"), "Hero SVG must declare viewBox")
        self.assertIn("@media (prefers-color-scheme: dark)", svg_txt)
        for bad_tag in ("<foreignObject", "<script", "<image"):
            self.assertNotIn(bad_tag.lower(), svg_txt.lower(), f"Forbidden SVG tag {bad_tag} in hero SVG")
        readme_txt = (REPO_ROOT / "README.md").read_text(encoding="utf-8", errors="strict")
        self.assertIn("assets/nwu-workflow-hero.svg", readme_txt)
        self.assertNotIn("```mermaid", readme_txt.lower())

        # Antigravity 24,000-byte per-file rule cap, no YAML frontmatter in AGENTS.md, always_on trigger in .agents/rules/
        self.assertLessEqual(agents_md.stat().st_size, 24000)
        self.assertFalse(agents_md.read_text(encoding="utf-8").lstrip().startswith("---"))
        self.assertLessEqual(rule_md.stat().st_size, 24000)
        rule_txt = rule_md.read_text(encoding="utf-8", errors="strict")
        self.assertTrue(rule_txt.startswith("---\n"), "nwu-safety-invariants.md missing YAML frontmatter")
        end_rule_fm = rule_txt.find("\n---", 3)
        self.assertGreater(end_rule_fm, 3, "nwu-safety-invariants.md missing YAML frontmatter end")
        self.assertIn("trigger: always_on", rule_txt[4:end_rule_fm])

        # 6 local nwu-* Skills with valid YAML frontmatter and existing reference docs
        expected_skills = [
            "nwu-source",
            "nwu-terminology",
            "nwu-direct-translate",
            "nwu-reader-qa",
            "nwu-file-integrity",
            "nwu-lesson-repair",
        ]
        actual_skills = sorted(p.name for p in (REPO_ROOT / ".agents" / "skills").iterdir() if p.is_dir())
        self.assertEqual(actual_skills, sorted(expected_skills))
        for sk_name in expected_skills:
            sk_dir = REPO_ROOT / ".agents" / "skills" / sk_name
            sk_md = sk_dir / "SKILL.md"
            self.assertTrue(sk_md.is_file(), sk_md)
            txt = sk_md.read_text(encoding="utf-8", errors="strict")
            self.assertNotIn("\ufffd", txt)
            self.assertTrue(txt.startswith("---\n"), f"{sk_name} missing YAML frontmatter start")
            end_fm = txt.find("\n---", 3)
            self.assertGreater(end_fm, 3, f"{sk_name} missing YAML frontmatter end")
            fm = txt[4:end_fm]
            name_m = re.search(r"^name:\s*(.+)$", fm, re.M)
            desc_m = re.search(r"^description:\s*(.+)$", fm, re.M)
            self.assertIsNotNone(name_m, f"{sk_name} missing name in frontmatter")
            self.assertEqual(name_m.group(1).strip(), sk_name)
            self.assertIsNotNone(desc_m, f"{sk_name} missing description in frontmatter")
            self.assertTrue(desc_m.group(1).strip())
            for ref_m in re.finditer(r"references/[A-Za-z0-9_.-]+\.md", txt):
                self.assertTrue((sk_dir / ref_m.group(0)).is_file(), f"Missing ref {ref_m.group(0)} in {sk_name}")

        # 7 Role Briefs & 6 Stage Docs
        expected_briefs = {
            "w1-source-auditor.md",
            "w2-glossary-miner.md",
            "w3-chunk-translator.md",
            "w4-blind-reader.md",
            "w4-chunk-semantic-reviewer.md",
            "w4-failure-family-hunter.md",
            "independent-qa-reviewer.md",
        }
        actual_briefs = {p.name for p in (REPO_ROOT / "workflow" / "subagents").glob("*.md")}
        self.assertEqual(actual_briefs, expected_briefs)
        for bname in expected_briefs:
            txt = (REPO_ROOT / "workflow" / "subagents" / bname).read_bytes().decode("utf-8", errors="strict")
            self.assertNotIn("\ufffd", txt)

        expected_stages = {
            "W1_SOURCE.md",
            "W2_TERMINOLOGY.md",
            "W3_DIRECT.md",
            "W4_READER_QA.md",
            "W5_CORRECTION_EXPORT.md",
            "W6_LEARNING.md",
        }
        actual_stages = {p.name for p in (REPO_ROOT / "workflow" / "stages").glob("*.md")}
        self.assertEqual(actual_stages, expected_stages)
        for sname in expected_stages:
            txt = (REPO_ROOT / "workflow" / "stages" / sname).read_bytes().decode("utf-8", errors="strict")
            self.assertNotIn("\ufffd", txt)

        # Live novels/ must contain _template; git index must track ONLY novels/_template/** and 0 user_config/ files
        ws_doc = vs.strict_json_loads((REPO_ROOT / "WORKSPACE.json").read_text(encoding="utf-8"))
        self.assertEqual((ws_doc.get("novel_isolation") or {}).get("registered_novels", []), [])
        self.assertTrue((REPO_ROOT / "novels" / "_template").is_dir())
        if (REPO_ROOT / ".git").exists():
            git_env = cm.build_clean_subprocess_env()
            git_probe = subprocess.run(
                ["git", "-C", str(REPO_ROOT), "rev-parse", "--is-inside-work-tree"],
                capture_output=True,
                text=True,
                env=git_env,
                stdin=subprocess.DEVNULL,
                check=False,
            )
            if git_probe.returncode == 0:
                tracked_novels = subprocess.check_output(
                    ["git", "-C", str(REPO_ROOT), "ls-files", "novels/"],
                    text=True,
                    env=git_env,
                    stdin=subprocess.DEVNULL,
                ).splitlines()
                bad_novel_paths = [p for p in tracked_novels if p.strip() and not p.startswith("novels/_template/")]
                self.assertEqual(len(bad_novel_paths), 0, f"Tracked non-template novel file count={len(bad_novel_paths)}")

                tracked_user_cfg = subprocess.check_output(
                    ["git", "-C", str(REPO_ROOT), "ls-files", "user_config/"],
                    text=True,
                    env=git_env,
                    stdin=subprocess.DEVNULL,
                ).strip()
                self.assertEqual(tracked_user_cfg, "", "user_config/ must NEVER be tracked in Git")

                # Verify .gitignore rules on synthetic non-existent probes (never reading live novel IDs)
                for ignored_probe in (
                    "novels/__synthetic_isolation_probe__/NOVEL_PROFILE.json",
                    "user_config/__synthetic_probe__.json",
                    ".tmp.driveupload/probe.tmp",
                    ".tmp.drivedownload/probe.tmp",
                    ".env",
                    ".env.local",
                ):
                    ig = subprocess.run(
                        ["git", "-C", str(REPO_ROOT), "check-ignore", "-q", ignored_probe],
                        env=git_env,
                        stdin=subprocess.DEVNULL,
                        check=False,
                    )
                    self.assertEqual(ig.returncode, 0, f"Synthetic probe MUST be git-ignored: {ignored_probe}")
                tpl_ig = subprocess.run(
                    ["git", "-C", str(REPO_ROOT), "check-ignore", "-q", "--no-index", "novels/_template/NOVEL_PROFILE.json"],
                    env=git_env,
                    stdin=subprocess.DEVNULL,
                    check=False,
                )
                self.assertEqual(tpl_ig.returncode, 1, "novels/_template/ must NOT be git-ignored")

    def test_zero_dead_links_cli_parity_and_doc_schema_alignment(self) -> None:
        # Build real parser CLI contract by introspecting all 5 helpers' build_parser()
        cli_contract: dict[str, dict[str, set[str]]] = {}
        for h_name, mod in (
            ("batch", h_batch),
            ("integrity", h_integrity),
            ("guarded_patch", h_patch),
            ("export", h_export),
            ("radar", h_radar),
        ):
            parser = mod.build_parser()
            global_opts: set[str] = set()
            sub_map: dict[str, set[str]] = {}
            for act in parser._actions:
                if isinstance(act, argparse._SubParsersAction):
                    for sub_name, sp in act.choices.items():
                        opts = set(global_opts)
                        for sa in sp._actions:
                            opts.update(sa.option_strings)
                        sub_map[sub_name] = opts
                else:
                    global_opts.update(act.option_strings)
            for sub_name in sub_map:
                sub_map[sub_name].update(global_opts)
            cli_contract[h_name] = sub_map

        # Scope Markdown scan strictly to public tracked Core + templates + presets (never private novels/ or user_config/)
        md_candidates: list[Path] = []
        for root_file in ("README.md", "START_HERE.md", "UPGRADE.md", "CHANGELOG.md", "AGENTS.md"):
            fp = REPO_ROOT / root_file
            if fp.is_file():
                md_candidates.append(fp)
        for root_dir in (".agents", "capabilities", "presets", "workflow", "novels/_template"):
            dp = REPO_ROOT / root_dir
            if dp.is_dir():
                md_candidates.extend(dp.rglob("*.md"))
        shared_dir = REPO_ROOT / "shared"
        if shared_dir.is_dir():
            for p in shared_dir.rglob("*.md"):
                rel_p = p.relative_to(REPO_ROOT).as_posix()
                if not rel_p.startswith(("shared/system_patches/pending/", "shared/system_patches/backups/", "shared/system_patches/applied/")):
                    md_candidates.append(p)
        md_files = sorted(set(md_candidates))
        for mf in md_files:
            rel_mf = mf.relative_to(REPO_ROOT).as_posix()
            self.assertFalse(rel_mf.startswith("user_config/"), f"Unexpected user_config scan: {rel_mf}")
            self.assertFalse(rel_mf.startswith("novels/") and not rel_mf.startswith("novels/_template/"), f"Unexpected private novel scan: {rel_mf}")
        link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        code_span_re = re.compile(r"`[^`]+`")
        cli_re = re.compile(r"\b(batch|integrity|guarded_patch|export|radar)\.py\s+([a-z][a-z0-9-]*)([^\n`\"]*)")

        stale_sha_tokens = (
            "source_clean_sha256",
            "batch_glossary_sha256",
            "style_yaml_sha256",
            "raw0_sha256",
            "reader_current_sha256",
        )
        legacy_scope_re = re.compile(r"\b(?:PERSON|PLACE|ORG|REALM|IDIOM)\b")

        for mf in md_files:
            rel_mf = mf.relative_to(REPO_ROOT).as_posix()
            contained_mf = vs._resolve_contained_path(REPO_ROOT, rel_mf)
            self.assertIsNotNone(contained_mf, f"Markdown file symlink/junction escape rejected: {rel_mf}")
            assert contained_mf is not None
            txt = contained_mf.read_text(encoding="utf-8")

            # 1. Zero dead relative Markdown links (excluding inline code spans, symlink/containment checked)
            no_code = code_span_re.sub("", txt)
            parent_rel = posixpath.dirname(rel_mf)
            for m in link_re.finditer(no_code):
                target = m.group(1).strip().split("#", 1)[0]
                if not target or target.startswith(("http://", "https://", "mailto:")):
                    continue
                cand_rel_from_parent = posixpath.normpath(posixpath.join(parent_rel, target) if parent_rel else target)
                c1 = vs._resolve_contained_path(REPO_ROOT, cand_rel_from_parent)
                c2 = vs._resolve_contained_path(REPO_ROOT, target)
                resolved_local = (c1 is not None and c1.exists()) or (c2 is not None and c2.exists())
                self.assertTrue(resolved_local, f"Dead or uncontained link in {rel_mf}: {target}")

            # 2. Helper subcommand & flag parity with build_parser() (skip immutable historical CHANGELOG.md)
            if rel_mf != "CHANGELOG.md":
                for m in cli_re.finditer(txt):
                    h_name, sub_cmd, tail = m.group(1), m.group(2), m.group(3)
                    self.assertIn(sub_cmd, cli_contract[h_name], f"Unknown subcommand {h_name}.py {sub_cmd} in {rel_mf}")
                    known_flags = cli_contract[h_name][sub_cmd]
                    for flag in re.findall(r"--[a-z0-9-]+", tail):
                        self.assertIn(flag, known_flags, f"Unknown flag {flag} on {h_name}.py {sub_cmd} in {rel_mf}")

            # 3. Zero stale schema field suffixes in docs (log path + line number only)
            for ln_no, ln in enumerate(txt.splitlines(), 1):
                for tok in stale_sha_tokens:
                    self.assertNotIn(tok, ln, f"Stale SHA field {tok} in {rel_mf}:{ln_no}")

            if rel_mf.startswith(".agents/skills/nwu-terminology/"):
                self.assertIsNone(legacy_scope_re.search(txt), f"Legacy scope token in {rel_mf}")

    def test_system_versions_matches_live_core_tracked_roots(self) -> None:
        sv_path = REPO_ROOT / "shared" / "system_patches" / "SYSTEM_VERSIONS.json"
        sv_doc = json.loads(sv_path.read_text(encoding="utf-8"))
        sv_schema = vs.load_schema(REPO_ROOT / "workflow" / "schemas", "SYSTEM_VERSIONS.schema.json")
        self.assertEqual(vs.validate_json_schema(sv_doc, sv_schema), [])
        self.assertEqual(vs.validate_system_versions_invariants(sv_doc), [])
        live_tracked = cm.collect_tracked_core_files(REPO_ROOT)
        self.assertEqual(sv_doc["tracked_files"], live_tracked)

    def test_v104_agpl3_legal_parity_and_public_exporter_idempotency(self) -> None:
        """Verify AGPL-3.0-only legal/FSF Output Ownership parity and fail-closed idempotent 1-way Public Exporter."""
        import importlib.util
        import tomllib

        pyp = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        proj = pyp.get("project") or {}
        self.assertEqual(proj.get("license"), "AGPL-3.0-only")
        self.assertEqual(proj.get("dependencies"), [])

        for req_legal in ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.json", "THIRD_PARTY_LICENSES.md", "CONTRIBUTING.md"):
            self.assertTrue((REPO_ROOT / req_legal).is_file(), f"Missing legal/governance file: {req_legal}")

        exp_script = REPO_ROOT / "tools" / "export_public_nwu.py"
        self.assertTrue(exp_script.is_file(), "Missing tools/export_public_nwu.py")
        spec = importlib.util.spec_from_file_location("_nwu_pub_exp_test", exp_script)
        self.assertIsNotNone(spec)
        assert spec is not None and spec.loader is not None
        exp_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(exp_mod)

        with tempfile.TemporaryDirectory(prefix="nwu_pub_exp_test_") as tmp_dir:
            dst = Path(tmp_dir) / "nwu_public"
            res1 = exp_mod.export_public_nwu(REPO_ROOT, dst)
            self.assertEqual(res1["status"], "PASS", res1)
            self.assertGreater(res1["exported_files"], 100)
            self.assertEqual(res1["core_tracked_files"], len(cm.collect_tracked_core_files(REPO_ROOT)))
            self.assertGreaterEqual(res1["core_tracked_files"], 105)
            self.assertFalse((dst / "user_config").exists())
            self.assertEqual(sorted(p.name for p in (dst / "novels").iterdir()), ["_template"])

            # Idempotency + manifest-tracked pruning safety (Tier2-P1-4 & P2-3):
            # 1) Unmanaged personal note in dst MUST block pruning fail-closed (never silently deleted!)
            (dst / ".git").mkdir()
            (dst / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            unmanaged_note = dst / "PERSONAL_UNMANAGED_NOTE.txt"
            unmanaged_note.write_text("keep my private note", encoding="utf-8")
            with self.assertRaises(ValueError) as cm_unm:
                exp_mod.export_public_nwu(REPO_ROOT, dst)
            self.assertIn("UNMANAGED_DEST_FILES_PRESENT", str(cm_unm.exception))
            self.assertEqual(unmanaged_note.read_text(encoding="utf-8"), "keep my private note")

            # 2) Genuine previously-exported file recorded in .nwu_export_manifest.json with matching SHA IS pruned safely!
            unmanaged_note.unlink()
            managed_stale = dst / "OLD_MANAGED_EXPORT.txt"
            managed_stale.write_bytes(b"old exported content\n")
            man_p = dst / ".nwu_export_manifest.json"
            man_doc = json.loads(man_p.read_text(encoding="utf-8"))
            man_doc["files"]["OLD_MANAGED_EXPORT.txt"] = exp_mod._sha256_bytes(b"old exported content\n")
            man_p.write_text(json.dumps(man_doc, indent=2) + "\n", encoding="utf-8")
            res2 = exp_mod.export_public_nwu(REPO_ROOT, dst)
            self.assertEqual(res2["status"], "PASS", res2)
            self.assertEqual(res2["manifest_sha256"], res1["manifest_sha256"])
            self.assertEqual(res2["written_files"], 0)
            self.assertFalse(managed_stale.exists())
            self.assertTrue((dst / ".git" / "HEAD").is_file())

            # 3) Explicit prune_unmanaged=True cleans unmanaged files when operator opts in
            stale_f = dst / "STALE_JUNK.txt"
            stale_f.write_text("stale", encoding="utf-8")
            res3 = exp_mod.export_public_nwu(REPO_ROOT, dst, prune_unmanaged=True)
            self.assertEqual(res3["status"], "PASS", res3)
            self.assertEqual(res3["manifest_sha256"], res1["manifest_sha256"])
            self.assertFalse(stale_f.exists())

            # Fail-closed safety checks:
            # 1) Refuses overwriting/pruning a non-empty unknown directory OR an operational NWU workspace
            unknown_dir = Path(tmp_dir) / "unrelated_folder"
            unknown_dir.mkdir()
            sentinel = unknown_dir / "keep_me.txt"
            sentinel.write_text("DO_NOT_DELETE", encoding="utf-8")
            with self.assertRaises(ValueError) as cm_unk:
                exp_mod.export_public_nwu(REPO_ROOT, unknown_dir)
            self.assertIn("DEST_NOT_EMPTY_UNKNOWN_OR_OPERATIONAL_DIR", str(cm_unk.exception))
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "DO_NOT_DELETE")

            op_dir = Path(tmp_dir) / "other_operational_nwu"
            op_dir.mkdir()
            (op_dir / "WORKSPACE.json").write_text((REPO_ROOT / "WORKSPACE.json").read_text(encoding="utf-8"), encoding="utf-8")
            (op_dir / "novels" / "MY_PRIVATE_BOOK").mkdir(parents=True)
            priv_keep = op_dir / "novels" / "MY_PRIVATE_BOOK" / "ch1.txt"
            priv_keep.write_text("KEEP_PRIVATE", encoding="utf-8")
            with self.assertRaises(ValueError) as cm_op:
                exp_mod.export_public_nwu(REPO_ROOT, op_dir)
            self.assertIn("DEST_NOT_EMPTY_UNKNOWN_OR_OPERATIONAL_DIR", str(cm_op.exception))
            self.assertEqual(priv_keep.read_text(encoding="utf-8"), "KEEP_PRIVATE")

            # Also verify operational indicators user_config/ and multi-release history are refused
            op_uc = Path(tmp_dir) / "other_op_uc"
            op_uc.mkdir()
            (op_uc / "WORKSPACE.json").write_text((REPO_ROOT / "WORKSPACE.json").read_text(encoding="utf-8"), encoding="utf-8")
            (op_uc / "user_config").mkdir()
            with self.assertRaises(ValueError):
                exp_mod.export_public_nwu(REPO_ROOT, op_uc)

            op_rel = Path(tmp_dir) / "other_op_rel"
            op_rel.mkdir()
            (op_rel / "WORKSPACE.json").write_text((REPO_ROOT / "WORKSPACE.json").read_text(encoding="utf-8"), encoding="utf-8")
            (op_rel / "releases" / "v1.0").mkdir(parents=True)
            with self.assertRaises(ValueError):
                exp_mod.export_public_nwu(REPO_ROOT, op_rel)

            # 2) Failed staged export via --extra-denylist MUST leave existing valid dest untouched & redact pattern + path
            before_sha = res2["manifest_sha256"]
            deny_f = Path(tmp_dir) / "deny.txt"
            deny_f.write_text("Novel Workflow Unified\nSTART_HERE\\.md\n", encoding="utf-8")
            res_fail = exp_mod.export_public_nwu(REPO_ROOT, dst, extra_denylist=deny_f)
            self.assertEqual(res_fail["status"], "FAIL")
            self.assertEqual(res_fail["written_files"], 0)
            self.assertTrue(any("DENYLIST_CONTENT_MATCH[rule_line_1]" in e for e in res_fail["errors"]), res_fail["errors"])
            self.assertTrue(any("DENYLIST_PATH_MATCH[rule_line_2]: path_sha256=" in e for e in res_fail["errors"]), res_fail["errors"])
            self.assertFalse(any("Novel Workflow Unified" in e for e in res_fail["errors"]), res_fail["errors"])
            self.assertFalse(any("START_HERE.md" in e and "DENYLIST_PATH_MATCH" in e for e in res_fail["errors"]), res_fail["errors"])
            after_sha, _ = exp_mod._compute_export_manifest_sha(dst)
            self.assertEqual(after_sha, before_sha)

            # Empty/comment-only denylist MUST fail closed
            empty_deny = Path(tmp_dir) / "empty_deny.txt"
            empty_deny.write_text("# comment only\n\n", encoding="utf-8")
            with self.assertRaises(ValueError) as cm_ed:
                exp_mod.export_public_nwu(REPO_ROOT, dst, extra_denylist=empty_deny)
            self.assertIn("EMPTY_DENYLIST_FILE", str(cm_ed.exception))

            # 3) Injected private novel dir & local path leak MUST fail verify_public_export
            (dst / "novels" / "PRIVATE_STORY").mkdir(parents=True)
            fake_home = chr(67) + ":\\Users\\alice\\secret"
            (dst / "README.md").write_text(
                (dst / "README.md").read_text(encoding="utf-8") + f"\nLeak: {fake_home}\n",
                encoding="utf-8",
            )
            bad_errs, _ = exp_mod.verify_public_export(dst, source=REPO_ROOT)
            self.assertTrue(any("FORBIDDEN_PRIVATE_NOVELS_PRESENT" in e for e in bad_errs), bad_errs)
            self.assertTrue(any("PERSONAL_HOME_PATH_LEAK" in e for e in bad_errs), bad_errs)


class _SandboxE2EBase(unittest.TestCase):
    """Isolated TemporaryDirectory workspace copying live Core files."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="nwu_g5d_e2e_")
        self.ws = Path(os.path.realpath(self._tmp.name))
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
                shutil.copy2(REPO_ROOT / fname, self.ws / fname)
        for dname in (".agents", "assets", "capabilities", "presets", "novels/_template"):
            if (REPO_ROOT / dname).is_dir():
                shutil.copytree(REPO_ROOT / dname, self.ws / dname, ignore=ignore)
        if (REPO_ROOT / "releases").is_dir():
            shutil.copytree(REPO_ROOT / "releases", self.ws / "releases", ignore=ignore)
        shutil.copytree(REPO_ROOT / "workflow" / "schemas", self.ws / "workflow" / "schemas", ignore=ignore)
        shutil.copytree(REPO_ROOT / "workflow" / "helpers", self.ws / "workflow" / "helpers", ignore=ignore)
        if (REPO_ROOT / "workflow" / "adapters").is_dir():
            shutil.copytree(REPO_ROOT / "workflow" / "adapters", self.ws / "workflow" / "adapters", ignore=ignore)
        shutil.copytree(REPO_ROOT / "workflow" / "stages", self.ws / "workflow" / "stages", ignore=ignore)
        shutil.copytree(REPO_ROOT / "workflow" / "subagents", self.ws / "workflow" / "subagents", ignore=ignore)
        shutil.copy2(REPO_ROOT / "workflow" / "WORK_ORDER_TEMPLATE.md", self.ws / "workflow" / "WORK_ORDER_TEMPLATE.md")
        shutil.copy2(REPO_ROOT / "workflow" / "BENCHMARK_PROTOCOL_G08.md", self.ws / "workflow" / "BENCHMARK_PROTOCOL_G08.md")
        shutil.copy2(REPO_ROOT / "workflow" / "__init__.py", self.ws / "workflow" / "__init__.py")
        (self.ws / "workflow" / "tests").mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / "workflow" / "tests" / "__init__.py", self.ws / "workflow" / "tests" / "__init__.py")
        shutil.copy2(REPO_ROOT / "workflow" / "tests" / "validate_schemas.py", self.ws / "workflow" / "tests" / "validate_schemas.py")
        shutil.copy2(REPO_ROOT / "workflow" / "tests" / "test_authority_schemas.py", self.ws / "workflow" / "tests" / "test_authority_schemas.py")
        shutil.copy2(REPO_ROOT / "workflow" / "tests" / "test_helpers.py", self.ws / "workflow" / "tests" / "test_helpers.py")
        shutil.copytree(REPO_ROOT / "workflow" / "tests" / "fixtures", self.ws / "workflow" / "tests" / "fixtures", ignore=ignore)

        sp = self.ws / "shared" / "system_patches"
        for sub in ("pending", "applied", "backups"):
            (sp / sub).mkdir(parents=True, exist_ok=True)
        (sp / "CHANGELOG.jsonl").write_bytes(b"")
        tracked = cm.collect_tracked_core_files(self.ws)
        _write_json(
            sp / "SYSTEM_VERSIONS.json",
            {"schema_version": 1, "rules_version": 1, "updated_at": "2026-12-01", "tracked_files": tracked},
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def create_novel(self, novel_id: str = "SYNTH_E2E", *, source_encoding: str = "utf-8", source_eol: str = "LF") -> Path:
        ndir = self.ws / "novels" / novel_id
        shutil.copytree(self.ws / "novels" / "_template", ndir)
        prof = {
            "schema_version": 1,
            "novel_id": novel_id,
            "display_title": f"Synthetic {novel_id}",
            "source_authority_state": "PINNED_PRIMARY",
            "primary_edition_id": "ed_main",
            "editions": [
                {"edition_id": "ed_main", "label": "Primary", "source_relpath": "SOURCE/ORIGINAL/", "status": "PRIMARY"}
            ],
            "source_encoding": source_encoding,
            "source_eol": source_eol,
            "trailing_eol": True,
            "blank_line_policy": "single_blank_between_paragraphs",
            "coord_mode": "absolute_line",
            "chapter_heading_regex": r"^第[0-9一二三四五六七八九十百千万零两]+章(?:\s+.*)?$",
            "false_heading_guards": [
                {"guard_id": "FG_QUOTE", "pattern": r"^「", "reason": "Quoted line is not a chapter heading"}
            ],
            "reader_prefix_rule": {
                "reader_has_triple_star_prefix": False,
                "hako_prefix": "*** ",
                "distinguish_reader_vs_hako_by_prefix_alone": False,
            },
            "author_note_policy": {
                "strip_for_hako": True,
                "separator_patterns": [r"^PS[:：]"],
                "preserve_in_full_reader": True,
            },
            "q1_editorial_allowed": False,
            "legacy_source_inventory_ref": None,
            "notes": "Synthetic G5d E2E test novel",
        }
        _write_json(ndir / "NOVEL_PROFILE.json", prof)
        _write_json(ndir / "ACTIVE_BATCHES.json", {"schema_version": 1, "novel_id": novel_id, "updated_at": None, "active_batches": []})
        _write_json(ndir / "MASTER_GLOSSARY.json", {"schema_version": 1, "novel_id": novel_id, "updated_at": "2026-12-01T00:00:00Z", "terms": []})
        return ndir

    def run_cli(
        self,
        helper_name: str,
        args: list[str],
        *,
        env_extra: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, Any] | None, str]:
        script = self.ws / "workflow" / "helpers" / helper_name
        extra_env: dict[str, str] = {
            "NWU_LOCK_RETRIES": "3",
            "NWU_LOCK_DELAY_MS": "25",
            "PYTHONPATH": str(self.ws),
        }
        if "NWU_ASSERT_MODULE_ROOT" in os.environ:
            extra_env["NWU_ASSERT_MODULE_ROOT"] = str(self.ws)
        if env_extra:
            extra_env.update(env_extra)
        env = cm.build_clean_subprocess_env(extra_env)
        proc = subprocess.run(
            [sys.executable, str(script), "--workspace", str(self.ws), "--json", *args],
            cwd=str(self.ws),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=420,
        )
        parsed = None
        if proc.stdout.strip():
            try:
                parsed = json.loads(proc.stdout)
            except json.JSONDecodeError:
                parsed = None
        return proc.returncode, parsed, proc.stderr


class TestFullSyntheticE2EW1ToW6AndDiskResume(_SandboxE2EBase):
    """End-to-end synthetic workflow: W1 -> W2 -> mock TBL -> W4 -> wave resume -> A51 -> W5 -> POSTED -> W6."""

    def test_full_w1_to_w6_synthetic_pipeline_and_disk_resume(self) -> None:
        novel_id = "SYNTH_E2E"
        ndir = self.create_novel(novel_id, source_encoding="gb18030", source_eol="LF")

        # --- W1: Start batch C1_4, lossless GB18030 check-source + build-map + commit CHAPTER_MAP.csv ---
        rc, out_st, err_st = self.run_cli("batch.py", ["start", "--novel", novel_id, "--range", "chương 1-4", "--session", "SESS_W1"])
        self.assertEqual(rc, 0, (out_st, err_st))
        bid = out_st["batch_id"]
        self.assertEqual(bid, "C1_4")
        bdir = ndir / "batches" / bid

        raw_gb_path = ndir / "SOURCE" / "ORIGINAL" / "ch1_4_gb18030.txt"
        src_cn = (
            "第1章 初入山门\n\n"
            "林风来到青云剑宗，见到了100名弟子。\n\n"
            "「第99章 假标题」只是书信里的引用。\n\n"
            "第2章 银铃微响\n\n"
            "青云宗山门外银铃轻响，一道虚影掠过。\n\n"
            "第3章 夜雨山亭\n\n"
            "夜雨连绵，青云剑宗灯火通明。\n\n"
            "第4章 迷雾未散\n\n"
            "迷雾笼罩着后山禁地。\n"
        )
        _write_bytes(raw_gb_path, src_cn.encode("gb18030"))
        rc, out_gb, err_gb = self.run_cli(
            "batch.py",
            ["check-source", "--novel", novel_id, "--batch", bid, "--source", str(raw_gb_path), "--source-encoding", "gb18030", "--build-map"],
        )
        self.assertEqual(rc, 0, (out_gb, err_gb))

        src_clean_path = bdir / "SOURCE_CLEAN.txt"
        self.assertTrue(src_clean_path.is_file())
        src_clean_sha = cm.sha256_file(src_clean_path)
        self.assertEqual(src_clean_sha, cm.sha256_bytes(src_cn.encode("utf-8")))

        # Commit staged chapter_map_delta.jsonl to CHAPTER_MAP.csv
        cmap_delta = bdir / "staging" / "chapter_map_delta.jsonl"
        self.assertTrue(cmap_delta.is_file())
        rc, out_cm, err_cm = self.run_cli(
            "guarded_patch.py",
            ["commit-deltas", "--novel", novel_id, "--batch", bid, "--deltas", str(cmap_delta)],
        )
        self.assertEqual(rc, 0, (out_cm, err_cm))

        # --- W2: pending-terms -> slice-window(w2-source) -> commit MASTER_GLOSSARY + CANON_STYLE -> 3-file ZIP + verify-w2-zip ---
        pend_path = bdir / "staging" / "pending_terms.json"
        rc, out_pt, err_pt = self.run_cli(
            "batch.py",
            ["pending-terms", "--novel", novel_id, "--batch", bid, "--source-clean", str(src_clean_path), "--out", str(pend_path)],
        )
        self.assertEqual(rc, 0, (out_pt, err_pt))
        pend_doc = json.loads(pend_path.read_text(encoding="utf-8"))
        self.assertTrue(any(c["term_cn"] == "青云剑宗" for c in pend_doc["pending_candidates"]))

        w2_slice_dir = bdir / "staging" / "w2_slice"
        rc, out_sl2, err_sl2 = self.run_cli(
            "batch.py",
            ["slice-window", "--novel", novel_id, "--batch", bid, "--chapters", "1-2", "--mode", "w2-source", "--out-dir", str(w2_slice_dir)],
        )
        self.assertEqual(rc, 0, (out_sl2, err_sl2))
        self.assertTrue((w2_slice_dir / "slice_manifest.json").is_file())

        w2_deltas = bdir / "staging" / "w2_deltas.jsonl"
        _write_bytes(
            w2_deltas,
            cm.dump_jsonl_bytes(
                [
                    {
                        "delta_id": "DLT_W2_INIT",
                        "target": "MASTER_GLOSSARY.json",
                        "op": "add",
                        "term": _make_term(
                            "T_SECT", "青云剑宗", "Thanh Vân Kiếm Tông",
                            variants=["青云宗"], target_lock="ceo_lock", category="entity.organization",
                            occurrences={bid: [1, 2, 3]},
                        ),
                    },
                    {
                        "target": "MASTER_GLOSSARY.json",
                        "op": "add",
                        "term": _make_term(
                            "T_BELL", "银铃", "Ngân Linh",
                            decision_status="branch_c_watchlist", category="entity.character", gender="female",
                            occurrences={bid: [2]},
                        ),
                    },
                    {
                        "target": "MASTER_GLOSSARY.json",
                        "op": "add",
                        "term": _make_term(
                            "T_SHADOW", "虚影", "Hư Ảnh",
                            decision_status="branch_b_watchlist", category="lore.phenomenon",
                            occurrences={bid: [2]},
                        ),
                    },
                    {
                        "target": "CANON_STYLE.md",
                        "mode": "append_rule",
                        "section_id": "S01_VOICE_AND_PRONOUNS",
                        "rule_id": "S01-R01",
                        "content": "`[status: active]` `[scope: global]` Keep classical sect register.",
                    },
                ]
            ),
        )
        rc, out_w2c, err_w2c = self.run_cli(
            "guarded_patch.py",
            ["commit-deltas", "--novel", novel_id, "--batch", bid, "--deltas", str(w2_deltas)],
        )
        self.assertEqual(rc, 0, (out_w2c, err_w2c))

        bg_doc = {
            "name": f"{novel_id}_{bid}",
            "source_lang": "zh-CN",
            "target_lang": "vi-VN",
            "terms": [
                {"category": "organization", "source": "青云剑宗|青云宗", "target": "Thanh Vân Kiếm Tông"},
                {"category": "other", "source": "虚影", "target": "Hư Ảnh"},
            ],
        }
        bg_sha = _write_json(bdir / "BATCH_GLOSSARY.json", bg_doc)
        style_sha = _write_bytes(bdir / "STYLE.yaml", b"translation: |-\n  - Giu van phong tu nhien.\n")
        zip_w2 = bdir / "deliveries" / f"{bid}_W2.zip"
        zip_w2.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_w2, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(src_clean_path, arcname="SOURCE_CLEAN.txt")
            zf.write(bdir / "BATCH_GLOSSARY.json", arcname="BATCH_GLOSSARY.json")
            zf.write(bdir / "STYLE.yaml", arcname="STYLE.yaml")

        master_sha = cm.sha256_file(ndir / "MASTER_GLOSSARY.json")
        rcpt_w2 = bdir / "deliveries" / "DEL_E2E_001.json"
        _write_json(
            rcpt_w2,
            {
                "delivery_id": "DEL_E2E_001",
                "novel_id": novel_id,
                "edition_id": "ed_main",
                "batch_id": bid,
                "source_clean_sha": src_clean_sha,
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
                        "ordinary_senses_note": "Keep literal shadow if ordinary object.",
                    },
                    {
                        "term_cn": "银铃",
                        "branch": "C",
                        "expected_target": "Ngân Linh",
                        "ordinary_senses_note": "Keep chuong bac when literal bell.",
                    },
                ],
            },
        )
        dec_w2 = bdir / "staging" / "w2_decisions.json"
        _write_json(
            dec_w2,
            {
                "decisions": [
                    {"term_cn": "虚影", "branch": "B", "approved": True},
                    {"term_cn": "银铃", "branch": "C", "short_form": "银铃", "approved": True},
                ]
            },
        )
        rc, out_vz, err_vz = self.run_cli(
            "integrity.py",
            [
                "verify-w2-zip",
                "--novel", novel_id,
                "--batch", bid,
                "--zip", str(zip_w2),
                "--delivery-receipt", str(rcpt_w2),
                "--w2-decisions", str(dec_w2),
            ],
        )
        self.assertEqual(rc, 0, (out_vz, err_vz))
        bs_after_w2 = json.loads((bdir / "BATCH_STATE.json").read_text(encoding="utf-8"))
        self.assertFalse(bs_after_w2["lifecycle_flags"]["gui_imported"])

        # --- Mock External TBL -> W4 Intake (Vietnamese auto-detect + idempotent retry) ---
        raw0_ext = bdir / "staging" / "SYNTH_E2E_C1_4 (Vietnamese).txt"
        raw0_text = (
            "Chương 1: Sơ nhập sơn môn\n\n"
            "Lâm Phong tới Thanh Vân Kiếm Tông, gặp 林风 và 100 đệ tử.\n\n"
            "「Chương 99: Tiêu đề giả」 chỉ là trích dẫn trong thư.\n\n"
            "Chương 2: Ngân Linh khẽ vang\n\n"
            "Ngoài cổng Thanh Vân Kiếm Tông chuông bạc khẽ vang, một đạo Hư Ảnh lướt qua.\n\n"
            "Chương 3: Đêm mưa sơn đình\n\n"
            "Đêm mưa triền miên, Thanh Vân Kiếm Tông đèn đuốc sáng trưng.\n"
            "PS: Ghi chú tác giả cuối chương 3.\n\n"
            "Chương 4: Sương mù chưa tan\n\n"
            "Sương mù bao phủ cấm địa hậu sơn.\n"
        )
        _write_bytes(raw0_ext, raw0_text.encode("utf-8"))
        rc, out_in, err_in = self.run_cli(
            "integrity.py",
            ["intake-raw0", "--novel", novel_id, "--batch", bid, "--raw0", str(raw0_ext), "--delivery-id", "DEL_E2E_001"],
        )
        self.assertEqual(rc, 0, (out_in, err_in))
        raw0_sha = out_in["raw0_sha"]

        rc, out_in2, _ = self.run_cli(
            "integrity.py",
            ["intake-raw0", "--novel", novel_id, "--batch", bid, "--raw0", str(raw0_ext), "--delivery-id", "DEL_E2E_001"],
        )
        self.assertEqual(rc, 0, out_in2)
        self.assertEqual(out_in2["status"], "NOOP")

        # --- W4: Radar -> Semantic & Blind-VI slices -> Family Sweep -> Guarded Patch Ch.1 -> Wave Reset Resume ---
        radar_out = bdir / "staging" / "radar.jsonl"
        rc, out_rd, err_rd = self.run_cli("radar.py", ["scan", "--novel", novel_id, "--batch", bid, "--out", str(radar_out)])
        self.assertEqual(rc, 0, (out_rd, err_rd))
        radar_recs = [json.loads(ln) for ln in radar_out.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertTrue(any(r["kind"] == "leftover_cjk" and r["chapter_id"] == 1 for r in radar_recs))

        w4_sem_dir = bdir / "staging" / "w4_sem"
        rc, out_s4, err_s4 = self.run_cli(
            "batch.py",
            ["slice-window", "--novel", novel_id, "--batch", bid, "--chapters", "1-2", "--mode", "w4-semantic", "--out-dir", str(w4_sem_dir)],
        )
        self.assertEqual(rc, 0, err_s4)
        self.assertTrue((w4_sem_dir / "SOURCE_CLEAN_slice.txt").is_file())
        # E05 Poka-Yoke RAW0 == Reader dedup: omit duplicate RAW0_slice.txt when identical
        self.assertTrue(out_s4["raw0_identical_to_reader"])
        self.assertFalse((w4_sem_dir / "RAW0_slice.txt").exists())
        self.assertTrue((w4_sem_dir / "Reader_CURRENT_slice.txt").is_file())

        w4_blind_dir = bdir / "staging" / "w4_blind"
        rc, _, err_b4 = self.run_cli(
            "batch.py",
            ["slice-window", "--novel", novel_id, "--batch", bid, "--chapters", "1-2", "--mode", "w4-blind-vi", "--out-dir", str(w4_blind_dir)],
        )
        self.assertEqual(rc, 0, err_b4)
        self.assertTrue((w4_blind_dir / "Reader_CURRENT_slice.txt").is_file())
        self.assertFalse((w4_blind_dir / "SOURCE_CLEAN_slice.txt").exists())
        self.assertFalse((w4_blind_dir / "RAW0_slice.txt").exists())

        fam_pat = bdir / "staging" / "fam_pat.json"
        _write_json(
            fam_pat,
            {"family_id": "FAM_SECT", "patterns": [{"id": "P_SECT", "mode": "literal", "target_file": "reader", "pattern": "Thanh Vân Kiếm Tông"}]},
        )
        fam_out = bdir / "staging" / "fam_hits.jsonl"
        rc, _, err_fm = self.run_cli(
            "radar.py",
            ["sweep-family", "--novel", novel_id, "--batch", bid, "--pattern-file", str(fam_pat), "--out", str(fam_out)],
        )
        self.assertEqual(rc, 0, err_fm)

        # Patch Ch.1 leftover CJK
        reader_path = bdir / "Reader_CURRENT.txt"
        patch_ch1 = bdir / "staging" / "patch_ch1.json"
        _write_json(
            patch_ch1,
            {
                "delta_id": "DLT_E2E_CH1",
                "expected_before_sha": cm.sha256_file(reader_path),
                "coord_mode": "anchor_quote",
                "edits": [{"chapter_id": 1, "anchor": "gặp 林风 và 100 đệ tử", "expected_before": "林风", "replacement": "Lâm Phong", "reason": "Leftover CJK"}],
            },
        )
        rc, out_p1, err_p1 = self.run_cli(
            "guarded_patch.py",
            ["apply-reader", "--novel", novel_id, "--batch", bid, "--patch-file", str(patch_ch1)],
        )
        self.assertEqual(rc, 0, (out_p1, err_p1))
        reader_after_ch1_sha = out_p1["after_sha"]

        pkg_file = bdir / "staging" / "ind_qa_ch1.jsonl"
        pkg_sha = _write_bytes(
            pkg_file,
            json.dumps(
                {
                    "finding_id": "FND_E2E_1",
                    "review_mode": "INDEPENDENT",
                    "verdict": "PASS",
                    "input_sha256": raw0_sha,
                    "reader_readback_sha": reader_after_ch1_sha,
                }
            ).encode("utf-8") + b"\n",
        )
        partial_ledger = [
            _make_ledger("OP_R1", 1, "radar_done", input_sha=raw0_sha),
            _make_ledger("OP_S1", 1, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger(
                "OP_F1", 1, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified",
                finding_id="FND_E2E_1", root_issue_id="ROOT_CJK", candidate_key="C1:L3",
                review_mode="INDEPENDENT", verdict="PASS", review_package_sha=pkg_sha,
                reader_readback_sha=reader_after_ch1_sha, blocking_level="A", fix_loop_count=1,
                evidence_ref="staging/ind_qa_ch1.jsonl", readback_sha=reader_after_ch1_sha,
            ),
            _make_ledger("OP_R2", 2, "radar_done", input_sha=raw0_sha),
            _make_ledger("OP_S2", 2, "semantic_reviewed", input_sha=raw0_sha),
        ]
        # Append a simulated trailing crash-truncated JSON line in QA_LEDGER.jsonl
        ledger_bytes = cm.dump_jsonl_bytes(partial_ledger) + b'{"operation_id":"OP_CRASH_TRUNC'
        _write_bytes(bdir / "QA_LEDGER.jsonl", ledger_bytes)

        rc, _, err_mr12 = self.run_cli(
            "batch.py",
            ["mark-reviewed", "--novel", novel_id, "--batch", bid, "--chapters", "1-2", "--input-sha", raw0_sha],
        )
        self.assertEqual(rc, 0, err_mr12)

        # Simulate clean Wave Reset / Crash Resume from disk only (SESS_W1 -> SESS_W4_W2)
        rc, out_res, err_res = self.run_cli(
            "batch.py",
            ["resume", "--novel", novel_id, "--batch", bid, "--from-session", "SESS_W1", "--session", "SESS_W4_W2"],
        )
        self.assertEqual(rc, 0, (out_res, err_res))
        self.assertEqual(out_res["slot_generation"], 2)
        self.assertTrue(out_res["truncated_trailing_ledger_line"])
        self.assertEqual(out_res["remaining_chapters"], [3, 4])

        # Complete Ch.3 review + put Ch.4 on HOLD -> Gate A51 PASS
        rc, out_mh, err_mh = self.run_cli(
            "batch.py",
            ["mark-hold", "--novel", novel_id, "--batch", bid, "--chapters", "4", "--reason", "Hold Ch 4 for owner rewrite", "--blocking-findings", "FND_HOLD_4"],
        )
        self.assertEqual(rc, 0, err_mh)
        hold_ref_ch4 = out_mh["hold_receipt_ref"]

        full_ledger = partial_ledger + [
            _make_ledger("OP_R3", 3, "radar_done", input_sha=raw0_sha),
            _make_ledger("OP_S3", 3, "semantic_reviewed", input_sha=raw0_sha),
            _make_ledger(
                "OP_H4", 4, "hold", input_sha=raw0_sha, action="UNRESOLVED", action_status="hold_receipted",
                finding_id="FND_HOLD_4", blocking_level="B", evidence_ref=hold_ref_ch4,
            ),
            _make_ledger("OP_SUM", None, "summary", action="SUMMARY", action_status="summary_recorded"),
        ]
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(full_ledger))
        rc, out_dm0, err_dm0 = self.run_cli("batch.py", ["diff-master", "--novel", novel_id, "--batch", bid])
        self.assertEqual(rc, 0, (out_dm0, err_dm0))
        rc, _, err_mr3 = self.run_cli(
            "batch.py",
            ["mark-reviewed", "--novel", novel_id, "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha],
        )
        self.assertEqual(rc, 0, err_mr3)

        rc, out_a51, err_a51 = self.run_cli("integrity.py", ["check-a51", "--novel", novel_id, "--batch", bid])
        self.assertEqual(rc, 0, (out_a51, err_a51))

        # --- W5: User feedback patch Ch.2 + 1-ZIP / 2-TXT export + POSTED byte guard + Close ---
        patch_ch2 = bdir / "staging" / "patch_ch2.json"
        _write_json(
            patch_ch2,
            {
                "delta_id": "DLT_W5_CH2",
                "expected_before_sha": cm.sha256_file(reader_path),
                "coord_mode": "anchor_quote",
                "edits": [{"chapter_id": 2, "anchor": "một đạo Hư Ảnh lướt qua", "expected_before": "đạo Hư Ảnh", "replacement": "bóng mờ Hư Ảnh", "reason": "W5 feedback"}],
            },
        )
        rc, out_p2, err_p2 = self.run_cli(
            "guarded_patch.py",
            ["apply-reader", "--novel", novel_id, "--batch", bid, "--patch-file", str(patch_ch2)],
        )
        self.assertEqual(rc, 0, (out_p2, err_p2))
        reader_after_w5_sha = out_p2["after_sha"]

        # Re-bind FND_E2E_1 independent verification & record Ch.2 W5 FIX + mark-reviewed before closing
        pkg_w5_file = bdir / "staging" / "ind_qa_ch1_w5.jsonl"
        pkg_w5_sha = _write_bytes(
            pkg_w5_file,
            json.dumps(
                {
                    "finding_id": "FND_E2E_1",
                    "review_mode": "INDEPENDENT",
                    "verdict": "PASS",
                    "input_sha256": raw0_sha,
                    "reader_readback_sha": reader_after_w5_sha,
                }
            ).encode("utf-8") + b"\n",
        )
        w5_ledger = full_ledger + [
            _make_ledger(
                "OP_F1_W5", 1, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified",
                finding_id="FND_E2E_1", root_issue_id="ROOT_CJK", candidate_key="C1:L3",
                review_mode="INDEPENDENT", verdict="PASS", review_package_sha=pkg_w5_sha,
                reader_readback_sha=reader_after_w5_sha, blocking_level="A", fix_loop_count=1,
                evidence_ref="staging/ind_qa_ch1_w5.jsonl", readback_sha=reader_after_w5_sha,
            ),
            _make_ledger(
                "OP_F2_W5", 2, "verified", input_sha=raw0_sha, action="FIX", action_status="applied_verified",
                root_issue_id="ROOT_W5", candidate_key="C2:L8",
                review_mode="N/A", verdict="N/A", blocking_level="NONE", fix_loop_count=1,
                evidence_ref="staging/patch_ch2.json", readback_sha=reader_after_w5_sha,
            ),
        ]
        _write_bytes(bdir / "QA_LEDGER.jsonl", cm.dump_jsonl_bytes(w5_ledger))
        rc_mr2, _, err_mr2 = self.run_cli(
            "batch.py",
            ["mark-reviewed", "--novel", novel_id, "--batch", bid, "--chapters", "2", "--input-sha", raw0_sha],
        )
        self.assertEqual(rc_mr2, 0, err_mr2)

        zip_w5 = bdir / "exports" / "E2E_W5_C1_3.zip"
        rc, out_exp, err_exp = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", novel_id, "--batch", bid, "--hako-range", "1-3", "--out-zip", str(zip_w5)],
        )
        self.assertEqual(rc, 0, (out_exp, err_exp))
        with zipfile.ZipFile(zip_w5, "r") as zf:
            self.assertIsNone(zf.testzip())
            names = zf.namelist()
            self.assertEqual(len(names), 2)
            full_name = [n for n in names if "FULL_Reader" in n][0]
            hako_name = [n for n in names if "Hako" in n][0]
            full_txt = zf.read(full_name).decode("utf-8")
            hako_txt = zf.read(hako_name).decode("utf-8")
            self.assertIn("PS: Ghi chú tác giả", full_txt)
            self.assertNotIn("PS: Ghi chú tác giả", hako_txt)
            self.assertNotIn("Chương 4:", full_txt)  # HOLD omitted from release

        # Mark Ch.1-2 POSTED -> verify edit/Hako block AND exact POSTED byte preservation in FULL Reader when exporting Ch.3
        rc, out_mp, err_mp = self.run_cli(
            "batch.py",
            ["mark-posted", "--novel", novel_id, "--batch", bid, "--range", "1-2", "--reader", str(reader_path)],
        )
        self.assertEqual(rc, 0, (out_mp, err_mp))
        posted_shas = {item["chapter"]: item["chapter_byte_sha256"] for item in out_mp["updated_chapters"]}

        rc, _, _ = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", novel_id, "--batch", bid, "--hako-range", "1-2", "--out-zip", str(bdir / "exports" / "blocked.zip")],
        )
        self.assertEqual(rc, 5)

        zip_w5_c3 = bdir / "exports" / "E2E_W5_C3.zip"
        rc, out_exp2, err_exp2 = self.run_cli(
            "export.py",
            ["w5-zip", "--novel", novel_id, "--batch", bid, "--hako-range", "3-3", "--out-zip", str(zip_w5_c3)],
        )
        self.assertEqual(rc, 0, (out_exp2, err_exp2))
        with zipfile.ZipFile(zip_w5_c3, "r") as zf:
            full_name = [n for n in zf.namelist() if "FULL_Reader" in n][0]
            full_bytes = zf.read(full_name)
            prof = cm.load_novel_profile(self.ws, ndir)
            slices = {s.chapter_num: s for s in cm.parse_chapters_from_bytes(full_bytes, prof, mode="reader")}
            self.assertEqual(slices[1].sha256, posted_shas[1])
            self.assertEqual(slices[2].sha256, posted_shas[2])

        rc, out_cl, err_cl = self.run_cli(
            "batch.py",
            ["close", "--novel", novel_id, "--batch", bid, "--session", "SESS_W4_W2"],
        )
        self.assertEqual(rc, 0, (out_cl, err_cl))
        self.assertTrue(out_cl["a51_verified"])

        # --- W6: New batch C5_6 -> selective stale invalidation on Ch.5 only + NO_PROMOTION schema check ---
        rc, out_b2, err_b2 = self.run_cli("batch.py", ["start", "--novel", novel_id, "--range", "5-6", "--session", "SESS_B2"])
        self.assertEqual(rc, 0, (out_b2, err_b2))
        bid2 = out_b2["batch_id"]
        bdir2 = ndir / "batches" / bid2
        src56 = "第5章 星陨\n\n星陨剑出鞘。\n\n第6章 归途\n\n长路漫漫。\n"
        s56_sha = _write_bytes(bdir2 / "SOURCE_CLEAN.txt", src56.encode("utf-8"))
        rc, _, err_cs2 = self.run_cli("batch.py", ["check-source", "--novel", novel_id, "--batch", bid2, "--source", str(bdir2 / "SOURCE_CLEAN.txt"), "--source-encoding", "utf-8"])
        self.assertEqual(rc, 0, err_cs2)
        raw56_sha = _write_bytes(bdir2 / "RAW0.txt", "Chương 5: Tinh Vẫn\n\nKiếm ra khỏi vỏ.\n\nChương 6: Đường về\n\nĐường dài.\n".encode("utf-8"))
        _write_bytes(bdir2 / "Reader_CURRENT.txt", (bdir2 / "RAW0.txt").read_bytes())
        bs2 = json.loads((bdir2 / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs2["delivery_id"] = "DEL_W6_56"
        bs2["source_clean_sha"] = s56_sha
        bs2["batch_glossary_sha"] = bg_sha
        style56_sha = cm.sha256_file(bdir / "STYLE.yaml")
        bs2["style_yaml_sha"] = style56_sha
        bs2["style_yaml_sha_at_raw0"] = style56_sha
        bs2["master_sha256"] = cm.sha256_file(ndir / "MASTER_GLOSSARY.json")
        bs2["lineage_proven"] = True
        bs2["raw0_sha"] = raw56_sha
        bs2["reader_current_sha"] = raw56_sha
        bs2["current_gate"] = "W4_IN_PROGRESS"
        _write_json(bdir2 / "BATCH_STATE.json", bs2)
        rc, _, err_mr56 = self.run_cli("batch.py", ["mark-reviewed", "--novel", novel_id, "--batch", bid2, "--chapters", "5-6", "--input-sha", raw56_sha])
        self.assertEqual(rc, 0, err_mr56)

        w6_deltas = bdir2 / "staging" / "w6_deltas.jsonl"
        _write_bytes(
            w6_deltas,
            cm.dump_jsonl_bytes(
                [
                    {
                        "delta_id": "DLT_W6_1",
                        "target": "MASTER_GLOSSARY.json",
                        "op": "add",
                        "term": _make_term("T_SWORD", "星陨剑", "Tinh Vẫn Kiếm", category="object.weapon"),
                    },
                    {
                        "target": "ISSUES_AND_LESSONS.csv",
                        "op": "add",
                        "affected_chapters": [5],
                        "row": {
                            "issue_id": "ISS_W6_01", "stage": "W5", "root_cause_type": "MISSING_RULE",
                            "owner_job": "JOB2_TERMINOLOGY", "consumer": "W2_BATCH_GLOSSARY", "status": "CLOSED",
                            "rule_or_guard_ref": "T_SWORD", "summary": "Register weapon term",
                            "created_at": "2026-12-01", "updated_at": "2026-12-01",
                        },
                    },
                ]
            ),
        )
        rc, _, err_cd2 = self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", novel_id, "--batch", bid2, "--deltas", str(w6_deltas)])
        self.assertEqual(rc, 0, err_cd2)

        rc, out_dm, err_dm = self.run_cli("batch.py", ["diff-master", "--novel", novel_id, "--batch", bid2])
        self.assertEqual(rc, 0, (out_dm, err_dm))
        self.assertEqual(list(out_dm["marked_stale"].keys()), ["5"])
        self.assertEqual(out_dm["advanced_unaffected"], [6])

        # Persist W6 NO_PROMOTION record to QA_LEDGER.jsonl, read back, validate, and assert zero Tier-2 authority mutation
        auth_before_w6 = {
            fname: cm.sha256_file(ndir / fname)
            for fname in cm.TIER2_FILES
        }
        no_prom = _make_ledger(
            "OP_W6_NOPROM", None, "summary", action="NO_PROMOTION", action_status="no_promotion",
            evidence_ref=None,
        )
        ledger2_path = bdir2 / "QA_LEDGER.jsonl"
        existing_l2 = ledger2_path.read_bytes() if ledger2_path.is_file() else b""
        _write_bytes(ledger2_path, existing_l2 + cm.dump_jsonl_bytes([no_prom]))
        disk_recs2 = [json.loads(ln) for ln in ledger2_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        no_prom_disk = [r for r in disk_recs2 if r.get("operation_id") == "OP_W6_NOPROM"][0]
        ql_schema = vs.load_schema(REPO_ROOT / "workflow" / "schemas", "QA_LEDGER.schema.json")
        self.assertEqual(vs.validate_json_schema(no_prom_disk, ql_schema), [])
        self.assertEqual(vs.validate_qa_ledger_record_invariants(no_prom_disk), [])
        auth_after_w6 = {
            fname: cm.sha256_file(ndir / fname)
            for fname in cm.TIER2_FILES
        }
        self.assertEqual(auth_before_w6, auth_after_w6)


class TestE2ECrashRecoveryRollbackAndTier3Lifecycle(_SandboxE2EBase):
    """End-to-end crash-between-writes WAL recovery, delta_id rollback, and Tier-3 lifecycle."""

    def test_wal_crash_recovery_delta_rollback_and_tier3_apply_recover(self) -> None:
        novel_id = "SYNTH_REC"
        ndir = self.create_novel(novel_id)

        # 1. Crash during batch.py start -> next start recovers WAL and deletes orphaned dir
        ab_before = cm.sha256_file(ndir / "ACTIVE_BATCHES.json")
        rc_c1, _, _ = self.run_cli(
            "batch.py",
            ["start", "--novel", novel_id, "--range", "1-2", "--session", "S_CRASH"],
            env_extra={"NWU_TEST_MODE": "1", "NWU_TEST_CRASH_AFTER_TARGET_INDEX": "1"},
        )
        self.assertEqual(rc_c1, 99)
        self.assertTrue((ndir / "batches" / "C1_2").exists())

        rc_s1, out_s1, err_s1 = self.run_cli("batch.py", ["start", "--novel", novel_id, "--range", "1-2", "--session", "S_OK"])
        self.assertEqual(rc_s1, 0, (out_s1, err_s1))
        self.assertNotEqual(cm.sha256_file(ndir / "ACTIVE_BATCHES.json"), ab_before)

        bdir = ndir / "batches" / "C1_2"
        _write_bytes(bdir / "SOURCE_CLEAN.txt", "第1章 一\n\n测试内容。\n\n第2章 二\n\n测试内容二。\n".encode("utf-8"))
        rc, _, _ = self.run_cli("batch.py", ["check-source", "--novel", novel_id, "--batch", "C1_2", "--source", str(bdir / "SOURCE_CLEAN.txt")])
        self.assertEqual(rc, 0)

        # 2. Crash during commit-deltas -> next novel-locked op restores exact pre-crash hashes
        mg_before = cm.sha256_file(ndir / "MASTER_GLOSSARY.json")
        d_crash = bdir / "staging" / "d_crash.jsonl"
        _write_bytes(
            d_crash,
            cm.dump_jsonl_bytes([{"target": "MASTER_GLOSSARY.json", "op": "add", "term": _make_term("T_CR", "铁剑", "Thiết Kiếm")}]),
        )
        rc_c2, _, _ = self.run_cli(
            "guarded_patch.py",
            ["commit-deltas", "--novel", novel_id, "--batch", "C1_2", "--deltas", str(d_crash)],
            env_extra={"NWU_TEST_MODE": "1", "NWU_TEST_CRASH_AFTER_TARGET_INDEX": "0"},
        )
        self.assertEqual(rc_c2, 99)
        rc_dm, _, _ = self.run_cli("batch.py", ["diff-master", "--novel", novel_id, "--batch", "C1_2"])
        self.assertEqual(rc_dm, 0)
        self.assertEqual(cm.sha256_file(ndir / "MASTER_GLOSSARY.json"), mg_before)

        # 3. Tier-2 delta_id rollback preserving unrelated intervening commit + POSTED Reader rollback block
        d_a = bdir / "staging" / "d_a.jsonl"
        d_b = bdir / "staging" / "d_b.jsonl"
        _write_bytes(d_a, cm.dump_jsonl_bytes([{"delta_id": "DLT_A", "target": "MASTER_GLOSSARY.json", "op": "add", "term": _make_term("T_A", "玄铁", "Huyền Thiết")}]))
        _write_bytes(d_b, cm.dump_jsonl_bytes([{"delta_id": "DLT_B", "target": "MASTER_GLOSSARY.json", "op": "add", "term": _make_term("T_B", "青竹", "Thanh Trúc")}]))
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", novel_id, "--batch", "C1_2", "--deltas", str(d_a)])[0], 0)
        self.assertEqual(self.run_cli("guarded_patch.py", ["commit-deltas", "--novel", novel_id, "--batch", "C1_2", "--deltas", str(d_b)])[0], 0)
        rc_rb, _, err_rb = self.run_cli("guarded_patch.py", ["rollback", "--novel", novel_id, "--delta-id", "DLT_A"])
        self.assertEqual(rc_rb, 0, err_rb)
        terms_now = {t["source"] for t in json.loads((ndir / "MASTER_GLOSSARY.json").read_text(encoding="utf-8"))["terms"]}
        self.assertNotIn("玄铁", terms_now)
        self.assertIn("青竹", terms_now)

        # Reader rollback blocked after mark-posted
        reader_path = bdir / "Reader_CURRENT.txt"
        _write_bytes(reader_path, "Chương 1: Một\n\nNội dung cũ.\n\nChương 2: Hai\n\nNội dung hai.\n".encode("utf-8"))
        p_r1 = bdir / "staging" / "p_r1.json"
        _write_json(p_r1, {
            "delta_id": "DLT_R1",
            "expected_before_sha": cm.sha256_file(reader_path),
            "coord_mode": "anchor_quote",
            "edits": [{"chapter_id": 1, "anchor": "Nội dung cũ", "expected_before": "Nội dung cũ", "replacement": "Nội dung mới"}],
        })
        self.assertEqual(self.run_cli("guarded_patch.py", ["apply-reader", "--novel", novel_id, "--batch", "C1_2", "--patch-file", str(p_r1)])[0], 0)
        bs_rb = cm.read_json_file(bdir / "BATCH_STATE.json")
        bs_rb["stage"] = "W5"
        bs_rb["lifecycle_flags"]["semantic_verified"] = True
        bs_rb["reader_current_sha"] = cm.sha256_file(reader_path)
        _write_json(bdir / "BATCH_STATE.json", bs_rb)
        self.assertEqual(self.run_cli("batch.py", ["mark-posted", "--novel", novel_id, "--batch", "C1_2", "--range", "1-1", "--reader", str(reader_path)])[0], 0)
        rc_rbp, out_rbp, _ = self.run_cli("guarded_patch.py", ["rollback", "--novel", novel_id, "--batch", "C1_2", "--delta-id", "DLT_R1"])
        self.assertEqual(rc_rbp, 5, out_rbp)
        self.assertEqual(out_rbp["code"], "POSTED_CHAPTER_GUARD")

        # Newline-terminated corrupt trailing line in QA_LEDGER.jsonl MUST fail closed (not be truncated)
        _write_bytes(bdir / "QA_LEDGER.jsonl", b'{"corrupt_lf": true\n')
        rc_cor, out_cor, _ = self.run_cli("batch.py", ["resume", "--novel", novel_id, "--batch", "C1_2", "--session", "S_OK"])
        self.assertEqual(rc_cor, 2, out_cor)
        self.assertEqual(out_cor["code"], "QA_LEDGER_CORRUPT_LINE")
        (bdir / "QA_LEDGER.jsonl").unlink()

        # Close batch cleanly before Tier-3 checks
        self.assertEqual(self.run_cli("batch.py", ["close", "--novel", novel_id, "--batch", "C1_2", "--session", "S_OK", "--force-abandon"])[0], 0)

        # 4. Tier-3 system-stage -> crash mid-swap -> helper blocked (exit 4) -> system-recover -> clean system-apply
        tpl_rel = "workflow/WORK_ORDER_TEMPLATE.md"
        orig_bytes = (self.ws / tpl_rel).read_bytes()
        cand_path = self.ws / "shared" / "system_patches" / "pending" / "_cand_wo.md"
        res_sha = _write_bytes(cand_path, orig_bytes + b"\n<!-- Tier-3 E2E note -->\n")
        prop_path = self.ws / "shared" / "system_patches" / "pending" / "_prop_wo.json"
        _write_json(
            prop_path,
            {
                "patch_id": "PATCH_E2E_01",
                "summary": "E2E Tier-3 doc patch",
                "changes": [
                    {
                        "target_relpath": tpl_rel,
                        "base_sha256": _sha256(orig_bytes),
                        "result_sha256": res_sha,
                        "candidate_relpath": "shared/system_patches/pending/_cand_wo.md",
                    }
                ],
            },
        )
        rc_stg, out_stg, err_stg = self.run_cli("integrity.py", ["system-stage", "--proposal", str(prop_path)])
        self.assertEqual(rc_stg, 0, (out_stg, err_stg))
        qa_rcpt = self.ws / "shared" / "system_patches" / "pending" / "_qa_e2e.json"
        _write_json(
            qa_rcpt,
            {"patch_id": "PATCH_E2E_01", "candidate_bundle_sha256": out_stg["candidate_bundle_sha256"], "review_mode": "INDEPENDENT", "verdict": "PASS"},
        )

        # Crash before first swap (-1) -> journal left active -> normal helpers blocked (exit 4)
        pre_sha = cm.compute_core_manifest_sha(cm.collect_tracked_core_files(self.ws))
        rc_t3c, out_t3c, err_t3c = self.run_cli(
            "integrity.py",
            ["system-apply", "--patch-id", "PATCH_E2E_01", "--qa-receipt", str(qa_rcpt)],
            env_extra={"NWU_TEST_MODE": "1", "NWU_TEST_T3_CRASH_AFTER_INDEX": "-1"},
        )
        self.assertEqual(rc_t3c, 99, (out_t3c, err_t3c))
        rc_blk, out_blk, _ = self.run_cli("batch.py", ["parse-range", "--expr", "1-2"])
        self.assertEqual(rc_blk, 4, out_blk)

        rc_rec, out_rec, err_rec = self.run_cli("integrity.py", ["system-recover", "--patch-id", "PATCH_E2E_01"])
        self.assertEqual(rc_rec, 0, (out_rec, err_rec))
        self.assertEqual(cm.compute_core_manifest_sha(cm.collect_tracked_core_files(self.ws)), pre_sha)

        # Unblocked -> clean system-apply succeeds
        rc_ap, out_ap, err_ap = self.run_cli("integrity.py", ["system-apply", "--patch-id", "PATCH_E2E_01", "--qa-receipt", str(qa_rcpt)])
        self.assertEqual(rc_ap, 0, (out_ap, err_ap))
        self.assertEqual(out_ap["status"], "APPLIED_VERIFIED")
        self.assertEqual(out_ap["rules_version"], 2)


if __name__ == "__main__":
    unittest.main()
