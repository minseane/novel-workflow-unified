"""NWU Wave 2 tests: R01/R02 F01-F03/F08 adaptive QA2 selector, physical QA2 pack, negative-space, A3.2 session attach, LinguaGacha A/B, lossless radar compact-view."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflow.helpers import _common as cm  # noqa: E402
from workflow.helpers import batch, guarded_patch, radar  # noqa: E402


class NWUWave2TopologyAndDispatchTests(unittest.TestCase):
    def _make_batch_ws(self, td: str) -> tuple[Path, str, str, Path]:
        ws = Path(os.path.realpath(td)) / "ws"
        ws.mkdir()
        (ws / "WORKSPACE.json").write_text(json.dumps({"schema_version": 1, "workspace_id": "test-w2"}), encoding="utf-8")
        shutil.copytree(REPO_ROOT / "novels" / "_template", ws / "novels" / "_template")
        shutil.copytree(REPO_ROOT / "presets", ws / "presets")
        shutil.copytree(REPO_ROOT / "workflow" / "schemas", ws / "workflow" / "schemas")
        shutil.copytree(REPO_ROOT / "shared" / "system_patches", ws / "shared" / "system_patches")
        novel = "W2N"
        nd = ws / "novels" / novel
        batch._dispatch(["--workspace", str(ws), "init-novel", "--novel", novel, "--default-w3-lane", "agent_direct"])
        prof_p = nd / "NOVEL_PROFILE.json"
        prof = json.loads(prof_p.read_text(encoding="utf-8"))
        prof["source_authority_state"] = "PINNED_PRIMARY"
        for ed in prof.get("editions") or []:
            ed["status"] = "PRIMARY"
        prof_p.write_text(json.dumps(prof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        src = nd / "SOURCE" / "ORIGINAL" / "ch1_5.txt"
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text(
            "第1章 初遇\n\n青云城外，铁剑门弟子手持玄铁重剑。\n\n"
            "第2章 暗流\n\n青云城的玄铁矿脉与普通铁矿不同。\n\n"
            "第3章 风起\n\n玄铁重剑震动。\n",
            encoding="utf-8",
            newline="\n",
        )
        res_s, _ = batch._dispatch(["--workspace", str(ws), "start", "--novel", novel, "--range", "1-3", "--session", "s_main"])
        bid = res_s["batch_id"]
        bd = nd / "batches" / bid
        batch._dispatch(["--workspace", str(ws), "check-source", "--novel", novel, "--batch", bid, "--source", str(src)])
        (bd / "SOURCE_CLEAN.txt").write_bytes(src.read_bytes())
        (bd / "Reader_CURRENT.txt").write_text(
            "Chương 1: Sơ ngộ\n\nNgoài Thanh Vân Thành, đệ tử Thiết Kiếm Môn cầm Huyền Thiết Trọng Kiếm.\n\n"
            "Chương 2: Ám lưu\n\nMỏ Huyền Thiết của Thanh Vân Thành khác mỏ sắt thường.\n\n"
            "Chương 3: Phong khởi\n\nHuyền Thiết Trọng Kiếm chấn động.\n",
            encoding="utf-8",
            newline="\n",
        )
        (bd / "RAW0.txt").write_bytes((bd / "Reader_CURRENT.txt").read_bytes())
        return ws, novel, bid, bd

    def test_f01_f02_f03_adaptive_qa2_selector_physical_pack_and_negative_space(self):
        with tempfile.TemporaryDirectory() as td:
            ws, novel, bid, bd = self._make_batch_ws(td)

            # Case 1: Pure M-only 40 items -> MUST NOT blindly fall back to 40/40 (100% M)!
            m_items = [
                {
                    "finding_id": f"M_{i:03d}",
                    "chapter_id": (i % 3) + 1,
                    "line": i,
                    "blocking_level": "B",
                    "category": "style",
                    "family_id": f"FAM_{i % 5}",
                    "reader": f"line {i}",
                    "translator_note": "MUST BE STRIPPED",
                }
                for i in range(1, 41)
            ]
            m_path = bd / "staging" / "m_only.json"
            m_path.write_text(json.dumps(m_items), encoding="utf-8")
            res_m, _ = batch._dispatch([
                "--workspace", str(ws), "build-review-pkg",
                "--novel", novel, "--batch", bid,
                "--items", str(m_path), "--out-dir", str(bd / "staging" / "pkg_m"),
                "--review-topology", "redteam", "--negative-space-chapters", "2,3",
            ])
            self.assertEqual(res_m["total_items"], 40)
            self.assertEqual(res_m["qa2_total_items"], 8)  # ceil(40*0.2) = 8, NOT 40!
            self.assertEqual(res_m["dual_review_scope"]["scope_version"], 2)
            self.assertTrue(res_m["dual_review_scope"]["require_phase2a_independent"])
            self.assertTrue(res_m["dual_review_scope"]["explicit_empty_ok"])
            self.assertEqual(len(res_m["qa2_waves"]), 1)
            self.assertLess(res_m["qa2_total_bytes"], sum(w["bytes"] for w in res_m["waves"]))
            # Verify QA2 wave has zero builder rationale leakage
            qa2_txt = (bd / "staging" / "pkg_m" / res_m["qa2_waves"][0]["relpath"]).read_text(encoding="utf-8")
            self.assertNotIn("MUST BE STRIPPED", qa2_txt)
            # Negative space staged cleanly
            self.assertEqual(res_m["negative_space_manifest"]["chapters"], [2, 3])
            self.assertTrue((bd / "staging" / "pkg_m" / "qa2_negative_space.json").is_file())

            # Case 2: Mixed H + risk-flagged M sentinel + plain M -> H + sentinel selected, plain M excluded!
            mixed = [
                {"finding_id": "H_1", "chapter_id": 1, "line": 1, "blocking_level": "A", "category": "pronoun", "reader": "a"},
                {"finding_id": "M_SENS", "chapter_id": 2, "line": 2, "blocking_level": "B", "category": "style", "sensitive_keep": True, "reader": "b"},
                {"finding_id": "M_SEAM", "chapter_id": 2, "line": 3, "blocking_level": "B", "category": "style", "w3_seam": True, "reader": "c"},
                {"finding_id": "M_PLAIN", "chapter_id": 3, "line": 4, "blocking_level": "B", "category": "style", "reader": "d"},
            ]
            mx_path = bd / "staging" / "mixed.json"
            mx_path.write_text(json.dumps(mixed), encoding="utf-8")
            res_mx, _ = batch._dispatch([
                "--workspace", str(ws), "build-review-pkg",
                "--novel", novel, "--batch", bid,
                "--items", str(mx_path), "--out-dir", str(bd / "staging" / "pkg_mx"),
                "--review-topology", "redteam",
            ])
            self.assertEqual(res_mx["dual_review_scope"]["finding_ids"], ["H_1", "M_SEAM", "M_SENS"])
            self.assertEqual(res_mx["dual_review_scope"]["h_mandatory_count"], 1)
            self.assertEqual(res_mx["dual_review_scope"]["risk_sentinel_count"], 2)

            # Case 3: Explicit --qa2-scope-mode all still selects 100% when explicitly requested
            res_all, _ = batch._dispatch([
                "--workspace", str(ws), "build-review-pkg",
                "--novel", novel, "--batch", bid,
                "--items", str(mx_path), "--out-dir", str(bd / "staging" / "pkg_all"),
                "--review-topology", "redteam", "--qa2-scope-mode", "all",
            ])
            self.assertEqual(len(res_all["dual_review_scope"]["finding_ids"]), 4)

            # Case 4: Empty items -> empty finding_ids=[] with explicit_empty_ok=True
            emp_path = bd / "staging" / "empty.json"
            emp_path.write_text("[]", encoding="utf-8")
            res_emp, _ = batch._dispatch([
                "--workspace", str(ws), "build-review-pkg",
                "--novel", novel, "--batch", bid,
                "--items", str(emp_path), "--out-dir", str(bd / "staging" / "pkg_emp"),
                "--review-topology", "redteam",
            ])
            self.assertEqual(res_emp["dual_review_scope"]["finding_ids"], [])
            self.assertEqual(res_emp["qa2_waves"], [])

    def test_linguagacha_candidate_a_locus_delta_and_candidate_b_alias_parity(self):
        with tempfile.TemporaryDirectory() as td:
            ws, novel, bid, bd = self._make_batch_ws(td)
            # Candidate A: exact locus delta catches extra ordinary hit ("铁" vs "玄铁重剑")
            res_a, _ = batch._dispatch([
                "--workspace", str(ws), "term-locus-delta",
                "--novel", novel, "--batch", bid,
                "--old-pattern", "玄铁重剑",
                "--candidate-pattern", "玄铁",
            ])
            self.assertEqual(res_a["old_total_hits"], 2)
            self.assertEqual(res_a["candidate_total_hits"], 3)
            self.assertEqual(res_a["added_count"], 1)  # Ch2 "玄铁矿脉" caught!
            self.assertEqual(res_a["added_loci"][0]["chapter_id"], 2)
            self.assertTrue(res_a["matches_complete"])
            self.assertFalse(res_a["safe_exact_equivalence"])

            # Candidate B: NWU _find_related_compound_review_candidates catches root inside compound's source_variants alias!
            mg_doc = {
                "terms": [
                    {"canonical_id": "T1", "source": "玄铁", "target": "Huyền Thiết Mới", "decision_status": "approved"},
                    {"canonical_id": "T2", "source": "黑剑", "source_variants": ["玄铁重剑"], "target": "Hắc Kiếm", "decision_status": "approved"},
                ]
            }
            changes = [{"op": "update", "after": mg_doc["terms"][0]}]
            cands = guarded_patch._find_related_compound_review_candidates(mg_doc, changes)
            self.assertEqual(len(cands), 1)
            self.assertEqual(cands[0]["compound_source"], "黑剑")
            self.assertEqual(cands[0]["matched_alias"], "玄铁重剑")

    def test_lossless_radar_compact_view_roundtrip(self):
        recs = [
            {
                "candidate_id": "R1", "kind": "watchlist_hit", "chapter_id": 1,
                "context_sentences": "Câu văn rất dài để kiểm tra dedup lossless.",
                "detail": {"reader_context_sentences": "Câu văn rất dài để kiểm tra dedup lossless.", "term_cn": "玄铁"},
            },
            {
                "candidate_id": "R2", "kind": "watchlist_hit", "chapter_id": 2,
                "context_sentences": "Câu nguồn A",
                "detail": {"reader_context_sentences": "Câu đích B khác nguồn", "term_cn": "青云"},
            },
        ]
        comp = radar.compact_radar_records(recs)
        self.assertNotIn("reader_context_sentences", comp[0]["detail"])
        self.assertEqual(comp[0]["_radar_compact_v"], 1)
        self.assertEqual(comp[1]["detail"]["reader_context_sentences"], "Câu đích B khác nguồn")
        restored = radar.expand_compact_radar_records(comp)
        self.assertEqual(restored, recs)

        # F15 regression: record containing pre-existing _ctx_same: False or _radar_compact_v roundtrips losslessly
        collision_recs = [
            {"candidate_id": "C1", "context_sentences": "A", "detail": {"reader_context_sentences": "A", "_ctx_same": False}},
            {"candidate_id": "C2", "_radar_compact_v": 99, "context_sentences": "B", "detail": {"reader_context_sentences": "B"}},
        ]
        self.assertEqual(radar.expand_compact_radar_records(radar.compact_radar_records(collision_recs)), collision_recs)

        with tempfile.TemporaryDirectory() as td:
            ws, novel, bid, bd = self._make_batch_ws(td)
            rad_in = bd / "staging" / "radar_in.jsonl"
            rad_out = bd / "staging" / "radar_compact.jsonl"
            rad_in.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n", encoding="utf-8")
            res_cv, _ = radar._dispatch([
                "--workspace", str(ws), "compact-view",
                "--novel", novel, "--batch", bid,
                "--in", str(rad_in), "--out", str(rad_out),
                "--chapters", "1-1",
            ])
            self.assertEqual(res_cv["status"], "OK")
            self.assertEqual(res_cv["record_count"], 1)
            written = [json.loads(ln) for ln in rad_out.read_text(encoding="utf-8").splitlines() if ln.strip()]
            self.assertEqual([w["chapter_id"] for w in written], [1])
            self.assertEqual(radar.expand_compact_radar_records(written), [recs[0]])

    def test_wave4_blind_qa_remediation_regressions(self):
        from workflow.helpers import integrity, tool_obligations as to

        with tempfile.TemporaryDirectory() as td:
            ws, novel, bid, bd = self._make_batch_ws(td)
            nd = ws / "novels" / novel

            # F14: many-to-one overlap is NOT safe_exact_equivalence
            delta_f14 = batch.compute_term_locus_delta("第1章 试\n\n甲乙丙\n", ["甲", "丙"], ["甲乙丙"])
            self.assertEqual(delta_f14["old_total_hits"], 2)
            self.assertEqual(delta_f14["candidate_total_hits"], 1)
            self.assertFalse(delta_f14["safe_exact_equivalence"])

            # F16: prefs-set replaces stale alias key so canonical decision wins in should_pitch_tool
            pfile = ws / "user_config" / "USER_PREFERENCES.json"
            pfile.parent.mkdir(parents=True, exist_ok=True)
            pfile.write_text(json.dumps({
                "schema_version": 1,
                "guidance_level": "standard",
                "tool_decisions": {"nlm": {"decision": "allow", "scope_id": None, "trigger": None, "updated_at": "2026-12-10T00:00:00Z"}},
            }), encoding="utf-8")
            batch._dispatch(["--workspace", str(ws), "prefs-set", "--tool-decision", "notebooklm=global_never"])
            prefs_after = cm.load_user_preferences(ws)
            self.assertNotIn("nlm", prefs_after["tool_decisions"])
            self.assertEqual(to.should_pitch_tool("notebooklm", prefs_after["tool_decisions"]), (False, "SUPPRESSED_GLOBAL_NEVER"))

            # F11: QA2 wave budget strictly splits oversized chapter group and rejects single oversized item
            two_h = [
                {"finding_id": "H1", "chapter_id": 1, "line": 1, "blocking_level": "A", "category": "accuracy", "reader": "a"},
                {"finding_id": "H2", "chapter_id": 1, "line": 2, "blocking_level": "A", "category": "accuracy", "reader": "b"},
            ]
            two_h_p = bd / "staging" / "two_h.json"
            two_h_p.write_text(json.dumps(two_h), encoding="utf-8")
            res_f11, _ = batch._dispatch([
                "--workspace", str(ws), "build-review-pkg",
                "--novel", novel, "--batch", bid,
                "--items", str(two_h_p), "--out-dir", str(bd / "staging" / "pkg_f11"),
                "--review-topology", "redteam", "--wave-max-items", "1",
            ])
            self.assertEqual(len(res_f11["qa2_waves"]), 2)
            self.assertTrue(all(w["item_count"] <= 1 for w in res_f11["qa2_waves"]))

            # F18: Negative-space probe uses repo chapter parser (handles "*** Chương 1: ...") and fails closed on missing chapter
            (bd / "Reader_CURRENT.txt").write_text(
                "*** Chương 1: Sơ ngộ\n\nNội dung chương 1.\n\nChương 2: Ám lưu\n\nNội dung chương 2.\n\nChương 3: Phong khởi\n\nNội dung chương 3.\n",
                encoding="utf-8",
            )
            res_f18, _ = batch._dispatch([
                "--workspace", str(ws), "build-review-pkg",
                "--novel", novel, "--batch", bid,
                "--items", str(two_h_p), "--out-dir", str(bd / "staging" / "pkg_f18"),
                "--review-topology", "redteam", "--negative-space-chapters", "1",
            ])
            ns_doc = json.loads((bd / "staging" / "pkg_f18" / "qa2_negative_space.json").read_text(encoding="utf-8"))
            self.assertIn("Nội dung chương 1", ns_doc["samples"][0]["reader_excerpt"])
            with self.assertRaises(cm.NWUError) as ctx_ns:
                batch._dispatch([
                    "--workspace", str(ws), "build-review-pkg",
                    "--novel", novel, "--batch", bid,
                    "--items", str(two_h_p), "--out-dir", str(bd / "staging" / "pkg_f18_miss"),
                    "--review-topology", "redteam", "--negative-space-chapters", "99",
                ])
            self.assertEqual(ctx_ns.exception.code, "NEGATIVE_SPACE_CHAPTER_MISSING")

            # F17: check-egress-consent fails closed on malformed existing binding (non-list archived_bindings)
            src_orig = nd / "SOURCE" / "ORIGINAL" / "ch1_5.txt"
            src_sha = cm.sha256_file(src_orig)
            consent_p = nd / "staging" / "egress_consent.json"
            consent_p.parent.mkdir(parents=True, exist_ok=True)
            consent_p.write_text(json.dumps({
                "schema_version": 1, "novel_id": novel, "approved": True, "service": "nlm",
                "approved_at": "2026-12-10T00:00:00Z", "purpose": "test",
                "allowed_files": [{"relpath": "SOURCE/ORIGINAL/ch1_5.txt", "sha256": src_sha}],
            }), encoding="utf-8")
            bad_bind = nd / "staging" / "bad_bind.json"
            bad_bind.write_text(json.dumps({"novel_id": novel, "service": "nlm", "archived_bindings": 1}), encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx_eb:
                integrity._dispatch([
                    "--workspace", str(ws), "check-egress-consent",
                    "--novel", novel, "--service", "nlm",
                    "--files", str(src_orig),
                    "--write-binding", str(bad_bind),
                ])
            self.assertEqual(ctx_eb.exception.code, "INVALID_EXISTING_EGRESS_BINDING")

            # F4 + F5: --attach-session --work-order-id filters by work_order_id AND guards attempt on multi-chunk replace
            (bd / "STYLE.yaml").write_text("voice: neutral\n", encoding="utf-8")
            (bd / "BATCH_GLOSSARY.json").write_text(json.dumps({"terms": []}), encoding="utf-8")
            (bd / "RAW0.txt").unlink(missing_ok=True)
            src_sha_w3 = cm.sha256_file(bd / "SOURCE_CLEAN.txt")
            sty_sha_w3 = cm.sha256_file(bd / "STYLE.yaml")
            bg_sha_w3 = cm.sha256_file(bd / "BATCH_GLOSSARY.json")
            mg_sha_w3 = cm.sha256_file(nd / "MASTER_GLOSSARY.json")
            ddir = bd / "deliveries"
            ddir.mkdir(parents=True, exist_ok=True)
            bs = json.loads((bd / "BATCH_STATE.json").read_text(encoding="utf-8"))
            (ddir / "d1_receipt.json").write_text(json.dumps({
                "schema_version": 1, "novel_id": novel, "edition_id": bs["edition_id"], "batch_id": bid, "delivery_id": "d1",
                "verified_pass": True, "status": "PASS", "verdict": "PASS", "lineage_proven": True, "master_sha256": mg_sha_w3,
                "source_clean_sha": src_sha_w3, "batch_glossary_sha": bg_sha_w3, "style_yaml_sha": sty_sha_w3,
                "w3_lane": "agent_direct", "w3_adapter": "tbl",
                "delivered_files": {
                    "SOURCE_CLEAN.txt": {"sha256": src_sha_w3},
                    "STYLE.yaml": {"sha256": sty_sha_w3},
                    "BATCH_GLOSSARY.json": {"sha256": bg_sha_w3},
                },
            }, indent=2), encoding="utf-8")
            bs["delivery_id"] = "d1"
            bs["w3_adapter"] = "tbl"
            bs["source_clean_sha"] = src_sha_w3
            bs["style_yaml_sha"] = sty_sha_w3
            bs["batch_glossary_sha"] = bg_sha_w3
            bs["master_sha256"] = mg_sha_w3
            bs["lineage_proven"] = True
            bs.setdefault("lifecycle_flags", {})["file_ready"] = True
            bs["lifecycle_flags"]["batch_effective"] = True
            bs["raw0_sha"] = None
            bs["w3_lane_generation"] = 1
            bs["w3_chunks"] = [
                {"chunk_id": "chunk_001", "chapters": [1], "status": "claimed", "attempt_id": 1, "lane_generation": 1, "work_order_id": "wo1", "worker_session_ref": None},
                {"chunk_id": "chunk_002", "chapters": [2], "status": "claimed", "attempt_id": 2, "lane_generation": 1, "work_order_id": "wo1", "worker_session_ref": "live_ref"},
            ]
            (bd / "BATCH_STATE.json").write_text(json.dumps(bs, indent=2), encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx_f4:
                batch._dispatch([
                    "--workspace", str(ws), "w3-next", "--novel", novel, "--batch", bid,
                    "--session", "s_main", "--attach-session", "--work-order-id", "wo1", "--session-ref", "stale_ref",
                ])
            self.assertEqual(ctx_f4.exception.code, "ATTEMPT_ID_REQUIRED_TO_REPLACE_SESSION", ctx_f4.exception.message)
            # Confirm chunk_001 was NOT mutated before failing on chunk_002!
            bs_after = json.loads((bd / "BATCH_STATE.json").read_text(encoding="utf-8"))
            self.assertIsNone(bs_after["w3_chunks"][0]["worker_session_ref"])

            # F3 regression: corrupt qa2_waves in v2 review_pkg_manifest.json fails closed inside check_a51_gate
            (bd / "QA_LEDGER.jsonl").write_text("", encoding="utf-8")
            mf_f11 = bd / "staging" / "pkg_f11" / "review_pkg_manifest.json"
            mdoc = json.loads(mf_f11.read_text(encoding="utf-8"))
            mdoc["qa2_waves"] = [{"review_package_sha256": "bad"}]
            mf_f11.write_text(json.dumps(mdoc), encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx_f3:
                cm.check_a51_gate(ws, nd, bd)
            viols_f3 = (ctx_f3.exception.details or {}).get("violations") or []
            self.assertEqual(ctx_f3.exception.code, "A51_GATE_BLOCKED")
            self.assertTrue(any("A51_QA2_WAVES_INVALID" in v for v in viols_f3), viols_f3)


if __name__ == "__main__":
    unittest.main()
