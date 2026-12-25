#!/usr/bin/env python3
"""Allowlist-only, staged, idempotent, fail-closed 1-way Public Exporter for Novel Workflow Unified (NWU).

Pure Python 3.11-3.15 standard library (zero third-party dependencies).
Exports a clean, standalone, zero-leak Public repository from an operational NWU workspace
while keeping private novels (`novels/<novel_id>/`), `user_config/`, local git history,
and historical local `releases/` untouched on disk.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
import tempfile
import tomllib
import uuid
from pathlib import Path
from typing import Any

EXPECTED_OUTPUT_OWNERSHIP = (
    "NWU claims no copyright or copyleft over user source texts, glossaries, style guides, "
    "or translated outputs solely because they were generated or processed with NWU. "
    "All rights and obligations in the underlying source works, third-party materials, and any "
    "output containing substantial portions of NWU program code remain governed by their respective terms."
)

ALLOWLIST_ROOT_FILES: tuple[str, ...] = (
    ".gitattributes",
    ".gitignore",
    "AGENTS.md",
    "CHANGELOG.md",
    "CLAUDE.md",
    "CONTRIBUTING.md",
    "LICENSE",
    "NOTICE",
    "README.md",
    "START_HERE.md",
    "THIRD_PARTY_LICENSES.md",
    "THIRD_PARTY_NOTICES.json",
    "UPGRADE.md",
    "WORKSPACE.json",
    "nwu.py",
    "pyproject.toml",
)

ALLOWLIST_DIRS: tuple[str, ...] = (
    ".agents",
    ".github",
    "assets",
    "docs",
    "novels/_template",
    "presets",
    "tools",
    "workflow",
)

SHARED_PATCH_KEEP_FILES: tuple[str, ...] = (
    "shared/system_patches/SYSTEM_VERSIONS.json",
    "shared/system_patches/CHANGELOG.jsonl",
    "shared/system_patches/applied/.gitkeep",
    "shared/system_patches/backups/.gitkeep",
    "shared/system_patches/pending/.gitkeep",
)

_SKIP_DIR_NAMES = frozenset({"__pycache__", ".git", ".pytest_cache", ".mypy_cache", "dist", "build", ".tmp.driveupload", ".tmp.drivedownload", "_drive_superseded", "_gemini_tasks"})
EXPORT_MANIFEST_FILENAME = ".nwu_export_manifest.json"
_BINARY_SUFFIXES = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2",
    ".pdf", ".zip", ".whl", ".gz", ".epub", ".docx",
})

# Generic public hygiene rules only (zero operator-specific identifiers embedded in public code).
_SECRET_LEAK_RE = re.compile(
    r"gh[pousr]_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|"
    + "\x2d----BEGIN [A-Z ]*PRIVATE KEY\x2d----"
)
_HOME_PATH_RE = re.compile(
    r"(?:[A-Za-z]:[/\\]Users[/\\][^/\\\s\"'`<>]+|/(?:Users|home)/[^/\s\"'`<>]+)"
)
_WIN_DRIVE_PATH_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:[/\\][A-Za-z0-9_.-]+")
_STUB_RE = re.compile(r"\[\[FILL:|\bTO" + r"DO\b|\bTB" + r"D\b")


def _is_reparse_or_symlink(path: Path) -> bool:
    try:
        st = path.lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    if os.name == "nt":
        import ctypes

        attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
        if (attrs & 0xFFFFFFFF) == 0xFFFFFFFF:
            raise ctypes.WinError(ctypes.windll.kernel32.GetLastError())
        if attrs & 0x0400:  # FILE_ATTRIBUTE_REPARSE_POINT
            return True
    return False


def _assert_safe_tree_no_links(root: Path, target: Path) -> None:
    root_real = root.resolve(strict=True)
    rel = target.relative_to(root) if target.is_absolute() else target
    cur = root_real
    for part in rel.parts:
        cur = cur / part
        if _is_reparse_or_symlink(cur):
            raise ValueError(f"SYMLINK_OR_JUNCTION_FORBIDDEN: {cur}")
    if target.exists():
        resolved = target.resolve(strict=True)
        if not resolved.is_relative_to(root_real):
            raise ValueError(f"PATH_ESCAPE_FORBIDDEN: {target} -> {resolved}")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _public_workspace(raw: bytes) -> dict[str, Any]:
    """Only the neutral distribution template may cross this boundary."""
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("DUPLICATE_WORKSPACE_KEY")
        return obj

    doc = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    if not isinstance(doc, dict) or not isinstance(doc.get("release"), dict):
        raise ValueError("INVALID_PUBLIC_WORKSPACE")
    version = doc["release"].get("active_version")
    date = doc.get("updated_date")
    if not re.fullmatch(r"v[0-9]+\.[0-9]+(?:\.[0-9]+)?", str(version)) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(date)):
        raise ValueError("INVALID_DISTRIBUTION_VERSION")
    expected = {'schema_version': 2,
     'workspace_id': 'nwu-standalone-workspace',
     'name': 'Novel Workflow Unified',
     'workspace_type': 'standalone_generic_novel_workflow',
     'external_translation_lane': {'nwu_stage': False,
                                   'operator': 'user',
                                   'input_zip_members': ['SOURCE_CLEAN.txt',
                                                         'BATCH_GLOSSARY.json',
                                                         'STYLE.yaml'],
                                   'output_artifact': 'RAW0',
                                   'raw0_intake_policy': 'auto_detect_vietnamese_and_tbl_suffix_zero_ceremony'},
     'direct_translation_lane': {'nwu_stage': True,
                                 'stage_id': 'W3_DIRECT',
                                 'skill_path': 'workflow/stages/W3_DIRECT.md',
                                 'worker_brief': 'workflow/subagents/w3-chunk-translator.md',
                                 'output_artifact': 'RAW0'},
     'novel_isolation': {'novels_root': 'novels',
                         'template_path': 'novels/_template',
                         'registered_novels': []},
     'release': {'active_version': version, 'candidate_release': version, 'releases_dir': 'releases'},
     'updated_date': date}
    if json.dumps(doc,sort_keys=True) != json.dumps(expected,sort_keys=True):
        raise ValueError("PRIVATE_OR_CUSTOM_WORKSPACE")
    return doc


def _load_workspace_active_version(root: Path) -> str:
    ws_path = root / "WORKSPACE.json"
    if not ws_path.is_file() or _is_reparse_or_symlink(ws_path):
        raise ValueError(f"WORKSPACE_JSON_MISSING: {ws_path}")
    ws_doc = _public_workspace(ws_path.read_bytes())
    ver = str((ws_doc.get("release") or {}).get("active_version") or "").strip()
    if not re.match(r"\Av[0-9]+\.[0-9]+(?:\.[0-9]+)?\Z", ver):
        raise ValueError(f"INVALID_ACTIVE_VERSION: {ver!r}")
    return ver


def _load_extra_denylist_patterns(denylist_file: Path | None) -> list[tuple[int, re.Pattern[str]]]:
    """Load optional operator-local regex patterns (never bundled into public repo)."""
    if denylist_file is None:
        return []
    if not denylist_file.is_file() or _is_reparse_or_symlink(denylist_file):
        raise ValueError(f"INVALID_DENYLIST_FILE: {denylist_file}")
    out: list[tuple[int, re.Pattern[str]]] = []
    for line_no, raw_line in enumerate(denylist_file.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        out.append((line_no, re.compile(line, re.IGNORECASE)))
    if not out:
        raise ValueError(f"EMPTY_DENYLIST_FILE: {denylist_file}")
    return out


def _collect_allowlisted_files(source: Path, *, source_only: bool = False) -> dict[str, bytes]:
    """Read exact allowlisted public files into memory after fail-closed containment checks."""
    src = source.resolve(strict=True)
    active_ver = _load_workspace_active_version(src)
    collected: dict[str, bytes] = {}

    def _add_file(rel_posix: str) -> None:
        fp = src / rel_posix
        _assert_safe_tree_no_links(src, fp)
        if not fp.is_file():
            raise ValueError(f"MISSING_ALLOWLISTED_FILE: {rel_posix}")
        collected[rel_posix] = fp.read_bytes()
        if rel_posix == "WORKSPACE.json":
            _public_workspace(collected[rel_posix])

    for rel in ALLOWLIST_ROOT_FILES:
        _add_file(rel)

    for rel_dir in ALLOWLIST_DIRS:
        base = src / rel_dir
        _assert_safe_tree_no_links(src, base)
        if not base.is_dir():
            raise ValueError(f"MISSING_ALLOWLISTED_DIR: {rel_dir}")
        for dirpath, dirnames, filenames in os.walk(base, topdown=True, followlinks=False):
            dp = Path(dirpath)
            dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIR_NAMES)
            for dname in dirnames:
                _assert_safe_tree_no_links(src, dp / dname)
            for fname in sorted(filenames):
                if fname.endswith(".pyc") or fname.lower() in {".ds_store", "desktop.ini", "thumbs.db"} or (fname.startswith(".") and ".tmp." in fname):
                    continue
                fp = dp / fname
                _assert_safe_tree_no_links(src, fp)
                rel_posix = fp.relative_to(src).as_posix()
                collected[rel_posix] = fp.read_bytes()
        if rel_posix == "WORKSPACE.json":
            _public_workspace(collected[rel_posix])

    for rel in SHARED_PATCH_KEEP_FILES:
        if rel.endswith(".jsonl") and not (src / rel).is_file():
            collected[rel] = b""
        else:
            _add_file(rel)

    rel_keep = src / "releases" / ".gitkeep"
    if rel_keep.is_file() and not _is_reparse_or_symlink(rel_keep):
        collected["releases/.gitkeep"] = rel_keep.read_bytes()
    else:
        collected["releases/.gitkeep"] = b""

    prev_keep = src / "_drive_superseded" / "previews" / ".gitkeep"
    if prev_keep.is_file() and not _is_reparse_or_symlink(prev_keep):
        collected["_drive_superseded/previews/.gitkeep"] = prev_keep.read_bytes()
    else:
        collected["_drive_superseded/previews/.gitkeep"] = b""

    if source_only:
        return dict(sorted(collected.items()))
    active_rel_dir = src / "releases" / active_ver
    _assert_safe_tree_no_links(src, active_rel_dir)
    if not active_rel_dir.is_dir():
        raise ValueError(f"MISSING_ACTIVE_RELEASE_DIR: releases/{active_ver}")
    for req_rel_file in (
        f"releases/{active_ver}/RELEASE_MANIFEST.json",
    ):
        _add_file(req_rel_file)

    return dict(sorted(collected.items()))


def _is_regular_nonlink_file(path: Path) -> bool:
    try:
        st = path.lstat()
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode) or _is_reparse_or_symlink(path):
        return False
    return stat.S_ISREG(st.st_mode)


def _load_export_manifest(dst: Path) -> dict[str, str] | None:
    mp = dst / EXPORT_MANIFEST_FILENAME
    if not mp.exists() and not _is_reparse_or_symlink(mp):
        return None
    if not _is_regular_nonlink_file(mp):
        raise ValueError(f"SYMLINK_OR_INVALID_EXPORT_MANIFEST: {mp}")
    try:
        doc = json.loads(mp.read_bytes().decode("utf-8", errors="strict"))
    except Exception as exc:
        raise ValueError(f"CORRUPT_EXPORT_MANIFEST: {mp} ({exc})") from exc
    if not isinstance(doc, dict) or doc.get("schema_version") != 1 or not isinstance(doc.get("files"), dict):
        raise ValueError(f"INVALID_EXPORT_MANIFEST_SCHEMA: {mp}")
    out: dict[str, str] = {}
    for k, v in doc["files"].items():
        if isinstance(k, str) and isinstance(v, str) and re.match(r"\A[0-9a-f]{64}\Z", v):
            out[k] = v
    return out


def _compute_export_manifest_sha(dest: Path) -> tuple[str, int]:
    """Compute deterministic SHA-256 over all non-.git exported files in dest."""
    root = dest.resolve(strict=True)
    entries: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        dp = Path(dirpath)
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIR_NAMES)
        for fname in sorted(filenames):
            if fname.endswith(".pyc") or fname == ".DS_Store":
                continue
            fp = dp / fname
            if dp == root and fname in {".git", EXPORT_MANIFEST_FILENAME} and _is_regular_nonlink_file(fp):
                continue
            rel = fp.relative_to(root).as_posix()
            entries[rel] = _sha256_bytes(fp.read_bytes())
    canonical = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return _sha256_bytes(canonical), len(entries)


def _real_home_path_hits(text: str) -> list[str]:
    hits: list[str] = []
    for m in _HOME_PATH_RE.findall(text):
        seg = re.split(r"[/\\]", m)[-1].rstrip(",;:)")
        if seg in {"...", "you", "user", "username"} or seg.startswith(("<", "$", "%")):
            continue
        hits.append(m)
    return hits


def _load_module_from_root(root: Path, mod_name: str, rel_file: str) -> Any:
    path = root / rel_file
    spec = importlib.util.spec_from_file_location(mod_name, path)
    if spec is None or spec.loader is None:
        raise ValueError(f"UNABLE_TO_LOAD_MODULE: {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.modules.pop(mod_name, None)
    return mod


def verify_public_export(
    dest: Path,
    *,
    source: Path | None = None,
    extra_denylist: Path | None = None,
    source_only: bool = False,
) -> tuple[list[str], dict[str, Any]]:
    """Fail-closed verification of zero-leak, legal/FSF parity, structural purity, and functional parity."""
    _assert_no_symlink_components_raw(dest)
    if source is not None:
        _assert_no_symlink_components_raw(source)
    root = dest.resolve(strict=True)
    errors: list[str] = []
    extra_patterns = _load_extra_denylist_patterns(extra_denylist)

    # 1. Forbidden directories/files check
    if (root / "user_config").exists():
        errors.append("FORBIDDEN_USER_CONFIG_PRESENT")
    novels_dir = root / "novels"
    if not (novels_dir / "_template").is_dir():
        errors.append("MISSING_NOVELS_TEMPLATE")
    if novels_dir.is_dir():
        extra_novels = sorted(p.name for p in novels_dir.iterdir() if p.name != "_template")
        if extra_novels:
            errors.append(f"FORBIDDEN_PRIVATE_NOVELS_PRESENT: {extra_novels}")

    try:
        active_ver = _load_workspace_active_version(root)
    except Exception as exc:
        errors.append(str(exc))
        active_ver = ""

    rel_dir = root / "releases"
    if rel_dir.is_dir() and active_ver:
        permitted = {".gitkeep"} if source_only else {".gitkeep", active_ver}
        extra_releases = sorted(p.name for p in rel_dir.iterdir() if p.name not in permitted)
        if extra_releases:
            errors.append(f"FORBIDDEN_LEGACY_RELEASES_PRESENT: {extra_releases}")

    # 2. Walk every exported file: symlinks/junctions, case collisions, nested LICENSE*, secrets/leaks
    seen_lower: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        dp = Path(dirpath)
        for dname in sorted(dirnames):
            if _is_reparse_or_symlink(dp / dname):
                errors.append(f"SYMLINK_DIR_FORBIDDEN: {(dp / dname).relative_to(root).as_posix()}")
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIR_NAMES and not _is_reparse_or_symlink(dp / d))
        for fname in sorted(filenames):
            fp = dp / fname
            rel = fp.relative_to(root).as_posix()
            if _is_reparse_or_symlink(fp):
                errors.append(f"SYMLINK_FILE_FORBIDDEN: {rel}")
                continue
            if dp == root and fname in {".git", EXPORT_MANIFEST_FILENAME} and _is_regular_nonlink_file(fp):
                continue
            low = rel.lower()
            if low in seen_lower:
                errors.append(f"CASE_COLLISION: {seen_lower[low]} vs {rel}")
            seen_lower[low] = rel

            if "/" in rel and re.match(r"\A(?:LICENSE|COPYING)(?:\..+)?\Z", fname, re.IGNORECASE):
                errors.append(f"UNAPPROVED_NESTED_LICENSE: {rel}")
            if fname.startswith(".env") or fname in {".active_helpers.json", ".system.lock", ".novel_commit.lock"}:
                errors.append(f"FORBIDDEN_RUNTIME_OR_ENV_FILE: {rel}")
            for rule_line, cre in extra_patterns:
                if cre.search(rel):
                    errors.append(
                        f"DENYLIST_PATH_MATCH[rule_line_{rule_line}]: path_sha256={_sha256_bytes(rel.encode('utf-8'))[:16]}"
                    )

            if fp.suffix.lower() in _BINARY_SUFFIXES:
                continue
            try:
                text = fp.read_bytes().decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                errors.append(f"NON_UTF8_FILE: {rel} ({exc})")
                continue

            if _SECRET_LEAK_RE.search(text):
                errors.append(f"SECRET_LEAK_DETECTED: {rel}")
            home_hits = _real_home_path_hits(text)
            if home_hits:
                errors.append(f"PERSONAL_HOME_PATH_LEAK: {rel} -> {home_hits[:3]}")
            if not rel.startswith("workflow/tests/"):
                drive_hits = _WIN_DRIVE_PATH_RE.findall(text)
                if drive_hits:
                    errors.append(f"LOCAL_DRIVE_PATH_LEAK: {rel} -> {drive_hits[:3]}")
            if rel != "workflow/tests/test_authority_schemas.py" and _STUB_RE.search(text):
                errors.append(f"STUB_MARKER_DETECTED: {rel}")
            for rule_line, cre in extra_patterns:
                if cre.search(text):
                    errors.append(f"DENYLIST_CONTENT_MATCH[rule_line_{rule_line}]: {rel}")

    # 3. Legal & FSF Output Ownership Parity Gate
    lic_path = root / "LICENSE"
    if not lic_path.is_file():
        errors.append("MISSING_ROOT_LICENSE")
    else:
        lic_txt = lic_path.read_text(encoding="utf-8")
        if (
            "GNU AFFERO GENERAL PUBLIC LICENSE" not in lic_txt
            or "Version 3, 19 November 2007" not in lic_txt
            or "END OF TERMS AND CONDITIONS" not in lic_txt
            or len(lic_txt) < 30000
        ):
            errors.append("INVALID_OR_TRUNCATED_AGPL3_LICENSE")

    for rel_own in ("NOTICE", "README.md", "START_HERE.md"):
        p_own = root / rel_own
        if not p_own.is_file():
            errors.append(f"MISSING_OWNERSHIP_DOC: {rel_own}")
        elif EXPECTED_OUTPUT_OWNERSHIP not in p_own.read_text(encoding="utf-8"):
            errors.append(f"MISSING_EXACT_FSF_OUTPUT_OWNERSHIP: {rel_own}")

    tpn_path = root / "THIRD_PARTY_NOTICES.json"
    if not tpn_path.is_file():
        errors.append("MISSING_THIRD_PARTY_NOTICES_JSON")
    else:
        try:
            tpn = json.loads(tpn_path.read_text(encoding="utf-8"))
            if tpn.get("root_license") != "AGPL-3.0-only":
                errors.append(f"THIRD_PARTY_NOTICES_BAD_ROOT_LICENSE: {tpn.get('root_license')!r}")
            allowed = set(tpn.get("allowed_bundled_spdx") or [])
            for comp in tpn.get("components") or []:
                if comp.get("bundled") is True:
                    if comp.get("spdx_id") not in allowed:
                        errors.append(f"DISALLOWED_BUNDLED_SPDX: {comp.get('component')}:{comp.get('spdx_id')}")
                    lfile = comp.get("license_file")
                    if not lfile or not (root / str(lfile)).is_file():
                        errors.append(f"MISSING_BUNDLED_LICENSE_FILE: {comp.get('component')}:{lfile}")
        except Exception as exc:
            errors.append(f"INVALID_THIRD_PARTY_NOTICES_JSON: {exc}")

    pyp_path = root / "pyproject.toml"
    if not pyp_path.is_file():
        errors.append("MISSING_PYPROJECT_TOML")
    else:
        pyp = tomllib.loads(pyp_path.read_text(encoding="utf-8"))
        proj = pyp.get("project") or {}
        if proj.get("license") != "AGPL-3.0-only":
            errors.append(f"PYPROJECT_LICENSE_MISMATCH: {proj.get('license')!r}")
        if proj.get("dependencies") != []:
            errors.append(f"PYPROJECT_NONEMPTY_DEPENDENCIES: {proj.get('dependencies')!r}")
        if active_ver and f"v{proj.get('version')}" != active_ver:
            errors.append(f"PYPROJECT_WORKSPACE_VERSION_MISMATCH: v{proj.get('version')} vs {active_ver}")

    # 4. Functional Core & Release Manifest Parity Gate
    dest_tracked: dict[str, dict[str, Any]] = {}
    try:
        vs_mod = _load_module_from_root(root, "_nwu_export_vs_dest", "workflow/tests/validate_schemas.py")
        cm_mod = _load_module_from_root(root, "_nwu_export_cm_dest", "workflow/helpers/_common.py")
        ws_doc = vs_mod.strict_json_loads((root / "WORKSPACE.json").read_text(encoding="utf-8"))
        ws_schema = vs_mod.load_schema(root / "workflow" / "schemas", "WORKSPACE.schema.json", ws_doc)
        errors.extend(vs_mod.validate_json_schema(ws_doc, ws_schema))
        errors.extend(vs_mod.validate_workspace_invariants(ws_doc, workspace_root=root))

        sv_doc = vs_mod.strict_json_loads((root / "shared" / "system_patches" / "SYSTEM_VERSIONS.json").read_text(encoding="utf-8"))
        sv_schema = vs_mod.load_schema(root / "workflow" / "schemas", "SYSTEM_VERSIONS.schema.json")
        errors.extend(vs_mod.validate_json_schema(sv_doc, sv_schema))
        errors.extend(vs_mod.validate_system_versions_invariants(sv_doc))

        dest_tracked = cm_mod.collect_tracked_core_files(root)
        if sv_doc.get("tracked_files") != dest_tracked:
            errors.append("SYSTEM_VERSIONS_TRACKED_FILES_DRIFT")

        if active_ver and not source_only:
            man_path = root / "releases" / active_ver / "RELEASE_MANIFEST.json"
            if man_path.is_file():
                man_doc = vs_mod.strict_json_loads(man_path.read_text(encoding="utf-8"))
                errors.extend(vs_mod.validate_release_manifest_invariants(man_doc))
                errors.extend(vs_mod.validate_json_schema(man_doc, vs_mod.load_schema(root / "workflow" / "schemas", "RELEASE_MANIFEST.schema.json")))
                if man_doc.get("version") != active_ver:
                    errors.append("RELEASE_VERSION_MISMATCH")
                if man_doc.get("core_files") != dest_tracked:
                    errors.append(f"RELEASE_MANIFEST_CORE_FILES_DRIFT: {active_ver}")
            else:
                errors.append(f"MISSING_RELEASE_MANIFEST: {active_ver}")

        if source is not None:
            src_root = source.resolve(strict=True)
            cm_src = _load_module_from_root(src_root, "_nwu_export_cm_src", "workflow/helpers/_common.py")
            src_tracked = cm_src.collect_tracked_core_files(src_root)
            if src_tracked != dest_tracked:
                errors.append("SOURCE_DEST_CORE_PARITY_MISMATCH")
    except Exception as exc:
        errors.append(f"PARITY_VALIDATION_EXCEPTION: {exc}")

    manifest_sha, file_count = _compute_export_manifest_sha(root)
    return errors, {
        "dest": str(root),
        "active_version": active_ver,
        "source_only": source_only,
        "exported_files": file_count,
        "core_tracked_files": len(dest_tracked),
        "manifest_sha256": manifest_sha,
        "errors_count": len(errors),
    }


def _is_verified_exporter_dest(dst: Path) -> bool:
    """Confirm an existing non-empty destination is a clean NWU public export (never an operational workspace)."""
    if not dst.exists():
        return True
    non_git = [p for p in dst.iterdir() if p.name != ".git"]
    if not non_git:
        return True
    # Refuse immediately if dst looks like an operational workspace containing private novels, user_config, or multi-release history
    if (dst / "user_config").exists():
        return False
    novels_dir = dst / "novels"
    if novels_dir.is_dir() and any(p.name != "_template" for p in novels_dir.iterdir()):
        return False
    ws_p = dst / "WORKSPACE.json"
    if not ws_p.is_file() or _is_reparse_or_symlink(ws_p):
        return False
    try:
        ws_doc = _public_workspace(ws_p.read_bytes())
    except Exception:
        return False
    if ws_doc.get("workspace_id") != "nwu-standalone-workspace":
        return False
    active_ver = str((ws_doc.get("release") or {}).get("active_version") or "").strip()
    rel_dir = dst / "releases"
    if rel_dir.is_dir() and any(p.name not in {".gitkeep", active_ver} for p in rel_dir.iterdir()):
        return False
    return True


_DARWIN_SYSTEM_ROOT_SYMLINKS = frozenset({"/var", "/tmp", "/etc"})


def _assert_no_symlink_components_raw(path: Path) -> None:
    """Walk raw uncollapsed path components (no abspath/normpath '..' collapse) and reject symlinks/junctions."""
    if path.is_absolute():
        parts = path.parts
        if not parts:
            return
        cur = Path(parts[0])
        tail = parts[1:]
    else:
        cur = Path.cwd().resolve()
        tail = path.parts
    for part in tail:
        if part in ("", "."):
            continue
        cur = cur / part
        if part == "..":
            continue
        if sys.platform == "darwin" and cur.as_posix() in _DARWIN_SYSTEM_ROOT_SYMLINKS:
            continue
        if _is_reparse_or_symlink(cur):
            raise ValueError(f"SYMLINK_OR_JUNCTION_DEST_FORBIDDEN: {cur}")


def export_public_nwu(
    source: Path,
    dest: Path,
    *,
    extra_denylist: Path | None = None,
    prune_unmanaged: bool = False,
    source_only: bool = False,
) -> dict[str, Any]:
    """Perform staged, verified-before-write, idempotent, fail-closed 1-way export to clean Public dest."""
    _assert_no_symlink_components_raw(dest)
    src = source.resolve(strict=True)
    dst = dest.resolve(strict=False)
    if dst == src or dst.is_relative_to(src) or src.is_relative_to(dst):
        raise ValueError(f"DEST_MUST_BE_DISJOINT_FROM_SOURCE: src={src}, dst={dst}")

    if dst.exists():
        if _is_reparse_or_symlink(dst) or not dst.is_dir():
            raise ValueError(f"INVALID_DEST_DIR: {dst}")
        if not _is_verified_exporter_dest(dst):
            raise ValueError(
                f"DEST_NOT_EMPTY_UNKNOWN_OR_OPERATIONAL_DIR: refusing to prune/overwrite {dst}"
            )

    if source_only and (dst / "releases").exists():
        _assert_safe_tree_no_links(dst, dst / "releases")
        if any(item.name != ".gitkeep" for item in (dst / "releases").iterdir()):
            raise ValueError("Source-only export requires a destination without releases.")
    files_map = _collect_allowlisted_files(src, source_only=source_only)

    # Stage & verify 100% in an isolated TemporaryDirectory BEFORE mutating dst!
    with tempfile.TemporaryDirectory(prefix="nwu_export_stage_") as stage_tmp:
        stage_root = Path(stage_tmp) / "staged"
        stage_root.mkdir()
        for rel, raw in files_map.items():
            target = stage_root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)

        stage_errors, stage_summary = verify_public_export(
            stage_root,
            source=src,
            extra_denylist=extra_denylist,
            source_only=source_only,
        )
        if stage_errors:
            stage_summary["dest"] = str(dst)
            stage_summary["written_files"] = 0
            stage_summary["unchanged_files"] = 0
            stage_summary["status"] = "FAIL"
            stage_summary["errors"] = stage_errors
            return stage_summary

    # Only after 100% of staging checks PASS, preflight-check existing dst for any symlinks/junctions AND unmanaged files BEFORE pruning!
    keep_set = set(files_map.keys())
    prune_candidates: list[tuple[Path, str | None]] = []
    if dst.exists():
        prev_manifest = _load_export_manifest(dst)
        unmanaged_files: list[str] = []
        for dirpath, dirnames, filenames in os.walk(dst, topdown=True, followlinks=False):
            dp = Path(dirpath)
            rel_dir = dp.relative_to(dst).as_posix()
            if rel_dir == ".git" or rel_dir.startswith(".git/"):
                dirnames[:] = []
                continue
            for dname in list(dirnames):
                if _is_reparse_or_symlink(dp / dname):
                    raise ValueError(f"SYMLINK_OR_JUNCTION_IN_DEST_FORBIDDEN: {(dp / dname).relative_to(dst).as_posix()}")
            dirnames[:] = [d for d in dirnames if d != ".git"]
            for fname in filenames:
                fp = dp / fname
                if _is_reparse_or_symlink(fp):
                    raise ValueError(f"SYMLINK_OR_JUNCTION_IN_DEST_FORBIDDEN: {fp.relative_to(dst).as_posix()}")
                if dp == dst and fname in {".git", EXPORT_MANIFEST_FILENAME} and _is_regular_nonlink_file(fp):
                    continue
                rel = fp.relative_to(dst).as_posix()
                if rel not in keep_set:
                    if prev_manifest is not None and rel in prev_manifest and _sha256_bytes(fp.read_bytes()) == prev_manifest[rel]:
                        prune_candidates.append((fp, prev_manifest[rel]))
                    elif prune_unmanaged:
                        prune_candidates.append((fp, None))
                    else:
                        unmanaged_files.append(rel)
        if unmanaged_files:
            raise ValueError(
                f"UNMANAGED_DEST_FILES_PRESENT: refusing to delete unmanaged or locally modified files in {dst}: {sorted(unmanaged_files)[:10]}"
            )
    else:
        dst.mkdir(parents=True, exist_ok=True)

    for fp, expected_sha in prune_candidates:
        if not fp.exists():
            continue
        if _is_reparse_or_symlink(fp) or not _is_regular_nonlink_file(fp):
            raise ValueError(f"SYMLINK_OR_JUNCTION_IN_DEST_FORBIDDEN: {fp.relative_to(dst).as_posix()}")
        if expected_sha is not None:
            # Non-overwriting 128-bit UUID quarantine -> verify exact SHA of isolated inode -> unlink, or non-overwriting os.link restore on drift!
            q_tmp = fp.parent / f".{fp.name}.prune.{os.getpid()}.{uuid.uuid4().hex}"
            try:
                os.link(fp, q_tmp)
                fp.unlink()
            except OSError:
                # Fallback if filesystem disallows hardlinks (e.g., FAT/exFAT); os.rename refuses overwrite on Windows
                if q_tmp.exists() or _is_reparse_or_symlink(q_tmp):
                    raise ValueError(f"QUARANTINE_COLLISION: {q_tmp.name}")
                os.rename(fp, q_tmp)
            if _sha256_bytes(q_tmp.read_bytes()) != expected_sha:
                try:
                    os.link(q_tmp, fp)
                except OSError:
                    # Do NOT overwrite any concurrently created file at fp; preserve q_tmp intact for operator inspection
                    pass
                else:
                    q_tmp.unlink()
                raise ValueError(f"CONCURRENT_DEST_FILE_MODIFIED_BEFORE_PRUNE: {fp.relative_to(dst).as_posix()}")
            q_tmp.unlink()
        else:
            fp.unlink()
    for dirpath, _dirnames, _filenames in os.walk(dst, topdown=False, followlinks=False):
        dp = Path(dirpath)
        rel_dir = dp.relative_to(dst).as_posix()
        if dp == dst or rel_dir == ".git" or rel_dir.startswith(".git/"):
            continue
        try:
            if not any(dp.iterdir()):
                dp.rmdir()
        except OSError:
            pass

    written = 0
    unchanged = 0
    for rel, raw in files_map.items():
        target = dst / rel
        _assert_safe_tree_no_links(dst, target)
        target.parent.mkdir(parents=True, exist_ok=True)
        _assert_safe_tree_no_links(dst, target)
        if target.is_file() and not _is_reparse_or_symlink(target) and target.read_bytes() == raw:
            unchanged += 1
            continue
        tmp = target.parent / f".{target.name}.tmp.{os.getpid()}"
        try:
            tmp.write_bytes(raw)
            os.replace(tmp, target)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
        written += 1

    final_errors, summary = verify_public_export(dst, source=src, extra_denylist=extra_denylist, source_only=source_only)
    if not final_errors:
        man_payload = json.dumps(
            {
                "schema_version": 1,
                "active_version": summary["active_version"],
                "manifest_sha256": summary["manifest_sha256"],
                "files": {rel: _sha256_bytes(raw) for rel, raw in sorted(files_map.items())},
            },
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8") + b"\n"
        man_path = dst / EXPORT_MANIFEST_FILENAME
        man_tmp = dst / f".{EXPORT_MANIFEST_FILENAME}.tmp.{os.getpid()}"
        try:
            man_tmp.write_bytes(man_payload)
            os.replace(man_tmp, man_path)
        finally:
            if man_tmp.exists():
                man_tmp.unlink(missing_ok=True)
    summary["written_files"] = written
    summary["unchanged_files"] = unchanged
    summary["status"] = "FAIL" if final_errors else "PASS"
    summary["errors"] = final_errors
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NWU 1-way allowlist Public Exporter & Fail-Closed Parity Verifier.")
    parser.add_argument("--source", default=None, help="Operational NWU source root (default: repo root of this script).")
    parser.add_argument("--dest", required=True, help="Target clean Public repository directory (or '.' with --verify-only).")
    parser.add_argument("--verify-only", action="store_true", help="Only run zero-leak, legal, and parity gates on --dest.")
    parser.add_argument("--source-only", action="store_true", help="Stage source without releases. Does not verify a release.")
    parser.add_argument("--extra-denylist", default=None, help="Optional operator-local regex denylist file (one regex per line).")
    parser.add_argument("--prune-unmanaged", action="store_true", help="Explicit opt-in to delete unmanaged files in --dest (e.g., one-time migration of a pre-manifest public clone).")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)

    script_root = Path(__file__).resolve().parents[1]
    dest_path = Path(args.dest)
    deny_path: Path | None = None
    if args.extra_denylist is not None:
        if not args.extra_denylist.strip():
            print("export_public_nwu: FAIL (EMPTY_DENYLIST_ARG)", file=sys.stderr)
            return 1
        deny_path = Path(args.extra_denylist)
    try:
        if args.verify_only:
            src_opt = Path(args.source) if args.source else None
            errors, summary = verify_public_export(dest_path, source=src_opt, extra_denylist=deny_path, source_only=args.source_only)
            summary["status"] = "FAIL" if errors else "PASS"
            summary["errors"] = errors
        else:
            src_path = Path(args.source) if args.source else script_root
            summary = export_public_nwu(
                src_path,
                dest_path,
                extra_denylist=deny_path,
                prune_unmanaged=bool(args.prune_unmanaged),
                source_only=args.source_only,
            )
    except Exception as exc:
        err_payload = {"status": "FAIL", "errors": [str(exc)]}
        if args.json:
            print(json.dumps(err_payload, ensure_ascii=False, indent=2))
        else:
            print(f"export_public_nwu: FAIL ({exc})", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        if summary["status"] == "PASS":
            print(
                f"export_public_nwu: PASS (version={summary['active_version']}, "
                f"files={summary['exported_files']}, core={summary['core_tracked_files']}, "
                f"manifest_sha256={summary['manifest_sha256'][:16]}...)"
            )
        else:
            print(f"export_public_nwu: FAIL ({len(summary['errors'])} errors):", file=sys.stderr)
            for e in summary["errors"]:
                print(f"  - {e}", file=sys.stderr)
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
