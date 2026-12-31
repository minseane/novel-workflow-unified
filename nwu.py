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
_FALLBACK_VERSION = "2.1.11"

HELPER_MAP: dict[str, str] = {
    "batch": "workflow.helpers.batch",
    "integrity": "workflow.helpers.integrity",
    "patch": "workflow.helpers.guarded_patch",
    "export": "workflow.helpers.export",
    "radar": "workflow.helpers.radar",
    "publish": "workflow.publishers.hako",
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
        or obj.get("schema_version") not in (1, 2)
        or obj.get("workspace_id") != "nwu-standalone-workspace"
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
        "  batch      Novel onboarding, clean-source, estimate, presets & batch lifecycle\n"
        "  integrity  W2 Direct input verification, W3_DIRECT validation/merge, RAW0 intake and upgrade recovery\n"
        "  patch      term, relation, apply-reader, bulk-replace\n"
        "  export     W5 multi-format & surgical --publish-only export\n"
        "  radar      Deterministic Layer-1 zh->vi radar, Layer-3 sweep-family\n"
        "  publish    Fast Hako (map | push | edit | pull | admin; optional Playwright)\n"
        "  upgrade    In-place zero-novel-copy Core upgrade from an official Release ZIP (--latest | --zip <path> | --check-reminder) [--check-only]\n"
        "  hydrate    Verify an external manifest and extract Core into a clean folder\n"
        "  diagnose   Read-only workspace, Python, helper-import, lock/WAL & upgrade health check (0 writes)\n"
        "  --version  Print NWU version\n"
    )


def _is_reparse_or_symlink_safe(p: Path) -> bool:
    try:
        if p.is_symlink():
            return True
        st = os.lstat(p)
        return bool(getattr(st, "st_file_attributes", 0) & 0x400)
    except OSError:
        return True


def _is_within_real(target: Path, base_real: str) -> bool:
    try:
        t_real = os.path.realpath(str(target))
        return os.path.commonpath([os.path.normcase(t_real), os.path.normcase(base_real)]) == os.path.normcase(base_real)
    except (OSError, ValueError):
        return False


