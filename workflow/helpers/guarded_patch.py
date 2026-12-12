"""NWU Helper 3: guarded_patch.py — Atomic Reader Patching, Tier-2 7-File Merge & Delta Rollback.

100% Python 3 stdlib, Windows UTF-8 explicit I/O, novel-agnostic.
Implements subcommands from workflow/helpers/CLI_INTERFACE.md:
  apply-reader, sync-manual-edit, bulk-replace, commit-deltas (batch | new-adoption | preset-refresh | maintenance), rollback, compact-history
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import csv
import difflib
import io
import json
import os
import re
import shutil
import sys
import uuid
from pathlib import Path
from typing import Any

# P1-8: Prevent .pyc writes during --check-only read-only dry-runs even without `python -B`
if "--check-only" in sys.argv:
    sys.dont_write_bytecode = True

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from workflow.helpers import _common as cm  # noqa: E402
from workflow.tests import validate_schemas as vs  # noqa: E402

_SECTION_HEADING_RE = re.compile(r"^##\s+Section\s+`([^`]+)`")
_RULE_ID_RE = re.compile(r"\[rule_id:\s*([^\]]+)\]")
PROTECTED_PROVENANCE_ACTORS = frozenset({"user_manual_edit", "ceo_approved"})


def _load_reader_provenance(batch_dir: Path) -> list[dict[str, Any]]:
    pfile = batch_dir / "history" / "provenance.jsonl"
    if not pfile.exists() and not pfile.is_symlink():
        return []
    cm.assert_no_junction_escape(pfile, batch_dir / "history")
    out: list[dict[str, Any]] = []
    for idx, ln in enumerate(cm.read_utf8_strict(pfile).splitlines(), 1):
        s = ln.strip()
        if not s:
            continue
        try:
            obj = cm.strict_json_loads(s)
        except Exception as exc:
            raise cm.NWUError(cm.EXIT_USAGE, "PROVENANCE_CORRUPT", f"Corrupt provenance.jsonl line {idx}: {exc}") from exc
        if isinstance(obj, dict):
            out.append(obj)
    return out


def _slice_normalized_text(sl: cm.ChapterSlice) -> str:
    txt = sl.raw_bytes.decode("utf-8", errors="strict").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(ln.rstrip(" \t") for ln in txt.splitlines())


def _gen_delta_id() -> str:
    return f"DLT_{cm.utc_now_iso().replace('-', '').replace(':', '')}_{uuid.uuid4().hex[:6]}"


# ---------------------------------------------------------------------------
# Subcommand 1: apply-reader
# ---------------------------------------------------------------------------

def _split_lines_keep_eol(text: str) -> list[tuple[str, str]]:
    """Split text into [(content_without_eol, eol)] strictly on ASCII CR/LF (matching bytes.splitlines)."""
    result: list[tuple[str, str]] = []
    for raw_b in text.encode("utf-8").splitlines(keepends=True):
        raw = raw_b.decode("utf-8")
        if raw.endswith("\r\n"):
            result.append((raw[:-2], "\r\n"))
        elif raw.endswith("\n"):
            result.append((raw[:-1], "\n"))
        elif raw.endswith("\r"):
            result.append((raw[:-1], "\r"))
        else:
            result.append((raw, ""))
    return result


def _nk_locus_key(rec: dict[str, Any]) -> tuple[int, str, str, str, str]:
    """Full locus key for NEGATIVE_KEEP records so distinct line/anchor loci in one chapter never collide."""
    return (
        int(rec["chapter_id"]),
        str(rec["source_exact"]),
        str(rec.get("coord_mode") or ""),
        str(rec.get("anchor_ref") or ""),
        str(rec.get("scope") or ""),
    )


def _resolve_nk_anchored_line(
    nk: dict[str, Any],
    live_sl: cm.ChapterSlice | None,
    live_ch_lines: list[str],
) -> int | None:
    """Resolve a unique 1-based line number for line/chapter-scoped NEGATIVE_KEEP anchors; None if unresolved/ambiguous."""
    if live_sl is None or not live_ch_lines:
        return None
    src_exact = str(nk.get("source_exact") or "")
    if not src_exact:
        return None
    anchor_ref = str(nk.get("anchor_ref") or "").strip()
    coord_mode = str(nk.get("coord_mode") or "")

    line_m = re.fullmatch(r"L(\d+)", anchor_ref) if coord_mode == "absolute_line" else None
    if line_m is not None:
        anchored_line = int(line_m.group(1))
        rel_idx = anchored_line - live_sl.start_line
        if 0 <= rel_idx < len(live_ch_lines) and src_exact in live_ch_lines[rel_idx]:
            return anchored_line
        return None

    p_m = re.fullmatch(r"P(\d+):(.*)", anchor_ref)
    if p_m is not None and coord_mode in {"nonempty_index", "anchor_quote"}:
        p_idx = int(p_m.group(1))
        prefix = p_m.group(2).strip()
        nonempty = [
            (live_sl.start_line + rel_i, ln)
            for rel_i, ln in enumerate(live_ch_lines)
            if ln.strip()
        ]
        if 1 <= p_idx <= len(nonempty):
            cand_ln, cand_txt = nonempty[p_idx - 1]
            if src_exact in cand_txt and (not prefix or prefix in cand_txt or cand_txt.strip().startswith(prefix)):
                return cand_ln
        if prefix:
            hits = [abs_ln for abs_ln, ln in nonempty if src_exact in ln and prefix in ln]
            if len(hits) == 1:
                return hits[0]
        return None

    if coord_mode == "anchor_quote" and anchor_ref:
        hits = [
            live_sl.start_line + rel_i
            for rel_i, ln in enumerate(live_ch_lines)
            if src_exact in ln and anchor_ref in ln
        ]
        if len(hits) == 1:
            return hits[0]
    return None


def _find_owner_chapter(line_num_1based: int, slices: list[cm.ChapterSlice]) -> int | None:
    for sl in slices:
        if sl.start_line <= line_num_1based <= sl.end_line:
            return sl.chapter_num
    return None


def _check_reader_guards(
    workspace: Path,
    novel_dir: Path,
    edition_id: str,
    bs_doc: dict[str, Any],
    slices: list[cm.ChapterSlice],
    resolved_edits: list[dict[str, Any]],
    ceo_override_posted: bool,
    *,
    provenance_items: list[dict[str, Any]] | None = None,
    override_protected_provenance: bool = False,
    ceo_override_direct: bool = False,
) -> None:
    """Enforce NEGATIVE_KEEP, ceo_lock, protected provenance, and live POSTED guards (exit 5 on violation)."""
    nk_records = cm.read_negative_keep(workspace, novel_dir)
    mg = cm.read_json_file(novel_dir / "MASTER_GLOSSARY.json")
    ceo_locked_targets = [
        (t["source"], t["target"])
        for t in mg.get("terms", [])
        if t.get("target_lock") == "ceo_lock" and t.get("target")
    ]
    cm_rows = cm.read_chapter_map(novel_dir)
    posted_map: dict[int, dict[str, str]] = {
        int(r["canonical_chapter"]): r
        for r in cm_rows
        if r["edition_id"].casefold() == edition_id.casefold() and r["posted"] == "true"
    }
    slices_by_ch = {s.chapter_num: s for s in slices}
    posted_in_state = set(bs_doc.get("chapters_posted", []))

    for ed in resolved_edits:
        ch = ed["chapter_id"]
        before_line = ed["before_line"]
        after_line = ed["after_line"]

        # 1. Live POSTED guard (checking CHAPTER_MAP.csv composite key + chapter_byte_sha256)
        if not (ceo_override_posted or ceo_override_direct):
            if ch in posted_map or ch in posted_in_state:
                row = posted_map.get(ch)
                live_sl = slices_by_ch.get(ch)
                detail = {
                    "edition_id": edition_id,
                    "canonical_chapter": ch,
                    "posted_sha": row["chapter_byte_sha256"] if row else None,
                    "live_sha": live_sl.sha256 if live_sl else None,
                }
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "POSTED_CHAPTER_GUARD",
                    f"Chapter ({edition_id}, {ch}) is POSTED; patching forbidden without --ceo-override --reason \"...\"",
                    detail,
                )

        # 2. NEGATIVE_KEEP guard (line-anchored when absolute_line anchor still holds target on live line; else chapter-wide)
        if not ceo_override_direct:
            live_sl = slices_by_ch.get(ch)
            live_ch_lines = [b.decode("utf-8") for b in live_sl.raw_bytes.splitlines(keepends=False)] if live_sl else []
            for nk in nk_records:
                applies = (nk["chapter_id"] == ch) or (nk["scope"] in {"batch", "global"})
                if not applies:
                    continue
                src_exact = nk["source_exact"]
                if not src_exact:
                    continue
                if nk.get("scope") == "line" and nk["chapter_id"] == ch and live_sl is not None:
                    anchored_line = _resolve_nk_anchored_line(nk, live_sl, live_ch_lines)
                    if anchored_line is not None and ed.get("line") != anchored_line:
                        continue
                if after_line.count(src_exact) < before_line.count(src_exact):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "NEGATIVE_KEEP_VIOLATION",
                        f"Edit on chapter {ch} violates NEGATIVE_KEEP guard {nk['keep_id']} ({nk['type']}): protected span {src_exact!r}. Pass --ceo-override --reason \"...\" if owner explicitly approved.",
                        {"keep_id": nk["keep_id"], "chapter_id": ch, "source_exact": src_exact},
                    )

        # 3. ceo_lock guard from MASTER_GLOSSARY.json (direct --ceo-override --reason unlocks)
        if not ceo_override_direct:
            for src_term, locked_target in ceo_locked_targets:
                if locked_target and after_line.count(locked_target) < before_line.count(locked_target):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "CEO_LOCK_VIOLATION",
                        f"Edit on chapter {ch} alters ceo_lock target {locked_target!r} (source: {src_term!r}); pass --ceo-override --reason \"...\"",
                        {"chapter_id": ch, "source": src_term, "locked_target": locked_target},
                    )

        # 4. E_REVERTS_FIX guard against protected user_manual_edit / ceo_approved provenance
        if not (override_protected_provenance or ceo_override_direct) and provenance_items and before_line != after_line:
            for p in provenance_items:
                if p.get("chapter_id") != ch or p.get("actor") not in PROTECTED_PROVENANCE_ACTORS:
                    continue
                if p.get("action") == "delete":
                    del_before = str(p.get("before", "")).strip()
                    if del_before and del_before not in before_line and del_before in after_line:
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "E_REVERTS_FIX",
                            f"Edit on chapter {ch} reintroduces line deleted by {p.get('actor')!r} ({del_before[:80]!r}). Pass --override-protected-provenance only with explicit CEO approval.",
                            {"chapter_id": ch, "actor": p.get("actor")},
                        )
                    continue
                prot_after = str(p.get("after", ""))
                if not prot_after:
                    continue
                if (
                    (before_line == prot_after and after_line != prot_after)
                    or (
                        (prot_after in before_line or (before_line.strip() and before_line.strip() in prot_after))
                        and after_line != prot_after
                        and prot_after not in after_line
                    )
                ):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "E_REVERTS_FIX",
                        f"Edit on chapter {ch} modifies text protected by {p.get('actor')!r} provenance. Pass --override-protected-provenance only with explicit CEO approval.",
                        {"chapter_id": ch, "actor": p.get("actor")},
                    )


def cmd_apply_reader(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)
    patch_path = cm.check_input_path(args.patch_file, workspace, novel_id=novel_id)
    patch_doc = cm.read_json_file(patch_path)

    if not isinstance(patch_doc, dict):
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATCH_FILE", "Patch file must be a JSON object")

    expected_before_sha = patch_doc.get("expected_before_sha")
    if not isinstance(expected_before_sha, str) or not cm.HEX64_RE.match(expected_before_sha):
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATCH_FILE", "Patch file requires 64-hex expected_before_sha")

    coord_mode = patch_doc.get("coord_mode")
    if not isinstance(coord_mode, str) or coord_mode not in {"absolute_line", "nonempty_index", "anchor_quote"}:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_COORD_MODE", f"Invalid coord_mode: {coord_mode!r}")

    raw_edits = patch_doc.get("edits")
    if raw_edits is None and "expected_before" in patch_doc and "replacement" in patch_doc:
        raw_edits = [patch_doc]
    if not isinstance(raw_edits, list) or not raw_edits:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATCH_FILE", "Patch file requires non-empty edits[]")

    delta_id = patch_doc.get("delta_id") or _gen_delta_id()
    cm.validate_identifier(delta_id, "delta_id")

    with cm.novel_commit_lock(novel_dir) as recovered:
        if not batch_dir.is_dir():
            raise cm.NWUError(cm.EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
        delta_path = batch_dir / "history" / "deltas" / f"{delta_id}.json"
        if delta_path.exists():
            raise cm.NWUError(cm.EXIT_CONFLICT, "DUPLICATE_DELTA_ID", f"Delta ID {delta_id!r} already exists")
        profile = cm.load_novel_profile(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        reader_path = cm.assert_no_junction_escape(batch_dir / "Reader_CURRENT.txt", batch_dir)
        before_bytes = cm.read_bytes_strict(reader_path)
        live_sha = cm.sha256_bytes(before_bytes)

        if live_sha != expected_before_sha:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "BEFORE_SHA_MISMATCH",
                f"Reader_CURRENT.txt SHA mismatch: expected {expected_before_sha}, live {live_sha}",
                {"expected_before_sha": expected_before_sha, "live_sha": live_sha},
            )

        pinned_rdr_sha = bs_doc.get("reader_current_sha")
        if isinstance(pinned_rdr_sha, str) and cm.HEX64_RE.match(pinned_rdr_sha) and pinned_rdr_sha != live_sha:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "UNSYNCED_MANUAL_EDIT",
                f"Reader_CURRENT.txt SHA ({live_sha}) drifted from BATCH_STATE reader_current_sha ({pinned_rdr_sha}). "
                "Run guarded_patch.py sync-manual-edit (/save-edits) before apply-reader so manual edits are tracked.",
                {"pinned_reader_current_sha": pinned_rdr_sha, "live_reader_sha": live_sha},
            )

        before_text = before_bytes.decode("utf-8", errors="strict")
        slices = cm.parse_chapters_from_bytes(before_bytes, profile, mode="reader")
        lines_eol = _split_lines_keep_eol(before_text)
        nonempty_map: dict[int, int] = {}
        ne_counter = 0
        for idx0, (content, _) in enumerate(lines_eol):
            if content.strip():
                ne_counter += 1
                nonempty_map[ne_counter] = idx0

        resolved_edits: list[dict[str, Any]] = []
        working_lines = [list(pair) for pair in lines_eol]  # mutable [content, eol]
        touched_line_indices: set[int] = set()

        for e_idx, ed in enumerate(raw_edits):
            if not isinstance(ed, dict):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_EDIT_ITEM", f"edits[{e_idx}] must be an object")
            exp_before = ed.get("expected_before")
            repl = ed.get("replacement")
            if not isinstance(exp_before, str) or not isinstance(repl, str):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_EDIT_ITEM", f"edits[{e_idx}] requires string expected_before and replacement")
            allow_split_raw = ed.get("allow_paragraph_split", False)
            if not isinstance(allow_split_raw, bool):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_EDIT_ITEM", f"edits[{e_idx}] allow_paragraph_split must be boolean")
            allow_split = allow_split_raw
            if "\r" in repl:
                raise cm.NWUError(cm.EXIT_USAGE, "MULTILINE_REPLACEMENT_UNSUPPORTED", f"edits[{e_idx}] replacement must not contain raw CR (use \\n with allow_paragraph_split=true)")
            if "\n" in repl and not allow_split:
                raise cm.NWUError(cm.EXIT_USAGE, "MULTILINE_REPLACEMENT_UNSUPPORTED", f"edits[{e_idx}] replacement must be single-line unless allow_paragraph_split=true")

            line_idx0: int | None = None
            if coord_mode == "absolute_line":
                ln = ed.get("line")
                if not cm.is_strict_int(ln) or ln < 1 or ln > len(working_lines):
                    raise cm.NWUError(cm.EXIT_CONFLICT, "LINE_OUT_OF_RANGE", f"edits[{e_idx}] line {ln} out of range 1..{len(working_lines)}")
                line_idx0 = ln - 1
            elif coord_mode == "nonempty_index":
                ni = ed.get("nonempty_index")
                if not cm.is_strict_int(ni) or ni not in nonempty_map:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "NONEMPTY_INDEX_OUT_OF_RANGE", f"edits[{e_idx}] nonempty_index {ni} invalid")
                line_idx0 = nonempty_map[ni]
            elif coord_mode == "anchor_quote":
                anchor = ed.get("anchor") or exp_before
                req_ch = ed.get("chapter_id")
                matches: list[int] = []
                for idx0, (content, _) in enumerate(working_lines):
                    if anchor in content:
                        if req_ch is not None and _find_owner_chapter(idx0 + 1, slices) != req_ch:
                            continue
                        matches.append(idx0)
                if len(matches) != 1:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "AMBIGUOUS_OR_MISSING_ANCHOR",
                        f"edits[{e_idx}] anchor matched {len(matches)} line(s); exact 1 match required",
                    )
                line_idx0 = matches[0]

            assert line_idx0 is not None
            if line_idx0 in touched_line_indices:
                raise cm.NWUError(cm.EXIT_CONFLICT, "DUPLICATE_TARGET_LINE", f"Multiple edits target the same line {line_idx0 + 1}")
            touched_line_indices.add(line_idx0)

            cur_line = working_lines[line_idx0][0]
            if exp_before == cur_line:
                new_line = repl
            elif exp_before in cur_line and cur_line.count(exp_before) == 1:
                new_line = cur_line.replace(exp_before, repl, 1)
            else:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "EXPECTED_BEFORE_MISMATCH",
                    f"edits[{e_idx}] expected_before did not match line {line_idx0 + 1}",
                    {"line": line_idx0 + 1, "expected_before": exp_before, "actual_line": cur_line},
                )

            owner_ch = _find_owner_chapter(line_idx0 + 1, slices)
            if owner_ch is None:
                raise cm.NWUError(cm.EXIT_CONFLICT, "UNOWNED_LINE", f"Line {line_idx0 + 1} does not belong to any chapter")
            active_chs_set = set(bs_doc.get("active_chapters", []))
            if owner_ch not in active_chs_set:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "CHAPTER_NOT_IN_BATCH",
                    f"edits[{e_idx}] targets chapter {owner_ch} outside batch active_chapters {sorted(active_chs_set)}",
                )
            if ed.get("chapter_id") is not None and ed["chapter_id"] != owner_ch:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "CHAPTER_ID_MISMATCH",
                    f"edits[{e_idx}] claimed chapter {ed['chapter_id']} but line {line_idx0 + 1} belongs to chapter {owner_ch}",
                )

            line_count_changed = "\n" in new_line
            if line_count_changed and working_lines[line_idx0][1] == "" and new_line.endswith("\n"):
                raise cm.NWUError(
                    cm.EXIT_USAGE,
                    "MULTILINE_EOF_TRAILING_NEWLINE_UNSUPPORTED",
                    f"edits[{e_idx}] cannot end with a trailing newline on an EOF line without EOL",
                )
            resolved_edits.append(
                {
                    "line": line_idx0 + 1,
                    "chapter_id": owner_ch,
                    "before_line": cur_line,
                    "after_line": new_line,
                    "allow_paragraph_split": allow_split,
                    "line_count_changed": line_count_changed,
                    "after_line_count": new_line.count("\n") + 1,
                    "reason": ed.get("reason", ""),
                    "evidence": ed.get("evidence", ""),
                    "ceo_lock_receipt": ed.get("ceo_lock_receipt"),
                }
            )
            working_lines[line_idx0][0] = new_line

        # Compute post-edit 1-based line coordinates and detect numeric NEGATIVE_KEEP lines shifted by paragraph splits
        any_line_count_changed = any(e.get("line_count_changed") for e in resolved_edits)
        reindexed_negative_keep_warnings: list[dict[str, Any]] = []
        if any_line_count_changed:
            extra_before_by_idx0: dict[int, int] = {}
            running_extra = 0
            for idx0, (content, _) in enumerate(working_lines):
                extra_before_by_idx0[idx0] = running_extra
                if "\n" in content:
                    running_extra += content.count("\n")
            for e in resolved_edits:
                idx0 = e["line"] - 1
                e["after_line_start"] = e["line"] + extra_before_by_idx0.get(idx0, 0)

            nk_entries = cm.read_negative_keep(workspace, novel_dir)
            all_split_edits = [e for e in resolved_edits if e.get("line_count_changed")]
            split_edits_by_ch: dict[int, list[dict[str, Any]]] = {}
            for e in all_split_edits:
                split_edits_by_ch.setdefault(e["chapter_id"], []).append(e)
            ch_ne_idx_by_abs: dict[int, dict[int, int]] = {}
            for sl in slices:
                ne_rank = 0
                per_ch_map: dict[int, int] = {}
                for abs_ln in range(sl.start_line, sl.end_line + 1):
                    if 1 <= abs_ln <= len(lines_eol) and lines_eol[abs_ln - 1][0].strip():
                        ne_rank += 1
                        per_ch_map[abs_ln] = ne_rank
                ch_ne_idx_by_abs[sl.chapter_num] = per_ch_map
            for nk in nk_entries:
                nk_ch = nk.get("chapter_id")
                nk_cmode = str(nk.get("coord_mode") or "")
                if nk_cmode not in {"absolute_line", "nonempty_index"}:
                    continue
                aref = str(nk.get("anchor_ref") or "").strip()
                m_num = re.search(r"(\d+)", aref)
                if not m_num:
                    continue
                nk_num = int(m_num.group(1))
                if nk_cmode == "absolute_line":
                    prior_splits = [se for se in all_split_edits if nk_num > se["line"]]
                    if prior_splits:
                        total_added = sum(se["after_line_count"] - 1 for se in prior_splits)
                        reindexed_negative_keep_warnings.append(
                            {
                                "keep_id": nk.get("keep_id"),
                                "chapter_id": nk_ch,
                                "coord_mode": nk_cmode,
                                "anchor_ref": aref,
                                "split_line": prior_splits[0]["line"],
                                "split_lines": [se["line"] for se in prior_splits],
                                "added_lines": total_added,
                                "warning": f"NEGATIVE_KEEP {nk.get('keep_id')} ({aref}) sits after split line(s) {[se['line'] for se in prior_splits]}; absolute line coordinate shifted by +{total_added}",
                            }
                        )
                elif nk_ch in split_edits_by_ch:
                    ch_ne_map = ch_ne_idx_by_abs.get(nk_ch, {})
                    prior_ne_splits: list[tuple[dict[str, Any], int]] = []
                    for se in split_edits_by_ch[nk_ch]:
                        split_ne_coord = ch_ne_map.get(se["line"])
                        if split_ne_coord is not None and nk_num > split_ne_coord:
                            before_ne = 1 if str(se.get("before_line") or "").strip() else 0
                            after_ne = sum(1 for p in str(se.get("after_line") or "").split("\n") if p.strip())
                            ne_delta = after_ne - before_ne
                            if ne_delta != 0:
                                prior_ne_splits.append((se, ne_delta))
                    if prior_ne_splits:
                        total_ne_added = sum(d for _, d in prior_ne_splits)
                        reindexed_negative_keep_warnings.append(
                            {
                                "keep_id": nk.get("keep_id"),
                                "chapter_id": nk_ch,
                                "coord_mode": nk_cmode,
                                "anchor_ref": aref,
                                "split_line": prior_ne_splits[0][0]["line"],
                                "split_lines": [se["line"] for se, _ in prior_ne_splits],
                                "added_lines": total_ne_added,
                                "warning": f"NEGATIVE_KEEP {nk.get('keep_id')} ({aref}) sits after split line(s) {[se['line'] for se, _ in prior_ne_splits]} in chapter {nk_ch}; non-empty paragraph index shifted by {total_ne_added:+d}",
                            }
                        )

        # Enforce all guards BEFORE any write
        override_reason = str(getattr(args, "reason", None) or "").strip()
        ceo_override_flag = bool(getattr(args, "ceo_override", False))
        ceo_override_posted_flag = bool(getattr(args, "ceo_override_posted", False))
        if ceo_override_flag and not override_reason:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "CEO_OVERRIDE_REASON_REQUIRED",
                "--ceo-override requires a non-empty --reason explaining explicit owner instruction.",
            )
        ceo_override_direct = bool((ceo_override_flag or ceo_override_posted_flag) and override_reason)
        prov_items = _load_reader_provenance(batch_dir)
        _check_reader_guards(
            workspace,
            novel_dir,
            bs_doc["edition_id"],
            bs_doc,
            slices,
            resolved_edits,
            ceo_override_posted=(ceo_override_posted_flag or ceo_override_direct),
            provenance_items=prov_items,
            override_protected_provenance=bool(getattr(args, "override_protected_provenance", False)),
            ceo_override_direct=ceo_override_direct,
        )

        default_eol = "\r\n" if str(profile.get("source_eol") or "LF").upper() == "CRLF" else "\n"
        out_parts: list[str] = []
        for content, eol in working_lines:
            if "\n" in content:
                seg_eol = eol or default_eol
                out_parts.append(content.replace("\n", seg_eol) + eol)
            else:
                out_parts.append(content + eol)
        after_text = "".join(out_parts)
        after_bytes = after_text.encode("utf-8")
        after_sha = cm.sha256_bytes(after_bytes)

        # Post-edit POSTED byte-span, duplicate-chapter & chapter-set guard (prevents POSTED boundary drift or chapter heading renumbering)
        after_slices = cm.parse_chapters_from_bytes(after_bytes, profile, mode="reader")
        after_by_ch: dict[int, cm.ChapterSlice] = {}
        for asl in after_slices:
            if asl.chapter_num in after_by_ch:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "DUPLICATE_CHAPTER_IN_READER",
                    f"Edit creates duplicate chapter heading {asl.chapter_num} in Reader_CURRENT.txt",
                )
            after_by_ch[asl.chapter_num] = asl
        cm_rows_post = cm.read_chapter_map(novel_dir)
        batch_scope = (
            {s.chapter_num for s in slices}
            | set(range(bs_doc["reserved_range"]["start"], bs_doc["reserved_range"]["end"] + 1))
            | set(bs_doc.get("active_chapters", []))
            | set(bs_doc.get("chapters_posted", []))
        )
        posted_by_ch_post = {
            int(r["canonical_chapter"]): r["chapter_byte_sha256"]
            for r in cm_rows_post
            if (
                r["edition_id"].casefold() == bs_doc["edition_id"].casefold()
                and r["posted"] == "true"
                and int(r["canonical_chapter"]) in batch_scope
            )
        }
        edited_chs_set = {e["chapter_id"] for e in resolved_edits}
        for pch, expected_psha in posted_by_ch_post.items():
            if (ceo_override_posted_flag or ceo_override_direct) and pch in edited_chs_set:
                continue
            if pch not in after_by_ch or after_by_ch[pch].sha256 != expected_psha:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "POSTED_BOUNDARY_DRIFT",
                    f"Edit would alter or break POSTED chapter ({bs_doc['edition_id']}, {pch}) byte span",
                    {"edition_id": bs_doc["edition_id"], "canonical_chapter": pch},
                )
        before_ch_nums = [s.chapter_num for s in slices]
        after_ch_nums = [s.chapter_num for s in after_slices]
        if after_ch_nums != before_ch_nums:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "READER_CHAPTER_SET_DRIFT",
                f"apply-reader cannot add, remove, reorder, or renumber chapter headings ({before_ch_nums} -> {after_ch_nums})",
                {"before_chapters": before_ch_nums, "after_chapters": after_ch_nums},
            )
        if profile.get("lock_chapter_headings", True) and patch_doc.get("allow_heading_edit") is not True:
            before_headings = {s.chapter_num: s.heading_line for s in slices}
            after_headings = {s.chapter_num: s.heading_line for s in after_slices}
            drifted_headings = [
                {"chapter_id": ch_n, "before": before_headings[ch_n], "after": after_headings[ch_n]}
                for ch_n in before_ch_nums
                if before_headings.get(ch_n) != after_headings.get(ch_n)
            ]
            if drifted_headings:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "CHAPTER_HEADING_LOCKED",
                    f"apply-reader cannot modify locked chapter heading text without explicit allow_heading_edit=true: {drifted_headings[0]}",
                    {"drifted_headings": drifted_headings},
                )

        affected_chapters = sorted({e["chapter_id"] for e in resolved_edits})
        now = cm.utc_now_iso()
        new_bs = copy.deepcopy(bs_doc)
        new_bs["reader_current_sha"] = after_sha
        if new_bs.get("spot_checked") is True:
            new_bs["spot_checked"] = False
        for ch in affected_chapters:
            ch_key = str(ch)
            if ch_key in new_bs["chapters"] and new_bs["chapters"][ch_key]["state"] not in {"hold", "excluded"}:
                new_bs["chapters"][ch_key]["state"] = "patched"
                if not new_bs["chapters"][ch_key].get("input_sha256"):
                    new_bs["chapters"][ch_key]["input_sha256"] = new_bs.get("raw0_sha") or after_sha
        new_bs["updated_at"] = now

        touched_posted_chs = sorted(edited_chs_set & (set(posted_by_ch_post.keys()) | set(bs_doc.get("chapters_posted", []))))
        posted_backup_rel: str | None = None
        updated_posted_chs: list[int] = []
        extra_wal_targets: list[tuple[Path, bytes]] = []
        if touched_posted_chs and (ceo_override_posted_flag or ceo_override_direct):
            ts_compact = now.replace("-", "").replace(":", "").replace("T", "_").split(".")[0].rstrip("Z")
            bak_name = f"{batch_id}_PRE_ERRATA_{ts_compact}_{live_sha[:8]}.txt"
            bak_dir = novel_dir / "history" / "posted_readers"
            bak_dir.mkdir(parents=True, exist_ok=True)
            bak_p = cm.assert_no_junction_escape(bak_dir / bak_name, novel_dir)
            posted_backup_rel = bak_p.relative_to(cm.resolve_real(novel_dir)).as_posix()
            extra_wal_targets.append((bak_p, before_bytes))
            if override_reason:
                new_cm_rows = copy.deepcopy(cm_rows_post)
                ed_cf = bs_doc["edition_id"].casefold()
                cm_mutated = False
                for row in new_cm_rows:
                    if row["edition_id"].casefold() == ed_cf and row["posted"] == "true":
                        rch = int(row["canonical_chapter"])
                        if rch in touched_posted_chs and rch in after_by_ch:
                            row["chapter_byte_sha256"] = after_by_ch[rch].sha256
                            row["posted_reader_relpath"] = f"batches/{batch_id}/Reader_CURRENT.txt"
                            if row.get("status") == "ADOPTED_EXTERNAL_POSTED":
                                row["status"] = "NORMAL"
                                cur_notes = str(row.get("notes") or "").strip()
                                if "adopted_external:" not in cur_notes:
                                    row["notes"] = f"adopted_external:promoted_local_edit;{cur_notes}".rstrip(";")
                            updated_posted_chs.append(rch)
                            cm_mutated = True
                if cm_mutated:
                    extra_wal_targets.append((novel_dir / "CHAPTER_MAP.csv", cm.serialize_chapter_map(new_cm_rows)))

        delta_record: dict[str, Any] = {
            "schema_version": 1,
            "kind": "reader_patch",
            "delta_id": delta_id,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "edition_id": bs_doc["edition_id"],
            "coord_mode": coord_mode,
            "before_sha": live_sha,
            "after_sha": after_sha,
            "affected_chapters": affected_chapters,
            "edits": [
                {
                    "line": e["line"],
                    "chapter_id": e["chapter_id"],
                    "before_line": e["before_line"],
                    "after_line": e["after_line"],
                    "reason": e["reason"],
                    "evidence": e["evidence"],
                    **(
                        {
                            "allow_paragraph_split": True,
                            "line_count_changed": True,
                            "after_line_start": e["after_line_start"],
                            "after_line_count": e["after_line_count"],
                        }
                        if e.get("line_count_changed")
                        else (
                            {"after_line_start": e["after_line_start"], "after_line_count": 1}
                            if any_line_count_changed
                            else {}
                        )
                    ),
                }
                for e in resolved_edits
            ],
            "line_count_changed": any_line_count_changed,
            "rolled_back": False,
            "created_at": now,
        }
        if reindexed_negative_keep_warnings:
            delta_record["reindexed_negative_keep_warnings"] = reindexed_negative_keep_warnings
        if posted_backup_rel:
            delta_record["posted_backup_relpath"] = posted_backup_rel
        if override_reason:
            delta_record["ceo_override_reason"] = override_reason
        if updated_posted_chs:
            delta_record["updated_posted_chapters"] = sorted(updated_posted_chs)
        delta_path = batch_dir / "history" / "deltas" / f"{delta_id}.json"

        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            batch_dir / "history",
            operation="guarded_patch.apply-reader",
            delta_id=delta_id,
            batch_id=batch_id,
            targets=[
                (reader_path, after_bytes),
                (batch_dir / "history" / "Reader_LAST_COMMITTED.txt", after_bytes),
                (batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)),
                (delta_path, cm.dump_json_bytes(delta_record)),
                *extra_wal_targets,
            ],
        )

        before_after_report = [
            {
                "location": f"Chapter {e['chapter_id']}:L{e['line']}",
                "before": e["before_line"],
                "after": e["after_line"],
                "reason": e["reason"],
                "evidence": e["evidence"],
                "status": "APPLIED + VERIFIED",
            }
            for e in resolved_edits
        ]

        res_payload: dict[str, Any] = {
            "status": "OK",
            "operation": "guarded_patch.apply-reader",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "delta_id": delta_id,
            "before_sha": live_sha,
            "after_sha": after_sha,
            "readback_sha": after_sha,
            "affected_chapters": affected_chapters,
            "line_count_changed": any_line_count_changed,
            "before_after": before_after_report,
            "recovered_intents": recovered,
            "transaction": tx,
        }
        if reindexed_negative_keep_warnings:
            res_payload["reindexed_negative_keep_warnings"] = reindexed_negative_keep_warnings
        if posted_backup_rel:
            res_payload["posted_backup_relpath"] = posted_backup_rel
        if override_reason:
            res_payload["ceo_override_reason"] = override_reason
        if updated_posted_chs:
            res_payload["updated_posted_chapters"] = sorted(updated_posted_chs)
        return res_payload


def cmd_sync_manual_edit(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Sync user manual edits on Reader_CURRENT.txt (/save-edits) without mutating NEGATIVE_KEEP.jsonl."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)

    with cm.novel_commit_lock(novel_dir) as recovered:
        if not batch_dir.is_dir():
            raise cm.NWUError(cm.EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
        profile = cm.load_novel_profile(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        cm_rows = cm.read_chapter_map(novel_dir)

        rdr_path = cm.assert_no_junction_escape(batch_dir / "Reader_CURRENT.txt", batch_dir)
        live_bytes = cm.read_bytes_strict(rdr_path)
        live_sha = cm.sha256_bytes(live_bytes)
        rdr_real = os.path.normcase(os.path.realpath(rdr_path))
        expected_committed_sha = bs_doc.get("reader_current_sha")

        if getattr(args, "baseline", None):
            base_path = cm.check_input_path(args.baseline, workspace, novel_id=novel_id)
            if os.path.normcase(os.path.realpath(base_path)) == rdr_real:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "SELF_BASELINE_FORBIDDEN",
                    "--baseline cannot reference Reader_CURRENT.txt itself.",
                )
            if not base_path.is_file():
                raise cm.NWUError(cm.EXIT_IO, "BASELINE_NOT_FOUND", f"Specified --baseline file not found: {base_path}")
        else:
            base_path = batch_dir / "history" / "Reader_LAST_COMMITTED.txt"
            if not base_path.is_file():
                base_path = batch_dir / "RAW0.txt"
            if not base_path.is_file():
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "BASELINE_NOT_FOUND",
                    "No trusted baseline snapshot (Reader_LAST_COMMITTED.txt or RAW0.txt) found.",
                )

        base_bytes = cm.read_bytes_strict(base_path)
        base_sha = cm.sha256_bytes(base_bytes)
        if isinstance(expected_committed_sha, str) and cm.HEX64_RE.match(expected_committed_sha):
            if base_sha != expected_committed_sha:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "UNTRUSTED_BASELINE",
                    f"Baseline SHA {base_sha} does not match committed BATCH_STATE reader_current_sha {expected_committed_sha}.",
                    {"baseline_sha": base_sha, "expected_committed_sha": expected_committed_sha},
                )
        else:
            pinned_raw0 = bs_doc.get("raw0_sha")
            if not (isinstance(pinned_raw0, str) and cm.HEX64_RE.match(pinned_raw0) and base_sha == pinned_raw0):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "UNTRUSTED_BASELINE",
                    "Baseline does not match independently pinned raw0_sha.",
                )

        if live_bytes == base_bytes and expected_committed_sha == live_sha:
            return {
                "status": "NOOP",
                "operation": "guarded_patch.sync-manual-edit",
                "novel_id": novel_id,
                "batch_id": batch_id,
                "reader_current_sha": live_sha,
                "changed_chapters": [],
                "whitespace_or_eol_only_chapters": [],
                "byte_only_change": False,
                "negative_keep_untouched": True,
                "recovered_intents": recovered,
            }

        base_list = cm.parse_chapters_from_bytes(base_bytes, profile, mode="reader")
        live_list = cm.parse_chapters_from_bytes(live_bytes, profile, mode="reader")
        base_spans = {s.chapter_num: s for s in base_list}
        live_spans = {s.chapter_num: s for s in live_list}

        if [(s.chapter_num, s.heading_line) for s in base_list] != [(s.chapter_num, s.heading_line) for s in live_list]:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "HEADING_STRUCTURE_CHANGED",
                f"Manual edit altered chapter headings or order: baseline {[s.chapter_num for s in base_list]} vs live {[s.chapter_num for s in live_list]}.",
            )

        ed_id = bs_doc["edition_id"]
        posted_rows = {
            int(r["canonical_chapter"]): r
            for r in cm_rows
            if r["edition_id"].casefold() == ed_id.casefold() and r["posted"] == "true"
        }

        override_flag = bool(getattr(args, "ceo_override", False) or getattr(args, "ceo_override_posted", False))
        override_reason = str(getattr(args, "reason", None) or "").strip()
        if override_flag and not override_reason:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "CEO_OVERRIDE_REASON_REQUIRED",
                "Overriding POSTED manual edit requires a non-empty --reason.",
            )
        scoped_override_chs: set[int] | None = None
        if getattr(args, "chapters", None):
            scoped_override_chs = set(cm.parse_chapter_selection(args.chapters))

        prov_items = _load_reader_provenance(batch_dir)
        changed_chs: list[int] = []
        byte_only_chs: list[int] = []
        overridden_posted_chs: list[int] = []
        now = cm.utc_now_iso()

        for ch in sorted(live_spans):
            l_sl = live_spans[ch]
            b_sl = base_spans[ch]
            l_norm = _slice_normalized_text(l_sl)
            b_norm = _slice_normalized_text(b_sl)
            if ch in posted_rows:
                prow = posted_rows[ch]
                posted_modified = False
                if prow.get("status") == "ADOPTED_EXTERNAL_POSTED" and not prow.get("chapter_byte_sha256"):
                    if l_norm != b_norm:
                        posted_modified = True
                elif l_sl.sha256 != prow.get("chapter_byte_sha256"):
                    posted_modified = True
                if posted_modified:
                    ch_allowed = override_flag and bool(override_reason) and (scoped_override_chs is None or ch in scoped_override_chs)
                    if not ch_allowed:
                        kind_lbl = "ADOPTED_EXTERNAL_POSTED" if prow.get("status") == "ADOPTED_EXTERNAL_POSTED" else "POSTED"
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "POSTED_CHAPTER_MODIFIED",
                            f"Manual edit modified {kind_lbl} chapter {ch}; pass --ceo-override --reason \"...\" (optionally scoped with --chapters) to sync.",
                        )
                    overridden_posted_chs.append(ch)
            if l_norm == b_norm and l_sl.sha256 != b_sl.sha256:
                byte_only_chs.append(ch)
            if l_norm != b_norm:
                changed_chs.append(ch)
                prov_reason = (
                    f"Synced manual user edit on POSTED chapter via /save-edits: {override_reason}"
                    if ch in overridden_posted_chs
                    else "Synced manual user edit via /save-edits"
                )
                b_lines = b_norm.splitlines()
                l_lines = l_norm.splitlines()
                sm = difflib.SequenceMatcher(None, b_lines, l_lines)
                for tag, i1, i2, j1, j2 in sm.get_opcodes():
                    if tag == "equal":
                        continue
                    if tag == "delete":
                        for bl in b_lines[i1:i2]:
                            if bl.strip():
                                prov_items.append({
                                    "chapter_id": ch,
                                    "actor": "user_manual_edit",
                                    "action": "delete",
                                    "before": bl,
                                    "after": "",
                                    "reason": prov_reason,
                                    "timestamp": now,
                                })
                    elif tag == "insert":
                        for ll in l_lines[j1:j2]:
                            if ll.strip():
                                prov_items.append({
                                    "chapter_id": ch,
                                    "actor": "user_manual_edit",
                                    "action": "edit",
                                    "before": "",
                                    "after": ll,
                                    "reason": prov_reason,
                                    "timestamp": now,
                                })
                    elif tag == "replace":
                        b_seg = b_lines[i1:i2]
                        l_seg = l_lines[j1:j2]
                        paired = min(len(b_seg), len(l_seg))
                        for k in range(paired):
                            bl, ll = b_seg[k], l_seg[k]
                            if bl != ll and (ll.strip() or bl.strip()):
                                prov_items.append({
                                    "chapter_id": ch,
                                    "actor": "user_manual_edit",
                                    "action": "delete" if not ll.strip() else "edit",
                                    "before": bl,
                                    "after": ll,
                                    "reason": prov_reason,
                                    "timestamp": now,
                                })
                        for bl in b_seg[paired:]:
                            if bl.strip():
                                prov_items.append({
                                    "chapter_id": ch,
                                    "actor": "user_manual_edit",
                                    "action": "delete",
                                    "before": bl,
                                    "after": "",
                                    "reason": prov_reason,
                                    "timestamp": now,
                                })
                        for ll in l_seg[paired:]:
                            if ll.strip():
                                prov_items.append({
                                    "chapter_id": ch,
                                    "actor": "user_manual_edit",
                                    "action": "edit",
                                    "before": "",
                                    "after": ll,
                                    "reason": prov_reason,
                                    "timestamp": now,
                                })

        byte_only_change = bool(live_bytes != base_bytes and not changed_chs)
        stale_targets = sorted(set(changed_chs) | set(byte_only_chs))
        if byte_only_change and not stale_targets:
            stale_targets = sorted(live_spans.keys())

        new_bs = copy.deepcopy(bs_doc)
        if stale_targets or live_sha != expected_committed_sha:
            for ch in stale_targets:
                ckey = str(ch)
                if ckey in new_bs.get("chapters", {}) and new_bs["chapters"][ckey].get("state") not in {"hold", "excluded"}:
                    new_bs["chapters"][ckey]["state"] = "patched" if ch in overridden_posted_chs else "stale"
            new_bs["lifecycle_flags"]["release_ready"] = False
            new_bs["lifecycle_flags"]["semantic_verified"] = False
            if new_bs.get("spot_checked") is True:
                new_bs["spot_checked"] = False

        extra_sync_targets: list[tuple[Path, bytes]] = []
        posted_backup_rel: str | None = None
        if overridden_posted_chs:
            base_sha8 = cm.sha256_bytes(base_bytes)[:8]
            ts_compact = now.replace("-", "").replace(":", "").replace("T", "_").split(".")[0].rstrip("Z")
            bak_dir = novel_dir / "history" / "posted_readers"
            bak_dir.mkdir(parents=True, exist_ok=True)
            bak_p = cm.assert_no_junction_escape(bak_dir / f"{batch_id}_PRE_MANUAL_{ts_compact}_{base_sha8}.txt", novel_dir)
            posted_backup_rel = bak_p.relative_to(cm.resolve_real(novel_dir)).as_posix()
            extra_sync_targets.append((bak_p, base_bytes))
            new_cm_rows = copy.deepcopy(cm_rows)
            ed_cf = ed_id.casefold()
            cm_mutated = False
            for row in new_cm_rows:
                if row["edition_id"].casefold() == ed_cf and row["posted"] == "true":
                    rch = int(row["canonical_chapter"])
                    if rch in overridden_posted_chs and rch in live_spans:
                        row["chapter_byte_sha256"] = live_spans[rch].sha256
                        row["posted_reader_relpath"] = f"batches/{batch_id}/Reader_CURRENT.txt"
                        if row.get("status") == "ADOPTED_EXTERNAL_POSTED":
                            row["status"] = "NORMAL"
                            cur_notes = str(row.get("notes") or "").strip()
                            if "adopted_external:" not in cur_notes:
                                row["notes"] = f"adopted_external:promoted_local_manual_edit;{cur_notes}".rstrip(";")
                        cm_mutated = True
            if cm_mutated:
                extra_sync_targets.append((novel_dir / "CHAPTER_MAP.csv", cm.serialize_chapter_map(new_cm_rows)))

        new_bs["reader_current_sha"] = live_sha
        new_bs["updated_at"] = now
        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            batch_dir / "history",
            operation="guarded_patch.sync-manual-edit",
            batch_id=batch_id,
            targets=[
                (batch_dir / "history" / "Reader_LAST_COMMITTED.txt", live_bytes),
                (batch_dir / "history" / "provenance.jsonl", cm.dump_jsonl_bytes(prov_items)),
                (batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)),
                *extra_sync_targets,
            ],
        )
        return {
            "status": "OK",
            "operation": "guarded_patch.sync-manual-edit",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "reader_current_sha": live_sha,
            "changed_chapters": changed_chs,
            "overridden_posted_chapters": overridden_posted_chs,
            "posted_backup_relpath": posted_backup_rel,
            "override_reason": override_reason if overridden_posted_chs else None,
            "whitespace_or_eol_only_chapters": byte_only_chs,
            "byte_only_change": byte_only_change,
            "provenance_actor": "user_manual_edit",
            "negative_keep_untouched": True,
            "recovered_intents": recovered,
            "transaction": tx,
        }


def _load_bulk_replace_rules(workspace: Path, novel_id: str, args: argparse.Namespace) -> list[dict[str, Any]]:
    """Parse replacement rules from --find/--replace or --rules-file."""
    rules: list[dict[str, Any]] = []
    rules_file = getattr(args, "rules_file", None)
    if rules_file:
        rpath = cm.check_input_path(rules_file, workspace, novel_id=novel_id)
        doc = cm.read_json_file(rpath)
        raw_list = doc.get("replacements") if isinstance(doc, dict) else doc
        if not isinstance(raw_list, list) or not raw_list:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_BULK_REPLACE_RULES", "rules-file must be a non-empty list or {\"replacements\": [...]}")
        for idx, item in enumerate(raw_list, 1):
            if not isinstance(item, dict) or not isinstance(item.get("find"), str) or not item["find"]:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_BULK_REPLACE_RULES", f"Rule #{idx} requires non-empty string 'find'")
            if not isinstance(item.get("replace"), str):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_BULK_REPLACE_RULES", f"Rule #{idx} requires string 'replace'")
            rules.append(
                {
                    "find": item["find"],
                    "replace": item["replace"],
                    "regex": bool(item.get("regex", False)),
                    "case_sensitive": bool(item.get("case_sensitive", True)),
                    "reason": str(item.get("reason") or "").strip(),
                }
            )
    if getattr(args, "find", None) is not None:
        if not args.find:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_BULK_REPLACE_RULES", "--find cannot be empty")
        if getattr(args, "replace", None) is None:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_BULK_REPLACE_RULES", "--find requires --replace")
        rules.append(
            {
                "find": args.find,
                "replace": args.replace,
                "regex": bool(getattr(args, "regex", False)),
                "case_sensitive": not bool(getattr(args, "ignore_case", False)),
                "reason": str(getattr(args, "reason", None) or "").strip(),
            }
        )
    if not rules:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_BULK_REPLACE_RULES", "Supply --find/--replace or --rules-file")
    return rules


def cmd_bulk_replace(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Intentional Replace All executed deterministically in Python with WAL backup, SHA sync, and guard enforcement."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)
    rules = _load_bulk_replace_rules(workspace, novel_id, args)

    compiled_rules: list[tuple[re.Pattern[str] | None, dict[str, Any]]] = []
    for r in rules:
        if r["regex"] or not r["case_sensitive"]:
            flags = 0 if r["case_sensitive"] else re.IGNORECASE
            pat_str = r["find"] if r["regex"] else re.escape(r["find"])
            try:
                compiled_rules.append((re.compile(pat_str, flags), r))
            except re.error as exc:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_BULK_REPLACE_REGEX", f"Invalid regex {r['find']!r}: {exc}") from exc
        else:
            compiled_rules.append((None, r))

    ceo_override_flag = bool(getattr(args, "ceo_override", False))
    ceo_override_posted_flag = bool(getattr(args, "ceo_override_posted", False))
    override_reason = str(getattr(args, "reason", None) or "").strip()
    if ceo_override_flag and not override_reason:
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "CEO_OVERRIDE_REASON_REQUIRED",
            "--ceo-override requires a non-empty --reason explaining explicit owner instruction.",
        )
    ceo_override_direct = bool((ceo_override_flag or ceo_override_posted_flag) and override_reason)
    check_only = bool(getattr(args, "check_only", False))
    allow_heading_edit = bool(getattr(args, "allow_heading_edit", False))
    scoped_chapters: set[int] | None = (
        set(cm.parse_chapter_selection(args.chapters)) if getattr(args, "chapters", None) else None
    )

    lock_ctx = contextlib.nullcontext([]) if check_only else cm.novel_commit_lock(novel_dir)
    with lock_ctx as recovered:
        if not batch_dir.is_dir():
            raise cm.NWUError(cm.EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
        profile = cm.load_novel_profile(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        reader_path = cm.assert_no_junction_escape(batch_dir / "Reader_CURRENT.txt", batch_dir)
        before_bytes = cm.read_bytes_strict(reader_path)
        live_sha = cm.sha256_bytes(before_bytes)

        pinned_rdr_sha = bs_doc.get("reader_current_sha")
        if isinstance(pinned_rdr_sha, str) and cm.HEX64_RE.match(pinned_rdr_sha) and pinned_rdr_sha != live_sha:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "UNSYNCED_MANUAL_EDIT",
                f"Reader_CURRENT.txt SHA ({live_sha}) drifted from BATCH_STATE reader_current_sha ({pinned_rdr_sha}). "
                "Run guarded_patch.py sync-manual-edit (/save-edits) before bulk-replace so manual edits are tracked.",
                {"pinned_reader_current_sha": pinned_rdr_sha, "live_reader_sha": live_sha},
            )

        before_text = before_bytes.decode("utf-8", errors="strict")
        slices = cm.parse_chapters_from_bytes(before_bytes, profile, mode="reader")
        lines_eol = _split_lines_keep_eol(before_text)
        working_lines = [list(pair) for pair in lines_eol]
        heading_line_nums = {s.start_line for s in slices}
        lock_headings = bool(profile.get("lock_chapter_headings", True)) and not allow_heading_edit

        resolved_edits: list[dict[str, Any]] = []
        total_replacements = 0
        for idx0, (orig_content, _eol) in enumerate(lines_eol):
            line_num = idx0 + 1
            owner_ch = _find_owner_chapter(line_num, slices)
            if owner_ch is None:
                continue
            if scoped_chapters is not None and owner_ch not in scoped_chapters:
                continue
            if lock_headings and line_num in heading_line_nums:
                continue
            cur = orig_content
            line_hits = 0
            matched_reasons: list[str] = []
            for pat, r in compiled_rules:
                if pat is None:
                    cnt = cur.count(r["find"])
                    if cnt:
                        cur = cur.replace(r["find"], r["replace"])
                        line_hits += cnt
                        if r["reason"]:
                            matched_reasons.append(r["reason"])
                else:
                    if r["regex"]:
                        cur, cnt = pat.subn(r["replace"], cur)
                    else:
                        cur, cnt = pat.subn(lambda _m, rep=r["replace"]: rep, cur)
                    if cnt:
                        line_hits += cnt
                        if r["reason"]:
                            matched_reasons.append(r["reason"])
            if cur != orig_content:
                if "\n" in cur or "\r" in cur:
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_BULK_REPLACE_NEWLINE",
                        f"bulk-replace replacement at chapter {owner_ch}:L{line_num} cannot introduce raw newlines.",
                    )
                working_lines[idx0][0] = cur
                total_replacements += line_hits
                reason_txt = "; ".join(dict.fromkeys(matched_reasons)) or override_reason or "Intentional bulk-replace"
                resolved_edits.append(
                    {
                        "line": line_num,
                        "chapter_id": owner_ch,
                        "before_line": orig_content,
                        "after_line": cur,
                        "reason": reason_txt,
                        "evidence": "bulk-replace",
                    }
                )

        if not resolved_edits:
            return {
                "status": "NOOP",
                "operation": "guarded_patch.bulk-replace",
                "novel_id": novel_id,
                "batch_id": batch_id,
                "check_only": check_only,
                "reader_current_sha": live_sha,
                "matched_lines": 0,
                "total_replacements": 0,
                "affected_chapters": [],
                "recovered_intents": recovered,
            }

        prov_items = _load_reader_provenance(batch_dir)
        _check_reader_guards(
            workspace,
            novel_dir,
            bs_doc["edition_id"],
            bs_doc,
            slices,
            resolved_edits,
            ceo_override_posted=(ceo_override_posted_flag or ceo_override_direct),
            provenance_items=prov_items,
            override_protected_provenance=bool(getattr(args, "override_protected_provenance", False)),
            ceo_override_direct=ceo_override_direct,
        )

        after_text = "".join(c + e for c, e in working_lines)
        after_bytes = after_text.encode("utf-8")
        after_sha = cm.sha256_bytes(after_bytes)
        after_slices = cm.parse_chapters_from_bytes(after_bytes, profile, mode="reader")
        after_by_ch = {asl.chapter_num: asl for asl in after_slices}

        before_ch_nums = [s.chapter_num for s in slices]
        after_ch_nums = [s.chapter_num for s in after_slices]
        if after_ch_nums != before_ch_nums:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "READER_CHAPTER_SET_DRIFT",
                f"bulk-replace cannot add, remove, reorder, or renumber chapter headings ({before_ch_nums} -> {after_ch_nums})",
                {"before_chapters": before_ch_nums, "after_chapters": after_ch_nums},
            )

        affected_chapters = sorted({e["chapter_id"] for e in resolved_edits})
        if check_only:
            return {
                "status": "OK",
                "check_only": True,
                "operation": "guarded_patch.bulk-replace",
                "novel_id": novel_id,
                "batch_id": batch_id,
                "before_sha": live_sha,
                "would_after_sha": after_sha,
                "matched_lines": len(resolved_edits),
                "total_replacements": total_replacements,
                "affected_chapters": affected_chapters,
                "sample_changes": [
                    {
                        "location": f"Chapter {e['chapter_id']}:L{e['line']}",
                        "before": e["before_line"],
                        "after": e["after_line"],
                    }
                    for e in resolved_edits[:20]
                ],
            }

        cm_rows_post = cm.read_chapter_map(novel_dir)
        batch_scope = (
            {s.chapter_num for s in slices}
            | set(range(bs_doc["reserved_range"]["start"], bs_doc["reserved_range"]["end"] + 1))
            | set(bs_doc.get("active_chapters", []))
            | set(bs_doc.get("chapters_posted", []))
        )
        posted_by_ch_post = {
            int(r["canonical_chapter"]): r["chapter_byte_sha256"]
            for r in cm_rows_post
            if (
                r["edition_id"].casefold() == bs_doc["edition_id"].casefold()
                and r["posted"] == "true"
                and int(r["canonical_chapter"]) in batch_scope
            )
        }
        edited_chs_set = set(affected_chapters)
        for pch, expected_psha in posted_by_ch_post.items():
            if (ceo_override_posted_flag or ceo_override_direct) and pch in edited_chs_set:
                continue
            if pch not in after_by_ch or after_by_ch[pch].sha256 != expected_psha:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "POSTED_BOUNDARY_DRIFT",
                    f"bulk-replace would alter POSTED chapter ({bs_doc['edition_id']}, {pch}) byte span",
                    {"edition_id": bs_doc["edition_id"], "canonical_chapter": pch},
                )

        delta_id = _gen_delta_id()
        now = cm.utc_now_iso()
        new_bs = copy.deepcopy(bs_doc)
        new_bs["reader_current_sha"] = after_sha
        if new_bs.get("spot_checked") is True:
            new_bs["spot_checked"] = False
        for ch in affected_chapters:
            ch_key = str(ch)
            if ch_key in new_bs["chapters"] and new_bs["chapters"][ch_key]["state"] not in {"hold", "excluded"}:
                new_bs["chapters"][ch_key]["state"] = "patched"
                if not new_bs["chapters"][ch_key].get("input_sha256"):
                    new_bs["chapters"][ch_key]["input_sha256"] = new_bs.get("raw0_sha") or after_sha
        new_bs["updated_at"] = now

        touched_posted_chs = sorted(edited_chs_set & (set(posted_by_ch_post.keys()) | set(bs_doc.get("chapters_posted", []))))
        posted_backup_rel: str | None = None
        updated_posted_chs: list[int] = []
        extra_wal_targets: list[tuple[Path, bytes]] = []
        if touched_posted_chs and (ceo_override_posted_flag or ceo_override_direct):
            ts_compact = now.replace("-", "").replace(":", "").replace("T", "_").split(".")[0].rstrip("Z")
            bak_name = f"{batch_id}_PRE_BULK_{ts_compact}_{live_sha[:8]}.txt"
            bak_dir = novel_dir / "history" / "posted_readers"
            bak_dir.mkdir(parents=True, exist_ok=True)
            bak_p = cm.assert_no_junction_escape(bak_dir / bak_name, novel_dir)
            posted_backup_rel = bak_p.relative_to(cm.resolve_real(novel_dir)).as_posix()
            extra_wal_targets.append((bak_p, before_bytes))
            if override_reason:
                new_cm_rows = copy.deepcopy(cm_rows_post)
                ed_cf = bs_doc["edition_id"].casefold()
                cm_mutated = False
                for row in new_cm_rows:
                    if row["edition_id"].casefold() == ed_cf and row["posted"] == "true":
                        rch = int(row["canonical_chapter"])
                        if rch in touched_posted_chs and rch in after_by_ch:
                            row["chapter_byte_sha256"] = after_by_ch[rch].sha256
                            row["posted_reader_relpath"] = f"batches/{batch_id}/Reader_CURRENT.txt"
                            if row.get("status") == "ADOPTED_EXTERNAL_POSTED":
                                row["status"] = "NORMAL"
                                cur_notes = str(row.get("notes") or "").strip()
                                if "adopted_external:" not in cur_notes:
                                    row["notes"] = f"adopted_external:promoted_local_bulk_replace;{cur_notes}".rstrip(";")
                            updated_posted_chs.append(rch)
                            cm_mutated = True
                if cm_mutated:
                    extra_wal_targets.append((novel_dir / "CHAPTER_MAP.csv", cm.serialize_chapter_map(new_cm_rows)))

        delta_record: dict[str, Any] = {
            "schema_version": 1,
            "kind": "reader_patch",
            "subcommand": "bulk-replace",
            "delta_id": delta_id,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "edition_id": bs_doc["edition_id"],
            "coord_mode": "absolute_line",
            "before_sha": live_sha,
            "after_sha": after_sha,
            "affected_chapters": affected_chapters,
            "rules_applied": [{"find": r["find"], "replace": r["replace"], "regex": r["regex"]} for r in rules],
            "edits": [
                {
                    "line": e["line"],
                    "chapter_id": e["chapter_id"],
                    "before_line": e["before_line"],
                    "after_line": e["after_line"],
                    "reason": e["reason"],
                    "evidence": e["evidence"],
                }
                for e in resolved_edits
            ],
            "line_count_changed": False,
            "rolled_back": False,
            "created_at": now,
        }
        if posted_backup_rel:
            delta_record["posted_backup_relpath"] = posted_backup_rel
        if override_reason:
            delta_record["ceo_override_reason"] = override_reason
        if updated_posted_chs:
            delta_record["updated_posted_chapters"] = sorted(updated_posted_chs)

        delta_path = batch_dir / "history" / "deltas" / f"{delta_id}.json"
        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            batch_dir / "history",
            operation="guarded_patch.bulk-replace",
            delta_id=delta_id,
            batch_id=batch_id,
            targets=[
                (reader_path, after_bytes),
                (batch_dir / "history" / "Reader_LAST_COMMITTED.txt", after_bytes),
                (batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)),
                (delta_path, cm.dump_json_bytes(delta_record)),
                *extra_wal_targets,
            ],
        )
        return {
            "status": "OK",
            "operation": "guarded_patch.bulk-replace",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "delta_id": delta_id,
            "before_sha": live_sha,
            "after_sha": after_sha,
            "matched_lines": len(resolved_edits),
            "total_replacements": total_replacements,
            "affected_chapters": affected_chapters,
            "posted_backup_relpath": posted_backup_rel,
            "updated_posted_chapters": sorted(updated_posted_chs),
            "sample_changes": [
                {
                    "location": f"Chapter {e['chapter_id']}:L{e['line']}",
                    "before": e["before_line"],
                    "after": e["after_line"],
                }
                for e in resolved_edits[:20]
            ],
            "recovered_intents": recovered,
            "transaction": tx,
        }


# ---------------------------------------------------------------------------
# Subcommand 2: commit-deltas (Tier-2 7-File Transactional Merge)
# ---------------------------------------------------------------------------

_NWU_VALID_CAT_RE = re.compile(r"^(entity|lore|mechanic|object|media|language|ui)\.[a-z0-9_]+$")


def _normalize_adopted_term(
    term: dict[str, Any],
    idx: int,
    *,
    used_canonical_ids: set[str] | None = None,
    existing_canonical_id: str | None = None,
) -> dict[str, Any]:
    """Deterministically normalize a minimal legacy adopted glossary entry to full NWU MASTER_GLOSSARY schema."""
    if not isinstance(term, dict):
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"Adopted glossary entry #{idx + 1} must be a JSON object")
    out = copy.deepcopy(term)
    raw_src = out.get("source")
    raw_dst = out.get("target")
    if not isinstance(raw_src, str) or not raw_src.strip():
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"Adopted glossary entry #{idx + 1} requires non-empty string 'source'")
    if not isinstance(raw_dst, str) or not raw_dst.strip():
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"Adopted glossary entry #{idx + 1} requires non-empty string 'target'")
    src = raw_src.strip()
    dst = raw_dst.strip()
    explicit_cid = out.get("canonical_id")
    if isinstance(explicit_cid, str) and explicit_cid.strip():
        cid = explicit_cid.strip()
    elif isinstance(existing_canonical_id, str) and existing_canonical_id.strip():
        cid = existing_canonical_id.strip()
    else:
        used = used_canonical_ids if used_canonical_ids is not None else set()
        seq = idx + 1
        while f"ADOPT_{seq:04d}" in used:
            seq += 1
        cid = f"ADOPT_{seq:04d}"
    if used_canonical_ids is not None:
        used_canonical_ids.add(cid)
    out["canonical_id"] = cid
    out["source"] = src
    raw_vars = out.get("source_variants")
    if raw_vars is None:
        out["source_variants"] = []
    elif isinstance(raw_vars, list):
        if any(not isinstance(v, str) for v in raw_vars):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"Adopted glossary entry #{idx + 1} source_variants items must be strings")
        out["source_variants"] = list(dict.fromkeys(v.strip() for v in raw_vars if v.strip()))
    else:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"Adopted glossary entry #{idx + 1} source_variants must be a list of strings")
    out["target"] = dst
    cat = str(out.get("category") or "entity.term").strip().lower()
    if not _NWU_VALID_CAT_RE.match(cat):
        cat_map = {
            "character": "entity.character",
            "location": "entity.location",
            "organization": "entity.organization",
            "faction": "entity.organization",
            "title": "entity.title",
            "creature": "entity.creature",
            "item": "object.item",
            "skill": "mechanic.skill",
            "realm": "lore.realm",
            "event": "lore.event",
        }
        cat = cat_map.get(cat, "entity.term")
    out["category"] = cat
    out.setdefault("subcategory", "")
    if not out.get("senses"):
        out["senses"] = [{"sense_id": "s1", "meaning": dst or src, "usage_type": "proper"}]
    out.setdefault("gender", "unknown")
    out.setdefault("scope", "global")
    lock = str(out.get("target_lock") or "open")
    out["target_lock"] = lock
    out.setdefault("authority_tier", "ceo_locked" if lock == "ceo_lock" else "canon_verified")
    out.setdefault("decision_status", "approved")
    out.setdefault("owner", "JOB2_TERMINOLOGY")
    out.setdefault("first_use", None)
    out.setdefault("occurrences_by_batch", {})
    out.setdefault("witness", None)
    out.setdefault("source_context_short", "")
    out.setdefault("negative_guards", [])
    out.setdefault("source_version", "adopted")
    prov = str(out.get("provenance") or "adopted_legacy").strip()
    if not prov.lower().startswith("adopted_"):
        prov = f"adopted_{prov}"
    out["provenance"] = prov
    out.setdefault("version", 1)
    out.setdefault("change_history", [])
    out.setdefault("remark", "")
    return out


def _apply_master_glossary_ops(
    workspace: Path,
    mg_doc: dict[str, Any],
    ops: list[dict[str, Any]],
    *,
    default_edition_id: str = "default",
    normalize_adopted: bool = False,
    ceo_override_direct: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    new_mg = copy.deepcopy(mg_doc)
    terms: list[dict[str, Any]] = new_mg["terms"]
    changes: list[dict[str, Any]] = []
    statuses: list[str] = []

    def _mkey(t: dict[str, Any]) -> str:
        return f"{str(t.get('source', '')).strip()}||{str(t.get('scope', 'global'))}"

    def _all_variants(t: dict[str, Any]) -> set[str]:
        s = {str(t.get("source", "")).strip()}
        for v in t.get("source_variants") or []:
            s.add(str(v).strip())
        s.discard("")
        return s

    used_canonical_ids: set[str] = {
        str(t.get("canonical_id") or "").strip()
        for t in terms
        if isinstance(t, dict) and str(t.get("canonical_id") or "").strip()
    }
    for op_idx, op_item in enumerate(ops):
        op = op_item.get("op", "upsert")
        term_payload = op_item.get("term") or op_item.get("entry")
        if normalize_adopted and op != "delete" and isinstance(term_payload, dict):
            mk_tmp = _mkey(term_payload)
            ex_match = next((t for t in terms if _mkey(t) == mk_tmp), None)
            ex_cid = str(ex_match.get("canonical_id") or "").strip() if isinstance(ex_match, dict) else None
            term_payload = _normalize_adopted_term(
                term_payload,
                op_idx,
                used_canonical_ids=used_canonical_ids,
                existing_canonical_id=ex_cid,
            )
        if op == "delete":
            src = str(op_item.get("source", (term_payload or {}).get("source", ""))).strip()
            scope = str(op_item.get("scope", (term_payload or {}).get("scope", "global")))
            mkey = f"{src}||{scope}"
            idx = next((i for i, t in enumerate(terms) if _mkey(t) == mkey), None)
            if idx is None:
                statuses.append("NOOP")
                continue
            existing = terms[idx]
            if op_item.get("edition_id") is not None and str(op_item["edition_id"]).strip().casefold() != default_edition_id.casefold():
                raise cm.NWUError(cm.EXIT_CONFLICT, "CEO_LOCK_VIOLATION", f"op_item edition_id {op_item.get('edition_id')!r} conflicts with active edition {default_edition_id!r}")
            if existing.get("target_lock") == "ceo_lock" and not ceo_override_direct:
                raise cm.NWUError(cm.EXIT_CONFLICT, "CEO_LOCK_VIOLATION", f"Cannot delete ceo_lock term {mkey} without --ceo-override --reason \"...\"")
            if op_item.get("expected_version") is not None:
                exp_ver = op_item["expected_version"]
                if not cm.is_strict_int(exp_ver) or exp_ver < 1:
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"Invalid expected_version deleting term {mkey}: {exp_ver!r}")
                if existing.get("version") != exp_ver:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"Version conflict deleting term {mkey}")
            elif op_item.get("expected_before") is not None:
                if op_item["expected_before"] != existing:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"Before-snapshot conflict deleting term {mkey}")
            elif not op_item.get("allow_overwrite"):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "MERGE_CONFLICT",
                    f"Deleting MASTER_GLOSSARY term {mkey} requires expected_version, expected_before, or allow_overwrite=true",
                )
            removed = terms.pop(idx)
            changes.append({"target": "MASTER_GLOSSARY.json", "op": "delete", "merge_key": mkey, "before": removed, "after": None})
            statuses.append("MERGE")
            continue

        if not isinstance(term_payload, dict):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", "MASTER_GLOSSARY op requires 'term' object")

        mkey = _mkey(term_payload)
        idx = next((i for i, t in enumerate(terms) if _mkey(t) == mkey), None)
        new_vars = _all_variants(term_payload)

        # Global alias collision check across all OTHER terms
        for i, other in enumerate(terms):
            if i == idx:
                continue
            overlap = new_vars & _all_variants(other)
            if overlap and (other.get("scope") == term_payload.get("scope") or "global" in {other.get("scope"), term_payload.get("scope")}):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "ALIAS_COLLISION",
                    f"Glossary alias collision on {sorted(overlap)} between {mkey} and {_mkey(other)}",
                )

        if idx is None:
            if op == "update":
                raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"Cannot update non-existent glossary term {mkey}")
            terms.append(copy.deepcopy(term_payload))
            changes.append({"target": "MASTER_GLOSSARY.json", "op": "add", "merge_key": mkey, "before": None, "after": copy.deepcopy(term_payload)})
            statuses.append("MERGE")
        else:
            existing = terms[idx]
            if existing == term_payload:
                statuses.append("NOOP")
                continue
            if op_item.get("edition_id") is not None and str(op_item["edition_id"]).strip().casefold() != default_edition_id.casefold():
                raise cm.NWUError(cm.EXIT_CONFLICT, "CEO_LOCK_VIOLATION", f"op_item edition_id {op_item.get('edition_id')!r} conflicts with active edition {default_edition_id!r}")
            if existing.get("target_lock") == "ceo_lock" and not ceo_override_direct:
                protected_changed = any(
                    existing.get(fld) != term_payload.get(fld)
                    for fld in ("target", "target_lock", "authority_tier", "source_variants", "decision_status", "scope")
                )
                if protected_changed:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "CEO_LOCK_VIOLATION",
                        f"Cannot unlock or alter protected fields of ceo_lock term {mkey} without --ceo-override --reason \"...\"",
                    )
            if op_item.get("expected_version") is not None:
                exp_ver = op_item["expected_version"]
                if not cm.is_strict_int(exp_ver) or exp_ver < 1:
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"Invalid expected_version updating term {mkey}: {exp_ver!r}")
                if existing.get("version") != exp_ver:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "MERGE_CONFLICT",
                        f"Version conflict on MASTER_GLOSSARY {mkey}: expected {exp_ver}, live {existing.get('version')}",
                    )
            elif op_item.get("expected_before") is not None:
                if op_item["expected_before"] != existing:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "MERGE_CONFLICT",
                        f"Before-snapshot conflict on MASTER_GLOSSARY {mkey}",
                    )
            elif op != "add":
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "MERGE_CONFLICT",
                    f"Updating existing MASTER_GLOSSARY term {mkey} requires expected_version or expected_before to prevent lost updates",
                )
            if op == "add":
                raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"Term {mkey} already exists with differing value")
            before_copy = copy.deepcopy(existing)
            new_term = copy.deepcopy(term_payload)
            if cm.is_strict_int(existing.get("version")) and cm.is_strict_int(new_term.get("version")):
                if new_term["version"] < existing["version"]:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "MERGE_CONFLICT",
                        f"Cannot downgrade MASTER_GLOSSARY term {mkey} version from {existing['version']} to {new_term['version']}",
                    )
                if new_term["version"] == existing["version"]:
                    new_term["version"] = existing["version"] + 1
            terms[idx] = new_term
            changes.append({"target": "MASTER_GLOSSARY.json", "op": "update", "merge_key": mkey, "before": before_copy, "after": copy.deepcopy(new_term)})
            statuses.append("MERGE")

    if changes:
        new_mg["updated_at"] = cm.utc_now_iso()
    errs = vs.validate_json_schema(new_mg, vs.load_schema(cm.schemas_dir(workspace), "MASTER_GLOSSARY.schema.json"))
    if errs:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_MASTER_GLOSSARY", f"Merged MASTER_GLOSSARY invalid: {errs[0]}", {"errors": errs})
    return new_mg, changes, statuses


def _apply_negative_keep_ops(
    workspace: Path,
    novel_id: str,
    records: list[dict[str, Any]],
    ops: list[dict[str, Any]],
    *,
    default_edition_id: str = "default",
    ceo_override_direct: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    new_recs = copy.deepcopy(records)
    changes: list[dict[str, Any]] = []
    statuses: list[str] = []
    schema = vs.load_schema(cm.schemas_dir(workspace), "NEGATIVE_KEEP.schema.json")

    for op_item in ops:
        op = op_item.get("op", "upsert")
        rec = op_item.get("record") or op_item.get("entry")
        if op == "delete":
            raw_ch = op_item.get("chapter_id", (rec or {}).get("chapter_id"))
            if not cm.is_strict_int(raw_ch) or raw_ch < 1:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"NEGATIVE_KEEP delete requires strict positive integer chapter_id, got {raw_ch!r}")
            ch_id = raw_ch
            src_ex = str(op_item.get("source_exact", (rec or {}).get("source_exact", "")))
            keep_id_arg = op_item.get("keep_id") or ((rec or {}).get("keep_id") if isinstance(rec, dict) else None)
            coord_arg = op_item.get("coord_mode") or ((rec or {}).get("coord_mode") if isinstance(rec, dict) else None)
            anchor_arg = op_item.get("anchor_ref") or ((rec or {}).get("anchor_ref") if isinstance(rec, dict) else None)
            scope_arg = op_item.get("scope") or ((rec or {}).get("scope") if isinstance(rec, dict) else None)
            if keep_id_arg:
                match_indices = [i for i, r in enumerate(new_recs) if str(r.get("keep_id") or "") == str(keep_id_arg)]
                has_explicit_ch = "chapter_id" in op_item or (isinstance(rec, dict) and "chapter_id" in rec)
                has_explicit_sx = "source_exact" in op_item or (isinstance(rec, dict) and "source_exact" in rec)
                for mi in match_indices:
                    mr = new_recs[mi]
                    if has_explicit_ch and int(mr["chapter_id"]) != ch_id:
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "MERGE_CONFLICT",
                            f"NEGATIVE_KEEP delete keep_id={keep_id_arg!r} chapter_id conflict: delta={ch_id}, existing={mr['chapter_id']}",
                        )
                    if has_explicit_sx and str(mr.get("source_exact") or "") != src_ex:
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "MERGE_CONFLICT",
                            f"NEGATIVE_KEEP delete keep_id={keep_id_arg!r} source_exact conflict",
                        )
            elif coord_arg is not None or anchor_arg is not None or scope_arg is not None:
                match_indices = [
                    i for i, r in enumerate(new_recs)
                    if int(r["chapter_id"]) == ch_id
                    and str(r["source_exact"]) == src_ex
                    and (coord_arg is None or str(r.get("coord_mode") or "") == str(coord_arg))
                    and (anchor_arg is None or str(r.get("anchor_ref") or "") == str(anchor_arg))
                    and (scope_arg is None or str(r.get("scope") or "") == str(scope_arg))
                ]
            else:
                match_indices = [
                    i for i, r in enumerate(new_recs)
                    if int(r["chapter_id"]) == ch_id and str(r["source_exact"]) == src_ex
                ]
            if not match_indices:
                statuses.append("NOOP")
                continue
            if len(match_indices) > 1:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "AMBIGUOUS_NEGATIVE_KEEP_DELETE",
                    f"Ambiguous NEGATIVE_KEEP delete for ({ch_id}, {src_ex!r}) matched {len(match_indices)} loci; supply keep_id or full locus keys",
                )
            idx = match_indices[0]
            existing_del = new_recs[idx]
            if op_item.get("edition_id") is not None and str(op_item["edition_id"]).strip().casefold() != default_edition_id.casefold():
                raise cm.NWUError(cm.EXIT_CONFLICT, "CEO_LOCK_VIOLATION", f"op_item edition_id {op_item.get('edition_id')!r} conflicts with active edition {default_edition_id!r}")
            if existing_del.get("type") == "ceo_lock" and not ceo_override_direct:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "CEO_LOCK_VIOLATION",
                    f"Cannot delete ceo_lock NEGATIVE_KEEP record ({ch_id}, {src_ex!r}) without --ceo-override --reason \"...\"",
                )
            exp_before = op_item.get("expected_before")
            if exp_before is not None:
                if exp_before != existing_del:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"NEGATIVE_KEEP expected_before mismatch on deleting ({ch_id}, {src_ex!r})")
            elif not op_item.get("allow_overwrite"):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "MERGE_CONFLICT",
                    f"Deleting NEGATIVE_KEEP record ({ch_id}, {src_ex!r}) requires expected_before or allow_overwrite=true",
                )
            removed = new_recs.pop(idx)
            changes.append({"target": "NEGATIVE_KEEP.jsonl", "op": "delete", "key": list(_nk_locus_key(removed)), "before": removed, "after": None})
            statuses.append("MERGE")
            continue

        if not isinstance(rec, dict):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", "NEGATIVE_KEEP op requires 'record'")
        errs = vs.validate_json_schema(rec, schema)
        if errs:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_NEGATIVE_KEEP", errs[0], {"errors": errs})
        k = _nk_locus_key(rec)
        idx = next((i for i, r in enumerate(new_recs) if _nk_locus_key(r) == k), None)
        if idx is None:
            if any(str(r.get("keep_id") or "") == str(rec["keep_id"]) for r in new_recs):
                raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"NEGATIVE_KEEP duplicate keep_id {rec['keep_id']!r} on another locus")
            new_recs.append(copy.deepcopy(rec))
            changes.append({"target": "NEGATIVE_KEEP.jsonl", "op": "add", "key": list(k), "before": None, "after": copy.deepcopy(rec)})
            statuses.append("MERGE")
        else:
            existing = new_recs[idx]
            if existing == rec:
                statuses.append("NOOP")
                continue
            if op_item.get("edition_id") is not None and str(op_item["edition_id"]).strip().casefold() != default_edition_id.casefold():
                raise cm.NWUError(cm.EXIT_CONFLICT, "CEO_LOCK_VIOLATION", f"op_item edition_id {op_item.get('edition_id')!r} conflicts with active edition {default_edition_id!r}")
            if existing.get("type") == "ceo_lock" and not ceo_override_direct:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "CEO_LOCK_VIOLATION",
                    f"Cannot modify ceo_lock NEGATIVE_KEEP record {k} without --ceo-override --reason \"...\"",
                )
            if op_item.get("expected_before") is not None:
                if op_item["expected_before"] != existing:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"NEGATIVE_KEEP expected_before mismatch on key {k}")
            elif not op_item.get("allow_overwrite"):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "MERGE_CONFLICT",
                    f"Updating existing NEGATIVE_KEEP record {k} requires expected_before or allow_overwrite=true",
                )
            if op == "add" or (op_item.get("expected_keep_id") and existing["keep_id"] != op_item["expected_keep_id"]):
                raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"NEGATIVE_KEEP conflict on key {k}")
            if op == "upsert" and existing["keep_id"] != rec["keep_id"] and not op_item.get("allow_overwrite"):
                raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"NEGATIVE_KEEP conflicting keep_id on key {k}")
            before_copy = copy.deepcopy(existing)
            new_recs[idx] = copy.deepcopy(rec)
            changes.append({"target": "NEGATIVE_KEEP.jsonl", "op": "update", "key": list(k), "before": before_copy, "after": copy.deepcopy(rec)})
            statuses.append("MERGE")
    return new_recs, changes, statuses


def _load_archived_issue_ids(novel_dir: Path) -> set[str]:
    """Return casefolded issue_ids from history/ISSUES_AND_LESSONS_ARCHIVE.csv (fail-closed on invalid archive)."""
    hist_dir = novel_dir / "history"
    if hist_dir.exists() or hist_dir.is_symlink():
        cm.assert_no_junction_escape(hist_dir, novel_dir)
    arc_path = hist_dir / "ISSUES_AND_LESSONS_ARCHIVE.csv"
    if arc_path.is_symlink():
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "PATH_CONTAINMENT_VIOLATION",
            f"Archive path cannot be a symlink: {arc_path}",
        )
    if not arc_path.exists():
        return set()
    cm.assert_no_junction_escape(arc_path, hist_dir)
    if not arc_path.is_file():
        raise cm.NWUError(
            cm.EXIT_IO,
            "INVALID_ISSUES_ARCHIVE",
            f"Existing ISSUES_AND_LESSONS_ARCHIVE.csv is not a regular file: {arc_path}",
        )
    arc_text = cm.read_utf8_strict(arc_path)
    arc_errs = vs.validate_issues_lessons_csv(arc_text)
    if arc_errs:
        raise cm.NWUError(
            cm.EXIT_IO,
            "INVALID_ISSUES_ARCHIVE",
            f"Existing ISSUES_AND_LESSONS_ARCHIVE.csv is invalid: {arc_errs[0]}",
            {"errors": arc_errs},
        )
    return {r["issue_id"].casefold() for r in csv.DictReader(io.StringIO(arc_text, newline=""))}


def _apply_issues_ops(
    rows: list[dict[str, str]],
    ops: list[dict[str, Any]],
    *,
    archived_issue_ids: set[str] | None = None,
) -> tuple[list[dict[str, str]], list[dict[str, Any]], list[str]]:
    new_rows = copy.deepcopy(rows)
    archived_cf = archived_issue_ids or set()
    changes: list[dict[str, Any]] = []
    statuses: list[str] = []

    for op_item in ops:
        op = op_item.get("op", "upsert")
        row = op_item.get("row") or op_item.get("entry")
        if op == "delete":
            iid = str(op_item.get("issue_id", (row or {}).get("issue_id", "")))
            idx = next((i for i, r in enumerate(new_rows) if r["issue_id"].casefold() == iid.casefold()), None)
            if idx is None:
                statuses.append("NOOP")
                continue
            existing = new_rows[idx]
            exp_before = op_item.get("expected_before")
            if exp_before is not None:
                if not isinstance(exp_before, dict):
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"expected_before on {iid} must be a dict")
                norm_before = {col: str(exp_before.get(col, "")) for col in vs.ISSUES_LESSONS_HEADERS}
                if norm_before != existing:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"ISSUES_AND_LESSONS expected_before mismatch on deleting {iid}")
            elif not op_item.get("allow_overwrite"):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "MERGE_CONFLICT",
                    f"Deleting ISSUES_AND_LESSONS row {iid} requires expected_before or allow_overwrite=true",
                )
            removed = new_rows.pop(idx)
            changes.append(
                {
                    "target": "ISSUES_AND_LESSONS.csv",
                    "op": "delete",
                    "issue_id": iid,
                    "affected_chapters": op_item.get("affected_chapters", []),
                    "before": removed,
                    "after": None,
                }
            )
            statuses.append("MERGE")
            continue

        if not isinstance(row, dict):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", "ISSUES_AND_LESSONS op requires 'row'")
        norm_row = {col: str(row.get(col, "")) for col in vs.ISSUES_LESSONS_HEADERS}
        iid = norm_row["issue_id"]
        idx = next((i for i, r in enumerate(new_rows) if r["issue_id"].casefold() == iid.casefold()), None)
        if idx is None:
            if iid.casefold() in archived_cf:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "DUPLICATE_ARCHIVED_ISSUE_ID",
                    f"Cannot add issue_id {iid!r}: already exists in history/ISSUES_AND_LESSONS_ARCHIVE.csv",
                )
            new_rows.append(norm_row)
            changes.append(
                {
                    "target": "ISSUES_AND_LESSONS.csv",
                    "op": "add",
                    "issue_id": iid,
                    "affected_chapters": op_item.get("affected_chapters", []),
                    "before": None,
                    "after": norm_row,
                }
            )
            statuses.append("MERGE")
        else:
            existing = new_rows[idx]
            if existing == norm_row:
                statuses.append("NOOP")
                continue
            if op == "add" or (op_item.get("expected_status") and existing["status"] != op_item["expected_status"]):
                raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"ISSUES_AND_LESSONS conflict on {iid}")
            exp_before = op_item.get("expected_before")
            if exp_before is not None:
                if not isinstance(exp_before, dict):
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"expected_before on {iid} must be a dict")
                norm_before = {col: str(exp_before.get(col, "")) for col in vs.ISSUES_LESSONS_HEADERS}
                if norm_before != existing:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"ISSUES_AND_LESSONS expected_before mismatch on {iid}")
            else:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "MERGE_CONFLICT",
                    f"Updating existing ISSUES_AND_LESSONS row {iid} requires matching expected_before to prevent lost updates",
                )
            before_copy = copy.deepcopy(existing)
            new_rows[idx] = norm_row
            changes.append(
                {
                    "target": "ISSUES_AND_LESSONS.csv",
                    "op": "update",
                    "issue_id": iid,
                    "affected_chapters": op_item.get("affected_chapters", []),
                    "before": before_copy,
                    "after": norm_row,
                }
            )
            statuses.append("MERGE")
    return new_rows, changes, statuses


def _apply_chapter_map_ops(
    rows: list[dict[str, str]],
    ops: list[dict[str, Any]],
    ceo_override_posted: bool,
    *,
    allow_adopt_external_posted: bool = False,
) -> tuple[list[dict[str, str]], list[dict[str, Any]], list[str]]:
    new_rows = copy.deepcopy(rows)
    changes: list[dict[str, Any]] = []
    statuses: list[str] = []

    def _ckey(r: dict[str, str]) -> tuple[str, str]:
        return (r["edition_id"].casefold(), str(r["canonical_chapter"]))

    for op_item in ops:
        op = op_item.get("op", "upsert")
        row = op_item.get("row") or op_item.get("entry")
        if op == "delete":
            kobj = op_item.get("key") or row or {}
            ed = str(kobj.get("edition_id", ""))
            ch = str(kobj.get("canonical_chapter", ""))
            idx = next((i for i, r in enumerate(new_rows) if _ckey(r) == (ed.casefold(), ch)), None)
            if idx is None:
                statuses.append("NOOP")
                continue
            existing = new_rows[idx]
            if existing["posted"] == "true" and not ceo_override_posted:
                raise cm.NWUError(cm.EXIT_CONFLICT, "POSTED_ROW_PROTECTED", f"Cannot delete POSTED row ({ed}, {ch}) without --ceo-override-posted")
            exp_before = op_item.get("expected_before")
            if exp_before is not None:
                if not isinstance(exp_before, dict):
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"expected_before on ({ed}, {ch}) must be a dict")
                norm_before = {col: str(exp_before.get(col, "")) for col in vs.CHAPTER_MAP_HEADERS}
                if norm_before != existing:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"CHAPTER_MAP expected_before mismatch on deleting ({ed}, {ch})")
            elif not op_item.get("allow_overwrite"):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "MERGE_CONFLICT",
                    f"Deleting CHAPTER_MAP row ({ed}, {ch}) requires expected_before or allow_overwrite=true",
                )
            removed = new_rows.pop(idx)
            changes.append(
                {
                    "target": "CHAPTER_MAP.csv",
                    "op": "delete",
                    "edition_id": existing["edition_id"],
                    "canonical_chapter": int(existing["canonical_chapter"]),
                    "before": removed,
                    "after": None,
                }
            )
            statuses.append("MERGE")
            continue

        if not isinstance(row, dict):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", "CHAPTER_MAP op requires 'row'")
        norm_row = {col: str(row.get(col, "")) for col in vs.CHAPTER_MAP_HEADERS}
        ck = _ckey(norm_row)
        idx = next((i for i, r in enumerate(new_rows) if _ckey(r) == ck), None)
        if idx is None:
            if norm_row["status"] == "ADOPTED_EXTERNAL_POSTED" and not allow_adopt_external_posted:
                raise cm.NWUError(
                    cm.EXIT_GATE_BLOCKED,
                    "ADOPTED_EXTERNAL_POSTED_ONLY_IN_NEW_ADOPTION",
                    f"CHAPTER_MAP row {ck} cannot enter status 'ADOPTED_EXTERNAL_POSTED' outside --stage-context new-adoption",
                )
            new_rows.append(norm_row)
            changes.append(
                {
                    "target": "CHAPTER_MAP.csv",
                    "op": "add",
                    "edition_id": norm_row["edition_id"],
                    "canonical_chapter": int(norm_row["canonical_chapter"]),
                    "before": None,
                    "after": norm_row,
                }
            )
            statuses.append("MERGE")
        else:
            existing = new_rows[idx]
            if existing == norm_row:
                statuses.append("NOOP")
                continue
            if op == "add":
                raise cm.NWUError(cm.EXIT_CONFLICT, "MERGE_CONFLICT", f"CHAPTER_MAP row {ck} already exists")
            if "expected_before" in op_item:
                exp_raw = op_item["expected_before"]
                exp_norm = {col: str(exp_raw.get(col, "")) for col in vs.CHAPTER_MAP_HEADERS} if isinstance(exp_raw, dict) else None
                if exp_norm != existing:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "MERGE_CONFLICT",
                        f"CHAPTER_MAP row {ck} modified concurrently (expected_before mismatch)",
                    )
            elif not op_item.get("allow_overwrite"):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "CHAPTER_MAP_EXPECTED_BEFORE_REQUIRED",
                    f"Updating existing CHAPTER_MAP row {ck} requires expected_before or allow_overwrite=true",
                )
            if norm_row["status"] == "ADOPTED_EXTERNAL_POSTED" and existing["status"] != "ADOPTED_EXTERNAL_POSTED" and not allow_adopt_external_posted:
                raise cm.NWUError(
                    cm.EXIT_GATE_BLOCKED,
                    "ADOPTED_EXTERNAL_POSTED_ONLY_IN_NEW_ADOPTION",
                    f"CHAPTER_MAP row {ck} cannot transition into 'ADOPTED_EXTERNAL_POSTED' outside --stage-context new-adoption",
                )
            # Protect ALL columns on POSTED rows unless --ceo-override-posted
            if existing["posted"] == "true" and not ceo_override_posted:
                for pcol in vs.CHAPTER_MAP_HEADERS:
                    if existing[pcol] != norm_row[pcol]:
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "POSTED_ROW_PROTECTED",
                            f"Cannot mutate '{pcol}' on POSTED CHAPTER_MAP row ({existing['edition_id']}, {existing['canonical_chapter']}) without --ceo-override-posted",
                        )
            before_copy = copy.deepcopy(existing)
            new_rows[idx] = norm_row
            changes.append(
                {
                    "target": "CHAPTER_MAP.csv",
                    "op": "update",
                    "edition_id": norm_row["edition_id"],
                    "canonical_chapter": int(norm_row["canonical_chapter"]),
                    "before": before_copy,
                    "after": norm_row,
                }
            )
            statuses.append("MERGE")
    return new_rows, changes, statuses


def _apply_markdown_ops(
    filename: str,
    live_text: str,
    ops: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]], list[str]]:
    text = live_text
    changes: list[dict[str, Any]] = []
    statuses: list[str] = []

    for op_item in ops:
        mode = op_item.get("mode")
        if mode == "replace_full":
            base_sha = op_item.get("base_sha256")
            content = op_item.get("content")
            if not isinstance(base_sha, str) or not isinstance(content, str):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"{filename} replace_full requires base_sha256 and content")
            cur_sha = cm.sha256_bytes(text.encode("utf-8"))
            if cur_sha != base_sha:
                raise cm.NWUError(cm.EXIT_CONFLICT, "BASE_SHA_MISMATCH", f"{filename} base_sha256 mismatch: expected {base_sha}, live {cur_sha}")
            if content == text:
                statuses.append("NOOP")
                continue
            changes.append(
                {
                    "target": filename,
                    "mode": "replace_full",
                    "before_sha": cur_sha,
                    "after_sha": cm.sha256_bytes(content.encode("utf-8")),
                    "before_text": text,
                    "after_text": content,
                    "scan_tokens": op_item.get("scan_tokens", []),
                }
            )
            text = content
            statuses.append("MERGE")

        elif mode == "append_rule":
            sec_id = op_item.get("section_id")
            rule_id = op_item.get("rule_id")
            content = op_item.get("content")
            if not all(isinstance(x, str) and x.strip() for x in (sec_id, rule_id, content)):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"{filename} append_rule requires section_id, rule_id, content")
            rule_line = content.strip()
            if f"[rule_id: {rule_id}]" not in rule_line:
                rule_line = f"- `[rule_id: {rule_id}]` {rule_line}"

            lines = text.splitlines(keepends=True)
            # Check if rule_id already exists anywhere outside HTML comments (<!-- ... -->)
            in_comment = False
            found_noop = False
            for ln in lines:
                s_ln = ln.strip()
                if in_comment:
                    if "-->" in s_ln:
                        in_comment = False
                    continue
                if "<!--" in s_ln:
                    if "-->" not in s_ln:
                        in_comment = True
                    # Strip inline comment portion before scanning
                    check_ln = re.sub(r"<!--.*?-->", "", ln)
                    check_ln = check_ln.split("<!--", 1)[0]
                else:
                    check_ln = ln
                m = _RULE_ID_RE.search(check_ln)
                if m and m.group(1).strip() == rule_id:
                    if ln.strip() == rule_line:
                        statuses.append("NOOP")
                        found_noop = True
                        break
                    raise cm.NWUError(cm.EXIT_CONFLICT, "DUPLICATE_RULE_ID", f"{filename} already contains differing rule_id {rule_id!r}")
            if not found_noop:
                # Find target section header and insert before next section header
                sec_start: int | None = None
                insert_at: int = len(lines)
                for i, ln in enumerate(lines):
                    ms = _SECTION_HEADING_RE.match(ln.strip())
                    if ms:
                        if sec_start is not None:
                            insert_at = i
                            break
                        if ms.group(1) == sec_id:
                            sec_start = i
                if sec_start is None:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "SECTION_NOT_FOUND", f"Section {sec_id!r} not found in {filename}")
                # Trim trailing blank lines immediately before insert_at for clean formatting
                while insert_at > sec_start + 1 and not lines[insert_at - 1].strip():
                    insert_at -= 1
                eol = "\r\n" if "\r\n" in text else "\n"
                added_prev_eol = False
                if insert_at > 0 and not lines[insert_at - 1].endswith(("\n", "\r")):
                    lines[insert_at - 1] = lines[insert_at - 1] + eol
                    added_prev_eol = True
                lines.insert(insert_at, rule_line + eol)
                new_text = "".join(lines)
                changes.append(
                    {
                        "target": filename,
                        "mode": "append_rule",
                        "section_id": sec_id,
                        "rule_id": rule_id,
                        "before_line": None,
                        "after_line": rule_line,
                        "added_prev_eol": added_prev_eol,
                        "scan_tokens": op_item.get("scan_tokens", []),
                    }
                )
                text = new_text
                statuses.append("MERGE")
        else:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "FREE_PROSE_MERGE_FORBIDDEN",
                f"{filename} requires mode 'append_rule' (unique section_id, rule_id) or 'replace_full' (strict base_sha256)",
            )
    return text, changes, statuses


def _get_by_keypath(doc: dict[str, Any], keypath: str) -> Any:
    cur: Any = doc
    for part in keypath.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise cm.NWUError(cm.EXIT_CONFLICT, "KEYPATH_NOT_FOUND", f"Key path {keypath!r} not found in NOVEL_PROFILE.json")
        cur = cur[part]
    return cur


def _try_get_by_keypath(doc: dict[str, Any], keypath: str) -> tuple[bool, Any]:
    cur: Any = doc
    for part in keypath.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return False, None
        cur = cur[part]
    return True, cur


def _set_by_keypath(doc: dict[str, Any], keypath: str, value: Any, *, create_parents: bool = False) -> None:
    parts = keypath.split(".")
    cur: Any = doc
    for part in parts[:-1]:
        if not isinstance(cur, dict):
            raise cm.NWUError(cm.EXIT_CONFLICT, "KEYPATH_INVALID", f"Parent of {keypath!r} is not an object")
        if part not in cur:
            if create_parents:
                cur[part] = {}
            else:
                raise cm.NWUError(cm.EXIT_CONFLICT, "KEYPATH_NOT_FOUND", f"Key path {keypath!r} not found in NOVEL_PROFILE.json")
        cur = cur[part]
    if not isinstance(cur, dict):
        raise cm.NWUError(cm.EXIT_CONFLICT, "KEYPATH_INVALID", f"Parent of {keypath!r} is not an object")
    cur[parts[-1]] = copy.deepcopy(value)


def _delete_by_keypath(doc: dict[str, Any], keypath: str) -> None:
    parts = keypath.split(".")
    cur: Any = doc
    for part in parts[:-1]:
        if not isinstance(cur, dict) or part not in cur:
            return
        cur = cur[part]
    if isinstance(cur, dict):
        cur.pop(parts[-1], None)


def _apply_novel_profile_ops(
    workspace: Path,
    live_bytes: bytes,
    profile_doc: dict[str, Any],
    ops: list[dict[str, Any]],
    *,
    allow_create_keys: bool = False,
    ceo_override_direct: bool = False,
    override_reason: str = "",
) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    new_doc = copy.deepcopy(profile_doc)
    cur_sha = cm.sha256_bytes(live_bytes)
    changes: list[dict[str, Any]] = []
    statuses: list[str] = []

    for op_item in ops:
        mode = op_item.get("mode")
        if mode == "replace_full":
            base_sha = op_item.get("base_sha256")
            content = op_item.get("content")
            if not isinstance(base_sha, str) or not isinstance(content, dict):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", "NOVEL_PROFILE replace_full requires base_sha256 and content object")
            if base_sha != cur_sha:
                raise cm.NWUError(cm.EXIT_CONFLICT, "BASE_SHA_MISMATCH", f"NOVEL_PROFILE base_sha256 mismatch: expected {base_sha}, live {cur_sha}")
            if content == new_doc:
                statuses.append("NOOP")
                continue
            changes.append({"target": "NOVEL_PROFILE.json", "mode": "replace_full", "before": copy.deepcopy(new_doc), "after": copy.deepcopy(content)})
            new_doc = copy.deepcopy(content)
            cur_sha = cm.sha256_bytes(cm.dump_json_bytes(new_doc))
            statuses.append("MERGE")

        elif mode == "patch_keys":
            key_patches = op_item.get("key_patches")
            if not isinstance(key_patches, dict) or not key_patches:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", "NOVEL_PROFILE patch_keys requires non-empty key_patches dict")
            for kpath, spec in key_patches.items():
                if not isinstance(spec, dict) or "expected_before" not in spec or "after" not in spec:
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", f"key_patches[{kpath!r}] requires expected_before and after")
                existed, cur_val = _try_get_by_keypath(new_doc, kpath)
                if not existed:
                    if not allow_create_keys or spec["expected_before"] is not None:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "KEYPATH_NOT_FOUND", f"Key path {kpath!r} not found in NOVEL_PROFILE.json")
                    _set_by_keypath(new_doc, kpath, spec["after"], create_parents=True)
                    changes.append(
                        {
                            "target": "NOVEL_PROFILE.json",
                            "mode": "patch_keys",
                            "key_path": kpath,
                            "existed_before": False,
                            "before": None,
                            "after": copy.deepcopy(spec["after"]),
                        }
                    )
                    statuses.append("MERGE")
                    continue
                if cur_val == spec["after"]:
                    statuses.append("NOOP")
                    continue
                if cur_val != spec["expected_before"]:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "KEYPATH_CONFLICT",
                        f"NOVEL_PROFILE key {kpath!r} mismatch: expected {spec['expected_before']!r}, live {cur_val!r}",
                    )
                _set_by_keypath(new_doc, kpath, spec["after"])
                changes.append(
                    {
                        "target": "NOVEL_PROFILE.json",
                        "mode": "patch_keys",
                        "key_path": kpath,
                        "existed_before": True,
                        "before": copy.deepcopy(cur_val),
                        "after": copy.deepcopy(spec["after"]),
                    }
                )
                statuses.append("MERGE")
        else:
            raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_PROFILE_MERGE_MODE", "NOVEL_PROFILE requires mode 'replace_full' or 'patch_keys'")

    if new_doc.get("novel_id") != profile_doc.get("novel_id"):
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "NOVEL_ID_IMMUTABLE",
            f"NOVEL_PROFILE.json novel_id cannot be mutated ({profile_doc.get('novel_id')!r} -> {new_doc.get('novel_id')!r})",
        )
    errs = vs.validate_json_schema(new_doc, vs.load_schema(cm.schemas_dir(workspace), "NOVEL_PROFILE.schema.json"))
    errs.extend(vs.validate_novel_profile_invariants(new_doc))
    if errs:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_NOVEL_PROFILE", f"Merged NOVEL_PROFILE invalid: {errs[0]}", {"errors": errs})

    # Bridge Guard on profile authority promotion: UNRESOLVED -> PINNED_PRIMARY or non-PRIMARY -> PRIMARY requires explicit --ceo-override --reason
    before_ed_status = {ed["edition_id"].casefold(): ed.get("status") for ed in profile_doc.get("editions", [])}
    promoted_editions = [
        ed["edition_id"]
        for ed in new_doc.get("editions", [])
        if ed.get("status") == "PRIMARY" and before_ed_status.get(ed["edition_id"].casefold()) != "PRIMARY"
    ]
    authority_promoted = (
        profile_doc.get("source_authority_state") == "UNRESOLVED"
        and new_doc.get("source_authority_state") == "PINNED_PRIMARY"
    )
    if authority_promoted or promoted_editions:
        target_ed = promoted_editions[0] if promoted_editions else new_doc.get("primary_edition_id", "")
        check_profile = copy.deepcopy(new_doc)
        check_profile["source_authority_state"] = "UNRESOLVED"
        cm.verify_bridge_guard(
            workspace,
            profile_doc.get("novel_id", ""),
            check_profile,
            target_ed,
            chapter_range=None,
            allow_unresolved_source=ceo_override_direct,
            override_reason=override_reason,
        )

    return new_doc, changes, statuses


_PRESET_REFRESH_ALLOWED_TARGETS = frozenset({"CANON_STYLE.md", "DOMAIN_ERRORS_AND_LORE.md", "NOVEL_PROFILE.json"})


def _validate_preset_refresh_ops(
    workspace: Path,
    raw_ops: list[dict[str, Any]],
    baseline_manifest: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, tuple[str, str, bytes, str]]]:
    """Enforce S1-Q3 strict allowlist, single-read SHA provenance, baseline old_sha256 parity & replace_future_config."""
    provenance_records: list[dict[str, Any]] = []
    approved_updates: dict[str, tuple[str, str, bytes, str]] = {}
    ws_real = cm.resolve_real(workspace)
    base_by_slug: dict[str, dict[str, Any]] = {
        str(item["slug"]): item
        for item in (baseline_manifest.get("files") or [])
        if isinstance(item, dict) and isinstance(item.get("slug"), str)
    }

    for idx, op in enumerate(raw_ops, 1):
        tgt = op.get("target")
        if tgt not in _PRESET_REFRESH_ALLOWED_TARGETS:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "PRESET_REFRESH_FORBIDDEN_TARGET",
                f"preset-refresh hard-blocks target {tgt!r}; only {sorted(_PRESET_REFRESH_ALLOWED_TARGETS)} are permitted",
                {"target": tgt, "line": idx},
            )
        if op.get("operator_approved") is not True:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "PRESET_REFRESH_OPERATOR_APPROVAL_REQUIRED",
                f"preset-refresh op line {idx} requires operator_approved=true",
            )
        rule_action = op.get("rule_action")
        if rule_action not in {"additive_rule", "replace_future_config"}:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "PRESET_REFRESH_INVALID_RULE_ACTION",
                f"preset-refresh op line {idx} requires rule_action in ('additive_rule', 'replace_future_config')",
            )
        preset_rel = op.get("preset_relpath")
        old_sha = op.get("old_sha256")
        new_sha = op.get("new_sha256")
        if not isinstance(preset_rel, str) or not vs.is_safe_relative_path(preset_rel):
            raise cm.NWUError(cm.EXIT_USAGE, "PRESET_REFRESH_INVALID_PROVENANCE", f"Line {idx} invalid preset_relpath: {preset_rel!r}")
        norm_prel = preset_rel.replace("\\", "/")
        if norm_prel.startswith("user_config/presets/genres/") and norm_prel.endswith(".md"):
            p_origin = "user"
        elif norm_prel.startswith("presets/genres/") and norm_prel.endswith(".md"):
            p_origin = "tracked"
        else:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "PRESET_REFRESH_INVALID_PROVENANCE",
                f"Line {idx} preset_relpath must reside under presets/genres/*.md or user_config/presets/genres/*.md: {norm_prel!r}",
            )
        if not isinstance(old_sha, str) or not cm.HEX64_RE.match(old_sha):
            raise cm.NWUError(cm.EXIT_USAGE, "PRESET_REFRESH_INVALID_PROVENANCE", f"Line {idx} requires 64-hex old_sha256 matching baseline snapshot")
        if not isinstance(new_sha, str) or not cm.HEX64_RE.match(new_sha):
            raise cm.NWUError(cm.EXIT_USAGE, "PRESET_REFRESH_INVALID_PROVENANCE", f"Line {idx} invalid new_sha256")

        live_preset = cm.assert_no_junction_escape(ws_real / norm_prel, ws_real)
        if not live_preset.is_file():
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "PRESET_REFRESH_SOURCE_SHA_MISMATCH",
                f"Line {idx} live preset {norm_prel} missing",
            )
        slug = cm.validate_genre_slug(live_preset.stem, "preset_relpath")
        active_preset_path, active_origin = cm.resolve_genre_preset(ws_real, slug)
        if active_origin != p_origin or not cm.paths_equal(live_preset, active_preset_path):
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "PRESET_REFRESH_SHADOWED_BY_USER_OVERRIDE",
                f"Line {idx} preset {norm_prel} ({p_origin}) is shadowed by active {active_origin} preset {active_preset_path.relative_to(ws_real).as_posix()}; refresh the active preset instead",
            )
        base_entry = base_by_slug.get(slug)
        if base_entry is None:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "PRESET_REFRESH_UNKNOWN_BASELINE_PRESET",
                f"Line {idx} preset slug {slug!r} is not part of this novel's seeded preset baseline ({sorted(base_by_slug.keys())})",
            )
        if base_entry.get("sha256") != old_sha:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "PRESET_REFRESH_BASELINE_SHA_MISMATCH",
                f"Line {idx} old_sha256 ({old_sha}) does not match baseline snapshot SHA ({base_entry.get('sha256')}) for preset {slug!r}",
            )
        # Single-read live preset bytes so SHA verification and snapshot write share identical bytes (zero TOCTOU)
        if slug in approved_updates:
            _, prev_rel, _, prev_sha = approved_updates[slug]
            if prev_rel != norm_prel or prev_sha != new_sha:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "PRESET_REFRESH_CONFLICTING_OPS",
                    f"Line {idx} conflicts with earlier preset-refresh provenance for slug {slug!r}",
                )
        else:
            live_bytes = cm.read_bytes_strict(live_preset)
            if cm.sha256_bytes(live_bytes) != new_sha:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "PRESET_REFRESH_SOURCE_SHA_MISMATCH",
                    f"Line {idx} live preset {norm_prel} SHA does not match provenance new_sha256",
                )
            approved_updates[slug] = (p_origin, norm_prel, live_bytes, new_sha)

        if tgt == "NOVEL_PROFILE.json":
            if rule_action != "replace_future_config" or op.get("mode") != "patch_keys":
                raise cm.NWUError(
                    cm.EXIT_GATE_BLOCKED,
                    "PRESET_REFRESH_PROFILE_SCOPE_VIOLATION",
                    "preset-refresh on NOVEL_PROFILE.json requires rule_action='replace_future_config' and mode='patch_keys'",
                )
            kpatches = op.get("key_patches")
            if not isinstance(kpatches, dict) or not kpatches:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA", "NOVEL_PROFILE patch_keys must be non-empty")
            for kpath in kpatches:
                if not kpath.startswith("effective_config.") or kpath == "effective_config.":
                    raise cm.NWUError(
                        cm.EXIT_GATE_BLOCKED,
                        "PRESET_REFRESH_PROFILE_SCOPE_VIOLATION",
                        f"preset-refresh may ONLY patch explicit child keys under NOVEL_PROFILE.json#effective_config.<subkey> (blocked key_path={kpath!r})",
                    )
                if kpath == "effective_config.seeded_from" or kpath.startswith("effective_config.seeded_from."):
                    raise cm.NWUError(
                        cm.EXIT_GATE_BLOCKED,
                        "PRESET_REFRESH_PROFILE_SCOPE_VIOLATION",
                        "effective_config.seeded_from is atomically managed by preset-refresh snapshot sync",
                    )

        provenance_records.append(
            {
                "target": tgt,
                "slug": slug,
                "preset_relpath": norm_prel,
                "old_sha256": old_sha,
                "new_sha256": new_sha,
                "rule_action": rule_action,
                "operator_approved": True,
            }
        )
    return provenance_records, approved_updates


def _read_snapshot_tree_bytes(novel_dir: Path) -> dict[str, str]:
    """Capture current staging/seeded_preset_snapshot/ UTF-8 file contents for atomic rollback."""
    snap_dir = novel_dir / "staging" / "seeded_preset_snapshot"
    if not snap_dir.is_dir():
        return {}
    snap_real = cm.assert_no_junction_escape(snap_dir, novel_dir)
    out: dict[str, str] = {}
    for fp in sorted(snap_real.rglob("*")):
        if fp.is_file() and not fp.is_symlink():
            rel = fp.relative_to(snap_real).as_posix()
            out[rel] = cm.read_utf8_strict(fp)
    return out


def cmd_commit_deltas(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    check_only = bool(getattr(args, "check_only", False))
    novel_id = cm.validate_identifier(args.novel, "--novel")
    stage_context = str(getattr(args, "stage_context", "batch") or "batch")
    batch_arg = getattr(args, "batch", None)
    if stage_context == "batch":
        if not batch_arg:
            raise cm.NWUError(cm.EXIT_USAGE, "MISSING_BATCH_ID", "--batch is required when --stage-context is 'batch'")
        batch_id: str | None = cm.validate_identifier(batch_arg, "--batch")
    else:
        batch_id = cm.validate_identifier(batch_arg, "--batch") if batch_arg else None

    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False) if batch_id else None
    deltas_path = cm.check_input_path(args.deltas, workspace, novel_id=novel_id)

    deltas_bytes = cm.read_bytes_strict(deltas_path)
    deltas_sha = cm.sha256_bytes(deltas_bytes)
    try:
        raw_text = deltas_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise cm.NWUError(cm.EXIT_IO, "INVALID_UTF8", f"Deltas file {deltas_path} is not valid UTF-8: {exc}") from exc
    raw_ops: list[dict[str, Any]] = []
    for idx, ln in enumerate(raw_text.splitlines(), 1):
        if not ln.strip():
            continue
        try:
            obj = cm.strict_json_loads(ln)
        except (json.JSONDecodeError, ValueError) as exc:
            raise cm.NWUError(cm.EXIT_USAGE, "DELTA_JSON_ERROR", f"Invalid JSON at line {idx} of {deltas_path}: {exc}") from exc
        if not isinstance(obj, dict) or obj.get("target") not in cm.TIER2_FILES:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DELTA_TARGET", f"Line {idx} target must be one of {cm.TIER2_FILES}")
        raw_ops.append(obj)

    if raw_ops:
        delta_id = raw_ops[0].get("delta_id") or _gen_delta_id()
        cm.validate_identifier(delta_id, "delta_id")
    else:
        delta_id = None

    ops_by_file: dict[str, list[dict[str, Any]]] = {}
    for op in raw_ops:
        ops_by_file.setdefault(op["target"], []).append(op)

    adoption_doc: dict[str, Any] | None = None
    adoption_receipt_sha: str | None = None
    if stage_context == "new-adoption":
        ar_arg = getattr(args, "adoption_receipt", None)
        if not ar_arg:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "ADOPTION_RECEIPT_REQUIRED",
                "--stage-context new-adoption requires --adoption-receipt <adoption_manifest.json>",
            )
        ar_path = cm.check_input_path(ar_arg, workspace, novel_id=novel_id)
        ar_bytes = cm.read_bytes_strict(ar_path)
        adoption_receipt_sha = cm.sha256_bytes(ar_bytes)
        try:
            adoption_doc = cm.strict_json_loads(ar_bytes.decode("utf-8", errors="strict"))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_ADOPTION_RECEIPT", f"Cannot parse adoption_manifest.json: {exc}") from exc

    preset_provenance: list[dict[str, Any]] = []
    if stage_context == "preset-refresh" and not raw_ops:
        raise cm.NWUError(cm.EXIT_USAGE, "EMPTY_PRESET_REFRESH_DELTAS", "preset-refresh requires at least one delta operation")
    if stage_context == "maintenance" and not raw_ops:
        raise cm.NWUError(cm.EXIT_USAGE, "EMPTY_MAINTENANCE_DELTAS", "maintenance requires at least one delta operation")

    lock_ctx = contextlib.nullcontext([]) if check_only else cm.novel_commit_lock(novel_dir)
    with lock_ctx as recovered:
        if stage_context == "batch":
            assert batch_dir is not None
            if not batch_dir.is_dir():
                raise cm.NWUError(cm.EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
        elif stage_context == "maintenance":
            ab_doc_maint = cm.load_active_batches(workspace, novel_dir)
            if ab_doc_maint.get("active_batches"):
                raise cm.NWUError(
                    cm.EXIT_GATE_BLOCKED,
                    "MAINTENANCE_REQUIRES_QUIESCENCE",
                    "maintenance commit-deltas requires ACTIVE_BATCHES == [] under .novel.lock",
                )
        prof_for_ed = cm.load_novel_profile(workspace, novel_dir)
        default_edition_id = str(
            (cm.load_batch_state(workspace, batch_dir).get("edition_id") if batch_dir and batch_dir.is_dir() else None)
            or prof_for_ed.get("primary_edition_id")
            or ((prof_for_ed.get("editions") or [{}])[0].get("edition_id") if prof_for_ed.get("editions") else "")
            or "default"
        ).strip()

        live_auth_ver = cm.get_live_authority_version(novel_dir)
        exp_auth_ver = getattr(args, "expected_authority_version", None)
        if exp_auth_ver is not None and int(exp_auth_ver) != int(live_auth_ver):
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "AUTHORITY_VERSION_MISMATCH",
                f"Expected authority_version={exp_auth_ver}, but live authority_version={live_auth_ver}.",
                {"expected_authority_version": int(exp_auth_ver), "live_authority_version": int(live_auth_ver)},
            )
        extra_tx_targets: list[tuple[Path, bytes | None]] = []
        preset_snapshot_before: dict[str, str] | None = None
        preset_snapshot_after_shas: dict[str, str] | None = None
        refreshed_seeded_from: dict[str, Any] | None = None
        refreshed_snap_sha: str | None = None

        # Admission gates for new-adoption (Astra P1-3)
        if stage_context == "new-adoption":
            assert adoption_doc is not None
            prof_check = cm.load_novel_profile(workspace, novel_dir)
            ab_doc = cm.load_active_batches(workspace, novel_dir)
            if ab_doc.get("active_batches"):
                raise cm.NWUError(
                    cm.EXIT_GATE_BLOCKED,
                    "ADOPTION_ACTIVE_BATCHES_NOT_EMPTY",
                    "new-adoption requires ACTIVE_BATCHES == []",
                )
            if (
                not isinstance(adoption_doc, dict)
                or adoption_doc.get("ceo_approved") is not True
                or str(adoption_doc.get("novel_id", "")).casefold() != novel_id.casefold()
                or str(adoption_doc.get("primary_edition_id", "")).casefold() != prof_check["primary_edition_id"].casefold()
                or adoption_doc.get("initial_authority_version") != 1
                or not isinstance(adoption_doc.get("input_manifest_sha256"), str)
                or not cm.HEX64_RE.match(adoption_doc["input_manifest_sha256"])
                or not isinstance(adoption_doc.get("deltas_sha256"), str)
                or not cm.HEX64_RE.match(adoption_doc["deltas_sha256"])
            ):
                raise cm.NWUError(
                    cm.EXIT_GATE_BLOCKED,
                    "INVALID_ADOPTION_RECEIPT",
                    "adoption_manifest.json must bind ceo_approved=true, matching novel_id, primary_edition_id, initial_authority_version=1, 64-hex input_manifest_sha256, and 64-hex deltas_sha256",
                )
            if adoption_doc["deltas_sha256"] != deltas_sha:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "ADOPTION_DELTAS_SHA_MISMATCH",
                    f"Adoption deltas SHA-256 ({deltas_sha}) does not match CEO-approved adoption_manifest.json deltas_sha256 ({adoption_doc['deltas_sha256']})",
                )
            consumed_path = novel_dir / "history" / "adoption_consumed.json"
            if consumed_path.is_file():
                c_doc = cm.read_json_file(consumed_path)
                if (
                    delta_id is not None
                    and c_doc.get("delta_id") == delta_id
                    and c_doc.get("input_manifest_sha256") == adoption_doc["input_manifest_sha256"]
                    and c_doc.get("deltas_sha256") == deltas_sha
                ):
                    prev_dp = novel_dir / "history" / "deltas" / f"{delta_id}.json"
                    if prev_dp.is_file():
                        prev_d = cm.read_json_file(prev_dp)
                        after_map = prev_d.get("file_shas_after") or {}
                        if after_map and all(
                            (novel_dir / fn).is_file() and cm.sha256_file(novel_dir / fn) == fsha
                            for fn, fsha in after_map.items()
                        ):
                            return {
                                "status": "NOOP",
                                "operation": "guarded_patch.commit-deltas",
                                "stage_context": "new-adoption",
                                "novel_id": novel_id,
                                "delta_id": delta_id,
                                "authority_version": live_auth_ver,
                                "message": "Adoption delta already committed (idempotent retry)",
                                "recovered_intents": recovered,
                            }
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "ADOPTION_RECEIPT_ALREADY_CONSUMED",
                    f"Adoption receipt already consumed for novel {novel_id!r}; new-adoption is strictly one-time at init",
                )
            if live_auth_ver != 1:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "ADOPTION_WINDOW_CLOSED_AUTHORITY_VERSION",
                    f"new-adoption requires authority_version == 1 (live={live_auth_ver})",
                )
            deltas_dir = novel_dir / "history" / "deltas"
            if deltas_dir.is_dir() and any(deltas_dir.glob("*.json")):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "ADOPTION_WINDOW_CLOSED_HISTORY_NONEMPTY",
                    "new-adoption requires empty history/deltas/ (refusing adoption on mature novel)",
                )

        # Admission gates for preset-refresh under .novel.lock (S1-Q3)
        if stage_context == "preset-refresh":
            ab_doc = cm.load_active_batches(workspace, novel_dir)
            if ab_doc.get("active_batches"):
                raise cm.NWUError(
                    cm.EXIT_GATE_BLOCKED,
                    "PRESET_REFRESH_ACTIVE_BATCHES_NOT_EMPTY",
                    "preset-refresh requires ACTIVE_BATCHES == [] under .novel.lock",
                )
            prof_live = cm.load_novel_profile(workspace, novel_dir)
            base_manifest_doc, _ = cm.verify_seeded_preset_snapshot_on_disk(novel_dir, prof_live)
            preset_provenance, approved_preset_updates = _validate_preset_refresh_ops(workspace, raw_ops, base_manifest_doc)
            preset_snapshot_before = _read_snapshot_tree_bytes(novel_dir)
            baseline_snap_bytes = {k: v.encode("utf-8") for k, v in preset_snapshot_before.items()}
            refreshed_seeded_from, new_snap_files, refreshed_snap_sha = cm.build_selective_refreshed_snapshot(
                workspace,
                base_manifest_doc,
                approved_preset_updates,
                baseline_snap_bytes,
            )
            snap_root = novel_dir / "staging" / "seeded_preset_snapshot"
            preset_snapshot_after_shas = {}
            for srel, sbytes in sorted(new_snap_files.items()):
                sp = cm.check_output_path(snap_root / srel, novel_dir / "staging", workspace, novel_id=novel_id)
                extra_tx_targets.append((sp, sbytes))
                preset_snapshot_after_shas[srel] = cm.sha256_bytes(sbytes)
            # Unlink any stale snapshot files that no longer exist in new_snap_files
            for old_rel in sorted(set(preset_snapshot_before.keys()) - set(new_snap_files.keys())):
                old_p = cm.check_output_path(snap_root / old_rel, novel_dir / "staging", workspace, novel_id=novel_id)
                extra_tx_targets.append((old_p, None))

        if not raw_ops:
            return {
                "status": "NOOP",
                "operation": "guarded_patch.commit-deltas",
                "stage_context": stage_context,
                "message": "Empty deltas file",
                "recovered_intents": recovered,
            }
        assert delta_id is not None
        delta_path = novel_dir / "history" / "deltas" / f"{delta_id}.json"
        all_changes: list[dict[str, Any]] = []
        all_statuses: list[str] = []
        file_targets: list[tuple[Path, bytes | None]] = []
        file_shas_before: dict[str, str] = {}
        file_shas_after: dict[str, str] = {}
        file_before_bytes_b64_or_text: dict[str, str] = {}

        cd_override_reason = str(getattr(args, "reason", None) or "").strip()
        cd_ceo_override = bool(getattr(args, "ceo_override", False))
        cd_ceo_override_posted = bool(getattr(args, "ceo_override_posted", False))
        if cd_ceo_override and not cd_override_reason:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "CEO_OVERRIDE_REASON_REQUIRED",
                "--ceo-override requires a non-empty --reason explaining explicit owner instruction.",
            )
        cd_override_direct = bool((cd_ceo_override or cd_ceo_override_posted) and cd_override_reason)

        related_compound_candidates: list[dict[str, Any]] = []
        if "MASTER_GLOSSARY.json" in ops_by_file:
            p = novel_dir / "MASTER_GLOSSARY.json"
            before_b = cm.read_bytes_strict(p)
            try:
                mg_doc = cm.strict_json_loads(before_b.decode("utf-8", errors="strict"))
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_MASTER_GLOSSARY", f"Cannot parse MASTER_GLOSSARY.json: {exc}") from exc
            new_mg, chs, sts = _apply_master_glossary_ops(
                workspace,
                mg_doc,
                ops_by_file["MASTER_GLOSSARY.json"],
                default_edition_id=default_edition_id,
                normalize_adopted=(stage_context == "new-adoption"),
                ceo_override_direct=cd_override_direct,
            )
            all_statuses.extend(sts)
            if chs:
                after_b = cm.dump_json_bytes(new_mg)
                file_targets.append((p, after_b))
                file_shas_before["MASTER_GLOSSARY.json"] = cm.sha256_bytes(before_b)
                file_shas_after["MASTER_GLOSSARY.json"] = cm.sha256_bytes(after_b)
                file_before_bytes_b64_or_text["MASTER_GLOSSARY.json"] = before_b.decode("utf-8")
                all_changes.extend(chs)
                related_compound_candidates = _find_related_compound_review_candidates(new_mg, chs)

        if "NEGATIVE_KEEP.jsonl" in ops_by_file:
            p = novel_dir / "NEGATIVE_KEEP.jsonl"
            before_b = cm.read_bytes_strict(p) if p.is_file() else b""
            nk_recs = cm.read_negative_keep(workspace, novel_dir)
            new_recs, chs, sts = _apply_negative_keep_ops(
                workspace,
                novel_id,
                nk_recs,
                ops_by_file["NEGATIVE_KEEP.jsonl"],
                default_edition_id=default_edition_id,
                ceo_override_direct=cd_override_direct,
            )
            all_statuses.extend(sts)
            if chs:
                after_b = cm.dump_jsonl_bytes(new_recs)
                file_targets.append((p, after_b))
                file_shas_before["NEGATIVE_KEEP.jsonl"] = cm.sha256_bytes(before_b)
                file_shas_after["NEGATIVE_KEEP.jsonl"] = cm.sha256_bytes(after_b)
                file_before_bytes_b64_or_text["NEGATIVE_KEEP.jsonl"] = before_b.decode("utf-8")
                all_changes.extend(chs)

        if "ISSUES_AND_LESSONS.csv" in ops_by_file:
            p = novel_dir / "ISSUES_AND_LESSONS.csv"
            before_b = cm.read_bytes_strict(p)
            iss_rows = cm.read_issues_lessons(novel_dir)
            archived_ids = _load_archived_issue_ids(novel_dir)
            new_rows, chs, sts = _apply_issues_ops(
                iss_rows,
                ops_by_file["ISSUES_AND_LESSONS.csv"],
                archived_issue_ids=archived_ids,
            )
            all_statuses.extend(sts)
            if chs:
                after_b = cm.serialize_issues_lessons(new_rows)
                file_targets.append((p, after_b))
                file_shas_before["ISSUES_AND_LESSONS.csv"] = cm.sha256_bytes(before_b)
                file_shas_after["ISSUES_AND_LESSONS.csv"] = cm.sha256_bytes(after_b)
                file_before_bytes_b64_or_text["ISSUES_AND_LESSONS.csv"] = before_b.decode("utf-8")
                all_changes.extend(chs)

        if "CHAPTER_MAP.csv" in ops_by_file:
            p = novel_dir / "CHAPTER_MAP.csv"
            before_b = cm.read_bytes_strict(p)
            cm_rows = cm.read_chapter_map(novel_dir)
            new_rows, chs, sts = _apply_chapter_map_ops(
                cm_rows,
                ops_by_file["CHAPTER_MAP.csv"],
                ceo_override_posted=bool(args.ceo_override_posted or cd_override_direct),
                allow_adopt_external_posted=(stage_context == "new-adoption"),
            )
            all_statuses.extend(sts)
            if chs:
                after_b = cm.serialize_chapter_map(new_rows)
                file_targets.append((p, after_b))
                file_shas_before["CHAPTER_MAP.csv"] = cm.sha256_bytes(before_b)
                file_shas_after["CHAPTER_MAP.csv"] = cm.sha256_bytes(after_b)
                file_before_bytes_b64_or_text["CHAPTER_MAP.csv"] = before_b.decode("utf-8")
                all_changes.extend(chs)

        for md_name in ("CANON_STYLE.md", "DOMAIN_ERRORS_AND_LORE.md"):
            if md_name in ops_by_file:
                p = novel_dir / md_name
                before_b = cm.read_bytes_strict(p)
                live_text = before_b.decode("utf-8", errors="strict")
                new_text, chs, sts = _apply_markdown_ops(md_name, live_text, ops_by_file[md_name])
                all_statuses.extend(sts)
                if chs:
                    after_b = new_text.encode("utf-8")
                    file_targets.append((p, after_b))
                    file_shas_before[md_name] = cm.sha256_bytes(before_b)
                    file_shas_after[md_name] = cm.sha256_bytes(after_b)
                    file_before_bytes_b64_or_text[md_name] = live_text
                    all_changes.extend(chs)

        if "NOVEL_PROFILE.json" in ops_by_file or stage_context == "preset-refresh":
            p = novel_dir / "NOVEL_PROFILE.json"
            before_b = cm.read_bytes_strict(p)
            prof_doc = cm.load_novel_profile(workspace, novel_dir)
            if "NOVEL_PROFILE.json" in ops_by_file:
                new_prof, chs, sts = _apply_novel_profile_ops(
                    workspace,
                    before_b,
                    prof_doc,
                    ops_by_file["NOVEL_PROFILE.json"],
                    allow_create_keys=(stage_context in {"preset-refresh", "new-adoption"}),
                    ceo_override_direct=cd_override_direct,
                    override_reason=cd_override_reason,
                )
                all_statuses.extend(sts)
            else:
                new_prof = copy.deepcopy(prof_doc)
                chs = []
            if stage_context == "preset-refresh" and refreshed_seeded_from is not None and refreshed_snap_sha is not None:
                eff = copy.deepcopy(new_prof.get("effective_config") or {})
                old_snap = new_prof.get("preset_snapshot_sha256")
                eff["seeded_from"] = refreshed_seeded_from
                new_prof["effective_config"] = eff
                new_prof["preset_snapshot_sha256"] = refreshed_snap_sha
                if old_snap != refreshed_snap_sha or prof_doc.get("effective_config") != eff:
                    chs.append(
                        {
                            "target": "NOVEL_PROFILE.json",
                            "mode": "patch_keys",
                            "key_path": "preset_snapshot_sha256",
                            "existed_before": "preset_snapshot_sha256" in prof_doc,
                            "before": old_snap,
                            "after": refreshed_snap_sha,
                        }
                    )
                    chs.append(
                        {
                            "target": "NOVEL_PROFILE.json",
                            "mode": "patch_keys",
                            "key_path": "effective_config.seeded_from",
                            "existed_before": isinstance(prof_doc.get("effective_config"), dict) and "seeded_from" in prof_doc["effective_config"],
                            "before": copy.deepcopy((prof_doc.get("effective_config") or {}).get("seeded_from")),
                            "after": copy.deepcopy(refreshed_seeded_from),
                        }
                    )
                errs_pr = vs.validate_json_schema(new_prof, vs.load_schema(cm.schemas_dir(workspace), "NOVEL_PROFILE.schema.json"))
                errs_pr.extend(vs.validate_novel_profile_invariants(new_prof))
                if errs_pr:
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_NOVEL_PROFILE", f"Refreshed NOVEL_PROFILE invalid: {errs_pr[0]}", {"errors": errs_pr})
            if chs:
                after_b = cm.dump_json_bytes(new_prof)
                file_targets.append((p, after_b))
                file_shas_before["NOVEL_PROFILE.json"] = cm.sha256_bytes(before_b)
                file_shas_after["NOVEL_PROFILE.json"] = cm.sha256_bytes(after_b)
                file_before_bytes_b64_or_text["NOVEL_PROFILE.json"] = before_b.decode("utf-8")
                all_changes.extend(chs)

        if not all_changes:
            return {
                "status": "NOOP",
                "operation": "guarded_patch.commit-deltas",
                "stage_context": stage_context,
                "novel_id": novel_id,
                "batch_id": batch_id,
                "authority_version": live_auth_ver,
                "op_statuses": all_statuses,
                "recovered_intents": recovered,
            }

        if delta_path.exists():
            raise cm.NWUError(cm.EXIT_CONFLICT, "DUPLICATE_DELTA_ID", f"Delta ID {delta_id!r} already exists")

        new_auth_ver = live_auth_ver + 1
        now = cm.utc_now_iso()
        delta_record: dict[str, Any] = {
            "schema_version": 1,
            "kind": "tier2_delta",
            "stage_context": stage_context,
            "delta_id": delta_id,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "authority_version": new_auth_ver,
            "previous_authority_version": live_auth_ver,
            "file_shas_before": file_shas_before,
            "file_shas_after": file_shas_after,
            "file_before_snapshots": file_before_bytes_b64_or_text,
            "changes": all_changes,
            "rolled_back": False,
            "created_at": now,
        }
        if stage_context == "new-adoption" and adoption_doc is not None:
            delta_record["adoption_manifest_sha256"] = adoption_doc["input_manifest_sha256"]
            delta_record["adoption_deltas_sha256"] = deltas_sha
            delta_record["adoption_receipt_sha256"] = adoption_receipt_sha
            extra_tx_targets.append(
                (
                    novel_dir / "history" / "adoption_consumed.json",
                    cm.dump_json_bytes(
                        {
                            "schema_version": 1,
                            "novel_id": novel_id,
                            "primary_edition_id": adoption_doc["primary_edition_id"],
                            "delta_id": delta_id,
                            "input_manifest_sha256": adoption_doc["input_manifest_sha256"],
                            "deltas_sha256": deltas_sha,
                            "adoption_receipt_sha256": adoption_receipt_sha,
                            "consumed_at": now,
                        }
                    ),
                )
            )
        if stage_context == "preset-refresh":
            delta_record["preset_refresh_provenance"] = preset_provenance
            delta_record["preset_snapshot_before"] = preset_snapshot_before or {}
            delta_record["preset_snapshot_after_shas"] = preset_snapshot_after_shas or {}
            delta_record["preset_snapshot_sha256_after"] = refreshed_snap_sha

        if check_only:
            res_chk: dict[str, Any] = {
                "status": "OK",
                "check_only": True,
                "operation": "guarded_patch.commit-deltas",
                "stage_context": stage_context,
                "novel_id": novel_id,
                "batch_id": batch_id,
                "delta_id": delta_id,
                "deltas_sha256": deltas_sha,
                "live_authority_version": live_auth_ver,
                "would_bump_authority_version_to": new_auth_ver,
                "would_modify_files": sorted(file_shas_after.keys()),
                "change_count": len(all_changes),
                "op_statuses": all_statuses,
            }
            if related_compound_candidates:
                res_chk["related_compound_review_candidates"] = related_compound_candidates
            return res_chk

        meta_doc = {
            "schema_version": 1,
            "novel_id": novel_id,
            "authority_version": new_auth_ver,
            "last_delta_id": delta_id,
            "updated_at": now,
        }
        delta_path = novel_dir / "history" / "deltas" / f"{delta_id}.json"
        meta_path = novel_dir / "history" / "authority_meta.json"
        intent_dir = (batch_dir / "history") if batch_dir is not None else (novel_dir / "history")

        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            intent_dir,
            operation=f"guarded_patch.commit-deltas:{stage_context}",
            delta_id=delta_id,
            batch_id=batch_id,
            targets=[
                *file_targets,
                *extra_tx_targets,
                (meta_path, cm.dump_json_bytes(meta_doc)),
                (delta_path, cm.dump_json_bytes(delta_record)),
            ],
        )

        res_dict: dict[str, Any] = {
            "status": "OK",
            "operation": "guarded_patch.commit-deltas",
            "stage_context": stage_context,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "delta_id": delta_id,
            "authority_version": new_auth_ver,
            "modified_files": sorted(file_shas_after.keys()),
            "change_count": len(all_changes),
            "op_statuses": all_statuses,
            "recovered_intents": recovered,
            "transaction": tx,
        }
        if stage_context == "preset-refresh":
            res_dict["preset_snapshot_sha256"] = refreshed_snap_sha
            res_dict["preset_refresh_provenance"] = preset_provenance
        if related_compound_candidates:
            res_dict["related_compound_review_candidates"] = related_compound_candidates
        return res_dict


def _find_related_compound_review_candidates(
    mg_doc: dict[str, Any],
    changes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Advisory-only E04 helper: surface longer active compound terms whose target may be stale after a root term upsert."""
    updated_roots: list[tuple[str, str, str]] = []
    for chg in changes:
        if chg.get("op") not in {"add", "update"}:
            continue
        after_t = chg.get("after")
        if not isinstance(after_t, dict) or after_t.get("decision_status") == "deprecated":
            continue
        r_src = str(after_t.get("source") or "").strip()
        r_tgt = str(after_t.get("target") or "").strip()
        r_cid = str(after_t.get("canonical_id") or "").strip()
        if len(r_src) >= 2 and r_tgt:
            updated_roots.append((r_src, r_tgt, r_cid))
    if not updated_roots:
        return []
    candidates: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for term in mg_doc.get("terms") or []:
        if not isinstance(term, dict) or term.get("decision_status") == "deprecated":
            continue
        c_src = str(term.get("source") or "").strip()
        c_tgt = str(term.get("target") or "").strip()
        c_cid = str(term.get("canonical_id") or "").strip()
        if not (c_src and c_tgt):
            continue
        c_aliases = [c_src] + [
            str(v).strip() for v in (term.get("source_variants") or []) if isinstance(v, str) and v.strip()
        ]
        for r_src, r_tgt, r_cid in updated_roots:
            if c_src == r_src or (c_cid and r_cid and c_cid == r_cid):
                continue
            matched_alias = next((al for al in c_aliases if r_src in al and al != r_src and len(al) > len(r_src)), None)
            if matched_alias is None:
                continue
            if r_tgt.casefold() in c_tgt.casefold():
                continue
            key = (r_src, c_src)
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            candidates.append(
                {
                    "advisory": True,
                    "root_source": r_src,
                    "root_target": r_tgt,
                    "root_canonical_id": r_cid,
                    "compound_source": c_src,
                    "matched_alias": matched_alias,
                    "compound_target": c_tgt,
                    "compound_canonical_id": c_cid,
                    "target_lock": str(term.get("target_lock") or ""),
                    "hint": "Longest-match protects this compound; review whether its target should align with the updated root term.",
                }
            )
    return candidates[:30]


