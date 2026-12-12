"""NWU Stdlib Schema & Authority Validator (WP_AUTHORITY).

Pure Python 3 standard library validator (zero third-party dependencies).
Validates NWU JSON Schemas (Draft 2020-12 core subset incl. propertyNames and
strict \\Z anchoring) plus domain-specific structural and data-safety invariants
for STYLE.yaml, WORKSPACE.json, NOVEL_PROFILE.json, ACTIVE_BATCHES.json,
BATCH_STATE.json, BATCH_GLOSSARY.json, QA_LEDGER.jsonl, RELEASE_MANIFEST.json,
SYSTEM_VERSIONS.json, TASK_RESULT.json, CHAPTER_MAP.csv, and ISSUES_AND_LESSONS.csv.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
import re
from pathlib import Path
from typing import Any

HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z")
SAFE_ID_RE = re.compile(r"\A[A-Za-z0-9](?:[A-Za-z0-9._-]{0,62}[A-Za-z0-9_-])?\Z")
EDITION_ID_RE = re.compile(r"\A[A-Za-z0-9](?:[A-Za-z0-9._-]{0,38}[A-Za-z0-9_-])?\Z")
ISO_DATE_RE = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
ISO_DATETIME_RE = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})\Z")
WINDOWS_FORBIDDEN_CHARS_RE = re.compile(r'[<>:"|?*\x00-\x1f]')
YAML_FORBIDDEN_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

CORE_ALLOWED_PREFIXES = (
    "AGENTS.md",
    "CLAUDE.md",
    "nwu.py",
    "START_HERE.md",
    "UPGRADE.md",
    "CHANGELOG.md",
    "pyproject.toml",
    "WORKSPACE.json",
    "assets/",
    "docs/",
    "presets/",
    ".agents/",
    "capabilities/",
    "workflow/",
    "shared/",
    "novels/_template/",
)

UNICODE_NEWLINE_OR_BOM_RE = re.compile(r"[\r\n\u0085\u2028\u2029\ufeff]")

BANNED_METADATA_PATTERNS = [
    (re.compile(r"(?<![A-Za-z0-9_])[0-9a-f]{64}(?![A-Za-z0-9_])", re.IGNORECASE), "BANNED_META_SHA256"),
    (re.compile(r"(?<![A-Za-z0-9_])SHA[-_]?256(?![A-Za-z0-9_])", re.IGNORECASE), "BANNED_META_SHA_LABEL"),
    (re.compile(r"(?<![A-Za-z0-9_])GUI_IMPORTED(?![A-Za-z0-9_])", re.IGNORECASE), "BANNED_META_GUI_STATE"),
    (re.compile(r"(?<![A-Za-z0-9_])(?:(?:FILE_READY|BATCH_EFFECTIVE|SEMANTIC_VERIFIED|RELEASE_READY|NWU\s+stage\s+W[1-6])(?![A-Za-z0-9_])|(?:ceo_lock|POSTED)\s*[:=])", re.IGNORECASE), "BANNED_META_WORKFLOW_STATE"),
    (re.compile(r"(?<![A-Za-z0-9_])(CHANGELOG|ISSUE[_-]?ID|(?:ISS|OP|DLT)[_-]\d+)(?![A-Za-z0-9_])", re.IGNORECASE), "BANNED_META_WORKFLOW_ID"),
    (re.compile(r"(?:(?<![A-Za-z0-9_])[A-Za-z]:[/\\]|(?:^|\s)\.\.?[/\\]|(?:novels|batches|workflow|shared|\.agents|capabilities|releases)[/\\]|[/\\][^/\\\s]+\.(?:json|jsonl|yaml|yml|csv|txt|md|py|zip)(?![A-Za-z0-9_]))", re.IGNORECASE), "BANNED_META_PATH"),
]

STYLE_BANNED_PATTERNS = [
    (re.compile(r"(?<![A-Za-z0-9_])[0-9a-f]{64}(?![A-Za-z0-9_])", re.IGNORECASE), "STYLE_BANNED_SHA256"),
    (re.compile(r"(?<![A-Za-z0-9_])SHA[-_]?256(?![A-Za-z0-9_])", re.IGNORECASE), "STYLE_BANNED_SHA_LABEL"),
    (re.compile(r"(?<![A-Za-z0-9_])GUI_IMPORTED(?![A-Za-z0-9_])", re.IGNORECASE), "STYLE_BANNED_GUI_STATE"),
    (re.compile(r"(?<![A-Za-z0-9_])(?:(?:FILE_READY|BATCH_EFFECTIVE|SEMANTIC_VERIFIED|RELEASE_READY|NWU\s+stage\s+W[1-6])(?![A-Za-z0-9_])|(?:ceo_lock|POSTED)\s*[:=])", re.IGNORECASE), "STYLE_BANNED_WORKFLOW_STATE"),
    (re.compile(r"(?<![A-Za-z0-9_])(CHANGELOG|ISSUE[_-]?ID|(?:ISS|OP|DLT)[_-]\d+)(?![A-Za-z0-9_])", re.IGNORECASE), "STYLE_BANNED_WORKFLOW_META"),
    (re.compile(r"(?:(?<![A-Za-z0-9_])[A-Za-z]:[/\\]|(?:^|\s)\.\.?[/\\]|(?:novels|batches|workflow|shared|\.agents|capabilities|releases)[/\\]|[/\\][^/\\\s]+\.(?:json|jsonl|yaml|yml|csv|txt|md|py|zip)(?![A-Za-z0-9_]))", re.IGNORECASE), "STYLE_BANNED_PATH"),
]

CHAPTER_MAP_HEADERS = [
    "canonical_chapter",
    "physical_index",
    "logical_index",
    "publish_index",
    "edition_id",
    "title",
    "status",
    "posted",
    "posted_reader_relpath",
    "chapter_byte_sha256",
    "notes",
]

VALID_CHAPTER_MAP_STATUS = {"NORMAL", "TITLE_ONLY", "BODY_MISSING", "ADOPTED_EXTERNAL_POSTED"}

ISSUES_LESSONS_HEADERS = [
    "issue_id",
    "stage",
    "root_cause_type",
    "owner_job",
    "consumer",
    "status",
    "rule_or_guard_ref",
    "summary",
    "created_at",
    "updated_at",
]

VALID_STAGES = {"W1", "W2", "W3_DIRECT", "W4", "W5", "W6"}
VALID_ISSUE_STATUS = {"OPEN", "IN_PROGRESS", "CLOSED", "DEFERRED", "ERRATA"}

VALID_ROOT_CAUSE_TYPES = {
    "MISSING_RULE",
    "UNLOADED_RULE",
    "TRANSLATOR_IGNORES_RULE",
    "BLIND_DETECTOR",
    "WRONG_ACTIVE_FILE",
}

VALID_OWNER_JOBS = {
    "JOB1_SOURCE",
    "JOB2_TERMINOLOGY",
    "JOB3_REVIEW_ONLY",
    "JOB4_FILE_OPS",
}


def is_safe_id(value: str, allow_template_placeholder: bool = False, max_edition: bool = False) -> bool:
    if allow_template_placeholder and value == "__NOVEL_ID__":
        return True
    if not isinstance(value, str):
        return False
    rx = EDITION_ID_RE if max_edition else SAFE_ID_RE
    if not rx.match(value):
        return False
    if ".." in value or value.endswith("."):
        return False
    stem = value.split(".", 1)[0].upper()
    if stem in WINDOWS_RESERVED_NAMES:
        return False
    return True


def is_safe_relative_path(relpath: str) -> bool:
    if not isinstance(relpath, str) or not relpath or not relpath.strip():
        return False
    if "\n" in relpath or "\r" in relpath or "\x00" in relpath:
        return False
    if relpath.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", relpath):
        return False
    parts = [p for p in re.split(r"[/\\]", relpath) if p != ""]
    if not parts:
        return False
    for part in parts:
        if part in {".", ".."} or ".." in part:
            return False
        if part.endswith(".") or part.endswith(" "):
            return False
        if WINDOWS_FORBIDDEN_CHARS_RE.search(part):
            return False
        stem = part.split(".", 1)[0].upper()
        if stem in WINDOWS_RESERVED_NAMES:
            return False
    return True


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
    return json.loads(
        text,
        object_pairs_hook=_reject_duplicate_json_keys,
        parse_constant=_reject_json_constant,
        parse_float=_parse_finite_float,
    )


def _json_equal(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(_json_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_json_equal(a[k], b[k]) for k in a)
    return a == b


def _strip_win_ext(path_str: str) -> str:
    if path_str.startswith("\\\\?\\UNC\\") or path_str.startswith("\\\\?\\unc\\"):
        return "\\\\" + path_str[8:]
    if path_str.startswith("\\\\?\\") and len(path_str) >= 6 and path_str[5] == ":":
        return path_str[4:]
    return path_str


def _resolve_contained_path(workspace_root: Path, relpath: str) -> Path | None:
    if not is_safe_relative_path(relpath):
        return None
    real_root = _strip_win_ext(os.path.realpath(os.fspath(workspace_root)))
    real_root_nc = os.path.normcase(real_root)
    cur = Path(real_root)
    for part in [p for p in re.split(r"[/\\]", relpath) if p]:
        cur = cur / part
        if os.path.islink(os.fspath(cur)):
            return None
        if os.path.exists(os.fspath(cur)):
            cur_abs_nc = os.path.normcase(_strip_win_ext(os.path.abspath(os.fspath(cur))))
            cur_real_nc = os.path.normcase(_strip_win_ext(os.path.realpath(os.fspath(cur))))
            if cur_abs_nc != cur_real_nc:
                return None
    real_target = _strip_win_ext(os.path.realpath(os.fspath(cur)))
    try:
        if os.path.commonpath([os.path.normcase(real_target), real_root_nc]) != real_root_nc:
            return None
    except ValueError:
        return None
    return Path(real_target)


def is_core_allowlisted_path(relpath: str) -> bool:
    if not is_safe_relative_path(relpath):
        return False
    norm = relpath.replace("\\", "/")
    return any(norm == p or (p.endswith("/") and norm.startswith(p)) for p in CORE_ALLOWED_PREFIXES)


def is_valid_iso_date_or_timestamp(value: str) -> bool:
    val = value.strip()
    if ISO_DATE_RE.match(val):
        try:
            dt.date.fromisoformat(val)
            return True
        except ValueError:
            return False
    if ISO_DATETIME_RE.match(val):
        try:
            dt.datetime.fromisoformat(val.replace("Z", "+00:00"))
            return True
        except ValueError:
            return False
    return False


def _match_strict_pattern(pattern: str, value: str) -> bool:
    strict_pat = pattern[:-1] + r"\Z" if pattern.endswith("$") and not pattern.endswith(r"\$") else pattern
    return re.search(strict_pat, value) is not None


def _check_type(value: Any, expected: str | list[str]) -> bool:
    types = expected if isinstance(expected, list) else [expected]
    for t in types:
        if t == "null" and value is None:
            return True
        if t == "boolean" and isinstance(value, bool):
            return True
        if t == "integer" and isinstance(value, int) and not isinstance(value, bool):
            return True
        if t == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
            return True
        if t == "string" and isinstance(value, str):
            return True
        if t == "array" and isinstance(value, list):
            return True
        if t == "object" and isinstance(value, dict):
            return True
    return False


def _safe_repr(val: Any, max_chars: int = 160) -> str:
    """Return a bounded repr() string so oversized enum/pattern values never blow up diagnostics."""
    s = repr(val)
    if len(s) <= max_chars:
        return s
    omitted = len(s) - max_chars
    return f"{s[:max_chars]}...<truncated {omitted} chars>"


def validate_json_schema(instance: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Validate an instance against a Draft 2020-12 JSON Schema core subset."""
    errors: list[str] = []

    if "type" in schema and not _check_type(instance, schema["type"]):
        errors.append(f"{path}: TYPE_MISMATCH expected {schema['type']}, got {type(instance).__name__}")
        return errors

    if "const" in schema and not _json_equal(instance, schema["const"]):
        errors.append(f"{path}: CONST_MISMATCH expected {_safe_repr(schema['const'])}, got {_safe_repr(instance)}")

    if "enum" in schema and not any(_json_equal(instance, opt) for opt in schema["enum"]):
        errors.append(f"{path}: ENUM_MISMATCH value {_safe_repr(instance)} not in {_safe_repr(schema['enum'], 240)}")

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: MIN_LENGTH expected >= {schema['minLength']}, got {len(instance)}")
        if "pattern" in schema and not _match_strict_pattern(schema["pattern"], instance):
            errors.append(f"{path}: PATTERN_MISMATCH {_safe_repr(instance)} does not match {_safe_repr(schema['pattern'])}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: MINIMUM expected >= {schema['minimum']}, got {instance}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: MAXIMUM expected <= {schema['maximum']}, got {instance}")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: MIN_ITEMS expected >= {schema['minItems']}, got {len(instance)}")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: MAX_ITEMS expected <= {schema['maxItems']}, got {len(instance)}")
        if schema.get("uniqueItems"):
            seen: list[Any] = []
            for item in instance:
                if any(_json_equal(item, prev) for prev in seen):
                    errors.append(f"{path}: UNIQUE_ITEMS duplicate element {_safe_repr(item)}")
                    break
                seen.append(item)
        if "items" in schema and isinstance(schema["items"], dict):
            for idx, item in enumerate(instance):
                errors.extend(validate_json_schema(item, schema["items"], f"{path}[{idx}]"))

    if isinstance(instance, dict):
        props = schema.get("properties", {})
        prop_names_schema = schema.get("propertyNames")
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(f"{path}: MISSING_REQUIRED field '{req}'")
        add_props = schema.get("additionalProperties", True)
        for key, val in instance.items():
            if isinstance(prop_names_schema, dict):
                errors.extend(validate_json_schema(key, prop_names_schema, f"{path}.<key:{key}>"))
            if key in props:
                errors.extend(validate_json_schema(val, props[key], f"{path}.{key}"))
            else:
                if add_props is False:
                    errors.append(f"{path}: ADDITIONAL_PROPERTY_FORBIDDEN '{key}'")
                elif isinstance(add_props, dict):
                    errors.extend(validate_json_schema(val, add_props, f"{path}.{key}"))

    if errors and path == "$":
        hint = format_schema_example_hint(schema)
        if hint:
            errors[0] = f"{errors[0]} | example: {hint}"
    return errors


