"""NWU Helper 1: batch.py — Batch Lifecycle, Tier-1 Concurrency, Chapter Sets & Slicing.

100% Python 3 stdlib, Windows UTF-8 explicit I/O, novel-agnostic.
Implements subcommands from workflow/helpers/CLI_INTERFACE.md:
  init-novel, init-preset-snapshot, parse-range, probe-source, convert-source,
  start, resume, close, check-source, pending-terms, slice-window, diff-master,
  mark-reviewed, mark-hold, release-hold, mark-posted, switch-w3-lane, w3-next, w3-record,
  glossary-query, render-gate-report, build-review-pkg, scan-adoption-inputs, preset-list, preset-scaffold
"""

from __future__ import annotations

import argparse
import collections
import contextlib
import copy
import html
from html.parser import HTMLParser
import io
import json
import math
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

# Common Chinese grammatical stopwords (Simplified + Traditional) excluded from W2 pending-terms n-gram mining
_CJK_STOPWORDS = {
    "我们", "你们", "他们", "她们", "它们", "自己", "什么", "怎么", "为什么", "因为",
    "所以", "但是", "可是", "不过", "虽然", "如果", "就是", "还是", "或者", "已经",
    "没有", "不是", "可以", "可能", "应该", "需要", "开始", "时候", "地方", "事情",
    "东西", "这样", "那样", "这里", "那里", "现在", "刚才", "突然", "立刻", "马上",
    "然后", "接着", "之后", "之前", "一直", "一样", "一些", "一个", "一种", "一下",
    "只是", "只有", "只要", "这么", "那么", "非常", "十分", "完全", "其实", "确实",
    "看着", "说道", "问道", "笑着", "点点头", "摇摇头", "不知道", "看起来",
    # Traditional equivalents & high-frequency prose glue
    "我們", "你們", "他們", "她們", "它們", "什麼", "怎麼", "為什麼", "因為", "雖然",
    "還是", "已經", "沒有", "應該", "開始", "時候", "東西", "這樣", "那樣", "這裡",
    "那裡", "現在", "剛才", "然後", "接著", "之後", "之前", "一樣", "一個", "一種",
    "這麼", "那麼", "其實", "確實", "看著", "說道", "問道", "笑著", "點點頭", "搖搖頭",
    "看起來", "不過", "還好", "來說", "的話", "這種", "那種", "看到", "真的", "大家",
    "知道", "不會", "到了", "也是", "突然", "立刻", "馬上",
}

_COMPACT_MASTER_FIELDS: tuple[str, ...] = (
    "canonical_id",
    "source",
    "source_variants",
    "target",
    "senses",
    "category",
    "gender",
    "scope",
    "target_lock",
    "decision_status",
    "negative_guards",
    "first_use",
)


def _compact_master_term(term: dict[str, Any]) -> dict[str, Any]:
    """Project high-signal fields for W2 window lookup (~80-85% smaller; full notes via glossary-query)."""
    out: dict[str, Any] = {}
    for k in _COMPACT_MASTER_FIELDS:
        if k not in term:
            continue
        v = term[k]
        if v is None or v == "" or v == []:
            continue
        out[k] = v
    return out


_HAN_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")


def _compute_source_volume_stats(
    slices: list[Any],
    raw_bytes: bytes,
    source_lang: str = "zh",
) -> dict[str, Any]:
    """Compute language-appropriate volume statistics (pure stdlib; never conflates Han chars with words/tokens)."""
    per_ch_chars: list[tuple[int, int]] = []
    total_chars = 0
    nonspace_chars = 0
    han_cjk_chars = 0
    word_count_spaced = 0
    for sl in slices:
        txt = (getattr(sl, "heading_line", "") + "\n" + getattr(sl, "body_text", "")).strip()
        c_len = len(txt)
        total_chars += c_len
        nonspace_chars += sum(1 for ch in txt if not ch.isspace())
        han_cjk_chars += len(_HAN_CJK_RE.findall(txt))
        word_count_spaced += len(txt.split())
        per_ch_chars.append((int(getattr(sl, "chapter_num", 0)), c_len))
    lens = sorted(x[1] for x in per_ch_chars)
    if lens:
        n = len(lens)
        median_c = lens[n // 2] if n % 2 == 1 else (lens[n // 2 - 1] + lens[n // 2]) // 2
        p90_c = lens[min(n - 1, int(math.ceil(n * 0.90)) - 1)]
        mean_c = round(sum(lens) / n, 1)
        mega_thresh = max(8000, int(median_c * 2.5))
        mega_chs = [ch_n for ch_n, c_len in per_ch_chars if c_len >= mega_thresh][:25]
        ch_stats: dict[str, Any] = {
            "min": lens[0],
            "median": median_c,
            "p90": p90_c,
            "max": lens[-1],
            "mean": mean_c,
            "mega_chapter_threshold_chars": mega_thresh,
            "mega_chapters": mega_chs,
        }
    else:
        ch_stats = {"min": 0, "median": 0, "p90": 0, "max": 0, "mean": 0.0, "mega_chapter_threshold_chars": 8000, "mega_chapters": []}
    slang = (source_lang or "zh").strip().lower()
    lang_base = slang.split("-", 1)[0].split("_", 1)[0]
    if lang_base == "zh":
        primary_unit, primary_count = "han_cjk_chars", han_cjk_chars
    elif lang_base in {"ja", "ko", "th"}:
        primary_unit, primary_count = "nonspace_chars", nonspace_chars
    else:
        primary_unit, primary_count = "words", word_count_spaced
    return {
        "source_lang": slang,
        "total_bytes": len(raw_bytes),
        "chapter_count": len(slices),
        "total_chars": total_chars,
        "nonspace_chars": nonspace_chars,
        "han_cjk_chars": han_cjk_chars,
        "word_count_spaced": word_count_spaced,
        "primary_unit": primary_unit,
        "primary_count": primary_count,
        "chapter_char_stats": ch_stats,
    }


def _collect_w6_signals_summary(novel_dir: Path, batch_dir: Path) -> dict[str, Any]:
    """Read-only, non-blocking F06 summary of W6 feedback signals & W3 newterms for batch.py close."""
    latest_by_id: dict[str, dict[str, Any]] = {}
    malformed_lines = 0
    for scope_lbl, qpath in (
        ("batch", batch_dir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"),
        ("novel", novel_dir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"),
    ):
        if not qpath.is_file() or qpath.is_symlink():
            continue
        try:
            raw_lines = cm.read_utf8_strict(qpath).splitlines()
        except Exception:
            malformed_lines += 1
            continue
        for ln in raw_lines:
            if not ln.strip():
                continue
            try:
                obj = cm.strict_json_loads(ln)
            except Exception:
                malformed_lines += 1
                continue
            if not isinstance(obj, dict):
                malformed_lines += 1
                continue
            tgt = str(obj.get("target_stage") or "").strip().upper()
            fid = str(obj.get("feedback_id") or obj.get("item_id") or "").strip()
            if tgt == "W6" and fid:
                latest_by_id[f"{scope_lbl}:{fid}"] = {
                    "id": fid,
                    "scope": scope_lbl,
                    "status": str(obj.get("status") or "PENDING").strip().upper(),
                }
    pending_ids = sorted(v["id"] for v in latest_by_id.values() if v["status"] == "PENDING")
    deferred_ids = sorted(v["id"] for v in latest_by_id.values() if v["status"] == "DEFERRED")
    nt_count = 0
    nt_p = batch_dir / "staging" / "w3_newterms_merged.json"
    if nt_p.is_file() and not nt_p.is_symlink():
        try:
            nt_doc = cm.read_json_file(nt_p)
            if isinstance(nt_doc, dict):
                nt_count = int(nt_doc.get("term_count") or len(nt_doc.get("terms") or []))
        except Exception:
            nt_count = 0
            malformed_lines += 1
    return {
        "w6_pending_count": len(pending_ids),
        "w6_deferred_count": len(deferred_ids),
        "w6_pending_ids": pending_ids[:25],
        "w6_deferred_ids": deferred_ids[:25],
        "w3_newterms_merged_count": nt_count,
        "has_actionable_w6_signals": bool(pending_ids or deferred_ids or nt_count > 0),
        "malformed_lines": malformed_lines,
        "stats_complete": malformed_lines == 0,
        "non_blocking": True,
        "explicit_opt_out_preserves_pending": True,
    }


def _dump_compact_json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def _dump_one_record_per_line_json_bytes(doc: dict[str, Any], *, max_line_bytes: int = 1024) -> bytes:
    """Emit valid strict JSON with compact 1-record-per-line list elements (lines <= max_line_bytes UTF-8)."""
    lines: list[str] = ["{"]
    items = list(doc.items())
    for idx, (k, v) in enumerate(items):
        comma = "," if idx < len(items) - 1 else ""
        k_json = json.dumps(k, ensure_ascii=False, allow_nan=False)
        if isinstance(v, list) and v and all(isinstance(el, dict) for el in v):
            lines.append(f"  {k_json}: [")
            for j, el in enumerate(v):
                el_comma = "," if j < len(v) - 1 else ""
                one_ln = "    " + json.dumps(el, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + el_comma
                if len(one_ln.encode("utf-8")) <= max_line_bytes:
                    lines.append(one_ln)
                else:
                    pretty_el = json.dumps(el, ensure_ascii=False, indent=2, allow_nan=False).splitlines()
                    for pi, pln in enumerate(pretty_el):
                        suf = el_comma if pi == len(pretty_el) - 1 else ""
                        lines.append("    " + pln + suf)
            lines.append(f"  ]{comma}")
        else:
            one_kv = f"  {k_json}: " + json.dumps(v, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + comma
            if len(one_kv.encode("utf-8")) <= max_line_bytes:
                lines.append(one_kv)
            else:
                pretty_v = json.dumps(v, ensure_ascii=False, indent=2, allow_nan=False).splitlines()
                lines.append(f"  {k_json}: " + pretty_v[0])
                for pi, pln in enumerate(pretty_v[1:], 1):
                    suf = comma if pi == len(pretty_v) - 1 else ""
                    lines.append("  " + pln + suf)
    lines.append("}")
    return ("\n".join(lines) + "\n").encode("utf-8")

_RULE_ID_LINE_RE = re.compile(r"\[rule_id:\s*([^\]]+)\]")
_SECTION_HEADING_RE = re.compile(r"^##\s+Section\s+`([^`]+)`")
_VIP_DIALOGUE_QUOTE_RE = re.compile(r'[“”「」『』"]')
_VIP_PAYWALL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"VIP\s*章节.*(?:订阅|购买|解锁)", re.IGNORECASE | re.DOTALL),
    re.compile(r"请(?:先)?(?:订阅|购买|登录|充值).*(?:正版|VIP|完整|继续阅读|后续)", re.IGNORECASE | re.DOTALL),
    re.compile(r"防盗章|订阅比例不足|未订阅本[章卷]|本[章节](?:为|是)\s*VIP|需要订阅后(?:才能)?阅读", re.IGNORECASE),
    re.compile(
        r"(?:本?章节|内容|正文|加载|界面).{0,24}(?:稍后|过(?:一|两)?小时|晚点).*(?:刷新|替换)"
        r"|(?:稍后|过(?:一|两)?小时|晚点).{0,24}(?:刷新|替换).{0,24}(?:重试|继续|章节|正文)"
        r"|支持正版.*(?:起点|晋江|纵横|刺猬猫|飞卢)",
        re.IGNORECASE,
    ),
)


def _is_vip_paywall_stub(body_stripped: str) -> bool:
    """Detect short unquoted VIP/anti-piracy paywall stubs without false-positiving dialogue or short valid chapters."""
    if not body_stripped:
        return False
    nonempty = [ln.strip() for ln in body_stripped.splitlines() if ln.strip()]
    if len(nonempty) > 6 or cm.count_cjk_chars(body_stripped) > 200:
        return False
    if _VIP_DIALOGUE_QUOTE_RE.search(body_stripped):
        return False
    return any(rx.search(body_stripped) for rx in _VIP_PAYWALL_PATTERNS)


def _extract_seeded_preset_canon_rules(snapshot_files: dict[str, bytes], *, max_per_preset: int = 20) -> str:
    """Project concise actionable rules from resolved preset markdown files into CANON_STYLE.md."""
    rule_lines: list[str] = ["", "## Section `S00_SEEDED_GENRE_RULES`", ""]
    rule_idx = 0
    for srel in sorted(snapshot_files.keys()):
        if not srel.lower().endswith(".md"):
            continue
        text = snapshot_files[srel].decode("utf-8", errors="replace").lstrip("\ufeff")
        slug = re.sub(r"[^A-Za-z0-9]+", "_", Path(srel).stem).strip("_").upper() or "PRESET"
        in_fm = False
        in_comment = False
        in_fence = False
        per_file_count = 0
        for ln_idx, raw_ln in enumerate(text.splitlines(), 1):
            s = raw_ln.strip()
            if in_comment:
                if "-->" in s:
                    in_comment = False
                continue
            if "<!--" in s:
                if "-->" not in s:
                    in_comment = True
                continue
            if s.startswith(("```", "~~~")):
                in_fence = not in_fence
                continue
            if in_fence or not s:
                continue
            if s == "---":
                if ln_idx == 1:
                    in_fm = True
                elif in_fm:
                    in_fm = False
                continue
            if in_fm or s.startswith("#") or set(s) <= {"-", "*"}:
                continue
            body = ""
            if s.startswith(("- ", "* ")):
                body = s[2:].strip()
            else:
                m_num = re.match(r"^\d+\.\s+(.+)$", s)
                if m_num:
                    body = m_num.group(1).strip()
            if not body or body.lower().startswith(("slug:", "display_name:", "description:")):
                continue
            rule_idx += 1
            per_file_count += 1
            if "[rule_id:" not in body:
                body = f"{body} [rule_id: S00-PRESET-{slug}-{rule_idx:02d}]"
            rule_lines.append(f"- {body}")
            if per_file_count >= max_per_preset:
                break
    if rule_idx == 0:
        return ""
    return "\n".join(rule_lines) + "\n"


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
            allow_unresolved_source=bool(getattr(args, "allow_unresolved_source", False)),
            override_reason=getattr(args, "reason", None),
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
        req_w3_lane = getattr(args, "w3_lane", None)
        req_w3_adapter = getattr(args, "w3_adapter", None)
        prefs_doc_st: dict[str, Any] = {}
        prefs_p_st = workspace / "user_config" / "USER_PREFERENCES.json"
        if prefs_p_st.is_file():
            with contextlib.suppress(Exception):
                prefs_doc_st = cm.read_json_file(prefs_p_st)
        novel_pref_st = (prefs_doc_st.get("novel_prefs") or {}).get(novel_id) if isinstance(prefs_doc_st.get("novel_prefs"), dict) else None
        if not isinstance(novel_pref_st, dict):
            novel_pref_st = {}
        eff_w3_lane = req_w3_lane or novel_pref_st.get("default_w3_lane") or profile.get("default_w3_lane") or "external_tbl"
        if req_w3_adapter is not None:
            eff_w3_adapter = str(req_w3_adapter)
            if eff_w3_lane == "agent_direct" and eff_w3_adapter != "agent_direct":
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_W3_ADAPTER", "agent_direct lane requires w3_adapter='agent_direct'")
            if eff_w3_lane != "agent_direct" and eff_w3_adapter == "agent_direct":
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_W3_ADAPTER", f"{eff_w3_lane!r} lane cannot use w3_adapter='agent_direct'")
            if req_w3_lane is None and eff_w3_adapter != "tbl" and eff_w3_lane == "external_tbl":
                eff_w3_lane = "external_adapter"
        elif eff_w3_lane == "agent_direct":
            eff_w3_adapter = "agent_direct"
        else:
            prof_ad = novel_pref_st.get("default_w3_adapter") or profile.get("default_w3_adapter")
            eff_w3_adapter = str(prof_ad) if isinstance(prof_ad, str) and prof_ad != "agent_direct" else "tbl"
        qa_mode = str(getattr(args, "qa_mode", None) or "full_mode")
        review_scope = str(getattr(args, "review_scope", None) or "all")
        if review_scope == "flagged_only" and qa_mode != "light_mode":
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_REVIEW_SCOPE", "review_scope='flagged_only' requires qa_mode='light_mode'")
        req_indep_qa = str(getattr(args, "independent_qa", None) or "auto").strip().lower()
        if qa_mode == "light_mode":
            if req_indep_qa == "on":
                raise cm.NWUError(
                    cm.EXIT_USAGE,
                    "LIGHT_MODE_INDEPENDENT_QA_CONFLICT",
                    "light_mode (all or flagged_only) enforces Independent QA OFF for both W4 and W6; use --qa-mode full_mode to enable Independent QA.",
                )
            independent_qa_enabled = False
        elif req_indep_qa == "off":
            independent_qa_enabled = False
        elif req_indep_qa == "on":
            independent_qa_enabled = True
        else:
            prefs_path = workspace / "user_config" / "USER_PREFERENCES.json"
            pref_indep: bool | None = None
            if prefs_path.is_file():
                try:
                    pdoc = cm.read_json_file(prefs_path)
                    nprefs = pdoc.get("novel_prefs") if isinstance(pdoc, dict) else None
                    if isinstance(nprefs, dict) and isinstance(nprefs.get(novel_id), dict):
                        np_val = nprefs[novel_id].get("independent_qa")
                        if isinstance(np_val, bool):
                            pref_indep = np_val
                    if pref_indep is None and isinstance(pdoc, dict):
                        wp_val = pdoc.get("default_independent_qa")
                        if isinstance(wp_val, bool):
                            pref_indep = wp_val
                except Exception:
                    pref_indep = None
            independent_qa_enabled = True if pref_indep is None else pref_indep
        batch_state = {
            "schema_version": 1,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "edition_id": canonical_edition,
            "reserved_range": {"start": rng["start"], "end": rng["end"]},
            "active_chapters": chapters_list,
            "releasable_chapters": list(chapters_list),
            "coord_mode": profile["coord_mode"],
            "qa_mode": qa_mode,
            "review_scope": review_scope,
            "independent_qa_enabled": independent_qa_enabled,
            "spot_checked": False,
            "audited_chapters": [],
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
            "w3_lane": eff_w3_lane,
            "w3_adapter": eff_w3_adapter,
            "w3_lane_generation": 1,
            "raw0_origin": None,
            "w3_merged_raw0_sha": None,
            "w3_chunks": [],
            "w3_translator_sessions": [],
            "w3_contamination_flag": "CLEAN",
            "last_session_id": args.session,
            "updated_at": now,
        }
        bs_errs = vs.validate_json_schema(batch_state, vs.load_schema(cm.schemas_dir(workspace), "BATCH_STATE.schema.json"))
        bs_errs.extend(vs.validate_batch_state_invariants(batch_state))
        if bs_errs:
            raise cm.NWUError(cm.EXIT_USAGE, "BATCH_STATE_INVALID", bs_errs[0], {"errors": bs_errs})

        upd_rem: dict[str, Any] = {"should_remind": False, "reason": "skipped"}
        with contextlib.suppress(Exception):
            upd_rem = cm.check_offline_update_reminder(workspace)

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
            "qa_mode": qa_mode,
            "review_scope": review_scope,
            "authority_version": live_auth_ver,
            "seen_system_rules_version": sys_ver["rules_version"],
            "recovered_intents": recovered,
            "update_reminder": upd_rem,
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
        if not rpath.is_file():
            continue
        if not bspath.is_file():
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "INVALID_PREDECESSOR_STATE",
                f"Missing predecessor BATCH_STATE.json beside Reader_CURRENT.txt in {bdir}",
            )
        try:
            bs = cm.strict_json_loads(cm.read_utf8_strict(bspath))
        except (cm.NWUError, json.JSONDecodeError, ValueError, OSError) as exc:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "INVALID_PREDECESSOR_STATE",
                f"Corrupt predecessor BATCH_STATE.json at {bspath}: {exc}",
            ) from exc
        if not isinstance(bs, dict):
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "INVALID_PREDECESSOR_STATE",
                f"Invalid predecessor BATCH_STATE.json structure at {bspath}",
            )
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
        w3_contam_warning: str | None = None
        w3_sessions = list(bs_doc.get("w3_translator_sessions") or [])
        mark_w3_contam = (
            bs_doc.get("stage") == "W4"
            and bs_doc.get("raw0_origin") == "w3_direct"
            and args.session in w3_sessions
        )
        if mark_w3_contam:
            w3_contam_warning = (
                f"W4 session {args.session!r} matches a W3_DIRECT translator session; "
                "batch flagged w3_contamination_flag='CONTAMINATED'. Use a fresh-context Blind Review subagent for W4."
            )

        if rotated or (mark_w3_contam and bs_doc.get("w3_contamination_flag") != "CONTAMINATED"):
            new_bs = copy.deepcopy(bs_doc)
            if rotated:
                new_ab = copy.deepcopy(ab_doc)
                new_ab["updated_at"] = now
                new_ab["active_batches"][slot_idx]["session_id"] = args.session
                new_ab["active_batches"][slot_idx]["slot_generation"] = slot["slot_generation"] + 1
                new_slot_gen = slot["slot_generation"] + 1
                targets.append((novel_dir / "ACTIVE_BATCHES.json", cm.dump_json_bytes(new_ab)))
                new_bs["last_session_id"] = args.session
                prior_sessions.append(args.session)
                targets.append(
                    (
                        sess_hist_path,
                        cm.dump_json_bytes({"schema_version": 1, "batch_id": batch_id, "sessions": prior_sessions, "updated_at": now}),
                    )
                )
            if mark_w3_contam:
                new_bs["w3_contamination_flag"] = "CONTAMINATED"
            new_bs["updated_at"] = now
            targets.append((batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)))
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
        w3_chunks_list = bs_doc.get("w3_chunks") or []
        w3_summary = {
            "w3_lane": bs_doc.get("w3_lane"),
            "w3_lane_generation": bs_doc.get("w3_lane_generation", 0),
            "raw0_origin": bs_doc.get("raw0_origin"),
            "w3_contamination_flag": bs_doc.get("w3_contamination_flag", "CLEAN"),
            "w3_translator_sessions": list(bs_doc.get("w3_translator_sessions") or []),
            "total_chunks": len(w3_chunks_list),
            "validated_chunks": sum(1 for c in w3_chunks_list if isinstance(c, dict) and c.get("status") == "validated"),
            "claimed_chunks": sum(1 for c in w3_chunks_list if isinstance(c, dict) and c.get("status") == "claimed"),
            "pending_chunks": sum(1 for c in w3_chunks_list if isinstance(c, dict) and c.get("status") in {"pending", "failed"}),
        }

        res_payload: dict[str, Any] = {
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
            "w3_status": w3_summary,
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
        if w3_contam_warning:
            res_payload["w3_contamination_warning"] = w3_contam_warning
        rdr_p = batch_dir / "Reader_CURRENT.txt"
        pinned_rsha = bs_doc.get("reader_current_sha")
        if rdr_p.is_file() and isinstance(pinned_rsha, str) and cm.HEX64_RE.match(pinned_rsha):
            live_rsha = cm.sha256_file(rdr_p)
            if live_rsha != pinned_rsha:
                res_payload["unsynced_manual_edit_warning"] = {
                    "code": "UNSYNCED_MANUAL_EDIT",
                    "pinned_reader_current_sha": pinned_rsha,
                    "live_reader_sha": live_rsha,
                    "hint": "Reader_CURRENT.txt differs from committed BATCH_STATE SHA. Run /save-edits (guarded_patch.py sync-manual-edit) before W4 patching or W5 export.",
                }
        return res_payload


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

        prev_stage = str(bs_doc.get("stage") or "")
        new_bs = copy.deepcopy(bs_doc)
        new_bs["stage"] = "CLOSED"
        new_bs["current_gate"] = "ABANDONED" if args.force_abandon else "CLOSED"
        new_bs["last_session_id"] = args.session
        new_bs["updated_at"] = now
        if not args.force_abandon:
            is_spot = bool(a51_result and a51_result.get("verification_level") == "SPOT_CHECKED")
            new_bs["spot_checked"] = is_spot
            if is_spot:
                new_bs["audited_chapters"] = list(a51_result.get("audited_chapters") or [])
                new_bs["lifecycle_flags"]["semantic_verified"] = False
            else:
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

    upd_rem: dict[str, Any] = {"should_remind": False, "reason": "skipped"}
    if not args.force_abandon and prev_stage in {"W4", "W5", "W6", "CLOSED"}:
        with contextlib.suppress(Exception):
            upd_rem = cm.check_offline_update_reminder(workspace)
    w6_signals = _collect_w6_signals_summary(novel_dir, batch_dir)
    return {
        "status": "OK",
        "operation": "batch.close",
        "novel_id": novel_id,
        "batch_id": batch_id,
        "force_abandon": bool(args.force_abandon),
        "released_slot_generation": slot["slot_generation"],
        "a51_verified": a51_result is not None,
        "verification_level": a51_result.get("verification_level") if a51_result else None,
        "w6_signals_summary": w6_signals,
        "recovered_intents": recovered,
        "update_reminder": upd_rem,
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


def _detect_source_bom(raw_bytes: bytes) -> bytes:
    for bom in (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff", b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff"):
        if raw_bytes.startswith(bom):
            return bom
    return b""


def _decode_split_source_bytes(raw_bytes: bytes, req_enc: str | None) -> tuple[str, str, str, bytes]:
    """Losslessly decode source bytes for split-source preserving original BOM & target codec."""
    bom = _detect_source_bom(raw_bytes)
    if req_enc:
        norm = req_enc.strip().lower().replace("_", "-")
        if norm not in {"utf-8", "utf8", "utf-8-sig", "gb18030", "utf-16", "utf-16-le", "utf-16-be"}:
            raise cm.NWUError(cm.EXIT_USAGE, "UNSUPPORTED_ENCODING", f"Unsupported source encoding: {req_enc}")
        if norm in {"utf-8", "utf8", "utf-8-sig"}:
            det_enc, out_enc = "utf-8", "utf-8"
        elif norm == "gb18030":
            det_enc, out_enc = "gb18030", "gb18030"
        elif norm == "utf-16":
            det_enc = "utf-16"
            out_enc = "utf-16-be" if bom == b"\xfe\xff" else "utf-16-le"
        else:
            det_enc, out_enc = norm, norm
        payload = raw_bytes[len(bom):] if (bom and out_enc in {"utf-8", "utf-16-le", "utf-16-be"}) else raw_bytes
        try:
            text = payload.decode(out_enc, errors="strict")
        except UnicodeDecodeError as exc:
            raise cm.NWUError(cm.EXIT_IO, "SOURCE_DECODE_ERROR", f"Failed lossless decode with {det_enc}: {exc}") from exc
        if "\ufffd" in text:
            raise cm.NWUError(cm.EXIT_IO, "SOURCE_REPLACEMENT_CHAR", "Lossless check failed: U+FFFD present in source")
        if out_enc == "gb18030":
            try:
                if text.encode("gb18030", errors="strict") != payload:
                    raise cm.NWUError(cm.EXIT_IO, "GB18030_ROUNDTRIP_LOSS", "GB18030 round-trip mismatch")
            except UnicodeEncodeError as exc:
                raise cm.NWUError(cm.EXIT_IO, "GB18030_ROUNDTRIP_LOSS", f"GB18030 re-encode failed: {exc}") from exc
        return text.removeprefix("\ufeff"), det_enc, out_enc, bom

    # Auto-detect with BOM precedence
    if bom == b"\xff\xfe":
        text = raw_bytes[2:].decode("utf-16-le", errors="strict")
        if "\ufffd" in text:
            raise cm.NWUError(cm.EXIT_IO, "SOURCE_REPLACEMENT_CHAR", "U+FFFD present in UTF-16-LE source")
        return text.removeprefix("\ufeff"), "utf-16-le", "utf-16-le", bom
    if bom == b"\xfe\xff":
        text = raw_bytes[2:].decode("utf-16-be", errors="strict")
        if "\ufffd" in text:
            raise cm.NWUError(cm.EXIT_IO, "SOURCE_REPLACEMENT_CHAR", "U+FFFD present in UTF-16-BE source")
        return text.removeprefix("\ufeff"), "utf-16-be", "utf-16-be", bom
    payload_u8 = raw_bytes[len(bom):] if bom == b"\xef\xbb\xbf" else raw_bytes
    try:
        cand_u8 = payload_u8.decode("utf-8", errors="strict")
        if "\ufffd" in cand_u8:
            raise cm.NWUError(cm.EXIT_IO, "SOURCE_REPLACEMENT_CHAR", "U+FFFD present in UTF-8 source")
        return cand_u8.removeprefix("\ufeff"), "utf-8", "utf-8", bom
    except UnicodeDecodeError:
        pass
    try:
        cand_gb = raw_bytes.decode("gb18030", errors="strict")
        if "\ufffd" not in cand_gb and cand_gb.encode("gb18030", errors="strict") == raw_bytes:
            return cand_gb.removeprefix("\ufeff"), "gb18030", "gb18030", b""
    except (UnicodeDecodeError, UnicodeEncodeError):
        pass
    raise cm.NWUError(cm.EXIT_IO, "SOURCE_DECODE_ERROR", "Unable to decode source losslessly as UTF-8, UTF-16, or GB18030")


def _assert_split_output_safe(target: Path, workspace: Path, source_path: Path) -> None:
    cm.assert_no_junction_escape(target, workspace)
    try:
        rel_parts = [p.upper() for p in target.resolve(strict=False).relative_to(cm.resolve_real(workspace)).parts]
    except ValueError as exc:
        raise cm.NWUError(cm.EXIT_CONFLICT, "PATH_CONTAINMENT_VIOLATION", f"Output escapes workspace: {target}") from exc
    for idx in range(len(rel_parts) - 1):
        if rel_parts[idx] == "SOURCE" and rel_parts[idx + 1] in {"ORIGINAL", "WITNESSES"}:
            raise cm.NWUError(cm.EXIT_CONFLICT, "FORBIDDEN_OUTPUT_PATH", f"split-source cannot write inside SOURCE/ORIGINAL or SOURCE/WITNESSES: {target}")
    if target.exists() and source_path.exists():
        try:
            if os.path.samefile(target, source_path):
                raise cm.NWUError(cm.EXIT_CONFLICT, "INPLACE_OVERWRITE_FORBIDDEN", "split-source cannot overwrite --source in place.")
        except OSError:
            pass


def cmd_split_source(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Offline deterministic source splitter reusing ChapterSlice (0 batches opened, 0 authority writes)."""
    source_path = cm.check_input_path(args.source, workspace, novel_id=getattr(args, "novel", None))
    raw_bytes = cm.read_bytes_strict(source_path)
    if not raw_bytes:
        raise cm.NWUError(cm.EXIT_IO, "EMPTY_SOURCE_FILE", f"Source file is empty: {source_path}")
    source_sha = cm.sha256_bytes(raw_bytes)

    range_expr = getattr(args, "range", None)
    out_file_arg = getattr(args, "out", None)
    out_dir_arg = getattr(args, "out_dir", None)
    check_only = bool(getattr(args, "check_only", False))

    if range_expr and out_dir_arg:
        raise cm.NWUError(cm.EXIT_USAGE, "MODE_CONFLICT", "Cannot combine --range with --out-dir; use --range with --out or --out-dir alone.")
    if out_file_arg and out_dir_arg:
        raise cm.NWUError(cm.EXIT_USAGE, "MODE_CONFLICT", "Cannot specify both --out and --out-dir.")
    if range_expr and not out_file_arg and not check_only:
        raise cm.NWUError(cm.EXIT_USAGE, "MISSING_REQUIRED_OUT", "--range requires --out <file> (unless --check-only).")
    if not range_expr and not out_dir_arg:
        raise cm.NWUError(cm.EXIT_USAGE, "MISSING_OUTPUT_TARGET", "Specify either --range <expr> --out <file> or --out-dir <dir>.")

    chapters_per_part = int(getattr(args, "chapters_per_part", 100) or 100)
    max_part_mb = float(getattr(args, "max_part_mb", 8.0) or 8.0)
    if chapters_per_part < 1:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_CHAPTERS_PER_PART", "--chapters-per-part must be >= 1")
    if max_part_mb <= 0:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_MAX_PART_MB", "--max-part-mb must be > 0")
    max_part_bytes = max(1, int(round(max_part_mb * 1024 * 1024)))

    profile: dict[str, Any] = {
        "chapter_heading_regex": r"^第[0-9一二三四五六七八九十百千万零两]+章(?:\s+.*)?$",
        "false_heading_guards": [],
    }
    if getattr(args, "novel", None):
        novel_id = cm.validate_identifier(args.novel, "--novel")
        novel_dir = cm.get_novel_dir(workspace, novel_id)
        prof_path = novel_dir / "NOVEL_PROFILE.json"
        if prof_path.is_file():
            profile = cm.read_json_file(prof_path, exit_on_bad_json=cm.EXIT_USAGE)

    parse_text, det_enc, out_enc, source_bom = _decode_split_source_bytes(raw_bytes, getattr(args, "source_encoding", None))
    slices = cm.parse_chapters_from_bytes(parse_text.encode("utf-8"), profile, mode="source")
    if not slices:
        raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "NO_CHAPTERS_FOUND", f"No chapters matched heading regex in {source_path.name}")

    encoded_chapters: list[tuple[int, cm.ChapterSlice, bytes]] = []
    for ord_idx, sl in enumerate(slices, start=1):
        ch_bytes = sl.raw_bytes if out_enc == "utf-8" else sl.raw_bytes.decode("utf-8").encode(out_enc, errors="strict")
        encoded_chapters.append((ord_idx, sl, ch_bytes))

    # Mode A: Exact Range Extraction
    if range_expr:
        parsed_r = cm.parse_chapter_range(range_expr)
        canonical_range = str(parsed_r["canonical"])
        wanted_list = [int(x) for x in parsed_r["chapters"]]
        wanted_set = set(wanted_list)
        selected = [(ord_idx, sl, ch_b) for ord_idx, sl, ch_b in encoded_chapters if sl.chapter_num in wanted_set]
        seen_nums: dict[int, int] = {}
        dups: list[int] = []
        for _, sl, _ in selected:
            seen_nums[sl.chapter_num] = seen_nums.get(sl.chapter_num, 0) + 1
            if seen_nums[sl.chapter_num] == 2:
                dups.append(sl.chapter_num)
        if dups:
            raise cm.NWUError(cm.EXIT_CONFLICT, "DUPLICATE_CHAPTER_HEADING", f"Duplicate chapter heading(s) in range {canonical_range}: {sorted(dups)}", {"duplicate_chapters": sorted(dups)})
        present_nums = set(seen_nums.keys())
        missing = [ch for ch in wanted_list if ch not in present_nums]
        if missing:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "MISSING_CHAPTERS_IN_RANGE",
                f"Source is missing {len(missing)} chapter(s) in range {canonical_range}: {missing[:10]}{'...' if len(missing) > 10 else ''}",
                {"missing_chapters": missing, "canonical_range": canonical_range},
            )
        out_bytes = source_bom + b"".join(ch_b for _, _, ch_b in selected)
        out_sha = cm.sha256_bytes(out_bytes)
        out_path_str: str | None = None
        if not check_only:
            out_p = Path(out_file_arg)
            if not out_p.is_absolute():
                out_p = workspace / out_p
            _assert_split_output_safe(out_p, workspace, source_path)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            written_sha = cm.atomic_write_bytes(out_p, out_bytes, verify_readback=True)
            if written_sha != out_sha:
                raise cm.NWUError(cm.EXIT_IO, "READBACK_SHA_MISMATCH", f"Readback SHA mismatch for {out_p}")
            out_path_str = str(out_p)
        return {
            "status": "DRY_RUN" if check_only else "OK",
            "mode": "exact_range",
            "canonical_range": canonical_range,
            "source_sha256": source_sha,
            "detected_encoding": det_enc,
            "has_bom": bool(source_bom),
            "chapter_count": len(selected),
            "ordinal_start": selected[0][0],
            "ordinal_end": selected[-1][0],
            "chapter_start": selected[0][1].chapter_num,
            "chapter_end": selected[-1][1].chapter_num,
            "bytes": len(out_bytes),
            "sha256": out_sha,
            "out_path": out_path_str,
        }

    # Mode B: Partitioned Parts (100 chapters + 8 MB cap)
    out_dir = Path(out_dir_arg)
    if not out_dir.is_absolute():
        out_dir = workspace / out_dir
    _assert_split_output_safe(out_dir, workspace, source_path)
    manifest_path = out_dir / "source_parts_manifest.json"
    _SPLIT_PART_RE = re.compile(r"^part_[0-9]{3}_O[0-9]{4}_[0-9]{4}_C[0-9]{4}_[0-9]{4}\.txt$")

    # Partition greedily preserving ordinal order without splitting inside a chapter
    buckets: list[list[tuple[int, cm.ChapterSlice, bytes]]] = []
    cur_bucket: list[tuple[int, cm.ChapterSlice, bytes]] = []
    cur_bytes = len(source_bom)
    for item in encoded_chapters:
        ch_len = len(item[2])
        if cur_bucket and (len(cur_bucket) >= chapters_per_part or cur_bytes + ch_len > max_part_bytes):
            buckets.append(cur_bucket)
            cur_bucket = []
            cur_bytes = len(source_bom)
        cur_bucket.append(item)
        cur_bytes += ch_len
    if cur_bucket:
        buckets.append(cur_bucket)

    planned_parts: list[tuple[int, str, bytes, str, int, int, int, int, int]] = []
    for p_idx, bucket in enumerate(buckets, start=1):
        ord_s, ord_e = bucket[0][0], bucket[-1][0]
        ch_s, ch_e = bucket[0][1].chapter_num, bucket[-1][1].chapter_num
        fname = f"part_{p_idx:03d}_O{ord_s:04d}_{ord_e:04d}_C{ch_s:04d}_{ch_e:04d}.txt"
        p_bytes = source_bom + b"".join(x[2] for x in bucket)
        p_sha = cm.sha256_bytes(p_bytes)
        planned_parts.append((p_idx, fname, p_bytes, p_sha, ord_s, ord_e, ch_s, ch_e, len(bucket)))

    def _check_freshness() -> tuple[str, dict[str, Any] | None]:
        if not manifest_path.is_file():
            return "MISSING", None
        try:
            mdoc = cm.read_json_file(manifest_path, exit_on_bad_json=cm.EXIT_USAGE)
        except Exception:
            return "STALE", None
        if (
            not isinstance(mdoc, dict)
            or mdoc.get("source_sha256") != source_sha
            or mdoc.get("chapters_per_part") != chapters_per_part
            or mdoc.get("max_part_bytes") != max_part_bytes
            or mdoc.get("total_chapters") != len(encoded_chapters)
            or mdoc.get("parts_count") != len(planned_parts)
            or not isinstance(mdoc.get("parts"), list)
            or len(mdoc["parts"]) != len(planned_parts)
        ):
            return "STALE", mdoc if isinstance(mdoc, dict) else None
        out_real = cm.resolve_real(out_dir)
        for pinfo, (exp_idx, exp_fn, exp_bytes, exp_sha, ord_s, ord_e, ch_s, ch_e, ch_cnt) in zip(mdoc["parts"], planned_parts):
            if (
                not isinstance(pinfo, dict)
                or pinfo.get("part_index") != exp_idx
                or pinfo.get("filename") != exp_fn
                or pinfo.get("sha256") != exp_sha
                or pinfo.get("bytes") != len(exp_bytes)
                or pinfo.get("ordinal_start") != ord_s
                or pinfo.get("ordinal_end") != ord_e
                or pinfo.get("chapter_start") != ch_s
                or pinfo.get("chapter_end") != ch_e
                or pinfo.get("chapter_count") != ch_cnt
            ):
                return "STALE", mdoc
            pp = out_dir / exp_fn
            if not pp.is_file() or pp.is_symlink():
                return "STALE", mdoc
            try:
                cm.assert_no_junction_escape(pp, out_real)
            except Exception:
                return "STALE", mdoc
            if cm.sha256_file(pp) != exp_sha:
                return "STALE", mdoc
        return "FRESH", mdoc

    freshness, existing_manifest = _check_freshness()
    existing_parts_list = (
        existing_manifest["parts"]
        if isinstance(existing_manifest, dict) and isinstance(existing_manifest.get("parts"), list)
        else []
    )
    if check_only:
        return {
            "status": freshness,
            "mode": "parts",
            "freshness": freshness,
            "source_sha256": source_sha,
            "detected_encoding": det_enc,
            "has_bom": bool(source_bom),
            "total_chapters": len(encoded_chapters),
            "chapters_per_part": chapters_per_part,
            "max_part_bytes": max_part_bytes,
            "out_dir": str(out_dir),
            "manifest_exists": manifest_path.is_file(),
            "existing_parts_count": len(existing_parts_list),
        }
    if freshness == "FRESH" and existing_manifest is not None:
        return {
            "status": "NOOP",
            "mode": "parts",
            "freshness": "FRESH",
            "source_sha256": source_sha,
            "detected_encoding": det_enc,
            "has_bom": bool(source_bom),
            "total_chapters": len(encoded_chapters),
            "parts_count": len(existing_manifest["parts"]),
            "out_dir": str(out_dir),
            "manifest_path": str(manifest_path),
            "parts": existing_manifest["parts"],
        }

    out_dir.mkdir(parents=True, exist_ok=True)
    out_real = cm.resolve_real(out_dir)
    new_parts: list[dict[str, Any]] = []
    written_filenames: set[str] = set()
    for p_idx, fname, p_bytes, p_sha, ord_s, ord_e, ch_s, ch_e, ch_cnt in planned_parts:
        p_target = out_dir / fname
        _assert_split_output_safe(p_target, workspace, source_path)
        rb_sha = cm.atomic_write_bytes(p_target, p_bytes, verify_readback=True)
        if rb_sha != p_sha:
            raise cm.NWUError(cm.EXIT_IO, "READBACK_SHA_MISMATCH", f"Readback SHA mismatch for {p_target}")
        written_filenames.add(fname)
        new_parts.append(
            {
                "part_index": p_idx,
                "filename": fname,
                "sha256": p_sha,
                "bytes": len(p_bytes),
                "chapter_count": ch_cnt,
                "ordinal_start": ord_s,
                "ordinal_end": ord_e,
                "chapter_start": ch_s,
                "chapter_end": ch_e,
                "oversized_single_chapter": ch_cnt == 1 and len(p_bytes) > max_part_bytes,
            }
        )

    # Remove stale previously-generated part files ONLY when ownership is proven (strict ASCII basename, containment, not source, and SHA match)
    for old_p in existing_parts_list:
        if not isinstance(old_p, dict):
            continue
        old_fn = old_p.get("filename")
        old_sha = old_p.get("sha256")
        if (
            isinstance(old_fn, str)
            and isinstance(old_sha, str)
            and old_fn not in written_filenames
            and _SPLIT_PART_RE.fullmatch(old_fn)
        ):
            old_path = out_dir / old_fn
            if old_path.is_file() and not old_path.is_symlink():
                try:
                    cm.assert_no_junction_escape(old_path, out_real)
                    if not os.path.samefile(old_path, source_path) and cm.sha256_file(old_path) == old_sha:
                        old_path.unlink()
                except Exception:
                    pass

    manifest_doc = {
        "schema_version": 1,
        "source_filename": source_path.name,
        "source_sha256": source_sha,
        "source_bytes": len(raw_bytes),
        "detected_encoding": det_enc,
        "has_bom": bool(source_bom),
        "chapters_per_part": chapters_per_part,
        "max_part_bytes": max_part_bytes,
        "total_chapters": len(encoded_chapters),
        "parts_count": len(new_parts),
        "parts": new_parts,
    }
    cm.atomic_write_json(manifest_path, manifest_doc)
    return {
        "status": "OK",
        "mode": "parts",
        "freshness": "REGENERATED" if freshness == "STALE" else "CREATED",
        "source_sha256": source_sha,
        "detected_encoding": det_enc,
        "has_bom": bool(source_bom),
        "total_chapters": len(encoded_chapters),
        "parts_count": len(new_parts),
        "out_dir": str(out_dir),
        "manifest_path": str(manifest_path),
        "parts": new_parts,
    }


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

    hyg_max_chars, hyg_openers, hyg_extra = cm.ZH_HYGIENE_MAX_LINE_CHARS, cm.ZH_DIALOGUE_OPENERS, []
    if getattr(args, "novel", None):
        probe_nid = cm.validate_identifier(args.novel, "--novel")
        probe_ndir = cm.get_novel_dir(workspace, probe_nid)
        hyg_max_chars, hyg_openers, hyg_extra = cm.extract_zh_hygiene_config(cm.load_novel_profile(workspace, probe_ndir))
    candidate_false_headings: list[dict[str, Any]] = []
    author_note_markers = 0
    ui_bracket_markers = 0
    zh_hygiene_noise_count = 0
    zh_hygiene_samples: list[dict[str, Any]] = []
    two_in_one_marker_count = 0
    for idx, ln in enumerate(lines, start=1):
        stripped = ln.strip()
        if author_note_rx.search(stripped):
            author_note_markers += 1
        if ui_bracket_rx.search(stripped):
            ui_bracket_markers += 1
        if cm.is_zh_hygiene_noise_line(
            stripped,
            max_chars=hyg_max_chars,
            dialogue_openers=hyg_openers,
            extra_patterns=hyg_extra,
        ):
            zh_hygiene_noise_count += 1
            if len(zh_hygiene_samples) < 10:
                zh_hygiene_samples.append({"line": idx, "preview": stripped[:120]})
        if any(mk in stripped for mk in cm.ZH_TWO_IN_ONE_MARKERS) and len(stripped) <= 120:
            two_in_one_marker_count += 1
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
        "volume_stats": _compute_source_volume_stats(slices, raw_bytes, source_lang="zh"),
        "candidate_false_headings": candidate_false_headings,
        "author_note_marker_count": author_note_markers,
        "ui_bracket_marker_count": ui_bracket_markers,
        "zh_hygiene_noise_line_count": zh_hygiene_noise_count,
        "zh_hygiene_samples": zh_hygiene_samples,
        "zh_hygiene_max_line_chars": hyg_max_chars,
        "two_in_one_marker_count": two_in_one_marker_count,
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
        hyg_max_chars, hyg_openers, hyg_extra = cm.extract_zh_hygiene_config(profile)
        zh_hygiene_noise_count = 0
        zh_hygiene_samples: list[dict[str, Any]] = []
        for ln_idx, ln in enumerate(decoded_text.splitlines(), start=1):
            st_ln = ln.strip()
            if cm.is_zh_hygiene_noise_line(
                st_ln,
                max_chars=hyg_max_chars,
                dialogue_openers=hyg_openers,
                extra_patterns=hyg_extra,
            ):
                zh_hygiene_noise_count += 1
                if len(zh_hygiene_samples) < 10:
                    zh_hygiene_samples.append({"line": ln_idx, "preview": st_ln[:120]})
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

        # Preserve previously excluded chapters unless restored with non-BODY_MISSING body; merge direct --exclude-chapters --reason
        prior_excluded: set[int] = {
            int(k) for k, v in bs_doc.get("chapters", {}).items()
            if k.isdigit() and v.get("state") == "excluded"
        }
        excluded_chapters: set[int] = set(prior_excluded)
        explicit_excluded: set[int] = set()
        raw_exclude_arg = getattr(args, "exclude_chapters", None)
        exclude_reason = str(getattr(args, "reason", None) or "").strip()
        if raw_exclude_arg:
            if not exclude_reason:
                raise cm.NWUError(
                    cm.EXIT_USAGE,
                    "CEO_OVERRIDE_REASON_REQUIRED",
                    "--exclude-chapters requires a non-empty --reason explaining owner approval.",
                )
            explicit_excluded = set(cm.parse_chapter_selection(raw_exclude_arg))
            excluded_chapters.update(explicit_excluded)

        rng_start = bs_doc["reserved_range"]["start"]
        rng_end = bs_doc["reserved_range"]["end"]
        reserved_chapters = list(range(rng_start, rng_end + 1))

        # Classify every chapter in reserved_range
        classifications: dict[int, dict[str, Any]] = {}
        body_missing_active: list[int] = []
        title_only_chapters: list[int] = []
        vip_paywall_stub_chapters: list[int] = []
        for ch in reserved_chapters:
            sl = slices_by_ch.get(ch)
            existing_row = existing_cm_by_ch.get(ch)
            is_vip_stub = False
            if sl is None:
                status = "BODY_MISSING"
                title = existing_row["title"] if existing_row else f"Chapter {ch}"
            else:
                title = sl.heading_line
                body_stripped = sl.body_text.strip()
                if body_stripped:
                    if _is_vip_paywall_stub(body_stripped):
                        status = "BODY_MISSING"
                        is_vip_stub = True
                        vip_paywall_stub_chapters.append(ch)
                    elif "[TITLE_ONLY]" in body_stripped and len(body_stripped) <= 32:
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

            # If a previously excluded chapter now has a restored NORMAL body and is not explicitly excluded now, restore it
            if ch in prior_excluded and status == "NORMAL" and ch not in explicit_excluded:
                excluded_chapters.discard(ch)

            classifications[ch] = {
                "canonical_chapter": ch,
                "title": title,
                "status": status,
                **({"vip_paywall_stub": True} if is_vip_stub else {}),
            }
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
                    "vip_paywall_stub_chapters": vip_paywall_stub_chapters,
                    "staged_delta_path": str(staged_delta_path) if staged_delta_path else None,
                },
            )

        volume_stats = _compute_source_volume_stats(slices, utf8_bytes, source_lang=str(profile.get("source_language") or "zh"))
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
            "vip_paywall_stub_chapters": vip_paywall_stub_chapters,
            "chapters_parsed": len(slices),
            "volume_stats": volume_stats,
            "zh_hygiene_max_line_chars": hyg_max_chars,
            "zh_hygiene_noise_line_count": zh_hygiene_noise_count,
            "zh_hygiene_samples": zh_hygiene_samples,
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

    # Mine recurring 2-4 char CJK sequences across chapters using longest-match span masking
    # (suppresses interior sub-grams of known Master terms while preserving longer new compounds like 青龙殿)
    counts: collections.Counter[str] = collections.Counter()
    ch_map: dict[str, set[int]] = collections.defaultdict(set)
    cjk_run_re = re.compile(r"[\u4e00-\u9fff]{2,}")
    known_cjk_terms = sorted((t for t in known_terms if t and cm.CJK_RE.search(t)), key=len, reverse=True)
    known_mask_re: re.Pattern[str] | None = (
        re.compile("|".join(re.escape(t) for t in known_cjk_terms)) if known_cjk_terms else None
    )

    for sl in slices:
        text = sl.heading_line + "\n" + sl.body_text
        for run in cjk_run_re.findall(text):
            run_len = len(run)
            known_spans = [(m.start(), m.end()) for m in known_mask_re.finditer(run)] if known_mask_re is not None else []
            for n in (4, 3, 2):
                if run_len < n:
                    continue
                for i in range(run_len - n + 1):
                    if any(s <= i and i + n <= e for s, e in known_spans):
                        continue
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

_RADAR_LINE_ANCHOR_RE = re.compile(r"^L(\d+)$")
_RADAR_PRIORITY_CRITICAL = frozenset({
    "MANUAL_ALIGN_REQUIRED",
    "chapter_boundary_anomaly",
    "cjk_leak",
    "broken_placeholder",
    "paragraph_mismatch",
    "number_mismatch",
    "duplicate_paragraph",
    "cjk_magnitude_yi_ty",
    "zh_ocr_artifact",
})
_RADAR_PRIORITY_WATCHLIST = frozenset({"watchlist_hit"})
_RADAR_VERBOSE_DETAIL_KEYS = frozenset({
    "context_sentences",
    "source_context_sentences",
    "reader_context_sentences",
    "line_text",
})


def _truncate_snippet(val: Any, max_len: int = 100) -> str | None:
    text = ""
    if isinstance(val, str):
        text = val
    elif isinstance(val, list):
        items = [str(x).strip() for x in val if isinstance(x, str) and str(x).strip()]
        if len(items) == 3:
            text = items[1]
        elif items:
            text = " ".join(items)
    norm = " ".join(text.split())
    if not norm:
        return None
    if len(norm) <= max_len:
        return norm
    return norm[: max_len - 3].rstrip() + "..."


def _radar_kind_priority(kind: str) -> int:
    if kind in _RADAR_PRIORITY_CRITICAL:
        return 0
    if kind in _RADAR_PRIORITY_WATCHLIST:
        return 2
    return 1


def _build_radar_window_index(
    *,
    radar_bytes: bytes,
    radar_relpath: str,
    radar_sha: str,
    novel_id: str,
    batch_id: str,
    chapters: list[int],
    reader_chapter_line_map: dict[int, tuple[int, int, int]],
    source_chapter_line_map: dict[int, tuple[int, int, int]],
    live_reader_sha: str,
    live_source_sha: str,
    reader_slice_lines: list[str],
    source_slice_lines: list[str],
    radar_provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build schema-resilient, lossless-provenance radar_window_index.json for w4-semantic."""
    prov_reader_sha_verified = False
    prov_source_sha_verified = False
    if radar_provenance is not None:
        p_novel = radar_provenance.get("novel_id")
        p_batch = radar_provenance.get("batch_id")
        if p_novel is not None and p_novel != novel_id:
            raise cm.NWUError(cm.EXIT_CONFLICT, "STALE_RADAR_INPUT", f"Radar provenance novel_id {p_novel!r} != {novel_id!r}")
        if p_batch is not None and p_batch != batch_id:
            raise cm.NWUError(cm.EXIT_CONFLICT, "STALE_RADAR_INPUT", f"Radar provenance batch_id {p_batch!r} != {batch_id!r}")
        if radar_provenance.get("radar_sha256") != radar_sha:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "STALE_RADAR_INPUT",
                "Radar provenance radar_sha256 does not match radar JSONL bytes; re-run radar.py scan.",
            )
        if radar_provenance.get("reader_sha256") != live_reader_sha:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "STALE_RADAR_INPUT",
                "Radar provenance reader_sha256 does not match live Reader_CURRENT.txt; re-run radar.py scan.",
            )
        if radar_provenance.get("source_sha256") != live_source_sha:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "STALE_RADAR_INPUT",
                "Radar provenance source_sha256 does not match live SOURCE_CLEAN.txt; re-run radar.py scan.",
            )
        prov_reader_sha_verified = True
        prov_source_sha_verified = True

    try:
        raw_txt = radar_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise cm.NWUError(cm.EXIT_IO, "INVALID_RADAR_JSONL", f"Radar file is not valid UTF-8 ({radar_relpath}): {exc}") from exc

    ch_set = set(chapters)
    counts_by_kind: collections.Counter[str] = collections.Counter()
    watchlist_notes: dict[str, dict[str, Any]] = {}
    hits: list[dict[str, Any]] = []
    unverified_anchor_count = 0

    for ln_no, ln in enumerate(raw_txt.splitlines(), start=1):
        if not ln.strip():
            continue
        try:
            row = cm.strict_json_loads(ln)
        except Exception as exc:
            raise cm.NWUError(cm.EXIT_IO, "INVALID_RADAR_JSONL", f"Corrupt JSONL at {radar_relpath}:{ln_no}: {exc}") from exc
        if not isinstance(row, dict):
            raise cm.NWUError(cm.EXIT_IO, "INVALID_RADAR_JSONL", f"Non-object JSONL row at {radar_relpath}:{ln_no}")
        row_reader_sha_verified = prov_reader_sha_verified
        row_source_sha_verified = prov_source_sha_verified
        row_rsha = row.get("reader_sha256")
        if row_rsha is not None:
            if not isinstance(row_rsha, str) or row_rsha != live_reader_sha:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "STALE_RADAR_INPUT",
                    f"Radar row at {radar_relpath}:{ln_no} reader_sha256 conflicts with live Reader_CURRENT.txt.",
                )
            row_reader_sha_verified = True
        row_ssha = row.get("source_sha256")
        if row_ssha is not None:
            if not isinstance(row_ssha, str) or row_ssha != live_source_sha:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "STALE_RADAR_INPUT",
                    f"Radar row at {radar_relpath}:{ln_no} source_sha256 conflicts with live SOURCE_CLEAN.txt.",
                )
            row_source_sha_verified = True
        ch_id = row.get("chapter_id")
        if not cm.is_strict_int(ch_id) or int(ch_id) not in ch_set:
            continue
        ch_int = int(ch_id)
        kind = str(row.get("kind") or "unknown").strip() or "unknown"
        counts_by_kind[kind] += 1
        coord_mode = row.get("coord_mode")
        anchor = row.get("anchor")
        detail_in = row.get("detail") if isinstance(row.get("detail"), dict) else {}
        detail_file = str(detail_in.get("file") or "").strip()
        is_source_side = detail_file == "SOURCE_CLEAN.txt"
        is_other_file = bool(detail_file) and detail_file not in {"Reader_CURRENT.txt", "SOURCE_CLEAN.txt"}

        reader_slice_line: int | None = None
        source_slice_line: int | None = None
        anchor_unverified = False
        if coord_mode == "absolute_line" and isinstance(anchor, str) and not is_other_file:
            m = _RADAR_LINE_ANCHOR_RE.match(anchor.strip())
            if m:
                abs_ln = int(m.group(1))
                line_map = source_chapter_line_map if is_source_side else reader_chapter_line_map
                slice_lines = source_slice_lines if is_source_side else reader_slice_lines
                side_sha_verified = row_source_sha_verified if is_source_side else row_reader_sha_verified
                if ch_int in line_map:
                    s_abs, e_abs, s_slice = line_map[ch_int]
                    if not (s_abs <= abs_ln <= e_abs):
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "STALE_RADAR_INPUT",
                            f"Radar anchor {anchor} for chapter {ch_int} is outside live bounds L{s_abs}..L{e_abs}; re-run radar.py scan.",
                        )
                    cand_line = s_slice + (abs_ln - s_abs)
                    if not (1 <= cand_line <= len(slice_lines)):
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "STALE_RADAR_INPUT",
                            f"Radar anchor {anchor} maps outside live slice lines for chapter {ch_int}; re-run radar.py scan.",
                        )
                    actual_norm = " ".join(slice_lines[cand_line - 1].split())
                    lt_raw = detail_in.get("line_text")
                    if isinstance(lt_raw, str) and lt_raw.strip():
                        if " ".join(lt_raw.split()) != actual_norm:
                            raise cm.NWUError(
                                cm.EXIT_CONFLICT,
                                "STALE_RADAR_INPUT",
                                f"Radar anchor {anchor} line_text no longer matches live slice line {cand_line} in chapter {ch_int}; re-run radar.py scan.",
                            )
                        verified_line = cand_line
                    elif side_sha_verified:
                        verified_line = cand_line
                    elif abs_ln > s_abs:
                        ctx_raw = row.get("context_sentences")
                        ctx_list: list[str] = []
                        if isinstance(ctx_raw, list):
                            ctx_list.extend(str(s) for s in ctx_raw if isinstance(s, str) and s.strip())
                        elif isinstance(ctx_raw, str) and ctx_raw.strip():
                            ctx_list.append(ctx_raw)
                        side_ctx = detail_in.get("source_context_sentences" if is_source_side else "reader_context_sentences")
                        if isinstance(side_ctx, list):
                            ctx_list.extend(str(s) for s in side_ctx if isinstance(s, str) and s.strip())
                        elif isinstance(side_ctx, str) and side_ctx.strip():
                            ctx_list.append(side_ctx)
                        norm_ctx = [" ".join(s.split()) for s in ctx_list if s.strip()]
                        if norm_ctx and (not actual_norm or not any((ns in actual_norm or actual_norm in ns) for ns in norm_ctx)):
                            raise cm.NWUError(
                                cm.EXIT_CONFLICT,
                                "STALE_RADAR_INPUT",
                                f"Radar anchor {anchor} context no longer matches live slice line {cand_line} in chapter {ch_int}; re-run radar.py scan.",
                            )
                        # F01: without side SHA provenance or exact detail.line_text,
                        # neighboring context_sentences cannot certify exact target locus.
                        verified_line = None
                        anchor_unverified = True
                        unverified_anchor_count += 1
                    else:
                        verified_line = cand_line
                    if verified_line is not None:
                        if is_source_side:
                            source_slice_line = verified_line
                        else:
                            reader_slice_line = verified_line

        if not is_source_side:
            reader_snippet = (
                _truncate_snippet(detail_in.get("line_text"))
                or _truncate_snippet(detail_in.get("reader_context_sentences"))
                or _truncate_snippet(row.get("context_sentences"))
            )
            source_snippet = _truncate_snippet(detail_in.get("source_context_sentences"))
        else:
            reader_snippet = _truncate_snippet(detail_in.get("reader_context_sentences"))
            source_snippet = (
                _truncate_snippet(detail_in.get("source_context_sentences"))
                or _truncate_snippet(detail_in.get("line_text"))
                or _truncate_snippet(row.get("context_sentences"))
            )

        detail_out: dict[str, Any] = {
            k: v for k, v in detail_in.items() if k not in _RADAR_VERBOSE_DETAIL_KEYS
        }

        if kind == "watchlist_hit":
            term_key = str(detail_in.get("term_cn") or detail_in.get("term_source") or "").strip()
            if term_key:
                if term_key not in watchlist_notes:
                    note_entry: dict[str, Any] = {}
                    for nk in ("branch", "expected_target", "ordinary_senses_note", "negative_keep", "guard", "exception_note"):
                        if nk in detail_in and detail_in[nk] is not None:
                            note_entry[nk] = detail_in[nk]
                    watchlist_notes[term_key] = note_entry
                ref_note = watchlist_notes[term_key]
                for dedup_k in ("branch", "expected_target", "ordinary_senses_note"):
                    if dedup_k in detail_out and dedup_k in ref_note and detail_out[dedup_k] == ref_note[dedup_k]:
                        detail_out.pop(dedup_k, None)

        hit: dict[str, Any] = {
            "candidate_id": row.get("candidate_id"),
            "kind": kind,
            "chapter_id": ch_int,
            "coord_mode": coord_mode,
            "anchor": anchor,
            "reader_slice_line": reader_slice_line,
            "semantic_verdict": row.get("semantic_verdict"),
            "detail": detail_out,
        }
        if anchor_unverified:
            hit["anchor_unverified"] = True
        if source_slice_line is not None:
            hit["source_slice_line"] = source_slice_line
        if reader_snippet is not None:
            hit["reader_snippet"] = reader_snippet
        if source_snippet is not None:
            hit["source_snippet"] = source_snippet
        hits.append(hit)

    hits.sort(key=lambda h: (_radar_kind_priority(str(h["kind"])), int(h["chapter_id"]), str(h.get("candidate_id") or "")))
    return {
        "schema_version": 1,
        "semantic_evidence_notice": "INDEX_ONLY_NOT_SEMANTIC_SUBSTITUTE",
        "provenance_mode": "sha_and_line_content_verified" if (prov_reader_sha_verified and prov_source_sha_verified) else "line_content_verified_legacy_radar",
        "novel_id": novel_id,
        "batch_id": batch_id,
        "radar_source_relpath": radar_relpath,
        "radar_source_sha256": radar_sha,
        "live_reader_sha256": live_reader_sha,
        "live_source_sha256": live_source_sha,
        "unverified_anchor_count": unverified_anchor_count,
        "window_chapters": list(chapters),
        "total_hits": len(hits),
        "counts_by_kind": dict(sorted(counts_by_kind.items())),
        "watchlist_notes": dict(sorted(watchlist_notes.items())),
        "hits": hits,
    }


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
    provisional_arg = getattr(args, "provisional", None)
    wave_hints_arg = getattr(args, "wave_hints", None)
    radar_arg = getattr(args, "radar", None)
    if args.mode == "w4-blind-vi" and (provisional_arg or wave_hints_arg or radar_arg):
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "BLIND_CONTEXT_CONTAMINATED",
            "Passing --provisional, --wave-hints, or --radar to w4-blind-vi is strictly forbidden (blind context isolation).",
        )
    if provisional_arg and args.mode != "w2-source":
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_FLAG_FOR_MODE", "--provisional is only valid with --mode w2-source.")
    if wave_hints_arg and args.mode != "w4-semantic":
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_FLAG_FOR_MODE", "--wave-hints is only valid with --mode w4-semantic.")
    if radar_arg and args.mode != "w4-semantic":
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_FLAG_FOR_MODE", "--radar is only valid with --mode w4-semantic.")

    chapters = cm.parse_chapter_selection(args.chapters)
    with cm.novel_commit_lock(novel_dir):
        _require_batch_dir_inside_lock(batch_dir)
        if args.mode == "w4-blind-vi":
            if out_dir.exists():
                existing_entries = list(out_dir.iterdir())
                if existing_entries:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "BLIND_DIR_NOT_EMPTY",
                        f"w4-blind-vi requires a fresh/empty staging directory to prevent SOURCE/RAW0 contamination: {out_dir.name}",
                        {"existing_files": sorted(p.name for p in existing_entries)},
                    )
        else:
            _assert_dir_not_blind_or_corrupt_manifest(out_dir, batch_dir / "staging", args.mode)
        profile = cm.load_novel_profile(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        live_auth_ver = cm.get_live_authority_version(novel_dir)
        active_set = set(bs_doc["active_chapters"])
        outside = [ch for ch in chapters if ch not in active_set]
        if outside:
            raise cm.NWUError(cm.EXIT_CONFLICT, "CHAPTERS_OUTSIDE_ACTIVE", f"Requested chapters not in active_chapters: {outside}")

        def _slice_file(src_file: Path, mode_parse: str, *, raw_bytes: bytes | None = None) -> tuple[bytes, dict[str, dict[str, int]]]:
            raw = raw_bytes if raw_bytes is not None else cm.read_bytes_strict(src_file)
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
            offsets = {
                str(ch): {
                    "start_abs_line": by_ch[ch].start_line,
                    "end_abs_line": by_ch[ch].end_line,
                }
                for ch in chapters
            }
            return b"".join(by_ch[ch].raw_bytes for ch in chapters), offsets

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

        def _safe_unlink_stale(filename: str) -> None:
            stale_p = out_dir / filename
            if stale_p.exists() or stale_p.is_symlink():
                cm.assert_no_junction_escape(stale_p, batch_dir / "staging")
                if stale_p.is_file():
                    stale_p.unlink()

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
        source_offsets: dict[str, dict[str, int]] = {}
        reader_offsets: dict[str, dict[str, int]] = {}
        predecessor_state: str | None = None
        glossary_metrics: dict[str, Any] | None = None
        shared_global_meta: dict[str, Any] | None = None
        provisional_meta: dict[str, Any] | None = None
        wave_hints_meta: dict[str, Any] | None = None
        radar_index_meta: dict[str, Any] | None = None
        raw0_dedup_meta: dict[str, Any] | None = None

        if mode == "w2-source":
            mg_path_sw = novel_dir / "MASTER_GLOSSARY.json"
            mg_bytes_sw = cm.read_bytes_strict(mg_path_sw)
            mg = cm.strict_json_loads(mg_bytes_sw.decode("utf-8", errors="strict"))
            mg_sha_sw = cm.sha256_bytes(mg_bytes_sw)

            # Fail-closed validation of --provisional BEFORE creating/writing ANY slice outputs
            validated_prov: tuple[str, list[dict[str, Any]]] | None = None
            if provisional_arg:
                prov_p = cm.check_input_path(provisional_arg, workspace, novel_id=novel_id)
                cm.assert_no_junction_escape(prov_p, batch_dir / "staging")
                if not prov_p.is_file():
                    raise cm.NWUError(cm.EXIT_IO, "MISSING_PROVISIONAL_FILE", f"Provisional handoff file not found: {prov_p.name}")
                slice_inputs.append(prov_p)
                prov_bytes = cm.read_bytes_strict(prov_p)
                prov_sha = cm.sha256_bytes(prov_bytes)
                try:
                    prov_doc = cm.strict_json_loads(prov_bytes.decode("utf-8", errors="strict"))
                except Exception as exc:
                    raise cm.NWUError(cm.EXIT_IO, "INVALID_PROVISIONAL_JSON", f"Invalid provisional JSON {prov_p.name}: {exc}") from exc
                if not isinstance(prov_doc, dict):
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_PROVISIONAL_FORMAT",
                        "Provisional handoff file must be a JSON object carrying novel_id, batch_id, authority_sha256, and terms[].",
                    )
                if (
                    prov_doc.get("stage") == "w4"
                    or prov_doc.get("status") == "PROVISIONAL_NON_BLIND_HINTS_NOT_VERDICT"
                    or prov_doc.get("wave_hints_handoff") is not None
                ):
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_PROVISIONAL_FORMAT",
                        "Received W4 wave-hints artifact where W2 --provisional handoff was expected.",
                    )
                if "provisional_handoff" in prov_doc:
                    if not isinstance(prov_doc["provisional_handoff"], dict):
                        raise cm.NWUError(
                            cm.EXIT_USAGE,
                            "INVALID_PROVISIONAL_FORMAT",
                            "Malformed 'provisional_handoff' envelope: expected a JSON object.",
                        )
                    handoff_obj = prov_doc["provisional_handoff"]
                else:
                    handoff_obj = prov_doc
                if handoff_obj.get("status") == "PROVISIONAL_NON_BLIND_HINTS_NOT_VERDICT":
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_PROVISIONAL_FORMAT",
                        "Received W4 wave-hints artifact where W2 --provisional handoff was expected.",
                    )
                p_novel = handoff_obj.get("novel_id") if handoff_obj.get("novel_id") is not None else prov_doc.get("novel_id")
                p_batch = handoff_obj.get("batch_id") if handoff_obj.get("batch_id") is not None else prov_doc.get("batch_id")
                p_asha = handoff_obj.get("authority_sha256") if handoff_obj.get("authority_sha256") is not None else prov_doc.get("authority_sha256")
                if not isinstance(p_novel, str) or p_novel != novel_id:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "PROVISIONAL_SCOPE_MISMATCH", f"Provisional novel_id {p_novel!r} != {novel_id!r}")
                if not isinstance(p_batch, str) or p_batch != batch_id:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "PROVISIONAL_SCOPE_MISMATCH", f"Provisional batch_id {p_batch!r} != {batch_id!r}")
                if not isinstance(p_asha, str) or p_asha != mg_sha_sw:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "PROVISIONAL_AUTHORITY_STALE",
                        f"Provisional authority_sha256 {str(p_asha)[:12]!r} != live {mg_sha_sw[:12]!r}",
                    )
                if handoff_obj is not prov_doc:
                    if prov_doc.get("novel_id") is not None and prov_doc.get("novel_id") != novel_id:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "PROVISIONAL_SCOPE_MISMATCH", "Provisional outer envelope novel_id mismatch.")
                    if prov_doc.get("batch_id") is not None and prov_doc.get("batch_id") != batch_id:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "PROVISIONAL_SCOPE_MISMATCH", "Provisional outer envelope batch_id mismatch.")
                    if prov_doc.get("authority_sha256") is not None and prov_doc.get("authority_sha256") != mg_sha_sw:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "PROVISIONAL_AUTHORITY_STALE", "Provisional outer envelope authority_sha256 mismatch.")
                raw_prov_terms = handoff_obj.get("terms")
                clean_prov_terms = _validate_provisional_terms(raw_prov_terms)
                validated_prov = (prov_sha, clean_prov_terms)

            src_bytes, source_offsets = _slice_file(batch_dir / "SOURCE_CLEAN.txt", "source")
            src_text = src_bytes.decode("utf-8")
            sg_path: Path | None = None
            if bool(getattr(args, "shared_global", False)):
                sg_path = cm.check_output_path(
                    (batch_dir / "staging") / f"W2_SHARED_GLOBAL_TERMS_{mg_sha_sw[:12]}.json",
                    batch_dir / "staging",
                    workspace,
                    novel_id=novel_id,
                    input_paths=slice_inputs,
                )
            for planned_name in ("SOURCE_CLEAN_slice.txt", "MASTER_GLOSSARY_slice.json", "PREVIOUS_READER_excerpt.txt", "slice_manifest.json"):
                cm.check_output_path(out_dir / planned_name, batch_dir / "staging", workspace, novel_id=novel_id, input_paths=slice_inputs)
            if validated_prov is not None:
                cm.check_output_path(out_dir / "PROVISIONAL_WAVE_TERMS_slice.json", batch_dir / "staging", workspace, novel_id=novel_id, input_paths=slice_inputs)
            out_dir.mkdir(parents=True, exist_ok=True)
            _emit("SOURCE_CLEAN_slice.txt", src_bytes)

            all_terms = [t for t in mg.get("terms", []) if isinstance(t, dict)]
            global_terms = [t for t in all_terms if t.get("scope") == "global"]
            matched_terms = [
                t for t in all_terms
                if (t.get("source") and t["source"] in src_text)
                or any(v in src_text for v in t.get("source_variants", []))
            ]
            glossary_metrics = {
                "authority_sha256": mg_sha_sw,
                "total_terms": len(all_terms),
                "global_terms": len(global_terms),
                "matched_terms": len(matched_terms),
                "global_ratio": round(len(global_terms) / len(all_terms), 4) if all_terms else 0.0,
                "compact_projection": True,
            }
            if sg_path is not None:
                sg_doc = {
                    "schema_version": mg.get("schema_version", 1),
                    "novel_id": novel_id,
                    "authority_sha256": mg_sha_sw,
                    "updated_at": mg.get("updated_at"),
                    "compact_projection": True,
                    "terms": [_compact_master_term(t) for t in global_terms],
                }
                sg_sha = cm.atomic_write_bytes(sg_path, _dump_one_record_per_line_json_bytes(sg_doc))
                shared_global_meta = {
                    "shared_global_relpath": sg_path.relative_to(cm.resolve_real(batch_dir)).as_posix(),
                    "shared_global_sha256": sg_sha,
                    "global_term_count": len(global_terms),
                }
                sliced_terms = [_compact_master_term(t) for t in matched_terms if t.get("scope") != "global"]
            else:
                sliced_terms = [
                    _compact_master_term(t) for t in all_terms
                    if t.get("scope") == "global"
                    or (t.get("source") and t["source"] in src_text)
                    or any(v in src_text for v in t.get("source_variants", []))
                ]
            mg_slice = {
                "schema_version": mg.get("schema_version", 1),
                "novel_id": novel_id,
                "authority_sha256": mg_sha_sw,
                "updated_at": mg.get("updated_at"),
                "compact_projection": True,
                "terms": sliced_terms,
            }
            _emit("MASTER_GLOSSARY_slice.json", _dump_compact_json_bytes(mg_slice))

            if validated_prov is not None:
                prov_sha, raw_prov_terms = validated_prov
                matched_prov: list[dict[str, Any]] = []
                for item in raw_prov_terms:
                    keys_to_check = []
                    for k in ("term_cn", "source", "term_source"):
                        sv = item.get(k)
                        if isinstance(sv, str) and sv.strip():
                            keys_to_check.append(sv.strip())
                    for v in item.get("variants", []):
                        keys_to_check.append(v)
                    if any(k in src_text for k in keys_to_check):
                        matched_prov.append(item)
                prov_slice_doc = {
                    "schema_version": 1,
                    "status": "PROVISIONAL_READ_ONLY_NOT_CEO_LOCK",
                    "novel_id": novel_id,
                    "batch_id": batch_id,
                    "authority_sha256": mg_sha_sw,
                    "source_handoff_sha256": prov_sha,
                    "matched_count": len(matched_prov),
                    "total_input_count": len(raw_prov_terms),
                    "terms": matched_prov,
                }
                _emit("PROVISIONAL_WAVE_TERMS_slice.json", _dump_compact_json_bytes(prov_slice_doc))
                provisional_meta = {
                    "source_handoff_sha256": prov_sha,
                    "matched_count": len(matched_prov),
                    "total_input_count": len(raw_prov_terms),
                    "status": "PROVISIONAL_READ_ONLY_NOT_CEO_LOCK",
                }
            else:
                _safe_unlink_stale("PROVISIONAL_WAVE_TERMS_slice.json")

            # Optional latest approved previous Reader excerpt (fail-closed on corrupt/missing predecessor state!)
            cur_start = int((bs_doc.get("reserved_range") or {}).get("start") or 0) or None
            prev_reader = _find_latest_approved_reader(novel_dir, batch_dir, edition_id=bs_doc.get("edition_id"), current_range_start=cur_start)
            excerpt = b""
            predecessor_state = "NO_APPROVED_PREDECESSOR"
            if prev_reader is not None:
                prev_raw = cm.read_bytes_strict(prev_reader)
                prev_bs_path = prev_reader.parent / "BATCH_STATE.json"
                if not prev_bs_path.is_file():
                    raise cm.NWUError(
                        cm.EXIT_GATE_BLOCKED,
                        "INVALID_PREDECESSOR_STATE",
                        f"Missing predecessor BATCH_STATE.json beside approved reader {prev_reader}",
                    )
                try:
                    prev_bs = cm.strict_json_loads(cm.read_utf8_strict(prev_bs_path))
                except (cm.NWUError, json.JSONDecodeError, ValueError) as exc:
                    raise cm.NWUError(
                        cm.EXIT_GATE_BLOCKED,
                        "INVALID_PREDECESSOR_STATE",
                        f"Corrupt predecessor BATCH_STATE.json at {prev_bs_path}: {exc}",
                    ) from exc
                if not isinstance(prev_bs, dict) or not isinstance(prev_bs.get("chapters"), dict):
                    raise cm.NWUError(
                        cm.EXIT_GATE_BLOCKED,
                        "INVALID_PREDECESSOR_STATE",
                        f"Invalid predecessor BATCH_STATE.json structure at {prev_bs_path}",
                    )
                raw_ch_hold = prev_bs.get("chapters_hold", [])
                if not isinstance(raw_ch_hold, list) or not all(cm.is_strict_int(c) for c in raw_ch_hold):
                    raise cm.NWUError(
                        cm.EXIT_GATE_BLOCKED,
                        "INVALID_PREDECESSOR_STATE",
                        f"Invalid chapters_hold list in predecessor BATCH_STATE.json at {prev_bs_path}",
                    )
                prev_hold = set(raw_ch_hold) | {
                    int(k) for k, v in prev_bs["chapters"].items()
                    if k.isdigit() and isinstance(v, dict) and v.get("state") == "hold"
                }
                if prev_hold:
                    prev_slices = cm.parse_chapters_from_bytes(prev_raw, profile, mode="reader")
                    filtered = b"".join(sl.raw_bytes for sl in prev_slices if sl.chapter_num not in prev_hold)
                    prev_text = filtered.decode("utf-8", errors="strict")
                else:
                    prev_text = cm.read_utf8_strict(prev_reader)
                excerpt = "\n".join(prev_text.splitlines()[-80:]).encode("utf-8")
                predecessor_state = "APPROVED_EXCERPT"
            _emit("PREVIOUS_READER_excerpt.txt", excerpt)

        elif mode == "w4-semantic":
            # Read full Reader_CURRENT once for single-read SHA pinning + slicing
            reader_full_bytes = cm.read_bytes_strict(batch_dir / "Reader_CURRENT.txt")
            live_reader_sha = cm.sha256_bytes(reader_full_bytes)
            # Fail-closed validation of --wave-hints BEFORE creating/writing ANY slice outputs
            validated_wh: tuple[str, list[dict[str, Any]], list[dict[str, Any]]] | None = None
            if wave_hints_arg:
                wh_p = cm.check_input_path(wave_hints_arg, workspace, novel_id=novel_id)
                cm.assert_no_junction_escape(wh_p, batch_dir / "staging")
                if not wh_p.is_file():
                    raise cm.NWUError(cm.EXIT_IO, "MISSING_WAVE_HINTS_FILE", f"Wave hints file not found: {wh_p.name}")
                slice_inputs.append(wh_p)
                wh_bytes = cm.read_bytes_strict(wh_p)
                wh_sha = cm.sha256_bytes(wh_bytes)
                try:
                    wh_doc = cm.strict_json_loads(wh_bytes.decode("utf-8", errors="strict"))
                except Exception as exc:
                    raise cm.NWUError(cm.EXIT_IO, "INVALID_WAVE_HINTS_JSON", f"Invalid wave hints JSON {wh_p.name}: {exc}") from exc
                if not isinstance(wh_doc, dict):
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_WAVE_HINTS_FORMAT", "Wave hints file must be a JSON object.")
                if (
                    wh_doc.get("stage") == "w2"
                    or wh_doc.get("status") == "PROVISIONAL_READ_ONLY_NOT_CEO_LOCK"
                    or wh_doc.get("provisional_handoff") is not None
                ):
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_WAVE_HINTS_FORMAT",
                        "Received W2 provisional artifact where W4 --wave-hints handoff was expected.",
                    )
                if "wave_hints_handoff" in wh_doc:
                    if not isinstance(wh_doc["wave_hints_handoff"], dict):
                        raise cm.NWUError(
                            cm.EXIT_USAGE,
                            "INVALID_WAVE_HINTS_FORMAT",
                            "Malformed 'wave_hints_handoff' envelope: expected a JSON object.",
                        )
                    hints_obj = wh_doc["wave_hints_handoff"]
                else:
                    hints_obj = wh_doc
                if hints_obj.get("status") == "PROVISIONAL_READ_ONLY_NOT_CEO_LOCK":
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_WAVE_HINTS_FORMAT",
                        "Received W2 provisional artifact where W4 --wave-hints handoff was expected.",
                    )
                h_novel = hints_obj.get("novel_id") if hints_obj.get("novel_id") is not None else wh_doc.get("novel_id")
                h_batch = hints_obj.get("batch_id") if hints_obj.get("batch_id") is not None else wh_doc.get("batch_id")
                h_auth = hints_obj.get("authority_version") if "authority_version" in hints_obj else wh_doc.get("authority_version")
                h_reader_sha = hints_obj.get("reader_sha256") if "reader_sha256" in hints_obj else wh_doc.get("reader_sha256")
                if not isinstance(h_novel, str) or h_novel != novel_id:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "WAVE_HINTS_SCOPE_MISMATCH", f"Wave hints novel_id {h_novel!r} != {novel_id!r}")
                if not isinstance(h_batch, str) or h_batch != batch_id:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "WAVE_HINTS_SCOPE_MISMATCH", f"Wave hints batch_id {h_batch!r} != {batch_id!r}")
                if not cm.is_strict_int(h_auth) or int(h_auth) != int(live_auth_ver):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "WAVE_HINTS_AUTHORITY_STALE",
                        f"Wave hints authority_version {h_auth!r} != live {live_auth_ver}",
                    )
                if not isinstance(h_reader_sha, str) or h_reader_sha != live_reader_sha:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "WAVE_HINTS_READER_STALE",
                        f"Wave hints reader_sha256 {str(h_reader_sha)[:12]!r} != live {live_reader_sha[:12]!r}",
                    )
                if hints_obj is not wh_doc:
                    if wh_doc.get("novel_id") is not None and wh_doc.get("novel_id") != novel_id:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "WAVE_HINTS_SCOPE_MISMATCH", "Wave hints outer envelope novel_id mismatch.")
                    if wh_doc.get("batch_id") is not None and wh_doc.get("batch_id") != batch_id:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "WAVE_HINTS_SCOPE_MISMATCH", "Wave hints outer envelope batch_id mismatch.")
                    if "authority_version" in wh_doc and (not cm.is_strict_int(wh_doc["authority_version"]) or int(wh_doc["authority_version"]) != int(live_auth_ver)):
                        raise cm.NWUError(cm.EXIT_CONFLICT, "WAVE_HINTS_AUTHORITY_STALE", "Wave hints outer envelope authority_version mismatch.")
                    if "reader_sha256" in wh_doc and wh_doc["reader_sha256"] != live_reader_sha:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "WAVE_HINTS_READER_STALE", "Wave hints outer envelope reader_sha256 mismatch.")
                if "families" not in hints_obj:
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_WAVE_HINTS_FORMAT",
                        "Wave hints handoff is missing required 'families' list (generate via reduce-staging --stage w4).",
                    )
                raw_clusters = (
                    hints_obj["possible_family_alias_clusters"]
                    if "possible_family_alias_clusters" in hints_obj
                    else []
                )
                clean_fams, clean_clusters = _validate_wave_hints_payload(
                    hints_obj["families"],
                    raw_clusters,
                )
                validated_wh = (wh_sha, clean_fams, clean_clusters)

            validated_radar: tuple[str, str, bytes, dict[str, Any] | None] | None = None
            if radar_arg:
                rad_p = cm.check_input_path(radar_arg, workspace, novel_id=novel_id)
                cm.assert_no_junction_escape(rad_p, batch_dir / "staging")
                if not rad_p.is_file():
                    raise cm.NWUError(cm.EXIT_IO, "MISSING_RADAR_FILE", f"Radar JSONL file not found: {rad_p.name}")
                slice_inputs.append(rad_p)
                rad_bytes = cm.read_bytes_strict(rad_p)
                rad_sha = cm.sha256_bytes(rad_bytes)
                rad_rel = cm.resolve_real(rad_p).relative_to(cm.resolve_real(batch_dir)).as_posix()
                rad_prov_doc: dict[str, Any] | None = None
                rad_prov_p = rad_p.with_name(rad_p.name + ".provenance.json")
                if rad_prov_p.exists() or rad_prov_p.is_symlink():
                    cm.assert_no_junction_escape(rad_prov_p, batch_dir / "staging")
                    if rad_prov_p.is_file():
                        slice_inputs.append(rad_prov_p)
                        try:
                            loaded_prov = cm.strict_json_loads(cm.read_utf8_strict(rad_prov_p))
                        except Exception as exc:
                            raise cm.NWUError(cm.EXIT_IO, "INVALID_RADAR_PROVENANCE", f"Corrupt radar provenance {rad_prov_p.name}: {exc}") from exc
                        if not isinstance(loaded_prov, dict):
                            raise cm.NWUError(cm.EXIT_IO, "INVALID_RADAR_PROVENANCE", f"Radar provenance {rad_prov_p.name} must be a JSON object.")
                        rad_prov_doc = loaded_prov
                validated_radar = (rad_rel, rad_sha, rad_bytes, rad_prov_doc)

            src_full_bytes = cm.read_bytes_strict(batch_dir / "SOURCE_CLEAN.txt")
            live_source_sha = cm.sha256_bytes(src_full_bytes)
            src_bytes, source_offsets = _slice_file(batch_dir / "SOURCE_CLEAN.txt", "source", raw_bytes=src_full_bytes)
            raw0_bytes, _ = _slice_file(batch_dir / "RAW0.txt", "reader")
            reader_bytes, reader_offsets = _slice_file(batch_dir / "Reader_CURRENT.txt", "reader", raw_bytes=reader_full_bytes)
            src_text = src_bytes.decode("utf-8")

            radar_index_doc: dict[str, Any] | None = None
            if validated_radar is not None:
                rad_rel, rad_sha, rad_bytes, rad_prov_doc = validated_radar
                reader_line_map: dict[int, tuple[int, int, int]] = {}
                cur_r_slice = 1
                for ch in chapters:
                    off = reader_offsets[str(ch)]
                    s_abs, e_abs = off["start_abs_line"], off["end_abs_line"]
                    reader_line_map[ch] = (s_abs, e_abs, cur_r_slice)
                    cur_r_slice += (e_abs - s_abs + 1)
                source_line_map: dict[int, tuple[int, int, int]] = {}
                cur_s_slice = 1
                for ch in chapters:
                    off = source_offsets[str(ch)]
                    s_abs, e_abs = off["start_abs_line"], off["end_abs_line"]
                    source_line_map[ch] = (s_abs, e_abs, cur_s_slice)
                    cur_s_slice += (e_abs - s_abs + 1)
                radar_index_doc = _build_radar_window_index(
                    radar_bytes=rad_bytes,
                    radar_relpath=rad_rel,
                    radar_sha=rad_sha,
                    novel_id=novel_id,
                    batch_id=batch_id,
                    chapters=chapters,
                    reader_chapter_line_map=reader_line_map,
                    source_chapter_line_map=source_line_map,
                    live_reader_sha=live_reader_sha,
                    live_source_sha=live_source_sha,
                    reader_slice_lines=reader_bytes.decode("utf-8").splitlines(),
                    source_slice_lines=src_text.splitlines(),
                    radar_provenance=rad_prov_doc,
                )

            raw0_identical = raw0_bytes == reader_bytes
            raw0_slice_sha = cm.sha256_bytes(raw0_bytes)
            raw0_dedup_meta = {
                "raw0_identical_to_reader": raw0_identical,
                "raw0_slice_sha256": raw0_slice_sha,
                "reader_sha256": live_reader_sha,
            }
            out_dir.mkdir(parents=True, exist_ok=True)
            _emit("SOURCE_CLEAN_slice.txt", src_bytes)
            if not raw0_identical:
                _emit("RAW0_slice.txt", raw0_bytes)
            else:
                _safe_unlink_stale("RAW0_slice.txt")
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

            if validated_wh is not None:
                wh_sha, h_fams, h_clusters = validated_wh
                wh_out = {
                    "schema_version": 1,
                    "status": "PROVISIONAL_NON_BLIND_HINTS_NOT_VERDICT",
                    "forbidden_in_blind_review": True,
                    "novel_id": novel_id,
                    "batch_id": batch_id,
                    "authority_version": live_auth_ver,
                    "reader_sha256": live_reader_sha,
                    "source_hints_sha256": wh_sha,
                    "families": h_fams,
                    "possible_family_alias_clusters": h_clusters,
                }
                _emit("WAVE_DIAGNOSIS_HINTS.json", _dump_compact_json_bytes(wh_out))
                wave_hints_meta = {
                    "source_hints_sha256": wh_sha,
                    "family_count": len(h_fams),
                    "status": "PROVISIONAL_NON_BLIND_HINTS_NOT_VERDICT",
                    "forbidden_in_blind_review": True,
                }
            else:
                _safe_unlink_stale("WAVE_DIAGNOSIS_HINTS.json")

            if radar_index_doc is not None:
                _emit("radar_window_index.json", _dump_compact_json_bytes(radar_index_doc))
                radar_index_meta = {
                    "radar_source_relpath": radar_index_doc["radar_source_relpath"],
                    "radar_source_sha256": radar_index_doc["radar_source_sha256"],
                    "index_sha256": emitted["radar_window_index.json"]["sha256"],
                    "total_hits": radar_index_doc["total_hits"],
                    "counts_by_kind": radar_index_doc["counts_by_kind"],
                    "semantic_evidence_notice": "INDEX_ONLY_NOT_SEMANTIC_SUBSTITUTE",
                }
            else:
                _safe_unlink_stale("radar_window_index.json")

        else:  # w4-blind-vi
            # Strictly ONLY Reader_CURRENT slice (withholds SOURCE, RAW0, glossary, negative_keep!)
            reader_bytes, reader_offsets = _slice_file(batch_dir / "Reader_CURRENT.txt", "reader")
            out_dir.mkdir(parents=True, exist_ok=True)
            _emit("Reader_CURRENT_slice.txt", reader_bytes)

        ch_offsets_manifest: dict[str, dict[str, int]] = {}
        for ch in chapters:
            ck = str(ch)
            entry_off: dict[str, int] = {}
            if ck in source_offsets:
                entry_off["source_start_abs_line"] = source_offsets[ck]["start_abs_line"]
                entry_off["source_end_abs_line"] = source_offsets[ck]["end_abs_line"]
            if ck in reader_offsets:
                entry_off["reader_start_abs_line"] = reader_offsets[ck]["start_abs_line"]
                entry_off["reader_end_abs_line"] = reader_offsets[ck]["end_abs_line"]
            if entry_off:
                ch_offsets_manifest[ck] = entry_off

        manifest: dict[str, Any] = {
            "schema_version": 1,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "mode": mode,
            "authority_version": live_auth_ver,
            "chapters": chapters,
            "chapter_line_offsets": ch_offsets_manifest,
            "total_bytes": total_bytes,
            "cjk_char_count": total_cjk,
            "files": emitted,
            "generated_at": cm.utc_now_iso(),
        }
        if source_offsets and str(chapters[0]) in source_offsets:
            manifest["source_start_abs_line"] = source_offsets[str(chapters[0])]["start_abs_line"]
        if reader_offsets and str(chapters[0]) in reader_offsets:
            manifest["reader_start_abs_line"] = reader_offsets[str(chapters[0])]["start_abs_line"]
        if predecessor_state is not None:
            manifest["predecessor_state"] = predecessor_state
        if glossary_metrics is not None:
            manifest["glossary_metrics"] = glossary_metrics
        if shared_global_meta is not None:
            manifest.update(shared_global_meta)
        if provisional_meta is not None:
            manifest["provisional_handoff"] = provisional_meta
        if wave_hints_meta is not None:
            manifest["wave_hints"] = wave_hints_meta
        if radar_index_meta is not None:
            manifest["radar_window_index"] = radar_index_meta
        if raw0_dedup_meta is not None:
            manifest.update(raw0_dedup_meta)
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
            "chapter_line_offsets": ch_offsets_manifest,
            **({"source_start_abs_line": manifest["source_start_abs_line"]} if "source_start_abs_line" in manifest else {}),
            **({"reader_start_abs_line": manifest["reader_start_abs_line"]} if "reader_start_abs_line" in manifest else {}),
            **({"predecessor_state": predecessor_state} if predecessor_state is not None else {}),
            **({"glossary_metrics": glossary_metrics} if glossary_metrics is not None else {}),
            **(shared_global_meta if shared_global_meta is not None else {}),
            **({"provisional_handoff": provisional_meta} if provisional_meta is not None else {}),
            **({"wave_hints": wave_hints_meta} if wave_hints_meta is not None else {}),
            **({"radar_window_index": radar_index_meta} if radar_index_meta is not None else {}),
            **(raw0_dedup_meta if raw0_dedup_meta is not None else {}),
            "out_dir": str(out_dir),
            "manifest_sha256": manifest_sha,
            "files": emitted,
            "total_bytes": total_bytes,
            "cjk_char_count": total_cjk,
        }


# ---------------------------------------------------------------------------
# Subcommand 7b: reduce-staging (E05 deterministic W2/W4 wave & consolidation reducer)
# ---------------------------------------------------------------------------

_GENERIC_FAMILY_TOKENS: frozenset[str] = frozenset(
    {
        "FAM", "PRONOUN", "TERM", "STYLE", "NARR", "NARRATION", "NARRATOR",
        "DRIFT", "MISC", "CHECK", "FIX", "ERROR", "ISSUE", "SCENE", "CHAPTER",
        "QUOTE", "DIALOGUE", "VOICE", "TITLE", "NAME", "GLOSSARY", "WATCHLIST",
    }
)


_VALID_SLICE_MODES: frozenset[str] = frozenset({"w2-source", "w3-direct", "w4-semantic", "w4-blind-vi", "w4-blind-reader"})
_BLIND_SLICE_MODES: frozenset[str] = frozenset({"w4-blind-vi", "w4-blind-reader"})


def _assert_dir_not_blind_or_corrupt_manifest(target_dir: Path, staging_root: Path, caller_label: str) -> None:
    """Fail-closed check that target_dir (and any ancestor under staging_root) is neither a blind dir nor has a corrupt/invalid slice_manifest.json."""
    staging_real = cm.resolve_real(staging_root)
    cur = cm.resolve_real(target_dir) if target_dir.exists() else target_dir.resolve()
    visited: set[str] = set()
    while True:
        key = os.path.normcase(os.fspath(cur))
        if key in visited:
            break
        visited.add(key)
        mpath = cur / "slice_manifest.json"
        if mpath.exists() or mpath.is_symlink():
            cm.assert_no_junction_escape(mpath, staging_root)
            if not mpath.is_file():
                raise cm.NWUError(cm.EXIT_CONFLICT, "BLIND_DIR_PROTECTED", f"Invalid non-file slice_manifest.json blocking {caller_label}: {cur.name}")
            try:
                mdoc = cm.strict_json_loads(cm.read_utf8_strict(mpath))
            except Exception as exc:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "BLIND_DIR_PROTECTED",
                    f"Corrupt slice_manifest.json in {cur.name}; refusing {caller_label} to protect potential blind dir: {exc}",
                ) from exc
            if not isinstance(mdoc, dict) or mdoc.get("mode") not in _VALID_SLICE_MODES:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "BLIND_DIR_PROTECTED",
                    f"Invalid or missing mode in slice_manifest.json ({cur.name}); refusing {caller_label}.",
                )
            if mdoc.get("mode") in _BLIND_SLICE_MODES:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "BLIND_DIR_PROTECTED",
                    f"Refusing {caller_label} inside existing blind directory {cur.name} (mode={mdoc.get('mode')!r}).",
                )
        if cm.paths_equal(cur, staging_real) or cur.parent == cur:
            break
        if not cm.is_within(cur.parent, staging_real):
            break
        cur = cur.parent


_CAST_HEADING_RE = re.compile(r"^ {0,3}#{1,6}\s+CAST\s*-\s*CHARACTER\s+GENDERS\b")
_ATX_HEADING_RE = re.compile(r"^ {0,3}#{1,6}(?:\s|$)")
_FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def _extract_embedded_cast_section(text: str) -> tuple[bool, list[str]]:
    """Detect a real Markdown ATX '# CAST - CHARACTER GENDERS' heading (0..3 leading spaces, ignoring fenced/indented code) and return its '- ' lines."""
    in_fence = False
    fence_char = ""
    fence_len = 0
    in_cast = False
    found_heading = False
    cast_lines: list[str] = []
    for ln in text.splitlines():
        fm = _FENCE_OPEN_RE.match(ln)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and ln[fm.end():].strip() == "":
                in_fence = False
                fence_char = ""
                fence_len = 0
            continue
        if in_fence:
            continue
        if in_cast:
            if _ATX_HEADING_RE.match(ln):
                break
            if ln.lstrip().startswith("- ") and not ln.startswith("    ") and not ln.startswith("\t"):
                cast_lines.append(ln)
            continue
        if _CAST_HEADING_RE.match(ln):
            found_heading = True
            in_cast = True
    return found_heading, cast_lines


def _validate_provisional_terms(raw_terms: Any) -> list[dict[str, Any]]:
    """Fail-closed element-level validation and allowlist projection for W2 --provisional terms[]."""
    if not isinstance(raw_terms, list):
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PROVISIONAL_FORMAT", "Provisional handoff must contain a terms[] list.")
    projected: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_terms):
        if not isinstance(item, dict):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PROVISIONAL_FORMAT", f"Provisional terms[{idx}] must be an object.")
        primary_key = None
        seen_source_vals: dict[str, str] = {}
        for k in ("term_cn", "source", "term_source"):
            sv = item.get(k)
            if sv is not None and not isinstance(sv, str):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PROVISIONAL_FORMAT", f"Provisional terms[{idx}].{k} must be a string.")
            if isinstance(sv, str) and sv.strip():
                sv_s = sv.strip()
                seen_source_vals[k] = sv_s
                if primary_key is None:
                    primary_key = sv_s
        if len(set(seen_source_vals.values())) > 1:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "INVALID_PROVISIONAL_FORMAT",
                f"Provisional terms[{idx}] has conflicting source term aliases: {seen_source_vals}.",
            )
        if not primary_key:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PROVISIONAL_FORMAT", f"Provisional terms[{idx}] missing non-empty term_cn/source.")
        parsed_var_lists: dict[str, list[str]] = {}
        for vk in ("variants", "source_variants"):
            if vk not in item:
                continue
            raw_v = item.get(vk)
            if raw_v is None:
                parsed_var_lists[vk] = []
                continue
            if not isinstance(raw_v, list) or not all(isinstance(v, str) for v in raw_v):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PROVISIONAL_FORMAT", f"Provisional terms[{idx}].{vk} must be a list of strings.")
            dedup_v: list[str] = []
            for v in raw_v:
                vs_s = v.strip()
                if vs_s and vs_s not in dedup_v:
                    dedup_v.append(vs_s)
            parsed_var_lists[vk] = dedup_v
        vars_a = parsed_var_lists.get("variants") or []
        vars_b = parsed_var_lists.get("source_variants") or []
        if vars_a and vars_b and set(vars_a) != set(vars_b):
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "INVALID_PROVISIONAL_FORMAT",
                f"Provisional terms[{idx}] has conflicting 'variants' ({vars_a}) and 'source_variants' ({vars_b}).",
            )
        clean_vars = vars_a if vars_a else vars_b
        out_item: dict[str, Any] = {"term_cn": primary_key, "variants": clean_vars}
        if isinstance(item.get("state"), str):
            out_item["state"] = item["state"]
        if "signatures" in item:
            if not isinstance(item["signatures"], list) or not all(isinstance(s, dict) for s in item["signatures"]):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PROVISIONAL_FORMAT", f"Provisional terms[{idx}].signatures must be a list of objects.")
            out_item["signatures"] = [
                {"target": str(s.get("target") or ""), "branch": str(s.get("branch") or "")}
                for s in item["signatures"]
            ]
        if "chapters" in item:
            if not isinstance(item["chapters"], list) or not all(cm.is_strict_int(c) for c in item["chapters"]):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PROVISIONAL_FORMAT", f"Provisional terms[{idx}].chapters must be a list of ints.")
            out_item["chapters"] = list(item["chapters"])
        if "window_count" in item:
            if not cm.is_strict_int(item["window_count"]):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PROVISIONAL_FORMAT", f"Provisional terms[{idx}].window_count must be an int.")
            out_item["window_count"] = int(item["window_count"])
        if item.get("has_conflict") is True:
            out_item["has_conflict"] = True
        if isinstance(item.get("target"), str) and item["target"].strip():
            out_item["target"] = item["target"].strip()
        if isinstance(item.get("branch"), str) and item["branch"].strip():
            out_item["branch"] = item["branch"].strip()
        projected.append(out_item)
    return projected


def _validate_wave_hints_payload(raw_fams: Any, raw_clusters: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Fail-closed element-level validation and allowlist projection for W4 --wave-hints."""
    if not isinstance(raw_fams, list) or not isinstance(raw_clusters, list):
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "INVALID_WAVE_HINTS_FORMAT",
            "Wave hints families and possible_family_alias_clusters must be lists.",
        )
    clean_fams: list[dict[str, Any]] = []
    for idx, fam in enumerate(raw_fams):
        if not isinstance(fam, dict):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_WAVE_HINTS_FORMAT", f"Wave hints families[{idx}] must be an object.")
        fid = fam.get("family_id")
        if not isinstance(fid, str) or not fid.strip():
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_WAVE_HINTS_FORMAT", f"Wave hints families[{idx}].family_id must be a non-empty string.")
        entry: dict[str, Any] = {"family_id": fid.strip()}
        for int_k in ("count", "window_count"):
            if int_k in fam:
                if not cm.is_strict_int(fam[int_k]):
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_WAVE_HINTS_FORMAT", f"Wave hints families[{idx}].{int_k} must be an int.")
                entry[int_k] = int(fam[int_k])
        if "chapters" in fam:
            if not isinstance(fam["chapters"], list) or not all(cm.is_strict_int(c) for c in fam["chapters"]):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_WAVE_HINTS_FORMAT", f"Wave hints families[{idx}].chapters must be a list of ints.")
            entry["chapters"] = list(fam["chapters"])
        if "sample_reasons" in fam:
            if not isinstance(fam["sample_reasons"], list) or not all(isinstance(r, str) for r in fam["sample_reasons"]):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_WAVE_HINTS_FORMAT", f"Wave hints families[{idx}].sample_reasons must be a list of strings.")
            entry["sample_reasons"] = list(fam["sample_reasons"])
        clean_fams.append(entry)
    clean_clusters: list[dict[str, Any]] = []
    for idx, cl in enumerate(raw_clusters):
        if not isinstance(cl, dict):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_WAVE_HINTS_FORMAT", f"Wave hints possible_family_alias_clusters[{idx}] must be an object.")
        fids = cl.get("family_ids")
        if not isinstance(fids, list) or not all(isinstance(x, str) and x.strip() for x in fids):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_WAVE_HINTS_FORMAT", f"Wave hints cluster[{idx}].family_ids must be a list of strings.")
        clean_clusters.append(
            {
                "advisory_only_never_auto_merge": True,
                "prefix": str(cl.get("prefix") or ""),
                "shared_token": str(cl.get("shared_token") or ""),
                "family_ids": [x.strip() for x in fids],
                "note": str(cl.get("note") or "Advisory only: verify speaker->listener direction and scene scope before unifying."),
            }
        )
    return clean_fams, clean_clusters


def _detect_family_alias_clusters(family_ids: list[str]) -> list[dict[str, Any]]:
    """Return advisory-only clusters of distinct family_ids sharing a prefix + entity token (NEVER auto-merged)."""
    buckets: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    for fid in sorted(set(family_ids)):
        parts = [p.upper() for p in re.split(r"[^A-Za-z0-9\u4e00-\u9fff]+", fid) if p]
        if len(parts) < 2:
            continue
        if len(parts) >= 3 and parts[0] == "FAM":
            prefix = parts[1]
            tokens = parts[2:]
        else:
            prefix = parts[0]
            tokens = parts[1:]
        for tok in tokens:
            is_cjk_tok = len(tok) >= 2 and bool(cm.CJK_RE.search(tok))
            if (len(tok) >= 3 or is_cjk_tok) and tok not in _GENERIC_FAMILY_TOKENS:
                buckets[(prefix, tok)].add(fid)
    seen_sets: set[tuple[str, ...]] = set()
    clusters: list[dict[str, Any]] = []
    for (prefix, tok), fset in sorted(buckets.items(), key=lambda x: (-len(x[1]), x[0])):
        if len(fset) < 2:
            continue
        ftup = tuple(sorted(fset))
        if ftup in seen_sets:
            continue
        seen_sets.add(ftup)
        clusters.append(
            {
                "advisory_only_never_auto_merge": True,
                "prefix": prefix,
                "shared_token": tok,
                "family_ids": list(ftup),
                "note": "Advisory only: verify speaker->listener direction, scene/arc scope, and contextual exceptions before unifying.",
            }
        )
    return clusters


_VALID_TERMINAL_TASK_STATUSES: frozenset[str] = frozenset(
    {"DONE", "DONE_WITH_CONCERNS", "BLOCKED", "NEEDS_CONTEXT"}
)
_SCOPE_SINGLE_CH_RE = re.compile(r"^[Cc]?(\d+)$")
_SCOPE_RANGE_CH_RE = re.compile(r"^[Cc]?(\d+)(?:\.\.|_|-)[Cc]?(\d+)$")


def _parse_scope_chapters(val: Any, *, strict: bool, src_label: str) -> list[int]:
    if isinstance(val, bool):
        if strict:
            raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_COVERED_SCOPE", f"Boolean chapter value in {src_label}")
        return []
    if isinstance(val, int):
        if val <= 0:
            if strict:
                raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_COVERED_SCOPE", f"Non-positive chapter {val} in {src_label}")
            return []
        return [val]
    if isinstance(val, str):
        s = val.strip()
        if not s:
            if strict:
                raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_COVERED_SCOPE", f"Empty chapter scope string in {src_label}")
            return []
        m1 = _SCOPE_SINGLE_CH_RE.match(s)
        if m1:
            n = int(m1.group(1))
            if n <= 0:
                if strict:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_COVERED_SCOPE", f"Non-positive chapter {s!r} in {src_label}")
                return []
            return [n]
        m2 = _SCOPE_RANGE_CH_RE.match(s)
        if m2:
            a, b = int(m2.group(1)), int(m2.group(2))
            if a <= 0 or b < a or (b - a) > 50000:
                if strict:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_COVERED_SCOPE", f"Invalid chapter range {s!r} in {src_label}")
                return []
            return list(range(a, b + 1))
        if strict:
            raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_COVERED_SCOPE", f"Unrecognized chapter scope token {s!r} in {src_label}")
        return []
    if isinstance(val, list):
        out: list[int] = []
        for item in val:
            out.extend(_parse_scope_chapters(item, strict=strict, src_label=src_label))
        return out
    if strict:
        raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_COVERED_SCOPE", f"Unsupported covered_scope type in {src_label}: {type(val).__name__}")
    return []


def _is_terminal_task_result_row(row: dict[str, Any]) -> bool:
    rt = str(row.get("record_type") or "").strip().lower()
    if rt == "task_result":
        return True
    if not rt and str(row.get("type") or "").strip().lower() == "task_result":
        return True
    return ("status" in row and "role" in row and "finding_id" not in row and "op" not in row)


def cmd_reduce_staging(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Deterministically group W2/W4 staging JSONL files preserving 100% witnesses, loci, and covered_scope."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    stage = str(args.stage)
    check_only = bool(getattr(args, "check_only", False))
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id)
    staging_root = batch_dir / "staging"
    staging_real = cm.resolve_real(staging_root)

    if not check_only and not getattr(args, "out", None):
        raise cm.NWUError(cm.EXIT_USAGE, "MISSING_REQUIRED_OUT", "reduce-staging requires --out unless --check-only is set.")

    resolved_inputs: list[Path] = []
    seen_input_keys: set[str] = set()
    seen_file_ids: set[tuple[int, int]] = set()
    for raw_inp in args.inputs:
        inp_p = cm.check_input_path(raw_inp, workspace, novel_id=novel_id)
        cm.assert_no_junction_escape(inp_p, staging_root)
        if not inp_p.is_file():
            raise cm.NWUError(cm.EXIT_IO, "MISSING_STAGING_INPUT", f"Staging input file not found: {inp_p.name}")
        inp_key = os.path.normcase(os.fspath(cm.resolve_real(inp_p)))
        if inp_key in seen_input_keys:
            continue
        st = os.stat(inp_p)
        fid_pair = (st.st_dev, st.st_ino) if st.st_ino else None
        if fid_pair is not None and fid_pair in seen_file_ids:
            continue
        if any(os.path.samefile(inp_p, prev) for prev in resolved_inputs):
            continue
        seen_input_keys.add(inp_key)
        if fid_pair is not None:
            seen_file_ids.add(fid_pair)
        resolved_inputs.append(inp_p)

    out_path: Path | None = None
    if not check_only:
        out_path = cm.check_output_path(
            args.out,
            staging_root,
            workspace,
            novel_id=novel_id,
            input_paths=resolved_inputs,
        )
        if out_path.name.lower() == "slice_manifest.json":
            raise cm.NWUError(cm.EXIT_CONFLICT, "RESERVED_MANIFEST_FILENAME", "reduce-staging --out cannot target reserved 'slice_manifest.json'.")
        if out_path.exists():
            for inp_p in resolved_inputs:
                if inp_p.exists() and os.path.samefile(out_path, inp_p):
                    raise cm.NWUError(cm.EXIT_CONFLICT, "PATH_ALIAS_CONFLICT", f"--out aliases an input file (samefile): {out_path.name}")

    covered_chapters: set[int] = set()
    task_results: list[dict[str, Any]] = []
    chapter_done_records: list[dict[str, Any]] = []
    radar_keep_records: list[dict[str, Any]] = []
    missing_terminal_files: list[str] = []
    parsed_findings: list[tuple[str, str, int, dict[str, Any]]] = []
    observed_auth_versions: set[int] = set()
    observed_auth_shas: set[str] = set()
    observed_reader_shas: set[str] = set()
    input_pin_status: list[bool] = []
    unpinned_inputs: list[str] = []
    input_sha256s: dict[str, str] = {}

    active_chapters_set: set[int] | None = None
    if check_only:
        bs_doc_chk = cm.load_batch_state(workspace, batch_dir)
        active_chapters_set = set(bs_doc_chk["active_chapters"])

    def _collect_chapters(val: Any, *, target_set: set[int] | None = None, strict: bool = False, src_label: str = "") -> None:
        if val is None:
            return
        parsed = _parse_scope_chapters(val, strict=strict, src_label=src_label)
        for ch in parsed:
            covered_chapters.add(ch)
            if target_set is not None:
                target_set.add(ch)

    def _record_pin_fields(obj: dict[str, Any], src_label: str, file_pins: dict[str, bool]) -> None:
        av = obj.get("authority_version")
        if av is not None:
            if not cm.is_strict_int(av):
                raise cm.NWUError(cm.EXIT_CONFLICT, "STAGING_PIN_MISMATCH", f"Invalid authority_version in {src_label}: {av!r}")
            observed_auth_versions.add(int(av))
            file_pins["auth_ver"] = True
        asha = obj.get("authority_sha256")
        if asha is not None:
            if not isinstance(asha, str) or not cm.HEX64_RE.match(asha):
                raise cm.NWUError(cm.EXIT_CONFLICT, "STAGING_PIN_MISMATCH", f"Invalid authority_sha256 in {src_label}")
            observed_auth_shas.add(asha)
            file_pins["auth_sha"] = True
        gm = obj.get("glossary_metrics")
        if isinstance(gm, dict) and isinstance(gm.get("authority_sha256"), str) and cm.HEX64_RE.match(gm["authority_sha256"]):
            observed_auth_shas.add(gm["authority_sha256"])
            file_pins["auth_sha"] = True
        rsha = obj.get("reader_sha256")
        if rsha is not None:
            if not isinstance(rsha, str) or not cm.HEX64_RE.match(rsha):
                raise cm.NWUError(cm.EXIT_CONFLICT, "STAGING_PIN_MISMATCH", f"Invalid reader_sha256 in {src_label}")
            observed_reader_shas.add(rsha)
            file_pins["reader_sha"] = True

    for inp_p in resolved_inputs:
        inp_real = cm.resolve_real(inp_p)
        win_label = inp_real.relative_to(staging_real).as_posix()
        logical_win = inp_real.parent.relative_to(staging_real).as_posix() if inp_real.parent != staging_real else win_label
        file_pins = {"auth_ver": False, "auth_sha": False, "reader_sha": False}
        # Check optional sibling slice_manifest.json when JSONL resides inside a window subdirectory
        if inp_real.parent != staging_real:
            sib_manifest = inp_real.parent / "slice_manifest.json"
            if sib_manifest.is_file():
                cm.assert_no_junction_escape(sib_manifest, staging_root)
                try:
                    sm_doc = cm.strict_json_loads(cm.read_utf8_strict(sib_manifest))
                except Exception as exc:
                    raise cm.NWUError(cm.EXIT_IO, "INVALID_SLICE_MANIFEST", f"Corrupt sibling manifest for {win_label}: {exc}") from exc
                if isinstance(sm_doc, dict):
                    _record_pin_fields(sm_doc, f"{win_label} (slice_manifest.json)", file_pins)
        raw_bytes = cm.read_bytes_strict(inp_p)
        input_sha256s[win_label] = cm.sha256_bytes(raw_bytes)
        try:
            raw_txt = raw_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise cm.NWUError(cm.EXIT_IO, "UTF8_DECODE_ERROR", f"Invalid UTF-8 in staging input {win_label}: {exc}") from exc
        saw_terminal = False
        file_chapters: set[int] = set()
        file_terminal_statuses: list[str] = []
        for ln_no, ln in enumerate(raw_txt.splitlines(), start=1):
            if not ln.strip():
                continue
            try:
                row = cm.strict_json_loads(ln)
            except Exception as exc:
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "INVALID_STAGING_JSONL",
                    f"Corrupt JSONL at {win_label}:{ln_no}: {exc}",
                ) from exc
            if not isinstance(row, dict):
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "INVALID_STAGING_JSONL",
                    f"Non-object JSONL row at {win_label}:{ln_no}",
                )
            _record_pin_fields(row, f"{win_label}:{ln_no}", file_pins)
            if "record_type" in row and not isinstance(row["record_type"], str):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_RECORD_TYPE",
                    f"Non-string 'record_type' ({row['record_type']!r}) at {win_label}:{ln_no}.",
                )
            if "type" in row and not isinstance(row["type"], str):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_RECORD_TYPE",
                    f"Non-string 'type' ({row['type']!r}) at {win_label}:{ln_no}.",
                )
            rec_type = (row.get("record_type") or "").strip()
            alt_type = (row.get("type") or "").strip()
            if rec_type and alt_type and rec_type.casefold() != alt_type.casefold():
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_RECORD_TYPE",
                    f"Conflicting 'type' ({alt_type!r}) and 'record_type' ({rec_type!r}) at {win_label}:{ln_no}.",
                )
            eff_type = (rec_type or alt_type).casefold()
            if eff_type == "semantic_reviewed":
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_RECORD_TYPE",
                    f"Invalid record_type 'semantic_reviewed' at {win_label}:{ln_no}; use record_type='chapter_done' with state='semantic_reviewed'.",
                )
            if _is_terminal_task_result_row(row):
                tr_status = row.get("status")
                tr_role = row.get("role")
                if not isinstance(tr_role, str) or not tr_role.strip():
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "INVALID_TASK_RESULT",
                        f"TASK_RESULT at {win_label}:{ln_no} is missing non-empty 'role'.",
                    )
                if not isinstance(tr_status, str) or tr_status.strip() not in _VALID_TERMINAL_TASK_STATUSES:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "INVALID_TASK_RESULT",
                        f"TASK_RESULT at {win_label}:{ln_no} has non-terminal or missing 'status' {tr_status!r}; expected one of {sorted(_VALID_TERMINAL_TASK_STATUSES)}.",
                    )
                if check_only:
                    tr_wo = row.get("work_order_id")
                    if not isinstance(tr_wo, str) or not tr_wo.strip():
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "INVALID_TASK_RESULT",
                            f"TASK_RESULT at {win_label}:{ln_no} is missing non-empty 'work_order_id'.",
                        )
                    raw_cs = row.get("covered_scope")
                    if raw_cs is not None:
                        parsed_cs = _parse_scope_chapters(raw_cs, strict=True, src_label=f"{win_label}:{ln_no} covered_scope")
                        if not parsed_cs:
                            raise cm.NWUError(
                                cm.EXIT_CONFLICT,
                                "INVALID_COVERED_SCOPE",
                                f"TASK_RESULT at {win_label}:{ln_no} has empty covered_scope.",
                            )
                    file_terminal_statuses.append(tr_status.strip())
                saw_terminal = True
                _collect_chapters(
                    row.get("covered_scope"),
                    target_set=file_chapters,
                    strict=check_only,
                    src_label=f"{win_label}:{ln_no} covered_scope",
                )
                tr_entry: dict[str, Any] = {
                    "file": win_label,
                    "window_id": logical_win,
                    "source_line": ln_no,
                    "work_order_id": row.get("work_order_id"),
                    "role": row.get("role"),
                    "status": row.get("status"),
                    "session_handle": row.get("session_handle"),
                    "covered_scope": row.get("covered_scope"),
                }
                for _tk in ("selected_tools", "tool_omission_rationale", "tool_receipts"):
                    if _tk in row:
                        tr_entry[_tk] = row.get(_tk)
                task_results.append(tr_entry)
            elif eff_type == "chapter_done":
                cd_state = row.get("state")
                if cd_state is not None and not isinstance(cd_state, str):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "INVALID_RECORD_TYPE",
                        f"chapter_done row at {win_label}:{ln_no} has non-string 'state' {cd_state!r}.",
                    )
                if check_only and not (cm.is_strict_int(row.get("chapter_id")) and int(row["chapter_id"]) > 0):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "INVALID_COVERED_SCOPE",
                        f"chapter_done row at {win_label}:{ln_no} has invalid chapter_id {row.get('chapter_id')!r}.",
                    )
                _collect_chapters(row.get("chapter_id"), target_set=file_chapters, strict=check_only, src_label=f"{win_label}:{ln_no} chapter_id")
                chapter_done_records.append(
                    {
                        "window": logical_win,
                        "source_file": win_label,
                        "source_line": ln_no,
                        "chapter_id": row.get("chapter_id"),
                        "state": row.get("state"),
                        "covered_100pct": row.get("covered_100pct"),
                        "pronoun_audit_pass": row.get("pronoun_audit_pass"),
                        "boundary_handoff_note": row.get("boundary_handoff_note"),
                        "blocking_count": row.get("blocking_count"),
                        "non_blocking_count": row.get("non_blocking_count"),
                    }
                )
            elif eff_type == "radar_keep":
                _collect_chapters(row.get("chapter_id"), target_set=file_chapters, strict=check_only, src_label=f"{win_label}:{ln_no} chapter_id")
                radar_keep_records.append({"_window": logical_win, "_source_file": win_label, "_source_line": ln_no, **row})
            else:
                if stage == "w4-qa":
                    raw_sid_q = row.get("session_id")
                    if not isinstance(raw_sid_q, str) or not raw_sid_q.strip():
                        raise cm.NWUError(
                            cm.EXIT_USAGE,
                            "MISSING_SESSION_ID",
                            f"w4-qa staging record at {win_label}:{ln_no} requires non-empty string 'session_id'.",
                        )
                    la_raw = row.get("line_anchor")
                    if not cm.is_strict_int(la_raw) or int(la_raw) < 1:
                        raise cm.NWUError(
                            cm.EXIT_USAGE,
                            "INVALID_LINE_ANCHOR",
                            f"w4-qa staging record at {win_label}:{ln_no} requires positive integer 'line_anchor', got {la_raw!r}.",
                        )
                _collect_chapters(row.get("chapters"), target_set=file_chapters, strict=check_only, src_label=f"{win_label}:{ln_no} chapters")
                _collect_chapters(row.get("chapter_id"), target_set=file_chapters, strict=check_only, src_label=f"{win_label}:{ln_no} chapter_id")
                parsed_findings.append((logical_win, win_label, ln_no, row))
        if not saw_terminal:
            missing_terminal_files.append(win_label)
        elif check_only:
            if active_chapters_set is not None:
                out_of_active = sorted(ch for ch in file_chapters if ch not in active_chapters_set)
                if out_of_active:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "INVALID_COVERED_SCOPE",
                        f"Staging input {win_label} references chapters outside active_chapters: {out_of_active}",
                        {"outside_active_chapters": out_of_active},
                    )
            if any(st in {"DONE", "DONE_WITH_CONCERNS"} for st in file_terminal_statuses) and not file_chapters:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_COVERED_SCOPE",
                    f"Staging input {win_label} reports terminal DONE with empty covered chapter scope.",
                )
        req_ok = (file_pins["auth_ver"] and file_pins["auth_sha"]) if stage == "w2" else (file_pins["auth_ver"] and file_pins["reader_sha"])
        input_pin_status.append(req_ok)
        if not req_ok:
            unpinned_inputs.append(win_label)

    all_inputs_pinned = bool(input_pin_status) and all(input_pin_status)
    pin_provenance = "verified_from_inputs" if all_inputs_pinned else "live_snapshot_unpinned_inputs"
    input_rel_labels = [cm.resolve_real(p).relative_to(staging_real).as_posix() for p in resolved_inputs]
    live_auth_ver: int = 0
    mg_sha: str | None = None
    rdr_sha: str | None = None

    if stage == "w2":
        term_buckets: dict[str, dict[str, Any]] = {}
        non_term_ops: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
        total_new_term_rows = 0

        _W2_WRONG_TARGET_ALIASES = (
            "target_vi",
            "target_en",
            "translation",
            "vi_target",
            "proposed_vi",
            "proposed_translation",
        )
        for logical_win, win_label, ln_no, row in parsed_findings:
            raw_op = row.get("op")
            if raw_op is not None and not isinstance(raw_op, str):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_W2_PROPOSAL_FIELD",
                    f"W2 row at {win_label}:{ln_no} has non-string 'op' {raw_op!r}.",
                )
            op = (raw_op or "").strip()
            if not op and any(k in row for k in ("term_cn", "term_source", "source")):
                op = "new_term"
            if op != "new_term":
                non_term_ops[op or "other"].append({"_window": logical_win, "_source_file": win_label, "_source_line": ln_no, **row})
                continue
            src_vals: dict[str, str] = {}
            key = ""
            for sk in ("term_cn", "term_source", "source"):
                sv = row.get(sk)
                if sv is not None and not isinstance(sv, str):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "INVALID_W2_PROPOSAL_FIELD",
                        f"W2 new_term at {win_label}:{ln_no} has non-string '{sk}' {sv!r}.",
                    )
                if isinstance(sv, str) and sv.strip():
                    sv_s = sv.strip()
                    src_vals[sk] = sv_s
                    if not key:
                        key = sv_s
            if len(set(src_vals.values())) > 1:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_W2_PROPOSAL_FIELD",
                    f"W2 new_term at {win_label}:{ln_no} has conflicting source aliases: {src_vals}.",
                )
            if not key:
                non_term_ops["malformed_empty_term"].append({"_window": logical_win, "_source_file": win_label, "_source_line": ln_no, **row})
                continue
            raw_pt = row.get("proposed_target")
            raw_t = row.get("target")
            if raw_pt is not None and not isinstance(raw_pt, str):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_W2_PROPOSAL_FIELD",
                    f"W2 new_term at {win_label}:{ln_no} has non-string 'proposed_target' {raw_pt!r}.",
                )
            if raw_t is not None and not isinstance(raw_t, str):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_W2_PROPOSAL_FIELD",
                    f"W2 new_term at {win_label}:{ln_no} has non-string 'target' {raw_t!r}.",
                )
            pt_s = (raw_pt or "").strip()
            t_s = (raw_t or "").strip()
            if pt_s and t_s and pt_s != t_s:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_W2_PROPOSAL_FIELD",
                    f"W2 new_term at {win_label}:{ln_no} has conflicting 'proposed_target' ({pt_s!r}) and 'target' ({t_s!r}).",
                )
            tgt = pt_s or t_s
            for bad_k in _W2_WRONG_TARGET_ALIASES:
                if bad_k not in row:
                    continue
                bad_v = row.get(bad_k)
                if bad_v is not None and not isinstance(bad_v, str):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "INVALID_W2_PROPOSAL_FIELD",
                        f"W2 new_term at {win_label}:{ln_no} has non-string disallowed alias '{bad_k}' {bad_v!r}; use 'proposed_target' or 'target'.",
                    )
                bad_s = (bad_v or "").strip()
                if bad_s:
                    if not tgt:
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "INVALID_W2_PROPOSAL_FIELD",
                            f"W2 new_term at {win_label}:{ln_no} used non-canonical target key '{bad_k}' ({bad_s!r}) without 'proposed_target'/'target'.",
                        )
                    if bad_s != tgt:
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "INVALID_W2_PROPOSAL_FIELD",
                            f"W2 new_term at {win_label}:{ln_no} has conflicting '{bad_k}' ({bad_s!r}) vs canonical target ({tgt!r}).",
                        )
            parsed_w2_vars: dict[str, list[str]] = {}
            for vk in ("variants", "source_variants"):
                if vk not in row:
                    continue
                raw_v = row.get(vk)
                if raw_v is None:
                    parsed_w2_vars[vk] = []
                    continue
                if not isinstance(raw_v, list) or not all(isinstance(v, str) for v in raw_v):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "INVALID_W2_PROPOSAL_FIELD",
                        f"W2 new_term at {win_label}:{ln_no} requires list[str] for '{vk}', got {type(raw_v).__name__}.",
                    )
                dedup_v: list[str] = []
                for v in raw_v:
                    vs_tok = v.strip()
                    if vs_tok and vs_tok not in dedup_v:
                        dedup_v.append(vs_tok)
                parsed_w2_vars[vk] = dedup_v
            vars_v = parsed_w2_vars.get("variants") or []
            vars_sv = parsed_w2_vars.get("source_variants") or []
            if vars_v and vars_sv and set(vars_v) != set(vars_sv):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_W2_PROPOSAL_FIELD",
                    f"W2 new_term at {win_label}:{ln_no} has conflicting 'variants' ({vars_v}) and 'source_variants' ({vars_sv}).",
                )
            row_vars: list[str] = vars_v if vars_v else vars_sv
            raw_nr = row.get("needs_research")
            if raw_nr is not None and not isinstance(raw_nr, bool):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_W2_PROPOSAL_FIELD",
                    f"W2 new_term at {win_label}:{ln_no} requires boolean 'needs_research', got {raw_nr!r}.",
                )
            nr_bool = bool(raw_nr) if raw_nr is not None else False
            raw_br = row.get("branch")
            if raw_br is not None and not isinstance(raw_br, str):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_W2_PROPOSAL_FIELD",
                    f"W2 new_term at {win_label}:{ln_no} requires string 'branch', got {raw_br!r}.",
                )
            br = (raw_br or "").strip()
            for ak in ("anchor_quote", "anchor"):
                av = row.get(ak)
                if av is not None and not isinstance(av, str):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "INVALID_W2_PROPOSAL_FIELD",
                        f"W2 new_term at {win_label}:{ln_no} requires string '{ak}', got {av!r}.",
                    )
            row_chs: list[int] = []
            raw_chs = row.get("chapters")
            if raw_chs is not None:
                for ch in _parse_scope_chapters(raw_chs, strict=True, src_label=f"{win_label}:{ln_no} chapters"):
                    if ch not in row_chs:
                        row_chs.append(ch)
            raw_ch_id = row.get("chapter_id")
            if raw_ch_id is not None:
                for ch in _parse_scope_chapters(raw_ch_id, strict=True, src_label=f"{win_label}:{ln_no} chapter_id"):
                    if ch not in row_chs:
                        row_chs.append(ch)
            total_new_term_rows += 1
            b = term_buckets.setdefault(
                key,
                {
                    "term_cn": key,
                    "windows": set(),
                    "chapters": set(),
                    "variants": set(),
                    "proposals": [],
                },
            )
            b["windows"].add(logical_win)
            for ch in row_chs:
                b["chapters"].add(ch)
            for vs_tok in row_vars:
                b["variants"].add(vs_tok)
            prop_item: dict[str, Any] = {
                "window": logical_win,
                "source_file": win_label,
                "source_line": ln_no,
                "chapters": sorted(row_chs),
                "variants": row_vars,
                "target": tgt,
                "branch": br,
                "category": row.get("category"),
                "gender": row.get("gender"),
                "anchor_quote": row.get("anchor_quote") or row.get("anchor"),
                "evidence": row.get("evidence"),
                "needs_research": nr_bool,
            }
            for extra_k in ("finding_id", "blocking_level", "ordinary_senses_note", "w4_watchlist_entry"):
                extra_v = row.get(extra_k)
                if extra_v not in (None, "", []):
                    prop_item[extra_k] = extra_v
            b["proposals"].append(prop_item)

        needs_research: list[dict[str, Any]] = []
        multi_agreed: list[dict[str, Any]] = []
        multi_conflicting: list[dict[str, Any]] = []
        single_window: list[dict[str, Any]] = []
        handoff_terms: list[dict[str, Any]] = []

        for key in sorted(term_buckets.keys()):
            b = term_buckets[key]
            wins_sorted = sorted(b["windows"])
            chs_sorted = sorted(b["chapters"])
            vars_sorted = sorted(b["variants"])
            props = b["proposals"]
            sigs: list[tuple[str, str]] = []
            for p in props:
                sig = (p["target"], p["branch"])
                if sig not in sigs:
                    sigs.append(sig)
            has_research_flag = any(p["needs_research"] or p["branch"].upper() == "HOLD" or not p["target"] for p in props)
            entry = {
                "term_cn": key,
                "windows": wins_sorted,
                "window_count": len(wins_sorted),
                "chapters": chs_sorted,
                "variants": vars_sorted,
                "signatures": [{"target": t, "branch": br} for t, br in sigs],
                "proposals": props,
            }
            if has_research_flag:
                state_lbl = "needs_research"
                needs_research.append(entry)
            elif len(wins_sorted) >= 2 and len(sigs) == 1:
                state_lbl = "agreed"
                multi_agreed.append(entry)
            elif len(wins_sorted) >= 2:
                state_lbl = "conflicting"
                multi_conflicting.append(entry)
            else:
                state_lbl = "single"
                single_window.append(entry)
            ht_item: dict[str, Any] = {
                "term_cn": key,
                "variants": vars_sorted,
                "state": state_lbl,
                "signatures": entry["signatures"],
                "chapters": chs_sorted,
                "window_count": len(wins_sorted),
            }
            if len(sigs) > 1:
                ht_item["has_conflict"] = True
            handoff_terms.append(ht_item)

        w2_pipe_slash_alias_warnings: list[dict[str, Any]] = []
        for key in sorted(term_buckets.keys()):
            if "|" in key or "/" in key:
                w2_pipe_slash_alias_warnings.append(
                    {
                        "term_cn": key,
                        "reason": "PIPE_OR_SLASH_IN_SOURCE_TERM",
                        "advisory": "Verify whether '|' or '/' represents variants of ONE entity (split into source + source_variants[]) rather than bundling distinct entities.",
                    }
                )
        out_doc: dict[str, Any] = {
            "schema_version": 1,
            "stage": "w2",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "authority_version": live_auth_ver,
            "authority_sha256": mg_sha,
            "pin_provenance": pin_provenance,
            "input_files": input_rel_labels,
            "covered_scope": sorted(covered_chapters),
            "task_results": task_results,
            "missing_terminal_files": missing_terminal_files,
            "summary": {
                "total_finding_rows": len(parsed_findings),
                "total_new_term_rows": total_new_term_rows,
                "distinct_new_terms": len(term_buckets),
                "needs_research_count": len(needs_research),
                "multi_window_agreed_count": len(multi_agreed),
                "multi_window_conflicting_count": len(multi_conflicting),
                "single_window_count": len(single_window),
                "pipe_slash_alias_warning_count": len(w2_pipe_slash_alias_warnings),
                "non_term_ops_counts": {k: len(v) for k, v in sorted(non_term_ops.items())},
                "chapter_done_count": len(chapter_done_records),
                "radar_keep_count": len(radar_keep_records),
            },
            "w2_pipe_slash_alias_warnings": w2_pipe_slash_alias_warnings,
            "needs_research": needs_research,
            "multi_window_agreed": multi_agreed,
            "multi_window_conflicting": multi_conflicting,
            "single_window": single_window,
            "non_term_ops": dict(sorted(non_term_ops.items())),
            "provisional_handoff": {
                "schema_version": 1,
                "status": "PROVISIONAL_READ_ONLY_NOT_CEO_LOCK",
                "novel_id": novel_id,
                "batch_id": batch_id,
                "authority_sha256": mg_sha,
                "terms": handoff_terms,
            },
            "generated_at": cm.utc_now_iso(),
        }
        if chapter_done_records:
            out_doc["chapter_done_records"] = chapter_done_records
        if radar_keep_records:
            out_doc["radar_keep_records"] = radar_keep_records
    else:  # w4
        loci_seen: set[tuple[Any, str, str, str, str, str]] = set()
        fam_map: dict[str, dict[str, Any]] = {}
        ungrouped_ids: list[str] = []
        ungrouped_findings: list[dict[str, Any]] = []

        for idx, (logical_win, win_label, ln_no, row) in enumerate(parsed_findings, start=1):
            for fk in (
                "anchor",
                "anchor_quote",
                "before",
                "before_line",
                "after",
                "after_line",
                "reason",
                "evidence",
                "family_id",
                "blocking_level",
                "coord_mode",
            ):
                fv = row.get(fk)
                if fv is not None and not isinstance(fv, str):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "INVALID_W4_FINDING_FIELD",
                        f"W4 finding at {win_label}:{ln_no} requires string '{fk}', got {fv!r}.",
                    )
            raw_before = row.get("before") or ""
            raw_before_line = row.get("before_line") or ""
            if raw_before != "" and raw_before_line != "" and raw_before != raw_before_line:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_W4_FINDING_FIELD",
                    f"W4 finding at {win_label}:{ln_no} has conflicting 'before' and 'before_line'.",
                )
            raw_after = row.get("after") or ""
            raw_after_line = row.get("after_line") or ""
            if raw_after != "" and raw_after_line != "" and raw_after != raw_after_line:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_W4_FINDING_FIELD",
                    f"W4 finding at {win_label}:{ln_no} has conflicting 'after' and 'after_line'.",
                )
            fid = str(row.get("finding_id") or f"{win_label}#{idx}")
            ch = row.get("chapter_id")
            if ch is not None and not (cm.is_strict_int(ch) and int(ch) > 0):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_W4_FINDING_FIELD",
                    f"W4 finding at {win_label}:{ln_no} requires positive integer 'chapter_id', got {ch!r}.",
                )
            coord_mode = row.get("coord_mode") or ""
            coord_loc = str(
                row.get("anchor_ref")
                if row.get("anchor_ref") is not None
                else (
                    row.get("line")
                    if row.get("line") is not None
                    else (
                        row.get("line_num")
                        if row.get("line_num") is not None
                        else (
                            row.get("line_start")
                            if row.get("line_start") is not None
                            else (
                                row.get("paragraph")
                                if row.get("paragraph") is not None
                                else (row.get("p_index") if row.get("p_index") is not None else "")
                            )
                        )
                    )
                )
            )
            anchor = row.get("anchor") or row.get("anchor_quote") or ""
            before = raw_before or raw_before_line
            after = raw_after or raw_after_line
            loci_seen.add((ch, coord_mode, coord_loc, anchor, before, after))

            bl = row.get("blocking_level") or "UNKNOWN"
            rsn = (row.get("reason") or row.get("evidence") or "").strip()
            locus_item: dict[str, Any] = {
                "finding_id": fid,
                "window": logical_win,
                "source_file": win_label,
                "source_line": ln_no,
                "chapter_id": ch,
                "coord_mode": row.get("coord_mode"),
                "anchor": anchor,
                "before": before,
                "after": after,
                "reason": rsn,
                "blocking_level": bl,
                "action": row.get("action"),
            }
            for opt_k in ("anchor_quote", "anchor_ref", "line", "line_num", "line_start", "paragraph", "p_index", "review_mode", "source_quote"):
                if row.get(opt_k) not in (None, ""):
                    locus_item[opt_k] = row.get(opt_k)

            fam = (row.get("family_id") or "").strip()
            if not fam:
                ungrouped_ids.append(fid)
                ungrouped_findings.append(locus_item)
                continue
            fb = fam_map.setdefault(
                fam,
                {
                    "family_id": fam,
                    "count": 0,
                    "windows": set(),
                    "chapters": set(),
                    "blocking_levels": collections.Counter(),
                    "unique_reasons": [],
                    "_reason_set": set(),
                    "finding_ids": [],
                    "loci": [],
                },
            )
            fb["count"] += 1
            fb["windows"].add(logical_win)
            if isinstance(ch, int) and not isinstance(ch, bool):
                fb["chapters"].add(ch)
            fb["blocking_levels"][bl] += 1
            if rsn and rsn not in fb["_reason_set"]:
                fb["_reason_set"].add(rsn)
                fb["unique_reasons"].append(rsn)
            fb["finding_ids"].append(fid)
            fb["loci"].append(locus_item)

        families_out: list[dict[str, Any]] = []
        hint_families: list[dict[str, Any]] = []
        for fam_key in sorted(fam_map.keys(), key=lambda k: (-fam_map[k]["count"], k)):
            fb = fam_map[fam_key]
            wins_s = sorted(fb["windows"])
            chs_s = sorted(fb["chapters"])
            families_out.append(
                {
                    "family_id": fam_key,
                    "count": fb["count"],
                    "window_count": len(wins_s),
                    "windows": wins_s,
                    "chapters": chs_s,
                    "blocking_levels": dict(sorted(fb["blocking_levels"].items())),
                    "unique_reasons": fb["unique_reasons"],
                    "finding_ids": fb["finding_ids"],
                    "loci": fb["loci"],
                }
            )
            hint_families.append(
                {
                    "family_id": fam_key,
                    "count": fb["count"],
                    "window_count": len(wins_s),
                    "chapters": chs_s,
                    "sample_reasons": fb["unique_reasons"][:3],
                }
            )
        alias_clusters = _detect_family_alias_clusters(list(fam_map.keys()))

        out_doc = {
            "schema_version": 1,
            "stage": "w4",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "authority_version": live_auth_ver,
            "reader_sha256": rdr_sha,
            "pin_provenance": pin_provenance,
            "input_files": input_rel_labels,
            "covered_scope": sorted(covered_chapters),
            "task_results": task_results,
            "missing_terminal_files": missing_terminal_files,
            "summary": {
                "total_findings": len(parsed_findings),
                "distinct_loci_count": len(loci_seen),
                "family_count": len(families_out),
                "cross_window_family_count": sum(1 for f in families_out if f["window_count"] >= 2),
                "possible_family_alias_cluster_count": len(alias_clusters),
                "ungrouped_findings_count": len(ungrouped_ids),
                "chapter_done_count": len(chapter_done_records),
                "radar_keep_count": len(radar_keep_records),
            },
            "families": families_out,
            "possible_family_alias_clusters": alias_clusters,
            "ungrouped_finding_ids": ungrouped_ids,
            "ungrouped_findings": ungrouped_findings,
            "chapter_done_records": chapter_done_records,
            "radar_keep_records": radar_keep_records,
            "wave_hints_handoff": {
                "schema_version": 1,
                "status": "PROVISIONAL_NON_BLIND_HINTS_NOT_VERDICT",
                "forbidden_in_blind_review": True,
                "novel_id": novel_id,
                "batch_id": batch_id,
                "authority_version": live_auth_ver,
                "reader_sha256": rdr_sha,
                "families": hint_families,
                "possible_family_alias_clusters": alias_clusters,
            },
            "generated_at": cm.utc_now_iso(),
        }

    # Validate tool_obligations on any TASK_RESULT row declaring tool obligation fields (fail-closed!)
    # Enforce 4-link egress trust-chain: USER_PREFERENCES consent -> authoritative binding -> verified local files -> verified connector receipts.
    tool_obligations_checked = 0
    _tool_keys = ("selected_tools", "tool_omission_rationale", "tool_receipts")
    if any(any(k in tr for k in _tool_keys) for tr in task_results):
        from workflow.helpers import tool_obligations as _to  # noqa: PLC0415

        prefs = cm.load_user_preferences(workspace)
        consent_tools: set[str] = set()
        denied_tools: set[str] = set()
        td_map = prefs.get("tool_decisions") or {}
        if isinstance(td_map, dict):
            for raw_tid, entry in td_map.items():
                ntid = _to._try_normalize_tool_id(raw_tid)
                if not ntid or not isinstance(entry, dict):
                    continue
                dec = str(entry.get("decision") or "").strip().lower()
                if dec == "allow":
                    consent_tools.add(ntid)
                elif dec == "project_only" and str(entry.get("scope_id") or "").strip().casefold() == novel_id.casefold():
                    consent_tools.add(ntid)
                elif dec in {"global_never", "defer"}:
                    denied_tools.add(ntid)
        if prefs.get("external_ai_assist") is True:
            for raw_et in prefs.get("external_ai_tools") or []:
                ntid = _to._try_normalize_tool_id(raw_et)
                if ntid and ntid not in denied_tools:
                    consent_tools.add(ntid)

        egress_approved_tools: set[str] = set()
        egress_approved_refs: dict[str, set[str]] = {}
        verified_connector_receipts: dict[str, str] = {}

        binding_paths: list[Path] = []
        raw_eb = getattr(args, "egress_binding", None)
        if raw_eb:
            binding_paths.append(cm.check_input_path(raw_eb, workspace, novel_id=novel_id))
        else:
            for cand_eb in (batch_dir / "staging" / "egress_bindings.json", novel_dir / "staging" / "egress_bindings.json"):
                if cand_eb.is_file() and not cand_eb.is_symlink():
                    cm.assert_no_junction_escape(cand_eb, workspace)
                    binding_paths.append(cand_eb)

        for bp in binding_paths:
            bdoc = cm.read_json_file(bp)
            if not isinstance(bdoc, dict):
                raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_EGRESS_BINDING", f"Egress binding must be a JSON object: {bp}")
            if bdoc.get("novel_id") and str(bdoc["novel_id"]).casefold() != novel_id.casefold():
                raise cm.NWUError(cm.EXIT_CONFLICT, "EGRESS_BINDING_MISMATCH", f"Egress binding novel_id mismatch: {bp}")
            if bdoc.get("batch_id") and str(bdoc["batch_id"]).casefold() != batch_id.casefold():
                raise cm.NWUError(cm.EXIT_CONFLICT, "EGRESS_BINDING_MISMATCH", f"Egress binding batch_id mismatch: {bp}")
            raw_bindings = bdoc.get("bindings") if isinstance(bdoc.get("bindings"), list) else []
            for b_item in raw_bindings:
                if not isinstance(b_item, dict):
                    continue
                btid = _to._try_normalize_tool_id(b_item.get("tool_id"))
                bref = str(b_item.get("consent_ref") or "").strip()
                if not btid or not bref or btid not in consent_tools or btid in denied_tools:
                    continue
                egress_approved_tools.add(btid)
                egress_approved_refs.setdefault(btid, set()).add(bref)
                raw_crecs = b_item.get("verified_connector_receipts") or {}
                if isinstance(raw_crecs, dict):
                    for loc, csha in raw_crecs.items():
                        loc_s = str(loc or "").strip()
                        csha_s = str(csha or "").strip().lower()
                        if not loc_s or not cm.HEX64_RE.fullmatch(csha_s):
                            continue
                        # If locator points to a local file, verify its actual SHA on disk before trusting
                        local_ws_ok, _ = _to._verify_local_artifact_sha(workspace, loc_s, csha_s)
                        local_bd_ok, _ = _to._verify_local_artifact_sha(batch_dir, loc_s, csha_s)
                        if local_ws_ok or local_bd_ok:
                            verified_connector_receipts[loc_s] = csha_s
                        elif "/" not in loc_s and "\\" not in loc_s and not loc_s.endswith((".json", ".jsonl", ".txt", ".md")):
                            # Non-file opaque connector handle (e.g. 'nb1:src1') explicitly bound in authoritative egress binding
                            verified_connector_receipts[loc_s] = csha_s

        def _verify_staging_artifact(locator: str, expected_sha: str, _rec: dict[str, Any]) -> tuple[bool, str | None]:
            if locator in verified_connector_receipts:
                if verified_connector_receipts[locator] == expected_sha.lower():
                    return True, None
                return False, f"verified connector receipt sha256 mismatch for {locator!r}"
            ok_ws, err_ws = _to._verify_local_artifact_sha(workspace, locator, expected_sha)
            if ok_ws:
                return True, None
            ok_bd, err_bd = _to._verify_local_artifact_sha(batch_dir, locator, expected_sha)
            if ok_bd:
                return True, None
            return False, err_ws or err_bd

        for tr in task_results:
            if not any(k in tr for k in _tool_keys):
                continue
            for k in _tool_keys:
                if k in tr and tr[k] is not None and not isinstance(tr[k], list):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "INVALID_TOOL_OBLIGATIONS",
                        f"TASK_RESULT in {tr['file']}:{tr['source_line']} has non-list {k}.",
                    )
            sel = tr.get("selected_tools") or []
            om = tr.get("tool_omission_rationale") or []
            rec = tr.get("tool_receipts") or []
            if not (sel or om or rec):
                continue
            tool_obligations_checked += 1
            to_res = _to.validate_tool_obligations(
                selected_tools=sel,
                tool_omission_rationale=om,
                tool_receipts=rec,
                workspace_root=workspace,
                artifact_verifier=_verify_staging_artifact,
                verified_connector_receipts=verified_connector_receipts,
                egress_approved_tools=egress_approved_tools,
                egress_approved_refs=egress_approved_refs,
                require_verified_artifacts=True,
                require_verified_egress=True,
            )
            if not to_res["ok"]:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "INVALID_TOOL_OBLIGATIONS",
                    f"TASK_RESULT tool_obligations failed in {tr['file']}:{tr['source_line']}: {'; '.join(to_res['errors'])}",
                    {"errors": to_res["errors"]},
                )

    def _verify_live_pins() -> tuple[int, str | None, str | None]:
        lv = cm.get_live_authority_version(novel_dir)
        ms = cm.sha256_file(novel_dir / "MASTER_GLOSSARY.json") if (novel_dir / "MASTER_GLOSSARY.json").is_file() else None
        rp = batch_dir / "Reader_CURRENT.txt"
        rs = cm.sha256_file(rp) if rp.is_file() else None
        if len(observed_auth_versions) > 1 or (observed_auth_versions and next(iter(observed_auth_versions)) != int(lv)):
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "STAGING_AUTHORITY_STALE",
                f"Staging input authority_version pin(s) {sorted(observed_auth_versions)} conflict with live {lv}.",
            )
        if len(observed_auth_shas) > 1 or (observed_auth_shas and next(iter(observed_auth_shas)) != ms):
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "STAGING_AUTHORITY_STALE",
                "Staging input authority_sha256 pin(s) conflict with live MASTER_GLOSSARY.json.",
            )
        if stage in {"w4", "w4-qa"} and (len(observed_reader_shas) > 1 or (observed_reader_shas and next(iter(observed_reader_shas)) != rs)):
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "STAGING_READER_STALE",
                "Staging input reader_sha256 pin(s) conflict with live Reader_CURRENT.txt.",
            )
        return lv, ms, rs

    if check_only:
        if missing_terminal_files:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "MISSING_TASK_RESULT",
                f"Staging input(s) missing terminal TASK_RESULT row: {missing_terminal_files}",
                {"missing_terminal_files": missing_terminal_files},
            )
        live_auth_ver, mg_sha, rdr_sha = _verify_live_pins()
        live_active_after = set(cm.load_batch_state(workspace, batch_dir)["active_chapters"])
        out_of_active_after = sorted(ch for ch in covered_chapters if ch not in live_active_after)
        if out_of_active_after:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "INVALID_COVERED_SCOPE",
                f"Staging inputs reference chapters outside live active_chapters: {out_of_active_after}",
                {"outside_active_chapters": out_of_active_after},
            )
        return {
            "status": "OK",
            "operation": "batch.reduce-staging",
            "check_only": True,
            "verification_level": "SCHEMA_AND_STRUCTURAL_ONLY_NOT_SEMANTIC_PASS",
            "stage": stage,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "authority_version": live_auth_ver,
            "pin_provenance": pin_provenance,
            "unpinned_inputs": unpinned_inputs,
            "input_files": input_rel_labels,
            "input_sha256s": input_sha256s,
            "covered_scope": out_doc["covered_scope"],
            "covered_scope_count": len(out_doc["covered_scope"]),
            "findings_count": len(parsed_findings),
            "chapter_done_count": len(chapter_done_records),
            "radar_keep_count": len(radar_keep_records),
            "task_result_count": len(task_results),
            "missing_terminal_files": missing_terminal_files,
            "tool_obligations_checked": tool_obligations_checked,
            "summary": out_doc["summary"],
        }

    assert out_path is not None
    with cm.novel_commit_lock(novel_dir):
        _assert_dir_not_blind_or_corrupt_manifest(out_path.parent, staging_root, "reduce-staging")
        live_auth_ver, mg_sha, rdr_sha = _verify_live_pins()
        out_doc["authority_version"] = live_auth_ver
        out_doc["unpinned_inputs"] = unpinned_inputs
        if stage == "w2":
            out_doc["authority_sha256"] = mg_sha
            out_doc["provisional_handoff"]["authority_sha256"] = mg_sha
        else:
            out_doc["reader_sha256"] = rdr_sha
            out_doc["wave_hints_handoff"]["authority_version"] = live_auth_ver
            out_doc["wave_hints_handoff"]["reader_sha256"] = rdr_sha
        out_sha = cm.atomic_write_bytes(out_path, _dump_compact_json_bytes(out_doc))
    out_rel = cm.resolve_real(out_path).relative_to(staging_real).as_posix()
    return {
        "status": "OK",
        "operation": "batch.reduce-staging",
        "stage": stage,
        "novel_id": novel_id,
        "batch_id": batch_id,
        "out": out_rel,
        "out_sha256": out_sha,
        "pin_provenance": pin_provenance,
        "summary": out_doc["summary"],
        "covered_scope": out_doc["covered_scope"],
        "missing_terminal_files": missing_terminal_files,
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

        held_behind_authority = sorted(
            ch for ch in bs_doc.get("chapters_hold", [])
            if (new_bs["chapters"].get(str(ch)) or {}).get("reviewed_authority_version", 0) < live_auth_ver
        )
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
            "held_chapters_behind_authority": held_behind_authority,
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

        as_spot = bool(getattr(args, "spot_checked", False))
        as_audited = bool(getattr(args, "audited", False))
        if as_spot:
            if not (bs_doc.get("qa_mode") == "light_mode" and bs_doc.get("review_scope") == "flagged_only"):
                raise cm.NWUError(
                    cm.EXIT_GATE_BLOCKED,
                    "SPOT_CHECKED_DISALLOWED",
                    "--spot-checked is only permitted when batch qa_mode='light_mode' and review_scope='flagged_only'",
                )
        new_bs = copy.deepcopy(bs_doc)
        new_bs["authority_version"] = max(new_bs["authority_version"], live_auth_ver)
        audited_set = {int(x) for x in (new_bs.get("audited_chapters") or []) if cm.is_strict_int(x)}
        for ch in chapters:
            ch_key = str(ch)
            entry = new_bs["chapters"][ch_key]
            if entry["state"] == "hold":
                raise cm.NWUError(cm.EXIT_CONFLICT, "CHAPTER_ON_HOLD", f"Cannot mark held chapter {ch} as reviewed")
            entry["state"] = "spot_checked" if as_spot else "verified"
            entry["input_sha256"] = args.input_sha
            entry["reviewed_authority_version"] = pinned_auth_ver
            if as_spot:
                audited_set.discard(ch)
            elif as_audited or bs_doc.get("qa_mode") == "light_mode":
                audited_set.add(ch)
        if as_spot:
            new_bs["spot_checked"] = True
        if as_spot or as_audited or bs_doc.get("qa_mode") == "light_mode":
            new_bs["audited_chapters"] = sorted(audited_set)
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
    hold_reason = str(getattr(args, "reason", None) or "").strip()
    if not hold_reason:
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "CEO_OVERRIDE_REASON_REQUIRED",
            "mark-hold requires a non-empty --reason explaining why chapters are placed on HOLD.",
        )
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)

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

        # Record any unresolved Blocking (A/B) finding IDs on held chapters automatically in the hold audit record
        explicit_fids = [
            f.strip()
            for f in str(getattr(args, "blocking_findings", None) or "").split(",")
            if f.strip()
        ]
        unresolved_blocking_ids: list[str] = list(dict.fromkeys(explicit_fids))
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
            for (_bch, bfid), rec in sorted(latest_blocking.items()):
                if not (rec.get("review_mode") == "INDEPENDENT" and rec.get("verdict") == "PASS"):
                    if bfid not in unresolved_blocking_ids:
                        unresolved_blocking_ids.append(bfid)

        now = cm.utc_now_iso()
        hold_audit = {
            "schema_version": 1,
            "ceo_approved": True,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "chapters": chapters,
            "reason": hold_reason,
            "blocking_finding_ids": unresolved_blocking_ids,
            "recorded_at": now,
        }
        r_bytes = cm.dump_json_bytes(hold_audit)
        dest_name = f"hold_C{chapters[0]}_{chapters[-1]}_{cm.sha256_bytes(r_bytes)[:8]}.json"
        dest_path = batch_dir / "deliveries" / dest_name
        hold_ref = f"deliveries/{dest_name}"
        extra_targets: list[tuple[Path, bytes | None]] = [(dest_path, r_bytes)]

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
        new_bs["updated_at"] = now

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
            "reason": hold_reason,
            "blocking_finding_ids": unresolved_blocking_ids,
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
    raw_rng = getattr(args, "range", None)
    raw_chs = getattr(args, "chapters", None)
    if bool(raw_rng) == bool(raw_chs):
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_MARK_POSTED_SCOPE", "Specify exactly one of --range or --chapters.")
    if raw_chs:
        sel_chs = cm.parse_chapter_selection(raw_chs)
        rng = {
            "start": sel_chs[0],
            "end": sel_chs[-1],
            "chapters": sel_chs,
            "canonical": f"C{sel_chs[0]}_{sel_chs[-1]}_n{len(sel_chs)}",
        }
    else:
        rng = cm.parse_chapter_range(raw_rng)
    override_posted = bool(getattr(args, "ceo_override", False) or getattr(args, "ceo_override_posted", False))
    override_reason = str(getattr(args, "reason", None) or "").strip()
    if bool(getattr(args, "ceo_override", False)) and not override_reason:
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "CEO_OVERRIDE_REASON_REQUIRED",
            "--ceo-override requires a non-empty --reason explaining explicit owner approval.",
        )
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

        # R04-01 + LIVE-03: Block mark-posted on unverified W1/W2/W3/W4 or ABANDONED batches,
        # while explicitly allowing already-CLOSED batches that passed A51 (semantic_verified=True / spot_checked=True).
        flags = bs_doc.get("lifecycle_flags") or {}
        stage_cur = str(bs_doc.get("stage", ""))
        gate_cur = str(bs_doc.get("current_gate", ""))
        ch_map_bs = bs_doc.get("chapters") or {}
        is_spot_closed = bool(stage_cur == "CLOSED" and bs_doc.get("spot_checked") is True)
        is_verified_for_post = bool(
            flags.get("release_ready") is True
            or flags.get("semantic_verified") is True
            or is_spot_closed
        )
        if stage_cur in {"W1", "W2", "W3", "W3_DIRECT", "W3_EXTERNAL"} or gate_cur == "ABANDONED":
            is_verified_for_post = False
        elif is_verified_for_post:
            if any(ch_map_bs.get(str(ch), {}).get("state") == "stale" for ch in rng["chapters"]):
                is_verified_for_post = False
            elif is_spot_closed and not (flags.get("release_ready") is True or flags.get("semantic_verified") is True):
                if not all(ch_map_bs.get(str(ch), {}).get("state") in {"verified", "spot_checked"} for ch in rng["chapters"]):
                    is_verified_for_post = False
                else:
                    try:
                        cm.check_a51_gate(workspace, novel_dir, batch_dir)
                    except cm.NWUError:
                        is_verified_for_post = False
        elif not is_verified_for_post and stage_cur in {"W4", "W5", "W6", "CLOSED"}:
            # Support W5/post-close flow (apply-reader / save-edits -> mark-reviewed -> check-a51 -> mark-posted)
            allowed_live_states = (
                {"verified", "spot_checked"}
                if (bs_doc.get("qa_mode") == "light_mode" and bs_doc.get("review_scope") == "flagged_only")
                else {"verified"}
            )
            if all(ch_map_bs.get(str(ch), {}).get("state") in allowed_live_states for ch in rng["chapters"]):
                try:
                    cm.check_a51_gate(workspace, novel_dir, batch_dir)
                    is_verified_for_post = True
                except cm.NWUError:
                    is_verified_for_post = False
        if not is_verified_for_post:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "BATCH_NOT_VERIFIED_FOR_POSTING",
                f"Cannot mark-posted on unverified/abandoned batch {batch_id!r} (stage={stage_cur!r}, gate={gate_cur!r}, semantic_verified={flags.get('semantic_verified')!r}, release_ready={flags.get('release_ready')!r}). Run integrity.py check-a51 first.",
            )

        # Verify --reader lineage: must be canonical Reader_CURRENT.txt matching reader_current_sha,
        # OR a receipt-verified file strictly inside batch exports/ whose receipt binds reader_current_sha,
        # exact (member, sha256) pair, AND matches canonical Reader_CURRENT.txt chapter bytes (blocks stray/forged drafts!).
        reader_sha = cm.sha256_bytes(reader_bytes)
        rdr_real = cm.resolve_real(reader_path)
        canonical_rc_path = batch_dir / "Reader_CURRENT.txt"
        canonical_rc = cm.resolve_real(canonical_rc_path)
        exports_root = cm.resolve_real(batch_dir / "exports")
        expected_rc_sha = bs_doc.get("reader_current_sha")
        canon_rc_bytes: bytes | None = None
        if (
            isinstance(expected_rc_sha, str)
            and bool(cm.HEX64_RE.match(expected_rc_sha))
            and canonical_rc_path.is_file()
            and not canonical_rc_path.is_symlink()
        ):
            _rc_b = cm.read_bytes_strict(canonical_rc_path)
            if cm.sha256_bytes(_rc_b) == expected_rc_sha:
                canon_rc_bytes = _rc_b
        has_pinned_rc = canon_rc_bytes is not None
        trusted_reader = False
        if has_pinned_rc and rdr_real == canonical_rc:
            if expected_rc_sha == reader_sha:
                trusted_reader = True
        elif has_pinned_rc and (batch_dir / "exports").is_dir() and cm.is_within(rdr_real, exports_root):
            candidate_receipts: list[Path] = []
            for rdir in (rdr_real.parent, exports_root):
                if rdir.is_dir() and cm.is_within(rdir, exports_root):
                    for rp in sorted(rdir.glob("*export_receipt.json")):
                        if rp.is_file() and not rp.is_symlink() and rp not in candidate_receipts:
                            candidate_receipts.append(rp)
            rdr_name_cf = rdr_real.name.casefold()
            for rp in candidate_receipts:
                try:
                    rdoc = cm.read_json_file(rp)
                except cm.NWUError:
                    continue
                if not isinstance(rdoc, dict):
                    continue
                if (
                    str(rdoc.get("novel_id", "")).casefold() != novel_id.casefold()
                    or rdoc.get("batch_id") != batch_id
                    or str(rdoc.get("edition_id", "")).casefold() != edition_id.casefold()
                ):
                    continue
                # Fail-closed: receipt MUST explicitly bind the batch's verified reader_current_sha!
                if rdoc.get("reader_current_sha") != expected_rc_sha:
                    continue
                matched_pair = False
                pair_candidates: list[tuple[str, str]] = []
                for mk, sk in (
                    ("full_reader_member", "full_reader_sha256"),
                    ("full_reader_path", "full_reader_sha256"),
                    ("hako_member", "hako_sha256"),
                    ("hako_path", "hako_sha256"),
                ):
                    mv, sv = rdoc.get(mk), rdoc.get(sk)
                    if isinstance(mv, str) and mv.strip() and isinstance(sv, str) and cm.HEX64_RE.match(sv):
                        pair_candidates.append((Path(mv.replace("\\", "/")).name.casefold(), sv))
                if isinstance(rdoc.get("full_reader_txt_sha256"), str) and cm.HEX64_RE.match(rdoc["full_reader_txt_sha256"]):
                    fr_name = Path(str(rdoc.get("full_reader_path") or rdoc.get("full_reader_member") or f"{novel_id}_{batch_id}_FULL_Reader.txt").replace("\\", "/")).name.casefold()
                    pair_candidates.append((fr_name, rdoc["full_reader_txt_sha256"]))
                for list_k in ("hako_parts", "exported_files"):
                    lv = rdoc.get(list_k)
                    if isinstance(lv, list):
                        for item in lv:
                            if isinstance(item, dict) and isinstance(item.get("sha256"), str) and cm.HEX64_RE.match(item["sha256"]):
                                nm = item.get("filename") or item.get("member") or item.get("path") or item.get("name") or ""
                                if isinstance(nm, str) and nm.strip():
                                    pair_candidates.append((Path(nm.replace("\\", "/")).name.casefold(), item["sha256"]))
                    elif isinstance(lv, dict):
                        for k_nm, item in lv.items():
                            nm_cf = Path(str(k_nm).replace("\\", "/")).name.casefold()
                            if isinstance(item, str) and cm.HEX64_RE.match(item):
                                pair_candidates.append((nm_cf, item))
                            elif isinstance(item, dict) and isinstance(item.get("sha256"), str) and cm.HEX64_RE.match(item["sha256"]):
                                nm2 = item.get("filename") or item.get("member") or item.get("path") or k_nm
                                pair_candidates.append((Path(str(nm2).replace("\\", "/")).name.casefold(), item["sha256"]))
                for cand_name, cand_sha in pair_candidates:
                    if cand_name == rdr_name_cf and cand_sha == reader_sha:
                        matched_pair = True
                        break
                if matched_pair:
                    # Anchor requested chapters directly against the already-SHA-verified canonical Reader_CURRENT.txt bytes (single read under lock)
                    assert canon_rc_bytes is not None
                    canon_slices = {s.chapter_num: s for s in cm.parse_chapters_from_bytes(canon_rc_bytes, profile, mode="reader")}
                    rdr_slices_chk = {s.chapter_num: s for s in cm.parse_chapters_from_bytes(reader_bytes, profile, mode="reader")}
                    if all(ch in canon_slices and ch in rdr_slices_chk and rdr_slices_chk[ch].sha256 == canon_slices[ch].sha256 for ch in rng["chapters"]):
                        trusted_reader = True
                        break
        if not trusted_reader:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "UNTRUSTED_POST_READER",
                f"--reader {args.reader!r} must be Reader_CURRENT.txt matching verified reader_current_sha or a receipt-verified file inside batches/{batch_id}/exports/ whose chapters match canonical Reader_CURRENT.txt.",
            )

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
                        if str(row.get("posted_reader_relpath") or "").strip() != posted_rel:
                            row["posted_reader_relpath"] = posted_rel
                            updated_chapters.append(
                                {
                                    "chapter": ch,
                                    "action": "relpath_refreshed",
                                    "chapter_byte_sha256": new_sha,
                                    "posted_reader_relpath": posted_rel,
                                }
                            )
                        else:
                            noop_chapters.append(ch)
                        posted_set.add(ch)
                        continue
                    # Differing SHA on already-POSTED chapter -> conflict unless direct --ceo-override --reason
                    direct_ok = bool(override_posted and override_reason)
                    if not direct_ok:
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "POSTED_SHA_CONFLICT",
                            f"Chapter ({edition_id}, {ch}) is already POSTED with SHA {row['chapter_byte_sha256']}, differs from {new_sha}; pass --ceo-override --reason \"...\" to republish.",
                        )
                    archived_priors.append(
                        {
                            "edition_id": edition_id,
                            "canonical_chapter": ch,
                            "prior_sha256": row["chapter_byte_sha256"],
                            "prior_relpath": row["posted_reader_relpath"],
                            "new_sha256": new_sha,
                            "new_relpath": posted_rel,
                            "ceo_override_reason": override_reason,
                            "archived_at": cm.utc_now_iso(),
                        }
                    )
                row["posted"] = "true"
                row["edition_id"] = edition_id
                row["posted_reader_relpath"] = posted_rel
                row["chapter_byte_sha256"] = new_sha
                if row.get("status") == "ADOPTED_EXTERNAL_POSTED":
                    row["status"] = "NORMAL"
                    cur_notes = str(row.get("notes") or "").strip()
                    if "adopted_external:" not in cur_notes:
                        row["notes"] = f"adopted_external:promoted_local_mark_posted;{cur_notes}".rstrip(";")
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
        prof["primary_genre"] = cm.validate_genre_slug(str(primary_genre).strip(), "--primary-genre")
    raw_mixins = getattr(args, "secondary_mixins", None) or []
    if raw_mixins:
        prof["secondary_mixins"] = [cm.validate_genre_slug(str(m).strip(), "--secondary-mixin") for m in raw_mixins]
    default_w3_lane = getattr(args, "default_w3_lane", None)
    default_w3_adapter = getattr(args, "default_w3_adapter", None)
    if default_w3_adapter is not None:
        ad_str = str(default_w3_adapter).strip()
        if default_w3_lane == "agent_direct" and ad_str != "agent_direct":
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_W3_ADAPTER", "default_w3_lane='agent_direct' requires default_w3_adapter='agent_direct'")
        if default_w3_lane in {"external_tbl", "external_adapter"} and ad_str == "agent_direct":
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_W3_ADAPTER", f"default_w3_lane={default_w3_lane!r} cannot use default_w3_adapter='agent_direct'")
        prof["default_w3_adapter"] = ad_str
        if default_w3_lane is None:
            default_w3_lane = "agent_direct" if ad_str == "agent_direct" else ("external_tbl" if ad_str == "tbl" else "external_adapter")
    if default_w3_lane is not None:
        lane_str = str(default_w3_lane).strip()
        prof["default_w3_lane"] = lane_str
        if "default_w3_adapter" not in prof:
            prof["default_w3_adapter"] = "agent_direct" if lane_str == "agent_direct" else "tbl"

    pin_primary = bool(getattr(args, "pin_primary_source", False))
    pin_source_arg = getattr(args, "primary_source_file", None)
    if pin_primary:
        if not pin_source_arg:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "PRIMARY_SOURCE_FILE_REQUIRED",
                "--pin-primary-source requires --primary-source-file <path> pointing to a real source file.",
            )
        pin_src_path = cm.check_input_path(pin_source_arg, workspace)
        if not pin_src_path.is_file():
            raise cm.NWUError(cm.EXIT_IO, "PRIMARY_SOURCE_NOT_FOUND", f"Primary source file not found: {pin_src_path}")
        src_bytes = cm.read_bytes_strict(pin_src_path)
        if not src_bytes.strip():
            raise cm.NWUError(cm.EXIT_USAGE, "PRIMARY_SOURCE_EMPTY", f"Primary source file is empty: {pin_src_path}")
        pin_sha = cm.sha256_bytes(src_bytes)
        prof["source_authority_state"] = "PINNED_PRIMARY"
        prim_ed_id = str(prof.get("primary_edition_id") or "")
        pinned_prov_str = f"init_novel_pin:{pin_src_path.name}:{len(src_bytes)}B:{cm.utc_now_iso()}"
        for ed in prof.get("editions", []):
            if str(ed.get("edition_id") or "").casefold() == prim_ed_id.casefold():
                ed["status"] = "PRIMARY"
                ed["source_sha256"] = pin_sha
                ed["pinned_provenance"] = pinned_prov_str
                break

    seeded_from, snapshot_files, snapshot_sha = cm.build_preset_snapshot_payload(
        workspace,
        prof.get("primary_genre"),
        list(prof.get("secondary_mixins") or []),
        baseline_mode="init_seeded",
    )
    prof["preset_snapshot_sha256"] = snapshot_sha
    prof["effective_config"] = {
        "seeded_from": seeded_from,
        "zh_hygiene_max_line_chars": cm.ZH_HYGIENE_MAX_LINE_CHARS,
        "dialogue_openers": list(cm.ZH_DIALOGUE_OPENERS),
    }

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
                    if fname == "CANON_STYLE.md":
                        canon_seed = cm.read_utf8_strict(src_f)
                        extra_preset_rules = _extract_seeded_preset_canon_rules(snapshot_files)
                        if extra_preset_rules:
                            canon_seed = canon_seed.rstrip() + "\n" + extra_preset_rules
                        cm.atomic_write_bytes(stage_dir / fname, canon_seed.encode("utf-8"), verify_readback=True)
                    else:
                        shutil.copy2(src_f, stage_dir / fname)
        cm.atomic_write_json(stage_dir / "NOVEL_PROFILE.json", prof)
        cm.atomic_write_json(stage_dir / "ACTIVE_BATCHES.json", ab_doc)
        cm.atomic_write_json(stage_dir / "MASTER_GLOSSARY.json", mg_doc)
        for rel_sub in ("SOURCE/ORIGINAL", "SOURCE/WITNESSES", "SOURCE/CORRECTED", "batches", "staging"):
            (stage_dir / rel_sub).mkdir(parents=True, exist_ok=True)
        snap_stage_root = stage_dir / "staging" / "seeded_preset_snapshot"
        snap_stage_root.mkdir(parents=True, exist_ok=True)
        for srel, sbytes in snapshot_files.items():
            cm.atomic_write_bytes(snap_stage_root / srel, sbytes, verify_readback=True)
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
            with cm.NonBlockingFileLock(cm.get_os_lock_dir(workspace) / "registered_novels.lock"):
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

    with contextlib.suppress(Exception):
        cm.check_offline_update_reminder(workspace, seed_only=True)

    return {
        "status": "OK",
        "operation": "batch.init-novel",
        "triage": "NEW_NOVEL",
        "novel_id": novel_id,
        "novel_dir": str(target_dir),
        "display_title": prof["display_title"],
        "primary_genre": prof.get("primary_genre"),
        "secondary_mixins": prof.get("secondary_mixins", []),
        "default_w3_lane": prof.get("default_w3_lane"),
        "preset_snapshot_sha256": snapshot_sha,
        "preset_origin": seeded_from["preset_origin"],
        "post_w4_mode": prof["post_w4_mode"],
        "export_profile": prof["export_profile"],
    }


# ---------------------------------------------------------------------------
# Subcommand: init-preset-snapshot (One-Time Legacy Baseline Capture, S1-Q3)
# ---------------------------------------------------------------------------

def cmd_init_preset_snapshot(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Capture one-time reproducible preset snapshot baseline for legacy pre-v1.1.0 novels (0 mutation to locked files)."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    novel_dir = cm.get_novel_dir(workspace, novel_id)

    with cm.novel_commit_lock(novel_dir) as recovered:
        ab_doc = cm.load_active_batches(workspace, novel_dir)
        if ab_doc.get("active_batches"):
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "ACTIVE_BATCHES_NOT_EMPTY",
                "Cannot capture legacy preset snapshot baseline while ACTIVE_BATCHES.json is non-empty",
                {"active_batch_ids": [s.get("batch_id") for s in ab_doc.get("active_batches", [])]},
            )
        snap_dir = novel_dir / "staging" / "seeded_preset_snapshot"
        if (snap_dir / "snapshot_manifest.json").exists():
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "PRESET_SNAPSHOT_ALREADY_EXISTS",
                f"Preset snapshot baseline already exists for {novel_id!r}; use guarded_patch.py commit-deltas --stage-context preset-refresh",
            )

        prof = copy.deepcopy(cm.load_novel_profile(workspace, novel_dir))
        if getattr(args, "primary_genre", None):
            prof["primary_genre"] = cm.validate_genre_slug(str(args.primary_genre).strip(), "--primary-genre")
        if getattr(args, "secondary_mixins", None):
            prof["secondary_mixins"] = [
                cm.validate_genre_slug(str(m).strip(), "--secondary-mixin")
                for m in (args.secondary_mixins or [])
            ]

        seeded_from, snapshot_files, snapshot_sha = cm.build_preset_snapshot_payload(
            workspace,
            prof.get("primary_genre"),
            list(prof.get("secondary_mixins") or []),
            baseline_mode="legacy_adopted_baseline",
        )
        eff = copy.deepcopy(prof.get("effective_config") or {})
        eff["seeded_from"] = seeded_from
        eff.setdefault("zh_hygiene_max_line_chars", cm.ZH_HYGIENE_MAX_LINE_CHARS)
        eff.setdefault("dialogue_openers", list(cm.ZH_DIALOGUE_OPENERS))
        prof["effective_config"] = eff
        prof["preset_snapshot_sha256"] = snapshot_sha

        prof_schema = vs.load_schema(cm.schemas_dir(workspace), "NOVEL_PROFILE.schema.json")
        errs = vs.validate_json_schema(prof, prof_schema) + vs.validate_novel_profile_invariants(prof)
        if errs:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_NOVEL_PROFILE", f"Updated NOVEL_PROFILE.json invalid: {errs[0]}", {"errors": errs})

        targets: list[tuple[Path, bytes | None]] = [
            (novel_dir / "NOVEL_PROFILE.json", cm.dump_json_bytes(prof)),
        ]
        for srel, sbytes in sorted(snapshot_files.items()):
            tpath = cm.check_output_path(
                snap_dir / srel,
                novel_dir / "staging",
                workspace,
                novel_id=novel_id,
            )
            targets.append((tpath, sbytes))

        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            novel_dir / "history",
            operation="batch.init-preset-snapshot",
            created_dirs=["staging/seeded_preset_snapshot"],
            targets=targets,
        )
        return {
            "status": "OK",
            "operation": "batch.init-preset-snapshot",
            "novel_id": novel_id,
            "baseline_mode": "legacy_adopted_baseline",
            "primary_genre": prof.get("primary_genre"),
            "secondary_mixins": prof.get("secondary_mixins", []),
            "preset_origin": seeded_from["preset_origin"],
            "preset_snapshot_sha256": snapshot_sha,
            "snapshot_files": sorted(snapshot_files.keys()),
            "recovered_intents": recovered,
            "transaction": tx,
        }


# ---------------------------------------------------------------------------
# Subcommand: switch-w3-lane (Pre-RAW0 Lane A <-> Lane B Switch, Astra P1-1/P1-2)
# ---------------------------------------------------------------------------

def cmd_switch_w3_lane(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Switch batch between external_tbl (Lane A) and agent_direct (Lane B) strictly before RAW0 bind."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    target_lane = str(args.lane)
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)

    with cm.novel_commit_lock(novel_dir) as recovered:
        _require_batch_dir_inside_lock(batch_dir)
        ab_doc = cm.load_active_batches(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        if (
            bs_doc.get("stage") == "CLOSED"
            or bs_doc.get("current_gate") in {"CLOSED", "ABANDONED"}
            or _find_active_slot(ab_doc, batch_id)[0] is None
        ):
            raise cm.NWUError(cm.EXIT_CONFLICT, "BATCH_NOT_ACTIVE", f"Batch {batch_id} is not active")

        # Hard lock BOTH lanes as soon as raw0_sha != None OR RAW0.txt exists (including legacy v1.0.4 batches!)
        if bs_doc.get("raw0_sha") is not None or (batch_dir / "RAW0.txt").is_file():
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "W3_LANE_LOCKED_AFTER_RAW0",
                f"Cannot switch W3 lane on batch {batch_id}: RAW0 is already bound (raw0_sha={bs_doc.get('raw0_sha')})",
                {"raw0_sha": bs_doc.get("raw0_sha"), "raw0_origin": bs_doc.get("raw0_origin")},
            )

        prev_lane = bs_doc.get("w3_lane")
        prev_adapter = bs_doc.get("w3_adapter") or ("agent_direct" if prev_lane == "agent_direct" else "tbl")
        req_adapter = getattr(args, "adapter", None)
        if target_lane == "agent_direct":
            if req_adapter is not None and str(req_adapter) != "agent_direct":
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_W3_ADAPTER", "agent_direct lane requires --adapter agent_direct (or omit --adapter)")
            target_adapter = "agent_direct"
        else:
            if req_adapter is not None:
                target_adapter = str(req_adapter)
                if target_adapter == "agent_direct":
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_W3_ADAPTER", f"{target_lane!r} lane cannot use --adapter agent_direct")
            elif target_lane == "external_tbl":
                target_adapter = "tbl"
            else:
                prof_doc = cm.load_novel_profile(workspace, novel_dir)
                prof_ad = prof_doc.get("default_w3_adapter")
                target_adapter = str(prof_ad) if isinstance(prof_ad, str) and prof_ad != "agent_direct" else "tbl"

        prev_gen = int(bs_doc.get("w3_lane_generation") or 0)
        if prev_lane == target_lane and prev_adapter == target_adapter:
            return {
                "status": "NOOP",
                "operation": "batch.switch-w3-lane",
                "novel_id": novel_id,
                "batch_id": batch_id,
                "previous_lane": prev_lane,
                "w3_lane": target_lane,
                "previous_adapter": prev_adapter,
                "w3_adapter": target_adapter,
                "previous_generation": prev_gen,
                "w3_lane_generation": prev_gen,
                "stage": bs_doc.get("stage"),
                "message": f"Batch {batch_id} is already on w3_lane={target_lane!r} (w3_adapter={target_adapter!r}); preserving live W3 state",
                "recovered_intents": recovered,
            }
        new_gen = prev_gen + 1
        now = cm.utc_now_iso()

        new_bs = copy.deepcopy(bs_doc)
        new_bs["w3_lane"] = target_lane
        new_bs["w3_adapter"] = target_adapter
        new_bs["w3_lane_generation"] = new_gen
        new_bs["w3_chunks"] = []
        new_bs["w3_merged_raw0_sha"] = None
        new_bs["w3_merged_chunks_fingerprint"] = None
        new_bs.setdefault("raw0_origin", None)
        new_bs.setdefault("w3_translator_sessions", [])
        new_bs.setdefault("w3_contamination_flag", "CLEAN")

        legacy_tbl_pair = {prev_adapter, target_adapter}.issubset({"tbl", "agent_direct"}) and (
            (batch_dir / "BATCH_GLOSSARY.json").is_file() and (batch_dir / "STYLE.yaml").is_file()
        )
        delivery_invalidated = False
        if prev_adapter != target_adapter and not legacy_tbl_pair:
            if (
                new_bs.get("delivery_id") is not None
                or new_bs.get("batch_glossary_sha") is not None
                or new_bs.get("style_projection_sha") is not None
                or new_bs.get("lifecycle_flags", {}).get("batch_effective")
            ):
                new_bs["delivery_id"] = None
                new_bs["batch_glossary_sha"] = None
                new_bs["style_yaml_sha"] = None
                new_bs["style_projection_filename"] = None
                new_bs["style_projection_sha"] = None
                new_bs["lineage_proven"] = False
                lflags = dict(new_bs["lifecycle_flags"])
                lflags["batch_effective"] = False
                lflags["file_ready"] = False
                new_bs["lifecycle_flags"] = lflags
                new_bs["stage"] = "W2"
                new_bs["current_gate"] = "W2_PENDING"
                delivery_invalidated = True

        w2_ready = (not delivery_invalidated) and bool(
            new_bs.get("source_clean_sha")
            and new_bs.get("batch_glossary_sha")
            and new_bs.get("style_yaml_sha")
            and new_bs.get("lineage_proven") is True
        )
        if target_lane == "agent_direct" and w2_ready:
            new_bs["stage"] = "W3_DIRECT"
            new_bs["current_gate"] = "W3_DIRECT_READY"
        elif target_lane in {"external_tbl", "external_adapter"} and new_bs.get("stage") == "W3_DIRECT":
            new_bs["stage"] = "W2"
            new_bs["current_gate"] = "W2_DELIVERY_VERIFIED" if w2_ready else "W2_READY"

        if getattr(args, "session", None):
            new_bs["last_session_id"] = str(args.session).strip()
        new_bs["updated_at"] = now

        bs_errs = vs.validate_json_schema(new_bs, vs.load_schema(cm.schemas_dir(workspace), "BATCH_STATE.schema.json"))
        bs_errs.extend(vs.validate_batch_state_invariants(new_bs))
        if bs_errs:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_BATCH_STATE", bs_errs[0], {"errors": bs_errs})

        targets: list[tuple[Path, bytes | None]] = [
            (batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)),
        ]
        manifest_path = batch_dir / "staging" / "w3_chunks" / "W3_MANIFEST.json"
        if manifest_path.is_file():
            targets.append(
                (
                    manifest_path,
                    cm.dump_json_bytes(
                        {
                            "schema_version": 1,
                            "novel_id": novel_id,
                            "batch_id": batch_id,
                            "w3_lane": target_lane,
                            "w3_lane_generation": new_gen,
                            "chunks": [],
                            "updated_at": now,
                        }
                    ),
                )
            )

        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            batch_dir / "history",
            operation="batch.switch-w3-lane",
            batch_id=batch_id,
            targets=targets,
        )
        return {
            "status": "OK",
            "operation": "batch.switch-w3-lane",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "previous_lane": prev_lane,
            "w3_lane": target_lane,
            "previous_adapter": prev_adapter,
            "w3_adapter": target_adapter,
            "delivery_invalidated": delivery_invalidated,
            "previous_generation": prev_gen,
            "w3_lane_generation": new_gen,
            "stage": new_bs["stage"],
            "recovered_intents": recovered,
            "transaction": tx,
        }


# ---------------------------------------------------------------------------
# Subcommands: w3-next & w3-record (W3_DIRECT Lane B zh->vi Chunker, Pack Builder & 3-Layer Resume)
# ---------------------------------------------------------------------------

def _parse_newterms_tsv_bytes_readonly(raw_bytes: bytes) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    txt = raw_bytes.decode("utf-8", errors="strict")
    for idx, raw_ln in enumerate(txt.splitlines(), 1):
        ln = raw_ln.strip()
        if not ln:
            continue
        parts = [p.strip() for p in raw_ln.split("\t")]
        if len(parts) != 3:
            continue
        if idx == 1 and [p.lower() for p in parts] == ["source", "target", "category"]:
            continue
        if all(parts):
            out.append({"source": parts[0], "target": parts[1], "category": parts[2]})
    return out


def _parse_newterms_tsv_readonly(tsv_path: Path) -> list[dict[str, str]]:
    if not tsv_path.is_file() or tsv_path.is_symlink():
        return []
    return _parse_newterms_tsv_bytes_readonly(cm.read_bytes_strict(tsv_path))


def _find_prev_scene_for_batch_start(
    novel_dir: Path,
    batch_dir: Path,
    profile: dict[str, Any],
    bs_doc: dict[str, Any],
    *,
    max_chars: int = 450,
) -> tuple[str, str]:
    """Resolve cross-batch continuity tail from latest approved preceding Reader OR adopted local POSTED chapter."""
    active_chs = sorted(bs_doc.get("active_chapters") or [])
    first_ch = active_chs[0] if active_chs else int((bs_doc.get("reserved_range") or {}).get("start") or 1)
    edition_id = bs_doc.get("edition_id")

    prev_reader = _find_latest_approved_reader(
        novel_dir,
        batch_dir,
        edition_id=edition_id,
        current_range_start=first_ch,
    )
    if prev_reader is not None and prev_reader.is_file():
        prev_raw = cm.read_bytes_strict(prev_reader)
        prev_slices = cm.parse_chapters_from_bytes(prev_raw, profile, mode="reader")
        prev_bs_path = prev_reader.parent / "BATCH_STATE.json"
        prev_hold: set[int] = set()
        if not prev_bs_path.is_file():
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "INVALID_PREDECESSOR_STATE",
                f"Missing predecessor BATCH_STATE.json beside approved reader {prev_reader}",
            )
        try:
            pbs = cm.strict_json_loads(cm.read_utf8_strict(prev_bs_path))
        except (cm.NWUError, json.JSONDecodeError, ValueError) as exc:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "INVALID_PREDECESSOR_STATE",
                f"Corrupt predecessor BATCH_STATE.json at {prev_bs_path}: {exc}",
            ) from exc
        if not isinstance(pbs, dict) or not isinstance(pbs.get("chapters"), dict):
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "INVALID_PREDECESSOR_STATE",
                f"Invalid predecessor BATCH_STATE.json structure at {prev_bs_path}",
            )
        raw_ch_hold = pbs.get("chapters_hold", [])
        if not isinstance(raw_ch_hold, list) or not all(cm.is_strict_int(c) for c in raw_ch_hold):
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "INVALID_PREDECESSOR_STATE",
                f"Invalid chapters_hold list in predecessor BATCH_STATE.json at {prev_bs_path}",
            )
        prev_hold = set(raw_ch_hold) | {
            int(k) for k, v in pbs["chapters"].items()
            if k.isdigit() and isinstance(v, dict) and v.get("state") == "hold"
        }
        usable = [sl for sl in prev_slices if sl.chapter_num < first_ch and sl.chapter_num not in prev_hold and sl.body_text.strip()]
        if usable:
            tail = usable[-1].body_text.strip()[-max_chars:]
            return tail, f"previous_batch_reader:Ch{usable[-1].chapter_num}"

    # Fallback: check CHAPTER_MAP.csv for preceding POSTED chapter (including Project Adoption!)
    cm_path = novel_dir / "CHAPTER_MAP.csv"
    if cm_path.is_file():
        with contextlib.suppress(cm.NWUError, OSError):
            rows = cm.read_chapter_map(novel_dir)
            ed_cf = str(edition_id or "").casefold()
            preceding_posted = [
                (int(r["canonical_chapter"]), r)
                for r in rows
                if r["edition_id"].casefold() == ed_cf
                and r["posted"] == "true"
                and int(r["canonical_chapter"]) < first_ch
            ]
            if preceding_posted:
                preceding_posted.sort(key=lambda x: x[0])
                prev_ch_num, prow = preceding_posted[-1]
                if prow.get("status") == "ADOPTED_EXTERNAL_POSTED" or not prow.get("posted_reader_relpath"):
                    return (
                        f"(start of batch; preceding chapter {prev_ch_num} is ADOPTED_EXTERNAL_POSTED with no local reader file)",
                        f"adopted_external_fallback:Ch{prev_ch_num}",
                    )
                relp = prow["posted_reader_relpath"]
                if vs.is_safe_relative_path(relp):
                    cand_p = novel_dir / relp
                    if cand_p.exists() and not cand_p.is_symlink():
                        cand_real = cm.assert_no_junction_escape(cand_p, novel_dir)
                        if cand_real.is_file():
                            c_slices = cm.parse_chapters_from_bytes(cm.read_bytes_strict(cand_real), profile, mode="reader")
                            match_sl = next((s for s in c_slices if s.chapter_num == prev_ch_num), None)
                            if match_sl and match_sl.body_text.strip():
                                return match_sl.body_text.strip()[-max_chars:], f"adopted_local_posted:Ch{prev_ch_num}"

    return "(start of batch)", "none"


def _build_w3_static_prefix_text(
    *,
    novel_dir: Path,
    batch_dir: Path,
    style_yaml_bytes: bytes | None = None,
    source_text: str | None = None,
    is_agent_direct_brief: bool = False,
) -> tuple[str, int]:
    """Build static KV-cache prefix sections (STYLE.yaml or W3_DIRECT_BRIEF.md, pronouns, cast gender) once per batch/Work Order."""
    from workflow.adapters._base import always_inject_cast_gender_block

    raw_style = style_yaml_bytes if style_yaml_bytes is not None else cm.read_bytes_strict(batch_dir / "STYLE.yaml")
    decoded_style = raw_style.decode("utf-8", errors="strict")
    brief_mode = bool(is_agent_direct_brief or decoded_style.lstrip().startswith("# Lane B W3_DIRECT Brief"))

    canon_path = novel_dir / "CANON_STYLE.md"
    ch_bounds: tuple[int, int] | None = None
    bs_p_prefix = batch_dir / "BATCH_STATE.json"
    if bs_p_prefix.is_file():
        with contextlib.suppress(cm.NWUError, OSError, KeyError, TypeError, ValueError):
            rr = cm.read_json_file(bs_p_prefix).get("reserved_range")
            if isinstance(rr, dict) and cm.is_strict_int(rr.get("start")) and cm.is_strict_int(rr.get("end")):
                ch_bounds = (int(rr["start"]), int(rr["end"]))
    pronoun_block = cm.extract_pronoun_matrix_from_canon(cm.read_utf8_strict(canon_path), chapter_bounds=ch_bounds) if canon_path.is_file() else ""

    if brief_mode:
        # Verified agent_direct delivery brief: normalize EOL in memory only (never mutates verified delivery bytes on disk)
        style_clean = decoded_style.replace("\r\n", "\n").replace("\r", "\n").strip()
        has_embedded_cast, cast_gender_lines = _extract_embedded_cast_section(style_clean)
        if not has_embedded_cast:
            mg_doc = cm.read_json_file(novel_dir / "MASTER_GLOSSARY.json")
            cast_raw = always_inject_cast_gender_block(mg_doc.get("terms", []), source_text=source_text)
            cast_gender_lines = [ln for ln in cast_raw.splitlines() if ln.startswith("- ")]
        parts = [
            "# NWU W3_DIRECT TRANSLATION PACK (STATIC KV-CACHE PREFIX)",
            "",
            "## 1. Compiled Translation Style (W3_DIRECT_BRIEF.md)",
            style_clean,
            "",
            "## 2. Pair-Wise Pronoun & Addressing Matrix",
            pronoun_block or "(No extra pair-wise overrides beyond W3_DIRECT_BRIEF.md)",
            "",
        ]
        if not has_embedded_cast:
            parts.extend(
                [
                    "## 3. Cast Gender Block (Approved Characters Only — Branch C Excluded)",
                    "\n".join(cast_gender_lines) if cast_gender_lines else "(No explicit character genders locked yet)",
                    "",
                ]
            )
        return "\n".join(parts), len(cast_gender_lines)

    style_clean = cm.extract_clean_style_yaml_body(decoded_style)
    mg_doc = cm.read_json_file(novel_dir / "MASTER_GLOSSARY.json")
    cast_raw = always_inject_cast_gender_block(mg_doc.get("terms", []), source_text=source_text)
    cast_gender_lines = [ln for ln in cast_raw.splitlines() if ln.startswith("- ")]

    parts = [
        "# NWU W3_DIRECT TRANSLATION PACK (STATIC KV-CACHE PREFIX)",
        "",
        "## 1. Compiled Translation Style (STYLE.yaml)",
        style_clean,
        "",
        "## 2. Pair-Wise Pronoun & Addressing Matrix",
        pronoun_block or "(No extra pair-wise overrides beyond STYLE.yaml)",
        "",
        "## 3. Cast Gender Block (Approved Characters Only — Branch C Excluded)",
        "\n".join(cast_gender_lines) if cast_gender_lines else "(No explicit character genders locked yet)",
        "",
    ]
    return "\n".join(parts), len(cast_gender_lines)


def _build_w3_chunk_input_pack(
    *,
    workspace: Path,
    novel_dir: Path,
    batch_dir: Path,
    profile: dict[str, Any],
    bs_doc: dict[str, Any],
    chunks: list[dict[str, Any]],
    chunk_idx: int,
    chunk: dict[str, Any],
    source_slice_text: str,
    src_slices_by_ch: dict[int, cm.ChapterSlice],
    execution_mode: str,
    lane_generation: int,
    attempt_id: int,
    style_yaml_bytes: bytes | None = None,
    batch_glossary_bytes: bytes | None = None,
    read_src_slice_fn: Any = None,
    shared_static_prefix_ref: tuple[str, str, int] | None = None,
    work_order_id: str | None = None,
    batch_source_text: str | None = None,
    is_agent_direct_brief: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Build KV-Cache Static-Top (inline or Work-Order shared ref) + Dynamic Per-Chunk zh->vi pack."""
    if shared_static_prefix_ref is not None:
        static_rel, static_sha, cast_gender_count = shared_static_prefix_ref
        top_parts = [
            "# NWU W3_DIRECT SHARED STATIC PREFIX REFERENCE",
            f"- `work_order_id`: `{work_order_id or ''}`",
            f"- `static_prefix_relpath`: `{static_rel}`",
            f"- `static_prefix_sha256`: `{static_sha}`",
            "- Load the shared static prefix ONCE per Work Order session before processing the dynamic chunk slices below.",
            "",
        ]
    else:
        static_text, cast_gender_count = _build_w3_static_prefix_text(
            novel_dir=novel_dir,
            batch_dir=batch_dir,
            style_yaml_bytes=style_yaml_bytes,
            source_text=batch_source_text,
            is_agent_direct_brief=is_agent_direct_brief,
        )
        static_rel = None
        static_sha = None
        top_parts = [static_text]

    # === DYNAMIC PER-CHUNK TAIL ===
    if batch_glossary_bytes is not None:
        bg_doc = cm.strict_json_loads(batch_glossary_bytes.decode("utf-8", errors="strict"))
    else:
        bg_doc = cm.read_json_file(batch_dir / "BATCH_GLOSSARY.json")
    window_terms: list[tuple[int, str, dict[str, Any]]] = []
    for entry in bg_doc.get("terms", []):
        if not isinstance(entry, dict):
            continue
        src_raw = str(entry.get("source") or "")
        variants = [v.strip() for v in src_raw.split("|") if v.strip()]
        hit_lens = [len(v) for v in variants if v in source_slice_text]
        if hit_lens:
            window_terms.append((max(hit_lens), src_raw, entry))
    # Longest-match first so compound terms precede shorter substrings
    window_terms.sort(key=lambda x: (-x[0], x[1]))

    watchlist_hits = [
        w for w in (bs_doc.get("w4_watchlist") or [])
        if isinstance(w, dict) and str(w.get("term_cn") or "") in source_slice_text
    ]

    ch_set = set(chunk["chapters"])
    nk_all = cm.read_negative_keep(workspace, novel_dir)
    nk_hits = [r for r in nk_all if r["chapter_id"] in ch_set or r["scope"] in {"batch", "global"}]

    # Rolling provisional_newterms from already-validated earlier chunks in this lane_generation (containment + single-read SHA verified)
    all_provisional_terms: list[dict[str, str]] = []
    seen_prov: set[str] = set()
    prev_validated_sources: set[str] = set()
    for prev_c in chunks[:chunk_idx]:
        if prev_c.get("status") != "validated" or prev_c.get("lane_generation") != lane_generation:
            continue
        prev_validated_sources = set()
        nt_rel = prev_c.get("newterms_relpath")
        expected_nt_sha = prev_c.get("newterms_sha256")
        nt_exists = isinstance(nt_rel, str) and bool(nt_rel) and (batch_dir / nt_rel).is_file()
        if expected_nt_sha is None:
            if nt_exists:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "NEWTERMS_SHA_DRIFT",
                    f"Unvalidated newterms file appeared for validated chunk {prev_c['chunk_id']}: {nt_rel}",
                )
            continue
        if not nt_exists:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "NEWTERMS_SHA_DRIFT",
                f"Validated newterms file missing for {prev_c['chunk_id']}: {nt_rel}",
            )
        nt_p = cm.assert_no_junction_escape(batch_dir / str(nt_rel), batch_dir / "staging")
        nt_bytes = cm.read_bytes_strict(nt_p)
        if cm.sha256_bytes(nt_bytes) != expected_nt_sha:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "NEWTERMS_SHA_DRIFT",
                f"Post-validation SHA drift on newterms for {prev_c['chunk_id']} while building next pack: {nt_rel}",
            )
        for item in _parse_newterms_tsv_bytes_readonly(nt_bytes):
            prev_validated_sources.add(item["source"])
            if item["source"] not in seen_prov:
                seen_prov.add(item["source"])
                all_provisional_terms.append(item)

    # prev_scene_v2 resolution (honoring sequential, continuous_work_order, parallel_frozen + single-read SHA verification)
    seam_mode = "batch_start"
    prev_cid_pin: str | None = None
    prev_gen_pin: int | None = None
    prev_out_sha_pin: str | None = None
    prev_src_sha_pin: str | None = None
    if chunk_idx > 0:
        prev_c = chunks[chunk_idx - 1]
        prev_cid_pin = str(prev_c.get("chunk_id") or "")
        prev_gen_pin = prev_c.get("lane_generation")
        prev_src_sha_pin = prev_c.get("source_slice_sha256")
        if prev_c.get("status") == "validated" and prev_c.get("output_relpath"):
            prev_out_p = cm.assert_no_junction_escape(batch_dir / str(prev_c["output_relpath"]), batch_dir / "staging")
            if not prev_out_p.is_file():
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "CHUNK_SHA_DRIFT",
                    f"Validated prior chunk output missing while building next pack: {prev_c['output_relpath']}",
                )
            prev_out_bytes = cm.read_bytes_strict(prev_out_p)
            if cm.sha256_bytes(prev_out_bytes) != prev_c.get("output_sha256"):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "CHUNK_SHA_DRIFT",
                    f"Post-validation SHA drift on prior chunk {prev_c['chunk_id']} while building next pack",
                )
            try:
                prev_scene = prev_out_bytes.decode("utf-8", errors="strict").strip()[-450:]
            except UnicodeDecodeError as exc:
                raise cm.NWUError(cm.EXIT_IO, "INVALID_UTF8", f"Prior chunk {prev_c['chunk_id']} is not valid UTF-8: {exc}") from exc
            prev_scene_origin = f"prior_validated_chunk:{prev_c['chunk_id']}"
            seam_mode = "validated_vi_tail"
            prev_out_sha_pin = prev_c.get("output_sha256")
        elif execution_mode == "continuous_work_order" and prev_c.get("status") == "claimed" and prev_c.get("lane_generation") == lane_generation:
            prev_scene = (
                f"[CONTINUOUS_WORK_ORDER_IN_ORDER:{prev_c['chunk_id']}] "
                f"Carry forward validated Vietnamese continuity and provisional_newterms from {prev_c['chunk_id']} inside Work Order {work_order_id or ''}."
            )
            prev_scene_origin = f"continuous_work_order_in_order:{prev_c['chunk_id']}"
            seam_mode = "continuous_session_in_order"
        elif execution_mode == "parallel_frozen":
            # Frozen parallel worker: ground continuity strictly in prior chunk's SHA-verified SOURCE_CLEAN tail
            prev_src_rel = prev_c.get("source_slice_relpath")
            prev_src_sha = prev_c.get("source_slice_sha256")
            prev_src_txt = None
            if isinstance(prev_src_rel, str):
                if read_src_slice_fn is not None:
                    prev_src_txt = read_src_slice_fn(prev_src_rel, prev_src_sha)
                else:
                    ps_p = cm.assert_no_junction_escape(batch_dir / prev_src_rel, batch_dir / "staging")
                    ps_bytes = cm.read_bytes_strict(ps_p)
                    if not isinstance(prev_src_sha, str) or cm.sha256_bytes(ps_bytes) != prev_src_sha:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "CHUNK_SOURCE_SLICE_DRIFT", f"Prior source slice {prev_src_rel} drifted on disk")
                    prev_src_txt = ps_bytes.decode("utf-8", errors="strict")
            if prev_src_txt:
                prev_src_tail = prev_src_txt.strip()[-400:]
                prev_scene = f"[FROZEN_PARALLEL_SOURCE_TAIL]\n{prev_src_tail}"
                prev_scene_origin = f"parallel_frozen_source_tail:{prev_c['chunk_id']}"
            else:
                prev_scene = "(parallel_frozen: no prior source slice)"
                prev_scene_origin = "parallel_frozen_none"
            seam_mode = "parallel_frozen_source_tail"
        else:
            prev_scene = "(prior chunk not yet validated)"
            prev_scene_origin = "unvalidated_prior"
            seam_mode = "unvalidated_prior"
    else:
        prev_scene, prev_scene_origin = _find_prev_scene_for_batch_start(novel_dir, batch_dir, profile, bs_doc)

    if seam_mode in {"validated_vi_tail", "continuous_session_in_order"}:
        prov_digest, prov_up_to, prov_cnt = cm.compute_provisional_newterms_digest(chunks, chunk_idx, lane_generation)
    else:
        prov_digest, prov_up_to, prov_cnt = None, None, 0

    continuity_pin = {
        "seam_mode": seam_mode,
        "w4_seam_check_required": seam_mode == "parallel_frozen_source_tail",
        "work_order_id": work_order_id,
        "prev_chunk_id": prev_cid_pin,
        "prev_chunk_lane_generation": prev_gen_pin,
        "prev_chunk_output_sha256": prev_out_sha_pin,
        "prev_source_slice_sha256": prev_src_sha_pin,
        "provisional_newterms_digest_sha256": prov_digest,
        "provisional_newterms_pinned_up_to": prov_up_to,
        "provisional_newterms_count": prov_cnt,
    }

    # next_head resolution (strictly by next sub-chunk OR next actual active_chapters entry — F3 fix!)
    next_head = "(end of batch)"
    next_head_origin = "end_of_batch"
    if (
        chunk_idx + 1 < len(chunks)
        and chunks[chunk_idx + 1].get("is_subchunk")
        and chunks[chunk_idx + 1].get("chapters") == chunk["chapters"]
    ):
        nxt_rel = chunks[chunk_idx + 1].get("source_slice_relpath")
        nxt_sha = chunks[chunk_idx + 1].get("source_slice_sha256")
        nxt_txt = None
        if isinstance(nxt_rel, str):
            if read_src_slice_fn is not None:
                nxt_txt = read_src_slice_fn(nxt_rel, nxt_sha)
            else:
                ns_p = cm.assert_no_junction_escape(batch_dir / nxt_rel, batch_dir / "staging")
                ns_bytes = cm.read_bytes_strict(ns_p)
                if not isinstance(nxt_sha, str) or cm.sha256_bytes(ns_bytes) != nxt_sha:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "CHUNK_SOURCE_SLICE_DRIFT", f"Next subchunk source slice {nxt_rel} drifted on disk")
                nxt_txt = ns_bytes.decode("utf-8", errors="strict")
        if nxt_txt:
            next_head = nxt_txt.strip()[:250]
            next_head_origin = f"next_subchunk:{chunks[chunk_idx + 1]['chunk_id']}"
    else:
        active_sorted = sorted(bs_doc["active_chapters"])
        max_ch = max(chunk["chapters"])
        later = [c for c in active_sorted if c > max_ch]
        if later:
            nxt_ch = later[0]
            nxt_sl = src_slices_by_ch.get(nxt_ch)
            if nxt_sl is not None:
                next_head = (nxt_sl.heading_line + "\n" + nxt_sl.body_text.strip())[:250]
                next_head_origin = f"next_active_chapter:Ch{nxt_ch}"

    # Render KV-Cache Static-Top Pack (inline or Work-Order shared static prefix ref)
    parts: list[str] = top_parts + [
        "---",
        f"# DYNAMIC CHUNK CONTEXT — {chunk['chunk_id']} (lane_gen={lane_generation}, attempt={attempt_id}, mode={execution_mode})",
        "",
        f"## 4. Window Glossary (Longest-Match First: {len(window_terms)} terms)",
    ]
    if window_terms:
        for _, _, entry in window_terms:
            g_tag = f" [gender={entry['gender']}]" if entry.get("gender") else ""
            parts.append(f"- `{entry['source']}` -> **{entry['target']}** ({entry['category']}{g_tag})")
    else:
        parts.append("(No batch glossary hits in this chunk)")

    parts.append("")
    parts.append(f"## 5. Polysemy Watchlist (Branch B/C: {len(watchlist_hits)} alerts)")
    if watchlist_hits:
        for w in watchlist_hits:
            parts.append(
                f"- [{w['branch']}] `{w['term_cn']}` -> proper: **{w['expected_target']}** | ordinary sense: {w['ordinary_senses_note']}"
            )
    else:
        parts.append("(None in this chunk)")

    parts.append("")
    parts.append(f"## 6. NEGATIVE_KEEP Guards ({len(nk_hits)} spans)")
    if nk_hits:
        for nk in nk_hits:
            parts.append(f"- Ch.{nk['chapter_id']} [{nk['type']}]: keep `{nk['source_exact']}` ({nk['reason']})")
    else:
        parts.append("(None)")

    # Filter rendered provisional_newterms to active source + next_head OR immediately preceding validated chunk (seam continuity)
    prov_match_haystack = source_slice_text + "\n" + (next_head if next_head != "(end of batch)" else "")
    provisional_terms = [
        pt for pt in all_provisional_terms
        if (pt["source"] in prov_match_haystack) or (pt["source"] in prev_validated_sources)
    ]

    parts.append("")
    parts.append(f"## 7. Rolling Provisional New Terms (Read-Only Advisory, Subordinate to Glossary: {len(provisional_terms)}/{len(all_provisional_terms)})")
    if provisional_terms:
        for pt in provisional_terms:
            parts.append(f"- `{pt['source']}` -> {pt['target']} ({pt['category']})")
    else:
        parts.append("(None yet)")

    parts.append("")
    parts.append(f"## 8. Preceding Context (`prev_scene_v2`, origin={prev_scene_origin})")
    parts.append(prev_scene)
    parts.append("")
    parts.append(f"## 9. Following Lookahead (`next_head`, origin={next_head_origin})")
    parts.append(next_head)
    parts.append("")
    parts.append("## 10. Output & Receipt Contract")
    parts.append(f"- `chunk_id`: `{chunk['chunk_id']}` | `chapters`: `{chunk['chapters']}` | `is_subchunk`: `{bool(chunk.get('is_subchunk'))}` (index `{chunk.get('subchunk_index')}` / `{chunk.get('subchunk_total')}`)")
    if chunk.get("is_subchunk") and int(chunk.get("subchunk_index") or 0) > 0:
        parts.append("- **CONTINUATION SUB-CHUNK RULE:** Do NOT repeat `Chương X` heading; output Vietnamese prose body paragraphs only.")
    else:
        parts.append("- **HEADING RULE:** Emit exact `Chương <n>: <Tiêu đề>` for each chapter in this chunk.")
    parts.append(f"- Write translation UTF-8 to: `{chunk['output_relpath']}`")
    parts.append(f"- Optional new proper nouns TSV (3 cols `source\\ttarget\\tcategory`) to: `{chunk['newterms_relpath']}`")
    parts.append(f"- Attempt-scoped TASK_RESULT JSON to: `{chunk['task_result_relpath']}`")
    parts.append(f"- `continuity_pin`: `{json.dumps(continuity_pin, ensure_ascii=False, sort_keys=True, separators=(',', ':'))}`")
    parts.append("")
    parts.append("<TRANSLATE_THIS>")
    parts.append(source_slice_text.strip())
    parts.append("</TRANSLATE_THIS>")
    parts.append("")

    pack_text = "\n".join(parts)
    meta = {
        "window_glossary_count": len(window_terms),
        "watchlist_count": len(watchlist_hits),
        "negative_keep_count": len(nk_hits),
        "provisional_newterms_count": len(provisional_terms),
        "provisional_newterms_total": len(all_provisional_terms),
        "cast_gender_count": cast_gender_count,
        "prev_scene_origin": prev_scene_origin,
        "next_head_origin": next_head_origin,
        "static_prefix_relpath": static_rel,
        "static_prefix_sha256": static_sha,
        "continuity_pin": continuity_pin,
    }
    return pack_text, meta


def cmd_w3_next(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Plan CJK-budgeted W3_DIRECT chunks (incl. >7500 CJK mega-chapter splits) and claim next chunk(s) with 3-layer RESUME FIRST."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)
    mode = str(getattr(args, "mode", "sequential") or "sequential")
    raw_max = int(getattr(args, "max_chunks", 1) or 1)
    if mode == "sequential":
        max_chunks = 1
    elif mode == "parallel_frozen":
        max_chunks = max(1, min(3, raw_max))
    else:  # continuous_work_order: operator/Main bounded contiguous Work Order with no hardcoded ceiling
        max_chunks = max(1, raw_max)

    with cm.novel_commit_lock(novel_dir) as recovered:
        _require_batch_dir_inside_lock(batch_dir)
        ab_doc = cm.load_active_batches(workspace, novel_dir)
        profile = cm.load_novel_profile(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        if (
            bs_doc.get("stage") == "CLOSED"
            or bs_doc.get("current_gate") in {"CLOSED", "ABANDONED"}
            or _find_active_slot(ab_doc, batch_id)[0] is None
        ):
            raise cm.NWUError(cm.EXIT_CONFLICT, "BATCH_NOT_ACTIVE", f"Batch {batch_id} is not active")
        if bs_doc.get("raw0_sha") is not None or (batch_dir / "RAW0.txt").is_file():
            raise cm.NWUError(cm.EXIT_CONFLICT, "W3_ALREADY_BOUND_RAW0", f"RAW0 is already bound for batch {batch_id}")
        if bs_doc.get("w3_lane") != "agent_direct":
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "W3_LANE_NOT_DIRECT",
                f"Batch {batch_id} w3_lane is {bs_doc.get('w3_lane')!r}; run 'batch.py switch-w3-lane --lane agent_direct' first.",
            )

        # Single-read verified W2 delivery artifacts on disk matching BATCH_STATE SHAs (zero TOCTOU between verify & plan/pack)
        # Supports BOTH classic NWU 3-file batch_dir artifacts (SOURCE_CLEAN.txt, BATCH_GLOSSARY.json, STYLE.yaml)
        # AND verified WP3 agent_direct adapter deliveries (SOURCE_CLEAN.txt, lane_b_contract.json, W3_DIRECT_BRIEF.md).
        pinned_del_id = str(bs_doc.get("delivery_id") or "").strip()
        flags = bs_doc.get("lifecycle_flags") or {}
        if bs_doc.get("lineage_proven") is not True or flags.get("file_ready") is not True or flags.get("batch_effective") is not True:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "W3_REQUIRES_VERIFIED_W2",
                "W3_DIRECT requires verified W2 delivery (lineage_proven=true, file_ready=true, batch_effective=true)",
            )
        verified_w2_bytes: dict[str, bytes] = {}
        eff_adapter_w3 = str(bs_doc.get("w3_adapter") or "").strip()
        classic_bg_p = batch_dir / "BATCH_GLOSSARY.json"
        classic_st_p = batch_dir / "STYLE.yaml"
        use_agent_direct_delivery = bool(
            eff_adapter_w3 == "agent_direct"
            and (not classic_bg_p.is_file() or not classic_st_p.is_file() or cm.sha256_file(classic_bg_p) != bs_doc.get("batch_glossary_sha"))
        )

        # Always re-verify an actual PASS W2 delivery receipt on disk matching pinned SHAs & delivery_id
        has_verified_w2_rcpt = False
        matched_rcpt_doc: dict[str, Any] | None = None
        del_dir = batch_dir / "deliveries"
        if del_dir.is_dir():
            for rc_p in sorted(del_dir.glob("*.json")):
                try:
                    rc_doc = cm.read_json_file(cm.assert_no_junction_escape(rc_p, del_dir), exit_on_bad_json=cm.EXIT_USAGE)
                except Exception:
                    continue
                if not isinstance(rc_doc, dict) or rc_doc.get("verified_pass") is not True:
                    continue
                if (
                    rc_doc.get("novel_id") != bs_doc.get("novel_id")
                    or rc_doc.get("edition_id") != bs_doc.get("edition_id")
                    or rc_doc.get("batch_id") != bs_doc.get("batch_id")
                    or rc_doc.get("source_clean_sha") != bs_doc.get("source_clean_sha")
                    or rc_doc.get("batch_glossary_sha") != bs_doc.get("batch_glossary_sha")
                    or rc_doc.get("style_yaml_sha") != bs_doc.get("style_yaml_sha")
                ):
                    continue
                if pinned_del_id and str(rc_doc.get("delivery_id") or "").strip() != pinned_del_id:
                    continue
                if not isinstance(rc_doc.get("delivered_files"), dict):
                    continue
                matched_rcpt_doc = rc_doc
                break

        if use_agent_direct_delivery:
            if matched_rcpt_doc is None or matched_rcpt_doc.get("adapter_id") != "agent_direct":
                raise cm.NWUError(
                    cm.EXIT_GATE_BLOCKED,
                    "W3_REQUIRES_VERIFIED_W2",
                    "W3_DIRECT with agent_direct adapter requires a verified PASS agent_direct delivery receipt",
                )
            rel_dd = str(matched_rcpt_doc.get("delivery_dir_relpath") or "").strip()
            if not rel_dd:
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "W3_REQUIRES_VERIFIED_W2", "agent_direct receipt missing delivery_dir_relpath")
            dd_path = cm.assert_no_junction_escape(batch_dir / rel_dd, batch_dir)
            ad_files_bytes: dict[str, bytes] = {}
            for bs_key, fname in (
                ("source_clean_sha", "SOURCE_CLEAN.txt"),
                ("batch_glossary_sha", "lane_b_contract.json"),
                ("style_yaml_sha", "W3_DIRECT_BRIEF.md"),
            ):
                pinned = bs_doc.get(bs_key)
                fpath = cm.assert_no_junction_escape(dd_path / fname, dd_path)
                if not isinstance(pinned, str) or not cm.HEX64_RE.match(pinned) or not fpath.is_file():
                    raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "W3_REQUIRES_VERIFIED_W2", f"agent_direct delivery missing {fname}")
                fbytes = cm.read_bytes_strict(fpath)
                if cm.sha256_bytes(fbytes) != pinned:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "W3_W2_ARTIFACT_DRIFT", f"{fname} in {rel_dd} drifted from BATCH_STATE.{bs_key}")
                ad_files_bytes[fname] = fbytes
            dfiles = matched_rcpt_doc["delivered_files"]
            for fn_key, raw_w2_b in ad_files_bytes.items():
                actual_sha = cm.sha256_bytes(raw_w2_b)
                matched_entry = next(
                    (meta for k, meta in dfiles.items() if Path(str(k)).name == fn_key and isinstance(meta, dict)),
                    None,
                )
                if matched_entry is None or matched_entry.get("sha256") != actual_sha:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "W3_W2_ARTIFACT_DRIFT", f"agent_direct receipt mismatch on {fn_key}")
            has_verified_w2_rcpt = True
            verified_w2_bytes["SOURCE_CLEAN.txt"] = ad_files_bytes["SOURCE_CLEAN.txt"]
            verified_w2_bytes["STYLE.yaml"] = ad_files_bytes["W3_DIRECT_BRIEF.md"]
            from workflow.adapters._base import active_projected_terms
            mg_raw_bytes = cm.read_bytes_strict(novel_dir / "MASTER_GLOSSARY.json")
            live_mg_sha = cm.sha256_bytes(mg_raw_bytes)
            pinned_mg_sha = str(bs_doc.get("master_sha256") or "")
            rcpt_mg_sha = str(matched_rcpt_doc.get("master_sha256") or "")
            if not pinned_mg_sha or live_mg_sha != pinned_mg_sha or (rcpt_mg_sha and live_mg_sha != rcpt_mg_sha):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "W3_W2_ARTIFACT_DRIFT",
                    "MASTER_GLOSSARY.json drifted from pinned W2 master_sha256; re-run W2 delivery verification before w3-next",
                )
            mg_live = cm.strict_json_loads(mg_raw_bytes.decode("utf-8", errors="strict"))
            src_txt_live = ad_files_bytes["SOURCE_CLEAN.txt"].decode("utf-8", errors="strict")
            proj_terms = [
                {
                    "source": "|".join(dict.fromkeys(str(v) for v in [t["source"], *(t.get("source_variants") or [])] if v)),
                    "target": str(t["target"]),
                    "category": str(t.get("category", "")),
                    **({"gender": t["gender"]} if t.get("gender") in {"male", "female", "neutral"} else {}),
                }
                for t in active_projected_terms(mg_live.get("terms", []), source_text=src_txt_live)
            ]
            verified_w2_bytes["BATCH_GLOSSARY.json"] = cm.dump_json_bytes({"terms": proj_terms})
        else:
            for bs_key, fname in (
                ("source_clean_sha", "SOURCE_CLEAN.txt"),
                ("batch_glossary_sha", "BATCH_GLOSSARY.json"),
                ("style_yaml_sha", "STYLE.yaml"),
            ):
                pinned = bs_doc.get(bs_key)
                fpath = batch_dir / fname
                if not isinstance(pinned, str) or not cm.HEX64_RE.match(pinned) or not fpath.is_file():
                    raise cm.NWUError(
                        cm.EXIT_GATE_BLOCKED,
                        "W3_REQUIRES_VERIFIED_W2",
                        f"W3_DIRECT requires verified W2 {fname} pinned in BATCH_STATE ({bs_key})",
                    )
                fbytes = cm.read_bytes_strict(fpath)
                if cm.sha256_bytes(fbytes) != pinned:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "W3_W2_ARTIFACT_DRIFT",
                        f"{fname} on disk drifted from BATCH_STATE.{bs_key}",
                    )
                verified_w2_bytes[fname] = fbytes
            if matched_rcpt_doc is not None:
                dfiles = matched_rcpt_doc["delivered_files"]
                member_ok = True
                for fn_key, raw_w2_b in verified_w2_bytes.items():
                    actual_sha = cm.sha256_bytes(raw_w2_b)
                    matched_entry = next(
                        (meta for k, meta in dfiles.items() if Path(str(k)).name == fn_key and isinstance(meta, dict)),
                        None,
                    )
                    if matched_entry is None or matched_entry.get("sha256") != actual_sha:
                        member_ok = False
                        break
                has_verified_w2_rcpt = member_ok
        if not has_verified_w2_rcpt:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "W3_REQUIRES_VERIFIED_W2",
                "W3_DIRECT requires a verified PASS W2 delivery receipt in deliveries/ matching pinned delivery_id and SHAs",
            )

        lane_gen = int(bs_doc.get("w3_lane_generation") or 1)
        src_bytes = verified_w2_bytes["SOURCE_CLEAN.txt"]
        src_slices = cm.parse_chapters_from_bytes(src_bytes, profile, mode="source")
        src_by_ch = {sl.chapter_num: sl for sl in src_slices}
        active_chs = sorted(bs_doc["active_chapters"])
        missing_src = [c for c in active_chs if c not in src_by_ch]
        if missing_src:
            raise cm.NWUError(cm.EXIT_IO, "SOURCE_CLEAN_MISSING_CHAPTERS", f"Active chapters missing in SOURCE_CLEAN.txt: {missing_src}")

        new_bs = copy.deepcopy(bs_doc)
        new_bs["w3_lane_generation"] = lane_gen
        new_bs.setdefault("w3_translator_sessions", [])
        new_bs.setdefault("w3_contamination_flag", "CLEAN")
        chunks: list[dict[str, Any]] = copy.deepcopy(new_bs.get("w3_chunks") or [])
        tx_targets: list[tuple[Path, bytes | None]] = []
        created_dirs: list[str] = []
        now = cm.utc_now_iso()

        w3_root = batch_dir / "staging" / "w3_chunks"
        if not w3_root.exists():
            created_dirs.append(f"batches/{batch_id}/staging/w3_chunks")

        # Step 1: Auto-plan chunks if empty
        planned_now = False
        if not chunks:
            w3_cfg = profile.get("w3_chunk_config") or {}
            soft_max = int(getattr(args, "soft_max_cjk", None) or w3_cfg.get("soft_max_cjk") or cm.W3_SOFT_MAX_CJK)
            hard_split = int(getattr(args, "hard_split_cjk", None) or w3_cfg.get("hard_split_chapter_cjk") or cm.W3_HARD_SPLIT_CHAPTER_CJK)
            if soft_max > hard_split:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_W3_BUDGET", f"soft_max_cjk ({soft_max}) > hard_split_cjk ({hard_split})")

            chunk_seq = 0
            buf_chs: list[int] = []
            buf_cjk = 0

            def _flush_buf() -> None:
                nonlocal chunk_seq, buf_chs, buf_cjk
                if not buf_chs:
                    return
                chunk_seq += 1
                cid = f"chunk_{chunk_seq:03d}"
                slice_bytes = b"".join(src_by_ch[c].raw_bytes for c in buf_chs)
                src_rel = f"staging/w3_chunks/sources/{cid}_g{lane_gen}.src.txt"
                src_p = cm.check_output_path(batch_dir / src_rel, batch_dir / "staging", workspace, novel_id=novel_id)
                tx_targets.append((src_p, slice_bytes))
                chunks.append(
                    {
                        "chunk_id": cid,
                        "chapters": list(buf_chs),
                        "is_subchunk": False,
                        "subchunk_index": None,
                        "subchunk_total": None,
                        "cjk_chars": buf_cjk,
                        "status": "pending",
                        "attempt_id": 0,
                        "lane_generation": lane_gen,
                        "execution_mode": None,
                        "source_slice_relpath": src_rel,
                        "source_slice_sha256": cm.sha256_bytes(slice_bytes),
                        "input_pack_sha256": None,
                        "output_relpath": None,
                        "output_sha256": None,
                        "newterms_relpath": None,
                        "newterms_sha256": None,
                        "task_result_relpath": None,
                        "worker_session_ref": None,
                        "feedback_emitted": False,
                        "metrics": None,
                        "updated_at": now,
                    }
                )
                buf_chs = []
                buf_cjk = 0

            for ch in active_chs:
                sl = src_by_ch[ch]
                ch_cjk = cm.count_cjk_chars(sl.body_text)
                if ch_cjk > hard_split:
                    _flush_buf()
                    chunk_seq += 1
                    sub_parts = cm.split_mega_chapter_text(sl.heading_line, sl.body_text, target_cjk=soft_max)
                    for sub_i, sub_txt in enumerate(sub_parts):
                        cid = f"chunk_{chunk_seq:03d}{cm.subchunk_suffix(sub_i)}"
                        sbytes = (sub_txt.rstrip() + "\n").encode("utf-8")
                        src_rel = f"staging/w3_chunks/sources/{cid}_g{lane_gen}.src.txt"
                        src_p = cm.check_output_path(batch_dir / src_rel, batch_dir / "staging", workspace, novel_id=novel_id)
                        tx_targets.append((src_p, sbytes))
                        chunks.append(
                            {
                                "chunk_id": cid,
                                "chapters": [ch],
                                "is_subchunk": True,
                                "subchunk_index": sub_i,
                                "subchunk_total": len(sub_parts),
                                "cjk_chars": cm.count_cjk_chars(sub_txt),
                                "status": "pending",
                                "attempt_id": 0,
                                "lane_generation": lane_gen,
                                "execution_mode": None,
                                "source_slice_relpath": src_rel,
                                "source_slice_sha256": cm.sha256_bytes(sbytes),
                                "input_pack_sha256": None,
                                "output_relpath": None,
                                "output_sha256": None,
                                "newterms_relpath": None,
                                "newterms_sha256": None,
                                "task_result_relpath": None,
                                "worker_session_ref": None,
                                "feedback_emitted": False,
                                "metrics": None,
                                "updated_at": now,
                            }
                        )
                elif ch_cjk > soft_max:
                    _flush_buf()
                    buf_chs = [ch]
                    buf_cjk = ch_cjk
                    _flush_buf()
                else:
                    if buf_chs and (buf_cjk + ch_cjk) > soft_max:
                        _flush_buf()
                    buf_chs.append(ch)
                    buf_cjk += ch_cjk
            _flush_buf()
            planned_now = True
            new_bs["stage"] = "W3_DIRECT"
            new_bs["current_gate"] = "W3_DIRECT_IN_PROGRESS"

        req_cid = getattr(args, "chunk_id", None)
        session_ref = getattr(args, "session_ref", None)
        reclaim = bool(getattr(args, "reclaim", False))
        force_reclaim = bool(getattr(args, "force_reclaim", False))
        req_attempt_id = getattr(args, "attempt_id", None)
        caller_session = getattr(args, "session", None)
        caller_session = getattr(args, "session", None)
        if not isinstance(caller_session, str) or not caller_session.strip():
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "MISSING_W3_TRANSLATOR_SESSION",
                "batch.py w3-next requires a non-empty --session <id> to record translator identity provenance for Gate A51 isolation",
            )
        cs = caller_session.strip()
        if cs not in new_bs["w3_translator_sessions"]:
            new_bs["w3_translator_sessions"].append(cs)
        new_bs["last_session_id"] = cs

        # Step 2: Handle non-destructive --session-ref attach on already-claimed chunk(s) (RESUME FIRST / A3.2)
        attach_only = bool(getattr(args, "attach_session", False))
        attach_wo_id = str(getattr(args, "work_order_id", None) or "").strip() or None
        if attach_only:
            if not session_ref or not str(session_ref).strip():
                raise cm.NWUError(cm.EXIT_USAGE, "MISSING_SESSION_REF", "--attach-session requires --session-ref.")
            if reclaim:
                raise cm.NWUError(cm.EXIT_USAGE, "CONFLICTING_FLAGS", "--attach-session cannot be combined with --reclaim.")
            if not req_cid and not attach_wo_id:
                raise cm.NWUError(
                    cm.EXIT_USAGE,
                    "MISSING_ATTACH_SELECTOR",
                    "--attach-session requires --chunk-id or --work-order-id to avoid binding unrelated claimed chunks.",
                )
        if session_ref and not reclaim and (req_cid or attach_only):
            wref = str(session_ref).strip()

            def _chunk_matches_wo(ch_rec: dict[str, Any]) -> bool:
                if not attach_wo_id:
                    return True
                if ch_rec.get("work_order_id") == attach_wo_id:
                    return True
                if ch_rec.get("work_order_id") is None:
                    att = int(ch_rec.get("attempt_id") or 0)
                    lg = int(ch_rec.get("lane_generation") or lane_gen)
                    pack_p = w3_root / "packs" / f"{ch_rec['chunk_id']}_g{lg}_a{att}.pack.md"
                    exp_psha = ch_rec.get("input_pack_sha256")
                    if exp_psha:
                        try:
                            pack_safe = cm.assert_no_junction_escape(pack_p, batch_dir)
                            if pack_safe.is_file():
                                raw_pb = cm.read_bytes_strict(pack_safe)
                                if cm.sha256_bytes(raw_pb) == exp_psha:
                                    hdr = raw_pb[:4096].decode("utf-8", errors="ignore")
                                    return f"- `work_order_id`: `{attach_wo_id}`" in hdr
                        except Exception:
                            return False
                return False

            target_indices: list[int] = []
            if req_cid:
                t_idx = next((i for i, c in enumerate(chunks) if c["chunk_id"] == req_cid), None)
                if t_idx is None:
                    raise cm.NWUError(cm.EXIT_IO, "CHUNK_NOT_FOUND", f"Chunk {req_cid!r} not found in W3 plan")
                if attach_wo_id and not _chunk_matches_wo(chunks[t_idx]):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "WORK_ORDER_MISMATCH",
                        f"Chunk {req_cid!r} does not belong to --work-order-id {attach_wo_id!r}.",
                    )
                target_indices = [t_idx]
            else:
                target_indices = [
                    i for i, c in enumerate(chunks)
                    if c.get("status") == "claimed" and _chunk_matches_wo(c)
                ]
                if not target_indices:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "NO_CLAIMED_CHUNKS_TO_ATTACH",
                        "No claimed chunks match --attach-session / --work-order-id.",
                    )
            # Pre-validate ALL target chunks before mutating any worker_session_ref
            for t_idx in target_indices:
                ch_obj = chunks[t_idx]
                if ch_obj["status"] != "claimed":
                    raise cm.NWUError(cm.EXIT_CONFLICT, "CHUNK_NOT_CLAIMED", f"Chunk {ch_obj['chunk_id']} status is {ch_obj['status']!r}, cannot attach session_ref")
                existing_ref = ch_obj.get("worker_session_ref")
                if (existing_ref and existing_ref != wref) or ch_obj["attempt_id"] > 1:
                    if req_attempt_id is None:
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "ATTEMPT_ID_REQUIRED_TO_REPLACE_SESSION",
                            f"Chunk {ch_obj['chunk_id']} already has session_ref or attempt_id > 1; pass explicit --attempt-id {ch_obj['attempt_id']}",
                        )
                if req_attempt_id is not None and req_attempt_id != ch_obj["attempt_id"]:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "STALE_ATTEMPT_REJECTED",
                        f"Attempt mismatch for {ch_obj['chunk_id']}: requested {req_attempt_id}, live {ch_obj['attempt_id']}",
                    )
            attached_ids: list[str] = []
            for t_idx in target_indices:
                ch_obj = chunks[t_idx]
                ch_obj["worker_session_ref"] = wref
                ch_obj["updated_at"] = now
                attached_ids.append(ch_obj["chunk_id"])
            if wref and wref not in new_bs["w3_translator_sessions"]:
                new_bs["w3_translator_sessions"].append(wref)
            new_bs["w3_chunks"] = chunks
            new_bs["updated_at"] = now
            manifest_doc = {
                "schema_version": 1,
                "novel_id": novel_id,
                "batch_id": batch_id,
                "w3_lane": "agent_direct",
                "w3_lane_generation": lane_gen,
                "chunks": chunks,
                "updated_at": now,
            }
            tx_targets.append((batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)))
            tx_targets.append((w3_root / "W3_MANIFEST.json", cm.dump_json_bytes(manifest_doc)))
            tx = cm.execute_write_ahead_transaction(
                novel_dir, batch_dir / "history", operation="batch.w3-next.attach", batch_id=batch_id, targets=tx_targets
            )
            first_ch = chunks[target_indices[0]]
            return {
                "status": "OK",
                "action": "attached_session_ref",
                "novel_id": novel_id,
                "batch_id": batch_id,
                "w3_lane_generation": lane_gen,
                "chunk_id": first_ch["chunk_id"],
                "attached_chunk_ids": attached_ids,
                "attempt_id": first_ch["attempt_id"],
                "worker_session_ref": first_ch["worker_session_ref"],
                "transaction": tx,
            }

        # Step 3: Select chunk index(es) to claim or reclaim
        def _is_chunk_fresh_validated(idx: int, c: dict[str, Any]) -> bool:
            return c.get("status") == "validated" and c.get("lane_generation") == lane_gen and not cm.check_w3_continuity_stale(chunks, idx, lane_gen)[0]

        def _is_chunk_claimable(idx: int, c: dict[str, Any]) -> bool:
            return c.get("status") in {"pending", "failed"} or (
                c.get("status") == "validated" and cm.check_w3_continuity_stale(chunks, idx, lane_gen)[0]
            )

        def _assert_in_order_frontier(target_idx: int, target_cid: str) -> None:
            if mode in {"sequential", "continuous_work_order"}:
                for p_idx in range(target_idx):
                    pc = chunks[p_idx]
                    if not _is_chunk_fresh_validated(p_idx, pc):
                        raise cm.NWUError(
                            cm.EXIT_CONFLICT,
                            "W3_PRIOR_CHUNK_NOT_VALIDATED",
                            f"Cannot claim {target_cid} in {mode} mode before predecessor {pc['chunk_id']} (status={pc.get('status')!r}) is validated",
                            {"prior_chunk_id": pc["chunk_id"], "prior_status": pc.get("status"), "requested_chunk_id": target_cid},
                        )

        claim_indices: list[int] = []
        if reclaim:
            if not req_cid:
                raise cm.NWUError(cm.EXIT_USAGE, "CHUNK_ID_REQUIRED", "--reclaim requires --chunk-id")
            tidx = next((i for i, c in enumerate(chunks) if c["chunk_id"] == req_cid), None)
            if tidx is None:
                raise cm.NWUError(cm.EXIT_IO, "CHUNK_NOT_FOUND", f"Chunk {req_cid!r} not found")
            ch_obj = chunks[tidx]
            if _is_chunk_fresh_validated(tidx, ch_obj):
                raise cm.NWUError(cm.EXIT_CONFLICT, "CHUNK_ALREADY_VALIDATED", f"Chunk {req_cid} is already validated")
            if req_attempt_id is not None and req_attempt_id != ch_obj["attempt_id"]:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "STALE_ATTEMPT_REJECTED",
                    f"Reclaim attempt mismatch for {req_cid}: requested {req_attempt_id}, live {ch_obj['attempt_id']}",
                )
            if ch_obj["status"] == "claimed" and not force_reclaim:
                out_rel = ch_obj.get("output_relpath")
                if isinstance(out_rel, str) and (batch_dir / out_rel).is_file() and (batch_dir / out_rel).stat().st_size > 0:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "CHUNK_OUTPUT_EXISTS_VALIDATE_FIRST",
                        f"Chunk {req_cid} attempt {ch_obj['attempt_id']} already has non-empty output {out_rel}; validate first or pass --force-reclaim",
                    )
                if ch_obj.get("worker_session_ref"):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "CHUNK_HAS_RESUMABLE_SESSION",
                        f"Chunk {req_cid} has resumable worker_session_ref={ch_obj['worker_session_ref']!r}; resume first or pass --force-reclaim",
                    )
            if ch_obj["attempt_id"] > 0 and req_attempt_id is None:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "ATTEMPT_ID_REQUIRED_TO_REPLACE_SESSION",
                    f"Reclaiming {req_cid} (live attempt_id={ch_obj['attempt_id']}) requires explicit --attempt-id {ch_obj['attempt_id']} to prevent concurrent reclaim races",
                )
            _assert_in_order_frontier(tidx, req_cid)
            claim_indices = [tidx]
        elif req_cid:
            tidx = next((i for i, c in enumerate(chunks) if c["chunk_id"] == req_cid), None)
            if tidx is None:
                raise cm.NWUError(cm.EXIT_IO, "CHUNK_NOT_FOUND", f"Chunk {req_cid!r} not found")
            if not _is_chunk_claimable(tidx, chunks[tidx]):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "CHUNK_NOT_CLAIMABLE",
                    f"Chunk {req_cid} has status {chunks[tidx]['status']!r}; use --reclaim if reclaiming a claimed chunk",
                )
            _assert_in_order_frontier(tidx, req_cid)
            claim_indices = [tidx]
        else:
            if mode in {"sequential", "continuous_work_order"}:
                # In-order modes refuse skipping past an unvalidated claimed chunk; continuous_work_order claims contiguous frontier chunks.
                for i, c in enumerate(chunks):
                    if c["status"] == "claimed":
                        if not claim_indices:
                            raise cm.NWUError(
                                cm.EXIT_CONFLICT,
                                "W3_PRIOR_CHUNK_NOT_VALIDATED",
                                f"Chunk {c['chunk_id']} (attempt {c['attempt_id']}) is still claimed; validate/resume it first or use --mode parallel_frozen",
                                {"claimed_chunk_id": c["chunk_id"], "attempt_id": c["attempt_id"], "worker_session_ref": c.get("worker_session_ref")},
                            )
                        break
                    if _is_chunk_claimable(i, c):
                        claim_indices.append(i)
                        if mode == "sequential" or len(claim_indices) >= max_chunks:
                            break
                    elif claim_indices:
                        break
            else:
                for i, c in enumerate(chunks):
                    if _is_chunk_claimable(i, c):
                        claim_indices.append(i)
                        if len(claim_indices) >= max_chunks:
                            break

        if not claim_indices:
            all_val = all(_is_chunk_fresh_validated(i, c) for i, c in enumerate(chunks))
            if planned_now:
                new_bs["w3_chunks"] = chunks
                new_bs["updated_at"] = now
                tx_targets.append((batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)))
                cm.execute_write_ahead_transaction(
                    novel_dir, batch_dir / "history", operation="batch.w3-next.plan", batch_id=batch_id, created_dirs=created_dirs, targets=tx_targets
                )
            return {
                "status": "ALL_DONE" if all_val else "NO_CLAIMABLE_CHUNKS",
                "operation": "batch.w3-next",
                "novel_id": novel_id,
                "batch_id": batch_id,
                "w3_lane_generation": lane_gen,
                "total_chunks": len(chunks),
                "validated_chunks": sum(1 for i, c in enumerate(chunks) if _is_chunk_fresh_validated(i, c)),
                "claimed_chunks": [],
                "ready_for_merge": all_val,
            }

        # Read source slices from in-memory tx_targets (if just planned) or disk with containment + single-read SHA verification
        pending_target_bytes = {os.path.normcase(os.fspath(p)): b for p, b in tx_targets if b is not None}

        def _get_src_slice_text(rel_p: str, expected_sha: str | None = None) -> str:
            full_p = cm.assert_no_junction_escape(batch_dir / rel_p, batch_dir / "staging")
            nc = os.path.normcase(os.fspath(full_p))
            if nc in pending_target_bytes:
                raw = pending_target_bytes[nc]
            else:
                if not full_p.is_file():
                    raise cm.NWUError(cm.EXIT_IO, "CHUNK_SOURCE_SLICE_MISSING", f"Source slice missing on disk: {rel_p}")
                raw = cm.read_bytes_strict(full_p)
            if not isinstance(expected_sha, str) or not cm.HEX64_RE.match(expected_sha) or cm.sha256_bytes(raw) != expected_sha:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "CHUNK_SOURCE_SLICE_DRIFT",
                    f"Source slice {rel_p} SHA does not match planned source_slice_sha256",
                )
            try:
                return raw.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                raise cm.NWUError(cm.EXIT_IO, "INVALID_UTF8", f"Source slice {rel_p} is not valid UTF-8: {exc}") from exc

        req_wo_id = getattr(args, "work_order_id", None)
        if req_wo_id is not None:
            wo_id: str | None = cm.validate_identifier(str(req_wo_id).strip(), "--work-order-id")
        elif mode == "continuous_work_order":
            first_c = chunks[claim_indices[0]]
            first_att = int(first_c.get("attempt_id") or 0) + 1
            wo_id = f"wo_g{lane_gen}_{first_c['chunk_id']}_a{first_att}"
        else:
            wo_id = None

        static_rel: str | None = None
        static_sha: str | None = None
        shared_static_prefix_ref: tuple[str, str, int] | None = None
        src_full_text = src_bytes.decode("utf-8", errors="strict")
        if mode == "continuous_work_order":
            static_txt, static_cast_cnt = _build_w3_static_prefix_text(
                novel_dir=novel_dir,
                batch_dir=batch_dir,
                style_yaml_bytes=verified_w2_bytes["STYLE.yaml"],
                source_text=src_full_text,
                is_agent_direct_brief=use_agent_direct_delivery,
            )
            static_bytes = static_txt.encode("utf-8")
            static_sha = cm.sha256_bytes(static_bytes)
            static_rel = f"staging/w3_chunks/packs/{wo_id}_static_prefix.md"
            static_p = cm.check_output_path(batch_dir / static_rel, batch_dir / "staging", workspace, novel_id=novel_id)
            packs_dir = batch_dir / "staging" / "w3_chunks" / "packs"
            if packs_dir.is_dir():
                for pk in sorted(packs_dir.glob("*.pack.md")):
                    cm.assert_no_junction_escape(pk, batch_dir / "staging")
                    hdr = "\n".join(cm.read_utf8_strict(pk).splitlines()[:12])
                    if f"- `work_order_id`: `{wo_id}`" in hdr:
                        m_sha = re.search(r"- `static_prefix_sha256`: `([0-9a-f]{64})`", hdr)
                        if (not m_sha) or (m_sha.group(1) != static_sha):
                            raise cm.NWUError(
                                cm.EXIT_CONFLICT,
                                "WORK_ORDER_STATIC_PREFIX_CONFLICT",
                                f"Existing pack {pk.name} already binds --work-order-id {wo_id} to a different or missing static prefix SHA; choose a distinct --work-order-id",
                                {
                                    "work_order_id": wo_id,
                                    "static_prefix_relpath": static_rel,
                                    "existing_sha256": m_sha.group(1) if m_sha else None,
                                    "new_sha256": static_sha,
                                },
                            )
            if static_p.is_file():
                existing_static_sha = cm.sha256_bytes(cm.read_bytes_strict(static_p))
                if existing_static_sha != static_sha:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "WORK_ORDER_STATIC_PREFIX_CONFLICT",
                        f"Work order static prefix {static_rel} already exists with different SHA; choose a distinct --work-order-id",
                        {
                            "work_order_id": wo_id,
                            "static_prefix_relpath": static_rel,
                            "existing_sha256": existing_static_sha,
                            "new_sha256": static_sha,
                        },
                    )
            else:
                tx_targets.append((static_p, static_bytes))
            shared_static_prefix_ref = (static_rel, static_sha, static_cast_cnt)

        # Snapshot pre-claim status of downstream chunks to invalidate if an upstream chunk is reclaimed/retried
        pre_claim_statuses = [c.get("status") for c in chunks]

        claimed_out: list[dict[str, Any]] = []
        for idx_c in claim_indices:
            cobj = chunks[idx_c]
            new_att = int(cobj.get("attempt_id") or 0) + 1
            cid = cobj["chunk_id"]
            cobj["status"] = "claimed"
            cobj["attempt_id"] = new_att
            cobj["lane_generation"] = lane_gen
            cobj["execution_mode"] = mode
            cobj["output_relpath"] = f"staging/w3_chunks/{cid}_g{lane_gen}_a{new_att}.txt"
            cobj["output_sha256"] = None
            cobj["newterms_relpath"] = f"staging/w3_chunks/newterms_{cid}_g{lane_gen}_a{new_att}.tsv"
            cobj["newterms_sha256"] = None
            cobj["task_result_relpath"] = f"staging/w3_chunks/{cid}.g{lane_gen}.a{new_att}.task_result.json"
            cobj["work_order_id"] = wo_id
            wref = str(session_ref).strip() if session_ref else None
            cobj["worker_session_ref"] = wref
            if wref and wref not in new_bs["w3_translator_sessions"]:
                new_bs["w3_translator_sessions"].append(wref)
            cobj["metrics"] = None
            cobj["updated_at"] = now

            if pre_claim_statuses[idx_c] in {"claimed", "failed", "validated"}:
                for d_idx in range(idx_c + 1, len(chunks)):
                    if pre_claim_statuses[d_idx] not in {"claimed", "validated"}:
                        continue
                    dc = chunks[d_idx]
                    if dc.get("lane_generation") != lane_gen:
                        continue
                    d_metrics = dict(dc.get("metrics") or {}) if isinstance(dc.get("metrics"), dict) else {}
                    d_pin = d_metrics.get("continuity_pin") if isinstance(d_metrics.get("continuity_pin"), dict) else {}
                    d_seam = d_pin.get("seam_mode")
                    d_prov = [str(p.get("chunk_id") or "") for p in (d_pin.get("provisional_newterms_pins") or []) if isinstance(p, dict)]
                    if d_seam in {"validated_vi_tail", "continuous_session_in_order"} or d_pin.get("provisional_newterms_digest_sha256") is not None or cid in d_prov:
                        d_metrics["continuity_stale"] = True
                        d_metrics["continuity_stale_reason"] = f"upstream chunk {cid} reclaimed/retried as attempt {new_att}"
                        dc["metrics"] = d_metrics

            slice_txt = _get_src_slice_text(str(cobj["source_slice_relpath"]), cobj.get("source_slice_sha256"))
            pack_txt, pack_meta = _build_w3_chunk_input_pack(
                workspace=workspace,
                novel_dir=novel_dir,
                batch_dir=batch_dir,
                profile=profile,
                bs_doc=new_bs,
                chunks=chunks,
                chunk_idx=idx_c,
                chunk=cobj,
                source_slice_text=slice_txt,
                src_slices_by_ch=src_by_ch,
                execution_mode=mode,
                lane_generation=lane_gen,
                attempt_id=new_att,
                style_yaml_bytes=verified_w2_bytes["STYLE.yaml"],
                batch_glossary_bytes=verified_w2_bytes["BATCH_GLOSSARY.json"],
                read_src_slice_fn=_get_src_slice_text,
                shared_static_prefix_ref=shared_static_prefix_ref,
                work_order_id=wo_id,
                batch_source_text=src_full_text,
                is_agent_direct_brief=use_agent_direct_delivery,
            )
            pack_bytes = pack_txt.encode("utf-8")
            pack_sha = cm.sha256_bytes(pack_bytes)
            pack_rel = f"staging/w3_chunks/packs/{cid}_g{lane_gen}_a{new_att}.pack.md"
            pack_p = cm.check_output_path(batch_dir / pack_rel, batch_dir / "staging", workspace, novel_id=novel_id)
            tx_targets.append((pack_p, pack_bytes))
            cobj["input_pack_sha256"] = pack_sha
            cobj["metrics"] = {"continuity_pin": pack_meta["continuity_pin"]}

            claimed_out.append(
                {
                    "chunk_id": cid,
                    "chapters": cobj["chapters"],
                    "is_subchunk": bool(cobj.get("is_subchunk")),
                    "subchunk_index": cobj.get("subchunk_index"),
                    "subchunk_total": cobj.get("subchunk_total"),
                    "cjk_chars": cobj["cjk_chars"],
                    "attempt_id": new_att,
                    "lane_generation": lane_gen,
                    "execution_mode": mode,
                    "work_order_id": wo_id,
                    "input_pack_relpath": pack_rel,
                    "input_pack_sha256": pack_sha,
                    "output_relpath": cobj["output_relpath"],
                    "newterms_relpath": cobj["newterms_relpath"],
                    "task_result_relpath": cobj["task_result_relpath"],
                    "pack_meta": pack_meta,
                }
            )

        new_bs["w3_chunks"] = chunks
        new_bs["w3_merged_raw0_sha"] = None
        new_bs["w3_merged_chunks_fingerprint"] = None
        new_bs["stage"] = "W3_DIRECT"
        new_bs["current_gate"] = "W3_DIRECT_IN_PROGRESS"
        new_bs["updated_at"] = now

        bs_errs = vs.validate_json_schema(new_bs, vs.load_schema(cm.schemas_dir(workspace), "BATCH_STATE.schema.json"))
        bs_errs.extend(vs.validate_batch_state_invariants(new_bs))
        if bs_errs:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_BATCH_STATE", bs_errs[0], {"errors": bs_errs})

        manifest_doc = {
            "schema_version": 1,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "w3_lane": "agent_direct",
            "w3_lane_generation": lane_gen,
            "chunks": chunks,
            "updated_at": now,
        }
        tx_targets.append((batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)))
        tx_targets.append((w3_root / "W3_MANIFEST.json", cm.dump_json_bytes(manifest_doc)))

        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            batch_dir / "history",
            operation="batch.w3-next",
            batch_id=batch_id,
            created_dirs=created_dirs,
            targets=tx_targets,
        )
        return {
            "status": "OK",
            "operation": "batch.w3-next",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "planned_now": planned_now,
            "w3_lane_generation": lane_gen,
            "execution_mode": mode,
            "work_order_id": wo_id,
            "static_prefix_relpath": static_rel,
            "static_prefix_sha256": static_sha,
            "total_chunks": len(chunks),
            "claimed_chunks": claimed_out,
            "recovered_intents": recovered,
            "transaction": tx,
        }


def cmd_w3_record(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Record attempt-scoped W3 chunk result under lock, rejecting stale lane/attempt/pack digests and emitting idempotent feedback."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    cid = str(args.chunk_id).strip()
    attempt_id = int(args.attempt_id)
    lane_gen = int(args.lane_generation)
    input_pack_sha = str(args.input_pack_sha).strip()
    target_status = str(args.status)
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)

    with cm.novel_commit_lock(novel_dir) as recovered:
        _require_batch_dir_inside_lock(batch_dir)
        ab_doc = cm.load_active_batches(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        if (
            bs_doc.get("stage") == "CLOSED"
            or bs_doc.get("current_gate") in {"CLOSED", "ABANDONED"}
            or _find_active_slot(ab_doc, batch_id)[0] is None
        ):
            raise cm.NWUError(cm.EXIT_CONFLICT, "BATCH_NOT_ACTIVE", f"Batch {batch_id} is not active")
        if bs_doc.get("raw0_sha") is not None or (batch_dir / "RAW0.txt").is_file():
            raise cm.NWUError(cm.EXIT_CONFLICT, "W3_ALREADY_BOUND_RAW0", f"RAW0 already bound for batch {batch_id}")
        if bs_doc.get("w3_lane") != "agent_direct":
            raise cm.NWUError(cm.EXIT_CONFLICT, "STALE_ATTEMPT_REJECTED", f"Batch {batch_id} is not in agent_direct lane")
        live_gen = int(bs_doc.get("w3_lane_generation") or 0)
        if lane_gen != live_gen:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "STALE_ATTEMPT_REJECTED",
                f"Stale w3_lane_generation={lane_gen} (live={live_gen}); worker result rejected",
            )

        chunks: list[dict[str, Any]] = copy.deepcopy(bs_doc.get("w3_chunks") or [])
        tidx = next((i for i, c in enumerate(chunks) if c["chunk_id"] == cid), None)
        if tidx is None:
            raise cm.NWUError(cm.EXIT_IO, "CHUNK_NOT_FOUND", f"Chunk {cid!r} not found")
        cobj = chunks[tidx]
        if cobj.get("attempt_id") != attempt_id or cobj.get("lane_generation") != live_gen:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "STALE_ATTEMPT_REJECTED",
                f"Stale attempt_id={attempt_id} for {cid} (live attempt={cobj.get('attempt_id')}, live gen={live_gen})",
            )
        if cobj.get("input_pack_sha256") != input_pack_sha:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "STALE_ATTEMPT_REJECTED",
                f"input_pack_sha256 mismatch for {cid} (expected {cobj.get('input_pack_sha256')}, got {input_pack_sha})",
            )

        # Validate optional attempt-scoped TASK_RESULT JSON (canonical batch-relative staging/w3_chunks/ root)
        tr_rel_recorded = cobj.get("task_result_relpath")
        tr_session_handle: str | None = None
        if getattr(args, "task_result", None):
            tr_path = cm.check_input_path(args.task_result, workspace, novel_id=novel_id)
            cm.assert_no_junction_escape(tr_path, batch_dir / "staging")
            tr_doc = cm.read_json_file(tr_path)
            tr_schema = vs.load_schema(cm.schemas_dir(workspace), "TASK_RESULT.schema.json")
            tr_errs = vs.validate_json_schema(tr_doc, tr_schema)
            tr_errs.extend(
                vs.validate_task_result_invariants(
                    tr_doc,
                    allowed_staging_root="staging/w3_chunks",
                    workspace_root=batch_dir,
                )
            )
            if tr_errs:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TASK_RESULT", f"TASK_RESULT invalid: {tr_errs[0]}", {"errors": tr_errs})
            if tr_doc.get("role") != "w3-chunk-translator":
                raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_TASK_RESULT_ROLE", f"Expected role 'w3-chunk-translator', got {tr_doc.get('role')!r}")
            if tr_doc.get("chunk_id") not in {None, cid} or tr_doc.get("attempt_id") not in {None, attempt_id}:
                raise cm.NWUError(cm.EXIT_CONFLICT, "STALE_ATTEMPT_REJECTED", "TASK_RESULT chunk_id/attempt_id mismatch")
            if tr_doc.get("w3_lane_generation") not in {None, live_gen}:
                raise cm.NWUError(cm.EXIT_CONFLICT, "STALE_ATTEMPT_REJECTED", "TASK_RESULT w3_lane_generation mismatch")
            if tr_doc.get("input_pack_sha256") not in {None, input_pack_sha}:
                raise cm.NWUError(cm.EXIT_CONFLICT, "STALE_ATTEMPT_REJECTED", "TASK_RESULT input_pack_sha256 mismatch")
            if isinstance(tr_doc.get("session_handle"), str) and tr_doc["session_handle"].strip():
                tr_session_handle = tr_doc["session_handle"].strip()
            tr_rel_recorded = tr_path.relative_to(cm.resolve_real(batch_dir)).as_posix()

        now = cm.utc_now_iso()
        new_bs = copy.deepcopy(bs_doc)
        new_bs.setdefault("w3_translator_sessions", [])
        chunk_translator_sessions: list[str] = []
        for cand_sess in (tr_session_handle, cobj.get("worker_session_ref"), getattr(args, "session", None)):
            if isinstance(cand_sess, str) and cand_sess.strip():
                cs = cand_sess.strip()
                if cs not in chunk_translator_sessions:
                    chunk_translator_sessions.append(cs)
                if cs not in new_bs["w3_translator_sessions"]:
                    new_bs["w3_translator_sessions"].append(cs)
        if not chunk_translator_sessions:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "MISSING_W3_TRANSLATOR_SESSION",
                "batch.py w3-record requires a non-empty --session, worker_session_ref, or TASK_RESULT.session_handle",
            )

        tx_targets: list[tuple[Path, bytes | None]] = []
        feedback_added = 0

        if target_status == "validated":
            vrcpt = (cobj.get("metrics") or {}).get("validator_receipt") if isinstance(cobj.get("metrics"), dict) else None
            if (
                not isinstance(vrcpt, dict)
                or vrcpt.get("lane_generation") != live_gen
                or vrcpt.get("attempt_id") != attempt_id
                or vrcpt.get("input_pack_sha256") != input_pack_sha
                or not isinstance(vrcpt.get("output_sha256"), str)
                or not cm.HEX64_RE.match(vrcpt["output_sha256"])
            ):
                raise cm.NWUError(
                    cm.EXIT_GATE_BLOCKED,
                    "W3_CHUNK_NOT_VALIDATED_BY_GATE",
                    f"Chunk {cid} cannot be recorded as validated without passing integrity.py validate-w3-chunk for lane_generation={live_gen}, attempt_id={attempt_id}, input_pack_sha256={input_pack_sha}",
                )
            cont_stale, cont_reason = cm.check_w3_continuity_stale(chunks, tidx, live_gen)
            if cont_stale:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "W3_CONTINUITY_STALE",
                    f"Chunk {cid} cannot be recorded as validated because continuity pin is stale: {cont_reason}",
                )
            out_rel = cobj.get("output_relpath")
            if not isinstance(out_rel, str):
                raise cm.NWUError(cm.EXIT_CONFLICT, "CHUNK_OUTPUT_MISSING", f"Chunk {cid} has no output_relpath")
            out_p = cm.assert_no_junction_escape(batch_dir / out_rel, batch_dir / "staging")
            if not out_p.is_file():
                raise cm.NWUError(cm.EXIT_IO, "CHUNK_OUTPUT_MISSING", f"Chunk output missing on disk: {out_rel}")
            live_out_sha = cm.sha256_file(out_p)
            validated_sha = vrcpt["output_sha256"]
            cli_out_sha = getattr(args, "output_sha", None)
            if live_out_sha != validated_sha or (cli_out_sha is not None and cli_out_sha != validated_sha):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "CHUNK_OUTPUT_SHA_MISMATCH",
                    f"Chunk {cid} output SHA does not match validate-w3-chunk receipt (validated={validated_sha}, live={live_out_sha}, cli={cli_out_sha})",
                )
            cobj["status"] = "validated"
            cobj["output_sha256"] = validated_sha
            cobj["task_result_relpath"] = tr_rel_recorded
            metrics_obj = dict(cobj.get("metrics") or {})
            metrics_obj["translator_attribution"] = {
                "lane_generation": live_gen,
                "attempt_id": attempt_id,
                "output_sha256": validated_sha,
                "sessions": list(chunk_translator_sessions),
            }
            cobj["metrics"] = metrics_obj

            # Idempotent feedback emission for validated chunk newterms keyed by (batch_id, chunk_id, lane_generation)
            nt_rel = cobj.get("newterms_relpath")
            expected_nt_sha = vrcpt.get("newterms_sha256")
            nt_exists = isinstance(nt_rel, str) and (batch_dir / nt_rel).is_file()
            if expected_nt_sha is None:
                if nt_exists:
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "NEWTERMS_SHA_DRIFT",
                        f"Unvalidated newterms file appeared after validation for {cid}: {nt_rel}",
                    )
            else:
                if not nt_exists:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "NEWTERMS_SHA_DRIFT", f"Validated newterms file missing for {cid}: {nt_rel}")
                nt_p = cm.assert_no_junction_escape(batch_dir / str(nt_rel), batch_dir / "staging")
                nt_bytes = cm.read_bytes_strict(nt_p)
                if cm.sha256_bytes(nt_bytes) != expected_nt_sha:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "NEWTERMS_SHA_DRIFT", f"Newterms SHA drift on w3-record for {cid}: {nt_rel}")
                parsed_nt = _parse_newterms_tsv_bytes_readonly(nt_bytes)
                if parsed_nt and not cobj.get("feedback_emitted"):
                    fb_id = f"W3NT_{batch_id}_g{live_gen}_{cid}"
                    samples = [x["source"] for x in parsed_nt[:5]]
                    suffix = "..." if len(parsed_nt) > 5 else ""
                    fb_item = {
                        "feedback_id": fb_id,
                        "source_stage": "W3_DIRECT",
                        "target_stage": "W4",
                        "status": "PENDING",
                        "summary": f"W3_DIRECT discovered {len(parsed_nt)} candidate term(s): {', '.join(samples)}{suffix}",
                        "batch_id": batch_id,
                        "chunk_id": cid,
                        "w3_lane_generation": live_gen,
                        "newterms_count": len(parsed_nt),
                        "sample_terms": samples,
                        "created_at": now,
                    }
                    qpath = batch_dir / "staging" / "WORKFLOW_FEEDBACK_QUEUE.jsonl"
                    qbytes, added_cnt, _ = cm.prepare_idempotent_feedback_queue_bytes(qpath, batch_dir, [fb_item])
                    if added_cnt > 0:
                        tx_targets.append((qpath, qbytes))
                        feedback_added = added_cnt
                    cobj["feedback_emitted"] = True
        else:
            cobj["status"] = "failed"
            cobj["output_sha256"] = None
            cobj["newterms_sha256"] = None
            cobj["metrics"] = None
            cobj["task_result_relpath"] = tr_rel_recorded
            new_bs["w3_merged_raw0_sha"] = None
            new_bs["w3_merged_chunks_fingerprint"] = None
            for dc in chunks[tidx + 1:]:
                if dc.get("lane_generation") != live_gen or dc.get("status") not in {"claimed", "validated"}:
                    continue
                d_metrics = dict(dc.get("metrics") or {}) if isinstance(dc.get("metrics"), dict) else {}
                d_pin = d_metrics.get("continuity_pin") if isinstance(d_metrics.get("continuity_pin"), dict) else {}
                d_seam = d_pin.get("seam_mode")
                d_prov = [str(p.get("chunk_id") or "") for p in (d_pin.get("provisional_newterms_pins") or []) if isinstance(p, dict)]
                if d_seam in {"validated_vi_tail", "continuous_session_in_order"} or d_pin.get("provisional_newterms_digest_sha256") is not None or cid in d_prov:
                    d_metrics["continuity_stale"] = True
                    d_metrics["continuity_stale_reason"] = f"upstream chunk {cid} recorded failed"
                    dc["metrics"] = d_metrics

        cobj["updated_at"] = now
        new_bs["w3_chunks"] = chunks
        new_bs["updated_at"] = now
        bs_errs = vs.validate_json_schema(new_bs, vs.load_schema(cm.schemas_dir(workspace), "BATCH_STATE.schema.json"))
        bs_errs.extend(vs.validate_batch_state_invariants(new_bs))
        if bs_errs:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_BATCH_STATE", bs_errs[0], {"errors": bs_errs})

        manifest_doc = {
            "schema_version": 1,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "w3_lane": "agent_direct",
            "w3_lane_generation": live_gen,
            "chunks": chunks,
            "updated_at": now,
        }
        tx_targets.append((batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)))
        tx_targets.append((batch_dir / "staging" / "w3_chunks" / "W3_MANIFEST.json", cm.dump_json_bytes(manifest_doc)))

        tx = cm.execute_write_ahead_transaction(
            novel_dir, batch_dir / "history", operation="batch.w3-record", batch_id=batch_id, targets=tx_targets
        )
        return {
            "status": "OK",
            "operation": "batch.w3-record",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "chunk_id": cid,
            "attempt_id": attempt_id,
            "w3_lane_generation": live_gen,
            "chunk_status": cobj["status"],
            "feedback_items_added": feedback_added,
            "recovered_intents": recovered,
            "transaction": tx,
        }


# ---------------------------------------------------------------------------
# Subcommand: scan-adoption-inputs (Read-Only Project Adoption Inventory & 4-Bucket Triage)
# ---------------------------------------------------------------------------

_ADOPTION_PRONOUN_STYLE_KEYS = frozenset({
    "pronoun", "pronouns", "addressing", "address_form", "address_forms", "xung_ho", "xưng hô",
    "relationship", "relationships", "speaker", "addressee", "listener", "chapter_range", "style", "voice", "register",
})
_ADOPTION_LORE_CONT_KEYS = frozenset({
    "character", "characters", "cast", "faction", "factions", "lore", "world", "worldbuilding",
    "continuity", "timeline", "arc", "arcs", "location", "locations", "skill", "skills", "realm", "realms", "rules", "errors",
})
_XML_DANGEROUS_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


def _inspect_structured_adoption(ext: str, text: str) -> tuple[str | None, list[str], list[str]]:
    """Stdlib-only, XXE-safe structural sniff for arbitrary .json/.xml adoption inputs -> existing 3 canonical targets."""
    if ext not in {".json", ".xml"} or not text:
        return None, [], []
    if ext == ".xml" and _XML_DANGEROUS_RE.search(text):
        return "xml_unsafe_dtd", [], ["XML_DOCTYPE_OR_ENTITY_REJECTED"]
    if len(text) > 2_000_000:
        return ("xml_needs_review" if ext == ".xml" else "json_needs_review"), [], ["STRUCTURED_FILE_TOO_LARGE_FOR_SNIFF"]
    warnings: list[str] = []
    tokens: set[str] = set()
    has_src_tgt_pair = False

    if ext == ".json":
        try:
            doc = json.loads(text)
        except Exception:
            return "json_needs_review", [], ["MALFORMED_JSON"]
        stack: list[Any] = [doc]
        visited = 0
        while stack and visited < 1500:
            cur = stack.pop()
            visited += 1
            if isinstance(cur, dict):
                lkeys = {str(k).strip().casefold() for k in cur}
                tokens.update(lkeys)
                if ({"source", "target"} <= lkeys) or ({"src", "dst"} <= lkeys) or ({"original", "translated"} <= lkeys) or ({"term", "translation"} <= lkeys):
                    has_src_tgt_pair = True
                for v in list(cur.values())[:64]:
                    if isinstance(v, (dict, list)):
                        stack.append(v)
            elif isinstance(cur, list):
                for item in cur[:64]:
                    if isinstance(item, (dict, list)):
                        stack.append(item)
    else:
        try:
            root = ET.fromstring(text.lstrip("\ufeff"))
        except Exception:
            return "xml_needs_review", [], ["MALFORMED_XML"]
        elem_cnt = 0
        for elem in root.iter():
            elem_cnt += 1
            if elem_cnt > 3000:
                break
            tag = elem.tag.split("}", 1)[-1].strip().casefold()
            tokens.add(tag)
            attr_keys = {k.split("}", 1)[-1].strip().casefold() for k in elem.attrib}
            tokens.update(attr_keys)
            child_tags = {ch.tag.split("}", 1)[-1].strip().casefold() for ch in elem}
            combined_local = attr_keys | child_tags
            if ({"source", "target"} <= combined_local) or ({"src", "dst"} <= combined_local) or ({"original", "translated"} <= combined_local) or ({"term", "translation"} <= combined_local) or (tag == "tu" and "tuv" in child_tags):
                has_src_tgt_pair = True

    targets: list[str] = []
    is_glossary = has_src_tgt_pair or bool(tokens & {"glossary", "terms", "termbase", "dictionary", "tu", "tuv"})
    is_pronoun_style = bool(tokens & _ADOPTION_PRONOUN_STYLE_KEYS)
    is_lore_cont = bool(tokens & _ADOPTION_LORE_CONT_KEYS)
    if is_glossary or bool(tokens & {"character", "characters", "cast", "faction", "factions", "location", "locations", "skill", "skills"}):
        targets.append("MASTER_GLOSSARY.json")
    if is_pronoun_style:
        targets.append("CANON_STYLE.md")
    if is_lore_cont:
        targets.append("DOMAIN_ERRORS_AND_LORE.md")

    if is_glossary and not (is_pronoun_style or is_lore_cont):
        return ("glossary_xml" if ext == ".xml" else "glossary_json"), targets, warnings
    if is_pronoun_style or is_lore_cont:
        return ("continuity_xml" if ext == ".xml" else "continuity_json"), targets, warnings
    return None, targets, warnings


def _classify_adoption_file(path: Path, raw_bytes: bytes) -> dict[str, Any]:
    name_low = path.name.casefold()
    ext = path.suffix.lower()
    sha = cm.sha256_bytes(raw_bytes)
    size = len(raw_bytes)

    if size == 0 or ext in {".tmp", ".bak", ".log", ".ds_store"} or name_low.startswith("~$"):
        return {
            "path": str(path),
            "name": path.name,
            "bytes": size,
            "sha256": sha,
            "encoding": "empty" if size == 0 else "noise",
            "artifact_type": "noise",
            "recommended_bucket": "DISCARD_NOISE",
            "reason": "Empty or temporary/backup file",
        }

    encoding = "binary"
    text = ""
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            cand = raw_bytes.decode(enc, errors="strict")
            if "\ufffd" not in cand:
                encoding = enc
                text = cand
                break
        except UnicodeDecodeError:
            continue

    lines = text.splitlines() if text else []
    cjk_cnt = cm.count_cjk_chars(text) if text else 0
    vi_cnt = len(cm.VI_DIACRITIC_RE.findall(text)) if text else 0
    vi_ch_headings = sum(1 for ln in lines if cm.VI_CHAPTER_HEADING_RE.match(ln.strip()))
    cjk_ch_headings = sum(1 for ln in lines if re.match(r"^第\s*[0-9一二三四五六七八九十百千万萬两兩零〇]+\s*[章回话話节節卷]", ln.strip()))

    struct_hint: str | None = None
    mapping_targets: list[str] = []
    struct_warnings: list[str] = []
    if ext in {".json", ".xml"} and encoding != "binary" and text:
        struct_hint, mapping_targets, struct_warnings = _inspect_structured_adoption(ext, text)

    if struct_hint == "xml_unsafe_dtd":
        atype = "xml_unsafe_dtd"
        bucket = "CONFLICT_REVIEW"
        reason = "Rejected XML containing unsafe DOCTYPE/ENTITY declaration; sanitize before adoption"
    elif struct_hint in {"xml_needs_review", "json_needs_review"} or (ext == ".xml" and encoding == "binary"):
        atype = struct_hint or "xml_needs_review"
        bucket = "CONFLICT_REVIEW"
        reason = "Structured JSON/XML could not be safely parsed or exceeded sniff cap; inspect manually before adoption"
    elif any(k in name_low for k in ("glossary", "tu_dien", "tudien", "term", "dict", "name")) or struct_hint in {"glossary_json", "glossary_xml"}:
        atype = "glossary"
        xml_struct_ok = (ext != ".xml") or (struct_hint in {"glossary_xml", "continuity_xml"})
        bucket = "ADOPT" if (ext in {".json", ".xml", ".csv", ".tsv", ".txt"} and encoding != "binary" and xml_struct_ok) else "QUARANTINE_REFERENCE"
        if not mapping_targets:
            mapping_targets = ["MASTER_GLOSSARY.json"]
        reason = "Detected legacy glossary/terminology asset (requires schema normalization into MASTER_GLOSSARY.json & Stop 1 conflict review)"
    elif any(k in name_low for k in ("skill", "prompt", "agent")) and ext in {".md", ".txt", ".yaml", ".yml", ".json"}:
        atype = "skill_or_prompt"
        bucket = "QUARANTINE_REFERENCE"
        reason = "Detected existing skill/prompt instruction asset; review conflicts before merging into novel rules"
    elif struct_hint in {"continuity_json", "continuity_xml"}:
        atype = struct_hint
        bucket = "ADOPT"
        reason = f"Detected structured continuity/character/pronoun data; map into existing {', '.join(mapping_targets)} via new-adoption (zero parallel DB)"
    elif any(k in name_low for k in ("style", "pronoun", "xung_ho", "canon", "voice", "rule")):
        atype = "style_rules"
        bucket = "ADOPT" if encoding != "binary" else "QUARANTINE_REFERENCE"
        reason = "Detected style/pronoun guidance document"
    elif any(k in name_low for k in ("error", "issue", "lesson", "bug", "qa")):
        atype = "error_log"
        bucket = "QUARANTINE_REFERENCE"
        reason = "Historical error/QA notes; review before promoting to DOMAIN_ERRORS_AND_LORE.md"
    elif any(k in name_low for k in ("lore", "wiki", "world", "char", "nhan_vat")):
        atype = "lore_doc"
        bucket = "QUARANTINE_REFERENCE"
        reason = "Reference world/character dossier"
    else:
        neg_posted_re = re.compile(
            r"(?:^|[^a-z0-9])(not[_ -]?posted|non[_ -]?posted|not[_ -]?published|non[_ -]?published|unposted|unpublished|chua[_ -]?dang|chưa\s+đăng|draft|wip|ban[_ -]?nhap|bản\s+nháp)(?:$|[^a-z0-9])",
            re.IGNORECASE,
        )
        pos_posted_re = re.compile(
            r"(?:^|[^a-z0-9])(posted|published|da[_ -]?dang|đã\s+đăng)(?:$|[^a-z0-9])",
            re.IGNORECASE,
        )
        has_neg_posted = bool(neg_posted_re.search(name_low))
        name_wo_neg = neg_posted_re.sub(" ", name_low)
        has_pos_posted = bool(pos_posted_re.search(name_wo_neg))

        if (cjk_ch_headings >= 2 or (cjk_cnt > 100 and vi_cnt < 20)) and not has_pos_posted:
            atype = "raw_source"
            bucket = "ADOPT"
            reason = f"Detected Chinese raw source text ({cjk_ch_headings} CJK chapter headings, {cjk_cnt} CJK chars)"
        elif has_neg_posted and has_pos_posted and (vi_ch_headings >= 1 or vi_cnt > 50):
            atype = "ambiguous_posted_status"
            bucket = "CONFLICT_REVIEW"
            reason = (
                f"Filename mixes both draft/unposted and posted markers ({vi_ch_headings} headings); "
                "confirm exact published status during Stop 1 Grilling"
            )
        elif has_neg_posted and (vi_ch_headings >= 1 or vi_cnt > 50):
            atype = "translated_draft_unposted"
            bucket = "ADOPT"
            reason = (
                f"Detected existing Vietnamese draft/unposted chapters ({vi_ch_headings} headings); "
                "adopt as editable draft/reference — do NOT auto-lock as ADOPTED_EXTERNAL_POSTED without user confirmation"
            )
        elif has_pos_posted and (vi_ch_headings >= 1 or vi_cnt > 50):
            atype = "posted_chapters_candidate"
            bucket = "ADOPT"
            reason = (
                f"Candidate POSTED Vietnamese chapters ({vi_ch_headings} headings) — confirm exact published range "
                "before locking ADOPTED_EXTERNAL_POSTED"
            )
        elif vi_ch_headings >= 2 or (any(k in name_low for k in ("ban_dich", "reader", "hako")) and vi_cnt > 50):
            atype = "translated_draft_unposted"
            bucket = "ADOPT"
            reason = (
                f"Detected existing Vietnamese translation chapters ({vi_ch_headings} headings) without explicit POSTED marker; "
                "adopt as editable draft/reference — do NOT auto-lock as ADOPTED_EXTERNAL_POSTED without user confirmation"
            )
        elif vi_cnt > 50 and cjk_cnt < vi_cnt:
            atype = "sample_translation"
            bucket = "ADOPT"
            reason = "Detected Vietnamese sample translation for voice calibration"
        elif encoding == "binary":
            atype = "unknown"
            bucket = "QUARANTINE_REFERENCE"
            reason = "Binary or non-UTF8/GB18030 file; quarantine for manual inspection"
        else:
            atype = "unknown"
            bucket = "CONFLICT_REVIEW"
            reason = "Unclassified text file; inspect during Stop 1 Grilling"

    out_rec: dict[str, Any] = {
        "path": str(path),
        "name": path.name,
        "bytes": size,
        "sha256": sha,
        "encoding": encoding,
        "line_count": len(lines),
        "cjk_chars": cjk_cnt,
        "vi_diacritics": vi_cnt,
        "vi_chapter_headings": vi_ch_headings,
        "artifact_type": atype,
        "recommended_bucket": bucket,
        "reason": reason,
    }
    if mapping_targets:
        out_rec["mapping_targets"] = mapping_targets
    if struct_warnings:
        out_rec["warnings"] = struct_warnings
    return out_rec


def cmd_scan_adoption_inputs(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Read-only inventory and 4-bucket triage for Project Adoption (/new for in-progress zh->vi novels)."""
    raw_paths: list[str] = list(args.paths or [])
    if not raw_paths:
        raise cm.NWUError(cm.EXIT_USAGE, "EMPTY_ADOPTION_PATHS", "--paths requires at least one file or directory")

    files_to_scan: list[Path] = []
    seen_real: set[str] = set()
    for rp in raw_paths:
        p = cm.check_input_path(rp, workspace)
        if not p.exists():
            raise cm.NWUError(cm.EXIT_IO, "ADOPTION_PATH_NOT_FOUND", f"Adoption input path not found: {rp}")
        if p.is_file():
            nc = os.path.normcase(os.fspath(p))
            if nc not in seen_real:
                seen_real.add(nc)
                files_to_scan.append(p)
        elif p.is_dir():
            for dp, dnames, fnames in os.walk(p, topdown=True, followlinks=False):
                dnames[:] = sorted(d for d in dnames if d not in {".git", "__pycache__"})
                for fn in sorted(fnames):
                    fp = Path(dp) / fn
                    if fp.is_symlink():
                        continue
                    fp_real = cm.assert_no_junction_escape(fp, p)
                    nc = os.path.normcase(os.fspath(fp_real))
                    if nc not in seen_real:
                        seen_real.add(nc)
                        files_to_scan.append(fp_real)

    inventory: list[dict[str, Any]] = []
    bucket_counts: dict[str, int] = {
        "ADOPT": 0,
        "CONFLICT_REVIEW": 0,
        "QUARANTINE_REFERENCE": 0,
        "DISCARD_NOISE": 0,
    }
    digest_entries: list[dict[str, Any]] = []
    for fp in sorted(files_to_scan, key=lambda x: os.path.normcase(os.fspath(x))):
        raw_b = cm.read_bytes_strict(fp)
        rec = _classify_adoption_file(fp, raw_b)
        inventory.append(rec)
        bucket_counts[rec["recommended_bucket"]] = bucket_counts.get(rec["recommended_bucket"], 0) + 1
        digest_entries.append({"name": rec["name"], "bytes": rec["bytes"], "sha256": rec["sha256"]})

    manifest_sha = cm.sha256_bytes(
        json.dumps(digest_entries, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    )
    return {
        "status": "OK",
        "operation": "batch.scan-adoption-inputs",
        "read_only": True,
        "file_count": len(inventory),
        "bucket_counts": bucket_counts,
        "input_manifest_sha256": manifest_sha,
        "adoption_policy_note": (
            "Ingest raw source + existing translations + glossary/style/rules/skills together, "
            "and explicitly distinguish translated-unposted drafts from chapters actually POSTED online "
            "(NEVER default all old external translations to ADOPTED_EXTERNAL_POSTED)."
        ),
        "files": inventory,
    }


# ---------------------------------------------------------------------------
# Subcommands: preset-list & preset-scaffold (user_config/presets/genres/)
# ---------------------------------------------------------------------------

def cmd_preset_list(workspace: Path, _args: argparse.Namespace) -> dict[str, Any]:
    """List tracked and personal user_config/presets/genres/ presets (precedence: user > tracked; fail-closed if tracked dir missing/empty)."""
    ws_real = cm.resolve_real(workspace)
    tracked_dir = ws_real / "presets" / "genres"
    if not tracked_dir.is_dir():
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "MISSING_PRESETS_DIR",
            f"Tracked genre presets directory missing: {tracked_dir}. Point --workspace / NWU_ROOT to a full NWU workspace.",
        )
    tracked_files = [fp for fp in sorted(tracked_dir.glob("*.md")) if cm.SAFE_GENRE_SLUG_RE.match(fp.stem)]
    if not tracked_files:
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "EMPTY_PRESETS_DIR",
            f"Tracked genre presets directory contains 0 valid *.md presets: {tracked_dir}.",
        )
    presets = cm.list_available_genre_presets(workspace)
    return {
        "status": "OK",
        "operation": "batch.preset-list",
        "precedence": "user_config/presets/genres > presets/genres",
        "count": len(presets),
        "presets": presets,
    }


def cmd_preset_scaffold(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Create a personal reusable zh->vi genre preset under git-ignored user_config/presets/genres/."""
    scope = str(getattr(args, "scope", "user") or "user")
    if scope != "user":
        raise cm.NWUError(
            cm.EXIT_GATE_BLOCKED,
            "TRACKED_PRESET_REQUIRES_TIER3_HUMAN_REVIEW",
            "preset-scaffold only supports --scope user; shared presets/genres/ require Tier-3 human-reviewed patch or PR",
        )
    slug = cm.validate_genre_slug(str(args.slug).strip(), "--slug")
    from_slug = getattr(args, "from_slug", None)

    ws_real = cm.resolve_real(workspace)
    uc_dir = ws_real / "user_config"
    if uc_dir.exists() or uc_dir.is_symlink():
        uc_dir = cm.assert_no_junction_escape(uc_dir, ws_real)
    genres_dir = uc_dir / "presets" / "genres"
    genres_dir.mkdir(parents=True, exist_ok=True)
    genres_real = cm.assert_no_junction_escape(genres_dir, ws_real)
    dst_path = cm.check_output_path(genres_real / f"{slug}.md", genres_real, ws_real)
    if dst_path.exists():
        raise cm.NWUError(cm.EXIT_CONFLICT, "PRESET_ALREADY_EXISTS", f"Personal preset already exists: user_config/presets/genres/{slug}.md")

    if from_slug:
        base_slug = cm.validate_genre_slug(str(from_slug).strip(), "--from")
        base_path, base_origin = cm.resolve_genre_preset(ws_real, base_slug)
        content_bytes = cm.read_bytes_strict(base_path)
    else:
        base_slug = None
        base_origin = None
        content_bytes = (
            f"# Personal zh -> vi Genre Preset: `{slug}`\n\n"
            "## 1. [HARD] Invariants\n"
            "- Keep locked glossary names, pair-wise pronouns, and numeric scales (`万/亿/成`) exact.\n\n"
            "## 2. [DEFAULT] Register & Prose Voice\n"
            "- Natural literary Vietnamese tuned to this sub-genre.\n\n"
            "## 3. [STYLE_OPTION] Editorial Locks (Decide at /new)\n"
            "- Define genre-specific addressing and terminology defaults.\n\n"
            "## 4. [EXCEPTION] Artistic-Intent Guards\n"
            "- Preserve intentional colloquialisms, irony, or fractured dialogue.\n"
        ).encode("utf-8")

    sha = cm.atomic_write_bytes(dst_path, content_bytes, verify_readback=True)
    return {
        "status": "OK",
        "operation": "batch.preset-scaffold",
        "scope": "user",
        "slug": slug,
        "from_slug": base_slug,
        "from_origin": base_origin,
        "relpath": dst_path.relative_to(ws_real).as_posix(),
        "sha256": sha,
        "bytes": len(content_bytes),
    }


def cmd_release_hold(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Release HOLD chapters back into releasable_chapters, marking stale if authority advanced."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    chapters = cm.parse_chapter_selection(args.chapters)
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)

    with cm.novel_commit_lock(novel_dir) as recovered:
        _require_batch_dir_inside_lock(batch_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        active_set = set(bs_doc["active_chapters"])
        invalid = [ch for ch in chapters if ch not in active_set]
        if invalid:
            raise cm.NWUError(cm.EXIT_CONFLICT, "CHAPTERS_NOT_ACTIVE", f"Chapters not in active_chapters: {invalid}")

        live_auth_ver = cm.get_live_authority_version(novel_dir)
        new_bs = copy.deepcopy(bs_doc)
        hold_set = set(new_bs["chapters_hold"])
        rel_set = set(new_bs["releasable_chapters"])
        stale_on_release: list[int] = []
        pending_on_release: list[int] = []

        for ch in chapters:
            ch_key = str(ch)
            entry = new_bs["chapters"][ch_key]
            if entry["state"] != "hold":
                raise cm.NWUError(cm.EXIT_CONFLICT, "CHAPTER_NOT_ON_HOLD", f"Chapter {ch} is in state {entry['state']!r}, not 'hold'")
            hold_set.discard(ch)
            rel_set.add(ch)
            entry["hold_receipt_ref"] = None
            if entry["reviewed_authority_version"] < live_auth_ver:
                entry["state"] = "stale"
                stale_on_release.append(ch)
            else:
                entry["state"] = "pending"
                pending_on_release.append(ch)

        new_bs["chapters_hold"] = sorted(hold_set)
        new_bs["releasable_chapters"] = sorted(rel_set)
        new_bs["authority_version"] = max(new_bs["authority_version"], live_auth_ver)
        new_bs["updated_at"] = cm.utc_now_iso()

        bs_errs = vs.validate_batch_state_invariants(new_bs)
        if bs_errs:
            raise cm.NWUError(cm.EXIT_CONFLICT, "BATCH_STATE_INVARIANT", bs_errs[0], {"errors": bs_errs})

        tx = cm.execute_write_ahead_transaction(
            novel_dir,
            batch_dir / "history",
            operation="batch.release-hold",
            batch_id=batch_id,
            targets=[(batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs))],
        )
        return {
            "status": "OK",
            "operation": "batch.release-hold",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "released_chapters": chapters,
            "stale_chapters": sorted(stale_on_release),
            "pending_chapters": sorted(pending_on_release),
            "live_authority_version": live_auth_ver,
            "recovered_intents": recovered,
            "transaction": tx,
        }


def cmd_glossary_query(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Safely query MASTER_GLOSSARY.json + NEGATIVE_KEEP guards with path containment, SHA lock, and deterministic cursor."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    scope_filter = str(getattr(args, "scope", "all") or "all")
    raw_limit = getattr(args, "limit", None)
    limit = 50 if raw_limit is None else int(raw_limit)
    if limit < 1 or limit > 500:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_LIMIT", f"--limit must be within 1..500, got {limit}")

    exp_sha = getattr(args, "expected_authority_sha", None)
    if exp_sha is not None and not cm.HEX64_RE.match(exp_sha):
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_AUTHORITY_SHA", "--expected-authority-sha must be 64 lowercase hex characters")

    query_str = getattr(args, "query", None)
    query_norm = str(query_str).strip() if isinstance(query_str, str) else ""
    cat_raw = getattr(args, "category", None)
    cat_filter = str(cat_raw).strip().lower() if isinstance(cat_raw, str) else ""

    text_blob: str | None = None
    text_sha = ""
    raw_tf = getattr(args, "text_file", None)
    if raw_tf is not None:
        tf_path = cm.check_input_path(raw_tf, workspace, novel_id=novel_id)
        if not tf_path.is_file():
            raise cm.NWUError(cm.EXIT_IO, "TEXT_FILE_NOT_FOUND", f"--text-file not found: {raw_tf}")
        text_bytes = cm.read_bytes_strict(tf_path)
        text_sha = cm.sha256_bytes(text_bytes)
        text_blob = cm.read_utf8_strict(tf_path)

    mg_path = novel_dir / "MASTER_GLOSSARY.json"
    if not mg_path.is_file():
        raise cm.NWUError(cm.EXIT_IO, "MASTER_GLOSSARY_MISSING", f"Missing MASTER_GLOSSARY.json for novel {novel_id}")
    mg_bytes = cm.read_bytes_strict(mg_path)
    auth_sha = cm.sha256_bytes(mg_bytes)
    if exp_sha is not None and exp_sha != auth_sha:
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "STALE_AUTHORITY",
            f"MASTER_GLOSSARY.json SHA mismatch: expected {exp_sha}, live {auth_sha}",
            {
                "query_status": "STALE",
                "expected_authority_sha": exp_sha,
                "live_authority_sha": auth_sha,
            },
        )

    mg_doc = cm.strict_json_loads(mg_bytes.decode("utf-8", errors="strict"))
    terms = [t for t in (mg_doc.get("terms") or []) if isinstance(t, dict)]
    nk_all = cm.read_negative_keep(workspace, novel_dir)
    nk_by_source: dict[str, list[dict[str, Any]]] = {}
    for nk in nk_all:
        sx = str(nk.get("source_exact") or "").strip()
        if sx:
            nk_by_source.setdefault(sx, []).append(nk)

    matches: list[dict[str, Any]] = []
    q_cf = query_norm.casefold()
    for term in terms:
        if scope_filter != "all" and str(term.get("scope") or "") != scope_filter:
            continue
        if cat_filter:
            t_cat = str(term.get("category") or "").strip().lower()
            if not (t_cat == cat_filter or t_cat.startswith(cat_filter + ".")):
                continue
        src = str(term.get("source") or "").strip()
        variants = [str(v).strip() for v in (term.get("source_variants") or []) if str(v).strip()]
        all_vars = ([src] if src else []) + [v for v in variants if v != src]
        if query_norm:
            tid = str(term.get("canonical_id") or term.get("term_id") or "").strip()
            tgt = str(term.get("target") or "").strip()
            if not (q_cf in tid.casefold() or q_cf in tgt.casefold() or any(q_cf in v.casefold() for v in all_vars)):
                continue
        if text_blob is not None:
            if not any(v in text_blob for v in all_vars):
                continue
        linked_nk: list[dict[str, Any]] = []
        for v in all_vars:
            linked_nk.extend(nk_by_source.get(v, []))
        matches.append({"term": term, "negative_keep": linked_nk})

    nk_path_q = novel_dir / "NEGATIVE_KEEP.jsonl"
    nk_sha_q = cm.sha256_file(nk_path_q) if nk_path_q.is_file() else ("0" * 64)
    sig_payload = {
        "novel_id": novel_id,
        "query": query_norm,
        "category": cat_filter,
        "text_sha": text_sha,
        "scope": scope_filter,
        "authority_sha256": auth_sha,
        "negative_keep_sha256": nk_sha_q,
    }
    cursor_token = cm.sha256_bytes(cm.dump_json_bytes(sig_payload))[:16]
    offset = 0
    raw_cursor = getattr(args, "cursor", None)
    if raw_cursor is not None:
        m_cur = re.fullmatch(r"([0-9a-f]{16}):(\d+)", str(raw_cursor).strip())
        if not m_cur or m_cur.group(1) != cursor_token:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "INVALID_OR_STALE_CURSOR",
                "Cursor does not match query signature or live MASTER_GLOSSARY authority SHA",
                {"expected_cursor_prefix": cursor_token, "live_authority_sha": auth_sha},
            )
        offset = int(m_cur.group(2))
        if (len(matches) == 0 and offset > 0) or (len(matches) > 0 and offset >= len(matches)):
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "INVALID_OR_STALE_CURSOR",
                f"Cursor offset {offset} out of range for total matches {len(matches)}",
            )

    page = matches[offset : offset + limit]
    next_off = offset + len(page)
    truncated = next_off < len(matches)
    next_cursor = f"{cursor_token}:{next_off}" if truncated else None
    query_status = "PARTIAL_CURSOR" if truncated else ("OK" if matches else "NO_HIT")

    return {
        "status": "OK",
        "operation": "batch.glossary-query",
        "novel_id": novel_id,
        "query_status": query_status,
        "authority_sha256": auth_sha,
        "authority_version": cm.get_live_authority_version(novel_dir),
        "total_matches": len(matches),
        "returned_count": len(page),
        "offset": offset,
        "limit": limit,
        "truncated": truncated,
        "next_cursor": next_cursor,
        "results": page,
    }


_GATE_STATUS_ORDER = ("DECISION_REQUIRED", "PROPOSED_CHANGE", "KEEP", "UNCHANGED")
_GATE_STATUS_ALIASES = {
    "DECISION_REQUIRED": "DECISION_REQUIRED",
    "NEED_DECISION": "DECISION_REQUIRED",
    "CONFLICT": "DECISION_REQUIRED",
    "HOLD": "DECISION_REQUIRED",
    "ESCALATE": "DECISION_REQUIRED",
    "PROPOSED_CHANGE": "PROPOSED_CHANGE",
    "FIX": "PROPOSED_CHANGE",
    "PATCH": "PROPOSED_CHANGE",
    "UPDATE": "PROPOSED_CHANGE",
    "ADD": "PROPOSED_CHANGE",
    "KEEP": "KEEP",
    "UNCHANGED": "UNCHANGED",
    "NO_CHANGE": "UNCHANGED",
    "NOOP": "UNCHANGED",
}


def _norm_gate_item(raw: dict[str, Any], idx: int) -> dict[str, Any]:
    item_id = str(raw.get("id") or raw.get("item_id") or raw.get("finding_id") or raw.get("canonical_id") or raw.get("term_id") or "").strip()
    if (
        not item_id
        or any(ch.isspace() for ch in item_id)
        or "[" in item_id
        or "]" in item_id
        or "-->" in item_id
    ):
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "INVALID_GATE_ITEM",
            f"Gate item #{idx} requires non-empty id without whitespace, '[', ']', or '-->' (got {item_id!r})",
        )
    raw_st = str(raw.get("status") or raw.get("action") or "PROPOSED_CHANGE").strip().upper()
    norm_st = _GATE_STATUS_ALIASES.get(raw_st)
    if norm_st is None:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_GATE_ITEM", f"Gate item {item_id!r} has unsupported status {raw_st!r}")
    location = str(raw.get("location") or "")
    reason = str(raw.get("reason") or "")
    before = str(raw.get("before") or "")
    after = str(raw.get("after") or "")
    return {
        "id": item_id,
        "status": norm_st,
        "location": location,
        "before": before,
        "after": after,
        "reason": reason,
    }


def _parse_items_bytes(raw_bytes: bytes, path: Path) -> list[dict[str, Any]]:
    try:
        raw_txt = raw_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise cm.NWUError(cm.EXIT_IO, "INVALID_UTF8", f"Items file {path} is not valid UTF-8: {exc}") from exc
    st = raw_txt.strip()
    if not st:
        return []
    if st[0] in {"[", "{"}:
        try:
            parsed = cm.strict_json_loads(st)
        except (json.JSONDecodeError, ValueError):
            parsed = None
        if isinstance(parsed, list):
            if not all(isinstance(x, dict) for x in parsed):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_ITEMS_FILE", f"JSON array in {path} must contain only objects")
            return parsed
        if isinstance(parsed, dict) and "items" in parsed:
            raw_list = parsed.get("items")
            if not isinstance(raw_list, list) or not all(isinstance(x, dict) for x in raw_list):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_ITEMS_FILE", f"JSON 'items' in {path} must be an array of objects")
            return raw_list
    out: list[dict[str, Any]] = []
    for lno, ln in enumerate(raw_txt.splitlines(), 1):
        if not ln.strip():
            continue
        try:
            obj = cm.strict_json_loads(ln)
        except (json.JSONDecodeError, ValueError) as exc:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_ITEMS_FILE", f"Invalid JSONL at line {lno} in {path}: {exc}") from exc
        if not isinstance(obj, dict):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_ITEMS_FILE", f"Expected JSON object at line {lno} in {path}")
        out.append(obj)
    return out


def _load_items_json_or_jsonl(path: Path) -> list[dict[str, Any]]:
    return _parse_items_bytes(cm.read_bytes_strict(path), path)


def _render_verbatim_block(item_id: str, field_name: str, value: str) -> list[str]:
    runs = re.findall(r"`+", value)
    max_run = max((len(r) for r in runs), default=2)
    fence_len = max(3, max_run + 1)
    fence = "`" * fence_len
    return [
        f"#### {field_name} <!-- nwu_field:{item_id}:{field_name}:{fence_len} -->",
        f"{fence}nwu-verbatim",
        *value.split("\n"),
        fence,
    ]


def _verify_rendered_gate_report(report_text: str, expected_items: list[dict[str, Any]]) -> None:
    """Post-render deterministic verifier confirming 100% ID coverage, 0 duplicates, and exact verbatim fidelity."""
    lines = report_text.split("\n")
    parsed_items: dict[str, dict[str, Any]] = {}
    parsed_order: list[str] = []
    i = 0
    item_hdr_re = re.compile(r"^### ITEM ([^\s\[]+) \[status=([A-Z_]+)\]$")
    field_hdr_re = re.compile(r"^#### ([A-Z_]+) <!-- nwu_field:(.+):([A-Z_]+):(\d+) -->$")

    current_id: str | None = None
    while i < len(lines):
        ln = lines[i]
        m_item = item_hdr_re.match(ln)
        if m_item:
            iid, ist = m_item.group(1), m_item.group(2)
            if iid in parsed_items:
                raise cm.NWUError(cm.EXIT_CONFLICT, "GATE_REPORT_VERIFICATION_FAILED", f"Duplicate item ID in rendered report: {iid}")
            parsed_items[iid] = {"status": ist, "fields": {}}
            parsed_order.append(iid)
            current_id = iid
            i += 1
            continue
        m_fld = field_hdr_re.match(ln)
        if m_fld:
            fld_name, f_iid, f_name2, flen_str = m_fld.groups()
            if current_id is None or f_iid != current_id or fld_name != f_name2:
                raise cm.NWUError(cm.EXIT_CONFLICT, "GATE_REPORT_VERIFICATION_FAILED", f"Mismatched field header at line {i + 1}")
            fence = "`" * int(flen_str)
            if i + 1 >= len(lines) or lines[i + 1] != f"{fence}nwu-verbatim":
                raise cm.NWUError(cm.EXIT_CONFLICT, "GATE_REPORT_VERIFICATION_FAILED", f"Missing verbatim opening fence for {current_id}.{fld_name}")
            j = i + 2
            collected: list[str] = []
            while j < len(lines) and lines[j] != fence:
                collected.append(lines[j])
                j += 1
            if j >= len(lines):
                raise cm.NWUError(cm.EXIT_CONFLICT, "GATE_REPORT_VERIFICATION_FAILED", f"Unclosed verbatim fence for {current_id}.{fld_name}")
            parsed_items[current_id]["fields"][fld_name] = "\n".join(collected)
            i = j + 1
            continue
        i += 1

    exp_ids = [it["id"] for it in expected_items]
    if len(parsed_order) != len(exp_ids) or set(parsed_order) != set(exp_ids):
        missing = sorted(set(exp_ids) - set(parsed_order))
        extra = sorted(set(parsed_order) - set(exp_ids))
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "GATE_REPORT_VERIFICATION_FAILED",
            f"Rendered report ID mismatch: missing={missing[:5]}, extra={extra[:5]}",
        )
    for exp in expected_items:
        p = parsed_items[exp["id"]]
        if p["status"] != exp["status"]:
            raise cm.NWUError(cm.EXIT_CONFLICT, "GATE_REPORT_VERIFICATION_FAILED", f"Status mismatch on {exp['id']}: {p['status']} != {exp['status']}")
        flds = p["fields"]
        if exp["status"] == "UNCHANGED":
            if "BEFORE" in flds or "AFTER" in flds:
                raise cm.NWUError(cm.EXIT_CONFLICT, "GATE_REPORT_VERIFICATION_FAILED", f"UNCHANGED item {exp['id']} emitted forbidden BEFORE/AFTER block")
            for k_up, k_lo in (("LOCATION", "location"), ("REASON", "reason")):
                if flds.get(k_up) != exp[k_lo]:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "GATE_REPORT_VERIFICATION_FAILED", f"Verbatim mismatch on {exp['id']}.{k_up}")
        else:
            for k_up, k_lo in (("LOCATION", "location"), ("BEFORE", "before"), ("AFTER", "after"), ("REASON", "reason")):
                if flds.get(k_up) != exp[k_lo]:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "GATE_REPORT_VERIFICATION_FAILED", f"Verbatim mismatch on {exp['id']}.{k_up}")


def cmd_render_gate_report(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Deterministic pure renderer + post-render verifier for W2/W4 gate transparency reports."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    stage = str(args.stage).strip().lower()
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=True)

    items_path = cm.check_input_path(args.items, workspace, novel_id=novel_id)
    if not items_path.is_file():
        raise cm.NWUError(cm.EXIT_IO, "ITEMS_FILE_NOT_FOUND", f"--items file not found: {args.items}")
    items_raw_bytes = cm.read_bytes_strict(items_path)
    items_sha = cm.sha256_bytes(items_raw_bytes)
    raw_items = _parse_items_bytes(items_raw_bytes, items_path)
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, r in enumerate(raw_items, 1):
        norm = _norm_gate_item(r, idx)
        if norm["id"] in seen_ids:
            raise cm.NWUError(cm.EXIT_USAGE, "DUPLICATE_GATE_ITEM_ID", f"Duplicate gate item id {norm['id']!r}")
        seen_ids.add(norm["id"])
        items.append(norm)

    raw_out = cm.resolve_real(args.out)
    allowed_out_root = (
        batch_dir / "deliveries"
        if cm.is_within(raw_out, cm.resolve_real(batch_dir / "deliveries"))
        else batch_dir / "staging"
    )
    allowed_out_root.mkdir(parents=True, exist_ok=True)
    out_path = cm.check_output_path(
        args.out,
        allowed_out_root,
        workspace,
        novel_id=novel_id,
        input_paths=[items_path],
    )

    manifest_arg = getattr(args, "manifest_out", None) or (str(out_path) + ".manifest.json")
    manifest_path = cm.check_output_path(
        manifest_arg,
        allowed_out_root,
        workspace,
        novel_id=novel_id,
        input_paths=[items_path, out_path],
    )

    by_status: dict[str, list[dict[str, Any]]] = {st: [] for st in _GATE_STATUS_ORDER}
    for it in items:
        by_status[it["status"]].append(it)

    counts_by_status = {st: len(by_status[st]) for st in _GATE_STATUS_ORDER}
    lines: list[str] = [
        f"# NWU {stage.upper()} Gate Transparency Report — `{novel_id}` / `{batch_id}`",
        "",
        "## Summary & ID Index",
        f"- `total_items`: {len(items)}",
    ]
    for st in _GATE_STATUS_ORDER:
        id_list = ", ".join(it["id"] for it in by_status[st]) if by_status[st] else "(none)"
        lines.append(f"- `{st}` ({len(by_status[st])}): {id_list}")
    lines.append("")

    for st in _GATE_STATUS_ORDER:
        lines.append(f"## Section: {st}")
        lines.append("")
        if not by_status[st]:
            lines.append("_(No items in this section)_")
            lines.append("")
            continue
        for it in by_status[st]:
            lines.append(f"### ITEM {it['id']} [status={it['status']}]")
            lines.extend(_render_verbatim_block(it["id"], "LOCATION", it["location"]))
            if it["status"] != "UNCHANGED":
                lines.extend(_render_verbatim_block(it["id"], "BEFORE", it["before"]))
                lines.extend(_render_verbatim_block(it["id"], "AFTER", it["after"]))
            lines.extend(_render_verbatim_block(it["id"], "REASON", it["reason"]))
            lines.append("")

    rendered_text = "\n".join(lines).rstrip() + "\n"
    _verify_rendered_gate_report(rendered_text, items)
    report_bytes = rendered_text.encode("utf-8")
    report_body_sha = cm.atomic_write_bytes(out_path, report_bytes, verify_readback=True)

    # Double-check readback file against post-render verifier
    readback_text = cm.read_utf8_strict(out_path)
    _verify_rendered_gate_report(readback_text, items)

    input_manifest: list[dict[str, str]] = [
        {"name": items_path.name, "sha256": items_sha},
    ]
    for cand_p in (
        batch_dir / "BATCH_STATE.json",
        batch_dir / "Reader_CURRENT.txt",
        novel_dir / "MASTER_GLOSSARY.json",
        novel_dir / "NEGATIVE_KEEP.jsonl",
    ):
        if cand_p.is_file():
            input_manifest.append({"name": cand_p.name, "sha256": cm.sha256_file(cand_p)})

    ack_snapshot_sha = cm.sha256_bytes(
        cm.dump_json_bytes(
            {
                "novel_id": novel_id,
                "batch_id": batch_id,
                "stage": stage,
                "items_sha256": input_manifest[0]["sha256"],
                "report_body_sha256": report_body_sha,
                "item_ids": [it["id"] for it in items],
            }
        )
    )
    manifest_doc = {
        "schema_version": 1,
        "novel_id": novel_id,
        "batch_id": batch_id,
        "stage": stage,
        "item_count": len(items),
        "counts_by_status": counts_by_status,
        "item_ids": [it["id"] for it in items],
        "report_path": str(out_path),
        "report_body_sha256": report_body_sha,
        "ack_snapshot_sha256": ack_snapshot_sha,
        "input_files": input_manifest,
        "veto_contract": {
            "pre_commit": "reject_in_staging",
            "post_commit": "guarded_delta_or_rollback",
        },
        "verified": True,
        "generated_at": cm.utc_now_iso(),
    }
    manifest_sha = cm.atomic_write_json(manifest_path, manifest_doc)

    return {
        "status": "OK",
        "operation": "batch.render-gate-report",
        "novel_id": novel_id,
        "batch_id": batch_id,
        "stage": stage,
        "item_count": len(items),
        "counts_by_status": counts_by_status,
        "out_path": str(out_path),
        "report_body_sha256": report_body_sha,
        "manifest_path": str(manifest_path),
        "manifest_sha256": manifest_sha,
        "ack_snapshot_sha256": ack_snapshot_sha,
        "verified": True,
    }


_NON_BLIND_STRIP_KEYS = {
    "translator_note",
    "self_review",
    "blind_vi_note",
    "rationale",
    "fixer_note",
    "model_name",
    "author_opinion",
}


_BLIND_REVIEW_ITEM_ALLOWLIST = {
    "finding_id",
    "item_id",
    "id",
    "chapter_id",
    "line",
    "coord_mode",
    "anchor",
    "anchor_ref",
    "category",
    "issue_type",
    "blocking_level",
    "source_term",
    "source",
    "raw0",
    "reader",
    "candidate_target",
    "scene_context",
    "context",
    "snippet",
    "ceo_lock",
    "negative_keep",
    "band",
    "raw0_same_as_reader",
    "scene_cluster_id",
    "input_sha256",
    "reader_readback_sha",
    "risk_flags",
    "family_id",
    "sensitive_keep",
    "w3_seam",
    "negative_space_sample",
}


def _strip_non_blind_fields(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: _strip_non_blind_fields(v)
            for k, v in obj.items()
            if k not in _NON_BLIND_STRIP_KEYS
        }
    if isinstance(obj, list):
        return [_strip_non_blind_fields(x) for x in obj]
    return obj


def cmd_build_review_pkg(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Assemble blind, scene-clustered, compact W4 Independent QA wave packages capped at <=2 concurrent reviewers."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    max_conc = int(getattr(args, "max_concurrent", 1))
    if max_conc not in {1, 2}:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_MAX_CONCURRENT", f"--max-concurrent must be 1 or 2 (hard CEO cap), got {max_conc}")
    raw_wmi = getattr(args, "wave_max_items", None)
    raw_wmb = getattr(args, "wave_max_bytes", None)
    wave_max_items = 120 if raw_wmi is None else int(raw_wmi)
    wave_max_bytes = 180000 if raw_wmb is None else int(raw_wmb)
    scene_radius = int(getattr(args, "scene_radius", 2))
    if wave_max_items < 1 or wave_max_bytes < 512 or scene_radius < 0:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_REVIEW_PKG_BUDGET", "wave budgets must be positive integers and scene-radius >= 0")

    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=True)
    # F08: Retire QA2 (2_PRIMARY_PLUS_REDTEAM / dual reviewers) and enforce independent_qa=OFF guard
    req_topo_pre = str(getattr(args, "review_topology", "auto") or "auto")
    exp_rev_pre = getattr(args, "expected_reviewers", None)
    if req_topo_pre in {"redteam", "disjoint"} or (exp_rev_pre is not None and int(exp_rev_pre) >= 2) or max_conc >= 2:
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "QA2_RETIRED",
            "QA2 / dual-reviewer topologies (redteam/disjoint/expected_reviewers=2/max_concurrent=2) are retired (F08); use 1 Independent QA (--review-topology auto|single|serial, --expected-reviewers 1, --max-concurrent 1). Historical QA2 receipts remain read-only compatible in check-a51.",
        )
    bs_brp = cm.load_batch_state(workspace, batch_dir)
    if bs_brp.get("qa_mode") == "light_mode" or bs_brp.get("independent_qa_enabled") is False:
        raise cm.NWUError(
            cm.EXIT_GATE_BLOCKED,
            "INDEPENDENT_QA_DISABLED",
            f"Batch {batch_id} has Independent QA OFF (qa_mode={bs_brp.get('qa_mode')!r}, independent_qa_enabled={bs_brp.get('independent_qa_enabled')!r}); refusing to build Independent QA review package.",
        )
    items_path = cm.check_input_path(args.items, workspace, novel_id=novel_id)
    if not items_path.is_file():
        raise cm.NWUError(cm.EXIT_IO, "ITEMS_FILE_NOT_FOUND", f"--items file not found: {args.items}")
    items_raw_bytes = cm.read_bytes_strict(items_path)
    items_sha = cm.sha256_bytes(items_raw_bytes)
    raw_items = _parse_items_bytes(items_raw_bytes, items_path)

    staging_root = batch_dir / "staging"
    staging_root.mkdir(parents=True, exist_ok=True)
    out_dir = cm.check_output_path(
        args.out_dir,
        staging_root,
        workspace,
        novel_id=novel_id,
        input_paths=[items_path],
        allow_dir_root=True,
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    cleaned_items: list[dict[str, Any]] = []
    touched_chapters: set[int] = set()
    ref_sources: set[str] = set()
    band_h_count = 0
    band_m_count = 0

    for idx, raw_it in enumerate(raw_items, 1):
        stripped = _strip_non_blind_fields(raw_it)
        if not isinstance(stripped, dict):
            continue
        clean = {k: stripped[k] for k in stripped if k in _BLIND_REVIEW_ITEM_ALLOWLIST}
        if "raw0" in clean and "reader" in clean and clean["raw0"] == clean["reader"]:
            clean.pop("raw0")
            clean["raw0_same_as_reader"] = True
        cat = str(clean.get("category") or clean.get("issue_type") or "").casefold()
        is_band_h = (
            clean.get("ceo_lock") is True
            or clean.get("negative_keep") is True
            or str(clean.get("blocking_level") or "") == "A"
            or cat in {"polysemy", "pronoun", "title"}
        )
        clean["band"] = "H" if is_band_h else "M"
        if is_band_h:
            band_h_count += 1
        else:
            band_m_count += 1
        ch_val = clean.get("chapter_id")
        if cm.is_strict_int(ch_val):
            touched_chapters.add(ch_val)
        if isinstance(clean.get("source_term"), str) and clean["source_term"].strip():
            ref_sources.add(clean["source_term"].strip())
        if "item_id" not in clean and "finding_id" not in clean and "id" not in clean:
            clean["item_id"] = f"PKG_{idx:04d}"
        cleaned_items.append(clean)

    # Cluster nearby lines per chapter within +-scene_radius
    by_ch: dict[int, list[dict[str, Any]]] = {}
    for it in cleaned_items:
        ch_k = it["chapter_id"] if cm.is_strict_int(it.get("chapter_id")) else 0
        by_ch.setdefault(ch_k, []).append(it)
    for ch_k, ch_items in sorted(by_ch.items()):
        ch_items.sort(key=lambda x: (int(x["line"]) if cm.is_strict_int(x.get("line")) else 0, str(x.get("finding_id") or x.get("item_id") or x.get("id") or "")))
        cluster_idx = 0
        prev_ln: int | None = None
        for it in ch_items:
            ln_v = int(it["line"]) if cm.is_strict_int(it.get("line")) else None
            if prev_ln is None or ln_v is None or abs(ln_v - prev_ln) > scene_radius:
                cluster_idx += 1
            it["scene_cluster_id"] = f"ch{ch_k}_sc{cluster_idx:03d}"
            if ln_v is not None:
                prev_ln = ln_v

    # Build 1x shared_authority_compact.json scoped by --authority-scope (scene|chapter, lossless with automatic fallback)
    requested_scope = str(getattr(args, "authority_scope", "scene") or "scene")
    if requested_scope not in {"scene", "chapter"}:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_AUTHORITY_SCOPE", f"--authority-scope must be scene or chapter, got {requested_scope!r}")
    effective_scope = requested_scope
    scope_fallback_reason: str | None = None
    if requested_scope == "scene":
        if not cleaned_items or any(not cm.is_strict_int(it.get("line")) for it in cleaned_items):
            effective_scope = "chapter"
            scope_fallback_reason = "missing_item_line_coordinates"

    profile = cm.load_novel_profile(workspace, novel_dir)
    bs_doc_pkg: dict[str, Any] = {}
    with contextlib.suppress(cm.NWUError, OSError):
        bs_doc_pkg = cm.load_batch_state(workspace, batch_dir)

    item_text_parts: list[str] = []
    for it in cleaned_items:
        for tk in ("source_term", "source", "raw0", "reader", "before", "after", "anchor", "context", "excerpt", "quote"):
            tv = it.get(tk)
            if isinstance(tv, str) and tv.strip():
                item_text_parts.append(tv)

    src_slices_map: dict[int, cm.ChapterSlice] = {}
    rdr_slices_map: dict[int, cm.ChapterSlice] = {}
    rdr_all_lines: list[str] = []
    src_p = cm.assert_no_junction_escape(batch_dir / "SOURCE_CLEAN.txt", batch_dir)
    rdr_p = cm.assert_no_junction_escape(batch_dir / "Reader_CURRENT.txt", batch_dir)
    if src_p.is_file():
        with contextlib.suppress(cm.NWUError, OSError):
            for sl in cm.parse_chapters_from_bytes(cm.read_bytes_strict(src_p), profile, mode="source"):
                if sl.chapter_num in touched_chapters:
                    src_slices_map[sl.chapter_num] = sl
    if rdr_p.is_file():
        with contextlib.suppress(cm.NWUError, OSError):
            rdr_raw = cm.read_bytes_strict(rdr_p)
            rdr_all_lines = rdr_raw.decode("utf-8", errors="strict").splitlines()
            for sl in cm.parse_chapters_from_bytes(rdr_raw, profile, mode="reader"):
                if sl.chapter_num in touched_chapters:
                    rdr_slices_map[sl.chapter_num] = sl

    if effective_scope == "scene" and touched_chapters:
        if any(ch_k not in rdr_slices_map for ch_k in touched_chapters):
            effective_scope = "chapter"
            scope_fallback_reason = "missing_chapter_slices"
        else:
            for ch_k in sorted(touched_chapters):
                r_sl_chk = rdr_slices_map[ch_k]
                for it_chk in by_ch.get(ch_k, []):
                    ln_chk = int(it_chk["line"])
                    if not (r_sl_chk.start_line <= ln_chk <= r_sl_chk.end_line):
                        effective_scope = "chapter"
                        scope_fallback_reason = "item_line_out_of_chapter_range"
                        break
                if effective_scope != "scene":
                    break

    combined_ch_text_parts: list[str] = list(item_text_parts)
    full_src_ch_text_parts: list[str] = []
    if effective_scope == "scene":
        # Extract +-scene_radius non-empty paragraphs from Reader_CURRENT and mapped +-scene_radius paragraphs from SOURCE_CLEAN
        # (using BOTH paragraph-index ratio AND cumulative character-position ratio, plus full-chapter SOURCE safety net for ceo_lock terms)
        para_pad = max(scene_radius, 2)
        for ch_k in sorted(touched_chapters):
            ch_items = by_ch.get(ch_k, [])
            r_sl = rdr_slices_map.get(ch_k)
            s_sl = src_slices_map.get(ch_k)
            r_para_ratios: list[float] = []
            r_char_ratios: list[float] = []
            r_ne_count = 0
            if r_sl is not None:
                combined_ch_text_parts.append(r_sl.heading_line)
                r_body_lines = r_sl.body_text.splitlines()
                r_ne_indices = [i for i, ln in enumerate(r_body_lines) if ln.strip()]
                r_ne_count = len(r_ne_indices)
                r_cum_chars: list[int] = []
                r_tot_chars = 0
                for idx_ne in r_ne_indices:
                    r_tot_chars += len(r_body_lines[idx_ne].strip())
                    r_cum_chars.append(r_tot_chars)
                picked_r_lines: set[int] = set()
                body_start_abs = r_sl.start_line + 1
                for it in ch_items:
                    ln_abs = int(it["line"])
                    rel_idx = max(0, min(len(r_body_lines) - 1, ln_abs - body_start_abs)) if r_body_lines else 0
                    # Find closest non-empty paragraph index in chapter
                    if r_ne_indices:
                        ne_pos = min(range(len(r_ne_indices)), key=lambda k: abs(r_ne_indices[k] - rel_idx))
                        r_para_ratios.append(ne_pos / max(1, len(r_ne_indices) - 1) if len(r_ne_indices) > 1 else 0.0)
                        if r_tot_chars > 0:
                            r_char_ratios.append(r_cum_chars[ne_pos] / r_tot_chars)
                        lo_ne = max(0, ne_pos - para_pad)
                        hi_ne = min(len(r_ne_indices) - 1, ne_pos + para_pad)
                        for k in range(lo_ne, hi_ne + 1):
                            picked_r_lines.add(r_ne_indices[k])
                    for off in range(-scene_radius, scene_radius + 1):
                        cand_abs = ln_abs + off
                        if 1 <= cand_abs <= len(rdr_all_lines) and r_sl.start_line <= cand_abs <= r_sl.end_line:
                            combined_ch_text_parts.append(rdr_all_lines[cand_abs - 1])
                for li in sorted(picked_r_lines):
                    combined_ch_text_parts.append(r_body_lines[li])
            if s_sl is not None:
                full_src_ch_text_parts.append(s_sl.heading_line + "\n" + s_sl.body_text)
                combined_ch_text_parts.append(s_sl.heading_line)
                s_body_lines = s_sl.body_text.splitlines()
                s_ne_indices = [i for i, ln in enumerate(s_body_lines) if ln.strip()]
                para_aligned = (
                    r_ne_count > 0
                    and len(s_ne_indices) > 0
                    and abs(len(s_ne_indices) - r_ne_count) <= max(2, int(0.15 * max(1, len(s_ne_indices))))
                )
                if not para_aligned or not r_para_ratios or len(s_ne_indices) <= (2 * (para_pad + 2) + 1):
                    combined_ch_text_parts.append(s_sl.body_text)
                else:
                    s_cum_chars: list[int] = []
                    s_tot_chars = 0
                    for idx_ne in s_ne_indices:
                        s_tot_chars += len(s_body_lines[idx_ne].strip())
                        s_cum_chars.append(s_tot_chars)
                    picked_s_lines: set[int] = set()
                    s_pad = para_pad + 2
                    for ratio in r_para_ratios:
                        s_pos = int(round(ratio * max(0, len(s_ne_indices) - 1)))
                        lo_s = max(0, s_pos - s_pad)
                        hi_s = min(len(s_ne_indices) - 1, s_pos + s_pad)
                        for k in range(lo_s, hi_s + 1):
                            picked_s_lines.add(s_ne_indices[k])
                    if s_tot_chars > 0:
                        for cratio in r_char_ratios:
                            target_c = cratio * s_tot_chars
                            c_pos = min(range(len(s_cum_chars)), key=lambda k: abs(s_cum_chars[k] - target_c))
                            lo_s = max(0, c_pos - s_pad)
                            hi_s = min(len(s_ne_indices) - 1, c_pos + s_pad)
                            for k in range(lo_s, hi_s + 1):
                                picked_s_lines.add(s_ne_indices[k])
                    for li in sorted(picked_s_lines):
                        combined_ch_text_parts.append(s_body_lines[li])
    else:
        for ch_k in sorted(touched_chapters):
            if ch_k in src_slices_map:
                s_sl = src_slices_map[ch_k]
                full_src_ch_text_parts.append(s_sl.heading_line + "\n" + s_sl.body_text)
                combined_ch_text_parts.append(s_sl.heading_line + "\n" + s_sl.body_text)
            if ch_k in rdr_slices_map:
                r_sl = rdr_slices_map[ch_k]
                combined_ch_text_parts.append(r_sl.heading_line + "\n" + r_sl.body_text)

    combined_ch_text = "\n".join(combined_ch_text_parts)
    combined_ch_text_cf = combined_ch_text.casefold()
    full_src_ch_text = "\n".join(full_src_ch_text_parts)
    ref_sources_cf = {rs.casefold() for rs in ref_sources}

    mg_doc = cm.read_json_file(novel_dir / "MASTER_GLOSSARY.json")
    compact_terms: list[dict[str, Any]] = []
    for t in (mg_doc.get("terms") or []) if isinstance(mg_doc, dict) else []:
        if not isinstance(t, dict):
            continue
        vars_t = [str(t.get("source") or "").strip()] + [str(v).strip() for v in (t.get("source_variants") or [])]
        vars_t = [v for v in vars_t if v]
        target_t = str(t.get("target") or "").strip()
        is_ceo_lock = str(t.get("target_lock") or "") == "ceo_lock"
        src_hit = any(
            v in ref_sources
            or (combined_ch_text and v in combined_ch_text)
            or (is_ceo_lock and full_src_ch_text and v in full_src_ch_text)
            for v in vars_t
        )
        tgt_hit = bool(target_t) and (
            target_t.casefold() in ref_sources_cf
            or (combined_ch_text_cf and target_t.casefold() in combined_ch_text_cf)
        )
        if src_hit or tgt_hit:
            compact_terms.append(
                {
                    k: t[k]
                    for k in ("canonical_id", "term_id", "source", "source_variants", "target", "scope", "target_lock", "decision_status", "senses", "sense", "notes")
                    if k in t
                }
            )
    compact_watchlist: list[dict[str, Any]] = []
    for wl in (bs_doc_pkg.get("w4_watchlist") or []):
        if not isinstance(wl, dict):
            continue
        wl_cn = str(wl.get("term_cn") or "").strip()
        wl_tgt = str(wl.get("expected_target") or "").strip()
        if (
            (wl_cn and (wl_cn in ref_sources or (combined_ch_text and wl_cn in combined_ch_text)))
            or (wl_tgt and (wl_tgt.casefold() in ref_sources_cf or (combined_ch_text_cf and wl_tgt.casefold() in combined_ch_text_cf)))
        ):
            compact_watchlist.append(wl)

    nk_all = cm.read_negative_keep(workspace, novel_dir)
    compact_nk = [
        {
            k: nk[k]
            for k in ("keep_id", "chapter_id", "scope", "coord_mode", "anchor_ref", "source_exact", "type", "verdict_tag")
            if k in nk
        }
        for nk in nk_all
        if nk["chapter_id"] in touched_chapters
        or (
            nk["scope"] in {"batch", "global"}
            and (
                not combined_ch_text
                or nk["source_exact"] in combined_ch_text
                or nk["source_exact"].casefold() in combined_ch_text_cf
                or nk["source_exact"] in ref_sources
            )
        )
    ]
    # P2-10: Pre-validate single-item wave byte budget BEFORE writing any artifacts to disk
    for ch_k, ch_items in sorted(by_ch.items()):
        for it_sz in ch_items:
            ib_sz = (json.dumps(it_sz, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
            if len(ib_sz) > wave_max_bytes:
                it_id_sz = str(it_sz.get("finding_id") or it_sz.get("item_id") or it_sz.get("id") or "?")
                raise cm.NWUError(
                    cm.EXIT_USAGE,
                    "REVIEW_ITEM_EXCEEDS_WAVE_BUDGET",
                    f"Single review item {it_id_sz!r} ({len(ib_sz)} bytes) exceeds --wave-max-bytes ({wave_max_bytes}).",
                )

    shared_auth_path = cm.check_output_path(
        out_dir / "shared_authority_compact.json",
        out_dir,
        workspace,
        novel_id=novel_id,
        input_paths=[items_path],
    )
    shared_auth_doc = {
        "schema_version": 1,
        "novel_id": novel_id,
        "batch_id": batch_id,
        "authority_scope_requested": requested_scope,
        "authority_scope_effective": effective_scope,
        "authority_scope_fallback_reason": scope_fallback_reason,
        "touched_chapters": sorted(touched_chapters),
        "terms": compact_terms,
        "w4_watchlist": compact_watchlist,
        "negative_keep": compact_nk,
    }
    shared_auth_sha = cm.atomic_write_bytes(
        shared_auth_path,
        _dump_one_record_per_line_json_bytes(shared_auth_doc),
        verify_readback=True,
    )

    # Partition into whole-chapter waves when possible; split a single oversized chapter cleanly when exceeding wave limits
    waves_grouped: list[tuple[list[int], list[dict[str, Any]], bytes]] = []
    cur_chs: list[int] = []
    cur_items: list[dict[str, Any]] = []
    cur_bytes = 0
    for ch_k, ch_items in sorted(by_ch.items()):
        ch_item_bytes = [
            (it, (json.dumps(it, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
            for it in ch_items
        ]
        ch_total_b = sum(len(b) for _, b in ch_item_bytes)
        if len(ch_items) <= wave_max_items and ch_total_b <= wave_max_bytes:
            sub_groups: list[tuple[list[dict[str, Any]], int]] = [(ch_items, ch_total_b)]
        else:
            sub_groups = []
            sg_items: list[dict[str, Any]] = []
            sg_b = 0
            for it, ib in ch_item_bytes:
                if sg_items and (len(sg_items) + 1 > wave_max_items or sg_b + len(ib) > wave_max_bytes):
                    sub_groups.append((sg_items, sg_b))
                    sg_items = [it]
                    sg_b = len(ib)
                else:
                    sg_items.append(it)
                    sg_b += len(ib)
            if sg_items:
                sub_groups.append((sg_items, sg_b))
        for sg_items, sg_b in sub_groups:
            if cur_items and (len(cur_items) + len(sg_items) > wave_max_items or cur_bytes + sg_b > wave_max_bytes):
                payload_b = "".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n" for x in cur_items).encode("utf-8")
                waves_grouped.append((cur_chs, cur_items, payload_b))
                cur_chs = []
                cur_items = []
                cur_bytes = 0
            if ch_k > 0 and ch_k not in cur_chs:
                cur_chs.append(ch_k)
            cur_items.extend(sg_items)
            cur_bytes += sg_b
    if cur_items:
        payload_b = "".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n" for x in cur_items).encode("utf-8")
        waves_grouped.append((cur_chs, cur_items, payload_b))

    wave_manifests: list[dict[str, Any]] = []
    total_payload_bytes = 0
    for w_idx, (w_chs, w_items, w_bytes) in enumerate(waves_grouped, 1):
        w_id = f"wave_{w_idx:02d}"
        w_name = f"{w_id}.jsonl"
        wp = cm.check_output_path(out_dir / w_name, out_dir, workspace, novel_id=novel_id, input_paths=[items_path])
        w_sha = cm.atomic_write_bytes(wp, w_bytes, verify_readback=True)
        total_payload_bytes += len(w_bytes)
        wave_manifests.append(
            {
                "wave_id": w_id,
                "relpath": w_name,
                "chapters": sorted(w_chs),
                "item_count": len(w_items),
                "bytes": len(w_bytes),
                "review_package_sha256": w_sha,
                "shared_authority_compact_sha256": shared_auth_sha,
            }
        )

    req_topo = str(getattr(args, "review_topology", "auto") or "auto")
    if req_topo == "serial":
        rec_topo = "1_SERIAL_WAVES"
    elif req_topo == "single":
        rec_topo = "1_SINGLE"
    elif len(wave_manifests) <= 1:
        rec_topo = "1_SINGLE"
    else:
        rec_topo = "1_SERIAL_WAVES"

    expected_reviewers_val = 1
    dual_review_scope: dict[str, Any] | None = None
    qa2_wave_manifests: list[dict[str, Any]] = []
    qa2_total_bytes = 0
    qa2_selected_items: list[dict[str, Any]] = []
    negative_space_manifest: dict[str, Any] | None = None
    neg_ch_raw = getattr(args, "negative_space_chapters", None)
    if neg_ch_raw:
        neg_chs = sorted({int(x.strip()) for x in str(neg_ch_raw).split(",") if x.strip().isdigit()})
        if neg_chs:
            ns_profile = cm.load_novel_profile(workspace, novel_dir)
            src_fp = cm.assert_no_junction_escape(batch_dir / "SOURCE_CLEAN.txt", batch_dir)
            rdr_fp = cm.assert_no_junction_escape(batch_dir / "Reader_CURRENT.txt", batch_dir)
            if not src_fp.is_file() or not rdr_fp.is_file():
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "NEGATIVE_SPACE_SOURCE_OR_READER_MISSING",
                    "Negative-space probe requires both SOURCE_CLEAN.txt and Reader_CURRENT.txt in batch directory.",
                )
            src_map_ns = {
                sl.chapter_num: sl.raw_bytes.decode("utf-8").splitlines()
                for sl in cm.parse_chapters_from_bytes(cm.read_bytes_strict(src_fp), ns_profile, mode="source")
            }
            rdr_map_ns = {
                sl.chapter_num: sl.raw_bytes.decode("utf-8").splitlines()
                for sl in cm.parse_chapters_from_bytes(cm.read_bytes_strict(rdr_fp), ns_profile, mode="reader")
            }
            ns_samples = []
            for nch in neg_chs:
                s_lines = src_map_ns.get(nch, [])[:25]
                r_lines = rdr_map_ns.get(nch, [])[:25]
                if not s_lines or not r_lines:
                    raise cm.NWUError(
                        cm.EXIT_IO,
                        "NEGATIVE_SPACE_CHAPTER_MISSING",
                        f"Requested negative-space chapter {nch} missing excerpt in SOURCE_CLEAN.txt or Reader_CURRENT.txt.",
                    )
                ns_samples.append({
                    "chapter_id": nch,
                    "source_excerpt": "\n".join(s_lines),
                    "reader_excerpt": "\n".join(r_lines),
                    "neutral_negative_space": True,
                })
            ns_path = cm.check_output_path(out_dir / "qa2_negative_space.json", out_dir, workspace, novel_id=novel_id, input_paths=[items_path])
            ns_sha = cm.atomic_write_json(ns_path, {
                "schema_version": 1,
                "novel_id": novel_id,
                "batch_id": batch_id,
                "purpose": "NEUTRAL_NEGATIVE_SPACE_PROBE",
                "chapters": neg_chs,
                "samples": ns_samples,
            })
            negative_space_manifest = {
                "relpath": "qa2_negative_space.json",
                "sha256": ns_sha,
                "chapters": neg_chs,
                "sample_count": len(ns_samples),
            }

    pkg_manifest: dict[str, Any] = {
        "schema_version": 1,
        "novel_id": novel_id,
        "batch_id": batch_id,
        "max_concurrent_reviewers": max_conc,
        "recommended_topology": rec_topo,
        "expected_reviewers": expected_reviewers_val,
        "require_phase2a_independent": bool(dual_review_scope and dual_review_scope.get("require_phase2a_independent")),
        "authority_scope_requested": requested_scope,
        "authority_scope_effective": effective_scope,
        "authority_scope_fallback_reason": scope_fallback_reason,
        "baseline_status": "PROVISIONAL_EMPIRICAL_BASELINE",
        "http_429_circuit_breaker": "degrade_2_to_1",
        "shared_authority_compact": "shared_authority_compact.json",
        "shared_authority_compact_sha256": shared_auth_sha,
        "shared_authority_terms_count": len(compact_terms),
        "total_items": len(cleaned_items),
        "total_bytes": total_payload_bytes,
        "band_h_count": band_h_count,
        "band_m_count": band_m_count,
        "waves": wave_manifests,
        "generated_at": cm.utc_now_iso(),
    }
    if dual_review_scope is not None:
        pkg_manifest["dual_review_scope"] = dual_review_scope
        pkg_manifest["qa2_total_items"] = len(qa2_selected_items)
        pkg_manifest["qa2_total_bytes"] = qa2_total_bytes
        pkg_manifest["qa2_waves"] = qa2_wave_manifests
    if negative_space_manifest is not None:
        pkg_manifest["negative_space_manifest"] = negative_space_manifest
    pkg_manifest_path = cm.check_output_path(
        out_dir / "review_pkg_manifest.json",
        out_dir,
        workspace,
        novel_id=novel_id,
        input_paths=[items_path],
    )
    pkg_manifest_sha = cm.atomic_write_json(pkg_manifest_path, pkg_manifest)
    return {
        "status": "OK",
        "operation": "batch.build-review-pkg",
        "novel_id": novel_id,
        "batch_id": batch_id,
        "out_dir": str(out_dir),
        "recommended_topology": rec_topo,
        "expected_reviewers": expected_reviewers_val,
        "authority_scope_requested": requested_scope,
        "authority_scope_effective": effective_scope,
        "authority_scope_fallback_reason": scope_fallback_reason,
        "shared_authority_terms_count": len(compact_terms),
        "baseline_status": "PROVISIONAL_EMPIRICAL_BASELINE",
        "max_concurrent_reviewers": max_conc,
        "total_items": len(cleaned_items),
        "wave_count": len(wave_manifests),
        "qa2_total_items": len(qa2_selected_items),
        "qa2_total_bytes": qa2_total_bytes,
        "qa2_waves": qa2_wave_manifests,
        "dual_review_scope": dual_review_scope,
        "negative_space_manifest": negative_space_manifest,
        "shared_authority_compact_sha256": shared_auth_sha,
        "manifest_path": str(pkg_manifest_path),
        "manifest_sha256": pkg_manifest_sha,
        "waves": wave_manifests,
    }


def compute_term_locus_delta(
    source_text: str,
    old_patterns: list[str],
    candidate_patterns: list[str],
    *,
    max_evidence: int = 50,
) -> dict[str, Any]:
    """LinguaGacha Candidate A: exact position-set delta for root/alias/compound consolidation."""
    old_clean = [p for p in dict.fromkeys(str(x).strip() for x in old_patterns if str(x).strip())]
    cand_clean = [p for p in dict.fromkeys(str(x).strip() for x in candidate_patterns if str(x).strip())]
    if not old_clean or not cand_clean:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERNS", "Both old_patterns and candidate_patterns must be non-empty.")

    ch_re = re.compile(r"^\s*(?:第\s*(\d+)\s*[章回节]|Chapter\s+(\d+)|Chương\s+(\d+))", re.IGNORECASE)

    def _find_spans(patterns: list[str]) -> list[tuple[int, int, int, int, str, str]]:
        hits: list[tuple[int, int, int, int, str, str]] = []
        cur_ch = 0
        for line_no, line in enumerate(source_text.splitlines(), 1):
            m_ch = ch_re.match(line)
            if m_ch:
                for g in m_ch.groups():
                    if g:
                        cur_ch = int(g)
                        break
            for pat in patterns:
                start = 0
                while True:
                    idx = line.find(pat, start)
                    if idx < 0:
                        break
                    hits.append((cur_ch, line_no, idx, idx + len(pat), pat, line.strip()[:120]))
                    start = idx + 1
        return hits

    old_hits = _find_spans(old_clean)
    cand_hits = _find_spans(cand_clean)

    old_exact_keys = {(h[0], h[1], h[2], h[3]) for h in old_hits}
    cand_exact_keys = {(h[0], h[1], h[2], h[3]) for h in cand_hits}
    exact_added = [h for h in cand_hits if (h[0], h[1], h[2], h[3]) not in old_exact_keys]
    exact_removed = [h for h in old_hits if (h[0], h[1], h[2], h[3]) not in cand_exact_keys]

    old_by_line: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for och, oln, os_, oe, _, _ in old_hits:
        old_by_line.setdefault((och, oln), []).append((os_, oe))
    cand_by_line: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for cch, cln, cs, ce, _, _ in cand_hits:
        cand_by_line.setdefault((cch, cln), []).append((cs, ce))

    def _covered(span: tuple[int, int, int, int, str, str], by_line: dict[tuple[int, int], list[tuple[int, int]]]) -> bool:
        ch, ln, s, e, _, _ = span
        return any(not (oe <= s or e <= os_) for os_, oe in by_line.get((ch, ln), ()))

    added = [h for h in cand_hits if not _covered(h, old_by_line)]
    removed = [h for h in old_hits if not _covered(h, cand_by_line)]
    retained = len(old_hits) - len(removed)
    cap = max(1, int(max_evidence))
    truncated = len(added) > cap or len(removed) > cap
    return {
        "old_patterns": old_clean,
        "candidate_patterns": cand_clean,
        "old_total_hits": len(old_hits),
        "candidate_total_hits": len(cand_hits),
        "retained_count": retained,
        "added_count": len(added),
        "removed_count": len(removed),
        "exact_added_count": len(exact_added),
        "exact_removed_count": len(exact_removed),
        "matches_complete": not truncated,
        "safe_exact_equivalence": old_exact_keys == cand_exact_keys and len(old_hits) == len(cand_hits),
        "added_loci": [
            {"chapter_id": h[0], "line": h[1], "start_col": h[2], "end_col": h[3], "pattern": h[4], "excerpt": h[5]}
            for h in added[:cap]
        ],
        "removed_loci": [
            {"chapter_id": h[0], "line": h[1], "start_col": h[2], "end_col": h[3], "pattern": h[4], "excerpt": h[5]}
            for h in removed[:cap]
        ],
    }


def cmd_term_locus_delta(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id)
    src_path = cm.assert_no_junction_escape(batch_dir / "SOURCE_CLEAN.txt", batch_dir)
    if not src_path.is_file():
        raise cm.NWUError(cm.EXIT_IO, "SOURCE_CLEAN_MISSING", f"Missing {src_path}")
    src_text = cm.read_utf8_strict(src_path)
    delta = compute_term_locus_delta(
        src_text,
        args.old_pattern,
        args.candidate_pattern,
        max_evidence=int(getattr(args, "max_evidence", 50) or 50),
    )
    return {"status": "OK", "operation": "batch.term-locus-delta", "novel_id": novel_id, "batch_id": batch_id, **delta}


# ---------------------------------------------------------------------------
# Subcommands (WP4 Parity): clean-source, estimate, prefs, check-update-reminder
# ---------------------------------------------------------------------------

def cmd_clean_source(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Deterministic zh source cleaner with --dry-run preview, --plan-sha approval, 3% retention, & POSTED guard."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    profile = cm.load_novel_profile(workspace, novel_dir)
    edition_id = getattr(args, "edition", None) or profile["primary_edition_id"]
    cm.validate_identifier(edition_id, "--edition")

    src_path = cm.check_input_path(args.source, workspace, novel_id=novel_id)
    raw = cm.read_bytes_strict(src_path)
    if not raw:
        raise cm.NWUError(cm.EXIT_IO, "EMPTY_SOURCE_FILE", f"Source file is empty: {src_path}")

    req_enc = getattr(args, "source_encoding", None)
    enc_candidates = [req_enc] if req_enc else [profile.get("source_encoding", "utf-8"), "utf-8-sig", "utf-8", "gb18030"]
    det_enc = "utf-8"
    decoded_ok = False
    for enc in enc_candidates:
        if not enc:
            continue
        try:
            cand = raw.decode(enc, errors="strict")
            if "\ufffd" not in cand:
                det_enc = enc
                decoded_ok = True
                break
        except (UnicodeDecodeError, LookupError):
            continue
    if not decoded_ok:
        raise cm.NWUError(cm.EXIT_IO, "DECODE_ERROR", f"Unable to decode source {src_path} cleanly.")

    # Normalize to UTF-8 bytes for chapter parser
    utf8_raw = raw.decode(det_enc, errors="strict").lstrip("\ufeff").encode("utf-8")
    spans = cm.parse_chapters_from_bytes(utf8_raw, profile, mode="source")
    if not spans:
        raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "NO_CHAPTERS_DETECTED", "No chapters matched chapter heading regex.")

    cm_rows = cm.read_chapter_map(novel_dir)
    posted_set = {
        int(r["canonical_chapter"])
        for r in cm_rows
        if r["edition_id"].casefold() == edition_id.casefold() and r["posted"] == "true"
    }
    skipped_posted_chapters: list[int] = []
    if posted_set:
        overlapping = [s.chapter_num for s in spans if s.chapter_num in posted_set]
        if overlapping:
            if bool(getattr(args, "allow_above_posted_only", False)):
                skipped_posted_chapters = overlapping
                spans = [s for s in spans if s.chapter_num not in posted_set]
                if not spans:
                    raise cm.NWUError(
                        cm.EXIT_GATE_BLOCKED,
                        "NO_CHAPTERS_ABOVE_POSTED",
                        f"All input chapters are already POSTED for edition {edition_id!r}; nothing eligible to clean.",
                    )
            elif bool(args.apply):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "POSTED_CLEAN_GUARD",
                    f"Cannot re-clean POSTED chapters {overlapping} in edition {edition_id!r}; pass --allow-above-posted-only.",
                )

    source_sha256 = cm.sha256_bytes(raw)
    max_chars, dialogue_openers, extra_noise_res = cm.extract_zh_hygiene_config(profile)

    line_chapter_freq: collections.Counter[str] = collections.Counter()
    if len(spans) >= 4:
        for sp in spans:
            sp_body = sp.raw_bytes.decode("utf-8", errors="strict").replace("\r\n", "\n").replace("\r", "\n").splitlines()[1:]
            sp_nonempty = [idx for idx, ln in enumerate(sp_body) if ln.strip()]
            sp_boundary = set(sp_nonempty[:3]) | set(sp_nonempty[-5:])
            unique_lines = {
                sp_body[idx].strip()
                for idx in sp_boundary
                if 4 <= len(sp_body[idx].strip()) <= 80
            }
            for ln in unique_lines:
                line_chapter_freq[ln] += 1
    watermark_lines = {ln for ln, cnt in line_chapter_freq.items() if len(spans) >= 4 and (cnt / len(spans)) >= 0.6}

    cleaned_chapters: list[str] = []
    removed_items: list[dict[str, Any]] = []
    preserved_2in1: list[int] = []
    retention_violations: list[dict[str, Any]] = []
    seen_chapter_shas: dict[str, int] = {}
    seen_bigrams: list[tuple[int, int, set[str]]] = []
    duplicate_chapters: list[tuple[int, int]] = []
    near_duplicate_chapters: list[tuple[int, int, float]] = []

    for sp in spans:
        lines = sp.raw_bytes.decode("utf-8", errors="strict").replace("\r\n", "\n").replace("\r", "\n").splitlines()
        heading = lines[0]
        if any(mk in heading for mk in cm.ZH_TWO_IN_ONE_MARKERS):
            preserved_2in1.append(sp.chapter_num)
        body_lines = lines[1:]
        nonempty_indices = [idx for idx, ln in enumerate(body_lines) if ln.strip()]
        boundary_set = set(nonempty_indices[:3]) | set(nonempty_indices[-5:])
        orig_body_chars = sum(len(ln.strip()) for ln in body_lines)
        kept_body: list[str] = []
        non_whitelist_removed_chars = 0
        for b_idx, ln in enumerate(body_lines):
            s = ln.strip()
            if not s:
                kept_body.append("")
                continue
            zone = "boundary" if b_idx in boundary_set else "interior"
            if cm.is_zh_hygiene_noise_line(s, max_chars=max_chars, dialogue_openers=dialogue_openers, extra_patterns=extra_noise_res):
                removed_items.append({"chapter": sp.chapter_num, "line": sp.start_line + b_idx + 1, "reason": "noise_pattern", "zone": zone, "text": s})
                continue
            if (
                zone == "boundary"
                and s in watermark_lines
                and len(s) <= max_chars
                and not any(s.startswith(op) for op in dialogue_openers)
            ):
                removed_items.append({"chapter": sp.chapter_num, "line": sp.start_line + b_idx + 1, "reason": "watermark", "zone": zone, "text": s})
                non_whitelist_removed_chars += len(s)
                continue
            kept_body.append(ln.rstrip())

        drop_ratio = (non_whitelist_removed_chars / orig_body_chars) if orig_body_chars > 0 else 0.0
        if drop_ratio > 0.03:
            retention_violations.append({"chapter": sp.chapter_num, "drop_ratio": round(drop_ratio, 4)})

        body_str = "\n".join(kept_body).strip()
        body_sha = cm.sha256_bytes(body_str.encode("utf-8"))
        if body_sha in seen_chapter_shas:
            duplicate_chapters.append((seen_chapter_shas[body_sha], sp.chapter_num))
        else:
            seen_chapter_shas[body_sha] = sp.chapter_num
            compact_body = re.sub(r"\s+", "", body_str)
            if len(compact_body) >= 50:
                bg = {compact_body[i : i + 2] for i in range(len(compact_body) - 1)}
                bg_len = len(bg)
                for prev_ch, prev_len, prev_bg in seen_bigrams:
                    if prev_len * 100 < bg_len * 95 or bg_len * 100 < prev_len * 95:
                        continue
                    if min(prev_len, bg_len) * 101 < max(prev_len, bg_len) * 99:
                        continue
                    dice = (2.0 * len(bg.intersection(prev_bg))) / (bg_len + prev_len)
                    if dice >= 0.99:
                        near_duplicate_chapters.append((prev_ch, sp.chapter_num, round(dice, 4)))
                seen_bigrams.append((sp.chapter_num, bg_len, bg))
        cleaned_chapters.append(f"{heading}\n\n{body_str}\n")

    if retention_violations:
        raise cm.NWUError(
            cm.EXIT_GATE_BLOCKED,
            "RETENTION_DROP_EXCEEDED",
            f"per_chapter_retention_check > 3% triggered on {len(retention_violations)} chapter(s); refusing blind clean.",
            {"violations": retention_violations},
        )

    out_text = "\n".join(cleaned_chapters)
    out_bytes = out_text.encode("utf-8")
    out_sha = cm.sha256_bytes(out_bytes)
    plan_payload = {
        "novel_id": novel_id,
        "edition_id": edition_id,
        "source_sha256": source_sha256,
        "allow_above_posted_only": bool(getattr(args, "allow_above_posted_only", False)),
        "removed_items": removed_items,
        "output_sha256": out_sha,
    }
    plan_sha256 = cm.sha256_bytes(json.dumps(plan_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    preview_cap = 200
    result: dict[str, Any] = {
        "status": "OK",
        "operation": "batch.clean-source",
        "mode": "apply" if args.apply else "dry_run",
        "novel_id": novel_id,
        "edition_id": edition_id,
        "detected_encoding": det_enc,
        "source_sha256": source_sha256,
        "plan_sha256": plan_sha256,
        "chapters": len(spans),
        "skipped_posted_chapters": skipped_posted_chapters,
        "removed_lines": len(removed_items),
        "removed_preview": removed_items[:preview_cap],
        "removed_preview_truncated": len(removed_items) > preview_cap,
        "preserved_two_in_one_chapters": preserved_2in1,
        "duplicate_chapters": duplicate_chapters,
        "near_duplicate_chapters": near_duplicate_chapters,
    }
    if args.apply:
        expected_plan_sha = str(getattr(args, "plan_sha", None) or "").strip().lower()
        if not expected_plan_sha:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "CLEAN_APPROVAL_REQUIRED",
                "clean-source --apply requires --plan-sha <64-hex> returned by --dry-run preview approval.",
                {"plan_sha256": plan_sha256, "source_sha256": source_sha256, "removed_lines": len(removed_items)},
            )
        if not cm.HEX64_RE.match(expected_plan_sha) or expected_plan_sha != plan_sha256:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "CLEAN_PLAN_SHA_MISMATCH",
                f"--plan-sha {expected_plan_sha!r} does not match current clean plan {plan_sha256!r}; re-run --dry-run.",
                {"expected_plan_sha256": plan_sha256, "got_plan_sha256": expected_plan_sha},
            )
        if not args.out:
            raise cm.NWUError(cm.EXIT_USAGE, "OUT_REQUIRED", "--out is required with --apply")
        corr_root = novel_dir / "SOURCE" / "CORRECTED"
        corr_root.mkdir(parents=True, exist_ok=True)
        out_path = cm.assert_no_junction_escape(cm.check_input_path(args.out, workspace, novel_id=novel_id), corr_root)
        if os.path.normcase(os.path.realpath(out_path)) == os.path.normcase(os.path.realpath(src_path)):
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "CLEAN_OUT_EQUALS_SOURCE",
                "--out cannot overwrite --source in place; choose a distinct file under SOURCE/CORRECTED/.",
            )
        sha = cm.atomic_write_bytes(out_path, out_bytes)
        result["out_path"] = str(out_path)
        result["sha256"] = sha
    return result


def cmd_estimate(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Heuristic zh->vi token estimator (NOT a billing or provider quota guarantee)."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    profile = cm.load_novel_profile(workspace, novel_dir)
    src_path = cm.check_input_path(args.source, workspace, novel_id=novel_id)
    raw = cm.read_bytes_strict(src_path)
    enc = profile.get("source_encoding", "utf-8")
    try:
        text = raw.decode(enc, errors="strict")
    except UnicodeDecodeError:
        text = raw.decode("gb18030", errors="replace")
    norm_chars = len(re.sub(r"\s+", "", text))
    cjk_chars = cm.count_cjk_chars(text)
    est_src_tokens = max(1, int(norm_chars * 1.25))
    est_dst_tokens = max(1, int(est_src_tokens * 1.45))
    return {
        "status": "OK",
        "operation": "batch.estimate",
        "is_heuristic": True,
        "disclaimer": "Heuristic zh->vi token estimate only — NOT a billing or provider quota guarantee.",
        "novel_id": novel_id,
        "normalized_unicode_chars": norm_chars,
        "cjk_chars": cjk_chars,
        "estimated_source_tokens": est_src_tokens,
        "estimated_target_tokens": est_dst_tokens,
        "modes": {
            "full_mode": {"est_total_tokens": est_src_tokens * 4 + est_dst_tokens * 3},
            "light_mode_all": {"est_total_tokens": est_src_tokens * 2 + est_dst_tokens * 2},
            "light_mode_flagged_only": {"est_total_tokens": int((est_src_tokens + est_dst_tokens) * 0.4)},
            "lane_b_agent_direct": {"est_total_tokens": est_src_tokens * 2 + est_dst_tokens * 2},
        },
        "recommendation": "Use 20-30 chapter batches for metered API keys." if est_src_tokens > 40000 else "Single batch fits cleanly.",
    }


def cmd_prefs(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Read or update workspace-wide user_config/USER_PREFERENCES.json under .user_prefs.lock."""
    if args.subcommand == "prefs-get":
        prefs = cm.load_user_preferences(workspace)
        return {"status": "OK", "operation": "batch.prefs-get", "preferences": prefs}

    uc_dir = workspace / "user_config"
    uc_dir.mkdir(parents=True, exist_ok=True)
    lock_p = cm.get_os_lock_dir(workspace) / "user_prefs.lock"
    pfile = cm.assert_no_junction_escape(uc_dir / "USER_PREFERENCES.json", workspace)
    with cm.NonBlockingFileLock(lock_p):
        prefs = cm.load_user_preferences(workspace)
        pref_scope = str(getattr(args, "scope", "workspace") or "workspace")
        pref_novel = getattr(args, "novel", None)
        if pref_scope == "novel":
            ws_only_set = [
                flag for flag, attr in (
                    ("--language", "language"),
                    ("--session-habit", "session_habit"),
                    ("--lang-prof", "lang_prof"),
                    ("--host-environment", "host_environment"),
                    ("--external-ai-assist", "external_ai_assist"),
                    ("--external-ai-tools", "external_ai_tools"),
                    ("--external-ai-preference", "external_ai_preference"),
                    ("--onboarding-env-captured", "onboarding_env_captured"),
                    ("--tool-decision", "tool_decision"),
                    ("--clear-tool-decision", "clear_tool_decision"),
                    ("--update-reminder", "update_reminder"),
                )
                if getattr(args, attr, None) not in (None, False, [])
            ]
            if ws_only_set:
                raise cm.NWUError(
                    cm.EXIT_USAGE,
                    "SCOPE_FLAG_CONFLICT",
                    f"--scope novel cannot mutate workspace-level flags: {', '.join(ws_only_set)}",
                )
            if not pref_novel or not str(pref_novel).strip():
                raise cm.NWUError(cm.EXIT_USAGE, "MISSING_NOVEL_FOR_SCOPE", "--scope novel requires --novel <novel_id>")
            pref_novel = cm.validate_identifier(str(pref_novel), "--novel")
            np_map = dict(prefs.get("novel_prefs") or {})
            np_entry = dict(np_map.get(pref_novel) or {})
            if getattr(args, "default_w3_lane", None):
                np_entry["default_w3_lane"] = args.default_w3_lane
            if getattr(args, "default_w3_adapter", None):
                np_entry["default_w3_adapter"] = args.default_w3_adapter
            if getattr(args, "default_independent_qa", None) is not None:
                np_entry["independent_qa"] = args.default_independent_qa == "on"
            if getattr(args, "no_ask_lane", None) is not None:
                np_entry["no_ask_lane"] = args.no_ask_lane == "on"
            if getattr(args, "no_ask_qa", None) is not None:
                np_entry["no_ask_qa"] = args.no_ask_qa == "on"
            np_map[pref_novel] = np_entry
            prefs["novel_prefs"] = np_map
        else:
            if getattr(args, "language", None):
                prefs["language"] = args.language
            if getattr(args, "default_w3_lane", None):
                prefs["default_w3_lane"] = args.default_w3_lane
            if getattr(args, "default_w3_adapter", None):
                prefs["default_w3_adapter"] = args.default_w3_adapter
            if getattr(args, "default_independent_qa", None) is not None:
                prefs["default_independent_qa"] = args.default_independent_qa == "on"
            if getattr(args, "no_ask_lane", None) is not None:
                prefs["no_ask_lane"] = args.no_ask_lane == "on"
            if getattr(args, "no_ask_qa", None) is not None:
                prefs["no_ask_qa"] = args.no_ask_qa == "on"
        if getattr(args, "session_habit", None):
            prefs["session_habit"] = args.session_habit
        if getattr(args, "lang_prof", None):
            prefs["lang_proficiency"] = args.lang_prof
        if getattr(args, "host_environment", None) is not None:
            prefs["host_environment"] = args.host_environment.strip() or None
        if getattr(args, "external_ai_assist", None) is not None:
            prefs["external_ai_assist"] = args.external_ai_assist == "on"
        if getattr(args, "external_ai_tools", None) is not None:
            prefs["external_ai_tools"] = [str(x).strip() for x in args.external_ai_tools if str(x).strip()]
        if getattr(args, "external_ai_preference", None) is not None:
            prefs["external_ai_preference"] = args.external_ai_preference.strip() or None
        if getattr(args, "onboarding_env_captured", False):
            prefs["onboarding_env_captured"] = True
        tool_decisions_args = getattr(args, "tool_decision", None) or []
        if tool_decisions_args:
            from workflow.helpers import tool_obligations as _to  # noqa: PLC0415

            td_map = dict(prefs.get("tool_decisions") or {})
            now_iso = cm.utc_now_iso()
            for spec in tool_decisions_args:
                try:
                    canonical, entry = _to.parse_tool_decision_spec(spec, updated_at=now_iso)
                except ValueError as exc:
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TOOL_DECISION", str(exc)) from exc
                for stale_k in [k for k in list(td_map.keys()) if _to._try_normalize_tool_id(k) == canonical]:
                    td_map.pop(stale_k, None)
                td_map[canonical] = entry
            prefs["tool_decisions"] = td_map
        if getattr(args, "update_reminder", None):
            prefs["update_reminder_enabled"] = args.update_reminder == "on"
        if getattr(args, "update_reminder_days", None) is not None:
            prefs["update_reminder_interval_days"] = int(args.update_reminder_days)
        if getattr(args, "mark_update_checked", False):
            today_arg = getattr(args, "today", None)
            if today_arg:
                prefs["last_update_reminder_at"] = today_arg
            else:
                prefs["last_update_reminder_at"] = cm.utc_now_iso()[:10]
        validated = cm.validate_user_preferences(prefs)
        cm.atomic_write_json(pfile, validated)
    return {"status": "OK", "operation": "batch.prefs-set", "preferences": validated}


def cmd_check_update_reminder(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Evaluate offline workspace-wide update reminder (0 network calls)."""
    info = cm.check_offline_update_reminder(
        workspace,
        seed_only=bool(getattr(args, "seed_only", False)),
        today_iso=getattr(args, "today", None),
        mark_checked=bool(getattr(args, "mark_checked", False)),
    )
    return {"status": "OK", "operation": "batch.check-update-reminder", **info}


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
    sp.add_argument("--default-w3-lane", default=None, choices=["external_tbl", "external_adapter", "agent_direct"])
    sp.add_argument("--default-w3-adapter", default=None, choices=["tbl", "ainiee", "linguagacha", "galtransl", "generic_csv_md", "custom", "agent_direct"])
    sp.add_argument("--post-w4-mode", default="full_w5_w6", choices=["full_w5_w6", "fast_publish_after_w4"])
    sp.add_argument("--publish-format", default="hako_txt", choices=["hako_txt", "plain_txt", "markdown", "epub", "custom"])
    sp.add_argument("--reader-format", default="txt", choices=["txt", "markdown", "epub"])
    sp.add_argument("--source-input-format", default="txt", choices=["txt", "epub", "docx", "md", "pdf", "other"])
    sp.add_argument("--pin-primary-source", action="store_true", help="Opt-in: pin primary source authority from --primary-source-file with SHA-256 provenance")
    sp.add_argument("--primary-source-file", default=None, help="Real primary source file path paired with --pin-primary-source")
    sp.add_argument("--check-only", action="store_true")
    sp.add_argument("--register-local", action="store_true")

    sp = sub.add_parser("init-preset-snapshot")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--primary-genre", default=None)
    sp.add_argument("--secondary-mixin", action="append", default=None, dest="secondary_mixins")

    sp = sub.add_parser("parse-range")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--expr", required=True)

    sp = sub.add_parser("probe-source")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--source", required=True)
    sp.add_argument("--source-encoding", default=None)
    sp.add_argument("--novel", default=None)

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
    sp.add_argument("--allow-unresolved-source", action="store_true", help="Explicitly start batch on UNRESOLVED/WITNESS source (requires --reason)")
    sp.add_argument("--reason", default=None, help="Explicit CEO/user reason paired with --allow-unresolved-source")
    sp.add_argument("--w3-lane", default=None, choices=["external_tbl", "external_adapter", "agent_direct"])
    sp.add_argument("--w3-adapter", default=None, choices=["tbl", "ainiee", "linguagacha", "galtransl", "generic_csv_md", "custom", "agent_direct"])
    sp.add_argument("--qa-mode", default=None, choices=["full_mode", "light_mode"])
    sp.add_argument("--review-scope", default=None, choices=["all", "flagged_only"])
    sp.add_argument("--independent-qa", default="auto", choices=["on", "off", "auto"], help="Enable/disable 1 Independent QA for W4+W6 (light_mode always enforces off)")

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
    sp.add_argument("--exclude-chapters", default=None, help="Chapter selection to exclude from active batch (requires --reason)")
    sp.add_argument("--reason", default=None, help="Explicit CEO/user reason paired with --exclude-chapters")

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
    sp.add_argument("--shared-global", action="store_true")
    sp.add_argument("--provisional", default=None, help="Read-only prior-wave provisional JSON (w2-source only; forbidden in blind modes)")
    sp.add_argument("--wave-hints", default=None, help="Read-only prior-wave family hints JSON (w4-semantic only; forbidden in blind modes)")
    sp.add_argument("--radar", default=None, help="Read-only canonical radar.jsonl to emit radar_window_index.json (w4-semantic only; forbidden in blind modes)")

    sp = sub.add_parser("split-source")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--source", required=True)
    sp.add_argument("--novel", default=None)
    sp.add_argument("--source-encoding", default=None)
    sp.add_argument("--range", default=None, help="Extract exact inclusive chapter range into --out")
    sp.add_argument("--out", default=None, help="Output file path for --range exact extraction")
    sp.add_argument("--out-dir", default=None, help="Output directory for partitioned parts + source_parts_manifest.json")
    sp.add_argument("--chapters-per-part", type=int, default=100)
    sp.add_argument("--max-part-mb", type=float, default=8.0)
    sp.add_argument("--check-only", action="store_true", help="Read-only freshness/dry-run check (0 disk writes)")

    sp = sub.add_parser("reduce-staging")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--stage", required=True, choices=["w2", "w4", "w4-qa"])
    sp.add_argument("--inputs", nargs="+", required=True)
    sp.add_argument("--out", default=None)
    sp.add_argument("--egress-binding", default=None, help="Optional authoritative egress binding JSON verifying consent_ref and connector receipts")
    sp.add_argument("--check-only", action="store_true", help="Read-only schema/pin/scope/TASK_RESULT/tool_obligations verification (0 disk writes; --out optional and never written)")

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
    sp.add_argument("--spot-checked", action="store_true", help="Mark clean chapters spot_checked (light_mode + flagged_only only)")
    sp.add_argument("--audited", action="store_true", help="Record verified chapters in BATCH_STATE audited_chapters[]")

    sp = sub.add_parser("mark-hold")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--chapters", required=True)
    sp.add_argument("--reason", required=True, help="Explicit CEO/user reason for holding chapters")
    sp.add_argument("--blocking-findings", default=None, help="Optional comma-separated unresolved Blocking finding IDs to bind in hold audit")

    sp = sub.add_parser("release-hold")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--chapters", required=True)

    sp = sub.add_parser("mark-posted")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--range", default=None)
    sp.add_argument("--chapters", default=None, help="Discrete/mixed chapter selection e.g. 102,107,144")
    sp.add_argument("--reader", required=True)
    sp.add_argument("--ceo-override", action="store_true", help="Unified owner override to republish/update already-POSTED chapters (requires --reason)")
    sp.add_argument("--ceo-override-posted", action="store_true")
    sp.add_argument("--reason", default=None, help="Explicit CEO/user errata reason (required with --ceo-override)")

    sp = sub.add_parser("switch-w3-lane")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--lane", required=True, choices=["external_tbl", "external_adapter", "agent_direct"])
    sp.add_argument("--adapter", default=None, choices=["tbl", "ainiee", "linguagacha", "galtransl", "generic_csv_md", "custom", "agent_direct"])
    sp.add_argument("--session", default=None)

    sp = sub.add_parser("w3-next")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--session", default=None)
    sp.add_argument("--mode", default="sequential", choices=["sequential", "parallel_frozen", "continuous_work_order"])
    sp.add_argument("--work-order-id", default=None)
    sp.add_argument("--max-chunks", type=int, default=1)
    sp.add_argument("--chunk-id", default=None)
    sp.add_argument("--session-ref", default=None)
    sp.add_argument("--attach-session", action="store_true", help="Attach --session-ref to already-claimed chunk(s) (by --chunk-id or --work-order-id)")
    sp.add_argument("--attempt-id", type=int, default=None)
    sp.add_argument("--reclaim", action="store_true")
    sp.add_argument("--force-reclaim", action="store_true")
    sp.add_argument("--soft-max-cjk", type=int, default=None)
    sp.add_argument("--hard-split-cjk", type=int, default=None)

    sp = sub.add_parser("w3-record")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--chunk-id", required=True)
    sp.add_argument("--attempt-id", type=int, required=True)
    sp.add_argument("--lane-generation", type=int, required=True)
    sp.add_argument("--input-pack-sha", required=True)
    sp.add_argument("--status", required=True, choices=["validated", "failed"])
    sp.add_argument("--task-result", default=None)
    sp.add_argument("--output-sha", default=None)
    sp.add_argument("--session", default=None)

    sp = sub.add_parser("scan-adoption-inputs")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--paths", nargs="+", required=True)

    sp = sub.add_parser("preset-list")
    cm.add_global_flags(sp, suppress_defaults=True)

    sp = sub.add_parser("preset-scaffold")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--scope", default="user", choices=["user", "tracked"])
    sp.add_argument("--slug", required=True)
    sp.add_argument("--from", default=None, dest="from_slug")

    sp = sub.add_parser("glossary-query")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--query", default=None)
    sp.add_argument("--category", default=None)
    sp.add_argument("--text-file", default=None)
    sp.add_argument("--expected-authority-sha", default=None)
    sp.add_argument("--scope", default="all", choices=["all", "global", "contextual"])
    sp.add_argument("--limit", type=int, default=50)
    sp.add_argument("--cursor", default=None)

    sp = sub.add_parser("clean-source")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--source", required=True)
    sp.add_argument("--edition", default=None)
    sp.add_argument("--source-encoding", default=None)
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--plan-sha", default=None)
    sp.add_argument("--out", default=None)
    sp.add_argument("--allow-above-posted-only", action="store_true")

    sp = sub.add_parser("estimate")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--source", required=True)

    sp = sub.add_parser("prefs-get")
    cm.add_global_flags(sp, suppress_defaults=True)

    sp = sub.add_parser("prefs-set")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--scope", default="workspace", choices=["workspace", "novel"])
    sp.add_argument("--novel", default=None, help="Target novel_id when --scope novel")
    sp.add_argument("--language", default=None)
    sp.add_argument("--default-w3-lane", default=None, choices=["external_tbl", "external_adapter", "agent_direct"])
    sp.add_argument("--default-w3-adapter", default=None, choices=["tbl", "ainiee", "linguagacha", "galtransl", "generic_csv_md", "custom", "agent_direct"])
    sp.add_argument("--default-independent-qa", default=None, choices=["on", "off"])
    sp.add_argument("--no-ask-lane", default=None, choices=["on", "off"])
    sp.add_argument("--no-ask-qa", default=None, choices=["on", "off"])
    sp.add_argument("--session-habit", default=None)
    sp.add_argument("--lang-prof", default=None)
    sp.add_argument("--host-environment", default=None)
    sp.add_argument("--external-ai-assist", default=None, choices=["on", "off"])
    sp.add_argument("--external-ai-tools", nargs="*", default=None)
    sp.add_argument("--external-ai-preference", default=None)
    sp.add_argument("--onboarding-env-captured", action="store_true")
    sp.add_argument("--tool-decision", action="append", default=[], help="Durable tool decision: <tool>=<allow|global_never|project_only:id|defer[:trigger]>")
    sp.add_argument("--update-reminder", default=None, choices=["on", "off"])
    sp.add_argument("--update-reminder-days", type=int, default=None)
    sp.add_argument("--mark-update-checked", action="store_true")
    sp.add_argument("--today", default=None)

    sp = sub.add_parser("check-update-reminder")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--today", default=None)
    sp.add_argument("--seed-only", action="store_true")
    sp.add_argument("--mark-checked", action="store_true")

    sp = sub.add_parser("render-gate-report")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--stage", required=True, choices=["w2", "w4"])
    sp.add_argument("--items", required=True)
    sp.add_argument("--out", required=True)
    sp.add_argument("--manifest-out", default=None)

    sp = sub.add_parser("build-review-pkg")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--items", required=True)
    sp.add_argument("--out-dir", required=True)
    sp.add_argument("--max-concurrent", type=int, default=1)
    sp.add_argument("--wave-max-items", type=int, default=120)
    sp.add_argument("--wave-max-bytes", type=int, default=180000)
    sp.add_argument("--scene-radius", type=int, default=2)
    sp.add_argument("--authority-scope", choices=["scene", "chapter"], default="scene")
    sp.add_argument("--review-topology", choices=["auto", "single", "serial", "disjoint", "redteam"], default="auto")
    sp.add_argument("--expected-reviewers", type=int, default=None)
    sp.add_argument("--qa2-scope-mode", choices=["adaptive", "all"], default="adaptive")
    sp.add_argument("--qa2-max-sentinel-items", type=int, default=20)
    sp.add_argument("--negative-space-chapters", default=None, help="Comma-separated clean chapters for neutral QA2 negative-space probe")

    sp = sub.add_parser("term-locus-delta")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--old-pattern", action="append", required=True)
    sp.add_argument("--candidate-pattern", action="append", required=True)
    sp.add_argument("--max-evidence", type=int, default=50)

    return p


def _dispatch(argv: list[str]) -> tuple[dict[str, Any], bool]:
    parser = build_parser()
    args = parser.parse_args(argv)
    workspace = cm.resolve_workspace_root(args.workspace)
    as_json = bool(getattr(args, "json", False))

    handlers = {
        "init-novel": lambda: cmd_init_novel(workspace, args),
        "init-preset-snapshot": lambda: cmd_init_preset_snapshot(workspace, args),
        "parse-range": lambda: cmd_parse_range(args),
        "probe-source": lambda: cmd_probe_source(workspace, args),
        "convert-source": lambda: cmd_convert_source(workspace, args),
        "split-source": lambda: cmd_split_source(workspace, args),
        "start": lambda: cmd_start(workspace, args),
        "resume": lambda: cmd_resume(workspace, args),
        "close": lambda: cmd_close(workspace, args),
        "check-source": lambda: cmd_check_source(workspace, args),
        "pending-terms": lambda: cmd_pending_terms(workspace, args),
        "slice-window": lambda: cmd_slice_window(workspace, args),
        "reduce-staging": lambda: cmd_reduce_staging(workspace, args),
        "diff-master": lambda: cmd_diff_master(workspace, args),
        "mark-reviewed": lambda: cmd_mark_reviewed(workspace, args),
        "mark-hold": lambda: cmd_mark_hold(workspace, args),
        "release-hold": lambda: cmd_release_hold(workspace, args),
        "mark-posted": lambda: cmd_mark_posted(workspace, args),
        "switch-w3-lane": lambda: cmd_switch_w3_lane(workspace, args),
        "w3-next": lambda: cmd_w3_next(workspace, args),
        "w3-record": lambda: cmd_w3_record(workspace, args),
        "glossary-query": lambda: cmd_glossary_query(workspace, args),
        "clean-source": lambda: cmd_clean_source(workspace, args),
        "estimate": lambda: cmd_estimate(workspace, args),
        "prefs-get": lambda: cmd_prefs(workspace, args),
        "prefs-set": lambda: cmd_prefs(workspace, args),
        "check-update-reminder": lambda: cmd_check_update_reminder(workspace, args),
        "render-gate-report": lambda: cmd_render_gate_report(workspace, args),
        "build-review-pkg": lambda: cmd_build_review_pkg(workspace, args),
        "term-locus-delta": lambda: cmd_term_locus_delta(workspace, args),
        "scan-adoption-inputs": lambda: cmd_scan_adoption_inputs(workspace, args),
        "preset-list": lambda: cmd_preset_list(workspace, args),
        "preset-scaffold": lambda: cmd_preset_scaffold(workspace, args),
    }
    is_readonly_probe = args.subcommand in {"probe-source", "scan-adoption-inputs", "preset-list", "estimate", "prefs-get"} or (
        args.subcommand == "init-novel" and bool(getattr(args, "check_only", False))
    ) or (
        args.subcommand == "clean-source" and not bool(getattr(args, "apply", False))
    ) or (
        args.subcommand == "reduce-staging" and bool(getattr(args, "check_only", False))
    ) or (
        args.subcommand == "split-source" and bool(getattr(args, "check_only", False))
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
