"""End-to-End Integration & IDE Discovery Test Suite for NWU.

100% Python 3 standard library, explicit UTF-8, novel-agnostic synthetic fixtures.
All write/runtime tests execute exclusively inside isolated TemporaryDirectory
sandboxes (never mutating live novels/ or shared/ in the repository).
"""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflow.helpers import _common as cm  # noqa: E402
from workflow.helpers import batch as h_batch  # noqa: E402
from workflow.helpers import export as h_export  # noqa: E402
from workflow.helpers import guarded_patch as h_patch  # noqa: E402
from workflow.helpers import integrity as h_integrity  # noqa: E402
from workflow.helpers import radar as h_radar  # noqa: E402
from workflow.publishers import hako as h_publish  # noqa: E402
from workflow.tests import validate_schemas as vs  # noqa: E402
from workflow.tests.test_build2_parity import _has_live_retired_entries  # noqa: E402


class TestProductRootIDEDiscoveryAndParity(unittest.TestCase):
    def test_roles(self):
        self.assertEqual({f.parent.name for f in (REPO_ROOT/".agents/skills").glob("*/SKILL.md")},
                         {"nwu-asset-localization","nwu-scene-illustrator"})
        for stage in ["NEW","W1_SOURCE","W2_TERMINOLOGY","W3_DIRECT","W4_READER_QA","W5_CORRECTION_EXPORT","W6_LEARNING"]:
            self.assertTrue((REPO_ROOT/"workflow/stages"/(stage+".md")).is_file())
        self.assertTrue((REPO_ROOT/"workflow/craft/zh-vi-craft.md").is_file())
        for name in ["w1-source-auditor","w2-glossary-miner","w3-chunk-translator",
                     "w4-chunk-semantic-reviewer","w4-failure-family-hunter","independent-qa-reviewer"]:
            self.assertTrue((REPO_ROOT/"workflow/subagents"/(name+".md")).is_file())
        self.assertFalse(_has_live_retired_entries(REPO_ROOT / "workflow/subagents/qa"))
        self.assertFalse(_has_live_retired_entries(REPO_ROOT / "workflow/adapters"))

    def test_zero_dead_links_cli_parity_and_doc_schema_alignment(self) -> None:
        # Build real parser CLI contract by introspecting all 6 helper/publisher build_parser() entry points
        cli_contract: dict[str, dict[str, set[str]]] = {}
        for h_name, mod in (
            ("batch", h_batch),
            ("integrity", h_integrity),
            ("guarded_patch", h_patch),
            ("export", h_export),
            ("radar", h_radar),
            ("publish", h_publish),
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
                            if isinstance(sa, argparse._SubParsersAction):
                                for nested_sp in sa.choices.values():
                                    for nsa in nested_sp._actions:
                                        opts.update(nsa.option_strings)
                        sub_map[sub_name] = opts
                else:
                    global_opts.update(act.option_strings)
            for sub_name in sub_map:
                sub_map[sub_name].update(global_opts)
            cli_contract[h_name] = sub_map

        # Scope Markdown scan strictly to public tracked Core + templates + presets (never private novels/ or user_config/)
        md_candidates: list[Path] = []
        for root_file in ("CLAUDE.md", "README.md", "START_HERE.md", "UPGRADE.md", "CHANGELOG.md", "AGENTS.md"):
            fp = REPO_ROOT / root_file
            if fp.is_file():
                md_candidates.append(fp)
        for root_dir in ("docs", ".agents", "presets", "workflow", "novels/_template"):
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
        cli_re = re.compile(r"\b(?:nwu\.py\s+(batch|integrity|patch|export|radar|publish)|(?:workflow/helpers/)?(batch|integrity|guarded_patch|export|radar)\.py)\s+([a-z][a-z0-9-]*)([^\n`\"]*)")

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
                    h_name, sub_cmd, tail = m.group(1) or m.group(2), m.group(3), m.group(4)
                    if h_name=="patch": h_name="guarded_patch"
                    self.assertIn(sub_cmd, cli_contract[h_name], f"Unknown subcommand {h_name}.py {sub_cmd} in {rel_mf}")
                    known_flags = cli_contract[h_name][sub_cmd]
                    for flag in re.findall(r"--[a-z0-9-]+", tail):
                        self.assertIn(flag, known_flags, f"Unknown flag {flag} on {h_name}.py {sub_cmd} in {rel_mf}")

            # 3. Zero stale schema field suffixes or retired QA card paths in docs (log path + line number only)
            for ln_no, ln in enumerate(txt.splitlines(), 1):
                for tok in stale_sha_tokens:
                    self.assertNotIn(tok, ln, f"Stale SHA field {tok} in {rel_mf}:{ln_no}")
            if rel_mf != "CHANGELOG.md":
                self.assertNotIn("subagents/qa/", txt, f"Retired QA card path in {rel_mf}")
                self.assertNotIn("w4-blind-reader.md", txt, f"Retired blind-reader path in {rel_mf}")

            if rel_mf == "workflow/stages/W2_TERMINOLOGY.md":
                self.assertIsNone(legacy_scope_re.search(txt), f"Legacy scope token in {rel_mf}")

    def test_system_versions_matches_live_core_tracked_roots(self) -> None:
        sv_path = REPO_ROOT / "shared" / "system_patches" / "SYSTEM_VERSIONS.json"
        sv_doc = json.loads(sv_path.read_text(encoding="utf-8"))
        sv_schema = vs.load_schema(REPO_ROOT / "workflow" / "schemas", "SYSTEM_VERSIONS.schema.json")
        self.assertEqual(vs.validate_json_schema(sv_doc, sv_schema), [])
        self.assertEqual(vs.validate_system_versions_invariants(sv_doc), [])
        live_tracked = cm.collect_tracked_core_files(REPO_ROOT)
        self.assertEqual(sv_doc["tracked_files"], live_tracked)

    def test_licence_and_public_boundaries(self) -> None:
        """Verify AGPL-3.0-only legal/FSF Output Ownership parity and fail-closed Public Exporter inputs."""
        import tomllib

        pyp = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        proj = pyp.get("project") or {}
        self.assertEqual(proj.get("license"), "AGPL-3.0-only")
        self.assertEqual(proj.get("dependencies"), [])

        for req_legal in ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.json", "THIRD_PARTY_LICENSES.md", "CONTRIBUTING.md"):
            self.assertTrue((REPO_ROOT / req_legal).is_file(), f"Missing legal/governance file: {req_legal}")

        from tools import export_public_nwu as exp
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            self.assertFalse(exp._is_reparse_or_symlink(root))
            ws=root/"WORKSPACE.json"
            # A local upgrade can preserve a private registry and a separate candidate.
            # Exercise the public fixture in this temp dir without changing the real marker.
            public = json.loads((REPO_ROOT/ws.name).read_bytes())
            public["novel_isolation"]["registered_novels"] = []
            public["release"]["candidate_release"] = public["release"]["active_version"]
            ws.write_text(json.dumps(public), encoding="utf8")
            self.assertTrue(exp._is_verified_exporter_dest(root))
            self.assertFalse(exp._is_reparse_or_symlink(ws))
            with patch.object(Path, "lstat",side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    exp._is_reparse_or_symlink(ws)
            if os.name=="nt":
                import ctypes
                for attrs in (-1,0xffffffff,0x400):
                    with patch.object(ctypes.windll.kernel32,"GetFileAttributesW",return_value=attrs):
                        if attrs==0x400:
                            self.assertTrue(exp._is_reparse_or_symlink(ws))
                        else:
                            with self.assertRaises(OSError):
                                exp._is_reparse_or_symlink(ws)
            clean=ws.read_bytes()
            separate = dict(public["release"], candidate_release="v0.0.0")
            for key,val in (("novel_isolation",{"registered_novels":["private"]}),("owner","personal"),("release",separate)):
                ws.write_text(json.dumps(dict(json.loads(clean),**{key:val})),encoding="utf8")
                with self.assertRaises(ValueError):
                    exp._load_workspace_active_version(root)
                self.assertFalse(exp._is_verified_exporter_dest(root))
            ws.write_bytes(clean)
            private=root/"novels/private"
            private.mkdir(parents=True)
            self.assertFalse(exp._is_verified_exporter_dest(root))
            self.assertEqual(ws.read_bytes(),clean)
