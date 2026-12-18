"""Ordinary uses and aliases need separate examination."""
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


class TermLocusTests(unittest.TestCase):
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
        res_s, _ = batch._dispatch(["--workspace", str(ws), "start", "--novel", novel, "--range", "1-3"])
        bid = res_s["batch_id"]
        bd = nd / "batches" / bid
        batch._dispatch(["--workspace", str(ws), "check-source", "--build-map", "--novel", novel, "--batch", bid, "--source", str(src)])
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

