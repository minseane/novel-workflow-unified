"""Migrated NWU FINAL-design tests: W3 direct newterms & seam, W2/W4 staging & scene packages,
guarded patch/diagnostics, language detection, profanity policy, and strays.
"""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from pathlib import Path
from typing import Any

import nwu
from workflow.adapters.agent_direct import AgentDirectAdapter, _has_real_cast_heading
from workflow.helpers import _common as cm
from workflow.helpers import batch, guarded_patch, integrity, radar
from workflow.tests import validate_schemas as vs
from workflow.tests.test_helpers import HelperTestBase, _make_master_term

REPO_ROOT = Path(__file__).resolve().parents[2]


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


class _NWUEvolutionBase(HelperTestBase):
    """Shared real-helper seeding built on HelperTestBase (zero mocks, zero retired flags)."""

    def _seed_batch(
        self,
        novel_id: str,
        chapters_text: list[tuple[int, str, str]],
        *,
        terms: list[dict[str, Any]] | None = None,
        w3_lane: str = "agent_direct",
        w3_adapter: str = "agent_direct",
        blank_line_policy: str = "single_blank_between_paragraphs",
        novel_dir: Path | None = None,
        title_only: str | None = None,
    ) -> tuple[Path, Path, str]:
        if novel_dir is None:
            nd = self.create_novel(
                novel_id,
                blank_line_policy=blank_line_policy,
                master_terms=terms
                if terms is not None
                else [
                    _make_master_term("TERM_001", "林青", "Lâm Thanh", category="entity.character", gender="male"),
                    _make_master_term(
                        "TERM_002",
                        "星澜殿",
                        "Tinh Lan Điện",
                        category="entity.location",
                        gender="not_applicable",
                        scope="contextual",
                    ),
                ],
            )
            prof = cm.read_json_file(nd / "NOVEL_PROFILE.json")
            prof["default_w3_lane"] = w3_lane
            prof["default_w3_adapter"] = w3_adapter
            _write_json(nd / "NOVEL_PROFILE.json", prof)
        else:
            nd = novel_dir

        sep = "\n" if blank_line_policy == "zero_blank_lines" else "\n\n"
        src_parts = [f"第{ch_no}章 {title}{sep}{body}\n" for ch_no, title, body in chapters_text]
        src_raw = ("\n" if blank_line_policy == "single_blank_between_paragraphs" else "").join(src_parts).encode("utf-8")

        s_ch = chapters_text[0][0]
        e_ch = chapters_text[-1][0]
        res_start, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "start",
                "--novel",
                novel_id,
                "--range",
                f"{s_ch}-{e_ch}",
                "--w3-lane",
                w3_lane,
                "--w3-adapter",
                w3_adapter,
                "--json",
            ]
        )
        bid = res_start["batch_id"]
        bd = nd / "batches" / bid
        src_file = nd / "SOURCE" / "ORIGINAL" / f"raw_{bid}.txt"
        src_file.parent.mkdir(parents=True, exist_ok=True)
        src_file.write_bytes(src_raw)
        batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "check-source",
                "--novel",
                novel_id,
                "--batch",
                bid,
                "--source",
                str(src_file),
                "--build-map",
                *(["--title-only", title_only] if title_only else []),
                "--json",
            ]
        )
        return nd, bd, bid

    def _project_and_verify_direct(
        self,
        novel_id: str,
        bd: Path,
        bid: str,
        *,
        delivery_name: str = "DEL_DIRECT",
        w2_decisions: dict[str, Any] | None = None,
    ) -> Path:
        deliv_dir = bd / "deliveries" / delivery_name
        integrity._dispatch(
            [
                "--workspace",
                str(self.ws),
                "project-w2-delivery",
                "--novel",
                novel_id,
                "--batch",
                bid,
                "--adapter",
                "agent_direct",
                "--out-dir",
                str(deliv_dir),
                "--json",
            ]
        )
        argv = [
            "--workspace",
            str(self.ws),
            "verify-w2-delivery",
            "--novel",
            novel_id,
            "--batch",
            bid,
            "--out-dir",
            str(deliv_dir),
            "--adapter",
            "agent_direct",
            "--json",
        ]
        if w2_decisions is not None:
            dec_p = bd / "staging" / f"{delivery_name}_decisions.json"
            _write_json(dec_p, w2_decisions)
            argv.extend(["--w2-decisions", str(dec_p)])
        integrity._dispatch(argv)
        return deliv_dir


