"""NWU Integrity Helper CLI (workflow/helpers/integrity.py).

100% Python 3 standard library + workflow.helpers._common + workflow.tests.validate_schemas.
Windows UTF-8 explicit I/O, novel-agnostic.

Subcommands:
- sha256          : Compute/verify file SHA-256 under helper lease
- verify-w2-delivery : Gate W2 unwrapped 3-file folder verification, lineage/ceo_lock/watchlist checks & optional ZIP
- verify-w2-zip   : Gate W2->ZIP verification, lineage/ceo_lock/watchlist checks & transactional pin
- intake-raw0     : Gate W4 RAW0 intake, language/parity checks & transactional bind
- validate-w3-chunk : Gate W3_DIRECT calibrated zh->vi chunk verification & pin
- merge-w3-direct : Gate W3_DIRECT TOCTOU re-hash, subchunk merge, newterms merge & feedback queue
- bridge-guard    : Standalone Bridge Guard check
- check-a51       : Gate A51 W4 close verifier
- system-stage    : Stage multi-file Tier-3 Core patch proposal under shared/system_patches/pending/
- system-apply    : Promoter-role Tier-3 staged test, TOCTOU, quiescent boundary & atomic swap
- system-recover  : Promoter-role Tier-3 swap journal crash recovery
"""

from __future__ import annotations

import ast
import contextlib
import errno
import hashlib
import io
import json
import math
import os
import re
import shutil
import stat
import subprocess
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
    """Structured stdlib-only error raised during emergency Tier-3 crash recovery."""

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
    "pyproject.toml",
    "nwu.py",
    "CLAUDE.md",
    "docs/GEMINI_TASK_USER_SKILL.md",
    "docs/QUICK_START_VI.pdf",
    "docs/QUICK_START_EN.pdf",
    "shared/system_patches/CHANGELOG.md",
)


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
    if norm in _UPGRADE_EXTRA_CORE_DOCS or norm.startswith("docs/"):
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
                    or fp.name.lower() in {".gitkeep", ".ds_store", "desktop.ini", "thumbs.db"}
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
    """Stdlib mirror of _common.get_os_lock_dir for emergency Tier-3 recovery."""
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
    """Stdlib-only Tier-3 crash recovery fallback usable even if _common/validate_schemas imports fail mid-swap."""
    ws_arg = str(_SCRIPT_ROOT)
    req_patch_id: str | None = None
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok == "system-recover":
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
        raise _EmergencyRecoverError(2, "MISSING_PATCH_ID", "system-recover requires --patch-id")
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
            return {"status": "NOOP", "action": "none", "emergency_stdlib": True, "message": "No pending Tier-3 swap journal"}
        try:
            journal = _stdlib_strict_json_loads(jpath.read_bytes().decode("utf-8", errors="strict"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise _EmergencyRecoverError(6, "CORRUPT_SWAP_JOURNAL", f"Cannot parse swap journal {jpath}: {exc}") from exc
        if not isinstance(journal, dict) or not isinstance(journal.get("changes"), list):
            raise _EmergencyRecoverError(6, "CORRUPT_SWAP_JOURNAL", f"Invalid swap journal structure in {jpath}")
        pid = journal.get("patch_id")
        if pid != req_patch_id:
            raise _EmergencyRecoverError(5, "TIER3_RECOVERY_PATCH_MISMATCH", f"expected {req_patch_id!r}, journal has {pid!r}")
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
        applied_path = _stdlib_assert_no_junction(sp_dir / "applied" / f"{pid}.json", sp_dir)
        post_sha_valid = isinstance(post_manifest_sha, str) and bool(_STDLIB_HEX64_RE.match(post_manifest_sha))
        if is_upgrade_zip:
            sv_live_path = _stdlib_assert_no_junction(sp_dir / "SYSTEM_VERSIONS.json", sp_dir)
            sv_res_sha = journal.get("sv_result_sha256")
            sv_matches_post = (
                isinstance(sv_res_sha, str)
                and sv_live_path.is_file()
                and hashlib.sha256(sv_live_path.read_bytes()).hexdigest() == sv_res_sha
            )
            extras_match_post = True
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
                    raise _EmergencyRecoverError(6, "TIER3_JOURNAL_UNLINK_FAILED", f"Failed removing Tier-3 swap journal {jpath}: {exc}") from exc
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
            if applied_path.is_file() and post_sha_valid and live_manifest_sha == post_manifest_sha:
                try:
                    jpath.unlink()
                    _stdlib_fsync_dir(jpath.parent)
                except OSError as exc:
                    raise _EmergencyRecoverError(6, "TIER3_JOURNAL_UNLINK_FAILED", f"Failed removing Tier-3 swap journal {jpath}: {exc}") from exc
                return {
                    "status": "RECOVERED_FINALIZED",
                    "action": "finalized",
                    "patch_id": pid,
                    "manifest_sha256": live_manifest_sha,
                    "emergency_stdlib": True,
                    "boot_error": boot_error,
                }
            if applied_path.is_file() or (post_sha_valid and live_manifest_sha == post_manifest_sha):
                raise _EmergencyRecoverError(
                    6,
                    "TIER3_EMERGENCY_FINALIZE_REQUIRED",
                    f"Patch {pid} already applied/finalized on Core or applied receipt exists; run normal integrity.py system-recover instead of emergency rollback.",
                )
        validated: list[tuple[Path, bytes | None]] = []
        for ch in reversed(journal.get("changes", [])):
            raw_rel = ch.get("target_relpath", "")
            if not _stdlib_is_safe_rel(raw_rel):
                raise _EmergencyRecoverError(5, "CORE_ALLOWLIST_VIOLATION", str(raw_rel))
            rel = raw_rel.replace("\\", "/")
            if is_upgrade_zip:
                if not _stdlib_is_upgrade_target(rel):
                    raise _EmergencyRecoverError(5, "CORE_ALLOWLIST_VIOLATION", rel)
            elif rel not in {"AGENTS.md", "CLAUDE.md", "nwu.py"} and not rel.startswith(
                (".agents/", "capabilities/", "presets/", "workflow/", "novels/_template/")
            ):
                raise _EmergencyRecoverError(5, "CORE_ALLOWLIST_VIOLATION", rel)
            tgt = _stdlib_assert_no_junction(ws_real / rel, ws_real)
            live_sha = hashlib.sha256(tgt.read_bytes()).hexdigest() if tgt.is_file() else None
            if ch.get("existed_before"):
                if ch.get("removed"):
                    if tgt.is_file() and live_sha != ch.get("base_sha256"):
                        raise _EmergencyRecoverError(5, "TIER3_RECOVERY_UNEXPECTED_LIVE_SHA", rel)
                else:
                    if not tgt.is_file() or live_sha not in {ch.get("base_sha256"), ch.get("result_sha256")}:
                        raise _EmergencyRecoverError(5, "TIER3_RECOVERY_UNEXPECTED_LIVE_SHA", rel)
                brel = ch.get("backup_relpath")
                if not _stdlib_is_safe_rel(brel):
                    raise _EmergencyRecoverError(6, "MISSING_BACKUP_FILE", f"Invalid backup_relpath: {brel!r}")
                bpath = _stdlib_assert_no_junction(backups_dir / str(brel), backups_dir)
                bbytes = bpath.read_bytes()
                if hashlib.sha256(bbytes).hexdigest() != ch.get("base_sha256"):
                    raise _EmergencyRecoverError(5, "TIER3_BACKUP_SHA_MISMATCH", rel)
                validated.append((tgt, bbytes))
            else:
                if tgt.is_file() and live_sha != ch.get("result_sha256"):
                    raise _EmergencyRecoverError(5, "TIER3_RECOVERY_UNEXPECTED_LIVE_SHA", rel)
                validated.append((tgt, None))
        if is_upgrade_zip:
            sv_live_path = _stdlib_assert_no_junction(sp_dir / "SYSTEM_VERSIONS.json", sp_dir)
            sv_live_sha = hashlib.sha256(sv_live_path.read_bytes()).hexdigest() if sv_live_path.is_file() else None
            if journal.get("sv_existed_before"):
                sv_base = journal.get("sv_base_sha256")
                sv_res = journal.get("sv_result_sha256")
                if not sv_live_path.is_file() or sv_live_sha not in {sv_base, sv_res}:
                    raise _EmergencyRecoverError(5, "TIER3_RECOVERY_UNEXPECTED_LIVE_SHA", "shared/system_patches/SYSTEM_VERSIONS.json")
                sv_brel = journal.get("sv_backup_relpath")
                if not _stdlib_is_safe_rel(sv_brel):
                    raise _EmergencyRecoverError(6, "MISSING_BACKUP_FILE", f"Invalid sv_backup_relpath: {sv_brel!r}")
                sv_bpath = _stdlib_assert_no_junction(backups_dir / str(sv_brel), backups_dir)
                sv_bbytes = sv_bpath.read_bytes()
                if hashlib.sha256(sv_bbytes).hexdigest() != sv_base:
                    raise _EmergencyRecoverError(5, "TIER3_BACKUP_SHA_MISMATCH", "shared/system_patches/SYSTEM_VERSIONS.json")
                validated.append((sv_live_path, sv_bbytes))
            else:
                if sv_live_path.is_file() and sv_live_sha != journal.get("sv_result_sha256"):
                    raise _EmergencyRecoverError(5, "TIER3_RECOVERY_UNEXPECTED_LIVE_SHA", "shared/system_patches/SYSTEM_VERSIONS.json")
                validated.append((sv_live_path, None))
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
                            raise _EmergencyRecoverError(6, "TIER3_SHORT_WRITE", f"Short/zero os.write restoring {tgt}")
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
                    raise _EmergencyRecoverError(6, "TIER3_TEMP_SHA_MISMATCH", f"Temp SHA mismatch before replace: {tmp}")
                try:
                    _stdlib_atomic_replace(os.fspath(tmp), os.fspath(tgt))
                except OSError as exc:
                    with contextlib.suppress(OSError):
                        if tmp.exists():
                            tmp.unlink()
                    raise _EmergencyRecoverError(6, "ATOMIC_WRITE_ERROR", f"Failed atomic replace restoring {tgt}: {exc}") from exc
                _stdlib_fsync_dir(tgt.parent)
                if hashlib.sha256(tgt.read_bytes()).hexdigest() != expected_sha:
                    raise _EmergencyRecoverError(6, "TIER3_RESTORE_READBACK_MISMATCH", str(tgt))
            elif tgt.is_file():
                tgt.unlink()
                _stdlib_fsync_dir(tgt.parent)
        restored_manifest_sha = _stdlib_compute_core_manifest_sha(_stdlib_collect_tracked_core_files(ws_real))
        if restored_manifest_sha != pre_manifest_sha:
            raise _EmergencyRecoverError(
                6,
                "TIER3_RECOVERY_MANIFEST_MISMATCH",
                f"Rolled-back Core manifest {restored_manifest_sha} != expected pre_patch_manifest_sha256 {pre_manifest_sha}",
            )
        try:
            jpath.unlink()
            _stdlib_fsync_dir(jpath.parent)
        except OSError as exc:
            raise _EmergencyRecoverError(6, "TIER3_JOURNAL_UNLINK_FAILED", f"Failed removing Tier-3 swap journal {jpath}: {exc}") from exc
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
    from workflow.helpers._common import (  # noqa: E402
        CJK_RE,
        CORE_TRACKED_ROOTS,
        EXIT_CONFLICT,
        EXIT_GATE_BLOCKED,
        EXIT_IO,
        EXIT_LOCK_BUSY,
        EXIT_OK,
        EXIT_USAGE,
        HEX64_RE,
        VI_DIACRITIC_RE,
        W3_RATIO_HARD_HIGH,
        W3_RATIO_HARD_LOW,
        W3_RATIO_MIN_CJK,
        W3_RATIO_WARN_HIGH,
        W3_RATIO_WARN_LOW,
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
        build_clean_subprocess_env,
        build_provisional_newterms_prefix_digests,
        check_a51_gate,
        check_input_path,
        check_output_path,
        check_w3_continuity_stale,
        compute_provisional_newterms_digest,
        collect_tracked_core_files,
        compute_core_manifest_sha,
        compute_w3_chunks_fingerprint,
        count_cjk_chars,
        count_nonws_chars,
        dump_json_bytes,
        execute_write_ahead_transaction,
        extract_valid_chunk_translator_sessions,
        get_batch_dir,
        get_novel_dir,
        helper_system_lease,
        is_strict_int,
        is_within,
        load_active_batches,
        load_batch_state,
        load_novel_profile,
        novel_commit_lock,
        parse_chapter_range,
        parse_chapter_selection,
        parse_chapters_from_bytes,
        paths_equal,
        prepare_idempotent_feedback_queue_bytes,
        read_bytes_strict,
        read_json_file,
        read_negative_keep,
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
        tier3_swap_journal_path,
        today_iso,
        utc_now_iso,
        validate_identifier,
        verify_bridge_guard,
    )
    from workflow.tests import validate_schemas as vs  # noqa: E402
except Exception as _boot_exc:  # pragma: no cover - emergency Tier-3 recovery path when core imports fail mid-swap
    if "system-recover" in sys.argv[1:]:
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

W2_EXPECTED_MEMBERS = frozenset({"SOURCE_CLEAN.txt", "BATCH_GLOSSARY.json", "STYLE.yaml"})
WATCHLIST_REQUIRED_KEYS = frozenset({"term_cn", "branch", "expected_target", "ordinary_senses_note"})
LATIN_LETTER_RE = re.compile(r"[A-Za-z]")
CORE_TEXT_SUFFIXES = frozenset({".md", ".json", ".jsonl", ".csv", ".yaml", ".yml", ".txt", ".py"})

# Built without embedding literal prohibited tokens in source text
_PROHIBITED_CORE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:" + r"[/\\](?!\])"), "DRIVE_LETTER_PATH"),
    (re.compile(r"\b" + "K" + r"\s*=\s*" + "5" + r"\b"), "LEGACY_K_PARAM"),
    (re.compile("/".join(("6", "10", "12", "28"))), "LEGACY_BUCKET_RATIO"),
    (re.compile("W3_" + "TRANSLATION"), "LEGACY_W3_TOKEN"),
    (re.compile("JOB3" + r"\s+" + "TRANSLATE"), "LEGACY_JOB3_TOKEN"),
    (re.compile(r"\[\[" + "FILL:"), "UNFILLED_PLACEHOLDER"),
    (re.compile(r"\b" + "TO" + "DO" + r"\b"), "STUB_MARKER_A"),
    (re.compile(r"\b" + "TB" + "D" + r"\b"), "STUB_MARKER_B"),
)
_USER_NOVEL_PATH_RE = re.compile(r"\bnovels/(?!_template(?:/|\b))[A-Za-z0-9][A-Za-z0-9._-]*/")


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
        if norm.startswith(root + "/"):
            return True
    return False


def _validate_watchlist_entries(watchlist: Any, source_label: str) -> list[str]:
    errors: list[str] = []
    if not isinstance(watchlist, list):
        return [f"W2_WATCHLIST_NOT_LIST:{source_label}"]
    for idx, item in enumerate(watchlist):
        if not isinstance(item, dict):
            errors.append(f"W2_WATCHLIST_ITEM_NOT_OBJECT:{source_label}[{idx}]")
            continue
        keys = set(item.keys())
        if keys != WATCHLIST_REQUIRED_KEYS:
            errors.append(f"W2_WATCHLIST_BAD_KEYS:{source_label}[{idx}]:{sorted(keys)}")
            continue
        for fld in ("term_cn", "expected_target", "ordinary_senses_note"):
            val = item.get(fld)
            if not isinstance(val, str) or not val.strip():
                errors.append(f"W2_WATCHLIST_EMPTY_FIELD:{source_label}[{idx}].{fld}")
        if item.get("branch") not in {"B", "C"}:
            errors.append(f"W2_WATCHLIST_INVALID_BRANCH:{source_label}[{idx}]:{item.get('branch')}")
    return errors


def _normalize_branch_label(raw: Any, fallback_status: str = "") -> str | None:
    s = str(raw or "").strip().upper()
    if s in {"B", "BRANCH_B", "BRANCH B"}:
        return "B"
    if s in {"C", "BRANCH_C", "BRANCH C"}:
        return "C"
    if s in {"A", "BRANCH_A", "BRANCH A"}:
        return "A"
    st = fallback_status.strip().lower()
    if st == "branch_b_watchlist":
        return "B"
    if st == "branch_c_watchlist":
        return "C"
    return None


def _is_decision_approved(item: dict[str, Any]) -> bool:
    if item.get("approved") is False:
        return False
    for key in ("status", "decision", "decision_status"):
        val = item.get(key)
        if isinstance(val, str) and val.strip().lower() in {"rejected", "declined", "deprecated", "skipped", "denied"}:
            return False
    return True


def _extract_w2_decisions(doc: dict[str, Any]) -> tuple[list[tuple[str, str]], list[str]]:
    """Extract (approved_bc_terms: [(term_cn, branch)], branch_c_short_forms: [str])."""
    approved_bc: list[tuple[str, str]] = []
    branch_c_shorts: list[str] = []

    def _add_entry(item: Any, forced_branch: str | None = None) -> None:
        if isinstance(item, str):
            term = item.strip()
            if term and forced_branch in {"B", "C"}:
                approved_bc.append((term, forced_branch))
                if forced_branch == "C":
                    branch_c_shorts.append(term)
            return
        if not isinstance(item, dict):
            return
        if not _is_decision_approved(item):
            return
        st_hint = str(item.get("decision_status") or item.get("status") or "")
        branch = forced_branch or _normalize_branch_label(item.get("branch"), st_hint)
        if branch not in {"B", "C"}:
            return
        term_raw = item.get("term_cn") or item.get("source") or item.get("short_form")
        if isinstance(term_raw, str) and term_raw.strip():
            term_clean = term_raw.strip()
            approved_bc.append((term_clean, branch))
            if branch == "C":
                explicit_shorts: list[str] = []
                sf = item.get("short_form")
                if isinstance(sf, str) and sf.strip():
                    explicit_shorts.append(sf.strip())
                sfs = item.get("short_forms")
                if isinstance(sfs, list):
                    for x in sfs:
                        if isinstance(x, str) and x.strip():
                            explicit_shorts.append(x.strip())
                if explicit_shorts:
                    branch_c_shorts.extend(explicit_shorts)
                else:
                    branch_c_shorts.append(term_clean)

    decisions_list = doc.get("decisions")
    if decisions_list is not None:
        if not isinstance(decisions_list, list):
            raise NWUError(EXIT_USAGE, "INVALID_W2_DECISIONS", "w2-decisions 'decisions' must be a list")
        for entry in decisions_list:
            _add_entry(entry)

    branch_b_list = doc.get("branch_b")
    if branch_b_list is not None:
        if not isinstance(branch_b_list, list):
            raise NWUError(EXIT_USAGE, "INVALID_W2_DECISIONS", "w2-decisions 'branch_b' must be a list")
        for entry in branch_b_list:
            _add_entry(entry, forced_branch="B")

    branch_c_list = doc.get("branch_c")
    if branch_c_list is not None:
        if not isinstance(branch_c_list, list):
            raise NWUError(EXIT_USAGE, "INVALID_W2_DECISIONS", "w2-decisions 'branch_c' must be a list")
        for entry in branch_c_list:
            _add_entry(entry, forced_branch="C")

    return approved_bc, branch_c_shorts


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


def _resolve_nk_line_in_slice(nk: dict[str, Any], sl: ChapterSlice | None, ch_lines: list[str]) -> int | None:
    """Resolve 0-based index within ch_lines for a uniquely anchored line/chapter NEGATIVE_KEEP guard."""
    src_exact = str(nk.get("source_exact") or "")
    if not src_exact:
        return None
    anchor_ref = str(nk.get("anchor_ref") or "").strip()
    coord_mode = str(nk.get("coord_mode") or "")

    m_abs = re.fullmatch(r"L(\d+)", anchor_ref) if coord_mode == "absolute_line" else None
    if m_abs is not None and sl is not None:
        rel_idx = int(m_abs.group(1)) - sl.start_line
        if 0 <= rel_idx < len(ch_lines) and src_exact in ch_lines[rel_idx]:
            return rel_idx
        return None

    m_p = re.fullmatch(r"P(\d+):(.*)", anchor_ref)
    if m_p is not None and coord_mode in {"nonempty_index", "anchor_quote"}:
        p_idx = int(m_p.group(1))
        prefix = m_p.group(2).strip()
        nonempty = [(ri, ln) for ri, ln in enumerate(ch_lines) if ln.strip()]
        if 1 <= p_idx <= len(nonempty):
            ri, ln = nonempty[p_idx - 1]
            if src_exact in ln and (not prefix or prefix in ln or ln.strip().startswith(prefix)):
                return ri
        if prefix:
            hits = [ri for ri, ln in nonempty if src_exact in ln and prefix in ln]
            if len(hits) == 1:
                return hits[0]
        return None

    if coord_mode == "anchor_quote" and anchor_ref:
        hits = [ri for ri, ln in enumerate(ch_lines) if src_exact in ln and anchor_ref in ln]
        if len(hits) == 1:
            return hits[0]
    return None


def _compute_candidate_bundle_sha(changes: list[dict[str, Any]]) -> str:
    manifest = [
        {
            "target_relpath": c["target_relpath"],
            "base_sha256": c["base_sha256"],
            "result_sha256": c["result_sha256"],
        }
        for c in sorted(changes, key=lambda x: x["target_relpath"])
    ]
    raw = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return sha256_bytes(raw)


def _check_candidate_purity(
    workspace: Path,
    target_relpath: str,
    cand_bytes: bytes,
) -> None:
    """Enforce zero prohibited tokens, zero novel leakage, valid JSON/UTF-8, and stdlib-only Python AST."""
    norm = target_relpath.replace("\\", "/")
    suffix = Path(norm).suffix.lower()
    if suffix not in CORE_TEXT_SUFFIXES:
        return

    try:
        text = cand_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise NWUError(
            EXIT_IO,
            "CANDIDATE_UTF8_ERROR",
            f"Candidate for {norm} is not valid UTF-8: {exc}",
        ) from exc
    if "\ufffd" in text:
        raise NWUError(EXIT_IO, "CANDIDATE_REPLACEMENT_CHAR", f"Candidate for {norm} contains U+FFFD")

    basename = Path(norm).name
    is_regex_def_file = basename in {"validate_schemas.py", "test_authority_schemas.py"}
    if not is_regex_def_file:
        for pat, code in _PROHIBITED_CORE_PATTERNS:
            if pat.search(text):
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "TIER3_PROHIBITED_CONTENT",
                    f"Candidate for {norm} contains prohibited pattern ({code})",
                    {"target_relpath": norm, "pattern_code": code},
                )

    is_test_file = norm.startswith("workflow/tests/")
    if not is_test_file:
        if _USER_NOVEL_PATH_RE.search(text):
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "TIER3_NOVEL_LEAKAGE_DETECTED",
                f"Candidate for {norm} references a non-template novel path",
                {"target_relpath": norm},
            )
        novels_dir = workspace / "novels"
        if novels_dir.is_dir():
            for child in novels_dir.iterdir():
                if child.is_dir() and child.name != "_template":
                    if re.search(rf"\b{re.escape(child.name)}\b", text):
                        raise NWUError(
                            EXIT_GATE_BLOCKED,
                            "TIER3_NOVEL_LEAKAGE_DETECTED",
                            f"Candidate for {norm} leaks workspace novel id {child.name!r}",
                            {"target_relpath": norm, "novel_id": child.name},
                        )

    if suffix == ".json":
        try:
            strict_json_loads(text)
        except (json.JSONDecodeError, ValueError) as exc:
            raise NWUError(
                EXIT_USAGE,
                "CANDIDATE_JSON_INVALID",
                f"Candidate JSON for {norm} is malformed: {exc}",
            ) from exc

    if suffix == ".py":
        try:
            tree = ast.parse(text, filename=norm)
        except SyntaxError as exc:
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "CANDIDATE_PYTHON_SYNTAX_ERROR",
                f"Candidate Python file {norm} has syntax error: {exc}",
            ) from exc
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top not in sys.stdlib_module_names and top != "workflow":
                        raise NWUError(
                            EXIT_GATE_BLOCKED,
                            "TIER3_NON_STDLIB_IMPORT",
                            f"Candidate {norm} imports non-stdlib module {alias.name!r}",
                            {"target_relpath": norm, "module": alias.name},
                        )
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                top = node.module.split(".")[0]
                if top not in sys.stdlib_module_names and top != "workflow":
                    raise NWUError(
                        EXIT_GATE_BLOCKED,
                        "TIER3_NON_STDLIB_IMPORT",
                        f"Candidate {norm} imports non-stdlib module {node.module!r}",
                        {"target_relpath": norm, "module": node.module},
                    )


def _copy_core_to_staging(workspace: Path, staging_root: Path) -> None:
    """Copy all CORE_TRACKED_ROOTS plus read-only root companion manifests into staging_root."""
    ws_real = resolve_real(workspace)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".gitkeep")
    for rel_root in (
        *CORE_TRACKED_ROOTS,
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
        "assets",
        "docs",
        "presets",
        "WORKSPACE.json",
        "shared/system_patches/SYSTEM_VERSIONS.json",
    ):
        src = ws_real / rel_root
        dst = staging_root / rel_root
        if src.exists() or src.is_symlink():
            src_real = assert_no_junction_escape(src, ws_real)
            if src_real.is_file():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_real, dst)
            elif src_real.is_dir():
                for cur_root, dirs, files in os.walk(src_real, followlinks=False):
                    cur_path = Path(cur_root)
                    dirs[:] = [d for d in dirs if d != "__pycache__"]
                    for name in (*dirs, *files):
                        if name == ".gitkeep" or name.endswith(".pyc"):
                            continue
                        assert_no_junction_escape(cur_path / name, src_real)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(src_real, dst, ignore=ignore, dirs_exist_ok=True)

    # Copy read-only releases/ directory (schema-fixed to "releases") so staging test_authority_schemas passes post-A56.
    rel_src = ws_real / "releases"
    if rel_src.is_dir():
        rel_real = assert_no_junction_escape(rel_src, ws_real)
        for cur_root, dirs, files in os.walk(rel_real, followlinks=False):
            cur_path = Path(cur_root)
            for name in (*dirs, *files):
                assert_no_junction_escape(cur_path / name, rel_real)
        rel_dst = staging_root / "releases"
        rel_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(rel_real, rel_dst, ignore=ignore, dirs_exist_ok=True)


def _verify_qa_receipt(
    workspace: Path,
    patch_id: str,
    proposal: dict[str, Any],
    qa_receipt: Any,
) -> dict[str, Any]:
    """Verify pre-promotion QA receipt binding & review mode (exit 3 on gate failure)."""
    if not isinstance(qa_receipt, dict):
        raise NWUError(EXIT_GATE_BLOCKED, "QA_RECEIPT_INVALID", "QA receipt must be a JSON object")
    if qa_receipt.get("patch_id") != patch_id:
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "QA_RECEIPT_PATCH_MISMATCH",
            f"QA receipt patch_id {qa_receipt.get('patch_id')!r} does not match {patch_id!r}",
        )

    computed_bundle_sha = _compute_candidate_bundle_sha(proposal["changes"])
    expected_bundle_sha = proposal.get("candidate_bundle_sha256")
    if not isinstance(expected_bundle_sha, str) or expected_bundle_sha != computed_bundle_sha:
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "STAGED_PROPOSAL_DIGEST_TAMPERED",
            "Staged proposal candidate_bundle_sha256 does not match its changes[] list",
        )
    expected_map = {c["target_relpath"]: c["result_sha256"] for c in proposal["changes"]}

    bundle_match = (
        isinstance(qa_receipt.get("candidate_bundle_sha256"), str)
        and qa_receipt.get("candidate_bundle_sha256") == computed_bundle_sha
    )
    changes_match = False
    rec_changes = qa_receipt.get("changes")
    if isinstance(rec_changes, list) and rec_changes:
        rec_map: dict[str, str] = {}
        valid_items = True
        for item in rec_changes:
            if (
                isinstance(item, dict)
                and isinstance(item.get("target_relpath"), str)
                and isinstance(item.get("result_sha256"), str)
            ):
                rec_map[item["target_relpath"].replace("\\", "/")] = item["result_sha256"]
            else:
                valid_items = False
                break
        if valid_items and rec_map == expected_map:
            changes_match = True
    elif isinstance(rec_changes, dict) and rec_changes:
        rec_map = {str(k).replace("\\", "/"): str(v) for k, v in rec_changes.items()}
        if rec_map == expected_map:
            changes_match = True

    if not (bundle_match or changes_match):
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "QA_RECEIPT_CANDIDATE_MISMATCH",
            "QA receipt does not match staged candidate_bundle_sha256 or changes[] result_sha256",
        )

    verdict = qa_receipt.get("verdict")
    if verdict != "PASS":
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "QA_RECEIPT_VERDICT_NOT_PASS",
            f"QA receipt verdict must be PASS, got {verdict!r}",
        )

    review_mode = qa_receipt.get("review_mode")
    if review_mode == "INDEPENDENT":
        return {"review_mode": "INDEPENDENT", "ceo_fallback_signoff_ref": None}

    if review_mode == "SELF_REVIEW":
        ref = qa_receipt.get("ceo_fallback_signoff_ref")
        if not isinstance(ref, str) or not ref.strip() or not vs.is_safe_relative_path(ref):
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "CEO_FALLBACK_SIGNOFF_MISSING",
                "SELF_REVIEW QA receipt requires a valid relative ceo_fallback_signoff_ref",
            )
        signoff_path = resolve_real(workspace / ref)
        if not is_within(signoff_path, workspace) or not signoff_path.is_file():
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "CEO_FALLBACK_SIGNOFF_NOT_FOUND",
                f"CEO fallback signoff file not found inside workspace: {ref}",
            )
        signoff_doc = read_json_file(signoff_path, exit_on_bad_json=EXIT_USAGE)
        if not isinstance(signoff_doc, dict):
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "CEO_FALLBACK_SIGNOFF_INVALID",
                "CEO fallback signoff must be a JSON object with ceo_approved=true, patch_id, and candidate_bundle_sha256",
            )
        signoff_reason = str(qa_receipt.get("signoff_reason") or signoff_doc.get("signoff_reason") or "").strip()
        if (
            signoff_doc.get("ceo_approved") is not True
            or signoff_doc.get("patch_id") != patch_id
        ):
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "CEO_FALLBACK_SIGNOFF_INVALID",
                "CEO fallback signoff must have ceo_approved=true and matching patch_id",
            )
        # F08: W6 Tier-3 SELF_REVIEW strictly binds exact (patch_id, candidate_bundle_sha256) CEO signoff;
        # never treats W1 OFF as pre-approval and never accepts missing/mismatched bundle SHA.
        if signoff_doc.get("candidate_bundle_sha256") != computed_bundle_sha:
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "CEO_FALLBACK_SIGNOFF_BUNDLE_MISMATCH",
                "CEO signoff candidate_bundle_sha256 must exactly match staged candidate_bundle_sha256",
            )
        return {
            "review_mode": "SELF_REVIEW",
            "ceo_fallback_signoff_ref": ref,
            "signoff_reason": signoff_reason or "fallback",
        }

    raise NWUError(
        EXIT_GATE_BLOCKED,
        "QA_RECEIPT_INVALID_REVIEW_MODE",
        f"Unsupported QA receipt review_mode: {review_mode!r}",
    )


