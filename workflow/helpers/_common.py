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
    ".agents",
    "capabilities",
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
    r"^\s*(?:\*{2,3}\s*)?(?:chương|chuong|chapter|ch\.|hồi|hoi)\s+([0-9]+)(?:\s*$|\s*[:：.\-—–|].*$)",
    re.IGNORECASE,
)

CN_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "兩": 2, "三": 3,
    "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}
CN_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000, "萬": 10000}


class NWUError(Exception):
    """Structured helper failure carrying an exact NWU exit code."""

    def __init__(self, exit_code: int, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.code = code
        self.message = message
        self.details = details or {}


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


def _active_helpers_path(workspace: Path) -> Path:
    return workspace / "shared" / "system_patches" / ACTIVE_HELPERS_FILE


def _system_lock_path(workspace: Path) -> Path:
    return workspace / "shared" / "system_patches" / SYSTEM_LOCK_FILE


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
    """Acquire shared novel commit lock and recover any pending intents before work."""
    assert_no_junction_escape(novel_dir / "history", novel_dir, code="PATH_CONTAINMENT_VIOLATION")
    lock_path = novel_dir / NOVEL_LOCK_FILE
    assert_no_junction_escape(lock_path, novel_dir, code="PATH_CONTAINMENT_VIOLATION")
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

def chinese_numeral_to_int(text: str) -> int | None:
    """Convert Arabic digits or Chinese numerals (一..九万九千九百九十九) to positive int.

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
    has_any = False
    for ch in s:
        if ch in CN_DIGITS:
            num = CN_DIGITS[ch]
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
                if num == 0 and unit == 10 and section == 0:
                    num = 1
                section += num * unit
                num = 0
        else:
            return None
    if not has_any:
        return None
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


def verify_republish_receipt_shared(
    workspace: Path,
    novel_id: str,
    edition_id: str,
    receipt_path_str: str,
) -> tuple[dict[str, Any], dict[int, str], Path, str]:
    """Shared strict verifier for --ceo-republish-receipt used by BOTH mark-posted AND export w5-zip."""
    rpath = check_input_path(receipt_path_str, workspace, novel_id=novel_id)
    doc = read_json_file(rpath)
    if not isinstance(doc, dict) or doc.get("ceo_approved") is not True:
        raise NWUError(EXIT_CONFLICT, "INVALID_REPUBLISH_RECEIPT", "Republish receipt requires ceo_approved=true")
    if str(doc.get("novel_id", "")).casefold() != novel_id.casefold():
        raise NWUError(EXIT_CONFLICT, "INVALID_REPUBLISH_RECEIPT", "Republish receipt novel_id mismatch")
    if str(doc.get("edition_id", "")).casefold() != edition_id.casefold():
        raise NWUError(EXIT_CONFLICT, "INVALID_REPUBLISH_RECEIPT", "Republish receipt edition_id mismatch")

    chs = doc.get("chapters")
    chapter_map: dict[int, str] = {}
    if isinstance(chs, dict):
        for k, v in chs.items():
            if not str(k).isdigit():
                raise NWUError(EXIT_USAGE, "INVALID_REPUBLISH_RECEIPT", f"Invalid chapter key in republish receipt: {k!r}")
            ch_num = int(k)
            if isinstance(v, dict):
                item_ed = v.get("edition_id")
                if item_ed is not None and str(item_ed).casefold() != edition_id.casefold():
                    continue
                sha = v.get("expected_new_sha")
            elif isinstance(v, str):
                sha = v
            else:
                sha = None
            if not isinstance(sha, str) or not HEX64_RE.match(sha):
                raise NWUError(EXIT_USAGE, "INVALID_REPUBLISH_RECEIPT", f"Invalid expected_new_sha for chapter {ch_num}")
            chapter_map[ch_num] = sha
    elif isinstance(chs, list):
        for item in chs:
            if not isinstance(item, dict):
                raise NWUError(EXIT_USAGE, "INVALID_REPUBLISH_RECEIPT", "Republish receipt chapters[] items must be objects")
            item_ed = item.get("edition_id")
            if item_ed is not None and str(item_ed).casefold() != edition_id.casefold():
                continue
            ch_raw = item.get("canonical_chapter")
            sha = item.get("expected_new_sha")
            if not isinstance(ch_raw, int) or isinstance(ch_raw, bool) or ch_raw < 1:
                raise NWUError(EXIT_USAGE, "INVALID_REPUBLISH_RECEIPT", f"Invalid canonical_chapter in receipt: {ch_raw!r}")
            if not isinstance(sha, str) or not HEX64_RE.match(sha):
                raise NWUError(EXIT_USAGE, "INVALID_REPUBLISH_RECEIPT", f"Invalid expected_new_sha for chapter {ch_raw}")
            chapter_map[ch_raw] = sha
    else:
        raise NWUError(EXIT_USAGE, "INVALID_REPUBLISH_RECEIPT", "Republish receipt requires 'chapters' dict or list")

    return doc, chapter_map, rpath, sha256_file(rpath)


def verify_bridge_guard(
    workspace: Path,
    novel_id: str,
    profile: dict[str, Any],
    edition_id: str,
    chapter_range: dict[str, Any] | None = None,
    bridge_receipt_path: str | None = None,
) -> dict[str, Any]:
    """Enforce Bridge Guard (exit 3 if UNRESOLVED/WITNESS without valid scoped CEO receipt)."""
    editions = {ed["edition_id"].casefold(): ed for ed in profile.get("editions", [])}
    ed_obj = editions.get(edition_id.casefold())
    if ed_obj is None:
        raise NWUError(EXIT_USAGE, "UNKNOWN_EDITION", f"Edition {edition_id!r} not declared in NOVEL_PROFILE.json")

    needs_receipt = (
        profile.get("source_authority_state") == "UNRESOLVED"
        or ed_obj.get("status") != "PRIMARY"
    )
    if not needs_receipt:
        return {"status": "PASS", "source_authority_state": profile["source_authority_state"], "edition_id": ed_obj["edition_id"]}

    if not bridge_receipt_path:
        raise NWUError(
            EXIT_GATE_BLOCKED,
            "BRIDGE_GUARD_BLOCKED",
            f"source_authority_state={profile['source_authority_state']} / edition={ed_obj['edition_id']} ({ed_obj['status']}) requires a valid --bridge-receipt",
        )
    rpath = check_input_path(bridge_receipt_path, workspace, novel_id=novel_id)
    receipt = read_json_file(rpath)
    if not isinstance(receipt, dict):
        raise NWUError(EXIT_GATE_BLOCKED, "BRIDGE_RECEIPT_INVALID", "Bridge receipt must be a JSON object")
    if receipt.get("ceo_approved") is not True:
        raise NWUError(EXIT_GATE_BLOCKED, "BRIDGE_RECEIPT_NOT_APPROVED", "Bridge receipt missing ceo_approved=true")
    if str(receipt.get("novel_id", "")).casefold() != novel_id.casefold():
        raise NWUError(EXIT_GATE_BLOCKED, "BRIDGE_RECEIPT_NOVEL_MISMATCH", "Bridge receipt novel_id mismatch")
    if str(receipt.get("edition_id", "")).casefold() != ed_obj["edition_id"].casefold():
        raise NWUError(EXIT_GATE_BLOCKED, "BRIDGE_RECEIPT_EDITION_MISMATCH", "Bridge receipt edition_id mismatch")

    # Always require valid parseable chapter_range / reserved_range on bridge receipt
    r_rng = receipt.get("chapter_range") or receipt.get("reserved_range")
    if isinstance(r_rng, str):
        try:
            r_parsed = parse_chapter_range(r_rng)
        except NWUError as exc:
            raise NWUError(EXIT_GATE_BLOCKED, "BRIDGE_RECEIPT_INVALID_RANGE", f"Invalid receipt chapter_range: {exc.message}") from exc
        r_start, r_end = r_parsed["start"], r_parsed["end"]
    elif isinstance(r_rng, dict) and is_strict_int(r_rng.get("start")) and is_strict_int(r_rng.get("end")) and 1 <= r_rng["start"] <= r_rng["end"]:
        r_start, r_end = r_rng["start"], r_rng["end"]
    else:
        raise NWUError(EXIT_GATE_BLOCKED, "BRIDGE_RECEIPT_MISSING_RANGE", "Bridge receipt must scope valid chapter_range")

    if chapter_range is not None:
        if not (r_start <= chapter_range["start"] and chapter_range["end"] <= r_end):
            raise NWUError(
                EXIT_GATE_BLOCKED,
                "BRIDGE_RECEIPT_RANGE_MISMATCH",
                f"Bridge receipt range {r_start}-{r_end} does not cover {chapter_range['start']}-{chapter_range['end']}",
            )

    return {
        "status": "PASS",
        "source_authority_state": profile["source_authority_state"],
        "edition_id": ed_obj["edition_id"],
        "bridge_receipt_verified": True,
        "bridge_receipt_sha256": sha256_file(rpath),
    }


def _chapter_unchanged_since_reader_sha(
    batch_dir: Path,
    chapter_id: int,
    recorded_sha: str | None,
    live_reader_sha: str | None,
) -> bool:
    """Verify via Reader delta chain that chapter_id was untouched between recorded_sha and live_reader_sha."""
    if not isinstance(recorded_sha, str) or not HEX64_RE.match(recorded_sha):
        return False
    if not isinstance(live_reader_sha, str) or not HEX64_RE.match(live_reader_sha):
        return False
    if recorded_sha == live_reader_sha:
        return True
    deltas_dir = batch_dir / "history" / "deltas"
    if not deltas_dir.is_dir():
        return False
    adj: dict[str, list[tuple[str, set[int]]]] = {}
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
                adj.setdefault(bsha, []).append((asha, aff_set))
    visited: set[str] = {recorded_sha}
    queue = deque([recorded_sha])
    while queue:
        cur = queue.popleft()
        for nxt, _ in adj.get(cur, ()):
            if nxt == live_reader_sha:
                return True
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    return False


def check_a51_gate(workspace: Path, novel_dir: Path, batch_dir: Path) -> dict[str, Any]:
    """Shared Gate A51 verifier (used by integrity.py check-a51 AND batch.py close).

    Caller MUST hold the shared novel commit lock (and have recovered pending intents).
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

    for bs_key, fname, vcode in (
        ("source_clean_sha", "SOURCE_CLEAN.txt", "A51_SOURCE_CLEAN_SHA_DRIFT"),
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
    releasable_set: set[int] = set(bs["releasable_chapters"])
    chapters_map: dict[str, Any] = bs["chapters"]

    # Global contamination and SELF_REVIEW / BLIND_VI_READER closing-substitution check across ENTIRE ledger
    # (Allows BLIND_VI_READER to OPEN a finding that is later closed by INDEPENDENT PASS, while blocking any substitution as verification/PASS!)
    for idx, rec in enumerate(records, 1):
        if rec.get("verdict") == "BLIND_CONTEXT_CONTAMINATED":
            violations.append(f"A51_BLIND_CONTEXT_CONTAMINATED:L{idx}")
        if rec.get("review_mode") in {"SELF_REVIEW", "BLIND_VI_READER"}:
            is_closing_rec = (
                rec.get("verdict") == "PASS"
                or rec.get("state") == "verified"
                or rec.get("action_status") in {"applied_verified", "kept"}
            )
            if is_closing_rec:
                violations.append(f"A51_REVIEW_SUBSTITUTION_FORBIDDEN:L{idx}:{rec.get('review_mode')}")

    # Track per-chapter radar_done, semantic_reviewed, findings, open warnings, fix loops, patches, summaries
    radar_done_by_ch: dict[int, set[str]] = {}
    semantic_done_by_ch: dict[int, set[str]] = {}
    summary_present = False

    # Open warnings keyed by (ch, finding_id or candidate_key or operation_id)
    warning_status: dict[tuple[int, str], dict[str, Any]] = {}
    # Blocking findings keyed by (ch, finding_id)
    blocking_findings: dict[tuple[int, str], list[dict[str, Any]]] = {}
    blocking_keys: set[tuple[int, str]] = set()
    # Fix loop tracking keyed by (ch, root_issue_id, candidate_key)
    fix_loops: dict[tuple[int, str, str], list[dict[str, Any]]] = {}
    # Applied patches
    applied_patches: list[dict[str, Any]] = []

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

            fid = rec.get("finding_id")
            ckey = rec.get("candidate_key")
            if fid:
                wkey = (ch, fid)
                warning_status[wkey] = rec
                if ckey and (ch, ckey) in warning_status:
                    warning_status[(ch, ckey)] = rec
                if rec.get("blocking_level") in {"A", "B"}:
                    blocking_keys.add((ch, fid))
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
                                and _chapter_unchanged_since_reader_sha(batch_dir, ch, latest.get("reader_readback_sha"), live_reader_sha)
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
            elif ch_state != "verified":
                violations.append(f"A51_CHAPTER_NOT_VERIFIED:{ch}:{ch_state}")
            if ch_entry.get("reviewed_authority_version") != live_auth_ver:
                violations.append(
                    f"A51_CHAPTER_UNDIFFED_AUTHORITY:{ch}:rev={ch_entry.get('reviewed_authority_version')}:live={live_auth_ver}"
                )

        # (1) Must have both radar_done and semantic_reviewed for current input_sha256
        if not ch_in_sha or ch_in_sha not in radar_done_by_ch.get(ch, set()):
            violations.append(f"A51_MISSING_RADAR_DONE:{ch}")
        if not ch_in_sha or ch_in_sha not in semantic_done_by_ch.get(ch, set()):
            violations.append(f"A51_MISSING_SEMANTIC_REVIEWED:{ch}")

    # (3) Zero open warnings in releasable_chapters lacking terminal status
    for (ch, wkey), latest in warning_status.items():
        if ch not in releasable_set:
            continue
        act_st = latest.get("action_status")
        if act_st == "open":
            violations.append(f"A51_OPEN_WARNING_UNRESOLVED:{ch}:{wkey}")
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

    # (4) Every Blocking (A/B) finding on releasable_chapters must have INDEPENDENT + PASS bound to current candidate
    for (ch, fid), recs in blocking_findings.items():
        if ch not in releasable_set:
            continue
        ch_in_sha = (
            pinned_raw0_sha
            if (isinstance(pinned_raw0_sha, str) and HEX64_RE.match(pinned_raw0_sha))
            else chapters_map.get(str(ch), {}).get("input_sha256")
        )
        # Check for forbidden substitution attempts on closing/verified records
        for r in recs:
            if r.get("review_mode") in {"SELF_REVIEW", "BLIND_VI_READER"} and (
                r.get("verdict") == "PASS" or r.get("state") == "verified" or r.get("action_status") in {"applied_verified", "kept"}
            ):
                violations.append(f"A51_BLOCKING_SUBSTITUTION_FORBIDDEN:{ch}:{fid}:{r.get('review_mode')}")
        latest = recs[-1]
        if latest.get("review_mode") != "INDEPENDENT" or latest.get("verdict") != "PASS":
            violations.append(
                f"A51_BLOCKING_NOT_INDEPENDENT_PASS:{ch}:{fid}:mode={latest.get('review_mode')}:verdict={latest.get('verdict')}"
            )
        else:
            pkg_sha = latest.get("review_package_sha256")
            if not isinstance(pkg_sha, str) or not HEX64_RE.match(pkg_sha):
                violations.append(f"A51_BLOCKING_MISSING_REVIEW_PKG_SHA:{ch}:{fid}")
            else:
                # Re-hash on-disk review package/evidence file bound to this INDEPENDENT PASS finding
                ev_ref = latest.get("evidence_ref")
                if not isinstance(ev_ref, str) or not ev_ref.strip() or not vs.is_safe_relative_path(ev_ref):
                    violations.append(f"A51_BLOCKING_MISSING_REVIEW_PKG_FILE:{ch}:{fid}")
                else:
                    ev_path = resolve_real(batch_dir / ev_ref)
                    if not is_within(ev_path, batch_dir) or not ev_path.is_file():
                        violations.append(f"A51_BLOCKING_REVIEW_PKG_NOT_FOUND:{ch}:{fid}:{ev_ref}")
                    elif sha256_file(ev_path) != pkg_sha:
                        violations.append(f"A51_BLOCKING_REVIEW_PKG_SHA_MISMATCH:{ch}:{fid}")
                    else:
                        # Verify review package contents match finding_id and verdict == PASS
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
                        rec_rsha = latest.get("reader_readback_sha")
                        if not pkg_ok:
                            violations.append(f"A51_BLOCKING_REVIEW_PKG_CONTENT_MISMATCH:{ch}:{fid}")
                        else:
                            has_pass = any(
                                d.get("finding_id") == fid
                                and d.get("verdict") == "PASS"
                                and d.get("review_mode") == "INDEPENDENT"
                                and d.get("input_sha256") == ch_in_sha
                                and d.get("reader_readback_sha") == rec_rsha
                                for d in pkg_recs
                            )
                            has_contam = any(
                                d.get("finding_id") == fid and d.get("verdict") == "BLIND_CONTEXT_CONTAMINATED"
                                for d in pkg_recs
                            )
                            if not has_pass or has_contam:
                                violations.append(f"A51_BLOCKING_REVIEW_PKG_CONTENT_MISMATCH:{ch}:{fid}")
            if latest.get("input_sha256") != ch_in_sha:
                violations.append(f"A51_BLOCKING_STALE_INPUT_SHA:{ch}:{fid}")
            if not _chapter_unchanged_since_reader_sha(batch_dir, ch, latest.get("reader_readback_sha"), live_reader_sha):
                violations.append(f"A51_BLOCKING_STALE_READER_SHA:{ch}:{fid}")

    # Check unresolved fix_loop_count >= 2 on releasable_chapters
    for (ch, root_id, ckey), recs in fix_loops.items():
        if ch not in releasable_set:
            continue
        max_loop = max(int(r.get("fix_loop_count", 0)) for r in recs)
        latest = recs[-1]
        if max_loop >= 2:
            resolved = (
                latest.get("review_mode") == "INDEPENDENT"
                and latest.get("verdict") == "PASS"
                and _chapter_unchanged_since_reader_sha(batch_dir, ch, latest.get("reader_readback_sha"), live_reader_sha)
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
        has_live_fix = any(r.get("readback_sha") == live_reader_sha for r in applied_patches)
        has_live_ind = any(
            (r.get("review_mode") == "INDEPENDENT" and r.get("verdict") == "PASS" and r.get("reader_readback_sha") == live_reader_sha)
            for r in records
        )
        if not applied_patches or not (has_live_fix or has_live_ind):
            violations.append("A51_MODIFIED_READER_MISSING_FIX_RECORD")

    if applied_patches:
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
    violations.extend(_check_w4_feedback_queues(novel_dir, batch_dir))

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
        "live_authority_version": live_auth_ver,
        "live_reader_sha": live_reader_sha,
        "ledger_records_checked": len(records),
        "w4_feedback_queues_checked": ["batch", "novel"],
    }


def _check_w4_feedback_queues(novel_dir: Path, batch_dir: Path) -> list[str]:
    """Enforce zero unresolved PENDING target_stage=='W4' items across batch & novel WORKFLOW_FEEDBACK_QUEUE.jsonl."""
    violations: list[str] = []
    terminal_statuses = {"DONE", "DEFERRED", "NO_PROMOTION"}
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

        w4_items: dict[str, tuple[str, int]] = {}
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

            if stage == "W4":
                w4_items[typed_key] = (status, idx)
            elif stage == "" and raw_id and typed_key in w4_items:
                w4_items[typed_key] = (status, idx)

        for (_kind, disp_key), (eff_status, _line_no) in w4_items.items():
            if eff_status not in terminal_statuses:
                violations.append(
                    f"A51_W4_FEEDBACK_PENDING:{scope_label}:{disp_key}:{eff_status or 'MISSING_STATUS'}"
                )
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
                if "__pycache__" in fp.parts or fp.name == ".gitkeep" or fp.suffix == ".pyc" or (fp.name.startswith(".") and ".tmp." in fp.name):
                    continue
                rel = fp.relative_to(root_real).as_posix()
                raw = fp.read_bytes()
                tracked[rel] = {"sha256": sha256_bytes(raw), "bytes": len(raw)}
    return dict(sorted(tracked.items()))


def compute_core_manifest_sha(tracked_files: dict[str, dict[str, Any]]) -> str:
    canonical = json.dumps(tracked_files, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return sha256_bytes(canonical)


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


def add_global_flags(parser: argparse.ArgumentParser, suppress_defaults: bool = False) -> None:
    default_ws = argparse.SUPPRESS if suppress_defaults else str(_DEFAULT_WORKSPACE)
    default_json = argparse.SUPPRESS if suppress_defaults else False
    parser.add_argument("--workspace", default=default_ws, help="NWU workspace root (default: repo root)")
    parser.add_argument("--json", action="store_true", default=default_json, help="Emit JSON output to stdout")