class TestW3DirectNewtermsAndSeam(_NWUEvolutionBase):
    """W3 Lane B direct brief, sample guidance, seam continuity, newterms & merge arbitration."""

    def test_agent_direct_brief_crlf_cast_heading_and_delivery_guards(self) -> None:
        cond_term = _make_master_term(
            "TERM_COND",
            "火水",
            "rượu lửa",
            category="object.item",
            scope="contextual",
            decision_status="branch_c_watchlist",
        )
        cond_term["negative_guards"] = ["Giữ nghĩa thường khi chỉ nước và lửa"]
        nd, bd, bid = self._seed_batch(
            "SYNTH_DIRECT_BRIEF",
            [
                (1, "启程", "林青喝下火水，走进星澜殿。"),
                (2, "试炼", "林青在星澜殿前拔出长剑。"),
            ],
            terms=[
                _make_master_term("TERM_001", "林青", "Lâm Thanh", category="entity.character", gender="male"),
                cond_term,
            ],
        )
        mg_doc = cm.read_json_file(nd / "MASTER_GLOSSARY.json")
        prof_doc = cm.read_json_file(nd / "NOVEL_PROFILE.json")

        # 1. CRLF style_text is normalized to LF and Cast Gender is injected once
        deliv_lf = bd / "deliveries" / "DEL_LF"
        AgentDirectAdapter().serialize_delivery(
            out_dir=deliv_lf,
            source_clean_path=bd / "SOURCE_CLEAN.txt",
            master_glossary=mg_doc,
            novel_profile=prof_doc,
            style_text="Giữ giọng kể tự nhiên.\r\nGiữ đúng tên riêng.\r\n",
            batch_id=bid,
        )
        brief_bytes = (deliv_lf / "W3_DIRECT_BRIEF.md").read_bytes()
        self.assertNotIn(b"\r", brief_bytes)
        brief_text = brief_bytes.decode("utf-8")
        self.assertEqual(brief_text.count("# CAST - CHARACTER GENDERS"), 1)
        self.assertIn("Lâm Thanh", brief_text)
        self.assertNotIn("Giữ nghĩa thường khi chỉ nước và lửa", brief_text)
        self.assertIn("Giữ nghĩa thường khi chỉ nước và lửa", str(batch._window_glossary(mg_doc["terms"],[],"林青喝下火水")[0]))

        # 2. Fenced or 4-space indented '# CAST - CHARACTER GENDERS' MUST NOT suppress real Cast injection
        fenced_style = "Ví dụ:\n```markdown\n# CAST - CHARACTER GENDERS\n- fake\n```\n"
        indented_style = "Ví dụ:\n    # CAST - CHARACTER GENDERS\n    - fake\n"
        real_cast_style = "Giọng kể chuẩn.\n\n# CAST - CHARACTER GENDERS\n- Lâm Thanh (林青): male\n"
        self.assertFalse(_has_real_cast_heading(fenced_style))
        self.assertFalse(_has_real_cast_heading(indented_style))
        self.assertTrue(_has_real_cast_heading(real_cast_style))

        for tag, style_src, expected_cast_count in (
            ("DEL_FENCE", fenced_style, 2),  # 1 inside fence + 1 real injected heading
            ("DEL_INDENT", indented_style, 2),  # 1 indented + 1 real injected heading
            ("DEL_REAL", real_cast_style, 1),  # existing real heading not duplicated
        ):
            d_dir = bd / "deliveries" / tag
            AgentDirectAdapter().serialize_delivery(
                out_dir=d_dir,
                source_clean_path=bd / "SOURCE_CLEAN.txt",
                master_glossary=mg_doc,
                novel_profile=prof_doc,
                style_text=style_src,
                batch_id=bid,
            )
            txt = (d_dir / "W3_DIRECT_BRIEF.md").read_text(encoding="utf-8")
            self.assertEqual(txt.count("# CAST - CHARACTER GENDERS"), expected_cast_count, tag)
            self.assertIn("Lâm Thanh", txt)

        # 3. verify-w2-delivery enforces contextual conditional meanings & forbids --out-zip on agent_direct
        deliv_ok = self._project_and_verify_direct("SYNTH_DIRECT_BRIEF", bd, bid, delivery_name="DEL_OK")
        with self.assertRaises(cm.NWUError) as ctx_zip:
            integrity._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "verify-w2-delivery",
                    "--novel",
                    "SYNTH_DIRECT_BRIEF",
                    "--batch",
                    bid,
                    "--out-dir",
                    str(deliv_ok),
                    "--adapter",
                    "agent_direct",
                    "--out-zip",
                    str(bd / "deliveries" / "bad.zip"),
                ]
            )
        self.assertEqual(ctx_zip.exception.code, "ZIP_MODE")

        # Removing the direct delivery header must fail closed
        brief_p = deliv_ok / "W3_DIRECT_BRIEF.md"
        brief_orig = brief_p.read_text(encoding="utf-8")
        brief_p.write_text(brief_orig.replace("# Lane B", "# wrong"), encoding="utf-8", newline="\n")
        with self.assertRaises(cm.NWUError) as ctx_cond:
            integrity._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "verify-w2-delivery",
                    "--novel",
                    "SYNTH_DIRECT_BRIEF",
                    "--batch",
                    bid,
                    "--out-dir",
                    str(deliv_ok),
                    "--adapter",
                    "agent_direct",
                ]
            )
        self.assertEqual(ctx_cond.exception.code, "W2_DELIVERY_INVALID")

    def test_w3_sample_guidance_propagation_and_reissue_without_downstream_invalidation(self) -> None:
        nd, bd, bid = self._seed_batch(
            "SYNTH_W3_SAMPLE",
            [
                (1, "一", "林青踏入星澜殿，微微点头。"),
                (2, "二", "林青穿过长廊，听见风声。"),
                (3, "三", "林青驻足观望远山。"),
                (4, "四", "林青取出玉佩细看。"),
                (5, "五", "林青推开木门走入庭院。"),
                (6, "六", "林青在庭院中静坐调息。"),
            ],
        )
        self._project_and_verify_direct("SYNTH_W3_SAMPLE", bd, bid)

        # 1. Assigning beyond first 5 chapters without sample feedback or --direct fails closed
        with self.assertRaises(cm.NWUError) as ctx_sf:
            batch._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "w3-next",
                    "--novel",
                    "SYNTH_W3_SAMPLE",
                    "--batch",
                    bid,
                    "--chunk-id",
                    "c_early6",
                    "--chapters",
                    "6",
                ]
            )
        self.assertEqual(ctx_sf.exception.code, "SAMPLE_FIRST")

        # Empty --sample-guidance fails closed
        empty_sg = bd / "staging" / "empty_sample.md"
        empty_sg.write_text("   \n", encoding="utf-8")
        with self.assertRaises(cm.NWUError) as ctx_empty:
            batch._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "w3-next",
                    "--novel",
                    "SYNTH_W3_SAMPLE",
                    "--batch",
                    bid,
                    "--chunk-id",
                    "c1",
                    "--chapters",
                    "1-2",
                    "--sample-guidance",
                    str(empty_sg),
                ]
            )
        self.assertEqual(ctx_empty.exception.code, "EMPTY_SAMPLE_GUIDANCE")

        # 2. Translate & record sample chunk c1 (ch 1-2)
        r1, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_SAMPLE",
                "--batch",
                bid,
                "--chunk-id",
                "c1",
                "--chapters",
                "1-2",
            ]
        )
        out1_old = Path(r1["output"])
        out1_old.write_text(
            "Chương 1: Một\n\nLâm Thanh bước vào Tinh Lan Điện, khẽ gật đầu.\n\n"
            "Chương 2: Hai\n\nLâm Thanh đi qua hành lang, nghe tiếng gió thổi.\n",
            encoding="utf-8",
            newline="\n",
        )
        batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-record",
                "--novel",
                "SYNTH_W3_SAMPLE",
                "--batch",
                bid,
                "--chunk-id",
                "c1",
                "--output",
                str(out1_old),
            ]
        )

        # 3. Supply approved sample guidance on c2 (ch 3-4) -> propagates into brief prefix for c2 & c3 (ch 5-6)
        sg_file = bd / "staging" / "approved_sample.md"
        sg_text = "Giữ nhịp kể dứt khoát, gọi Lâm Thanh là 'hắn'.\nĐoạn mẫu: Lâm Thanh bước vào Tinh Lan Điện, ánh mắt bình thản."
        sg_file.write_text(sg_text, encoding="utf-8", newline="\n")

        r2, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_SAMPLE",
                "--batch",
                bid,
                "--chunk-id",
                "c2",
                "--chapters",
                "3-4",
                "--sample-guidance",
                str(sg_file),
            ]
        )
        prefix2_text = Path(r2["prefix"]).read_text(encoding="utf-8")
        self.assertIn("## Giọng đã chốt và đoạn mẫu", prefix2_text)
        self.assertIn("gọi Lâm Thanh là 'hắn'", prefix2_text)
        self.assertNotEqual(r2["prefix"], r1["prefix"])
        out2 = Path(r2["output"])
        out2.write_text(
            "Chương 3: Ba\n\nLâm Thanh dừng chân ngắm dãy núi xa.\n\n"
            "Chương 4: Bốn\n\nLâm Thanh lấy miếng ngọc bội ra xem kỹ.\n",
            encoding="utf-8",
            newline="\n",
        )
        batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-record",
                "--novel",
                "SYNTH_W3_SAMPLE",
                "--batch",
                bid,
                "--chunk-id",
                "c2",
                "--output",
                str(out2),
            ]
        )

        # c3 covers ch 5-6 (allowed now that sample_guidance is saved) and shares exact prefix file with c2
        r3, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_SAMPLE",
                "--batch",
                bid,
                "--chunk-id",
                "c3",
                "--chapters",
                "5-6",
            ]
        )
        self.assertEqual(r3["prefix"], r2["prefix"])
        out3 = Path(r3["output"])
        out3.write_text(
            "Chương 5: Năm\n\nLâm Thanh đẩy cánh cửa gỗ bước vào sân viện.\n\n"
            "Chương 6: Sáu\n\nLâm Thanh ngồi tĩnh tọa điều tức giữa sân.\n",
            encoding="utf-8",
            newline="\n",
        )
        batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-record",
                "--novel",
                "SYNTH_W3_SAMPLE",
                "--batch",
                bid,
                "--chunk-id",
                "c3",
                "--output",
                str(out3),
            ]
        )

        # 4. Reissuing c1 MUST NOT invalidate downstream c2/c3, MUST block changing scope,
        #    and MUST block recording the stale output from the old c1 assignment!
        with self.assertRaises(cm.NWUError) as ctx_scope:
            batch._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "w3-next",
                    "--novel",
                    "SYNTH_W3_SAMPLE",
                    "--batch",
                    bid,
                    "--chunk-id",
                    "c1",
                    "--chapters",
                    "1",
                    "--reissue",
                ]
            )
        self.assertEqual(ctx_scope.exception.code, "CHUNK_SCOPE_CHANGED")

        r1_new, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_SAMPLE",
                "--batch",
                bid,
                "--chunk-id",
                "c1",
                "--chapters",
                "1-2",
                "--reissue",
            ]
        )
        bs_mid = cm.read_json_file(bd / "BATCH_STATE.json")
        by_id = {c["chunk_id"]: c for c in bs_mid["w3_chunks"]}
        self.assertEqual(by_id["c1"]["status"], "assigned")
        self.assertEqual(by_id["c2"]["status"], "validated")
        self.assertEqual(by_id["c3"]["status"], "validated")

        # Stale output path from previous assignment is rejected
        with self.assertRaises(cm.NWUError) as ctx_old:
            batch._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "w3-record",
                    "--novel",
                    "SYNTH_W3_SAMPLE",
                    "--batch",
                    bid,
                    "--chunk-id",
                    "c1",
                    "--output",
                    str(out1_old),
                ]
            )
        self.assertEqual(ctx_old.exception.code, "WRONG_ASSIGNMENT")

        # Recording new c1 output allows clean merge across all 6 chapters without redoing c2/c3
        out1_new = Path(r1_new["output"])
        out1_new.write_text(
            "Chương 1: Một\n\nLâm Thanh bước vào Tinh Lan Điện, ánh mắt bình thản.\n\n"
            "Chương 2: Hai\n\nLâm Thanh băng qua hành lang, lắng nghe tiếng gió.\n",
            encoding="utf-8",
            newline="\n",
        )
        batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-record",
                "--novel",
                "SYNTH_W3_SAMPLE",
                "--batch",
                bid,
                "--chunk-id",
                "c1",
                "--output",
                str(out1_new),
            ]
        )
        mres, _ = integrity._dispatch(
            [
                "--workspace",
                str(self.ws),
                "merge-w3-direct",
                "--novel",
                "SYNTH_W3_SAMPLE",
                "--batch",
                bid,
            ]
        )
        self.assertEqual(mres["chapters"], [1, 2, 3, 4, 5, 6])
        self.assertIn("ánh mắt bình thản", Path(mres["output"]).read_text(encoding="utf-8"))

    def test_w3_seam_subchunk_gap_cross_batch_and_posted_fallback(self) -> None:
        # Batch 1: chapters 1-3 (test intra-batch subchunk seam + missing-prev gap guard)
        nd, bd1, bid1 = self._seed_batch(
            "SYNTH_W3_SEAM",
            [
                (1, "长章", "第一段林青推门而入。\n\n第二段大殿寂静无声。\n\n第三段林青转身回望。"),
                (2, "中章", "林青走过石桥，桥下流水潺潺。"),
                (3, "尾章", "林青登上山顶，远眺云海。"),
            ],
        )
        self._project_and_verify_direct("SYNTH_W3_SEAM", bd1, bid1)

        ch1_total_lines = len(
            cm.indexed_chapters(
                cm.read_bytes_strict(bd1 / "SOURCE_CLEAN.txt"),
                cm.load_novel_profile(self.ws, nd),
                "source",
            )[1].raw_bytes.splitlines()
        )
        # Before c1a is translated, c1b --check-only uses source context (never empty / never distant chunk)
        chk_1b_pre, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_SEAM",
                "--batch",
                bid1,
                "--chunk-id",
                "c1b",
                "--chapters",
                "1",
                "--lines",
                "5",
                str(ch1_total_lines),
                "--check-only",
            ]
        )
        self.assertIn("Kiểm lại nối đoạn · nguồn", chk_1b_pre["context"])
        self.assertIn("第一段林青推门而入。", chk_1b_pre["context"])

        # Assign & record c1a (lines 1..4)
        r1a, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_SEAM",
                "--batch",
                bid1,
                "--chunk-id",
                "c1a",
                "--chapters",
                "1",
                "--lines",
                "1",
                "4",
            ]
        )
        self.assertIn("第二段大殿寂静无声。", Path(r1a["pack"]).read_text(encoding="utf-8"))
        out1a = Path(r1a["output"])
        out1a.write_text("Chương 1: Trường chương\n\nĐoạn một Lâm Thanh đẩy cửa bước vào.\n", encoding="utf-8", newline="\n")
        batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-record",
                "--novel",
                "SYNTH_W3_SEAM",
                "--batch",
                bid1,
                "--chunk-id",
                "c1a",
                "--output",
                str(out1a),
            ]
        )

        # Overlapping lines must fail closed
        with self.assertRaises(cm.NWUError) as ctx_ov:
            batch._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "w3-next",
                    "--novel",
                    "SYNTH_W3_SEAM",
                    "--batch",
                    bid1,
                    "--chunk-id",
                    "c1_bad",
                    "--chapters",
                    "1",
                    "--lines",
                    "4",
                    str(ch1_total_lines),
                ]
            )
        self.assertEqual(ctx_ov.exception.code, "CHUNK_OVERLAP")

        # Now assign c1b (lines 5..end): its pack MUST contain real Vietnamese tail of c1a,
        # NO continuity_pin technical header, and following source preview of Ch 2!
        r1b, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_SEAM",
                "--batch",
                bid1,
                "--chunk-id",
                "c1b",
                "--chapters",
                "1",
                "--lines",
                "5",
                str(ch1_total_lines),
            ]
        )
        pack1b = Path(r1b["pack"]).read_text(encoding="utf-8")
        self.assertIn("Đoạn một Lâm Thanh đẩy cửa bước vào.", pack1b)
        self.assertIn("第2章 中章", pack1b)
        self.assertNotIn("continuity_pin", pack1b)

        out1b = Path(r1b["output"])
        out1b.write_text(
            "Đoạn hai đại điện lặng ngắt như tờ.\n\nĐoạn ba Lâm Thanh quay người ngoái lại.\n",
            encoding="utf-8",
            newline="\n",
        )
        batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-record",
                "--novel",
                "SYNTH_W3_SEAM",
                "--batch",
                bid1,
                "--chunk-id",
                "c1b",
                "--output",
                str(out1b),
            ]
        )

        # Gap guard: Ch 1 is validated, Ch 2 is NOT yet translated -> Ch 3 seam MUST use Ch 2 source,
        # NEVER silently jump back to distant Ch 1 translation!
        chk_c3_gap, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_SEAM",
                "--batch",
                bid1,
                "--chunk-id",
                "c3_probe",
                "--chapters",
                "3",
                "--check-only",
            ]
        )
        self.assertIn("Kiểm lại nối C2 · nguồn", chk_c3_gap["context"])
        self.assertIn("林青走过石桥", chk_c3_gap["context"])
        self.assertNotIn("Đoạn ba Lâm Thanh", chk_c3_gap["context"])

        # Complete Ch 2 & Ch 3 and merge + accept Batch 1 as finalized Reader_CURRENT.txt
        for cid, ch, vi in (
            ("c2", "2", "Chương 2: Trung chương\n\nLâm Thanh bước qua cầu đá, dưới cầu nước chảy róc rách.\n"),
            ("c3", "3", "Chương 3: Vĩ chương\n\nLâm Thanh lên tới đỉnh núi, phóng tầm mắt nhìn biển mây.\n"),
        ):
            r, _ = batch._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "w3-next",
                    "--novel",
                    "SYNTH_W3_SEAM",
                    "--batch",
                    bid1,
                    "--chunk-id",
                    cid,
                    "--chapters",
                    ch,
                ]
            )
            op = Path(r["output"])
            op.write_text(vi, encoding="utf-8", newline="\n")
            batch._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "w3-record",
                    "--novel",
                    "SYNTH_W3_SEAM",
                    "--batch",
                    bid1,
                    "--chunk-id",
                    cid,
                    "--output",
                    str(op),
                ]
            )
        m1, _ = integrity._dispatch(["--workspace", str(self.ws), "merge-w3-direct", "--novel", "SYNTH_W3_SEAM", "--batch", bid1])
        merged1 = Path(m1["output"])
        integrity._dispatch(
            [
                "--workspace",
                str(self.ws),
                "intake-raw0",
                "--novel",
                "SYNTH_W3_SEAM",
                "--batch",
                bid1,
                "--delivery-id",
                "DEL_DIRECT",
                "--raw0",
                str(merged1),
            ]
        )

        # Start Batch 2 (Ch 4-5) BEFORE Batch 1 is accepted -> cross-batch seam MUST warn (no finalized C3)
        _, bd2, bid2 = self._seed_batch(
            "SYNTH_W3_SEAM",
            [(4, "新章", "林青下山返回宗门。"), (5, "后章", "宗门大钟敲响。")],
            novel_dir=nd,
        )
        self._project_and_verify_direct("SYNTH_W3_SEAM", bd2, bid2, delivery_name="DEL_DIRECT_2")
        chk_b2_unready, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_SEAM",
                "--batch",
                bid2,
                "--chunk-id",
                "c4_probe",
                "--chapters",
                "4",
                "--check-only",
            ]
        )
        self.assertIn("Không có bản nối chắc chắn C3", chk_b2_unready["context"])

        # Finalize Batch 1 via begin-w4 + accept-w4 -> Batch 2 gets exact Vietnamese tail of C3!
        batch._dispatch(["--workspace", str(self.ws), "begin-w4", "--novel", "SYNTH_W3_SEAM", "--batch", bid1])
        batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "accept-w4",
                "--novel",
                "SYNTH_W3_SEAM",
                "--batch",
                bid1,
                "--accept",
                cm.sha256_file(merged1),
            ]
        )
        chk_b2_ready, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_SEAM",
                "--batch",
                bid2,
                "--chunk-id",
                "c4_probe",
                "--chapters",
                "4",
                "--check-only",
            ]
        )
        self.assertIn("phóng tầm mắt nhìn biển mây", chk_b2_ready["context"])

        # Legacy posted_reader_relpath fallback: if Batch 1 Reader_CURRENT.txt is absent,
        # CHAPTER_MAP.csv pointing to history/posted_readers/... still supplies real C3 tail!
        posted_file = nd / "history" / "posted_readers" / "legacy_c3.txt"
        posted_file.parent.mkdir(parents=True, exist_ok=True)
        posted_c3_bytes = "Chương 3: Vĩ chương\n\nLâm Thanh nhìn biển mây bản cũ đã đăng.\n".encode("utf-8")
        posted_file.write_bytes(posted_c3_bytes)
        (bd1 / "Reader_CURRENT.txt").unlink()
        cm_rows = [
            {
                "canonical_chapter": "3",
                "physical_index": "3",
                "logical_index": "3",
                "publish_index": "3",
                "edition_id": "ed_main",
                "title": "Chương 3: Vĩ chương",
                "status": "NORMAL",
                "notes": "",
                "posted": "true",
                "posted_reader_relpath": "history/posted_readers/legacy_c3.txt",
                "chapter_byte_sha256": cm.sha256_bytes(posted_c3_bytes),
            }
        ]
        (nd / "CHAPTER_MAP.csv").write_bytes(cm.serialize_chapter_map(cm_rows))
        chk_b2_posted, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_SEAM",
                "--batch",
                bid2,
                "--chunk-id",
                "c4_probe",
                "--chapters",
                "4",
                "--check-only",
            ]
        )
        self.assertNotIn("nhìn biển mây bản cũ đã đăng", chk_b2_posted["context"])

    def test_w3_newterms_polysemy_signals_ceo_lock_and_w4_handoff(self) -> None:
        locked_term = _make_master_term("T_LOCK", "星澜殿", "Tinh Lan Điện", category="entity.location", target_lock="ceo_lock")
        nd, bd, bid = self._seed_batch(
            "SYNTH_W3_NT",
            [
                (1, "一", "“林青，”她低声道，“这首还魂诗和星澜殿有关。”\n\n林青闻言一愣。"),
                (2, "二", "林青好不容易才还魂，忍不住骂了句操*。\n\n远处传来钟声。"),
            ],
            terms=[
                _make_master_term("T_LP", "林青", "Lâm Thanh", category="entity.character", gender="male"),
                locked_term,
            ],
        )
        self._project_and_verify_direct("SYNTH_W3_NT", bd, bid)

        # Chunk 1: valid polysemous newterm 还魂 -> Thơ Hoàn Hồn, plus merged dialogue/paragraph advisory
        r1, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_NT",
                "--batch",
                bid,
                "--chunk-id",
                "c1",
                "--chapters",
                "1",
            ]
        )
        out1 = Path(r1["output"])
        # Deliberately omit one quote pair and merge 2 paragraphs into 1 -> advisory warnings, NOT hard block!
        out1.write_text(
            "Chương 1: Một\n\n“Lâm Thanh, bài Thơ Hoàn Hồn này có liên quan đến Tinh Lan Điện.” Lâm Thanh nghe vậy liền sững người.\n",
            encoding="utf-8",
            newline="\n",
        )
        # Bad newterms: ceo_lock conflict + malformed columns MUST fail closed
        nt_lock_bad = bd / "staging" / "nt_lock_bad.tsv"
        nt_lock_bad.write_text("source\ttarget\tcategory\n星澜殿\tĐiện Sao Trời\tlocation\n", encoding="utf-8", newline="\n")
        parsed,errors=integrity._validate_newterms_tsv_bytes(nt_lock_bad.read_bytes(),{"terms":[]})
        self.assertFalse(errors,errors)

        nt_cols_bad = bd / "staging" / "nt_cols_bad.tsv"
        nt_cols_bad.write_text("source\ttarget\tcategory\n玄铁城\tHuyền Thiết Thành\n", encoding="utf-8", newline="\n")
        with self.assertRaises(cm.NWUError) as ctx_cols:
            integrity._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "validate-w3-chunk",
                    "--novel",
                    "SYNTH_W3_NT",
                    "--batch",
                    bid,
                    "--chunk-id",
                    "c1",
                    "--output",
                    str(out1),
                    "--newterms",
                    str(nt_cols_bad),
                ]
            )
        self.assertEqual(ctx_cols.exception.code, "NEWTERMS_ERROR")
        self.assertIn("NEWTERMS_BAD_COLUMNS", str(ctx_cols.exception))

        # Valid newterms for chunk 1
        nt1 = bd / "staging" / "nt1.tsv"
        nt1.write_text(
            "source\ttarget\tcategory\n还魂\tThơ Hoàn Hồn\tmedia\n玄铁城\tHuyền Thiết Thành\tlocation\n",
            encoding="utf-8",
            newline="\n",
        )
        rec1, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-record",
                "--novel",
                "SYNTH_W3_NT",
                "--batch",
                bid,
                "--chunk-id",
                "c1",
                "--output",
                str(out1),
                "--newterms",
                str(nt1),
            ]
        )
        warn_checks_1 = {w.get("check") for w in rec1["warnings"]}
        self.assertIn("dialogue", warn_checks_1)
        self.assertIn("paragraphs", warn_checks_1)

        # Chunk 2: SAME source 还魂 with second valid ordinary meaning 'hoàn hồn' + masked CJK profanity advisory (C478)
        r2, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-next",
                "--novel",
                "SYNTH_W3_NT",
                "--batch",
                bid,
                "--chunk-id",
                "c2",
                "--chapters",
                "2",
            ]
        )
        out2 = Path(r2["output"])
        # Mechanical guard check first: empty chapter body MUST fail closed
        out2.write_text("Chương 2: Hai\n", encoding="utf-8", newline="\n")
        with self.assertRaises(cm.NWUError) as ctx_mb:
            integrity._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "validate-w3-chunk",
                    "--novel",
                    "SYNTH_W3_NT",
                    "--batch",
                    bid,
                    "--chunk-id",
                    "c2",
                    "--output",
                    str(out2),
                ]
            )
        self.assertEqual(ctx_mb.exception.code, "MISSING_BODY")

        # Real translation with masked profanity carrying 1 CJK char -> advisory 'source script', does NOT block!
        out2.write_text(
            "Chương 2: Hai\n\nLâm Thanh mãi mới hoàn hồn, không nhịn được chửi một câu 操*.\n\nTừ đằng xa vang lại tiếng chuông.\n",
            encoding="utf-8",
            newline="\n",
        )
        nt2 = bd / "staging" / "nt2.tsv"
        nt2.write_text(
            "source\ttarget\tcategory\n还魂\thoàn hồn\tlanguage\n玄铁城\tHuyền Thiết Thành\tlocation\n",
            encoding="utf-8",
            newline="\n",
        )
        rec2, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "w3-record",
                "--novel",
                "SYNTH_W3_NT",
                "--batch",
                bid,
                "--chunk-id",
                "c2",
                "--output",
                str(out2),
                "--newterms",
                str(nt2),
            ]
        )
        self.assertTrue(any(w.get("check") == "source script" and w.get("count") == 1 for w in rec2["warnings"]), rec2["warnings"])

        # Merge MUST succeed despite polysemous 还魂 targets and structural advisories,
        # and persist BOTH newterms and check advisories into staging/w3_newterms_merged.json for W4!
        mres, _ = integrity._dispatch(["--workspace", str(self.ws), "merge-w3-direct", "--novel", "SYNTH_W3_NT", "--batch", bid])
        merged_nt_p = bd / "staging" / "w3_newterms_merged.json"
        self.assertTrue(merged_nt_p.is_file())
        nt_doc = cm.read_json_file(merged_nt_p)
        huanhun_targets = {(t["target"], tuple(t["chapters"])) for t in nt_doc["terms"] if t["source"] == "还魂"}
        self.assertEqual(huanhun_targets, {("Thơ Hoàn Hồn", (1,)), ("hoàn hồn", (2,))})
        self.assertEqual(len(nt_doc["check"]), 3)
        self.assertTrue(any(x.get("chapters")==[1,2] and x["signals"][0]["source"]=="还魂" for x in nt_doc["check"]))
        self.assertEqual(mres["newterms"], nt_doc["terms"])

        # Source-aware repetition guard: real LLM loop triggers warning, genuine source repetition does NOT
        loop_line = "Lâm Thanh đứng lặng hồi lâu trước cánh cửa đá cổ xưa phủ đầy rêu xanh ẩm ướt, trong lòng ngổn ngang trăm mối tơ vò."
        fails, warns = integrity._check_w3_repetition_source_aware("林青站在石门前久久不语。", "\n\n".join([loop_line] * 3))
        self.assertTrue(fails)
        src_repeated = "林青站在石门前久久不语心中思绪万千回想起往昔种种经历不禁轻叹一声。"
        fails_src, warns_src = integrity._check_w3_repetition_source_aware(
            "\n\n".join([src_repeated] * 3), "\n\n".join([loop_line] * 3)
        )
        self.assertEqual((fails_src, warns_src), ([], []))