def _is_pure_doc_tier3_patch(changes: list[dict[str, Any]]) -> bool:
    """Return True iff every Tier-3 target is a pure non-preset, non-template Markdown doc.

    Presets (hygiene regexes), templates, BENCHMARK_PROTOCOL_G08.md, schemas, JSON/YAML, and .py files
    ALWAYS require the full staging test_helpers.py + test_authority_schemas.py suite.
    """
    if not changes:
        return False
    for ch in changes:
        raw_rel = str(ch.get("target_relpath", "")).replace("\\", "/").strip()
        if not _is_tracked_core_target(raw_rel):
            return False
        rel = raw_rel.lower()
        if not rel.endswith(".md"):
            return False
        if rel.startswith(("presets/", "novels/_template/")):
            return False
        if rel == "workflow/benchmark_protocol_g08.md":
            return False
    return True


def _has_behavioral_doc_tier3_patch(changes: list[dict[str, Any]]) -> bool:
    """Return True if any pure-doc Tier-3 target is a behavioral contract/rule/skill/stage/subagent .md."""
    for ch in changes:
        rel = str(ch.get("target_relpath", "")).replace("\\", "/").strip().lower()
        if rel in {"agents.md", "workflow/communication_protocol.md"}:
            return True
        if rel.startswith((".agents/rules/", ".agents/skills/", "workflow/stages/", "workflow/subagents/")) and rel.endswith(".md"):
            return True
    return False


def _run_staging_test_suite(
    staging_root: Path,
    *,
    doc_only: bool = False,
    include_parity: bool = False,
) -> dict[str, Any]:
    """Run isolated staging unittest suite and verify all workflow.* imports stay inside staging."""
    run_doc_only = bool(doc_only)
    run_parity = bool(include_parity)
    full_modules = (
        "test_helpers.py",
        "test_authority_schemas.py",
        "test_e05_evolution.py",
        "test_build2_parity.py",
        "test_e2e_integration.py",
        "test_wave1_foundation.py",
        "test_wave2_qa_topology_and_dispatch.py",
    )
    if run_doc_only:
        selected_modules = ["test_authority_schemas.py"]
        if run_parity:
            selected_modules.append("test_build2_parity.py")
    else:
        selected_modules = list(full_modules)
    missing_modules = [
        m for m in selected_modules if not (staging_root / "workflow" / "tests" / m).is_file()
    ]
    if missing_modules:
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "STAGING_TEST_SUITE_MISSING",
            f"Required staging test module(s) missing: {', '.join(missing_modules)}",
            {"missing_modules": missing_modules, "selected_modules": selected_modules},
        )

    wrapper = (
        "import json, os, sys, unittest\n"
        "from pathlib import Path\n"
        "root = os.path.realpath(sys.argv[1])\n"
        "doc_only = sys.argv[2] == '1'\n"
        "mod_list = json.loads(sys.argv[3])\n"
        "if root in sys.path:\n"
        "    sys.path.remove(root)\n"
        "sys.path.insert(0, root)\n"
        "rp = Path(root)\n"
        "if doc_only:\n"
        "    ag = rp / 'AGENTS.md'\n"
        "    if ag.is_file():\n"
        "        ag_b = ag.read_bytes()\n"
        "        if len(ag_b) > 24000:\n"
        "            sys.stderr.write(f'STAGING_DOC_INVARIANT:AGENTS.md exceeds 24000 bytes ({len(ag_b)})\\n')\n"
        "            sys.exit(13)\n"
        "        ag_t = ag_b.decode('utf-8', errors='strict')\n"
        "        if '\\ufffd' in ag_t or ag_t.lstrip().startswith('---'):\n"
        "            sys.stderr.write('STAGING_DOC_INVARIANT:AGENTS.md invalid UTF-8 or leading frontmatter\\n')\n"
        "            sys.exit(13)\n"
        "    rm = rp / '.agents' / 'rules' / 'nwu-safety-invariants.md'\n"
        "    if rm.is_file():\n"
        "        rm_b = rm.read_bytes()\n"
        "        rm_lines = rm_b.decode('utf-8', errors='strict').replace('\\r\\n', '\\n').replace('\\r', '\\n').split('\\n')\n"
        "        end_i = next((i for i in range(1, len(rm_lines)) if rm_lines[i].strip() == '---'), -1)\n"
        "        has_trig = end_i > 1 and any(ln.strip() == 'trigger: always_on' for ln in rm_lines[1:end_i])\n"
        "        if len(rm_b) > 24000 or not rm_lines or rm_lines[0].strip() != '---' or not has_trig:\n"
        "            sys.stderr.write('STAGING_DOC_INVARIANT:nwu-safety-invariants.md frontmatter/size invalid\\n')\n"
        "            sys.exit(13)\n"
        "    sk_root = rp / '.agents' / 'skills'\n"
        "    if sk_root.is_dir():\n"
        "        for sk_md in sorted(sk_root.glob('*/SKILL.md')):\n"
        "            st = sk_md.read_bytes().decode('utf-8', errors='strict').replace('\\r\\n', '\\n').replace('\\r', '\\n')\n"
        "            sl = st.split('\\n')\n"
        "            se = next((i for i in range(1, len(sl)) if sl[i].strip() == '---'), -1)\n"
        "            if '\\ufffd' in st or not sl or sl[0].strip() != '---' or se <= 1:\n"
        "                sys.stderr.write(f'STAGING_DOC_INVARIANT:{sk_md.name} frontmatter invalid\\n')\n"
        "                sys.exit(13)\n"
        "loader = unittest.TestLoader()\n"
        "tests_dir = os.path.join(root, 'workflow', 'tests')\n"
        "suite = unittest.TestSuite()\n"
        "for pat in mod_list:\n"
        "    mod_path = os.path.join(tests_dir, pat)\n"
        "    if not os.path.isfile(mod_path):\n"
        "        sys.stderr.write(f'STAGING_TEST_MODULE_MISSING:{pat}\\n')\n"
        "        sys.exit(12)\n"
        "    sub_suite = loader.discover(tests_dir, pattern=pat, top_level_dir=root)\n"
        "    if sub_suite.countTestCases() == 0:\n"
        "        sys.stderr.write(f'STAGING_EMPTY_TEST_MODULE:{pat}\\n')\n"
        "        sys.exit(12)\n"
        "    suite.addTests(sub_suite)\n"
        "res = unittest.TextTestRunner(verbosity=1).run(suite)\n"
        "bad = []\n"
        "root_nc = os.path.normcase(root)\n"
        "for name, mod in list(sys.modules.items()):\n"
        "    if name == 'workflow' or name.startswith('workflow.'):\n"
        "        mf = getattr(mod, '__file__', None)\n"
        "        if mf:\n"
        "            rmf = os.path.realpath(mf)\n"
        "            try:\n"
        "                ok = os.path.commonpath([os.path.normcase(rmf), root_nc]) == root_nc\n"
        "            except ValueError:\n"
        "                ok = False\n"
        "            if not ok:\n"
        "                bad.append((name, rmf))\n"
        "if bad:\n"
        "    sys.stderr.write('STAGING_IMPORT_ESCAPE:' + repr(bad) + '\\n')\n"
        "    sys.exit(11)\n"
        "if res.testsRun == 0:\n"
        "    sys.stderr.write('STAGING_NO_TESTS_RUN\\n')\n"
        "    sys.exit(12)\n"
        "sys.exit(0 if res.wasSuccessful() else 1)\n"
    )

    env = build_clean_subprocess_env(
        {
            "PYTHONPATH": str(staging_root),
            "NWU_ASSERT_MODULE_ROOT": str(staging_root),
        }
    )

    timeout_sec = 180 if run_doc_only else 900
    suite_scope = "doc_only_with_parity" if (run_doc_only and "test_build2_parity.py" in selected_modules) else ("doc_only" if run_doc_only else "full")
    try:
        proc = subprocess.run(
            [sys.executable, "-c", wrapper, str(staging_root), "1" if run_doc_only else "0", json.dumps(selected_modules)],
            cwd=str(staging_root),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
        )
    except subprocess.TimeoutExpired as exc:
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "STAGING_TESTS_TIMEOUT",
            f"Isolated staging test suite timed out after {timeout_sec}s: {exc}",
        ) from exc
    except OSError as exc:
        raise NWUError(EXIT_IO, "STAGING_TEST_EXEC_ERROR", f"Failed to execute staging tests: {exc}") from exc

    if proc.returncode != 0:
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "STAGING_TESTS_FAILED",
            f"Isolated staging test suite failed (returncode={proc.returncode})",
            {
                "returncode": proc.returncode,
                "suite_scope": suite_scope,
                "test_modules_run": selected_modules,
                "stdout_tail": proc.stdout[-2000:],
                "stderr_tail": proc.stderr[-2000:],
            },
        )
    return {
        "returncode": proc.returncode,
        "suite_scope": suite_scope,
        "test_modules_run": selected_modules,
        "imports_verified_in_staging": True,
    }


def _find_in_progress_batches(workspace: Path) -> list[dict[str, str]]:
    """Scan novels/*/ACTIVE_BATCHES.json (excluding _template) for any in_progress batch; fail closed on missing/invalid."""
    active: list[dict[str, str]] = []
    novels_dir = workspace / "novels"
    if not novels_dir.is_dir():
        return active
    ab_schema = vs.load_schema(schemas_dir(workspace), "ACTIVE_BATCHES.schema.json")
    for child in sorted(novels_dir.iterdir()):
        if not child.is_dir() or child.name == "_template":
            continue
        ab_path = child / "ACTIVE_BATCHES.json"
        if not ab_path.is_file():
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "MISSING_ACTIVE_BATCHES",
                f"Missing ACTIVE_BATCHES.json in novel {child.name!r}; cannot prove quiescent boundary",
            )
        doc = read_json_file(ab_path, exit_on_bad_json=EXIT_GATE_BLOCKED)
        ab_errs = vs.validate_json_schema(doc, ab_schema) + vs.validate_active_batches_invariants(doc)
        if ab_errs:
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "INVALID_ACTIVE_BATCHES",
                f"Invalid ACTIVE_BATCHES.json in novel {child.name!r}: {ab_errs[0]}",
                {"errors": ab_errs},
            )
        for slot in doc.get("active_batches", []):
            if isinstance(slot, dict) and slot.get("status") == "in_progress":
                active.append(
                    {
                        "novel_id": child.name,
                        "batch_id": str(slot.get("batch_id", "")),
                        "session_id": str(slot.get("session_id", "")),
                    }
                )
    return active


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


def _update_system_versions_and_changelog(
    workspace: Path,
    *,
    patch_id: str,
    summary: str,
    pre_manifest_sha: str,
    post_manifest_sha: str,
    tracked_files: dict[str, dict[str, Any]],
    changes: list[dict[str, Any]],
    qa_meta: dict[str, Any],
    qa_receipt_sha: str | None,
    target_rules_version: int | None = None,
) -> int:
    """Update SYSTEM_VERSIONS.json, append CHANGELOG.jsonl, and write applied/<patch_id>.json idempotently."""
    sp_dir = workspace / "shared" / "system_patches"
    sv_path = sp_dir / "SYSTEM_VERSIONS.json"
    if target_rules_version is not None and target_rules_version >= 1:
        new_rules_ver = target_rules_version
    else:
        if sv_path.is_file():
            old_sv = read_json_file(sv_path, exit_on_bad_json=EXIT_USAGE)
            old_rules_ver = int(old_sv.get("rules_version", 0))
        else:
            old_rules_ver = 0
        new_rules_ver = max(1, old_rules_ver + 1)

    sv_doc = {
        "schema_version": 1,
        "rules_version": new_rules_ver,
        "updated_at": today_iso(),
        "tracked_files": tracked_files,
    }
    sv_schema = vs.load_schema(schemas_dir(workspace), "SYSTEM_VERSIONS.schema.json")
    sv_errs = vs.validate_json_schema(sv_doc, sv_schema)
    sv_errs.extend(vs.validate_system_versions_invariants(sv_doc))
    if sv_errs:
        raise NWUError(
            EXIT_USAGE,
            "INVALID_SYSTEM_VERSIONS",
            f"Updated SYSTEM_VERSIONS.json invalid: {sv_errs[0]}",
            {"errors": sv_errs},
        )
    atomic_write_json(sv_path, sv_doc)

    changelog_path = sp_dir / "CHANGELOG.jsonl"
    existing_lines: list[str] = []
    already_logged = False
    if changelog_path.is_file():
        for ln in read_utf8_strict(changelog_path).splitlines():
            if not ln.strip():
                continue
            existing_lines.append(ln)
            with contextlib.suppress(Exception):
                rec = strict_json_loads(ln)
                if isinstance(rec, dict) and rec.get("patch_id") == patch_id:
                    already_logged = True
    if not already_logged:
        entry = {
            "schema_version": 1,
            "patch_id": patch_id,
            "rules_version": new_rules_ver,
            "summary": summary,
            "applied_at": utc_now_iso(),
            "pre_patch_manifest_sha256": pre_manifest_sha,
            "post_patch_manifest_sha256": post_manifest_sha,
            "review_mode": qa_meta.get("review_mode"),
            "ceo_fallback_signoff_ref": qa_meta.get("ceo_fallback_signoff_ref"),
            "qa_receipt_sha256": qa_receipt_sha,
            "targets": [c["target_relpath"] for c in changes],
        }
        existing_lines.append(json.dumps(entry, ensure_ascii=False))
        atomic_write_bytes(changelog_path, ("\n".join(existing_lines) + "\n").encode("utf-8"))

    applied_path = sp_dir / "applied" / f"{patch_id}.json"
    applied_doc = {
        "schema_version": 1,
        "patch_id": patch_id,
        "status": "APPLIED_VERIFIED",
        "rules_version": new_rules_ver,
        "summary": summary,
        "applied_at": utc_now_iso(),
        "pre_patch_manifest_sha256": pre_manifest_sha,
        "post_patch_manifest_sha256": post_manifest_sha,
        "review_mode": qa_meta.get("review_mode"),
        "ceo_fallback_signoff_ref": qa_meta.get("ceo_fallback_signoff_ref"),
        "qa_receipt_sha256": qa_receipt_sha,
        "changes": [
            {
                "target_relpath": c["target_relpath"],
                "base_sha256": c["base_sha256"],
                "result_sha256": c["result_sha256"],
            }
            for c in changes
        ],
    }
    atomic_write_json(applied_path, applied_doc)
    return new_rules_ver


# ---------------------------------------------------------------------------
# Subcommand Handlers
# ---------------------------------------------------------------------------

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


def _verify_w2_delivery_impl(workspace: Path, args: Any, *, require_zip: bool) -> dict[str, Any]:
    """Shared W2 delivery verification supporting PC-first unwrapped folder (--out-dir) and optional/legacy ZIP."""
    lease_name = "integrity:verify-w2-zip" if require_zip else "integrity:verify-w2-delivery"
    with helper_system_lease(workspace, lease_name):
        novel_dir = get_novel_dir(workspace, args.novel)
        batch_dir = get_batch_dir(workspace, args.novel, args.batch, must_exist=False)

        decisions_path = check_input_path(args.w2_decisions, workspace, novel_id=args.novel)
        deliveries_dir = batch_dir / "deliveries"
        if deliveries_dir.exists() or deliveries_dir.is_symlink():
            deliveries_dir = assert_no_junction_escape(deliveries_dir, batch_dir)

        zip_in_path: Path | None = None
        out_dir_path: Path | None = None
        out_zip_path: Path | None = None
        extra_inputs: list[Path] = [decisions_path]
        if require_zip:
            zip_in_path = check_input_path(args.zip, workspace, novel_id=args.novel)
            extra_inputs.append(zip_in_path)
        else:
            out_dir_path = check_output_path(
                args.out_dir,
                deliveries_dir,
                workspace,
                novel_id=args.novel,
                input_paths=[decisions_path],
                allow_dir_root=False,
            )
            if out_dir_path.exists() or out_dir_path.is_symlink():
                assert_no_junction_escape(out_dir_path, deliveries_dir)
                if not out_dir_path.is_dir():
                    raise NWUError(
                        EXIT_CONFLICT,
                        "OUT_DIR_NOT_A_DIRECTORY",
                        f"Delivery path exists and is not a directory: {out_dir_path}",
                    )
                if any(out_dir_path.iterdir()):
                    raise NWUError(
                        EXIT_CONFLICT,
                        "DELIVERY_DIR_NOT_EMPTY",
                        f"Delivery output directory must be empty or non-existent: {out_dir_path}",
                    )
            if getattr(args, "out_zip", None):
                out_zip_path = check_output_path(
                    args.out_zip,
                    deliveries_dir,
                    workspace,
                    novel_id=args.novel,
                    input_paths=[decisions_path],
                )
                if out_zip_path.exists() or out_zip_path.is_symlink():
                    assert_no_junction_escape(out_zip_path, deliveries_dir)
                    raise NWUError(
                        EXIT_CONFLICT,
                        "DELIVERY_ZIP_ALREADY_EXISTS",
                        f"Optional W2 delivery ZIP already exists; refusing to overwrite: {out_zip_path}",
                    )
                if paths_equal(out_zip_path, out_dir_path) or is_within(out_zip_path, out_dir_path):
                    raise NWUError(
                        EXIT_CONFLICT,
                        "PATH_CONTAINMENT_VIOLATION",
                        f"Optional ZIP path {out_zip_path} cannot alias or reside inside delivery folder {out_dir_path}",
                    )

        receipt_path = check_output_path(
            args.delivery_receipt,
            deliveries_dir,
            workspace,
            novel_id=args.novel,
            input_paths=extra_inputs,
        )
        if out_dir_path is not None and (paths_equal(receipt_path, out_dir_path) or is_within(receipt_path, out_dir_path)):
            raise NWUError(
                EXIT_CONFLICT,
                "PATH_CONTAINMENT_VIOLATION",
                f"Delivery receipt {receipt_path} cannot alias or reside inside delivery folder {out_dir_path}",
            )
        if out_zip_path is not None and paths_equal(receipt_path, out_zip_path):
            raise NWUError(
                EXIT_CONFLICT,
                "PATH_CONTAINMENT_VIOLATION",
                f"Delivery receipt {receipt_path} cannot alias optional ZIP {out_zip_path}",
            )

        with novel_commit_lock(novel_dir):
            if not batch_dir.is_dir():
                raise NWUError(EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
            bs = load_batch_state(workspace, batch_dir)
            receipt = read_json_file(receipt_path, exit_on_bad_json=EXIT_USAGE)
            decisions = read_json_file(decisions_path, exit_on_bad_json=EXIT_USAGE)
            if not isinstance(receipt, dict):
                raise NWUError(EXIT_USAGE, "INVALID_DELIVERY_RECEIPT", "Delivery receipt must be a JSON object")
            if not isinstance(decisions, dict):
                raise NWUError(EXIT_USAGE, "INVALID_W2_DECISIONS", "W2 decisions file must be a JSON object")

            master_path = novel_dir / "MASTER_GLOSSARY.json"
            master_doc = read_json_file(master_path, exit_on_bad_json=EXIT_USAGE)
            live_master_sha = sha256_file(master_path)

            violations: list[str] = []
            mg_errs = vs.validate_json_schema(master_doc, vs.load_schema(schemas_dir(workspace), "MASTER_GLOSSARY.schema.json"))
            if mg_errs:
                violations.append(f"W2_MASTER_GLOSSARY_INVALID:{mg_errs[0]}")

            zip_sha: str | None = None
            zip_member_bytes: dict[str, bytes] = {}
            zip_member_shas: dict[str, str] = {}
            if require_zip:
                assert zip_in_path is not None
                if not zip_in_path.is_file():
                    raise NWUError(EXIT_IO, "FILE_READ_ERROR", f"ZIP file not found: {zip_in_path}")
                zip_sha = sha256_file(zip_in_path)
                try:
                    with zipfile.ZipFile(zip_in_path, "r") as zf:
                        infos = zf.infolist()
                        names = [info.filename for info in infos]
                        struct_bad = False
                        for info in infos:
                            if info.is_dir() or "/" in info.filename or "\\" in info.filename:
                                violations.append(f"W2_ZIP_SUBFOLDER_OR_DIR_FORBIDDEN:{info.filename}")
                                struct_bad = True
                        if len(names) != len(set(names)):
                            violations.append("W2_ZIP_DUPLICATE_MEMBERS")
                            struct_bad = True
                        if set(names) != W2_EXPECTED_MEMBERS or len(names) != 3:
                            violations.append(f"W2_ZIP_INVALID_MEMBERS:{sorted(names)}")
                            struct_bad = True
                        if not struct_bad:
                            budget_state = {"total_bytes": 0}
                            for info in infos:
                                try:
                                    data = safe_zip_read(
                                        zf,
                                        info,
                                        budget_state=budget_state,
                                        exit_code=EXIT_GATE_BLOCKED,
                                        error_code="W2_ZIP_DECOMPRESSION_LIMIT_EXCEEDED",
                                    )
                                except zipfile.BadZipFile:
                                    violations.append(f"W2_ZIP_CRC_FAILED:{info.filename}")
                                    continue
                                zip_member_bytes[info.filename] = data
                                zip_member_shas[info.filename] = sha256_bytes(data)
                except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, RuntimeError) as exc:
                    raise NWUError(EXIT_GATE_BLOCKED, "W2_ZIP_CORRUPT", f"Invalid or unsupported ZIP archive {zip_in_path}: {exc}") from exc
                except OSError as exc:
                    raise NWUError(EXIT_IO, "FILE_READ_ERROR", f"Cannot read ZIP archive {zip_in_path}: {exc}") from exc

            # Read and hash canonical batch files on disk
            disk_bytes: dict[str, bytes] = {}
            disk_shas: dict[str, str] = {}
            for member in sorted(W2_EXPECTED_MEMBERS):
                mpath = batch_dir / member
                mbytes = read_bytes_strict(mpath)
                dsha = sha256_bytes(mbytes)
                disk_bytes[member] = mbytes
                disk_shas[member] = dsha
                zsha = zip_member_shas.get(member)
                if zsha is not None and zsha != dsha:
                    violations.append(f"W2_MEMBER_DISK_SHA_MISMATCH:{member}:zip={zsha}:disk={dsha}")

            # Verify delivery receipt identity, SHAs, lineage_proven, and live master_sha256
            if receipt.get("novel_id") != bs["novel_id"]:
                violations.append(f"W2_RECEIPT_NOVEL_MISMATCH:{receipt.get('novel_id')}!={bs['novel_id']}")
            if receipt.get("edition_id") != bs["edition_id"]:
                violations.append(f"W2_RECEIPT_EDITION_MISMATCH:{receipt.get('edition_id')}!={bs['edition_id']}")
            if receipt.get("batch_id") != bs["batch_id"]:
                violations.append(f"W2_RECEIPT_BATCH_MISMATCH:{receipt.get('batch_id')}!={bs['batch_id']}")
            del_id = receipt.get("delivery_id")
            if not isinstance(del_id, str) or not vs.is_safe_id(del_id):
                violations.append(f"W2_RECEIPT_MISSING_OR_INVALID_DELIVERY_ID:{del_id!r}")

            # Enforce W1->W2 continuity: SOURCE_CLEAN.txt MUST match the SHA already verified & pinned by W1 check-source!
            w1_pinned_src_sha = bs.get("source_clean_sha")
            if not w1_pinned_src_sha:
                violations.append("W2_SOURCE_CLEAN_NOT_W1_VERIFIED:source_clean_sha_unpinned")
            elif w1_pinned_src_sha != disk_shas["SOURCE_CLEAN.txt"]:
                violations.append(
                    f"W2_SOURCE_CLEAN_DRIFT_FROM_W1:w1={w1_pinned_src_sha}:disk={disk_shas['SOURCE_CLEAN.txt']}"
                )

            if receipt.get("source_clean_sha") != disk_shas["SOURCE_CLEAN.txt"]:
                violations.append("W2_RECEIPT_SOURCE_CLEAN_SHA_MISMATCH")
            if receipt.get("batch_glossary_sha") != disk_shas["BATCH_GLOSSARY.json"]:
                violations.append("W2_RECEIPT_BATCH_GLOSSARY_SHA_MISMATCH")
            if receipt.get("style_yaml_sha") != disk_shas["STYLE.yaml"]:
                violations.append("W2_RECEIPT_STYLE_YAML_SHA_MISMATCH")
            if receipt.get("lineage_proven") is not True:
                violations.append("W2_RECEIPT_LINEAGE_NOT_PROVEN")
            if receipt.get("master_sha256") != live_master_sha:
                violations.append(
                    f"W2_RECEIPT_MASTER_SHA_MISMATCH:receipt={receipt.get('master_sha256')}:live={live_master_sha}"
                )

            # Validate STYLE.yaml
            style_bytes = zip_member_bytes.get("STYLE.yaml") if zip_member_bytes else disk_bytes["STYLE.yaml"]
            if style_bytes is None:
                style_bytes = disk_bytes["STYLE.yaml"]
            try:
                style_text = style_bytes.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                raise NWUError(EXIT_IO, "UTF8_DECODE_ERROR", f"Invalid UTF-8 in STYLE.yaml: {exc}") from exc
            if "\ufffd" in style_text:
                raise NWUError(EXIT_IO, "REPLACEMENT_CHAR_ERROR", "Replacement char U+FFFD in STYLE.yaml")
            for se in vs.validate_style_yaml(style_text):
                violations.append(f"W2_STYLE_INVALID:{se}")

            # Validate BATCH_GLOSSARY.json (malformed JSON -> exit 2)
            bg_bytes = zip_member_bytes.get("BATCH_GLOSSARY.json") if zip_member_bytes else disk_bytes["BATCH_GLOSSARY.json"]
            if bg_bytes is None:
                bg_bytes = disk_bytes["BATCH_GLOSSARY.json"]
            try:
                bg_text = bg_bytes.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                raise NWUError(EXIT_IO, "UTF8_DECODE_ERROR", f"Invalid UTF-8 in BATCH_GLOSSARY.json: {exc}") from exc
            if "\ufffd" in bg_text:
                raise NWUError(EXIT_IO, "REPLACEMENT_CHAR_ERROR", "Replacement char U+FFFD in BATCH_GLOSSARY.json")
            try:
                bg_doc = strict_json_loads(bg_text)
            except (json.JSONDecodeError, ValueError) as exc:
                raise NWUError(EXIT_USAGE, "BATCH_GLOSSARY_JSON_ERROR", f"Malformed BATCH_GLOSSARY.json: {exc}") from exc

            bg_schema = vs.load_schema(schemas_dir(workspace), "BATCH_GLOSSARY.schema.json")
            for bge in vs.validate_json_schema(bg_doc, bg_schema):
                violations.append(f"W2_BATCH_GLOSSARY_SCHEMA:{bge}")
            for bgi in vs.validate_batch_glossary_invariants(bg_doc):
                violations.append(f"W2_BATCH_GLOSSARY_INVARIANT:{bgi}")

            # Validate ceo_lock terms, alias collisions, Branch C omission, MASTER_GLOSSARY consistency & Zero-Hit Policy via shared validator (R05-02)
            from workflow.adapters._base import verify_projected_glossary_semantics

            src_clean_text = disk_bytes["SOURCE_CLEAN.txt"].decode("utf-8", errors="strict")
            bg_variants: set[str] = set()
            projected_pairs: list[tuple[str, str]] = []
            zero_hit_groups: list[tuple[int, list[str]]] = []
            if isinstance(bg_doc, dict) and isinstance(bg_doc.get("terms"), list):
                for idx, bterm in enumerate(bg_doc["terms"]):
                    if not isinstance(bterm, dict):
                        continue
                    bsrc = bterm.get("source")
                    btgt = bterm.get("target")
                    if not isinstance(bsrc, str) or not isinstance(btgt, str):
                        continue
                    parts = [p for p in bsrc.split("|") if p]
                    zero_hit_groups.append((idx, parts))
                    for part in parts:
                        bg_variants.add(part)
                        projected_pairs.append((part, btgt))
            violations.extend(
                verify_projected_glossary_semantics(
                    projected_pairs=projected_pairs,
                    master_glossary=master_doc if isinstance(master_doc, dict) else {"terms": []},
                    source_text=src_clean_text,
                    artifact_label="BATCH_GLOSSARY.json",
                    check_master_drift=True,
                    check_zero_hit_groups=zero_hit_groups,
                    check_branch_b_required=True,
                    check_all_approved_required=False,
                )
            )

            # Validate W4 watchlist 4-field schema & set completeness against --w2-decisions
            receipt_has_watchlist = "w4_watchlist" in receipt and receipt["w4_watchlist"] is not None
            if receipt_has_watchlist:
                violations.extend(_validate_watchlist_entries(receipt["w4_watchlist"], "delivery_receipt.w4_watchlist"))
                effective_watchlist: list[dict[str, Any]] = (
                    [x for x in receipt["w4_watchlist"] if isinstance(x, dict)]
                    if isinstance(receipt["w4_watchlist"], list)
                    else []
                )
            else:
                effective_watchlist = [x for x in bs.get("w4_watchlist", []) if isinstance(x, dict)]

            wl_pairs: set[tuple[str, str]] = {
                (str(item.get("term_cn", "")), str(item.get("branch", "")))
                for item in effective_watchlist
                if set(item.keys()) == WATCHLIST_REQUIRED_KEYS
            }

            approved_bc, branch_c_shorts = _extract_w2_decisions(decisions)
            for term_cn, branch in approved_bc:
                if (term_cn, branch) not in wl_pairs:
                    violations.append(f"W2_WATCHLIST_MISSING_APPROVED_TERM:{branch}:{term_cn}")

            for sf in branch_c_shorts:
                if sf in bg_variants:
                    violations.append(f"W2_BRANCH_C_SHORT_FORM_IN_BATCH_GLOSSARY:{sf}")

            if violations:
                err_code = "W2_ZIP_GATE_BLOCKED" if require_zip else "W2_DELIVERY_GATE_BLOCKED"
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    err_code,
                    f"Gate W2 verification failed with {len(violations)} violation(s)",
                    {"violations": violations},
                )

            # Prevent mutating pinned W2 artifacts after RAW0 was already bound
            if bs.get("raw0_sha") is not None:
                mismatches: list[str] = []
                if bs.get("style_yaml_sha_at_raw0") != disk_shas["STYLE.yaml"]:
                    mismatches.append("STYLE.yaml")
                if bs.get("source_clean_sha") != disk_shas["SOURCE_CLEAN.txt"]:
                    mismatches.append("SOURCE_CLEAN.txt")
                if bs.get("batch_glossary_sha") != disk_shas["BATCH_GLOSSARY.json"]:
                    mismatches.append("BATCH_GLOSSARY.json")
                if bs.get("master_sha256") != live_master_sha:
                    mismatches.append("MASTER_GLOSSARY.json")
                if mismatches:
                    raise NWUError(
                        EXIT_CONFLICT,
                        "W2_ARTIFACTS_MUTATED_AFTER_RAW0",
                        f"Cannot re-pin mutated W2 artifact(s) after RAW0.txt is already bound: {mismatches}",
                    )

            # Stage & verify unwrapped 3 files inside deliveries/ before atomic dir publish (for verify-w2-delivery)
            delivered_files: dict[str, dict[str, Any]] = {}
            if out_dir_path is not None:
                deliveries_dir.mkdir(parents=True, exist_ok=True)
                out_dir_path.parent.mkdir(parents=True, exist_ok=True)
                assert_no_junction_escape(out_dir_path.parent, deliveries_dir)
                if out_dir_path.exists() or out_dir_path.is_symlink():
                    assert_no_junction_escape(out_dir_path, deliveries_dir)
                    if not out_dir_path.is_dir():
                        raise NWUError(
                            EXIT_CONFLICT,
                            "OUT_DIR_NOT_A_DIRECTORY",
                            f"Delivery path exists and is not a directory: {out_dir_path}",
                        )
                    if any(out_dir_path.iterdir()):
                        raise NWUError(
                            EXIT_CONFLICT,
                            "DELIVERY_DIR_NOT_EMPTY",
                            f"Delivery output directory must be empty or non-existent: {out_dir_path}",
                        )
                zip_bytes_opt: bytes | None = None
                if out_zip_path is not None:
                    zip_buf = io.BytesIO()
                    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
                        for member in sorted(W2_EXPECTED_MEMBERS):
                            zf.writestr(member, disk_bytes[member])
                    zip_bytes_opt = zip_buf.getvalue()

                stage_dir = deliveries_dir / f".stage_{out_dir_path.name}_{os.getpid()}_{uuid.uuid4().hex[:8]}"
                staged_zip: Path | None = None
                if out_zip_path is not None:
                    out_zip_path.parent.mkdir(parents=True, exist_ok=True)
                    assert_no_junction_escape(out_zip_path.parent, deliveries_dir)
                    staged_zip = out_zip_path.parent / f".{out_zip_path.name}.stage.{os.getpid()}.{uuid.uuid4().hex[:8]}"
                stage_dir.mkdir(parents=True, exist_ok=False)
                try:
                    for member in sorted(W2_EXPECTED_MEMBERS):
                        staged_target = check_output_path(
                            stage_dir / member,
                            stage_dir,
                            workspace,
                            novel_id=args.novel,
                            input_paths=[batch_dir / member, receipt_path, decisions_path],
                        )
                        written_sha = atomic_write_bytes(staged_target, disk_bytes[member], verify_readback=True)
                        if written_sha != disk_shas[member]:
                            raise NWUError(
                                EXIT_IO,
                                "READBACK_SHA_MISMATCH",
                                f"Readback SHA mismatch for {staged_target}: expected {disk_shas[member]}, got {written_sha}",
                            )
                    if staged_zip is not None and zip_bytes_opt is not None:
                        zip_sha = atomic_write_bytes(staged_zip, zip_bytes_opt, verify_readback=True)
                        with zipfile.ZipFile(staged_zip, mode="r") as zf:
                            z_infos = zf.infolist()
                            if {zi.filename for zi in z_infos} != W2_EXPECTED_MEMBERS or len(z_infos) != 3:
                                raise NWUError(EXIT_IO, "W2_ZIP_MEMBER_MISMATCH", "Staged optional W2 ZIP members mismatch")
                            z_budget = {"total_bytes": 0}
                            for zi in z_infos:
                                try:
                                    z_data = safe_zip_read(zf, zi, budget_state=z_budget, exit_code=EXIT_IO)
                                except zipfile.BadZipFile as exc:
                                    raise NWUError(EXIT_IO, "W2_ZIP_CRC_FAILED", f"Optional W2 ZIP CRC failed: {zi.filename}") from exc
                                if sha256_bytes(z_data) != disk_shas[zi.filename]:
                                    raise NWUError(EXIT_IO, "W2_ZIP_SHA_MISMATCH", f"Optional W2 ZIP member SHA mismatch: {zi.filename}")
                    replaced_out_dir = False
                    replaced_out_zip = False
                    if out_dir_path.exists():
                        out_dir_path.rmdir()
                    atomic_replace(stage_dir, out_dir_path)
                    replaced_out_dir = True
                    _fsync_dir(out_dir_path.parent)
                    assert_no_junction_escape(out_dir_path, deliveries_dir)
                    if staged_zip is not None and out_zip_path is not None:
                        try:
                            os.link(staged_zip, out_zip_path)
                        except FileExistsError as exc:
                            raise NWUError(
                                EXIT_CONFLICT,
                                "DELIVERY_ZIP_ALREADY_EXISTS",
                                f"Optional W2 delivery ZIP already exists; refusing to overwrite: {out_zip_path}",
                            ) from exc
                        replaced_out_zip = True
                        with contextlib.suppress(FileNotFoundError):
                            staged_zip.unlink()
                        _fsync_dir(out_zip_path.parent)
                        if sha256_file(out_zip_path) != zip_sha:
                            raise NWUError(EXIT_IO, "READBACK_SHA_MISMATCH", f"Readback SHA mismatch for {out_zip_path}")
                    for member in sorted(W2_EXPECTED_MEMBERS):
                        final_target = out_dir_path / member
                        final_sha = sha256_file(final_target)
                        if final_sha != disk_shas[member]:
                            raise NWUError(
                                EXIT_IO,
                                "READBACK_SHA_MISMATCH",
                                f"Readback SHA mismatch for {final_target}: expected {disk_shas[member]}, got {final_sha}",
                            )
                        delivered_files[member] = {
                            "relpath": resolve_real(final_target).relative_to(resolve_real(batch_dir)).as_posix(),
                            "path": str(final_target),
                            "sha256": final_sha,
                            "bytes": len(disk_bytes[member]),
                        }
                except Exception:
                    if replaced_out_zip and out_zip_path is not None:
                        with contextlib.suppress(OSError):
                            out_zip_path.unlink()
                        with contextlib.suppress(Exception):
                            _fsync_dir(out_zip_path.parent)
                    if replaced_out_dir and out_dir_path.exists():
                        shutil.rmtree(out_dir_path, ignore_errors=True)
                        with contextlib.suppress(Exception):
                            _fsync_dir(out_dir_path.parent)
                    shutil.rmtree(stage_dir, ignore_errors=True)
                    if staged_zip is not None:
                        with contextlib.suppress(OSError):
                            staged_zip.unlink()
                    raise

            # Update receipt + BATCH_STATE transactionally via write-ahead intent
            updated_receipt = dict(receipt)
            updated_receipt["verified_pass"] = True
            updated_receipt["verified_at"] = utc_now_iso()
            if zip_sha is not None:
                updated_receipt["zip_sha256"] = zip_sha
            else:
                updated_receipt.pop("zip_sha256", None)
            if out_dir_path is not None:
                updated_receipt["delivery_dir_relpath"] = resolve_real(out_dir_path).relative_to(resolve_real(batch_dir)).as_posix()
                updated_receipt["delivery_dir"] = str(out_dir_path)
                updated_receipt["delivered_files"] = delivered_files

            updated_bs = dict(bs)
            updated_bs["delivery_id"] = del_id
            updated_bs["source_clean_sha"] = disk_shas["SOURCE_CLEAN.txt"]
            updated_bs["batch_glossary_sha"] = disk_shas["BATCH_GLOSSARY.json"]
            updated_bs["master_sha256"] = live_master_sha
            updated_bs["lineage_proven"] = True
            updated_bs["style_yaml_sha"] = disk_shas["STYLE.yaml"]
            if receipt_has_watchlist and isinstance(receipt["w4_watchlist"], list):
                updated_bs["w4_watchlist"] = receipt["w4_watchlist"]
            flags = dict(updated_bs["lifecycle_flags"])
            flags["file_ready"] = True
            flags["batch_effective"] = True
            # NEVER auto-set gui_imported=True
            updated_bs["lifecycle_flags"] = flags
            if updated_bs.get("stage") in {"W1", "W2"}:
                updated_bs["stage"] = "W2"
                updated_bs["current_gate"] = "W2_ZIP_VERIFIED" if require_zip else "W2_DELIVERY_VERIFIED"
            updated_bs["updated_at"] = utc_now_iso()

            bs_schema = vs.load_schema(schemas_dir(workspace), "BATCH_STATE.schema.json")
            bs_errs = vs.validate_json_schema(updated_bs, bs_schema)
            bs_errs.extend(vs.validate_batch_state_invariants(updated_bs, live_master_sha=live_master_sha))
            if bs_errs:
                raise NWUError(
                    EXIT_USAGE,
                    "INVALID_BATCH_STATE",
                    f"Updated BATCH_STATE.json invalid: {bs_errs[0]}",
                    {"errors": bs_errs},
                )

            tx = execute_write_ahead_transaction(
                novel_dir,
                batch_dir / "history",
                operation="verify_w2_zip" if require_zip else "verify_w2_delivery",
                batch_id=updated_bs["batch_id"],
                targets=[
                    (receipt_path, dump_json_bytes(updated_receipt)),
                    (batch_dir / "BATCH_STATE.json", dump_json_bytes(updated_bs)),
                ],
            )

            result: dict[str, Any] = {
                "status": "PASS",
                "gate": "W2_ZIP" if require_zip else "W2_DELIVERY",
                "novel_id": updated_bs["novel_id"],
                "batch_id": updated_bs["batch_id"],
                "edition_id": updated_bs["edition_id"],
                "delivery_id": del_id,
                "member_shas": disk_shas,
                "master_sha256": live_master_sha,
                "lineage_proven": True,
                "verified_pass": True,
                "lifecycle_flags": updated_bs["lifecycle_flags"],
                "transaction": tx,
            }
            if zip_sha is not None:
                result["zip_sha256"] = zip_sha
            if out_dir_path is not None:
                result["delivery_dir_relpath"] = updated_receipt["delivery_dir_relpath"]
                result["delivery_dir"] = str(out_dir_path)
                result["delivered_files"] = delivered_files
            return result


