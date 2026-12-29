"""Offline self-falsification tests for Universal Inline Notes, Hako Crawler Pull & Hako Publisher (NWU)."""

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

from workflow.crawlers import hako as hako_crawl  # noqa: E402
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

SAMPLE_CH1_HTML = """
<html><body>
  <div class="title-top"><h4 class="title-item">Chương 1: Khởi đầu</h4></div>
  <div id="chapter-content">
    <p style="display: none">Chương 1: Khởi đầu (Hidden Trap)</p>
    <p class="d-none d-md-block"><img src="/chapter-banners/ad.png" /></p>
    <p>Cô bước vào đại sảnh<span class="note-reg" data-note-id="note99" id="anchor99"></span><a class="inline-print none" href="#note99">[note]</a> trong ánh đèn.</p>
    <p>Gió đêm khẽ thổi qua hành lang.</p>
  </div>
  <div id="note99" class="note-box"><span class="note-content">Từ gốc: 魔法 (Ma pháp [hệ cổ điển]).</span></div>
</body></html>
"""

SAMPLE_CH2_HTML = """
<html><body>
  <div class="title-top"><h4 class="title-item">Chương 2: Gặp gỡ</h4></div>
  <div id="chapter-content">
    <p style="display: none">Hidden duplicate title</p>
    <p>Hai người nhìn nhau mỉm cười.</p>
  </div>
</body></html>
"""


class TestInlineNotesAndHakoNWU(unittest.TestCase):
    def test_protected_chapter(self):
        with self.assertRaises(hako_crawl.HakoCrawlError) as err:
            hako_crawl.HakoCrawlerAdapter().parse_chapter_html('<div id="chapter-c-protected" data-s="x"><p>decoy</p></div>')
        self.assertEqual(err.exception.code, "HAKO_PROTECTED_CHAPTER")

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

    def test_stop_on_rate_limit_or_auth(self):
        for code in (401, 403, 404, 429, 302, 200):
            with self.subTest(code=code):
                calls = []
                def fetch(url, timeout):
                    calls.append(url)
                    return code, '<form action="/login">' if code == 200 else "blocked"
                with self.assertRaises(hako_crawl.HakoCrawlError):
                    hako_crawl.fetch_html_with_mirror_failover("https://docln.sbs/truyen/1-demo", fetcher=fetch)
                self.assertEqual(len(calls), 1)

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

    def test_hako_crawler_mirrors_sections_ssrf_p2a_dom_resume_rebuild(self) -> None:
        adapter = hako_crawl.HakoCrawlerAdapter()
        # All 3 sections accepted across allowed mirrors
        for sec in ("truyen", "ai-dich", "sang-tac"):
            base, got_sec, sid, norm = adapter.normalize_series_url(f"https://docln.sbs/{sec}/1234-demo")
            self.assertEqual(got_sec, sec)
            self.assertEqual(sid, "1234")
            self.assertEqual(base, "https://docln.sbs")
            self.assertTrue(norm.startswith("https://docln.sbs/"))

        # SSRF host allowlist rejects external hosts
        with self.assertRaises(hako_crawl.HakoCrawlError) as sctx:
            adapter.normalize_series_url("https://evil.example.com/truyen/1234-demo")
        self.assertEqual(sctx.exception.code, "HAKO_HOST_NOT_ALLOWED")

        # P2a verified DOM parsing: hidden <p style="display: none"> skipped, banner stripped, 2-node footnote -> 1 [[note:]]
        parsed = adapter.parse_chapter_html(SAMPLE_CH1_HTML)
        self.assertNotIn("Hidden Trap", parsed["body_text"])
        self.assertNotIn("[note]", parsed["body_text"])
        self.assertEqual(parsed["body_text"].count("[[note:"), 1)
        self.assertEqual(len(parsed["notes"]), 1)
        self.assertIn("魔法", parsed["notes"][0]["text"])

        # Mirror failover + crash mid-crawl + atomic resume + offline --rebuild + --for-adoption
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td).resolve() / "crawl_out"
            calls: list[str] = []
            fail_ch2_once = {"flag": True}

            def fake_fetcher(url: str, timeout: float) -> tuple[int, str]:
                calls.append(url)
                if "docln.sbs" in url:
                    return 503, "Service Unavailable"
                if url.endswith("/truyen/999-test-series"):
                    return 200, SAMPLE_TOC_HTML
                if "c5001" in url:
                    return 200, SAMPLE_CH1_HTML
                if "c5002" in url:
                    if fail_ch2_once["flag"]:
                        raise RuntimeError("Simulated mid-crawl power loss")
                    return 200, SAMPLE_CH2_HTML
                return 404, "Not found"

            with self.assertRaises(hako_crawl.HakoCrawlError):
                hako_crawl.run_hako_crawl(
                    url="https://ln.hako.vn/truyen/999-test-series",
                    out_dir=out_dir,
                    all_flag=True,
                    fetcher=fake_fetcher,
                )
            self.assertEqual([url.split("/")[2] for url in calls[:2]], ["docln.sbs","docln.net"])
            fail_ch2_once["flag"] = False
            # Chapter 1 was already persisted atomically to crawl_state.json
            st1 = json.loads((out_dir / "crawl_state.json").read_text(encoding="utf-8"))
            self.assertIn("5001", st1["chapters"])
            self.assertNotIn("5002", st1["chapters"])

            # Resume skips cached c5001 and fetches only c5002
            res = hako_crawl.run_hako_crawl(
                url="https://ln.hako.vn/truyen/999-test-series",
                out_dir=out_dir,
                all_flag=True,
                fmt="all",
                for_adoption=True,
                fetcher=fake_fetcher,
            )
            self.assertEqual(res["skipped_cached"], 1)
            self.assertEqual(res["fetched_count"], 1)
            self.assertTrue((out_dir / "pulled_novel.txt").is_file())
            self.assertTrue((out_dir / "pulled_novel.md").is_file())
            self.assertTrue((out_dir / "pulled_novel.epub").is_file())
            seed = json.loads((out_dir / "hako_ledger_seed.json").read_text(encoding="utf-8"))
            self.assertFalse(seed["auto_posted"])
            self.assertEqual(len(seed["chapters"]), 2)

            # Offline --rebuild makes ZERO network calls
            before_calls = len(calls)
            reb = hako_crawl.run_hako_crawl(out_dir=out_dir, rebuild_flag=True, fmt="txt", note_mode="endnotes")
            self.assertTrue(reb["offline_rebuild"])
            self.assertEqual(len(calls), before_calls)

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

        # 4. Void <br> inside Hako #chapter-content must NOT close div early or leak outside HTML
        br_html = (
            '<html><body><h1>Ch1</h1><div id="chapter-content">'
            '<p>Alpha<br>Beta</p></div><p>OUTSIDE_LEAK</p></body></html>'
        )
        parsed = hako_crawl.HakoCrawlerAdapter().parse_chapter_html(br_html)
        self.assertIn("Alpha", parsed["body_text"])
        self.assertIn("Beta", parsed["body_text"])
        self.assertNotIn("OUTSIDE_LEAK", parsed["body_text"])


