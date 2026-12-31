"""Novel setup, source preparation, continuity, delivery and review commands."""

from __future__ import annotations

import argparse
import collections
import contextlib
import copy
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

from workflow.helpers.terms import forms, present as matches, compact_term, display_note, window_term, w2_open_note, has_unresolved_remark, normalize_watch, review_terms, old_names
from workflow.helpers import review, _common as cm  # noqa: E402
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

from workflow.helpers.terms import project, scoped_notes, live_glossary


_HAN_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")


def _repeated_body(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines)<12:
        return False
    mid = len(lines)//2
    first,last = lines[:mid],lines[mid:]
    long = {x for x in first if len(x)>=10}
    if len(long)<6 or len(long.intersection(last)) * 100 < 45 * len(long):
        return False
    triples = set(zip(first,first[1:],first[2:]))
    return any(block in triples for block in zip(last,last[1:],last[2:]))


def _sample_coords(parts,transitions):
    if not parts:
        return []
    size = len(parts)
    chosen = {i:"opening" for i in range(min(3,size))}
    for pct in (4,30,60,90):
        chosen[round((size-1)*pct/100)] = f"position_{pct}pct"
    chosen[size-1] = "last_chapter"
    lengths = [len(p.body_text.strip()) for p in parts]
    for i in sorted((i for i,n in enumerate(lengths) if n),key=lengths.__getitem__)[:5]:
        chosen[i] = "shortest_chapter"
    result, counts = [], {}
    for i,part in enumerate(parts):
        num = part.chapter_num
        counts[num] = counts.get(num,0)+1
        if transitions and part.start_line==transitions[0]["line"]:
            chosen.setdefault(i,"first_format_transition")
        if i in chosen:
            result.append(dict(chapter_num=num,occurrence_index=counts[num],start_line=part.start_line,
                               end_line=part.end_line,body_chars=lengths[i],reason=chosen[i]))
    return result


def _compute_source_volume_stats(
    slices: list[Any],
    raw_bytes: bytes,
    source_lang: str = "zh", *, full: bool = False,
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
    repeated, counts = [], {}
    for part in slices:
        num = part.chapter_num
        counts[num] = counts.get(num,0)+1
        if _repeated_body(part.body_text):
            repeated.append(dict(chapter_num=num,occurrence_index=counts[num],start_line=part.start_line))
    samples = repeated if full else repeated[:25]
    return {
        "internal_chapter_duplication": dict(count=len(repeated),chapters=[m["chapter_num"] for m in samples],samples=samples),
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


def _dump_one_record_per_line_json_bytes(doc):
    """Strict JSON. Each record stays on one physical line, even for long notes."""
    def encode(value):
        return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    lines = ["{"]
    for i,(k,v) in enumerate(doc.items()):
        body = encode(v)
        if isinstance(v,list) and v:
            body = "[\n    " + ",\n    ".join(map(encode,v)) + "\n  ]"
        lines.append("  "+encode(k)+": "+body+("," if i+1<len(doc) else ""))
    lines.append("}")
    return ("\n".join(lines) + "\n").encode("utf-8")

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

def cmd_start(workspace, args):
    nd = cm.get_novel_dir(workspace, args.novel)
    r = cm.parse_chapter_range(args.range)
    with cm.novel_commit_lock(nd):
        profile = cm.load_novel_profile(workspace, nd)
        edition = args.edition or profile["primary_edition_id"]
        cm.validate_identifier(edition, "edition", max_edition=True)
        if edition not in {x["edition_id"] for x in profile["editions"]}:
            raise cm.NWUError(cm.EXIT_USAGE, "UNKNOWN_EDITION", edition)
        bid = (edition+"__" if len(profile["editions"])>1 else "")+r["canonical"]
        bd = cm.get_batch_dir(workspace, args.novel, bid, must_exist=False)
        if bd.exists():
            raise cm.NWUError(cm.EXIT_CONFLICT,"BATCH_DIR_ALREADY_EXISTS",bid)
        entry = dict(batch_id=bid, edition_id=edition, chapter_range=dict(start=r["start"],end=r["end"]))
        state = dict(schema_version=3, novel_id=nd.name, **entry, stage="W1", updated_at=cm.utc_now_iso(),
                     active_chapters=list(range(r["start"],r["end"]+1)),
                     chapters={})
        cm.execute_write_ahead_transaction(nd,nd/"history",operation="batch.start",batch_id=bid,
             targets=[(bd/"BATCH_STATE.json",cm.dump_json_bytes(state))],
             expected_before={bd/"BATCH_STATE.json":None})
        for name in ("history","staging","exports","deliveries"):
            cm.assert_no_junction_escape(bd/name,nd).mkdir(exist_ok=True)
        return dict(batch_id=bid,edition_id=edition,batch_dir=str(bd),
                    must_read=[str(nd/"NOVEL_PROFILE.json"),str(bd/"BATCH_STATE.json")])


def _require_batch_dir_inside_lock(bd):
    if not bd.is_dir():
        raise cm.NWUError(cm.EXIT_IO,"BATCH_NOT_FOUND",str(bd))


def cmd_recover(workspace,args):
    nd = cm.get_novel_dir(workspace,args.novel)
    def approved(folder, intent):
        pending = cm._iter_intent_files(folder)
        # Match only the discovered name or the exact path printed by WAL_PENDING.
        requested = args.intent.replace("\\", "/")
        return (len(pending)==1 and requested in (pending[0].name, pending[0].relative_to(folder).as_posix())
                and cm.read_json_file(pending[0])==intent)
    with cm.novel_commit_lock(nd,recover=True,authorize_recovery=approved) as results:
        return dict(recovered=results)


def _open_batch(workspace, nd):
    root = cm.assert_no_junction_escape(nd/"batches", nd)
    opened, uncertain = [], []
    for path in sorted(root.iterdir()) if root.is_dir() else ():
        try:
            folder = cm.assert_no_junction_escape(path, root)
            if not folder.is_dir():
                continue
            state = cm.load_batch_state(workspace, folder)
            if state.get("stage") in {"W1", "W2", "W3", "W4", "W5", "W6"}:
                opened.append(path.name)
            elif state.get("stage") != "CLOSED":
                uncertain.append(path.name)
        except (cm.NWUError, OSError, ValueError, KeyError, TypeError):
            uncertain.append(path.name)
    if len(opened) != 1 or uncertain:
        raise cm.NWUError(cm.EXIT_CONFLICT, "BATCH_REQUIRED",
                f"Specify --batch. Open: {opened}. Unresolved: {uncertain}")
    return opened[0]


def _resume_prefs(workspace):
    file = cm.assert_no_junction_escape(workspace/"user_config"/"USER_PREFERENCES.json",workspace)
    prefs = cm.read_json_file(file) if file.is_file() else {}
    if not isinstance(prefs,dict):
        return {}
    lp = prefs.get("language_proficiency")
    if lp in (None, ""):
        lp = prefs.get("lang_proficiency")
    return {"address_style":prefs.get("address_style"),
            "language_proficiency":lp}


def cmd_resume(workspace,args):
    nd = cm.get_novel_dir(workspace,args.novel)
    batch_id = _open_batch(workspace, nd) if args.batch is None else args.batch
    bd = cm.get_batch_dir(workspace,args.novel,batch_id)
    warnings = list(cm.drive_issues(nd))
    if not (bd/"BATCH_STATE.json").exists():
        warnings.extend(cm.drive_issues(bd, {}))
        if any("BATCH_STATE.json" in w for w in warnings) or (not (bd/"Reader_CURRENT.txt").is_file() and warnings):
            raise cm.NWUError(cm.EXIT_CONFLICT, "CHECK_DRIVE_COPY", " | ".join(warnings))
    if not (bd/"BATCH_STATE.json").exists() and (bd/"Reader_CURRENT.txt").is_file():
        profile = cm.load_novel_profile(workspace,nd)
        parts = cm.reader_chapters(nd,profile,None,batch_id=bd.name)
        return dict(user_prefs=_resume_prefs(workspace),novel_id=nd.name,batch_id=bd.name,warnings=warnings,edition=profile["primary_edition_id"],
                    chapters=[x.chapter_num for x in parts],existing=[name for name in
                    ("Reader_CURRENT.txt","staging/W4.txt","SOURCE_CLEAN.txt") if (bd/name).is_file()],
                    pending=[str(p) for p in cm._iter_intent_files(nd)])
    state = cm.load_batch_state(workspace,bd)
    actual = [name for name in ("SOURCE_CLEAN.txt","RAW0.txt","Reader_CURRENT.txt","staging/W4.txt",
               "staging/w3_newterms_merged.json") if (bd/name).is_file()]
    pending = [str(p) for p in cm._iter_intent_files(nd)]
    warnings.extend(cm.drive_issues(bd, state))
    result = dict(user_prefs=_resume_prefs(workspace),novel_id=nd.name, batch_id=bd.name, edition=state["edition_id"], stage=state.get("stage"), warnings=warnings,
                  chapter_range=state["chapter_range"], active_chapters=state["active_chapters"],
                  existing=actual, notes=state.get("notes"), pending=pending)
    chunks = state.get("w3_chunks", [])
    pending_outputs = []
    for chunk in chunks:
        if chunk.get("status") != "assigned" or not chunk.get("output_relpath"):
            continue
        path = _chunk_path(bd, chunk["output_relpath"])
        if path.is_file():
            if path.stat().st_size and path.stat().st_nlink == 1:
                pending_outputs.append(chunk["chunk_id"])
            else:
                warnings.append("CHECK_ASSIGNED_OUTPUT: " + chunk["chunk_id"])
    if pending_outputs:
        result["unrecorded_on_disk"] = pending_outputs
    reads = [name for name in ("W1_NOTES.md","staging/w3_newterms_merged.json","staging/W4.json")
             if cm.assert_no_junction_escape(bd/name, bd).is_file()]
    staging = cm.assert_no_junction_escape(bd/"staging", bd)
    if staging.is_dir():
        reads.extend("staging/"+p.name for p in sorted(staging.iterdir())
                     if "handoff" in p.name.casefold() and cm.assert_no_junction_escape(p, bd).is_file())
    alerts = {x["chunk_id"]: len(x["warnings"]) for x in chunks if x.get("warnings")}
    if alerts:
        result["chunk_warnings"] = alerts
    if (alerts or pending or warnings or state.get("notes") or not state.get("stage")
            or any(x.get("status") != "validated" for x in chunks) or "staging/W4.txt" in actual):
        reads.insert(0, "BATCH_STATE.json")
    result["must_read"] = reads
    if (getattr(args,"json",False) and not getattr(args,"verbose",False) and chunks and
            (state.get("stage") or "RAW0.txt" in actual and all(x.get("status")=="validated" for x in chunks))):
        unfinished = [x["chunk_id"] for x in chunks if x.get("status")!="validated"]
        result.update(chunk_count=len(chunks),validated_count=len(chunks)-len(unfinished),pending_intents=len(pending))
        if unfinished:
            result["unfinished_chunks"] = unfinished
    else:
        result["chunks"] = chunks
    return result


_DRIVE_META_NAMES = frozenset({"desktop.ini", ".ds_store", "thumbs.db", ".tmp.driveupload", ".tmp.drivedownload", "_drive_superseded"})
_DRIVE_META_EXTS = (".gdoc", ".gsheet", ".gslides", ".gdrive")


def _is_link_or_reparse(path: Path) -> bool:
    import stat
    st = path.lstat()
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024)
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & reparse_flag)


def _is_staging_meta(entry: Path) -> bool:
    low = entry.name.casefold()
    if low in _DRIVE_META_NAMES or low.startswith(".tmp.drive") or low.endswith(_DRIVE_META_EXTS):
        return True
    try:
        return cm.os_metadata(entry)
    except OSError:
        return True


_RADAR_PRESERVE_TOKENS = (
    "decision", "triage", "report", "finding", "note", "audit",
    "review", "keep", "manual", "summary", "log", "handoff", "question", "backup",
)


def _is_machine_radar_jsonl(low: str) -> bool:
    if not low.endswith(".jsonl") or any(tok in low for tok in _RADAR_PRESERVE_TOKENS):
        return False
    return bool(re.fullmatch(r"(?:w4_|scan_)?radar(?:_[a-z0-9]+)?\.jsonl", low))


def _must_preserve_staging_name(name: str) -> bool:
    low = name.casefold()
    return (
        "handoff" in low
        or low.startswith("sample_guidance")
        or low in {"w1_notes.md", "w4_diff_report.md", "w4.txt", "w4.json"}
        or "newterms" in low
        or "question" in low
    )


