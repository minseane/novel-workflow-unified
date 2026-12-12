"""NWU Helper 5: radar.py — Deterministic Layer-1 W4 Radar & Layer-3 Candidate Sweeper.

100% Python 3 stdlib, Windows UTF-8 explicit I/O, novel-agnostic.
Implements subcommands from workflow/helpers/CLI_INTERFACE.md:
  scan, sweep-family
"""

from __future__ import annotations

import argparse
from collections import Counter
import difflib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from workflow.helpers import _common as cm  # noqa: E402
from workflow.tests import validate_schemas as vs  # noqa: E402


# ---------------------------------------------------------------------------
# Compiled Deterministic Pattern Constants
# ---------------------------------------------------------------------------

_CJK_SPAN_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")
_LATIN_OR_VI_RE = re.compile(
    r"[A-Za-zàáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ"
    r"ÀÁẠẢÃÂẦẤẬẨẪĂẰẮẶẲẴÈÉẸẺẼÊỀẾỆỂỄÌÍỊỈĨÒÓỌỎÕÔỒỐỘỔỖƠỜỚỢỞỠÙÚỤỦŨƯỪỨỰỬỮỲÝỴỶỸĐ]"
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…。！？])(?:[\"”’」』）】\]]*)(?:\s+|(?<=[\u3002\uff01\uff1f…]))")

_BROKEN_PLACEHOLDER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("double_open_bracket", re.compile(r"\[\[")),
    ("double_close_bracket", re.compile(r"\]\]")),
    ("double_open_brace", re.compile(r"\{\{")),
    ("double_close_brace", re.compile(r"\}\}")),
    ("triple_lt", re.compile(r"<<<")),
    ("triple_gt", re.compile(r">>>")),
    ("html_tag", re.compile(r"</?(?:br|p|div|span|b|i|em|strong|font|a|table|tr|td|th|ul|ol|li|hr|img|script|style)\b[^>]*>", re.IGNORECASE)),
    ("html_entity", re.compile(r"&(?:nbsp|lt|gt|amp|quot|apos|#\d+|#x[0-9a-fA-F]+);", re.IGNORECASE)),
    ("replacement_char", re.compile(r"\ufffd")),
    ("fullwidth_cjk_punct", re.compile(r"[\uff1f\uff01]")),
    ("empty_parens_artifact", re.compile(r"(?:(?<!\w)\(\s*\)|\uff08\s*\uff09)")),
)

_ARABIC_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])(\d+(?:[.,]\d+)?)(?![A-Za-z0-9_])")
_CN_NUM_SEQ_RE = re.compile(r"[零〇一二两兩三四五六七八九十百千万萬]+")

_VI_SINGLE_DIGIT_WORDS: dict[str, tuple[str, ...]] = {
    "0": ("không",),
    "1": ("một", "mốt", "nhất"),
    "2": ("hai", "nhị"),
    "3": ("ba", "tam"),
    "4": ("bốn", "tư", "tứ"),
    "5": ("năm", "lăm", "ngũ"),
    "6": ("sáu", "lục"),
    "7": ("bảy", "thất"),
    "8": ("tám", "bát"),
    "9": ("chín", "cửu"),
}

_FOREIGN_SCRIPT_RES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("japanese_kana", re.compile(r"[\u3040-\u309f\u30a0-\u30ff]+")),
    ("korean_hangul", re.compile(r"[\uac00-\ud7af\u1100-\u11ff]+")),
    ("cyrillic", re.compile(r"[\u0400-\u04ff]+")),
    ("greek", re.compile(r"[\u0370-\u03ff]+")),
)

_WORD_TOKEN_RE = re.compile(r"[A-Za-z0-9_\u00c0-\u024f\u1e00-\u1eff]+")
_ROMAN_NUMERAL_RE = re.compile(
    r"\A(?:M{0,4}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3}))\Z"
)
_FOREIGN_ASCII_LETTERS_RE = re.compile(r"[fjwz]", re.IGNORECASE)
_DOUBLE_CONSONANT_RE = re.compile(r"([bcdfghjklmnpqrstvwxz])\1", re.IGNORECASE)
_FOREIGN_CLUSTER_RE = re.compile(
    r"(?:sh|st|sp|sk|sl|sm|sn|sw|pr|pl|br|bl|cr|cl|dr|fr|fl|gr|gl|tw|ck|ct|ft|"
    r"ld|lf|lk|lm|ln|lp|lt|mb|mp|nc|nd|nk|ns|nt|nx|ps|pt|rd|rk|rm|rn|rt|xt|wr|kn)",
    re.IGNORECASE,
)
_ASCII_VOWEL_GROUP_RE = re.compile(r"[aeiouy]+", re.IGNORECASE)
_PREFIX_ATTACHED_CN_CHAPTER_RE = re.compile(r".+\S.*第\s*[0-9一二三四五六七八九十百千万萬零〇两兩]+\s*章")
_SECTION_MARKER_RE = re.compile(r"^\s*第\s*[0-9一二三四五六七八九十百千万萬零〇两兩]+\s*节")


# ---------------------------------------------------------------------------
# Text Reading, Chapter Parsing (Allowing U+FFFD Scan) & Context Helpers
# ---------------------------------------------------------------------------

def _read_utf8_allow_fffd(path: Path, label: str) -> tuple[bytes, str]:
    """Read UTF-8 strictly on byte decoding, failing closed (exit 6) on missing/empty/bad UTF-8."""
    raw = cm.read_bytes_strict(path)
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise cm.NWUError(cm.EXIT_IO, "UTF8_DECODE_ERROR", f"Invalid UTF-8 in {label} ({path}): {exc}") from exc
    if not text.strip():
        raise cm.NWUError(cm.EXIT_IO, "EMPTY_INPUT_FILE", f"{label} is empty or whitespace-only: {path}")
    return raw, text


def _parse_chapters_for_radar(
    raw_bytes: bytes,
    profile: dict[str, Any],
    mode: str,
) -> list[cm.ChapterSlice]:
    """Mirror _common.parse_chapters_from_bytes while allowing literal U+FFFD to be scanned as a candidate."""
    try:
        raw_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise cm.NWUError(cm.EXIT_IO, "UTF8_DECODE_ERROR", f"Invalid UTF-8 chapter bytes: {exc}") from exc

    heading_rx = re.compile(profile.get("chapter_heading_regex", r"^第[0-9一二三四五六七八九十百千万零两]+章(?:\s+.*)?$"))
    false_guards = [re.compile(g["pattern"]) for g in profile.get("false_heading_guards", [])]
    hako_prefix = profile.get("reader_prefix_rule", {}).get("hako_prefix", "*** ")

    byte_lines = raw_bytes.splitlines(keepends=True)
    headings: list[tuple[int, int, int, str]] = []
    offset = 0

    for idx, bline in enumerate(byte_lines):
        line_text = bline.decode("utf-8").rstrip("\r\n")
        is_false = any(g.search(line_text) for g in false_guards)
        matched = False
        if not is_false:
            if mode == "source":
                matched = heading_rx.search(line_text) is not None
            elif mode == "reader":
                stripped = cm._strip_hako_prefix(line_text, hako_prefix)
                matched = (cm.VI_CHAPTER_HEADING_RE.match(stripped) is not None) or (heading_rx.search(stripped) is not None)
            else:
                stripped = cm._strip_hako_prefix(line_text, hako_prefix)
                matched = (cm.VI_CHAPTER_HEADING_RE.match(stripped) is not None) or (heading_rx.search(stripped) is not None)

        if matched:
            ch_num = cm._extract_chapter_number(line_text, profile, mode)
            if ch_num is not None:
                headings.append((idx, offset, ch_num, line_text))
        offset += len(bline)

    slices: list[cm.ChapterSlice] = []
    total_lines = len(byte_lines)
    total_bytes = len(raw_bytes)
    for i, (line_idx, start_byte, ch_num, heading_line) in enumerate(headings):
        if i + 1 < len(headings):
            next_line_idx, end_byte, _, _ = headings[i + 1]
            end_line = next_line_idx
        else:
            end_byte = total_bytes
            end_line = total_lines

        chunk_bytes = raw_bytes[start_byte:end_byte]
        chunk_text = chunk_bytes.decode("utf-8")
        split_first = chunk_text.splitlines()
        body_text = "\n".join(split_first[1:]) if len(split_first) > 1 else ""
        slices.append(
            cm.ChapterSlice(
                chapter_num=ch_num,
                heading_line=heading_line,
                start_byte=start_byte,
                end_byte=end_byte,
                start_line=line_idx + 1,
                end_line=end_line,
                raw_bytes=chunk_bytes,
                sha256=cm.sha256_bytes(chunk_bytes),
                body_text=body_text,
            )
        )
    return slices


def _split_sentences(text: str) -> list[str]:
    """Split text into trimmed non-empty sentences (supports both Vietnamese and CJK)."""
    sentences: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = _SENTENCE_SPLIT_RE.split(line)
        for part in parts:
            s = part.strip()
            if s:
                sentences.append(s)
    return sentences


def _extract_context_sentences(text: str, needle: str | None = None, target_line_idx: int | None = None) -> list[str]:
    """Extract 2-3 context sentences centered on target line index first, falling back to needle."""
    raw_lines = text.splitlines()
    sentences: list[str] = []
    line_to_sent_indices: dict[int, list[int]] = {}
    for l_idx, raw_line in enumerate(raw_lines):
        line = raw_line.strip()
        if not line:
            continue
        parts = _SENTENCE_SPLIT_RE.split(line)
        for part in parts:
            s = part.strip()
            if s:
                line_to_sent_indices.setdefault(l_idx, []).append(len(sentences))
                sentences.append(s)

    if not sentences:
        return []
    if len(sentences) <= 3:
        return sentences

    hit_idx: int | None = None
    if target_line_idx is not None:
        line_sents = line_to_sent_indices.get(target_line_idx)
        if line_sents:
            if needle:
                needle_cf = needle.casefold()
                for si in line_sents:
                    if needle in sentences[si] or needle_cf in sentences[si].casefold():
                        hit_idx = si
                        break
            if hit_idx is None:
                hit_idx = line_sents[0]

    if hit_idx is None and needle:
        needle_cf = needle.casefold()
        for i, sent in enumerate(sentences):
            if needle in sent or needle_cf in sent.casefold():
                hit_idx = i
                break

    if hit_idx is None and target_line_idx is not None and 0 <= target_line_idx < len(raw_lines):
        line_stripped = raw_lines[target_line_idx].strip()
        if line_stripped:
            probe = line_stripped[:40].casefold()
            for i, sent in enumerate(sentences):
                if probe in sent.casefold() or sent[:30].casefold() in line_stripped.casefold():
                    hit_idx = i
                    break

    if hit_idx is None:
        return sentences[:3]

    start = max(0, hit_idx - 1)
    end = min(len(sentences), start + 3)
    start = max(0, end - 3)
    return sentences[start:end]


def _build_global_nonempty_map(full_text: str) -> dict[int, int]:
    """Map 1-based absolute line number -> file-global 1-based non-empty line index (strict ASCII CR/LF split)."""
    mapping: dict[int, int] = {}
    ne_counter = 0
    for idx1, raw_b in enumerate(full_text.encode("utf-8").splitlines(keepends=False), 1):
        if raw_b.decode("utf-8").strip():
            ne_counter += 1
            mapping[idx1] = ne_counter
    return mapping


