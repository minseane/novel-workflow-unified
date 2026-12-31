"""NWU Helper 5: radar.py — Deterministic Layer-1 W4 Radar & Layer-3 Candidate Sweeper.

100% Python 3 stdlib, Windows UTF-8 explicit I/O, novel-agnostic.
Implements subcommands from workflow/helpers/CLI_INTERFACE.md:
  scan, sweep-family
"""

from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from workflow.helpers.terms import normalize_watch, review_terms, old_names, validate_master, watch_rows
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
    ("fullwidth_cjk_punct", re.compile(r"[\uff1f\uff01，。；：、￥％]")),
    ("empty_parens_artifact", re.compile(r"(?:(?<!\w)\(\s*\)|\uff08\s*\uff09)")),
)

_ARABIC_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?<!\d[.,])"
    r"(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?)"
    r"(?![A-Za-z0-9_]|[.,]\d)"
)
_VI_TY_RE = re.compile(
    r"(?<!\w)(?<!\d[.,])(?!(?:0[.,]\d+)\b)(?:\d+(?:[.,]\d+)*|một|hai|ba|bốn|tư|năm|sáu|bảy|tám|chín|mười|chục|trăm|vài|mấy|hơn|gần|nửa)"
    r"[ \t]*t[ỷỉ]\b(?![ \t]+(?:lệ|số|trọng|suất|phú|mỉ|thí|dụ|như|muội|đệ)\b)"
)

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
_PREFIX_ATTACHED_VI_CHAPTER_RE = re.compile(
    r"^\s*(?:【[^】]+】|\[[^\]]+\]|\([^)]+\)|[「『“\"])\s*(?:Chương|Hồi)\s+[0-9]+\s*(?:[:.\-–—]|$)",
    re.IGNORECASE,
)
_SECTION_MARKER_RE = re.compile(r"^\s*第\s*[0-9一二三四五六七八九十百千万萬零〇两兩]+\s*节")
_UNANCHORED_CN_HEADING_RE = re.compile(r"第\s*[0-9一二三四五六七八九十百千万萬零〇两兩]+\s*章")
_UNANCHORED_VI_HEADING_RE = re.compile(r"(?:chương|hồi|quyển|tiết)\s+[0-9]+(?:\s*[:.\-–—]|\s|$)", re.IGNORECASE)
_LATIN_OR_DIGIT_CLASS = r"[A-Za-z0-9_\u00c0-\u024f\u1e00-\u1eff\u0300-\u036f]"
_LATIN_OR_DIGIT_CHAR_RE = re.compile(_LATIN_OR_DIGIT_CLASS)


from workflow.helpers.terms import project, scoped_notes

from functools import lru_cache


@lru_cache(maxsize=32768)
def _compile_term_rx(term: str, *, case_insensitive: bool = False) -> re.Pattern[str]:
    """Compile a boundary-aware regex for glossary/watchlist terms.

    Enforces non-Latin/non-digit boundaries on ends that start/end with Latin letters or digits
    (preventing '666' matching '1666' or 'An' matching 'bàn') while letting CJK terms match
    naturally inside unspaced CJK text (and letting '666' match '666走了').
    """
    pat = re.escape(term)
    if term and _LATIN_OR_DIGIT_CHAR_RE.fullmatch(term[0]):
        pat = rf"(?<!{_LATIN_OR_DIGIT_CLASS})" + pat
    if term and _LATIN_OR_DIGIT_CHAR_RE.fullmatch(term[-1]):
        pat = pat + rf"(?!{_LATIN_OR_DIGIT_CLASS})"
    flags = re.IGNORECASE if case_insensitive else 0
    return re.compile(pat, flags)


def _resolve_target_reader(batch_dir: Path, use_draft: bool) -> tuple[Path, str]:
    """Resolve active target Reader file: cm.w4_target(batch_dir) on --draft, else Reader_CURRENT.txt."""
    if use_draft:
        target = Path(cm.w4_target(batch_dir))
        target = cm.assert_no_junction_escape(target, batch_dir)
        try:
            label = target.relative_to(batch_dir).as_posix()
        except ValueError:
            label = target.name
        return target, label
    return batch_dir / "Reader_CURRENT.txt", "Reader_CURRENT.txt"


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
        stripped = line_text if mode == "source" else cm._strip_hako_prefix(line_text, hako_prefix)
        is_false = any(g.search(line_text) or g.search(stripped) for g in false_guards)
        matched = not is_false and (heading_rx.search(stripped) is not None or
                                    mode != "source" and cm.VI_CHAPTER_HEADING_RE.match(stripped) is not None)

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


@lru_cache(maxsize=2)
def _sentence_index(text):
    # Scan each source/reader chapter once, even for many glossary hits.
    raw_lines = re.split(r"\r\n?|\n", text)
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

    return raw_lines, sentences, line_to_sent_indices


def _extract_context_sentences(text: str, needle: str | None = None, target_line_idx: int | None = None, column: int | None = None) -> list[str]:
    """Extract 2-3 context sentences centered on target line index first, falling back to needle."""
    raw_lines, sentences, line_to_sent_indices = _sentence_index(text)
    if not sentences:
        return []
    if len(sentences) <= 3:
        return sentences

    hit_idx: int | None = None
    if target_line_idx is not None:
        line_sents = line_to_sent_indices.get(target_line_idx)
        if line_sents:
            if column is not None:
                index = sum(1 for m in _SENTENCE_SPLIT_RE.finditer(raw_lines[target_line_idx]) if m.end() <= column)
                hit_idx = line_sents[min(index, len(line_sents) - 1)]
            elif needle:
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
                    "raw_text": entry["text"],
                }
            )
    return paras


def _build_protected_by_line(
    nk_records: list[dict[str, Any]],
    chapter: cm.ChapterSlice,
) -> dict[int, list[str]]:
    """Index cm.protected_spans(records, chapter) by 1-based absolute line number."""
    by_line: dict[int, list[str]] = {}
    for abs_line, span_text in cm.protected_spans(nk_records, chapter):
        if span_text:
            by_line.setdefault(int(abs_line), []).append(str(span_text))
    return by_line


def _is_span_protected(
    line_protected: list[str],
    line_text: str,
    match_span: tuple[int, int],
) -> bool:
    """Return True iff match_span [start, end) is fully contained in a protected span on this exact line."""
    if not line_protected:
        return False
    m_start, m_end = match_span
    if m_start < 0 or m_end <= m_start:
        return False
    for span in line_protected:
        if not span:
            continue
        pos = 0
        while True:
            idx = line_text.find(span, pos)
            if idx < 0:
                break
            if idx <= m_start and m_end <= idx + len(span):
                return True
            pos = idx + 1
    return False


def _mask_protected_line(line_text: str, line_protected: list[str], *, fill: str = " ") -> str:
    """Mask exact protected spans with one fill character per position (preserving indices & leaving adjacent text intact)."""
    if not line_protected or not line_text:
        return line_text
    chars = list(line_text)
    for span in line_protected:
        if not span:
            continue
        pos = 0
        while True:
            idx = line_text.find(span, pos)
            if idx < 0:
                break
            for k in range(idx, idx + len(span)):
                chars[k] = fill
            pos = idx + 1
    return "".join(chars)


def _unanchored_heading_probe(raw_heading_pat: str) -> re.Pattern[str]:
    """Derive an unanchored version of profile chapter_heading_regex for guarded false-heading checks."""
    pat = raw_heading_pat.strip()
    if pat.startswith(r"\A"):
        pat = pat[2:]
    elif pat.startswith("^"):
        pat = pat[1:]
    if pat.endswith(r"\Z"):
        pat = pat[:-2]
    elif pat.endswith("$"):
        pat = pat[:-1]
    if not pat:
        return _UNANCHORED_CN_HEADING_RE
    try:
        return re.compile(pat)
    except re.error:
        return _UNANCHORED_CN_HEADING_RE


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


def _number_key(token: str) -> str:
    # Only remove complete thousands groups. Keep the fractional part.
    if re.fullmatch(r"0[.,]\d+", token):
        return token.replace(",", ".")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", token):
        token = token.replace(".", "")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", token):
        token = token.replace(",", "")
    return token.replace(",", ".")


def _match_scaled_numbers(source, reader, src_nums, cn_values):
    """Credit each matching conversion once, including Vietnamese decimal commas."""
    units = {"tỷ": 10**9, "tỉ": 10**9, "triệu": 10**6, "vạn": 10000, "nghìn": 1000, "ngàn": 1000}
    amounts = {}
    for match in _ARABIC_NUM_RE.finditer(reader):
        key = _number_key(match[1])
        unit = re.match(r"[ \t]*(triệu|nghìn|ngàn|vạn|tỷ|tỉ)\b", reader[match.end():match.end()+20])
        value = Decimal(key) * (units[unit[1]] if unit else 1)
        amounts.setdefault(value, []).append(key)

    for match in _ARABIC_NUM_RE.finditer(source):
        scale = re.match(r"[ \t]*([万萬亿億])", source[match.end():match.end()+12])
        if scale:
            key = _number_key(match[1])
            value = Decimal(key) * (10000 if scale[1] in "万萬" else 10**8)
            if amounts.get(value):
                src_nums[key] -= 1
                src_nums[amounts[value].pop()] += 1

    # Consume each parsed amount once, including shorthand such as 一万五.
    for raw, count in cn_values.items():
        matches = amounts.get(Decimal(raw), [])
        for _ in range(min(count, len(matches))):
            cn_values[raw] -= 1
            src_nums[matches.pop()] += 1


def _extract_source_cn_numeric_values(src_text: str) -> Counter[str]:
    """Read prose quantities once, including 三百五, 一万五 and 一百零五亿."""
    vals: Counter[str] = Counter()
    for m in _CN_NUM_SEQ_RE.finditer(src_text):
        raw = m.group()
        after = src_text[m.end():m.end()+1]
        start = m.start()
        while start and src_text[start - 1] in " \t":
            start -= 1
        digit_before = start > 0 and src_text[start - 1].isdigit()
        if raw in ("万", "萬") and digit_before:
            continue  # The Arabic branch already handles 3万.
        if raw in ("千万", "千萬") and not digit_before and after and after in "别別不莫要可":
            continue
        val = cm.chinese_numeral_to_int(raw, colloquial_shorthand=True)
        if val is not None:
            if after in ("亿", "億"):
                val *= 10**8
            vals[str(val)] += 1
    return vals


# ---------------------------------------------------------------------------
# Subcommand 1: scan
# ---------------------------------------------------------------------------

def _dialogue_alerts(lines, pairs):
    """Body only. A continued speech may start a new paragraph without closing."""
    nonblank = ((i, s.lstrip()) for i, s in enumerate(lines) if s.strip())
    current = next(nonblank, None)
    while current:
        i, text = current
        current = next(nonblank, None)
        following = current[1] if current else ""
        for op, cl in pairs:
            diff = text.count(op) - text.count(cl)
            if diff < 0:
                yield i, "dangling_close", op + cl
            elif diff > 0 and not following.startswith(op) and cl not in following:
                yield i, "unclosed_open_orphan", op + cl