def _cleanup_batch_staging(nd: Path, bd: Path, state: dict[str, Any]) -> tuple[int, int, list[str]]:
    """Clean only regenerable machine artifacts inside this batch's staging/ after CLOSED is committed & verified."""
    staging = bd / "staging"
    try:
        if not staging.exists() or _is_link_or_reparse(staging) or not staging.is_dir():
            return 0, 0, []
        staging_real = cm.assert_no_junction_escape(staging, bd)
    except (OSError, cm.NWUError) as exc:
        return 0, 0, [f"staging_skipped:{exc}"]

    raw0_path = bd / "RAW0.txt"
    raw0_sha: str | None = None
    try:
        if raw0_path.is_file() and not _is_link_or_reparse(raw0_path):
            raw0_sha = cm.sha256_file(raw0_path)
    except OSError:
        raw0_sha = None
    reader_present = (bd / "Reader_CURRENT.txt").is_file()
    w3_chunks_merged = (
        state.get("raw0_origin") != "manual"
        and bool(raw0_sha)
        and state.get("w3_merged_sha") == raw0_sha
    )
    chunks = state.get("w3_chunks") if isinstance(state.get("w3_chunks"), list) else []
    chunks_all_validated = bool(chunks) and all(isinstance(c, dict) and c.get("status") == "validated" for c in chunks)
    chunk_output_shas: dict[str, str] = {}
    if chunks_all_validated:
        for c in chunks:
            rel = c.get("output_relpath")
            sha = c.get("output_sha256")
            if isinstance(rel, str) and isinstance(sha, str) and len(sha) == 64:
                chunk_output_shas[Path(rel).as_posix()] = sha.lower()

    cleaned_files = 0
    cleaned_bytes = 0
    skipped: list[str] = []

    def _try_unlink(fp: Path, *, expected_sha: str | None = None) -> None:
        import stat
        nonlocal cleaned_files, cleaned_bytes
        try:
            cm.assert_no_junction_escape(fp, staging_real)
            st1 = fp.lstat()
            reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024)
            if not stat.S_ISREG(st1.st_mode) or (getattr(st1, "st_file_attributes", 0) & reparse_flag) or st1.st_nlink != 1:
                skipped.append(f"link_skipped:{fp.relative_to(staging).as_posix()}")
                return
            if expected_sha is not None:
                actual_sha = cm.sha256_bytes(cm.read_bytes_strict(fp))
                if actual_sha.lower() != expected_sha.lower():
                    return
                st2 = fp.lstat()
                if not os.path.samestat(st1, st2) or st2.st_size != st1.st_size or st2.st_mtime_ns != st1.st_mtime_ns or st2.st_nlink != 1:
                    skipped.append(f"changed_skipped:{fp.relative_to(staging).as_posix()}")
                    return
            else:
                st2 = fp.lstat()
                if not os.path.samestat(st1, st2) or st2.st_size != st1.st_size or st2.st_mtime_ns != st1.st_mtime_ns or st2.st_nlink != 1:
                    skipped.append(f"changed_skipped:{fp.relative_to(staging).as_posix()}")
                    return
            size = st1.st_size
            fp.unlink()
            cleaned_files += 1
            cleaned_bytes += size
        except (OSError, cm.NWUError) as exc:
            skipped.append(f"busy_or_error:{fp.relative_to(staging).as_posix()}:{exc}")

    def _walk(folder: Path, rel_parts: tuple[str, ...]) -> None:
        try:
            entries = sorted(folder.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            skipped.append(f"dir_unreadable:{folder.relative_to(staging).as_posix() if rel_parts else '.'}:{exc}")
            return
        for entry in entries:
            try:
                if _is_staging_meta(entry):
                    continue
                if _is_link_or_reparse(entry):
                    skipped.append(f"link_skipped:{entry.relative_to(staging).as_posix()}")
                    continue
                cm.assert_no_junction_escape(entry, staging_real)
            except (OSError, cm.NWUError) as exc:
                skipped.append(f"entry_skipped:{entry.name}:{exc}")
                continue
            if entry.is_dir():
                dir_low = entry.name.casefold()
                if dir_low.startswith("interrupted_") or "handoff" in dir_low or "backup" in dir_low:
                    continue
                _walk(entry, rel_parts + (entry.name,))
                # Only remove strictly empty directories (never touch metadata like desktop.ini).
                try:
                    if not _is_link_or_reparse(entry) and not any(entry.iterdir()):
                        entry.rmdir()
                except OSError:
                    pass
                continue
            if _must_preserve_staging_name(entry.name):
                continue
            low = entry.name.casefold()
            # 1. Top-level merged_<16hex>.txt only when full SHA matches attached RAW0.txt.
            if not rel_parts and raw0_sha and re.fullmatch(r"merged_[0-9a-f]{16}\.txt", low):
                if low == f"merged_{raw0_sha[:16]}.txt":
                    _try_unlink(entry, expected_sha=raw0_sha)
                continue
            # 2. Regenerable w3_chunks files only when RAW0 + Reader exist, merged SHA matches RAW0, and all chunks are validated.
            if rel_parts and rel_parts[0].casefold() == "w3_chunks":
                if not (raw0_sha and reader_present and chunks_all_validated and w3_chunks_merged):
                    continue
                if len(rel_parts) == 1 and re.fullmatch(r"brief_[0-9a-f]{16}\.md", low):
                    _try_unlink(entry)
                elif len(rel_parts) == 2 and (low == "input.md" or re.fullmatch(r"read_part_\d+\.(?:md|txt)", low)):
                    _try_unlink(entry)
                elif len(rel_parts) == 2 and low == "translation.txt":
                    rel_to_bd = entry.relative_to(bd).as_posix()
                    exp_sha = chunk_output_shas.get(rel_to_bd)
                    if exp_sha:
                        _try_unlink(entry, expected_sha=exp_sha)
                continue
            # 3. Regenerable slice/review/radar artifacts (strict filename allowlist; never delete folders by prefix).
            if re.fullmatch(r"read_part_\d+\.(?:md|txt)", low) or low in {"window.json", "independent.json"} or _is_machine_radar_jsonl(low):
                _try_unlink(entry)

    _walk(staging, ())
    return cleaned_files, cleaned_bytes, skipped


def cmd_close(workspace,args):
    nd = cm.get_novel_dir(workspace,args.novel)
    bd = cm.get_batch_dir(workspace,args.novel,args.batch)
    with cm.novel_commit_lock(nd):
        bp = bd/"BATCH_STATE.json"
        expected = {bp: cm.sha256_file(bp)}
        state = cm.load_batch_state(workspace, bd)
        if (bd/"staging"/"W4.txt").exists() and args.completed=="reader":
            raise cm.NWUError(cm.EXIT_CONFLICT,"DRAFT_PENDING","Resolve the unfinished W4 draft first")
        if args.completed=="reader" and not (bd/"Reader_CURRENT.txt").is_file():
            raise cm.NWUError(cm.EXIT_CONFLICT,"READER_MISSING",str(bd))
        if state.get("stage") == "CLOSED" and state.get("completed") in (None, args.completed):
            return dict(batch_id=bd.name,closed=state.get("completed") or args.completed,staging_cleaned_files=0,staging_cleaned_bytes=0)
        state.update(stage="CLOSED",completed=args.completed,updated_at=cm.utc_now_iso())
        committed_bytes = cm.dump_json_bytes(state)
        cm.execute_write_ahead_transaction(nd,bd/"history",operation="batch.close",batch_id=bd.name,
              targets=[(bp,committed_bytes)],expected_before=expected)
        # Verify committed CLOSED state by readback BEFORE touching staging.
        readback_bytes = cm.read_bytes_strict(bp)
        readback_state = cm.read_json_file(bp)
        if readback_bytes != committed_bytes or readback_state.get("stage") != "CLOSED" or readback_state.get("completed") != args.completed:
            raise cm.NWUError(cm.EXIT_CONFLICT,"CLOSE_READBACK_FAILED","Closed state readback verification failed; staging preserved.")
        cleaned_files = 0
        cleaned_bytes = 0
        skipped: list[str] = []
        if args.completed == "reader" and not bool(getattr(args, "keep_staging", False)):
            cleaned_files, cleaned_bytes, skipped = _cleanup_batch_staging(nd, bd, readback_state)
        res = dict(batch_id=bd.name,closed=args.completed,staging_cleaned_files=cleaned_files,staging_cleaned_bytes=cleaned_bytes)
        if skipped:
            res["staging_cleanup_skipped"] = skipped
        return res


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
    if policy in ("zero_blank_lines", "compact"):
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

    # Keep the prologue in the first part, outside the numbered range selector.
    offset = len(raw_bytes) - sum(len(item[2]) for item in encoded_chapters)
    if offset < len(source_bom):
        raise cm.NWUError(cm.EXIT_CONFLICT, "SOURCE_BYTE_DRIFT", "Chapter bytes exceed the source.")
    preamble = raw_bytes[len(source_bom):offset]
    for _, _, piece in encoded_chapters:
        if not raw_bytes.startswith(piece, offset):
            raise cm.NWUError(cm.EXIT_CONFLICT, "SOURCE_BYTE_DRIFT", "Cannot split the source losslessly.")
        offset += len(piece)
    if preamble and not range_expr:
        n, heading, body = encoded_chapters[0]
        encoded_chapters[0] = (n, heading, preamble + body)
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
        if getattr(args,"novel",None) and "trailing_eol" in profile:
            eol = b"\r\n" if b"\r\n" in out_bytes else b"\n"
            out_bytes = out_bytes.rstrip(b"\r\n") + (eol if profile["trailing_eol"] else b"")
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
            "excluded_preamble_bytes": len(preamble),
            "excluded_chapters": len(encoded_chapters) - len(selected),
            "excluded_bytes": len(raw_bytes) - len(out_bytes),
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


def _paragraph_spacing(lines: list[str]) -> str:
    # Ignore sparse breaks at chapter boundaries when inferring paragraph spacing.
    blanks = sum(1 for line in lines if not line.strip())
    paragraphs = len(lines) - blanks
    return "single_blank_between_paragraphs" if blanks and 2 * blanks >= max(1, paragraphs - 1) else "zero_blank_lines"


def cmd_probe_source(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Read-only 0-token 100%-file probe for /new onboarding (zero writes, zero glossary mining)."""
    source_path = cm.check_input_path(args.source, workspace)
    raw_bytes = cm.read_bytes_strict(source_path)
    if not raw_bytes:
        raise cm.NWUError(cm.EXIT_IO, "EMPTY_SOURCE_FILE", f"Source file is empty: {source_path}")

    profile = cm.load_novel_profile(workspace,cm.get_novel_dir(workspace,args.novel)) if args.novel else {}
    req_enc = (args.source_encoding or profile.get("source_encoding") or "").lower() or None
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
    if len(set(re.findall(r"\r\n|\r|\n",parse_text))) > 1:
        detected_eol = "MIXED"
    elif "\r\n" in parse_text:
        detected_eol = "CRLF"
    elif "\r" in parse_text:
        detected_eol = "CR"
    else:
        detected_eol = "LF"
    trailing_eol = parse_text.endswith(("\n", "\r"))
    lines = parse_text.splitlines()
    blank_line_policy = _paragraph_spacing(lines)

    probe_profile: dict[str, Any] = {
        "chapter_heading_regex": r"^\s*第[0-9一二三四五六七八九十百千万零两]+章(?:.*)?$",
        "false_heading_guards": [
            {"guard_id": "FG_QUOTE", "pattern": r"^[「『\"“]", "reason": "Quoted line is not a chapter heading"}
        ],
    }
    slices = cm.parse_chapters_from_bytes(parse_text.encode("utf-8"), profile or probe_profile, mode="source")
    ch_nums = [sl.chapter_num for sl in slices]
    requested = cm.parse_chapter_selection(args.chapters) if getattr(args,"chapters",None) else []
    wanted = set(requested)
    found = set(ch_nums)
    default_heading = re.compile(cm.read_json_file(workspace / "novels" / "_template" / "NOVEL_PROFILE.json")["chapter_heading_regex"])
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

    result = {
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
        "chapter_ids": ch_nums,
        "missing": sorted(wanted - found),
        "outside_selection": sorted(found - wanted) if wanted else [],
        "selection_in_order": [k for k in ch_nums if k in wanted] == requested if wanted else None,
        "empty_body": [part.chapter_num for part in slices if not part.body_text.strip()],
        "outside_template_heading_count": sum(not default_heading.search(sl.heading_line) for sl in slices),
        "chapter_range": {"min": min(unique_ch_nums), "max": max(unique_ch_nums)} if unique_ch_nums else None,
        "first_heading": slices[0].heading_line if slices else None,
        "last_heading": slices[-1].heading_line if slices else None,
        "duplicate_chapter_numbers": dup_ch_nums,
        "chapter_char_stats": char_stats,
        "volume_stats": _compute_source_volume_stats(slices, raw_bytes, source_lang="zh",full=getattr(args,"full",False)),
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
    if profile:
        result["format_issues"] = _check_profile_format(parse_text,profile)
    boundary = re.compile(r"^\s*(?:(?:book|volume|vol\.?|part)\s+[0-9ivxlcdm]+(?:\s|[:.])|第.{1,12}[卷部篇]|[卷部]\s*\d+)", re.I)
    marks = [i for i,line in enumerate(lines) if boundary.match(line)]
    marks.extend(b.start_line-1 for a,b in zip(slices,slices[1:]) if b.chapter_num != a.chapter_num+1)
    result["boundary_lines"] = sorted({i+1 for i in marks})
    full = getattr(args,"full",False)
    transitions = []
    prev_style = None
    for sl in slices:
        sl_lines = sl.body_text.splitlines()
        if len([x for x in sl_lines if x.strip()]) < 2:
            continue
        style = _paragraph_spacing(sl_lines)
        if prev_style is not None and style != prev_style:
            transitions.append({"chapter": sl.chapter_num, "line": sl.start_line, "from": prev_style, "to": style})
        prev_style = style
    result["format_transitions"] = transitions if full else transitions[:5]
    result["sample_coords"] = _sample_coords(slices,transitions)
    result["boundary_samples"] = [dict(line=n, before=lines[max(0,n-6):n-1], after=lines[n-1:n+3])
                                  for n in (result["boundary_lines"] if full else result["boundary_lines"][:5])]
    if not full:
        result["total_headings_count"]=len(ch_nums)
        result["unique_chapter_count"]=len(set(ch_nums))
        result["reset_positions"]=[k+2 for k,(a,b) in enumerate(zip(ch_nums,ch_nums[1:])) if b<a]
        for k,v in list(result.items()):
            if isinstance(v,list) and len(v)>100:
                result[k]=dict(count=len(v),first=v[:5],last=v[-5:])
    return result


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
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        if (batch_dir/"RAW0.txt").exists() or (batch_dir/"Reader_CURRENT.txt").exists():
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "SOURCE_IMMUTABLE_AFTER_RAW0",
                f"Cannot run check-source after RAW0.txt is already bound for batch {batch_id}",
            )
        cm_rows = cm.read_chapter_map(novel_dir)

        encoding = (args.source_encoding or profile.get("source_encoding", "utf-8")).lower()
        if encoding not in {"utf-8", "utf-8-sig", "utf8", "gb18030"}:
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
        drops = _hygiene_removals(slices, profile)
        hyg_max_chars = cm.extract_zh_hygiene_config(profile)[0]
        zh_hygiene_noise_count = len(drops)
        zh_hygiene_samples = [dict(line=i,preview=r["text"][:120]) for i,r in list(drops.items())[:10]]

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
                    "EXCLUDE_REASON_REQUIRED",
                    "--exclude-chapters requires a non-empty --reason explaining owner approval.",
                )
            explicit_excluded = set(cm.parse_chapter_selection(raw_exclude_arg))
            excluded_chapters.update(explicit_excluded)

        rng_start = bs_doc["chapter_range"]["start"]
        rng_end = bs_doc["chapter_range"]["end"]
        reserved_chapters = list(range(rng_start, rng_end + 1))

        # Classify every chapter in chapter_range
        classifications: dict[int, dict[str, Any]] = {}
        body_missing_active: list[int] = []
        title_only_chapters: list[int] = []
        vip_paywall_stub_chapters: list[int] = []
        confirmed = set(cm.parse_chapter_selection(args.title_only)) if getattr(args,"title_only",None) else set()
        if (excluded_chapters | confirmed) - set(reserved_chapters):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_SELECTION", "Outside chapter range")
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
                    elif body_stripped=="[TITLE_ONLY]":
                        if ch in confirmed or existing_row and existing_row["status"]=="TITLE_ONLY":
                            status = "TITLE_ONLY"
                        else:
                            status = "BODY_MISSING"
                    else:
                        status = "NORMAL"
                else:
                    if ch in confirmed or (existing_row and existing_row["status"] == "TITLE_ONLY"):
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
        new_bs = copy.deepcopy(bs_doc)
        if explicit_excluded-set(reserved_chapters) or not new_active or confirmed - set(title_only_chapters):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_SELECTION", "Check range and title-only headings")
        new_bs["active_chapters"] = new_active
        new_bs["title_only"] = sorted(set(new_active) & set(title_only_chapters))
        new_bs.setdefault("chapters", {})
        for ch in reserved_chapters:
            if ch in excluded_chapters:
                new_bs["chapters"][str(ch)] = dict(state="excluded",reason=exclude_reason or "Previously excluded")
            elif new_bs["chapters"].get(str(ch),{}).get("state")=="excluded":
                new_bs["chapters"].pop(str(ch))

        map_rows = []
        if args.build_map:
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
                    "notes": existing_row["notes"] if existing_row else "",
                }
                map_rows.append(row_data)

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
        if not gate_errors:
            if excluded_chapters:
                utf8_bytes = utf8_bytes[:slices[0].start_byte] + b"".join(slices_by_ch[k].raw_bytes for k in new_active)
            slices = list(cm.indexed_chapters(utf8_bytes,profile,"source").values())
            if [x.chapter_num for x in slices] != new_active:
                raise cm.NWUError(cm.EXIT_CONFLICT, "CHECK_RANGE", str(new_active))
            volume_stats = _compute_source_volume_stats(slices, utf8_bytes, source_lang=str(profile.get("source_language") or "zh"))
            source_sha = cm.sha256_bytes(utf8_bytes)
            if (bs_doc.get("w3_chunks") or bs_doc.get("delivery_id")) and (
                    source_sha!=bs_doc.get("source_clean_sha") or new_active!=bs_doc["active_chapters"]):
                raise cm.NWUError(cm.EXIT_CONFLICT,"SOURCE_ALREADY_IN_USE","Keep existing work and compare the corrected source separately")
            if bs_doc.get("w3_chunks") or bs_doc.get("delivery_id"):
                return dict(status="NOOP",active_chapters=new_active,source_clean_sha=source_sha,volume_stats=volume_stats)
            tx_targets: list[tuple[Path, bytes | None]] = []
            clean_out_path = batch_dir / "SOURCE_CLEAN.txt"
            if args.build_map:
                if args.build_map and (not clean_out_path.is_file() or cm.read_bytes_strict(clean_out_path) != utf8_bytes):
                    cm.check_output_path(clean_out_path, batch_dir, workspace, novel_id=novel_id)
                    tx_targets.append((clean_out_path, utf8_bytes))
                new_bs["source_clean_sha"] = source_sha
                new_bs["stage"] = "W1"
            if new_bs != bs_doc and args.build_map:
                new_bs["updated_at"] = cm.utc_now_iso()
                bs_errs = vs.validate_json_schema(new_bs, vs.load_schema(cm.schemas_dir(workspace), "BATCH_STATE.schema.json", new_bs))
                bs_errs.extend(vs.validate_batch_state_invariants(new_bs))
                if bs_errs:
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_BATCH_STATE", bs_errs[0], {"errors": bs_errs})
                tx_targets.append((batch_dir / "BATCH_STATE.json", cm.dump_json_bytes(new_bs)))
            if map_rows:
                tx_targets.append(cm.updated_map(novel_dir,map_rows))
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
                    "map_updated": False,
                },
            )

        return {
            "status": "SOURCE_CHECKED",
            "next": "Report W1. Continue only if W2 was assigned and the range is clean, confirmed and has no drops." if args.build_map else "Preview only",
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
            "map_updated": bool(map_rows),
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

    src_path = cm.check_input_path(args.source_clean if args.source_clean is not None else batch_dir/"SOURCE_CLEAN.txt", workspace, novel_id=novel_id)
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
                "chapter_count": len(ch_map[term]),
                "chapters": sorted(ch_map[term])[:5],
            }
        )
        if len(kept) >= 200:
            break

    # Check if latest approved previous Reader exists for continuity
    bs_cur = cm.load_batch_state(workspace, batch_dir)
    cur_start = int((bs_cur.get("chapter_range") or {}).get("start") or 0) or None
    prev_reader_rel = _previous(novel_dir,cm.load_novel_profile(workspace,novel_dir),bs_cur,cur_start)
    result = {
        "schema_version": 1,
        "novel_id": novel_id,
        "batch_id": batch_id,
        "source_clean_sha": cm.sha256_bytes(raw_src),
        "known_master_terms_count": len(known_terms),
        "previous_reader_excerpt": prev_reader_rel,
        "pending_candidates": kept,
        "generated_at": cm.utc_now_iso(),
    }
    out_sha = cm.atomic_write_json(out_path, result)
    return {
        "status": "OK",
        "out": str(out_path),
        "out_sha256": out_sha,
        "candidate_count": len(kept),
        "previous_reader_excerpt": prev_reader_rel,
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


def _previous(nd, profile, state, first):
    if first <= 1:
        return ""
    try:
        piece = cm.reader_chapters(nd, profile, [first-1], edition_id=state["edition_id"])[0]
    except cm.NWUError as exc:
        if exc.code not in {"READER_MISSING", "CHAPTER_ON_HOLD", "READER_DRAFT"}:
            raise
        return f"Không có bản nối chắc chắn C{first-1}. Kiểm lại biên sau."
    return piece.raw_bytes.decode()[-1600:]


def _radar_rows(path):
    if path.suffix.lower() != ".jsonl":
        yield from _read_rows(path)
        return
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.strip():
                yield cm.strict_json_loads(line)


def _read_rows(path):
    raw = cm.read_utf8_strict(path)
    try:
        doc = cm.strict_json_loads(raw)
    except ValueError:
        return [cm.strict_json_loads(s) for s in raw.splitlines() if s.strip()]
    return doc if isinstance(doc,list) else [doc]


def _brief(nd,bd,state):
    """Use current style. Only read pinned briefs for historical deliveries."""
    canon = cm.current_style(cm.read_utf8_strict(nd/"CANON_STYLE.md"))
    name = state.get("delivery_id")
    if state.get("raw0_origin") == "manual" or not cm.pinned_delivery(state):
        return canon
    if name:
        folder = cm.assert_no_junction_escape(bd/"deliveries"/cm.validate_identifier(name,"delivery"),bd)
        roots = [folder]
    else:
        roots = [bd,*sorted((bd/"deliveries").glob("*"))]
    adapter = state.get("w3_adapter")
    if not name and state.get("source_clean_sha") and not (bd/"RAW0.txt").exists():
        # An unbound delivery from a previous lane is not a current assignment.
        return canon
    leaves = ("W3_DIRECT_BRIEF.md","STYLE.yaml","TRANSLATOR_BRIEF.md","style_brief.md")
    if adapter:
        leaves = {"agent_direct": leaves[:1], "tbl": leaves[1:2]}.get(adapter, leaves[2:])
    for leaf in leaves:
        options = {}
        for root in roots:
            file = cm.assert_no_junction_escape(root/leaf,bd)
            if file.is_file():
                options[cm.read_utf8_strict(file)] = file
        if len(options)>1:
            raise cm.NWUError(cm.EXIT_CONFLICT,"AMBIGUOUS_BRIEF",str(list(options.values())))
        if options:
            body = next(iter(options))
            digest = state.get("delivery_files",{}).get(leaf)
            if digest and cm.sha256_file(options[body])!=digest and not (bd/"RAW0.txt").exists():
                raise cm.NWUError(cm.EXIT_CONFLICT,"DELIVERY_CHANGED","Verify the revised delivery before assigning new work")
            if leaf=="STYLE.yaml":
                body = cm.extract_clean_style_yaml_body(body)
            missing = [line for line in canon.splitlines() if line.strip() and line.strip() not in body]
            return body + ("\n\n## CANON hiện hành, kiểm chỗ mâu thuẫn\n"+"\n".join(missing) if missing else "")
    if name and not (bd/"RAW0.txt").exists() and (adapter == "agent_direct" or any(leaf in state.get("delivery_files", {}) for leaf in leaves)):
        raise cm.NWUError(cm.EXIT_CONFLICT, "DELIVERY_MISSING", f"Missing pinned brief in {folder}")
    return canon


def _compact_mode(chunk):
    if "pack_mode" not in chunk:
        return False
    if chunk["pack_mode"] not in ("compact_v1", "compact_v2"):
        raise cm.NWUError(cm.EXIT_CONFLICT,"UNKNOWN_PACK_MODE",str(chunk["pack_mode"]))
    return True


def _window_glossary(terms,watchlist,text,*,compact=False,debt=None,risky=None,legacy=False):
    from workflow.helpers.terms import forms, watch_matches_term, sense_notes, present, active_projected_terms
    hits = active_projected_terms(terms,source_text=text,include_branch_c=True)
    hits.sort(key=lambda term:-max(len(s) for s in forms(term) if present(s,text)))
    rows, seen = [], set()
    watches = []
    for item in normalize_watch(watchlist):
        if item not in watches:
            watches.append(item)
    longer = set()
    if risky is not None:
        # Look only at actual hit forms, not at the number of entries in Master.
        import unicodedata as _ud
        all_hits = {word for term in hits for word in forms(term) if present(word,text)}
        longer = {word for word in all_hits if any(word != other and word in other for other in all_hits)}
        hit_cids = {term.get("canonical_id") for term in hits if term.get("canonical_id")}
        folded_text = _ud.normalize("NFKC", text).casefold()
        for term in terms:
            if not isinstance(term, dict) or term.get("decision_status") == "deprecated":
                continue
            cid = term.get("canonical_id")
            if not cid or cid in hit_cids:
                continue
            for word in forms(term):
                fw = _ud.normalize("NFKC", word).casefold()
                if fw and present(fw, folded_text):
                    risky.add(cid)
                    break
    for term in hits:
        matched = [word for word in forms(term) if present(word,text)]
        cid = term.get("canonical_id")
        if risky is not None and cid and (
                term.get("decision_status","approved") != "approved" or term.get("needs_research")
                or w2_open_note(display_note(term)) or term.get("uses")
                or term.get("scope", "global") != "global" or term.get("deprecated_targets")
                or term.get("ordinary_senses_note") or term.get("condition") or term.get("context_condition")
                or len(term.get("senses") or []) > 1 or term.get("negative_guards")
                or any(word != term["source"] or word in longer or len(word) == 1 for word in matched)):
            risky.add(cid)
        if compact:
            term = compact_term(term) if legacy else window_term(term)
        label = " | ".join(s for s in forms(term) if present(s,text))
        mode = term.get("decision_status","approved")
        meta = [str(term[k]) for k in ("canonical_id","scope","gender","remark","nicknames","ordinary_senses_note","witness","source_context_short","condition","context_condition","pronouns","address_notes","voice","usage_note") if term.get(k)]
        linked = [(i,item) for i,item in enumerate(watches) if watch_matches_term(item, term)]
        for i,item in linked:
            seen.add(i)
            other = item.get("expected_target")
            if other and other!=term["target"]:
                meta.append("Đích mâu thuẫn, mở lại cảnh · "+other)
            meta.extend(str(item[k]) for k in ("branch","remark","ordinary_senses_note","condition","context_condition","witness","source_context_short") if item.get(k))
        conditional = linked or mode.startswith("branch_") or term.get("scope")=="contextual" or any(
            term.get(k) for k in ("condition","context_condition","uses"))
        if debt is not None and term.get("canonical_id") and w2_open_note(display_note(term)):
            debt.add(term["canonical_id"])
        if not conditional and mode=="approved":
            hidden = ("global","unknown")
            meta = [str(term[k]) for k in ("gender","scope","remark","nicknames","ordinary_senses_note","source_context_short","pronouns","address_notes","voice","usage_note")
                    if term.get(k) and (k not in ("gender","scope") or term[k] not in hidden)]
            if term.get("canonical_id") and has_unresolved_remark(display_note(term)):
                meta.insert(0, term["canonical_id"])
            mode = ""
        if term.get("locked") and not any("ceo_lock" in x.casefold() for x in meta):
            meta.append("CEO_LOCK")
        meta = list(dict.fromkeys(v.strip() for v in [*meta,*sense_notes(term)]))
        lead = "xét đúng nghĩa trong cảnh" if conditional else "→"
        rows.append(f"- {label} {lead} {term['target']}"+"".join(" · "+x for x in [mode,*meta] if x))
    for i,item in enumerate(watches):
        matched = [s for s in forms(item) if present(s,text)]
        if i not in seen and matched:
            rows.append(f"- [{item.get('branch','?')}] {' | '.join(matched)} · {item.get('expected_target','')} · "
                        f"{item.get('remark','')} {item.get('ordinary_senses_note','')} {item.get('condition') or item.get('context_condition','')} {item.get('witness','')} {item.get('source_context_short','')}")
            seen.add(i)
    return rows,len(hits),len(seen)


def _authority(nd):
    from workflow.helpers.terms import load_cast
    from workflow.helpers.terms import validate_master
    doc = cm.read_json_file(cm.assert_no_junction_escape(nd/"MASTER_GLOSSARY.json",nd))
    if doc.get("schema_version")==2:
        cast = load_cast(nd)
        errors = validate_master(nd.parent.parent, nd, doc, cast=cast)
        if errors:
            raise cm.NWUError(cm.EXIT_USAGE,"INVALID_AUTHORITY",str(errors[:3]))
        doc["_cast"] = cast  # ephemeral authority snapshot, never persisted
    return doc


def _cast_lines(nd,master,state,chapters,text,parts,first_line=1,profile=None,tail="",*,legacy=False,projected=None):
    from workflow.helpers.terms import relations_for, active_projected_terms
    if master.get("schema_version")!=2:
        return []
    first = chapters[0]
    if first-1 in parts:
        tail = parts[first-1].raw_bytes.decode()[-1600:]
    elif profile is not None and first > 1 and first_line == 1:
        tail = _previous(nd,profile,state,first)
    if first_line>1:
        tail = (tail + b"".join(parts[first].raw_bytes.splitlines(True)[:first_line-1]).decode())[-1600:]
    rows = relations_for(nd,master["terms"],state.get("edition_id"),chapters,text,tail,cast=master.get("_cast"))
    if legacy:
        return ["CAST " + json.dumps(r,ensure_ascii=False,separators=(",",":")) for r in rows]

    scene_terms = projected if projected is not None else project(master["terms"], state.get("edition_id"), chapters)
    all_by_cid = {t["canonical_id"]: t for t in scene_terms if t.get("canonical_id")}
    scene_text = (tail + "\n" + text) if tail else text
    matched_by_cid = {
        t["canonical_id"]: t
        for t in active_projected_terms(scene_terms, source_text=scene_text, include_branch_c=True)
        if t.get("canonical_id")
    }

    def label_term(t):
        g = t.get("gender")
        return f"{t['target']} ({g})" if g and g not in ("unknown", "not_applicable") else t["target"]

    def fmt_side(data):
        out = []
        name = data.get("name")
        if name:
            out.append(f"name={name}")
        raw_ids = data.get("ids") or []
        if raw_ids:
            source_map = matched_by_cid if any(cid in matched_by_cid for cid in raw_ids) else all_by_cid
            matched = list(dict.fromkeys((source_map[cid]["target"], label_term(source_map[cid])) for cid in raw_ids if cid in source_map))
            if matched:
                if name and len(matched) == 1 and matched[0][0] == name:
                    out[-1] = f"name={matched[0][1]}"
                else:
                    out.append(" / ".join(dict.fromkeys(lbl for _, lbl in matched)))
            else:
                out.append(f"ids={raw_ids}")
        for k, v in data.items():
            if k not in ("name", "ids") and v not in (None, "", [], {}):
                out.append(f"{k}={v}")
        return " ".join(out)

    def fields(data):
        return " ".join(f"{k}={v}" for k,v in data.items() if v not in (None, "", [], {}))
    def render(edge):
        extra = {k:v for k,v in edge.items() if k not in ("id","from","to","from_ch","through_ch")}
        line = (f"CAST {edge['id']} C{edge['from_ch']}–{edge['through_ch'] or '*'} "
                f"{fmt_side(edge['from'])} → {fmt_side(edge['to'])} · {fields(extra)}")
        return " ".join(line.splitlines())
    return [render(edge) for edge in rows]


def _watch(bd):
    path = cm.assert_no_junction_escape(bd/"staging"/"w2_decisions.json",bd)
    return cm.read_json_file(path).get("w4_watchlist",[]) if path.exists() else []


def cmd_slice_window(workspace,args):
    nd = cm.get_novel_dir(workspace,args.novel)
    bd = cm.get_batch_dir(workspace,args.novel,args.batch)
    profile = cm.load_novel_profile(workspace,nd)
    state = cm.load_batch_state(workspace,bd)
    wanted = cm.parse_chapter_selection(args.chapters)
    out = cm.check_output_path(args.out_dir,bd/"staging",workspace,novel_id=nd.name)
    src = cm.indexed_chapters(cm.read_bytes_strict(bd/"SOURCE_CLEAN.txt"),profile,"source")
    if any(n not in state["active_chapters"] or n not in src for n in wanted):
        raise cm.NWUError(cm.EXIT_CONFLICT,"CHAPTER_NOT_IN_BATCH",str(wanted))
    rows = {}
    w4 = args.mode in ("w4-semantic","w4-native","w4-verify")
    target = {}
    snapshot = {}
    debt = set() if args.mode=="w2-source" else None
    risky = set() if debt is not None else None
    if w4:
        draft = cm.read_bytes_strict(cm.w4_target(bd))
        target = cm.indexed_chapters(draft, profile)
        snapshot["draft_sha256"] = cm.sha256_bytes(draft)
    scope = cm.draft_scope(bd) if w4 else None
    if scope is not None and not set(wanted) <= scope:
        raise cm.NWUError(cm.EXIT_CONFLICT,"CHAPTER_OUT_OF_W4_SCOPE",str(sorted(set(wanted)-scope)))
    if w4 and not set(wanted)<=set(target):
        raise cm.NWUError(cm.EXIT_CONFLICT,"READER_MISSING",str(wanted))
    def write_window(pack, order):
        out.mkdir(parents=True,exist_ok=False)
        data = cm.dump_json_bytes(pack) if getattr(args,"debug_json",False) else b""
        if data:
            cm.atomic_write_bytes(out/"window.json",data,create_only=True)
        if pack.get("risky_old_hits"):
            sources = {t["canonical_id"]: t["source"] for t in terms}
            pack = dict(pack, risky_old_hits=[f"{k}({sources[k]})" for k in pack["risky_old_hits"]])
        body = cm.scene_text(pack,numbered=args.mode in ("w4-semantic","w4-native")).encode()
        parts = cm.read_parts(out,body)
        return dict(read_parts=parts,out=str(out/"window.json") if data else parts[0],chapters=order,
                    mode=args.mode,size_bytes=len(data) if data else len(body),json_bytes=len(data),
                    reading_bytes=len(body),text_chars=len((data or body).decode()),**snapshot)
    if args.mode=="w4-verify":
        from workflow.helpers import review
        review.require(getattr(args,"draft_sha",None)==snapshot["draft_sha256"], "Use the current draft SHA")
        review.require(len(wanted)==1 and getattr(args,"lines",None), "Select one chapter and --lines")
        return write_window(review.verify_slice(src,target,wanted[0],cm.parse_chapter_selection(args.lines)),wanted)
    if args.mode=="w4-native":
        order = [n for n in target if n in set(wanted)]
        pack = dict(guidance='Đọc thuần đích theo thứ tự tới hết, có thể mở cùng lúc. Đọc nối chỗ bị cắt. Báo phần, dòng cuối đọc liền và khoảng thiếu. Dẫn chương, dòng, câu gượng, lặp, lệch xưng hô, giới, logic. Nêu cách hiểu khi vấp tên, hài, đơn vị hay lời biên tập. Không tự sửa hoặc đặt lại tên riêng.',
                    chapters={n:dict(target=target[n].raw_bytes.decode(),target_line=target[n].start_line) for n in order})
        return write_window(pack,order)
    from workflow.helpers.terms import forms, present as matches
    master = _authority(nd)
    terms = master["terms"]
    records = scoped_notes(cm.read_negative_keep(workspace,nd),state,wanted)
    watch = [] if master.get("schema_version")==2 else state["w4_watchlist"] if "w4_watchlist" in state else _watch(bd)
    for n in wanted:
        s = src[n]
        row = rows[n] = dict(source=s.raw_bytes.decode(),source_line=s.start_line)
        if w4:
            part = target[n]
            row.update(target=part.raw_bytes.decode(),target_line=part.start_line,
                       protected=cm.protected_spans(records,part))
        context = list(review_terms(terms,state.get("edition_id"),n)) if w4 else project(terms,state.get("edition_id"),[n])
        row["terms"] = _window_glossary(context,watch,row["source"],compact=True,debt=debt,risky=risky)[0]
        prior = _previous(nd,profile,state,n) if n-1 not in src else ""
        cast_text = row["source"] + "\n" + row["target"] if w4 else row["source"]
        row["terms"].extend(_cast_lines(nd,master,state,[n],cast_text,src,tail=prior,projected=context))
        if w4:
            for term in context:
                for old in old_names(term,row["target"]):
                    row["terms"].append(f"Check earlier form {old} · {term['source']} → {term['target']} · {display_note(window_term(term))}")
                labels = [term["target"], *(u["target"] for u in term.get("uses",[]))]
                if any(matches(v,row["target"]) for v in labels if v) and not any(matches(v,row["source"]) for v in forms(term)):
                    hint = "Compare target in context · "+term["source"]+" → "+term["target"]+" "+display_note(window_term(term))
                    if hint not in row["terms"]:
                        row["terms"].append(hint)
            row["exceptions"] = scoped_notes(records,state,[n])
        if n-1 not in wanted:
            if n-1 in src:
                row["context_only"] = src[n-1].raw_bytes.decode()[-1600:]
            else:
                row["context_only"] = prior
    def paths():
        for root in (bd,bd/"staging",nd):
            for name in ("w3_newterms_merged.json","W1_NOTES.md","DOMAIN_ERRORS_AND_LORE.md"):
                if name=="w3_newterms_merged.json" and (state.get("raw0_origin")=="manual" or not state.get("w3_merged_sha") or root!=bd/"staging"):
                    continue
                file = cm.assert_no_junction_escape(root/name,nd)
                if file.is_file():
                    yield str(file)
    pack = dict(chapters=rows, references=list(paths()),guidance=_brief(nd,bd,state))
    occurrences = {}
    for number, row in rows.items():
        for value in row["terms"]:
            occurrences.setdefault(value, set()).add(number)
    shared = {v: i for i,v in enumerate(v for v,ids in occurrences.items() if len(ids)>1)}
    if shared:
        pack["shared_terms"] = list(shared)
        for row in rows.values():
            row["terms"] = [shared.get(v,v) for v in row["terms"]]
    pack["chapters"] = pack.pop("chapters")
    if risky:
        pack["risky_old_hits"] = sorted(risky)
    if debt:
        pack["legacy_verify_ids"] = sorted(debt)
    if args.radar:
        data = _radar_rows(cm.check_input_path(args.radar,workspace,nd.name))
        pack["radar"] = [r for r in data if r.get("chapter_id") in wanted]
    if debt is not None:
        snapshot["legacy_verify_ids"] = sorted(debt)
        snapshot["risky_old_hits"] = sorted(risky)
    return write_window(pack,wanted)


_RETIRED_CONFIG_KEYS = frozenset({
    "default_w3_lane",
    "default_w3_adapter",
    "w3_lane",
    "w3_adapter",
    "no_ask_lane",
})


def _novel_lifecycle_status(profile: dict[str, Any]) -> str:
    val = profile.get("lifecycle_status")
    return val if val in ("active", "completed", "archived") else "active"


def _batch_busy_reasons(bd: Path, state: dict[str, Any]) -> list[str]:
    """Return concrete unfinished-work blockers. Historical validated chunk lists are NOT busy."""
    reasons: list[str] = []
    stage = state.get("stage")
    if stage == "CLOSED":
        return reasons
    if (bd / "staging" / "W4.txt").exists():
        reasons.append(f"w4_draft:{bd.name}")
    chunks = state.get("w3_chunks") if isinstance(state.get("w3_chunks"), list) else []
    unfinished = [c.get("chunk_id") for c in chunks if isinstance(c, dict) and c.get("status") != "validated"]
    if unfinished:
        reasons.append(f"unfinished_chunks:{bd.name}:{len(unfinished)}")
    if stage in ("W2", "W3") and (bd / "RAW0.txt").exists():
        reasons.append(f"raw0_pending:{bd.name}")
    return reasons


def _clean_config(workspace: Path, args: Any) -> dict[str, Any]:
    """Remove retired lane/adapter config keys for authorized scope with diff & immutable backup."""
    import io, zipfile
    novel_arg = getattr(args, "novel", None)
    nd = cm.get_novel_dir(workspace, novel_arg) if novel_arg else None
    include_prefs = bool(getattr(args, "include_user_prefs", False))
    apply = bool(getattr(args, "apply", False))

    def _run() -> dict[str, Any]:
        prof_orig_bytes: bytes | None = None
        prof_doc: dict[str, Any] = {}
        pp: Path | None = None
        removed_profile: dict[str, Any] = {}
        if nd is not None:
            pending = [str(p) for p in cm._iter_intent_files(nd)]
            if pending:
                raise cm.NWUError(cm.EXIT_CONFLICT, "WAL_PENDING", f"Resolve pending WAL intents before cleaning config: {pending[:5]}")
            pp = cm.assert_no_junction_escape(nd / "NOVEL_PROFILE.json", nd)
            prof_orig_bytes = cm.read_bytes_strict(pp) if pp.is_file() else None
            prof_doc = cm.read_json_file(pp) if pp.is_file() else {}
            if not isinstance(prof_doc, dict):
                raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_NOVEL_PROFILE", str(pp))
            removed_profile = {k: prof_doc[k] for k in sorted(_RETIRED_CONFIG_KEYS) if k in prof_doc}

        prefs_path = cm.assert_no_junction_escape(workspace / "user_config" / "USER_PREFERENCES.json", workspace)
        if prefs_path.is_symlink() or (prefs_path.exists() and (not prefs_path.is_file() or prefs_path.lstat().st_nlink != 1)):
            raise cm.NWUError(cm.EXIT_CONFLICT, "UNSAFE_USER_PREFERENCES", str(prefs_path))
        prefs_exists = prefs_path.is_file()
        prefs_orig_bytes = cm.read_bytes_strict(prefs_path) if prefs_exists else None
        prefs_doc = cm.read_json_file(prefs_path) if prefs_exists else {}
        if prefs_exists and not isinstance(prefs_doc, dict):
            raise cm.NWUError(cm.EXIT_CONFLICT, "INVALID_USER_PREFERENCES", str(prefs_path))
        prefs_top_keys = sorted(k for k in _RETIRED_CONFIG_KEYS if k in prefs_doc) if prefs_exists else []
        nprefs_all = prefs_doc.get("novel_prefs") if (prefs_exists and isinstance(prefs_doc.get("novel_prefs"), dict)) else {}
        matched_np_key = (
            (nd.name if nd.name in nprefs_all else next((k for k in nprefs_all if k.casefold() == nd.name.casefold()), None))
            if (nd is not None and isinstance(nprefs_all, dict))
            else None
        )
        novel_prefs_entry = nprefs_all.get(matched_np_key) if matched_np_key is not None else None
        prefs_novel_keys = sorted(k for k in _RETIRED_CONFIG_KEYS if isinstance(novel_prefs_entry, dict) and k in novel_prefs_entry)

        orphan_entries: dict[str, dict[str, Any]] = {}
        if nd is None and include_prefs and prefs_exists and isinstance(nprefs_all, dict):
            novels_root = workspace / "novels"
            existing_ids = {
                p.name.casefold()
                for p in (novels_root.iterdir() if novels_root.is_dir() and not novels_root.is_symlink() else [])
                if p.is_dir() and p.name != "_template" and not p.is_symlink()
            }
            for nid, entry in sorted(nprefs_all.items()):
                if nid.casefold() in existing_ids or not isinstance(entry, dict):
                    continue
                okeys = {k: entry[k] for k in sorted(_RETIRED_CONFIG_KEYS) if k in entry}
                if okeys:
                    orphan_entries[nid] = okeys

        removed_prefs: dict[str, Any] = {}
        removed_novel_prefs: dict[str, Any] = {}
        skipped_user_prefs: dict[str, Any] | None = None
        if include_prefs and prefs_exists:
            removed_prefs = {k: prefs_doc[k] for k in prefs_top_keys}
            if isinstance(novel_prefs_entry, dict):
                removed_novel_prefs = {k: novel_prefs_entry[k] for k in prefs_novel_keys}
        elif prefs_top_keys or prefs_novel_keys:
            skipped_user_prefs = {
                "user_prefs_keys": prefs_top_keys,
                "novel_prefs_keys": prefs_novel_keys,
                "requires_flag": "--include-user-prefs",
            }

        has_changes = bool(removed_profile or removed_prefs or removed_novel_prefs or orphan_entries)
        res: dict[str, Any] = {
            "status": ("PREVIEW" if has_changes else "NOOP") if not apply else ("CLEANED" if has_changes else "NOOP"),
            "novel_id": nd.name if nd is not None else None,
            "clean_config": True,
            "lifecycle_status": _novel_lifecycle_status(prof_doc) if nd is not None else None,
            "written": False,
            "removed_profile_keys": sorted(removed_profile),
            "removed_prefs_keys": sorted(removed_prefs),
            "removed_novel_prefs_keys": sorted(removed_novel_prefs),
            "diff": {
                "novel_profile": removed_profile,
                "user_prefs": removed_prefs,
                "novel_prefs": removed_novel_prefs,
            },
        }
        if orphan_entries:
            res["removed_orphan_novel_prefs"] = {nid: sorted(keys) for nid, keys in orphan_entries.items()}
            res["diff"]["orphan_novel_prefs"] = orphan_entries
        if skipped_user_prefs:
            res["skipped_user_prefs"] = skipped_user_prefs
        if not apply or not has_changes:
            return res

        backups: dict[str, str] = {}
        # Verify USER_PREFERENCES pre-image under system lock BEFORE committing NOVEL_PROFILE to avoid partial commits.
        if (removed_prefs or removed_novel_prefs or orphan_entries) and prefs_orig_bytes is not None:
            if cm.read_bytes_strict(prefs_path) != prefs_orig_bytes:
                raise cm.NWUError(cm.EXIT_CONFLICT, "USER_PREFERENCES_CHANGED", "USER_PREFERENCES.json changed during clean-config")

        if removed_profile and nd is not None and pp is not None and prof_orig_bytes is not None:
            new_prof = {k: v for k, v in prof_doc.items() if k not in removed_profile}
            new_prof_bytes = cm.dump_json_bytes(new_prof)
            archive = cm.assert_no_junction_escape(nd / "history" / f"clean_config_{cm.sha256_bytes(prof_orig_bytes)[:16]}.zip", nd)
            archive.parent.mkdir(parents=True, exist_ok=True)
            if not archive.exists():
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
                    z.writestr("NOVEL_PROFILE.json", prof_orig_bytes)
                cm.atomic_write_bytes(archive, buf.getvalue(), create_only=True)
            with zipfile.ZipFile(io.BytesIO(cm.read_bytes_strict(archive))) as z:
                if z.read("NOVEL_PROFILE.json") != prof_orig_bytes:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "BACKUP_MISMATCH", "NOVEL_PROFILE backup mismatch")
            cm.execute_write_ahead_transaction(
                nd,
                nd / "history",
                operation="clean_config",
                targets=[(pp, new_prof_bytes)],
                expected_before={pp: cm.sha256_bytes(prof_orig_bytes)},
            )
            if cm.read_bytes_strict(pp) != new_prof_bytes:
                raise cm.NWUError(cm.EXIT_CONFLICT, "READBACK_MISMATCH", "NOVEL_PROFILE readback mismatch")
            backups["novel_profile"] = str(archive)

        if (removed_prefs or removed_novel_prefs or orphan_entries) and prefs_orig_bytes is not None:
            live_bytes = cm.read_bytes_strict(prefs_path)
            if live_bytes != prefs_orig_bytes:
                raise cm.NWUError(cm.EXIT_CONFLICT, "USER_PREFERENCES_CHANGED", "USER_PREFERENCES.json changed during clean-config")
            new_prefs = dict(prefs_doc)
            for k in removed_prefs:
                new_prefs.pop(k, None)
            if (removed_novel_prefs or orphan_entries) and isinstance(new_prefs.get("novel_prefs"), dict):
                np_copy = dict(new_prefs["novel_prefs"])
                if removed_novel_prefs and matched_np_key is not None and isinstance(np_copy.get(matched_np_key), dict):
                    np_copy[matched_np_key] = {k: v for k, v in np_copy[matched_np_key].items() if k not in removed_novel_prefs}
                for nid, okeys in orphan_entries.items():
                    if isinstance(np_copy.get(nid), dict):
                        np_copy[nid] = {k: v for k, v in np_copy[nid].items() if k not in okeys}
                new_prefs["novel_prefs"] = np_copy
            new_prefs_bytes = cm.dump_json_bytes(new_prefs)
            bak_path = cm.assert_no_junction_escape(
                workspace / "user_config" / "backups" / f"clean_config_{cm.sha256_bytes(prefs_orig_bytes)[:16]}.json",
                workspace,
            )
            bak_path.parent.mkdir(parents=True, exist_ok=True)
            if not bak_path.exists():
                cm.atomic_write_bytes(bak_path, prefs_orig_bytes, create_only=True)
            if cm.read_bytes_strict(bak_path) != prefs_orig_bytes:
                raise cm.NWUError(cm.EXIT_CONFLICT, "BACKUP_MISMATCH", "USER_PREFERENCES backup mismatch")
            cm.atomic_write_bytes(prefs_path, new_prefs_bytes, verify_readback=True)
            backups["user_preferences"] = str(bak_path)

        res["written"] = True
        res["backups"] = backups
        return res

    sys_ctx = cm.NonBlockingFileLock(cm._system_lock_path(workspace)) if (apply and include_prefs) else contextlib.nullcontext()
    novel_ctx = cm.novel_commit_lock(nd) if (apply and nd is not None) else contextlib.nullcontext()
    with sys_ctx, novel_ctx:
        return _run()


def cmd_migrate_novel(workspace,args):
    """Migrate one selected novel. The verified archive retains the exact v1 snapshots."""
    clean_cfg = bool(getattr(args, "clean_config", False))
    include_prefs = bool(getattr(args, "include_user_prefs", False))
    patch_file = getattr(args, "patch_file", None)
    if clean_cfg and patch_file:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_ARGS", "Cannot combine --clean-config with --patch-file")
    if include_prefs and not clean_cfg:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_ARGS", "--include-user-prefs requires --clean-config")
    if clean_cfg:
        if not getattr(args, "novel", None) and not include_prefs:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_ARGS", "--novel or --include-user-prefs is required with --clean-config")
        return _clean_config(workspace, args)
    if not getattr(args, "novel", None):
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_ARGS", "--novel is required for Master migration")
    import io, zipfile
    from workflow.helpers.terms import sparse, validate_master, next_id
    from workflow.helpers.terms import watch_matches_term

    nd = cm.get_novel_dir(workspace,args.novel)
    def require(ok, message):
        if not ok:
            raise cm.NWUError(cm.EXIT_CONFLICT,"MIGRATION_REVIEW",str(message))

    def member(rel):
        return cm.assert_no_junction_escape(nd/rel,nd)

    with cm.novel_commit_lock(nd) if args.apply else contextlib.nullcontext():
        mp = member("MASTER_GLOSSARY.json")
        cp = member("CAST_RELATIONS.json")
        doc = cm.read_json_file(mp)
        require(doc.get("novel_id")==nd.name,mp)
        if doc.get("schema_version")==2:
            errors = validate_master(workspace, nd, doc)
            require(not errors,errors[:3])
            return dict(status="NOOP",novel_id=nd.name,written=False)
        pending = [str(p) for p in cm._iter_intent_files(nd)]
        require(not pending, f"Resolve pending WAL intents before migration: {pending[:5]}")
        require(doc.get("schema_version")==1 and not os.path.lexists(cp),"Expected v1 with no independent CAST")
        files = {member(k):None for k in ("MASTER_GLOSSARY.json","CANON_STYLE.md","DOMAIN_ERRORS_AND_LORE.md","NOVEL_PROFILE.json")}
        before = {p:cm.read_bytes_strict(p) for p in files}
        require(cm.read_json_file(mp)==doc,"Master changed while reading")
        raw = doc["terms"]
        terms = live_glossary(doc)["terms"]
        for old,t in zip(raw,terms):
            if old.get("authority_tier")=="ceo_locked" or old.get("target_lock")=="ceo_lock":
                t["locked"] = True
            if t.get("decision_status","").startswith("branch_"):
                note = t.get("remark") or t.get("source_context_short")
                if note:
                    t["usage_note"] = note
                    if t.get("remark")==note:
                        t.pop("remark")
        result = dict(status="PREVIEW",novel_id=nd.name,source_terms=len(raw),
                      locked=sum(bool(t.get("locked")) for t in terms),written=False)
        changes, history, review = {}, [], []
        for bd in sorted(member("batches").iterdir()) if member("batches").is_dir() else ():
            bp = member(bd/"BATCH_STATE.json")
            if not bp.is_file():
                continue
            state = cm.read_json_file(bp)
            require(state.get("novel_id")==nd.name and state.get("batch_id")==bd.name,bp)
            watches = state["w4_watchlist"] if "w4_watchlist" in state else _watch(bd)
            history.extend((state["batch_id"],w) for w in watches)
            if state.get("stage") not in ("W2","W3"):
                busy = _batch_busy_reasons(bd, state)
                require(not busy, f"Finish active work before migration: {busy}")
                continue
            busy = _batch_busy_reasons(bd, state)
            require(not busy, f"Finish assigned chunks or reconcile the delivery first: {bd.name} ({', '.join(busy)})")
            if state.get("delivery_id") or state.get("delivery_files"):
                pins = state.get("delivery_files",{})
                require(state.get("w3_adapter")=="agent_direct" and state.get("delivery_id")=="w2_tbl_preview"
                        and set(pins)=={"SOURCE_CLEAN.txt","STYLE.yaml","BATCH_GLOSSARY.json"}
                        and pins["SOURCE_CLEAN.txt"]==state.get("source_clean_sha"),"Previously issued delivery: "+bd.name)
                for k,digest in pins.items():
                    path = member(bd/k if k=="SOURCE_CLEAN.txt" else bd/"deliveries"/k)
                    require(cm.sha256_file(path)==digest,"Changed preview: "+k)
                state.pop("delivery_files")
                state.pop("delivery_id")
                result["detached_preview"] = bd.name
            if watches:
                ch = state["active_chapters"]
                for w0 in normalize_watch(watches,strict=True):
                    hits = [t for t in terms if watch_matches_term(w0,t)]
                    note = w0["ordinary_senses_note"]
                    wanted = w0["expected_target"]
                    src = w0["term_cn"]
                    if len(note)==240:
                        review.append(dict(source=src,check="note boundary"))
                    if not hits:
                        require(w0["branch"]=="C","Reconcile unbound B: "+src)
                        terms.append(dict(canonical_id=next_id(terms,nd.name),source=src,
                                          source_variants=w0.get("source_variants",[]),target=wanted,
                                          decision_status="branch_c_watchlist",category="entity.term",scope="arc",
                                          usage_note=note,provenance=bd.name,uses=[dict(edition_id=state["edition_id"],
                                          from_chapter=min(ch),through_chapter=max(ch),target=wanted)]))
                    else:
                        require(len(hits)==1,"Resolve ambiguous identity: "+src)
                        term = hits[0]
                        if wanted!=term["target"] or note not in term.get("usage_note",""):
                            review.append(dict(source=src,id=term["canonical_id"],check="compare historical decision"))
                            rule = dict(edition_id=state["edition_id"],from_chapter=min(ch),through_chapter=max(ch),
                                        condition=note,target=wanted)
                            if rule not in term.get("uses",[]):
                                require(not term.get("locked"),"Locked: "+term["canonical_id"])
                                term.setdefault("uses",[]).append(rule)
            if "w4_watchlist" in state or bd.name==result.get("detached_preview"):
                before[bp]=cm.read_bytes_strict(bp)
                state.pop("w4_watchlist",None)
                changes[bp]=cm.dump_json_bytes(state)
        result.update(watch_count=len(history),added=len(terms)-len(raw),review=review)
        patch = cm.read_json_file(cm.check_input_path(args.patch_file,workspace,novel_id=nd.name)) if args.patch_file else {}
        require(isinstance(patch,dict) and set(patch)<={"terms","relations","canon_style","domain_errors","profile_notes"},"Unexpected patch fields")
        known = {t["canonical_id"]:t for t in terms}
        changed = set()
        for row in patch.get("terms",[]):
            require(isinstance(row,dict) and set(row)<={"canonical_id","voice","usage_note","uses","senses"},"Invalid term correction")
            key = row.get("canonical_id")
            require(key in known and key not in changed,key)
            changed.add(key)
            require(not known[key].get("locked") or not ({"uses","senses"} & row.keys()),"Locked: "+key)
            known[key].update(row)
        cast = dict(schema_version=1,novel_id=nd.name,relations=patch.get("relations",[]))
        dest = dict(doc,schema_version=2,updated_at=cm.utc_now_iso(),terms=[sparse(t) for t in terms])
        issues = validate_master(workspace,nd,dest,cast=cast)
        changes[mp] = _dump_one_record_per_line_json_bytes(dest)
        changes[cp] = _dump_one_record_per_line_json_bytes(cast)
        for field,filename in (("canon_style","CANON_STYLE.md"),("domain_errors","DOMAIN_ERRORS_AND_LORE.md")):
            if field in patch:
                require(isinstance(patch[field],str) and patch[field].strip(),field)
                changes[member(filename)]=patch[field].encode("utf-8")
        if "profile_notes" in patch:
            pp = member("NOVEL_PROFILE.json")
            require(isinstance(patch["profile_notes"],str),"Invalid profile notes")
            changes[pp]=cm.dump_json_bytes(dict(cm.read_json_file(pp),notes=patch["profile_notes"]))
        style = member("CANON_STYLE.md")
        result.update(issues=issues,master_bytes=len(changes[mp]),cast_count=len(cast["relations"]),
                      canon_bytes=len(changes.get(style,before[style])),qa_required=True)
        if not args.apply:
            return result
        require(not issues,issues[:10])
        # Write and read back one immutable copy before touching the working files.
        archive = member("history/migration_v1_"+cm.sha256_bytes(before[mp])[:16]+".zip")
        archive.parent.mkdir(parents=True,exist_ok=True)
        if not archive.exists():
            buf = io.BytesIO()
            with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
                for p,data in before.items():
                    z.writestr(p.relative_to(nd).as_posix(),data)
            cm.atomic_write_bytes(archive,buf.getvalue(),create_only=True)
        with zipfile.ZipFile(io.BytesIO(cm.read_bytes_strict(archive))) as z:
            require(len(z.namelist())==len(before) and all(
                z.read(p.relative_to(nd).as_posix())==data for p,data in before.items()),"Backup mismatch")
        expected = {p:cm.sha256_bytes(data) for p,data in before.items()}
        expected[cp] = None
        cm.execute_write_ahead_transaction(nd,nd/"history",operation="migrate_novel",targets=list(changes.items()),expected_before=expected)
        require(all(cm.read_bytes_strict(p)==data for p,data in changes.items()),"Migration readback mismatch")
        result.update(status="REVIEW",written=True,backup=str(archive),backup_sha256=cm.sha256_file(archive))
        return result


def _active_source_ids(terms):
    """Exact source or alias, with no guess when more than one active ID matches."""
    owners = {}
    for term in terms:
        if term.get("decision_status") == "deprecated":
            continue
        cid = term["canonical_id"]
        for form in {term["source"], *term.get("source_variants", [])}:
            if owners.setdefault(form, cid) != cid:
                owners[form] = None
    return owners


def _w2_qa(workspace, nd, bd, args, master):
    """Show final decisions beside their independent inputs without applying a patch."""
    from workflow.helpers.guarded_patch import _load_proposals, _NON_WRITE_DECISIONS
    proposals, by_qa, aliases = _load_proposals(workspace, nd, args.proposal, for_qa=True)
    old = {t["canonical_id"]: t for t in master()}
    owners = None
    issues, seen, views, destinations = [], set(), [], {}
    fields = ("canonical_id", "source", "target", "source_variants", "decision_status",
              "meaning", "scope", "uses", "senses", "usage_note", "remark", "gender")
    def snapshot(term):
        return {k: term[k] for k in fields if k in term}

    names = {cid: [term["source"], term["target"]] for cid, term in old.items()}
    for filename in args.inputs:
        path = cm.check_input_path(filename, workspace, novel_id=nd.name)
        for i, item in enumerate(_read_rows(path), 1):
            if not isinstance(item, dict) or not isinstance(item.get("term", {}), dict):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_ITEM", f"{path.name}:{i}")
            ref = f"{path.name}:{i}"
            inner = cm.normalize_term_fields(item)
            row = {**item, **inner}
            for k in ("term", "discard_reason", "override_reason"):
                row.pop(k, None)
            if "from" in row and "to" in row:
                views.append(dict(ref=ref, relation=row))
                continue
            pack = str(row.get("pack") or row.get("proposal_pack") or "").strip()
            qid = str(row.get("qa_id") or "").strip()
            key = (pack, qid)
            if proposals:
                keys = [k for k in by_qa.get(qid, []) if not pack or k[0] in aliases.get(pack, {pack})]
                if len(keys) == 1:
                    key = keys[0]
                if len(keys) != 1 or key in seen:
                    issues.append(f"{ref}: missing, duplicate or ambiguous proposal {key}")
                else:
                    seen.add(key)
            prop = proposals.get(key, {})
            action = row.get("decision") or row.get("resolution") or row.get("op")
            update = action in ("update", "adjust_master", "master_adjustment")
            cid = str(row.get("canonical_id") or "").strip()
            if update and not cid and isinstance(row.get("source"), str):
                if owners is None:
                    owners = _active_source_ids(old.values())
                cid = owners.get(row["source"])
            else:
                cid = cid or prop.get("canonical_id")
            before = snapshot(old.get(cid, {}))
            view = dict(ref=ref, proposal=prop, decision=row)
            views.append(view)
            if before:
                view["before"] = before
            src = row.get("source") or before.get("source") or prop.get("source")
            if before and "source_variants" in row:
                view["variant_mode"] = "replace" if row.get("replace_source_variants") else "append"
            if prop and (row.get("source", prop["source"]) != prop["source"]
                         or prop.get("canonical_id") not in (None, cid)
                         or (action not in _NON_WRITE_DECISIONS and before
                              and prop["source"] not in [before["source"], *before.get("source_variants", [])])):
                issues.append(f"{ref}: source or ID mismatch")
            if action in _NON_WRITE_DECISIONS:
                continue
            dst = row.get("target", before.get("target"))
            if not src or not dst or (update and not before):
                issues.append(f"{ref}: incomplete source, target or current entry")
            if before and "target" not in row:
                view["kept_target"] = dst
            if cid:
                names[cid] = [src, dst]
            if qid:
                destinations[key] = [src, dst]

    for view in views:
        if "relation" in view:
            labels = {}
            for side in ("from","to"):
                end = view["relation"][side]
                if not isinstance(end, dict) or not isinstance(end.get("ids", []), list):
                    issues.append(f"{view['ref']}: check {side} format")
                    continue
                if not (end.get("ids") or end.get("triggers")):
                    issues.append(f"{view['ref']}: missing {side} endpoint")
                for cid in end.get("ids", []):
                    if not isinstance(cid, str) or cid not in names:
                        issues.append(f"{view['ref']}: unknown {cid}")
                    else:
                        labels[cid] = names[cid]
            view["names"] = labels
            continue
        row = view["decision"]
        action = row.get("decision") or row.get("resolution") or row.get("op")
        if action in ("merge","merged"):
            ref = str(row.get("merged_into") or row.get("merge_into") or row.get("canonical_id") or row.get("target") or "").strip()
            pack, sep, qid = ref.rpartition(":")
            keys = [(pack, qid)] if sep else by_qa.get(ref, [])
            candidates = [destinations.get(k) for k in keys]
            if ref in names:
                candidates.append(names[ref])
            if len(candidates) == 1 and candidates[0]:
                view["merged_label"] = candidates[0]
            else:
                issues.append(f"{view['ref']}: unresolved merge {ref}")

    missing = [dict(pack=p, qa_id=q, source=proposals[p,q]["source"]) for p,q in sorted(proposals.keys()-seen)]
    result = dict(status="REVIEW" if issues or missing else "OK", resolve_first=issues,
                  unaccounted_proposals=missing if proposals else None, items=len(views), written=False)
    if not args.check_only:
        if not args.out:
            raise cm.NWUError(cm.EXIT_USAGE, "MISSING_OUTPUT", "Supply --out")
        out = cm.check_output_path(args.out, bd/"staging", workspace, novel_id=args.novel)
        data = cm.dump_jsonl_bytes(views)
        out.mkdir(parents=True, exist_ok=False)
        result.update(written=True, read_parts=cm.read_parts(out, data))
    return result


def cmd_reduce_staging(workspace,args):
    nd = cm.get_novel_dir(workspace,args.novel)
    bd = cm.get_batch_dir(workspace,args.novel,args.batch)
    rows, unresolved, seen = [], [], {}
    emit = getattr(args,"emit_2b_packs",False)
    if emit and args.stage!="w2":
        raise cm.NWUError(cm.EXIT_USAGE,"W2_ONLY","Research packs require --stage w2")
    cached = None
    def master():
        nonlocal cached
        if cached is None:
            path = cm.assert_no_junction_escape(nd/"MASTER_GLOSSARY.json", nd)
            cached = cm.read_json_file(path).get("terms", []) if path.is_file() else []
        return cached

    if args.stage == "w2-qa":
        return _w2_qa(workspace, nd, bd, args, master)
    if getattr(args, "proposal", None):
        raise cm.NWUError(cm.EXIT_USAGE, "W2_QA_ONLY", "--proposal requires --stage w2-qa")
    owners = None
    research = {}
    lookup_rows = set()
    qa_identity = {}
    for filename in args.inputs:
        file = cm.check_input_path(filename,workspace,args.novel)
        for row in _read_rows(file):
            if not isinstance(row,dict):
                raise cm.NWUError(cm.EXIT_USAGE,"INVALID_ITEM",str(file))
            if args.stage=="w2":
                if "term" in row and not isinstance(row["term"],dict):
                    raise cm.NWUError(cm.EXIT_USAGE,"INVALID_ITEM",str(file))
                term = cm.normalize_proposal(row, file.name)
                src_name = term.get("source")
                value = term.get("target") or term.get("expected_target")
                identity = (row["pack"],row["qa_id"])
                if row.get("op") == "adjust_master" and not (term.get("canonical_id") or row.get("canonical_id")):
                    if owners is None:
                        owners = _active_source_ids(master())
                    if cid := owners.get(src_name):
                        term["canonical_id"] = cid
                prior_row = qa_identity.setdefault(identity,row)
                if prior_row is not row:
                    def core(obj):
                        return {k:v for k,v in {**obj,**obj.get("term",{})}.items()
                                if k not in {"term","chapters","source_variants"}}
                    if core(prior_row)!=core(row):
                        unresolved.append(dict(file=file.name, pack=identity[0], qa_id=identity[1],
                                               qa_identity_conflict=[core(prior_row),core(row)]))
                    else:
                        dest_term = prior_row.get("term",prior_row)
                        for field in ("chapters","source_variants"):
                            for other in (row,term) if row is not term else (row,):
                                if isinstance(other.get(field),list):
                                    dest = (prior_row if field in prior_row else dest_term).setdefault(field,[])
                                    dest.extend(v for v in other[field] if v not in dest)
                        continue
                key = (src_name, *(str(term.get(k) or row.get(k) or "") for k in ("canonical_id","meaning","sense_id","edition_id","scope","condition","context_condition","question")))
                flags = [obj["needs_research"] for obj in (row, term) if "needs_research" in obj]
                if any(type(v) is not bool for v in flags):
                    unresolved.append(dict(file=file.name,source=src_name,invalid="needs_research"))
                lookup = any(v is True for v in flags)
                if key[0] and (not value or lookup):
                    group = research.setdefault((key[1] or key[0],*key[2:8]),[])
                    pos = rows.index(row)+1 if row in rows else len(rows)+1
                    if lookup:
                        lookup_rows.add(pos)
                    if pos not in group:
                        group.append(pos)
                if not value or lookup or row.get("op") not in ("new_term","adjust_master","watchlist") or not key[0]:
                    unresolved.append(dict(file=file.name,unknown=row))
                else:
                    from workflow.helpers.terms import interval
                    # Missing details need review, but the proposal can still conflict.
                    missing = []
                    if (row["op"] == "watchlist" or any(obj.get("branch") in ("B", "C") for obj in (row, term))):
                        if not any(isinstance(obj.get(k), str) and obj[k].strip() for obj in (row, term)
                                   for k in ("ordinary_senses_note", "condition", "context_condition", "usage_note")):
                            missing.append("ordinary_senses_note")
                    if row["op"] == "adjust_master" and not any(
                            isinstance(obj.get("canonical_id"), str) and obj["canonical_id"].strip() for obj in (row, term)):
                        missing.append("canonical_id")
                    if missing:
                        unresolved.append(dict(file=file.name, source=key[0], missing=missing))
                    lo,hi = interval({**row, **term})
                    prior = seen.setdefault(key, [])
                    for start,stop,other in prior:
                        if value!=other and (stop is None or lo<=stop) and (hi is None or start<=hi):
                            unresolved.append(dict(source=key[0],alternatives=[other,value]))
                    prior.append((lo,hi,value))
            if row not in rows:
                rows.append(row)
    if not args.check_only:
        if not args.out:
            raise cm.NWUError(cm.EXIT_USAGE,"MISSING_OUTPUT","Supply --out")
        out = cm.check_output_path(args.out,bd/"staging",workspace,novel_id=args.novel)
        cm.atomic_write_bytes(out,cm.dump_jsonl_bytes(rows),create_only=True)
    result = dict(status="REVIEW" if unresolved else "OK",resolve_first=unresolved,
                  items=len(rows),written=not args.check_only)
    if emit:
        roots = {}
        root_senses = {}
        for key,indices in research.items():
            roots.setdefault(key[0],[]).extend(indices)
            sense_tag = " / ".join(x for x in key[1:] if x)
            if sense_tag:
                root_senses.setdefault(key[0], set()).add(sense_tag)
        def category(root):
            row = rows[roots[root][0]-1]
            return str(row.get("term",row).get("category") or "")
        locked_terms = [t for t in (master() if roots else [])
                        if t.get("locked") or t.get("target_lock") == "ceo_lock" or t.get("authority_tier") == "ceo_locked"]
        row_bytes = [len(json.dumps(r, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) + 1 for r in rows]
        max_roots_per_pack = 40
        max_bytes_per_pack = 35_000
        groups = []
        for k in sorted(roots, key=category):
            idx_list = sorted(set(roots[k]))
            related_locked = [
                {"canonical_id": t["canonical_id"], "source": t["source"], "target": t["target"]}
                for t in locked_terms
                if t.get("source") and (k in t["source"] or t["source"] in k)
            ]
            # Split an oversized single root into parts so all evidence fits the byte budget.
            chunks_for_root, cur_rows, cur_b = [], [], 0
            for idx in idx_list:
                rb = row_bytes[idx-1]
                if cur_rows and cur_b + rb > max_bytes_per_pack:
                    chunks_for_root.append((cur_rows, cur_b))
                    cur_rows, cur_b = [idx], rb
                else:
                    cur_rows.append(idx)
                    cur_b += rb
            if cur_rows:
                chunks_for_root.append((cur_rows, cur_b))
            for part_no, (part_rows, part_b) in enumerate(chunks_for_root, 1):
                entry = dict(root=k, rows=part_rows, bytes=part_b,
                             needs_research_rows=[i for i in part_rows if i in lookup_rows])
                if len(chunks_for_root) > 1:
                    entry.update(part=part_no, parts=len(chunks_for_root))
                qa_ids = sorted({str(rows[i-1].get("qa_id") or rows[i-1].get("term", rows[i-1]).get("qa_id") or "").strip()
                                 for i in part_rows} - {""})
                if qa_ids:
                    entry["qa_ids"] = qa_ids
                if root_senses.get(k):
                    entry["senses"] = sorted(root_senses[k])
                if related_locked:
                    entry["related_locked"] = related_locked
                groups.append(entry)
        packs, cur_pack, cur_pack_bytes = [], [], 0
        for g in groups:
            gb = g["bytes"]
            if cur_pack and (len(cur_pack) >= max_roots_per_pack or cur_pack_bytes + gb > max_bytes_per_pack):
                packs.append(cur_pack)
                cur_pack, cur_pack_bytes = [g], gb
            else:
                cur_pack.append(g)
                cur_pack_bytes += gb
        if cur_pack:
            packs.append(cur_pack)
        result["research_packs"] = packs
        result["root_count"] = len(roots)
        result["web_root_count"] = len({g["root"] for g in groups if g["needs_research_rows"]})
        if not args.check_only:
            result["rows_file"] = str(out)
            result["resolve_first"] = [dict(file=item["file"],row=rows.index(item["unknown"])+1)
                                       if "unknown" in item else item for item in unresolved]
    elif args.stage=="w2":
        result["research_groups"] = [dict(root=k[0],rows=v) for k,v in research.items()]
    return result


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
    posted = set()
    pdoc = {}
    chapter_map_read_error: str | None = None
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
                    if pdoc.get("primary_edition_id",r["edition_id"]) != r["edition_id"]:
                        continue
                    try:
                        ch_num = int(str(r.get("canonical_chapter", "")).strip())
                    except ValueError:
                        continue
                    if ch_num > mm:
                        mm = ch_num
                    if cm.already_posted(r):
                        posted.add(ch_num)
                        mp = max(mp,ch_num)
                max_mapped = mm
                max_posted = mp
            except (cm.NWUError, OSError) as exc:
                max_mapped = None
                max_posted = None
                chapter_map_read_error = str(exc)
    inc_summary = (
        "Compare missing chapters and last accepted scene before continuing"
        if max_posted is not None
        else "Repair/verify CHAPTER_MAP.csv before ingesting grown source"
    )
    info: dict[str, Any] = {
        "triage": "EXISTING_NOVEL_DISPATCH",
        "novel_id": actual_id,
        "novel_dir": str(novel_dir) if novel_dir is not None else None,
        "display_title": display_title,
        "max_mapped_chapter": max_mapped,
        "max_posted_chapter": max_posted, "posted_chapters": sorted(posted),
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
    if existing_dir is not None and existing_dir.is_dir() and any(existing_dir.iterdir()) and not any(cm.work_members(existing_dir)):
        raise cm.NWUError(cm.EXIT_CONFLICT,"EXISTING_NOVEL_DISPATCH","Choose a fresh directory for atomic initialization. Only OS metadata found, no novel was identified.")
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
    pin_primary = bool(getattr(args, "pin_primary_source", False))
    pin_source_arg = getattr(args, "primary_source_file", None)
    if pin_primary or pin_source_arg is not None:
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
        # Seed only facts of the pinned text. Leave mixed endings to W1.
        if pin_src_path.suffix.lower() == ".txt" and b"\0" not in src_bytes:
            try:
                text, encoding, _, _ = _decode_split_source_bytes(src_bytes, None)
            except (cm.NWUError, UnicodeError):
                pass  # Preserve the original even if the source needs conversion.
            else:
                if encoding in {"utf-8", "gb18030"}:
                    prof["source_encoding"] = encoding
                    lf, cr = text.count("\n"), text.count("\r")
                    if not cr or cr == lf == text.count("\r\n"):
                        prof["source_eol"] = "CRLF" if cr else "LF"
                        prof["trailing_eol"] = text.endswith("\n")
                        prof["blank_line_policy"] = _paragraph_spacing(text.splitlines())
        prof["source_authority_state"] = "PINNED_PRIMARY"
        prim_ed_id = str(prof.get("primary_edition_id") or "")
        pinned_prov_str = f"init_novel_pin:{pin_src_path.name}:{len(src_bytes)}B:{cm.utc_now_iso()}"
        for ed in prof.get("editions", []):
            if str(ed.get("edition_id") or "").casefold() == prim_ed_id.casefold():
                ed["source_relpath"] = f"SOURCE/ORIGINAL/{pin_src_path.name}"
                ed["status"] = "PRIMARY"
                ed["source_sha256"] = pin_sha
                ed["pinned_provenance"] = pinned_prov_str
                break

    selected_genres = [s for s in [prof.get("primary_genre"), *prof.get("secondary_mixins",[])] if s]
    references = [cm.resolve_genre_preset(workspace,s)[0].relative_to(workspace).as_posix()
                  for s in selected_genres]
    prof["effective_config"] = {
        "zh_hygiene_max_line_chars": cm.ZH_HYGIENE_MAX_LINE_CHARS,
        "dialogue_openers": list(cm.ZH_DIALOGUE_OPENERS),
    }

    schema_dir = workspace / "workflow" / "schemas"
    prof_schema = vs.load_schema(schema_dir, "NOVEL_PROFILE.schema.json", prof)
    errs = vs.validate_json_schema(prof, prof_schema) + vs.validate_novel_profile_invariants(prof)
    if errs:
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "INVALID_NOVEL_PROFILE_INIT",
            f"Invalid novel profile parameters for {novel_id!r}: {errs[0]}",
            {"errors": errs},
        )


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
            
            "NEGATIVE_KEEP.jsonl",
        ):
            src_f = tpl_dir / fname
            if src_f.exists() or src_f.is_symlink():
                cm.assert_no_junction_escape(src_f, tpl_dir)
                if src_f.is_file():
                    if fname in {"CANON_STYLE.md", "DOMAIN_ERRORS_AND_LORE.md"}:
                        header, newline, body = cm.read_bytes_strict(src_f).partition(b"\n")
                        header = header.replace(b"`__NOVEL_ID__`", f"`{novel_id}`".encode(), 1)
                        cm.atomic_write_bytes(stage_dir / fname, header + newline + body, verify_readback=True)
                    else:
                        shutil.copy2(src_f, stage_dir / fname)
        cm.atomic_write_json(stage_dir / "NOVEL_PROFILE.json", prof)
        cm.atomic_write_json(stage_dir / "MASTER_GLOSSARY.json", mg_doc)
        cast = cm.read_json_file(tpl_dir / "CAST_RELATIONS.json")
        cm.atomic_write_json(stage_dir / "CAST_RELATIONS.json", dict(cast, novel_id=novel_id))
        for rel_sub in ("SOURCE/ORIGINAL", "SOURCE/WITNESSES", "SOURCE/CORRECTED", "batches", "staging",
                        "assets/covers", "assets/banners", "assets/illustrations"):
            (stage_dir / rel_sub).mkdir(parents=True, exist_ok=True)
        if pin_primary or pin_source_arg is not None:
            original = stage_dir / "SOURCE/ORIGINAL" / pin_src_path.name
            with original.open("xb") as out:
                out.write(src_bytes)
            if cm.sha256_file(original) != pin_sha:
                raise cm.NWUError(cm.EXIT_IO,"SOURCE_COPY","Pin readback failed")
        if existing_dir is not None and existing_dir.is_dir() and not any(p.name != ".gitkeep" for p in existing_dir.iterdir()):
            for gk in list(existing_dir.iterdir()):
                if gk.name == ".gitkeep" and cm.unique_link(gk) and not gk.stat().st_size:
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

    return {
        "status": "OK",
        "operation": "batch.init-novel",
        "guide_paths": references,
        "triage": "NEW_NOVEL",
        "novel_id": novel_id,
        "novel_dir": str(target_dir),
        "display_title": prof["display_title"],
        "primary_genre": prof.get("primary_genre"),
        "secondary_mixins": prof.get("secondary_mixins", []),
        "genre_references": references,
        "export_profile": prof["export_profile"],
    }


# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------


def _chunk_path(bd,name):
    if not name or Path(name).is_absolute() or ".." in Path(name).parts:
        raise cm.NWUError(cm.EXIT_CONFLICT,"INVALID_CHUNK_PATH",str(name))
    path = cm.assert_no_junction_escape(bd/name,bd)
    if not cm.is_within(path,bd/"staging"):
        raise cm.NWUError(cm.EXIT_CONFLICT,"INVALID_CHUNK_PATH",str(name))
    return path


def _chunk_source(parts, chunk):
    text = b"".join(parts[n].raw_bytes for n in chunk["chapters"])
    if chunk.get("lines"):
        first,last = chunk["lines"]
        text = b"".join(text.splitlines(True)[first-1:last])
    return text.decode()


def _read_output(bd, chunk):
    path = _chunk_path(bd,chunk.get("output_relpath"))
    data = cm.read_bytes_strict(path)
    if cm.sha256_bytes(data)!=chunk.get("output_sha256"):
        raise cm.NWUError(cm.EXIT_CONFLICT,"CHUNK_OUTPUT_CHANGED",str(path))
    return data.decode()


def _context(parts,nd,bd,profile,state,chunk,prior_id=None,style=None):
    first = chunk["chapters"][0]
    start = (chunk.get("lines") or [1])[0]
    prev = first if start>1 else first-1
    for c in state.get("w3_chunks",[]):
        if c.get("status")!="validated" or c["chapters"][-1]!=prev:
            continue
        if start>1:
            if not c.get("lines") or c["lines"][1]!=start-1:
                continue
        elif c.get("lines") and c["lines"][1]!=len(parts[prev].raw_bytes.splitlines()):
            continue
        return _read_output(bd,c)[-1600:]
    if prior_id:
        previous = next((c for c in state["w3_chunks"] if c["chunk_id"]==prior_id),None)
        if (previous and previous["status"]=="assigned" and previous["chapters"][-1]==prev
                and prior_id!=chunk["chunk_id"]
                and (previous.get("lines") or [0,len(parts[prev].raw_bytes.splitlines())])[1]
                    == (start-1 if start>1 else len(parts[prev].raw_bytes.splitlines()))
                and previous.get("prefix") and previous["prefix"].split("/")[-1]=="brief_"+cm.sha256_bytes(style.encode())[:16]+".md"):
            return "Continue only after translating "+prior_id+" in this session. If unavailable, request reissue."
    if start>1:
        chunk["check_seam"] = True
        return "Kiểm lại nối đoạn · nguồn\n"+b"".join(parts[first].raw_bytes.splitlines(True)[:start-1]).decode()[-1600:]
    if prev in parts:
        chunk["check_seam"] = True
        return f"Kiểm lại nối C{prev} · nguồn\n"+parts[prev].raw_bytes.decode()[-1600:]
    return _previous(nd,profile,state,first)


def _direct_pack(nd,bd,profile,state,parts,chunk,*,master=None):
    text = _chunk_source(parts,chunk)
    if master is None:
        master = _authority(nd)
    watch = [] if master.get("schema_version")==2 else state["w4_watchlist"] if "w4_watchlist" in state else _watch(bd)
    numbers = chunk["chapters"]
    texts = None
    if master.get("schema_version")==2:
        texts = {n:text if chunk.get("lines") else parts[n].raw_bytes.decode() for n in numbers}
    terms = project(master["terms"],state.get("edition_id"),numbers,texts=texts)
    legacy = chunk.get("pack_mode") != "compact_v2"
    rows,_,_ = _window_glossary(terms,watch,text,compact=_compact_mode(chunk),legacy=legacy)
    rows.extend(_cast_lines(nd,master,state,numbers,text,parts,chunk.get("lines",[1])[0],profile,legacy=legacy,projected=terms))
    # Reader anchors are contextual guidance, never source line coordinates.
    for rec in scoped_notes(cm.read_negative_keep(nd.parent.parent, nd),state,chunk["chapters"]):
        ch, scope = rec["chapter_id"], rec["scope"]
        if scope == "batch" and ch is not None and ch not in state["active_chapters"]:
            continue
        if scope in {"line", "chapter"} and ch not in chunk["chapters"]:
            continue
        label = f"C{ch} · {rec['anchor_ref']}" if ch is not None else scope
        rows.append(f"- Ngoại lệ ở bản đọc, đối chiếu đúng cảnh "
                    f"({scope} · {label}) · {rec['source_exact']} · {rec['reason']}")
    style = _brief(nd,bd,state)
    if (nd/"DOMAIN_ERRORS_AND_LORE.md").exists():
        style += "\n\nKhi cảnh có bẫy hay quy ước riêng, mở đúng đoạn liên quan tại "+str(nd/"DOMAIN_ERRORS_AND_LORE.md")+" và đối chiếu cả trường hợp ngoại lệ."
    # Verification only: v1 chunks issued before feedback used the plain brief.
    sample = state.get("sample_guidance")
    if chunk.get("pack_mode") != "compact_v2" and sample and chunk.get("input_sha") != cm.sha256_bytes(
            cm.dump_json_bytes(dict(style=style, terms=rows, source=text))):
        style += "\n\n## Giọng đã chốt và đoạn mẫu\n"+sample
    return dict(style=style, terms=rows, source=text)


def cmd_w3_next(workspace,args):
    nd = cm.get_novel_dir(workspace,args.novel)
    bd = cm.get_batch_dir(workspace,args.novel,args.batch)
    with contextlib.nullcontext() if args.check_only else cm.novel_commit_lock(nd):
        profile = cm.load_novel_profile(workspace,nd)
        state = cm.load_batch_state(workspace,bd)
        source = cm.read_bytes_strict(bd/"SOURCE_CLEAN.txt")
        verified = state.get("w2_verified")
        if verified and verified.get("source_clean_sha")!=cm.sha256_bytes(source):
            raise cm.NWUError(cm.EXIT_CONFLICT,"W2_SOURCE_CHANGED","Verify the revised W2 source first")
        if cm.pinned_delivery(state) or state.get("w3_merged_sha") or cm.sha256_bytes(source)!=state.get("source_clean_sha") or (bd/"RAW0.txt").exists():
            raise cm.NWUError(cm.EXIT_CONFLICT,"CHECK_DIRECT_INPUT","Check source, delivery, merge and received RAW0")
        parts = cm.indexed_chapters(source,profile,"source")
        chunks = state.setdefault("w3_chunks",[])
        if any(c.get("is_subchunk") and not c.get("lines") for c in chunks):
            raise cm.NWUError(cm.EXIT_CONFLICT,"LEGACY_SPLIT","Compare the saved source slices and translations before continuing a legacy split chapter")
        active = state["active_chapters"]
        cid = cm.validate_identifier(args.chunk_id,"chunk-id")
        old = next((c for c in chunks if c["chunk_id"]==cid),None)
        if not old and any(c["chunk_id"].casefold()==cid.casefold() for c in chunks):
            raise cm.NWUError(cm.EXIT_CONFLICT,"CHUNK_ID_ALIAS",cid)
        if old and not args.reissue:
            raise cm.NWUError(cm.EXIT_CONFLICT,"EXISTING_CHUNK","Resume existing work or use --reissue",old)
        selected = cm.parse_chapter_selection(args.chapters)
        if not selected or selected != sorted(selected) or any(n not in active for n in selected):
            raise cm.NWUError(cm.EXIT_CONFLICT,"INVALID_SCOPE",args.chapters)
        if selected!=active[active.index(selected[0]):active.index(selected[-1])+1]:
            raise cm.NWUError(cm.EXIT_CONFLICT,"NONCONTIGUOUS_SCOPE",args.chapters)
        if args.direct or args.sample_guidance is not None:
            print("Deprecated: --direct and --sample-guidance are ignored. Direct covers the requested scope.", file=sys.stderr)
        chunk = dict(chapters=selected,chunk_id=cid,status="assigned",pack_mode="compact_v2")
        if args.lines:
            first,last = args.lines
            if len(selected)!=1 or not 1<=first<=last<=len(parts[selected[0]].raw_bytes.splitlines()):
                raise cm.NWUError(cm.EXIT_USAGE,"INVALID_LINES","Use one chapter and inclusive lines from its heading")
            chunk["lines"]=[first,last]
        for prev in chunks:
            if prev is old:
                if selected!=old["chapters"] or old.get("lines")!=chunk.get("lines"):
                    # Re-split only an unfilled assignment. Keep its old pack intact.
                    if (old.get("status") != "assigned" or not old.get("output_relpath")
                            or _chunk_path(bd, old["output_relpath"]).exists()
                            or not set(selected) <= set(old["chapters"])):
                        raise cm.NWUError(cm.EXIT_CONFLICT,"CHUNK_SCOPE_CHANGED",cid)
                    if old.get("lines") and (not chunk.get("lines") or first < old["lines"][0] or last > old["lines"][1]):
                        raise cm.NWUError(cm.EXIT_CONFLICT,"CHUNK_SCOPE_CHANGED",cid)
                continue
            if set(selected)&set(prev["chapters"]):
                if not chunk.get("lines") or not prev.get("lines") or not (last<prev["lines"][0] or first>prev["lines"][1]):
                    raise cm.NWUError(cm.EXIT_CONFLICT,"CHUNK_OVERLAP",prev["chunk_id"])
        inputs = _direct_pack(nd,bd,profile,state,parts,chunk)
        context = _context(parts,nd,bd,profile,state,chunk,getattr(args,"same_worker_prev",None),inputs["style"])
        if args.check_only:
            return dict(chapters=selected,characters=len(inputs["source"]),context=context)
        root = cm.assert_no_junction_escape(bd/"staging"/"w3_chunks",bd)
        prefix = root/("brief_"+cm.sha256_bytes(inputs["style"].encode())[:16]+".md")
        cm.assert_no_junction_escape(prefix,bd)
        if not prefix.exists():
            cm.atomic_write_bytes(prefix,inputs["style"].encode(),create_only=True)
        if cm.read_utf8_strict(prefix)!=inputs["style"]:
            raise cm.NWUError(cm.EXIT_CONFLICT,"BRIEF_CHANGED",str(prefix))
        folder = root/(cid+"_"+uuid.uuid4().hex[:10])
        folder.mkdir()
        file = folder/"input.md"
        next_num = selected[-1]+1
        following = parts[next_num].raw_bytes.decode()[:700] if next_num in parts else ""
        if chunk.get("lines"):
            following = b"".join(parts[selected[-1]].raw_bytes.splitlines(True)[last:]).decode()[:700] or following
        from workflow.helpers.terms import present
        recent = []
        for earlier in chunks:
            if earlier.get("status")!="validated" or earlier is old:
                continue
            if (earlier["chapters"][-1],earlier.get("lines",[0,0])[1]) >= (selected[0],chunk.get("lines",[0])[0]):
                continue
            for term in earlier.get("newterms",[]):
                if present(term["source"],inputs["source"]):
                    recent.append(f"C{earlier['chapters'][-1]} · {term['source']} → {term['target']} ({term['category']})")
        notes = "\n\n## Thuật ngữ tạm từ cảnh trước, kiểm nghĩa tại đây\n"+"\n".join(dict.fromkeys(recent)) if recent else ""
        content = "\n\n".join(["# Hướng dẫn chung\n../"+prefix.name, "## Đoạn nối, chỉ đọc\n"+context,
                             "## Thuật ngữ theo cảnh\n"+"\n".join(inputs["terms"])+notes,
                             "## Phần cần dịch\n"+inputs["source"],"## Sau đoạn, chỉ đọc\n"+following])
        pack_bytes = content.encode()
        cm.atomic_write_bytes(file,pack_bytes,create_only=True)
        read_parts = cm.read_parts(folder,pack_bytes,direct=True)
        chunk.update(output_relpath=(folder/"translation.txt").relative_to(bd).as_posix(),
                     input_sha=cm.sha256_bytes(cm.dump_json_bytes(inputs)),pack_sha=cm.sha256_bytes(pack_bytes),
                     prefix=prefix.relative_to(bd).as_posix())
        if old:
            chunks.remove(old)
        chunks.append(chunk)
        state["updated_at"] = cm.utc_now_iso()
        state.pop("w3_merged_sha",None)
        cm.atomic_write_json(bd/"BATCH_STATE.json",state)
        return dict(pack=str(file),read_parts=read_parts,size_bytes=len(pack_bytes),text_chars=len(content),prefix=str(prefix),output=str(bd/chunk["output_relpath"]),chapters=selected)


def cmd_w3_record(workspace,args):
    from workflow.helpers.integrity import validate_chunk
    return validate_chunk(workspace,args,record=True)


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
# ---------------------------------------------------------------------------

def cmd_preset_list(workspace: Path, _args: argparse.Namespace) -> dict[str, Any]:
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
        "count": len(presets),
        "presets": presets,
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

    mg_doc = live_glossary(cm.strict_json_loads(mg_bytes.decode("utf-8", errors="strict")))
    terms = [t for t in (mg_doc.get("terms") or []) if isinstance(t, dict)]
    nk_all = cm.read_negative_keep(workspace, novel_dir)
    nk_by_source: dict[str, list[dict[str, Any]]] = {}
    for nk in nk_all:
        sx = str(nk.get("source_exact") or "").strip()
        if sx:
            nk_by_source.setdefault(sx, []).append(nk)

    numbers = cm.parse_chapter_selection(args.chapters) if getattr(args,"chapters",None) else None
    profile = cm.load_novel_profile(workspace,novel_dir)
    bd = cm.get_batch_dir(workspace,novel_id,args.batch) if getattr(args,"batch",None) else None
    batch_edition = None
    if bd and (bd/"BATCH_STATE.json").is_file():
        batch_edition = cm.read_json_file(cm.assert_no_junction_escape(bd/"BATCH_STATE.json",bd)).get("edition_id")
    edition = getattr(args,"edition",None) or batch_edition or profile["primary_edition_id"]
    if edition not in {e["edition_id"] for e in profile["editions"]} or batch_edition and edition!=batch_edition:
        raise cm.NWUError(cm.EXIT_CONFLICT,"EDITION_MISMATCH",edition)
    args.edition=edition
    terms = project(terms, edition, numbers, include_deprecated=True)
    matches: list[dict[str, Any]] = []
    q_cf = query_norm.casefold()
    for term in terms:
        if scope_filter != "all" and (scope_filter=="global") != (term.get("scope","global")=="global" and not term.get("uses")):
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
            if not (q_cf == tid.casefold() or q_cf in tgt.casefold() or any(q_cf in r["target"].casefold() for r in term.get("uses",[])) or any(q_cf in v.casefold() for v in all_vars)):
                continue
        if text_blob is not None:
            if not any(v in text_blob for v in all_vars):
                continue
        linked_nk: list[dict[str, Any]] = []
        for v in all_vars:
            linked_nk.extend(nk_by_source.get(v, []))
        matches.append({"term": term, "negative_keep": linked_nk})

    matches.sort(key=lambda r: q_cf not in {v.casefold() for v in [r["term"]["canonical_id"],r["term"]["source"],*r["term"].get("source_variants",[])]})
    nk_path_q = novel_dir / "NEGATIVE_KEEP.jsonl"
    nk_sha_q = cm.sha256_file(nk_path_q) if nk_path_q.is_file() else ("0" * 64)
    sig_payload = {
        "novel_id": novel_id,
        "query": query_norm,"edition":edition,"chapters":numbers,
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
        "total_matches": len(matches),
        "returned_count": len(page),
        "offset": offset,
        "limit": limit,
        "truncated": truncated,
        "next_cursor": next_cursor,
        "results": page,
        **({"scenes":cm.scene_lookup(workspace,novel_dir,bd,args,[m["term"] for m in matches])} if bd or getattr(args,"history",False) else {}),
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


def compute_term_locus_delta(
    source_text: str,
    old_patterns: list[str],
    candidate_patterns: list[str],
    *,
    max_evidence: int = 50, starts=None,
) -> dict[str, Any]:
    """Exact position-set delta for root/alias/compound consolidation."""
    old_clean = [p for p in dict.fromkeys(str(x).strip() for x in old_patterns if str(x).strip())]
    cand_clean = [p for p in dict.fromkeys(str(x).strip() for x in candidate_patterns if str(x).strip())]
    if not old_clean or not cand_clean:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERNS", "Both old_patterns and candidate_patterns must be non-empty.")

    ch_re = re.compile(r"^\s*(?:第\s*(\d+)\s*[章回节]|Chapter\s+(\d+)|Chương\s+(\d+))", re.IGNORECASE)

    def _find_spans(patterns: list[str]) -> list[tuple[int, int, int, int, str, str]]:
        hits: list[tuple[int, int, int, int, str, str]] = []
        cur_ch = None
        for line_no, line in enumerate(source_text.splitlines(), 1):
            if starts:
                cur_ch = starts.get(line_no,cur_ch)
            m_ch = None if starts else ch_re.match(line)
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
    profile = cm.load_novel_profile(workspace, novel_dir)
    spans = cm.indexed_chapters(src_text.encode(),profile,"source")
    delta = compute_term_locus_delta(
        src_text,
        args.old_pattern,
        args.candidate_pattern,
        starts={sp.start_line:n for n,sp in spans.items()},
        max_evidence=int(getattr(args, "max_evidence", 50) or 50),
    )
    return {"status": "OK", "operation": "batch.term-locus-delta", "novel_id": novel_id, "batch_id": batch_id, **delta}


# ---------------------------------------------------------------------------
# Subcommands (WP4 Parity): clean-source, estimate, prefs, check-update-reminder
# ---------------------------------------------------------------------------

def _source_layout(text,profile):
    # Input spans are LF-normalized. Do not invent a paragraph at chapter joins.
    if profile.get("trailing_eol",True):
        if text and not text.endswith("\n"):
            text += "\n"
    else:
        text = text.rstrip("\n")
    return text.replace("\n","\r\n") if profile.get("source_eol") == "CRLF" else text


def _standalone_out(path, workspace):
    raw = Path(path).absolute()
    target = cm.check_input_path(path, workspace)
    reserved = {"novels","user_config","workflow","core","tools","presets","schemas","docs","tests","shared",
                ".git",".github",".claude",".agents",".opencode",".cursor",".codex",".idea",".vscode","_gemini_tasks"}
    for part in (raw, *raw.parents):
        if (part.name.endswith((" ", ".")) or (part.name.startswith(".") and part.name.casefold() in reserved)
                or part.is_symlink() or (part.exists() and getattr(part.lstat(), "st_file_attributes", 0) & 1024)):
            raise cm.NWUError(cm.EXIT_CONFLICT, "UNSAFE_OUTPUT", str(part))
    root = workspace.resolve()
    if target.exists() or (target.is_relative_to(root) and
                           target.relative_to(root).parts[0].casefold() in reserved):
        raise cm.NWUError(cm.EXIT_CONFLICT, "CLEAN_OUT_PROTECTED", str(target))
    return target


def _source_lines(sp):
    # Match the chapter parser's CR/LF line numbers even inside Unicode prose.
    return [line.rstrip("\r\n") for line in io.StringIO(sp.raw_bytes.decode("utf-8"), newline="")]


def _hygiene_removals(spans, profile):
    max_chars, dialogue_openers, extra_noise_res = cm.extract_zh_hygiene_config(profile)

    policy = profile.get("author_note_policy") or {}
    patterns = policy.get("separator_patterns") or [r"^(?:[（(]本章完[）)]|(?:PS|ps|P\.S\.)[:：]|作者有话说)"]
    keep_notes = [re.compile(p) for p in patterns if p.strip()] if policy.get("preserve_in_full_reader") else []

    line_chapter_freq: collections.Counter[str] = collections.Counter()
    if len(spans) >= 4:
        for sp in spans:
            sp_body = _source_lines(sp)[1:]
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

    def noise(s, zone):
        return cm.is_zh_hygiene_noise_line(s, max_chars=max_chars, dialogue_openers=dialogue_openers, extra_patterns=extra_noise_res)

    drops = {}
    for sp in spans:
        body = _source_lines(sp)[1:]
        indices = [i for i, ln in enumerate(body) if ln.strip()]
        boundary = set(indices[:3] + indices[-5:])
        for i in indices:
            text = body[i].strip()
            zone = "boundary" if i in boundary else "interior"
            if any(p.search(text) for p in keep_notes):
                if not re.fullmatch(r"[（(]?本章完[）)]?", text) or any(
                    other.strip() and (any(p.search(other.strip()) for p in keep_notes)
                                       or not noise(other.strip(), "boundary")) for other in body[i+1:]
                ):
                    continue
            if noise(text, zone):
                reason = "noise_pattern"
            elif zone == "boundary" and text in watermark_lines and len(text) <= max_chars and not text.startswith(dialogue_openers):
                reason = "watermark"
            else:
                continue
            line = sp.start_line + i + 1
            drops[line] = dict(chapter=sp.chapter_num, line=line, reason=reason, zone=zone, text=text)
    return drops


def cmd_clean_source(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    standalone = args.novel is None
    custom = getattr(args, "heading_regex", None)
    if standalone:
        if getattr(args, "edition", None) is not None or getattr(args, "allow_above_posted_only", False):
            raise cm.NWUError(cm.EXIT_USAGE, "NOVEL_REQUIRED", "Edition and posted-chapter filters require --novel.")
        novel_id = edition_id = None
        profile = dict(chapter_heading_regex=r"^第[0-9一二三四五六七八九十百千万零两]+章(?:[：:\s].*)?$",
                       author_note_policy=dict(preserve_in_full_reader=True))
        if custom is not None:
            if not custom.strip():
                raise cm.NWUError(cm.EXIT_USAGE, "EMPTY_HEADING_REGEX", "--heading-regex")
            try:
                re.compile(custom)
            except re.error as exc:
                raise cm.NWUError(cm.EXIT_USAGE,"REGEX_COMPILE_FAIL",str(exc)) from exc
            profile["chapter_heading_regex"] = custom
    else:
        if custom is not None:
            raise cm.NWUError(cm.EXIT_USAGE,"STANDALONE_ONLY","With --novel use the project rules.")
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
        raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "NO_CHAPTERS_DETECTED", "No matching headings." + (" Try --heading-regex." if standalone else ""))

    cm_rows = [] if standalone else cm.read_chapter_map(novel_dir)
    posted_set = {
        int(r["canonical_chapter"])
        for r in cm_rows
        if r["edition_id"].casefold() == edition_id.casefold() and cm.already_posted(r)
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
    drops = _hygiene_removals(spans, profile)
    cleaned_chapters: list[str] = []
    removed_items = list(drops.values())
    preserved_2in1: list[int] = []
    retention_violations: list[dict[str, Any]] = []
    seen_chapter_shas: dict[str, int] = {}
    seen_bigrams: list[tuple[int, int, set[str]]] = []
    duplicate_chapters: list[tuple[int, int]] = []
    near_duplicate_chapters: list[tuple[int, int, float]] = []

    for sp in spans:
        lines = _source_lines(sp)
        heading = lines[0]
        if any(mk in heading for mk in cm.ZH_TWO_IN_ONE_MARKERS):
            preserved_2in1.append(sp.chapter_num)
        body_lines = lines[1:]
        orig_body_chars = sum(len(ln.strip()) for ln in body_lines)
        kept_body = []
        non_whitelist_removed_chars = 0
        for pos, ln in enumerate(body_lines, sp.start_line + 1):
            drop = drops.get(pos)
            if drop and drop["reason"] == "watermark":
                non_whitelist_removed_chars += len(drop["text"])
            kept_body.append(None if drop else ln)

        # Collapse only blank runs joined by a removal. Adjacent removals share a run.
        clean_lines = []
        blanks = []
        gaps = [0]
        for line in [*kept_body, "END"]:
            if line is None:
                gaps.append(0)
            elif not line.strip():
                blanks.append(line)
                gaps[-1] += 1
            else:
                if sum(n > 0 for n in gaps) > 1:
                    policy = profile.get("blank_line_policy","preserve")
                    size = max(gaps) if policy=="preserve" else int(policy=="single_blank_between_paragraphs")
                    blanks = blanks[:size]
                clean_lines.extend(blanks)
                clean_lines.append(line)
                blanks, gaps = [], [0]
        kept_body = clean_lines[:-1]
        drop_ratio = (non_whitelist_removed_chars / orig_body_chars) if orig_body_chars > 0 else 0.0
        if non_whitelist_removed_chars:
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
        if orig_body_chars and not body_str.strip():
            raise cm.NWUError(cm.EXIT_CONFLICT,"EMPTY_AFTER_CLEAN",f"C{sp.chapter_num}")
        cleaned_chapters.append("\n".join([heading, *kept_body]) + ("\n" if sp.raw_bytes.endswith((b"\n",b"\r")) else ""))

    if standalone:
        original = utf8_raw.decode("utf-8")
        lines = io.StringIO(original, newline="").readlines()
        preamble = "".join(lines[:spans[0].start_line-1])
        out_text = "".join(line for i,line in enumerate(lines,1) if i not in drops)
        if not original.endswith(("\r","\n")):
            out_text = out_text.removesuffix("\r\n") if out_text.endswith("\r\n") else out_text.removesuffix("\n").removesuffix("\r")
    else:
        out_text = _source_layout("".join(cleaned_chapters),profile)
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
    if standalone:
        plan_payload.update(mode="standalone", heading_regex=profile["chapter_heading_regex"])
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
        "removals_to_check": retention_violations,
        "removed_preview_truncated": len(removed_items) > preview_cap,
        "preserved_two_in_one_chapters": preserved_2in1,
        "duplicate_chapters": duplicate_chapters,
        "near_duplicate_chapters": near_duplicate_chapters,
    }
    if standalone:
        result.update(novel_id=None, preserved_preamble_bytes=len(preamble.encode()), heading_regex=profile["chapter_heading_regex"])
    if retention_violations:
        flagged = {r["chapter"] for r in retention_violations}
        result["watermarks_to_check"] = [r for r in removed_items if r["reason"] == "watermark" and r["chapter"] in flagged]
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
        if standalone:
            if not removed_items:
                return dict(result, status="NOOP")
            if not args.out:
                raise cm.NWUError(cm.EXIT_USAGE,"OUT_REQUIRED","--out is required with --apply")
            path = _standalone_out(args.out, workspace)
            digest = cm.atomic_write_bytes(path, out_bytes, create_only=True)
            return dict(result, out_path=str(path), sha256=digest)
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
            "direct": {"est_total_tokens": est_src_tokens * 2 + est_dst_tokens * 2},
        },
        "recommendation": "Use 20-30 chapter batches for metered API keys." if est_src_tokens > 40000 else "Single batch fits cleanly.",
    }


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
    sp.add_argument("--publish-format", default="hako_txt", choices=["hako_txt", "plain_txt", "markdown", "epub", "custom"])
    sp.add_argument("--reader-format", default="txt", choices=["txt", "markdown", "epub"])
    sp.add_argument("--source-input-format", default="txt", choices=["txt", "epub", "docx", "md", "pdf", "other"])
    sp.add_argument("--pin-primary-source", action="store_true", help="Opt-in: pin primary source authority from --primary-source-file with SHA-256 provenance")
    sp.add_argument("--primary-source-file", default=None, help="Real primary source file path paired with --pin-primary-source")
    sp.add_argument("--check-only", action="store_true")
    sp.add_argument("--register-local", action="store_true")

    sp = sub.add_parser("parse-range")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--expr", required=True)

    sp = sub.add_parser("probe-source")
    sp.add_argument("--full", action="store_true", help="Include all probe lists and boundary samples")
    sp.add_argument("--summary",action="store_true",help="Short preview of large chapter lists")
    sp.add_argument("--chapters",help="Check exact requested IDs without creating a batch")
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
    sp = sub.add_parser("recover", help="After checking original write authority, recover the named pending transaction")
    cm.add_global_flags(sp,suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--intent", required=True, help="Journal filename or exact relative path shown by WAL_PENDING")
    for name in ("resume", "close"):
        sp = sub.add_parser(name)
        cm.add_global_flags(sp, suppress_defaults=True)
        sp.add_argument("--novel", required=True)
        sp.add_argument("--batch", required=(name == "close"))
        if name == "resume":
            sp.add_argument("--verbose", action="store_true", help="Include full W3 chunk details in JSON")
        if name=="close":
            sp.add_argument("--completed",choices=("preparation","draft","reader"),default="reader")
            sp.add_argument("--keep-staging",action="store_true",help="Keep regenerable staging artifacts after closing")

    sp = sub.add_parser("check-source")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--source", required=True)
    sp.add_argument("--source-encoding", default=None)
    sp.add_argument("--build-map", action="store_true")
    sp.add_argument("--title-only", help="Confirmed empty headings, e.g. 3,7")
    sp.add_argument("--exclude-chapters", default=None, help="Chapter selection to exclude from active batch (requires --reason)")
    sp.add_argument("--reason", default=None, help="Explicit CEO/user reason paired with --exclude-chapters")

    sp = sub.add_parser("pending-terms")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--source-clean")
    sp.add_argument("--out", required=True)

    sp = sub.add_parser("slice-window")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--chapters", required=True)
    sp.add_argument("--mode", required=True, choices=["w2-source", "w4-semantic", "w4-native", "w4-verify"],help="w4-native: target text only, ordered by chapter")
    sp.add_argument("--out-dir", required=True)
    sp.add_argument("--radar")
    sp.add_argument("--lines",help="Physical draft line(s) for w4-verify")
    sp.add_argument("--draft-sha",help="SHA from the original w4-native window")
    sp.add_argument("--debug-json",action="store_true",help="Also export the complete window.json")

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

    sp = sub.add_parser("migrate-novel")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", default=None)
    sp.add_argument("--patch-file", help="Reviewed one-novel migration JSON")
    sp.add_argument("--clean-config", action="store_true", help="Remove retired lane/adapter config keys for this scope (independent of Master v2)")
    sp.add_argument("--include-user-prefs", action="store_true", help="With --clean-config, also clean user_config/USER_PREFERENCES.json (global and selected novel_prefs)")
    action = sp.add_mutually_exclusive_group(required=True)
    action.add_argument("--dry-run", action="store_true")
    action.add_argument("--apply", action="store_true")

    sp = sub.add_parser("reduce-staging")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--stage", required=True, choices=["w2", "w2-qa", "w4", "w4-qa"])
    sp.add_argument("--proposal",action="append",default=[],help="Original W2 proposals for w2-qa (repeatable)")
    sp.add_argument("--inputs", nargs="+", required=True)
    sp.add_argument("--emit-2b-packs",action="store_true",help="Group W2 research by root, referencing rows in the output JSONL")
    sp.add_argument("--out", default=None, help="New directory for w2-qa, otherwise JSON Lines (.jsonl)")
    sp.add_argument("--check-only",action="store_true")

    for name in ("w3-next","w3-record"):
        sp = sub.add_parser(name)
        cm.add_global_flags(sp,suppress_defaults=True)
        sp.add_argument("--novel",required=True)
        sp.add_argument("--batch",required=True)
        sp.add_argument("--chunk-id",required=True)
        if name=="w3-next":
            sp.add_argument("--chapters",required=True)
            sp.add_argument("--lines",type=int,nargs=2,help="Inclusive line range within one chapter")
            sp.add_argument("--sample-guidance",help=argparse.SUPPRESS)
            sp.add_argument("--direct",action="store_true",help=argparse.SUPPRESS)
            sp.add_argument("--check-only",action="store_true")
            sp.add_argument("--reissue",action="store_true")
            sp.add_argument("--same-worker-prev",metavar="CHUNK_ID",help="Same live worker, contiguous assigned predecessor only")
        else:
            sp.add_argument("--output")
            sp.add_argument("--newterms")

    sp = sub.add_parser("scan-adoption-inputs")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--paths", nargs="+", required=True)

    sp = sub.add_parser("preset-list")
    cm.add_global_flags(sp, suppress_defaults=True)

    sp = sub.add_parser("glossary-query")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--query", default=None)
    sp.add_argument("--category", default=None)
    sp.add_argument("--batch", help="Include actual passages for --query")
    sp.add_argument("--history",action="store_true",help="Read explicitly mapped past passages with --chapters and --query")
    sp.add_argument("--draft", action="store_true")
    sp.add_argument("--offset", type=int, default=0)
    sp.add_argument("--text-file", default=None)
    sp.add_argument("--expected-authority-sha", default=None)
    sp.add_argument("--edition")
    sp.add_argument("--chapters")
    sp.add_argument("--scope", default="all", choices=["all", "global", "contextual"])
    sp.add_argument("--limit", type=int, default=50)
    sp.add_argument("--cursor", default=None)

    sp = sub.add_parser("clean-source")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel")
    sp.add_argument("--heading-regex")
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

    for name in ("begin-w4", "build-review-pkg", "render-report", "accept-w4"):
        sp = sub.add_parser(name)
        cm.add_global_flags(sp, suppress_defaults=True)
        sp.add_argument("--novel", required=True)
        sp.add_argument("--batch", required=True)
        if name == "begin-w4":
            sp.add_argument("--reopen", action="store_true")
            sp.add_argument("--chapters")
        elif name == "render-report":
            sp.add_argument("--report-notes",help="JSON for final human report only. Omit both options to list keys.")
            sp.add_argument("--out-dir",help="Fresh folder in staging, outside review packets")
        elif name == "build-review-pkg":
            sp.add_argument("--delta-from",help="Latest complete Full or Delta candidate SHA (not partial/debug)")
            sp.add_argument("--debug-json",action="store_true",help="Also export independent.json")
            sp.add_argument("--full-scenes",action="store_true",help="Keep full text even for long chapters with sparse edits")
            sp.add_argument("--chapters", help="Review subset only. Cover all changed/KEEP chapters across initial packets.")
            sp.add_argument("--keep", help="KEEP JSON: chapter_id, line, text. Delta carries prior KEEP. Supply only new or intentionally reopened lines.")
            sp.add_argument("--out-dir", required=True, help="New folder inside batch staging")
        else:
            sp.add_argument("--reason", help="Ignored (legacy). Approval requires the draft SHA.")
            sp.add_argument("--accept", required=True, help="SHA of the draft the user actually accepted after review")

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
        "parse-range": lambda: cmd_parse_range(args),
        "probe-source": lambda: cmd_probe_source(workspace, args),
        "convert-source": lambda: cmd_convert_source(workspace, args),
        "split-source": lambda: cmd_split_source(workspace, args),
        "start": lambda: cmd_start(workspace, args),
        "recover": lambda: cmd_recover(workspace,args),
        "resume": lambda: cmd_resume(workspace, args),
        "close": lambda: cmd_close(workspace, args),
        "check-source": lambda: cmd_check_source(workspace, args),
        "pending-terms": lambda: cmd_pending_terms(workspace, args),
        "slice-window": lambda: cmd_slice_window(workspace, args),
        "reduce-staging": lambda: cmd_reduce_staging(workspace, args),
        "migrate-novel": lambda: cmd_migrate_novel(workspace,args),
        "w3-next": lambda: cmd_w3_next(workspace, args),
        "w3-record": lambda: cmd_w3_record(workspace, args),
        "glossary-query": lambda: cmd_glossary_query(workspace, args),
        "clean-source": lambda: cmd_clean_source(workspace, args),
        "estimate": lambda: cmd_estimate(workspace, args),
        **{name: lambda: review.run(workspace, args) for name in ("begin-w4","build-review-pkg","render-report","accept-w4")},
        "term-locus-delta": lambda: cmd_term_locus_delta(workspace, args),
        "scan-adoption-inputs": lambda: cmd_scan_adoption_inputs(workspace, args),
        "preset-list": lambda: cmd_preset_list(workspace, args),
    }
    is_readonly_probe = (args.subcommand=="migrate-novel" and args.dry_run) or args.subcommand in {"resume", "probe-source", "scan-adoption-inputs", "preset-list", "estimate", "glossary-query", "term-locus-delta", "parse-range"} or (
        args.subcommand == "init-novel" and bool(getattr(args, "check_only", False))
    ) or (
        args.subcommand == "clean-source" and not bool(getattr(args, "apply", False))
    ) or (
        args.subcommand == "reduce-staging" and bool(getattr(args, "check_only", False))
    ) or (
        args.subcommand in {"split-source","w3-next"} and bool(getattr(args, "check_only", False))
    )
    if is_readonly_probe:
        if cm.upgrade_journal_path(workspace).exists():
            raise cm.NWUError(
                cm.EXIT_LOCK_BUSY,
                "UPGRADE_RECOVERY_PENDING",
                "Incomplete upgrade swap journal detected; run 'integrity.py upgrade-recover' before normal helpers.",
            )
        res = handlers[args.subcommand]()
        if cm.upgrade_journal_path(workspace).exists():
            raise cm.NWUError(
                cm.EXIT_LOCK_BUSY,
                "UPGRADE_RECOVERY_PENDING",
                "upgrade swap journal appeared during read-only probe; retry after upgrade completes or recovers.",
            )
        return res, as_json
    with cm.helper_system_lease(workspace, f"batch.{args.subcommand}"):
        return handlers[args.subcommand](), as_json


def main(argv: list[str] | None = None) -> int:
    return cm.run_cli_main(_dispatch, argv)


if __name__ == "__main__":
    sys.exit(main())