def _chapter_lines_with_coords(
    sl: cm.ChapterSlice,
    global_ne_map: dict[int, int] | None = None,
) -> list[dict[str, Any]]:
    """Return per-line metadata inside a ChapterSlice (strict ASCII CR/LF split matching parse_chapters_from_bytes)."""
    lines = [b.decode("utf-8") for b in sl.raw_bytes.splitlines(keepends=False)]
    result: list[dict[str, Any]] = []
    ne_idx = 0
    for offset, text in enumerate(lines):
        abs_line = sl.start_line + offset
        if text.strip():
            if global_ne_map is not None:
                cur_ne: int | None = global_ne_map.get(abs_line)
            else:
                ne_idx += 1
                cur_ne = ne_idx
        else:
            cur_ne = None
        result.append(
            {
                "rel_idx": offset,
                "abs_line": abs_line,
                "nonempty_idx": cur_ne,
                "is_heading": offset == 0,
                "text": text,
            }
        )
    return result


def _format_anchor(coord_mode: str, abs_line: int, nonempty_idx: int | None, quote_text: str) -> str:
    if coord_mode == "absolute_line":
        return f"L{abs_line}"
    if coord_mode == "nonempty_index":
        idx_val = nonempty_idx if nonempty_idx is not None else 0
        return f"P{idx_val}"
    # anchor_quote
    snippet = quote_text.strip()
    if len(snippet) > 80:
        snippet = snippet[:77] + "..."
    return snippet or f"L{abs_line}"


def _body_paragraphs(
    sl: cm.ChapterSlice,
    global_ne_map: dict[int, int] | None = None,
) -> list[dict[str, Any]]:
    """Extract non-empty body paragraphs (excluding chapter heading line) with coordinates."""
    paras: list[dict[str, Any]] = []
    for entry in _chapter_lines_with_coords(sl, global_ne_map):
        if entry["is_heading"]:
            continue
        stripped = entry["text"].strip()
        if stripped:
            paras.append(
                {
                    "para_idx": len(paras) + 1,
                    "rel_idx": entry["rel_idx"],
                    "abs_line": entry["abs_line"],
                    "nonempty_idx": entry["nonempty_idx"],
                    "text": stripped,
                }
            )
    return paras


def _is_protected(
    protected_spans: list[str],
    line_text: str,
    token: str | None = None,
    match_span: tuple[int, int] | None = None,
) -> bool:
    for span in protected_spans:
        if not span or span not in line_text:
            continue
        if match_span is not None:
            m_start, m_end = match_span
            pos = 0
            while True:
                idx = line_text.find(span, pos)
                if idx < 0:
                    break
                if idx <= m_start and m_end <= idx + len(span):
                    return True
                pos = idx + 1
            continue
        if token is not None:
            if token in span or token.casefold() in span.casefold():
                return True
        else:
            return True
    return False


def _is_stray_ascii_token(tok: str) -> str | None:
    """Return a non-None reason if an ASCII-only token is likely an alien/foreign stray in Vietnamese prose."""
    if len(tok) < 2:
        return None
    if "_" in tok:
        return "snake_case_token"
    has_alpha = any(c.isalpha() for c in tok)
    has_digit = any(c.isdigit() for c in tok)
    if has_alpha and has_digit:
        return "mixed_alphanumeric"
    if not has_alpha:
        return None
    # Roman numerals (e.g. I, II, III, IV, IX, XII) are valid punctuation/numbering
    if tok.isupper() and _ROMAN_NUMERAL_RE.match(tok):
        return None
    # ALL-CAPS acronyms (HP, MP, NPC, SYSTEM, BOSS, etc.)
    if tok.isupper() and len(tok) >= 2:
        return "all_caps_acronym"
    # camelCase (internal uppercase after lowercase)
    if any(c.isupper() for c in tok[1:]) and any(c.islower() for c in tok):
        return "camel_case_token"
    low = tok.lower()
    if _FOREIGN_ASCII_LETTERS_RE.search(low):
        return "non_vietnamese_letter"
    if _DOUBLE_CONSONANT_RE.search(low):
        return "double_consonant"
    if _FOREIGN_CLUSTER_RE.search(low):
        return "non_vietnamese_cluster"
    # Vietnamese syllables never end in b, d, f, j, k, l, q, r, s, v, w, x, z, or bare g/h
    last = low[-1]
    if last in "bdfjklqrsvwxz":
        return "non_vietnamese_coda"
    if last == "g" and not low.endswith("ng"):
        return "non_vietnamese_coda"
    if last == "h" and not (low.endswith("ch") or low.endswith("nh")):
        return "non_vietnamese_coda"
    # Multi-syllabic ASCII word (2+ vowel groups separated by consonant; account for 'qu' onset)
    probe = low[2:] if low.startswith("qu") and len(low) > 2 else low
    if len(_ASCII_VOWEL_GROUP_RE.findall(probe)) >= 2:
        return "multisyllabic_ascii_word"
    return None


def _extract_source_cn_numeric_values(src_text: str) -> set[str]:
    """Convert Chinese numerals in SOURCE prose text (colloquial_shorthand=True: 三百五->350, 两千五->2500, 一万五->15000)."""
    vals: set[str] = set()
    for m in _CN_NUM_SEQ_RE.finditer(src_text):
        val = cm.chinese_numeral_to_int(m.group(0), colloquial_shorthand=True)
        if val is not None:
            vals.add(str(val))
    return vals


# ---------------------------------------------------------------------------
# Subcommand 1: scan
# ---------------------------------------------------------------------------