def cmd_project_w2_delivery(workspace: Path, args: Any) -> dict[str, Any]:
    """Serialize a W2 delivery bundle via one of the 6 external adapters or agent_direct (atomic staging)."""
    from workflow.adapters import load_adapter
    from workflow.adapters.custom import validate_custom_adapter_config

    with helper_system_lease(workspace, "integrity:project-w2-delivery"):
        novel_dir = get_novel_dir(workspace, args.novel)
        batch_dir = get_batch_dir(workspace, args.novel, args.batch, must_exist=False)
        deliveries_dir = batch_dir / "deliveries"
        if deliveries_dir.exists() or deliveries_dir.is_symlink():
            deliveries_dir = assert_no_junction_escape(deliveries_dir, batch_dir)

        extra_inputs: list[Path] = []
        adapter_cfg: dict[str, Any] | None = None
        if getattr(args, "adapter_config", None):
            cfg_p = check_input_path(args.adapter_config, workspace, novel_id=args.novel)
            extra_inputs.append(cfg_p)
            raw_cfg = read_json_file(cfg_p, exit_on_bad_json=EXIT_USAGE)
            cfg_errs = validate_custom_adapter_config(raw_cfg)
            if cfg_errs:
                raise NWUError(EXIT_USAGE, "INVALID_CUSTOM_ADAPTER_CONFIG", cfg_errs[0], {"errors": cfg_errs})
            adapter_cfg = raw_cfg

        style_override: Path | None = None
        if getattr(args, "style_file", None):
            style_override = check_input_path(args.style_file, workspace, novel_id=args.novel)
            extra_inputs.append(style_override)

        out_dir_path = check_output_path(
            args.out_dir,
            deliveries_dir,
            workspace,
            novel_id=args.novel,
            input_paths=extra_inputs,
            allow_dir_root=False,
        )

        with novel_commit_lock(novel_dir):
            if not batch_dir.is_dir():
                raise NWUError(EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
            profile = load_novel_profile(workspace, novel_dir)
            bs = load_batch_state(workspace, batch_dir)
            if bs.get("raw0_sha") is not None:
                raise NWUError(EXIT_CONFLICT, "DELIVERY_POST_RAW0_FORBIDDEN", "Cannot project W2 delivery after RAW0 is already bound")

            eff_adapter = str(getattr(args, "adapter", None) or bs.get("w3_adapter") or ("agent_direct" if bs.get("w3_lane") == "agent_direct" else "tbl"))
            try:
                adapter = load_adapter(eff_adapter)
            except ValueError as exc:
                raise NWUError(EXIT_USAGE, "UNKNOWN_ADAPTER", str(exc)) from exc
            if eff_adapter == "custom" and adapter_cfg is None:
                raise NWUError(EXIT_USAGE, "MISSING_CUSTOM_ADAPTER_CONFIG", "custom adapter requires --adapter-config <file.json>")

            src_clean = assert_no_junction_escape(batch_dir / "SOURCE_CLEAN.txt", batch_dir)
            if not src_clean.is_file():
                raise NWUError(EXIT_GATE_BLOCKED, "SOURCE_CLEAN_MISSING", f"Missing verified SOURCE_CLEAN.txt in {batch_dir}")
            live_src_sha = sha256_file(src_clean)
            if not bs.get("source_clean_sha") or bs["source_clean_sha"] != live_src_sha:
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "W2_SOURCE_CLEAN_NOT_W1_VERIFIED",
                    "SOURCE_CLEAN.txt must match W1-pinned source_clean_sha before projecting W2 delivery",
                )

            master_path = novel_dir / "MASTER_GLOSSARY.json"
            master_doc = read_json_file(master_path, exit_on_bad_json=EXIT_USAGE)
            live_master_sha = sha256_file(master_path)
            mg_errs = vs.validate_json_schema(master_doc, vs.load_schema(schemas_dir(workspace), "MASTER_GLOSSARY.schema.json"))
            if mg_errs:
                raise NWUError(EXIT_GATE_BLOCKED, "W2_MASTER_GLOSSARY_INVALID", mg_errs[0], {"errors": mg_errs})

            style_src = style_override or assert_no_junction_escape(novel_dir / "CANON_STYLE.md", novel_dir)
            style_text = read_bytes_strict(style_src).decode("utf-8", errors="strict")

            deliveries_dir.mkdir(parents=True, exist_ok=True)
            out_dir_path.parent.mkdir(parents=True, exist_ok=True)
            assert_no_junction_escape(out_dir_path.parent, deliveries_dir)
            if out_dir_path.exists() or out_dir_path.is_symlink():
                assert_no_junction_escape(out_dir_path, deliveries_dir)
                if not out_dir_path.is_dir():
                    raise NWUError(EXIT_CONFLICT, "OUT_DIR_NOT_A_DIRECTORY", f"Delivery path is not a directory: {out_dir_path}")
                if any(out_dir_path.iterdir()):
                    raise NWUError(EXIT_CONFLICT, "DELIVERY_DIR_NOT_EMPTY", f"Delivery output directory must be empty: {out_dir_path}")

            stage_dir = deliveries_dir / f".stage_proj_{out_dir_path.name}_{os.getpid()}_{uuid.uuid4().hex[:8]}"
            stage_dir.mkdir(parents=True, exist_ok=False)
            try:
                adapter.serialize_delivery(
                    out_dir=stage_dir,
                    source_clean_path=src_clean,
                    master_glossary=master_doc,
                    novel_profile=profile,
                    style_text=style_text,
                    batch_id=bs["batch_id"],
                    adapter_config=adapter_cfg,
                )
                declared = adapter.expected_delivery_files(stage_dir)
                file_shas: dict[str, str] = {}
                for fname in declared:
                    fp = assert_no_junction_escape(stage_dir / fname, stage_dir)
                    if fp.is_symlink() or not fp.is_file():
                        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Invalid projected file: {fname!r}")
                    file_shas[fname] = sha256_file(fp)
                if out_dir_path.exists():
                    out_dir_path.rmdir()
                atomic_replace(stage_dir, out_dir_path)
                _fsync_dir(out_dir_path.parent)
            except Exception:
                shutil.rmtree(stage_dir, ignore_errors=True)
                raise

            gui_note = (
                "LIVE_VERIFIED_G5B"
                if eff_adapter == "tbl"
                else ("INTERNAL_LANE_B" if eff_adapter == "agent_direct" else "UNTESTED (file-contract verified only)")
            )
            return {
                "status": "OK",
                "operation": "integrity.project-w2-delivery",
                "novel_id": bs["novel_id"],
                "batch_id": bs["batch_id"],
                "adapter_id": eff_adapter,
                "lane_generation": int(bs.get("w3_lane_generation") or 1),
                "out_dir": str(out_dir_path),
                "source_clean_sha": live_src_sha,
                "master_sha256": live_master_sha,
                "file_shas": file_shas,
                "external_gui_status": gui_note,
            }


