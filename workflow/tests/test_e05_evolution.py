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
            cp3 = c3["pack_meta"]["continuity_pin"]
            self.assertNotIn("provisional_newterms_pins", cp3)
            self.assertEqual(cp3["provisional_newterms_count"], 2)
            self.assertEqual(cp3["provisional_newterms_pinned_up_to"], c2["chunk_id"])
            self.assertRegex(cp3["provisional_newterms_digest_sha256"], r"^[0-9a-f]{64}$")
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

    def test_projected_agent_direct_check_a51_passes_and_catches_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid = _seed_novel_and_batch(
                ws,
                "SYNTH_A51_PROJ",
                [(1, "序章", "林青走入山门。")],
                w3_lane="agent_direct",
                w3_adapter="agent_direct",
            )
            bg_path = bd / "BATCH_GLOSSARY.json"
            st_path = bd / "STYLE.yaml"
            _write_json(
                bg_path,
                {
                    "name": "SYNTH_A51_PROJ",
                    "source_lang": "zh",
                    "target_lang": "vi",
                    "terms": [{"source": "林青", "target": "Lâm Thanh", "category": "character", "gender": "male"}],
                },
            )
            st_path.write_text("translation: |-\n  Dịch chuẩn xác.\n", encoding="utf-8", newline="\n")
            bg_raw_sha = cm.sha256_file(bg_path)
            st_raw_sha = cm.sha256_file(st_path)

            deliv_dir = bd / "deliveries" / "DEL_A51_PROJ"
            integrity._dispatch([
                "--workspace", str(ws), "project-w2-delivery",
                "--novel", "SYNTH_A51_PROJ", "--batch", bid,
                "--adapter", "agent_direct", "--out-dir", str(deliv_dir), "--json",
            ])
            w2_dec = bd / "staging" / "w2_decisions.json"
            _write_json(w2_dec, {"decisions": []})
            rcpt_p = bd / "deliveries" / "DEL_A51_PROJ_receipt.json"
            _write_json(
                rcpt_p,
                {
                    "novel_id": "SYNTH_A51_PROJ",
                    "edition_id": "ed1",
                    "batch_id": bid,
                    "delivery_id": "DEL_A51_PROJ",
                    "lineage_proven": True,
                    "master_sha256": cm.sha256_file(nd / "MASTER_GLOSSARY.json"),
                    "batch_glossary_sha256": bg_raw_sha,
                    "style_sha256": st_raw_sha,
                },
            )
            integrity._dispatch([
                "--workspace", str(ws), "verify-w2-delivery",
                "--novel", "SYNTH_A51_PROJ", "--batch", bid,
                "--out-dir", str(deliv_dir), "--w2-decisions", str(w2_dec),
                "--delivery-receipt", str(rcpt_p), "--adapter", "agent_direct", "--json",
            ])

            nxt, _ = batch._dispatch([
                "--workspace", str(ws), "w3-next",
                "--novel", "SYNTH_A51_PROJ", "--batch", bid,
                "--session", "S_W3_TR", "--soft-max-cjk", "100", "--json",
            ])
            chk = nxt["claimed_chunks"][0]
            out_p = bd / chk["output_relpath"]
            nt_p = bd / chk["newterms_relpath"]
            out_p.write_text("Chương 1: Tự chương\n\nLâm Thanh bước vào sơn môn.\n", encoding="utf-8", newline="\n")
            nt_p.write_text("source\ttarget\tcategory\n", encoding="utf-8", newline="\n")
            integrity._dispatch([
                "--workspace", str(ws), "validate-w3-chunk",
                "--novel", "SYNTH_A51_PROJ", "--batch", bid,
                "--chunk-id", chk["chunk_id"], "--output", str(out_p), "--newterms", str(nt_p),
                "--lane-generation", str(chk["lane_generation"]), "--attempt-id", str(chk["attempt_id"]), "--json",
            ])
            batch._dispatch([
                "--workspace", str(ws), "w3-record",
                "--novel", "SYNTH_A51_PROJ", "--batch", bid,
                "--chunk-id", chk["chunk_id"], "--session", "S_W3_TR",
                "--lane-generation", str(chk["lane_generation"]), "--attempt-id", str(chk["attempt_id"]),
                "--input-pack-sha", chk["input_pack_sha256"],
                "--output-sha", cm.sha256_file(out_p),
                "--status", "validated", "--json",
            ])
            merged_raw0 = bd / "staging" / "W3_DIRECT_MERGED_RAW0.txt"
            integrity._dispatch([
                "--workspace", str(ws), "merge-w3-direct",
                "--novel", "SYNTH_A51_PROJ", "--batch", bid, "--json",
            ])
            self.assertTrue(merged_raw0.is_file())
            intake_res, _ = integrity._dispatch([
                "--workspace", str(ws), "intake-raw0",
                "--novel", "SYNTH_A51_PROJ", "--batch", bid,
                "--raw0", str(merged_raw0), "--delivery-id", "DEL_A51_PROJ",
                "--origin", "w3_direct", "--session", "S_W4_QA", "--json",
            ])
            raw0_sha = intake_res["raw0_sha"]
            now = cm.utc_now_iso()
            auth_v = cm.get_live_authority_version(nd)
            ledger_rows = [
                {
                    "operation_id": "OP_RAD_1", "pass_id": "W4_R1", "chapter_id": 1,
                    "state": "radar_done", "input_sha256": raw0_sha, "coord_mode": "absolute_line",
                    "action": "NO_PROMOTION", "family_id": None, "finding_id": None,
                    "root_issue_id": None, "candidate_key": None, "owner_job": "JOB3_REVIEW_ONLY",
                    "consumer": "check-a51", "action_status": "no_promotion",
                    "review_mode": "N/A", "verdict": "N/A", "review_package_sha256": None,
                    "reader_readback_sha": raw0_sha, "blocking_level": "NONE", "fix_loop_count": 0,
                    "scope_expansion_reason": None, "evidence_ref": None, "readback_sha": None,
                    "session_id": "S_W4_QA", "timestamp": now,
                },
                {
                    "operation_id": "OP_SEM_1", "pass_id": "W4_SEM", "chapter_id": 1,
                    "state": "semantic_reviewed", "input_sha256": raw0_sha, "coord_mode": "absolute_line",
                    "action": "NO_PROMOTION", "family_id": None, "finding_id": None,
                    "root_issue_id": None, "candidate_key": None, "owner_job": "JOB3_REVIEW_ONLY",
                    "consumer": "check-a51", "action_status": "no_promotion",
                    "review_mode": "N/A", "verdict": "N/A", "review_package_sha256": None,
                    "reader_readback_sha": raw0_sha, "blocking_level": "NONE", "fix_loop_count": 0,
                    "scope_expansion_reason": None, "evidence_ref": None, "readback_sha": None,
                    "session_id": "S_W4_QA", "timestamp": now,
                },
                {
                    "operation_id": "OP_SUM", "pass_id": "W4_CLOSE", "chapter_id": None,
                    "state": "summary", "input_sha256": raw0_sha, "coord_mode": "absolute_line",
                    "action": "SUMMARY", "family_id": None, "finding_id": None,
                    "root_issue_id": None, "candidate_key": None, "owner_job": "JOB3_REVIEW_ONLY",
                    "consumer": "check-a51", "action_status": "summary_recorded",
                    "review_mode": "N/A", "verdict": "N/A", "review_package_sha256": None,
                    "reader_readback_sha": raw0_sha, "blocking_level": "NONE", "fix_loop_count": 0,
                    "scope_expansion_reason": None, "evidence_ref": None, "readback_sha": None,
                    "session_id": "S_W4_QA", "timestamp": now,
                },
            ]
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(ledger_rows))
            batch._dispatch(["--workspace", str(ws), "mark-reviewed", "--novel", "SYNTH_A51_PROJ", "--batch", bid, "--chapters", "1", "--input-sha", raw0_sha])
            batch._dispatch(["--workspace", str(ws), "diff-master", "--novel", "SYNTH_A51_PROJ", "--batch", bid])

            res_ok, _ = integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_A51_PROJ", "--batch", bid, "--json"])
            self.assertEqual(res_ok["status"], "PASS")
            self.assertEqual(res_ok["live_authority_version"], auth_v)

            # Tampering projected W3_DIRECT_BRIEF.md OR batch STYLE.yaml OR missing receipt MUST fail closed!
            brief_p = deliv_dir / "W3_DIRECT_BRIEF.md"
            orig_brief = brief_p.read_bytes()
            brief_p.write_bytes(orig_brief + b"\n# tampered\n")
            with self.assertRaises(cm.NWUError) as ctx_b:
                integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_A51_PROJ", "--batch", bid])
            self.assertTrue(any("A51_ADAPTER_DELIVERY_SHA_DRIFT:W3_DIRECT_BRIEF.md" in v for v in ctx_b.exception.details["violations"]))
            brief_p.write_bytes(orig_brief)

            orig_style = st_path.read_bytes()
            st_path.write_bytes(orig_style + b"\n  tampered\n")
            with self.assertRaises(cm.NWUError) as ctx_s:
                integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_A51_PROJ", "--batch", bid])
            self.assertTrue(any("A51_STYLE_YAML_SHA_DRIFT:receipt=" in v for v in ctx_s.exception.details["violations"]))
            st_path.write_bytes(orig_style)

            orig_rcpt = rcpt_p.read_bytes()
            rcpt_p.unlink()
            with self.assertRaises(cm.NWUError) as ctx_r:
                integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_A51_PROJ", "--batch", bid])
            self.assertTrue(any("A51_ADAPTER_DELIVERY_RECEIPT_MISSING:agent_direct:DEL_A51_PROJ" in v for v in ctx_r.exception.details["violations"]))
            rcpt_p.write_bytes(orig_rcpt)