def cmd_scan(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id)
    staging_dir = batch_dir / "staging"

    source_clean_path = batch_dir / "SOURCE_CLEAN.txt"
    raw0_path = batch_dir / "RAW0.txt"
    reader_path = batch_dir / "Reader_CURRENT.txt"
    batch_glossary_path = batch_dir / "BATCH_GLOSSARY.json"
    negative_keep_path = novel_dir / "NEGATIVE_KEEP.jsonl"

    input_paths = [
        novel_dir / "NOVEL_PROFILE.json",
        batch_dir / "BATCH_STATE.json",
        source_clean_path,
        reader_path,
    ]
    if raw0_path.exists():
        input_paths.append(raw0_path)
    if batch_glossary_path.exists():
        input_paths.append(batch_glossary_path)
    if negative_keep_path.exists():
        input_paths.append(negative_keep_path)

    out_path = cm.check_output_path(
        args.out,
        staging_dir,
        workspace,
        novel_id=novel_id,
        input_paths=input_paths,
    )

    profile = cm.load_novel_profile(workspace, novel_dir)
    bs_doc = cm.load_batch_state(workspace, batch_dir)
    coord_mode: str = profile["coord_mode"]

    # Fail closed (exit 6) on missing/unreadable/empty SOURCE_CLEAN or Reader_CURRENT
    src_bytes, src_text = _read_utf8_allow_fffd(source_clean_path, "SOURCE_CLEAN.txt")
    rdr_bytes, rdr_text = _read_utf8_allow_fffd(reader_path, "Reader_CURRENT.txt")

    raw0_bytes: bytes | None = None
    raw0_text: str | None = None
    if raw0_path.is_file():
        raw0_bytes, raw0_text = _read_utf8_allow_fffd(raw0_path, "RAW0.txt")

    # Optional BATCH_GLOSSARY.json
    glossary_terms: list[dict[str, Any]] = []
    if batch_glossary_path.is_file():
        bg_doc = cm.read_json_file(batch_glossary_path, exit_on_bad_json=cm.EXIT_USAGE)
        bg_schema = vs.load_schema(cm.schemas_dir(workspace), "BATCH_GLOSSARY.schema.json")
        bg_errs = vs.validate_json_schema(bg_doc, bg_schema) + vs.validate_batch_glossary_invariants(bg_doc)
        if bg_errs:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "INVALID_BATCH_GLOSSARY",
                f"BATCH_GLOSSARY.json invalid: {bg_errs[0]}",
                {"errors": bg_errs},
            )
        glossary_terms = list(bg_doc.get("terms", []))

    # Optional approved MASTER_GLOSSARY.json (chapter-grounded & exact-case allowlist supplement for strays)
    master_glossary_path = novel_dir / "MASTER_GLOSSARY.json"
    approved_master_ascii_entries: list[tuple[list[str], str, list[str], re.Pattern[str] | None]] = []
    if master_glossary_path.is_file():
        try:
            mg_doc = cm.read_json_file(master_glossary_path, exit_on_bad_json=cm.EXIT_USAGE)
        except cm.NWUError:
            mg_doc = None
        if isinstance(mg_doc, dict) and isinstance(mg_doc.get("terms"), list):
            for mterm in mg_doc["terms"]:
                if not isinstance(mterm, dict) or mterm.get("decision_status") != "approved":
                    continue
                mtgt = str(mterm.get("target") or "").strip()
                if not mtgt:
                    continue
                m_ascii_toks = [w for w in _WORD_TOKEN_RE.findall(mtgt) if w.isascii()]
                if not m_ascii_toks:
                    continue
                m_variants: list[str] = []
                raw_msrc = str(mterm.get("source") or "").strip()
                if raw_msrc:
                    m_variants.extend(v.strip() for v in raw_msrc.split("|") if v.strip())
                for sv in mterm.get("source_variants") or []:
                    sv_s = str(sv or "").strip()
                    if sv_s:
                        m_variants.append(sv_s)
                m_variants = list(dict.fromkeys(m_variants))
                # Only proper-noun / acronym / capitalized approved targets qualify for verbatim exact-case line span matching;
                # bare all-lowercase common words never match out-of-context without chapter source grounding.
                exact_line_rx: re.Pattern[str] | None = None
                if any(ch_c.isupper() for ch_c in mtgt):
                    exact_line_rx = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(mtgt) + r"(?![A-Za-z0-9_])")
                approved_master_ascii_entries.append((m_variants, mtgt, m_ascii_toks, exact_line_rx))

    # Optional NEGATIVE_KEEP.jsonl
    nk_records = cm.read_negative_keep(workspace, novel_dir)

    # Parse chapter slices (fail closed if either SOURCE_CLEAN.txt or Reader_CURRENT.txt parses 0 chapters)
    src_slices = _parse_chapters_for_radar(src_bytes, profile, mode="source")
    rdr_slices = _parse_chapters_for_radar(rdr_bytes, profile, mode="reader")
    if not src_slices or not rdr_slices:
        raise cm.NWUError(
            cm.EXIT_IO,
            "NO_CHAPTERS_PARSED",
            f"Radar scan failed closed: parsed {len(src_slices)} source chapter(s) and {len(rdr_slices)} reader chapter(s)",
        )
    raw0_slices = _parse_chapters_for_radar(raw0_bytes, profile, mode="reader") if raw0_bytes is not None else None
    src_ne_map = _build_global_nonempty_map(src_text)
    rdr_ne_map = _build_global_nonempty_map(rdr_text)
    raw0_ne_map = _build_global_nonempty_map(raw0_text) if raw0_text is not None else None

    src_by_ch: dict[int, cm.ChapterSlice] = {}
    src_dup_chs: list[int] = []
    for sl in src_slices:
        if sl.chapter_num in src_by_ch:
            src_dup_chs.append(sl.chapter_num)
        else:
            src_by_ch[sl.chapter_num] = sl
    if src_dup_chs:
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "DUPLICATE_CHAPTER_HEADING",
            f"Duplicate chapter headings in SOURCE_CLEAN.txt: {sorted(set(src_dup_chs))}",
        )

    rdr_by_ch: dict[int, cm.ChapterSlice] = {}
    rdr_dup_chs: list[int] = []
    for sl in rdr_slices:
        if sl.chapter_num in rdr_by_ch:
            rdr_dup_chs.append(sl.chapter_num)
        else:
            rdr_by_ch[sl.chapter_num] = sl
    if rdr_dup_chs:
        raise cm.NWUError(
            cm.EXIT_CONFLICT,
            "DUPLICATE_CHAPTER_HEADING",
            f"Duplicate chapter headings in Reader_CURRENT.txt: {sorted(set(rdr_dup_chs))}",
        )

    raw0_by_ch: dict[int, cm.ChapterSlice] = {}
    raw0_dup_chs: list[int] = []
    if raw0_slices is not None:
        for sl in raw0_slices:
            if sl.chapter_num in raw0_by_ch:
                raw0_dup_chs.append(sl.chapter_num)
            else:
                raw0_by_ch[sl.chapter_num] = sl

    candidates: list[dict[str, Any]] = []

    def emit(
        kind: str,
        chapter_id: int | None,
        anchor: str,
        context_sentences: list[str],
        detail: dict[str, Any],
    ) -> None:
        candidates.append(
            {
                "candidate_id": f"RAD_{len(candidates) + 1:04d}",
                "kind": kind,
                "chapter_id": chapter_id,
                "coord_mode": coord_mode,
                "anchor": anchor,
                "context_sentences": context_sentences[:3],
                "detail": detail,
                "semantic_verdict": None,
            }
        )

    # -----------------------------------------------------------------------
    # Pre-Check 7: NEGATIVE_KEEP drift check & intact protected span index
    # -----------------------------------------------------------------------
    protected_spans_by_ch: dict[int, list[str]] = {}
    for nk in nk_records:
        nk_ch = int(nk["chapter_id"])
        src_exact = nk["source_exact"]
        if nk_ch in rdr_by_ch:
            sl = rdr_by_ch[nk_ch]
            full_ch_text = sl.raw_bytes.decode("utf-8")
            anchor_ref = str(nk.get("anchor_ref") or "")
            line_m = (
                re.fullmatch(r"L(\d+)", anchor_ref)
                if (nk.get("scope") in {"line", "chapter"} and nk.get("coord_mode") == "absolute_line")
                else None
            )
            intact = src_exact in full_ch_text
            ctx_target_rel = 0
            if line_m is not None:
                anchored_line = int(line_m.group(1))
                if sl.start_line <= anchored_line <= sl.end_line:
                    ch_lines = [b.decode("utf-8") for b in sl.raw_bytes.splitlines(keepends=False)]
                    rel_idx = anchored_line - sl.start_line
                    intact = 0 <= rel_idx < len(ch_lines) and (src_exact in ch_lines[rel_idx])
                    ctx_target_rel = rel_idx
            if intact:
                protected_spans_by_ch.setdefault(nk_ch, []).append(src_exact)
            else:
                emit(
                    "negative_keep_drift",
                    nk_ch,
                    nk.get("anchor_ref") or _format_anchor(coord_mode, sl.start_line, rdr_ne_map.get(sl.start_line), sl.heading_line),
                    _extract_context_sentences(full_ch_text, target_line_idx=ctx_target_rel),
                    {
                        "keep_id": nk["keep_id"],
                        "type": nk["type"],
                        "source_exact": src_exact,
                        "anchor_ref": nk["anchor_ref"],
                        "verdict_tag": nk["verdict_tag"],
                        "reason": nk["reason"],
                        "scope": nk["scope"],
                    },
                )
        if nk.get("scope") in {"batch", "global"}:
            for ch_id, sl in rdr_by_ch.items():
                if src_exact in sl.raw_bytes.decode("utf-8"):
                    protected_spans_by_ch.setdefault(ch_id, []).append(src_exact)

    # -----------------------------------------------------------------------
    # Check 1: Chapter boundary, false_heading_guards[] hits & count mismatch
    # -----------------------------------------------------------------------
    compiled_guards = [
        (g["guard_id"], re.compile(g["pattern"]), g["reason"])
        for g in profile.get("false_heading_guards", [])
    ]

    def _scan_guards_and_anomalies(
        file_label: str,
        full_text: str,
        slices: list[cm.ChapterSlice],
        ne_map: dict[int, int] | None,
    ) -> None:
        if not slices:
            return
        for sl in slices:
            ch_full = sl.raw_bytes.decode("utf-8")
            for entry in _chapter_lines_with_coords(sl, ne_map):
                ltxt = entry["text"]
                for gid, grx, greason in compiled_guards:
                    if grx.search(ltxt):
                        emit(
                            "false_heading_guard_hit",
                            sl.chapter_num,
                            _format_anchor(coord_mode, entry["abs_line"], entry["nonempty_idx"], ltxt),
                            _extract_context_sentences(ch_full, needle=ltxt, target_line_idx=entry["rel_idx"]),
                            {
                                "file": file_label,
                                "guard_id": gid,
                                "reason": greason,
                                "line_text": ltxt,
                            },
                        )
                if file_label == "SOURCE_CLEAN.txt" and not entry["is_heading"]:
                    if _PREFIX_ATTACHED_CN_CHAPTER_RE.match(ltxt):
                        emit(
                            "chapter_boundary_anomaly",
                            sl.chapter_num,
                            _format_anchor(coord_mode, entry["abs_line"], entry["nonempty_idx"], ltxt),
                            _extract_context_sentences(ch_full, needle=ltxt, target_line_idx=entry["rel_idx"]),
                            {
                                "file": file_label,
                                "anomaly": "prefix_attached_chapter_heading",
                                "line_text": ltxt,
                            },
                        )
                    elif _SECTION_MARKER_RE.match(ltxt):
                        emit(
                            "chapter_boundary_anomaly",
                            sl.chapter_num,
                            _format_anchor(coord_mode, entry["abs_line"], entry["nonempty_idx"], ltxt),
                            _extract_context_sentences(ch_full, needle=ltxt, target_line_idx=entry["rel_idx"]),
                            {
                                "file": file_label,
                                "anomaly": "section_marker_inside_chapter",
                                "line_text": ltxt,
                            },
                        )

    _scan_guards_and_anomalies("SOURCE_CLEAN.txt", src_text, src_slices, src_ne_map)
    if raw0_text is not None and raw0_slices is not None:
        _scan_guards_and_anomalies("RAW0.txt", raw0_text, raw0_slices, raw0_ne_map)
    _scan_guards_and_anomalies("Reader_CURRENT.txt", rdr_text, rdr_slices, rdr_ne_map)

    src_ch_set = set(src_by_ch.keys())
    rdr_ch_set = set(rdr_by_ch.keys())
    raw0_ch_set = set(raw0_by_ch.keys()) if raw0_slices is not None else None

    if src_ch_set != rdr_ch_set or src_dup_chs or rdr_dup_chs:
        missing_in_rdr = sorted(src_ch_set - rdr_ch_set)
        extra_in_rdr = sorted(rdr_ch_set - src_ch_set)
        first_ch = missing_in_rdr[0] if missing_in_rdr else (extra_in_rdr[0] if extra_in_rdr else (src_dup_chs[0] if src_dup_chs else (rdr_dup_chs[0] if rdr_dup_chs else None)))
        ctx_text = src_by_ch[first_ch].raw_bytes.decode("utf-8") if first_ch in src_by_ch else (
            rdr_by_ch[first_ch].raw_bytes.decode("utf-8") if first_ch in rdr_by_ch else rdr_text
        )
        emit(
            "chapter_boundary_mismatch",
            first_ch,
            _format_anchor(coord_mode, 1, 1, "L1"),
            _extract_context_sentences(ctx_text),
            {
                "pair": "SOURCE_CLEAN<->Reader_CURRENT",
                "source_count": len(src_slices),
                "reader_count": len(rdr_slices),
                "missing_in_reader": missing_in_rdr,
                "extra_in_reader": extra_in_rdr,
                "source_duplicates": sorted(set(src_dup_chs)),
                "reader_duplicates": sorted(set(rdr_dup_chs)),
            },
        )

    if raw0_ch_set is not None and (raw0_ch_set != src_ch_set or raw0_ch_set != rdr_ch_set or raw0_dup_chs):
        missing_vs_src = sorted(src_ch_set - raw0_ch_set)
        extra_vs_src = sorted(raw0_ch_set - src_ch_set)
        missing_vs_rdr = sorted(raw0_ch_set - rdr_ch_set)
        extra_vs_rdr = sorted(rdr_ch_set - raw0_ch_set)
        ref_ch = (missing_vs_src or extra_vs_src or missing_vs_rdr or extra_vs_rdr or raw0_dup_chs or [None])[0]
        emit(
            "chapter_boundary_mismatch",
            ref_ch,
            _format_anchor(coord_mode, 1, 1, "L1"),
            _extract_context_sentences(raw0_text or rdr_text),
            {
                "pair": "RAW0<->SOURCE_CLEAN/Reader_CURRENT",
                "source_count": len(src_slices),
                "raw0_count": len(raw0_slices or []),
                "reader_count": len(rdr_slices),
                "missing_in_raw0_vs_source": missing_vs_src,
                "extra_in_raw0_vs_source": extra_vs_src,
                "missing_in_reader_vs_raw0": missing_vs_rdr,
                "extra_in_reader_vs_raw0": extra_vs_rdr,
                "raw0_duplicates": sorted(set(raw0_dup_chs)),
            },
        )

    # Prepare glossary indices for Checks 6, 9, 10, 11
    glossary_variants: list[tuple[str, str, str, str]] = []  # (variant, target, category, raw_source)
    target_to_sources: dict[str, dict[str, Any]] = {}
    glossary_allowed_ascii_tokens: set[str] = set()

    for term in glossary_terms:
        raw_src = term["source"]
        target = term["target"]
        category = term["category"]
        variants = [v.strip() for v in raw_src.split("|") if v.strip()]
        t_cf = target.casefold()
        info = target_to_sources.setdefault(
            t_cf,
            {"target": target, "variants": [], "categories": []},
        )
        if category not in info["categories"]:
            info["categories"].append(category)
        for v in variants:
            glossary_variants.append((v, target, category, raw_src))
            if v not in info["variants"]:
                info["variants"].append(v)
        for w in _WORD_TOKEN_RE.findall(target):
            glossary_allowed_ascii_tokens.add(w.casefold())

    # Sort glossary variants by descending length for Check 6 (longest-match)
    glossary_variants.sort(key=lambda item: (-len(item[0]), item[0]))

    # -----------------------------------------------------------------------
    # Per-Chapter Deterministic Checks (2, 3, 4, 5, 6, 8, 9, 10, 11, 12)
    # -----------------------------------------------------------------------
    all_chapters = sorted(src_ch_set | rdr_ch_set)
    watchlist = bs_doc.get("w4_watchlist", [])

    for ch in all_chapters:
        src_sl = src_by_ch.get(ch)
        rdr_sl = rdr_by_ch.get(ch)
        raw0_sl = raw0_by_ch.get(ch) if raw0_slices is not None else None
        protected_spans = protected_spans_by_ch.get(ch, [])

        # --- Checks requiring Reader_CURRENT chapter ---
        if rdr_sl is not None:
            rdr_full = rdr_sl.raw_bytes.decode("utf-8")
            rdr_lines = _chapter_lines_with_coords(rdr_sl, rdr_ne_map)
            rdr_paras = _body_paragraphs(rdr_sl, rdr_ne_map)
            src_full_for_ch = src_sl.raw_bytes.decode("utf-8") if src_sl is not None else ""
            src_paras = _body_paragraphs(src_sl, src_ne_map) if src_sl is not None else []

            # Allowed foreign/ASCII tokens from SOURCE + BATCH_GLOSSARY + intact NEGATIVE_KEEP
            allowed_tokens: set[str] = set(glossary_allowed_ascii_tokens)
            for w in _WORD_TOKEN_RE.findall(src_full_for_ch):
                allowed_tokens.add(w.casefold())
            for sp in protected_spans:
                for w in _WORD_TOKEN_RE.findall(sp):
                    allowed_tokens.add(w.casefold())
            # Multi-word targets protect only their exact spans, never isolated components.
            chapter_master_exact_tokens: set[str] = set()
            if src_full_for_ch and approved_master_ascii_entries:
                for m_variants, _mtgt, m_ascii_toks, _mrx in approved_master_ascii_entries:
                    if _mtgt.isascii() and _WORD_TOKEN_RE.fullmatch(_mtgt) and any(mv in src_full_for_ch for mv in m_variants):
                        chapter_master_exact_tokens.update(m_ascii_toks)

            # Check 2 (leftover_cjk), Check 4 (broken_placeholder),
            # Check 9a (inconsistent mixed CJK+VI), Check 11 (strays)
            # Parse & mask valid short original-script glosses ONCE at chapter level (preserves newlines & supports multiline notes)
            from workflow.helpers import inline_notes as _inotes  # noqa: PLC0415

            ch_joined = "\n".join(e["text"] for e in rdr_lines)
            masked_ch_joined, ch_note_syntax_errs = _inotes.mask_inline_notes_for_radar(ch_joined, source_script_re=_CJK_SPAN_RE)
            masked_ch_lines = masked_ch_joined.split("\n") if rdr_lines else []
            for nerr in ch_note_syntax_errs:
                err_rel_idx = max(0, min(len(rdr_lines) - 1, int(nerr.get("line") or 1) - 1)) if rdr_lines else 0
                err_entry = rdr_lines[err_rel_idx] if rdr_lines else {"abs_line": 1, "nonempty_idx": 1, "text": "", "rel_idx": 0}
                emit(
                    "broken_placeholder",
                    ch,
                    _format_anchor(coord_mode, err_entry["abs_line"], err_entry["nonempty_idx"], err_entry["text"]),
                    _extract_context_sentences(rdr_full, needle="[[note:", target_line_idx=err_entry["rel_idx"]),
                    {"markers": [f"{nerr['code']}:{nerr['message']}"], "line_text": err_entry["text"]},
                )

            for line_pos, entry in enumerate(rdr_lines):
                ltxt = entry["text"]
                if not ltxt.strip():
                    continue
                anchor = _format_anchor(coord_mode, entry["abs_line"], entry["nonempty_idx"], ltxt)

                # Check 2: leftover_cjk (short glosses inside [[note: ...]] masked at chapter level;
                # predominantly untranslated notes & story prose remain unmasked!)
                masked_ltxt = masked_ch_lines[line_pos] if line_pos < len(masked_ch_lines) else ltxt
                cjk_hits = [
                    m.group(0)
                    for m in _CJK_SPAN_RE.finditer(masked_ltxt)
                    if not _is_protected(protected_spans, ltxt, m.group(0), match_span=(m.start(), m.end()))
                ]
                if cjk_hits:
                    emit(
                        "leftover_cjk",
                        ch,
                        anchor,
                        _extract_context_sentences(rdr_full, needle=cjk_hits[0], target_line_idx=entry["rel_idx"]),
                        {"cjk_spans": cjk_hits, "line_text": ltxt},
                    )

                # Check 9a: half-translated same paragraph (mixed CJK + Vietnamese/Latin in same line/paragraph)
                if cjk_hits and _LATIN_OR_VI_RE.search(ltxt):
                    emit(
                        "inconsistent",
                        ch,
                        anchor,
                        _extract_context_sentences(rdr_full, needle=cjk_hits[0], target_line_idx=entry["rel_idx"]),
                        {
                            "subtype": "half_translated_mixed_cjk_vi",
                            "cjk_spans": cjk_hits,
                            "line_text": ltxt,
                        },
                    )

                # Check 4: broken_placeholder
                found_markers: list[str] = []
                for mname, mrx in _BROKEN_PLACEHOLDER_PATTERNS:
                    for m in mrx.finditer(ltxt):
                        if not _is_protected(protected_spans, ltxt, m.group(0), match_span=(m.start(), m.end())):
                            found_markers.append(f"{mname}:{m.group(0)}")
                            break
                if ltxt.count("【") != ltxt.count("】") and not _is_protected(protected_spans, ltxt, "【"):
                    found_markers.append(f"unmatched_lenticular_bracket:open={ltxt.count('【')},close={ltxt.count('】')}")
                if found_markers:
                    emit(
                        "broken_placeholder",
                        ch,
                        anchor,
                        _extract_context_sentences(rdr_full, needle=ltxt[:40], target_line_idx=entry["rel_idx"]),
                        {"markers": found_markers, "line_text": ltxt},
                    )

                # Check 11: strays (unexplained foreign scripts or alien ASCII tokens)
                stray_items: list[dict[str, str]] = []
                for script_name, srx in _FOREIGN_SCRIPT_RES:
                    for sm in srx.finditer(ltxt):
                        tok = sm.group(0)
                        if tok not in src_full_for_ch and not _is_protected(
                            protected_spans, ltxt, tok, match_span=(sm.start(), sm.end())
                        ):
                            stray_items.append({"token": tok, "reason": script_name})
                line_master_spans: list[tuple[int, int]] | None = None
                for wm in _WORD_TOKEN_RE.finditer(ltxt):
                    tok = wm.group(0)
                    # Only inspect ASCII-only words (words containing Vietnamese diacritics are native VI)
                    if not tok.isascii():
                        continue
                    if tok.casefold() in allowed_tokens:
                        continue
                    if tok in chapter_master_exact_tokens:
                        continue
                    if _is_protected(protected_spans, ltxt, tok, match_span=(wm.start(), wm.end())):
                        continue
                    reason = _is_stray_ascii_token(tok)
                    if reason is not None:
                        if approved_master_ascii_entries:
                            if line_master_spans is None:
                                line_master_spans = []
                                for _mv, _mtgt, _mtoks, _mrx in approved_master_ascii_entries:
                                    if _mrx is not None and _mtgt in ltxt:
                                        for mm in _mrx.finditer(ltxt):
                                            line_master_spans.append((mm.start(), mm.end()))
                            if any(ms <= wm.start() and wm.end() <= me for ms, me in line_master_spans):
                                continue
                        stray_items.append({"token": tok, "reason": reason})
                if stray_items:
                    emit(
                        "strays",
                        ch,
                        anchor,
                        _extract_context_sentences(rdr_full, needle=stray_items[0]["token"], target_line_idx=entry["rel_idx"]),
                        {"stray_tokens": stray_items, "line_text": ltxt},
                    )

            # --- Checks requiring BOTH SOURCE_CLEAN and Reader_CURRENT ---
            if src_sl is not None:
                src_body = src_sl.body_text
                rdr_body = rdr_sl.body_text

                # Check 3: paragraph_mismatch (large count divergence > max(3, 15%) & huge length divergence;
                # drops 1:1 count mismatch which had 55.7% FP on natural dialogue/line-break adjustments)
                src_n = len(src_paras)
                rdr_n = len(rdr_paras)
                if abs(rdr_n - src_n) > max(3, int(src_n * 0.15)):
                    emit(
                        "paragraph_mismatch",
                        ch,
                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                        _extract_context_sentences(rdr_full),
                        {
                            "issue": "paragraph_count_mismatch",
                            "source_paragraphs": src_n,
                            "reader_paragraphs": rdr_n,
                            "delta": rdr_n - src_n,
                        },
                    )

                max_src_len = max((len(p["text"]) for p in src_paras), default=0)
                if src_n == rdr_n and src_n > 0:
                    for sp, rp in zip(src_paras, rdr_paras):
                        slen = len(sp["text"])
                        rlen = len(rp["text"])
                        if slen >= 40 and (rlen < slen * 0.8 or rlen > slen * 9.0):
                            emit(
                                "paragraph_mismatch",
                                ch,
                                _format_anchor(coord_mode, rp["abs_line"], rp["nonempty_idx"], rp["text"]),
                                _extract_context_sentences(rdr_full, needle=rp["text"][:40], target_line_idx=rp["rel_idx"]),
                                {
                                    "issue": "paragraph_length_divergence",
                                    "paragraph_index": rp["para_idx"],
                                    "source_chars": slen,
                                    "reader_chars": rlen,
                                    "ratio": round(rlen / slen, 3),
                                },
                            )
                else:
                    # Even when counts differ, flag huge merged Reader paragraphs
                    for rp in rdr_paras:
                        rlen = len(rp["text"])
                        if rlen >= 1200 and max_src_len > 0 and rlen > max(1200, int(max_src_len * 4.5)):
                            emit(
                                "paragraph_mismatch",
                                ch,
                                _format_anchor(coord_mode, rp["abs_line"], rp["nonempty_idx"], rp["text"]),
                                _extract_context_sentences(rdr_full, needle=rp["text"][:40], target_line_idx=rp["rel_idx"]),
                                {
                                    "issue": "huge_reader_paragraph",
                                    "paragraph_index": rp["para_idx"],
                                    "reader_chars": rlen,
                                    "max_source_paragraph_chars": max_src_len,
                                },
                            )

                src_total_chars = sum(len(p["text"]) for p in src_paras)
                rdr_total_chars = sum(len(p["text"]) for p in rdr_paras)
                if src_total_chars >= 100 and rdr_total_chars < src_total_chars * 0.7:
                    emit(
                        "paragraph_mismatch",
                        ch,
                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                        _extract_context_sentences(rdr_full),
                        {
                            "issue": "severe_chapter_truncation",
                            "source_total_chars": src_total_chars,
                            "reader_total_chars": rdr_total_chars,
                        },
                    )

                # Check 5: number_mismatch
                src_nums = Counter(_ARABIC_NUM_RE.findall(src_body))
                rdr_nums = Counter(_ARABIC_NUM_RE.findall(rdr_body))
                src_cn_num_vals = _extract_source_cn_numeric_values(src_body)
                rdr_body_lower = rdr_body.casefold()

                missing_nums: list[str] = []
                for num_str, scnt in sorted(src_nums.items()):
                    rcnt = rdr_nums.get(num_str, 0)
                    if scnt > rcnt:
                        if num_str in _VI_SINGLE_DIGIT_WORDS and any(
                            re.search(rf"(?<!\w){w}(?!\w)", rdr_body_lower) for w in _VI_SINGLE_DIGIT_WORDS[num_str]
                        ):
                            continue
                        missing_nums.append(num_str)

                unexpected_nums: list[str] = []
                for num_str, rcnt in sorted(rdr_nums.items()):
                    scnt = src_nums.get(num_str, 0)
                    if rcnt > scnt:
                        # Allow Arabic number in Reader if corresponding Chinese numeral exists in SOURCE
                        norm_int = num_str.replace(",", "").replace(".", "")
                        if num_str in src_cn_num_vals or norm_int in src_cn_num_vals:
                            continue
                        # Focus on multi-digit or decimal numbers to avoid noisy single-digit prose counts
                        if len(num_str) >= 2 or "." in num_str or "," in num_str:
                            unexpected_nums.append(num_str)

                if missing_nums or unexpected_nums:
                    probe_num = unexpected_nums[0] if unexpected_nums else None
                    emit(
                        "number_mismatch",
                        ch,
                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                        _extract_context_sentences(rdr_full, needle=probe_num),
                        {
                            "missing_from_reader": missing_nums,
                            "unexpected_in_reader": unexpected_nums,
                        },
                    )

                # Check 5b (CAP-02 U->N advisory): 亿/億 (100M) -> tỷ magnitude false-friend guard (when <10亿 mapped to tỷ)
                yi_small = len(re.findall(r"(?<![0-9.])(?:[1-9](?:\.[0-9]+)?|[一二三四五六七八九两兩])[亿億]", src_body))
                yi_big = len(re.findall(r"(?:[1-9][0-9]+(?:\.[0-9]+)?|[十百千万萬])[亿億]", src_body))
                vi_ty = len(re.findall(r"(?<!\w)t[ỷỉ](?!\w)", rdr_body_lower))
                if yi_small > 0 and vi_ty > yi_big:
                    emit(
                        "cjk_magnitude_yi_ty",
                        ch,
                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                        _extract_context_sentences(rdr_full, needle="tỷ"),
                        {"advisory": True, "yi_small_count": yi_small, "yi_big_count": yi_big, "vi_ty_count": vi_ty, "note": "1 亿/億 = 100 triệu (NOT 1 tỷ)"},
                    )

                # Check 5c (CAP-02 U->N & BOTH advisory-only prose/punctuation checks)
                src_dashes = src_body.count("——") + src_body.count("--")
                dst_em = rdr_body.count("—")
                if dst_em > src_dashes + 2 or re.search(r"—[^—\n]{1,40}—[^—\n]{1,40}—", rdr_body) or re.search(r"[^\s\n]—[^\s\n]", rdr_body):
                    emit(
                        "em_dash_overuse",
                        ch,
                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                        _extract_context_sentences(rdr_full, needle="—"),
                        {"advisory": True, "em_dash_count": dst_em, "source_double_dash_count": src_dashes},
                    )
                if "……" in rdr_body:
                    emit(
                        "fullwidth_ellipsis",
                        ch,
                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                        _extract_context_sentences(rdr_full, needle="……"),
                        {"advisory": True, "count": rdr_body.count("……")},
                    )
                m_brsp = re.search(r"(?:[\[({「『【（]\s+|\s+[\])}」』】）!?])", rdr_body)
                if m_brsp:
                    emit(
                        "fullwidth_bracket_spacing",
                        ch,
                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                        _extract_context_sentences(rdr_full, needle=m_brsp.group(0)),
                        {"advisory": True, "sample": m_brsp.group(0)},
                    )
                seen_rdr_paras: set[str] = set()
                for p_ln in rdr_body.splitlines():
                    np_str = re.sub(r"\s+", " ", p_ln).strip()
                    if len(np_str) >= 60:
                        if np_str in seen_rdr_paras:
                            emit(
                                "duplicate_paragraph",
                                ch,
                                _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                                [np_str[:180]],
                                {"advisory": True, "length": len(np_str)},
                            )
                            break
                        seen_rdr_paras.add(np_str)
                m_ocr = re.search(r"(?:^|\s)_(?:\s|$)|\.\.\.\?|(?<![0-9])°", rdr_body)
                if m_ocr:
                    emit(
                        "zh_ocr_artifact",
                        ch,
                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                        _extract_context_sentences(rdr_full, needle=m_ocr.group(0).strip()),
                        {"advisory": True, "sample": m_ocr.group(0).strip()},
                    )

                # Check 5b: Multilingual explicit_profanity advisory (policy-driven, safe-compound masked)
                prof_pol = cm.resolve_profanity_policy(profile)
                if prof_pol.get("enabled", True):
                    for rp in rdr_paras:
                        p_hits = cm.scan_explicit_profanity(rp["text"], prof_pol)
                        for ph in p_hits:
                            emit(
                                "explicit_profanity",
                                ch,
                                _format_anchor(coord_mode, rp["abs_line"], rp["nonempty_idx"], rp["text"]),
                                _extract_context_sentences(rdr_full, needle=ph["matched_text"], target_line_idx=rp["rel_idx"]),
                                {
                                    "advisory": True,
                                    "term": ph["term"],
                                    "matched_text": ph["matched_text"],
                                    "matcher_mode": ph["matcher_mode"],
                                    "line_text": rp["text"],
                                    "strategy": prof_pol.get("strategy"),
                                    "uppercase_explicit": bool(prof_pol.get("uppercase_explicit", False)),
                                    "platform_filter_disclaimer": prof_pol.get("platform_filter_disclaimer"),
                                },
                            )

                # Check 6: glossary_longest_match (descending length, suppress covered substrings)
                if glossary_variants:
                    covered = [False] * len(src_full_for_ch)
                    rdr_full_cf = rdr_full.casefold()
                    for variant, target, category, raw_src in glossary_variants:
                        uncovered_starts: list[int] = []
                        search_pos = 0
                        vlen = len(variant)
                        while True:
                            pos = src_full_for_ch.find(variant, search_pos)
                            if pos == -1:
                                break
                            search_pos = pos + 1
                            if any(covered[pos : pos + vlen]):
                                continue
                            uncovered_starts.append(pos)
                        if uncovered_starts:
                            for pos in uncovered_starts:
                                for k in range(pos, pos + vlen):
                                    covered[k] = True
                            if target.casefold() not in rdr_full_cf:
                                if not any(variant in sp or target.casefold() in sp.casefold() for sp in protected_spans):
                                    emit(
                                        "glossary_longest_match",
                                        ch,
                                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                                        _extract_context_sentences(rdr_full),
                                        {
                                            "source_variant": variant,
                                            "glossary_source": raw_src,
                                            "expected_target": target,
                                            "category": category,
                                            "source_occurrences": len(uncovered_starts),
                                            "source_context_sentences": _extract_context_sentences(src_full_for_ch, needle=variant),
                                        },
                                    )

                # Check 9b/9c: same glossary term partially translated / inconsistent within a single paragraph
                if glossary_variants and rdr_paras:
                    for idx_p, rp in enumerate(rdr_paras):
                        rtxt = rp["text"]
                        rtxt_cf = rtxt.casefold()
                        r_anchor = _format_anchor(coord_mode, rp["abs_line"], rp["nonempty_idx"], rtxt)
                        # 9c: glossary source AND target co-occurring in the same Reader paragraph
                        for variant, target, category, _ in glossary_variants:
                            if variant in rtxt and target.casefold() in rtxt_cf:
                                if not _is_protected(protected_spans, rtxt, variant):
                                    emit(
                                        "inconsistent",
                                        ch,
                                        r_anchor,
                                        _extract_context_sentences(rdr_full, needle=variant, target_line_idx=rp["rel_idx"]),
                                        {
                                            "subtype": "glossary_source_and_target_mixed_in_paragraph",
                                            "source_variant": variant,
                                            "expected_target": target,
                                            "category": category,
                                            "paragraph_index": rp["para_idx"],
                                        },
                                    )
                        # 9b: when SOURCE and Reader paragraphs align 1:1, term appears >=2x in SOURCE para
                        #     but expected_target appears >=1 and < source_count in Reader para
                        if len(src_paras) == len(rdr_paras):
                            stxt = src_paras[idx_p]["text"]
                            p_cov = [False] * len(stxt)
                            for variant, target, category, _ in glossary_variants:
                                vlen = len(variant)
                                u_count = 0
                                sp_pos = 0
                                matched_positions: list[int] = []
                                while True:
                                    pos = stxt.find(variant, sp_pos)
                                    if pos == -1:
                                        break
                                    sp_pos = pos + 1
                                    if not all(p_cov[pos : pos + vlen]):
                                        matched_positions.append(pos)
                                        u_count += 1
                                if matched_positions:
                                    for pos in matched_positions:
                                        for k in range(pos, pos + vlen):
                                            p_cov[k] = True
                                    if u_count >= 2:
                                        t_count = len(re.findall(rf"(?<!\w){re.escape(target)}(?!\w)", rtxt, re.IGNORECASE))
                                        if 1 <= t_count < u_count and not _is_protected(protected_spans, rtxt, target):
                                            emit(
                                                "inconsistent",
                                                ch,
                                                r_anchor,
                                                _extract_context_sentences(rdr_full, needle=target, target_line_idx=rp["rel_idx"]),
                                                {
                                                    "subtype": "partial_glossary_translation_in_paragraph",
                                                    "source_variant": variant,
                                                    "expected_target": target,
                                                    "source_count": u_count,
                                                    "reader_target_count": t_count,
                                                    "paragraph_index": rp["para_idx"],
                                                },
                                            )

                # Check 10: terms (reverse leak — glossary target appears in Reader when NO source variant appears in SOURCE)
                if target_to_sources:
                    for _, info in sorted(target_to_sources.items()):
                        target = info["target"]
                        variants = info["variants"]
                        t_rx = re.compile(rf"(?<!\w){re.escape(target)}(?!\w)", re.IGNORECASE)
                        m_hit = t_rx.search(rdr_full)
                        if m_hit is None:
                            continue
                        if any(v in src_full_for_ch for v in variants):
                            continue
                        # Find exact line for accurate coordinate & NEGATIVE_KEEP suppression
                        hit_entry = None
                        for entry in rdr_lines:
                            if t_rx.search(entry["text"]):
                                hit_entry = entry
                                break
                        hit_line = hit_entry["text"] if hit_entry else m_hit.group(0)
                        if _is_protected(protected_spans, hit_line, target):
                            continue
                        anchor = (
                            _format_anchor(coord_mode, hit_entry["abs_line"], hit_entry["nonempty_idx"], hit_line)
                            if hit_entry
                            else _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line)
                        )
                        emit(
                            "terms",
                            ch,
                            anchor,
                            _extract_context_sentences(
                                rdr_full,
                                needle=m_hit.group(0),
                                target_line_idx=hit_entry["rel_idx"] if hit_entry else 0,
                            ),
                            {
                                "leak_type": "reverse_glossary_leak",
                                "target": target,
                                "expected_source_variants": variants,
                                "categories": info["categories"],
                            },
                        )

                # Check 12a: Cross-lingual structural alignment guard (SOURCE_CLEAN <-> RAW0 or Reader)
                # Strictly NEVER runs difflib.SequenceMatcher on CN vs VI text!
                tgt_sl = raw0_sl if raw0_sl is not None else rdr_sl
                tgt_ne_map = raw0_ne_map if raw0_sl is not None else rdr_ne_map
                tgt_label = "RAW0" if raw0_sl is not None else "Reader_CURRENT"
                tgt_paras = _body_paragraphs(tgt_sl, tgt_ne_map)
                s_cnt = len(src_paras)
                t_cnt = len(tgt_paras)
                cross_fail = False
                cross_conf = 1.0
                if (s_cnt == 0) != (t_cnt == 0):
                    cross_fail = True
                    cross_conf = 0.0
                elif max(s_cnt, t_cnt) > 0:
                    count_diff = abs(s_cnt - t_cnt)
                    count_ratio = min(s_cnt, t_cnt) / max(s_cnt, t_cnt)
                    cross_conf = count_ratio
                    if count_diff > max(2, int(0.35 * max(s_cnt, t_cnt))):
                        cross_fail = True
                    elif s_cnt == t_cnt and s_cnt >= 3:
                        s_tot = sum(len(p["text"]) for p in src_paras) or 1
                        t_tot = sum(len(p["text"]) for p in tgt_paras) or 1
                        l1_err = sum(
                            abs((len(sp["text"]) / s_tot) - (len(tp["text"]) / t_tot))
                            for sp, tp in zip(src_paras, tgt_paras)
                        )
                        cross_conf = max(0.0, 1.0 - l1_err)
                        if l1_err > 0.65:
                            cross_fail = True

                if cross_fail:
                    emit(
                        "MANUAL_ALIGN_REQUIRED",
                        ch,
                        _format_anchor(coord_mode, tgt_sl.start_line, (tgt_ne_map or {}).get(tgt_sl.start_line), tgt_sl.heading_line),
                        _extract_context_sentences(tgt_sl.raw_bytes.decode("utf-8")),
                        {
                            "pair": f"SOURCE_CLEAN<->{tgt_label}",
                            "alignment_method": "structural_cross_lingual",
                            "source_paragraphs": s_cnt,
                            "target_paragraphs": t_cnt,
                            "confidence": round(cross_conf, 4),
                            "auto_patch_allowed": False,
                        },
                    )

                # Check 12b: Intra-lingual RAW0 <-> Reader_CURRENT SequenceMatcher safety guard
                if raw0_sl is not None:
                    raw0_body_norm = re.sub(r"\s+", " ", raw0_sl.body_text).strip()
                    rdr_body_norm = re.sub(r"\s+", " ", rdr_sl.body_text).strip()
                    raw0_paras = _body_paragraphs(raw0_sl, raw0_ne_map)
                    sim_ratio = difflib.SequenceMatcher(None, raw0_body_norm, rdr_body_norm).ratio()
                    para_diff = abs(len(raw0_paras) - len(rdr_paras))
                    max_p = max(len(raw0_paras), len(rdr_paras), 1)
                    if sim_ratio < 0.55 or para_diff > max(2, int(0.35 * max_p)):
                        emit(
                            "MANUAL_ALIGN_REQUIRED",
                            ch,
                            _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                            _extract_context_sentences(rdr_full),
                            {
                                "pair": "RAW0<->Reader_CURRENT",
                                "alignment_method": "intralingual_sequence_matcher",
                                "similarity_ratio": round(sim_ratio, 4),
                                "raw0_paragraphs": len(raw0_paras),
                                "reader_paragraphs": len(rdr_paras),
                                "auto_patch_allowed": False,
                            },
                        )

        # --- Check 8: watchlist_hit (Branches B & C against SOURCE_CLEAN) ---
        if src_sl is not None and watchlist:
            src_full = src_sl.raw_bytes.decode("utf-8")
            src_lines = _chapter_lines_with_coords(src_sl, src_ne_map)
            rdr_full_w = rdr_sl.raw_bytes.decode("utf-8") if rdr_sl is not None else ""
            for witem in watchlist:
                term_cn = witem["term_cn"]
                if term_cn not in src_full:
                    continue
                occ = src_full.count(term_cn)
                first_src_entry = next((e for e in src_lines if term_cn in e["text"]), src_lines[0])
                src_ctx = _extract_context_sentences(src_full, needle=term_cn, target_line_idx=first_src_entry["rel_idx"])
                exp_target = witem["expected_target"]
                target_present = bool(rdr_full_w and exp_target.casefold() in rdr_full_w.casefold())
                if rdr_sl is not None:
                    rdr_ctx = _extract_context_sentences(
                        rdr_full_w,
                        needle=exp_target if target_present else None,
                    )
                    anchor = _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line)
                else:
                    rdr_ctx = []
                    anchor = _format_anchor(
                        coord_mode,
                        first_src_entry["abs_line"],
                        first_src_entry["nonempty_idx"],
                        first_src_entry["text"],
                    )
                emit(
                    "watchlist_hit",
                    ch,
                    anchor,
                    rdr_ctx if rdr_ctx else src_ctx,
                    {
                        "branch": witem["branch"],
                        "term_cn": term_cn,
                        "expected_target": exp_target,
                        "ordinary_senses_note": witem["ordinary_senses_note"],
                        "source_occurrences": occ,
                        "target_present_in_reader": target_present,
                        "source_context_sentences": src_ctx,
                        "reader_context_sentences": rdr_ctx,
                    },
                )

    prov_path = out_path.with_name(out_path.name + ".provenance.json")
    cm.assert_no_junction_escape(prov_path, batch_dir / "staging")
    if prov_path.is_file():
        prov_path.unlink()
    out_sha = cm.atomic_write_bytes(out_path, cm.dump_jsonl_bytes(candidates), verify_readback=True)
    prov_doc = {
        "schema_version": 1,
        "novel_id": novel_id,
        "batch_id": batch_id,
        "radar_file": out_path.name,
        "radar_sha256": out_sha,
        "reader_sha256": cm.sha256_bytes(rdr_bytes),
        "source_sha256": cm.sha256_bytes(src_bytes),
        "generated_at": cm.utc_now_iso(),
    }
    prov_sha = cm.atomic_write_bytes(
        prov_path,
        (json.dumps(prov_doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
        verify_readback=True,
    )
    counts_by_kind = dict(sorted(Counter(c["kind"] for c in candidates).items()))

    return {
        "status": "OK",
        "operation": "radar.scan",
        "novel_id": novel_id,
        "batch_id": batch_id,
        "coord_mode": coord_mode,
        "out": str(out_path),
        "out_sha256": out_sha,
        "provenance_out": str(prov_path),
        "provenance_sha256": prov_sha,
        "chapters_scanned": all_chapters,
        "total_candidates": len(candidates),
        "counts_by_kind": counts_by_kind,
    }


# ---------------------------------------------------------------------------
# Subcommand 2: sweep-family
# ---------------------------------------------------------------------------

def _has_zero_width_probe_match(rx: re.Pattern[str]) -> bool:
    """Detect zero-width matches on empty/context probes (lookarounds, boundaries, nullable quantifiers)."""
    for probe in ("", "a", "1", "a b", "Chương 1", "林风"):
        for m in rx.finditer(probe):
            if m.start() == m.end():
                return True
    return False


def _parse_pattern_file(pattern_path: Path) -> list[dict[str, Any]]:
    """Parse and validate --pattern-file JSON into normalized compiled pattern specs."""
    raw_bytes, raw_text = _read_utf8_allow_fffd(pattern_path, "pattern-file")
    _ = raw_bytes
    try:
        doc = cm.strict_json_loads(raw_text)
    except (json.JSONDecodeError, ValueError) as exc:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_JSON", f"Invalid JSON in {pattern_path}: {exc}") from exc

    raw_items: list[tuple[str, dict[str, Any]]] = []
    if isinstance(doc, dict):
        if "families" in doc:
            fams = doc["families"]
            if not isinstance(fams, list) or not fams:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_FILE", "'families' must be a non-empty list")
            for fidx, fam in enumerate(fams):
                if not isinstance(fam, dict):
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_FILE", f"families[{fidx}] must be an object")
                fid = str(fam.get("family_id") or f"FAM_{fidx + 1:03d}")
                pats = fam.get("patterns")
                if not isinstance(pats, list) or not pats:
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_FILE", f"families[{fidx}].patterns must be a non-empty list")
                for p in pats:
                    if not isinstance(p, dict):
                        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_FILE", f"Pattern in {fid} must be an object")
                    raw_items.append((fid, p))
        elif "patterns" in doc:
            pats = doc["patterns"]
            if not isinstance(pats, list) or not pats:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_FILE", "'patterns' must be a non-empty list")
            default_fid = str(doc.get("family_id") or "FAM_DEFAULT")
            for p in pats:
                if not isinstance(p, dict):
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_FILE", "Each pattern entry must be an object")
                raw_items.append((str(p.get("family_id") or default_fid), p))
        else:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "INVALID_PATTERN_FILE",
                "Pattern file JSON object must contain 'families' or 'patterns'",
            )
    elif isinstance(doc, list) and doc:
        for idx, p in enumerate(doc):
            if not isinstance(p, dict):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_FILE", f"Pattern[{idx}] must be an object")
            raw_items.append((str(p.get("family_id") or "FAM_DEFAULT"), p))
    else:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_FILE", "Pattern file must be a non-empty JSON object or array")

    compiled: list[dict[str, Any]] = []
    valid_modes = {"literal", "regex", "vi_to_cn_reverse"}
    for idx, (fid, item) in enumerate(raw_items, 1):
        mode = str(item.get("mode") or item.get("type") or "literal").strip()
        if mode not in valid_modes:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "INVALID_PATTERN_MODE",
                f"Pattern {idx} has unsupported mode {mode!r}; expected one of {sorted(valid_modes)}",
            )
        pat_str = item.get("pattern") or item.get("query") or item.get("vi_pattern")
        if not isinstance(pat_str, str) or not pat_str:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_STRING", f"Pattern {idx} missing non-empty 'pattern'")

        pid = str(item.get("pattern_id") or item.get("id") or f"PAT_{idx:03d}")
        case_sensitive = item.get("case_sensitive")
        ignore_case = item.get("ignore_case")
        if mode == "regex":
            re_flags = re.IGNORECASE if (ignore_case is True or case_sensitive is False) else 0
            try:
                rx = re.compile(pat_str, re_flags)
            except re.error as exc:
                raise cm.NWUError(
                    cm.EXIT_USAGE,
                    "INVALID_PATTERN_REGEX",
                    f"Invalid regex in pattern {pid!r}: {exc}",
                ) from exc
            if _has_zero_width_probe_match(rx):
                raise cm.NWUError(
                    cm.EXIT_USAGE,
                    "INVALID_PATTERN_REGEX",
                    f"Zero-width regex match forbidden in pattern {pid!r}: {pat_str!r}",
                )
        else:
            re_flags = 0 if case_sensitive is True else re.IGNORECASE
            rx = re.compile(re.escape(pat_str), re_flags)

        cn_rx: re.Pattern[str] | None = None
        cn_pat = item.get("cn_pattern") if item.get("cn_pattern") is not None else item.get("cn_expected")
        if cn_pat is not None:
            if not isinstance(cn_pat, str) or not cn_pat:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_CN_PATTERN", f"Pattern {pid!r} has invalid 'cn_pattern'")
            if item.get("cn_is_regex") is True:
                try:
                    cn_rx = re.compile(cn_pat)
                except re.error as exc:
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_CN_PATTERN_REGEX",
                        f"Invalid cn_pattern regex in {pid!r}: {exc}",
                    ) from exc
                if _has_zero_width_probe_match(cn_rx):
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_CN_PATTERN_REGEX",
                        f"Zero-width cn_pattern regex match forbidden in {pid!r}: {cn_pat!r}",
                    )
            else:
                cn_rx = re.compile(re.escape(cn_pat))

        ch_filter: set[int] | None = None
        raw_chs = item.get("chapters")
        if isinstance(raw_chs, list):
            parsed_chs: set[int] = set()
            for c in raw_chs:
                if cm.is_strict_int(c) and c >= 1:
                    parsed_chs.add(c)
                elif isinstance(c, str) and re.fullmatch(r"[1-9][0-9]*", c.strip()):
                    parsed_chs.add(int(c.strip()))
                else:
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_PATTERN_CHAPTERS",
                        f"Invalid chapter number in pattern {pid!r}: {c!r}",
                    )
            ch_filter = parsed_chs
        elif isinstance(raw_chs, str) and raw_chs.strip():
            ch_filter = set(cm.parse_chapter_selection(raw_chs))
        elif raw_chs is not None:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_CHAPTERS", f"Pattern {pid!r} 'chapters' must be a list or range string")

        target_side = str(item.get("target_side") or "reader").strip().lower()
        if mode == "vi_to_cn_reverse":
            target_side = "reader"
        if target_side not in {"reader", "source"}:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TARGET_SIDE", f"Pattern {pid!r} has invalid target_side {target_side!r}")

        compiled.append(
            {
                "family_id": fid,
                "pattern_id": pid,
                "mode": mode,
                "pattern": pat_str,
                "regex": rx,
                "cn_pattern": cn_pat,
                "cn_regex": cn_rx,
                "target_side": target_side,
                "chapters": ch_filter,
            }
        )
    return compiled


