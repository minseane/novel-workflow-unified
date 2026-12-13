"""Shared deterministic foundation for NWU 5-Helper Python CLIs.

100% Python 3 standard library, Windows UTF-8 explicit I/O, novel-agnostic.
Provides:
- Standard exit codes (0, 2, 3, 4, 5, 6) and JSON/CLI framing
- Global path containment, symlink/junction realpath resolution, identifier safety
- Windows msvcrt non-blocking file locks with bounded retries & guaranteed release
- Windows OS PID + process start-time liveness & Tier-3 active-helper leases
- Multi-target write-ahead intent & pre-operation crash recovery (novel + batch)
- Atomic same-volume writes with flush + fsync + os.replace + SHA-256 readback
- Shared canonical chapter-slice byte boundary parser (CN source & VI reader)
- Shared range parsing, Bridge Guard, A51 check, and Tier-2 authority helpers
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
import math
import os
import re
import shutil
import stat
import sys
import tempfile
import time
import uuid
import zipfile
from collections import deque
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

TIER2_FILES = (
    "MASTER_GLOSSARY.json",
    "NEGATIVE_KEEP.jsonl",
    "ISSUES_AND_LESSONS.csv",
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

CANONICAL_NOVEL_FILES = {name.lower() for name in TIER2_FILES} | {"active_batches.json"}

TIER3_SWAP_JOURNAL_NAME = ".tier3_swap_journal.json"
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


def detect_decimal_subchapter_headings(text: str) -> list[dict[str, Any]]:
    """Detect decimal sub-chapter headings (e.g. 'Chương 98.5', '第98.5章') without truncating to integer chapter."""
    hits: list[dict[str, Any]] = []
    for idx, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s:
            continue
        m = DECIMAL_SUBCHAPTER_HEADING_RE.match(s)
        if m:
            maj = m.group(1) or m.group(3)
            sub = m.group(2) or m.group(4)
            hits.append({"line": idx, "heading": s, "major_num": int(maj), "sub_part": sub})
    return hits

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


def today_iso() -> str:
    return dt.date.today().isoformat()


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


def atomic_write_bytes(path: Path, data: bytes, verify_readback: bool = True) -> str:
    """Write bytes atomically on the same volume with flush + fsync + atomic_replace + SHA readback."""
    expected_sha = sha256_bytes(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.tmp.{os.getpid()}.{uuid.uuid4().hex[:10]}"
    try:
        with open(tmp_path, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        atomic_replace(tmp_path, path)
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


def tier3_swap_journal_path(workspace: Path) -> Path:
    return workspace / "shared" / "system_patches" / "pending" / TIER3_SWAP_JOURNAL_NAME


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
    """Tier-3 entry sync & active-helper lease for ALL normal helper commands."""
    assert_no_junction_escape(workspace / "shared" / "system_patches", workspace, code="PATH_CONTAINMENT_VIOLATION")
    sys_lock = _system_lock_path(workspace)
    lease_id = f"LSE_{os.getpid()}_{uuid.uuid4().hex[:10]}"
    my_start = get_process_start_time_ticks(os.getpid())

    with NonBlockingFileLock(sys_lock):
        if tier3_swap_journal_path(workspace).exists():
            raise NWUError(
                EXIT_LOCK_BUSY,
                "TIER3_RECOVERY_PENDING",
                "Incomplete Tier-3 swap journal detected; run 'integrity.py system-recover' before normal helpers.",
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


def recover_pending_intents(novel_dir: Path) -> list[dict[str, Any]]:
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
            known_target_reals = {
                os.path.normcase(os.fspath(resolve_real(novel_dir / t["relpath"])))
                for t in targets
            }
            for rel_dir in intent.get("created_dirs", []):
                dpath = assert_no_junction_escape(novel_dir / rel_dir, novel_dir, code="INTENT_DIR_ESCAPE")
                if paths_equal(dpath, novel_dir):
                    raise NWUError(EXIT_CONFLICT, "INTENT_DIR_ESCAPE", f"Intent created_dir escapes novel: {rel_dir}")
                if dpath.is_dir():
                    for dp, _, fns in os.walk(dpath):
                        for fn in fns:
                            fpath_real = os.path.normcase(os.fspath(resolve_real(Path(dp) / fn)))
                            if fpath_real not in known_target_reals:
                                raise NWUError(
                                    EXIT_CONFLICT,
                                    "INTENT_RECOVERY_UNEXPECTED_FILE_IN_DIR",
                                    f"Unexpected out-of-band file {fn!r} inside created_dir {rel_dir}; refusing destructive cleanup",
                                )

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
            for tpath, bkp_bytes, expected_before in validated_restores:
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
                        for dp, _, _ in os.walk(dpath, topdown=False):
                            os.rmdir(dp)
                    except OSError as exc:
                        raise NWUError(
                            EXIT_CONFLICT,
                            "INTENT_RECOVERY_UNEXPECTED_FILE_IN_DIR",
                            f"Refusing non-empty created_dir removal {dpath}: {exc}",
                        ) from exc

        # Double-crash safe cleanup order: unlink intent_path FIRST (all targets verified), THEN remove staging_subdir!
        try:
            intent_path.unlink()
            _fsync_dir(intent_path.parent)
        except OSError as exc:
            raise NWUError(EXIT_IO, "INTENT_UNLINK_FAILED", f"Failed removing {intent_path}: {exc}") from exc
        if staging_subdir.is_dir():
            try:
                shutil.rmtree(staging_subdir)
            except OSError as exc:
                raise NWUError(EXIT_IO, "INTENT_STAGING_CLEANUP_FAILED", f"Failed removing {staging_subdir}: {exc}") from exc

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

    intent_history_dir.mkdir(parents=True, exist_ok=True)
    assert_no_junction_escape(intent_history_dir, novel_dir, code="PATH_CONTAINMENT_VIOLATION")
    staging_dir.mkdir(parents=True, exist_ok=True)

    target_records: list[dict[str, Any]] = []
    prepared_writes: list[tuple[Path, bytes | None, str | None]] = []

    for idx, (target_path, after_bytes) in enumerate(targets):
        if target_path.is_symlink():
            shutil.rmtree(staging_dir, ignore_errors=True)
            raise NWUError(
                EXIT_CONFLICT,
                "PATH_CONTAINMENT_VIOLATION",
                f"Transactional target cannot be a symlink: {target_path}",
            )
        try:
            real_tgt = assert_no_junction_escape(target_path, novel_dir, code="PATH_CONTAINMENT_VIOLATION")
        except NWUError:
            shutil.rmtree(staging_dir, ignore_errors=True)
            raise
        if real_tgt.exists() and not real_tgt.is_file():
            shutil.rmtree(staging_dir, ignore_errors=True)
            raise NWUError(
                EXIT_IO,
                "INVALID_TRANSACTION_TARGET",
                f"Transactional target exists and is not a regular file: {target_path}",
            )
        for immutable_dir in (novel_dir / "SOURCE" / "ORIGINAL", novel_dir / "SOURCE" / "WITNESSES"):
            if is_within(real_tgt, immutable_dir):
                shutil.rmtree(staging_dir, ignore_errors=True)
                raise NWUError(
                    EXIT_CONFLICT,
                    "FORBIDDEN_SOURCE_WRITE",
                    f"Transactional target touches immutable source tree: {target_path}",
                )
        relpath = real_tgt.relative_to(resolve_real(novel_dir)).as_posix()
        existed = real_tgt.is_file()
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
        "batch_id": batch_id,
        "staging_subdir": staging_name,
        "created_dirs": created_dirs or [],
        "targets": target_records,
        "created_at": utc_now_iso(),
    }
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
        if after_bytes is None:
            if real_tgt.is_file():
                real_tgt.unlink()
                _fsync_dir(real_tgt.parent)
        else:
            actual = atomic_write_bytes(real_tgt, after_bytes, verify_readback=True)
            if actual != after_sha:
                raise NWUError(EXIT_IO, "SHA_READBACK_MISMATCH", f"Target SHA mismatch on {real_tgt}")
        if crash_after is not None and idx == crash_after:
            os._exit(99)  # Simulate hard crash strictly between target idx and idx+1

    # Step 3: Clean up intent + staging dir after all targets verified
    shutil.rmtree(staging_dir, ignore_errors=True)
    with contextlib.suppress(OSError):
        intent_path.unlink()
        _fsync_dir(intent_path.parent)

    return {
        "operation_id": op_id,
        "delta_id": delta_id,
        "targets": [
            {"relpath": t["relpath"], "before_sha": t["before_sha"], "after_sha": t["after_sha"]}
            for t in target_records
        ],
    }


@contextlib.contextmanager
def novel_commit_lock(novel_dir: Path) -> Iterator[list[dict[str, Any]]]:
    """Acquire shared novel commit lock (host-local OS temp) and recover any pending intents in novel_dir/history/intents."""
    assert_no_junction_escape(novel_dir / "history", novel_dir, code="PATH_CONTAINMENT_VIOLATION")
    workspace = novel_dir.parent.parent
    lock_path = get_os_lock_dir(workspace) / f"novel_{novel_dir.name}.lock"
    with NonBlockingFileLock(lock_path):
        recovered = recover_pending_intents(novel_dir)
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
    for ch in s:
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
                if num == 0 and unit == 10:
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
        is_false = any(g.search(line_text) for g in false_guards)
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
                end_line=end_line,
                raw_bytes=chunk_bytes,
                sha256=sha256_bytes(chunk_bytes),
                body_text=body_text,
            )
        )
    return slices


# ---------------------------------------------------------------------------
# Authority Metadata, CSV, Profile, Bridge Guard & A51 Shared Helpers
# ---------------------------------------------------------------------------

def schemas_dir(workspace: Path) -> Path:
    return workspace / "workflow" / "schemas"


def load_novel_profile(workspace: Path, novel_dir: Path) -> dict[str, Any]:
    path = novel_dir / "NOVEL_PROFILE.json"
    doc = read_json_file(path)
    errs = vs.validate_json_schema(doc, vs.load_schema(schemas_dir(workspace), "NOVEL_PROFILE.schema.json"))
    errs.extend(vs.validate_novel_profile_invariants(doc))
    if isinstance(doc, dict) and novel_dir.name != "_template":
        pid = doc.get("novel_id")
        if pid != novel_dir.name:
            errs.append(f"NOVEL_ID_DIR_MISMATCH:profile={pid!r}:dir={novel_dir.name!r}")
    if errs:
        raise NWUError(EXIT_USAGE, "INVALID_NOVEL_PROFILE", f"NOVEL_PROFILE.json invalid: {errs[0]}", {"errors": errs})
    return doc


def load_active_batches(workspace: Path, novel_dir: Path) -> dict[str, Any]:
    path = novel_dir / "ACTIVE_BATCHES.json"
    doc = read_json_file(path)
    errs = vs.validate_json_schema(doc, vs.load_schema(schemas_dir(workspace), "ACTIVE_BATCHES.schema.json"))
    errs.extend(vs.validate_active_batches_invariants(doc))
    if errs:
        raise NWUError(EXIT_USAGE, "INVALID_ACTIVE_BATCHES", f"ACTIVE_BATCHES.json invalid: {errs[0]}", {"errors": errs})
    return doc


def load_batch_state(workspace: Path, batch_dir: Path) -> dict[str, Any]:
    path = batch_dir / "BATCH_STATE.json"
    doc = read_json_file(path)
    errs = vs.validate_json_schema(doc, vs.load_schema(schemas_dir(workspace), "BATCH_STATE.schema.json"))
    errs.extend(vs.validate_batch_state_invariants(doc))
    if errs:
        raise NWUError(EXIT_USAGE, "INVALID_BATCH_STATE", f"BATCH_STATE.json invalid: {errs[0]}", {"errors": errs})
    return doc


def load_system_versions(workspace: Path) -> dict[str, Any]:
    path = workspace / "shared" / "system_patches" / "SYSTEM_VERSIONS.json"
    doc = read_json_file(path)
    errs = vs.validate_json_schema(doc, vs.load_schema(schemas_dir(workspace), "SYSTEM_VERSIONS.schema.json"))
    errs.extend(vs.validate_system_versions_invariants(doc))
    if errs:
        raise NWUError(EXIT_USAGE, "INVALID_SYSTEM_VERSIONS", f"SYSTEM_VERSIONS.json invalid: {errs[0]}", {"errors": errs})
    return doc


def get_live_authority_version(novel_dir: Path) -> int:
    hist_dir = novel_dir / "history"
    if hist_dir.exists() or hist_dir.is_symlink():
        assert_no_junction_escape(hist_dir, novel_dir)
    meta_path = hist_dir / "authority_meta.json"
    if meta_path.is_symlink():
        raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"authority_meta.json cannot be a symlink: {meta_path}")
    if meta_path.exists():
        assert_no_junction_escape(meta_path, hist_dir)
    if meta_path.is_file():
        try:
            doc = strict_json_loads(read_utf8_strict(meta_path))
        except (json.JSONDecodeError, ValueError) as exc:
            raise NWUError(EXIT_USAGE, "CORRUPT_AUTHORITY_META", f"Malformed JSON in {meta_path}: {exc}") from exc
        if not isinstance(doc, dict):
            raise NWUError(EXIT_USAGE, "CORRUPT_AUTHORITY_META", f"Authority meta must be a JSON object: {meta_path}")
        v = doc.get("authority_version")
        if not is_strict_int(v) or v < 1:
            raise NWUError(
                EXIT_USAGE,
                "CORRUPT_AUTHORITY_META",
                f"Invalid authority_version in {meta_path}: {v!r}",
            )
        return v
    deltas_dir = hist_dir / "deltas"
    if deltas_dir.exists() or deltas_dir.is_symlink():
        assert_no_junction_escape(deltas_dir, hist_dir)
    if deltas_dir.is_dir():
        max_v = 1
        for p in sorted(deltas_dir.glob("*.json")):
            if p.is_symlink():
                raise NWUError(EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Delta record cannot be a symlink: {p}")
            assert_no_junction_escape(p, deltas_dir)
            try:
                d = strict_json_loads(read_utf8_strict(p))
            except (json.JSONDecodeError, ValueError) as exc:
                raise NWUError(EXIT_USAGE, "CORRUPT_DELTA_RECORD", f"Malformed JSON in {p}: {exc}") from exc
            if not isinstance(d, dict):
                raise NWUError(EXIT_USAGE, "CORRUPT_DELTA_RECORD", f"Delta record must be a JSON object: {p}")
            av = d.get("authority_version")
            if not is_strict_int(av) or av < 1:
                raise NWUError(EXIT_USAGE, "CORRUPT_DELTA_RECORD", f"Invalid authority_version in {p}: {av!r}")
            if av > max_v:
                max_v = av
        return max_v
    return 1


def read_chapter_map(novel_dir: Path) -> list[dict[str, str]]:
    path = novel_dir / "CHAPTER_MAP.csv"
    text = read_utf8_strict(path)
    errs = vs.validate_chapter_map_csv(text)
    if errs:
        raise NWUError(EXIT_USAGE, "INVALID_CHAPTER_MAP", f"CHAPTER_MAP.csv invalid: {errs[0]}", {"errors": errs})
    rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    return [dict(zip(vs.CHAPTER_MAP_HEADERS, r)) for r in rows[1:]]


def serialize_chapter_map(rows: list[dict[str, str]]) -> bytes:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(vs.CHAPTER_MAP_HEADERS)
    for row in rows:
        writer.writerow([str(row.get(col, "")) for col in vs.CHAPTER_MAP_HEADERS])
    text = buf.getvalue()
    errs = vs.validate_chapter_map_csv(text)
    if errs:
        raise NWUError(EXIT_USAGE, "INVALID_CHAPTER_MAP", f"Generated CHAPTER_MAP.csv invalid: {errs[0]}", {"errors": errs})
    return text.encode("utf-8")


def read_issues_lessons(novel_dir: Path) -> list[dict[str, str]]:
    path = novel_dir / "ISSUES_AND_LESSONS.csv"
    text = read_utf8_strict(path)
    errs = vs.validate_issues_lessons_csv(text)
    if errs:
        raise NWUError(EXIT_USAGE, "INVALID_ISSUES_CSV", f"ISSUES_AND_LESSONS.csv invalid: {errs[0]}", {"errors": errs})
    rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    return [dict(zip(vs.ISSUES_LESSONS_HEADERS, r)) for r in rows[1:]]


def serialize_issues_lessons(rows: list[dict[str, str]]) -> bytes:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(vs.ISSUES_LESSONS_HEADERS)
    for row in rows:
        writer.writerow([str(row.get(col, "")) for col in vs.ISSUES_LESSONS_HEADERS])
    text = buf.getvalue()
    errs = vs.validate_issues_lessons_csv(text)
    if errs:
        raise NWUError(EXIT_USAGE, "INVALID_ISSUES_CSV", f"Generated ISSUES_AND_LESSONS.csv invalid: {errs[0]}", {"errors": errs})
    return text.encode("utf-8")


def read_negative_keep(workspace: Path, novel_dir: Path) -> list[dict[str, Any]]:
    path = novel_dir / "NEGATIVE_KEEP.jsonl"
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
        records.append(rec)
    return records


def verify_bridge_guard(
    workspace: Path,
    novel_id: str,
    profile: dict[str, Any],
    edition_id: str,
    chapter_range: dict[str, Any] | None = None,
    *,
    allow_unresolved_source: bool = False,
    override_reason: str | None = None,
) -> dict[str, Any]:
    """Enforce Bridge Guard (exit 3 if UNRESOLVED/WITNESS without explicit --allow-unresolved-source --reason)."""
    editions = {ed["edition_id"].casefold(): ed for ed in profile.get("editions", [])}
    ed_obj = editions.get(edition_id.casefold())
    if ed_obj is None:
        raise NWUError(EXIT_USAGE, "UNKNOWN_EDITION", f"Edition {edition_id!r} not declared in NOVEL_PROFILE.json")

    needs_override = (
        profile.get("source_authority_state") == "UNRESOLVED"
        or ed_obj.get("status") != "PRIMARY"
    )
    if not needs_override:
        return {"status": "PASS", "source_authority_state": profile["source_authority_state"], "edition_id": ed_obj["edition_id"]}

    clean_reason = str(override_reason or "").strip()
    if allow_unresolved_source:
        if not clean_reason:
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "BRIDGE_OVERRIDE_REASON_REQUIRED",
                "--allow-unresolved-source requires a non-empty --reason explaining CEO approval.",
            )
        return {
            "status": "PASS",
            "mode": "DIRECT_CEO_OVERRIDE",
            "reason": clean_reason,
            "source_authority_state": profile["source_authority_state"],
            "edition_id": ed_obj["edition_id"],
        }

    raise NWUError(
        EXIT_GATE_BLOCKED,
        "BRIDGE_GUARD_BLOCKED",
        f"source_authority_state={profile['source_authority_state']} / edition={ed_obj['edition_id']} ({ed_obj['status']}) "
        "requires explicit --allow-unresolved-source --reason \"...\" (or pin primary source via init-novel --pin-primary-source).",
    )


_CAND_ABS_LINE_RE = re.compile(r"^C(\d+):L(\d+)(?::|$)")


def _extract_candidate_abs_line(rec: dict[str, Any], chapter_id: int) -> int | None:
    """Return 1-based Reader line number from canonical C<ch>:L<n> candidate_key (cross-checked against line_anchor)."""
    la = rec.get("line_anchor")
    la_int = int(la) if (is_strict_int(la) and int(la) >= 1) else None
    ck_line: int | None = None
    if rec.get("coord_mode") == "absolute_line":
        ckey = rec.get("candidate_key")
        if isinstance(ckey, str):
            m = _CAND_ABS_LINE_RE.match(ckey.strip())
            if m is not None:
                ch_part, line_part = int(m.group(1)), int(m.group(2))
                if ch_part == chapter_id and line_part >= 1:
                    ck_line = line_part
    # P1-6: Never let a conflicting self-declared line_anchor override canonical candidate_key
    if ck_line is not None and la_int is not None and ck_line != la_int:
        return None
    if ck_line is not None:
        return ck_line
    # Only trust standalone line_anchor when bound to an evidence_ref or absolute_line record
    if la_int is not None and (rec.get("coord_mode") == "absolute_line" or rec.get("evidence_ref")):
        return la_int
    return None


def _chapter_unchanged_since_reader_sha(
    batch_dir: Path,
    chapter_id: int,
    recorded_sha: str | None,
    live_reader_sha: str | None,
    *,
    candidate_line: int | None = None,
) -> bool:
    """Verify via Reader delta chain that chapter_id (or candidate_line under 1-to-1 single-line edits) is untouched between SHAs."""
    if not isinstance(recorded_sha, str) or not HEX64_RE.match(recorded_sha):
        return False
    if not isinstance(live_reader_sha, str) or not HEX64_RE.match(live_reader_sha):
        return False
    if recorded_sha == live_reader_sha:
        return True
    deltas_dir = batch_dir / "history" / "deltas"
    if not deltas_dir.is_dir():
        return False
    adj: dict[str, list[tuple[str, bool, list[tuple[int, int]] | None, set[int]]]] = {}
    for dp in sorted(deltas_dir.glob("*.json")):
        try:
            ddoc = strict_json_loads(dp.read_bytes().decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
            continue
        if not isinstance(ddoc, dict):
            continue
        bsha = ddoc.get("before_sha")
        asha = ddoc.get("after_sha")
        aff = ddoc.get("affected_chapters")
        if (
            isinstance(bsha, str)
            and HEX64_RE.match(bsha)
            and isinstance(asha, str)
            and HEX64_RE.match(asha)
            and isinstance(aff, list)
            and all(isinstance(c, int) and not isinstance(c, bool) for c in aff)
        ):
            aff_set = set(aff)
            if chapter_id not in aff_set:
                line_shifts: list[tuple[int, int]] | None = []
                if candidate_line is not None:
                    edits = ddoc.get("edits")
                    has_lc_flag = bool(ddoc.get("line_count_changed"))
                    if ddoc.get("kind") == "reader_patch" and isinstance(edits, list):
                        for ed in edits:
                            if not isinstance(ed, dict):
                                line_shifts = None
                                break
                            lno = ed.get("line")
                            b_ln = ed.get("before_line")
                            a_ln = ed.get("after_line")
                            if (
                                not is_strict_int(lno)
                                or lno < 1
                                or not isinstance(b_ln, str)
                                or not isinstance(a_ln, str)
                            ):
                                line_shifts = None
                                break
                            delta_cnt = a_ln.count("\n") - b_ln.count("\n")
                            if delta_cnt != 0:
                                line_shifts.append((lno, delta_cnt))
                    elif has_lc_flag:
                        line_shifts = None
                adj.setdefault(bsha, []).append((asha, False, line_shifts, set()))
            elif candidate_line is not None and ddoc.get("kind") == "reader_patch":
                edits = ddoc.get("edits")
                if isinstance(edits, list) and edits:
                    edited_lines: set[int] = set()
                    line_safe = True
                    for ed in edits:
                        if not isinstance(ed, dict):
                            line_safe = False
                            break
                        lno = ed.get("line")
                        b_ln = ed.get("before_line")
                        a_ln = ed.get("after_line")
                        if (
                            not is_strict_int(lno)
                            or lno < 1
                            or not isinstance(b_ln, str)
                            or not isinstance(a_ln, str)
                            or "\n" in b_ln
                            or "\r" in b_ln
                            or "\n" in a_ln
                            or "\r" in a_ln
                        ):
                            line_safe = False
                            break
                        edited_lines.add(lno)
                    if line_safe:
                        adj.setdefault(bsha, []).append((asha, True, [], edited_lines))
    visited: set[tuple[str, int | None]] = {(recorded_sha, candidate_line)}
    queue: deque[tuple[str, int | None]] = deque([(recorded_sha, candidate_line)])
    while queue:
        cur_sha, cur_line = queue.popleft()
        for nxt_sha, ch_touched, shifts, edited_lines in adj.get(cur_sha, ()):
            if ch_touched:
                if cur_line is None or cur_line in edited_lines:
                    continue
                nxt_line: int | None = cur_line
            else:
                if cur_line is None:
                    nxt_line = None
                elif shifts is None:
                    nxt_line = None
                elif shifts:
                    nxt_line = cur_line + sum(d for lno, d in shifts if lno < cur_line)
                else:
                    nxt_line = cur_line
            if nxt_sha == live_reader_sha:
                return True
            state = (nxt_sha, nxt_line)
            if state not in visited:
                visited.add(state)
                queue.append(state)
    # Direct chapter-byte proof fallback (handles sync-manual-edit on another chapter when candidate_line is None)
    if candidate_line is None:
        raw0_p = batch_dir / "RAW0.txt"
        rdr_p = batch_dir / "Reader_CURRENT.txt"
        prof_p = batch_dir.parent.parent / "NOVEL_PROFILE.json"
        if raw0_p.is_file() and rdr_p.is_file() and prof_p.is_file():
            try:
                raw0_b = read_bytes_strict(raw0_p)
                rdr_b = read_bytes_strict(rdr_p)
                if sha256_bytes(raw0_b) == recorded_sha and sha256_bytes(rdr_b) == live_reader_sha:
                    prof_doc = read_json_file(prof_p)
                    raw0_chs = {s.chapter_num: s.sha256 for s in parse_chapters_from_bytes(raw0_b, prof_doc, mode="reader")}
                    rdr_chs = {s.chapter_num: s.sha256 for s in parse_chapters_from_bytes(rdr_b, prof_doc, mode="reader")}
                    if chapter_id in raw0_chs and raw0_chs[chapter_id] == rdr_chs.get(chapter_id):
                        return True
            except Exception:
                pass
    return False


def check_a51_gate(
    workspace: Path,
    novel_dir: Path,
    batch_dir: Path,
    *,
    scope_chapters: set[int] | None = None,
) -> dict[str, Any]:
    """Shared Gate A51 verifier (used by integrity.py check-a51, batch.py close, and scoped export --publish-only).

    Caller MUST hold the shared novel commit lock (and have recovered pending intents).
    When `scope_chapters` is provided, all batch-level integrity invariants remain active while per-chapter
    QA obligations are strictly verified on `scope_chapters` (inheriting valid QA evidence via
    `_chapter_unchanged_since_reader_sha` for untouched chapters in `scope_chapters`).
    """
    bs = load_batch_state(workspace, batch_dir)
    live_auth_ver = get_live_authority_version(novel_dir)
    ledger_path = batch_dir / "QA_LEDGER.jsonl"
    reader_path = batch_dir / "Reader_CURRENT.txt"
    violations: list[str] = []

    if not ledger_path.is_file():
        raise NWUError(EXIT_GATE_BLOCKED, "A51_MISSING_QA_LEDGER", "QA_LEDGER.jsonl is missing")
    if not reader_path.is_file():
        raise NWUError(EXIT_GATE_BLOCKED, "A51_MISSING_READER", "Reader_CURRENT.txt is missing")

    live_reader_sha = sha256_file(reader_path)
    if bs.get("reader_current_sha") != live_reader_sha:
        violations.append(f"A51_READER_SHA_DRIFT:state={bs.get('reader_current_sha')}:live={live_reader_sha}")

    pinned_raw0_sha = bs.get("raw0_sha")
    if not isinstance(pinned_raw0_sha, str) or not HEX64_RE.match(pinned_raw0_sha):
        violations.append("A51_MISSING_RAW0_SHA")
    else:
        raw0_path = batch_dir / "RAW0.txt"
        if not raw0_path.is_file() or sha256_file(raw0_path) != pinned_raw0_sha:
            violations.append(f"A51_RAW0_SHA_DRIFT:state={pinned_raw0_sha}")

    w3_adapter_val = str(bs.get("w3_adapter") or "").strip()
    is_non_tbl_adapter = bool(w3_adapter_val and w3_adapter_val not in {"tbl", "agent_direct"})
    src_exp_sha = bs.get("source_clean_sha")
    if isinstance(src_exp_sha, str) and HEX64_RE.match(src_exp_sha):
        src_fp = batch_dir / "SOURCE_CLEAN.txt"
        if not src_fp.is_file() or sha256_file(src_fp) != src_exp_sha:
            violations.append(f"A51_SOURCE_CLEAN_SHA_DRIFT:state={src_exp_sha}")

    del_id_a51 = str(bs.get("delivery_id") or "").strip()
    del_root = batch_dir / "deliveries"
    matched_rcpt: dict[str, Any] | None = None
    if del_id_a51 and del_root.is_dir():
        for rp in sorted(del_root.glob("*.json")):
            if not rp.is_file() or rp.is_symlink():
                continue
            try:
                rd = read_json_file(rp)
            except NWUError:
                continue
            if not isinstance(rd, dict) or str(rd.get("delivery_id") or "").strip() != del_id_a51:
                continue
            if rd.get("novel_id") not in (None, bs.get("novel_id")):
                continue
            if rd.get("edition_id") not in (None, bs.get("edition_id")):
                continue
            if rd.get("batch_id") not in (None, bs.get("batch_id")):
                continue
            if w3_adapter_val and rd.get("adapter_id") not in (None, w3_adapter_val):
                continue
            if rd.get("verified_pass") is not True:
                continue
            if rp.name.startswith("delivery_receipt"):
                matched_rcpt = rd
                break
            if isinstance(rd.get("file_shas"), dict) or matched_rcpt is None:
                matched_rcpt = rd

    is_projected_agent_direct = w3_adapter_val == "agent_direct" and bool(
        bs.get("style_projection_filename")
        or bs.get("style_projection_sha")
        or (
            matched_rcpt is not None
            and matched_rcpt.get("adapter_id") == "agent_direct"
            and isinstance(matched_rcpt.get("file_shas"), dict)
        )
    )

    if matched_rcpt is not None:
        enforce_rcpt_shas = bs.get("lineage_proven") is True
        rc_master_sha = matched_rcpt.get("master_sha256")
        if isinstance(bs.get("master_sha256"), str) and HEX64_RE.match(bs["master_sha256"]):
            if rc_master_sha is not None or enforce_rcpt_shas:
                if not isinstance(rc_master_sha, str) or not HEX64_RE.match(rc_master_sha) or rc_master_sha != bs["master_sha256"]:
                    violations.append(
                        f"A51_DELIVERY_RECEIPT_MASTER_SHA_DRIFT:receipt={rc_master_sha}:state={bs.get('master_sha256')}"
                    )
        rc_src_sha = matched_rcpt.get("source_clean_sha")
        if isinstance(src_exp_sha, str) and HEX64_RE.match(src_exp_sha):
            if rc_src_sha is not None or enforce_rcpt_shas:
                if not isinstance(rc_src_sha, str) or not HEX64_RE.match(rc_src_sha) or rc_src_sha != src_exp_sha:
                    violations.append(
                        f"A51_DELIVERY_RECEIPT_SOURCE_CLEAN_SHA_DRIFT:receipt={rc_src_sha}:state={src_exp_sha}"
                    )

    if is_non_tbl_adapter or is_projected_agent_direct:
        if matched_rcpt is None or not isinstance(matched_rcpt.get("file_shas"), dict):
            violations.append(f"A51_ADAPTER_DELIVERY_RECEIPT_MISSING:{w3_adapter_val}:{del_id_a51}")
        else:
            rel_d = matched_rcpt.get("delivery_dir_relpath")
            ddir_cand = (batch_dir / rel_d) if (isinstance(rel_d, str) and vs.is_safe_relative_path(rel_d)) else Path(str(matched_rcpt.get("delivery_dir") or ""))
            try:
                ddir_p = assert_no_junction_escape(ddir_cand, del_root)
            except NWUError:
                ddir_p = None
            if ddir_p is None or not ddir_p.is_dir():
                violations.append(f"A51_ADAPTER_DELIVERY_DIR_MISSING:{w3_adapter_val}:{del_id_a51}")
            else:
                for df_name, df_sha in matched_rcpt["file_shas"].items():
                    try:
                        df_p = assert_no_junction_escape(ddir_p / str(df_name), ddir_p)
                    except NWUError:
                        violations.append(f"A51_ADAPTER_DELIVERY_SHA_DRIFT:{df_name}")
                        continue
                    if not df_p.is_file() or df_p.is_symlink() or sha256_file(df_p) != df_sha:
                        violations.append(f"A51_ADAPTER_DELIVERY_SHA_DRIFT:{df_name}")
            if is_projected_agent_direct:
                fshas = matched_rcpt["file_shas"]
                bg_exp = bs.get("batch_glossary_sha")
                if isinstance(bg_exp, str) and HEX64_RE.match(bg_exp) and fshas.get("lane_b_contract.json") != bg_exp:
                    violations.append(f"A51_BATCH_GLOSSARY_SHA_DRIFT:state={bg_exp}")
                st_exp = bs.get("style_yaml_sha")
                st_proj_fn = str(bs.get("style_projection_filename") or "W3_DIRECT_BRIEF.md")
                if isinstance(st_exp, str) and HEX64_RE.match(st_exp) and fshas.get(st_proj_fn) != st_exp:
                    violations.append(f"A51_STYLE_YAML_SHA_DRIFT:state={st_exp}")
                st_proj_sha = bs.get("style_projection_sha")
                if isinstance(st_proj_sha, str) and HEX64_RE.match(st_proj_sha) and fshas.get(st_proj_fn) != st_proj_sha:
                    violations.append(f"A51_STYLE_YAML_SHA_DRIFT:projection={st_proj_sha}")
                for rc_key, fname, vcode in (
                    ("batch_glossary_sha256", "BATCH_GLOSSARY.json", "A51_BATCH_GLOSSARY_SHA_DRIFT"),
                    ("style_sha256", "STYLE.yaml", "A51_STYLE_YAML_SHA_DRIFT"),
                ):
                    rc_sha = matched_rcpt.get(rc_key)
                    if isinstance(rc_sha, str) and HEX64_RE.match(rc_sha):
                        fpath = batch_dir / fname
                        if not fpath.is_file() or fpath.is_symlink() or sha256_file(fpath) != rc_sha:
                            violations.append(f"{vcode}:receipt={rc_sha}")
    else:
        for bs_key, fname, vcode in (
            ("batch_glossary_sha", "BATCH_GLOSSARY.json", "A51_BATCH_GLOSSARY_SHA_DRIFT"),
            ("style_yaml_sha", "STYLE.yaml", "A51_STYLE_YAML_SHA_DRIFT"),
        ):
            exp_sha = bs.get(bs_key)
            if isinstance(exp_sha, str) and HEX64_RE.match(exp_sha):
                fpath = batch_dir / fname
                if not fpath.is_file() or sha256_file(fpath) != exp_sha:
                    violations.append(f"{vcode}:state={exp_sha}")

    schema = vs.load_schema(schemas_dir(workspace), "QA_LEDGER.schema.json")
    raw_lines = read_utf8_strict(ledger_path).splitlines()
    records: list[dict[str, Any]] = []
    for idx, ln in enumerate(raw_lines, 1):
        if not ln.strip():
            continue
        try:
            rec = strict_json_loads(ln)
        except (json.JSONDecodeError, ValueError) as exc:
            raise NWUError(EXIT_USAGE, "QA_LEDGER_PARSE_ERROR", f"Malformed JSON at QA_LEDGER line {idx}: {exc}") from exc
        s_errs = vs.validate_json_schema(rec, schema)
        if s_errs:
            violations.append(f"A51_LEDGER_SCHEMA_ERROR:L{idx}:{s_errs[0]}")
        inv_errs = vs.validate_qa_ledger_record_invariants(rec)
        for ie in inv_errs:
            violations.append(f"A51_LEDGER_INVARIANT:L{idx}:{ie}")
        records.append(rec)

    active_chapters: list[int] = list(bs["active_chapters"])
    full_releasable_set: set[int] = set(bs["releasable_chapters"])
    if scope_chapters is not None:
        req_scope = {int(c) for c in scope_chapters}
        if not req_scope:
            raise NWUError(EXIT_USAGE, "EMPTY_SCOPE_CHAPTERS", "scope_chapters must be non-empty")
        not_rel = sorted(req_scope - full_releasable_set)
        if not_rel:
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "A51_SCOPE_NOT_RELEASABLE",
                f"Scoped publish chapter(s) {not_rel} are HOLD, excluded, or outside releasable_chapters",
                {"non_releasable_chapters": not_rel},
            )
        releasable_set: set[int] = req_scope
    else:
        releasable_set = full_releasable_set
    chapters_map: dict[str, Any] = bs["chapters"]

    # Global contamination and SELF_REVIEW / BLIND_VI_READER closing-substitution check across ENTIRE ledger
    # (Allows BLIND_VI_READER to OPEN a finding that is later closed by INDEPENDENT PASS, while blocking any substitution as verification/PASS!)
    w3_translator_sessions: set[str] = {
        s.strip() for s in (bs.get("w3_translator_sessions") or []) if isinstance(s, str) and s.strip()
    }
    is_w3_direct_batch = bs.get("raw0_origin") == "w3_direct"
    w3_contaminated = bs.get("w3_contamination_flag") == "CONTAMINATED"
    w3_chunks_list = bs.get("w3_chunks") or []
    bs_lane_gen = int(bs.get("w3_lane_generation") or 1)
    if is_w3_direct_batch and (not is_strict_int(bs.get("w3_lane_generation")) or bs["w3_lane_generation"] < 1):
        violations.append("A51_W3_INVALID_LANE_GENERATION")
    for w3c in w3_chunks_list:
        if not isinstance(w3c, dict):
            continue
        if isinstance(w3c.get("worker_session_ref"), str) and w3c["worker_session_ref"].strip():
            w3_translator_sessions.add(w3c["worker_session_ref"].strip())
        c_sessions = extract_valid_chunk_translator_sessions(w3c, expected_lane_gen=bs_lane_gen)
        if c_sessions:
            w3_translator_sessions.update(c_sessions)
        elif is_w3_direct_batch:
            violations.append(f"A51_W3_CHUNK_MISSING_TRANSLATOR_SESSION:{w3c.get('chunk_id')}")
    if is_w3_direct_batch and (not w3_translator_sessions or not w3_chunks_list):
        violations.append("A51_W3_MISSING_TRANSLATOR_SESSION_PROVENANCE")

    # Compute QA mode and independent_qa_enabled BEFORE ledger scan so OFF-mode SELF_REVIEW closing works cleanly (P1-3)
    qa_mode = str(bs.get("qa_mode") or "full_mode")
    review_scope = str(bs.get("review_scope") or "all")
    spot_mode = qa_mode == "light_mode" and review_scope == "flagged_only"
    if review_scope == "flagged_only" and qa_mode != "light_mode":
        violations.append("A51_INVALID_REVIEW_SCOPE:flagged_only_requires_light_mode")
    # F08: light_mode (all or flagged_only) always enforces Independent QA OFF for W4+W6
    if qa_mode == "light_mode" and bs.get("independent_qa_enabled") is True:
        violations.append("A51_LIGHT_MODE_INDEPENDENT_QA_CONFLICT")
    independent_qa_enabled = False if qa_mode == "light_mode" else bool(bs.get("independent_qa_enabled", True))

    latest_indep_by_key: dict[tuple[int, str, str, str], str] = {}
    reviewer_sessions_by_key: dict[tuple[int, str], dict[tuple[str, str], list[dict[str, Any]]]] = {}
    for idx, rec in enumerate(records, 1):
        if rec.get("verdict") == "BLIND_CONTEXT_CONTAMINATED":
            violations.append(f"A51_BLIND_CONTEXT_CONTAMINATED:L{idx}")
        rec_sess = str(rec.get("session_id") or "").strip()
        if is_w3_direct_batch and rec_sess and rec_sess in w3_translator_sessions:
            if (
                rec.get("review_mode") in {"INDEPENDENT", "REDTEAM_CHALLENGE"}
                or rec.get("state") in {"semantic_reviewed", "verified"}
                or rec.get("action_status") in {"applied_verified", "kept"}
            ):
                violations.append(f"A51_W3_TRANSLATOR_SESSION_CONTAMINATED_QA:L{idx}:session={rec_sess}")
        rmode_v = rec.get("review_mode")
        if rmode_v == "INDEPENDENT":
            ch_v = rec.get("chapter_id")
            in_sha_v = rec.get("input_sha256")
            verdict_v = str(rec.get("verdict") or "")
            if (
                is_strict_int(ch_v)
                and in_sha_v
                and verdict_v
                and verdict_v != "N/A"
                and (
                    not is_w3_direct_batch
                    or (rec_sess and rec_sess not in w3_translator_sessions)
                    or (verdict_v != "PASS" and not rec_sess)
                )
            ):
                fid_v = rec.get("finding_id")
                ckey_v = rec.get("candidate_key")
                fkey_v = str(fid_v or ckey_v or "__CHAPTER__")
                sess_key = rec_sess or "__ANON__"
                latest_indep_by_key[(ch_v, in_sha_v, fkey_v, sess_key)] = verdict_v
                if fid_v and ckey_v and (ch_v, in_sha_v, str(ckey_v), sess_key) in latest_indep_by_key:
                    latest_indep_by_key[(ch_v, in_sha_v, str(ckey_v), sess_key)] = verdict_v
        if rmode_v in {"INDEPENDENT", "REDTEAM_CHALLENGE"}:
            ch_r = rec.get("chapter_id")
            verdict_r = str(rec.get("verdict") or "")
            if is_strict_int(ch_r) and verdict_r and verdict_r != "N/A":
                fid_r = rec.get("finding_id")
                ckey_r = rec.get("candidate_key")
                rkey = str(fid_r or ckey_r or "__CHAPTER__")
                rsess = rec_sess or "__ANON__"
                rsess_mode = (rsess, str(rmode_v))
                reviewer_sessions_by_key.setdefault((ch_r, rkey), {}).setdefault(rsess_mode, []).append(rec)
                if fid_r and ckey_r and (ch_r, str(ckey_r)) in reviewer_sessions_by_key and rsess_mode in reviewer_sessions_by_key[(ch_r, str(ckey_r))]:
                    reviewer_sessions_by_key[(ch_r, str(ckey_r))][rsess_mode].append(rec)
        if rmode_v == "BLIND_VI_READER" or (rmode_v == "SELF_REVIEW" and independent_qa_enabled):
            is_closing_rec = (
                rec.get("verdict") == "PASS"
                or rec.get("state") == "verified"
                or rec.get("action_status") in {"applied_verified", "kept"}
            )
            if is_closing_rec:
                violations.append(f"A51_REVIEW_SUBSTITUTION_FORBIDDEN:L{idx}:{rmode_v}")
        elif rmode_v == "REDTEAM_CHALLENGE":
            # Phase 2b REDTEAM_CHALLENGE is explicitly non-blind: NEVER closes a finding as verified/applied_verified/kept
            # (QA 2 may withdraw a false-positive challenge with state='semantic_reviewed', action='SUMMARY'/'NO_PROMOTION', verdict='PASS',
            # while QA 1's INDEPENDENT PASS remains mandatory).
            if rec.get("state") == "verified" or rec.get("action_status") in {"applied_verified", "kept"}:
                violations.append(f"A51_REVIEW_SUBSTITUTION_FORBIDDEN:L{idx}:{rmode_v}")
    verdicts_by_ch_sha: dict[tuple[int, str], list[str]] = {}
    for (ch_v, in_sha_v, _, _), verdict_v in latest_indep_by_key.items():
        verdicts_by_ch_sha.setdefault((ch_v, in_sha_v), []).append(verdict_v)
    clean_independent_by_ch: dict[int, set[str]] = {}
    for (ch_v, in_sha_v), vs_list in verdicts_by_ch_sha.items():
        if vs_list and all(v == "PASS" for v in vs_list):
            clean_independent_by_ch.setdefault(ch_v, set()).add(in_sha_v)

    # Track per-chapter radar_done, semantic_reviewed, findings, open warnings, fix loops, patches, summaries
    radar_done_by_ch: dict[int, set[str]] = {}
    semantic_done_by_ch: dict[int, set[str]] = {}
    summary_present = False

    # Collect dual_review_scope finding_ids & validate v2 qa2_waves from staging review_pkg_manifest.json files (F2, F3)
    staging_manifests: list[Path] = []
    dual_scope_fids: set[str] = set()
    dual_scope_pairs: set[tuple[int, str]] = set()
    st_dir_a51 = batch_dir / "staging"
    if st_dir_a51.is_dir():
        for mp_cand in sorted(st_dir_a51.rglob("review_pkg_manifest.json")):
            try:
                mp_safe = assert_no_junction_escape(mp_cand, st_dir_a51)
            except NWUError:
                violations.append(f"A51_REVIEW_PKG_MANIFEST_INVALID:escape:{mp_cand.name}")
                continue
            if not mp_safe.is_file():
                violations.append(f"A51_REVIEW_PKG_MANIFEST_INVALID:not_file:{mp_cand.name}")
                continue
            staging_manifests.append(mp_safe)
            try:
                mdoc_pre = read_json_file(mp_safe)
            except NWUError:
                violations.append(f"A51_REVIEW_PKG_MANIFEST_INVALID:{mp_safe.name}")
                continue
            if isinstance(mdoc_pre, dict):
                sc_pre = mdoc_pre.get("dual_review_scope")
                is_v2_pre = (
                    isinstance(sc_pre, dict)
                    and is_strict_int(sc_pre.get("scope_version"))
                    and int(sc_pre["scope_version"]) >= 2
                ) or ("qa2_waves" in mdoc_pre)
                if is_v2_pre:
                    q_waves_pre = mdoc_pre.get("qa2_waves")
                    sc_fids_pre: set[str] = set()
                    scope_valid_pre = True
                    if sc_pre is not None and not isinstance(sc_pre, dict):
                        violations.append(f"A51_QA2_WAVES_INVALID:{mp_safe.name}:dual_review_scope_not_object")
                        scope_valid_pre = False
                    elif isinstance(sc_pre, dict):
                        if "finding_ids" in sc_pre:
                            raw_sfids = sc_pre.get("finding_ids")
                            if not isinstance(raw_sfids, list) or any(not isinstance(sf, str) or not sf.strip() for sf in raw_sfids):
                                violations.append(f"A51_QA2_WAVES_INVALID:{mp_safe.name}:invalid_finding_ids")
                                scope_valid_pre = False
                            else:
                                sc_fids_pre = {sf.strip() for sf in raw_sfids}
                                dual_scope_fids.update(sc_fids_pre)
                        if "chapters" in sc_pre:
                            raw_schs = sc_pre.get("chapters")
                            if not isinstance(raw_schs, list) or any(not is_strict_int(xc) for xc in raw_schs):
                                violations.append(f"A51_QA2_WAVES_INVALID:{mp_safe.name}:invalid_chapters")
                                scope_valid_pre = False
                    if not isinstance(q_waves_pre, list):
                        violations.append(f"A51_QA2_WAVES_INVALID:{mp_safe.name}:qa2_waves_not_list")
                    elif scope_valid_pre and sc_fids_pre and not q_waves_pre:
                        violations.append(f"A51_QA2_WAVES_INVALID:{mp_safe.name}:empty_qa2_waves_for_nonempty_scope")
                    else:
                        cov_pre: set[str] = set()
                        for qw_i, qw_e in enumerate(q_waves_pre):
                            if not isinstance(qw_e, dict):
                                violations.append(f"A51_QA2_WAVES_INVALID:{mp_safe.name}:entry_{qw_i}_not_object")
                                continue
                            qw_sha = str(qw_e.get("review_package_sha256") or qw_e.get("sha256") or "").strip().lower()
                            qw_rel = str(qw_e.get("relpath") or "").strip()
                            if not HEX64_RE.fullmatch(qw_sha):
                                violations.append(f"A51_QA2_WAVES_INVALID:{mp_safe.name}:entry_{qw_i}_bad_sha")
                                continue
                            if not qw_rel or not vs.is_safe_relative_path(qw_rel):
                                violations.append(f"A51_QA2_WAVES_INVALID:{mp_safe.name}:entry_{qw_i}_unsafe_relpath")
                                continue
                            try:
                                qwp = assert_no_junction_escape(mp_safe.parent / qw_rel.replace("\\", "/"), batch_dir)
                            except NWUError:
                                violations.append(f"A51_QA2_WAVES_INVALID:{mp_safe.name}:entry_{qw_i}_path_escape")
                                continue
                            if not qwp.is_file() or sha256_file(qwp) != qw_sha:
                                violations.append(f"A51_QA2_WAVES_INVALID:{mp_safe.name}:entry_{qw_i}_sha_or_file_mismatch")
                                continue
                            try:
                                for ln_q in read_utf8_strict(qwp).splitlines():
                                    if not ln_q.strip():
                                        continue
                                    it_q = strict_json_loads(ln_q)
                                    if isinstance(it_q, dict):
                                        qfid = str(it_q.get("finding_id") or it_q.get("item_id") or it_q.get("id") or "").strip()
                                        if qfid:
                                            cov_pre.add(qfid)
                                            qch = it_q.get("chapter_id")
                                            if is_strict_int(qch) and (not sc_fids_pre or qfid in sc_fids_pre):
                                                dual_scope_pairs.add((int(qch), qfid))
                            except Exception:
                                violations.append(f"A51_QA2_WAVES_INVALID:{mp_safe.name}:entry_{qw_i}_unparseable")
                        if scope_valid_pre and sc_fids_pre and not sc_fids_pre.issubset(cov_pre):
                            violations.append(f"A51_QA2_WAVES_INVALID:{mp_safe.name}:missing_scope_fids_in_qa2_packs")
                elif isinstance(sc_pre, dict) and isinstance(sc_pre.get("finding_ids"), list):
                    for sf in sc_pre["finding_ids"]:
                        if isinstance(sf, str) and sf.strip():
                            dual_scope_fids.add(sf.strip())

    # Open warnings keyed by (ch, finding_id or candidate_key or operation_id)
    warning_status: dict[tuple[int, str], dict[str, Any]] = {}
    # Blocking + dual_review_scope findings keyed by (ch, finding_id) — two-pass so upgrades & C-sentinels are captured!
    blocking_findings: dict[tuple[int, str], list[dict[str, Any]]] = {
        (qch, qfid): [] for (qch, qfid) in sorted(dual_scope_pairs) if qch in releasable_set
    }
    blocking_keys: set[tuple[int, str]] = {
        (rec["chapter_id"], rec["finding_id"])
        for rec in records
        if is_strict_int(rec.get("chapter_id"))
        and rec.get("finding_id")
        and (rec.get("blocking_level") in {"A", "B"} or rec.get("finding_id") in dual_scope_fids)
    } | {
        (qch, qfid) for (qch, qfid) in dual_scope_pairs if qch in releasable_set
    }
    # Fix loop tracking keyed by (ch, root_issue_id, candidate_key)
    fix_loops: dict[tuple[int, str, str], list[dict[str, Any]]] = {}
    # Applied patches
    applied_patches: list[dict[str, Any]] = []
    # Fresh non-translator semantic passes per chapter (used when W3 is CONTAMINATED in independent_qa=OFF mode)
    fresh_semantic_by_ch: dict[int, set[str]] = {}

    for rec in records:
        ch = rec.get("chapter_id")
        st = rec.get("state")
        in_sha = rec.get("input_sha256")
        act = rec.get("action")
        act_st = rec.get("action_status")

        if st == "summary" and act == "SUMMARY" and act_st == "summary_recorded":
            summary_present = True

        if is_strict_int(ch):
            if st == "radar_done" and in_sha:
                radar_done_by_ch.setdefault(ch, set()).add(in_sha)
            if st == "semantic_reviewed" and in_sha:
                semantic_done_by_ch.setdefault(ch, set()).add(in_sha)
                rs_sem = str(rec.get("session_id") or "").strip()
                r_rsha_sem = rec.get("reader_readback_sha") or rec.get("readback_sha")
                live_sem_sha_ok = (
                    live_reader_sha is not None
                    and (r_rsha_sem == live_reader_sha or in_sha == live_reader_sha)
                )
                if (
                    rs_sem
                    and rs_sem not in w3_translator_sessions
                    and rec.get("review_mode") not in {"BLIND_VI_READER", "REDTEAM_CHALLENGE"}
                    and rec.get("verdict") == "PASS"
                    and live_sem_sha_ok
                ):
                    fresh_semantic_by_ch.setdefault(ch, set()).add(in_sha)

            fid = rec.get("finding_id")
            ckey = rec.get("candidate_key")
            if fid:
                wkey = (ch, fid)
                warning_status[wkey] = rec
                if ckey and (ch, ckey) in warning_status:
                    warning_status[(ch, ckey)] = rec
                if (ch, fid) in blocking_keys:
                    blocking_findings.setdefault((ch, fid), []).append(rec)
            elif ckey:
                wkey = (ch, ckey)
                if act_st == "open" or wkey in warning_status:
                    warning_status[wkey] = rec
            elif act_st == "open":
                wkey = (ch, rec["operation_id"])
                warning_status[wkey] = rec

            if rec.get("blocking_level") in {"A", "B"} and not fid:
                violations.append(f"A51_BLOCKING_MISSING_FINDING_ID:ch={ch}:op={rec['operation_id']}")

            if rec.get("root_issue_id") and rec.get("candidate_key"):
                fix_loops.setdefault((ch, rec["root_issue_id"], rec["candidate_key"]), []).append(rec)

        if act == "FIX" and act_st == "applied_verified":
            applied_patches.append(rec)
            rsha = rec.get("readback_sha")
            if not isinstance(rsha, str) or not HEX64_RE.match(rsha):
                violations.append(f"A51_APPLIED_PATCH_MISSING_READBACK_SHA:op={rec['operation_id']}")

    # (2) Authority version parity & zero stale in releasable_chapters
    if bs.get("last_diffed_authority_version") != live_auth_ver:
        violations.append(
            f"A51_DIFF_MASTER_OUTDATED:last_diffed={bs.get('last_diffed_authority_version')}:live={live_auth_ver}"
        )

    any_spot_ch = False
    flagged_chs: set[int] = set()
    for (fch, _fid) in blocking_findings:
        flagged_chs.add(fch)
    for (wch, _wk), wrec in warning_status.items():
        if wrec.get("action_status") in {"open", "escalated"} or wrec.get("blocking_level") in {"A", "B"}:
            flagged_chs.add(wch)
    for rrec in records:
        rch = rrec.get("chapter_id")
        if is_strict_int(rch) and (
            rrec.get("blocking_level") in {"A", "B"}
            or (rrec.get("state") == "radar_done" and rrec.get("verdict") in {"FAIL", "BLOCKED", "HOLD"})
        ):
            flagged_chs.add(rch)

    for ch in active_chapters:
        ch_entry = chapters_map.get(str(ch))
        if not ch_entry:
            violations.append(f"A51_MISSING_CHAPTER_ENTRY:{ch}")
            continue
        ch_state = ch_entry["state"]
        ch_recorded_in_sha = ch_entry.get("input_sha256")
        if ch_state != "hold" and isinstance(pinned_raw0_sha, str) and ch_recorded_in_sha and ch_recorded_in_sha != pinned_raw0_sha:
            violations.append(f"A51_CHAPTER_INPUT_SHA_RAW0_MISMATCH:{ch}")
        ch_in_sha = pinned_raw0_sha if (isinstance(pinned_raw0_sha, str) and HEX64_RE.match(pinned_raw0_sha)) else ch_recorded_in_sha

        if ch_state == "hold":
            if ch in releasable_set:
                violations.append(f"A51_HOLD_CHAPTER_IN_RELEASABLE:{ch}")
            href = ch_entry.get("hold_receipt_ref")
            if not href or not vs.is_safe_relative_path(href):
                violations.append(f"A51_HOLD_MISSING_RECEIPT_REF:{ch}")
            else:
                hpath = resolve_real(batch_dir / href)
                if not is_within(hpath, batch_dir) or not hpath.is_file():
                    violations.append(f"A51_HOLD_RECEIPT_NOT_FOUND:{ch}:{href}")
                else:
                    try:
                        hdoc = read_json_file(hpath)
                    except NWUError:
                        hdoc = None
                    if (
                        not isinstance(hdoc, dict)
                        or hdoc.get("ceo_approved") is not True
                        or str(hdoc.get("novel_id", "")).casefold() != bs["novel_id"].casefold()
                        or str(hdoc.get("batch_id", "")).casefold() != bs["batch_id"].casefold()
                        or ch not in (hdoc.get("chapters") or [])
                    ):
                        violations.append(f"A51_HOLD_RECEIPT_INVALID:{ch}")
                    bound_fids = set((hdoc or {}).get("blocking_finding_ids") or [])
                    # Every unresolved Blocking finding on this held chapter MUST be bound in receipt
                    for (bch, bfid), recs in blocking_findings.items():
                        if bch == ch:
                            latest = recs[-1]
                            is_resolved = (
                                latest.get("review_mode") == "INDEPENDENT"
                                and latest.get("verdict") == "PASS"
                                and _chapter_unchanged_since_reader_sha(
                                    batch_dir,
                                    ch,
                                    latest.get("reader_readback_sha"),
                                    live_reader_sha,
                                    candidate_line=_extract_candidate_abs_line(latest, ch),
                                )
                            )
                            if not is_resolved and bfid not in bound_fids:
                                violations.append(f"A51_HOLD_RECEIPT_MISSING_BLOCKING_FINDING:{ch}:{bfid}")
            continue

        # Non-hold active chapter
        if ch in releasable_set:
            if ch_state == "stale":
                violations.append(f"A51_STALE_CHAPTER_IN_RELEASABLE:{ch}")
            elif ch_state == "patched":
                violations.append(f"A51_UNVERIFIED_PATCHED_CHAPTER:{ch}")
            elif ch_state == "spot_checked":
                if not spot_mode:
                    violations.append(f"A51_SPOT_CHECKED_DISALLOWED:{ch}")
                any_spot_ch = True
            elif ch_state != "verified":
                violations.append(f"A51_CHAPTER_NOT_VERIFIED:{ch}:{ch_state}")
            if ch_entry.get("reviewed_authority_version") != live_auth_ver:
                violations.append(
                    f"A51_CHAPTER_UNDIFFED_AUTHORITY:{ch}:rev={ch_entry.get('reviewed_authority_version')}:live={live_auth_ver}"
                )

        # (1) Must have radar_done for every chapter; semantic_reviewed required unless clean spot_checked in light_mode+flagged_only
        if not ch_in_sha or ch_in_sha not in radar_done_by_ch.get(ch, set()):
            violations.append(f"A51_MISSING_RADAR_DONE:{ch}")
        if not (spot_mode and ch in releasable_set and ch_state == "spot_checked"):
            if not ch_in_sha or ch_in_sha not in semantic_done_by_ch.get(ch, set()):
                violations.append(f"A51_MISSING_SEMANTIC_REVIEWED:{ch}")
        # If W3_DIRECT batch was flagged CONTAMINATED:
        # - Independent QA ON: require fresh non-translator INDEPENDENT PASS per releasable chapter.
        # - Independent QA OFF: require fresh non-translator W4 semantic_reviewed PASS per releasable chapter (never bypass).
        if is_w3_direct_batch and w3_contaminated and ch in releasable_set:
            if independent_qa_enabled:
                if not ch_in_sha or ch_in_sha not in clean_independent_by_ch.get(ch, set()):
                    violations.append(f"A51_W3_CONTAMINATED_MISSING_FRESH_INDEPENDENT_QA:{ch}")
            else:
                if not ch_in_sha or ch_in_sha not in fresh_semantic_by_ch.get(ch, set()):
                    violations.append(f"A51_W3_CONTAMINATED_REQUIRES_FRESH_W4:{ch}")

    # Opt-in Light QA (SPOT_CHECKED) floor + 100% flagged/watchlist enforcement
    is_spot_checked_batch = bool(any_spot_ch or bs.get("spot_checked"))
    audited_verified: list[int] = []
    if is_spot_checked_batch:
        if not spot_mode:
            violations.append("A51_SPOT_CHECKED_DISALLOWED:batch")
        else:
            verified_sem_chs: set[int] = set()
            for rch in releasable_set:
                ce = chapters_map.get(str(rch)) or {}
                c_sha = pinned_raw0_sha if (isinstance(pinned_raw0_sha, str) and HEX64_RE.match(pinned_raw0_sha)) else ce.get("input_sha256")
                if ce.get("state") == "verified" and c_sha and c_sha in semantic_done_by_ch.get(rch, set()):
                    verified_sem_chs.add(rch)
            raw_audited = bs.get("audited_chapters")
            if isinstance(raw_audited, list) and raw_audited:
                audited_set = {int(x) for x in raw_audited if is_strict_int(x)} & verified_sem_chs
            else:
                audited_set = set(verified_sem_chs)
            audited_verified = sorted(audited_set)
            min_sample = max(1, math.ceil(len(releasable_set) * 0.10)) if releasable_set else 0
            if len(audited_set) < min_sample:
                violations.append(f"A51_LIGHT_QA_SPOT_CHECK_FLOOR_UNMET:required={min_sample}:actual={len(audited_set)}")
            for fch in sorted(flagged_chs & releasable_set):
                if fch not in audited_set:
                    violations.append(f"A51_LIGHT_QA_FLAGGED_CHAPTER_UNAUDITED:{fch}")
            wl_items = bs.get("w4_watchlist") or []
            wl_terms: list[str] = []
            for wi in wl_items:
                if isinstance(wi, str) and wi.strip():
                    wl_terms.append(wi.strip())
                elif isinstance(wi, dict):
                    t_s = str(wi.get("term_cn") or wi.get("term_source") or wi.get("source") or wi.get("term") or "").strip()
                    if t_s:
                        wl_terms.append(t_s)
            if wl_terms:
                src_p = batch_dir / "SOURCE_CLEAN.txt"
                if not src_p.is_file():
                    violations.append("A51_LIGHT_QA_WATCHLIST_SOURCE_MISSING")
                else:
                    prof_a51 = load_novel_profile(workspace, novel_dir)
                    src_sl = {
                        sl.chapter_num: sl.raw_bytes.decode("utf-8", errors="strict")
                        for sl in parse_chapters_from_bytes(read_bytes_strict(src_p), prof_a51, mode="source")
                    }
                    for rch in sorted(releasable_set):
                        stxt = src_sl.get(rch)
                        if stxt is None:
                            violations.append(f"A51_LIGHT_QA_WATCHLIST_CHAPTER_MISSING:{rch}")
                            continue
                        for wt in wl_terms:
                            if wt in stxt and rch not in audited_set:
                                violations.append(f"A51_LIGHT_QA_WATCHLIST_CHAPTER_UNAUDITED:{rch}:{wt}")
    # Collect review_pkg_manifest.json scope metadata (used by Q1/Q2 adjudication & honest verification_level)
    neg_space_req_chs: set[int] = set()
    manifest_wave_chs: set[int] = set()
    has_legacy_qa2_manifest = bool(dual_scope_pairs or dual_scope_fids)
    for _mp in staging_manifests:
        try:
            _md = read_json_file(_mp)
            if isinstance(_md, dict):
                if is_strict_int(_md.get("expected_reviewers")) and int(_md["expected_reviewers"]) >= 2:
                    has_legacy_qa2_manifest = True
                _nsm = _md.get("negative_space_manifest")
                if isinstance(_nsm, dict) and isinstance(_nsm.get("chapters"), list):
                    for _nc in _nsm["chapters"]:
                        if is_strict_int(_nc) and int(_nc) in releasable_set:
                            neg_space_req_chs.add(int(_nc))
                _waves = _md.get("waves")
                if isinstance(_waves, list):
                    for _we in _waves:
                        if isinstance(_we, dict) and isinstance(_we.get("chapters"), list):
                            for _wc in _we["chapters"]:
                                if is_strict_int(_wc) and int(_wc) in releasable_set:
                                    manifest_wave_chs.add(int(_wc))
        except Exception:
            continue
    has_adjudicated_subjective_exception = False

    # Track adjudicated finding keys so QA 2's preserved FAIL record with action_status='open'
    # does not falsely trigger A51_OPEN_WARNING_UNRESOLVED once Q1 adjudication_receipt passes.
    adjudicated_finding_keys: set[tuple[int, str]] = set()
    verified_unresolved_keys: set[tuple[int, str]] = set()
    open_warning_deferred: list[tuple[int, str]] = []
    # (3) Zero open warnings in releasable_chapters lacking terminal status
    for (ch, wkey), latest in warning_status.items():
        if ch not in releasable_set:
            continue
        act_st = latest.get("action_status")
        if act_st in {"open", "escalated"}:
            open_warning_deferred.append((ch, wkey))
        elif act_st == "unresolved_receipted":
            ev = latest.get("evidence_ref")
            if not isinstance(ev, str) or not ev.strip() or not vs.is_safe_relative_path(ev):
                violations.append(f"A51_UNRESOLVED_MISSING_RECEIPT_FILE:{ch}:{wkey}")
            else:
                ev_path = resolve_real(batch_dir / ev)
                if not is_within(ev_path, batch_dir) or not ev_path.is_file():
                    violations.append(f"A51_UNRESOLVED_MISSING_RECEIPT_FILE:{ch}:{wkey}")
                else:
                    try:
                        ev_doc = read_json_file(ev_path)
                    except NWUError:
                        ev_doc = None
                    if not isinstance(ev_doc, dict) or ev_doc.get("ceo_approved") is not True:
                        violations.append(f"A51_UNRESOLVED_RECEIPT_INVALID:{ch}:{wkey}")
                    else:
                        ev_chs = ev_doc.get("chapters")
                        ch_ok = (ev_doc.get("chapter_id") == ch) or (isinstance(ev_chs, list) and ch in ev_chs)
                        ev_fids = ev_doc.get("finding_ids")
                        fid_ok = (
                            ev_doc.get("finding_id") == wkey
                            or ev_doc.get("warning_key") == wkey
                            or (isinstance(ev_fids, list) and wkey in ev_fids)
                        )
                        if not (ch_ok and fid_ok):
                            violations.append(f"A51_UNRESOLVED_RECEIPT_SCOPE_MISMATCH:{ch}:{wkey}")
                        else:
                            verified_unresolved_keys.add((ch, wkey))

    # (4) Every Blocking (A/B) finding on releasable_chapters must have order-independent per-session verification:
    # - At least 1 valid INDEPENDENT PASS bound to current candidate (review_package_sha256 + input_sha256 + live_reader_sha)
    # - ZERO unresolved FAIL/BLOCKED verdicts from ANY distinct reviewer session (INDEPENDENT or REDTEAM_CHALLENGE),
    #   regardless of log order (R1_FAIL->R2_PASS and R2_PASS->R1_FAIL both block), unless resolved by a strict Q1
    #   CEO-approved adjudication_receipt that simultaneously preserves QA 1 INDEPENDENT PASS on live_reader_sha.
    # - Optional review_pkg_manifest.json expected_reviewers / dual_review_scope requires distinct session_ids.
    adjudicated_findings: list[dict[str, Any]] = []

    def _validate_single_indep_pass_rec(
        ch_n: int,
        fid_s: str,
        ch_in_s: Any,
        cand_rec: dict[str, Any],
    ) -> tuple[bool, list[str], list[Path], bool]:
        rec_viols: list[str] = []
        manifest_candidates: list[Path] = []
        evidence_session_bound = False
        c_sess = str(cand_rec.get("session_id") or "").strip()
        if is_w3_direct_batch and c_sess in w3_translator_sessions:
            rec_viols.append(f"A51_BLOCKING_CONTAMINATED_TRANSLATOR_SESSION:{ch_n}:{fid_s}:{c_sess}")
        pkg_sha = cand_rec.get("review_package_sha256")
        if not isinstance(pkg_sha, str) or not HEX64_RE.match(pkg_sha):
            rec_viols.append(f"A51_BLOCKING_MISSING_REVIEW_PKG_SHA:{ch_n}:{fid_s}")
        else:
            ev_ref = cand_rec.get("evidence_ref")
            if not isinstance(ev_ref, str) or not ev_ref.strip() or not vs.is_safe_relative_path(ev_ref):
                rec_viols.append(f"A51_BLOCKING_MISSING_REVIEW_PKG_FILE:{ch_n}:{fid_s}")
            else:
                ev_path = resolve_real(batch_dir / ev_ref)
                if not is_within(ev_path, batch_dir) or not ev_path.is_file():
                    rec_viols.append(f"A51_BLOCKING_REVIEW_PKG_NOT_FOUND:{ch_n}:{fid_s}:{ev_ref}")
                elif sha256_file(ev_path) != pkg_sha:
                    rec_viols.append(f"A51_BLOCKING_REVIEW_PKG_SHA_MISMATCH:{ch_n}:{fid_s}")
                else:
                    sibling_mf = ev_path.parent / "review_pkg_manifest.json"
                    if sibling_mf.exists() or sibling_mf.is_symlink():
                        if sibling_mf.is_symlink() or not sibling_mf.is_file() or not is_within(resolve_real(sibling_mf), batch_dir):
                            rec_viols.append(f"A51_REVIEW_PKG_MANIFEST_INVALID:{ch_n}:{fid_s}")
                        else:
                            manifest_candidates.append(resolve_real(sibling_mf))
                    pkg_recs: list[dict[str, Any]] = []
                    pkg_ok = True
                    try:
                        pkg_txt = read_utf8_strict(ev_path)
                        stripped_pkg = pkg_txt.strip()
                        if stripped_pkg.startswith("["):
                            parsed_pkg = strict_json_loads(stripped_pkg)
                            if isinstance(parsed_pkg, list) and all(isinstance(x, dict) for x in parsed_pkg):
                                pkg_recs = parsed_pkg
                            else:
                                pkg_ok = False
                        elif stripped_pkg.startswith("{") and "\n" not in stripped_pkg:
                            parsed_pkg = strict_json_loads(stripped_pkg)
                            if isinstance(parsed_pkg, dict):
                                pkg_recs = [parsed_pkg]
                            else:
                                pkg_ok = False
                        else:
                            for pln in stripped_pkg.splitlines():
                                if pln.strip():
                                    item_p = strict_json_loads(pln)
                                    if not isinstance(item_p, dict):
                                        pkg_ok = False
                                        break
                                    pkg_recs.append(item_p)
                    except (NWUError, json.JSONDecodeError, ValueError):
                        pkg_ok = False
                    rec_rsha = cand_rec.get("reader_readback_sha")
                    if not pkg_ok:
                        rec_viols.append(f"A51_BLOCKING_REVIEW_PKG_CONTENT_MISMATCH:{ch_n}:{fid_s}")
                    else:
                        matched_pkg = [d for d in pkg_recs if d.get("finding_id") == fid_s]
                        has_contam = any(
                            d.get("verdict") == "BLIND_CONTEXT_CONTAMINATED"
                            or (
                                is_w3_direct_batch
                                and d.get("review_mode") == "INDEPENDENT"
                                and str(d.get("session_id") or "").strip() in w3_translator_sessions
                            )
                            for d in matched_pkg
                        )
                        cand_pkg = [
                            d for d in matched_pkg
                            if d.get("input_sha256") == ch_in_s
                            and d.get("reader_readback_sha") == rec_rsha
                            and (not c_sess or not str(d.get("session_id") or "").strip() or str(d.get("session_id") or "").strip() == c_sess)
                        ]
                        latest_pkg = cand_pkg[-1] if cand_pkg else None
                        if latest_pkg and "review_pkg_manifest_ref" in latest_pkg and latest_pkg.get("review_pkg_manifest_ref") is not None:
                            raw_mref = latest_pkg.get("review_pkg_manifest_ref")
                            mref = raw_mref.strip() if isinstance(raw_mref, str) else ""
                            if not mref or not vs.is_safe_relative_path(mref):
                                rec_viols.append(f"A51_REVIEW_PKG_MANIFEST_INVALID:{ch_n}:{fid_s}")
                            else:
                                mp_raw = batch_dir / mref
                                mp = resolve_real(mp_raw)
                                if mp_raw.is_symlink() or not is_within(mp, batch_dir) or not mp.is_file():
                                    rec_viols.append(f"A51_REVIEW_PKG_MANIFEST_INVALID:{ch_n}:{fid_s}")
                                else:
                                    msha = latest_pkg.get("review_pkg_manifest_sha256")
                                    if msha is not None and (not isinstance(msha, str) or not HEX64_RE.match(msha) or sha256_file(mp) != msha):
                                        rec_viols.append(f"A51_REVIEW_PKG_MANIFEST_INVALID:{ch_n}:{fid_s}")
                                    else:
                                        manifest_candidates.append(mp)
                        pkg_sess = str(latest_pkg.get("session_id") or "").strip() if latest_pkg else ""
                        evidence_session_bound = bool(c_sess and pkg_sess and pkg_sess == c_sess)
                        session_ok = (
                            (bool(c_sess) and pkg_sess == c_sess)
                            if ((is_w3_direct_batch and w3_contaminated) or pkg_sess)
                            else bool(c_sess)
                        )
                        has_effective_pass = (
                            latest_pkg is not None
                            and latest_pkg.get("verdict") == "PASS"
                            and latest_pkg.get("review_mode") == "INDEPENDENT"
                            and latest_pkg.get("input_sha256") == ch_in_s
                            and latest_pkg.get("reader_readback_sha") == rec_rsha
                            and session_ok
                        )
                        if not has_effective_pass or has_contam:
                            rec_viols.append(f"A51_BLOCKING_REVIEW_PKG_CONTENT_MISMATCH:{ch_n}:{fid_s}")
        if cand_rec.get("input_sha256") != ch_in_s:
            rec_viols.append(f"A51_BLOCKING_STALE_INPUT_SHA:{ch_n}:{fid_s}")
        if not _chapter_unchanged_since_reader_sha(
            batch_dir,
            ch_n,
            cand_rec.get("reader_readback_sha"),
            live_reader_sha,
            candidate_line=_extract_candidate_abs_line(cand_rec, ch_n),
        ):
            rec_viols.append(f"A51_BLOCKING_STALE_READER_SHA:{ch_n}:{fid_s}")
        return (len(rec_viols) == 0), rec_viols, manifest_candidates, evidence_session_bound

    _Q2_ALLOWED_SUBJECTIVE_CATEGORIES = {"CANON_OR_STYLE_JUDGMENT", "SOURCE_AUTHOR_TYPO"}
    _Q2_OBJECTIVE_DEFECT_MARKERS = {
        "untranslated", "leftover_han", "leftover_source_script", "corrupted_text",
        "missing_chapter", "wrong_number", "dropped_paragraph", "broken_formatting", "objective_defect",
    }

    def _verify_q1_adjudication_receipt(
        ch_n: int,
        fid_s: str,
        receipt_refs: list[str],
        failing_sessions: set[str],
        passing_indep_sessions: set[str],
        orig_finding_recs: list[dict[str, Any]] | None = None,
    ) -> tuple[bool, str | None, dict[str, Any] | None]:
        last_err: str | None = None
        for rref in reversed(receipt_refs):
            if not isinstance(rref, str) or not rref.strip() or not vs.is_safe_relative_path(rref):
                last_err = f"A51_ADJUDICATION_RECEIPT_INVALID:{ch_n}:{fid_s}:bad_path"
                continue
            rpath = resolve_real(batch_dir / rref)
            if not is_within(rpath, batch_dir) or not rpath.is_file() or rpath.is_symlink():
                last_err = f"A51_ADJUDICATION_RECEIPT_NOT_FOUND:{ch_n}:{fid_s}:{rref}"
                continue
            try:
                rdoc = read_json_file(rpath)
            except NWUError:
                last_err = f"A51_ADJUDICATION_RECEIPT_INVALID:{ch_n}:{fid_s}:parse_error"
                continue
            if not isinstance(rdoc, dict):
                last_err = f"A51_ADJUDICATION_RECEIPT_INVALID:{ch_n}:{fid_s}:not_object"
                continue
            disp_raw = rdoc.get("disputing_sessions")
            disp_set = {str(s).strip() for s in disp_raw if isinstance(s, str) and s.strip()} if isinstance(disp_raw, list) else set()
            ev_sum = rdoc.get("primary_evidence_summary")
            dec_basis = rdoc.get("decision_basis")
            # Astra P1-4: Cross-check original FAIL ledger records for objective defects BEFORE choosing Q1 vs Q2
            for frec in (orig_finding_recs or []):
                if str(frec.get("verdict") or "") in {"FAIL", "BLOCKED"}:
                    ftags = {
                        str(frec.get(k) or "").strip().lower()
                        for k in ("category", "issue_type", "root_issue_id", "defect_class", "dispute_category")
                        if frec.get(k)
                    }
                    if ftags & _Q2_OBJECTIVE_DEFECT_MARKERS:
                        last_err = f"A51_ADJUDICATION_OBJECTIVE_DEFECT_FORBIDDEN:{ch_n}:{fid_s}:ledger_objective_defect"
                        break
            else:
                # P1-2 + Astra P1-4: Legacy Q1 branch requires verified dual-review scope (or 2+ distinct live sessions
                # with a live INDEPENDENT PASS); single-QA receipts must always satisfy the strict Q2 firewall.
                is_legacy_dual_dispute = (
                    (has_legacy_qa2_manifest or (len(disp_set) >= 2 and bool(passing_indep_sessions & disp_set)))
                    and bool(passing_indep_sessions)
                    and rdoc.get("receipt_kind") != "single_qa_adjudication_receipt"
                    and "dispute_category" not in rdoc
                )
                is_single_qa_receipt = not is_legacy_dual_dispute
                if is_single_qa_receipt:
                    raw_cat = str(rdoc.get("dispute_category") or "").strip()
                    if not raw_cat and rdoc.get("receipt_kind") != "single_qa_adjudication_receipt" and not passing_indep_sessions:
                        last_err = f"A51_ADJUDICATION_MISSING_INDEPENDENT_PASS:{ch_n}:{fid_s}"
                        continue
                    if rdoc.get("receipt_kind") != "single_qa_adjudication_receipt":
                        last_err = f"A51_ADJUDICATION_RECEIPT_INVALID:{ch_n}:{fid_s}:invalid_receipt_kind"
                        continue
                    if raw_cat == "OBJECTIVE_DEFECT" or raw_cat not in _Q2_ALLOWED_SUBJECTIVE_CATEGORIES:
                        last_err = f"A51_ADJUDICATION_OBJECTIVE_DEFECT_FORBIDDEN:{ch_n}:{fid_s}:{raw_cat or 'missing'}"
                        continue
                    rounds = rdoc.get("counter_evidence_rounds")
                    if not is_strict_int(rounds) or not (1 <= int(rounds) <= 2):
                        last_err = f"A51_ADJUDICATION_RECEIPT_INVALID:{ch_n}:{fid_s}:invalid_counter_evidence_rounds"
                        continue
                    valid_single = (
                        rdoc.get("ceo_approved") is True
                        and str(rdoc.get("novel_id", "")).casefold() == bs["novel_id"].casefold()
                        and str(rdoc.get("batch_id", "")).casefold() == bs["batch_id"].casefold()
                        and is_strict_int(rdoc.get("chapter_id")) and rdoc.get("chapter_id") == ch_n
                        and rdoc.get("finding_id") == fid_s
                        and rdoc.get("live_reader_sha") == live_reader_sha
                        and isinstance(ev_sum, str) and len(ev_sum.strip()) >= 10
                        and isinstance(dec_basis, str) and bool(dec_basis.strip())
                        and len(disp_set) >= 1
                        and failing_sessions.issubset(disp_set)
                    )
                    if valid_single:
                        return True, None, {
                            "chapter_id": ch_n,
                            "finding_id": fid_s,
                            "receipt_ref": rref,
                            "receipt_kind": "single_qa_adjudication_receipt",
                            "dispute_category": raw_cat,
                            "counter_evidence_rounds": int(rounds),
                            "adjudicated_subjective_exception": True,
                            "failing_sessions": sorted(failing_sessions),
                            "passing_independent_sessions": sorted(passing_indep_sessions),
                            "live_reader_sha": live_reader_sha,
                        }
                    last_err = f"A51_ADJUDICATION_RECEIPT_INVALID:{ch_n}:{fid_s}:field_or_scope_mismatch"
                    continue
                if not passing_indep_sessions:
                    return False, f"A51_ADJUDICATION_MISSING_INDEPENDENT_PASS:{ch_n}:{fid_s}", None
                valid_fields = (
                    rdoc.get("ceo_approved") is True
                    and str(rdoc.get("novel_id", "")).casefold() == bs["novel_id"].casefold()
                    and str(rdoc.get("batch_id", "")).casefold() == bs["batch_id"].casefold()
                    and is_strict_int(rdoc.get("chapter_id")) and rdoc.get("chapter_id") == ch_n
                    and rdoc.get("finding_id") == fid_s
                    and rdoc.get("live_reader_sha") == live_reader_sha
                    and isinstance(ev_sum, str) and len(ev_sum.strip()) >= 10
                    and isinstance(dec_basis, str) and bool(dec_basis.strip())
                    and len(disp_set) >= 2
                    and failing_sessions.issubset(disp_set)
                    and bool(passing_indep_sessions & disp_set)
                )
                if valid_fields:
                    return True, None, {
                        "chapter_id": ch_n,
                        "finding_id": fid_s,
                        "receipt_ref": rref,
                        "failing_sessions": sorted(failing_sessions),
                        "passing_independent_sessions": sorted(passing_indep_sessions),
                        "live_reader_sha": live_reader_sha,
                    }
                last_err = f"A51_ADJUDICATION_RECEIPT_INVALID:{ch_n}:{fid_s}:field_or_scope_mismatch"
            continue
        return False, last_err, None

    def _validate_manifest_qa2_waves(mp: Path, mdoc: dict[str, Any], ch_n: int, fid_s: str) -> list[str]:
        errs: list[str] = []
        scope = mdoc.get("dual_review_scope")
        is_v2 = (isinstance(scope, dict) and is_strict_int(scope.get("scope_version")) and int(scope["scope_version"]) >= 2) or ("qa2_waves" in mdoc)
        if not is_v2:
            return errs
        q_waves = mdoc.get("qa2_waves")
        if scope is not None and not isinstance(scope, dict):
            return [f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:dual_review_scope_not_object"]
        scope_fids: set[str] = set()
        if isinstance(scope, dict):
            if "finding_ids" in scope:
                raw_sf = scope.get("finding_ids")
                if not isinstance(raw_sf, list) or any(not isinstance(x, str) or not x.strip() for x in raw_sf):
                    return [f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:invalid_finding_ids"]
                scope_fids = {x.strip() for x in raw_sf}
            if "chapters" in scope:
                raw_sc = scope.get("chapters")
                if not isinstance(raw_sc, list) or any(not is_strict_int(xc) for xc in raw_sc):
                    return [f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:invalid_chapters"]
        if not isinstance(q_waves, list):
            return [f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:qa2_waves_not_list"]
        if scope_fids and not q_waves:
            return [f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:empty_qa2_waves_for_nonempty_scope"]
        covered_fids: set[str] = set()
        for w_idx, w in enumerate(q_waves):
            if not isinstance(w, dict):
                errs.append(f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:entry_{w_idx}_not_object")
                continue
            w_sha = str(w.get("review_package_sha256") or w.get("sha256") or "").strip().lower()
            w_rel = str(w.get("relpath") or "").strip()
            if not HEX64_RE.fullmatch(w_sha):
                errs.append(f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:entry_{w_idx}_bad_sha")
                continue
            if not w_rel or not vs.is_safe_relative_path(w_rel):
                errs.append(f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:entry_{w_idx}_unsafe_relpath")
                continue
            try:
                wp = assert_no_junction_escape(mp.parent / w_rel.replace("\\", "/"), batch_dir)
            except NWUError:
                errs.append(f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:entry_{w_idx}_path_escape")
                continue
            if not wp.is_file() or sha256_file(wp) != w_sha:
                errs.append(f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:entry_{w_idx}_sha_or_file_mismatch")
                continue
            try:
                raw_txt = read_utf8_strict(wp)
                for ln in raw_txt.splitlines():
                    if not ln.strip():
                        continue
                    it = strict_json_loads(ln)
                    if not isinstance(it, dict):
                        errs.append(f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:entry_{w_idx}_bad_item")
                        continue
                    it_fid = str(it.get("finding_id") or it.get("item_id") or it.get("id") or "").strip()
                    if it_fid:
                        covered_fids.add(it_fid)
            except Exception:
                errs.append(f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:entry_{w_idx}_unparseable")
        if scope_fids and not scope_fids.issubset(covered_fids):
            errs.append(f"A51_QA2_WAVES_INVALID:{ch_n}:{fid_s}:missing_scope_fids_in_qa2_packs")
        return errs

    def _expected_reviewers_for_finding(ch_n: int, fid_s: str, mf_paths: list[Path]) -> tuple[int, bool, list[str]]:
        req_count = 1
        require_p2a = False
        mf_viols: list[str] = []
        seen_mf: set[Path] = set()
        for mp in list(mf_paths) + list(staging_manifests):
            if mp in seen_mf:
                continue
            seen_mf.add(mp)
            try:
                mdoc = read_json_file(mp)
            except NWUError:
                mf_viols.append(f"A51_REVIEW_PKG_MANIFEST_INVALID:{ch_n}:{fid_s}")
                continue
            if not isinstance(mdoc, dict):
                mf_viols.append(f"A51_REVIEW_PKG_MANIFEST_INVALID:{ch_n}:{fid_s}")
                continue
            mf_viols.extend(_validate_manifest_qa2_waves(mp, mdoc, ch_n, fid_s))
            if "expected_reviewers" in mdoc and mdoc["expected_reviewers"] is not None:
                exp_r = mdoc.get("expected_reviewers")
                if not is_strict_int(exp_r) or exp_r < 1:
                    mf_viols.append(f"A51_REVIEW_PKG_MANIFEST_INVALID:{ch_n}:{fid_s}")
                    continue
            else:
                exp_r = 1
            if exp_r < 2:
                continue
            scope = mdoc.get("dual_review_scope")
            in_scope = False
            scope_p2a = bool(mdoc.get("require_phase2a_independent", False))
            if scope is None or scope == "all":
                in_scope = True
            elif isinstance(scope, dict):
                scope_p2a = scope_p2a or bool(scope.get("require_phase2a_independent", False))
                s_fids = scope.get("finding_ids")
                s_chs = scope.get("chapters")
                scope_v = scope.get("scope_version", 1)
                explicit_empty_ok = bool(scope.get("explicit_empty_ok", False)) or (
                    is_strict_int(scope_v) and scope_v >= 2
                )
                if isinstance(s_fids, list):
                    if fid_s in s_fids:
                        in_scope = True
                    elif not explicit_empty_ok and isinstance(s_chs, list) and ch_n in s_chs and not s_fids:
                        in_scope = True
                elif isinstance(s_chs, list) and ch_n in s_chs:
                    in_scope = True
            else:
                mf_viols.append(f"A51_REVIEW_PKG_MANIFEST_INVALID:{ch_n}:{fid_s}")
                continue
            if in_scope:
                if exp_r > req_count:
                    req_count = exp_r
                if scope_p2a:
                    require_p2a = True
        return req_count, require_p2a, mf_viols

    def _indep_fail_is_evidence_bound(ch_n: int, fid_s: str, ch_in_s: str | None, cand_rec: dict[str, Any]) -> bool:
        c_sess = str(cand_rec.get("session_id") or "").strip()
        ev_ref = cand_rec.get("evidence_ref")
        if not c_sess or c_sess == "__ANON__" or not isinstance(ev_ref, str) or not ev_ref.strip() or not vs.is_safe_relative_path(ev_ref):
            return False
        try:
            ev_path = assert_no_junction_escape(batch_dir / ev_ref.strip().replace("\\", "/"), batch_dir)
        except NWUError:
            return False
        if not ev_path.is_file():
            return False
        pkg_sha = cand_rec.get("review_package_sha256")
        if isinstance(pkg_sha, str) and pkg_sha.strip():
            if not HEX64_RE.match(pkg_sha.strip()) or sha256_file(ev_path) != pkg_sha.strip():
                return False
        try:
            raw_txt = read_utf8_strict(ev_path).strip()
            ev_items: list[dict[str, Any]] = []
            if raw_txt.startswith("["):
                parsed = strict_json_loads(raw_txt)
                if isinstance(parsed, list):
                    ev_items = [x for x in parsed if isinstance(x, dict)]
            elif raw_txt.startswith("{") and "\n" not in raw_txt:
                parsed = strict_json_loads(raw_txt)
                if isinstance(parsed, dict):
                    ev_items = [parsed]
            else:
                for pln in raw_txt.splitlines():
                    if pln.strip():
                        obj = strict_json_loads(pln)
                        if isinstance(obj, dict):
                            ev_items.append(obj)
        except Exception:
            return False
        rec_rsha = cand_rec.get("reader_readback_sha")
        for d in ev_items:
            if d.get("finding_id") != fid_s:
                continue
            if str(d.get("session_id") or "").strip() != c_sess:
                continue
            if d.get("review_mode") != "INDEPENDENT":
                continue
            if str(d.get("verdict") or "") not in {"FAIL", "BLOCKED"}:
                continue
            if ch_in_s and d.get("input_sha256") is not None and d.get("input_sha256") != ch_in_s:
                continue
            if rec_rsha and d.get("reader_readback_sha") is not None and d.get("reader_readback_sha") != rec_rsha:
                continue
            return True
        return False

    for (ch, fid), recs in blocking_findings.items():
        if ch not in releasable_set:
            continue
        if not recs:
            violations.append(f"A51_BLOCKING_NOT_INDEPENDENT_PASS:{ch}:{fid}:missing_ledger")
            continue
        ch_in_sha = (
            pinned_raw0_sha
            if (isinstance(pinned_raw0_sha, str) and HEX64_RE.match(pinned_raw0_sha))
            else chapters_map.get(str(ch), {}).get("input_sha256")
        )
        # Check for forbidden substitution attempts on closing/verified records
        # (When independent_qa_enabled=False, SELF_REVIEW is allowed as Main-only verification,
        #  while BLIND_VI_READER and REDTEAM_CHALLENGE substitution remain strictly forbidden!)
        forbidden_sub_modes = {"BLIND_VI_READER"} if not independent_qa_enabled else {"SELF_REVIEW", "BLIND_VI_READER"}
        for r in recs:
            if r.get("review_mode") in forbidden_sub_modes and (
                r.get("verdict") == "PASS" or r.get("state") == "verified" or r.get("action_status") in {"applied_verified", "kept"}
            ):
                violations.append(f"A51_BLOCKING_SUBSTITUTION_FORBIDDEN:{ch}:{fid}:{r.get('review_mode')}")
            elif r.get("review_mode") == "REDTEAM_CHALLENGE" and (
                r.get("state") == "verified" or r.get("action_status") in {"applied_verified", "kept"}
            ):
                violations.append(f"A51_BLOCKING_SUBSTITUTION_FORBIDDEN:{ch}:{fid}:REDTEAM_CHALLENGE")

        # Group reviewer records per session_id AND separately by mode (INDEPENDENT vs REDTEAM_CHALLENGE)
        # so Phase 2b REDTEAM_CHALLENGE never overwrites Phase 2a INDEPENDENT PASS or clears an INDEPENDENT FAIL.
        per_sess_indep: dict[str, list[dict[str, Any]]] = {}
        per_sess_redteam: dict[str, list[dict[str, Any]]] = {}
        adj_refs: list[str] = []
        for r in recs:
            aref = r.get("adjudication_receipt_ref")
            if isinstance(aref, str) and aref.strip():
                adj_refs.append(aref.strip())
            rm = r.get("review_mode")
            if rm in {"INDEPENDENT", "REDTEAM_CHALLENGE"} and str(r.get("verdict") or "") not in {"", "N/A"}:
                rsess = str(r.get("session_id") or "").strip() or "__ANON__"
                if rm == "INDEPENDENT":
                    per_sess_indep.setdefault(rsess, []).append(r)
                else:
                    per_sess_redteam.setdefault(rsess, []).append(r)

        passing_indep_sessions: set[str] = set()
        passing_indep_bound_sessions: set[str] = set()
        passing_indep_live_sessions: set[str] = set()
        failing_sessions: set[str] = set()
        indep_failing_bound_sessions: set[str] = set()
        pass_candidate_viols: list[str] = []
        mf_paths: list[Path] = []

        for rsess in sorted(set(per_sess_indep) | set(per_sess_redteam)):
            if is_w3_direct_batch and rsess in w3_translator_sessions:
                violations.append(f"A51_BLOCKING_CONTAMINATED_TRANSLATOR_SESSION:{ch}:{fid}:{rsess}")
                failing_sessions.add(rsess)
                continue
            indep_list = per_sess_indep.get(rsess) or []
            if indep_list:
                i_latest = indep_list[-1]
                i_verdict = str(i_latest.get("verdict") or "")
                if i_verdict in {"FAIL", "BLOCKED"}:
                    failing_sessions.add(rsess)
                    if _indep_fail_is_evidence_bound(ch, fid, ch_in_sha, i_latest):
                        indep_failing_bound_sessions.add(rsess)
                elif i_verdict == "PASS":
                    ok_p, p_viols, p_mfs, ev_sess_bound = _validate_single_indep_pass_rec(ch, fid, ch_in_sha, i_latest)
                    mf_paths.extend(p_mfs)
                    if ok_p and rsess != "__ANON__":
                        passing_indep_sessions.add(rsess)
                        if ev_sess_bound:
                            passing_indep_bound_sessions.add(rsess)
                        if i_latest.get("reader_readback_sha") == live_reader_sha:
                            passing_indep_live_sessions.add(rsess)
                    else:
                        pass_candidate_viols.extend(p_viols)
            rt_list = per_sess_redteam.get(rsess) or []
            if rt_list:
                rt_latest = rt_list[-1]
                rt_verdict = str(rt_latest.get("verdict") or "")
                if rt_verdict in {"FAIL", "BLOCKED"}:
                    failing_sessions.add(rsess)
                # Note: REDTEAM_CHALLENGE with verdict=='PASS' (withdrawn challenge) only closes
                # REDTEAM_CHALLENGE for that session; it never clears an INDEPENDENT FAIL or grants PASS.

        # Any session with an active FAIL/BLOCKED (in either mode) cannot simultaneously count as passing
        passing_indep_sessions -= failing_sessions
        passing_indep_bound_sessions -= failing_sessions
        passing_indep_live_sessions -= failing_sessions

        adjudicated_fail_sessions: set[str] = set()
        if not passing_indep_sessions:
            # Anti-waiver + Q2 single-QA subjective exception:
            # Even in independent_qa=OFF mode, an unresolved INDEPENDENT FAIL can NEVER be silently cleared;
            # it requires either a new INDEPENDENT PASS or a valid Q2 CEO-signed subjective adjudication receipt.
            if failing_sessions and adj_refs:
                adj_ok, adj_err, adj_info = _verify_q1_adjudication_receipt(
                    ch, fid, adj_refs, failing_sessions, passing_indep_live_sessions, orig_finding_recs=recs
                )
                if adj_ok and adj_info is not None and adj_info.get("adjudicated_subjective_exception") is True:
                    adjudicated_findings.append(adj_info)
                    adjudicated_finding_keys.add((ch, fid))
                    adjudicated_fail_sessions.update(failing_sessions)
                    has_adjudicated_subjective_exception = True
                    # Astra P1-6: Do NOT bypass _expected_reviewers_for_finding check after Q2 adjudication!
                else:
                    violations.append(adj_err or f"A51_ADJUDICATION_MISSING_INDEPENDENT_PASS:{ch}:{fid}")
                    continue
            elif not independent_qa_enabled:
                if failing_sessions:
                    violations.append(
                        f"A51_UNRESOLVED_INDEPENDENT_QA_FAIL:{ch}:{fid}:failing={','.join(sorted(failing_sessions))}"
                    )
                    continue
                # P1-3: Verify Main/SELF_REVIEW resolved the blocking finding on live SHA from a non-translator session
                has_main_resolution = False
                for r in reversed(recs):
                    rs_m = str(r.get("session_id") or "").strip()
                    if is_w3_direct_batch and (not rs_m or rs_m in w3_translator_sessions):
                        continue
                    if (
                        r.get("review_mode") in {"SELF_REVIEW", "N/A"}
                        and r.get("action_status") in {"applied_verified", "kept", "unresolved_receipted"}
                        and r.get("verdict") == "PASS"
                        and r.get("input_sha256") == ch_in_sha
                    ):
                        r_rsha = r.get("reader_readback_sha") or r.get("readback_sha")
                        if r_rsha and _chapter_unchanged_since_reader_sha(
                            batch_dir, ch, r_rsha, live_reader_sha, candidate_line=_extract_candidate_abs_line(r, ch)
                        ):
                            if r.get("action_status") != "unresolved_receipted" or (ch, fid) in verified_unresolved_keys:
                                has_main_resolution = True
                                break
                if not has_main_resolution:
                    violations.append(f"A51_BLOCKING_MAIN_RESOLUTION_REQUIRED:{ch}:{fid}")
                continue
            else:
                if pass_candidate_viols:
                    violations.extend(pass_candidate_viols)
                else:
                    latest = recs[-1]
                    violations.append(
                        f"A51_BLOCKING_NOT_INDEPENDENT_PASS:{ch}:{fid}:mode={latest.get('review_mode')}:verdict={latest.get('verdict')}"
                    )
                if failing_sessions and adj_refs:
                    violations.append(f"A51_ADJUDICATION_MISSING_INDEPENDENT_PASS:{ch}:{fid}")
                continue
        elif failing_sessions:
            if adj_refs:
                adj_ok, adj_err, adj_info = _verify_q1_adjudication_receipt(
                    ch, fid, adj_refs, failing_sessions, passing_indep_live_sessions, orig_finding_recs=recs
                )
                if adj_ok and adj_info is not None:
                    adjudicated_findings.append(adj_info)
                    adjudicated_finding_keys.add((ch, fid))
                    adjudicated_fail_sessions.update(failing_sessions)
                    if adj_info.get("adjudicated_subjective_exception") is True:
                        has_adjudicated_subjective_exception = True
                else:
                    violations.append(adj_err or f"A51_BLOCKING_SESSION_DISAGREEMENT:{ch}:{fid}")
            else:
                violations.append(
                    f"A51_BLOCKING_SESSION_DISAGREEMENT:{ch}:{fid}:failing={','.join(sorted(failing_sessions))}"
                )

        req_reviewers, require_p2a, mf_viols = _expected_reviewers_for_finding(ch, fid, mf_paths)
        violations.extend(mf_viols)
        # For distinct multi-reviewer credit (req_reviewers >= 2), require evidence-bound session_id.
        # When require_p2a is True, ONLY sessions with a Phase 2a INDEPENDENT receipt count (never REDTEAM_CHALLENGE-only).
        credited_passing = passing_indep_bound_sessions if req_reviewers >= 2 else passing_indep_sessions
        # Astra R2 P1-4: Whenever req_reviewers >= 2 (even with require_p2a=False), require evidence-bound sessions
        credited_adj = (adjudicated_fail_sessions & indep_failing_bound_sessions) if (require_p2a or req_reviewers >= 2) else adjudicated_fail_sessions
        distinct_covered = credited_passing | credited_adj
        if len(distinct_covered) < req_reviewers:
            violations.append(
                f"A51_INSUFFICIENT_DISTINCT_REVIEWERS:{ch}:{fid}:required={req_reviewers}:actual={len(distinct_covered)}"
            )

    has_adjudicated_subjective_exception = has_adjudicated_subjective_exception or any(
        a.get("adjudicated_subjective_exception") is True for a in adjudicated_findings
    )
    # A51 Evidence Integrity: Only grant INDEPENDENT_VERIFIED when verified, SHA-bound reviewer verdict
    # artifacts back live-SHA non-translator/non-SELF_REVIEW INDEPENDENT PASS records covering the actual
    # required independent scope (never vacuous when negative_space_manifest is empty; manifest alone != verdict).
    self_review_sessions: set[str] = {
        str(_sr.get("session_id") or "").strip()
        for _sr in records
        if _sr.get("review_mode") == "SELF_REVIEW" and str(_sr.get("session_id") or "").strip()
    }
    _ev_artifact_cache: dict[tuple[str, str], list[dict[str, Any]] | None] = {}

    def _load_verified_indep_artifact(ev_ref_val: Any, pkg_sha_val: Any) -> list[dict[str, Any]] | None:
        if not isinstance(pkg_sha_val, str) or not HEX64_RE.match(pkg_sha_val):
            return None
        if not isinstance(ev_ref_val, str) or not ev_ref_val.strip() or not vs.is_safe_relative_path(ev_ref_val):
            return None
        cache_key = (ev_ref_val.strip(), pkg_sha_val)
        if cache_key in _ev_artifact_cache:
            return _ev_artifact_cache[cache_key]
        raw_p = batch_dir / ev_ref_val.strip()
        ev_p = resolve_real(raw_p)
        if (
            raw_p.is_symlink()
            or not is_within(ev_p, batch_dir)
            or not ev_p.is_file()
            or ev_p.name == "review_pkg_manifest.json"

        ):
            _ev_artifact_cache[cache_key] = None
            return None
        parsed_rows: list[dict[str, Any]] = []
        try:
            raw_result = ev_p.read_bytes()
            if sha256_bytes(raw_result) != pkg_sha_val:
                return None
            stripped_a = raw_result.decode("utf-8-sig").strip()
            if not stripped_a:
                _ev_artifact_cache[cache_key] = None
                return None
            if stripped_a.startswith("["):
                arr_a = strict_json_loads(stripped_a)
                if not isinstance(arr_a, list) or not all(isinstance(x, dict) for x in arr_a):
                    _ev_artifact_cache[cache_key] = None
                    return None
                parsed_rows = arr_a
            elif stripped_a.startswith("{") and "\n" not in stripped_a:
                obj_a = strict_json_loads(stripped_a)
                if not isinstance(obj_a, dict):
                    _ev_artifact_cache[cache_key] = None
                    return None
                parsed_rows = [obj_a]
            else:
                for ln_a in stripped_a.splitlines():
                    if ln_a.strip():
                        it_a = strict_json_loads(ln_a)
                        if not isinstance(it_a, dict):
                            _ev_artifact_cache[cache_key] = None
                            return None
                        parsed_rows.append(it_a)
        except (NWUError, json.JSONDecodeError, ValueError):
            _ev_artifact_cache[cache_key] = None
            return None
        _ev_artifact_cache[cache_key] = parsed_rows if parsed_rows else None
        return _ev_artifact_cache[cache_key]

    verified_findings: set[tuple[int, str]] = set()
    verified_indep_pass_chs: set[int] = set()
    unverified_indep_pass_ops: list[str] = []
    for _r in records:
        if _r.get("review_mode") != "INDEPENDENT" or _r.get("verdict") != "PASS":
            continue
        _rch = _r.get("chapter_id")
        if not is_strict_int(_rch) or int(_rch) not in releasable_set:
            continue
        _ch_i = int(_rch)
        _rsid = str(_r.get("session_id") or "").strip()
        _rsha = _r.get("reader_readback_sha") or _r.get("readback_sha")
        _isha = _r.get("input_sha256")
        _on_live = (
            (live_reader_sha is not None and (_rsha or _isha) == live_reader_sha)
            or (_rsha is not None and _chapter_unchanged_since_reader_sha(batch_dir, _ch_i, _rsha, live_reader_sha, candidate_line=_extract_candidate_abs_line(_r, _ch_i)))
        )
        if not _on_live:
            continue
        if not _rsid or _rsid in w3_translator_sessions or _rsid in self_review_sessions:
            unverified_indep_pass_ops.append(str(_r.get("operation_id") or f"ch{_ch_i}"))
            continue
        _art_recs = _load_verified_indep_artifact(_r.get("evidence_ref"), _r.get("review_package_sha256"))
        if not _art_recs:
            unverified_indep_pass_ops.append(str(_r.get("operation_id") or f"ch{_ch_i}"))
            continue
        _rfid = str(_r.get("finding_id") or "").strip()
        _art_contam = any(
            (d.get("verdict") == "BLIND_CONTEXT_CONTAMINATED")
            and (
                (is_strict_int(d.get("chapter_id")) and int(d["chapter_id"]) == _ch_i)
                or (_rfid and d.get("finding_id") == _rfid)
            )
            for d in _art_recs
        )
        if _art_contam:
            unverified_indep_pass_ops.append(str(_r.get("operation_id") or f"ch{_ch_i}"))
            continue
        _matched_art = False
        for _d in _art_recs:
            if _d.get("review_mode") != "INDEPENDENT" or _d.get("verdict") != "PASS":
                continue
            _dch = _d.get("chapter_id")
            # Legacy finding-only results require a unique ledger chapter.
            if _dch is None:
                if not _rfid or {r.get("chapter_id") for r in records
                                 if r.get("finding_id") == _rfid} != {_ch_i}:
                    continue
            elif not is_strict_int(_dch) or _dch != _ch_i:
                continue
            if _d.get("finding_id") != (_rfid or None):
                continue
            if _d.get("session_id") != _rsid:
                continue
            _drsha = _d.get("reader_readback_sha") or _d.get("readback_sha")
            if not _drsha or _drsha != (_rsha or _isha):
                continue
            _matched_art = True
            break
        if _matched_art:
            verified_indep_pass_chs.add(_ch_i)
            verified_findings.add((_ch_i, _rfid))
        else:
            unverified_indep_pass_ops.append(str(_r.get("operation_id") or f"ch{_ch_i}"))

    blocking_non_adj_chs: set[int] = {
        bch for (bch, bfid) in blocking_findings if bch in releasable_set and (bch, bfid) not in adjudicated_finding_keys
    }
    for key in blocking_findings:
        if key not in adjudicated_finding_keys and key not in verified_findings:
            verified_indep_pass_chs.discard(key[0])
    adj_only_chs: set[int] = {
        bch for (bch, _bfid) in adjudicated_finding_keys if bch in releasable_set
    } - blocking_non_adj_chs
    scoped_indep_req_chs: set[int] = blocking_non_adj_chs | (manifest_wave_chs - adj_only_chs) | neg_space_req_chs
    required_indep_chs: set[int] = scoped_indep_req_chs if scoped_indep_req_chs else (set(releasable_set) - adj_only_chs)
    indep_scope_covered = bool(required_indep_chs) and required_indep_chs.issubset(verified_indep_pass_chs)
    if independent_qa_enabled and neg_space_req_chs and not neg_space_req_chs.issubset(verified_indep_pass_chs):
        _miss_ns = sorted(neg_space_req_chs - verified_indep_pass_chs)
        violations.append(f"A51_NEGATIVE_SPACE_UNVERIFIED:{','.join(str(x) for x in _miss_ns)}")
    if is_w3_direct_batch and w3_contaminated and independent_qa_enabled:
        for _w3ch in sorted(releasable_set):
            if _w3ch not in verified_indep_pass_chs:
                _w3v = f"A51_W3_CONTAMINATED_MISSING_FRESH_INDEPENDENT_QA:{_w3ch}"
                if _w3v not in violations:
                    violations.append(_w3v)
    # Astra P1-7: NEVER elevate batch to INDEPENDENT_VERIFIED from Q2 exceptions alone without actual live INDEPENDENT PASS!
    if is_spot_checked_batch:
        verification_level = "SPOT_CHECKED"
    elif independent_qa_enabled and bool(verified_indep_pass_chs) and indep_scope_covered:
        verification_level = "INDEPENDENT_VERIFIED"
    else:
        verification_level = "FULL_SEMANTIC_MAIN_ONLY"

    # Also catch order-independent reviewer session disagreements on non-blocking or chapter-level items
    for (rch, rkey), sess_map in reviewer_sessions_by_key.items():
        if rch not in releasable_set or (rch, rkey) in blocking_findings:
            continue
        nonblock_failing = sorted(
            {
                s_id
                for (s_id, _s_mode), srecs in sess_map.items()
                if str(srecs[-1].get("verdict") or "") in {"FAIL", "BLOCKED"}
                and not (
                    srecs[-1].get("action_status") == "unresolved_receipted"
                    and (rch, rkey) in verified_unresolved_keys
                )
            }
        )
        if nonblock_failing:
            violations.append(
                f"A51_REVIEWER_SESSION_FAIL_UNRESOLVED:{rch}:{rkey}:failing={','.join(nonblock_failing)}"
            )

    for ow_ch, ow_key in open_warning_deferred:
        if (ow_ch, ow_key) not in adjudicated_finding_keys:
            violations.append(f"A51_OPEN_WARNING_UNRESOLVED:{ow_ch}:{ow_key}")

    # Check unresolved fix_loop_count >= 2 on releasable_chapters
    for (ch, root_id, ckey), recs in fix_loops.items():
        if ch not in releasable_set:
            continue
        max_loop = max(int(r.get("fix_loop_count", 0)) for r in recs)
        latest = recs[-1]
        if max_loop >= 2:
            if (ch, latest.get("finding_id") or "") in adjudicated_finding_keys:
                resolved = True
            elif independent_qa_enabled:
                resolved = (
                    latest.get("review_mode") == "INDEPENDENT"
                    and latest.get("verdict") == "PASS"
                    and _chapter_unchanged_since_reader_sha(
                        batch_dir,
                        ch,
                        latest.get("reader_readback_sha"),
                        live_reader_sha,
                        candidate_line=_extract_candidate_abs_line(latest, ch),
                    )
                )
            else:
                resolved = (
                    latest.get("review_mode") in {"INDEPENDENT", "SELF_REVIEW"}
                    and latest.get("verdict") == "PASS"
                    and _chapter_unchanged_since_reader_sha(
                        batch_dir,
                        ch,
                        latest.get("reader_readback_sha") or latest.get("readback_sha"),
                        live_reader_sha,
                        candidate_line=_extract_candidate_abs_line(latest, ch),
                    )
                )
            if not resolved:
                violations.append(f"A51_FIX_LOOP_CAP_UNRESOLVED:{ch}:{root_id}:{ckey}")

    # (5) Verify latest applied patch readback_sha matches live Reader (or confirmed by INDEPENDENT PASS)
    # AND verify every non-rolled-back reader_patch delta on releasable_chapters is covered by QA_LEDGER.jsonl
    logged_shas_by_ch: dict[int, set[str]] = {}
    for ap_rec in applied_patches:
        ap_ch = ap_rec.get("chapter_id")
        ap_sha = ap_rec.get("readback_sha")
        if is_strict_int(ap_ch) and isinstance(ap_sha, str) and HEX64_RE.match(ap_sha):
            logged_shas_by_ch.setdefault(ap_ch, set()).add(ap_sha)
    deltas_dir = batch_dir / "history" / "deltas"
    reported_unlogged: set[tuple[int, str]] = set()
    if deltas_dir.is_dir():
        for dfp in sorted(deltas_dir.glob("*.json")):
            try:
                d_doc = read_json_file(dfp, exit_on_bad_json=EXIT_USAGE)
            except NWUError:
                violations.append(f"A51_CORRUPT_DELTA_FILE:{dfp.name}")
                continue
            if not isinstance(d_doc, dict):
                violations.append(f"A51_CORRUPT_DELTA_FILE:{dfp.name}")
                continue
            aff = d_doc.get("affected_chapters")
            rolled_back = d_doc.get("rolled_back")
            edits_list = d_doc.get("edits")
            if (
                d_doc.get("kind") != "reader_patch"
                or not isinstance(rolled_back, bool)
                or not isinstance(aff, list)
                or any(not isinstance(c, int) or isinstance(c, bool) for c in aff)
                or (isinstance(edits_list, list) and len(edits_list) > 0 and len(aff) == 0)
            ):
                violations.append(f"A51_CORRUPT_DELTA_FILE:{dfp.name}")
                continue
            if not rolled_back:
                did = str(d_doc.get("delta_id") or dfp.stem)
                for dch in aff:
                    if dch not in releasable_set:
                        continue
                    covered = any(
                        _chapter_unchanged_since_reader_sha(batch_dir, dch, lsha, live_reader_sha)
                        for lsha in logged_shas_by_ch.get(dch, ())
                    )
                    if not covered and (dch, did) not in reported_unlogged:
                        reported_unlogged.add((dch, did))
                        violations.append(f"A51_UNLOGGED_READER_PATCH:{dch}:{did}")

    if pinned_raw0_sha and live_reader_sha != pinned_raw0_sha:
        if scope_chapters is not None:
            for sch in sorted(releasable_set):
                ch_untouched_raw = _chapter_unchanged_since_reader_sha(batch_dir, sch, pinned_raw0_sha, live_reader_sha)
                ch_has_fix = any(
                    r.get("chapter_id") == sch
                    and (
                        r.get("readback_sha") == live_reader_sha
                        or _chapter_unchanged_since_reader_sha(batch_dir, sch, r.get("readback_sha"), live_reader_sha)
                    )
                    for r in applied_patches
                )
                ch_has_ind = any(
                    r.get("chapter_id") == sch
                    and r.get("review_mode") == "INDEPENDENT"
                    and r.get("verdict") == "PASS"
                    and (
                        r.get("reader_readback_sha") == live_reader_sha
                        or _chapter_unchanged_since_reader_sha(batch_dir, sch, r.get("reader_readback_sha"), live_reader_sha)
                    )
                    for r in records
                )
                if not (ch_untouched_raw or ch_has_fix or ch_has_ind):
                    violations.append(f"A51_MODIFIED_READER_MISSING_FIX_RECORD:{sch}")
        else:
            has_live_fix = any(r.get("readback_sha") == live_reader_sha for r in applied_patches)
            has_live_ind = any(
                (r.get("review_mode") == "INDEPENDENT" and r.get("verdict") == "PASS" and r.get("reader_readback_sha") == live_reader_sha)
                for r in records
            )
            if not applied_patches or not (has_live_fix or has_live_ind):
                violations.append("A51_MODIFIED_READER_MISSING_FIX_RECORD")

    if applied_patches:
        if scope_chapters is not None:
            scoped_patches = [r for r in applied_patches if r.get("chapter_id") in releasable_set]
            for sp_rec in scoped_patches:
                sch = int(sp_rec["chapter_id"])
                p_sha = sp_rec.get("readback_sha")
                if p_sha != live_reader_sha and not _chapter_unchanged_since_reader_sha(batch_dir, sch, p_sha, live_reader_sha):
                    has_scoped_confirm = any(
                        r.get("chapter_id") == sch
                        and r.get("review_mode") == "INDEPENDENT"
                        and r.get("verdict") == "PASS"
                        and (
                            r.get("reader_readback_sha") == live_reader_sha
                            or _chapter_unchanged_since_reader_sha(batch_dir, sch, r.get("reader_readback_sha"), live_reader_sha)
                        )
                        for r in records
                    )
                    if not has_scoped_confirm:
                        violations.append(f"A51_LATEST_PATCH_READBACK_DRIFT:{sch}")
        else:
            last_patch = applied_patches[-1]
            if last_patch.get("readback_sha") != live_reader_sha:
                has_live_confirm = any(
                    (r.get("review_mode") == "INDEPENDENT" and r.get("verdict") == "PASS" and r.get("reader_readback_sha") == live_reader_sha)
                    for r in records
                )
                if not has_live_confirm:
                    violations.append("A51_LATEST_PATCH_READBACK_DRIFT")

    # (6) W1-W4 root-cause summary entry exists
    if not summary_present:
        violations.append("A51_MISSING_W1_W4_SUMMARY")

    # (7) Zero unresolved PENDING W4 feedback queue entries across batch & novel staging queues
    violations.extend(_check_w4_feedback_queues(novel_dir, batch_dir, bs=bs))

    if violations:
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "A51_GATE_BLOCKED",
            f"Gate A51 failed with {len(violations)} violation(s)",
            {"violations": violations, "live_authority_version": live_auth_ver, "live_reader_sha": live_reader_sha},
        )

    return {
        "status": "PASS",
        "gate": "A51",
        "novel_id": bs["novel_id"],
        "batch_id": bs["batch_id"],
        "active_chapters": active_chapters,
        "releasable_chapters": sorted(releasable_set),
        "qa_mode": qa_mode,
        "review_scope": review_scope,
        "independent_qa_enabled": independent_qa_enabled,
        "independent_verified": (verification_level == "INDEPENDENT_VERIFIED"),
        "independent_qa_verified_chapters": sorted(verified_indep_pass_chs),
        "independent_qa_required_scope": sorted(required_indep_chs) if independent_qa_enabled else [],
        "independent_qa_unverified_claims": len(unverified_indep_pass_ops),
        "adjudicated_subjective_exception": has_adjudicated_subjective_exception,
        "spot_checked": is_spot_checked_batch,
        "audited_chapters": audited_verified if is_spot_checked_batch else sorted(releasable_set),
        "verification_level": verification_level,
        "live_authority_version": live_auth_ver,
        "live_reader_sha": live_reader_sha,
        "ledger_records_checked": len(records),
        "adjudicated_findings": adjudicated_findings,
        "w4_feedback_queues_checked": ["batch", "novel"],
    }


def _check_w4_feedback_queues(novel_dir: Path, batch_dir: Path, bs: dict[str, Any] | None = None) -> list[str]:
    """Enforce zero unresolved PENDING target_stage=='W4' items across batch & novel WORKFLOW_FEEDBACK_QUEUE.jsonl."""
    violations: list[str] = []
    terminal_statuses = {"DONE", "DEFERRED", "NO_PROMOTION"}
    batch_w4_ids: set[str] = set()
    batch_seam_cids_by_id: dict[str, set[str]] = {}
    batch_seam_fp_by_id: dict[str, str | None] = {}
    queues = (
        ("batch", batch_dir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl", batch_dir),
        ("novel", novel_dir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl", novel_dir),
    )
    for scope_label, qpath, scope_root in queues:
        if not qpath.exists() and not qpath.is_symlink():
            continue
        assert_no_junction_escape(qpath, scope_root, code="PATH_CONTAINMENT_VIOLATION")
        if not qpath.is_file():
            violations.append(f"A51_FEEDBACK_QUEUE_INVALID:{scope_label}:not_a_file")
            continue
        try:
            text = read_utf8_strict(qpath)
        except NWUError:
            violations.append(f"A51_FEEDBACK_QUEUE_CORRUPT:{scope_label}:decode_error")
            continue

        w4_items: dict[tuple[str, str], tuple[str, int]] = {}
        for idx, ln in enumerate(text.splitlines(), 1):
            s = ln.strip()
            if not s:
                continue
            try:
                obj = strict_json_loads(s)
            except (json.JSONDecodeError, ValueError):
                violations.append(f"A51_FEEDBACK_QUEUE_CORRUPT:{scope_label}:L{idx}")
                continue
            if not isinstance(obj, dict):
                violations.append(f"A51_FEEDBACK_QUEUE_CORRUPT:{scope_label}:L{idx}:non_dict")
                continue
            raw_stage = obj.get("target_stage")
            if raw_stage is not None and not isinstance(raw_stage, str):
                violations.append(f"A51_FEEDBACK_QUEUE_CORRUPT:{scope_label}:L{idx}:invalid_target_stage")
                continue
            stage = (raw_stage or "").strip().upper()
            raw_status = obj.get("status")
            if raw_status is not None and not isinstance(raw_status, str):
                violations.append(f"A51_FEEDBACK_QUEUE_CORRUPT:{scope_label}:L{idx}:invalid_status")
                continue
            status = (raw_status or "").strip().upper()

            raw_id = ""
            for kf in ("feedback_id", "id", "item_id"):
                kv = obj.get(kf)
                if isinstance(kv, str) and kv.strip():
                    raw_id = kv.strip()
                    break
            typed_key: tuple[str, str] = ("id", raw_id) if raw_id else ("anon", f"L{idx}")

            tracked_w4 = False
            if stage == "W4":
                w4_items[typed_key] = (status, idx)
                tracked_w4 = True
            elif stage == "" and raw_id and typed_key in w4_items:
                w4_items[typed_key] = (status, idx)
                tracked_w4 = True

            if tracked_w4 and scope_label == "batch" and raw_id:
                batch_w4_ids.add(raw_id)
                if isinstance(obj.get("seam_chunks"), list):
                    batch_seam_cids_by_id[raw_id] = {
                        str(sc.get("chunk_id") or "").strip()
                        for sc in obj["seam_chunks"]
                        if isinstance(sc, dict) and str(sc.get("chunk_id") or "").strip()
                    }
                if isinstance(obj.get("merged_fingerprint"), str) and obj["merged_fingerprint"].strip():
                    batch_seam_fp_by_id[raw_id] = obj["merged_fingerprint"].strip()

        for (_kind, disp_key), (eff_status, _line_no) in w4_items.items():
            if eff_status not in terminal_statuses:
                violations.append(
                    f"A51_W4_FEEDBACK_PENDING:{scope_label}:{disp_key}:{eff_status or 'MISSING_STATUS'}"
                )

    arch_qpath = batch_dir / "history" / "WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl"
    if arch_qpath.exists() or arch_qpath.is_symlink():
        assert_no_junction_escape(arch_qpath, batch_dir, code="PATH_CONTAINMENT_VIOLATION")
        if not arch_qpath.is_file():
            violations.append("A51_FEEDBACK_QUEUE_INVALID:batch_archive:not_a_file")
        else:
            try:
                arch_text = read_utf8_strict(arch_qpath)
            except NWUError:
                violations.append("A51_FEEDBACK_QUEUE_CORRUPT:batch_archive:decode_error")
                arch_text = ""
            arch_w4_status: dict[str, str] = {}
            arch_seam_cids: dict[str, set[str]] = {}
            arch_seam_fp: dict[str, str | None] = {}
            for idx, ln in enumerate(arch_text.splitlines(), 1):
                s = ln.strip()
                if not s:
                    continue
                try:
                    obj = strict_json_loads(s)
                except (json.JSONDecodeError, ValueError):
                    violations.append(f"A51_FEEDBACK_QUEUE_CORRUPT:batch_archive:L{idx}")
                    continue
                if not isinstance(obj, dict):
                    violations.append(f"A51_FEEDBACK_QUEUE_CORRUPT:batch_archive:L{idx}:non_dict")
                    continue
                raw_stage = obj.get("target_stage")
                stage = (raw_stage or "").strip().upper() if isinstance(raw_stage, str) else ""
                raw_status = obj.get("status")
                status = (raw_status or "").strip().upper() if isinstance(raw_status, str) else ""
                raw_id = ""
                for kf in ("feedback_id", "id", "item_id"):
                    kv = obj.get(kf)
                    if isinstance(kv, str) and kv.strip():
                        raw_id = kv.strip()
                        break
                if not raw_id:
                    continue
                if stage == "W4" or (stage == "" and raw_id in arch_w4_status):
                    arch_w4_status[raw_id] = status
                    if isinstance(obj.get("seam_chunks"), list):
                        arch_seam_cids[raw_id] = {
                            str(sc.get("chunk_id") or "").strip()
                            for sc in obj["seam_chunks"]
                            if isinstance(sc, dict) and str(sc.get("chunk_id") or "").strip()
                        }
                    if isinstance(obj.get("merged_fingerprint"), str) and obj["merged_fingerprint"].strip():
                        arch_seam_fp[raw_id] = obj["merged_fingerprint"].strip()
            for raw_id, eff_st in arch_w4_status.items():
                if eff_st in terminal_statuses and raw_id not in batch_w4_ids:
                    batch_w4_ids.add(raw_id)
                    if raw_id in arch_seam_cids:
                        batch_seam_cids_by_id[raw_id] = arch_seam_cids[raw_id]
                    if raw_id in arch_seam_fp:
                        batch_seam_fp_by_id[raw_id] = arch_seam_fp[raw_id]

    if isinstance(bs, dict) and bs.get("raw0_origin") == "w3_direct":
        lane_gen = int(bs.get("w3_lane_generation") or 1)
        batch_id = str(bs.get("batch_id") or "")
        seam_prefix = f"W3SEAM_{batch_id}_g{lane_gen}"
        req_seam_cids = [
            str(cobj.get("chunk_id") or "")
            for cobj in (bs.get("w3_chunks") or [])
            if isinstance(cobj, dict)
            and cobj.get("lane_generation") == lane_gen
            and (
                ((cobj.get("metrics") or {}).get("continuity_pin") or {}).get("w4_seam_check_required") is True
                or ((cobj.get("metrics") or {}).get("continuity_pin") or {}).get("seam_mode") == "parallel_frozen_source_tail"
            )
            and str(cobj.get("chunk_id") or "").strip()
        ]
        if req_seam_cids:
            live_fp = bs.get("w3_merged_chunks_fingerprint")
            live_fp_s = live_fp.strip() if isinstance(live_fp, str) and live_fp.strip() else None
            req_set = set(req_seam_cids)
            covered_cids: set[str] = set()
            for fid in batch_w4_ids:
                if not (fid == seam_prefix or fid.startswith(f"{seam_prefix}_")):
                    continue
                if live_fp_s is None or batch_seam_fp_by_id.get(fid) != live_fp_s:
                    continue
                if batch_seam_cids_by_id.get(fid, set()) == req_set:
                    covered_cids.update(batch_seam_cids_by_id.get(fid, ()))
            for cid in req_seam_cids:
                if cid not in covered_cids:
                    violations.append(f"A51_W4_SEAM_FEEDBACK_MISSING:{cid}")

    return violations


# ---------------------------------------------------------------------------
# Core Manifest Helper (Tier-3 TOCTOU & SYSTEM_VERSIONS.json)
# ---------------------------------------------------------------------------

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
# W3_DIRECT Shared Helpers, zh Hygiene Guard & Genre Preset Snapshot Lifecycle
# ---------------------------------------------------------------------------

W3_SOFT_MIN_CJK = 3800
W3_SOFT_MAX_CJK = 4500
W3_HARD_SPLIT_CHAPTER_CJK = 7500
W3_RATIO_HARD_LOW = 2.15
W3_RATIO_HARD_HIGH = 4.90
W3_RATIO_WARN_LOW = 2.55
W3_RATIO_WARN_HIGH = 4.15
W3_RATIO_MIN_CJK = 300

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
_RULE_TAG_STRIP_RE = re.compile(r"`?\[(?:rule_id|status|scope|owner|source|ref|since)\s*:[^\]]*\]`?\s*", re.IGNORECASE)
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


def extract_valid_chunk_translator_sessions(
    chunk: dict[str, Any],
    *,
    expected_lane_gen: int | None = None,
) -> list[str]:
    """Return validated per-attempt translator sessions iff bound to chunk's (lane_generation, attempt_id, output_sha256)."""
    if not isinstance(chunk, dict):
        return []
    t_attr = (chunk.get("metrics") or {}).get("translator_attribution") if isinstance(chunk.get("metrics"), dict) else None
    if not isinstance(t_attr, dict):
        return []
    req_gen = expected_lane_gen if expected_lane_gen is not None else chunk.get("lane_generation")
    out_sha = chunk.get("output_sha256")
    if (
        t_attr.get("lane_generation") != req_gen
        or t_attr.get("attempt_id") != chunk.get("attempt_id")
        or not isinstance(out_sha, str)
        or not HEX64_RE.match(out_sha)
        or t_attr.get("output_sha256") != out_sha
    ):
        return []
    raw_s = t_attr.get("sessions")
    if not isinstance(raw_s, list):
        return []
    return [s.strip() for s in raw_s if isinstance(s, str) and s.strip()]