def _run_diagnose(rest: list[str], env_root: Path | None) -> int:
    """Read-only workspace & runtime diagnostic (strictly separated from recovery; 0 writes/locks)."""
    as_json = "--json" in rest
    novel_filter = _extract_cli_path_arg(rest, "--novel")
    explicit_ws = _extract_cli_path_arg(rest, "--workspace")
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    py_supported = (3, 11) <= sys.version_info[:2] <= (3, 15)
    issues: list[str] = []
    next_steps: list[str] = []
    if not py_supported:
        issues.append(f"PYTHON_VERSION_UNSUPPORTED:{py_ver} (supported: 3.11-3.15)")
        next_steps.append("Install or select Python 3.11-3.15 on PATH (see UPGRADE.md).")

    ws_root: Path | None = None
    ws_valid = False
    ws_err: str | None = None
    cand = Path(explicit_ws).resolve() if explicit_ws else (env_root if env_root is not None else DEFAULT_ROOT)
    if _is_site_packages_path(cand):
        ws_err = f"SITE_PACKAGES_WORKSPACE_FORBIDDEN:{cand}"
    elif not (cand.is_dir() and (cand / "WORKSPACE.json").is_file()):
        ws_err = f"MISSING_WORKSPACE_JSON:{cand}"
    else:
        try:
            wdoc = json.loads((cand / "WORKSPACE.json").read_text(encoding="utf-8"))
            if isinstance(wdoc, dict) and type(wdoc.get("schema_version")) is int and wdoc["schema_version"] in (1, 2) and str(wdoc.get("workspace_id") or "").strip():
                ws_root = cand
                ws_valid = True
            else:
                ws_err = "INVALID_WORKSPACE_JSON_SCHEMA"
        except Exception as exc:
            ws_err = f"CORRUPT_WORKSPACE_JSON:{exc}"
    if ws_err:
        issues.append(ws_err)
        next_steps.append("Run from NWU repo root or pass --workspace <path> (Class 0 bootstrap fallback).")

    default_str = str(DEFAULT_ROOT)
    if not sys.path or sys.path[0] != default_str:
        sys.path.insert(0, default_str)
    helper_imports: dict[str, str] = {}
    diag_modules = dict(HELPER_MAP)
    for h_key, mod_name in diag_modules.items():
        try:
            importlib.import_module(mod_name)
            helper_imports[h_key] = "ok"
        except Exception as exc:
            helper_imports[h_key] = f"error:{type(exc).__name__}:{exc}"
            issues.append(f"HELPER_IMPORT_FAILED:{h_key}")

    sys_versions_ok = False
    upgrade_journal_pending = False
    novels_report: list[dict[str, object]] = []
    legacy = []
    preloaded_novels: dict[str, dict[str, object]] = {}
    if ws_root is not None:
        ws_real = os.path.realpath(str(ws_root))
        sp = ws_root / "shared" / "system_patches"
        sys_versions_ok = (sp / "SYSTEM_VERSIONS.json").is_file()
        if not sys_versions_ok:
            issues.append("MISSING_SYSTEM_VERSIONS_JSON")
        pend_dir = sp / "pending"
        if pend_dir.is_dir():
            upgrade_journal_pending = any(p.name.endswith("journal.json") for p in pend_dir.iterdir() if p.is_file())
            if upgrade_journal_pending:
                issues.append("UPGRADE_SWAP_JOURNAL_PENDING")
                next_steps.append("Run 'python -B nwu.py integrity upgrade-recover --patch-id <id> --json'.")
        novels_dir = ws_root / "novels"
        if not _is_reparse_or_symlink_safe(novels_dir) and novels_dir.is_dir() and _is_within_real(novels_dir, ws_real):
            for nd in sorted(novels_dir.iterdir()):
                if _is_reparse_or_symlink_safe(nd) or not nd.is_dir() or nd.name == "_template" or not _is_within_real(nd, ws_real):
                    continue
                if novel_filter and nd.name.casefold() != novel_filter.casefold():
                    continue
                master_ver: int | None = None
                fgen_val: int | None = None
                life_val: str | None = None
                prof_ok = False
                prof_doc: dict | None = None
                master_ok = False
                master_doc: dict | None = None
                auth_err = False
                try:
                    from workflow.helpers import _common as store
                    try:
                        mp = store.assert_no_junction_escape(nd / "MASTER_GLOSSARY.json", nd)
                        mdoc = store.read_json_file(mp)
                        if isinstance(mdoc, dict):
                            master_ok = True
                            master_doc = mdoc
                            sv = mdoc.get("schema_version")
                            if type(sv) is int and sv in (1, 2):
                                master_ver = sv
                            else:
                                auth_err = True
                            if mdoc.get("novel_id") != nd.name:
                                auth_err = True
                        else:
                            auth_err = True
                    except (OSError, ValueError, AttributeError, store.NWUError):
                        auth_err = True
                    try:
                        pp = store.assert_no_junction_escape(nd / "NOVEL_PROFILE.json", nd)
                        pdoc = store.read_json_file(pp)
                        if isinstance(pdoc, dict):
                            prof_ok = True
                            prof_doc = pdoc
                            psv = pdoc.get("schema_version")
                            if not (type(psv) is int and psv in (1, 2)):
                                auth_err = True
                            if pdoc.get("novel_id") != nd.name:
                                auth_err = True
                            fg = pdoc.get("foundation_gen")
                            if type(fg) is int and fg >= 1:
                                fgen_val = fg
                            ls = pdoc.get("lifecycle_status")
                            if isinstance(ls, str) and ls.strip():
                                life_val = ls
                        else:
                            auth_err = True
                    except (OSError, ValueError, AttributeError, store.NWUError):
                        auth_err = True
                    if master_ok and type(master_doc.get("schema_version")) is int and master_doc.get("schema_version") == 1 and master_doc.get("novel_id") == nd.name:
                        prof_matches = prof_ok and prof_doc.get("novel_id") == nd.name
                        if not prof_matches or prof_doc.get("lifecycle_status") not in ("completed", "archived"):
                            legacy.append((prof_doc.get("display_title") if prof_matches else None) or nd.name)
                except Exception:
                    auth_err = True
                preloaded_novels[nd.name] = {
                    "profile_ok": prof_ok,
                    "profile": prof_doc,
                    "master_ok": master_ok,
                    "master": master_doc,
                }
                issues.extend(_novel_issues(nd, preloaded_novels[nd.name]))
                wal_intents: list[Path] = []
                nd_real = os.path.realpath(str(nd))
                hist_dirs: list[Path] = []
                if (nd / "history").is_dir() and not (nd / "history").is_symlink():
                    hist_dirs.append(nd / "history")
                batches_d = nd / "batches"
                if batches_d.is_dir() and not batches_d.is_symlink():
                    for bhist in sorted(batches_d.glob("*/history")):
                        if bhist.is_dir() and not bhist.is_symlink():
                            hist_dirs.append(bhist)
                for hdir in hist_dirs:
                    for ip in sorted(hdir.glob("intent_*.json")):
                        if ip.is_symlink() or not ip.is_file():
                            continue
                        try:
                            ip_real = os.path.realpath(str(ip))
                            if os.path.commonpath([os.path.normcase(ip_real), os.path.normcase(nd_real)]) == os.path.normcase(nd_real):
                                wal_intents.append(ip)
                        except ValueError:
                            continue
                if wal_intents:
                    issues.append(f"PENDING_WAL_INTENTS:{nd.name}:{len(wal_intents)}")
                    next_steps.append(f"Check original write permission before running 'python -B nwu.py batch recover --novel {nd.name} --intent {wal_intents[0].name} --json' to recover WAL intents.")
                if auth_err:
                    issues.append(f"CHECK_NOVEL_AUTHORITY:{nd.name}")
                novels_report.append({
                    "novel_id": nd.name,
                    "pending_wal_intents": len(wal_intents),
                    "master_version": master_ver,
                    "foundation_gen": fgen_val,
                    "lifecycle_status": life_val,
                })

    pending_upgrades = {
        "legacy_master_novels": [],
        "legacy_config": [],
        "suggested_action": None,
        "current_foundation_gen": None,
        "foundation_review_novels": [],
    }
    if ws_valid and ws_root is not None:
        try:
            from workflow.helpers import integrity as _integ
            pending_upgrades = _integ._scan_pending_upgrades(
                ws_root, novel_filter=novel_filter, preloaded=preloaded_novels
            )
        except Exception:
            issues.append("PENDING_UPGRADES_SCAN_UNAVAILABLE")

    status = "OK" if not issues else ("ERROR" if (not py_supported or not ws_valid or any(v != "ok" for v in helper_imports.values())) else "WARN")
    payload = {
        "status": status,
        "read_only": True,
        "operation": "nwu.diagnose",
        "nwu_version": _resolve_version(),
        "python_version": py_ver,
        "python_supported": py_supported,
        "platform": sys.platform,
        "workspace_root": str(ws_root) if ws_root is not None else str(cand),
        "workspace_valid": ws_valid,
        "system_versions_present": sys_versions_ok,
        "upgrade_recovery_pending": upgrade_journal_pending,
        "helper_imports": helper_imports,
        "novels": novels_report,
        "legacy_novels": legacy,
        "pending_upgrades": pending_upgrades,
        "issues": issues,
        "recommended_next_steps": next_steps,
    }
    if as_json:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    else:
        sys.stdout.write(f"NWU diagnose [{status}] (read-only) | NWU v{payload['nwu_version']} | Python {py_ver} | workspace_valid={ws_valid} | issues={len(issues)}\n")
        for iss in issues:
            sys.stdout.write(f"  - ISSUE: {iss}\n")
        for step in next_steps:
            sys.stdout.write(f"  - NEXT:  {step}\n")
    return 0 if status != "ERROR" else 2


