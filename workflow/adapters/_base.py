"""Base contract and shared glossary semantic validator for NWU W3 adapters (100% stdlib)."""

from __future__ import annotations

from workflow.helpers.terms import normalize_watch
import abc
import hashlib
from pathlib import Path
from typing import Any, Callable, Iterable

import re
VALID_CAST_GENDERS = frozenset({"male", "female", "neutral"})


def watch_matches_term(watch_item: dict, term: dict) -> bool:
    """A pinned ID must agree with the supplied names. Legacy rows match by name."""
    names = set(forms(watch_item))
    wid = str(watch_item.get("canonical_id") or "").strip()
    tid = str(term.get("canonical_id") or "").strip()
    if wid and tid:
        return wid == tid and (not names or bool(names.intersection(forms(term))))
    return bool(names.intersection(forms(term)))


def forms(term):
    primary = term.get("source") or term.get("term_cn") or term.get("term_source") or ""
    return list(dict.fromkeys(s.strip() for part in [primary, *(term.get("source_variants") or term.get("variants") or [])]
                              if isinstance(part,str) for s in part.split("|") if s.strip()))


def present(token, text):
    if not token or token not in text:
        return False
    # Latin names must not create phantom cast inside longer names. Han script runs are unsegmented.
    left = r"(?<![A-Za-zÀ-ÖØ-öø-ÿĀ-žẠ-ỹ0-9_])" if token[0].isascii() and token[0].isalnum() else ""
    right = r"(?![A-Za-zÀ-ÖØ-öø-ÿĀ-žẠ-ỹ0-9_])" if token[-1].isascii() and token[-1].isalnum() else ""
    return not (left or right) or re.search(left+re.escape(token)+right,text) is not None


def always_inject_cast_gender_block(terms, *, source_text=None):
    rows = []
    for term in active_projected_terms(terms,source_text=source_text,include_branch_c=True):
        gender = term.get("gender")
        category = str(term.get("category") or "").strip().lower().removeprefix("entity.").split(".",1)[0]
        if gender == "not_applicable" or (category not in {"character","person"} if category else gender not in VALID_CAST_GENDERS):
            continue
        names = [s for s in forms(term) if source_text is None or present(s,source_text)]
        condition = " · only for this character" if term.get("decision_status")=="branch_c_watchlist" else ""
        rows.append(f"- {term['target']} ({' | '.join(names)}): {gender or 'unknown'}{condition}")
    return "# CAST - CHARACTER GENDERS\n" + "\n".join(dict.fromkeys(rows)) + "\n" if rows else ""


def active_projected_terms(
    master_terms: list[dict[str, Any]],
    *,
    source_text: str | None = None,
    include_branch_c: bool = False,
) -> list[dict[str, Any]]:
    """Filter active non-deprecated terms (omitting Branch C short forms by default)."""
    selected: list[dict[str, Any]] = []
    for term in master_terms:
        if not isinstance(term, dict):
            continue
        status = term.get("decision_status", "approved")
        if status == "deprecated":
            continue
        if status == "branch_c_watchlist" and not include_branch_c:
            continue
        if source_text is not None:
            if not any(present(c,source_text) for c in forms(term)):
                continue
        selected.append(term)
    selected.sort(key=lambda t: (-len(str(t.get("source", ""))), str(t.get("canonical_id", "")), str(t.get("source", ""))))
    return selected


def sense_notes(term):
    """Conditions shared by the external brief and scene window."""
    senses = term.get("senses") or []
    for sense in senses:
        meaning = sense["meaning"].strip()
        if len(senses) == 1 and meaning == term["target"] and sense.get("usage_type") in {"proper", "proper_noun"}:
            continue
        yield f"{sense.get('sense_id', '')} {sense.get('usage_type', 'Sense')}: {meaning}".strip()
    guards = term.get("negative_guards") or []
    if guards:
        yield "Avoid: " + "; ".join(guards)


def _app_remark(text, source, target):
    """Remove only whole administrative fragments. Projected usage follows ' · '."""
    redundant = {target, f"{source} → {target}", f"{source} -> {target}", f"{source} = {target}"}
    admin = (r"(?:chờ Main tra|pending (?:Main )?review|[\w.-]+_TERM_\d+|"
             r"(?:auto[- ]?)?(?:imported|migrated)(?: from (?:legacy|v\d+(?:\.\d+)*|MASTER_GLOSSARY(?:\.json)?))?|"
             r"(?:nhập|di chuyển) từ (?:bản cũ|v\d+(?:\.\d+)*))[.!]?")
    notes = []
    for fragment in text.split(" · "):
        part = re.sub(r"(?i)(?:^|\s*\|\s*)(?:prior:\s*)?migrated from historical milestones\b[^|]*",
                      "", fragment).strip(" |")
        if part and part not in redundant and not re.fullmatch(admin, part, re.I):
            notes.append(part)
    return " · ".join(notes)


