"""NWU Helper 1: batch.py — Batch Lifecycle, Tier-1 Concurrency, Chapter Sets & Slicing.

100% Python 3 stdlib, Windows UTF-8 explicit I/O, novel-agnostic.
Implements all 12 subcommands from workflow/helpers/CLI_INTERFACE.md:
  parse-range, probe-source, start, resume, close, check-source, pending-terms,
  slice-window, diff-master, mark-reviewed, mark-hold, mark-posted
"""

from __future__ import annotations

import argparse
import collections
import contextlib
import copy
from html.parser import HTMLParser
import io
import json
import os
import re
import shutil
import sys
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from workflow.helpers import _common as cm  # noqa: E402
from workflow.tests import validate_schemas as vs  # noqa: E402

# Common Chinese grammatical stopwords excluded from W2 pending-terms n-gram mining
_CJK_STOPWORDS = {
    "我们", "你们", "他们", "她们", "它们", "自己", "什么", "怎么", "为什么", "因为",
    "所以", "但是", "可是", "不过", "虽然", "如果", "就是", "还是", "或者", "已经",
    "没有", "不是", "可以", "可能", "应该", "需要", "开始", "时候", "地方", "事情",
    "东西", "这样", "那样", "这里", "那里", "现在", "刚才", "突然", "立刻", "马上",
    "然后", "接着", "之后", "之前", "一直", "一样", "一些", "一个", "一种", "一下",
    "只是", "只有", "只要", "这么", "那么", "非常", "十分", "完全", "其实", "确实",
    "看着", "说道", "问道", "笑着", "点点头", "摇摇头", "不知道", "看起来",
}

_RULE_ID_LINE_RE = re.compile(r"\[rule_id:\s*([^\]]+)\]")
_SECTION_HEADING_RE = re.compile(r"^##\s+Section\s+`([^`]+)`")


# ---------------------------------------------------------------------------
# Internal Helpers for Authority Snapshot & Diff-Master
# ---------------------------------------------------------------------------

def _extract_markdown_rules(text: str) -> dict[str, str]:
    """Extract {(section_id, rule_id): line} map from CANON_STYLE.md / DOMAIN_ERRORS_AND_LORE.md, ignoring HTML comments."""
    rules: dict[str, str] = {}
    current_section = "ROOT"
    in_comment = False
    for line in text.splitlines():
        s = line.strip()
        if in_comment:
            if "-->" in s:
                in_comment = False
            continue
        if "<!--" in s:
            if "-->" not in s:
                in_comment = True
            line_clean = re.sub(r"<!--.*?-->", "", line).split("<!--", 1)[0]
        else:
            line_clean = line
        m_sec = _SECTION_HEADING_RE.match(line_clean.strip())
        if m_sec:
            current_section = m_sec.group(1)
            continue
        m_rule = _RULE_ID_LINE_RE.search(line_clean)
        if m_rule:
            rid = m_rule.group(1).strip()
            rules[f"{current_section}::{rid}"] = line_clean.strip()
    return rules


def _build_authority_snapshot(workspace: Path, novel_dir: Path, edition_id: str, live_auth_ver: int) -> dict[str, Any]:
    """Build deliveries/authority_snapshot_at_start.json covering all 7 Tier-2 files + key/chapter links."""
    file_shas: dict[str, str] = {}
    for fname in cm.TIER2_FILES:
        fpath = novel_dir / fname
        if not fpath.is_file():
            raise cm.NWUError(cm.EXIT_IO, "MISSING_TIER2_FILE", f"Missing Tier-2 authority file: {fpath}")
        file_shas[fname] = cm.sha256_file(fpath)

    mg = cm.read_json_file(novel_dir / "MASTER_GLOSSARY.json")
    mg_index: dict[str, dict[str, Any]] = {}
    for term in mg.get("terms", []):
        norm_src = str(term.get("source", "")).strip()
        scope = str(term.get("scope", "global"))
        mkey = f"{norm_src}||{scope}"
        mg_index[mkey] = {
            "canonical_id": term.get("canonical_id"),
            "source": term.get("source"),
            "source_variants": list(term.get("source_variants", [])),
            "target": term.get("target"),
            "decision_status": term.get("decision_status"),
            "target_lock": term.get("target_lock"),
            "occurrences_by_batch": copy.deepcopy(term.get("occurrences_by_batch", {})),
            "version": term.get("version", 1),
        }

    nk_records = cm.read_negative_keep(workspace, novel_dir)
    nk_index: dict[str, dict[str, Any]] = {}
    for rec in nk_records:
        k = f"{rec['chapter_id']}||{rec['source_exact']}"
        nk_index[k] = {
            "keep_id": rec["keep_id"],
            "chapter_id": rec["chapter_id"],
            "source_exact": rec["source_exact"],
            "type": rec["type"],
            "scope": rec["scope"],
            "anchor_ref": rec["anchor_ref"],
        }

    cm_rows = cm.read_chapter_map(novel_dir)
    cm_index: dict[str, dict[str, Any]] = {}
    for row in cm_rows:
        ck = f"{row['edition_id'].casefold()}||{row['canonical_chapter']}"
        cm_index[ck] = {
            "edition_id": row["edition_id"],
            "canonical_chapter": int(row["canonical_chapter"]),
            "status": row["status"],
            "posted": row["posted"] == "true",
            "chapter_byte_sha256": row["chapter_byte_sha256"],
            "title": row["title"],
        }

    iss_rows = cm.read_issues_lessons(novel_dir)
    iss_index = {
        row["issue_id"]: {
            "stage": row["stage"],
            "status": row["status"],
            "rule_or_guard_ref": row["rule_or_guard_ref"],
        }
        for row in iss_rows
    }

    canon_rules = _extract_markdown_rules(cm.read_utf8_strict(novel_dir / "CANON_STYLE.md"))
    domain_rules = _extract_markdown_rules(cm.read_utf8_strict(novel_dir / "DOMAIN_ERRORS_AND_LORE.md"))

    return {
        "schema_version": 1,
        "authority_version": live_auth_ver,
        "captured_at": cm.utc_now_iso(),
        "edition_id": edition_id,
        "tier2_file_shas": file_shas,
        "master_glossary_index": mg_index,
        "negative_keep_index": nk_index,
        "chapter_map_index": cm_index,
        "issues_index": iss_index,
        "canon_style_rules": canon_rules,
        "domain_errors_rules": domain_rules,
    }


def _find_active_slot(ab_doc: dict[str, Any], batch_id: str) -> tuple[int, dict[str, Any]] | tuple[None, None]:
    for idx, slot in enumerate(ab_doc.get("active_batches", [])):
        if slot.get("batch_id", "").casefold() == batch_id.casefold():
            return idx, slot
    return None, None


def _verify_takeover_receipt(
    workspace: Path,
    novel_id: str,
    batch_id: str,
    new_session_id: str,
    receipt_path_str: str,
) -> dict[str, Any]:
    rpath = cm.check_input_path(receipt_path_str, workspace, novel_id=novel_id)
    doc = cm.read_json_file(rpath)
    if not isinstance(doc, dict) or doc.get("ceo_approved") is not True:
        raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_TAKEOVER_RECEIPT", "CEO takeover receipt requires ceo_approved=true")
    if str(doc.get("novel_id", "")).casefold() != novel_id.casefold():
        raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_TAKEOVER_RECEIPT", "CEO takeover receipt novel_id mismatch")
    if str(doc.get("batch_id", "")).casefold() != batch_id.casefold():
        raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_TAKEOVER_RECEIPT", "CEO takeover receipt batch_id mismatch")
    target_sess = doc.get("new_session_id") or doc.get("session_id")
    if not isinstance(target_sess, str) or target_sess != new_session_id:
        raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_TAKEOVER_RECEIPT", "CEO takeover receipt must bind matching new_session_id")
    return doc


# ---------------------------------------------------------------------------
# Subcommand 1: parse-range
# ---------------------------------------------------------------------------

def cmd_parse_range(args: argparse.Namespace) -> dict[str, Any]:
    parsed = cm.parse_chapter_range(args.expr)
    return {
        "status": "OK",
        "expr": args.expr,
        "canonical": parsed["canonical"],
        "start": parsed["start"],
        "end": parsed["end"],
        "count": len(parsed["chapters"]),
    }


# ---------------------------------------------------------------------------
# Subcommand 2: start
# ---------------------------------------------------------------------------

def cmd_start(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    if not args.session or not args.session.strip():
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_SESSION", "--session must be non-empty")
    rng = cm.parse_chapter_range(args.range)
    novel_dir = cm.get_novel_dir(workspace, novel_id)

    with cm.novel_commit_lock(novel_dir) as recovered:
        profile = cm.load_novel_profile(workspace, novel_dir)
        ab_doc = cm.load_active_batches(workspace, novel_dir)
        sys_ver = cm.load_system_versions(workspace)

        edition_id = args.edition if args.edition else profile["primary_edition_id"]
        cm.validate_identifier(edition_id, "--edition", max_edition=True)

        # Atomic Bridge Guard check inside start
        bridge_info = cm.verify_bridge_guard(
            workspace,
            novel_id,
            profile,
            edition_id,
            chapter_range=rng,
            bridge_receipt_path=args.bridge_receipt,
        )
        canonical_edition = bridge_info["edition_id"]

        # Derive canonical batch_id
        if len(profile.get("editions", [])) > 1:
            batch_id = f"{canonical_edition}__{rng['canonical']}"
        else:
            batch_id = rng["canonical"]
        cm.validate_identifier(batch_id, "derived batch_id")

        # Reject ANY inclusive range overlap for (novel_id, edition_id) or duplicate batch_id/dir
        for slot in ab_doc.get("active_batches", []):
            if slot["batch_id"].casefold() == batch_id.casefold():
                raise cm.NWUError(cm.EXIT_CONFLICT, "DUPLICATE_BATCH_ID", f"Batch {batch_id} is already active")
            if slot["canonical_dir"].casefold() == f"batches/{batch_id}".casefold():
                raise cm.NWUError(cm.EXIT_CONFLICT, "DUPLICATE_CANONICAL_DIR", f"Canonical dir batches/{batch_id} already active")
            if slot["edition_id"].casefold() == canonical_edition.casefold():
                s2, e2 = slot["reserved_range"]["start"], slot["reserved_range"]["end"]
                if not (rng["end"] < s2 or rng["start"] > e2):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "RANGE_OVERLAP",
                        f"Range {rng['start']}-{rng['end']} overlaps active batch {slot['batch_id']} ({s2}-{e2}) on edition {canonical_edition}",
                    )

        # Reject ANY already-existing batches/<batch_id>/ dir on disk (active or closed, case-insensitive)
        batches_root = cm.assert_no_junction_escape(novel_dir / "batches", novel_dir) if (novel_dir / "batches").exists() else (novel_dir / "batches")
        batches_root.mkdir(parents=True, exist_ok=True)
        batches_root = cm.assert_no_junction_escape(batches_root, novel_dir)
        for existing in batches_root.iterdir():
            if existing.name.casefold() == batch_id.casefold():
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "BATCH_DIR_ALREADY_EXISTS",
                    f"Batch directory already exists on disk: batches/{existing.name}",
                )

        batch_dir = batches_root / batch_id
        live_auth_ver = cm.get_live_authority_version(novel_dir)
        snapshot = _build_authority_snapshot(workspace, novel_dir, canonical_edition, live_auth_ver)
        now = cm.utc_now_iso()

        new_ab = copy.deepcopy(ab_doc)
        new_ab["updated_at"] = now
        new_ab["active_batches"].append(
            {
                "batch_id": batch_id,
                "edition_id": canonical_edition,
                "reserved_range": {"start": rng["start"], "end": rng["end"]},
                "canonical_dir": f"batches/{batch_id}",
                "session_id": args.session,
                "slot_generation": 1,
                "status": "in_progress",
                "started_at": now,
            }
        )
        ab_errs = vs.validate_json_schema(new_ab, vs.load_schema(cm.schemas_dir(workspace), "ACTIVE_BATCHES.schema.json"))
        ab_errs.extend(vs.validate_active_batches_invariants(new_ab))
        if ab_errs:
            raise cm.NWUError(cm.EXIT_CONFLICT, "ACTIVE_BATCHES_INVALID", ab_errs[0], {"errors": ab_errs})

        chapters_list = rng["chapters"]
        batch_state = {
            "schema_version": 1,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "edition_id": canonical_edition,
            "reserved_range": {"start": rng["start"], "end": rng["end"]},
            "active_chapters": chapters_list,
            "releasable_chapters": list(chapters_list),
            "coord_mode": profile["coord_mode"],
            "stage": "W1",
            "current_gate": "W1_START",
            "authority_version": live_auth_ver,
            "last_diffed_authority_version": live_auth_ver,
            "seen_system_rules_version": sys_ver["rules_version"],
            "source_clean_sha": None,
            "batch_glossary_sha": None,
            "master_sha256": None,
            "lineage_proven": False,
            "delivery_id": None,
            "style_yaml_sha": None,
            "style_yaml_sha_at_raw0": None,
            "raw0_sha": None,
            "reader_current_sha": None,
            "w4_watchlist": [],
            "lifecycle_flags": {
                "file_ready": False,
                "batch_effective": False,
                "gui_imported": False,
                "semantic_verified": False,
                "release_ready": False,
                "posted": False,
            },
            "chapters": {
                str(ch): {
                    "state": "pending",
                    "input_sha256": None,
                    "reviewed_authority_version": live_auth_ver,
                    "hold_receipt_ref": None,
                }
                for ch in chapters_list
            },
            "chapters_hold": [],
            "chapters_posted": [],
            "last_session_id": args.session,
            "updated_at": now,
        }
        bs_errs = vs.validate_json_schema(batch_state, vs.load_schema(cm.schemas_dir(workspace), "BATCH_STATE.schema.json"))
        bs_errs.extend(vs.validate_batch_state_invariants(batch_state))
        if bs_errs:
            raise cm.NWUError(cm.EXIT_USAGE, "BATCH_STATE_INVALID", bs_errs[0], {"errors": bs_errs})

        # Write-ahead intent stored in novels/<id>/history/ so crash cleans up aborted batches/<id>/!
        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            novel_dir / "history",
            operation="batch.start",
            batch_id=batch_id,
            created_dirs=[f"batches/{batch_id}"],
            targets=[
                (novel_dir / "ACTIVE_BATCHES.json", cm.dump_json_bytes(new_ab)),
                (batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(batch_state)),
                (batch_dir / "deliveries" / "authority_snapshot_at_start.json", cm.dump_json_bytes(snapshot)),
            ],
        )
        # Ensure standard batch subdirectories exist after commit
        for sub in ("staging", "deliveries", "exports", "history"):
            (batch_dir / sub).mkdir(parents=True, exist_ok=True)

        return {
            "status": "OK",
            "operation": "batch.start",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "edition_id": canonical_edition,
            "reserved_range": batch_state["reserved_range"],
            "slot_generation": 1,
            "session_id": args.session,
            "authority_version": live_auth_ver,
            "seen_system_rules_version": sys_ver["rules_version"],
            "recovered_intents": recovered,
            "transaction": tx,
        }


# ---------------------------------------------------------------------------
# Subcommand 3: resume
# ---------------------------------------------------------------------------

