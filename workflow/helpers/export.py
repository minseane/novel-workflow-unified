"""NWU Helper 4: export.py — W5 Direct-File & Optional ZIP Export + POSTED Byte Guard.

100% Python 3 stdlib, Windows UTF-8 explicit I/O, novel-agnostic.
Implements subcommands from workflow/helpers/CLI_INTERFACE.md:
  w5-export, w5-zip
"""

from __future__ import annotations

import argparse
import contextlib
import html
import io
import os
import re
import shutil
import string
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
from workflow.helpers import inline_notes  # noqa: E402


# ---------------------------------------------------------------------------
# Hako Chapter Formatting (Author-Note Stripping & Prefix Rule)
# ---------------------------------------------------------------------------

ALLOWED_CUSTOM_SPLIT_MODES = frozenset({"single_file", "per_chapter", "every_n_chapters"})
_SAFE_EXPORT_FORMAT_SPEC_RE = re.compile(r"^[0-9]*[dxX]?$")
_VI_HEADING_SUBTITLE_RE = re.compile(
    r"^(?:\*{0,3}\s*)?(?:Chương|Chuong|Chapter|Ch\.|Hồi|Hoi)\s*[0-9]+(?:\.[0-9]+)?\s*(?:[:：.\-—–|]|\s+)\s*(.+)$",
    re.IGNORECASE,
)
_SCENE_BREAK_EXPORT_RE = re.compile(r"^\s*(?:\*{3,}|-{3,}|\*\s+\*\s+\*|＊\s*＊\s*＊)\s*$")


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


def _format_hako_chapter(
    sl: cm.ChapterSlice,
    profile: dict[str, Any],
    sep_regexes: list[re.Pattern[str]],
) -> tuple[bytes, bool]:
    """Render one chapter for Hako export per NOVEL_PROFILE.json rules.

    - Applies hako_prefix per reader_prefix_rule (without double-prefixing).
    - Strips author-note blocks starting at any configured author_note_policy.separator_patterns
      when author_note_policy.strip_for_hako is true.
    - Preserves chapter EOL style.
    """
    eol = "\r\n" if b"\r\n" in sl.raw_bytes else ("\r\n" if profile.get("source_eol") == "CRLF" else "\n")
    raw_text = sl.raw_bytes.decode("utf-8", errors="strict")
    had_trailing_eol = raw_text.endswith("\n") or raw_text.endswith("\r")
    lines = raw_text.splitlines()
    if not lines:
        return b"", False

    heading = lines[0]
    body_lines = lines[1:]

    # Apply reader_prefix_rule.hako_prefix (never relying on '***' alone to distinguish Reader vs Hako)
    prefix_rule = profile.get("reader_prefix_rule", {})
    hako_prefix = str(prefix_rule.get("hako_prefix", ""))
    if hako_prefix and not heading.startswith(hako_prefix):
        heading = f"{hako_prefix}{heading}"

    # Strip author notes / separators strictly per author_note_policy
    an_policy = profile.get("author_note_policy", {})
    stripped_note = False
    if an_policy.get("strip_for_hako") is True and sep_regexes:
        cut_idx: int | None = None
        for idx, bline in enumerate(body_lines):
            if any(rx.search(bline) for rx in sep_regexes):
                cut_idx = idx
                break
        if cut_idx is not None:
            body_lines = body_lines[:cut_idx]
            while body_lines and not body_lines[-1].strip():
                body_lines.pop()
            stripped_note = True

    out_lines = [heading, *body_lines]
    rendered = eol.join(out_lines)
    if had_trailing_eol or profile.get("trailing_eol", True):
        rendered += eol
    return rendered.encode("utf-8"), stripped_note


def _format_publish_chapter_plain(
    sl: cm.ChapterSlice,
    profile: dict[str, Any],
    sep_regexes: list[re.Pattern[str]],
) -> tuple[bytes, bool]:
    """Render one chapter cleanly for plain_txt/markdown/epub without injecting *** hako prefix."""
    p_plain = dict(profile)
    p_plain["reader_prefix_rule"] = {"reader_has_triple_star_prefix": False, "hako_prefix": "", "distinguish_reader_vs_hako_by_prefix_alone": False}
    raw_bytes, stripped = _format_hako_chapter(sl, p_plain, sep_regexes)
    text = raw_bytes.decode("utf-8", errors="strict")
    lines = text.splitlines()
    if lines:
        lines[0] = cm._strip_hako_prefix(lines[0], str(profile.get("reader_prefix_rule", {}).get("hako_prefix", "*** "))).strip()
        eol = "\r\n" if b"\r\n" in raw_bytes else "\n"
        had_eol = raw_bytes.endswith((b"\n", b"\r"))
        out = eol.join(lines) + (eol if had_eol else "")
        return out.encode("utf-8"), stripped
    return raw_bytes, stripped


def _render_markdown_bytes(chapter_payloads: list[tuple[int, bytes]]) -> bytes:
    """Render sequence of (chapter_num, chapter_utf8_bytes) cleanly into UTF-8 LF Markdown."""
    blocks: list[str] = []
    for ch_num, raw in chapter_payloads:
        lines = raw.decode("utf-8", errors="strict").splitlines()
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


_EPUB_SCENE_BREAK_RE = re.compile(r"^(?:\*\s*\*\s*\*+|\*{3,}|-{3,}|—\s*—(?:\s*—)*)$")

_EPUB_STYLE_CSS = (
    "body {\n"
    "  line-height: 1.65;\n"
    "  margin: 1.2em 4%;\n"
    '  font-family: Georgia, "Noto Serif", serif;\n'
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
    "  text-align: justify;\n"
    "}\n"
    "hr.scene-break {\n"
    "  border: 0;\n"
    "  border-top: 1px solid currentColor;\n"
    "  opacity: 0.35;\n"
    "  width: 32%;\n"
    "  margin: 1.4em auto;\n"
    "}\n"
)


def _build_epub_bytes(
    title: str,
    novel_id: str,
    chapter_payloads: list[tuple[int, bytes]],
    *,
    note_mode: str = "keep",
) -> bytes:
    """Build deterministic valid EPUB 3 (+ NCX fallback) archive with reader-friendly CSS, EPUB 3 footnotes & scene breaks using stdlib zipfile only."""
    buf = io.BytesIO()
    zip_dt = (2026, 1, 1, 0, 0, 0)
    modified_iso = "2026-01-01T00:00:00Z"
    safe_title = html.escape(_xml_safe(title))
    safe_novel = html.escape(_xml_safe(novel_id))

    def _w(zf: zipfile.ZipFile, name: str, data: bytes, *, compress: int = zipfile.ZIP_DEFLATED) -> None:
        zi = zipfile.ZipInfo(name, date_time=zip_dt)
        zi.compress_type = compress
        zf.writestr(zi, data)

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
        _w(zf, "OEBPS/style.css", _EPUB_STYLE_CSS.encode("utf-8"))
        manifest_items = [
            '    <item id="css" href="style.css" media-type="text/css"/>',
            '    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
            '    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        ]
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
                heading = _xml_safe(lines[0].strip() if lines else f"Chapter {_ch}")
                body_paras = [_xml_safe(ln.strip()) for ln in lines[1:] if _xml_safe(ln.strip())]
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
                elif inline_notes.OPEN_MARKER in p and note_mode != "strip":
                    p_xhtml, p_asides, fn_cursor = inline_notes.render_paragraph_for_epub_xhtml(
                        p,
                        chapter_num=_ch if _ch > 0 else idx,
                        start_index=fn_cursor,
                    )
                    ch_asides.extend(p_asides)
                    body_nodes.append(f"  <p>{p_xhtml}</p>")
                else:
                    body_nodes.append(f"  <p>{html.escape(p)}</p>")
            footnotes_block = inline_notes.build_epub_footnotes_section(_ch if _ch > 0 else idx, ch_asides)
            if footnotes_block:
                body_nodes.append(footnotes_block)
            p_html = "\n".join(body_nodes)
            xhtml = (
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<!DOCTYPE html>\n'
                '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="vi" lang="vi">\n'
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
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="vi" lang="vi">\n'
            f'<head><title>{safe_title}</title><link rel="stylesheet" type="text/css" href="style.css" /></head>\n'
            '<body>\n  <nav epub:type="toc"><h1>Contents</h1><ol>\n'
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
            '    <dc:language>vi</dc:language>\n'
            f'    <meta property="dcterms:modified">{modified_iso}</meta>\n'
            '  </metadata>\n'
            '  <manifest>\n'
            + "\n".join(manifest_items)
            + '\n  </manifest>\n  <spine toc="ncx">\n'
            + "\n".join(spine_items)
            + '\n  </spine>\n</package>\n'
        )
        _w(zf, "OEBPS/content.opf", _validate_xml_bytes(opf.encode("utf-8"), "OEBPS/content.opf"))
    epub_bytes = buf.getvalue()
    expected_hrefs = [f"ch_{idx:04d}.xhtml" for idx, _ in enumerate(chapter_payloads, 1)]
    verify_epub3_export_gate(
        epub_bytes,
        expected_chapter_count=len(chapter_payloads),
        expected_lang="vi",
        expected_spine_hrefs=expected_hrefs,
    )
    return epub_bytes


def verify_epub3_export_gate(
    epub_bytes: bytes,
    *,
    expected_chapter_count: int,
    expected_lang: str = "vi",
    expected_spine_hrefs: list[str] | None = None,
) -> None:
    """Fail-closed EPUB 3 export gate verifying mimetype ZIP_STORED position, container rootfile, unique ordered OPF/nav/ncx spine parity & xml:lang."""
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
        cont_root = ET.fromstring(zf.read("META-INF/container.xml"))
        cont_ns = "{urn:oasis:names:tc:opendocument:xmlns:container}"
        rootfiles = [el.attrib.get("full-path", "") for el in cont_root.iter(f"{cont_ns}rootfile")]
        if rootfiles != ["OEBPS/content.opf"]:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_CONTAINER_INVALID", f"container.xml rootfile mismatch: {rootfiles!r}")
        opf_root = ET.fromstring(zf.read("OEBPS/content.opf"))
        dc_ns = "{http://purl.org/dc/elements/1.1/}"
        opf_ns = "{http://www.idpf.org/2007/opf}"
        langs = [(el.text or "").strip() for el in opf_root.iter(f"{dc_ns}language")]
        if langs != [expected_lang]:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_LANG_MISMATCH", f"OPF dc:language {langs!r} != [{expected_lang!r}]")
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
        for idref in spine_refs:
            href = manifest_hrefs.get(idref)
            member = f"OEBPS/{href}" if href else ""
            if not href or member not in names:
                raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_SPINE_BROKEN_REF", f"Spine idref {idref!r} missing member {member!r}")
            ET.fromstring(zf.read(member))
            spine_hrefs.append(href)
        if len(set(spine_hrefs)) != len(spine_hrefs):
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_SPINE_DUPLICATE_HREF", "Multiple spine items reference the same XHTML chapter")
        if expected_spine_hrefs is not None and spine_hrefs != expected_spine_hrefs:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_SPINE_HREF_MISMATCH", f"Spine hrefs {spine_hrefs!r} != expected {expected_spine_hrefs!r}")
        nav_root = ET.fromstring(zf.read("OEBPS/nav.xhtml"))
        xml_lang = nav_root.attrib.get("{http://www.w3.org/XML/1998/namespace}lang", "")
        if xml_lang != expected_lang:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_NAV_LANG_MISMATCH", f"nav.xhtml xml:lang {xml_lang!r} != {expected_lang!r}")
        xhtml_ns = "{http://www.w3.org/1999/xhtml}"
        nav_hrefs = [a.attrib.get("href", "") for a in nav_root.iter(f"{xhtml_ns}a") if a.attrib.get("href")]
        if nav_hrefs != spine_hrefs:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_NAV_SPINE_MISMATCH", f"nav.xhtml hrefs {nav_hrefs!r} != spine {spine_hrefs!r}")
        ncx_root = ET.fromstring(zf.read("OEBPS/toc.ncx"))
        ncx_ns = "{http://www.daisy.org/z3986/2005/ncx/}"
        ncx_srcs = [c_el.attrib.get("src", "") for c_el in ncx_root.iter(f"{ncx_ns}content")]
        if ncx_srcs != spine_hrefs:
            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, "EPUB3_NCX_SPINE_MISMATCH", f"toc.ncx content@src {ncx_srcs!r} != spine {spine_hrefs!r}")


