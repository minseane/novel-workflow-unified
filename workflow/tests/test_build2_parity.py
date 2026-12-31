"""BUILD 2 Parity & Regression Tests (WP3 Adapters, WP4 Utilities/Radar, WP5 Errata, WP6 CLI)."""

from __future__ import annotations

import json
import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path

from workflow.helpers import _common as cm
from workflow.helpers import batch, integrity
from workflow.helpers.batch import _window_glossary

NWU_ROOT = Path(__file__).resolve().parents[2]

def _has_live_retired_entries(path: Path) -> bool:
    if not os.path.lexists(path):
        return False
    def linked(p):
        return p.is_symlink() or getattr(p.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    if linked(path) or not path.is_dir():
        return True
    for p in path.iterdir():
        if linked(p):
            return True
        if p.is_dir() and p.name == "__pycache__":
            if any(linked(f) or not f.is_file() or (f.suffix.lower() not in (".pyc", ".pyo") and f.name.lower() not in {"desktop.ini", "thumbs.db", ".ds_store"}) for f in p.iterdir()):
                return True
        elif not p.is_file() or p.name.lower() not in {"desktop.ini","thumbs.db",".ds_store"}:
            return True
    return False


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
    def test_cast_priority_window_glossary_and_retired_lane_a_cli(self) -> None:
        # R02-11 & W2 CAST: exact batch-present cast, Latin substring guard, branch_c & unknown gender included
        big_cast = [
            _make_term(f"C{i:03d}", f"角色{i:03d}", f"Nhân Vật {i}", gender="male" if i % 2 == 0 else "female")
            for i in range(1, 101)
        ] + [
            _make_term("C101", "Manmon", "Manmon", gender="male"),
            _make_term("C102", "Akmanmon", "Akmanmon", gender="unknown"),
            _make_term("C103", "萧", "Tiêu", gender="male", status="branch_c_watchlist"),
        ]
        cast, hits, _ = _window_glossary(big_cast, [], "角色096 gặp 角色099 cùng Akmanmon và 萧。")
        self.assertEqual(hits,4)
        for name,gender in [("Nhân Vật 96","male"),("Nhân Vật 99","female"),("Tiêu","branch_c_watchlist"),("Akmanmon","Akmanmon")]:
            self.assertTrue(any(name in line and gender in line for line in cast), cast)
        self.assertFalse(any("- Manmon" in line or "角色001" in line for line in cast))

        t_bc = _make_term("T3", "短称", "Gọi Tắt", category="lore.term", gender="not_applicable", status="branch_c_watchlist")
        self.assertIn("Gọi Tắt", str(_window_glossary([t_bc], [], "第1章 开端\n提起短称。\n")[0]))

        # Retired Lane A commands and flags fail closed with CLI_USAGE_ERROR
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_isolated_workspace(Path(tmp).resolve())
            for bad_int in (
                ["--workspace", str(ws), "project-w2-delivery", "--novel", "X", "--batch", "C1_1", "--out-dir", str(ws / "d")],
                ["--workspace", str(ws), "verify-w2-delivery", "--novel", "X", "--batch", "C1_1", "--adapter", "tbl"],
            ):
                with self.assertRaises(cm.NWUError) as exc:
                    integrity._dispatch(bad_int)
                self.assertEqual(exc.exception.code, "CLI_USAGE_ERROR")
            for bad_bat in (
                ["--workspace", str(ws), "switch-w3-lane", "--novel", "X", "--batch", "C1_1", "--lane", "agent_direct"],
                ["--workspace", str(ws), "start", "--novel", "X", "--range", "1-1", "--w3-lane", "external_adapter"],
                ["--workspace", str(ws), "init-novel", "--novel", "X", "--default-w3-adapter", "ainiee"],
            ):
                with self.assertRaises(cm.NWUError) as exc:
                    batch._dispatch(bad_bat)
                self.assertEqual(exc.exception.code, "CLI_USAGE_ERROR")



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

    def test_leading_scale_in_headings_and_prose(self):
        parse = cm.chinese_numeral_to_int
        for raw, value in (("百万", 10**6), ("百萬", 10**6), ("千万", 10**7), ("千萬", 10**7),
                           ("一百二十三万", 1230000), ("千百万", None), ("百千万", None),
                           ("三百零五", 305), ("亿", None), ("十亿", None), ("万亿", None)):
            for prose in (True, False):
                self.assertEqual(parse(raw, colloquial_shorthand=prose), value, raw)
        for raw, strict, prose in (("百五",105,150), ("千五",1005,1500), ("一万五",10005,15000)):
            self.assertEqual(parse(raw), strict)
            self.assertEqual(parse(raw, colloquial_shorthand=True), prose)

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
            encoding="utf-8",
        )
        self.assertEqual(p_pl.returncode, 0, p_pl.stderr)
        pl_doc = json.loads(p_pl.stdout)
        self.assertEqual(pl_doc["status"], "OK")
        self.assertGreaterEqual(pl_doc["count"], 10)

        p_diag = subprocess.run(
            [sys.executable, "-B", str(nwu_py), "diagnose", "--json"],
            capture_output=True,
            encoding="utf-8",
        )
        self.assertEqual(p_diag.returncode, 0, p_diag.stderr)
        diag_doc = json.loads(p_diag.stdout)
        self.assertTrue(diag_doc["read_only"])
        self.assertEqual(diag_doc["operation"], "nwu.diagnose")
        self.assertIn(diag_doc["status"], {"OK", "WARN"})
        self.assertTrue(diag_doc["workspace_valid"])
        self.assertEqual(
            set(diag_doc["helper_imports"].keys()),
            {"batch", "integrity", "patch", "export", "radar", "publish"},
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
        self.assertEqual(pyp["project"]["version"], "2.1.11")
        self.assertEqual(pyp["project"]["scripts"]["nwu"], "nwu:main")
        pkg_data = (pyp.get("tool", {}).get("setuptools", {}) or {}).get("package-data", {})
        flat_vals = " ".join(str(v) for v in pkg_data.values())
        self.assertNotIn("WORKSPACE.json", flat_vals)
        self.assertNotIn("QUICK_START", flat_vals)

    def test_tier1_blind_qa_and_e04_regressions(self) -> None:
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

        # 3. Adoption negated markers classified as draft, conflicting markers as CONFLICT_REVIEW
        with tempfile.TemporaryDirectory() as tmp:
            p_not = Path(tmp).resolve() / "reader_not_posted.txt"
            p_not.write_text("Chương 1: Mở đầu\n\nMột đoạn tiếng Việt rất dài có dấu đầy đủ để kiểm tra.\n\nChương 2: Tiếp\n\nĐoạn thứ hai có dấu tiếng Việt đầy đủ.\n", encoding="utf-8")
            c_not = batch._classify_adoption_file(p_not, p_not.read_bytes())
            self.assertEqual(c_not["artifact_type"], "translated_draft_unposted")

            p_mix = Path(tmp).resolve() / "draft_posted_c1_2.txt"
            p_mix.write_text(p_not.read_text(encoding="utf-8"), encoding="utf-8")
            c_mix = batch._classify_adoption_file(p_mix, p_mix.read_bytes())
            self.assertEqual(c_mix["recommended_bucket"], "CONFLICT_REVIEW")

    def test_w5_track_a_behavioral_contracts_and_size_caps(self) -> None:
        """Check live stage routes and independent review boundaries."""
        agents_p = NWU_ROOT / "AGENTS.md"
        agents_txt = agents_p.read_text(encoding="utf-8")
        for stage in (NWU_ROOT / "workflow" / "stages").glob("W[1-6]*.md"):
            self.assertIn(stage.relative_to(NWU_ROOT).as_posix(), agents_txt)
        for retired in (
            "context-budget",
            "tool_obligations",
            "light_mode",
            "mark-posted",
            "QA_LEDGER",
            "check-a51",
            "inherit",
            "subagents/qa/",
            "export-bundle",
            "project-w2-delivery",
            "switch-w3-lane",
        ):
            self.assertNotIn(retired, agents_txt)
        for live_tok in (
            "w3-record",
            "begin-w4",
            "build-review-pkg",
            "accept-w4",
            "mid-tier",
            "Zero-Shell",
            "independent-qa-reviewer.md",
            "--delta-from",
        ):
            self.assertIn(live_tok, agents_txt)

        w2_txt = (NWU_ROOT / "workflow" / "stages" / "W2_TERMINOLOGY.md").read_text(encoding="utf-8")
        self.assertIn("Chỉ gom vào `variants` những dạng thực sự thuộc cùng một thực thể", w2_txt)
        for tok in ("reduce-staging", "patch term", "w4_watchlist", "verify-w2-delivery", "w2_verified", "risky_old_hits"):
            self.assertIn(tok, w2_txt)

        w4_txt = (NWU_ROOT / "workflow" / "stages" / "W4_READER_QA.md").read_text(encoding="utf-8")
        for token in (
            "begin-w4",
            "radar scan --draft",
            "slice-window --mode w4-semantic",
            "slice-window --mode w4-verify",
            "build-review-pkg",
            "read_parts",
            "--delta-from",
            "--debug-json",
            "w4_diff_report.md",
            "accept-w4",
        ):
            self.assertIn(token, w4_txt)
        for retired_w4 in ("w4-blind-reader.md", "QA_LEDGER", "subagents/qa/"):
            self.assertNotIn(retired_w4, w4_txt)

        hunter_txt = (NWU_ROOT / "workflow" / "subagents" / "w4-failure-family-hunter.md").read_text(encoding="utf-8")
        for token in ("sweep-family", "NEGATIVE_KEEP.jsonl", "glossary-query", "read_parts"):
            self.assertIn(token, hunter_txt)

        self.assertFalse((NWU_ROOT / "workflow" / "subagents" / "w4-blind-reader.md").exists())
        self.assertFalse(_has_live_retired_entries(NWU_ROOT / "workflow" / "subagents" / "qa"))
        ind_txt = (NWU_ROOT / "workflow" / "subagents" / "independent-qa-reviewer.md").read_text(encoding="utf-8")
        for token in ("trung lập", "mid-tier High", "Zero-Shell", "build-review-pkg", "read_parts", "--delta-from", "--debug-json"):
            self.assertIn(token, ind_txt)

        upgrade_txt = (NWU_ROOT / "UPGRADE.md").read_text(encoding="utf-8")
        for token in ("novels/", "user_config/", "--clean-config", "lifecycle_status", "read_parts"):
            self.assertIn(token, upgrade_txt)


class TestReviewRoutes(unittest.TestCase):
    def test_new_and_w6_review_scope(self):
        workflow = Path(__file__).resolve().parents[1]
        new = (workflow / "stages/NEW.md").read_text("utf8")
        w6 = (workflow / "stages/W6_LEARNING.md").read_text("utf8")
        card = (workflow / "subagents/independent-qa-reviewer.md").read_text("utf8")
        tasks = (NWU_ROOT / "docs/GEMINI_TASK_USER_SKILL.md").read_text("utf8")
        takeover = new.split("3. **Tiếp quản:**", 1)[1].split("4. **", 1)[0]
        self.assertIn("trước khi nhập", takeover)
        self.assertIn("bản ghép dự kiến", takeover)
        blind, primary = new.split("**Đọc thử mù**", 1)[1].split("**QA chính**", 1)
        for item in ("AGENTS.md", "mid-tier High", "flagship", "bảng lớn"):
            self.assertIn(item, blind)
        self.assertIn("một tầng hoặc chỉ đủ một lượt", primary)
        self.assertIn("trước khi đọc Canon", primary)
        cross = w6.split("**Đổi hồ sơ:**", 1)[1].split("**Master, CAST, KEEP:", 1)[0]
        for name in ("NOVEL_PROFILE.json", "CANON_STYLE.md", "DOMAIN_ERRORS_AND_LORE.md"):
            self.assertIn(name, blind)
            self.assertIn(name, cross)
        self.assertIn("ba tệp hiện hành kèm diff", cross)
        onboarding = card.split("## `NEW / W1`", 1)[1].split("## ", 1)[0]
        reader, reviewer = onboarding.split("**QA chính NEW**", 1)
        self.assertIn("chưa xác minh", reader)
        self.assertIn("flagship", reviewer)
        learning = card.split("## `W6 & tri thức`", 1)[1].split("## ", 1)[0]
        self.assertIn("ba tệp hiện hành", learning)
        self.assertIn("cảnh phải giữ", learning)
        route = tasks.split("Follow NEW.md", 1)[1].split("W4", 1)[0]
        for item in ("mid-tier High blind read", "fresh flagship QA", "one tier or call", "all three current files"):
            self.assertIn(item, route)

    def test_upgrade_two_part_guide(self):
        upgrade = (NWU_ROOT / "UPGRADE.md").read_text("utf8")
        changelog = (NWU_ROOT / "CHANGELOG.md").read_text("utf8")
        comm = (NWU_ROOT / "workflow/COMMUNICATION_PROTOCOL.md").read_text("utf8")
        cli = (NWU_ROOT / "workflow/helpers/CLI_INTERFACE.md").read_text("utf8")
        tasks = (NWU_ROOT / "docs/GEMINI_TASK_USER_SKILL.md").read_text("utf8")

        latest_cl = changelog.split("## ", 2)[1]
        self.assertTrue(latest_cl.startswith("2.1.11"))
        self.assertIn("newterms.tsv", latest_cl)
        history_2110 = changelog.split("## 2.1.10 ", 1)[1].split("## ",1)[0]
        self.assertIn("w2-qa", history_2110)
        history_219 = changelog.split("## 2.1.9 ", 1)[1].split("## ",1)[0]
        self.assertIn("mở đọc lại `UPGRADE.md`", history_219)
        self.assertIn("sau `REVIEW`", history_219)
        self.assertIn("**trước khi ghi**", history_219)

        comm_up = comm.split("## Khi nâng cấp", 1)[1]
        self.assertIn("`UPGRADE.md` (`## After the upgrade`)", comm_up)
        self.assertIn("foundation_gen", comm_up)
        self.assertIn("NOOP", comm_up)
        self.assertNotIn("không còn v1", comm_up)
        self.assertIn("W1–W4", comm_up)

        mig_row = next(line for line in cli.splitlines() if line.startswith("| `migrate-novel` |"))
        for key in ("terms", "relations", "canon_style", "domain_errors", "profile_notes", "thay toàn bộ", "canonical_id", "`uses`", "`senses`", "gửi trọn danh sách", "`[]` sẽ xóa danh sách"):
            self.assertIn(key, mig_row)

        self.assertIn("reopen the updated `UPGRADE.md`", upgrade)
        self.assertIn("reopen the updated `UPGRADE.md`", tasks)
        self.assertIn("hydrated verified sandbox", tasks)
        self.assertNotIn("only for v1 books", upgrade)
        self.assertNotIn("only for v1 books", tasks)
        self.assertNotIn("or `--clean-config`", tasks)
        for token in ("Part 2A", "Part 2B", "Part 2C", "foundation_gen", "`--clean-config` separately"):
            self.assertIn(token, tasks)

        new_txt = (NWU_ROOT / "workflow/stages/NEW.md").read_text("utf8")
        self.assertIn("foundation_gen", new_txt)

        after = upgrade.split("\n## After the upgrade\n", 1)[1]
        intro = after.split("\n### Part 1", 1)[0] if "\n### Part 1" in after else after.split("\n### Part 2", 1)[0]
        if "\n### Part 1 — Latest-Release Project Delta" not in after:
            self.assertNotIn("an active **Latest-Release Project Delta** applies below", intro)
        for req in (
            "Single combined question for undecided books",
            "current_foundation_gen",
            "foundation_review_novels",
            "PENDING_UPGRADES_SCAN_UNAVAILABLE",
            "NOOP",
            "BATCH_STATE.json",
            "open `W2–W5` batch",
            "report as deferred",
            "never auto-close batches",
            "Ask **once in plain language**",
            "Keep Drive write consent separate",
        ):
            self.assertIn(req, intro)
        if "\n### Part 1 — Latest-Release Project Delta" in after:
            delta = after.split("\n### Part 1 — Latest-Release Project Delta", 1)[1].split("\n### Part 2 — Permanent General Guide", 1)[0]
            self.assertIn("Delete this block cleanly on the next Core-only release", delta)
            self.assertIn("Do not equate the installed Core version", delta)
            self.assertIn("unclosed `W2–W5` batch", delta)
        general = after.split("### Part 2 — Permanent General Guide", 1)[1]
        v1_part, rest_v2 = general.split("#### B. Older `v2` Foundation Profile Refresh", 1)
        v2_part, v2c_part = rest_v2.split("#### C. Recovery & Rollback", 1)
        for req in ("batch migrate-novel", "--patch-file FILE", "CLI_INTERFACE.md", "after `REVIEW`", "never a Master migration", "eligible `W2/W3` batches", "Chaining `2A → 2B`"):
            self.assertIn(req, v1_part)
        for req in (
            "Never open `user_config/`, Hako config, or any other novel's files",
            "Never edit `history/` manually",
            "discovering a defect outside these 3 files never grants write permission",
            "unclosed `W2–W5` batch",
            "ahead_of_core",
            "matching bundled `presets/genres/*.md`",
            "compare a scene where it applies with one where it might fail in this book",
            "Remove any legacy rule forbidding AI from reading plot secrets",
            "separate consent required",
            "`--id` filters preview output",
            "explicit separate user request",
            "only when explicitly requested by the user",
            "Zero-content-edit fast path",
            "write `NOVEL_PROFILE.json`",
            "LAST",
            "diagnose --novel ID --json",
            "never hand the full `Upgrade` card",
            "chưa xác minh",
            "inherit` only when Main is also `flagship`",
            "Combine both tasks into **1 single independent review pass**",
            "Keep changes unwritten as a draft when independence is missing",
            "If primary QA returns `NEEDS_FIX`",
            "obtain one confirmation for the corrected drafts before writing",
            "do not add a third pass",
            "never self-approve",
            "exact version cleared by QA or explicitly approved by the user after correction",
            "structural verification only",
        ):
            self.assertIn(req, v2_part)
        self.assertIn("additionalProperties: false", v2c_part)
        self.assertIn("foundation_gen", v2c_part)
        i_blind = v2_part.index("mid-tier High` blind read")
        i_main = v2_part.index("Main verifies external targets and fixes confirmed errors")
        i_flagship = v2_part.index("fresh `flagship` primary QA")
        self.assertTrue(i_blind < i_main < i_flagship)

    def test_each_stage_has_real_module(self):
        workflow = Path(__file__).resolve().parents[1]
        root = workflow.parents[0]
        self.assertFalse(_has_live_retired_entries(workflow / "subagents" / "qa"))
        role_path = workflow / "subagents" / "independent-qa-reviewer.md"
        self.assertTrue(role_path.is_file())
        role = role_path.read_text(encoding="utf-8")
        for section in ("NEW / W1", "W2", "W3", "W4", "W5", "W6 & tri thức", "Upgrade", "read_parts", "--debug-json"):
            self.assertIn(section, role)
        role_rel = role_path.relative_to(root).as_posix()
        for stage in ("NEW", "W2", "W4", "W5", "W6", "upgrade"):
            caller = root / "UPGRADE.md" if stage == "upgrade" else next((workflow / "stages").glob(stage + "*.md"))
            caller_txt = caller.read_text(encoding="utf-8")
            self.assertIn(role_rel, caller_txt, f"{caller.name} missing unified QA card reference")
            self.assertNotIn("subagents/qa/", caller_txt, f"{caller.name} still references retired subagents/qa/")

    def test_retired_dir_noise(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/"desktop.ini").touch()
            cache = folder/"__pycache__"
            cache.mkdir()
            (cache/"old.pyc").touch()
            self.assertFalse(_has_live_retired_entries(folder))
            (cache/"real.py").touch()
            self.assertTrue(_has_live_retired_entries(folder))


class TestRoutes217(unittest.TestCase):
    def test_reader_contract(self):
        from pathlib import Path
        w=Path(__file__).resolve().parents[1]
        d=w.parent if w.parent.name!="core" else w.parent.parent
        cli=(w/"helpers/CLI_INTERFACE.md").read_text("utf8")
        qa=(w/"subagents/independent-qa-reviewer.md").read_text("utf8")
        for name in ("AGENTS.md","docs/GEMINI_TASK_USER_SKILL.md","README.md"):
            data=(d/name).read_text("utf8")
            self.assertNotRegex(data,r"1–3 (?:người|peers?|concurrent|equal)")
            if name == "README.md":
                self.assertNotIn("429", data)
            else:
                self.assertIn("429", data)
                self.assertNotIn("confirms quota recovery", data)
        self.assertIn("web_root_count", cli)
        self.assertIn("w2-qa", cli)
        self.assertIn("dropped_variants", qa)
        for data in (qa,(w/"stages/W4_READER_QA.md").read_text("utf8")):
            for token in ("6","10","Native","Delta"):
                self.assertIn(token,data)
        for token in ("--report-notes","missing_keys","before_diff","adaptive","OK_WITH_WARNINGS","--same-worker-prev"):
            self.assertIn(token,cli)
        w4=(w/"stages/W4_READER_QA.md").read_text("utf8")
        handoff=w4.split("**Sau nhận:**", 1)[1]
        for token in ("render-report","close","accept-w4","diff_report"):
            self.assertIn(token,handoff)
        self.assertNotIn("thay báo cáo cũ",w4)
        self.assertNotIn("--report-notes",qa)
        self.assertIn("open_errors",qa)
        self.assertIn("needs_research",(w/"subagents/w2-glossary-miner.md").read_text("utf8"))

if __name__ == "__main__":
    unittest.main()