class TestNWUv140WPNWU1(unittest.TestCase):
    """WP-NWU1: S2 (F01 + Q1 adjudication_receipt + expected_reviewers), S3 (d0c68aa E2E), S5 (multiline split), S7 (staging runner)."""

    def _lrec(
        self,
        op_id: str,
        ch_id: int | None,
        state: str,
        raw0_sha: str,
        *,
        action: str = "NO_PROMOTION",
        action_status: str = "no_promotion",
        finding_id: str | None = None,
        review_mode: str = "N/A",
        verdict: str = "N/A",
        pkg_sha: str | None = None,
        reader_sha: str | None = None,
        blocking_level: str = "NONE",
        evidence_ref: str | None = None,
        readback_sha: str | None = None,
        session_id: str = "S_MAIN",
        adjudication_receipt_ref: str | None = None,
    ) -> dict[str, Any]:
        rec: dict[str, Any] = {
            "operation_id": op_id,
            "pass_id": "P_V140",
            "chapter_id": ch_id,
            "state": state,
            "input_sha256": raw0_sha,
            "coord_mode": "absolute_line" if ch_id is not None else None,
            "action": action,
            "family_id": None,
            "finding_id": finding_id,
            "root_issue_id": None,
            "candidate_key": None,
            "owner_job": "JOB3_REVIEW_ONLY",
            "consumer": "check-a51",
            "action_status": action_status,
            "review_mode": review_mode,
            "verdict": verdict,
            "review_package_sha256": pkg_sha,
            "reader_readback_sha": reader_sha,
            "blocking_level": blocking_level,
            "fix_loop_count": 0,
            "scope_expansion_reason": None,
            "evidence_ref": evidence_ref,
            "readback_sha": readback_sha,
            "session_id": session_id,
            "timestamp": cm.utc_now_iso(),
        }
        if adjudication_receipt_ref is not None:
            rec["adjudication_receipt_ref"] = adjudication_receipt_ref
        return rec

    def _setup_w4_batch(self, ws: Path, novel_id: str) -> tuple[Path, Path, str, str, str]:
        nd, bd, bid = _seed_novel_and_batch(
            ws,
            novel_id,
            [(1, "第1章 开端", "林青走进星澜殿，准备接受考验。"), (2, "第2章 续篇", "林青继续前行，穿过长廊。")],
            w3_lane="external_tbl",
            w3_adapter="tbl",
        )
        rdr_txt = (
            "Chương 1: Khởi đầu\n\n"
            "Lâm Thanh bước vào Tinh Lan Điện. Hắn chuẩn bị nhận khảo nghiệm.\n\n"
            "Chương 2: Tiếp theo\n\n"
            "Lâm Thanh tiếp tục tiến bước, băng qua hành lang dài.\n"
        )
        (bd / "BATCH_GLOSSARY.json").write_text(json.dumps({"terms": []}) + "\n", encoding="utf-8", newline="\n")
        (bd / "STYLE.yaml").write_text("voice: natural\n", encoding="utf-8", newline="\n")
        (bd / "RAW0.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")
        (bd / "Reader_CURRENT.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")
        raw0_sha = cm.sha256_file(bd / "RAW0.txt")
        style_sha = cm.sha256_file(bd / "STYLE.yaml")
        bs = json.loads((bd / "BATCH_STATE.json").read_text(encoding="utf-8"))
        bs.update({
            "source_clean_sha": cm.sha256_file(bd / "SOURCE_CLEAN.txt"),
            "batch_glossary_sha": cm.sha256_file(bd / "BATCH_GLOSSARY.json"),
            "master_sha256": cm.sha256_file(nd / "MASTER_GLOSSARY.json"),
            "lineage_proven": True,
            "delivery_id": f"DEL_{novel_id}",
            "style_yaml_sha": style_sha,
            "style_yaml_sha_at_raw0": style_sha,
            "raw0_sha": raw0_sha,
            "reader_current_sha": raw0_sha,
            "stage": "W4",
            "current_gate": "W4_INTAKE_DONE",
        })
        _write_json(bd / "BATCH_STATE.json", bs)
        batch._dispatch(["--workspace", str(ws), "mark-reviewed", "--novel", novel_id, "--batch", bid, "--chapters", "1-2", "--input-sha", raw0_sha])
        batch._dispatch(["--workspace", str(ws), "diff-master", "--novel", novel_id, "--batch", bid])
        return nd, bd, bid, raw0_sha, raw0_sha

    def test_s2_f01_order_independent_q1_adjudication_and_expected_reviewers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid, raw0_sha, live_sha = self._setup_w4_batch(ws, "SYNTH_F01")
            pkg_dir = bd / "staging" / "rpkg"
            pkg_dir.mkdir(parents=True, exist_ok=True)
            pkg1 = pkg_dir / "qa1.jsonl"
            pkg1.write_text(
                json.dumps({
                    "finding_id": "F001", "review_mode": "INDEPENDENT", "verdict": "PASS",
                    "input_sha256": raw0_sha, "reader_readback_sha": live_sha, "session_id": "SES_QA1",
                }) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            pkg1_sha = cm.sha256_file(pkg1)
            pkg2 = pkg_dir / "qa2.jsonl"
            pkg2.write_text(
                json.dumps({
                    "finding_id": "F001", "review_mode": "INDEPENDENT", "verdict": "PASS",
                    "input_sha256": raw0_sha, "reader_readback_sha": live_sha, "session_id": "SES_QA2",
                }) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            pkg2_sha = cm.sha256_file(pkg2)

            base_rows = [
                self._lrec("R1", 1, "radar_done", raw0_sha),
                self._lrec("R2", 2, "radar_done", raw0_sha),
                self._lrec("S1", 1, "semantic_reviewed", raw0_sha),
                self._lrec("S2", 2, "semantic_reviewed", raw0_sha),
                self._lrec("SM", None, "summary", raw0_sha, action="SUMMARY", action_status="summary_recorded"),
            ]
            qa2_fail = self._lrec(
                "Q2_F", 1, "semantic_reviewed", raw0_sha,
                action="KEEP", action_status="open", finding_id="F001",
                review_mode="INDEPENDENT", verdict="FAIL",
                reader_sha=live_sha, blocking_level="A", session_id="SES_QA2",
            )
            qa1_pass = self._lrec(
                "Q1_P", 1, "verified", raw0_sha,
                action="KEEP", action_status="kept", finding_id="F001",
                review_mode="INDEPENDENT", verdict="PASS",
                pkg_sha=pkg1_sha, reader_sha=live_sha, blocking_level="A",
                evidence_ref="staging/rpkg/qa1.jsonl", session_id="SES_QA1",
            )

            # 1. Order 1 (QA2 FAIL -> QA1 PASS) AND Order 2 (QA1 PASS -> QA2 FAIL) BOTH block!
            for order_label, pair in (("fail_then_pass", [qa2_fail, qa1_pass]), ("pass_then_fail", [qa1_pass, qa2_fail])):
                (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(base_rows + pair))
                with self.assertRaises(cm.NWUError, msg=order_label) as ctx:
                    integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_F01", "--batch", bid])
                self.assertTrue(
                    any("A51_BLOCKING_SESSION_DISAGREEMENT:1:F001" in v for v in ctx.exception.details["violations"]),
                    (order_label, ctx.exception.details["violations"]),
                )

            # 2. Q1 adjudication_receipt WITHOUT QA 1 INDEPENDENT PASS MUST FAIL (anti-waiver!)
            adj_p = bd / "staging" / "adj_f001.json"
            adj_doc = {
                "ceo_approved": True,
                "novel_id": "SYNTH_F01",
                "batch_id": bid,
                "chapter_id": 1,
                "finding_id": "F001",
                "live_reader_sha": live_sha,
                "disputing_sessions": ["SES_QA1", "SES_QA2"],
                "primary_evidence_summary": "Verified against SOURCE_CLEAN.txt line 3 and MASTER_GLOSSARY Tinh Lan Dien.",
                "decision_basis": "CEO_CONFIRMED_QA1_OVER_QA2_FALSE_POSITIVE",
            }
            _write_json(adj_p, adj_doc)
            adj_sum = self._lrec(
                "ADJ_1", 1, "summary", raw0_sha,
                action="SUMMARY", action_status="summary_recorded", finding_id="F001",
                reader_sha=live_sha, session_id="S_MAIN",
                adjudication_receipt_ref="staging/adj_f001.json",
            )
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(base_rows + [qa2_fail, adj_sum]))
            with self.assertRaises(cm.NWUError) as ctx_waive:
                integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_F01", "--batch", bid])
            self.assertTrue(
                any("A51_ADJUDICATION_MISSING_INDEPENDENT_PASS:1:F001" in v for v in ctx_waive.exception.details["violations"]),
                ctx_waive.exception.details["violations"],
            )

            # 3. Valid Q1 adjudication_receipt WITH simultaneous QA 1 INDEPENDENT PASS passes while keeping QA 2 FAIL verbatim!
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(base_rows + [qa1_pass, qa2_fail, adj_sum]))
            res_adj, _ = integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_F01", "--batch", bid])
            self.assertEqual(res_adj["status"], "PASS")
            self.assertEqual(len(res_adj["adjudicated_findings"]), 1)
            self.assertEqual(res_adj["adjudicated_findings"][0]["failing_sessions"], ["SES_QA2"])
            self.assertIn('"verdict": "FAIL"', (bd / "QA_LEDGER.jsonl").read_text(encoding="utf-8"))

            # 4. Stale live_reader_sha in adjudication_receipt fails closed
            _write_json(adj_p, {**adj_doc, "live_reader_sha": "0" * 64})
            with self.assertRaises(cm.NWUError) as ctx_bad_adj:
                integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_F01", "--batch", bid])
            self.assertTrue(
                any("A51_ADJUDICATION_RECEIPT_INVALID:1:F001" in v for v in ctx_bad_adj.exception.details["violations"]),
                ctx_bad_adj.exception.details["violations"],
            )

            # 5. Phase 2b REDTEAM_CHALLENGE: FAIL blocks, withdrawal unblocks with QA 1 PASS, closing substitution blocked!
            rt_fail = self._lrec(
                "RT_F", 1, "semantic_reviewed", raw0_sha,
                action="KEEP", action_status="open", finding_id="F001",
                review_mode="REDTEAM_CHALLENGE", verdict="FAIL",
                reader_sha=live_sha, blocking_level="A", session_id="SES_QA2",
            )
            rt_withdraw = self._lrec(
                "RT_W", 1, "semantic_reviewed", raw0_sha,
                action="SUMMARY", action_status="summary_recorded", finding_id="F001",
                review_mode="REDTEAM_CHALLENGE", verdict="PASS",
                reader_sha=live_sha, blocking_level="A", session_id="SES_QA2",
            )
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(base_rows + [qa1_pass, rt_fail]))
            with self.assertRaises(cm.NWUError) as ctx_rt:
                integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_F01", "--batch", bid])
            self.assertTrue(any("A51_BLOCKING_SESSION_DISAGREEMENT:1:F001" in v for v in ctx_rt.exception.details["violations"]))

            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(base_rows + [qa1_pass, rt_fail, rt_withdraw]))
            res_rt_ok, _ = integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_F01", "--batch", bid])
            self.assertEqual(res_rt_ok["status"], "PASS")

            # REDTEAM_CHALLENGE cannot substitute for INDEPENDENT PASS
            rt_sub = self._lrec(
                "RT_SUB", 1, "verified", raw0_sha,
                action="KEEP", action_status="kept", finding_id="F001",
                review_mode="REDTEAM_CHALLENGE", verdict="PASS",
                pkg_sha=pkg2_sha, reader_sha=live_sha, blocking_level="A",
                evidence_ref="staging/rpkg/qa2.jsonl", session_id="SES_QA2",
            )
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(base_rows + [rt_sub]))
            with self.assertRaises(cm.NWUError) as ctx_sub:
                integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_F01", "--batch", bid])
            self.assertTrue(any("A51_REVIEW_SUBSTITUTION_FORBIDDEN" in v for v in ctx_sub.exception.details["violations"]))

            # 6. Optional expected_reviewers=2 on review_pkg_manifest.json: same session twice fails, 2 distinct pass!
            _write_json(
                pkg_dir / "review_pkg_manifest.json",
                {"schema_version": 1, "expected_reviewers": 2, "dual_review_scope": {"finding_ids": ["F001"]}},
            )
            qa1_dup = {**qa1_pass, "operation_id": "Q1_P2"}
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(base_rows + [qa1_pass, qa1_dup]))
            with self.assertRaises(cm.NWUError) as ctx_dup:
                integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_F01", "--batch", bid])
            self.assertTrue(
                any("A51_INSUFFICIENT_DISTINCT_REVIEWERS:1:F001:required=2:actual=1" in v for v in ctx_dup.exception.details["violations"]),
                ctx_dup.exception.details["violations"],
            )
            qa2_pass = {**qa1_pass, "operation_id": "Q2_P", "session_id": "SES_QA2", "review_package_sha256": pkg2_sha, "evidence_ref": "staging/rpkg/qa2.jsonl"}
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(base_rows + [qa1_pass, qa2_pass]))
            res_2ok, _ = integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_F01", "--batch", bid])
            self.assertEqual(res_2ok["status"], "PASS")

    def test_s3_d0c68aa_receipt_master_source_sha_and_w2_to_w5_e2e(self) -> None:
        from workflow.helpers import export

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid = _seed_novel_and_batch(
                ws,
                "SYNTH_E2E_W2W5",
                [(1, "第1章 启程", "林青站在星澜殿门前，眺望远方山岳，心中暗自下定决心。")],
                w3_lane="agent_direct",
                w3_adapter="agent_direct",
            )
            deliv_dir = bd / "deliveries" / "DEL_E2E_W2W5"
            integrity._dispatch([
                "--workspace", str(ws), "project-w2-delivery",
                "--novel", "SYNTH_E2E_W2W5", "--batch", bid, "--out-dir", str(deliv_dir), "--json",
            ])
            rcpt_p = bd / "deliveries" / "delivery_receipt_DEL_E2E_W2W5.json"
            _write_json(rcpt_p, {
                "novel_id": "SYNTH_E2E_W2W5",
                "edition_id": "ed1",
                "batch_id": bid,
                "delivery_id": "DEL_E2E_W2W5",
                "lineage_proven": True,
                "master_sha256": cm.sha256_file(nd / "MASTER_GLOSSARY.json"),
                "source_clean_sha": cm.sha256_file(bd / "SOURCE_CLEAN.txt"),
            })
            w2d_p = bd / "staging" / "w2d.json"
            _write_json(w2d_p, {"decisions": []})
            ver, _ = integrity._dispatch([
                "--workspace", str(ws), "verify-w2-delivery",
                "--novel", "SYNTH_E2E_W2W5", "--batch", bid,
                "--out-dir", str(deliv_dir), "--delivery-receipt", str(rcpt_p), "--w2-decisions", str(w2d_p),
            ])
            self.assertEqual(ver["status"], "PASS")

            nxt, _ = batch._dispatch([
                "--workspace", str(ws), "w3-next",
                "--novel", "SYNTH_E2E_W2W5", "--batch", bid, "--session", "S_W3_TRANS",
            ])
            chk = nxt["claimed_chunks"][0]
            out_p = bd / chk["output_relpath"]
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(
                "Chương 1: Khởi hành\n\nLâm Thanh đứng trước cửa Tinh Lan Điện, dõi mắt nhìn về dãy núi xa xăm, trong lòng thầm hạ quyết tâm.\n",
                encoding="utf-8",
                newline="\n",
            )
            integrity._dispatch([
                "--workspace", str(ws), "validate-w3-chunk",
                "--novel", "SYNTH_E2E_W2W5", "--batch", bid,
                "--chunk-id", chk["chunk_id"],
                "--attempt-id", str(chk["attempt_id"]),
                "--lane-generation", str(chk["lane_generation"]),
                "--output", str(out_p),
            ])
            batch._dispatch([
                "--workspace", str(ws), "w3-record",
                "--novel", "SYNTH_E2E_W2W5", "--batch", bid,
                "--chunk-id", chk["chunk_id"], "--attempt-id", str(chk["attempt_id"]),
                "--lane-generation", str(chk["lane_generation"]),
                "--session", "S_W3_TRANS", "--input-pack-sha", chk["input_pack_sha256"],
                "--output-sha", cm.sha256_file(out_p), "--status", "validated",
            ])
            integrity._dispatch(["--workspace", str(ws), "merge-w3-direct", "--novel", "SYNTH_E2E_W2W5", "--batch", bid])
            intake, _ = integrity._dispatch([
                "--workspace", str(ws), "intake-raw0",
                "--novel", "SYNTH_E2E_W2W5", "--batch", bid,
                "--raw0", str(bd / "staging" / "W3_DIRECT_MERGED_RAW0.txt"),
                "--delivery-id", "DEL_E2E_W2W5", "--origin", "w3_direct", "--session", "S_W4_FRESH",
            ])
            raw0_sha = intake["raw0_sha"]
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes([
                self._lrec("R1", 1, "radar_done", raw0_sha, session_id="S_W4_FRESH"),
                self._lrec("S1", 1, "semantic_reviewed", raw0_sha, session_id="S_W4_FRESH"),
                self._lrec("SM", None, "summary", raw0_sha, action="SUMMARY", action_status="summary_recorded", session_id="S_W4_FRESH"),
            ]))
            batch._dispatch(["--workspace", str(ws), "mark-reviewed", "--novel", "SYNTH_E2E_W2W5", "--batch", bid, "--chapters", "1", "--input-sha", raw0_sha])
            batch._dispatch(["--workspace", str(ws), "diff-master", "--novel", "SYNTH_E2E_W2W5", "--batch", bid])

            a51, _ = integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_E2E_W2W5", "--batch", bid])
            self.assertEqual(a51["status"], "PASS")

            # Negative tamper controls on receipt master_sha256 & source_clean_sha
            orig_rcpt = json.loads(rcpt_p.read_text(encoding="utf-8"))
            _write_json(rcpt_p, {**orig_rcpt, "master_sha256": "a" * 64})
            with self.assertRaises(cm.NWUError) as ctx_m:
                integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_E2E_W2W5", "--batch", bid])
            self.assertTrue(any("A51_DELIVERY_RECEIPT_MASTER_SHA_DRIFT" in v for v in ctx_m.exception.details["violations"]))

            _write_json(rcpt_p, {**orig_rcpt, "source_clean_sha": "b" * 64})
            with self.assertRaises(cm.NWUError) as ctx_s:
                integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_E2E_W2W5", "--batch", bid])
            self.assertTrue(any("A51_DELIVERY_RECEIPT_SOURCE_CLEAN_SHA_DRIFT" in v for v in ctx_s.exception.details["violations"]))
            _write_json(rcpt_p, orig_rcpt)

            # Complete W5 export cleanly!
            exp_dir = bd / "exports" / "E2E_OUT"
            exp_res, _ = export._dispatch([
                "--workspace", str(ws), "w5-export",
                "--novel", "SYNTH_E2E_W2W5", "--batch", bid,
                "--hako-range", "1-1", "--out-dir", str(exp_dir),
            ])
            self.assertEqual(exp_res["status"], "OK")
            self.assertTrue(Path(exp_res["full_reader_path"]).is_file())

    def test_s5_opt_in_multiline_paragraph_split_guards_and_exact_rollback(self) -> None:
        from workflow.helpers import guarded_patch

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid, raw0_sha, before_sha = self._setup_w4_batch(ws, "SYNTH_SPLIT")
            # Seed a numeric NEGATIVE_KEEP sitting AFTER line 3 in chapter 1 (e.g. line 4)
            nk_entry = {
                "keep_id": "NK_CH1_L4",
                "type": "usage_correct",
                "chapter_id": 1,
                "source_exact": "khảo nghiệm",
                "coord_mode": "absolute_line",
                "anchor_ref": "line:4",
                "verdict_tag": "KEEP_EXACT",
                "reason": "test numeric line warning",
                "scope": "chapter",
                "provenance": "unit_test",
                "unchanged_verified": True,
            }
            (nd / "NEGATIVE_KEEP.jsonl").write_bytes(cm.dump_jsonl_bytes([nk_entry]))

            # 1. Without allow_paragraph_split -> fail closed
            p_no = bd / "staging" / "p_no.json"
            _write_json(p_no, {
                "expected_before_sha": before_sha,
                "coord_mode": "absolute_line",
                "edits": [{"line": 3, "expected_before": "Lâm Thanh bước vào Tinh Lan Điện. Hắn chuẩn bị nhận khảo nghiệm.", "replacement": "Lâm Thanh bước vào Tinh Lan Điện.\n\nHắn chuẩn bị nhận khảo nghiệm."}],
            })
            with self.assertRaises(cm.NWUError) as ctx_no:
                guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_SPLIT", "--batch", bid, "--patch-file", str(p_no)])
            self.assertEqual(ctx_no.exception.code, "MULTILINE_REPLACEMENT_UNSUPPORTED")

            # 2. Fake heading injection with allow_paragraph_split=True -> blocked by READER_CHAPTER_SET_DRIFT
            p_fake = bd / "staging" / "p_fake.json"
            _write_json(p_fake, {
                "expected_before_sha": before_sha,
                "coord_mode": "absolute_line",
                "edits": [{
                    "line": 3,
                    "allow_paragraph_split": True,
                    "expected_before": "Lâm Thanh bước vào Tinh Lan Điện. Hắn chuẩn bị nhận khảo nghiệm.",
                    "replacement": "Lâm Thanh bước vào Tinh Lan Điện.\n\nChương 99: Giả mạo\n\nHắn chuẩn bị nhận khảo nghiệm.",
                }],
            })
            with self.assertRaises(cm.NWUError) as ctx_fake:
                guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_SPLIT", "--batch", bid, "--patch-file", str(p_fake)])
            self.assertEqual(ctx_fake.exception.code, "READER_CHAPTER_SET_DRIFT")

            # 3. Valid opt-in paragraph split succeeds, emits line_count_changed & NEGATIVE_KEEP warning, isolates invalidation to ch1, and rolls back byte-exact!
            p_ok = bd / "staging" / "p_ok.json"
            _write_json(p_ok, {
                "expected_before_sha": before_sha,
                "coord_mode": "absolute_line",
                "edits": [{
                    "line": 3,
                    "allow_paragraph_split": True,
                    "expected_before": "Lâm Thanh bước vào Tinh Lan Điện. Hắn chuẩn bị nhận khảo nghiệm.",
                    "replacement": "Lâm Thanh bước vào Tinh Lan Điện.\n\nHắn chuẩn bị nhận khảo nghiệm.",
                    "reason": "Split merged dialogue paragraph",
                }],
            })
            res_ap, _ = guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_SPLIT", "--batch", bid, "--patch-file", str(p_ok)])
            self.assertTrue(res_ap["line_count_changed"])
            self.assertEqual(len(res_ap.get("reindexed_negative_keep_warnings") or []), 1)
            self.assertEqual(res_ap["reindexed_negative_keep_warnings"][0]["keep_id"], "NK_CH1_L4")
            after_sha = res_ap["after_sha"]
            self.assertNotEqual(after_sha, before_sha)
            # Invalidation isolated to ch1 (ch1 returns False, untouched ch2 still returns True!)
            self.assertFalse(cm._chapter_unchanged_since_reader_sha(bd, 1, before_sha, after_sha, candidate_line=1))
            self.assertTrue(cm._chapter_unchanged_since_reader_sha(bd, 2, before_sha, after_sha, candidate_line=7))

            # Byte-exact rollback restores original before_sha!
            rb_res, _ = guarded_patch._dispatch([
                "--workspace", str(ws), "rollback",
                "--novel", "SYNTH_SPLIT", "--batch", bid, "--delta-id", res_ap["delta_id"],
            ])
            self.assertEqual(rb_res["status"], "OK")
            self.assertEqual(cm.sha256_file(bd / "Reader_CURRENT.txt"), before_sha)

    def test_s7_staging_test_runner_behavioral_doc_parity_and_full_modules(self) -> None:
        self.assertTrue(integrity._has_behavioral_doc_tier3_patch([{"target_relpath": "AGENTS.md"}]))
        self.assertTrue(integrity._has_behavioral_doc_tier3_patch([{"target_relpath": "workflow/stages/W4_READER_QA.md"}]))
        self.assertTrue(integrity._has_behavioral_doc_tier3_patch([{"target_relpath": ".agents/rules/nwu-safety-invariants.md"}]))
        self.assertTrue(integrity._has_behavioral_doc_tier3_patch([{"target_relpath": ".agents/skills/nwu-reader-qa/SKILL.md"}]))
        self.assertFalse(integrity._has_behavioral_doc_tier3_patch([{"target_relpath": "capabilities/SKILL_ROUTER.md"}]))

        with tempfile.TemporaryDirectory() as tmp:
            stg = Path(tmp) / "stg"
            (stg / "workflow" / "tests").mkdir(parents=True, exist_ok=True)
            (stg / "workflow" / "__init__.py").write_text("", encoding="utf-8")
            (stg / "workflow" / "tests" / "__init__.py").write_text("", encoding="utf-8")
            for mod_name in (
                "test_helpers.py",
                "test_authority_schemas.py",
                "test_e05_evolution.py",
                "test_build2_parity.py",
                "test_e2e_integration.py",
                "test_wave1_foundation.py",
                "test_wave2_qa_topology_and_dispatch.py",
            ):
                (stg / "workflow" / "tests" / mod_name).write_text(
                    f"import unittest\nclass T_{mod_name[:-3]}(unittest.TestCase):\n    def test_ok(self): self.assertTrue(True)\n",
                    encoding="utf-8",
                )
            r_doc = integrity._run_staging_test_suite(stg, doc_only=True, include_parity=True)
            self.assertEqual(r_doc["suite_scope"], "doc_only_with_parity")
            self.assertEqual(r_doc["test_modules_run"], ["test_authority_schemas.py", "test_build2_parity.py"])

            r_plain = integrity._run_staging_test_suite(stg, doc_only=True, include_parity=False)
            self.assertEqual(r_plain["suite_scope"], "doc_only")
            self.assertEqual(r_plain["test_modules_run"], ["test_authority_schemas.py"])

            r_full = integrity._run_staging_test_suite(stg, doc_only=False)
            self.assertEqual(r_full["suite_scope"], "full")
            self.assertEqual(
                r_full["test_modules_run"],
                [
                    "test_helpers.py",
                    "test_authority_schemas.py",
                    "test_e05_evolution.py",
                    "test_build2_parity.py",
                    "test_e2e_integration.py",
                    "test_wave1_foundation.py",
                    "test_wave2_qa_topology_and_dispatch.py",
                ],
            )