def cmd_scan(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id)
    staging_dir = batch_dir / "staging"

    use_draft = bool(getattr(args, "draft", False))
    chapters_arg = getattr(args, "chapters", None)
    requested_chapters: set[int] | None = (
        set(cm.parse_chapter_selection(chapters_arg)) if chapters_arg else None
    )

    source_clean_path = batch_dir / "SOURCE_CLEAN.txt"
    raw0_path = batch_dir / "RAW0.txt"
    reader_path, reader_label = _resolve_target_reader(batch_dir, use_draft)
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
        input_paths=[*input_paths, staging_dir/"W4.txt", staging_dir/"W4.json"],
    )

    profile = cm.load_novel_profile(workspace, novel_dir)
    bs_doc = cm.load_batch_state(workspace, batch_dir) if (batch_dir/"BATCH_STATE.json").exists() else {}
    coord_mode: str = profile["coord_mode"]
    hako_prefix: str = profile.get("reader_prefix_rule", {}).get("hako_prefix", "*** ")

    # Fail closed (exit 6) on missing/unreadable/empty SOURCE_CLEAN or target Reader
    src_bytes, src_text = _read_utf8_allow_fffd(source_clean_path, "SOURCE_CLEAN.txt")
    rdr_bytes, rdr_text = _read_utf8_allow_fffd(reader_path, reader_label)

    raw0_bytes: bytes | None = None
    raw0_text: str | None = None
    if raw0_path.is_file():
        raw0_bytes, raw0_text = _read_utf8_allow_fffd(raw0_path, "RAW0.txt")

    # Optional BATCH_GLOSSARY.json
    glossary_terms: list[dict[str, Any]] = []
    master_path = cm.assert_no_junction_escape(novel_dir / "MASTER_GLOSSARY.json", novel_dir)
    master = cm.read_json_file(master_path) if master_path.is_file() else {"terms":[]}
    master_rows = master["terms"]
    v2 = master.get("schema_version") == 2
    if v2:
        errors = validate_master(workspace, novel_dir, master)
        if errors:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_MASTER_GLOSSARY", str(errors[0]))
    if not v2 and not master_rows and not bs_doc.get("delivery_id") and batch_glossary_path.is_file():
        bg_doc = cm.read_json_file(batch_glossary_path, exit_on_bad_json=cm.EXIT_USAGE)
        bg_errs = vs.validate_batch_glossary_invariants(bg_doc)
        if bg_errs:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "INVALID_BATCH_GLOSSARY",
                f"BATCH_GLOSSARY.json invalid: {bg_errs[0]}",
                {"errors": bg_errs},
            )
        glossary_terms = list(bg_doc.get("terms", []))

    legacy_glossary = glossary_terms

    # Optional NEGATIVE_KEEP.jsonl (line/span scope resolved per chapter via cm.protected_spans)
    nk_records = scoped_notes(cm.read_negative_keep(workspace, novel_dir),bs_doc)

    # Parse chapter slices (fail closed if either SOURCE_CLEAN.txt or target Reader parses 0 chapters)
    src_slices = _parse_chapters_for_radar(src_bytes, profile, mode="source")
    rdr_slices = _parse_chapters_for_radar(rdr_bytes, profile, mode="reader")
    if not src_slices or not rdr_slices:
        raise cm.NWUError(
            cm.EXIT_IO,
            "NO_CHAPTERS_PARSED",
            f"Radar scan failed closed: parsed {len(src_slices)} source chapter(s) and {len(rdr_slices)} reader chapter(s) from {reader_label}",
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
            f"Duplicate chapter headings in {reader_label}: {sorted(set(rdr_dup_chs))}",
        )

    raw0_by_ch: dict[int, cm.ChapterSlice] = {}
    raw0_dup_chs: list[int] = []
    if raw0_slices is not None:
        for sl in raw0_slices:
            if sl.chapter_num in raw0_by_ch:
                raw0_dup_chs.append(sl.chapter_num)
            else:
                raw0_by_ch[sl.chapter_num] = sl

    src_ch_set = set(src_by_ch.keys())
    rdr_ch_set = set(rdr_by_ch.keys())
    raw0_ch_set = set(raw0_by_ch.keys()) if raw0_slices is not None else None

    excluded_chs: set[int] = {
        int(c) for c in (bs_doc.get("excluded_chapters") or []) if cm.is_strict_int(c)
    }
    for k_ch, st_val in (bs_doc.get("chapters") or {}).items():
        if isinstance(st_val, dict) and st_val.get("state") == "excluded" and re.fullmatch(r"[1-9][0-9]*", str(k_ch)):
            excluded_chs.add(int(k_ch))

    # Determine strict scan scope (never treat chapters outside --chapters or a subset --draft as deleted)
    if use_draft:
        allowed = cm.draft_scope(batch_dir)
        if allowed is not None:
            if requested_chapters is not None and not requested_chapters <= allowed:
                raise cm.NWUError(cm.EXIT_CONFLICT, "CHAPTER_OUT_OF_W4_SCOPE", str(sorted(requested_chapters-allowed)))
            if requested_chapters is None:
                requested_chapters = allowed
    if requested_chapters is not None:
        scope_chapters = set(requested_chapters)
        missing_in_target = sorted((scope_chapters & src_ch_set) - rdr_ch_set)
        missing_in_source = sorted(scope_chapters - src_ch_set)
        extra_in_target = sorted((scope_chapters & rdr_ch_set) - src_ch_set)
    elif use_draft:
        scope_chapters = set(rdr_ch_set)
        missing_in_target = []
        missing_in_source = []
        extra_in_target = sorted(rdr_ch_set - src_ch_set)
    else:
        expected_src = src_ch_set - excluded_chs
        scope_chapters = expected_src | rdr_ch_set
        missing_in_target = sorted(expected_src - rdr_ch_set)
        missing_in_source = []
        extra_in_target = sorted(rdr_ch_set - src_ch_set)

    candidates: list[dict[str, Any]] = []

    watch_groups = {}
    def emit(
        kind: str,
        chapter_id: int | None,
        anchor: str,
        context_sentences: list[str],
        detail: dict[str, Any],
        message: str = "",
    ) -> None:
        canonical_type = "watchlist_hit" if kind == "w4_watchlist_hit" else kind
        if canonical_type == "glossary_longest_match":
            # Already centered at the validated occurrence. Keep the source label.
            context_sentences = [s[:120] for s in context_sentences[:1]]
        elif canonical_type in {"watchlist_hit","inconsistent"}:
            # Keep the actual hit rather than the neighbouring sentence at index zero.
            needles = [detail.get(k) for k in ("earlier_form","expected_target","term_cn","source_variant")]
            for key in ("reader_context_sentences","source_context_sentences"):
                detail.pop(key,None)
            source_line = detail.pop("source_line_text","")
            target_line = detail.pop("line_text","")
            if canonical_type=="watchlist_hit":
                context_sentences = [target_line or source_line]
            example = next((s for s in context_sentences if any(t and t in s for t in needles)),
                           target_line or source_line or next(iter(context_sentences),""))
            start = max(0,next((example.find(t) for t in needles if t and t in example),0)-40)
            context_sentences = [example[start:start+120]] if example else []
        msg = message.strip() if isinstance(message, str) and message.strip() else canonical_type
        if canonical_type in {"watchlist_hit","strays"}:
            key = (canonical_type,chapter_id,msg,detail.get("canonical_id"),detail.get("branch"),
                   detail.get("term_cn"),detail.get("expected_target"),detail.get("target_present_in_reader"),
                   detail.get("file"),tuple((v["token"],v["reason"]) for v in detail.get("stray_tokens",[])))
            if key in watch_groups:
                where = dict(anchor=anchor)
                if detail.get("target_unlocated"):
                    where["target_unlocated"] = True
                if "source_line" in detail:
                    where.update(source_line=detail["source_line"], occurrences=detail["line_occurrences"])
                watch_groups[key].setdefault("additional_anchors",[]).append(where)
                return
            watch_groups[key] = detail
            context_sentences = [line[:180] for line in context_sentences[:1]]
            if "line_text" in detail:
                detail["line_text"] = detail["line_text"][:180]
        if canonical_type=="watchlist_hit":
            msg = f"Check {detail['term_cn']} in context"
        candidates.append(
            {
                "candidate_id": f"RAD_{len(candidates) + 1:04d}",
                "kind": canonical_type,
                "type": canonical_type,
                "chapter_id": chapter_id,
                "coord_mode": coord_mode,
                "anchor": anchor,
                "message": msg,
                "context_sentences": context_sentences[:3],
                "detail": detail,
                "semantic_verdict": None,
            }
        )

    # -----------------------------------------------------------------------
    # Pre-Check 7: NEGATIVE_KEEP drift check (strictly within scope_chapters)
    # -----------------------------------------------------------------------
    for nk in nk_records:
        nk_ch = int(nk["chapter_id"])
        if nk_ch not in scope_chapters:
            continue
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
            intact = bool(cm.protected_spans([nk], sl))
            ctx_target_rel = 0
            if line_m:
                rel = int(line_m[1]) - sl.start_line
                if 0 <= rel <= sl.end_line - sl.start_line:
                    ctx_target_rel = rel
                    if nk.get("scope") == "chapter":
                        intact = src_exact in full_ch_text.splitlines()[rel]
            if not intact:
                emit(
                    "negative_keep_drift",
                    nk_ch,
                    nk.get("anchor_ref") or _format_anchor(coord_mode, sl.start_line, rdr_ne_map.get(sl.start_line), sl.heading_line),
                    _extract_context_sentences(full_ch_text, target_line_idx=ctx_target_rel),
                    {
                        "file": reader_label,
                        "type": nk.get("type", ""),
                        "source_exact": src_exact,
                        "anchor_ref": nk.get("anchor_ref", ""),
                        "verdict_tag": nk.get("verdict_tag", ""),
                        "reason": nk["reason"],
                        "scope": nk["scope"],
                    },
                    message=f"Exception drifted in {reader_label}: missing {src_exact!r} at {anchor_ref or f'C{nk_ch}'}",
                )

    # -----------------------------------------------------------------------
    # Check 1: Chapter boundary, false_heading_guards[] hits & count mismatch
    # -----------------------------------------------------------------------
    heading_pattern = re.compile(profile["chapter_heading_regex"])
    unanchored_heading_rx = _unanchored_heading_probe(profile["chapter_heading_regex"])
    compiled_guards = [
        (g["guard_id"], re.compile(g["pattern"]), g["reason"])
        for g in profile.get("false_heading_guards", [])
    ]

    def _looks_like_heading(line_text: str) -> bool:
        stripped = cm._strip_hako_prefix(line_text, hako_prefix)
        return bool(
            heading_pattern.search(line_text)
            or heading_pattern.search(stripped)
            or unanchored_heading_rx.search(line_text)
            or _UNANCHORED_CN_HEADING_RE.search(line_text)
            or cm.VI_CHAPTER_HEADING_RE.match(stripped)
            or _UNANCHORED_VI_HEADING_RE.search(stripped)
        )

    def _scan_guards_and_anomalies(
        file_label: str,
        slices: list[cm.ChapterSlice],
        ne_map: dict[int, int] | None,
    ) -> None:
        if not slices:
            return
        # Detect non-monotonic chapter numbers (classic symptom of unguarded false heading inside body)
        for idx_s in range(1, len(slices)):
            prev_sl = slices[idx_s - 1]
            cur_sl = slices[idx_s]
            if cur_sl.chapter_num <= prev_sl.chapter_num:
                report_ch: int | None = None
                if prev_sl.chapter_num in scope_chapters:
                    report_ch = prev_sl.chapter_num
                elif cur_sl.chapter_num in scope_chapters:
                    report_ch = cur_sl.chapter_num
                if report_ch is not None:
                    cur_full = cur_sl.raw_bytes.decode("utf-8")
                    emit(
                        "chapter_boundary_anomaly",
                        report_ch,
                        _format_anchor(coord_mode, cur_sl.start_line, (ne_map or {}).get(cur_sl.start_line), cur_sl.heading_line),
                        _extract_context_sentences(cur_full, needle=cur_sl.heading_line, target_line_idx=0),
                        {
                            "file": file_label,
                            "anomaly": "non_monotonic_chapter_heading",
                            "previous_chapter": prev_sl.chapter_num,
                            "parsed_chapter": cur_sl.chapter_num,
                            "line_text": cur_sl.heading_line,
                        },
                        message=(
                            f"Non-monotonic heading C{cur_sl.chapter_num} after C{prev_sl.chapter_num} "
                            f"in {file_label} (possible false heading: {cur_sl.heading_line!r})"
                        ),
                    )

        for sl in slices:
            if sl.chapter_num not in scope_chapters:
                continue
            ch_full = sl.raw_bytes.decode("utf-8")
            for entry in _chapter_lines_with_coords(sl, ne_map):
                ltxt = entry["text"]
                if not ltxt.strip():
                    continue
                guard_matched = False
                for gid, grx, greason in compiled_guards:
                    if (grx.search(ltxt) or (file_label != "SOURCE_CLEAN.txt" and
                                             grx.search(cm._strip_hako_prefix(ltxt, hako_prefix)))) and _looks_like_heading(ltxt):
                        guard_matched = True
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
                            message=f"False heading guard {gid} matched in {file_label}: {greason}",
                        )
                if not entry["is_heading"] and not guard_matched:
                    if file_label == "SOURCE_CLEAN.txt":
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
                                message=f"Prefix-attached chapter heading inside body of {file_label}",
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
                                message=f"Section marker inside chapter body of {file_label}",
                            )
                    else:
                        if _PREFIX_ATTACHED_VI_CHAPTER_RE.match(ltxt):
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
                                message=f"Prefix-attached or quoted false heading inside body of {file_label}",
                            )

    _scan_guards_and_anomalies("SOURCE_CLEAN.txt", src_slices, src_ne_map)
    _scan_guards_and_anomalies(reader_label, rdr_slices, rdr_ne_map)

    if missing_in_target or extra_in_target or missing_in_source:
        first_ch = (
            missing_in_target[0]
            if missing_in_target
            else (extra_in_target[0] if extra_in_target else missing_in_source[0])
        )
        ctx_text = (
            src_by_ch[first_ch].raw_bytes.decode("utf-8")
            if first_ch in src_by_ch
            else (rdr_by_ch[first_ch].raw_bytes.decode("utf-8") if first_ch in rdr_by_ch else rdr_text)
        )
        anchor_sl = rdr_by_ch.get(first_ch) or src_by_ch.get(first_ch)
        anchor_line = anchor_sl.start_line if anchor_sl is not None else 1
        anchor_ne = (rdr_ne_map.get(anchor_line) if first_ch in rdr_by_ch else src_ne_map.get(anchor_line)) or 1
        anchor_quote = anchor_sl.heading_line if anchor_sl is not None else "L1"
        pair_label = f"SOURCE_CLEAN<->{reader_label}"
        emit(
            "chapter_boundary_mismatch",
            first_ch,
            _format_anchor(coord_mode, anchor_line, anchor_ne, anchor_quote),
            _extract_context_sentences(ctx_text),
            {
                "file": reader_label,
                "pair": pair_label,
                "source_count": len(src_slices),
                "reader_count": len(rdr_slices),
                "missing_in_reader": missing_in_target,
                "missing_in_source": missing_in_source,
                "extra_in_reader": extra_in_target,
                "source_duplicates": sorted(set(src_dup_chs)),
                "reader_duplicates": sorted(set(rdr_dup_chs)),
            },
            message=(
                f"Chapter boundary mismatch ({pair_label}): "
                f"missing_in_reader={missing_in_target}, extra_in_reader={extra_in_target}"
                + (f", missing_in_source={missing_in_source}" if missing_in_source else "")
            ),
        )

    if not use_draft and requested_chapters is None and raw0_ch_set is not None:
        scoped_raw0 = raw0_ch_set & scope_chapters
        scoped_src = src_ch_set & scope_chapters
        scoped_rdr = rdr_ch_set & scope_chapters
        if scoped_raw0 != scoped_src or scoped_raw0 != scoped_rdr or raw0_dup_chs:
            missing_vs_src = sorted(scoped_src - scoped_raw0)
            extra_vs_src = sorted(scoped_raw0 - scoped_src)
            missing_vs_rdr = sorted(scoped_raw0 - scoped_rdr)
            extra_vs_rdr = sorted(scoped_rdr - scoped_raw0)
            ref_ch = (missing_vs_src or extra_vs_src or missing_vs_rdr or extra_vs_rdr or raw0_dup_chs or [None])[0]
            emit(
                "chapter_boundary_mismatch",
                ref_ch,
                _format_anchor(coord_mode, 1, 1, "L1"),
                _extract_context_sentences(raw0_text or rdr_text),
                {
                    "pair": f"RAW0<->SOURCE_CLEAN/{reader_label}",
                    "source_count": len(src_slices),
                    "raw0_count": len(raw0_slices or []),
                    "reader_count": len(rdr_slices),
                    "missing_in_raw0_vs_source": missing_vs_src,
                    "extra_in_raw0_vs_source": extra_vs_src,
                    "missing_in_reader_vs_raw0": missing_vs_rdr,
                    "extra_in_reader_vs_raw0": extra_vs_rdr,
                    "raw0_duplicates": sorted(set(raw0_dup_chs)),
                },
                message=f"Chapter boundary mismatch (RAW0<->SOURCE_CLEAN/{reader_label})",
            )

    # Prepare glossary indices for Checks 6, 8, 9, 10, 11
    # (variant, target, category, raw_source, variant_rx, target_rx)

    # -----------------------------------------------------------------------
    # Per-Chapter Deterministic Checks (2, 3, 4, 5, 6, 8, 9, 10, 11, 12)
    # -----------------------------------------------------------------------
    all_chapters = sorted(scope_chapters)
    from workflow.helpers.batch import _watch
    legacy_watch = [] if v2 else normalize_watch(bs_doc["w4_watchlist"] if "w4_watchlist" in bs_doc else _watch(batch_dir))
    for ch in all_chapters:
        current = list(review_terms(master_rows,bs_doc.get("edition_id"),ch))
        watchlist = [dict(row,term_cn=name) for row in (watch_rows(current) if v2 else legacy_watch)
                     for name in dict.fromkeys([row["term_cn"],*row.get("source_variants",[])]) if name]
        glossary_terms = [dict(t,source="|".join([t["source"],*t.get("source_variants",[])]))
                          for t in current if t.get("decision_status","approved") in ("approved","branch_b_watchlist")] if master_rows else legacy_glossary
        src_context = src_by_ch[ch].raw_bytes.decode() if ch in src_by_ch else ""
        approved_master_ascii_entries = []
        for mterm, label in ((row,label) for row in current if row.get("decision_status","approved")=="approved"
                             for label in [row.get("target"),*(u["target"] for u in row.get("uses",[]))]):
            mtgt = str(label or "").strip()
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
            if any(ch_c.isupper() for ch_c in mtgt) or (
                    src_context and any(v in src_context and _compile_term_rx(v).search(src_context) for v in m_variants)):
                exact_line_rx = _compile_term_rx(mtgt)
            approved_master_ascii_entries.append((m_variants, mtgt, m_ascii_toks, exact_line_rx))
        glossary_variants: list[tuple[str, str, str, str, re.Pattern[str], re.Pattern[str]]] = []
        target_to_sources: dict[str, dict[str, Any]] = {}
        glossary_allowed_single_tokens: set[str] = set()
        glossary_allowed_phrase_rxs: list[re.Pattern[str]] = []

        for term in glossary_terms:
            raw_src = term["source"]
            target = term["target"].strip()
            category = term["category"]
            variants = [v.strip() for v in raw_src.split("|") if v.strip()]
            t_cf = target.casefold()
            t_rx = _compile_term_rx(target, case_insensitive=True)
            info = target_to_sources.setdefault(
                t_cf,
                {"target": target, "target_rx": t_rx, "variants": [], "variant_rxs": [], "categories": []},
            )
            if category not in info["categories"]:
                info["categories"].append(category)
            for v in variants:
                v_rx = _compile_term_rx(v, case_insensitive=False)
                glossary_variants.append((v, target, category, raw_src, v_rx, t_rx))
                if v not in info["variants"]:
                    info["variants"].append(v)
                    info["variant_rxs"].append(v_rx)
            # Project terms are checked against chapter source and exact names below.
            # Never whitelist an English common noun throughout a Direct batch.
            if not legacy_glossary:
                continue
            # Single-token ASCII targets protect that exact token; multi-word targets protect ONLY the full phrase!
            if target.isascii() and _WORD_TOKEN_RE.fullmatch(target):
                glossary_allowed_single_tokens.add(t_cf)
            elif any(w.isascii() for w in _WORD_TOKEN_RE.findall(target)):
                glossary_allowed_phrase_rxs.append(t_rx)

        # Sort glossary variants by descending length for longest-match checks
        glossary_variants.sort(key=lambda item: (-len(item[0]), item[0]))
        src_sl = src_by_ch.get(ch)
        rdr_sl = rdr_by_ch.get(ch)
        raw0_sl = raw0_by_ch.get(ch) if raw0_slices is not None else None
        protected_by_line: dict[int, list[str]] = (
            _build_protected_by_line(nk_records, rdr_sl) if rdr_sl is not None else {}
        )
        src_paras = _body_paragraphs(src_sl, src_ne_map) if src_sl is not None else []
        rdr_paras = _body_paragraphs(rdr_sl, rdr_ne_map) if rdr_sl is not None else []
        rdr_lines = _chapter_lines_with_coords(rdr_sl, rdr_ne_map) if rdr_sl is not None else []

        # --- Checks requiring target Reader chapter ---
        if rdr_sl is not None:
            rdr_full = rdr_sl.raw_bytes.decode("utf-8")
            src_full_for_ch = src_sl.raw_bytes.decode("utf-8") if src_sl is not None else ""

            for term in current:
                for old, pos in old_names(term, rdr_full, with_start=True):
                    idx = len(re.findall(r"\r\n?|\n", rdr_full[:pos]))
                    entry = rdr_lines[idx]
                    col = pos - max(rdr_full.rfind("\n",0,pos), rdr_full.rfind("\r",0,pos)) - 1
                    excerpt = entry["text"][max(0,col-32):col+48]
                    emit("glossary_longest_match", ch,
                         _format_anchor(coord_mode,entry["abs_line"],entry["nonempty_idx"],excerpt),
                         [excerpt],
                         {"file":reader_label,"earlier_form":old,"expected_target":term["target"]},
                         message=f"Check earlier form {old!r} in context for {term['source']!r}")
            # Allowed foreign/ASCII single tokens from SOURCE + single-token BATCH_GLOSSARY
            # (NEVER leak NEGATIVE_KEEP protected spans or multi-word glossary components chapter-wide!)
            allowed_tokens: set[str] = set(glossary_allowed_single_tokens)
            for w in _WORD_TOKEN_RE.findall(src_full_for_ch):
                allowed_tokens.add(w.casefold())
            chapter_master_exact_tokens: set[str] = set()
            if src_full_for_ch and approved_master_ascii_entries:
                for m_variants, _mtgt, m_ascii_toks, _mrx in approved_master_ascii_entries:
                    if _mtgt.isascii() and _WORD_TOKEN_RE.fullmatch(_mtgt) and any(
                        _compile_term_rx(mv, case_insensitive=False).search(src_full_for_ch) for mv in m_variants
                    ):
                        chapter_master_exact_tokens.update(m_ascii_toks)

            # Check 2 (leftover_cjk), Check 4 (broken_placeholder),
            # Check 9a (inconsistent mixed CJK+VI), Check 11 (strays)
            from workflow.helpers import inline_notes as _inotes  # noqa: PLC0415

            for line in cm.find_editorial_placeholders(rdr_full):
                e = rdr_lines[line-1]
                emit("broken_placeholder", ch,
                     _format_anchor(coord_mode, e["abs_line"], e["nonempty_idx"], e["text"]),
                     _extract_context_sentences(rdr_full, needle=e["text"], target_line_idx=e["rel_idx"]),
                     {"file":reader_label, "markers":["EDITORIAL_PLACEHOLDER"], "line_text":e["text"]},
                     message="Remove editorial label from Reader")
            ch_joined = "\n".join(e["text"] for e in rdr_lines)
            masked_ch_joined, ch_note_syntax_errs = _inotes.mask_inline_notes_for_radar(ch_joined, source_script_re=_CJK_SPAN_RE)
            marker_lines = _inotes.without_note_markup(ch_joined).split("\n")
            dialogue = _inotes.without_note_markup(ch_joined, body=True).split("\n")[1:]
            for i, line in enumerate(dialogue,1):
                # A protected paragraph still separates two turns.
                dialogue[i-1] = _mask_protected_line(line,protected_by_line.get(rdr_lines[i]["abs_line"], []),fill="·")
            for i, reason, pair in _dialogue_alerts(dialogue, (("“","”"),)):
                entry = rdr_lines[i+1]
                emit("unbalanced_dialogue_quote", ch,
                     _format_anchor(coord_mode,entry["abs_line"],entry["nonempty_idx"],entry["text"]),
                     [entry["text"][:120]], dict(file=reader_label, advisory=True, reason=reason,
                                                pair=pair, line=entry["abs_line"]),
                     message=f"Check dialogue {pair} ({reason})")
            aligned_source = ({r["abs_line"]: s["text"] for s, r in zip(src_paras, rdr_paras)}
                              if len(src_paras) == len(rdr_paras) else {})
            masked_ch_lines = masked_ch_joined.split("\n") if rdr_lines else []
            for nerr in ch_note_syntax_errs:
                err_rel_idx = max(0, min(len(rdr_lines) - 1, int(nerr.get("line") or 1) - 1)) if rdr_lines else 0
                err_entry = rdr_lines[err_rel_idx] if rdr_lines else {"abs_line": 1, "nonempty_idx": 1, "text": "", "rel_idx": 0}
                emit(
                    "broken_placeholder",
                    ch,
                    _format_anchor(coord_mode, err_entry["abs_line"], err_entry["nonempty_idx"], err_entry["text"]),
                    _extract_context_sentences(rdr_full, needle="[[note:", target_line_idx=err_entry["rel_idx"]),
                    {"file": reader_label, "markers": [f"{nerr['code']}:{nerr['message']}"], "line_text": err_entry["text"]},
                    message=f"Inline note syntax error in {reader_label}: {nerr['code']}: {nerr['message']}",
                )

            for line_pos, entry in enumerate(rdr_lines):
                ltxt = entry["text"]
                if not ltxt.strip():
                    continue
                abs_line = entry["abs_line"]
                line_prot = protected_by_line.get(abs_line, [])
                anchor = _format_anchor(coord_mode, abs_line, entry["nonempty_idx"], ltxt)

                # Check 2: leftover_cjk (line+span scoped protection; adjacent CJK on same line still reported!)
                masked_ltxt = masked_ch_lines[line_pos] if line_pos < len(masked_ch_lines) else ltxt
                cjk_hits = [
                    m.group(0)
                    for m in _CJK_SPAN_RE.finditer(masked_ltxt)
                    if not _is_span_protected(line_prot, ltxt, (m.start(), m.end()))
                ]
                if cjk_hits:
                    emit(
                        "leftover_cjk",
                        ch,
                        anchor,
                        _extract_context_sentences(rdr_full, needle=cjk_hits[0], target_line_idx=entry["rel_idx"]),
                        {"file": reader_label, "cjk_spans": cjk_hits, "line_text": ltxt},
                        message=f"Leftover CJK span(s) in {reader_label}: {', '.join(cjk_hits[:3])}",
                    )

                # Check 9a: half-translated same paragraph (mixed unprotected CJK + Vietnamese/Latin on same line)
                if cjk_hits and _LATIN_OR_VI_RE.search(ltxt):
                    emit(
                        "inconsistent",
                        ch,
                        anchor,
                        _extract_context_sentences(rdr_full, needle=cjk_hits[0], target_line_idx=entry["rel_idx"]),
                        {
                            "file": reader_label,
                            "subtype": "half_translated_mixed_cjk_vi",
                            "cjk_spans": cjk_hits,
                            "line_text": ltxt,
                        },
                        message=f"Mixed CJK and Vietnamese on same line: {', '.join(cjk_hits[:3])}",
                    )

                marker_line = marker_lines[line_pos] if line_pos < len(marker_lines) else ltxt
                # Check 4: broken_placeholder (exact span protection; adjacent broken markup still reported!)
                found_markers: list[str] = []
                for mname, mrx in _BROKEN_PLACEHOLDER_PATTERNS:
                    for m in mrx.finditer(marker_line):
                        if not _is_span_protected(line_prot, ltxt, (m.start(), m.end())):
                            found_markers.append(f"{mname}:{m.group(0)}")
                            break
                unprot_line = _mask_protected_line(marker_line, line_prot)
                paired = aligned_source.get(entry["abs_line"])
                for opening, closing, name in (("【", "】", "lenticular"), ("《", "》", "title")):
                    count = unprot_line.count(opening)
                    if count != unprot_line.count(closing):
                        found_markers.append(f"unmatched_{name}_bracket:open={count},close={unprot_line.count(closing)}")
                    elif paired is not None and count > min(paired.count(opening), paired.count(closing)):
                        found_markers.append(f"extra_{name}_bracket:{opening}{closing}")
                if found_markers:
                    emit(
                        "broken_placeholder",
                        ch,
                        anchor,
                        _extract_context_sentences(rdr_full, needle=ltxt[:40], target_line_idx=entry["rel_idx"]),
                        {"file": reader_label, "markers": found_markers, "line_text": ltxt},
                        message=f"Broken placeholder/markup in {reader_label}: {', '.join(found_markers[:3])}",
                    )

                # Check 11: strays (unexplained foreign scripts or alien ASCII tokens; exact phrase & span protection)
                stray_items: list[dict[str, str]] = []
                for script_name, srx in _FOREIGN_SCRIPT_RES:
                    for sm in srx.finditer(marker_line):
                        tok = sm.group(0)
                        if tok not in src_full_for_ch and not _is_span_protected(line_prot, ltxt, (sm.start(), sm.end())):
                            stray_items.append({"token": tok, "reason": script_name})
                line_phrase_spans: list[tuple[int, int]] | None = None
                for wm in _WORD_TOKEN_RE.finditer(marker_line):
                    tok = wm.group(0)
                    if not tok.isascii():
                        continue
                    if tok.casefold() in allowed_tokens:
                        continue
                    if tok in chapter_master_exact_tokens:
                        continue
                    if _is_span_protected(line_prot, ltxt, (wm.start(), wm.end())):
                        continue
                    reason = _is_stray_ascii_token(tok)
                    if reason is not None:
                        if line_phrase_spans is None:
                            line_phrase_spans = []
                            for prx in glossary_allowed_phrase_rxs:
                                for pm in prx.finditer(ltxt):
                                    line_phrase_spans.append((pm.start(), pm.end()))
                            for _mv, _mtgt, _mtoks, _mrx in approved_master_ascii_entries:
                                if _mrx is not None and _mtgt in ltxt:
                                    for mm in _mrx.finditer(marker_line):
                                        line_phrase_spans.append((mm.start(), mm.end()))
                        if any(ps <= wm.start() and wm.end() <= pe for ps, pe in line_phrase_spans):
                            continue
                        stray_items.append({"token": tok, "reason": reason})
                if stray_items:
                    emit(
                        "strays",
                        ch,
                        anchor,
                        _extract_context_sentences(rdr_full, needle=stray_items[0]["token"], target_line_idx=entry["rel_idx"]),
                        {"file": reader_label, "stray_tokens": stray_items, "line_text": ltxt},
                        message=f"Stray foreign/ASCII token(s) in {reader_label}: {', '.join(s['token'] for s in stray_items[:3])}",
                    )

            # --- Checks requiring BOTH SOURCE_CLEAN and target Reader ---
            if src_sl is not None:
                src_body = src_sl.body_text
                rdr_body = rdr_sl.body_text

                # Check 3: paragraph_mismatch
                src_n = len(src_paras)
                rdr_n = len(rdr_paras)
                if abs(rdr_n - src_n) > max(3, int(src_n * 0.15)):
                    emit(
                        "paragraph_mismatch",
                        ch,
                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                        _extract_context_sentences(rdr_full),
                        {
                            "file": reader_label,
                            "issue": "paragraph_count_mismatch",
                            "source_paragraphs": src_n,
                            "reader_paragraphs": rdr_n,
                            "delta": rdr_n - src_n,
                        },
                        message=f"Paragraph count mismatch: source={src_n}, {reader_label}={rdr_n} (delta={rdr_n - src_n:+d})",
                    )

                max_src_len = max((len(p["text"]) for p in src_paras), default=0)
                if src_n == rdr_n and src_n > 0:
                    for sp, rp in zip(src_paras, rdr_paras):
                        slen = len(sp["text"])
                        rlen = len(rp["text"])
                        if slen >= 40 and (rlen < slen * 0.8 or rlen > slen * 9.0):
                            ratio = round(rlen / slen, 3)
                            emit(
                                "paragraph_mismatch",
                                ch,
                                _format_anchor(coord_mode, rp["abs_line"], rp["nonempty_idx"], rp["text"]),
                                _extract_context_sentences(rdr_full, needle=rp["text"][:40], target_line_idx=rp["rel_idx"]),
                                {
                                    "file": reader_label,
                                    "issue": "paragraph_length_divergence",
                                    "paragraph_index": rp["para_idx"],
                                    "source_chars": slen,
                                    "reader_chars": rlen,
                                    "ratio": ratio,
                                    "line_text": rp["raw_text"],
                                },
                                message=f"Paragraph {rp['para_idx']} length divergence: source={slen}, {reader_label}={rlen} (ratio={ratio})",
                            )
                else:
                    for rp in rdr_paras:
                        rlen = len(rp["text"])
                        if rlen >= 1200 and max_src_len > 0 and rlen > max(1200, int(max_src_len * 4.5)):
                            emit(
                                "paragraph_mismatch",
                                ch,
                                _format_anchor(coord_mode, rp["abs_line"], rp["nonempty_idx"], rp["text"]),
                                _extract_context_sentences(rdr_full, needle=rp["text"][:40], target_line_idx=rp["rel_idx"]),
                                {
                                    "file": reader_label,
                                    "issue": "huge_reader_paragraph",
                                    "paragraph_index": rp["para_idx"],
                                    "reader_chars": rlen,
                                    "max_source_paragraph_chars": max_src_len,
                                    "line_text": rp["raw_text"],
                                },
                                message=f"Huge merged paragraph {rp['para_idx']} in {reader_label}: {rlen} chars (max source={max_src_len})",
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
                            "file": reader_label,
                            "issue": "severe_chapter_truncation",
                            "source_total_chars": src_total_chars,
                            "reader_total_chars": rdr_total_chars,
                        },
                        message=f"Severe chapter truncation in {reader_label}: {rdr_total_chars} chars vs source {src_total_chars} chars",
                    )

                # Check 5: number_mismatch (respecting exact line+span protection for unexpected numbers)
                src_nums = Counter(map(_number_key, _ARABIC_NUM_RE.findall(src_body)))
                rdr_nums = Counter(map(_number_key, _ARABIC_NUM_RE.findall(rdr_body)))
                unprot_rdr_nums: Counter[str] = Counter()
                for entry in rdr_lines:
                    if entry["is_heading"] or not entry["text"].strip():
                        continue
                    lp = protected_by_line.get(entry["abs_line"], [])
                    for nm in _ARABIC_NUM_RE.finditer(entry["text"]):
                        if not _is_span_protected(lp, entry["text"], (nm.start(1), nm.end(1))):
                            unprot_rdr_nums[_number_key(nm.group(1))] += 1
                src_cn_num_vals = _extract_source_cn_numeric_values(src_body)
                rdr_body_lower = rdr_body.casefold()

                _match_scaled_numbers(src_body, rdr_body_lower, src_nums, src_cn_num_vals)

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
                for num_str, rcnt in sorted(unprot_rdr_nums.items()):
                    scnt = src_nums.get(num_str, 0)
                    if rcnt > scnt + src_cn_num_vals[num_str]:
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
                            "file": reader_label,
                            "missing_from_reader": missing_nums,
                            "unexpected_in_reader": unexpected_nums,
                        },
                        message=f"Number mismatch in {reader_label}: missing={missing_nums[:5]}, unexpected={unexpected_nums[:5]}",
                    )

                # Check 5b: 亿/億 (100M) -> tỷ magnitude false-friend guard
                yi_small = len(re.findall(r"(?<![0-9.十百千])(?:[1-9](?:\.[0-9]+)?|[一二三四五六七八九两兩数几])[ \t]*[亿億]", src_body))
                yi_big = len(re.findall(r"(?:[1-9][0-9]+(?:\.[0-9]+)?|[十百千万萬][一二三四五六七八九十百千零〇]*)[ \t]*[亿億]", src_body))
                vi_ty = len(_VI_TY_RE.findall(rdr_body_lower))
                if yi_small > 0 and vi_ty > yi_big:
                    emit(
                        "cjk_magnitude_yi_ty",
                        ch,
                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                        _extract_context_sentences(rdr_full, needle="tỷ"),
                        {
                            "file": reader_label,
                            "advisory": True,
                            "yi_small_count": yi_small,
                            "yi_big_count": yi_big,
                            "vi_ty_count": vi_ty,
                            "note": "1 亿/億 = 100 triệu (NOT 1 tỷ)",
                        },
                        message="Advisory: potential 亿/億 (100 triệu) vs tỷ magnitude mismatch",
                    )

                # Check 5c: Advisory-only prose/punctuation checks (span-protection aware)
                src_dashes = len(re.findall(r"——?|--",src_body))
                dash_text = "\n".join(re.sub(r"^[ \t]*—(?=[ \t])","",
                    _mask_protected_line(e["text"],protected_by_line.get(e["abs_line"],[])))
                    for e in rdr_lines if not e["is_heading"])
                dst_em = dash_text.count("—")
                if dst_em > src_dashes + 2 or re.search(r"—[^—\n]{1,40}—[^—\n]{1,40}—", dash_text) or re.search(r"[^\s—]—[^\s—”\"’'」』】\])]", dash_text):
                    emit(
                        "em_dash_overuse",
                        ch,
                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                        _extract_context_sentences(rdr_full, needle="—"),
                        {"file": reader_label, "advisory": True, "em_dash_count": dst_em, "source_double_dash_count": src_dashes},
                        message=f"Advisory: em-dash overuse ({dst_em} vs {src_dashes} source double-dashes)",
                    )

                ellipsis_count = 0
                first_ellipsis_entry: dict[str, Any] | None = None
                first_brsp_hit: tuple[dict[str, Any], str] | None = None
                first_ocr_hit: tuple[dict[str, Any], str] | None = None
                for entry in rdr_lines:
                    if entry["is_heading"] or not entry["text"].strip():
                        continue
                    ltxt = entry["text"]
                    lp = protected_by_line.get(entry["abs_line"], [])
                    for em_m in re.finditer(r"……", ltxt):
                        if not _is_span_protected(lp, ltxt, (em_m.start(), em_m.end())):
                            ellipsis_count += 1
                            if first_ellipsis_entry is None:
                                first_ellipsis_entry = entry
                    if first_brsp_hit is None:
                        for bm in re.finditer(r"(?:[\[({「『【（]\s+|\s+[\])}」』】）!?])", ltxt):
                            if not _is_span_protected(lp, ltxt, (bm.start(), bm.end())):
                                first_brsp_hit = (entry, bm.group(0))
                                break
                    if first_ocr_hit is None:
                        for om in re.finditer(r"(?:^|\s)_(?:\s|$)|\.\.\.\?|(?<![0-9])°", ltxt):
                            if not _is_span_protected(lp, ltxt, (om.start(), om.end())):
                                first_ocr_hit = (entry, om.group(0).strip())
                                break

                if ellipsis_count > 0 and first_ellipsis_entry is not None:
                    emit(
                        "fullwidth_ellipsis",
                        ch,
                        _format_anchor(coord_mode, first_ellipsis_entry["abs_line"], first_ellipsis_entry["nonempty_idx"], first_ellipsis_entry["text"]),
                        _extract_context_sentences(rdr_full, needle="……", target_line_idx=first_ellipsis_entry["rel_idx"]),
                        {"file": reader_label, "advisory": True, "count": ellipsis_count, "line_text": first_ellipsis_entry["text"]},
                        message=f"Advisory: fullwidth ellipsis '……' found ({ellipsis_count} occurrence(s))",
                    )
                if first_brsp_hit is not None:
                    b_entry, b_sample = first_brsp_hit
                    emit(
                        "fullwidth_bracket_spacing",
                        ch,
                        _format_anchor(coord_mode, b_entry["abs_line"], b_entry["nonempty_idx"], b_entry["text"]),
                        _extract_context_sentences(rdr_full, needle=b_sample, target_line_idx=b_entry["rel_idx"]),
                        {"file": reader_label, "advisory": True, "sample": b_sample, "line_text": b_entry["text"]},
                        message=f"Advisory: spacing inside fullwidth/bracket punctuation ({b_sample!r})",
                    )
                seen_rdr_paras: set[str] = set()
                for rp in rdr_paras:
                    np_str = re.sub(r"\s+", " ", rp["text"]).strip()
                    if len(np_str) >= 60:
                        if np_str in seen_rdr_paras:
                            emit(
                                "duplicate_paragraph",
                                ch,
                                _format_anchor(coord_mode, rp["abs_line"], rp["nonempty_idx"], rp["text"]),
                                [np_str[:180]],
                                {"file": reader_label, "advisory": True, "length": len(np_str), "line_text": rp["raw_text"]},
                                message=f"Advisory: duplicate paragraph detected (length={len(np_str)})",
                            )
                            break
                        seen_rdr_paras.add(np_str)
                if first_ocr_hit is not None:
                    o_entry, o_sample = first_ocr_hit
                    emit(
                        "zh_ocr_artifact",
                        ch,
                        _format_anchor(coord_mode, o_entry["abs_line"], o_entry["nonempty_idx"], o_entry["text"]),
                        _extract_context_sentences(rdr_full, needle=o_sample, target_line_idx=o_entry["rel_idx"]),
                        {"file": reader_label, "advisory": True, "sample": o_sample, "line_text": o_entry["text"]},
                        message=f"Advisory: potential Chinese OCR artifact ({o_sample!r})",
                    )

                # Check 5b: Multilingual explicit_profanity advisory (policy-driven, safe-compound masked, span-protected)
                prof_pol = cm.resolve_profanity_policy(profile)
                if prof_pol.get("enabled", True):
                    for rp in rdr_paras:
                        raw_ltxt = rp["raw_text"]
                        norm_ltxt = unicodedata.normalize("NFC", raw_ltxt)
                        line_prot_nfc = [unicodedata.normalize("NFC", s) for s in protected_by_line.get(rp["abs_line"], [])]
                        p_hits = cm.scan_explicit_profanity(raw_ltxt, prof_pol)
                        for ph in p_hits:
                            if _is_span_protected(line_prot_nfc, norm_ltxt, (ph["start"], ph["end"])):
                                continue
                            emit(
                                "explicit_profanity",
                                ch,
                                _format_anchor(coord_mode, rp["abs_line"], rp["nonempty_idx"], raw_ltxt),
                                _extract_context_sentences(rdr_full, needle=ph["matched_text"], target_line_idx=rp["rel_idx"]),
                                {
                                    "file": reader_label,
                                    "advisory": True,
                                    "term": ph["term"],
                                    "matched_text": ph["matched_text"],
                                    "matcher_mode": ph["matcher_mode"],
                                    "line_text": raw_ltxt,
                                    "strategy": prof_pol.get("strategy"),
                                    "uppercase_explicit": bool(prof_pol.get("uppercase_explicit", False)),
                                    "platform_filter_disclaimer": prof_pol.get("platform_filter_disclaimer"),
                                },
                                message=f"Advisory: explicit profanity term {ph['term']!r} matched {ph['matched_text']!r}",
                            )

                # Check 6: glossary_longest_match (descending length, boundary-aware, suppress covered substrings)
                grounded_variants = set()
                if glossary_variants:
                    covered = [False] * len(src_full_for_ch)
                    for variant, target, category, raw_src, v_rx, t_rx in glossary_variants:
                        if variant not in src_full_for_ch:
                            continue
                        uncovered_starts: list[int] = []
                        vlen = len(variant)
                        for vm in v_rx.finditer(src_full_for_ch):
                            pos = vm.start()
                            if any(covered[pos : pos + vlen]):
                                continue
                            uncovered_starts.append(pos)
                        if uncovered_starts:
                            grounded_variants.add(variant)
                            for pos in uncovered_starts:
                                for k in range(pos, pos + vlen):
                                    covered[k] = True
                            if t_rx.search(rdr_full) is None:
                                # Only suppress if line-scoped protected spans account for every occurrence
                                prot_matches = 0
                                for p_line, p_spans in protected_by_line.items():
                                    for sp in p_spans:
                                        if v_rx.search(sp) or t_rx.search(sp):
                                            prot_matches += 1
                                            break
                                if prot_matches < len(uncovered_starts):
                                    pos = uncovered_starts[0]
                                    line_no = src_sl.start_line + len(re.findall(r"\r\n?|\n", src_full_for_ch[:pos]))
                                    label = f"Nguồn L{line_no} · chưa định vị đích"
                                    start = max(0, pos-30, src_full_for_ch.rfind("\n",0,pos)+1,
                                                src_full_for_ch.rfind("\r",0,pos)+1)
                                    excerpt = src_full_for_ch[start:pos+90].splitlines()[0]
                                    emit(
                                        "glossary_longest_match",
                                        ch,
                                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                                        [f"{label}: {excerpt}"],
                                        {
                                            "file": reader_label,
                                            "source_variant": variant,
                                            "glossary_source": raw_src,
                                            "expected_target": target,
                                            "category": category,
                                            "source_occurrences": len(uncovered_starts),
                                            "source_line": line_no, "target_unlocated": True,
                                        },
                                        message=f"Glossary term {variant!r} missing expected target {target!r} ({len(uncovered_starts)} source occurrence(s))",
                                    )

                # Check 9b/9c: same glossary term partially translated / inconsistent within a single paragraph
                if glossary_variants and rdr_paras:
                    rdr_all_text = "\n".join(rp["raw_text"] for rp in rdr_paras)
                    ch_rdr_variants = [
                        gv for gv in glossary_variants
                        if gv[0].casefold() != gv[1].casefold() and gv[0] in rdr_all_text and gv[4].search(rdr_all_text)
                    ]
                    align_paras = len(src_paras) == len(rdr_paras)
                    if align_paras:
                        src_paras_all = "\n".join(sp["text"] for sp in src_paras)
                        ch_src_variants = [
                            gv for gv in glossary_variants
                            if gv[0] in src_paras_all and gv[4].search(src_paras_all)
                        ]
                    else:
                        ch_src_variants = []
                    for idx_p, rp in enumerate(rdr_paras):
                        rtxt = rp["raw_text"]
                        line_prot = protected_by_line.get(rp["abs_line"], [])
                        r_anchor = _format_anchor(coord_mode, rp["abs_line"], rp["nonempty_idx"], rtxt)
                        # 9c: glossary source AND target co-occurring in the same Reader paragraph (longest-variant masked)
                        if ch_rdr_variants:
                            r_var_cov = [False] * len(rtxt)
                            for variant, target, category, _raw_src, v_rx, t_rx in ch_rdr_variants:
                                if variant not in rtxt:
                                    continue
                                v_matches = [
                                    m
                                    for m in v_rx.finditer(rtxt)
                                    if not any(r_var_cov[m.start() : m.end()])
                                ]
                                if not v_matches:
                                    continue
                                for vm in v_matches:
                                    for k in range(vm.start(), vm.end()):
                                        r_var_cov[k] = True
                                unprot_v = [
                                    vm for vm in v_matches if not _is_span_protected(line_prot, rtxt, (vm.start(), vm.end()))
                                ]
                                if unprot_v and t_rx.search(rtxt) is not None:
                                    emit(
                                        "inconsistent",
                                        ch,
                                        r_anchor,
                                        _extract_context_sentences(rdr_full, needle=variant, target_line_idx=rp["rel_idx"]),
                                        {
                                            "file": reader_label,
                                            "subtype": "glossary_source_and_target_mixed_in_paragraph",
                                            "source_variant": variant,
                                            "expected_target": target,
                                            "category": category,
                                            "paragraph_index": rp["para_idx"],
                                            "line_text": rtxt,
                                        },
                                        message=f"Glossary source {variant!r} and target {target!r} mixed in paragraph {rp['para_idx']}",
                                    )
                        # 9b: when SOURCE and Reader paragraphs align 1:1, term appears >=2x in SOURCE para
                        #     but expected_target appears >=1 and < source_count in Reader para
                        if align_paras and ch_src_variants:
                            stxt = src_paras[idx_p]["text"]
                            p_cov = [False] * len(stxt)
                            for variant, target, category, _raw_src, v_rx, t_rx in ch_src_variants:
                                if variant not in stxt:
                                    continue
                                vlen = len(variant)
                                matched_positions: list[int] = []
                                for vm in v_rx.finditer(stxt):
                                    pos = vm.start()
                                    if any(p_cov[pos : pos + vlen]):
                                        continue
                                    matched_positions.append(pos)
                                if matched_positions:
                                    for pos in matched_positions:
                                        for k in range(pos, pos + vlen):
                                            p_cov[k] = True
                                    u_count = len(matched_positions)
                                    if u_count >= 2:
                                        t_matches = list(t_rx.finditer(rtxt))
                                        t_count = len(t_matches)
                                        if 1 <= t_count < u_count:
                                            # Suppress only if line_prot explicitly covers variant/target mismatch on this line
                                            prot_extra = sum(
                                                1 for sp in line_prot if v_rx.search(sp) or t_rx.search(sp)
                                            )
                                            if t_count + prot_extra < u_count:
                                                emit(
                                                    "inconsistent",
                                                    ch,
                                                    r_anchor,
                                                    _extract_context_sentences(rdr_full, needle=target, target_line_idx=rp["rel_idx"]),
                                                    {
                                                        "file": reader_label,
                                                        "subtype": "partial_glossary_translation_in_paragraph",
                                                        "source_variant": variant,
                                                        "expected_target": target,
                                                        "source_count": u_count,
                                                        "reader_target_count": t_count,
                                                        "paragraph_index": rp["para_idx"],
                                                        "line_text": rtxt,
                                                    },
                                                    message=(
                                                        f"Partial glossary translation for {variant!r} -> {target!r} "
                                                        f"({t_count}/{u_count} in paragraph {rp['para_idx']})"
                                                    ),
                                                )

                # Check 10: terms (reverse leak — glossary target appears in Reader when NO source variant appears in SOURCE)
                # Longest-match masking of valid source-grounded targets prevents shorter sub-targets from false-firing!
                if target_to_sources:
                    sorted_t_infos = sorted(
                        target_to_sources.values(),
                        key=lambda inf: (-len(inf["target"]), inf["target"]),
                    )
                    valid_t_infos: list[dict[str, Any]] = []
                    leak_t_infos: list[dict[str, Any]] = []
                    for info in sorted_t_infos:
                        if grounded_variants.intersection(info["variants"]):
                            valid_t_infos.append(info)
                        else:
                            leak_t_infos.append(info)

                    chapter_text = "\n".join(entry["text"] for entry in rdr_lines)
                    _re_i_fold = str.maketrans({0x0130: "i", 0x0131: "i"})
                    chapter_text_cf = chapter_text.translate(_re_i_fold).casefold()
                    leak_t_infos = [
                        inf for inf in leak_t_infos
                        if inf["target"].translate(_re_i_fold).casefold() in chapter_text_cf and inf["target_rx"].search(chapter_text)
                    ]
                    valid_t_infos = [
                        inf for inf in valid_t_infos
                        if inf["target"].translate(_re_i_fold).casefold() in chapter_text_cf and inf["target_rx"].search(chapter_text)
                    ]
                    if leak_t_infos:
                        for entry in rdr_lines:
                            ltxt = entry["text"]
                            if not ltxt.strip():
                                continue
                            line_prot = protected_by_line.get(entry["abs_line"], [])
                            t_cov = [False] * len(ltxt)
                            for vinfo in valid_t_infos:
                                for vm in vinfo["target_rx"].finditer(ltxt):
                                    for k in range(vm.start(), vm.end()):
                                        t_cov[k] = True
                            for linfo in leak_t_infos:
                                target = linfo["target"]
                                leak_matches: list[re.Match[str]] = []
                                for lm in linfo["target_rx"].finditer(ltxt):
                                    if any(t_cov[lm.start() : lm.end()]):
                                        continue
                                    if _is_span_protected(line_prot, ltxt, (lm.start(), lm.end())):
                                        continue
                                    leak_matches.append(lm)
                                if leak_matches:
                                    for lm in leak_matches:
                                        for k in range(lm.start(), lm.end()):
                                            t_cov[k] = True
                                    anchor = _format_anchor(coord_mode, entry["abs_line"], entry["nonempty_idx"], ltxt)
                                    emit(
                                        "terms",
                                        ch,
                                        anchor,
                                        _extract_context_sentences(
                                            rdr_full,
                                            needle=leak_matches[0].group(0),
                                            target_line_idx=entry["rel_idx"],
                                        ),
                                        {
                                            "file": reader_label,
                                            "leak_type": "reverse_glossary_leak",
                                            "target": target,
                                            "expected_source_variants": linfo["variants"],
                                            "categories": linfo["categories"],
                                            "line_text": ltxt,
                                        },
                                        message=f"Reverse glossary leak: target {target!r} appears without source variant {linfo['variants']!r}",
                                    )

                # Check 12a: Cross-lingual structural alignment guard (SOURCE_CLEAN <-> active target Reader)
                # Strictly NEVER runs difflib.SequenceMatcher on CN vs VI text!
                s_cnt = len(src_paras)
                t_cnt = len(rdr_paras)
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
                        t_tot = sum(len(p["text"]) for p in rdr_paras) or 1
                        l1_err = sum(
                            abs((len(sp["text"]) / s_tot) - (len(tp["text"]) / t_tot))
                            for sp, tp in zip(src_paras, rdr_paras)
                        )
                        cross_conf = max(0.0, 1.0 - l1_err)
                        if l1_err > 0.65:
                            cross_fail = True

                if cross_fail:
                    pair_12a = f"SOURCE_CLEAN<->{reader_label}"
                    emit(
                        "MANUAL_ALIGN_REQUIRED",
                        ch,
                        _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                        _extract_context_sentences(rdr_full),
                        {
                            "file": reader_label,
                            "pair": pair_12a,
                            "alignment_method": "structural_cross_lingual",
                            "source_paragraphs": s_cnt,
                            "target_paragraphs": t_cnt,
                            "confidence": round(cross_conf, 4),
                            "auto_patch_allowed": False,
                        },
                        message=(
                            f"Manual alignment required ({pair_12a}): structural divergence "
                            f"(source={s_cnt} vs target={t_cnt} paragraphs, conf={round(cross_conf, 4)})"
                        ),
                    )

                # Check 12b: Intra-lingual RAW0 <-> active target Reader SequenceMatcher safety guard
                if raw0_sl is not None:
                    raw0_body_norm = re.sub(r"\s+", " ", raw0_sl.body_text).strip()
                    rdr_body_norm = re.sub(r"\s+", " ", rdr_sl.body_text).strip()
                    raw0_paras = _body_paragraphs(raw0_sl, raw0_ne_map)
                    sim_ratio = difflib.SequenceMatcher(None, raw0_body_norm, rdr_body_norm).ratio()
                    para_diff = abs(len(raw0_paras) - len(rdr_paras))
                    max_p = max(len(raw0_paras), len(rdr_paras), 1)
                    if sim_ratio < 0.55 or para_diff > max(2, int(0.35 * max_p)):
                        pair_12b = f"RAW0<->{reader_label}"
                        emit(
                            "MANUAL_ALIGN_REQUIRED",
                            ch,
                            _format_anchor(coord_mode, rdr_sl.start_line, rdr_ne_map.get(rdr_sl.start_line), rdr_sl.heading_line),
                            _extract_context_sentences(rdr_full),
                            {
                                "file": reader_label,
                                "pair": pair_12b,
                                "alignment_method": "intralingual_sequence_matcher",
                                "similarity_ratio": round(sim_ratio, 4),
                                "raw0_paragraphs": len(raw0_paras),
                                "reader_paragraphs": len(rdr_paras),
                                "auto_patch_allowed": False,
                            },
                            message=(
                                f"Manual alignment required ({pair_12b}): low similarity ({round(sim_ratio, 4)}) "
                                f"or paragraph divergence ({len(raw0_paras)} vs {len(rdr_paras)})"
                            ),
                        )

        # --- Check 8: watchlist_hit (Branches B & C against SOURCE_CLEAN, scene-aware & boundary-safe) ---
        if src_sl is not None and watchlist:
            src_lines = _chapter_lines_with_coords(src_sl, src_ne_map)
            rdr_full_w = rdr_sl.raw_bytes.decode("utf-8") if rdr_sl is not None else ""
            src_para_rel_to_idx = {sp["rel_idx"]: i for i, sp in enumerate(src_paras)}
            same_para_count = bool(rdr_sl is not None and src_paras and len(src_paras) == len(rdr_paras))

            def _line_probe_spans(
                line_abs: int,
                line_txt: str,
                rx_list: list[re.Pattern[str]],
            ) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
                all_sp: list[tuple[int, int]] = []
                seen_sp: set[tuple[int, int]] = set()
                for prx in rx_list:
                    for pm in prx.finditer(line_txt):
                        sp_t = (pm.start(), pm.end())
                        if sp_t not in seen_sp:
                            seen_sp.add(sp_t)
                            all_sp.append(sp_t)
                lp = protected_by_line.get(line_abs, [])
                unprot_sp = [sp_t for sp_t in all_sp if not _is_span_protected(lp, line_txt, sp_t)]
                return all_sp, unprot_sp

            watched_source = "\n".join(row["text"] for row in src_lines)
            for witem in watchlist:
                term_cn = witem["term_cn"]
                if term_cn not in watched_source:
                    continue
                exp_target = witem["expected_target"]
                term_rx = _compile_term_rx(term_cn, case_insensitive=False)
                target_rx = _compile_term_rx(exp_target, case_insensitive=True) if exp_target else None
                blocking_rxs = [
                    v_rx
                    for v, _t, _c, _rs, v_rx, _trx in glossary_variants
                    if len(v) > len(term_cn) and term_cn in v
                ]

                matched_src_entries: list[tuple[dict[str, Any], int]] = []
                for src_entry in src_lines:
                    stxt = src_entry["text"]
                    if not stxt or term_cn not in stxt:
                        continue
                    s_block = [False] * len(stxt)
                    for brx in blocking_rxs:
                        for bm in brx.finditer(stxt):
                            for k in range(bm.start(), bm.end()):
                                s_block[k] = True
                    line_occ = sum(
                        1 for tm in term_rx.finditer(stxt) if not any(s_block[tm.start() : tm.end()])
                    )
                    if line_occ > 0:
                        matched_src_entries.append((src_entry, line_occ))

                if not matched_src_entries:
                    continue

                total_occ = sum(c for _, c in matched_src_entries)
                rx_probes: list[re.Pattern[str]] = []
                if target_rx is not None:
                    rx_probes.append(target_rx)
                if exp_target != term_cn:
                    rx_probes.append(term_rx)

                matching_rdr_lines: list[dict[str, Any]] = []
                if rdr_sl is not None and not same_para_count:
                    for rentry in rdr_lines:
                        if any(prx.search(rentry["text"]) for prx in rx_probes):
                            matching_rdr_lines.append(rentry)

                for scene_idx, (src_entry, line_occ) in enumerate(matched_src_entries, 1):
                    detail_w: dict[str, Any] = {
                        "branch": witem["branch"],
                        "canonical_id": witem.get("canonical_id"),
                        "term_cn": term_cn,
                        "expected_target": exp_target,
                        "ordinary_senses_note": witem["ordinary_senses_note"],
                        "source_occurrences": total_occ,
                        "line_occurrences": line_occ,
                        "scene_index": scene_idx,
                        "source_line": src_entry["abs_line"],
                        "source_line_text": src_entry["text"],
                    }

                    if rdr_sl is None:
                        detail_w["file"] = "SOURCE_CLEAN.txt"
                        detail_w["line_text"] = src_entry["text"]
                        detail_w["target_present_in_reader"] = False
                        anchor = _format_anchor(
                            coord_mode,
                            src_entry["abs_line"],
                            src_entry["nonempty_idx"],
                            src_entry["text"],
                        )
                        emit(
                            "watchlist_hit",
                            ch,
                            anchor,
                            [],
                            detail_w,
                            message=f"Watchlist ({witem['branch']}) {term_cn!r} -> {exp_target!r}: {witem['ordinary_senses_note']}",
                        )
                        continue

                    detail_w["file"] = reader_label
                    mapped_rdr_entry: dict[str, Any] | None = None
                    if same_para_count and src_entry["rel_idx"] in src_para_rel_to_idx:
                        p_idx = src_para_rel_to_idx[src_entry["rel_idx"]]
                        mapped_rdr_entry = {
                            "abs_line": rdr_paras[p_idx]["abs_line"],
                            "nonempty_idx": rdr_paras[p_idx]["nonempty_idx"],
                            "rel_idx": rdr_paras[p_idx]["rel_idx"],
                            "text": rdr_paras[p_idx]["raw_text"],
                        }
                    elif src_entry["is_heading"] and rdr_lines:
                        mapped_rdr_entry = rdr_lines[0]

                    anchor_entry: dict[str, Any] | None = None
                    target_present = False

                    if mapped_rdr_entry is not None:
                        all_sp, unprot_sp = _line_probe_spans(
                            mapped_rdr_entry["abs_line"], mapped_rdr_entry["text"], rx_probes
                        )
                        if all_sp:
                            if not unprot_sp:
                                # Every match on this exact scene line is covered by cm.protected_spans
                                continue
                            anchor_entry = mapped_rdr_entry
                            target_present = bool(target_rx and target_rx.search(mapped_rdr_entry["text"]))
                        elif len(matched_src_entries) > 1:
                            # Multi-scene chapter: keep exact per-scene Reader locus even when rendered as ordinary sense
                            anchor_entry = mapped_rdr_entry
                            target_present = False
                        else:
                            # Single source occurrence & not on mapped line: check if expected target shifted elsewhere
                            shifted_any = False
                            shifted_unprot: dict[str, Any] | None = None
                            if target_rx is not None:
                                for rentry in rdr_lines:
                                    a_s, u_s = _line_probe_spans(rentry["abs_line"], rentry["text"], [target_rx])
                                    if a_s:
                                        shifted_any = True
                                        if u_s and shifted_unprot is None:
                                            shifted_unprot = rentry
                            if shifted_any:
                                if shifted_unprot is None:
                                    continue
                                anchor_entry = shifted_unprot
                                target_present = True
                            else:
                                target_present = False
                    else:
                        if len(matching_rdr_lines) >= scene_idx:
                            cand_line = matching_rdr_lines[scene_idx - 1]
                            all_sp, unprot_sp = _line_probe_spans(
                                cand_line["abs_line"], cand_line["text"], rx_probes
                            )
                            if all_sp and not unprot_sp:
                                continue
                            anchor_entry = cand_line
                            target_present = bool(target_rx and target_rx.search(cand_line["text"]))
                        else:
                            target_present = bool(target_rx and target_rx.search(rdr_full_w))

                    if anchor_entry is not None:
                        anchor = _format_anchor(
                            coord_mode,
                            anchor_entry["abs_line"],
                            anchor_entry["nonempty_idx"],
                            anchor_entry["text"],
                        )
                        detail_w["line_text"] = anchor_entry["text"]
                    else:
                        detail_w["target_unlocated"] = True
                        anchor = _format_anchor(
                            coord_mode,
                            rdr_sl.start_line,
                            rdr_ne_map.get(rdr_sl.start_line),
                            rdr_sl.heading_line,
                        )
                    detail_w["target_present_in_reader"] = target_present
                    emit(
                        "watchlist_hit",
                        ch,
                        anchor,
                        [],
                        detail_w,
                        message=f"Watchlist ({witem['branch']}) {term_cn!r} -> {exp_target!r}: {witem['ordinary_senses_note']}",
                    )

    data = "".join(json.dumps(row, ensure_ascii=False, separators=(",",":"))+"\n" for row in candidates)
    out_sha = cm.atomic_write_bytes(out_path, data.encode(), verify_readback=True)
    counts_by_type = dict(sorted(Counter(c["type"] for c in candidates).items()))

    return {
        "status": "OK",
        "operation": "radar.scan",
        **(cm.paragraph_spacing(profile, (
            (num, src_by_ch[num].raw_bytes.decode(), rdr_by_ch[num].raw_bytes.decode())
            for num in sorted(scope_chapters) if num in src_by_ch and num in rdr_by_ch))
           if use_draft else {}),
        "novel_id": novel_id,
        "batch_id": batch_id,
        "target_file": reader_label,
        "draft": use_draft,
        "coord_mode": coord_mode,
        "out": str(out_path),
        "out_sha256": out_sha,
        "chapters_scanned": all_chapters,
        "main_only": [r for r in candidates if r.get("chapter_id") is None],
        "total_candidates": len(candidates),
        "counts_by_kind": counts_by_type,
        "counts_by_type": counts_by_type,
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


def _normalize_target_side(raw: Any) -> str:
    val = str(raw or "reader").strip().lower()
    if val in {"reader", "reader_current", "reader_current.txt", "draft", "target", "vi"}:
        return "reader"
    if val in {"source", "source_clean", "source_clean.txt", "cn", "zh"}:
        return "source"
    return val


def _parse_pattern_file(pattern_path: Path) -> list[dict[str, Any]]:
    """Parse and validate --pattern-file JSON into normalized compiled pattern specs."""
    raw_bytes, raw_text = _read_utf8_allow_fffd(pattern_path, "pattern-file")
    _ = raw_bytes
    try:
        doc = cm.strict_json_loads(raw_text)
    except (json.JSONDecodeError, ValueError) as exc:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_JSON", f"Invalid JSON in {pattern_path}: {exc}") from exc

    return _compile_family(doc)


def _compile_family(doc):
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
                target_vars = fam.get("target_variants")
                source_exprs = fam.get("source_expressions")
                added_any = False
                if pats is not None:
                    if not isinstance(pats, list) or not pats:
                        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_FILE", f"families[{fidx}].patterns must be a non-empty list")
                    for p in pats:
                        if not isinstance(p, dict):
                            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_FILE", f"Pattern in {fid} must be an object")
                        raw_items.append((fid, p))
                    added_any = True
                fam_chapters = fam.get("chapters")
                valid_src_exprs: list[str] = []
                if source_exprs is not None:
                    if not isinstance(source_exprs, list) or not all(isinstance(s, str) and s for s in source_exprs):
                        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_FILE", f"families[{fidx}].source_expressions must be a list of non-empty strings")
                    valid_src_exprs = list(source_exprs)
                valid_tgt_vars: list[str] = []
                if target_vars is not None:
                    if not isinstance(target_vars, list) or not all(isinstance(s, str) and s for s in target_vars):
                        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_FILE", f"families[{fidx}].target_variants must be a list of non-empty strings")
                    valid_tgt_vars = list(target_vars)
                joined_src_rx = "|".join(re.escape(s) for s in valid_src_exprs) if valid_src_exprs else None
                joined_tgt_rx = "|".join(re.escape(s) for s in valid_tgt_vars) if valid_tgt_vars else None
                for v_idx, tv in enumerate(valid_tgt_vars, 1):
                    item_tv: dict[str, Any] = {
                        "id": f"{fid}_TGT_{v_idx:02d}",
                        "mode": "vi_to_cn_reverse" if joined_src_rx else "literal",
                        "target_side": "reader",
                        "pattern": tv,
                    }
                    if joined_src_rx:
                        item_tv["cn_pattern"] = joined_src_rx
                        item_tv["cn_is_regex"] = True
                    if fam_chapters is not None:
                        item_tv["chapters"] = fam_chapters
                    raw_items.append((fid, item_tv))
                    added_any = True
                for s_idx, se in enumerate(valid_src_exprs, 1):
                    item_se: dict[str, Any] = {
                        "id": f"{fid}_SRC_{s_idx:02d}",
                        "mode": "source_to_vi",
                        "target_side": "source",
                        "pattern": se,
                    }
                    if joined_tgt_rx:
                        item_se["target_pattern"] = joined_tgt_rx
                        item_se["target_is_regex"] = True
                    if fam_chapters is not None:
                        item_se["chapters"] = fam_chapters
                    raw_items.append((fid, item_se))
                    added_any = True
                if not added_any:
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_PATTERN_FILE",
                        f"families[{fidx}] must contain non-empty 'patterns', 'target_variants', or 'source_expressions'",
                    )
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
    valid_modes = {"literal", "regex", "vi_to_cn_reverse", "source_to_vi"}
    for idx, (fid, item) in enumerate(raw_items, 1):
        mode = str(item.get("mode") or item.get("type") or "literal").strip()
        if mode not in valid_modes:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "INVALID_PATTERN_MODE",
                f"Pattern {idx} has unsupported mode {mode!r}; expected one of {sorted(valid_modes)}",
            )
        pat_str = item.get("pattern") or item.get("query") or item.get("vi_pattern") or item.get("source_pattern")
        if not isinstance(pat_str, str) or not pat_str.strip():
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_STRING", f"Pattern {idx} missing non-empty 'pattern'")

        pid = str(item.get("pattern_id") or item.get("id") or f"PAT_{idx:03d}")
        case_sensitive = item.get("case_sensitive")
        ignore_case = item.get("ignore_case")
        is_regex = mode == "regex" or (mode == "source_to_vi" and item.get("is_regex") is True)
        if is_regex:
            re_flags = re.IGNORECASE if (ignore_case is True or case_sensitive is False) else 0
            try:
                rx = re.compile(pat_str, re_flags)
            except re.error as exc:
                raise cm.NWUError(
                    cm.EXIT_USAGE,
                    "INVALID_PATTERN_REGEX",
                    f"Invalid regex in pattern {pid!r}: {exc}",
                ) from exc
            if rx.fullmatch(" ") or _has_zero_width_probe_match(rx):
                raise cm.NWUError(
                    cm.EXIT_USAGE,
                    "INVALID_PATTERN_REGEX",
                    f"Zero-width or bare space regex match forbidden in pattern {pid!r}: {pat_str!r}",
                )
        else:
            re_flags = 0 if case_sensitive is True else re.IGNORECASE
            rx = re.compile(re.escape(pat_str), re_flags)

        cn_rx: re.Pattern[str] | None = None
        has_primary_pat = bool(item.get("pattern") or item.get("query") or item.get("vi_pattern"))
        cn_pat = (
            item.get("cn_pattern")
            if item.get("cn_pattern") is not None
            else (
                item.get("cn_expected")
                if item.get("cn_expected") is not None
                else (item.get("source_pattern") if has_primary_pat else None)
            )
        )
        if mode == "source_to_vi" and item.get("cn_pattern") is None and item.get("cn_expected") is None:
            cn_pat = None
        if cn_pat is not None:
            if not isinstance(cn_pat, str) or not cn_pat.strip():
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
                if cn_rx.fullmatch(" ") or _has_zero_width_probe_match(cn_rx):
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_CN_PATTERN_REGEX",
                        f"Zero-width or bare space cn_pattern regex match forbidden in {pid!r}: {cn_pat!r}",
                    )
            else:
                cn_rx = re.compile(re.escape(cn_pat))

        vi_rx: re.Pattern[str] | None = None
        vi_pat = item.get("target_pattern") if item.get("target_pattern") is not None else item.get("vi_expected")
        if vi_pat is not None:
            if not isinstance(vi_pat, str) or not vi_pat.strip():
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_STRING", f"Pattern {pid!r} has invalid 'target_pattern'")
            if item.get("target_is_regex") is True:
                try:
                    vi_rx = re.compile(vi_pat, re.IGNORECASE)
                except re.error as exc:
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_PATTERN_REGEX",
                        f"Invalid target_pattern regex in {pid!r}: {exc}",
                    ) from exc
                if vi_rx.fullmatch(" ") or _has_zero_width_probe_match(vi_rx):
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "INVALID_PATTERN_REGEX",
                        f"Zero-width or bare space target_pattern regex match forbidden in {pid!r}: {vi_pat!r}",
                    )
            else:
                vi_rx = re.compile(re.escape(vi_pat), re.IGNORECASE)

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

        raw_side = item.get("target_side") if item.get("target_side") is not None else item.get("target_file")
        target_side = _normalize_target_side(raw_side)
        if mode == "vi_to_cn_reverse":
            target_side = "reader"
        elif mode == "source_to_vi":
            target_side = "source"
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
                "vi_pattern": vi_pat,
                "vi_regex": vi_rx,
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
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_CN_PATTERN_REGEX", "Zero-width or bare space cn_pattern regex match forbidden")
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