def _verify_w2_adapter_delivery_impl(workspace: Path, args: Any, eff_adapter: str) -> dict[str, Any]:
    """Verify an in-place adapter-projected delivery directory under deliveries/ using shared semantic checks."""
    from workflow.adapters import load_adapter

    with helper_system_lease(workspace, "integrity:verify-w2-delivery"):
        novel_dir = get_novel_dir(workspace, args.novel)
        batch_dir = get_batch_dir(workspace, args.novel, args.batch, must_exist=False)
        decisions_path = check_input_path(args.w2_decisions, workspace, novel_id=args.novel)
        deliveries_dir = batch_dir / "deliveries"
        if deliveries_dir.exists() or deliveries_dir.is_symlink():
            deliveries_dir = assert_no_junction_escape(deliveries_dir, batch_dir)
        out_dir_path = check_output_path(
            args.out_dir,
            deliveries_dir,
            workspace,
            novel_id=args.novel,
            input_paths=[decisions_path],
            allow_dir_root=False,
        )
        out_zip_path: Path | None = None
        if getattr(args, "out_zip", None):
            out_zip_path = check_output_path(args.out_zip, deliveries_dir, workspace, novel_id=args.novel, input_paths=[decisions_path])
            if out_zip_path.exists() or out_zip_path.is_symlink():
                assert_no_junction_escape(out_zip_path, deliveries_dir)
                raise NWUError(EXIT_CONFLICT, "DELIVERY_ZIP_ALREADY_EXISTS", f"Optional ZIP already exists: {out_zip_path}")
            if paths_equal(out_zip_path, out_dir_path) or is_within(out_zip_path, out_dir_path):
                raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", "Optional ZIP cannot alias or reside inside delivery folder")
        receipt_path = check_output_path(args.delivery_receipt, deliveries_dir, workspace, novel_id=args.novel, input_paths=[decisions_path])
        if paths_equal(receipt_path, out_dir_path) or is_within(receipt_path, out_dir_path):
            raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", "Delivery receipt cannot alias or reside inside delivery folder")
        if out_zip_path is not None and paths_equal(receipt_path, out_zip_path):
            raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", "Delivery receipt cannot alias optional ZIP")

        with novel_commit_lock(novel_dir):
            if not batch_dir.is_dir():
                raise NWUError(EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
            if not out_dir_path.is_dir() or out_dir_path.is_symlink():
                raise NWUError(EXIT_IO, "DELIVERY_DIR_MISSING", f"Adapter delivery directory not found: {out_dir_path}")
            out_dir_path = assert_no_junction_escape(out_dir_path, deliveries_dir)

            profile = load_novel_profile(workspace, novel_dir)
            bs = load_batch_state(workspace, batch_dir)
            if bs.get("raw0_sha") is not None:
                raise NWUError(EXIT_CONFLICT, "W2_ARTIFACTS_MUTATED_AFTER_RAW0", "Cannot re-verify adapter W2 delivery after RAW0 is bound")
            receipt = read_json_file(receipt_path, exit_on_bad_json=EXIT_USAGE)
            decisions = read_json_file(decisions_path, exit_on_bad_json=EXIT_USAGE)
            if not isinstance(receipt, dict) or not isinstance(decisions, dict):
                raise NWUError(EXIT_USAGE, "INVALID_DELIVERY_INPUT", "Delivery receipt and w2_decisions must be JSON objects")

            master_path = novel_dir / "MASTER_GLOSSARY.json"
            master_doc = read_json_file(master_path, exit_on_bad_json=EXIT_USAGE)
            live_master_sha = sha256_file(master_path)
            active_gen = int(bs.get("w3_lane_generation") or 1)

            violations: list[str] = []
            mg_errs = vs.validate_json_schema(master_doc, vs.load_schema(schemas_dir(workspace), "MASTER_GLOSSARY.schema.json"))
            if mg_errs:
                violations.append(f"W2_MASTER_GLOSSARY_INVALID:{mg_errs[0]}")
            if receipt.get("novel_id") != bs["novel_id"]:
                violations.append(f"W2_RECEIPT_NOVEL_MISMATCH:{receipt.get('novel_id')}!={bs['novel_id']}")
            if receipt.get("edition_id") != bs["edition_id"]:
                violations.append(f"W2_RECEIPT_EDITION_MISMATCH:{receipt.get('edition_id')}!={bs['edition_id']}")
            if receipt.get("batch_id") != bs["batch_id"]:
                violations.append(f"W2_RECEIPT_BATCH_MISMATCH:{receipt.get('batch_id')}!={bs['batch_id']}")
            del_id = receipt.get("delivery_id")
            if not isinstance(del_id, str) or not vs.is_safe_id(del_id):
                violations.append(f"W2_RECEIPT_MISSING_OR_INVALID_DELIVERY_ID:{del_id!r}")
            if receipt.get("lineage_proven") is not True:
                violations.append("W2_RECEIPT_LINEAGE_NOT_PROVEN")
            if receipt.get("master_sha256") != live_master_sha:
                violations.append(f"W2_RECEIPT_MASTER_SHA_MISMATCH:receipt={receipt.get('master_sha256')}:live={live_master_sha}")
            if receipt.get("lane_generation") is not None and int(receipt["lane_generation"]) != active_gen:
                raise NWUError(
                    EXIT_CONFLICT,
                    "STALE_LANE_GENERATION",
                    f"delivery_receipt lane_generation {receipt.get('lane_generation')} != active w3_lane_generation {active_gen}",
                )
            w1_pinned_src_sha = bs.get("source_clean_sha")
            if not w1_pinned_src_sha:
                violations.append("W2_SOURCE_CLEAN_NOT_W1_VERIFIED:source_clean_sha_unpinned")

            try:
                adapter = load_adapter(eff_adapter)
            except ValueError as exc:
                raise NWUError(EXIT_USAGE, "UNKNOWN_ADAPTER", str(exc)) from exc

            # Guard fixed custom manifest path before adapter inspects delivery directory
            manifest_cand = out_dir_path / "custom_adapter_manifest.json"
            if manifest_cand.exists() or manifest_cand.is_symlink():
                assert_no_junction_escape(manifest_cand, out_dir_path)

            # Verify no declared file is a symlink/junction and snapshot pre-verify SHAs to prevent TOCTOU
            try:
                declared_pre = adapter.expected_delivery_files(out_dir_path)
            except ValueError as exc:
                raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", str(exc)) from exc
            pre_shas: dict[str, str] = {}
            for fname in declared_pre:
                cand = out_dir_path / fname
                if cand.exists() or cand.is_symlink():
                    assert_no_junction_escape(cand, out_dir_path)
                if cand.is_file() and not cand.is_symlink():
                    pre_shas[fname] = sha256_bytes(read_bytes_strict(cand))

            approved_bc, branch_c_shorts = _extract_w2_decisions(decisions)
            w2_dec_for_adapter = dict(decisions) if isinstance(decisions, dict) else {}
            if branch_c_shorts:
                w2_dec_for_adapter["branch_c_short_forms"] = sorted(
                    set(w2_dec_for_adapter.get("branch_c_short_forms") or []) | set(branch_c_shorts)
                )
            adapter_errs = adapter.verify_delivery(
                delivery_dir=out_dir_path,
                master_glossary=master_doc,
                novel_profile=profile,
                w2_decisions=w2_dec_for_adapter or None,
                expected_source_sha=w1_pinned_src_sha,
            )
            violations.extend(adapter_errs)

            # Enforce NWU 4-field W4 watchlist completeness against --w2-decisions
            receipt_has_watchlist = "w4_watchlist" in receipt and receipt["w4_watchlist"] is not None
            if receipt_has_watchlist:
                violations.extend(_validate_watchlist_entries(receipt["w4_watchlist"], "delivery_receipt.w4_watchlist"))
                effective_watchlist = [x for x in receipt["w4_watchlist"] if isinstance(x, dict)] if isinstance(receipt["w4_watchlist"], list) else []
            else:
                effective_watchlist = [x for x in bs.get("w4_watchlist", []) if isinstance(x, dict)]
            wl_pairs = {
                (str(item.get("term_cn", "")), str(item.get("branch", "")))
                for item in effective_watchlist
                if set(item.keys()) == WATCHLIST_REQUIRED_KEYS
            }
            for term_cn, branch in approved_bc:
                if (term_cn, branch) not in wl_pairs:
                    violations.append(f"W2_WATCHLIST_MISSING_APPROVED_TERM:{branch}:{term_cn}")

            if violations:
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "W2_DELIVERY_GATE_BLOCKED",
                    f"Gate W2 ({eff_adapter}) verification failed with {len(violations)} violation(s)",
                    {"violations": violations, "adapter_id": eff_adapter},
                )

            declared = adapter.expected_delivery_files(out_dir_path)
            file_bytes: dict[str, bytes] = {}
            file_shas: dict[str, str] = {}
            delivered_files: dict[str, dict[str, Any]] = {}
            for fname in declared:
                fp = assert_no_junction_escape(out_dir_path / fname, out_dir_path)
                if fp.is_symlink() or not fp.is_file():
                    raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Invalid delivery file: {fname!r}")
                raw_b = read_bytes_strict(fp)
                fsha = sha256_bytes(raw_b)
                file_bytes[fname] = raw_b
                file_shas[fname] = fsha
                delivered_files[fname] = {"path": str(fp), "sha256": fsha, "bytes": len(raw_b)}
            if declared != declared_pre or file_shas != pre_shas:
                raise NWUError(
                    EXIT_CONFLICT,
                    "DELIVERY_CONCURRENT_MODIFICATION",
                    "Delivery files changed on disk during W2 verification; re-run verify-w2-delivery after edits finish.",
                )

            prim_glossary = adapter.primary_glossary_filename(out_dir_path)
            prim_style = adapter.primary_style_filename(out_dir_path)
            src_sha = file_shas["SOURCE_CLEAN.txt"]
            gloss_sha = file_shas[prim_glossary]
            style_sha = file_shas[prim_style]

            zip_sha: str | None = None
            if out_zip_path is not None:
                zbuf = io.BytesIO()
                with zipfile.ZipFile(zbuf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
                    for fname in sorted(declared):
                        zf.writestr(fname, file_bytes[fname])
                out_zip_path.parent.mkdir(parents=True, exist_ok=True)
                assert_no_junction_escape(out_zip_path.parent, deliveries_dir)
                staged_zip = out_zip_path.parent / f".{out_zip_path.name}.stage.{os.getpid()}.{uuid.uuid4().hex[:8]}"
                try:
                    zip_sha = atomic_write_bytes(staged_zip, zbuf.getvalue(), verify_readback=True)
                    try:
                        os.link(staged_zip, out_zip_path)
                    except FileExistsError as exc:
                        raise NWUError(EXIT_CONFLICT, "DELIVERY_ZIP_ALREADY_EXISTS", f"Optional ZIP already exists: {out_zip_path}") from exc
                finally:
                    with contextlib.suppress(OSError):
                        staged_zip.unlink()
                _fsync_dir(out_zip_path.parent)

            updated_receipt = dict(receipt)
            updated_receipt["adapter_id"] = eff_adapter
            updated_receipt["lane_generation"] = active_gen
            updated_receipt["source_clean_sha"] = src_sha
            updated_receipt["batch_glossary_sha"] = gloss_sha
            updated_receipt["style_yaml_sha"] = style_sha
            updated_receipt["style_projection_filename"] = prim_style
            updated_receipt["style_projection_sha"] = style_sha
            updated_receipt["file_shas"] = file_shas
            updated_receipt["delivery_dir"] = str(out_dir_path)
            updated_receipt["delivery_dir_relpath"] = out_dir_path.relative_to(resolve_real(batch_dir)).as_posix()
            updated_receipt["delivered_files"] = delivered_files
            updated_receipt["verified_pass"] = True
            updated_receipt["verified_at"] = utc_now_iso()
            if zip_sha is not None:
                updated_receipt["zip_sha256"] = zip_sha
            else:
                updated_receipt.pop("zip_sha256", None)

            updated_bs = dict(bs)
            updated_bs["w3_adapter"] = eff_adapter
            updated_bs["source_clean_sha"] = src_sha
            updated_bs["batch_glossary_sha"] = gloss_sha
            updated_bs["master_sha256"] = live_master_sha
            updated_bs["lineage_proven"] = True
            updated_bs["delivery_id"] = del_id
            updated_bs["style_yaml_sha"] = style_sha
            updated_bs["style_projection_filename"] = prim_style
            updated_bs["style_projection_sha"] = style_sha
            if receipt_has_watchlist and isinstance(receipt["w4_watchlist"], list):
                updated_bs["w4_watchlist"] = receipt["w4_watchlist"]
            flags = dict(updated_bs["lifecycle_flags"])
            flags["file_ready"] = True
            flags["batch_effective"] = True
            updated_bs["lifecycle_flags"] = flags
            if updated_bs.get("stage") in {"W1", "W2"}:
                updated_bs["stage"] = "W3_DIRECT" if eff_adapter == "agent_direct" else "W2"
                updated_bs["current_gate"] = "W3_DIRECT_READY" if eff_adapter == "agent_direct" else "W2_DELIVERY_VERIFIED"
            updated_bs["updated_at"] = utc_now_iso()

            bs_schema = vs.load_schema(schemas_dir(workspace), "BATCH_STATE.schema.json")
            bs_errs = vs.validate_json_schema(updated_bs, bs_schema) + vs.validate_batch_state_invariants(updated_bs, live_master_sha=live_master_sha)
            if bs_errs:
                raise NWUError(EXIT_USAGE, "INVALID_BATCH_STATE", f"Updated BATCH_STATE.json invalid: {bs_errs[0]}", {"errors": bs_errs})

            tx = execute_write_ahead_transaction(
                novel_dir,
                batch_dir / "history",
                operation="verify_w2_delivery",
                batch_id=updated_bs["batch_id"],
                targets=[
                    (receipt_path, dump_json_bytes(updated_receipt)),
                    (batch_dir / "BATCH_STATE.json", dump_json_bytes(updated_bs)),
                ],
            )
            gui_note = (
                "LIVE_VERIFIED_G5B"
                if eff_adapter == "tbl"
                else ("INTERNAL_LANE_B" if eff_adapter == "agent_direct" else "UNTESTED (file-contract verified only)")
            )
            res: dict[str, Any] = {
                "status": "PASS",
                "gate": "W2_DELIVERY",
                "adapter_id": eff_adapter,
                "lane_generation": active_gen,
                "novel_id": updated_bs["novel_id"],
                "batch_id": updated_bs["batch_id"],
                "edition_id": updated_bs["edition_id"],
                "member_shas": file_shas,
                "master_sha256": live_master_sha,
                "lineage_proven": True,
                "verified_pass": True,
                "lifecycle_flags": updated_bs["lifecycle_flags"],
                "delivery_dir": str(out_dir_path),
                "delivered_files": delivered_files,
                "external_gui_status": gui_note,
                "transaction": tx,
            }
            if zip_sha is not None:
                res["zip_sha256"] = zip_sha
            return res


def cmd_verify_w2_zip(workspace: Path, args: Any) -> dict[str, Any]:
    return _verify_w2_delivery_impl(workspace, args, require_zip=True)


def cmd_verify_w2_delivery(workspace: Path, args: Any) -> dict[str, Any]:
    explicit_adapter = getattr(args, "adapter", None)
    eff_adapter = explicit_adapter
    batch_dir = get_batch_dir(workspace, args.novel, args.batch, must_exist=False)
    if eff_adapter is None and (batch_dir / "BATCH_STATE.json").is_file():
        with contextlib.suppress(Exception):
            bs_peek = read_json_file(batch_dir / "BATCH_STATE.json", exit_on_bad_json=EXIT_USAGE)
            if isinstance(bs_peek, dict) and isinstance(bs_peek.get("w3_adapter"), str):
                eff_adapter = bs_peek["w3_adapter"]
    eff_adapter = eff_adapter or "tbl"
    out_cand = Path(args.out_dir)
    if not out_cand.is_absolute():
        out_cand = workspace / out_cand
    out_is_real_dir = not out_cand.is_symlink() and out_cand.is_dir()
    use_adapter_inplace = (
        eff_adapter in {"ainiee", "linguagacha", "galtransl", "generic_csv_md", "custom"}
        or (eff_adapter == "agent_direct" and out_is_real_dir and not (out_cand / "lane_b_contract.json").is_symlink() and (out_cand / "lane_b_contract.json").is_file())
        or (explicit_adapter == "tbl" and out_is_real_dir and any(out_cand.iterdir()))
    )
    if use_adapter_inplace:
        return _verify_w2_adapter_delivery_impl(workspace, args, eff_adapter)
    return _verify_w2_delivery_impl(workspace, args, require_zip=False)


def cmd_intake_raw0(workspace: Path, args: Any) -> dict[str, Any]:
    with helper_system_lease(workspace, "integrity:intake-raw0"):
        validate_identifier(args.delivery_id, "--delivery-id")
        novel_dir = get_novel_dir(workspace, args.novel)
        batch_dir = get_batch_dir(workspace, args.novel, args.batch, must_exist=False)
        raw0_src = check_input_path(args.raw0, workspace, novel_id=args.novel)

        with novel_commit_lock(novel_dir):
            if not batch_dir.is_dir():
                raise NWUError(EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
            profile = load_novel_profile(workspace, novel_dir)
            ab_doc = load_active_batches(workspace, novel_dir)
            bs = load_batch_state(workspace, batch_dir)
            if (
                bs.get("stage") == "CLOSED"
                or bs.get("current_gate") in {"CLOSED", "ABANDONED"}
                or not any(isinstance(s, dict) and s.get("batch_id") == args.batch for s in ab_doc.get("active_batches", []))
            ):
                raise NWUError(
                    EXIT_CONFLICT,
                    "BATCH_NOT_ACTIVE",
                    f"Batch {args.batch} is closed, abandoned, or not active in ACTIVE_BATCHES.json",
                )

            # Resolve --delivery-id against verified PASS W2 delivery receipt in batches/<id>/deliveries/
            deliveries_dir = batch_dir / "deliveries"
            if deliveries_dir.exists() or deliveries_dir.is_symlink():
                deliveries_dir = assert_no_junction_escape(deliveries_dir, batch_dir)
            matched_receipt: dict[str, Any] | None = None
            matched_receipt_path: Path | None = None
            found_unverified = False
            if deliveries_dir.is_dir():
                for cand in sorted(deliveries_dir.glob("*.json")):
                    cand_real = assert_no_junction_escape(cand, deliveries_dir)
                    try:
                        doc = strict_json_loads(cand_real.read_bytes().decode("utf-8"))
                    except Exception:
                        continue
                    if not isinstance(doc, dict):
                        continue
                    if (
                        doc.get("delivery_id") == args.delivery_id
                        and doc.get("novel_id") == bs["novel_id"]
                        and doc.get("edition_id") == bs["edition_id"]
                        and doc.get("batch_id") == bs["batch_id"]
                    ):
                        if doc.get("verified_pass") is True:
                            matched_receipt = doc
                            matched_receipt_path = cand_real
                            break
                        found_unverified = True

            if matched_receipt is None:
                if found_unverified:
                    raise NWUError(
                        EXIT_GATE_BLOCKED,
                        "W4_DELIVERY_NOT_VERIFIED",
                        f"Delivery receipt for delivery_id={args.delivery_id!r} has not passed W2 verification (verify-w2-delivery / verify-w2-zip)",
                    )
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "W4_DELIVERY_RECEIPT_MISSING",
                    f"No verified W2 delivery receipt found in {deliveries_dir} matching "
                    f"({args.delivery_id}, {bs['novel_id']}, {bs['edition_id']}, {bs['batch_id']})",
                )

            # Check sibling verified deliveries in batch_dir/deliveries to catch mismatched delivery_id in RAW0 filename
            sibling_ids: list[str] = []
            if deliveries_dir.is_dir():
                for cand in sorted(deliveries_dir.glob("*.json")):
                    cand_real = assert_no_junction_escape(cand, deliveries_dir)
                    try:
                        sdoc = strict_json_loads(cand_real.read_bytes().decode("utf-8"))
                    except Exception:
                        continue
                    if (
                        isinstance(sdoc, dict)
                        and sdoc.get("verified_pass") is True
                        and isinstance(sdoc.get("delivery_id"), str)
                        and sdoc["delivery_id"] != args.delivery_id
                    ):
                        sibling_ids.append(sdoc["delivery_id"])
            raw0_name_cf = raw0_src.name.casefold()
            for sib_id in sibling_ids:
                if re.search(rf"(?<![A-Za-z0-9]){re.escape(sib_id.casefold())}(?![A-Za-z0-9])", raw0_name_cf):
                    raise NWUError(
                        EXIT_CONFLICT,
                        "RAW0_DELIVERY_ID_FILENAME_CONFLICT",
                        f"RAW0 filename {raw0_src.name!r} references sibling verified delivery {sib_id!r}, not --delivery-id {args.delivery_id!r}",
                        {"raw0_name": raw0_src.name, "sibling_delivery_id": sib_id, "requested_delivery_id": args.delivery_id},
                    )

            # Verify receipt carries required pinned SHAs and proven lineage
            for req_sha_key in ("source_clean_sha", "batch_glossary_sha", "style_yaml_sha", "master_sha256"):
                val = matched_receipt.get(req_sha_key)
                if not isinstance(val, str) or not HEX64_RE.match(val):
                    raise NWUError(
                        EXIT_GATE_BLOCKED,
                        "W4_DELIVERY_RECEIPT_INCOMPLETE",
                        f"Verified delivery receipt missing valid {req_sha_key}",
                    )
            if matched_receipt.get("lineage_proven") is not True:
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "W4_DELIVERY_LINEAGE_NOT_PROVEN",
                    "Delivery receipt must have lineage_proven=true",
                )

            # Read --raw0 ONCE strictly as UTF-8 with zero U+FFFD (exit 6 on IO/decode error)
            raw0_bytes = read_bytes_strict(raw0_src)
            try:
                raw0_text = raw0_bytes.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                raise NWUError(EXIT_IO, "UTF8_DECODE_ERROR", f"Invalid UTF-8 in {raw0_src}: {exc}") from exc
            if "\ufffd" in raw0_text:
                raise NWUError(EXIT_IO, "REPLACEMENT_CHAR_ERROR", f"Replacement character U+FFFD found in {raw0_src}")
            raw0_sha = sha256_bytes(raw0_bytes)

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
                if sl.chapter_num in title_only_chs:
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

            # Verify pinned W2 delivery artifacts on disk still match verified delivery receipt (exit 5 on drift)
            rcpt_adapter_chk = matched_receipt.get("adapter_id")
            if isinstance(rcpt_adapter_chk, str) and isinstance(matched_receipt.get("file_shas"), dict) and (matched_receipt.get("delivery_dir_relpath") or matched_receipt.get("delivery_dir")):
                sc_disk_p = batch_dir / "SOURCE_CLEAN.txt"
                if not sc_disk_p.is_file():
                    raise NWUError(EXIT_IO, "FILE_READ_ERROR", f"SOURCE_CLEAN.txt missing in batch: {sc_disk_p}")
                live_sc = sha256_file(sc_disk_p)
                if live_sc != matched_receipt["source_clean_sha"]:
                    raise NWUError(
                        EXIT_CONFLICT,
                        "SOURCE_CLEAN_MUTATED",
                        f"SOURCE_CLEAN.txt on disk ({live_sc}) does not match verified delivery receipt ({matched_receipt['source_clean_sha']})",
                    )
                rel_d = matched_receipt.get("delivery_dir_relpath")
                if isinstance(rel_d, str) and vs.is_safe_relative_path(rel_d):
                    ddir_cand = batch_dir / rel_d
                else:
                    ddir_cand = Path(str(matched_receipt["delivery_dir"]))
                ddir_p = assert_no_junction_escape(ddir_cand, deliveries_dir)
                if not ddir_p.is_dir():
                    raise NWUError(EXIT_IO, "FILE_READ_ERROR", f"Verified adapter delivery directory missing: {ddir_p}")
                for dname, dsha_exp in matched_receipt["file_shas"].items():
                    dfp = assert_no_junction_escape(ddir_p / str(dname), ddir_p)
                    if not dfp.is_file() or dfp.is_symlink():
                        raise NWUError(EXIT_IO, "FILE_READ_ERROR", f"Verified adapter delivery file missing: {dfp}")
                    live_dsha = sha256_file(dfp)
                    if live_dsha != dsha_exp:
                        raise NWUError(
                            EXIT_CONFLICT,
                            "W2_DELIVERY_FILE_MUTATED",
                            f"Adapter delivery file {dname!r} ({live_dsha}) drifted from verified receipt ({dsha_exp})",
                        )
            else:
                for fname, rcpt_key, err_code in (
                    ("SOURCE_CLEAN.txt", "source_clean_sha", "SOURCE_CLEAN_MUTATED"),
                    ("BATCH_GLOSSARY.json", "batch_glossary_sha", "BATCH_GLOSSARY_MUTATED"),
                    ("STYLE.yaml", "style_yaml_sha", "STYLE_YAML_MUTATED"),
                ):
                    fpath = batch_dir / fname
                    if not fpath.is_file():
                        raise NWUError(EXIT_IO, "FILE_READ_ERROR", f"{fname} missing in batch: {fpath}")
                    live_fsha = sha256_file(fpath)
                    if live_fsha != matched_receipt[rcpt_key]:
                        raise NWUError(
                            EXIT_CONFLICT,
                            err_code,
                            f"{fname} on disk ({live_fsha}) does not match verified delivery receipt ({matched_receipt[rcpt_key]})",
                        )

            # Idempotent retry check
            raw0_dest = batch_dir / "RAW0.txt"
            reader_dest = batch_dir / "Reader_CURRENT.txt"
            if bs.get("raw0_sha") is not None or raw0_dest.is_file():
                disk_raw0_sha = sha256_file(raw0_dest) if raw0_dest.is_file() else None
                if (
                    bs.get("raw0_sha") == raw0_sha
                    and bs.get("delivery_id") == args.delivery_id
                    and disk_raw0_sha == raw0_sha
                ):
                    return {
                        "status": "NOOP",
                        "gate": "W4_INTAKE",
                        "message": "RAW0 already bound with identical SHA-256 and delivery_id",
                        "novel_id": bs["novel_id"],
                        "batch_id": bs["batch_id"],
                        "delivery_id": args.delivery_id,
                        "raw0_sha": raw0_sha,
                    }
                raise NWUError(
                    EXIT_CONFLICT,
                    "RAW0_ALREADY_BOUND_CONFLICT",
                    "RAW0.txt is already bound with a different SHA-256 or delivery_id",
                    {
                        "existing_raw0_sha": bs.get("raw0_sha"),
                        "existing_delivery_id": bs.get("delivery_id"),
                        "incoming_raw0_sha": raw0_sha,
                        "incoming_delivery_id": args.delivery_id,
                    },
                )

            # Determine and enforce W3 lane origin & W4 entry criteria (Astra P1-1)
            req_origin = getattr(args, "origin", None)
            bs_lane = bs.get("w3_lane")
            if req_origin == "w3_direct" or (req_origin is None and bs_lane == "agent_direct"):
                if bs_lane != "agent_direct":
                    raise NWUError(
                        EXIT_CONFLICT,
                        "W3_ORIGIN_LANE_MISMATCH",
                        f"--origin w3_direct requires batch w3_lane='agent_direct' (got {bs_lane!r})",
                    )
                w3_chunks = bs.get("w3_chunks") or []
                live_lane_gen = int(bs.get("w3_lane_generation") or 1)
                if not w3_chunks or not all(
                    isinstance(c, dict)
                    and c.get("status") == "validated"
                    and c.get("lane_generation") == live_lane_gen
                    for c in w3_chunks
                ):
                    raise NWUError(
                        EXIT_GATE_BLOCKED,
                        "W3_CHUNKS_NOT_ALL_VALIDATED",
                        "Cannot intake w3_direct RAW0 until all W3_DIRECT chunks are validated and merged",
                    )
                pinned_merged_sha = bs.get("w3_merged_raw0_sha")
                if not isinstance(pinned_merged_sha, str) or raw0_sha != pinned_merged_sha:
                    raise NWUError(
                        EXIT_CONFLICT,
                        "W3_MERGED_RAW0_SHA_MISMATCH",
                        f"Lane B intake-raw0 requires the exact merged candidate from merge-w3-direct (expected {pinned_merged_sha!r}, got {raw0_sha})",
                    )
                live_chunks_fp = compute_w3_chunks_fingerprint(w3_chunks, live_lane_gen)
                pinned_chunks_fp = bs.get("w3_merged_chunks_fingerprint")
                if not isinstance(pinned_chunks_fp, str) or pinned_chunks_fp != live_chunks_fp:
                    raise NWUError(
                        EXIT_CONFLICT,
                        "W3_MERGED_CHUNKS_DRIFT",
                        "Validated W3_DIRECT chunks changed after merge-w3-direct; re-run integrity.py merge-w3-direct before intake-raw0",
                        {"pinned_fingerprint": pinned_chunks_fp, "live_fingerprint": live_chunks_fp},
                    )
                effective_origin = "w3_direct"
            else:
                if req_origin in {"external_tbl", "external_adapter"} and bs_lane == "agent_direct":
                    raise NWUError(
                        EXIT_CONFLICT,
                        "W3_ORIGIN_LANE_MISMATCH",
                        "Batch w3_lane is 'agent_direct'; call batch.py switch-w3-lane before Lane A intake",
                    )
                rcpt_adapter = matched_receipt.get("adapter_id")
                bs_adapter = bs.get("w3_adapter")
                if isinstance(rcpt_adapter, str) and rcpt_adapter != "tbl" and isinstance(bs_adapter, str) and rcpt_adapter != bs_adapter:
                    raise NWUError(
                        EXIT_CONFLICT,
                        "W3_ADAPTER_RECEIPT_MISMATCH",
                        f"Delivery receipt adapter_id={rcpt_adapter!r} does not match active batch w3_adapter={bs_adapter!r}",
                    )
                rcpt_gen = matched_receipt.get("lane_generation")
                live_lane_gen_ext = int(bs.get("w3_lane_generation") or 1)
                if rcpt_gen is not None and isinstance(rcpt_adapter, str) and rcpt_adapter != "tbl" and int(rcpt_gen) != live_lane_gen_ext:
                    raise NWUError(
                        EXIT_CONFLICT,
                        "STALE_LANE_GENERATION",
                        f"Delivery receipt lane_generation={rcpt_gen} != active w3_lane_generation={live_lane_gen_ext}",
                    )
                if req_origin == "external_adapter" or (req_origin is None and bs_lane == "external_adapter"):
                    effective_origin = "external_adapter"
                else:
                    effective_origin = "external_tbl"

            # Update BATCH_STATE.json and write RAW0.txt + Reader_CURRENT.txt transactionally
            updated_bs = dict(bs)
            updated_bs["raw0_sha"] = raw0_sha
            updated_bs["reader_current_sha"] = raw0_sha
            updated_bs["raw0_origin"] = effective_origin
            updated_bs["delivery_id"] = args.delivery_id
            updated_bs["style_yaml_sha"] = matched_receipt["style_yaml_sha"]
            updated_bs["style_yaml_sha_at_raw0"] = matched_receipt["style_yaml_sha"]
            if isinstance(matched_receipt.get("style_projection_filename"), str):
                updated_bs["style_projection_filename"] = matched_receipt["style_projection_filename"]
            if isinstance(matched_receipt.get("style_projection_sha"), str):
                updated_bs["style_projection_sha"] = matched_receipt["style_projection_sha"]
            updated_bs["source_clean_sha"] = matched_receipt["source_clean_sha"]
            updated_bs["batch_glossary_sha"] = matched_receipt["batch_glossary_sha"]
            updated_bs["master_sha256"] = matched_receipt["master_sha256"]
            updated_bs["lineage_proven"] = True
            updated_bs["stage"] = "W4"
            updated_bs["current_gate"] = "W4_INTAKE_DONE"
            if effective_origin == "w3_direct":
                lflags = dict(updated_bs["lifecycle_flags"])
                lflags["gui_imported"] = False
                updated_bs["lifecycle_flags"] = lflags
                trans_sessions = list(updated_bs.get("w3_translator_sessions") or [])
                live_gen_in = int(updated_bs.get("w3_lane_generation") or 1)
                for w3c in updated_bs.get("w3_chunks") or []:
                    if not isinstance(w3c, dict):
                        continue
                    if isinstance(w3c.get("worker_session_ref"), str) and w3c["worker_session_ref"].strip():
                        wref = w3c["worker_session_ref"].strip()
                        if wref not in trans_sessions:
                            trans_sessions.append(wref)
                    c_sess = extract_valid_chunk_translator_sessions(w3c, expected_lane_gen=live_gen_in)
                    for cs_item in c_sess:
                        if cs_item not in trans_sessions:
                            trans_sessions.append(cs_item)
                    if not c_sess:
                        raise NWUError(
                            EXIT_GATE_BLOCKED,
                            "W3_CHUNK_MISSING_TRANSLATOR_ATTRIBUTION",
                            f"Cannot intake w3_direct RAW0: chunk {w3c.get('chunk_id')} lacks valid per-attempt translator attribution matching (lane_generation, attempt_id, output_sha256)",
                        )
                if not trans_sessions:
                    raise NWUError(
                        EXIT_GATE_BLOCKED,
                        "W3_MISSING_TRANSLATOR_SESSION_PROVENANCE",
                        "Cannot intake w3_direct RAW0: BATCH_STATE.json has zero recorded w3_translator_sessions",
                    )
                updated_bs["w3_translator_sessions"] = trans_sessions
                req_sess = getattr(args, "session", None)
                if isinstance(req_sess, str) and req_sess.strip() in trans_sessions:
                    updated_bs["w3_contamination_flag"] = "CONTAMINATED"
            chapters_map = {k: dict(v) for k, v in updated_bs["chapters"].items()}
            for ch in expected_active:
                ch_key = str(ch)
                if ch_key in chapters_map:
                    chapters_map[ch_key]["input_sha256"] = raw0_sha
            updated_bs["chapters"] = chapters_map
            updated_bs["updated_at"] = utc_now_iso()

            bs_schema = vs.load_schema(schemas_dir(workspace), "BATCH_STATE.schema.json")
            bs_errs = vs.validate_json_schema(updated_bs, bs_schema)
            bs_errs.extend(vs.validate_batch_state_invariants(updated_bs))
            if bs_errs:
                raise NWUError(
                    EXIT_USAGE,
                    "INVALID_BATCH_STATE",
                    f"Updated BATCH_STATE.json invalid: {bs_errs[0]}",
                    {"errors": bs_errs},
                )

            tx = execute_write_ahead_transaction(
                novel_dir,
                batch_dir / "history",
                operation="intake_raw0",
                batch_id=updated_bs["batch_id"],
                targets=[
                    (raw0_dest, raw0_bytes),
                    (reader_dest, raw0_bytes),
                    (batch_dir / "BATCH_STATE.json", dump_json_bytes(updated_bs)),
                ],
            )

            return {
                "status": "PASS",
                "gate": "W4_INTAKE",
                "novel_id": updated_bs["novel_id"],
                "batch_id": updated_bs["batch_id"],
                "edition_id": updated_bs["edition_id"],
                "delivery_id": args.delivery_id,
                "delivery_receipt": str(matched_receipt_path),
                "raw0_sha": raw0_sha,
                "raw0_origin": effective_origin,
                "gui_imported": updated_bs["lifecycle_flags"]["gui_imported"],
                "w3_contamination_flag": updated_bs.get("w3_contamination_flag", "CLEAN"),
                "reader_current_sha": raw0_sha,
                "style_yaml_sha_at_raw0": matched_receipt["style_yaml_sha"],
                "chapters_parsed": parsed_nums,
                "language_metrics": lang,
                "transaction": tx,
            }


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


def _validate_newterms_tsv_bytes(
    raw_bytes: bytes,
    mg_doc: dict[str, Any],
) -> tuple[list[dict[str, str]], list[str]]:
    """Parse and validate 3-column newterms_<chunk_id>.tsv strictly from already-read bytes (zero TOCTOU)."""
    errors: list[str] = []
    items: list[dict[str, str]] = []
    try:
        text = raw_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        return [], [f"NEWTERMS_INVALID_UTF8:{exc}"]
    ceo_locked: dict[str, str] = {}
    for t in mg_doc.get("terms", []):
        if isinstance(t, dict) and t.get("target_lock") == "ceo_lock" and t.get("target"):
            for v in (t.get("source"), *(t.get("source_variants") or [])):
                if isinstance(v, str) and v.strip():
                    ceo_locked[v.strip()] = str(t["target"]).strip()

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
        if src in ceo_locked and ceo_locked[src] != tgt:
            errors.append(f"NEWTERMS_CEO_LOCK_CONFLICT:L{idx}:{src}:locked={ceo_locked[src]}:got={tgt}")
        if src in seen_src and seen_src[src] != tgt:
            errors.append(f"NEWTERMS_INTERNAL_CONFLICT:L{idx}:{src}:{seen_src[src]}_vs_{tgt}")
        seen_src[src] = tgt
        items.append({"source": src, "target": tgt, "category": cat})
    return items, errors


