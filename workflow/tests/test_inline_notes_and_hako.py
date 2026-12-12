"""Offline self-falsification tests for Universal Inline Notes, Hako Crawler Pull & Hako Publisher (NWU)."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta, timezone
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
            out_dir = Path(td) / "crawl_out"
            calls: list[str] = []
            fail_ch2_once = {"flag": True}

            def fake_fetcher(url: str, timeout: float) -> tuple[int, str]:
                calls.append(url)
                if "ln.hako.vn" in url:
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

    def test_hako_publisher_note_diff_zero_orphans_smart_delete_and_zero_playwright(self) -> None:
        # 1. Zero orphan note reuse: 3 remote notes, 2 unchanged (1 moved), 1 edited, 1 added -> 1 create, 0 orphans
        remote_notes = [
            {"note_id": "note10", "plain_text": "Ghi chú A"},
            {"note_id": "note20", "plain_text": "Ghi chú B"},
            {"note_id": "note30", "plain_text": "Ghi chú C cũ"},
        ]
        local_text = (
            "Chương 1\n\n"
            "Câu 1[[note: Ghi chú B]] và [[note: Ghi chú A]].\n"
            "Câu 2[[note: Ghi chú C mới]] và [[note: Ghi chú D thêm]].\n"
        )
        diff = hako_pub.plan_note_diff(1, local_text, remote_notes)
        self.assertEqual(diff.orphan_created_count, 0)
        self.assertEqual(len(diff.moved), 2)
        self.assertEqual({m["note_id"] for m in diff.moved}, {"note10", "note20"})
        self.assertEqual(len(diff.edited), 1)
        self.assertEqual(diff.edited[0]["note_id"], "note30")
        self.assertEqual(len(diff.added), 1)
        self.assertEqual(len(diff.deleted), 0)

        # 2. Smart Delete Router
        now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
        recent = (now - timedelta(hours=3)).isoformat()
        old = (now - timedelta(hours=48)).isoformat()

        p_direct = hako_pub.plan_smart_delete(
            [{"chapter_num": 1, "chapter_id": "101", "published_at": recent}],
            now_utc=now,
        )
        self.assertEqual(p_direct.action, "DIRECT_DELETE")
        self.assertEqual(p_direct.comment_count, 0)
        self.assertEqual(p_direct.result_state_on_apply, "deleted")

        p_vol = hako_pub.plan_smart_delete(
            [{"chapter_num": i, "chapter_id": str(200 + i), "published_at": old} for i in range(1, 6)],
            now_utc=now,
            volume_total_chapters=5,
            volume_chapter_ids=[str(200 + i) for i in range(1, 6)],
            volume_url="https://ln.hako.vn/truyen/999-test/t101",
        )
        self.assertEqual(p_vol.action, "MOD_TOPIC_1610_VOLUME")
        self.assertEqual(p_vol.comment_count, 1)
        self.assertTrue(p_vol.deletes_whole_volume)
        self.assertEqual(p_vol.result_state_on_apply, "delete_requested_mod")

        # Without explicit volume_chapter_ids membership proof, NEVER delete whole volume from bare count alone!
        p_no_ids = hako_pub.plan_smart_delete(
            [
                {"chapter_num": 17, "chapter_id": "917", "published_at": old},
                {"chapter_num": 23, "chapter_id": "923", "published_at": old},
            ],
            now_utc=now,
            volume_total_chapters=2,
            volume_url="https://ln.hako.vn/truyen/999-test/t101",
        )
        self.assertFalse(p_no_ids.deletes_whole_volume)
        self.assertNotEqual(p_no_ids.action, "MOD_TOPIC_1610_VOLUME")

        p_subrange = hako_pub.plan_smart_delete(
            [{"chapter_num": i, "chapter_id": str(300 + i), "published_at": old} for i in range(10, 16)],
            now_utc=now,
            volume_total_chapters=20,
            volume_url="https://ln.hako.vn/truyen/999-test/t102",
        )
        self.assertEqual(p_subrange.action, "MOD_TOPIC_1610_CONSOLIDATED_RANGE")
        self.assertEqual(p_subrange.comment_count, 1)
        self.assertFalse(p_subrange.deletes_whole_volume)
        self.assertIn("KHÔNG xóa cả tập", p_subrange.comments[0]["body"])
        self.assertEqual(p_subrange.result_state_on_apply, "delete_requested_mod")

        # 3. Title Guard & unknown_submit reconciliation
        with self.assertRaises(hako_pub.HakoPublishError) as tctx:
            hako_pub.check_title_guard("Chương 1: Mới", "Chương 1: Cũ", allow_title_change=False)
        self.assertEqual(tctx.exception.code, "HAKO_TITLE_MISMATCH")
        hako_pub.check_title_guard("Chương 1: Mới", "Chương 1: Cũ", allow_title_change=True)

        ledger = {
            "chapters": {
                "1": {"title": "Chương 1: Khởi đầu", "sync_status": "unknown_submit"},
                "2": {"title": "Chương 2: Chưa lên", "sync_status": "unknown_submit"},
            }
        }
        rec = hako_pub.reconcile_unknown_submit(
            ledger,
            [{"chapter_id": "5001", "title": "Chương 1: Khởi đầu", "url": "https://ln.hako.vn/truyen/999/c5001"}],
        )
        self.assertEqual(len(rec), 2)
        self.assertEqual(ledger["chapters"]["1"]["chapter_id"], "5001")
        self.assertEqual(ledger["chapters"]["2"]["sync_status"], "retry_create_safe")

        # 4. Zero-Playwright graceful fail-closed + Cloud->PC publish_bundle fallback + secret rejection
        with mock.patch.object(hako_pub, "check_playwright_available", return_value=False):
            with self.assertRaises(hako_pub.HakoPublishError) as pctx:
                hako_pub.require_playwright_or_fail()
            self.assertEqual(pctx.exception.code, "OPTIONAL_DEPENDENCY_MISSING")
            self.assertEqual(pctx.exception.exit_code, cm.EXIT_USAGE)

        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            (ws / "user_config").mkdir()
            (ws / "user_config" / "hako_config.json").write_text(
                json.dumps({"password": "leak"}),
                encoding="utf-8",
            )
            with self.assertRaises(hako_pub.HakoPublishError) as sctx:
                hako_pub.load_hako_config(ws)
            self.assertEqual(sctx.exception.code, "HAKO_SECRET_IN_CONFIG_FORBIDDEN")

            bun_res = hako_pub.export_publish_bundle(
                ws,
                novel_id="demo",
                batch_id="C1_1",
                chapters=[{"chapter_num": 1, "title": "Chương 1", "text": "Chương 1\n\nNội dung[[note: Chú thích]].\n"}],
                out_dir=ws / "bundle_out",
            )
            self.assertEqual(bun_res["status"], "OK")
            self.assertTrue((ws / "bundle_out" / "publish_bundle.json").is_file())
            self.assertTrue((ws / "bundle_out" / "export_manifest.json").is_file())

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

        # 5. Smart Delete deduplicates duplicate chapter entries so partial volume is never misclassified as whole volume
        now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
        old = (now - timedelta(hours=36)).isoformat()
        dup_plan = hako_pub.plan_smart_delete(
            [
                {"chapter_num": 1, "chapter_id": "101", "published_at": old},
                {"chapter_num": 1, "chapter_id": "101", "published_at": old},
                {"chapter_num": 2, "chapter_id": "102", "published_at": old},
                {"chapter_num": 3, "chapter_id": "103", "published_at": old},
            ],
            now_utc=now,
            volume_total_chapters=4,
            volume_url="https://ln.hako.vn/truyen/999/t1",
        )
        self.assertFalse(dup_plan.deletes_whole_volume)

        # 6. plan_sync blocks un-reconciled unknown_submit; _load_chapters_from_reader fails closed on missing chapter
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            nd = ws / "novels" / "demo"
            bd = nd / "batches" / "C1_1"
            (nd / "staging").mkdir(parents=True, exist_ok=True)
            bd.mkdir(parents=True, exist_ok=True)
            (nd / "NOVEL_PROFILE.json").write_text(
                json.dumps({"chapter_heading_regex": r"^Chương\s+(\d+)"}),
                encoding="utf-8",
            )
            (bd / "Reader_CURRENT.txt").write_text("Chương 1: Một\n\nNội dung.\n", encoding="utf-8")
            (nd / "publish").mkdir(parents=True, exist_ok=True)
            (nd / "publish" / "hako_ledger.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "novel_id": "demo",
                        "base_url": "https://ln.hako.vn",
                        "chapters": {"1": {"chapter_id": "", "title": "Chương 1", "sync_status": "unknown_submit"}},
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(hako_pub.HakoPublishError) as uctx:
                hako_pub.HakoPublisherAdapter().plan_sync(
                    ws,
                    novel_id="demo",
                    chapters=[{"chapter_num": 1, "title": "Chương 1", "text": "Chương 1\n\nBody\n"}],
                )
            self.assertEqual(uctx.exception.code, "HAKO_UNKNOWN_SUBMIT_RECONCILE_REQUIRED")

            with self.assertRaises(hako_pub.HakoPublishError) as mctx:
                with mock.patch.object(
                    cm,
                    "load_novel_profile",
                    return_value={"chapter_heading_regex": r"^Chương\s+(\d+)", "false_heading_guards": []},
                ):
                    hako_pub._load_chapters_from_reader(ws, "demo", "C1_1", "1,99")
            self.assertEqual(mctx.exception.code, "HAKO_MISSING_REQUESTED_CHAPTERS")


if __name__ == "__main__":
    unittest.main()
