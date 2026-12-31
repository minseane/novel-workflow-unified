"""NWU Helper 4: export.py — Novel-Level & Single-Batch Export (TXT, Markdown, EPUB 3, Custom, ZIP).

100% Python 3 stdlib, Windows UTF-8 explicit I/O, novel-agnostic.
Implements subcommands:
  w5-export
"""

from __future__ import annotations

import argparse
import html
import io
import re
import string
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from workflow.helpers import _common as cm  # noqa: E402
from workflow.helpers import inline_notes  # noqa: E402


# ---------------------------------------------------------------------------
# Formatting, Author-Note Detection & RTL Helpers
# ---------------------------------------------------------------------------

ALLOWED_CUSTOM_SPLIT_MODES = frozenset({"single_file", "per_chapter", "every_n_chapters"})
_SAFE_EXPORT_FORMAT_SPEC_RE = re.compile(r"^[0-9]*[dxX]?$")
_VI_HEADING_SUBTITLE_RE = re.compile(
    r"^(?:\*{0,3}\s*)?(?:Chương|Chuong|Chapter|Ch\.|Hồi|Hoi)\s*[0-9]+(?:\.[0-9]+)?\s*(?:[:：.\-—–|]|\s+)\s*(.+)$",
    re.IGNORECASE,
)
_SCENE_BREAK_EXPORT_RE = re.compile(r"^\s*(?:\*{3,}|-{3,}|\*\s+\*\s+\*|＊\s*＊\s*＊)\s*$")
_EPUB_SCENE_BREAK_RE = re.compile(r"^(?:\*\s*\*\s*\*+|\*{3,}|-{3,}|—\s*—(?:\s*—)*)$")

# Author-note vs scene-break & translator-note patterns
_GENERIC_DASH_SEP_RE = re.compile(r"^\s*(?:-{3,}|={3,}|_{3,}|~{3,}|[—–―]{3,}|─{3,}|━{3,}|-\s+-\s+-)\s*$")
_STAR_SCENE_BREAK_RE = re.compile(r"^\s*(?:\*{3,}|\*\s+\*\s+\*|＊\s*＊\s*＊)\s*$")
_TRANSLATOR_NOTE_LINE_RE = re.compile(
    r"^\s*(?:[\(\[\{【（*_\-—–]*\s*)?(?:"
    r"chú\s+thích(?:\s+(?:của\s+)?(?:người\s+dịch|dịch\s+giả))?(?:\s*[:：.\-—–\)\]\}】）]|\s*$)|"
    r"lời\s+(?:người\s+dịch|dịch\s+giả)(?:\s*[:：.\-—–\)\]\}】）]|\s*$)|"
    r"(?:người\s+dịch|dịch\s+giả|editor|translator|trans|tl|t/n|tn|nd)\s*[:：]"
    r")",
    re.IGNORECASE,
)
_AUTHOR_NOTE_HEADER_RE = re.compile(
    r"^\s*(?:[\(\[\{【（*_~]*\s*)?(?:"
    r"lời\s+tác\s+giả(?:\s*[:：.\-—–\)\]\}】）]|\s*$)|"
    r"tác\s+giả\s+(?:có\s+lời(?:\s+muốn\s+nói)?|lời\s+nhắn|nhắn\s+nhủ|ghi\s+chú)(?:\s*[:：.\-—–\)\]\}】）]|\s*$)|"
    r"tác\s+giả\s+(?:nói|nhắn)\s*[:：]|"
    r"ghi\s+chú\s+(?:của\s+)?tác\s+giả(?:\s*[:：.\-—–\)\]\}】）]|\s*$)|"
    r"tác\s+giả\s*[:：]|"
    r"tái\s+bút\s*[:：.\-—–]|"
    r"p\.?\s*s\.?\s*[0-9]*\s*[:：.\-—–]|"
    r"p/s\s*[:：.\-—–]|"
    r"author(?:'s)?\s+note(?:\s*[:：.\-—–\)\]\}】）]|\s*$)|"
    r"a/n\s*[:：.\-—–]|"
    r"作者(?:的话|的話|有话说|有話說|菌|ps|PS)(?:\s*[:：.\-—–\)\]\}】）]|\s*$)"
    r")",
    re.IGNORECASE,
)
_AUTHOR_NOTE_CTA_RE = re.compile(
    r"^\s*(?:[\(\[\{【（*_~]*\s*)?(?:"
    r"(?:cầu|xin)\s+(?:nguyệt\s+phiếu|đề\s+cử|phiếu\s+đề\s+cử|phiếu\s+tháng|đặt\s+mua|theo\s+dõi|bình\s+luận|vote)|"
    r"(?:cảm\s+ơn|đa\s+tạ)\s+(?:minh\s+chủ|đại\s+lão|bạn\s+đọc|các\s+bạn|mọi\s+người)\s+(?:đã\s+)?(?:ủng\s+hộ|tặng|đề\s+cử|bỏ\s+phiếu|đặt\s+mua|donate|thưởng)|"
    r"(?:求月票|求推荐票|求訂閱|求订阅|感谢盟主|感谢打赏|感謝盟主|感謝打賞)"
    r")",
    re.IGNORECASE,
)
_DIALOGUE_START_RE = re.compile(r'^\s*[“"‘\'«「『]')
_DIALOGUE_INLINE_RE = re.compile(r'[“"«「『][^”"»」』]{2,}[”"»」』]')
_BRACKET_PAIRS = {"(": ")", "[": "]", "{": "}", "【": "】", "（": "）"}

# RTL script & language detection
_RTL_CHAR_RE = re.compile(
    r"[\u0590-\u05FF\u0600-\u06FF\u0700-\u074F\u0750-\u077F\u0780-\u07BF"
    r"\u07C0-\u07FF\u08A0-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]"
)
_HEBREW_CHAR_RE = re.compile(r"[\u0590-\u05FF\uFB1D-\uFB4F]")
_LTR_CHAR_RE = re.compile(r"[A-Za-z\u00C0-\u024F\u1E00-\u1EFF\u4E00-\u9FFF]")
_RTL_LANG_SUBTAGS = frozenset({"ar", "he", "iw", "fa", "ur", "ps", "sd", "yi", "ug", "dv", "syr"})


def _safe_format_export_template(tpl: str, values: dict[str, Any], allowed_fields: frozenset[str], *, label: str) -> str:
    """Safely render declarative custom export templates via string.Formatter (blocks ./[/!/unknown fields)."""
    out: list[str] = []
    try:
        parsed = list(string.Formatter().parse(tpl))
    except ValueError as exc:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TEMPLATE_SYNTAX", f"Invalid {label} template {tpl!r}: {exc}") from exc
    for literal_text, field_name, format_spec, conversion in parsed:
        out.append(literal_text)
        if field_name is None:
            continue
        if conversion is not None:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TEMPLATE_FIELD", f"{label} template forbids conversion '!{conversion}'")
        if not field_name or "." in field_name or "[" in field_name or "]" in field_name:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TEMPLATE_FIELD", f"{label} template forbids placeholder {{{field_name}}}")
        if field_name not in allowed_fields:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TEMPLATE_FIELD", f"{label} placeholder {{{field_name}}} not in {sorted(allowed_fields)}")
        spec = format_spec or ""
        if spec:
            if not _SAFE_EXPORT_FORMAT_SPEC_RE.fullmatch(spec):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TEMPLATE_SPEC", f"{label} disallowed format spec {spec!r}")
            width_digits = spec.rstrip("dxX")
            if width_digits and (len(width_digits) > 2 or int(width_digits) > 12):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TEMPLATE_SPEC", f"{label} format width > 12 forbidden: {spec!r}")
            if spec[-1] in {"d", "x", "X"} and (not isinstance(values[field_name], int) or isinstance(values[field_name], bool)):
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TEMPLATE_SPEC", f"{label} numeric format spec {spec!r} requires integer placeholder {{{field_name}}}")
        rendered_piece = format(values[field_name], spec)
        if len(rendered_piece) > 512:
            raise cm.NWUError(cm.EXIT_USAGE, "TEMPLATE_FIELD_TOO_LONG", f"{label} placeholder {{{field_name}}} exceeds 512 chars")
        out.append(rendered_piece)
    return "".join(out)


def _extract_vi_subtitle(heading: str) -> str:
    s = heading.strip()
    m = _VI_HEADING_SUBTITLE_RE.match(s)
    if m:
        return m.group(1).strip()
    for sep in (":", "：", "—", "–"):
        if sep in s:
            return s.split(sep, 1)[1].strip()
    return ""


def _canonical_chapter_label(chapters: list[int]) -> str:
    if len(chapters) == 1:
        return f"C{chapters[0]}"
    if chapters == list(range(chapters[0], chapters[-1] + 1)):
        return f"C{chapters[0]}_{chapters[-1]}"
    if len(chapters) <= 5:
        return "C" + "_".join(str(c) for c in chapters)
    return f"C{chapters[0]}_{chapters[-1]}_sel{len(chapters)}"


def _join_chapter_bytes(
    chunks: list[bytes],
    *,
    default_eol: bytes = b"\n",
    ensure_trailing_eol: bool = True,
    gap: int = 1,
) -> bytes:
    """Concatenate chapter byte slices safely so cross-batch merges never glue headings onto prior lines."""
    non_empty = [c for c in chunks if c]
    if not non_empty:
        return b""
    out_parts: list[bytes] = []
    last_idx = len(non_empty) - 1
    for idx, chunk in enumerate(non_empty):
        need = gap if idx < last_idx else int(ensure_trailing_eol)
        tail = chunk[len(chunk.rstrip(b"\r\n")):]
        eol = b"\r\n" if b"\r\n" in chunk else b"\n" if b"\n" in chunk else default_eol
        out_parts.append(chunk + eol * max(0, need - len(tail.splitlines())))
    return b"".join(out_parts)


def _compile_separator_patterns(profile: dict[str, Any]) -> list[re.Pattern[str]]:
    an_policy = profile.get("author_note_policy") or {}
    sep_regexes: list[re.Pattern[str]] = []
    for idx, pat in enumerate(an_policy.get("separator_patterns") or []):
        try:
            sep_regexes.append(re.compile(pat))
        except re.error as exc:
            raise cm.NWUError(
                cm.EXIT_USAGE,
                "INVALID_AUTHOR_NOTE_REGEX",
                f"Invalid author_note_policy.separator_patterns[{idx}]: {exc}",
            ) from exc
    return sep_regexes


def _resolve_strip_author_notes(
    profile: dict[str, Any],
    publish_format: str,
    cli_mode: str = "auto",
) -> bool:
    """Default KEEP for publish outputs; strip only when explicitly chosen by CLI or locked novel/channel policy."""
    if cli_mode == "keep":
        return False
    if cli_mode == "strip":
        return True
    an_policy = profile.get("author_note_policy") or {}
    if not isinstance(an_policy, dict):
        return False
    if an_policy.get("strip_for_publish") is True:
        return True
    channels = an_policy.get("strip_for_channels")
    if isinstance(channels, list):
        return publish_format in channels
    return an_policy.get("strip_for_hako") is True


def _mask_inline_notes_for_author_check(line: str) -> str:
    """Remove valid translator [[note: ...]] spans before testing whether a line is an author-note header."""
    if inline_notes.OPEN_MARKER not in line:
        return line
    try:
        spans = inline_notes.parse_inline_notes(line)
    except inline_notes.InlineNoteError:
        return line
    if not spans:
        return line
    parts: list[str] = []
    last = 0
    for sp in spans:
        parts.append(line[last : sp.start])
        last = sp.end
    parts.append(line[last:])
    return "".join(parts)


def _is_explicit_author_note_line(line: str) -> bool:
    s = _mask_inline_notes_for_author_check(line).strip()
    if not s:
        return False
    if _DIALOGUE_START_RE.match(s):
        return False
    if _TRANSLATOR_NOTE_LINE_RE.match(s):
        return False
    return bool(_AUTHOR_NOTE_HEADER_RE.match(s) or _AUTHOR_NOTE_CTA_RE.match(s))


def _is_translator_note_line(line: str) -> bool:
    raw_s = line.strip()
    if not raw_s:
        return False
    if _TRANSLATOR_NOTE_LINE_RE.match(raw_s):
        return True
    if inline_notes.OPEN_MARKER in raw_s and not _is_explicit_author_note_line(raw_s):
        return True
    return False


def _is_self_contained_bracketed_note(line: str) -> bool:
    s = _mask_inline_notes_for_author_check(line).strip()
    if len(s) < 2:
        return False
    expected_close = _BRACKET_PAIRS.get(s[0])
    return expected_close is not None and s.endswith(expected_close)


def _is_author_note_section_header(line: str) -> bool:
    """Return True only for bare or title-like author-note section headers (never completed sentences/CTAs)."""
    s = _mask_inline_notes_for_author_check(line).strip()
    if not s or _is_self_contained_bracketed_note(s):
        return False
    m = _AUTHOR_NOTE_HEADER_RE.match(s)
    if not m:
        return False
    rest = s[m.end() :].lstrip(" :：-—–").strip()
    if not rest:
        return True
    if len(s) > 90 or len(rest) > 75:
        return False
    if re.search(r"(?:[.!?。！？…](?:\s|$)|[,，;；])", rest):
        return False
    if _AUTHOR_NOTE_CTA_RE.match(rest):
        return False
    return True