def _require_batch_dir_inside_lock(batch_dir: Path) -> None:
    if not batch_dir.is_dir():
        raise cm.NWUError(cm.EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")


def _find_latest_approved_reader(
    novel_dir: Path,
    current_batch_dir: Path,
    edition_id: str | None = None,
    current_range_start: int | None = None,
) -> Path | None:
    """Locate latest approved previous batch Reader_CURRENT.txt ordered by chapter progression before current_range_start."""
    preceding: list[tuple[int, str, Path]] = []
    fallback: list[tuple[int, str, Path]] = []
    broot = novel_dir / "batches"
    if not broot.is_dir():
        return None
    for bdir in broot.iterdir():
        if not bdir.is_dir() or cm.paths_equal(bdir, current_batch_dir):
            continue
        rpath = bdir / "Reader_CURRENT.txt"
        bspath = bdir / "BATCH_STATE.json"
        if not rpath.is_file() or not bspath.is_file():
            continue
        try:
            bs = cm.strict_json_loads(bspath.read_bytes().decode("utf-8"))
        except Exception:
            continue
        if edition_id and str(bs.get("edition_id", "")).casefold() != edition_id.casefold():
            continue
        if bs.get("current_gate") == "ABANDONED":
            continue
        flags = bs.get("lifecycle_flags") or {}
        approved = bool(
            (bs.get("stage") == "CLOSED" and bs.get("current_gate") != "ABANDONED")
            or flags.get("semantic_verified")
            or flags.get("release_ready")
            or flags.get("posted")
        )
        if not approved:
            continue
        ts = str(bs.get("updated_at") or "")
        rng_end = int((bs.get("reserved_range") or {}).get("end") or 0)
        item = (rng_end, ts, rpath)
        if current_range_start is not None:
            if rng_end > 0 and rng_end < current_range_start:
                preceding.append(item)
        else:
            fallback.append(item)
    pool = preceding if current_range_start is not None else fallback
    if not pool:
        return None
    pool.sort(key=lambda x: (x[0], x[1], str(x[2])))
    return pool[-1][2]


def cmd_resume(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    if not args.session or not args.session.strip():
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_SESSION", "--session must be non-empty")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)

    with cm.novel_commit_lock(novel_dir) as recovered:
        _require_batch_dir_inside_lock(batch_dir)
        ab_doc = cm.load_active_batches(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        sys_ver = cm.load_system_versions(workspace)

        slot_idx, slot = _find_active_slot(ab_doc, batch_id)
        if slot is None or slot_idx is None:
            raise cm.NWUError(cm.EXIT_CONFLICT, "BATCH_NOT_ACTIVE", f"Batch {batch_id} is not active in ACTIVE_BATCHES.json")

        cur_session = slot["session_id"]
        rotated = False
        takeover_used = False

        # Load prior session history to prevent A -> B -> A stale session-ID reuse across generations
        sess_hist_path = batch_dir / "history" / "session_history.json"
        prior_sessions: list[str] = []
        if sess_hist_path.is_file():
            sh_doc = cm.read_json_file(sess_hist_path)
            if isinstance(sh_doc, dict) and isinstance(sh_doc.get("sessions"), list):
                prior_sessions = [str(s) for s in sh_doc["sessions"]]
        if cur_session not in prior_sessions:
            prior_sessions.append(cur_session)

        if args.session == cur_session:
            pass
        elif args.from_session and args.from_session == cur_session:
            if args.session in prior_sessions:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "STALE_SESSION_REUSE",
                    f"Wave-reset handover requires a fresh --session ID; {args.session!r} was already used in an earlier slot_generation",
                )
            rotated = True
        elif args.ceo_force_session_takeover:
            _verify_takeover_receipt(workspace, novel_id, batch_id, args.session, args.ceo_force_session_takeover)
            if args.session in prior_sessions:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "STALE_SESSION_REUSE",
                    f"Takeover requires a fresh --session ID; {args.session!r} was already used in an earlier slot_generation",
                )
            rotated = True
            takeover_used = True
        else:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "SESSION_OWNERSHIP_CONFLICT",
                f"Batch {batch_id} is owned by session {cur_session!r}; pass --from-session {cur_session!r} or --ceo-force-session-takeover",
            )

        # Check QA_LEDGER.jsonl for partial trailing crash line, truncate cleanly, & summarize verified per-stream coverage (PASS + live SHA + non-stale only!)
        ledger_path = batch_dir / "QA_LEDGER.jsonl"
        truncated_trailing = False
        new_ledger_bytes: bytes | None = None
        live_rdr_sha = cm.sha256_file(batch_dir / "Reader_CURRENT.txt") if (batch_dir / "Reader_CURRENT.txt").is_file() else None
        stale_ch_set = {int(k) for k, v in bs_doc.get("chapters", {}).items() if isinstance(v, dict) and v.get("state") == "stale"}
        ledger_streams_by_mode: dict[str, set[int]] = {}
        open_tracker: dict[tuple[str, str], str] = {}
        if ledger_path.is_file():
            raw_ledger = cm.read_bytes_strict(ledger_path)
            if raw_ledger:
                raw_lines = raw_ledger.splitlines(keepends=True)
                valid_lines: list[bytes] = []
                for idx, bline in enumerate(raw_lines):
                    is_last = idx == len(raw_lines) - 1
                    try:
                        decoded = bline.decode("utf-8", errors="strict")
                        if not decoded.strip():
                            continue
                        lobj = cm.strict_json_loads(decoded)
                        valid_lines.append(bline if bline.endswith(b"\n") else bline + b"\n")
                        if isinstance(lobj, dict) and cm.is_strict_int(lobj.get("chapter_id")):
                            ch_id = int(lobj["chapter_id"])
                            ch_key = str(ch_id)
                            rmode = str(lobj.get("review_mode") or "UNKNOWN")
                            astatus = str(lobj.get("action_status") or "").lower()
                            verdict = str(lobj.get("verdict") or "").upper()
                            st_val = str(lobj.get("state") or "")
                            fid = str(lobj.get("finding_id") or "").strip()
                            if astatus == "open" or verdict in {"FAIL", "BLOCKED"}:
                                open_tracker[(ch_key, fid or f"__mode__:{rmode}")] = fid or rmode
                            else:
                                if fid:
                                    open_tracker.pop((ch_key, fid), None)
                                is_verified_stream = (verdict == "PASS") or (
                                    rmode == "N/A" and st_val == "radar_done" and verdict in {"N/A", "PASS"}
                                )
                                if ch_id not in stale_ch_set and is_verified_stream and astatus != "open":
                                    sha_ok = live_rdr_sha is not None and (
                                        lobj.get("input_sha256") == live_rdr_sha
                                        or lobj.get("reader_readback_sha") == live_rdr_sha
                                    )
                                    if sha_ok:
                                        open_tracker.pop((ch_key, f"__mode__:{rmode}"), None)
                                        ledger_streams_by_mode.setdefault(rmode, set()).add(ch_id)
                    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                        if is_last and not bline.endswith(b"\n"):
                            truncated_trailing = True
                        else:
                            raise cm.NWUError(
                                cm.EXIT_USAGE,
                                "QA_LEDGER_CORRUPT_LINE",
                                f"Corrupted line {idx + 1} in QA_LEDGER.jsonl: {exc}",
                            ) from exc
                if truncated_trailing:
                    new_ledger_bytes = b"".join(valid_lines)
        open_or_incomplete_chapters: dict[str, list[str]] = {}
        for (ch_key, _), label in open_tracker.items():
            open_or_incomplete_chapters.setdefault(ch_key, []).append(label)

        now = cm.utc_now_iso()
        targets: list[tuple[Path, bytes | None]] = []
        new_slot_gen = slot["slot_generation"]

        if rotated:
            new_ab = copy.deepcopy(ab_doc)
            new_ab["updated_at"] = now
            new_ab["active_batches"][slot_idx]["session_id"] = args.session
            new_ab["active_batches"][slot_idx]["slot_generation"] = slot["slot_generation"] + 1
            new_slot_gen = slot["slot_generation"] + 1
            targets.append((novel_dir / "ACTIVE_BATCHES.json", cm.dump_json_bytes(new_ab)))

            new_bs = copy.deepcopy(bs_doc)
            new_bs["last_session_id"] = args.session
            new_bs["updated_at"] = now
            targets.append((batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)))
            prior_sessions.append(args.session)
            targets.append(
                (
                    sess_hist_path,
                    cm.dump_json_bytes({"schema_version": 1, "batch_id": batch_id, "sessions": prior_sessions, "updated_at": now}),
                )
            )
            bs_doc = new_bs

        if truncated_trailing and new_ledger_bytes is not None:
            targets.append((ledger_path, new_ledger_bytes))

        tx = None
        if targets:
            tx = cm.execute_write_ahead_transaction(
                novel_dir,
                batch_dir / "history",
                operation="batch.resume",
                batch_id=batch_id,
                targets=targets,
            )

        remaining_chapters: list[int] = []
        stale_chapters: list[int] = []
        completed_chapters: list[int] = []
        for ch in bs_doc["active_chapters"]:
            st = bs_doc["chapters"].get(str(ch), {}).get("state", "pending")
            if st == "verified":
                completed_chapters.append(ch)
            elif st == "stale":
                stale_chapters.append(ch)
                remaining_chapters.append(ch)
            elif st not in {"hold", "excluded"}:
                remaining_chapters.append(ch)

        # Inventory batch staging JSON/JSONL artifacts read-only for RESUME FIRST — RE-DISPATCH LAST reconciliation
        staging_artifacts: list[dict[str, Any]] = []
        staging_dir = batch_dir / "staging"
        if staging_dir.is_dir() and not staging_dir.is_symlink():
            for sp in sorted(staging_dir.iterdir()):
                if not sp.is_file() or sp.is_symlink() or sp.suffix.lower() not in {".json", ".jsonl"}:
                    continue
                valid_parse = True
                try:
                    raw_txt = sp.read_bytes().decode("utf-8", errors="strict")
                    if sp.suffix.lower() == ".json":
                        cm.strict_json_loads(raw_txt)
                    else:
                        for ln in raw_txt.splitlines():
                            if ln.strip():
                                cm.strict_json_loads(ln)
                except Exception:
                    valid_parse = False
                staging_artifacts.append(
                    {
                        "name": sp.name,
                        "bytes": sp.stat().st_size,
                        "parseable": valid_parse,
                    }
                )

        seen_rules_ver = bs_doc["seen_system_rules_version"]
        live_rules_ver = sys_ver["rules_version"]

        return {
            "status": "OK",
            "operation": "batch.resume",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "session_id": args.session,
            "slot_generation": new_slot_gen,
            "session_rotated": rotated,
            "ceo_takeover_used": takeover_used,
            "truncated_trailing_ledger_line": truncated_trailing,
            "seen_system_rules_version": seen_rules_ver,
            "live_system_rules_version": live_rules_ver,
            "system_rules_changed": live_rules_ver != seen_rules_ver,
            "remaining_chapters": remaining_chapters,
            "stale_chapters": stale_chapters,
            "recovered_intents": recovered,
            "reconciliation": {
                "policy": "RESUME_FIRST_REDISPATCH_LAST",
                "order": ["1_native_runtime_sessions", "2_readonly_transcripts", "3_disk_state_and_receipts"],
                "completed_chapters": completed_chapters,
                "staging_artifacts": staging_artifacts,
                "ledger_coverage_by_review_mode": {k: sorted(v) for k, v in sorted(ledger_streams_by_mode.items())},
                "open_or_incomplete_ledger_chapters": open_or_incomplete_chapters,
            },
            "transaction": tx,
        }


# ---------------------------------------------------------------------------
# Subcommand 4: close
# ---------------------------------------------------------------------------

def cmd_close(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    if not args.session or not args.session.strip():
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_SESSION", "--session must be non-empty")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)

    with cm.novel_commit_lock(novel_dir) as recovered:
        _require_batch_dir_inside_lock(batch_dir)
        ab_doc = cm.load_active_batches(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)

        slot_idx, slot = _find_active_slot(ab_doc, batch_id)
        if slot is None or slot_idx is None:
            raise cm.NWUError(cm.EXIT_CONFLICT, "BATCH_NOT_ACTIVE", f"Batch {batch_id} is not active")

        # Verify session_id + slot_generation ownership EVEN on --force-abandon (unless verified CEO takeover receipt)
        slot_gen = slot.get("slot_generation")
        if not cm.is_strict_int(slot_gen) or slot_gen < 1:
            raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_SLOT_GENERATION", f"Invalid slot_generation on active batch {batch_id}")
        req_gen = getattr(args, "slot_generation", None)
        if req_gen is not None and req_gen != slot_gen:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "SLOT_GENERATION_MISMATCH",
                f"Close denied: expected slot_generation {req_gen}, live {slot_gen}",
            )
        if slot["session_id"] != args.session or (not args.ceo_force_session_takeover and bs_doc.get("last_session_id") != slot["session_id"]):
            if args.ceo_force_session_takeover:
                _verify_takeover_receipt(workspace, novel_id, batch_id, args.session, args.ceo_force_session_takeover)
            else:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "SESSION_OWNERSHIP_CONFLICT",
                    f"Close denied: batch {batch_id} owned by session {slot['session_id']!r} (gen={slot_gen}), got {args.session!r}",
                )

        a51_result = None
        if not args.force_abandon:
            a51_result = cm.check_a51_gate(workspace, novel_dir, batch_dir)

        now = cm.utc_now_iso()
        new_ab = copy.deepcopy(ab_doc)
        new_ab["updated_at"] = now
        new_ab["active_batches"].pop(slot_idx)

        new_bs = copy.deepcopy(bs_doc)
        new_bs["stage"] = "CLOSED"
        new_bs["current_gate"] = "ABANDONED" if args.force_abandon else "CLOSED"
        new_bs["last_session_id"] = args.session
        new_bs["updated_at"] = now
        if not args.force_abandon:
            new_bs["lifecycle_flags"]["semantic_verified"] = True

        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            batch_dir / "history",
            operation="batch.close",
            batch_id=batch_id,
            targets=[
                (novel_dir / "ACTIVE_BATCHES.json", cm.dump_json_bytes(new_ab)),
                (batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)),
            ],
        )

        return {
            "status": "OK",
            "operation": "batch.close",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "force_abandon": bool(args.force_abandon),
            "released_slot_generation": slot["slot_generation"],
            "a51_verified": a51_result is not None,
            "recovered_intents": recovered,
            "transaction": tx,
        }


# ---------------------------------------------------------------------------
# Subcommand 5: check-source
# ---------------------------------------------------------------------------

def _check_profile_format(decoded_text: str, profile: dict[str, Any]) -> list[str]:
    """Validate EOL, trailing_eol, and blank_line_policy on exact decoded text."""
    issues: list[str] = []
    expected_eol = profile.get("source_eol", "LF")
    if expected_eol == "LF":
        if "\r" in decoded_text:
            issues.append("PROFILE_EOL_MISMATCH:expected_LF_found_CR")
    elif expected_eol == "CRLF":
        # Check every \n is preceded by \r and no lone \r
        if re.search(r"(?<!\r)\n", decoded_text) or re.search(r"\r(?!\n)", decoded_text):
            issues.append("PROFILE_EOL_MISMATCH:expected_CRLF_found_non_CRLF")

    expected_trailing = bool(profile.get("trailing_eol", True))
    end_seq = "\r\n" if expected_eol == "CRLF" else "\n"
    if expected_trailing:
        if decoded_text and not decoded_text.endswith(end_seq):
            issues.append("PROFILE_MISSING_TRAILING_EOL")
    elif decoded_text.endswith(("\n", "\r")):
        issues.append("PROFILE_UNEXPECTED_TRAILING_EOL")

    sep = "\r\n" if expected_eol == "CRLF" else "\n"
    raw_lines = decoded_text.split(sep)
    if decoded_text.endswith(sep):
        raw_lines = raw_lines[:-1]

    policy = profile.get("blank_line_policy", "single_blank_between_paragraphs")
    if policy == "zero_blank_lines":
        blank_indices = [i + 1 for i, ln in enumerate(raw_lines) if not ln.strip()]
        if blank_indices:
            issues.append(f"PROFILE_BLANK_LINES_FORBIDDEN:first_at_line_{blank_indices[0]}")
    elif policy == "single_blank_between_paragraphs":
        # Check no consecutive double blank lines and no consecutive non-empty lines missing a blank separator
        for i in range(len(raw_lines) - 1):
            if not raw_lines[i].strip() and not raw_lines[i + 1].strip():
                issues.append(f"PROFILE_DOUBLE_BLANK_LINE:line_{i + 1}")
                break
        for i in range(len(raw_lines) - 1):
            if raw_lines[i].strip() and raw_lines[i + 1].strip():
                issues.append(f"PROFILE_MISSING_BLANK_LINE:line_{i + 2}")
                break
    return issues