class TestNWUv140WPNWU2(unittest.TestCase):
    """WP-NWU2: S1 (O(1) continuity_pin digest + legacy compat + compact --check-only), S4 (scene-scoped review pkg), S8 (recurring newterms)."""

    def _verify_w2_direct(self, ws: Path, nd: Path, bd: Path, novel_id: str, bid: str) -> None:
        del_id = f"DEL_{novel_id}"
        deliv_dir = bd / "deliveries" / del_id
        integrity._dispatch([
            "--workspace", str(ws), "project-w2-delivery",
            "--novel", novel_id, "--batch", bid, "--out-dir", str(deliv_dir),
        ])
        rcpt_p = bd / "deliveries" / f"delivery_receipt_{del_id}.json"
        _write_json(rcpt_p, {
            "novel_id": novel_id,
            "edition_id": "ed1",
            "batch_id": bid,
            "delivery_id": del_id,
            "lineage_proven": True,
            "master_sha256": cm.sha256_file(nd / "MASTER_GLOSSARY.json"),
            "source_clean_sha": cm.sha256_file(bd / "SOURCE_CLEAN.txt"),
        })
        w2d_p = bd / "staging" / "w2d.json"
        _write_json(w2d_p, {"decisions": []})
        integrity._dispatch([
            "--workspace", str(ws), "verify-w2-delivery",
            "--novel", novel_id, "--batch", bid,
            "--out-dir", str(deliv_dir), "--delivery-receipt", str(rcpt_p), "--w2-decisions", str(w2d_p),
        ])

    def test_s1_o1_provisional_newterms_digest_absence_proof_legacy_compat_and_compact_check_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid = _seed_novel_and_batch(
                ws,
                "SYNTH_S1_DIG",
                [
                    (1, "第1章 一", "林青走进星澜殿，准备第一段旅程，周围景色壮丽非凡。"),
                    (2, "第2章 二", "林青遇到神秘长老，继续前行探索星澜殿深处秘密。"),
                ],
                w3_lane="agent_direct",
                w3_adapter="agent_direct",
            )
            self._verify_w2_direct(ws, nd, bd, "SYNTH_S1_DIG", bid)
            # Claim & validate chunk 1 WITHOUT newterms (newterms_sha256 == None)
            r1, _ = batch._dispatch(["--workspace", str(ws), "w3-next", "--novel", "SYNTH_S1_DIG", "--batch", bid, "--session", "S_S1", "--soft-max-cjk", "30"])
            c1 = r1["claimed_chunks"][0]
            out1 = bd / c1["output_relpath"]
            out1.parent.mkdir(parents=True, exist_ok=True)
            out1.write_text("Chương 1: Một\n\nLâm Thanh bước vào Tinh Lan Điện, chuẩn bị cho chặng hành trình đầu tiên, cảnh sắc xung quanh hùng vĩ phi thường.\n", encoding="utf-8", newline="\n")
            integrity._dispatch([
                "--workspace", str(ws), "validate-w3-chunk", "--novel", "SYNTH_S1_DIG", "--batch", bid,
                "--chunk-id", c1["chunk_id"], "--attempt-id", str(c1["attempt_id"]), "--lane-generation", str(c1["lane_generation"]),
                "--output", str(out1),
            ])
            batch._dispatch([
                "--workspace", str(ws), "w3-record", "--novel", "SYNTH_S1_DIG", "--batch", bid,
                "--chunk-id", c1["chunk_id"], "--attempt-id", str(c1["attempt_id"]), "--lane-generation", str(c1["lane_generation"]),
                "--session", "S_S1", "--input-pack-sha", c1["input_pack_sha256"], "--output-sha", cm.sha256_file(out1), "--status", "validated",
            ])

            # Claim chunk 2 -> O(1) digest pins [chunk_001, 1, None]
            r2, _ = batch._dispatch(["--workspace", str(ws), "w3-next", "--novel", "SYNTH_S1_DIG", "--batch", bid, "--session", "S_S1", "--soft-max-cjk", "30"])
            c2 = r2["claimed_chunks"][0]
            cp2 = c2["pack_meta"]["continuity_pin"]
            self.assertNotIn("provisional_newterms_pins", cp2)
            self.assertEqual(cp2["provisional_newterms_count"], 1)
            self.assertEqual(cp2["provisional_newterms_pinned_up_to"], c1["chunk_id"])
            expected_null_digest = cm.sha256_bytes(json.dumps([[c1["chunk_id"], 1, None]], separators=(",", ":")).encode("utf-8"))
            self.assertEqual(cp2["provisional_newterms_digest_sha256"], expected_null_digest)

            # Compact --check-only omits verbose continuity_pin by default, includes it under --verbose
            out2 = bd / c2["output_relpath"]
            out2.write_text("Chương 2: Hai\n\nLâm Thanh gặp vị trưởng lão thần bí, tiếp tục tiến sâu khám phá bí mật Tinh Lan Điện.\n", encoding="utf-8", newline="\n")
            co_compact, _ = integrity._dispatch([
                "--workspace", str(ws), "validate-w3-chunk", "--novel", "SYNTH_S1_DIG", "--batch", bid,
                "--chunk-id", c2["chunk_id"], "--attempt-id", str(c2["attempt_id"]), "--lane-generation", str(c2["lane_generation"]),
                "--output", str(out2), "--check-only",
            ])
            self.assertNotIn("continuity_pin", co_compact["metrics"])
            self.assertEqual(co_compact["metrics"]["continuity_pin_summary"]["provisional_newterms_count"], 1)

            co_verb, _ = integrity._dispatch([
                "--workspace", str(ws), "validate-w3-chunk", "--novel", "SYNTH_S1_DIG", "--batch", bid,
                "--chunk-id", c2["chunk_id"], "--attempt-id", str(c2["attempt_id"]), "--lane-generation", str(c2["lane_generation"]),
                "--output", str(out2), "--check-only", "--verbose",
            ])
            self.assertIn("continuity_pin", co_verb["metrics"])

            # Absence proof & drift tests on check_w3_continuity_stale: null->sha, sha->null, sha1->sha2, lane_gen drift!
            bs_now = cm.read_json_file(bd / "BATCH_STATE.json")
            chunks_base = [dict(c) for c in bs_now["w3_chunks"]]
            self.assertEqual(cm.check_w3_continuity_stale(chunks_base, 1, 1), (False, None))

            # null -> sha fails closed
            c_null_to_sha = [dict(c) for c in chunks_base]
            c_null_to_sha[0]["newterms_sha256"] = "a" * 64
            stale1, _ = cm.check_w3_continuity_stale(c_null_to_sha, 1, 1)
            self.assertTrue(stale1)

            # sha -> null and sha1 -> sha2 fail closed
            c_sha = [dict(c) for c in chunks_base]
            c_sha[0]["newterms_sha256"] = "a" * 64
            d_sha1, u1, cnt1 = cm.compute_provisional_newterms_digest(c_sha, 1, 1)
            c_sha[1] = json.loads(json.dumps(c_sha[1]))
            c_sha[1]["metrics"]["continuity_pin"]["provisional_newterms_digest_sha256"] = d_sha1
            c_sha[1]["metrics"]["continuity_pin"]["provisional_newterms_pinned_up_to"] = u1
            c_sha[1]["metrics"]["continuity_pin"]["provisional_newterms_count"] = cnt1
            self.assertEqual(cm.check_w3_continuity_stale(c_sha, 1, 1), (False, None))
            c_sha[0]["newterms_sha256"] = None
            self.assertTrue(cm.check_w3_continuity_stale(c_sha, 1, 1)[0])
            c_sha[0]["newterms_sha256"] = "b" * 64
            self.assertTrue(cm.check_w3_continuity_stale(c_sha, 1, 1)[0])
            # lane_generation drift fails closed
            c_sha[0]["newterms_sha256"] = "a" * 64
            self.assertTrue(cm.check_w3_continuity_stale(c_sha, 1, 2)[0])

            # 100% backward compatibility with legacy provisional_newterms_pins array (like Genshin batch)
            c_legacy = json.loads(json.dumps(chunks_base))
            c_legacy[1]["metrics"]["continuity_pin"].pop("provisional_newterms_digest_sha256")
            c_legacy[1]["metrics"]["continuity_pin"].pop("provisional_newterms_pinned_up_to")
            c_legacy[1]["metrics"]["continuity_pin"].pop("provisional_newterms_count")
            c_legacy[1]["metrics"]["continuity_pin"]["provisional_newterms_pins"] = [
                {"chunk_id": c1["chunk_id"], "newterms_sha256": None}
            ]
            self.assertEqual(cm.check_w3_continuity_stale(c_legacy, 1, 1), (False, None))
            c_legacy[0]["newterms_sha256"] = "c" * 64
            self.assertTrue(cm.check_w3_continuity_stale(c_legacy, 1, 1)[0])

    def test_s4_scene_scoped_review_pkg_lossless_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            terms = [
                _make_master_term("T_LOCAL", "青云剑", "Thanh Vân Kiếm", lock="ceo_lock"),
                _make_master_term("T_COMP", "青云剑诀", "Thanh Vân Kiếm Quyết"),
                _make_master_term("T_POLY", "白石", "Bạch Thạch"),
                _make_master_term("T_FAR", "天魔皇宫", "Thiên Ma Hoàng Cung", category="entity.location", gender="not_applicable"),
            ]
            # Build a long chapter where T_LOCAL/T_COMP/T_POLY are near paragraph 1 and T_FAR is far away at paragraph 18
            filler_zh = "\n\n".join(f"第{i}段普通风景描写，微风拂过山谷。" for i in range(2, 18))
            filler_vi = "\n\n".join(f"Đoạn {i} miêu tả phong cảnh bình thường, gió nhẹ thổi qua thung lũng." for i in range(2, 18))
            ch1_zh = f"林青挥动青云剑施展青云剑诀，脚下踩着白石。\n\n{filler_zh}\n\n远处的天魔皇宫隐没在云雾之中。"
            ch1_vi = f"Chương 1: Kiểm thử\n\nLâm Thanh vung Thanh Vân Kiếm thi triển Thanh Vân Kiếm Quyết, chân đạp lên Bạch Thạch.\n\n{filler_vi}\n\nThiên Ma Hoàng Cung ở đằng xa ẩn hiện trong mây mù.\n"
            nd, bd, bid = _seed_novel_and_batch(ws, "SYNTH_S4_SC", [(1, "第1章 测试", ch1_zh)], terms=terms, w3_lane="external_tbl", w3_adapter="tbl")
            (bd / "Reader_CURRENT.txt").write_text(ch1_vi, encoding="utf-8", newline="\n")
            bs = cm.read_json_file(bd / "BATCH_STATE.json")
            bs["w4_watchlist"] = [
                {"term_cn": "白石", "branch": "B", "expected_target": "Bạch Thạch", "ordinary_senses_note": "white stone"},
                {"term_cn": "天魔皇宫", "branch": "C", "expected_target": "Thiên Ma Hoàng Cung", "ordinary_senses_note": "far palace"},
            ]
            _write_json(bd / "BATCH_STATE.json", bs)
            nk_entry = {
                "keep_id": "NK_SC1", "type": "usage_correct", "chapter_id": 1, "source_exact": "Bạch Thạch",
                "coord_mode": "absolute_line", "anchor_ref": "line:3", "verdict_tag": "KEEP_EXACT",
                "reason": "keep", "scope": "chapter", "provenance": "test", "unchanged_verified": True,
            }
            (nd / "NEGATIVE_KEEP.jsonl").write_bytes(cm.dump_jsonl_bytes([nk_entry]))

            items_p = bd / "staging" / "s4_items.jsonl"
            items_p.write_text(
                json.dumps({"finding_id": "F1", "chapter_id": 1, "line": 3, "blocking_level": "A", "raw0": "Thanh Vân Kiếm", "reader": "Thanh Vân Kiếm"}) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            out_scene = bd / "staging" / "pkg_scene"
            res_sc, _ = batch._dispatch([
                "--workspace", str(ws), "build-review-pkg", "--novel", "SYNTH_S4_SC", "--batch", bid,
                "--items", str(items_p), "--out-dir", str(out_scene), "--authority-scope", "scene", "--scene-radius", "1",
            ])
            self.assertEqual(res_sc["authority_scope_effective"], "scene")
            auth_sc = cm.read_json_file(out_scene / "shared_authority_compact.json")
            sc_srcs = {t["source"] for t in auth_sc["terms"]}
            # Scene scope losslessly retains local compound + ceo_lock + polysemy + NEGATIVE_KEEP + local watchlist, while pruning far-away term!
            self.assertTrue({"青云剑", "青云剑诀", "白石"}.issubset(sc_srcs), sc_srcs)
            self.assertNotIn("天魔皇宫", sc_srcs)
            self.assertEqual([w["term_cn"] for w in auth_sc["w4_watchlist"]], ["白石"])
            self.assertEqual([n["keep_id"] for n in auth_sc["negative_keep"]], ["NK_SC1"])

            # Chapter scope retains ALL 4 terms (including far-away term)
            out_chap = bd / "staging" / "pkg_chap"
            res_ch, _ = batch._dispatch([
                "--workspace", str(ws), "build-review-pkg", "--novel", "SYNTH_S4_SC", "--batch", bid,
                "--items", str(items_p), "--out-dir", str(out_chap), "--authority-scope", "chapter",
            ])
            self.assertEqual(res_ch["authority_scope_effective"], "chapter")
            auth_ch = cm.read_json_file(out_chap / "shared_authority_compact.json")
            self.assertIn("天魔皇宫", {t["source"] for t in auth_ch["terms"]})
            self.assertLess((out_scene / "shared_authority_compact.json").stat().st_size, (out_chap / "shared_authority_compact.json").stat().st_size)

            # Missing line coordinate triggers automatic fail-safe fallback to chapter!
            items_noline = bd / "staging" / "s4_noline.jsonl"
            items_noline.write_text(json.dumps({"finding_id": "F2", "chapter_id": 1, "raw0": "A", "reader": "B"}) + "\n", encoding="utf-8")
            out_fb = bd / "staging" / "pkg_fb"
            res_fb, _ = batch._dispatch([
                "--workspace", str(ws), "build-review-pkg", "--novel", "SYNTH_S4_SC", "--batch", bid,
                "--items", str(items_noline), "--out-dir", str(out_fb), "--authority-scope", "scene",
            ])
            self.assertEqual(res_fb["authority_scope_effective"], "chapter")
            self.assertEqual(res_fb["authority_scope_fallback_reason"], "missing_item_line_coordinates")

    def test_s8_merge_w3_direct_emits_recurring_or_conflicting_newterms(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid = _seed_novel_and_batch(
                ws,
                "SYNTH_S8_NT",
                [
                    (1, "第1章 一", "林青来到玄铁城，见到了碧玉阁主。"),
                    (2, "第2章 二", "林青离开玄铁城，前往金霞谷。"),
                ],
                w3_lane="agent_direct",
                w3_adapter="agent_direct",
            )
            self._verify_w2_direct(ws, nd, bd, "SYNTH_S8_NT", bid)
            # Chunk 1 + Chunk 2 both discover 玄铁城 (recurring_multi_chunk)
            for idx_c, (vi_t, nt_lines) in enumerate([
                ("Chương 1: Một\n\nLâm Thanh đến Huyền Thiết Thành, gặp Bích Ngọc Các Chủ.\n", "source\ttarget\tcategory\n玄铁城\tHuyền Thiết Thành\tlocation\n碧玉阁\tBích Ngọc Các\torganization\n"),
                ("Chương 2: Hai\n\nLâm Thanh rời Huyền Thiết Thành, đi về phía Kim Hà Cốc.\n", "source\ttarget\tcategory\n玄铁城\tHuyền Thiết Thành\tlocation\n金霞谷\tKim Hà Cốc\tlocation\n"),
            ], 1):
                r, _ = batch._dispatch(["--workspace", str(ws), "w3-next", "--novel", "SYNTH_S8_NT", "--batch", bid, "--session", "S_S8", "--soft-max-cjk", "25"])
                c = r["claimed_chunks"][0]
                op = bd / c["output_relpath"]
                op.parent.mkdir(parents=True, exist_ok=True)
                op.write_text(vi_t, encoding="utf-8", newline="\n")
                ntp = bd / c["newterms_relpath"]
                ntp.write_text(nt_lines, encoding="utf-8", newline="\n")
                integrity._dispatch([
                    "--workspace", str(ws), "validate-w3-chunk", "--novel", "SYNTH_S8_NT", "--batch", bid,
                    "--chunk-id", c["chunk_id"], "--attempt-id", str(c["attempt_id"]), "--lane-generation", str(c["lane_generation"]),
                    "--output", str(op), "--newterms", str(ntp),
                ])
                batch._dispatch([
                    "--workspace", str(ws), "w3-record", "--novel", "SYNTH_S8_NT", "--batch", bid,
                    "--chunk-id", c["chunk_id"], "--attempt-id", str(c["attempt_id"]), "--lane-generation", str(c["lane_generation"]),
                    "--session", "S_S8", "--input-pack-sha", c["input_pack_sha256"], "--output-sha", cm.sha256_file(op), "--status", "validated",
                ])
            mres, _ = integrity._dispatch(["--workspace", str(ws), "merge-w3-direct", "--novel", "SYNTH_S8_NT", "--batch", bid])
            rec_nt = mres["recurring_or_conflicting_newterms"]
            self.assertEqual(len(rec_nt), 1)
            self.assertEqual(rec_nt[0]["source"], "玄铁城")
            self.assertIn("recurring_multi_chunk", rec_nt[0]["reasons"])
            nt_disk = cm.read_json_file(bd / "staging" / "w3_newterms_merged.json")
            self.assertEqual(nt_disk["recurring_or_conflicting_newterms"], rec_nt)


class TestNWUv140Tier1BlindQARegressions(unittest.TestCase):
    """Targeted regression tests for all Tier-1 Blind QA (gpt-6.2-sol high) findings."""

    def _seed_a51_two_chapter_batch(self, ws: Path, novel_id: str) -> tuple[Path, Path, str, str, str]:
        nd, bd, bid = _seed_novel_and_batch(
            ws,
            novel_id,
            [
                (1, "第1章 一", "林青站在门口。\n\n他看了看四周。"),
                (2, "第2章 二", "星澜殿灯火通明。\n\n林青迈步而入。"),
            ],
            w3_lane="external_tbl",
            w3_adapter="tbl",
        )
        raw0_txt = (
            "Chương 1: Một\n\nLâm Thanh đứng trước cửa.\n\nHắn nhìn quanh bốn phía.\n\n"
            "Chương 2: Hai\n\nTinh Lan Điện đèn đuốc sáng trưng.\n\nLâm Thanh bước vào trong.\n"
        )
        raw0_b = raw0_txt.encode("utf-8")
        (bd / "RAW0.txt").write_bytes(raw0_b)
        (bd / "Reader_CURRENT.txt").write_bytes(raw0_b)
        raw0_sha = cm.sha256_bytes(raw0_b)
        bs = cm.read_json_file(bd / "BATCH_STATE.json")
        bs["raw0_sha"] = raw0_sha
        bs["reader_current_sha"] = raw0_sha
        (bd / "BATCH_GLOSSARY.json").write_text('{"name": "bg", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []}\n', encoding="utf-8")
        (bd / "STYLE.yaml").write_text("tone: neutral\n", encoding="utf-8")
        bs["delivery_id"] = f"DEL_{novel_id}"
        bs["lineage_proven"] = True
        bs["batch_glossary_sha"] = cm.sha256_file(bd / "BATCH_GLOSSARY.json")
        bs["style_yaml_sha"] = cm.sha256_file(bd / "STYLE.yaml")
        bs["style_yaml_sha_at_raw0"] = bs["style_yaml_sha"]
        bs["source_clean_sha"] = cm.sha256_file(bd / "SOURCE_CLEAN.txt")
        bs["master_sha256"] = cm.sha256_file(nd / "MASTER_GLOSSARY.json")
        bs["active_chapters"] = [1, 2]
        bs["releasable_chapters"] = [1, 2]
        bs["last_diffed_authority_version"] = cm.get_live_authority_version(nd)
        for ch_s in ("1", "2"):
            ch_entry = dict(bs["chapters"].get(ch_s) or {})
            ch_entry.update({
                "state": "verified",
                "input_sha256": raw0_sha,
                "reviewed_authority_version": bs["last_diffed_authority_version"],
                "hold_receipt_ref": None,
            })
            bs["chapters"][ch_s] = ch_entry
        _write_json(bd / "BATCH_STATE.json", bs)
        return nd, bd, bid, raw0_sha, raw0_sha

    def _base_ledger_rows(self, raw0_sha: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for ch in (1, 2):
            rows.append({
                "operation_id": f"OP_RAD_{ch}", "pass_id": "P1", "chapter_id": ch, "state": "radar_done",
                "input_sha256": raw0_sha, "coord_mode": "absolute_line", "action": "SUMMARY",
                "family_id": None, "finding_id": None, "root_issue_id": None, "candidate_key": None,
                "owner_job": "JOB3_REVIEW_ONLY", "consumer": "W4_A51", "action_status": "summary_recorded",
                "review_mode": "N/A", "verdict": "N/A", "review_package_sha256": None,
                "reader_readback_sha": raw0_sha, "blocking_level": "NONE", "fix_loop_count": 0,
                "scope_expansion_reason": None, "evidence_ref": None, "readback_sha": None,
                "session_id": "S_RAD", "timestamp": "2026-12-10T00:00:00Z",
            })
            rows.append({
                "operation_id": f"OP_SEM_{ch}", "pass_id": "P1", "chapter_id": ch, "state": "semantic_reviewed",
                "input_sha256": raw0_sha, "coord_mode": "absolute_line", "action": "SUMMARY",
                "family_id": None, "finding_id": None, "root_issue_id": None, "candidate_key": None,
                "owner_job": "JOB3_REVIEW_ONLY", "consumer": "W4_A51", "action_status": "summary_recorded",
                "review_mode": "INDEPENDENT", "verdict": "PASS", "review_package_sha256": None,
                "reader_readback_sha": raw0_sha, "blocking_level": "NONE", "fix_loop_count": 0,
                "scope_expansion_reason": None, "evidence_ref": None, "readback_sha": None,
                "session_id": "S_QA1", "timestamp": "2026-12-10T00:01:00Z",
            })
        rows.append({
            "operation_id": "OP_SUM", "pass_id": "P1", "chapter_id": None, "state": "summary",
            "input_sha256": None, "coord_mode": None, "action": "SUMMARY",
            "family_id": None, "finding_id": None, "root_issue_id": None, "candidate_key": None,
            "owner_job": "JOB3_REVIEW_ONLY", "consumer": "W4_A51", "action_status": "summary_recorded",
            "review_mode": "N/A", "verdict": "N/A", "review_package_sha256": None,
            "reader_readback_sha": None, "blocking_level": "NONE", "fix_loop_count": 0,
            "scope_expansion_reason": None, "evidence_ref": None, "readback_sha": None,
            "session_id": "S_MAIN", "timestamp": "2026-12-10T00:02:00Z",
        })
        return rows

    def _write_pkg_pass(
        self,
        bd: Path,
        rel_pkg: str,
        *,
        fid: str,
        raw0_sha: str,
        reader_sha: str,
        session_id: str,
        extra: dict[str, Any] | None = None,
    ) -> str:
        p = bd / rel_pkg
        p.parent.mkdir(parents=True, exist_ok=True)
        rec = {
            "finding_id": fid,
            "review_mode": "INDEPENDENT",
            "verdict": "PASS",
            "input_sha256": raw0_sha,
            "reader_readback_sha": reader_sha,
            "session_id": session_id,
        }
        if extra:
            rec.update(extra)
        b = (json.dumps(rec, ensure_ascii=False) + "\n").encode("utf-8")
        p.write_bytes(b)
        return cm.sha256_bytes(b)

    def _rec(self, op_id: str, ch: int, raw0_sha: str, reader_sha: str, **kw: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "operation_id": op_id, "pass_id": "P2", "chapter_id": ch, "state": "verified",
            "input_sha256": raw0_sha, "coord_mode": "absolute_line", "action": "KEEP",
            "family_id": None, "finding_id": "F_TEST", "root_issue_id": None, "candidate_key": f"C{ch}:L3",
            "owner_job": "JOB3_REVIEW_ONLY", "consumer": "W4_A51", "action_status": "kept",
            "review_mode": "INDEPENDENT", "verdict": "PASS", "review_package_sha256": None,
            "reader_readback_sha": reader_sha, "blocking_level": "A", "fix_loop_count": 0,
            "scope_expansion_reason": None, "evidence_ref": None, "readback_sha": None,
            "session_id": "S_QA1", "timestamp": "2026-12-10T00:05:00Z",
        }
        base.update(kw)
        return base

    def test_p1_1_f01_upgrade_blocking_level_order_independent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, _, raw0_sha, r_sha = self._seed_a51_two_chapter_batch(ws, "SYNTH_P1_1")
            pkg_sha = self._write_pkg_pass(bd, "staging/pkg/qa1.jsonl", fid="F_UP", raw0_sha=raw0_sha, reader_sha=r_sha, session_id="S_QA1")
            rows = self._base_ledger_rows(raw0_sha) + [
                # Earlier QA 2 FAIL logged at blocking_level=C BEFORE QA 1 logs at blocking_level=A!
                self._rec("OP_Q2_FAIL", 1, raw0_sha, r_sha, finding_id="F_UP", state="semantic_reviewed", action="NO_PROMOTION", action_status="open", verdict="FAIL", blocking_level="C", session_id="S_QA2"),
                self._rec("OP_Q1_PASS", 1, raw0_sha, r_sha, finding_id="F_UP", review_package_sha256=pkg_sha, evidence_ref="staging/pkg/qa1.jsonl", blocking_level="A", session_id="S_QA1"),
            ]
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(rows))
            with self.assertRaises(cm.NWUError) as ctx:
                cm.check_a51_gate(ws, nd, bd)
            viols = ctx.exception.details["violations"]
            self.assertTrue(any("A51_BLOCKING_SESSION_DISAGREEMENT:1:F_UP" in v for v in viols), viols)

    def test_p1_2_q1_adjudication_rejects_delta_inherited_stale_reader_sha(self) -> None:
        from workflow.helpers import guarded_patch
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid, raw0_sha, old_r_sha = self._seed_a51_two_chapter_batch(ws, "SYNTH_P1_2")
            pkg_old_sha = self._write_pkg_pass(bd, "staging/pkg/qa1_old.jsonl", fid="F_Q1", raw0_sha=raw0_sha, reader_sha=old_r_sha, session_id="S_QA1")
            # Edit Ch 2 via guarded_patch so Ch 1 is delta-unchanged while live_reader_sha advances!
            spec = bd / "staging" / "edit_ch2.json"
            _write_json(spec, {
                "expected_before_sha": old_r_sha, "coord_mode": "absolute_line",
                "edits": [{"line": 9, "expected_before": "Tinh Lan Điện đèn đuốc sáng trưng.", "replacement": "Tinh Lan Điện rực sáng đèn đuốc.", "chapter_id": 2, "reason": "polish"}],
            })
            guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_P1_2", "--batch", bid, "--patch-file", str(spec)])
            live_r_sha = cm.sha256_file(bd / "Reader_CURRENT.txt")
            self.assertNotEqual(live_r_sha, old_r_sha)
            adj_p = bd / "staging" / "adj_q1.json"
            _write_json(adj_p, {
                "ceo_approved": True, "novel_id": "SYNTH_P1_2", "batch_id": bid, "chapter_id": 1, "finding_id": "F_Q1",
                "live_reader_sha": live_r_sha, "disputing_sessions": ["S_QA1", "S_QA2"],
                "primary_evidence_summary": "Verified against SOURCE_CLEAN.txt and MASTER_GLOSSARY.json.",
                "decision_basis": "SOURCE_CLEAN_EXACT",
            })
            rows = self._base_ledger_rows(raw0_sha) + [
                self._rec("OP_FIX2", 2, raw0_sha, live_r_sha, state="patched", action="FIX", action_status="applied_verified", finding_id=None, candidate_key=None, blocking_level="NONE", review_mode="N/A", verdict="N/A", readback_sha=live_r_sha, session_id="S_MAIN"),
                self._rec("OP_Q1_OLD", 1, raw0_sha, old_r_sha, finding_id="F_Q1", review_package_sha256=pkg_old_sha, evidence_ref="staging/pkg/qa1_old.jsonl", session_id="S_QA1"),
                self._rec("OP_Q2_FAIL", 1, raw0_sha, live_r_sha, finding_id="F_Q1", state="semantic_reviewed", action="NO_PROMOTION", action_status="open", review_mode="REDTEAM_CHALLENGE", verdict="FAIL", session_id="S_QA2", adjudication_receipt_ref="staging/adj_q1.json"),
            ]
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(rows))
            with self.assertRaises(cm.NWUError) as ctx:
                cm.check_a51_gate(ws, nd, bd)
            viols = ctx.exception.details["violations"]
            self.assertTrue(any("A51_ADJUDICATION_MISSING_INDEPENDENT_PASS:1:F_Q1" in v for v in viols), viols)

    def test_p1_3_phase2a_and_phase2b_same_session_separated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, _, raw0_sha, r_sha = self._seed_a51_two_chapter_batch(ws, "SYNTH_P1_3")
            pkg_dir = bd / "staging" / "pkg"
            _write_json(pkg_dir / "review_pkg_manifest.json", {"expected_reviewers": 2, "dual_review_scope": {"finding_ids": ["F_RT"]}})
            p1_sha = self._write_pkg_pass(bd, "staging/pkg/qa1.jsonl", fid="F_RT", raw0_sha=raw0_sha, reader_sha=r_sha, session_id="S_QA1")
            p2_sha = self._write_pkg_pass(bd, "staging/pkg/qa2.jsonl", fid="F_RT", raw0_sha=raw0_sha, reader_sha=r_sha, session_id="S_QA2")
            # Scenario A: QA 2 Phase 2a INDEPENDENT PASS + Phase 2b REDTEAM_CHALLENGE PASS (withdrawn) -> STILL counts as 2 distinct reviewers!
            rows_ok = self._base_ledger_rows(raw0_sha) + [
                self._rec("OP_Q1", 1, raw0_sha, r_sha, finding_id="F_RT", review_package_sha256=p1_sha, evidence_ref="staging/pkg/qa1.jsonl", session_id="S_QA1"),
                self._rec("OP_Q2A", 1, raw0_sha, r_sha, finding_id="F_RT", review_package_sha256=p2_sha, evidence_ref="staging/pkg/qa2.jsonl", session_id="S_QA2"),
                self._rec("OP_Q2B", 1, raw0_sha, r_sha, finding_id="F_RT", state="semantic_reviewed", action="SUMMARY", action_status="summary_recorded", review_mode="REDTEAM_CHALLENGE", verdict="PASS", session_id="S_QA2"),
            ]
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(rows_ok))
            res_ok = cm.check_a51_gate(ws, nd, bd)
            self.assertEqual(res_ok["status"], "PASS", res_ok)

            # Scenario B: QA 2 Phase 2a INDEPENDENT FAIL CANNOT be erased by a later Phase 2b REDTEAM_CHALLENGE PASS!
            rows_bad = self._base_ledger_rows(raw0_sha) + [
                self._rec("OP_Q1", 1, raw0_sha, r_sha, finding_id="F_RT", review_package_sha256=p1_sha, evidence_ref="staging/pkg/qa1.jsonl", session_id="S_QA1"),
                self._rec("OP_Q2A_FAIL", 1, raw0_sha, r_sha, finding_id="F_RT", state="semantic_reviewed", action="NO_PROMOTION", action_status="open", review_mode="INDEPENDENT", verdict="FAIL", session_id="S_QA2"),
                self._rec("OP_Q2B_WD", 1, raw0_sha, r_sha, finding_id="F_RT", state="semantic_reviewed", action="SUMMARY", action_status="summary_recorded", review_mode="REDTEAM_CHALLENGE", verdict="PASS", session_id="S_QA2"),
            ]
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(rows_bad))
            with self.assertRaises(cm.NWUError) as ctx_bad:
                cm.check_a51_gate(ws, nd, bd)
            viols_bad = ctx_bad.exception.details["violations"]
            self.assertTrue(any("A51_BLOCKING_SESSION_DISAGREEMENT:1:F_RT" in v for v in viols_bad), viols_bad)

    def test_p1_4_redteam_cli_and_corrupt_manifest_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid, raw0_sha, r_sha = self._seed_a51_two_chapter_batch(ws, "SYNTH_P1_4")
            items_p = bd / "staging" / "items.jsonl"
            items_p.write_text(json.dumps({"finding_id": "F1", "chapter_id": 1, "line": 3}) + "\n", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx:
                batch._dispatch([
                    "--workspace", str(ws), "build-review-pkg", "--novel", "SYNTH_P1_4", "--batch", bid,
                    "--items", str(items_p), "--out-dir", str(bd / "staging" / "pkg_err"),
                    "--review-topology", "redteam", "--expected-reviewers", "1",
                ])
            self.assertEqual(ctx.exception.code, "QA2_RETIRED")

            # Corrupt sibling review_pkg_manifest.json must fail closed, not silently fall back to 1 reviewer
            pkg_dir = bd / "staging" / "pkg_corrupt"
            pkg_dir.mkdir(parents=True, exist_ok=True)
            (pkg_dir / "review_pkg_manifest.json").write_text("{corrupt json", encoding="utf-8")
            p_sha = self._write_pkg_pass(bd, "staging/pkg_corrupt/qa1.jsonl", fid="F_MF", raw0_sha=raw0_sha, reader_sha=r_sha, session_id="S_QA1")
            rows = self._base_ledger_rows(raw0_sha) + [
                self._rec("OP_Q1", 1, raw0_sha, r_sha, finding_id="F_MF", review_package_sha256=p_sha, evidence_ref="staging/pkg_corrupt/qa1.jsonl", session_id="S_QA1"),
            ]
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(rows))
            with self.assertRaises(cm.NWUError) as ctx_mf:
                cm.check_a51_gate(ws, nd, bd)
            viols_mf = ctx_mf.exception.details["violations"]
            self.assertTrue(any("A51_REVIEW_PKG_MANIFEST_INVALID:1:F_MF" in v for v in viols_mf), viols_mf)

    def test_p1_5_and_p1_6_split_line_shift_inheritance_and_rollback(self) -> None:
        from workflow.helpers import guarded_patch
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid, raw0_sha, r0_sha = self._seed_a51_two_chapter_batch(ws, "SYNTH_P1_56")
            # Line 9 is "Tinh Lan Điện đèn đuốc sáng trưng." in Ch 2 (1-based)
            lines0 = (bd / "Reader_CURRENT.txt").read_text(encoding="utf-8").splitlines()
            ch2_target_line0 = next(i + 1 for i, ln in enumerate(lines0) if "Tinh Lan Điện" in ln)
            # Delta 1: split line 3 in Ch 1 (+1 line -> shifts Ch 2 line by +1)
            spec1 = bd / "staging" / "sp1.json"
            _write_json(spec1, {
                "expected_before_sha": r0_sha, "coord_mode": "absolute_line",
                "edits": [{"line": 3, "expected_before": "Lâm Thanh đứng trước cửa.", "replacement": "Lâm Thanh đứng trước cửa.\nHắn khẽ thở dài.", "allow_paragraph_split": True, "chapter_id": 1, "reason": "split"}],
            })
            d1_res, _ = guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_P1_56", "--batch", bid, "--patch-file", str(spec1)])
            r1_sha = d1_res["after_sha"]
            # Delta 2: edit shifted Ch 2 line (ch2_target_line0 + 1)
            spec2 = bd / "staging" / "sp2.json"
            _write_json(spec2, {
                "expected_before_sha": r1_sha, "coord_mode": "absolute_line",
                "edits": [{"line": ch2_target_line0 + 1, "expected_before": "Tinh Lan Điện đèn đuốc sáng trưng.", "replacement": "Tinh Lan Điện sáng rực đèn.", "chapter_id": 2, "reason": "edit"}],
            })
            d2_res, _ = guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_P1_56", "--batch", bid, "--patch-file", str(spec2)])
            r2_sha = d2_res["after_sha"]
            # P1-5: Finding at C2:L<ch2_target_line0> recorded at r0_sha MUST NOT inherit PASS across split + edit of shifted line!
            self.assertFalse(cm._chapter_unchanged_since_reader_sha(bd, 2, r0_sha, r2_sha, candidate_line=ch2_target_line0))
            # While an untouched line in Ch 2 (e.g. ch2_target_line0 + 2) STILL inherits cleanly!
            self.assertTrue(cm._chapter_unchanged_since_reader_sha(bd, 2, r0_sha, r2_sha, candidate_line=ch2_target_line0 + 2))

            # P1-6: Rollback of an earlier delta across an intervening line-count-changing split MUST fail closed!
            # Apply Delta 3 (split in Ch 1) after Delta 2, then attempt rollback of Delta 2
            spec3 = bd / "staging" / "sp3.json"
            _write_json(spec3, {
                "expected_before_sha": r2_sha, "coord_mode": "absolute_line",
                "edits": [{"line": 3, "expected_before": "Lâm Thanh đứng trước cửa.", "replacement": "Lâm Thanh dừng chân.\nĐứng trước cửa.", "allow_paragraph_split": True, "chapter_id": 1, "reason": "split2"}],
            })
            guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_P1_56", "--batch", bid, "--patch-file", str(spec3)])
            with self.assertRaises(cm.NWUError) as rb_ctx:
                guarded_patch._dispatch(["--workspace", str(ws), "rollback", "--novel", "SYNTH_P1_56", "--batch", bid, "--delta-id", d2_res["delta_id"]])
            self.assertEqual(rb_ctx.exception.code, "ROLLBACK_CONFLICT_OVERWRITTEN")

    def test_p1_7_scene_scope_out_of_range_and_source_alignment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            terms = [
                _make_master_term("T_NEAR", "青云剑", "Thanh Vân Kiếm"),
                _make_master_term("T_FAR", "天魔皇宫", "Thiên Ma Hoàng Cung", category="entity.location", gender="not_applicable"),
            ]
            # Deliberately mismatched paragraph count: SOURCE has 14 paragraphs (T_FAR in para 14), Reader merged into 4 paragraphs!
            src_paras = ["青云剑在手。"] + [f"普通句子{i}。" for i in range(2, 14)] + ["远方是天魔皇宫。"]
            rdr_paras = ["Thanh Vân Kiếm trong tay.", "Đoạn gộp một.", "Đoạn gộp hai.", "Đoạn gộp ba."]
            nd, bd, bid = _seed_novel_and_batch(
                ws, "SYNTH_P1_7", [(1, "第1章 一", "\n\n".join(src_paras))],
                terms=terms, w3_lane="external_tbl", w3_adapter="tbl",
            )
            (bd / "Reader_CURRENT.txt").write_text("Chương 1: Một\n\n" + "\n\n".join(rdr_paras) + "\n", encoding="utf-8", newline="\n")
            # 1) Out-of-range item line falls back to chapter
            items_oor = bd / "staging" / "oor.jsonl"
            items_oor.write_text(json.dumps({"finding_id": "F_OOR", "chapter_id": 1, "line": 999}) + "\n", encoding="utf-8")
            res_oor, _ = batch._dispatch([
                "--workspace", str(ws), "build-review-pkg", "--novel", "SYNTH_P1_7", "--batch", bid,
                "--items", str(items_oor), "--out-dir", str(bd / "staging" / "pkg_oor"), "--authority-scope", "scene",
            ])
            self.assertEqual(res_oor["authority_scope_effective"], "chapter")
            self.assertEqual(res_oor["authority_scope_fallback_reason"], "item_line_out_of_chapter_range")
            # 2) Valid item line with diverged SOURCE vs Reader paragraph count retains full SOURCE chapter terms (no silent drop!)
            items_ok = bd / "staging" / "ok.jsonl"
            items_ok.write_text(json.dumps({"finding_id": "F_OK", "chapter_id": 1, "line": 3}) + "\n", encoding="utf-8")
            out_mis = bd / "staging" / "pkg_mis"
            res_mis, _ = batch._dispatch([
                "--workspace", str(ws), "build-review-pkg", "--novel", "SYNTH_P1_7", "--batch", bid,
                "--items", str(items_ok), "--out-dir", str(out_mis), "--authority-scope", "scene", "--scene-radius", "1",
            ])
            self.assertEqual(res_mis["authority_scope_effective"], "scene")
            auth_mis = cm.read_json_file(out_mis / "shared_authority_compact.json")
            self.assertIn("天魔皇宫", {t["source"] for t in auth_mis["terms"]})

    def test_p1_8_p1_9_staging_suite_fail_closed_and_diagnose_wal(self) -> None:
        import subprocess, sys
        self.assertTrue(integrity._has_behavioral_doc_tier3_patch([{"target_relpath": "workflow/COMMUNICATION_PROTOCOL.md"}]))
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            shutil.copy2(NWU_ROOT / "nwu.py", ws / "nwu.py")
            # Remove one required test module -> _run_staging_test_suite MUST fail closed!
            (ws / "workflow" / "tests" / "test_build2_parity.py").unlink()
            with self.assertRaises(cm.NWUError) as ctx_full:
                integrity._run_staging_test_suite(ws, doc_only=False)
            self.assertEqual(ctx_full.exception.code, "STAGING_TEST_SUITE_MISSING")
            with self.assertRaises(cm.NWUError) as ctx_doc:
                integrity._run_staging_test_suite(ws, doc_only=True, include_parity=True)
            self.assertEqual(ctx_doc.exception.code, "STAGING_TEST_SUITE_MISSING")

            # P1-9: nwu.py diagnose detects real WAL intent_<op_id>.json files
            nd, bd, _ = _seed_novel_and_batch(ws, "SYNTH_P1_9", [(1, "第1章 一", "林青来了。")])
            intent_p = bd / "history" / "intent_OP_20261210T000000_deadbeef.json"
            intent_p.parent.mkdir(parents=True, exist_ok=True)
            _write_json(intent_p, {"operation_id": "OP_20261210T000000_deadbeef"})
            proc = subprocess.run(
                [sys.executable, "-B", str(ws / "nwu.py"), "diagnose", "--workspace", str(ws), "--novel", "SYNTH_P1_9", "--json"],
                capture_output=True, text=True, encoding="utf-8", timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            diag = json.loads(proc.stdout)
            self.assertEqual(diag["status"], "WARN")
            self.assertEqual(diag["novels"][0]["pending_wal_intents"], 1)
            self.assertTrue(any("PENDING_WAL_INTENTS:SYNTH_P1_9:1" in x for x in diag["issues"]), diag["issues"])

    def test_p2_1_p2_2_p2_3_p2_4_regressions(self) -> None:
        from workflow.helpers import guarded_patch
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid, raw0_sha, r_sha = self._seed_a51_two_chapter_batch(ws, "SYNTH_P2_ALL")
            # P2-1: lineage_proven=True with delivery receipt missing master_sha256 fails A51
            bs = cm.read_json_file(bd / "BATCH_STATE.json")
            bs["lineage_proven"] = True
            bs["delivery_id"] = "DEL_P2"
            bs["master_sha256"] = cm.sha256_file(nd / "MASTER_GLOSSARY.json")
            bs["source_clean_sha"] = cm.sha256_file(bd / "SOURCE_CLEAN.txt")
            _write_json(bd / "BATCH_STATE.json", bs)
            _write_json(bd / "deliveries" / "delivery_receipt_DEL_P2.json", {
                "delivery_id": "DEL_P2", "novel_id": "SYNTH_P2_ALL", "edition_id": bs["edition_id"],
                "batch_id": bid, "adapter_id": "tbl", "verified_pass": True,
                # master_sha256 and source_clean_sha omitted on purpose!
            })
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger_rows(raw0_sha)))
            with self.assertRaises(cm.NWUError) as ctx_p21:
                cm.check_a51_gate(ws, nd, bd)
            viols_p21 = ctx_p21.exception.details["violations"]
            self.assertTrue(any("A51_DELIVERY_RECEIPT_MASTER_SHA_DRIFT" in v for v in viols_p21), viols_p21)
            self.assertTrue(any("A51_DELIVERY_RECEIPT_SOURCE_CLEAN_SHA_DRIFT" in v for v in viols_p21), viols_p21)

            # P2-2: EOF line without trailing EOL rejects replacement ending in "\n"
            no_eol_b = (bd / "Reader_CURRENT.txt").read_bytes().rstrip(b"\n")
            (bd / "Reader_CURRENT.txt").write_bytes(no_eol_b)
            bs["reader_current_sha"] = cm.sha256_bytes(no_eol_b)
            _write_json(bd / "BATCH_STATE.json", bs)
            last_ln = len(no_eol_b.decode("utf-8").splitlines())
            spec_eof = bd / "staging" / "eof.json"
            _write_json(spec_eof, {
                "expected_before_sha": bs["reader_current_sha"], "coord_mode": "absolute_line",
                "edits": [{"line": last_ln, "expected_before": "Lâm Thanh bước vào trong.", "replacement": "Lâm Thanh bước vào trong.\n", "allow_paragraph_split": True, "chapter_id": 2, "reason": "bad_eof"}],
            })
            with self.assertRaises(cm.NWUError) as eof_ctx:
                guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_P2_ALL", "--batch", bid, "--patch-file", str(spec_eof)])
            self.assertEqual(eof_ctx.exception.code, "MULTILINE_EOF_TRAILING_NEWLINE_UNSUPPORTED")

            # P2-3: Cross-chapter absolute_line NEGATIVE_KEEP + chapter-local nonempty_index NEGATIVE_KEEP warnings
            nk_rows = [
                {"keep_id": "NK_ABS_CH2", "type": "usage_correct", "chapter_id": 2, "source_exact": "Tinh Lan Điện", "coord_mode": "absolute_line", "anchor_ref": "L9", "verdict_tag": "KEEP_EXACT", "reason": "k", "scope": "chapter", "provenance": "t", "unchanged_verified": True},
                {"keep_id": "NK_NE_CH1", "type": "usage_correct", "chapter_id": 1, "source_exact": "Hắn", "coord_mode": "nonempty_index", "anchor_ref": "P3:Hắn", "verdict_tag": "KEEP_EXACT", "reason": "k", "scope": "chapter", "provenance": "t", "unchanged_verified": True},
            ]
            (nd / "NEGATIVE_KEEP.jsonl").write_bytes(cm.dump_jsonl_bytes(nk_rows))
            spec_nk = bd / "staging" / "nk_split.json"
            _write_json(spec_nk, {
                "expected_before_sha": bs["reader_current_sha"], "coord_mode": "absolute_line",
                "edits": [{"line": 3, "expected_before": "Lâm Thanh đứng trước cửa.", "replacement": "Lâm Thanh đứng trước cửa.\n\nHắn dừng lại.", "allow_paragraph_split": True, "chapter_id": 1, "reason": "split_blank"}],
            })
            res_nk, _ = guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_P2_ALL", "--batch", bid, "--patch-file", str(spec_nk)])
            warns = {w["keep_id"]: w for w in res_nk["reindexed_negative_keep_warnings"]}
            self.assertIn("NK_ABS_CH2", warns)
            self.assertEqual(warns["NK_ABS_CH2"]["added_lines"], 2)  # +2 total physical lines (including blank line)
            self.assertIn("NK_NE_CH1", warns)
            self.assertEqual(warns["NK_NE_CH1"]["added_lines"], 1)  # +1 non-empty paragraph ONLY (blank line excluded!)

            # P2-4: O(N) prefix digest builder is byte-exact with compute_provisional_newterms_digest
            synth_chunks = [
                {"chunk_id": f"chunk_{i:03d}", "status": "validated" if i % 3 != 0 else "pending", "lane_generation": 1, "newterms_sha256": (f"{i:064x}" if i % 2 == 0 else None)}
                for i in range(1, 25)
            ]
            pref = cm.build_provisional_newterms_prefix_digests(synth_chunks, 1)
            for idx in range(len(synth_chunks)):
                self.assertEqual(pref[idx], cm.compute_provisional_newterms_digest(synth_chunks, idx, 1))

    def test_tier2_astra_v140_regressions(self) -> None:
        import subprocess, sys
        from workflow.helpers import guarded_patch
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            shutil.copy2(NWU_ROOT / "nwu.py", ws / "nwu.py")
            nd, bd, bid, raw0_sha, r0_sha = self._seed_a51_two_chapter_batch(ws, "SYNTH_T2_ASTRA")

            # T2-P1-2: Single evidence PASS lacking session_id CANNOT credit 2 distinct reviewers!
            pkg_dir = bd / "staging" / "pkg_t2"
            _write_json(pkg_dir / "review_pkg_manifest.json", {"expected_reviewers": 2, "dual_review_scope": {"finding_ids": ["F_SPOOF"]}})
            ev_p = pkg_dir / "shared_nosess.jsonl"
            ev_b = (json.dumps({
                "finding_id": "F_SPOOF", "review_mode": "INDEPENDENT", "verdict": "PASS",
                "input_sha256": raw0_sha, "reader_readback_sha": r0_sha,
            }) + "\n").encode("utf-8")
            ev_p.write_bytes(ev_b)
            ev_sha = cm.sha256_bytes(ev_b)
            rows_spoof = self._base_ledger_rows(raw0_sha) + [
                self._rec("OP_SP1", 1, raw0_sha, r0_sha, finding_id="F_SPOOF", review_package_sha256=ev_sha, evidence_ref="staging/pkg_t2/shared_nosess.jsonl", session_id="S_QA1"),
                self._rec("OP_SP2", 1, raw0_sha, r0_sha, finding_id="F_SPOOF", review_package_sha256=ev_sha, evidence_ref="staging/pkg_t2/shared_nosess.jsonl", session_id="S_QA2"),
            ]
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(rows_spoof))
            with self.assertRaises(cm.NWUError) as ctx_sp:
                cm.check_a51_gate(ws, nd, bd)
            viols_sp = ctx_sp.exception.details["violations"]
            self.assertTrue(any("A51_INSUFFICIENT_DISTINCT_REVIEWERS:1:F_SPOOF" in v for v in viols_sp), viols_sp)

            # T2-P1-1: Untracked manual line insertion above identical lines MUST fail rollback closed!
            (bd / "Reader_CURRENT.txt").write_text(
                "Chương 1: Một\n\nDòng B giống hệt.\n\nDòng A cũ.\n\nChương 2: Hai\n\nNội dung chương hai.\n",
                encoding="utf-8", newline="\n",
            )
            bs = cm.read_json_file(bd / "BATCH_STATE.json")
            bs["reader_current_sha"] = cm.sha256_file(bd / "Reader_CURRENT.txt")
            _write_json(bd / "BATCH_STATE.json", bs)
            spec_ab = bd / "staging" / "ab.json"
            _write_json(spec_ab, {
                "expected_before_sha": bs["reader_current_sha"], "coord_mode": "absolute_line",
                "edits": [{"line": 5, "expected_before": "Dòng A cũ.", "replacement": "Dòng B giống hệt.", "chapter_id": 1, "reason": "a_to_b"}],
            })
            d_ab, _ = guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_T2_ASTRA", "--batch", bid, "--patch-file", str(spec_ab)])
            # Manual untracked insertion shifts lines down so old line 5 now points to the FIRST "Dòng B giống hệt."
            (bd / "Reader_CURRENT.txt").write_text(
                "Chương 1: Một\n\nDòng chèn thủ công.\n\nDòng B giống hệt.\n\nDòng B giống hệt.\n\nChương 2: Hai\n\nNội dung chương hai.\n",
                encoding="utf-8", newline="\n",
            )
            with self.assertRaises(cm.NWUError) as ctx_rb:
                guarded_patch._dispatch(["--workspace", str(ws), "rollback", "--novel", "SYNTH_T2_ASTRA", "--batch", bid, "--delta-id", d_ab["delta_id"]])
            self.assertEqual(ctx_rb.exception.code, "ROLLBACK_CONFLICT_OVERWRITTEN")

            # T2-P1-3: Empty staging test module (0 test cases) fails _run_staging_test_suite!
            (ws / "workflow" / "tests" / "test_build2_parity.py").write_text("# intentionally empty\n", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx_emp:
                integrity._run_staging_test_suite(ws, doc_only=True, include_parity=True)
            self.assertEqual(ctx_emp.exception.code, "STAGING_TESTS_FAILED")
            self.assertIn("STAGING_EMPTY_TEST_MODULE:test_build2_parity.py", ctx_emp.exception.details.get("stderr_tail", ""))

            # T2-P1-4: ceo_lock term in chapter SOURCE is never dropped in scene scope even under shifted merge/split + mistranslation
            mg = cm.read_json_file(nd / "MASTER_GLOSSARY.json")
            mg["terms"].append(_make_master_term("T_LOCK_MID", "紫霄宫", "Tử Tiêu Cung", lock="ceo_lock"))
            _write_json(nd / "MASTER_GLOSSARY.json", mg)
            src_paras = [f"前段{i}。" for i in range(1, 7)] + ["核心地点是紫霄宫。"] + [f"后段{i}。" for i in range(1, 7)]
            rdr_paras = ["Gộp đầu 1.", "Gộp đầu 2.", "Đoạn dịch sai cung điện.", "Tách 1.", "Tách 2.", "Tách 3.", "Tách 4.", "Tách 5.", "Tách 6.", "Tách 7.", "Tách 8.", "Tách 9.", "Tách 10."]
            (bd / "SOURCE_CLEAN.txt").write_text("第1章 一\n\n" + "\n\n".join(src_paras) + "\n", encoding="utf-8", newline="\n")
            (bd / "Reader_CURRENT.txt").write_text("Chương 1: Một\n\n" + "\n\n".join(rdr_paras) + "\n", encoding="utf-8", newline="\n")
            it_p = bd / "staging" / "t2_scene.jsonl"
            it_p.write_text(json.dumps({"finding_id": "F_LOCK", "chapter_id": 1, "line": 7}) + "\n", encoding="utf-8")
            out_t2s = bd / "staging" / "pkg_t2_scene"
            res_t2s, _ = batch._dispatch([
                "--workspace", str(ws), "build-review-pkg", "--novel", "SYNTH_T2_ASTRA", "--batch", bid,
                "--items", str(it_p), "--out-dir", str(out_t2s), "--authority-scope", "scene", "--scene-radius", "1",
            ])
            self.assertEqual(res_t2s["authority_scope_effective"], "scene")
            auth_t2s = cm.read_json_file(out_t2s / "shared_authority_compact.json")
            self.assertIn("紫霄宫", {t["source"] for t in auth_t2s["terms"]})

            # T2-P2-6: diagnose flags non-dict or non-list active_batches as CORRUPT_ACTIVE_BATCHES with null count
            for bad_payload in ("[]", '{"active_batches": "abc"}'):
                (nd / "ACTIVE_BATCHES.json").write_text(bad_payload, encoding="utf-8")
                proc = subprocess.run(
                    [sys.executable, "-B", str(ws / "nwu.py"), "diagnose", "--workspace", str(ws), "--novel", "SYNTH_T2_ASTRA", "--json"],
                    capture_output=True, text=True, encoding="utf-8", timeout=30,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                dg = json.loads(proc.stdout)
                self.assertEqual(dg["status"], "WARN")
                self.assertIsNone(dg["novels"][0]["active_batches"])
                self.assertIn("CORRUPT_ACTIVE_BATCHES:SYNTH_T2_ASTRA", dg["issues"])

    def test_w5_b2_alt_radar_window_index_and_b3_reduce_staging_check_only(self):
        """Track B2-Alt (slice-window --radar) & Track B3 (reduce-staging --check-only) full guardrails."""
        with tempfile.TemporaryDirectory() as td:
            ws = _copy_ws(Path(td))
            nd, bd, bid = _seed_novel_and_batch(
                ws,
                "SYNTH_W5_B23",
                [
                    (1, "一", "林风出发。"),
                    (2, "二", "林风驻足。"),
                    (3, "三", "林风归来。"),
                ],
                terms=[_make_master_term("T1", "林风", "Lâm Phong")],
            )
            reader_txt = (
                "Chương 1: Một\n"
                "Lâm Phong xuất phát.\n"
                "Dòng có stray online ở đây.\n"
                "\n"
                "Chương 2: Hai\n"
                "Lâm Phong dừng chân.\n"
                "\n"
                "Chương 3: Ba\n"
                "Lâm Phong trở về.\n"
                "Dòng cuối chương ba với nhiều văn bản dài " + ("rất dài " * 20) + ".\n"
            )
            (bd / "RAW0.txt").write_text(reader_txt, encoding="utf-8", newline="\n")
            (bd / "Reader_CURRENT.txt").write_text(reader_txt, encoding="utf-8", newline="\n")
            _write_json(bd / "BATCH_GLOSSARY.json", {"name": "SYNTH_W5_B23", "source_lang": "zh", "target_lang": "vi", "terms": []})
            rdr_sha = cm.sha256_file(bd / "Reader_CURRENT.txt")
            live_auth = cm.get_live_authority_version(nd)

            radar_p = bd / "staging" / "radar.jsonl"
            radar_rows = [
                # Watchlist hit ch1 (will be sorted last)
                {"candidate_id": "RAD_0001", "kind": "watchlist_hit", "chapter_id": 1, "coord_mode": "absolute_line", "anchor": "L2",
                 "context_sentences": ["Chương 1: Một", "Lâm Phong xuất phát.", "Dòng có stray online ở đây."],
                 "detail": {"term_cn": "风", "branch": "C", "expected_target": "Phong", "ordinary_senses_note": "Ordinary wind kept as gió.", "guard": "keep_ordinary"},
                 "semantic_verdict": None},
                # Stray ch1 (priority 1)
                {"candidate_id": "RAD_0002", "kind": "strays", "chapter_id": 1, "coord_mode": "absolute_line", "anchor": "L3",
                 "context_sentences": ["Lâm Phong xuất phát.", "Dòng có stray online ở đây.", ""],
                 "detail": {"stray_tokens": [{"token": "online"}], "line_text": "Dòng có stray online ở đây."},
                 "semantic_verdict": None},
                # Nonempty index ch1 -> reader_slice_line MUST be None!
                {"candidate_id": "RAD_0003", "kind": "terms", "chapter_id": 1, "coord_mode": "nonempty_index", "anchor": "P2",
                 "context_sentences": ["Lâm Phong xuất phát."],
                 "detail": {"target": "Lâm Phong", "source_context_sentences": ["林风出发。"]},
                 "semantic_verdict": None},
                # Ch2 hit (should be EXCLUDED from non-contiguous 1,3 window!)
                {"candidate_id": "RAD_0004", "kind": "strays", "chapter_id": 2, "coord_mode": "absolute_line", "anchor": "L6",
                 "context_sentences": ["Lâm Phong dừng chân."],
                 "detail": {"stray_tokens": [{"token": "x"}]},
                 "semantic_verdict": None},
                # Critical source-side boundary anomaly ch3 -> reader_slice_line MUST be None, source_slice_line mapped!
                {"candidate_id": "RAD_0005", "kind": "chapter_boundary_anomaly", "chapter_id": 3, "coord_mode": "absolute_line", "anchor": "L9",
                 "context_sentences": ["第3章 三"],
                 "detail": {"file": "SOURCE_CLEAN.txt", "anomaly": "prefix_attached", "line_text": "第3章 三"},
                 "semantic_verdict": None},
                # Ch3 reader absolute_line L10 (non-contiguous 1,3 -> ch1 has lines 1..4, ch3 starts at slice line 5, L8=5, L9=6, L10=7!)
                {"candidate_id": "RAD_0006", "kind": "number_mismatch", "chapter_id": 3, "coord_mode": "absolute_line", "anchor": "L10",
                 "context_sentences": ["Dòng cuối chương ba với nhiều văn bản dài " + ("rất dài " * 20) + "."],
                 "detail": {"missing_from_reader": ["99"]},
                 "semantic_verdict": None},
                # Ch3 anchor_quote -> reader_slice_line MUST be None!
                {"candidate_id": "RAD_0007", "kind": "watchlist_hit", "chapter_id": 3, "coord_mode": "anchor_quote", "anchor": "Lâm Phong trở về.",
                 "context_sentences": ["Lâm Phong trở về."],
                 "detail": {"term_cn": "风", "branch": "C", "expected_target": "Phong", "ordinary_senses_note": "Custom exception note ch3."},
                 "semantic_verdict": None},
            ]
            radar_p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in radar_rows) + "\n", encoding="utf-8")
            radar_sha_before = cm.sha256_file(radar_p)

            # 1. Hard mode guards: blind mode -> BLIND_CONTEXT_CONTAMINATED; w2-source -> INVALID_FLAG_FOR_MODE
            with self.assertRaises(cm.NWUError) as ctx_bl:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window", "--novel", "SYNTH_W5_B23", "--batch", bid,
                    "--chapters", "1-2", "--mode", "w4-blind-vi", "--out-dir", str(bd / "staging" / "blind_rad"),
                    "--radar", str(radar_p),
                ])
            self.assertEqual(ctx_bl.exception.code, "BLIND_CONTEXT_CONTAMINATED")

            with self.assertRaises(cm.NWUError) as ctx_w2:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window", "--novel", "SYNTH_W5_B23", "--batch", bid,
                    "--chapters", "1-2", "--mode", "w2-source", "--out-dir", str(bd / "staging" / "w2_rad"),
                    "--radar", str(radar_p),
                ])
            self.assertEqual(ctx_w2.exception.code, "INVALID_FLAG_FOR_MODE")

            # 2. Non-contiguous window 1,3 with --radar
            out_nc = bd / "staging" / "w4_nc_1_3"
            res_nc, _ = batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_W5_B23", "--batch", bid,
                "--chapters", "1,3", "--mode", "w4-semantic", "--out-dir", str(out_nc),
                "--radar", str(radar_p),
            ])
            self.assertEqual(cm.sha256_file(radar_p), radar_sha_before)  # 0 mutation of canonical radar.jsonl
            self.assertIn("radar_window_index", res_nc)
            self.assertEqual(res_nc["radar_window_index"]["radar_source_sha256"], radar_sha_before)
            idx_doc = cm.read_json_file(out_nc / "radar_window_index.json")
            self.assertEqual(idx_doc["semantic_evidence_notice"], "INDEX_ONLY_NOT_SEMANTIC_SUBSTITUTE")
            self.assertEqual(idx_doc["window_chapters"], [1, 3])
            self.assertEqual(idx_doc["total_hits"], 6)
            self.assertNotIn("RAD_0004", {h["candidate_id"] for h in idx_doc["hits"]})
            # Priority ordering: critical (chapter_boundary_anomaly, number_mismatch) first, watchlist_hit last
            self.assertIn(idx_doc["hits"][0]["kind"], {"chapter_boundary_anomaly", "number_mismatch"})
            self.assertEqual(idx_doc["hits"][-1]["kind"], "watchlist_hit")
            by_cid = {h["candidate_id"]: h for h in idx_doc["hits"]}
            # F01: without provenance sidecar or detail.line_text, legacy context_sentences-only rows
            # MUST NOT certify exact reader_slice_line (anchor_unverified=True), while detail.line_text DOES certify!
            self.assertIsNone(by_cid["RAD_0001"]["reader_slice_line"])
            self.assertTrue(by_cid["RAD_0001"]["anchor_unverified"])
            self.assertEqual(by_cid["RAD_0002"]["reader_slice_line"], 3)
            self.assertFalse(by_cid["RAD_0002"].get("anchor_unverified", False))
            self.assertIsNone(by_cid["RAD_0003"]["reader_slice_line"])
            self.assertEqual(by_cid["RAD_0003"]["source_snippet"], "林风出发。")
            self.assertIsNone(by_cid["RAD_0005"]["reader_slice_line"])
            self.assertIsNone(by_cid["RAD_0006"]["reader_slice_line"])
            self.assertTrue(by_cid["RAD_0006"]["anchor_unverified"])
            self.assertLessEqual(len(by_cid["RAD_0006"]["reader_snippet"]), 100)
            self.assertIsNone(by_cid["RAD_0007"]["reader_slice_line"])
            self.assertEqual(idx_doc["unverified_anchor_count"], 2)

            # With valid provenance sidecar (fresh radar.py scan), ALL absolute_line anchors certify exact slice_line!
            prov_p = radar_p.with_name(radar_p.name + ".provenance.json")
            _write_json(prov_p, {
                "schema_version": 1,
                "novel_id": "SYNTH_W5_B23",
                "batch_id": bid,
                "radar_sha256": radar_sha_before,
                "reader_sha256": rdr_sha,
                "source_sha256": cm.sha256_file(bd / "SOURCE_CLEAN.txt"),
            })
            out_nc_prov = bd / "staging" / "w4_nc_1_3_prov"
            batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_W5_B23", "--batch", bid,
                "--chapters", "1,3", "--mode", "w4-semantic", "--out-dir", str(out_nc_prov),
                "--radar", str(radar_p),
            ])
            idx_prov = cm.read_json_file(out_nc_prov / "radar_window_index.json")
            self.assertEqual(idx_prov["unverified_anchor_count"], 0)
            by_cid_p = {h["candidate_id"]: h for h in idx_prov["hits"]}
            self.assertEqual(by_cid_p["RAD_0001"]["reader_slice_line"], 2)
            self.assertEqual(by_cid_p["RAD_0002"]["reader_slice_line"], 3)
            slice_lines = (out_nc_prov / "Reader_CURRENT_slice.txt").read_text(encoding="utf-8").splitlines()
            r6_line = by_cid_p["RAD_0006"]["reader_slice_line"]
            self.assertIsNotNone(r6_line)
            self.assertIn("Dòng cuối chương ba", slice_lines[r6_line - 1])
            prov_p.unlink()

            # F01 exact regression test: inserting a non-empty line at L2 shifts real L3 -> L4,
            # leaving neighboring sentence ("Lâm Phong xuất phát.") at L3; legacy context_sentences MUST NOT certify L3!
            f01_rad = bd / "staging" / "radar_f01_l2_insert.jsonl"
            f01_rad.write_text(
                json.dumps({
                    "candidate_id": "RAD_F01", "kind": "watchlist_hit", "chapter_id": 1,
                    "coord_mode": "absolute_line", "anchor": "L3",
                    "context_sentences": ["Lâm Phong xuất phát.", "Dòng có stray online ở đây."],
                    "detail": {"term_cn": "风", "branch": "C", "expected_target": "Phong"},
                }, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            f01_shifted = reader_txt.replace("Chương 1: Một\n", "Chương 1: Một\nDòng không rỗng chèn tại L2.\n", 1)
            (bd / "Reader_CURRENT.txt").write_text(f01_shifted, encoding="utf-8", newline="\n")
            f01_out = bd / "staging" / "w4_f01_out"
            batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_W5_B23", "--batch", bid,
                "--chapters", "1", "--mode", "w4-semantic", "--out-dir", str(f01_out),
                "--radar", str(f01_rad),
            ])
            f01_idx = cm.read_json_file(f01_out / "radar_window_index.json")
            self.assertEqual(f01_idx["unverified_anchor_count"], 1)
            self.assertIsNone(f01_idx["hits"][0]["reader_slice_line"])
            self.assertTrue(f01_idx["hits"][0]["anchor_unverified"])
            self.assertEqual(f01_idx["hits"][0]["anchor"], "L3")
            self.assertEqual(f01_idx["hits"][0]["candidate_id"], "RAD_F01")
            (bd / "Reader_CURRENT.txt").write_text(reader_txt, encoding="utf-8", newline="\n")
            # Watchlist notes deduped & custom exception note preserved inline!
            self.assertIn("风", idx_doc["watchlist_notes"])
            self.assertEqual(idx_doc["watchlist_notes"]["风"]["guard"], "keep_ordinary")
            self.assertNotIn("ordinary_senses_note", by_cid["RAD_0001"]["detail"])
            self.assertEqual(by_cid["RAD_0007"]["detail"]["ordinary_senses_note"], "Custom exception note ch3.")

            # Re-running without --radar unlinks stale radar_window_index.json
            batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_W5_B23", "--batch", bid,
                "--chapters", "1-2", "--mode", "w4-semantic", "--out-dir", str(out_nc),
            ])
            self.assertFalse((out_nc / "radar_window_index.json").exists())

            # 3. Track B3: reduce-staging --check-only (read-only, 0 disk writes, tool_obligations & pins)
            ev_art = bd / "staging" / "ev_receipt.txt"
            ev_art.write_text("verified tool evidence\n", encoding="utf-8")
            ev_sha = cm.sha256_file(ev_art)
            w4_in = bd / "staging" / "w4_chk.jsonl"
            w4_in.write_text("\n".join([
                json.dumps({"record_type": "chapter_done", "chapter_id": 1, "state": "clean", "covered_100pct": True, "authority_version": live_auth, "reader_sha256": rdr_sha}),
                json.dumps({"finding_id": "F1", "chapter_id": 1, "family_id": "FAM_A", "blocking_level": "blocking", "reason": "test", "authority_version": live_auth, "reader_sha256": rdr_sha}),
                json.dumps({
                    "record_type": "task_result", "work_order_id": "WO1", "role": "w4-chunk-semantic-reviewer", "status": "DONE",
                    "covered_scope": [1, 2], "authority_version": live_auth, "reader_sha256": rdr_sha,
                    "selected_tools": [{"tool_id": "rg", "capability": "search", "scope": "staging/", "expected_evidence": "receipt"}],
                    "tool_receipts": [{"tool_id": "ripgrep", "status": "EXECUTED", "locator": "staging/ev_receipt.txt", "exit_code": 0, "output_sha256": ev_sha}],
                }),
            ]) + "\n", encoding="utf-8")

            # Remove .novel_commit.lock & shared/system_patches/.system.lock to prove public CLI --check-only creates ZERO files across ENTIRE workspace!
            for lf in (nd / ".novel_commit.lock", ws / "shared" / "system_patches" / ".system.lock", ws / "shared" / "system_patches" / "active_helpers.json"):
                if lf.exists():
                    lf.unlink()
            before_files = {p.relative_to(ws).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns) for p in ws.rglob("*") if p.is_file()}
            unused_out = bd / "staging" / "must_not_be_created.json"

            chk_res, _ = batch._dispatch([
                "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_W5_B23", "--batch", bid,
                "--stage", "w4", "--inputs", str(w4_in), "--out", str(unused_out), "--check-only",
            ])
            after_files = {p.relative_to(ws).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns) for p in ws.rglob("*") if p.is_file()}
            self.assertEqual(before_files, after_files)  # 0 disk writes across ENTIRE workspace (incl. helper leases)!
            self.assertFalse(unused_out.exists())
            self.assertEqual(chk_res["status"], "OK")
            self.assertTrue(chk_res["check_only"])
            self.assertEqual(chk_res["verification_level"], "SCHEMA_AND_STRUCTURAL_ONLY_NOT_SEMANTIC_PASS")
            self.assertEqual(chk_res["findings_count"], 1)
            self.assertEqual(chk_res["chapter_done_count"], 1)
            self.assertEqual(chk_res["covered_scope_count"], 2)
            self.assertEqual(chk_res["task_result_count"], 1)
            self.assertEqual(chk_res["tool_obligations_checked"], 1)
            self.assertEqual(chk_res["input_sha256s"]["w4_chk.jsonl"], cm.sha256_file(w4_in))

            # Blind QA P1 #2: incomplete / non-terminal TASK_RESULT & invalid/out-of-active covered_scope MUST fail closed!
            w4_empty_tr = bd / "staging" / "w4_empty_tr.jsonl"
            w4_empty_tr.write_text(json.dumps({"record_type": "task_result"}) + "\n", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx_etr:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_W5_B23", "--batch", bid,
                    "--stage", "w4", "--inputs", str(w4_empty_tr), "--check-only",
                ])
            self.assertEqual(ctx_etr.exception.code, "INVALID_TASK_RESULT")

            w4_running_tr = bd / "staging" / "w4_running_tr.jsonl"
            w4_running_tr.write_text(
                "\n".join([
                    json.dumps({"record_type": "chapter_done", "chapter_id": 1, "authority_version": live_auth, "reader_sha256": rdr_sha}),
                    json.dumps({"record_type": "task_result", "work_order_id": "WO1", "role": "w4-chunk-semantic-reviewer", "status": "RUNNING", "covered_scope": [999, -1], "authority_version": live_auth, "reader_sha256": rdr_sha}),
                ]) + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(cm.NWUError) as ctx_run:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_W5_B23", "--batch", bid,
                    "--stage", "w4", "--inputs", str(w4_running_tr), "--check-only",
                ])
            self.assertEqual(ctx_run.exception.code, "INVALID_TASK_RESULT")

            w4_oob_scope = bd / "staging" / "w4_oob_scope.jsonl"
            w4_oob_scope.write_text(
                json.dumps({"record_type": "task_result", "work_order_id": "WO1", "role": "w4-chunk-semantic-reviewer", "status": "DONE", "covered_scope": [999, -1], "authority_version": live_auth, "reader_sha256": rdr_sha}) + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(cm.NWUError) as ctx_oob:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_W5_B23", "--batch", bid,
                    "--stage", "w4", "--inputs", str(w4_oob_scope), "--check-only",
                ])
            self.assertEqual(ctx_oob.exception.code, "INVALID_COVERED_SCOPE")

            # Blind QA P2 #6: stale radar MUST NOT emit shifted reader_slice_line after line insertion before locus!
            # (a) Legacy radar (no sidecar): inserting 1 line before L3 shifts L3 text -> fail closed STALE_RADAR_INPUT
            shifted_reader = reader_txt.replace("Lâm Phong xuất phát.\n", "Lâm Phong xuất phát.\nDòng mới chèn thêm trước locus.\n", 1)
            (bd / "Reader_CURRENT.txt").write_text(shifted_reader, encoding="utf-8", newline="\n")
            with self.assertRaises(cm.NWUError) as ctx_stale_rad:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window", "--novel", "SYNTH_W5_B23", "--batch", bid,
                    "--chapters", "1", "--mode", "w4-semantic", "--out-dir", str(bd / "staging" / "w4_stale_rad"),
                    "--radar", str(radar_p),
                ])
            self.assertEqual(ctx_stale_rad.exception.code, "STALE_RADAR_INPUT")

            # (b) Legacy radar row with no line_text and no context_sentences on body line -> reader_slice_line is None (never bogus!)
            bare_rad = bd / "staging" / "radar_bare.jsonl"
            bare_rad.write_text(
                json.dumps({"candidate_id": "R_BARE", "kind": "strays", "chapter_id": 1, "coord_mode": "absolute_line", "anchor": "L3", "detail": {}}) + "\n",
                encoding="utf-8",
            )
            bare_out = bd / "staging" / "w4_bare_rad"
            batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_W5_B23", "--batch", bid,
                "--chapters", "1", "--mode", "w4-semantic", "--out-dir", str(bare_out),
                "--radar", str(bare_rad),
            ])
            bare_idx = cm.read_json_file(bare_out / "radar_window_index.json")
            self.assertIsNone(bare_idx["hits"][0]["reader_slice_line"])
            self.assertTrue(bare_idx["hits"][0]["anchor_unverified"])
            self.assertEqual(bare_idx["unverified_anchor_count"], 1)

            # (c) Provenance sidecar from radar.py scan detects even 1-char edit -> STALE_RADAR_INPUT!
            (bd / "Reader_CURRENT.txt").write_text(reader_txt, encoding="utf-8", newline="\n")
            scan_rad = bd / "staging" / "radar_scanned.jsonl"
            from workflow.helpers import radar as _radar_mod  # noqa: PLC0415
            _radar_mod._dispatch([
                "--workspace", str(ws), "scan", "--novel", "SYNTH_W5_B23", "--batch", bid,
                "--out", str(scan_rad),
            ])
            self.assertTrue(scan_rad.with_name(scan_rad.name + ".provenance.json").is_file())
            (bd / "Reader_CURRENT.txt").write_text(reader_txt.replace("xuất phát", "lên đường"), encoding="utf-8", newline="\n")
            with self.assertRaises(cm.NWUError) as ctx_prov:
                batch._dispatch([
                    "--workspace", str(ws), "slice-window", "--novel", "SYNTH_W5_B23", "--batch", bid,
                    "--chapters", "1", "--mode", "w4-semantic", "--out-dir", str(bd / "staging" / "w4_stale_prov"),
                    "--radar", str(scan_rad),
                ])
            self.assertEqual(ctx_prov.exception.code, "STALE_RADAR_INPUT")
            (bd / "Reader_CURRENT.txt").write_text(reader_txt, encoding="utf-8", newline="\n")

            # Negative cases: missing --out without --check-only, missing TASK_RESULT, forged tool receipt, stale authority
            with self.assertRaises(cm.NWUError) as ctx_no_out:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_W5_B23", "--batch", bid,
                    "--stage", "w4", "--inputs", str(w4_in),
                ])
            self.assertEqual(ctx_no_out.exception.code, "MISSING_REQUIRED_OUT")

            w4_no_tr = bd / "staging" / "w4_notr.jsonl"
            w4_no_tr.write_text(json.dumps({"finding_id": "F1", "chapter_id": 1, "authority_version": live_auth, "reader_sha256": rdr_sha}) + "\n", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx_notr:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_W5_B23", "--batch", bid,
                    "--stage", "w4", "--inputs", str(w4_no_tr), "--check-only",
                ])
            self.assertEqual(ctx_notr.exception.code, "MISSING_TASK_RESULT")

            w4_bad_to = bd / "staging" / "w4_badto.jsonl"
            w4_bad_to.write_text(json.dumps({
                "record_type": "task_result", "work_order_id": "WO1", "role": "w4-chunk-semantic-reviewer", "status": "DONE",
                "covered_scope": [1], "authority_version": live_auth, "reader_sha256": rdr_sha,
                "selected_tools": [{"tool_id": "rg", "capability": "search", "scope": "staging/", "expected_evidence": "receipt"}],
                "tool_receipts": [{"tool_id": "ripgrep", "status": "EXECUTED", "locator": "staging/forged_missing.txt", "exit_code": 0, "output_sha256": "0" * 64}],
            }) + "\n", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx_badto:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_W5_B23", "--batch", bid,
                    "--stage", "w4", "--inputs", str(w4_bad_to), "--check-only",
                ])
            self.assertEqual(ctx_badto.exception.code, "INVALID_TOOL_OBLIGATIONS")

            w4_stale = bd / "staging" / "w4_stale.jsonl"
            w4_stale.write_text(json.dumps({
                "record_type": "task_result", "work_order_id": "WO1", "role": "w4-chunk-semantic-reviewer", "status": "DONE",
                "covered_scope": [1], "authority_version": live_auth + 99, "reader_sha256": rdr_sha,
            }) + "\n", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx_st:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_W5_B23", "--batch", bid,
                    "--stage", "w4", "--inputs", str(w4_stale), "--check-only",
                ])
            self.assertEqual(ctx_st.exception.code, "STAGING_AUTHORITY_STALE")