def contextual_notes(terms):
    """Keep actual distinctions, without repeating the dictionary in the brief."""
    for term in terms:
        details = list(sense_notes(term))
        details = [" ".join(note.split()) for note in details]
        scope = term.get("scope", "global")
        if scope != "global" or term.get("decision_status") == "branch_b_watchlist":
            details.insert(0, f"Check the intended sense ({scope}) before using this translation.")
        if term.get("decision_status")=="branch_c_watchlist":
            details.insert(0,"Only in the stated context. No automatic substitution.")
        if not details and not term.get("uses"):
            continue
        remark = _app_remark(term.get("remark") or "", term["source"], term["target"])
        if remark:
            details.append("Reference (may be outdated): " + " ".join(remark.split()))
        if details:
            yield f"- {term['source']} → {term['target']} · " + " · ".join(details)



def app_terms(glossary, source):
    """Split once by resolution. A shared alias cannot become a global replacement."""
    active = active_projected_terms(glossary.get("terms", []), source_text=source, include_branch_c=True)
    if glossary.get("schema_version") != 2:
        return [t for t in active if t.get("decision_status") != "branch_c_watchlist"], active
    from collections import Counter
    owners = Counter(name for t in active for name in forms(t))
    flat, readable = [], []
    for term in active:
        ambiguous = any(owners[name] > 1 for name in forms(term))
        conditional = (term.get("decision_status") != "approved" or ambiguous
                       or term.get("scope", "global") != "global" or term.get("uses")
                       or term.get("condition") or term.get("negative_guards") or len(term.get("senses") or []) > 1)
        if not conditional:
            flat.append(term)
        readable.append(dict(term, _context_only=bool(conditional), _homonym=ambiguous))
    return flat, readable


def _line(value):
    if isinstance(value, (tuple, list)):
        return ", ".join(_line(x) for x in value)
    if isinstance(value, dict):
        return ", ".join(f"{k}={_line(v)}" for k, v in value.items() if v)
    return " ".join(str(value or "").split())


def _relation_line(edge, names):
    def endpoint(side):
        labels = [names.get(cid, cid) for cid in side.get("ids", [])]
        labels += [side.get("name"), *(side.get("triggers") or [])]
        return " / ".join(dict.fromkeys(_line(label) for label in labels if label))
    start, end = edge["from_ch"], edge.get("through_ch")
    span = f"C{start}" if end == start else f"C{start}–{end or '∞'}"
    rule = [f"{key}={_line(edge[key])}" for key in ("self", "call", "condition", "note") if edge.get(key)]
    return f"- {span} · {endpoint(edge['from'])} → {endpoint(edge['to'])} · " + " · ".join(rule)


def _app_note_text(value):
    """Keep chapter evidence in place of private staging links. The Master retains the original."""
    text = _line(value)
    return re.sub(r"\bw2_windows[/\\]C(\d+)_(\d+)[/\\]read_part_\d+\.md(?:\s*&\s*read_part_\d+\.md)*",
                  r"C\1–\2", text)


def _app_notes(terms):
    for term in terms:
        details = []
        if term["_context_only"]:
            details.append("Context only")
        if term["_homonym"]:
            details.append(term["canonical_id"])
        if term.get("locked"):
            details.append("Locked")
        details.extend(term.get(k) for k in ("usage_note", "condition"))
        for s in term.get("senses") or []:
            if s.get("meaning") == term["target"] and len(term["senses"]) == 1 and not s.get("condition"):
                continue
            details.append(" ".join(_line(s.get(k)) for k in ("sense_id", "usage_type", "meaning", "condition") if s.get(k)))
        if term.get("negative_guards"):
            details.append("Avoid " + _line(term["negative_guards"]))
        details.extend(term.get(k) for k in ("exceptions", "source_context_short", "scene_note"))
        details.append(_app_remark(term.get("remark") or "", term["source"], term["target"]))
        details = list(dict.fromkeys(_app_note_text(d) for d in details if d))
        if details:
            # The flat table already conveys unambiguous approved targets and aliases.
            if term["_context_only"]:
                label = " | ".join(forms(term)) + " → " + term["target"]
            else:
                label = term["source"]
            yield f"- {label} · " + " · ".join(details)