def cmd_validate_w3_chunk(workspace: Path, args: Any) -> dict[str, Any]:
    """Calibrated zh->vi deterministic gate for W3_DIRECT chunk outputs (ratio, headings, 0 CJK, repetition, newterms)."""
    check_only = bool(getattr(args, "check_only", False))
    lease_cm = contextlib.nullcontext() if check_only else helper_system_lease(workspace, "integrity:validate-w3-chunk")
    with lease_cm:
        novel_id = validate_identifier(args.novel, "--novel")
        batch_id = validate_identifier(args.batch, "--batch")
        cid = str(args.chunk_id).strip()
        attempt_id = int(args.attempt_id)
        lane_gen = int(args.lane_generation)
        novel_dir = get_novel_dir(workspace, novel_id)
        batch_dir = get_batch_dir(workspace, novel_id, batch_id, must_exist=False)

        lock_cm = contextlib.nullcontext() if check_only else novel_commit_lock(novel_dir)
        with lock_cm:
            if not batch_dir.is_dir():
                raise NWUError(EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
            profile = load_novel_profile(workspace, novel_dir)
            ab_doc = load_active_batches(workspace, novel_dir)
            bs = load_batch_state(workspace, batch_dir)
            if (
                bs.get("stage") == "CLOSED"
                or bs.get("current_gate") in {"CLOSED", "ABANDONED"}
                or not any(isinstance(s, dict) and s.get("batch_id") == batch_id for s in ab_doc.get("active_batches", []))
            ):
                raise NWUError(EXIT_CONFLICT, "BATCH_NOT_ACTIVE", f"Batch {batch_id} is not active")
            if bs.get("raw0_sha") is not None or (batch_dir / "RAW0.txt").is_file():
                raise NWUError(EXIT_CONFLICT, "W3_ALREADY_BOUND_RAW0", f"RAW0 already bound for batch {batch_id}")
            if bs.get("w3_lane") != "agent_direct" or int(bs.get("w3_lane_generation") or 0) != lane_gen:
                raise NWUError(EXIT_CONFLICT, "STALE_ATTEMPT_REJECTED", f"Stale lane/generation {lane_gen} (live={bs.get('w3_lane_generation')})")

            chunks = [dict(c) for c in (bs.get("w3_chunks") or [])]
            tidx = next((i for i, c in enumerate(chunks) if c.get("chunk_id") == cid), None)
            if tidx is None:
                raise NWUError(EXIT_IO, "CHUNK_NOT_FOUND", f"Chunk {cid!r} not found")
            cobj = chunks[tidx]
            if cobj.get("attempt_id") != attempt_id or cobj.get("lane_generation") != lane_gen:
                raise NWUError(EXIT_CONFLICT, "STALE_ATTEMPT_REJECTED", f"Stale attempt_id={attempt_id} (live={cobj.get('attempt_id')})")

            out_rel = cobj.get("output_relpath")
            out_path = check_input_path(args.output, workspace, novel_id=novel_id) if getattr(args, "output", None) else (batch_dir / str(out_rel))
            out_real = assert_no_junction_escape(out_path, batch_dir / "staging")
            if not out_real.is_file():
                raise NWUError(EXIT_IO, "CHUNK_OUTPUT_MISSING", f"Chunk output file missing: {out_real}")

            src_rel = cobj.get("source_slice_relpath")
            if not isinstance(src_rel, str):
                raise NWUError(EXIT_IO, "CHUNK_SOURCE_SLICE_MISSING", f"Chunk {cid} missing source_slice_relpath")
            src_real = assert_no_junction_escape(batch_dir / src_rel, batch_dir / "staging")
            src_bytes = read_bytes_strict(src_real)
            if sha256_bytes(src_bytes) != cobj.get("source_slice_sha256"):
                raise NWUError(EXIT_CONFLICT, "CHUNK_SOURCE_SLICE_DRIFT", f"Source slice for {cid} drifted on disk")
            src_text = src_bytes.decode("utf-8", errors="strict")

            out_bytes = read_bytes_strict(out_real)
            try:
                out_text = out_bytes.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                raise NWUError(EXIT_IO, "INVALID_UTF8", f"Chunk output {out_real.name} is not valid UTF-8: {exc}") from exc
            if not out_text.strip():
                raise NWUError(EXIT_GATE_BLOCKED, "W3_CHUNK_EMPTY", f"Chunk output {out_real.name} is empty")
            out_sha = sha256_bytes(out_bytes)

            hard_errors: list[str] = []
            warnings: list[str] = []

            # 1. Heading check (normal / subchunk 0 vs continuation subchunk >= 1)
            is_sub = bool(cobj.get("is_subchunk"))
            sub_idx = int(cobj.get("subchunk_index") or 0) if is_sub else 0
            parsed_out = parse_chapters_from_bytes(out_bytes, profile, mode="reader")
            parsed_nums = [sl.chapter_num for sl in parsed_out]
            expected_chs = list(cobj["chapters"])
            src_slices_parsed: list[ChapterSlice] = []

            if is_sub and sub_idx > 0:
                if parsed_nums:
                    hard_errors.append(f"W3_SUBCHUNK_DUPLICATE_HEADING:{cid}:{parsed_nums}")
                body_for_ratio = out_text
                src_for_ratio = src_text
            else:
                if parsed_nums != expected_chs:
                    hard_errors.append(f"W3_HEADING_PARITY_MISMATCH:expected={expected_chs}:got={parsed_nums}")
                body_for_ratio = "\n".join(sl.body_text for sl in parsed_out) if parsed_out else out_text
                src_slices_parsed = parse_chapters_from_bytes(src_bytes, profile, mode="source")
                src_for_ratio = "\n".join(sl.body_text for sl in src_slices_parsed) if src_slices_parsed else src_text

            # 2. Calibrated vi_nonws / zh_cjk ratio (per-chapter when multi-chapter chunk, skip pure TITLE_ONLY chapters)
            from workflow.helpers._common import read_chapter_map
            title_only_chs = {
                int(r["canonical_chapter"])
                for r in read_chapter_map(novel_dir)
                if r["edition_id"].casefold() == bs["edition_id"].casefold() and r["status"] == "TITLE_ONLY"
            }
            all_title_only = all(ch in title_only_chs for ch in expected_chs)
            zh_cjk = count_cjk_chars(src_for_ratio)
            vi_nonws = count_nonws_chars(body_for_ratio)
            ratio = round(vi_nonws / zh_cjk, 4) if zh_cjk > 0 else 0.0
            per_chapter_metrics: dict[str, dict[str, Any]] = {}
            multi_ch_aligned = (not (is_sub and sub_idx > 0)) and len(expected_chs) > 1 and parsed_nums == expected_chs
            if multi_ch_aligned:
                src_by_ch = {sl.chapter_num: sl.body_text for sl in src_slices_parsed}
                out_by_ch = {sl.chapter_num: sl.body_text for sl in parsed_out}
                for ch in expected_chs:
                    s_body = src_by_ch.get(ch, "")
                    o_body = out_by_ch.get(ch, "")
                    ch_zh = count_cjk_chars(s_body)
                    ch_vi = count_nonws_chars(o_body)
                    ch_ratio = round(ch_vi / ch_zh, 4) if ch_zh > 0 else 0.0
                    per_chapter_metrics[str(ch)] = {"zh_cjk": ch_zh, "vi_nonws": ch_vi, "vi_to_zh_ratio": ch_ratio}
                    if ch not in title_only_chs and ch_zh >= W3_RATIO_MIN_CJK:
                        if ch_ratio < W3_RATIO_HARD_LOW or ch_ratio > W3_RATIO_HARD_HIGH:
                            hard_errors.append(
                                f"W3_CHAPTER_RATIO_OUT_OF_HARD_BOUNDS:ch={ch}:ratio={ch_ratio}:bounds=[{W3_RATIO_HARD_LOW},{W3_RATIO_HARD_HIGH}]"
                            )
                        elif ch_ratio < W3_RATIO_WARN_LOW or ch_ratio > W3_RATIO_WARN_HIGH:
                            warnings.append(
                                f"W3_CHAPTER_RATIO_ADVISORY_WARN:ch={ch}:ratio={ch_ratio}:normal=[{W3_RATIO_WARN_LOW},{W3_RATIO_WARN_HIGH}]"
                            )
                    elif ch not in title_only_chs and 1 <= ch_zh < 20 and ch_vi == 0:
                        hard_errors.append(
                            f"W3_SHORT_CHAPTER_TRUNCATED:ch={ch}:zh={ch_zh}:vi={ch_vi}:ratio={ch_ratio}"
                        )
                    elif ch not in title_only_chs and 20 <= ch_zh < W3_RATIO_MIN_CJK:
                        src_ne = sum(1 for ln in s_body.splitlines() if ln.strip())
                        out_ne = sum(1 for ln in o_body.splitlines() if ln.strip())
                        if ch_vi == 0 or ch_ratio < 1.0:
                            hard_errors.append(
                                f"W3_SHORT_CHAPTER_TRUNCATED:ch={ch}:zh={ch_zh}:vi={ch_vi}:ratio={ch_ratio}"
                            )
                        elif ch_ratio < 1.5 or (src_ne >= 4 and out_ne <= 1):
                            warnings.append(
                                f"W3_SHORT_CHAPTER_RATIO_WARN:ch={ch}:zh={ch_zh}:vi={ch_vi}:ratio={ch_ratio}"
                            )
                    if ch not in title_only_chs:
                        ch_lang = _assess_vietnamese_density(o_body)
                        if ch_lang["lang_status"] == "NON_VI_FAIL":
                            hard_errors.append(f"W3_NON_VIETNAMESE_OUTPUT:ch={ch}:ratio={ch_lang['vi_word_ratio']}")
                        elif ch_lang["lang_status"] == "UNCERTAIN":
                            warnings.append(f"W3_LANGUAGE_DENSITY_UNCERTAIN:ch={ch}:ratio={ch_lang['vi_word_ratio']}")
            elif not all_title_only and zh_cjk >= W3_RATIO_MIN_CJK:
                if ratio < W3_RATIO_HARD_LOW or ratio > W3_RATIO_HARD_HIGH:
                    hard_errors.append(
                        f"W3_RATIO_OUT_OF_HARD_BOUNDS:ratio={ratio}:bounds=[{W3_RATIO_HARD_LOW},{W3_RATIO_HARD_HIGH}]"
                    )
                elif ratio < W3_RATIO_WARN_LOW or ratio > W3_RATIO_WARN_HIGH:
                    warnings.append(
                        f"W3_RATIO_ADVISORY_WARN:ratio={ratio}:normal=[{W3_RATIO_WARN_LOW},{W3_RATIO_WARN_HIGH}]"
                    )
            elif not all_title_only and not (is_sub and sub_idx > 0) and 1 <= zh_cjk < 20 and vi_nonws == 0:
                hard_errors.append(
                    f"W3_SHORT_CHAPTER_TRUNCATED:zh={zh_cjk}:vi={vi_nonws}:ratio={ratio}"
                )
            elif not all_title_only and not (is_sub and sub_idx > 0) and 20 <= zh_cjk < W3_RATIO_MIN_CJK:
                src_ne = sum(1 for ln in src_for_ratio.splitlines() if ln.strip())
                out_ne = sum(1 for ln in body_for_ratio.splitlines() if ln.strip())
                if vi_nonws == 0 or ratio < 1.0:
                    hard_errors.append(
                        f"W3_SHORT_CHAPTER_TRUNCATED:zh={zh_cjk}:vi={vi_nonws}:ratio={ratio}"
                    )
                elif ratio < 1.5 or (src_ne >= 4 and out_ne <= 1):
                    warnings.append(
                        f"W3_SHORT_CHAPTER_RATIO_WARN:zh={zh_cjk}:vi={vi_nonws}:ratio={ratio}"
                    )
            if not all_title_only and not multi_ch_aligned and body_for_ratio.strip():
                chunk_lang = _assess_vietnamese_density(body_for_ratio)
                if chunk_lang["lang_status"] == "NON_VI_FAIL":
                    hard_errors.append(f"W3_NON_VIETNAMESE_OUTPUT:ratio={chunk_lang['vi_word_ratio']}")
                elif chunk_lang["lang_status"] == "UNCERTAIN":
                    warnings.append(f"W3_LANGUAGE_DENSITY_UNCERTAIN:ratio={chunk_lang['vi_word_ratio']}")

            # 3. Zero leftover CJK outside explicit allowlist + chapter/locus-scoped NEGATIVE_KEEP
            global_allow_cjk: list[str] = []
            raw_allow = getattr(args, "allow_cjk_terms", None)
            if isinstance(raw_allow, str) and raw_allow.strip():
                global_allow_cjk.extend([x.strip() for x in raw_allow.split(",") if x.strip()])
            nk_recs = read_negative_keep(workspace, novel_dir)
            ch_set = set(expected_chs)
            per_ch_nks: dict[int, list[dict[str, Any]]] = {}
            for nk in nk_recs:
                sx = nk.get("source_exact")
                if not isinstance(sx, str) or not sx:
                    continue
                if nk.get("scope") in {"batch", "global"}:
                    global_allow_cjk.append(sx)
                elif nk["chapter_id"] in ch_set and nk.get("scope") in {"line", "chapter"}:
                    per_ch_nks.setdefault(nk["chapter_id"], []).append(nk)

            leftover_cjk: list[str] = []
            if is_sub and sub_idx > 0 and expected_chs:
                # Continuation subchunk belongs strictly to single chapter expected_chs[0]
                ch_nks_sub = sorted(
                    per_ch_nks.get(expected_chs[0], []),
                    key=lambda x: len(str(x.get("source_exact") or "")),
                    reverse=True,
                )
                sub_lines = out_text.splitlines()
                orig_sub_lines = list(sub_lines)
                resolved_sub_lines: list[tuple[int, str]] = []
                for nk in ch_nks_sub:
                    if nk.get("scope") == "line" and nk.get("coord_mode") == "anchor_quote":
                        ri_s = _resolve_nk_line_in_slice(nk, None, orig_sub_lines)
                        if ri_s is not None:
                            resolved_sub_lines.append((ri_s, str(nk["source_exact"])))
                for ex in sorted(set(global_allow_cjk), key=len, reverse=True):
                    sub_lines = [ln.replace(ex, "") for ln in sub_lines]
                for ri_s, sx in resolved_sub_lines:
                    sub_lines[ri_s] = sub_lines[ri_s].replace(sx, "")
                for nk in ch_nks_sub:
                    if nk.get("scope") == "chapter":
                        sx = str(nk["source_exact"])
                        sub_lines = [ln.replace(sx, "") for ln in sub_lines]
                leftover_cjk = CJK_RE.findall("\n".join(sub_lines))
                if leftover_cjk:
                    hard_errors.append(f"W3_LEFTOVER_CJK:count={len(leftover_cjk)}:sample={''.join(leftover_cjk[:12])}")
            elif parsed_out:
                for sl in parsed_out:
                    ch_lines = (sl.heading_line + "\n" + sl.body_text).splitlines()
                    orig_ch_lines = list(ch_lines)
                    ch_nks_sorted = sorted(
                        per_ch_nks.get(sl.chapter_num, []),
                        key=lambda x: len(str(x.get("source_exact") or "")),
                        reverse=True,
                    )
                    # Resolve ALL line-scoped NEGATIVE_KEEP anchors on unmodified lines BEFORE scrubbing
                    resolved_line_scrubs: list[tuple[int, str]] = []
                    for nk in ch_nks_sorted:
                        if nk.get("scope") == "line":
                            rel_idx = _resolve_nk_line_in_slice(nk, sl, orig_ch_lines)
                            if rel_idx is not None:
                                resolved_line_scrubs.append((rel_idx, str(nk["source_exact"])))
                    # Scrub global allows across chapter lines
                    for ex in sorted(set(global_allow_cjk), key=len, reverse=True):
                        ch_lines = [ln.replace(ex, "") for ln in ch_lines]
                    # Apply line-scoped then chapter-scoped NEGATIVE_KEEP strictly in longest-match order
                    for rel_idx, sx in resolved_line_scrubs:
                        ch_lines[rel_idx] = ch_lines[rel_idx].replace(sx, "")
                    for nk in ch_nks_sorted:
                        if nk.get("scope") == "chapter":
                            sx = str(nk["source_exact"])
                            ch_lines = [ln.replace(sx, "") for ln in ch_lines]
                    ch_leftover = CJK_RE.findall("\n".join(ch_lines))
                    if ch_leftover:
                        leftover_cjk.extend(ch_leftover)
                        hard_errors.append(
                            f"W3_LEFTOVER_CJK:ch={sl.chapter_num}:count={len(ch_leftover)}:sample={''.join(ch_leftover[:12])}"
                        )
            else:
                scrubbed = out_text
                for ex in sorted(set(global_allow_cjk), key=len, reverse=True):
                    scrubbed = scrubbed.replace(ex, "")
                leftover_cjk = CJK_RE.findall(scrubbed)
                if leftover_cjk:
                    hard_errors.append(f"W3_LEFTOVER_CJK:count={len(leftover_cjk)}:sample={''.join(leftover_cjk[:12])}")

            # 4. Source-aware repetition guard (per-chapter when multi-chapter chunk so Ch2 repeat cannot excuse Ch1 loop!)
            rep_fails: list[dict[str, Any]] = []
            rep_warns: list[dict[str, Any]] = []
            if multi_ch_aligned:
                src_by_ch = {sl.chapter_num: sl.body_text for sl in src_slices_parsed}
                out_by_ch = {sl.chapter_num: sl.body_text for sl in parsed_out}
                for ch in expected_chs:
                    cfails, cwarns = _check_w3_repetition_source_aware(src_by_ch.get(ch, ""), out_by_ch.get(ch, ""))
                    for rf in cfails:
                        rf_c = dict(rf, chapter=ch)
                        rep_fails.append(rf_c)
                        hard_errors.append(f"W3_REPETITION_LOOP_FAIL:ch={ch}:count={rf['count']}:src_max={rf['max_source_repeat']}")
                    for rw in cwarns:
                        rw_c = dict(rw, chapter=ch)
                        rep_warns.append(rw_c)
                        warnings.append(f"W3_REPETITION_WARN:ch={ch}:count={rw['count']}:src_max={rw['max_source_repeat']}")
            else:
                rep_fails, rep_warns = _check_w3_repetition_source_aware(src_text, out_text)
                for rf in rep_fails:
                    hard_errors.append(f"W3_REPETITION_LOOP_FAIL:count={rf['count']}:src_max={rf['max_source_repeat']}")
                for rw in rep_warns:
                    warnings.append(f"W3_REPETITION_WARN:count={rw['count']}:src_max={rw['max_source_repeat']}")

            # 5. Optional newterms_<chunk_id>.tsv strict single-read validation (zero TOCTOU)
            nt_rel = cobj.get("newterms_relpath")
            nt_path: Path | None = None
            if getattr(args, "newterms", None):
                nt_path = assert_no_junction_escape(check_input_path(args.newterms, workspace, novel_id=novel_id), batch_dir / "staging")
            elif isinstance(nt_rel, str) and (batch_dir / nt_rel).is_file():
                nt_path = assert_no_junction_escape(batch_dir / nt_rel, batch_dir / "staging")
            nt_items: list[dict[str, str]] = []
            nt_sha: str | None = None
            if nt_path is not None:
                mg_doc = read_json_file(novel_dir / "MASTER_GLOSSARY.json")
                nt_bytes = read_bytes_strict(nt_path)
                nt_sha = sha256_bytes(nt_bytes)
                nt_items, nt_errs = _validate_newterms_tsv_bytes(nt_bytes, mg_doc)
                hard_errors.extend(nt_errs)
                nt_rel = nt_path.relative_to(resolve_real(batch_dir)).as_posix()

            existing_metrics = dict(cobj.get("metrics") or {}) if isinstance(cobj.get("metrics"), dict) else {}
            existing_pin = existing_metrics.get("continuity_pin") if isinstance(existing_metrics.get("continuity_pin"), dict) else None
            updated_pin = {k: (list(v) if isinstance(v, list) else v) for k, v in existing_pin.items()} if existing_pin else None

            cont_stale, cont_reason = check_w3_continuity_stale(chunks, tidx, lane_gen)
            if cont_stale:
                is_unvalidated_continuous_prereq = (
                    isinstance(updated_pin, dict)
                    and updated_pin.get("seam_mode") == "continuous_session_in_order"
                    and existing_metrics.get("continuity_stale") is not True
                    and tidx > 0
                    and chunks[tidx - 1].get("lane_generation") == lane_gen
                    and chunks[tidx - 1].get("status") in {"pending", "claimed"}
                )
                if is_unvalidated_continuous_prereq:
                    if not check_only:
                        raise NWUError(
                            EXIT_CONFLICT,
                            "W3_CONTINUITY_PREREQ_UNVALIDATED",
                            f"Chunk {cid} cannot be canonically validated before predecessor {chunks[tidx - 1]['chunk_id']} ({cont_reason})",
                        )
                else:
                    raise NWUError(
                        EXIT_CONFLICT,
                        "W3_CONTINUITY_STALE",
                        f"Chunk {cid} continuity pin is stale: {cont_reason}",
                    )

            if not check_only and isinstance(updated_pin, dict) and updated_pin.get("seam_mode") == "continuous_session_in_order" and tidx > 0:
                prev_c = chunks[tidx - 1]
                if updated_pin.get("prev_chunk_output_sha256") is None:
                    updated_pin["prev_chunk_output_sha256"] = prev_c.get("output_sha256")
                if "provisional_newterms_digest_sha256" in updated_pin or "provisional_newterms_pins" not in updated_pin:
                    p_dig, p_up, p_cnt = compute_provisional_newterms_digest(chunks, tidx, lane_gen)
                    updated_pin["provisional_newterms_digest_sha256"] = p_dig
                    updated_pin["provisional_newterms_pinned_up_to"] = p_up
                    updated_pin["provisional_newterms_count"] = p_cnt
                    updated_pin.pop("provisional_newterms_pins", None)
                else:
                    existing_pins = list(updated_pin.get("provisional_newterms_pins") or [])
                    existing_pin_cids = {str(e.get("chunk_id") or "") for e in existing_pins if isinstance(e, dict)}
                    for pc in chunks[:tidx]:
                        if pc.get("status") == "validated" and pc.get("lane_generation") == lane_gen and pc["chunk_id"] not in existing_pin_cids:
                            existing_pins.append({"chunk_id": pc["chunk_id"], "newterms_sha256": pc.get("newterms_sha256")})
                            existing_pin_cids.add(pc["chunk_id"])
                    updated_pin["provisional_newterms_pins"] = existing_pins

            # High-precision W3 advisory sentinels (<1% FP: odd straight quote, trailing bracket truncation, large para delta)
            _w3_sentinel_pairs: list[tuple[str, str, str]] = []
            if multi_ch_aligned:
                for _ch_s in expected_chs:
                    if _ch_s not in title_only_chs:
                        _w3_sentinel_pairs.append((f"ch={_ch_s}", src_by_ch.get(_ch_s, ""), out_by_ch.get(_ch_s, "")))
            elif not all_title_only and body_for_ratio.strip():
                _w3_sentinel_pairs.append((f"chunk={cid}", src_for_ratio, body_for_ratio))
            for _lbl_s, _sb, _ob in _w3_sentinel_pairs:
                _dq_cnt = _ob.count('"')
                if _dq_cnt % 2 == 1:
                    warnings.append(f"W3_ODD_DOUBLE_QUOTE_ADVISORY:{_lbl_s}:count={_dq_cnt}")
                _sb_ne = [ln.strip() for ln in _sb.splitlines() if ln.strip()]
                _ob_ne = [ln.strip() for ln in _ob.splitlines() if ln.strip()]
                if _sb_ne and _ob_ne:
                    _src_tail = _sb_ne[-1]
                    _out_tail = _ob_ne[-1]
                    if _src_tail and _src_tail[-1] in {"】", "」", "』", "》"}:
                        if not any(_out_tail.endswith(ch_end) for ch_end in ("]", '"', "'", "”", "’", ")", ".", "!", "?", "…", "】", "」", "』", "》")):
                            warnings.append(f"W3_TRAILING_BRACKET_TRUNCATION_ADVISORY:{_lbl_s}")
                    _sn, _on = len(_sb_ne), len(_ob_ne)
                    if abs(_on - _sn) > max(3, int(_sn * 0.15)):
                        warnings.append(f"W3_LARGE_PARAGRAPH_DELTA_ADVISORY:{_lbl_s}:src={_sn}:out={_on}")

            metrics = {
                "zh_cjk": zh_cjk,
                "vi_nonws": vi_nonws,
                "vi_to_zh_ratio": ratio,
                "per_chapter": per_chapter_metrics,
                "leftover_cjk_count": len(leftover_cjk),
                "repetition_fails": len(rep_fails),
                "repetition_warns": len(rep_warns),
                "newterms_count": len(nt_items),
                "warnings": warnings,
                "validator_receipt": {
                    "lane_generation": lane_gen,
                    "attempt_id": attempt_id,
                    "input_pack_sha256": cobj.get("input_pack_sha256"),
                    "output_sha256": out_sha,
                    "newterms_sha256": nt_sha,
                },
            }
            if updated_pin is not None:
                metrics["continuity_pin"] = updated_pin

            if hard_errors:
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "W3_CHUNK_VALIDATION_FAILED",
                    f"W3 chunk {cid} failed validation: {hard_errors[0]}",
                    {"chunk_id": cid, "errors": hard_errors, "warnings": warnings, "metrics": metrics},
                )

            if check_only:
                verbose_out = bool(getattr(args, "verbose", False))
                co_metrics = metrics
                if not verbose_out and "continuity_pin" in metrics:
                    co_metrics = {k: v for k, v in metrics.items() if k != "continuity_pin"}
                    cp = metrics["continuity_pin"]
                    if isinstance(cp, dict):
                        co_metrics["continuity_pin_summary"] = {
                            "seam_mode": cp.get("seam_mode"),
                            "w4_seam_check_required": cp.get("w4_seam_check_required"),
                            "provisional_newterms_count": cp.get(
                                "provisional_newterms_count",
                                len(cp.get("provisional_newterms_pins") or []),
                            ),
                        }
                return {
                    "status": "PASS",
                    "gate": "W3_CHUNK_VALIDATE_CHECK_ONLY",
                    "check_only": True,
                    "novel_id": novel_id,
                    "batch_id": batch_id,
                    "chunk_id": cid,
                    "attempt_id": attempt_id,
                    "w3_lane_generation": lane_gen,
                    "output_sha256": out_sha,
                    "newterms_sha256": nt_sha,
                    "metrics": co_metrics,
                    "warnings": warnings,
                }

            was_validated = cobj.get("status") == "validated"
            old_out_sha = cobj.get("output_sha256")
            old_nt_sha = cobj.get("newterms_sha256")
            now = utc_now_iso()
            cobj["status"] = "validated"
            cobj["output_relpath"] = out_real.relative_to(resolve_real(batch_dir)).as_posix()
            cobj["output_sha256"] = out_sha
            cobj["newterms_relpath"] = nt_rel
            cobj["newterms_sha256"] = nt_sha
            cobj["metrics"] = metrics
            cobj["updated_at"] = now
            chunks[tidx] = cobj

            if was_validated and (old_out_sha != out_sha or old_nt_sha != nt_sha):
                for d_idx in range(tidx + 1, len(chunks)):
                    dc = chunks[d_idx]
                    if dc.get("lane_generation") != lane_gen or dc.get("status") not in {"claimed", "validated"}:
                        continue
                    dm = dict(dc.get("metrics") or {}) if isinstance(dc.get("metrics"), dict) else {}
                    dp = dm.get("continuity_pin") if isinstance(dm.get("continuity_pin"), dict) else {}
                    d_prov = [str(p.get("chunk_id") or "") for p in (dp.get("provisional_newterms_pins") or []) if isinstance(p, dict)]
                    if dp.get("seam_mode") in {"validated_vi_tail", "continuous_session_in_order"} or dp.get("provisional_newterms_digest_sha256") is not None or cid in d_prov:
                        dm["continuity_stale"] = True
                        dm["continuity_stale_reason"] = f"upstream chunk {cid} output or provisional_newterms changed after validation"
                        dc["metrics"] = dm

            updated_bs = dict(bs)
            updated_bs["w3_chunks"] = chunks
            # Invalidate any stale pre-existing merge pin atomically whenever a chunk is validated/re-validated
            updated_bs["w3_merged_raw0_sha"] = None
            updated_bs["w3_merged_chunks_fingerprint"] = None
            if updated_bs.get("current_gate") == "W3_DIRECT_MERGED":
                updated_bs["current_gate"] = "W3_DIRECT_IN_PROGRESS"
            updated_bs["updated_at"] = now
            bs_errs = vs.validate_json_schema(updated_bs, vs.load_schema(schemas_dir(workspace), "BATCH_STATE.schema.json"))
            bs_errs.extend(vs.validate_batch_state_invariants(updated_bs))
            if bs_errs:
                raise NWUError(EXIT_USAGE, "INVALID_BATCH_STATE", bs_errs[0], {"errors": bs_errs})

            manifest_doc = {
                "schema_version": 1,
                "novel_id": novel_id,
                "batch_id": batch_id,
                "w3_lane": "agent_direct",
                "w3_lane_generation": lane_gen,
                "chunks": chunks,
                "updated_at": now,
            }
            tx = execute_write_ahead_transaction(
                novel_dir,
                batch_dir / "history",
                operation="integrity.validate-w3-chunk",
                batch_id=batch_id,
                targets=[
                    (batch_dir / "BATCH_STATE.json", dump_json_bytes(updated_bs)),
                    (batch_dir / "staging" / "w3_chunks" / "W3_MANIFEST.json", dump_json_bytes(manifest_doc)),
                ],
            )
            return {
                "status": "PASS",
                "gate": "W3_CHUNK_VALIDATE",
                "novel_id": novel_id,
                "batch_id": batch_id,
                "chunk_id": cid,
                "attempt_id": attempt_id,
                "w3_lane_generation": lane_gen,
                "output_sha256": out_sha,
                "newterms_sha256": nt_sha,
                "metrics": metrics,
                "warnings": warnings,
                "transaction": tx,
            }


