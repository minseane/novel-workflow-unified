"""Clean-Room Hako Publisher Adapter (NWU).

100% clean-room Python 3.11-3.15 stdlib core (AGPL-3.0-only, dependencies = []).
Playwright is strictly optional and lazy-imported ONLY during live browser execution.
- Verified authenticated DOM selectors.
- Fail-closed on unverified live write-only operations without explicit --apply and an exact scoped packet.
- Zero passwords/cookies in repo or Google Drive; browser profile strictly OS-local.
- Previews, plans, and local publish bundles never authorize remote writes.
- Zero orphan inline notes (reuses existing [note<id>] on unchanged/moved/edited notes).
- Keeps only the latest remote-editor edit delta (last_remote_edit) per chapter for selective undo,
  and removes temporary full-text copies after verification while retaining pending reconcile data.
- Chapter selections use individual native requests. Consolidated text is a draft only.
- Cloud -> PC publish_bundle.json fallback for Mobile-Only / Gemini Tasks users.
"""

from __future__ import annotations

import argparse
import math
import random
import time
import unicodedata
import difflib
from html.parser import HTMLParser
import hashlib
import html
import importlib.util
import json
import os
import tempfile
from contextlib import contextmanager, ExitStack
import re
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from workflow.crawlers.hako import ALLOWED_HAKO_HOSTS, DEFAULT_HAKO_MIRRORS, get_os_hako_profile_dir
from workflow.helpers import _common as cm
from workflow.helpers import inline_notes
from workflow.publishers.base import (
    DeletePlan,
    NoteDiffPlan,
    PublisherAdapter,
    RemoteEditDelta,
    RemoteEditHunk,
    RemoteUndoPlan,
    SyncPlan,
)

_FORBIDDEN_SECRET_KEYS = frozenset(
    {"password", "passwd", "cookie", "cookies", "session_token", "csrf_token", "auth_token", "secret"}
)

HAKO_SELECTORS: dict[str, str] = {
    "edit_url_tpl": "{base_url}/action/chapter/{chapter_id}/edit",
    "update_action": "/action/chapter/update",
    "create_url_tpl": "{base_url}/action/chapter/create/book={book_id}",
    "store_action": "/action/chapter/store",
    "title_input": 'input[name="title"]',
    "complete_cb1": 'input#complete_cb1[name="complete"]',
    "complete_cb2": 'input#complete_cb2[name="complete"]',
    "editor_prosemirror": "div.tiptap.ProseMirror",
    "reason_input": 'input[name="reason"]',
    "submit_update_text": "Cập nhật chương",
    "submit_create_text": "Thêm chương",
    "note_btn": 'button[data-cmd="note"]',
    "note_modal_prosemirror": ".tiptap-editor .tiptap-content div.tiptap.ProseMirror",
    "note_modal_save": ".note-modal-save",
    "note_modal_cancel": ".note-modal-cancel",
    "chapter_delete_link_tpl": 'a[href$="/action/chapter/{chapter_id}/delete"]',
    "book_delete_link_tpl": 'a[href$="/action/book/{book_id}/delete"]',
    "topic_1610_path": "/thao-luan/1610-trang-yeu-cau-xoa-truyentapchuong",
    "topic_1610_form": "form.comment_form",
    "topic_1610_iframe": "iframe#mce_0_ifr",
    "topic_1610_body": "#tinymce.mce-content-body",
    "topic_1610_spoiler": "input#comment-spoiler-new",
    "topic_1610_submit": 'input.button[value="Đăng bình luận"]',
}

UNVERIFIED_WRITE_UNKNOWNS: tuple[str, ...] = (
    "server_500_char_count_mode_plain_vs_html",
    "existing_note_edit_delete_v_x_controls",
    "chapter_store_redirect_and_delete_confirm_form",
)

DEFAULT_DELETE_DIRECT_HOURS = 24.0


class HakoPublishError(cm.NWUError):
    """Structured fail-closed error for Hako publisher operations."""


def check_playwright_available() -> bool:
    return importlib.util.find_spec("playwright") is not None


def require_playwright_or_fail() -> None:
    if not check_playwright_available():
        raise HakoPublishError(
            cm.EXIT_USAGE,
            "OPTIONAL_DEPENDENCY_MISSING",
            'Playwright is not installed. Run: pip install ".[hako]" && playwright install chromium',
        )