# ---------------------------------------------------------------------------
# Subcommand 3: rollback (Reader & Tier-2 Inverse Delta with Intervening Commits)
# ---------------------------------------------------------------------------

def _rollback_reader_delta(
    workspace: Path,
    novel_dir: Path,
    batch_dir: Path,
    delta_path: Path,
    delta: dict[str, Any],
    ceo_override_posted: bool,
    recovered: list[dict[str, Any]],
    override_reason: str = "",
) -> dict[str, Any]:
    edition_id = delta["edition_id"]
    reader_path = cm.assert_no_junction_escape(batch_dir / "Reader_CURRENT.txt", batch_dir)
    bs_doc = cm.load_batch_state(workspace, batch_dir)
    profile = cm.load_novel_profile(workspace, novel_dir)
    cm_rows = cm.read_chapter_map(novel_dir)

    # Check live POSTED status for EVERY affected chapter
    posted_chs = {
        int(r["canonical_chapter"])
        for r in cm_rows
        if r["edition_id"].casefold() == edition_id.casefold() and r["posted"] == "true"
    } | set(bs_doc.get("chapters_posted", []))

    if not ceo_override_posted:
        for ch in delta.get("affected_chapters", []):
            if ch in posted_chs:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "POSTED_CHAPTER_GUARD",
                    f"Cannot rollback delta {delta['delta_id']}: chapter ({edition_id}, {ch}) is now POSTED",
                )

    live_bytes = cm.read_bytes_strict(reader_path)
    live_sha = cm.sha256_bytes(live_bytes)
    live_text = live_bytes.decode("utf-8", errors="strict")
    slices = cm.parse_chapters_from_bytes(live_bytes, profile, mode="reader")
    lines_eol = _split_lines_keep_eol(live_text)
    working_lines = [list(pair) for pair in lines_eol]

    # Case 1: No intervening commit touched Reader_CURRENT.txt -> exact line revert + 100% byte restore check
    intervening = live_sha != delta["after_sha"]
    if intervening:
        # Unconditionally prove a zero-line-count-change delta chain links delta["after_sha"] -> live_sha
        # before reusing delta's stored line coordinates (blocks manual/untracked line insertions too!).
        deltas_dir = batch_dir / "history" / "deltas"
        by_before: dict[str, list[tuple[str, bool]]] = {}
        if deltas_dir.is_dir():
            for dp in sorted(deltas_dir.glob("*.json")):
                try:
                    dd = cm.strict_json_loads(dp.read_bytes().decode("utf-8"))
                except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
                    continue
                if not isinstance(dd, dict) or dd.get("kind") != "reader_patch":
                    continue
                if dd.get("delta_id") == delta["delta_id"]:
                    continue
                ed_list = dd.get("edits") if isinstance(dd.get("edits"), list) else []
                dd_changes_lines = bool(dd.get("line_count_changed")) or any(
                    isinstance(e, dict)
                    and (
                        bool(e.get("line_count_changed"))
                        or "\n" in str(e.get("after_line") or "")
                        or "\n" in str(e.get("before_line") or "")
                    )
                    for e in ed_list
                )
                b_s = dd.get("before_sha")
                a_s = dd.get("after_sha")
                if isinstance(b_s, str) and isinstance(a_s, str):
                    by_before.setdefault(b_s, []).append((a_s, dd_changes_lines))
                if dd.get("rolled_back") is True:
                    rb_from = dd.get("rollback_from_sha")
                    rb_to = dd.get("rollback_to_sha")
                    if isinstance(rb_from, str) and isinstance(rb_to, str):
                        by_before.setdefault(rb_from, []).append((rb_to, dd_changes_lines))
        seen_shas = {delta["after_sha"]}
        stack = [delta["after_sha"]]
        clean_1to1_chain = False
        while stack:
            cur_s = stack.pop()
            for nxt_s, changes_lines in by_before.get(cur_s, ()):
                if changes_lines:
                    continue
                if nxt_s == live_sha:
                    clean_1to1_chain = True
                    break
                if nxt_s not in seen_shas:
                    seen_shas.add(nxt_s)
                    stack.append(nxt_s)
            if clean_1to1_chain:
                break
        if not clean_1to1_chain:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "ROLLBACK_CONFLICT_OVERWRITTEN",
                f"Cannot rollback delta {delta['delta_id']}: no verified line-preserving delta chain links {delta['after_sha'][:12]} to live Reader {live_sha[:12]}",
            )

    # Process edits in descending post-edit coordinate order so multiline splits collapse cleanly
    # without shifting earlier line indices.
    ordered_rb_edits = sorted(
        delta["edits"],
        key=lambda e: int(e.get("after_line_start") or e["line"]),
        reverse=True,
    )
    for ed in ordered_rb_edits:
        target_line_idx0 = int(ed.get("after_line_start") or ed["line"]) - 1
        after_line = ed["after_line"]
        before_line = ed["before_line"]
        ch = ed["chapter_id"]
        split_parts = after_line.split("\n")
        span_len = int(ed.get("after_line_count") or len(split_parts))
        if span_len != len(split_parts):
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "ROLLBACK_CONFLICT_OVERWRITTEN",
                f"Cannot rollback delta {delta['delta_id']}: corrupt multiline span metadata at line {ed['line']}",
            )

        if (
            0 <= target_line_idx0
            and target_line_idx0 + span_len <= len(working_lines)
            and all(_find_owner_chapter(target_line_idx0 + off + 1, slices) == ch for off in range(span_len))
            and [working_lines[target_line_idx0 + off][0] for off in range(span_len)] == split_parts
        ):
            orig_eol = working_lines[target_line_idx0 + span_len - 1][1]
            working_lines[target_line_idx0 : target_line_idx0 + span_len] = [[before_line, orig_eol]]
        else:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "ROLLBACK_CONFLICT_OVERWRITTEN",
                f"Cannot rollback delta {delta['delta_id']}: original line {ed['line']} in chapter {ch} was modified by an intervening commit",
            )

    # Enforce live NEGATIVE_KEEP & ceo_lock guards on the inverse edits BEFORE mutating!
    rb_edits = [
        {
            "line": ed["line"],
            "chapter_id": ed["chapter_id"],
            "before_line": ed["after_line"],
            "after_line": ed["before_line"],
            "ceo_lock_receipt": None,
        }
        for ed in delta["edits"]
    ]
    _check_reader_guards(
        workspace,
        novel_dir,
        edition_id,
        bs_doc,
        slices,
        rb_edits,
        ceo_override_posted=ceo_override_posted,
    )

    restored_bytes = "".join(c + eol for c, eol in working_lines).encode("utf-8")
    restored_sha = cm.sha256_bytes(restored_bytes)
    exact_byte_restored = restored_sha == delta["before_sha"]
    if not intervening and not exact_byte_restored:
        raise cm.NWUError(
            cm.EXIT_IO,
            "ROLLBACK_BYTE_RESTORE_MISMATCH",
            f"Expected exact 100% byte restoration {delta['before_sha']}, got {restored_sha}",
        )

    # Verify restored bytes preserve all non-overridden POSTED chapters
    restored_slices = cm.parse_chapters_from_bytes(restored_bytes, profile, mode="reader")
    restored_by_ch: dict[int, cm.ChapterSlice] = {}
    for rsl in restored_slices:
        if rsl.chapter_num in restored_by_ch:
            raise cm.NWUError(cm.EXIT_CONFLICT, "DUPLICATE_CHAPTER_IN_READER", f"Rollback creates duplicate chapter {rsl.chapter_num}")
        restored_by_ch[rsl.chapter_num] = rsl
    affected_set = set(delta.get("affected_chapters", []))
    rb_scope = (
        {s.chapter_num for s in slices}
        | set(range(bs_doc["reserved_range"]["start"], bs_doc["reserved_range"]["end"] + 1))
        | set(bs_doc.get("active_chapters", []))
        | set(bs_doc.get("chapters_posted", []))
    )
    posted_rb_chs: list[int] = []
    for row in cm_rows:
        if row["edition_id"].casefold() == edition_id.casefold() and row["posted"] == "true":
            pch = int(row["canonical_chapter"])
            if pch not in rb_scope:
                continue
            if pch not in restored_by_ch or restored_by_ch[pch].sha256 != row["chapter_byte_sha256"]:
                if ceo_override_posted and pch in affected_set:
                    if not override_reason.strip():
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "POSTED_OVERRIDE_REASON_REQUIRED",
                            f"Rolling back POSTED chapter ({edition_id}, {pch}) with --ceo-override-posted requires non-empty --reason",
                        )
                    posted_rb_chs.append(pch)
                    continue
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "POSTED_BOUNDARY_DRIFT",
                    f"Rollback would alter POSTED chapter ({edition_id}, {pch}) byte span",
                )

    now = cm.utc_now_iso()
    new_bs = copy.deepcopy(bs_doc)
    new_bs["reader_current_sha"] = restored_sha
    if new_bs.get("spot_checked") is True:
        new_bs["spot_checked"] = False
    if isinstance(new_bs.get("lifecycle_flags"), dict):
        new_bs["lifecycle_flags"]["semantic_verified"] = False
        new_bs["lifecycle_flags"]["release_ready"] = False
    for ch_aff in affected_set:
        ch_k = str(ch_aff)
        if ch_k in new_bs.get("chapters", {}) and new_bs["chapters"][ch_k].get("state") in {"verified", "spot_checked"}:
            new_bs["chapters"][ch_k]["state"] = "patched"
    new_bs["updated_at"] = now

    new_delta = copy.deepcopy(delta)
    new_delta["rolled_back"] = True
    new_delta["rolled_back_at"] = now
    new_delta["rollback_from_sha"] = live_sha
    new_delta["rollback_to_sha"] = restored_sha

    rb_targets: list[tuple[Path, bytes | None]] = [
        (reader_path, restored_bytes),
        (batch_dir / "history" / "Reader_LAST_COMMITTED.txt", restored_bytes),
        (batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)),
        (delta_path, cm.dump_json_bytes(new_delta)),
    ]
    posted_backup_rel: str | None = None
    if posted_rb_chs:
        live_reader_bytes = cm.read_bytes_strict(reader_path)
        live_reader_sha = cm.sha256_bytes(live_reader_bytes)
        ts_compact = now.replace("-", "").replace(":", "").replace("T", "_").split(".")[0].rstrip("Z")
        bak_dir = novel_dir / "history" / "posted_readers"
        bak_dir.mkdir(parents=True, exist_ok=True)
        bak_p = cm.assert_no_junction_escape(
            bak_dir / f"{delta['batch_id']}_PRE_ROLLBACK_{ts_compact}_{live_reader_sha[:8]}.txt",
            novel_dir,
        )
        posted_backup_rel = bak_p.relative_to(cm.resolve_real(novel_dir)).as_posix()
        rb_targets.append((bak_p, live_reader_bytes))
        new_cm_rows = copy.deepcopy(cm_rows)
        for row in new_cm_rows:
            if row["edition_id"].casefold() == edition_id.casefold() and row["posted"] == "true":
                pch = int(row["canonical_chapter"])
                if pch in posted_rb_chs and pch in restored_by_ch:
                    row["chapter_byte_sha256"] = restored_by_ch[pch].sha256
                    row["posted_reader_relpath"] = f"batches/{delta['batch_id']}/Reader_CURRENT.txt"
        rb_targets.append((novel_dir / "CHAPTER_MAP.csv", cm.serialize_chapter_map(new_cm_rows)))
        new_delta["rollback_posted_backup_relpath"] = posted_backup_rel
        new_delta["rollback_ceo_override_reason"] = override_reason.strip()
        new_delta["rollback_updated_posted_chapters"] = sorted(posted_rb_chs)
        rb_targets[3] = (delta_path, cm.dump_json_bytes(new_delta))

    tx = cm.execute_write_ahead_transaction(
        novel_dir,
        batch_dir / "history",
        operation="guarded_patch.rollback",
        delta_id=delta["delta_id"],
        batch_id=delta["batch_id"],
        targets=rb_targets,
    )
    res_rb: dict[str, Any] = {
        "status": "OK",
        "operation": "guarded_patch.rollback",
        "kind": "reader_patch",
        "delta_id": delta["delta_id"],
        "intervening_commits_preserved": intervening,
        "exact_byte_restored": exact_byte_restored,
        "restored_sha": restored_sha,
        "recovered_intents": recovered,
        "transaction": tx,
    }
    if posted_backup_rel:
        res_rb["posted_backup_relpath"] = posted_backup_rel
        res_rb["updated_posted_chapters"] = sorted(posted_rb_chs)
    return res_rb