def cmd_merge_w3_direct(workspace: Path, args: Any) -> dict[str, Any]:
    """TOCTOU-verified merge of all validated W3_DIRECT chunks (incl. a/b/c subchunks), newterms & idempotent feedback."""
    with helper_system_lease(workspace, "integrity:merge-w3-direct"):
        novel_id = validate_identifier(args.novel, "--novel")
        batch_id = validate_identifier(args.batch, "--batch")
        novel_dir = get_novel_dir(workspace, novel_id)
        batch_dir = get_batch_dir(workspace, novel_id, batch_id, must_exist=False)

        with novel_commit_lock(novel_dir):
            if not batch_dir.is_dir():
                raise NWUError(EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
            profile = load_novel_profile(workspace, novel_dir)
            ab_doc = load_active_batches(workspace, novel_dir)
            bs = load_batch_state(workspace, batch_dir)
            if (
                bs.get("stage") == "CLOSED"
                or bs.get("current_gate") in {"CLOSED", "ABANDONED"}
                or not any(isinstance(s, dict) and s.get("batch_id") == batch_id for s in ab_doc.get("active_batches", []))
            ):
                raise NWUError(EXIT_CONFLICT, "BATCH_NOT_ACTIVE", f"Batch {batch_id} is not active")
            if bs.get("raw0_sha") is not None or (batch_dir / "RAW0.txt").is_file():
                raise NWUError(EXIT_CONFLICT, "W3_ALREADY_BOUND_RAW0", f"RAW0 already bound for batch {batch_id}")
            if bs.get("w3_lane") != "agent_direct":
                raise NWUError(EXIT_GATE_BLOCKED, "W3_LANE_NOT_DIRECT", f"Batch {batch_id} is not on agent_direct lane")

            lane_gen = int(bs.get("w3_lane_generation") or 1)
            chunks = [dict(c) for c in (bs.get("w3_chunks") or [])]
            if not chunks:
                raise NWUError(EXIT_GATE_BLOCKED, "W3_NO_CHUNKS_PLANNED", "No W3_DIRECT chunks planned")

            not_val = [c["chunk_id"] for c in chunks if c.get("status") != "validated" or c.get("lane_generation") != lane_gen]
            if not_val:
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "W3_CHUNKS_INCOMPLETE",
                    f"Cannot merge W3_DIRECT: chunk(s) not validated in lane_generation {lane_gen}: {not_val}",
                    {"incomplete_chunks": not_val},
                )

            mg_doc = read_json_file(novel_dir / "MASTER_GLOSSARY.json")
            trans_sessions: list[str] = [
                s.strip() for s in (bs.get("w3_translator_sessions") or []) if isinstance(s, str) and s.strip()
            ]
            stitched_segments: list[str] = []
            merged_newterms: dict[str, dict[str, Any]] = {}
            new_feedback_items: list[dict[str, Any]] = []
            now = utc_now_iso()

            seam_chunks: list[dict[str, Any]] = []
            prefix_digests = build_provisional_newterms_prefix_digests(chunks, lane_gen)
            for tidx_m, cobj in enumerate(chunks):
                cid = cobj["chunk_id"]
                cont_stale, cont_reason = check_w3_continuity_stale(
                    chunks,
                    tidx_m,
                    lane_gen,
                    _precomputed_prefix=prefix_digests[tidx_m],
                )
                if cont_stale:
                    raise NWUError(
                        EXIT_CONFLICT,
                        "W3_CONTINUITY_STALE",
                        f"Chunk {cid} continuity pin is stale: {cont_reason}",
                    )
                c_pin = (cobj.get("metrics") or {}).get("continuity_pin") if isinstance(cobj.get("metrics"), dict) else None
                if isinstance(c_pin, dict) and (c_pin.get("w4_seam_check_required") is True or c_pin.get("seam_mode") == "parallel_frozen_source_tail"):
                    seam_chunks.append(
                        {
                            "chunk_id": cid,
                            "chapters": list(cobj.get("chapters") or []),
                            "prev_chunk_id": c_pin.get("prev_chunk_id"),
                            "seam_mode": c_pin.get("seam_mode"),
                        }
                    )
                if isinstance(cobj.get("worker_session_ref"), str) and cobj["worker_session_ref"].strip():
                    wref = cobj["worker_session_ref"].strip()
                    if wref not in trans_sessions:
                        trans_sessions.append(wref)
                tr_rel = cobj.get("task_result_relpath")
                if isinstance(tr_rel, str) and (batch_dir / tr_rel).is_file():
                    tr_p = assert_no_junction_escape(batch_dir / tr_rel, batch_dir / "staging")
                    with contextlib.suppress(Exception):
                        tr_doc = read_json_file(tr_p)
                        if isinstance(tr_doc, dict) and isinstance(tr_doc.get("session_handle"), str) and tr_doc["session_handle"].strip():
                            sh = tr_doc["session_handle"].strip()
                            if sh not in trans_sessions:
                                trans_sessions.append(sh)
                vrcpt = (cobj.get("metrics") or {}).get("validator_receipt") if isinstance(cobj.get("metrics"), dict) else None
                if (
                    not isinstance(vrcpt, dict)
                    or vrcpt.get("lane_generation") != lane_gen
                    or vrcpt.get("attempt_id") != cobj.get("attempt_id")
                    or vrcpt.get("input_pack_sha256") != cobj.get("input_pack_sha256")
                    or vrcpt.get("output_sha256") != cobj.get("output_sha256")
                    or vrcpt.get("newterms_sha256") != cobj.get("newterms_sha256")
                ):
                    raise NWUError(
                        EXIT_GATE_BLOCKED,
                        "W3_CHUNK_NOT_VALIDATED_BY_GATE",
                        f"Chunk {cid} lacks matching validate-w3-chunk receipt; run integrity.py validate-w3-chunk before merging",
                    )
                attr_sessions = extract_valid_chunk_translator_sessions(cobj, expected_lane_gen=lane_gen)
                if not attr_sessions:
                    raise NWUError(
                        EXIT_GATE_BLOCKED,
                        "W3_CHUNK_MISSING_TRANSLATOR_ATTRIBUTION",
                        f"Chunk {cid} lacks valid per-attempt translator attribution from batch.py w3-record; run w3-record --status validated before merging",
                    )
                for s_item in attr_sessions:
                    if s_item not in trans_sessions:
                        trans_sessions.append(s_item)
                out_rel = cobj.get("output_relpath")
                if not isinstance(out_rel, str):
                    raise NWUError(EXIT_CONFLICT, "CHUNK_SHA_DRIFT", f"Chunk {cid} missing output_relpath")
                out_p = assert_no_junction_escape(batch_dir / out_rel, batch_dir / "staging")
                if not out_p.is_file():
                    raise NWUError(EXIT_CONFLICT, "CHUNK_SHA_DRIFT", f"Missing validated chunk output {cid}: {out_rel}")
                out_bytes = read_bytes_strict(out_p)
                if sha256_bytes(out_bytes) != cobj.get("output_sha256"):
                    raise NWUError(EXIT_CONFLICT, "CHUNK_SHA_DRIFT", f"Post-validation SHA drift on chunk {cid}: {out_rel}")
                try:
                    chunk_text = out_bytes.decode("utf-8", errors="strict").strip()
                except UnicodeDecodeError as exc:
                    raise NWUError(EXIT_IO, "INVALID_UTF8", f"Chunk output {cid} is not valid UTF-8: {exc}") from exc

                # Single-read TOCTOU check on newterms file (catching modified, missing, OR newly appeared unvalidated TSV)
                nt_rel = cobj.get("newterms_relpath")
                expected_nt_sha = cobj.get("newterms_sha256")
                nt_exists = isinstance(nt_rel, str) and (batch_dir / nt_rel).is_file()
                if expected_nt_sha is None:
                    if nt_exists:
                        raise NWUError(
                            EXIT_CONFLICT,
                            "NEWTERMS_SHA_DRIFT",
                            f"Unvalidated newterms file appeared after validation for {cid}: {nt_rel}",
                        )
                else:
                    if not nt_exists:
                        raise NWUError(EXIT_CONFLICT, "NEWTERMS_SHA_DRIFT", f"Validated newterms file missing for {cid}: {nt_rel}")
                    nt_p = assert_no_junction_escape(batch_dir / str(nt_rel), batch_dir / "staging")
                    nt_bytes = read_bytes_strict(nt_p)
                    if sha256_bytes(nt_bytes) != expected_nt_sha:
                        raise NWUError(EXIT_CONFLICT, "NEWTERMS_SHA_DRIFT", f"Post-validation SHA drift on newterms for {cid}: {nt_rel}")
                    nt_items, nt_errs = _validate_newterms_tsv_bytes(nt_bytes, mg_doc)
                    if nt_errs:
                        raise NWUError(EXIT_CONFLICT, "NEWTERMS_VALIDATION_DRIFT", f"Newterms invalid on merge for {cid}: {nt_errs[0]}")
                    for item in nt_items:
                        src_k = item["source"]
                        if src_k in merged_newterms and merged_newterms[src_k]["target"] != item["target"]:
                            raise NWUError(
                                EXIT_CONFLICT,
                                "W3_NEWTERMS_CONFLICT",
                                f"Cross-chunk newterms conflict for {src_k!r}: {merged_newterms[src_k]['target']!r} vs {item['target']!r}",
                                {
                                    "recurring_or_conflicting_newterms": [
                                        {
                                            "source": src_k,
                                            "reason": "conflicting_targets",
                                            "targets": [merged_newterms[src_k]["target"], item["target"]],
                                            "chunks": sorted(set(merged_newterms[src_k]["chunks"]) | {cid}),
                                        }
                                    ]
                                },
                            )
                        if src_k not in merged_newterms:
                            merged_newterms[src_k] = {
                                "source": src_k,
                                "target": item["target"],
                                "category": item["category"],
                                "chunks": [cid],
                            }
                        elif cid not in merged_newterms[src_k]["chunks"]:
                            merged_newterms[src_k]["chunks"].append(cid)
                    if nt_items and not cobj.get("feedback_emitted"):
                        samples = [x["source"] for x in nt_items[:5]]
                        suffix = "..." if len(nt_items) > 5 else ""
                        new_feedback_items.append(
                            {
                                "feedback_id": f"W3NT_{batch_id}_g{lane_gen}_{cid}",
                                "source_stage": "W3_DIRECT",
                                "target_stage": "W4",
                                "status": "PENDING",
                                "summary": f"W3_DIRECT discovered {len(nt_items)} candidate term(s): {', '.join(samples)}{suffix}",
                                "batch_id": batch_id,
                                "chunk_id": cid,
                                "w3_lane_generation": lane_gen,
                                "newterms_count": len(nt_items),
                                "sample_terms": samples,
                                "created_at": now,
                            }
                        )
                        cobj["feedback_emitted"] = True

                # Seamless stitch: sub-chunks b/c/... append onto the same chapter without duplicating heading
                if cobj.get("is_subchunk") and int(cobj.get("subchunk_index") or 0) > 0 and stitched_segments:
                    stitched_segments[-1] = stitched_segments[-1].rstrip() + "\n\n" + chunk_text
                else:
                    stitched_segments.append(chunk_text)

            merged_text = "\n\n".join(stitched_segments).rstrip() + "\n"
            merged_bytes = merged_text.encode("utf-8")
            merged_sha = sha256_bytes(merged_bytes)
            chunks_fingerprint = compute_w3_chunks_fingerprint(chunks, lane_gen)
            qpath = batch_dir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
            arch_qpath = batch_dir / "history" / "WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl"
            if seam_chunks:
                seam_chunks.sort(key=lambda s: str(s.get("chunk_id") or ""))
                seam_sig = sha256_bytes(
                    json.dumps(
                        {"seam_chunks": seam_chunks, "merged_fingerprint": chunks_fingerprint},
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode("utf-8")
                )[:8]
                base_seam_id = f"W3SEAM_{batch_id}_g{lane_gen}"
                seen_base_seam = False
                existing_base_seam_chunks: list[dict[str, Any]] | None = None
                existing_base_fp: str | None = None
                for scan_q, scan_root in ((arch_qpath, batch_dir), (qpath, batch_dir / "staging")):
                    if not scan_q.is_file():
                        continue
                    assert_no_junction_escape(scan_q, scan_root, code="PATH_CONTAINMENT_VIOLATION")
                    for ln in read_utf8_strict(scan_q).splitlines():
                        s = ln.strip()
                        if not s:
                            continue
                        with contextlib.suppress(Exception):
                            qobj = strict_json_loads(s)
                            if isinstance(qobj, dict) and str(qobj.get("feedback_id") or "").strip() == base_seam_id:
                                seen_base_seam = True
                                if isinstance(qobj.get("seam_chunks"), list):
                                    existing_base_seam_chunks = sorted(
                                        qobj["seam_chunks"], key=lambda sc: str(sc.get("chunk_id") or "")
                                    )
                                if isinstance(qobj.get("merged_fingerprint"), str) and qobj["merged_fingerprint"].strip():
                                    existing_base_fp = qobj["merged_fingerprint"].strip()
                same_seam = (
                    existing_base_seam_chunks == seam_chunks
                    and existing_base_fp == chunks_fingerprint
                )
                seam_fid = base_seam_id if (not seen_base_seam or same_seam) else f"{base_seam_id}_{seam_sig}"
                new_feedback_items.append(
                    {
                        "feedback_id": seam_fid,
                        "source_stage": "W3_DIRECT",
                        "target_stage": "W4",
                        "status": "PENDING",
                        "batch_id": batch_id,
                        "w3_lane_generation": lane_gen,
                        "merged_fingerprint": chunks_fingerprint,
                        "seam_signature": seam_sig,
                        "seam_chunks": seam_chunks,
                        "created_at": now,
                    }
                )

            # Verify merged chapters match active_chapters 1-to-1 with 0 duplicates
            merged_slices = parse_chapters_from_bytes(merged_bytes, profile, mode="reader")
            merged_nums = [sl.chapter_num for sl in merged_slices]
            expected_active = sorted(bs["active_chapters"])
            if merged_nums != expected_active:
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "W3_MERGED_CHAPTER_PARITY_MISMATCH",
                    f"Merged W3_DIRECT chapters {merged_nums} != expected active_chapters {expected_active}",
                    {"expected": expected_active, "parsed": merged_nums},
                )

            merged_out_path = check_output_path(
                batch_dir / "staging" / "W3_DIRECT_MERGED_RAW0.txt",
                batch_dir / "staging",
                workspace,
                novel_id=novel_id,
            )
            newterms_merged_path = check_output_path(
                batch_dir / "staging" / "w3_newterms_merged.json",
                batch_dir / "staging",
                workspace,
                novel_id=novel_id,
            )
            # S8: deterministic recurring (>=2 chunks) or target-colliding newterms for early W4 --wave-hints triage
            target_to_sources: dict[str, list[str]] = {}
            for src_k in sorted(merged_newterms.keys()):
                tgt_cf = str(merged_newterms[src_k].get("target") or "").strip().casefold()
                if tgt_cf:
                    target_to_sources.setdefault(tgt_cf, []).append(src_k)
            recurring_or_conflicting_newterms: list[dict[str, Any]] = []
            for src_k in sorted(merged_newterms.keys()):
                entry_m = merged_newterms[src_k]
                reasons: list[str] = []
                if len(entry_m.get("chunks") or []) >= 2:
                    reasons.append("recurring_multi_chunk")
                tgt_cf = str(entry_m.get("target") or "").strip().casefold()
                if tgt_cf and len(target_to_sources.get(tgt_cf, [])) >= 2:
                    reasons.append("shared_target_across_sources")
                if reasons:
                    recurring_or_conflicting_newterms.append(
                        {
                            "source": src_k,
                            "target": entry_m["target"],
                            "category": entry_m["category"],
                            "chunks": list(entry_m["chunks"]),
                            "reasons": reasons,
                        }
                    )

            newterms_doc = {
                "schema_version": 1,
                "novel_id": novel_id,
                "batch_id": batch_id,
                "w3_lane_generation": lane_gen,
                "term_count": len(merged_newterms),
                "terms": [merged_newterms[k] for k in sorted(merged_newterms.keys())],
                "recurring_or_conflicting_newterms": recurring_or_conflicting_newterms,
                "merged_at": now,
            }

            if not trans_sessions:
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "W3_MISSING_TRANSLATOR_SESSION_PROVENANCE",
                    "Cannot merge W3_DIRECT chunks without recorded translator session provenance in w3_translator_sessions",
                )
            updated_bs = dict(bs)
            updated_bs["w3_chunks"] = chunks
            updated_bs["w3_translator_sessions"] = trans_sessions
            updated_bs["w3_merged_raw0_sha"] = merged_sha
            updated_bs["w3_merged_chunks_fingerprint"] = chunks_fingerprint
            updated_bs["current_gate"] = "W3_DIRECT_MERGED"
            updated_bs["updated_at"] = now
            bs_errs = vs.validate_json_schema(updated_bs, vs.load_schema(schemas_dir(workspace), "BATCH_STATE.schema.json"))
            bs_errs.extend(vs.validate_batch_state_invariants(updated_bs))
            if bs_errs:
                raise NWUError(EXIT_USAGE, "INVALID_BATCH_STATE", bs_errs[0], {"errors": bs_errs})

            tx_targets: list[tuple[Path, bytes | None]] = [
                (merged_out_path, merged_bytes),
                (newterms_merged_path, dump_json_bytes(newterms_doc)),
                (batch_dir / "BATCH_STATE.json", dump_json_bytes(updated_bs)),
            ]
            fb_added = 0
            if new_feedback_items:
                qbytes, fb_added, _ = prepare_idempotent_feedback_queue_bytes(qpath, batch_dir, new_feedback_items)
                if fb_added > 0:
                    tx_targets.append((qpath, qbytes))

            tx = execute_write_ahead_transaction(
                novel_dir,
                batch_dir / "history",
                operation="integrity.merge-w3-direct",
                batch_id=batch_id,
                targets=tx_targets,
            )
            return {
                "status": "PASS",
                "gate": "W3_DIRECT_MERGE",
                "novel_id": novel_id,
                "batch_id": batch_id,
                "w3_lane_generation": lane_gen,
                "merged_raw0_relpath": "staging/W3_DIRECT_MERGED_RAW0.txt",
                "merged_raw0_sha256": merged_sha,
                "chapters_merged": merged_nums,
                "chunks_merged": len(chunks),
                "newterms_merged_count": len(merged_newterms),
                "recurring_or_conflicting_newterms": recurring_or_conflicting_newterms,
                "feedback_items_added": fb_added,
                "transaction": tx,
            }


def cmd_bridge_guard(workspace: Path, args: Any) -> dict[str, Any]:
    with helper_system_lease(workspace, "integrity:bridge-guard"):
        novel_dir = get_novel_dir(workspace, args.novel)
        profile = load_novel_profile(workspace, novel_dir)
        edition_id = args.edition if args.edition else profile["primary_edition_id"]
        validate_identifier(edition_id, "--edition", max_edition=True)
        chapter_range = parse_chapter_range(args.range) if args.range else None
        res = verify_bridge_guard(
            workspace,
            args.novel,
            profile,
            edition_id,
            chapter_range=chapter_range,
            allow_unresolved_source=bool(getattr(args, "allow_unresolved_source", False)),
            override_reason=getattr(args, "reason", None),
        )
        res["novel_id"] = args.novel
        res["gate"] = "BRIDGE_GUARD"
        return res


def cmd_check_a51(workspace: Path, args: Any) -> dict[str, Any]:
    with helper_system_lease(workspace, "integrity:check-a51"):
        novel_dir = get_novel_dir(workspace, args.novel)
        batch_dir = get_batch_dir(workspace, args.novel, args.batch, must_exist=False)
        scope_chs: set[int] | None = (
            set(parse_chapter_selection(args.chapters)) if getattr(args, "chapters", None) else None
        )
        with novel_commit_lock(novel_dir):
            if not batch_dir.is_dir():
                raise NWUError(EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
            return check_a51_gate(workspace, novel_dir, batch_dir, scope_chapters=scope_chs)


def cmd_system_stage(workspace: Path, args: Any) -> dict[str, Any]:
    with helper_system_lease(workspace, "integrity:system-stage"):
        proposal_path = check_input_path(args.proposal, workspace)
        proposal = read_json_file(proposal_path, exit_on_bad_json=EXIT_USAGE)
        if not isinstance(proposal, dict):
            raise NWUError(EXIT_USAGE, "INVALID_PROPOSAL", "Proposal must be a JSON object")

        patch_id = proposal.get("patch_id")
        if not isinstance(patch_id, str):
            raise NWUError(EXIT_USAGE, "MISSING_PATCH_ID", "Proposal missing string patch_id")
        validate_identifier(patch_id, "patch_id")

        summary = proposal.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            raise NWUError(EXIT_USAGE, "MISSING_SUMMARY", "Proposal missing non-empty summary")

        raw_changes = proposal.get("changes")
        if not isinstance(raw_changes, list) or not raw_changes:
            raise NWUError(EXIT_USAGE, "MISSING_CHANGES", "Proposal must contain a non-empty changes[] array")

        ws_real = resolve_real(workspace)
        pending_root = ws_real / "shared" / "system_patches" / "pending"
        applied_file = ws_real / "shared" / "system_patches" / "applied" / f"{patch_id}.json"
        if applied_file.is_file():
            raise NWUError(
                EXIT_CONFLICT,
                "PATCH_ID_ALREADY_APPLIED",
                f"Patch ID {patch_id!r} was already applied; choose a new unique patch_id",
            )
        patch_dir = check_output_path(pending_root / patch_id, pending_root, ws_real)

        seen_targets_cf: set[str] = set()
        normalized_changes: list[dict[str, Any]] = []
        staged_payloads: list[tuple[Path, bytes]] = []

        for idx, ch in enumerate(raw_changes):
            if not isinstance(ch, dict):
                raise NWUError(EXIT_USAGE, "INVALID_CHANGE_ITEM", f"changes[{idx}] must be an object")

            target_rel = ch.get("target_relpath")
            if not isinstance(target_rel, str) or not _is_tracked_core_target(target_rel):
                raise NWUError(
                    EXIT_CONFLICT,
                    "CORE_ALLOWLIST_VIOLATION",
                    f"changes[{idx}].target_relpath escapes Core allowlist: {target_rel!r}",
                )
            norm_target = target_rel.replace("\\", "/")
            if norm_target.casefold() in seen_targets_cf:
                raise NWUError(
                    EXIT_CONFLICT,
                    "DUPLICATE_TARGET_RELPATH",
                    f"Duplicate target_relpath in changes[]: {norm_target}",
                )
            seen_targets_cf.add(norm_target.casefold())

            live_target = _assert_resolved_core_target(ws_real, norm_target)

            base_sha = ch.get("base_sha256")
            if base_sha is None:
                if live_target.exists():
                    raise NWUError(
                        EXIT_CONFLICT,
                        "TARGET_ALREADY_EXISTS",
                        f"changes[{idx}] declares base_sha256=null but {norm_target} already exists",
                    )
            else:
                if not isinstance(base_sha, str) or not HEX64_RE.match(base_sha):
                    raise NWUError(EXIT_USAGE, "INVALID_BASE_SHA", f"changes[{idx}] has invalid base_sha256")
                if not live_target.is_file():
                    raise NWUError(
                        EXIT_CONFLICT,
                        "BASE_TARGET_MISSING",
                        f"Live target missing for changes[{idx}]: {norm_target}",
                    )
                actual_base = sha256_file(live_target)
                if actual_base != base_sha:
                    raise NWUError(
                        EXIT_CONFLICT,
                        "BASE_SHA_MISMATCH",
                        f"Base SHA mismatch for {norm_target}: expected {base_sha}, live {actual_base}",
                    )

            result_sha = ch.get("result_sha256")
            if not isinstance(result_sha, str) or not HEX64_RE.match(result_sha):
                raise NWUError(EXIT_USAGE, "INVALID_RESULT_SHA", f"changes[{idx}] has invalid result_sha256")

            cand_rel = ch.get("candidate_relpath")
            if not isinstance(cand_rel, str) or not vs.is_safe_relative_path(cand_rel):
                raise NWUError(
                    EXIT_CONFLICT,
                    "PATH_CONTAINMENT_VIOLATION",
                    f"Unsafe candidate_relpath in changes[{idx}]: {cand_rel!r}",
                )
            cand_path = resolve_real(ws_real / cand_rel)
            if not cand_path.is_file():
                alt_path = resolve_real(proposal_path.parent / cand_rel)
                if is_within(alt_path, ws_real) and alt_path.is_file():
                    cand_path = alt_path
            if not is_within(cand_path, ws_real):
                raise NWUError(
                    EXIT_CONFLICT,
                    "PATH_CONTAINMENT_VIOLATION",
                    f"candidate_relpath resolves outside workspace: {cand_rel}",
                )

            cand_bytes = read_bytes_strict(cand_path)
            actual_res_sha = sha256_bytes(cand_bytes)
            if actual_res_sha != result_sha:
                raise NWUError(
                    EXIT_CONFLICT,
                    "CANDIDATE_SHA_MISMATCH",
                    f"Candidate SHA mismatch for {norm_target}: expected {result_sha}, got {actual_res_sha}",
                )

            _check_candidate_purity(ws_real, norm_target, cand_bytes)

            staged_cand_rel = f"candidates/{norm_target}"
            staged_cand_path = check_output_path(patch_dir / staged_cand_rel, pending_root, ws_real)
            staged_payloads.append((staged_cand_path, cand_bytes))
            normalized_changes.append(
                {
                    "target_relpath": norm_target,
                    "base_sha256": base_sha,
                    "result_sha256": result_sha,
                    "candidate_relpath": cand_rel.replace("\\", "/"),
                    "staged_candidate_relpath": staged_cand_rel,
                }
            )

        bundle_sha = _compute_candidate_bundle_sha(normalized_changes)
        staged_proposal = {
            "schema_version": 1,
            "patch_id": patch_id,
            "summary": summary.strip(),
            "status": "QUEUED",
            "staged_at": utc_now_iso(),
            "candidate_bundle_sha256": bundle_sha,
            "changes": normalized_changes,
        }

        # Stage into temp sibling dir first so a mid-write failure never destroys prior pending proposal
        tmp_dir = pending_root / f".{patch_id}.staging.{uuid.uuid4().hex[:8]}"
        old_dir = pending_root / f".{patch_id}.old.{uuid.uuid4().hex[:8]}"
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)
        tmp_dir.mkdir(parents=True, exist_ok=True)
        try:
            for spath, data in staged_payloads:
                rel_inside = spath.relative_to(patch_dir)
                atomic_write_bytes(tmp_dir / rel_inside, data, verify_readback=True)
            atomic_write_json(tmp_dir / "proposal.json", staged_proposal)
            if patch_dir.exists():
                atomic_replace(patch_dir, old_dir)
            atomic_replace(tmp_dir, patch_dir)
            if old_dir.exists():
                shutil.rmtree(old_dir, ignore_errors=True)
        except Exception:
            if old_dir.exists() and not patch_dir.exists():
                with contextlib.suppress(OSError):
                    atomic_replace(old_dir, patch_dir)
            shutil.rmtree(tmp_dir, ignore_errors=True)
            raise

        return {
            "status": "QUEUED",
            "patch_id": patch_id,
            "pending_dir": str(patch_dir),
            "candidate_bundle_sha256": bundle_sha,
            "change_count": len(normalized_changes),
            "changes": normalized_changes,
        }


def cmd_system_apply(workspace: Path, args: Any) -> dict[str, Any]:
    """Promoter-role Tier-3 patch apply (NO helper_system_lease)."""
    patch_id = validate_identifier(args.patch_id, "--patch-id")
    ws_real = resolve_real(workspace)
    sp_dir = assert_no_junction_escape(ws_real / "shared" / "system_patches", ws_real)
    pending_root = assert_no_junction_escape(sp_dir / "pending", sp_dir)
    pending_dir = assert_no_junction_escape(pending_root / patch_id, pending_root)
    applied_root = assert_no_junction_escape(sp_dir / "applied", sp_dir)
    proposal_path = assert_no_junction_escape(pending_dir / "proposal.json", pending_dir)
    applied_path = assert_no_junction_escape(applied_root / f"{patch_id}.json", applied_root)

    qa_receipt_path = check_input_path(args.qa_receipt, ws_real)
    qa_receipt = read_json_file(qa_receipt_path, exit_on_bad_json=EXIT_USAGE)
    qa_receipt_sha = sha256_file(qa_receipt_path)

    def _targets_match_applied(doc: dict[str, Any]) -> bool:
        ch_list = doc.get("changes")
        if not isinstance(ch_list, list) or not ch_list:
            return False
        for item in ch_list:
            rel_t = item.get("target_relpath")
            res_t = item.get("result_sha256")
            if not isinstance(rel_t, str) or not _is_tracked_core_target(rel_t):
                return False
            tpath = _assert_resolved_core_target(ws_real, rel_t)
            if res_t is None:
                if tpath.exists():
                    return False
            elif not tpath.is_file() or sha256_file(tpath) != res_t:
                return False
        return True

    # Early idempotency check whenever applied/<patch_id>.json exists (even if pending/<patch_id> lingered after crash)
    if applied_path.is_file():
        with NonBlockingFileLock(_system_lock_path(ws_real)):
            reap_stale_helper_leases(ws_real)
            applied_doc = read_json_file(applied_path, exit_on_bad_json=EXIT_USAGE)
            if proposal_path.is_file():
                pend_doc = read_json_file(proposal_path, exit_on_bad_json=EXIT_USAGE)
                applied_ch = applied_doc.get("changes") or []
                applied_bundle = (
                    _compute_candidate_bundle_sha(applied_ch)
                    if isinstance(applied_ch, list) and applied_ch
                    else applied_doc.get("candidate_bundle_sha256")
                )
                if (
                    isinstance(pend_doc, dict)
                    and applied_bundle
                    and pend_doc.get("candidate_bundle_sha256") != applied_bundle
                ):
                    raise NWUError(
                        EXIT_CONFLICT,
                        "PATCH_ID_REPLAY_CONFLICT",
                        f"Pending proposal {patch_id!r} differs from already-applied patch; refusing silent overwrite/discard",
                    )
            live_now_sha = compute_core_manifest_sha(collect_tracked_core_files(ws_real))
            if live_now_sha == applied_doc.get("post_patch_manifest_sha256") or _targets_match_applied(applied_doc):
                if pending_dir.is_dir():
                    shutil.rmtree(pending_dir, ignore_errors=True)
                return {
                    "status": "NOOP",
                    "patch_id": patch_id,
                    "message": "Patch already applied and target Core files verified",
                    "post_patch_manifest_sha256": live_now_sha,
                }
            raise NWUError(
                EXIT_CONFLICT,
                "PATCH_ALREADY_APPLIED_MANIFEST_DRIFT",
                f"Patch {patch_id} is marked applied, but its target Core files drifted from applied result_sha256",
            )

    if not proposal_path.is_file():
        raise NWUError(EXIT_IO, "STAGED_PATCH_NOT_FOUND", f"Staged proposal not found: {proposal_path}")

    proposal = read_json_file(proposal_path, exit_on_bad_json=EXIT_USAGE)
    if not isinstance(proposal, dict) or proposal.get("patch_id") != patch_id:
        raise NWUError(EXIT_USAGE, "INVALID_STAGED_PROPOSAL", "Staged proposal.json is invalid or mismatched")

    changes = proposal.get("changes")
    if not isinstance(changes, list) or not changes:
        raise NWUError(EXIT_USAGE, "INVALID_STAGED_PROPOSAL", "Staged proposal has no changes[]")

    # Verify QA receipt strictly before staging/test/swap
    qa_meta = _verify_qa_receipt(ws_real, patch_id, proposal, qa_receipt)

    # Require explicit --approve-presets --reason whenever any Tier-3 change targets presets/** (Adaptive Harness D1)
    touches_presets = any(str(ch.get("target_relpath", "")).replace("\\", "/").startswith("presets/") for ch in changes)
    preset_approve_reason = str(getattr(args, "reason", None) or "").strip()
    if touches_presets:
        if not (bool(getattr(args, "approve_presets", False)) and preset_approve_reason):
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "PRESET_HUMAN_REVIEW_REQUIRED",
                "Tier-3 changes under presets/ require explicit --approve-presets --reason \"...\"",
            )

    # Load and re-verify staged candidates
    staged_bytes_by_target: dict[str, bytes] = {}
    for ch in changes:
        rel = ch["target_relpath"].replace("\\", "/")
        if not _is_tracked_core_target(rel):
            raise NWUError(EXIT_CONFLICT, "CORE_ALLOWLIST_VIOLATION", f"Target outside Core allowlist: {rel}")
        sc_rel = ch.get("staged_candidate_relpath")
        if not isinstance(sc_rel, str) or not vs.is_safe_relative_path(sc_rel):
            raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Invalid staged_candidate_relpath: {sc_rel!r}")
        sc_path = assert_no_junction_escape(pending_dir / sc_rel, pending_dir)
        if not sc_path.is_file():
            raise NWUError(EXIT_IO, "STAGED_CANDIDATE_MISSING", f"Staged candidate missing: {sc_path}")
        cbytes = read_bytes_strict(sc_path)
        if sha256_bytes(cbytes) != ch["result_sha256"]:
            raise NWUError(EXIT_CONFLICT, "STAGED_CANDIDATE_TAMPERED", f"Staged candidate SHA mismatch for {rel}")
        _check_candidate_purity(ws_real, rel, cbytes)
        staged_bytes_by_target[rel] = cbytes

    # Record pre-patch Core manifest and verify live Core matches SYSTEM_VERSIONS.json BEFORE staging
    pre_tracked = collect_tracked_core_files(ws_real)
    pre_manifest_sha = compute_core_manifest_sha(pre_tracked)
    sv_check_path = sp_dir / "SYSTEM_VERSIONS.json"
    if sv_check_path.is_file():
        sv_pre_doc = read_json_file(sv_check_path, exit_on_bad_json=EXIT_USAGE)
        sv_tracked = sv_pre_doc.get("tracked_files")
        if isinstance(sv_tracked, dict) and compute_core_manifest_sha(sv_tracked) != pre_manifest_sha:
            raise NWUError(
                EXIT_CONFLICT,
                "TIER3_PRE_MANIFEST_DRIFT",
                "Live Core files drifted from SYSTEM_VERSIONS.json prior to Tier-3 staging/apply",
            )

    for ch in changes:
        rel = ch["target_relpath"]
        live_target = _assert_resolved_core_target(ws_real, rel)
        base_sha = ch["base_sha256"]
        if base_sha is None:
            if live_target.exists():
                raise NWUError(EXIT_CONFLICT, "TARGET_ALREADY_EXISTS", f"Target already exists on disk: {rel}")
        else:
            if not live_target.is_file() or sha256_file(live_target) != base_sha:
                raise NWUError(EXIT_CONFLICT, "BASE_SHA_MISMATCH", f"Live target {rel} does not match base_sha256")

    with tempfile.TemporaryDirectory(prefix=f"nwu_t3_stage_{patch_id}_") as tmp_dir:
        staging_root = resolve_real(tmp_dir)
        _copy_core_to_staging(ws_real, staging_root)
        for ch in changes:
            rel = ch["target_relpath"]
            st_target = resolve_real(staging_root / rel)
            if not is_within(st_target, staging_root):
                raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Staging target escapes root: {rel}")
            atomic_write_bytes(st_target, staged_bytes_by_target[rel], verify_readback=True)

        post_tracked = collect_tracked_core_files(staging_root)
        post_manifest_sha = compute_core_manifest_sha(post_tracked)
        is_doc_only = _is_pure_doc_tier3_patch(changes)
        test_info = _run_staging_test_suite(
            staging_root,
            doc_only=is_doc_only,
            include_parity=(is_doc_only and _has_behavioral_doc_tier3_patch(changes)),
        )

    # Acquire .system.lock as role="promoter"
    with NonBlockingFileLock(_system_lock_path(ws_real)):
        journal_path = assert_no_junction_escape(tier3_swap_journal_path(ws_real), pending_root)
        if journal_path.exists():
            raise NWUError(
                EXIT_LOCK_BUSY,
                "TIER3_RECOVERY_PENDING",
                "Incomplete Tier-3 swap journal detected; run 'integrity.py system-recover' first.",
            )

        live_leases, reaped_leases = reap_stale_helper_leases(ws_real)

        # Idempotency check under lock
        if applied_path.is_file():
            applied_doc = read_json_file(applied_path, exit_on_bad_json=EXIT_USAGE)
            live_now_sha = compute_core_manifest_sha(collect_tracked_core_files(ws_real))
            if live_now_sha == applied_doc.get("post_patch_manifest_sha256") or _targets_match_applied(applied_doc):
                return {
                    "status": "NOOP",
                    "patch_id": patch_id,
                    "message": "Patch already applied and target Core files verified",
                    "post_patch_manifest_sha256": live_now_sha,
                }

        # TOCTOU verification: re-verify candidate bundle digest over exact in-memory bytes + live Core manifest (Astra P1-5)
        in_memory_manifest = [
            {
                "target_relpath": ch["target_relpath"].replace("\\", "/"),
                "base_sha256": ch["base_sha256"],
                "result_sha256": sha256_bytes(staged_bytes_by_target[ch["target_relpath"].replace("\\", "/")]),
            }
            for ch in changes
        ]
        live_bundle_sha = _compute_candidate_bundle_sha(in_memory_manifest)
        if live_bundle_sha != proposal.get("candidate_bundle_sha256") or live_bundle_sha != qa_receipt.get("candidate_bundle_sha256"):
            raise NWUError(
                EXIT_CONFLICT,
                "TIER3_TOCTOU_CANDIDATE_DRIFT",
                "In-memory candidate bundle digest does not match approved proposal/QA receipt",
            )

        live_tracked_now = collect_tracked_core_files(ws_real)
        live_manifest_now = compute_core_manifest_sha(live_tracked_now)
        if live_manifest_now != pre_manifest_sha:
            raise NWUError(
                EXIT_CONFLICT,
                "TIER3_TOCTOU_MANIFEST_DRIFT",
                "Live Core manifest changed between staging and lock acquisition",
                {"pre_patch_manifest_sha256": pre_manifest_sha, "live_manifest_sha256": live_manifest_now},
            )
        for ch in changes:
            rel = ch["target_relpath"]
            live_target = _assert_resolved_core_target(ws_real, rel)
            base_sha = ch["base_sha256"]
            if base_sha is None:
                if live_target.exists():
                    raise NWUError(EXIT_CONFLICT, "TIER3_TOCTOU_TARGET_DRIFT", f"Target created concurrently: {rel}")
            else:
                if not live_target.is_file() or sha256_file(live_target) != base_sha:
                    raise NWUError(EXIT_CONFLICT, "TIER3_TOCTOU_TARGET_DRIFT", f"Target drifted concurrently: {rel}")

        # 3-Level capability-based Tier-3 quiescence (Adaptive Harness D1):
        # Level 1 (Non-blocking): pure descriptive docs OR presets/genres/<slug>.md unused by any active batch's novel.
        # Level 2 (Behavioral .md): behavioral contracts/rules/skills/stages/subagents -> check affected active batches/leases/WAL.
        # Level 3 (Code/Schema/Active Contract): .py, .schema.json, templates, or actively used presets -> require scoped quiescence.
        all_rels = [str(ch["target_relpath"]).replace("\\", "/").lower() for ch in changes]
        has_code_or_schema = any(
            r.endswith((".py", ".schema.json"))
            or r.startswith("novels/_template/")
            or r == "workflow/benchmark_protocol_g08.md"
            for r in all_rels
        )
        preset_slugs_touched = {
            Path(r).stem
            for r in all_rels
            if r.startswith("presets/genres/") and r.endswith(".md")
        }
        has_non_preset_behavioral = _has_behavioral_doc_tier3_patch(changes)
        is_pure_descriptive_only = _is_pure_doc_tier3_patch(changes) and not has_non_preset_behavioral
        is_presets_only = bool(preset_slugs_touched) and all(
            r.startswith("presets/genres/") and r.endswith(".md") for r in all_rels
        )

        in_progress_all = _find_in_progress_batches(ws_real)
        affected_in_progress: list[dict[str, str]] = []
        if has_code_or_schema:
            quiescence_level = "LEVEL_3_CODE_OR_ACTIVE_CONTRACT"
            affected_in_progress = list(in_progress_all)
        elif is_presets_only:
            for bp_item in in_progress_all:
                nd_p = ws_real / "novels" / bp_item["novel_id"]
                prof_p = nd_p / "NOVEL_PROFILE.json"
                used_slugs: set[str] = set()
                if prof_p.is_file():
                    try:
                        pdoc = read_json_file(prof_p, exit_on_bad_json=EXIT_GATE_BLOCKED)
                        if isinstance(pdoc.get("primary_genre"), str):
                            used_slugs.add(pdoc["primary_genre"].strip().lower())
                        for sm in pdoc.get("secondary_mixins") or []:
                            if isinstance(sm, str):
                                used_slugs.add(sm.strip().lower())
                        eff = pdoc.get("effective_config")
                        if isinstance(eff, dict):
                            sf = eff.get("seeded_from")
                            if isinstance(sf, str) and sf.strip():
                                used_slugs.add(sf.strip().lower())
                            elif isinstance(sf, dict):
                                if isinstance(sf.get("primary_genre"), str) and sf["primary_genre"].strip():
                                    used_slugs.add(sf["primary_genre"].strip().lower())
                                for sm in sf.get("secondary_mixins") or []:
                                    if isinstance(sm, str) and sm.strip():
                                        used_slugs.add(sm.strip().lower())
                                for sm in sf.get("presets") or []:
                                    if isinstance(sm, str) and sm.strip():
                                        used_slugs.add(sm.strip().lower())
                            elif isinstance(sf, list):
                                for sm in sf:
                                    if isinstance(sm, str) and sm.strip():
                                        used_slugs.add(sm.strip().lower())
                    except NWUError:
                        used_slugs.update(preset_slugs_touched)
                else:
                    # Missing NOVEL_PROFILE.json in an active novel must fail conservatively like unreadable profile
                    used_slugs.update(preset_slugs_touched)
                if used_slugs & preset_slugs_touched:
                    affected_in_progress.append(bp_item)
            quiescence_level = (
                "LEVEL_3_CODE_OR_ACTIVE_CONTRACT" if affected_in_progress else "LEVEL_1_NON_BLOCKING"
            )
        elif has_non_preset_behavioral:
            quiescence_level = "LEVEL_2_BEHAVIORAL_DOC"
            # If only stage-specific workflow/stages/W<n>_*.md files are touched, check active batches; global behavioral docs affect all active batches
            stage_only = all(r.startswith("workflow/stages/") and r.endswith(".md") for r in all_rels)
            if stage_only:
                touched_stage_prefixes = {
                    Path(r).name.split("_", 1)[0].upper() for r in all_rels if Path(r).name.upper().startswith("W")
                }
                for bp_item in in_progress_all:
                    bdir_p = ws_real / "novels" / bp_item["novel_id"] / "batches" / bp_item["batch_id"]
                    bstage = ""
                    if (bdir_p / "BATCH_STATE.json").is_file():
                        try:
                            bstage = str(read_json_file(bdir_p / "BATCH_STATE.json").get("stage") or "").upper()
                        except NWUError:
                            bstage = ""
                    if not bstage or not touched_stage_prefixes or any(bstage.startswith(spfx) for spfx in touched_stage_prefixes):
                        affected_in_progress.append(bp_item)
            else:
                affected_in_progress = list(in_progress_all)
        elif is_pure_descriptive_only:
            quiescence_level = "LEVEL_1_NON_BLOCKING"
        else:
            quiescence_level = "LEVEL_3_CODE_OR_ACTIVE_CONTRACT"
            affected_in_progress = list(in_progress_all)

        needs_quiescence = quiescence_level != "LEVEL_1_NON_BLOCKING"
        if needs_quiescence:
            live_helpers = [l for l in live_leases if l.get("role") == "helper"]
            # Check pending WAL intents (scoped to affected novels when presets-only, otherwise workspace-wide)
            from workflow.helpers._common import _iter_intent_files
            pending_intents: list[str] = []
            affected_novels = {b["novel_id"] for b in affected_in_progress} if is_presets_only else None
            novels_dir = ws_real / "novels"
            if novels_dir.is_dir():
                for child in sorted(novels_dir.iterdir()):
                    if child.is_dir() and child.name != "_template":
                        if affected_novels is not None and child.name not in affected_novels:
                            continue
                        for ip in _iter_intent_files(child):
                            pending_intents.append(ip.relative_to(ws_real).as_posix())
            if affected_in_progress or live_helpers or pending_intents:
                raise NWUError(
                    EXIT_GATE_BLOCKED,
                    "TIER3_QUIESCENT_BOUNDARY_BLOCKED",
                    f"Cannot promote {quiescence_level} patch while affected batches are in_progress, helper leases are live, or WAL intents are pending",
                    {
                        "quiescence_level": quiescence_level,
                        "in_progress_batches": affected_in_progress,
                        "live_helper_leases": live_helpers,
                        "pending_wal_intents": pending_intents,
                    },
                )

        # Back up originals to shared/system_patches/backups/<patch_id>/
        backups_dir = sp_dir / "backups" / patch_id
        assert_no_junction_escape(sp_dir / "backups", sp_dir)
        assert_no_junction_escape(backups_dir, sp_dir)
        if backups_dir.exists():
            shutil.rmtree(backups_dir)
        backups_dir.mkdir(parents=True, exist_ok=True)

        journal_changes: list[dict[str, Any]] = []
        for ch in changes:
            rel = ch["target_relpath"]
            live_target = _assert_resolved_core_target(ws_real, rel)
            existed = live_target.is_file()
            backup_rel: str | None = None
            if existed:
                orig_bytes = read_bytes_strict(live_target)
                backup_rel = rel
                atomic_write_bytes(backups_dir / backup_rel, orig_bytes, verify_readback=True)
            journal_changes.append(
                {
                    "target_relpath": rel,
                    "existed_before": existed,
                    "base_sha256": ch["base_sha256"],
                    "result_sha256": ch["result_sha256"],
                    "backup_relpath": backup_rel,
                }
            )

        # Compute deterministic target rules_version BEFORE writing swap journal so system-recover never double-bumps
        sv_path = sp_dir / "SYSTEM_VERSIONS.json"
        cur_rules_ver = int(read_json_file(sv_path, exit_on_bad_json=EXIT_USAGE).get("rules_version", 0)) if sv_path.is_file() else 0
        target_rules_ver = max(1, cur_rules_ver + 1)

        # Write durable crash-recovery swap journal BEFORE first live swap
        journal_doc = {
            "schema_version": 1,
            "patch_id": patch_id,
            "status": "SWAPPING",
            "summary": proposal.get("summary", ""),
            "target_rules_version": target_rules_ver,
            "pre_patch_manifest_sha256": pre_manifest_sha,
            "post_patch_manifest_sha256": post_manifest_sha,
            "backups_relpath": f"shared/system_patches/backups/{patch_id}",
            "pending_relpath": f"shared/system_patches/pending/{patch_id}",
            "qa_meta": qa_meta,
            "qa_receipt_sha256": qa_receipt_sha,
            "started_at": utc_now_iso(),
            "changes": journal_changes,
        }
        atomic_write_json(journal_path, journal_doc)

        # Optional test-only crash hook (active strictly when NWU_TEST_MODE=1)
        crash_after = None
        if os.environ.get("NWU_TEST_MODE") == "1":
            crash_env = os.environ.get("NWU_TEST_T3_CRASH_AFTER_INDEX")
            if crash_env is not None and crash_env.strip().lstrip("-").isdigit():
                crash_after = int(crash_env)
        if crash_after is not None and crash_after < 0:
            os._exit(99)

        # Atomic swap of every target file (re-verifying resolved Core allowlist!)
        for idx, ch in enumerate(changes):
            rel = ch["target_relpath"]
            live_target = _assert_resolved_core_target(ws_real, rel)
            actual_sha = atomic_write_bytes(live_target, staged_bytes_by_target[rel], verify_readback=True)
            if actual_sha != ch["result_sha256"]:
                raise NWUError(EXIT_IO, "TIER3_SWAP_SHA_MISMATCH", f"Readback SHA mismatch after swap for {rel}")
            if crash_after is not None and idx == crash_after:
                os._exit(99)

        # Post-swap Core manifest verification
        after_tracked = collect_tracked_core_files(ws_real)
        after_manifest_sha = compute_core_manifest_sha(after_tracked)
        if after_manifest_sha != post_manifest_sha:
            raise NWUError(
                EXIT_IO,
                "TIER3_POST_SWAP_MANIFEST_MISMATCH",
                f"Post-swap Core manifest {after_manifest_sha} != expected {post_manifest_sha}",
            )

        new_rules_ver = _update_system_versions_and_changelog(
            ws_real,
            patch_id=patch_id,
            summary=str(proposal.get("summary", "")),
            pre_manifest_sha=pre_manifest_sha,
            post_manifest_sha=post_manifest_sha,
            tracked_files=after_tracked,
            changes=changes,
            qa_meta=qa_meta,
            qa_receipt_sha=qa_receipt_sha,
            target_rules_version=target_rules_ver,
        )

        # Remove swap journal & pending dir after full verification
        try:
            journal_path.unlink()
            _fsync_dir(journal_path.parent)
        except OSError as exc:
            raise NWUError(
                EXIT_IO,
                "TIER3_JOURNAL_UNLINK_FAILED",
                f"Failed removing Tier-3 swap journal {journal_path}: {exc}",
            ) from exc
        shutil.rmtree(pending_dir, ignore_errors=True)
        hydration_refresh = maybe_refresh_core_hydration_zip(ws_real)

        return {
            "status": "APPLIED_VERIFIED",
            "patch_id": patch_id,
            "rules_version": new_rules_ver,
            "pre_patch_manifest_sha256": pre_manifest_sha,
            "post_patch_manifest_sha256": post_manifest_sha,
            "quiescence_level": quiescence_level,
            "quiescent_boundary_checked": needs_quiescence,
            "affected_in_progress_batches": affected_in_progress,
            "reaped_stale_leases": len(reaped_leases),
            "staging_tests": test_info,
            "changes_applied": len(changes),
            "core_hydration_zip_refresh": hydration_refresh,
        }