def compute_w3_chunks_fingerprint(chunks: list[dict[str, Any]], lane_generation: int) -> str:
    """Compute a deterministic SHA-256 fingerprint over the validated W3_DIRECT chunk set & per-attempt attribution."""
    canonical_items: list[dict[str, Any]] = []
    for c in chunks:
        if not isinstance(c, dict):
            continue
        t_attr = (c.get("metrics") or {}).get("translator_attribution") if isinstance(c.get("metrics"), dict) else None
        canonical_items.append(
            {
                "chunk_id": c.get("chunk_id"),
                "chapters": list(c.get("chapters") or []),
                "is_subchunk": bool(c.get("is_subchunk")),
                "subchunk_index": c.get("subchunk_index"),
                "status": c.get("status"),
                "lane_generation": c.get("lane_generation"),
                "attempt_id": c.get("attempt_id"),
                "source_slice_sha256": c.get("source_slice_sha256"),
                "input_pack_sha256": c.get("input_pack_sha256"),
                "output_sha256": c.get("output_sha256"),
                "newterms_sha256": c.get("newterms_sha256"),
                "translator_attribution": t_attr,
            }
        )
    payload = json.dumps(
        {"w3_lane_generation": int(lane_generation), "chunks": canonical_items},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return sha256_bytes(payload)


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


def subchunk_suffix(index: int) -> str:
    """Map 0 -> 'a', 1 -> 'b', ..., 25 -> 'z', 26 -> 'aa'."""
    if index < 0:
        raise ValueError("subchunk index must be >= 0")
    if index < 26:
        return chr(ord("a") + index)
    hi = (index // 26) - 1
    lo = index % 26
    return chr(ord("a") + hi) + chr(ord("a") + lo)


def _split_oversized_unit_by_cjk(text: str, max_cjk: int) -> list[str]:
    """Iteratively split a single oversized text unit so every slice stays <= max_cjk CJK chars (preferring punctuation)."""
    limit = max(500, max_cjk)
    if count_cjk_chars(text) <= limit:
        return [text]
    out: list[str] = []
    rem = text.strip()
    break_chars = frozenset("。！？!?\n；;，,、 ")
    while rem and count_cjk_chars(rem) > limit:
        cjk_seen = 0
        cut_pos = len(rem)
        last_good_break: int | None = None
        min_break_cjk = int(limit * 0.6)
        for i, ch in enumerate(rem):
            if CJK_RE.match(ch):
                cjk_seen += 1
            if cjk_seen >= min_break_cjk and ch in break_chars:
                last_good_break = i + 1
            if cjk_seen >= limit:
                cut_pos = last_good_break if last_good_break is not None else (i + 1)
                break
        if cut_pos <= 0 or cut_pos >= len(rem):
            cut_pos = max(1, len(rem) // 2)
        seg = rem[:cut_pos].strip()
        if seg:
            out.append(seg)
        rem = rem[cut_pos:].strip()
    if rem:
        out.append(rem)
    return out


def split_mega_chapter_text(heading_line: str, body_text: str, target_cjk: int = W3_SOFT_MAX_CJK) -> list[str]:
    """Deterministically split an oversized chapter into N >= 2 balanced sub-chunks without duplicating heading."""
    clean_body = body_text.strip("\r\n")
    total_cjk = count_cjk_chars(clean_body)
    eff_target = max(500, target_cjk)
    n_parts = max(2, math.ceil(max(1, total_cjk) / eff_target))

    # Prefer paragraph blocks separated by blank lines; fall back to lines, sentences, or CJK-budgeted splits
    raw_paras = [p.strip() for p in re.split(r"\r?\n\s*\r?\n", clean_body) if p.strip()]
    units: list[str]
    joiner: str
    if len(raw_paras) >= n_parts and max((count_cjk_chars(p) for p in raw_paras), default=0) <= eff_target:
        units = raw_paras
        joiner = "\n\n"
    else:
        raw_lines = [ln.strip() for ln in clean_body.splitlines() if ln.strip()]
        if len(raw_lines) >= n_parts and max((count_cjk_chars(ln) for ln in raw_lines), default=0) <= eff_target:
            units = raw_lines
            joiner = "\n"
        else:
            # Split any oversized block along sentence endings first, then CJK budget so every unit <= eff_target
            base_blocks = raw_paras if len(raw_paras) > 1 else raw_lines
            expanded: list[str] = []
            for blk in base_blocks:
                if count_cjk_chars(blk) <= eff_target:
                    expanded.append(blk)
                else:
                    sents = [s.strip() for s in re.split(r"(?<=[。！？!?])", blk) if s.strip()]
                    for s in sents:
                        expanded.extend(_split_oversized_unit_by_cjk(s, eff_target))
            units = expanded if len(expanded) >= 2 else _split_oversized_unit_by_cjk(clean_body, max(500, total_cjk // n_parts))
            joiner = "\n\n" if len(raw_paras) > 1 else ""

    if len(units) < 2:
        mid = len(clean_body) // 2
        p0 = clean_body[:mid].strip()
        p1 = clean_body[mid:].strip()
        return [f"{heading_line}\n\n{p0}", p1]

    n_parts = min(n_parts, len(units))
    unit_cjk = [max(1, count_cjk_chars(u)) for u in units]
    total_weight = sum(unit_cjk)
    cum: list[int] = []
    acc = 0
    for w in unit_cjk:
        acc += w
        cum.append(acc)

    ideal_part = total_weight / n_parts
    cuts: list[int] = []
    prev_cut = 0
    for k in range(1, n_parts):
        target_w = k * ideal_part
        min_idx = prev_cut + 1
        max_idx = len(units) - (n_parts - k)
        if min_idx >= max_idx:
            cuts.append(min_idx)
            prev_cut = min_idx
            continue
        # First check for explicit scene-break boundary within +-35% of ideal chunk size around target_w
        best_scene: int | None = None
        best_scene_dist = float("inf")
        tol = ideal_part * 0.35
        for idx in range(min_idx, max_idx + 1):
            if _SCENE_BREAK_LINE_RE.match(units[idx - 1]):
                dist = abs(cum[idx - 1] - target_w)
                if dist <= tol and dist < best_scene_dist:
                    best_scene_dist = dist
                    best_scene = idx
        if best_scene is not None:
            chosen = best_scene
        else:
            chosen = min(range(min_idx, max_idx + 1), key=lambda i: (abs(cum[i - 1] - target_w), i))
        cuts.append(chosen)
        prev_cut = chosen

    bounds = [0, *cuts, len(units)]
    parts: list[str] = []
    for p_idx in range(len(bounds) - 1):
        seg = joiner.join(units[bounds[p_idx] : bounds[p_idx + 1]]).strip()
        if p_idx == 0:
            parts.append(f"{heading_line}\n\n{seg}")
        else:
            parts.append(seg)
    return parts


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


def extract_pronoun_matrix_from_canon(
    canon_text: str,
    *,
    chapter_bounds: tuple[int, int] | None = None,
) -> str:
    """Extract clean Pair-Wise Pronoun / Addressing rules & Chapter Range matrix rows from CANON_STYLE.md with [rule_id:...] stripped."""
    cleaned = re.sub(r"<!--.*?-->", "", canon_text, flags=re.DOTALL)
    lines = cleaned.splitlines()
    selected: list[str] = []
    in_pronoun_section = False
    for ln in lines:
        s = ln.strip()
        if s.startswith("#"):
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
                selected.append(no_tag)
    return "\n".join(selected[:120]).strip()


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
    """Resolve genre preset strictly via user_config/presets/genres/ > presets/genres/ with containment checks."""
    clean_slug = validate_genre_slug(slug, "genre")
    ws_real = resolve_real(workspace)
    user_dir = ws_real / "user_config" / "presets" / "genres"
    if user_dir.exists() or user_dir.is_symlink():
        user_real = assert_no_junction_escape(user_dir, ws_real)
        if user_real.is_dir():
            cand_u = user_real / f"{clean_slug}.md"
            if cand_u.exists() or cand_u.is_symlink():
                cand_u_real = assert_no_junction_escape(cand_u, user_real)
                if cand_u_real.is_file():
                    return cand_u_real, "user"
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
        f"Genre preset {clean_slug!r} not found in user_config/presets/genres/ or presets/genres/",
        {"slug": clean_slug},
    )


def list_available_genre_presets(workspace: Path) -> list[dict[str, Any]]:
    """List all tracked and user genre presets with deterministic precedence (user > tracked)."""
    ws_real = resolve_real(workspace)
    entries: dict[str, dict[str, Any]] = {}
    for origin, rel_base in (("tracked", "presets/genres"), ("user", "user_config/presets/genres")):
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


def _get_workspace_preset_release_version(workspace: Path) -> str:
    ws_path = workspace / "WORKSPACE.json"
    if ws_path.is_file() and not ws_path.is_symlink():
        try:
            doc = read_json_file(ws_path)
            ver = str((doc.get("release") or {}).get("active_version") or "").strip()
            if ver:
                return ver
        except Exception:
            pass
    return "v1.1.0"


def build_preset_snapshot_payload(
    workspace: Path,
    primary_genre: str | None,
    secondary_mixins: list[str],
    *,
    baseline_mode: str,
) -> tuple[dict[str, Any], dict[str, bytes], str]:
    """Build reproducible seeded_preset_snapshot manifest, file map, and deterministic SHA-256."""
    ws_real = resolve_real(workspace)
    slugs: list[str] = []
    if isinstance(primary_genre, str) and primary_genre.strip():
        slugs.append(validate_genre_slug(primary_genre.strip(), "primary_genre"))
    for mx in secondary_mixins:
        if isinstance(mx, str) and mx.strip():
            s = validate_genre_slug(mx.strip(), "secondary_mixin")
            if s not in slugs:
                slugs.append(s)

    seeded_files: list[dict[str, str]] = []
    snapshot_files: dict[str, bytes] = {}
    origins: set[str] = set()
    for slug in slugs:
        fpath, origin = resolve_genre_preset(ws_real, slug)
        raw = read_bytes_strict(fpath)
        fsha = sha256_bytes(raw)
        snap_rel = f"{origin}/{slug}.md"
        snapshot_files[snap_rel] = raw
        origins.add(origin)
        seeded_files.append(
            {
                "slug": slug,
                "origin": origin,
                "relpath": fpath.relative_to(ws_real).as_posix(),
                "sha256": fsha,
            }
        )

    seeded_files.sort(key=lambda x: (x["slug"], x["origin"], x["relpath"]))
    if not origins:
        preset_origin = "template_only"
    elif len(origins) == 1:
        preset_origin = next(iter(origins))
    else:
        preset_origin = "mixed"

    digest_input = json.dumps(
        {
            "primary_genre": primary_genre.strip() if isinstance(primary_genre, str) and primary_genre.strip() else None,
            "secondary_mixins": [s for s in slugs if s != (primary_genre.strip() if isinstance(primary_genre, str) else None)],
            "seeded_files": seeded_files,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    snapshot_sha = sha256_bytes(digest_input)
    release_ver = _get_workspace_preset_release_version(ws_real)

    seeded_from = {
        "primary_genre": primary_genre.strip() if isinstance(primary_genre, str) and primary_genre.strip() else None,
        "secondary_mixins": [s for s in slugs if s != (primary_genre.strip() if isinstance(primary_genre, str) else None)],
        "preset_origin": preset_origin,
        "preset_release_version": release_ver,
        "preset_snapshot_sha256": snapshot_sha,
        "baseline_mode": baseline_mode,
        "seeded_files": seeded_files,
    }
    manifest_doc = {
        "schema_version": 1,
        "preset_snapshot_sha256": snapshot_sha,
        "baseline_mode": baseline_mode,
        "preset_release_version": release_ver,
        "preset_origin": preset_origin,
        "primary_genre": seeded_from["primary_genre"],
        "secondary_mixins": seeded_from["secondary_mixins"],
        "files": [
            {
                "slug": item["slug"],
                "origin": item["origin"],
                "source_relpath": item["relpath"],
                "snapshot_relpath": f"{item['origin']}/{item['slug']}.md",
                "sha256": item["sha256"],
            }
            for item in seeded_files
        ],
        "captured_at": utc_now_iso(),
    }
    snapshot_files["snapshot_manifest.json"] = dump_json_bytes(manifest_doc)
    return seeded_from, snapshot_files, snapshot_sha


def build_selective_refreshed_snapshot(
    workspace: Path,
    baseline_manifest: dict[str, Any],
    approved_updates: dict[str, tuple[str, str, bytes, str]],
    baseline_snap_files: dict[str, bytes],
) -> tuple[dict[str, Any], dict[str, bytes], str]:
    """Rebuild seeded_preset_snapshot selectively: update ONLY approved slugs, preserving unapproved baseline bytes verbatim."""
    ws_real = resolve_real(workspace)
    primary_genre = baseline_manifest.get("primary_genre")
    secondary_mixins = list(baseline_manifest.get("secondary_mixins") or [])
    base_files = list(baseline_manifest.get("files") or [])

    seeded_files: list[dict[str, str]] = []
    snapshot_files: dict[str, bytes] = {}
    origins: set[str] = set()

    for entry in base_files:
        slug = str(entry["slug"])
        if slug in approved_updates:
            new_origin, new_src_rel, new_bytes, new_sha = approved_updates[slug]
            snap_rel = f"{new_origin}/{slug}.md"
            snapshot_files[snap_rel] = new_bytes
            origins.add(new_origin)
            seeded_files.append(
                {
                    "slug": slug,
                    "origin": new_origin,
                    "relpath": new_src_rel,
                    "sha256": new_sha,
                }
            )
        else:
            old_origin = str(entry["origin"])
            old_src_rel = str(entry["source_relpath"])
            old_snap_rel = str(entry["snapshot_relpath"])
            old_sha = str(entry["sha256"])
            if old_snap_rel not in baseline_snap_files:
                raise NWUError(
                    EXIT_CONFLICT,
                    "PRESET_SNAPSHOT_BASELINE_DRIFT",
                    f"Missing baseline snapshot bytes for unapproved preset {old_snap_rel}",
                )
            snapshot_files[old_snap_rel] = baseline_snap_files[old_snap_rel]
            origins.add(old_origin)
            seeded_files.append(
                {
                    "slug": slug,
                    "origin": old_origin,
                    "relpath": old_src_rel,
                    "sha256": old_sha,
                }
            )

    seeded_files.sort(key=lambda x: (x["slug"], x["origin"], x["relpath"]))
    if not origins:
        preset_origin = "template_only"
    elif len(origins) == 1:
        preset_origin = next(iter(origins))
    else:
        preset_origin = "mixed"

    digest_input = json.dumps(
        {
            "primary_genre": primary_genre,
            "secondary_mixins": secondary_mixins,
            "seeded_files": seeded_files,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    snapshot_sha = sha256_bytes(digest_input)
    release_ver = _get_workspace_preset_release_version(ws_real)

    seeded_from = {
        "primary_genre": primary_genre,
        "secondary_mixins": secondary_mixins,
        "preset_origin": preset_origin,
        "preset_release_version": release_ver,
        "preset_snapshot_sha256": snapshot_sha,
        "baseline_mode": "refreshed",
        "seeded_files": seeded_files,
    }
    manifest_doc = {
        "schema_version": 1,
        "preset_snapshot_sha256": snapshot_sha,
        "baseline_mode": "refreshed",
        "preset_release_version": release_ver,
        "preset_origin": preset_origin,
        "primary_genre": primary_genre,
        "secondary_mixins": secondary_mixins,
        "files": [
            {
                "slug": item["slug"],
                "origin": item["origin"],
                "source_relpath": item["relpath"],
                "snapshot_relpath": f"{item['origin']}/{item['slug']}.md",
                "sha256": item["sha256"],
            }
            for item in seeded_files
        ],
        "captured_at": utc_now_iso(),
    }
    snapshot_files["snapshot_manifest.json"] = dump_json_bytes(manifest_doc)
    return seeded_from, snapshot_files, snapshot_sha


def verify_seeded_preset_snapshot_on_disk(novel_dir: Path, profile: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Fail-closed verifier for novels/<id>/staging/seeded_preset_snapshot/ against NOVEL_PROFILE.json."""
    eff = profile.get("effective_config")
    seeded_from = eff.get("seeded_from") if isinstance(eff, dict) else None
    profile_sha = (
        seeded_from.get("preset_snapshot_sha256")
        if isinstance(seeded_from, dict) and isinstance(seeded_from.get("preset_snapshot_sha256"), str)
        else profile.get("preset_snapshot_sha256")
    )
    snap_dir = novel_dir / "staging" / "seeded_preset_snapshot"
    manifest_path = snap_dir / "snapshot_manifest.json"
    if not isinstance(profile_sha, str) or not HEX64_RE.match(profile_sha) or not manifest_path.is_file():
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "MISSING_PRESET_SNAPSHOT_BASELINE",
            "Missing reproducible preset snapshot baseline in staging/seeded_preset_snapshot/ or NOVEL_PROFILE.json; "
            "run 'batch.py init-preset-snapshot --novel <id>' once before running preset-refresh.",
            {"novel_id": profile.get("novel_id")},
        )
    snap_real = assert_no_junction_escape(snap_dir, novel_dir)
    man_real = assert_no_junction_escape(manifest_path, snap_real)
    man_doc = read_json_file(man_real, exit_on_bad_json=EXIT_CONFLICT)
    if not isinstance(man_doc, dict) or man_doc.get("preset_snapshot_sha256") != profile_sha:
        raise NWUError(
            EXIT_CONFLICT,
            "PRESET_SNAPSHOT_BASELINE_DRIFT",
            "On-disk snapshot_manifest.json preset_snapshot_sha256 does not match NOVEL_PROFILE.json",
            {"profile_sha": profile_sha, "manifest_sha": man_doc.get("preset_snapshot_sha256") if isinstance(man_doc, dict) else None},
        )
    files_list = man_doc.get("files")
    if not isinstance(files_list, list):
        raise NWUError(EXIT_CONFLICT, "PRESET_SNAPSHOT_BASELINE_DRIFT", "Malformed files[] in snapshot_manifest.json")

    recomputed_seeded: list[dict[str, str]] = []
    for item in files_list:
        if not isinstance(item, dict):
            raise NWUError(EXIT_CONFLICT, "PRESET_SNAPSHOT_BASELINE_DRIFT", "Invalid entry in snapshot_manifest.json")
        srel = item.get("snapshot_relpath")
        if not isinstance(srel, str) or not vs.is_safe_relative_path(srel):
            raise NWUError(EXIT_CONFLICT, "PRESET_SNAPSHOT_BASELINE_DRIFT", f"Unsafe snapshot_relpath: {srel!r}")
        fp = assert_no_junction_escape(snap_real / srel, snap_real)
        if not fp.is_file():
            raise NWUError(EXIT_CONFLICT, "PRESET_SNAPSHOT_BASELINE_DRIFT", f"Missing snapshot file on disk: {srel}")
        actual_sha = sha256_file(fp)
        if actual_sha != item.get("sha256"):
            raise NWUError(
                EXIT_CONFLICT,
                "PRESET_SNAPSHOT_BASELINE_DRIFT",
                f"Snapshot file {srel} drifted on disk (expected {item.get('sha256')}, got {actual_sha})",
            )
        recomputed_seeded.append(
            {
                "slug": str(item.get("slug", "")),
                "origin": str(item.get("origin", "")),
                "relpath": str(item.get("source_relpath", "")),
                "sha256": actual_sha,
            }
        )
    recomputed_seeded.sort(key=lambda x: (x["slug"], x["origin"], x["relpath"]))
    digest_input = json.dumps(
        {
            "primary_genre": man_doc.get("primary_genre"),
            "secondary_mixins": man_doc.get("secondary_mixins", []),
            "seeded_files": recomputed_seeded,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    recomputed_sha = sha256_bytes(digest_input)
    if recomputed_sha != profile_sha:
        raise NWUError(
            EXIT_CONFLICT,
            "PRESET_SNAPSHOT_BASELINE_DRIFT",
            f"Recomputed preset_snapshot_sha256 ({recomputed_sha}) != NOVEL_PROFILE.json ({profile_sha})",
        )
    return man_doc, profile_sha


def prepare_idempotent_feedback_queue_bytes(
    queue_path: Path,
    scope_root: Path,
    new_items: list[dict[str, Any]],
) -> tuple[bytes, int, int]:
    """Merge new WORKFLOW_FEEDBACK_QUEUE.jsonl items idempotently by feedback_id without altering existing lines."""
    existing_raw = b""
    existing_ids: set[str] = set()
    if queue_path.exists() or queue_path.is_symlink():
        qreal = assert_no_junction_escape(queue_path, scope_root)
        if qreal.is_file():
            existing_raw = read_bytes_strict(qreal)
            existing_text = existing_raw.decode("utf-8", errors="strict")
            for ln in existing_text.splitlines():
                s = ln.strip()
                if not s:
                    continue
                obj = strict_json_loads(s)
                if isinstance(obj, dict):
                    for kf in ("feedback_id", "id", "item_id"):
                        kv = obj.get(kf)
                        if isinstance(kv, str) and kv.strip():
                            existing_ids.add(kv.strip())
                            break
    to_append: list[bytes] = []
    added = 0
    skipped = 0
    for item in new_items:
        fid = str(item.get("feedback_id") or "").strip()
        if fid and fid in existing_ids:
            skipped += 1
            continue
        if fid:
            existing_ids.add(fid)
        to_append.append((json.dumps(item, ensure_ascii=False) + "\n").encode("utf-8"))
        added += 1
    if not to_append:
        return existing_raw, 0, skipped
    prefix = existing_raw
    if prefix and not prefix.endswith(b"\n"):
        prefix = prefix + b"\n"
    return prefix + b"".join(to_append), added, skipped


# ---------------------------------------------------------------------------
# CLI Output & Runner Boilerplate
# ---------------------------------------------------------------------------

def emit_output(payload: dict[str, Any], as_json: bool) -> None:
    if as_json:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    else:
        status = payload.get("status", "OK")
        msg = payload.get("message") or payload.get("gate") or ""
        sys.stdout.write(f"[{status}] {msg}\n")
        if len(payload) > 2:
            sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def _assert_staging_module_containment() -> None:
    """When NWU_ASSERT_MODULE_ROOT is set (by Tier-3 staging tests), verify all workflow.* modules live inside staging."""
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


def run_cli_main(handler: Any, argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    _assert_staging_module_containment()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    as_json_hint = "--json" in raw_argv
    try:
        result, as_json = handler(raw_argv)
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
            sys.stdout.write(json.dumps(err_payload, ensure_ascii=False, indent=2) + "\n")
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
            sys.stdout.write(json.dumps(err_payload, ensure_ascii=False, indent=2) + "\n")
        sys.stderr.write(f"[UNEXPECTED_ERROR] {exc}\n")
        return EXIT_IO


VALID_W3_SEAM_MODES = frozenset({
    "batch_start",
    "validated_vi_tail",
    "continuous_session_in_order",
    "parallel_frozen_source_tail",
    "unvalidated_prior",
})


def build_provisional_newterms_prefix_digests(
    chunks: list[dict[str, Any]],
    live_lane_gen: int,
) -> list[tuple[str, str | None, int]]:
    """Precompute O(N) prefix digests byte-exact with compute_provisional_newterms_digest(chunks, idx, live_lane_gen)."""
    h = hashlib.sha256(b"[")
    count = 0
    last_cid: str | None = None
    out: list[tuple[str, str | None, int]] = []
    for pc in chunks:
        h_close = h.copy()
        h_close.update(b"]")
        out.append((h_close.hexdigest(), last_cid, count))
        if pc.get("status") == "validated" and pc.get("lane_generation") == live_lane_gen:
            if count > 0:
                h.update(b",")
            cid = str(pc.get("chunk_id") or "")
            h.update(
                json.dumps([cid, live_lane_gen, pc.get("newterms_sha256")], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            )
            count += 1
            last_cid = cid
    return out


def compute_provisional_newterms_digest(
    chunks: list[dict[str, Any]],
    up_to_idx: int,
    live_lane_gen: int,
    *,
    stop_after_chunk_id: str | None = None,
) -> tuple[str, str | None, int]:
    """Compute O(1) SHA-256 digest over validated predecessors' [chunk_id, lane_generation, newterms_sha256_or_null]."""
    entries: list[list[Any]] = []
    last_cid: str | None = None
    for pc in chunks[:up_to_idx]:
        if pc.get("status") != "validated" or pc.get("lane_generation") != live_lane_gen:
            continue
        cid = str(pc.get("chunk_id") or "")
        entries.append([cid, live_lane_gen, pc.get("newterms_sha256")])
        last_cid = cid
        if stop_after_chunk_id is not None and cid == stop_after_chunk_id:
            break
    canonical = json.dumps(entries, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return sha256_bytes(canonical), last_cid, len(entries)


def check_w3_continuity_stale(
    chunks: list[dict[str, Any]],
    chunk_idx: int,
    live_lane_gen: int,
    *,
    _precomputed_prefix: tuple[str, str | None, int] | None = None,
) -> tuple[bool, str | None]:
    """Fail-closed seam/provisional-newterm freshness check for W3_DIRECT chunks (G08 C2-03 + S1 O(1) digest)."""
    cobj = chunks[chunk_idx]
    metrics = cobj.get("metrics") if isinstance(cobj.get("metrics"), dict) else {}
    if metrics.get("continuity_stale") is True:
        return True, str(metrics.get("continuity_stale_reason") or "upstream continuity invalidated")
    if "continuity_pin" not in metrics or metrics.get("continuity_pin") is None:
        return False, None
    pin = metrics.get("continuity_pin")
    if not isinstance(pin, dict) or not pin:
        return True, "invalid continuity_pin"

    seam_mode = pin.get("seam_mode")
    if not isinstance(seam_mode, str) or seam_mode not in VALID_W3_SEAM_MODES:
        return True, f"invalid continuity_pin seam_mode: {seam_mode!r}"
    w4_req = pin.get("w4_seam_check_required")
    if not isinstance(w4_req, bool) or w4_req != (seam_mode == "parallel_frozen_source_tail"):
        return True, f"continuity_pin w4_seam_check_required={w4_req!r} mismatches seam_mode={seam_mode!r}"
    ex_m = cobj.get("execution_mode")
    if ex_m is not None and not isinstance(ex_m, str):
        return True, f"invalid chunk execution_mode: {ex_m!r}"
    if seam_mode == "unvalidated_prior" and isinstance(ex_m, str) and ex_m in {"sequential", "continuous_work_order"}:
        return True, "in-order chunk missing validated predecessor (unvalidated_prior)"

    by_cid = {str(c.get("chunk_id") or ""): c for c in chunks[:chunk_idx]}
    if seam_mode in {"validated_vi_tail", "continuous_session_in_order"}:
        prev_cid = pin.get("prev_chunk_id")
        prev_c = by_cid.get(str(prev_cid)) if prev_cid else (chunks[chunk_idx - 1] if chunk_idx > 0 else None)
        if prev_c is None or prev_c.get("lane_generation") != live_lane_gen or prev_c.get("status") != "validated":
            return True, f"predecessor {prev_cid or '?'} not validated in lane_generation {live_lane_gen}"
        pinned_prev_sha = pin.get("prev_chunk_output_sha256")
        live_prev_sha = prev_c.get("output_sha256")
        if pinned_prev_sha is not None and pinned_prev_sha != live_prev_sha:
            return True, f"predecessor {prev_cid or prev_c.get('chunk_id')} output_sha256 drifted"

    # S1: O(1) canonical digest verification (with 100% backward-compat fallback for legacy provisional_newterms_pins)
    if "provisional_newterms_digest_sha256" in pin:
        pinned_digest = pin.get("provisional_newterms_digest_sha256")
        pinned_up_to = pin.get("provisional_newterms_pinned_up_to")
        pinned_count = pin.get("provisional_newterms_count")
        if seam_mode in {"validated_vi_tail", "continuous_session_in_order"}:
            if not isinstance(pinned_digest, str) or not HEX64_RE.match(pinned_digest):
                return True, "invalid provisional_newterms_digest_sha256"
            if not is_strict_int(pinned_count) or pinned_count < 0:
                return True, f"invalid provisional_newterms_count: {pinned_count!r}"
            # Before a continuous_session_in_order chunk seals its canonical validation, verify up to pinned_up_to
            is_unsealed_cont = seam_mode == "continuous_session_in_order" and cobj.get("status") != "validated"
            if is_unsealed_cont and pinned_count == 0 and pinned_up_to is None:
                empty_digest = sha256_bytes(b"[]")
                if pinned_digest != empty_digest:
                    return True, "provisional_newterms_digest_sha256 mismatch for empty continuous prefix"
            else:
                stop_cid = str(pinned_up_to) if (is_unsealed_cont and isinstance(pinned_up_to, str) and pinned_up_to) else None
                if stop_cid is None and _precomputed_prefix is not None:
                    live_digest, live_up_to, live_count = _precomputed_prefix
                else:
                    live_digest, live_up_to, live_count = compute_provisional_newterms_digest(
                        chunks, chunk_idx, live_lane_gen, stop_after_chunk_id=stop_cid
                    )
                if live_digest != pinned_digest or live_count != pinned_count or live_up_to != pinned_up_to:
                    return (
                        True,
                        f"provisional_newterms_digest_sha256 drifted (pinned={pinned_digest[:12]}:{pinned_count}:{pinned_up_to} vs live={live_digest[:12]}:{live_count}:{live_up_to})",
                    )
        elif pinned_digest is not None:
            return True, f"unexpected provisional_newterms_digest_sha256 on seam_mode={seam_mode}"
    else:
        for np_entry in (pin.get("provisional_newterms_pins") or []):
            if not isinstance(np_entry, dict):
                continue
            p_cid = str(np_entry.get("chunk_id") or "")
            p_chunk = by_cid.get(p_cid)
            if p_chunk is None or p_chunk.get("lane_generation") != live_lane_gen or p_chunk.get("newterms_sha256") != np_entry.get("newterms_sha256"):
                return True, f"provisional_newterms SHA drifted for predecessor {p_cid}"

    return False, None


# ---------------------------------------------------------------------------
# Workspace User Preferences & Offline Update Reminder (0 network calls)
# ---------------------------------------------------------------------------

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_RETIRED_USER_PREF_KEYS: frozenset[str] = frozenset({"adaptive_level", "guidance_level"})

DEFAULT_USER_PREFERENCES: dict[str, Any] = {
    "schema_version": 1,
    "language": "vi",
    "default_w3_lane": "external_tbl",
    "default_w3_adapter": "tbl",
    "session_habit": "auto",
    "lang_proficiency": "auto",
    "host_environment": None,
    "external_ai_assist": False,
    "external_ai_tools": [],
    "external_ai_preference": None,
    "onboarding_env_captured": False,
    "tool_decisions": {},
    "update_reminder_enabled": True,
    "update_reminder_interval_days": 21,
    "last_update_reminder_at": None,
}

_VALID_PREF_LANES = {"external_tbl", "external_adapter", "agent_direct"}
_VALID_PREF_ADAPTERS = {"tbl", "ainiee", "linguagacha", "galtransl", "generic_csv_md", "custom", "agent_direct"}
_VALID_TOOL_DECISIONS = {"allow", "global_never", "project_only", "defer"}


def validate_user_preferences(raw: Any) -> dict[str, Any]:
    """Merge defaults & strictly validate user_config/USER_PREFERENCES.json without extra schema files."""
    if not isinstance(raw, dict):
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", "USER_PREFERENCES.json must be a JSON object")
    doc = dict(DEFAULT_USER_PREFERENCES)
    doc["external_ai_tools"] = list(DEFAULT_USER_PREFERENCES["external_ai_tools"])
    doc["tool_decisions"] = dict(DEFAULT_USER_PREFERENCES["tool_decisions"])
    for k, v in raw.items():
        if k not in _RETIRED_USER_PREF_KEYS:
            doc[k] = v
    if doc.get("schema_version") != 1:
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", f"Unsupported schema_version: {doc.get('schema_version')!r}")
    if not isinstance(doc.get("language"), str) or not doc["language"].strip():
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", "language must be a non-empty string")
    if doc.get("default_w3_lane") not in _VALID_PREF_LANES:
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", f"Invalid default_w3_lane: {doc.get('default_w3_lane')!r}")
    if doc.get("default_w3_adapter") not in _VALID_PREF_ADAPTERS:
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", f"Invalid default_w3_adapter: {doc.get('default_w3_adapter')!r}")
    host_env = doc.get("host_environment")
    if host_env is not None and (not isinstance(host_env, str) or not host_env.strip()):
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", "host_environment must be non-empty string or null")
    if not isinstance(doc.get("external_ai_assist"), bool):
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", "external_ai_assist must be boolean")
    ext_tools = doc.get("external_ai_tools")
    if not isinstance(ext_tools, list) or any(not isinstance(t, str) or not t.strip() for t in ext_tools):
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", "external_ai_tools must be a list of non-empty strings")
    ext_pref = doc.get("external_ai_preference")
    if ext_pref is not None and not isinstance(ext_pref, (str, dict)):
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", "external_ai_preference must be string, object, or null")
    if not isinstance(doc.get("onboarding_env_captured"), bool):
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", "onboarding_env_captured must be boolean")
    tdec = doc.get("tool_decisions")
    if not isinstance(tdec, dict):
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", "tool_decisions must be an object")
    for tk, tv in tdec.items():
        if not isinstance(tk, str) or not tk.strip() or not isinstance(tv, dict):
            raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", f"Invalid tool_decisions entry: {tk!r}")
        if tv.get("decision") not in _VALID_TOOL_DECISIONS:
            raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", f"Invalid tool decision for {tk!r}: {tv.get('decision')!r}")
    if not isinstance(doc.get("update_reminder_enabled"), bool):
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", "update_reminder_enabled must be boolean")
    iv = doc.get("update_reminder_interval_days")
    if not is_strict_int(iv) or iv < 1 or iv > 365:
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", "update_reminder_interval_days must be int in 1..365")
    last_at = doc.get("last_update_reminder_at")
    if last_at is not None:
        if not isinstance(last_at, str) or not _ISO_DATE_RE.fullmatch(last_at):
            raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", f"last_update_reminder_at must be YYYY-MM-DD or null: {last_at!r}")
        try:
            dt.date.fromisoformat(last_at)
        except ValueError as exc:
            raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", f"Invalid calendar date in last_update_reminder_at: {last_at!r}") from exc
    if "default_independent_qa" in doc and doc["default_independent_qa"] is not None and not isinstance(doc["default_independent_qa"], bool):
        raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", "default_independent_qa must be boolean or null")
    for _bk in ("no_ask_lane", "no_ask_qa"):
        if _bk in doc and not isinstance(doc[_bk], bool):
            raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", f"{_bk} must be boolean")
    nprefs = doc.get("novel_prefs")
    if nprefs is not None:
        if not isinstance(nprefs, dict):
            raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", "novel_prefs must be an object")
        for n_k, n_v in nprefs.items():
            if not isinstance(n_k, str) or not n_k.strip() or not isinstance(n_v, dict):
                raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", f"Invalid novel_prefs entry: {n_k!r}")
            if "default_w3_lane" in n_v and n_v["default_w3_lane"] not in _VALID_PREF_LANES:
                raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", f"Invalid novel_prefs[{n_k}].default_w3_lane")
            if "default_w3_adapter" in n_v and n_v["default_w3_adapter"] not in _VALID_PREF_ADAPTERS:
                raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", f"Invalid novel_prefs[{n_k}].default_w3_adapter")
            for _nbk in ("independent_qa", "no_ask_lane", "no_ask_qa"):
                if _nbk in n_v and n_v[_nbk] is not None and not isinstance(n_v[_nbk], bool):
                    raise NWUError(EXIT_USAGE, "INVALID_USER_PREFERENCES", f"Invalid novel_prefs[{n_k}].{_nbk}")
    return doc


def load_user_preferences(workspace: Path) -> dict[str, Any]:
    pfile = assert_no_junction_escape(workspace / "user_config" / "USER_PREFERENCES.json", workspace)
    if not pfile.is_file():
        return dict(DEFAULT_USER_PREFERENCES)
    return validate_user_preferences(read_json_file(pfile, exit_on_bad_json=EXIT_USAGE))


def save_user_preferences(workspace: Path, prefs: dict[str, Any]) -> dict[str, Any]:
    validated = validate_user_preferences(prefs)
    uc_dir = workspace / "user_config"
    uc_dir.mkdir(parents=True, exist_ok=True)
    lock_p = get_os_lock_dir(workspace) / "user_prefs.lock"
    pfile = assert_no_junction_escape(uc_dir / "USER_PREFERENCES.json", workspace)
    with NonBlockingFileLock(lock_p):
        atomic_write_json(pfile, validated)
    return validated


def has_any_active_batches_workspace(workspace: Path) -> bool:
    """Return True if ANY novel in workspace/novels/ currently has an in-progress batch."""
    novels_root = workspace / "novels"
    if not novels_root.is_dir() or novels_root.is_symlink():
        return False
    for child in sorted(novels_root.iterdir()):
        if child.name in {"_template"} or child.name.startswith(".") or child.is_symlink() or not child.is_dir():
            continue
        ab_p = child / "ACTIVE_BATCHES.json"
        if not ab_p.is_file() or ab_p.is_symlink():
            continue
        try:
            ab = strict_json_loads(read_utf8_strict(ab_p))
            if isinstance(ab, dict) and any(
                isinstance(x, dict) and x.get("status", "in_progress") == "in_progress"
                for x in (ab.get("active_batches") or [])
            ):
                return True
        except Exception:
            # Conservative: unreadable ACTIVE_BATCHES.json treated as busy so reminder never interrupts recovery.
            return True
    return False


def check_offline_update_reminder(
    workspace: Path,
    *,
    seed_only: bool = False,
    today_iso: str | None = None,
    mark_checked: bool = False,
) -> dict[str, Any]:
    """Zero-network, workspace-locked offline update reminder stored in user_config/USER_PREFERENCES.json.

    Under `user_config/.user_prefs.lock`, exactly one concurrent session across all novels can win
    and receive `should_remind=True` per interval because `last_update_reminder_at` is atomically
    stamped BEFORE returning.
    """
    if today_iso is not None:
        if not isinstance(today_iso, str) or not _ISO_DATE_RE.fullmatch(today_iso):
            raise NWUError(EXIT_USAGE, "INVALID_DATE", f"--today must be YYYY-MM-DD, got {today_iso!r}")
        try:
            today_d = dt.date.fromisoformat(today_iso)
        except ValueError as exc:
            raise NWUError(EXIT_USAGE, "INVALID_DATE", f"Invalid --today date: {today_iso!r}") from exc
    else:
        today_d = dt.datetime.now(dt.timezone.utc).date()
    today_s = today_d.isoformat()

    uc_dir = workspace / "user_config"
    uc_dir.mkdir(parents=True, exist_ok=True)
    lock_p = get_os_lock_dir(workspace) / "user_prefs.lock"
    pfile = assert_no_junction_escape(uc_dir / "USER_PREFERENCES.json", workspace)

    try:
        with NonBlockingFileLock(lock_p):
            if pfile.is_file():
                try:
                    raw_p = read_json_file(pfile, exit_on_bad_json=EXIT_USAGE)
                    prefs = validate_user_preferences(raw_p)
                except NWUError:
                    if isinstance(raw_p if "raw_p" in locals() else None, dict):
                        prefs = dict(DEFAULT_USER_PREFERENCES)
                        for k, v in raw_p.items():
                            if k != "last_update_reminder_at" and k not in _RETIRED_USER_PREF_KEYS:
                                prefs[k] = v
                    else:
                        prefs = dict(DEFAULT_USER_PREFERENCES)
            else:
                prefs = dict(DEFAULT_USER_PREFERENCES)

            enabled = bool(prefs.get("update_reminder_enabled", True))
            interval_days = int(prefs.get("update_reminder_interval_days", 21))
            last_raw = prefs.get("last_update_reminder_at")

            if mark_checked:
                prefs["last_update_reminder_at"] = today_s
                atomic_write_json(pfile, prefs)
                return {
                    "should_remind": False,
                    "reason": "marked_checked",
                    "last_update_reminder_at": today_s,
                    "interval_days": interval_days,
                    "network_calls": 0,
                }

            if not last_raw:
                prefs["last_update_reminder_at"] = today_s
                atomic_write_json(pfile, prefs)
                return {
                    "should_remind": False,
                    "reason": "seeded_first_run",
                    "last_update_reminder_at": today_s,
                    "interval_days": interval_days,
                    "network_calls": 0,
                }

            if seed_only:
                return {
                    "should_remind": False,
                    "reason": "seed_only",
                    "last_update_reminder_at": last_raw,
                    "interval_days": interval_days,
                    "network_calls": 0,
                }

            if not enabled:
                return {
                    "should_remind": False,
                    "reason": "disabled",
                    "last_update_reminder_at": last_raw,
                    "interval_days": interval_days,
                    "network_calls": 0,
                }

            try:
                last_d = dt.date.fromisoformat(str(last_raw))
            except ValueError:
                prefs["last_update_reminder_at"] = today_s
                atomic_write_json(pfile, prefs)
                return {
                    "should_remind": False,
                    "reason": "reset_invalid_date",
                    "last_update_reminder_at": today_s,
                    "interval_days": interval_days,
                    "network_calls": 0,
                }

            elapsed = (today_d - last_d).days
            if elapsed < interval_days:
                return {
                    "should_remind": False,
                    "reason": "interval_not_elapsed",
                    "elapsed_days": elapsed,
                    "interval_days": interval_days,
                    "last_update_reminder_at": last_raw,
                    "network_calls": 0,
                }

            if has_any_active_batches_workspace(workspace):
                return {
                    "should_remind": False,
                    "reason": "active_batch_in_progress",
                    "elapsed_days": elapsed,
                    "interval_days": interval_days,
                    "last_update_reminder_at": last_raw,
                    "network_calls": 0,
                }

            prefs["last_update_reminder_at"] = today_s
            atomic_write_json(pfile, prefs)
            msg = (
                f"Gợi ý nhỏ: Đã {elapsed} ngày kể từ lần kiểm tra bản mới gần nhất. "
                "Khi rảnh (không có đợt dịch đang dở), bạn có thể gõ `/upgrade` ở một khung chat mới để AI tự kiểm tra và cập nhật toàn bộ "
                "(hoặc nhắn nếu muốn tắt lời nhắc này)."
            )
            return {
                "should_remind": True,
                "reason": "due",
                "elapsed_days": elapsed,
                "interval_days": interval_days,
                "last_update_reminder_at": today_s,
                "message": msg,
                "network_calls": 0,
            }
    except NWUError as exc:
        if exc.code == "LOCK_BUSY":
            return {"should_remind": False, "reason": "lock_busy", "network_calls": 0}
        raise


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
        "ngồi phịch", "bệt phịch", "rơi phịch", "ngã phịch", "đánh phịch",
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