def _aligned_source_context(
    src_sl: cm.ChapterSlice | None,
    rdr_sl: cm.ChapterSlice,
    hit_rel_idx: int,
    cn_rx: re.Pattern[str] | None,
) -> tuple[list[str], bool]:
    """Retrieve aligned SOURCE_CLEAN sentences strictly on exact CJK anchor or 1:1 paragraph parity."""
    if src_sl is None:
        return [], False
    src_full = src_sl.raw_bytes.decode("utf-8")
    src_paras = _body_paragraphs(src_sl)
    rdr_paras = _body_paragraphs(rdr_sl)
    same_para_count = bool(src_paras and rdr_paras and len(src_paras) == len(rdr_paras))
    mapped_src_para: dict[str, Any] | None = None
    if same_para_count:
        rdr_p_idx = 0
        for i, rp in enumerate(rdr_paras):
            if rp["rel_idx"] <= hit_rel_idx:
                rdr_p_idx = i
        mapped_src_para = src_paras[rdr_p_idx]

    if cn_rx is not None:
        matches = list(cn_rx.finditer(src_full))
        if any(m.start() == m.end() for m in matches):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_CN_PATTERN_REGEX", "Zero-width cn_pattern regex match forbidden")
        if len(matches) == 1:
            return _extract_context_sentences(src_full, needle=matches[0].group(0)), True
        if len(matches) > 1:
            if mapped_src_para is not None and cn_rx.search(mapped_src_para["text"]):
                return _extract_context_sentences(
                    src_full, needle=mapped_src_para["text"][:30], target_line_idx=mapped_src_para["rel_idx"]
                ), True
            return [], False

    if mapped_src_para is not None:
        return _extract_context_sentences(
            src_full, needle=mapped_src_para["text"][:30], target_line_idx=mapped_src_para["rel_idx"]
        ), True

    return [], False