def app_guidance(glossary, source, *, gender_column=True):
    """Use only actual app fields. Keep v1 brief output stable for pinned deliveries."""
    flat, readable = app_terms(glossary, source)
    if glossary.get("schema_version") != 2:
        return flat, list(contextual_notes(readable)), always_inject_cast_gender_block(glossary.get("terms", []), source_text=source)
    notes = [*_lane_a_craft(), *_app_notes(readable)]
    rows = []
    for t in readable:
        attrs = []
        if t.get("gender") in VALID_CAST_GENDERS and (t["_context_only"] or not gender_column):
            attrs.append(t["gender"])
        for key in ("voice", "nicknames", "pronouns", "address_notes"):
            if t.get(key):
                attrs.append(key + "=" + _line(t[key]))
        if attrs:
            name = f"{t['target']} ({t['source']})"
            if t["_context_only"]:
                attrs.append("Context only")
            if t["_homonym"]:
                attrs.append(t["canonical_id"])
            rows.append(f"- {name} · " + " · ".join(attrs))
    names = {t["canonical_id"]: t["target"] for t in readable}
    names.update(glossary.get("relation_names", {}))
    rows.extend(_relation_line(edge, names) for edge in glossary.get("relations", []))
    cast = "# CAST & RELATIONS\n" + "\n".join(rows) + "\n" if rows else ""
    return flat, notes, cast


def verify_app_gender(glossary, source, rows, *, normalize=str):
    """Check parsed flat columns before relying on them to omit gender from CAST."""
    if glossary.get("schema_version") != 2:
        return []
    expected = {normalize(name): t["gender"] for t in app_terms(glossary, source)[0]
                if t.get("gender") in VALID_CAST_GENDERS for name in forms(t)}
    actual = {}
    for name, gender in rows:
        actual.setdefault(name, set()).add(gender)
    return [f"W2_CAST_MISSING: {name} ({gender})" for name, gender in expected.items()
            if actual.get(name) != {gender}]


def verify_app_cast(path, glossary, source, *, gender_column=True):
    block = app_guidance(glossary, source, gender_column=gender_column)[2]
    if not block:
        return []
    if not path.is_file():
        return ["W2_CAST_MISSING: select a delivery with a channel for voice and relations"]
    actual = {line.strip() for line in path.read_text(encoding="utf-8").splitlines()}
    return [f"W2_CAST_MISSING: {row}" for row in block.splitlines() if row.strip() and row.strip() not in actual]


def _lane_a_craft():
    path = Path(__file__).resolve().parents[1] / "craft" / "zh-vi-craft.md"
    text = path.read_text(encoding="utf-8")
    if text.count("<!-- lane-a -->") != 1 or text.count("<!-- /lane-a -->") != 1:
        raise ValueError("Missing or duplicate Lane A craft section")
    section, end, _ = text.partition("<!-- lane-a -->")[2].partition("<!-- /lane-a -->")
    if not end or not section.strip():
        raise ValueError("Empty Lane A craft section")
    return section.strip().splitlines()


def verify_cast_block(path, glossary, source, *, gender_column=True):
    if glossary.get("schema_version") != 2:
        return []
    return verify_app_cast(path, glossary, source, gender_column=gender_column)


def verify_context(path, glossary, source):
    if glossary.get("schema_version") == 2:
        notes = app_guidance(glossary, source)[1]
    else:
        terms = active_projected_terms(glossary.get("terms", []), source_text=source,include_branch_c=True)
        notes = list(contextual_notes(terms))
    if not notes:
        return []
    if not path.is_file():
        return ["W2_CONTEXT_MISSING: select a delivery with a translator brief for conditional terms"]
    actual = {line.strip() for line in path.read_text(encoding="utf-8").splitlines()}
    return [f"W2_CONTEXT_MISSING: {line.split(' → ')[0]}" for line in notes if line.strip() and line.strip() not in actual]