def cmd_probe_source(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Read-only 0-token 100%-file probe for /new onboarding (zero writes, zero glossary mining)."""
    source_path = cm.check_input_path(args.source, workspace)
    raw_bytes = cm.read_bytes_strict(source_path)
    if not raw_bytes:
        raise cm.NWUError(cm.EXIT_IO, "EMPTY_SOURCE_FILE", f"Source file is empty: {source_path}")

    req_enc = args.source_encoding.lower() if args.source_encoding else None
    if req_enc is not None:
        if req_enc not in {"utf-8", "utf8", "utf-8-sig", "gb18030"}:
            raise cm.NWUError(cm.EXIT_USAGE, "UNSUPPORTED_ENCODING", f"Unsupported source encoding: {req_enc}")
        norm_enc = "utf-8" if req_enc in {"utf8", "utf-8-sig"} else req_enc
        try:
            decoded_text = raw_bytes.decode(norm_enc, errors="strict")
        except UnicodeDecodeError as exc:
            raise cm.NWUError(
                cm.EXIT_IO,
                "SOURCE_DECODE_ERROR",
                f"Failed lossless decode with {norm_enc} on {source_path}: {exc}",
            ) from exc
        if "\ufffd" in decoded_text:
            raise cm.NWUError(cm.EXIT_IO, "SOURCE_REPLACEMENT_CHAR", f"Lossless check failed: U+FFFD present in {source_path}")
        if norm_enc == "gb18030":
            try:
                if decoded_text.encode("gb18030", errors="strict") != raw_bytes:
                    raise cm.NWUError(cm.EXIT_IO, "GB18030_ROUNDTRIP_LOSS", "GB18030 round-trip mismatch")
            except UnicodeEncodeError as exc:
                raise cm.NWUError(cm.EXIT_IO, "GB18030_ROUNDTRIP_LOSS", f"GB18030 re-encode failed: {exc}") from exc
        detected_encoding = norm_enc
    else:
        detected_encoding = ""
        decoded_text = ""
        try:
            cand_utf8 = raw_bytes.decode("utf-8", errors="strict")
            if "\ufffd" in cand_utf8:
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "SOURCE_REPLACEMENT_CHAR",
                    f"Lossless check failed: U+FFFD present in UTF-8 bytes of {source_path}",
                )
            decoded_text = cand_utf8
            detected_encoding = "utf-8"
        except UnicodeDecodeError:
            pass
        if not detected_encoding:
            try:
                cand_gb = raw_bytes.decode("gb18030", errors="strict")
                if "\ufffd" not in cand_gb and cand_gb.encode("gb18030", errors="strict") == raw_bytes:
                    decoded_text = cand_gb
                    detected_encoding = "gb18030"
            except (UnicodeDecodeError, UnicodeEncodeError):
                pass
        if not detected_encoding:
            raise cm.NWUError(
                cm.EXIT_IO,
                "SOURCE_DECODE_ERROR",
                f"Unable to decode {source_path} losslessly as UTF-8 or GB18030",
            )

    has_utf8_bom = decoded_text.startswith("\ufeff")
    parse_text = decoded_text.removeprefix("\ufeff")
    if "\r\n" in parse_text:
        detected_eol = "CRLF"
    elif "\r" in parse_text:
        detected_eol = "CR"
    else:
        detected_eol = "LF"
    trailing_eol = parse_text.endswith(("\n", "\r"))
    lines = parse_text.splitlines()
    blank_count = sum(1 for ln in lines if not ln.strip())
    blank_line_policy = "single_blank_between_paragraphs" if blank_count > 0 else "zero_blank_lines"

    probe_profile: dict[str, Any] = {
        "chapter_heading_regex": r"^\s*第[0-9一二三四五六七八九十百千万零两]+章(?:.*)?$",
        "false_heading_guards": [
            {"guard_id": "FG_QUOTE", "pattern": r"^[「『\"“]", "reason": "Quoted line is not a chapter heading"}
        ],
    }
    slices = cm.parse_chapters_from_bytes(parse_text.encode("utf-8"), probe_profile, mode="source")
    ch_nums = [sl.chapter_num for sl in slices]
    unique_ch_nums = list(dict.fromkeys(ch_nums))
    dup_ch_nums = sorted({c for c in ch_nums if ch_nums.count(c) > 1})
    ch_lengths = sorted(len(sl.body_text) for sl in slices)
    if ch_lengths:
        mid = len(ch_lengths) // 2
        median_len = ch_lengths[mid] if len(ch_lengths) % 2 == 1 else (ch_lengths[mid - 1] + ch_lengths[mid]) // 2
        char_stats = {"min": ch_lengths[0], "median": median_len, "max": ch_lengths[-1]}
    else:
        char_stats = {"min": 0, "median": 0, "max": 0}

    false_heading_rx = re.compile(r"第\s*[0-9一二三四五六七八九十百千万零两]+\s*章")
    standard_heading_rx = re.compile(r"^\s*第[0-9一二三四五六七八九十百千万零两]+章(?:.*)?$")
    author_note_rx = re.compile(r"^\s*(?:PS|ps|Ps|作者说|作者的话|题外话)\s*[:：]")
    ui_bracket_rx = re.compile(r"(?:【[^】]{1,40}】|\[[^\]]{1,40}\])")

    candidate_false_headings: list[dict[str, Any]] = []
    author_note_markers = 0
    ui_bracket_markers = 0
    for idx, ln in enumerate(lines, start=1):
        stripped = ln.strip()
        if author_note_rx.search(stripped):
            author_note_markers += 1
        if ui_bracket_rx.search(stripped):
            ui_bracket_markers += 1
        if false_heading_rx.search(stripped) and (
            not standard_heading_rx.match(stripped) or stripped.startswith(("「", "『", '"', "“", "‘", "("))
        ):
            if len(candidate_false_headings) < 20:
                candidate_false_headings.append({"line": idx, "preview": stripped[:120]})

    total_ch = len(unique_ch_nums)
    if total_ch <= 30:
        sampling_strategy = "full_short_source"
        sample_chapters = list(unique_ch_nums)
    else:
        sampling_strategy = "adaptive_stratified"
        picked: set[int] = set(unique_ch_nums[:8])
        for frac in (0.30, 0.60, 0.90):
            anchor = min(max(0, int(total_ch * frac)), total_ch - 1)
            for off in (0, 1):
                if anchor + off < total_ch:
                    picked.add(unique_ch_nums[anchor + off])
        sample_chapters = sorted(picked)

    suggested_first_w1_range = (
        f"{unique_ch_nums[0]}-{unique_ch_nums[min(total_ch - 1, 119)]}" if unique_ch_nums else None
    )

    return {
        "status": "OK",
        "operation": "batch.probe-source",
        "source_path": str(source_path),
        "source_sha256": cm.sha256_bytes(raw_bytes),
        "total_bytes": len(raw_bytes),
        "total_lines": len(lines),
        "detected_encoding": detected_encoding,
        "has_utf8_bom": has_utf8_bom,
        "source_eol": detected_eol,
        "trailing_eol": trailing_eol,
        "blank_line_policy": blank_line_policy,
        "chapter_count": total_ch,
        "chapter_range": {"min": min(unique_ch_nums), "max": max(unique_ch_nums)} if unique_ch_nums else None,
        "first_heading": slices[0].heading_line if slices else None,
        "last_heading": slices[-1].heading_line if slices else None,
        "duplicate_chapter_numbers": dup_ch_nums,
        "chapter_char_stats": char_stats,
        "candidate_false_headings": candidate_false_headings,
        "author_note_marker_count": author_note_markers,
        "ui_bracket_marker_count": ui_bracket_markers,
        "sampling_strategy": sampling_strategy,
        "recommended_sample_chapters": sample_chapters,
        "suggested_first_w1_range": suggested_first_w1_range,
        "glossary_mining_executed": False,
    }


class _XHTMLParagraphExtractor(HTMLParser):
    """Extract clean normalized text paragraphs from EPUB XHTML/HTML documents using stdlib HTMLParser."""

    _BLOCK_TAGS = frozenset({"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "section", "article", "tr"})
    _SKIP_TAGS = frozenset({"head", "style", "script", "title"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._buf: list[str] = []
        self.paragraphs: list[str] = []

    def _flush(self) -> None:
        text = "".join(self._buf)
        self._buf.clear()
        cleaned = re.sub(r"[ \t\r\n]+", " ", text).strip()
        if cleaned:
            self.paragraphs.append(cleaned)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
        elif self._skip_depth == 0:
            if t == "br":
                self._flush()
            elif t == "hr":
                self._flush()
                self.paragraphs.append("***")
            elif t in self._BLOCK_TAGS:
                self._flush()

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif self._skip_depth == 0 and t in self._BLOCK_TAGS:
            self._flush()

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._buf.append(data)

    def finish(self) -> list[str]:
        self.close()
        self._flush()
        return self.paragraphs


def _extract_docx_paragraphs(raw_bytes: bytes) -> list[str]:
    budget_state = {"total_bytes": 0}
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            if "word/document.xml" not in zf.namelist():
                raise cm.NWUError(cm.EXIT_IO, "INVALID_DOCX", "DOCX archive is missing word/document.xml")
            xml_bytes = cm.safe_zip_read(
                zf,
                "word/document.xml",
                budget_state=budget_state,
                exit_code=cm.EXIT_IO,
                error_code="SOURCE_ZIP_DECOMPRESSION_LIMIT_EXCEEDED",
            )
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, RuntimeError) as exc:
        raise cm.NWUError(cm.EXIT_IO, "INVALID_DOCX", f"Invalid DOCX archive: {exc}") from exc
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise cm.NWUError(cm.EXIT_IO, "INVALID_DOCX", f"Malformed DOCX XML: {exc}") from exc
    def _select_alt_content_branches(node: ET.Element) -> list[ET.Element]:
        first_choice = next((ch for ch in node if ch.tag.rsplit("}", 1)[-1] == "Choice"), None)
        if first_choice is not None:
            return [first_choice]
        first_fallback = next((ch for ch in node if ch.tag.rsplit("}", 1)[-1] == "Fallback"), None)
        return [first_fallback] if first_fallback is not None else []

    def _collect_p_text(node: ET.Element, parts: list[str]) -> None:
        for child in node:
            cname = child.tag.rsplit("}", 1)[-1]
            if cname == "p":
                continue  # Nested <w:p> inside text boxes/drawings is extracted on its own pass
            if cname == "AlternateContent":
                for branch in _select_alt_content_branches(child):
                    _collect_p_text(branch, parts)
                continue
            if cname == "t" and child.text:
                parts.append(child.text)
            elif cname == "tab":
                parts.append("\t")
            elif cname == "br":
                parts.append("\n")
            else:
                _collect_p_text(child, parts)

    paragraphs: list[str] = []

    def _walk_docx(node: ET.Element) -> None:
        local = node.tag.rsplit("}", 1)[-1]
        if local == "AlternateContent":
            for branch in _select_alt_content_branches(node):
                _walk_docx(branch)
            return
        if local == "p":
            parts: list[str] = []
            _collect_p_text(node, parts)
            line_text = "".join(parts)
            for subline in line_text.splitlines():
                stripped = subline.strip()
                if stripped:
                    paragraphs.append(stripped)
        for child in node:
            _walk_docx(child)

    _walk_docx(root)
    return paragraphs


def _extract_epub_paragraphs(raw_bytes: bytes) -> list[str]:
    import posixpath
    from urllib.parse import unquote

    budget_state = {"total_bytes": 0}
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            names = set(zf.namelist())
            if "META-INF/container.xml" not in names:
                raise cm.NWUError(cm.EXIT_IO, "INVALID_EPUB", "EPUB archive is missing META-INF/container.xml")
            cont_bytes = cm.safe_zip_read(
                zf,
                "META-INF/container.xml",
                budget_state=budget_state,
                exit_code=cm.EXIT_IO,
                error_code="SOURCE_ZIP_DECOMPRESSION_LIMIT_EXCEEDED",
            )
            cont_root = ET.fromstring(cont_bytes)
            opf_path: str | None = None
            for el in cont_root.iter():
                if el.tag.rsplit("}", 1)[-1] == "rootfile" and el.attrib.get("full-path"):
                    opf_path = unquote(el.attrib["full-path"]).lstrip("/")
                    break
            if not opf_path or opf_path not in names:
                raise cm.NWUError(cm.EXIT_IO, "INVALID_EPUB", f"EPUB OPF rootfile not found: {opf_path!r}")

            opf_dir = posixpath.dirname(opf_path)
            opf_bytes = cm.safe_zip_read(
                zf,
                opf_path,
                budget_state=budget_state,
                exit_code=cm.EXIT_IO,
                error_code="SOURCE_ZIP_DECOMPRESSION_LIMIT_EXCEEDED",
            )
            opf_root = ET.fromstring(opf_bytes)
            manifest: dict[str, tuple[str, str, set[str]]] = {}
            spine_items: list[tuple[str, str]] = []
            for el in opf_root.iter():
                local = el.tag.rsplit("}", 1)[-1]
                if local == "item" and el.attrib.get("id") and el.attrib.get("href"):
                    raw_href = unquote(el.attrib["href"].split("#", 1)[0]).lstrip("/")
                    href = posixpath.normpath(posixpath.join(opf_dir, raw_href)) if opf_dir else posixpath.normpath(raw_href)
                    href = href.lstrip("/")
                    props = set((el.attrib.get("properties") or "").split())
                    manifest[el.attrib["id"]] = (href, el.attrib.get("media-type", ""), props)
                elif local == "itemref":
                    idref = (el.attrib.get("idref") or "").strip()
                    if not idref:
                        raise cm.NWUError(cm.EXIT_IO, "EPUB_SPINE_MISSING_CHAPTER", "EPUB spine <itemref> missing idref attribute")
                    spine_items.append((idref, (el.attrib.get("linear") or "yes").strip().lower()))

            if not spine_items:
                raise cm.NWUError(cm.EXIT_IO, "EPUB_SPINE_MISSING_CHAPTER", "EPUB OPF spine is empty")

            paragraphs: list[str] = []
            for sid, linear in spine_items:
                if sid not in manifest:
                    raise cm.NWUError(cm.EXIT_IO, "EPUB_SPINE_MISSING_CHAPTER", f"EPUB spine itemref {sid!r} missing from manifest")
                href, mtype, props = manifest[sid]
                if href not in names:
                    raise cm.NWUError(
                        cm.EXIT_IO,
                        "EPUB_SPINE_MISSING_CHAPTER",
                        f"EPUB spine chapter missing in archive: {href!r} (idref={sid!r})",
                    )
                mtype_l = mtype.strip().lower()
                mime_base = mtype_l.split(";", 1)[0].strip()
                is_html = (
                    mime_base in {"application/xhtml+xml", "text/html", "application/x-dtbook+xml"}
                    if mime_base
                    else href.lower().endswith((".xhtml", ".html", ".htm"))
                )
                if not is_html:
                    raise cm.NWUError(
                        cm.EXIT_IO,
                        "EPUB_UNSUPPORTED_SPINE_ITEM",
                        f"EPUB spine item {href!r} ({mtype!r}) is not HTML/XHTML",
                    )
                parser = _XHTMLParagraphExtractor()
                html_bytes = cm.safe_zip_read(
                    zf,
                    href,
                    budget_state=budget_state,
                    exit_code=cm.EXIT_IO,
                    error_code="SOURCE_ZIP_DECOMPRESSION_LIMIT_EXCEEDED",
                )
                html_text = html_bytes.decode("utf-8", errors="strict")
                parser.feed(html_text)
                ch_paras = parser.finish()
                if not ch_paras and linear != "no" and "nav" not in props:
                    raise cm.NWUError(
                        cm.EXIT_IO,
                        "EPUB_EMPTY_SPINE_CHAPTER",
                        f"EPUB spine chapter {href!r} yielded zero extractable text (possibly image-only/scanned)",
                    )
                paragraphs.extend(ch_paras)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, RuntimeError, ET.ParseError, UnicodeDecodeError) as exc:
        raise cm.NWUError(cm.EXIT_IO, "INVALID_EPUB", f"Invalid EPUB archive: {exc}") from exc
    return paragraphs


def cmd_convert_source(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Convert raw source (.epub, .docx, .md, .txt) losslessly to UTF-8 LF .txt via stdlib only."""
    inp_path = cm.check_input_path(args.input, workspace)
    if not inp_path.is_file():
        raise cm.NWUError(cm.EXIT_IO, "SOURCE_FILE_NOT_FOUND", f"Input file not found: {inp_path}")

    fmt = str(getattr(args, "format", "auto") or "auto").lower()
    if fmt == "auto":
        ext = inp_path.suffix.lower().lstrip(".")
        fmt = ext if ext in {"epub", "docx", "md", "txt"} else ext
    if fmt not in {"epub", "docx", "md", "txt"}:
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "UNSUPPORTED_SOURCE_FORMAT",
            f"Unsupported format {fmt!r} for convert-source (supported: epub, docx, md, txt; use markitdown-mcp for PDF)",
            {"format": fmt},
        )

    out_path = cm.check_output_path(args.out, workspace, workspace, input_paths=[inp_path])
    # Strict containment: allow ONLY novels/<novel_id>/SOURCE/... or novels/<novel_id>/batches/<batch_id>/staging/...
    ws_real = cm.resolve_real(workspace)
    rel_out = out_path.relative_to(ws_real)
    parts = rel_out.parts
    in_source = len(parts) >= 4 and parts[0] == "novels" and parts[1] != "_template" and parts[2] == "SOURCE"
    in_staging = len(parts) >= 6 and parts[0] == "novels" and parts[1] != "_template" and parts[2] == "batches" and parts[4] == "staging"
    if not (in_source or in_staging):
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "PATH_CONTAINMENT_VIOLATION",
            f"convert-source --out must target novels/<novel_id>/SOURCE/... or novels/<novel_id>/batches/<batch_id>/staging/...; got {rel_out.as_posix()}",
        )
    cm.validate_identifier(parts[1], "--out novel_id")
    out_novel_id = parts[1]
    try:
        rel_in = inp_path.relative_to(ws_real)
    except ValueError:
        rel_in = None
    if rel_in is not None and len(rel_in.parts) >= 2 and rel_in.parts[0] == "novels" and rel_in.parts[1] != out_novel_id:
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "CROSS_NOVEL_INPUT_FORBIDDEN",
            f"convert-source cannot convert input from novel {rel_in.parts[1]!r} into {out_novel_id!r}",
        )
    if not (ws_real / "novels" / out_novel_id / "NOVEL_PROFILE.json").is_file():
        raise cm.NWUError(
            cm.EXIT_GATE_BLOCKED,
            "NOVEL_NOT_INITIALIZED",
            f"Novel {out_novel_id!r} is not initialized; run 'batch.py init-novel --novel {out_novel_id}' before convert-source.",
        )
    if in_staging:
        cm.validate_identifier(parts[3], "--out batch_id")
    is_immutable_dest = in_source and parts[3].lower() in {"original", "witnesses"}
    if is_immutable_dest and out_path.exists():
        raise cm.NWUError(cm.EXIT_CONFLICT, "FORBIDDEN_SOURCE_WRITE", f"Refusing to overwrite existing immutable source file: {out_path}")
    if out_path.name.lower() in (cm.CANONICAL_NOVEL_FILES | cm.CANONICAL_BATCH_FILES):
        raise cm.NWUError(cm.EXIT_CONFLICT, "FORBIDDEN_CANONICAL_OVERWRITE", f"Refusing to overwrite canonical file: {out_path}")

    raw_bytes = cm.read_bytes_strict(inp_path)
    if not raw_bytes:
        raise cm.NWUError(cm.EXIT_IO, "EMPTY_SOURCE_FILE", f"Input file is empty: {inp_path}")

    if fmt == "epub":
        paragraphs = _extract_epub_paragraphs(raw_bytes)
        out_text = ("\n\n".join(paragraphs) + "\n") if paragraphs else ""
    elif fmt == "docx":
        paragraphs = _extract_docx_paragraphs(raw_bytes)
        out_text = ("\n\n".join(paragraphs) + "\n") if paragraphs else ""
    else:
        decoded: str | None = None
        for enc in ("utf-8-sig", "gb18030"):
            try:
                cand = raw_bytes.decode(enc, errors="strict")
                if "\ufffd" not in cand:
                    decoded = cand
                    break
            except UnicodeDecodeError:
                continue
        if decoded is None:
            raise cm.NWUError(cm.EXIT_IO, "SOURCE_DECODE_ERROR", f"Unable to decode {inp_path} losslessly as UTF-8 or GB18030")
        norm_lines = decoded.replace("\r\n", "\n").replace("\r", "\n").splitlines()
        out_text = ("\n".join(norm_lines) + "\n") if norm_lines else ""

    if not out_text.strip():
        raise cm.NWUError(cm.EXIT_IO, "EMPTY_CONVERTED_OUTPUT", f"Converted output from {inp_path} is empty")

    out_bytes = out_text.encode("utf-8")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if is_immutable_dest:
        novel_dir = ws_real / "novels" / out_novel_id
        lock_ctx = cm.novel_commit_lock(novel_dir) if novel_dir.is_dir() else contextlib.nullcontext()
        expected_sha = cm.sha256_bytes(out_bytes)
        with lock_ctx:
            tmp_path = out_path.parent / f".tmp_{out_path.name}_{os.getpid()}_{uuid.uuid4().hex[:8]}"
            try:
                with open(tmp_path, "wb") as fh:
                    fh.write(out_bytes)
                    fh.flush()
                    os.fsync(fh.fileno())
                try:
                    os.link(tmp_path, out_path)
                    cm._fsync_dir(out_path.parent)
                except FileExistsError as exc:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "FORBIDDEN_SOURCE_WRITE",
                        f"Refusing to overwrite existing immutable source file: {out_path}",
                    ) from exc
            finally:
                with contextlib.suppress(FileNotFoundError):
                    tmp_path.unlink()
            out_sha = cm.sha256_file(out_path)
            if out_sha != expected_sha:
                raise cm.NWUError(cm.EXIT_IO, "READBACK_SHA_MISMATCH", f"Readback SHA mismatch for {out_path}")
    else:
        out_sha = cm.atomic_write_bytes(out_path, out_bytes, verify_readback=True)
    return {
        "status": "OK",
        "operation": "batch.convert-source",
        "input_path": str(inp_path),
        "input_format": fmt,
        "input_sha256": cm.sha256_bytes(raw_bytes),
        "output_path": str(out_path),
        "output_sha256": out_sha,
        "output_bytes": len(out_bytes),
        "line_count": len(out_text.splitlines()),
    }