def format_schema_example_hint(schema: dict[str, Any]) -> str:
    """Return a concise 1-line schema key hint derived from required properties (respecting min/enum/const)."""
    if not isinstance(schema, dict) or schema.get("type") != "object":
        return ""
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    req = schema.get("required") if isinstance(schema.get("required"), list) else []
    sample: dict[str, Any] = {}
    for k in req:
        ps = props.get(k) if isinstance(props.get(k), dict) else {}
        if "const" in ps:
            sample[k] = ps["const"]
        elif isinstance(ps.get("enum"), list) and ps["enum"]:
            sample[k] = ps["enum"][0]
        else:
            t = ps.get("type")
            t0 = t[0] if isinstance(t, list) and t else t
            if t0 == "integer":
                sample[k] = int(ps.get("minimum", 1))
            elif t0 == "number":
                sample[k] = float(ps.get("minimum", 0.0))
            elif t0 == "boolean":
                sample[k] = True
            elif t0 == "array":
                sample[k] = ["<item>"] if int(ps.get("minItems", 0) or 0) > 0 else []
            elif t0 == "object":
                sample[k] = {}
            elif t0 == "null":
                sample[k] = None
            else:
                pat = str(ps.get("pattern") or "")
                if pat == "^[0-9]{4}-[0-9]{2}-[0-9]{2}$":
                    sample[k] = "2026-01-01"
                elif pat == "^[0-9a-f]{64}$":
                    sample[k] = "0" * 64
                else:
                    sample[k] = f"<{k}>"
    if not sample:
        return ""
    rendered = json.dumps(sample, ensure_ascii=False, separators=(",", ":"))
    return rendered if len(rendered) <= 420 else rendered[:417] + "..."