def cmd_system_recover(workspace: Path, args: Any) -> dict[str, Any]:
    """Promoter-role crash recovery for an interrupted Tier-3 swap journal."""
    patch_id = validate_identifier(args.patch_id, "--patch-id")
    ws_real = resolve_real(workspace)
    sp_dir = assert_no_junction_escape(ws_real / "shared" / "system_patches", ws_real)
    pending_root = assert_no_junction_escape(sp_dir / "pending", sp_dir)
    applied_root = assert_no_junction_escape(sp_dir / "applied", sp_dir)
    applied_path = assert_no_junction_escape(applied_root / f"{patch_id}.json", applied_root)

    with NonBlockingFileLock(_system_lock_path(ws_real)):
        reap_stale_helper_leases(ws_real)
        journal_path = assert_no_junction_escape(tier3_swap_journal_path(ws_real), pending_root)
        if not journal_path.is_file():
            return {
                "status": "NOOP",
                "patch_id": patch_id,
                "message": "No incomplete Tier-3 swap journal present",
            }

        journal = read_json_file(journal_path, exit_on_bad_json=EXIT_USAGE)
        if not isinstance(journal, dict):
            raise NWUError(EXIT_USAGE, "INVALID_SWAP_JOURNAL", "Swap journal is not a JSON object")
        if journal.get("patch_id") != patch_id:
            raise NWUError(
                EXIT_CONFLICT,
                "JOURNAL_PATCH_ID_MISMATCH",
                f"Active swap journal belongs to patch {journal.get('patch_id')!r}, not {patch_id!r}",
            )

        live_tracked = collect_tracked_core_files(ws_real)
        live_manifest_sha = compute_core_manifest_sha(live_tracked)
        post_manifest_sha = journal.get("post_patch_manifest_sha256")
        pre_manifest_sha = journal.get("pre_patch_manifest_sha256")
        changes = journal.get("changes", [])
        is_upgrade_zip = journal.get("kind") == "upgrade_zip"

        if is_upgrade_zip:
            sv_live_path = assert_no_junction_escape(sp_dir / "SYSTEM_VERSIONS.json", sp_dir)
            sv_res_sha = journal.get("sv_result_sha256")
            sv_matches_post = (
                isinstance(sv_res_sha, str)
                and sv_live_path.is_file()
                and sha256_file(sv_live_path) == sv_res_sha
            )
            extras_match_post = True
            for ch in changes:
                if ch.get("is_extra_doc") and not ch.get("removed"):
                    erel = str(ch.get("target_relpath", "")).replace("\\", "/")
                    if not _stdlib_is_upgrade_target(erel):
                        extras_match_post = False
                        break
                    ep = assert_no_junction_escape(ws_real / erel, ws_real)
                    if not ep.is_file() or sha256_file(ep) != ch.get("result_sha256"):
                        extras_match_post = False
                        break
            if live_manifest_sha == post_manifest_sha and sv_matches_post and extras_match_post:
                try:
                    journal_path.unlink()
                    _fsync_dir(journal_path.parent)
                except OSError as exc:
                    raise NWUError(EXIT_IO, "TIER3_JOURNAL_UNLINK_FAILED", f"Failed removing Tier-3 swap journal {journal_path}: {exc}") from exc
                return {
                    "status": "RECOVERED_FINALIZED",
                    "action": "finalized",
                    "kind": "upgrade_zip",
                    "patch_id": patch_id,
                    "manifest_sha256": live_manifest_sha,
                }
        elif live_manifest_sha == post_manifest_sha:
            # All files were already swapped cleanly before crash: idempotently finalize metadata
            rules_ver: int | None = None
            if not applied_path.is_file():
                rules_ver = _update_system_versions_and_changelog(
                    ws_real,
                    patch_id=patch_id,
                    summary=str(journal.get("summary", "")),
                    pre_manifest_sha=str(pre_manifest_sha),
                    post_manifest_sha=str(post_manifest_sha),
                    tracked_files=live_tracked,
                    changes=changes,
                    qa_meta=journal.get("qa_meta") or {},
                    qa_receipt_sha=journal.get("qa_receipt_sha256"),
                    target_rules_version=journal.get("target_rules_version"),
                )
            try:
                journal_path.unlink()
                _fsync_dir(journal_path.parent)
            except OSError as exc:
                raise NWUError(EXIT_IO, "TIER3_JOURNAL_UNLINK_FAILED", f"Failed removing Tier-3 swap journal {journal_path}: {exc}") from exc
            expected_pdir = assert_no_junction_escape(pending_root / patch_id, pending_root)
            if expected_pdir != pending_root and expected_pdir.is_dir():
                shutil.rmtree(expected_pdir, ignore_errors=True)
            return {
                "status": "RECOVERED_FINALIZED",
                "action": "finalized",
                "patch_id": patch_id,
                "rules_version": rules_ver,
                "manifest_sha256": live_manifest_sha,
            }

        # Roll back partial swap from backups/<patch_id>/ and delete newly created files
        backups_root = assert_no_junction_escape(sp_dir / "backups", sp_dir)
        backups_rel = journal.get("backups_relpath")
        if not isinstance(backups_rel, str) or not vs.is_safe_relative_path(backups_rel):
            raise NWUError(EXIT_IO, "INVALID_BACKUPS_RELPATH", "Swap journal has invalid backups_relpath")
        backups_dir = assert_no_junction_escape(ws_real / backups_rel, backups_root)

        # Pre-validate ALL backups, expected base_sha256, AND live target SHAs in memory BEFORE first live write!
        validated_restores: list[tuple[Path, bytes | None]] = []
        for ch in reversed(changes):
            rel = ch["target_relpath"].replace("\\", "/")
            if is_upgrade_zip:
                if not _stdlib_is_upgrade_target(rel):
                    raise NWUError(EXIT_CONFLICT, "CORE_ALLOWLIST_VIOLATION", f"Journal target outside upgrade allowlist: {rel}")
                live_target = assert_no_junction_escape(ws_real / rel, ws_real)
            else:
                if not _is_tracked_core_target(rel):
                    raise NWUError(EXIT_CONFLICT, "CORE_ALLOWLIST_VIOLATION", f"Journal target outside Core allowlist: {rel}")
                live_target = _assert_resolved_core_target(ws_real, rel)
            live_exists = live_target.is_file()
            live_sha = sha256_file(live_target) if live_exists else None
            if ch.get("existed_before"):
                if ch.get("removed"):
                    if live_exists and live_sha != ch.get("base_sha256"):
                        raise NWUError(
                            EXIT_CONFLICT,
                            "TIER3_RECOVERY_UNEXPECTED_LIVE_SHA",
                            f"Live target {rel} has unexpected out-of-band SHA {live_sha!r}; refusing to overwrite during Tier-3 recovery",
                        )
                else:
                    if not live_exists or live_sha not in {ch.get("base_sha256"), ch.get("result_sha256")}:
                        raise NWUError(
                            EXIT_CONFLICT,
                            "TIER3_RECOVERY_UNEXPECTED_LIVE_SHA",
                            f"Live target {rel} has unexpected out-of-band SHA {live_sha!r}; refusing to overwrite during Tier-3 recovery",
                        )
                brel = ch.get("backup_relpath")
                if not isinstance(brel, str) or not vs.is_safe_relative_path(brel):
                    raise NWUError(EXIT_IO, "MISSING_BACKUP_FILE", f"Missing backup path for {rel}")
                bpath = assert_no_junction_escape(backups_dir / brel, backups_dir)
                if not bpath.is_file():
                    raise NWUError(EXIT_IO, "MISSING_BACKUP_FILE", f"Backup file not found: {bpath}")
                bbytes = read_bytes_strict(bpath)
                expected_base = ch.get("base_sha256")
                if not isinstance(expected_base, str) or sha256_bytes(bbytes) != expected_base:
                    raise NWUError(
                        EXIT_IO,
                        "TIER3_BACKUP_SHA_MISMATCH",
                        f"Backup for {rel} does not match expected base_sha256 {expected_base!r}",
                    )
                validated_restores.append((live_target, bbytes))
            else:
                if live_exists and live_sha != ch.get("result_sha256"):
                    raise NWUError(
                        EXIT_CONFLICT,
                        "TIER3_RECOVERY_UNEXPECTED_LIVE_SHA",
                        f"Live target {rel} has unexpected out-of-band SHA {live_sha!r}; refusing to delete during Tier-3 recovery",
                    )
                validated_restores.append((live_target, None))

        if is_upgrade_zip:
            sv_live_path = assert_no_junction_escape(sp_dir / "SYSTEM_VERSIONS.json", sp_dir)
            sv_exists = sv_live_path.is_file()
            sv_live_sha = sha256_file(sv_live_path) if sv_exists else None
            if journal.get("sv_existed_before"):
                sv_base = journal.get("sv_base_sha256")
                sv_res = journal.get("sv_result_sha256")
                if not sv_exists or sv_live_sha not in {sv_base, sv_res}:
                    raise NWUError(
                        EXIT_CONFLICT,
                        "TIER3_RECOVERY_UNEXPECTED_LIVE_SHA",
                        f"SYSTEM_VERSIONS.json has unexpected out-of-band SHA {sv_live_sha!r}",
                    )
                sv_brel = journal.get("sv_backup_relpath")
                if not isinstance(sv_brel, str) or not vs.is_safe_relative_path(sv_brel):
                    raise NWUError(EXIT_IO, "MISSING_BACKUP_FILE", "Missing backup path for SYSTEM_VERSIONS.json")
                sv_bpath = assert_no_junction_escape(backups_dir / sv_brel, backups_dir)
                if not sv_bpath.is_file():
                    raise NWUError(EXIT_IO, "MISSING_BACKUP_FILE", f"Backup file not found: {sv_bpath}")
                sv_bbytes = read_bytes_strict(sv_bpath)
                if not isinstance(sv_base, str) or sha256_bytes(sv_bbytes) != sv_base:
                    raise NWUError(EXIT_IO, "TIER3_BACKUP_SHA_MISMATCH", "Backup for SYSTEM_VERSIONS.json SHA mismatch")
                validated_restores.append((sv_live_path, sv_bbytes))
            else:
                if sv_exists and sv_live_sha != journal.get("sv_result_sha256"):
                    raise NWUError(
                        EXIT_CONFLICT,
                        "TIER3_RECOVERY_UNEXPECTED_LIVE_SHA",
                        f"SYSTEM_VERSIONS.json has unexpected out-of-band SHA {sv_live_sha!r}",
                    )
                validated_restores.append((sv_live_path, None))

        for live_target, bbytes in validated_restores:
            if bbytes is not None:
                atomic_write_bytes(live_target, bbytes, verify_readback=True)
            elif live_target.is_file():
                live_target.unlink()
                _fsync_dir(live_target.parent)

        restored_manifest_sha = compute_core_manifest_sha(collect_tracked_core_files(ws_real))
        if restored_manifest_sha != pre_manifest_sha:
            raise NWUError(
                EXIT_IO,
                "TIER3_RECOVERY_MANIFEST_MISMATCH",
                f"Rolled-back Core manifest {restored_manifest_sha} != expected pre_patch_manifest_sha256 {pre_manifest_sha}",
                {"expected": pre_manifest_sha, "actual": restored_manifest_sha},
            )

        try:
            journal_path.unlink()
            _fsync_dir(journal_path.parent)
        except OSError as exc:
            raise NWUError(
                EXIT_IO,
                "TIER3_JOURNAL_UNLINK_FAILED",
                f"Failed removing Tier-3 swap journal {journal_path}: {exc}",
            ) from exc

        return {
            "status": "RECOVERED_ROLLED_BACK",
            "action": "rolled_back",
            "patch_id": patch_id,
            "manifest_sha256": restored_manifest_sha,
        }


def verify_egress_consent_for_files(
    novel_dir: Path,
    novel_id: str,
    service: str,
    target_files: list[Path],
) -> tuple[dict[str, Any], str, list[tuple[str, bytes, str]]]:
    """Offline code-enforced Data-Egress consent check for external/cloud uploads (e.g. nlm)."""
    staging_raw = novel_dir / "staging"
    if staging_raw.is_symlink():
        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Novel staging/ cannot be a symlink/junction: {staging_raw}")
    staging_root = assert_no_junction_escape(staging_raw, novel_dir)
    consent_path = assert_no_junction_escape(staging_root / "egress_consent.json", novel_dir)
    if not consent_path.is_file():
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "EGRESS_CONSENT_REQUIRED",
            f"Missing explicit Data-Egress consent receipt at {consent_path}. Cloud upload/staging blocked.",
        )
    consent_raw = read_bytes_strict(consent_path)
    consent_sha = sha256_bytes(consent_raw)
    try:
        consent_text = consent_raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise NWUError(EXIT_IO, "UTF8_DECODE_ERROR", f"Invalid UTF-8 in {consent_path}: {exc}") from exc
    if "\ufffd" in consent_text:
        raise NWUError(EXIT_IO, "REPLACEMENT_CHAR_ERROR", f"U+FFFD found in {consent_path}")
    try:
        receipt = strict_json_loads(consent_text)
    except (json.JSONDecodeError, ValueError) as exc:
        raise NWUError(EXIT_USAGE, "INVALID_EGRESS_CONSENT", f"Invalid JSON in {consent_path.name}: {exc}") from exc
    if (
        not isinstance(receipt, dict)
        or receipt.get("schema_version") != 1
        or not isinstance(receipt.get("novel_id"), str)
        or not isinstance(receipt.get("service"), str)
        or not receipt["service"].strip()
        or not isinstance(receipt.get("approved_at"), str)
        or not receipt["approved_at"].strip()
        or not isinstance(receipt.get("purpose"), str)
        or not receipt["purpose"].strip()
        or not isinstance(receipt.get("allowed_files"), list)
        or not receipt["allowed_files"]
    ):
        raise NWUError(
            EXIT_USAGE,
            "INVALID_EGRESS_CONSENT",
            "egress_consent.json must specify schema_version=1, novel_id, approved, service, approved_at, purpose, and non-empty allowed_files[].",
        )
    if receipt["novel_id"] != novel_id or receipt.get("approved") is not True:
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "EGRESS_CONSENT_REQUIRED",
            "Data-Egress consent receipt is not approved for this novel.",
        )
    if receipt["service"] != service:
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "EGRESS_SCOPE_MISMATCH",
            f"Consent service mismatch: receipt allows {receipt['service']!r}, requested {service!r}.",
        )

    allowed_map: dict[str, str] = {}
    for entry in receipt["allowed_files"]:
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("relpath"), str)
            or not vs.is_safe_relative_path(entry["relpath"])
            or not isinstance(entry.get("sha256"), str)
            or not HEX64_RE.match(entry["sha256"])
        ):
            raise NWUError(
                EXIT_USAGE,
                "INVALID_EGRESS_CONSENT",
                "Each allowed_files[] entry must have safe relative relpath and 64-hex sha256.",
            )
        rel_norm = Path(entry["relpath"].replace("\\", "/")).as_posix()
        allowed_map[rel_norm] = entry["sha256"]

    verified: list[dict[str, str]] = []
    snapshots: list[tuple[str, bytes, str]] = []
    nd_real = resolve_real(novel_dir)
    for tf in target_files:
        resolved = assert_no_junction_escape(tf, novel_dir)
        if not resolved.is_file():
            raise NWUError(EXIT_IO, "EGRESS_FILE_MISSING", f"Requested egress file missing: {resolved}")
        rel = resolved.relative_to(nd_real).as_posix()
        if rel not in allowed_map:
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "EGRESS_SCOPE_MISMATCH",
                f"File {rel!r} is NOT in allowed_files of egress_consent.json.",
            )
        raw_bytes = read_bytes_strict(resolved)
        live_sha = sha256_bytes(raw_bytes)
        if live_sha != allowed_map[rel]:
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "EGRESS_SCOPE_MISMATCH",
                f"SHA-256 drift detected on {rel!r}: expected {allowed_map[rel]}, live {live_sha}.",
            )
        verified.append({"relpath": rel, "sha256": live_sha})
        snapshots.append((rel, raw_bytes, live_sha))
    return {"status": "OK", "service": service, "novel_id": novel_id, "verified_files": verified}, consent_sha, snapshots


_EGRESS_RESERVED_NAMES = frozenset({
    "WORKFLOW_FEEDBACK_QUEUE.jsonl",
    "QA_LEDGER.jsonl",
    "egress_consent.json",
    "slice_manifest.json",
    "W3_MANIFEST.json",
    "review_pkg_manifest.json",
})