def verify_projected_glossary_semantics(
    *,
    projected_pairs: Iterable[tuple[str, str]],
    master_glossary: dict[str, Any],
    source_text: str,
    artifact_label: str,
    w2_decisions: dict[str, Any] | None = None,
    expected_source_sha: str | None = None,
    source_bytes: bytes | None = None,
    check_pairs: bool = True,
    check_master_drift: bool = False,
    check_zero_hit_groups: Iterable[tuple[int, list[str]]] | None = None,
    check_branch_b_required: bool = False,
    check_all_approved_required: bool = True,
    normalize_token: Callable[[str], str] | None = None,
    extra_branch_c_shorts: Iterable[str] | None = None,
) -> list[str]:
    """Single shared W2 glossary semantic validator across all NWU adapters & Lane B (R05-02)."""
    errors: list[str] = []
    if expected_source_sha:
        raw_b = source_bytes if source_bytes is not None else source_text.encode("utf-8")
        actual_sha = hashlib.sha256(raw_b).hexdigest()
        if actual_sha != expected_source_sha:
            errors.append(
                f"W2_SOURCE_CLEAN_DRIFT_FROM_W1:w1={expected_source_sha}:disk={actual_sha}"
            )

    norm = normalize_token or (lambda s: s)
    terms = [t for t in (master_glossary.get("terms") or []) if isinstance(t, dict)]
    if master_glossary.get("schema_version") == 2:
        if w2_decisions is not None:
            errors.append("W2_MASTER_ONLY: v2 decisions belong in Master")
        if not check_pairs:
            return errors
        terms = app_terms(master_glossary, source_text)[0]
        expected_pairs = {(norm(name), norm(t["target"])) for t in terms for name in forms(t)}
        projected_pairs = list(projected_pairs)
        actual_pairs = set(projected_pairs)
        if actual_pairs != expected_pairs or len(actual_pairs) != len(projected_pairs):
            errors.append(f"W2_FLAT_DRIFT: {artifact_label} contains missing, unexpected or duplicate mappings")

    if check_pairs:
        if check_zero_hit_groups is not None:
            for idx, parts in check_zero_hit_groups:
                if parts and not any(p in source_text for p in parts):
                    errors.append(f"W2_ZERO_HIT_TERM_IN_BATCH_GLOSSARY:terms[{idx}]:{'|'.join(parts)}")

        by_src: dict[str, set[str]] = {}
        ordered_pairs: list[tuple[int, str, str]] = []
        for idx, (raw_s, raw_d) in enumerate(projected_pairs):
            s = str(raw_s)
            d = str(raw_d)
            if not s.strip() or not d.strip():
                errors.append(f"W2_EMPTY_GLOSSARY_ENTRY:{artifact_label}:entry[{idx}]")
                continue
            by_src.setdefault(s, set()).add(d)
            ordered_pairs.append((idx, s, d))

        for alias in sorted(by_src):
            targets = by_src[alias]
            if len(targets) > 1:
                errors.append(f"W2_GLOSSARY_ALIAS_COLLISION:{artifact_label}:{alias}:targets={sorted(targets)!r}")

        active_targets: dict[str, str] = {}
        branch_c_aliases: set[str] = set()
        for term in terms:
            status = term.get("decision_status", "approved")
            mtarget = term.get("target")
            aliases = forms(term)
            if status == "deprecated":
                continue
            if status == "branch_c_watchlist":
                for al in aliases:
                    branch_c_aliases.add(norm(al))
                continue
            if not isinstance(mtarget, str):
                continue
            nt = norm(mtarget)
            for al in aliases:
                na = norm(al)
                active_targets[na] = nt

        for bc_extra in extra_branch_c_shorts or ():
            if isinstance(bc_extra, str) and bc_extra.strip():
                branch_c_aliases.add(norm(bc_extra.strip()))
        if isinstance(w2_decisions, dict):
            for tok in w2_decisions.get("branch_c_short_forms") or []:
                if isinstance(tok, str) and tok.strip():
                    branch_c_aliases.add(norm(tok.strip()))
            for wl_item in normalize_watch(w2_decisions.get("w4_watchlist") or []):
                if isinstance(wl_item, dict) and str(wl_item.get("branch", "")).upper() in {"C", "BRANCH_C", "BRANCH_C_WATCHLIST"}:
                    branch_c_aliases.update(norm(name) for name in forms(wl_item))
            for key_c in ("decisions", "terms"):
                for dec_it in w2_decisions.get(key_c) or []:
                    if isinstance(dec_it, dict) and str(dec_it.get("branch", "")).upper() in {"C", "BRANCH_C", "BRANCH_C_WATCHLIST"}:
                        tok = str(dec_it.get("term_cn") or dec_it.get("source") or "").strip()
                        if tok:
                            branch_c_aliases.add(norm(tok))

        for bc in sorted(branch_c_aliases):
            if bc in by_src:
                errors.append(f"W2_BRANCH_C_SHORT_FORM_IN_BATCH_GLOSSARY:{artifact_label}:{bc}")

        for idx, s, d in ordered_pairs:
            if s in active_targets and d != active_targets[s]:
                errors.append(
                    f"W2_MASTER_TARGET_DRIFT:terms[{idx}]:{s}:expected={active_targets[s]}:got={d}"
                )

        for term in terms:
            status = term.get("decision_status", "approved")
            if status in {"deprecated", "branch_c_watchlist"}:
                continue
            is_branch_b = check_branch_b_required and status == "branch_b_watchlist"
            is_approved_req = status == "approved"
            if not (is_branch_b or is_approved_req):
                continue
            mvars = forms(term)
            missing_vars = [v for v in mvars if present(v, source_text) and norm(v) not in by_src and norm(v) not in branch_c_aliases]
            if missing_vars:
                if is_branch_b:
                    errors.append(
                        f"W2_BRANCH_B_TERM_OMITTED:{term.get('source')}:missing={','.join(missing_vars)}"
                    )
                elif check_all_approved_required or any(norm(v) in by_src for v in mvars):
                    errors.append(
                        f"W2_APPROVED_TERM_OMITTED:{term.get('source')}:missing={','.join(missing_vars)}"
                    )
    else:
        alias_targets: dict[str, set[str]] = {}
        for term in terms:
            if term.get("decision_status", "approved") in {"deprecated", "branch_c_watchlist"}:
                continue
            tgt = norm(str(term.get("target", "")))
            for al in dict.fromkeys(
                str(v) for v in (term.get("source"), *(term.get("source_variants") or [])) if isinstance(v, str) and v
            ):
                if present(al, source_text):
                    alias_targets.setdefault(norm(al), set()).add(tgt)
        for al in sorted(alias_targets):
            if len(alias_targets[al]) > 1:
                errors.append(
                    f"W2_GLOSSARY_ALIAS_COLLISION:{artifact_label}:{al}:targets={sorted(alias_targets[al])!r}"
                )

    if w2_decisions is not None:
        wl_raw = w2_decisions.get("w4_watchlist")
        if isinstance(wl_raw, list):
            watchlist_rows = normalize_watch(wl_raw)
            for term in terms:
                if term.get("decision_status") in {"branch_b_watchlist", "branch_c_watchlist"}:
                    src = str(term.get("source", ""))
                    if any(present(v,source_text) for v in forms(term)) and not any(watch_matches_term(w, term) for w in watchlist_rows):
                        errors.append(f"W2_WATCHLIST_MISSING_APPROVED_TERM:{term.get('decision_status')}:{src}")
    return errors


