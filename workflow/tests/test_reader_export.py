"""Tests for novel-level & single-batch export.py (FINAL §10 + Author Notes + Post-Write Verification + RTL)."""

from __future__ import annotations

import ast
import csv
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from workflow.helpers import _common as cm  # noqa: E402
from workflow.helpers import export as exp_mod  # noqa: E402


def _make_profile(
    novel_id: str = "demo",
    *,
    strip_for_hako: bool = False,
    separator_patterns: list[str] | None = None,
    editions: list[dict[str, Any]] | None = None,
    primary_edition_id: str = "default",
    chapter_heading_regex: str = r"^第[0-9一二三四五六七八九十百千万零两]+章(?:\s+.*)?$",
    hako_prefix: str = "*** ",
    export_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    eds = editions or [
        {
            "edition_id": primary_edition_id,
            "label": "Primary Edition",
            "source_relpath": "SOURCE/ORIGINAL/",
            "status": "PRIMARY",
        }
    ]
    return {
        "schema_version": 2,
        "novel_id": novel_id,
        "display_title": "Truyện Thử Nghiệm",
        "source_authority_state": "PINNED_PRIMARY",
        "primary_edition_id": primary_edition_id,
        "editions": eds,
        "source_encoding": "utf-8",
        "source_eol": "LF",
        "trailing_eol": True,
        "blank_line_policy": "single_blank_between_paragraphs",
        "coord_mode": "absolute_line",
        "chapter_heading_regex": chapter_heading_regex,
        "false_heading_guards": [],
        "reader_prefix_rule": {
            "reader_has_triple_star_prefix": False,
            "hako_prefix": hako_prefix,
            "distinguish_reader_vs_hako_by_prefix_alone": False,
        },
        "author_note_policy": {
            "strip_for_hako": strip_for_hako,
            "separator_patterns": list(separator_patterns or []),
            "preserve_in_full_reader": True,
        },
        "q1_editorial_allowed": False,
        "legacy_source_inventory_ref": None,
        "export_profile": export_profile
        or {
            "publish_format": "hako_txt",
            "full_reader_format": "txt",
            "source_input_format": "txt",
        },
    }


def _chapter_block(num: int, title: str, body: str, *, trailing_newline: bool = True) -> str:
    txt = f"Chương {num}: {title}\n\n{body.strip()}"
    return txt + ("\n" if trailing_newline else "")


class TestReaderExport(unittest.TestCase):
    def test_field213_never_strip_whole_chapter(self):
        for body in (["Cầu nguyệt phiếu!"],["","Cầu nguyệt phiếu!"],["Cảm ơn bạn đọc đã ủng hộ!", "***"]):
            result,removed,warnings = exp_mod._strip_real_author_notes(body,[],chapter_num=111)
            self.assertEqual(result,body)
            self.assertFalse(removed)
            self.assertTrue(warnings)
            issue = next(w for w in warnings if w["reason"]=="ambiguous_whole_chapter_kept")
            self.assertTrue(issue["preview"])
            self.assertEqual(["Chapter 1",*body][issue["line"]-1],issue["preview"])

    def _make_workspace(self, td: str) -> Path:
        ws = Path(os.path.realpath(td)) / "ws"
        ws.mkdir()
        (ws / "WORKSPACE.json").write_text(
            json.dumps({"schema_version": 2, "workspace_id": "nwu-standalone-workspace"}),
            encoding="utf-8",
        )
        (ws / "novels").mkdir()
        (ws / "shared" / "system_patches").mkdir(parents=True)
        shutil.copytree(_REPO_ROOT / "workflow" / "schemas", ws / "workflow" / "schemas")
        return ws

    def _setup_novel(self, ws: Path, novel_id: str = "demo", profile: dict[str, Any] | None = None) -> Path:
        nd = ws / "novels" / novel_id
        (nd / "SOURCE" / "ORIGINAL").mkdir(parents=True, exist_ok=True)
        (nd / "batches").mkdir(parents=True, exist_ok=True)
        (nd / "history").mkdir(parents=True, exist_ok=True)
        prof = profile or _make_profile(novel_id)
        (nd / "NOVEL_PROFILE.json").write_text(
            json.dumps(prof, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return nd

    def _write_batch(
        self,
        novel_dir: Path,
        batch_id: str,
        reader_text: str,
        *,
        edition_id: str = "default",
        state_extra: dict[str, Any] | None = None,
    ) -> Path:
        bdir = novel_dir / "batches" / batch_id
        (bdir / "history").mkdir(parents=True, exist_ok=True)
        (bdir / "Reader_CURRENT.txt").write_bytes(reader_text.encode("utf-8"))
        state: dict[str, Any] = {
            "novel_id": novel_dir.name,
            "batch_id": batch_id,
            "edition_id": edition_id,
        }
        if state_extra:
            state.update(state_extra)
        (bdir / "BATCH_STATE.json").write_text(
            json.dumps(state, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return bdir

    def _run_export(self, ws: Path, argv: list[str]) -> dict[str, Any]:
        res, _ = exp_mod._dispatch(["--workspace", str(ws), *argv])
        return res

    # ------------------------------------------------------------------
    # 1. Cross-batch merge (C590-610 across C361_600 + C601_700), Reader-only, zero receipts
    # ------------------------------------------------------------------

    def test_cross_batch_range_merge_reader_only_no_receipt_and_clean_seam(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_workspace(td)
            nd = self._setup_novel(ws, "demo")

            # Batch 1 covers 589..600; intentionally omit trailing newline on C600 to test seam safety
            b1_parts = [
                _chapter_block(n, f"Đợt một {n}", f"Nội dung chương {n}.", trailing_newline=(n != 600))
                for n in range(589, 601)
            ]
            self._write_batch(nd, "C361_600", "".join(b1_parts))

            # Batch 2 covers 601..612
            b2_parts = [
                _chapter_block(n, f"Đợt hai {n}", f"Nội dung chương {n}.")
                for n in range(601, 613)
            ]
            self._write_batch(nd, "C601_700", "".join(b2_parts))

            out_dir = nd / "exports" / "c590_610"
            res = self._run_export(
                ws,
                ["w5-export", "--novel", "demo", "--chapters", "590-610", "--out-dir", str(out_dir)],
            )
            self.assertEqual(res["status"], "OK")
            self.assertIsNone(res["batch_id"])
            self.assertEqual(res["chapters"], list(range(590, 611)))
            self.assertTrue(res["reader_only"])
            self.assertTrue(res["reader_exported"])
            self.assertFalse(res["publish_exported"])
            self.assertTrue(res["verified_after_write"])
            self.assertNotIn("receipt_path", res)

            # Only the requested Reader file exists in out_dir (no Hako, no receipt, no unsolicited manifest)
            written = sorted(p.name for p in out_dir.iterdir())
            self.assertEqual(written, ["demo_Reader_C590_610.txt"])

            # Re-open from disk and verify chapter order & seam between C600 and C601
            out_bytes = (out_dir / "demo_Reader_C590_610.txt").read_bytes()
            profile = cm.load_novel_profile(ws, nd)
            parsed = cm.parse_chapters_from_bytes(out_bytes, profile, mode="reader")
            self.assertEqual([sl.chapter_num for sl in parsed], list(range(590, 611)))
            self.assertNotIn("Chương 589", out_bytes.decode("utf-8"))
            self.assertNotIn("Chương 611", out_bytes.decode("utf-8"))

    # ------------------------------------------------------------------
    # 2. Single-batch legacy path & chapters=None when batch is explicit
    # ------------------------------------------------------------------

    def test_hako_prose_not_reader(self):
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_workspace(td)
            nd = self._setup_novel(ws,"demo")
            b = self._write_batch(nd,"C1_1",_chapter_block(1,"“‘Title’”","A\n~~~\n“‘Body’”\n***\n“‘Xem tại https://example.com’”\n~~~\nB"))
            self._run_export(ws,["w5-export","--novel","demo","--batch",b.name,"--hako-range","1","--out-dir",str(b/"exports/demo")])
            files = {p.name:p.read_text(encoding="utf8") for p in (b/"exports/demo").glob("*.txt")}
            self.assertEqual(len(files),2)
            for name,text in files.items():
                self.assertIn("“‘Title’”",text)
                if "Hako" in name:
                    self.assertIn("“ ‘Body’ ”",text)
                    self.assertIn("“ ‘Xem tại https://example.com’ ”",text)
                    self.assertIn("* * *",text.splitlines())
                else:
                    self.assertIn("“‘Body’”",text)
                    self.assertIn("“‘Xem tại https://example.com’”",text)

    def test_reserved_prefix_is_checked_only_for_hako(self):
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_workspace(td)
            nd = self._setup_novel(ws, "demo")
            b = self._write_batch(nd,"C1_1",_chapter_block(1,"Title","Body.\n   ****!\n*** False title"))
            paths = b / "exports"
            args = ["w5-export","--novel","demo","--batch",b.name,"--chapters","1","--publish-only"]
            with self.assertRaisesRegex(cm.NWUError, "reserved"):
                self._run_export(ws,args+["--publish-format","hako_txt","--out-dir",str(paths/"a")])
            self.assertFalse((paths/"a").exists())
            res = self._run_export(ws,args+["--publish-format","plain_txt","--out-dir",str(paths/"b")])
            self.assertFalse(res["publish_authorized"])
            self.assertIn("****!",Path(res["publish_path"]).read_text(encoding="utf8"))

    def test_single_batch_legacy_path_and_implicit_batch_chapters(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_workspace(td)
            nd = self._setup_novel(ws, "demo")
            b_text = "".join(_chapter_block(n, f"Tựa {n}", f"Chính văn {n}.") for n in (1, 2, 3))
            bdir = self._write_batch(nd, "C1_3", b_text)

            # Batch explicit + chapters omitted -> passes chapters=None to cm.reader_chapters, Reader-only
            out_all = bdir / "exports" / "reader_all"
            res_all = self._run_export(
                ws,
                ["w5-export", "--novel", "demo", "--batch", "C1_3", "--out-dir", str(out_all)],
            )
            self.assertEqual(res_all["chapters"], [1, 2, 3])
            self.assertTrue(res_all["reader_only"])
            self.assertEqual([p.name for p in out_all.iterdir()], ["demo_C1_3_Reader_C1_3.txt"])

            base=["w5-export","--novel","demo","--batch","C1_3"]
            dest=nd/"exports"
            archive=bdir/"exports"/"mixed.zip"
            self._run_export(ws,base+["--out-dir",str(dest/"mixed"),"--out-zip",str(archive)])
            self.assertTrue(archive.is_file())
            self.assertTrue(any((dest/"mixed").iterdir()))
            self._run_export(ws,base+["--out-zip",str(dest/"only.zip")])
            self.assertTrue((dest/"only.zip").is_file())
            for flag,bad in [("--out-zip",archive),("--out-dir",dest),("--out-dir",dest/"mixed"),
                             ("--out-dir",nd/"batches"/"C4_6"/"exports"/"other"),
                             ("--out-dir",ws/"novels"/"other"/"exports"/"other")]:
                with self.assertRaises(cm.NWUError):
                    self._run_export(ws,base+[flag,str(bad)])
            self.assertEqual((bdir/"Reader_CURRENT.txt").read_bytes(),b_text.encode())

            # Legacy single-batch --hako-range 1-2 emits Reader + Hako for C1_2 only (never C3, never receipt)
            out_hako = bdir / "exports" / "hako_1_2"
            res_hako = self._run_export(
                ws,
                ["w5-export", "--novel", "demo", "--batch", "C1_3", "--hako-range", "1-2", "--out-dir", str(out_hako)],
            )
            self.assertEqual(res_hako["chapters"], [1, 2])
            self.assertTrue(res_hako["reader_exported"])
            self.assertTrue(res_hako["publish_exported"])
            self.assertEqual(
                sorted(p.name for p in out_hako.iterdir()),
                ["demo_C1_3_Hako_C1_2.txt", "demo_C1_3_Reader_C1_2.txt"],
            )
            hako_txt = (out_hako / "demo_C1_3_Hako_C1_2.txt").read_text(encoding="utf-8")
            self.assertIn("*** Chương 1: Tựa 1", hako_txt)
            self.assertNotIn("Chương 3", hako_txt)

            # Novel-level without --batch AND without --chapters/--hako-range fails closed
            with self.assertRaises(cm.NWUError) as ctx:
                self._run_export(ws, ["w5-export", "--novel", "demo", "--out-dir", str(nd / "exports" / "none")])
            self.assertEqual(ctx.exception.exit_code, cm.EXIT_USAGE)

    # ------------------------------------------------------------------
    # 3. §10 checks: missing, duplicate/overlap, hold, draft, edition, posted_readers fallback
    # ------------------------------------------------------------------

    def test_section10_checks_missing_overlap_hold_draft_edition_and_posted_readers(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_workspace(td)
            prof = _make_profile(
                "demo",
                editions=[
                    {"edition_id": "ed_a", "label": "Edition A", "source_relpath": "SOURCE/ORIGINAL/", "status": "PRIMARY"},
                    {"edition_id": "ed_b", "label": "Edition B", "source_relpath": "SOURCE/WITNESSES/b.txt", "status": "WITNESS"},
                ],
                primary_edition_id="ed_a",
            )
            nd = self._setup_novel(ws, "demo", prof)

            ch1 = _chapter_block(1, "Một", "Văn bản chương một.")
            ch2 = _chapter_block(2, "Hai", "Văn bản chương hai.")
            ch2_alt = _chapter_block(2, "Hai", "Văn bản chương hai KHÁC NỘI DUNG.")
            ch3 = _chapter_block(3, "Ba", "Văn bản chương ba.")
            ch4 = _chapter_block(4, "Bốn", "Văn bản chương bốn.")
            ch5_ed_b = _chapter_block(5, "Năm B", "Văn bản bản B.")

            self._write_batch(nd, "B1", ch1 + ch2, edition_id="ed_a")
            # Identical C2 in B2_same deduplicates cleanly
            self._write_batch(nd, "B2_same", ch2 + ch3, edition_id="ed_a")
            # Hold chapter C4
            self._write_batch(nd, "B3_hold", ch4, edition_id="ed_a", state_extra={"chapters_hold": [4]})
            # Edition B batch
            self._write_batch(nd, "B4_edb", ch5_ed_b, edition_id="ed_b")

            # Identical overlap succeeds
            out_ok = nd / "exports" / "dedup_ok"
            res_ok = self._run_export(ws, ["w5-export", "--novel", "demo", "--chapters", "1-3", "--out-dir", str(out_ok)])
            self.assertEqual(res_ok["chapters"], [1, 2, 3])
            self.assertEqual(res_ok["edition_id"], "ed_a")

            # Missing chapter fails closed
            with self.assertRaises(cm.NWUError) as mctx:
                self._run_export(ws, ["w5-export", "--novel", "demo", "--chapters", "1,99", "--out-dir", str(nd / "exports" / "miss")])
            self.assertEqual(mctx.exception.code, "READER_MISSING")

            self.assertEqual(self._run_export(ws,["w5-export","--novel","demo","--chapters","4","--out-dir",str(nd/"exports"/"c4")])["chapters"],[4])

            # Explicit edition selects ed_b cleanly
            out_edb = nd / "exports" / "ed_b_only"
            res_edb = self._run_export(
                ws,
                ["w5-export", "--novel", "demo", "--edition", "ed_b", "--chapters", "5", "--out-dir", str(out_edb)],
            )
            self.assertEqual(res_edb["edition_id"], "ed_b")
            self.assertIn("Văn bản bản B.", (out_edb / "demo_Reader_C5.txt").read_text(encoding="utf-8"))

            # Conflicting overlap fails closed at novel level, disambiguated by explicit --batch
            self._write_batch(nd, "B2_conflict", ch2_alt, edition_id="ed_a")
            with self.assertRaises(cm.NWUError) as octx:
                self._run_export(ws, ["w5-export", "--novel", "demo", "--chapters", "2", "--out-dir", str(nd / "exports" / "conflict")])
            self.assertEqual(octx.exception.code, "READER_OVERLAP")

            out_disamb = nd / "batches" / "B2_conflict" / "exports" / "only_conflict"
            res_disamb = self._run_export(
                ws,
                ["w5-export", "--novel", "demo", "--batch", "B2_conflict", "--chapters", "2", "--out-dir", str(out_disamb)],
            )
            self.assertIn("KHÁC NỘI DUNG", (out_disamb / "demo_B2_conflict_Reader_C2.txt").read_text(encoding="utf-8"))

            # Draft batch fails closed
            self._write_batch(nd, "B5_draft", _chapter_block(6, "Sáu", "Nháp."), edition_id="ed_a", state_extra={"reader_status": "draft"})
            with self.assertRaises(cm.NWUError) as dctx:
                self._run_export(ws, ["w5-export", "--novel", "demo", "--chapters", "6", "--out-dir", str(nd / "exports" / "draft")])
            self.assertEqual(dctx.exception.code, "READER_DRAFT")

            # Posted reader fallback via CHAPTER_MAP.csv
            posted_dir = nd / "history" / "posted_readers"
            posted_dir.mkdir(parents=True, exist_ok=True)
            ch50 = _chapter_block(50, "Đã đăng cũ", "Nội dung lịch sử còn lại.")
            posted_file = posted_dir / "posted_50.txt"
            posted_file.write_bytes(ch50.encode("utf-8"))
            ch50_sha = cm.sha256_bytes(ch50.encode("utf-8"))
            buf = io.StringIO(newline="")
            w = csv.writer(buf, lineterminator="\n")
            w.writerow([
                "canonical_chapter", "physical_index", "logical_index", "publish_index",
                "edition_id", "title", "status", "posted", "posted_reader_relpath",
                "chapter_byte_sha256", "notes",
            ])
            w.writerow([
                "50", "50", "50", "50", "ed_a", "Chương 50: Đã đăng cũ", "NORMAL", "true",
                "history/posted_readers/posted_50.txt", ch50_sha, "",
            ])
            (nd / "CHAPTER_MAP.csv").write_text(buf.getvalue(), encoding="utf-8")

            out_hist = nd / "exports" / "from_posted"
            with self.assertRaises(cm.NWUError) as pending:
                self._run_export(ws,["w5-export","--novel","demo","--chapters","1,50","--out-dir",str(out_hist)])
            self.assertEqual(pending.exception.code,"READER_MISSING")
            self.assertEqual(posted_file.read_bytes(),ch50.encode())

    # ------------------------------------------------------------------
    # 4. Author notes: default keep, locked config strip, scene breaks, mid-chapter prose, ambiguous, inline notes
    # ------------------------------------------------------------------

    def test_ps_resume_preserves_prose_and_one_gap(self):
        for sep in ([], ["---"]):
            for middle in ([], ["Kể tiếp."]):
                body = ["Trước.", "", *sep, "PS: Cảm ơn.", "", *middle, "“Sau.”"]
                kept = exp_mod._strip_real_author_notes(body, [], chapter_num=1)[0]
                self.assertEqual(kept, ["Trước.", "", *middle, "“Sau.”"])
        body = ["Trước.", "PS: Cảm ơn.", "“Sau.”"]
        # No preceding break: an inline PS may be story text.
        self.assertEqual(exp_mod._strip_real_author_notes(body, [], chapter_num=1)[0],body)
        self.assertEqual(exp_mod._strip_real_author_notes(body[1:], [], chapter_num=1)[0],body[2:])

    def test_2110_dividers(self):
        for bar in ("―――","–––","———"):
            for note in ([],["Lời tác giả: Cảm ơn.",bar]):
                lines = ["Trước.", bar, *note, "Sau.", "– Thoại."]
                cleaned = "\n".join(exp_mod._strip_real_author_notes(lines, [], chapter_num=1)[0])
                self.assertIn("Trước.", cleaned)
                self.assertIn("Sau.", cleaned)
                self.assertIn("– Thoại.", cleaned)
                self.assertNotIn("Cảm ơn.", cleaned)
                if not note:
                    self.assertIn(bar,cleaned)

    def test_author_notes_policy_scene_breaks_ambiguous_and_inline_notes(self) -> None:
        ch1_body = (
            "Lâm Phong bước ra khỏi đại điện.\n\n"
            "---\n\n"
            "Nửa canh giờ sau, mưa rơi tầm tã ngoài sân.\n"
            "“Ngươi đến muộn rồi,” giọng nói trầm thấp vang lên.\n\n"
            "---\n\n"
            "Lời tác giả: Cảm ơn mọi người đã ủng hộ nguyệt phiếu!\n"
            "Hôm nay đăng hai chương nhé."
        )
        ch2_body = (
            "Đoạn chính văn mở đầu.\n\n"
            "---\n"
            "Lời tác giả: Đoạn này tác giả vừa chỉnh lại mốc thời gian.\n"
            "---\n\n"
            "Đoạn chính văn tiếp nối sau khối tác giả, ánh trăng rọi xuống mái ngói cổ kính."
        )
        ch3_body = (
            "Hắn lặng lẽ khép cánh cửa gỗ lại.\n\n"
            "---\n\n"
            "Hẹn gặp lại ngày mai."
        )
        ch4_body = (
            "Cô mỉm cười[[note: Lời tác giả gốc chơi chữ Hán Việt; PS: xem chương 1]].\n"
            "“Lời tác giả viết gì trên bìa sách vậy?” hắn hỏi."
        )
        reader_text = (
            _chapter_block(1, "Ngắt cảnh và lời tác giả", ch1_body)
            + _chapter_block(2, "Lời tác giả giữa chương", ch2_body)
            + _chapter_block(3, "Vạch ngang mơ hồ", ch3_body)
            + _chapter_block(4, "Chú thích dịch giả", ch4_body)
        )

        # Case A: Default (strip_for_hako=False) keeps author notes in BOTH Reader and Publish
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_workspace(td)
            nd = self._setup_novel(ws, "demo", _make_profile("demo", strip_for_hako=False, separator_patterns=[r"^-{3,}$"]))
            self._write_batch(nd, "C1_4", reader_text)

            out_def = nd / "exports" / "default_pub"
            res_def = self._run_export(
                ws,
                ["w5-export", "--novel", "demo", "--chapters", "1-4", "--publish-only", "--publish-format", "hako_txt", "--out-dir", str(out_def)],
            )
            self.assertFalse(res_def["author_notes_stripped"])
            self.assertEqual(res_def["author_notes_stripped_chapters"], [])
            pub_def = (out_def / "demo_Hako_C1_4.txt").read_text(encoding="utf-8")
            self.assertIn("Lời tác giả: Cảm ơn mọi người", pub_def)
            self.assertIn("[[note: Lời tác giả gốc chơi chữ Hán Việt; PS: xem chương 1]]", pub_def)

            # CLI override --author-notes strip works even when profile default is keep
            out_cli_strip = nd / "exports" / "cli_strip"
            res_cli = self._run_export(
                ws,
                [
                    "w5-export", "--novel", "demo", "--chapters", "1-4",
                    "--publish-only", "--publish-format", "plain_txt",
                    "--author-notes", "strip", "--out-dir", str(out_cli_strip),
                ],
            )
            self.assertTrue(res_cli["author_notes_stripped"])
            self.assertEqual(res_cli["author_notes_stripped_chapters"], [1, 2])

        # Case B: Locked profile strip_for_hako=True -> Reader STILL keeps; Publish strips ONLY real author blocks
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_workspace(td)
            nd = self._setup_novel(ws, "demo", _make_profile("demo", strip_for_hako=True, separator_patterns=[r"^-{3,}$"]))
            self._write_batch(nd, "C1_4", reader_text)

            # Reader keeps author notes untouched
            out_rdr = nd / "exports" / "reader_keeps"
            self._run_export(ws, ["w5-export", "--novel", "demo", "--chapters", "1-4", "--reader-only", "--out-dir", str(out_rdr)])
            rdr_txt = (out_rdr / "demo_Reader_C1_4.txt").read_text(encoding="utf-8")
            self.assertIn("Lời tác giả: Cảm ơn mọi người", rdr_txt)
            self.assertIn("Đoạn này tác giả vừa chỉnh lại", rdr_txt)

            # Publish strips real author notes, preserves scene break + post-note prose + ambiguous separator + inline note
            out_pub = nd / "exports" / "pub_strip"
            res_pub = self._run_export(
                ws,
                ["w5-export", "--novel", "demo", "--chapters", "1-4", "--publish-only", "--publish-format", "hako_txt", "--out-dir", str(out_pub)],
            )
            self.assertTrue(res_pub["author_notes_stripped"])
            self.assertEqual(res_pub["author_notes_stripped_chapters"], [1, 2])
            pub_txt = (out_pub / "demo_Hako_C1_4.txt").read_text(encoding="utf-8")

            # Ch1: scene break & dialogue kept, trailing author note stripped
            self.assertIn("Nửa canh giờ sau, mưa rơi tầm tã ngoài sân.", pub_txt)
            self.assertIn("“Ngươi đến muộn rồi,”", pub_txt)
            self.assertNotIn("Lời tác giả: Cảm ơn mọi người", pub_txt)
            self.assertNotIn("Hôm nay đăng hai chương nhé.", pub_txt)

            # Ch2: mid-chapter author note stripped, prose after it kept
            self.assertNotIn("Đoạn này tác giả vừa chỉnh lại", pub_txt)
            self.assertIn("Đoạn chính văn tiếp nối sau khối tác giả", pub_txt)

            # Ch3: ambiguous dash kept AND reported
            self.assertIn("Hẹn gặp lại ngày mai.", pub_txt)
            amb = res_pub["ambiguous_author_note_separators"]
            self.assertEqual(len(amb), 1)
            self.assertEqual(amb[0]["chapter"], 3)
            self.assertEqual(amb[0]["separator"], "---")

            # Ch4: translator inline note & dialogue mentioning "Lời tác giả" both kept
            self.assertIn("[[note: Lời tác giả gốc chơi chữ Hán Việt; PS: xem chương 1]]", pub_txt)
            self.assertIn("“Lời tác giả viết gì trên bìa sách vậy?”", pub_txt)

            # Channel override --author-notes keep respects explicit keep on strip_for_hako=True profile
            out_keep = nd / "exports" / "pub_keep_override"
            res_keep = self._run_export(
                ws,
                [
                    "w5-export", "--novel", "demo", "--chapters", "1",
                    "--publish-only", "--publish-format", "plain_txt",
                    "--author-notes", "keep", "--out-dir", str(out_keep),
                ],
            )
            self.assertFalse(res_keep["author_notes_stripped"])
            self.assertIn("Lời tác giả: Cảm ơn mọi người", (out_keep / "demo_Plain_C1.txt").read_text(encoding="utf-8"))

    # ------------------------------------------------------------------
    # 5. All formats (TXT, Markdown, EPUB, custom, split, ZIP) + note modes + never modify existing ZIP
    # ------------------------------------------------------------------

    def test_formats_markdown_epub_custom_split_zip_notes_and_no_zip_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_workspace(td)
            nd = self._setup_novel(ws, "demo")
            chapters_txt = "".join(
                _chapter_block(
                    n,
                    f"Khúc {n}",
                    f"Đoạn một chương {n}[[note: Giải nghĩa chương {n}\nDòng hai]].\n\n---\n\nĐoạn hai chương {n}.",
                )
                for n in range(1, 6)
            )
            self._write_batch(nd, "C1_5", chapters_txt)

            # Markdown Reader-only with mid-chapter '---' and --note-mode endnotes
            out_md = nd / "exports" / "md_reader"
            res_md = self._run_export(
                ws,
                [
                    "w5-export", "--novel", "demo", "--chapters", "1-3",
                    "--reader-format", "markdown", "--note-mode", "endnotes",
                    "--out-dir", str(out_md),
                ],
            )
            self.assertTrue(res_md["reader_only"])
            self.assertEqual([p.name for p in out_md.iterdir()], ["demo_Reader_C1_3.md"])
            md_txt = (out_md / "demo_Reader_C1_3.md").read_text(encoding="utf-8")
            self.assertIn("## Chương 1: Khúc 1", md_txt)
            self.assertIn("Chú thích:", md_txt)
            self.assertNotIn("[[note:", md_txt)

            # EPUB Reader-only with linked footnotes
            out_epub = nd / "exports" / "epub_reader"
            res_epub = self._run_export(
                ws,
                ["w5-export", "--novel", "demo", "--chapters", "1-2", "--reader-format", "epub", "--out-dir", str(out_epub)],
            )
            self.assertTrue(res_epub["reader_only"])
            self.assertEqual([p.name for p in out_epub.iterdir()], ["demo_Reader_C1_2.epub"])
            with zipfile.ZipFile(out_epub / "demo_Reader_C1_2.epub", "r") as zf:
                ch1_xhtml = zf.read("OEBPS/ch_0001.xhtml").decode("utf-8")
                self.assertIn('epub:type="noteref"', ch1_xhtml)
                self.assertIn('epub:type="footnote"', ch1_xhtml)
                self.assertIn("Giải nghĩa chương 1 Dòng hai", ch1_xhtml)

            # EPUB with --note-mode strip removes all footnotes
            out_epub_strip = nd / "exports" / "epub_strip"
            self._run_export(
                ws,
                [
                    "w5-export", "--novel", "demo", "--chapters", "1-2",
                    "--reader-format", "epub", "--note-mode", "strip",
                    "--out-dir", str(out_epub_strip),
                ],
            )
            with zipfile.ZipFile(out_epub_strip / "demo_Reader_C1_2.epub", "r") as zf:
                ch1_s = zf.read("OEBPS/ch_0001.xhtml").decode("utf-8")
                self.assertNotIn('epub:type="noteref"', ch1_s)
                self.assertNotIn("Giải nghĩa chương 1", ch1_s)

            # Publish split into 2-chapter parts (5 chapters -> 3 parts: C1_2, C3_4, C5)
            out_split = nd / "exports" / "pub_split"
            res_split = self._run_export(
                ws,
                [
                    "w5-export", "--novel", "demo", "--chapters", "1-5",
                    "--publish-format", "plain_txt", "--hako-split-chapters", "2",
                    "--out-dir", str(out_split),
                ],
            )
            self.assertTrue(res_split["publish_only"])
            self.assertEqual(
                sorted(p.name for p in out_split.iterdir()),
                ["demo_Plain_C1_2.txt", "demo_Plain_C3_4.txt", "demo_Plain_C5.txt"],
            )

            # Custom template (every_n_chapters)
            tpl_path = nd / "staging" / "custom_tpl.json"
            tpl_path.parent.mkdir(parents=True, exist_ok=True)
            tpl_path.write_text(
                json.dumps({
                    "split_mode": "every_n_chapters",
                    "split_chapters": 2,
                    "chapter_header_template": "=== Ch {chapter}: {title} ===",
                    "scene_break_replacement": "~ ~ ~",
                    "batch_filename_template": "Part_{index:02d}_C{start}_{end}.txt",
                    "file_extension": ".txt",
                }),
                encoding="utf-8",
            )
            out_custom = nd / "exports" / "pub_custom"
            res_custom = self._run_export(
                ws,
                [
                    "w5-export", "--novel", "demo", "--chapters", "1-3",
                    "--publish-format", "custom", "--custom-template", str(tpl_path),
                    "--note-mode", "strip", "--out-dir", str(out_custom),
                ],
            )
            self.assertTrue(res_custom["publish_only"])
            self.assertEqual(
                sorted(p.name for p in out_custom.iterdir()),
                ["Part_01_C1_2.txt", "Part_02_C3_3.txt"],
            )
            p1_txt = (out_custom / "Part_01_C1_2.txt").read_text(encoding="utf-8")
            self.assertIn("=== Ch 1: Khúc 1 ===", p1_txt)
            self.assertIn("~ ~ ~", p1_txt)
            self.assertNotIn("[[note:", p1_txt)

            # w5-zip creates flat ZIP and refuses to modify existing ZIP
            zip_path = nd / "exports" / "pack_1_2.zip"
            res_zip = self._run_export(
                ws,
                ["w5-export", "--novel", "demo", "--chapters", "1-2", "--out-zip", str(zip_path)],
            )
            self.assertEqual(res_zip["zip_members"], ["demo_Reader_C1_2.txt"])
            orig_zip_bytes = zip_path.read_bytes()

            with self.assertRaises(cm.NWUError) as zctx:
                self._run_export(
                    ws,
                    ["w5-export", "--novel", "demo", "--chapters", "1-3", "--out-zip", str(zip_path)],
                )
            self.assertEqual(zctx.exception.exit_code, cm.EXIT_CONFLICT)
            self.assertEqual(zctx.exception.code, "ZIP_ALREADY_EXISTS")
            self.assertEqual(zip_path.read_bytes(), orig_zip_bytes)

    # ------------------------------------------------------------------
    # 6. RTL EPUB auto-detection, explicit RTL, and fail-closed verification checks
    # ------------------------------------------------------------------

    def test_rtl_epub_generation_and_post_write_verification(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_workspace(td)
            prof = _make_profile(
                "arabic_demo",
                chapter_heading_regex=r"^الفصل\s+[0-9]+(?:\s*[:：\-].*)?$",
            )
            nd = self._setup_novel(ws, "arabic_demo", prof)
            ar_text = (
                "الفصل 1: البداية\n\n"
                "كان يا ما كان في قديم الزمان[[note: ملاحظة المترجم]].\n"
                "الفصل 2: الرحلة\n\n"
                "انطلق المسافر نحو الشرق تحت ضوء القمر.\n"
            )
            self._write_batch(nd, "C1_2", ar_text)

            out_rtl = nd / "exports" / "ar_epub"
            res = self._run_export(
                ws,
                ["w5-export", "--novel", "arabic_demo", "--chapters", "1-2", "--reader-format", "epub", "--out-dir", str(out_rtl)],
            )
            self.assertTrue(res["rtl"])
            self.assertEqual(res["lang"], "ar")
            self.assertIn("rtl_direction", res["verification"]["checks"])

            epub_path = out_rtl / "arabic_demo_Reader_C1_2.epub"
            with zipfile.ZipFile(epub_path, "r") as zf:
                opf_txt = zf.read("OEBPS/content.opf").decode("utf-8")
                nav_txt = zf.read("OEBPS/nav.xhtml").decode("utf-8")
                ch1_txt = zf.read("OEBPS/ch_0001.xhtml").decode("utf-8")
                css_txt = zf.read("OEBPS/style.css").decode("utf-8")
            self.assertIn('page-progression-direction="rtl"', opf_txt)
            self.assertIn("<dc:language>ar</dc:language>", opf_txt)
            self.assertIn('dir="rtl"', nav_txt)
            self.assertIn('dir="rtl"', ch1_txt)
            self.assertIn("direction: rtl;", css_txt)

            # Fail-closed verifier rejects LTR EPUB when expected_rtl=True
            ltr_epub = exp_mod._build_epub_bytes(
                "LTR",
                "ltr_book",
                [(1, "Chương 1: Mở\n\nVăn bản tiếng Việt.\n".encode("utf-8"))],
            )
            with self.assertRaises(cm.NWUError) as rctx:
                exp_mod.verify_epub3_export_gate(
                    ltr_epub,
                    expected_chapter_count=1,
                    expected_lang="vi",
                    expected_rtl=True,
                )
            self.assertEqual(rctx.exception.code, "EPUB3_RTL_CSS_MISSING")

            # Fail-closed verifier rejects broken footnote link
            broken_buf = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(epub_path.read_bytes()), "r") as src_zf:
                with zipfile.ZipFile(broken_buf, "w") as dst_zf:
                    for inf in src_zf.infolist():
                        payload = src_zf.read(inf.filename)
                        if inf.filename == "OEBPS/ch_0001.xhtml":
                            payload = payload.replace(b'href="#fn-c1-1"', b'href="#fn-missing"')
                        zi = zipfile.ZipInfo(inf.filename, date_time=inf.date_time)
                        zi.compress_type = inf.compress_type
                        dst_zf.writestr(zi, payload)
            with self.assertRaises(cm.NWUError) as fctx:
                exp_mod.verify_epub3_export_gate(
                    broken_buf.getvalue(),
                    expected_chapter_count=2,
                    expected_lang="ar",
                    expected_rtl=True,
                )
            self.assertEqual(fctx.exception.code, "EPUB3_DANGLING_NOTEREF")

    # ------------------------------------------------------------------
    # 7. Path guards, output reuse, and static zero-dependency checks (no batch.py / no legacy gates)
    # ------------------------------------------------------------------

    def test_path_guards_reuse_and_no_legacy_dependencies(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_workspace(td)
            nd = self._setup_novel(ws, "demo")
            self._write_batch(nd, "C1_1", _chapter_block(1, "Một", "Nội dung."))

            # Escape outside exports/ blocked
            with self.assertRaises(cm.NWUError) as ectx:
                self._run_export(ws, ["w5-export", "--novel", "demo", "--chapters", "1", "--out-dir", str(nd / "staging" / "bad")])
            self.assertEqual(ectx.exception.exit_code, cm.EXIT_CONFLICT)

            # Non-empty output dir blocked
            non_empty = nd / "exports" / "already_used"
            non_empty.mkdir(parents=True)
            (non_empty / "existing.txt").write_text("keep", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as nctx:
                self._run_export(ws, ["w5-export", "--novel", "demo", "--chapters", "1", "--out-dir", str(non_empty)])
            self.assertEqual(nctx.exception.code, "EXPORT_DIR_NOT_EMPTY")

            out_valid = nd / "exports" / "v1"
            args = ["w5-export","--novel","demo","--chapters","1","--out-dir",str(out_valid)]
            self._run_export(ws,args)
            original = {p.name:p.read_bytes() for p in out_valid.iterdir()}
            with self.assertRaises(cm.NWUError):
                self._run_export(ws,args)
            self.assertEqual(original,{p.name:p.read_bytes() for p in out_valid.iterdir()})

            # Conflicting --reader-only + --publish-only blocked
            with self.assertRaises(cm.NWUError) as cctx:
                self._run_export(
                    ws,
                    ["w5-export", "--novel", "demo", "--chapters", "1", "--reader-only", "--publish-only", "--out-dir", str(nd / "exports" / "bad_flags")],
                )
            self.assertEqual(cctx.exception.exit_code, cm.EXIT_USAGE)

        # Static audit of export.py: no batch.py, no review.py, no A51/Bridge Guard/receipt generation
        src = (_REPO_ROOT / "workflow" / "helpers" / "export.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        imported_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                imported_modules.add(mod)
                for alias in node.names:
                    imported_modules.add(f"{mod}.{alias.name}" if mod else alias.name)
        for forbidden in ("workflow.helpers.batch", "batch", "workflow.helpers.review", "review"):
            self.assertNotIn(forbidden, imported_modules)
        for forbidden_token in ("check_a51_gate", "verify_bridge_guard", "resolve_choice", "_export_receipt.json", "QA_LEDGER"):
            self.assertNotIn(forbidden_token, src)

# Release 13 cases
import unittest

class TestRevision13(unittest.TestCase):
    def test_hako_paragraph_layout(self):
        from workflow.helpers.export import _hako_spacing
        inp="*** 1\r\n\u3000\u3000First.\r\n\u3000\u3000Second!\r\n\u3000\u3000verse"
        expected="*** 1\n\nFirst.\n\nSecond!\n\u3000\u3000verse"
        self.assertEqual(_hako_spacing(inp),expected)
        self.assertEqual(_hako_spacing(expected),expected)


class TestPlainText(unittest.TestCase):
    def test_safe_inline_formatting(self):
        clean = exp_mod._plain_txt_chapter
        title = "*** **Chapter**\r\n"
        note = "[[note: **keep this**]]"
        raw = title + "**strong words** and `some words` " + note + "\r\n"
        self.assertEqual(clean(raw), title + "strong words and some words " + note + "\r\n")
        for s in ["(*/ω＼*) c*t c*t *boong*", "> line", "***", "2 ** 3", r"\**keep**", "`a+b`", "**unclosed", "***bold***", "```\n**unchanged**\n```"]:
            self.assertEqual(clean(title+s),title+s)

class TestChapterEnd(unittest.TestCase):
    def test_orphan_only(self):
        from workflow.helpers import _common as cm
        for marker in ("***","* * *","---","＊＊＊"):
            self.assertEqual(cm.trim_orphan_scene("Body.\r\n"+marker+"\r\n"),"Body.\r\n")
        for body in ("***","A\n***\nB","A\n****\n***","A\n> ***","A\n```\n***","“A\n***","A\n……","A\n——","A\n[[note: x]]\n***"):
            self.assertEqual(cm.trim_orphan_scene(body),body)

if __name__ == "__main__":
    unittest.main()
