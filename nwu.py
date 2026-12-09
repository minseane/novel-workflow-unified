#!/usr/bin/env python3
"""Thin zero-dependency root CLI launcher for Novel Workflow Unified (NWU).

Pins repository root on sys.path[0], validates NWU_ROOT/--workspace fail-closed,
rejects site-packages/dist-packages as false workspaces, forces GIT_TERMINAL_PROMPT=0,
and dispatches workflow/helpers/*.py while keeping direct script calls 100% compatible.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
import tomllib
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent
WIN_SOFT_PATH_WARN_LEN = 120
SITE_PACKAGES_PARTS = frozenset({"site-packages", "dist-packages"})
_FALLBACK_VERSION = "1.3.0"

HELPER_MAP: dict[str, str] = {
    "batch": "workflow.helpers.batch",
    "integrity": "workflow.helpers.integrity",
    "patch": "workflow.helpers.guarded_patch",
    "export": "workflow.helpers.export",
    "radar": "workflow.helpers.radar",
}


def _is_site_packages_path(candidate: Path) -> bool:
    return any(part.lower() in SITE_PACKAGES_PARTS for part in candidate.parts)


def _extract_cli_path_arg(rest: list[str], flag: str) -> str | None:
    prefix = f"{flag}="
    for idx, tok in enumerate(rest):
        if tok == "--":
            break
        if tok == flag:
            return rest[idx + 1] if idx + 1 < len(rest) else ""
        if tok.startswith(prefix):
            return tok[len(prefix) :]
    return None


def _has_cli_flag(rest: list[str], flag: str) -> bool:
    prefix = f"{flag}="
    for tok in rest:
        if tok == "--":
            break
        if tok == flag or tok.startswith(prefix):
            return True
    return False


def _resolve_version() -> str:
    pyp = DEFAULT_ROOT / "pyproject.toml"
    if pyp.is_file():
        try:
            ver = tomllib.loads(pyp.read_text(encoding="utf-8")).get("project", {}).get("version")
            if isinstance(ver, str) and ver.strip():
                return ver.strip()
        except Exception:
            pass
    return _FALLBACK_VERSION


def _validate_workspace_marker(candidate: Path, label: str) -> None:
    if _is_site_packages_path(candidate):
        sys.stderr.write(
            f"ERROR [SITE_PACKAGES_WORKSPACE_FORBIDDEN]: {label} resolves to Python site-packages, "
            "not a full NWU workspace. Pass --workspace <path> or set NWU_ROOT=<path>.\n"
        )
        raise SystemExit(2)
    marker = candidate / "WORKSPACE.json"
    if not (candidate.is_dir() and marker.is_file()):
        sys.stderr.write(f"ERROR [INVALID_WORKSPACE]: {label} is not a valid NWU workspace (missing WORKSPACE.json).\n")
        raise SystemExit(2)
    try:
        obj = json.loads(marker.read_text(encoding="utf-8"))
    except Exception as exc:
        sys.stderr.write(f"ERROR [INVALID_WORKSPACE]: {label} has corrupt WORKSPACE.json: {exc}\n")
        raise SystemExit(2)
    if (
        not isinstance(obj, dict)
        or type(obj.get("schema_version")) is not int
        or obj.get("schema_version") != 1
        or not isinstance(obj.get("workspace_id"), str)
        or not obj["workspace_id"].strip()
    ):
        sys.stderr.write(f"ERROR [INVALID_WORKSPACE]: {label} has invalid WORKSPACE.json schema.\n")
        raise SystemExit(2)


def resolve_nwu_root() -> Path:
    env_val = os.environ.get("NWU_ROOT")
    if env_val is not None and env_val != "":
        candidate = Path(env_val).resolve()
        _validate_workspace_marker(candidate, f"NWU_ROOT={env_val!r}")
        return candidate
    if _is_site_packages_path(DEFAULT_ROOT):
        sys.stderr.write(
            f"ERROR [SITE_PACKAGES_WORKSPACE_FORBIDDEN]: NWU root {DEFAULT_ROOT} is inside Python site-packages. "
            "Pass --workspace <path> or set NWU_ROOT=<path> pointing to a full NWU workspace.\n"
        )
        raise SystemExit(2)
    _validate_workspace_marker(DEFAULT_ROOT, f"NWU installation root {DEFAULT_ROOT}")
    return DEFAULT_ROOT


def _print_help() -> None:
    ver = _resolve_version()
    sys.stdout.write(
        f"Novel Workflow Unified (NWU v{ver})\n"
        "Zero-dependency Python 3.11-3.15 stdlib CLI launcher (workflow/helpers/*.py remain directly callable).\n\n"
        "Usage:\n"
        "  python -B nwu.py <group> [args...]\n\n"
        "Groups:\n"
        "  batch      Novel onboarding, clean-source, diff-view, estimate, prefs, presets & batch lifecycle\n"
        "  integrity  W2 adapter projection/verification, W3_DIRECT validation/merge, RAW0 intake & Gate A51\n"
        "  patch      Guarded Reader patching, /save-edits, Tier-2 delta commits, rollback & history compaction\n"
        "  export     W5 multi-format & surgical --publish-only export, freeze-exports & hybrid /wiki export\n"
        "  radar      Deterministic Layer-1 zh->vi radar, Layer-3 sweep-family & read-only sweep-posted\n"
        "  --version  Print NWU version\n"
    )


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    env_val = os.environ.get("NWU_ROOT")
    env_root: Path | None = None
    if env_val is not None and env_val != "":
        env_root = Path(env_val).resolve()
        _validate_workspace_marker(env_root, f"NWU_ROOT={env_val!r}")

    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help", "help"}:
        _print_help()
        return 0
    if args[0] in {"-V", "--version", "version"}:
        sys.stdout.write(f"nwu {_resolve_version()}\n")
        return 0

    group = args[0]
    rest = args[1:]
    if group not in HELPER_MAP:
        sys.stderr.write(f"ERROR: Unknown NWU command group {group!r}. Run 'python -B nwu.py --help'.\n")
        return 2

    def _strip_workspace_flag(argv_list: list[str]) -> list[str]:
        out_l: list[str] = []
        i = 0
        while i < len(argv_list):
            tok = argv_list[i]
            if tok == "--workspace":
                i += 2
                continue
            if tok.startswith("--workspace="):
                i += 1
                continue
            out_l.append(tok)
            i += 1
        return out_l

    is_sub_help = "-h" in rest or "--help" in rest
    explicit_ws = _extract_cli_path_arg(rest, "--workspace")
    root: Path | None
    if is_sub_help:
        root = None
    elif explicit_ws is not None:
        if not explicit_ws.strip():
            sys.stderr.write("ERROR: --workspace requires a non-empty workspace path.\n")
            return 2
        cand = Path(explicit_ws).resolve()
        _validate_workspace_marker(cand, f"--workspace={explicit_ws!r}")
        root = cand
        rest = _strip_workspace_flag(rest)
    elif env_root is not None:
        root = env_root
    else:
        root = resolve_nwu_root()

    if root is not None and os.name == "nt" and len(str(root)) > WIN_SOFT_PATH_WARN_LEN:
        sys.stderr.write(
            f"WARNING: Workspace path length ({len(str(root))} chars) exceeds {WIN_SOFT_PATH_WARN_LEN} chars on Windows.\n"
        )

    default_str = str(DEFAULT_ROOT)
    if not sys.path or sys.path[0] != default_str:
        sys.path.insert(0, default_str)

    if root is not None and not is_sub_help:
        rest = ["--workspace", str(root)] + rest

    mod = importlib.import_module(HELPER_MAP[group])
    return int(mod.main(rest))


if __name__ == "__main__":
    raise SystemExit(main())