def hydrate(argv):
    import argparse, hashlib, stat, subprocess, zipfile
    parser = argparse.ArgumentParser(prog="nwu.py hydrate")
    for key in ("zip","target-dir","live-system-versions"):
        parser.add_argument("--"+key,required=True,type=Path)
    parser.add_argument("--json",action="store_true")
    opt = parser.parse_args(argv)
    target = opt.target_dir.absolute()
    try:
        trusted = opt.live_system_versions.read_bytes()
        manifest = json.loads(trusted)
        files = manifest["tracked_files"].copy()
        if any(name.split("/")[0].casefold() == "user_config" or
               name.casefold() == "workspace.json" for name in files):
            raise ValueError("Workspace state is not part of the hydration cache")
        digest = lambda data: hashlib.sha256(data).hexdigest()
        files["shared/system_patches/SYSTEM_VERSIONS.json"] = {"bytes":len(trusted),"sha256":digest(trusted)}
        meta = "_CORE_HYDRATION_META.json"
        if any(p.is_symlink() or getattr(os.path,"isjunction",lambda _:False)(p) for p in (target,*target.parents)) or (target.exists() and any(target.iterdir())):
            raise ValueError("Choose an empty local directory")
        target = target.resolve()
        with zipfile.ZipFile(opt.zip) as z:
            if "nwu.py" not in files or "workflow/helpers/integrity.py" not in files:
                raise ValueError("Incomplete Core manifest")
            names = z.namelist()
            if set(names)!=set(files)|{meta} or len(names)!=len(set(x.casefold() for x in names)):
                raise ValueError("Wrong archive members")
            for info in z.infolist():
                name = info.filename
                if (any(k in ("",".","..") or k.endswith((" ",".")) for k in name.split("/"))
                    or "\\" in name or ":" in name or stat.S_ISLNK(info.external_attr >> 16)
                    or info.file_size > 64*1024*1024):
                    raise ValueError("Unsafe archive member")
                if name==meta:
                    expected = dict(schema_version=1, workspace_kind="NWU", rules_version=manifest["rules_version"],
                                    system_versions_sha256=digest(trusted), files=files, tracked_count=len(files)-1,
                                    extra_count=1,total_files=len(files),raw_total_bytes=sum(f["bytes"] for f in files.values()))
                    if json.loads(z.read(info)) != expected:
                        raise ValueError("Mixed generation")
                elif info.file_size!=files[name]["bytes"] or digest(z.read(info))!=files[name]["sha256"]:
                    raise ValueError(f"Content drift: {name}")
            target.mkdir(parents=True,exist_ok=True)
            for name in files:
                path = target/name
                path.parent.mkdir(parents=True,exist_ok=True)
                if path.resolve()!=path or not path.is_relative_to(target):
                    raise ValueError("Unsafe output")
                with path.open("xb") as stream:
                    stream.write(z.read(name))
        return subprocess.run([sys.executable,"-B",str(target/"nwu.py"),"integrity","core-hydration-zip",
            "--action","check-live-manifest","--live-system-versions",str(opt.live_system_versions.resolve()),"--json"],
            cwd=target,env={**os.environ,"NWU_ROOT":str(target)}).returncode
    except (OSError,KeyError,TypeError,ValueError,RuntimeError,zipfile.BadZipFile) as exc:
        if opt.json:
            print(json.dumps(dict(status="ERROR",code="HYDRATION_REJECTED",message=str(exc))))
        else:
            print("HYDRATION_REJECTED",exc,file=sys.stderr)
        return 2