def cmd_sweep_family(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id)
    staging_dir = batch_dir / "staging"

    pattern_path = cm.check_input_path(args.pattern_file, workspace, novel_id=novel_id)
    reader_path = batch_dir / "Reader_CURRENT.txt"
    source_clean_path = batch_dir / "SOURCE_CLEAN.txt"

    input_paths = [pattern_path, reader_path, novel_dir / "NOVEL_PROFILE.json", batch_dir / "BATCH_STATE.json"]
    if source_clean_path.exists():
        input_paths.append(source_clean_path)

    out_path = cm.check_output_path(
        args.out,
        staging_dir,
        workspace,
        novel_id=novel_id,
        input_paths=input_paths,
    )

    patterns = _parse_pattern_file(pattern_path)
    profile = cm.load_novel_profile(workspace, novel_dir)
    _ = cm.load_batch_state(workspace, batch_dir)
    coord_mode: str = profile["coord_mode"]

    rdr_bytes, rdr_full_text = _read_utf8_allow_fffd(reader_path, "Reader_CURRENT.txt")
    rdr_slices = _parse_chapters_for_radar(rdr_bytes, profile, mode="reader")
    rdr_by_ch: dict[int, cm.ChapterSlice] = {}
    for sl in rdr_slices:
        if sl.chapter_num in rdr_by_ch:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "DUPLICATE_CHAPTER_HEADING",
                f"Duplicate chapter heading {sl.chapter_num} in {reader_path.name}",
            )
        rdr_by_ch[sl.chapter_num] = sl
    rdr_ne_map = _build_global_nonempty_map(rdr_full_text)

    needs_reader = any(p["target_side"] == "reader" for p in patterns)
    if needs_reader and not rdr_slices:
        raise cm.NWUError(cm.EXIT_IO, "NO_CHAPTERS_PARSED", f"sweep-family failed closed: 0 chapters parsed from {reader_path}")

    needs_source = any(p["mode"] == "vi_to_cn_reverse" or p["target_side"] == "source" for p in patterns)
    src_by_ch: dict[int, cm.ChapterSlice] = {}
    src_ne_map: dict[int, int] = {}
    if needs_source or source_clean_path.is_file():
        src_bytes, src_full_text = _read_utf8_allow_fffd(source_clean_path, "SOURCE_CLEAN.txt")
        src_slices = _parse_chapters_for_radar(src_bytes, profile, mode="source")
        if needs_source and not src_slices:
            raise cm.NWUError(cm.EXIT_IO, "NO_CHAPTERS_PARSED", f"sweep-family failed closed: 0 chapters parsed from {source_clean_path}")
        for sl in src_slices:
            if sl.chapter_num in src_by_ch:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "DUPLICATE_CHAPTER_HEADING",
                    f"Duplicate chapter heading {sl.chapter_num} in {source_clean_path.name}",
                )
            src_by_ch[sl.chapter_num] = sl
        src_ne_map = _build_global_nonempty_map(src_full_text)

    hits: list[dict[str, Any]] = []
    scanned_chapters: set[int] = set()
    for spec in patterns:
        side_map = src_by_ch if spec["target_side"] == "source" else rdr_by_ch
        side_ne_map = src_ne_map if spec["target_side"] == "source" else rdr_ne_map
        if spec["chapters"] is not None:
            missing_chs = sorted(ch for ch in spec["chapters"] if ch not in side_map)
            if missing_chs:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "SWEEP_CHAPTER_NOT_FOUND",
                    f"Pattern {spec['pattern_id']!r} requested missing chapter(s) {missing_chs} not present in {spec['target_side']}",
                    {"pattern_id": spec["pattern_id"], "missing_chapters": missing_chs, "target_side": spec["target_side"]},
                )
        for ch_id in sorted(side_map.keys()):
            if spec["chapters"] is not None and ch_id not in spec["chapters"]:
                continue
            scanned_chapters.add(ch_id)
            sl = side_map[ch_id]
            ch_full = sl.raw_bytes.decode("utf-8")
            for entry in _chapter_lines_with_coords(sl, side_ne_map):
                ltxt = entry["text"]
                if not ltxt:
                    continue
                for m in spec["regex"].finditer(ltxt):
                    if m.start() == m.end():
                        raise cm.NWUError(
                            cm.EXIT_USAGE,
                            "INVALID_PATTERN_REGEX",
                            f"Zero-width regex match forbidden in pattern {spec['pattern_id']!r}: {spec['pattern']!r}",
                        )
                    matched_text = m.group(0)
                    anchor = _format_anchor(coord_mode, entry["abs_line"], entry["nonempty_idx"], ltxt)
                    ctx_sents = _extract_context_sentences(ch_full, needle=matched_text, target_line_idx=entry["rel_idx"])
                    src_ctx: list[str] | None = None
                    src_aligned: bool | None = None
                    if spec["mode"] == "vi_to_cn_reverse":
                        src_ctx, src_aligned = _aligned_source_context(
                            src_by_ch.get(ch_id),
                            sl,
                            entry["rel_idx"],
                            spec["cn_regex"],
                        )
                    hits.append(
                        {
                            "hit_id": f"HIT_{len(hits) + 1:04d}",
                            "family_id": spec["family_id"],
                            "pattern_id": spec["pattern_id"],
                            "mode": spec["mode"],
                            "chapter_id": ch_id,
                            "coord_mode": coord_mode,
                            "anchor": anchor,
                            "matched_text": matched_text,
                            "context_sentences": ctx_sents[:3],
                            "source_context_sentences": src_ctx[:3] if src_ctx is not None else None,
                            "source_context_aligned": src_aligned,
                            "detail": {
                                "pattern": spec["pattern"],
                                "target_side": spec["target_side"],
                                "abs_line": entry["abs_line"],
                                "nonempty_idx": entry["nonempty_idx"],
                                "span": [m.start(), m.end()],
                                "cn_pattern": spec["cn_pattern"],
                            },
                            "semantic_verdict": None,
                        }
                    )

    out_sha = cm.atomic_write_bytes(out_path, cm.dump_jsonl_bytes(hits), verify_readback=True)
    hits_by_family = dict(sorted(Counter(h["family_id"] for h in hits).items()))

    return {
        "status": "OK",
        "operation": "radar.sweep-family",
        "novel_id": novel_id,
        "batch_id": batch_id,
        "coord_mode": coord_mode,
        "out": str(out_path),
        "out_sha256": out_sha,
        "patterns_evaluated": len(patterns),
        "chapters_scanned": sorted(scanned_chapters),
        "total_hits": len(hits),
        "hits_by_family": hits_by_family,
    }