def cmd_check_source(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)
    source_path = cm.check_input_path(args.source, workspace, novel_id=novel_id)

    with cm.novel_commit_lock(novel_dir) as recovered:
        _require_batch_dir_inside_lock(batch_dir)
        raw_bytes = cm.read_bytes_strict(source_path)
        if not raw_bytes:
            raise cm.NWUError(cm.EXIT_IO, "EMPTY_SOURCE_FILE", f"Source file is empty: {source_path}")
        profile = cm.load_novel_profile(workspace, novel_dir)
        ab_doc = cm.load_active_batches(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        if (
            bs_doc.get("stage") == "CLOSED"
            or bs_doc.get("current_gate") in {"CLOSED", "ABANDONED"}
            or _find_active_slot(ab_doc, batch_id)[0] is None
        ):
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "BATCH_NOT_ACTIVE",
                f"Batch {batch_id} is closed, abandoned, or not active in ACTIVE_BATCHES.json",
            )
        if bs_doc.get("raw0_sha") is not None:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "SOURCE_IMMUTABLE_AFTER_RAW0",
                f"Cannot run check-source after RAW0.txt is already bound for batch {batch_id}",
            )
        cm_rows = cm.read_chapter_map(novel_dir)

        encoding = (args.source_encoding or profile.get("source_encoding", "utf-8")).lower()
        if encoding not in {"utf-8", "utf8", "gb18030"}:
            raise cm.NWUError(cm.EXIT_USAGE, "UNSUPPORTED_ENCODING", f"Unsupported source encoding: {encoding}")

        # Lossless decode check -> exit 6 on any decode error or U+FFFD
        try:
            decoded_text = raw_bytes.decode(encoding, errors="strict")
        except UnicodeDecodeError as exc:
            raise cm.NWUError(
                cm.EXIT_IO,
                "SOURCE_DECODE_ERROR",
                f"Failed lossless decode with {encoding} on {source_path}: {exc}",
            ) from exc
        if "\ufffd" in decoded_text:
            raise cm.NWUError(cm.EXIT_IO, "SOURCE_REPLACEMENT_CHAR", f"Lossless check failed: U+FFFD present in {source_path}")
        if encoding == "gb18030":
            # Verify round-trip losslessness
            try:
                if decoded_text.encode("gb18030", errors="strict") != raw_bytes:
                    raise cm.NWUError(cm.EXIT_IO, "GB18030_ROUNDTRIP_LOSS", "GB18030 round-trip mismatch")
            except UnicodeEncodeError as exc:
                raise cm.NWUError(cm.EXIT_IO, "GB18030_ROUNDTRIP_LOSS", f"GB18030 re-encode failed: {exc}") from exc

        utf8_bytes = decoded_text.encode("utf-8")
        format_issues = _check_profile_format(decoded_text, profile)
        if decoded_text.startswith("\ufeff"):
            format_issues.append("UTF8_BOM_FORBIDDEN")
        slices = cm.parse_chapters_from_bytes(utf8_bytes, profile, mode="source")

        # Check duplicate chapter headings
        slices_by_ch: dict[int, cm.ChapterSlice] = {}
        dup_chapters: list[int] = []
        for sl in slices:
            if sl.chapter_num in slices_by_ch:
                dup_chapters.append(sl.chapter_num)
            else:
                slices_by_ch[sl.chapter_num] = sl

        edition_id = bs_doc["edition_id"]
        existing_cm_by_ch = {
            int(r["canonical_chapter"]): r
            for r in cm_rows
            if r["edition_id"].casefold() == edition_id.casefold()
        }

        # Preserve previously CEO-excluded chapters unless restored with non-BODY_MISSING body; merge new CEO exclude receipt
        prior_excluded: set[int] = {
            int(k) for k, v in bs_doc.get("chapters", {}).items()
            if k.isdigit() and v.get("state") == "excluded"
        }
        excluded_chapters: set[int] = set(prior_excluded)
        if args.ceo_exclude_receipt:
            ex_path = cm.check_input_path(args.ceo_exclude_receipt, workspace, novel_id=novel_id)
            ex_doc = cm.read_json_file(ex_path)
            if not isinstance(ex_doc, dict) or ex_doc.get("ceo_approved") is not True:
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "INVALID_EXCLUDE_RECEIPT", "CEO exclude receipt requires ceo_approved=true")
            if str(ex_doc.get("novel_id", "")).casefold() != novel_id.casefold():
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "INVALID_EXCLUDE_RECEIPT", "Exclude receipt novel_id mismatch")
            if str(ex_doc.get("batch_id", "")).casefold() != batch_id.casefold():
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "INVALID_EXCLUDE_RECEIPT", "Exclude receipt batch_id mismatch")
            if str(ex_doc.get("edition_id", edition_id)).casefold() != edition_id.casefold():
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "INVALID_EXCLUDE_RECEIPT", "Exclude receipt edition_id mismatch")
            raw_excl = ex_doc.get("excluded_chapters", [])
            if not isinstance(raw_excl, list) or not all(isinstance(c, int) and not isinstance(c, bool) for c in raw_excl):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_EXCLUDE_RECEIPT", "excluded_chapters must be list of ints")
            excluded_chapters.update(raw_excl)

        rng_start = bs_doc["reserved_range"]["start"]
        rng_end = bs_doc["reserved_range"]["end"]
        reserved_chapters = list(range(rng_start, rng_end + 1))

        # Classify every chapter in reserved_range
        classifications: dict[int, dict[str, Any]] = {}
        body_missing_active: list[int] = []
        title_only_chapters: list[int] = []
        for ch in reserved_chapters:
            sl = slices_by_ch.get(ch)
            existing_row = existing_cm_by_ch.get(ch)
            if sl is None:
                status = "BODY_MISSING"
                title = existing_row["title"] if existing_row else f"Chapter {ch}"
            else:
                title = sl.heading_line
                body_stripped = sl.body_text.strip()
                if body_stripped:
                    if "[TITLE_ONLY]" in body_stripped and len(body_stripped) <= 32:
                        if existing_row and existing_row["status"] == "BODY_MISSING":
                            status = "BODY_MISSING"
                        else:
                            status = "TITLE_ONLY"
                    else:
                        status = "NORMAL"
                else:
                    if existing_row and existing_row["status"] == "TITLE_ONLY":
                        status = "TITLE_ONLY"
                    else:
                        status = "BODY_MISSING"

            # If a previously excluded chapter now has a restored NORMAL body and is not excluded in current receipt, restore it
            if ch in prior_excluded and status == "NORMAL" and not args.ceo_exclude_receipt:
                excluded_chapters.discard(ch)

            classifications[ch] = {"canonical_chapter": ch, "title": title, "status": status}
            if status == "TITLE_ONLY":
                title_only_chapters.append(ch)
            if status == "BODY_MISSING" and ch not in excluded_chapters:
                body_missing_active.append(ch)

        # Update active_chapters / releasable_chapters in BATCH_STATE consistently with chapter states
        new_active = [ch for ch in reserved_chapters if ch not in excluded_chapters]
        new_releasable = [
            ch for ch in bs_doc["releasable_chapters"]
            if ch in new_active and ch not in set(bs_doc["chapters_hold"])
        ]
        for ch in new_active:
            if ch not in set(bs_doc["chapters_hold"]) and ch not in new_releasable:
                new_releasable.append(ch)
        new_releasable = sorted(set(new_releasable))

        new_bs = copy.deepcopy(bs_doc)
        new_bs["active_chapters"] = new_active
        new_bs["releasable_chapters"] = new_releasable
        for ch in reserved_chapters:
            ch_key = str(ch)
            if ch in excluded_chapters:
                new_bs["chapters"][ch_key] = {
                    "state": "excluded",
                    "input_sha256": None,
                    "reviewed_authority_version": new_bs["chapters"].get(ch_key, {}).get("reviewed_authority_version", new_bs["authority_version"]),
                    "hold_receipt_ref": None,
                }
            elif ch_key not in new_bs["chapters"] or new_bs["chapters"][ch_key].get("state") == "excluded":
                new_bs["chapters"][ch_key] = {
                    "state": "pending",
                    "input_sha256": None,
                    "reviewed_authority_version": new_bs["authority_version"],
                    "hold_receipt_ref": None,
                }

        # Emit staged chapter_map_delta.jsonl (never mutates canonical CHAPTER_MAP.csv directly!)
        staged_delta_path: Path | None = None
        if args.build_map:
            staged_delta_path = cm.check_output_path(
                batch_dir / "staging" / "chapter_map_delta.jsonl",
                batch_dir / "staging",
                workspace,
                novel_id=novel_id,
                input_paths=[source_path],
            )
            delta_records: list[dict[str, Any]] = []
            for idx_pos, ch in enumerate(reserved_chapters, 1):
                cinfo = classifications[ch]
                existing_row = existing_cm_by_ch.get(ch)
                row_data = {
                    "canonical_chapter": str(ch),
                    "physical_index": existing_row["physical_index"] if existing_row else str(ch),
                    "logical_index": existing_row["logical_index"] if existing_row else str(ch),
                    "publish_index": existing_row["publish_index"] if existing_row else str(ch),
                    "edition_id": edition_id,
                    "title": cinfo["title"],
                    "status": cinfo["status"],
                    "posted": existing_row["posted"] if existing_row else "false",
                    "posted_reader_relpath": existing_row["posted_reader_relpath"] if existing_row else "",
                    "chapter_byte_sha256": existing_row["chapter_byte_sha256"] if existing_row else "",
                    "notes": "Excluded by CEO receipt" if ch in excluded_chapters else (existing_row["notes"] if existing_row else ""),
                }
                delta_records.append(
                    {
                        "target": "CHAPTER_MAP.csv",
                        "op": "upsert",
                        "key": {"edition_id": edition_id, "canonical_chapter": ch},
                        "expected_before": copy.deepcopy(existing_row) if existing_row else None,
                        "row": row_data,
                    }
                )
            cm.atomic_write_bytes(staged_delta_path, cm.dump_jsonl_bytes(delta_records))

        # Gate W1->W2 decision
        gate_errors: list[str] = list(format_issues)
        parsed_nums = [sl.chapter_num for sl in slices]
        if parsed_nums != sorted(parsed_nums):
            gate_errors.append(f"SOURCE_CHAPTER_ORDER_MISMATCH:{parsed_nums}")
        extra_chapters = sorted(set(slices_by_ch.keys()) - set(reserved_chapters))
        if extra_chapters:
            gate_errors.append(f"EXTRA_CHAPTERS_OUTSIDE_RANGE:{extra_chapters}")
        if dup_chapters:
            gate_errors.append(f"DUPLICATE_CHAPTER_HEADINGS:{sorted(set(dup_chapters))}")
        if body_missing_active:
            gate_errors.append(f"BODY_MISSING_IN_ACTIVE_CHAPTERS:{body_missing_active}")

        # Persist SOURCE_CLEAN.txt (when --build-map) & BATCH_STATE updates ONLY when Gate W1->W2 passes
        source_sha = cm.sha256_bytes(utf8_bytes)
        if not gate_errors:
            tx_targets: list[tuple[Path, bytes | None]] = []
            clean_out_path = batch_dir / "SOURCE_CLEAN.txt"
            if args.build_map or cm.paths_equal(source_path, clean_out_path):
                if args.build_map and (not clean_out_path.is_file() or cm.read_bytes_strict(clean_out_path) != utf8_bytes):
                    cm.check_output_path(clean_out_path, batch_dir, workspace, novel_id=novel_id)
                    tx_targets.append((clean_out_path, utf8_bytes))
                new_bs["source_clean_sha"] = source_sha
                new_bs["current_gate"] = "W1_PASSED"
            if new_bs != bs_doc:
                new_bs["updated_at"] = cm.utc_now_iso()
                bs_errs = vs.validate_json_schema(new_bs, vs.load_schema(cm.schemas_dir(workspace), "BATCH_STATE.schema.json"))
                bs_errs.extend(vs.validate_batch_state_invariants(new_bs))
                if bs_errs:
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_BATCH_STATE", bs_errs[0], {"errors": bs_errs})
                tx_targets.append((batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)))
            if tx_targets:
                cm.execute_write_ahead_transaction(
                    novel_dir,
                    batch_dir / "history",
                    operation="batch.check-source",
                    batch_id=batch_id,
                    targets=tx_targets,
                )

        if gate_errors:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "W1_SOURCE_GATE_BLOCKED",
                f"Gate W1->W2 failed: {gate_errors[0]}",
                {
                    "errors": gate_errors,
                    "body_missing_active": body_missing_active,
                    "title_only_chapters": title_only_chapters,
                    "staged_delta_path": str(staged_delta_path) if staged_delta_path else None,
                },
            )

        return {
            "status": "PASS",
            "gate": "W1_TO_W2",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "edition_id": edition_id,
            "source_encoding": encoding,
            "utf8_sha256": source_sha,
            "active_chapters": new_active,
            "excluded_chapters": sorted(excluded_chapters),
            "title_only_chapters": title_only_chapters,
            "chapters_parsed": len(slices),
            "staged_delta_path": str(staged_delta_path) if staged_delta_path else None,
            "recovered_intents": recovered,
        }