class BaseAdapter(abc.ABC):
    """Thin file-contract serializer & delivery verifier for W3 tools."""

    adapter_id: str = ""
    lane: str = "external_adapter"

    @abc.abstractmethod
    def serialize_delivery(
        self,
        *,
        out_dir: Path,
        source_clean_path: Path,
        master_glossary: dict[str, Any],
        novel_profile: dict[str, Any],
        style_text: str,
        batch_id: str,
        adapter_config: dict[str, Any] | None = None,
    ) -> dict[str, Path]:
        """Write adapter-specific W2 delivery files into out_dir and return {logical_name: path}."""

    @abc.abstractmethod
    def verify_delivery(
        self,
        *,
        delivery_dir: Path,
        master_glossary: dict[str, Any],
        novel_profile: dict[str, Any],
        w2_decisions: dict[str, Any] | None = None,
        expected_source_sha: str | None = None,
    ) -> list[str]:
        """Return list of validation errors (empty list == PASS)."""

    def expected_delivery_files(self, delivery_dir: Path) -> list[str]:
        """Return deterministic list of declared filenames owned by this adapter inside delivery_dir."""
        from workflow.helpers._common import work_members
        return sorted(p.name for p in work_members(delivery_dir) if p.is_file())

    def primary_glossary_filename(self, delivery_dir: Path) -> str:
        """Primary glossary/contract filename pinned into batch_glossary_sha."""
        return "BATCH_GLOSSARY.json"

    def primary_style_filename(self, delivery_dir: Path) -> str:
        """Primary style/brief filename pinned into style_yaml_sha / style_projection_sha."""
        return "TRANSLATOR_BRIEF.md"

def retention_tokens_for(glossary, source):
    """Expected literal tokens from the projected master, independent of the delivered files."""
    terms = app_terms(glossary, source)[0]
    return {s for t in terms for s in [t["source"], *(t.get("source_variants") or [])] if s and s == t["target"]}


def post_targets(glossary, normalize=str):
    return sorted({normalize(t["target"]) for t in glossary.get("terms", [])
            if isinstance(t, dict) and t.get("target")
            and (t.get("decision_status", "approved") in {"approved", "branch_b_watchlist"}
                 or glossary.get("schema_version") == 2 and t.get("decision_status") != "deprecated")})


def post_conflict(targets, old, new):
    if old and old != new:
        return next((target for target in targets if old in target), None)
    return None