def cmd_sweep_posted(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Read-only Scope-2 sweep across latest POSTED reader files from CHAPTER_MAP.csv (0 overwrites)."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    profile = cm.load_novel_profile(workspace, novel_dir)
    edition_id = str(getattr(args, "edition", None) or profile["primary_edition_id"]).strip()
    cm.validate_identifier(edition_id, "--edition")

    pattern_path = cm.check_input_path(args.pattern_file, workspace, novel_id=novel_id)
    patterns = _parse_pattern_file(pattern_path)

    wanted_chs: set[int] | None = None
    if getattr(args, "chapters", None):
        wanted_chs = set(cm.parse_chapter_selection(args.chapters))

    cm_rows = cm.read_chapter_map(novel_dir)
    posted_rows: dict[int, dict[str, str]] = {
        int(r["canonical_chapter"]): r
        for r in cm_rows
        if r["edition_id"].casefold() == edition_id.casefold() and r["posted"] == "true"
    }

    file_to_chapters: dict[str, list[int]] = {}
    unreadable_chapters: list[dict[str, Any]] = []
    for ch in sorted(posted_rows):
        if wanted_chs is not None and ch not in wanted_chs:
            continue
        rel = str(posted_rows[ch].get("posted_reader_relpath") or "").strip()
        if not rel:
            unreadable_chapters.append({"chapter_id": ch, "reason": "no_posted_reader_relpath"})
            continue
        file_to_chapters.setdefault(rel, []).append(ch)

    hits: list[dict[str, Any]] = []
    scanned_chapters: list[int] = []
    scanned_files: list[str] = []
    protected_posted_paths: list[Path] = []
    for rel, ch_list in sorted(file_to_chapters.items()):
        try:
            fp = cm.assert_no_junction_escape(novel_dir / rel, novel_dir)
        except cm.NWUError:
            for ch in ch_list:
                unreadable_chapters.append({"chapter_id": ch, "file": rel, "reason": "path_containment_violation"})
            continue
        protected_posted_paths.append(fp)
        if not fp.is_file():
            for ch in ch_list:
                unreadable_chapters.append({"chapter_id": ch, "file": rel, "reason": "file_missing"})
            continue
        scanned_files.append(rel)
        rdr_bytes, rdr_full_text = _read_utf8_allow_fffd(fp, rel)
        rdr_slices = {sl.chapter_num: sl for sl in _parse_chapters_for_radar(rdr_bytes, profile, mode="reader")}
        rdr_ne_map = _build_global_nonempty_map(rdr_full_text)
        for ch in ch_list:
            sl = rdr_slices.get(ch)
            if sl is None:
                unreadable_chapters.append({"chapter_id": ch, "file": rel, "reason": "chapter_missing_in_file"})
                continue
            expected_sha = str(posted_rows[ch].get("chapter_byte_sha256") or "").strip().lower()
            if expected_sha and sl.sha256.lower() != expected_sha:
                unreadable_chapters.append(
                    {
                        "chapter_id": ch,
                        "file": rel,
                        "reason": "sha_drift",
                        "expected_sha256": expected_sha,
                        "actual_sha256": sl.sha256,
                    }
                )
                continue
            scanned_chapters.append(ch)
            ch_full = sl.raw_bytes.decode("utf-8", errors="replace")
            for spec in patterns:
                if spec["chapters"] is not None and ch not in spec["chapters"]:
                    continue
                for entry in _chapter_lines_with_coords(sl, rdr_ne_map):
                    ltxt = entry["text"]
                    if not ltxt:
                        continue
                    for m in spec["regex"].finditer(ltxt):
                        if m.start() == m.end():
                            raise cm.NWUError(
                                cm.EXIT_USAGE,
                                "INVALID_PATTERN_REGEX",
                                f"Zero-width regex match forbidden in pattern {spec['pattern_id']!r}: {spec['pattern']!r}",
                            )
                        matched_text = m.group(0)
                        ctx_sents = _extract_context_sentences(ch_full, needle=matched_text, target_line_idx=entry["rel_idx"])
                        hits.append(
                            {
                                "hit_id": f"POSTED_HIT_{len(hits) + 1:04d}",
                                "advisory": True,
                                "read_only": True,
                                "edition_id": edition_id,
                                "family_id": spec["family_id"],
                                "pattern_id": spec["pattern_id"],
                                "chapter_id": ch,
                                "file": rel,
                                "line": entry["rel_idx"] + 1,
                                "abs_line": entry["abs_line"],
                                "matched_text": matched_text,
                                "match_pattern": spec["pattern"],
                                "before": ltxt,
                                "context_sentences": ctx_sents[:3],
                            }
                        )

    out_str: str | None = None
    out_sha: str | None = None
    if getattr(args, "out", None):
        st_root = novel_dir / "staging"
        st_root.mkdir(parents=True, exist_ok=True)
        out_path = cm.check_output_path(
            args.out,
            st_root,
            workspace,
            novel_id=novel_id,
            input_paths=[pattern_path, *protected_posted_paths],
        )
        for pfp in protected_posted_paths:
            if cm.paths_equal(out_path, pfp):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "FORBIDDEN_OUTPUT_PATH",
                    f"sweep-posted --out cannot overwrite POSTED reader artifact: {pfp}",
                )
        report_bytes = cm.dump_jsonl_bytes(hits)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_rep = out_path.parent / f".{out_path.name}.stage.{os.getpid()}.{cm.sha256_bytes(report_bytes)[:8]}"
        try:
            out_sha = cm.atomic_write_bytes(tmp_rep, report_bytes, verify_readback=True)
            try:
                os.link(tmp_rep, out_path)
            except FileExistsError as exc:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "OUTPUT_ALREADY_EXISTS",
                    f"Refusing to overwrite existing file at sweep-posted --out: {out_path}",
                ) from exc
        finally:
            try:
                if tmp_rep.exists():
                    tmp_rep.unlink()
            except OSError:
                pass
        out_str = str(out_path)

    return {
        "status": "OK",
        "operation": "radar.sweep-posted",
        "read_only": True,
        "advisory_only": True,
        "novel_id": novel_id,
        "edition_id": edition_id,
        "scanned_files": scanned_files,
        "scanned_chapters": sorted(scanned_chapters),
        "unreadable_or_unlinked_chapters": unreadable_chapters,
        "total_hits": len(hits),
        "out": out_str,
        "out_sha256": out_sha,
        "hits": hits if out_str is None else hits[:50],
    }