# ---------------------------------------------------------------------------
# Subcommand 6: pending-terms
# ---------------------------------------------------------------------------

def cmd_pending_terms(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id)

    src_path = cm.check_input_path(args.source_clean, workspace, novel_id=novel_id)
    out_path = cm.check_output_path(
        args.out,
        batch_dir / "staging",
        workspace,
        novel_id=novel_id,
        input_paths=[src_path],
    )

    profile = cm.load_novel_profile(workspace, novel_dir)
    mg = cm.read_json_file(novel_dir / "MASTER_GLOSSARY.json")
    raw_src = cm.read_bytes_strict(src_path)
    if not raw_src.strip():
        raise cm.NWUError(cm.EXIT_IO, "EMPTY_SOURCE_CLEAN", f"Empty source-clean file: {src_path}")
    slices = cm.parse_chapters_from_bytes(raw_src, profile, mode="source")

    known_terms: set[str] = set()
    for t in mg.get("terms", []):
        if t.get("source"):
            known_terms.add(str(t["source"]).strip())
        for v in t.get("source_variants", []):
            known_terms.add(str(v).strip())

    # Mine recurring 2-4 char CJK sequences across chapters
    counts: collections.Counter[str] = collections.Counter()
    ch_map: dict[str, set[int]] = collections.defaultdict(set)
    cjk_run_re = re.compile(r"[\u4e00-\u9fff]{2,}")

    for sl in slices:
        text = sl.heading_line + "\n" + sl.body_text
        for run in cjk_run_re.findall(text):
            run_len = len(run)
            for n in (4, 3, 2):
                if run_len < n:
                    continue
                for i in range(run_len - n + 1):
                    gram = run[i:i + n]
                    if gram in known_terms or gram in _CJK_STOPWORDS:
                        continue
                    counts[gram] += 1
                    ch_map[gram].add(sl.chapter_num)

    # Filter recurring candidates (freq >= 2) and suppress substrings strictly dominated by a superstring with same count
    raw_cands = [(term, cnt) for term, cnt in counts.items() if cnt >= 2]
    raw_cands.sort(key=lambda x: (-x[1], -len(x[0]), x[0]))

    kept: list[dict[str, Any]] = []
    accepted_terms: list[tuple[str, int]] = []
    for term, cnt in raw_cands:
        if any(term in longer and l_cnt >= cnt for longer, l_cnt in accepted_terms):
            continue
        accepted_terms.append((term, cnt))
        kept.append(
            {
                "term_cn": term,
                "count": cnt,
                "chapters": sorted(ch_map[term]),
            }
        )
        if len(kept) >= 200:
            break

    # Check if latest approved previous Reader exists for continuity
    bs_cur = cm.load_batch_state(workspace, batch_dir)
    cur_start = int((bs_cur.get("reserved_range") or {}).get("start") or 0) or None
    prev_reader = _find_latest_approved_reader(novel_dir, batch_dir, edition_id=bs_cur.get("edition_id"), current_range_start=cur_start)
    prev_reader_rel = prev_reader.relative_to(novel_dir).as_posix() if prev_reader else None

    result = {
        "schema_version": 1,
        "novel_id": novel_id,
        "batch_id": batch_id,
        "source_clean_sha": cm.sha256_bytes(raw_src),
        "known_master_terms_count": len(known_terms),
        "previous_reader_ref": prev_reader_rel,
        "pending_candidates": kept,
        "generated_at": cm.utc_now_iso(),
    }
    out_sha = cm.atomic_write_json(out_path, result)
    return {
        "status": "OK",
        "out": str(out_path),
        "out_sha256": out_sha,
        "candidate_count": len(kept),
        "previous_reader_ref": prev_reader_rel,
    }


# ---------------------------------------------------------------------------
# Subcommand 7: slice-window
# ---------------------------------------------------------------------------

def cmd_slice_window(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id)

    out_dir = cm.check_output_path(
        args.out_dir,
        batch_dir / "staging",
        workspace,
        novel_id=novel_id,
        allow_dir_root=True,
    )
    if args.mode == "w4-blind-vi" and out_dir.exists():
        existing_entries = list(out_dir.iterdir())
        if existing_entries:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "BLIND_DIR_NOT_EMPTY",
                f"w4-blind-vi requires a fresh/empty staging directory to prevent SOURCE/RAW0 contamination: {out_dir}",
                {"existing_files": sorted(p.name for p in existing_entries)},
            )
    out_dir.mkdir(parents=True, exist_ok=True)

    chapters = cm.parse_chapter_selection(args.chapters)
    with cm.novel_commit_lock(novel_dir):
        _require_batch_dir_inside_lock(batch_dir)
        profile = cm.load_novel_profile(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        live_auth_ver = cm.get_live_authority_version(novel_dir)
        active_set = set(bs_doc["active_chapters"])
        outside = [ch for ch in chapters if ch not in active_set]
        if outside:
            raise cm.NWUError(cm.EXIT_CONFLICT, "CHAPTERS_OUTSIDE_ACTIVE", f"Requested chapters not in active_chapters: {outside}")

        def _slice_file(src_file: Path, mode_parse: str) -> bytes:
            raw = cm.read_bytes_strict(src_file)
            by_ch: dict[int, cm.ChapterSlice] = {}
            for s in cm.parse_chapters_from_bytes(raw, profile, mode=mode_parse):
                if s.chapter_num in by_ch:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "DUPLICATE_CHAPTER_HEADING",
                        f"Duplicate chapter heading {s.chapter_num} in {src_file.name}",
                    )
                by_ch[s.chapter_num] = s
            missing = [ch for ch in chapters if ch not in by_ch]
            if missing:
                raise cm.NWUError(cm.EXIT_IO, "MISSING_CHAPTERS_IN_FILE", f"Chapters {missing} missing from {src_file.name}")
            return b"".join(by_ch[ch].raw_bytes for ch in chapters)

        emitted: dict[str, dict[str, Any]] = {}
        total_bytes = 0
        total_cjk = 0
        slice_inputs: list[Path] = [
            batch_dir / "SOURCE_CLEAN.txt",
            batch_dir / "RAW0.txt",
            batch_dir / "Reader_CURRENT.txt",
            batch_dir / "BATCH_GLOSSARY.json",
            novel_dir / "MASTER_GLOSSARY.json",
            novel_dir / "NEGATIVE_KEEP.jsonl",
        ]

        def _emit(name: str, data: bytes) -> None:
            nonlocal total_bytes, total_cjk
            fp = cm.check_output_path(
                out_dir / name,
                batch_dir / "staging",
                workspace,
                novel_id=novel_id,
                input_paths=slice_inputs,
            )
            sha = cm.atomic_write_bytes(fp, data)
            emitted[name] = {"sha256": sha, "bytes": len(data)}
            total_bytes += len(data)
            with contextlib.suppress(UnicodeDecodeError):
                total_cjk += len(cm.CJK_RE.findall(data.decode("utf-8")))

        mode = args.mode
        if mode == "w2-source":
            src_bytes = _slice_file(batch_dir / "SOURCE_CLEAN.txt", "source")
            src_text = src_bytes.decode("utf-8")
            _emit("SOURCE_CLEAN_slice.txt", src_bytes)

            mg = cm.read_json_file(novel_dir / "MASTER_GLOSSARY.json")
            sliced_terms = [
                t for t in mg.get("terms", [])
                if t.get("scope") == "global"
                or (t.get("source") and t["source"] in src_text)
                or any(v in src_text for v in t.get("source_variants", []))
            ]
            mg_slice = {
                "schema_version": mg.get("schema_version", 1),
                "novel_id": novel_id,
                "updated_at": mg.get("updated_at"),
                "terms": sliced_terms,
            }
            _emit("MASTER_GLOSSARY_slice.json", cm.dump_json_bytes(mg_slice))

            # Optional latest approved previous Reader excerpt (excluding HOLD chapters)
            cur_start = int((bs_doc.get("reserved_range") or {}).get("start") or 0) or None
            prev_reader = _find_latest_approved_reader(novel_dir, batch_dir, edition_id=bs_doc.get("edition_id"), current_range_start=cur_start)
            excerpt = b""
            if prev_reader is not None:
                prev_raw = cm.read_bytes_strict(prev_reader)
                prev_bs_path = prev_reader.parent / "BATCH_STATE.json"
                prev_hold: set[int] = set()
                if prev_bs_path.is_file():
                    try:
                        prev_bs = cm.strict_json_loads(prev_bs_path.read_bytes().decode("utf-8"))
                        prev_hold = set(prev_bs.get("chapters_hold", [])) | {
                            int(k) for k, v in (prev_bs.get("chapters") or {}).items()
                            if k.isdigit() and v.get("state") == "hold"
                        }
                    except Exception:
                        prev_hold = set()
                if prev_hold:
                    prev_slices = cm.parse_chapters_from_bytes(prev_raw, profile, mode="reader")
                    filtered = b"".join(sl.raw_bytes for sl in prev_slices if sl.chapter_num not in prev_hold)
                    prev_text = filtered.decode("utf-8", errors="strict")
                else:
                    prev_text = cm.read_utf8_strict(prev_reader)
                excerpt = "\n".join(prev_text.splitlines()[-80:]).encode("utf-8")
            _emit("PREVIOUS_READER_excerpt.txt", excerpt)

        elif mode == "w4-semantic":
            src_bytes = _slice_file(batch_dir / "SOURCE_CLEAN.txt", "source")
            raw0_bytes = _slice_file(batch_dir / "RAW0.txt", "reader")
            reader_bytes = _slice_file(batch_dir / "Reader_CURRENT.txt", "reader")
            src_text = src_bytes.decode("utf-8")

            _emit("SOURCE_CLEAN_slice.txt", src_bytes)
            _emit("RAW0_slice.txt", raw0_bytes)
            _emit("Reader_CURRENT_slice.txt", reader_bytes)

            bg_path = batch_dir / "BATCH_GLOSSARY.json"
            bg = cm.read_json_file(bg_path)
            mg_path = novel_dir / "MASTER_GLOSSARY.json"
            bg_terms: list[dict[str, Any]] = []
            seen_master_variants: set[str] = set()
            if mg_path.is_file():
                mg_doc = cm.read_json_file(mg_path)
                for mterm in (mg_doc.get("terms") or []) if isinstance(mg_doc, dict) else []:
                    if not isinstance(mterm, dict):
                        continue
                    variants: list[str] = []
                    for cand in (mterm.get("source"), *(mterm.get("source_variants") or [])):
                        if isinstance(cand, str):
                            cand_s = cand.strip()
                            if cand_s and cand_s not in variants:
                                variants.append(cand_s)
                    if not variants:
                        continue
                    seen_master_variants.update(variants)
                    if mterm.get("decision_status") in {"deprecated", "branch_c_watchlist"}:
                        continue
                    target_val = mterm.get("target")
                    if not isinstance(target_val, str) or not target_val.strip():
                        continue
                    if any(v in src_text for v in variants):
                        bg_terms.append({"source": "|".join(variants), "target": target_val})
            for t in bg.get("terms", []) if isinstance(bg, dict) else []:
                if not isinstance(t, dict):
                    continue
                parts = [p for p in str(t.get("source", "")).split("|") if p]
                if not parts or any(p in seen_master_variants for p in parts):
                    continue
                if any(part in src_text for part in parts):
                    bg_terms.append(t)
            bg_slice = {
                "name": bg["name"],
                "source_lang": bg["source_lang"],
                "target_lang": bg["target_lang"],
                "terms": bg_terms,
            }
            _emit("BATCH_GLOSSARY_slice.json", cm.dump_json_bytes(bg_slice))

            ch_set = set(chapters)
            nk_all = cm.read_negative_keep(workspace, novel_dir)
            nk_slice = [
                r for r in nk_all
                if r["chapter_id"] in ch_set or r["scope"] in {"batch", "global"}
            ]
            _emit("NEGATIVE_KEEP_slice.jsonl", cm.dump_jsonl_bytes(nk_slice))

        else:  # w4-blind-vi
            # Strictly ONLY Reader_CURRENT slice (withholds SOURCE, RAW0, glossary, negative_keep!)
            reader_bytes = _slice_file(batch_dir / "Reader_CURRENT.txt", "reader")
            _emit("Reader_CURRENT_slice.txt", reader_bytes)

        manifest = {
            "schema_version": 1,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "mode": mode,
            "authority_version": live_auth_ver,
            "chapters": chapters,
            "total_bytes": total_bytes,
            "cjk_char_count": total_cjk,
            "files": emitted,
            "generated_at": cm.utc_now_iso(),
        }
        manifest_path = cm.check_output_path(
            out_dir / "slice_manifest.json",
            batch_dir / "staging",
            workspace,
            novel_id=novel_id,
            input_paths=slice_inputs,
        )
        manifest_sha = cm.atomic_write_json(manifest_path, manifest)
        if mode == "w4-blind-vi":
            actual_names = {p.name for p in out_dir.iterdir()}
            expected_blind = {"Reader_CURRENT_slice.txt", "slice_manifest.json"}
            if actual_names != expected_blind:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "BLIND_DIR_CONTAMINATED",
                    f"w4-blind-vi output directory contains unexpected files: {sorted(actual_names - expected_blind)}",
                )
        return {
            "status": "OK",
            "mode": mode,
            "authority_version": live_auth_ver,
            "chapters": chapters,
            "out_dir": str(out_dir),
            "manifest_sha256": manifest_sha,
            "files": emitted,
            "total_bytes": total_bytes,
            "cjk_char_count": total_cjk,
        }