def _novel_issues(nd, preloaded=None):
    junction = getattr(os.path,"isjunction",lambda p: bool(getattr(p.lstat(),"st_file_attributes",0)&1024))
    try:
        from workflow.helpers._common import drive_issues
    except ImportError:
        yield f"CHECK_PROJECT:{nd.name}"
        return
    if nd.is_symlink() or junction(nd):
        return
    try:
        style = nd / "CANON_STYLE.md"
        if style.is_file() and not style.is_symlink() and not junction(style):
            size = style.stat().st_size
            if size > 8192:
                yield f"CANON_STYLE_LARGE:{nd.name}:{size}"
        yield from drive_issues(nd, preloaded=preloaded)
        batches = nd/"batches"
        if batches.is_dir() and not batches.is_symlink() and not junction(batches):
            for folder in batches.iterdir():
                state = folder/"BATCH_STATE.json"
                if folder.is_symlink() or junction(folder) or not folder.is_dir() or state.is_symlink():
                    continue
                try:
                    info = json.loads(state.read_bytes()) if state.is_file() else {}
                    yield from (f"{issue.split(':',1)[0]}:{nd.name}/{issue.split(':',1)[1]}"
                                for issue in drive_issues(folder, info))
                except (OSError,ValueError,AttributeError):
                    yield f"CHECK_PROJECT:{nd.name}/{folder.name}"
    except (OSError,ValueError,AttributeError):
        yield f"CHECK_PROJECT:{nd.name}"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    command = list(sys.argv[1:] if argv is None else argv)
    if command[:1]==["hydrate"]:
        return hydrate(command[1:])
    # The Core archive deliberately omits the project marker. Only this read-only
    # parity check is meaningful before retrieving the independent workspace.
    if (len(command)==7 and command[:5]==["integrity","core-hydration-zip","--action",
            "check-live-manifest","--live-system-versions"] and command[-1]=="--json"
            and not (DEFAULT_ROOT/"WORKSPACE.json").exists()
            and (DEFAULT_ROOT/"workflow/helpers/integrity.py").is_file()):
        from workflow.helpers import integrity
        try:
            result = integrity.check_live_manifest_parity(DEFAULT_ROOT,live_system_versions_path=Path(command[5]))
        except (OSError,ValueError,integrity.NWUError) as exc:
            print("HYDRATION_REJECTED",exc,file=sys.stderr)
            return 2
        print(json.dumps(result))
        return 0
    if not (Path(__file__).parent/"workflow/helpers/integrity.py").is_file():
        print("CORE_NOT_HYDRATED: python -B nwu.py hydrate --zip FILE --target-dir DIR --live-system-versions MANIFEST",file=sys.stderr)
        return 2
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
    if args[0] == "diagnose":
        return _run_diagnose(args[1:], env_root)
    if args[0] == "upgrade":
        args = ["integrity", "upgrade-zip", *args[1:]]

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