def cmd_check_egress_consent(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = validate_identifier(args.novel, "--novel")
    service = str(args.service or "").strip()
    if not service:
        raise NWUError(EXIT_USAGE, "INVALID_SERVICE", "--service must be non-empty.")
    nd = get_novel_dir(workspace, novel_id)
    targets = [check_input_path(f, workspace, novel_id=novel_id) for f in args.files]

    def _run_egress() -> dict[str, Any]:
        res, consent_sha, snapshots = verify_egress_consent_for_files(nd, novel_id, service, targets)
        staging_raw = nd / "staging"
        if staging_raw.is_symlink():
            raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Novel staging/ cannot be a symlink/junction: {staging_raw}")
        staging_root = assert_no_junction_escape(staging_raw, nd)
        target_reals = [resolve_real(t) for t in targets]

        # Pre-validate ALL output paths BEFORE any delete or write!
        chunks_dir: Path | None = None
        if args.stage_chunks_dir:
            chunks_raw = Path(args.stage_chunks_dir) if Path(args.stage_chunks_dir).is_absolute() else (workspace / args.stage_chunks_dir)
            chunks_dir = assert_no_junction_escape(chunks_raw, staging_root)
            if os.path.normcase(os.fspath(resolve_real(chunks_dir))) == os.path.normcase(os.fspath(resolve_real(staging_root))):
                raise NWUError(
                    EXIT_USAGE,
                    "EGRESS_STAGE_DIR_INVALID",
                    "--stage-chunks-dir must point to a dedicated subdirectory inside staging/, not staging/ itself.",
                )
            if chunks_dir.exists() or os.path.islink(chunks_dir):
                if chunks_dir.is_symlink() or not chunks_dir.is_dir():
                    raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"--stage-chunks-dir is not a clean directory: {chunks_dir}")
                assert_no_junction_escape(chunks_dir, staging_root)
            chunks_real = resolve_real(chunks_dir)
            for tr in target_reals:
                if is_within(tr, chunks_real):
                    raise NWUError(
                        EXIT_CONFLICT,
                        "EGRESS_STAGE_OVERLAPS_INPUT",
                        f"--stage-chunks-dir {chunks_dir} overlaps consented input file {tr}; choose a disjoint staging subdirectory.",
                    )

        bind_path: Path | None = None
        if args.write_binding:
            bp_raw = Path(args.write_binding) if Path(args.write_binding).is_absolute() else (workspace / args.write_binding)
            bind_path = assert_no_junction_escape(bp_raw, staging_root)
            if bind_path.name in _EGRESS_RESERVED_NAMES:
                raise NWUError(
                    EXIT_CONFLICT,
                    "EGRESS_BINDING_OVERWRITES_PROTECTED",
                    f"--write-binding cannot overwrite reserved workflow file: {bind_path.name}",
                )
            bind_real = resolve_real(bind_path)
            for tr in target_reals:
                if os.path.normcase(os.fspath(bind_real)) == os.path.normcase(os.fspath(tr)):
                    raise NWUError(
                        EXIT_CONFLICT,
                        "EGRESS_BINDING_OVERLAPS_INPUT",
                        "--write-binding cannot overwrite a consented source file.",
                    )
            if bind_path.is_dir():
                raise NWUError(
                    EXIT_CONFLICT,
                    "EGRESS_BINDING_IS_DIRECTORY",
                    "--write-binding cannot target an existing directory.",
                )
            if chunks_dir is not None and (
                is_within(bind_real, resolve_real(chunks_dir)) or is_within(resolve_real(chunks_dir), bind_real)
            ):
                raise NWUError(
                    EXIT_CONFLICT,
                    "EGRESS_BINDING_INSIDE_STAGE_DIR",
                    "--write-binding cannot overlap or be an ancestor of --stage-chunks-dir.",
                )

        existing_doc: dict[str, Any] = {}
        if bind_path is not None and bind_path.is_file():
            try:
                parsed_prev = read_json_file(bind_path, exit_on_bad_json=EXIT_IO)
            except NWUError as exc:
                raise NWUError(
                    EXIT_IO,
                    "INVALID_EXISTING_EGRESS_BINDING",
                    f"Existing egress binding is corrupt or unreadable ({bind_path}): {exc.message}",
                ) from exc
            if not isinstance(parsed_prev, dict):
                raise NWUError(
                    EXIT_IO,
                    "INVALID_EXISTING_EGRESS_BINDING",
                    f"Existing egress binding must be a JSON object: {bind_path}",
                )
            if parsed_prev.get("archived_bindings") is not None and not isinstance(parsed_prev.get("archived_bindings"), list):
                raise NWUError(
                    EXIT_IO,
                    "INVALID_EXISTING_EGRESS_BINDING",
                    f"Existing egress binding has non-list archived_bindings: {bind_path}",
                )
            if parsed_prev.get("remote_sources") is not None and not isinstance(parsed_prev.get("remote_sources"), dict):
                raise NWUError(
                    EXIT_IO,
                    "INVALID_EXISTING_EGRESS_BINDING",
                    f"Existing egress binding has non-object remote_sources: {bind_path}",
                )
            if parsed_prev.get("query_receipts") is not None and not isinstance(parsed_prev.get("query_receipts"), list):
                raise NWUError(
                    EXIT_IO,
                    "INVALID_EXISTING_EGRESS_BINDING",
                    f"Existing egress binding has non-list query_receipts: {bind_path}",
                )
            prev_nid = parsed_prev.get("novel_id")
            prev_svc = parsed_prev.get("service")
            if (prev_nid is not None and prev_nid != novel_id) or (prev_svc is not None and prev_svc != service):
                raise NWUError(
                    EXIT_CONFLICT,
                    "EGRESS_BINDING_SCOPE_CONFLICT",
                    f"Existing egress binding {bind_path} belongs to ({prev_nid!r}, {prev_svc!r}), refusing to overwrite with ({novel_id!r}, {service!r}). Use a separate binding file path.",
                )
            existing_doc = parsed_prev

        if chunks_dir is not None:
            if chunks_dir.is_dir():
                existing_entries = sorted(chunks_dir.iterdir(), key=lambda p: p.name)
                if existing_entries:
                    for cur_root, dirs, files in os.walk(chunks_dir, followlinks=False):
                        cp = Path(cur_root)
                        for nm in (*dirs, *files):
                            assert_no_junction_escape(cp / nm, chunks_dir)
                        for fn in files:
                            if fn in _EGRESS_RESERVED_NAMES:
                                raise NWUError(
                                    EXIT_CONFLICT,
                                    "EGRESS_STAGE_CONTAINS_PROTECTED",
                                    f"Refusing to clean --stage-chunks-dir containing reserved workflow file: {fn}",
                                )
                    if not getattr(args, "clean_stage", False):
                        raise NWUError(
                            EXIT_CONFLICT,
                            "EGRESS_STAGE_DIR_NOT_EMPTY",
                            f"--stage-chunks-dir {chunks_dir} contains unapproved leftover entries; use a fresh directory or pass --clean-stage.",
                            {"existing_entries": [e.name for e in existing_entries[:50]]},
                        )
                    for entry in existing_entries:
                        if entry.is_dir():
                            shutil.rmtree(entry)
                        else:
                            entry.unlink()
            chunks_dir.mkdir(parents=True, exist_ok=True)
            basenames = [Path(rel).name for rel, _raw, _sha in snapshots]
            has_dup_basename = len({b.lower() for b in basenames}) != len(basenames)
            staged_targets: list[str] = []
            staged_manifest: list[dict[str, Any]] = []
            expected_staged_map: dict[str, tuple[str, int]] = {}
            for idx, (rel, raw_bytes, f_sha) in enumerate(snapshots):
                rel_dest = Path(rel) if has_dup_basename else Path(Path(rel).name)
                dest = assert_no_junction_escape(chunks_dir / rel_dest, chunks_dir)
                dest.parent.mkdir(parents=True, exist_ok=True)
                atomic_write_bytes(dest, raw_bytes, verify_readback=True)
                staged_rel = rel_dest.as_posix()
                expected_staged_map[os.path.normcase(staged_rel)] = (f_sha, len(raw_bytes))
                res["verified_files"][idx]["staged_relpath"] = staged_rel
                staged_targets.append(staged_rel)
                staged_manifest.append(
                    {"relpath": rel, "staged_relpath": staged_rel, "sha256": f_sha, "bytes": len(raw_bytes)}
                )
            actual_entries = [p for p in chunks_dir.rglob("*") if p.is_file() or p.is_symlink()]
            actual_map: dict[str, tuple[str, int]] = {}
            for ap in actual_entries:
                if ap.is_symlink() or not ap.is_file():
                    raise NWUError(EXIT_CONFLICT, "EGRESS_STAGE_DIR_CONTAMINATED", f"Non-regular file inside stage dir: {ap.name}")
                ap_rel = os.path.normcase(ap.relative_to(chunks_dir).as_posix())
                ap_bytes = read_bytes_strict(ap)
                actual_map[ap_rel] = (sha256_bytes(ap_bytes), len(ap_bytes))
            if actual_map != expected_staged_map:
                raise NWUError(
                    EXIT_CONFLICT,
                    "EGRESS_STAGE_DIR_CONTAMINATED",
                    f"Staged directory contents/digests drifted from verified manifest (expected {len(expected_staged_map)}, found {len(actual_map)}).",
                )
            res["staged_chunks_dir"] = str(chunks_dir)
            res["staged_files"] = staged_targets
            res["staged_manifest"] = staged_manifest
        if bind_path is not None:
            req_nb_id = str(args.notebook_id or "").strip()
            prev_same_scope = (
                existing_doc.get("novel_id") == novel_id
                and existing_doc.get("service") == service
            )
            prev_nb_id = str(existing_doc.get("notebook_id") or "").strip() if prev_same_scope else ""
            effective_nb_id = req_nb_id or prev_nb_id
            remote_sources: dict[str, Any] = {}
            query_receipts: list[Any] = []
            archived_bindings: list[Any] = list(existing_doc.get("archived_bindings") or []) if prev_same_scope else []
            if prev_same_scope:
                prev_remote = existing_doc.get("remote_sources")
                prev_queries = existing_doc.get("query_receipts")
                if not prev_nb_id or not req_nb_id or prev_nb_id == req_nb_id:
                    if isinstance(prev_remote, dict):
                        remote_sources = dict(prev_remote)
                    if isinstance(prev_queries, list):
                        query_receipts = list(prev_queries)
                elif isinstance(prev_remote, dict) or isinstance(prev_queries, list):
                    archived_bindings.append({
                        "notebook_id": prev_nb_id,
                        "bound_at": existing_doc.get("bound_at"),
                        "remote_sources": dict(prev_remote) if isinstance(prev_remote, dict) else {},
                        "query_receipts": list(prev_queries) if isinstance(prev_queries, list) else [],
                    })
            binding_doc: dict[str, Any] = dict(existing_doc) if prev_same_scope else {}
            binding_doc.update(
                {
                    "schema_version": 1,
                    "novel_id": novel_id,
                    "service": service,
                    "notebook_id": effective_nb_id,
                    "consent_sha256": consent_sha,
                    "verified_files": res["verified_files"],
                    "remote_sources": remote_sources,
                    "query_receipts": query_receipts,
                    "bound_at": utc_now_iso(),
                }
            )
            if archived_bindings:
                binding_doc["archived_bindings"] = archived_bindings
            bind_path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_json(bind_path, binding_doc)
            res["binding_path"] = str(bind_path)
            res["binding_merged_existing"] = bool(prev_same_scope and (remote_sources or query_receipts))
        return res

    if args.stage_chunks_dir or args.write_binding:
        with novel_commit_lock(nd):
            return _run_egress()
    return _run_egress()


# ---------------------------------------------------------------------------
# CLI Argument Parser & Entrypoint
# ---------------------------------------------------------------------------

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

    inc_tracked: dict[str, dict[str, Any]] = inc_sv["tracked_files"]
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
        if erel in _UPGRADE_EXTRA_CORE_DOCS or (erel.startswith("docs/") and _stdlib_is_upgrade_target(erel)):
            extra_updates[erel] = members[erel]

    sp_dir = assert_no_junction_escape(ws_real / "shared" / "system_patches", ws_real)
    sv_live_path = sp_dir / "SYSTEM_VERSIONS.json"
    old_tracked: dict[str, Any] = {}
    old_release = None
    def _classify_upgrade_live() -> tuple[dict[str, Any], Any, list[str], list[str], list[str], list[str]]:
        o_tracked: dict[str, Any] = {}
        o_release: Any = None
        if sv_live_path.is_file():
            o_sv = read_json_file(sv_live_path, exit_on_bad_json=EXIT_USAGE)
            if isinstance(o_sv, dict):
                o_tracked = o_sv.get("tracked_files") if isinstance(o_sv.get("tracked_files"), dict) else {}
                o_release = o_sv.get("release_version")
        a_files: list[str] = []
        u_files: list[str] = []
        uc_files: list[str] = []
        for rel, payload in sorted(incoming_payloads.items()):
            live_p = _assert_resolved_core_target(ws_real, rel)
            if not live_p.exists():
                a_files.append(rel)
            elif sha256_file(live_p) != sha256_bytes(payload):
                u_files.append(rel)
            else:
                uc_files.append(rel)
        for rel, payload in sorted(extra_updates.items()):
            live_p = assert_no_junction_escape(ws_real / rel, ws_real)
            if not live_p.exists():
                a_files.append(rel)
            elif sha256_file(live_p) != sha256_bytes(payload):
                u_files.append(rel)
            else:
                uc_files.append(rel)
        r_files = sorted(
            rel
            for rel in o_tracked
            if rel not in incoming_payloads
            and _is_tracked_core_target(rel)
            and (ws_real / rel).is_file()
        )
        return o_tracked, o_release, a_files, u_files, uc_files, r_files

    if check_only:
        _ot, old_release, added_files, updated_files, unchanged_files, removed_files = _classify_upgrade_live()
        return {
            "status": "OK",
            "check_only": True,
            "operation": "integrity.upgrade-zip",
            "zip_path": str(zip_path),
            "zip_sha256": sha256_file(zip_path),
            "from_release_version": old_release,
            "to_release_version": inc_sv.get("release_version"),
            "incoming_manifest_sha256": inc_manifest_sha,
            "added_count": len(added_files),
            "updated_count": len(updated_files),
            "removed_count": len(removed_files),
            "unchanged_count": len(unchanged_files),
            "added_files": added_files[:50],
            "updated_files": updated_files[:50],
            "removed_files": removed_files[:50],
            "novels_copied": 0,
            "user_data_untouched": True,
        }

    with NonBlockingFileLock(_system_lock_path(ws_real)):
        old_tracked, old_release, added_files, updated_files, unchanged_files, removed_files = _classify_upgrade_live()
        live_leases, _reaped_leases = reap_stale_helper_leases(ws_real)
        live_helpers = [l for l in live_leases if l.get("role") == "helper"]
        pending_root = assert_no_junction_escape(sp_dir / "pending", sp_dir)
        journal_path = assert_no_junction_escape(tier3_swap_journal_path(ws_real), pending_root)
        if journal_path.exists():
            raise NWUError(
                EXIT_LOCK_BUSY,
                "TIER3_RECOVERY_PENDING",
                "Incomplete Tier-3 swap journal detected; run 'integrity.py system-recover' before upgrading.",
            )
        in_progress = _find_in_progress_batches(ws_real)
        from workflow.helpers._common import _iter_intent_files
        pending_intents: list[str] = []
        novels_dir = ws_real / "novels"
        if novels_dir.is_dir():
            for child in sorted(novels_dir.iterdir()):
                if child.is_dir() and child.name != "_template":
                    for ip in _iter_intent_files(child):
                        pending_intents.append(ip.relative_to(ws_real).as_posix())
        if in_progress or live_helpers or pending_intents:
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "UPGRADE_QUIESCENCE_BLOCKED",
                "Cannot upgrade Core files while batches are in_progress, helper leases are live, or WAL intents are pending.",
                {
                    "in_progress_batches": in_progress,
                    "live_helper_leases": live_helpers,
                    "pending_wal_intents": pending_intents,
                },
            )

        pre_manifest_sha = compute_core_manifest_sha(collect_tracked_core_files(ws_real))
        now = utc_now_iso()
        ts_compact = now.replace("-", "").replace(":", "").replace("T", "_").split(".")[0].rstrip("Z")
        backup_id = f"upgrade_{ts_compact}_{inc_manifest_sha[:8]}"
        backups_root = assert_no_junction_escape(sp_dir / "backups", sp_dir)
        backup_dir = assert_no_junction_escape(backups_root / backup_id, backups_root)
        backup_dir.mkdir(parents=True, exist_ok=True)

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
            "from_release_version": old_release,
            "to_release_version": inc_sv.get("release_version"),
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
                f"Post-upgrade Core manifest ({after_manifest_sha}) != incoming ({inc_manifest_sha}); run 'integrity.py system-recover --patch-id {backup_id}'",
            )
        if crash_stage == "before_journal_unlink":
            os._exit(99)

        try:
            journal_path.unlink()
            _fsync_dir(journal_path.parent)
        except OSError as exc:
            raise NWUError(
                EXIT_IO,
                "TIER3_JOURNAL_UNLINK_FAILED",
                f"Failed removing upgrade swap journal {journal_path}: {exc}",
            ) from exc

        hydration_refresh = maybe_refresh_core_hydration_zip(ws_real)
        return {
            "status": "UPGRADED_VERIFIED",
            "operation": "integrity.upgrade-zip",
            "patch_id": backup_id,
            "zip_path": str(zip_path),
            "zip_sha256": sha256_file(zip_path),
            "from_release_version": old_release,
            "to_release_version": inc_sv.get("release_version"),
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
_CORE_HYDRATION_SKIP_TOP = frozenset({
    ".git",
    "user_config",
    "assets",
    "releases",
    "_drive_superseded",
    "_gemini_tasks",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
})
_CORE_HYDRATION_SKIP_PARTS = frozenset({
    "__pycache__",
    ".git",
    ".tmp.driveupload",
    ".tmp.drivedownload",
    "_drive_superseded",
    "_gemini_tasks",
})
_CORE_HYDRATION_SKIP_NAMES = frozenset({
    "desktop.ini",
    "thumbs.db",
    ".ds_store",
    ".gitignore",
    ".gitattributes",
    ".active_helpers.json",
    ".system.lock",
})


def collect_core_hydration_files(workspace: Path) -> tuple[dict[str, Any], str, dict[str, bytes], int, int]:
    """Collect 100% of SYSTEM_VERSIONS tracked files + static operational non-manifest files."""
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
        if not _stdlib_is_safe_rel(rel) or not isinstance(meta, dict):
            raise NWUError(EXIT_USAGE, "INVALID_SYSTEM_VERSIONS", f"Invalid tracked_files entry: {rel!r}")
        fp = assert_no_junction_escape(ws_real / rel, ws_real)
        if not fp.is_file() or fp.is_symlink():
            raise NWUError(EXIT_CONFLICT, "SYSTEM_MANIFEST_DRIFT", f"Tracked file missing on disk: {rel}")
        raw = read_bytes_strict(fp)
        if sha256_bytes(raw) != meta.get("sha256"):
            raise NWUError(EXIT_CONFLICT, "SYSTEM_MANIFEST_DRIFT", f"Tracked file SHA drift for {rel}")
        collected[rel] = raw
    tracked_count = len(collected)

    for fp in sorted(ws_real.rglob("*")):
        if not fp.is_file() or fp.is_symlink():
            continue
        rel_p = fp.relative_to(ws_real)
        parts = rel_p.parts
        if not parts:
            continue
        if parts[0] in _CORE_HYDRATION_SKIP_TOP:
            continue
        if any(pt in _CORE_HYDRATION_SKIP_PARTS for pt in parts):
            continue
        if parts[0] == "novels" and (len(parts) < 2 or parts[1] != "_template"):
            continue
        if parts[0] == ".github" and len(parts) >= 2 and parts[1] == "workflows":
            continue
        if fp.name.lower() in _CORE_HYDRATION_SKIP_NAMES or fp.suffix.lower() in {".pdf", ".pyc", ".pyo"}:
            continue
        rel = rel_p.as_posix()
        if rel in collected:
            continue
        if rel.startswith(("shared/system_patches/backups/", "shared/system_patches/applied/", "shared/system_patches/pending/")):
            if fp.name != ".gitkeep":
                continue
        if fp.name.startswith(".") and ".tmp." in fp.name:
            continue
        assert_no_junction_escape(fp, ws_real)
        collected[rel] = read_bytes_strict(fp)

    extra_count = len(collected) - tracked_count
    return sv_doc, sv_sha, dict(sorted(collected.items())), tracked_count, extra_count


def build_core_hydration_zip(workspace: Path, out_zip: Path | None = None) -> dict[str, Any]:
    """Build deterministic _gemini_tasks/CORE_HYDRATION.zip with full static operational set & CRC readback."""
    ws_real = resolve_real(workspace)
    sv_doc, sv_sha, files_map, tracked_count, extra_count = collect_core_hydration_files(ws_real)
    target_zip = out_zip if out_zip is not None else (ws_real / "_gemini_tasks" / "CORE_HYDRATION.zip")
    if not target_zip.is_absolute():
        target_zip = ws_real / target_zip
    assert_no_junction_escape(target_zip, ws_real)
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
        mi.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(mi, meta_bytes)
        for rel, raw in files_map.items():
            zi = zipfile.ZipInfo(rel, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, raw)
    zip_bytes = buf.getvalue()
    zip_sha = atomic_write_bytes(target_zip, zip_bytes, verify_readback=True)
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

    members: dict[str, bytes] = {}
    total_uncompressed = 0
    try:
        with zipfile.ZipFile(zip_path, mode="r") as zf:
            seen_names: set[str] = set()
            seen_norm_names: set[str] = set()
            for info in zf.infolist():
                name = info.filename
                if info.is_dir():
                    continue
                norm_key = PurePosixPath(name.replace("\\", "/")).as_posix().casefold()
                if name in seen_names or norm_key in seen_norm_names:
                    raise NWUError(EXIT_CONFLICT, "CORE_ZIP_DUPLICATE_MEMBER", f"Duplicate or case-colliding ZIP member: {name}")
                seen_names.add(name)
                seen_norm_names.add(norm_key)
                unix_mode = (info.external_attr >> 16) & 0o170000
                if unix_mode == stat.S_IFLNK:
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
                data = zf.read(info)
                if len(data) > _CORE_HYDRATION_MAX_FILE_BYTES:
                    raise NWUError(EXIT_CONFLICT, "CORE_ZIP_DECOMPRESSION_LIMIT", f"Actual member size exceeds limit: {name}")
                members[name] = data
    except zipfile.BadZipFile as exc:
        raise NWUError(EXIT_CONFLICT, "CORE_ZIP_CORRUPT", f"Corrupt Core hydration ZIP: {exc}") from exc

    if _CORE_HYDRATION_META_NAME not in members:
        raise NWUError(EXIT_CONFLICT, "CORE_ZIP_MISSING_META", "Core hydration ZIP missing _CORE_HYDRATION_META.json")
    meta_doc = strict_json_loads(members.pop(_CORE_HYDRATION_META_NAME).decode("utf-8", errors="strict"))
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

    target_dir.mkdir(parents=True, exist_ok=True)
    target_real = resolve_real(target_dir)
    for rel, raw in sorted(members.items()):
        dest = assert_no_junction_escape(target_real / rel, target_real)
        dest.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_bytes(dest, raw, verify_readback=True)

    # Always write exact live SYSTEM_VERSIONS.json bytes
    sv_dest = assert_no_junction_escape(target_real / "shared/system_patches/SYSTEM_VERSIONS.json", target_real)
    sv_dest.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(sv_dest, live_sv_bytes, verify_readback=True)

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
            Path(args.zip).resolve(),
            Path(args.target_dir).resolve(),
            live_system_versions_path=Path(args.live_system_versions).resolve(),
        )
    if action == "check-live-manifest":
        assert workspace is not None
        if not getattr(args, "live_system_versions", None):
            raise NWUError(EXIT_USAGE, "MISSING_LIVE_SV", "check-live-manifest requires --live-system-versions")
        return check_live_manifest_parity(workspace, live_system_versions_path=Path(args.live_system_versions).resolve())
    raise NWUError(EXIT_USAGE, "INVALID_ACTION", f"Unsupported core-hydration-zip action: {action}")


def build_parser() -> NWUArgumentParser:
    parser = NWUArgumentParser(prog="integrity.py", description="NWU Integrity, Gates & Tier-3 System Patch CLI")
    add_global_flags(parser, suppress_defaults=False)
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_sha = sub.add_parser("sha256", help="Compute and optionally verify file SHA-256")
    add_global_flags(p_sha, suppress_defaults=True)
    p_sha.add_argument("--file", required=True, help="Target file path")
    p_sha.add_argument("--expect", default=None, help="Expected 64-char hex SHA-256")

    p_w2 = sub.add_parser("verify-w2-zip", help="Verify W2 3-file ZIP, lineage, ceo_lock, and watchlist")
    add_global_flags(p_w2, suppress_defaults=True)
    p_w2.add_argument("--novel", required=True, help="Novel ID")
    p_w2.add_argument("--batch", required=True, help="Batch ID")
    p_w2.add_argument("--zip", required=True, help="W2 3-file ZIP path")
    p_w2.add_argument("--delivery-receipt", required=True, help="Delivery receipt JSON path (in batch deliveries/)")
    p_w2.add_argument("--w2-decisions", required=True, help="W2 decisions JSON path")

    p_pw2 = sub.add_parser("project-w2-delivery", help="Serialize W2 delivery bundle for any external adapter or agent_direct")
    add_global_flags(p_pw2, suppress_defaults=True)
    p_pw2.add_argument("--novel", required=True, help="Novel ID")
    p_pw2.add_argument("--batch", required=True, help="Batch ID")
    p_pw2.add_argument("--out-dir", required=True, help="Target empty/new delivery folder inside batches/<id>/deliveries/")
    p_pw2.add_argument("--adapter", default=None, choices=["tbl", "ainiee", "linguagacha", "galtransl", "generic_csv_md", "custom", "agent_direct"], help="Target W3 adapter ID (defaults to batch w3_adapter)")
    p_pw2.add_argument("--adapter-config", default=None, help="Declarative JSON config path (required for --adapter custom; 0 Python execution)")
    p_pw2.add_argument("--style-file", default=None, help="Optional style Markdown file inside novels/<id>/ (defaults to CANON_STYLE.md)")

    p_w2d = sub.add_parser("verify-w2-delivery", help="Verify W2 artifacts (legacy 3-file TBL or adapter-projected bundle, optional ZIP)")
    add_global_flags(p_w2d, suppress_defaults=True)
    p_w2d.add_argument("--novel", required=True, help="Novel ID")
    p_w2d.add_argument("--batch", required=True, help="Batch ID")
    p_w2d.add_argument("--out-dir", required=True, help="Target delivery folder inside batches/<id>/deliveries/")
    p_w2d.add_argument("--delivery-receipt", required=True, help="Delivery receipt JSON path (in batch deliveries/)")
    p_w2d.add_argument("--w2-decisions", required=True, help="W2 decisions JSON path")
    p_w2d.add_argument("--out-zip", default=None, help="Optional W2 ZIP path inside batch deliveries/")
    p_w2d.add_argument("--adapter", default=None, choices=["tbl", "ainiee", "linguagacha", "galtransl", "generic_csv_md", "custom", "agent_direct"], help="Optional explicit W3 adapter ID")

    p_raw0 = sub.add_parser("intake-raw0", help="Intake RAW0 translation output with W4 gate checks")
    add_global_flags(p_raw0, suppress_defaults=True)
    p_raw0.add_argument("--novel", required=True, help="Novel ID")
    p_raw0.add_argument("--batch", required=True, help="Batch ID")
    p_raw0.add_argument("--raw0", required=True, help="Incoming RAW0 UTF-8 text file")
    p_raw0.add_argument("--delivery-id", required=True, help="Verified W2 delivery_id")
    p_raw0.add_argument("--origin", default=None, choices=["external_tbl", "external_adapter", "w3_direct"], help="Optional explicit RAW0 origin lane")
    p_raw0.add_argument("--session", default=None, help="Optional W4 session ID for W3->W4 contamination guard")

    p_vw3 = sub.add_parser("validate-w3-chunk", help="Validate W3_DIRECT zh->vi chunk output (ratio, headings, 0 CJK, repetition, newterms)")
    add_global_flags(p_vw3, suppress_defaults=True)
    p_vw3.add_argument("--novel", required=True, help="Novel ID")
    p_vw3.add_argument("--batch", required=True, help="Batch ID")
    p_vw3.add_argument("--chunk-id", required=True, help="Target chunk_id")
    p_vw3.add_argument("--attempt-id", type=int, required=True, help="Active attempt_id")
    p_vw3.add_argument("--lane-generation", type=int, required=True, help="Active w3_lane_generation")
    p_vw3.add_argument("--output", default=None, help="Optional chunk output path inside batch staging/")
    p_vw3.add_argument("--newterms", default=None, help="Optional 3-col newterms TSV path inside batch staging/")
    p_vw3.add_argument("--allow-cjk-terms", default=None, help="Optional comma-separated allowed CJK exception strings")
    p_vw3.add_argument("--check-only", action="store_true", help="Validate chunk output read-only without mutating BATCH_STATE or W3_MANIFEST")
    p_vw3.add_argument("--verbose", action="store_true", help="Include full continuity_pin metadata in --check-only stdout")

    p_mw3 = sub.add_parser("merge-w3-direct", help="Re-hash, stitch validated W3_DIRECT chunks into staging RAW0, merge newterms & queue feedback")
    add_global_flags(p_mw3, suppress_defaults=True)
    p_mw3.add_argument("--novel", required=True, help="Novel ID")
    p_mw3.add_argument("--batch", required=True, help="Batch ID")

    p_bg = sub.add_parser("bridge-guard", help="Check Bridge Guard for UNRESOLVED/WITNESS source authority")
    add_global_flags(p_bg, suppress_defaults=True)
    p_bg.add_argument("--novel", required=True, help="Novel ID")
    p_bg.add_argument("--edition", default=None, help="Edition ID (defaults to primary_edition_id)")
    p_bg.add_argument("--range", default=None, help="Optional chapter range expression")
    p_bg.add_argument("--allow-unresolved-source", action="store_true", help="Explicit owner override to proceed on UNRESOLVED/WITNESS source (requires --reason)")
    p_bg.add_argument("--reason", default=None, help="Explicit CEO/user reason paired with --allow-unresolved-source")

    p_eg = sub.add_parser("check-egress-consent", help="Verify Data-Egress consent receipt before external/cloud upload")
    add_global_flags(p_eg, suppress_defaults=True)
    p_eg.add_argument("--novel", required=True, help="Novel ID")
    p_eg.add_argument("--service", required=True, help="Target external/cloud service name (e.g. nlm)")
    p_eg.add_argument("--files", nargs="+", required=True, help="Files inside novels/<id>/ requested for egress")
    p_eg.add_argument("--stage-chunks-dir", default=None, help="Optional empty subdirectory under staging/ to copy verified files")
    p_eg.add_argument("--clean-stage", action="store_true", help="Explicitly remove stale entries inside --stage-chunks-dir before staging")
    p_eg.add_argument("--write-binding", default=None, help="Optional binding receipt path under staging/")
    p_eg.add_argument("--notebook-id", default=None, help="Optional external notebook/session ID")

    p_a51 = sub.add_parser("check-a51", help="Verify Gate A51 before closing W4")
    add_global_flags(p_a51, suppress_defaults=True)
    p_a51.add_argument("--novel", required=True, help="Novel ID")
    p_a51.add_argument("--batch", required=True, help="Batch ID")
    p_a51.add_argument("--chapters", default=None, help="Optional chapter subset for scoped A51 verification (e.g. '1-3,5')")

    p_stage = sub.add_parser("system-stage", help="Stage multi-file Tier-3 Core patch proposal")
    add_global_flags(p_stage, suppress_defaults=True)
    p_stage.add_argument("--proposal", required=True, help="Tier-3 proposal JSON path")

    p_apply = sub.add_parser("system-apply", help="Test and atomically promote a staged Tier-3 Core patch")
    add_global_flags(p_apply, suppress_defaults=True)
    p_apply.add_argument("--patch-id", required=True, help="Staged patch_id")
    p_apply.add_argument("--qa-receipt", required=True, help="Pre-promotion QA receipt JSON path")
    p_apply.add_argument("--approve-presets", action="store_true", help="Explicit owner approval when modifying presets/ (requires --reason)")
    p_apply.add_argument("--reason", default=None, help="Explicit CEO/user reason paired with --approve-presets")

    p_rec = sub.add_parser("system-recover", help="Recover or roll back an interrupted Tier-3 swap journal")
    add_global_flags(p_rec, suppress_defaults=True)
    p_rec.add_argument("--patch-id", required=True, help="Interrupted patch_id")

    p_upg = sub.add_parser("upgrade-zip", help="In-place zero-novel-copy Core upgrade from an official Release ZIP")
    add_global_flags(p_upg, suppress_defaults=True)
    p_upg.add_argument("--zip", required=True, help="Path to downloaded NWU Release ZIP")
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
        "project-w2-delivery": cmd_project_w2_delivery,
        "verify-w2-zip": cmd_verify_w2_zip,
        "verify-w2-delivery": cmd_verify_w2_delivery,
        "intake-raw0": cmd_intake_raw0,
        "validate-w3-chunk": cmd_validate_w3_chunk,
        "merge-w3-direct": cmd_merge_w3_direct,
        "bridge-guard": cmd_bridge_guard,
        "check-egress-consent": cmd_check_egress_consent,
        "check-a51": cmd_check_a51,
        "system-stage": cmd_system_stage,
        "system-apply": cmd_system_apply,
        "system-recover": cmd_system_recover,
        "upgrade-zip": cmd_upgrade_zip,
        "core-hydration-zip": cmd_core_hydration_zip,
    }
    return handlers[args.subcommand](workspace, args), as_json


def main(argv: list[str] | None = None) -> int:
    return run_cli_main(_dispatch, argv)


if __name__ == "__main__":
    sys.exit(main())