# ---------------------------------------------------------------------------
# Subcommand 8: diff-master
# ---------------------------------------------------------------------------

def _load_chapter_texts_for_diff(batch_dir: Path, profile: dict[str, Any]) -> dict[int, str]:
    """Gather per-chapter combined text from SOURCE_CLEAN, RAW0, Reader_CURRENT for scanning additions."""
    texts: dict[int, list[str]] = collections.defaultdict(list)
    for fname, mode in (("SOURCE_CLEAN.txt", "source"), ("RAW0.txt", "reader"), ("Reader_CURRENT.txt", "reader")):
        fp = batch_dir / fname
        if fp.is_file():
            raw = cm.read_bytes_strict(fp)
            for sl in cm.parse_chapters_from_bytes(raw, profile, mode=mode):
                texts[sl.chapter_num].append(sl.heading_line + "\n" + sl.body_text)
    return {ch: "\n".join(parts) for ch, parts in texts.items()}


def _delta_affects_chapter(
    delta: dict[str, Any],
    ch: int,
    edition_id: str,
    batch_id: str,
    snapshot: dict[str, Any],
    chapter_text: str,
) -> tuple[bool, list[str]]:
    """Determine if a committed Tier-2 delta affects chapter `ch` via old links OR new additions."""
    reasons: list[str] = []
    for change in delta.get("changes", []):
        target_file = change.get("target")
        if target_file == "MASTER_GLOSSARY.json":
            op = change.get("op")
            before_term = change.get("before") or {}
            after_term = change.get("after") or {}
            # Links (edits/deletions AND newly added links): scope occurrences_by_batch strictly to this batch_id across before, after, and snapshot!
            linked_occ = set((before_term.get("occurrences_by_batch") or {}).get(batch_id) or [])
            linked_occ.update((after_term.get("occurrences_by_batch") or {}).get(batch_id) or [])
            mkey = change.get("merge_key")
            snap_term = snapshot.get("master_glossary_index", {}).get(mkey, {}) if mkey else {}
            linked_occ.update((snap_term.get("occurrences_by_batch") or {}).get(batch_id) or [])
            if ch in linked_occ:
                reasons.append(f"glossary_batch_link:{mkey}")
                continue
            # Also scan BOTH old and newly added source/variants/target against chapter text
            tokens: set[str] = set()
            for obj in (before_term, after_term):
                if obj.get("source"):
                    tokens.add(str(obj["source"]))
                for v in obj.get("source_variants") or []:
                    tokens.add(str(v))
                if obj.get("target"):
                    tokens.add(str(obj["target"]))
            if chapter_text and any(tok and tok in chapter_text for tok in tokens):
                reasons.append(f"glossary_text_match:{op}:{mkey}")

        elif target_file == "NEGATIVE_KEEP.jsonl":
            before_nk = change.get("before") or {}
            after_nk = change.get("after") or {}
            for obj in (before_nk, after_nk):
                if not obj:
                    continue
                if obj.get("chapter_id") == ch:
                    reasons.append(f"negative_keep_chapter:{obj.get('keep_id')}")
                    break
                if obj.get("scope") in {"batch", "global"}:
                    src_ex = obj.get("source_exact", "")
                    if not chapter_text or (src_ex and src_ex in chapter_text):
                        reasons.append(f"negative_keep_global:{obj.get('keep_id')}")
                        break

        elif target_file == "CHAPTER_MAP.csv":
            key_ed = str(change.get("edition_id") or (change.get("after") or change.get("before") or {}).get("edition_id", ""))
            key_ch = change.get("canonical_chapter")
            if key_ch is None:
                raw_ch = (change.get("after") or change.get("before") or {}).get("canonical_chapter")
                key_ch = int(raw_ch) if raw_ch is not None and str(raw_ch).isdigit() else None
            if key_ed.casefold() == edition_id.casefold() and key_ch == ch:
                reasons.append(f"chapter_map_key:{edition_id}:{ch}")

        elif target_file == "ISSUES_AND_LESSONS.csv":
            # Only stale if explicitly linked to this chapter or batch
            linked_chs = change.get("affected_chapters") or []
            if ch in linked_chs:
                reasons.append(f"issue_linked:{change.get('issue_id')}")

        elif target_file in {"CANON_STYLE.md", "DOMAIN_ERRORS_AND_LORE.md"}:
            # Rule additions/edits: if explicit scan_tokens provided, scan chapter text; else conservative stale if global
            scan_tokens = change.get("scan_tokens") or []
            if scan_tokens:
                if chapter_text and any(tok in chapter_text for tok in scan_tokens):
                    reasons.append(f"{target_file}:token_match:{change.get('rule_id')}")
            else:
                reasons.append(f"{target_file}:rule_change:{change.get('rule_id') or 'full'}")

        elif target_file == "NOVEL_PROFILE.json":
            # Profile parser/format/export change affects all releasable chapters unless explicitly scoped
            reasons.append("novel_profile_changed")

    return (len(reasons) > 0), reasons


def cmd_diff_master(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)

    with cm.novel_commit_lock(novel_dir) as recovered:
        _require_batch_dir_inside_lock(batch_dir)
        profile = cm.load_novel_profile(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        snap_path = batch_dir / "deliveries" / "authority_snapshot_at_start.json"
        if not snap_path.is_file():
            raise cm.NWUError(
                cm.EXIT_IO,
                "MISSING_AUTHORITY_SNAPSHOT",
                f"Missing authority_snapshot_at_start.json for batch {batch_id}",
            )
        snapshot = cm.read_json_file(snap_path)
        live_auth_ver = cm.get_live_authority_version(novel_dir)

        # Load committed Tier-2 delta records from novels/<id>/history/deltas/ (fail closed on corrupt JSON!)
        deltas_dir = novel_dir / "history" / "deltas"
        committed_deltas: list[dict[str, Any]] = []
        if deltas_dir.is_dir():
            for fp in sorted(deltas_dir.glob("*.json")):
                try:
                    d = cm.strict_json_loads(fp.read_bytes().decode("utf-8", errors="strict"))
                except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    raise cm.NWUError(cm.EXIT_USAGE, "CORRUPT_DELTA_RECORD", f"Cannot parse Tier-2 delta {fp}: {exc}") from exc
                if not isinstance(d, dict) or not cm.is_strict_int(d.get("authority_version")) or d["authority_version"] < 1:
                    raise cm.NWUError(cm.EXIT_USAGE, "CORRUPT_DELTA_RECORD", f"Invalid Tier-2 delta structure in {fp}")
                committed_deltas.append(d)
        committed_deltas.sort(key=lambda d: d["authority_version"])
        available_versions = {int(d["authority_version"]) for d in committed_deltas}

        chapter_texts = _load_chapter_texts_for_diff(batch_dir, profile)
        edition_id = bs_doc["edition_id"]

        new_bs = copy.deepcopy(bs_doc)
        marked_stale: dict[int, list[str]] = {}
        advanced_unaffected: list[int] = []

        for ch in bs_doc["releasable_chapters"]:
            ch_key = str(ch)
            ch_entry = new_bs["chapters"][ch_key]
            rev_ver = ch_entry["reviewed_authority_version"]

            if rev_ver < live_auth_ver:
                missing_vers = [v for v in range(rev_ver + 1, live_auth_ver + 1) if v not in available_versions]
                if missing_vers:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "MISSING_DELTA_VERSION_GAP",
                        f"Missing Tier-2 delta record(s) {missing_vers} between authority_version {rev_ver} and {live_auth_ver}",
                        {"chapter_id": ch, "missing_versions": missing_vers},
                    )

            # Inspect ONLY deltas strictly within (chapter.reviewed_authority_version, live_authority_version]
            window_deltas = [
                d for d in committed_deltas
                if rev_ver < d["authority_version"] <= live_auth_ver
            ]
            hit_reasons: list[str] = []
            ch_text = chapter_texts.get(ch, "")
            for delta in window_deltas:
                affected, reasons = _delta_affects_chapter(delta, ch, edition_id, batch_id, snapshot, ch_text)
                if affected:
                    hit_reasons.extend(reasons)

            if hit_reasons:
                ch_entry["state"] = "stale"
                marked_stale[ch] = hit_reasons
            else:
                if ch_entry["state"] != "stale" and rev_ver < live_auth_ver:
                    ch_entry["reviewed_authority_version"] = live_auth_ver
                    advanced_unaffected.append(ch)

        new_bs["authority_version"] = live_auth_ver
        new_bs["last_diffed_authority_version"] = live_auth_ver
        new_bs["updated_at"] = cm.utc_now_iso()

        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            batch_dir / "history",
            operation="batch.diff-master",
            batch_id=batch_id,
            targets=[(batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs))],
        )

        return {
            "status": "OK",
            "operation": "batch.diff-master",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "live_authority_version": live_auth_ver,
            "marked_stale": {str(k): v for k, v in sorted(marked_stale.items())},
            "advanced_unaffected": sorted(advanced_unaffected),
            "recovered_intents": recovered,
            "transaction": tx,
        }


# ---------------------------------------------------------------------------
# Subcommand 9: mark-reviewed
# ---------------------------------------------------------------------------

def cmd_mark_reviewed(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    if not cm.HEX64_RE.match(args.input_sha):
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_INPUT_SHA", "--input-sha must be 64 lowercase hex characters")
    req_auth_ver = getattr(args, "authority_version", None)
    if req_auth_ver is not None:
        if not cm.is_strict_int(req_auth_ver) or req_auth_ver < 1:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_AUTHORITY_VERSION", "--authority-version must be an integer >= 1")
    chapters = cm.parse_chapter_selection(args.chapters)
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)

    with cm.novel_commit_lock(novel_dir) as recovered:
        _require_batch_dir_inside_lock(batch_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        pinned_raw0_sha = bs_doc.get("raw0_sha")
        if not isinstance(pinned_raw0_sha, str) or not cm.HEX64_RE.match(pinned_raw0_sha):
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "MISSING_RAW0_SHA",
                "Cannot mark chapters reviewed before RAW0 intake pins BATCH_STATE.raw0_sha",
            )
        if args.input_sha != pinned_raw0_sha:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "INPUT_SHA_RAW0_MISMATCH",
                f"--input-sha {args.input_sha} does not match pinned BATCH_STATE.raw0_sha {pinned_raw0_sha}",
            )
        live_auth_ver = cm.get_live_authority_version(novel_dir)
        if req_auth_ver is not None and req_auth_ver > live_auth_ver:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "AUTHORITY_VERSION_IN_FUTURE",
                f"--authority-version {req_auth_ver} exceeds live authority_version {live_auth_ver}",
            )
        pinned_auth_ver = req_auth_ver if req_auth_ver is not None else live_auth_ver
        active_set = set(bs_doc["active_chapters"])
        invalid = [ch for ch in chapters if ch not in active_set]
        if invalid:
            raise cm.NWUError(cm.EXIT_CONFLICT, "CHAPTERS_NOT_ACTIVE", f"Chapters not in active_chapters: {invalid}")

        new_bs = copy.deepcopy(bs_doc)
        new_bs["authority_version"] = max(new_bs["authority_version"], live_auth_ver)
        for ch in chapters:
            ch_key = str(ch)
            entry = new_bs["chapters"][ch_key]
            if entry["state"] == "hold":
                raise cm.NWUError(cm.EXIT_CONFLICT, "CHAPTER_ON_HOLD", f"Cannot mark held chapter {ch} as reviewed")
            entry["state"] = "verified"
            entry["input_sha256"] = args.input_sha
            entry["reviewed_authority_version"] = pinned_auth_ver
        new_bs["updated_at"] = cm.utc_now_iso()

        bs_errs = vs.validate_batch_state_invariants(new_bs)
        if bs_errs:
            raise cm.NWUError(cm.EXIT_CONFLICT, "BATCH_STATE_INVARIANT", bs_errs[0], {"errors": bs_errs})

        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            batch_dir / "history",
            operation="batch.mark-reviewed",
            batch_id=batch_id,
            targets=[(batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs))],
        )
        return {
            "status": "OK",
            "operation": "batch.mark-reviewed",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "chapters_marked": chapters,
            "input_sha": args.input_sha,
            "reviewed_authority_version": pinned_auth_ver,
            "live_authority_version": live_auth_ver,
            "recovered_intents": recovered,
            "transaction": tx,
        }


# ---------------------------------------------------------------------------
# Subcommand 10: mark-hold
# ---------------------------------------------------------------------------