def _rollback_tier2_delta(
    workspace: Path,
    novel_dir: Path,
    batch_id: str | None,
    delta_path: Path,
    delta: dict[str, Any],
    ceo_override_posted: bool,
    recovered: list[dict[str, Any]],
) -> dict[str, Any]:
    # Check live POSTED status for any CHAPTER_MAP.csv row touched by this delta
    cm_rows_live = cm.read_chapter_map(novel_dir)
    live_posted_keys = {
        (r["edition_id"].casefold(), int(r["canonical_chapter"]))
        for r in cm_rows_live
        if r["posted"] == "true"
    }
    if not ceo_override_posted:
        for chg in delta.get("changes", []):
            if chg.get("target") == "CHAPTER_MAP.csv":
                k = (str(chg["edition_id"]).casefold(), int(chg["canonical_chapter"]))
                if k in live_posted_keys:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "POSTED_CHAPTER_GUARD",
                        f"Cannot rollback delta {delta['delta_id']}: CHAPTER_MAP row ({chg['edition_id']}, {chg['canonical_chapter']}) is POSTED",
                    )

    changes_by_file: dict[str, list[dict[str, Any]]] = {}
    for chg in delta.get("changes", []):
        changes_by_file.setdefault(chg["target"], []).append(chg)

    targets: list[tuple[Path, bytes | None]] = []
    exact_restored_files: list[str] = []
    intervening_preserved_files: list[str] = []
    before_snaps = delta.get("file_before_snapshots") or {}
    shas_before = delta.get("file_shas_before") or {}
    shas_after = delta.get("file_shas_after") or {}

    for fname, chgs in changes_by_file.items():
        fpath = novel_dir / fname
        live_bytes = cm.read_bytes_strict(fpath)
        live_sha = cm.sha256_bytes(live_bytes)

        # Case 1: No intervening commit touched this file -> exact 100% byte restoration
        if live_sha == shas_after.get(fname) and fname not in before_snaps and delta.get("snapshots_compacted") is True:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "DELTA_SNAPSHOT_COMPACTED",
                f"Cannot exact-restore {fname} for compacted delta {delta['delta_id']}: before-snapshot was compacted; apply a new forward delta instead",
                {"delta_id": delta["delta_id"], "file": fname},
            )

        if live_sha == shas_after.get(fname) and fname in before_snaps:
            restored_bytes = before_snaps[fname].encode("utf-8")
            if cm.sha256_bytes(restored_bytes) != shas_before.get(fname):
                raise cm.NWUError(cm.EXIT_IO, "ROLLBACK_SNAPSHOT_CORRUPT", f"Before snapshot SHA mismatch for {fname}")
            targets.append((fpath, restored_bytes))
            exact_restored_files.append(fname)
            continue

        # Case 2 vs Case 3: Intervening commit(s) modified this file; perform surgical inverse-delta check!
        intervening_preserved_files.append(fname)

        if fname == "MASTER_GLOSSARY.json":
            mg = cm.strict_json_loads(live_bytes.decode("utf-8"))
            terms = mg["terms"]
            for chg in reversed(chgs):
                mkey = chg["merge_key"]
                idx = next((i for i, t in enumerate(terms) if f"{str(t.get('source', '')).strip()}||{t.get('scope', 'global')}" == mkey), None)
                if chg["op"] == "add":
                    if idx is None or terms[idx] != chg["after"]:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"MASTER_GLOSSARY key {mkey} modified after delta")
                    terms.pop(idx)
                elif chg["op"] == "update":
                    if idx is None or terms[idx] != chg["after"]:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"MASTER_GLOSSARY key {mkey} modified after delta")
                    restored_term = copy.deepcopy(chg["before"])
                    restored_vars = {str(restored_term.get("source", "")).strip()} | {
                        str(v).strip() for v in (restored_term.get("source_variants") or [])
                    }
                    restored_vars.discard("")
                    for j, other in enumerate(terms):
                        if j == idx:
                            continue
                        other_vars = {str(other.get("source", "")).strip()} | {
                            str(v).strip() for v in (other.get("source_variants") or [])
                        }
                        other_vars.discard("")
                        overlap = restored_vars & other_vars
                        if overlap and (
                            other.get("scope") == restored_term.get("scope")
                            or "global" in {other.get("scope"), restored_term.get("scope")}
                        ):
                            raise cm.NWUError(
                                cm.EXIT_CONFLICT,
                                "ALIAS_COLLISION",
                                f"Cannot rollback update for {mkey}: alias {sorted(overlap)} collides with active term {other.get('source')!r}",
                            )
                    terms[idx] = restored_term
                elif chg["op"] == "delete":
                    if idx is not None:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"MASTER_GLOSSARY key {mkey} re-added after delete")
                    restored_term = copy.deepcopy(chg["before"])
                    restored_vars = {str(restored_term.get("source", "")).strip()} | {
                        str(v).strip() for v in (restored_term.get("source_variants") or [])
                    }
                    restored_vars.discard("")
                    for other in terms:
                        other_vars = {str(other.get("source", "")).strip()} | {
                            str(v).strip() for v in (other.get("source_variants") or [])
                        }
                        other_vars.discard("")
                        overlap = restored_vars & other_vars
                        if overlap and (
                            other.get("scope") == restored_term.get("scope")
                            or "global" in {other.get("scope"), restored_term.get("scope")}
                        ):
                            raise cm.NWUError(
                                cm.EXIT_CONFLICT,
                                "ALIAS_COLLISION",
                                f"Rollback of deleted term {mkey} collides on aliases {sorted(overlap)} with intervening term {other.get('source')!r}",
                            )
                    terms.append(restored_term)
            mg["updated_at"] = cm.utc_now_iso()
            errs = vs.validate_json_schema(mg, vs.load_schema(cm.schemas_dir(workspace), "MASTER_GLOSSARY.schema.json"))
            if errs:
                raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_SCHEMA_ERROR", errs[0])
            targets.append((fpath, cm.dump_json_bytes(mg)))

        elif fname == "NEGATIVE_KEEP.jsonl":
            recs = cm.read_negative_keep(workspace, novel_dir)
            for chg in reversed(chgs):
                k = tuple(chg["key"])
                if len(k) == 5:
                    idx = next((i for i, r in enumerate(recs) if _nk_locus_key(r) == k), None)
                else:
                    matches_legacy = [i for i, r in enumerate(recs) if (int(r["chapter_id"]), str(r["source_exact"])) == k]
                    if len(matches_legacy) > 1:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_AMBIGUOUS", f"Legacy NEGATIVE_KEEP rollback key {k} matched {len(matches_legacy)} loci")
                    idx = matches_legacy[0] if matches_legacy else None
                if chg["op"] == "add":
                    if idx is None or recs[idx] != chg["after"]:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"NEGATIVE_KEEP key {k} overwritten")
                    recs.pop(idx)
                elif chg["op"] == "update":
                    if idx is None or recs[idx] != chg["after"]:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"NEGATIVE_KEEP key {k} overwritten")
                    recs[idx] = copy.deepcopy(chg["before"])
                elif chg["op"] == "delete":
                    if idx is not None:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"NEGATIVE_KEEP key {k} re-added")
                    recs.append(copy.deepcopy(chg["before"]))
            targets.append((fpath, cm.dump_jsonl_bytes(recs)))

        elif fname == "ISSUES_AND_LESSONS.csv":
            rows = cm.read_issues_lessons(novel_dir)
            archived_ids = _load_archived_issue_ids(novel_dir)
            for chg in reversed(chgs):
                iid = chg["issue_id"]
                idx = next((i for i, r in enumerate(rows) if r["issue_id"].casefold() == iid.casefold()), None)
                if chg["op"] == "add":
                    if idx is None or rows[idx] != chg["after"]:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"ISSUES_AND_LESSONS key {iid} overwritten")
                    rows.pop(idx)
                elif chg["op"] == "update":
                    if idx is None or rows[idx] != chg["after"]:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"ISSUES_AND_LESSONS key {iid} overwritten")
                    rows[idx] = copy.deepcopy(chg["before"])
                elif chg["op"] == "delete":
                    if idx is not None:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"ISSUES_AND_LESSONS key {iid} re-added")
                    if iid.casefold() in archived_ids:
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "DUPLICATE_ARCHIVED_ISSUE_ID",
                            f"Cannot rollback delete of issue_id {iid!r}: already exists in history/ISSUES_AND_LESSONS_ARCHIVE.csv",
                        )
                    rows.append(copy.deepcopy(chg["before"]))
            targets.append((fpath, cm.serialize_issues_lessons(rows)))

        elif fname == "CHAPTER_MAP.csv":
            rows = copy.deepcopy(cm_rows_live)
            for chg in reversed(chgs):
                ck = (str(chg["edition_id"]).casefold(), str(chg["canonical_chapter"]))
                idx = next((i for i, r in enumerate(rows) if (r["edition_id"].casefold(), str(r["canonical_chapter"])) == ck), None)
                if chg["op"] == "add":
                    if idx is None or rows[idx] != chg["after"]:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"CHAPTER_MAP key {ck} overwritten")
                    rows.pop(idx)
                elif chg["op"] == "update":
                    if idx is None or rows[idx] != chg["after"]:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"CHAPTER_MAP key {ck} overwritten")
                    rows[idx] = copy.deepcopy(chg["before"])
                elif chg["op"] == "delete":
                    if idx is not None:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"CHAPTER_MAP key {ck} re-added")
                    rows.append(copy.deepcopy(chg["before"]))
            targets.append((fpath, cm.serialize_chapter_map(rows)))

        elif fname in {"CANON_STYLE.md", "DOMAIN_ERRORS_AND_LORE.md"}:
            lines = live_bytes.decode("utf-8", errors="strict").splitlines(keepends=True)
            for chg in reversed(chgs):
                if chg.get("mode") != "append_rule":
                    if delta.get("snapshots_compacted") is True:
                        raise cm.NWUError(
                            cm.EXIT_GATE_BLOCKED,
                            "DELTA_SNAPSHOT_COMPACTED",
                            f"Cannot rollback full-file delta {delta['delta_id']} on {fname}: before-snapshot was compacted; apply a new forward delta instead",
                            {"delta_id": delta["delta_id"], "file": fname},
                        )
                    raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"{fname} replace_full was overwritten by intervening commit")
                target_line = chg["after_line"]
                matches = [i for i, ln in enumerate(lines) if ln.strip() == target_line]
                if len(matches) != 1:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"{fname} rule {chg['rule_id']} modified/missing")
                rem_idx = matches[0]
                lines.pop(rem_idx)
                if chg.get("added_prev_eol") is True and rem_idx > 0 and rem_idx == len(lines):
                    if lines[rem_idx - 1].endswith("\r\n"):
                        lines[rem_idx - 1] = lines[rem_idx - 1][:-2]
                    elif lines[rem_idx - 1].endswith("\n"):
                        lines[rem_idx - 1] = lines[rem_idx - 1][:-1]
            targets.append((fpath, "".join(lines).encode("utf-8")))

        elif fname == "NOVEL_PROFILE.json":
            prof = cm.load_novel_profile(workspace, novel_dir)
            for chg in reversed(chgs):
                if chg.get("mode") != "patch_keys":
                    if delta.get("snapshots_compacted") is True:
                        raise cm.NWUError(
                            cm.EXIT_GATE_BLOCKED,
                            "DELTA_SNAPSHOT_COMPACTED",
                            f"Cannot rollback full-file delta {delta['delta_id']} on {fname}: before-snapshot was compacted; apply a new forward delta instead",
                            {"delta_id": delta["delta_id"], "file": fname},
                        )
                    raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", "NOVEL_PROFILE replace_full was overwritten by intervening commit")
                kp = chg["key_path"]
                if _get_by_keypath(prof, kp) != chg["after"]:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_CONFLICT_OVERWRITTEN", f"NOVEL_PROFILE key {kp} overwritten by intervening commit")
                if chg.get("existed_before") is False:
                    _delete_by_keypath(prof, kp)
                else:
                    _set_by_keypath(prof, kp, chg["before"])
            errs = vs.validate_json_schema(prof, vs.load_schema(cm.schemas_dir(workspace), "NOVEL_PROFILE.schema.json"))
            errs.extend(vs.validate_novel_profile_invariants(prof))
            if errs:
                raise cm.NWUError(cm.EXIT_CONFLICT, "ROLLBACK_SCHEMA_ERROR", errs[0])
            targets.append((fpath, cm.dump_json_bytes(prof)))

    # If rolling back a preset-refresh delta, atomically restore staging/seeded_preset_snapshot/ as well!
    if delta.get("stage_context") == "preset-refresh" and isinstance(delta.get("preset_snapshot_before"), dict):
        snap_before: dict[str, str] = delta["preset_snapshot_before"]
        snap_after_shas: dict[str, str] = delta.get("preset_snapshot_after_shas") or {}
        snap_root = novel_dir / "staging" / "seeded_preset_snapshot"
        for srel, stxt in sorted(snap_before.items()):
            sp = cm.check_output_path(snap_root / srel, novel_dir / "staging", workspace, novel_id=delta["novel_id"])
            targets.append((sp, stxt.encode("utf-8")))
        for added_rel in sorted(set(snap_after_shas.keys()) - set(snap_before.keys())):
            ap = cm.check_output_path(snap_root / added_rel, novel_dir / "staging", workspace, novel_id=delta["novel_id"])
            if ap.is_file() and cm.sha256_file(ap) == snap_after_shas.get(added_rel):
                targets.append((ap, None))

    # Bump authority_version and record rollback delta so diff-master catches authority reversion
    live_auth_ver = cm.get_live_authority_version(novel_dir)
    new_auth_ver = live_auth_ver + 1
    now = cm.utc_now_iso()

    new_delta = copy.deepcopy(delta)
    new_delta["rolled_back"] = True
    new_delta["rolled_back_at"] = now

    rb_delta_id = f"RB_{delta['delta_id']}"
    deltas_hist_dir = novel_dir / "history" / "deltas"
    if not vs.is_safe_id(rb_delta_id) or (deltas_hist_dir / f"{rb_delta_id}.json").exists():
        rb_delta_id = f"RB_{uuid.uuid4().hex[:12]}"
        while (deltas_hist_dir / f"{rb_delta_id}.json").exists():
            rb_delta_id = f"RB_{uuid.uuid4().hex[:12]}"
    # Invert changes for diff-master visibility
    inverted_changes = []
    for chg in delta.get("changes", []):
        inv = copy.deepcopy(chg)
        if "before" in inv and "after" in inv:
            inv["before"], inv["after"] = inv["after"], inv["before"]
        inverted_changes.append(inv)

    rb_record = {
        "schema_version": 1,
        "kind": "tier2_rollback",
        "delta_id": rb_delta_id,
        "reverted_delta_id": delta["delta_id"],
        "novel_id": delta["novel_id"],
        "batch_id": batch_id,
        "authority_version": new_auth_ver,
        "previous_authority_version": live_auth_ver,
        "changes": inverted_changes,
        "created_at": now,
    }
    meta_doc = {
        "schema_version": 1,
        "novel_id": delta["novel_id"],
        "authority_version": new_auth_ver,
        "last_delta_id": rb_delta_id,
        "updated_at": now,
    }

    intent_dir = (novel_dir / "batches" / batch_id / "history") if batch_id else (novel_dir / "history")
    tx = cm.execute_write_ahead_transaction(
        novel_dir,
        intent_dir,
        operation="guarded_patch.rollback",
        delta_id=delta["delta_id"],
        batch_id=batch_id,
        targets=[
            *targets,
            (delta_path, cm.dump_json_bytes(new_delta)),
            (novel_dir / "history" / "authority_meta.json", cm.dump_json_bytes(meta_doc)),
            (novel_dir / "history" / "deltas" / f"{rb_delta_id}.json", cm.dump_json_bytes(rb_record)),
        ],
    )
    return {
        "status": "OK",
        "operation": "guarded_patch.rollback",
        "kind": "tier2_delta",
        "delta_id": delta["delta_id"],
        "authority_version": new_auth_ver,
        "exact_byte_restored_files": exact_restored_files,
        "intervening_commits_preserved_files": intervening_preserved_files,
        "recovered_intents": recovered,
        "transaction": tx,
    }