def _aligned_reader_context(
    rdr_sl: cm.ChapterSlice | None,
    src_sl: cm.ChapterSlice,
    hit_rel_idx: int,
    vi_rx: re.Pattern[str] | None,
) -> tuple[list[str], bool]:
    """Retrieve aligned Reader sentences strictly on exact VI anchor or 1:1 paragraph parity."""
    if rdr_sl is None:
        return [], False
    rdr_full = rdr_sl.raw_bytes.decode("utf-8")
    src_paras = _body_paragraphs(src_sl)
    rdr_paras = _body_paragraphs(rdr_sl)
    same_para_count = bool(src_paras and rdr_paras and len(src_paras) == len(rdr_paras))
    mapped_rdr_para: dict[str, Any] | None = None
    if same_para_count:
        src_p_idx = 0
        for i, sp in enumerate(src_paras):
            if sp["rel_idx"] <= hit_rel_idx:
                src_p_idx = i
        mapped_rdr_para = rdr_paras[src_p_idx]

    if vi_rx is not None:
        matches = list(vi_rx.finditer(rdr_full))
        if any(m.start() == m.end() for m in matches):
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_PATTERN_REGEX", "Zero-width or bare space target_pattern regex match forbidden")
        if len(matches) == 1:
            return _extract_context_sentences(rdr_full, needle=matches[0].group(0)), True
        if len(matches) > 1:
            if mapped_rdr_para is not None and vi_rx.search(mapped_rdr_para["text"]):
                return _extract_context_sentences(
                    rdr_full, needle=mapped_rdr_para["text"][:30], target_line_idx=mapped_rdr_para["rel_idx"]
                ), True
            return [], False

    if mapped_rdr_para is not None:
        return _extract_context_sentences(
            rdr_full, needle=mapped_rdr_para["text"][:30], target_line_idx=mapped_rdr_para["rel_idx"]
        ), True

    return [], False


