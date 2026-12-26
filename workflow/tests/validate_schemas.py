"""NWU Stdlib Schema & Authority Validator (WP_AUTHORITY).

Pure Python 3 standard library validator (zero third-party dependencies).
Validates NWU JSON Schemas (Draft 2020-12 core subset incl. propertyNames and
strict \\Z anchoring) plus domain-specific structural and data-safety invariants
for STYLE.yaml, CHAPTER_MAP.csv, workspace, novel, batch and release data.
"""

from __future__ import annotations

import csv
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
WINDOWS_FORBIDDEN_CHARS_RE = re.compile(r'[<>:"|?*\x00-\x1f]')
YAML_FORBIDDEN_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

CORE_ALLOWED_PREFIXES = (
    "README.md", "CONTRIBUTING.md", "LICENSE", "NOTICE", "THIRD_PARTY_LICENSES.md",
    "THIRD_PARTY_NOTICES.json", "tools/export_public_nwu.py",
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
CHAPTER_MAP_CURRENT = CHAPTER_MAP_HEADERS[:7] + ["notes"]

VALID_CHAPTER_MAP_STATUS = {"NORMAL", "TITLE_ONLY", "BODY_MISSING", "ADOPTED_EXTERNAL_POSTED"}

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
    """Accept historical WORKSPACE markers without emitting their retired metadata."""
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["WORKSPACE_NOT_OBJECT"]
    if "external_translation_lane" not in doc:
        return []
    lane = doc["external_translation_lane"]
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





def validate_batch_state_invariants(doc, live_master_sha=None):
    errors = []
    for key in ("novel_id","batch_id","edition_id"):
        if not is_safe_id(doc.get(key,""),max_edition=(key=="edition_id")):
            errors.append(f"BATCH_STATE_UNSAFE_ID:{key}")
    span = doc.get("chapter_range",{})
    start,end = span.get("start",0),span.get("end",0)
    if not 1 <= start <= end:
        errors.append("BATCH_STATE_INVALID_RANGE")
    for name in ("active_chapters",):
        values = doc.get(name,[])
        if values != sorted(set(values)) or any(type(x)!=int or not start<=x<=end for x in values):
            errors.append(f"BATCH_STATE_INVALID_CHAPTERS:{name}")
    seen = set()
    for chunk in doc.get("w3_chunks") or []:
        if not isinstance(chunk,dict) or not is_safe_id(chunk.get("chunk_id","")) or chunk["chunk_id"] in seen:
            errors.append("INVALID_CHUNK_ID")
            continue
        seen.add(chunk["chunk_id"])
        if any(x not in doc["active_chapters"] for x in chunk.get("chapters",[])):
            errors.append("CHUNK_OUTSIDE_SCOPE")
    return errors


def validate_system_versions_invariants(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for relpath in doc.get("tracked_files", {}):
        if not is_core_allowlisted_path(relpath):
            errors.append(f"SYSTEM_VERSIONS_NON_CORE_PATH:{relpath}")
    return errors


def validate_release_manifest_invariants(doc: dict[str, Any]) -> list[str]:
    """Validate Core allowlist on core_files."""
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

    if not core_files:
        errors.append("RELEASE_MANIFEST_EMPTY_CORE_FILES")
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
    if rows[0] not in (CHAPTER_MAP_HEADERS, CHAPTER_MAP_CURRENT):
        return [f"CHAPTER_MAP_BAD_HEADERS:{rows[0]}"]
    seen_keys: set[tuple[str, str]] = set()
    for idx, row in enumerate(rows[1:], 2):
        if len(row) != len(rows[0]):
            errors.append(f"CHAPTER_MAP_BAD_COL_COUNT:{idx}")
            continue
        rec = dict(zip(rows[0], row))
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
        if rows[0] == CHAPTER_MAP_CURRENT:
            if rec["status"] == "ADOPTED_EXTERNAL_POSTED" and not re.fullmatch(r"adopted_external:\s*\S.*", rec["notes"].strip()):
                errors.append(f"CHAPTER_MAP_ADOPTED_EXTERNAL_MISSING_PROOF:{idx}")
            continue
        if rec["posted"] not in {"true", "false"}:
            errors.append(f"CHAPTER_MAP_INVALID_POSTED_BOOL:{idx}:{rec['posted']}")
        if rec["status"] == "ADOPTED_EXTERNAL_POSTED":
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




def load_schema(schemas_dir: Path, name: str, document=None) -> dict[str, Any]:
    if isinstance(document, dict) and document.get("schema_version") == 2 and name in {
        "NOVEL_PROFILE.schema.json", "WORKSPACE.schema.json", "MASTER_GLOSSARY.schema.json"
    }:
        name = name.replace(".schema.json", ".v2.schema.json")
    return strict_json_loads((schemas_dir / name).read_text(encoding="utf-8"))