def cmd_rollback(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    delta_id = cm.validate_identifier(args.delta_id, "--delta-id")
    batch_id = cm.validate_identifier(args.batch, "--batch") if args.batch else None
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False) if batch_id else None

    with cm.novel_commit_lock(novel_dir) as recovered:
        if batch_dir is not None and not batch_dir.is_dir():
            raise cm.NWUError(cm.EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
        delta_path: Path | None = None
        if batch_dir is not None:
            cand = batch_dir / "history" / "deltas" / f"{delta_id}.json"
            if cand.is_file():
                delta_path = cand
        if delta_path is None:
            cand2 = novel_dir / "history" / "deltas" / f"{delta_id}.json"
            if cand2.is_file():
                delta_path = cand2
        if delta_path is None:
            raise cm.NWUError(cm.EXIT_IO, "DELTA_NOT_FOUND", f"Delta {delta_id!r} not found")

        delta = cm.read_json_file(delta_path)
        if delta.get("rolled_back") is True:
            return {
                "status": "NOOP",
                "operation": "guarded_patch.rollback",
                "delta_id": delta_id,
                "message": "Delta already rolled back",
                "recovered_intents": recovered,
            }

        if delta.get("kind") == "tier2_rollover":
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "ROLLOVER_NOT_ROLLBACKABLE",
                f"Cannot rollback rollover delta {delta_id!r}; archived rows are preserved in history/ISSUES_AND_LESSONS_ARCHIVE.csv",
            )
        rb_ceo_override = bool(getattr(args, "ceo_override", False))
        rb_reason = str(getattr(args, "reason", None) or "").strip()
        if rb_ceo_override and not rb_reason:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "CEO_OVERRIDE_REASON_REQUIRED",
                "--ceo-override requires a non-empty --reason explaining explicit owner instruction.",
            )
        rb_override_posted = bool(getattr(args, "ceo_override_posted", False) or (rb_ceo_override and rb_reason))
        if delta.get("kind") == "reader_patch":
            if batch_dir is None:
                batch_dir = cm.get_batch_dir(workspace, novel_id, delta["batch_id"])
            return _rollback_reader_delta(
                workspace,
                novel_dir,
                batch_dir,
                delta_path,
                delta,
                ceo_override_posted=rb_override_posted,
                recovered=recovered,
                override_reason=rb_reason,
            )
        return _rollback_tier2_delta(
            workspace,
            novel_dir,
            batch_id,
            delta_path,
            delta,
            ceo_override_posted=rb_override_posted,
            recovered=recovered,
        )


