"""Focused unit tests for NWU radar.py (scan & sweep-family) scene-level contracts.

100% Python 3 stdlib, synthetic fixtures only, novel-agnostic.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflow.helpers import _common as cm  # noqa: E402
from workflow.helpers import radar  # noqa: E402


def _write_bytes(path: Path, data: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return cm.sha256_bytes(data)


def _write_json(path: Path, obj: Any) -> str:
    return _write_bytes(path, cm.dump_json_bytes(obj))


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> str:
    return _write_bytes(path, cm.dump_jsonl_bytes(rows))


def _make_nk_record(
    keep_id: str,
    chapter_id: int,
    anchor_ref: str,
    source_exact: str,
    *,
    scope: str = "line",
    coord_mode: str = "absolute_line",
    nk_type: str = "usage_correct",
    reason: str = "Intentional synthetic keep",
) -> dict[str, Any]:
    return {
        "keep_id": keep_id,
        "type": nk_type,
        "chapter_id": chapter_id,
        "source_exact": source_exact,
        "coord_mode": coord_mode,
        "anchor_ref": anchor_ref,
        "verdict_tag": "KEEP_INTENTIONAL",
        "reason": reason,
        "scope": scope,
        "provenance": "CEO:test_radar_scene",
        "unchanged_verified": True,
    }


def _fallback_protected_spans(
    records: list[dict[str, Any]],
    chapter: cm.ChapterSlice,
) -> list[tuple[int, str]]:
    """Reference contract for cm.protected_spans when running on a tree before _common.py adds it."""
    import re as _re

    out: list[tuple[int, str]] = []
    ch_lines = [b.decode("utf-8") for b in chapter.raw_bytes.splitlines(keepends=False)]
    for rec in records:
        exact = str(rec.get("source_exact") or "")
        if not exact:
            continue
        scope = str(rec.get("scope") or "line")
        rec_ch = int(rec.get("chapter_id", -1))
        if scope == "line":
            if rec_ch != chapter.chapter_num:
                continue
            m = _re.fullmatch(r"L(\d+)", str(rec.get("anchor_ref") or ""))
            if m and rec.get("coord_mode") == "absolute_line":
                abs_ln = int(m.group(1))
                rel = abs_ln - chapter.start_line
                if 0 <= rel < len(ch_lines) and exact in ch_lines[rel]:
                    out.append((abs_ln, exact))
        elif scope == "chapter":
            if rec_ch != chapter.chapter_num:
                continue
            for idx, txt in enumerate(ch_lines):
                if exact in txt:
                    out.append((chapter.start_line + idx, exact))
        elif scope in {"batch", "global"}:
            for idx, txt in enumerate(ch_lines):
                if exact in txt:
                    out.append((chapter.start_line + idx, exact))
    return out


class TestRadarSceneContracts(unittest.TestCase):
    """Scene-aware, line-scoped, draft-aware contracts for radar.py scan & sweep-family."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="nwu_radar_scene_")
        self.ws = Path(os.path.realpath(self._tmp.name))
        # Seed minimal schema & shared dirs needed by radar.py and _common.py
        shutil.copytree(REPO_ROOT / "workflow" / "schemas", self.ws / "workflow" / "schemas")
        (self.ws / "shared" / "system_patches").mkdir(parents=True, exist_ok=True)
        (self.ws / "novels").mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run_radar(self, argv: list[str]) -> tuple[int, dict[str, Any] | None, str]:
        buf_out = io.StringIO()
        buf_err = io.StringIO()
        full_argv = ["--workspace", str(self.ws), "--json", *argv]
        with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
            rc = radar.main(full_argv)
        raw_out = buf_out.getvalue().strip()
        parsed = json.loads(raw_out) if raw_out else None
        return rc, parsed, buf_err.getvalue()

    def _ensure_common_hooks(self) -> contextlib.ExitStack:
        """Use real cm.w4_target / cm.protected_spans when present; provide contract fallback only if absent."""
        stack = contextlib.ExitStack()
        if not hasattr(cm, "w4_target"):
            stack.enter_context(
                mock.patch.object(cm, "w4_target", side_effect=lambda bdir: Path(bdir) / "staging" / "W4.txt", create=True)
            )
        if not hasattr(cm, "protected_spans"):
            stack.enter_context(
                mock.patch.object(cm, "protected_spans", side_effect=_fallback_protected_spans, create=True)
            )
        return stack

    def _setup_batch(
        self,
        *,
        novel_id: str = "SYNTH_RADAR",
        batch_id: str = "B_001",
        source_text: str,
        reader_text: str,
        raw0_text: str | None = None,
        glossary_terms: list[dict[str, str]] | None = None,
        watchlist: list[dict[str, str]] | None = None,
        nk_records: list[dict[str, Any]] | None = None,
        false_heading_guards: list[dict[str, str]] | None = None,
        chapters: list[int] | None = None,
        excluded_chapters: list[int] | None = None,
        coord_mode: str = "absolute_line",
        profanity_policy: dict[str, Any] | None = None,
    ) -> tuple[Path, Path]:
        ndir = self.ws / "novels" / novel_id
        bdir = ndir / "batches" / batch_id
        (bdir / "staging").mkdir(parents=True, exist_ok=True)
        (bdir / "history").mkdir(parents=True, exist_ok=True)

        prof: dict[str, Any] = {
            "schema_version": 1,
            "novel_id": novel_id,
            "display_title": f"Synthetic {novel_id}",
            "source_authority_state": "PINNED_PRIMARY",
            "primary_edition_id": "ed_main",
            "editions": [
                {"edition_id": "ed_main", "label": "Primary", "source_relpath": "SOURCE/ORIGINAL/", "status": "PRIMARY"}
            ],
            "source_encoding": "utf-8",
            "source_eol": "LF",
            "trailing_eol": True,
            "blank_line_policy": "single_blank_between_paragraphs",
            "coord_mode": coord_mode,
            "chapter_heading_regex": r"^第[0-9一二三四五六七八九十百千万零两]+章(?:\s+.*)?$",
            "false_heading_guards": false_heading_guards
            if false_heading_guards is not None
            else [{"guard_id": "FG_QUOTE", "pattern": r"^「", "reason": "Quoted dialogue line is not a chapter heading"}],
            "reader_prefix_rule": {
                "reader_has_triple_star_prefix": False,
                "hako_prefix": "*** ",
                "distinguish_reader_vs_hako_by_prefix_alone": False,
            },
            "author_note_policy": {
                "strip_for_hako": True,
                "separator_patterns": [r"^PS[:：]"],
                "preserve_in_full_reader": True,
            },
            "q1_editorial_allowed": False,
            "legacy_source_inventory_ref": None,
            "notes": "Synthetic radar scene test",
        }
        if profanity_policy is not None:
            prof["profanity_policy"] = profanity_policy
        _write_json(ndir / "NOVEL_PROFILE.json", prof)
        _write_json(
            ndir / "ACTIVE_BATCHES.json",
            {"schema_version": 1, "novel_id": novel_id, "updated_at": "2026-12-16T00:00:00Z", "active_batches": []},
        )
        _write_json(
            ndir / "MASTER_GLOSSARY.json",
            {"schema_version": 1, "novel_id": novel_id, "updated_at": "2026-12-16T00:00:00Z", "terms": []},
        )
        if nk_records:
            _write_jsonl(ndir / "NEGATIVE_KEEP.jsonl", nk_records)

        src_sha = _write_bytes(bdir / "SOURCE_CLEAN.txt", source_text.encode("utf-8"))
        rdr_sha = _write_bytes(bdir / "Reader_CURRENT.txt", reader_text.encode("utf-8"))
        raw0_sha = _write_bytes(bdir / "RAW0.txt", raw0_text.encode("utf-8")) if raw0_text is not None else None

        if glossary_terms is not None:
            _write_json(
                bdir / "BATCH_GLOSSARY.json",
                {
                    "name": f"{novel_id}_{batch_id}",
                    "source_lang": "zh-CN",
                    "target_lang": "vi-VN",
                    "terms": glossary_terms,
                },
            )

        ch_list = chapters if chapters is not None else [1, 2, 3]
        excl = excluded_chapters or []
        bs_doc: dict[str, Any] = {
            "schema_version": 1,
            "novel_id": novel_id,
            "batch_id": batch_id,
            "edition_id": "ed_main",
            "reserved_range": {"start": min(ch_list), "end": max(ch_list)},
            "active_chapters": [c for c in ch_list if c not in excl],
            "excluded_chapters": excl,
            "coord_mode": coord_mode,
            "stage": "W4",
            "current_gate": "W4_IN_PROGRESS",
            "session_owner": "SES_RADAR_TEST",
            "slot_generation": 1,
            "source_clean_sha": src_sha,
            "raw0_sha": raw0_sha,
            "reader_current_sha": rdr_sha,
            "w4_watchlist": watchlist or [],
            "chapters": {
                str(c): {"state": "excluded" if c in excl else "active"}
                for c in ch_list
            },
            "created_at": "2026-12-16T00:00:00Z",
            "updated_at": "2026-12-16T00:00:00Z",
        }
        _write_json(bdir / "BATCH_STATE.json", bs_doc)
        return ndir, bdir

    def test_unified_schema_no_provenance_no_compact_view(self) -> None:
        source = (
            "第1章 初见\n\n"
            "林风看见一道虚影。\n"
        )
        reader = (
            "Chương 1: Sơ kiến\n\n"
            "Lâm Phong thấy một bóng 虚影 với XYZSTRAY.\n"
        )
        _, bdir = self._setup_batch(
            source_text=source,
            reader_text=reader,
            chapters=[1],
            watchlist=[
                {
                    "term_cn": "虚影",
                    "branch": "B",
                    "expected_target": "Hư Ảnh",
                    "ordinary_senses_note": "Phân biệt bóng thường với kỹ năng Hư Ảnh.",
                }
            ],
        )

        # Compact/expand & compact-view must be removed
        self.assertFalse(hasattr(radar, "compact_radar_records"))
        self.assertFalse(hasattr(radar, "expand_compact_radar_records"))
        self.assertFalse(hasattr(radar, "cmd_compact_view"))
        with self.assertRaises(cm.NWUError) as cm_exit:
            with contextlib.redirect_stderr(io.StringIO()):
                radar.build_parser().parse_args(["compact-view"])
        self.assertEqual(cm_exit.exception.code, "CLI_USAGE_ERROR")

        out_p = bdir / "staging" / "radar_out.jsonl"
        with self._ensure_common_hooks():
            rc, res, err = self._run_radar(
                ["scan", "--novel", "SYNTH_RADAR", "--batch", "B_001", "--out", str(out_p)]
            )
        self.assertEqual(rc, 0, (res, err))
        self.assertIsNotNone(res)
        assert res is not None
        self.assertEqual(res["target_file"], "Reader_CURRENT.txt")
        self.assertFalse(res["draft"])
        self.assertNotIn("provenance_out", res)
        self.assertNotIn("provenance_sha256", res)
        self.assertFalse(out_p.with_name(out_p.name + ".provenance.json").exists())
        self.assertEqual(res["counts_by_type"], res["counts_by_kind"])

        recs = [json.loads(ln) for ln in out_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertTrue(recs)
        types = {r["type"] for r in recs}
        self.assertIn("watchlist_hit", types)
        self.assertNotIn("w4_watchlist_hit", types)
        self.assertIn("leftover_cjk", types)
        self.assertIn("strays", types)
        for r in recs:
            self.assertEqual(r["type"], r["kind"])
            self.assertIsInstance(r["message"], str)
            self.assertTrue(r["message"].strip(), r)
            self.assertIsNone(r["semantic_verdict"])

    def test_draft_flag_uses_w4_target_and_subset_draft_not_deleted(self) -> None:
        source = (
            "第1章 一\n\n原文第一段。\n\n"
            "第2章 二\n\n原文第二段。\n\n"
            "第3章 三\n\n原文第三段。\n"
        )
        current_reader = (
            "Chương 1: Một\n\nĐoạn một có CURSTRAY.\n\n"
            "Chương 2: Hai\n\nĐoạn hai sạch sẽ.\n\n"
            "Chương 3: Ba\n\nĐoạn ba sạch sẽ.\n"
        )
        _, bdir = self._setup_batch(source_text=source, reader_text=current_reader, chapters=[1, 2, 3])

        # Working draft covers ONLY Chapter 2 (subset draft per §10.1)
        draft_path = bdir / "staging" / "W4_CUSTOM_DRAFT.txt"
        draft_text = "Chương 2: Hai\n\nĐoạn hai trên bản nháp có DRAFTSTRAY.\n"
        _write_bytes(draft_path, draft_text.encode("utf-8"))

        with self._ensure_common_hooks():
            # Default scan (no --draft) targets Reader_CURRENT.txt
            out_cur = bdir / "staging" / "radar_cur.jsonl"
            rc_c, res_c, err_c = self._run_radar(
                ["scan", "--novel", "SYNTH_RADAR", "--batch", "B_001", "--out", str(out_cur)]
            )
            self.assertEqual(rc_c, 0, (res_c, err_c))
            cur_recs = [json.loads(ln) for ln in out_cur.read_text(encoding="utf-8").splitlines() if ln.strip()]
            cur_strays = [s["token"] for r in cur_recs if r["type"] == "strays" for s in r["detail"]["stray_tokens"]]
            self.assertIn("CURSTRAY", cur_strays)
            self.assertNotIn("DRAFTSTRAY", cur_strays)

            # --draft calls cm.w4_target(batch_dir) and NEVER treats missing Ch 1 / Ch 3 as deleted!
            out_dr = bdir / "staging" / "radar_draft.jsonl"
            with mock.patch.object(cm, "w4_target", return_value=draft_path, create=True) as m_target:
                rc_d, res_d, err_d = self._run_radar(
                    ["scan", "--novel", "SYNTH_RADAR", "--batch", "B_001", "--draft", "--out", str(out_dr)]
                )
            self.assertEqual(rc_d, 0, (res_d, err_d))
            m_target.assert_called_once_with(bdir)
            assert res_d is not None
            self.assertTrue(res_d["draft"])
            self.assertEqual(res_d["target_file"], "staging/W4_CUSTOM_DRAFT.txt")
            self.assertEqual(res_d["chapters_scanned"], [2])

            dr_recs = [json.loads(ln) for ln in out_dr.read_text(encoding="utf-8").splitlines() if ln.strip()]
            self.assertTrue(all(r["chapter_id"] == 2 for r in dr_recs), dr_recs)
            self.assertFalse(any(r["type"] == "chapter_boundary_mismatch" for r in dr_recs), dr_recs)
            dr_strays = [s["token"] for r in dr_recs if r["type"] == "strays" for s in r["detail"]["stray_tokens"]]
            self.assertIn("DRAFTSTRAY", dr_strays)
            self.assertNotIn("CURSTRAY", dr_strays)

    def test_chapters_scope_filters_all_detectors_strictly(self) -> None:
        source = (
            "第1章 一\n\n「第99章 假标题」\n\n原文一有虚影。\n\n"
            "第2章 二\n\n原文二。\n\n"
            "第3章 三\n\n原文三有虚影。\n"
        )
        reader = (
            "Chương 1: Một\n\nĐoạn một có OUTSTRAY1.\n\n"
            "Chương 2: Hai\n\nĐoạn hai có INSTRAY2.\n\n"
            "Chương 3: Ba\n\nĐoạn ba có OUTSTRAY3.\n"
        )
        nk_ch1_drifted = _make_nk_record("NK_C1", 1, "L3", "MISSING_SPAN_IN_C1")
        _, bdir = self._setup_batch(
            source_text=source,
            reader_text=reader,
            chapters=[1, 2, 3],
            nk_records=[nk_ch1_drifted],
            watchlist=[
                {"term_cn": "虚影", "branch": "B", "expected_target": "Hư Ảnh", "ordinary_senses_note": "Kiểm tra ngữ cảnh."}
            ],
        )

        out_p = bdir / "staging" / "radar_ch2.jsonl"
        with self._ensure_common_hooks():
            rc, res, err = self._run_radar(
                ["scan", "--novel", "SYNTH_RADAR", "--batch", "B_001", "--chapters", "2", "--out", str(out_p)]
            )
        self.assertEqual(rc, 0, (res, err))
        assert res is not None
        self.assertEqual(res["chapters_scanned"], [2])
        recs = [json.loads(ln) for ln in out_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertTrue(recs)
        self.assertTrue(all(r["chapter_id"] == 2 for r in recs), recs)
        tokens = [s["token"] for r in recs if r["type"] == "strays" for s in r["detail"]["stray_tokens"]]
        self.assertEqual(tokens, ["INSTRAY2"])

    def test_radar_line_and_source_evidence(self):
        from workflow.helpers import radar
        from unittest.mock import patch
        source="第1章 A\r\n青云山\r\n\r\n"+"甲"*180+"青云来了。\r\n"
        reader='Chương 1: “A\r\nAn Bình trên Núi.\r\n\r\nAN! ％￥\r\n“Dở\r\n\r\n“tiếp.”\r\n“Thiếu\r\nHết.\r\nThừa”\r\nX [[note: “A]]'
        terms=[dict(category="other",source="青云山",target="Núi"),
               dict(category="other",source="青云",target="Mây"),
               dict(category="other",source="安",target="An Bình",past_clues=["An"])]
        for mode,anchor in (("absolute_line","L4"),("nonempty_index","P3"),("anchor_quote","AN!")):
            _,bd=self._setup_batch(source_text=source,reader_text=reader,chapters=[1],
                                   glossary_terms=terms,coord_mode=mode,
                                   nk_records=[_make_nk_record("NK_GAP", 1, "L9", "Hết.")])
            out=bd/"staging"/(mode+".jsonl")
            with self._ensure_common_hooks(), patch.object(radar,"review_terms",return_value=terms):
                rc,res,err=self._run_radar(["scan","--novel","SYNTH_RADAR","--batch","B_001","--out",str(out)])
            self.assertEqual(rc,0,(res,err))
            rows=[json.loads(s) for s in out.read_text("utf8").splitlines()]
            missing=next(r for r in rows if r["detail"].get("source_variant")=="青云" and r["kind"]=="glossary_longest_match")
            self.assertEqual(missing["detail"]["source_line"],4)
            snippet=missing["context_sentences"][0]
            self.assertTrue(snippet.startswith("Nguồn L4 · chưa định vị đích"))
            self.assertIn("青云来了",snippet)
            self.assertLessEqual(len(snippet),120)
            old=next(r for r in rows if r["detail"].get("earlier_form")=="An")
            self.assertTrue(old["anchor"].startswith(anchor),old)
            self.assertTrue(any("fullwidth_cjk_punct:％" in r["detail"].get("markers",[]) for r in rows))
            quotes=[r["detail"] for r in rows if r["kind"]=="unbalanced_dialogue_quote"]
            self.assertEqual([r["line"] for r in quotes],[8,10])
            self.assertTrue(all(r["advisory"] for r in quotes))

    def test_scoped_protected_spans_never_suppresses_whole_line(self) -> None:
        source = (
            "第1章 测试\n\n"
            "第一行正文内容。\n\n"
            "第二行正文内容。\n\n"
            "第三行正文内容。\n"
        )
        # Line 1: heading; Line 3: protected XYZKEEP + unprotected adjacent XYZSTRAY, 虚影, [[broken;
        # Line 5: same token XYZKEEP OUTSIDE protected line scope + unprotected 【lỗi next to protected 【keep;
        # Line 7: protected profanity next to unprotected profanity on same line.
        reader = (
            "Chương 1: Thử nghiệm\n\n"
            "Nhân vật dùng XYZKEEP rồi gặp XYZSTRAY cùng 虚影 và [[keep]] với [[broken.\n\n"
            "Dòng khác lặp lại XYZKEEP cùng 【keep và 【lỗi.\n\n"
            "Hắn chửi cặc rồi lại văng lồn ra ngoài.\n"
        )
        nk_records = [
            _make_nk_record("NK_1", 1, "L3", "XYZKEEP"),
            _make_nk_record("NK_2", 1, "L3", "[[keep]]"),
            _make_nk_record("NK_3", 1, "L5", "【keep"),
            _make_nk_record("NK_4", 1, "L7", "chửi cặc"),
        ]
        _, bdir = self._setup_batch(
            source_text=source,
            reader_text=reader,
            chapters=[1],
            nk_records=nk_records,
        )

        out_p = bdir / "staging" / "radar_nk.jsonl"
        with self._ensure_common_hooks():
            rc, res, err = self._run_radar(
                ["scan", "--novel", "SYNTH_RADAR", "--batch", "B_001", "--out", str(out_p)]
            )
        self.assertEqual(rc, 0, (res, err))
        recs = [json.loads(ln) for ln in out_p.read_text(encoding="utf-8").splitlines() if ln.strip()]

        # Line 3: XYZKEEP suppressed, but adjacent XYZSTRAY, 虚影, and [[broken MUST remain reported!
        l3_strays = [s["token"] for r in recs if r["type"] == "strays" and r["anchor"] == "L3" for s in r["detail"]["stray_tokens"]]
        self.assertNotIn("XYZKEEP", l3_strays)
        self.assertIn("XYZSTRAY", l3_strays)
        self.assertTrue(any(r["type"] == "leftover_cjk" and r["anchor"] == "L3" for r in recs), recs)
        l3_bp = [m for r in recs if r["type"] == "broken_placeholder" and r["anchor"] == "L3" for m in r["detail"]["markers"]]
        self.assertIn("double_open_bracket:[[", l3_bp)
        self.assertNotIn("double_close_bracket:]]", l3_bp)

        # Line 5: XYZKEEP is NOT protected on L5 (no chapter-wide leak!) and adjacent 【lỗi MUST still fire!
        l5_strays = [s["token"] for r in recs if r["type"] == "strays" and r["anchor"] == "L5" for s in r["detail"]["stray_tokens"]]
        self.assertIn("XYZKEEP", l5_strays)
        l5_bp = [m for r in recs if r["type"] == "broken_placeholder" and r["anchor"] == "L5" for m in r["detail"]["markers"]]
        self.assertTrue(any(m.startswith("unmatched_lenticular_bracket:") for m in l5_bp), l5_bp)

        # Line 7: 'chửi cặc' protected, but adjacent 'lồn' on the SAME line MUST still be reported!
        l7_prof = [r["detail"]["term"] for r in recs if r["type"] == "explicit_profanity" and r["anchor"] == "L7"]
        self.assertNotIn("cặc", l7_prof)
        self.assertIn("lồn", l7_prof)

    def test_grouped_numbers_and_unit_conversions(self):
        for raw, vi, mismatch in (
            ("1000000", "1.000.000", False), ("百万", "1.000.000", False),
            ("3万", "30.000", False), ("三万", "30 nghìn", False), ("3万", "30 nghìn", False),
            ("1億", "100 triệu", False), ("一亿", "100 triệu", False), ("兩億", "200 triệu", False),
            ("第12位", "13", True), ("3.14", "314", True), ("0.123", "123", True), ("0,123.00", "0.123,00", False),
            ("1,000,000.50", "1.000.000,50", False), ("1.4", "1,4", False),
            ("1.5万", "1,5 vạn và 50 nghìn", True), ("一万五", "10 nghìn", True),
            ("一百零五亿", "10,5 tỷ", False), ("一百〇五億", "10,5 tỉ", False),
            ("一百零五亿", "10,5 tỷ và 105", True),
            ("一万五", "15 nghìn", False), ("一萬五", "1,5 vạn", False),
            ("一万五", "15.000", False), ("一万五", "15 nghìn và 15.000", True),
            ("一万五和一万五", "15 nghìn và 1,5 vạn", False),
            ("千万别动，留10元", "10 tệ và 10 triệu", True),
            ("千萬別動", "10.000.000", True), ("千万别动，留10元", "10 tệ", False),
            ("一千万不是小数目", "10 triệu", False), ("千萬", "10 triệu", False),
            ("3万", "30 nghìn và 10 nghìn", True), ("3 万", "30 nghìn và 10 nghìn", True),
            ("十一亿", "1,1 tỷ", False), ("1.5亿", "150 triệu", False), ("1.5亿", "500 triệu", True),
            ("22亿", "2,2 tỷ", False), ("1亿", "100.000.000", False),
            ("十万", "10 vạn", False), ("1,234万", "12.340.000", False), ("A12B", "A13B", False),
            ("12", "12, rồi 13", True), ("一亿", "100 triệu và 100 triệu", True),
            ("1,000,000.50", "1,000,000.51", True), ("2.1.5", "2.1.6", False),
            ("一二三四五", "1,2,3,4,5", False), ("3万和3万", "30.000 và 31.000", True)
        ):
            with self.subTest(raw=raw, vi=vi):
                _, bd = self._setup_batch(source_text=f"第1章 数\n\n有{raw}。\n",
                    reader_text=f"Chương 1: Số\n\nCó {vi}.\n", chapters=[1], watchlist=[])
                out = bd/"staging/amounts.jsonl"
                with self._ensure_common_hooks():
                    rc,_,err = self._run_radar(["scan","--novel","SYNTH_RADAR","--batch","B_001","--out",str(out)])
                self.assertEqual(rc, 0, err)
                kinds = {json.loads(l)["kind"] for l in out.read_bytes().splitlines()}
                self.assertEqual("number_mismatch" in kinds, mismatch)

    def test_yi_million_pair_counts(self):
        _, bd = self._setup_batch(source_text="第1章 金币\n\n他有1亿金币。\n",
                                  reader_text="Chương 1: Vàng\n\nCó 100 triệu.\n",chapters=[1],watchlist=[])
        out = bd/"staging/amounts.jsonl"
        for amount, mismatch in (("100 triệu",False),("0,1 tỷ",False),
                                 ("100 triệu, một tỷ lệ",False),("100 triệu, tỉ mỉ",False),
                                 ("100 triệu. “Dừng—”",False),("100 triệu. “Dừng—’”",False),("100 triệu cho hai tỷ muội",False),("100",True),("100 triệu và 100 triệu",True),("1 tỷ",False)):
            (bd/"Reader_CURRENT.txt").write_bytes(f"Chương 1: Vàng\n\nCó {amount}.\n".encode())
            with self._ensure_common_hooks():
                rc,_,err = self._run_radar(["scan","--novel","SYNTH_RADAR","--batch","B_001","--out",str(out)])
            self.assertEqual(rc,0,err)
            kinds = {json.loads(l)["kind"] for l in out.read_bytes().splitlines()}
            self.assertEqual("number_mismatch" in kinds,mismatch,amount)
            self.assertEqual("cjk_magnitude_yi_ty" in kinds,amount=="1 tỷ",amount)
            self.assertNotIn("em_dash_overuse", kinds)

    def test_666_scene_distinction_character_name_vs_cheer_and_1666_boundary(self) -> None:
        source = (
            "第1章 双重语境\n\n"
            "666推开门走进房间。\n\n"
            "观众齐声大喊：“666！”\n\n"
            "他花了1666块钱。\n"
        )
        reader_both_666 = (
            "Chương 1: Hai ngữ cảnh\n\n"
            "666 đẩy cửa bước vào phòng.\n\n"
            "Khán giả đồng thanh hô to: \"666!\"\n\n"
            "Hắn tiêu 1666 đồng.\n"
        )
        wl = [
            {
                "term_cn": "666",
                "branch": "C",
                "expected_target": "666",
                "ordinary_senses_note": "Phân biệt tên nhân vật 666 và tiếng reo khen ngợi (đỉnh quá/666).",
            }
        ]
        ndir, bdir = self._setup_batch(
            source_text=source,
            reader_text=reader_both_666,
            chapters=[1],
            watchlist=wl,
        )

        # 1. Without protection: Scene 1 (L3) and Scene 2 (L5) are grouped per chapter/entity/status keeping all anchors; L7 (1666) emits 0!
        out_1 = bdir / "staging" / "r666_all.jsonl"
        with self._ensure_common_hooks():
            rc1, _, err1 = self._run_radar(["scan", "--novel", "SYNTH_RADAR", "--batch", "B_001", "--out", str(out_1)])
        self.assertEqual(rc1, 0, err1)
        wl_hits_1 = [r for r in (json.loads(ln) for ln in out_1.read_text(encoding="utf-8").splitlines() if ln.strip()) if r["type"] == "watchlist_hit"]
        self.assertEqual(len(wl_hits_1), 1)
        self.assertEqual(wl_hits_1[0]["anchor"], "L3")
        self.assertTrue(0 < len(wl_hits_1[0]["context_sentences"][0]) <= 120)
        self.assertFalse({"reader_context_sentences","source_context_sentences"} & wl_hits_1[0]["detail"].keys())
        self.assertEqual(wl_hits_1[0]["detail"]["source_line"], 3)
        extra = wl_hits_1[0]["detail"].get("additional_anchors", [])
        self.assertEqual([(e["anchor"], e["source_line"]) for e in extra], [("L5", 5)])

        # 2. Protect Scene 1 (character name at L3) via scoped NEGATIVE_KEEP -> Scene 2 (cheer at L5) STILL fires!
        _write_jsonl(ndir / "NEGATIVE_KEEP.jsonl", [_make_nk_record("NK_666_NAME", 1, "L3", "666 đẩy cửa")])
        out_2 = bdir / "staging" / "r666_prot_s1.jsonl"
        with self._ensure_common_hooks():
            rc2, _, err2 = self._run_radar(["scan", "--novel", "SYNTH_RADAR", "--batch", "B_001", "--out", str(out_2)])
        self.assertEqual(rc2, 0, err2)
        wl_hits_2 = [r for r in (json.loads(ln) for ln in out_2.read_text(encoding="utf-8").splitlines() if ln.strip()) if r["type"] == "watchlist_hit"]
        self.assertEqual([r["anchor"] for r in wl_hits_2], ["L5"])

        # 3. Same line has protected character name AND adjacent unprotected cheer -> L3 STILL fires!
        reader_same_line = (
            "Chương 1: Hai ngữ cảnh\n\n"
            "666 đẩy cửa bước vào, khán giả hô 666!\n\n"
            "Khán giả đồng thanh hô to: \"Đỉnh quá!\"\n\n"
            "Hắn tiêu 1666 đồng.\n"
        )
        _write_bytes(bdir / "Reader_CURRENT.txt", reader_same_line.encode("utf-8"))
        out_3 = bdir / "staging" / "r666_adjacent.jsonl"
        with self._ensure_common_hooks():
            rc3, _, err3 = self._run_radar(["scan", "--novel", "SYNTH_RADAR", "--batch", "B_001", "--out", str(out_3)])
        self.assertEqual(rc3, 0, err3)
        wl_hits_3 = [r for r in (json.loads(ln) for ln in out_3.read_text(encoding="utf-8").splitlines() if ln.strip()) if r["type"] == "watchlist_hit"]
        self.assertEqual([r["anchor"] for r in wl_hits_3], ["L3", "L5"])
        self.assertTrue(wl_hits_3[0]["detail"]["target_present_in_reader"])
        self.assertFalse(wl_hits_3[1]["detail"]["target_present_in_reader"])

    def test_phrase_compound_matching_strays_reverse_leak_and_watchlist(self) -> None:
        source = (
            "第1章 复合词\n\n"
            "林风走入暗影塔，拜见青云剑宗大长老。\n\n"
            "他又看见一座高塔和陌生人。\n\n"
            "第2章 独立词\n\n"
            "青云之上风云变幻。\n"
        )
        reader = (
            "Chương 1: Từ ghép\n\n"
            "Lâm Phong bước vào Dark Tower, bái kiến Đại Trưởng Lão của Thanh Vân Kiếm Tông.\n\n"
            "Hắn lại thấy một cái tower cũ kỹ và một vị Trưởng Lão lạ mặt, kèm Hư Ảnh.\n\n"
            "Chương 2: Từ đơn\n\n"
            "Trên tầng mây gió nổi.\n"
        )
        glossary = [
            {"category": "location", "source": "暗影塔", "target": "Dark Tower"},
            {"category": "organization", "source": "青云剑宗", "target": "Thanh Vân Kiếm Tông"},
            {"category": "title", "source": "大长老", "target": "Đại Trưởng Lão"},
            {"category": "title", "source": "长老", "target": "Trưởng Lão"},
            {"category": "other", "source": "虚影", "target": "Hư Ảnh"},
        ]
        wl = [
            {"term_cn": "青云", "branch": "C", "expected_target": "Thanh Vân", "ordinary_senses_note": "Kiểm tra mây xanh."}
        ]
        _, bdir = self._setup_batch(
            source_text=source,
            reader_text=reader,
            chapters=[1, 2],
            glossary_terms=glossary,
            watchlist=wl,
        )

        out_p = bdir / "staging" / "radar_compound.jsonl"
        with self._ensure_common_hooks():
            rc, _, err = self._run_radar(["scan", "--novel", "SYNTH_RADAR", "--batch", "B_001", "--out", str(out_p)])
        self.assertEqual(rc, 0, err)
        recs = [json.loads(ln) for ln in out_p.read_text(encoding="utf-8").splitlines() if ln.strip()]

        # 1. Multi-word 'Dark Tower' on L3 is allowed, but isolated 'tower' on L5 MUST be flagged as stray!
        l3_strays = [s["token"] for r in recs if r["type"] == "strays" and r["anchor"] == "L3" for s in r["detail"]["stray_tokens"]]
        l5_strays = [s["token"] for r in recs if r["type"] == "strays" and r["anchor"] == "L5" for s in r["detail"]["stray_tokens"]]
        self.assertEqual(l3_strays, [])
        self.assertIn("tower", l5_strays)

        # 2. 'Trưởng Lão' inside valid 'Đại Trưởng Lão' on L3 must NOT false-fire reverse leak;
        #    standalone 'Trưởng Lão' and 'Hư Ảnh' on L5 MUST fire reverse leak!
        terms_hits = [(r["anchor"], r["detail"]["target"]) for r in recs if r["type"] == "terms"]
        self.assertNotIn(("L3", "Trưởng Lão"), terms_hits)
        self.assertIn(("L5", "Trưởng Lão"), terms_hits)
        self.assertIn(("L5", "Hư Ảnh"), terms_hits)

        # 3. '青云' inside locked '青云剑宗' in Ch 1 must NOT fire watchlist_hit; standalone '青云' in Ch 2 MUST fire!
        wl_chs = [r["chapter_id"] for r in recs if r["type"] == "watchlist_hit" and r["detail"]["term_cn"] == "青云"]
        self.assertEqual(wl_chs, [2])

    def test_false_heading_guards_and_non_monotonic_body_heading(self) -> None:
        source = (
            "第241章 试炼开始\n\n"
            "「第99章 假标题」\n\n"
            "【前情提要】第242章 暗潮涌动\n\n"
            "第3节 并非正文分章标记\n\n"
            "第一章\n\n"
            "他合上书卷。\n"
        )
        reader = (
            "Chương 241: Bắt đầu thí luyện\n\n"
            "「Chương 99: Tiêu đề giả」\n\n"
            "「Xin chào, đây chỉ là lời thoại thường.」\n\n"
            "【Tóm tắt】Chương 242: Ám triều dâng trào\n\n"
            "Hắn đọc lại chương 2 trong sách cũ rồi mỉm cười.\n"
        )
        _, bdir = self._setup_batch(
            source_text=source,
            reader_text=reader,
            chapters=[241],
        )

        out_p = bdir / "staging" / "radar_fh.jsonl"
        with self._ensure_common_hooks():
            rc, _, err = self._run_radar(
                ["scan", "--novel", "SYNTH_RADAR", "--batch", "B_001", "--chapters", "241", "--out", str(out_p)]
            )
        self.assertEqual(rc, 0, err)
        recs = [json.loads(ln) for ln in out_p.read_text(encoding="utf-8").splitlines() if ln.strip()]

        # Quoted CN and VI headings BOTH fire false_heading_guard_hit; ordinary quoted dialogue does NOT!
        fh_lines = [(r["detail"]["file"], r["detail"]["line_text"]) for r in recs if r["type"] == "false_heading_guard_hit"]
        self.assertIn(("SOURCE_CLEAN.txt", "「第99章 假标题」"), fh_lines)
        self.assertIn(("Reader_CURRENT.txt", "「Chương 99: Tiêu đề giả」"), fh_lines)
        self.assertFalse(any("lời thoại thường" in ln for _, ln in fh_lines), fh_lines)

        # Prefix-attached CN/VI headings, section marker, and non-monotonic bare 第一章 all fire anomalies;
        # ordinary prose mentioning 'chương 2' does NOT!
        anom = [(r["detail"]["file"], r["detail"]["anomaly"], r["detail"]["line_text"]) for r in recs if r["type"] == "chapter_boundary_anomaly"]
        self.assertIn(("SOURCE_CLEAN.txt", "prefix_attached_chapter_heading", "【前情提要】第242章 暗潮涌动"), anom)
        self.assertIn(("SOURCE_CLEAN.txt", "section_marker_inside_chapter", "第3节 并非正文分章标记"), anom)
        self.assertIn(("SOURCE_CLEAN.txt", "non_monotonic_chapter_heading", "第一章"), anom)
        self.assertIn(("Reader_CURRENT.txt", "prefix_attached_chapter_heading", "【Tóm tắt】Chương 242: Ám triều dâng trào"), anom)
        self.assertFalse(any("đọc lại chương 2" in ln for _, _, ln in anom), anom)

    def test_check_12a_compares_active_target_not_stale_raw0(self) -> None:
        source = "第1章 一\n\n原文只有一段正常正文。\n"
        # RAW0 is badly split (6 paragraphs), while Reader_CURRENT was already repaired to 1 matching paragraph
        raw0_bad = (
            "Chương 1: Một\n\n"
            "Bản raw đoạn 1.\n\nĐoạn 2.\n\nĐoạn 3.\n\nĐoạn 4.\n\nĐoạn 5.\n\nĐoạn 6.\n"
        )
        reader_fixed = "Chương 1: Một\n\nBản chính đã sửa gọn lại thành một đoạn.\n"
        _, bdir = self._setup_batch(source_text=source, reader_text=reader_fixed, raw0_text=raw0_bad, chapters=[1])

        out_p = bdir / "staging" / "radar_12a.jsonl"
        with self._ensure_common_hooks():
            rc, _, err = self._run_radar(["scan", "--novel", "SYNTH_RADAR", "--batch", "B_001", "--out", str(out_p)])
        self.assertEqual(rc, 0, err)
        recs = [json.loads(ln) for ln in out_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        # Check 12a (structural_cross_lingual) compares SOURCE_CLEAN <-> Reader_CURRENT (both 1 para -> NO false alarm!)
        cross_12a = [
            r for r in recs
            if r["type"] == "MANUAL_ALIGN_REQUIRED" and r["detail"].get("alignment_method") == "structural_cross_lingual"
        ]
        self.assertEqual(cross_12a, [])

    def test_sweep_family_bilingual_variants_scope_draft_and_protected(self) -> None:
        source = (
            "第1章 一\n\n"
            "这他妈算什么事？\n\n"
            "这他妈太离谱了。\n\n"
            "第2章 二\n\n"
            "正常对话。\n\n"
            "第3章 三\n\n"
            "这他妈简直荒谬。\n"
        )
        reader = (
            "Chương 1: Một\n\n"
            "Thế này mẹ kiếp là chuyện gì chứ?\n\n"
            "Cái này mẹ kiếp quá vô lý rồi.\n\n"
            "Chương 2: Hai\n\n"
            "Đối thoại bình thường.\n\n"
            "Chương 3: Ba\n\n"
            "Thế này mẹ kiếp thật hoang đường.\n"
        )
        nk_l3 = _make_nk_record("NK_SWEP", 1, "L3", "Thế này mẹ kiếp")
        _, bdir = self._setup_batch(
            source_text=source,
            reader_text=reader,
            chapters=[1, 2, 3],
            nk_records=[nk_l3],
        )

        pat_path = bdir / "staging" / "fam_expletive.json"
        _write_json(
            pat_path,
            {
                "families": [
                    {
                        "family_id": "FAM_ZTM",
                        "target_variants": ["Thế này mẹ kiếp", "cái này mẹ kiếp"],
                        "source_expressions": ["这他妈"],
                    }
                ]
            },
        )

        # 1. Scoped to --chapters 1: --out contains ONLY Ch 1 hits; Ch 3 reported in outside_scope summary!
        out_ch1 = bdir / "staging" / "hits_ch1.jsonl"
        with self._ensure_common_hooks():
            rc, res, err = self._run_radar(
                [
                    "sweep-family",
                    "--novel",
                    "SYNTH_RADAR",
                    "--batch",
                    "B_001",
                    "--pattern-file",
                    str(pat_path),
                    "--chapters",
                    "1",
                    "--out",
                    str(out_ch1),
                ]
            )
        self.assertEqual(rc, 0, (res, err))
        assert res is not None
        self.assertEqual(res["chapters_scanned"], [1])
        self.assertEqual(res["outside_scope_chapters"], [3])
        self.assertGreaterEqual(res["outside_scope_total"], 2)
        self.assertTrue(any(ex["chapter_id"] == 3 for ex in res["outside_scope_examples"]))

        hits = [json.loads(ln) for ln in out_ch1.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertTrue(hits)
        self.assertTrue(all(h["chapter_id"] == 1 for h in hits), hits)
        self.assertTrue(all(h["type"] == "family_hit" and h["kind"] == "family_hit" and h["message"].strip() for h in hits))
        self.assertTrue(all(h["semantic_verdict"] is None for h in hits))

        # Both target variants + source expression found with bilingual context
        reader_hits = [h for h in hits if h["detail"]["target_side"] == "reader"]
        source_hits = [h for h in hits if h["detail"]["target_side"] == "source"]
        self.assertEqual({h["matched_text"].lower() for h in reader_hits}, {"thế này mẹ kiếp", "cái này mẹ kiếp"})
        self.assertTrue(all(h["source_context_sentences"] for h in reader_hits), reader_hits)
        self.assertEqual(len(source_hits), 2)
        self.assertTrue(all(h.get("reader_context_sentences") for h in source_hits), source_hits)

        # Protected annotation respects exact line scope without hiding hits
        by_anchor = {h["anchor"]: h["detail"]["protected"] for h in reader_hits}
        self.assertTrue(by_anchor["L3"])
        self.assertFalse(by_anchor["L5"])

        # Non-overwrite guard preserved
        with self._ensure_common_hooks():
            rc_dup, res_dup, _ = self._run_radar(
                [
                    "sweep-family",
                    "--novel",
                    "SYNTH_RADAR",
                    "--batch",
                    "B_001",
                    "--pattern-file",
                    str(pat_path),
                    "--chapters",
                    "1",
                    "--out",
                    str(out_ch1),
                ]
            )
        self.assertEqual(rc_dup, cm.EXIT_CONFLICT)
        assert res_dup is not None
        self.assertEqual(res_dup["code"], "OUTPUT_ALREADY_EXISTS")

        # 2. target_file='source' alias + --draft support
        pat_alias = bdir / "staging" / "fam_alias.json"
        _write_json(
            pat_alias,
            {
                "family_id": "FAM_ALIAS",
                "patterns": [
                    {"id": "P_SRC_ALIAS", "mode": "literal", "target_file": "source", "pattern": "这他妈"},
                    {"id": "P_RDR_DRAFT", "mode": "literal", "target_file": "reader", "pattern": "Cụm nháp mới"},
                ],
            },
        )
        draft_p = bdir / "staging" / "W4_SWEEP_DRAFT.txt"
        _write_bytes(draft_p, "Chương 1: Một\n\nCụm nháp mới xuất hiện ở đây.\n\nDòng hai.\n".encode("utf-8"))
        out_dr = bdir / "staging" / "hits_draft.jsonl"
        with self._ensure_common_hooks():
            with mock.patch.object(cm, "w4_target", return_value=draft_p, create=True) as m_wt:
                rc_dr, res_dr, err_dr = self._run_radar(
                    [
                        "sweep-family",
                        "--novel",
                        "SYNTH_RADAR",
                        "--batch",
                        "B_001",
                        "--draft",
                        "--pattern-file",
                        str(pat_alias),
                        "--out",
                        str(out_dr),
                    ]
                )
        self.assertEqual(rc_dr, 0, (res_dr, err_dr))
        m_wt.assert_called_once_with(bdir)
        assert res_dr is not None
        self.assertTrue(res_dr["draft"])
        self.assertEqual(res_dr["outside_scope_chapters"], [3])
        dr_hits = [json.loads(ln) for ln in out_dr.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertTrue(any(h["pattern_id"] == "P_SRC_ALIAS" and h["detail"]["target_side"] == "source" for h in dr_hits))
        self.assertTrue(any(h["pattern_id"] == "P_RDR_DRAFT" and h["matched_text"] == "Cụm nháp mới" for h in dr_hits))


if __name__ == "__main__":
    unittest.main()