def _is_narrative_segment(seg_lines: list[str]) -> bool:
    """Return True when a post-separator block clearly reads as story prose or translator note, not an author note."""
    ne = [ln.strip() for ln in seg_lines if ln.strip()]
    if not ne:
        return False
    if any(_is_translator_note_line(ln) for ln in ne):
        return True
    if any(_DIALOGUE_START_RE.match(ln) or _DIALOGUE_INLINE_RE.search(ln) for ln in ne):
        return True
    total_chars = sum(len(ln) for ln in ne)
    if len(ne) >= 2 and total_chars >= 180:
        return True
    if total_chars >= 240:
        return True
    return False


def _strip_real_author_notes(
    body_lines: list[str],
    sep_regexes: list[re.Pattern[str]],
    *,
    chapter_num: int,
) -> tuple[list[str], bool, list[dict[str, Any]]]:
    """Strip only verified author-note blocks while preserving scene breaks, following prose, and translator inline notes.

    Ambiguous separators are preserved intact and reported in the returned advisories list.
    """
    def _is_configured_sep(line: str) -> bool:
        return bool(sep_regexes) and any(rx.search(line) for rx in sep_regexes)

    def _is_dash_or_configured_sep(line: str) -> bool:
        return _is_configured_sep(line) or bool(_GENERIC_DASH_SEP_RE.match(line))

    def _is_any_boundary_sep(line: str) -> bool:
        return _is_dash_or_configured_sep(line) or bool(_STAR_SCENE_BREAK_RE.match(line))

    kept_lines: list[str] = []
    stripped_any = False
    def resume_at(start, end):
        for k in range(start+1,end):
            text = body_lines[k]
            if (_DIALOGUE_START_RE.match(text) or re.match(r"^\s*[—–『]",text)
                    or "[[note:" in text or _is_translator_note_line(text)):
                if any(line.strip() for line in body_lines[start+1:k]):
                    ambiguous.append(dict(chapter=chapter_num,line=start+2,reason="ambiguous_tail_kept",
                                          separator="",preview=body_lines[start][:80]))
                resume = start + 1
                if not kept_lines or not kept_lines[-1].strip():
                    while resume < k and not body_lines[resume].strip():
                        resume += 1
                return resume
        return None

    ambiguous: list[dict[str, Any]] = []
    n = len(body_lines)
    i = 0

    while i < n:
        ln = body_lines[i]
        is_dash_or_cfg = _is_dash_or_configured_sep(ln)
        is_star_sb = bool(_STAR_SCENE_BREAK_RE.match(ln))

        if is_dash_or_cfg or is_star_sb:
            next_sep = n
            for j in range(i + 1, n):
                if _is_any_boundary_sep(body_lines[j]):
                    next_sep = j
                    break
            seg = body_lines[i + 1 : next_sep]
            seg_ne = [(k, body_lines[k]) for k in range(i + 1, next_sep) if body_lines[k].strip()]

            # Star scene break is ONLY treated as an author-note delimiter when explicitly configured
            # OR immediately followed by an explicit author-note line.
            if is_star_sb and not is_dash_or_cfg:
                if not seg_ne or not _is_explicit_author_note_line(seg_ne[0][1]):
                    kept_lines.append(ln)
                    i += 1
                    continue

            if not seg_ne:
                if next_sep == n and is_dash_or_cfg:
                    ambiguous.append(
                        {
                            "chapter": chapter_num,
                            "line": i + 2,
                            "separator": ln.strip(),
                            "preview": "",
                            "reason": "trailing_separator_without_content",
                        }
                    )
                kept_lines.append(ln)
                i += 1
                continue

            first_idx, first_text = seg_ne[0]
            if _is_explicit_author_note_line(first_text):
                # Verified real author-note block
                if next_sep < n:
                    has_content_after = any(body_lines[m].strip() for m in range(next_sep + 1, n))
                    if not has_content_after:
                        stripped_any = True
                        i = n
                        continue
                    # Preserve a closing star scene break when the opening sep was not a star scene break
                    if _STAR_SCENE_BREAK_RE.match(body_lines[next_sep]) and not is_star_sb:
                        stripped_any = True
                        i = next_sep
                        continue
                    # Otherwise consume opening sep + author note + closing delimiter, preserving prose after
                    stripped_any = True
                    i = next_sep + 1
                    while i < n and not body_lines[i].strip() and (not kept_lines or not kept_lines[-1].strip()):
                        i += 1
                    continue

                resume = resume_at(first_idx, n)
                if resume is not None:
                    stripped_any = True
                    i = resume
                    continue
                # No closing separator before EOF: check if a single bracketed author note precedes real prose
                if (
                    _is_self_contained_bracketed_note(first_text)
                    and len(seg_ne) > 1
                    and _is_narrative_segment([t for _, t in seg_ne[1:]])
                ):
                    kept_lines.append(ln)
                    stripped_any = True
                    i = first_idx + 1
                    continue

                # Check if main story prose clearly resumes after a blank line (e.g., dialogue / narrative)
                stop_idx = n
                seen_blank = False
                is_trailing_titled_note = (
                    any(x.strip() for x in kept_lines)
                    and _is_author_note_section_header(first_text)
                )
                for k in range(first_idx + 1, n):
                    cur = body_lines[k]
                    if not cur.strip():
                        seen_blank = True
                        continue
                    if seen_blank and not _is_explicit_author_note_line(cur):
                        rem = body_lines[k:n]
                        if (_is_translator_note_line(cur) or _DIALOGUE_START_RE.match(cur)
                                or _DIALOGUE_INLINE_RE.search(cur)
                                or (_is_narrative_segment(rem) and not is_trailing_titled_note)):
                            stop_idx = k
                            break
                stripped_any = True
                if stop_idx < n:
                    i = stop_idx
                    if kept_lines and kept_lines[-1].strip():
                        kept_lines.append("")
                else:
                    i = n
                continue

            # Not an explicit author-note header: preserve scene break & story prose; report ambiguous separators
            if _is_narrative_segment(seg) and not (is_dash_or_cfg and next_sep==n):
                kept_lines.append(ln)
                i += 1
                continue

            has_more_after = next_sep < n and any(body_lines[m].strip() for m in range(next_sep + 1, n))
            if is_dash_or_cfg:
                ambiguous.append(
                    {
                        "chapter": chapter_num,
                        "line": i + 2,
                        "separator": ln.strip(),
                        "preview": first_text.strip()[:120],
                        "reason": "ambiguous_mid_chapter_separator_kept" if has_more_after else "ambiguous_trailing_separator_kept",
                    }
                )
            kept_lines.append(ln)
            i += 1
            continue

        # Standalone unseparated explicit author-note block (must start after heading or blank line)
        preceded_by_break = (not kept_lines) or (not kept_lines[-1].strip())
        if preceded_by_break and _is_explicit_author_note_line(ln):
            if _is_self_contained_bracketed_note(ln):
                stripped_any = True
                i += 1
                while i < n and not body_lines[i].strip() and (not kept_lines or not kept_lines[-1].strip()):
                    i += 1
                continue

            next_sep = n
            for j in range(i + 1, n):
                if _is_any_boundary_sep(body_lines[j]):
                    next_sep = j
                    break
            resume = resume_at(i, next_sep)
            if resume is not None:
                stripped_any = True
                i = resume
                continue
            stop_idx = next_sep
            seen_blank = False
            for k in range(i + 1, next_sep):
                cur = body_lines[k]
                if not cur.strip():
                    seen_blank = True
                    continue
                if seen_blank and not _is_explicit_author_note_line(cur):
                    if _is_translator_note_line(cur) or _is_narrative_segment(body_lines[k:next_sep]):
                        stop_idx = k
                        break
            stripped_any = True
            i = stop_idx
            while i < n and not body_lines[i].strip() and (not kept_lines or not kept_lines[-1].strip()):
                i += 1
            continue

        kept_lines.append(ln)
        i += 1

    if stripped_any:
        def first_prose(lines):
            return next((i for i,line in enumerate(lines) if line.strip() and not _is_any_boundary_sep(line)
                         and not _is_translator_note_line(line) and re.sub(r"\[\[note:.*?\]\]", "", line).strip()),None)
        first = first_prose(body_lines)
        if first is not None and first_prose(kept_lines) is None:
            ambiguous.append(dict(chapter=chapter_num,line=first+2,reason="ambiguous_whole_chapter_kept",
                                  separator="",preview=body_lines[first][:80]))
            return body_lines, False, ambiguous
        while kept_lines and not kept_lines[-1].strip():
            kept_lines.pop()
    return kept_lines, stripped_any, ambiguous


_TXT_INLINE = re.compile(
    r"(?<![\w*_`\\])(?P<mark>\*\*|__|`)(?P<body>[^\W\d_]+(?:[ \t]+[^\W\d_]+)*)"
    r"(?P=mark)(?![\w*_`])"
)


def _plain_txt_chapter(text: str) -> str:
    """Unwrap plain prose only, preserving heading, code, escapes and note bytes."""
    head, sep, body = text.partition("\n")
    if not sep or "```" in body or "~~~" in body:
        return text
    pieces = [head, sep]
    start = 0
    for note in inline_notes.parse_inline_notes(body):
        pieces.extend((_TXT_INLINE.sub(r"\g<body>", body[start:note.start]), note.raw_marker))
        start = note.end
    pieces.append(_TXT_INLINE.sub(r"\g<body>", body[start:]))
    return "".join(pieces)


def _format_publish_chapter_detailed(
    sl: cm.ChapterSlice,
    profile: dict[str, Any],
    sep_regexes: list[re.Pattern[str]],
    *,
    apply_hako_prefix: bool,
    strip_author_notes: bool,
) -> tuple[bytes, bool, list[dict[str, Any]]]:
    """Render one chapter for publish export with optional Hako prefix and verified author-note stripping."""
    eol = "\r\n" if b"\r\n" in sl.raw_bytes else ("\r\n" if profile.get("source_eol") == "CRLF" else "\n")
    raw_text = sl.raw_bytes.decode("utf-8", errors="strict")
    had_trailing_eol = raw_text.endswith("\n") or raw_text.endswith("\r")
    lines = raw_text.splitlines()
    if not lines:
        return b"", False, []

    heading = lines[0]
    body_lines = lines[1:]

    prefix_rule = profile.get("reader_prefix_rule") or {}
    has_hako_prefix = "hako_prefix" in prefix_rule
    hako_prefix = str(prefix_rule.get("hako_prefix", ""))
    if apply_hako_prefix:
        if hako_prefix and not heading.startswith(hako_prefix):
            heading = f"{hako_prefix}{heading}"
    else:
        strip_prefix = hako_prefix if has_hako_prefix else "*** "
        heading = cm._strip_hako_prefix(heading, strip_prefix).strip()

    stripped_note = False
    ambiguous: list[dict[str, Any]] = []
    if strip_author_notes:
        body_lines, stripped_note, ambiguous = _strip_real_author_notes(
            body_lines,
            sep_regexes,
            chapter_num=sl.chapter_num,
        )

    out_lines = [heading, *body_lines]
    rendered = eol.join(out_lines)
    if had_trailing_eol or profile.get("trailing_eol", True):
        rendered += eol
    return rendered.encode("utf-8"), stripped_note, ambiguous


def _hako_spacing(text: str) -> str:
    """Expand indented prose only in the Hako derivative, leaving verse and blocks intact."""
    lines = text.replace("\r\n", "\n").split("\n")
    out = [lines[0]]
    for line in lines[1:]:
        if line.startswith("\u3000\u3000") and line[2:3] and not line[2].isspace() and line.rstrip().endswith(tuple('。！？.!?…」』”"')):
            if out[-1].strip():
                out.append("")
            line = line[2:]
        out.append(line)
    return "\n".join(out)


def _detect_direction_and_lang(
    texts: list[str],
    profile: dict[str, Any] | None = None,
    *,
    explicit_lang: str | None = None,
    explicit_rtl: bool | None = None,
) -> tuple[str, bool]:
    """Resolve effective BCP-47 language tag and RTL flag from CLI, profile hints, or text script."""
    prof = profile if isinstance(profile, dict) else {}
    eprof = prof.get("export_profile") if isinstance(prof.get("export_profile"), dict) else {}

    cfg_lang: str | None = explicit_lang
    if not cfg_lang:
        for cand in (eprof.get("language"), prof.get("target_language"), prof.get("language")):
            if isinstance(cand, str) and cand.strip():
                cfg_lang = cand.strip()
                break

    is_rtl: bool | None = explicit_rtl
    if is_rtl is None:
        raw_dir = eprof.get("direction") or eprof.get("page_progression_direction") or prof.get("direction")
        if isinstance(raw_dir, str) and raw_dir.strip().lower() in {"rtl", "ltr"}:
            is_rtl = raw_dir.strip().lower() == "rtl"
        elif isinstance(eprof.get("rtl"), bool):
            is_rtl = eprof["rtl"]
        elif isinstance(prof.get("rtl"), bool):
            is_rtl = prof["rtl"]

    if is_rtl is None and cfg_lang:
        primary = cfg_lang.split("-", 1)[0].split("_", 1)[0].lower()
        if primary in _RTL_LANG_SUBTAGS:
            is_rtl = True

    rtl_count = 0
    hebrew_count = 0
    ltr_count = 0
    for txt in texts:
        rtl_count += len(_RTL_CHAR_RE.findall(txt))
        hebrew_count += len(_HEBREW_CHAR_RE.findall(txt))
        ltr_count += len(_LTR_CHAR_RE.findall(txt))

    if is_rtl is None:
        is_rtl = rtl_count > 0 and rtl_count >= ltr_count

    if cfg_lang:
        lang = cfg_lang
    elif is_rtl:
        lang = "he" if (hebrew_count > 0 and hebrew_count * 2 >= rtl_count) else "ar"
    else:
        lang = "vi"
    return lang, bool(is_rtl)