# ---------------------------------------------------------------------------
# Subcommand 4: compact-history (Safe Long-Term Storage Compaction)
# ---------------------------------------------------------------------------

_EPHEMERAL_STAGING_FILES = frozenset({
    "radar.jsonl",
    "family_hits.jsonl",
    "w5_family_hits.jsonl",
    "w5_family_pattern.json",
    "pattern.json",
    "patch.json",
    "w5_patch.json",
    "chapter_map_delta.jsonl",
    "novel_deltas.jsonl",
})

_ISSUES_ROLLOVER_LIMIT = 100
_FEEDBACK_ROLLOVER_LIMIT = 100
_FEEDBACK_ROLLOVER_TERMINAL = frozenset({"DONE", "NO_PROMOTION"})


def _plan_feedback_queue_rollover(
    queue_path: Path,
    scope_root: Path,
    archive_path: Path,
    archive_root: Path,
    scope_label: str,
) -> tuple[bytes, bytes, list[str]] | None:
    """Plan PENDING/DEFERRED-safe rollover when a feedback queue exceeds _FEEDBACK_ROLLOVER_LIMIT items.

    Fail-closed:
    - Raises PATH_CONTAINMENT_VIOLATION on symlink/junction queue or archive paths.
    - Raises INVALID_FEEDBACK_QUEUE / INVALID_FEEDBACK_ARCHIVE on non-file paths or malformed existing archive.
    - Returns None (zero mutation) on missing/unreadable/BOM/U+FFFD/corrupt/missing-ID live queue JSONL.
    - Never splits shared multi-stage ack chains; never archives PENDING, DEFERRED, empty, or unknown statuses.
    - Preserves exact original raw line text, blank lines, whitespace, and EOLs (CRLF/LF).
    """
    if queue_path.is_symlink():
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "PATH_CONTAINMENT_VIOLATION",
            f"Feedback queue path cannot be a symlink: {queue_path}",
        )
    if not queue_path.exists():
        return None
    cm.assert_no_junction_escape(queue_path, scope_root)
    if not queue_path.is_file():
        raise cm.NWUError(
            cm.EXIT_IO,
            "INVALID_FEEDBACK_QUEUE",
            f"Feedback queue path is not a regular file: {queue_path}",
        )
    if archive_path.is_symlink():
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "PATH_CONTAINMENT_VIOLATION",
            f"Feedback archive path cannot be a symlink: {archive_path}",
        )
    if archive_path.exists():
        cm.assert_no_junction_escape(archive_path, archive_root)
        if not archive_path.is_file():
            raise cm.NWUError(
                cm.EXIT_IO,
                "INVALID_FEEDBACK_ARCHIVE",
                f"Feedback archive path is not a regular file: {archive_path}",
            )
    try:
        raw_text = queue_path.read_bytes().decode("utf-8", errors="strict")
    except (OSError, UnicodeDecodeError):
        return None
    if raw_text.startswith("\ufeff") or "\ufffd" in raw_text:
        return None

    parsed_lines: list[tuple[str, list[tuple[str, str]]]] = []
    statuses_by_key: dict[tuple[str, str], str] = {}
    ordered_keys: list[tuple[str, str]] = []
    key_index: dict[tuple[str, str], int] = {}

    for raw_line in raw_text.splitlines(keepends=True):
        s = raw_line.strip()
        if not s:
            parsed_lines.append((raw_line, []))
            continue
        try:
            obj = cm.strict_json_loads(s)
        except (json.JSONDecodeError, ValueError):
            return None
        if not isinstance(obj, dict):
            return None
        raw_stage = obj.get("target_stage")
        if raw_stage is not None and not isinstance(raw_stage, str):
            return None
        stage = (raw_stage or "").strip().upper()
        raw_status = obj.get("status")
        if raw_status is not None and not isinstance(raw_status, str):
            return None
        status = (raw_status or "").strip().upper()
        item_key = ""
        for kf in ("feedback_id", "id", "item_id"):
            kv = obj.get(kf)
            if isinstance(kv, str) and kv.strip():
                item_key = kv.strip()
                break
        if not item_key:
            # Fail closed when any entry lacks a valid non-empty string ID (prevents L{idx} collision)
            return None

        bound_keys: list[tuple[str, str]] = []
        if stage:
            k = (stage, item_key)
            statuses_by_key[k] = status
            bound_keys.append(k)
            if k not in key_index:
                key_index[k] = len(ordered_keys)
                ordered_keys.append(k)
        else:
            matched = [ek for ek in ordered_keys if ek[1] == item_key]
            if matched:
                for mk in matched:
                    statuses_by_key[mk] = status
                    bound_keys.append(mk)
            else:
                k = ("", item_key)
                statuses_by_key[k] = status
                bound_keys.append(k)
                if k not in key_index:
                    key_index[k] = len(ordered_keys)
                    ordered_keys.append(k)
        parsed_lines.append((raw_line, bound_keys))

    if len(ordered_keys) <= _FEEDBACK_ROLLOVER_LIMIT:
        return None

    # Group keys linked by any shared multi-stage line into atomic connected components (Union-Find)
    parent: dict[tuple[str, str], tuple[str, str]] = {k: k for k in ordered_keys}

    def _find(x: tuple[str, str]) -> tuple[str, str]:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(a: tuple[str, str], b: tuple[str, str]) -> None:
        ra, rb = _find(a), _find(b)
        if ra != rb:
            if key_index[ra] < key_index[rb]:
                parent[rb] = ra
            else:
                parent[ra] = rb

    for _raw_line, bkeys in parsed_lines:
        if len(bkeys) > 1:
            first_k = bkeys[0]
            for other_k in bkeys[1:]:
                _union(first_k, other_k)

    comps_by_root: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for k in ordered_keys:
        comps_by_root.setdefault(_find(k), []).append(k)
    ordered_comps = sorted(comps_by_root.values(), key=lambda c: key_index[c[0]])

    excess = len(ordered_keys) - _FEEDBACK_ROLLOVER_LIMIT
    archived_key_list: list[tuple[str, str]] = []
    for comp in ordered_comps:
        if len(archived_key_list) >= excess:
            break
        if len(archived_key_list) + len(comp) > excess:
            continue
        if all(statuses_by_key[ck] in _FEEDBACK_ROLLOVER_TERMINAL for ck in comp):
            archived_key_list.extend(comp)
    if not archived_key_list:
        return None

    archived_keys = set(archived_key_list)
    kept_lines: list[str] = []
    arc_lines: list[str] = []
    for raw_line, bkeys in parsed_lines:
        if bkeys and all(bk in archived_keys for bk in bkeys):
            arc_lines.append(raw_line)
        else:
            kept_lines.append(raw_line)
    if not arc_lines:
        return None

    existing_arc_text = ""
    if archive_path.is_file():
        try:
            existing_arc_text = archive_path.read_bytes().decode("utf-8", errors="strict")
        except (OSError, UnicodeDecodeError) as exc:
            raise cm.NWUError(
                cm.EXIT_IO,
                "INVALID_FEEDBACK_ARCHIVE",
                f"Cannot read existing feedback archive {archive_path}: {exc}",
            ) from exc
        if existing_arc_text.startswith("\ufeff") or "\ufffd" in existing_arc_text:
            raise cm.NWUError(
                cm.EXIT_IO,
                "INVALID_FEEDBACK_ARCHIVE",
                f"Existing feedback archive contains BOM or replacement char: {archive_path}",
            )
        for a_idx, a_ln in enumerate(existing_arc_text.splitlines(), 1):
            a_s = a_ln.strip()
            if not a_s:
                continue
            try:
                a_obj = cm.strict_json_loads(a_s)
            except (json.JSONDecodeError, ValueError) as exc:
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "INVALID_FEEDBACK_ARCHIVE",
                    f"Malformed JSON at line {a_idx} of feedback archive {archive_path}: {exc}",
                ) from exc
            if not isinstance(a_obj, dict):
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "INVALID_FEEDBACK_ARCHIVE",
                    f"Non-object JSON at line {a_idx} of feedback archive {archive_path}",
                )
            a_st = a_obj.get("target_stage")
            a_stat = a_obj.get("status")
            if (a_st is not None and not isinstance(a_st, str)) or (a_stat is not None and not isinstance(a_stat, str)):
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "INVALID_FEEDBACK_ARCHIVE",
                    f"Invalid target_stage/status type at line {a_idx} of feedback archive {archive_path}",
                )

    arc_parts: list[str] = []
    if existing_arc_text:
        arc_parts.append(existing_arc_text)
        if not existing_arc_text.endswith(("\n", "\r")):
            arc_parts.append("\n")
    for al in arc_lines:
        arc_parts.append(al)
        if not al.endswith(("\n", "\r")):
            arc_parts.append("\n")
    merged_arc_bytes = "".join(arc_parts).encode("utf-8")
    kept_bytes = "".join(kept_lines).encode("utf-8")
    labels = [f"{scope_label}:{st or 'ANY'}:{ik}" for st, ik in archived_key_list]
    return kept_bytes, merged_arc_bytes, labels


