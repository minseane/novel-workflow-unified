"""Shared deterministic foundation for NWU 5-Helper Python CLIs.

100% Python 3 standard library, Windows UTF-8 explicit I/O, novel-agnostic.
Provides:
- Standard exit codes (0, 2, 3, 4, 5, 6) and JSON/CLI framing
- Global path containment, symlink/junction realpath resolution, identifier safety
- Windows msvcrt non-blocking file locks with bounded retries & guaranteed release
- Windows OS PID + process start-time liveness & upgrade active-helper leases
- Multi-target write-ahead intent & pre-operation crash recovery (novel + batch)
- Atomic same-volume writes with flush + fsync + os.replace + SHA-256 readback
- Shared canonical chapter-slice byte boundary parser (CN source & VI reader)
- Shared range parsing, Tier-2 authority helpers
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import csv
import ctypes
import datetime as dt
import errno
import hashlib
import io
import json
import unicodedata
import math
import os
import re
import stat
import sys
import tempfile
import time
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

# Ensure NWU workspace root is importable even when executed as a standalone script
_DEFAULT_WORKSPACE = Path(__file__).resolve().parents[2]
if str(_DEFAULT_WORKSPACE) not in sys.path:
    sys.path.insert(0, str(_DEFAULT_WORKSPACE))

from workflow.tests import validate_schemas as vs  # noqa: E402

if os.name == "nt":
    from ctypes import wintypes
    import msvcrt
else:  # pragma: no cover - fallback on non-Windows hosts
    wintypes = None  # type: ignore[assignment]
    import fcntl

# Standard NWU CLI Exit Codes
EXIT_OK = 0
EXIT_USAGE = 2
EXIT_GATE_BLOCKED = 3
EXIT_LOCK_BUSY = 4
EXIT_CONFLICT = 5
EXIT_IO = 6

PROJECT_FOUNDATION_GEN = 1
RETIRED_CONFIG_KEYS = frozenset({
    "default_w3_lane",
    "default_w3_adapter",
    "w3_lane",
    "w3_adapter",
    "no_ask_lane",
})

TIER2_FILES = (
    "MASTER_GLOSSARY.json",
    "CAST_RELATIONS.json",
    "NEGATIVE_KEEP.jsonl",
    "CHAPTER_MAP.csv",
    "CANON_STYLE.md",
    "DOMAIN_ERRORS_AND_LORE.md",
    "NOVEL_PROFILE.json",
)

CORE_TRACKED_ROOTS = (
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

CANONICAL_BATCH_FILES = {
    "batch_state.json",
    "source_clean.txt",
    "batch_glossary.json",
    "style.yaml",
    "raw0.txt",
    "reader_current.txt",
    "qa_ledger.jsonl",
}

CANONICAL_NOVEL_FILES = {name.lower() for name in TIER2_FILES}

UPGRADE_JOURNAL_NAME = ".tier3_swap_journal.json"
ACTIVE_HELPERS_FILE = ".active_helpers.json"
SYSTEM_LOCK_FILE = ".system.lock"
NOVEL_LOCK_FILE = ".novel_commit.lock"

HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
VI_DIACRITIC_RE = re.compile(
    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ"
    r"ÀÁẠẢÃÂẦẤẬẨẪĂẰẮẶẲẴÈÉẸẺẼÊỀẾỆỂỄÌÍỊỈĨÒÓỌỎÕÔỒỐỘỔỖƠỜỚỢỞỠÙÚỤỦŨƯỪỨỰỬỮỲÝỴỶỸĐ]"
)
VI_CHAPTER_HEADING_RE = re.compile(
    r"^\s*(?:\*{2,3}\s*)?(?:chương|chuong|chapter|ch\.|hồi|hoi)\s+([0-9]+)(?!\s*\.[0-9])(?:\s*$|\s*[:：.\-—–|].*$)",
    re.IGNORECASE,
)

DECIMAL_SUBCHAPTER_HEADING_RE = re.compile(
    r"^\s*(?:\*{2,3}\s*)?(?:(?:chương|chuong|chapter|ch\.|hồi|hoi|interlude|side\s+story|part|act)\s+([0-9]+)\s*\.([0-9]+)|第\s*([0-9]+)\s*\.([0-9]+)\s*[章话話回节節])(?:\s*$|\s*[:：.\-—–|\u3000\s].*$)",
    re.IGNORECASE,
)


CN_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "兩": 2, "三": 3,
    "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}
CN_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000, "萬": 10000}


def bound_validation_errors(
    errs: list[Any],
    *,
    max_errors: int = 20,
    max_total_bytes: int = 8192,
) -> tuple[list[Any], dict[str, Any]]:
    """Bound emitted validation error lists by count and total UTF-8 byte budget."""
    total = len(errs)
    kept: list[Any] = []
    used_bytes = 2  # []
    truncated = False
    for idx, item in enumerate(errs):
        if idx >= max_errors:
            truncated = True
            break
        s = item if isinstance(item, str) else repr(item)
        if len(s) > 400:
            s = f"{s[:400]}...<truncated {len(s) - 400} chars>"
            truncated = True
        b_len = len(s.encode("utf-8")) + 4
        if kept and (used_bytes + b_len) > max_total_bytes:
            truncated = True
            break
        kept.append(s)
        used_bytes += b_len
    return kept, {"total_errors": total, "truncated": truncated}


class NWUError(Exception):
    """Structured helper failure carrying an exact NWU exit code."""

    def __init__(self, exit_code: int, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        if isinstance(message, str) and len(message) > 1024:
            message = f"{message[:1024]}...<truncated {len(message) - 1024} chars>"
        clean_details = dict(details) if isinstance(details, dict) else {}
        if isinstance(clean_details.get("errors"), list):
            bounded_errs, meta = bound_validation_errors(clean_details["errors"])
            clean_details["errors"] = bounded_errs
            clean_details.setdefault("total_errors", meta["total_errors"])
            clean_details.setdefault("truncated", meta["truncated"])
        super().__init__(message)
        self.exit_code = exit_code
        self.code = code
        self.message = message
        self.details = clean_details


class NWUArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that raises NWUError(EXIT_USAGE) instead of raw SystemExit."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise NWUError(EXIT_USAGE, "CLI_USAGE_ERROR", message)


def configure_utf8_stdio() -> None:
    """Force explicit UTF-8 streams on Windows."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with path.open("rb") as fh:
            while True:
                chunk = fh.read(65536)
                if not chunk:
                    break
                h.update(chunk)
    except OSError as exc:
        raise NWUError(EXIT_IO, "FILE_READ_ERROR", f"Cannot read file: {path} ({exc})") from exc
    return h.hexdigest()