# ---------------------------------------------------------------------------
# Level 3 (Canon/Arc Revision) Frozen Export Preservation Helpers
# ---------------------------------------------------------------------------

FROZEN_EXPORTS_MANIFEST = ".frozen_exports.json"
FROZEN_EXPORT_MARKER = ".frozen_export.json"


def _load_frozen_exports_manifest(exports_dir: Path) -> dict[str, Any]:
    """Read exports/.frozen_exports.json if present (validated inside exports_dir)."""
    mpath = exports_dir / FROZEN_EXPORTS_MANIFEST
    if not (mpath.exists() or mpath.is_symlink()):
        return {"schema_version": 1, "frozen_dirs": {}, "frozen_zips": {}, "frozen_receipts": {}}
    cm.assert_no_junction_escape(mpath, exports_dir)
    doc = cm.read_json_file(mpath)
    if not isinstance(doc, dict):
        raise cm.NWUError(cm.EXIT_IO, "INVALID_FROZEN_MANIFEST", f"Malformed frozen exports manifest: {mpath}")
    return {
        "schema_version": 1,
        "novel_id": doc.get("novel_id"),
        "batch_id": doc.get("batch_id"),
        "updated_at": doc.get("updated_at"),
        "frozen_dirs": dict(doc.get("frozen_dirs") or {}),
        "frozen_zips": dict(doc.get("frozen_zips") or {}),
        "frozen_receipts": dict(doc.get("frozen_receipts") or {}),
    }


def _assert_not_frozen_export_target(
    exports_dir: Path,
    out_dir_path: Path | None,
    out_zip_path: Path | None,
    receipt_path: Path | None = None,
) -> None:
    """Block overwriting or writing inside any Level-3 frozen export directory, ZIP, or receipt (exit 5)."""
    if not exports_dir.is_dir():
        return
    exp_real = cm.resolve_real(exports_dir)
    manifest = _load_frozen_exports_manifest(exports_dir)

    frozen_dir_paths: list[Path] = []
    for rel_d in manifest["frozen_dirs"]:
        if isinstance(rel_d, str) and rel_d:
            cand = cm.resolve_real(exp_real / rel_d)
            if cm.is_within(cand, exp_real):
                frozen_dir_paths.append(cand)

    frozen_zip_paths: list[Path] = []
    for rel_z in manifest["frozen_zips"]:
        if isinstance(rel_z, str) and rel_z:
            cand = cm.resolve_real(exp_real / rel_z)
            if cm.is_within(cand, exp_real):
                frozen_zip_paths.append(cand)

    frozen_receipt_paths: list[Path] = []
    for rel_r in manifest["frozen_receipts"]:
        if isinstance(rel_r, str) and rel_r:
            cand = cm.resolve_real(exp_real / rel_r)
            if cm.is_within(cand, exp_real):
                frozen_receipt_paths.append(cand)

    if out_dir_path is not None:
        out_real = cm.resolve_real(out_dir_path)
        if (out_dir_path / FROZEN_EXPORT_MARKER).exists():
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "FROZEN_EXPORT_IMMUTABLE",
                f"Export directory is frozen for Level-3 Canon/Arc Revision and cannot be overwritten: {out_dir_path}",
            )
        for fd in frozen_dir_paths:
            if cm.paths_equal(out_real, fd) or cm.is_within(out_real, fd) or cm.is_within(fd, out_real):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "FROZEN_EXPORT_IMMUTABLE",
                    f"Target export directory conflicts with frozen Level-3 export {fd}; choose a fresh export_id.",
                )

    if out_zip_path is not None:
        zip_real = cm.resolve_real(out_zip_path)
        for fz in frozen_zip_paths:
            if cm.paths_equal(zip_real, fz):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "FROZEN_EXPORT_IMMUTABLE",
                    f"Target ZIP path is frozen for Level-3 Canon/Arc Revision and cannot be overwritten: {out_zip_path}",
                )
        for fd in frozen_dir_paths:
            if cm.is_within(zip_real, fd):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "FROZEN_EXPORT_IMMUTABLE",
                    f"Target ZIP path resides inside frozen Level-3 export directory {fd}",
                )

    if receipt_path is not None:
        rec_real = cm.resolve_real(receipt_path)
        for fr in frozen_receipt_paths:
            if cm.paths_equal(rec_real, fr):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "FROZEN_EXPORT_IMMUTABLE",
                    f"Target export receipt is frozen for Level-3 Canon/Arc Revision and cannot be overwritten: {receipt_path}",
                )


def _freeze_existing_exports_locked(
    exports_dir: Path,
    novel_id: str,
    batch_id: str,
    *,
    reason: str = "level3_canon_arc_revision",
) -> dict[str, Any]:
    """Freeze all existing verified export bundles under exports_dir (idempotent, atomic)."""
    if not exports_dir.is_dir():
        return {"frozen_dirs_count": 0, "frozen_zips_count": 0, "frozen_receipts_count": 0, "manifest_path": None}
    exp_real = cm.resolve_real(exports_dir)
    manifest = _load_frozen_exports_manifest(exports_dir)
    manifest["novel_id"] = novel_id
    manifest["batch_id"] = batch_id
    now_iso = cm.utc_now_iso()
    manifest["updated_at"] = now_iso

    newly_frozen_dirs: list[str] = []
    newly_frozen_zips: list[str] = []
    for cur_root_str, dirnames, filenames in os.walk(exports_dir, followlinks=False):
        cur_root = Path(cur_root_str)
        cm.assert_no_junction_escape(cur_root, exports_dir)
        dirnames[:] = [dn for dn in sorted(dirnames) if not dn.startswith(".stage_") and not (cur_root / dn).is_symlink()]
        for fn in sorted(filenames):
            if not fn.endswith("_export_receipt.json"):
                continue
            rpath = cur_root / fn
            if rpath.is_symlink():
                continue
            cm.assert_no_junction_escape(rpath, exports_dir)
            try:
                rec = cm.read_json_file(rpath)
            except cm.NWUError as exc:
                raise cm.NWUError(
                    cm.EXIT_IO,
                    "INVALID_EXPORT_RECEIPT",
                    f"Cannot freeze exports: unreadable or corrupt export receipt {rpath}: {exc}",
                ) from exc
            if not (isinstance(rec, dict) and rec.get("novel_id") == novel_id and rec.get("batch_id") == batch_id):
                continue
            r_rel = cm.resolve_real(rpath).relative_to(exp_real).as_posix()
            manifest["frozen_receipts"].setdefault(
                r_rel,
                {"sha256": cm.sha256_file(rpath), "frozen_at": now_iso, "reason": reason},
            )
            leaf_dir = rpath.parent
            is_leaf_subdir = leaf_dir != exports_dir
            is_w5_zip = rec.get("operation") == "export.w5-zip"
            if is_leaf_subdir and not is_w5_zip:
                d_rel = cm.resolve_real(leaf_dir).relative_to(exp_real).as_posix()
                if d_rel not in manifest["frozen_dirs"]:
                    manifest["frozen_dirs"][d_rel] = {
                        "receipt_relpath": r_rel,
                        "frozen_at": now_iso,
                        "reason": reason,
                    }
                    newly_frozen_dirs.append(d_rel)
                marker_path = leaf_dir / FROZEN_EXPORT_MARKER
                if not marker_path.exists():
                    cm.atomic_write_json(
                        marker_path,
                        {
                            "schema_version": 1,
                            "novel_id": novel_id,
                            "batch_id": batch_id,
                            "frozen_at": now_iso,
                            "reason": reason,
                            "receipt_name": rpath.name,
                            "receipt_sha256": cm.sha256_file(rpath),
                        },
                    )
            # Resolve attached ZIP using absolute path + portable relative fallbacks (works after workspace move)
            zip_candidates: list[Path] = []
            zp_raw = rec.get("out_zip_path")
            if isinstance(zp_raw, str) and zp_raw:
                zip_candidates.append(Path(zp_raw))
            zn_raw = rec.get("out_zip_name")
            if isinstance(zn_raw, str) and zn_raw and Path(zn_raw).name == zn_raw:
                if is_leaf_subdir:
                    zip_candidates.append(leaf_dir.parent / zn_raw)
                zip_candidates.append(exports_dir / zn_raw)
            if is_w5_zip or not is_leaf_subdir:
                stem = rpath.name[: -len("_export_receipt.json")]
                zip_candidates.append(leaf_dir / f"{stem}.zip")
            exp_zsha = rec.get("out_zip_sha256")
            resolved_zips: list[tuple[Path, str]] = []
            for zc in zip_candidates:
                if not (zc.is_file() and not zc.is_symlink()):
                    continue
                try:
                    cm.assert_no_junction_escape(zc, exports_dir)
                    zc_real = cm.resolve_real(zc)
                    z_rel = zc_real.relative_to(exp_real).as_posix()
                except (cm.NWUError, OSError, ValueError):
                    continue
                if all(existing_rel != z_rel for _, existing_rel in resolved_zips):
                    resolved_zips.append((zc, z_rel))
            chosen_zip: tuple[Path, str] | None = None
            if resolved_zips:
                for zp_cand, z_rel_cand in resolved_zips:
                    if isinstance(exp_zsha, str) and exp_zsha and cm.sha256_file(zp_cand) == exp_zsha:
                        chosen_zip = (zp_cand, z_rel_cand)
                        break
                if chosen_zip is None:
                    chosen_zip = resolved_zips[0]
            if chosen_zip is not None:
                zp, z_rel = chosen_zip
                if z_rel not in manifest["frozen_zips"]:
                    manifest["frozen_zips"][z_rel] = {
                        "sha256": cm.sha256_file(zp),
                        "frozen_at": now_iso,
                        "reason": reason,
                    }
                    newly_frozen_zips.append(z_rel)

    mpath = exports_dir / FROZEN_EXPORTS_MANIFEST
    if manifest["frozen_dirs"] or manifest["frozen_zips"] or manifest["frozen_receipts"]:
        cm.atomic_write_json(mpath, manifest)
        return {
            "frozen_dirs_count": len(manifest["frozen_dirs"]),
            "frozen_zips_count": len(manifest["frozen_zips"]),
            "frozen_receipts_count": len(manifest["frozen_receipts"]),
            "newly_frozen_dirs": newly_frozen_dirs,
            "newly_frozen_zips": newly_frozen_zips,
            "manifest_path": str(mpath),
        }
    return {"frozen_dirs_count": 0, "frozen_zips_count": 0, "frozen_receipts_count": 0, "newly_frozen_dirs": [], "newly_frozen_zips": [], "manifest_path": None}