class TestMirrorStop(unittest.TestCase):
    def test_stop_without_retry(self):
        for status,body in [(200,"<title>Just a moment...</title> /cdn-cgi/challenge-platform/"),
                            (503,"<title>Just a moment...</title> /cdn-cgi/challenge-platform/"),
                            (200,'<form action="/login">'),(403,""),(429,"")]:
            calls = []
            with self.assertRaises(hako_crawl.HakoCrawlError):
                hako_crawl.fetch_html_with_mirror_failover("https://docln.sbs/truyen/9-test",
                    fetcher=lambda url,t: calls.append(url) or (status,body))
            self.assertEqual(len(calls),1)

class TestAdaptiveReads(unittest.TestCase):
    def test_get_limit_and_retry(self):
        from workflow.crawlers import hako as h
        from urllib.error import HTTPError
        from unittest.mock import Mock,patch
        from email.utils import formatdate
        url="https://docln.sbs/truyen/11-test"
        limits={}
        def get(*responses,fail=False):
            fetch=Mock(side_effect=responses)
            def read():
                return h.fetch_html_with_mirror_failover(url,fetcher=fetch,limits=limits)
            if fail:
                with self.assertRaises(h.HakoCrawlError):
                    read()
            else:
                self.assertEqual(read(),(url,"ok"))
            self.assertEqual(fetch.call_count,len(responses))
            self.assertTrue(all(call.args[0]==url for call in fetch.call_args_list))
        with patch.object(h.time,"sleep") as sleep,patch.object(h.time,"time",return_value=1000000):
            for quota,slow in [(None,False),("6",False),("5",True)]:
                get((200,"ok",{"X-RateLimit-Remaining":quota}))
                self.assertEqual(h._chapter_delay("adaptive",limits)>2,slow)
            for kind in ["slow","normal"]:
                self.assertEqual(h._chapter_delay(kind,limits)>2,kind=="slow")
            get((200,"ok",{"x-ratelimit-remaining":"0"}))
            with self.assertRaises(h.HakoCrawlError):
                h._chapter_delay("adaptive",limits)
            get((200,"ok",{"x-ratelimit-remaining":"0","x-ratelimit-reset":"²"}))
            with self.assertRaises(h.HakoCrawlError):
                h._chapter_delay("adaptive",limits)
            get((200,"ok",{"x-ratelimit-remaining":"0","Retry-After":"10"}))
            self.assertEqual(h._chapter_delay("adaptive",limits),10)
            for bad in ["121","?","-1",""]:
                get((429,"",{"Retry-After":bad}),fail=True)
            get((403,"blocked"),fail=True)
            get((200,'<form action="/login">'),fail=True)
            sleep.assert_not_called()
            retry=(429,"",{"Retry-After":"120"})
            get(retry,(200,"ok"))
            sleep.assert_called_once_with(120)
            self.assertGreater(h._chapter_delay("adaptive",limits),2)
            get(HTTPError(url,429,"wait",{"Retry-After":formatdate(1000007,usegmt=True)},None),(200,"ok"))
            sleep.assert_called_with(7)
            get(retry,retry,fail=True)
            get((200,"ok"))
            self.assertLess(h._chapter_delay("adaptive",limits),2)

if __name__ == "__main__":
    unittest.main()