def cmd_sweep_family(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id)
    staging_dir = batch_dir / "staging"

    use_draft = bool(getattr(args, "draft", False))
    chapters_arg = getattr(args, "chapters", None)
    requested_chapters: set[int] | None = (
        set(cm.parse_chapter_selection(chapters_arg)) if chapters_arg else None
    )

    pattern_path = cm.check_input_path(args.pattern_file, workspace, novel_id=novel_id) if args.pattern_file else None
    reader_path, reader_label = _resolve_target_reader(batch_dir, use_draft)
    source_clean_path = batch_dir / "SOURCE_CLEAN.txt"

    input_paths = [reader_path, novel_dir / "NOVEL_PROFILE.json", batch_dir / "BATCH_STATE.json"]
    if source_clean_path.exists():
        input_paths.append(source_clean_path)

    out_path = cm.check_output_path(
        args.out,
        staging_dir,
        workspace,
        novel_id=novel_id,
        input_paths=input_paths+([pattern_path] if pattern_path else []),
    ) if args.out else None

    patterns = _parse_pattern_file(pattern_path) if pattern_path else _compile_family([
        dict(pattern=pat, mode="regex" if args.regex else "literal",target_side=args.side) for pat in args.pattern])
    profile = cm.load_novel_profile(workspace, novel_dir)
    state = cm.load_batch_state(workspace,batch_dir) if (batch_dir/"BATCH_STATE.json").exists() else {}
    coord_mode: str = profile["coord_mode"]
    nk_records = scoped_notes(cm.read_negative_keep(workspace, novel_dir),state)

    needs_reader = any(p["target_side"] == "reader" for p in patterns)
    rdr_by_ch: dict[int, cm.ChapterSlice] = {}
    rdr_ne_map: dict[int, int] = {}
    if needs_reader or reader_path.is_file():
        rdr_bytes, rdr_full_text = _read_utf8_allow_fffd(reader_path, reader_label)
        rdr_slices = _parse_chapters_for_radar(rdr_bytes, profile, mode="reader")
        if needs_reader and not rdr_slices:
            raise cm.NWUError(cm.EXIT_IO, "NO_CHAPTERS_PARSED", f"sweep-family failed closed: 0 chapters parsed from {reader_path}")
        for sl in rdr_slices:
            if sl.chapter_num in rdr_by_ch:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "DUPLICATE_CHAPTER_HEADING",
                    f"Duplicate chapter heading {sl.chapter_num} in {reader_label}",
                )
            rdr_by_ch[sl.chapter_num] = sl
        rdr_ne_map = _build_global_nonempty_map(rdr_full_text)

    needs_source = any(
        p["mode"] in {"vi_to_cn_reverse", "source_to_vi"} or p["target_side"] == "source" or p["cn_regex"] is not None
        for p in patterns
    )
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

    if use_draft:
        allowed = cm.draft_scope(batch_dir)
        if allowed is not None:
            if requested_chapters is not None and not requested_chapters <= allowed:
                raise cm.NWUError(cm.EXIT_CONFLICT, "CHAPTER_OUT_OF_W4_SCOPE", str(sorted(requested_chapters-allowed)))
            if requested_chapters is None:
                requested_chapters = allowed
    if requested_chapters is not None:
        scope_chapters: set[int] | None = set(requested_chapters)
    elif use_draft and rdr_by_ch:
        scope_chapters = set(rdr_by_ch.keys())
    else:
        scope_chapters = None

    protected_cache: dict[int, dict[int, list[str]]] = {}

    def _get_rdr_protected(ch_id: int) -> dict[int, list[str]]:
        if ch_id not in protected_cache:
            sl = rdr_by_ch.get(ch_id)
            protected_cache[ch_id] = _build_protected_by_line(nk_records, sl) if sl is not None else {}
        return protected_cache[ch_id]

    hits: list[dict[str, Any]] = []
    scanned_chapters: set[int] = set()
    outside_scope_chapters: set[int] = set()
    outside_scope_total = 0
    outside_examples_per_ch: dict[int, list[dict[str, Any]]] = {}

    for spec in patterns:
        side_map = src_by_ch if spec["target_side"] == "source" else rdr_by_ch
        side_ne_map = src_ne_map if spec["target_side"] == "source" else rdr_ne_map
        side_file_label = "SOURCE_CLEAN.txt" if spec["target_side"] == "source" else reader_label
        if spec["chapters"] is not None or requested_chapters is not None:
            missing_chs = sorted((set(spec["chapters"] or []) | (requested_chapters or set())) - side_map.keys())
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
            in_scope = scope_chapters is None or ch_id in scope_chapters
            if in_scope:
                scanned_chapters.add(ch_id)
            sl = side_map[ch_id]
            ch_full = sl.raw_bytes.decode("utf-8")
            rdr_prot = _get_rdr_protected(ch_id) if spec["target_side"] == "reader" else {}
            for entry in _chapter_lines_with_coords(sl, side_ne_map):
                ltxt = entry["text"]
                if not ltxt:
                    continue
                line_prot = rdr_prot.get(entry["abs_line"], []) if spec["target_side"] == "reader" else []
                for m in spec["regex"].finditer(ltxt):
                    if m.start() == m.end():
                        raise cm.NWUError(
                            cm.EXIT_USAGE,
                            "INVALID_PATTERN_REGEX",
                            f"Zero-width or bare space regex match forbidden in pattern {spec['pattern_id']!r}: {spec['pattern']!r}",
                        )
                    matched_text = m.group(0)
                    anchor = _format_anchor(coord_mode, entry["abs_line"], entry["nonempty_idx"], ltxt)
                    ctx_sents = _extract_context_sentences(ch_full, needle=matched_text, target_line_idx=entry["rel_idx"], column=m.start())

                    if not in_scope:
                        outside_scope_chapters.add(ch_id)
                        outside_scope_total += 1
                        ex_list = outside_examples_per_ch.setdefault(ch_id, [])
                        if len(ex_list) < 3:
                            ex_list.append(
                                {
                                    "chapter_id": ch_id,
                                    "family_id": spec["family_id"],
                                    "pattern_id": spec["pattern_id"],
                                    "target_side": spec["target_side"],
                                    "anchor": anchor,
                                    "matched_text": matched_text,
                                    "example": next((s for s in ctx_sents if matched_text in s), ltxt),
                                }
                            )
                        continue

                    src_ctx: list[str] | None = None
                    src_aligned: bool | None = None
                    rdr_ctx: list[str] | None = None
                    rdr_aligned: bool | None = None
                    if spec["target_side"] == "reader" and (spec["mode"] == "vi_to_cn_reverse" or spec["cn_regex"] is not None):
                        src_ctx, src_aligned = _aligned_source_context(
                            src_by_ch.get(ch_id),
                            sl,
                            entry["rel_idx"],
                            spec["cn_regex"],
                        )
                    elif spec["target_side"] == "source" and ch_id in rdr_by_ch:
                        rdr_ctx, rdr_aligned = _aligned_reader_context(
                            rdr_by_ch.get(ch_id),
                            sl,
                            entry["rel_idx"],
                            spec["vi_regex"],
                        )

                    span_protected = (
                        _is_span_protected(line_prot, ltxt, (m.start(), m.end()))
                        if spec["target_side"] == "reader"
                        else False
                    )
                    hit_rec: dict[str, Any] = {
                        "hit_id": f"HIT_{len(hits) + 1:04d}",
                        "kind": "family_hit",
                        "type": "family_hit",
                        "family_id": spec["family_id"],
                        "pattern_id": spec["pattern_id"],
                        "mode": spec["mode"],
                        "chapter_id": ch_id,
                        "coord_mode": coord_mode,
                        "anchor": anchor,
                        "message": f"Family {spec['family_id']}/{spec['pattern_id']} ({spec['target_side']}): matched {matched_text!r}",
                        "matched_text": matched_text,
                        "context_sentences": ctx_sents[:3],
                        "source_context_sentences": src_ctx[:3] if src_ctx is not None else None,
                        "source_context_aligned": src_aligned,
                        "detail": {
                            "file": side_file_label,
                            "pattern": spec["pattern"],
                            "target_side": spec["target_side"],
                            "abs_line": entry["abs_line"],
                            "nonempty_idx": entry["nonempty_idx"],
                            "span": [m.start(), m.end()],
                            "cn_pattern": spec["cn_pattern"],
                            "line_text": ltxt,
                            "protected": span_protected,
                        },
                        "semantic_verdict": None,
                    }
                    if rdr_ctx is not None:
                        hit_rec["reader_context_sentences"] = rdr_ctx[:3]
                        hit_rec["reader_context_aligned"] = rdr_aligned
                    hits.append(hit_rec)

    data = cm.dump_jsonl_bytes(hits)
    scenes = cm.scene_page([dict(file=h["detail"]["file"], chapter_id=h["chapter_id"],
        line=h["detail"]["abs_line"],span=h["detail"]["span"],text=h["matched_text"],
        context=h["context_sentences"], protected=h["detail"]["protected"],
        parallel="\n".join((h.get("reader_context_sentences") if h["detail"]["target_side"]=="source" else h.get("source_context_sentences")) or []),
        aligned=h.get("reader_context_aligned",h["source_context_aligned"])) for h in hits],args)
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with out_path.open("xb") as stream:
                stream.write(data)
        except FileExistsError as exc:
            raise cm.NWUError(cm.EXIT_CONFLICT, "OUTPUT_ALREADY_EXISTS", f"Choose a new path. Preserved {out_path}.") from exc
        if out_path.read_bytes() != data:
            raise cm.NWUError(cm.EXIT_IO, "READBACK_SHA_MISMATCH", f"Could not verify {out_path}.")
        out_sha = cm.sha256_bytes(data)
    hits_by_family = dict(sorted(Counter(h["family_id"] for h in hits).items()))
    outside_scope_examples = [
        ex for ch_id in sorted(outside_examples_per_ch) for ex in outside_examples_per_ch[ch_id]
    ]

    return {
        "status": "OK",
        "operation": "radar.sweep-family",
        "novel_id": novel_id,
        "batch_id": batch_id,
        "target_file": reader_label,
        "draft": use_draft,
        "coord_mode": coord_mode,
        "out": str(out_path) if out_path else None,
        "scenes": scenes,
        "out_sha256": out_sha if out_path else None,
        "patterns_evaluated": len(patterns),
        "chapters_scanned": sorted(scanned_chapters),
        "total_hits": len(hits),
        "hits_by_family": hits_by_family,
        "outside_scope_chapters": sorted(outside_scope_chapters),
        "outside_scope_total": outside_scope_total,
        "outside_scope_examples": outside_scope_examples,
    }


