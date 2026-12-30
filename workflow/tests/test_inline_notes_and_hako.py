"""Offline self-falsification tests for Universal Inline Notes, Hako Publisher (NWU)."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from unittest import mock

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from workflow.helpers import _common as cm  # noqa: E402
from workflow.helpers import export as exp_mod  # noqa: E402
from workflow.helpers import inline_notes  # noqa: E402
from workflow.publishers import hako as hako_pub  # noqa: E402


SAMPLE_TOC_HTML = """
<html><body>
  <span class="series-name"><a href="/truyen/999-test-series">Học Viện Phép Thuật</a></span>
  <div class="info-item"><span class="info-name">Tác giả:</span><span class="info-value"><a href="/tac-gia/1">Tester</a></span></div>
  <section class="volume-list">
    <span class="sect-title">Tập 1: Khởi Đầu</span>
    <a href="/truyen/999-test-series/t101-tap-1"></a>
    <ul class="list-chapters">
      <li class="chapter-name"><a href="/truyen/999-test-series/c5001-chuong-1">Chương 1: Khởi đầu</a></li>
      <li class="chapter-name"><a href="/truyen/999-test-series/c5002-chuong-2">Chương 2: Gặp gỡ</a></li>
    </ul>
  </section>
</body></html>
"""

class TestInlineNotesAndHakoNWU(unittest.TestCase):
    def test_contents(self):
        toc = hako_pub._Contents("https://docln.sbs")
        toc.feed(SAMPLE_TOC_HTML)
        self.assertTrue(toc.rows)

    def test_no_silent_loss_in_editor(self):
        site = "https://docln.sbs"
        action = "/action/chapter/update"
        for content in ("<p>hello<img src='x'></p>", "&lt;p&gt;hello&lt;img src='x'&gt;&lt;/p&gt;"):
            form = hako_pub._HakoForm(f'<form action="{action}" method="post"><textarea name="content">{content}</textarea></form>', site, action)
            self.assertEqual(form.one("content"), "<p>hello<img src='x'></p>")

    def test_batch_wire_format(self):
        with self.assertRaises(hako_pub.HakoPublishError):
            hako_pub.batch_txt([])
        for n in (1, 2, 20):
            payload = hako_pub.batch_txt([(str(i), "Việt\r\nNam") for i in range(n)])
            self.assertEqual(payload.count(b"*** "), n)
            self.assertIn("Việt\nNam".encode(), payload)
        for rows in ([("X", "a"), ("X", "b")], [("Y", "*** z")], [("Y", "\ufeffbody")],
                     [(str(i), "x") for i in range(21)], [("A", "x"*5000000)]):
            with self.assertRaises(hako_pub.HakoPublishError):
                hako_pub.batch_txt(rows)

    def test_retry_after_stops_without_replay(self):
        from types import SimpleNamespace
        for value in ("30", "Fri, 21 Dec 2029 07:28:00 GMT", "unspecified"):
            with self.assertRaises(hako_pub.HakoPublishError) as stopped:
                hako_pub._checked_response(SimpleNamespace(status=429, headers={"retry-after": value}))
            self.assertEqual(stopped.exception.code, "HAKO_RATE_LIMIT")
            self.assertIn("unknown" if value == "unspecified" else "+00:00", str(stopped.exception))

    def test_profile_path_and_egress_shim_removed(self):
        from workflow.helpers import integrity
        import tempfile
        # Retired self-certified egress receipt helpers must not exist as shims
        self.assertFalse(hasattr(integrity, "verify_egress_consent_for_files"))
        self.assertFalse(hasattr(hako_pub, "check_hako_egress_consent"))
        with tempfile.TemporaryDirectory() as temp:
            ws = Path(temp).resolve()
            # Browser profile path inside synced workspace is forbidden
            (ws / "user_config").mkdir(exist_ok=True)
            (ws / "user_config" / "hako_config.json").write_text(
                json.dumps({"browser_profile_dir": str(ws / "profile_in_ws")}),
                encoding="utf-8",
            )
            with self.assertRaises(hako_pub.HakoPublishError) as prof_ctx:
                hako_pub.load_hako_config(ws)
            self.assertEqual(prof_ctx.exception.code, "HAKO_PROFILE_INSIDE_WORKSPACE_FORBIDDEN")

    def test_inline_note_parser_nested_optional_cap_and_radar_nuance(self) -> None:
        # Nested (...) and [...] plus escaped \]
        sample = (
            "Đoạn mở đầu[[note: Giải nghĩa (có ngoặc tròn [và ngoặc vuông] cùng \\] thoát) rất rõ]]. "
            "Tiếp theo[[note: " + ("a" * 560) + "]]."
        )
        # Default max_note_chars=None must NOT enforce a hardcoded 500-char global limit
        spans = inline_notes.validate_inline_notes(sample, max_note_chars=None)
        self.assertEqual(len(spans), 2)
        self.assertIn("[và ngoặc vuông]", spans[0].plain_text)
        self.assertEqual(len(spans[1].plain_text), 560)

        # Adapter-configured max_note_chars=500 must fail closed (NEVER silently truncate)
        with self.assertRaises(inline_notes.InlineNoteError) as ctx:
            inline_notes.validate_inline_notes(sample, max_note_chars=500, chapter_id=1)
        self.assertEqual(ctx.exception.code, "INLINE_NOTE_TOO_LONG")

        # Fail closed on unclosed / empty / nested [[note:
        for bad, code in [
            ("Text [[note: chưa đóng", "INLINE_NOTE_UNCLOSED"),
            ("Text [[note:   ]]", "INLINE_NOTE_EMPTY"),
            ("Text [[note: lồng [[note: trong]] ]]", "INLINE_NOTE_NESTED_OPEN"),
        ]:
            with self.assertRaises(inline_notes.InlineNoteError) as bctx:
                inline_notes.parse_inline_notes(bad)
            self.assertEqual(bctx.exception.code, code)

        # Radar nuance: short CJK gloss allowed; predominantly untranslated note caught; prose NEVER masked
        good_gloss = "Văn bản tiếng Việt[[note: Nguyên văn: 魔法 (ma pháp cổ đại)]] sạch sẽ."
        masked_good, errs = inline_notes.mask_inline_notes_for_radar(good_gloss)
        self.assertEqual(errs, [])
        self.assertNotIn("魔", masked_good)

        untranslated_note = "Văn bản tiếng Việt[[note: 这是一段完全没有翻译的中文长注释]] kết thúc."
        masked_bad, errs2 = inline_notes.mask_inline_notes_for_radar(untranslated_note)
        self.assertEqual(errs2, [])
        self.assertIn("这", masked_bad)

        leaked_prose = "Câu truyện còn sót 魔法 ở ngoài[[note: Chú thích chuẩn tiếng Việt]]."
        masked_prose, _ = inline_notes.mask_inline_notes_for_radar(leaked_prose)
        self.assertIn("魔", masked_prose)

    def test_epub3_footnotes_and_text_render_modes(self) -> None:
        ch_text = "Chương 1: Thử nghiệm\n\nCô niệm chú[[note: Thuật ngữ gốc: 魔法 (ma pháp)]].\n"
        txt_keep, sp1 = inline_notes.render_notes_for_text(ch_text, mode="keep")
        self.assertEqual(len(sp1), 1)
        self.assertIn("[[note:", txt_keep)

        txt_end, _ = inline_notes.render_notes_for_text(ch_text, mode="endnotes")
        self.assertIn("[1]", txt_end)
        self.assertIn("Chú thích:", txt_end)

        txt_strip, _ = inline_notes.render_notes_for_text(ch_text, mode="strip")
        self.assertNotIn("[[note:", txt_strip)
        self.assertNotIn("Thuật ngữ gốc", txt_strip)

        epub_bytes = exp_mod._build_epub_bytes(
            "Test Book",
            "test_novel",
            [(1, ch_text.encode("utf-8"))],
            note_mode="keep",
        )
        with zipfile.ZipFile(io.BytesIO(epub_bytes), "r") as zf:
            ch_xml = zf.read("OEBPS/ch_0001.xhtml").decode("utf-8")
            ET.fromstring(ch_xml)  # strict XML parse with xmlns:epub
            self.assertIn('epub:type="noteref"', ch_xml)
            self.assertIn('epub:type="footnote"', ch_xml)
            self.assertIn("Thuật ngữ gốc", ch_xml)

    def test_zero_playwright_and_config_secret_rejection(self) -> None:
        # Zero-Playwright graceful fail-closed + secret rejection
        with mock.patch.object(hako_pub, "check_playwright_available", return_value=False):
            with self.assertRaises(hako_pub.HakoPublishError) as pctx:
                hako_pub.require_playwright_or_fail()
            self.assertEqual(pctx.exception.code, "OPTIONAL_DEPENDENCY_MISSING")
            self.assertEqual(pctx.exception.exit_code, cm.EXIT_USAGE)

        with tempfile.TemporaryDirectory() as td:
            ws = Path(td).resolve()
            (ws / "user_config").mkdir()
            (ws / "user_config" / "hako_config.json").write_text(
                json.dumps({"password": "leak"}),
                encoding="utf-8",
            )
            with self.assertRaises(hako_pub.HakoPublishError) as sctx:
                hako_pub.load_hako_config(ws)
            self.assertEqual(sctx.exception.code, "HAKO_SECRET_IN_CONFIG_FORBIDDEN")

    def test_qa_hardening_regressions(self) -> None:
        import tomllib
        import zipfile

        # 1. pyproject.toml classifiers must parse under [project] (not optional-dependencies)
        pyproj = tomllib.loads((_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertIsInstance(pyproj["project"].get("classifiers"), list)
        self.assertGreater(len(pyproj["project"]["classifiers"]), 0)
        self.assertIn("hako", pyproj["project"].get("optional-dependencies", {}))

        # 2. 60 consecutive Han chars in a note MUST NOT be masked (char count, not regex run count)
        import re as _re
        long_han_note = "Lời dịch[[note: " + ("汉" * 60) + "]] tiếp theo."
        masked, mask_errs = inline_notes.mask_inline_notes_for_radar(
            long_han_note, source_script_re=_re.compile(r"[\u4e00-\u9fff]+")
        )
        self.assertEqual(mask_errs, [])
        self.assertIn("汉" * 60, masked)

        # 3. Multiline [[note: ...]] renders cleanly in EPUB 3 with intact footnote text
        ml_text = "Chương 1: Khởi đầu\n\nCâu văn[[note: Dòng 1\nDòng 2 (nguyên tác)]] kết thúc.\n"
        epub_bytes = exp_mod._build_epub_bytes(
            "Test Multiline",
            "test_multiline",
            [(1, ml_text.encode("utf-8"))],
            note_mode="keep",
        )
        with zipfile.ZipFile(io.BytesIO(epub_bytes), "r") as zf:
            ch_xhtml = zf.read("OEBPS/ch_0001.xhtml").decode("utf-8")
        self.assertIn('epub:type="noteref"', ch_xhtml)
        self.assertIn("Dòng 1 Dòng 2 (nguyên tác)", ch_xhtml)
        self.assertNotIn("[[note:", ch_xhtml)


if __name__ == "__main__":
    unittest.main()