def _has_pending_feedback(queue_path: Path) -> bool:
    if not queue_path.is_file():
        return False
    try:
        lines = queue_path.read_text(encoding="utf-8", errors="strict").splitlines()
    except (OSError, UnicodeDecodeError):
        return True
    statuses_by_key: dict[tuple[str, str], str] = {}
    for idx, ln in enumerate(lines, 1):
        s = ln.strip()
        if not s:
            continue
        try:
            obj = cm.strict_json_loads(s)
        except (json.JSONDecodeError, ValueError):
            return True
        if not isinstance(obj, dict):
            return True
        raw_stage = obj.get("target_stage")
        if raw_stage is not None and not isinstance(raw_stage, str):
            return True
        stage = (raw_stage or "").strip().upper()
        raw_status = obj.get("status")
        if raw_status is not None and not isinstance(raw_status, str):
            return True
        status = (raw_status or "").strip().upper()
        item_key = ""
        for kf in ("feedback_id", "id", "item_id"):
            kv = obj.get(kf)
            if isinstance(kv, str) and kv.strip():
                item_key = kv.strip()
                break
        if not item_key:
            item_key = f"L{idx}"
        if stage:
            statuses_by_key[(stage, item_key)] = status
        else:
            matched_keys = [k for k in statuses_by_key if k[1] == item_key]
            if len(matched_keys) == 1:
                statuses_by_key[matched_keys[0]] = status
            elif not matched_keys:
                statuses_by_key[("", item_key)] = status
            # Ambiguous stageless status update across multiple stages: keep existing stage states intact (fail-closed).
    return any(st not in {"DONE", "DEFERRED", "NO_PROMOTION"} for st in statuses_by_key.values())