def cmd_mark_hold(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    chapters = cm.parse_chapter_selection(args.chapters)
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)
    receipt_path = cm.check_input_path(args.ceo_hold_receipt, workspace, novel_id=novel_id)

    with cm.novel_commit_lock(novel_dir) as recovered:
        _require_batch_dir_inside_lock(batch_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        active_set = set(bs_doc["active_chapters"])
        invalid = [ch for ch in chapters if ch not in active_set]
        if invalid:
            raise cm.NWUError(cm.EXIT_CONFLICT, "CHAPTERS_NOT_ACTIVE", f"Chapters not in active_chapters: {invalid}")

        # Never allow marking an already-POSTED chapter as HOLD
        cm_rows = cm.read_chapter_map(novel_dir)
        posted_set = {
            int(r["canonical_chapter"])
            for r in cm_rows
            if r["edition_id"].casefold() == bs_doc["edition_id"].casefold() and r["posted"] == "true"
        } | set(bs_doc.get("chapters_posted", []))
        posted_conflict = [ch for ch in chapters if ch in posted_set]
        if posted_conflict:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "CANNOT_HOLD_POSTED_CHAPTER",
                f"Cannot mark already-POSTED chapter(s) as HOLD: {posted_conflict}",
                {"posted_chapters": posted_conflict},
            )

        receipt = cm.read_json_file(receipt_path)
        if not isinstance(receipt, dict) or receipt.get("ceo_approved") is not True:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "INVALID_HOLD_RECEIPT", "CEO hold receipt requires ceo_approved=true")
        if str(receipt.get("novel_id", "")).casefold() != novel_id.casefold():
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "INVALID_HOLD_RECEIPT", "Hold receipt novel_id mismatch")
        if str(receipt.get("batch_id", "")).casefold() != batch_id.casefold():
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "INVALID_HOLD_RECEIPT", "Hold receipt batch_id mismatch")
        rc_chapters = set(receipt.get("chapters") or [])
        missing_in_receipt = [ch for ch in chapters if ch not in rc_chapters]
        if missing_in_receipt:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "HOLD_RECEIPT_MISSING_CHAPTERS",
                f"Hold receipt does not cover chapters: {missing_in_receipt}",
            )

        # Verify any unresolved Blocking (A/B) finding IDs on held chapters are bound in receipt
        bound_fids = set(receipt.get("blocking_finding_ids") or [])
        ledger_path = batch_dir / "QA_LEDGER.jsonl"
        if ledger_path.is_file():
            latest_blocking: dict[tuple[int, str], dict[str, Any]] = {}
            for lidx, ln in enumerate(cm.read_utf8_strict(ledger_path).splitlines(), 1):
                if not ln.strip():
                    continue
                try:
                    rec = cm.strict_json_loads(ln)
                except (json.JSONDecodeError, ValueError) as exc:
                    raise cm.NWUError(cm.EXIT_USAGE, "QA_LEDGER_PARSE_ERROR", f"Invalid JSON at QA_LEDGER line {lidx}: {exc}") from exc
                if isinstance(rec, dict) and rec.get("chapter_id") in chapters and rec.get("blocking_level") in {"A", "B"} and rec.get("finding_id"):
                    latest_blocking[(rec["chapter_id"], rec["finding_id"])] = rec
            for (bch, bfid), rec in latest_blocking.items():
                if not (rec.get("review_mode") == "INDEPENDENT" and rec.get("verdict") == "PASS"):
                    if bfid not in bound_fids:
                        raise cm.NWUError(
                            cm.EXIT_GATE_BLOCKED,
                            "HOLD_RECEIPT_MISSING_BLOCKING_FINDING",
                            f"Hold receipt must bind unresolved Blocking finding {bfid} on chapter {bch}",
                        )

        # Store/reference receipt inside batch deliveries/ so hold_receipt_ref is always safe relative path inside batch
        if cm.is_within(receipt_path, batch_dir):
            hold_ref = receipt_path.relative_to(cm.resolve_real(batch_dir)).as_posix()
            extra_targets: list[tuple[Path, bytes | None]] = []
        else:
            r_bytes = cm.read_bytes_strict(receipt_path)
            dest_name = f"hold_C{chapters[0]}_{chapters[-1]}_{cm.sha256_bytes(r_bytes)[:8]}.json"
            dest_path = batch_dir / "deliveries" / dest_name
            hold_ref = f"deliveries/{dest_name}"
            extra_targets = [(dest_path, r_bytes)]

        new_bs = copy.deepcopy(bs_doc)
        hold_set = set(new_bs["chapters_hold"])
        rel_set = set(new_bs["releasable_chapters"])
        for ch in chapters:
            ch_key = str(ch)
            new_bs["chapters"][ch_key]["state"] = "hold"
            new_bs["chapters"][ch_key]["hold_receipt_ref"] = hold_ref
            hold_set.add(ch)
            rel_set.discard(ch)
        new_bs["chapters_hold"] = sorted(hold_set)
        new_bs["releasable_chapters"] = sorted(rel_set)
        new_bs["updated_at"] = cm.utc_now_iso()

        bs_errs = vs.validate_batch_state_invariants(new_bs)
        if bs_errs:
            raise cm.NWUError(cm.EXIT_CONFLICT, "BATCH_STATE_INVARIANT", bs_errs[0], {"errors": bs_errs})

        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            batch_dir / "history",
            operation="batch.mark-hold",
            batch_id=batch_id,
            targets=[(batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)), *extra_targets],
        )
        return {
            "status": "OK",
            "operation": "batch.mark-hold",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "chapters_held": chapters,
            "hold_receipt_ref": hold_ref,
            "releasable_chapters": new_bs["releasable_chapters"],
            "recovered_intents": recovered,
            "transaction": tx,
        }


# ---------------------------------------------------------------------------
# Subcommand 11: mark-posted
# ---------------------------------------------------------------------------


def cmd_mark_posted(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    rng = cm.parse_chapter_range(args.range)
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)
    reader_path = cm.check_input_path(args.reader, workspace, novel_id=novel_id)
    if not cm.is_within(reader_path, batch_dir):
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "READER_OUTSIDE_BATCH",
            f"--reader must reside inside target batch directory {batch_dir}: {args.reader}",
        )

    with cm.novel_commit_lock(novel_dir) as recovered:
        _require_batch_dir_inside_lock(batch_dir)
        reader_bytes = cm.read_bytes_strict(reader_path)
        profile = cm.load_novel_profile(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        cm_rows = cm.read_chapter_map(novel_dir)
        edition_id = bs_doc["edition_id"]

        # Reject marking HOLD, excluded, or non-releasable chapters as POSTED
        releasable_set = set(bs_doc["releasable_chapters"])
        non_releasable = [ch for ch in rng["chapters"] if ch not in releasable_set]
        if non_releasable:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "POST_NON_RELEASABLE_CHAPTER",
                f"Cannot mark non-releasable/HOLD/excluded chapter(s) as POSTED: {non_releasable}",
                {"non_releasable_chapters": non_releasable, "releasable_chapters": sorted(releasable_set)},
            )

        slices = cm.parse_chapters_from_bytes(reader_bytes, profile, mode="reader")
        by_ch: dict[int, cm.ChapterSlice] = {}
        for s in slices:
            if s.chapter_num in by_ch:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "DUPLICATE_CHAPTER_HEADING",
                    f"Duplicate chapter heading {s.chapter_num} in {reader_path.name}",
                )
            by_ch[s.chapter_num] = s
        missing = [ch for ch in rng["chapters"] if ch not in by_ch]
        if missing:
            raise cm.NWUError(cm.EXIT_IO, "MISSING_CHAPTERS_IN_READER", f"Chapters {missing} not found in {reader_path}")

        posted_rel = reader_path.relative_to(cm.resolve_real(novel_dir)).as_posix()

        republish_chapter_map: dict[int, str] | None = None
        if args.ceo_republish_receipt:
            _, republish_chapter_map, _, _ = cm.verify_republish_receipt_shared(
                workspace, novel_id, edition_id, args.ceo_republish_receipt
            )

        # Index existing CHAPTER_MAP.csv rows by composite (edition_id.casefold(), canonical_chapter)
        row_idx_by_key: dict[tuple[str, int], int] = {
            (r["edition_id"].casefold(), int(r["canonical_chapter"])): idx
            for idx, r in enumerate(cm_rows)
        }

        new_rows = copy.deepcopy(cm_rows)
        new_bs = copy.deepcopy(bs_doc)
        posted_set = set(new_bs["chapters_posted"])
        noop_chapters: list[int] = []
        updated_chapters: list[dict[str, Any]] = []
        archived_priors: list[dict[str, Any]] = []

        for ch in rng["chapters"]:
            sl = by_ch[ch]
            new_sha = sl.sha256
            key = (edition_id.casefold(), ch)
            if key in row_idx_by_key:
                row = new_rows[row_idx_by_key[key]]
                if row["posted"] == "true":
                    if row["chapter_byte_sha256"] == new_sha:
                        noop_chapters.append(ch)
                        posted_set.add(ch)
                        continue
                    # Differing SHA on already-POSTED chapter -> conflict unless verified republish receipt
                    if republish_chapter_map is None:
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "POSTED_SHA_CONFLICT",
                            f"Chapter ({edition_id}, {ch}) is already POSTED with SHA {row['chapter_byte_sha256']}, differs from {new_sha}",
                        )
                    exp_sha = republish_chapter_map.get(ch)
                    if exp_sha != new_sha:
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "REPUBLISH_RECEIPT_SHA_MISMATCH",
                            f"Republish receipt expected_new_sha for ({edition_id}, {ch}) is {exp_sha!r}, got {new_sha}",
                        )
                    archived_priors.append(
                        {
                            "edition_id": edition_id,
                            "canonical_chapter": ch,
                            "prior_sha256": row["chapter_byte_sha256"],
                            "prior_relpath": row["posted_reader_relpath"],
                            "new_sha256": new_sha,
                            "new_relpath": posted_rel,
                            "archived_at": cm.utc_now_iso(),
                        }
                    )
                row["posted"] = "true"
                row["edition_id"] = edition_id
                row["posted_reader_relpath"] = posted_rel
                row["chapter_byte_sha256"] = new_sha
                if not row["title"]:
                    row["title"] = sl.heading_line
            else:
                new_rows.append(
                    {
                        "canonical_chapter": str(ch),
                        "physical_index": str(ch),
                        "logical_index": str(ch),
                        "publish_index": str(ch),
                        "edition_id": edition_id,
                        "title": sl.heading_line,
                        "status": "NORMAL",
                        "posted": "true",
                        "posted_reader_relpath": posted_rel,
                        "chapter_byte_sha256": new_sha,
                        "notes": "",
                    }
                )
            posted_set.add(ch)
            updated_chapters.append({"chapter": ch, "chapter_byte_sha256": new_sha})

        if not updated_chapters and set(bs_doc["chapters_posted"]) == posted_set:
            return {
                "status": "NOOP",
                "operation": "batch.mark-posted",
                "novel_id": novel_id,
                "batch_id": batch_id,
                "edition_id": edition_id,
                "noop_chapters": noop_chapters,
                "recovered_intents": recovered,
            }

        new_bs["chapters_posted"] = sorted(posted_set)
        new_bs["lifecycle_flags"]["posted"] = True
        new_bs["updated_at"] = cm.utc_now_iso()

        bs_errs = vs.validate_batch_state_invariants(new_bs)
        if bs_errs:
            raise cm.NWUError(cm.EXIT_CONFLICT, "BATCH_STATE_INVARIANT", bs_errs[0], {"errors": bs_errs})

        targets: list[tuple[Path, bytes | None]] = [
            (novel_dir / "CHAPTER_MAP.csv", cm.serialize_chapter_map(new_rows)),
            (batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)),
        ]
        archive_path: Path | None = None
        if archived_priors:
            archive_name = (
                f"republish_{edition_id}_{rng['canonical']}_"
                f"{cm.utc_now_iso().replace(':', '').replace('-', '')}_{uuid.uuid4().hex[:6]}.json"
            )
            archive_path = novel_dir / "history" / archive_name
            targets.append(
                (
                    archive_path,
                    cm.dump_json_bytes(
                        {
                            "novel_id": novel_id,
                            "batch_id": batch_id,
                            "edition_id": edition_id,
                            "archived_priors": archived_priors,
                        }
                    ),
                )
            )

        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            batch_dir / "history",
            operation="batch.mark-posted",
            batch_id=batch_id,
            targets=targets,
        )
        return {
            "status": "OK",
            "operation": "batch.mark-posted",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "edition_id": edition_id,
            "updated_chapters": updated_chapters,
            "noop_chapters": noop_chapters,
            "republish_archive": str(archive_path) if archive_path else None,
            "recovered_intents": recovered,
            "transaction": tx,
        }


# ---------------------------------------------------------------------------
# Subcommand: init-novel (/new Step 0 Triage & EXISTING_NOVEL_DISPATCH Guard)
# ---------------------------------------------------------------------------

def _read_registered_novels_readonly(workspace: Path) -> set[str]:
    """Read registered novel IDs (casefolded) from WORKSPACE.json & git-ignored user_config/registered_novels.json."""
    found: set[str] = set()
    ws_path = workspace / "WORKSPACE.json"
    if ws_path.is_file() and not ws_path.is_symlink():
        try:
            ws_doc = cm.read_json_file(ws_path)
            reg = (ws_doc.get("novel_isolation") or {}).get("registered_novels")
            if isinstance(reg, list):
                for item in reg:
                    if isinstance(item, str) and item.strip():
                        found.add(item.strip().casefold())
        except (cm.NWUError, OSError):
            pass
    uc_dir = workspace / "user_config"
    if uc_dir.exists() or uc_dir.is_symlink():
        try:
            uc_real = cm.assert_no_junction_escape(uc_dir, workspace)
        except cm.NWUError:
            uc_real = None
        if uc_real is not None and uc_real.is_dir():
            uc_path = uc_real / "registered_novels.json"
            if uc_path.exists() or uc_path.is_symlink():
                try:
                    cm.assert_no_junction_escape(uc_path, uc_real)
                    uc_doc = cm.read_json_file(uc_path)
                    items = uc_doc if isinstance(uc_doc, list) else uc_doc.get("registered_novels") or uc_doc.get("novels") or []
                    if isinstance(items, list):
                        for item in items:
                            if isinstance(item, str) and item.strip():
                                found.add(item.strip().casefold())
                            elif isinstance(item, dict):
                                nid = item.get("novel_id") or item.get("id")
                                if isinstance(nid, str) and nid.strip():
                                    found.add(nid.strip().casefold())
                except (cm.NWUError, OSError):
                    pass
    return found


def _collect_existing_novel_summary(novel_dir: Path | None, fallback_id: str) -> dict[str, Any]:
    """Inspect an existing novel workspace strictly read-only to power EXISTING_NOVEL_DISPATCH."""
    max_mapped: int | None = 0
    max_posted: int | None = 0
    chapter_map_read_error: str | None = None
    active_batch_ids: list[str] = []
    display_title: str | None = None
    actual_id = novel_dir.name if novel_dir is not None else fallback_id
    if novel_dir is not None and novel_dir.is_dir():
        prof_path = novel_dir / "NOVEL_PROFILE.json"
        if prof_path.is_file() and not prof_path.is_symlink():
            try:
                pdoc = cm.read_json_file(prof_path)
                if isinstance(pdoc, dict) and isinstance(pdoc.get("display_title"), str):
                    display_title = pdoc["display_title"]
            except (cm.NWUError, OSError):
                pass
        cm_path = novel_dir / "CHAPTER_MAP.csv"
        if cm_path.is_file() and not cm_path.is_symlink():
            try:
                rows = cm.read_chapter_map(novel_dir)
                mm = 0
                mp = 0
                for r in rows:
                    try:
                        ch_num = int(str(r.get("canonical_chapter", "")).strip())
                    except ValueError:
                        continue
                    if ch_num > mm:
                        mm = ch_num
                    if str(r.get("posted", "")).strip().lower() == "true" and ch_num > mp:
                        mp = ch_num
                max_mapped = mm
                max_posted = mp
            except (cm.NWUError, OSError) as exc:
                max_mapped = None
                max_posted = None
                chapter_map_read_error = str(exc)
        ab_path = novel_dir / "ACTIVE_BATCHES.json"
        if ab_path.is_file() and not ab_path.is_symlink():
            try:
                ab_doc = cm.read_json_file(ab_path)
                if isinstance(ab_doc, dict) and isinstance(ab_doc.get("active_batches"), list):
                    for slot in ab_doc["active_batches"]:
                        if isinstance(slot, dict) and isinstance(slot.get("batch_id"), str):
                            active_batch_ids.append(slot["batch_id"])
            except (cm.NWUError, OSError):
                pass
    inc_summary = (
        f"Ingest grown source (> chapter {max_posted})"
        if max_posted is not None
        else "Repair/verify CHAPTER_MAP.csv before ingesting grown source"
    )
    info: dict[str, Any] = {
        "triage": "EXISTING_NOVEL_DISPATCH",
        "novel_id": actual_id,
        "novel_dir": str(novel_dir) if novel_dir is not None else None,
        "display_title": display_title,
        "max_mapped_chapter": max_mapped,
        "max_posted_chapter": max_posted,
        "active_batch_ids": active_batch_ids,
        "dispatch_options": [
            {"route": "next_batch", "summary": "Start next chapter batch in W1/W2"},
            {"route": "incremental_source", "summary": inc_summary},
            {"route": "w5_maintenance", "summary": "Enter W5 3-tier post-export correction/maintenance"},
        ],
    }
    if chapter_map_read_error is not None:
        info["chapter_map_read_error"] = chapter_map_read_error
    return info