def _render_markdown_bytes(chapter_payloads: list[tuple[int, bytes]], *, note_mode: str = "keep") -> bytes:
    """Render sequence of (chapter_num, chapter_utf8_bytes) cleanly into UTF-8 LF Markdown."""
    blocks: list[str] = []
    for ch_num, raw in chapter_payloads:
        raw_text = raw.decode("utf-8", errors="strict")
        if note_mode == "keep" and inline_notes.OPEN_MARKER in raw_text:
            raw_text = inline_notes.normalize_multiline_inline_notes(raw_text)
        lines = raw_text.splitlines()
        if not lines:
            continue
        if ch_num == 0:
            body = "\n".join(lines).strip()
            if body:
                blocks.append(body)
            continue
        heading = lines[0].lstrip("#").strip()
        body = "\n".join(lines[1:]).strip()
        blocks.append(f"## {heading}\n\n{body}" if body else f"## {heading}")
    return ("\n\n---\n\n".join(blocks) + "\n").encode("utf-8")


def _xml_safe(text: str) -> str:
    """Strip XML-illegal ASCII control characters while preserving tabs/newlines."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)


def _validate_xml_bytes(data: bytes, label: str) -> bytes:
    try:
        ET.fromstring(data)
    except ET.ParseError as exc:
        raise cm.NWUError(cm.EXIT_IO, "INVALID_EPUB_XML", f"Generated EPUB XML invalid in {label}: {exc}") from exc
    return data


def _build_epub_style_css(*, rtl: bool = False) -> str:
    dir_rules = "  direction: rtl;\n  unicode-bidi: embed;\n" if rtl else ""
    p_align = "  text-align: right;\n" if rtl else "  text-align: justify;\n"
    return (
        "body {\n"
        f"{dir_rules}"
        "  line-height: 1.65;\n"
        "  margin: 1.2em 4%;\n"
        '  font-family: "Noto Serif", "Times New Roman", Cambria, serif;\n'
        "}\n"
        "h1 {\n"
        "  font-size: 1.35em;\n"
        "  line-height: 1.3;\n"
        "  margin: 1.2em 0 0.9em;\n"
        "  text-align: center;\n"
        "}\n"
        "p {\n"
        "  margin: 0.55em 0;\n"
        "  text-indent: 1.5em;\n"
        f"{p_align}"
        "}\n"
        "hr.scene-break {\n"
        "  border: 0;\n"
        "  border-top: 1px solid currentColor;\n"
        "  opacity: 0.35;\n"
        "  width: 32%;\n"
        "  margin: 1.4em auto;\n"
        "}\n"
    )


_EPUB_STYLE_CSS = _build_epub_style_css(rtl=False)


TOC_TITLE_BY_LANG = {
    "vi": "Mục lục",
    "en": "Table of Contents",
    "zh": "目录",
    "ja": "目次",
    "ko": "목차",
    "es": "Índice",
    "id": "Daftar Isi",
    "pt": "Sumário",
    "ru": "Содержание",
    "th": "สารบัญ",
    "fr": "Table des matières",
    "de": "Inhaltsverzeichnis",
    "ar": "فهرس الفصول",
    "tr": "İçindekiler",
    "it": "Indice",
    "hi": "विषय-सूची",
}


def cover_options(args, novel_dir):
    """Read an optional local cover once. Detect media type from bytes."""
    author = getattr(args,"author",None)
    if author is not None and (not author.strip() or re.search(r"[\x00-\x1f]",author)):
        raise cm.NWUError(cm.EXIT_USAGE,"INVALID_AUTHOR","Provide a non-empty name")
    cover = None
    if getattr(args,"cover",None):
        root = cm.assert_no_junction_escape(novel_dir/"assets",novel_dir)
        source = Path(args.cover)
        if not source.is_absolute():
            source = source.absolute() if source.is_file() else root/source
        path = cm.assert_no_junction_escape(source,root)
        data = cm.read_bytes_strict(path)
        if data.startswith(b"\x89PNG\r\n\x1a\n") and path.suffix.lower()==".png":
            cover = ("png","image/png",data)
        elif data.startswith(b"\xff\xd8\xff") and path.suffix.lower() in {".jpg",".jpeg"}:
            cover = ("jpg","image/jpeg",data)
        else:
            raise cm.NWUError(cm.EXIT_USAGE,"INVALID_COVER","Use a PNG or JPEG file matching its extension")
    return dict(cover=cover,author=author)


def _build_epub_bytes(
    title: str,
    novel_id: str,
    chapter_payloads: list[tuple[int, bytes]],
    *,
    note_mode: str = "keep",
    lang: str | None = None,
    rtl: bool | None = None,
    profile: dict[str, Any] | None = None,
    cover: tuple[str,str,bytes] | None = None,
    author: str | None = None,
) -> bytes:
    """Build deterministic valid EPUB 3 (+ NCX fallback) archive with reader-friendly CSS, EPUB 3 footnotes, scene breaks & RTL when applicable."""
    decoded_texts = [raw.decode("utf-8", errors="strict") for _, raw in chapter_payloads]
    eff_lang, eff_rtl = _detect_direction_and_lang(
        decoded_texts,
        profile=profile,
        explicit_lang=lang,
        explicit_rtl=rtl,
    )
    dir_attr = ' dir="rtl"' if eff_rtl else ""
    spine_dir_attr = ' page-progression-direction="rtl"' if eff_rtl else ""

    buf = io.BytesIO()
    zip_dt = (2026, 1, 1, 0, 0, 0)
    modified_iso = "2026-01-01T00:00:00Z"
    toc_heading = TOC_TITLE_BY_LANG.get(eff_lang.split("-")[0].lower(),"Contents")
    safe_title = html.escape(_xml_safe(title))
    safe_novel = html.escape(_xml_safe(novel_id))
    safe_lang = html.escape(_xml_safe(eff_lang))

    def _w(zf: zipfile.ZipFile, name: str, data: bytes, *, compress: int = zipfile.ZIP_DEFLATED) -> None:
        zi = zipfile.ZipInfo(name, date_time=zip_dt)
        zi.compress_type = compress
        zf.writestr(zi, data)

    expected_headings: list[str] = []
    expected_note_counts: list[int] = []

    with zipfile.ZipFile(buf, "w") as zf:
        _w(zf, "mimetype", b"application/epub+zip", compress=zipfile.ZIP_STORED)
        _w(
            zf,
            "META-INF/container.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
                '  <rootfiles>\n'
                '    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>\n'
                '  </rootfiles>\n'
                '</container>\n'
            ).encode("utf-8"),
        )
        _w(zf, "OEBPS/style.css", _build_epub_style_css(rtl=eff_rtl).encode("utf-8"))
        manifest_items = [
            '    <item id="css" href="style.css" media-type="text/css"/>',
            '    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
            '    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        ]
        extra_metadata = f'    <dc:creator>{html.escape(author)}</dc:creator>\n' if author else ""
        if cover:
            ext,media,content = cover
            filename = f"cover.{ext}"
            _w(zf, "OEBPS/"+filename, content)
            manifest_items.append(f'    <item id="cover-image" href="{filename}" media-type="{media}" properties="cover-image"/>')
            extra_metadata += '    <meta name="cover" content="cover-image"/>\n'
        spine_items: list[str] = []
        nav_links: list[str] = []
        ncx_points: list[str] = []
        for idx, (_ch, raw) in enumerate(chapter_payloads, 1):
            raw_text = raw.decode("utf-8", errors="strict")
            if note_mode == "strip":
                raw_text, _ = inline_notes.render_notes_for_text(raw_text, mode="strip")
            else:
                raw_text = inline_notes.normalize_multiline_inline_notes(raw_text)
            lines = raw_text.splitlines()
            if _ch == 0:
                heading = "Front Matter"
                body_paras = [_xml_safe(ln.strip()) for ln in lines if _xml_safe(ln.strip())]
            else:
                raw_heading = lines[0].strip() if lines else f"Chapter {_ch}"
                if inline_notes.OPEN_MARKER in raw_heading:
                    raw_heading, _ = inline_notes.render_notes_for_text(raw_heading, mode="strip")
                heading = _xml_safe(raw_heading.strip() or f"Chapter {_ch}")
                body_paras = [_xml_safe(ln.strip()) for ln in cm.trim_orphan_scene("\n".join(lines[1:])).splitlines() if _xml_safe(ln.strip())]
            expected_headings.append(heading)
            fname = f"ch_{idx:04d}.xhtml"
            item_id = f"ch_{idx:04d}"
            manifest_items.append(f'    <item id="{item_id}" href="{fname}" media-type="application/xhtml+xml"/>')
            spine_items.append(f'    <itemref idref="{item_id}"/>')
            nav_links.append(f'      <li><a href="{fname}">{html.escape(heading)}</a></li>')
            ncx_points.append(
                f'    <navPoint id="navPoint-{idx}" playOrder="{idx}">'
                f'<navLabel><text>{html.escape(heading)}</text></navLabel>'
                f'<content src="{fname}"/></navPoint>'
            )
            body_nodes: list[str] = []
            ch_asides: list[tuple[int, str]] = []
            fn_cursor = 1
            for p in body_paras:
                if _EPUB_SCENE_BREAK_RE.match(p):
                    body_nodes.append('  <hr class="scene-break" />')
                else:
                    p_xhtml, p_asides, fn_cursor = inline_notes.render_paragraph_for_epub_xhtml(
                        p,
                        chapter_num=_ch if _ch > 0 else idx,
                        start_index=fn_cursor,
                    )
                    ch_asides.extend(p_asides)
                    body_nodes.append(f"  <p>{p_xhtml}</p>")
            expected_note_counts.append(len(ch_asides))
            footnotes_block = inline_notes.build_epub_footnotes_section(_ch if _ch > 0 else idx, ch_asides)
            if footnotes_block:
                body_nodes.append(footnotes_block)
            p_html = "\n".join(body_nodes)
            xhtml = (
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<!DOCTYPE html>\n'
                f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="{safe_lang}" lang="{safe_lang}"{dir_attr}>\n'
                f'<head><title>{html.escape(heading)}</title><link rel="stylesheet" type="text/css" href="style.css" /></head>\n'
                '<body>\n'
                f'  <h1>{html.escape(heading)}</h1>\n'
                f'{p_html}\n'
                '</body>\n</html>\n'
            )
            _w(zf, f"OEBPS/{fname}", _validate_xml_bytes(xhtml.encode("utf-8"), fname))

        nav_xhtml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE html>\n'
            f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="{safe_lang}" lang="{safe_lang}"{dir_attr}>\n'
            f'<head><title>{safe_title}</title><link rel="stylesheet" type="text/css" href="style.css" /></head>\n'
            f'<body>\n  <nav epub:type="toc"><h1>{toc_heading}</h1><ol>\n'
            + "\n".join(nav_links)
            + '\n  </ol></nav>\n</body>\n</html>\n'
        )
        _w(zf, "OEBPS/nav.xhtml", _validate_xml_bytes(nav_xhtml.encode("utf-8"), "OEBPS/nav.xhtml"))

        toc_ncx = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
            '  <head>\n'
            f'    <meta name="dtb:uid" content="nwu-{safe_novel}"/>\n'
            '    <meta name="dtb:depth" content="1"/>\n'
            '    <meta name="dtb:totalPageCount" content="0"/>\n'
            '    <meta name="dtb:maxPageNumber" content="0"/>\n'
            '  </head>\n'
            f'  <docTitle><text>{safe_title}</text></docTitle>\n'
            '  <navMap>\n'
            + "\n".join(ncx_points)
            + '\n  </navMap>\n</ncx>\n'
        )
        _w(zf, "OEBPS/toc.ncx", _validate_xml_bytes(toc_ncx.encode("utf-8"), "OEBPS/toc.ncx"))

        opf = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">\n'
            '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
            f'    <dc:identifier id="uid">nwu-{safe_novel}</dc:identifier>\n'
            f'    <dc:title>{safe_title}</dc:title>\n'
            f'    <dc:language>{safe_lang}</dc:language>\n'
            f'    <meta property="dcterms:modified">{modified_iso}</meta>\n'
            f'{extra_metadata}  </metadata>\n'
            '  <manifest>\n'
            + "\n".join(manifest_items)
            + f'\n  </manifest>\n  <spine toc="ncx"{spine_dir_attr}>\n'
            + "\n".join(spine_items)
            + '\n  </spine>\n</package>\n'
        )
        _w(zf, "OEBPS/content.opf", _validate_xml_bytes(opf.encode("utf-8"), "OEBPS/content.opf"))
    epub_bytes = buf.getvalue()
    expected_hrefs = [f"ch_{idx:04d}.xhtml" for idx, _ in enumerate(chapter_payloads, 1)]
    verify_epub3_export_gate(
        epub_bytes,
        expected_chapter_count=len(chapter_payloads),
        expected_lang=eff_lang,
        expected_spine_hrefs=expected_hrefs,
        expected_headings=expected_headings,
        expected_note_counts=expected_note_counts,
        expected_rtl=eff_rtl,
    )
    return epub_bytes


def verify_epub3_export_gate(
    epub_bytes: bytes,
    *,
    expected_chapter_count: int,
    expected_lang: str = "vi",
    expected_spine_hrefs: list[str] | None = None,
    expected_headings: list[str] | None = None,
    expected_note_counts: list[int] | None = None,
    expected_rtl: bool = False,
) -> None:
    """Fail-closed EPUB 3 export verifier: mimetype, UTF-8, OPF/nav/ncx TOC & order, footnote links & RTL."""
    epub_ns = "{http://www.idpf.org/2007/ops}"
    xhtml_ns = "{http://www.w3.org/1999/xhtml}"
    xml_lang_attr = "{http://www.w3.org/XML/1998/namespace}lang"

    def _read_utf8_member(zf: zipfile.ZipFile, member: str) -> str:
        raw = zf.read(member)
        try:
            txt = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise cm.NWUError(cm.EXIT_IO, "EPUB3_ENCODING_INVALID", f"Invalid UTF-8 in EPUB member {member}: {exc}") from exc
        if "\ufffd" in txt:
            raise cm.NWUError(cm.EXIT_IO, "EPUB3_ENCODING_INVALID", f"Replacement char U+FFFD in EPUB member {member}")
        return txt

    with zipfile.ZipFile(io.BytesIO(epub_bytes), "r") as zf:
        infos = zf.infolist()
        if not infos or infos[0].filename != "mimetype" or infos[0].compress_type != zipfile.ZIP_STORED:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_MIMETYPE_INVALID", "mimetype must be first uncompressed ZIP_STORED entry")
        if zf.read("mimetype") != b"application/epub+zip":
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_MIMETYPE_INVALID", "Invalid mimetype payload")
        raw_names = [inf.filename for inf in infos]
        if len(set(raw_names)) != len(raw_names):
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_DUPLICATE_MEMBER", "EPUB archive contains duplicate member filenames")
        names = set(raw_names)
        for req in ("META-INF/container.xml", "OEBPS/content.opf", "OEBPS/nav.xhtml", "OEBPS/toc.ncx", "OEBPS/style.css"):
            if req not in names:
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_MISSING_MEMBER", f"Missing required EPUB 3 member {req}")

        css_txt = _read_utf8_member(zf, "OEBPS/style.css")
        if expected_rtl and "direction: rtl" not in css_txt:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_RTL_CSS_MISSING", "RTL EPUB style.css must include 'direction: rtl'")

        cont_root = ET.fromstring(_read_utf8_member(zf, "META-INF/container.xml"))
        cont_ns = "{urn:oasis:names:tc:opendocument:xmlns:container}"
        rootfiles = [el.attrib.get("full-path", "") for el in cont_root.iter(f"{cont_ns}rootfile")]
        if rootfiles != ["OEBPS/content.opf"]:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_CONTAINER_INVALID", f"container.xml rootfile mismatch: {rootfiles!r}")

        opf_root = ET.fromstring(_read_utf8_member(zf, "OEBPS/content.opf"))
        dc_ns = "{http://purl.org/dc/elements/1.1/}"
        opf_ns = "{http://www.idpf.org/2007/opf}"
        langs = [(el.text or "").strip() for el in opf_root.iter(f"{dc_ns}language")]
        if langs != [expected_lang]:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_LANG_MISMATCH", f"OPF dc:language {langs!r} != [{expected_lang!r}]")
        spine_el = opf_root.find(f"{opf_ns}spine")
        if spine_el is None:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_SPINE_MISSING", "Missing <spine> element in content.opf")
        spine_ppd = (spine_el.attrib.get("page-progression-direction") or "").strip().lower()
        if expected_rtl and spine_ppd != "rtl":
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_RTL_SPINE_MISSING", f"Expected spine page-progression-direction='rtl', got {spine_ppd!r}")
        if not expected_rtl and spine_ppd == "rtl":
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_UNEXPECTED_RTL_SPINE", "Unexpected page-progression-direction='rtl' on LTR EPUB")

        manifest_hrefs: dict[str, str] = {}
        for item in opf_root.iter(f"{opf_ns}item"):
            iid = item.attrib.get("id", "")
            href = item.attrib.get("href", "")
            if iid and href:
                manifest_hrefs[iid] = href
        spine_refs = [ir.attrib.get("idref", "") for ir in opf_root.iter(f"{opf_ns}itemref")]
        if len(spine_refs) != expected_chapter_count:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_SPINE_MISMATCH", f"Spine count {len(spine_refs)} != {expected_chapter_count}")
        if len(set(spine_refs)) != len(spine_refs):
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_SPINE_DUPLICATE", "Duplicate spine idref in content.opf")

        spine_hrefs: list[str] = []
        for idx, idref in enumerate(spine_refs):
            href = manifest_hrefs.get(idref)
            member = f"OEBPS/{href}" if href else ""
            if not href or member not in names:
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_SPINE_BROKEN_REF", f"Spine idref {idref!r} missing member {member!r}")
            ch_txt = _read_utf8_member(zf, member)
            if inline_notes.OPEN_MARKER in ch_txt:
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_UNRENDERED_INLINE_NOTE", f"Raw '[[note:' leaked into {member}")
            ch_root = ET.fromstring(ch_txt)
            ch_lang = ch_root.attrib.get(xml_lang_attr, "")
            if ch_lang != expected_lang:
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_CHAPTER_LANG_MISMATCH", f"{member} xml:lang {ch_lang!r} != {expected_lang!r}")
            ch_dir = (ch_root.attrib.get("dir") or "").strip().lower()
            if expected_rtl and ch_dir != "rtl":
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_RTL_CHAPTER_MISSING", f"{member} missing dir='rtl'")
            if not expected_rtl and ch_dir == "rtl":
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_UNEXPECTED_RTL_CHAPTER", f"{member} has unexpected dir='rtl'")
            if expected_headings is not None:
                h1 = ch_root.find(f".//{xhtml_ns}h1")
                h1_txt = (h1.text or "").strip() if h1 is not None else ""
                if h1_txt != expected_headings[idx]:
                    raise cm.NWUError(
                        cm.EXIT_GATE_BLOCKED,
                        "EPUB3_HEADING_MISMATCH",
                        f"{member} <h1> {h1_txt!r} != expected {expected_headings[idx]!r}",
                    )
            # Verify unique IDs and bidirectional noteref <-> footnote links
            seen_ids: set[str] = set()
            for el in ch_root.iter():
                el_id = el.attrib.get("id")
                if el_id:
                    if el_id in seen_ids:
                        raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_DUPLICATE_ID", f"Duplicate XML id {el_id!r} in {member}")
                    seen_ids.add(el_id)
            noteref_ids: dict[str, str] = {}
            for a_el in ch_root.iter(f"{xhtml_ns}a"):
                if a_el.attrib.get(f"{epub_ns}type") == "noteref":
                    ref_id = a_el.attrib.get("id", "")
                    ref_href = a_el.attrib.get("href", "")
                    if not ref_id or not ref_href.startswith("#") or len(ref_href) < 2:
                        raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_BROKEN_NOTEREF", f"Malformed noteref link in {member}")
                    noteref_ids[ref_id] = ref_href[1:]
            footnote_backrefs: dict[str, set[str]] = {}
            for aside_el in ch_root.iter(f"{xhtml_ns}aside"):
                if aside_el.attrib.get(f"{epub_ns}type") == "footnote":
                    fn_id = aside_el.attrib.get("id", "")
                    if not fn_id:
                        raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_BROKEN_FOOTNOTE", f"Footnote aside missing id in {member}")
                    back_targets = {
                        ba.attrib.get("href", "")[1:]
                        for ba in aside_el.iter(f"{xhtml_ns}a")
                        if ba.attrib.get("href", "").startswith("#")
                    }
                    footnote_backrefs[fn_id] = back_targets
            for ref_id, target_fn_id in noteref_ids.items():
                if target_fn_id not in footnote_backrefs:
                    raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_DANGLING_NOTEREF", f"Noteref {ref_id!r} targets missing footnote {target_fn_id!r} in {member}")
            for fn_id, backs in footnote_backrefs.items():
                if fn_id not in noteref_ids.values():
                    raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_ORPHAN_FOOTNOTE", f"Footnote {fn_id!r} has no referencing noteref in {member}")
                if not any(b in noteref_ids for b in backs):
                    raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_BROKEN_FOOTNOTE_BACKLINK", f"Footnote {fn_id!r} missing valid backlink to noteref in {member}")
            if expected_note_counts is not None and len(noteref_ids) != expected_note_counts[idx]:
                raise cm.NWUError(
                    cm.EXIT_GATE_BLOCKED,
                    "EPUB3_NOTE_COUNT_MISMATCH",
                    f"{member} has {len(noteref_ids)} noterefs != expected {expected_note_counts[idx]}",
                )
            spine_hrefs.append(href)

        if len(set(spine_hrefs)) != len(spine_hrefs):
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_SPINE_DUPLICATE_HREF", "Multiple spine items reference the same XHTML chapter")
        if expected_spine_hrefs is not None and spine_hrefs != expected_spine_hrefs:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_SPINE_HREF_MISMATCH", f"Spine hrefs {spine_hrefs!r} != expected {expected_spine_hrefs!r}")

        nav_root = ET.fromstring(_read_utf8_member(zf, "OEBPS/nav.xhtml"))
        xml_lang = nav_root.attrib.get(xml_lang_attr, "")
        if xml_lang != expected_lang:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_NAV_LANG_MISMATCH", f"nav.xhtml xml:lang {xml_lang!r} != {expected_lang!r}")
        nav_dir = (nav_root.attrib.get("dir") or "").strip().lower()
        if expected_rtl and nav_dir != "rtl":
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_RTL_NAV_MISSING", "nav.xhtml missing dir='rtl'")
        nav_anchors = [a for a in nav_root.iter(f"{xhtml_ns}a") if a.attrib.get("href")]
        nav_hrefs = [a.attrib.get("href", "") for a in nav_anchors]
        if nav_hrefs != spine_hrefs:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_NAV_SPINE_MISMATCH", f"nav.xhtml hrefs {nav_hrefs!r} != spine {spine_hrefs!r}")
        if expected_headings is not None:
            nav_labels = [(a.text or "").strip() for a in nav_anchors]
            if nav_labels != expected_headings:
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_NAV_LABEL_MISMATCH", f"nav.xhtml TOC labels mismatch: {nav_labels!r} != {expected_headings!r}")

        ncx_root = ET.fromstring(_read_utf8_member(zf, "OEBPS/toc.ncx"))
        ncx_ns = "{http://www.daisy.org/z3986/2005/ncx/}"
        ncx_points = list(ncx_root.iter(f"{ncx_ns}navPoint"))
        ncx_srcs = [c_el.attrib.get("src", "") for c_el in ncx_root.iter(f"{ncx_ns}content")]
        if ncx_srcs != spine_hrefs:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_NCX_SPINE_MISMATCH", f"toc.ncx content@src {ncx_srcs!r} != spine {spine_hrefs!r}")
        play_orders = [np.attrib.get("playOrder", "") for np in ncx_points]
        if play_orders != [str(i) for i in range(1, expected_chapter_count + 1)]:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_NCX_ORDER_MISMATCH", f"toc.ncx playOrder mismatch: {play_orders!r}")
        if expected_headings is not None:
            ncx_labels = [
                (np.findtext(f"{ncx_ns}navLabel/{ncx_ns}text") or "").strip()
                for np in ncx_points
            ]
            if ncx_labels != expected_headings:
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_NCX_LABEL_MISMATCH", f"toc.ncx labels mismatch: {ncx_labels!r} != {expected_headings!r}")


# ---------------------------------------------------------------------------
# Post-Write Verification (Open File After Write: Order, Boundaries, UTF-8, TOC, Notes, RTL)
# ---------------------------------------------------------------------------

def _verify_text_note_mode(
    text: str,
    *,
    expected_note_counts: list[int],
    note_mode: str,
    label: str,
) -> None:
    total_expected = sum(expected_note_counts)
    if note_mode == "strip":
        if inline_notes.OPEN_MARKER in text:
            raise cm.NWUError(cm.EXIT_IO, "POST_WRITE_NOTE_STRIP_LEAK", f"Unstripped '[[note:' found in {label}")
        return
    if note_mode == "keep":
        try:
            spans = inline_notes.parse_inline_notes(text)
        except inline_notes.InlineNoteError as exc:
            raise cm.NWUError(cm.EXIT_IO, "POST_WRITE_NOTE_CORRUPT", f"Corrupt inline note in {label}: {exc}") from exc
        if len(spans) != total_expected:
            raise cm.NWUError(
                cm.EXIT_IO,
                "POST_WRITE_NOTE_COUNT_MISMATCH",
                f"{label} inline note count {len(spans)} != expected {total_expected}",
            )
        return
    if note_mode == "endnotes":
        if inline_notes.OPEN_MARKER in text:
            raise cm.NWUError(cm.EXIT_IO, "POST_WRITE_ENDNOTE_RAW_LEAK", f"Raw '[[note:' remained in endnotes output {label}")
        if total_expected > 0:
            blocks_expected = sum(1 for c in expected_note_counts if c > 0)
            found_blocks = len(re.findall(r"(?m)^Chú thích:$", text))
            if found_blocks < blocks_expected:
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "POST_WRITE_ENDNOTES_MISSING",
                    f"{label} has {found_blocks} endnote sections < expected {blocks_expected}",
                )
            for c in expected_note_counts:
                for n_idx in range(1, c + 1):
                    if f"[{n_idx}]" not in text:
                        raise cm.NWUError(
                            cm.EXIT_IO,
                            "POST_WRITE_ENDNOTE_LINK_MISSING",
                            f"{label} missing endnote reference [{n_idx}]",
                        )


def _verify_written_member_bytes(
    data: bytes,
    *,
    fmt: str,
    profile: dict[str, Any],
    expected_chapters: list[int],
    expected_headings: list[str],
    expected_note_counts: list[int],
    note_mode: str,
    expected_lang: str,
    expected_rtl: bool,
    label: str,
) -> None:
    if fmt == "epub":
        expected_hrefs = [f"ch_{idx:04d}.xhtml" for idx in range(1, len(expected_chapters) + 1)]
        epub_note_counts = [0] * len(expected_chapters) if note_mode == "strip" else expected_note_counts
        verify_epub3_export_gate(
            data,
            expected_chapter_count=len(expected_chapters),
            expected_lang=expected_lang,
            expected_spine_hrefs=expected_hrefs,
            expected_headings=expected_headings,
            expected_note_counts=epub_note_counts,
            expected_rtl=expected_rtl,
        )
        return

    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise cm.NWUError(cm.EXIT_IO, "POST_WRITE_ENCODING_ERROR", f"Invalid UTF-8 in written file {label}: {exc}") from exc
    if "\ufffd" in text:
        raise cm.NWUError(cm.EXIT_IO, "POST_WRITE_ENCODING_ERROR", f"Replacement char U+FFFD in written file {label}")

    if fmt == "hako_txt" and (not data.endswith(b"\n") or data.endswith((b"\n\n", b"\r\n"))):
        raise cm.NWUError(cm.EXIT_IO, "HAKO_EOF", f"Expected exactly one final LF in {label}")
    if fmt in {"txt", "hako_txt", "plain_txt"}:
        parsed = cm.parse_chapters_from_bytes(data, profile, mode="reader")
        got_chs = [sl.chapter_num for sl in parsed]
        if got_chs != expected_chapters:
            raise cm.NWUError(
                cm.EXIT_IO,
                "POST_WRITE_CHAPTER_ORDER_MISMATCH",
                f"Written {label} chapters {got_chs} != expected {expected_chapters}",
            )
        if parsed and data[: parsed[0].start_byte].strip():
            raise cm.NWUError(cm.EXIT_IO, "POST_WRITE_BOUNDARY_ERROR", f"Orphaned text before first chapter in {label}")
        got_headings = [sl.heading_line.strip() for sl in parsed]
        if got_headings != expected_headings:
            raise cm.NWUError(
                cm.EXIT_IO,
                "POST_WRITE_HEADING_MISMATCH",
                f"Written {label} headings {got_headings!r} != expected {expected_headings!r}",
            )
        _verify_text_note_mode(text, expected_note_counts=expected_note_counts, note_mode=note_mode, label=label)
        return

    if fmt == "markdown":
        blocks = re.split(r"\n\n---\n\n(?=## )", text.strip()) if text.strip() else []
        if len(blocks) != len(expected_chapters):
            raise cm.NWUError(
                cm.EXIT_IO,
                "POST_WRITE_MARKDOWN_BOUNDARY_MISMATCH",
                f"Written Markdown {label} has {len(blocks)} chapter blocks != expected {len(expected_chapters)}",
            )
        for idx, (blk, exp_h) in enumerate(zip(blocks, expected_headings)):
            first_line = blk.splitlines()[0].strip() if blk.splitlines() else ""
            if first_line != f"## {exp_h}":
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "POST_WRITE_MARKDOWN_HEADING_MISMATCH",
                    f"Written Markdown {label} block #{idx + 1} heading {first_line!r} != '## {exp_h}'",
                )
        _verify_text_note_mode(text, expected_note_counts=expected_note_counts, note_mode=note_mode, label=label)
        return

    if fmt == "custom":
        lines = text.splitlines()
        cursor = 0
        for idx, exp_h in enumerate(expected_headings):
            found_at = -1
            for l_i in range(cursor, len(lines)):
                if lines[l_i] == exp_h:
                    found_at = l_i
                    break
            if found_at == -1:
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "POST_WRITE_CUSTOM_HEADING_MISMATCH",
                    f"Written custom file {label} missing expected chapter heading #{idx + 1} ({exp_h!r}) in order",
                )
            cursor = found_at + 1
        _verify_text_note_mode(text, expected_note_counts=expected_note_counts, note_mode=note_mode, label=label)
        return

    raise cm.NWUError(cm.EXIT_IO, "POST_WRITE_UNKNOWN_FORMAT", f"Unsupported verification format {fmt!r} for {label}")


def _verify_written_outputs(
    file_specs: list[dict[str, Any]],
    *,
    out_dir_path: Path | None,
    out_zip_path: Path | None,
    out_zip_sha: str | None,
    profile: dict[str, Any],
) -> dict[str, Any]:
    """Re-open every written output file and ZIP from disk and verify SHA, encoding, order, boundaries, TOC, notes & RTL."""
    verified_files = 0
    checks = ["readback_open", "sha256", "utf8_encoding", "chapter_order", "boundaries", "note_links"]
    any_epub = any(spec["format"] == "epub" for spec in file_specs)
    any_rtl = any(spec["rtl"] for spec in file_specs)
    if any_epub:
        checks.append("epub_toc_and_footnotes")
    if any_rtl:
        checks.append("rtl_direction")

    if out_dir_path is not None:
        for spec in file_specs:
            dest: Path = spec["dest"]
            disk_bytes = cm.read_bytes_strict(dest)
            actual_sha = cm.sha256_bytes(disk_bytes)
            if actual_sha != spec["sha256"]:
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "POST_WRITE_SHA_MISMATCH",
                    f"Readback SHA mismatch for {dest}: expected {spec['sha256']}, got {actual_sha}",
                )
            _verify_written_member_bytes(
                disk_bytes,
                fmt=spec["format"],
                profile=profile,
                expected_chapters=spec["chapters"],
                expected_headings=spec["headings"],
                expected_note_counts=spec["note_counts"],
                note_mode=spec["note_mode"],
                expected_lang=spec["lang"],
                expected_rtl=spec["rtl"],
                label=str(dest),
            )
            verified_files += 1

    zip_verified = False
    if out_zip_path is not None:
        disk_zip_sha = cm.sha256_file(out_zip_path)
        if out_zip_sha is not None and disk_zip_sha != out_zip_sha:
            raise cm.NWUError(
                cm.EXIT_IO,
                "POST_WRITE_ZIP_SHA_MISMATCH",
                f"Written ZIP SHA mismatch for {out_zip_path}: expected {out_zip_sha}, got {disk_zip_sha}",
            )
        spec_by_name = {spec["member"]: spec for spec in file_specs}
        expected_names = [spec["member"] for spec in file_specs]
        max_mem = max((spec["bytes"] for spec in file_specs), default=0) + 1024
        max_tot = sum((spec["bytes"] for spec in file_specs), 0) + 4096
        max_mem = max(cm.DEFAULT_ZIP_MAX_MEMBER_BYTES, max_mem)
        max_tot = max(cm.DEFAULT_ZIP_MAX_TOTAL_BYTES, max_tot)
        try:
            with zipfile.ZipFile(out_zip_path, mode="r") as zf:
                infos = zf.infolist()
                names = [inf.filename for inf in infos]
                for inf in infos:
                    if inf.is_dir() or "/" in inf.filename or "\\" in inf.filename:
                        raise cm.NWUError(
                            cm.EXIT_IO,
                            "ZIP_SUBFOLDER_FORBIDDEN",
                            f"ZIP member must be flat at root (0 subfolders): {inf.filename!r}",
                        )
                if len(names) != len(expected_names) or set(names) != set(expected_names):
                    raise cm.NWUError(
                        cm.EXIT_IO,
                        "ZIP_MEMBER_MISMATCH",
                        f"Expected exact {len(expected_names)} flat members {expected_names}, got {names}",
                    )
                z_budget = {"total_bytes": 0}
                for inf in infos:
                    try:
                        m_bytes = cm.safe_zip_read(
                            zf,
                            inf,
                            max_member_bytes=max_mem,
                            max_total_bytes=max_tot,
                            budget_state=z_budget,
                            exit_code=cm.EXIT_IO,
                        )
                    except zipfile.BadZipFile as exc:
                        raise cm.NWUError(
                            cm.EXIT_IO,
                            "ZIP_CRC_ERROR",
                            f"ZIP CRC verification failed on member: {inf.filename}",
                        ) from exc
                    spec = spec_by_name[inf.filename]
                    if cm.sha256_bytes(m_bytes) != spec["sha256"]:
                        raise cm.NWUError(
                            cm.EXIT_IO,
                            "ZIP_MEMBER_SHA_MISMATCH",
                            f"ZIP member SHA mismatch on {inf.filename}",
                        )
                    _verify_written_member_bytes(
                        m_bytes,
                        fmt=spec["format"],
                        profile=profile,
                        expected_chapters=spec["chapters"],
                        expected_headings=spec["headings"],
                        expected_note_counts=spec["note_counts"],
                        note_mode=spec["note_mode"],
                        expected_lang=spec["lang"],
                        expected_rtl=spec["rtl"],
                        label=f"{out_zip_path.name}:{inf.filename}",
                    )
        except zipfile.BadZipFile as exc:
            raise cm.NWUError(cm.EXIT_IO, "BAD_ZIP_FILE", f"Written ZIP is corrupt: {exc}") from exc
        zip_verified = True
        checks.append("zip_readback_crc")

    return {
        "files_verified": verified_files,
        "zip_verified": zip_verified,
        "checks": checks,
    }


# ---------------------------------------------------------------------------
def _resolve_export_targets(args: argparse.Namespace, *, require_zip: bool) -> tuple[bool, bool]:
    """Determine (emit_reader, emit_publish) strictly from what the user asked for.

    - Never generates publish files when only Reader was requested.
    - Rejects contradictory --reader-only / --publish-only flag combinations.
    """
    reader_only = bool(getattr(args, "reader_only", False))
    publish_only = bool(getattr(args, "publish_only", False))
    req_rdr_fmt = getattr(args, "reader_format", None)
    req_pub_fmt = getattr(args, "publish_format", None)
    raw_hako_range = getattr(args, "hako_range", None)
    raw_split_n = getattr(args, "hako_split_chapters", None)
    raw_custom_tpl = getattr(args, "custom_template", None)
    author_notes_mode = str(getattr(args, "author_notes", "auto") or "auto")

    if reader_only and publish_only:
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "CONFLICTING_EXPORT_TARGETS",
            "Cannot combine --reader-only and --publish-only.",
        )
    if reader_only and (req_pub_fmt is not None or raw_custom_tpl is not None or raw_split_n is not None):
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "CONFLICTING_EXPORT_TARGETS",
            "Cannot combine --reader-only with publish-only formatting flags (--publish-format/--custom-template/--hako-split-chapters).",
        )
    if publish_only and req_rdr_fmt is not None:
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "CONFLICTING_EXPORT_TARGETS",
            "Cannot combine --publish-only with --reader-format.",
        )

    if reader_only:
        return True, False
    if publish_only:
        return False, True

    explicit_reader = req_rdr_fmt is not None
    explicit_publish_fmt = (
        req_pub_fmt is not None
        or raw_custom_tpl is not None
        or raw_split_n is not None
        or author_notes_mode != "auto"
    )
    has_hako_range = raw_hako_range is not None

    if explicit_reader and not explicit_publish_fmt and not has_hako_range:
        return True, False
    if explicit_publish_fmt and not explicit_reader and not has_hako_range:
        return False, True
    if explicit_reader and (explicit_publish_fmt or has_hako_range):
        return True, True
    if has_hako_range:
        # Legacy single-batch --hako-range emits both Reader and Publish unless --publish-only/--reader-only
        return True, True
    if require_zip:
        return True, False
    # Default when only chapters or batch are specified with no publish flags: Reader only
    return True, False


def _display_chapters(parts, rows, edition):
    """Make display copies only after canonical chapter resolution."""
    import dataclasses
    import re
    index = {int(row["canonical_chapter"]): int(row["publish_index"])
             for row in rows if row["edition_id"] == edition}
    labels = [index.get(part.chapter_num,0) for part in parts]
    if not labels or min(labels)<1 or labels != sorted(set(labels)):
        raise cm.NWUError(cm.EXIT_CONFLICT, "DISPLAY_SCOPE", "Check missing, duplicate or out-of-order display labels")
    result = []
    for part, label in zip(parts,labels):
        if label == part.chapter_num:
            result.append(part)
            continue
        raw = part.raw_bytes.decode("utf-8")
        line, _, rest = raw.partition("\n")
        number = re.search(r"[0-9]+",line)
        if not number or int(number.group()) != part.chapter_num:
            raise cm.NWUError(cm.EXIT_CONFLICT,"DISPLAY_HEADING","Check chapter numbering before exporting")
        heading = line[:number.start()] + str(label) + line[number.end():]
        text = heading + raw[len(line):]
        result.append(dataclasses.replace(part,chapter_num=label,heading_line=heading.strip(),
                                          raw_bytes=text.encode()))
    return result


def _execute_w5_export(workspace: Path, args: argparse.Namespace, *, require_zip: bool) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    raw_batch = getattr(args, "batch", None)
    batch_id = cm.validate_identifier(raw_batch, "--batch") if raw_batch else None
    raw_edition = getattr(args, "edition", None)
    edition_id = cm.validate_identifier(raw_edition, "--edition", max_edition=True) if raw_edition else None

    raw_hako_range = getattr(args, "hako_range", None)
    raw_chapters = getattr(args, "chapters", None)
    if raw_hako_range and raw_chapters:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_EXPORT_SCOPE", "Specify at most one of --hako-range or --chapters.")
    if not raw_hako_range and not raw_chapters and batch_id is None:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_EXPORT_SCOPE", "Specify --chapters or --hako-range when --batch is omitted.")

    requested_chapters: list[int] | None
    if raw_chapters:
        requested_chapters = cm.parse_chapter_selection(raw_chapters)
    elif raw_hako_range:
        requested_chapters = cm.parse_chapter_range(raw_hako_range)["chapters"]
    else:
        requested_chapters = None

    emit_reader, emit_publish = _resolve_export_targets(args, require_zip=require_zip)

    note_mode = str(getattr(args, "note_mode", None) or "keep").strip() or "keep"
    if note_mode not in {"keep", "endnotes", "strip"}:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_NOTE_MODE", f"--note-mode must be keep|endnotes|strip, got {note_mode!r}")

    author_notes_cli = str(getattr(args, "author_notes", None) or "auto").strip() or "auto"
    if author_notes_cli not in {"auto", "keep", "strip"}:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_AUTHOR_NOTES_MODE", f"--author-notes must be auto|keep|strip, got {author_notes_cli!r}")

    raw_direction = str(getattr(args, "direction", None) or "auto").strip().lower()
    explicit_rtl: bool | None
    if getattr(args, "rtl", False) or raw_direction == "rtl":
        explicit_rtl = True
    elif raw_direction == "ltr":
        explicit_rtl = False
    elif raw_direction == "auto":
        explicit_rtl = None
    else:
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_DIRECTION", f"--direction must be auto|ltr|rtl, got {raw_direction!r}")
    explicit_lang = str(getattr(args, "lang", None) or "").strip() or None

    raw_split_n = getattr(args, "hako_split_chapters", None)
    split_n: int | None = None
    if raw_split_n is not None:
        if not cm.is_strict_int(raw_split_n) or raw_split_n < 1:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_HAKO_SPLIT", f"--hako-split-chapters must be an integer >= 1, got {raw_split_n!r}")
        split_n = raw_split_n

    novel_dir = cm.get_novel_dir(workspace, novel_id)
    epub_options = cover_options(args,novel_dir)
    batch_dir: Path | None = None
    if batch_id is not None:
        batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)
        exports_dir = batch_dir / "exports"
        if exports_dir.exists() or exports_dir.is_symlink():
            exports_dir = cm.assert_no_junction_escape(exports_dir, batch_dir)
        input_paths = [
            novel_dir / "NOVEL_PROFILE.json",
            novel_dir / "CHAPTER_MAP.csv",
            batch_dir / "Reader_CURRENT.txt",
        ]
    else:
        exports_dir = novel_dir / "exports"
        if exports_dir.exists() or exports_dir.is_symlink():
            exports_dir = cm.assert_no_junction_escape(exports_dir, novel_dir)
        input_paths = [
            novel_dir / "NOVEL_PROFILE.json",
            novel_dir / "CHAPTER_MAP.csv",
        ]

    def output_root(value, default=exports_dir):
        root = novel_dir / "exports"
        if batch_dir and value and Path(value).absolute().is_relative_to(root.absolute()):
            return cm.assert_no_junction_escape(root, novel_dir) if root.exists() or root.is_symlink() else root
        return default

    out_dir_path: Path | None = None
    out_zip_path: Path | None = None
    if require_zip:
        out_zip_path = cm.check_output_path(
            args.out_zip,
            output_root(args.out_zip),
            workspace,
            novel_id=novel_id,
            input_paths=input_paths,
        )
        if out_zip_path.exists() or out_zip_path.is_symlink():
            cm.assert_no_junction_escape(out_zip_path, output_root(out_zip_path))
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "ZIP_ALREADY_EXISTS",
                f"Refusing to modify or overwrite existing ZIP archive: {out_zip_path}. Choose a new ZIP path.",
            )
    else:
        out_dir_path = cm.check_output_path(
            args.out_dir,
            output_root(args.out_dir),
            workspace,
            novel_id=novel_id,
            input_paths=input_paths,
            allow_dir_root=False,
        )
        if out_dir_path.exists() or out_dir_path.is_symlink():
            cm.assert_no_junction_escape(out_dir_path, output_root(out_dir_path))
            if not out_dir_path.is_dir():
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "OUT_DIR_NOT_A_DIRECTORY",
                    f"Export path exists and is not a directory: {out_dir_path}",
                )
            if any(cm.work_members(out_dir_path)):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "EXPORT_DIR_NOT_EMPTY",
                    f"Export output directory must be empty or non-existent: {out_dir_path}",
                )
        if getattr(args, "out_zip", None):
            out_zip_path = cm.check_output_path(
                args.out_zip,
                output_root(args.out_zip),
                workspace,
                novel_id=novel_id,
                input_paths=[*input_paths, out_dir_path],
            )
            if out_zip_path.exists() or out_zip_path.is_symlink():
                cm.assert_no_junction_escape(out_zip_path, output_root(out_zip_path))
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "ZIP_ALREADY_EXISTS",
                    f"Refusing to modify or overwrite existing ZIP archive: {out_zip_path}. Choose a new ZIP path.",
                )
            if cm.paths_equal(out_zip_path, out_dir_path) or cm.is_within(out_zip_path, out_dir_path):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "PATH_CONTAINMENT_VIOLATION",
                    f"Optional ZIP path {out_zip_path} cannot alias or reside inside export folder {out_dir_path}",
                )

    with cm.novel_commit_lock(novel_dir) as recovered:
        if batch_dir is not None and not batch_dir.is_dir():
            raise cm.NWUError(cm.EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
        if out_zip_path is not None and (out_zip_path.exists() or out_zip_path.is_symlink()):
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "ZIP_ALREADY_EXISTS",
                f"Refusing to modify or overwrite existing ZIP archive: {out_zip_path}. Choose a new ZIP path.",
            )

        profile = cm.load_novel_profile(workspace, novel_dir)
        effective_edition = edition_id or str(profile.get("primary_edition_id") or "default")

        # Direct §10 chapter resolution (missing, duplicates, overlap/content diff, hold, draft, edition)
        slices = cm.reader_chapters(
            novel_dir,
            profile,
            requested_chapters,
            edition_id=edition_id,
            batch_id=batch_id,
        )
        if not slices:
            raise cm.NWUError(cm.EXIT_CONFLICT, "EMPTY_EXPORT_SELECTION", "No chapters resolved for export.")

        chapter_nums = [sl.chapter_num for sl in slices]
        if requested_chapters is not None and chapter_nums != requested_chapters:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "CHAPTER_ORDER_MISMATCH",
                f"Resolved chapter order {chapter_nums} != requested {requested_chapters}",
            )
        if len(set(chapter_nums)) != len(chapter_nums):
            raise cm.NWUError(cm.EXIT_CONFLICT, "DUPLICATE_CHAPTER_IN_EXPORT", f"Duplicate chapters resolved: {chapter_nums}")

        if getattr(args,"use_publish_index",False):
            slices = _display_chapters(slices,cm.read_chapter_map(novel_dir),effective_edition)
            chapter_nums = [s.chapter_num for s in slices]
        scope_label = _canonical_chapter_label(chapter_nums)
        stem_prefix = f"{novel_id}_{batch_id}" if batch_id else novel_id
        default_eol_bytes = b"\r\n" if profile.get("source_eol") == "CRLF" else b"\n"
        ensure_trailing = bool(profile.get("trailing_eol", True))

        # Validate inline notes fail-closed on every resolved chapter BEFORE rendering
        chapter_texts_raw: list[str] = []
        raw_note_counts_by_ch: dict[int, int] = {}
        for sl in slices:
            ch_txt = sl.raw_bytes.decode("utf-8", errors="strict")
            cm.check_editorial(ch_txt, chapter=sl.chapter_num)
            chapter_texts_raw.append(ch_txt)
            try:
                spans = inline_notes.validate_inline_notes(ch_txt, max_note_chars=None, chapter_id=sl.chapter_num)
            except inline_notes.InlineNoteError as exc:
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, exc.code, exc.message) from exc
            raw_note_counts_by_ch[sl.chapter_num] = len(spans)

        effective_lang, effective_rtl = _detect_direction_and_lang(
            chapter_texts_raw,
            profile=profile,
            explicit_lang=explicit_lang,
            explicit_rtl=explicit_rtl,
        )

        export_prof = profile.get("export_profile") or {}
        req_rdr_fmt = getattr(args, "reader_format", None)
        req_pub_fmt = getattr(args, "publish_format", None)
        reader_format = str(req_rdr_fmt or export_prof.get("full_reader_format") or "txt") if emit_reader else None
        if emit_publish:
            if req_pub_fmt is not None:
                publish_format: str | None = str(req_pub_fmt)
            elif getattr(args, "custom_template", None):
                publish_format = "custom"
            else:
                publish_format = str(export_prof.get("publish_format") or "hako_txt")
        else:
            publish_format = None

        file_specs: list[dict[str, Any]] = []
        seen_names: set[str] = set()

        # --- Render Reader target (ONLY if requested; NEVER strips author notes) ---
        reader_member_name: str | None = None
        reader_sha: str | None = None
        if emit_reader and reader_format is not None:
            reader_rendered_chunks: list[tuple[int, bytes, str, int]] = []
            for sl in slices:
                ch_txt = sl.raw_bytes.decode("utf-8", errors="strict")
                if reader_format == "txt":
                    ch_txt = _plain_txt_chapter(ch_txt)
                ch_lines = ch_txt.splitlines()
                ch_heading = ch_lines[0].strip() if ch_lines else f"Chương {sl.chapter_num}"
                ch_note_cnt = raw_note_counts_by_ch[sl.chapter_num]
                if reader_format == "epub":
                    # EPUB renders [[note:]] directly via inline_notes (or strips when note_mode == 'strip')
                    clean_h = ch_heading
                    if inline_notes.OPEN_MARKER in clean_h:
                        clean_h, _ = inline_notes.render_notes_for_text(clean_h, mode="strip")
                    reader_rendered_chunks.append((sl.chapter_num, sl.raw_bytes, _xml_safe(clean_h.strip() or f"Chapter {sl.chapter_num}"), ch_note_cnt))
                elif note_mode == "keep":
                    h_for_check = ch_heading.lstrip("#").strip() if reader_format == "markdown" else ch_heading
                    reader_rendered_chunks.append((sl.chapter_num, ch_txt.encode("utf-8"), h_for_check, ch_note_cnt))
                else:
                    try:
                        r_txt, _ = inline_notes.render_notes_for_text(ch_txt, mode=note_mode)
                    except inline_notes.InlineNoteError as exc:
                        raise cm.NWUError(cm.EXIT_GATE_BLOCKED, exc.code, exc.message) from exc
                    h_for_check = ch_heading.lstrip("#").strip() if reader_format == "markdown" else ch_heading
                    reader_rendered_chunks.append((sl.chapter_num, r_txt.encode("utf-8"), h_for_check, ch_note_cnt))

            if reader_format == "txt":
                reader_member_name = f"{stem_prefix}_Reader_{scope_label}.txt"
                reader_bytes = _join_chapter_bytes(
                    [b for _, b, _, _ in reader_rendered_chunks],
                    default_eol=default_eol_bytes, gap=1 if profile.get("blank_line_policy")=="zero_blank_lines" else 2,
                    ensure_trailing_eol=ensure_trailing,
                )
            elif reader_format == "markdown":
                reader_member_name = f"{stem_prefix}_Reader_{scope_label}.md"
                reader_bytes = _render_markdown_bytes(
                    [(c, b) for c, b, _, _ in reader_rendered_chunks],
                    note_mode=note_mode,
                )
            elif reader_format == "epub":
                reader_member_name = f"{stem_prefix}_Reader_{scope_label}.epub"
                try:
                    reader_bytes = _build_epub_bytes(
                        profile.get("display_title") or novel_id,
                        novel_id,
                        [(c, b) for c, b, _, _ in reader_rendered_chunks],
                        note_mode=note_mode,
                        lang=effective_lang,
                        rtl=effective_rtl,
                        profile=profile,
                        **epub_options,
                    )
                except inline_notes.InlineNoteError as exc:
                    raise cm.NWUError(cm.EXIT_GATE_BLOCKED, exc.code, exc.message) from exc
            else:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_READER_FORMAT", f"Unsupported reader format: {reader_format!r}")

            reader_sha = cm.sha256_bytes(reader_bytes)
            seen_names.add(reader_member_name.casefold())
            file_specs.append(
                {
                    "member": reader_member_name,
                    "role": "Reader",
                    "format": reader_format,
                    "data": reader_bytes,
                    "sha256": reader_sha,
                    "bytes": len(reader_bytes),
                    "chapters": list(chapter_nums),
                    "range_canonical": scope_label,
                    "headings": [h for _, _, h, _ in reader_rendered_chunks],
                    "note_counts": [nc for _, _, _, nc in reader_rendered_chunks],
                    "note_mode": note_mode,
                    "lang": effective_lang,
                    "rtl": effective_rtl,
                }
            )

        # --- Render Publish target(s) (ONLY if requested) ---
        sep_regexes = _compile_separator_patterns(profile)
        strip_author_notes = (
            _resolve_strip_author_notes(profile, publish_format, author_notes_cli)
            if (emit_publish and publish_format is not None)
            else False
        )
        author_notes_stripped_chapters: list[int] = []
        ambiguous_author_note_separators: list[dict[str, Any]] = []
        publish_item_map: dict[int, bytes] = {}
        publish_heading_map: dict[int, str] = {}
        publish_note_count_map: dict[int, int] = {}
        publish_specs: list[dict[str, Any]] = []

        if emit_publish and publish_format is not None:
            for sl in slices:
                ch = sl.chapter_num
                apply_hako_prefix = publish_format == "hako_txt"
                chunk, stripped, amb = _format_publish_chapter_detailed(
                    sl,
                    profile,
                    sep_regexes,
                    apply_hako_prefix=apply_hako_prefix,
                    strip_author_notes=strip_author_notes,
                )
                if stripped:
                    author_notes_stripped_chapters.append(ch)
                ambiguous_author_note_separators.extend(amb)

                raw_txt = chunk.decode("utf-8", errors="strict")
                if publish_format in ("hako_txt", "plain_txt"):
                    raw_txt = _plain_txt_chapter(raw_txt)
                try:
                    kept_spans = inline_notes.validate_inline_notes(raw_txt, max_note_chars=None, chapter_id=ch)
                    if publish_format == "epub":
                        rendered_txt = raw_txt
                    else:
                        rendered_txt, _ = inline_notes.render_notes_for_text(raw_txt, mode=note_mode)
                except inline_notes.InlineNoteError as exc:
                    raise cm.NWUError(cm.EXIT_GATE_BLOCKED, exc.code, exc.message) from exc

                if apply_hako_prefix:
                    if profile.get("blank_line_policy") == "zero_blank_lines":
                        rendered_txt = _hako_spacing(rendered_txt)
                    ch_lines_hako = rendered_txt.splitlines(True)
                    if ch_lines_hako and ch_lines_hako[0].lstrip().startswith("***"):
                        body = cm.format_hako_body(cm.trim_orphan_scene("".join(ch_lines_hako[1:])))
                        for number,line in enumerate(body.splitlines(),2):
                            if line.lstrip().startswith("***"):
                                raise cm.NWUError(cm.EXIT_CONFLICT, "AMBIGUOUS_CHAPTER_PREFIX",
                                                  f"C{ch} L{number}: reserved *** in body. Use individual chapters.")
                        rendered_txt = ch_lines_hako[0] + body
                heading_line = raw_txt.splitlines()[0].strip() if raw_txt.splitlines() else f"Chương {ch}"
                if publish_format == "markdown":
                    heading_for_check = heading_line.lstrip("#").strip()
                elif publish_format == "epub":
                    clean_h = heading_line
                    if inline_notes.OPEN_MARKER in clean_h:
                        clean_h, _ = inline_notes.render_notes_for_text(clean_h, mode="strip")
                    heading_for_check = _xml_safe(clean_h.strip() or f"Chapter {ch}")
                else:
                    heading_for_check = heading_line

                publish_item_map[ch] = rendered_txt.encode("utf-8")
                publish_heading_map[ch] = heading_for_check
                publish_note_count_map[ch] = len(kept_spans)

            if apply_hako_prefix and any(h.lstrip().startswith("***") for h in publish_heading_map.values()):
                for ch in chapter_nums:
                    if not publish_heading_map[ch].lstrip().startswith("***"):
                        raise cm.NWUError(cm.EXIT_CONFLICT, "AMBIGUOUS_CHAPTER_PREFIX", f"C{ch}: mixed chapter prefixes.")

            def _render_publish_part(part_chs: list[int], part_canon: str) -> tuple[str, bytes]:
                part_chunks = [publish_item_map[c] for c in part_chs]
                part_pairs = [(c, publish_item_map[c]) for c in part_chs]
                if publish_format == "plain_txt":
                    return (
                        f"{stem_prefix}_Plain_{part_canon}.txt",
                        _join_chapter_bytes(part_chunks, default_eol=default_eol_bytes, gap=1 if profile.get("blank_line_policy")=="zero_blank_lines" else 2, ensure_trailing_eol=ensure_trailing),
                    )
                if publish_format == "markdown":
                    return f"{stem_prefix}_Publish_{part_canon}.md", _render_markdown_bytes(part_pairs, note_mode=note_mode)
                if publish_format == "epub":
                    return f"{stem_prefix}_Publish_{part_canon}.epub", _build_epub_bytes(
                        profile.get("display_title") or novel_id,
                        novel_id,
                        part_pairs,
                        note_mode=note_mode,
                        lang=effective_lang,
                        rtl=effective_rtl,
                        profile=profile,
                        **epub_options,
                    )
                return (
                    f"{stem_prefix}_Hako_{part_canon}.txt",
                    _join_chapter_bytes(part_chunks, default_eol=b"\n", gap=2,
                                        ensure_trailing_eol=False).rstrip(b"\r\n")+b"\n",
                )

            if publish_format == "custom":
                tpl_rel = getattr(args, "custom_template", None) or export_prof.get("custom_template_path")
                if not tpl_rel:
                    raise cm.NWUError(
                        cm.EXIT_USAGE,
                        "CUSTOM_TEMPLATE_REQUIRED",
                        "publish_format='custom' requires --custom-template or export_profile.custom_template_path.",
                    )
                tpl_p = cm.check_input_path(tpl_rel, workspace, novel_id=novel_id)
                if tpl_p.suffix.lower() != ".json":
                    raise cm.NWUError(cm.EXIT_CONFLICT, "CUSTOM_TEMPLATE_JSON_ONLY", "Declarative custom export template must be .json")
                tpl = cm.read_json_file(tpl_p, exit_on_bad_json=cm.EXIT_USAGE)
                if not isinstance(tpl, dict):
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_CUSTOM_TEMPLATE", "Custom export template must be a JSON object")
                c_split = tpl.get("split_mode", "single_file")
                if not isinstance(c_split, str) or c_split not in ALLOWED_CUSTOM_SPLIT_MODES:
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_SPLIT_MODE", f"Unsupported split_mode {c_split!r}; allowed: {sorted(ALLOWED_CUSTOM_SPLIT_MODES)}")
                hdr_tpl = str(tpl.get("chapter_header_template", "Chương {chapter}: {title}"))
                hdr_no_t = str(tpl.get("chapter_header_no_title_template", "Chương {chapter}"))
                sb_repl = str(tpl.get("scene_break_replacement", "* * *"))
                p_sep = str(tpl.get("paragraph_separator", "\n\n"))
                ext = str(tpl.get("file_extension", ".txt"))
                if not ext.startswith(".") or len(ext) < 2 or "/" in ext or "\\" in ext or ".." in ext or ext.lower() == ".py":
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TEMPLATE_EXT", f"Invalid extension {ext!r}")
                _safe_format_export_template(hdr_tpl, {"chapter": 1, "title": "t"}, frozenset({"chapter", "title"}), label="chapter_header_template")
                _safe_format_export_template(hdr_no_t, {"chapter": 1, "title": ""}, frozenset({"chapter", "title"}), label="chapter_header_no_title_template")

                rendered_custom: list[tuple[int, str, str]] = []
                for ch in chapter_nums:
                    ch_txt = publish_item_map[ch].decode("utf-8", errors="strict")
                    if note_mode == "keep" and inline_notes.OPEN_MARKER in ch_txt:
                        ch_txt = inline_notes.normalize_multiline_inline_notes(ch_txt)
                    ch_lines = ch_txt.splitlines()
                    heading_l = ch_lines[0] if ch_lines else f"Chương {ch}"
                    sub_t = _extract_vi_subtitle(heading_l)
                    h_line = (
                        _safe_format_export_template(hdr_tpl, {"chapter": ch, "title": sub_t}, frozenset({"chapter", "title"}), label="chapter_header_template")
                        if sub_t
                        else _safe_format_export_template(hdr_no_t, {"chapter": ch, "title": ""}, frozenset({"chapter", "title"}), label="chapter_header_no_title_template")
                    )
                    body_ls = [sb_repl if _SCENE_BREAK_EXPORT_RE.match(ln) else ln.strip() for ln in ch_lines[1:] if ln.strip()]
                    rendered_custom.append((ch, h_line, h_line + p_sep + p_sep.join(body_ls) + "\n"))

                if any(h.lstrip().startswith("***") for _, h, _ in rendered_custom):
                    for ch, h_line, content in rendered_custom:
                        if not h_line.lstrip().startswith("***"):
                            raise cm.NWUError(cm.EXIT_CONFLICT, "AMBIGUOUS_CHAPTER_PREFIX", f"C{ch}: mixed chapter prefixes.")
                        for number, line in enumerate(content.splitlines()[1:], 2):
                            if line.lstrip().startswith("***"):
                                raise cm.NWUError(cm.EXIT_CONFLICT, "AMBIGUOUS_CHAPTER_PREFIX",
                                                  f"C{ch} L{number}: reserved *** in body. Use individual chapters.")

                if c_split == "per_chapter":
                    fn_tpl = str(tpl.get("chapter_filename_template", f"Chapter_{{chapter:04d}}{ext}"))
                    if "{chapter" not in fn_tpl:
                        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TEMPLATE_FILENAME", "per_chapter chapter_filename_template must include {chapter}")
                    for ch, h_line, content in rendered_custom:
                        raw_fn = _safe_format_export_template(fn_tpl, {"chapter": ch}, frozenset({"chapter"}), label="chapter_filename_template")
                        fn = Path(raw_fn).name
                        if not fn or fn != raw_fn or ".." in fn or fn.casefold() in seen_names:
                            raise cm.NWUError(cm.EXIT_CONFLICT, "EXPORT_FILENAME_COLLISION", f"Unsafe or colliding filename {raw_fn!r}")
                        seen_names.add(fn.casefold())
                        pb = content.encode("utf-8")
                        publish_specs.append(
                            {
                                "member": fn,
                                "role": "Publish",
                                "format": "custom",
                                "data": pb,
                                "sha256": cm.sha256_bytes(pb),
                                "bytes": len(pb),
                                "chapters": [ch],
                                "range_canonical": f"C{ch}",
                                "headings": [h_line],
                                "note_counts": [publish_note_count_map[ch]],
                                "note_mode": note_mode,
                                "lang": effective_lang,
                                "rtl": effective_rtl,
                            }
                        )
                    split_n = 1
                elif c_split == "every_n_chapters":
                    raw_cn = tpl.get("split_chapters")
                    if not cm.is_strict_int(raw_cn) or raw_cn < 1:
                        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_SPLIT_CHAPTERS", f"every_n_chapters requires split_chapters >= 1, got {raw_cn!r}")
                    fn_tpl = str(tpl.get("batch_filename_template", f"Chapters_{{start:04d}}_{{end:04d}}{ext}"))
                    for pidx, off in enumerate(range(0, len(rendered_custom), raw_cn), start=1):
                        grp = rendered_custom[off : off + raw_cn]
                        gs, ge = grp[0][0], grp[-1][0]
                        raw_fn = _safe_format_export_template(fn_tpl, {"start": gs, "end": ge, "index": pidx}, frozenset({"start", "end", "index"}), label="batch_filename_template")
                        fn = Path(raw_fn).name
                        if not fn or fn != raw_fn or ".." in fn or fn.casefold() in seen_names:
                            raise cm.NWUError(cm.EXIT_CONFLICT, "EXPORT_FILENAME_COLLISION", f"Unsafe or colliding filename {raw_fn!r}")
                        seen_names.add(fn.casefold())
                        pb = "\n".join(x[2] for x in grp).encode("utf-8")
                        pchs = [x[0] for x in grp]
                        publish_specs.append(
                            {
                                "member": fn,
                                "role": "Publish",
                                "format": "custom",
                                "data": pb,
                                "sha256": cm.sha256_bytes(pb),
                                "bytes": len(pb),
                                "chapters": pchs,
                                "range_canonical": _canonical_chapter_label(pchs),
                                "headings": [x[1] for x in grp],
                                "note_counts": [publish_note_count_map[c] for c in pchs],
                                "note_mode": note_mode,
                                "lang": effective_lang,
                                "rtl": effective_rtl,
                            }
                        )
                    split_n = raw_cn
                else:
                    fn = f"{stem_prefix}_Custom_{scope_label}{ext}"
                    if fn.casefold() in seen_names:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "EXPORT_FILENAME_COLLISION", f"Colliding filename {fn!r}")
                    seen_names.add(fn.casefold())
                    pb = "\n".join(x[2] for x in rendered_custom).encode("utf-8")
                    publish_specs.append(
                        {
                            "member": fn,
                            "role": "Publish",
                            "format": "custom",
                            "data": pb,
                            "sha256": cm.sha256_bytes(pb),
                            "bytes": len(pb),
                            "chapters": list(chapter_nums),
                            "range_canonical": scope_label,
                            "headings": [x[1] for x in rendered_custom],
                            "note_counts": [publish_note_count_map[c] for c in chapter_nums],
                            "note_mode": note_mode,
                            "lang": effective_lang,
                            "rtl": effective_rtl,
                        }
                    )
            elif split_n is None:
                pm_name, pm_bytes = _render_publish_part(chapter_nums, scope_label)
                if pm_name.casefold() in seen_names:
                    raise cm.NWUError(cm.EXIT_CONFLICT, "EXPORT_FILENAME_COLLISION", f"Colliding filename {pm_name!r}")
                seen_names.add(pm_name.casefold())
                publish_specs.append(
                    {
                        "member": pm_name,
                        "role": "Publish",
                        "format": publish_format,
                        "data": pm_bytes,
                        "sha256": cm.sha256_bytes(pm_bytes),
                        "bytes": len(pm_bytes),
                        "chapters": list(chapter_nums),
                        "range_canonical": scope_label,
                        "headings": [publish_heading_map[c] for c in chapter_nums],
                        "note_counts": [publish_note_count_map[c] for c in chapter_nums],
                        "note_mode": note_mode,
                        "lang": effective_lang,
                        "rtl": effective_rtl,
                    }
                )
            else:
                for idx_s in range(0, len(chapter_nums), split_n):
                    part_chs = chapter_nums[idx_s : idx_s + split_n]
                    part_canon = _canonical_chapter_label(part_chs)
                    pm_name, pm_bytes = _render_publish_part(part_chs, part_canon)
                    if pm_name.casefold() in seen_names:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "EXPORT_FILENAME_COLLISION", f"Colliding filename {pm_name!r}")
                    seen_names.add(pm_name.casefold())
                    publish_specs.append(
                        {
                            "member": pm_name,
                            "role": "Publish",
                            "format": publish_format,
                            "data": pm_bytes,
                            "sha256": cm.sha256_bytes(pm_bytes),
                            "bytes": len(pm_bytes),
                            "chapters": part_chs,
                            "range_canonical": part_canon,
                            "headings": [publish_heading_map[c] for c in part_chs],
                            "note_counts": [publish_note_count_map[c] for c in part_chs],
                            "note_mode": note_mode,
                            "lang": effective_lang,
                            "rtl": effective_rtl,
                        }
                    )

            file_specs.extend(publish_specs)

        # Non-blocking explicit profanity advisory scan on exported text (never modifies text)
        prof_pol_exp = cm.resolve_profanity_policy(profile)
        exp_prof_samples: list[dict[str, Any]] = []
        exp_prof_chs: set[int] = set()
        exp_prof_total = 0
        prof_advisory_err: str | None = None
        try:
            if prof_pol_exp.get("enabled", True):
                scan_pairs = (
                    [(ch, publish_item_map[ch].decode("utf-8", errors="replace")) for ch in chapter_nums]
                    if emit_publish
                    else [(sl.chapter_num, sl.raw_bytes.decode("utf-8", errors="replace")) for sl in slices]
                )
                for ch_num, ch_txt_scan in scan_pairs:
                    for ph in cm.scan_explicit_profanity(ch_txt_scan, prof_pol_exp):
                        exp_prof_total += 1
                        exp_prof_chs.add(ch_num)
                        if len(exp_prof_samples) < 20:
                            exp_prof_samples.append(
                                {
                                    "chapter": ch_num,
                                    "term": ph["term"],
                                    "matched_text": ph["matched_text"],
                                    "matcher_mode": ph["matcher_mode"],
                                    **({"is_polysemy": True} if ph.get("is_polysemy") else {}),
                                }
                            )
        except Exception as exc_prof:
            prof_advisory_err = f"{type(exc_prof).__name__}: {exc_prof}"
        explicit_profanity_hits_doc: dict[str, Any] = {
            "total_hits": exp_prof_total,
            "chapters_with_hits": sorted(exp_prof_chs),
            "sample_hits": exp_prof_samples,
            "matcher_mode": prof_pol_exp.get("matcher_mode"),
            "strategy": prof_pol_exp.get("strategy"),
            "uppercase_explicit": bool(prof_pol_exp.get("uppercase_explicit", False)),
            "platform_filter_disclaimer": prof_pol_exp.get("platform_filter_disclaimer"),
            "policy_warnings": list(prof_pol_exp.get("policy_warnings") or []),
            "advisory_error": prof_advisory_err,
            "non_blocking": True,
        }

        # Re-validate destination dir inside lock before creating/writing anything
        if out_dir_path is not None:
            exports_dir = output_root(out_dir_path)
            exports_dir.mkdir(parents=True, exist_ok=True)
            out_dir_path.parent.mkdir(parents=True, exist_ok=True)
            cm.assert_no_junction_escape(out_dir_path.parent, exports_dir)
            if out_dir_path.exists() or out_dir_path.is_symlink():
                cm.assert_no_junction_escape(out_dir_path, exports_dir)
                if not out_dir_path.is_dir():
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "OUT_DIR_NOT_A_DIRECTORY",
                        f"Export path exists and is not a directory: {out_dir_path}",
                    )
                if any(cm.work_members(out_dir_path)):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "EXPORT_DIR_NOT_EMPTY",
                        f"Export output directory must be empty or non-existent: {out_dir_path}",
                    )

        # Build optional ZIP payload in memory (flat root, exact requested outputs only)
        zip_bytes: bytes | None = None
        out_zip_sha: str | None = None
        if out_zip_path is not None:
            exports_dir = output_root(out_zip_path)
            exports_dir.mkdir(parents=True, exist_ok=True)
            out_zip_path.parent.mkdir(parents=True, exist_ok=True)
            cm.assert_no_junction_escape(out_zip_path.parent, exports_dir)
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
                for spec in file_specs:
                    zf.writestr(spec["member"], spec["data"])
            zip_bytes = zip_buf.getvalue()
            out_zip_sha = cm.sha256_bytes(zip_bytes)

        # Prepare atomic create-only WAL writes (NO receipt file!)
        writes: list[tuple[Path, bytes | None]] = []
        exported_files: dict[str, dict[str, Any]] = {}
        if out_dir_path is not None:
            for spec in file_specs:
                dest = cm.check_output_path(
                    out_dir_path / spec["member"],
                    out_dir_path,
                    workspace,
                    novel_id=novel_id,
                    input_paths=input_paths,
                )
                spec["dest"] = dest
                writes.append((dest, spec["data"]))
                exported_files[spec["member"]] = {
                    "role": spec["role"],
                    "format": spec["format"],
                    "path": str(dest),
                    "sha256": spec["sha256"],
                    "bytes": spec["bytes"],
                    "chapters": spec["chapters"],
                    "range_canonical": spec["range_canonical"],
                }
        if out_zip_path is not None and zip_bytes is not None:
            writes.append((out_zip_path, zip_bytes))

        op_name = "export.w5-export"
        intent_history_dir = (batch_dir / "history") if batch_dir is not None else (novel_dir / "history")
        cm.execute_write_ahead_transaction(
            novel_dir,
            intent_history_dir,
            operation=op_name,
            batch_id=batch_id,
            targets=writes,
            create_only=True,
        )

        # Post-write verification by re-opening every written file & ZIP from disk
        verification = _verify_written_outputs(
            file_specs,
            out_dir_path=out_dir_path,
            out_zip_path=out_zip_path,
            out_zip_sha=out_zip_sha,
            profile=profile,
        )

        if emit_reader and emit_publish:
            export_scope = "READER_AND_PUBLISH"
        elif emit_reader:
            export_scope = "READER_ONLY"
        else:
            export_scope = "PUBLISH_ONLY"

        total_inline_notes = (
            sum(publish_note_count_map.values())
            if emit_publish
            else sum(raw_note_counts_by_ch.values())
        )

        result: dict[str, Any] = {
            "status": "OK",
            "operation": op_name,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "edition_id": effective_edition,
            "export_scope": export_scope,
            "reader_exported": emit_reader,
            "publish_exported": emit_publish,
            "reader_only": emit_reader and not emit_publish,
            "publish_only": emit_publish and not emit_reader,
            "chapters": chapter_nums,
            "range_canonical": scope_label,
            "reader_format": reader_format,
            "publish_format": publish_format,
            "note_mode": note_mode,
            "total_inline_notes": total_inline_notes,
            "author_notes_stripped": strip_author_notes,
            "author_notes_stripped_chapters": author_notes_stripped_chapters,
            "ambiguous_author_note_separators": ambiguous_author_note_separators,
            "lang": effective_lang,
            "rtl": effective_rtl,
            "explicit_profanity_hits": explicit_profanity_hits_doc,
            "publish_authorized": False,
            "verified_after_write": True,
            "verification": verification,
            "recovered_intents": recovered,
        }
        if out_dir_path is not None:
            result["out_dir"] = str(out_dir_path)
            result["exported_files"] = exported_files
            if emit_reader and reader_member_name is not None:
                result["reader_path"] = exported_files[reader_member_name]["path"]
                result["full_reader_path"] = exported_files[reader_member_name]["path"]
                result["reader_sha256"] = reader_sha
            if emit_publish and publish_specs:
                first_pub = publish_specs[0]["member"]
                result["publish_path"] = exported_files[first_pub]["path"]
                result["hako_path"] = exported_files[first_pub]["path"]
                if split_n is not None or len(publish_specs) > 1:
                    result["hako_split_chapters"] = split_n
                    result["publish_paths"] = [exported_files[s["member"]]["path"] for s in publish_specs]
                    result["hako_paths"] = list(result["publish_paths"])
                    result["publish_parts"] = [
                        {
                            "member": s["member"],
                            "path": exported_files[s["member"]]["path"],
                            "sha256": s["sha256"],
                            "bytes": s["bytes"],
                            "chapters": s["chapters"],
                            "range_canonical": s["range_canonical"],
                        }
                        for s in publish_specs
                    ]
        if out_zip_path is not None and out_zip_sha is not None:
            result["out_zip"] = str(out_zip_path)
            result["out_zip_sha256"] = out_zip_sha
            result["zip_members"] = [spec["member"] for spec in file_specs]
        return result


def cmd_w5_export(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    if not args.out_dir and not args.out_zip:
        raise cm.NWUError(cm.EXIT_USAGE,"OUTPUT_REQUIRED","Use --out-dir or --out-zip")
    return _execute_w5_export(workspace, args, require_zip=not args.out_dir)


# ---------------------------------------------------------------------------
# CLI Argument Parser & Entrypoint
# ---------------------------------------------------------------------------

def _add_common_export_args(sp: argparse.ArgumentParser) -> None:
    sp.add_argument("--novel", required=True, help="Novel identifier under novels/")
    sp.add_argument("--batch", default=None, help="Optional batch identifier (omit for novel-level cross-batch export)")
    sp.add_argument("--use-publish-index", action="store_true", help="Use confirmed edition display numbers in local output only")
    sp.add_argument("--edition", default=None, help="Optional edition identifier (defaults to NOVEL_PROFILE primary_edition_id)")
    sp.add_argument("--hako-range", default=None, help="Contiguous chapter range e.g. 590-610 or C590_610")
    sp.add_argument("--chapters", default=None, help="Chapter range or list e.g. 590-610 or 590,595,600-605")
    sp.add_argument("--reader-only", action="store_true", help="Export only Reader output(s); omit publish outputs")
    sp.add_argument("--publish-only", action="store_true", help="Export only publish output(s); omit Reader outputs")
    sp.add_argument("--hako-split-chapters", "--split-chapters", dest="hako_split_chapters", type=int, default=None, help="Split publish output into N-chapter parts")
    sp.add_argument("--publish-format", choices=["hako_txt", "plain_txt", "markdown", "epub", "custom"], default=None)
    sp.add_argument("--custom-template", default=None, help="Path to declarative JSON custom export template")
    sp.add_argument("--reader-format", choices=["txt", "markdown", "epub"], default=None)
    sp.add_argument("--cover", help="EPUB cover PNG or JPEG in this novel’s assets directory")
    sp.add_argument("--author", help="EPUB author name")
    sp.add_argument("--note-mode", choices=["keep", "endnotes", "strip"], default="keep", help="How to render [[note: ...]] (default: keep)")
    sp.add_argument("--author-notes", choices=["auto", "keep", "strip"], default="auto", help="Author-note handling for publish outputs (default: auto = keep unless profile configures strip)")
    sp.add_argument("--lang", default=None, help="Optional BCP-47 language override for EPUB metadata (e.g. vi, ar, he)")
    sp.add_argument("--direction", choices=["auto", "ltr", "rtl"], default="auto", help="Text direction for EPUB (default: auto)")
    sp.add_argument("--rtl", action="store_true", help="Shortcut for --direction rtl")


def build_parser() -> cm.NWUArgumentParser:
    p = cm.NWUArgumentParser(prog="export.py", description="NWU Novel-Level & Batch Export (TXT, Markdown, EPUB 3, Custom, ZIP)")
    cm.add_global_flags(p)
    sub = p.add_subparsers(dest="subcommand", required=True)

    sp_dir = sub.add_parser("w5-export")
    cm.add_global_flags(sp_dir, suppress_defaults=True)
    _add_common_export_args(sp_dir)
    sp_dir.add_argument("--out-dir", default=None, help="Empty or non-existent output directory inside exports/")
    sp_dir.add_argument("--out-zip", default=None, help="Optional new ZIP path inside exports/ (never overwrites existing ZIP)")

    return p


def _dispatch(argv: list[str]) -> tuple[dict[str, Any], bool]:
    parser = build_parser()
    args = parser.parse_args(argv)
    workspace = cm.resolve_workspace_root(args.workspace)
    as_json = bool(getattr(args, "json", False))

    handlers = {
        "w5-export": cmd_w5_export,
    }
    with cm.helper_system_lease(workspace, f"export.{args.subcommand}"):
        return handlers[args.subcommand](workspace, args), as_json


def main(argv: list[str] | None = None) -> int:
    return cm.run_cli_main(_dispatch, argv)


if __name__ == "__main__":
    sys.exit(main())