def validate_style_yaml(text: str) -> list[str]:
    """Validate single-key STYLE.yaml (exact literal `translation: |-`, LF-only, no NUL/ctrl chars, 0 level-2 keys, 0 banned metadata)."""
    errors: list[str] = []
    if text.startswith("\ufeff"):
        errors.append("STYLE_BOM_FORBIDDEN")
    if "\r" in text:
        errors.append("STYLE_CR_OR_CRLF_FORBIDDEN")
    if YAML_FORBIDDEN_CTRL_RE.search(text):
        errors.append("STYLE_FORBIDDEN_CONTROL_CHAR")
    lines = text.split("\n")
    non_empty = [ln for ln in lines if ln.strip() and not ln.lstrip().startswith("#")]
    if not non_empty:
        return ["STYLE_EMPTY"]

    top_level_keys: list[str] = []
    block_body_lines: list[str] = []
    comment_lines: list[str] = []
    in_translation_block = False
    block_indent: int | None = None

    for idx, ln in enumerate(lines, 1):
        if not ln.strip():
            if in_translation_block:
                block_body_lines.append("")
            continue
        if ln[0] == "#":
            comment_lines.append(ln)
            if in_translation_block:
                in_translation_block = False
            continue
        if ln[0] != " ":
            m = re.match(r"^([A-Za-z0-9_-]+)\s*:(.*)$", ln)
            if not m:
                errors.append(f"STYLE_INVALID_TOP_LINE:{idx}")
                continue
            key, rest = m.group(1), m.group(2).strip()
            top_level_keys.append(key)
            if key == "translation":
                if rest != "|-":
                    errors.append(f"STYLE_TRANSLATION_MUST_BE_LITERAL_STRIP:{idx}")
                    in_translation_block = False
                else:
                    in_translation_block = True
            else:
                in_translation_block = False
        elif in_translation_block:
            leading_spaces = len(ln) - len(ln.lstrip(" "))
            if block_indent is None:
                if leading_spaces < 2:
                    errors.append(f"STYLE_BLOCK_INDENT_TOO_SMALL:{idx}")
                block_indent = leading_spaces
            elif leading_spaces < block_indent:
                errors.append(f"STYLE_UNEXPECTED_DEDENT_OR_LEVEL2_KEY:{idx}")
            block_body_lines.append(ln[block_indent:] if len(ln) >= block_indent else ln.strip())
        else:
            errors.append(f"STYLE_LEVEL2_KEY_FORBIDDEN:{idx}")

    if top_level_keys != ["translation"]:
        errors.append(f"STYLE_TOP_KEYS_MUST_BE_ONLY_TRANSLATION:{top_level_keys}")

    body = "\n".join(block_body_lines)
    if not body.strip():
        errors.append("STYLE_TRANSLATION_BODY_EMPTY")
    scan_text = body + "\n" + "\n".join(comment_lines)
    for pat, code in STYLE_BANNED_PATTERNS:
        if pat.search(scan_text):
            errors.append(code)

    return errors


def validate_workspace_invariants(doc: dict[str, Any], workspace_root: Path | None = None) -> list[str]:
    """Validate WORKSPACE.json locked W2 ZIP triplet (Gate G5b: BATCH_GLOSSARY.json), G5b parity, and release gates."""
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["WORKSPACE_NOT_OBJECT"]
    lane = doc.get("external_translation_lane", {})
    if not isinstance(lane, dict):
        return ["WORKSPACE_INVALID_LANE"]
    members = lane.get("input_zip_members", [])
    expected_members = {"SOURCE_CLEAN.txt", "BATCH_GLOSSARY.json", "STYLE.yaml"}
    if not (
        isinstance(members, list)
        and len(members) == 3
        and all(isinstance(m, str) for m in members)
        and set(members) == expected_members
    ):
        errors.append(f"WORKSPACE_INVALID_W2_ZIP_MEMBERS:{members}")

    gates = doc.get("gates", {})
    if isinstance(gates, dict):
        wp_status = gates.get("build_wp_status", {})
        g5b_done = bool(gates.get("tbl_fixture_g5b_passed")) or (
            isinstance(wp_status, dict) and wp_status.get("WP_AUTHORITY") == "completed"
        )
        if g5b_done and not bool(lane.get("glossary_member_name_tbl_verified")):
            errors.append("WORKSPACE_G5B_VERIFIED_FLAG_MISMATCH")
        for flag in ("migration_allowed", "runtime_release", "runtime_activation_authorized"):
            if flag in gates and not isinstance(gates.get(flag), bool):
                errors.append(f"WORKSPACE_INVALID_GATE_FLAG_TYPE:{flag}")
        any_activated = any(
            gates.get(flag) is True
            for flag in ("migration_allowed", "runtime_release", "runtime_activation_authorized")
        )
        if any_activated:
            for req_flag in ("tbl_fixture_g5b_passed", "product_root_e2e_g5d_passed", "final_independent_qa_a55_passed"):
                if gates.get(req_flag) is not True:
                    errors.append(f"WORKSPACE_GATE_NOT_PASSED:{req_flag}")
            rel_obj = doc.get("release", {})
            cand_rel = rel_obj.get("candidate_release") if isinstance(rel_obj, dict) else None
            releases_dir = rel_obj.get("releases_dir", "releases") if isinstance(rel_obj, dict) else "releases"
            cand_valid = False
            rdir_valid = False
            if not isinstance(cand_rel, str) or not cand_rel.strip():
                errors.append("WORKSPACE_MISSING_CANDIDATE_RELEASE")
            elif not is_safe_relative_path(cand_rel):
                errors.append(f"WORKSPACE_INVALID_CANDIDATE_RELEASE:{cand_rel!r}")
            else:
                cand_valid = True
            if not isinstance(releases_dir, str) or not is_safe_relative_path(releases_dir):
                errors.append(f"WORKSPACE_INVALID_RELEASES_DIR:{releases_dir!r}")
            else:
                rdir_valid = True
            if workspace_root is not None and cand_valid and rdir_valid:
                man_rel = f"{releases_dir.rstrip('/')}/{cand_rel.strip('/')}/RELEASE_MANIFEST.json"
                man_path = _resolve_contained_path(workspace_root, man_rel)
                if man_path is None:
                    errors.append("WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:path_escape")
                elif not man_path.is_file():
                    errors.append("WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:missing_manifest")
                else:
                    try:
                        man_doc = strict_json_loads(man_path.read_bytes().decode("utf-8", errors="strict"))
                    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
                        man_doc = None
                    if not isinstance(man_doc, dict):
                        errors.append("WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:invalid_json")
                    else:
                        rel_schema = load_schema(Path(__file__).resolve().parents[1] / "schemas", "RELEASE_MANIFEST.schema.json")
                        s_errs = validate_json_schema(man_doc, rel_schema)
                        if s_errs:
                            errors.append(f"WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:schema:{s_errs[0]}")
                        man_errs = validate_release_manifest_invariants(man_doc)
                        if man_errs:
                            errors.append(f"WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:{man_errs[0]}")
                        if man_doc.get("version") != cand_rel:
                            errors.append(f"WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:version_mismatch={man_doc.get('version')!r}")
                        gv = man_doc.get("gates_verified") if isinstance(man_doc.get("gates_verified"), dict) else {}
                        a55_res = gv.get("a55_blind_context_qa")
                        if not isinstance(a55_res, str) or a55_res not in {"PASS", "PASS_WITH_LIMITATIONS"}:
                            errors.append(f"WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:a55={a55_res!r}")
                        for flag in ("migration_allowed", "runtime_release", "runtime_activation_authorized"):
                            if gates.get(flag) is True and man_doc.get(flag) is not True:
                                errors.append(f"WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:flag_mismatch={flag}")
                        a56_ref = man_doc.get("acceptance_receipt_ref")
                        a56_sha = man_doc.get("acceptance_receipt_sha256")
                        if isinstance(a56_ref, str) and isinstance(a56_sha, str):
                            if not is_safe_relative_path(a56_ref):
                                errors.append("WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:invalid_receipt_ref")
                            else:
                                rcpt_path = _resolve_contained_path(workspace_root, a56_ref)
                                if rcpt_path is None:
                                    errors.append("WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:receipt_path_escape")
                                elif not rcpt_path.is_file():
                                    errors.append(f"WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:missing_receipt={a56_ref}")
                                else:
                                    actual_sha = hashlib.sha256(rcpt_path.read_bytes()).hexdigest()
                                    if actual_sha != a56_sha:
                                        errors.append("WORKSPACE_RELEASE_MANIFEST_NOT_APPROVED:receipt_sha_mismatch")
    return errors