# ---------------------------------------------------------------------------
# CLI Argument Parser & Entrypoint
# ---------------------------------------------------------------------------

def compact_radar_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Lossless worker-facing W4 radar view: versioned envelope avoids any key collision with original records."""
    out: list[dict[str, Any]] = []
    for rec in records:
        if "_radar_compact_v" in rec or "_wrapped" in rec:
            out.append({"_radar_compact_v": 1, "_wrapped": True, "record": dict(rec)})
            continue
        cr = dict(rec)
        det = cr.get("detail")
        if (
            isinstance(det, dict)
            and "context_sentences" in cr
            and "reader_context_sentences" in det
            and det.get("reader_context_sentences") == cr.get("context_sentences")
        ):
            d2 = dict(det)
            d2.pop("reader_context_sentences", None)
            cr["detail"] = d2
            cr["_radar_compact_v"] = 1
        out.append(cr)
    return out


def expand_compact_radar_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Exact 100% lossless roundtrip restoration for compact worker-facing W4 radar view."""
    out: list[dict[str, Any]] = []
    for rec in records:
        if rec.get("_radar_compact_v") == 1 and rec.get("_wrapped") is True and isinstance(rec.get("record"), dict):
            out.append(dict(rec["record"]))
            continue
        rr = dict(rec)
        if rr.pop("_radar_compact_v", None) == 1:
            det = rr.get("detail")
            if isinstance(det, dict) and "context_sentences" in rr:
                d2 = dict(det)
                d2["reader_context_sentences"] = rr["context_sentences"]
                rr["detail"] = d2
        out.append(rr)
    return out


