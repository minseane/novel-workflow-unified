"""Base contract and shared glossary semantic validator for NWU W3 adapters (100% stdlib)."""

from __future__ import annotations

import abc
import hashlib
from pathlib import Path
from typing import Any, Callable, Iterable

CAST_GENDER_LIMIT = 80
VALID_CAST_GENDERS = frozenset({"male", "female", "neutral"})


def always_inject_cast_gender_block(
    terms: list[dict[str, Any]],
    *,
    limit: int = CAST_GENDER_LIMIT,
    source_text: str | None = None,
) -> str:
    """Build a deterministic, KV-cache-friendly `# CAST - CHARACTER GENDERS` block (<=80 entries).

    When ``source_text`` is provided (pass the full batch SOURCE_CLEAN.txt so prompt prefixes
    stay byte-identical across chunks), prioritizes characters that actually appear in the
    current batch instead of truncating blindly to the first 80 terms by canonical_id.
    """
    eligible: list[tuple[int, str, str, str, str]] = []
    for term in terms:
        if not isinstance(term, dict):
            continue
        if term.get("decision_status") in {"deprecated", "branch_c_watchlist"}:
            continue
        gender = str(term.get("gender", "")).strip().lower()
        if gender not in VALID_CAST_GENDERS:
            continue
        cid = str(term.get("canonical_id", ""))
        src = str(term.get("source", "")).strip()
        dst = str(term.get("target", "")).strip()
        if not (src and dst):
            continue
        if source_text is not None:
            variants = [str(v).strip() for v in (term.get("source_variants") or []) if isinstance(v, str) and v.strip()]
            seen_aliases = dict.fromkeys([src, *variants])
            hits = sum(source_text.count(al) for al in seen_aliases if al in source_text)
            if hits <= 0:
                continue
            eligible.append((hits, cid, src, dst, gender))
        else:
            eligible.append((0, cid, src, dst, gender))

    capped_limit = min(CAST_GENDER_LIMIT, max(0, int(limit)))
    if capped_limit == 0 or not eligible:
        return ""
    if source_text is not None and len(eligible) > capped_limit:
        eligible.sort(key=lambda item: (-item[0], item[1], item[2], item[3], item[4]))
        selected = sorted(eligible[:capped_limit], key=lambda item: (item[1], item[2], item[3], item[4]))
    else:
        eligible.sort(key=lambda item: (item[1], item[2], item[3], item[4]))
        selected = eligible[:capped_limit]
    lines = ["# CAST - CHARACTER GENDERS"]
    for _hits, _cid, src, dst, gender in selected:
        lines.append(f"- {dst} ({src}): {gender}")
    return "\n".join(lines) + "\n"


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
            candidates = [term.get("source", "")] + list(term.get("source_variants") or [])
            if not any(isinstance(c, str) and c and c in source_text for c in candidates):
                continue
        selected.append(term)
    selected.sort(key=lambda t: (-len(str(t.get("source", ""))), str(t.get("canonical_id", "")), str(t.get("source", ""))))
    return selected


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

        locked_targets: dict[str, str] = {}
        active_targets: dict[str, str] = {}
        branch_c_aliases: set[str] = set()
        for term in terms:
            status = term.get("decision_status", "approved")
            mtarget = term.get("target")
            aliases = [
                str(v)
                for v in (term.get("source"), *(term.get("source_variants") or []))
                if isinstance(v, str) and v
            ]
            if status == "deprecated":
                continue
            if status == "branch_c_watchlist":
                for al in aliases:
                    branch_c_aliases.add(norm(al))
                continue
            if not isinstance(mtarget, str):
                continue
            nt = norm(mtarget)
            is_locked = term.get("target_lock") == "ceo_lock"
            for al in aliases:
                na = norm(al)
                if is_locked:
                    locked_targets[na] = nt
                active_targets[na] = nt

        for bc_extra in extra_branch_c_shorts or ():
            if isinstance(bc_extra, str) and bc_extra.strip():
                branch_c_aliases.add(norm(bc_extra.strip()))
        if isinstance(w2_decisions, dict):
            for tok in w2_decisions.get("branch_c_short_forms") or []:
                if isinstance(tok, str) and tok.strip():
                    branch_c_aliases.add(norm(tok.strip()))
            for wl_item in w2_decisions.get("w4_watchlist") or []:
                if isinstance(wl_item, dict) and str(wl_item.get("branch", "")).upper() in {"C", "BRANCH_C", "BRANCH_C_WATCHLIST"}:
                    tok = str(wl_item.get("term_cn") or wl_item.get("term_source") or "").strip()
                    if tok:
                        branch_c_aliases.add(norm(tok))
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
            if s in locked_targets and d != locked_targets[s]:
                errors.append(
                    f"W2_CEO_LOCK_VIOLATION:terms[{idx}]:{s}:expected={locked_targets[s]}:got={d}"
                )
            elif check_master_drift and s in active_targets and d != active_targets[s]:
                errors.append(
                    f"W2_MASTER_TARGET_DRIFT:terms[{idx}]:{s}:expected={active_targets[s]}:got={d}"
                )

        for term in terms:
            status = term.get("decision_status", "approved")
            if status in {"deprecated", "branch_c_watchlist"}:
                continue
            is_ceo_lock = term.get("target_lock") == "ceo_lock"
            is_branch_b = check_branch_b_required and status == "branch_b_watchlist"
            is_approved_req = check_master_drift and status == "approved"
            if not (is_ceo_lock or is_branch_b or is_approved_req):
                continue
            mvars = list(
                dict.fromkeys(
                    str(v)
                    for v in (term.get("source"), *(term.get("source_variants") or []))
                    if isinstance(v, str) and v
                )
            )
            missing_vars = [v for v in mvars if v in source_text and norm(v) not in by_src and norm(v) not in branch_c_aliases]
            if missing_vars:
                if is_ceo_lock:
                    errors.append(
                        f"W2_CEO_LOCK_TERM_OMITTED:{term.get('source')}:missing={','.join(missing_vars)}"
                    )
                elif is_branch_b:
                    errors.append(
                        f"W2_BRANCH_B_TERM_OMITTED:{term.get('source')}:missing={','.join(missing_vars)}"
                    )
                elif check_all_approved_required or any(norm(v) in by_src for v in mvars):
                    errors.append(
                        f"W2_APPROVED_TERM_OMITTED:{term.get('source')}:missing={','.join(missing_vars)}"
                    )
    else:
        lock_map: dict[str, set[str]] = {}
        for term in terms:
            if term.get("decision_status", "approved") in {"deprecated", "branch_c_watchlist"}:
                continue
            if term.get("target_lock") != "ceo_lock":
                continue
            tgt = norm(str(term.get("target", "")))
            for al in dict.fromkeys(
                str(v) for v in (term.get("source"), *(term.get("source_variants") or [])) if isinstance(v, str) and v
            ):
                if al in source_text:
                    lock_map.setdefault(norm(al), set()).add(tgt)
        for al in sorted(lock_map):
            if len(lock_map[al]) > 1:
                errors.append(
                    f"W2_GLOSSARY_ALIAS_COLLISION:{artifact_label}:{al}:targets={sorted(lock_map[al])!r}"
                )

    if w2_decisions is not None:
        wl_raw = w2_decisions.get("w4_watchlist")
        if isinstance(wl_raw, list):
            wl_terms = {
                str(w.get("term_cn") or w.get("term_source") or "")
                for w in wl_raw
                if isinstance(w, dict)
            }
            for term in terms:
                if term.get("decision_status") in {"branch_b_watchlist", "branch_c_watchlist"}:
                    src = str(term.get("source", ""))
                    if src and src in source_text and src not in wl_terms:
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
        return sorted(p.name for p in delivery_dir.iterdir() if p.is_file())

    def primary_glossary_filename(self, delivery_dir: Path) -> str:
        """Primary glossary/contract filename pinned into batch_glossary_sha."""
        return "BATCH_GLOSSARY.json"

    def primary_style_filename(self, delivery_dir: Path) -> str:
        """Primary style/brief filename pinned into style_yaml_sha / style_projection_sha."""
        return "TRANSLATOR_BRIEF.md"