def validate_batch_glossary_invariants(doc: dict[str, Any]) -> list[str]:
    """Validate BATCH_GLOSSARY.json zero-metadata leak, single-line trimmed fields, pipe-alias hygiene, and type safety."""
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["BATCH_GLOSSARY_NOT_OBJECT"]
    name = doc.get("name")
    strings_to_check: list[tuple[str, str]] = []
    if isinstance(name, str):
        if not name.strip() or name != name.strip() or UNICODE_NEWLINE_OR_BOM_RE.search(name):
            errors.append("BATCH_GLOSSARY_INVALID_NAME")
        strings_to_check.append(("name", name))
    else:
        errors.append("BATCH_GLOSSARY_INVALID_NAME_TYPE")

    terms = doc.get("terms")
    if not isinstance(terms, list):
        errors.append("BATCH_GLOSSARY_INVALID_TERMS_TYPE")
        return errors

    seen_variants: dict[str, int] = {}
    for idx, term in enumerate(terms):
        if not isinstance(term, dict):
            errors.append(f"BATCH_GLOSSARY_TERM_NOT_OBJECT:terms[{idx}]")
            continue
        for fld in ("category", "source", "target", "gender"):
            if fld in term and term[fld] is not None:
                if not isinstance(term[fld], str):
                    errors.append(f"BATCH_GLOSSARY_INVALID_FIELD_TYPE:terms[{idx}].{fld}")
                else:
                    strings_to_check.append((f"terms[{idx}].{fld}", term[fld]))
        target = term.get("target")
        if isinstance(target, str):
            if not target.strip() or target != target.strip() or UNICODE_NEWLINE_OR_BOM_RE.search(target):
                errors.append(f"BATCH_GLOSSARY_INVALID_TARGET:terms[{idx}].target")
        src = term.get("source")
        if isinstance(src, str):
            if UNICODE_NEWLINE_OR_BOM_RE.search(src):
                errors.append(f"BATCH_GLOSSARY_MULTILINE_OR_BOM_SOURCE:terms[{idx}].source")
            parts = src.split("|")
            local_seen: set[str] = set()
            for part in parts:
                if not part or part != part.strip() or "\ufeff" in part:
                    errors.append(f"BATCH_GLOSSARY_INVALID_PIPE_ALIAS:terms[{idx}].source:{src}")
                    break
                if part in local_seen:
                    errors.append(f"BATCH_GLOSSARY_DUPLICATE_PIPE_ALIAS:terms[{idx}].source:{part}")
                local_seen.add(part)
                if part in seen_variants:
                    errors.append(
                        f"BATCH_GLOSSARY_DUPLICATE_SOURCE_VARIANT:terms[{idx}].source:{part}:first_at={seen_variants[part]}"
                    )
                else:
                    seen_variants[part] = idx
    for field_path, val in strings_to_check:
        for pat, code in BANNED_METADATA_PATTERNS:
            if pat.search(val):
                errors.append(f"BATCH_GLOSSARY_{code}:{field_path}")
    return errors