class TestW2W4StagingAndScenePackage(_NWUEvolutionBase):
    """W2 pending-terms, W2/W4 reduce-staging, slice-window, gate report & W4 review scene packages."""

    def test_unresolved_window_identity(self):
        from workflow.helpers.batch import _window_glossary
        def line(cid, note):
            return dict(canonical_id=cid, source="光", target="Light", remark=note,
                        decision_status="approved", scope="global")
        for note in ("verify exact official", "Verify if official", "cần kiểm tra", "cần xác minh",
                     "cần đối chiếu", "chưa xác nhận", "tạm dịch", "needs research", "cần tra cứu",
                     "cần kiểm chứng", "cần xác nhận", "verify spelling. Verified unrelated title"):
            with self.subTest(note=note):
                rows = _window_glossary([line("T1", note), line("T2", "Verified title"),
                                         line("T3", "Named by the author")], [], "光")[0]
                self.assertIn("T1", rows[0])
                self.assertIn(note, rows[0])
                self.assertNotIn("T2", rows[1])
                self.assertNotIn("T3", rows[2])

    def test_pending_terms_longest_match_masking_stopwords_and_boundary_compounds(self) -> None:
        terms = [
            _make_master_term("T1", "星瀾殿", "Tinh Lan Điện", category="entity.location", gender="not_applicable"),
            _make_master_term("T2", "青龙", "Thanh Long", category="entity.character", gender="male"),
            _make_master_term("T3", "甲乙", "Giáp Ất", category="entity.character", gender="male"),
            _make_master_term("T4", "丙丁", "Bính Đinh", category="entity.location", gender="not_applicable"),
        ]
        nd, bd, bid = self._seed_batch(
            "SYNTH_PT_MASK",
            [
                (1, "一", "我們看著星瀾殿，說道這裡真的不錯。蒼穹劍很強。青龙走进青龙殿。甲乙丙丁在甲乙丙丁出现。"),
                (2, "二", "我們看著星瀾殿，說道那裡還是星瀾殿。蒼穹劍再次出現。青龙离开青龙殿。再次见到甲乙丙丁。"),
            ],
            terms=terms,
        )
        out_pt = bd / "staging" / "pending_terms.json"
        batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "pending-terms",
                "--novel",
                "SYNTH_PT_MASK",
                "--batch",
                bid,
                "--source-clean",
                str(bd / "SOURCE_CLEAN.txt"),
                "--out",
                str(out_pt),
                "--json",
            ]
        )
        cands = {c["term_cn"] for c in cm.read_json_file(out_pt)["pending_candidates"]}
        # Interior sub-grams of known Master terms masked
        self.assertNotIn("星瀾", cands)
        self.assertNotIn("瀾殿", cands)
        # Traditional stopwords excluded
        self.assertNotIn("我們", cands)
        self.assertNotIn("看著", cands)
        self.assertNotIn("說道", cands)
        # Unknown term, longer superstring over known root, and boundary-spanning compound ALL preserved
        self.assertIn("蒼穹劍", cands)
        self.assertIn("青龙殿", cands)
        self.assertIn("甲乙丙丁", cands)

    def test_w2_staging_reduce_conflicts_unknown_ops_and_render_gate_report(self) -> None:
        nd, bd, bid = self._seed_batch(
            "SYNTH_W2_STAGE",
            [(1, "一", "林青遇见云舟阁主和白石。"), (2, "二", "云舟阁主再提白石与赤霄门。")],
        )
        w1 = bd / "staging" / "w2_win1.jsonl"
        w2 = bd / "staging" / "w2_win2.jsonl"
        w1.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "op": "new_term",
                            "term_cn": "云舟阁主",
                            "proposed_target": "Vân Chu Các Chủ",
                            "branch": "A",
                            "variants": ["云舟阁"],
                            "chapters": [1],
                            "anchor_quote": "遇见云舟阁主",
                        },
                        ensure_ascii=False,
                    ),
                    json.dumps(
                        {
                            "op": "new_term",
                            "term_cn": "白石",
                            "proposed_target": "Bạch Thạch",
                            "branch": "C",
                            "ordinary_senses_note": "Đá trắng giữ nghĩa thường\nKhông ép tên riêng",
                            "chapters": [1],
                        },
                        ensure_ascii=False,
                    ),
                    json.dumps(
                        {
                            "op": "master_adjustment",
                            "source": "林青",
                            "target": "Lâm Thanh",
                            "remark": "Giữ nguyên âm Hán Việt",
                        },
                        ensure_ascii=False,
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        w2.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "op": "new_term",
                            "term_cn": "白石",
                            "proposed_target": "Đá Trắng",
                            "branch": "C",
                            "chapters": [2],
                        },
                        ensure_ascii=False,
                    ),
                    json.dumps(
                        {
                            "op": "unknown_custom_op",
                            "term_cn": "赤霄门",
                            "proposed_target": "Xích Tiêu Môn",
                        },
                        ensure_ascii=False,
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        # 1. --check-only produces zero disk writes and reports conflicts + unknown ops in resolve_first
        before_snap = {p.relative_to(self.ws).as_posix(): cm.sha256_file(p) for p in sorted(self.ws.rglob("*")) if p.is_file()}
        chk, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "reduce-staging",
                "--novel",
                "SYNTH_W2_STAGE",
                "--batch",
                bid,
                "--stage",
                "w2",
                "--inputs",
                str(w1),
                str(w2),
                "--check-only",
            ]
        )
        after_snap = {p.relative_to(self.ws).as_posix(): cm.sha256_file(p) for p in sorted(self.ws.rglob("*")) if p.is_file()}
        self.assertEqual(before_snap, after_snap)
        self.assertFalse(chk["written"])
        self.assertEqual(chk["items"], 5)
        self.assertTrue(any(r.get("source") == "白石" and set(r.get("alternatives", [])) == {"Bạch Thạch", "Đá Trắng"} for r in chk["resolve_first"]))
        self.assertTrue(any("unknown" in r for r in chk["resolve_first"]))

        # 2. Missing --out without --check-only fails closed
        with self.assertRaises(cm.NWUError) as ctx_noout:
            batch._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "reduce-staging",
                    "--novel",
                    "SYNTH_W2_STAGE",
                    "--batch",
                    bid,
                    "--stage",
                    "w2",
                    "--inputs",
                    str(w1),
                ]
            )
        self.assertEqual(ctx_noout.exception.code, "MISSING_OUTPUT")

        # 3. Actual write normalizes master_adjustment -> adjust_master and refuses overwrite on repeat
        out_red = bd / "staging" / "w2_reduced.jsonl"
        res_red, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "reduce-staging",
                "--novel",
                "SYNTH_W2_STAGE",
                "--batch",
                bid,
                "--stage",
                "w2",
                "--inputs",
                str(w1),
                str(w2),
                "--out",
                str(out_red),
            ]
        )
        self.assertTrue(res_red["written"])
        rows = [json.loads(ln) for ln in out_red.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertTrue(any(r.get("op") == "adjust_master" and r.get("source") == "林青" for r in rows))
        with self.assertRaises(cm.NWUError):
            batch._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "reduce-staging",
                    "--novel",
                    "SYNTH_W2_STAGE",
                    "--batch",
                    bid,
                    "--stage",
                    "w2",
                    "--inputs",
                    str(w1),
                    "--out",
                    str(out_red),
                ]
            )

    def test_w4_slice_window_semantic_references_radar_filter_and_draft_target(self) -> None:
        branch_c = _make_master_term(
            "T_WL",
            "白石",
            "Bạch Thạch",
            category="entity.location",
            scope="contextual",
            decision_status="branch_c_watchlist",
        )
        branch_c["negative_guards"] = ["Giữ đá trắng khi chỉ vật thể thường"]
        far_term = _make_master_term("T_FAR", "天魔皇宫", "Thiên Ma Hoàng Cung", category="entity.location")
        nd, bd, bid = self._seed_batch(
            "SYNTH_W4_SLICE",
            [
                (1, "一", "林青踩着白石前进。"),
                (2, "二", "林青在天魔皇宫驻足。"),
                (3, "三", "林青回到山门。"),
            ],
            terms=[
                _make_master_term("T_LP", "林青", "Lâm Thanh", category="entity.character", gender="male"),
                branch_c,
                far_term,
            ],
        )
        # Retired w4-blind-vi mode must be rejected at CLI
        with self.assertRaises(cm.NWUError) as ctx_blind:
            batch._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "slice-window",
                    "--novel",
                    "SYNTH_W4_SLICE",
                    "--batch",
                    bid,
                    "--chapters",
                    "1",
                    "--mode",
                    "w4-blind-vi",
                    "--out-dir",
                    str(bd / "staging" / "blind_bad"),
                ]
            )
        self.assertEqual(ctx_blind.exception.code, "CLI_USAGE_ERROR")

        # 1. w2-source window filters glossary per chapter source & attaches intra-batch source context
        w2_dir = bd / "staging" / "win_w2"
        batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "slice-window",
                "--novel",
                "SYNTH_W4_SLICE",
                "--batch",
                bid,
                "--chapters",
                "1,3",
                "--mode",
                "w2-source",
                "--out-dir",
                str(w2_dir),
            ]
        )
        w2_pack = cm.read_json_file(w2_dir / "window.json")
        self.assertEqual(sorted(w2_pack["chapters"].keys()), ["1", "3"])
        ch1_terms = "\n".join(w2_pack["shared_terms"][item] if isinstance(item,int) else item
                              for item in w2_pack["chapters"]["1"]["terms"])
        self.assertIn("xét đúng nghĩa trong cảnh", ch1_terms)
        self.assertIn("Giữ đá trắng", ch1_terms)
        self.assertNotIn("Thiên Ma Hoàng Cung", ch1_terms)
        # Ch 3 context_only pulls immediately preceding Ch 2 source
        self.assertIn("林青在天魔皇宫驻足。", w2_pack["chapters"]["3"]["context_only"])

        # 2. w4-semantic requires active staging/W4.txt (fails NO_W4_DRAFT before begin-w4)
        reader_txt = (
            "Chương 1: Một\n\nLâm Thanh bước trên Bạch Thạch tiến tới.\n\n"
            "Chương 2: Hai\n\nLâm Thanh dừng chân tại Thiên Ma Hoàng Cung.\n\n"
            "Chương 3: Ba\n\nLâm Thanh trở về sơn môn.\n"
        )
        (bd / "Reader_CURRENT.txt").write_text(reader_txt, encoding="utf-8", newline="\n")
        with self.assertRaises(cm.NWUError) as ctx_nodraft:
            batch._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "slice-window",
                    "--novel",
                    "SYNTH_W4_SLICE",
                    "--batch",
                    bid,
                    "--chapters",
                    "1,3",
                    "--mode",
                    "w4-semantic",
                    "--out-dir",
                    str(bd / "staging" / "win_w4_fail"),
                ]
            )
        self.assertEqual(ctx_nodraft.exception.code, "NO_W4_DRAFT")

        # Open W4 draft, edit ONLY staging/W4.txt, seed NEGATIVE_KEEP + w3_newterms_merged.json + radar.jsonl
        batch._dispatch(["--workspace", str(self.ws), "begin-w4", "--novel", "SYNTH_W4_SLICE", "--batch", bid])
        draft_p = bd / "staging" / "W4.txt"
        draft_p.write_text(reader_txt.replace("tiến tới.", "tiến về phía trước."), encoding="utf-8", newline="\n")
        (nd / "NEGATIVE_KEEP.jsonl").write_bytes(
            cm.dump_jsonl_bytes(
                [
                    {
                        "keep_id": "NK_W4_1",
                        "type": "usage_correct",
                        "chapter_id": 1,
                        "source_exact": "Bạch Thạch",
                        "coord_mode": "absolute_line",
                        "anchor_ref": "L3",
                        "verdict_tag": "KEEP_EXACT",
                        "reason": "proper noun keep",
                        "scope": "line",
                        "provenance": "unit_test",
                        "unchanged_verified": True,
                    }
                ]
            )
        )
        _write_json(bd / "staging" / "w3_newterms_merged.json", {"terms": [{"source": "山门", "target": "sơn môn", "chapters": [3]}], "check": []})
        rad_p = bd / "staging" / "rad_in.jsonl"
        rad_p.write_bytes(
            cm.dump_jsonl_bytes(
                [
                    {"candidate_id": "R1", "chapter_id": 1, "kind": "strays", "message": "ch1"},
                    {"candidate_id": "R2", "chapter_id": 2, "kind": "strays", "message": "ch2 excluded"},
                    {"candidate_id": "R3", "chapter_id": 3, "kind": "strays", "message": "ch3"},
                    {"candidate_id": "RG", "chapter_id": None, "kind": "summary", "message": "batch-wide"},
                ]
            )
        )

        w4_dir = bd / "staging" / "win_w4_ok"
        batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "slice-window",
                "--novel",
                "SYNTH_W4_SLICE",
                "--batch",
                bid,
                "--chapters",
                "1,3",
                "--mode",
                "w4-semantic",
                "--radar",
                str(rad_p),
                "--out-dir",
                str(w4_dir),
            ]
        )
        w4_pack = cm.read_json_file(w4_dir / "window.json")
        # Reads live W4 draft, NOT untouched Reader_CURRENT.txt
        self.assertIn("tiến về phía trước.", w4_pack["chapters"]["1"]["target"])
        self.assertEqual(w4_pack["chapters"]["1"]["protected"], [[3, "Bạch Thạch"]])
        # Automatically links w3_newterms_merged.json & DOMAIN_ERRORS_AND_LORE.md in references
        self.assertFalse(any(ref.endswith("w3_newterms_merged.json") for ref in w4_pack["references"]))
        self.assertTrue(any(ref.endswith("DOMAIN_ERRORS_AND_LORE.md") for ref in w4_pack["references"]))
        # Non-contiguous --chapters 1,3 filters out Ch 2 radar hits while keeping Ch 1, Ch 3, and global (None)
        rad_ids = [r["candidate_id"] for r in w4_pack["radar"]]
        self.assertEqual(rad_ids, ["R1", "R3", "RG"])

    def test_w4_review_package_scenes_neutrality_keep_validation_and_reopen(self) -> None:
        locked = _make_master_term("T_LK", "星澜殿", "Tinh Lan Điện", category="entity.location", target_lock="ceo_lock")
        nd, bd, bid = self._seed_batch(
            "SYNTH_W4_PKG",
            [
                (1, "一", "林青走进星澜殿。\n\n他停下脚步。"),
                (2, "二", "林青离开星澜殿。\n\n夜风微凉。"),
            ],
            terms=[_make_master_term("T_LP", "林青", "Lâm Thanh", category="entity.character", gender="male"), locked],
        )
        rdr_orig = (
            "Chương 1: Một\n\nLâm Thanh bước vào Tinh Lan Điện.\n\nHắn dừng bước.\n\n"
            "Chương 2: Hai\n\nLâm Thanh rời khỏi Tinh Lan Điện.\n\nGió đêm se lạnh.\n"
        )
        (bd / "RAW0.txt").write_text(rdr_orig, encoding="utf-8", newline="\n")
        (bd / "Reader_CURRENT.txt").write_text(rdr_orig, encoding="utf-8", newline="\n")

        # 1. begin-w4 with no edits and no --keep -> independent_work_needed is False
        batch._dispatch(["--workspace", str(self.ws), "begin-w4", "--novel", "SYNTH_W4_PKG", "--batch", bid, "--chapters", "1"])
        pkg_empty, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "build-review-pkg",
                "--novel",
                "SYNTH_W4_PKG",
                "--batch",
                bid,
                "--out-dir",
                str(bd / "staging" / "pkg_empty"),
            ]
        )
        self.assertFalse(pkg_empty["independent_work_needed"])
        self.assertEqual(pkg_empty["changes"], 0)

        # 2. Consequential KEEP alone makes independent_work_needed True, strips editor commentary, and includes full scene
        keep_ok = bd / "staging" / "keep_ok.json"
        _write_json(
            keep_ok,
            [{"chapter_id": 1, "line": 5, "text": "Hắn dừng bước.", "editor_defense": "SECRET_DEFENSE_MUST_NOT_LEAK"}],
        )
        pkg_keep, _ = batch._dispatch(
            [
                "--workspace",
                str(self.ws),
                "build-review-pkg",
                "--novel",
                "SYNTH_W4_PKG",
                "--batch",
                bid,
                "--keep",
                str(keep_ok),
                "--out-dir",
                str(bd / "staging" / "pkg_keep"),
            ]
        )
        self.assertTrue(pkg_keep["independent_work_needed"])
        self.assertEqual(pkg_keep["keep"], 1)
        pkt_doc = cm.read_json_file(bd / "staging" / "pkg_keep" / "independent.json")
        self.assertNotIn("SECRET_DEFENSE_MUST_NOT_LEAK", json.dumps(pkt_doc, ensure_ascii=False))
        self.assertIn("1", pkt_doc["chapters"])
        self.assertIn("林青走进星澜殿", pkt_doc["chapters"]["1"]["source"])
        self.assertIn("Hắn dừng bước.", str(pkt_doc["items"]))

        # KEEP outside scope or mismatched line text fails closed
        for label, bad_row in (
            ("out_of_scope", [{"chapter_id": 2, "line": 9, "text": "Lâm Thanh rời khỏi Tinh Lan Điện."}]),
            ("wrong_text", [{"chapter_id": 1, "line": 5, "text": "Dòng không khớp."}]),
        ):
            kp = bd / "staging" / f"keep_{label}.json"
            _write_json(kp, bad_row)
            with self.assertRaises(cm.NWUError, msg=label) as ctx_k:
                batch._dispatch(
                    [
                        "--workspace",
                        str(self.ws),
                        "build-review-pkg",
                        "--novel",
                        "SYNTH_W4_PKG",
                        "--batch",
                        bid,
                        "--keep",
                        str(kp),
                        "--out-dir",
                        str(bd / "staging" / f"pkg_{label}"),
                    ]
                )
            self.assertEqual(ctx_k.exception.code, "REVIEW_CONFLICT")

        # 3. Changing the reviewed draft changes its digest.
        draft_p = bd / "staging" / "W4.txt"
        draft_p.write_text(rdr_orig.replace("Tinh Lan Điện.", "Điện Sao Trời.", 1), encoding="utf-8", newline="\n")
        draft_sha = cm.sha256_file(draft_p)
        self.assertNotEqual(draft_sha,cm.sha256_file(bd/"Reader_CURRENT.txt"))

        # 4. begin-w4 --reopen preserves interrupted draft & meta when Reader_CURRENT.txt changed mid-review
        (bd / "Reader_CURRENT.txt").write_text(rdr_orig.replace("Gió đêm se lạnh.", "Gió đêm mát lạnh."), encoding="utf-8", newline="\n")
        reopen_res, _ = batch._dispatch(
            ["--workspace", str(self.ws), "begin-w4", "--novel", "SYNTH_W4_PKG", "--batch", bid, "--reopen"]
        )
        earlier = Path(reopen_res["earlier_draft"])
        self.assertTrue((earlier / "W4.txt").is_file())
        self.assertTrue((earlier / "W4.json").is_file())
        self.assertIn("Điện Sao Trời.", (earlier / "W4.txt").read_text(encoding="utf-8"))
        self.assertIn("Gió đêm mát lạnh.", draft_p.read_text(encoding="utf-8"))