# ---------------------------------------------------------------------------
# CLI Argument Parser & Entrypoint
# ---------------------------------------------------------------------------

def build_parser() -> cm.NWUArgumentParser:
    p = cm.NWUArgumentParser(prog="radar.py", description="NWU Layer-1 W4 Radar & Layer-3 Family Sweeper Helper")
    cm.add_global_flags(p)
    sub = p.add_subparsers(dest="subcommand", required=True)

    sp = sub.add_parser("scan")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--out", required=True, help="Write JSON Lines (.jsonl)")
    sp.add_argument("--draft", action="store_true", help="Scan working draft from cm.w4_target(batch_dir) instead of Reader_CURRENT.txt")
    sp.add_argument("--chapters", default=None, help="Optional chapter scope filter (e.g. '1-3,5')")

    sp = sub.add_parser("sweep-family")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    select = sp.add_mutually_exclusive_group(required=True)
    select.add_argument("--pattern-file")
    select.add_argument("--pattern", action="append", help="Repeat for each literal or expression")
    sp.add_argument("--regex", action="store_true")
    sp.add_argument("--side", choices=("source","reader"),default="reader")
    sp.add_argument("--limit", type=int, default=10)
    sp.add_argument("--offset", type=int, default=0)
    sp.add_argument("--out")
    sp.add_argument("--draft", action="store_true", help="Sweep working draft from cm.w4_target(batch_dir) instead of Reader_CURRENT.txt")
    sp.add_argument("--chapters", default=None, help="Optional chapter scope filter (outside-scope hits are summarized without writing to --out)")

    return p


def _dispatch(argv: list[str]) -> tuple[dict[str, Any], bool]:
    parser = build_parser()
    args = parser.parse_args(argv)
    workspace = cm.resolve_workspace_root(args.workspace)
    as_json = bool(getattr(args, "json", False))

    handlers = {
        "scan": cmd_scan,
        "sweep-family": cmd_sweep_family,
    }
    with cm.helper_system_lease(workspace, f"radar.{args.subcommand}"):
        return handlers[args.subcommand](workspace, args), as_json


def main(argv: list[str] | None = None) -> int:
    return cm.run_cli_main(_dispatch, argv)


if __name__ == "__main__":
    sys.exit(main())