def validate_novel_profile_invariants(doc: dict[str, Any]) -> list[str]:
    """Check NOVEL_PROFILE.json Bridge Guard, case-insensitive edition consistency, regex compile, and paths."""
    errors: list[str] = []
    if not is_safe_id(doc.get("novel_id", ""), allow_template_placeholder=True):
        errors.append(f"NOVEL_PROFILE_UNSAFE_NOVEL_ID:{doc.get('novel_id')}")
    primary = doc.get("primary_edition_id", "")
    if not is_safe_id(primary, max_edition=True):
        errors.append(f"NOVEL_PROFILE_UNSAFE_PRIMARY_EDITION:{primary}")

    seen_ed_cf: set[str] = set()
    primary_editions: list[str] = []
    for ed in doc.get("editions", []):
        eid = ed.get("edition_id", "")
        if not is_safe_id(eid, max_edition=True):
            errors.append(f"NOVEL_PROFILE_UNSAFE_EDITION_ID:{eid}")
        eid_cf = eid.casefold()
        if eid_cf in seen_ed_cf:
            errors.append(f"NOVEL_PROFILE_DUPLICATE_EDITION_ID:{eid}")
        seen_ed_cf.add(eid_cf)
        if ed.get("status") == "PRIMARY":
            primary_editions.append(eid)
        rel = ed.get("source_relpath", "")
        if not is_safe_relative_path(rel):
            errors.append(f"NOVEL_PROFILE_UNSAFE_SOURCE_RELPATH:{rel}")

    if primary.casefold() not in seen_ed_cf:
        errors.append(f"NOVEL_PROFILE_PRIMARY_EDITION_NOT_FOUND:{primary}")

    if doc.get("source_authority_state") == "PINNED_PRIMARY":
        if len(primary_editions) != 1 or primary_editions[0].casefold() != primary.casefold():
            errors.append(f"NOVEL_PROFILE_PINNED_PRIMARY_MISMATCH:primary={primary}:marked={primary_editions}")

    try:
        ch_rx = re.compile(doc.get("chapter_heading_regex", ""))
        if ch_rx.search("") is not None:
            errors.append("NOVEL_PROFILE_ZERO_WIDTH_REGEX:chapter_heading_regex")
    except re.error as exc:
        errors.append(f"NOVEL_PROFILE_INVALID_REGEX:chapter_heading_regex:{exc}")

    raw_guards = doc.get("false_heading_guards", [])
    if isinstance(raw_guards, list):
        for idx, guard in enumerate(raw_guards):
            if not isinstance(guard, dict) or not isinstance(guard.get("pattern"), str):
                errors.append(f"NOVEL_PROFILE_INVALID_GUARD_OBJECT:false_heading_guards[{idx}]")
                continue
            try:
                g_rx = re.compile(guard["pattern"])
                if g_rx.search("") is not None:
                    errors.append(f"NOVEL_PROFILE_ZERO_WIDTH_REGEX:false_heading_guards[{idx}]")
            except re.error as exc:
                errors.append(f"NOVEL_PROFILE_INVALID_REGEX:false_heading_guards[{idx}]:{exc}")
    else:
        errors.append("NOVEL_PROFILE_INVALID_GUARDS_TYPE")

    an_policy = doc.get("author_note_policy")
    raw_seps = an_policy.get("separator_patterns", []) if isinstance(an_policy, dict) else []
    if isinstance(raw_seps, list):
        for idx, sep in enumerate(raw_seps):
            if not isinstance(sep, str):
                errors.append(f"NOVEL_PROFILE_INVALID_SEPARATOR_TYPE:separator_patterns[{idx}]")
                continue
            try:
                s_rx = re.compile(sep)
                if s_rx.search("") is not None:
                    errors.append(f"NOVEL_PROFILE_ZERO_WIDTH_REGEX:separator_patterns[{idx}]")
            except re.error as exc:
                errors.append(f"NOVEL_PROFILE_INVALID_REGEX:separator_patterns[{idx}]:{exc}")
    elif an_policy is not None:
        errors.append("NOVEL_PROFILE_INVALID_SEPARATOR_LIST_TYPE")

    primary_genre = doc.get("primary_genre")
    if primary_genre is not None and (not isinstance(primary_genre, str) or not primary_genre.strip()):
        errors.append("NOVEL_PROFILE_INVALID_PRIMARY_GENRE")

    mixins = doc.get("secondary_mixins")
    if mixins is not None:
        if not isinstance(mixins, list):
            errors.append("NOVEL_PROFILE_INVALID_SECONDARY_MIXINS_TYPE")
        else:
            if len(mixins) > 2:
                errors.append("NOVEL_PROFILE_TOO_MANY_SECONDARY_MIXINS")
            if len(mixins) > 0 and not (isinstance(primary_genre, str) and primary_genre.strip()):
                errors.append("NOVEL_PROFILE_MIXINS_REQUIRE_PRIMARY_GENRE")
            seen_m: set[str] = set()
            for idx, m in enumerate(mixins):
                if not isinstance(m, str) or not m.strip():
                    errors.append(f"NOVEL_PROFILE_INVALID_SECONDARY_MIXIN:secondary_mixins[{idx}]")
                    continue
                mc = m.casefold()
                if mc in seen_m:
                    errors.append(f"NOVEL_PROFILE_DUPLICATE_SECONDARY_MIXIN:{m}")
                seen_m.add(mc)
                if isinstance(primary_genre, str) and primary_genre.strip() and mc == primary_genre.casefold():
                    errors.append(f"NOVEL_PROFILE_MIXIN_DUPLICATES_PRIMARY_GENRE:{m}")

    w3_cfg = doc.get("w3_chunk_config")
    if isinstance(w3_cfg, dict):
        smin = w3_cfg.get("soft_min_cjk", 3800)
        smax = w3_cfg.get("soft_max_cjk", 4500)
        hsplit = w3_cfg.get("hard_split_chapter_cjk", 7500)
        if isinstance(smin, int) and isinstance(smax, int) and smin > smax:
            errors.append("NOVEL_PROFILE_W3_CHUNK_MIN_EXCEEDS_MAX")
        if isinstance(smax, int) and isinstance(hsplit, int) and smax > hsplit:
            errors.append("NOVEL_PROFILE_W3_CHUNK_MAX_EXCEEDS_HARD_SPLIT")

    eff_cfg = doc.get("effective_config")
    top_snap_sha = doc.get("preset_snapshot_sha256")
    if isinstance(eff_cfg, dict):
        seeded_from = eff_cfg.get("seeded_from")
        if isinstance(seeded_from, dict):
            nested_snap_sha = seeded_from.get("preset_snapshot_sha256")
            if isinstance(top_snap_sha, str) and isinstance(nested_snap_sha, str) and top_snap_sha != nested_snap_sha:
                errors.append("NOVEL_PROFILE_PRESET_SNAPSHOT_SHA_MISMATCH")
        raw_noise = eff_cfg.get("noise_line_patterns")
        if isinstance(raw_noise, list):
            for idx, pat in enumerate(raw_noise):
                if not isinstance(pat, str):
                    errors.append(f"NOVEL_PROFILE_INVALID_NOISE_PATTERN_TYPE:noise_line_patterns[{idx}]")
                    continue
                try:
                    nrx = re.compile(pat)
                    if nrx.search("") is not None:
                        errors.append(f"NOVEL_PROFILE_ZERO_WIDTH_REGEX:noise_line_patterns[{idx}]")
                except re.error as exc:
                    errors.append(f"NOVEL_PROFILE_INVALID_REGEX:noise_line_patterns[{idx}]:{exc}")

    return errors


def validate_active_batches_invariants(doc: dict[str, Any]) -> list[str]:
    """Check Tier-1 invariants: safe IDs, Windows case/dot-normalized uniqueness, start<=end, no overlap per edition."""
    errors: list[str] = []
    if not is_safe_id(doc.get("novel_id", ""), allow_template_placeholder=True):
        errors.append(f"ACTIVE_BATCH_UNSAFE_NOVEL_ID:{doc.get('novel_id')}")
    seen_dirs: set[str] = set()
    seen_bids: set[str] = set()
    ranges_by_edition: dict[str, list[tuple[int, int, str]]] = {}

    for slot in doc.get("active_batches", []):
        bid = slot.get("batch_id", "")
        ed = slot.get("edition_id", "")
        cdir = slot.get("canonical_dir", "")
        if not is_safe_id(bid):
            errors.append(f"ACTIVE_BATCH_UNSAFE_BATCH_ID:{bid}")
        if not is_safe_id(ed, max_edition=True):
            errors.append(f"ACTIVE_BATCH_UNSAFE_EDITION_ID:{ed}")
        bid_norm = bid.rstrip(". ").casefold()
        cdir_norm = "/".join(seg.rstrip(". ") for seg in cdir.replace("\\", "/").split("/")).casefold()
        if bid_norm in seen_bids:
            errors.append(f"ACTIVE_BATCH_DUPLICATE_BATCH_ID:{bid}")
        seen_bids.add(bid_norm)
        if cdir != f"batches/{bid}":
            errors.append(f"ACTIVE_BATCH_CANONICAL_DIR_MISMATCH:{bid}:{cdir}")
        if cdir_norm in seen_dirs:
            errors.append(f"ACTIVE_BATCH_DUPLICATE_CANONICAL_DIR:{cdir}")
        seen_dirs.add(cdir_norm)
        rng = slot.get("reserved_range", {})
        start, end = rng.get("start", 0), rng.get("end", 0)
        if start > end:
            errors.append(f"ACTIVE_BATCH_INVALID_RANGE:{bid}:{start}>{end}")
        ed_cf = ed.casefold()
        for prev_s, prev_e, prev_bid in ranges_by_edition.get(ed_cf, []):
            if not (end < prev_s or start > prev_e):
                errors.append(f"ACTIVE_BATCH_RANGE_OVERLAP:{ed}:{prev_bid}({prev_s}-{prev_e})vs{bid}({start}-{end})")
        ranges_by_edition.setdefault(ed_cf, []).append((start, end, bid))

    return errors