class TestW5PipelineOptF08ProfanityNWU(unittest.TestCase):
    """Comprehensive AC-9..AC-14 coverage for NWU: F08+Q2, WP-2 optimizations, F06/F07, WP-4 profanity & CLI size."""

    def _seed_a51_batch(
        self,
        ws: Path,
        novel: str,
        *,
        qa_mode: str = "full_mode",
        review_scope: str = "all",
        independent_qa: str = "auto",
    ) -> tuple[Path, Path, str, str]:
        nd, bd, bid = _seed_novel_and_batch(
            ws,
            novel,
            [
                (1, "一", "林风走进青云城。\n\n他回头看了一眼。"),
                (2, "二", "青云城外风雪交加。\n\n众人沉默前行。"),
            ],
            terms=[_make_master_term("T1", "林风", "Lâm Phong")],
        )
        bs = cm.load_batch_state(ws, bd)
        bs["qa_mode"] = qa_mode
        bs["review_scope"] = review_scope
        bs["independent_qa_enabled"] = False if (qa_mode == "light_mode" or independent_qa == "off") else True
        rdr_txt = (
            "Chương 1: Một\n\nLâm Phong bước vào Thanh Vân Thành.\n\nHắn quay đầu nhìn một cái.\n\n"
            "Chương 2: Hai\n\nNgoài Thanh Vân Thành gió tuyết mịt mù.\n\nMọi người lặng lẽ bước đi.\n"
        )
        (bd / "Reader_CURRENT.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")
        (bd / "RAW0.txt").write_bytes((bd / "Reader_CURRENT.txt").read_bytes())
        live_sha = cm.sha256_file(bd / "Reader_CURRENT.txt")
        (bd / "BATCH_GLOSSARY.json").write_text('{"name": "bg", "source_lang": "zh-CN", "target_lang": "vi-VN", "terms": []}\n', encoding="utf-8")
        (bd / "STYLE.yaml").write_text("translation: |-\n  neutral\n", encoding="utf-8")
        bs["delivery_id"] = f"DEL_{novel}"
        bs["lineage_proven"] = True
        bs["batch_glossary_sha"] = cm.sha256_file(bd / "BATCH_GLOSSARY.json")
        bs["style_yaml_sha"] = cm.sha256_file(bd / "STYLE.yaml")
        bs["style_yaml_sha_at_raw0"] = bs["style_yaml_sha"]
        bs["source_clean_sha"] = cm.sha256_file(bd / "SOURCE_CLEAN.txt")
        bs["master_sha256"] = cm.sha256_file(nd / "MASTER_GLOSSARY.json")
        bs["raw0_sha"] = live_sha
        bs["reader_current_sha"] = live_sha
        bs["lifecycle_flags"]["file_ready"] = True
        bs["lifecycle_flags"]["batch_effective"] = True
        for ch_k in ("1", "2"):
            bs.setdefault("chapters", {}).setdefault(ch_k, {})
            bs["chapters"][ch_k]["state"] = "verified"
            bs["chapters"][ch_k]["input_sha256"] = live_sha
            bs["chapters"][ch_k]["reviewed_authority_version"] = bs.get("authority_version", 1)
        bs["last_diffed_authority_version"] = bs.get("authority_version", 1)
        _write_json(bd / "BATCH_STATE.json", bs)
        return nd, bd, bid, live_sha

    def _base_ledger(self, live_sha: str, *, session_id: str = "s_w4") -> list[dict[str, Any]]:
        def _mk(op_id: str, ch: int | None, state: str, *, pass_id: str = "P1") -> dict[str, Any]:
            return {
                "operation_id": op_id, "pass_id": pass_id, "chapter_id": ch,
                "state": state, "input_sha256": live_sha, "coord_mode": "absolute_line",
                "action": "SUMMARY", "family_id": None, "finding_id": None,
                "root_issue_id": None, "candidate_key": None,
                "owner_job": "JOB3_REVIEW_ONLY", "consumer": "W4_A51",
                "action_status": "summary_recorded", "review_mode": "N/A", "verdict": "PASS" if state == "semantic_reviewed" else "N/A",
                "review_package_sha256": None, "reader_readback_sha": live_sha,
                "blocking_level": "NONE", "fix_loop_count": 0,
                "scope_expansion_reason": None, "evidence_ref": None,
                "readback_sha": None, "session_id": session_id,
                "timestamp": "2026-12-11T00:00:00Z",
            }
        rows: list[dict[str, Any]] = []
        for ch in (1, 2):
            rows.append(_mk(f"OP_R_{ch}", ch, "radar_done", pass_id="L1"))
            rows.append(_mk(f"OP_S_{ch}", ch, "semantic_reviewed", pass_id="L2"))
        rows.append(_mk("OP_W1W4_SUM", None, "summary", pass_id="W1-W4"))
        return rows

    def test_f08_q2_matrix_cli_size_and_w6_self_review_sha_binding(self) -> None:
        from workflow.helpers import export as _export  # noqa: PLC0415

        # CLI_INTERFACE.md < 46,080 bytes (single read_file)
        cli_doc = NWU_ROOT / "workflow" / "helpers" / "CLI_INTERFACE.md"
        self.assertLess(cli_doc.stat().st_size, 46080)

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))

            # 1. light_mode rejects --independent-qa on fail-closed
            _seed_novel_and_batch(ws, "SYNTH_LM_CLASH", [(1, "一", "测试。")])
            with self.assertRaises(cm.NWUError) as ctx_lm:
                batch._dispatch([
                    "--workspace", str(ws), "start", "--novel", "SYNTH_LM_CLASH", "--range", "10-12",
                    "--session", "s_lm", "--qa-mode", "light_mode", "--independent-qa", "on",
                ])
            self.assertEqual(ctx_lm.exception.code, "LIGHT_MODE_INDEPENDENT_QA_CONFLICT")

            # 2. full_mode + OFF -> FULL_SEMANTIC_MAIN_ONLY; build-review-pkg blocked
            nd, bd, bid, live_sha = self._seed_a51_batch(ws, "SYNTH_OFF_OK", independent_qa="off")
            items_p = bd / "staging" / "it.json"
            _write_json(items_p, [{"finding_id": "F1", "chapter_id": 1, "line": 3, "blocking_level": "A", "reader": "x"}])
            with self.assertRaises(cm.NWUError) as ctx_dis:
                batch._dispatch([
                    "--workspace", str(ws), "build-review-pkg", "--novel", "SYNTH_OFF_OK", "--batch", bid,
                    "--items", str(items_p), "--out-dir", str(bd / "staging" / "pkg_dis"),
                ])
            self.assertEqual(ctx_dis.exception.code, "INDEPENDENT_QA_DISABLED")

            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(live_sha)))
            res_a51 = cm.check_a51_gate(ws, nd, bd)
            self.assertEqual(res_a51["verification_level"], "FULL_SEMANTIC_MAIN_ONLY")

            # 3. Anti-waiver: unresolved INDEPENDENT FAIL blocks even when OFF
            fail_row = {
                "operation_id": "OP_FAIL_1", "pass_id": "L4", "chapter_id": 1,
                "state": "patched", "input_sha256": live_sha, "coord_mode": "absolute_line",
                "action": "FIX", "family_id": None, "finding_id": "F_UNRES",
                "root_issue_id": None, "candidate_key": None,
                "owner_job": "JOB3_REVIEW_ONLY", "consumer": "W4_A51",
                "action_status": "unresolved_receipted", "review_mode": "INDEPENDENT", "verdict": "FAIL",
                "review_package_sha256": None, "reader_readback_sha": live_sha,
                "blocking_level": "A", "fix_loop_count": 0,
                "scope_expansion_reason": None, "evidence_ref": None,
                "readback_sha": live_sha, "session_id": "s_qa1",
                "timestamp": "2026-12-11T00:00:01Z",
            }
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(live_sha) + [fail_row]))
            with self.assertRaises(cm.NWUError) as ctx_aw:
                cm.check_a51_gate(ws, nd, bd)
            self.assertTrue(any("A51_UNRESOLVED_INDEPENDENT_QA_FAIL" in v for v in ctx_aw.exception.details.get("violations", [])))

            # 4. W3 Contamination in OFF mode requires fresh non-translator W4
            bs = cm.load_batch_state(ws, bd)
            bs["w3_lane"] = "agent_direct"
            bs["raw0_origin"] = "w3_direct"
            bs["w3_lane_generation"] = 1
            bs["w3_merged_raw0_sha"] = live_sha
            bs["w3_contamination_flag"] = "CONTAMINATED"
            bs["w3_translator_sessions"] = ["s_w3_trans"]
            bs["w3_chunks"] = [{
                "chunk_id": "chunk_001", "chapters": [1, 2], "status": "validated",
                "lane_generation": 1, "attempt_id": 1, "worker_session_ref": "s_w3_trans",
                "input_pack_sha256": live_sha, "output_sha256": live_sha,
                "metrics": {
                    "translator_attribution": {
                        "lane_generation": 1, "attempt_id": 1,
                        "output_sha256": live_sha, "sessions": ["s_w3_trans"],
                    }
                },
            }]
            _write_json(bd / "BATCH_STATE.json", bs)
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(live_sha, session_id="s_w3_trans")))
            with self.assertRaises(cm.NWUError) as ctx_cont:
                cm.check_a51_gate(ws, nd, bd)
            self.assertTrue(any("A51_W3_CONTAMINATED_REQUIRES_FRESH_W4" in v for v in ctx_cont.exception.details.get("violations", [])))
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(live_sha, session_id="s_w4_fresh")))
            self.assertEqual(cm.check_a51_gate(ws, nd, bd)["verification_level"], "FULL_SEMANTIC_MAIN_ONLY")

            # 5. Q2 Firewall in ON mode: hard-bans OBJECTIVE_DEFECT, allows CANON_OR_STYLE_JUDGMENT (1..2 rounds)
            nd2, bd2, bid2, sha2 = self._seed_a51_batch(ws, "SYNTH_Q2_FW", independent_qa="on")
            adj_obj = bd2 / "staging" / "adj_obj.json"
            _write_json(adj_obj, {
                "receipt_kind": "single_qa_adjudication_receipt",
                "ceo_approved": True, "novel_id": "SYNTH_Q2_FW", "batch_id": bid2,
                "chapter_id": 1, "finding_id": "F_Q2", "live_reader_sha": sha2,
                "disputing_sessions": ["s_qa1"], "counter_evidence_rounds": 1,
                "dispute_category": "OBJECTIVE_DEFECT",
                "primary_evidence_summary": "mistranslated", "decision_basis": "override",
            })
            fail_q2 = {
                "operation_id": "OP_Q2_F", "pass_id": "L4", "chapter_id": 1,
                "state": "patched", "input_sha256": sha2, "coord_mode": "absolute_line",
                "action": "FIX", "family_id": None, "finding_id": "F_Q2",
                "root_issue_id": None, "candidate_key": None,
                "owner_job": "JOB3_REVIEW_ONLY", "consumer": "W4_A51",
                "action_status": "unresolved_receipted", "review_mode": "INDEPENDENT", "verdict": "FAIL",
                "review_package_sha256": None, "reader_readback_sha": sha2,
                "blocking_level": "A", "fix_loop_count": 0,
                "scope_expansion_reason": None, "evidence_ref": "staging/adj_obj.json",
                "readback_sha": sha2, "adjudication_receipt_ref": "staging/adj_obj.json",
                "session_id": "s_qa1", "timestamp": "2026-12-11T00:00:01Z",
            }
            (bd2 / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(sha2) + [fail_q2]))
            with self.assertRaises(cm.NWUError) as ctx_obj:
                cm.check_a51_gate(ws, nd2, bd2)
            self.assertTrue(any("A51_ADJUDICATION_OBJECTIVE_DEFECT_FORBIDDEN" in v for v in ctx_obj.exception.details.get("violations", [])))

            adj_subj = bd2 / "staging" / "adj_subj.json"
            _write_json(adj_subj, {
                "receipt_kind": "single_qa_adjudication_receipt",
                "ceo_approved": True, "novel_id": "SYNTH_Q2_FW", "batch_id": bid2,
                "chapter_id": 1, "finding_id": "F_Q2", "live_reader_sha": sha2,
                "disputing_sessions": ["s_qa1"], "counter_evidence_rounds": 2,
                "dispute_category": "CANON_OR_STYLE_JUDGMENT",
                "primary_evidence_summary": "Canon nickname confirmed by CEO",
                "decision_basis": "CEO style call after 2 counter-evidence rounds",
            })
            (bd2 / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(sha2) + [dict(fail_q2, evidence_ref="staging/adj_subj.json", adjudication_receipt_ref="staging/adj_subj.json")]))
            res_q2_only = cm.check_a51_gate(ws, nd2, bd2)
            # Astra P1-7: Q2 exception alone without actual live INDEPENDENT PASS stays FULL_SEMANTIC_MAIN_ONLY
            self.assertEqual(res_q2_only["verification_level"], "FULL_SEMANTIC_MAIN_ONLY")
            self.assertFalse(res_q2_only["independent_verified"])
            self.assertTrue(res_q2_only["adjudicated_subjective_exception"])
            # Adding an actual artifact-backed live-SHA INDEPENDENT PASS elevates to INDEPENDENT_VERIFIED cleanly
            ch2_art_p = bd2 / "staging" / "indep_ch2_verdicts.jsonl"
            ch2_art_sha = cm.atomic_write_bytes(
                ch2_art_p,
                cm.dump_jsonl_bytes([
                    {
                        "chapter_id": 2, "finding_id": "F_CH2_OK", "review_mode": "INDEPENDENT",
                        "verdict": "PASS", "input_sha256": sha2, "reader_readback_sha": sha2, "session_id": "s_qa1",
                    }
                ]),
            )
            pass_q2_ch2 = dict(
                fail_q2, operation_id="OP_Q2_PASS_CH2", chapter_id=2, finding_id="F_CH2_OK",
                state="verified", action="KEEP", action_status="kept", verdict="PASS", blocking_level="C",
                review_package_sha256=ch2_art_sha, evidence_ref="staging/indep_ch2_verdicts.jsonl",
                adjudication_receipt_ref=None,
            )
            (bd2 / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(sha2) + [dict(fail_q2, evidence_ref="staging/adj_subj.json", adjudication_receipt_ref="staging/adj_subj.json"), pass_q2_ch2]))
            res_q2 = cm.check_a51_gate(ws, nd2, bd2)
            self.assertEqual(res_q2["verification_level"], "INDEPENDENT_VERIFIED")
            self.assertTrue(res_q2["independent_verified"])
            self.assertTrue(res_q2["adjudicated_subjective_exception"])

            # 6. Export propagates verification_level & close emits w6_signals_summary
            res_ex, _ = _export._dispatch([
                "--workspace", str(ws), "w5-export", "--novel", "SYNTH_Q2_FW", "--batch", bid2,
                "--hako-range", "1-2", "--out-dir", str(bd2 / "exports" / "exp_q2"),
            ])
            self.assertEqual(res_ex["verification_level"], "INDEPENDENT_VERIFIED")
            res_cl, _ = batch._dispatch([
                "--workspace", str(ws), "close", "--novel", "SYNTH_Q2_FW", "--batch", bid2, "--session", "S_E05",
            ])
            self.assertIn("w6_signals_summary", res_cl)

            # 7. W6 Tier-3 SELF_REVIEW with signoff_reason=independent_qa_off requires exact candidate_bundle_sha256
            changes_sr = [{"target_relpath": "README.md", "base_sha256": "0" * 64, "result_sha256": "1" * 64, "candidate_relpath": "shared/system_patches/pending/c.md"}]
            exp_bsha = integrity._compute_candidate_bundle_sha(changes_sr)
            sign_p = ws / "shared" / "system_patches" / "pending" / "ceo_signoff.json"
            sign_p.parent.mkdir(parents=True, exist_ok=True)
            _write_json(sign_p, {"ceo_approved": True, "patch_id": "P_OFF", "signoff_reason": "independent_qa_off", "candidate_bundle_sha256": "b" * 64})
            qa_rec_p = ws / "shared" / "system_patches" / "pending" / "qa_self.json"
            _write_json(qa_rec_p, {
                "patch_id": "P_OFF", "review_mode": "SELF_REVIEW", "verdict": "PASS",
                "candidate_bundle_sha256": exp_bsha,
                "ceo_fallback_signoff_ref": "shared/system_patches/pending/ceo_signoff.json",
            })
            qa_rec_obj = cm.read_json_file(qa_rec_p)
            prop_obj = {"changes": changes_sr, "candidate_bundle_sha256": exp_bsha}
            with self.assertRaises(cm.NWUError) as ctx_sr:
                integrity._verify_qa_receipt(ws, "P_OFF", prop_obj, qa_rec_obj)
            self.assertIn("candidate_bundle_sha256", str(ctx_sr.exception))
            _write_json(sign_p, {"ceo_approved": True, "patch_id": "P_OFF", "signoff_reason": "independent_qa_off", "candidate_bundle_sha256": exp_bsha})
            ok_sr = integrity._verify_qa_receipt(ws, "P_OFF", prop_obj, qa_rec_obj)
            self.assertEqual(ok_sr["review_mode"], "SELF_REVIEW")

    def test_wp2_optimizations_prefs_and_wp4_profanity_15_traps_nwu(self) -> None:
        from workflow.helpers import export as _export, guarded_patch as _gp, radar as _radar  # noqa: PLC0415
        from workflow.tests import validate_schemas as _vs  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_ws(Path(tmp))
            nd, bd, bid, live_sha = self._seed_a51_batch(ws, "SYNTH_OPT_PROF", independent_qa="on")

            # 1. check-source & probe-source emit volume_stats
            src_p = nd / "SOURCE" / "ORIGINAL" / "probe_vol.txt"
            src_p.parent.mkdir(parents=True, exist_ok=True)
            src_p.write_text("第1章 一\n\n林风出发。\n\n第2章 二\n\n林风归来。\n", encoding="utf-8", newline="\n")
            res_pr, _ = batch._dispatch(["--workspace", str(ws), "probe-source", "--source", str(src_p)])
            self.assertIn("volume_stats", res_pr)
            self.assertEqual(res_pr["volume_stats"]["chapter_count"], 2)

            # 2. Scoped prefs-set without bumping authority_version
            auth_before = cm.load_batch_state(ws, bd).get("authority_version", 1)
            batch._dispatch(["--workspace", str(ws), "prefs-set", "--scope", "workspace", "--default-independent-qa", "on", "--no-ask-lane", "on"])
            batch._dispatch(["--workspace", str(ws), "prefs-set", "--scope", "novel", "--novel", "SYNTH_OPT_PROF", "--default-independent-qa", "off", "--no-ask-qa", "on"])
            pg, _ = batch._dispatch(["--workspace", str(ws), "prefs-get"])
            self.assertEqual(pg["preferences"]["novel_prefs"]["SYNTH_OPT_PROF"]["independent_qa"], False)
            self.assertEqual(cm.load_batch_state(ws, bd).get("authority_version", 1), auth_before)

            # 3. Compact 1-Record-Per-Line JSON on W2_SHARED_GLOBAL_TERMS + W2 pipe/slash sentinel
            batch._dispatch([
                "--workspace", str(ws), "slice-window", "--novel", "SYNTH_OPT_PROF", "--batch", bid,
                "--chapters", "1", "--mode", "w2-source", "--shared-global",
                "--out-dir", str(bd / "staging" / "w2_comp"),
            ])
            sg_files = list((bd / "staging").glob("W2_SHARED_GLOBAL_TERMS_*.json"))
            self.assertTrue(sg_files)
            self.assertTrue(all(len(ln) < 1024 for ln in sg_files[0].read_text(encoding="utf-8").splitlines()))

            w2_in = bd / "staging" / "w2_pipe.jsonl"
            w2_in.write_text(json.dumps({
                "record_type": "new_term", "term_cn": "张三|李四", "proposed_target": "Trương Tam / Lý Tứ",
                "category": "character", "chapters": [1],
            }) + "\n", encoding="utf-8")
            red_w2, _ = batch._dispatch([
                "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_OPT_PROF", "--batch", bid,
                "--stage", "w2", "--inputs", str(w2_in), "--out", str(bd / "staging" / "w2_red.json"),
            ])
            w2_red_doc = cm.read_json_file(bd / "staging" / "w2_red.json")
            self.assertGreaterEqual(len(w2_red_doc.get("w2_pipe_slash_alias_warnings", [])), 1)

            # 4. reduce-staging --stage w4-qa + _extract_candidate_abs_line honors line_anchor
            qa_bad = bd / "staging" / "qa_nosess.jsonl"
            qa_bad.write_text(json.dumps({"finding_id": "F1", "chapter_id": 1, "verdict": "PASS"}) + "\n", encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx_ms:
                batch._dispatch([
                    "--workspace", str(ws), "reduce-staging", "--novel", "SYNTH_OPT_PROF", "--batch", bid,
                    "--stage", "w4-qa", "--inputs", str(qa_bad), "--check-only",
                ])
            self.assertEqual(ctx_ms.exception.code, "MISSING_SESSION_ID")
            self.assertIsNone(cm._extract_candidate_abs_line({"coord_mode": "absolute_line", "line_anchor": 42, "candidate_key": "C1:L9"}, 1))
            self.assertEqual(cm._extract_candidate_abs_line({"coord_mode": "absolute_line", "line_anchor": 42, "candidate_key": "C1:L42"}, 1), 42)
            self.assertEqual(cm._extract_candidate_abs_line({"coord_mode": "absolute_line", "line_anchor": 42}, 1), 42)

            # 5. commit-deltas --check-only produces ZERO disk writes
            delta_p = bd / "staging" / "chk_delta.jsonl"
            delta_p.write_text(json.dumps({
                "target": "MASTER_GLOSSARY.json", "op": "add",
                "term": _make_master_term("T_DRY", "玄铁", "Huyền Thiết"),
            }) + "\n", encoding="utf-8")
            def _snap(root: Path) -> dict[str, str]:
                return {str(p.relative_to(root)): cm.sha256_file(p) for p in sorted(root.rglob("*")) if p.is_file()}
            snap_before = _snap(ws)
            res_co, _ = _gp._dispatch([
                "--workspace", str(ws), "commit-deltas", "--novel", "SYNTH_OPT_PROF", "--batch", bid,
                "--deltas", str(delta_p), "--check-only",
            ])
            self.assertTrue(res_co["check_only"])
            self.assertEqual(snap_before, _snap(ws))

            # 6. validate_schemas 1-line example hint
            errs = _vs.validate_json_schema({"bad_only": True}, _vs.load_schema(NWU_ROOT / "workflow" / "schemas", "BATCH_STATE.schema.json"))
            self.assertTrue(any("| example:" in e for e in errs), errs)

            # 7. WP-4 Vietnamese 15-trap 0% FP + explicit detection + uppercase_explicit + radar + export
            vi_prof = cm.resolve_profanity_policy(cm.load_novel_profile(ws, nd))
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
            self.assertTrue(len(cm.scan_explicit_profanity("Hắn chửi thề: địt cụ nhà ngươi!", vi_prof)) >= 1)
            vi_prof_up = dict(vi_prof, uppercase_explicit=True)
            self.assertEqual(cm.scan_explicit_profanity("Hắn gầm lên: ĐỊT CỤ!", vi_prof_up), [])
            self.assertTrue(len(cm.scan_explicit_profanity("Hắn nói nhỏ: địt cụ!", vi_prof_up)) >= 1)

            (bd / "Reader_CURRENT.txt").write_text(
                "Chương 1: Một\n\nHắn ngồi phịch xuống ghế, chửi thề: địt cụ nhà ngươi!\n\nHắn quay đầu nhìn một cái.\n\n"
                "Chương 2: Hai\n\nNgoài Thanh Vân Thành gió tuyết mịt mù.\n\nMọi người lặng lẽ bước đi.\n",
                encoding="utf-8",
                newline="\n",
            )
            (bd / "RAW0.txt").write_bytes((bd / "Reader_CURRENT.txt").read_bytes())
            new_sha = cm.sha256_file(bd / "Reader_CURRENT.txt")
            bs = cm.load_batch_state(ws, bd)
            bs["raw0_sha"] = new_sha
            bs["reader_current_sha"] = new_sha
            bs["independent_qa_enabled"] = False
            for ch_k in ("1", "2"):
                bs["chapters"][ch_k]["input_sha256"] = new_sha
            _write_json(bd / "BATCH_STATE.json", bs)
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(new_sha)))

            rad_out = bd / "staging" / "rad_prof.jsonl"
            _radar._dispatch(["--workspace", str(ws), "scan", "--novel", "SYNTH_OPT_PROF", "--batch", bid, "--out", str(rad_out)])
            rad_rows = [json.loads(ln) for ln in rad_out.read_text(encoding="utf-8").splitlines() if ln.strip()]
            self.assertTrue(any(r.get("kind") == "explicit_profanity" for r in rad_rows), rad_rows)

            res_e, _ = _export._dispatch([
                "--workspace", str(ws), "w5-export", "--novel", "SYNTH_OPT_PROF", "--batch", bid,
                "--hako-range", "1-2", "--out-dir", str(bd / "exports" / "exp_prof"),
            ])
            eph = res_e.get("explicit_profanity_hits") or {}
            self.assertGreaterEqual(int(eph.get("total_hits", 0)), 1)
            self.assertIn("platform_filter_disclaimer", eph)
            self.assertIn("main_consumer_action", eph)

    def test_a51_evidence_integrity_false_pass_and_tclt_r4_scoped_pattern(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = _copy_ws(Path(td))
            nd, bd, bid, sha = self._seed_a51_batch(ws, "SYNTH_A51_INT", independent_qa="on")

            # 1. Reproduce Hydrogen false-PASS: Main self-labels INDEPENDENT PASS with different string session_id,
            #    no evidence_ref, no review_package_sha256 -> MUST stay FULL_SEMANTIC_MAIN_ONLY!
            bare_ind = [
                {
                    "operation_id": f"OP_FAKE_IND_{ch}", "pass_id": "L4", "chapter_id": ch,
                    "state": "verified", "input_sha256": sha, "coord_mode": "absolute_line",
                    "action": "KEEP", "family_id": None, "finding_id": None,
                    "root_issue_id": None, "candidate_key": None,
                    "owner_job": "JOB3_REVIEW_ONLY", "consumer": "W4_A51",
                    "action_status": "kept", "review_mode": "INDEPENDENT", "verdict": "PASS",
                    "review_package_sha256": None, "reader_readback_sha": sha,
                    "blocking_level": "NONE", "fix_loop_count": 0,
                    "scope_expansion_reason": None, "evidence_ref": None,
                    "readback_sha": sha, "session_id": "fake_indep_string_id",
                    "timestamp": "2026-12-12T00:00:01Z",
                }
                for ch in (1, 2)
            ]
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(sha) + bare_ind))
            res_fake = cm.check_a51_gate(ws, nd, bd)
            self.assertEqual(res_fake["verification_level"], "FULL_SEMANTIC_MAIN_ONLY")
            self.assertFalse(res_fake["independent_verified"])
            self.assertEqual(res_fake["independent_qa_unverified_claims"], 2)

            # 2. Manifest-only cheat (evidence_ref points to review_pkg_manifest.json with matching SHA) -> rejected!
            mf_dir = bd / "staging" / "rpkg_cheat"
            mf_dir.mkdir(parents=True, exist_ok=True)
            mf_p = mf_dir / "review_pkg_manifest.json"
            mf_sha = cm.atomic_write_json(mf_p, {"schema_version": 1, "waves": [{"wave_id": "w1", "chapters": [1, 2]}]})
            mf_cheat = [dict(r, evidence_ref="staging/rpkg_cheat/review_pkg_manifest.json", review_package_sha256=mf_sha) for r in bare_ind]
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(sha) + mf_cheat))
            res_mf = cm.check_a51_gate(ws, nd, bd)
            self.assertEqual(res_mf["verification_level"], "FULL_SEMANTIC_MAIN_ONLY")
            self.assertFalse(res_mf["independent_verified"])
            shutil.rmtree(mf_dir)

            # 3. Partial 1-of-2 coverage without manifest scope -> MUST NOT inflate whole batch to INDEPENDENT_VERIFIED!
            part_p = bd / "staging" / "indep_ch1_only.jsonl"
            part_sha = cm.atomic_write_bytes(
                part_p,
                cm.dump_jsonl_bytes([
                    {"chapter_id": 1, "review_mode": "INDEPENDENT", "verdict": "PASS", "input_sha256": sha, "reader_readback_sha": sha, "session_id": "codex_ext_01"}
                ]),
            )
            part_rec = dict(bare_ind[0], session_id="codex_ext_01", evidence_ref="staging/indep_ch1_only.jsonl", review_package_sha256=part_sha)
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(sha) + [part_rec]))
            res_part = cm.check_a51_gate(ws, nd, bd)
            self.assertEqual(res_part["verification_level"], "FULL_SEMANTIC_MAIN_ONLY")
            self.assertFalse(res_part["independent_verified"])
            self.assertEqual(res_part["independent_qa_verified_chapters"], [1])
            self.assertEqual(res_part["independent_qa_required_scope"], [1, 2])

            # 4. Valid TCLT-r4-style scoped maintenance + external reviewer verdict artifact (scope_chapters={1}) -> INDEPENDENT_VERIFIED!
            res_scoped = cm.check_a51_gate(ws, nd, bd, scope_chapters={1})
            self.assertEqual(res_scoped["verification_level"], "INDEPENDENT_VERIFIED")
            self.assertTrue(res_scoped["independent_verified"])

            # 5. Valid full-scope clean batch with separate reviewer verdict artifact covering all releasable chapters -> INDEPENDENT_VERIFIED!
            full_p = bd / "staging" / "indep_full_verdicts.jsonl"
            full_sha = cm.atomic_write_bytes(
                full_p,
                cm.dump_jsonl_bytes([
                    {"chapter_id": ch, "review_mode": "INDEPENDENT", "verdict": "PASS", "input_sha256": sha, "reader_readback_sha": sha, "session_id": "codex_ext_01"}
                    for ch in (1, 2)
                ]),
            )
            full_recs = [dict(r, session_id="codex_ext_01", evidence_ref="staging/indep_full_verdicts.jsonl", review_package_sha256=full_sha) for r in bare_ind]
            (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(sha) + full_recs))
            res_full = cm.check_a51_gate(ws, nd, bd)
            self.assertEqual(res_full["verification_level"], "INDEPENDENT_VERIFIED")
            self.assertTrue(res_full["independent_verified"])

            # A result must bind the exact review scope, identity and Reader bytes.
            for change in ({"finding_id": "other"}, {"finding_id": False}, {"session_id": None},
                           {"reader_readback_sha": None}, {"stale_claim": True}):
                with self.subTest(change=change):
                    rows = [dict(chapter_id=ch, review_mode="INDEPENDENT", verdict="PASS",
                                 reader_readback_sha=sha, session_id="codex_ext_01") for ch in (1, 2)]
                    stale = change.get("stale_claim")
                    if not stale:
                        rows[0].update(change)
                    proof = bd / "staging/indep_full_verdicts.jsonl"
                    proof.write_bytes("".join(json.dumps(row) + "\n" for row in rows).encode())
                    claims = [dict(r, session_id="codex_ext_01", evidence_ref="staging/indep_full_verdicts.jsonl",
                                   review_package_sha256=cm.sha256_file(proof)) for r in bare_ind]
                    if stale:
                        claims[0]["reader_readback_sha"] = "a" * 64
                    (bd / "QA_LEDGER.jsonl").write_bytes(cm.dump_jsonl_bytes(self._base_ledger(sha) + claims))
                    result = cm.check_a51_gate(ws, nd, bd)
                    self.assertFalse(result["independent_verified"])


    def test_radar_approved_master_stray_allowlist_precision(self) -> None:
        from workflow.helpers import radar as _radar  # noqa: PLC0415
        with tempfile.TemporaryDirectory() as td:
            ws = _copy_ws(Path(td))
            nd, bd, bid, _ = self._seed_a51_batch(ws, "SYNTH_RAD_MG", independent_qa="off")
            # Remove BATCH_GLOSSARY.json so only MASTER_GLOSSARY.json authority is tested
            bg_p = bd / "BATCH_GLOSSARY.json"
            if bg_p.is_file():
                bg_p.unlink()
            (bd / "SOURCE_CLEAN.txt").write_text(
                "第1章 初入仙舟\n\n仙舟罗浮的云骑军出发了。\n\n他在酒吧街边停下。\n\n"
                "第2章 异界测试\n\n普通的中文句子没有英文。\n\n最后一行结束。\n",
                encoding="utf-8",
                newline="\n",
            )
            (bd / "Reader_CURRENT.txt").write_text(
                "Chương 1: Bước vào Xianzhou\n\n"
                "Vân Kỵ của Xianzhou Luofu xuất phát tới Jarilo-VI.\n\n"
                "Hắn gõ sai luofu và nói hello Luofu trước quán bar cùng với feathers và PendingTerm và DeprecatedTerm và ProtectedToken.\n\n"
                "Chương 2: Kiểm thử dị giới\n\n"
                "Câu này giữ Jarilo-VI đúng chuẩn nhưng bị lọt Luofu ngoài ngữ cảnh? Không, Luofu là proper noun được duyệt, còn with và bar thì bị bắt!\n\n"
                "Dòng cuối kết thúc với jarilo-vi viết thường sai hoa thường.\n",
                encoding="utf-8",
                newline="\n",
            )
            (nd / "NEGATIVE_KEEP.jsonl").write_text(
                json.dumps({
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
                }) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            mg_doc = cm.read_json_file(nd / "MASTER_GLOSSARY.json")
            base_term = {
                "senses": [{"sense_id": "S1", "meaning": "test", "usage_type": "proper"}],
                "category": "lore.place", "subcategory": "PLACE", "gender": "unknown", "scope": "global",
                "authority_tier": "batch_derived", "target_lock": "open", "first_use": "C1",
                "occurrences_by_batch": {}, "witness": None, "source_context_short": "test",
                "negative_guards": [], "source_version": "v1", "owner": "JOB2_TERMINOLOGY",
                "provenance": "test", "version": 1, "change_history": [], "remark": "",
            }
            mg_doc["terms"] = [
                dict(base_term, canonical_id="T1", source="仙舟罗浮", source_variants=["仙舟罗浮"], target="Xianzhou Luofu", decision_status="approved"),
                dict(base_term, canonical_id="T2", source="雅利洛-VI", source_variants=["雅利洛-VI"], target="Jarilo-VI", decision_status="approved"),
                dict(base_term, canonical_id="T3", source="希望有羽毛", source_variants=["希望有羽毛"], target="Hope Is the Thing With Feathers", decision_status="approved"),
                dict(base_term, canonical_id="T4", source="酒吧", source_variants=["酒吧"], target="bar", decision_status="approved"),
                dict(base_term, canonical_id="T5", source="待定", source_variants=["待定"], target="PendingTerm", decision_status="pending"),
                dict(base_term, canonical_id="T6", source="废弃", source_variants=["废弃"], target="DeprecatedTerm", decision_status="deprecated"),
            ]
            # Compare BEFORE (empty MASTER) vs AFTER (populated MASTER)
            mg_empty = dict(mg_doc, terms=[])
            _write_json(nd / "MASTER_GLOSSARY.json", mg_empty)
            out_before = bd / "staging" / "rad_before.jsonl"
            _radar._dispatch(["--workspace", str(ws), "scan", "--novel", "SYNTH_RAD_MG", "--batch", bid, "--out", str(out_before)])
            toks_before = [it["token"] for ln in out_before.read_text(encoding="utf-8").splitlines() if ln.strip() for r in [json.loads(ln)] if r.get("kind") == "strays" for it in r["detail"]["stray_tokens"]]

            _write_json(nd / "MASTER_GLOSSARY.json", mg_doc)
            out_after = bd / "staging" / "rad_after.jsonl"
            _radar._dispatch(["--workspace", str(ws), "scan", "--novel", "SYNTH_RAD_MG", "--batch", bid, "--out", str(out_after)])
            toks_after = [it["token"] for ln in out_after.read_text(encoding="utf-8").splitlines() if ln.strip() for r in [json.loads(ln)] if r.get("kind") == "strays" for it in r["detail"]["stray_tokens"]]

            # Approved targets suppressed cleanly
            self.assertIn("Xianzhou", toks_before)
            self.assertIn("Jarilo", toks_before)
            self.assertEqual(toks_after.count("Luofu"), toks_before.count("Luofu") - 1)
            self.assertEqual(toks_after.count("Xianzhou"), 1)
            self.assertNotIn("Jarilo", toks_after)
            # True positives, case-sensitive errors, non-approved terms, out-of-context common words MUST remain flagged!
            for must_flag in ("luofu", "hello", "bar", "feathers", "with", "PendingTerm", "DeprecatedTerm", "jarilo"):
                self.assertIn(must_flag, toks_after, f"Expected true positive {must_flag!r} to remain flagged: {toks_after}")
            # Protected NEGATIVE_KEEP span MUST remain unflagged!
            self.assertNotIn("ProtectedToken", toks_after)


if __name__ == "__main__":
    unittest.main()