def read_bytes_strict(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise NWUError(EXIT_IO, "FILE_READ_ERROR", f"Cannot read file: {path} ({exc})") from exc


def read_utf8_strict(path: Path) -> str:
    raw = read_bytes_strict(path)
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise NWUError(EXIT_IO, "UTF8_DECODE_ERROR", f"Invalid UTF-8 in {path}: {exc}") from exc
    if "\ufffd" in text:
        raise NWUError(EXIT_IO, "REPLACEMENT_CHAR_ERROR", f"Replacement character U+FFFD found in {path}")
    return text


def is_strict_int(value: Any) -> bool:
    """Return True iff value is an int and NOT a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj: dict[str, Any] = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        obj[key] = val
    return obj


def _reject_json_constant(token: str) -> Any:
    raise ValueError(f"Non-standard JSON constant forbidden: {token!r}")


def _parse_finite_float(raw: str) -> float:
    val = float(raw)
    if not math.isfinite(val):
        raise ValueError(f"Non-finite JSON float forbidden: {raw!r}")
    return val


def strict_json_loads(text: str) -> Any:
    """Parse JSON strictly, rejecting duplicate object keys and non-finite constants/floats."""
    return json.loads(
        text,
        object_pairs_hook=_reject_duplicate_json_keys,
        parse_constant=_reject_json_constant,
        parse_float=_parse_finite_float,
    )


_IGNORABLE_DIR_FSYNC_ERRNOS = frozenset(
    getattr(errno, name)
    for name in ("EINVAL", "EACCES", "EPERM", "EROFS", "ENOTSUP", "EOPNOTSUPP", "ENOSYS")
    if hasattr(errno, name)
)


def _fsync_dir(dir_path: Path) -> None:
    """Sync parent directory metadata on POSIX after rename/unlink; no-op on Windows."""
    if os.name == "nt":
        return
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    try:
        fd = os.open(os.fspath(dir_path), flags)
    except OSError as exc:
        if exc.errno in _IGNORABLE_DIR_FSYNC_ERRNOS or exc.errno == errno.EISDIR:
            return
        raise NWUError(EXIT_IO, "DIR_FSYNC_ERROR", f"Cannot open directory for fsync {dir_path}: {exc}") from exc
    try:
        os.fsync(fd)
    except OSError as exc:
        if exc.errno not in _IGNORABLE_DIR_FSYNC_ERRNOS:
            raise NWUError(EXIT_IO, "DIR_FSYNC_ERROR", f"Directory fsync failed for {dir_path}: {exc}") from exc
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)


DEFAULT_ZIP_MAX_MEMBER_BYTES = 64 * 1024 * 1024
DEFAULT_ZIP_MAX_TOTAL_BYTES = 128 * 1024 * 1024
_ZIP_READ_CHUNK_BYTES = 64 * 1024


def safe_zip_read(
    zf: zipfile.ZipFile,
    member: str | zipfile.ZipInfo,
    *,
    max_member_bytes: int = DEFAULT_ZIP_MAX_MEMBER_BYTES,
    max_total_bytes: int = DEFAULT_ZIP_MAX_TOTAL_BYTES,
    budget_state: dict[str, int] | None = None,
    exit_code: int = EXIT_IO,
    error_code: str = "ZIP_DECOMPRESSION_LIMIT_EXCEEDED",
) -> bytes:
    """Stream-read a ZIP member with per-member and cumulative decompression byte caps."""
    info = member if isinstance(member, zipfile.ZipInfo) else zf.getinfo(member)
    if info.file_size > max_member_bytes:
        raise NWUError(
            exit_code,
            error_code,
            f"ZIP member {info.filename!r} declared size {info.file_size} exceeds limit {max_member_bytes}",
            {"member": info.filename, "limit_bytes": max_member_bytes},
        )
    used_before = int(budget_state.get("total_bytes", 0)) if budget_state is not None else 0
    chunks: list[bytes] = []
    member_bytes = 0
    try:
        with zf.open(info, "r") as stream:
            while True:
                chunk = stream.read(_ZIP_READ_CHUNK_BYTES)
                if not chunk:
                    break
                member_bytes += len(chunk)
                if member_bytes > max_member_bytes:
                    raise NWUError(
                        exit_code,
                        error_code,
                        f"ZIP member {info.filename!r} decompressed size exceeds limit {max_member_bytes}",
                        {"member": info.filename, "limit_bytes": max_member_bytes},
                    )
                if used_before + member_bytes > max_total_bytes:
                    raise NWUError(
                        exit_code,
                        error_code,
                        f"ZIP archive cumulative decompressed size exceeds limit {max_total_bytes}",
                        {"member": info.filename, "limit_bytes": max_total_bytes},
                    )
                chunks.append(chunk)
    finally:
        if budget_state is not None:
            budget_state["total_bytes"] = used_before + member_bytes
    return b"".join(chunks)


_ALLOWED_SUBPROCESS_ENV_KEYS = frozenset(
    {
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "PATHEXT",
        "OS",
        "SYSTEMDRIVE",
        "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE",
        "TEMP",
        "TMP",
        "TMPDIR",
        "PATH",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "TZ",
        "PYTHONHOME",
        "VIRTUAL_ENV",
        "CONDA_PREFIX",
        "PYTHONIOENCODING",
    }
)


def build_clean_subprocess_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Build a clean allowlisted OS/Python subprocess environment without host/IDE tokens."""
    env: dict[str, str] = {}
    for k, v in os.environ.items():
        if k.upper() in _ALLOWED_SUBPROCESS_ENV_KEYS:
            env[k] = v
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    if extra:
        env.update(extra)
    return env


def read_json_file(path: Path, exit_on_bad_json: int = EXIT_USAGE) -> Any:
    text = read_utf8_strict(path)
    try:
        return strict_json_loads(text)
    except (json.JSONDecodeError, ValueError) as exc:
        raise NWUError(exit_on_bad_json, "JSON_PARSE_ERROR", f"Invalid JSON in {path}: {exc}") from exc


def dump_json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def dump_jsonl_bytes(records: list[dict[str, Any]]) -> bytes:
    if not records:
        return b""
    lines = [json.dumps(rec, ensure_ascii=False) for rec in records]
    return ("\n".join(lines) + "\n").encode("utf-8")


WIN_TRANSIENT_REPLACE_WINERRORS = frozenset({5, 32})
WIN_REPLACE_MAX_RETRIES = 4
WIN_REPLACE_RETRY_DELAY_SEC = 0.025


def _is_permanent_win_replace_denial(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> bool:
    """Return True if a Windows WinError 5/32 replace failure is clearly permanent (read-only target or file/dir mismatch)."""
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


def _is_windows_os() -> bool:
    return os.name == "nt"


def atomic_replace(
    src: str | os.PathLike[str],
    dst: str | os.PathLike[str],
    *,
    max_retries: int = WIN_REPLACE_MAX_RETRIES,
    retry_delay_sec: float = WIN_REPLACE_RETRY_DELAY_SEC,
) -> None:
    """Replace dst with src, retrying briefly on Windows transient sharing/watcher locks (WinError 5/32)."""
    for attempt in range(max_retries + 1):
        try:
            os.replace(src, dst)
            return
        except OSError as exc:
            is_transient_win = (
                _is_windows_os()
                and getattr(exc, "winerror", None) in WIN_TRANSIENT_REPLACE_WINERRORS
                and attempt < max_retries
                and not _is_permanent_win_replace_denial(src, dst)
            )
            if not is_transient_win:
                raise
            time.sleep(retry_delay_sec)


def atomic_write_bytes(path: Path, data: bytes, verify_readback: bool = True, *, create_only=False) -> str:
    """Write bytes atomically on the same volume with flush + fsync + atomic_replace + SHA readback."""
    expected_sha = sha256_bytes(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.tmp.{os.getpid()}.{uuid.uuid4().hex[:10]}"
    try:
        with open(tmp_path, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        if not create_only:
            atomic_replace(tmp_path, path)
        elif os.name == "nt":
            os.rename(tmp_path, path)
        else:
            os.link(tmp_path, path)
            tmp_path.unlink()
        _fsync_dir(path.parent)
    except OSError as exc:
        with contextlib.suppress(OSError):
            if tmp_path.exists():
                tmp_path.unlink()
        raise NWUError(EXIT_IO, "ATOMIC_WRITE_ERROR", f"Failed atomic write to {path}: {exc}") from exc

    if verify_readback:
        actual_sha = sha256_file(path)
        if actual_sha != expected_sha:
            raise NWUError(
                EXIT_IO,
                "SHA_READBACK_MISMATCH",
                f"Readback SHA mismatch for {path}: expected {expected_sha}, got {actual_sha}",
            )
    return expected_sha


def atomic_write_json(path: Path, obj: Any) -> str:
    return atomic_write_bytes(path, dump_json_bytes(obj))


# ---------------------------------------------------------------------------
# Path Containment & Identifier Safety
# ---------------------------------------------------------------------------

def validate_identifier(value: str, label: str, max_edition: bool = False) -> str:
    if not isinstance(value, str) or not vs.is_safe_id(value, max_edition=max_edition):
        raise NWUError(
            EXIT_CONFLICT,
            "UNSAFE_IDENTIFIER",
            f"Unsafe identifier for {label}: {value!r}",
            {"field": label, "value": value},
        )
    return value


def _strip_win_extended_prefix(path_str: str) -> str:
    """Strip Windows \\\\?\\ and \\\\?\\UNC\\ prefixes so commonpath() compares uniformly."""
    if path_str.startswith("\\\\?\\UNC\\") or path_str.startswith("\\\\?\\unc\\"):
        return "\\\\" + path_str[8:]
    if path_str.startswith("\\\\?\\") and len(path_str) >= 6 and path_str[5] == ":":
        return path_str[4:]
    return path_str


def resolve_real(path: str | Path) -> Path:
    """Resolve symlinks and Windows junctions via os.path.realpath()."""
    return Path(_strip_win_extended_prefix(os.path.realpath(os.fspath(path))))


def is_within(child: Path, parent: Path) -> bool:
    c = os.path.normcase(_strip_win_extended_prefix(os.path.realpath(os.fspath(child))))
    p = os.path.normcase(_strip_win_extended_prefix(os.path.realpath(os.fspath(parent))))
    try:
        return os.path.commonpath([c, p]) == p
    except ValueError:
        return False


def paths_equal(a: Path, b: Path) -> bool:
    return (
        os.path.normcase(_strip_win_extended_prefix(os.path.realpath(os.fspath(a))))
        == os.path.normcase(_strip_win_extended_prefix(os.path.realpath(os.fspath(b))))
    )


def assert_no_junction_escape(
    path_obj: Path,
    allowed_root: Path,
    *,
    code: str = "PATH_CONTAINMENT_VIOLATION",
) -> Path:
    """Verify path_obj does not traverse a symlink/junction inside allowed_root and stays contained."""
    real_root = resolve_real(allowed_root)
    if not path_obj.is_absolute():
        prefixes = [allowed_root.parts] if not allowed_root.is_absolute() else []
        if real_root.parent.name == "novels":
            prefixes.append(real_root.parts[-2:])
        if any(parts and path_obj.is_relative_to(Path(*parts)) for parts in prefixes):
            raise NWUError(EXIT_CONFLICT, code, f"Repeated root: {path_obj}")
        path_obj = real_root / path_obj
    real_p = resolve_real(path_obj)
    if not is_within(real_p, real_root):
        raise NWUError(EXIT_CONFLICT, code, f"Path {path_obj} escapes allowed root {allowed_root}")
    try:
        rel_lex = path_obj.relative_to(allowed_root)
        lex_checked = real_root / rel_lex
    except ValueError:
        lex_checked = path_obj
    abs_norm = os.path.normcase(_strip_win_extended_prefix(os.path.abspath(os.fspath(lex_checked))))
    if abs_norm != os.path.normcase(os.fspath(real_p)):
        raise NWUError(EXIT_CONFLICT, code, f"Path {path_obj} traverses a symlink or junction to {real_p}")
    return real_p


def _check_windows_path_segments(path_obj: Path, root: Path) -> None:
    try:
        rel = path_obj.relative_to(root)
    except ValueError:
        return
    for part in rel.parts:
        if part in {".", ".."} or part.endswith(".") or part.endswith(" ") or ":" in part:
            raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Invalid Windows path segment: {part!r}")
        stem = part.split(".", 1)[0].upper()
        if stem in vs.WINDOWS_RESERVED_NAMES:
            raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Reserved Windows device name: {part!r}")


def _check_raw_input_windows_segments(raw_path: str | Path) -> None:
    """Block Windows device namespaces, NTFS ADS ':', and reserved device names BEFORE realpath/open."""
    raw_str = os.fspath(raw_path)
    if raw_str.startswith("\\\\.\\"):
        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Device namespace path forbidden: {raw_path}")
    p_raw = Path(raw_str)
    parts = p_raw.parts[1:] if p_raw.anchor else p_raw.parts
    for part in parts:
        if ":" in part:
            raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"NTFS Alternate Data Stream forbidden: {raw_path}")
        if part in {".", ".."}:
            continue
        if part.endswith(".") or part.endswith(" "):
            raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Invalid Windows path segment: {part!r}")
        stem = part.split(".", 1)[0].upper()
        if stem in vs.WINDOWS_RESERVED_NAMES:
            raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Reserved Windows device name: {part!r}")


def _is_allowed_novel_segment(first: str, novels_root: Path, novel_id: str) -> bool:
    """Enforce exact case-sensitive novel directory isolation on POSIX (samefile fallback) and casefold on Windows."""
    if os.name == "nt":
        return first.casefold() in {novel_id.casefold(), "_template"}
    if first in {novel_id, "_template"}:
        return True
    cand_dir = novels_root / first
    for expected_name in (novel_id, "_template"):
        exp_dir = novels_root / expected_name
        if cand_dir.exists() and exp_dir.exists():
            try:
                if os.path.samefile(cand_dir, exp_dir):
                    return True
            except OSError:
                pass
    return False


def check_input_path(
    raw_path: str | Path,
    workspace: Path,
    novel_id: str | None = None,
) -> Path:
    """Resolve input path via realpath and prevent cross-novel leakage."""
    _check_raw_input_windows_segments(raw_path)
    real = resolve_real(raw_path)
    novels_root = resolve_real(workspace / "novels")
    if novel_id and is_within(real, novels_root):
        try:
            rel = real.relative_to(novels_root)
        except ValueError:
            rel = Path()
        if rel.parts:
            first = rel.parts[0]
            if not _is_allowed_novel_segment(first, novels_root, novel_id):
                raise NWUError(
                    EXIT_CONFLICT,
                    "CROSS_NOVEL_PATH_VIOLATION",
                    f"Input path {raw_path} resolves into another novel directory ({first})",
                )
    return real


def check_output_path(
    raw_path: str | Path,
    allowed_root: Path,
    workspace: Path,
    *,
    novel_id: str | None = None,
    input_paths: tuple[Path, ...] | list[Path] = (),
    allow_dir_root: bool = False,
) -> Path:
    """Enforce strict output containment, no input aliasing, no canonical overwrite."""
    # Check raw string for obvious device namespaces, ADS ':', reserved names, or trailing dot/space before realpath
    raw_str = os.fspath(raw_path)
    if raw_str.startswith(("\\\\.\\", "\\\\?\\")):
        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Extended/device namespace path forbidden for output: {raw_path}")
    for idx, seg in enumerate(re.split(r"[/\\]", raw_str)):
        if not seg or (idx == 0 and len(seg) == 2 and seg[1] == ":" and seg[0].isalpha()):
            continue
        if ":" in seg:
            raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Alternate data stream or colon forbidden in output path: {seg!r}")
        if seg in {".."}:
            # Resolve still validates containment, but check segments below
            pass
        stem = seg.split(".", 1)[0].upper()
        if stem in vs.WINDOWS_RESERVED_NAMES or seg.endswith(" "):
            raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Unsafe output path segment: {seg!r}")
        if seg not in {".", ".."} and seg.endswith("."):
            raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Trailing dot forbidden in output path: {seg!r}")

    real_ws = resolve_real(workspace)
    real_out = resolve_real(raw_path)
    real_allowed = resolve_real(allowed_root)

    # Guard against a junction/symlink placed on allowed_root (or any intermediate dir like batches/A/staging -> batches/B/staging)
    abs_allowed = os.path.normcase(os.path.abspath(os.fspath(allowed_root)))
    if abs_allowed != os.path.normcase(os.fspath(real_allowed)):
        raise NWUError(
            EXIT_CONFLICT,
            "PATH_CONTAINMENT_VIOLATION",
            f"Allowed write root {allowed_root} traverses a symlink or junction to {real_allowed}",
        )
    if not is_within(real_allowed, real_ws):
        raise NWUError(
            EXIT_CONFLICT,
            "PATH_CONTAINMENT_VIOLATION",
            f"Allowed write root {allowed_root} resolves outside workspace {workspace}",
        )
    if novel_id:
        expected_novel_dir = resolve_real(workspace / "novels" / novel_id)
        if not is_within(real_allowed, expected_novel_dir):
            raise NWUError(
                EXIT_CONFLICT,
                "PATH_CONTAINMENT_VIOLATION",
                f"Allowed write root {allowed_root} resolves outside novel {novel_id}",
            )

    if not is_within(real_out, real_allowed):
        raise NWUError(
            EXIT_CONFLICT,
            "PATH_CONTAINMENT_VIOLATION",
            f"Output path {raw_path} escapes allowed root {allowed_root}",
        )
    if not allow_dir_root and paths_equal(real_out, real_allowed):
        raise NWUError(
            EXIT_CONFLICT,
            "PATH_CONTAINMENT_VIOLATION",
            f"Output file path cannot equal root directory {allowed_root}",
        )
    _check_windows_path_segments(real_out, real_allowed)

    for inp in input_paths:
        if paths_equal(real_out, inp):
            raise NWUError(
                EXIT_CONFLICT,
                "OUTPUT_ALIASES_INPUT",
                f"Output path {raw_path} aliases input file {inp}",
            )

    if novel_id:
        novel_dir = resolve_real(workspace / "novels" / novel_id)
        for forbidden_dir in (
            novel_dir / "SOURCE" / "ORIGINAL",
            novel_dir / "SOURCE" / "WITNESSES",
        ):
            if is_within(real_out, forbidden_dir):
                raise NWUError(
                    EXIT_CONFLICT,
                    "FORBIDDEN_SOURCE_WRITE",
                    f"Output path {raw_path} targets immutable source tree",
                )
        # Never allow arbitrary --out to alias canonical novel files
        if paths_equal(real_out.parent, novel_dir) and real_out.name.lower() in CANONICAL_NOVEL_FILES:
            raise NWUError(
                EXIT_CONFLICT,
                "FORBIDDEN_CANONICAL_OVERWRITE",
                f"Output path {raw_path} aliases canonical novel authority file",
            )
    return real_out


def get_novel_dir(workspace: Path, novel_id: str) -> Path:
    validate_identifier(novel_id, "--novel")
    ws_real = resolve_real(workspace)
    novels_lex = ws_real / "novels"
    novels_root = resolve_real(novels_lex)
    if os.path.normcase(os.path.abspath(os.fspath(novels_lex))) != os.path.normcase(os.fspath(novels_root)):
        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", "novels/ root is a symlink or junction")
    if not is_within(novels_root, ws_real):
        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", "novels/ root resolves outside workspace")
    ndir_lex = novels_root / novel_id
    ndir = resolve_real(ndir_lex)
    if os.path.normcase(os.path.abspath(os.fspath(ndir_lex))) != os.path.normcase(os.fspath(ndir)):
        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Novel directory {novel_id} is a symlink or junction")
    if not is_within(ndir, novels_root) or paths_equal(ndir, novels_root):
        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Invalid novel path for {novel_id}")
    if not ndir.is_dir():
        raise NWUError(EXIT_IO, "NOVEL_NOT_FOUND", f"Novel directory not found: {ndir}")
    return ndir


def get_batch_dir(workspace: Path, novel_id: str, batch_id: str, must_exist: bool = True) -> Path:
    ndir = get_novel_dir(workspace, novel_id)
    validate_identifier(batch_id, "--batch")
    batches_lex = ndir / "batches"
    batches_root = resolve_real(batches_lex)
    if os.path.normcase(os.path.abspath(os.fspath(batches_lex))) != os.path.normcase(os.fspath(batches_root)):
        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"batches/ root in {novel_id} is a symlink or junction")
    if not is_within(batches_root, ndir):
        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"batches/ root resolves outside novel {novel_id}")
    bdir_lex = batches_root / batch_id
    bdir = resolve_real(bdir_lex)
    if os.path.normcase(os.path.abspath(os.fspath(bdir_lex))) != os.path.normcase(os.fspath(bdir)):
        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Batch directory {batch_id} is a symlink or junction")
    if not is_within(bdir, batches_root) or paths_equal(bdir, batches_root):
        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Invalid batch path for {batch_id}")
    if must_exist and not bdir.is_dir():
        raise NWUError(EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {bdir}")
    return bdir


# ---------------------------------------------------------------------------
# Windows Non-Blocking msvcrt Lock + OS PID Start-Time Liveness + Helper Lease
# ---------------------------------------------------------------------------

def _lock_retry_params() -> tuple[int, float]:
    retries = int(os.environ.get("NWU_LOCK_RETRIES", "10"))
    delay_ms = int(os.environ.get("NWU_LOCK_DELAY_MS", "40"))
    return max(1, retries), max(1, delay_ms) / 1000.0


class NonBlockingFileLock:
    """Windows msvcrt non-blocking file lock with bounded retries and guaranteed release."""

    def __init__(self, lock_path: Path, retries: int | None = None, delay_s: float | None = None) -> None:
        self.lock_path = lock_path
        r_def, d_def = _lock_retry_params()
        self.retries = r_def if retries is None else max(1, retries)
        self.delay_s = d_def if delay_s is None else max(0.001, delay_s)
        self._fd: int | None = None

    def acquire(self) -> None:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_RDWR | os.O_CREAT
        if hasattr(os, "O_BINARY"):
            flags |= os.O_BINARY
        fd = os.open(os.fspath(self.lock_path), flags, 0o666)
        try:
            # Ensure at least 1 byte exists for msvcrt byte-range lock
            if os.fstat(fd).st_size == 0:
                os.write(fd, b"\0")
            for attempt in range(self.retries):
                try:
                    os.lseek(fd, 0, os.SEEK_SET)
                    if os.name == "nt":
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    else:  # pragma: no cover
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    self._fd = fd
                    return
                except OSError:
                    if attempt + 1 < self.retries:
                        time.sleep(self.delay_s)
            raise NWUError(
                EXIT_LOCK_BUSY,
                "LOCK_BUSY",
                f"Non-blocking lock busy after {self.retries} attempts: {self.lock_path}",
                {"lock_path": str(self.lock_path)},
            )
        except BaseException:
            with contextlib.suppress(OSError):
                os.close(fd)
            raise

    def release(self) -> None:
        if self._fd is not None:
            fd = self._fd
            self._fd = None
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                if os.name == "nt":
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:  # pragma: no cover
                    fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            finally:
                with contextlib.suppress(OSError):
                    os.close(fd)

    def __enter__(self) -> "NonBlockingFileLock":
        self.acquire()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.release()


def _get_posix_process_start_time_ticks(pid: int) -> int | None:
    """Return Linux /proc/<pid>/stat starttime ticks or -1 if live without procfs; None on ESRCH."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except PermissionError:
        pass
    except OSError as exc:
        if exc.errno == errno.ESRCH:
            return None
        if exc.errno != errno.EPERM:
            return -1
    stat_path = Path(f"/proc/{pid}/stat")
    try:
        raw = stat_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        if sys.platform == "darwin":
            import subprocess

            try:
                proc = subprocess.run(
                    ["ps", "-p", str(pid), "-o", "lstart="],
                    capture_output=True,
                    text=True,
                    timeout=3,
                    check=False,
                    stdin=subprocess.DEVNULL,
                )
                lstart = " ".join((proc.stdout or "").strip().split())
                if proc.returncode == 0 and lstart:
                    return int(dt.datetime.strptime(lstart, "%a %b %d %H:%M:%S %Y").timestamp())
            except Exception:
                return -1
        return -1
    rparen = raw.rfind(")")
    if rparen != -1:
        fields = raw[rparen + 2 :].split()
        # Fields after '(comm) ' start at field 3 (state=index 0); field 22 (starttime) is index 19.
        if len(fields) > 19 and fields[19].isdigit():
            return int(fields[19])
    return -1


def get_process_start_time_ticks(pid: int) -> int | None:
    """Query OS process creation ticks (None if process does not exist; -1 if live without start time)."""
    if not is_strict_int(pid) or pid <= 0:
        return None
    if os.name != "nt":  # pragma: no cover
        return _get_posix_process_start_time_ticks(pid)

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    ERROR_ACCESS_DENIED = 5

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    ]
    kernel32.GetProcessTimes.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        err = ctypes.get_last_error()
        if err == ERROR_ACCESS_DENIED:
            return -1  # Process exists under higher privilege
        return None
    try:
        exit_code = wintypes.DWORD(0)
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
            return None
        if exit_code.value != STILL_ACTIVE:
            return None
        c_time = wintypes.FILETIME()
        e_time = wintypes.FILETIME()
        k_time = wintypes.FILETIME()
        u_time = wintypes.FILETIME()
        if not kernel32.GetProcessTimes(
            handle,
            ctypes.byref(c_time),
            ctypes.byref(e_time),
            ctypes.byref(k_time),
            ctypes.byref(u_time),
        ):
            return -1
        return (int(c_time.dwHighDateTime) << 32) | int(c_time.dwLowDateTime)
    finally:
        kernel32.CloseHandle(handle)


def is_process_lease_alive(pid: int, expected_start_time: int | None) -> bool:
    """Verify OS PID + start-time liveness (detects dead processes AND PID recycling)."""
    actual = get_process_start_time_ticks(pid)
    if actual is None:
        return False
    if actual == -1 or expected_start_time is None or expected_start_time == -1:
        return True
    return actual == expected_start_time


def get_os_lock_dir(workspace: Path) -> Path:
    """Return host-local OS temp directory for ephemeral mutex/PID locks (keeps Drive-synced repo tree lock-free)."""
    env_dir = os.environ.get("NWU_LOCK_DIR", "").strip()
    if env_dir:
        ldir = Path(env_dir)
    else:
        ws_norm = os.path.normcase(os.path.realpath(workspace))
        ws_hash = sha256_bytes(ws_norm.encode("utf-8"))[:12]
        ldir = Path(tempfile.gettempdir()) / f"nwu_locks_{ws_hash}"
    ldir.mkdir(parents=True, exist_ok=True)
    return ldir


def _active_helpers_path(workspace: Path) -> Path:
    return get_os_lock_dir(workspace) / "active_helpers.json"


def _system_lock_path(workspace: Path) -> Path:
    return get_os_lock_dir(workspace) / "system.lock"


def upgrade_journal_path(workspace: Path) -> Path:
    return workspace / "shared" / "system_patches" / "pending" / UPGRADE_JOURNAL_NAME


def _read_active_leases(workspace: Path) -> list[dict[str, Any]]:
    p = _active_helpers_path(workspace)
    if not p.exists():
        return []
    try:
        raw = p.read_bytes().decode("utf-8", errors="strict")
        doc = strict_json_loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise NWUError(
            EXIT_LOCK_BUSY,
            "ACTIVE_HELPERS_REGISTRY_CORRUPT",
            f"Cannot parse active helper lease registry {p}: {exc}",
        ) from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("leases"), list):
        raise NWUError(
            EXIT_LOCK_BUSY,
            "ACTIVE_HELPERS_REGISTRY_CORRUPT",
            f"Malformed active helper lease registry {p}: 'leases' must be a list",
        )
    for item in doc["leases"]:
        if not isinstance(item, dict):
            raise NWUError(
                EXIT_LOCK_BUSY,
                "ACTIVE_HELPERS_REGISTRY_CORRUPT",
                f"Malformed lease entry in {p}",
            )
    return doc["leases"]


def _write_active_leases(workspace: Path, leases: list[dict[str, Any]]) -> None:
    p = _active_helpers_path(workspace)
    atomic_write_json(p, {"schema_version": 1, "updated_at": utc_now_iso(), "leases": leases})


def reap_stale_helper_leases(workspace: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Reap dead/recycled-PID leases (caller MUST hold .system.lock). Returns (live, reaped)."""
    leases = _read_active_leases(workspace)
    live: list[dict[str, Any]] = []
    reaped: list[dict[str, Any]] = []
    for lease in leases:
        pid = lease.get("pid")
        st = lease.get("start_time")
        if is_strict_int(pid) and is_process_lease_alive(pid, st if is_strict_int(st) else None):
            live.append(lease)
        else:
            reaped.append(lease)
    if reaped or _active_helpers_path(workspace).exists():
        _write_active_leases(workspace, live)
    return live, reaped


@contextlib.contextmanager
def helper_system_lease(workspace: Path, command_label: str) -> Iterator[str]:
    """upgrade entry sync & active-helper lease for ALL normal helper commands."""
    assert_no_junction_escape(workspace / "shared" / "system_patches", workspace, code="PATH_CONTAINMENT_VIOLATION")
    sys_lock = _system_lock_path(workspace)
    lease_id = f"LSE_{os.getpid()}_{uuid.uuid4().hex[:10]}"
    my_start = get_process_start_time_ticks(os.getpid())

    with NonBlockingFileLock(sys_lock):
        if upgrade_journal_path(workspace).exists():
            raise NWUError(
                EXIT_LOCK_BUSY,
                "UPGRADE_RECOVERY_PENDING",
                "Incomplete upgrade swap journal detected; run 'integrity.py upgrade-recover' before normal helpers.",
            )
        leases = _read_active_leases(workspace)
        leases.append(
            {
                "lease_id": lease_id,
                "pid": os.getpid(),
                "start_time": my_start,
                "role": "helper",
                "command": command_label,
                "started_at": utc_now_iso(),
            }
        )
        _write_active_leases(workspace, leases)

    try:
        yield lease_id
    finally:
        # Remove lease cleanly on exit
        try:
            with NonBlockingFileLock(sys_lock, retries=25, delay_s=0.05):
                leases = [l for l in _read_active_leases(workspace) if l.get("lease_id") != lease_id]
                _write_active_leases(workspace, leases)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Multi-Target Write-Ahead Intent & Pre-Operation Crash Recovery
# ---------------------------------------------------------------------------

def _iter_intent_files(novel_dir: Path) -> list[Path]:
    found: list[Path] = []
    nhist = novel_dir / "history"
    if nhist.exists() or nhist.is_symlink():
        assert_no_junction_escape(nhist, novel_dir, code="INTENT_STAGING_CONTAINMENT_VIOLATION")
    if nhist.is_dir():
        for ip in sorted(nhist.glob("intent_*.json")):
            assert_no_junction_escape(ip, nhist, code="INTENT_STAGING_CONTAINMENT_VIOLATION")
            found.append(ip)
    broot = novel_dir / "batches"
    if broot.exists() or broot.is_symlink():
        assert_no_junction_escape(broot, novel_dir, code="INTENT_STAGING_CONTAINMENT_VIOLATION")
    if broot.is_dir():
        for bdir in sorted(broot.iterdir()):
            if bdir.exists() or bdir.is_symlink():
                assert_no_junction_escape(bdir, broot, code="INTENT_STAGING_CONTAINMENT_VIOLATION")
            if not bdir.is_dir():
                continue
            bhist = bdir / "history"
            if bhist.exists() or bhist.is_symlink():
                assert_no_junction_escape(bhist, bdir, code="INTENT_STAGING_CONTAINMENT_VIOLATION")
            if bhist.is_dir():
                for ip in sorted(bhist.glob("intent_*.json")):
                    assert_no_junction_escape(ip, bhist, code="INTENT_STAGING_CONTAINMENT_VIOLATION")
                    found.append(ip)
    return found


def _intent_sha(root: Path, path: Path, phase="hash") -> str | None:
    path = assert_no_junction_escape(path, root, code="INTENT_TARGET_ESCAPE")
    if not os.path.lexists(path):
        return None
    started = time.monotonic()
    if not path.is_file() or not unique_link(path):
        raise NWUError(EXIT_CONFLICT, "INTENT_TARGET_ESCAPE", f"WAL {phase}: invalid or aliased target "+_link_detail(path, started))
    return sha256_file(path)


def _check_image(root, path, expected):
    if _intent_sha(root, path) != expected:
        raise NWUError(EXIT_CONFLICT, "INTENT_RECOVERY_UNEXPECTED_LIVE_SHA", f"Changed during transaction: {path}")


def _check_members(root, paths):
    seen = set()
    for p in paths:
        real = assert_no_junction_escape(p, root, code="INTENT_TARGET_ESCAPE")
        key = real.as_posix().casefold()
        rel = real.relative_to(resolve_real(root))
        if (key in seen or any(key.startswith(k+"/") or k.startswith(key+"/") for k in seen)
                or any(x.endswith((" ", ".")) or ":" in x or x.lower().startswith(("intent_", ".intent_stage_"))
                       for x in rel.parts)
                or any(is_within(real, root / "SOURCE" / sub) for sub in ("ORIGINAL", "WITNESSES"))):
            raise NWUError(EXIT_CONFLICT, "INTENT_TARGET_ESCAPE", f"Overlapping or protected target: {p}")
        seen.add(key)
        _intent_sha(root, real, "preflight")


def _release_intent_stage(root, stage, targets):
    """Remove only owned payloads whose digest still matches the journal."""
    owned = []
    for t in targets:
        for key, field, prefix in (("backup_name", "before_sha", "before"), ("staged_name", "after_sha", "after")):
            name = t.get(key)
            if isinstance(name, str) and re.fullmatch(prefix + r"_[0-9]+\.bin", name):
                owned.append((stage/name,t.get(field)))
    _release_owned(root, stage, owned)


def _created_scope(root, created, targets):
    if not isinstance(created, list):
        raise NWUError(EXIT_CONFLICT, "INTENT_DIR_ESCAPE", "Invalid directory list")
    for rel in created:
        if (not isinstance(rel, str) or Path(rel).anchor or ":" in rel or len(Path(rel).parts) < 2
                or Path(rel).as_posix() != rel or not any(t["relpath"].startswith(rel+"/") for t in targets)):
            raise NWUError(EXIT_CONFLICT, "INTENT_DIR_ESCAPE", f"Unbound directory: {rel}")
        assert_no_junction_escape(root / rel, root, code="INTENT_DIR_ESCAPE")


def recover_pending_intents(novel_dir: Path, *, authorize=None) -> list[dict[str, Any]]:
    """Scan BOTH novels/<id>/history/ and batches/*/history/ and recover incomplete intents.

    Caller MUST hold the shared novel commit lock. Fails closed if any intent/backup is corrupt
    or cannot be restored to its verified before_sha.
    """
    recovered: list[dict[str, Any]] = []
    for intent_path in _iter_intent_files(novel_dir):
        intent_dir = intent_path.parent
        try:
            intent = strict_json_loads(intent_path.read_bytes().decode("utf-8", errors="strict"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise NWUError(
                EXIT_IO,
                "CORRUPT_WRITE_AHEAD_INTENT",
                f"Cannot parse pending write-ahead intent {intent_path}: {exc}",
            ) from exc
        if not isinstance(intent, dict) or not isinstance(intent.get("targets"), list):
            raise NWUError(
                EXIT_IO,
                "CORRUPT_WRITE_AHEAD_INTENT",
                f"Malformed write-ahead intent structure in {intent_path}",
            )

        targets = intent["targets"]
        op_id = intent.get("operation_id")
        staging_name = intent.get("staging_subdir")
        expected_staging_name = f".intent_stage_{op_id}" if isinstance(op_id, str) and op_id else None
        if (
            not expected_staging_name
            or staging_name != expected_staging_name
            or "/" in str(staging_name)
            or "\\" in str(staging_name)
            or ".." in str(staging_name)
        ):
            raise NWUError(
                EXIT_CONFLICT,
                "INTENT_STAGING_CONTAINMENT_VIOLATION",
                f"Intent {intent_path} staging_subdir {staging_name!r} does not match operation_id {op_id!r}",
            )
        assert_no_junction_escape(intent_dir, novel_dir, code="INTENT_STAGING_CONTAINMENT_VIOLATION")
        staging_lex = intent_dir / expected_staging_name
        staging_subdir = resolve_real(staging_lex)
        intent_dir_real = resolve_real(intent_dir)
        if (
            os.path.normcase(_strip_win_extended_prefix(os.path.abspath(os.fspath(staging_lex))))
            != os.path.normcase(os.fspath(staging_subdir))
            or not paths_equal(staging_subdir.parent, intent_dir_real)
        ):
            raise NWUError(
                EXIT_CONFLICT,
                "INTENT_STAGING_CONTAINMENT_VIOLATION",
                f"Intent staging directory escapes {intent_dir}",
            )

        if (intent.get("schema_version") != 1 or intent.get("status") != "PREPARED"
                or intent_path.name != f"intent_{op_id}.json" or not re.fullmatch(r"[A-Za-z0-9_-]+", op_id)
                or intent.get("novel", novel_dir.name) != novel_dir.name
                or intent.get("history", intent_dir.relative_to(novel_dir).as_posix()) != intent_dir.relative_to(novel_dir).as_posix()):
            raise NWUError(EXIT_CONFLICT, "CORRUPT_WRITE_AHEAD_INTENT", f"Unexpected intent {intent_path}")
        for t in targets:
            if (not isinstance(t, dict) or not isinstance(t.get("relpath"), str)
                    or Path(t["relpath"]).anchor or type(t.get("existed_before")) is not bool
                    or "after_sha" not in t or "before_sha" not in t
                    or t["existed_before"] != (t["before_sha"] is not None)
                    or any(v is not None and not re.fullmatch("[0-9a-f]{64}", str(v))
                           for v in (t["before_sha"], t["after_sha"]))):
                raise NWUError(EXIT_CONFLICT, "CORRUPT_WRITE_AHEAD_INTENT", f"Invalid member of {intent_path}")
        _check_members(novel_dir, [novel_dir / t["relpath"] for t in targets])
        if authorize is None or authorize(novel_dir, intent) is not True:
            raise NWUError(EXIT_CONFLICT, "WAL_HOLD", f"Recovery on hold: {intent_path}")
        _created_scope(novel_dir, intent.get("created_dirs", []), targets)
        all_match_after = bool(targets)
        all_match_before = True
        for tgt in targets:
            tpath_lex = novel_dir / tgt["relpath"]
            tpath = assert_no_junction_escape(tpath_lex, novel_dir, code="INTENT_TARGET_ESCAPE")
            if tpath.is_symlink():
                raise NWUError(EXIT_CONFLICT, "INTENT_TARGET_ESCAPE", f"Intent target cannot be a symlink: {tgt['relpath']}")
            after_sha = tgt.get("after_sha")
            if after_sha is None:
                if tpath.exists():
                    all_match_after = False
            else:
                if not tpath.is_file() or sha256_file(tpath) != after_sha:
                    all_match_after = False

            if tgt.get("existed_before"):
                before_sha = tgt.get("before_sha")
                if not tpath.is_file() or (before_sha and sha256_file(tpath) != before_sha):
                    all_match_before = False
            else:
                if tpath.exists():
                    all_match_before = False
        for rel_dir in intent.get("created_dirs", []):
            dpath = resolve_real(novel_dir / rel_dir)
            if dpath.exists():
                all_match_before = False

        if all_match_after:
            action = "finalized_completed_intent"
        elif all_match_before:
            # Double-crash resilience: all targets & created_dirs are already at exact pre-transaction state!
            action = "finalized_already_rolled_back_intent"
        else:
            # Pre-validate EVERY target before overwriting/unlinking: fail closed if an unexpected out-of-band SHA exists!
            scanned = {}
            known_target_reals = {
                os.path.normcase(os.fspath(resolve_real(novel_dir / t["relpath"])))
                for t in targets
            }
            for rel_dir in intent.get("created_dirs", []):
                dpath = assert_no_junction_escape(novel_dir / rel_dir, novel_dir, code="INTENT_DIR_ESCAPE")
                if paths_equal(dpath, novel_dir):
                    raise NWUError(EXIT_CONFLICT, "INTENT_DIR_ESCAPE", f"Intent created_dir escapes novel: {rel_dir}")
                if dpath.is_dir():
                    errors = []
                    scanned[rel_dir] = []
                    for dp, dirs, fns in os.walk(dpath, onerror=errors.append):
                        scanned[rel_dir].append(Path(dp))
                        for name in dirs:
                            child = assert_no_junction_escape(Path(dp) / name, novel_dir, code="INTENT_DIR_ESCAPE")
                            if not any(child in Path(target).parents for target in known_target_reals):
                                raise NWUError(EXIT_CONFLICT, "INTENT_RECOVERY_UNEXPECTED_FILE_IN_DIR",
                                               f"Unrelated directory in rollback scope: {child}")
                        for fn in fns:
                            if os_metadata(Path(dp) / fn):
                                continue
                            fpath_real = os.path.normcase(os.fspath(resolve_real(Path(dp) / fn)))
                            if fpath_real not in known_target_reals:
                                raise NWUError(
                                    EXIT_CONFLICT,
                                    "INTENT_RECOVERY_UNEXPECTED_FILE_IN_DIR",
                                    f"Unexpected out-of-band file {fn!r} inside created_dir {rel_dir}; refusing destructive cleanup",
                                )
                    if errors:
                        raise NWUError(EXIT_IO, "INTENT_RECOVERY_CLEANUP_FAILED", str(errors[0])) from errors[0]

            for tgt in targets:
                tpath = assert_no_junction_escape(novel_dir / tgt["relpath"], novel_dir, code="INTENT_TARGET_ESCAPE")
                if (novel_dir / tgt["relpath"]).is_symlink():
                    raise NWUError(EXIT_CONFLICT, "INTENT_TARGET_ESCAPE", f"Intent target cannot be a symlink: {tgt['relpath']}")
                if tpath.exists() and not tpath.is_file():
                    raise NWUError(
                        EXIT_CONFLICT,
                        "INTENT_RECOVERY_UNEXPECTED_LIVE_SHA",
                        f"Target {tgt['relpath']} is not a regular file; refusing recovery mutation",
                    )
                live_exists = tpath.is_file()
                live_sha = sha256_file(tpath) if live_exists else None
                before_sha = tgt.get("before_sha")
                after_sha = tgt.get("after_sha")
                if tgt.get("existed_before"):
                    allowed = (
                        (live_exists and live_sha == before_sha)
                        or (after_sha is not None and live_exists and live_sha == after_sha)
                        or (after_sha is None and not live_exists)
                    )
                    if not allowed:
                        raise NWUError(
                            EXIT_CONFLICT,
                            "INTENT_RECOVERY_UNEXPECTED_LIVE_SHA",
                            f"Target {tgt['relpath']} has unexpected out-of-band SHA {live_sha!r}; refusing to overwrite during WAL recovery",
                        )
                else:
                    if live_exists and live_sha != after_sha:
                        raise NWUError(
                            EXIT_CONFLICT,
                            "INTENT_RECOVERY_UNEXPECTED_LIVE_SHA",
                            f"Target {tgt['relpath']} has unexpected out-of-band SHA {live_sha!r}; refusing to delete during WAL recovery",
                        )

            # Pre-validate ALL backup files before mutating any target on disk
            validated_restores: list[tuple[Path, bytes | None, str | None]] = []
            for tgt in reversed(targets):
                tpath = assert_no_junction_escape(novel_dir / tgt["relpath"], novel_dir, code="INTENT_TARGET_ESCAPE")
                if (novel_dir / tgt["relpath"]).is_symlink():
                    raise NWUError(EXIT_CONFLICT, "INTENT_TARGET_ESCAPE", f"Intent target cannot be a symlink: {tgt['relpath']}")
                if tgt.get("existed_before"):
                    bkp_name = tgt.get("backup_name")
                    bkp_path = (staging_subdir / bkp_name) if isinstance(bkp_name, str) and bkp_name else None
                    if bkp_path and (not re.fullmatch(r"before_[0-9]+\.bin", bkp_name)
                                     or _intent_sha(novel_dir, bkp_path, "recovery") is None):
                        bkp_path = None
                    if not bkp_path or not bkp_path.is_file():
                        raise NWUError(
                            EXIT_IO,
                            "INTENT_RECOVERY_BACKUP_MISSING",
                            f"Cannot recover {tgt['relpath']}: backup file missing in {staging_subdir}",
                        )
                    bkp_bytes = read_bytes_strict(bkp_path)
                    expected_before = tgt.get("before_sha")
                    if expected_before and sha256_bytes(bkp_bytes) != expected_before:
                        raise NWUError(
                            EXIT_IO,
                            "INTENT_RECOVERY_BACKUP_CORRUPT",
                            f"Backup SHA mismatch during recovery of {tgt['relpath']}",
                        )
                    validated_restores.append((tpath, bkp_bytes, expected_before))
                else:
                    validated_restores.append((tpath, None, None))

            # Roll back every target to its exact pre-transaction state and verify before_sha
            action = "rolled_back_incomplete_intent"
            for (tpath, bkp_bytes, expected_before), tgt in zip(validated_restores, reversed(targets)):
                if _intent_sha(novel_dir, tpath, "recovery") == expected_before:
                    continue
                _check_image(novel_dir, tpath, tgt["after_sha"])
                if bkp_bytes is not None:
                    restored_sha = atomic_write_bytes(tpath, bkp_bytes, verify_readback=True)
                    if expected_before and restored_sha != expected_before:
                        raise NWUError(
                            EXIT_IO,
                            "INTENT_RECOVERY_SHA_MISMATCH",
                            f"Restored target SHA mismatch for {tpath}",
                        )
                elif tpath.is_file():
                    try:
                        tpath.unlink()
                        _fsync_dir(tpath.parent)
                    except OSError as exc:
                        raise NWUError(
                            EXIT_IO,
                            "INTENT_RECOVERY_CLEANUP_FAILED",
                            f"Failed removing partial target {tpath}: {exc}",
                        ) from exc

            # Remove any newly created directories (strictly bottom-up rmdir, never rmtree unexpected files)
            for rel_dir in reversed(intent.get("created_dirs", [])):
                dpath = assert_no_junction_escape(novel_dir / rel_dir, novel_dir, code="INTENT_DIR_ESCAPE")
                if paths_equal(dpath, novel_dir):
                    raise NWUError(EXIT_CONFLICT, "INTENT_DIR_ESCAPE", f"Intent created_dir escapes novel: {rel_dir}")
                if dpath.is_dir():
                    try:
                        for folder in reversed(scanned.get(rel_dir, ())):
                            if os.path.lexists(folder):
                                _rmdir_owned(novel_dir, folder)
                        if os.path.lexists(dpath):
                            raise OSError(errno.ENOTEMPTY, "Directory changed after preflight", str(dpath))
                    except OSError as exc:
                        raise NWUError(
                            EXIT_CONFLICT,
                            "INTENT_RECOVERY_UNEXPECTED_FILE_IN_DIR",
                            f"Refusing non-empty created_dir removal {dpath}: {exc}",
                        ) from exc

        for t in targets:
            _check_image(novel_dir, novel_dir / t["relpath"], t["after_sha" if all_match_after else "before_sha"])
        # Double-crash safe cleanup order: unlink intent_path FIRST (all targets verified), THEN remove staging_subdir!
        try:
            intent_path.unlink()
            _fsync_dir(intent_path.parent)
        except OSError as exc:
            raise NWUError(EXIT_IO, "INTENT_UNLINK_FAILED", f"Failed removing {intent_path}: {exc}") from exc
        _release_intent_stage(novel_dir, staging_subdir, targets)

        recovered.append(
            {
                "operation_id": intent.get("operation_id"),
                "operation": intent.get("operation"),
                "action": action,
            }
        )
    return recovered


def execute_write_ahead_transaction(
    novel_dir: Path,
    intent_history_dir: Path,
    *,
    operation: str,
    targets: list[tuple[Path, bytes | None]],
    delta_id: str | None = None,
    batch_id: str | None = None,
    created_dirs: list[str] | None = None,
    inverse_meta: dict[str, Any] | None = None,
    create_only: bool = False,
    expected_before: dict[Path, str] | None = None,
) -> dict[str, Any]:
    """Durable multi-target write-ahead intent transaction under the shared novel lock.

    Writes full intent + pre-images + post-images to intent_history_dir BEFORE first os.replace().
    Supports deterministic crash testing via env NWU_TEST_CRASH_AFTER_TARGET_INDEX=<int>.
    """
    op_id = f"OP_{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S')}_{uuid.uuid4().hex[:8]}"
    assert_no_junction_escape(intent_history_dir, novel_dir, code="PATH_CONTAINMENT_VIOLATION")
    staging_name = f".intent_stage_{op_id}"
    staging_dir = intent_history_dir / staging_name
    intent_path = intent_history_dir / f"intent_{op_id}.json"

    if create_only and any(p.exists() or p.is_symlink() for p, _ in targets):
        raise NWUError(EXIT_CONFLICT, "OUTPUT_EXISTS", "Choose a new name for each output.")
    intent_history_dir.mkdir(parents=True, exist_ok=True)
    assert_no_junction_escape(intent_history_dir, novel_dir, code="PATH_CONTAINMENT_VIOLATION")
    _check_members(novel_dir, [p for p, _ in targets])
    staging_dir.mkdir(parents=True, exist_ok=True)

    target_records: list[dict[str, Any]] = []
    prepared_writes: list[tuple[Path, bytes | None, str | None]] = []

    for idx, (target_path, after_bytes) in enumerate(targets):
        if target_path.is_symlink():
            _release_intent_stage(novel_dir, staging_dir, target_records)
            raise NWUError(
                EXIT_CONFLICT,
                "PATH_CONTAINMENT_VIOLATION",
                f"Transactional target cannot be a symlink: {target_path}",
            )
        try:
            real_tgt = assert_no_junction_escape(target_path, novel_dir, code="PATH_CONTAINMENT_VIOLATION")
        except NWUError:
            _release_intent_stage(novel_dir, staging_dir, target_records)
            raise
        if real_tgt.exists() and not real_tgt.is_file():
            _release_intent_stage(novel_dir, staging_dir, target_records)
            raise NWUError(
                EXIT_IO,
                "INVALID_TRANSACTION_TARGET",
                f"Transactional target exists and is not a regular file: {target_path}",
            )
        for immutable_dir in (novel_dir / "SOURCE" / "ORIGINAL", novel_dir / "SOURCE" / "WITNESSES"):
            if is_within(real_tgt, immutable_dir):
                _release_intent_stage(novel_dir, staging_dir, target_records)
                raise NWUError(
                    EXIT_CONFLICT,
                    "FORBIDDEN_SOURCE_WRITE",
                    f"Transactional target touches immutable source tree: {target_path}",
                )
        relpath = real_tgt.relative_to(resolve_real(novel_dir)).as_posix()
        existed = real_tgt.is_file()
        if create_only and existed:
            raise NWUError(EXIT_CONFLICT, "OUTPUT_EXISTS", f"Cannot replace {real_tgt.name}.")
        before_sha: str | None = None
        backup_name: str | None = None
        if existed:
            before_bytes = read_bytes_strict(real_tgt)
            before_sha = sha256_bytes(before_bytes)
            backup_name = f"before_{idx}.bin"
            atomic_write_bytes(staging_dir / backup_name, before_bytes, verify_readback=False)

        after_sha: str | None = None
        staged_name: str | None = None
        if after_bytes is not None:
            after_sha = sha256_bytes(after_bytes)
            staged_name = f"after_{idx}.bin"
            atomic_write_bytes(staging_dir / staged_name, after_bytes, verify_readback=False)

        inv_payload = (inverse_meta or {}).get(relpath) or {
            "restore_mode": "backup_bytes" if existed else "unlink_new_file",
            "existed_before": existed,
            "before_sha": before_sha,
            "backup_name": backup_name,
        }
        target_records.append(
            {
                "relpath": relpath,
                "existed_before": existed,
                "before_sha": before_sha,
                "after_sha": after_sha,
                "backup_name": backup_name,
                "staged_name": staged_name,
                "inverse_delta": inv_payload,
            }
        )
        prepared_writes.append((real_tgt, after_bytes, after_sha))

    intent_doc = {
        "schema_version": 1,
        "operation_id": op_id,
        "delta_id": delta_id,
        "operation": operation,
        "status": "PREPARED",
        "novel": novel_dir.name,
        "history": intent_history_dir.relative_to(novel_dir).as_posix(),
        "batch_id": batch_id,
        "staging_subdir": staging_name,
        "created_dirs": created_dirs or [],
        "targets": target_records,
        "created_at": utc_now_iso(),
    }
    for path, digest in (expected_before or {}).items():
        _check_image(novel_dir, path, digest)
    _created_scope(novel_dir, created_dirs or [], target_records)
    for t in target_records:
        _check_image(novel_dir, novel_dir / t["relpath"], t["before_sha"])
        for name, digest in (("backup_name", "before_sha"), ("staged_name", "after_sha")):
            if t[name]:
                _check_image(novel_dir, staging_dir / t[name], t[digest])
    # Step 1: Write durable intent BEFORE any os.replace on live targets
    atomic_write_json(intent_path, intent_doc)

    # Optional test-only crash hook (active strictly when NWU_TEST_MODE=1)
    crash_after = None
    if os.environ.get("NWU_TEST_MODE") == "1":
        crash_env = os.environ.get("NWU_TEST_CRASH_AFTER_TARGET_INDEX")
        if crash_env is not None and crash_env.strip().lstrip("-").isdigit():
            crash_after = int(crash_env)

    if crash_after is not None and crash_after < 0:
        os._exit(99)  # Simulate hard crash right after intent written, before first replace

    # Step 2: Apply targets atomically
    for idx, (real_tgt, after_bytes, after_sha) in enumerate(prepared_writes):
        _check_image(novel_dir, real_tgt, target_records[idx]["before_sha"])
        if after_bytes is None:
            if real_tgt.is_file():
                real_tgt.unlink()
                _fsync_dir(real_tgt.parent)
        else:
            actual = atomic_write_bytes(real_tgt, after_bytes, verify_readback=True, create_only=create_only)
            if actual != after_sha:
                raise NWUError(EXIT_IO, "SHA_READBACK_MISMATCH", f"Target SHA mismatch on {real_tgt}")
        if crash_after is not None and idx == crash_after:
            os._exit(99)  # Simulate hard crash strictly between target idx and idx+1

    for t in target_records:
        _check_image(novel_dir, novel_dir / t["relpath"], t["after_sha"])
    intent_path.unlink()
    _fsync_dir(intent_path.parent)
    _release_intent_stage(novel_dir, staging_dir, target_records)

    return {
        "operation_id": op_id,
        "delta_id": delta_id,
        "targets": [
            {"relpath": t["relpath"], "before_sha": t["before_sha"], "after_sha": t["after_sha"]}
            for t in target_records
        ],
    }


@contextlib.contextmanager
def novel_commit_lock(novel_dir: Path, *, recover: bool = False, authorize_recovery=None) -> Iterator[list[dict[str, Any]]]:
    """Recovery requires an explicit host check of the original transaction, independent of the next action."""
    assert_no_junction_escape(novel_dir / "history", novel_dir, code="PATH_CONTAINMENT_VIOLATION")
    workspace = novel_dir.parent.parent
    lock_path = get_os_lock_dir(workspace) / f"novel_{novel_dir.name}.lock"
    with NonBlockingFileLock(lock_path):
        if (not recover or authorize_recovery is None) and (pending := _iter_intent_files(novel_dir)):
            raise NWUError(EXIT_CONFLICT, "WAL_PENDING", f"Pending {', '.join(p.relative_to(novel_dir).as_posix() for p in pending)}. Check original permissions before recovery.")
        recovered = recover_pending_intents(novel_dir, authorize=authorize_recovery) if recover else []
        yield recovered


# ---------------------------------------------------------------------------
# Range & Chapter List Parsing
# ---------------------------------------------------------------------------

MAX_BATCH_CHAPTER_SPAN = 5000


def parse_chapter_range(expr: str) -> dict[str, Any]:
    """Normalize flexible range syntax (201-300, c201-300, chương 201-300, C201_300) -> C201_300."""
    if not isinstance(expr, str) or not expr.strip():
        raise NWUError(EXIT_USAGE, "INVALID_RANGE", "Empty chapter range expression")
    s = expr.strip()
    # Strip optional leading prefixes like chương, chuong, chapter, ch., c, 第 and trailing 章
    s_clean = re.sub(r"^(?:chương|chuong|chapter|ch\.|c|第)\s*", "", s, flags=re.IGNORECASE)
    s_clean = re.sub(r"\s*章$", "", s_clean)
    s_clean = s_clean.strip()

    m_pair = re.match(r"\A([0-9]+)\s*(?:[-_~–—]|to|đến)\s*(?:c|chương|chuong|chapter|ch\.)?\s*([0-9]+)\Z", s_clean, re.IGNORECASE)
    if m_pair:
        start = int(m_pair.group(1))
        end = int(m_pair.group(2))
    else:
        m_single = re.match(r"\A([0-9]+)\Z", s_clean)
        if not m_single:
            raise NWUError(EXIT_USAGE, "INVALID_RANGE", f"Cannot parse chapter range: {expr!r}")
        start = end = int(m_single.group(1))

    if start < 1 or end < 1 or start > end:
        raise NWUError(EXIT_USAGE, "INVALID_RANGE", f"Invalid bounds (require 1 <= start <= end): {start}..{end}")
    if (end - start + 1) > MAX_BATCH_CHAPTER_SPAN:
        raise NWUError(
            EXIT_USAGE,
            "RANGE_TOO_LARGE",
            f"Chapter range {start}..{end} spans {end - start + 1} chapters, exceeding limit {MAX_BATCH_CHAPTER_SPAN}",
        )

    return {
        "start": start,
        "end": end,
        "canonical": f"C{start}_{end}",
        "chapters": list(range(start, end + 1)),
    }


def parse_chapter_selection(expr: str) -> list[int]:
    """Parse single chapter, range, or comma-separated list of chapters/ranges into sorted unique ints."""
    if not isinstance(expr, str) or not expr.strip():
        raise NWUError(EXIT_USAGE, "INVALID_CHAPTERS", "Empty chapters expression")
    result: set[int] = set()
    for part in expr.split(","):
        part = part.strip()
        if not part:
            continue
        rng = parse_chapter_range(part)
        result.update(rng["chapters"])
        if len(result) > MAX_BATCH_CHAPTER_SPAN:
            raise NWUError(
                EXIT_USAGE,
                "RANGE_TOO_LARGE",
                f"Chapter selection spans {len(result)} chapters, exceeding limit {MAX_BATCH_CHAPTER_SPAN}",
            )
    if not result:
        raise NWUError(EXIT_USAGE, "INVALID_CHAPTERS", f"No chapters parsed from {expr!r}")
    return sorted(result)


# ---------------------------------------------------------------------------
# Shared Canonical Chapter-Slice Byte Boundary Parser
# ---------------------------------------------------------------------------

def chinese_numeral_to_int(text: str, *, colloquial_shorthand: bool = False) -> int | None:
    """Convert Arabic digits or Chinese numerals (一..九万九千九百九十九) to positive int.

    Keep ``colloquial_shorthand=False`` (default) for chapter headings (三百五 -> 305).
    Pass ``colloquial_shorthand=True`` for story prose counts (三百五 -> 350, 两千五 -> 2500,
    一万五 -> 15000, 一万二千五 -> 12500; explicit zero 三百零五 -> 305 in both modes).

    Also tolerates two real-world webnovel heading forms:
    - Omitted 百 before tens (e.g. 第一九十九章 -> 199, 第二三十五章 -> 235)
    - Pure digit-by-digit strings without units (e.g. 一九九 -> 199, 二〇五 -> 205)
    """
    s = text.strip()
    if not s:
        return None
    if s.isdigit():
        val = int(s)
        return val if val >= 1 else None
    if all(ch in CN_DIGITS for ch in s):
        if len(s) == 1:
            val = CN_DIGITS[s]
            return val if val >= 1 else None
        val = int("".join(str(CN_DIGITS[ch]) for ch in s))
        return val if val >= 1 else None
    if re.fullmatch(r"[一二三四五六七八九两兩][一二三四五六七八九]十[一二三四五六七八九]?", s):
        d1 = CN_DIGITS[s[0]]
        d2 = CN_DIGITS[s[1]]
        d3 = CN_DIGITS[s[3]] if len(s) == 4 else 0
        return d1 * 100 + d2 * 10 + d3
    total = 0
    section = 0
    num = 0
    last_unit: int | None = None
    has_any = False
    for idx, ch in enumerate(s):
        if ch in CN_DIGITS:
            num = CN_DIGITS[ch]
            if num == 0:
                last_unit = None
            has_any = True
        elif ch in CN_UNITS:
            has_any = True
            unit = CN_UNITS[ch]
            if unit == 10000:
                section = (section + num) if (section + num) else 1
                total += section * unit
                section = 0
                num = 0
            else:
                if num == 0 and unit in (100, 1000) and idx:
                    return None  # Stacked scales such as 千百万 are not exact counts.
                if num == 0 and unit in (10, 100, 1000):
                    num = 1
                section += num * unit
                num = 0
            last_unit = unit
        else:
            return None
    if not has_any:
        return None
    if (
        colloquial_shorthand
        and num > 0
        and last_unit is not None
        and last_unit >= 100
        and len(s) >= 2
        and s[-1] in CN_DIGITS
        and s[-2] in CN_UNITS
    ):
        num *= last_unit // 10
    res = total + section + num
    return res if res >= 1 else None


def _strip_hako_prefix(line: str, hako_prefix: str) -> str:
    if hako_prefix and line.startswith(hako_prefix):
        return line[len(hako_prefix):]
    if line.startswith("*** "):
        return line[4:]
    return line


def _extract_chapter_number(heading: str, profile: dict[str, Any], mode: str) -> int | None:
    hako_prefix = profile.get("reader_prefix_rule", {}).get("hako_prefix", "*** ")
    stripped = _strip_hako_prefix(heading, hako_prefix)
    # Never truncate decimal sub-chapter headings (e.g. Chương 98.5 / 第98.5章) down to integer 98.
    if DECIMAL_SUBCHAPTER_HEADING_RE.match(stripped):
        return None
    if mode in ("reader", "auto"):
        m_vi = VI_CHAPTER_HEADING_RE.match(stripped)
        if m_vi:
            val = int(m_vi.group(1))
            return val if val >= 1 else None
    # Try CN 第...章
    m_cn = re.search(r"第\s*([0-9一二三四五六七八九十百千万萬零〇两兩]+)\s*章", stripped)
    if m_cn:
        return chinese_numeral_to_int(m_cn.group(1))
    # Fallback: first positive integer in heading matching chapter_heading_regex
    m_num = re.search(r"([1-9][0-9]*)", stripped)
    if m_num:
        return int(m_num.group(1))
    return None


@dataclass
class ChapterSlice:
    chapter_num: int
    heading_line: str
    start_byte: int
    end_byte: int
    start_line: int  # 1-based
    end_line: int    # 1-based inclusive
    raw_bytes: bytes
    sha256: str
    body_text: str
    nonempty_before: int = 0


def parse_chapters_from_bytes(
    raw_bytes: bytes,
    profile: dict[str, Any],
    mode: str = "reader",
) -> list[ChapterSlice]:
    """Parse canonical chapter byte slices from UTF-8 text bytes.

    Canonical byte boundary (CLI_INTERFACE.md):
    exact UTF-8 byte sequence starting at byte 0 of its chapter heading line through
    the byte immediately preceding the next chapter heading line (or EOF for final chapter).
    """
    try:
        full_text = raw_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise NWUError(EXIT_IO, "UTF8_DECODE_ERROR", f"Cannot decode chapter bytes as UTF-8: {exc}") from exc
    if "\ufffd" in full_text:
        raise NWUError(EXIT_IO, "REPLACEMENT_CHAR_ERROR", "Replacement char U+FFFD in chapter text")

    heading_rx = re.compile(profile.get("chapter_heading_regex", r"^第[0-9一二三四五六七八九十百千万零两]+章(?:\s+.*)?$"))
    false_guards = [re.compile(g["pattern"]) for g in profile.get("false_heading_guards", [])]
    hako_prefix = profile.get("reader_prefix_rule", {}).get("hako_prefix", "*** ")

    byte_lines = raw_bytes.splitlines(keepends=True)
    headings: list[tuple[int, int, int, str]] = []  # (line_idx_0, byte_offset, ch_num, line_text)
    offset = 0

    for idx, bline in enumerate(byte_lines):
        line_text = bline.decode("utf-8").rstrip("\r\n")
        if mode == "reader" and idx == 0:
            line_text = line_text.removeprefix("\ufeff")  # Match the heading without changing byte offsets.
        is_false = any(g.search(line_text) or mode=="reader" and g.search(_strip_hako_prefix(line_text,hako_prefix)) for g in false_guards)
        matched = False
        if not is_false:
            if mode == "source":
                matched = heading_rx.search(line_text) is not None
            elif mode == "reader":
                stripped = _strip_hako_prefix(line_text, hako_prefix)
                matched = (VI_CHAPTER_HEADING_RE.match(stripped) is not None) or (heading_rx.search(stripped) is not None)
            else:
                stripped = _strip_hako_prefix(line_text, hako_prefix)
                matched = (VI_CHAPTER_HEADING_RE.match(stripped) is not None) or (heading_rx.search(stripped) is not None)

        if matched:
            ch_num = _extract_chapter_number(line_text, profile, mode)
            if ch_num is not None:
                headings.append((idx, offset, ch_num, line_text))
        offset += len(bline)

    slices: list[ChapterSlice] = []
    nonempty = [0]
    for line in byte_lines:
        nonempty.append(nonempty[-1]+bool(line.strip()))
    total_lines = len(byte_lines)
    total_bytes = len(raw_bytes)
    for i, (line_idx, start_byte, ch_num, heading_line) in enumerate(headings):
        if i + 1 < len(headings):
            next_line_idx, end_byte, _, _ = headings[i + 1]
            end_line = next_line_idx  # 1-based inclusive = (next_line_idx - 1) + 1
        else:
            end_byte = total_bytes
            end_line = total_lines

        chunk_bytes = raw_bytes[start_byte:end_byte]
        chunk_text = chunk_bytes.decode("utf-8")
        # Body text excludes the first line (heading line)
        split_first = chunk_text.splitlines()
        body_text = "\n".join(split_first[1:]) if len(split_first) > 1 else ""
        slices.append(
            ChapterSlice(
                chapter_num=ch_num,
                heading_line=heading_line,
                start_byte=start_byte,
                end_byte=end_byte,
                start_line=line_idx + 1,
                nonempty_before=nonempty[line_idx],
                end_line=end_line,
                raw_bytes=chunk_bytes,
                sha256=sha256_bytes(chunk_bytes),
                body_text=body_text,
            )
        )
    return slices


# ---------------------------------------------------------------------------
# Authority Metadata, CSV, Profile
# ---------------------------------------------------------------------------

def schemas_dir(workspace: Path) -> Path:
    return workspace / "workflow" / "schemas"


def validate_novel_profile_doc(workspace: Path, novel_dir: Path, doc: Any) -> dict[str, Any]:
    if not isinstance(doc, dict):
        raise NWUError(EXIT_USAGE, "INVALID_NOVEL_PROFILE", "NOVEL_PROFILE.json invalid: root must be a JSON object")
    errs = vs.validate_json_schema(doc, vs.load_schema(schemas_dir(workspace), "NOVEL_PROFILE.schema.json", doc))
    if not errs:
        errs.extend(vs.validate_novel_profile_invariants(doc))
    if novel_dir.name != "_template":
        pid = doc.get("novel_id")
        if pid != novel_dir.name:
            errs.append(f"NOVEL_ID_DIR_MISMATCH:profile={pid!r}:dir={novel_dir.name!r}")
    if errs:
        raise NWUError(EXIT_USAGE, "INVALID_NOVEL_PROFILE", f"NOVEL_PROFILE.json invalid: {errs[0]}", {"errors": errs})
    return doc


def load_novel_profile(workspace: Path, novel_dir: Path) -> dict[str, Any]:
    path = novel_dir / "NOVEL_PROFILE.json"
    return validate_novel_profile_doc(workspace, novel_dir, read_json_file(path))


def load_batch_state(workspace: Path, batch_dir: Path) -> dict[str, Any]:
    path = batch_dir / "BATCH_STATE.json"
    doc = read_json_file(path)
    if "reserved_range" in doc:
        doc.setdefault("chapter_range",doc.pop("reserved_range"))
    doc.pop("chapters_hold",None)
    errs = vs.validate_json_schema(doc, vs.load_schema(schemas_dir(workspace), "BATCH_STATE.schema.json", doc))
    if not errs:
        errs.extend(vs.validate_batch_state_invariants(doc))
        if doc["batch_id"] != batch_dir.name or doc["novel_id"] != batch_dir.parents[1].name:
            errs.append("BATCH_ID_MISMATCH")
    if errs:
        raise NWUError(EXIT_USAGE, "INVALID_BATCH_STATE", f"BATCH_STATE.json invalid: {errs[0]}", {"errors": errs})
    return doc


def read_chapter_map(novel_dir: Path) -> list[dict[str, str]]:
    path = novel_dir / "CHAPTER_MAP.csv"
    text = read_utf8_strict(path)
    errs = vs.validate_chapter_map_csv(text)
    if errs:
        raise NWUError(EXIT_USAGE, "INVALID_CHAPTER_MAP", f"CHAPTER_MAP.csv invalid: {errs[0]}", {"errors": errs})
    rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    return [dict(zip(rows[0], r)) for r in rows[1:]]


def serialize_chapter_map(rows: list[dict[str, str]], header=None) -> bytes:
    if header is None:
        header = vs.CHAPTER_MAP_HEADERS if rows and "posted" in rows[0] else vs.CHAPTER_MAP_CURRENT
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([str(row.get(col, "")) for col in header])
    text = buf.getvalue()
    errs = vs.validate_chapter_map_csv(text)
    if errs:
        raise NWUError(EXIT_USAGE, "INVALID_CHAPTER_MAP", f"Generated CHAPTER_MAP.csv invalid: {errs[0]}", {"errors": errs})
    return text.encode("utf-8")


def read_negative_keep(workspace: Path, novel_dir: Path) -> list[dict[str, Any]]:
    path = assert_no_junction_escape(novel_dir / "NEGATIVE_KEEP.jsonl", novel_dir)
    if not path.is_file():
        return []
    text = read_utf8_strict(path)
    schema = vs.load_schema(schemas_dir(workspace), "NEGATIVE_KEEP.schema.json")
    records: list[dict[str, Any]] = []
    for idx, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            rec = strict_json_loads(line)
        except (json.JSONDecodeError, ValueError) as exc:
            raise NWUError(EXIT_USAGE, "NEGATIVE_KEEP_JSON_ERROR", f"Invalid JSON at line {idx}: {exc}") from exc
        errs = vs.validate_json_schema(rec, schema)
        if errs:
            raise NWUError(EXIT_USAGE, "INVALID_NEGATIVE_KEEP", f"Line {idx} invalid: {errs[0]}", {"errors": errs})
        if isinstance(rec,dict):
            rec.pop("keep_id",None)
            rec.pop("unchanged_verified",None)
        records.append(rec)
    return records


def indexed_chapters(data, profile, mode="reader"):
    parts = parse_chapters_from_bytes(data, profile, mode)
    ids = [s.chapter_num for s in parts]
    if not ids or ids != sorted(set(ids)):
        raise NWUError(EXIT_CONFLICT, "CHAPTER_ORDER", f"Expected unique ascending {mode} headings, got {ids}")
    if data[:parts[0].start_byte].strip():
        raise NWUError(EXIT_CONFLICT, "UNASSIGNED_TEXT", "Text before first chapter, check heading settings")
    return {s.chapter_num: s for s in parts}


def historical_chapters(nd, profile, chapters, edition):
    """Read only explicitly mapped historical text. Never resolve CURRENT through this path."""
    wanted = set(chapters)
    if not wanted or edition not in {e["edition_id"] for e in profile["editions"]}:
        raise NWUError(EXIT_USAGE, "INVALID_HISTORY_SCOPE", str(edition))
    groups = {}
    assert_no_junction_escape(nd/"CHAPTER_MAP.csv", nd)
    for row in read_chapter_map(nd):
        if row["edition_id"] != edition or row.get("posted","").lower() != "true":
            continue
        num = int(row["canonical_chapter"])
        if num not in wanted:
            continue
        raw = row.get("posted_reader_relpath","")
        rel = Path(raw)
        if (not rel.parts or rel.anchor or ":" in raw or ".." in rel.parts or
                rel.parts[0] not in {"history","exports","batches"} or rel.suffix.lower() not in {".txt",".md"}):
            raise NWUError(EXIT_CONFLICT,"INVALID_HISTORY_PATH",raw)
        path = assert_no_junction_escape(nd/rel,nd)
        groups.setdefault(path,[]).append((num,row.get("chapter_byte_sha256")))
    result = {}
    for path,refs in groups.items():
        parts = indexed_chapters(read_bytes_strict(path),profile)
        for num,digest in refs:
            if num in result or num not in parts or digest and digest.lower()!=sha256_bytes(parts[num].raw_bytes):
                raise NWUError(EXIT_CONFLICT,"HISTORY_MISMATCH",f"{path} C{num}")
            result[num] = (path,parts[num])
    if wanted-result.keys():
        raise NWUError(EXIT_CONFLICT,"HISTORY_MISSING",str(sorted(wanted-result.keys())))
    return result


def tier2_problems(folder, master, profile):
    """One read-only validation path for diagnose and the upgrade fallback (Master v2)."""
    from workflow.helpers import terms
    root = folder.parent.parent
    problems = {}
    editions = None
    try:
        # Retired settings are reported separately. Validate all other fields on a copy.
        current = {k: v for k, v in profile.items() if k not in RETIRED_CONFIG_KEYS}
        checked = validate_novel_profile_doc(root, folder, current)
        editions = {e["edition_id"] for e in checked["editions"]}
    except (NWUError, ValueError, KeyError, TypeError, AttributeError) as exc:
        problems["unreadable_profile"] = str(exc)
    errors = terms.master_schema_issues(root, folder, master)
    if not errors and editions is not None:
        errors = list(terms.term_issues(master, editions))
    if errors:
        problems["unreadable_master"] = errors[0]
        editions = None
    cp = folder / "CAST_RELATIONS.json"
    try:
        if not cp.exists() and not cp.is_symlink():
            problems["missing_cast"] = "Missing CAST_RELATIONS.json"
        elif cp.is_symlink() or getattr(cp.lstat(), "st_file_attributes", 0) & 1024 or not cp.is_file():
            problems["invalid_cast"] = "Unsafe CAST_RELATIONS.json"
        else:
            cast = read_json_file(assert_no_junction_escape(cp, folder))
            errors = terms.cast_issues(root, cast, master, editions)
            if errors:
                problems["invalid_cast"] = errors[0]
    except (NWUError, OSError, ValueError) as exc:
        problems["invalid_cast"] = str(exc)
    return problems


def drive_issues(folder, state=None, preloaded=None):
    """Check project files without selecting, renaming or repairing Drive copies."""
    history = folder/"history"
    if history.is_dir() and not history.is_symlink() and not getattr(history.lstat(),"st_file_attributes",0) & 1024:
        for item in history.glob(".intent_stage_*"):
            op = item.name.removeprefix(".intent_stage_")
            if not os.path.lexists(history/f"intent_{op}.json"):
                yield f"WAL_STAGE_RETAINED:{folder.name}/history/{item.name}"
    if state is None:
        expected = ["NOVEL_PROFILE.json", "MASTER_GLOSSARY.json", "CANON_STYLE.md"]
        if (folder/"MASTER_GLOSSARY.json").is_file():
            try:
                master = preloaded["master"] if preloaded is not None else read_json_file(assert_no_junction_escape(folder/"MASTER_GLOSSARY.json",folder))
                if type(master.get("schema_version")) is int and master.get("schema_version") == 2:
                    expected.append("CAST_RELATIONS.json")
                    if preloaded is None:
                        # Normal batch validation remains strict, including retired fields.
                        from workflow.helpers.terms import validate_master
                        if (folder / "CAST_RELATIONS.json").is_file():
                            errors = validate_master(folder.parent.parent, folder, master)
                            if errors:
                                yield f"INVALID_TIER2:{folder.name}/{errors[0]}"
                    else:
                        problems = tier2_problems(folder, master, preloaded["profile"])
                        preloaded["tier2_problems"] = problems
                        for reason, detail in problems.items():
                            if reason == "unreadable_profile":
                                yield f"CHECK_DRIVE_COPY:{folder.name}/Tier2"
                            elif reason != "missing_cast":
                                yield f"INVALID_TIER2:{folder.name}/{detail}"
            except (OSError,ValueError,AttributeError,NWUError):
                yield f"CHECK_DRIVE_COPY:{folder.name}/Tier2"
        known = set(expected) | {"CAST_RELATIONS.json", "NEGATIVE_KEEP.jsonl", "DOMAIN_ERRORS_AND_LORE.md", "ACTIVE_BATCHES.json"}
    else:
        stage = state.get("stage")
        expected = ["SOURCE_CLEAN.txt"] if stage in ("W2","W3","W4") else []
        if stage == "W4":
            expected.append("RAW0.txt")
        if stage in ("W5","W6") or state.get("completed") == "reader":
            expected.append("Reader_CURRENT.txt")
        elif not (folder/"Reader_CURRENT.txt").is_file() and (folder/"staging/W4.json").is_file():
            # A resumed draft can be the only surviving evidence of a prior Reader.
            try:
                draft = read_json_file(assert_no_junction_escape(folder/"staging/W4.json", folder))
                if not isinstance(draft, dict) or draft.get("base") != "RAW0.txt":
                    expected.append("Reader_CURRENT.txt")
            except (OSError, ValueError, NWUError):
                yield f"CHECK_DRIVE_COPY:{folder.name}/staging/W4.json"
                expected.append("Reader_CURRENT.txt")
        known = {"BATCH_STATE.json","SOURCE_CLEAN.txt","Reader_CURRENT.txt","RAW0.txt"}
    names = {p.name for p in folder.iterdir()}
    for name in sorted(names):
        clean = name.partition("__tmp")[0].removesuffix(".gdoc").replace(" (1)", "")
        if name == clean:
            continue
        key = next((k for k in known if clean in (k, Path(k).stem)), None)
        if key or clean in names or "__tmp" in name:
            yield f"CHECK_DRIVE_COPY:{folder.name}/{name}"
            if key and key not in expected:
                expected.append(key)
    for key in expected:
        if not (folder/key).is_file():
            yield f"MISSING_PROJECT_FILE:{folder.name}/{key}"


def reader_interrupted(bd, state):
    return any(issue.startswith("MISSING_PROJECT_FILE:") and issue.endswith("/Reader_CURRENT.txt")
               for issue in drive_issues(bd, state))


def reader_chapters(novel_dir, profile, chapters, *, edition_id=None, batch_id=None, origins_out=None):
    """Resolve only requested current chapters. An explicit batch disambiguates overlap."""
    edition = edition_id or profile.get("primary_edition_id", "default")
    wanted = None if chapters is None else list(chapters)
    if wanted is None and not batch_id:
        raise NWUError(EXIT_USAGE, "MISSING_SELECTION", "Specify a batch or chapters")
    if wanted is not None and (not wanted or len(set(wanted)) != len(wanted)):
        raise NWUError(EXIT_USAGE, "INVALID_SELECTION", str(wanted))
    root = assert_no_junction_escape(novel_dir / "batches", novel_dir)
    if batch_id:
        candidates = [root / validate_identifier(batch_id, "batch_id")]
    else:
        candidates = sorted(root.iterdir()) if root.is_dir() else []
    found, origins = {}, {}
    for folder in candidates:
        path = assert_no_junction_escape(folder / "Reader_CURRENT.txt", novel_dir)
        if not folder.is_dir():
            continue
        meta = assert_no_junction_escape(folder / "BATCH_STATE.json", novel_dir)
        state = read_json_file(meta) if meta.exists() else {}
        if not path.is_file():
            covered = state.get("active_chapters")
            if (state.get("edition_id", edition) == edition and
                    not (wanted and covered and set(wanted).isdisjoint(covered)) and reader_interrupted(folder,state)):
                raise NWUError(EXIT_CONFLICT, "READER_MISSING", str(path))
            continue
        if state.get("edition_id", profile.get("primary_edition_id", "default")) != edition:
            continue
        if not state.get("edition_id") and len(profile.get("editions", [])) > 1:
            raise NWUError(EXIT_CONFLICT, "EDITION_UNCLEAR", str(folder))
        if state.get("novel_id", novel_dir.name) != novel_dir.name or state.get("batch_id", folder.name) != folder.name:
            raise NWUError(EXIT_CONFLICT, "READER_WRONG_PROJECT", str(folder))
        covered = state.get("active_chapters")
        if wanted and covered and set(wanted).isdisjoint(covered):
            continue
        parts = indexed_chapters(read_bytes_strict(path), profile)
        for number, part in parts.items():
            if wanted is not None and number not in wanted:
                continue
            if state.get("reader_status") == "draft":
                raise NWUError(EXIT_CONFLICT, "READER_DRAFT", f"Confirm intended text for {folder.name} C{number}")
            if number in found and (origins_out is not None or found[number].raw_bytes!=part.raw_bytes):
                raise NWUError(EXIT_CONFLICT, "READER_OVERLAP", f"C{number}: {origins[number]} / {path}")
            found[number], origins[number] = part, path
    missing = set(wanted or []) - found.keys()
    if missing or not found:
        raise NWUError(EXIT_CONFLICT, "READER_MISSING", f"{edition}: {sorted(missing) or batch_id}")
    if origins_out is not None:
        origins_out.update(origins)
    return [found[num] for num in (wanted or sorted(found))]


def w4_target(batch_dir):
    path = assert_no_junction_escape(batch_dir / "staging" / "W4.txt", batch_dir)
    if not path.is_file():
        raise NWUError(EXIT_CONFLICT, "NO_W4_DRAFT", "Start W4 on the actual Reader or RAW0 first.")
    return path


def protected_spans(records, chapter, *, uncertain=False):
    """Ambiguity can block removal, never silence a signal."""
    lines = {chapter.start_line+i: b.decode("utf-8") for i,b in enumerate(chapter.raw_bytes.splitlines())}
    spans = []
    for rec in records:
        scope = rec.get("scope", "line")
        if rec.get("chapter_id") != chapter.chapter_num and scope not in {"global", "batch"}:
            continue
        text = rec["source_exact"]
        hits = [n for n, s in lines.items() if text in s]
        if scope != "line":
            spans.extend((n, text) for n in hits)
            continue
        anchor = (rec.get("anchor_ref") or "").strip()
        mode = rec.get("coord_mode")
        combined = re.fullmatch(r"C(\d+):(.+)", anchor)
        if combined:
            if int(combined[1]) != chapter.chapter_num:
                if uncertain:
                    spans.extend((n, text) for n in hits)
                continue
            anchor = combined[2]
        number = None
        m = re.fullmatch(r"L?(\d+)", anchor)
        par = re.fullmatch(r"P?(\d+)(?::(.*))?" if mode == "nonempty_index" else r"P(\d+)(?::(.*))?", anchor)
        if m and mode == "absolute_line":
            number = int(m[1])
        elif par and mode in {"nonempty_index", "anchor_quote"}:
            nonempty = [n for n, s in lines.items() if s.strip()]
            pos = int(par[1]) - (0 if combined else chapter.nonempty_before)
            if 1 <= pos <= len(nonempty):
                number = nonempty[pos-1]
            if par[2]:
                hits = [n for n in hits if par[2] in lines[n]]
        elif mode == "anchor_quote":
            hits = [n for n in hits if anchor in lines[n]]
        if number in hits:
            spans.append((number, text))
        elif uncertain or (number is None and len(hits) == 1 and (not anchor or mode == "anchor_quote")):
            spans.extend((n, text) for n in hits)
    return spans


def collect_tracked_core_files(root: Path) -> dict[str, dict[str, Any]]:
    """Collect sorted relative paths + sha256 + bytes for all tracked Core files."""
    tracked: dict[str, dict[str, Any]] = {}
    root_real = resolve_real(root)
    for rel_root in CORE_TRACKED_ROOTS:
        p = root_real / rel_root
        if p.is_file():
            raw = p.read_bytes()
            tracked[rel_root] = {"sha256": sha256_bytes(raw), "bytes": len(raw)}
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
                tracked[rel] = {"sha256": sha256_bytes(raw), "bytes": len(raw)}
    return dict(sorted(tracked.items()))


def compute_core_manifest_sha(tracked_files: dict[str, dict[str, Any]]) -> str:
    canonical = json.dumps(tracked_files, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return sha256_bytes(canonical)


# ---------------------------------------------------------------------------
# W3_DIRECT Shared Helpers, zh Hygiene Guard & Genre Presets
# ---------------------------------------------------------------------------

ZH_HYGIENE_MAX_LINE_CHARS = 200
ZH_DIALOGUE_OPENERS: tuple[str, ...] = ("“", "「", "『", '"')
ZH_NOISE_LINE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\s*[（(]本章完[）)]\s*$"),
    re.compile(r"^\s*[（(]?全文完[）)]?\s*$"),
    re.compile(r"^[ \t]*(?:求月票|求推荐票|求订阅|求收藏|求打赏|求追读|请假条|上架感言|完本感言)(?:[！!。.：:，,]+)?[ \t]*$"),
    re.compile(
        r"^[ \t]*(?:本章未完[，,。！!]*(?:请点击下一页|点击下一页|待续|$)|未完待续[！!。.]*$|"
        r"请点击下一页继续阅读|点击下一页继续阅读|手机用户请浏览|请记住本书首发域名|天才一秒记住本站地址|"
        r"一秒记住|最新章节请访问|(?:笔趣阁|69书吧).{0,25}(?:www\.|http|\.com|\.net|\.cc|\.org|最新章节|无弹窗|首发|手机版|阅读)|"
        r"无弹窗(?:小说|全文|阅读)).*$"
    ),
    re.compile(r"^\s*(?:PS|ps|P\.S\.)[:：]\s*(?:求|感谢|今天|明天|这章).*$"),
    re.compile(r"^\s*(?:感谢|多谢).{0,25}(?:打赏|月票|推荐票|盟主|白银盟).*$"),
    re.compile(r"^\s*(?:防盗章|防盗章节|正文将于.{0,20}替换|.{0,20}防盗.{0,20}请刷新).{0,40}$"),
    re.compile(r"^\s*备案号[:：].*$"),
)
ZH_TWO_IN_ONE_MARKERS: tuple[str, ...] = ("二合一", "三合一", "大章", "合并章", "两章合一", "补更")

_SCENE_BREAK_LINE_RE = re.compile(r"^\s*(?:\*{3,}|\*\s+\*\s+\*|-{3,}|={3,}|—{3,}|＊{3,}|─{3,})\s*$")
_RULE_TAG_STRIP_RE = re.compile(r"`?\[(?:rule_id|status|owner|source|ref|since)\s*:[^\]]*\]`?\s*", re.IGNORECASE)
SAFE_GENRE_SLUG_RE = re.compile(r"\A[a-z0-9](?:[a-z0-9_-]{0,48}[a-z0-9])?\Z")


def count_cjk_chars(text: str) -> int:
    return len(CJK_RE.findall(text))


def count_nonws_chars(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


def extract_zh_hygiene_config(profile: dict[str, Any] | None) -> tuple[int, tuple[str, ...], list[re.Pattern[str]]]:
    """Read effective_config zh hygiene guard settings from NOVEL_PROFILE.json with safe defaults."""
    eff = profile.get("effective_config") if isinstance(profile, dict) else None
    if not isinstance(eff, dict):
        return ZH_HYGIENE_MAX_LINE_CHARS, ZH_DIALOGUE_OPENERS, []
    raw_max = eff.get("zh_hygiene_max_line_chars")
    max_chars = raw_max if is_strict_int(raw_max) and 40 <= raw_max <= 400 else ZH_HYGIENE_MAX_LINE_CHARS
    raw_openers = eff.get("dialogue_openers")
    if isinstance(raw_openers, list) and all(isinstance(x, str) and x for x in raw_openers) and raw_openers:
        openers: tuple[str, ...] = tuple(raw_openers)
    else:
        openers = ZH_DIALOGUE_OPENERS
    extra_compiled: list[re.Pattern[str]] = []
    raw_extra = eff.get("noise_line_patterns")
    if isinstance(raw_extra, list):
        for pat in raw_extra:
            if isinstance(pat, str) and pat:
                try:
                    extra_compiled.append(re.compile(pat))
                except re.error as exc:
                    raise NWUError(
                        EXIT_USAGE,
                        "INVALID_ZH_HYGIENE_PATTERN",
                        f"Invalid regex in effective_config.noise_line_patterns: {pat!r}: {exc}",
                    ) from exc
    return max_chars, openers, extra_compiled


def is_zh_hygiene_noise_line(
    line: str,
    *,
    max_chars: int = ZH_HYGIENE_MAX_LINE_CHARS,
    dialogue_openers: tuple[str, ...] = ZH_DIALOGUE_OPENERS,
    extra_patterns: list[re.Pattern[str]] | None = None,
) -> bool:
    """Return True iff line is a standalone zh platform noise line (guarded by <=max_chars and non-dialogue start)."""
    stripped = line.strip()
    if not stripped:
        return False
    if len(stripped) > max_chars:
        return False
    if any(stripped.startswith(op) for op in dialogue_openers):
        return False
    for rx in ZH_NOISE_LINE_PATTERNS:
        if rx.search(stripped):
            return True
    if extra_patterns:
        for rx in extra_patterns:
            if rx.search(stripped):
                return True
    return False


def extract_clean_style_yaml_body(style_yaml_text: str) -> str:
    """Validate STYLE.yaml and extract strictly the dedented translation: |- body (zero workflow metadata)."""
    errs = vs.validate_style_yaml(style_yaml_text)
    if errs:
        raise NWUError(EXIT_GATE_BLOCKED, "INVALID_STYLE_YAML", f"STYLE.yaml invalid: {errs[0]}", {"errors": errs})
    lines = style_yaml_text.split("\n")
    body_lines: list[str] = []
    in_block = False
    indent: int | None = None
    for ln in lines:
        if not in_block:
            if ln.strip() == "translation: |-":
                in_block = True
            continue
        if not ln.strip():
            body_lines.append("")
            continue
        if ln[0] != " ":
            break
        lead = len(ln) - len(ln.lstrip(" "))
        if indent is None:
            indent = lead
        body_lines.append(ln[indent:] if len(ln) >= indent else ln.strip())
    return "\n".join(body_lines).strip()


_CH_RANGE_PAIR_RE = re.compile(r"\bC?(\d+)\s*(?:[-–—~]|to)\s*C?(\d+)\b", re.IGNORECASE)
_CH_RANGE_OPEN_RE = re.compile(r"\bC(\d+)\+", re.IGNORECASE)


def _table_row_matches_chapter_range(row_line: str, chapter_bounds: tuple[int, int] | None) -> bool:
    """Return True if a pronoun matrix markdown table row applies to chapter_bounds=(start, end) or has no numeric range."""
    if chapter_bounds is None or not row_line.startswith("|"):
        return True
    cells = [c.strip().strip("`") for c in row_line.strip("|").split("|")]
    if len(cells) < 3:
        return True
    # Preserve markdown header and separator rows unconditionally
    if all(re.fullmatch(r"[-:\s]+", cell or "-") for cell in cells) or "chapter range" in row_line.casefold() or "speaker" in cells[0].casefold():
        return True
    rng_cell = cells[2]
    b_start, b_end = chapter_bounds
    m_pair = _CH_RANGE_PAIR_RE.search(rng_cell)
    if m_pair:
        lo, hi = int(m_pair.group(1)), int(m_pair.group(2))
        return not (hi < b_start or lo > b_end)
    m_open = _CH_RANGE_OPEN_RE.search(rng_cell)
    if m_open:
        return int(m_open.group(1)) <= b_end
    return True


def current_style(text):
    return "\n".join(_RULE_TAG_STRIP_RE.sub("",line) for line in active_style_lines(text)
                     if not line.startswith("> **Authority File")).strip()


def active_style_lines(text: str):
    """Keep legacy untagged guidance. Exclude inactive bullets with their continuations."""
    muted_indent = None
    visible = re.sub(r"(\x60{3,}.*?\x60{3,}|\x60[^\x60\n]*\x60|~~~.*?~~~)|<!--.*?-->",
                     lambda m: m[1] or "", text, flags=re.DOTALL)
    for line in visible.splitlines():
        indent = len(line) - len(line.lstrip())
        if muted_indent is not None:
            if indent > muted_indent:
                continue
            if indent == muted_indent and line.strip() and not re.match(r"^\s*(?:[-*+]\s|\d+[.)]\s|#|\||\[(?:status|rule_id)\s*:)", line, re.I):
                continue
        status = re.search(r"\[status\s*:\s*([^\]]+)\]", line, re.I)
        if status and status[1].strip().casefold() != "active":
            muted_indent = indent
            continue
        muted_indent = None
        yield line


def extract_pronoun_matrix_from_canon(
    canon_text: str,
    *,
    chapter_bounds: tuple[int, int] | None = None,
) -> str:
    """Extract clean Pair-Wise Pronoun / Addressing rules & Chapter Range matrix rows from CANON_STYLE.md with [rule_id:...] stripped."""
    selected: list[str] = []
    in_pronoun_section = False
    section_level = 0
    for ln in active_style_lines(canon_text):
        s = ln.strip()
        if s.startswith("#"):
            depth = len(s) - len(s.lstrip("#"))
            if in_pronoun_section and depth > section_level:
                continue
            section_level = depth
            low = s.casefold()
            in_pronoun_section = any(
                kw in low for kw in ("pronoun", "xưng hô", "xung ho", "addressing", "pair-wise", "s01", "voice")
            )
            continue
        if in_pronoun_section and s:
            no_tag = _RULE_TAG_STRIP_RE.sub("", s).strip()
            if no_tag and not no_tag.startswith("```"):
                if no_tag.startswith("|") and not _table_row_matches_chapter_range(no_tag, chapter_bounds):
                    continue
                if no_tag not in selected:
                    selected.append(no_tag)
    return "\n".join(selected).strip()


def validate_genre_slug(slug: str, label: str = "genre") -> str:
    if not isinstance(slug, str) or not SAFE_GENRE_SLUG_RE.match(slug):
        raise NWUError(
            EXIT_USAGE,
            "INVALID_GENRE_SLUG",
            f"Unsafe or invalid genre slug for {label}: {slug!r} (expected lowercase [a-z0-9_-], 2-50 chars)",
            {"field": label, "value": slug},
        )
    if ".." in slug or slug.upper() in vs.WINDOWS_RESERVED_NAMES:
        raise NWUError(EXIT_CONFLICT, "UNSAFE_GENRE_SLUG", f"Reserved or unsafe genre slug: {slug!r}")
    return slug


def resolve_genre_preset(workspace: Path, slug: str) -> tuple[Path, str]:
    clean_slug = validate_genre_slug(slug, "genre")
    ws_real = resolve_real(workspace)
    tracked_dir = ws_real / "presets" / "genres"
    if tracked_dir.exists() or tracked_dir.is_symlink():
        tracked_real = assert_no_junction_escape(tracked_dir, ws_real)
        if tracked_real.is_dir():
            cand_t = tracked_real / f"{clean_slug}.md"
            if cand_t.exists() or cand_t.is_symlink():
                cand_t_real = assert_no_junction_escape(cand_t, tracked_real)
                if cand_t_real.is_file():
                    return cand_t_real, "tracked"
    raise NWUError(
        EXIT_IO,
        "GENRE_PRESET_NOT_FOUND",
        f"Genre preset {clean_slug!r} not found in presets/genres/",
        {"slug": clean_slug},
    )


def list_available_genre_presets(workspace: Path) -> list[dict[str, Any]]:
    ws_real = resolve_real(workspace)
    entries: dict[str, dict[str, Any]] = {}
    for origin, rel_base in (("tracked", "presets/genres"),):
        d = ws_real / rel_base
        if not d.exists() and not d.is_symlink():
            continue
        d_real = assert_no_junction_escape(d, ws_real)
        if not d_real.is_dir():
            continue
        for fp in sorted(d_real.glob("*.md")):
            fp_real = assert_no_junction_escape(fp, d_real)
            slug = fp_real.stem
            if not SAFE_GENRE_SLUG_RE.match(slug):
                continue
            raw = read_bytes_strict(fp_real)
            prev = entries.get(slug)
            entries[slug] = {
                "slug": slug,
                "active_origin": origin,
                "active_relpath": fp_real.relative_to(ws_real).as_posix(),
                "sha256": sha256_bytes(raw),
                "bytes": len(raw),
                "overrides_tracked": bool(origin == "user" and prev is not None),
            }
    return [entries[k] for k in sorted(entries.keys())]


def scene_page(rows, args):
    offset, limit = args.offset, args.limit
    if offset < 0 or limit < 1:
        raise NWUError(EXIT_USAGE, "PAGE_RANGE", "Use --offset >= 0 and --limit >= 1")
    page = rows[offset:offset+limit]
    distinct = len({(r["file"],r["chapter_id"],r["line"]) for r in rows})
    more = offset + len(page) < len(rows)
    return dict(occurrences=len(rows), matching_lines=distinct, passages=page,
                has_more=more, next_offset=offset+limit if more else None)


def draft_scope(bd, *, writing=False):
    meta = assert_no_junction_escape(bd/"staging"/"W4.json", bd)
    if not meta.exists() and not writing:
        return None
    info = read_json_file(meta)
    chapters = info.get("chapters") if isinstance(info, dict) else None
    if not isinstance(chapters, list) or not chapters or any(type(n) is not int for n in chapters):
        raise NWUError(EXIT_CONFLICT, "INVALID_W4_SCOPE", str(meta))
    if writing and ("sha" in info or "source_sha" in info):
        base = assert_no_junction_escape(bd/"Reader_CURRENT.txt", bd)
        if not base.exists():
            base = assert_no_junction_escape(bd/"RAW0.txt", bd)
        source = assert_no_junction_escape(bd/"SOURCE_CLEAN.txt", bd)
        if (base.name != info.get("base") or sha256_file(base) != info.get("sha")
                or sha256_file(source) != info.get("source_sha")):
            raise NWUError(EXIT_CONFLICT, "W4_BASE_CHANGED", "Compare draft with current text before reopening W4")
    return set(chapters)


def scene_lookup(workspace, nd, bd, args, terms):
    """Locate the actual occurrences on each side independently. Never infer alignment."""
    profile = load_novel_profile(workspace, nd)
    query = (args.query or "").strip()
    if not query:
        raise NWUError(EXIT_USAGE,"QUERY_REQUIRED","Use --query with --batch")
    matches = []
    scope = draft_scope(bd) if args.draft else None
    if getattr(args,"chapters",None):
        selected=set(parse_chapter_selection(args.chapters))
        scope = selected if scope is None else selected & scope
    def sections():
        if getattr(args,"history",False):
            if bd or args.draft or not scope:
                raise NWUError(EXIT_USAGE,"HISTORY_SCOPE","Use --history --chapters RANGE --query TEXT without --batch or --draft")
            edition = args.edition or profile["primary_edition_id"]
            for num,(path,part) in sorted(historical_chapters(nd,profile,scope,edition).items()):
                yield "history",path.relative_to(nd).as_posix(),{num:part}
            return
        for side, name in (("source","SOURCE_CLEAN.txt"),("reader","staging/W4.txt" if args.draft else "Reader_CURRENT.txt")):
            file = assert_no_junction_escape(bd/name,nd)
            if not file.is_file():
                if args.draft and side=="reader":
                    raise NWUError(EXIT_CONFLICT,"NO_W4_DRAFT",str(file))
                continue
            if side=="reader" and not args.draft:
                parts=reader_chapters(nd,profile,None,edition_id=args.edition,batch_id=bd.name)
                yield side,name,{p.chapter_num:p for p in parts}
            else:
                yield side,name,indexed_chapters(read_bytes_strict(file),profile,side)
    for side,name,parts in sections():
        probes = {query}
        for term in terms:
            names = [s.strip() for value in [term["source"], *(term.get("source_variants") or [])]
                     for s in value.split("|") if s.strip()]
            if term.get("decision_status") == "deprecated" or query.casefold() not in {
                    s.casefold() for s in [*names, term["target"], *(r["target"] for r in term.get("uses",[])), term.get("canonical_id") or ""]}:
                continue
            if side == "source":
                probes.update(names)
            else:
                probes.add(term["target"])
                probes.update(r["target"] for r in term.get("uses",[]))
        pattern = re.compile("|".join(re.escape(s) for s in sorted(filter(None,probes),key=lambda s:(-len(s),s))),re.I)
        for n,part in parts.items():
            if scope is not None and n not in scope:
                continue
            lines = [b.decode("utf-8-sig") for b in part.raw_bytes.splitlines()]
            for i,line in enumerate(lines):
                for m in pattern.finditer(line):
                    matches.append(dict(file=name, chapter_id=n,line=part.start_line+i,
                        span=list(m.span()), text=m.group(), context=lines[max(0,i-1):i+2]))
    return scene_page(matches,args)


def display_passages(page):
    print(f"{page['occurrences']} occurrences / {page['matching_lines']} lines")
    for row in page["passages"]:
        context = row["context"]
        if isinstance(context,list):
            context = "\n".join(context)
        print(f"{row['file']} C{row['chapter_id']} L{row['line']} · {row['text']}\n{context}")
        if row.get("protected"):
            print("KEEP")
        if row.get("parallel"):
            print(("≈ " if not row.get("aligned") else "↔ ") + row["parallel"])
    if page["has_more"]:
        print(f"--offset {page['next_offset']}")


def emit_output(payload: dict[str, Any], as_json: bool) -> None:
    if as_json:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    else:
        if "post_check" in payload:
            fields = ("status", "workspace_version", "tag", "updated_count", "added_count", "removed_count",
                      "saved_skill_changed", "hydration_refreshed", "core_hydration_zip_refresh",
                      "backup_relpath", "post_check", "message")
            print(json.dumps({k: payload[k] for k in fields if k in payload}, ensure_ascii=False, indent=2))
            return
        if "chunks" in payload and "stage" in payload:
            chunks = payload["chunks"]
            unfinished = [x for x in chunks if x.get("status")!="validated"]
            stage = payload["stage"]
            todo = ("Recover pending write" if payload.get("pending") else
                    "Resume unfinished chunks" if unfinished and stage=="W3" else
                    "Resume review" if "staging/W4.txt" in payload.get("existing",[]) else
                    "Read current Reader" if "Reader_CURRENT.txt" in payload.get("existing",[]) else
                    "Continue "+str(stage))
            payload = dict(payload, batch=payload["batch_id"], next_step=todo,
                           chunks=unfinished, validated=len(chunks)-len(unfinished))
            if payload.get("unrecorded_on_disk") and not payload.get("pending"):
                payload["next_step"] = "Inspect unrecorded output before reassigning"
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return
        if "changed_count" in payload:
            payload = {k:v for k,v in payload.items() if k!="terms"}
        if "scenes" in payload:
            display_passages(payload["scenes"])
            if payload.get("outside_scope_total"):
                print("Ngoài phạm vi", payload["outside_scope_total"], "chương", payload["outside_scope_chapters"])
                for example in payload.get("outside_scope_examples", [])[:3]:
                    print(f"C{example['chapter_id']} · {example.get('example') or example.get('context', '')}")
                if len(payload.get("outside_scope_examples", [])) > 3:
                    print("--json → outside_scope_examples")
            if payload.get("out") or payload.get("out_path"):
                print(payload.get("out") or payload.get("out_path"))
            if "patterns_evaluated" in payload or "family_id" in payload:
                return
        if "scenes" in payload or ("results" in payload and "total_matches" in payload):
            entries = payload.get("terms",payload.get("results",[]))
            print("Matches:",payload.get("total_matches",len(entries)))
            for entry in entries:
                term = entry.get("term",entry)
                from workflow.helpers.terms import display_note
                print(f"{term['source']} → {term['target']} · {display_note(term)}")
            if payload.get("next_cursor"):
                print("--cursor "+payload["next_cursor"])
            return
        status = payload.get("status", "OK")
        msg = payload.get("message") or payload.get("gate") or ""
        sys.stdout.write(f"[{status}] {msg}\n")
        if len(payload) > 2:
            sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def _assert_staging_module_containment() -> None:
    """When NWU_ASSERT_MODULE_ROOT is set (by upgrade staging tests), verify all workflow.* modules live inside staging."""
    expected_root = os.environ.get("NWU_ASSERT_MODULE_ROOT")
    if not expected_root:
        return
    root_nc = os.path.normcase(os.path.realpath(expected_root))
    bad: list[tuple[str, str]] = []
    for name, mod in list(sys.modules.items()):
        if name == "workflow" or name.startswith("workflow."):
            mf = getattr(mod, "__file__", None)
            if mf:
                rmf = os.path.realpath(mf)
                try:
                    ok = os.path.commonpath([os.path.normcase(rmf), root_nc]) == root_nc
                except ValueError:
                    ok = False
                if not ok:
                    bad.append((name, rmf))
    if bad:
        sys.stderr.write(f"[STAGING_IMPORT_ESCAPE] {bad!r}\n")
        sys.exit(11)


def run_cli_main(handler: Any, argv: list[str] | None = None, *, json_output=None) -> int:
    configure_utf8_stdio()
    _assert_staging_module_containment()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    as_json_hint = "--json" in raw_argv
    try:
        result, as_json = handler(raw_argv)
        if as_json and json_output:
            sys.stdout.write(json_output(result))
        else:
            emit_output(result, as_json)
        return EXIT_OK
    except NWUError as exc:
        err_payload = {
            "status": "ERROR",
            "exit_code": exc.exit_code,
            "code": exc.code,
            "message": exc.message,
            "details": exc.details,
        }
        if as_json_hint:
            sys.stdout.write(json_output(err_payload) if json_output else json.dumps(err_payload, ensure_ascii=False, indent=2) + "\n")
        sys.stderr.write(f"[{exc.code}] {exc.message}\n")
        return exc.exit_code
    except Exception as exc:
        err_payload = {
            "status": "ERROR",
            "exit_code": EXIT_IO,
            "code": "UNEXPECTED_ERROR",
            "message": str(exc),
            "details": {},
        }
        if as_json_hint:
            sys.stdout.write(json_output(err_payload) if json_output else json.dumps(err_payload, ensure_ascii=False, indent=2) + "\n")
        sys.stderr.write(f"[UNEXPECTED_ERROR] {exc}\n")
        return EXIT_IO


_SITE_PACKAGES_PARTS = frozenset({"site-packages", "dist-packages"})


def resolve_workspace_root(raw_workspace: str | Path) -> Path:
    """Resolve NWU workspace root and fail closed if pointing into Python site-packages."""
    ws = resolve_real(raw_workspace)
    if any(part.lower() in _SITE_PACKAGES_PARTS for part in ws.parts):
        raise NWUError(
            EXIT_USAGE,
            "SITE_PACKAGES_WORKSPACE_FORBIDDEN",
            f"Workspace {ws} resolves inside Python site-packages/dist-packages. "
            "Pass --workspace <path> or set NWU_ROOT=<path> pointing to a full NWU workspace.",
        )
    return ws


_PLATFORM_FILTER_DISCLAIMER = (
    "Stylistic ALL-CAPS (uppercase_explicit) is a formatting convention and is NOT guaranteed "
    "to bypass publishing platform censorship filters. Choose from uppercase_explicit, "
    "euphemism_or_pun, masked_asterisk, or equivalent_intensity per target platform."
)

_DEFAULT_VI_PROFANITY_POLICY: dict[str, Any] = {
    "enabled": True,
    "matcher_mode": "word_boundary",
    "strategy": "equivalent_intensity",
    "uppercase_explicit": False,
    "explicit_terms": ["cặc", "lồn", "địt", "đụ", "buồi", "dái", "phịch"],
    "safe_compounds": [
        "ném phịch", "đậu phịch", "ngồi phịch", "bệt phịch", "rơi phịch", "ngã phịch", "đánh phịch",
        "béo phịch", "phịch xuống", "phịch một tiếng", "dái tai",
    ],
    "polysemy_terms": ["phịch", "dái", "đít"],
    "style_options": ["uppercase_explicit", "euphemism_or_pun", "masked_asterisk", "equivalent_intensity"],
    "platform_filter_disclaimer": _PLATFORM_FILTER_DISCLAIMER,
}


def resolve_profanity_policy(profile: dict[str, Any] | None) -> dict[str, Any]:
    """Merge NWU Vietnamese default profanity policy with optional NOVEL_PROFILE.json#profanity_policy (defensively validated)."""
    pol = copy.deepcopy(_DEFAULT_VI_PROFANITY_POLICY)
    warnings: list[str] = []
    override = profile.get("profanity_policy") if isinstance(profile, dict) else None
    if override is not None and not isinstance(override, dict):
        warnings.append("profanity_policy_override_not_object")
        override = None
    if isinstance(override, dict):
        if "enabled" in override and override["enabled"] is not None:
            if isinstance(override["enabled"], bool):
                pol["enabled"] = override["enabled"]
            else:
                warnings.append("invalid_enabled_type")
        if "uppercase_explicit" in override and override["uppercase_explicit"] is not None:
            if isinstance(override["uppercase_explicit"], bool):
                pol["uppercase_explicit"] = override["uppercase_explicit"]
            else:
                warnings.append("invalid_uppercase_explicit_type")
        if "matcher_mode" in override and override["matcher_mode"] is not None:
            mm = str(override["matcher_mode"]).strip()
            if mm in {"word_boundary", "substring_with_exclusions"}:
                pol["matcher_mode"] = mm
            else:
                warnings.append(f"invalid_matcher_mode:{mm}")
        for k in ("strategy", "platform_filter_disclaimer"):
            if k in override and override[k] is not None:
                if isinstance(override[k], str):
                    pol[k] = override[k]
                else:
                    warnings.append(f"invalid_{k}_type")
        for list_key in ("explicit_terms", "extra_explicit_terms", "safe_compounds", "extra_safe_compounds", "polysemy_terms", "allowlist_terms"):
            if list_key in override and override[list_key] is not None and not isinstance(override[list_key], list):
                warnings.append(f"invalid_{list_key}_type")
        if isinstance(override.get("explicit_terms"), list):
            pol["explicit_terms"] = [str(x).strip() for x in override["explicit_terms"] if isinstance(x, str) and x.strip()]
        if isinstance(override.get("extra_explicit_terms"), list):
            pol["explicit_terms"] = list(dict.fromkeys(pol["explicit_terms"] + [str(x).strip() for x in override["extra_explicit_terms"] if isinstance(x, str) and x.strip()]))
        if isinstance(override.get("safe_compounds"), list):
            pol["safe_compounds"] = [str(x).strip() for x in override["safe_compounds"] if isinstance(x, str) and x.strip()]
        if isinstance(override.get("extra_safe_compounds"), list):
            pol["safe_compounds"] = list(dict.fromkeys(pol["safe_compounds"] + [str(x).strip() for x in override["extra_safe_compounds"] if isinstance(x, str) and x.strip()]))
        if isinstance(override.get("polysemy_terms"), list):
            pol["polysemy_terms"] = [str(x).strip() for x in override["polysemy_terms"] if isinstance(x, str) and x.strip()]
        if isinstance(override.get("allowlist_terms"), list):
            allow_set = {str(x).strip().casefold() for x in override["allowlist_terms"] if isinstance(x, str) and x.strip()}
            if allow_set:
                pol["explicit_terms"] = [t for t in pol["explicit_terms"] if t.casefold() not in allow_set]
    pol["policy_warnings"] = warnings
    return pol


def _is_unicode_word_char(ch: str) -> bool:
    import unicodedata as _ud  # noqa: PLC0415

    return ch.isalnum() or _ud.category(ch) in {"Mn", "Mc"}


def scan_explicit_profanity(text: str, policy: dict[str, Any]) -> list[dict[str, Any]]:
    """Script-aware multilingual profanity scanner (pure stdlib, Unicode NFC, safe-compound masking, polysemy tagging)."""
    import unicodedata as _ud  # noqa: PLC0415

    if not isinstance(policy, dict) or not policy.get("enabled", True):
        return []
    raw_terms = policy.get("explicit_terms")
    if not isinstance(raw_terms, list):
        return []
    terms = sorted(
        {_ud.normalize("NFC", t.strip()) for t in raw_terms if isinstance(t, str) and t.strip()},
        key=len,
        reverse=True,
    )
    if not terms:
        return []
    matcher_mode = str(policy.get("matcher_mode") or "word_boundary").strip()
    uppercase_explicit = bool(policy.get("uppercase_explicit", False))
    raw_sc = policy.get("safe_compounds")
    safe_compounds = sorted(
        {_ud.normalize("NFC", s.strip()) for s in (raw_sc if isinstance(raw_sc, list) else []) if isinstance(s, str) and s.strip()},
        key=len,
        reverse=True,
    )
    raw_poly = policy.get("polysemy_terms")
    polysemy_cf = {
        _ud.normalize("NFC", p.strip()).casefold()
        for p in (raw_poly if isinstance(raw_poly, list) else [])
        if isinstance(p, str) and p.strip()
    }
    norm_text = _ud.normalize("NFC", text)
    # Mask safe compounds in-place with NUL bytes to preserve exact offsets
    masked_chars = list(norm_text)
    if safe_compounds:
        sc_flags = re.IGNORECASE if matcher_mode == "word_boundary" else 0
        for sc in safe_compounds:
            for m in re.finditer(re.escape(sc), norm_text, flags=sc_flags):
                s_i, e_i = m.start(), m.end()
                if matcher_mode == "word_boundary":
                    if s_i > 0 and _is_unicode_word_char(norm_text[s_i - 1]):
                        continue
                    if e_i < len(norm_text) and _is_unicode_word_char(norm_text[e_i]):
                        continue
                for k in range(s_i, e_i):
                    masked_chars[k] = "\x00"
    masked_text = "".join(masked_chars)

    occupied = [False] * len(norm_text)
    hits: list[dict[str, Any]] = []
    t_flags = re.IGNORECASE if matcher_mode == "word_boundary" else 0
    for term in terms:
        for m in re.finditer(re.escape(term), masked_text, flags=t_flags):
            s_i, e_i = m.start(), m.end()
            if any(occupied[s_i:e_i]):
                continue
            if matcher_mode == "word_boundary":
                if s_i > 0 and _is_unicode_word_char(norm_text[s_i - 1]):
                    continue
                if e_i < len(norm_text) and _is_unicode_word_char(norm_text[e_i]):
                    continue
            matched = norm_text[s_i:e_i]
            # Skip already ALL-CAPS tokens ONLY when uppercase_explicit policy is enabled
            if uppercase_explicit and matched == matched.upper() and matched != matched.lower():
                continue
            for k in range(s_i, e_i):
                occupied[k] = True
            is_poly = term.casefold() in polysemy_cf
            hit_rec: dict[str, Any] = {
                "term": term,
                "matched_text": matched,
                "start": s_i,
                "end": e_i,
                "matcher_mode": matcher_mode,
            }
            if is_poly:
                hit_rec["is_polysemy"] = True
                hit_rec["advisory_note"] = "polysemous_term_verify_context"
            hits.append(hit_rec)
    hits.sort(key=lambda h: h["start"])
    return hits


def add_global_flags(parser: argparse.ArgumentParser, suppress_defaults: bool = False) -> None:
    env_root = os.environ.get("NWU_ROOT")
    fallback_ws = env_root if env_root and env_root.strip() else str(_DEFAULT_WORKSPACE)
    default_ws = argparse.SUPPRESS if suppress_defaults else fallback_ws
    default_json = argparse.SUPPRESS if suppress_defaults else False
    parser.add_argument("--workspace", default=default_ws, help="NWU workspace root (default: NWU_ROOT or repo root)")
    parser.add_argument("--json", action="store_true", default=default_json, help="Emit JSON output to stdout")


def already_posted(row):
    return (str(row.get("posted", "")).strip().lower() == "true" or
            row.get("status") == "ADOPTED_EXTERNAL_POSTED" and
            bool(re.fullmatch(r"adopted_external:\s*\S.*", row.get("notes","").strip())))


def updated_map(nd, changes):
    """Keep legacy columns and posting evidence. Touch only supplied rows."""
    import csv, io
    path = assert_no_junction_escape(nd/"CHAPTER_MAP.csv",nd)
    text = read_utf8_strict(path)
    header = next(csv.reader(io.StringIO(text)))
    rows = {(r["edition_id"],int(r["canonical_chapter"])):r for r in read_chapter_map(nd)}
    for row in changes:
        key = (row["edition_id"],int(row["canonical_chapter"]))
        old = rows.get(key,{})
        if old.get("status")=="ADOPTED_EXTERNAL_POSTED":
            row["status"] = old["status"]
        if not old and "posted" in header:
            row.setdefault("posted", "false")
        rows[key] = {**old, **row}
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream,header,lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows.values())
    result = stream.getvalue()
    errors = vs.validate_chapter_map_csv(result)
    if errors:
        raise NWUError(EXIT_CONFLICT,"INVALID_MAP",errors[0])
    return path,result.encode()

OS_IGNORED_FILES = {"desktop.ini"}


def os_metadata(entry):
    if entry.name.casefold() not in OS_IGNORED_FILES:
        return False
    import stat
    st = entry.lstat()
    return stat.S_ISREG(st.st_mode) and not getattr(st,"st_file_attributes",0) & 1024 and st.st_nlink==1


def work_members(folder):
    return (entry for entry in folder.iterdir() if not os_metadata(entry))


def _rmdir_owned(root, folder):
    folder = assert_no_junction_escape(folder, root)
    original = folder.lstat()
    entries = list(folder.iterdir())
    if not all(os_metadata(p) for p in entries):
        raise OSError(errno.ENOTEMPTY, "Unowned directory entry", str(folder))
    for p in entries:
        assert_no_junction_escape(p, root)
        if not os_metadata(p):
            raise OSError(errno.EBUSY, "Metadata changed", str(p))
        if os.name == "nt" and p.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY:
            p.chmod(stat.S_IWRITE)
        p.unlink()
    assert_no_junction_escape(folder, root)
    current = folder.lstat()
    if not os.path.samestat(original, current) or any(folder.iterdir()):
        raise OSError(errno.ENOTEMPTY, "Directory changed during cleanup", str(folder))
    if os.name == "nt" and current.st_file_attributes & stat.FILE_ATTRIBUTE_READONLY:
        folder.chmod(stat.S_IWRITE)
    folder.rmdir()


def unique_link(path):
    """Wait only for a transient extra link to the same regular file."""
    first = path.lstat()
    if not stat.S_ISREG(first.st_mode) or getattr(first, "st_file_attributes", 0) & 1024:
        return False
    if first.st_nlink == 1:
        return True
    if first.st_nlink < 2 or not first.st_ino:
        return False
    # Drive can hold an upload link for 2–8 s. Never trust a link by its name.
    deadline = time.monotonic() + 15
    delays = (0, .025, .050, .100, .150) + (.5,) * 30 if os.name == "nt" else (0,)
    for delay in delays:
        if delay:
            left = deadline - time.monotonic()
            if left <= 0:
                return False
            time.sleep(min(delay, left))
        now = path.lstat()
        if (time.monotonic() > deadline or not os.path.samestat(first, now)
                or not stat.S_ISREG(now.st_mode) or getattr(now, "st_file_attributes", 0) & 1024):
            return False
        if now.st_nlink <= 1:
            return now.st_nlink == 1
    return False


def read_parts(folder, data, *, direct=False, verify=False):
    """Small Direct packs already are the reading copy. Bind every other part to its assignment."""
    lines = data.decode("utf-8").splitlines(True)
    if direct and len(data) <= 36000 and len(lines) <= 750:
        if any(folder.glob("read_part_*.md")):
            raise NWUError(EXIT_CONFLICT, "READ_PART_MISMATCH", "Unexpected reading part")
        return []
    digest = sha256_bytes(data)
    parts, buf = [], bytearray()
    count = 0
    # Reserve the first physical line for provenance. Prefer whole lines.
    for line in lines:
        raw = line.encode()
        if buf and (count >= 749 or len(buf)+len(raw) > 35500):
            parts.append(bytes(buf))
            buf.clear()
            count = 0
        while len(raw) > 35500:
            cut = 35500
            while raw[cut] & 192 == 128:
                cut -= 1
            # Keep a base with its combining marks when a long paragraph spans files.
            previous = cut
            while cut and unicodedata.category(raw[cut:cut+4].decode("utf8","ignore")[0]).startswith("M"):
                cut -= 1
                while raw[cut] & 192 == 128:
                    cut -= 1
            cut = cut or previous
            if raw[cut-1:cut+1] == b"\r\n":
                cut -= 1
            parts.append(raw[:cut])
            raw = raw[cut:]
        buf.extend(raw)
        count += 1
    if buf:
        parts.append(bytes(buf))
    if not parts or b"".join(parts) != data:
        raise NWUError(EXIT_CONFLICT, "READ_PART_MISMATCH", "Incomplete reading copy")
    files = []
    for i, body in enumerate(parts, 1):
        path = folder / f"read_part_{i:02d}.md"
        header = f"# {folder.name} {i}/{len(parts)} pack_sha={digest}\n".encode()
        expected = header + body
        if len(expected) > 36000:
            raise NWUError(EXIT_CONFLICT, "READ_PART_MISMATCH", path.name)
        if not verify:
            atomic_write_bytes(path, expected, create_only=True)
        assert_no_junction_escape(path, folder)
        if not path.is_file() or not unique_link(path) or path.read_bytes() != expected:
            raise NWUError(EXIT_CONFLICT, "READ_PART_MISMATCH", path.name)
        files.append(str(path))
    if set(folder.glob("read_part_*.md")) != set(map(Path,files)):
        raise NWUError(EXIT_CONFLICT, "READ_PART_MISMATCH", "Unexpected reading part")
    return files


# Only complete editorial labels. Literal game tags such as [OCR enabled] remain prose.
_EDITORIAL = re.compile(
    r"(?:unclear(?:\s*[:：].*)?|(?:missing|corrupt(?:ed)?|unreadable|damaged)\s+source"
    r"|source\s+(?:missing|corrupt(?:ed)?|unreadable|damaged)"
    r"|(?:đoạn này\s+)?(?:nguồn\s+(?:ocr\s+)?(?:hỏng(?: nặng)?|thiếu|lỗi|khuyết|không đọc được)"
    r"|(?:thiếu|lỗi|khuyết|hỏng)\s+nguồn|ocr\s+(?:hỏng(?: nặng)?|lỗi|error|failed|unreadable))"
    r"|原文(?:缺失|损坏|損壞|判読不能|欠落)|원문\s*(?:판독 불가|누락))(?:\s*[:：].*)?", re.I)
_BRACKETED = re.compile(r"\[([^\[\]\r\n]+)\]|［([^［］\r\n]+)］|【([^【】\r\n]+)】")


def find_editorial_placeholders(text):
    """Line numbers in visible material, before removing bracket markup."""
    if not any(opener in text for opener in "[［【"):
        return []
    return [i for i,line in enumerate(text.splitlines(),1)
            if any(_EDITORIAL.fullmatch(m[m.lastindex].strip()) for m in _BRACKETED.finditer(line))]


def check_editorial(text, *, manual=False, chapter=None):
    lines = find_editorial_placeholders(text)
    if not lines:
        return []
    issue = dict(check="EDITORIAL_PLACEHOLDER", count=len(lines), line_samples=lines[:10])
    if chapter is not None:
        issue["chapter"] = chapter
    if manual:
        return [dict(issue, action="Remove editorial labels in W4 before acceptance")]
    raise NWUError(EXIT_CONFLICT, issue["check"], f"EDITORIAL_PLACEHOLDER: {issue}", issue)


def paragraph_spacing(profile, pairs):
    """Compare only aligned, nonempty lines inside each chapter. Never edit text."""
    from workflow.helpers.inline_notes import without_note_markup
    findings = []
    missing = uncertain = 0
    examples, review = [], []
    for chapter, source, target in pairs:
        forms = {}
        original = [x for x in source.splitlines() if x.strip()]
        body = [x for x in without_note_markup(target,body=True).splitlines() if x.strip()]
        for j, text in enumerate(body):
            paired = original[j] if len(original)==len(body) else ""
            for label, pattern in (
                ("repeated dots",r"\.{4,}|…{3,}"),
                ("dangling punctuation",r"^\s*[,，;；:：。.!?]\s*$"),
                ("embedded marker",r"(?<=\w)[@#©¤§�](?=\w)"),
                ("joined dialogue",r'[”」』][“「『]'),
                ("reversed brackets",r'^\s*[)\]】]'),
            ):
                if re.search(pattern,text) and not re.search(pattern,paired):
                    forms.setdefault(label,[]).append(j+1)
        if forms:
            findings.append(dict(chapter=chapter,paragraphs=forms))
        if profile.get("blank_line_policy") != "single_blank_between_paragraphs":
            continue
        left, right = ([i for i, line in enumerate(text.splitlines(), 1) if line.strip()]
                       for text in (source, target))
        if len(left) != len(right):
            uncertain += 1
            if len(review) < 5:
                review.append(chapter)
            continue
        for i in range(1, len(right)):
            if left[i] > left[i-1] + 1 and right[i] == right[i-1] + 1:
                missing += 1
                if len(examples) < 5:
                    examples.append({"chapter": chapter, "before_line_in_slice": right[i]})
    alerts = {"form_review":findings} if findings else {}
    if not (missing or uncertain):
        return alerts
    return {**alerts, "spacing_review": {"missing": missing, "examples": examples,
                               "unaligned": uncertain, "review_chapters": review}}


def _reading_radar(row):
    if not isinstance(row,dict) or row.get("kind") != "watchlist_hit":
        return row
    d = row.get("detail",{})
    ch = row.get("chapter_id")
    if not isinstance(d,dict) or not d.get("source_line") or "target_present_in_reader" not in d:
        return row
    hits = [dict(d,anchor=row.get("anchor")), *d.get("additional_anchors",[])]
    if any(not hit.get("source_line") or not hit.get("anchor") for hit in hits):
        return row
    def locus(hit):
        point = hit["anchor"]
        if hit.get("target_unlocated") or d.get("file") == "SOURCE_CLEAN.txt":
            point = f"chưa định vị đích, mở C{ch}"
        return f"S{hit['source_line']}×{hit.get('occurrences',hit.get('line_occurrences',1))} · {point}"
    return (f"{row.get('candidate_id','')} C{ch} watchlist {d.get('branch','')} {d.get('canonical_id') or ''} "
            f"{d.get('term_cn','')} → {d.get('expected_target','')} · {d.get('file','')} "
            f"target_present={d['target_present_in_reader']} · {row.get('coord_mode','')} · "
            + " / ".join(locus(hit) for hit in hits)
            + " · " + str(d.get("ordinary_senses_note") or ""))


def scene_text(pack, *, numbered=False):
    """Resolve shared indices before presentation. Native scenes only carry target text."""
    def render(value):
        return value if isinstance(value,str) else json.dumps(value,ensure_ascii=False,separators=(",",":"))
    rows = []
    for key,val in pack.items():
        if key in ("chapters","items","shared_terms"):
            continue
        # Keep the ordered JSON array, but let reading parts break between findings.
        if key == "radar" and isinstance(val,list) and val:
            rows.append("radar: [\n" + ",\n".join(json.dumps(_reading_radar(x),ensure_ascii=False,separators=(",",":")) for x in val) + "\n]")
        else:
            rows.append(f"{key}: {render(val)}")
    refs = {}
    for n,scene in pack["chapters"].items():
        for idx in scene.get("terms",[]):
            if type(idx) is int:
                if not 0 <= idx < len(pack["shared_terms"]):
                    raise NWUError(EXIT_CONFLICT,"READ_PART_MISMATCH","Invalid shared term index")
                refs.setdefault(idx,[]).append(str(n))
    rows.extend("C"+",".join(chapters)+" · "+render(pack["shared_terms"][idx]) for idx,chapters in refs.items())
    for n,scene in pack["chapters"].items():
        rows.append(f"\n## C{n}")
        for key,val in scene.items():
            if key == "terms":
                rows.extend(render(v) for v in val if type(v) is not int)
            elif key in ("source","target","context_only"):
                if numbered and key in ("source","target"):
                    val = "".join(f"[L{j}] {line}" for j,line in enumerate(val.splitlines(True),scene[key+"_line"]))
                rows.append(f"### {key} {scene.get(key+'_line','')}\n{val}")
            elif val or val == 0:
                rows.append(f"{key}: {render(val)}")
    return "\n".join(rows)+"\n"


def merged_hint(bd, digest):
    # A stale merge from another attempt is not evidence of a disposable copy.
    path = bd / "staging" / f"merged_{digest[:16]}.txt"
    try:
        assert_no_junction_escape(path, bd)
        if path.is_file() and path.lstat().st_nlink == 1 and sha256_file(path) == digest:
            return {"temp_merged_files": [path.name]}
    except (OSError, NWUError):
        pass
    return {}


def _release_owned(root, stage, owned):
    """Retry only a still-identical, journal-bound payload after publication."""
    for src, digest in owned:
        if not digest:
            continue
        try:
            assert_no_junction_escape(src, root)
            first = src.lstat()
            for attempt in range(3):
                try:
                    if _intent_sha(root, src) != digest:
                        break
                    assert_no_junction_escape(src, root)
                    now = src.lstat()
                    if (os.path.samestat(first, now) and now.st_nlink == 1 and stat.S_ISREG(now.st_mode)
                            and not getattr(now,"st_file_attributes",0) & 1024):
                        src.unlink()
                    break
                except PermissionError:
                    if attempt == 2:
                        break
                    time.sleep(.05)
        except (OSError, NWUError):
            continue
    with contextlib.suppress(OSError, NWUError):
        original = stage.lstat()
        for attempt in range(3):
            try:
                if os.path.samestat(original, stage.lstat()):
                    _rmdir_owned(root, stage)
                break
            except PermissionError:
                if attempt == 2:
                    break
                time.sleep(.05)
    if os.path.lexists(stage):
        print(f"WAL_STAGE_RETAINED: {stage.name}. Verify before cleanup.", file=sys.stderr)


def _link_detail(path, started):
    try:
        info = path.lstat()
        attrs = f"nlink={info.st_nlink}, reparse={bool(getattr(info,'st_file_attributes',0) & 1024)}"
    except OSError:
        attrs = "unavailable"
    return f"{path.name} ({attrs}, elapsed={time.monotonic()-started:.3f}s)"

def pinned_delivery(state):
    """Earlier Direct builds could assign a label without issuing any files."""
    return bool(state.get("delivery_files") or (state.get("delivery_id") and not state.get("w2_verified")))


def trim_scene_edges(body: str, *, head=True, tail=True) -> tuple[str,int]:
    """Return trimmed text and the shift in nonempty-line image anchors."""
    lines = body.splitlines(keepends=True)
    used = [i for i,line in enumerate(lines) if line.strip()]
    if len(used)<2 or re.search(r"(?im)^\s*(?:```|~~~|>|!\[|\[.*?\]:)|<img\b", body) or body.count("“")!=body.count("”") or body.count('"')%2:
        return body,0
    def orphan(i,j):
        adjacent = lines[used[j]]
        return (re.fullmatch(r"(?:[*＊]\s*){3}|-{3,}|─{3,}|={3,}",lines[used[i]].strip())
                and "[[note:" not in adjacent.lower() and any(ch.isalnum() for ch in adjacent))
    first = bool(head and orphan(0,1))
    last = bool(tail and orphan(-1,-2))
    return "".join(lines[used[0]+1 if first else 0:used[-1] if last else None]),int(first)


def trim_orphan_scene(body: str) -> str:
    return trim_scene_edges(body)[0]


def format_hako_body(text: str) -> str:
    """Format prose only. Preserve protected spans and original line endings."""
    pattern = re.compile(
        # A bare tilde line separates scenes. Only a labeled tilde fence opens code.
        r"(?ims)^[ \t]*(~{3,}(?=[ \t]*[^\s~])|\x60{3,})[^\r\n]*\r?\n.*?^[ \t]*\1[ \t]*(?=\r?$)"
        r"|\[\[note:.*?\]\]|\[note\d+\]|<!--.*?-->|<(?:/|!|\?)?[a-z][^<>\r\n]*>"
        r"|https?://[^\s‘’“”]+|\x60[^\n\x60]*\x60"
        r"|(?P<stars>^[ \t]*\*{3,}[ \t]*(?=\r?$))|“‘|’”")
    def render(match):
        if match["stars"]:
            return "* * *"
        return {"“‘":"“ ‘","’”":"’ ”"}.get(match[0],match[0])
    return pattern.sub(render,text)

def normalize_term_fields(item):
    """Resolve legacy names before comparing proposals or applying an edit."""
    term = item["term"] if isinstance(item.get("term"), dict) else item
    for key, aliases in (("source", ("term_source", "term_cn")), ("target", ("proposed_target",)),
                         ("source_variants", ("variants",))):
        for obj in ([item,term] if item is not term else [term]):
            for alias in (key,*aliases):
                if obj is not term and alias=="target" and obj.get(alias)=="MASTER_GLOSSARY.json":
                    continue
                if alias not in obj:
                    continue
                value = obj.pop(alias)
                if key in term and term[key] != value:
                    raise NWUError(EXIT_USAGE,"CONFLICTING_TERM_FIELDS",f"Conflicting {key} and {alias}")
                term[key] = value
    return term


def normalize_proposal(row, filename):
    if row.get("op") == "master_adjustment":
        row["op"] = "adjust_master"
    term = normalize_term_fields(row)
    pack = str(row.get("pack") or row.get("proposal_pack") or filename).strip()
    qa = str(row.get("qa_id") or term.get("qa_id") or "").strip()
    if not qa:
        identity = {k:v for k,v in {**row,**term}.items()
                    if k not in {"term","proposal_pack","pack","qa_id","chapters","source_variants"}}
        qa = "q-" + sha256_bytes(json.dumps(identity,sort_keys=True,ensure_ascii=False).encode())[:16]
    row.update(pack=pack, qa_id=qa)
    return term