def validate_batch_state_invariants(doc: dict[str, Any], live_master_sha: str | None = None) -> list[str]:
    """Check cross-field invariants on BATCH_STATE.json."""
    errors: list[str] = []
    if not is_safe_id(doc.get("novel_id", "")):
        errors.append(f"BATCH_STATE_UNSAFE_ID:novel_id:{doc.get('novel_id')}")
    if not is_safe_id(doc.get("batch_id", "")):
        errors.append(f"BATCH_STATE_UNSAFE_ID:batch_id:{doc.get('batch_id')}")
    if not is_safe_id(doc.get("edition_id", ""), max_edition=True):
        errors.append(f"BATCH_STATE_UNSAFE_ID:edition_id:{doc.get('edition_id')}")

    rng = doc.get("reserved_range", {})
    start, end = rng.get("start", 0), rng.get("end", 0)
    if start > end:
        errors.append(f"BATCH_STATE_INVALID_RANGE:{start}>{end}")

    active = set(doc.get("active_chapters", []))
    releasable = set(doc.get("releasable_chapters", []))
    hold_set = set(doc.get("chapters_hold", []))
    posted_set = set(doc.get("chapters_posted", []))
    auth_ver = doc.get("authority_version", 0)

    if not releasable.issubset(active):
        errors.append("BATCH_STATE_RELEASABLE_NOT_SUBSET_OF_ACTIVE")
    if not hold_set.isdisjoint(releasable):
        errors.append(f"BATCH_STATE_HOLD_OVERLAPS_RELEASABLE:{sorted(hold_set & releasable)}")
    expected_releasable = active - hold_set
    if releasable != expected_releasable:
        errors.append(
            f"BATCH_STATE_RELEASABLE_MISMATCH:expected={sorted(expected_releasable)}:got={sorted(releasable)}"
        )
    for ch in active | hold_set | posted_set:
        if not (start <= ch <= end):
            errors.append(f"BATCH_STATE_CHAPTER_OUTSIDE_RANGE:{ch}")

    if doc.get("last_diffed_authority_version", 0) > auth_ver:
        errors.append("BATCH_STATE_LAST_DIFFED_EXCEEDS_AUTHORITY_VERSION")

    chapters_map = doc.get("chapters", {})
    for ch in sorted(active):
        if str(ch) not in chapters_map:
            errors.append(f"BATCH_STATE_ACTIVE_CHAPTER_MISSING_ENTRY:{ch}")

    hold_from_map: set[int] = set()
    for ch_key, ch_obj in chapters_map.items():
        st = ch_obj.get("state")
        ch_num = int(ch_key) if ch_key.isdigit() else None
        if ch_obj.get("reviewed_authority_version", 0) > auth_ver:
            errors.append(f"BATCH_STATE_CHAPTER_FUTURE_AUTHORITY_VERSION:{ch_key}")
        if st in {"radar_done", "semantic_reviewed", "patched", "verified"}:
            in_sha = ch_obj.get("input_sha256")
            if not isinstance(in_sha, str) or not HEX64_RE.match(in_sha):
                errors.append(f"BATCH_STATE_CHAPTER_MISSING_INPUT_SHA:{ch_key}:{st}")
        if st == "excluded" and ch_num is not None:
            if ch_num in active or ch_num in releasable:
                errors.append(f"BATCH_STATE_EXCLUDED_IN_ACTIVE_OR_RELEASABLE:{ch_num}")
        if st == "hold":
            if ch_num is not None:
                hold_from_map.add(ch_num)
            ref = ch_obj.get("hold_receipt_ref")
            if not isinstance(ref, str) or not ref.strip() or not is_safe_relative_path(ref):
                errors.append(f"BATCH_STATE_HOLD_MISSING_RECEIPT:{ch_key}")
    if hold_from_map != hold_set:
        errors.append(f"BATCH_STATE_HOLD_LIST_MISMATCH:{sorted(hold_from_map)}vs{sorted(hold_set)}")

    if doc.get("batch_glossary_sha") is not None:
        if not doc.get("lineage_proven"):
            errors.append("BATCH_STATE_LINEAGE_NOT_PROVEN")
        if not doc.get("master_sha256"):
            errors.append("BATCH_STATE_MISSING_MASTER_SHA")
        elif live_master_sha and doc["master_sha256"] != live_master_sha:
            errors.append("BATCH_STATE_MASTER_SHA_MISMATCH")

    if doc.get("raw0_sha") is not None:
        if not doc.get("source_clean_sha"):
            errors.append("BATCH_STATE_RAW0_MISSING_SOURCE_CLEAN_SHA")
        if not doc.get("batch_glossary_sha"):
            errors.append("BATCH_STATE_RAW0_MISSING_BATCH_GLOSSARY_SHA")
        if not doc.get("master_sha256"):
            errors.append("BATCH_STATE_RAW0_MISSING_MASTER_SHA")
        if not doc.get("lineage_proven"):
            errors.append("BATCH_STATE_RAW0_LINEAGE_NOT_PROVEN")
        if not doc.get("delivery_id") or not is_safe_id(doc["delivery_id"]):
            errors.append("BATCH_STATE_RAW0_MISSING_DELIVERY_ID")
        if not doc.get("style_yaml_sha") or not doc.get("style_yaml_sha_at_raw0"):
            errors.append("BATCH_STATE_RAW0_MISSING_STYLE_SNAPSHOT_SHA")
        elif doc.get("style_yaml_sha") != doc.get("style_yaml_sha_at_raw0"):
            errors.append("BATCH_STATE_STYLE_MUTATED_AFTER_RAW0")
        if not doc.get("reader_current_sha"):
            errors.append("BATCH_STATE_RAW0_MISSING_READER_CURRENT_SHA")

    raw0_origin = doc.get("raw0_origin")
    w3_lane = doc.get("w3_lane")
    if raw0_origin == "w3_direct" and w3_lane == "external_tbl":
        errors.append("BATCH_STATE_RAW0_ORIGIN_LANE_CONFLICT")
    if raw0_origin == "external_tbl" and w3_lane == "agent_direct":
        errors.append("BATCH_STATE_RAW0_ORIGIN_LANE_CONFLICT")

    w3_chunks = doc.get("w3_chunks")
    if isinstance(w3_chunks, list):
        seen_cids: set[str] = set()
        for idx, ch_item in enumerate(w3_chunks):
            if not isinstance(ch_item, dict):
                errors.append(f"BATCH_STATE_W3_CHUNK_NOT_OBJECT:{idx}")
                continue
            cid = str(ch_item.get("chunk_id", ""))
            if cid in seen_cids:
                errors.append(f"BATCH_STATE_W3_DUPLICATE_CHUNK_ID:{cid}")
            seen_cids.add(cid)
            for cnum in ch_item.get("chapters", []):
                if isinstance(cnum, int) and not isinstance(cnum, bool) and not (start <= cnum <= end):
                    errors.append(f"BATCH_STATE_W3_CHUNK_CHAPTER_OUTSIDE_RANGE:{cid}:{cnum}")
            if ch_item.get("status") == "validated":
                out_sha = ch_item.get("output_sha256")
                att = ch_item.get("attempt_id", 0)
                if not isinstance(out_sha, str) or not HEX64_RE.match(out_sha):
                    errors.append(f"BATCH_STATE_W3_VALIDATED_MISSING_SHA:{cid}")
                if not isinstance(att, int) or isinstance(att, bool) or att < 1:
                    errors.append(f"BATCH_STATE_W3_VALIDATED_INVALID_ATTEMPT:{cid}")
            ch_metrics = ch_item.get("metrics")
            if isinstance(ch_metrics, dict) and "continuity_pin" in ch_metrics and ch_metrics["continuity_pin"] is not None:
                cpin = ch_metrics["continuity_pin"]
                valid_seam_modes = {
                    "batch_start",
                    "validated_vi_tail",
                    "continuous_session_in_order",
                    "parallel_frozen_source_tail",
                    "unvalidated_prior",
                }
                seam_mode = cpin.get("seam_mode") if isinstance(cpin, dict) else None
                w4_req = cpin.get("w4_seam_check_required") if isinstance(cpin, dict) else None
                exec_mode = ch_item.get("execution_mode")
                if (
                    not isinstance(cpin, dict)
                    or not isinstance(seam_mode, str)
                    or seam_mode not in valid_seam_modes
                    or not isinstance(w4_req, bool)
                    or w4_req != (seam_mode == "parallel_frozen_source_tail")
                    or (exec_mode is not None and not isinstance(exec_mode, str))
                    or (isinstance(exec_mode, str) and exec_mode in {"sequential", "continuous_work_order"} and seam_mode == "unvalidated_prior")
                ):
                    errors.append(f"BATCH_STATE_W3_INVALID_CONTINUITY_PIN:{cid}")
                else:
                    p_pins = cpin.get("provisional_newterms_pins")
                    if p_pins is not None:
                        if not isinstance(p_pins, list) or any(
                            not isinstance(pe, dict)
                            or not isinstance(pe.get("chunk_id"), str)
                            or not pe.get("chunk_id").strip()
                            or (
                                pe.get("newterms_sha256") is not None
                                and (not isinstance(pe.get("newterms_sha256"), str) or not HEX64_RE.match(pe["newterms_sha256"]))
                            )
                            for pe in p_pins
                        ):
                            errors.append(f"BATCH_STATE_W3_INVALID_CONTINUITY_PIN:{cid}")
                    if "provisional_newterms_digest_sha256" in cpin:
                        p_dig = cpin.get("provisional_newterms_digest_sha256")
                        p_up = cpin.get("provisional_newterms_pinned_up_to")
                        p_cnt = cpin.get("provisional_newterms_count")
                        if p_dig is not None and (not isinstance(p_dig, str) or not HEX64_RE.match(p_dig)):
                            errors.append(f"BATCH_STATE_W3_INVALID_CONTINUITY_PIN:{cid}")
                        if p_up is not None and (not isinstance(p_up, str) or not p_up.strip()):
                            errors.append(f"BATCH_STATE_W3_INVALID_CONTINUITY_PIN:{cid}")
                        if not isinstance(p_cnt, int) or isinstance(p_cnt, bool) or p_cnt < 0:
                            errors.append(f"BATCH_STATE_W3_INVALID_CONTINUITY_PIN:{cid}")

    return errors


