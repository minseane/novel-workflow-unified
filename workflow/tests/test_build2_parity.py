"""BUILD 2 Parity & Regression Tests (WP3 Adapters, WP4 Utilities/Radar, WP5 Errata, WP6 CLI)."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from workflow.adapters import ADAPTER_IDS, EXTERNAL_ADAPTER_IDS, load_adapter
from workflow.adapters._base import always_inject_cast_gender_block
from workflow.adapters.ainiee import AiNieeAdapter
from workflow.adapters.agent_direct import AgentDirectAdapter
from workflow.adapters.custom import CustomDeclarativeAdapter, validate_custom_adapter_config
from workflow.adapters.galtransl import GalTranslAdapter
from workflow.adapters.generic_csv_md import GenericCsvMdAdapter
from workflow.adapters.linguagacha import LinguaGachaAdapter
from workflow.adapters.tbl import TBLAdapter
from workflow.helpers import _common as cm
from workflow.helpers import batch, integrity

NWU_ROOT = Path(__file__).resolve().parents[2]


def _make_term(
    cid: str,
    source: str,
    target: str,
    *,
    category: str = "entity.character",
    gender: str = "male",
    variants: list[str] | None = None,
    lock: str = "open",
    status: str = "approved",
    negative_guards: list[str] | None = None,
    deprecated_targets: list[dict[str, str]] | None = None,
    first_use: int | str | None = "C001_050_legacy",
) -> dict:
    term = {
        "canonical_id": cid,
        "source": source,
        "source_variants": variants or [],
        "target": target,
        "senses": [{"sense_id": "s1", "meaning": "test term", "usage_type": "proper"}],
        "category": category,
        "subcategory": "",
        "gender": gender,
        "scope": "global",
        "authority_tier": "ceo_locked" if lock == "ceo_lock" else "canon_verified",
        "target_lock": lock,
        "first_use": first_use,
        "occurrences_by_batch": {},
        "witness": None,
        "source_context_short": "",
        "negative_guards": negative_guards or [],
        "source_version": "v1",
        "decision_status": status,
        "owner": "CEO" if lock == "ceo_lock" else "JOB2_TERMINOLOGY",
        "provenance": "unit_test",
        "version": 1,
        "change_history": [],
        "remark": "",
    }
    if deprecated_targets is not None:
        term["deprecated_targets"] = deprecated_targets
    return term


def _copy_isolated_workspace(tmp_root: Path) -> Path:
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


class TestBuild2WP3Adapters(unittest.TestCase):
    def test_all_adapters_shared_validator_ainiee_galtransl_and_cast_priority(self) -> None:
        self.assertEqual(len(EXTERNAL_ADAPTER_IDS), 6)
        self.assertEqual(len(ADAPTER_IDS), 7)
        for aid in ADAPTER_IDS:
            self.assertEqual(load_adapter(aid).adapter_id, aid)
        with self.assertRaises(ValueError):
            load_adapter("nonexistent_tool")

        # R02-11: source_text batch cast priority (shrinks context & picks late-arc characters!)
        big_cast = [
            _make_term(f"C{i:03d}", f"角色{i:03d}", f"Nhân Vật {i}", gender="male" if i % 2 == 0 else "female")
            for i in range(1, 101)
        ]
        cast_md = always_inject_cast_gender_block(big_cast, limit=80, source_text="第900章\n角色096 gặp 角色099。\n")
        self.assertIn("Nhân Vật 96 (角色096): male", cast_md)
        self.assertIn("Nhân Vật 99 (角色099): female", cast_md)
        self.assertNotIn("Nhân Vật 1 (角色001)", cast_md)
        self.assertEqual(len([ln for ln in cast_md.splitlines() if ln.startswith("- ")]), 2)

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            src = tdir / "src.txt"
            src.write_text("第1章 开端\n老魔走入AI高塔，提起短称。\n", encoding="utf-8")
            src_sha = cm.sha256_bytes(src.read_bytes())
            profile = {"novel_id": "SYNTH_AD"}
            t_lock = _make_term(
                "T1",
                "魔尊",
                "Ma Tôn",
                variants=["老魔"],
                lock="ceo_lock",
                negative_guards=["普通魔物"],
                deprecated_targets=[{"stale_target": "Cũ\r\nSai\tTừ", "replacement": "Ma\nTôn\tChuẩn"}],
            )
            t_keep = _make_term("T2", "AI", "AI", category="lore.term", gender="not_applicable")
            t_bc = _make_term("T3", "短称", "Gọi Tắt", category="lore.term", gender="not_applicable", status="branch_c_watchlist")
            mg = {"schema_version": 1, "novel_id": "SYNTH_AD", "updated_at": cm.utc_now_iso(), "terms": [t_lock, t_keep, t_bc]}
            w2d = {"w4_watchlist": [{"term_cn": "短称", "branch": "C", "expected_target": "Gọi Tắt", "ordinary_senses_note": "short"}]}

            # TBL exact 3-file compatibility (no 4th file!)
            tbl_dir = tdir / "tbl"
            TBLAdapter().serialize_delivery(out_dir=tbl_dir, source_clean_path=src, master_glossary=mg, novel_profile=profile, style_text="Dịch tự nhiên.", batch_id="C1_1")
            self.assertEqual(sorted(p.name for p in tbl_dir.iterdir()), ["BATCH_GLOSSARY.json", "SOURCE_CLEAN.txt", "STYLE.yaml"])
            self.assertEqual(TBLAdapter().verify_delivery(delivery_dir=tbl_dir, master_glossary=mg, novel_profile=profile, w2_decisions=w2d, expected_source_sha=src_sha), [])

            # AiNiee NEW-01: only source==target in exclusion_list.json; negative_guards in info & brief
            ai_dir = tdir / "ainiee"
            AiNieeAdapter().serialize_delivery(out_dir=ai_dir, source_clean_path=src, master_glossary=mg, novel_profile=profile, style_text="Dịch tự nhiên.", batch_id="C1_1")
            ex = json.loads((ai_dir / "exclusion_list.json").read_text(encoding="utf-8"))
            self.assertEqual([r["src"] for r in ex], ["AI"])
            self.assertIn("普通魔物", (ai_dir / "TRANSLATOR_BRIEF.md").read_text(encoding="utf-8"))
            self.assertEqual(AiNieeAdapter().verify_delivery(delivery_dir=ai_dir, master_glossary=mg, novel_profile=profile, w2_decisions=w2d, expected_source_sha=src_sha), [])
            # Tamper exclusion_list with negative guard -> fail
            (ai_dir / "exclusion_list.json").write_text(json.dumps([{"src": "普通魔物", "info": "bad"}]), encoding="utf-8")
            self.assertTrue(AiNieeAdapter().verify_delivery(delivery_dir=ai_dir, master_glossary=mg, novel_profile=profile, w2_decisions=w2d))

            # GalTransl NEW-02: CR/LF/TAB sanitized on GPT字典.txt & postDict.txt + warning
            gt_dir = tdir / "galtransl"
            GalTranslAdapter().serialize_delivery(out_dir=gt_dir, source_clean_path=src, master_glossary=mg, novel_profile=profile, style_text="Dịch tự nhiên.", batch_id="C1_1")
            post_raw = (gt_dir / "postDict.txt").read_bytes().decode("utf-8")
            self.assertNotIn("\r", post_raw)
            self.assertIn("Cũ Sai Từ\tMa Tôn Chuẩn", post_raw)
            self.assertIn("global unconditional substring replacement", (gt_dir / "TRANSLATOR_BRIEF.md").read_text(encoding="utf-8").lower())
            self.assertEqual(GalTranslAdapter().verify_delivery(delivery_dir=gt_dir, master_glossary=mg, novel_profile=profile, w2_decisions=w2d, expected_source_sha=src_sha), [])

            # LinguaGacha, GenericCsvMd, AgentDirect
            for ad in (LinguaGachaAdapter(), GenericCsvMdAdapter(), AgentDirectAdapter()):
                od = tdir / ad.adapter_id
                ad.serialize_delivery(out_dir=od, source_clean_path=src, master_glossary=mg, novel_profile=profile, style_text="Dịch tự nhiên.", batch_id="C1_1")
                self.assertEqual(ad.verify_delivery(delivery_dir=od, master_glossary=mg, novel_profile=profile, w2_decisions=w2d, expected_source_sha=src_sha), [], ad.adapter_id)
                self.assertTrue(ad.verify_delivery(delivery_dir=od, master_glossary=mg, novel_profile=profile, expected_source_sha="0" * 64), ad.adapter_id)

            # Custom declarative JSON (0 RCE + alias expansion without variants col)
            cust_cfg = {"format": "json_array", "filename": "my_terms.json", "columns": [{"header": "S", "field": "source"}, {"header": "T", "field": "target"}]}
            cu_dir = tdir / "custom"
            CustomDeclarativeAdapter().serialize_delivery(out_dir=cu_dir, source_clean_path=src, master_glossary=mg, novel_profile=profile, style_text="Dịch tự nhiên.", batch_id="C1_1", adapter_config=cust_cfg)
            self.assertEqual(CustomDeclarativeAdapter().verify_delivery(delivery_dir=cu_dir, master_glossary=mg, novel_profile=profile, w2_decisions=w2d, expected_source_sha=src_sha), [])
            # RCE rejected
            self.assertTrue(any("SECURITY" in e for e in validate_custom_adapter_config({**cust_cfg, "python": "import os"})))
            self.assertTrue(validate_custom_adapter_config({**cust_cfg, "filename": "hook.py"}))

    def test_cli_project_verify_switch_adapter_invalidation_and_intake(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp))
            res_init, _ = batch._dispatch(["--workspace", str(ws), "init-novel", "--novel", "SYNTH_EXT", "--default-w3-adapter", "ainiee"])
            self.assertEqual(res_init["status"], "OK")
            nd = ws / "novels" / "SYNTH_EXT"
            prof_p = nd / "NOVEL_PROFILE.json"
            prof_doc = json.loads(prof_p.read_text(encoding="utf-8"))
            prof_doc["source_authority_state"] = "PINNED_PRIMARY"
            prof_doc["editions"][0]["status"] = "PRIMARY"
            prof_p.write_text(json.dumps(prof_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            mg = json.loads((nd / "MASTER_GLOSSARY.json").read_text(encoding="utf-8"))
            mg["terms"] = [_make_term("T1", "林风", "Lâm Phong", lock="ceo_lock")]
            (nd / "MASTER_GLOSSARY.json").write_text(json.dumps(mg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            res_st, _ = batch._dispatch(["--workspace", str(ws), "start", "--novel", "SYNTH_EXT", "--range", "1-1", "--session", "S1"])
            bid = res_st["batch_id"]
            bd = nd / "batches" / bid
            src = nd / "SOURCE" / "ORIGINAL" / "c1.txt"
            src.write_text("第1章 开端\n\n林风拔出长剑，走向远方山谷。\n", encoding="utf-8", newline="\n")
            batch._dispatch(["--workspace", str(ws), "check-source", "--novel", "SYNTH_EXT", "--batch", bid, "--source", str(src), "--build-map"])
            shutil.copy2(src, bd / "SOURCE_CLEAN.txt")

            d1 = bd / "deliveries" / "del_ainiee"
            proj, _ = integrity._dispatch(["--workspace", str(ws), "project-w2-delivery", "--novel", "SYNTH_EXT", "--batch", bid, "--out-dir", str(d1)])
            self.assertEqual(proj["adapter_id"], "ainiee")
            self.assertIn("UNTESTED", proj["external_gui_status"])

            w2d = bd / "staging" / "w2d.json"
            w2d.write_text(json.dumps({"decisions": []}), encoding="utf-8")
            rcp1 = bd / "deliveries" / "rcp_ainiee.json"
            rcp1.write_text(json.dumps({
                "novel_id": "SYNTH_EXT",
                "edition_id": res_st["edition_id"],
                "batch_id": bid,
                "delivery_id": "del_ainiee",
                "lineage_proven": True,
                "master_sha256": cm.sha256_file(nd / "MASTER_GLOSSARY.json"),
            }), encoding="utf-8")
            ver1, _ = integrity._dispatch([
                "--workspace", str(ws), "verify-w2-delivery",
                "--novel", "SYNTH_EXT", "--batch", bid,
                "--out-dir", str(d1), "--delivery-receipt", str(rcp1), "--w2-decisions", str(w2d),
            ])
            self.assertEqual(ver1["status"], "PASS")
            self.assertEqual(ver1["adapter_id"], "ainiee")

            # Switch adapter ainiee -> galtransl invalidates old delivery & bumps w3_lane_generation!
            sw, _ = batch._dispatch([
                "--workspace", str(ws), "switch-w3-lane",
                "--novel", "SYNTH_EXT", "--batch", bid,
                "--lane", "external_adapter", "--adapter", "galtransl", "--session", "S1",
            ])
            self.assertEqual(sw["w3_lane_generation"], 2)
            self.assertTrue(sw["delivery_invalidated"])

            raw0_cand = bd / "staging" / "raw0_in.txt"
            raw0_cand.write_text("Chương 1: Khởi đầu\n\nLâm Phong rút thanh trường kiếm, bước về phía thung lũng xa xăm.\n", encoding="utf-8", newline="\n")
            with self.assertRaises(cm.NWUError) as ctx:
                integrity._dispatch([
                    "--workspace", str(ws), "intake-raw0",
                    "--novel", "SYNTH_EXT", "--batch", bid,
                    "--raw0", str(raw0_cand), "--delivery-id", "del_ainiee",
                ])
            self.assertEqual(ctx.exception.code, "W3_ADAPTER_RECEIPT_MISMATCH")

            # Project & verify galtransl -> intake-raw0 succeeds cleanly with external_adapter origin
            d2 = bd / "deliveries" / "del_gal"
            integrity._dispatch(["--workspace", str(ws), "project-w2-delivery", "--novel", "SYNTH_EXT", "--batch", bid, "--out-dir", str(d2)])
            rcp2 = bd / "deliveries" / "rcp_gal.json"
            rcp2.write_text(json.dumps({
                "novel_id": "SYNTH_EXT",
                "edition_id": res_st["edition_id"],
                "batch_id": bid,
                "delivery_id": "del_gal",
                "lineage_proven": True,
                "master_sha256": cm.sha256_file(nd / "MASTER_GLOSSARY.json"),
            }), encoding="utf-8")
            integrity._dispatch([
                "--workspace", str(ws), "verify-w2-delivery",
                "--novel", "SYNTH_EXT", "--batch", bid,
                "--out-dir", str(d2), "--delivery-receipt", str(rcp2), "--w2-decisions", str(w2d),
            ])
            intake, _ = integrity._dispatch([
                "--workspace", str(ws), "intake-raw0",
                "--novel", "SYNTH_EXT", "--batch", bid,
                "--raw0", str(raw0_cand), "--delivery-id", "del_gal",
            ])
            self.assertEqual(intake["status"], "PASS")
            bs_after = json.loads((bd / "BATCH_STATE.json").read_text(encoding="utf-8"))
            self.assertEqual(bs_after["raw0_origin"], "external_adapter")
            self.assertEqual(bs_after["w3_adapter"], "galtransl")


class TestBuild2WP4UtilitiesAndParity(unittest.TestCase):
    """Fast isolated coverage of WP4 utilities, Light QA, radar parity, hybrid /wiki, & offline update reminder."""

    def _setup_pinned_novel(self, ws: Path, novel_id: str = "SYNTH_WP4") -> Path:
        res_init, _ = batch._dispatch(["--workspace", str(ws), "init-novel", "--novel", novel_id])
        self.assertEqual(res_init["status"], "OK")
        nd = ws / "novels" / novel_id
        prof_p = nd / "NOVEL_PROFILE.json"
        prof = json.loads(prof_p.read_text(encoding="utf-8"))
        prof["source_authority_state"] = "PINNED_PRIMARY"
        prof["editions"][0]["status"] = "PRIMARY"
        prof_p.write_text(json.dumps(prof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return nd

    def test_chinese_numeral_shorthand_and_radar_parity(self) -> None:
        from workflow.helpers import radar

        # Heading mode (default colloquial_shorthand=False) preserves strict reading
        self.assertEqual(cm.chinese_numeral_to_int("三百五"), 305)
        self.assertEqual(cm.chinese_numeral_to_int("三百零五"), 305)
        # Prose mode (colloquial_shorthand=True) decodes Chinese colloquial shorthand
        self.assertEqual(cm.chinese_numeral_to_int("三百五", colloquial_shorthand=True), 350)
        self.assertEqual(cm.chinese_numeral_to_int("两千五", colloquial_shorthand=True), 2500)
        self.assertEqual(cm.chinese_numeral_to_int("一万五", colloquial_shorthand=True), 15000)
        self.assertEqual(cm.chinese_numeral_to_int("一万二千五", colloquial_shorthand=True), 12500)
        self.assertEqual(cm.chinese_numeral_to_int("三百零五", colloquial_shorthand=True), 305)

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp))
            nd = self._setup_pinned_novel(ws, "SYNTH_RAD")
            res_st, _ = batch._dispatch(["--workspace", str(ws), "start", "--novel", "SYNTH_RAD", "--range", "1-1", "--session", "S1"])
            bid = res_st["batch_id"]
            bd = nd / "batches" / bid
            dup_para = "Đây là một đoạn văn khá dài lặp lại y hệt nhau để kiểm tra tính năng phát hiện đoạn trùng lặp trong bản dịch."
            src_txt = (
                "第1章 测试\n\n"
                "他拿出了三百五块灵石，又买下了三亿金币的宝物。\n\n"
                "前面还有一段正常的文字说明情况。\n"
            )
            rdr_txt = (
                "Chương 1: Thử nghiệm\n\n"
                "Hắn lấy ra 350 khối linh thạch, lại mua bảo vật trị giá 3 tỷ đồng vàng——rồi——tiếp——tục……（ sai khoảng ）và lỗi _ ocr...? °.\n\n"
                f"{dup_para}\n\n"
                f"{dup_para}\n"
            )
            (bd / "SOURCE_CLEAN.txt").write_text(src_txt, encoding="utf-8", newline="\n")
            (bd / "Reader_CURRENT.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")
            rad_out = bd / "staging" / "radar_out.jsonl"
            out_r, _ = radar._dispatch([
                "--workspace", str(ws), "scan",
                "--novel", "SYNTH_RAD", "--batch", bid,
                "--out", str(rad_out),
            ])
            warns = [json.loads(ln) for ln in rad_out.read_text(encoding="utf-8").splitlines() if ln.strip()]
            kinds = {w["kind"] for w in warns}
            # 350 matches 三百五 via colloquial_shorthand=True (no false numeric mismatch for 350!)
            self.assertIn("cjk_magnitude_yi_ty", kinds)
            self.assertIn("em_dash_overuse", kinds)
            self.assertIn("fullwidth_ellipsis", kinds)
            self.assertIn("fullwidth_bracket_spacing", kinds)
            self.assertIn("duplicate_paragraph", kinds)
            self.assertIn("zh_ocr_artifact", kinds)
            for w in warns:
                if w["kind"] in {"cjk_magnitude_yi_ty", "em_dash_overuse", "fullwidth_ellipsis", "fullwidth_bracket_spacing", "duplicate_paragraph", "zh_ocr_artifact"}:
                    self.assertTrue((w.get("detail") or {}).get("advisory"), w)

    def test_clean_source_diff_view_estimate_prefs_adoption_and_glossary_query(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp))
            nd = self._setup_pinned_novel(ws, "SYNTH_UTIL")

            # clean-source dry-run + plan-sha gate + apply
            raw_src = nd / "SOURCE" / "ORIGINAL" / "raw.txt"
            ch_blocks = []
            for i in range(1, 5):
                title = f"第{i}章 二合一" if i == 2 else f"第{i}章 章节{i}"
                body = (
                    f"“求月票！”林风笑着说道，这是第{i}章的正文内容，字数足够长以避免超过百分之三的删除比例限制。"
                    + ("青云宗外山风猎猎，林风收剑入鞘，缓步走过石阶，心中思索着接下来的修炼计划与历练路线。" * 8)
                )
                ch_blocks.append(f"{title}\n\n{body}\n\n求月票\n\n本站独家更新请收藏\n")
            raw_src.write_text("\n".join(ch_blocks), encoding="utf-8", newline="\n")

            dry, _ = batch._dispatch(["--workspace", str(ws), "clean-source", "--novel", "SYNTH_UTIL", "--source", str(raw_src), "--dry-run"])
            self.assertEqual(dry["mode"], "dry_run")
            self.assertIn(2, dry["preserved_two_in_one_chapters"])
            self.assertGreaterEqual(dry["removed_lines"], 8)
            plan_sha = dry["plan_sha256"]

            # Missing --plan-sha blocked
            out_clean = nd / "SOURCE" / "CORRECTED" / "clean.txt"
            with self.assertRaises(cm.NWUError) as ctx:
                batch._dispatch(["--workspace", str(ws), "clean-source", "--novel", "SYNTH_UTIL", "--source", str(raw_src), "--apply", "--out", str(out_clean)])
            self.assertEqual(ctx.exception.code, "CLEAN_APPROVAL_REQUIRED")

            # Apply with matching plan_sha succeeds and preserves dialogue opener “求月票！”
            app, _ = batch._dispatch(["--workspace", str(ws), "clean-source", "--novel", "SYNTH_UTIL", "--source", str(raw_src), "--apply", "--plan-sha", plan_sha, "--out", str(out_clean)])
            self.assertEqual(app["mode"], "apply")
            cleaned_txt = out_clean.read_text(encoding="utf-8")
            self.assertIn("“求月票！”", cleaned_txt)
            self.assertNotIn("本站独家更新请收藏", cleaned_txt)

            # estimate heuristic
            est, _ = batch._dispatch(["--workspace", str(ws), "estimate", "--novel", "SYNTH_UTIL", "--source", str(out_clean)])
            self.assertTrue(est["is_heuristic"])
            self.assertIn("NOT a billing", est["disclaimer"])

            # prefs-get / prefs-set
            p_set, _ = batch._dispatch([
                "--workspace", str(ws), "prefs-set",
                "--default-w3-lane", "external_adapter",
                "--default-w3-adapter", "ainiee",
                "--update-reminder-days", "14",
            ])
            self.assertEqual(p_set["preferences"]["default_w3_adapter"], "ainiee")
            self.assertEqual(p_set["preferences"]["update_reminder_interval_days"], 14)

            # glossary-query --category filter
            mg = json.loads((nd / "MASTER_GLOSSARY.json").read_text(encoding="utf-8"))
            mg["terms"] = [
                _make_term("T1", "林风", "Lâm Phong", category="entity.character"),
                _make_term("T2", "青云宗", "Thanh Vân Tông", category="entity.org"),
            ]
            (nd / "MASTER_GLOSSARY.json").write_text(json.dumps(mg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            gq, _ = batch._dispatch(["--workspace", str(ws), "glossary-query", "--novel", "SYNTH_UTIL", "--category", "entity.org"])
            self.assertEqual(gq["total_matches"], 1)
            self.assertEqual(gq["results"][0]["term"]["source"], "青云宗")

            # scan-adoption-inputs distinguishes draft vs posted vs raw vs skill
            drop = ws / "_adopt_mix"
            drop.mkdir()
            (drop / "raw_zh.txt").write_text("第1章 开端\n\n这是中文原文内容，字数超过一百字以确保检测为原文。" * 10 + "\n第2章 继续\n\n继续剧情。\n", encoding="utf-8")
            (drop / "ban_dich_chua_dang.txt").write_text("Chương 1: Khởi đầu\n\nNội dung tiếng Việt chưa đăng.\n\nChương 2: Tiếp theo\n\nNội dung chương hai.\n", encoding="utf-8")
            (drop / "posted_c1_2.txt").write_text("Chương 1: Khởi đầu\n\nNội dung đã đăng công khai.\n", encoding="utf-8")
            (drop / "my_skill.md").write_text("# Custom translation prompt\n", encoding="utf-8")
            sc, _ = batch._dispatch(["--workspace", str(ws), "scan-adoption-inputs", "--paths", str(drop)])
            by_name = {f["name"]: f["artifact_type"] for f in sc["files"]}
            self.assertEqual(by_name["raw_zh.txt"], "raw_source")
            self.assertEqual(by_name["ban_dich_chua_dang.txt"], "translated_draft_unposted")
            self.assertEqual(by_name["posted_c1_2.txt"], "posted_chapters_candidate")
            self.assertEqual(by_name["my_skill.md"], "skill_or_prompt")
            self.assertIn("ADOPTED_EXTERNAL_POSTED", sc["adoption_policy_note"])

            # diff-view with missing chapter & table preview truncation
            res_st, _ = batch._dispatch(["--workspace", str(ws), "start", "--novel", "SYNTH_UTIL", "--range", "1-2", "--session", "S1"])
            bd = nd / "batches" / res_st["batch_id"]
            (bd / "SOURCE_CLEAN.txt").write_text("第1章 开端\n\n" + "林风" * 80 + "\n", encoding="utf-8", newline="\n")
            (bd / "RAW0.txt").write_text("Chương 1: Khởi đầu\n\n" + "Lâm Phong " * 30 + "\n", encoding="utf-8", newline="\n")
            (bd / "Reader_CURRENT.txt").write_text("Chương 1: Khởi đầu\n\n" + "Lâm Phong bản sửa " * 25 + "\n", encoding="utf-8", newline="\n")
            dv, _ = batch._dispatch(["--workspace", str(ws), "diff-view", "--novel", "SYNTH_UTIL", "--batch", res_st["batch_id"], "--chapters", "1-2", "--layout", "table"])
            self.assertEqual(dv["missing_source_chapters"], [2])
            self.assertEqual(dv["missing_reader_chapters"], [2])
            self.assertTrue(dv["table_preview_truncated_label"])
            self.assertIn("[MISSING]", dv["preview"])
            self.assertIn("… [truncated]", dv["preview"])

    def test_sync_manual_edit_guards_hybrid_wiki_custom_export_and_light_qa(self) -> None:
        from workflow.helpers import export, guarded_patch

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp))
            nd = self._setup_pinned_novel(ws, "SYNTH_QA")
            mg = json.loads((nd / "MASTER_GLOSSARY.json").read_text(encoding="utf-8"))
            t_old = _make_term("T1", "林风", "Lâm Phong")
            t_old["first_use"] = "C001_002_legacy"
            t_old["senses"][0]["meaning"] = "Line1\nPipe|Safe"
            t_int = _make_term("T2", "青云宗", "Thanh Vân Tông")
            t_int["first_use"] = 1
            t_fut = _make_term("T3", "天魔殿", "Thiên Ma Điện")
            t_fut["first_use"] = "C241_360_future"
            t_null = _make_term("T4", "旧词", "Cựu Từ")
            t_null["first_use"] = None
            mg["terms"] = [t_old, t_int, t_fut, t_null]
            (nd / "MASTER_GLOSSARY.json").write_text(json.dumps(mg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            # Seed CHAPTER_MAP with ch 1-2 posted so /wiki cutoff = 2
            res_st, _ = batch._dispatch([
                "--workspace", str(ws), "start",
                "--novel", "SYNTH_QA", "--range", "1-2", "--session", "S1",
                "--qa-mode", "light_mode", "--review-scope", "flagged_only",
            ])
            bid = res_st["batch_id"]
            bd = nd / "batches" / bid
            src_txt = "第1章 开端\n\n林风出场。\n\n第2章 续篇\n\n继续赶路。\n"
            rdr_txt = "Chương 1: Khởi đầu\n\nLâm Phong xuất hiện.\n\nChương 2: Tiếp theo\n\nTiếp tục lên đường.\n"
            (bd / "SOURCE_CLEAN.txt").write_text(src_txt, encoding="utf-8", newline="\n")
            (bd / "BATCH_GLOSSARY.json").write_text(json.dumps({"terms": []}, ensure_ascii=False) + "\n", encoding="utf-8")
            (bd / "STYLE.yaml").write_text("voice: neutral\n", encoding="utf-8")
            (bd / "RAW0.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")
            (bd / "Reader_CURRENT.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")
            raw0_sha = cm.sha256_file(bd / "RAW0.txt")
            style_sha = cm.sha256_file(bd / "STYLE.yaml")
            bs = json.loads((bd / "BATCH_STATE.json").read_text(encoding="utf-8"))
            bs["source_clean_sha"] = cm.sha256_file(bd / "SOURCE_CLEAN.txt")
            bs["batch_glossary_sha"] = cm.sha256_file(bd / "BATCH_GLOSSARY.json")
            bs["master_sha256"] = cm.sha256_file(nd / "MASTER_GLOSSARY.json")
            bs["lineage_proven"] = True
            bs["delivery_id"] = "del_qa_synth"
            bs["style_yaml_sha"] = style_sha
            bs["style_yaml_sha_at_raw0"] = style_sha
            bs["raw0_sha"] = raw0_sha
            bs["reader_current_sha"] = raw0_sha
            bs["w4_watchlist"] = [{"term_cn": "林风", "branch": "B", "expected_target": "Lâm Phong", "ordinary_senses_note": "check"}]
            (bd / "BATCH_STATE.json").write_text(json.dumps(bs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            # 1. Manual edit on Reader_CURRENT.txt -> apply-reader blocked by UNSYNCED_MANUAL_EDIT
            edited_rdr = rdr_txt.replace("Tiếp tục lên đường.", "Tiếp tục bước đi thật nhanh.")
            (bd / "Reader_CURRENT.txt").write_text(edited_rdr, encoding="utf-8", newline="\n")
            pfile = bd / "staging" / "p1.json"
            pfile.write_text(json.dumps({
                "expected_before_sha": cm.sha256_file(bd / "Reader_CURRENT.txt"),
                "coord_mode": "absolute_line",
                "edits": [{"line": 7, "expected_before": "Tiếp tục bước đi thật nhanh.", "replacement": "Tiếp tục lên đường."}],
            }), encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx:
                guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_QA", "--batch", bid, "--patch-file", str(pfile)])
            self.assertEqual(ctx.exception.code, "UNSYNCED_MANUAL_EDIT")

            # resume surfaces unsynced_manual_edit_warning
            res_res, _ = batch._dispatch(["--workspace", str(ws), "resume", "--novel", "SYNTH_QA", "--batch", bid, "--session", "S1"])
            self.assertIn("unsynced_manual_edit_warning", res_res)

            # SELF_BASELINE_FORBIDDEN
            with self.assertRaises(cm.NWUError) as ctx:
                guarded_patch._dispatch(["--workspace", str(ws), "sync-manual-edit", "--novel", "SYNTH_QA", "--batch", bid, "--baseline", str(bd / "Reader_CURRENT.txt")])
            self.assertEqual(ctx.exception.code, "SELF_BASELINE_FORBIDDEN")

            # Valid sync-manual-edit records user_manual_edit provenance & does NOT touch NEGATIVE_KEEP.jsonl
            nk_before = (nd / "NEGATIVE_KEEP.jsonl").read_bytes()
            sy, _ = guarded_patch._dispatch(["--workspace", str(ws), "sync-manual-edit", "--novel", "SYNTH_QA", "--batch", bid])
            self.assertEqual(sy["changed_chapters"], [2])
            self.assertTrue(sy["negative_keep_untouched"])
            self.assertEqual((nd / "NEGATIVE_KEEP.jsonl").read_bytes(), nk_before)

            # Reverting user_manual_edit via apply-reader blocked by E_REVERTS_FIX
            with self.assertRaises(cm.NWUError) as ctx:
                guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_QA", "--batch", bid, "--patch-file", str(pfile)])
            self.assertEqual(ctx.exception.code, "E_REVERTS_FIX")

            # 2. Light QA SPOT_CHECKED: ch1 hits w4_watchlist ("林风") -> must be verified+audited; ch2 clean -> spot_checked
            # Reset reader to RAW0 for clean Light QA + export test
            (bd / "Reader_CURRENT.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")
            bs2 = json.loads((bd / "BATCH_STATE.json").read_text(encoding="utf-8"))
            bs2["reader_current_sha"] = raw0_sha
            (bd / "BATCH_STATE.json").write_text(json.dumps(bs2, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            now = cm.utc_now_iso()
            def _lrec(op_id: str, ch_id: int | None, state: str, action: str, act_st: str, rmode: str = "INDEPENDENT", verdict: str = "PASS") -> dict:
                return {
                    "operation_id": op_id,
                    "pass_id": "P1",
                    "chapter_id": ch_id,
                    "state": state,
                    "input_sha256": raw0_sha,
                    "coord_mode": "absolute_line",
                    "action": action,
                    "family_id": None,
                    "finding_id": None,
                    "root_issue_id": None,
                    "candidate_key": None,
                    "owner_job": "JOB3_REVIEW_ONLY",
                    "consumer": "check-a51",
                    "action_status": act_st,
                    "review_mode": rmode,
                    "verdict": verdict,
                    "review_package_sha256": None,
                    "reader_readback_sha": raw0_sha,
                    "blocking_level": "NONE",
                    "fix_loop_count": 0,
                    "scope_expansion_reason": None,
                    "evidence_ref": None,
                    "readback_sha": None,
                    "session_id": "S2",
                    "timestamp": now,
                }
            ledger_recs = [
                _lrec("OP_RAD_1", 1, "radar_done", "NO_PROMOTION", "no_promotion", rmode="N/A", verdict="N/A"),
                _lrec("OP_RAD_2", 2, "radar_done", "NO_PROMOTION", "no_promotion", rmode="N/A", verdict="N/A"),
                _lrec("OP_SEM_1", 1, "semantic_reviewed", "NO_PROMOTION", "no_promotion", rmode="INDEPENDENT", verdict="PASS"),
                _lrec("OP_SUM_1", None, "summary", "SUMMARY", "summary_recorded", rmode="N/A", verdict="N/A"),
            ]
            (bd / "QA_LEDGER.jsonl").write_text("\n".join(json.dumps(r) for r in ledger_recs) + "\n", encoding="utf-8")

            # Mark ch1 spot_checked -> fails watchlist check!
            batch._dispatch(["--workspace", str(ws), "mark-reviewed", "--novel", "SYNTH_QA", "--batch", bid, "--chapters", "1-2", "--input-sha", raw0_sha, "--spot-checked"])
            with self.assertRaises(cm.NWUError) as ctx:
                integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_QA", "--batch", bid])
            self.assertEqual(ctx.exception.code, "A51_GATE_BLOCKED")
            self.assertTrue(any("A51_LIGHT_QA_" in v for v in ctx.exception.details["violations"]))

            # Mark ch1 verified+audited, ch2 spot_checked -> PASS with SPOT_CHECKED!
            batch._dispatch(["--workspace", str(ws), "mark-reviewed", "--novel", "SYNTH_QA", "--batch", bid, "--chapters", "1", "--input-sha", raw0_sha, "--audited"])
            a51, _ = integrity._dispatch(["--workspace", str(ws), "check-a51", "--novel", "SYNTH_QA", "--batch", bid])
            self.assertEqual(a51["verification_level"], "SPOT_CHECKED")
            self.assertEqual(a51["audited_chapters"], [1])

            # 3. Declarative custom export template: silent fallback blocked, attribute format blocked, every_n_chapters works
            exp_out = bd / "exports" / "custom_test"
            with self.assertRaises(cm.NWUError) as ctx:
                export._dispatch(["--workspace", str(ws), "w5-export", "--novel", "SYNTH_QA", "--batch", bid, "--hako-range", "1-2", "--out-dir", str(exp_out), "--publish-format", "custom"])
            self.assertEqual(ctx.exception.code, "CUSTOM_TEMPLATE_REQUIRED")

            bad_tpl = nd / "staging" / "bad_tpl.json"
            bad_tpl.write_text(json.dumps({"chapter_header_template": "{chapter.__class__}", "split_mode": "single_file"}), encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx:
                export._dispatch(["--workspace", str(ws), "w5-export", "--novel", "SYNTH_QA", "--batch", bid, "--hako-range", "1-2", "--out-dir", str(exp_out), "--publish-format", "custom", "--custom-template", str(bad_tpl)])
            self.assertEqual(ctx.exception.code, "INVALID_TEMPLATE_FIELD")

            good_tpl = nd / "staging" / "good_tpl.json"
            good_tpl.write_text(json.dumps({"chapter_header_template": "=== C{chapter}: {title} ===", "split_mode": "every_n_chapters", "split_chapters": 1, "file_extension": ".txt"}), encoding="utf-8")
            exp_res, _ = export._dispatch(["--workspace", str(ws), "w5-export", "--novel", "SYNTH_QA", "--batch", bid, "--hako-range", "1-2", "--out-dir", str(exp_out), "--publish-format", "custom", "--custom-template", str(good_tpl)])
            self.assertEqual(exp_res["verification_level"], "SPOT_CHECKED")
            self.assertGreaterEqual(len(list(exp_out.glob("*"))), 2)

            # 4. Hybrid /wiki (glossary-export) with Q3 rules
            wiki1, _ = export._dispatch(["--workspace", str(ws), "glossary-export", "--novel", "SYNTH_QA", "--up-to-chapter", "2", "--omit-summaries"])
            self.assertEqual(wiki1["exported_terms"], 2)  # T1 (C001_002 end<=2) + T2 (int 1<=2)
            self.assertEqual(wiki1["excluded_future_terms"], 1)  # T3 (C241_360)
            self.assertEqual(wiki1["legacy_missing_first_use"], 1)  # T4 (null)
            self.assertNotIn("Ghi chú", wiki1["content"])

            wiki2, _ = export._dispatch(["--workspace", str(ws), "glossary-export", "--novel", "SYNTH_QA", "--up-to-chapter", "2", "--include-legacy-unnumbered"])
            self.assertEqual(wiki2["exported_terms"], 2)
            self.assertEqual(wiki2["excluded_future_terms"], 1)
            self.assertIn("Cựu Từ", wiki2["content"])
            self.assertNotIn("Thiên Ma Điện", wiki2["content"])
            self.assertIn("Pipe\\|Safe", wiki2["content"])
            self.assertNotIn("Line1\nPipe", wiki2["content"])

    def test_offline_update_reminder_lifecycle_and_zero_network(self) -> None:
        import concurrent.futures
        import socket
        import urllib.request
        from unittest import mock

        def _forbid_net(*_a: object, **_kw: object) -> None:
            raise AssertionError("Offline update reminder must NEVER make network calls!")

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp))
            with mock.patch.object(socket, "create_connection", _forbid_net), mock.patch.object(urllib.request, "urlopen", _forbid_net):
                # First run via /new (init-novel) seeds date and does NOT remind
                nd = self._setup_pinned_novel(ws, "SYNTH_REM")
                prefs = cm.load_user_preferences(ws)
                self.assertIsNotNone(prefs["last_update_reminder_at"])

                # Explicitly test seed on clean prefs
                (ws / "user_config" / "USER_PREFERENCES.json").unlink()
                r0, _ = batch._dispatch(["--workspace", str(ws), "check-update-reminder", "--today", "2026-01-01"])
                self.assertFalse(r0["should_remind"])
                self.assertEqual(r0["reason"], "seeded_first_run")
                self.assertEqual(r0["network_calls"], 0)

                # < 21 days -> False
                r1, _ = batch._dispatch(["--workspace", str(ws), "check-update-reminder", "--today", "2026-01-21"])
                self.assertFalse(r1["should_remind"])
                self.assertEqual(r1["reason"], "interval_not_elapsed")

                # Active batch in workspace suppresses reminder even when >= 21 days
                st, _ = batch._dispatch(["--workspace", str(ws), "start", "--novel", "SYNTH_REM", "--range", "1-1", "--session", "S1"])
                # Note: start fired with real wall-clock date; re-pin to 2026-01-01 to verify active batch suppression deterministically
                batch._dispatch(["--workspace", str(ws), "prefs-set", "--mark-update-checked", "--today", "2026-01-01"])
                r_busy, _ = batch._dispatch(["--workspace", str(ws), "check-update-reminder", "--today", "2026-02-01"])
                self.assertFalse(r_busy["should_remind"])
                self.assertEqual(r_busy["reason"], "active_batch_in_progress")
                batch._dispatch(["--workspace", str(ws), "close", "--novel", "SYNTH_REM", "--batch", st["batch_id"], "--session", "S1", "--force-abandon"])

                # >= 21 days with 0 active batches -> concurrent race yields EXACTLY ONE winner!
                with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                    futs = [pool.submit(cm.check_offline_update_reminder, ws, today_iso="2026-02-01") for _ in range(4)]
                    results = [f.result() for f in futs]
                winners = [x for x in results if x.get("should_remind")]
                self.assertEqual(len(winners), 1, results)
                self.assertIn("31 ngày", winners[0]["message"])

                # Second call same day -> False
                r_dup, _ = batch._dispatch(["--workspace", str(ws), "check-update-reminder", "--today", "2026-02-01"])
                self.assertFalse(r_dup["should_remind"])

                # Disabled -> False even after 60 days
                batch._dispatch(["--workspace", str(ws), "prefs-set", "--update-reminder", "off"])
                r_off, _ = batch._dispatch(["--workspace", str(ws), "check-update-reminder", "--today", "2026-05-01"])
                self.assertFalse(r_off["should_remind"])
                self.assertEqual(r_off["reason"], "disabled")

                # Re-enable + /upgrade mark-update-checked resets cycle
                batch._dispatch(["--workspace", str(ws), "prefs-set", "--update-reminder", "on", "--mark-update-checked", "--today", "2026-05-01"])
                r_rst, _ = batch._dispatch(["--workspace", str(ws), "check-update-reminder", "--today", "2026-05-15"])
                self.assertFalse(r_rst["should_remind"])
                self.assertEqual(r_rst["reason"], "interval_not_elapsed")


class TestBuild2WP5SurgicalPostedErrata(unittest.TestCase):
    """Coverage of WP5 2-scope POSTED errata: auto-backup, WAL atomic CHAPTER_MAP, --publish-only, --chapters, sweep-posted."""

    def test_scope1_surgical_errata_and_scope2_readonly_sweep_posted(self) -> None:
        from workflow.helpers import export, guarded_patch, radar

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp))
            batch._dispatch(["--workspace", str(ws), "init-novel", "--novel", "SYNTH_ERR"])
            nd = ws / "novels" / "SYNTH_ERR"
            prof_p = nd / "NOVEL_PROFILE.json"
            prof = json.loads(prof_p.read_text(encoding="utf-8"))
            prof["source_authority_state"] = "PINNED_PRIMARY"
            prof["editions"][0]["status"] = "PRIMARY"
            prof_p.write_text(json.dumps(prof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            st, _ = batch._dispatch(["--workspace", str(ws), "start", "--novel", "SYNTH_ERR", "--range", "1-3", "--session", "S1"])
            bid = st["batch_id"]
            bd = nd / "batches" / bid
            src_txt = "第1章 一\n\n原文一。\n\n第2章 二\n\n原文二。\n\n第3章 三\n\n原文三。\n"
            rdr_txt = "Chương 1: Một\n\nLỗi cũ cần sửa ở chương một.\n\nChương 2: Hai\n\nNội dung sạch chương hai.\n\nChương 3: Ba\n\nLỗi cũ cần sửa ở chương ba.\n"
            (bd / "SOURCE_CLEAN.txt").write_text(src_txt, encoding="utf-8", newline="\n")
            (bd / "BATCH_GLOSSARY.json").write_text(json.dumps({"terms": []}) + "\n", encoding="utf-8")
            (bd / "STYLE.yaml").write_text("voice: neutral\n", encoding="utf-8")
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
                "delivery_id": "del_err",
                "style_yaml_sha": style_sha,
                "style_yaml_sha_at_raw0": style_sha,
                "raw0_sha": raw0_sha,
                "reader_current_sha": raw0_sha,
                "stage": "W5",
                "current_gate": "W5_READY",
            })
            bs["lifecycle_flags"]["release_ready"] = True
            bs["lifecycle_flags"]["semantic_verified"] = True
            (bd / "BATCH_STATE.json").write_text(json.dumps(bs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            now = cm.utc_now_iso()
            def _lr(op_id: str, ch_id: int | None, st_n: str, act: str = "NO_PROMOTION", ast: str = "no_promotion", rmode: str = "N/A", verd: str = "N/A", rsha: str | None = None) -> dict:
                return {
                    "operation_id": op_id, "pass_id": "P1", "chapter_id": ch_id, "state": st_n,
                    "input_sha256": raw0_sha, "coord_mode": "absolute_line", "action": act,
                    "family_id": None, "finding_id": None, "root_issue_id": None, "candidate_key": None,
                    "owner_job": "JOB3_REVIEW_ONLY", "consumer": "check-a51", "action_status": ast,
                    "review_mode": rmode, "verdict": verd, "review_package_sha256": None,
                    "reader_readback_sha": rsha or raw0_sha, "blocking_level": "NONE", "fix_loop_count": 0,
                    "scope_expansion_reason": None, "evidence_ref": None, "readback_sha": rsha, "session_id": "S2", "timestamp": now,
                }
            recs = [
                _lr("R1", 1, "radar_done"), _lr("R2", 2, "radar_done"), _lr("R3", 3, "radar_done"),
                _lr("S1", 1, "semantic_reviewed", rmode="INDEPENDENT", verd="PASS"),
                _lr("S2", 2, "semantic_reviewed", rmode="INDEPENDENT", verd="PASS"),
                _lr("S3", 3, "semantic_reviewed", rmode="INDEPENDENT", verd="PASS"),
                _lr("SM", None, "summary", act="SUMMARY", ast="summary_recorded"),
            ]
            (bd / "QA_LEDGER.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")
            batch._dispatch(["--workspace", str(ws), "mark-reviewed", "--novel", "SYNTH_ERR", "--batch", bid, "--chapters", "1-3", "--input-sha", raw0_sha])

            # Mark ch 1 and 3 POSTED using discrete --chapters
            mp, _ = batch._dispatch(["--workspace", str(ws), "mark-posted", "--novel", "SYNTH_ERR", "--batch", bid, "--chapters", "1,3", "--reader", str(bd / "Reader_CURRENT.txt")])
            self.assertEqual(mp["status"], "OK")

            # Scope 2: read-only sweep-posted finds both ch 1 & 3 without modifying file SHA or mtime!
            pat_f = nd / "staging" / "pat_err.json"
            pat_f.write_text(json.dumps({"family_id": "ERR_OLD", "patterns": [{"pattern_id": "P1", "pattern": "Lỗi cũ"}]}), encoding="utf-8")
            rdr_sha_before = cm.sha256_file(bd / "Reader_CURRENT.txt")
            sp_res, _ = radar._dispatch(["--workspace", str(ws), "sweep-posted", "--novel", "SYNTH_ERR", "--pattern-file", str(pat_f)])
            self.assertTrue(sp_res["read_only"])
            self.assertEqual(sp_res["total_hits"], 2)
            self.assertEqual([h["chapter_id"] for h in sp_res["hits"]], [1, 3])
            self.assertEqual(cm.sha256_file(bd / "Reader_CURRENT.txt"), rdr_sha_before)
            # --posted-history alias on sweep-family also works read-only
            sp_alias, _ = radar._dispatch(["--workspace", str(ws), "sweep-family", "--novel", "SYNTH_ERR", "--pattern-file", str(pat_f), "--posted-history", "--chapters", "3"])
            self.assertEqual(sp_alias["total_hits"], 1)
            self.assertEqual(sp_alias["hits"][0]["chapter_id"], 3)

            # Tier-2 Astra P0: sweep-posted --out exclusive-create never overwrites an existing file
            ex_out = nd / "staging" / "sweep_posted_once.jsonl"
            sp_w, _ = radar._dispatch(["--workspace", str(ws), "sweep-posted", "--novel", "SYNTH_ERR", "--pattern-file", str(pat_f), "--out", str(ex_out)])
            self.assertEqual(sp_w["total_hits"], 2)
            self.assertTrue(ex_out.is_file())
            with self.assertRaises(cm.NWUError) as ctx_ex:
                radar._dispatch(["--workspace", str(ws), "sweep-posted", "--novel", "SYNTH_ERR", "--pattern-file", str(pat_f), "--out", str(ex_out)])
            self.assertEqual(ctx_ex.exception.code, "OUTPUT_ALREADY_EXISTS")

            # Tier-2 Astra P0: /wiki blocks Windows case-insensitive Batches/ path
            with self.assertRaises(cm.NWUError) as ctx_wk:
                export._dispatch(["--workspace", str(ws), "glossary-export", "--novel", "SYNTH_ERR", "--out", str(nd / "Batches" / bid / "Reader_CURRENT.txt")])
            self.assertEqual(ctx_wk.exception.code, "FORBIDDEN_OUTPUT_PATH")

            # Scope 1: apply-reader --ceo-override-posted --reason "..." auto-backs up & updates CHAPTER_MAP.csv atomically via WAL!
            pf = bd / "staging" / "err_patch.json"
            pf.write_text(json.dumps({
                "expected_before_sha": rdr_sha_before,
                "coord_mode": "absolute_line",
                "edits": [
                    {"line": 3, "expected_before": "Lỗi cũ cần sửa ở chương một.", "replacement": "Bản đã vá ở chương một."},
                    {"line": 11, "expected_before": "Lỗi cũ cần sửa ở chương ba.", "replacement": "Bản đã vá ở chương ba."},
                ],
            }), encoding="utf-8")
            ap, _ = guarded_patch._dispatch([
                "--workspace", str(ws), "apply-reader",
                "--novel", "SYNTH_ERR", "--batch", bid, "--patch-file", str(pf),
                "--ceo-override-posted", "--reason", "Fix confirmed typo in C1 & C3",
            ])
            self.assertEqual(ap["updated_posted_chapters"], [1, 3])
            bak_p = nd / ap["posted_backup_relpath"]
            self.assertTrue(bak_p.is_file())
            self.assertEqual(cm.sha256_file(bak_p), rdr_sha_before)

            # Record FIX in ledger + refresh mark-reviewed + export --chapters 1,3 --publish-only!
            after_sha = ap["after_sha"]
            recs.append(_lr("FX1", 1, "verified", act="FIX", ast="applied_verified", rmode="INDEPENDENT", verd="PASS", rsha=after_sha))
            recs.append(_lr("FX3", 3, "verified", act="FIX", ast="applied_verified", rmode="INDEPENDENT", verd="PASS", rsha=after_sha))
            (bd / "QA_LEDGER.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")
            batch._dispatch(["--workspace", str(ws), "mark-reviewed", "--novel", "SYNTH_ERR", "--batch", bid, "--chapters", "1,3", "--input-sha", raw0_sha])

            exp_dir = bd / "exports" / "errata_c1_3"
            exp_res, _ = export._dispatch([
                "--workspace", str(ws), "w5-export",
                "--novel", "SYNTH_ERR", "--batch", bid,
                "--chapters", "1,3", "--publish-only",
                "--out-dir", str(exp_dir),
                "--ceo-override-posted", "--reason", "Publish errata C1 & C3",
            ])
            self.assertTrue(exp_res["publish_only"])
            self.assertTrue(exp_res["full_reader_omitted"])
            self.assertIsNone(exp_res["full_reader_path"])
            self.assertEqual(exp_res["hako_chapters"], [1, 3])
            self.assertFalse(any("FULL_Reader" in p.name for p in exp_dir.iterdir()))
            rcpt = json.loads(Path(exp_res["receipt_path"]).read_text(encoding="utf-8"))
            self.assertEqual(rcpt["reader_current_sha"], after_sha)
            self.assertEqual(rcpt["source_reader_relpath"], f"batches/{bid}/Reader_CURRENT.txt")


class TestBuild2WP6LauncherDocsAndPackaging(unittest.TestCase):
    """Coverage of WP6: thin nwu.py launcher, site-packages rejection, preset-list fail-closed, CLAUDE.md, and Quick Start PDF."""

    def test_nwu_launcher_version_help_and_site_packages_guard(self) -> None:
        import subprocess
        import sys
        import tomllib

        nwu_py = NWU_ROOT / "nwu.py"
        self.assertTrue(nwu_py.is_file())
        expected_ver = tomllib.loads((NWU_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        p_ver = subprocess.run([sys.executable, "-B", str(nwu_py), "--version"], capture_output=True, text=True)
        self.assertEqual(p_ver.returncode, 0, p_ver.stderr)
        self.assertEqual(p_ver.stdout.strip(), f"nwu {expected_ver}")

        p_help = subprocess.run([sys.executable, "-B", str(nwu_py), "--help"], capture_output=True, text=True)
        self.assertEqual(p_help.returncode, 0, p_help.stderr)
        self.assertIn(f"NWU v{expected_ver}", p_help.stdout)

        p_pl = subprocess.run(
            [sys.executable, "-B", str(nwu_py), "batch", "preset-list", "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p_pl.returncode, 0, p_pl.stderr)
        pl_doc = json.loads(p_pl.stdout)
        self.assertEqual(pl_doc["status"], "OK")
        self.assertGreaterEqual(pl_doc["count"], 10)

        p_diag = subprocess.run(
            [sys.executable, "-B", str(nwu_py), "diagnose", "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p_diag.returncode, 0, p_diag.stderr)
        diag_doc = json.loads(p_diag.stdout)
        self.assertTrue(diag_doc["read_only"])
        self.assertEqual(diag_doc["operation"], "nwu.diagnose")
        self.assertIn(diag_doc["status"], {"OK", "WARN"})
        self.assertTrue(diag_doc["workspace_valid"])
        self.assertEqual(set(diag_doc["helper_imports"].keys()), {"batch", "integrity", "patch", "export", "radar"})
        self.assertTrue(all(v == "ok" for v in diag_doc["helper_imports"].values()))

        # Reject site-packages / dist-packages workspaces in BOTH nwu.py AND direct helper call
        with tempfile.TemporaryDirectory() as tmp:
            fake_sp = Path(tmp) / "site-packages" / "nwu_fake"
            fake_sp.mkdir(parents=True, exist_ok=True)
            (fake_sp / "WORKSPACE.json").write_text('{"schema_version": 1, "workspace_id": "FAKE"}\n', encoding="utf-8")

            p_bad = subprocess.run(
                [sys.executable, "-B", str(nwu_py), "batch", "preset-list", "--workspace", str(fake_sp), "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_bad.returncode, 2)
            self.assertIn("SITE_PACKAGES_WORKSPACE_FORBIDDEN", p_bad.stderr)

            with self.assertRaises(cm.NWUError) as ctx_sp:
                batch._dispatch(["--workspace", str(fake_sp), "preset-list", "--json"])
            self.assertEqual(ctx_sp.exception.exit_code, 2)
            self.assertEqual(ctx_sp.exception.code, "SITE_PACKAGES_WORKSPACE_FORBIDDEN")

    def test_preset_list_fail_closed_missing_or_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp))
            genres_dir = ws / "presets" / "genres"
            shutil.rmtree(genres_dir)
            with self.assertRaises(cm.NWUError) as ctx_miss:
                batch._dispatch(["--workspace", str(ws), "preset-list", "--json"])
            self.assertEqual(ctx_miss.exception.exit_code, 2)
            self.assertEqual(ctx_miss.exception.code, "MISSING_PRESETS_DIR")

            genres_dir.mkdir(parents=True, exist_ok=True)
            with self.assertRaises(cm.NWUError) as ctx_empty:
                batch._dispatch(["--workspace", str(ws), "preset-list", "--json"])
            self.assertEqual(ctx_empty.exception.exit_code, 2)
            self.assertEqual(ctx_empty.exception.code, "EMPTY_PRESETS_DIR")

    def test_quick_start_pdf_claude_bridge_and_wheel_packaging(self) -> None:
        import tomllib

        pdf_p = NWU_ROOT / "docs" / "QUICK_START_VI.pdf"
        self.assertTrue(pdf_p.is_file(), "docs/QUICK_START_VI.pdf missing")
        pdf_bytes = pdf_p.read_bytes()
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertEqual(len(pdf_bytes), 161456)
        self.assertEqual(cm.sha256_bytes(pdf_bytes), "17511e0e12ac19929f2e2a13785500022188e22b9f11157b2c35a6b632ec76bc")
        self.assertTrue((NWU_ROOT / "workflow" / "COMMUNICATION_PROTOCOL.md").is_file())

        for doc_name in ("README.md", "START_HERE.md"):
            txt = (NWU_ROOT / doc_name).read_text(encoding="utf-8")
            self.assertIn("docs/QUICK_START_VI.pdf", txt, f"{doc_name} missing link to docs/QUICK_START_VI.pdf")

        claude_p = NWU_ROOT / "CLAUDE.md"
        self.assertTrue(claude_p.is_file())
        self.assertLessEqual(len(claude_p.read_text(encoding="utf-8").splitlines()), 20)

        # docs/ intentionally excluded from CORE_TRACKED_ROOTS so PDF guides stay flexibly replaceable
        tracked = cm.collect_tracked_core_files(NWU_ROOT)
        self.assertIn("nwu.py", tracked)
        self.assertIn("CLAUDE.md", tracked)
        self.assertFalse(any(k.startswith("docs/") for k in tracked))

        pyp = tomllib.loads((NWU_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(pyp["project"]["version"], "1.4.0")
        self.assertEqual(pyp["project"]["scripts"]["nwu"], "nwu:main")
        pkg_data = (pyp.get("tool", {}).get("setuptools", {}) or {}).get("package-data", {})
        flat_vals = " ".join(str(v) for v in pkg_data.values())
        self.assertNotIn("WORKSPACE.json", flat_vals)
        self.assertNotIn("QUICK_START", flat_vals)

    def test_tier1_blind_qa_and_e04_regressions(self) -> None:
        from workflow.adapters.ainiee import AiNieeAdapter
        from workflow.adapters.galtransl import GalTranslAdapter
        from workflow.helpers import export as ex
        from workflow.helpers import guarded_patch as gp

        # 1. E04 advisory related compound review candidates on root upsert
        mg_e04 = {
            "terms": [
                {"canonical_id": "T1", "source": "星舰", "target": "Tinh Hạm", "decision_status": "approved"},
                {"canonical_id": "T2", "source": "旗舰星舰", "target": "Kỳ Hạm Vũ Trụ", "decision_status": "approved", "target_lock": "ceo_lock"},
                {"canonical_id": "T3", "source": "轻型星舰", "target": "Khinh Tinh Hạm", "decision_status": "approved"},
            ]
        }
        cands = gp._find_related_compound_review_candidates(
            mg_e04, [{"op": "update", "after": mg_e04["terms"][0]}]
        )
        self.assertEqual([c["compound_source"] for c in cands], ["旗舰星舰"])

        # 2. Export format width > 12 blocked & _md_escape_wiki escapes HTML/Markdown
        with self.assertRaises(cm.NWUError):
            ex._safe_format_export_template("Ch {chapter:99999999d}", {"chapter": 1}, frozenset({"chapter"}), label="test")
        esc = ex._md_escape_wiki("<b>a|b`c</b>\nnext")
        self.assertNotIn("<b>", esc)
        self.assertIn("\\|", esc)
        self.assertIn("\\`", esc)

        # 3. AiNiee rejects non-retention exclusion_list & GalTransl rejects unapproved / ceo_lock postDict
        with tempfile.TemporaryDirectory() as tmp:
            dd = Path(tmp) / "ainiee"
            dd.mkdir()
            (dd / "SOURCE_CLEAN.txt").write_text("第一章\n\n星舰\n", encoding="utf-8")
            (dd / "TRANSLATOR_BRIEF.md").write_text("# Brief\n", encoding="utf-8")
            (dd / "prompt_dictionary.json").write_text(json.dumps([{"src": "星舰", "dst": "Tinh Hạm", "info": "lore"}]), encoding="utf-8")
            (dd / "pre_translation.json").write_text("[]", encoding="utf-8")
            (dd / "post_translation.json").write_text("[]", encoding="utf-8")
            (dd / "exclusion_list.json").write_text(json.dumps([{"src": "BAD_TOKEN", "dst": "", "info": ""}]), encoding="utf-8")
            a_errs = AiNieeAdapter().verify_delivery(delivery_dir=dd, master_glossary=mg_e04, novel_profile={})
            self.assertTrue(any("non-retention" in e for e in a_errs), a_errs)

            gd = Path(tmp) / "gal"
            gd.mkdir()
            (gd / "SOURCE_CLEAN.txt").write_text("第一章\n\n星舰\n", encoding="utf-8")
            (gd / "TRANSLATOR_BRIEF.md").write_text("# Brief\n", encoding="utf-8")
            (gd / "GPT字典.txt").write_text("星舰\tTinh Hạm\tlore\n", encoding="utf-8", newline="\n")
            (gd / "preDict.txt").write_text("", encoding="utf-8", newline="\n")
            (gd / "postDict.txt").write_text("Kỳ Hạm Vũ Trụ\tWrong\n", encoding="utf-8", newline="\n")
            g_errs = GalTranslAdapter().verify_delivery(delivery_dir=gd, master_glossary=mg_e04, novel_profile={})
            self.assertTrue(any("ceo_lock" in e for e in g_errs), g_errs)

        # 4. Adoption negated markers classified as draft, conflicting markers as CONFLICT_REVIEW
        with tempfile.TemporaryDirectory() as tmp:
            p_not = Path(tmp) / "reader_not_posted.txt"
            p_not.write_text("Chương 1: Mở đầu\n\nMột đoạn tiếng Việt rất dài có dấu đầy đủ để kiểm tra.\n\nChương 2: Tiếp\n\nĐoạn thứ hai có dấu tiếng Việt đầy đủ.\n", encoding="utf-8")
            c_not = batch._classify_adoption_file(p_not, p_not.read_bytes())
            self.assertEqual(c_not["artifact_type"], "translated_draft_unposted")

            p_mix = Path(tmp) / "draft_posted_c1_2.txt"
            p_mix.write_text(p_not.read_text(encoding="utf-8"), encoding="utf-8")
            c_mix = batch._classify_adoption_file(p_mix, p_mix.read_bytes())
            self.assertEqual(c_mix["recommended_bucket"], "CONFLICT_REVIEW")

        # 5. Tier-2 Astra regressions: AiNiee post_translation/substring ceo_lock & missing approved term
        with tempfile.TemporaryDirectory() as tmp:
            ad = Path(tmp) / "ainiee_t2"
            ad.mkdir()
            (ad / "SOURCE_CLEAN.txt").write_text("第一章\n\n星舰与旗舰星舰\n", encoding="utf-8", newline="\n")
            (ad / "TRANSLATOR_BRIEF.md").write_text("# Brief\n", encoding="utf-8", newline="\n")
            # Omit approved term 星舰 entirely + post_translation substring corrupting ceo_lock Kỳ Hạm Vũ Trụ
            (ad / "prompt_dictionary.json").write_text(
                json.dumps([{"src": "旗舰星舰", "dst": "Kỳ Hạm Vũ Trụ", "info": "lore"}]), encoding="utf-8"
            )
            (ad / "exclusion_list.json").write_text("[]", encoding="utf-8")
            (ad / "pre_translation.json").write_text("[]", encoding="utf-8")
            (ad / "post_translation.json").write_text(json.dumps([{"src": "Vũ Trụ", "dst": "X"}]), encoding="utf-8")
            a2_errs = AiNieeAdapter().verify_delivery(delivery_dir=ad, master_glossary=mg_e04, novel_profile={})
            self.assertTrue(any("W2_APPROVED_TERM_OMITTED" in e for e in a2_errs), a2_errs)
            self.assertTrue(any("ceo_lock" in e for e in a2_errs), a2_errs)


if __name__ == "__main__":
    unittest.main()