def cmd_freeze_exports(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Freeze all existing exports in a batch before a Level-3 Canon/Arc Revision."""
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)
    reason = str(getattr(args, "reason", None) or "level3_canon_arc_revision").strip() or "level3_canon_arc_revision"
    with cm.novel_commit_lock(novel_dir) as recovered:
        if not batch_dir.is_dir():
            raise cm.NWUError(cm.EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
        exports_dir = batch_dir / "exports"
        if exports_dir.exists() or exports_dir.is_symlink():
            exports_dir = cm.assert_no_junction_escape(exports_dir, batch_dir)
        info = _freeze_existing_exports_locked(exports_dir, novel_id, batch_id, reason=reason)
        return {
            "status": "OK",
            "operation": "export.freeze-exports",
            "novel_id": novel_id,
            "batch_id": batch_id,
            "reason": reason,
            "recovered_intents": recovered,
            **info,
        }


# ---------------------------------------------------------------------------
# Subcommands: w5-export & w5-zip
# ---------------------------------------------------------------------------

def _execute_w5_export(workspace: Path, args: argparse.Namespace, *, require_zip: bool) -> dict[str, Any]:
    novel_id = cm.validate_identifier(args.novel, "--novel")
    batch_id = cm.validate_identifier(args.batch, "--batch")
    raw_hako_range = getattr(args, "hako_range", None)
    raw_chapters = getattr(args, "chapters", None)
    if bool(raw_hako_range) == bool(raw_chapters):
        raise cm.NWUError(cm.EXIT_USAGE, "INVALID_EXPORT_SCOPE", "Specify exactly one of --hako-range or --chapters.")
    if raw_chapters:
        requested_hako_chapters = cm.parse_chapter_selection(raw_chapters)
        is_contiguous = requested_hako_chapters == list(range(requested_hako_chapters[0], requested_hako_chapters[-1] + 1))
        if is_contiguous:
            hako_canonical = f"C{requested_hako_chapters[0]}_{requested_hako_chapters[-1]}" if len(requested_hako_chapters) > 1 else f"C{requested_hako_chapters[0]}"
        elif len(requested_hako_chapters) <= 5:
            hako_canonical = "C" + "_".join(str(c) for c in requested_hako_chapters)
        else:
            hako_canonical = f"C{requested_hako_chapters[0]}_{requested_hako_chapters[-1]}_sel{len(requested_hako_chapters)}"
    else:
        hako_rng = cm.parse_chapter_range(raw_hako_range)
        requested_hako_chapters = hako_rng["chapters"]
        hako_canonical = hako_rng["canonical"]
    publish_only = bool(getattr(args, "publish_only", False))
    ceo_override_flag = bool(getattr(args, "ceo_override", False) or getattr(args, "ceo_override_posted", False))
    override_reason = str(getattr(args, "reason", None) or "").strip()
    if bool(getattr(args, "ceo_override", False)) and not override_reason:
        raise cm.NWUError(
            cm.EXIT_USAGE,
            "CEO_OVERRIDE_REASON_REQUIRED",
            "--ceo-override requires a non-empty --reason explaining explicit owner approval.",
        )

    novel_dir = cm.get_novel_dir(workspace, novel_id)
    batch_dir = cm.get_batch_dir(workspace, novel_id, batch_id, must_exist=False)
    exports_dir = batch_dir / "exports"
    if exports_dir.exists() or exports_dir.is_symlink():
        exports_dir = cm.assert_no_junction_escape(exports_dir, batch_dir)
    reader_path = batch_dir / "Reader_CURRENT.txt"

    input_paths: list[Path] = [reader_path, batch_dir / "BATCH_STATE.json", novel_dir / "CHAPTER_MAP.csv"]

    out_dir_path: Path | None = None
    out_zip_path: Path | None = None
    if require_zip:
        out_zip_path = cm.check_output_path(
            args.out_zip,
            exports_dir,
            workspace,
            novel_id=novel_id,
            input_paths=input_paths,
        )
        if out_zip_path.exists() or out_zip_path.is_symlink():
            cm.assert_no_junction_escape(out_zip_path, exports_dir)
        receipt_path = cm.check_output_path(
            out_zip_path.parent / f"{out_zip_path.stem}_export_receipt.json",
            exports_dir,
            workspace,
            novel_id=novel_id,
            input_paths=[*input_paths, out_zip_path],
        )
    else:
        out_dir_path = cm.check_output_path(
            args.out_dir,
            exports_dir,
            workspace,
            novel_id=novel_id,
            input_paths=input_paths,
            allow_dir_root=False,
        )
        if out_dir_path.exists() or out_dir_path.is_symlink():
            cm.assert_no_junction_escape(out_dir_path, exports_dir)
            if not out_dir_path.is_dir():
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "OUT_DIR_NOT_A_DIRECTORY",
                    f"Export path exists and is not a directory: {out_dir_path}",
                )
            _assert_not_frozen_export_target(exports_dir, out_dir_path, None)
            if any(out_dir_path.iterdir()):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "EXPORT_DIR_NOT_EMPTY",
                    f"Export output directory must be empty or non-existent: {out_dir_path}",
                )
        if getattr(args, "out_zip", None):
            out_zip_path = cm.check_output_path(
                args.out_zip,
                exports_dir,
                workspace,
                novel_id=novel_id,
                input_paths=[*input_paths, out_dir_path],
            )
            if out_zip_path.exists() or out_zip_path.is_symlink():
                cm.assert_no_junction_escape(out_zip_path, exports_dir)
            if cm.paths_equal(out_zip_path, out_dir_path) or cm.is_within(out_zip_path, out_dir_path):
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "PATH_CONTAINMENT_VIOLATION",
                    f"Optional ZIP path {out_zip_path} cannot alias or reside inside export folder {out_dir_path}",
                )
        receipt_path = cm.check_output_path(
            out_dir_path / f"{novel_id}_{batch_id}_export_receipt.json",
            out_dir_path,
            workspace,
            novel_id=novel_id,
            input_paths=input_paths,
        )

    with cm.novel_commit_lock(novel_dir) as recovered:
        if not batch_dir.is_dir():
            raise cm.NWUError(cm.EXIT_IO, "BATCH_NOT_FOUND", f"Batch directory not found: {batch_dir}")
        maintenance_tier = getattr(args, "maintenance_tier", None)
        _assert_not_frozen_export_target(exports_dir, out_dir_path, out_zip_path, receipt_path)
        frozen_prior_info: dict[str, Any] | None = None
        if maintenance_tier == "canon_revision":
            frozen_prior_info = _freeze_existing_exports_locked(
                exports_dir, novel_id, batch_id, reason="level3_canon_arc_revision"
            )
            _assert_not_frozen_export_target(exports_dir, out_dir_path, out_zip_path, receipt_path)
        profile = cm.load_novel_profile(workspace, novel_dir)
        bs_doc = cm.load_batch_state(workspace, batch_dir)
        cm_rows = cm.read_chapter_map(novel_dir)
        edition_id: str = bs_doc["edition_id"]

        # Read Reader_CURRENT.txt ONCE into memory and pin reader_current_sha
        reader_bytes = cm.read_bytes_strict(reader_path)
        if not reader_bytes.strip():
            raise cm.NWUError(
                cm.EXIT_IO,
                "EMPTY_READER_CURRENT",
                f"Reader_CURRENT.txt is empty: {reader_path}",
            )
        reader_current_sha = cm.sha256_bytes(reader_bytes)
        pinned_reader_sha = bs_doc.get("reader_current_sha")
        if pinned_reader_sha and reader_current_sha != pinned_reader_sha:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "READER_CURRENT_SHA_MISMATCH",
                f"Reader_CURRENT.txt SHA ({reader_current_sha}) does not match BATCH_STATE.reader_current_sha ({pinned_reader_sha})",
            )

        # Parse Reader_CURRENT.txt via shared canonical chapter-slice byte boundary parser
        slices = cm.parse_chapters_from_bytes(reader_bytes, profile, mode="reader")
        if not slices:
            raise cm.NWUError(
                cm.EXIT_IO,
                "NO_CHAPTERS_PARSED",
                f"No chapters could be parsed from {reader_path}",
            )

        by_ch: dict[int, cm.ChapterSlice] = {}
        for sl in slices:
            if sl.chapter_num in by_ch:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "DUPLICATE_CHAPTER_IN_READER",
                    f"Duplicate canonical chapter {sl.chapter_num} in {reader_path}",
                )
            by_ch[sl.chapter_num] = sl

        # Validate every requested Hako chapter is in BATCH_STATE["releasable_chapters"]
        releasable_set: set[int] = set(bs_doc["releasable_chapters"])
        chapters_meta: dict[str, Any] = bs_doc.get("chapters", {})
        hold_set: set[int] = {
            int(k) for k, v in chapters_meta.items() if v.get("state") == "hold"
        } | set(bs_doc.get("chapters_hold", []))
        excluded_set: set[int] = {
            int(k) for k, v in chapters_meta.items() if v.get("state") == "excluded"
        }

        allowed_batch_chs = set(bs_doc.get("active_chapters", [])) | hold_set | excluded_set | set(bs_doc.get("chapters_posted", []))
        out_of_batch = sorted(ch for ch in by_ch if ch not in allowed_batch_chs)
        if out_of_batch:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "OUT_OF_BATCH_CHAPTER_IN_READER",
                f"Reader_CURRENT.txt contains out-of-batch chapter(s) {out_of_batch} outside batch {batch_id}",
                {"out_of_batch_chapters": out_of_batch},
            )

        blocked_non_releasable = [ch for ch in requested_hako_chapters if ch not in releasable_set]
        if blocked_non_releasable:
            blocked_hold = [ch for ch in blocked_non_releasable if ch in hold_set]
            blocked_excl = [ch for ch in blocked_non_releasable if ch in excluded_set]
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "HAKO_CHAPTER_NOT_RELEASABLE",
                f"Requested Hako chapter(s) {blocked_non_releasable} are not in BATCH_STATE.releasable_chapters",
                {
                    "blocked_chapters": blocked_non_releasable,
                    "hold_chapters": blocked_hold,
                    "excluded_chapters": blocked_excl,
                    "releasable_chapters": sorted(releasable_set),
                },
            )

        missing_hako = [ch for ch in requested_hako_chapters if ch not in by_ch]
        if missing_hako:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "HAKO_CHAPTER_MISSING_IN_READER",
                f"Requested Hako chapter(s) {missing_hako} missing from Reader_CURRENT.txt",
                {"missing_chapters": missing_hako},
            )

        # Index POSTED CHAPTER_MAP.csv rows strictly for this batch's edition_id
        posted_rows: dict[int, dict[str, str]] = {}
        for row in cm_rows:
            if row["edition_id"].casefold() == edition_id.casefold() and row["posted"] == "true":
                posted_rows[int(row["canonical_chapter"])] = row

        bs_posted_missing_in_cm = sorted(set(bs_doc.get("chapters_posted", [])) - set(posted_rows.keys()))
        if bs_posted_missing_in_cm:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "POSTED_STATE_DESYNC",
                f"BATCH_STATE.json marks chapter(s) {bs_posted_missing_in_cm} POSTED for edition {edition_id!r}, "
                "but CHAPTER_MAP.csv lacks matching posted=true rows",
                {"edition_id": edition_id, "missing_in_chapter_map": bs_posted_missing_in_cm},
            )

        # Gate 1: FULL Reader POSTED byte preservation & completeness gate
        # (--ceo-override-posted NEVER bypasses FULL Reader POSTED byte drift or omission.)
        reserved_set = set(range(bs_doc["reserved_range"]["start"], bs_doc["reserved_range"]["end"] + 1))
        batch_posted_chs = sorted(
            set(bs_doc.get("chapters_posted", []))
            | (set(posted_rows.keys()) & (set(bs_doc.get("active_chapters", [])) | reserved_set))
        )
        posted_in_hold = [ch for ch in batch_posted_chs if ch in hold_set or ch in excluded_set]
        if posted_in_hold:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "POSTED_CHAPTER_IN_HOLD",
                f"POSTED chapter(s) {posted_in_hold} cannot be omitted via hold/excluded in FULL Reader",
                {"posted_in_hold": posted_in_hold},
            )
        missing_posted = [ch for ch in batch_posted_chs if ch not in by_ch]
        if missing_posted:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "POSTED_CHAPTER_MISSING_IN_READER",
                f"POSTED chapter(s) {missing_posted} for edition {edition_id!r} are missing or unparseable in Reader_CURRENT.txt",
                {"edition_id": edition_id, "missing_posted_chapters": missing_posted},
            )
        # Verify EVERY releasable non-HOLD/non-excluded chapter required in FULL Reader exists in Reader_CURRENT.txt
        # (For scoped --publish-only, only the requested publish chapters are required; unrelated missing/unverified chapters are warned.)
        required_full_chs = sorted(releasable_set - hold_set - excluded_set)
        scope_chs_set = set(requested_hako_chapters)
        unrelated_batch_warnings: list[dict[str, Any]] = []
        if publish_only:
            export_scope = "SCOPED_PUBLISH_ONLY"
            for ch in required_full_chs:
                if ch in scope_chs_set:
                    continue
                if ch not in by_ch:
                    unrelated_batch_warnings.append(
                        {"chapter": ch, "code": "MISSING_IN_READER", "note": "outside publish-only scope"}
                    )
        else:
            export_scope = "FULL_BATCH"
            missing_full = [ch for ch in required_full_chs if ch not in by_ch]
            if missing_full:
                raise cm.NWUError(
                    cm.EXIT_GATE_BLOCKED,
                    "FULL_READER_MISSING_CHAPTERS",
                    f"Releasable chapter(s) {missing_full} are missing from Reader_CURRENT.txt for FULL Reader export",
                    {"missing_full_chapters": missing_full},
                )

        # Verify W5 entry criteria: chapters in export scope must be 'verified' and Gate A51 must PASS
        allowed_w5_states = (
            {"verified", "spot_checked"}
            if (bs_doc.get("qa_mode") == "light_mode" and bs_doc.get("review_scope") == "flagged_only")
            else {"verified"}
        )
        verify_target_chs = (
            sorted(scope_chs_set)
            if publish_only
            else sorted(scope_chs_set | set(required_full_chs))
        )
        if publish_only:
            for ch in required_full_chs:
                if ch in scope_chs_set:
                    continue
                st = (chapters_meta.get(str(ch)) or {}).get("state")
                if st not in allowed_w5_states:
                    unrelated_batch_warnings.append(
                        {"chapter": ch, "code": "UNVERIFIED_OUTSIDE_SCOPE", "state": st, "note": "outside publish-only scope"}
                    )
        unverified_reqs = {
            ch: (chapters_meta.get(str(ch)) or {}).get("state")
            for ch in verify_target_chs
            if (chapters_meta.get(str(ch)) or {}).get("state") not in allowed_w5_states
        }
        if unverified_reqs:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "W5_CHAPTER_NOT_VERIFIED",
                f"Cannot export unverified chapter(s) {unverified_reqs}; W5 export requires state=='verified' and Gate A51 PASS",
                {"unverified_chapters": {str(k): v for k, v in unverified_reqs.items()}},
            )
        if publish_only:
            a51_exp = cm.check_a51_gate(workspace, novel_dir, batch_dir, scope_chapters=scope_chs_set)
        else:
            a51_exp = cm.check_a51_gate(workspace, novel_dir, batch_dir)

        posted_chapters_verified: list[dict[str, Any]] = []
        drifted_posted: list[dict[str, Any]] = []
        for sl in slices:
            ch = sl.chapter_num
            if ch not in posted_rows:
                continue
            if publish_only and ch not in scope_chs_set:
                continue
            expected_posted_sha = posted_rows[ch]["chapter_byte_sha256"]
            if sl.sha256 == expected_posted_sha:
                posted_chapters_verified.append(
                    {
                        "chapter": ch,
                        "status": "EXACT_MATCH",
                        "chapter_byte_sha256": sl.sha256,
                    }
                )
            else:
                if ceo_override_flag and override_reason:
                    posted_chapters_verified.append(
                        {
                            "chapter": ch,
                            "status": "CEO_DIRECT_OVERRIDE",
                            "reason": override_reason,
                            "prior_sha256": expected_posted_sha,
                            "chapter_byte_sha256": sl.sha256,
                        }
                    )
                else:
                    drifted_posted.append(
                        {
                            "edition_id": edition_id,
                            "chapter": ch,
                            "expected_posted_sha256": expected_posted_sha,
                            "actual_reader_sha256": sl.sha256,
                            "ceo_override_posted": ceo_override_flag,
                        }
                    )

        if drifted_posted:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "POSTED_FULL_READER_BYTE_DRIFT",
                (
                    f"FULL Reader POSTED byte preservation failed for chapter(s) "
                    f"{[d['chapter'] for d in drifted_posted]} in edition {edition_id!r}; "
                    "modified POSTED bytes require --ceo-override --reason \"...\""
                ),
                {"drifted_chapters": drifted_posted},
            )

        # Gate 2: Hako POSTED re-export gate (exit 5 unless explicit --ceo-override --reason)
        posted_in_hako = [ch for ch in requested_hako_chapters if ch in posted_rows]
        blocked_hako_posted: list[int] = []
        for ch in posted_in_hako:
            if ceo_override_flag and bool(override_reason):
                continue
            blocked_hako_posted.append(ch)

        if blocked_hako_posted:
            raise cm.NWUError(
                cm.EXIT_CONFLICT,
                "HAKO_POSTED_REEXPORT_BLOCKED",
                (
                    f"Cannot re-export POSTED chapter(s) {blocked_hako_posted} in Hako "
                    "without explicit --ceo-override --reason \"...\""
                ),
                {"edition_id": edition_id, "blocked_chapters": blocked_hako_posted},
            )

        # Assemble FULL Reader bytes: exclude unverified HOLD and excluded chapters,
        # concatenating all remaining chapters' exact raw bytes so every POSTED chapter
        # retains 100% identical canonical byte slice & chapter_byte_sha256.
        included_full_slices: list[cm.ChapterSlice] = []
        omitted_hold_set: set[int] = set(hold_set)
        omitted_excluded_set: set[int] = set(excluded_set)
        for sl in slices:
            if sl.chapter_num in hold_set:
                omitted_hold_set.add(sl.chapter_num)
                continue
            if sl.chapter_num in excluded_set or sl.chapter_num not in releasable_set:
                omitted_excluded_set.add(sl.chapter_num)
                continue
            included_full_slices.append(sl)

        if not included_full_slices:
            raise cm.NWUError(
                cm.EXIT_GATE_BLOCKED,
                "EMPTY_FULL_READER_EXPORT",
                "No releasable or posted chapters remain for FULL Reader after excluding HOLD/excluded chapters",
            )

        preamble = (
            reader_bytes[: slices[0].start_byte]
            if (slices and included_full_slices and included_full_slices[0].chapter_num == slices[0].chapter_num and slices[0].start_byte > 0)
            else b""
        )
        full_reader_bytes = preamble + b"".join(sl.raw_bytes for sl in included_full_slices)
        full_reader_sha = cm.sha256_bytes(full_reader_bytes)
        full_reader_chapters = [sl.chapter_num for sl in included_full_slices]

        # Post-assembly self-verification: re-parse FULL Reader and verify every POSTED chapter's byte SHA
        reparsed_full = {
            s.chapter_num: s for s in cm.parse_chapters_from_bytes(full_reader_bytes, profile, mode="reader")
        }
        for ver in posted_chapters_verified:
            ch = ver["chapter"]
            if ch not in reparsed_full:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "POSTED_CHAPTER_OMITTED_IN_FULL_READER",
                    f"POSTED chapter {ch} was omitted from assembled FULL Reader",
                )
            if reparsed_full[ch].sha256 != ver["chapter_byte_sha256"]:
                raise cm.NWUError(
                    cm.EXIT_CONFLICT,
                    "FULL_READER_POST_ASSEMBLY_SHA_DRIFT",
                    f"Post-assembly FULL Reader SHA drift detected on POSTED chapter {ch}",
                )

        # Compile author_note_policy.separator_patterns for Hako assembly
        an_policy = profile.get("author_note_policy", {})
        sep_regexes: list[re.Pattern[str]] = []
        for idx, pat in enumerate(an_policy.get("separator_patterns", [])):
            try:
                sep_regexes.append(re.compile(pat))
            except re.error as exc:
                raise cm.NWUError(
                    cm.EXIT_USAGE,
                    "INVALID_AUTHOR_NOTE_REGEX",
                    f"Invalid author_note_policy.separator_patterns[{idx}]: {exc}",
                ) from exc

        # Resolve target output formats (w5-zip always emits canonical TXT/Hako; w5-export always keeps FULL_Reader.txt + optional companion)
        export_prof = profile.get("export_profile") or {}
        if require_zip:
            publish_format = "hako_txt"
            reader_format = "txt"
        else:
            req_pub_fmt = getattr(args, "publish_format", None)
            if req_pub_fmt is None:
                publish_format = str(export_prof.get("publish_format", "hako_txt"))
            else:
                publish_format = str(req_pub_fmt)
            req_rdr_fmt = getattr(args, "reader_format", None)
            reader_format = str(req_rdr_fmt or export_prof.get("full_reader_format", "txt"))

        # Resolve inline note mode & validate all requested chapters fail-closed before rendering
        note_mode = str(getattr(args, "note_mode", None) or "keep").strip() or "keep"
        if note_mode not in {"keep", "endnotes", "strip"}:
            raise cm.NWUError(cm.EXIT_USAGE, "INVALID_NOTE_MODE", f"--note-mode must be keep|endnotes|strip, got {note_mode!r}")

        # Always emit verified canonical FULL_Reader.txt; optionally emit companion .md/.epub alongside
        full_member_name = f"{novel_id}_{batch_id}_FULL_Reader.txt"
        full_out_bytes = full_reader_bytes
        full_out_sha = full_reader_sha

        companion_member_name: str | None = None
        companion_bytes: bytes | None = None
        companion_sha: str | None = None
        if not require_zip and not publish_only and reader_format in {"markdown", "epub"}:
            full_payloads = ([(0, preamble)] if preamble.strip() else []) + [
                (sl.chapter_num, sl.raw_bytes) for sl in included_full_slices
            ]
            if reader_format == "markdown":
                companion_member_name = f"{novel_id}_{batch_id}_FULL_Reader.md"
                if note_mode != "keep":
                    full_md_payloads: list[tuple[int, bytes]] = []
                    for c_num, raw_b in full_payloads:
                        try:
                            r_txt, _ = inline_notes.render_notes_for_text(raw_b.decode("utf-8", errors="strict"), mode=note_mode)
                        except inline_notes.InlineNoteError as exc:
                            raise cm.NWUError(cm.EXIT_GATE_BLOCKED, exc.code, exc.message) from exc
                        full_md_payloads.append((c_num, r_txt.encode("utf-8")))
                    companion_bytes = _render_markdown_bytes(full_md_payloads)
                else:
                    companion_bytes = _render_markdown_bytes(full_payloads)
            else:
                companion_member_name = f"{novel_id}_{batch_id}_FULL_Reader.epub"
                try:
                    companion_bytes = _build_epub_bytes(
                        f"{profile.get('display_title') or novel_id} ({batch_id} FULL)",
                        novel_id,
                        full_payloads,
                        note_mode=note_mode,
                    )
                except inline_notes.InlineNoteError as exc:
                    raise cm.NWUError(cm.EXIT_GATE_BLOCKED, exc.code, exc.message) from exc
            companion_sha = cm.sha256_bytes(companion_bytes)

        # Assemble Publish output in requested format (single file or split into N-chapter parts)
        raw_split_n = getattr(args, "hako_split_chapters", None)
        split_n: int | None = None
        if raw_split_n is not None:
            if not cm.is_strict_int(raw_split_n) or raw_split_n < 1:
                raise cm.NWUError(cm.EXIT_USAGE, "INVALID_HAKO_SPLIT", f"--hako-split-chapters must be an integer >= 1, got {raw_split_n!r}")
            split_n = raw_split_n

        hako_item_map: dict[int, bytes] = {}
        plain_item_map: dict[int, bytes] = {}
        raw_note_chapters: list[dict[str, Any]] = []
        author_notes_stripped_chapters: list[int] = []
        for ch in requested_hako_chapters:
            if publish_format == "hako_txt":
                chunk, stripped = _format_hako_chapter(by_ch[ch], profile, sep_regexes)
                raw_txt = chunk.decode("utf-8", errors="strict")
                heading_line = raw_txt.splitlines()[0] if raw_txt.splitlines() else f"Chương {ch}"
                try:
                    raw_note_chapters.append(
                        inline_notes.extract_chapter_note_manifest(ch, heading_line, raw_txt, max_note_chars=None)
                    )
                    rendered_txt, _ = inline_notes.render_notes_for_text(raw_txt, mode=note_mode)
                except inline_notes.InlineNoteError as exc:
                    raise cm.NWUError(cm.EXIT_GATE_BLOCKED, exc.code, exc.message) from exc
                hako_item_map[ch] = rendered_txt.encode("utf-8")
            else:
                chunk, stripped = _format_publish_chapter_plain(by_ch[ch], profile, sep_regexes)
                raw_txt = chunk.decode("utf-8", errors="strict")
                heading_line = raw_txt.splitlines()[0] if raw_txt.splitlines() else f"Chương {ch}"
                try:
                    raw_note_chapters.append(
                        inline_notes.extract_chapter_note_manifest(ch, heading_line, raw_txt, max_note_chars=None)
                    )
                    rendered_txt, _ = inline_notes.render_notes_for_text(
                        raw_txt,
                        mode=("keep" if publish_format == "epub" else note_mode),
                    )
                except inline_notes.InlineNoteError as exc:
                    raise cm.NWUError(cm.EXIT_GATE_BLOCKED, exc.code, exc.message) from exc
                rendered_bytes = rendered_txt.encode("utf-8")
                hako_item_map[ch] = rendered_bytes
                plain_item_map[ch] = rendered_bytes
            if stripped:
                author_notes_stripped_chapters.append(ch)

        total_inline_notes = sum(item["note_count"] for item in raw_note_chapters)
        export_manifest_doc: dict[str, Any] = {
            "schema_version": 1,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "edition_id": edition_id,
            "publish_format": publish_format,
            "note_mode": note_mode,
            "total_notes": total_inline_notes,
            "chapters": raw_note_chapters,
        }

        def _render_publish_part(part_chs: list[int], part_canon: str) -> tuple[str, bytes]:
            part_chunks = [hako_item_map[c] for c in part_chs]
            part_plain = [(c, plain_item_map[c]) for c in part_chs if c in plain_item_map]
            if publish_format == "plain_txt":
                return f"{novel_id}_{batch_id}_Plain_{part_canon}.txt", b"".join(part_chunks)
            if publish_format == "markdown":
                return f"{novel_id}_{batch_id}_Publish_{part_canon}.md", _render_markdown_bytes(part_plain)
            if publish_format == "epub":
                return f"{novel_id}_{batch_id}_Publish_{part_canon}.epub", _build_epub_bytes(
                    f"{profile.get('display_title') or novel_id} ({part_canon})",
                    novel_id,
                    part_plain,
                    note_mode=note_mode,
                )
            return f"{novel_id}_{batch_id}_Hako_{part_canon}.txt", b"".join(part_chunks)

        hako_parts_data: list[tuple[str, bytes, str, list[int], str]] = []
        if publish_format == "custom":
            tpl_rel = getattr(args, "custom_template", None) or export_prof.get("custom_template_path")
            if not tpl_rel:
                raise cm.NWUError(
                    cm.EXIT_USAGE,
                    "CUSTOM_TEMPLATE_REQUIRED",
                    "publish_format='custom' requires --custom-template or export_profile.custom_template_path (silent fallback removed).",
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
            rendered_custom: list[tuple[int, str]] = []
            for ch in requested_hako_chapters:
                ch_txt = plain_item_map[ch].decode("utf-8", errors="strict")
                ch_lines = ch_txt.splitlines()
                heading_l = ch_lines[0] if ch_lines else f"Chương {ch}"
                sub_t = _extract_vi_subtitle(heading_l)
                h_line = (
                    _safe_format_export_template(hdr_tpl, {"chapter": ch, "title": sub_t}, frozenset({"chapter", "title"}), label="chapter_header_template")
                    if sub_t
                    else _safe_format_export_template(hdr_no_t, {"chapter": ch, "title": ""}, frozenset({"chapter", "title"}), label="chapter_header_no_title_template")
                )
                body_ls = [sb_repl if _SCENE_BREAK_EXPORT_RE.match(ln) else ln.strip() for ln in ch_lines[1:] if ln.strip()]
                rendered_custom.append((ch, h_line + p_sep + p_sep.join(body_ls) + "\n"))
            seen_names: set[str] = {full_member_name.casefold(), "export_receipt.json", "export_manifest.json", receipt_path.name.casefold()}
            if companion_member_name:
                seen_names.add(companion_member_name.casefold())
            if c_split == "per_chapter":
                fn_tpl = str(tpl.get("chapter_filename_template", f"Chapter_{{chapter:04d}}{ext}"))
                if "{chapter" not in fn_tpl:
                    raise cm.NWUError(cm.EXIT_USAGE, "INVALID_TEMPLATE_FILENAME", "per_chapter chapter_filename_template must include {chapter}")
                for ch, content in rendered_custom:
                    raw_fn = _safe_format_export_template(fn_tpl, {"chapter": ch}, frozenset({"chapter"}), label="chapter_filename_template")
                    fn = Path(raw_fn).name
                    if not fn or fn != raw_fn or ".." in fn or fn.casefold() in seen_names:
                        raise cm.NWUError(cm.EXIT_CONFLICT, "EXPORT_FILENAME_COLLISION", f"Unsafe or colliding filename {raw_fn!r}")
                    seen_names.add(fn.casefold())
                    pb = content.encode("utf-8")
                    hako_parts_data.append((fn, pb, cm.sha256_bytes(pb), [ch], f"C{ch}"))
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
                    pb = "\n\n".join(x[1] for x in grp).encode("utf-8")
                    hako_parts_data.append((fn, pb, cm.sha256_bytes(pb), [x[0] for x in grp], f"C{gs}_{ge}"))
                split_n = raw_cn
            else:
                fn = f"{novel_id}_{batch_id}_Custom_{hako_canonical}{ext}"
                pb = "\n\n".join(x[1] for x in rendered_custom).encode("utf-8")
                hako_parts_data.append((fn, pb, cm.sha256_bytes(pb), list(requested_hako_chapters), hako_canonical))
        elif split_n is None:
            pm_name, pm_bytes = _render_publish_part(requested_hako_chapters, hako_canonical)
            hako_parts_data.append((pm_name, pm_bytes, cm.sha256_bytes(pm_bytes), list(requested_hako_chapters), hako_canonical))
        else:
            for idx_s in range(0, len(requested_hako_chapters), split_n):
                part_chs = requested_hako_chapters[idx_s : idx_s + split_n]
                is_contig = part_chs == list(range(part_chs[0], part_chs[-1] + 1))
                part_canon = (
                    f"C{part_chs[0]}"
                    if len(part_chs) == 1
                    else (f"C{part_chs[0]}_{part_chs[-1]}" if is_contig else f"C{part_chs[0]}_to_C{part_chs[-1]}_n{len(part_chs)}")
                )
                pm_name, pm_bytes = _render_publish_part(part_chs, part_canon)
                hako_parts_data.append((pm_name, pm_bytes, cm.sha256_bytes(pm_bytes), part_chs, part_canon))

        hako_member_name, hako_bytes, hako_sha, _, _ = hako_parts_data[0]
        hako_parts_receipt: list[dict[str, Any]] | None = (
            [
                {
                    "member": pm,
                    "sha256": psha,
                    "bytes": len(pb),
                    "chapters": pchs,
                    "range_canonical": pcan,
                }
                for pm, pb, psha, pchs, pcan in hako_parts_data
            ]
            if split_n is not None
            else None
        )
        expected_members = (
            [pm for pm, _, _, _, _ in hako_parts_data]
            if publish_only
            else [full_member_name, *[pm for pm, _, _, _, _ in hako_parts_data]]
        )

        # Pre-validate out_dir_path inside lock before building or staging any artifacts
        if out_dir_path is not None:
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
                _assert_not_frozen_export_target(exports_dir, out_dir_path, None)
                if any(out_dir_path.iterdir()):
                    raise cm.NWUError(
                        cm.EXIT_CONFLICT,
                        "EXPORT_DIR_NOT_EMPTY",
                        f"Export output directory must be empty or non-existent: {out_dir_path}",
                    )

        # Build optional ZIP payload in memory first; stage & write to disk AFTER/WITH loose staging
        zip_bytes: bytes | None = None
        out_zip_sha: str | None = None
        if out_zip_path is not None:
            exports_dir.mkdir(parents=True, exist_ok=True)
            out_zip_path.parent.mkdir(parents=True, exist_ok=True)
            cm.assert_no_junction_escape(out_zip_path.parent, exports_dir)
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
                if not publish_only:
                    zf.writestr(full_member_name, full_out_bytes)
                for pm, pb, _, _, _ in hako_parts_data:
                    zf.writestr(pm, pb)
            zip_bytes = zip_buf.getvalue()
            out_zip_sha = cm.sha256_bytes(zip_bytes)

        # WP-4: Non-blocking pre-export explicit profanity advisory scan (active consumer in W5_CORRECTION_EXPORT.md)
        # Scans exact cleaned publish title + body (post author-note stripping); malformed policy degrades gracefully.
        prof_pol_exp = cm.resolve_profanity_policy(profile)
        exp_prof_samples: list[dict[str, Any]] = []
        exp_prof_chs: set[int] = set()
        exp_prof_total = 0
        prof_advisory_err: str | None = None
        try:
            if prof_pol_exp.get("enabled", True):
                for rch_e in requested_hako_chapters:
                    cleaned_pub_bytes = hako_item_map.get(rch_e)
                    if cleaned_pub_bytes is None:
                        continue
                    cleaned_pub_txt = cleaned_pub_bytes.decode("utf-8", errors="replace")
                    for ph in cm.scan_explicit_profanity(cleaned_pub_txt, prof_pol_exp):
                        exp_prof_total += 1
                        exp_prof_chs.add(rch_e)
                        if len(exp_prof_samples) < 20:
                            exp_prof_samples.append({
                                "chapter": rch_e,
                                "term": ph["term"],
                                "matched_text": ph["matched_text"],
                                "matcher_mode": ph["matcher_mode"],
                                **({"is_polysemy": True} if ph.get("is_polysemy") else {}),
                            })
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
            "main_consumer_action": (
                "Handle or explicitly disclose explicit_profanity_hits to user per W5_CORRECTION_EXPORT.md before delivering publish files."
                if exp_prof_total > 0
                else "none"
            ),
        }

        qa_mode_eff = str(bs_doc.get("qa_mode") or "full_mode")
        review_scope_eff = str(bs_doc.get("review_scope") or "all")
        is_spot_checked_exp = bool(a51_exp.get("spot_checked")) or bool(bs_doc.get("spot_checked")) or (qa_mode_eff == "light_mode" and review_scope_eff == "flagged_only")
        independent_qa_exp = False if qa_mode_eff == "light_mode" else bool(bs_doc.get("independent_qa_enabled", True))
        # Astra P1-8: Trust exact verification_level verified by live A51 on current Reader SHA (never inflate from toggle alone)
        a51_vl = str(a51_exp.get("verification_level") or "").strip()
        if a51_vl in {"SPOT_CHECKED", "FULL_SEMANTIC_MAIN_ONLY", "INDEPENDENT_VERIFIED"}:
            verification_level_exp = a51_vl
        elif is_spot_checked_exp:
            verification_level_exp = "SPOT_CHECKED"
        else:
            verification_level_exp = "FULL_SEMANTIC_MAIN_ONLY"
        op_name = "export.w5-zip" if require_zip else "export.w5-export"
        receipt_doc: dict[str, Any] = {
            "schema_version": 1,
            "operation": op_name,
            "created_at": cm.utc_now_iso(),
            "novel_id": novel_id,
            "batch_id": batch_id,
            "edition_id": edition_id,
            "qa_mode": qa_mode_eff,
            "review_scope": review_scope_eff,
            "independent_qa_enabled": independent_qa_exp,
            "independent_verified": (verification_level_exp == "INDEPENDENT_VERIFIED"),
            "adjudicated_subjective_exception": bool(
                a51_exp.get("adjudicated_subjective_exception") or bs_doc.get("adjudicated_subjective_exception", False)
            ),
            "verification_level": verification_level_exp,
            "explicit_profanity_hits": explicit_profanity_hits_doc,
            "spot_checked": is_spot_checked_exp,
            "audited_chapters": list(bs_doc.get("audited_chapters") or []),
            "reader_current_sha": reader_current_sha,
            "source_reader_relpath": f"batches/{batch_id}/Reader_CURRENT.txt",
            "publish_only": publish_only,
            "export_scope": export_scope,
            "unrelated_batch_warnings": unrelated_batch_warnings,
            "full_reader_omitted": publish_only,
            "reader_format": reader_format,
            "publish_format": publish_format,
            "note_mode": note_mode,
            "total_inline_notes": total_inline_notes,
            "full_reader_member": None if publish_only else full_member_name,
            "full_reader_sha256": None if publish_only else full_out_sha,
            "full_reader_txt_sha256": full_reader_sha,
            "full_reader_chapters": full_reader_chapters,
            "omitted_hold_chapters": sorted(omitted_hold_set),
            "omitted_excluded_chapters": sorted(omitted_excluded_set),
            "hako_member": hako_member_name,
            "hako_sha256": hako_sha,
            "hako_range_canonical": hako_canonical,
            "hako_chapters": requested_hako_chapters,
            "hako_prefix_applied": str(profile.get("reader_prefix_rule", {}).get("hako_prefix", "")) if publish_format == "hako_txt" else "",
            "author_note_strip_for_hako": bool(an_policy.get("strip_for_hako", False)),
            "author_notes_stripped_chapters": author_notes_stripped_chapters,
            "posted_chapters_verified": posted_chapters_verified,
            "posted_chapters_in_hako": posted_in_hako,
            "ceo_override_posted": ceo_override_flag,
            "ceo_override_reason": override_reason or None,
        }
        if maintenance_tier:
            receipt_doc["maintenance_tier"] = maintenance_tier
        if frozen_prior_info is not None:
            receipt_doc["frozen_prior_exports"] = {
                "frozen_dirs_count": frozen_prior_info["frozen_dirs_count"],
                "frozen_zips_count": frozen_prior_info["frozen_zips_count"],
                "manifest_path": frozen_prior_info["manifest_path"],
            }

        if split_n is not None and hako_parts_receipt is not None:
            receipt_doc["hako_split_chapters"] = split_n
            receipt_doc["hako_parts"] = hako_parts_receipt

        staged_pay_items: list[tuple[str, bytes, str]] = (
            [(pm, pb, psha) for pm, pb, psha, _, _ in hako_parts_data]
            if publish_only
            else [
                (full_member_name, full_out_bytes, full_out_sha),
                *[(pm, pb, psha) for pm, pb, psha, _, _ in hako_parts_data],
            ]
        )
        if not publish_only and companion_member_name is not None and companion_bytes is not None and companion_sha is not None:
            staged_pay_items.append((companion_member_name, companion_bytes, companion_sha))

        exported_files: dict[str, dict[str, Any]] = {}
        if out_dir_path is not None:
            exported_files = {}
            if not publish_only:
                exported_files[full_member_name] = {
                    "role": "FULL_Reader",
                    "path": str(out_dir_path / full_member_name),
                    "sha256": full_out_sha,
                    "bytes": len(full_out_bytes),
                }
            for pm, pb, psha, pchs, pcan in hako_parts_data:
                exported_files[pm] = {
                    "role": "Hako",
                    "path": str(out_dir_path / pm),
                    "sha256": psha,
                    "bytes": len(pb),
                    **({"chapters": pchs, "range_canonical": pcan} if split_n is not None else {}),
                }
            if hako_parts_receipt is not None:
                for p_rec in hako_parts_receipt:
                    p_rec["path"] = exported_files[p_rec["member"]]["path"]
            if not publish_only and companion_member_name is not None and companion_bytes is not None and companion_sha is not None:
                comp_path = str(out_dir_path / companion_member_name)
                exported_files[companion_member_name] = {
                    "role": "FULL_Reader_companion",
                    "path": comp_path,
                    "sha256": companion_sha,
                    "bytes": len(companion_bytes),
                }
                receipt_doc["companion_reader_member"] = companion_member_name
                receipt_doc["companion_reader_path"] = comp_path
                receipt_doc["companion_reader_sha256"] = companion_sha

            receipt_doc["out_dir"] = str(out_dir_path)
            receipt_doc["exported_files"] = exported_files
            receipt_doc["full_reader_path"] = None if publish_only else exported_files[full_member_name]["path"]
            receipt_doc["hako_path"] = exported_files[hako_member_name]["path"]
            if split_n is not None:
                receipt_doc["hako_paths"] = [exported_files[pm]["path"] for pm, _, _, _, _ in hako_parts_data]

        if out_zip_path is not None and out_zip_sha is not None:
            receipt_doc["out_zip_name"] = out_zip_path.name
            receipt_doc["out_zip_path"] = str(out_zip_path)
            receipt_doc["out_zip_sha256"] = out_zip_sha
            receipt_doc["zip_crc_verified"] = True
            receipt_doc["zip_members"] = (
                []
                if publish_only
                else [
                    {
                        "name": full_member_name,
                        "role": "FULL_Reader",
                        "sha256": full_out_sha,
                        "bytes": len(full_out_bytes),
                    }
                ]
            ) + [
                {
                    "name": pm,
                    "role": "Hako",
                    "sha256": psha,
                    "bytes": len(pb),
                }
                for pm, pb, psha, _, _ in hako_parts_data
            ]

        def _stage_and_verify_zip(zip_bytes_in: bytes, staged_zip_target: Path) -> str:
            staged_sha = cm.atomic_write_bytes(staged_zip_target, zip_bytes_in, verify_readback=True)
            max_part_bytes = max((len(pb) for _, pb, _, _, _ in hako_parts_data), default=0)
            sum_part_bytes = sum(len(pb) for _, pb, _, _, _ in hako_parts_data)
            max_mem = max(cm.DEFAULT_ZIP_MAX_MEMBER_BYTES, len(full_out_bytes) + 1024, max_part_bytes + 1024)
            max_tot = max(cm.DEFAULT_ZIP_MAX_TOTAL_BYTES, len(full_out_bytes) + sum_part_bytes + 4096)
            try:
                with zipfile.ZipFile(staged_zip_target, mode="r") as zf:
                    infos = zf.infolist()
                    names = [info.filename for info in infos]
                    for info in infos:
                        if info.is_dir() or "/" in info.filename or "\\" in info.filename:
                            raise cm.NWUError(
                                cm.EXIT_IO,
                                "ZIP_SUBFOLDER_FORBIDDEN",
                                f"ZIP member must be flat at root (0 subfolders): {info.filename!r}",
                            )
                    if len(names) != len(expected_members) or set(names) != set(expected_members):
                        raise cm.NWUError(
                            cm.EXIT_IO,
                            "ZIP_MEMBER_MISMATCH",
                            f"Expected exact {len(expected_members)} flat members {expected_members}, got {names}",
                        )
                    z_budget = {"total_bytes": 0}
                    z_data_map: dict[str, bytes] = {}
                    for info in infos:
                        try:
                            z_data_map[info.filename] = cm.safe_zip_read(
                                zf,
                                info,
                                max_member_bytes=max_mem,
                                max_total_bytes=max_tot,
                                budget_state=z_budget,
                                exit_code=cm.EXIT_IO,
                            )
                        except zipfile.BadZipFile as exc:
                            raise cm.NWUError(
                                cm.EXIT_IO,
                                "ZIP_CRC_ERROR",
                                f"ZIP CRC verification failed on member: {info.filename}",
                            ) from exc
                    if not publish_only and cm.sha256_bytes(z_data_map[full_member_name]) != full_out_sha:
                        raise cm.NWUError(cm.EXIT_IO, "ZIP_FULL_READER_SHA_MISMATCH", "FULL Reader member SHA mismatch")
                    for pm, _pb, psha, _, _ in hako_parts_data:
                        if cm.sha256_bytes(z_data_map[pm]) != psha:
                            raise cm.NWUError(cm.EXIT_IO, "ZIP_HAKO_SHA_MISMATCH", f"Hako member SHA mismatch on {pm}")
            except zipfile.BadZipFile as exc:
                raise cm.NWUError(cm.EXIT_IO, "BAD_ZIP_FILE", f"Written ZIP is corrupt: {exc}") from exc
            return staged_sha

        staged_zip: Path | None = None
        if out_zip_path is not None:
            staged_zip = out_zip_path.parent / f".{out_zip_path.name}.stage.{os.getpid()}.{uuid.uuid4().hex[:8]}"

        if out_dir_path is not None:
            stage_dir = exports_dir / f".stage_{out_dir_path.name}_{os.getpid()}_{uuid.uuid4().hex[:8]}"
            stage_dir.mkdir(parents=True, exist_ok=False)
            replaced_out_dir = False
            replaced_out_zip = False
            try:
                for fname, fbytes, fsha in staged_pay_items:
                    staged_target = cm.check_output_path(
                        stage_dir / fname,
                        stage_dir,
                        workspace,
                        novel_id=novel_id,
                        input_paths=input_paths,
                    )
                    written_sha = cm.atomic_write_bytes(staged_target, fbytes, verify_readback=True)
                    if written_sha != fsha:
                        raise cm.NWUError(
                            cm.EXIT_IO,
                            "READBACK_SHA_MISMATCH",
                            f"Readback SHA mismatch for {staged_target}: expected {fsha}, got {written_sha}",
                        )
                staged_manifest = cm.check_output_path(
                    stage_dir / "export_manifest.json",
                    stage_dir,
                    workspace,
                    novel_id=novel_id,
                    input_paths=input_paths,
                )
                staged_manifest_sha = cm.atomic_write_json(staged_manifest, export_manifest_doc)
                manifest_out_path = str(out_dir_path / "export_manifest.json")
                receipt_doc["export_manifest_path"] = manifest_out_path
                receipt_doc["export_manifest_sha256"] = staged_manifest_sha
                exported_files["export_manifest.json"] = {
                    "role": "export_manifest",
                    "path": manifest_out_path,
                    "sha256": staged_manifest_sha,
                    "bytes": staged_manifest.stat().st_size,
                }
                staged_receipt = cm.check_output_path(
                    stage_dir / receipt_path.name,
                    stage_dir,
                    workspace,
                    novel_id=novel_id,
                    input_paths=input_paths,
                )
                staged_receipt_sha = cm.atomic_write_json(staged_receipt, receipt_doc)
                if staged_zip is not None and zip_bytes is not None:
                    out_zip_sha = _stage_and_verify_zip(zip_bytes, staged_zip)

                if out_dir_path.exists():
                    out_dir_path.rmdir()
                cm.atomic_replace(stage_dir, out_dir_path)
                replaced_out_dir = True
                cm._fsync_dir(out_dir_path.parent)
                cm.assert_no_junction_escape(out_dir_path, exports_dir)
                if staged_zip is not None and out_zip_path is not None:
                    cm.atomic_replace(staged_zip, out_zip_path)
                    replaced_out_zip = True
                    cm._fsync_dir(out_zip_path.parent)
                    if cm.sha256_file(out_zip_path) != out_zip_sha:
                        raise cm.NWUError(
                            cm.EXIT_IO,
                            "READBACK_SHA_MISMATCH",
                            f"Readback SHA mismatch for {out_zip_path}",
                        )
                for fname, _fb, fsha in staged_pay_items:
                    if cm.sha256_file(out_dir_path / fname) != fsha:
                        raise cm.NWUError(
                            cm.EXIT_IO,
                            "READBACK_SHA_MISMATCH",
                            f"Readback SHA mismatch for {out_dir_path / fname}",
                        )
                receipt_sha = cm.sha256_file(receipt_path)
                if receipt_sha != staged_receipt_sha:
                    raise cm.NWUError(
                        cm.EXIT_IO,
                        "READBACK_SHA_MISMATCH",
                        f"Readback SHA mismatch for {receipt_path}",
                    )
            except Exception:
                if replaced_out_zip and out_zip_path is not None:
                    with contextlib.suppress(OSError):
                        out_zip_path.unlink()
                    with contextlib.suppress(Exception):
                        cm._fsync_dir(out_zip_path.parent)
                if replaced_out_dir and out_dir_path.exists():
                    shutil.rmtree(out_dir_path, ignore_errors=True)
                    with contextlib.suppress(Exception):
                        cm._fsync_dir(out_dir_path.parent)
                shutil.rmtree(stage_dir, ignore_errors=True)
                if staged_zip is not None:
                    with contextlib.suppress(OSError):
                        staged_zip.unlink()
                raise
        else:
            try:
                if staged_zip is not None and zip_bytes is not None and out_zip_path is not None:
                    out_zip_sha = _stage_and_verify_zip(zip_bytes, staged_zip)
                    cm.atomic_replace(staged_zip, out_zip_path)
                    cm._fsync_dir(out_zip_path.parent)
                receipt_sha = cm.atomic_write_json(receipt_path, receipt_doc)
            except Exception:
                if staged_zip is not None:
                    with contextlib.suppress(OSError):
                        staged_zip.unlink()
                raise

        result: dict[str, Any] = {
            "status": "OK",
            "operation": op_name,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "edition_id": edition_id,
            "verification_level": verification_level_exp,
            "independent_qa_enabled": independent_qa_exp,
            "independent_verified": (verification_level_exp == "INDEPENDENT_VERIFIED"),
            "adjudicated_subjective_exception": bool(
                a51_exp.get("adjudicated_subjective_exception") or bs_doc.get("adjudicated_subjective_exception", False)
            ),
            "explicit_profanity_hits": explicit_profanity_hits_doc,
            "qa_mode": qa_mode_eff,
            "review_scope": review_scope_eff,
            "reader_current_sha": reader_current_sha,
            "publish_only": publish_only,
            "export_scope": export_scope,
            "unrelated_batch_warnings": unrelated_batch_warnings,
            "full_reader_omitted": publish_only,
            "reader_format": reader_format,
            "publish_format": publish_format,
            "note_mode": note_mode,
            "total_inline_notes": total_inline_notes,
            "export_manifest_path": receipt_doc.get("export_manifest_path"),
            "export_manifest_sha256": receipt_doc.get("export_manifest_sha256"),
            "receipt_path": str(receipt_path),
            "receipt_sha256": receipt_sha,
            "full_reader_chapters": full_reader_chapters,
            "hako_chapters": requested_hako_chapters,
            "omitted_hold_chapters": sorted(omitted_hold_set),
            "omitted_excluded_chapters": sorted(omitted_excluded_set),
            "posted_chapters_verified": posted_chapters_verified,
            "posted_chapters_in_hako": posted_in_hako,
            "author_notes_stripped_chapters": author_notes_stripped_chapters,
            "recovered_intents": recovered,
        }
        if maintenance_tier:
            result["maintenance_tier"] = maintenance_tier
        if frozen_prior_info is not None:
            result["frozen_prior_exports"] = frozen_prior_info
        if out_dir_path is not None:
            result["out_dir"] = str(out_dir_path)
            result["exported_files"] = exported_files
            result["full_reader_path"] = None if publish_only else exported_files[full_member_name]["path"]
            result["hako_path"] = exported_files[hako_member_name]["path"]
            if split_n is not None and hako_parts_receipt is not None:
                result["hako_split_chapters"] = split_n
                result["hako_parts"] = hako_parts_receipt
                result["hako_paths"] = [exported_files[pm]["path"] for pm, _, _, _, _ in hako_parts_data]
            if not publish_only and companion_member_name is not None:
                result["companion_reader_path"] = exported_files[companion_member_name]["path"]
                result["companion_reader_sha256"] = companion_sha
        if out_zip_path is not None and out_zip_sha is not None:
            result["out_zip"] = str(out_zip_path)
            result["out_zip_sha256"] = out_zip_sha
            result["zip_members"] = expected_members
        return result


def cmd_w5_zip(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    return _execute_w5_export(workspace, args, require_zip=True)


def cmd_w5_export(workspace: Path, args: argparse.Namespace) -> dict[str, Any]:
    return _execute_w5_export(workspace, args, require_zip=False)


# ---------------------------------------------------------------------------
# CLI Argument Parser & Entrypoint
# ---------------------------------------------------------------------------

def build_parser() -> cm.NWUArgumentParser:
    p = cm.NWUArgumentParser(prog="export.py", description="NWU W5 Direct-File & Optional ZIP Export + POSTED Byte Guard Helper")
    cm.add_global_flags(p)
    sub = p.add_subparsers(dest="subcommand", required=True)

    sp_dir = sub.add_parser("w5-export")
    cm.add_global_flags(sp_dir, suppress_defaults=True)
    sp_dir.add_argument("--novel", required=True)
    sp_dir.add_argument("--batch", required=True)
    sp_dir.add_argument("--hako-range", default=None)
    sp_dir.add_argument("--chapters", default=None, help="Discrete/mixed chapter selection e.g. 102,107,144")
    sp_dir.add_argument("--publish-only", action="store_true", help="Omit FULL_Reader copy (records canonical Reader_CURRENT.txt SHA in receipt)")
    sp_dir.add_argument("--hako-split-chapters", type=int, default=None)
    sp_dir.add_argument("--out-dir", required=True)
    sp_dir.add_argument("--out-zip", default=None)
    sp_dir.add_argument("--publish-format", choices=["hako_txt", "plain_txt", "markdown", "epub", "custom"], default=None)
    sp_dir.add_argument("--custom-template", default=None)
    sp_dir.add_argument("--reader-format", choices=["txt", "markdown", "epub"], default=None)
    sp_dir.add_argument("--note-mode", choices=["keep", "endnotes", "strip"], default="keep", help="How to render [[note: ...]] in publish outputs (default: keep)")
    sp_dir.add_argument("--maintenance-tier", choices=["micro_fix", "batch_patch", "canon_revision"], default=None)
    sp_dir.add_argument("--ceo-override", action="store_true", help="Unified owner override to re-export or update POSTED chapters (requires --reason)")
    sp_dir.add_argument("--ceo-override-posted", action="store_true")
    sp_dir.add_argument("--reason", default=None, help="Explicit CEO/user errata reason (required with --ceo-override)")

    sp = sub.add_parser("w5-zip")
    cm.add_global_flags(sp, suppress_defaults=True)
    sp.add_argument("--novel", required=True)
    sp.add_argument("--batch", required=True)
    sp.add_argument("--hako-range", default=None)
    sp.add_argument("--chapters", default=None, help="Discrete/mixed chapter selection e.g. 102,107,144")
    sp.add_argument("--publish-only", action="store_true", help="Omit FULL_Reader copy inside ZIP")
    sp.add_argument("--hako-split-chapters", type=int, default=None)
    sp.add_argument("--out-zip", required=True)
    sp.add_argument("--note-mode", choices=["keep", "endnotes", "strip"], default="keep", help="How to render [[note: ...]] in publish outputs (default: keep)")
    sp.add_argument("--maintenance-tier", choices=["micro_fix", "batch_patch", "canon_revision"], default=None)
    sp.add_argument("--ceo-override", action="store_true", help="Unified owner override to re-export or update POSTED chapters (requires --reason)")
    sp.add_argument("--ceo-override-posted", action="store_true")
    sp.add_argument("--reason", default=None, help="Explicit CEO/user errata reason (required with --ceo-override)")

    sp_frz = sub.add_parser("freeze-exports")
    cm.add_global_flags(sp_frz, suppress_defaults=True)
    sp_frz.add_argument("--novel", required=True)
    sp_frz.add_argument("--batch", required=True)
    sp_frz.add_argument("--reason", default="level3_canon_arc_revision")

    return p


def _dispatch(argv: list[str]) -> tuple[dict[str, Any], bool]:
    parser = build_parser()
    args = parser.parse_args(argv)
    workspace = cm.resolve_workspace_root(args.workspace)
    as_json = bool(getattr(args, "json", False))

    handlers = {
        "w5-export": cmd_w5_export,
        "w5-zip": cmd_w5_zip,
        "freeze-exports": cmd_freeze_exports,
    }
    with cm.helper_system_lease(workspace, f"export.{args.subcommand}"):
        return handlers[args.subcommand](workspace, args), as_json


def main(argv: list[str] | None = None) -> int:
    return cm.run_cli_main(_dispatch, argv)


if __name__ == "__main__":
    sys.exit(main())