def validate_qa_ledger_record_invariants(rec: dict[str, Any]) -> list[str]:
    """Check record-type chapter binding, receipts, fix-loop keys, Blocking review & contamination."""
    errors: list[str] = []
    if rec.get("verdict") == "BLIND_CONTEXT_CONTAMINATED":
        errors.append("QA_LEDGER_BLIND_CONTEXT_CONTAMINATED")

    state = rec.get("state")
    action = rec.get("action")
    action_status = rec.get("action_status")

    # chapter_id=None allowed ONLY for batch-level summary or NO_PROMOTION records
    is_batch_level = state == "summary" or action == "NO_PROMOTION"
    if not is_batch_level and rec.get("chapter_id") is None:
        errors.append(f"QA_LEDGER_MISSING_CHAPTER_ID:{state}:{action}")

    if state in {"radar_done", "semantic_reviewed"}:
        if rec.get("chapter_id") is None or not rec.get("input_sha256"):
            errors.append(f"QA_LEDGER_STATE_MISSING_CHAPTER_OR_INPUT_SHA:{state}")

    if action_status in {"hold_receipted", "unresolved_receipted"}:
        ev = rec.get("evidence_ref")
        if not isinstance(ev, str) or not ev.strip() or not is_safe_relative_path(ev):
            errors.append(f"QA_LEDGER_MISSING_RECEIPT_EVIDENCE:{action_status}")

    if action_status == "applied_verified":
        if not rec.get("readback_sha"):
            errors.append("QA_LEDGER_APPLIED_VERIFIED_MISSING_READBACK_SHA")

    if rec.get("fix_loop_count", 0) > 0:
        if not rec.get("root_issue_id") or not rec.get("candidate_key"):
            errors.append("QA_LEDGER_FIX_LOOP_MISSING_KEY_PAIR")

    is_blocking = rec.get("blocking_level") in {"A", "B"}
    is_closed_non_hold = state == "verified" or action_status in {"applied_verified", "kept"}
    if is_blocking and is_closed_non_hold:
        if rec.get("review_mode") != "INDEPENDENT":
            errors.append(f"QA_LEDGER_BLOCKING_NOT_INDEPENDENT:{rec.get('review_mode')}")
        if rec.get("verdict") != "PASS":
            errors.append(f"QA_LEDGER_BLOCKING_VERDICT_NOT_PASS:{rec.get('verdict')}")
        if (
            not rec.get("finding_id")
            or not rec.get("input_sha256")
            or not rec.get("review_package_sha256")
            or not rec.get("reader_readback_sha")
        ):
            errors.append("QA_LEDGER_BLOCKING_MISSING_VERIFICATION_BINDINGS")
    return errors