def validate_hako_base_url(base_url: str) -> str:
    parsed = urllib.parse.urlparse(str(base_url or "").strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in ALLOWED_HAKO_HOSTS:
        raise HakoPublishError(
            cm.EXIT_CONFLICT,
            "HAKO_HOST_NOT_ALLOWED",
            f"Configured Hako base_url {base_url!r} rejected; allowed hosts: {sorted(ALLOWED_HAKO_HOSTS)}.",
        )
    return f"{parsed.scheme}://{host}"


def load_hako_config(workspace: Path) -> dict[str, Any]:
    cfg_path = workspace / "user_config" / "hako_config.json"
    default_cfg: dict[str, Any] = {
        "schema_version": 1,
        "base_url": DEFAULT_HAKO_MIRRORS[0],
        "mirrors": list(DEFAULT_HAKO_MIRRORS),
        "browser_profile_dir": str(get_os_hako_profile_dir("nwu")),
        "max_note_chars": None,
        "delay_min_sec": 1.5,
        "delay_max_sec": 2.0,
    }
    if not cfg_path.is_file():
        return default_cfg
    raw = cm.read_json_file(cfg_path, exit_on_bad_json=cm.EXIT_USAGE)
    if not isinstance(raw, dict):
        raise HakoPublishError(cm.EXIT_USAGE, "INVALID_HAKO_CONFIG", "user_config/hako_config.json must be a JSON object.")
    bad_keys = sorted(k for k in raw if str(k).strip().lower() in _FORBIDDEN_SECRET_KEYS)
    if bad_keys:
        raise HakoPublishError(
            cm.EXIT_CONFLICT,
            "HAKO_SECRET_IN_CONFIG_FORBIDDEN",
            f"Credentials/cookies are forbidden in user_config/hako_config.json: {bad_keys}",
        )
    merged = {**default_cfg, **raw}
    merged["base_url"] = validate_hako_base_url(str(merged["base_url"]))
    prof_dir = Path(str(merged["browser_profile_dir"])).resolve()
    ws_real = Path(os.path.realpath(str(workspace)))
    try:
        prof_dir.relative_to(ws_real)
        raise HakoPublishError(
            cm.EXIT_CONFLICT,
            "HAKO_PROFILE_INSIDE_WORKSPACE_FORBIDDEN",
            "browser_profile_dir must live outside the synced workspace (e.g. %LOCALAPPDATA%/nwu_hako_browser_profile).",
        )
    except ValueError:
        pass
    return merged


def get_hako_ledger_path(novel_dir: Path) -> Path:
    return novel_dir / "publish" / "hako_ledger.json"


def load_hako_ledger(novel_dir: Path, *, novel_id: str, base_url: str = DEFAULT_HAKO_MIRRORS[0]) -> dict[str, Any]:
    lp = get_hako_ledger_path(novel_dir)
    if lp.is_file():
        doc = cm.read_json_file(lp, exit_on_bad_json=cm.EXIT_CONFLICT)
        if not isinstance(doc, dict):
            raise HakoPublishError(cm.EXIT_CONFLICT, "INVALID_HAKO_LEDGER", f"Corrupt Hako ledger: {lp}")
        doc.setdefault("chapters", {})
        return doc
    return {
        "schema_version": 1,
        "novel_id": novel_id,
        "base_url": validate_hako_base_url(base_url),
        "series_id": None,
        "section": "truyen",
        "book_id": None,
        "chapters": {},
        "updated_at": cm.utc_now_iso(),
    }


def save_hako_ledger(novel_dir: Path, ledger: dict[str, Any]) -> str:
    _require(".." not in novel_dir.parts, "HAKO_LEDGER_SCOPE")
    novel_dir = novel_dir.absolute()
    _require(novel_dir.is_dir() and novel_dir.resolve() == novel_dir, "HAKO_LEDGER_SCOPE")
    _require(novel_dir.parent.name != "novels" or novel_dir.parts[-4:-2] != novel_dir.parts[-2:],
             "HAKO_LEDGER_SCOPE")
    lp = cm.assert_no_junction_escape(get_hako_ledger_path(novel_dir), novel_dir)
    lp.parent.mkdir(parents=True, exist_ok=True)
    ledger["updated_at"] = cm.utc_now_iso()
    return cm.atomic_write_json(lp, ledger)


def check_title_guard(local_title: str, remote_title: str | None, *, allow_title_change: bool = False) -> None:
    if not remote_title:
        return
    if local_title.strip() != remote_title.strip() and not allow_title_change:
        raise HakoPublishError(
            cm.EXIT_CONFLICT,
            "HAKO_TITLE_MISMATCH",
            f"Title Guard blocked update: local={local_title!r} != remote={remote_title!r} (pass --allow-title-change to confirm).",
        )


def reconcile_unknown_submit(
    ledger: dict[str, Any],
    remote_toc_chapters: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """A TOC is a hint only. Neither a title match nor absence authorizes retry."""
    return [
        {"chapter": key, "action": "KEEP_UNKNOWN_REQUIRE_READBACK",
         "matches": sum(1 for row in remote_toc_chapters if row.get("title") == item.get("title"))}
        for key, item in sorted(ledger.get("chapters", {}).items())
        if isinstance(item, dict) and item.get("sync_status") == "unknown_submit"
    ]


def _normalize_remote_notes(existing_remote_notes: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Validate and normalize remote note records (accepting Pull seed keys, rejecting empty/duplicate IDs)."""
    norm: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, r_item in enumerate(existing_remote_notes or []):
        raw_id = r_item.get("note_id") if r_item.get("note_id") is not None else r_item.get("remote_note_id")
        rid = str(raw_id or "").strip()
        if not rid:
            raise HakoPublishError(
                cm.EXIT_CONFLICT,
                "INVALID_REMOTE_NOTE_ID",
                f"Remote note record #{idx} has empty note_id/remote_note_id.",
            )
        if not rid.startswith("note"):
            rid = f"note{rid}"
        if rid in seen_ids:
            raise HakoPublishError(
                cm.EXIT_CONFLICT,
                "DUPLICATE_REMOTE_NOTE_ID",
                f"Duplicate remote note_id {rid!r} detected in ledger.",
            )
        seen_ids.add(rid)
        r_text = str(r_item.get("plain_text") if r_item.get("plain_text") is not None else (r_item.get("text") or "")).strip()
        r_sha = str(r_item.get("note_sha256") or hashlib.sha256(r_text.encode("utf-8")).hexdigest())
        norm.append({"note_id": rid, "plain_text": r_text, "note_sha256": r_sha})
    return norm


def plan_note_diff(
    chapter_num: int,
    chapter_text: str,
    existing_remote_notes: list[dict[str, Any]] | None = None,
    *,
    max_note_chars: int | None = None,
) -> NoteDiffPlan:
    """Diff canonical [[note: ...]] against remote Hako notes while reusing unchanged [note<id>] (0 orphan notes)."""
    try:
        local_spans = inline_notes.validate_inline_notes(
            chapter_text,
            max_note_chars=max_note_chars,
            chapter_id=chapter_num,
        )
    except inline_notes.InlineNoteError as exc:
        raise HakoPublishError(cm.EXIT_GATE_BLOCKED, exc.code, exc.message) from exc

    remote_list = _normalize_remote_notes(existing_remote_notes)
    hashes = [r["note_sha256"] for r in remote_list]
    _require(len(hashes) == len(set(hashes)) and not (hashes and len({sp.note_sha256 for sp in local_spans}) != len(local_spans)), "HAKO_AMBIGUOUS_NOTE_ID")
    used_remote_ids: set[str] = set()
    matched_local_indices: dict[int, dict[str, Any]] = {}

    preserved: list[dict[str, Any]] = []
    moved: list[dict[str, Any]] = []
    edited: list[dict[str, Any]] = []
    added: list[dict[str, Any]] = []
    deleted: list[dict[str, Any]] = []

    # Pass 1: exact text/sha match (preserve at same position, or move to new position reusing same note_id)
    for pos, sp in enumerate(local_spans):
        for r_pos, r_item in enumerate(remote_list):
            rid = str(r_item.get("note_id") or "")
            if not rid or rid in used_remote_ids:
                continue
            r_text = str(r_item.get("plain_text") or "").strip()
            r_sha = str(r_item.get("note_sha256") or hashlib.sha256(r_text.encode("utf-8")).hexdigest())
            if r_sha == sp.note_sha256:
                used_remote_ids.add(rid)
                matched_local_indices[pos] = r_item
                rec = {
                    "note_id": rid,
                    "local_index": sp.index,
                    "old_position": r_pos,
                    "new_position": pos,
                    "note_sha256": sp.note_sha256,
                    "plain_text": sp.plain_text,
                }
                if r_pos == pos:
                    preserved.append(rec)
                else:
                    moved.append(rec)
                break

    # Pass 2: positional edit reuse for remaining unmatched local notes paired with unused remote notes
    unmatched_remotes = [r for r in remote_list if str(r.get("note_id") or "") not in used_remote_ids]
    _require(len(unmatched_remotes) <= 1 or len(local_spans) == len(matched_local_indices), "HAKO_AMBIGUOUS_NOTE_EDIT")
    rem_cursor = 0
    for pos, sp in enumerate(local_spans):
        if pos in matched_local_indices:
            continue
        if rem_cursor < len(unmatched_remotes):
            r_item = unmatched_remotes[rem_cursor]
            rem_cursor += 1
            rid = str(r_item.get("note_id") or "")
            used_remote_ids.add(rid)
            edited.append(
                {
                    "note_id": rid,
                    "local_index": sp.index,
                    "old_text": str(r_item.get("plain_text") or ""),
                    "new_text": sp.plain_text,
                    "note_sha256": sp.note_sha256,
                }
            )
        else:
            added.append(
                {
                    "local_index": sp.index,
                    "plain_text": sp.plain_text,
                    "note_sha256": sp.note_sha256,
                }
            )

    for r_item in remote_list:
        rid = str(r_item.get("note_id") or "")
        if rid and rid not in used_remote_ids:
            deleted.append({"note_id": rid, "plain_text": str(r_item.get("plain_text") or "")})

    return NoteDiffPlan(
        chapter_num=chapter_num,
        preserved=preserved,
        moved=moved,
        edited=edited,
        added=added,
        deleted=deleted,
        orphan_created_count=0,
    )


def _parse_iso_utc(ts: str | None) -> datetime | None:
    if not ts:
        return None
    raw = ts.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _check_delete_scope(ledger, novel_id, base_url):
    _require(ledger.get("novel_id") == novel_id and ledger.get("base_url") == validate_hako_base_url(base_url),
             "HAKO_LEDGER_SCOPE")


def chapter_delete_preview(targets, plan, reason):
    """One selection, one official form per mapped non-conflicting chapter. Never submit a draft."""
    conflict_list = list(getattr(plan, "conflicts", None) or [])
    conflict_nums = {int(c["chapter_num"]) for c in conflict_list if "chapter_num" in c}
    mapped = {}
    for item in targets:
        number = int(item["chapter_num"])
        if number in conflict_nums:
            continue
        cid = str(item.get("chapter_id") or "").strip()
        _require(re.fullmatch(r"[1-9][0-9]*", cid) and mapped.get(number, cid) == cid,
                 "HAKO_DELETE_MAPPING")
        mapped[number] = cid
    _require(len(set(mapped.values())) == len(mapped), "HAKO_DELETE_DUPLICATE_ID")
    direct = {t["chapter_num"] for t in plan.direct_delete_targets}
    reason = reason.strip() or "N/a"
    _require(len(reason) <= 250, "HAKO_DELETE_REASON")
    return {
        "mode": "PREVIEW_ONLY", "plan_only": True, "remote_authorized": False, "drafts_only": True,
        "expected_topic_comments": len(mapped) - len(direct),
        "serial_forms": [
            {"chapter_num": n, "chapter_id": mapped[n], "delete_reason": reason,
             "expected": "DIRECT" if n in direct else "MOD_REQUEST"}
            for n in sorted(mapped)
        ],
        "stopped_conflicts": conflict_list,
    }


def _normalize_delete_item_conflict(
    item: dict[str, Any],
    *,
    ch_num: int,
    cid: str,
    title: str,
) -> dict[str, Any] | None:
    reasons: list[str] = []
    detail: dict[str, Any] = {"chapter_num": ch_num, "chapter_id": cid, "title": title}
    if item.get("remote_title") is not None:
        rt = str(item["remote_title"])
        if rt.strip() != title.strip():
            reasons.append("title_mismatch")
            detail["remote_title"] = rt
    if item.get("expected_title") is not None:
        et = str(item["expected_title"])
        if et.strip() != title.strip():
            if "title_mismatch" not in reasons:
                reasons.append("title_mismatch")
            detail["expected_title"] = et
    if item.get("expected_order") is not None and item.get("remote_order") is not None:
        if item["expected_order"] != item["remote_order"]:
            reasons.append("order_mismatch")
            detail["expected_order"] = item["expected_order"]
            detail["remote_order"] = item["remote_order"]
    if not reasons:
        return None
    detail["reason"] = ",".join(reasons)
    return detail


def plan_smart_delete(
    targets: list[dict[str, Any]],
    *,
    now_utc: datetime | None = None,
    volume_total_chapters: int | None = None,
    volume_chapter_ids: set[str] | None = None,
    volume_url: str | None = None,
    base_url: str = DEFAULT_HAKO_MIRRORS[0],
    reason: str = "",
) -> DeletePlan:
    """Enforce Hako Smart Delete Router (< 24h direct; >= 24h Topic 1610 consolidated without whole-volume accident)."""
    if not targets:
        raise HakoPublishError(cm.EXIT_USAGE, "EMPTY_DELETE_TARGETS", "Specify at least one chapter target to delete.")
    now = now_utc or datetime.now(timezone.utc)
    norm_base = validate_hako_base_url(base_url)
    topic_url = f"{norm_base}{HAKO_SELECTORS['topic_1610_path']}"

    # Deduplicate targets by (chapter_num, chapter_id) so duplicate rows can NEVER inflate count to whole volume!
    dedup_by_num: dict[int, dict[str, Any]] = {}
    conflicts: list[dict[str, Any]] = []
    seen_conflict_nums: set[int] = set()
    for item in targets:
        ch_num = int(item["chapter_num"])
        cid = str(item.get("chapter_id") or "").strip()
        if ch_num in dedup_by_num:
            prev_cid = dedup_by_num[ch_num]["chapter_id"]
            _require(not cid or not prev_cid or cid == prev_cid, "HAKO_DELETE_MAPPING")
            continue
        title = str(item.get("title") or f"Chương {ch_num}")
        conflict = _normalize_delete_item_conflict(item, ch_num=ch_num, cid=cid, title=title)
        if conflict is not None:
            if ch_num not in seen_conflict_nums:
                seen_conflict_nums.add(ch_num)
                conflicts.append(conflict)
            continue
        age_h = item.get("age_hours")
        if age_h is None:
            pub_dt = _parse_iso_utc(item.get("published_at"))
            age_h = ((now - pub_dt).total_seconds() / 3600.0) if pub_dt is not None else 9999.0
        _require(0 <= float(age_h) < float("inf"), "HAKO_DELETE_INVALID_AGE")
        dedup_by_num[ch_num] = {
            "chapter_num": ch_num,
            "chapter_id": cid,
            "title": title,
            "url": str(item.get("url") or f"{norm_base}/truyen/0/c{item.get('chapter_id') or 0}"),
            "age_hours": float(age_h),
        }

    direct_targets: list[dict[str, Any]] = []
    mod_targets: list[dict[str, Any]] = []
    for ch_num in sorted(dedup_by_num):
        rec = dedup_by_num[ch_num]
        if float(rec["age_hours"]) < DEFAULT_DELETE_DIRECT_HOURS:
            direct_targets.append(rec)
        else:
            mod_targets.append(rec)

    target_nums = sorted(dedup_by_num.keys())
    if not target_nums:
        return DeletePlan(
            adapter_name="hako",
            action="CONFLICT_STOPPED",
            comment_count=0,
            deletes_whole_volume=False,
            target_chapters=[],
            comments=[],
            direct_delete_targets=[],
            result_state_on_apply="blocked_conflict",
            conflicts=conflicts,
        )
    reason_line = f"Lý do: {reason.strip()}" if reason.strip() else "Lý do: Dọn chương/đăng lại bản sửa."

    if not mod_targets:
        return DeletePlan(
            adapter_name="hako",
            action="DIRECT_DELETE",
            comment_count=0,
            deletes_whole_volume=False,
            target_chapters=target_nums,
            comments=[],
            direct_delete_targets=direct_targets,
            result_state_on_apply="deleted",
            conflicts=conflicts,
        )

    mod_ids = {t["chapter_id"] for t in mod_targets if t["chapter_id"]}
    # Whole-volume delete requires EXPLICIT volume_chapter_ids membership match (never infer from count alone!)
    if volume_chapter_ids is not None:
        norm_vol_ids = {str(x).strip() for x in volume_chapter_ids if str(x).strip()}
        exact_vol_match = bool(norm_vol_ids) and len(mod_ids) == len(mod_targets) and mod_ids == norm_vol_ids
    else:
        exact_vol_match = False
    is_whole_volume = exact_vol_match and not direct_targets and not conflicts and bool(volume_url)
    if is_whole_volume:
        body = (
            f"Nhờ Mod xóa giúp toàn bộ tập ({len(mod_targets)} chương):\n"
            f"- Link tập: {volume_url}\n"
            f"{reason_line}"
        )
        return DeletePlan(
            adapter_name="hako",
            action="MOD_TOPIC_1610_VOLUME",
            comment_count=1,
            deletes_whole_volume=True,
            target_chapters=target_nums,
            comments=[{"topic_url": topic_url, "body": body, "chapters": [t["chapter_num"] for t in mod_targets]}],
            direct_delete_targets=[],
            result_state_on_apply="delete_requested_mod",
            conflicts=conflicts,
        )

    if len(mod_targets) <= 3:
        comments = [
            {
                "topic_url": topic_url,
                "chapters": [t["chapter_num"]],
                "body": f"Nhờ Mod xóa giúp chương {t['chapter_num']} ({t['title']}):\n- {t['url']}\n{reason_line}",
            }
            for t in mod_targets
        ]
        return DeletePlan(
            adapter_name="hako",
            action="MOD_TOPIC_1610_CHAPTERS",
            comment_count=len(comments),
            deletes_whole_volume=False,
            target_chapters=target_nums,
            comments=comments,
            direct_delete_targets=direct_targets,
            result_state_on_apply="delete_requested_mod",
            conflicts=conflicts,
        )

    # >= 4 chapters that are a sub-range of a volume -> EXACTLY ONE consolidated Topic 1610 comment, NEVER whole volume!
    lines = [
        f"Nhờ Mod xóa giúp {len(mod_targets)} chương (chỉ xóa đúng các chương sau, KHÔNG xóa cả tập):"
    ]
    for t in sorted(mod_targets, key=lambda x: x["chapter_num"]):
        lines.append(f"- Chương {t['chapter_num']}: {t['url']}")
    lines.append(reason_line)
    return DeletePlan(
        adapter_name="hako",
        action="MOD_TOPIC_1610_CONSOLIDATED_RANGE",
        comment_count=1,
        deletes_whole_volume=False,
        target_chapters=target_nums,
        comments=[
            {
                "topic_url": topic_url,
                "chapters": [t["chapter_num"] for t in mod_targets],
                "body": "\n".join(lines),
            }
        ],
        direct_delete_targets=direct_targets,
        result_state_on_apply="delete_requested_mod",
        conflicts=conflicts,
    )


def export_publish_bundle(
    workspace: Path,
    *,
    novel_id: str,
    batch_id: str | None = None,
    edition_id: str | None = None,
    chapters: list[dict[str, Any]],
    out_dir: Path,
    note_mode: str = "keep",
) -> dict[str, Any]:
    """Create a deterministic Cloud -> PC publish_bundle.json + chapter files (validate 100% before writing any file).

    Preserves author notes and scene breaks by default; keeps translator inline notes via inline_notes.py.
    Produces a local bundle only (never authorizes or asserts remote publication).
    """
    prepared: list[tuple[str, bytes, str, dict[str, Any], dict[str, Any]]] = []
    seen_nums: set[int] = set()
    for item in sorted(chapters, key=lambda x: int(x["chapter_num"])):
        ch_num = int(item["chapter_num"])
        _require(ch_num > 0 and ch_num not in seen_nums, "HAKO_DUPLICATE")
        seen_nums.add(ch_num)
        title = str(item["title"])
        text = str(item["text"])
        try:
            note_info = inline_notes.extract_chapter_note_manifest(ch_num, title, text, max_note_chars=None)
            rendered_text, _ = inline_notes.render_notes_for_text(text, mode=note_mode)
        except inline_notes.InlineNoteError as exc:
            raise HakoPublishError(cm.EXIT_GATE_BLOCKED, exc.code, exc.message) from exc
        fname = f"ch_{ch_num:04d}.txt"
        ch_bytes = rendered_text.encode("utf-8")
        ch_sha = hashlib.sha256(ch_bytes).hexdigest()
        prepared.append(
            (
                fname,
                ch_bytes,
                ch_sha,
                note_info,
                {
                    "chapter_num": ch_num,
                    "title": title,
                    "file": fname,
                    "sha256": ch_sha,
                    "note_count": note_info["note_count"],
                    "chapter_id": item.get("chapter_id"),
                },
            )
        )

    _require(not out_dir.is_symlink(), "HAKO_OUTPUT_EXISTS")
    if out_dir.exists():
        _require(out_dir.is_dir() and not any(cm.work_members(out_dir)), "HAKO_OUTPUT_EXISTS")
    else:
        out_dir.mkdir(parents=True, exist_ok=False)
    bundle_chapters: list[dict[str, Any]] = []
    manifest_chapters: list[dict[str, Any]] = []
    for fname, ch_bytes, _exp_sha, note_info, b_entry in prepared:
        written_sha = cm.atomic_write_bytes(out_dir / fname, ch_bytes, verify_readback=True)
        b_entry["sha256"] = written_sha
        manifest_chapters.append(note_info)
        bundle_chapters.append(b_entry)

    manifest_doc: dict[str, Any] = {
        "schema_version": 1,
        "novel_id": novel_id,
        "batch_id": batch_id,
        "edition_id": edition_id,
        "note_mode": note_mode,
        "total_notes": sum(c["note_count"] for c in manifest_chapters),
        "chapters": manifest_chapters,
    }
    manifest_sha = cm.atomic_write_json(out_dir / "export_manifest.json", manifest_doc)

    bundle_doc: dict[str, Any] = {
        "schema_version": 1,
        "adapter": "hako",
        "bundle_state": "LOCAL_BUNDLE",
        "novel_id": novel_id,
        "batch_id": batch_id,
        "edition_id": edition_id,
        "note_mode": note_mode,
        "created_at": cm.utc_now_iso(),
        "export_manifest_sha256": manifest_sha,
        "chapters": bundle_chapters,
    }
    bundle_sha = cm.atomic_write_json(out_dir / "publish_bundle.json", bundle_doc)
    return {
        "status": "OK",
        "bundle_state": "LOCAL_BUNDLE",
        "remote_authorized": False,
        "operation": "publish.hako.export-bundle",
        "out_dir": str(out_dir),
        "bundle_path": str(out_dir / "publish_bundle.json"),
        "bundle_sha256": bundle_sha,
        "export_manifest_sha256": manifest_sha,
        "chapter_count": len(bundle_chapters),
        "total_notes": manifest_doc["total_notes"],
    }


class HakoPublisherAdapter(PublisherAdapter):
    adapter_name = "hako"

    def doctor(self, workspace: Path) -> dict[str, Any]:
        cfg = load_hako_config(workspace)
        pw_ok = check_playwright_available()
        return {
            "status": "OK",
            "adapter": "hako",
            "playwright_installed": pw_ok,
            "write_gate": "explicit --apply with exact scoped packet (preview and local bundles are read-only)",
            "base_url": cfg["base_url"],
            "browser_profile_dir": cfg["browser_profile_dir"],
            "selectors_verified_p2a": len(HAKO_SELECTORS),
            "unverified_write_unknowns": list(UNVERIFIED_WRITE_UNKNOWNS),
            "install_hint": None if pw_ok else 'pip install ".[hako]" && playwright install chromium',
        }

    def plan_sync(
        self,
        workspace: Path,
        *,
        novel_id: str,
        chapters: list[dict[str, Any]],
        allow_title_change: bool = False,
        max_note_chars: int | None = None,
    ) -> SyncPlan:
        cfg = load_hako_config(workspace)
        eff_max_notes = max_note_chars if max_note_chars is not None else cfg.get("max_note_chars")
        novel_dir = cm.get_novel_dir(workspace, novel_id)
        ledger = load_hako_ledger(novel_dir, novel_id=novel_id, base_url=cfg["base_url"])
        ops: list[dict[str, Any]] = []
        warnings: list[str] = []
        ledger_chapters = ledger.get("chapters", {})
        for item in sorted(chapters, key=lambda x: int(x["chapter_num"])):
            ch_num = int(item["chapter_num"])
            title = str(item["title"])
            text = str(item["text"])
            ch_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
            existing = ledger_chapters.get(str(ch_num)) or {}
            if existing.get("sync_status") == "deleted":
                existing = {}
            _require(existing.get("sync_status") != "pending_request", "HAKO_REQUEST_EXISTS")
            if existing.get("sync_status") == "unknown_submit":
                raise HakoPublishError(
                    cm.EXIT_CONFLICT,
                    "HAKO_UNKNOWN_SUBMIT_RECONCILE_REQUIRED",
                    f"Chapter {ch_num} is in 'unknown_submit'; reconcile against remote TOC before creating or updating.",
                )
            check_title_guard(title, existing.get("title"), allow_title_change=allow_title_change)
            note_plan = plan_note_diff(
                ch_num,
                text,
                existing.get("remote_notes") or [],
                max_note_chars=eff_max_notes,
            )
            if existing.get("chapter_id"):
                action = "NOOP" if (existing.get("title") == title and existing.get("content_sha256") == ch_sha and not note_plan.added and not note_plan.edited and not note_plan.deleted and not note_plan.moved) else "UPDATE"
            else:
                action = "UNMAPPED"
                warnings.append(f"Chapter {ch_num}: verify series, book, ID and remote content before adoption.")
            ops.append(
                {
                    "chapter_num": ch_num,
                    "action": action,
                    "chapter_id": existing.get("chapter_id"),
                    "title": title,
                    "content_sha256": ch_sha,
                    "note_diff": note_plan.to_dict(),
                }
            )
        return SyncPlan(
            adapter_name="hako",
            novel_id=novel_id,
            base_url=cfg["base_url"],
            dry_run=True,
            operations=ops,
            warnings=warnings,
        )

    def plan_delete(
        self,
        targets: list[dict[str, Any]],
        *,
        volume_total_chapters: int | None = None,
        volume_chapter_ids: set[str] | None = None,
        volume_url: str | None = None,
        reason: str = "",
        base_url: str = DEFAULT_HAKO_MIRRORS[0],
        now_utc: datetime | None = None,
    ) -> DeletePlan:
        return plan_smart_delete(
            targets,
            now_utc=now_utc,
            volume_total_chapters=volume_total_chapters,
            volume_chapter_ids=volume_chapter_ids,
            volume_url=volume_url,
            base_url=base_url,
            reason=reason,
        )


def _load_chapters_from_reader(
    workspace: Path,
    novel_id: str,
    batch_id: str | None,
    chapters_spec: str | None,
    *,
    edition_id: str | None = None,
    reader_bytes_override: bytes | None = None,
) -> list[dict[str, Any]]:
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    profile = cm.load_novel_profile(workspace, novel_dir)
    wanted_list = cm.parse_chapter_selection(chapters_spec) if chapters_spec else None
    wanted = set(wanted_list) if wanted_list is not None else None
    if reader_bytes_override is not None:
        slices = cm.parse_chapters_from_bytes(reader_bytes_override, profile, mode="reader")
    elif hasattr(cm, "reader_chapters"):
        try:
            slices = cm.reader_chapters(
                novel_dir,
                profile,
                wanted_list,
                edition_id=edition_id,
                batch_id=batch_id,
            )
        except cm.NWUError as exc:
            is_missing = ("MISSING" in exc.code or "NOT_FOUND" in exc.code) and "CHAPTER" in exc.code
            code = "HAKO_MISSING_REQUESTED_CHAPTERS" if is_missing else exc.code
            raise HakoPublishError(exc.exit_code, code, exc.message, exc.details) from exc
    else:
        if batch_id is None:
            raise HakoPublishError(
                cm.EXIT_USAGE,
                "HAKO_BATCH_REQUIRED",
                "Specify --batch when reader_chapters helper is unavailable.",
            )
        batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=True)
        reader_path = cm.assert_no_junction_escape(batch_dir / "Reader_CURRENT.txt", batch_dir)
        slices = cm.parse_chapters_from_bytes(cm.read_bytes_strict(reader_path), profile, mode="reader")
    out: list[dict[str, Any]] = []
    found_nums: set[int] = set()
    for sl in slices:
        if wanted is not None and sl.chapter_num not in wanted:
            continue
        txt = sl.raw_bytes.decode("utf-8", errors="strict")
        lines = txt.splitlines()
        title = lines[0].strip() if lines else f"Chương {sl.chapter_num}"
        out.append({"chapter_num": sl.chapter_num, "title": title, "text": txt})
        found_nums.add(sl.chapter_num)
    if wanted is not None:
        missing = sorted(wanted - found_nums)
        if missing:
            raise HakoPublishError(
                cm.EXIT_IO,
                "HAKO_MISSING_REQUESTED_CHAPTERS",
                f"Requested chapter(s) {missing} missing from Reader_CURRENT.txt.",
            )
    if not out:
        raise HakoPublishError(cm.EXIT_IO, "NO_MATCHING_CHAPTERS", "No matching chapters found in Reader_CURRENT.txt.")
    return out


def _require(
    ok: Any,
    code: str,
    message: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    if not ok:
        raise HakoPublishError(
            cm.EXIT_CONFLICT,
            code,
            message or "Stopped. Verify scope and readback before any further submit.",
            details,
        )


def trial_reserve(folder: Path, step: str, digest: str, initial: dict[str, list[str]]) -> None:
    """Durable create budget. Reservations survive crashes, deletion and fresh sessions."""
    _require(step in ("V", "A", "BC") and re.fullmatch("[0-9a-f]{64}", digest) and initial,
             "HAKO_UNKNOWN_TRIAL")
    previous = {"V": [], "A": ["V"], "BC": ["V", "A", "delete-A"]}[step]
    for key in previous:
        receipt = folder / f"{key}.ok.json"
        _require(receipt.is_file() and not receipt.is_symlink(), "HAKO_MISSING_RECEIPT")
        proof = json.loads(receipt.read_bytes())
        _require(proof.get("packet") == digest and proof.get("step") == key and proof.get("verified") is True
                 and proof.get("baseline") == _digest(initial), "HAKO_INVALID_RECEIPT")
        if key != "delete-A":
            _require((folder / f"{key}.reserved").is_file(), "HAKO_MISSING_RESERVATION")
    path = folder / f"{step}.reserved"
    _require(not path.exists() and not (folder / f"{step}.ok.json").exists(), "HAKO_BUDGET_SPENT")
    if step != "BC":
        _require(not (folder / "BC.reserved").exists(), "HAKO_BUDGET_SPENT")
    try:
        with path.open("x", encoding="ascii") as f:
            json.dump({"packet": digest, "baseline": _digest(initial), "step": step,
                       "count": {"V": 0, "A": 1, "BC": 2}[step]}, f)
            f.flush()
            os.fsync(f.fileno())
    except FileExistsError:
        _require(False, "HAKO_BUDGET_SPENT")


def trial_target(initial, current, parent, cid, proof, kind, *, deleting=False, anchors=None):
    """Reject every original ID, missing receipt, changed order or unexpected membership."""
    originals = set(initial).union(*(set(v) for v in initial.values()))
    _require(proof and proof.get("id") == cid and proof.get("kind") == kind
             and proof.get("status") == "created" and cid not in originals
             and proof.get("run") and proof.get("marker") and proof.get("series")
             and re.fullmatch("[a-f0-9]{64}", proof.get("sha256", "")), "HAKO_TARGET_UNPROVEN")
    _require([k for k in current if k in initial] == list(initial)
             and all([x for x in current[k] if x in originals] == v for k, v in initial.items()),
             "HAKO_ORIGINAL_DRIFT")
    if kind == "chapter":
        _require(cid in current.get(parent, ()) and sum(v.count(cid) for v in current.values()) == 1,
                 "HAKO_WRONG_PARENT")
    elif kind == "book":
        _require(cid in current and (not deleting or not current[cid]), "HAKO_BOOK_NOT_EMPTY")
    else:
        _require(kind == "note" and parent == proof.get("parent") and parent not in originals
                 and any(parent in v for v in current.values()) and (not deleting or anchors == 0),
                 "HAKO_NOTE_ATTACHED")


def prove_created(*, initial, prior, current, created, expected, observed):
    """Check the server creation receipt against an independent, ordered readback."""
    _require(expected and expected == observed and expected.get("status") == "created"
             and all(expected.get(k) for k in ("series", "parent", "kind", "run", "marker"))
             and re.fullmatch("[a-f0-9]{64}", expected.get("sha256", "")), "HAKO_CREATION_UNPROVEN")
    cid = expected.get("id")
    _require(prior == initial and cid in created and len(created) in (1, 2) and current == prior + created
             and len(current) == len(set(current)) and not set(initial).intersection(created)
             and all(re.fullmatch("[1-9][0-9]*", x) for x in created), "HAKO_CREATION_CONFLICT")
    return cid


def batch_txt(rows: list[tuple[str, str]]) -> bytes:
    """Lossless plain-text create only. Never reinterpret a body line as a heading."""
    _require(1 <= len(rows) <= 20, "HAKO_BATCH_COUNT")
    seen: set[str] = set()
    parts = []
    for title, body in rows:
        body = body.replace("\r\n", "\n")
        _require(title.strip() == title and title and title.casefold() not in seen and
                 len(title.splitlines()) == 1 and "***" not in title and "\ufeff" not in title,
                 "HAKO_BATCH_TITLE")
        seen.add(title.casefold())
        _require(body.strip() and "\r" not in body and "\ufeff" not in body and
                 not any(line.lstrip().startswith("***") for line in body.splitlines()) and
                 not re.search(r"<[a-zA-Z/]|\[\[?note", body, re.I), "HAKO_BATCH_LOSSY")
        parts.append(f"*** {title}\n{body}")
    raw = ("\n\n".join(parts) + "\n").encode("utf-8")
    _require(len(raw) <= 5_000_000, "HAKO_BATCH_SIZE")
    return raw


_PROTECTED_HTML_RE = re.compile(r"""<(?:[^>"']|"[^"]*"|'[^']*')*>|&[^;\s<]+;|\[note[^\]]*\]""", re.IGNORECASE)
_NOTE_ANCHOR_ANY_RE = re.compile(r"\[note[^\]]*\]", re.IGNORECASE)
_NOTE_ANCHOR_ID_RE = re.compile(r"\[note(\d+)\]")
_BLOCK_BREAK_LEFT_RE = re.compile(r"(?:\r?\n|</(?:p|div|li|blockquote|h[1-6])>|<hr\s*/?>)", re.IGNORECASE)
_BLOCK_BREAK_RIGHT_RE = re.compile(r"(?:\r?\n|<(?:p|div|li|blockquote|h[1-6])(?:\s|>)|<hr\s*/?>)", re.IGNORECASE)
_HTML_DIFF_TOKEN_RE = re.compile(
    r"""<(?:[^>"']|"[^"]*"|'[^']*')*>|\[note\d+\]|&[^;\s<]+;|\r?\n|[ \t]+|[^\s<&\[>]+|.""",
    re.IGNORECASE | re.DOTALL,
)
_DEFAULT_DELTA_CONTEXT_CHARS = 48
_MAX_DELTA_CONTEXT_CHARS = 240
_MAX_REMOTE_DELTA_CHARS = 65_536


def _find_all_overlapping(haystack: str, needle: str) -> list[int]:
    if not needle:
        return []
    hits: list[int] = []
    pos = 0
    while True:
        idx = haystack.find(needle, pos)
        if idx < 0:
            break
        hits.append(idx)
        pos = idx + 1
    return hits


def _excerpt(text: str, start: int, end: int, radius: int = _DEFAULT_DELTA_CONTEXT_CHARS) -> str:
    n = len(text)
    s = max(0, min(start, n))
    e = max(s, min(end, n))
    lo = max(0, s - radius)
    hi = min(n, e + radius)
    prefix = "..." if lo > 0 else ""
    suffix = "..." if hi < n else ""
    return f"{prefix}{text[lo:hi]}{suffix}"


def _locate_drift_excerpt(
    current_content: str,
    left_context: str,
    new: str,
    right_context: str,
    after_offset: int,
    radius: int = _DEFAULT_DELTA_CONTEXT_CHARS,
) -> str:
    if not current_content:
        return ""
    if new and len(new) >= 4:
        idx = current_content.find(new)
        if idx >= 0:
            return _excerpt(current_content, idx, idx + len(new), radius)
    lc_probe = left_context[-16:] if len(left_context) > 16 else left_context
    if len(lc_probe.strip()) >= 4:
        idx = current_content.find(lc_probe)
        if idx >= 0:
            return _excerpt(current_content, idx, idx + len(lc_probe) + max(len(new), 16), radius)
    rc_probe = right_context[:16] if len(right_context) > 16 else right_context
    if len(rc_probe.strip()) >= 4:
        idx = current_content.find(rc_probe)
        if idx >= 0:
            return _excerpt(current_content, max(0, idx - max(len(new), 16)), idx + len(rc_probe), radius)
    anchor = max(0, min(after_offset, len(current_content)))
    return _excerpt(current_content, anchor, min(len(current_content), anchor + max(len(new), 16)), max(radius, 80))


def _extract_hunk_context(
    text: str,
    start: int,
    end: int,
    *,
    default_ctx: int = _DEFAULT_DELTA_CONTEXT_CHARS,
    max_ctx: int = _MAX_DELTA_CONTEXT_CHARS,
) -> tuple[str, str, bool]:
    n = len(text)
    mid = text[start:end]
    win_l = max(0, start - default_ctx)
    left = win_l
    left_breaks = list(_BLOCK_BREAK_LEFT_RE.finditer(text, win_l, start))
    if left_breaks and left_breaks[-1].end() < start:
        left = left_breaks[-1].end()

    win_r = min(n, end + default_ctx)
    right = win_r
    right_break = _BLOCK_BREAK_RIGHT_RE.search(text, end, win_r)
    if right_break and right_break.start() > end:
        right = right_break.start()

    if left == start and right == end and not mid:
        left = win_l
        right = win_r

    min_left = max(0, start - max_ctx)
    max_right = min(n, end + max_ctx)
    while True:
        needle = text[left:right]
        hits = _find_all_overlapping(text, needle) if needle else []
        if len(hits) == 1:
            return text[left:start], text[end:right], True
        if left <= min_left and right >= max_right:
            return text[left:start], text[end:right], False
        left = max(min_left, left - default_ctx)
        right = min(max_right, right + default_ctx)


def verify_outside_spans_unchanged(
    before_text: str,
    after_text: str,
    hunks: list[dict[str, Any]],
) -> bool:
    """Deterministically verify every character outside the recorded hunks is unchanged."""
    ordered = sorted(hunks, key=lambda h: (int(h["before_offset"]), int(h["before_offset"]) + len(str(h["before"]))))
    out: list[str] = []
    cursor = 0
    for h in ordered:
        old = str(h["before"])
        new = str(h["after"])
        sb = int(h["before_offset"])
        eb = sb + len(old)
        if sb < cursor or eb > len(before_text):
            return False
        if before_text[sb:eb] != old:
            return False
        out.append(before_text[cursor:sb])
        out.append(new)
        cursor = eb
    out.append(before_text[cursor:])
    return "".join(out) == after_text


def _tokenize_with_offsets(text: str, base_offset: int) -> tuple[list[str], list[int]]:
    tokens: list[str] = []
    starts: list[int] = []
    for m in _HTML_DIFF_TOKEN_RE.finditer(text):
        tokens.append(m.group(0))
        starts.append(base_offset + m.start())
    starts.append(base_offset + len(text))
    return tokens, starts


def _diff_html_content_spans(before: str, after: str) -> list[list[Any]]:
    """Compute minimal HTML/note-aware [start_before, end_before, old, new] spans."""
    if before == after:
        return []
    lb, la = len(before), len(after)
    pref = 0
    suff = 0
    if lb > 4096 or la > 4096:
        min_len = min(lb, la)
        while pref < min_len and before[pref] == after[pref]:
            pref += 1
        # ASCII P->p stays 1-to-1 across all Unicode codepoints (never shifts indices).
        norm_p = before.replace("P", "p")
        nl_p = before.rfind("\n", 0, pref)
        tag_p = norm_p.rfind("</p>", 0, pref)
        bound_p = max(nl_p + 1 if nl_p >= 0 else 0, tag_p + 4 if tag_p >= 0 else 0)
        pref = min(pref, bound_p)
        min_rem = min(lb - pref, la - pref)
        while suff < min_rem and before[lb - 1 - suff] == after[la - 1 - suff]:
            suff += 1
        tail_start = lb - suff
        nl_s = before.find("\n", tail_start)
        tag_s = norm_p.find("</p>", tail_start)
        bounds: list[int] = []
        if nl_s >= 0:
            bounds.append(nl_s + 1)
        if tag_s >= 0:
            bounds.append(tag_s + 4)
        suff = (lb - min(bounds)) if bounds else 0
    mid_b = before[pref : lb - suff]
    mid_a = after[pref : la - suff]
    tok_b, starts_b = _tokenize_with_offsets(mid_b, pref)
    tok_a, starts_a = _tokenize_with_offsets(mid_a, pref)
    sm = difflib.SequenceMatcher(a=tok_b, b=tok_a, autojunk=False)
    raw_ops = [op for op in sm.get_opcodes() if op[0] != "equal"]
    merged: list[tuple[int, int, int, int]] = []
    for _tag, i1, i2, j1, j2 in raw_ops:
        if merged:
            pi1, pi2, pj1, pj2 = merged[-1]
            gap_toks = tok_b[pi2:i1]
            if (
                len(gap_toks) <= 2
                and all(
                    len(t) <= 3
                    and not t.startswith("<")
                    and not t.lower().startswith("[note")
                    and "\n" not in t
                    for t in gap_toks
                )
            ):
                merged[-1] = (pi1, i2, pj1, j2)
                continue
        merged.append((i1, i2, j1, j2))
    spans: list[list[Any]] = []
    for i1, i2, j1, j2 in merged:
        sb, eb = starts_b[i1], starts_b[i2]
        sa, ea = starts_a[j1], starts_a[j2]
        old = before[sb:eb]
        new = after[sa:ea]
        if old != new:
            spans.append([sb, eb, old, new])
    check_hunks = [{"before_offset": s, "before": o, "after": n} for s, _e, o, n in spans]
    if not verify_outside_spans_unchanged(before, after, check_hunks):
        return [[pref, lb - suff, mid_b, mid_a]]
    return spans


def build_remote_delta(
    before_row: dict[str, str],
    after_row: dict[str, str],
    *,
    target: dict[str, Any],
    spans: list[list[Any]] | list[tuple[int, int, str, str]] | None = None,
    reason: str = "",
    operation: str = "",
    run_id: str | None = None,
) -> dict[str, Any] | None:
    """Build compact latest remote-editor before/after delta (never full chapter text or a Reader delta)."""
    fields = ("chapter_id", "title", "complete", "content")
    b = {k: str(before_row[k]) for k in fields}
    a = {k: str(after_row[k]) for k in fields}
    if b == a:
        return None
    before_content = b["content"]
    after_content = a["content"]
    if before_content == after_content:
        raw_spans: list[list[Any]] = []
    elif spans is not None:
        raw_spans = [[int(s), int(e), str(o), str(n)] for s, e, o, n in spans if str(o) != str(n)]
    else:
        raw_spans = _diff_html_content_spans(before_content, after_content)

    raw_spans.sort(key=lambda x: (x[0], x[1]))
    total_chars = sum(len(o) + len(n) for _, _, o, n in raw_spans)
    omitted_reason: str | None = None
    hunks: list[RemoteEditHunk] = []
    if total_chars > _MAX_REMOTE_DELTA_CHARS:
        omitted_reason = "delta_exceeds_size_limit"
    else:
        shift = 0
        for sb, eb, old, new in raw_spans:
            sa = sb + shift
            ea = sa + len(new)
            lc, rc, uniq = _extract_hunk_context(after_content, sa, ea)
            hunks.append(
                RemoteEditHunk(
                    before=old,
                    after=new,
                    left_context=lc,
                    right_context=rc,
                    before_offset=sb,
                    after_offset=sa,
                    unique_in_after=uniq,
                )
            )
            shift += len(new) - len(old)

    norm_target = {
        "site": str(target.get("site") or ""),
        "series_id": str(target.get("series_id") or ""),
        "book_id": str(target.get("book_id") or ""),
        "chapter_id": str(target.get("chapter_id") or b["chapter_id"]),
        "chapter_num": target.get("chapter_num"),
    }
    delta = RemoteEditDelta(
        target=norm_target,
        before_sha256=_digest(b),
        after_sha256=_digest(a),
        before_content_sha256=hashlib.sha256(before_content.encode("utf-8")).hexdigest(),
        after_content_sha256=hashlib.sha256(after_content.encode("utf-8")).hexdigest(),
        hunks=hunks,
        source="remote_editor",
        operation=str(operation or ""),
        reason=str(reason or ""),
        run_id=str(run_id) if run_id is not None else None,
        recorded_at=cm.utc_now_iso(),
        title={"before": b["title"], "after": a["title"]} if b["title"] != a["title"] else None,
        complete={"before": b["complete"], "after": a["complete"]} if b["complete"] != a["complete"] else None,
        omitted_reason=omitted_reason,
    ).to_dict()
    if omitted_reason is None:
        _require(
            verify_outside_spans_unchanged(before_content, after_content, delta["hunks"]),
            "HAKO_READBACK_MISMATCH",
        )
    return delta


def build_edited_segments(
    after_content: str,
    hunks: list[dict[str, Any]],
    *,
    context_chars: int = _DEFAULT_DELTA_CONTEXT_CHARS,
) -> list[dict[str, Any]]:
    """Build compact readback excerpts covering only the edited segments (never the full chapter)."""
    segments: list[dict[str, Any]] = []
    for h in hunks:
        sa = int(h["after_offset"])
        new = str(h["after"])
        ea = sa + len(new)
        segments.append(
            {
                "before": str(h["before"]),
                "after": new,
                "after_offset": sa,
                "readback_excerpt": _excerpt(after_content, sa, ea, context_chars),
            }
        )
    return segments


def plan_remote_undo(
    delta: dict[str, Any],
    current_row: dict[str, str],
    *,
    expected_target: dict[str, Any] | None = None,
    existing_note_ids: set[str] | None = None,
    context_chars: int = _DEFAULT_DELTA_CONTEXT_CHARS,
) -> RemoteUndoPlan:
    """Plan selective undo of the latest remote-editor delta; revert only certain hunks and quote unresolved ones."""
    if not isinstance(delta, dict) or delta.get("source") != "remote_editor":
        raise HakoPublishError(
            cm.EXIT_CONFLICT,
            "HAKO_INVALID_REMOTE_DELTA",
            "Undo requires a delta captured directly from the remote editor, not a Reader delta.",
        )
    _require(
        isinstance(current_row, dict) and {"chapter_id", "title", "complete", "content"} <= set(current_row),
        "HAKO_SCOPE",
    )
    tgt = delta.get("target")
    _require(
        isinstance(tgt, dict) and str(tgt.get("chapter_id") or "") == str(current_row["chapter_id"]),
        "HAKO_DELTA_TARGET_MISMATCH",
    )
    if expected_target:
        for k, v in expected_target.items():
            if v is not None and str(tgt.get(k) or "") != str(v):
                raise HakoPublishError(
                    cm.EXIT_CONFLICT,
                    "HAKO_DELTA_TARGET_MISMATCH",
                    f"Delta target mismatch on {k}: delta={tgt.get(k)!r} != expected={v!r}.",
                )

    cid = str(current_row["chapter_id"])
    current_content = str(current_row["content"])
    current_title = str(current_row["title"])
    current_complete = str(current_row["complete"])
    current_content_sha = hashlib.sha256(current_content.encode("utf-8")).hexdigest()
    exact_before = bool(delta.get("before_content_sha256")) and current_content_sha == delta.get("before_content_sha256")
    exact_after = bool(delta.get("after_content_sha256")) and current_content_sha == delta.get("after_content_sha256")

    unresolved: list[dict[str, Any]] = []
    revertible_raw: list[dict[str, Any]] = []
    already_reverted: list[dict[str, Any]] = []

    title_change: dict[str, Any] | None = None
    cand_title = current_title
    if isinstance(delta.get("title"), dict):
        tb, ta = str(delta["title"]["before"]), str(delta["title"]["after"])
        if tb != ta:
            if current_title == ta:
                title_change = {"status": "revertible", "before": tb, "after": ta}
                cand_title = tb
            elif current_title == tb:
                title_change = {"status": "already_reverted", "before": tb, "after": ta}
            else:
                title_change = {"status": "changed_after_edit", "before": tb, "after": ta, "current": current_title}
                unresolved.append(
                    {
                        "field": "title",
                        "reason": "changed_after_edit",
                        "before": tb,
                        "after": ta,
                        "current_excerpt": current_title,
                    }
                )

    complete_change: dict[str, Any] | None = None
    cand_complete = current_complete
    if isinstance(delta.get("complete"), dict):
        cb, ca = str(delta["complete"]["before"]), str(delta["complete"]["after"])
        if cb != ca:
            if current_complete == ca:
                complete_change = {"status": "revertible", "before": cb, "after": ca}
                cand_complete = cb
            elif current_complete == cb:
                complete_change = {"status": "already_reverted", "before": cb, "after": ca}
            else:
                complete_change = {"status": "changed_after_edit", "before": cb, "after": ca, "current": current_complete}
                unresolved.append(
                    {
                        "field": "complete",
                        "reason": "changed_after_edit",
                        "before": cb,
                        "after": ca,
                        "current_excerpt": current_complete,
                    }
                )

    if delta.get("omitted_reason"):
        unresolved.append(
            {
                "field": "content",
                "reason": str(delta["omitted_reason"]),
                "message": "Remote edit delta exceeded retention cap; inspect the live editor directly.",
            }
        )
    else:
        for idx, hunk in enumerate(delta.get("hunks") or []):
            old = str(hunk.get("before", ""))
            new = str(hunk.get("after", ""))
            lc = str(hunk.get("left_context", ""))
            rc = str(hunk.get("right_context", ""))
            after_offset = int(hunk.get("after_offset", 0))
            if old == new:
                continue
            if exact_before:
                already_reverted.append({"hunk_index": idx, "before": old, "after": new, "reason": "already_before"})
                continue
            full_after = lc + new + rc
            full_before = lc + old + rc
            if not full_after:
                hits = [0] if (current_content == "" and exact_after) else []
            else:
                hits = _find_all_overlapping(current_content, full_after)
            matched_span: tuple[int, int] | None = None
            if len(hits) == 1:
                s = hits[0] + len(lc)
                matched_span = (s, s + len(new))
            elif len(hits) > 1:
                if exact_after:
                    exact_hits = [h + len(lc) for h in hits if h + len(lc) == after_offset]
                    if len(exact_hits) == 1:
                        matched_span = (exact_hits[0], exact_hits[0] + len(new))
                if matched_span is None:
                    unresolved.append(
                        {
                            "field": "content",
                            "hunk_index": idx,
                            "reason": "ambiguous",
                            "before": old,
                            "after": new,
                            "left_context": lc,
                            "right_context": rc,
                            "match_count": len(hits),
                            "candidates": [
                                {
                                    "offset": h + len(lc),
                                    "excerpt": _excerpt(current_content, h + len(lc), h + len(lc) + len(new), context_chars),
                                }
                                for h in hits[:10]
                            ],
                        }
                    )
                    continue
            else:
                before_hits = (
                    _find_all_overlapping(current_content, full_before)
                    if full_before
                    else ([0] if current_content == "" else [])
                )
                if len(before_hits) == 1:
                    already_reverted.append({"hunk_index": idx, "before": old, "after": new, "reason": "already_before"})
                    continue
                unresolved.append(
                    {
                        "field": "content",
                        "hunk_index": idx,
                        "reason": "changed_after_edit",
                        "before": old,
                        "after": new,
                        "left_context": lc,
                        "right_context": rc,
                        "expected_after_excerpt": full_after,
                        "expected_before_excerpt": full_before,
                        "current_excerpt": _locate_drift_excerpt(
                            current_content, lc, new, rc, after_offset, context_chars
                        ),
                    }
                )
                continue

            s, e = matched_span
            if existing_note_ids is not None:
                restored_notes = set(_NOTE_ANCHOR_ID_RE.findall(old)) - set(_NOTE_ANCHOR_ID_RE.findall(new))
                norm_existing = {_normalize_note_numeric_id(str(x)) for x in existing_note_ids}
                missing_notes = sorted(restored_notes - norm_existing)
                if missing_notes:
                    unresolved.append(
                        {
                            "field": "content",
                            "hunk_index": idx,
                            "reason": "missing_note_id",
                            "missing_note_ids": missing_notes,
                            "before": old,
                            "after": new,
                            "current_excerpt": _excerpt(current_content, s, e, context_chars),
                        }
                    )
                    continue
            revertible_raw.append(
                {
                    "hunk_index": idx,
                    "current_offset": s,
                    "current_end": e,
                    "before": old,
                    "after": new,
                    "left_context": lc,
                    "right_context": rc,
                }
            )

    revertible_raw.sort(key=lambda r: (r["current_offset"], r["current_end"], r["hunk_index"]))
    overlapped_indices: set[int] = set()
    for i in range(len(revertible_raw)):
        for j in range(i + 1, len(revertible_raw)):
            ri, rj = revertible_raw[i], revertible_raw[j]
            if rj["current_offset"] < ri["current_end"] or (
                ri["current_offset"] == rj["current_offset"] and ri["current_end"] == rj["current_end"]
            ):
                overlapped_indices.add(ri["hunk_index"])
                overlapped_indices.add(rj["hunk_index"])
            elif rj["current_offset"] > ri["current_end"]:
                break

    revertible: list[dict[str, Any]] = []
    for r in revertible_raw:
        if r["hunk_index"] in overlapped_indices:
            unresolved.append(
                {
                    "field": "content",
                    "hunk_index": r["hunk_index"],
                    "reason": "overlapping_undo_spans",
                    "before": r["before"],
                    "after": r["after"],
                    "current_excerpt": _excerpt(current_content, r["current_offset"], r["current_end"], context_chars),
                }
            )
        else:
            revertible.append(r)

    cand_content = current_content
    for r in reversed(revertible):
        s, e = r["current_offset"], r["current_end"]
        cand_content = cand_content[:s] + r["before"] + cand_content[e:]

    outside_ok = verify_outside_spans_unchanged(
        current_content,
        cand_content,
        [{"before_offset": r["current_offset"], "before": r["after"], "after": r["before"]} for r in revertible],
    )
    has_revertible = (
        bool(revertible)
        or (isinstance(title_change, dict) and title_change.get("status") == "revertible")
        or (isinstance(complete_change, dict) and complete_change.get("status") == "revertible")
    )
    if has_revertible and unresolved:
        status = "PARTIAL"
    elif has_revertible:
        status = "READY"
    elif unresolved:
        status = "NEEDS_USER_INPUT"
    else:
        status = "NOOP"
    candidate_row = (
        {
            "chapter_id": cid,
            "title": cand_title,
            "complete": cand_complete,
            "content": cand_content,
        }
        if has_revertible
        else None
    )
    return RemoteUndoPlan(
        status=status,
        chapter_id=cid,
        revertible=revertible,
        already_reverted=already_reverted,
        unresolved=unresolved,
        candidate_row=candidate_row,
        outside_unchanged=outside_ok,
        title_change=title_change,
        complete_change=complete_change,
    )


def _normalize_note_numeric_id(note_id: str) -> str:
    raw = str(note_id or "").strip()
    if raw.lower().startswith("note"):
        raw = raw[4:]
    _require(bool(re.fullmatch(r"[1-9][0-9]*", raw)), "HAKO_NOTE_ID")
    return raw


def plan_note_anchor_attach(
    content: str,
    *,
    note_id: str,
    anchor_text: str,
    position: str = "after",
    existing_note_ids: set[str] | None = None,
    context_chars: int = _DEFAULT_DELTA_CONTEXT_CHARS,
) -> dict[str, Any]:
    """Locate anchor_text in remote editor HTML to attach [note<id>]; return real snippets when ambiguous."""
    nid = _normalize_note_numeric_id(note_id)
    if existing_note_ids is not None:
        norm_ids = {_normalize_note_numeric_id(x) for x in existing_note_ids}
        _require(nid in norm_ids, "HAKO_NOTE_ID")
    _require(position in ("after", "before"), "HAKO_SCOPE")
    needle = str(anchor_text or "")
    _require(bool(needle) and "<" not in needle and ">" not in needle, "HAKO_NOTE_ANCHOR_INVALID")
    _require("[[note" not in content.lower(), "HAKO_COMPLEX_NOTE")
    protected = list(_PROTECTED_HTML_RE.finditer(content))
    matches: list[tuple[int, int]] = []
    for pos in _find_all_overlapping(content, needle):
        end = pos + len(needle)
        if any(m.start() < end and pos < m.end() for m in protected):
            continue
        matches.append((pos, end))
    if not matches:
        return {"status": "NOT_FOUND", "note_id": nid, "anchor_text": needle, "matches": []}
    if len(matches) > 1:
        return {
            "status": "AMBIGUOUS",
            "note_id": nid,
            "anchor_text": needle,
            "matches": [
                {"index": idx, "offset": s, "excerpt": _excerpt(content, s, e, context_chars)}
                for idx, (s, e) in enumerate(matches, 1)
            ],
        }
    s, e = matches[0]
    insert_at = e if position == "after" else s
    tag = f"[note{nid}]"
    already = (
        (position == "after" and content[insert_at : insert_at + len(tag)] == tag)
        or (position == "before" and insert_at >= len(tag) and content[insert_at - len(tag) : insert_at] == tag)
    )
    if already:
        return {
            "status": "NOOP",
            "note_id": nid,
            "anchor_text": needle,
            "position": position,
            "insert_offset": insert_at,
            "after_content": content,
            "excerpt": _excerpt(content, s, e, context_chars),
        }
    after_content = content[:insert_at] + tag + content[insert_at:]
    return {
        "status": "READY",
        "note_id": nid,
        "anchor_text": needle,
        "position": position,
        "insert_offset": insert_at,
        "after_content": after_content,
        "excerpt": _excerpt(after_content, insert_at, insert_at + len(tag), context_chars),
    }


def verify_note_anchor_position(
    content: str,
    notes: dict[str, str],
    *,
    note_id: str,
    anchor_text: str,
    position: str = "after",
    expected_note_content: str | None = None,
    context_chars: int = _DEFAULT_DELTA_CONTEXT_CHARS,
) -> dict[str, Any]:
    """Verify [note<id>] is anchored at anchor_text and its note body matches after an edit."""
    nid = _normalize_note_numeric_id(note_id)
    _require(position in ("after", "before"), "HAKO_SCOPE")
    _require(nid in notes, "HAKO_NOTE_ID")
    note_body = str(notes[nid])
    if expected_note_content is not None:
        _require(note_body == expected_note_content, "HAKO_READBACK_MISMATCH")
    tag = f"[note{nid}]"
    combined = (anchor_text + tag) if position == "after" else (tag + anchor_text)
    hits = _find_all_overlapping(content, combined)
    _require(len(hits) >= 1, "HAKO_READBACK_MISMATCH")
    first = hits[0]
    return {
        "note_id": nid,
        "attached": True,
        "position": position,
        "anchor_text": anchor_text,
        "offset": first,
        "match_count": len(hits),
        "note_content": note_body,
        "excerpt": _excerpt(content, first, first + len(combined), context_chars),
    }


def _find_ledger_chapter_entry(ledger: dict[str, Any], chapter_id: str) -> dict[str, Any] | None:
    cid = str(chapter_id or "").strip()
    if not cid:
        return None
    chapters = ledger.get("chapters")
    if isinstance(chapters, dict):
        for entry in chapters.values():
            if isinstance(entry, dict) and str(entry.get("chapter_id") or "") == cid:
                return entry
    return None


def get_last_remote_edit(ledger: dict[str, Any], chapter_id: str) -> dict[str, Any] | None:
    entry = _find_ledger_chapter_entry(ledger, chapter_id)
    if entry is not None and isinstance(entry.get("last_remote_edit"), dict):
        return entry["last_remote_edit"]
    unmapped = ledger.get("last_remote_edits")
    if isinstance(unmapped, dict) and isinstance(unmapped.get(str(chapter_id)), dict):
        return unmapped[str(chapter_id)]
    return None


def set_last_remote_edit(ledger: dict[str, Any], delta: dict[str, Any]) -> None:
    cid = str((delta.get("target") or {}).get("chapter_id") or "").strip()
    if not cid:
        return
    entry = _find_ledger_chapter_entry(ledger, cid)
    if entry is not None:
        entry["last_remote_edit"] = delta
        unmapped = ledger.get("last_remote_edits")
        if isinstance(unmapped, dict):
            unmapped.pop(cid, None)
            if not unmapped:
                ledger.pop("last_remote_edits", None)
        return
    ledger.setdefault("last_remote_edits", {})[cid] = delta


def clear_last_remote_edit(ledger: dict[str, Any], chapter_id: str) -> None:
    cid = str(chapter_id or "").strip()
    if not cid:
        return
    entry = _find_ledger_chapter_entry(ledger, cid)
    if entry is not None:
        entry.pop("last_remote_edit", None)
    unmapped = ledger.get("last_remote_edits")
    if isinstance(unmapped, dict):
        unmapped.pop(cid, None)
        if not unmapped:
            ledger.pop("last_remote_edits", None)


def prune_reverted_from_last_remote_edit(ledger: dict[str, Any], chapter_id: str, undo_meta: dict[str, Any]) -> None:
    delta = get_last_remote_edit(ledger, chapter_id)
    if not isinstance(delta, dict):
        return
    reverted = {int(i) for i in undo_meta.get("reverted_hunk_indices") or []}
    already = {int(i) for i in undo_meta.get("already_hunk_indices") or []}
    drop = reverted | already
    remaining_hunks = [h for idx, h in enumerate(delta.get("hunks") or []) if idx not in drop]
    new_title = None if undo_meta.get("title_reverted") else delta.get("title")
    new_complete = None if undo_meta.get("complete_reverted") else delta.get("complete")
    if not remaining_hunks and not new_title and not new_complete and not delta.get("omitted_reason"):
        clear_last_remote_edit(ledger, chapter_id)
        return
    updated = dict(delta)
    updated["hunks"] = remaining_hunks
    updated["title"] = new_title
    updated["complete"] = new_complete
    # Snapshot changed after partial undo; do not reuse stale after_sha256 for offset disambiguation.
    updated["after_sha256"] = ""
    updated["after_content_sha256"] = ""
    set_last_remote_edit(ledger, updated)


def _admin_before_sha(before: Any) -> str | None:
    if before is None:
        return None
    return _digest(before)


def _compact_pending_record(pending: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"index": pending.get("index")}
    bsha = pending.get("before_sha256")
    if bsha is None and "before" in pending:
        bsha = _admin_before_sha(pending.get("before"))
    if bsha is not None:
        out["before_sha256"] = bsha
    if "reply" in pending:
        out["reply"] = pending["reply"]
    return out


def _clear_chapter_temp_text(entry: dict[str, Any]) -> bool:
    changed = False
    for key in ("remote_before", "remote_backups", "intended_sha256", "packet_sha256"):
        if key in entry:
            entry.pop(key, None)
            changed = True
    return changed


def cleanup_ledger_temp_text(ledger: dict[str, Any]) -> int:
    """Remove verified/finished temporary full-text copies while preserving pending reconcile state and mappings."""
    cleaned = 0
    chapters = ledger.get("chapters")
    if isinstance(chapters, dict):
        for entry in chapters.values():
            if not isinstance(entry, dict):
                continue
            if entry.get("sync_status") == "unknown_submit":
                if "remote_backups" in entry:
                    entry.pop("remote_backups", None)
                    cleaned += 1
            elif _clear_chapter_temp_text(entry):
                cleaned += 1
    admin_runs = ledger.get("admin_runs")
    if isinstance(admin_runs, dict):
        for run_obj in admin_runs.values():
            if not isinstance(run_obj, dict):
                continue
            closed = run_obj.get("closed_unapplied")
            if isinstance(closed, dict) and "before" in closed:
                run_obj["closed_unapplied"] = _compact_pending_record(closed)
                cleaned += 1
            if not run_obj.get("pending") and "before" in run_obj:
                run_obj.pop("before", None)
                cleaned += 1
    return cleaned


def _scrub_sync_packet_file(path: Path, original_sha256: str, packet: dict[str, Any], result: dict[str, Any]) -> None:
    if not path.is_file() or path.is_symlink() or path.resolve() != path.absolute():
        raise OSError("Unexpected sync receipt path")
    stub: dict[str, Any] = {
        "schema_version": 1,
        "cleaned": True,
        "cleaned_at": cm.utc_now_iso(),
        "original_sha256": original_sha256,
        "results": result.get("results", []),
    }
    for key in ("site", "novel", "batch", "series", "book", "category", "owner", "purpose", "expires"):
        if key in packet:
            stub[key] = packet[key]
    cm.atomic_write_json(path, stub)


def _scrub_manage_job_meta(job: dict[str, Any]) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    for key in (
        "run", "novel", "site", "series", "category", "op", "expires",
        "book", "destination", "id", "ids", "note_id", "reason", "allow_partial",
    ):
        if key in job:
            meta[key] = job[key]
    return meta


def _scrub_manage_scope(scope: Path, original_sha256: str, job: dict[str, Any], state: dict[str, Any]) -> None:
    meta_job = _scrub_manage_job_meta(job)
    cleaned_at = cm.utc_now_iso()
    prep_path = scope / "prepared.json"
    _require(prep_path.is_file() and prep_path.resolve() == prep_path.absolute(), "HAKO_PACKET_PATH")
    cm.atomic_write_json(
        prep_path,
        {
            "cleaned": True,
            "cleaned_at": cleaned_at,
            "original_sha256": original_sha256,
            "request": meta_job,
            "state": state,
            "plans": [],
        },
    )
    req_path = scope / "request.json"
    if req_path.exists() and not req_path.is_symlink() and req_path.resolve() == req_path.absolute():
        cm.atomic_write_json(req_path, {**meta_job, "cleaned": True, "cleaned_at": cleaned_at})


def _checked_editor_content(before: str, proposed: str) -> str:
    """A legacy full editor request may attach notes or edit text, never replace layout."""
    _require(isinstance(proposed, str), "HAKO_EDIT_BASE")
    notes = re.compile(r"\[note\d+\]")
    if notes.sub("", before) != notes.sub("", proposed):
        protected = _PROTECTED_HTML_RE
        _require(protected.findall(before) == protected.findall(proposed), "HAKO_EDIT_LAYOUT")
        old, new = protected.split(before), protected.split(proposed)
        changes = [(a,b) for a,b in zip(old,new) if a != b]
        _require(len(changes) == 1, "HAKO_USE_EDITS")
        # Validate a legacy single correction on the same basis as explicit edits.
        rendered, _ = _apply_literal_edits(before, changes)
        _require(rendered == proposed, "HAKO_USE_EDITS")
    return proposed


def _apply_literal_edits(source: str, edits: list[Any]) -> tuple[str, list[list[Any]]]:
    """Apply unique literal (old, new) pairs to one HTML snapshot without touching tags, entities, or note anchors."""
    _require("[[note" not in source.lower(), "HAKO_COMPLEX_NOTE")
    _require(isinstance(edits, list), "HAKO_AMBIGUOUS_EDIT")
    protected = list(_PROTECTED_HTML_RE.finditer(source))
    spans: list[tuple[int, int, str, str]] = []
    for pair in edits:
        left = right = ""
        if isinstance(pair, dict):
            _require(set(pair) <= {"old", "new", "left", "right"}, "HAKO_AMBIGUOUS_EDIT")
            left, right = pair.get("left", ""), pair.get("right", "")
            _require(isinstance(left, str) and isinstance(right, str), "HAKO_AMBIGUOUS_EDIT")
            old, new = pair.get("old"), pair.get("new")
        else:
            _require(isinstance(pair, (list, tuple)) and len(pair) == 2, "HAKO_AMBIGUOUS_EDIT")
            old, new = pair
        _require(isinstance(old, str) and isinstance(new, str), "HAKO_AMBIGUOUS_EDIT")
        hits = [i + len(left) for i in _find_all_overlapping(source, left + old + right)] if old else []
        if not old or len(hits) != 1 or re.search(r"[<>&\[\]]", new):
            details = None
            if old and len(hits) > 1:
                details = {
                    "old": old,
                    "match_count": len(hits),
                    "candidates": [
                        {"offset": h, "excerpt": _excerpt(source, h, h + len(old), _DEFAULT_DELTA_CONTEXT_CHARS)}
                        for h in hits[:10]
                    ],
                }
            _require(False, "HAKO_AMBIGUOUS_EDIT", details=details)
        start = hits[0]
        end = start + len(old)
        _require(not any(m.start() < end and start < m.end() for m in protected), "HAKO_PROTECTED_HTML")
        spans.append((start, end, old, new))
    updated = source
    pos = len(source)
    for start, end, _old, new in sorted(spans, key=lambda x: (x[0], x[1]), reverse=True):
        _require(end <= pos, "HAKO_OVERLAP")
        updated = updated[:start] + new + updated[end:]
        pos = start
    _require(
        _NOTE_ANCHOR_ANY_RE.findall(updated) == _NOTE_ANCHOR_ANY_RE.findall(source)
        and "[[note" not in updated.lower(),
        "HAKO_NOTE_DRIFT",
    )
    ordered_spans = [[s, e, o, n] for s, e, o, n in sorted(spans, key=lambda x: (x[0], x[1])) if o != n]
    return updated, ordered_spans


def build_http_update_item(
    chapter_num: int,
    remote_row: dict[str, str],
    edits: list[list[str] | tuple[str, str] | dict[str, str]],
    *,
    reason: str,
    allow_title: bool = False,
    new_title: str | None = None,
) -> dict[str, Any]:
    """Build a selective sync --packet item strictly on top of the current remote editor snapshot."""
    fields = {"chapter_id", "title", "complete", "content"}
    _require(isinstance(remote_row, dict) and set(remote_row) == fields and str(reason or "").strip(), "HAKO_SCOPE")
    before = {k: str(remote_row[k]) for k in fields}
    pairs = [dict(pair) if isinstance(pair, dict) else list(pair) for pair in edits]
    after_content, _spans = _apply_literal_edits(before["content"], pairs)
    target_title = str(new_title) if new_title is not None else before["title"]
    if target_title != before["title"]:
        _require(allow_title is True and target_title.strip(), "HAKO_TITLE_MISMATCH")
    return {
        "chapter_num": int(chapter_num),
        "before": before,
        "after": {
            "chapter_id": before["chapter_id"],
            "title": target_title,
            "complete": before["complete"],
            "content": after_content,
        },
        "edits": pairs,
        "reason": str(reason),
        "allow_title": bool(allow_title),
    }


def _plan_http_update_with_spans(item: dict[str, Any], current: dict[str, str]) -> tuple[str, list[list[Any]]]:
    before, after = item["before"], item["after"]
    fields = {"chapter_id", "title", "complete", "content"}
    _require(set(before) == set(after) == fields and before["chapter_id"] == after["chapter_id"]
             and re.fullmatch("[1-9][0-9]*", before["chapter_id"]) and before["complete"] in ("0", "1")
             and before["complete"] == after["complete"] and item["reason"].strip(), "HAKO_SCOPE")
    _require(before["title"] == after["title"] or (item.get("allow_title") is True and after["title"].strip()),
             "HAKO_TITLE_MISMATCH")
    source, spans = _apply_literal_edits(before["content"], item["edits"])
    _require(after["content"] == source and current in (before, after), "HAKO_REMOTE_DRIFT")
    return ("NOOP" if current == after else "UPDATE"), spans


def plan_http_update(item: dict[str, Any], current: dict[str, str]) -> str:
    """Bind a minimal literal text change to the exact editor HTML, never normalized text."""
    return _plan_http_update_with_spans(item, current)[0]


class _HakoForm(HTMLParser):
    """Read a single official form without executing scripts or persisting session fields."""
    def __init__(self, page: str, site: str, action: str):
        super().__init__()
        self.site, self.action = site, action
        self.fields: dict[str, list[str]] = {}
        self.active = self.body = False
        self.count = 0
        # On older Python versions textarea is not parsed as RCDATA.
        page = re.sub(r"(<textarea\b[^>]*>)(.*?)(</textarea\s*>)",
                      lambda m: m[1] + m[2].replace("<", "&lt;") + m[3], page, flags=re.I | re.S)
        self.feed(page)
        self.close()
        _require(self.count == 1 and not self.active and not self.body, "HAKO_FORM_REQUIRED")

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self.active = a.get("method", "").lower() == "post" and a.get("action") in (self.action, self.site + self.action)
            self.count += int(self.active)
        elif self.active and tag == "textarea" and a.get("name") == "content":
            self.fields.setdefault("content", []).append("")
            self.body = True
        elif self.active and tag == "input" and a.get("name"):
            if a.get("type") not in ("radio", "checkbox") or "checked" in a:
                self.fields.setdefault(a["name"], []).append(a.get("value", ""))

    def handle_data(self, data):
        if self.body:
            self.fields["content"][-1] += data

    def handle_endtag(self, tag):
        if tag == "textarea":
            self.body = False
        if tag == "form":
            self.active = False

    def one(self, name):
        values = self.fields.get(name, [])
        _require(len(values) == 1 and values[0], "HAKO_FORM_FIELD")
        return values[0]


class _PoliteSession:
    """Pace every signed-in request, including readback and reconciliation. Never replay a POST."""
    def __init__(self, request, cfg):
        self.request = request
        self.low, self.high = cfg["delay_min_sec"], cfg["delay_max_sec"]
        _require(all(type(t) in (float, int) and 0 < t <= 3600 and math.isfinite(t)
                     for t in (self.low, self.high)) and self.low <= self.high, "INVALID_HAKO_DELAY")
        self.next_at = 0.0

    def wait(self):
        wait = self.next_at - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.next_at = 0.0

    def _send(self, method, url, kwargs):
        self.wait()
        response = method(url, **kwargs)
        headers = {k.lower(): str(v).strip() for k, v in response.headers.items()}
        left = headers.get("x-ratelimit-remaining", "")
        delay = random.uniform(self.low, self.high)
        if left.isascii() and left.isdigit() and len(left) <= 9:
            # No fixed bucket sizes. Leave room for other activity on the account.
            remaining = int(left)
            if remaining <= 5:
                delay = max(delay, 61.0 / (remaining + 1))
        self.next_at = time.monotonic() + delay
        return response

    def get(self, url, **kwargs):
        return self._send(self.request.get, url, kwargs)

    def post(self, url, **kwargs):
        return self._send(self.request.post, url, kwargs)


def _nfc(title):
    return unicodedata.normalize("NFC", title) if isinstance(title, str) else title


def _checked_response(response):
    """A rate limit ends this run. Release the lock rather than sleeping through it."""
    if response.status != 429:
        return response
    from datetime import timedelta
    from email.utils import parsedate_to_datetime
    value = ""
    for k, v in getattr(response, "headers", {}).items():
        if str(k).lower() == "retry-after":
            value = str(v or "").strip()
            break
    parsed_retry: str | None = None
    try:
        when = (datetime.now(timezone.utc) + timedelta(seconds=int(value))
                if value.isascii() and value.isdigit() else parsedate_to_datetime(value))
        if not when.tzinfo:
            raise ValueError
        retry = when.astimezone(timezone.utc).isoformat()
        parsed_retry = retry
    except (ValueError, TypeError, OverflowError):
        retry = "unknown. Wait for the site before resuming"
    raise HakoPublishError(
        cm.EXIT_IO,
        "HAKO_RATE_LIMIT",
        "Retry-After: " + retry + ". Check pending changes before any new submission.",
        {"retry_after": parsed_retry},
    )


def _get(request, site, path):
    response = request.get(site + path, max_redirects=0, max_retries=0, timeout=15000)
    _checked_response(response)
    _require(response.status == 200 and response.url == site + path, "HAKO_HTTP_STOP",
             details={"status":response.status,"url":site+urllib.parse.urlsplit(path).path})
    page = response.text()
    _require(not re.search(r"""<form\b[^>]*action=["'][^"']*/login["']""", page, re.I), "HAKO_AUTH")
    return page


def _read_order(request, site, kind, ident, name, *, allow_empty=False):
    page = _get(request, site, f"/action/{kind}/{ident}/order")
    form = _HakoForm(page, site, "/action/order/" + name)
    ids = form.fields.get("order[]", [])
    _require(form.one(kind + "_id") == ident and (ids or allow_empty) and len(set(ids)) == len(ids)
             and all(re.fullmatch("[1-9][0-9]*", x) for x in ids), "HAKO_INVALID_ORDER")
    return ids


def _listed_books(request, site, series, category, owner, *, allow_empty=False):
    _require(re.fullmatch("[1-9][0-9]*", series)
             and category in ("convert", "translation", "original") and owner in ("self", "shared"), "HAKO_SCOPE")
    listing = _get(request, site, f"/action/series/index?type={category}&of={owner}")
    _require(f"/action/series/{series}/manage" in listing, "HAKO_NOT_LISTED")
    return _read_order(request, site, "series", series, "book", allow_empty=allow_empty)


def _inventory(request, site, series, book, category, owner, *, allow_empty=False):
    _require(re.fullmatch("[1-9][0-9]*", book), "HAKO_SCOPE")
    books = _listed_books(request, site, series, category, owner)
    _require(book in books, "HAKO_WRONG_BOOK")
    return books, _read_order(request, site, "book", book, "chapter", allow_empty=allow_empty)


def _editor(request, site, cid):
    _require(re.fullmatch("[1-9][0-9]*", cid), "HAKO_INVALID_ID")
    page = _get(request, site, f"/action/chapter/{cid}/edit")
    form = _HakoForm(page, site, "/action/chapter/update")
    row = {name: form.one(name) for name in ("chapter_id", "complete", "title", "content")}
    _require(row["chapter_id"] == cid, "HAKO_WRONG_ID")
    return row, form.one("_token")


def _digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def _load_reader_for_export(
    workspace: Path,
    novel_id: str,
    batch_id: str | None,
    spec: str | None,
    *,
    edition_id: str | None = None,
) -> list[dict[str, Any]]:
    hold_ids: set[int] = set()
    if batch_id is not None:
        bd = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=True)
        if (bd / "BATCH_STATE.json").is_file():
            state = cm.load_batch_state(workspace, bd)
            hold_ids = set(state.get("chapters_hold", []))
    chapters = _load_chapters_from_reader(workspace, novel_id, batch_id, spec, edition_id=edition_id)
    ids = [row["chapter_num"] for row in chapters]
    _require(len(ids) == len(set(ids)) and not set(ids).intersection(hold_ids), "HAKO_SCOPE")
    return chapters


def verify_bundle(
    folder: Path,
    digest: str,
    *,
    workspace: Path | None = None,
    compare_reader: bool = False,
) -> dict[str, Any]:
    """Verify an independently supplied digest before trusting any filenames; optionally compare against live Reader."""
    def checked(name, expected):
        path = folder / name
        _require(not path.is_symlink() and path.is_file() and path.resolve() == folder.resolve() / name, "HAKO_BUNDLE_PATH")
        data = path.read_bytes()
        _require(hashlib.sha256(data).hexdigest() == expected, "HAKO_BUNDLE_SHA")
        return data
    doc = json.loads(checked("publish_bundle.json", digest))
    manifest = json.loads(checked("export_manifest.json", doc["export_manifest_sha256"]))
    _require(doc["adapter"] == "hako" and all(k in doc and k in manifest for k in ("novel_id", "note_mode"))
             and all(doc.get(k) == manifest.get(k) for k in ("novel_id", "batch_id", "edition_id", "note_mode"))
             and len(doc["chapters"]) == len(manifest["chapters"]) > 0, "HAKO_BUNDLE_SCOPE")
    seen = set()
    _require(manifest["total_notes"] == sum(row["note_count"] for row in doc["chapters"]), "HAKO_BUNDLE_SCOPE")
    for row, notes in zip(doc["chapters"], manifest["chapters"]):
        num = row["chapter_num"]
        _require((num, row["title"], row["note_count"]) == (notes["chapter"], notes["title"], notes["note_count"])
                 and len(notes["notes"]) == row["note_count"], "HAKO_BUNDLE_SCOPE")
        _require(type(num) is int and num > 0 and num not in seen and row["file"] == f"ch_{num:04d}.txt", "HAKO_BUNDLE_PATH")
        checked(row["file"], row["sha256"])
        seen.add(num)
    reader_matched = False
    if compare_reader:
        _require(workspace is not None, "HAKO_WORKSPACE_REQUIRED")
        nd = cm.get_novel_dir(workspace, doc["novel_id"])
        with cm.novel_commit_lock(nd):
            chapters = _load_chapters_from_reader(
                workspace,
                doc["novel_id"],
                doc.get("batch_id"),
                ",".join(map(str, sorted(seen))),
                edition_id=doc.get("edition_id"),
            )
            _require(len(chapters) == len(doc["chapters"]), "HAKO_READER_MISMATCH")
            for row, source, notes in zip(doc["chapters"], sorted(chapters, key=lambda x: x["chapter_num"]), manifest["chapters"]):
                text, _ = inline_notes.render_notes_for_text(source["text"], mode=doc["note_mode"])
                _require(row["chapter_num"] == source["chapter_num"] and row["title"] == source["title"]
                         and hashlib.sha256(text.encode("utf-8")).hexdigest() == row["sha256"]
                         and notes == inline_notes.extract_chapter_note_manifest(
                             source["chapter_num"], source["title"], source["text"], max_note_chars=None),
                         "HAKO_READER_MISMATCH")
            reader_matched = True
    return {
        "status": "OK" if reader_matched else "BYTES_VERIFIED",
        "bundle_state": "LOCAL_BUNDLE",
        "verified": len(seen),
        "bundle_sha256": digest,
        "reader_matched": reader_matched,
        "remote_authorized": False,
    }


def _http_updates(
    request,
    packet,
    ledger,
    persist,
    apply,
    *,
    reconcile=False,
    authorize=None,
    confirm_unapplied=None,
    packet_path: Path | None = None,
    run_id: str | None = None,
):
    pkt_digest = _digest(packet)
    _require(not (apply and reconcile), "HAKO_PACKET_SCOPE")
    _require(not confirm_unapplied or (reconcile and confirm_unapplied == pkt_digest), "HAKO_NO_MATCHING_INTENT")
    _require(not any(packet.get(k) for k in ("review", "reader_sha256", "preview", "publish_bundle")), "HAKO_PACKET_SCOPE")
    site, series, book = (packet[k] for k in ("site", "series", "book"))
    items = packet["items"]
    _require(site == validate_hako_base_url(site) and site.startswith("https://") and items
             and packet["purpose"] == "update" and packet["owner"] == "self", "HAKO_SCOPE")
    ids = [x["before"]["chapter_id"] for x in items]
    numbers = [x["chapter_num"] for x in items]
    _require(len(set(ids)) == len(set(numbers)) == len(items) and
             all(type(n) is int and n > 0 for n in numbers), "HAKO_DUPLICATE")
    _require(ledger["base_url"] == site and str(ledger["series_id"]) == series, "HAKO_LEDGER_SCOPE")
    expiry = datetime.fromisoformat(packet["expires"])
    def valid():
        _require(expiry.tzinfo and datetime.now(timezone.utc) < expiry, "HAKO_EXPIRED")
    if not reconcile:
        valid()
    _require(not any(x.get("pending") for x in ledger.get("admin_runs", {}).values()), "HAKO_UNKNOWN_SUBMIT")
    ledger_ids = [str(v["chapter_id"]) for v in ledger["chapters"].values() if v.get("chapter_id")]
    _require(len(ledger_ids) == len(set(ledger_ids)), "HAKO_DUPLICATE_LEDGER_ID")
    if apply:
        _require(not any(v.get("sync_status") == "unknown_submit" for v in ledger["chapters"].values()), "HAKO_UNKNOWN_SUBMIT")
    def membership():
        books, chapters = _inventory(request, site, series, book, packet["category"], "self")
        _require(_digest([books, chapters]) == packet["order_sha256"] and set(ids) <= set(chapters), "HAKO_ORDER_DRIFT")
        return chapters
    initial_chapters = membership()
    for item in items:
        entry = ledger["chapters"].get(str(item["chapter_num"]), {})
        _require(str(entry.get("chapter_id")) == item["before"]["chapter_id"] and
                 str(entry.get("book_id", ledger.get("book_id"))) == book, "HAKO_UNMAPPED")
        plan_http_update(item, item["before"])
    results = []
    for item in items:
        cid = item["before"]["chapter_id"]
        entry = ledger["chapters"][str(item["chapter_num"])]
        if reconcile and entry.get("sync_status") != "unknown_submit":
            continue
        current, token = _editor(request, site, cid)
        if reconcile:
            _require(entry.get("packet_sha256") == pkt_digest and entry.get("remote_before") == item["before"]
                     and entry.get("intended_sha256") == _digest(item["after"]), "HAKO_NO_MATCHING_INTENT")
            membership()
            delta = None
            if current == item["after"]:
                _, rec_spans = _plan_http_update_with_spans(item, item["before"])
                delta = build_remote_delta(
                    item["before"],
                    current,
                    target={
                        "site": site,
                        "series_id": series,
                        "book_id": book,
                        "chapter_id": cid,
                        "chapter_num": item["chapter_num"],
                    },
                    spans=rec_spans,
                    reason=item["reason"],
                    operation="sync",
                    run_id=run_id,
                )
                entry.update(sync_status="remote_verified", remote_sha256=_digest(current), title=current["title"])
                _clear_chapter_temp_text(entry)
                if delta is not None:
                    set_last_remote_edit(ledger, delta)
                persist()
                verdict = "AFTER_VERIFIED"
            elif current == item["before"] and confirm_unapplied:
                entry.update(sync_status="confirmed_unapplied", remote_sha256=_digest(current))
                _clear_chapter_temp_text(entry)
                persist()
                verdict = "CONFIRMED_UNAPPLIED"
            else:
                verdict = "BEFORE_OBSERVED" if current == item["before"] else "UNKNOWN"
            r_rec: dict[str, Any] = {"chapter_id": cid, "action": verdict}
            if verdict == "AFTER_VERIFIED" and delta is not None and not delta.get("omitted_reason"):
                r_rec["outside_unchanged"] = True
                r_rec["edited_segments"] = build_edited_segments(current["content"], delta["hunks"])
            results.append(r_rec)
            continue
        action, spans = _plan_http_update_with_spans(item, current)
        after = item["after"]
        edited_segments: list[dict[str, Any]] | None = None
        if apply and action == "UPDATE":
            # The preceding verified write already checked the entire order.
            # A run of NOOPs does not give us that fresh proof.
            if results and results[-1]["action"] == "NOOP":
                membership()
                current, token = _editor(request, site, cid)
                action2, spans = _plan_http_update_with_spans(item, current)
                _require(action2 == "UPDATE", "HAKO_REMOTE_DRIFT")
            if isinstance(request, _PoliteSession):
                request.wait()  # Recheck consent and expiry after any server-imposed delay.
            if authorize:
                authorize()
            valid()
            entry.pop("remote_backups", None)
            entry.update(sync_status="unknown_submit", remote_before=current, intended_sha256=_digest(after),
                         packet_sha256=pkt_digest)
            persist()
            response = request.post(site + "/action/chapter/update", max_redirects=0, max_retries=0,
                                    timeout=15000, form={**after, "_token": token, "reason": item["reason"]})
            _checked_response(response)
            location = urllib.parse.urljoin(site, response.headers.get("location", ""))
            _require(response.status == 302 and location in (site + f"/action/series/{series}/manage",
                     site + f"/action/chapter/{cid}/edit"), "HAKO_UNKNOWN_SUBMIT")
            readback, _ = _editor(request, site, cid)
            _require(readback == after, "HAKO_READBACK_MISMATCH")
            delta = build_remote_delta(
                current,
                readback,
                target={
                    "site": site,
                    "series_id": series,
                    "book_id": book,
                    "chapter_id": cid,
                    "chapter_num": item["chapter_num"],
                },
                spans=spans,
                reason=item["reason"],
                operation="sync",
                run_id=run_id,
            )
            if delta is not None and not delta.get("omitted_reason"):
                _require(
                    verify_outside_spans_unchanged(current["content"], readback["content"], delta["hunks"]),
                    "HAKO_READBACK_MISMATCH",
                )
                edited_segments = build_edited_segments(readback["content"], delta["hunks"])
            # Full owner/series check at packet boundaries. Between writes, prove
            # the complete chapter order of this volume before touching another ID.
            if cid == ids[-1]:
                membership()
            else:
                _require(_read_order(request, site, "book", book, "chapter") == initial_chapters,
                         "HAKO_ORDER_DRIFT")
            entry.update(sync_status="remote_verified", remote_sha256=_digest(readback), title=after["title"])
            _clear_chapter_temp_text(entry)
            if delta is not None:
                set_last_remote_edit(ledger, delta)
            persist()
            action = "UPDATED_READBACK_VERIFIED"
        elif apply and action == "NOOP":
            if entry.get("sync_status") != "unknown_submit" and _clear_chapter_temp_text(entry):
                persist()
        rec: dict[str, Any] = {"chapter_id": cid, "action": action, "before": _digest(current), "after": _digest(after)}
        if edited_segments is not None:
            rec["outside_unchanged"] = True
            rec["edited_segments"] = edited_segments
        results.append(rec)
    if reconcile:
        _require(results, "HAKO_NO_MATCHING_INTENT")
        pending = any(x["action"] in ("UNKNOWN", "BEFORE_OBSERVED") for x in results)
        out: dict[str, Any] = {"status": "UNKNOWN_SUBMIT" if pending else "RECONCILED", "results": results, "packet_sha256": pkt_digest}
        still_pending_pkt = any(
            isinstance(v, dict) and v.get("sync_status") == "unknown_submit" and v.get("packet_sha256") == pkt_digest
            for v in ledger["chapters"].values()
        )
        remaining = ids[ids.index(results[-1]["chapter_id"]) + 1:]
        if remaining:
            out["remaining_ids"] = remaining
        if (not remaining and not pending and not still_pending_pkt and not confirm_unapplied
                and ledger.get("category") != packet["category"]):
            ledger["category"] = packet["category"]
            persist()
        if not remaining and not pending and not still_pending_pkt and packet_path is not None:
            _finish_packet_files(_scrub_sync_packet_file, packet_path, pkt_digest, packet, out)
            out["packet_cleaned"] = True
        return out
    if apply and results[-1]["action"] == "NOOP":
        membership()
    if apply and ledger.get("category") != packet["category"]:
        ledger["category"] = packet["category"]
        persist()
    out = {"status": "OK" if apply else "DRY_RUN", "results": results}
    if not apply:
        out["preview_only"] = True
        out["remote_authorized"] = False
    elif packet_path is not None:
        _finish_packet_files(_scrub_sync_packet_file, packet_path, pkt_digest, packet, out)
        out["packet_cleaned"] = True
    return out


def _admin_editor(request, site, cid):
    page = _get(request, site, f"/action/chapter/{cid}/edit")
    form = _HakoForm(page, site, "/action/chapter/update")
    row = {k: form.one(k) for k in ("chapter_id", "title", "complete", "content")}
    values = re.findall(r"^\s*notes:\s*([^\r\n]+)", page, re.M)
    _require(row["chapter_id"] == cid and len(values) == 1, "HAKO_EDITOR_SCOPE")
    value = values[0].strip().removesuffix(",")
    if value.startswith("JSON.parse('") and value.endswith("')"):
        value = json.loads('"' + value[12:-2] + '"')
    notes = json.loads(value)
    _require(isinstance(notes, list), "HAKO_NOTES")
    by_id = {str(x["id"]): x["content"] for x in notes}
    _require(len(by_id) == len(notes) and all(re.fullmatch("[1-9][0-9]*", x) for x in by_id), "HAKO_NOTES")
    return {"row": row, "notes": by_id}, form.one("_token")


def _admin_snapshot(request, job):
    site, sid = job["site"], job["series"]
    _require(re.fullmatch("[1-9][0-9]*", sid) and job["category"] in ("convert", "translation", "original"),
             "HAKO_SCOPE")
    listing = _get(request, site, "/action/series/index?type=" + job["category"] + "&of=self")
    _require(f"/action/series/{sid}/manage" in listing, "HAKO_NOT_LISTED")
    page = _get(request, site, f"/action/series/{sid}/manage")
    books, seen = {}, set()
    for kind, cid in re.findall(r"/action/(book|chapter)/([1-9][0-9]*)/edit", page):
        if (kind, cid) in seen:
            continue
        seen.add((kind, cid))
        if kind == "book":
            parent = cid
            books[parent] = []
        else:
            books[parent].append(cid)
    titles = [_nfc(html.unescape(x)) for x in re.findall(
        r'<h3 class="font-bold text-lg text-gray-800 dark:text-gray-100">([^<]+)</h3>', page)]
    _require(len(books) == len(titles) and list(books) == _read_order(request, site, "series", sid, "book"),
             "HAKO_BOOK_DRIFT")
    return {"books": list(books), "chapters": books, "titles": dict(zip(books, titles))}, page


def _topic_requests(request, site, sid, target, marker):
    topic = _get(request, site, HAKO_SELECTORS["topic_1610_path"])
    user = re.search(r'id="navbar-user".*?/thanh-vien/(\d+)', topic, re.S)
    _require(user and 'id="ln-comment-' in topic, "HAKO_TOPIC_UNAVAILABLE")
    found = {}
    for block in re.split(r'id="ln-comment-(?=\d+")', topic)[1:]:
        ident = block.split('"', 1)[0]
        body = re.search(r'<div[^>]*class="[^"]*ln-comment-content[^"]*"[^>]*>(.*?)</div>', block, re.S)
        if (body and re.search(r"/thanh-vien/" + user[1] + r'["/]', block[:body.start()])
                and re.search("/" + sid + r'-[^/" ]+/' + marker + target + "-", body[1])
                and "yêu cầu xóa" in body[1].lower()):
            found[ident] = html.unescape(re.sub("<[^>]*>", "", body[1])).strip()
    return found


def _remaining(job, run):
    if job["op"] != "delete" or "expected_order" not in job:
        return job
    _require(isinstance(job["expected_order"],list), "HAKO_ORDER_DRIFT")
    done = {r["id"] for r in run["results"] if r["status"]=="DELETED" and r["id"] in job["ids"]}
    return dict(job, expected_order=[x for x in job["expected_order"] if x not in done])


def _admin_form(request, job, state, page, cid, *, last_delta=None):
    """Build only the fields of a known form. The session token never enters the plan."""
    site, sid, op = job["site"], job["series"], job["op"]
    book = job.get("book")
    chapters = state["chapters"]
    if op not in ("create-book", "order-books"):
        _require(book in chapters, "HAKO_WRONG_BOOK")
    fields, before, upload = {}, None, None
    token = None
    action = path = ""
    noop = False
    edit_spans: list[list[Any]] | None = None
    note_attach: dict[str, Any] | None = None
    undo_meta: dict[str, Any] | None = None
    if op == "create-book":
        path, action = f"/action/book/create/series={sid}", "/action/book/store"
        fields = dict(series_id=sid, title=job["title"], download="")
        _require(_nfc(job["title"]) not in map(_nfc, state["titles"].values()), "HAKO_DUPLICATE_BOOK")
    elif op == "rename-book":
        path, action = f"/action/book/{book}/edit", "/action/book/update"
        fields = dict(book_id=book, title=job["title"], download="")
    elif op in ("create", "batch"):
        batch = op == "batch"
        path = "/action/chapter/" + ("batch-create" if batch else "create") + "/book=" + book
        action = "/action/chapter/" + ("batch-store" if batch else "store")
        fields = dict(book_id=book)
        supplied = [r["chapter_num"] for r in (job["rows"] if batch else [job]) if "chapter_num" in r]
        _require(all(type(num) is int and num>0 for num in supplied) and len(set(supplied))==len(supplied),"HAKO_SCOPE")
        if batch:
            upload = batch_txt([(r["title"], r["text"]) for r in job["rows"]])
        else:
            fields.update(title=job["title"], content=job["content"], complete=job.get("complete", "1"))
            _require(fields["complete"] in ("0", "1") and fields["content"].strip()
                     and not re.search(r"\[+note", fields["content"], re.I), "HAKO_CREATE_CONTENT")
    elif op in ("order-books", "order-chapters"):
        kind, target, name, ids = (("series", sid, "book", state["books"]) if op == "order-books"
                                   else ("book", book, "chapter", chapters[book]))
        path, action = f"/action/{kind}/{target}/order", "/action/order/" + name
        _require(sorted(job["order"]) == sorted(ids) and job["order"] != ids, "HAKO_ORDER_DRIFT")
        fields = {kind + "_id": target, "order[]": job["order"]}
    elif op == "delete-book" or op == "delete":
        kind, target = ("book", book) if op == "delete-book" else ("chapter", cid)
        if kind == "book":
            _require(not chapters[book] and _nfc(job.get("title")) == _nfc(state["titles"][book]), "HAKO_BOOK_NOT_EMPTY")
        else:
            _require(cid in chapters[book], "HAKO_WRONG_BOOK")
            if "expected_order" in job:
                _require(isinstance(job["expected_order"], list) and chapters[book] == job["expected_order"],
                         "HAKO_ORDER_DRIFT")
            before, _ = _admin_editor(request, site, cid)
            if "expected_titles" in job:
                _require(isinstance(job["expected_titles"], dict), "HAKO_SCOPE")
                if cid in job["expected_titles"]:
                    exp_t = str(job["expected_titles"][cid])
                    act_t = str(before["row"]["title"])
                    _require(
                        act_t == exp_t,
                        "HAKO_TITLE_MISMATCH",
                        f"Delete Title Guard blocked chapter {cid}: expected={exp_t!r} != remote={act_t!r}.",
                        {"chapter_id": cid, "expected_title": exp_t, "remote_title": act_t},
                    )
        _require(not _topic_requests(request, site, sid, target, "t" if kind == "book" else "c"),
                 "HAKO_REQUEST_EXISTS")
        live = _read_order(request, site, "book", book, "chapter", allow_empty=True)
        _require(live == chapters[book], "HAKO_ORDER_DRIFT")
        path, action = f"/action/{kind}/{target}/delete", f"/action/{kind}/destroy"
        _require("openModal('" + site + path + "'" in page, "HAKO_DELETE_ROUTE")
        response = request.get(site + path, headers={"X-Requested-With": "XMLHttpRequest"},
                               max_redirects=0, max_retries=0, timeout=15000)
        _checked_response(response)
        _require(response.status == 200 and response.url == site + path, "HAKO_DELETE_FORM")
        modal = response.text()
        _require(re.search(r"""name=["']delete_reason["']""", modal), "HAKO_DELETE_FORM")
        fields = {kind + "_id": target, "delete_reason": job.get("reason") or "N/a"}
        _require(len(fields["delete_reason"]) <= 250, "HAKO_DELETE_REASON")
    else:
        _require(cid in chapters[book], "HAKO_WRONG_BOOK")
        before, token = _admin_editor(request, site, cid)
        notes, row = before["notes"], before["row"]
        nid = job.get("note_id")
        if op == "move":
            dest = job["destination"]
            _require(dest in chapters and dest != book, "HAKO_MOVE")
            path, action = f"/action/book/{dest}/move-chapters", "/action/book/move-chapters"
            links = {urllib.parse.urljoin(site, x) for x in re.findall(
                r'href="((?:' + re.escape(site) + r')?/(?:ai-dich|truyen|sang-tac)/' + sid +
                r'-[a-z0-9-]+/c' + cid + r'-[a-z0-9-]+)"', page)}
            _require(len(links) == 1, "HAKO_MOVE_LINK")
            fields = dict(book_id=dest, chapter_links=links.pop())
        elif op in ("note-create", "note-edit", "note-delete"):
            if op == "note-create":
                action, fields = "/action/note/store", dict(chapter_id=cid)
            else:
                _require(nid in notes, "HAKO_NOTE_ID")
                action = "/action/note/" + ("update" if op == "note-edit" else "destroy")
                fields = dict(note_id=nid)
            if op == "note-delete":
                _require("[note" + nid + "]" not in row["content"], "HAKO_NOTE_ATTACHED")
            else:
                fields["content"] = job["content"]
                _require(0 < len(job["content"].strip()) and len(job["content"]) <= 500, "HAKO_NOTE_LENGTH")
        elif op == "undo":
            action = "/action/chapter/update"
            _require(isinstance(last_delta, dict), "HAKO_NO_REMOTE_DELTA")
            expected_tgt: dict[str, Any] = {"site": site, "series_id": sid, "chapter_id": cid}
            if not job.get("allow_moved_book"):
                expected_tgt["book_id"] = book
            undo_plan = plan_remote_undo(
                last_delta,
                row,
                expected_target=expected_tgt,
                existing_note_ids=set(notes),
            )
            if undo_plan.status == "NEEDS_USER_INPUT":
                raise HakoPublishError(
                    cm.EXIT_CONFLICT,
                    "HAKO_UNDO_NEEDS_USER_INPUT",
                    "No remote edit hunk can be safely reverted automatically; inspect unresolved passages.",
                    {"chapter_id": cid, "unresolved": undo_plan.unresolved},
                )
            if undo_plan.status == "NOOP":
                fields = dict(row, reason=str(job.get("reason") or "undo"))
                noop = True
            else:
                reason_txt = str(job.get("reason") or "")
                _require(bool(reason_txt.strip()), "HAKO_SCOPE")
                if undo_plan.status == "PARTIAL" and job.get("allow_partial", True) is False:
                    raise HakoPublishError(
                        cm.EXIT_CONFLICT,
                        "HAKO_UNDO_PARTIAL_BLOCKED",
                        "Some remote edit hunks drifted or are ambiguous.",
                        {
                            "chapter_id": cid,
                            "revertible_count": len(undo_plan.revertible),
                            "unresolved": undo_plan.unresolved,
                        },
                    )
                cand = undo_plan.candidate_row
                _require(cand is not None, "HAKO_UNDO_NEEDS_USER_INPUT")
                fields = dict(cand, reason=reason_txt)
                _require(fields["complete"] in ("0", "1") and fields["content"].strip(), "HAKO_EDIT_BASE")
                anchors = _NOTE_ANCHOR_ID_RE.findall(fields["content"])
                _require(set(anchors) <= set(notes) and "[[note" not in fields["content"].lower(), "HAKO_ANCHORS")
                edit_spans = [
                    [r["current_offset"], r["current_end"], r["after"], r["before"]]
                    for r in undo_plan.revertible
                ]
            undo_meta = {
                "delta_after_sha256": last_delta.get("after_sha256"),
                "status": undo_plan.status,
                "revertible_count": len(undo_plan.revertible),
                "already_reverted_count": len(undo_plan.already_reverted),
                "reverted_hunk_indices": [r["hunk_index"] for r in undo_plan.revertible],
                "already_hunk_indices": [r["hunk_index"] for r in undo_plan.already_reverted],
                "title_reverted": (
                    isinstance(undo_plan.title_change, dict)
                    and undo_plan.title_change.get("status") in ("revertible", "already_reverted")
                ),
                "complete_reverted": (
                    isinstance(undo_plan.complete_change, dict)
                    and undo_plan.complete_change.get("status") in ("revertible", "already_reverted")
                ),
                "unresolved": undo_plan.unresolved,
            }
        else:
            _require(op == "edit", "HAKO_OPERATION")
            action = "/action/chapter/update"
            content_modes = [k for k in ("content", "edits", "attach_note") if k in job]
            _require(len(content_modes) <= 1, "HAKO_EDIT_BASE")
            fields = dict(row, reason=job["reason"])
            if "edits" in job:
                _require(isinstance(job["edits"], list), "HAKO_EDIT_BASE")
                new_content, edit_spans = _apply_literal_edits(row["content"], job["edits"])
                fields["content"] = new_content
            elif "attach_note" in job:
                spec = job["attach_note"]
                _require(isinstance(spec, dict) and "note_id" in spec and "anchor_text" in spec, "HAKO_EDIT_BASE")
                ap = plan_note_anchor_attach(
                    row["content"],
                    note_id=str(spec["note_id"]),
                    anchor_text=str(spec["anchor_text"]),
                    position=str(spec.get("position", "after")),
                    existing_note_ids=set(notes),
                )
                if ap["status"] == "AMBIGUOUS":
                    raise HakoPublishError(
                        cm.EXIT_CONFLICT,
                        "HAKO_AMBIGUOUS_NOTE_ANCHOR",
                        f"Anchor text matched {len(ap['matches'])} positions; ask user which passage to attach.",
                        {"note_id": ap["note_id"], "matches": ap["matches"]},
                    )
                if ap["status"] == "NOT_FOUND":
                    raise HakoPublishError(
                        cm.EXIT_CONFLICT,
                        "HAKO_NOTE_ANCHOR_NOT_FOUND",
                        "Specified anchor_text was not found in remote chapter content.",
                        {"note_id": ap["note_id"], "anchor_text": str(spec["anchor_text"])},
                    )
                fields["content"] = ap["after_content"]
                if ap["status"] == "READY":
                    edit_spans = [[ap["insert_offset"], ap["insert_offset"], "", f"[note{ap['note_id']}]"]]
                    note_attach = {
                        "note_id": ap["note_id"],
                        "anchor_text": ap["anchor_text"],
                        "position": ap["position"],
                        "insert_offset": ap["insert_offset"],
                    }
            elif "content" in job:
                fields["content"] = _checked_editor_content(row["content"], job["content"])
            for key in ("title", "complete"):
                if key in job:
                    fields[key] = job[key]
            _require(fields["complete"] in ("0", "1") and fields["reason"].strip() and
                     fields["content"].strip() and job.get("before_sha256") == _digest(row), "HAKO_EDIT_BASE")
            anchors = _NOTE_ANCHOR_ID_RE.findall(fields["content"])
            _require(set(anchors) <= set(notes) and "[[note" not in fields["content"].lower() and
                     re.findall(r"<img\b[^>]*>", row["content"], re.I) ==
                     re.findall(r"<img\b[^>]*>", fields["content"], re.I), "HAKO_ANCHORS")
            noop = {k: fields[k] for k in row} == row
    if "title" in fields:
        _require(fields["title"].strip() and len(fields["title"].splitlines()) == 1, "HAKO_TITLE")
    if path:
        form = _HakoForm(modal if op in ("delete", "delete-book") else _get(request, site, path), site, action)
        token = form.one("_token")
        for key in ("book_id", "series_id", "chapter_id"):
            if key in fields:
                _require(form.one(key) == fields[key], "HAKO_WRONG_ID")
        if op == "rename-book":
            _require(_nfc(form.one("title")) == _nfc(state["titles"][book]) and form.fields.get("download") == [""],
                     "HAKO_BOOK_DRIFT")
        if op.startswith("order-"):
            _require(form.fields.get("order[]") == ids, "HAKO_ORDER_DRIFT")
        if op == "batch":
            _require(form.fields.get("chapters_file") == [""], "HAKO_BATCH_FIELD")
    plan_doc: dict[str, Any] = dict(
        action=action,
        fields=fields,
        before=before,
        batch_sha256=hashlib.sha256(upload).hexdigest() if upload else None,
    )
    if noop:
        plan_doc["noop"] = True
    if edit_spans is not None:
        plan_doc["edit_spans"] = edit_spans
    if note_attach is not None:
        plan_doc["note_attach"] = note_attach
    if undo_meta is not None:
        plan_doc["undo_meta"] = undo_meta
    return plan_doc, token, upload


def _submit_admin(request, job, plan, token, upload):
    site = job["site"]
    data = dict(plan["fields"], _token=token)
    kwargs = dict(max_redirects=0, max_retries=0, timeout=20000)
    note = job["op"].startswith("note-")
    if upload is not None:
        kwargs["multipart"] = dict(data, chapters_file={
            "name": "chapters.txt", "mimeType": "text/plain", "buffer": upload})
    elif note:
        kwargs.update(multipart=data, headers={"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"})
    elif "order[]" in data:
        kwargs.update(data=urllib.parse.urlencode(data, doseq=True),
                      headers={"Content-Type": "application/x-www-form-urlencoded"})
    else:
        kwargs["form"] = data
    response = request.post(site + plan["action"], **kwargs)
    _checked_response(response)
    if note:
        _require(response.status == 200 and response.json().get("status") == "success", "HAKO_UNKNOWN_SUBMIT")
        return str(response.json().get("note_id", ""))
    if response.status == 200 and job["op"] in ("batch", "delete", "delete-book"):
        _require(not re.search(r"""<form\b[^>]*action=["'][^"']*/login""", response.text(), re.I), "HAKO_AUTH")
        return ""
    loc = urllib.parse.urljoin(site, response.headers.get("location", ""))
    _require(response.status == 302 and loc.startswith(site + "/action/"), "HAKO_UNKNOWN_SUBMIT")
    return urllib.parse.urlsplit(loc).path


def _same_created_html(actual, expected):
    """Allow editor paragraph IDs and one layer of text quote entities only."""
    def normalize(value):
        # Keep tag spelling, quoted attributes (including >), and comments byte-exact.
        parts = re.split(r"""(<!--.*?-->|<(?:[^<>"']|"[^"]*"|'[^']*')*>)""", value, flags=re.S)
        for i in range(0, len(parts), 2):
            parts[i] = re.sub(r"&(?:apos|quot|#0*3[49]|#[xX]0*2[27]);",
                              lambda match: html.unescape(match.group()), parts[i])
        return "".join(parts)
    tags = iter(re.findall(r'<p(?=[ >])[^<>]*>',expected))
    def restore(match):
        original = next(tags,"")
        tag = match.group()
        if tag == original or re.search(r'\sid=',original):
            return tag
        return re.sub(r' id="[0-9]+"(?=[ >])', "", tag, count=1)
    return normalize(re.sub(r'<p(?=[ >])[^<>]*>',restore,actual)) == normalize(expected)


def _verify_admin(request, job, state, cid, plan, reply):
    site, op, sid = job["site"], job["op"], job["series"]
    book, fields, before = job.get("book"), plan["fields"], plan["before"]
    expected = json.loads(json.dumps(state))
    current, page = _admin_snapshot(request, job)
    if op == "batch" and current == state:
        time.sleep(2)  # One delayed read only. Never re-submit.
        current, page = _admin_snapshot(request, job)
    chapters, titles = expected["chapters"], expected["titles"]
    created = []
    status = "VERIFIED"
    extra_result: dict[str, Any] = {}
    if op in ("create-book", "create", "batch"):
        is_book = op == "create-book"
        rows = job["rows"] if op == "batch" else [fields]
        target = expected["books"] if is_book else chapters[book]
        actual = current["books"] if is_book else current["chapters"][book]
        created = actual[len(target):]
        original = set(expected["books"] if is_book else (i for seq in chapters.values() for i in seq))
        if not (len(created) == len(rows) and not original.intersection(created) and len(set(created)) == len(rows)):
            raise HakoPublishError(
                cm.EXIT_CONFLICT,
                "HAKO_CREATION_CONFLICT",
                "Observed created IDs do not match requested count; inspect before retrying.",
                {
                    "expected_count": len(rows),
                    "observed_count": len(created),
                    "created_ids": list(created),
                },
            )
        target.extend(created)
        if is_book:
            _require(reply in (f"/action/book/{created[0]}/edit", f"/action/book/{created[0]}/order"), "HAKO_CREATION_UNPROVEN")
            chapters[created[0]], titles[created[0]] = [], _nfc(fields["title"])
            form = _HakoForm(_get(request, site, f"/action/book/{created[0]}/edit"), site, "/action/book/update")
            _require(form.one("book_id") == created[0] and _nfc(form.one("title")) == _nfc(fields["title"]), "HAKO_BOOK_DRIFT")
        else:
            match = re.fullmatch(r"/action/chapter/(\d+)/edit", reply)
            if match:
                _require(created == [match[1]], "HAKO_CREATION_UNPROVEN")
            else:
                _require(reply == f"/action/series/{sid}/manage" or (op == "batch" and not reply),
                         "HAKO_CREATION_UNPROVEN")
            verified = {}
            for ident, row in zip(created, rows):
                observed, _ = _admin_editor(request, site, ident)
                editor = observed["row"]
                verified[str(ident)] = _digest(editor)
                _require(not observed["notes"] and editor["title"] == row["title"]
                         and editor["complete"] == row.get("complete", "1"), "HAKO_CREATE_MISMATCH")
                if op == "batch":
                    paragraph = re.compile(r'<p(?:\s+id="\d+")?>([^<>]*)</p>')
                    parts = paragraph.findall(editor["content"])
                    _require(not paragraph.sub("", editor["content"]).strip()
                             and [html.unescape(p) for p in parts if p.strip()] ==
                             [line for line in row["text"].splitlines() if line.strip()], "HAKO_BATCH_MISMATCH")
                else:
                    _require(_same_created_html(editor["content"], row["content"]), "HAKO_CREATE_MISMATCH")
    elif op == "rename-book":
        titles[book] = _nfc(fields["title"])
    elif op == "order-books":
        expected["books"] = fields["order[]"]
    elif op == "order-chapters":
        chapters[book] = fields["order[]"]
    elif op in ("delete", "delete-book"):
        is_book = op == "delete-book"
        kind, target = ("book", book) if is_book else ("chapter", cid)
        if current == expected:
            hits = _topic_requests(request, site, sid, target, "t" if is_book else "c")
            _require(len(hits) == 1 and fields["delete_reason"] in next(iter(hits.values())), "HAKO_UNKNOWN_SUBMIT")
            status = "PENDING_REQUEST"
        else:
            if is_book:
                expected["books"].remove(book)
                del chapters[book], titles[book]
            else:
                chapters[book].remove(cid)
            _require(expected == current, "HAKO_DELETE_DRIFT")
            missing = request.get(site + f"/action/{kind}/{target}/edit", max_redirects=0, max_retries=0, timeout=15000)
            _checked_response(missing)
            if missing.status != 404:
                _require(missing.status == 302 and urllib.parse.urljoin(site, missing.headers.get("location", "")) ==
                         site + "/action/error" and re.search("Không tìm thấy " + ("tập" if is_book else "chương"),
                                                           _get(request, site, "/action/error"), re.I), "HAKO_DELETE_DRIFT")
            status = "DELETED"
    else:
        wanted = json.loads(json.dumps(before))
        if op == "move":
            chapters[book].remove(cid)
            chapters[job["destination"]].append(cid)
        elif op in ("edit", "undo"):
            wanted["row"] = {k: fields[k] for k in before["row"]}
        elif op == "note-delete":
            del wanted["notes"][fields["note_id"]]
        else:
            nid = fields.get("note_id", reply)
            if op == "note-create":
                _require(re.fullmatch("[1-9][0-9]*", nid) and nid not in wanted["notes"], "HAKO_NOTE_ID")
                created = [nid]
            wanted["notes"][nid] = fields["content"]
        readback = _admin_editor(request, site, cid)[0]
        _require(readback == wanted, "HAKO_READBACK_MISMATCH")
        if op in ("edit", "undo"):
            b_row, a_row = before["row"], readback["row"]
            used_spans = plan.get("edit_spans")
            if used_spans is None and b_row["content"] != a_row["content"]:
                used_spans = _diff_html_content_spans(b_row["content"], a_row["content"])
            seg_delta = build_remote_delta(
                b_row,
                a_row,
                target={"site": site, "series_id": sid, "book_id": book, "chapter_id": cid},
                spans=used_spans if b_row["content"] != a_row["content"] else [],
                reason=str(fields.get("reason") or ""),
                operation="manage." + op,
                run_id=job.get("run"),
            )
            if seg_delta is not None and not seg_delta.get("omitted_reason"):
                _require(
                    verify_outside_spans_unchanged(b_row["content"], a_row["content"], seg_delta["hunks"]),
                    "HAKO_READBACK_MISMATCH",
                )
                extra_result["outside_unchanged"] = True
                extra_result["edited_segments"] = build_edited_segments(a_row["content"], seg_delta["hunks"])
            if op == "undo":
                um = plan.get("undo_meta") or {}
                if um.get("unresolved"):
                    status = "PARTIAL_VERIFIED"
                    extra_result["unresolved"] = um["unresolved"]
            if plan.get("note_attach"):
                na = plan["note_attach"]
                extra_result["note_attachment"] = verify_note_anchor_position(
                    a_row["content"],
                    readback["notes"],
                    note_id=na["note_id"],
                    anchor_text=na["anchor_text"],
                    position=na["position"],
                )
    _require(expected == current, "HAKO_ORDER_DRIFT")
    result = dict(status=status, id=cid or book, created=created, **extra_result)
    if op in ("create","batch") and created and status=="VERIFIED":
        result["verified"] = verified
    if status == "PENDING_REQUEST":
        result["comment_id"] = next(iter(hits))
    return current, page, result


def _finish_admin(ledger, run, job, cid, state, result, *, plan=None):
    if job["op"] in ("create","batch") and result.get("status") == "VERIFIED":
        mapping = ledger.setdefault("chapters", {})
        used = {str(v.get("chapter_id")) for v in mapping.values()}
        for ident, row in zip(result.get("created",[]), job["rows"] if job["op"]=="batch" else [job]):
            num = row.get("chapter_num")
            old = mapping.get(str(num), {})
            if type(num) is not int or num <= 0 or str(ident) in used or (old and old.get("sync_status") != "deleted"):
                continue
            entry = dict(chapter_id=str(ident), book_id=str(job["book"]), title=row["title"],
                         url=f'{job["site"]}/truyen/{job["series"]}/c{ident}', sync_status="remote_verified")
            if str(ident) in result.get("verified",{}):
                entry["remote_sha256"] = result["verified"][str(ident)]
            mapping[str(num)] = entry
            used.add(str(ident))
        result.pop("verified",None)
    op = job["op"]
    if op == "edit" and result.get("status") == "VERIFIED" and isinstance(plan, dict) and plan.get("before"):
        b_row = plan["before"]["row"]
        a_row = {k: plan["fields"][k] for k in b_row}
        mapped_num: int | None = None
        for k_num, entry in ledger.get("chapters", {}).items():
            if cid and isinstance(entry, dict) and str(entry.get("chapter_id")) == cid:
                if str(k_num).isdigit():
                    mapped_num = int(k_num)
                break
        delta = build_remote_delta(
            b_row,
            a_row,
            target={
                "site": job.get("site"),
                "series_id": job.get("series"),
                "book_id": job.get("book"),
                "chapter_id": cid,
                "chapter_num": mapped_num,
            },
            spans=plan.get("edit_spans") if b_row["content"] != a_row["content"] else [],
            reason=str(job.get("reason") or ""),
            operation="manage.edit",
            run_id=job.get("run"),
        )
        if delta is not None:
            set_last_remote_edit(ledger, delta)
    elif op == "undo" and cid and result.get("status") in ("VERIFIED", "PARTIAL_VERIFIED"):
        if result.get("status") == "VERIFIED":
            clear_last_remote_edit(ledger, cid)
        elif isinstance(plan, dict) and isinstance(plan.get("undo_meta"), dict):
            prune_reverted_from_last_remote_edit(ledger, cid, plan["undo_meta"])
    elif op == "move" and cid and result.get("status") == "VERIFIED":
        prev_delta = get_last_remote_edit(ledger, cid)
        if isinstance(prev_delta, dict):
            tgt = prev_delta.get("target")
            if isinstance(tgt, dict) and str(tgt.get("book_id") or "") == str(job.get("book") or ""):
                tgt["book_id"] = str(job["destination"])
    elif op == "delete" and cid and result.get("status") == "DELETED":
        clear_last_remote_edit(ledger, cid)
    for entry in ledger.get("chapters", {}).values():
        if not cid or not isinstance(entry, dict) or str(entry.get("chapter_id")) != cid:
            continue
        if op == "move":
            entry["book_id"] = job["destination"]
        elif op in ("edit", "undo") and result.get("status") != "NOOP":
            if isinstance(plan, dict) and plan.get("before") and plan.get("fields"):
                a_row = {k: plan["fields"][k] for k in plan["before"]["row"]}
                if op == "undo" or "title" in job:
                    entry["title"] = a_row["title"]
                entry["remote_sha256"] = _digest(a_row)
            elif op == "edit" and "title" in job:
                entry["title"] = job["title"]
                entry.pop("remote_sha256", None)
            entry.pop("content_sha256", None)
            if entry.get("sync_status") != "unknown_submit":
                _clear_chapter_temp_text(entry)
        elif op == "delete" and result["status"] in ("DELETED", "PENDING_REQUEST"):
            entry["sync_status"] = result["status"].lower()
            if result["status"] == "DELETED":
                _clear_chapter_temp_text(entry)
    run["results"].append(result)
    run.update(state=state, pending=None)


def _preview_site(job,site):
    source = job.get("site")
    _require(isinstance(source,str),"HAKO_LEDGER_SCOPE")
    for origin in (site,source):
        _require(origin.startswith("https://") and validate_hako_base_url(origin)==origin, "HAKO_LEDGER_SCOPE")
    updated = dict(job,site=site)
    for key in ("url","volume_url","chapter_url","series_url"):
        if key in job:
            uri = urllib.parse.urlsplit(job[key])
            origin = f"{uri.scheme}://{uri.netloc}"
            _require(origin.startswith("https://") and origin==validate_hako_base_url(origin) and
                     re.match(r"/truyen/"+re.escape(job["series"])+r"(?=[-/]|$)",uri.path), "HAKO_LEDGER_SCOPE")
            if key in ("url","chapter_url") and job.get("id"):
                _require(re.search(r"/c"+re.escape(str(job["id"]))+r"(?=[-/]|$)",uri.path),"HAKO_LEDGER_SCOPE")
            updated[key] = uri._replace(netloc=urllib.parse.urlsplit(site).netloc).geturl()
    return updated


def _manage(request, scope, args, site, ledger, persist, *, authorize=None, expected_next_state=None, pinned=None, preflight=False):
    _require(not getattr(args, "confirm_unapplied", None) or args.reconcile, "HAKO_RECONCILE_ONLY")
    # Caller already checked the run against the resolved novel root. macOS aliases /var to /private/var.
    scope = scope.resolve()
    path = scope / "prepared.json"
    _require(not path.is_symlink() and path.resolve() == path.absolute(), "HAKO_PACKET_PATH")
    is_cleaned = False
    digest = ""
    raw = b""
    packet: dict[str, Any] = {}
    if args.apply:
        _require(path.is_file(), "HAKO_PACKET_PATH")
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        packet = json.loads(raw)
        _require(isinstance(packet, dict) and isinstance(packet.get("request"), dict), "HAKO_PACKET_SCOPE")
        is_cleaned = packet.get("cleaned") is True
        job = packet["request"]
    elif args.reconcile:
        _require(path.is_file(), "HAKO_PACKET_PATH")
        raw = path.read_bytes()
        packet = json.loads(raw)
        _require(isinstance(packet, dict) and isinstance(packet.get("request"), dict), "HAKO_PACKET_SCOPE")
        job = packet["request"]
    else:
        source = scope / "request.json"
        _require(not source.is_symlink() and source.resolve() == source.absolute() and source.is_file(), "HAKO_PACKET_PATH")
        job = json.loads(source.read_bytes())
        _require(isinstance(job, dict), "HAKO_PACKET_SCOPE")
    if pinned:
        frozen = raw if args.apply else source.read_bytes()
        _require(hashlib.sha256(frozen).hexdigest() == pinned and (args.apply or json.loads(frozen) == job),
                 "HAKO_PACKET_CHANGED")
    _require(not any(job.get(k) for k in ("review", "reader_sha256", "preview", "publish_bundle")), "HAKO_PACKET_SCOPE")
    if not args.apply and not args.reconcile and (job.get("site") != site or
            any(k in job for k in ("url","volume_url","chapter_url","series_url"))):
        _require(ledger.get("base_url")==site and str(ledger.get("series_id") or "")==job["series"], "HAKO_LEDGER_SCOPE")
        _require(re.fullmatch("[1-9][0-9]*",job["series"]), "HAKO_SCOPE")  # _admin_snapshot verifies ownership before preview
        job = _preview_site(job,site)
    _require(job["site"] == site and job["novel"] == args.novel and job["run"] == args.packet and
             ledger.get("novel_id") == args.novel and ledger.get("base_url") == site and
             str(ledger.get("series_id") or job["series"]) == job["series"], "HAKO_LEDGER_SCOPE")
    if args.apply and is_cleaned:
        run = ledger.get("admin_runs", {}).get(args.packet)
        _require(isinstance(run, dict) and run.get("sha256") == packet.get("original_sha256") and run.get("cleaned") is True,
                 "HAKO_SPENT")
        _require("closed_unapplied" not in run, "HAKO_SPENT")
        _require(run.get("completed") is True and not run.get("pending"), "HAKO_SPENT")
        return dict(status="OK", operation=job["op"], results=run["results"])
    expires = datetime.fromisoformat(job["expires"])
    _require(args.reconcile or (expires.tzinfo and datetime.now(timezone.utc) < expires), "HAKO_EXPIRED")
    op = job["op"]
    per_chapter = op in ("move", "edit", "undo", "note-create", "note-edit", "note-delete")
    _require(("id" in job) == per_chapter and ("ids" in job) == (op == "delete"), "HAKO_TARGETS")
    targets = job["ids"] if op == "delete" else [job.get("id")]
    _require(isinstance(targets, list) and targets and len(set(targets)) == len(targets)
             and (op != "delete" or all(isinstance(x, str) and re.fullmatch("[1-9][0-9]*", x) for x in targets)),
             "HAKO_TARGETS")
    if args.reconcile:
        run = ledger.get("admin_runs", {}).get(args.packet)
        _require(run and run.get("pending") and hashlib.sha256(raw).hexdigest() == run["sha256"],
                 "HAKO_NO_MATCHING_INTENT")
        pending = run["pending"]
        index = pending["index"]
        cid = targets[index]
        plan = packet["plans"][index]
        if "before_sha256" in pending:
            _require(pending["before_sha256"] == _admin_before_sha(plan.get("before")), "HAKO_NO_MATCHING_INTENT")
        if getattr(args, "confirm_unapplied", None):
            _require(args.confirm_unapplied == run["sha256"], "HAKO_NO_MATCHING_INTENT")
            current, page = _admin_snapshot(request, job)
            last_delta = get_last_remote_edit(ledger, cid) if (op == "undo" and cid) else None
            _require(current == run["state"] and _admin_form(request, _remaining(job,run), current, page, cid, last_delta=last_delta)[0] == plan,
                     "HAKO_REMOTE_DRIFT")
            run.update(closed_unapplied=_compact_pending_record(pending), pending=None, cleaned=True)
            cleanup_ledger_temp_text(ledger)
            persist()
            _scrub_manage_scope(scope, run["sha256"], job, run["state"])
            return dict(status="CLOSED_UNAPPLIED", operation=op, results=run["results"])
        reply = pending.get("reply", "")
        if op in ("create", "batch", "create-book", "note-create"):
            _require("reply" in pending, "HAKO_CREATION_UNPROVEN")
        state, _, result = _verify_admin(request, job, run["state"], cid, plan, reply)
        _finish_admin(ledger, run, job, cid, state, result, plan=plan)
        finished_all = len(run["results"]) == len(targets) and not run.get("pending")
        if finished_all:
            if all(row.get("status") in ("VERIFIED", "NOOP", "DELETED") for row in run["results"]):
                ledger.update(series_id=job["series"], category=job["category"])
            run.update(completed=True, cleaned=True, state={"sha256":_digest(run["state"])})
        cleanup_ledger_temp_text(ledger)
        persist()
        if finished_all:
            _scrub_manage_scope(scope, run["sha256"], job, run["state"])
        return dict(status="RECONCILED", operation=op, results=run["results"])
    state, page = _admin_snapshot(request, job)
    runs = ledger.setdefault("admin_runs", {})
    _require(not any(x.get("pending") for x in runs.values()) and
             not any(x.get("sync_status") == "unknown_submit" for x in ledger["chapters"].values()), "HAKO_UNKNOWN_SUBMIT")
    if preflight:
        _require(state == packet["state"] and args.packet not in runs, "HAKO_ORDER_DRIFT")
        _require([_admin_form(request, job, state, page, cid)[0] for cid in targets] == packet["plans"],
                 "HAKO_REPLAN")
        return dict(status="CHECKED")
    if not args.apply:
        _require(args.packet not in runs, "HAKO_SPENT")
        plans = [
            _admin_form(
                request,
                job,
                state,
                page,
                cid,
                last_delta=(get_last_remote_edit(ledger, cid) if (op == "undo" and cid) else None),
            )[0]
            for cid in targets
        ]
        packet = dict(request=job, state=state, plans=plans)
        raw = json.dumps(packet, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        if path.exists():
            _require(path.read_bytes() == raw, "HAKO_NEW_RUN_REQUIRED")
        else:
            with path.open("xb") as f:
                f.write(raw)
        req_count = sum(0 if p.get("noop") else 1 for p in plans)
        preview_res: dict[str, Any] = dict(
            status="DRY_RUN",
            preview_only=True,
            remote_authorized=False,
            operation=op,
            ids=targets,
            bytes=len(raw),
            sha256=hashlib.sha256(raw).hexdigest(),
            requests=req_count,
        )
        if req_count == 0:
            preview_res["noop"] = True
        if op == "undo" and plans and isinstance(plans[0].get("undo_meta"), dict):
            preview_res["undo_status"] = plans[0]["undo_meta"]["status"]
            if plans[0]["undo_meta"].get("unresolved"):
                preview_res["unresolved"] = plans[0]["undo_meta"]["unresolved"]
        return preview_res
    approved_state = expected_next_state if expected_next_state is not None else packet["state"]
    run = runs.setdefault(args.packet, dict(sha256=digest, results=[], state=approved_state))
    _require("closed_unapplied" not in run, "HAKO_SPENT")
    _require(run["sha256"] == digest and run["state"] == state and len(packet["plans"]) == len(targets),
             "HAKO_ORDER_DRIFT")
    results = run["results"]
    for index in range(len(results), len(targets)):
        cid = targets[index]
        last_delta = get_last_remote_edit(ledger, cid) if (op == "undo" and cid) else None
        plan, token, upload = _admin_form(request, _remaining(job,run), state, page, cid, last_delta=last_delta)
        if not plan.get("noop") and isinstance(request, _PoliteSession):
            request.wait()
        _require(plan == packet["plans"][index] and datetime.now(timezone.utc) < expires, "HAKO_REPLAN")
        _require(not path.is_symlink() and path.resolve() == path.absolute() and path.is_file(), "HAKO_PACKET_PATH")
        _require(hashlib.sha256(path.read_bytes()).hexdigest() == digest, "HAKO_PACKET_CHANGED")
        if authorize:
            authorize()
        if plan.get("noop"):
            ledger["series_id"] = job["series"]
            noop_result = dict(status="NOOP", id=cid or job.get("book"), created=[])
            _finish_admin(ledger, run, job, cid, state, noop_result, plan=plan)
            persist()
            continue
        run["pending"] = {"index": index, "before_sha256": _admin_before_sha(plan["before"])}
        ledger["series_id"] = job["series"]
        persist()
        reply = _submit_admin(request, job, plan, token, upload)
        run["pending"]["reply"] = reply
        persist()
        state, page, result = _verify_admin(request, job, state, cid, plan, reply)
        _finish_admin(ledger, run, job, cid, state, result, plan=plan)
        persist()
    if len(results) == len(targets) and not run.get("pending"):
        if all(row.get("status") in ("VERIFIED", "NOOP", "DELETED") for row in run["results"]):
            ledger.update(series_id=job["series"], category=job["category"])
        run.update(completed=True, cleaned=True, state={"sha256":_digest(run["state"])})
        cleanup_ledger_temp_text(ledger)
        persist()
        _finish_packet_files(_scrub_manage_scope, scope, digest, job, run["state"])
    return dict(status="OK", operation=op, results=results)


def _bundle_edition(workspace, nd, batch, edition):
    profile = cm.load_novel_profile(workspace, nd)
    known = {e["edition_id"] for e in profile.get("editions",[])}
    if not known and "editions" not in profile:
        known = {profile.get("primary_edition_id","default")}
    if batch:
        _require(Path(batch).name == batch and batch not in (".",".."), "HAKO_BUNDLE_SCOPE")
        path = cm.assert_no_junction_escape(nd/"batches"/batch/"BATCH_STATE.json",nd)
        selected = cm.read_json_file(path).get("edition_id") if path.is_file() else None
        _require(not selected or not edition or selected==edition, "HAKO_BUNDLE_SCOPE")
        edition = selected or edition
    if not edition:
        _require(len(known)==1, "HAKO_EDITION_REQUIRED")
        edition = next(iter(known))
    _require(edition in known,"HAKO_BUNDLE_SCOPE")
    return edition


@contextmanager
def _profile_lock(profile,args):
    key = hashlib.sha256(os.path.normcase(os.path.realpath(profile)).encode()).hexdigest()
    lock = Path(tempfile.gettempdir())/("hako_"+key+".lock")
    meta = lock.with_name(lock.name+".meta.json")
    op = f'{args.subcommand} {getattr(args,"novel",None) or getattr(args,"series","")}'
    with ExitStack() as stack:
        try:
            stack.enter_context(cm.NonBlockingFileLock(lock,retries=1))
        except cm.NWUError as exc:
            if exc.code != "LOCK_BUSY": raise
            try:
                op = json.loads(meta.read_bytes()).get("op","")
            except (OSError,ValueError,AttributeError):
                op = ""
            raise HakoPublishError(4,"HAKO_BUSY",f"Browser profile in use. Last operation: {op}") from exc
        try:
            with tempfile.NamedTemporaryFile(dir=lock.parent,delete=False) as f:
                f.write(json.dumps(dict(pid=os.getpid(),op=op)).encode())
            os.replace(f.name,meta)
        except OSError:
            pass
        yield


def _inspect_scope(workspace, args):
    """Resolve only the requested read. Never adopt a site, book or chapter."""
    site, series, book, category = args.site, args.series, args.book, args.category
    if args.novel is not None:
        nd = cm.get_novel_dir(workspace, args.novel)
        path = get_hako_ledger_path(nd)
        if not path.is_file() or path.resolve() != nd.resolve() / "publish" / path.name:
            raise HakoPublishError(cm.EXIT_CONFLICT, "HAKO_LEDGER_SCOPE",
                                   "No local ledger. Inspect with explicit --site --series --book --category instead of --novel.")
        ledger = load_hako_ledger(nd, novel_id=args.novel)
        saved_site = ledger.get("base_url")
        saved_series = str(ledger.get("series_id") or "")
        _require(ledger.get("novel_id") == args.novel and
                 (not site or not saved_site or validate_hako_base_url(site) == saved_site) and
                 (not series or not saved_series or series == saved_series), "HAKO_LEDGER_SCOPE")
        site = site or saved_site
        series = series or saved_series
        if saved_series and saved_site:
            category = category or ledger.get("category")
            if not book:
                default = ledger.get("book_id")
                books = {str(default)} if default else set()
                chapters = ledger.get("chapters")
                _require(isinstance(chapters, dict), "INVALID_HAKO_LEDGER")
                for entry in chapters.values():
                    _require(isinstance(entry, dict), "INVALID_HAKO_LEDGER")
                    books.add(str(entry.get("book_id", default) or ""))
                if len(books) == 1:
                    book = books.pop()
    missing = []
    if args.novel is not None and not site:
        missing.append("--site")
    for name, value in (("--series", series), ("--book", book)):
        if (name == "--book" and value is None and args.novel is None and series and category
                and not getattr(args, "id", None) and not getattr(args, "with_content", False)):
            continue
        if not re.fullmatch("[1-9][0-9]*", value or ""):
            missing.append(name)
    if category not in ("convert", "translation", "original"):
        missing.append("--category")
    if missing:
        raise HakoPublishError(cm.EXIT_USAGE, "HAKO_SCOPE",
                               "Missing or ambiguous. Specify " + ", ".join(missing))
    return site, series, book, category


def _finish_packet_files(scrub, *args, **kwargs):
    """Cleanup happens only after durable readback. Never repeat a verified write."""
    try:
        scrub(*args, **kwargs)
    except Exception as exc:
        raise HakoPublishError(4, "HAKO_CLEANUP_FAILED",
                               "Verified result saved. Inspect local files only, do not resubmit.",
                               {"verified_saved": True}) from exc


def _packet_chain(workspace, nd, args, session, site, names):
    """Freeze one book and one approval baseline for this invocation only."""
    from copy import copy
    manage = args.subcommand == "manage"
    _require(args.subcommand in ("manage", "sync") and not args.reconcile
             and not getattr(args, "confirm_unapplied", None), "HAKO_SINGLE_PACKET_ONLY")
    _require(len(set(n.casefold() for n in names)) == len(names), "HAKO_DUPLICATE")
    filename = ("prepared.json" if args.apply else "request.json") if manage else "update.json"
    reports = [dict(packet=name, status="NOT_RUN") for name in names]
    pins, targets, scopes = [], set(), set()
    baseline = None
    ledger = load_hako_ledger(nd, novel_id=args.novel, base_url=site)

    def pin(path):
        _require(path.is_file() and not path.is_symlink() and path.resolve() == path.absolute(),
                 "HAKO_PACKET_PATH")
        return path.read_bytes()

    def unique(kind, value):
        key = (kind, value)
        _require(key not in targets, "HAKO_DUPLICATE")
        targets.add(key)

    try:
        for index, name in enumerate(names):
            _require(re.fullmatch("[A-Za-z0-9_-]+", name), "HAKO_PACKET_SCOPE")
            path = nd.resolve() / "staging" / name / filename
            raw = pin(path)
            pins.append((path, hashlib.sha256(raw).hexdigest()))
            doc = json.loads(raw)
            _require(not doc.get("cleaned") and not doc.get("_scrubbed"), "HAKO_SPENT")
            job = doc["request"] if manage and args.apply else doc
            _require(job["site"] == site and job["novel"] == args.novel
                     and job.get("owner", "self") == "self" and re.fullmatch("[1-9][0-9]*", job["book"]),
                     "HAKO_LEDGER_SCOPE")
            expires = datetime.fromisoformat(job["expires"])
            _require(expires.tzinfo and datetime.now(timezone.utc) < expires, "HAKO_EXPIRED")
            if manage:
                op = job["op"]
                _require(op in ("create", "batch", "edit") and job["run"] == name, "HAKO_SINGLE_PACKET_ONLY")
                _require(name not in ledger.get("admin_runs", {}), "HAKO_SPENT")
                if op == "edit":
                    unique("id", job["id"])
                else:
                    for row in job["rows"] if op == "batch" else [job]:
                        unique("title", _nfc(row["title"].strip()).casefold())
                        if "chapter_num" in row:
                            unique("num", row["chapter_num"])
                            _require(not ledger["chapters"].get(str(row["chapter_num"]), {}).get("chapter_id"),
                                     "HAKO_DUPLICATE")
                if args.apply:
                    if index == 0:
                        baseline = doc["state"]
                    _require(isinstance(baseline, dict) and doc["state"] == baseline, "HAKO_ORDER_DRIFT")
                mode = "edit" if op == "edit" else "append"
            else:
                _require(job.get("run", name) == name, "HAKO_PACKET_SCOPE")
                mode = job["order_sha256"]
                for item in job["items"]:
                    unique("id", item["before"]["chapter_id"])
                    unique("num", item["chapter_num"])
            scopes.add((job["series"], job["book"], job["category"], mode))
            _require(len(scopes) == 1, "HAKO_PACKET_SCOPE")

        _, book, _, _ = next(iter(scopes))
        expected_next_state = baseline
        for preflight in ([True, False] if args.apply else [False]):
            for index, (path, digest) in enumerate(pins):
                item = copy(args)
                item.packet = names[index]
                item.apply = args.apply and (manage or not preflight)
                _require(hashlib.sha256(pin(path)).hexdigest() == digest, "HAKO_PACKET_CHANGED")
                if not preflight:
                    reports[index]["status"] = "INCOMPLETE"
                result = _dispatch_packet(workspace, nd, item, session, site, expected_next_state,
                                          digest, preflight and manage)
                if preflight:
                    continue
                reports[index].update(status=result["status"], result=result)
                if manage and args.apply:
                    # _verify_admin has checked the exact append and every editor.
                    for row in result["results"]:
                        _require(row["status"] in ("VERIFIED", "NOOP"), "HAKO_CREATION_UNPROVEN")
                        expected_next_state["chapters"][book].extend(row["created"])
                elif manage:
                    state = json.loads(pin(path.with_name("prepared.json")))["state"]
                    if index == 0:
                        baseline = state
                    _require(state == baseline, "HAKO_ORDER_DRIFT")
        return dict(status="OK" if args.apply else "DRY_RUN", packets=reports)
    except Exception as exc:
        details = dict(getattr(exc, "details", {}) or {})
        if details.get("verified_saved"):
            reports[index]["status"] = "VERIFIED_CLEANUP_FAILED"
        details.update(packets=reports, stopped_at=names[index])
        raise HakoPublishError(getattr(exc, "exit_code", 4), getattr(exc, "code", "HAKO_CHAIN_STOP"),
                               f"Stopped at {names[index]} ({type(exc).__name__}). " +
                               (exc.message + " " if getattr(exc, "code", "") == "HAKO_RATE_LIMIT" else "") +
                               ("Verified result saved. Do not resubmit." if details.get("verified_saved")
                                else "Inspect ledger before retrying."),
                               details) from exc


def _dispatch_packet(workspace, nd, args, session, site, expected_next_state=None, pinned=None, preflight=False):
    if args.subcommand == "manage":
        _require(cm.validate_identifier(args.novel, "--novel") == args.novel and
                 re.fullmatch("[A-Za-z0-9_-]+", args.packet), "HAKO_PACKET_SCOPE")
        scope = nd / "staging" / args.packet
        _require(not scope.is_symlink() and scope.resolve() == nd.resolve() / "staging" / args.packet, "HAKO_PACKET_PATH")
        admin = load_hako_ledger(nd, novel_id=args.novel, base_url=site)
        return _manage(session, scope, args, site, admin,
                       lambda: save_hako_ledger(nd, admin), expected_next_state=expected_next_state,
                       pinned=pinned, preflight=preflight)
    _require(re.fullmatch("[A-Za-z0-9_-]+", args.packet) and not args.chapters and not args.allow_title_change,
             "HAKO_PACKET_SCOPE")
    if args.batch is not None:
        cm.validate_identifier(args.batch, "--batch")
    scope = nd / "staging" / args.packet
    _require(not scope.is_symlink() and scope.resolve() == nd.resolve() / "staging" / args.packet, "HAKO_PACKET_PATH")
    path = scope / "update.json"
    _require(not path.is_symlink() and path.resolve() == path.absolute() and path.is_file(), "HAKO_PACKET_PATH")
    raw = path.read_bytes()
    _require(not pinned or hashlib.sha256(raw).hexdigest() == pinned, "HAKO_PACKET_CHANGED")
    packet = json.loads(raw)
    _require(isinstance(packet, dict), "HAKO_PACKET_SCOPE")
    if packet.get("cleaned") is True:
        _require(
            not args.reconcile
            and packet.get("site") == site
            and packet.get("novel") == args.novel
            and (args.batch is None or packet.get("batch") == args.batch),
            "HAKO_PACKET_SCOPE",
        )
        if args.apply:
            ledger_chk = load_hako_ledger(nd, novel_id=args.novel, base_url=site)
            orig_sha = packet.get("original_sha256")
            _require(
                not any(
                    isinstance(v, dict)
                    and v.get("sync_status") == "unknown_submit"
                    and v.get("packet_sha256") == orig_sha
                    for v in ledger_chk.get("chapters", {}).values()
                ),
                "HAKO_UNKNOWN_SUBMIT",
            )
        return {
            "status": "OK" if args.apply else "DRY_RUN",
            "already_completed": True,
            "cleaned": True,
            "original_sha256": packet.get("original_sha256"),
            "results": packet.get("results", []),
        }
    _require(packet["site"] == site and packet["novel"] == args.novel, "HAKO_PACKET_SCOPE")
    if "batch" in packet or args.batch is not None:
        _require(packet.get("batch") == args.batch, "HAKO_PACKET_SCOPE")

    def authorize():
        _require(not path.is_symlink() and path.resolve() == path.absolute() and path.is_file(), "HAKO_PACKET_PATH")
        _require(path.read_bytes() == raw, "HAKO_PACKET_CHANGED")

    def run():
        ledger = load_hako_ledger(nd, novel_id=args.novel, base_url=site)
        _require(ledger["novel_id"] == args.novel, "HAKO_LEDGER_SCOPE")
        return _http_updates(
            session,
            packet,
            ledger,
            lambda: save_hako_ledger(nd, ledger),
            args.apply,
            reconcile=args.reconcile,
            authorize=authorize,
            confirm_unapplied=args.confirm_unapplied,
            packet_path=path,
            run_id=args.packet,
        )
    return run()


def _run_http(workspace, args):
    site = args.site
    if args.subcommand == "inspect":
        site, series, book, category = _inspect_scope(workspace, args)
    cfg = load_hako_config(workspace)
    site = validate_hako_base_url(site or cfg["base_url"])
    profile = Path(cfg["browser_profile_dir"])
    _require(profile.is_dir() and site.startswith("https://"), "HAKO_PROFILE")
    require_playwright_or_fail()
    with _profile_lock(profile,args), importlib.import_module("playwright.sync_api").sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(str(profile), headless=True)
        try:
            session = _PoliteSession(ctx.request, cfg)
            if args.subcommand == "inspect":
                if book is None:
                    return {"status": "OK", "books": _listed_books(session, site, series, category, args.owner, allow_empty=True)}
                books, ids = _inventory(session, site, series, book, category, args.owner, allow_empty=True)
                if args.book is None and len(books) != 1:
                    raise HakoPublishError(cm.EXIT_USAGE, "HAKO_SCOPE", "Multiple books on Hako. Specify --book.")
                rows = []
                _require(len(args.id) == len(set(args.id)) and set(args.id) <= set(ids), "HAKO_WRONG_BOOK")
                for cid in args.id:
                    row, _ = _editor(session, site, cid)
                    rows.append({"id": cid, "title": row["title"], "sha256": _digest(row), "complete": row["complete"]})
                    if getattr(args, "with_content", False):
                        rows[-1]["before"] = row
                return {"status": "OK", "books": books, "ids": ids, "order_sha256": _digest([books, ids]), "editors": rows}
            nd = cm.get_novel_dir(workspace, args.novel)
            from copy import copy
            names = args.packet if isinstance(args.packet, list) else [args.packet]
            args = copy(args)
            args.packet = names[0]
            if args.subcommand == "sync" and not (args.apply or args.reconcile) and len(names) == 1:
                return _dispatch_packet(workspace, nd, args, session, site)
            with cm.NonBlockingFileLock(cm.get_os_lock_dir(workspace) / f"novel_{nd.name}.lock"):
                if len(names) == 1:
                    return _dispatch_packet(workspace, nd, args, session, site)
                return _packet_chain(workspace, nd, args, session, site, names)
        finally:
            ctx.close()


def build_parser() -> cm.NWUArgumentParser:
    p = cm.NWUArgumentParser(prog="publish", description="NWU Hako Publisher Adapter (clean-room stdlib + optional Playwright)")
    cm.add_global_flags(p)
    sub = p.add_subparsers(dest="subcommand", required=True)

    sp_doc = sub.add_parser("doctor")
    cm.add_global_flags(sp_doc, suppress_defaults=True)

    inspect = sub.add_parser("inspect", help="Read authenticated order and editor hashes without adoption")
    inspect.add_argument("--novel", help="Read known scope from the local ledger. Specify missing or ambiguous fields.")
    inspect.add_argument("--series")
    inspect.add_argument("--book", help="Omit with --series and --category to list volumes only")
    inspect.add_argument("--category", choices=("convert", "translation", "original"))
    inspect.add_argument("--owner", choices=("self", "shared"), default="self")
    inspect.add_argument("--id", action="append", default=[])
    inspect.add_argument("--with-content", action="store_true", help="Include private editor text for explicitly selected IDs only. Keep output local.")
    inspect.add_argument("--site")
    verify = sub.add_parser("verify-bundle")
    verify.add_argument("--folder", required=True, type=Path)
    verify.add_argument("--sha256", required=True)
    verify.add_argument("--check-reader", action="store_true",
                        help="Also compare bundle chapter bytes and notes against the current Reader in workspace")
    manage = sub.add_parser("manage", help="Preview, apply, or reconcile a private Hako chapter, book, note, or undo request")
    manage.description = ("request.json: site, novel, series, book, run, expires, category, op. "
                          "create: chapter_num/title/content. batch: rows of chapter_num/title/text. "
                          "edit: id, before_sha256, reason and content/edits. delete: ids, expected_order and expected_titles. See CLI_INTERFACE.md.")
    manage.add_argument("--novel", required=True)
    manage.add_argument("--packet", action="append", required=True, help="Run folder. Repeat for same-book creation or separate edits")
    manage.add_argument("--site")
    mode = manage.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--reconcile", action="store_true", help="Verify an uncertain result without another POST")
    manage.add_argument("--confirm-unapplied", metavar="SHA256",
                        help="With --reconcile only, close a verified unchanged run after owner review")
    for command in (inspect, verify, manage):
        command.add_argument("--workspace", default=argparse.SUPPRESS)
        command.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    sp_sync = sub.add_parser("sync")
    cm.add_global_flags(sp_sync, suppress_defaults=True)
    sp_sync.add_argument("--novel", required=True)
    sp_sync.add_argument("--batch", default=None)
    sp_sync.add_argument("--edition", default=None)
    sp_sync.add_argument("--chapters", default=None)
    sp_sync.add_argument("--allow-title-change", action="store_true")
    sp_sync.add_argument("--max-note-chars", type=int, default=None)
    sp_sync.add_argument("--site")
    sp_sync.add_argument("--packet", action="append", help="Approved update folder under staging. Repeat within one book")
    sp_sync.add_argument("--confirm-unapplied", metavar="SHA256", help="Close an unchanged update after owner review with --reconcile")
    sync_mode = sp_sync.add_mutually_exclusive_group()
    sync_mode.add_argument("--reconcile", action="store_true", help="Read back a pending update without submitting")
    sync_mode.add_argument("--apply", action="store_true", help="Apply exact scoped HTTP update packet")

    sp_bun = sub.add_parser("export-bundle")
    cm.add_global_flags(sp_bun, suppress_defaults=True)
    sp_bun.add_argument("--novel", required=True)
    sp_bun.add_argument("--batch", default=None)
    sp_bun.add_argument("--edition", default=None)
    sp_bun.add_argument("--chapters", default=None)
    sp_bun.add_argument("--out-dir", required=True)
    sp_bun.add_argument("--note-mode", choices=["keep", "endnotes", "strip"], default="keep")

    sp_del = sub.add_parser("plan-delete")
    sp_del.add_argument("--site", help="HTTPS base matching this ledger")
    cm.add_global_flags(sp_del, suppress_defaults=True)
    sp_del.add_argument("--novel", required=True)
    sp_del.add_argument("--chapters", required=True)
    sp_del.add_argument("--volume-total-chapters", type=int, default=None)
    sp_del.add_argument("--volume-url", default=None)
    sp_del.add_argument("--reason", default="")

    return p


def _dispatch(argv: list[str]) -> tuple[dict[str, Any], bool]:
    # Support optional leading 'hako' adapter token: `nwu.py publish hako doctor` or `nwu.py publish doctor`
    clean_argv = list(argv)
    index = 0
    while index < len(clean_argv):
        token = clean_argv[index]
        if token == "--workspace":
            index += 2
        elif token == "--json" or token.startswith("--workspace="):
            index += 1
        else:
            if token == "hako":
                del clean_argv[index]
            break
    parser = build_parser()
    args = parser.parse_args(clean_argv)
    workspace = cm.resolve_workspace_root(args.workspace)
    as_json = bool(getattr(args, "json", False))
    adapter = HakoPublisherAdapter()

    if args.subcommand == "sync" and args.reconcile and not args.packet:
        raise HakoPublishError(cm.EXIT_USAGE, "HAKO_PACKET_REQUIRED", "Select the original --packet to reconcile.")
    if args.subcommand == "verify-bundle":
        return verify_bundle(
            args.folder,
            args.sha256,
            workspace=workspace,
            compare_reader=bool(getattr(args, "check_reader", False)),
        ), as_json
    if args.subcommand in ("inspect", "manage") or (args.subcommand == "sync" and args.packet):
        try:
            result = _run_http(workspace, args)
        except HakoPublishError:
            raise
        except Exception as exc:
            raise HakoPublishError(cm.EXIT_IO, "HAKO_STOP", type(exc).__name__) from None
        return result, as_json

    if args.subcommand == "doctor":
        return adapter.doctor(workspace), as_json

    if args.subcommand == "export-bundle":
        novel_id = cm.validate_identifier(args.novel, "--novel")
        batch_id = cm.validate_identifier(args.batch, "--batch") if args.batch is not None else None
        edition_id = cm.validate_identifier(args.edition, "--edition", max_edition=True) if args.edition is not None else None
        nd = cm.get_novel_dir(workspace, novel_id)
        with cm.novel_commit_lock(nd):
            edition_id = _bundle_edition(workspace,nd,batch_id,edition_id)
            chapters = _load_reader_for_export(workspace, novel_id, batch_id, args.chapters, edition_id=edition_id)
            result = export_publish_bundle(
                workspace,
                novel_id=novel_id,
                batch_id=batch_id,
                edition_id=edition_id,
                chapters=chapters,
                out_dir=Path(args.out_dir).resolve(),
                note_mode=args.note_mode,
            )
        return result, as_json

    if args.subcommand == "plan-delete":
        novel_id = cm.validate_identifier(args.novel, "--novel")
        novel_dir = cm.get_novel_dir(workspace, novel_id)
        cfg = load_hako_config(workspace)
        site = validate_hako_base_url(getattr(args,"site",None) or cfg["base_url"])
        ledger = load_hako_ledger(novel_dir, novel_id=novel_id, base_url=site)
        chs = cm.parse_chapter_selection(args.chapters)
        _check_delete_scope(ledger, novel_id, site)
        targets = []
        for ch_num in chs:
            entry = (ledger.get("chapters") or {}).get(str(ch_num)) or {}
            targets.append(
                {
                    "chapter_num": ch_num,
                    "chapter_id": entry.get("chapter_id") or "",
                    "title": entry.get("title") or f"Chương {ch_num}",
                    "url": entry.get("url") or f"{site}/truyen/{ledger['series_id']}/c{entry.get('chapter_id') or 0}",
                    "published_at": entry.get("published_at"),
                }
            )
        plan = adapter.plan_delete(
            targets,
            volume_total_chapters=args.volume_total_chapters,
            volume_url=args.volume_url,
            reason=args.reason,
            base_url=site,
        )
        return {"status": "OK", "plan_only": True, "remote_authorized": False,
                "operation": "publish.hako.plan-delete", **plan.to_dict(),
                "native": chapter_delete_preview(targets, plan, args.reason)}, as_json

    if args.subcommand == "sync":
        novel_id = cm.validate_identifier(args.novel, "--novel")
        batch_id = cm.validate_identifier(args.batch, "--batch") if args.batch is not None else None
        edition_id = cm.validate_identifier(args.edition, "--edition", max_edition=True) if args.edition is not None else None
        if not args.apply:
            chapters = _load_chapters_from_reader(workspace, novel_id, batch_id, args.chapters, edition_id=edition_id)
            plan = adapter.plan_sync(
                workspace,
                novel_id=novel_id,
                chapters=chapters,
                allow_title_change=bool(args.allow_title_change),
                max_note_chars=args.max_note_chars,
            )
            return {"status": "DRY_RUN", "preview_only": True, "remote_authorized": False,
                    "operation": "publish.hako.sync", **plan.to_dict()}, as_json
        _require(False, "HAKO_EXACT_PACKET_REQUIRED")

    raise HakoPublishError(cm.EXIT_USAGE, "UNKNOWN_SUBCOMMAND", f"Unknown publish subcommand: {args.subcommand}")


def main(argv: list[str] | None = None) -> int:
    return cm.run_cli_main(_dispatch, argv)


if __name__ == "__main__":
    sys.exit(main())