def _execute_compact_history(workspace: Path, args: argparse.Namespace, *, recovered: list[dict[str, Any]]) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    keep_recent = int(args.keep_recent)
    if keep_recent < 0:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_KEEP_RECENT", "--keep-recent must be >= 0")

    do_apply = bool(args.apply)
    prune_staging = bool(args.prune_closed_staging)
    prune_w3_chunks = bool(getattr(args, "prune_w3_chunks", False))
    prune_exports = bool(args.prune_old_exports)
    novel_dir = cm.get_novel_dir(workspace, novel_id)

    # Check ACTIVE_BATCHES.json & CHAPTER_MAP.csv for junction escapes BEFORE reading control state
    ab_path = novel_dir / "ACTIVE_BATCHES.json"
    if ab_path.exists() or ab_path.is_symlink():
        cm.assert_no_junction_escape(ab_path, novel_dir)
    cm_path = novel_dir / "CHAPTER_MAP.csv"
    if cm_path.exists() or cm_path.is_symlink():
        cm.assert_no_junction_escape(cm_path, novel_dir)

    # Identify active batches + minimum active reviewed_authority_version
    ab_doc = cm.load_active_batches(workspace, novel_dir)
    active_slots = ab_doc.get("active_batches", [])
    active_batch_ids: set[str] = {str(s["batch_id"]) for s in active_slots if s.get("batch_id")}
    resolved_active_batches: set[str] = set()
    active_rev_versions: list[int] = []
    batches_dir = novel_dir / "batches"
    if batches_dir.exists() or batches_dir.is_symlink():
        cm.assert_no_junction_escape(batches_dir, novel_dir)
    if batches_dir.is_dir():
        for bdir in sorted(batches_dir.iterdir()):
            if not bdir.is_dir() or bdir.is_symlink():
                continue
            cm.assert_no_junction_escape(bdir, batches_dir)
            bs_path = bdir / "BATCH_STATE.json"
            if bs_path.is_file():
                cm.assert_no_junction_escape(bs_path, bdir)
                bs = cm.read_json_file(bs_path)
                is_closed_bs = bs.get("stage") == "CLOSED" or bs.get("current_gate") in {"CLOSED", "ABANDONED"}
                if (not is_closed_bs) or bdir.name in active_batch_ids:
                    active_batch_ids.add(bdir.name)
                    resolved_active_batches.add(bdir.name)
                    ch_meta = bs.get("chapters", {})
                    revs = [
                        int(ch_meta[str(ch)].get("reviewed_authority_version", 0))
                        for ch in bs.get("releasable_chapters", [])
                        if str(ch) in ch_meta
                    ]
                    active_rev_versions.append(min(revs) if revs else int(bs.get("authority_version", 0)))
    has_unverified_active_batch = bool(active_batch_ids - resolved_active_batches)
    min_active_rev = 0 if has_unverified_active_batch else (min(active_rev_versions) if active_rev_versions else None)

    # Phase 1 (Read & Plan Only - zero disk writes before full validation passes):
    # 1a. Inspect novels/<id>/history/deltas/*.json
    history_dir = novel_dir / "history"
    if history_dir.exists() or history_dir.is_symlink():
        cm.assert_no_junction_escape(history_dir, novel_dir)
    deltas_dir = history_dir / "deltas"
    if deltas_dir.exists() or deltas_dir.is_symlink():
        cm.assert_no_junction_escape(deltas_dir, history_dir)
    delta_entries: list[tuple[int, Path, dict[str, Any]]] = []
    if deltas_dir.is_dir():
        for fp in sorted(deltas_dir.glob("*.json")):
            if fp.is_symlink():
                continue
            cm.assert_no_junction_escape(fp, deltas_dir)
            d = cm.read_json_file(fp)
            if isinstance(d, dict) and cm.is_strict_int(d.get("authority_version")):
                delta_entries.append((int(d["authority_version"]), fp, d))
    delta_entries.sort(key=lambda item: (item[0], item[1].name))

    non_rollover_indices = [
        i for i, (_av, _fp, d) in enumerate(delta_entries) if d.get("kind") != "tier2_rollover"
    ]
    protected_delta_indices = (
        set(non_rollover_indices[-keep_recent:]) if keep_recent > 0 else set()
    )
    planned_delta_writes: list[tuple[Path, dict[str, Any]]] = []
    planned_file_deletes: list[Path] = []
    planned_rmdir_candidates: list[Path] = []

    deltas_compacted: list[str] = []
    deltas_kept = 0
    bytes_freed = 0
    now = cm.utc_now_iso()

    for idx, (auth_ver, fp, d) in enumerate(delta_entries):
        can_compact = (
            (not has_unverified_active_batch)
            and idx not in protected_delta_indices
            and d.get("kind") != "tier2_rollover"
            and bool(d.get("file_before_snapshots"))
        )
        if can_compact and min_active_rev is not None and auth_ver > min_active_rev:
            can_compact = False
        if not can_compact:
            deltas_kept += 1
            continue

        orig_size = fp.stat().st_size
        compacted_doc = copy.deepcopy(d)
        compacted_doc["file_before_snapshots"] = {}
        compacted_doc["snapshots_compacted"] = True
        compacted_doc["compacted_at"] = compacted_doc.get("compacted_at") or now
        new_bytes = cm.dump_json_bytes(compacted_doc)
        freed = max(0, orig_size - len(new_bytes))
        planned_delta_writes.append((fp, compacted_doc))
        deltas_compacted.append(str(d.get("delta_id", fp.stem)))
        bytes_freed += freed

    # 1b. Protected POSTED paths & posted chapters per edition from CHAPTER_MAP.csv
    cm_rows = cm.read_chapter_map(novel_dir)
    protected_posted_paths: set[str] = set()
    posted_by_edition: dict[str, set[int]] = {}
    for row in cm_rows:
        if row.get("posted") == "true":
            ed = str(row.get("edition_id", "")).casefold()
            if row.get("canonical_chapter") and str(row["canonical_chapter"]).isdigit():
                posted_by_edition.setdefault(ed, set()).add(int(row["canonical_chapter"]))
            if row.get("posted_reader_relpath"):
                p_cand = cm.resolve_real(novel_dir / row["posted_reader_relpath"])
                protected_posted_paths.add(os.path.normcase(os.fspath(p_cand)))

    # 1c. Closed batch staging (manifest SHA-verified) & leaf receipt-exact export bundle planning
    closed_staging_pruned: list[str] = []
    w3_chunks_pruned: list[str] = []
    staging_skipped_pending_feedback: list[str] = []
    protected_staging_skipped: list[str] = []
    old_exports_pruned: list[str] = []

    def _collect_nwu_evidence_norms(qpath: Path, base_roots: tuple[Path, ...], *, pending_only: bool) -> tuple[set[str], bool]:
        out: set[str] = set()
        if not (qpath.exists() or qpath.is_symlink()):
            return out, False
        if qpath.is_symlink():
            return out, True
        try:
            raw_txt = cm.read_utf8_strict(qpath)
        except cm.NWUError:
            return out, True
        unreadable = False
        recs: list[dict[str, Any]] = []
        for ln in raw_txt.splitlines():
            if not ln.strip():
                continue
            try:
                obj = cm.strict_json_loads(ln)
            except (json.JSONDecodeError, ValueError):
                unreadable = True
                continue
            if isinstance(obj, dict):
                recs.append(obj)
            else:
                unreadable = True
        active_keys: set[tuple[str, str]] = set()
        if pending_only:
            latest_st: dict[tuple[str, str], str] = {}
            for r_idx, rec in enumerate(recs, 1):
                stage = str(rec.get("target_stage") or "").strip().upper()
                iid = ""
                for kf in ("feedback_id", "id", "item_id"):
                    kv = rec.get(kf)
                    if isinstance(kv, str) and kv.strip():
                        iid = kv.strip()
                        break
                if not iid:
                    iid = f"L{r_idx}"
                st = str(rec.get("status") or "PENDING").strip().upper()
                if stage:
                    latest_st[(stage, iid)] = st
                else:
                    matched = [k for k in latest_st if k[1] == iid]
                    if len(matched) == 1:
                        latest_st[matched[0]] = st
                    elif not matched:
                        latest_st[("", iid)] = st
            active_keys = {k for k, v in latest_st.items() if v not in {"DONE", "NO_PROMOTION"}}
        for r_idx, rec in enumerate(recs, 1):
            if pending_only:
                stage = str(rec.get("target_stage") or "").strip().upper()
                iid = ""
                for kf in ("feedback_id", "id", "item_id"):
                    kv = rec.get(kf)
                    if isinstance(kv, str) and kv.strip():
                        iid = kv.strip()
                        break
                if not iid:
                    iid = f"L{r_idx}"
                st = str(rec.get("status") or "PENDING").strip().upper()
                if stage:
                    if (stage, iid) not in active_keys:
                        continue
                else:
                    if not any(k[1] == iid for k in active_keys) and st in {"DONE", "NO_PROMOTION"}:
                        continue
            ev_raw = rec.get("evidence_ref")
            ev_list = [ev_raw] if isinstance(ev_raw, str) else (ev_raw if isinstance(ev_raw, list) else [])
            for ev in ev_list:
                if isinstance(ev, str) and ev.strip():
                    ev_norm = ev.strip().replace("\\", "/")
                    for br in base_roots:
                        try:
                            out.add(os.path.normcase(os.fspath(cm.resolve_real(br / ev_norm))))
                        except OSError:
                            continue
        return out, unreadable

    novel_evidence_norms, novel_fb_unreadable = _collect_nwu_evidence_norms(
        novel_dir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl",
        (novel_dir, novel_dir / "staging"),
        pending_only=True,
    )

    if batches_dir.is_dir() and (prune_staging or prune_w3_chunks or prune_exports):
        for bdir in sorted(batches_dir.iterdir()):
            if not bdir.is_dir() or bdir.is_symlink() or bdir.name in active_batch_ids:
                continue
            cm.assert_no_junction_escape(bdir, batches_dir)
            bs_path = bdir / "BATCH_STATE.json"
            if not bs_path.is_file():
                continue
            cm.assert_no_junction_escape(bs_path, bdir)
            bs = cm.read_json_file(bs_path)
            if not (bs.get("stage") == "CLOSED" or bs.get("current_gate") in {"CLOSED", "ABANDONED"}):
                continue

            if prune_staging or prune_w3_chunks:
                st_dir = bdir / "staging"
                if st_dir.exists() or st_dir.is_symlink():
                    cm.assert_no_junction_escape(st_dir, bdir)
                if st_dir.is_dir() and not st_dir.is_symlink():
                    q_path = st_dir / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
                    if q_path.is_symlink():
                        fb_pending = True
                    else:
                        if q_path.exists():
                            cm.assert_no_junction_escape(q_path, st_dir)
                        fb_pending = _has_pending_feedback(q_path)
                    fb_ev_b, fb_bad_b = _collect_nwu_evidence_norms(q_path, (bdir, st_dir, novel_dir), pending_only=True)
                    qa_ev_1, qa_bad_1 = _collect_nwu_evidence_norms(bdir / "QA_LEDGER.jsonl", (bdir, st_dir, novel_dir), pending_only=False)
                    qa_ev_2, qa_bad_2 = _collect_nwu_evidence_norms(st_dir / "QA_LEDGER.jsonl", (bdir, st_dir, novel_dir), pending_only=False)
                    evidence_unreadable = novel_fb_unreadable or fb_bad_b or qa_bad_1 or qa_bad_2
                    fb_evidence_norms = set(novel_evidence_norms) | fb_ev_b
                    qa_evidence_norms = qa_ev_1 | qa_ev_2
                    batch_evidence_norms = fb_evidence_norms | qa_evidence_norms
                    if fb_pending or evidence_unreadable:
                        staging_skipped_pending_feedback.append(bdir.name)
                    if prune_staging and not evidence_unreadable:
                        for item in sorted(st_dir.iterdir()):
                            if item.is_symlink():
                                continue
                            cm.assert_no_junction_escape(item, st_dir)
                            if item.name == "WORKFLOW_FEEDBACK_QUEUE.jsonl":
                                continue
                            if item.is_dir():
                                m_path = item / "slice_manifest.json"
                                if not m_path.is_file() or m_path.is_symlink():
                                    continue
                                cm.assert_no_junction_escape(m_path, item)
                                try:
                                    manifest = cm.read_json_file(m_path)
                                except cm.NWUError:
                                    continue
                                if not (
                                    isinstance(manifest, dict)
                                    and manifest.get("novel_id") == novel_id
                                    and manifest.get("batch_id") == bdir.name
                                    and isinstance(manifest.get("files"), dict)
                                    and len(manifest["files"]) > 0
                                ):
                                    continue
                                manifest_targets: list[Path] = [m_path]
                                manifest_ok = True
                                for rel_fn, meta in manifest["files"].items():
                                    if not isinstance(rel_fn, str) or Path(rel_fn).name != rel_fn or rel_fn in {"", ".", ".."}:
                                        manifest_ok = False
                                        break
                                    if not (isinstance(meta, dict) and isinstance(meta.get("sha256"), str) and cm.is_strict_int(meta.get("bytes"))):
                                        manifest_ok = False
                                        break
                                    fpath = item / rel_fn
                                    if fpath.is_symlink() or not fpath.is_file():
                                        manifest_ok = False
                                        break
                                    cm.assert_no_junction_escape(fpath, item)
                                    if fpath.stat().st_size != meta["bytes"] or cm.sha256_file(fpath) != meta["sha256"]:
                                        manifest_ok = False
                                        break
                                    manifest_targets.append(fpath)
                                if not manifest_ok:
                                    continue
                                has_protected_sub = any(
                                    os.path.normcase(os.fspath(cm.resolve_real(f))) in protected_posted_paths
                                    or os.path.normcase(os.fspath(cm.resolve_real(f))) in batch_evidence_norms
                                    or "receipt" in f.name.lower()
                                    or f.name == "WORKFLOW_FEEDBACK_QUEUE.jsonl"
                                    for f in manifest_targets
                                )
                                if has_protected_sub:
                                    protected_staging_skipped.append(str(item.relative_to(novel_dir)).replace("\\", "/"))
                                    continue
                                for f in manifest_targets:
                                    bytes_freed += f.stat().st_size
                                    planned_file_deletes.append(f)
                                    closed_staging_pruned.append(str(f.relative_to(novel_dir)).replace("\\", "/"))
                                planned_rmdir_candidates.append(item)
                            elif item.is_file() and item.name in _EPHEMERAL_STAGING_FILES:
                                item_norm = os.path.normcase(os.fspath(cm.resolve_real(item)))
                                # Allow pruning regenerable radar.jsonl on CLOSED batch unless referenced by open feedback queue (or posted path).
                                ephem_prot = fb_evidence_norms if item.name == "radar.jsonl" else batch_evidence_norms
                                if item_norm in protected_posted_paths or item_norm in ephem_prot:
                                    protected_staging_skipped.append(str(item.relative_to(novel_dir)).replace("\\", "/"))
                                    continue
                                bytes_freed += item.stat().st_size
                                planned_file_deletes.append(item)
                                closed_staging_pruned.append(str(item.relative_to(novel_dir)).replace("\\", "/"))

                    # Opt-in safe pruning of merged regenerable W3_DIRECT chunk outputs/packs on CLOSED batches
                    if (
                        prune_w3_chunks
                        and not fb_pending
                        and not evidence_unreadable
                        and bs.get("stage") == "CLOSED"
                        and bs.get("w3_lane") == "agent_direct"
                        and isinstance(bs.get("w3_merged_raw0_sha"), str)
                        and cm.HEX64_RE.match(bs["w3_merged_raw0_sha"])
                        and (bdir / "RAW0.txt").is_file()
                        and not (bdir / "RAW0.txt").is_symlink()
                        and cm.sha256_file(bdir / "RAW0.txt") == bs["w3_merged_raw0_sha"]
                    ):
                        w3_dir = st_dir / "w3_chunks"
                        w3_man_p = w3_dir / "W3_MANIFEST.json"
                        if w3_dir.is_dir() and not w3_dir.is_symlink() and w3_man_p.is_file() and not w3_man_p.is_symlink():
                            cm.assert_no_junction_escape(w3_dir, st_dir)
                            cm.assert_no_junction_escape(w3_man_p, w3_dir)
                            try:
                                w3_man = cm.read_json_file(w3_man_p)
                            except cm.NWUError:
                                w3_man = None
                            if isinstance(w3_man, dict) and isinstance(w3_man.get("chunks"), list):
                                # Only prune manifest-verified merged chunk outputs & exact regenerable chunk packs
                                # (NEVER sources/*, arbitrary user notes.md, receipts, task_results, or newterms_*).
                                prunable_candidates: list[Path] = []
                                seen_w3_norms: set[str] = set()
                                valid_cids: set[str] = set()
                                for ch_ent in w3_man["chunks"]:
                                    if not isinstance(ch_ent, dict):
                                        continue
                                    cid_s = str(ch_ent.get("chunk_id") or "").strip()
                                    if cid_s:
                                        valid_cids.add(cid_s)
                                    out_rel = ch_ent.get("output_relpath")
                                    out_sha = ch_ent.get("output_sha256")
                                    if (
                                        ch_ent.get("status") == "validated"
                                        and isinstance(out_rel, str)
                                        and out_rel.strip()
                                        and isinstance(out_sha, str)
                                        and cm.HEX64_RE.match(out_sha)
                                    ):
                                        op_norm = out_rel.strip().replace("\\", "/")
                                        op_parts = [p.lower() for p in Path(op_norm).parts]
                                        if not op_norm.startswith("/") and ".." not in op_parts and "sources" not in op_parts:
                                            cand = bdir / op_norm if op_norm.startswith("staging/") else (w3_dir / op_norm)
                                            if cand.is_file() and not cand.is_symlink():
                                                cm.assert_no_junction_escape(cand, w3_dir)
                                                if cm.sha256_file(cand) == out_sha:
                                                    cn = os.path.normcase(os.fspath(cm.resolve_real(cand)))
                                                    if cn not in seen_w3_norms:
                                                        seen_w3_norms.add(cn)
                                                        prunable_candidates.append(cand)
                                    pack_rel = ch_ent.get("input_pack_relpath") or ch_ent.get("pack_relpath")
                                    pk_sha = ch_ent.get("input_pack_sha256")
                                    if (
                                        ch_ent.get("status") == "validated"
                                        and isinstance(pack_rel, str)
                                        and pack_rel.strip()
                                        and isinstance(pk_sha, str)
                                        and cm.HEX64_RE.match(pk_sha)
                                    ):
                                        pk_norm = pack_rel.strip().replace("\\", "/")
                                        pk_parts = [p.lower() for p in Path(pk_norm).parts]
                                        if not pk_norm.startswith("/") and ".." not in pk_parts and "sources" not in pk_parts:
                                            pk_cand = bdir / pk_norm if pk_norm.startswith("staging/") else (w3_dir / pk_norm)
                                            if pk_cand.is_file() and not pk_cand.is_symlink():
                                                cm.assert_no_junction_escape(pk_cand, w3_dir)
                                                if cm.sha256_file(pk_cand) == pk_sha:
                                                    cn = os.path.normcase(os.fspath(cm.resolve_real(pk_cand)))
                                                    if cn not in seen_w3_norms:
                                                        seen_w3_norms.add(cn)
                                                        prunable_candidates.append(pk_cand)
                                for wf in prunable_candidates:
                                    wname = wf.name
                                    wlower = wname.lower()
                                    if (
                                        wname in {"W3_MANIFEST.json", "WORKFLOW_FEEDBACK_QUEUE.jsonl", "QA_LEDGER.jsonl", "w3_newterms_merged.json"}
                                        or "receipt" in wlower
                                        or "task_result" in wlower
                                        or wlower.startswith("newterms_")
                                    ):
                                        continue
                                    wnorm = os.path.normcase(os.fspath(cm.resolve_real(wf)))
                                    if wnorm in protected_posted_paths or wnorm in batch_evidence_norms:
                                        protected_staging_skipped.append(str(wf.relative_to(novel_dir)).replace("\\", "/"))
                                        continue
                                    bytes_freed += wf.stat().st_size
                                    planned_file_deletes.append(wf)
                                    w3_chunks_pruned.append(str(wf.relative_to(novel_dir)).replace("\\", "/"))

            if prune_exports:
                exp_dir = bdir / "exports"
                if exp_dir.exists() or exp_dir.is_symlink():
                    cm.assert_no_junction_escape(exp_dir, bdir)
                if exp_dir.is_dir() and not exp_dir.is_symlink():
                    exp_real = cm.resolve_real(exp_dir)
                    frozen_dir_norms: set[str] = set()
                    frozen_zip_norms: set[str] = set()
                    frozen_rec_norms: set[str] = set()
                    frz_manifest_path = exp_dir / ".frozen_exports.json"
                    if frz_manifest_path.exists() or frz_manifest_path.is_symlink():
                        cm.assert_no_junction_escape(frz_manifest_path, exp_dir)
                        frz_doc = cm.read_json_file(frz_manifest_path)
                        if not isinstance(frz_doc, dict):
                            raise cm.NWUError(
                                cm.EXIT_IO,
                                "INVALID_FROZEN_MANIFEST",
                                f"Malformed frozen exports manifest blocks pruning: {frz_manifest_path}",
                            )
                        for r_key, target_set in (
                            ("frozen_dirs", frozen_dir_norms),
                            ("frozen_zips", frozen_zip_norms),
                            ("frozen_receipts", frozen_rec_norms),
                        ):
                            raw_map = frz_doc.get(r_key)
                            if raw_map is not None and not isinstance(raw_map, dict):
                                raise cm.NWUError(
                                    cm.EXIT_IO,
                                    "INVALID_FROZEN_MANIFEST",
                                    f"Malformed {r_key} in frozen exports manifest: {frz_manifest_path}",
                                )
                            if isinstance(raw_map, dict):
                                for rel_k in raw_map:
                                    if isinstance(rel_k, str) and rel_k:
                                        cand_p = cm.resolve_real(exp_real / rel_k)
                                        if cm.is_within(cand_p, exp_real):
                                            target_set.add(os.path.normcase(os.fspath(cand_p)))
                    receipt_paths: list[Path] = []
                    for cur_root_str, dirnames, filenames in os.walk(exp_dir, followlinks=False):
                        cur_root = Path(cur_root_str)
                        cm.assert_no_junction_escape(cur_root, exp_dir)
                        kept_dirs: list[str] = []
                        for dn in sorted(dirnames):
                            dp = cur_root / dn
                            if dp.is_symlink() or dn.startswith(".stage_"):
                                continue
                            cm.assert_no_junction_escape(dp, exp_dir)
                            kept_dirs.append(dn)
                        dirnames[:] = kept_dirs
                        for fn in sorted(filenames):
                            fp = cur_root / fn
                            if fp.is_symlink():
                                continue
                            cm.assert_no_junction_escape(fp, exp_dir)
                            if fn.endswith("_export_receipt.json"):
                                receipt_paths.append(fp)

                    # Discover leaf-dir or standalone export bundles strictly per verified receipt
                    bundles: list[tuple[str, float, str, Path, list[Path], Path | None, Path | None, dict[str, Any], bool]] = []
                    for rec_path in receipt_paths:
                        try:
                            rec = cm.read_json_file(rec_path)
                        except cm.NWUError:
                            continue
                        if not (isinstance(rec, dict) and rec.get("novel_id") == novel_id and rec.get("batch_id") == bdir.name):
                            continue
                        leaf_dir = rec_path.parent
                        is_leaf_subdir = leaf_dir != exp_dir
                        is_w5_zip = rec.get("operation") == "export.w5-zip"
                        owned_leaf_files: list[Path] = [rec_path]
                        loose_modified = False
                        exp_files_map = rec.get("exported_files")
                        if is_leaf_subdir and (not is_w5_zip) and isinstance(exp_files_map, dict):
                            seen_names: set[str] = {rec_path.name}
                            for cname, meta in exp_files_map.items():
                                if cname in seen_names or not isinstance(cname, str) or Path(cname).name != cname or cname in {"", ".", ".."}:
                                    continue
                                seen_names.add(cname)
                                if not (isinstance(meta, dict) and isinstance(meta.get("sha256"), str) and cm.is_strict_int(meta.get("bytes"))):
                                    loose_modified = True
                                    continue
                                mf = leaf_dir / cname
                                if mf.is_symlink():
                                    loose_modified = True
                                    continue
                                if mf.is_file():
                                    cm.assert_no_junction_escape(mf, leaf_dir)
                                    if mf.stat().st_size != meta["bytes"] or cm.sha256_file(mf) != meta["sha256"]:
                                        loose_modified = True
                                        continue
                                    owned_leaf_files.append(mf)

                        # Resolve attached companion/standalone ZIP strictly inside exp_dir (exact path first, then both parent & exp_dir for legacy receipts)
                        zpath: Path | None = None
                        zip_candidates: list[Path] = []
                        if isinstance(rec.get("out_zip_path"), str) and rec["out_zip_path"]:
                            zip_candidates.append(Path(rec["out_zip_path"]))
                        elif isinstance(rec.get("out_zip_name"), str) and Path(rec["out_zip_name"]).name == rec["out_zip_name"]:
                            if is_leaf_subdir:
                                zip_candidates.append(leaf_dir.parent / str(rec["out_zip_name"]))
                            zip_candidates.append(exp_dir / str(rec["out_zip_name"]))
                        elif is_w5_zip or not is_leaf_subdir:
                            stem = rec_path.name[: -len("_export_receipt.json")]
                            zip_candidates.append(leaf_dir / f"{stem}.zip")
                        valid_zpaths: list[Path] = []
                        for zc in zip_candidates:
                            try:
                                zp_real = cm.resolve_real(zc)
                                zp_real.relative_to(exp_real)
                            except (OSError, ValueError):
                                continue
                            if zc.is_file() and not zc.is_symlink():
                                cm.assert_no_junction_escape(zc, exp_dir)
                                if zc not in valid_zpaths:
                                    valid_zpaths.append(zc)
                        if valid_zpaths:
                            exp_zsha = rec.get("out_zip_sha256")
                            sha_hit = next(
                                (zp for zp in valid_zpaths if isinstance(exp_zsha, str) and exp_zsha and cm.sha256_file(zp) == exp_zsha),
                                None,
                            )
                            zpath = sha_hit or valid_zpaths[0]

                        root_label = leaf_dir if (is_leaf_subdir and not is_w5_zip) else (zpath or rec_path)
                        rel_label = str(root_label.relative_to(exp_dir)).replace("\\", "/")
                        bundles.append((
                            str(rec.get("created_at", "")),
                            rec_path.stat().st_mtime,
                            rel_label,
                            root_label,
                            owned_leaf_files,
                            zpath,
                            leaf_dir if (is_leaf_subdir and not is_w5_zip) else None,
                            rec,
                            loose_modified,
                        ))

                    bundles.sort(key=lambda b: (b[0], b[1], b[2]))
                    batch_ed = str(bs.get("edition_id", "ed_main")).casefold()
                    batch_posted_chs = posted_by_edition.get(batch_ed, set())
                    rc_path = bdir / "Reader_CURRENT.txt"
                    rc_is_posted = (
                        rc_path.is_file()
                        and not rc_path.is_symlink()
                        and os.path.normcase(os.fspath(cm.resolve_real(rc_path))) in protected_posted_paths
                    )
                    rc_live_sha = cm.sha256_file(rc_path) if rc_is_posted else None

                    matching_rc_idx: int | None = None
                    bundle_protected: list[bool] = []
                    for idx_b, (_ct, _mt, _lbl, _root_lbl, owned_files, zpath, _leaf_dir, rec, loose_modified) in enumerate(bundles):
                        all_bfiles = list(owned_files) + ([zpath] if zpath is not None else [])
                        prot = loose_modified or any(
                            os.path.normcase(os.fspath(cm.resolve_real(bf))) in protected_posted_paths
                            for bf in all_bfiles
                        )
                        if _leaf_dir is not None:
                            if (_leaf_dir / ".frozen_export.json").exists():
                                prot = True
                            if os.path.normcase(os.fspath(cm.resolve_real(_leaf_dir))) in frozen_dir_norms:
                                prot = True
                        if zpath is not None and os.path.normcase(os.fspath(cm.resolve_real(zpath))) in frozen_zip_norms:
                            prot = True
                        if any(os.path.normcase(os.fspath(cm.resolve_real(bf))) in frozen_rec_norms for bf in owned_files):
                            prot = True
                        if rec.get("posted_chapters_in_hako"):
                            prot = True
                        hako_chs = {int(x) for x in (rec.get("hako_chapters") or []) if cm.is_strict_int(x)}
                        if hako_chs & batch_posted_chs:
                            prot = True
                        for pkey in ("full_reader_path", "hako_path", "companion_reader_path", "out_zip_path"):
                            pval = rec.get(pkey)
                            if isinstance(pval, str) and pval:
                                norm_p = os.path.normcase(os.fspath(cm.resolve_real(Path(pval))))
                                if norm_p in protected_posted_paths:
                                    prot = True
                        if rc_live_sha and rec.get("reader_current_sha") == rc_live_sha:
                            matching_rc_idx = idx_b
                        bundle_protected.append(prot)

                    # Collect live ZIP paths & (name, SHA) pairs referenced by ANY kept/protected bundle so shared --out-zip is never deleted
                    kept_zip_norms: set[str] = set()
                    kept_zip_name_shas: set[tuple[str, str]] = set()
                    for idx_b, (_ct, _mt, _lbl, _root_lbl, _owned, zpath, _leaf_dir, rec, _lm) in enumerate(bundles):
                        is_kept = (
                            idx_b == len(bundles) - 1
                            or bundle_protected[idx_b]
                            or (matching_rc_idx is not None and idx_b == matching_rc_idx)
                        )
                        if is_kept:
                            if zpath is not None:
                                kept_zip_norms.add(os.path.normcase(os.fspath(cm.resolve_real(zpath))))
                            if isinstance(rec.get("out_zip_sha256"), str) and rec["out_zip_sha256"]:
                                kz_name = zpath.name if zpath is not None else str(rec.get("out_zip_name") or "")
                                if kz_name:
                                    kept_zip_name_shas.add((os.path.normcase(kz_name), rec["out_zip_sha256"]))

                    planned_seen_deletes: set[str] = {os.path.normcase(os.fspath(p)) for p in planned_file_deletes}
                    for idx_b, (_ct, _mt, _lbl, root_lbl, owned_files, zpath, leaf_dir, rec, _lm) in enumerate(bundles):
                        is_newest = idx_b == len(bundles) - 1
                        if is_newest or bundle_protected[idx_b] or (matching_rc_idx is not None and idx_b == matching_rc_idx):
                            continue
                        bundle_deletes: list[Path] = []
                        for lf in owned_files:
                            lf_norm = os.path.normcase(os.fspath(cm.resolve_real(lf)))
                            if lf_norm not in protected_posted_paths and lf_norm not in planned_seen_deletes:
                                bundle_deletes.append(lf)
                                planned_seen_deletes.add(lf_norm)
                        if zpath is not None:
                            zp_norm = os.path.normcase(os.fspath(cm.resolve_real(zpath)))
                            exp_zsha = rec.get("out_zip_sha256")
                            if (
                                zp_norm not in kept_zip_norms
                                and zp_norm not in protected_posted_paths
                                and zp_norm not in planned_seen_deletes
                                and isinstance(exp_zsha, str)
                                and exp_zsha
                                and (os.path.normcase(zpath.name), exp_zsha) not in kept_zip_name_shas
                                and cm.sha256_file(zpath) == exp_zsha
                            ):
                                bundle_deletes.append(zpath)
                                planned_seen_deletes.add(zp_norm)
                        for bf in bundle_deletes:
                            bytes_freed += bf.stat().st_size
                            planned_file_deletes.append(bf)
                        if leaf_dir is not None:
                            planned_rmdir_candidates.append(leaf_dir)
                        old_exports_pruned.append(str(root_lbl.relative_to(novel_dir)).replace("\\", "/"))

    # 1d. PENDING-safe >100 rollover for ISSUES_AND_LESSONS.csv (only when zero batches are active)
    issues_rolled_over: list[str] = []
    planned_rollover_tx_targets: list[tuple[Path, bytes | None]] = []
    if history_dir.exists() and not history_dir.is_dir():
        raise cm.NWUError(cm.EXIT_IO, "INVALID_ISSUES_ARCHIVE", f"History path is not a directory: {history_dir}")
    if deltas_dir.exists() and not deltas_dir.is_dir():
        raise cm.NWUError(cm.EXIT_IO, "INVALID_ISSUES_ARCHIVE", f"Deltas path is not a directory: {deltas_dir}")
    iss_path = novel_dir / "ISSUES_AND_LESSONS.csv"
    iss_arc_path = history_dir / "ISSUES_AND_LESSONS_ARCHIVE.csv"
    if iss_path.exists() or iss_path.is_symlink():
        cm.assert_no_junction_escape(iss_path, novel_dir)
    if iss_arc_path.is_symlink():
        raise cm.NWUError(cm.EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Archive path cannot be a symlink: {iss_arc_path}")
    if iss_arc_path.exists():
        cm.assert_no_junction_escape(iss_arc_path, history_dir)
        if not iss_arc_path.is_file():
            raise cm.NWUError(cm.EXIT_IO, "INVALID_ISSUES_ARCHIVE", f"Archive path is not a regular file: {iss_arc_path}")
    if (not has_unverified_active_batch) and (not active_batch_ids) and iss_path.is_file() and not iss_path.is_symlink():
        iss_rows = cm.read_issues_lessons(novel_dir)
        if len(iss_rows) > _ISSUES_ROLLOVER_LIMIT:
            excess_iss = len(iss_rows) - _ISSUES_ROLLOVER_LIMIT
            closed_candidates = [
                (str(row.get("created_at", "")), r_idx)
                for r_idx, row in enumerate(iss_rows)
                if row.get("status") == "CLOSED" and str(row.get("rule_or_guard_ref", "")).strip()
            ]
            closed_candidates.sort(key=lambda item: (item[0], item[1]))
            selected_indices = [r_idx for _cdate, r_idx in closed_candidates[:excess_iss]]
            archived_idx = set(selected_indices)
            if archived_idx:
                kept_iss_rows = [r for i, r in enumerate(iss_rows) if i not in archived_idx]
                to_arc_rows = [iss_rows[i] for i in selected_indices]
                existing_arc_rows: list[dict[str, str]] = []
                if iss_arc_path.is_file():
                    arc_text = cm.read_utf8_strict(iss_arc_path)
                    arc_errs = vs.validate_issues_lessons_csv(arc_text)
                    if arc_errs:
                        raise cm.NWUError(
                            cm.EXIT_IO,
                            "INVALID_ISSUES_ARCHIVE",
                            f"Existing ISSUES_AND_LESSONS_ARCHIVE.csv is invalid: {arc_errs[0]}",
                            {"errors": arc_errs},
                        )
                    existing_arc_rows = list(csv.DictReader(io.StringIO(arc_text, newline="")))
                arc_by_id = {r["issue_id"].casefold(): r for r in existing_arc_rows}
                merged_arc_rows = list(existing_arc_rows)
                for tr in to_arc_rows:
                    tid = tr["issue_id"].casefold()
                    if tid in arc_by_id:
                        if arc_by_id[tid] != tr:
                            raise cm.NWUError(
                                cm.EXIT_CONFLICT,
                                "ISSUES_ARCHIVE_ID_CONFLICT",
                                f"Archive already contains differing row for issue_id {tr['issue_id']!r}",
                            )
                        continue
                    arc_by_id[tid] = tr
                    merged_arc_rows.append(tr)
                issues_rolled_over = [r["issue_id"] for r in to_arc_rows]
                live_auth_ver = cm.get_live_authority_version(novel_dir)
                new_auth_ver = live_auth_ver + 1
                roll_delta_id = f"ROLL_{cm.utc_now_iso().replace('-', '').replace(':', '')}_{uuid.uuid4().hex[:6]}"
                roll_meta = {
                    "schema_version": 1,
                    "novel_id": novel_id,
                    "authority_version": new_auth_ver,
                    "last_delta_id": roll_delta_id,
                    "updated_at": now,
                }
                roll_delta_doc = {
                    "schema_version": 1,
                    "kind": "tier2_rollover",
                    "delta_id": roll_delta_id,
                    "novel_id": novel_id,
                    "batch_id": None,
                    "authority_version": new_auth_ver,
                    "previous_authority_version": live_auth_ver,
                    "rolled_over_issue_ids": issues_rolled_over,
                    "archive_relpath": "history/ISSUES_AND_LESSONS_ARCHIVE.csv",
                    "file_before_snapshots": {},
                    "snapshots_compacted": True,
                    "changes": [],
                    "rolled_back": False,
                    "created_at": now,
                }
                planned_rollover_tx_targets.extend([
                    (iss_arc_path, cm.serialize_issues_lessons(merged_arc_rows)),
                    (iss_path, cm.serialize_issues_lessons(kept_iss_rows)),
                    (history_dir / "authority_meta.json", cm.dump_json_bytes(roll_meta)),
                    (deltas_dir / f"{roll_delta_id}.json", cm.dump_json_bytes(roll_delta_doc)),
                ])

    # 1e. PENDING/DEFERRED-safe >100 rollover for WORKFLOW_FEEDBACK_QUEUE.jsonl (novel when quiescent + closed batches)
    feedback_items_rolled_over: list[str] = []
    if (not has_unverified_active_batch) and (not active_batch_ids):
        novel_st_dir = novel_dir / "staging"
        if novel_st_dir.is_dir() and not novel_st_dir.is_symlink():
            cm.assert_no_junction_escape(novel_st_dir, novel_dir)
            nq_plan = _plan_feedback_queue_rollover(
                novel_st_dir / "WORKFLOW_FEEDBACK_QUEUE.jsonl",
                novel_st_dir,
                history_dir / "WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl",
                history_dir,
                "novel",
            )
            if nq_plan is not None:
                kept_b, arc_b, lbls = nq_plan
                planned_rollover_tx_targets.append((history_dir / "WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl", arc_b))
                planned_rollover_tx_targets.append((novel_st_dir / "WORKFLOW_FEEDBACK_QUEUE.jsonl", kept_b))
                feedback_items_rolled_over.extend(lbls)
    if batches_dir.is_dir():
        for bdir in sorted(batches_dir.iterdir()):
            if not bdir.is_dir() or bdir.is_symlink() or bdir.name in active_batch_ids:
                continue
            cm.assert_no_junction_escape(bdir, batches_dir)
            bs_path = bdir / "BATCH_STATE.json"
            if not bs_path.is_file():
                continue
            cm.assert_no_junction_escape(bs_path, bdir)
            bs = cm.read_json_file(bs_path)
            if not (bs.get("stage") == "CLOSED" or bs.get("current_gate") in {"CLOSED", "ABANDONED"}):
                continue
            st_dir = bdir / "staging"
            bhist_dir = bdir / "history"
            if st_dir.is_dir() and not st_dir.is_symlink():
                cm.assert_no_junction_escape(st_dir, bdir)
                if bhist_dir.is_symlink():
                    raise cm.NWUError(cm.EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Batch history cannot be a symlink: {bhist_dir}")
                if bhist_dir.exists():
                    cm.assert_no_junction_escape(bhist_dir, bdir)
                    if not bhist_dir.is_dir():
                        raise cm.NWUError(cm.EXIT_IO, "INVALID_FEEDBACK_ARCHIVE", f"Batch history is not a directory: {bhist_dir}")
                bq_plan = _plan_feedback_queue_rollover(
                    st_dir / "WORKFLOW_FEEDBACK_QUEUE.jsonl",
                    st_dir,
                    bhist_dir / "WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl",
                    bdir,
                    f"batch:{bdir.name}",
                )
                if bq_plan is not None:
                    kept_b, arc_b, lbls = bq_plan
                    planned_rollover_tx_targets.append((bhist_dir / "WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl", arc_b))
                    planned_rollover_tx_targets.append((st_dir / "WORKFLOW_FEEDBACK_QUEUE.jsonl", kept_b))
                    feedback_items_rolled_over.extend(lbls)

    # Phase 2: Execute mutations ONLY after full planning & validation succeeded
    if do_apply:
        if planned_rollover_tx_targets:
            novel_real = cm.resolve_real(novel_dir)
            missing_dirs_set: set[str] = set()
            for tgt_p, _tgt_b in planned_rollover_tx_targets:
                cur = tgt_p.parent
                while cur != novel_dir and cur != cur.parent:
                    if cur.exists() or cur.is_symlink():
                        break
                    rel_d = cm.resolve_real(cur).relative_to(novel_real).as_posix()
                    if rel_d and rel_d != "." and rel_d != "history":
                        missing_dirs_set.add(rel_d)
                    cur = cur.parent
            rollover_created_dirs = sorted(missing_dirs_set, key=lambda r: (r.count("/"), r))
            cm.execute_write_ahead_transaction(
                novel_dir,
                history_dir,
                operation="guarded_patch.compact-history.rollover",
                delta_id=_gen_delta_id(),
                batch_id=None,
                targets=planned_rollover_tx_targets,
                created_dirs=rollover_created_dirs,
            )
        for fp, compacted_doc in planned_delta_writes:
            cm.atomic_write_json(fp, compacted_doc)
        for fp in planned_file_deletes:
            if fp.is_file():
                fp.unlink()
        for d in planned_rmdir_candidates:
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()

    return {
        "status": "OK",
        "operation": "guarded_patch.compact-history",
        "novel_id": novel_id,
        "mode": "applied" if do_apply else "dry_run",
        "keep_recent": keep_recent,
        "deltas_compacted": deltas_compacted,
        "deltas_kept": deltas_kept,
        "closed_staging_pruned": closed_staging_pruned,
        "w3_chunks_pruned": w3_chunks_pruned,
        "staging_skipped_pending_feedback": staging_skipped_pending_feedback,
        "protected_staging_skipped": protected_staging_skipped,
        "old_exports_pruned": old_exports_pruned,
        "issues_rolled_over": issues_rolled_over,
        "feedback_items_rolled_over": feedback_items_rolled_over,
        "bytes_freed": bytes_freed,
        "protected_posted_paths_count": len(protected_posted_paths),
        "recovered_intents": recovered,
    }


def cmd_compact_history(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    if bool(args.apply):
        with cm.novel_commit_lock(novel_dir) as recovered:
            return _execute_compact_history(workspace, args, recovered=recovered)
    return _execute_compact_history(workspace, args, recovered=[])


# ---------------------------------------------------------------------------
# CLI Argument Parser & Entrypoint
# ---------------------------------------------------------------------------

def build_parser() -> cm.NWUArgumentParser:
    p = cm.NWUArgumentParser(prog="guarded_patch.py", description="NWU Guarded Reader Patch, Tier-2 Merge & Rollback Helper")
    cm.add_global_flags(p)
    sub = p.add_subparsers(dest="subcommand", required=True)

    sp = sub.add_parser("apply-reader")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--patch-file", required=True)
    sp.add_argument("--ceo-override", action="store_true", help="Unified owner override unlocking POSTED, NEGATIVE_KEEP, ceo_lock, and protected provenance (requires --reason)")
    sp.add_argument("--ceo-override-posted", action="store_true")
    sp.add_argument("--reason", default=None, help="Explicit CEO/user errata or override reason")
    sp.add_argument("--override-protected-provenance", action="store_true")

    sp = sub.add_parser("sync-manual-edit")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--baseline", default=None)
    sp.add_argument("--ceo-override", action="store_true", help="Allow syncing manual user edits on POSTED chapters (requires --reason; auto-backs up pre-edit Reader)")
    sp.add_argument("--ceo-override-posted", action="store_true")
    sp.add_argument("--reason", default=None, help="Explicit CEO/user reason when syncing POSTED chapter edits")
    sp.add_argument("--chapters", default=None, help="Optional chapter scope for POSTED override (e.g. '1-3,5')")

    sp = sub.add_parser("bulk-replace")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--find", default=None, help="Literal (or regex with --regex) pattern to replace across selected chapters")
    sp.add_argument("--replace", default=None, help="Replacement string paired with --find")
    sp.add_argument("--rules-file", default=None, help="JSON file of bulk replacement rules ([{find, replace, regex?, case_sensitive?, reason?}])")
    sp.add_argument("--regex", action="store_true", help="Interpret --find as Python regular expression")
    sp.add_argument("--ignore-case", action="store_true", help="Case-insensitive matching for --find")
    sp.add_argument("--chapters", default=None, help="Optional chapter selection (e.g. '1-10,15'); default all chapters in batch")
    sp.add_argument("--allow-heading-edit", action="store_true", help="Allow replacements on chapter heading lines")
    sp.add_argument("--ceo-override", action="store_true", help="Unified owner override unlocking POSTED, NEGATIVE_KEEP, ceo_lock, and protected provenance (requires --reason)")
    sp.add_argument("--ceo-override-posted", action="store_true")
    sp.add_argument("--reason", default=None, help="Explicit reason recorded in delta audit (required with --ceo-override)")
    sp.add_argument("--override-protected-provenance", action="store_true")
    sp.add_argument("--check-only", action="store_true", help="Optional read-only dry-run preview (never mandatory)")

    sp = sub.add_parser("commit-deltas")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--expected-authority-version", type=int, default=None, help="Optional CAS guard requiring live authority_version match before commit or empty-payload NOOP")
    sp.add_argument("--batch", default=None)
    sp.add_argument("--deltas", required=True)
    sp.add_argument("--stage-context", default="batch", choices=["batch", "new-adoption", "preset-refresh", "maintenance"])
    sp.add_argument("--adoption-receipt", default=None)
    sp.add_argument("--ceo-override", action="store_true", help="Unified owner override for ceo_lock, POSTED CHAPTER_MAP, or NOVEL_PROFILE authority promotion (requires --reason)")
    sp.add_argument("--ceo-override-posted", action="store_true")
    sp.add_argument("--reason", default=None, help="Explicit CEO/user override reason (required with --ceo-override)")
    sp.add_argument("--check-only", action="store_true", help="Read-only full validation dry-run (0 disk writes, no commit lock/lease)")

    sp = sub.add_parser("rollback")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", default=None)
    sp.add_argument("--delta-id", required=True)
    sp.add_argument("--ceo-override", action="store_true", help="Unified owner override when rolling back a POSTED chapter (requires --reason)")
    sp.add_argument("--ceo-override-posted", action="store_true")
    sp.add_argument("--reason", default=None, help="Explicit CEO/user reason required when rolling back a POSTED chapter")

    sp = sub.add_parser("compact-history")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--keep-recent", type=int, default=20)
    sp.add_argument("--prune-closed-staging", action="store_true")
    sp.add_argument("--prune-w3-chunks", action="store_true")
    sp.add_argument("--prune-old-exports", action="store_true")
    sp.add_argument("--apply", action="store_true")

    return p


def _dispatch(argv: list[str]) -> tuple[dict[str, Any], bool]:
    parser = build_parser()
    args = parser.parse_args(argv)
    workspace = cm.resolve_workspace_root(args.workspace)
    as_json = bool(getattr(args, "json", False))

    handlers = {
        "apply-reader": cmd_apply_reader,
        "sync-manual-edit": cmd_sync_manual_edit,
        "bulk-replace": cmd_bulk_replace,
        "commit-deltas": cmd_commit_deltas,
        "rollback": cmd_rollback,
        "compact-history": cmd_compact_history,
    }
    is_readonly_gp = (
        (args.subcommand == "compact-history" and not bool(getattr(args, "apply", False)))
        or (args.subcommand in {"commit-deltas", "bulk-replace"} and bool(getattr(args, "check_only", False)))
    )
    if is_readonly_gp:
        if cm.tier3_swap_journal_path(workspace).exists():
            raise cm.NWUError(
                cm.EXIT_LOCK_BUSY,
                "TIER3_RECOVERY_PENDING",
                "Incomplete Tier-3 swap journal detected; run 'integrity.py system-recover' before normal helpers.",
            )
        return handlers[args.subcommand](workspace, args), as_json
    with cm.helper_system_lease(workspace, f"guarded_patch.{args.subcommand}"):
        return handlers[args.subcommand](workspace, args), as_json


def main(argv: list[str] | None = None) -> int:
    return cm.run_cli_main(_dispatch, argv)


if __name__ == "__main__":
    sys.exit(main())