def validate_system_versions_invariants(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for relpath in doc.get("tracked_files", {}):
        if not is_core_allowlisted_path(relpath):
            errors.append(f"SYSTEM_VERSIONS_NON_CORE_PATH:{relpath}")
    return errors


def validate_release_manifest_invariants(doc: dict[str, Any]) -> list[str]:
    """Validate Core allowlist on core_files and gate/report bindings on release/activation flags."""
    if not isinstance(doc, dict):
        return ["RELEASE_MANIFEST_NOT_OBJECT"]
    errors: list[str] = []
    core_files = doc.get("core_files")
    if not isinstance(core_files, dict):
        errors.append("RELEASE_MANIFEST_INVALID_CORE_FILES")
        core_files_dict: dict[str, Any] = {}
    else:
        core_files_dict = core_files
        for relpath in core_files_dict:
            if not is_core_allowlisted_path(relpath):
                errors.append(f"RELEASE_MANIFEST_NON_CORE_PATH:{relpath}")

    gates_raw = doc.get("gates_verified")
    if not isinstance(gates_raw, dict):
        errors.append("RELEASE_MANIFEST_INVALID_GATES_VERIFIED")
        gates: dict[str, Any] = {}
    else:
        gates = gates_raw
    for flag in ("migration_allowed", "runtime_release", "runtime_activation_authorized"):
        if flag in doc and not isinstance(doc.get(flag), bool):
            errors.append(f"RELEASE_MANIFEST_INVALID_FLAG_TYPE:{flag}")
    any_activated = any(
        doc.get(flag) is True
        for flag in ("migration_allowed", "runtime_release", "runtime_activation_authorized")
    )
    if any_activated:
        if isinstance(core_files, dict) and not core_files_dict:
            errors.append("RELEASE_MANIFEST_EMPTY_CORE_FILES")
        if isinstance(gates_raw, dict):
            for req_gate in ("g5b_tbl_fixture", "g5c_helpers_windows", "g5d_product_root_e2e"):
                if gates.get(req_gate) != "PASS":
                    errors.append(f"RELEASE_MANIFEST_GATE_NOT_PASSED:{req_gate}:{gates.get(req_gate)}")
            a55_val = gates.get("a55_blind_context_qa")
            if not isinstance(a55_val, str) or a55_val not in {"PASS", "PASS_WITH_LIMITATIONS"}:
                errors.append(f"RELEASE_MANIFEST_A55_NOT_PASSED:{a55_val}")
        qa_sha = doc.get("post_build_qa_report_sha256")
        if not isinstance(qa_sha, str) or not HEX64_RE.match(qa_sha):
            errors.append("RELEASE_MANIFEST_MISSING_QA_REPORT_SHA")
        a56_ref = doc.get("acceptance_receipt_ref")
        if not isinstance(a56_ref, str) or not a56_ref.strip() or not is_safe_relative_path(a56_ref):
            errors.append("RELEASE_MANIFEST_MISSING_A56_RECEIPT_REF")
        a56_sha = doc.get("acceptance_receipt_sha256")
        if not isinstance(a56_sha, str) or not HEX64_RE.match(a56_sha):
            errors.append("RELEASE_MANIFEST_MISSING_A56_RECEIPT_SHA")
    return errors


def validate_task_result_invariants(
    doc: dict[str, Any],
    allowed_staging_root: str | None = None,
    *,
    workspace_root: Path | None = None,
    artifact_verifier: Any = None,
    verified_connector_receipts: dict[str, str] | None = None,
    egress_approved_tools: set[str] | frozenset[str] = frozenset(),
    egress_approved_refs: dict[str, set[str] | frozenset[str]] | None = None,
) -> list[str]:
    """Validate staging output paths are safe and strictly contained inside a staging directory (never canonical)."""
    errors: list[str] = []
    norm_root = allowed_staging_root.replace("\\", "/").rstrip("/") if allowed_staging_root else None
    for idx, item in enumerate(doc.get("staging_outputs", [])):
        rel = item.get("path", "")
        if not is_safe_relative_path(rel):
            errors.append(f"TASK_RESULT_UNSAFE_STAGING_PATH:{idx}:{rel}")
            continue
        norm = rel.replace("\\", "/")
        parts = norm.split("/")
        if norm_root is not None:
            if not (norm.startswith(norm_root + "/")):
                errors.append(f"TASK_RESULT_OUTSIDE_ALLOWED_STAGING:{idx}:{rel}")
        else:
            if "staging" not in parts and not norm.startswith("shared/system_patches/pending/"):
                errors.append(f"TASK_RESULT_NOT_IN_STAGING:{idx}:{rel}")
    if any(doc.get(k) for k in ("selected_tools", "tool_omission_rationale", "tool_receipts")):
        from workflow.helpers.tool_obligations import validate_tool_obligations  # noqa: PLC0415

        t_res = validate_tool_obligations(
            selected_tools=doc.get("selected_tools") or (),
            tool_omission_rationale=doc.get("tool_omission_rationale") or (),
            tool_receipts=doc.get("tool_receipts") or (),
            require_receipts=True,
            workspace_root=workspace_root,
            artifact_verifier=artifact_verifier,
            verified_connector_receipts=verified_connector_receipts,
            egress_approved_tools=egress_approved_tools,
            egress_approved_refs=egress_approved_refs,
        )
        for err in t_res["errors"]:
            errors.append(f"TASK_RESULT_TOOL_OBLIGATION:{err}")
    return errors


def validate_chapter_map_csv(text: str) -> list[str]:
    """Validate CHAPTER_MAP.csv using strict CSV parsing, safe IDs, indices, status, composite key & POSTED fields."""
    errors: list[str] = []
    try:
        rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    except csv.Error as exc:
        return [f"CHAPTER_MAP_CSV_PARSE_ERROR:{exc}"]
    if not rows:
        return ["CHAPTER_MAP_EMPTY"]
    if rows[0] != CHAPTER_MAP_HEADERS:
        return [f"CHAPTER_MAP_BAD_HEADERS:{rows[0]}"]
    seen_keys: set[tuple[str, str]] = set()
    for idx, row in enumerate(rows[1:], 2):
        if len(row) != len(CHAPTER_MAP_HEADERS):
            errors.append(f"CHAPTER_MAP_BAD_COL_COUNT:{idx}")
            continue
        rec = dict(zip(CHAPTER_MAP_HEADERS, row))
        if not is_safe_id(rec["edition_id"], max_edition=True):
            errors.append(f"CHAPTER_MAP_UNSAFE_EDITION_ID:{idx}:{rec['edition_id']}")
        for int_col in ("canonical_chapter", "physical_index", "logical_index", "publish_index"):
            if not re.match(r"\A[1-9][0-9]*\Z", rec[int_col]):
                errors.append(f"CHAPTER_MAP_INVALID_INDEX:{idx}:{int_col}:{rec[int_col]}")
        key = (rec["edition_id"].casefold(), rec["canonical_chapter"])
        if key in seen_keys:
            errors.append(f"CHAPTER_MAP_DUPLICATE_EDITION_CHAPTER:{rec['edition_id']}:{rec['canonical_chapter']}")
        seen_keys.add(key)
        if rec["status"] not in VALID_CHAPTER_MAP_STATUS:
            errors.append(f"CHAPTER_MAP_INVALID_STATUS:{idx}:{rec['status']}")
        if rec["posted"] not in {"true", "false"}:
            errors.append(f"CHAPTER_MAP_INVALID_POSTED_BOOL:{idx}:{rec['posted']}")
        if rec["status"] == "ADOPTED_EXTERNAL_POSTED":
            if rec["posted"] != "true":
                errors.append(f"CHAPTER_MAP_ADOPTED_EXTERNAL_MUST_BE_POSTED:{idx}")
            if rec["posted_reader_relpath"] != "":
                errors.append(f"CHAPTER_MAP_ADOPTED_EXTERNAL_NONEMPTY_RELPATH:{idx}")
            if rec["chapter_byte_sha256"] != "":
                errors.append(f"CHAPTER_MAP_ADOPTED_EXTERNAL_NONEMPTY_SHA:{idx}")
            notes_val = rec["notes"].strip()
            if not notes_val.startswith("adopted_external:") or not notes_val[len("adopted_external:"):].strip():
                errors.append(f"CHAPTER_MAP_ADOPTED_EXTERNAL_MISSING_PROOF:{idx}")
        elif rec["posted"] == "true":
            if not is_safe_relative_path(rec["posted_reader_relpath"]):
                errors.append(f"CHAPTER_MAP_POSTED_INVALID_RELPATH:{idx}")
            if not HEX64_RE.match(rec["chapter_byte_sha256"]):
                errors.append(f"CHAPTER_MAP_POSTED_INVALID_SHA:{idx}")
    return errors


def validate_issues_lessons_csv(text: str) -> list[str]:
    """Validate ISSUES_AND_LESSONS.csv using strict CSV parsing, enums, real calendar dates, and CLOSED evidence."""
    errors: list[str] = []
    try:
        rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    except csv.Error as exc:
        return [f"ISSUES_CSV_PARSE_ERROR:{exc}"]
    if not rows:
        return ["ISSUES_CSV_EMPTY"]
    if rows[0] != ISSUES_LESSONS_HEADERS:
        return [f"ISSUES_CSV_BAD_HEADERS:{rows[0]}"]
    seen_ids: set[str] = set()
    for idx, row in enumerate(rows[1:], 2):
        if len(row) != len(ISSUES_LESSONS_HEADERS):
            errors.append(f"ISSUES_CSV_BAD_COL_COUNT:{idx}")
            continue
        rec = dict(zip(ISSUES_LESSONS_HEADERS, row))
        if not is_safe_id(rec["issue_id"]) or rec["issue_id"].casefold() in seen_ids:
            errors.append(f"ISSUES_CSV_INVALID_OR_DUP_ID:{idx}:{rec['issue_id']}")
        seen_ids.add(rec["issue_id"].casefold())
        if rec["stage"] not in VALID_STAGES:
            errors.append(f"ISSUES_CSV_INVALID_STAGE:{idx}:{rec['stage']}")
        if rec["root_cause_type"] not in VALID_ROOT_CAUSE_TYPES:
            errors.append(f"ISSUES_CSV_INVALID_ROOT_CAUSE:{idx}:{rec['root_cause_type']}")
        if rec["owner_job"] not in VALID_OWNER_JOBS:
            errors.append(f"ISSUES_CSV_INVALID_OWNER_JOB:{idx}:{rec['owner_job']}")
        if not rec["consumer"].strip():
            errors.append(f"ISSUES_CSV_MISSING_CONSUMER:{idx}")
        if rec["status"] not in VALID_ISSUE_STATUS:
            errors.append(f"ISSUES_CSV_INVALID_STATUS:{idx}:{rec['status']}")
        if not rec["summary"].strip():
            errors.append(f"ISSUES_CSV_MISSING_SUMMARY:{idx}")
        if not is_valid_iso_date_or_timestamp(rec["created_at"]):
            errors.append(f"ISSUES_CSV_INVALID_CREATED_AT:{idx}:{rec['created_at']}")
        if not is_valid_iso_date_or_timestamp(rec["updated_at"]):
            errors.append(f"ISSUES_CSV_INVALID_UPDATED_AT:{idx}:{rec['updated_at']}")
        if rec["status"] == "CLOSED" and not rec["rule_or_guard_ref"].strip():
            errors.append(f"ISSUES_CSV_CLOSED_MISSING_RULE_REF:{idx}")
    return errors


def load_schema(schemas_dir: Path, name: str) -> dict[str, Any]:
    return strict_json_loads((schemas_dir / name).read_text(encoding="utf-8"))
