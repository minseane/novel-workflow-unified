"""E05 Selective System Evolution & W3_DIRECT agent_direct P0 Fix Tests (NWU v1.3.1)."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

from workflow.adapters.agent_direct import AgentDirectAdapter
from workflow.helpers import _common as cm
from workflow.helpers import batch, integrity

NWU_ROOT = Path(__file__).resolve().parents[2]


def _copy_ws(tmp_root: Path) -> Path:
    ws = tmp_root / "ws"
    ws.mkdir()
    for rel in ("WORKSPACE.json", "AGENTS.md", "pyproject.toml"):
        if (NWU_ROOT / rel).is_file():
            shutil.copy2(NWU_ROOT / rel, ws / rel)
    for d in ("workflow", "presets", "shared", "capabilities", ".agents"):
        src_d = NWU_ROOT / d
        if src_d.is_dir():
            shutil.copytree(src_d, ws / d, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (ws / "novels").mkdir()
    shutil.copytree(NWU_ROOT / "novels" / "_template", ws / "novels" / "_template")
    (ws / "user_config").mkdir()
    return ws


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def _make_master_term(
    cid: str,
    source: str,
    target: str,
    *,
    category: str = "entity.person",
    gender: str = "female",
    scope: str = "global",
    variants: list[str] | None = None,
    lock: str = "open",
    remark: str = "",
) -> dict[str, Any]:
    return {
        "canonical_id": cid,
        "source": source,
        "source_variants": variants or [],
        "target": target,
        "senses": [{"sense_id": "s1", "meaning": "proper noun", "usage_type": "proper"}],
        "category": category,
        "subcategory": "",
        "gender": gender,
        "scope": scope,
        "authority_tier": "ceo_locked" if lock == "ceo_lock" else "canon_verified",
        "target_lock": lock,
        "first_use": 1,
        "occurrences_by_batch": {"C1_3": [1, 2]},
        "witness": f"Long witness context for {source} " * 12,
        "source_context_short": f"Verbose note about {source} " * 10,
        "negative_guards": [],
        "source_version": "v1",
        "decision_status": "approved",
        "owner": "CEO" if lock == "ceo_lock" else "JOB2_TERMINOLOGY",
        "provenance": "unit_test",
        "version": 1,
        "change_history": [{"version": 1, "timestamp": "2026-12-09T00:00:00Z", "actor": "JOB2_TERMINOLOGY", "delta_id": "DLT_001", "summary": "seed " * 15}],
        "remark": remark or ("Detailed editorial remark " * 12),
    }


def _seed_novel_and_batch(
    ws: Path,
    novel_id: str,
    chapters_text: list[tuple[int, str, str]],
    *,
    terms: list[dict[str, Any]] | None = None,
    w3_lane: str = "agent_direct",
    w3_adapter: str = "agent_direct",
) -> tuple[Path, Path, str]:
    nd = ws / "novels" / novel_id
    shutil.copytree(ws / "novels" / "_template", nd)
    prof = json.loads((nd / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
    prof["novel_id"] = novel_id
    prof["display_title"] = f"Synthetic {novel_id}"
    prof["source_authority_state"] = "PINNED_PRIMARY"
    prof["primary_edition_id"] = "ed1"
    prof["editions"] = [
        {
            "edition_id": "ed1",
            "label": "Primary",
            "source_relpath": "SOURCE/ORIGINAL/raw.txt",
            "status": "PRIMARY",
        }
    ]
    prof["source_eol"] = "LF"
    prof["trailing_eol"] = True
    prof["blank_line_policy"] = "single_blank_between_paragraphs"
    prof["default_w3_lane"] = w3_lane
    prof["default_w3_adapter"] = w3_adapter
    _write_json(nd / "NOVEL_PROFILE.json", prof)

    ab = json.loads((nd / "ACTIVE_BATCHES.json").read_text(encoding="utf-8"))
    ab["novel_id"] = novel_id
    _write_json(nd / "ACTIVE_BATCHES.json", ab)

    mg = json.loads((nd / "MASTER_GLOSSARY.json").read_text(encoding="utf-8"))
    mg["novel_id"] = novel_id
    mg["terms"] = terms if terms is not None else [
        _make_master_term("TERM_001", "林青", "Lâm Thanh", gender="male"),
        _make_master_term("TERM_002", "星澜殿", "Tinh Lan Điện", category="entity.location", gender="not_applicable", scope="contextual"),
    ]
    _write_json(nd / "MASTER_GLOSSARY.json", mg)

    src_lines = []
    for ch_no, title, body in chapters_text:
        src_lines.append(f"第{ch_no}章 {title}\n\n{body}\n")
    src_raw = "\n".join(src_lines).encode("utf-8")
    raw_path = nd / "SOURCE" / "ORIGINAL" / "raw.txt"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_bytes(src_raw)

    s_ch = chapters_text[0][0]
    e_ch = chapters_text[-1][0]
    res_start, _ = batch._dispatch(
        [
            "--workspace", str(ws),
            "start",
            "--novel", novel_id,
            "--range", f"{s_ch}-{e_ch}",
            "--edition", "ed1",
            "--session", "S_E05",
            "--w3-lane", w3_lane,
            "--w3-adapter", w3_adapter,
            "--json",
        ]
    )
    bid = res_start["batch_id"]
    bd = nd / "batches" / bid
    (bd / "SOURCE_CLEAN.txt").write_bytes(src_raw)
    batch._dispatch(
        [
            "--workspace", str(ws),
            "check-source",
            "--novel", novel_id,
            "--batch", bid,
            "--source", str(bd / "SOURCE_CLEAN.txt"),
            "--json",
        ]
    )
    return nd, bd, bid


class TestE05EvolutionNWU(unittest.TestCase):
    def test_w3_agent_direct_brief_crlf_no_crash_and_no_duplicate_cast(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid = _seed_novel_and_batch(
                ws,
                "SYNTH_E05_W3",
                [
                    (1, "启程", "林青走进星澜殿，看到风铃挂在檐下。\n\n众人点头微笑。"),
                    (2, "试炼", "林青在星澜殿前拔出长剑。\n\n远处传来钟声。"),
                    (3, "回响", "林青与同门告别，踏上北行之路。\n\n长夜渐明。"),
                ],
            )
            # 1. AgentDirectAdapter normalizes CRLF style_text to LF on newly serialized briefs
            deliv_new = bd / "deliveries" / "DEL_LF_CHECK"
            mg_doc = json.loads((nd / "MASTER_GLOSSARY.json").read_text(encoding="utf-8"))
            prof_doc = json.loads((nd / "NOVEL_PROFILE.json").read_text(encoding="utf-8"))
            AgentDirectAdapter().serialize_delivery(
                out_dir=deliv_new,
                source_clean_path=bd / "SOURCE_CLEAN.txt",
                master_glossary=mg_doc,
                novel_profile=prof_doc,
                style_text="translation: |-\r\n  Dịch tự nhiên, rõ xưng hô.\r\n  Giữ đúng tên riêng.\r\n",
                batch_id=bid,
            )
            brief_new_bytes = (deliv_new / "W3_DIRECT_BRIEF.md").read_bytes()
            self.assertNotIn(b"\r", brief_new_bytes)
            self.assertEqual(brief_new_bytes.decode("utf-8").count("# CAST - CHARACTER GENDERS"), 1)

            # 2. Simulate pre-v1.3.1 verified agent_direct delivery containing CRLF in STYLE body + embedded cast + trailing heading
            deliv_dir = bd / "deliveries" / "DEL_E05_001"
            deliv_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bd / "SOURCE_CLEAN.txt", deliv_dir / "SOURCE_CLEAN.txt")
            crlf_brief = (
                f"# Lane B W3_DIRECT Brief (SYNTH_E05_W3 / {bid})\n"
                "- Worker Role: `w3-chunk-translator` (single role, single integrator)\n"
                "- Active Terms: 2\n\n"
                "translation: |-\r\n"
                "  Quy tắc dịch chuẩn.\r\n"
                "  Giữ ngôi nhân vật nhất quán.\r\n\n"
                "# CAST - CHARACTER GENDERS\n"
                "- Lâm Thanh (林青): male\n"
                "\n# EXTRA NOTES\n"
                "- Not a cast gender line\n"
            ).encode("utf-8")
            (deliv_dir / "W3_DIRECT_BRIEF.md").write_bytes(crlf_brief)
            (deliv_dir / "lane_b_contract.json").write_text(
                json.dumps(
                    {
                        "lane": "agent_direct",
                        "worker_role": "w3-chunk-translator",
                        "single_integrator": True,
                        "requires_independent_w4": True,
                        "active_term_count": 2,
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
                newline="\n",
            )
            # Also write BATCH_GLOSSARY.json and STYLE.yaml in batch dir as W2 produces
            _write_json(
                bd / "BATCH_GLOSSARY.json",
                {
                    "name": "SYNTH_E05_W3",
                    "source_lang": "zh",
                    "target_lang": "vi",
                    "terms": [{"source": "林青", "target": "Lâm Thanh", "category": "character", "gender": "male"}],
                },
            )
            (bd / "STYLE.yaml").write_text("translation: |-\n  Quy tắc dịch chuẩn.\n", encoding="utf-8", newline="\n")

            w2_dec = bd / "staging" / "w2_decisions.json"
            _write_json(w2_dec, {"decisions": []})
            rcpt_path = bd / "deliveries" / "DEL_E05_001_receipt.json"
            _write_json(
                rcpt_path,
                {
                    "novel_id": "SYNTH_E05_W3",
                    "edition_id": "ed1",
                    "batch_id": bid,
                    "delivery_id": "DEL_E05_001",
                    "lineage_proven": True,
                    "master_sha256": cm.sha256_file(nd / "MASTER_GLOSSARY.json"),
                },
            )
            integrity._dispatch(
                [
                    "--workspace", str(ws),
                    "verify-w2-delivery",
                    "--novel", "SYNTH_E05_W3",
                    "--batch", bid,
                    "--out-dir", str(deliv_dir),
                    "--w2-decisions", str(w2_dec),
                    "--delivery-receipt", str(rcpt_path),
                    "--adapter", "agent_direct",
                    "--json",
                ]
            )
            orig_brief_sha = cm.sha256_file(deliv_dir / "W3_DIRECT_BRIEF.md")

            # 3. w3-next continuous_work_order MUST succeed without crashing on CRLF brief or duplicating Cast Gender
            res_wo, _ = batch._dispatch(
                [
                    "--workspace", str(ws),
                    "w3-next",
                    "--novel", "SYNTH_E05_W3",
                    "--batch", bid,
                    "--session", "S_E05",
                    "--mode", "continuous_work_order",
                    "--max-chunks", "3",
                    "--soft-max-cjk", "30",
                    "--work-order-id", "WO_E05_TEST",
                    "--json",
                ]
            )
            self.assertEqual(res_wo["status"], "OK")
            self.assertEqual(cm.sha256_file(deliv_dir / "W3_DIRECT_BRIEF.md"), orig_brief_sha)
            static_p = bd / res_wo["static_prefix_relpath"]
            static_txt = static_p.read_text(encoding="utf-8")
            self.assertEqual(static_txt.count("# CAST - CHARACTER GENDERS"), 1)
            self.assertNotIn("## 3. Cast Gender Block", static_txt)
            # Cast gender count stops at next heading (# EXTRA NOTES), so only 1 character counted
            self.assertEqual(res_wo["claimed_chunks"][0]["pack_meta"]["cast_gender_count"], 1)

    def test_w3_provisional_newterms_filtering_and_seam_reemission(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid = _seed_novel_and_batch(
                ws,
                "SYNTH_E05_PROV",
                [
                    (1, "初章", "林青踏入玄墨谷，遇见青霜老祖与赤炎令牌。"),
                    (2, "次章", "林青穿过白雾桥，再次提及玄墨谷。"),
                    (3, "三章", "林青手持青霜老祖留下的符箓，走出山门。"),
                ],
            )
            _write_json(
                bd / "BATCH_GLOSSARY.json",
                {
                    "name": "SYNTH_E05_PROV",
                    "source_lang": "zh",
                    "target_lang": "vi",
                    "terms": [{"source": "林青", "target": "Lâm Thanh", "category": "character", "gender": "male"}],
                },
            )
            (bd / "STYLE.yaml").write_text("translation: |-\n  Dịch chuẩn xác.\n", encoding="utf-8", newline="\n")
            deliv_dir = bd / "deliveries" / "DEL_PROV"
            deliv_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bd / "SOURCE_CLEAN.txt", deliv_dir / "SOURCE_CLEAN.txt")
            shutil.copy2(bd / "BATCH_GLOSSARY.json", deliv_dir / "BATCH_GLOSSARY.json")
            shutil.copy2(bd / "STYLE.yaml", deliv_dir / "STYLE.yaml")
            w2_dec = bd / "staging" / "w2_decisions.json"
            _write_json(w2_dec, {"decisions": []})
            rcpt_prov = bd / "deliveries" / "DEL_PROV_receipt.json"
            _write_json(
                rcpt_prov,
                {
                    "novel_id": "SYNTH_E05_PROV",
                    "edition_id": "ed1",
                    "batch_id": bid,
                    "delivery_id": "DEL_PROV",
                    "lineage_proven": True,
                    "master_sha256": cm.sha256_file(nd / "MASTER_GLOSSARY.json"),
                },
            )
            integrity._dispatch(
                [
                    "--workspace", str(ws),
                    "verify-w2-delivery",
                    "--novel", "SYNTH_E05_PROV",
                    "--batch", bid,
                    "--out-dir", str(deliv_dir),
                    "--w2-decisions", str(w2_dec),
                    "--delivery-receipt", str(rcpt_prov),
                    "--adapter", "tbl",
                    "--json",
                ]
            )

            # Claim & validate chunk 1 (coins A=玄墨谷, B=青霜老祖, D=赤炎令牌)
            r1, _ = batch._dispatch(["--workspace", str(ws), "w3-next", "--novel", "SYNTH_E05_PROV", "--batch", bid, "--session", "S_E05", "--soft-max-cjk", "25", "--json"])
            c1 = r1["claimed_chunks"][0]
            (bd / c1["output_relpath"]).write_text("Chương 1: Sơ chương\n\nLâm Thanh bước vào Huyền Mặc Cốc, gặp Thanh Sương Lão Tổ cùng Xích Viêm Lệnh Bài.\n", encoding="utf-8")
            (bd / c1["newterms_relpath"]).write_text(
                "source\ttarget\tcategory\n玄墨谷\tHuyền Mặc Cốc\tlocation\n青霜老祖\tThanh Sương Lão Tổ\tperson\n赤炎令牌\tXích Viêm Lệnh Bài\titem\n",
                encoding="utf-8",
            )
            integrity._dispatch([
                "--workspace", str(ws), "validate-w3-chunk", "--novel", "SYNTH_E05_PROV", "--batch", bid,
                "--chunk-id", c1["chunk_id"], "--output", str(bd / c1["output_relpath"]),
                "--newterms", str(bd / c1["newterms_relpath"]),
                "--lane-generation", str(c1["lane_generation"]), "--attempt-id", str(c1["attempt_id"]), "--json",
            ])

            # Claim & validate chunk 2 (coins C=白雾桥 AND re-emits A=玄墨谷 from chunk 1!)
            r2, _ = batch._dispatch(["--workspace", str(ws), "w3-next", "--novel", "SYNTH_E05_PROV", "--batch", bid, "--session", "S_E05", "--soft-max-cjk", "25", "--json"])
            c2 = r2["claimed_chunks"][0]
            (bd / c2["output_relpath"]).write_text("Chương 2: Thứ chương\n\nLâm Thanh băng qua Bạch Vụ Kiều, lại nhắc đến Huyền Mặc Cốc.\n", encoding="utf-8")
            (bd / c2["newterms_relpath"]).write_text(
                "source\ttarget\tcategory\n白雾桥\tBạch Vụ Kiều\tlocation\n玄墨谷\tHuyền Mặc Cốc\tlocation\n",
                encoding="utf-8",
            )
            integrity._dispatch([
                "--workspace", str(ws), "validate-w3-chunk", "--novel", "SYNTH_E05_PROV", "--batch", bid,
                "--chunk-id", c2["chunk_id"], "--output", str(bd / c2["output_relpath"]),
                "--newterms", str(bd / c2["newterms_relpath"]),
                "--lane-generation", str(c2["lane_generation"]), "--attempt-id", str(c2["attempt_id"]), "--json",
            ])

            # Claim chunk 3: should render A (re-emitted in prev chunk 2), B (matches ch3 source), C (from prev chunk 2),
            # OMIT D (chunk 1 only, unused in ch3), while keeping 100% SHA pins for BOTH chunk 1 and chunk 2!
            r3, _ = batch._dispatch(["--workspace", str(ws), "w3-next", "--novel", "SYNTH_E05_PROV", "--batch", bid, "--session", "S_E05", "--soft-max-cjk", "25", "--json"])
            c3 = r3["claimed_chunks"][0]
            p3_txt = (bd / c3["input_pack_relpath"]).read_text(encoding="utf-8")
            self.assertEqual(c3["pack_meta"]["provisional_newterms_count"], 3)
            self.assertEqual(c3["pack_meta"]["provisional_newterms_total"], 4)
            self.assertEqual(len(c3["pack_meta"]["continuity_pin"]["provisional_newterms_pins"]), 2)
            self.assertIn("玄墨谷", p3_txt)
            self.assertIn("青霜老祖", p3_txt)
            self.assertIn("白雾桥", p3_txt)
            self.assertNotIn("赤炎令牌", p3_txt)

    def test_pending_terms_masking_and_traditional_stopwords(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            terms = [
                _make_master_term("T1", "星瀾殿", "Tinh Lan Điện", category="entity.location", gender="not_applicable"),
            ]
            nd, bd, bid = _seed_novel_and_batch(
                ws,
                "SYNTH_E05_PT",
                [
                    (1, "一", "我們看著星瀾殿，說道這裡真的不錯。蒼穹劍 appeared. 蒼穹劍很強。"),
                    (2, "二", "我們看著星瀾殿，說道那裡還是星瀾殿。蒼穹劍再次出現。"),
                ],
                terms=terms,
            )
            out_pt = bd / "staging" / "pending_terms.json"
            res, _ = batch._dispatch([
                "--workspace", str(ws), "pending-terms", "--novel", "SYNTH_E05_PT", "--batch", bid,
                "--source-clean", str(bd / "SOURCE_CLEAN.txt"), "--out", str(out_pt), "--json",
            ])
            pt_doc = json.loads(out_pt.read_text(encoding="utf-8"))
            cand_terms = {c["term_cn"] for c in pt_doc["pending_candidates"]}
            # Known Master term 星瀾殿 MUST be masked longest-match -> zero ghost fragments 星瀾 / 瀾殿!
            self.assertNotIn("星瀾", cand_terms)
            self.assertNotIn("瀾殿", cand_terms)
            # Traditional stopwords excluded
            self.assertNotIn("我們", cand_terms)
            self.assertNotIn("看著", cand_terms)
            self.assertNotIn("說道", cand_terms)
            # Real unknown term preserved
            self.assertIn("蒼穹劍", cand_terms)

    def test_w2_compact_slice_reduce_staging_and_fail_closed_provisional(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            verbose_terms = [
                _make_master_term("T1", "林青", "Lâm Thanh", gender="male", scope="global"),
                _make_master_term("T2", "星澜殿", "Tinh Lan Điện", category="entity.location", gender="not_applicable", scope="contextual"),
            ]
            nd, bd, bid = _seed_novel_and_batch(
                ws,
                "SYNTH_E05_W2",
                [
                    (1, "一", "林青在星澜殿遇见云舟阁主和墨羽。"),
                    (2, "二", "林青与云舟阁主同行，听说赤霄门异动。"),
                ],
                terms=verbose_terms,
            )
            # Write two W2 staging JSONL files with new_term, needs_research, conflict, non_term_ops, and terminal TASK_RESULT
            w1_jsonl = bd / "staging" / "w2_win1.jsonl"
            w2_jsonl = bd / "staging" / "w2_win2.jsonl"
            w1_jsonl.write_text(
                "\n".join([
                    json.dumps({"record_type": "finding", "finding_id": "W1_1", "op": "new_term", "term_cn": "云舟阁主", "proposed_target": "Vân Chu Các Chủ", "branch": "A", "blocking_level": "A", "chapters": [1], "anchor_quote": "遇见云舟阁主", "evidence": "direct"}),
                    json.dumps({"record_type": "finding", "finding_id": "W1_2", "op": "new_term", "term_cn": "墨羽", "proposed_target": "", "branch": "HOLD", "needs_research": True, "chapters": [1], "anchor_quote": "和墨羽", "evidence": "check canon"}),
                    json.dumps({"record_type": "finding", "finding_id": "W1_3", "op": "add_variant", "term_cn": "林青", "variants": ["林青", "林青儿"], "proposed_target": "Lâm Thanh", "chapters": [1]}),
                    json.dumps({"schema_version": 1, "work_order_id": "WO_1", "role": "w2-glossary-miner", "status": "DONE", "covered_scope": [1]}),
                ]) + "\n",
                encoding="utf-8",
            )
            w2_jsonl.write_text(
                "\n".join([
                    json.dumps({"record_type": "finding", "finding_id": "W2_1", "op": "new_term", "term_cn": "云舟阁主", "proposed_target": "Vân Chu Các Chủ", "branch": "A", "chapters": [2], "anchor_quote": "与云舟阁主"}),
                    json.dumps({"record_type": "finding", "finding_id": "W2_2", "op": "new_term", "term_cn": "赤霄门", "proposed_target": "Xích Tiêu Môn", "branch": "A", "chapters": [2], "anchor_quote": "赤霄门异动"}),
                    json.dumps({"schema_version": 1, "work_order_id": "WO_2", "role": "w2-glossary-miner", "status": "DONE", "covered_scope": [2]}),
                ]) + "\n",
                encoding="utf-8",
            )
            reduced_p = bd / "staging" / "w2_reduced.json"
            # Pass w1_jsonl twice to verify deduplication!
            res_red, _ = batch._dispatch([
                "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_E05_W2", "--batch", bid,
                "--stage", "w2", "--inputs", str(w1_jsonl), str(w1_jsonl), str(w2_jsonl), "--out", str(reduced_p), "--json",
            ])
            self.assertEqual(res_red["summary"]["total_finding_rows"], 5)
            self.assertEqual(res_red["summary"]["total_new_term_rows"], 4)
            self.assertEqual(res_red["summary"]["multi_window_agreed_count"], 1)
            self.assertEqual(res_red["summary"]["needs_research_count"], 1)
            self.assertEqual(res_red["summary"]["single_window_count"], 1)
            self.assertEqual(res_red["summary"]["non_term_ops_counts"], {"add_variant": 1})
            self.assertEqual(res_red["covered_scope"], [1, 2])
            self.assertEqual(res_red["missing_terminal_files"], [])
            red_doc = json.loads(reduced_p.read_text(encoding="utf-8"))
            self.assertEqual(red_doc["multi_window_agreed"][0]["proposals"][0]["finding_id"], "W1_1")

            # Slice window 2 with --shared-global and --provisional: compact projection + source-filtered provisional
            win2_dir = bd / "staging" / "win2"
            res_sw, _ = batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_W2", "--batch", bid,
                "--chapters", "2", "--mode", "w2-source", "--shared-global",
                "--provisional", str(reduced_p), "--out-dir", str(win2_dir), "--json",
            ])
            self.assertTrue(res_sw["glossary_metrics"]["compact_projection"])
            mg_raw_size = (nd / "MASTER_GLOSSARY.json").stat().st_size
            mg_slice_size = (win2_dir / "MASTER_GLOSSARY_slice.json").stat().st_size
            sg_size = (bd / res_sw["shared_global_relpath"]).stat().st_size
            self.assertLess(mg_slice_size + sg_size, mg_raw_size * 0.5)
            prov_slice = json.loads((win2_dir / "PROVISIONAL_WAVE_TERMS_slice.json").read_text(encoding="utf-8"))
            self.assertEqual(prov_slice["status"], "PROVISIONAL_READ_ONLY_NOT_CEO_LOCK")
            prov_names = {t["term_cn"] for t in prov_slice["terms"]}
            # Ch2 has 云舟阁主 & 赤霄门, NOT 墨羽
            self.assertEqual(prov_names, {"云舟阁主", "赤霄门"})

            # Re-run WITHOUT --provisional -> stale PROVISIONAL_WAVE_TERMS_slice.json MUST be removed
            batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_W2", "--batch", bid,
                "--chapters", "2", "--mode", "w2-source", "--out-dir", str(win2_dir), "--json",
            ])
            self.assertFalse((win2_dir / "PROVISIONAL_WAVE_TERMS_slice.json").exists())

            # Fail-closed tests on --provisional (bare list, missing authority_sha256, wrong novel) -> writes ZERO files
            bad_list = bd / "staging" / "bad_list.json"
            _write_json(bad_list, [{"term_cn": "云舟阁主"}])
            bad_out = bd / "staging" / "win_bad_prov"
            with self.assertRaises(cm.NWUError) as ctx1:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_W2", "--batch", bid,
                    "--chapters", "2", "--mode", "w2-source", "--provisional", str(bad_list), "--out-dir", str(bad_out), "--json",
                ])
            self.assertEqual(ctx1.exception.code, "INVALID_PROVISIONAL_FORMAT")
            self.assertFalse(bad_out.exists())

            bad_sha = bd / "staging" / "bad_sha.json"
            _write_json(bad_sha, {"novel_id": "SYNTH_E05_W2", "batch_id": bid, "authority_sha256": "0" * 64, "terms": []})
            with self.assertRaises(cm.NWUError) as ctx2:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_W2", "--batch", bid,
                    "--chapters", "2", "--mode", "w2-source", "--provisional", str(bad_sha), "--out-dir", str(bad_out), "--json",
                ])
            self.assertEqual(ctx2.exception.code, "PROVISIONAL_AUTHORITY_STALE")
            self.assertFalse(bad_out.exists())

    def test_w4_reduce_staging_chapter_done_radar_keep_raw0_dedup_and_blind_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid = _seed_novel_and_batch(
                ws,
                "SYNTH_E05_W4",
                [
                    (1, "启", "林青走入大厅。"),
                    (2, "承", "林青转身离开。"),
                ],
            )
            reader_txt = "Chương 1: Khởi\n\nLâm Thanh bước vào đại sảnh.\n\nChương 2: Thừa\n\nLâm Thanh quay người rời đi.\n"
            (bd / "RAW0.txt").write_text(reader_txt, encoding="utf-8", newline="\n")
            (bd / "Reader_CURRENT.txt").write_text(reader_txt, encoding="utf-8", newline="\n")
            _write_json(
                bd / "BATCH_GLOSSARY.json",
                {"name": "SYNTH_E05_W4", "source_lang": "zh", "target_lang": "vi", "terms": [{"source": "林青", "target": "Lâm Thanh"}]},
            )

            # W4 staging JSONL with finding, radar_keep, and chapter_done (matches real production schema!)
            w4_jsonl = bd / "staging" / "w4_sem_01.jsonl"
            w4_jsonl.write_text(
                "\n".join([
                    json.dumps({"record_type": "finding", "finding_id": "F1", "chapter_id": 1, "coord_mode": "absolute_line", "anchor": "L3", "blocking_level": "B", "family_id": "PRONOUN_ALICE_BOB", "before_line": "a", "after_line": "b", "reason": "drift A->B", "action": "FIX"}),
                    json.dumps({"record_type": "finding", "finding_id": "F2", "chapter_id": 2, "coord_mode": "absolute_line", "anchor": "L7", "blocking_level": "B", "family_id": "PRONOUN_BOB_ALICE", "before_line": "c", "after_line": "d", "reason": "drift B->A", "action": "FIX"}),
                    json.dumps({"record_type": "finding", "finding_id": "F3", "chapter_id": 2, "coord_mode": "absolute_line", "anchor": "L8", "blocking_level": "C", "family_id": None, "before_line": "e", "after_line": "f", "reason": "polish", "action": "FIX"}),
                    json.dumps({"record_type": "radar_keep", "chapter_id": 1, "verdict": "KEEP", "reason": "valid word"}),
                    json.dumps({"record_type": "chapter_done", "chapter_id": 1, "state": "semantic_reviewed", "covered_100pct": True, "pronoun_audit_pass": False}),
                    json.dumps({"record_type": "chapter_done", "chapter_id": 2, "state": "semantic_reviewed", "covered_100pct": True, "pronoun_audit_pass": True}),
                ]) + "\n",
                encoding="utf-8",
            )
            w4_red = bd / "staging" / "w4_reduced.json"
            res_r4, _ = batch._dispatch([
                "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_E05_W4", "--batch", bid,
                "--stage", "w4", "--inputs", str(w4_jsonl), "--out", str(w4_red), "--json",
            ])
            self.assertEqual(res_r4["summary"]["total_findings"], 3)
            self.assertEqual(res_r4["summary"]["distinct_loci_count"], 3)
            self.assertEqual(res_r4["summary"]["ungrouped_findings_count"], 1)
            self.assertEqual(res_r4["summary"]["chapter_done_count"], 2)
            self.assertEqual(res_r4["summary"]["radar_keep_count"], 1)
            self.assertEqual(res_r4["covered_scope"], [1, 2])
            r4_doc = json.loads(w4_red.read_text(encoding="utf-8"))
            self.assertEqual(len(r4_doc["families"]), 2)  # directional A->B and B->A NEVER auto-merged!
            self.assertTrue(all(c["advisory_only_never_auto_merge"] is True for c in r4_doc["possible_family_alias_clusters"]))
            self.assertEqual(len(r4_doc["possible_family_alias_clusters"]), 1)
            self.assertEqual(len(r4_doc["families"][0]["loci"]), 1)
            self.assertEqual(len(r4_doc["ungrouped_findings"]), 1)

            # w4-semantic when RAW0 == Reader omits RAW0_slice.txt + accepts --wave-hints
            sem_dir = bd / "staging" / "w4_sem_dir"
            res_sem, _ = batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_W4", "--batch", bid,
                "--chapters", "1-2", "--mode", "w4-semantic", "--wave-hints", str(w4_red), "--out-dir", str(sem_dir), "--json",
            ])
            self.assertTrue(res_sem["raw0_identical_to_reader"])
            self.assertFalse((sem_dir / "RAW0_slice.txt").exists())
            self.assertTrue((sem_dir / "WAVE_DIAGNOSIS_HINTS.json").is_file())

            # When RAW0 != Reader, RAW0_slice.txt MUST be emitted; when identical again, stale RAW0_slice.txt cleaned!
            (bd / "Reader_CURRENT.txt").write_text(reader_txt.replace("đại sảnh", "chính điện"), encoding="utf-8", newline="\n")
            res_diff, _ = batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_W4", "--batch", bid,
                "--chapters", "1-2", "--mode", "w4-semantic", "--out-dir", str(sem_dir), "--json",
            ])
            self.assertFalse(res_diff["raw0_identical_to_reader"])
            self.assertTrue((sem_dir / "RAW0_slice.txt").is_file())
            self.assertFalse((sem_dir / "WAVE_DIAGNOSIS_HINTS.json").exists())

            (bd / "Reader_CURRENT.txt").write_text(reader_txt, encoding="utf-8", newline="\n")
            res_same, _ = batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_W4", "--batch", bid,
                "--chapters", "1-2", "--mode", "w4-semantic", "--out-dir", str(sem_dir), "--json",
            ])
            self.assertTrue(res_same["raw0_identical_to_reader"])
            self.assertFalse((sem_dir / "RAW0_slice.txt").exists())

            # Fail-closed BLIND_CONTEXT_CONTAMINATED on w4-blind-vi
            blind_dir = bd / "staging" / "w4_blind_bad"
            for flag in ("--wave-hints", "--provisional"):
                with self.assertRaises(cm.NWUError) as ctx_b:
                    batch._dispatch([
                        "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_W4", "--batch", bid,
                        "--chapters", "1-2", "--mode", "w4-blind-vi", flag, str(w4_red), "--out-dir", str(blind_dir), "--json",
                    ])
                self.assertEqual(ctx_b.exception.code, "BLIND_CONTEXT_CONTAMINATED")
                self.assertEqual(ctx_b.exception.exit_code, cm.EXIT_CONFLICT)

            # Fail-closed bool authority_version in --wave-hints
            bad_wh = bd / "staging" / "bad_wh.json"
            _write_json(bad_wh, {"novel_id": "SYNTH_E05_W4", "batch_id": bid, "authority_version": True, "families": []})
            bad_wh_out = bd / "staging" / "w4_sem_bad_wh"
            with self.assertRaises(cm.NWUError) as ctx_wh:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_W4", "--batch", bid,
                    "--chapters", "1-2", "--mode", "w4-semantic", "--wave-hints", str(bad_wh), "--out-dir", str(bad_wh_out), "--json",
                ])
            self.assertEqual(ctx_wh.exception.code, "WAVE_HINTS_AUTHORITY_STALE")
            self.assertFalse(bad_wh_out.exists())

    def test_tier1_blind_qa_regressions_nwu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            terms = [
                _make_master_term("T1", "青龙", "Thanh Long", category="entity.character", gender="male", scope="global"),
                _make_master_term("T2", "星澜殿", "Tinh Lan Điện", category="entity.location", gender="not_applicable", scope="contextual"),
            ]
            nd, bd, bid = _seed_novel_and_batch(
                ws,
                "SYNTH_E05_T1",
                [
                    (1, "一", "青龙走进青龙殿，看着星澜殿。青龙殿很宏伟。"),
                    (2, "二", "青龙离开青龙殿，回到星澜殿。"),
                ],
                terms=terms,
            )
            # 1. Span-based masking preserves new superstring 青龙殿 while suppressing 星澜 / 澜殿
            pt_out = bd / "staging" / "pt_t1.json"
            batch._dispatch([
                "--workspace", str(ws), "pending-terms", "--novel", "SYNTH_E05_T1", "--batch", bid,
                "--source-clean", str(bd / "SOURCE_CLEAN.txt"), "--out", str(pt_out), "--json",
            ])
            pt_cands = {c["term_cn"] for c in json.loads(pt_out.read_text(encoding="utf-8"))["pending_candidates"]}
            self.assertIn("青龙殿", pt_cands)
            self.assertNotIn("星澜", pt_cands)
            self.assertNotIn("澜殿", pt_cands)

            # 2. --shared-global excludes scope=global terms from MASTER_GLOSSARY_slice.json
            w2_dir = bd / "staging" / "w2_sg_dedup"
            res_sg, _ = batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_T1", "--batch", bid,
                "--chapters", "1-2", "--mode", "w2-source", "--shared-global", "--out-dir", str(w2_dir), "--json",
            ])
            mg_sl_sources = {t["source"] for t in json.loads((w2_dir / "MASTER_GLOSSARY_slice.json").read_text(encoding="utf-8"))["terms"]}
            sg_sources = {t["source"] for t in json.loads((bd / res_sg["shared_global_relpath"]).read_text(encoding="utf-8"))["terms"]}
            self.assertIn("青龙", sg_sources)
            self.assertNotIn("青龙", mg_sl_sources)
            self.assertIn("星澜殿", mg_sl_sources)

            # 3. Malformed --provisional element (variants: 42) fails BEFORE writing any files
            mg_sha = cm.sha256_file(nd / "MASTER_GLOSSARY.json")
            bad_prov_elem = bd / "staging" / "bad_prov_elem.json"
            _write_json(
                bad_prov_elem,
                {
                    "novel_id": "SYNTH_E05_T1",
                    "batch_id": bid,
                    "authority_sha256": mg_sha,
                    "terms": [{"term_cn": "青龙殿", "variants": 42}],
                },
            )
            bad_prov_dir = bd / "staging" / "bad_prov_dir"
            with self.assertRaises(cm.NWUError) as ctx_pe:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_T1", "--batch", bid,
                    "--chapters", "1", "--mode", "w2-source", "--provisional", str(bad_prov_elem), "--out-dir", str(bad_prov_dir), "--json",
                ])
            self.assertEqual(ctx_pe.exception.code, "INVALID_PROVISIONAL_FORMAT")
            self.assertFalse(bad_prov_dir.exists())

            # 4. Blind dir protection: w4-semantic refused inside an existing w4-blind-vi dir
            reader_txt = "Chương 1: Một\n\nThanh Long vào Thanh Long Điện.\n\nChương 2: Hai\n\nThanh Long rời Thanh Long Điện.\n"
            (bd / "RAW0.txt").write_text(reader_txt, encoding="utf-8", newline="\n")
            (bd / "Reader_CURRENT.txt").write_text(reader_txt, encoding="utf-8", newline="\n")
            _write_json(bd / "BATCH_GLOSSARY.json", {"name": "SYNTH_E05_T1", "source_lang": "zh", "target_lang": "vi", "terms": []})
            blind_ok = bd / "staging" / "blind_ok"
            batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_T1", "--batch", bid,
                "--chapters", "1-2", "--mode", "w4-blind-vi", "--out-dir", str(blind_ok), "--json",
            ])
            with self.assertRaises(cm.NWUError) as ctx_bp:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_T1", "--batch", bid,
                    "--chapters", "1-2", "--mode", "w4-semantic", "--out-dir", str(blind_ok), "--json",
                ])
            self.assertEqual(ctx_bp.exception.code, "BLIND_DIR_PROTECTED")

            # 5. reduce-staging preserves per-proposal chapters/variants/source_line, W4 before/after/coords,
            #    2-char CJK alias clustering, staging-relative out path, and rejects stale sibling slice_manifest.json
            w2_sub = bd / "staging" / "w2_sub"
            w2_sub.mkdir(parents=True, exist_ok=True)
            w2_j = w2_sub / "win.jsonl"
            w2_j.write_text(
                json.dumps({"record_type": "finding", "op": "new_term", "term_cn": "青龙殿", "variants": ["青龍殿"], "proposed_target": "Thanh Long Điện", "branch": "A", "chapters": [1]}) + "\n",
                encoding="utf-8",
            )
            w2_red = bd / "staging" / "w2_t1_red.json"
            res_r2, _ = batch._dispatch([
                "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_E05_T1", "--batch", bid,
                "--stage", "w2", "--inputs", str(w2_j), "--out", str(w2_red), "--json",
            ])
            self.assertEqual(res_r2["out"], "w2_t1_red.json")
            r2_prop = json.loads(w2_red.read_text(encoding="utf-8"))["single_window"][0]["proposals"][0]
            self.assertEqual(r2_prop["source_line"], 1)
            self.assertEqual(r2_prop["chapters"], [1])
            self.assertEqual(r2_prop["variants"], ["青龍殿"])

            # Stale sibling slice_manifest.json must fail-closed with STAGING_AUTHORITY_STALE
            _write_json(w2_sub / "slice_manifest.json", {"authority_version": 999})
            with self.assertRaises(cm.NWUError) as ctx_sp:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_E05_T1", "--batch", bid,
                    "--stage", "w2", "--inputs", str(w2_j), "--out", str(w2_red), "--json",
                ])
            self.assertEqual(ctx_sp.exception.code, "STAGING_AUTHORITY_STALE")

            # W4 reduce-staging: identical sentence at 2 different lines => 2 distinct loci; 2-char CJK alias cluster detected;
            # --wave-hints fails closed on stale reader_sha256 & malformed families: [42]
            w4_j = bd / "staging" / "w4_t1.jsonl"
            w4_j.write_text(
                "\n".join([
                    json.dumps({"record_type": "finding", "finding_id": "F1", "chapter_id": 1, "coord_mode": "absolute_line", "line": 3, "anchor": "same", "before_line": "x", "after_line": "y", "family_id": "PRONOUN_林青_早期", "reason": "r1"}),
                    json.dumps({"record_type": "finding", "finding_id": "F2", "chapter_id": 1, "coord_mode": "absolute_line", "line": 9, "anchor": "same", "before_line": "x", "after_line": "y", "family_id": "PRONOUN_林青_晚期", "reason": "r2"}),
                ]) + "\n",
                encoding="utf-8",
            )
            w4_red = bd / "staging" / "w4_t1_red.json"
            res_r4, _ = batch._dispatch([
                "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_E05_T1", "--batch", bid,
                "--stage", "w4", "--inputs", str(w4_j), "--out", str(w4_red), "--json",
            ])
            self.assertEqual(res_r4["out"], "w4_t1_red.json")
            self.assertEqual(res_r4["summary"]["distinct_loci_count"], 2)
            r4_doc = json.loads(w4_red.read_text(encoding="utf-8"))
            self.assertEqual(len(r4_doc["possible_family_alias_clusters"]), 1)
            self.assertEqual(r4_doc["possible_family_alias_clusters"][0]["shared_token"], "林青")
            self.assertEqual(r4_doc["families"][0]["loci"][0]["before"], "x")
            self.assertEqual(r4_doc["families"][0]["loci"][0]["after"], "y")
            self.assertEqual(r4_doc["families"][0]["loci"][0]["source_line"], 1)

            # Mutate Reader -> --wave-hints MUST fail closed with WAVE_HINTS_READER_STALE before writing files
            (bd / "Reader_CURRENT.txt").write_text(reader_txt.replace("vào", "bước vào"), encoding="utf-8", newline="\n")
            stale_wh_dir = bd / "staging" / "w4_stale_rdr"
            with self.assertRaises(cm.NWUError) as ctx_rs:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_T1", "--batch", bid,
                    "--chapters", "1-2", "--mode", "w4-semantic", "--wave-hints", str(w4_red), "--out-dir", str(stale_wh_dir), "--json",
                ])
            self.assertEqual(ctx_rs.exception.code, "WAVE_HINTS_READER_STALE")
            self.assertFalse(stale_wh_dir.exists())

            # Malformed families: [42] with matching reader_sha256 MUST fail closed before writing files
            bad_wh_elem = bd / "staging" / "bad_wh_elem.json"
            _write_json(
                bad_wh_elem,
                {
                    "novel_id": "SYNTH_E05_T1",
                    "batch_id": bid,
                    "authority_version": cm.get_live_authority_version(nd),
                    "reader_sha256": cm.sha256_file(bd / "Reader_CURRENT.txt"),
                    "families": [42],
                },
            )
            with self.assertRaises(cm.NWUError) as ctx_we:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_T1", "--batch", bid,
                    "--chapters", "1-2", "--mode", "w4-semantic", "--wave-hints", str(bad_wh_elem), "--out-dir", str(stale_wh_dir), "--json",
                ])
            self.assertEqual(ctx_we.exception.code, "INVALID_WAVE_HINTS_FORMAT")
            self.assertFalse(stale_wh_dir.exists())

            # 6. Fenced code block mentioning '# CAST - CHARACTER GENDERS' MUST NOT suppress real Cast injection
            fenced_brief = (
                "# Lane B W3_DIRECT Brief (SYNTH_E05_T1 / C1_2)\n"
                "Example:\n```markdown\n# CAST - CHARACTER GENDERS\n- fake\n```\n"
            ).encode("utf-8")
            prefix_txt, cast_cnt = batch._build_w3_static_prefix_text(
                novel_dir=nd,
                batch_dir=bd,
                style_yaml_bytes=fenced_brief,
                source_text="青龙走进青龙殿",
                is_agent_direct_brief=True,
            )
            self.assertEqual(cast_cnt, 1)
            self.assertIn("## 3. Cast Gender Block", prefix_txt)
            self.assertIn("Thanh Long", prefix_txt)

    def test_tier2_astra_blind_qa_regressions_nwu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            terms = [
                _make_master_term("T1", "甲乙", "Giáp Ất", category="entity.character", gender="male", scope="global"),
                _make_master_term("T2", "丙丁", "Bính Đinh", category="entity.location", gender="not_applicable", scope="contextual"),
            ]
            nd, bd, bid = _seed_novel_and_batch(
                ws,
                "SYNTH_E05_T2",
                [
                    (1, "一", "甲乙丙丁在甲乙丙丁出现。"),
                    (2, "二", "再次见到甲乙丙丁。"),
                ],
                terms=terms,
            )
            # 1. pending-terms preserves boundary-spanning compound 甲乙丙丁 when 甲乙 and 丙丁 are adjacent known terms
            pt_out = bd / "staging" / "pt_t2.json"
            batch._dispatch([
                "--workspace", str(ws), "pending-terms", "--novel", "SYNTH_E05_T2", "--batch", bid,
                "--source-clean", str(bd / "SOURCE_CLEAN.txt"), "--out", str(pt_out), "--json",
            ])
            cands = {c["term_cn"] for c in json.loads(pt_out.read_text(encoding="utf-8"))["pending_candidates"]}
            self.assertIn("甲乙丙丁", cands)

            # 2. 4-space indented code line '# CAST - CHARACTER GENDERS' MUST NOT suppress real Cast injection
            indented_brief = (
                "# Lane B W3_DIRECT Brief (SYNTH_E05_T2 / C1_2)\n"
                "    # CAST - CHARACTER GENDERS\n"
                "    - fake\n"
            ).encode("utf-8")
            prefix_txt, cast_cnt = batch._build_w3_static_prefix_text(
                novel_dir=nd, batch_dir=bd, style_yaml_bytes=indented_brief, source_text="甲乙丙丁", is_agent_direct_brief=True,
            )
            self.assertEqual(cast_cnt, 1)
            self.assertIn("## 3. Cast Gender Block", prefix_txt)

            # 3. reduce-staging: same-window subdir with 2 JSONLs counts as window_count == 1 (NOT multi_window_agreed);
            #    partial W4 pin (authority_version only, missing reader_sha256) yields live_snapshot_unpinned_inputs;
            #    writing to slice_manifest.json or inside a blind dir fails closed; corrupt manifest blocks w4-semantic
            reader_txt = "Chương 1: Một\n\nGiáp Ất xuất hiện.\n\nChương 2: Hai\n\nGiáp Ất rời đi.\n"
            (bd / "RAW0.txt").write_text(reader_txt, encoding="utf-8", newline="\n")
            (bd / "Reader_CURRENT.txt").write_text(reader_txt, encoding="utf-8", newline="\n")
            _write_json(bd / "BATCH_GLOSSARY.json", {"name": "SYNTH_E05_T2", "source_lang": "zh", "target_lang": "vi", "terms": []})
            blind_dir = bd / "staging" / "blind_t2"
            batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_T2", "--batch", bid,
                "--chapters", "1-2", "--mode", "w4-blind-vi", "--out-dir", str(blind_dir), "--json",
            ])
            same_win = bd / "staging" / "win_01"
            same_win.mkdir(parents=True, exist_ok=True)
            j1 = same_win / "a.jsonl"
            j2 = same_win / "b.jsonl"
            row_w2 = json.dumps({"record_type": "finding", "op": "new_term", "term_cn": "甲乙丙丁", "proposed_target": "Giáp Ất Bính Đinh", "branch": "A", "chapters": [1]}) + "\n"
            j1.write_text(row_w2, encoding="utf-8")
            j2.write_text(row_w2, encoding="utf-8")
            w2_out = bd / "staging" / "w2_same_win.json"
            res_sw, _ = batch._dispatch([
                "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_E05_T2", "--batch", bid,
                "--stage", "w2", "--inputs", str(j1), str(j2), "--out", str(w2_out), "--json",
            ])
            self.assertEqual(res_sw["summary"]["multi_window_agreed_count"], 0)
            self.assertEqual(res_sw["summary"]["single_window_count"], 1)

            with self.assertRaises(cm.NWUError) as ctx_resv:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_E05_T2", "--batch", bid,
                    "--stage", "w2", "--inputs", str(j1), "--out", str(blind_dir / "slice_manifest.json"), "--json",
                ])
            self.assertEqual(ctx_resv.exception.code, "RESERVED_MANIFEST_FILENAME")

            with self.assertRaises(cm.NWUError) as ctx_bd:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_E05_T2", "--batch", bid,
                    "--stage", "w2", "--inputs", str(j1), "--out", str(blind_dir / "report.json"), "--json",
                ])
            self.assertEqual(ctx_bd.exception.code, "BLIND_DIR_PROTECTED")

            # Partial W4 pin (authority_version without reader_sha256) -> live_snapshot_unpinned_inputs
            w4_part = bd / "staging" / "w4_partial_pin.jsonl"
            w4_part.write_text(
                json.dumps({"record_type": "finding", "finding_id": "F1", "chapter_id": 1, "authority_version": cm.get_live_authority_version(nd), "anchor": "a"}) + "\n",
                encoding="utf-8",
            )
            w4_part_out = bd / "staging" / "w4_partial_out.json"
            res_pp, _ = batch._dispatch([
                "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_E05_T2", "--batch", bid,
                "--stage", "w4", "--inputs", str(w4_part), "--out", str(w4_part_out), "--json",
            ])
            self.assertEqual(res_pp["pin_provenance"], "live_snapshot_unpinned_inputs")

            # Corrupt slice_manifest.json MUST block w4-semantic fail-closed
            (blind_dir / "slice_manifest.json").write_text("{truncated", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx_cor:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window", "--novel", "SYNTH_E05_T2", "--batch", bid,
                    "--chapters", "1-2", "--mode", "w4-semantic", "--out-dir", str(blind_dir), "--json",
                ])
            self.assertEqual(ctx_cor.exception.code, "BLIND_DIR_PROTECTED")


if __name__ == "__main__":
    unittest.main()
