"""Delivery checks, RAW0 intake, Direct translation, upgrades and hydration."""

from __future__ import annotations

import contextlib
import errno
import hashlib
import io
import json
import math
import os
import re
from collections import Counter
import shutil
import stat
import sys
import tempfile
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

# Bootstrap sys.path strictly to this script's own workspace root BEFORE importing workflow.*
_SCRIPT_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT_ROOT_STR = str(_SCRIPT_ROOT)
if _SCRIPT_ROOT_STR in sys.path:
    if sys.path[0] != _SCRIPT_ROOT_STR:
        sys.path.remove(_SCRIPT_ROOT_STR)
        sys.path.insert(0, _SCRIPT_ROOT_STR)
else:
    sys.path.insert(0, _SCRIPT_ROOT_STR)


class _EmergencyRecoverError(RuntimeError):
    """Structured stdlib-only error raised during emergency upgrade crash recovery."""

    def __init__(self, exit_code: int, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.exit_code = exit_code
        self.code = code
        self.message = message


def _stdlib_assert_no_junction(path: Path, root: Path) -> Path:
    """Pure-stdlib lexical containment and junction/symlink prefix check."""
    root_abs = Path(os.path.abspath(os.fspath(root)))
    cand_abs = Path(os.path.abspath(os.fspath(path)))
    try:
        rel = cand_abs.relative_to(root_abs)
    except ValueError as exc:
        raise _EmergencyRecoverError(5, "PATH_CONTAINMENT_VIOLATION", f"Path escapes root: {path} -> {root}") from exc
    cur = root_abs
    if os.path.normcase(os.path.abspath(str(cur))) != os.path.normcase(os.path.realpath(str(cur))):
        raise _EmergencyRecoverError(5, "PATH_CONTAINMENT_VIOLATION", f"Root contains junction/symlink: {cur}")
    for part in rel.parts:
        cur = cur / part
        if os.path.islink(str(cur)) or (
            os.path.exists(str(cur)) and os.path.normcase(os.path.abspath(str(cur))) != os.path.normcase(os.path.realpath(str(cur)))
        ):
            raise _EmergencyRecoverError(5, "PATH_CONTAINMENT_VIOLATION", f"Junction/symlink escape detected at {cur}")
    return Path(os.path.realpath(str(cand_abs)))


def _stdlib_is_safe_rel(rel: Any) -> bool:
    if not isinstance(rel, str) or not rel or rel.startswith(("/", "\\")):
        return False
    p = PurePosixPath(rel.replace("\\", "/"))
    if p.is_absolute() or ":" in rel:
        return False
    return not any(part in {"", ".", ".."} for part in p.parts)


_STDLIB_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z")
_STDLIB_CORE_TRACKED_ROOTS = (
    "AGENTS.md",
    "CLAUDE.md",
    "nwu.py",
    ".agents",
    "capabilities",
    "presets",
    "workflow",
    "novels/_template",
    "README.md",
    "START_HERE.md",
    "UPGRADE.md",
    "CHANGELOG.md",
    "LICENSE",
    "NOTICE",
    "CONTRIBUTING.md",
    "THIRD_PARTY_LICENSES.md",
    "pyproject.toml",
    "docs/GEMINI_TASK_USER_SKILL.md",
    "docs/QUICK_START_VI.pdf",
    "docs/QUICK_START_EN.pdf",
    "assets/nwu-workflow-hero.svg",
    "tools/export_public_nwu.py",
    "THIRD_PARTY_NOTICES.json",
)

_UPGRADE_EXTRA_CORE_DOCS = (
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
    "nwu.py",
    "CLAUDE.md",
    "docs/GEMINI_TASK_USER_SKILL.md",
    "docs/QUICK_START_VI.pdf",
    "docs/QUICK_START_EN.pdf",
    "assets/nwu-workflow-hero.svg",
    "tools/export_public_nwu.py",
)


_WORKSPACE_REL = "WORKSPACE.json"
_WORKSPACE_BACKUP = "WORKSPACE.json.bak"


def _workspace_recovery(root, backup_dir, journal):
    """Validate the fixed local marker before finalize or any rollback writes (stdlib only)."""
    fields = ("workspace_base_sha256", "workspace_result_sha256", "workspace_backup_relpath")
    if not any(key in journal for key in fields):
        return True, None  # Older transactions never wrote the marker.
    base, result, backup = (journal.get(key) for key in fields)
    if backup != _WORKSPACE_BACKUP or not all(isinstance(x, str) and re.fullmatch("[0-9a-f]{64}", x)
                                               for x in (base, result)):
        raise ValueError("Invalid workspace journal fields")
    dest = root / _WORKSPACE_REL
    saved = backup_dir / _WORKSPACE_BACKUP
    for path in (dest, saved):
        if not path.is_relative_to(root) or path.resolve() != path or path.is_symlink() or not path.is_file():
            raise ValueError("Unsafe or missing workspace marker or backup")
    original = saved.read_bytes()
    live = hashlib.sha256(dest.read_bytes()).hexdigest()
    if hashlib.sha256(original).hexdigest() != base or live not in (base, result):
        raise ValueError("Workspace changed or backup damaged. Keep journal and inspect both copies.")
    return live == result, (dest, original)


def _stdlib_is_upgrade_target(rel: str) -> bool:
    if not _stdlib_is_safe_rel(rel):
        return False
    norm = rel.replace("\\", "/")
    parts_low = {p.lower() for p in PurePosixPath(norm).parts}
    if parts_low & {"__pycache__", ".tmp.driveupload", ".tmp.drivedownload", "_drive_superseded", "_gemini_tasks"} or norm.lower().endswith(".pyc"):
        return False
    if norm in {"AGENTS.md", "CLAUDE.md", "nwu.py"} or norm.startswith(
        (".agents/", "capabilities/", "presets/", "workflow/", "novels/_template/")
    ):
        return True
    if norm in _UPGRADE_EXTRA_CORE_DOCS:
        return True
    return False


_STDLIB_IGNORABLE_DIR_FSYNC_ERRNOS = frozenset(
    getattr(errno, name)
    for name in ("EINVAL", "EACCES", "EPERM", "EROFS", "ENOTSUP", "EOPNOTSUPP", "ENOSYS")
    if hasattr(errno, name)
)


_STDLIB_WIN_TRANSIENT_REPLACE_WINERRORS = frozenset({5, 32})
_STDLIB_WIN_REPLACE_MAX_RETRIES = 4
_STDLIB_WIN_REPLACE_RETRY_DELAY_SEC = 0.025


def _stdlib_is_permanent_win_replace_denial(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> bool:
    dst_st: os.stat_result | None = None
    src_st: os.stat_result | None = None
    with contextlib.suppress(OSError):
        dst_st = os.stat(dst)
    if dst_st is not None:
        ro_flag = getattr(stat, "FILE_ATTRIBUTE_READONLY", 0)
        if ro_flag and (getattr(dst_st, "st_file_attributes", 0) & ro_flag):
            return True
    with contextlib.suppress(OSError):
        src_st = os.stat(src)
    if src_st is not None and dst_st is not None:
        if stat.S_ISDIR(src_st.st_mode) != stat.S_ISDIR(dst_st.st_mode):
            return True
    return False


def _stdlib_is_windows_os() -> bool:
    return os.name == "nt"


def _stdlib_atomic_replace(
    src: str | os.PathLike[str],
    dst: str | os.PathLike[str],
    *,
    max_retries: int = _STDLIB_WIN_REPLACE_MAX_RETRIES,
    retry_delay_sec: float = _STDLIB_WIN_REPLACE_RETRY_DELAY_SEC,
) -> None:
    """Standalone stdlib replace with bounded Windows transient lock retries (no _common dependency)."""
    for attempt in range(max_retries + 1):
        try:
            os.replace(src, dst)
            return
        except OSError as exc:
            is_transient_win = (
                _stdlib_is_windows_os()
                and getattr(exc, "winerror", None) in _STDLIB_WIN_TRANSIENT_REPLACE_WINERRORS
                and attempt < max_retries
                and not _stdlib_is_permanent_win_replace_denial(src, dst)
            )
            if not is_transient_win:
                raise
            time.sleep(retry_delay_sec)


def _stdlib_fsync_dir(dir_path: Path) -> None:
    if os.name == "nt":
        return
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    try:
        fd = os.open(os.fspath(dir_path), flags)
    except OSError as exc:
        if exc.errno in _STDLIB_IGNORABLE_DIR_FSYNC_ERRNOS or exc.errno == errno.EISDIR:
            return
        raise _EmergencyRecoverError(6, "DIR_FSYNC_ERROR", f"Cannot open directory for fsync {dir_path}: {exc}") from exc
    try:
        os.fsync(fd)
    except OSError as exc:
        if exc.errno not in _STDLIB_IGNORABLE_DIR_FSYNC_ERRNOS:
            raise _EmergencyRecoverError(6, "DIR_FSYNC_ERROR", f"Directory fsync failed for {dir_path}: {exc}") from exc
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)


def _stdlib_reject_json_constant(token: str) -> Any:
    raise ValueError(f"Non-standard JSON constant forbidden: {token!r}")


def _stdlib_parse_finite_float(raw: str) -> float:
    val = float(raw)
    if not math.isfinite(val):
        raise ValueError(f"Non-finite JSON float forbidden: {raw!r}")
    return val


def _stdlib_strict_json_loads(text: str) -> Any:
    def _hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError(f"Duplicate JSON key: {k!r}")
            obj[k] = v
        return obj

    return json.loads(
        text,
        object_pairs_hook=_hook,
        parse_constant=_stdlib_reject_json_constant,
        parse_float=_stdlib_parse_finite_float,
    )


def _stdlib_strip_win_extended_prefix(path_str: str) -> str:
    if path_str.startswith("\\\\?\\UNC\\") or path_str.startswith("\\\\?\\unc\\"):
        return "\\\\" + path_str[8:]
    if path_str.startswith("\\\\?\\") and len(path_str) >= 6 and path_str[5] == ":":
        return path_str[4:]
    return path_str


def _stdlib_collect_tracked_core_files(root: Path) -> dict[str, dict[str, Any]]:
    tracked: dict[str, dict[str, Any]] = {}
    root_real = Path(_stdlib_strip_win_extended_prefix(os.path.realpath(os.fspath(root))))
    for rel_root in _STDLIB_CORE_TRACKED_ROOTS:
        p = root_real / rel_root
        if p.is_file():
            raw = p.read_bytes()
            tracked[rel_root] = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
        elif p.is_dir():
            for fp in sorted(p.rglob("*")):
                if not fp.is_file():
                    continue
                if (
                    "__pycache__" in fp.parts
                    or ".tmp.driveupload" in fp.parts
                    or ".tmp.drivedownload" in fp.parts
                    or "_drive_superseded" in fp.parts
                    or "_gemini_tasks" in fp.parts
                    or fp.name.lower() in {".gitkeep", ".ds_store", "thumbs.db"}
                    or (fp.name.casefold()=="desktop.ini" and not fp.is_symlink()
                        and not getattr(fp.lstat(),"st_file_attributes",0)&1024 and fp.lstat().st_nlink==1)
                    or fp.suffix == ".pyc"
                    or (fp.name.startswith(".") and ".tmp." in fp.name)
                ):
                    continue
                rel = fp.relative_to(root_real).as_posix()
                raw = fp.read_bytes()
                tracked[rel] = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
    return dict(sorted(tracked.items()))


def _stdlib_compute_core_manifest_sha(tracked_files: dict[str, dict[str, Any]]) -> str:
    canonical = json.dumps(tracked_files, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _stdlib_os_lock_dir(ws_real: Path) -> Path:
    """Stdlib mirror of _common.get_os_lock_dir for emergency upgrade recovery."""
    env_dir = os.environ.get("NWU_LOCK_DIR", "").strip()
    if env_dir:
        ldir = Path(env_dir)
    else:
        ws_norm = os.path.normcase(os.path.realpath(ws_real))
        ws_hash = hashlib.sha256(ws_norm.encode("utf-8")).hexdigest()[:12]
        ldir = Path(tempfile.gettempdir()) / f"nwu_locks_{ws_hash}"
    ldir.mkdir(parents=True, exist_ok=True)
    return ldir


def _emergency_stdlib_system_recover(argv: list[str], *, boot_error: str | None = None) -> dict[str, Any]:
    """Stdlib-only upgrade crash recovery fallback usable even if _common/validate_schemas imports fail mid-swap."""
    ws_arg = str(_SCRIPT_ROOT)
    req_patch_id: str | None = None
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok == "upgrade-recover":
            i += 1
        elif tok == "--workspace" and i + 1 < len(argv):
            ws_arg = argv[i + 1]
            i += 2
        elif tok.startswith("--workspace="):
            ws_arg = tok.split("=", 1)[1]
            i += 1
        elif tok == "--patch-id" and i + 1 < len(argv):
            req_patch_id = argv[i + 1]
            i += 2
        elif tok.startswith("--patch-id="):
            req_patch_id = tok.split("=", 1)[1]
            i += 1
        else:
            i += 1
    if not isinstance(req_patch_id, str) or not req_patch_id.strip():
        raise _EmergencyRecoverError(2, "MISSING_PATCH_ID", "upgrade-recover requires --patch-id")
    req_patch_id = req_patch_id.strip()

    ws_real = Path(os.path.realpath(ws_arg))
    sp_dir = _stdlib_assert_no_junction(ws_real / "shared" / "system_patches", ws_real)
    pending_root = _stdlib_assert_no_junction(sp_dir / "pending", sp_dir)
    lock_path = _stdlib_os_lock_dir(ws_real) / "system.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0)
    lock_fd = os.open(os.fspath(lock_path), lock_flags, 0o666)
    locked = False
    try:
        if os.fstat(lock_fd).st_size == 0:
            os.write(lock_fd, b"\0")
        for attempt in range(10):
            try:
                os.lseek(lock_fd, 0, os.SEEK_SET)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(lock_fd, msvcrt.LK_NBLCK, 1)
                else:  # pragma: no cover
                    import fcntl

                    fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except OSError:
                if attempt + 1 < 10:
                    time.sleep(0.04)
        if not locked:
            raise _EmergencyRecoverError(4, "LOCK_BUSY", f"Non-blocking system lock busy: {lock_path}")

        jpath = _stdlib_assert_no_junction(pending_root / ".tier3_swap_journal.json", pending_root)
        if not jpath.is_file():
            return {"status": "NOOP", "action": "none", "emergency_stdlib": True, "message": "No pending upgrade swap journal"}
        try:
            journal = _stdlib_strict_json_loads(jpath.read_bytes().decode("utf-8", errors="strict"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise _EmergencyRecoverError(6, "CORRUPT_SWAP_JOURNAL", f"Cannot parse swap journal {jpath}: {exc}") from exc
        if not isinstance(journal, dict) or not isinstance(journal.get("changes"), list):
            raise _EmergencyRecoverError(6, "CORRUPT_SWAP_JOURNAL", f"Invalid swap journal structure in {jpath}")
        pid = journal.get("patch_id")
        if pid != req_patch_id:
            raise _EmergencyRecoverError(5, "UPGRADE_RECOVERY_PATCH_MISMATCH", f"expected {req_patch_id!r}, journal has {pid!r}")
        backups_root = _stdlib_assert_no_junction(sp_dir / "backups", sp_dir)
        backups_rel = journal.get("backups_relpath")
        if not _stdlib_is_safe_rel(backups_rel):
            raise _EmergencyRecoverError(6, "INVALID_BACKUPS_RELPATH", f"Invalid backups_relpath: {backups_rel!r}")
        backups_dir = _stdlib_assert_no_junction(ws_real / str(backups_rel), backups_root)
        if not backups_dir.is_dir():
            raise _EmergencyRecoverError(6, "MISSING_BACKUP_DIR", f"Backups directory not found: {backups_dir}")
        pre_manifest_sha = journal.get("pre_patch_manifest_sha256")
        if not isinstance(pre_manifest_sha, str) or not _STDLIB_HEX64_RE.match(pre_manifest_sha):
            raise _EmergencyRecoverError(6, "INVALID_SWAP_JOURNAL", "Swap journal missing valid pre_patch_manifest_sha256")
        post_manifest_sha = journal.get("post_patch_manifest_sha256")
        live_manifest_sha = _stdlib_compute_core_manifest_sha(_stdlib_collect_tracked_core_files(ws_real))
        is_upgrade_zip = journal.get("kind") == "upgrade_zip"
        post_sha_valid = isinstance(post_manifest_sha, str) and bool(_STDLIB_HEX64_RE.match(post_manifest_sha))
        if is_upgrade_zip:
            sv_live_path = _stdlib_assert_no_junction(sp_dir / "SYSTEM_VERSIONS.json", sp_dir)
            sv_res_sha = journal.get("sv_result_sha256")
            sv_matches_post = (
                isinstance(sv_res_sha, str)
                and sv_live_path.is_file()
                and hashlib.sha256(sv_live_path.read_bytes()).hexdigest() == sv_res_sha
            )
            try:
                marker_done, marker_restore = _workspace_recovery(ws_real, backups_dir, journal)
            except (ValueError, OSError) as exc:
                raise _EmergencyRecoverError(5, "WORKSPACE_RECOVERY_CONFLICT", str(exc)) from exc
            extras_match_post = marker_done
            for ch in journal.get("changes", []):
                if ch.get("is_extra_doc") and not ch.get("removed"):
                    erel = str(ch.get("target_relpath", "")).replace("\\", "/")
                    if not _stdlib_is_upgrade_target(erel):
                        extras_match_post = False
                        break
                    ep = _stdlib_assert_no_junction(ws_real / erel, ws_real)
                    if not ep.is_file() or hashlib.sha256(ep.read_bytes()).hexdigest() != ch.get("result_sha256"):
                        extras_match_post = False
                        break
            if post_sha_valid and live_manifest_sha == post_manifest_sha and sv_matches_post and extras_match_post:
                try:
                    jpath.unlink()
                    _stdlib_fsync_dir(jpath.parent)
                except OSError as exc:
                    raise _EmergencyRecoverError(6, "UPGRADE_JOURNAL_UNLINK_FAILED", f"Failed removing upgrade swap journal {jpath}: {exc}") from exc
                return {
                    "status": "RECOVERED_FINALIZED",
                    "action": "finalized",
                    "kind": "upgrade_zip",
                    "patch_id": pid,
                    "manifest_sha256": live_manifest_sha,
                    "emergency_stdlib": True,
                    "boot_error": boot_error,
                }
        else:
            raise _EmergencyRecoverError(5, "LEGACY_JOURNAL", "Unfinished maintenance. Keep the original workspace and recover with its matching previous edition.")
        validated: list[tuple[Path, bytes | None]] = []
        for ch in reversed(journal.get("changes", [])):
            raw_rel = ch.get("target_relpath", "")
            if not _stdlib_is_safe_rel(raw_rel):
                raise _EmergencyRecoverError(5, "CORE_ALLOWLIST_VIOLATION", str(raw_rel))
            rel = raw_rel.replace("\\", "/")
            if is_upgrade_zip:
                if not _stdlib_is_upgrade_target(rel):
                    raise _EmergencyRecoverError(5, "CORE_ALLOWLIST_VIOLATION", rel)
            tgt = _stdlib_assert_no_junction(ws_real / rel, ws_real)
            if tgt.exists() and not tgt.is_file():
                raise _EmergencyRecoverError(5, "UPGRADE_RECOVERY_UNEXPECTED_LIVE_SHA", rel)
            live_sha = hashlib.sha256(tgt.read_bytes()).hexdigest() if tgt.is_file() else None
            if ch.get("existed_before"):
                if ch.get("removed"):
                    if tgt.is_file() and live_sha != ch.get("base_sha256"):
                        raise _EmergencyRecoverError(5, "UPGRADE_RECOVERY_UNEXPECTED_LIVE_SHA", rel)
                else:
                    if not tgt.is_file() or live_sha not in {ch.get("base_sha256"), ch.get("result_sha256")}:
                        raise _EmergencyRecoverError(5, "UPGRADE_RECOVERY_UNEXPECTED_LIVE_SHA", rel)
                brel = ch.get("backup_relpath")
                if not _stdlib_is_safe_rel(brel):
                    raise _EmergencyRecoverError(6, "MISSING_BACKUP_FILE", f"Invalid backup_relpath: {brel!r}")
                bpath = _stdlib_assert_no_junction(backups_dir / str(brel), backups_dir)
                bbytes = bpath.read_bytes()
                if hashlib.sha256(bbytes).hexdigest() != ch.get("base_sha256"):
                    raise _EmergencyRecoverError(5, "UPGRADE_BACKUP_SHA_MISMATCH", rel)
                validated.append((tgt, bbytes))
            else:
                if tgt.is_file() and live_sha != ch.get("result_sha256"):
                    raise _EmergencyRecoverError(5, "UPGRADE_RECOVERY_UNEXPECTED_LIVE_SHA", rel)
                validated.append((tgt, None))
        if is_upgrade_zip:
            sv_live_path = _stdlib_assert_no_junction(sp_dir / "SYSTEM_VERSIONS.json", sp_dir)
            sv_live_sha = hashlib.sha256(sv_live_path.read_bytes()).hexdigest() if sv_live_path.is_file() else None
            if journal.get("sv_existed_before"):
                sv_base = journal.get("sv_base_sha256")
                sv_res = journal.get("sv_result_sha256")
                if not sv_live_path.is_file() or sv_live_sha not in {sv_base, sv_res}:
                    raise _EmergencyRecoverError(5, "UPGRADE_RECOVERY_UNEXPECTED_LIVE_SHA", "shared/system_patches/SYSTEM_VERSIONS.json")
                sv_brel = journal.get("sv_backup_relpath")
                if not _stdlib_is_safe_rel(sv_brel):
                    raise _EmergencyRecoverError(6, "MISSING_BACKUP_FILE", f"Invalid sv_backup_relpath: {sv_brel!r}")
                sv_bpath = _stdlib_assert_no_junction(backups_dir / str(sv_brel), backups_dir)
                sv_bbytes = sv_bpath.read_bytes()
                if hashlib.sha256(sv_bbytes).hexdigest() != sv_base:
                    raise _EmergencyRecoverError(5, "UPGRADE_BACKUP_SHA_MISMATCH", "shared/system_patches/SYSTEM_VERSIONS.json")
                validated.append((sv_live_path, sv_bbytes))
            else:
                if sv_live_path.is_file() and sv_live_sha != journal.get("sv_result_sha256"):
                    raise _EmergencyRecoverError(5, "UPGRADE_RECOVERY_UNEXPECTED_LIVE_SHA", "shared/system_patches/SYSTEM_VERSIONS.json")
                validated.append((sv_live_path, None))
            if marker_restore:
                validated.append(marker_restore)
        for tgt, bbytes in validated:
            if bbytes is not None:
                expected_sha = hashlib.sha256(bbytes).hexdigest()
                tgt.parent.mkdir(parents=True, exist_ok=True)
                tmp = tgt.parent / f".tmp.{tgt.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}"
                fd = os.open(os.fspath(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o666)
                try:
                    view = memoryview(bbytes)
                    written = 0
                    while written < len(view):
                        n = os.write(fd, view[written:])
                        if n <= 0:
                            raise _EmergencyRecoverError(6, "UPGRADE_SHORT_WRITE", f"Short/zero os.write restoring {tgt}")
                        written += n
                    os.fsync(fd)
                except Exception:
                    with contextlib.suppress(OSError):
                        os.close(fd)
                    with contextlib.suppress(OSError):
                        if tmp.exists():
                            tmp.unlink()
                    raise
                os.close(fd)
                if hashlib.sha256(tmp.read_bytes()).hexdigest() != expected_sha:
                    with contextlib.suppress(OSError):
                        tmp.unlink()
                    raise _EmergencyRecoverError(6, "UPGRADE_TEMP_SHA_MISMATCH", f"Temp SHA mismatch before replace: {tmp}")
                try:
                    _stdlib_atomic_replace(os.fspath(tmp), os.fspath(tgt))
                except OSError as exc:
                    with contextlib.suppress(OSError):
                        if tmp.exists():
                            tmp.unlink()
                    raise _EmergencyRecoverError(6, "ATOMIC_WRITE_ERROR", f"Failed atomic replace restoring {tgt}: {exc}") from exc
                _stdlib_fsync_dir(tgt.parent)
                if hashlib.sha256(tgt.read_bytes()).hexdigest() != expected_sha:
                    raise _EmergencyRecoverError(6, "UPGRADE_RESTORE_READBACK_MISMATCH", str(tgt))
            elif tgt.is_file():
                tgt.unlink()
                _stdlib_fsync_dir(tgt.parent)
        restored_manifest_sha = _stdlib_compute_core_manifest_sha(_stdlib_collect_tracked_core_files(ws_real))
        if restored_manifest_sha != pre_manifest_sha:
            raise _EmergencyRecoverError(
                6,
                "UPGRADE_RECOVERY_MANIFEST_MISMATCH",
                f"Rolled-back Core manifest {restored_manifest_sha} != expected pre_patch_manifest_sha256 {pre_manifest_sha}",
            )
        try:
            jpath.unlink()
            _stdlib_fsync_dir(jpath.parent)
        except OSError as exc:
            raise _EmergencyRecoverError(6, "UPGRADE_JOURNAL_UNLINK_FAILED", f"Failed removing upgrade swap journal {jpath}: {exc}") from exc
        return {
            "status": "RECOVERED_ROLLED_BACK",
            "action": "rolled_back",
            "patch_id": pid,
            "manifest_sha256": restored_manifest_sha,
            "emergency_stdlib": True,
            "boot_error": boot_error,
        }
    finally:
        if locked:
            with contextlib.suppress(OSError):
                os.lseek(lock_fd, 0, os.SEEK_SET)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(lock_fd, msvcrt.LK_UNLCK, 1)
                else:  # pragma: no cover
                    import fcntl

                    fcntl.flock(lock_fd, fcntl.LOCK_UN)
        with contextlib.suppress(OSError):
            os.close(lock_fd)


try:
    from workflow.helpers.terms import project, scoped_notes, mismatches
    from workflow.helpers import _common as _cm  # noqa: E402
    from workflow.helpers._common import (  # noqa: E402
        work_members,
        CJK_RE,
        CORE_TRACKED_ROOTS,
        EXIT_CONFLICT,
        EXIT_GATE_BLOCKED,
        EXIT_IO,
        EXIT_LOCK_BUSY,
        EXIT_USAGE,
        VI_DIACRITIC_RE,
        NWUArgumentParser,
        NWUError,
        NonBlockingFileLock,
        _fsync_dir,
        _system_lock_path,
        add_global_flags,
        assert_no_junction_escape,
        atomic_replace,
        atomic_write_bytes,
        atomic_write_json,
        check_input_path,
        check_output_path,
        collect_tracked_core_files,
        compute_core_manifest_sha,
        count_cjk_chars,
        count_nonws_chars,
        dump_json_bytes,
        get_batch_dir,
        get_novel_dir,
        helper_system_lease,
        is_within,
        load_batch_state,
        load_novel_profile,
        novel_commit_lock,
        parse_chapters_from_bytes,
        read_bytes_strict,
        read_json_file,
        read_utf8_strict,
        reap_stale_helper_leases,
        resolve_real,
        resolve_workspace_root,
        run_cli_main,
        safe_zip_read,
        schemas_dir,
        sha256_bytes,
        sha256_file,
        strict_json_loads,
        upgrade_journal_path,
        utc_now_iso,
        validate_identifier,
    )
    from workflow.tests import validate_schemas as vs  # noqa: E402
except Exception as _boot_exc:  # pragma: no cover - emergency upgrade recovery path when core imports fail mid-swap
    if "upgrade-recover" in sys.argv[1:]:
        try:
            _res = _emergency_stdlib_system_recover(sys.argv[1:], boot_error=str(_boot_exc))
            sys.stdout.write(json.dumps(_res, ensure_ascii=False, indent=2) + "\n")
            sys.exit(0)
        except _EmergencyRecoverError as _ee:
            _err_payload = {
                "status": "ERROR",
                "exit_code": _ee.exit_code,
                "code": _ee.code,
                "message": _ee.message,
                "emergency_stdlib": True,
            }
            sys.stdout.write(json.dumps(_err_payload, ensure_ascii=False, indent=2) + "\n")
            sys.exit(_ee.exit_code)
    raise


LATIN_LETTER_RE = re.compile(r"[A-Za-z]")
CORE_TEXT_SUFFIXES = frozenset({".md", ".json", ".jsonl", ".csv", ".yaml", ".yml", ".txt", ".py"})

# Built without embedding literal prohibited tokens in source text


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------

def _is_tracked_core_target(relpath: str) -> bool:
    """Return True iff relpath is safe and strictly inside CORE_TRACKED_ROOTS (never user novels or __pycache__)."""
    if not vs.is_safe_relative_path(relpath):
        return False
    norm = relpath.replace("\\", "/")
    parts_low = {p.lower() for p in Path(norm).parts}
    if "__pycache__" in parts_low or norm.lower().endswith(".pyc"):
        return False
    for root in CORE_TRACKED_ROOTS:
        if norm == root:
            return True
        if root in {".agents","capabilities","presets","workflow","novels/_template"} and norm.startswith(root + "/"):
            return True
    return False


def _detect_chinese_content(text: str) -> dict[str, Any]:
    """Classify whether text is Chinese source rather than Vietnamese translation."""
    cjk_count = len(CJK_RE.findall(text))
    vi_count = len(VI_DIACRITIC_RE.findall(text))
    latin_count = len(LATIN_LETTER_RE.findall(text))
    alpha_total = cjk_count + vi_count + latin_count
    cjk_ratio = (cjk_count / alpha_total) if alpha_total > 0 else 0.0
    is_chinese = cjk_count > 0 and (
        vi_count == 0
        or cjk_count >= (vi_count + latin_count)
        or cjk_ratio >= 0.30
    )
    return {
        "is_chinese": is_chinese,
        "cjk_count": cjk_count,
        "vi_diacritic_count": vi_count,
        "latin_count": latin_count,
        "cjk_ratio": round(cjk_ratio, 4),
    }


_LATIN_WORD_RE = re.compile(r"[A-Za-zÀ-ỹĐđ]+")


def _assess_vietnamese_density(text: str) -> dict[str, Any]:
    """Assess target-language Vietnamese diacritic density while allowing bilingual songs/terms (R14-01/R14-05)."""
    words = _LATIN_WORD_RE.findall(text)
    word_count = len(words)
    vi_word_count = sum(1 for w in words if VI_DIACRITIC_RE.search(w))
    latin_count = len(LATIN_LETTER_RE.findall(text))
    vi_count = len(VI_DIACRITIC_RE.findall(text))
    vi_word_ratio = round(vi_word_count / word_count, 4) if word_count > 0 else 0.0
    vi_char_ratio = round(vi_count / latin_count, 4) if latin_count > 0 else 0.0

    if latin_count >= 12 and vi_count == 0:
        lang_status = "NON_VI_FAIL"
    elif word_count == 0 and latin_count == 0 and len(re.sub(r"\s+", "", text)) >= 20:
        lang_status = "UNCERTAIN"
    elif 12 <= word_count < 20 and vi_word_count <= 1 and vi_word_ratio < 0.08:
        lang_status = "UNCERTAIN"
    elif word_count >= 20:
        if vi_word_ratio < 0.08 and vi_char_ratio < 0.02:
            lang_status = "NON_VI_FAIL"
        elif vi_word_ratio < 0.18:
            lang_status = "UNCERTAIN"
        else:
            lang_status = "VI_PASS"
    else:
        lang_status = "VI_PASS"

    return {
        "lang_status": lang_status,
        "word_count": word_count,
        "vi_word_count": vi_word_count,
        "vi_word_ratio": vi_word_ratio,
        "latin_count": latin_count,
        "vi_diacritic_count": vi_count,
        "vi_char_ratio": vi_char_ratio,
    }


def _assert_resolved_core_target(ws_real: Path, norm_target: str) -> Path:
    """Resolve target_relpath via realpath, reject symlinks/junctions/aliasing, and keep strictly inside CORE_TRACKED_ROOTS."""
    if not _is_tracked_core_target(norm_target):
        raise NWUError(
            EXIT_CONFLICT,
            "CORE_ALLOWLIST_VIOLATION",
            f"Target {norm_target!r} is outside Core allowlist or in forbidden __pycache__.",
        )
    raw_target = ws_real / norm_target
    if raw_target.is_symlink():
        raise NWUError(
            EXIT_CONFLICT,
            "PATH_CONTAINMENT_VIOLATION",
            f"Live target cannot be a symlink/reparse point: {norm_target}",
        )
    live_target = assert_no_junction_escape(raw_target, ws_real)
    real_rel = live_target.relative_to(ws_real).as_posix()
    if real_rel.casefold() != norm_target.replace("\\", "/").casefold() or not _is_tracked_core_target(real_rel):
        raise NWUError(
            EXIT_CONFLICT,
            "CORE_ALLOWLIST_VIOLATION",
            f"Resolved target {real_rel!r} aliases or escapes Core allowlist (declared {norm_target!r})",
        )
    return live_target


def cmd_sha256(workspace: Path, args: Any) -> dict[str, Any]:
    with helper_system_lease(workspace, "integrity:sha256"):
        fpath = check_input_path(args.file, workspace)
        actual = sha256_file(fpath)
        size = fpath.stat().st_size
        if args.expect is not None:
            expected = args.expect.strip().lower()
            if actual != expected:
                raise NWUError(
                    EXIT_IO,
                    "SHA256_MISMATCH",
                    f"SHA-256 mismatch for {fpath}: expected {expected}, got {actual}",
                    {"file": str(fpath), "expected": expected, "actual": actual},
                )
        return {
            "status": "PASS",
            "file": str(fpath),
            "sha256": actual,
            "bytes": size,
            "matched": True if args.expect is not None else None,
        }


def _expired_scope_hits(terms, cast, edition, texts):
    """Find reappearances before projection removes the term or its CAST edge."""
    from workflow.helpers.terms import forms, present
    hits = []
    for t in terms:
        if t.get("scope") not in ("arc","chapter") or t.get("decision_status")=="deprecated":
            continue
        uses = [u for u in t.get("uses",[]) if not u.get("edition_id") or u["edition_id"]==edition]
        ends = [u["through_chapter"] for u in uses if u.get("through_chapter")]
        if not ends:
            continue
        expired = [n for n in texts if n>min(ends) and not any(
            u.get("from_chapter",1)<=n and (not u.get("through_chapter") or n<=u["through_chapter"]) for u in uses)]
        if not expired:
            continue
        cid = t["canonical_id"]
        chapters = [n for n in expired if any(present(word,texts[n]) for word in forms(t) if word)]
        edges = [e["id"] for e in cast["relations"] if (not e.get("edition_id") or e["edition_id"]==edition)
                 and any(cid in e[side].get("ids",[]) for side in ("from","to"))
                 and any(e["from_ch"]<=n and (not e.get("through_ch") or n<=e["through_ch"]) for n in expired)]
        if chapters or edges:
            hits.append(dict(canonical_id=cid, chapter_count=len(chapters), chapters=chapters[:5],
                             through_chapter=max(end for end in ends if end<=(chapters or expired)[0]-1),
                             relation_ids=edges))
    return hits


def _english_note(note):
    plain = re.sub(r'https?://\S+|`[^`]*`|"[^"]*"|“[^”]*”', " ", note)
    words = re.findall(r"[A-Za-z]+", plain)
    return plain.isascii() and len(words)>=12 and len(set(words) & {
        "the","of","and","for","with","is","when","should"})>=3


def _w2_warnings(raw, active, edges, texts, edition, vi):
    from unicodedata import normalize
    from workflow.helpers.guarded_patch import _CHARACTER_REL_CAT_PREFIXES
    from workflow.helpers.terms import present, forms, project
    by_id = {t["canonical_id"]: t for t in raw}
    issues = set()
    groups = {}
    for view in active:
        cid = view["canonical_id"]
        t = by_id[cid]
        remark, usage = (str(t.get(k) or "").strip() for k in ("remark","usage_note"))
        if remark and remark == usage:
            issues.add(("duplicate_note",cid))
        if vi and any(_english_note(note) for note in (remark,usage)):
            issues.add(("english_note",cid))
        target = normalize("NFC",view["target"])
        meaning = tuple(normalize("NFC",s.get("meaning") or "").casefold() for s in t.get("senses") or [])
        key = (t["source"],meaning,target.casefold())
        groups.setdefault(key,[]).append((cid,target))
    for group in groups.values():
        if len({target for _,target in group})<2:
            continue
        for n, text in texts.items():
            matches = project([by_id[cid] for cid,_ in group],edition,[n],texts={n:text})
            hits = [(t["canonical_id"],normalize("NFC",t["target"])) for t in matches
                    if any(present(form,text) for form in forms(t))]
            if len({v for _,v in hits})>1 and len({v.casefold() for _,v in hits})==1:
                issues.update(("target_case",cid) for cid,_ in hits)
    for edge in edges:
        for side in ("from","to"):
            for cid in edge[side].get("ids",[]):
                category = str(by_id.get(cid,{}).get("category") or "")
                prefix = category.strip().lower().removeprefix("entity.").split(".",1)[0]
                if prefix and prefix not in _CHARACTER_REL_CAT_PREFIXES:
                    issues.add(("check_cast_endpoint",cid))
    return issues


def _w2_master(workspace, nd, state, profile, source, args):
    """Validate before projection. Scope terms by actual chapter before source matching."""
    from workflow.helpers import _common as cm
    from workflow.helpers.terms import validate_master, relations_for, w2_open_note, display_note
    from workflow.helpers.terms import active_projected_terms
    path = assert_no_junction_escape(nd/"MASTER_GLOSSARY.json", nd)
    doc = read_json_file(path)
    from workflow.helpers.terms import load_cast
    cast = load_cast(nd) if doc.get("schema_version")==2 else None
    errors = validate_master(workspace, nd, doc, cast=cast)
    if errors:
        raise NWUError(EXIT_CONFLICT, "W2_MASTER_GLOSSARY_INVALID", errors[0], {"errors": errors})
    chapters, edition = state["active_chapters"], state["edition_id"]
    if doc.get("schema_version") != 2:
        raise NWUError(EXIT_CONFLICT, "W2_MASTER_ONLY", "Migrate the selected novel to Master v2 before Direct")
    if state.get("stage") == "CLOSED" or state.get("w3_chunks"):
        raise NWUError(EXIT_CONFLICT, "W2_ALREADY_DELIVERED", "Keep the closed batch or assigned Direct input")
    parts = cm.indexed_chapters(source, profile, "source")
    if list(parts) != chapters or not chapters:
        raise NWUError(EXIT_CONFLICT, "W2_SOURCE_RANGE", "Check actual chapter order against the W1 scope")
    texts = {n: part.raw_bytes.decode("utf-8-sig") for n, part in parts.items()}
    current = project(doc["terms"], edition, chapters, texts=texts)
    terms = active_projected_terms(current, source_text=source.decode("utf-8-sig"), include_branch_c=True)
    pending = [t["canonical_id"] for t in terms if t.get("needs_research") or w2_open_note(display_note(t))]
    cast_path = assert_no_junction_escape(nd/"CAST_RELATIONS.json", nd)
    edges = {}
    for n, text in texts.items():
        for edge in relations_for(nd, doc["terms"], edition, [n], text, texts.get(n-1, "")[-1600:],cast=cast):
            edges[edge["id"]] = edge
    participants = {cid for edge in edges.values() for side in ("from", "to") for cid in edge[side].get("ids", [])}
    names = {t["canonical_id"]: t["target"] for t in project(
        [t for t in doc["terms"] if t["canonical_id"] in participants], edition, chapters)}
    evidence = dict(master_sha256=sha256_file(path), cast_sha256=sha256_file(cast_path),
                    source_clean_sha=sha256_bytes(source), legacy_verify_ids=pending)
    issues = _w2_warnings(doc["terms"], terms, edges.values(), texts, edition, True)
    return dict(doc, terms=terms, relations=list(edges.values()), relation_names=names, delivery_issues=issues,
                expired_scope_hits=_expired_scope_hits(doc["terms"],cast,edition,texts)), evidence


def cmd_verify_w2_delivery(workspace, args):
    nd = get_novel_dir(workspace,args.novel)
    bd = get_batch_dir(workspace,args.novel,args.batch)
    with helper_system_lease(workspace,"integrity:verify-w2-delivery"), novel_commit_lock(nd):
        return _verify_locked(workspace, args, nd, bd)


def _check_input_scope(nd, bd, state, profile, source):
    if state.get("novel_id") != nd.name or state.get("batch_id") != bd.name:
        raise NWUError(EXIT_CONFLICT, "BATCH_ID_MISMATCH", str(bd))
    if state.get("edition_id") not in {e["edition_id"] for e in profile["editions"]}:
        raise NWUError(EXIT_CONFLICT, "EDITION_MISMATCH", bd.name)
    if sha256_bytes(source) != state.get("source_clean_sha"):
        raise NWUError(EXIT_CONFLICT, "SOURCE_CHANGED", bd.name)


def _verify_locked(workspace, args, nd, bd):
    from workflow.helpers import _common as cm
    state = load_batch_state(workspace, bd)
    profile = load_novel_profile(workspace, nd)
    source = read_bytes_strict(bd/"SOURCE_CLEAN.txt")
    _check_input_scope(nd, bd, state, profile, source)
    if (bd/"RAW0.txt").exists():
        raise NWUError(EXIT_CONFLICT, "RAW0_ALREADY_BOUND", "Keep the received input")
    if cm.pinned_delivery(state) or state.get("w3_merged_sha"):
        raise NWUError(EXIT_CONFLICT, "DELIVERY_PINNED", "Check existing work before changing inputs")
    master, evidence = _w2_master(workspace, nd, state, profile, source, args)
    canon = assert_no_junction_escape(nd/"CANON_STYLE.md", nd)
    if not read_utf8_strict(canon).strip():
        raise NWUError(EXIT_CONFLICT, "EMPTY_CANON_STYLE", str(canon))
    now = cm.utc_now_iso()
    names = mismatches(master["terms"])
    issues = master["delivery_issues"]
    issues.update(("legacy_verify",cid) for cid in evidence["legacy_verify_ids"])
    issues.update(("expired_scope",hit["canonical_id"]) for hit in master["expired_scope_hits"])
    issues.update(("check_name_meanings",cid) for cid in names)
    warnings = [dict(code=code,canonical_id=cid) for code,cid in sorted(issues)]
    state.update(stage="W3", w2_verified=dict(evidence, verified_at=now), updated_at=now)
    atomic_write_json(bd/"BATCH_STATE.json", state)
    return dict(status="OK_WITH_WARNINGS" if warnings else "OK", stage="W3", w2_verified=state["w2_verified"],
                warning_count=len(warnings), warnings=warnings,
                expired_scope_hits=master["expired_scope_hits"], check_name_meanings=names)


def _check_intake(state, origin, digest):
    from workflow.helpers import _common as cm
    if state.get("stage") == "CLOSED" or cm.pinned_delivery(state):
        raise NWUError(EXIT_CONFLICT, "DELIVERY_PINNED", "Resolve the existing delivery or closed batch")
    if origin == "manual":
        if state.get("w3_chunks") or state.get("w3_merged_sha"):
            raise NWUError(EXIT_CONFLICT, "DIRECT_IN_PROGRESS", "Preserve existing assignments and merge")
    elif state.get("w3_merged_sha") != digest:
        raise NWUError(EXIT_CONFLICT, "W3_MERGED_RAW0_SHA_MISMATCH", "Use the verified merge output")


def _quote_mix(text):
    from workflow.helpers.inline_notes import without_note_markup
    body = without_note_markup(text, body=True)
    straight = body.count('"')
    curved = body.count("“") + body.count("”")
    return [dict(check="mixed double quotes", straight=straight, curved=curved)] if straight and curved else []


def _raw0_input(args, bd, state):
    if getattr(args, "raw0", None) is not None:
        return args.raw0
    digest = state.get("w3_merged_sha")
    if args.origin=="manual" or not digest:
        raise NWUError(EXIT_USAGE,"RAW0_REQUIRED","Supply --raw0 for manual intake or merge W3 first.")
    return assert_no_junction_escape(bd/"staging"/f"merged_{digest[:16]}.txt",bd)


def cmd_intake_raw0(workspace: Path, args: Any) -> dict[str, Any]:
    with helper_system_lease(workspace, "integrity:intake-raw0"):
        novel_dir = get_novel_dir(workspace, args.novel)
        batch_dir = get_batch_dir(workspace, args.novel, args.batch, must_exist=False)

        with novel_commit_lock(novel_dir):
            if not batch_dir.is_dir():
                raise NWUError(EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
            profile = load_novel_profile(workspace, novel_dir)
            state_sha = sha256_file(batch_dir/"BATCH_STATE.json")
            bs = load_batch_state(workspace, batch_dir)
            source = read_bytes_strict(batch_dir/"SOURCE_CLEAN.txt")
            _check_input_scope(novel_dir, batch_dir, bs, profile, source)
            raw0_src = check_input_path(_raw0_input(args,batch_dir,bs), workspace, novel_id=args.novel)
            # Read --raw0 ONCE strictly as UTF-8 with zero U+FFFD (exit 6 on IO/decode error)
            raw0_bytes = read_bytes_strict(raw0_src)
            try:
                raw0_text = raw0_bytes.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                raise NWUError(EXIT_IO, "UTF8_DECODE_ERROR", f"Invalid UTF-8 in {raw0_src}: {exc}") from exc
            if "\ufffd" in raw0_text:
                raise NWUError(EXIT_IO, "REPLACEMENT_CHAR_ERROR", f"Replacement character U+FFFD found in {raw0_src}")
            raw0_sha = sha256_bytes(raw0_bytes)
            from workflow.helpers import _common as cm
            origin = args.origin or "w3_direct"
            editorial = cm.check_editorial(raw0_text, manual=origin=="manual")
            raw = assert_no_junction_escape(batch_dir/"RAW0.txt", novel_dir)
            if raw.exists():
                if read_bytes_strict(raw) != raw0_bytes:
                    raise NWUError(EXIT_CONFLICT,"RAW0_ALREADY_BOUND_CONFLICT","Preserve the existing RAW0")
                existing_origin = bs.get("raw0_origin")
                if existing_origin and existing_origin != origin:
                    raise NWUError(
                        EXIT_CONFLICT,
                        "RAW0_ORIGIN_MISMATCH",
                        f"Existing RAW0 origin is {existing_origin!r}; cannot relabel as {origin!r}",
                    )
                return dict(status="NOOP", raw0=str(raw), raw0_sha=raw0_sha, raw0_origin=existing_origin, reader_unchanged=True, warnings=editorial)
            _check_intake(bs, origin, raw0_sha)

            # Vietnamese content detection (whole file AND per-chapter body so Vietnamese heading never masks Chinese body!)
            lang = _detect_chinese_content(raw0_text)
            if lang["is_chinese"]:
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "CHINESE_RAW0_DETECTED",
                    f"RAW0 input {raw0_src.name!r} detected as Chinese source text (content overrides filename)",
                    lang,
                )

            # Chapter parity check against active_chapters (excluding W1 BODY_MISSING chapters)
            slices = parse_chapters_from_bytes(raw0_bytes, profile, mode="reader")
            parsed_nums = [s.chapter_num for s in slices]
            if len(parsed_nums) != len(set(parsed_nums)):
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "RAW0_DUPLICATE_CHAPTERS",
                    f"Duplicate chapter headings detected in RAW0: {parsed_nums}",
                    {"parsed_chapters": parsed_nums},
                )
            expected_active = sorted(bs["active_chapters"])
            if parsed_nums != expected_active:
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "RAW0_CHAPTER_PARITY_MISMATCH",
                    f"RAW0 chapters {parsed_nums} do not match expected ascending active_chapters {expected_active}",
                    {"expected_active_chapters": expected_active, "parsed_chapters": parsed_nums},
                )

            # Per-chapter body language check (skip confirmed TITLE_ONLY chapters in CHAPTER_MAP.csv)
            from workflow.helpers._common import read_chapter_map
            title_only_chs = {
                int(r["canonical_chapter"])
                for r in read_chapter_map(novel_dir)
                if r["edition_id"].casefold() == bs["edition_id"].casefold() and r["status"] == "TITLE_ONLY"
            }
            for sl in slices:
                if not sl.body_text.strip() and (sl.chapter_num in title_only_chs or sl.chapter_num in bs.get("title_only",[])):
                    continue
                if not sl.body_text.strip():
                    raise NWUError(
                        EXIT_GATE_BLOCKED,
                        "RAW0_EMPTY_CHAPTER_BODY",
                        f"Chapter {sl.chapter_num} in {raw0_src.name!r} has an empty body (not marked TITLE_ONLY)",
                        {"chapter_id": sl.chapter_num},
                    )
                body_lang = _detect_chinese_content(sl.body_text)
                if body_lang["is_chinese"]:
                    raise NWUError(
                        EXIT_GATE_BLOCKED,
                        "CHINESE_RAW0_DETECTED",
                        f"Chapter {sl.chapter_num} body in {raw0_src.name!r} is Chinese text (Vietnamese heading cannot mask CN body)",
                        {"chapter_id": sl.chapter_num, **body_lang},
                    )
                vi_density = _assess_vietnamese_density(sl.body_text)
                if vi_density["lang_status"] == "NON_VI_FAIL":
                    raise NWUError(
                        EXIT_GATE_BLOCKED,
                        "NON_VIETNAMESE_RAW0_DETECTED",
                        f"Chapter {sl.chapter_num} body in {raw0_src.name!r} failed Vietnamese target-language density check ({vi_density})",
                        {"chapter_id": sl.chapter_num, **body_lang, **vi_density},
                    )

            spans = {s.chapter_num: s for s in parse_chapters_from_bytes(source, profile, mode="source")}
            if list(cm.indexed_chapters(source, profile, "source")) != expected_active:
                raise NWUError(EXIT_CONFLICT, "RAW0_RANGE_MISMATCH", batch_dir.name)
            spacing = cm.paragraph_spacing(profile, (
                (s.chapter_num, spans[s.chapter_num].raw_bytes.decode(), s.raw_bytes.decode())
                for s in slices if s.chapter_num in spans))
            bs.update(stage="W4",raw0_origin=origin,updated_at=cm.utc_now_iso())
            meta = batch_dir/"BATCH_STATE.json"
            cm.execute_write_ahead_transaction(novel_dir,batch_dir/"history",operation="intake",batch_id=batch_dir.name,
                targets=[(raw,raw0_bytes),(meta,cm.dump_json_bytes(bs))],expected_before={raw:None,meta:state_sha})
            return {**spacing,**(cm.merged_hint(batch_dir,raw0_sha) if origin=="w3_direct" else {}),"raw0_origin":origin,"raw0":str(raw),"raw0_sha":raw0_sha,"chapters":parsed_nums,"reader_unchanged":True,
                    "warnings":editorial+_quote_mix(raw0_bytes.decode("utf-8"))+_intake_quote_warnings(
                        ((s.chapter_num, spans[s.chapter_num].raw_bytes.decode(), s.raw_bytes.decode())
                         for s in slices if s.chapter_num in spans))}


def _check_w3_repetition_source_aware(src_text: str, out_text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Detect repeated >=80-char Vietnamese blocks cross-checked against source repetition (warn 2x, fail >=3x)."""
    # Normalize whitespace inside paragraphs/sentences to detect both verbatim and mildly re-spaced loops
    def _extract_blocks(text: str, min_len: int) -> list[str]:
        blocks: list[str] = []
        for para in re.split(r"\r?\n+", text):
            norm = re.sub(r"\s+", " ", para).strip()
            if len(norm) >= min_len:
                blocks.append(norm)
        # Also slide across sentence segments in case an LLM loops inside one huge paragraph
        sents = [re.sub(r"\s+", " ", s).strip() for s in re.split(r"(?<=[.!?。！？])\s*", text) if s.strip()]
        for s in sents:
            if len(s) >= min_len and s not in blocks:
                blocks.append(s)
        return blocks

    # Measure max repetition count of substantial CJK blocks (>=25 CJK chars) in source
    # Keep paragraph counts and sentence counts in SEPARATE dicts so a single-sentence
    # paragraph is never double-counted as 2x; preserve ASCII digits/letters alongside CJK
    # so distinct numbered entries ("第1段...", "第2段...") do not collide into false source repeats!
    src_para_counts: dict[str, int] = {}
    for para in re.split(r"\r?\n+", src_text):
        if len(CJK_RE.findall(para)) >= 25:
            norm_src = "".join(re.findall(r"[\u4e00-\u9fff0-9A-Za-z]+", para))
            src_para_counts[norm_src] = src_para_counts.get(norm_src, 0) + 1
    src_sent_counts: dict[str, int] = {}
    for s in re.split(r"[。！？!?]+", src_text):
        if len(CJK_RE.findall(s)) >= 25:
            norm_src = "".join(re.findall(r"[\u4e00-\u9fff0-9A-Za-z]+", s))
            src_sent_counts[norm_src] = src_sent_counts.get(norm_src, 0) + 1
    max_src_repeat = max(
        max(src_para_counts.values(), default=1),
        max(src_sent_counts.values(), default=1),
    )

    # Count non-overlapping repeated blocks (>=80 non-ws chars) in Vietnamese output
    out_para_counts: dict[str, int] = {}
    for para in re.split(r"\r?\n+", out_text):
        norm = re.sub(r"\s+", " ", para).strip()
        if count_nonws_chars(norm) >= 80:
            out_para_counts[norm] = out_para_counts.get(norm, 0) + 1
    # Also detect consecutive identical >=80-char sentence runs within one paragraph
    out_sent_counts: dict[str, int] = {}
    for para in re.split(r"\r?\n+", out_text):
        sents = [re.sub(r"\s+", " ", s).strip() for s in re.split(r"(?<=[.!?])\s+", para.strip()) if s.strip()]
        run_text = ""
        run_cnt = 0
        for s in sents:
            if count_nonws_chars(s) >= 80 and s == run_text:
                run_cnt += 1
                out_sent_counts[s] = max(out_sent_counts.get(s, 0), run_cnt)
            else:
                run_text = s
                run_cnt = 1

    combined: dict[str, int] = dict(out_para_counts)
    for k, v in out_sent_counts.items():
        combined[k] = max(combined.get(k, 0), v)

    fails: list[dict[str, Any]] = []
    warns: list[dict[str, Any]] = []
    for blk, cnt in combined.items():
        if cnt < 2:
            continue
        # If source genuinely repeats at least as many times, do not false-positive
        if max_src_repeat >= cnt:
            continue
        rec = {"count": cnt, "max_source_repeat": max_src_repeat, "preview": blk[:100]}
        if cnt >= 3:
            fails.append(rec)
        elif cnt == 2:
            warns.append(rec)
    return fails, warns


def _proposal_notes(chunks, parts, master, edition):
    """Locate proposals without treating a whole chunk as evidence for each entry."""
    from workflow.helpers.terms import project
    notes, issues, seen = {}, [], {}
    unknown = {}
    for chunk in chunks:
        for item in chunk.get("newterms",[]):
            name, target = item["source"], item["target"]
            identity = (name,target,item["category"])
            note = notes.setdefault(identity,dict(item,chapters=[]))
            located = False
            for number in chunk["chapters"]:
                lines = parts[number].raw_bytes.decode().splitlines()
                if chunk.get("lines"):
                    i,j = chunk["lines"]
                    lines = lines[i-1:j]
                example = next((line for line in lines if name in line),None)
                if example is None:
                    continue
                located = True
                if number in note["chapters"]:
                    continue
                note["chapters"].append(number)
                matches = [t for t in master if name in [t["source"],*t.get("source_variants",[])]]
                active = project(matches,edition,[number])
                key = (number,tuple(sorted(t["canonical_id"] for t in active)) or name)
                prior = seen.setdefault(key,set())
                options = prior | {t["target"] for t in active}
                if options - {target}:
                    pos = example.index(name)
                    issues.append(dict(check="Compare meanings",chapter=number,source=name,
                                       excerpt=example[max(0,pos-50):pos+len(name)+50],
                                       proposal=target,alternatives=sorted(options)))
                if not matches:
                    unknown.setdefault(name,{}).setdefault(target,number)
                prior.add(target)
            if not located:
                issues.append(dict(check="Occurrence unresolved",source=name,chunk=chunk["chunk_id"]))
    for name, proposals in unknown.items():
        if len(set(proposals.values())) > 1:
            issues.append(dict(check="Compare meanings across chapters",source=name,
                               alternatives=sorted(proposals),chapters=sorted(set(proposals.values())),
                               examples=proposals))
    return list(notes.values()),issues


def _validate_newterms_tsv_bytes(
    raw_bytes: bytes,
    mg_doc: dict[str, Any],
) -> tuple[list[dict[str, str]], list[str]]:
    """Parse and validate 3-column newterms TSV strictly from already-read bytes (zero TOCTOU)."""
    errors: list[str] = []
    items: list[dict[str, str]] = []
    try:
        text = raw_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        return [], [f"NEWTERMS_INVALID_UTF8:{exc}"]
    seen_src: dict[str, str] = {}
    for idx, raw_ln in enumerate(text.splitlines(), 1):
        if not raw_ln.strip():
            continue
        cols = raw_ln.split("\t")
        if len(cols) != 3:
            errors.append(f"NEWTERMS_BAD_COLUMNS:L{idx}:expected_3_got_{len(cols)}")
            continue
        src, tgt, cat = (c.strip() for c in cols)
        if idx == 1 and (src.lower(), tgt.lower(), cat.lower()) == ("source", "target", "category"):
            continue
        if not src or not tgt or not cat:
            errors.append(f"NEWTERMS_EMPTY_CELL:L{idx}")
            continue
        for pat, code in vs.BANNED_METADATA_PATTERNS:
            if pat.search(src) or pat.search(tgt) or pat.search(cat):
                errors.append(f"NEWTERMS_BANNED_META:L{idx}:{code}")
        seen_src[src] = tgt
        items.append({"source": src, "target": tgt, "category": cat})
    return items, errors


def _target_bracket_alerts(src, right):
    left = [s for s in src.splitlines() if s.strip()]
    alerts, pending = set(), []
    for i, line in enumerate(right, 1):
        if "《" in line or "》" in line:
            alerts.add(i)
        marks = re.findall("[【】]", line)
        if not marks:
            continue
        aligned = len(left) == len(right) and marks == re.findall("[【】]", left[i-1])
        if not aligned or "【】" in line:
            alerts.add(i)
        # A quoted stanza may span paragraphs. Require both endpoints in place.
        for mark in marks:
            if mark == "【":
                pending.append((i, aligned))
            elif pending:
                start, matched = pending.pop()
                if not (aligned and matched):
                    alerts.update((start, i))
            else:
                alerts.add(i)
    alerts.update(start for start, _ in pending)
    return sorted(alerts)


def _open_dialogue(marks):
    if marks in ("“", "「", "『", "‘"):
        return True
    if not marks or marks[0] not in "“「『":
        return False
    closing = {"“": "”", "‘": "’", "「": "」", "『": "』"}
    stack = []
    for mark in marks[1:]:
        if mark in closing:
            stack.append(closing[mark])
        elif not stack or stack.pop() != mark:
            return False
    return not stack


def _bad_quote_balance(marks):
    closing = {"“": "”", "‘": "’", "「": "」", "『": "』"}
    stack = []
    straight = False
    for mark in marks:
        if mark == '"':
            straight = not straight
        elif mark in closing:
            stack.append(closing[mark])
        elif mark in closing.values():
            if not stack or stack.pop() != mark:
                return True
    return bool(stack) or straight


def _line_quotes(line):
    import unicodedata as ud
    from workflow.helpers.inline_notes import without_note_markup
    text = without_note_markup(line, body=True)
    def apostrophe(i):
        if not (0 < i < len(text) - 1):
            return False
        pair = (text[i - 1], text[i + 1])
        return all((c.isalnum() or c == "_" or ud.category(c).startswith("M")) and not
                   ud.name(c, "").startswith(("CJK ", "HIRAGANA ", "KATAKANA ", "HANGUL ")) for c in pair)
    return "".join(c for i, c in enumerate(text) if c in '“”「」『』"‘’' and not (c == "’" and apostrophe(i)))


def _intake_quote_warnings(pairs):
    alerts = []
    for ch, src, dst in pairs:
        left = [_line_quotes(x) for x in src.splitlines() if x.strip()]
        right = [_line_quotes(x) for x in dst.splitlines() if x.strip()]
        wrong = set()
        if len(left) == len(right):
            w = [i for i, (x, y) in enumerate(zip(left, right), 1) if x != y and sorted(x) == sorted(y)]
            if w:
                wrong = set(w)
                alerts.append(dict(check="quote order", chapter=ch, paragraphs=w))
        uneven = [i for i, q in enumerate(right, 1) if i not in wrong and _bad_quote_balance(q) and
                  (len(right) != len(left) or not (_open_dialogue(q) and (q == left[i - 1] or _open_dialogue(left[i - 1]))))]
        if uneven:
            alerts.append(dict(check="unbalanced quotes", chapter=ch, side="target", paragraphs=uneven))
    return alerts


def validate_chunk(workspace,args,*,record=False):
    from workflow.helpers import batch, _common as cm
    nd = get_novel_dir(workspace,args.novel)
    bd = get_batch_dir(workspace,args.novel,args.batch)
    with novel_commit_lock(nd) if record else contextlib.nullcontext():
        state = load_batch_state(workspace,bd)
        profile = load_novel_profile(workspace,nd)
        chunk = next((c for c in state.get("w3_chunks",[]) if c["chunk_id"]==args.chunk_id),None)
        if not chunk or cm.pinned_delivery(state) or (bd/"RAW0.txt").exists():
            raise NWUError(EXIT_CONFLICT,"NO_ACTIVE_CHUNK",str(args.chunk_id) + next(
                (f" — use --chunk-id {row['chunk_id']}" for row in state.get("w3_chunks",[])
                 if Path(row.get("output_relpath","")).parent.name==args.chunk_id and row.get("output_relpath")),""))
        path = batch._chunk_path(bd,chunk.get("output_relpath"))
        candidate = None if record else getattr(args, "candidate_file", None)
        def staged(name):
            source = cm.assert_no_junction_escape(Path(name).absolute(), bd/"staging")
            if not source.is_file() or check_input_path(name,workspace,nd.name) != source:
                raise NWUError(EXIT_CONFLICT,"INVALID_CANDIDATE",str(name))
            return source

        if candidate is None and getattr(args,"output",None) is not None and path != check_input_path(args.output,workspace,nd.name):
            raise NWUError(EXIT_CONFLICT,"WRONG_ASSIGNMENT",str(path))
        source = read_bytes_strict(bd/"SOURCE_CLEAN.txt")
        if sha256_bytes(source)!=state.get("source_clean_sha"):
            raise NWUError(EXIT_CONFLICT,"SOURCE_CHANGED",str(bd))
        if not chunk.get("input_sha"):
            raise NWUError(EXIT_CONFLICT,"LEGACY_CHUNK","Compare the existing translation and reissue just this assignment with w3-next --reissue")
        parts = cm.indexed_chapters(source,profile,"source")
        authority = batch._authority(nd)
        inputs = batch._direct_pack(nd,bd,profile,state,parts,chunk,master=authority)
        if batch._compact_mode(chunk):
            cm.read_parts(path.parent,read_bytes_strict(path.parent/"input.md"),direct=True,verify=True)
        if (sha256_bytes(dump_json_bytes(inputs))!=chunk["input_sha"]
            or sha256_file(path.parent/"input.md")!=chunk["pack_sha"]
            or read_utf8_strict(batch._chunk_path(bd,chunk["prefix"]))!=inputs["style"]):
            raise NWUError(EXIT_CONFLICT,"CHUNK_INPUT_CHANGED","Reopen affected text and reissue this chunk")
        if candidate == "-":
            data = sys.stdin.buffer.read()
        else:
            data = read_bytes_strict(staged(candidate) if candidate is not None else path)
        text = data.decode("utf-8")
        cm.check_editorial(text)
        src = inputs["source"]
        if not text.strip() or "\ufffd" in text or _detect_chinese_content(text)["is_chinese"]:
            raise NWUError(EXIT_CONFLICT,"CHECK_TRANSLATION",str(path))
        sections = parse_chapters_from_bytes(data,profile)
        expected = [] if chunk.get("lines",[1])[0]>1 else chunk["chapters"]
        if [s.chapter_num for s in sections]!=expected or (sections and data[:sections[0].start_byte].strip()):
            raise NWUError(EXIT_CONFLICT,"WRONG_CHAPTERS",str(expected))
        title_only = {int(r["canonical_chapter"]) for r in cm.read_chapter_map(nd)
                      if r["edition_id"].casefold() == state["edition_id"].casefold() and r["status"] == "TITLE_ONLY"}
        for section in sections:
            if not section.body_text.strip() and (section.chapter_num in title_only or section.chapter_num in state.get("title_only",[])):
                continue
            if chunk.get("lines"):
                if not b"".join(src.encode().splitlines(True)[1:]).strip():
                    continue
            if not section.body_text.strip():
                raise NWUError(EXIT_CONFLICT,"MISSING_BODY",str(section.chapter_num))
            if not chunk.get("lines"):
                if (_detect_chinese_content(section.body_text)["is_chinese"]
                        or _assess_vietnamese_density(section.body_text)["lang_status"] == "NON_VI_FAIL"):
                    raise NWUError(EXIT_CONFLICT,"CHECK_TRANSLATION",str(section.chapter_num))
        warnings = _quote_mix(text)
        pairs = ([(chunk["chapters"][0], src, text)] if chunk.get("lines") else
                 ((s.chapter_num, parts[s.chapter_num].raw_bytes.decode(), s.raw_bytes.decode())
                  for s in sections))
        spacing = cm.paragraph_spacing(profile, pairs)
        if spacing:
            warnings.append(dict(check="paragraph spacing", **spacing))
        from workflow.helpers.inline_notes import without_note_markup
        def quotes(line):
            import unicodedata as ud
            text = without_note_markup(line,body=True)
            def apostrophe(i):
                if not (0<i<len(text)-1):
                    return False
                pair = (text[i-1],text[i+1])
                return all((c.isalnum() or c=="_" or ud.category(c).startswith("M")) and not
                           ud.name(c,"").startswith(("CJK ","HIRAGANA ","KATAKANA ","HANGUL ")) for c in pair)
            return "".join(c for i,c in enumerate(text) if c in '“”「」『』"‘’' and not (c=="’" and apostrophe(i)))
        left,right=([quotes(x) for x in t.splitlines() if x.strip()] for t in (src,text))
        wrong_set = set()
        if len(left)==len(right):
            offsets=[i for i,(x,y) in enumerate(zip(left,right),1) if len(x)!=len(y)]
            if offsets:
                warnings.append(dict(check="dialogue by paragraph",paragraphs=offsets))
            wrong=[i for i,(x,y) in enumerate(zip(left,right),1) if x!=y and sorted(x)==sorted(y)]
            if wrong:
                wrong_set = set(wrong)
                warnings.append(dict(check="quote order",paragraphs=wrong))
        for side,lines,other in (("source",left,right),("target",right,left)):
            uneven=[i for i,q in enumerate(lines,1) if (side != "target" or i not in wrong_set) and _bad_quote_balance(q) and
                    (len(lines)!=len(other) or not (_open_dialogue(q) and (q==other[i-1] or _open_dialogue(other[i-1]))))]
            if uneven:
                warnings.append(dict(check="unbalanced quotes",side=side,paragraphs=uneven))
        right = [x for x in text.splitlines() if x.strip()]
        dots=[i for i,x in enumerate(right,1) if re.search(r"\.{4,}",without_note_markup(x,body=True))]
        if dots:
            warnings.append(dict(check="repeated dots",paragraphs=dots))
        if str(profile.get("target_language","vi")).lower().startswith(("vi","en")):
            marks = _target_bracket_alerts(src, [without_note_markup(line, body=True) for line in right])
            if marks:
                warnings.append(dict(check="check target bracket convention",paragraphs=marks))
        if re.search(r"(?:\r?\n){3}",text):
            warnings.append(dict(check="extra blank lines"))
        for label,fn in (("dialogue",lambda s:len(quotes(s))),
                         ("paragraphs",lambda s:sum(bool(p.strip()) for p in s.splitlines()))):
            if fn(src)!=fn(text):
                alert = dict(check=label,source=fn(src),target=fn(text))
                if label == "dialogue":
                    alert.update(source_marks=dict(Counter(quotes(src))), target_marks=dict(Counter(quotes(text))))
                warnings.append(alert)
        clean_src = without_note_markup(text, body=True)
        exempt_cjk = sorted({
            str(tok).strip()
            for t in authority.get("terms", [])
            if t.get("decision_status") != "deprecated"
            for tok in (t.get("target") or "", *(u.get("target") or "" for u in t.get("uses", [])))
            if str(tok).strip() and cm.CJK_RE.search(str(tok))
        }, key=len, reverse=True)
        for tok in exempt_cjk:
            if tok in clean_src:
                clean_src = clean_src.replace(tok, " " * len(tok))
        if count_cjk_chars(clean_src):
            hits = [(n, m.group()) for n, line in enumerate(clean_src.splitlines(),1) for m in cm.CJK_RE.finditer(line)]
            if hits:
                warnings.insert(0, dict(check="source script",count=len(hits),line_samples=hits[:5]))
        if len(src) and not 0.5<len(text)/len(src)<6:
            warnings.append(dict(check="length",source=len(src),target=len(text)))
        for items in _check_w3_repetition_source_aware(src,text):
            warnings.extend(items)
        terms = []
        tsv = None
        if args.newterms:
            tsv = staged(args.newterms) if candidate is not None else check_input_path(args.newterms,workspace,nd.name)
        elif candidate is None:
            sibling = path.with_name("newterms.tsv")
            if os.path.lexists(sibling):  # Includes dangling symlinks and Windows junctions.
                tsv = staged(sibling)
        if tsv is not None:
            terms,errors = _validate_newterms_tsv_bytes(read_bytes_strict(tsv), authority)
            if errors:
                raise NWUError(EXIT_CONFLICT,"NEWTERMS_ERROR",str(errors))
            _, alerts = _proposal_notes([dict(chunk,newterms=terms)],parts,
                                        authority["terms"],state.get("edition_id"))
            warnings.extend(alerts)
        if record:
            fields = dict(status="validated", output_sha256=sha256_bytes(data),newterms=terms,warnings=warnings)
            if chunk | fields != chunk:
                chunk.update(fields)
                state.pop("w3_merged_sha",None)
                state["updated_at"] = cm.utc_now_iso()
                atomic_write_json(bd/"BATCH_STATE.json",state)
        return dict(recorded=record,chapters=chunk["chapters"],warnings=warnings,newterms=terms)


def _merge_checks(issues, seam):
    """Project only stdout. Keep the full handoff for W4."""
    quiet = {"dialogue", "dialogue by paragraph", "paragraph spacing", "paragraphs"}
    counts = {}
    highlights, joins = [], []
    for row in issues:
        keep = []
        for signal in row["signals"]:
            key = signal.get("check","unknown")
            if key == "unbalanced quotes":
                key += ":" + str(signal.get("side") or "unknown")
            counts[key] = counts.get(key,0) + 1
            if key == "paragraph spacing" and signal.get("form_review"):
                keep.append(dict(check=key, form_review=signal["form_review"]))
            elif key not in quiet and key != "unbalanced quotes:source":
                keep.append(signal)
        if keep:
            group = joins if all(s.get("check")==seam for s in keep) else highlights
            group.append(dict(row,signals=keep))
    visible = highlights + joins
    return visible, dict(total=sum(counts.values()), shown=sum(len(r["signals"]) for r in visible), by_check=counts)


def cmd_merge_w3_direct(workspace,args):
    seam = "Đối chiếu chỗ nối với đoạn dịch trước"
    from workflow.helpers import batch, _common as cm
    nd = get_novel_dir(workspace,args.novel)
    bd = get_batch_dir(workspace,args.novel,args.batch)
    with novel_commit_lock(nd):
        state = load_batch_state(workspace,bd)
        profile = load_novel_profile(workspace,nd)
        raw = read_bytes_strict(bd/"SOURCE_CLEAN.txt")
        if (bd/"RAW0.txt").exists() or cm.pinned_delivery(state) or sha256_bytes(raw)!=state.get("source_clean_sha"):
            raise NWUError(EXIT_CONFLICT,"CHECK_MERGE_INPUT",str(bd))
        parts = cm.indexed_chapters(raw,profile,"source")
        active = state["active_chapters"]
        chunks = sorted(state.get("w3_chunks",[]),key=lambda c:(c["chapters"][0],c.get("lines",[1])[0]))
        covered, notes, outputs, issues = [],[],[],[]
        start = 1
        for c in chunks:
            if c["status"]!="validated":
                raise NWUError(EXIT_CONFLICT,"CHUNK_PENDING",c["chunk_id"])
            first = c["chapters"][0]
            if c.get("lines"):
                i,j = c["lines"]
                if i!=start or (start>1 and first!=covered[-1]):
                    raise NWUError(EXIT_CONFLICT,"MISSING_OR_OVERLAPPING_LINES",c["chunk_id"])
                if i==1:
                    covered.append(first)
                start = 1 if j==len(parts[first].raw_bytes.splitlines()) else j+1
            elif start>1:
                raise NWUError(EXIT_CONFLICT,"MISSING_LINES",str(covered[-1]))
            else:
                covered.extend(c["chapters"])
            outputs.append(batch._read_output(bd,c))

            if c.get("check_seam"):
                issues.append(dict(chapters=c["chapters"][:1], **({"lines":c["lines"]} if c.get("lines") else {}), signals=[{"check":seam}]))
            if c.get("warnings"):
                issues.append(dict(chapters=c["chapters"],signals=c["warnings"]))
        notes, alerts = _proposal_notes(chunks,parts,read_json_file(nd/"MASTER_GLOSSARY.json")["terms"],state.get("edition_id"))
        for alert in alerts:
            if not any(alert in issue["signals"] for issue in issues):
                issues.append(dict(chapters=[alert["chapter"]] if "chapter" in alert else alert.get("chapters",[]),signals=[alert]))
        if covered!=active or start!=1:
            raise NWUError(EXIT_CONFLICT,"CHUNK_COVERAGE",f"Found {covered}, need {active} in order")
        gap = 1 if profile.get("blank_line_policy") in ("zero_blank_lines","compact") else 2
        pieces = [s.replace("\r\n","\n").replace("\r","\n") for s in outputs]
        merged = pieces[0]
        for piece in pieces[1:]:
            spacing = len(merged)-len(merged.rstrip("\n"))+len(piece)-len(piece.lstrip("\n"))
            if spacing>gap and profile.get("blank_line_policy")!="preserve":
                merged = merged.rstrip("\n")+"\n"*gap+piece.lstrip("\n")
            else:
                merged += "\n"*max(0,gap-spacing)+piece
        if profile.get("trailing_eol",True) and not merged.endswith("\n"):
            merged += "\n"
        elif not profile.get("trailing_eol",True):
            merged = merged.rstrip("\n")
        mix = _quote_mix(merged)
        if mix and not any(s.get("check") == "mixed double quotes" for issue in issues for s in issue["signals"] if isinstance(s, dict)):
            issues.append(dict(chapters=active, signals=mix))
        data = merged.encode()
        if list(cm.indexed_chapters(data,profile))!=active:
            raise NWUError(EXIT_CONFLICT,"MERGE_ORDER",str(active))
        sha = sha256_bytes(data)
        file = assert_no_junction_escape(bd/"staging"/f"merged_{sha[:16]}.txt",bd)
        if not file.exists():
            atomic_write_bytes(file,data,create_only=True)
        if read_bytes_strict(file)!=data:
            raise NWUError(EXIT_CONFLICT,"MERGE_OUTPUT_CHANGED",str(file))
        notes_path = assert_no_junction_escape(bd/"staging"/"w3_newterms_merged.json",bd)
        if notes or issues or notes_path.exists():
            atomic_write_json(notes_path,dict(terms=notes,check=issues))
        if state.get("w3_merged_sha") != sha:
            state.update(w3_merged_sha=sha, updated_at=cm.utc_now_iso())
            atomic_write_json(bd/"BATCH_STATE.json",state)
        check, summary = _merge_checks(issues, seam)
        result = dict(output=str(file))
        if notes_path.is_file():
            result["notes_path"] = str(notes_path)
        return dict(result, check_summary=summary, check=check, chapters=active, newterms=notes)


def cmd_upgrade_recover(workspace: Path, args: Any) -> dict[str, Any]:
    try:
        return _emergency_stdlib_system_recover(["--workspace", str(workspace), "--patch-id", args.patch_id])
    except _EmergencyRecoverError as exc:
        raise NWUError(exc.exit_code, exc.code, exc.message) from exc


def _workspace_upgrade(root, version):
    """Merge only product version values and retire obsolete lane metadata. Never install a marker from the ZIP."""
    path = assert_no_junction_escape(root / _WORKSPACE_REL, root)
    if path != root / _WORKSPACE_REL or path.is_symlink():
        raise NWUError(EXIT_CONFLICT, "INVALID_WORKSPACE", "Invalid workspace path")
    original = read_bytes_strict(path)
    doc = strict_json_loads(original.decode("utf-8"))
    if not isinstance(doc, dict):
        raise NWUError(EXIT_CONFLICT, "INVALID_WORKSPACE", "Invalid workspace object")
    preview = {}
    release = doc.get("release")
    if not isinstance(release, dict) or "active_version" not in release:
        raise NWUError(EXIT_CONFLICT, "INVALID_WORKSPACE", "Missing release.active_version")
    old = release["active_version"]
    new = "v" + version
    candidate = release.get("candidate_release")
    if old and candidate == old:
        release["candidate_release"] = new
    elif candidate != new:
        preview["candidate_preserved"] = True
    release["active_version"] = new
    retired_meta = []
    if "external_translation_lane" in doc:
        doc.pop("external_translation_lane", None)
        retired_meta.append("external_translation_lane")
    if retired_meta:
        preview["retired_metadata"] = retired_meta
    preview.update(previous=old, target=new)
    updated = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode() if (new != old or retired_meta) else original
    return path, original, updated, preview


_PRODUCT = "novel-workflow-unified"
_RELEASE = "https://github.com/minseane/"+_PRODUCT+"/releases/download/"


def _version_tuple(version):
    import re
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Invalid release version")
    return tuple(map(int,version.split(".")))


def _fetch_release(url, limit, *, reminder=False):
    import http.client, time, urllib.request, urllib.error
    attempts = 1 if reminder else 3
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=3 if reminder else 25) as response:
                data = response.read(limit+1)
                if len(data)>limit:
                    raise ValueError("Release asset too large")
                if int(response.headers.get("Content-Length",len(data)))!=len(data):
                    raise OSError("Incomplete download")
                return data
        except (OSError,http.client.HTTPException) as exc:
            if attempt+1==attempts:
                raise
            delay=attempt+1
            if isinstance(exc,urllib.error.HTTPError):
                if exc.code not in (408,429,500,502,503,504):
                    raise
                wait=exc.headers.get("Retry-After")
                if wait:
                    if not wait.isdecimal() or int(wait)>15:
                        raise
                    delay=int(wait)
            time.sleep(delay)


def _latest_release(workspace, *, reminder=False):
    import json, tomllib
    project=tomllib.loads((workspace/"pyproject.toml").read_text("utf-8-sig"))["project"]
    if project["name"].replace("_","-")!=_PRODUCT:
        raise ValueError("Wrong workspace product")
    info=json.loads(_fetch_release("https://api.github.com/repos/minseane/"+_PRODUCT+"/releases/latest",2**20,reminder=reminder))
    tag=info["tag_name"]
    if info.get("draft") or info.get("prerelease") or not tag.startswith("v"):
        raise ValueError("Stable releases only")
    latest,current=_version_tuple(tag[1:]),_version_tuple(project["version"])
    if latest<current and not reminder:
        raise ValueError("Refusing downgrade")
    return info,latest>current


def _check_reminder(workspace, *, preview=False):
    import json,datetime
    from workflow.helpers import _common as common
    today=datetime.date.today()
    def read():
        path=common.assert_no_junction_escape(workspace/"user_config"/"USER_PREFERENCES.json",workspace)
        if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_nlink!=1)):
            raise ValueError("Unsafe preferences")
        data=common.read_json_file(path) if path.exists() else {}
        if not isinstance(data,dict):
            raise ValueError("Invalid preferences")
        last=data.get("last_update_reminder_at")
        days=data.get("update_reminder_interval_days",7)
        due=data.get("update_reminder_enabled",True) is True and type(days) is int and 1<=days<=365 and (
            not last or (today-datetime.date.fromisoformat(last)).days>=days)
        return path,data,due
    try:
        path,prior,due=read()
        if preview or not due:
            return {"due":due}
        info,available=_latest_release(workspace,reminder=True)
        with NonBlockingFileLock(_system_lock_path(workspace)):
            path,now,due=read()
            if not due or now!=prior:
                return {"due":False}
            now["last_update_reminder_at"]=today.isoformat()
            common.atomic_write_json(path,now)
        return dict(due=True,available=available,tag=info["tag_name"])
    except Exception:
        # An optional reminder must never prevent normal work or advance the date on failure.
        return dict(due=False,checked=False)


def _download_release(workspace,folder):
    import hashlib
    info,_=_latest_release(workspace)
    tag=info["tag_name"]
    def asset(name,limit):
        entry,=[a for a in info["assets"] if a["name"]==name]
        url=_RELEASE+tag+"/"+name
        if entry["browser_download_url"]!=url or not 0<entry["size"]<=limit:
            raise ValueError("Wrong release asset")
        data=_fetch_release(url,entry["size"])
        digest=hashlib.sha256(data).hexdigest()
        if len(data)!=entry["size"] or (entry.get("digest") and entry["digest"]!="sha256:"+digest):
            raise ValueError("Asset digest or length mismatch")
        return data,digest
    filename=f"{_PRODUCT}-{tag[1:]}-source.zip"
    sums,_=asset("SHA256SUMS.txt",65536)
    expected,=[line.split()[0] for line in sums.decode("utf-8-sig").splitlines()
               if len(line.split())==2 and line.split()[1].lstrip("*")==filename]
    data,digest=asset(filename,256*1024*1024)
    if digest!=expected.lower():
        raise ValueError("Release SHA-256 mismatch")
    target=folder/filename
    with target.open("xb") as dest:
        dest.write(data)
    return target,tag,digest


def _is_reparse_or_symlink(path: Path) -> bool:
    try:
        if path.is_symlink():
            return True
        st = os.lstat(path)
        return bool(getattr(st, "st_file_attributes", 0) & 0x400)
    except OSError:
        return True


def _is_ignorable_os_file(path: Path) -> bool:
    if path.name.casefold() not in {".gitkeep", "desktop.ini"}:
        return False
    try:
        if path.is_symlink():
            return False
        st = os.lstat(path)
        return (
            stat.S_ISREG(st.st_mode)
            and st.st_nlink == 1
            and not (getattr(st, "st_file_attributes", 0) & 0x400)
        )
    except OSError:
        return False


_VALID_BATCH_STAGES = frozenset({"W1", "W2", "W3", "W4", "W5", "W6", "CLOSED"})


def _scan_open_batches(nd: Path) -> tuple[list[str], bool]:
    """Scan open batches only for foundation-review candidates (hardened against links/corrupt state)."""
    batches_dir = nd / "batches"
    if not batches_dir.exists() and not batches_dir.is_symlink():
        return [], False
    if _is_reparse_or_symlink(batches_dir) or not batches_dir.is_dir():
        return ["batches:UNKNOWN"], True
    try:
        assert_no_junction_escape(batches_dir, nd)
        entries = sorted(batches_dir.iterdir())
    except Exception:
        return ["batches:UNKNOWN"], True
    open_batches: list[str] = []
    unreadable = False
    for bdir in entries:
        if _is_ignorable_os_file(bdir):
            continue
        if _is_reparse_or_symlink(bdir) or not bdir.is_dir():
            open_batches.append(f"{bdir.name}:UNKNOWN")
            unreadable = True
            continue
        bp = bdir / "BATCH_STATE.json"
        try:
            if _is_reparse_or_symlink(bp):
                raise ValueError("unsafe_batch_state_link")
            st = os.lstat(bp)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise ValueError("unsafe_batch_state_file")
            assert_no_junction_escape(bp, nd)
            state = read_json_file(bp)
            if not isinstance(state, dict):
                raise ValueError("non_dict_batch_state")
            if state.get("novel_id") != nd.name:
                raise ValueError("batch_novel_id_mismatch")
            if state.get("batch_id") != bdir.name:
                raise ValueError("batch_id_mismatch")
            stage = state.get("stage")
            if not isinstance(stage, str) or stage not in _VALID_BATCH_STAGES:
                raise ValueError("invalid_batch_stage")
            if stage != "CLOSED":
                open_batches.append(f"{bdir.name}:{stage}")
        except Exception:
            open_batches.append(f"{bdir.name}:UNKNOWN")
            unreadable = True
    return open_batches, unreadable


def _scan_pending_upgrades(
    workspace: Path,
    novel_filter: str | None = None,
    preloaded: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Read-only summary of active novels needing Master v2, foundation review, or retired config cleanup."""
    root = workspace.resolve()
    target_gen = _cm.PROJECT_FOUNDATION_GEN
    nf_fold = novel_filter.casefold() if isinstance(novel_filter, str) and novel_filter else None
    legacy_master: list[str] = []
    legacy_config: list[dict[str, Any]] = []
    foundation_review: list[dict[str, Any]] = []
    archived_ids: set[str] = set()
    existing_ids: set[str] = set()
    novels_dir = root / "novels"
    if novels_dir.is_dir() and not _is_reparse_or_symlink(novels_dir):
        for nd in sorted(novels_dir.iterdir()):
            if _is_reparse_or_symlink(nd) or not nd.is_dir() or nd.name == "_template":
                continue
            existing_ids.add(nd.name.casefold())
            if nf_fold and nd.name.casefold() != nf_fold:
                continue
            cached = preloaded.get(nd.name) if isinstance(preloaded, dict) else None
            if isinstance(cached, dict) and "profile_ok" in cached and "master_ok" in cached:
                prof_ok = bool(cached["profile_ok"])
                prof = cached.get("profile") if prof_ok and isinstance(cached.get("profile"), dict) else None
                master_ok = bool(cached["master_ok"])
                master = cached.get("master") if master_ok and isinstance(cached.get("master"), dict) else None
            else:
                prof_ok = False
                prof = None
                try:
                    pp = assert_no_junction_escape(nd / "NOVEL_PROFILE.json", nd)
                    if pp.is_file() and not _is_reparse_or_symlink(pp):
                        pdoc = read_json_file(pp)
                        if isinstance(pdoc, dict):
                            prof_ok = True
                            prof = pdoc
                except Exception:
                    pass
                master_ok = False
                master = None
                try:
                    mp = assert_no_junction_escape(nd / "MASTER_GLOSSARY.json", nd)
                    if mp.is_file() and not _is_reparse_or_symlink(mp):
                        mdoc = read_json_file(mp)
                        if isinstance(mdoc, dict):
                            master_ok = True
                            master = mdoc
                except Exception:
                    pass
            display_title = (
                prof.get("display_title")
                if (prof_ok and isinstance(prof.get("display_title"), str) and prof.get("display_title").strip())
                else nd.name
            )
            has_fgen = prof_ok and ("foundation_gen" in prof)
            raw_fgen = prof.get("foundation_gen") if has_fgen else None
            valid_fgen = has_fgen and (type(raw_fgen) is int and raw_fgen >= 1)
            invalid_fgen = has_fgen and not valid_fgen
            reported_fgen = raw_fgen if valid_fgen else None

            base_reasons: list[str] = []
            if not prof_ok:
                base_reasons.append("unreadable_profile")
            else:
                if prof.get("novel_id") != nd.name:
                    base_reasons.append("novel_id_mismatch")
                psv = prof.get("schema_version")
                if not (type(psv) is int and psv in (1, 2)):
                    base_reasons.append("unreadable_profile")
            if not master_ok:
                base_reasons.append("unreadable_master")
            elif master.get("novel_id") != nd.name:
                if "novel_id_mismatch" not in base_reasons:
                    base_reasons.append("novel_id_mismatch")
            if base_reasons:
                if invalid_fgen:
                    base_reasons.append("invalid_foundation_gen")
                open_batches, bad_batch = _scan_open_batches(nd)
                if bad_batch:
                    base_reasons.append("unreadable_batch_state")
                foundation_review.append({
                    "novel_id": nd.name,
                    "display_title": display_title,
                    "status": "unverified",
                    "foundation_gen": reported_fgen,
                    "open_batches": open_batches,
                    "reasons": base_reasons,
                })
                continue

            if prof.get("lifecycle_status") in ("completed", "archived"):
                archived_ids.add(nd.name.casefold())
                continue
            pkeys = sorted(k for k in _cm.RETIRED_CONFIG_KEYS if k in prof)
            if pkeys:
                legacy_config.append({"scope": "novel_profile", "novel_id": nd.name, "keys": pkeys})

            mver = master.get("schema_version")
            if type(mver) is int and mver == 1:
                legacy_master.append(nd.name)
                if has_fgen:
                    reasons = ["v1_with_foundation_gen"]
                    if invalid_fgen:
                        reasons.append("invalid_foundation_gen")
                    open_batches, bad_batch = _scan_open_batches(nd)
                    if bad_batch:
                        reasons.append("unreadable_batch_state")
                    foundation_review.append({
                        "novel_id": nd.name,
                        "display_title": display_title,
                        "status": "unverified",
                        "foundation_gen": reported_fgen,
                        "open_batches": open_batches,
                        "reasons": reasons,
                    })
                continue

            if type(mver) is int and mver == 2:
                problems = cached.get("tier2_problems") if isinstance(cached, dict) else None
                if problems is None:
                    problems = _cm.tier2_problems(nd, master, prof)
                reasons = list(problems)
                if invalid_fgen:
                    reasons.append("invalid_foundation_gen")
                if not (isinstance(prof.get("primary_genre"), str) and prof.get("primary_genre").strip()):
                    reasons.append("missing_primary_genre")
                if problems or invalid_fgen:
                    fstatus = "unverified"
                elif not has_fgen:
                    fstatus = "untracked"
                elif raw_fgen < target_gen:
                    fstatus = "outdated"
                elif raw_fgen > target_gen:
                    fstatus = "ahead_of_core"
                else:
                    continue
                open_batches, bad_batch = _scan_open_batches(nd)
                if bad_batch:
                    reasons.append("unreadable_batch_state")
                foundation_review.append({
                    "novel_id": nd.name,
                    "display_title": display_title,
                    "status": fstatus,
                    "foundation_gen": reported_fgen,
                    "open_batches": open_batches,
                    "reasons": reasons,
                })
                continue

            reasons = ["unreadable_master"]
            if invalid_fgen:
                reasons.append("invalid_foundation_gen")
            open_batches, bad_batch = _scan_open_batches(nd)
            if bad_batch:
                reasons.append("unreadable_batch_state")
            foundation_review.append({
                "novel_id": nd.name,
                "display_title": display_title,
                "status": "unverified",
                "foundation_gen": reported_fgen,
                "open_batches": open_batches,
                "reasons": reasons,
            })
    try:
        prefs_path = assert_no_junction_escape(root / "user_config" / "USER_PREFERENCES.json", root)
        if prefs_path.is_file() and not prefs_path.is_symlink():
            prefs = read_json_file(prefs_path)
            if isinstance(prefs, dict):
                if not nf_fold:
                    gkeys = sorted(k for k in _cm.RETIRED_CONFIG_KEYS if k in prefs)
                    if gkeys:
                        legacy_config.append({"scope": "user_prefs", "keys": gkeys})
                nprefs = prefs.get("novel_prefs")
                if isinstance(nprefs, dict):
                    for nid, entry in sorted(nprefs.items()):
                        if nf_fold and nid.casefold() != nf_fold:
                            continue
                        if nid.casefold() in archived_ids or not isinstance(entry, dict):
                            continue
                        nkeys = sorted(k for k in _cm.RETIRED_CONFIG_KEYS if k in entry)
                        if nkeys:
                            row: dict[str, Any] = {"scope": "novel_prefs", "novel_id": nid, "keys": nkeys}
                            if nid.casefold() not in existing_ids:
                                row["orphan"] = True
                            legacy_config.append(row)
    except Exception:
        pass
    suggested = None
    if legacy_config:
        first_existing_novel = next(
            (row["novel_id"] for row in legacy_config if row.get("novel_id") and not row.get("orphan")),
            None,
        )
        needs_prefs = any(row["scope"] in ("user_prefs", "novel_prefs") for row in legacy_config)
        if needs_prefs and first_existing_novel:
            suggested = f"batch migrate-novel --novel {first_existing_novel} --clean-config --include-user-prefs --dry-run"
        elif needs_prefs:
            suggested = "batch migrate-novel --clean-config --include-user-prefs --dry-run"
        elif first_existing_novel:
            suggested = f"batch migrate-novel --novel {first_existing_novel} --clean-config --dry-run"
    return {
        "legacy_master_novels": legacy_master,
        "legacy_config": legacy_config,
        "suggested_action": suggested,
        "current_foundation_gen": target_gen,
        "foundation_review_novels": foundation_review,
    }


def _post_check(workspace, expected):
    """Read the installed code after the upgrade lock is released, including on NOOP."""
    import json, subprocess
    root = workspace.resolve()
    launcher = root / "nwu.py"
    env = dict(os.environ, NWU_ROOT=str(root))
    fallback_cache: list[tuple[dict[str, Any], bool]] = []

    def _fallback_pending() -> tuple[dict[str, Any], bool]:
        if not fallback_cache:
            try:
                fallback_cache.append((_scan_pending_upgrades(root), True))
            except Exception:
                fallback_cache.append((
                    {
                        "legacy_master_novels": [],
                        "legacy_config": [],
                        "suggested_action": None,
                        "current_foundation_gen": None,
                        "foundation_review_novels": [],
                    },
                    False,
                ))
        return fallback_cache[0]

    def invoke(*argv):
        return subprocess.run([sys.executable, "-X", "utf8", "-B", str(launcher), *argv],
                              cwd=root, env=env, capture_output=True, encoding="utf8", timeout=90)
    try:
        version = invoke("--version")
        health = invoke("diagnose", "--json")
        info = json.loads(health.stdout)
        if (version.returncode or version.stdout.strip() != "nwu "+expected
                or info["nwu_version"] != expected or Path(info["workspace_root"]).resolve() != root
                or not info["workspace_valid"] or info["operation"] != "nwu.diagnose"):
            raise ValueError("Target workspace or version mismatch")
        pending = [row["pending_wal_intents"] for row in info["novels"]]
        issues = list(info["issues"])
        retained = sum(s.startswith("WAL_STAGE_RETAINED:") for s in issues)
        total = sum(pending) if all(type(n) is int for n in pending) else None
        status = info["status"]
        if health.returncode or status not in ("OK", "WARN"):
            status = "ERROR"
        elif total != 0 or issues:
            status = "WARN"
        pu = info.get("pending_upgrades")
        if isinstance(pu, dict):
            pending_upgrades = pu
        else:
            pending_upgrades, scan_ok = _fallback_pending()
            if not scan_ok:
                if "PENDING_UPGRADES_SCAN_UNAVAILABLE" not in issues:
                    issues.append("PENDING_UPGRADES_SCAN_UNAVAILABLE")
                if status == "OK":
                    status = "WARN"
        return dict(status=status, version=expected, pending_wal_intents=total,
                    retained_wal_count=retained, issues=issues, legacy_novels=info.get("legacy_novels",[]),
                    pending_upgrades=pending_upgrades)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        pending_upgrades, scan_ok = _fallback_pending()
        err_issues = [f"Installed Core check incomplete: {exc}"]
        if not scan_ok:
            err_issues.append("PENDING_UPGRADES_SCAN_UNAVAILABLE")
        return dict(status="ERROR", pending_wal_intents=None, retained_wal_count=None,
                    issues=err_issues, pending_upgrades=pending_upgrades)


def _upgrade_entry(workspace,args):
    import tempfile, argparse, http.client
    if getattr(args,"check_reminder",False):
        return _check_reminder(workspace,preview=args.check_only)
    def run(options):
        result=cmd_upgrade_zip(workspace,options)
        result.update(saved_skill_sha256=options.saved_skill_sha256,
                      prior_saved_skill_sha256=options.prior_saved_skill_sha256,
                      saved_skill_changed=options.saved_skill_sha256!=options.prior_saved_skill_sha256)
        return result
    def finalize(result, expected_version):
        if args.check_only:
            return result
        check = _post_check(workspace, expected_version)
        refresh = result.get("core_hydration_zip_refresh", {})
        result.update(post_check=check, hydration_refreshed=refresh.get("refreshed", False),
                      pending_upgrades=check.get("pending_upgrades", {}))
        if check["status"] != "OK" or refresh.get("warning"):
            result["message"] = f'Core {result["status"]}. Diagnose {check["status"]}. '+refresh.get("warning", "")
        return result
    if not getattr(args,"latest",False):
        result=run(args)
        expected=getattr(args,"target_version",None) or str((result.get("workspace_version") or {}).get("target","")).lstrip("v")
        return finalize(result, expected)
    with tempfile.TemporaryDirectory(prefix="upgrade-") as tmp:
        try:
            path,tag,digest=_download_release(workspace,Path(tmp))
        except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,http.client.HTTPException) as exc:
            raise NWUError(EXIT_IO,"RELEASE_DOWNLOAD_FAILED",str(exc)) from exc
        result=run(argparse.Namespace(**{**vars(args),"zip":str(path),"release_tag":tag,"release_digest":digest,"allow_retire":True}))
        result.update(tag=tag,asset=path.name)
        finalize(result, tag[1:])
        result.pop("zip_path",None)
        return result


def cmd_upgrade_zip(workspace: Path, args: Any) -> dict[str, Any]:
    """In-place zero-novel-copy Core upgrade from an official Release ZIP using SYSTEM_VERSIONS.json allowlist.

    Updates ONLY tracked Core files in place while preserving novels/* (except _template), user_config/,
    local_overrides/, and .git/ untouched (0 bytes copied from user novels).
    """
    ws_real = resolve_real(workspace)
    zip_path = check_input_path(args.zip, ws_real)
    if not zip_path.is_file():
        raise NWUError(EXIT_IO, "UPGRADE_ZIP_NOT_FOUND", f"Release ZIP not found: {zip_path}")
    check_only = bool(getattr(args, "check_only", False))

    raw_members: dict[str, bytes] = {}
    seen: set[str] = set()
    budget_state: dict[str, int] = {"total": 0}
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                    raise NWUError(
                        EXIT_CONFLICT,
                        "UPGRADE_ZIP_SYMLINK_FORBIDDEN",
                        f"Symlink entry forbidden in Release ZIP: {info.filename!r}",
                    )
                norm_raw = info.filename.replace("\\", "/")
                if (norm_raw.casefold() in seen or ":" in norm_raw or
                        any(not part or part in (".", "..") or part.rstrip(" .") != part for part in norm_raw.split("/"))):
                    raise NWUError(EXIT_CONFLICT, "UPGRADE_ZIP_PATH_CONFLICT", f"Duplicate or ambiguous archive path: {info.filename!r}")
                seen.add(norm_raw.casefold())
                raw_members[norm_raw] = safe_zip_read(zf, info, budget_state=budget_state)
    except zipfile.BadZipFile as exc:
        raise NWUError(EXIT_USAGE, "UPGRADE_ZIP_CORRUPT", f"Corrupt Release ZIP {zip_path}: {exc}") from exc
    if not raw_members:
        raise NWUError(EXIT_USAGE, "UPGRADE_ZIP_EMPTY", f"Release ZIP has no files: {zip_path}")

    # Detect optional single top-level wrapper folder (e.g. GitHub Release ZIP 'Novel_Workflow_Unified-1.7.0/...')
    top_dirs = {m.split("/", 1)[0] for m in raw_members if "/" in m}
    has_root_file = any("/" not in m for m in raw_members)
    strip_prefix = ""
    if not has_root_file and len(top_dirs) == 1:
        cand_prefix = next(iter(top_dirs)) + "/"
        if (cand_prefix + "shared/system_patches/SYSTEM_VERSIONS.json") in raw_members:
            strip_prefix = cand_prefix

    members: dict[str, bytes] = {}
    for raw_name, payload in raw_members.items():
        rel = raw_name[len(strip_prefix) :] if (strip_prefix and raw_name.startswith(strip_prefix)) else raw_name
        rel = rel.replace("\\", "/").lstrip("/")
        if not rel:
            continue
        if not vs.is_safe_relative_path(rel):
            raise NWUError(EXIT_CONFLICT, "UPGRADE_ZIP_UNSAFE_PATH", f"Unsafe member path in Release ZIP: {raw_name!r}")
        members[rel] = payload

    sv_rel = "shared/system_patches/SYSTEM_VERSIONS.json"
    if sv_rel not in members:
        raise NWUError(
            EXIT_USAGE,
            "UPGRADE_ZIP_MISSING_MANIFEST",
            f"Release ZIP missing {sv_rel}; cannot verify Core allowlist.",
        )
    try:
        inc_sv = strict_json_loads(members[sv_rel].decode("utf-8", errors="strict"))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise NWUError(EXIT_USAGE, "UPGRADE_ZIP_INVALID_MANIFEST", f"Invalid {sv_rel} in Release ZIP: {exc}") from exc
    if not isinstance(inc_sv, dict) or not isinstance(inc_sv.get("tracked_files"), dict) or not inc_sv["tracked_files"]:
        raise NWUError(EXIT_USAGE, "UPGRADE_ZIP_INVALID_MANIFEST", "Incoming SYSTEM_VERSIONS.json missing tracked_files map")

    errors = vs.validate_json_schema(inc_sv, vs.load_schema(Path(__file__).resolve().parents[1] / "schemas", "SYSTEM_VERSIONS.schema.json"))
    if errors or "nwu.py" not in inc_sv["tracked_files"]:
        raise NWUError(EXIT_CONFLICT, "UPGRADE_ZIP_INVALID_MANIFEST", errors[0] if errors else "Product launcher missing from manifest.")
    if "pyproject.toml" not in inc_sv["tracked_files"] or "pyproject.toml" not in members:
        raise NWUError(EXIT_CONFLICT, "UPGRADE_WRONG_PRODUCT", "Use the verified release with tracked pyproject.toml.")
    import tomllib
    project = tomllib.loads(members["pyproject.toml"].decode("utf-8-sig")).get("project", {})
    if project.get("name") != "novel-workflow-unified" or not isinstance(project.get("version"), str) or not project["version"].strip():
        raise NWUError(EXIT_CONFLICT, "UPGRADE_WRONG_PRODUCT", "Check the release product and version.")
    args.target_version = project["version"].strip()
    inc_tracked: dict[str, dict[str, Any]] = inc_sv["tracked_files"]
    skill_name = "docs/GEMINI_TASK_USER_SKILL.md"
    args.saved_skill_sha256 = inc_tracked.get(skill_name,{}).get("sha256")
    if getattr(args,"release_tag",None):
        if args.release_tag!="v"+project["version"] or hashlib.sha256(zip_path.read_bytes()).hexdigest()!=args.release_digest:
            raise NWUError(EXIT_CONFLICT,"RELEASE_MISMATCH","Product version or digest mismatch")
    incoming_payloads: dict[str, bytes] = {}
    for rel, meta in sorted(inc_tracked.items()):
        norm_rel = str(rel).replace("\\", "/")
        if not _is_tracked_core_target(norm_rel):
            raise NWUError(
                EXIT_CONFLICT,
                "UPGRADE_ZIP_ALLOWLIST_VIOLATION",
                f"Incoming tracked_files entry escapes Core allowlist: {norm_rel!r}",
            )
        if norm_rel not in members:
            raise NWUError(
                EXIT_CONFLICT,
                "UPGRADE_ZIP_MISSING_TRACKED_FILE",
                f"Incoming tracked file missing from Release ZIP: {norm_rel!r}",
            )
        exp_sha = meta.get("sha256") if isinstance(meta, dict) else None
        actual_bytes = members[norm_rel]
        if norm_rel != rel or not _cache_path_allowed(rel) or meta.get("bytes") != len(actual_bytes):
            raise NWUError(EXIT_CONFLICT, "UPGRADE_MANIFEST_ENTRY", f"Unexpected path or size for {rel!r}")
        actual_sha = sha256_bytes(actual_bytes)
        if not isinstance(exp_sha, str) or actual_sha != exp_sha:
            raise NWUError(
                EXIT_CONFLICT,
                "UPGRADE_ZIP_SHA_MISMATCH",
                f"Release ZIP SHA-256 mismatch for {norm_rel!r}: expected {exp_sha}, got {actual_sha}",
            )
        incoming_payloads[norm_rel] = actual_bytes

    inc_manifest_sha = compute_core_manifest_sha(inc_tracked)
    declared_msha = inc_sv.get("core_manifest_sha256")
    if isinstance(declared_msha, str) and declared_msha and declared_msha != inc_manifest_sha:
        raise NWUError(
            EXIT_CONFLICT,
            "UPGRADE_ZIP_MANIFEST_SHA_MISMATCH",
            f"Incoming core_manifest_sha256 ({declared_msha}) != computed ({inc_manifest_sha})",
        )

    # Also allow updating strictly non-user root docs/metadata & docs/* if present in ZIP & safe (never WORKSPACE.json/novels/user_config)
    extra_updates: dict[str, bytes] = {}
    for erel in sorted(members):
        if erel in incoming_payloads:
            continue
        if erel in _UPGRADE_EXTRA_CORE_DOCS:
            extra_updates[erel] = members[erel]

    sp_dir = assert_no_junction_escape(ws_real / "shared" / "system_patches", ws_real)
    sv_live_path = sp_dir / "SYSTEM_VERSIONS.json"
    old_tracked: dict[str, Any] = {}
    old_release = None
    def _classify_upgrade_live(live_core) -> tuple[dict[str, Any], Any, list[str], list[str], list[str], list[str]]:
        o_tracked: dict[str, Any] = {}
        o_release: Any = None
        if sv_live_path.is_file():
            o_sv = read_json_file(sv_live_path, exit_on_bad_json=EXIT_USAGE)
            if isinstance(o_sv, dict):
                o_tracked = o_sv.get("tracked_files") if isinstance(o_sv.get("tracked_files"), dict) else {}
                o_release = o_sv.get("rules_version")
        incoming = incoming_payloads | extra_updates
        args.prior_saved_skill_sha256 = o_tracked.get(skill_name,{}).get("sha256")
        if not o_tracked or "nwu.py" not in o_tracked:
            raise NWUError(EXIT_CONFLICT, "UPGRADE_BASE_MISSING", "Use a clean installation beside this workspace. Its installed base is unknown.")
        base_dir = Path(args.base_dir).resolve(strict=True) if getattr(args, "base_dir", None) else None
        if base_dir and (base_dir == ws_real.resolve() or not (base_dir / sv_rel).is_file()
                         or sha256_file(base_dir / sv_rel) != sha256_file(sv_live_path)):
            raise NWUError(EXIT_CONFLICT, "UPGRADE_BASE_MISMATCH", "Supply the matching original distribution, separate from this installation.")
        a_files, u_files, uc_files, r_files, conflicts = [], [], [], [], []
        paths = set(incoming) | {k for k in o_tracked if _is_tracked_core_target(k) and _cache_path_allowed(k)}
        if len(paths) != len({k.casefold() for k in paths}):
            raise NWUError(EXIT_CONFLICT, "UPGRADE_PATH_ALIAS", "Incoming and installed names differ only by case.")
        for rel in sorted(paths):
            live = assert_no_junction_escape(ws_real / rel, ws_real)
            actual = sha256_file(live) if live.is_file() else None
            wanted = sha256_bytes(incoming[rel]) if rel in incoming else None
            prior = o_tracked.get(rel, {}).get("sha256")
            if prior is None and base_dir:
                old = assert_no_junction_escape(base_dir / rel, base_dir)
                if old.is_file():
                    prior = sha256_file(old)
            if live.exists() and not live.is_file():
                conflicts.append(rel)
            elif actual is not None and actual == wanted:
                uc_files.append(rel)
            elif actual != prior or (rel in o_tracked and not prior):
                conflicts.append(rel)
            elif wanted is None:
                r_files.append(rel)
            elif actual is None:
                a_files.append(rel)
            else:
                u_files.append(rel)
        # The post-swap manifest includes every file in managed roots, even local additions.
        conflicts.extend(sorted(set(live_core) - paths))
        if conflicts:
            raise NWUError(EXIT_CONFLICT, "UPGRADE_LOCAL_CONFLICT",
                "Keep local changes. Compare with --base-dir pointing to the previous clean distribution or install separately.",
                {"conflicts": conflicts, "added": a_files, "updated": u_files, "removed": r_files})
        if r_files and not check_only and not getattr(args, "allow_retire", False):
            raise NWUError(EXIT_CONFLICT, "UPGRADE_RETIRE_CONFIRMATION", "Review --check-only before authorizing --allow-retire.",
                {"removed_files": r_files})
        return o_tracked, o_release, a_files, u_files, uc_files, r_files

    def _summary():
        return {
            "workspace_version": version_preview,
            "status": "OK" if check_only else "NOOP",
            "check_only": check_only,
            "operation": "integrity.upgrade-zip",
            "zip_path": str(zip_path),
            "zip_sha256": sha256_file(zip_path),
            "from_rules_version": old_release,
            "to_rules_version": inc_sv["rules_version"],
            "incoming_manifest_sha256": inc_manifest_sha,
            "added_count": len(added_files),
            "updated_count": len(updated_files),
            "removed_count": len(removed_files),
            "unchanged_count": len(unchanged_files),
            "added_files": added_files,
            "updated_files": updated_files,
            "removed_files": removed_files,
            "novels_copied": 0,
            "user_data_untouched": True,
        }

    if check_only:
        _ot, old_release, added_files, updated_files, unchanged_files, removed_files = _classify_upgrade_live(collect_tracked_core_files(ws_real))
        *_, version_preview = _workspace_upgrade(ws_real, project["version"])
        return _summary()

    with NonBlockingFileLock(_system_lock_path(ws_real)):
        live_leases, _reaped_leases = reap_stale_helper_leases(ws_real)
        live_helpers = [l for l in live_leases if l.get("role") == "helper"]
        pending_root = assert_no_junction_escape(sp_dir / "pending", sp_dir)
        journal_path = assert_no_junction_escape(upgrade_journal_path(ws_real), pending_root)
        if journal_path.exists():
            raise NWUError(
                EXIT_LOCK_BUSY,
                "UPGRADE_RECOVERY_PENDING",
                "Incomplete upgrade swap journal detected; run 'integrity.py upgrade-recover' before upgrading.",
            )
        from workflow.helpers._common import _iter_intent_files
        pending_intents: list[str] = []
        novels_dir = ws_real / "novels"
        if novels_dir.is_dir():
            for child in sorted(novels_dir.iterdir()):
                if child.is_dir() and child.name != "_template":
                    for ip in _iter_intent_files(child):
                        pending_intents.append(ip.relative_to(ws_real).as_posix())
        if live_helpers or pending_intents:
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "UPGRADE_QUIESCENCE_BLOCKED",
                "Cannot upgrade Core files while helper leases are live, or WAL intents are pending.",
                {
                    "live_helper_leases": live_helpers,
                    "pending_wal_intents": pending_intents,
                },
            )

        live_core = collect_tracked_core_files(ws_real)
        old_tracked, old_release, added_files, updated_files, unchanged_files, removed_files = _classify_upgrade_live(live_core)
        marker, original, updated, version_preview = _workspace_upgrade(ws_real, project["version"])
        pre_manifest_sha = compute_core_manifest_sha(live_core)
        if (not (added_files or updated_files or removed_files) and updated == original
                and sv_live_path.read_bytes() == members[sv_rel] and pre_manifest_sha == inc_manifest_sha):
            return _summary()
        now = utc_now_iso()
        ts_compact = now.replace("-", "").replace(":", "").replace("T", "_").split(".")[0].rstrip("Z")
        backup_id = f"upgrade_{ts_compact}_{inc_manifest_sha[:8]}_{os.urandom(4).hex()}"
        backups_root = assert_no_junction_escape(sp_dir / "backups", sp_dir)
        backup_dir = assert_no_junction_escape(backups_root / backup_id, backups_root)
        backup_dir.mkdir(parents=True, exist_ok=False)

        # Back up ONLY replaced/removed Core/extra files + SYSTEM_VERSIONS.json (zero novel bytes copied!)
        sv_existed_before = sv_live_path.is_file()
        sv_base_sha: str | None = None
        sv_backup_rel: str | None = None
        if sv_existed_before:
            sv_orig_bytes = read_bytes_strict(sv_live_path)
            sv_base_sha = sha256_bytes(sv_orig_bytes)
            sv_backup_rel = sv_rel
            atomic_write_bytes(backup_dir / sv_backup_rel, sv_orig_bytes, verify_readback=True)

        all_incoming = dict(incoming_payloads)
        all_incoming.update(extra_updates)
        journal_changes: list[dict[str, Any]] = []

        for rel in sorted(updated_files):
            live_p = assert_no_junction_escape(ws_real / rel, ws_real)
            orig_bytes = read_bytes_strict(live_p)
            atomic_write_bytes(backup_dir / rel, orig_bytes, verify_readback=True)
            journal_changes.append(
                {
                    "target_relpath": rel,
                    "existed_before": True,
                    "removed": False,
                    "is_extra_doc": rel not in incoming_payloads,
                    "base_sha256": sha256_bytes(orig_bytes),
                    "result_sha256": sha256_bytes(all_incoming[rel]),
                    "backup_relpath": rel,
                }
            )
        for rel in sorted(added_files):
            journal_changes.append(
                {
                    "target_relpath": rel,
                    "existed_before": False,
                    "removed": False,
                    "is_extra_doc": rel not in incoming_payloads,
                    "base_sha256": None,
                    "result_sha256": sha256_bytes(all_incoming[rel]),
                    "backup_relpath": None,
                }
            )
        for rel in sorted(removed_files):
            live_p = _assert_resolved_core_target(ws_real, rel)
            orig_bytes = read_bytes_strict(live_p)
            atomic_write_bytes(backup_dir / rel, orig_bytes, verify_readback=True)
            journal_changes.append(
                {
                    "target_relpath": rel,
                    "existed_before": True,
                    "removed": True,
                    "is_extra_doc": False,
                    "base_sha256": sha256_bytes(orig_bytes),
                    "result_sha256": None,
                    "backup_relpath": rel,
                }
            )

        # Write durable crash-recovery swap journal BEFORE first live write
        journal_doc = {
            "schema_version": 1,
            "kind": "upgrade_zip",
            "patch_id": backup_id,
            "status": "SWAPPING",
            "from_rules_version": old_release,
            "to_rules_version": inc_sv["rules_version"],
            "pre_patch_manifest_sha256": pre_manifest_sha,
            "post_patch_manifest_sha256": inc_manifest_sha,
            "backups_relpath": f"shared/system_patches/backups/{backup_id}",
            "sv_existed_before": sv_existed_before,
            "sv_base_sha256": sv_base_sha,
            "sv_result_sha256": sha256_bytes(members[sv_rel]),
            "sv_backup_relpath": sv_backup_rel,
            "started_at": now,
            "changes": journal_changes,
        }
        if updated != original:
            atomic_write_bytes(backup_dir / _WORKSPACE_BACKUP, original, verify_readback=True)
            journal_doc.update(workspace_base_sha256=hashlib.sha256(original).hexdigest(),
                               workspace_result_sha256=hashlib.sha256(updated).hexdigest(),
                               workspace_backup_relpath=_WORKSPACE_BACKUP)
        atomic_write_json(journal_path, journal_doc)

        crash_stage = os.environ.get("NWU_TEST_UPGRADE_CRASH_STAGE", "").strip() if os.environ.get("NWU_TEST_MODE") == "1" else ""

        # Apply updated files, then added files, then remove obsolete tracked files
        for rel in sorted(updated_files):
            live_p = _assert_resolved_core_target(ws_real, rel) if rel in incoming_payloads else assert_no_junction_escape(ws_real / rel, ws_real)
            atomic_write_bytes(live_p, all_incoming[rel], verify_readback=True)
        if crash_stage == "after_updated":
            os._exit(99)

        for rel in sorted(added_files):
            live_p = _assert_resolved_core_target(ws_real, rel) if rel in incoming_payloads else assert_no_junction_escape(ws_real / rel, ws_real)
            atomic_write_bytes(live_p, all_incoming[rel], verify_readback=True)
        if crash_stage == "after_added":
            os._exit(99)

        for rel in sorted(removed_files):
            live_p = _assert_resolved_core_target(ws_real, rel)
            if live_p.is_file():
                live_p.unlink()
                _fsync_dir(live_p.parent)
                parent = live_p.parent
                while parent != ws_real and parent.is_relative_to(ws_real):
                    try:
                        if parent.is_symlink() or any(parent.iterdir()):
                            break
                        parent.rmdir()
                    except OSError:
                        break
                    parent = parent.parent
        if crash_stage == "before_workspace":
            os._exit(99)
        if marker.read_bytes() != original:
            raise NWUError(EXIT_CONFLICT, "TARGET_MODIFIED_SINCE_APPLY", _WORKSPACE_REL)
        if updated != original:
            atomic_write_bytes(marker, updated, verify_readback=True)
        if crash_stage == "before_sv":
            os._exit(99)

        # Write updated SYSTEM_VERSIONS.json and verify post-upgrade manifest parity
        atomic_write_bytes(sv_live_path, members[sv_rel], verify_readback=True)
        after_tracked = collect_tracked_core_files(ws_real)
        after_manifest_sha = compute_core_manifest_sha(after_tracked)
        if after_manifest_sha != inc_manifest_sha:
            raise NWUError(
                EXIT_IO,
                "UPGRADE_POST_MANIFEST_MISMATCH",
                f"Post-upgrade Core manifest ({after_manifest_sha}) != incoming ({inc_manifest_sha}); run 'integrity.py upgrade-recover --patch-id {backup_id}'",
            )
        for rel, payload in (incoming_payloads | extra_updates).items():
            live = assert_no_junction_escape(ws_real / rel, ws_real)
            if not live.is_file() or sha256_file(live) != sha256_bytes(payload):
                raise NWUError(EXIT_CONFLICT, "UPGRADE_READBACK_FAILED", f"Check {rel}. Retain the journal for recovery.")
        if sv_live_path.read_bytes() != members[sv_rel] or any((ws_real / rel).exists() for rel in removed_files):
            raise NWUError(EXIT_CONFLICT, "UPGRADE_READBACK_FAILED", "Verify the manifest and retired files before recovery.")
        if marker.read_bytes() != updated:
            raise NWUError(EXIT_CONFLICT, "UPGRADE_READBACK_FAILED", _WORKSPACE_REL)
        if crash_stage == "before_journal_unlink":
            os._exit(99)

        try:
            journal_path.unlink()
            _fsync_dir(journal_path.parent)
        except OSError as exc:
            raise NWUError(
                EXIT_IO,
                "UPGRADE_JOURNAL_UNLINK_FAILED",
                f"Failed removing upgrade swap journal {journal_path}: {exc}",
            ) from exc

        hydration_refresh = maybe_refresh_core_hydration_zip(ws_real)
        return {
            "status": "UPGRADED_VERIFIED",
            "workspace_version": version_preview,
            "operation": "integrity.upgrade-zip",
            "patch_id": backup_id,
            "zip_path": str(zip_path),
            "zip_sha256": sha256_file(zip_path),
            "from_rules_version": old_release,
            "to_rules_version": inc_sv["rules_version"],
            "post_upgrade_manifest_sha256": after_manifest_sha,
            "backup_relpath": f"shared/system_patches/backups/{backup_id}",
            "added_count": len(added_files),
            "updated_count": len(updated_files),
            "removed_count": len(removed_files),
            "unchanged_count": len(unchanged_files),
            "novels_copied": 0,
            "user_data_untouched": True,
            "core_hydration_zip_refresh": hydration_refresh,
        }


# ---------------------------------------------------------------------------
# WP-E: Gemini Tasks-Only Derived Core Hydration ZIP (stdlib-only, 0 PC impact)
# ---------------------------------------------------------------------------

_CORE_HYDRATION_META_NAME = "_CORE_HYDRATION_META.json"
_CORE_HYDRATION_MAX_FILE_BYTES = 20 * 1024 * 1024
_CORE_HYDRATION_MAX_TOTAL_BYTES = 64 * 1024 * 1024
def _cache_path_allowed(name):
    parts = name.split("/")
    return (name.casefold() not in {_CORE_HYDRATION_META_NAME.casefold(), "workspace.json",
                                    "shared/system_patches/system_versions.json"}
            and not any(x in {"", ".", ".."} or x.rstrip(" .") != x for x in parts)
            and not any(ch in name for ch in ("\\", ":", "\x00"))
            and parts[0].casefold() not in {"user_config", "_gemini_tasks", "_drive_superseded", ".git", "releases"}
            and (parts[0].casefold() != "novels" or parts[1:2] == ["_template"]))


def collect_core_hydration_files(workspace: Path) -> tuple[dict[str, Any], str, dict[str, bytes], int, int]:
    """Use the installed distribution manifest only. Workspace state is supplied separately."""
    ws_real = resolve_real(workspace)
    sv_rel = "shared/system_patches/SYSTEM_VERSIONS.json"
    sv_path = assert_no_junction_escape(ws_real / sv_rel, ws_real)
    if not sv_path.is_file():
        raise NWUError(EXIT_IO, "SYSTEM_VERSIONS_MISSING", f"Missing {sv_rel} in workspace {ws_real}")
    sv_bytes = read_bytes_strict(sv_path)
    sv_sha = sha256_bytes(sv_bytes)
    sv_doc = strict_json_loads(sv_bytes.decode("utf-8", errors="strict"))
    tracked_meta = sv_doc.get("tracked_files")
    if not isinstance(tracked_meta, dict) or not tracked_meta:
        raise NWUError(EXIT_USAGE, "INVALID_SYSTEM_VERSIONS", "SYSTEM_VERSIONS.json missing tracked_files")

    collected: dict[str, bytes] = {}
    for rel, meta in sorted(tracked_meta.items()):
        if not _is_tracked_core_target(rel) or not _cache_path_allowed(rel) or not isinstance(meta, dict):
            raise NWUError(EXIT_USAGE, "INVALID_SYSTEM_VERSIONS", f"Invalid tracked_files entry: {rel!r}")
        fp = assert_no_junction_escape(ws_real / rel, ws_real)
        if not fp.is_file() or fp.is_symlink():
            raise NWUError(EXIT_CONFLICT, "SYSTEM_MANIFEST_DRIFT", f"Tracked file missing on disk: {rel}")
        raw = read_bytes_strict(fp)
        if sha256_bytes(raw) != meta.get("sha256") or len(raw) != meta.get("bytes"):
            raise NWUError(EXIT_CONFLICT, "SYSTEM_MANIFEST_DRIFT", f"Tracked file SHA drift for {rel}")
        collected[rel] = raw
    tracked_count = len(collected)

    collected[sv_rel] = sv_bytes
    extra_count = 1
    return sv_doc, sv_sha, dict(sorted(collected.items())), tracked_count, extra_count


def build_core_hydration_zip(workspace: Path, out_zip: Path | None = None) -> dict[str, Any]:
    """Build deterministic _gemini_tasks/CORE_HYDRATION.zip with full static operational set & CRC readback."""
    ws_real = resolve_real(workspace)
    sv_doc, sv_sha, files_map, tracked_count, extra_count = collect_core_hydration_files(ws_real)
    target_zip = out_zip if out_zip is not None else (ws_real / "_gemini_tasks" / "CORE_HYDRATION.zip")
    if not target_zip.is_absolute():
        target_zip = ws_real / target_zip
    target_zip = assert_no_junction_escape(target_zip, ws_real)
    if target_zip.suffix.lower() != ".zip" or target_zip in {ws_real / name for name in files_map}:
        raise NWUError(EXIT_CONFLICT, "CORE_ZIP_UNSAFE_PATH", "Choose a separate .zip output.")
    target_zip.parent.mkdir(parents=True, exist_ok=True)

    meta_files = {
        rel: {"sha256": sha256_bytes(raw), "bytes": len(raw)}
        for rel, raw in files_map.items()
    }
    meta_doc = {
        "schema_version": 1,
        "workspace_kind": "NWU",
        "rules_version": sv_doc.get("rules_version"),
        "system_versions_sha256": sv_sha,
        "tracked_count": tracked_count,
        "extra_count": extra_count,
        "total_files": len(files_map),
        "raw_total_bytes": sum(len(v) for v in files_map.values()),
        "files": meta_files,
    }
    meta_bytes = dump_json_bytes(meta_doc)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        mi = zipfile.ZipInfo(_CORE_HYDRATION_META_NAME, date_time=(2026, 1, 1, 0, 0, 0))
        mi.create_system = 0
        mi.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(mi, meta_bytes)
        for rel, raw in files_map.items():
            zi = zipfile.ZipInfo(rel, date_time=(2026, 1, 1, 0, 0, 0))
            zi.create_system = 0
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, raw)
    zip_bytes = buf.getvalue()
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as check:
        if check.testzip() is not None:
            raise NWUError(EXIT_IO, "CORE_ZIP_CRC_FAILED", "Invalid cache. Previous copy preserved.")
    if target_zip == ws_real / "_gemini_tasks" / "CORE_HYDRATION.zip":
        zip_sha = atomic_write_bytes(target_zip, zip_bytes, verify_readback=True)
    else:
        try:
            with target_zip.open("xb") as stream:
                stream.write(zip_bytes)
        except FileExistsError as exc:
            raise NWUError(EXIT_CONFLICT, "OUTPUT_ALREADY_EXISTS", f"Choose a new cache filename. Preserved {target_zip}.") from exc
        zip_sha = sha256_file(target_zip)
        if zip_sha != sha256_bytes(zip_bytes):
            raise NWUError(EXIT_IO, "READBACK_SHA_MISMATCH", f"Readback SHA mismatch for {target_zip}")
    with zipfile.ZipFile(target_zip, mode="r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise NWUError(EXIT_IO, "CORE_ZIP_CRC_FAILED", f"CRC failure in built Core hydration ZIP: {bad}")
    return {
        "status": "OK",
        "action": "build",
        "zip_path": str(target_zip),
        "zip_sha256": zip_sha,
        "zip_bytes": len(zip_bytes),
        "raw_total_bytes": meta_doc["raw_total_bytes"],
        "system_versions_sha256": sv_sha,
        "rules_version": sv_doc.get("rules_version"),
        "tracked_count": tracked_count,
        "extra_count": extra_count,
        "total_files": len(files_map),
    }


def extract_core_hydration_zip(zip_path: Path, target_dir: Path, *, live_system_versions_path: Path) -> dict[str, Any]:
    """Point-1 Anti-Mixed-Generation safe extraction into clean sandbox verified against live SYSTEM_VERSIONS.json."""
    if not zip_path.is_file() or zip_path.is_symlink():
        raise NWUError(EXIT_IO, "CORE_ZIP_MISSING", f"Core hydration ZIP not found: {zip_path}")
    if not live_system_versions_path.is_file() or live_system_versions_path.is_symlink():
        raise NWUError(EXIT_IO, "LIVE_SYSTEM_VERSIONS_MISSING", f"Live SYSTEM_VERSIONS.json not found: {live_system_versions_path}")

    live_sv_bytes = read_bytes_strict(live_system_versions_path)
    live_sv_sha = sha256_bytes(live_sv_bytes)
    live_sv_doc = strict_json_loads(live_sv_bytes.decode("utf-8", errors="strict"))
    live_tracked = live_sv_doc.get("tracked_files")
    if not isinstance(live_tracked, dict) or not live_tracked:
        raise NWUError(EXIT_USAGE, "INVALID_SYSTEM_VERSIONS", "Live SYSTEM_VERSIONS.json missing tracked_files")

    import unicodedata
    import zlib
    members: dict[str, bytes] = {}
    total_uncompressed = 0
    try:
        with zipfile.ZipFile(zip_path, mode="r") as zf:
            seen_names: set[str] = set()
            seen_norm_names: set[str] = set()
            infos = zf.infolist()
            for info in infos:
                name = info.filename
                if info.is_dir() or name != info.orig_filename or info.flag_bits & 1:
                    raise NWUError(EXIT_CONFLICT, "CORE_ZIP_UNSAFE_PATH", f"Unsupported member: {name}")
                norm_key = unicodedata.normalize("NFC", name).casefold()
                if name in seen_names or norm_key in seen_norm_names:
                    raise NWUError(EXIT_CONFLICT, "CORE_ZIP_DUPLICATE_MEMBER", f"Duplicate or case-colliding ZIP member: {name}")
                seen_names.add(name)
                seen_norm_names.add(norm_key)
                unix_mode = (info.external_attr >> 16) & 0o170000
                if unix_mode not in (0, stat.S_IFREG) or info.external_attr & 0x400:
                    raise NWUError(EXIT_CONFLICT, "CORE_ZIP_SYMLINK_FORBIDDEN", f"Symlink member forbidden in Core ZIP: {name}")
                if name != _CORE_HYDRATION_META_NAME:
                    if not _stdlib_is_safe_rel(name):
                        raise NWUError(EXIT_CONFLICT, "CORE_ZIP_UNSAFE_PATH", f"Unsafe path in Core ZIP: {name}")
                    parts = PurePosixPath(name).parts
                    top_cf = parts[0].casefold()
                    if top_cf in {"user_config", "_gemini_tasks", "_drive_superseded", ".git"}:
                        raise NWUError(EXIT_CONFLICT, "CORE_ZIP_FORBIDDEN_MEMBER", f"Forbidden member in Core ZIP: {name}")
                    if top_cf == "novels" and (len(parts) < 2 or parts[1].casefold() != "_template"):
                        raise NWUError(EXIT_CONFLICT, "CORE_ZIP_FORBIDDEN_MEMBER", f"Active novel path forbidden in Core ZIP: {name}")
                if info.file_size > _CORE_HYDRATION_MAX_FILE_BYTES:
                    raise NWUError(EXIT_CONFLICT, "CORE_ZIP_DECOMPRESSION_LIMIT", f"ZIP member exceeds per-file limit: {name}")
                total_uncompressed += info.file_size
                if total_uncompressed > _CORE_HYDRATION_MAX_TOTAL_BYTES:
                    raise NWUError(EXIT_CONFLICT, "CORE_ZIP_DECOMPRESSION_LIMIT", "Core ZIP exceeds total uncompressed budget")
            sv_rel = "shared/system_patches/SYSTEM_VERSIONS.json"
            if sv_rel in seen_names and zf.read(sv_rel) != live_sv_bytes:
                raise NWUError(EXIT_CONFLICT, "MIXED_GENERATION_CACHE_STALE", "Use a clean copy of the selected distribution.")
            if seen_names != set(live_tracked) | {sv_rel, _CORE_HYDRATION_META_NAME} or any(
                    not _cache_path_allowed(path) for path in live_tracked):
                raise NWUError(EXIT_CONFLICT, "CORE_ZIP_INCOMPLETE_OR_DRIFT", "Cache members differ from the selected distribution.")
            for info in infos:
                name = info.filename
                data = zf.read(info)
                if len(data) > _CORE_HYDRATION_MAX_FILE_BYTES:
                    raise NWUError(EXIT_CONFLICT, "CORE_ZIP_DECOMPRESSION_LIMIT", f"Actual member size exceeds limit: {name}")
                members[name] = data
    except (zipfile.BadZipFile, EOFError, RuntimeError, ValueError, zlib.error) as exc:
        raise NWUError(EXIT_CONFLICT, "CORE_ZIP_CORRUPT", f"Corrupt Core hydration ZIP: {exc}") from exc

    if _CORE_HYDRATION_META_NAME not in members:
        raise NWUError(EXIT_CONFLICT, "CORE_ZIP_MISSING_META", "Core hydration ZIP missing _CORE_HYDRATION_META.json")
    try:
        meta_doc = strict_json_loads(members.pop(_CORE_HYDRATION_META_NAME).decode("utf-8", errors="strict"))
        if not isinstance(meta_doc, dict):
            raise ValueError("Invalid metadata object")
    except (ValueError, NWUError) as exc:
        raise NWUError(EXIT_CONFLICT, "CORE_ZIP_CORRUPT", "Invalid cache metadata. Get a fresh copy.") from exc
    if meta_doc.get("system_versions_sha256") != live_sv_sha:
        raise NWUError(
            EXIT_CONFLICT,
            "MIXED_GENERATION_CACHE_STALE",
            f"Core hydration ZIP system_versions_sha256 ({meta_doc.get('system_versions_sha256')}) != live SYSTEM_VERSIONS.json ({live_sv_sha}); re-hydrate directly from Drive and refresh cache.",
            {"cache_sv_sha256": meta_doc.get("system_versions_sha256"), "live_sv_sha256": live_sv_sha},
        )

    missing_tracked: list[str] = []
    drifted_tracked: list[str] = []
    for rel, tmeta in sorted(live_tracked.items()):
        if rel not in members:
            missing_tracked.append(rel)
            continue
        raw = members[rel]
        if sha256_bytes(raw) != tmeta.get("sha256") or len(raw) != tmeta.get("bytes"):
            drifted_tracked.append(rel)
    if missing_tracked or drifted_tracked:
        raise NWUError(
            EXIT_CONFLICT,
            "CORE_ZIP_INCOMPLETE_OR_DRIFT",
            f"Core hydration ZIP failed live manifest verification: missing={len(missing_tracked)}, drifted={len(drifted_tracked)}",
            {"missing_tracked": missing_tracked[:20], "drifted_tracked": drifted_tracked[:20]},
        )

    if any(x.is_symlink() or getattr(x, "is_junction", lambda: False)() for x in (target_dir, *target_dir.parents)):
        raise NWUError(EXIT_CONFLICT, "CORE_ZIP_UNSAFE_PATH", "Choose a local directory without links.")
    if target_dir.exists() and (not target_dir.is_dir() or any(target_dir.iterdir())):
        raise NWUError(EXIT_CONFLICT, "CORE_ZIP_TARGET_NOT_EMPTY", "Extract into a fresh directory. Existing files are untouched.")
    target_dir.mkdir(parents=True, exist_ok=True)
    target_real = resolve_real(target_dir)
    # Publish the exact verified manifest last. A partial copy is not usable.
    for rel in [*sorted(live_tracked), sv_rel]:
        dest = assert_no_junction_escape(target_real / rel, target_real)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as stream:
            stream.write(members[rel])
        if read_bytes_strict(dest) != members[rel]:
            raise NWUError(EXIT_CONFLICT, "CORE_ZIP_CORRUPT", f"Readback mismatch at {rel}")

    return {
        "status": "OK",
        "action": "extract",
        "target_dir": str(target_real),
        "live_system_versions_sha256": live_sv_sha,
        "rules_version": live_sv_doc.get("rules_version"),
        "tracked_verified": len(live_tracked),
        "extracted_files": len(members),
        "extra_files": len(members) - len(live_tracked),
    }


def check_live_manifest_parity(workspace: Path, *, live_system_versions_path: Path) -> dict[str, Any]:
    """Point-2 Anti-Mixed-Generation check before Core-dependent writes or cache refreshes."""
    ws_real = resolve_real(workspace)
    sandbox_sv = assert_no_junction_escape(ws_real / "shared/system_patches/SYSTEM_VERSIONS.json", ws_real)
    if not sandbox_sv.is_file():
        raise NWUError(EXIT_IO, "SANDBOX_SYSTEM_VERSIONS_MISSING", f"Sandbox SYSTEM_VERSIONS.json missing: {sandbox_sv}")
    if not live_system_versions_path.is_file():
        raise NWUError(EXIT_IO, "LIVE_SYSTEM_VERSIONS_MISSING", f"Live SYSTEM_VERSIONS.json missing: {live_system_versions_path}")
    sandbox_sha = sha256_file(sandbox_sv)
    live_sha = sha256_file(live_system_versions_path)
    if sandbox_sha != live_sha:
        raise NWUError(
            EXIT_CONFLICT,
            "MIXED_GENERATION_DRIFT",
            f"Sandbox SYSTEM_VERSIONS.json ({sandbox_sha}) drifted from live Drive SYSTEM_VERSIONS.json ({live_sha}); halt write and re-hydrate.",
            {"sandbox_sv_sha256": sandbox_sha, "live_sv_sha256": live_sha},
        )
    # A matching manifest alone cannot vouch for a changed file.
    collect_core_hydration_files(ws_real)
    return {
        "status": "MATCH",
        "action": "check-live-manifest",
        "system_versions_sha256": sandbox_sha,
    }


def maybe_refresh_core_hydration_zip(workspace: Path) -> dict[str, Any]:
    """Non-fatal post-Core-change refresh ONLY when _gemini_tasks/ exists (zero PC-only impact)."""
    ws_real = resolve_real(workspace)
    gt_dir = ws_real / "_gemini_tasks"
    if not gt_dir.is_dir() or gt_dir.is_symlink():
        return {"refreshed": False, "reason": "pc_only_no_gemini_tasks_dir"}
    try:
        res = build_core_hydration_zip(ws_real)
        return {
            "refreshed": True,
            "zip_sha256": res["zip_sha256"],
            "total_files": res["total_files"],
            "rules_version": res["rules_version"],
        }
    except Exception as exc:
        return {"refreshed": False, "warning": f"Core hydration cache refresh failed (Core commit preserved): {exc}"}


def cmd_core_hydration_zip(workspace: Path | None, args: Any) -> dict[str, Any]:
    action = str(args.action)
    if action == "build":
        assert workspace is not None
        out_p = Path(args.zip) if getattr(args, "zip", None) else None
        return build_core_hydration_zip(workspace, out_zip=out_p)
    if action == "extract":
        if not getattr(args, "zip", None) or not getattr(args, "target_dir", None) or not getattr(args, "live_system_versions", None):
            raise NWUError(EXIT_USAGE, "MISSING_EXTRACT_ARGS", "extract requires --zip, --target-dir, and --live-system-versions")
        return extract_core_hydration_zip(
            Path(args.zip).absolute(),
            Path(args.target_dir).absolute(),
            live_system_versions_path=Path(args.live_system_versions).absolute(),
        )
    if action == "check-live-manifest":
        assert workspace is not None
        if not getattr(args, "live_system_versions", None):
            raise NWUError(EXIT_USAGE, "MISSING_LIVE_SV", "check-live-manifest requires --live-system-versions")
        return check_live_manifest_parity(workspace, live_system_versions_path=Path(args.live_system_versions).absolute())
    raise NWUError(EXIT_USAGE, "INVALID_ACTION", f"Unsupported core-hydration-zip action: {action}")

def build_parser() -> NWUArgumentParser:
    parser = NWUArgumentParser(prog="integrity.py", description="NWU Integrity, Gates & upgrade System Patch CLI")
    add_global_flags(parser, suppress_defaults=False)
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_sha = sub.add_parser("sha256", help="Compute and optionally verify file SHA-256")
    add_global_flags(p_sha, suppress_defaults=True)
    p_sha.add_argument("--file", required=True, help="Target file path")
    p_sha.add_argument("--expect", default=None, help="Expected 64-char hex SHA-256")

    p_w2d = sub.add_parser("verify-w2-delivery", help="Verify local Direct inputs against W1 source, edition, Master, CAST and CANON")
    add_global_flags(p_w2d, suppress_defaults=True)
    p_w2d.add_argument("--novel", required=True, help="Novel ID")
    p_w2d.add_argument("--batch", required=True, help="Batch ID")

    p_raw0 = sub.add_parser("intake-raw0", help="Bind verified Direct output or an explicitly supplied translation")
    add_global_flags(p_raw0, suppress_defaults=True)
    p_raw0.add_argument("--novel", required=True)
    p_raw0.add_argument("--batch", required=True)
    p_raw0.add_argument("--raw0")
    p_raw0.add_argument("--origin", default="w3_direct", choices=["w3_direct", "manual"])

    for name in ("validate-w3-chunk","merge-w3-direct"):
        sp = sub.add_parser(name)
        add_global_flags(sp,suppress_defaults=True)
        sp.add_argument("--novel",required=True)
        sp.add_argument("--batch",required=True)
        if name=="validate-w3-chunk":
            sp.add_argument("--chunk-id",required=True)
            source = sp.add_mutually_exclusive_group()
            source.add_argument("--output",help="Assigned translation path")
            source.add_argument("--candidate-file",help="Read-only draft in this batch staging directory, or - for UTF-8 stdin")
            sp.add_argument("--newterms")

    p_rec = sub.add_parser("upgrade-recover", help="Recover or roll back an interrupted upgrade swap journal")
    add_global_flags(p_rec, suppress_defaults=True)
    p_rec.add_argument("--patch-id", required=True, help="Interrupted patch_id")

    p_upg = sub.add_parser("upgrade-zip", help="In-place zero-novel-copy Core upgrade from an official Release ZIP")
    add_global_flags(p_upg, suppress_defaults=True)
    origin = p_upg.add_mutually_exclusive_group(required=True)
    origin.add_argument("--zip",help="Verified local release ZIP")
    origin.add_argument("--latest",action="store_true",help="Use the latest official stable release")
    origin.add_argument("--check-reminder",action="store_true",help="Check only when the reminder is due")
    p_upg.add_argument("--base-dir", help="Matching clean previous distribution for files outside the old manifest")
    p_upg.add_argument("--allow-retire", action="store_true", help="Allow removal of unchanged obsolete managed files after preview")
    p_upg.add_argument("--check-only", action="store_true", help="Read-only dry-run verifying ZIP manifest and diffing Core files (0 writes)")

    p_chz = sub.add_parser("core-hydration-zip", help="Build, safely extract, or check live manifest for Gemini Tasks _gemini_tasks/CORE_HYDRATION.zip")
    add_global_flags(p_chz, suppress_defaults=True)
    p_chz.add_argument("--action", required=True, choices=["build", "extract", "check-live-manifest"])
    p_chz.add_argument("--zip", default=None, help="Path to CORE_HYDRATION.zip (defaults to _gemini_tasks/CORE_HYDRATION.zip for build)")
    p_chz.add_argument("--target-dir", default=None, help="Target clean sandbox directory for --action extract")
    p_chz.add_argument("--live-system-versions", default=None, help="Path to live Drive SYSTEM_VERSIONS.json for 2-point anti-mixed-generation check")

    return parser


def _dispatch(raw_argv: list[str]) -> tuple[dict[str, Any], bool]:
    parser = build_parser()
    args = parser.parse_args(raw_argv)
    as_json = bool(args.json)
    if args.subcommand == "core-hydration-zip" and args.action == "extract":
        return cmd_core_hydration_zip(None, args), as_json
    workspace = resolve_workspace_root(args.workspace)

    handlers = {
        "sha256": cmd_sha256,
        "verify-w2-delivery": cmd_verify_w2_delivery,
        "intake-raw0": cmd_intake_raw0,
        "validate-w3-chunk": validate_chunk,
        "merge-w3-direct": cmd_merge_w3_direct,
        "upgrade-recover": cmd_upgrade_recover,
        "upgrade-zip": _upgrade_entry,
        "core-hydration-zip": cmd_core_hydration_zip,
    }
    return handlers[args.subcommand](workspace, args), as_json


def main(argv: list[str] | None = None) -> int:
    return run_cli_main(_dispatch, argv)


if __name__ == "__main__":
    sys.exit(main())