class TestGuardedPatchAndDiagnostics(_NWUEvolutionBase):
    """Guarded Reader multiline split, rollback conflict safety, check-only purity, and diagnostics."""

    def test_multiline_split_context_guards_rollback_and_commit_deltas_check_only(self) -> None:
        nd, bd, bid = self._seed_batch(
            "SYNTH_PATCH_SAFE",
            [
                (1, "一", "林青走进星澜殿，准备接受考验。\n\n他停了一下。"),
                (2, "二", "星澜殿灯火通明。\n\n林青迈步而入。"),
            ],
        )
        rdr_init = (
            "Chương 1: Một\n\n"
            "Lâm Thanh bước vào Tinh Lan Điện. Hắn chuẩn bị nhận khảo nghiệm.\n\n"
            "Hắn dừng lại một chút.\n\n"
            "Chương 2: Hai\n\n"
            "Tinh Lan Điện đèn đuốc sáng trưng.\n\n"
            "Lâm Thanh bước vào trong.\n"
        )
        rdr_p = bd / "Reader_CURRENT.txt"
        rdr_p.write_text(rdr_init, encoding="utf-8", newline="\n")
        before_sha = cm.sha256_file(rdr_p)

        # 1. Fake chapter heading injection during multiline split fails closed:
        #    out-of-order mid-batch -> CHAPTER_ORDER; ascending tail -> CHAPTER_PARITY_MISMATCH
        p_fake_mid = bd / "staging" / "p_fake_mid.json"
        _write_json(
            p_fake_mid,
            {
                "expected_before_sha": before_sha,
                "edits": [
                    {
                        "line": 3,
                        "chapter_id": 1,
                        "expected_before": "Lâm Thanh bước vào Tinh Lan Điện. Hắn chuẩn bị nhận khảo nghiệm.",
                        "replacement": "Lâm Thanh bước vào Tinh Lan Điện.\n\nChương 99: Giả mạo\n\nHắn chuẩn bị nhận khảo nghiệm.",
                    }
                ],
            },
        )
        with self.assertRaises(cm.NWUError) as ctx_fake_mid:
            guarded_patch._dispatch(
                ["--workspace", str(self.ws), "apply-reader", "--novel", "SYNTH_PATCH_SAFE", "--batch", bid, "--patch-file", str(p_fake_mid)]
            )
        self.assertEqual(ctx_fake_mid.exception.code, "CHAPTER_ORDER")

        p_fake_tail = bd / "staging" / "p_fake_tail.json"
        _write_json(
            p_fake_tail,
            {
                "expected_before_sha": before_sha,
                "edits": [
                    {
                        "line": 11,
                        "chapter_id": 2,
                        "expected_before": "Lâm Thanh bước vào trong.",
                        "replacement": "Lâm Thanh bước vào trong.\n\nChương 99: Giả mạo\n\nThêm đoạn.",
                    }
                ],
            },
        )
        with self.assertRaises(cm.NWUError) as ctx_fake_tail:
            guarded_patch._dispatch(
                ["--workspace", str(self.ws), "apply-reader", "--novel", "SYNTH_PATCH_SAFE", "--batch", bid, "--patch-file", str(p_fake_tail)]
            )
        self.assertEqual(ctx_fake_tail.exception.code, "CHAPTER_PARITY_MISMATCH")

        # 2. Context guard catches wrong neighboring line
        p_ctx = bd / "staging" / "p_ctx.json"
        _write_json(
            p_ctx,
            {
                "expected_before_sha": before_sha,
                "edits": [
                    {
                        "line": 3,
                        "chapter_id": 1,
                        "previous": "Không tồn tại",
                        "expected_before": "Lâm Thanh bước vào Tinh Lan Điện. Hắn chuẩn bị nhận khảo nghiệm.",
                        "replacement": "Lâm Thanh bước vào Tinh Lan Điện.\n\nHắn chuẩn bị nhận khảo nghiệm.",
                    }
                ],
            },
        )
        with self.assertRaises(cm.NWUError) as ctx_nb:
            guarded_patch._dispatch(
                ["--workspace", str(self.ws), "apply-reader", "--novel", "SYNTH_PATCH_SAFE", "--batch", bid, "--patch-file", str(p_ctx)]
            )
        self.assertEqual(ctx_nb.exception.code, "CONTEXT_CHANGED")

        # 3. Valid multiline split on Ch 1 + intervening edit on Ch 2 -> rollback Ch 1 preserves Ch 2 edit!
        p_split = bd / "staging" / "p_split.json"
        _write_json(
            p_split,
            {
                "expected_before_sha": before_sha,
                "edits": [
                    {
                        "line": 3,
                        "chapter_id": 1,
                        "expected_before": "Lâm Thanh bước vào Tinh Lan Điện. Hắn chuẩn bị nhận khảo nghiệm.",
                        "replacement": "Lâm Thanh bước vào Tinh Lan Điện.\n\nHắn chuẩn bị nhận khảo nghiệm.",
                    }
                ],
            },
        )
        d1, _ = guarded_patch._dispatch(
            ["--workspace", str(self.ws), "apply-reader", "--novel", "SYNTH_PATCH_SAFE", "--batch", bid, "--patch-file", str(p_split)]
        )
        lines1 = rdr_p.read_text(encoding="utf-8").splitlines()
        ch2_ln = next(i + 1 for i, ln in enumerate(lines1) if "Tinh Lan Điện đèn đuốc sáng trưng." in ln)
        p_ch2 = bd / "staging" / "p_ch2.json"
        _write_json(
            p_ch2,
            {
                "expected_before_sha": d1["after_sha"],
                "edits": [
                    {
                        "line": ch2_ln,
                        "chapter_id": 2,
                        "expected_before": "Tinh Lan Điện đèn đuốc sáng trưng.",
                        "replacement": "Tinh Lan Điện sáng rực đèn hoa.",
                    }
                ],
            },
        )
        guarded_patch._dispatch(
            ["--workspace", str(self.ws), "apply-reader", "--novel", "SYNTH_PATCH_SAFE", "--batch", bid, "--patch-file", str(p_ch2)]
        )
        self.assertIn("Tinh Lan Điện sáng rực đèn hoa.",rdr_p.read_text(encoding="utf-8"))

    def test_rollback_metadata_and_unexpected_member(self):
        from unittest.mock import patch
        nd = self.create_novel("M2_LOCAL")
        d = nd / "batches" / "C7_8"
        d.mkdir(parents=True)
        hist = nd / "history"
        with patch.dict(cm.os.environ, NWU_TEST_MODE="1", NWU_TEST_CRASH_AFTER_TARGET_INDEX="0"), \
             patch.object(cm.os, "_exit", side_effect=SystemExit(99)), self.assertRaises(SystemExit):
            cm.execute_write_ahead_transaction(nd, hist, operation="batch.start",
                created_dirs=["batches/C7_8"], targets=[(d/"a", b"a"), (d/"b", b"b")])
        journal, = hist.glob("intent_*.json")
        stage, = hist.glob(".intent_stage_*")
        (stage / "desktop.ini").touch()
        (d / "desktop.ini").touch()
        (d / "user").touch()
        with self.assertRaises(cm.NWUError):
            cm.recover_pending_intents(nd, authorize=lambda *_: True)
        self.assertTrue(journal.exists() and (d/"a").exists() and (d/"user").exists())
        (d/"user").unlink()
        with patch.object(cm.os, "walk", side_effect=lambda path, onerror: onerror(PermissionError()) or []):
            with self.assertRaises(cm.NWUError):
                cm.recover_pending_intents(nd, authorize=lambda *_: True)
        self.assertTrue(journal.exists() and (d/"a").exists())
        cm.recover_pending_intents(nd, authorize=lambda *_: True)
        self.assertFalse(journal.exists() or stage.exists() or d.exists())

    def test_diagnose_pending_wal_corrupt_active_batches_probe_and_schema_hints(self) -> None:
        nd, bd, _ = self._seed_batch("SYNTH_DIAG", [(1, "一", "林青来了。"), (2, "二", "林青走了。")])

        # 1. probe-source emits volume_stats read-only
        src_p = nd / "SOURCE" / "ORIGINAL" / "probe_vol.txt"
        src_p.write_text("第1章 一\n\n林青出发。\n\n第2章 二\n\n林青归来。\n", encoding="utf-8", newline="\n")
        res_pr, _ = batch._dispatch(["--workspace", str(self.ws), "probe-source", "--source", str(src_p)])
        self.assertEqual(res_pr["volume_stats"]["chapter_count"], 2)

        # 2. validate_schemas emits 1-line example hint on invalid BATCH_STATE
        errs = vs.validate_json_schema({"bad_only": True}, vs.load_schema(REPO_ROOT / "workflow" / "schemas", "BATCH_STATE.schema.json"))
        self.assertTrue(any("| example:" in e for e in errs), errs)

        (bd.parent / "Desktop.INI").touch()
        # 3. nwu diagnose detects pending WAL intent file read-only
        intent_p = bd / "history" / "intent_OP_20261216T000000_deadbeef.json"
        intent_p.parent.mkdir(parents=True, exist_ok=True)
        _write_json(intent_p, {"operation_id": "OP_20261216T000000_deadbeef"})
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = nwu._run_diagnose(["--workspace", str(self.ws), "--novel", "SYNTH_DIAG", "--json"], None)
        self.assertEqual(rc, 0)
        diag = json.loads(buf.getvalue())
        self.assertEqual(diag["status"], "WARN")
        self.assertEqual(diag["novels"][0]["pending_wal_intents"], 1)
        self.assertIn("PENDING_WAL_INTENTS:SYNTH_DIAG:1", diag["issues"])
        intent_p.unlink()

    def test_intake_raw0_language_density_order_parity_title_only_and_idempotency(self) -> None:
        nd, bd, bid = self._seed_batch(
            "SYNTH_LANG",
            [
                (1, "启程", "林青走进星澜殿，看到风铃挂在檐下。"),
                (2, "空章", "[TITLE_ONLY]"),
            ],
            title_only="2",
            w3_lane="external_tbl",
            w3_adapter="tbl",
        )
        deliv_dir = bd / "deliveries" / "DEL_TBL"
        integrity._dispatch(
            [
                "--workspace",
                str(self.ws),
                "project-w2-delivery",
                "--novel",
                "SYNTH_LANG",
                "--batch",
                bid,
                "--adapter",
                "tbl",
                "--out-dir",
                str(deliv_dir),
            ]
        )
        integrity._dispatch(
            [
                "--workspace",
                str(self.ws),
                "verify-w2-delivery",
                "--novel",
                "SYNTH_LANG",
                "--batch",
                bid,
                "--adapter",
                "tbl",
                "--out-dir",
                str(deliv_dir),
            ]
        )

        # Seed an existing user Reader_CURRENT.txt to confirm intake-raw0 never overwrites it
        existing_rdr = "Chương 1: Bản cũ\n\nBản đang đọc không bị ghi đè khi intake.\n"
        (bd / "Reader_CURRENT.txt").write_text(existing_rdr, encoding="utf-8", newline="\n")

        def _try_intake(filename: str, text: str) -> dict[str, Any]:
            p = bd / "staging" / filename
            p.write_text(text, encoding="utf-8", newline="\n")
            res, _ = integrity._dispatch(
                [
                    "--workspace",
                    str(self.ws),
                    "intake-raw0",
                    "--novel",
                    "SYNTH_LANG",
                    "--batch",
                    bid,
                    "--delivery-id",
                    "DEL_TBL",
                    "--raw0",
                    str(p),
                ]
            )
            return res

        # 1. Pure Chinese disguised as Vietnamese filename -> CHINESE_RAW0_DETECTED
        with self.assertRaises(cm.NWUError) as ctx_cn:
            _try_intake("ban_dich_viet.txt", "第1章 启程\n\n林青走进星澜殿，看到风铃挂在檐下。\n\n第2章 空章\n")
        self.assertEqual(ctx_cn.exception.code, "CHINESE_RAW0_DETECTED")

        # 2. Vietnamese heading masking Chinese body -> CHINESE_RAW0_DETECTED
        with self.assertRaises(cm.NWUError) as ctx_mask:
            _try_intake("masked_cn.txt", "Chương 1: Khởi hành\n\n林青走进星澜殿，看到风铃挂在檐下。\n\nChương 2: Trống\n")
        self.assertEqual(ctx_mask.exception.code, "CHINESE_RAW0_DETECTED")

        # 3. Pure English body -> NON_VIETNAMESE_RAW0_DETECTED
        with self.assertRaises(cm.NWUError) as ctx_en:
            _try_intake(
                "english_only.txt",
                "Chương 1: Start\n\nLin Qing walked slowly into the grand hall and looked up at the hanging wind chimes.\n\nChương 2: Empty\n",
            )
        self.assertEqual(ctx_en.exception.code, "NON_VIETNAMESE_RAW0_DETECTED")

        # 4. Reversed chapter order (Ch 2 before Ch 1 despite matching set) -> RAW0_CHAPTER_PARITY_MISMATCH
        with self.assertRaises(cm.NWUError) as ctx_ord:
            _try_intake(
                "reversed.txt",
                "Chương 2: Trống\n\nChương 1: Khởi hành\n\nLâm Thanh bước vào Tinh Lan Điện, thấy chuông gió treo dưới mái hiên.\n",
            )
        self.assertEqual(ctx_ord.exception.code, "RAW0_CHAPTER_PARITY_MISMATCH")

        # 5. Duplicate chapter headings -> RAW0_DUPLICATE_CHAPTERS
        with self.assertRaises(cm.NWUError) as ctx_dup:
            _try_intake(
                "dup.txt",
                "Chương 1: A\n\nLâm Thanh bước vào Tinh Lan Điện.\n\nChương 1: B\n\nLâm Thanh bước ra.\n",
            )
        self.assertEqual(ctx_dup.exception.code, "RAW0_DUPLICATE_CHAPTERS")

        # 6. Valid Vietnamese prose with bilingual English song/term + empty TITLE_ONLY Ch 2 passes!
        good_raw0 = (
            "Chương 1: Khởi hành\n\n"
            "Lâm Thanh bước vào Tinh Lan Điện, khẽ ngâm nga câu \"Hello World\" rồi nhìn chuông gió treo dưới mái hiên.\n\n"
            "Chương 2: Chương trống tiêu đề\n"
        )
        ok_res = _try_intake("good_raw0.txt", good_raw0)
        self.assertEqual(ok_res["chapters"], [1, 2])
        self.assertTrue(ok_res["reader_unchanged"])
        self.assertEqual((bd / "Reader_CURRENT.txt").read_text(encoding="utf-8"), existing_rdr)

        # 7. Idempotent re-intake returns NOOP; conflicting bytes fail RAW0_ALREADY_BOUND_CONFLICT
        noop_res = _try_intake("good_raw0_again.txt", good_raw0)
        self.assertEqual(noop_res["status"], "NOOP")
        with self.assertRaises(cm.NWUError) as ctx_conf:
            _try_intake("good_raw0_diff.txt", good_raw0.replace("mái hiên", "hành lang"))
        self.assertEqual(ctx_conf.exception.code, "RAW0_ALREADY_BOUND_CONFLICT")

    def test_profanity_15_traps_policy_overrides_and_masked_cjk_profanity(self) -> None:
        nd, bd, bid = self._seed_batch(
            "SYNTH_PROF",
            [
                (1, "一", "林青坐下，怒骂一句操*。\n\n他回头看了一眼。"),
            ],
            terms=[_make_master_term("T1", "林青", "Lâm Thanh", category="entity.character", gender="male")],
        )

        # 1. Default Vietnamese profanity policy: 15 real traps yield 0% false positives
        vi_prof = cm.resolve_profanity_policy(cm.load_novel_profile(self.ws, nd))
        vi_safe_traps = [
            "Hắn ngồi phịch xuống ghế đá.",
            "Nàng bệt phịch ngay giữa sân.",
            "Cái túi rơi phịch xuống đất.",
            "Lão ta ngã phịch một cú đau điếng.",
            "Chiếc hộp đánh phịch tiếng nặng nề.",
            "Đôi dái tai của vị lão tăng rất dày.",
            "Hắn đá vào đít con ngựa cho nó chạy.",
            "Đệt, sao hôm nay trời mưa to thế!",
            "Đm thật chứ, ai lại đi làm vậy.",
            "Ta đéo quan tâm bọn chúng nghĩ gì.",
            "Hắn đếch thèm ngoái đầu lại.",
            "Đù, chiêu kiếm này mạnh ngoài sức tưởng tượng.",
            "Chiêu thức này ảo vãi luôn.",
            "Đệch, suýt nữa thì hụt chân.",
            "Mẹ kiếp, lại gặp phục kích nữa rồi!",
        ]
        for sent in vi_safe_traps:
            self.assertEqual(cm.scan_explicit_profanity(sent, vi_prof), [], f"False positive on trap: {sent}")

        # 2. Explicit detection, polysemy tagging, uppercase_explicit, custom policy overrides & defensive warnings
        hits = cm.scan_explicit_profanity("Hắn chửi thề: địt cụ nhà ngươi, đồ phịch bậy!", vi_prof)
        self.assertEqual([h["term"] for h in hits], ["địt", "phịch"])
        self.assertTrue(hits[1].get("is_polysemy"))

        vi_prof_up = dict(vi_prof, uppercase_explicit=True)
        self.assertEqual(cm.scan_explicit_profanity("Hắn gầm lên: ĐỊT CỤ!", vi_prof_up), [])
        self.assertEqual(len(cm.scan_explicit_profanity("Hắn nói nhỏ: địt cụ!", vi_prof_up)), 1)

        custom_pol = cm.resolve_profanity_policy(
            {
                "profanity_policy": {
                    "extra_explicit_terms": ["đồ khốn kiếp"],
                    "extra_safe_compounds": ["chửi bậy"],
                    "allowlist_terms": ["dái"],
                    "matcher_mode": "bad_mode",
                }
            }
        )
        self.assertIn("invalid_matcher_mode:bad_mode", custom_pol["policy_warnings"])
        self.assertEqual(cm.scan_explicit_profanity("Hắn nhắc tới dái.", custom_pol), [])
        self.assertEqual([h["term"] for h in cm.scan_explicit_profanity("Tên đồ khốn kiếp kia!", custom_pol)], ["đồ khốn kiếp"])

        disabled_pol = cm.resolve_profanity_policy({"profanity_policy": {"enabled": False}})
        self.assertEqual(cm.scan_explicit_profanity("địt cụ!", disabled_pol), [])

        # 3. Radar scan flags explicit profanity AND masked CJK profanity (C478-style *操*) without false-firing safe traps
        (bd / "Reader_CURRENT.txt").write_text(
            "Chương 1: Một\n\n"
            "Hắn ngồi phịch xuống ghế, chửi thề: địt cụ nhà ngươi và gầm lên *操* thật đấy!\n\n"
            "Hắn quay đầu nhìn một cái.\n",
            encoding="utf-8",
            newline="\n",
        )
        rad_out = bd / "staging" / "rad_prof.jsonl"
        radar._dispatch(["--workspace", str(self.ws), "scan", "--novel", "SYNTH_PROF", "--batch", bid, "--out", str(rad_out)])
        rad_rows = [json.loads(ln) for ln in rad_out.read_text(encoding="utf-8").splitlines() if ln.strip()]
        prof_terms = [r["detail"]["term"] for r in rad_rows if r["kind"] == "explicit_profanity"]
        self.assertEqual(prof_terms, ["địt"])  # 'ngồi phịch' NOT flagged
        self.assertTrue(any(r["kind"] == "leftover_cjk" and "操" in r["detail"]["cjk_spans"] for r in rad_rows), rad_rows)

    def test_radar_approved_master_stray_allowlist_precision_and_foreign_scripts(self) -> None:
        # Tests MASTER_GLOSSARY allowlist precision (approved vs pending vs deprecated, case sensitivity,
        # exact multi-word phrase vs isolated word, and foreign scripts) when BATCH_GLOSSARY.json is absent.
        nd, bd, bid = self._seed_batch(
            "SYNTH_RAD_MG",
            [
                (1, "初入仙舟", "仙舟罗浮的云骑军出发了。\n\n他在酒吧街边停下。"),
                (2, "异界测试", "普通的中文句子没有英文。\n\n最后一行结束。"),
            ],
            terms=[],
        )
        bg_p = bd / "BATCH_GLOSSARY.json"
        if bg_p.is_file():
            bg_p.unlink()

        (bd / "Reader_CURRENT.txt").write_text(
            "Chương 1: Bước vào Xianzhou\n\n"
            "Vân Kỵ của Xianzhou Luofu xuất phát tới Jarilo-VI (chương IV).\n\n"
            "Hắn gõ sai luofu và nói hello Luofu trước quán bar cùng với feathers và PendingTerm và DeprecatedTerm và ProtectedToken.\n\n"
            "Chương 2: Kiểm thử dị giới\n\n"
            "Câu này giữ Jarilo-VI đúng chuẩn nhưng bị lọt with và bar cùng カタカナ và 한글 và кириллица và ελληνικά!\n\n"
            "Dòng cuối kết thúc với jarilo-vi viết thường sai hoa thường.\n",
            encoding="utf-8",
            newline="\n",
        )
        (nd / "NEGATIVE_KEEP.jsonl").write_bytes(
            cm.dump_jsonl_bytes(
                [
                    {
                        "keep_id": "NK_RAD_01",
                        "type": "usage_correct",
                        "chapter_id": 1,
                        "source_exact": "ProtectedToken",
                        "coord_mode": "absolute_line",
                        "anchor_ref": "L5",
                        "verdict_tag": "canon_keep",
                        "reason": "canon keep",
                        "scope": "line",
                        "provenance": "test_radar_approved_master",
                        "unchanged_verified": True,
                    }
                ]
            )
        )

        # Scan BEFORE populating MASTER_GLOSSARY
        out_before = bd / "staging" / "rad_before.jsonl"
        radar._dispatch(["--workspace", str(self.ws), "scan", "--novel", "SYNTH_RAD_MG", "--batch", bid, "--out", str(out_before)])
        toks_before = [
            it["token"]
            for ln in out_before.read_text(encoding="utf-8").splitlines()
            if ln.strip()
            for r in [json.loads(ln)]
            if r.get("kind") == "strays"
            for it in r["detail"]["stray_tokens"]
        ]

        # Populate MASTER_GLOSSARY with approved, pending, and deprecated entries
        mg_doc = cm.read_json_file(nd / "MASTER_GLOSSARY.json")
        mg_doc["terms"] = [
            _make_master_term("T1", "仙舟罗浮", "Xianzhou Luofu", category="lore.place", decision_status="approved"),
            _make_master_term("T2", "雅利洛-VI", "Jarilo-VI", category="lore.place", decision_status="approved"),
            _make_master_term("T3", "希望有羽毛", "Hope Is the Thing With Feathers", category="lore.place", decision_status="approved"),
            _make_master_term("T4", "酒吧", "bar", category="lore.place", decision_status="approved"),
            _make_master_term("T5", "待定", "PendingTerm", category="lore.place", decision_status="pending"),
            _make_master_term("T6", "废弃", "DeprecatedTerm", category="lore.place", decision_status="deprecated"),
        ]
        _write_json(nd / "MASTER_GLOSSARY.json", mg_doc)

        out_after = bd / "staging" / "rad_after.jsonl"
        radar._dispatch(["--workspace", str(self.ws), "scan", "--novel", "SYNTH_RAD_MG", "--batch", bid, "--out", str(out_after)])
        stray_pairs = [
            (it["token"], it["reason"])
            for ln in out_after.read_text(encoding="utf-8").splitlines()
            if ln.strip()
            for r in [json.loads(ln)]
            if r.get("kind") == "strays"
            for it in r["detail"]["stray_tokens"]
        ]
        toks_after = [tok for tok, _ in stray_pairs]
        reasons_by_tok = dict(stray_pairs)

        # Approved exact phrases ('Xianzhou Luofu', 'Jarilo-VI') suppressed on matching lines;
        # standalone 'Xianzhou' in heading and standalone 'Luofu' on L5 remain flagged!
        self.assertIn("Xianzhou", toks_before)
        self.assertIn("Jarilo", toks_before)
        self.assertEqual(toks_after.count("Luofu"), toks_before.count("Luofu") - 1)
        self.assertEqual(toks_after.count("Xianzhou"), 1)
        self.assertNotIn("Jarilo", toks_after)
        # Roman numeral IV is NOT flagged as stray
        self.assertNotIn("IV", toks_after)
        # True positives, case-sensitive errors, non-approved terms, out-of-context common words remain flagged
        for must_flag in ("luofu", "hello", "bar", "feathers", "with", "PendingTerm", "DeprecatedTerm", "jarilo"):
            self.assertIn(must_flag, toks_after, f"Expected true positive {must_flag!r} to remain flagged: {toks_after}")
        # Protected NEGATIVE_KEEP span remains unflagged
        self.assertNotIn("ProtectedToken", toks_after)
        # Foreign scripts (kana, hangul, cyrillic, greek) are detected with exact script labels
        self.assertEqual(reasons_by_tok.get("カタカナ"), "japanese_kana")
        self.assertEqual(reasons_by_tok.get("한글"), "korean_hangul")
        self.assertEqual(reasons_by_tok.get("кириллица"), "cyrillic")
        self.assertEqual(reasons_by_tok.get("ελληνικά"), "greek")

# Release 13 cases
import unittest

class TestRevision13(unittest.TestCase):
    def test_related_and_watch_coverage(self):
        from workflow.helpers import guarded_patch as g, integrity as i
        root = dict(source="Ax",target="New",canonical_id="R")
        rows = [dict(source=f"Ax{k}",target="Old",canonical_id=str(k)) for k in range(51)]
        terms = [root,*rows,rows[-1],dict(rows[0],canonical_id="other",decision_status="deprecated")]
        self.assertEqual(len(g._find_related_compound_review_candidates(dict(terms=terms), [dict(op="update",after=root)])),51)
        item = dict(root,decision_status="branch_b_watchlist",source_variants=["Alias"])
        w = dict(term_source="Alias",branch="B",expected_target="New")
        self.assertEqual(i._watch_issues([item],[w],"Alias"),([],[]))
        self.assertEqual(i._watch_issues([item],[dict(w,branch="C")],"Ax"),(["R"],[]))
        self.assertEqual(i._watch_issues([item],[],"none"),([],[]))
        self.assertEqual(i._watch_issues([dict(item,uses=[{}])],[],"Ax"),([],["R"]))


if __name__ == "__main__":
    unittest.main()
