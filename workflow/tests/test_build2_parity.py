"""BUILD 2 Parity & Regression Tests (WP3 Adapters, WP4 Utilities/Radar, WP5 Errata, WP6 CLI)."""

from __future__ import annotations

import json
import os
import shutil
import stat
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
    def test_live_retention_and_post_conflicts(self):
        import hashlib
        from workflow.adapters.galtransl import _format_warnings
        from workflow.adapters.linguagacha import _literal

        self.assertEqual(_literal("A.B C++-字/🍎[1]\\"), "A\\.B C\\+\\+-字/🍎\\[1\\]\\\\")
        warnings = list(_format_warnings(["A#B\tZ", "A->B#C\tZ", "^^x\tZ"], [],
                                         ["mono\tX", "A    B\tZ", "1^X\tY", r"a\n" + "\tb"]))
        self.assertEqual(len(warnings), 6)
        terms = [dict(source="玉", target="Đá quý", deprecated_targets=[
            dict(source_exact="玉", stale_target=old, replacement="Đá quý", rationale="obsolete")
            for old in ("Ngọc", "Đá cũ")]),
            dict(source="白玉", target="Bạch Ngọc"), dict(source="A.B", target="A.B")]
        for i, term in enumerate(terms):
            term.update(canonical_id=f"T{i}", category="object.weapon", decision_status="approved")
        data = dict(master_glossary={"terms": terms}, novel_profile=dict(
            novel_id="demo", source_language="zh", target_language="vi", effective_config={}))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            src = root / "source.txt"
            src.write_bytes("第1章 石\n玉 A.B".encode())
            for adapter, name in [(AiNieeAdapter(), "ainiee"), (GalTranslAdapter(), "galtransl"),
                                  (LinguaGachaAdapter(), "linguagacha")]:
                folder = root / name
                adapter.serialize_delivery(out_dir=folder, source_clean_path=src, style_text="Crisp.",
                                           batch_id="demo", **data)
                def verify():
                    return adapter.verify_delivery(delivery_dir=folder, expected_source_sha=hashlib.sha256(
                        src.read_bytes()).hexdigest(), w2_decisions={}, **data)
                self.assertEqual(verify(), [])
                if name != "linguagacha":
                    post = folder / ("postDict.txt" if name == "galtransl" else "post_translation.json")
                    self.assertIn("Đá cũ", post.read_text(encoding="utf8"))
                    self.assertNotIn("Ngọc", post.read_text(encoding="utf8"))
                    self.assertIn("Bạch Ngọc", (folder / "TRANSLATOR_BRIEF.md").read_text(encoding="utf8"))
                    original = post.read_bytes()
                    post.write_bytes(("Ngọc\tĐá quý\n" if name == "galtransl" else
                                      json.dumps([dict(src="Ngọc", dst="Đá quý")])).encode())
                    self.assertIn("would mutate", str(verify()))
                    post.write_bytes(original)
                if name != "galtransl":
                    path = folder / ("exclusion_list.json" if name == "ainiee" else "text_preserve.json")
                    key, value = ("markers", "A.B") if name == "ainiee" else ("src", r"A\.B")
                    self.assertEqual(json.loads(path.read_bytes())[0][key], value)
                    for bad in [[], [{"src":"A.B","info":""}], [{key:".*","info":""}]]:
                        path.write_bytes(json.dumps(bad).encode())
                        self.assertTrue(verify())

    def test_all_adapters_shared_validator_ainiee_galtransl_and_cast_priority(self) -> None:
        self.assertEqual(len(EXTERNAL_ADAPTER_IDS), 6)
        self.assertEqual(len(ADAPTER_IDS), 7)
        for aid in ADAPTER_IDS:
            self.assertEqual(load_adapter(aid).adapter_id, aid)
        with self.assertRaises(ValueError):
            load_adapter("nonexistent_tool")

        # R02-11 & W2 CAST: exact batch-present cast, Latin substring guard, branch_c & unknown gender included
        big_cast = [
            _make_term(f"C{i:03d}", f"角色{i:03d}", f"Nhân Vật {i}", gender="male" if i % 2 == 0 else "female")
            for i in range(1, 101)
        ] + [
            _make_term("C101", "Manmon", "Manmon", gender="male"),
            _make_term("C102", "Akmanmon", "Akmanmon", gender="unknown"),
            _make_term("C103", "萧", "Tiêu", gender="male", status="branch_c_watchlist"),
        ]
        cast_md = always_inject_cast_gender_block(
            big_cast,
            source_text="第900章\n角色096 gặp 角色099 cùng Akmanmon và 萧。\n",
        )
        self.assertIn("Nhân Vật 96 (角色096): male", cast_md)
        self.assertIn("Nhân Vật 99 (角色099): female", cast_md)
        self.assertIn("Akmanmon (Akmanmon): unknown", cast_md)
        self.assertIn("Tiêu (萧): male · only for this character", cast_md)
        self.assertNotIn("- Manmon (Manmon)", cast_md)
        self.assertNotIn("Nhân Vật 1 (角色001)", cast_md)
        self.assertEqual(len([ln for ln in cast_md.splitlines() if ln.startswith("- ")]), 4)

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp).resolve()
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
            self.assertEqual([r["markers"] for r in ex], ["AI"])
            self.assertIn("普通魔物", (ai_dir / "TRANSLATOR_BRIEF.md").read_text(encoding="utf-8"))
            self.assertEqual(AiNieeAdapter().verify_delivery(delivery_dir=ai_dir, master_glossary=mg, novel_profile=profile, w2_decisions=w2d, expected_source_sha=src_sha), [])
            # Tamper exclusion_list with negative guard -> fail
            (ai_dir / "exclusion_list.json").write_text(json.dumps([{"markers": "普通魔物", "info": "bad"}]), encoding="utf-8")
            self.assertTrue(AiNieeAdapter().verify_delivery(delivery_dir=ai_dir, master_glossary=mg, novel_profile=profile, w2_decisions=w2d))

            # GalTransl NEW-02: CR/LF/TAB sanitized on GPT字典.txt & postDict.txt + warning
            gt_dir = tdir / "galtransl"
            GalTranslAdapter().serialize_delivery(out_dir=gt_dir, source_clean_path=src, master_glossary=mg, novel_profile=profile, style_text="Dịch tự nhiên.", batch_id="C1_1")
            post_raw = (gt_dir / "postDict.txt").read_bytes().decode("utf-8")
            self.assertNotIn("\r", post_raw)
            self.assertIn("Cũ Sai Từ\tMa Tôn Chuẩn", post_raw)
            self.assertIn("global unconditional substring replacement", (gt_dir / "TRANSLATOR_BRIEF.md").read_text(encoding="utf-8").lower())
            self.assertEqual(GalTranslAdapter().verify_delivery(delivery_dir=gt_dir, master_glossary=mg, novel_profile=profile, w2_decisions=w2d, expected_source_sha=src_sha), [])

            # LinguaGacha & GenericCsvMd (external adapters copying SOURCE_CLEAN.txt)
            for ad in (LinguaGachaAdapter(), GenericCsvMdAdapter()):
                od = tdir / ad.adapter_id
                ad.serialize_delivery(out_dir=od, source_clean_path=src, master_glossary=mg, novel_profile=profile, style_text="Dịch tự nhiên.", batch_id="C1_1")
                self.assertEqual(ad.verify_delivery(delivery_dir=od, master_glossary=mg, novel_profile=profile, w2_decisions=w2d, expected_source_sha=src_sha), [], ad.adapter_id)
                self.assertTrue(ad.verify_delivery(delivery_dir=od, master_glossary=mg, novel_profile=profile, expected_source_sha="0" * 64), ad.adapter_id)

            # AgentDirect: single brief file (no duplicated SOURCE_CLEAN.txt), retains Branch C conditional notes & cast
            ad_dir = tdir / "agent_direct"
            ad_direct = AgentDirectAdapter()
            ad_direct.serialize_delivery(out_dir=ad_dir, source_clean_path=src, master_glossary=mg, novel_profile=profile, style_text="Dịch tự nhiên.", batch_id="C1_1")
            self.assertEqual([p.name for p in ad_dir.iterdir()], ["W3_DIRECT_BRIEF.md"])
            brief_txt = (ad_dir / "W3_DIRECT_BRIEF.md").read_text(encoding="utf-8")
            self.assertNotIn("短称 → Gọi Tắt", brief_txt)
            from workflow.helpers.batch import _window_glossary
            self.assertIn("Gọi Tắt",str(_window_glossary(mg["terms"],[],src.read_text(encoding="utf-8"))[0]))
            self.assertIn("Ma Tôn (老魔): male", brief_txt)
            self.assertEqual(ad_direct.verify_delivery(delivery_dir=ad_dir, master_glossary=mg, novel_profile=profile, w2_decisions=w2d, expected_source_sha=src_sha), [])
            (ad_dir / "W3_DIRECT_BRIEF.md").write_text("", encoding="utf-8")
            self.assertEqual(ad_direct.verify_delivery(delivery_dir=ad_dir, master_glossary=mg, novel_profile=profile), ["W3_DIRECT_BRIEF_MISSING"])

            # Custom declarative JSON (0 RCE + alias expansion without variants col)
            cust_cfg = {"format": "json_array", "filename": "my_terms.json", "columns": [{"header": "S", "field": "source"}, {"header": "T", "field": "target"}]}
            cu_dir = tdir / "custom"
            CustomDeclarativeAdapter().serialize_delivery(out_dir=cu_dir, source_clean_path=src, master_glossary=mg, novel_profile=profile, style_text="Dịch tự nhiên.", batch_id="C1_1", adapter_config=cust_cfg)
            self.assertEqual(CustomDeclarativeAdapter().verify_delivery(delivery_dir=cu_dir, master_glossary=mg, novel_profile=profile, w2_decisions=w2d, expected_source_sha=src_sha), [])
            # RCE rejected
            self.assertTrue(any("SECURITY" in e for e in validate_custom_adapter_config({**cust_cfg, "python": "import os"})))
            self.assertTrue(validate_custom_adapter_config({**cust_cfg, "filename": "hook.py"}))

    def test_custom_default_delivery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp).resolve())
            res_init, _ = batch._dispatch(["--workspace", str(ws), "init-novel", "--novel", "SYNTH_EXT", "--default-w3-adapter", "custom"])
            self.assertEqual(res_init["status"], "OK")
            nd = ws / "novels" / "SYNTH_EXT"
            prof_p = nd / "NOVEL_PROFILE.json"
            prof_doc = json.loads(prof_p.read_text(encoding="utf-8"))
            prof_doc["source_authority_state"] = "PINNED_PRIMARY"
            prof_doc["editions"][0]["status"] = "PRIMARY"
            prof_p.write_text(json.dumps(prof_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            mg = json.loads((nd / "MASTER_GLOSSARY.json").read_text(encoding="utf-8"))
            mg["schema_version"] = 1  # Legacy lock fields
            mg["terms"] = [_make_term("T1", "林风", "Lâm Phong", lock="ceo_lock")]
            (nd / "MASTER_GLOSSARY.json").write_text(json.dumps(mg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            res_st, _ = batch._dispatch(["--workspace", str(ws), "start", "--novel", "SYNTH_EXT", "--range", "1-1"])
            bid = res_st["batch_id"]
            bd = nd / "batches" / bid
            src = nd / "SOURCE" / "ORIGINAL" / "c1.txt"
            src.write_text("第1章 开端\n\n林风拔出长剑，走向远方山谷。\n", encoding="utf-8", newline="\n")
            batch._dispatch(["--workspace", str(ws), "check-source", "--novel", "SYNTH_EXT", "--batch", bid, "--source", str(src), "--build-map"])

            args = ["--novel", nd.name, "--batch", bid]
            cfg = nd / "custom_adapter.json"
            def run(cmd, name, *flags):
                return integrity._dispatch(["--workspace", str(ws), cmd, *args, "--out-dir",
                                            str(bd/"deliveries"/name), *flags])
            with self.assertRaises(cm.NWUError) as err:
                run("project-w2-delivery", "custom1")
            self.assertEqual(err.exception.code, "MISSING_CUSTOM_ADAPTER_CONFIG")
            cfg.write_bytes(b"{}")
            with self.assertRaises(cm.NWUError) as err:
                run("project-w2-delivery", "custom1")
            self.assertEqual(err.exception.code, "INVALID_CUSTOM_ADAPTER_CONFIG")
            override = nd/"override.json"
            override.write_bytes(json.dumps(dict(format="csv", filename="words.csv",
                columns=[dict(header="s",field="source"),dict(header="d",field="target")])).encode())
            run("project-w2-delivery", "custom1", "--adapter-config", str(override))
            cfg.write_bytes(override.read_bytes())
            run("project-w2-delivery", "custom2")
            run("verify-w2-delivery", "custom2")
            (bd/"deliveries/custom2/extra.txt").write_bytes(b"other")
            with self.assertRaises(cm.NWUError) as err:
                run("verify-w2-delivery", "custom2")
            self.assertEqual(err.exception.code, "WRONG_DELIVERY_MEMBERS")

    def test_cli_project_verify_switch_adapter_invalidation_and_intake(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp).resolve())
            res_init, _ = batch._dispatch(["--workspace", str(ws), "init-novel", "--novel", "SYNTH_EXT", "--default-w3-adapter", "ainiee"])
            self.assertEqual(res_init["status"], "OK")
            nd = ws / "novels" / "SYNTH_EXT"
            prof_p = nd / "NOVEL_PROFILE.json"
            prof_doc = json.loads(prof_p.read_text(encoding="utf-8"))
            prof_doc["source_authority_state"] = "PINNED_PRIMARY"
            prof_doc["editions"][0]["status"] = "PRIMARY"
            prof_p.write_text(json.dumps(prof_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            mg = json.loads((nd / "MASTER_GLOSSARY.json").read_text(encoding="utf-8"))
            mg["schema_version"] = 1  # Legacy lock fields
            mg["terms"] = [_make_term("T1", "林风", "Lâm Phong", lock="ceo_lock")]
            (nd / "MASTER_GLOSSARY.json").write_text(json.dumps(mg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            res_st, _ = batch._dispatch(["--workspace", str(ws), "start", "--novel", "SYNTH_EXT", "--range", "1-1"])
            bid = res_st["batch_id"]
            bd = nd / "batches" / bid
            src = nd / "SOURCE" / "ORIGINAL" / "c1.txt"
            src.write_text("第1章 开端\n\n林风拔出长剑，走向远方山谷。\n", encoding="utf-8", newline="\n")
            batch._dispatch(["--workspace", str(ws), "check-source", "--novel", "SYNTH_EXT", "--batch", bid, "--source", str(src), "--build-map"])

            d1 = bd / "deliveries" / "del_ainiee"
            proj, _ = integrity._dispatch(["--workspace", str(ws), "project-w2-delivery", "--novel", "SYNTH_EXT", "--batch", bid, "--out-dir", str(d1)])
            self.assertEqual(proj["adapter_id"], "ainiee")
            self.assertIn("unverified", proj["external_gui_status"].lower())

            w2d = bd / "staging" / "w2d.json"
            w2d.write_text(json.dumps({"decisions": []}), encoding="utf-8")
            ver1, _ = integrity._dispatch([
                "--workspace", str(ws), "verify-w2-delivery",
                "--novel", "SYNTH_EXT", "--batch", bid,
                "--out-dir", str(d1), "--w2-decisions", str(w2d),
            ])
            self.assertEqual(ver1["delivery_id"], "del_ainiee")
            self.assertEqual(ver1["adapter"], "ainiee")
            self.assertEqual(ver1["app_import"], "unverified")

            # Switch adapter ainiee -> galtransl invalidates old delivery binding in BATCH_STATE
            sw, _ = batch._dispatch([
                "--workspace", str(ws), "switch-w3-lane",
                "--novel", "SYNTH_EXT", "--batch", bid,
                "--lane", "external_adapter", "--adapter", "galtransl",
            ])
            self.assertEqual(sw["adapter"], "galtransl")
            bs_sw = json.loads((bd / "BATCH_STATE.json").read_text(encoding="utf-8"))
            self.assertNotIn("delivery_id", bs_sw)
            self.assertNotIn("delivery_files", bs_sw)
            self.assertEqual(bs_sw["w3_adapter"], "galtransl")

            raw0_cand = bd / "staging" / "raw0_in.txt"
            raw0_cand.write_text("Chương 1: Khởi đầu\n\nLâm Phong rút thanh trường kiếm, bước về phía thung lũng xa xăm.\n", encoding="utf-8", newline="\n")
            with self.assertRaises(cm.NWUError) as ctx:
                integrity._dispatch([
                    "--workspace", str(ws), "intake-raw0",
                    "--novel", "SYNTH_EXT", "--batch", bid,
                    "--raw0", str(raw0_cand), "--delivery-id", "del_ainiee",
                ])
            self.assertEqual(ctx.exception.code, "MISSING_DELIVERY")

            # Project & verify galtransl -> mismatched delivery_id still rejected, matching intake-raw0 succeeds without touching Reader
            d2 = bd / "deliveries" / "del_gal"
            integrity._dispatch(["--workspace", str(ws), "project-w2-delivery", "--novel", "SYNTH_EXT", "--batch", bid, "--out-dir", str(d2)])
            integrity._dispatch([
                "--workspace", str(ws), "verify-w2-delivery",
                "--novel", "SYNTH_EXT", "--batch", bid,
                "--out-dir", str(d2), "--w2-decisions", str(w2d),
            ])
            with self.assertRaises(cm.NWUError) as wrong_del:
                integrity._dispatch([
                    "--workspace", str(ws), "intake-raw0",
                    "--novel", "SYNTH_EXT", "--batch", bid,
                    "--raw0", str(raw0_cand), "--delivery-id", "del_ainiee",
                ])
            self.assertEqual(wrong_del.exception.code, "WRONG_DELIVERY")

            intake, _ = integrity._dispatch([
                "--workspace", str(ws), "intake-raw0",
                "--novel", "SYNTH_EXT", "--batch", bid,
                "--raw0", str(raw0_cand), "--delivery-id", "del_gal",
            ])
            self.assertTrue(intake["reader_unchanged"])
            self.assertEqual(intake["chapters"], [1])
            self.assertEqual((bd / "RAW0.txt").read_bytes(), raw0_cand.read_bytes())
            self.assertFalse((bd / "Reader_CURRENT.txt").exists())
            bs_after = json.loads((bd / "BATCH_STATE.json").read_text(encoding="utf-8"))
            self.assertEqual(bs_after["delivery_id"], "del_gal")
            self.assertEqual(bs_after["w3_adapter"], "galtransl")

            # Lane switching is locked once RAW0.txt is bound
            with self.assertRaises(cm.NWUError) as locked_sw:
                batch._dispatch([
                    "--workspace", str(ws), "switch-w3-lane",
                    "--novel", "SYNTH_EXT", "--batch", bid,
                    "--lane", "external_adapter", "--adapter", "ainiee",
                ])
            self.assertEqual(locked_sw.exception.code, "RAW0_ALREADY_BOUND")



class TestBuild2WP4UtilitiesAndParity(unittest.TestCase):
    """Fast isolated coverage of WP4 utilities, radar parity, clean-source blank-line preservation, and history rollback."""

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
            ws = _copy_isolated_workspace(Path(tmp).resolve())
            nd = self._setup_pinned_novel(ws, "SYNTH_RAD")
            res_st, _ = batch._dispatch(["--workspace", str(ws), "start", "--novel", "SYNTH_RAD", "--range", "1-1"])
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

    def test_clean_source_estimate_prefs_adoption_and_glossary_query(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp).resolve())
            nd = self._setup_pinned_novel(ws, "SYNTH_UTIL")

            profile_path = nd / "NOVEL_PROFILE.json"
            profile = json.loads(profile_path.read_bytes())
            profile["blank_line_policy"] = "zero_blank_lines"
            profile_path.write_text(json.dumps(profile), encoding="utf-8")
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

            # Apply with matching plan_sha succeeds, preserves blank lines & dialogue opener “求月票！”, strips noise
            app, _ = batch._dispatch(["--workspace", str(ws), "clean-source", "--novel", "SYNTH_UTIL", "--source", str(raw_src), "--apply", "--plan-sha", plan_sha, "--out", str(out_clean)])
            self.assertEqual(app["mode"], "apply")
            cleaned_txt = out_clean.read_text(encoding="utf-8")
            self.assertIn("\n\n", cleaned_txt)
            self.assertIn("“求月票！”", cleaned_txt)
            self.assertNotIn("本站独家更新请收藏", cleaned_txt)

            # estimate heuristic
            est, _ = batch._dispatch(["--workspace", str(ws), "estimate", "--novel", "SYNTH_UTIL", "--source", str(out_clean)])
            self.assertTrue(est["is_heuristic"])
            self.assertIn("NOT a billing", est["disclaimer"])

            # Retired preference/reminder commands fail closed
            for retired_cmd in (
                ["--workspace", str(ws), "prefs-set", "--default-w3-adapter", "ainiee"],
                ["--workspace", str(ws), "check-update-reminder", "--today", "2026-01-01"],
            ):
                with self.assertRaises(cm.NWUError) as ret_ctx:
                    batch._dispatch(retired_cmd)
                self.assertEqual(ret_ctx.exception.code, "CLI_USAGE_ERROR")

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

    def test_current_reader_guard_custom_export_and_retired_light(self) -> None:
        from workflow.helpers import export, guarded_patch

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp).resolve())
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

            with self.assertRaises(cm.NWUError) as retired:
                batch._dispatch(["--workspace", str(ws), "start", "--novel", "SYNTH_QA", "--range", "1-2",
                                 "--qa-mode", "light_mode", "--review-scope", "flagged_only"])
            self.assertEqual(retired.exception.code, "CLI_USAGE_ERROR")
            res_st, _ = batch._dispatch([
                "--workspace", str(ws), "start",
                "--novel", "SYNTH_QA", "--range", "1-2",
            ])
            bid = res_st["batch_id"]
            bd = nd / "batches" / bid
            src_txt = "第1章 开端\n\n林风出场。\n\n第2章 续篇\n\n继续赶路。\n"
            rdr_txt = "Chương 1: Khởi đầu\n\nLâm Phong xuất hiện.\n\nChương 2: Tiếp theo\n\nTiếp tục lên đường.\n"
            (bd / "SOURCE_CLEAN.txt").write_text(src_txt, encoding="utf-8", newline="\n")
            (bd / "RAW0.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")
            (bd / "Reader_CURRENT.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")
            raw0_sha = cm.sha256_file(bd / "RAW0.txt")

            # A stale request may not overwrite an intervening change.
            edited_rdr = rdr_txt.replace("Tiếp tục lên đường.", "Tiếp tục bước đi thật nhanh.")
            (bd / "Reader_CURRENT.txt").write_text(edited_rdr, encoding="utf-8", newline="\n")
            pfile = bd / "staging" / "p1.json"
            pfile.write_text(json.dumps({
                "expected_before_sha": raw0_sha,
                "coord_mode": "absolute_line",
                "edits": [{"line": 7, "expected_before": "Tiếp tục bước đi thật nhanh.", "replacement": "Tiếp tục lên đường."}],
            }), encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx:
                guarded_patch._dispatch(["--workspace", str(ws), "apply-reader", "--novel", "SYNTH_QA", "--batch", bid, "--patch-file", str(pfile)])
            self.assertEqual(ctx.exception.code, "BEFORE_SHA_MISMATCH")
            self.assertEqual((bd / "Reader_CURRENT.txt").read_bytes(), edited_rdr.encode())
            with self.assertRaises(cm.NWUError):
                guarded_patch._dispatch(["--workspace", str(ws), "sync-manual-edit", "--novel", "SYNTH_QA", "--batch", bid])

            # Declarative custom export template: silent fallback blocked, attribute format blocked, every_n_chapters works without A51 ledger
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
            self.assertTrue(exp_res["verified_after_write"])
            self.assertEqual(exp_res["chapters"], [1, 2])
            self.assertGreaterEqual(len(list(exp_out.glob("*"))), 2)
            # Re-exporting into an existing non-empty folder is refused
            with self.assertRaises(cm.NWUError) as exist_ctx:
                export._dispatch(["--workspace", str(ws), "w5-export", "--novel", "SYNTH_QA", "--batch", bid, "--hako-range", "1-2", "--out-dir", str(exp_out), "--publish-format", "custom", "--custom-template", str(good_tpl)])
            self.assertEqual(exist_ctx.exception.code, "EXPORT_DIR_NOT_EMPTY")




class TestBuild2WP5SurgicalPostedErrata(unittest.TestCase):
    """Coverage of WP5 surgical errata, legacy posted_readers history resolution, --publish-only, --chapters, sweep-family."""

    def test_surgical_errata_and_readonly_family(self) -> None:
        from workflow.helpers import export, guarded_patch, radar

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp).resolve())
            batch._dispatch(["--workspace", str(ws), "init-novel", "--novel", "SYNTH_ERR"])
            nd = ws / "novels" / "SYNTH_ERR"
            prof_p = nd / "NOVEL_PROFILE.json"
            prof = json.loads(prof_p.read_text(encoding="utf-8"))
            prof["source_authority_state"] = "PINNED_PRIMARY"
            prof["editions"][0]["status"] = "PRIMARY"
            prof_p.write_text(json.dumps(prof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            st, _ = batch._dispatch(["--workspace", str(ws), "start", "--novel", "SYNTH_ERR", "--range", "1-3"])
            bid = st["batch_id"]
            bd = nd / "batches" / bid
            src_txt = "第1章 一\n\n原文一。\n\n第2章 二\n\n原文二。\n\n第3章 三\n\n原文三。\n"
            rdr_txt = "Chương 1: Một\n\nLỗi cũ cần sửa ở chương một.\n\nChương 2: Hai\n\nNội dung sạch chương hai.\n\nChương 3: Ba\n\nLỗi cũ cần sửa ở chương ba.\n"
            (bd / "SOURCE_CLEAN.txt").write_text(src_txt, encoding="utf-8", newline="\n")
            (bd / "RAW0.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")
            (bd / "Reader_CURRENT.txt").write_text(rdr_txt, encoding="utf-8", newline="\n")

            # Seed legacy posted history in history/posted_readers/ (including legacy-only C4)
            posted_dir = nd / "history" / "posted_readers"
            posted_dir.mkdir(parents=True, exist_ok=True)
            archived = posted_dir / "first_edition.txt"
            archived.write_bytes((bd / "Reader_CURRENT.txt").read_bytes())
            legacy_c4 = posted_dir / "legacy_c4.txt"
            legacy_c4_txt = "Chương 4: Bốn\n\nBản cũ chỉ còn lưu trong history posted_readers.\n"
            legacy_c4.write_text(legacy_c4_txt, encoding="utf-8", newline="\n")
            archived_slices = {
                s.chapter_num: s.sha256
                for s in cm.parse_chapters_from_bytes(archived.read_bytes(), prof, mode="reader")
            }
            c4_sha = cm.parse_chapters_from_bytes(legacy_c4.read_bytes(), prof, mode="reader")[0].sha256
            ed_id = st["edition_id"]
            cm_rows = [
                {
                    "canonical_chapter": "1", "physical_index": "1", "logical_index": "1", "publish_index": "1",
                    "edition_id": ed_id, "title": "Chương 1: Một", "status": "NORMAL", "notes": "",
                    "posted": "true", "posted_reader_relpath": "history/posted_readers/first_edition.txt", "chapter_byte_sha256": archived_slices[1],
                },
                {
                    "canonical_chapter": "3", "physical_index": "3", "logical_index": "3", "publish_index": "3",
                    "edition_id": ed_id, "title": "Chương 3: Ba", "status": "NORMAL", "notes": "",
                    "posted": "true", "posted_reader_relpath": "history/posted_readers/first_edition.txt", "chapter_byte_sha256": archived_slices[3],
                },
                {
                    "canonical_chapter": "4", "physical_index": "4", "logical_index": "4", "publish_index": "4",
                    "edition_id": ed_id, "title": "Chương 4: Bốn", "status": "NORMAL", "notes": "",
                    "posted": "true", "posted_reader_relpath": "history/posted_readers/legacy_c4.txt", "chapter_byte_sha256": c4_sha,
                },
            ]
            (nd / "CHAPTER_MAP.csv").write_bytes(cm.serialize_chapter_map(cm_rows))

            # Retired commands must not create local posting authority.
            with self.assertRaises(cm.NWUError) as ret_mp:
                batch._dispatch(["--workspace", str(ws), "mark-posted", "--novel", "SYNTH_ERR", "--batch", bid, "--chapters", "1,3"])
            self.assertEqual(ret_mp.exception.code, "CLI_USAGE_ERROR")

            pat_f = bd / "staging/pat_err.json"
            pat_f.write_text(json.dumps({"family_id": "ERR_OLD", "patterns": [{"pattern_id": "P1", "pattern": "Lỗi cũ"}]}), encoding="utf8")
            hits = bd / "staging/hits.jsonl"
            args = ["--workspace", str(ws), "sweep-family", "--novel", "SYNTH_ERR", "--batch", bid,
                    "--pattern-file", str(pat_f), "--out", str(hits)]
            rdr_sha_before = cm.sha256_file(bd / "Reader_CURRENT.txt")
            radar._dispatch(args)
            self.assertEqual([json.loads(row)["chapter_id"] for row in hits.read_text("utf8").splitlines()], [1, 3])
            saved = hits.read_bytes()
            with self.assertRaises(cm.NWUError) as collision:
                radar._dispatch(args)
            self.assertEqual(collision.exception.code, "OUTPUT_ALREADY_EXISTS")
            self.assertEqual(hits.read_bytes(), saved)
            self.assertEqual(cm.sha256_file(bd / "Reader_CURRENT.txt"), rdr_sha_before)

            # Repair chapters 1 and 3 on Reader_CURRENT.txt; preserve archived legacy posted copy untouched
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
            ])
            self.assertEqual(cm.sha256_file(archived), rdr_sha_before)
            self.assertFalse(any("PRE_ERRATA" in p.name for p in (bd / "history").iterdir()))

            # Scoped --chapters 1,3 --publish-only export omits Reader & chapter 2, writes verified output without receipt
            exp_dir = bd / "exports" / "errata_c1_3"
            exp_res, _ = export._dispatch([
                "--workspace", str(ws), "w5-export",
                "--novel", "SYNTH_ERR", "--batch", bid,
                "--chapters", "1,3", "--publish-only",
                "--out-dir", str(exp_dir),
            ])
            self.assertTrue(exp_res["publish_only"])
            self.assertFalse(exp_res["reader_exported"])
            self.assertEqual(exp_res["chapters"], [1, 3])
            self.assertTrue(exp_res["verified_after_write"])
            self.assertFalse(any("Reader" in p.name for p in exp_dir.iterdir()))
            pub_text = Path(exp_res["publish_path"]).read_text(encoding="utf-8")
            self.assertIn("Bản đã vá ở chương một.", pub_text)
            self.assertIn("Bản đã vá ở chương ba.", pub_text)
            self.assertNotIn("chương hai", pub_text)

            # Close guard: pending W4 draft blocks close, accepting draft lets close finish cleanly
            batch._dispatch(["--workspace", str(ws), "begin-w4", "--novel", "SYNTH_ERR", "--batch", bid])
            with self.assertRaises(cm.NWUError) as draft_blk:
                batch._dispatch(["--workspace", str(ws), "close", "--novel", "SYNTH_ERR", "--batch", bid])
            self.assertEqual(draft_blk.exception.code, "DRAFT_PENDING")
            self.assertTrue((bd/"staging/W4.txt").is_file())

            draft_sha = cm.sha256_file(bd / "staging" / "W4.txt")
            batch._dispatch(["--workspace", str(ws), "accept-w4", "--novel", "SYNTH_ERR", "--batch", bid, "--accept", draft_sha])
            cl_res, _ = batch._dispatch(["--workspace", str(ws), "close", "--novel", "SYNTH_ERR", "--batch", bid])
            self.assertEqual(cl_res["closed"], "reader")
            self.assertEqual(cm.load_batch_state(ws,bd)["stage"],"CLOSED")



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
        self.assertEqual(
            set(diag_doc["helper_imports"].keys()),
            {"batch", "integrity", "patch", "export", "radar", "crawl", "publish"},
        )
        self.assertTrue(all(v == "ok" for v in diag_doc["helper_imports"].values()))

        # Reject site-packages / dist-packages workspaces in BOTH nwu.py AND direct helper call
        with tempfile.TemporaryDirectory() as tmp:
            fake_sp = Path(tmp).resolve() / "site-packages" / "nwu_fake"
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
        def _rm_readonly(func, path, _exc_info) -> None:
            os.chmod(path, stat.S_IWRITE)
            func(path)

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp).resolve())
            genres_dir = ws / "presets" / "genres"
            shutil.rmtree(genres_dir, onerror=_rm_readonly)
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

        for rel in ("docs/QUICK_START_VI.pdf", "docs/QUICK_START_EN.pdf"):
            pdf_p = NWU_ROOT / rel
            self.assertTrue(pdf_p.is_file(), f"{rel} missing")
            pdf_bytes = pdf_p.read_bytes()
            self.assertTrue(pdf_bytes.startswith(b"%PDF-"), f"Invalid PDF header in {rel}")
            self.assertGreater(len(pdf_bytes), 4096, f"{rel} unexpectedly small")
            for doc_name in ("README.md", "START_HERE.md"):
                txt = (NWU_ROOT / doc_name).read_text(encoding="utf-8")
                self.assertIn(rel, txt, f"{doc_name} missing link to {rel}")
        self.assertTrue((NWU_ROOT / "workflow" / "COMMUNICATION_PROTOCOL.md").is_file())

        claude_p = NWU_ROOT / "CLAUDE.md"
        self.assertTrue(claude_p.is_file())
        self.assertLessEqual(len(claude_p.read_text(encoding="utf-8").splitlines()), 20)

        # Tracked Core includes launcher, CLAUDE.md, and official docs guides; excludes private user workspace files
        tracked = cm.collect_tracked_core_files(NWU_ROOT)
        for req_core in (
            "nwu.py",
            "CLAUDE.md",
            "docs/QUICK_START_VI.pdf",
            "docs/QUICK_START_EN.pdf",
            "docs/GEMINI_TASK_USER_SKILL.md",
        ):
            self.assertIn(req_core, tracked)
        self.assertNotIn("WORKSPACE.json", tracked)
        self.assertFalse(any(k.startswith("user_config/") for k in tracked))
        self.assertFalse(any(k.startswith("novels/") and not k.startswith("novels/_template/") for k in tracked))

        pyp = tomllib.loads((NWU_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(pyp["project"]["version"], "2.0.2")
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

        # 2. Export format width > 12 blocked
        with self.assertRaises(cm.NWUError):
            ex._safe_format_export_template("Ch {chapter:99999999d}", {"chapter": 1}, frozenset({"chapter"}), label="test")

        # 3. AiNiee rejects non-retention exclusion_list & GalTransl rejects unapproved / ceo_lock postDict
        with tempfile.TemporaryDirectory() as tmp:
            dd = Path(tmp).resolve() / "ainiee"
            dd.mkdir()
            (dd / "SOURCE_CLEAN.txt").write_text("第一章\n\n星舰\n", encoding="utf-8")
            (dd / "TRANSLATOR_BRIEF.md").write_text("# Brief\n", encoding="utf-8")
            (dd / "prompt_dictionary.json").write_text(json.dumps([{"src": "星舰", "dst": "Tinh Hạm", "info": "lore"}]), encoding="utf-8")
            (dd / "pre_translation.json").write_text("[]", encoding="utf-8")
            (dd / "post_translation.json").write_text("[]", encoding="utf-8")
            (dd / "exclusion_list.json").write_text(json.dumps([{"markers": "BAD_TOKEN", "dst": "", "info": ""}]), encoding="utf-8")
            a_errs = AiNieeAdapter().verify_delivery(delivery_dir=dd, master_glossary=mg_e04, novel_profile={})
            self.assertTrue(any("non-retention" in e for e in a_errs), a_errs)

            gd = Path(tmp).resolve() / "gal"
            gd.mkdir()
            (gd / "SOURCE_CLEAN.txt").write_text("第一章\n\n星舰\n", encoding="utf-8")
            (gd / "TRANSLATOR_BRIEF.md").write_text("# Brief\n", encoding="utf-8")
            (gd / "GPT字典.txt").write_text("星舰\tTinh Hạm\tlore\n", encoding="utf-8", newline="\n")
            (gd / "preDict.txt").write_text("", encoding="utf-8", newline="\n")
            (gd / "postDict.txt").write_text("Kỳ Hạm Vũ Trụ\tWrong\n", encoding="utf-8", newline="\n")
            g_errs = GalTranslAdapter().verify_delivery(delivery_dir=gd, master_glossary=mg_e04, novel_profile={})
            self.assertTrue(any("current target" in e for e in g_errs), g_errs)

        # 4. Adoption negated markers classified as draft, conflicting markers as CONFLICT_REVIEW
        with tempfile.TemporaryDirectory() as tmp:
            p_not = Path(tmp).resolve() / "reader_not_posted.txt"
            p_not.write_text("Chương 1: Mở đầu\n\nMột đoạn tiếng Việt rất dài có dấu đầy đủ để kiểm tra.\n\nChương 2: Tiếp\n\nĐoạn thứ hai có dấu tiếng Việt đầy đủ.\n", encoding="utf-8")
            c_not = batch._classify_adoption_file(p_not, p_not.read_bytes())
            self.assertEqual(c_not["artifact_type"], "translated_draft_unposted")

            p_mix = Path(tmp).resolve() / "draft_posted_c1_2.txt"
            p_mix.write_text(p_not.read_text(encoding="utf-8"), encoding="utf-8")
            c_mix = batch._classify_adoption_file(p_mix, p_mix.read_bytes())
            self.assertEqual(c_mix["recommended_bucket"], "CONFLICT_REVIEW")

        # 5. Tier-2 Astra regressions: AiNiee post_translation/substring ceo_lock & missing approved term
        with tempfile.TemporaryDirectory() as tmp:
            ad = Path(tmp).resolve() / "ainiee_t2"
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
            self.assertTrue(any("current target" in e for e in a2_errs), a2_errs)

    def test_w5_track_a_behavioral_contracts_and_size_caps(self) -> None:
        """Check live stage routes and independent review boundaries."""
        agents_p = NWU_ROOT / "AGENTS.md"
        agents_txt = agents_p.read_text(encoding="utf-8")
        for stage in (NWU_ROOT / "workflow" / "stages").glob("W[1-6]*.md"):
            self.assertIn(stage.relative_to(NWU_ROOT).as_posix(), agents_txt)
        for retired in ("context-budget", "tool_obligations", "light_mode", "mark-posted", "QA_LEDGER", "check-a51"):
            self.assertNotIn(retired, agents_txt)
        for live_tok in ("w3-record", "begin-w4", "build-review-pkg", "accept-w4"):
            self.assertIn(live_tok, agents_txt)

        w2_txt = (NWU_ROOT / "workflow" / "stages" / "W2_TERMINOLOGY.md").read_text(encoding="utf-8")
        self.assertIn("Chỉ nối nhiều dạng bằng `|` khi thực sự cùng một thực thể", w2_txt)
        for tok in ("reduce-staging", "patch term", "w4_watchlist"):
            self.assertIn(tok, w2_txt)

        w4_txt = (NWU_ROOT / "workflow" / "stages" / "W4_READER_QA.md").read_text(encoding="utf-8")
        for token in ("begin-w4", "radar scan --draft", "slice-window --mode w4-semantic", "build-review-pkg", "independent.json", "accept-w4"):
            self.assertIn(token, w4_txt)
        self.assertNotIn("w4-blind-reader.md", w4_txt)
        self.assertNotIn("QA_LEDGER", w4_txt)

        hunter_txt = (NWU_ROOT / "workflow" / "subagents" / "w4-failure-family-hunter.md").read_text(encoding="utf-8")
        for token in ("sweep-family", "NEGATIVE_KEEP.jsonl", "glossary-query"):
            self.assertIn(token, hunter_txt)

        self.assertFalse((NWU_ROOT / "workflow" / "subagents" / "w4-blind-reader.md").exists())
        ind_txt = (NWU_ROOT / "workflow" / "subagents" / "independent-qa-reviewer.md").read_text(encoding="utf-8")
        w4_review = (NWU_ROOT / "workflow/subagents/qa/w4.md").read_text(encoding="utf-8")
        for token in ("build-review-pkg", "independent.json"):
            self.assertIn(token, w4_review)
        self.assertIn("trung lập", ind_txt)

        upgrade_txt = (NWU_ROOT / "UPGRADE.md").read_text(encoding="utf-8")
        self.assertIn("novels/", upgrade_txt)
        self.assertIn("user_config/", upgrade_txt)


class TestReviewRoutes(unittest.TestCase):
    def test_each_stage_has_real_module(self):
        workflow = Path(__file__).resolve().parents[1]
        root = workflow.parents[0]
        role = (workflow / "subagents/independent-qa-reviewer.md").read_text(encoding="utf-8")
        self.assertNotIn("independent.json", role)
        for stage, part in (("NEW","new"), ("W2","w1-w2"), ("W4","w4"),
                            ("W5","w5-w6"), ("W6","w5-w6"), ("upgrade","upgrade")):
            caller = root / "UPGRADE.md" if stage == "upgrade" else next((workflow/"stages").glob(stage+"*.md"))
            module = workflow / "subagents/qa" / (part+".md")
            self.assertTrue(module.is_file())
            self.assertIn(module.relative_to(root).as_posix(), caller.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