def cmd_init_novel(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """/new Step 0 Triage & safe novel workspace initializer (never overwrites existing novel data)."""
    raw_novel = str(getattr(args, "novel", "") or "").strip()
    if raw_novel.casefold() == "_template":
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_IDENTIFIER", "--novel cannot be '_template'")
    novel_id = cm.validate_identifier(raw_novel, "--novel")

    novels_root = workspace / "novels"
    if novels_root.exists() or novels_root.is_symlink():
        novels_root = cm.assert_no_junction_escape(novels_root, workspace)
    else:
        raise cm.NWUError(cm.EXIT_IO, "NOVELS_ROOT_MISSING", f"novels/ directory not found in {workspace}")

    # Detect exact or case-insensitive existing novel directory under novels/
    existing_dir: Path | None = None
    exact_cand = novels_root / novel_id
    if exact_cand.exists() or exact_cand.is_symlink():
        existing_dir = exact_cand
    else:
        for child in sorted(novels_root.iterdir(), key=lambda p: p.name.casefold()):
            if child.name.casefold() == "_template":
                continue
            if child.name.casefold() == novel_id.casefold():
                existing_dir = child
                break

    if existing_dir is not None:
        cm.assert_no_junction_escape(existing_dir, novels_root)
        if not existing_dir.is_dir():
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "EXISTING_NOVEL_PATH_NOT_DIR",
                f"Existing path under novels/ is not a directory: {existing_dir}",
            )

    registered_cf = _read_registered_novels_readonly(workspace)
    has_existing_files = existing_dir is not None and any(p.name != ".gitkeep" for p in existing_dir.iterdir())
    is_existing = has_existing_files or (novel_id.casefold() in registered_cf)
    check_only = bool(getattr(args, "check_only", False))

    if is_existing:
        dispatch_info = _collect_existing_novel_summary(existing_dir, novel_id)
        if check_only:
            return {
                "status": "OK",
                "operation": "batch.init-novel",
                "check_only": True,
                **dispatch_info,
            }
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "EXISTING_NOVEL_DISPATCH",
            f"Existing novel workspace detected for {dispatch_info['novel_id']!r}; refusing to overwrite. Dispatch to next_batch, incremental_source (> chapter {dispatch_info['max_posted_chapter']}), or w5_maintenance.",
            dispatch_info,
        )

    if check_only:
        return {
            "status": "OK",
            "operation": "batch.init-novel",
            "check_only": True,
            "triage": "NEW_NOVEL",
            "novel_id": novel_id,
            "novel_dir": str(novels_root / novel_id),
        }

    tpl_dir = novels_root / "_template"
    if not tpl_dir.is_dir() or tpl_dir.is_symlink():
        raise cm.NWUError(cm.EXIT_IO, "TEMPLATE_DIR_MISSING", f"Missing template directory: {tpl_dir}")
    tpl_dir = cm.assert_no_junction_escape(tpl_dir, novels_root)

    prof = copy.deepcopy(cm.read_json_file(tpl_dir / "NOVEL_PROFILE.json"))
    prof["novel_id"] = novel_id
    title_arg = getattr(args, "title", None)
    prof["display_title"] = title_arg.strip() if isinstance(title_arg, str) and title_arg.strip() else novel_id
    prof["post_w4_mode"] = str(getattr(args, "post_w4_mode", "full_w5_w6") or "full_w5_w6")
    prof["export_profile"] = {
        "publish_format": str(getattr(args, "publish_format", "hako_txt") or "hako_txt"),
        "full_reader_format": str(getattr(args, "reader_format", "txt") or "txt"),
        "source_input_format": str(getattr(args, "source_input_format", "txt") or "txt"),
    }
    primary_genre = getattr(args, "primary_genre", None)
    if primary_genre is not None:
        prof["primary_genre"] = str(primary_genre).strip()
    raw_mixins = getattr(args, "secondary_mixins", None) or []
    if raw_mixins:
        prof["secondary_mixins"] = [str(m).strip() for m in raw_mixins]

    schema_dir = workspace / "workflow" / "schemas"
    prof_schema = vs.load_schema(schema_dir, "NOVEL_PROFILE.schema.json")
    errs = vs.validate_json_schema(prof, prof_schema) + vs.validate_novel_profile_invariants(prof)
    if errs:
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "INVALID_NOVEL_PROFILE_INIT",
            f"Invalid novel profile parameters for {novel_id!r}: {errs[0]}",
            {"errors": errs},
        )

    ab_doc = copy.deepcopy(cm.read_json_file(tpl_dir / "ACTIVE_BATCHES.json"))
    ab_doc["novel_id"] = novel_id
    ab_doc["updated_at"] = cm.utc_now_iso()

    mg_doc = copy.deepcopy(cm.read_json_file(tpl_dir / "MASTER_GLOSSARY.json"))
    mg_doc["novel_id"] = novel_id
    mg_doc["updated_at"] = cm.utc_now_iso()
    mg_doc["terms"] = []

    target_dir = novels_root / novel_id
    register_local = bool(getattr(args, "register_local", False))
    uc_dir = workspace / "user_config"
    uc_reg: Path | None = None
    if register_local:
        if uc_dir.exists() or uc_dir.is_symlink():
            uc_dir = cm.assert_no_junction_escape(uc_dir, workspace)
            if not uc_dir.is_dir():
                raise cm.NWUError(cm.EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"user_config path is not a directory: {uc_dir}")
        else:
            uc_dir.mkdir(parents=True, exist_ok=True)
            uc_dir = cm.assert_no_junction_escape(uc_dir, workspace)
        uc_reg = uc_dir / "registered_novels.json"
        if uc_reg.exists() or uc_reg.is_symlink():
            cm.assert_no_junction_escape(uc_reg, uc_dir)

    stage_dir = novels_root / f".stage_init_{novel_id}_{os.getpid()}_{uuid.uuid4().hex[:8]}"
    stage_dir.mkdir(parents=True, exist_ok=False)
    published_target = False
    try:
        for fname in (
            "CANON_STYLE.md",
            "DOMAIN_ERRORS_AND_LORE.md",
            "CHAPTER_MAP.csv",
            "ISSUES_AND_LESSONS.csv",
            "NEGATIVE_KEEP.jsonl",
        ):
            src_f = tpl_dir / fname
            if src_f.exists() or src_f.is_symlink():
                cm.assert_no_junction_escape(src_f, tpl_dir)
                if src_f.is_file():
                    shutil.copy2(src_f, stage_dir / fname)
        cm.atomic_write_json(stage_dir / "NOVEL_PROFILE.json", prof)
        cm.atomic_write_json(stage_dir / "ACTIVE_BATCHES.json", ab_doc)
        cm.atomic_write_json(stage_dir / "MASTER_GLOSSARY.json", mg_doc)
        for rel_sub in ("SOURCE/ORIGINAL", "SOURCE/WITNESSES", "SOURCE/CORRECTED", "batches", "staging"):
            (stage_dir / rel_sub).mkdir(parents=True, exist_ok=True)
        if existing_dir is not None and existing_dir.is_dir() and not any(p.name != ".gitkeep" for p in existing_dir.iterdir()):
            for gk in list(existing_dir.iterdir()):
                if gk.name == ".gitkeep" and gk.is_file():
                    gk.unlink()
            existing_dir.rmdir()
        if target_dir.exists() or target_dir.is_symlink():
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "EXISTING_NOVEL_DISPATCH",
                f"Novel directory appeared concurrently for {novel_id!r}; refusing to overwrite.",
                _collect_existing_novel_summary(target_dir if target_dir.is_dir() else None, novel_id),
            )
        if register_local and uc_reg is not None:
            with cm.NonBlockingFileLock(uc_dir / ".registered_novels.lock"):
                cm.assert_no_junction_escape(uc_dir, workspace)
                if uc_reg.exists() or uc_reg.is_symlink():
                    cm.assert_no_junction_escape(uc_reg, uc_dir)
                    cur_doc = cm.read_json_file(uc_reg)
                else:
                    cur_doc = {"schema_version": 1, "registered_novels": []}
                if isinstance(cur_doc, list):
                    existing_ids = {
                        str(x.get("novel_id") or x.get("id") if isinstance(x, dict) else x).casefold()
                        for x in cur_doc
                        if (isinstance(x, str) and x.strip()) or (isinstance(x, dict) and (x.get("novel_id") or x.get("id")))
                    }
                    updated_doc: Any = list(cur_doc)
                    if novel_id.casefold() not in existing_ids:
                        updated_doc.append(novel_id)
                elif isinstance(cur_doc, dict):
                    key = "registered_novels" if ("registered_novels" in cur_doc or "novels" not in cur_doc) else "novels"
                    raw_list = cur_doc.get(key)
                    if raw_list is None:
                        raw_list = []
                    if not isinstance(raw_list, list):
                        raise cm.NWUError(cm.EXIT_IO, "INVALID_REGISTERED_NOVELS", f"Malformed {key} list in {uc_reg}")
                    existing_ids = {
                        str(x.get("novel_id") or x.get("id") if isinstance(x, dict) else x).casefold()
                        for x in raw_list
                        if (isinstance(x, str) and x.strip()) or (isinstance(x, dict) and (x.get("novel_id") or x.get("id")))
                    }
                    new_list = list(raw_list)
                    if novel_id.casefold() not in existing_ids:
                        new_list.append(novel_id)
                    updated_doc = dict(cur_doc)
                    updated_doc[key] = new_list
                else:
                    raise cm.NWUError(cm.EXIT_IO, "INVALID_REGISTERED_NOVELS", f"Unsupported registry JSON root in {uc_reg}")
                cm.atomic_replace(stage_dir, target_dir)
                published_target = True
                cm._fsync_dir(novels_root)
                cm.atomic_write_json(uc_reg, updated_doc)
        else:
            cm.atomic_replace(stage_dir, target_dir)
            published_target = True
            cm._fsync_dir(novels_root)
    except Exception:
        if published_target and target_dir.is_dir():
            shutil.rmtree(target_dir, ignore_errors=True)
            with contextlib.suppress(Exception):
                cm._fsync_dir(novels_root)
        shutil.rmtree(stage_dir, ignore_errors=True)
        raise

    return {
        "status": "OK",
        "operation": "batch.init-novel",
        "triage": "NEW_NOVEL",
        "novel_id": novel_id,
        "novel_dir": str(target_dir),
        "display_title": prof["display_title"],
        "primary_genre": prof.get("primary_genre"),
        "secondary_mixins": prof.get("secondary_mixins", []),
        "post_w4_mode": prof["post_w4_mode"],
        "export_profile": prof["export_profile"],
    }


# ---------------------------------------------------------------------------
# CLI Argument Parser & Entrypoint
# ---------------------------------------------------------------------------

def build_parser() -> cm.NWUArgumentParser:
    p = cm.NWUArgumentParser(prog="batch.py", description="NWU Batch Lifecycle & Tier-1 Concurrency Helper")
    cm.add_global_flags(p)
    sub = p.add_subparsers(dest="subcommand", required=True)

    sp = sub.add_parser("init-novel")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--title", default=None)
    sp.add_argument("--primary-genre", default=None)
    sp.add_argument("--secondary-mixin", action="append", default=None, dest="secondary_mixins")
    sp.add_argument("--post-w4-mode", default="full_w5_w6", choices=["full_w5_w6", "fast_publish_after_w4"])
    sp.add_argument("--publish-format", default="hako_txt", choices=["hako_txt", "plain_txt", "markdown", "epub", "custom"])
    sp.add_argument("--reader-format", default="txt", choices=["txt", "markdown", "epub"])
    sp.add_argument("--source-input-format", default="txt", choices=["txt", "epub", "docx", "md", "pdf", "other"])
    sp.add_argument("--check-only", action="store_true")
    sp.add_argument("--register-local", action="store_true")

    sp = sub.add_parser("parse-range")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--expr", required=True)

    sp = sub.add_parser("probe-source")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--source", required=True)
    sp.add_argument("--source-encoding", default=None)

    sp = sub.add_parser("convert-source")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--input", required=True)
    sp.add_argument("--out", required=True)
    sp.add_argument("--format", default="auto", choices=["auto", "epub", "docx", "md", "txt"])

    sp = sub.add_parser("start")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--range", required=True)
    sp.add_argument("--edition", default=None)
    sp.add_argument("--session", required=True)
    sp.add_argument("--bridge-receipt", default=None)

    sp = sub.add_parser("resume")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--session", required=True)
    sp.add_argument("--from-session", default=None)
    sp.add_argument("--ceo-force-session-takeover", default=None)

    sp = sub.add_parser("close")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--session", required=True)
    sp.add_argument("--slot-generation", type=int, default=None)
    sp.add_argument("--force-abandon", action="store_true")
    sp.add_argument("--ceo-force-session-takeover", default=None)

    sp = sub.add_parser("check-source")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--source", required=True)
    sp.add_argument("--source-encoding", default=None)
    sp.add_argument("--build-map", action="store_true")
    sp.add_argument("--ceo-exclude-receipt", default=None)

    sp = sub.add_parser("pending-terms")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--source-clean", required=True)
    sp.add_argument("--out", required=True)

    sp = sub.add_parser("slice-window")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--chapters", required=True)
    sp.add_argument("--mode", required=True, choices=["w2-source", "w4-semantic", "w4-blind-vi"])
    sp.add_argument("--out-dir", required=True)

    sp = sub.add_parser("diff-master")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)

    sp = sub.add_parser("mark-reviewed")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--chapters", required=True)
    sp.add_argument("--input-sha", required=True)
    sp.add_argument("--authority-version", type=int, default=None, help="Authority version pinned at slice-window time (defaults to live authority_version)")

    sp = sub.add_parser("mark-hold")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--chapters", required=True)
    sp.add_argument("--ceo-hold-receipt", required=True)

    sp = sub.add_parser("mark-posted")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--range", required=True)
    sp.add_argument("--reader", required=True)
    sp.add_argument("--ceo-republish-receipt", default=None)

    return p


def _dispatch(argv: list[str]) -> tuple[dict[str, Any], bool]:
    parser = build_parser()
    args = parser.parse_args(argv)
    workspace = cm.resolve_real(args.workspace)
    as_json = bool(getattr(args, "json", False))

    handlers = {
        "init-novel": lambda: cmd_init_novel(workspace, args),
        "parse-range": lambda: cmd_parse_range(args),
        "probe-source": lambda: cmd_probe_source(workspace, args),
        "convert-source": lambda: cmd_convert_source(workspace, args),
        "start": lambda: cmd_start(workspace, args),
        "resume": lambda: cmd_resume(workspace, args),
        "close": lambda: cmd_close(workspace, args),
        "check-source": lambda: cmd_check_source(workspace, args),
        "pending-terms": lambda: cmd_pending_terms(workspace, args),
        "slice-window": lambda: cmd_slice_window(workspace, args),
        "diff-master": lambda: cmd_diff_master(workspace, args),
        "mark-reviewed": lambda: cmd_mark_reviewed(workspace, args),
        "mark-hold": lambda: cmd_mark_hold(workspace, args),
        "mark-posted": lambda: cmd_mark_posted(workspace, args),
    }
    is_readonly_probe = args.subcommand == "probe-source" or (
        args.subcommand == "init-novel" and bool(getattr(args, "check_only", False))
    )
    if is_readonly_probe:
        if cm.tier3_swap_journal_path(workspace).exists():
            raise cm.NWUError(
                cm.EXIT_LOCK_BUSY,
                "TIER3_RECOVERY_PENDING",
                "Incomplete Tier-3 swap journal detected; run 'integrity.py system-recover' before normal helpers.",
            )
        res = handlers[args.subcommand]()
        if cm.tier3_swap_journal_path(workspace).exists():
            raise cm.NWUError(
                cm.EXIT_LOCK_BUSY,
                "TIER3_RECOVERY_PENDING",
                "Tier-3 swap journal appeared during read-only probe; retry after Tier-3 completes or recovers.",
            )
        return res, as_json
    with cm.helper_system_lease(workspace, f"batch.{args.subcommand}"):
        return handlers[args.subcommand](), as_json


def main(argv: list[str] | None = None) -> int:
    return cm.run_cli_main(_dispatch, argv)


if __name__ == "__main__":
    sys.exit(main())