def cmd_compact_view(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id)
    in_p = cm.check_input_path(args.input, workspace, novel_id=novel_id)
    out_p = cm.check_output_path(args.out, batch_dir / "staging", workspace, novel_id=novel_id, input_paths=[in_p])
    raw_bytes = cm.read_bytes_strict(in_p)
    records = [cm.strict_json_loads(ln) for ln in raw_bytes.decode("utf-8").splitlines() if ln.strip()]
    if getattr(args, "chapters", None):
        chs = cm.parse_chapter_selection(args.chapters)
        ch_set = set(chs)
        records = [r for r in records if r.get("chapter_id") in ch_set]
    compact = compact_radar_records(records)
    comp_bytes = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in compact).encode("utf-8")
    out_sha = cm.atomic_write_bytes(out_p, comp_bytes, verify_readback=True)
    return {
        "status": "OK",
        "operation": "radar.compact-view",
        "novel_id": novel_id,
        "batch_id": batch_id,
        "record_count": len(compact),
        "input_bytes": len(raw_bytes),
        "output_bytes": len(comp_bytes),
        "out": str(out_p),
        "out_sha256": out_sha,
    }


def build_parser() -> cm.NWUArgumentParser:
    p = cm.NWUArgumentParser(prog="radar.py", description="NWU Layer-1 W4 Radar & Layer-3 Family Sweeper Helper")
    cm.add_global_flags(p)
    sub = p.add_subparsers(dest="subcommand", required=True)

    sp = sub.add_parser("scan")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--out", required=True)

    sp = sub.add_parser("sweep-family")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", default=None)
    sp.add_argument("--pattern-file", required=True)
    sp.add_argument("--out", default=None)
    sp.add_argument("--posted-history", action="store_true", help="Read-only scan across POSTED chapters from CHAPTER_MAP.csv")
    sp.add_argument("--edition", default=None)
    sp.add_argument("--chapters", default=None)

    sp = sub.add_parser("sweep-posted")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--pattern-file", required=True)
    sp.add_argument("--edition", default=None)
    sp.add_argument("--chapters", default=None)
    sp.add_argument("--out", default=None)

    sp = sub.add_parser("compact-view")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--in", dest="input", required=True)
    sp.add_argument("--out", required=True)
    sp.add_argument("--chapters", default=None)

    return p


def _dispatch(argv: list[str]) -> tuple[dict[str, Any], bool]:
    parser = build_parser()
    args = parser.parse_args(argv)
    workspace = cm.resolve_workspace_root(args.workspace)
    as_json = bool(getattr(args, "json", False))

    if args.subcommand == "sweep-posted":
        with cm.helper_system_lease(workspace, "radar.sweep-posted"):
            return cmd_sweep_posted(workspace, args), as_json
    if args.subcommand == "sweep-family" and bool(getattr(args, "posted_history", False)):
        if not args.batch:
            with cm.helper_system_lease(workspace, "radar.sweep-posted"):
                return cmd_sweep_posted(workspace, args), as_json
        if not args.out:
            raise cm.NWUError(cm.EXIT_USAGE, "CLI_USAGE_ERROR", "sweep-family with --batch requires --out.")
        with cm.helper_system_lease(workspace, "radar.sweep-family"):
            fam_res = cmd_sweep_family(workspace, args)
            posted_args = argparse.Namespace(**vars(args))
            posted_args.out = None
            fam_res["posted_history"] = cmd_sweep_posted(workspace, posted_args)
            return fam_res, as_json
    if args.subcommand == "sweep-family" and (not args.batch or not args.out):
        raise cm.NWUError(cm.EXIT_USAGE, "CLI_USAGE_ERROR", "sweep-family requires --batch and --out unless --posted-history is set.")
    handlers = {
        "scan": cmd_scan,
        "sweep-family": cmd_sweep_family,
        "compact-view": cmd_compact_view,
    }
    with cm.helper_system_lease(workspace, f"radar.{args.subcommand}"):
        return handlers[args.subcommand](workspace, args), as_json


def main(argv: list[str] | None = None) -> int:
    return cm.run_cli_main(_dispatch, argv)


if __name__ == "__main__":
    sys.exit(main())
