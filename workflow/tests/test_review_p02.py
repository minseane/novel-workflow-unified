"""P0.2 / §3 W3 / §4 / §8 A4 & A5 coverage for NWU: radar, reader, delta-from, family scan, spacing/quotes, export."""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

from workflow.helpers import _common as cm
from workflow.helpers import batch, export, guarded_patch, integrity, radar, review

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _ns(**kw):
    return Namespace(**kw)


def _init_novel(ws: Path, novel_id: str = "P02_DEMO", *, hako_prefix: str = "*** ",
                blank_line_policy: str = "single_blank_between_paragraphs") -> Path:
    if not (ws / "workflow" / "schemas").is_dir():
        shutil.copytree(_REPO_ROOT / "workflow" / "schemas", ws / "workflow" / "schemas")
    nd = ws / "novels" / novel_id
    for sub in ("SOURCE/ORIGINAL", "batches", "history", "exports"):
        (nd / sub).mkdir(parents=True, exist_ok=True)
    profile = {
        "schema_version": 1,
        "novel_id": novel_id,
        "display_title": novel_id,
        "source_authority_state": "PINNED_PRIMARY",
        "primary_edition_id": "RAW_DEFAULT",
        "editions": [{"edition_id": "RAW_DEFAULT", "label": "Default", "source_relpath": "SOURCE/ORIGINAL/", "status": "PRIMARY"}],
        "source_encoding": "utf-8",
        "source_eol": "LF",
        "trailing_eol": True,
        "blank_line_policy": blank_line_policy,
        "coord_mode": "absolute_line",
        "chapter_heading_regex": r"^第[0-9一二三四五六七八九十百千万零两]+章(?:\s+.*)?$",
        "false_heading_guards": [],
        "reader_prefix_rule": {
            "reader_has_triple_star_prefix": False,
            "hako_prefix": hako_prefix,
            "distinguish_reader_vs_hako_by_prefix_alone": False,
        },
        "author_note_policy": {
            "strip_for_hako": False,
            "separator_patterns": [r"^PS[:：]"],
            "preserve_in_full_reader": True,
        },
        "q1_editorial_allowed": False,
        "legacy_source_inventory_ref": None,
        "notes": "P0.2 test novel",
    }
    cm.atomic_write_json(nd / "NOVEL_PROFILE.json", profile)
    cm.atomic_write_json(nd / "ACTIVE_BATCHES.json", {
        "schema_version": 1, "novel_id": novel_id, "updated_at": None, "active_batches": [],
    })
    cm.atomic_write_json(nd / "MASTER_GLOSSARY.json", {
        "schema_version": 2,
        "updated_at": "2026-01-01T00:00:00Z",
        "novel_id": novel_id,
        "terms": [],
    })
    cm.atomic_write_json(nd / "CAST_RELATIONS.json", {
        "schema_version": 1,
        "novel_id": novel_id,
        "relations": [],
    })
    (nd / "CANON_STYLE.md").write_text("# Canon\nKeep tone consistent.\n", encoding="utf-8")
    (nd / "DOMAIN_ERRORS_AND_LORE.md").write_text("# Lore\n", encoding="utf-8")
    (nd / "NEGATIVE_KEEP.jsonl").write_text("", encoding="utf-8")
    return nd


def _init_batch(nd: Path, batch_id: str, chapters: list[int], source: str, raw0: str,
                *, reader: str | None = None, origin: str = "w3_direct",
                w3_merged_sha: str | None = "a" * 64) -> Path:
    bd = nd / "batches" / batch_id
    for sub in ("staging", "history", "exports"):
        (bd / sub).mkdir(parents=True, exist_ok=True)
    src_bytes = source.encode("utf-8")
    raw_bytes = raw0.encode("utf-8")
    (bd / "SOURCE_CLEAN.txt").write_bytes(src_bytes)
    (bd / "RAW0.txt").write_bytes(raw_bytes)
    if reader is not None:
        (bd / "Reader_CURRENT.txt").write_bytes(reader.encode("utf-8"))
    state = {
        "schema_version": 1,
        "novel_id": nd.name,
        "batch_id": batch_id,
        "edition_id": "RAW_DEFAULT",
        "stage": "W4",
        "chapter_range": {"start": chapters[0], "end": chapters[-1]},
        "active_chapters": chapters,
        "excluded_chapters": [],
        "title_only": [],
        "source_clean_sha": cm.sha256_bytes(src_bytes),
        "raw0_origin": origin,
        "updated_at": "2026-01-01T00:00:00Z",
    }
    if w3_merged_sha:
        state["w3_merged_sha"] = w3_merged_sha
    cm.atomic_write_json(bd / "BATCH_STATE.json", state)
    return bd


class TestP02ReviewRadarExport(unittest.TestCase):
    def test_estimate_union_is_local_to_each_group(self):
        from unittest.mock import patch
        items = [dict(chapter_id=c,line=i,keep=f"text {i}") for c in [1,2] for i in [1,2]]
        scenes = {c:dict(target_context=["[L1] text 1","[L2] text 2","[L3] reply"]) for c in [1,2]}
        packet = dict(items=items,chapters=scenes)
        anchors = [[(10,"common line"),(11,"answer")],[(11,"answer"),(12,"next")]]*2
        with patch.object(review,"QA_ITEMS",2):
            groups = review._review_groups(packet,anchors)
        self.assertEqual(len(groups),2)
        for view,refs in groups:
            body = review.review_text(view,refs)
            self.assertEqual(body.count("[ESTIMATED SOURCE]"),2)
            for clue in ("[L10] common line","[L11] answer","[L12] next","[L3] reply","text 1","text 2"):
                self.assertEqual(body.count(clue),1)

    def test_watchlist_fallback_is_per_occurrence(self):
        detail = dict(source_line=5,line_occurrences=2,target_present_in_reader=False,
                      target_unlocated=True,additional_anchors=[
                          dict(source_line=6,occurrences=1,anchor="L1"),
                          dict(source_line=7,occurrences=1,anchor="L2",target_unlocated=True)])
        hit = dict(kind="watchlist_hit",chapter_id=9,anchor="L1",detail=detail)
        text = cm._reading_radar(hit)
        self.assertIn("S5×2 · chưa định vị đích, mở C9",text)
        self.assertIn("S6×1 · L1",text)
        self.assertIn("S7×1 · chưa định vị đích, mở C9",text)
        self.assertEqual(hit["anchor"],"L1")

    def test_visible_markers_and_game_tags(self):
        for tag in ("[UNCLEAR: 暗杀]", "[đoạn này nguồn OCR hỏng nặng]", "【原文缺失】",
                    "［原文判読不能］", "[원문 판독 불가]", "[thiếu nguồn]", "[corrupted source]"):
            self.assertTrue(cm.find_editorial_placeholders("Title\n" + tag), tag)
        self.assertFalse(cm.find_editorial_placeholders(
            "[OCR enabled] [Hệ thống: đã mở khóa OCR] 【原文阅读奖励】［OCRスキル獲得］ [원문 보기]"))

    def test_direct_blocks_manual_warns_even_on_noop(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            nd = _init_novel(ws)
            text = "Chương 1: Một\n\n[UNCLEAR: ...] Cô gái đứng bên cửa đợi người bạn của mình trở về.\n"
            bd = _init_batch(nd, "C1", [1], "第1章 一\n她在门口等朋友。\n", text,
                             origin="manual", w3_merged_sha=None)
            (nd/"CHAPTER_MAP.csv").write_bytes(cm.serialize_chapter_map([]))
            incoming = bd/"staging/incoming.txt"
            (bd/"RAW0.txt").rename(incoming)
            args = _ns(novel=nd.name,batch=bd.name,origin="w3_direct",raw0=str(incoming))
            with self.assertRaisesRegex(cm.NWUError,"EDITORIAL_PLACEHOLDER"):
                integrity.cmd_intake_raw0(ws,args)
            args.origin = "manual"
            for _ in range(2):
                result = integrity.cmd_intake_raw0(ws,args)
                self.assertEqual(result["warnings"][0]["line_samples"],[3])
            self.assertEqual(result["status"],"NOOP")
            self.assertEqual((bd/"RAW0.txt").read_bytes(),incoming.read_bytes())

    def test_direct_reader_and_accept_cannot_publish_markers(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            nd = _init_novel(ws)
            text = "Chương 1: Một\nAlpha.\n"
            bd = _init_batch(nd, "C1", [1], "第1章 一\n内容。\n", text, reader=text)
            args = dict(novel=nd.name, batch=bd.name)
            patch = bd / "staging" / "bad.json"
            bad = "[UNCLEAR: 猫]"
            patch.write_text(json.dumps({"edits":[dict(chapter_id=1,line=2,before="Alpha.",after=bad)]}),encoding="utf8")
            for preview in (True, False):
                with self.assertRaisesRegex(cm.NWUError, "EDITORIAL_PLACEHOLDER"):
                    guarded_patch.cmd_apply_reader(ws, _ns(**args, subcommand="apply-reader", chapters=None,
                        draft=False, reader=None, out=None, edition=None, patch_file=str(patch),
                        stdin=False, check_only=preview, chapter=None, before=None, after=None,
                        previous=None, next=None, delete_line=False))
            review.run(ws, _ns(**args,subcommand="begin-w4",reopen=False,chapters=None))
            draft = bd / "staging/W4.txt"
            draft.write_bytes(text.replace("Alpha.",bad).encode())
            with self.assertRaisesRegex(cm.NWUError, "EDITORIAL_PLACEHOLDER"):
                review.run(ws, _ns(**args,subcommand="accept-w4",accept=cm.sha256_file(draft)))
            self.assertEqual((bd / "Reader_CURRENT.txt").read_bytes(),text.encode())

    def test_rolling_checkpoint_revert_and_reopened_family(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            nd = _init_novel(ws)
            text = "Chương 1: Một\r\nMajor here.\r\nEnd.\r\nMajor here.\r\n"
            bd = _init_batch(nd,"C1",[1],"第1章 一\n少校。\n结束。\n少校。\n",text,reader=text)
            args = dict(novel=nd.name,batch=bd.name)
            review.run(ws, _ns(**args,subcommand="begin-w4",reopen=False,chapters=None))
            d = bd / "staging"
            draft, meta, keep = d/"W4.txt", d/"W4.json", d/"keep.json"
            def build(name, sha=None, lines=(), chapters=None):
                keep.write_text(json.dumps([dict(chapter_id=1,line=n) for n in lines]),encoding="utf8")
                return review.run(ws,_ns(**args,subcommand="build-review-pkg",delta_from=sha,
                    keep=str(keep),debug_json=False,full_scenes=False,out_dir=str(d/name),chapters=chapters,json=True))
            first = build("full",lines=[2,4])
            draft.write_bytes(text.replace("Major","Captain",1).encode())
            second = build("d1",first["candidate_sha"])
            self.assertEqual(second["changes"],1)
            self.assertIn("Delta baseline = prior candidate SHA",Path(second["read_parts"][0]).read_text("utf8"))
            self.assertIn("Chương không đổi · C1",Path(first["diff_report"]).read_text("utf8"))
            self.assertEqual(second["keep"],0)
            mark = cm.read_json_file(meta)["review_mark"]
            self.assertEqual([k["line"] for k in mark["keep"]],[4])
            self.assertEqual(mark["sha"],second["candidate_sha"])
            self.assertEqual(build("reopen",mark["sha"],[4])["remaining_in_batch"],1)
            draft.write_bytes(text.encode())
            third = build("d2",mark["sha"])
            self.assertEqual(third["remaining_in_batch"],1)
            self.assertEqual(cm.read_json_file(meta)["review_mark"]["hunks"],[])
            self.assertEqual(build("nochange",third["candidate_sha"])["changes"],0)
            # A user edit after the last QA must not leave a stale report.
            draft.write_bytes(text.replace("Major","General",1).encode())
            frozen = {f:f.read_bytes() for f in (draft,meta,bd/"Reader_CURRENT.txt",bd/"BATCH_STATE.json") if f.exists()}
            def render(notes=None,out=None):
                return review.run(ws,_ns(**args,subcommand="render-report",report_notes=notes,out_dir=out))
            data=render()
            note=d/"reason.json"
            key=data.pop("keys")[0]
            key.update(group="Editing",reason="PRIVATE217")
            for bad in [dict(data,basis_sha="f"*64),dict(data,candidate_sha="f"*64),
                        dict(data,notes=[key,key]),dict(data,notes=[dict(key,chapter_id=99)])]:
                note.write_text(json.dumps(bad),encoding="utf8")
                with self.assertRaises(cm.NWUError):
                    render(str(note),str(d/"bad"))
                self.assertFalse((d/"bad").exists())
            note.write_text(json.dumps(data),encoding="utf8")
            self.assertEqual(len(render(str(note),str(d/"partial"))["missing_keys"]),1)
            note.write_text(json.dumps(dict(data,notes=[key])),encoding="utf8")
            for folder in [d/"full"/"out",bd/"outside",d/"partial"]:
                with self.assertRaises(cm.NWUError):
                    render(str(note),str(folder))
            out=render(str(note),str(d/"human"))
            self.assertFalse(out["missing_keys"])
            self.assertIn("PRIVATE217",Path(out["diff_report"]).read_text("utf8"))
            self.assertEqual(frozen,{f:f.read_bytes() for f in frozen})
            # Exercise a later blind package without advancing the last reviewed mark.
            review.run(ws,_ns(**args,subcommand="build-review-pkg",delta_from=None,
                       keep=None,debug_json=True,full_scenes=False,out_dir=str(d/"later"),chapters=None,json=True))
            self.assertEqual(meta.read_bytes(), frozen[meta])
            self.assertNotIn(b"PRIVATE217",meta.read_bytes())
            for name in ("full","d1","later"):
                for file in (d/name).rglob("*"):
                    if file.is_file():
                        self.assertNotIn(b"PRIVATE217",file.read_bytes())
            result=review.run(ws,_ns(**args,subcommand="accept-w4",accept=cm.sha256_file(draft)))
            report=Path(result["diff_report"]).read_text("utf8")
            self.assertIn("**General** here.",report)
            self.assertIn("KEEP C1 · Major here.",report)
            self.assertNotIn("General",Path(third["diff_report"]).read_text("utf8"))
            self.assertEqual((bd/"Reader_CURRENT.txt").read_bytes(),text.replace("Major","General",1).encode())

    def test_family_owner_keeps_outside_hits_and_flat_context(self):
        from unittest.mock import patch
        items = [dict(chapter_id=n,before="Blue\n",after="Red\n",before_line=n,after_line=n) for n in (2,3)]
        packet = dict(items=items,chapters={n:dict(target_context=[f"[L{n}] Red",f"[L{n+1}] Red"]) for n in (2,3)},
                      remaining_in_batch=[dict(first_chapter=2,before="Blue",after="Red",lines=[(1,1)])])
        with patch.object(review,"QA_ITEMS",1):
            views = review._review_groups(packet,["a","b"])
        self.assertEqual([len(v.get("remaining_in_batch",[])) for v,_ in views],[1,0])
        body = review.review_text(*views[0])
        self.assertEqual(body,review.review_text(*views[0]))
        self.assertNotIn("[L2] Red",body)
        self.assertIn("[L3] Red",body)
        self.assertEqual(len(packet["chapters"][2]["target_context"]),2)

    def test_delta_keeps_short_address_without_flooding_reader(self):
        from types import SimpleNamespace
        changes = [dict(chapter_id=1,after_line=i,before=x,after=y)
                   for i,(x,y) in enumerate([("the","radio"),("and","not"),("ngài","cô")],1)]
        _,hits = review.patch_signals(changes,{2:SimpleNamespace(start_line=9,raw_bytes=("the and ngài\n"*420).encode())})
        self.assertEqual([h["before"] for h in hits],["ngài"])
        text = review.review_text(dict(chapters={},items=[],remaining_in_batch=hits))
        self.assertIn('"total_hits":420',text)
        self.assertLess(max(map(len,text.splitlines())),500)
        self.assertEqual(hits[0]["lines"][-1],(2,428))

    def test_delta_from_two_pass_keep_relocation_net_family_and_errors(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            nd = _init_novel(ws)
            src = (
                "第1章 一\n小队出发。\n小队队长点头。\n"
                "第2章 二\n少校说不行。\n保持原句。\n少校离开。\n少校回头。\n"
                "第3章 三\n小队抵达。\n普通句子。\n"
            )
            rdr = (
                "Chương 1: Một\nTiểu đội xuất phát.\nTiểu đội trưởng gật đầu.\n"
                "Chương 2: Hai\nMajor nói không được.\nGiữ nguyên dòng này.\nMajor rời đi.\nMajor quay lại.\n"
                "Chương 3: Ba\nTiểu đội đã tới.\nCâu bình thường.\n"
            )
            bd = _init_batch(nd, "C1_3", [1, 2, 3], src, rdr, reader=rdr)
            (bd / "staging" / "W3_HANDOFF.md").write_text("- [ ] Kiểm lại chức danh Major\n", encoding="utf-8")
            (bd / "staging" / "w3_newterms_merged.json").write_text(
                json.dumps({"terms": [{"source": "小队", "target": "Trung đội", "category": "org"}],
                            "check": [{"signals": [{"check": "unbalanced quotes"}]}]}),
                encoding="utf-8",
            )

            # begin-w4 returns handoff_files, w3_newterms_summary, open_questions
            b_res = review.run(ws, _ns(subcommand="begin-w4", novel=nd.name, batch=bd.name, reopen=False, chapters=None))
            self.assertTrue(any("W3_HANDOFF.md" in p for p in b_res["handoff_files"]))
            self.assertEqual(b_res["w3_newterms_summary"].get("org"), 1)
            self.assertEqual(b_res["w3_newterms_summary"].get("check/unbalanced quotes"), 1)
            self.assertTrue(any("Major" in q["text"] for q in b_res["open_questions"]))

            # Pass 1: patch C3 ("Tiểu đội" -> "Trung đội") via apply-reader; check preview == write signals & reverse family hit in C1!
            patch1 = bd / "staging" / "p1.json"
            patch1.write_text(json.dumps({
                "edits": [{"chapter_id": 3, "line": 10, "before": "Tiểu đội đã tới.", "after": "Trung đội đã tới."}]
            }), encoding="utf-8")
            args_p1 = _ns(subcommand="apply-reader", novel=nd.name, batch=bd.name, draft=True, reader=None, out=None,
                          edition=None, patch_file=str(patch1), stdin=False, check_only=True,
                          chapter=None, before=None, after=None, previous=None, next=None, delete_line=False)
            prev1 = guarded_patch.cmd_apply_reader(ws, args_p1)
            args_p1.check_only = False
            wri1 = guarded_patch.cmd_apply_reader(ws, args_p1)
            self.assertEqual(prev1["batch_remaining_hits"], wri1["batch_remaining_hits"])
            # Reverse search from C3 finds earlier unchanged C1 lines 2 & 3 (compound "Tiểu đội trưởng")!
            rem_lines = {tuple(x) for h in wri1["batch_remaining_hits"] for x in h["lines"]}
            self.assertIn((1, 2), rem_lines)
            self.assertIn((1, 3), rem_lines)

            # Full review #1 with KEEP on C2 line 6 (no edits in C2 yet -> KEEP-only chapter included!)
            keep_file = bd / "staging" / "keep.json"
            keep_file.write_text(json.dumps([{"chapter_id": 2, "line": 6, "text": "Giữ nguyên dòng này."}]), encoding="utf-8")
            pkg1 = review.run(ws, _ns(subcommand="build-review-pkg", novel=nd.name, batch=bd.name,
                                      out_dir=str(bd / "staging" / "pkg1"), keep=str(keep_file),
                                      delta_from=None, debug_json=False, full_scenes=False, chapters=None, json=True))
            self.assertEqual(pkg1["json_bytes"], 0)
            self.assertGreater(pkg1["reading_bytes"], 0)
            self.assertFalse((bd / "staging" / "pkg1" / "independent.json").exists())
            self.assertTrue((bd / "staging" / "pkg1" / "w4_diff_report.md").is_file())
            self.assertEqual(pkg1["required_chapters"], [2, 3])
            self.assertGreaterEqual(pkg1["remaining_in_batch"], 1)
            sha1 = pkg1["candidate_sha"]
            sliced = review.run(ws, _ns(subcommand="build-review-pkg", novel=nd.name, batch=bd.name,
                out_dir=str(bd / "staging" / "part"), keep=str(keep_file), delta_from=None,
                debug_json=False, full_scenes=False, chapters="2", json=True))
            self.assertEqual(sliced["remaining_in_batch"],0)
            self.assertEqual(sliced["unassigned_remaining_in_batch"][0]["first_chapter"],3)
            self.assertIn((1,2),sliced["unassigned_remaining_in_batch"][0]["lines"])


            # Partial/debug build must NOT overwrite review_mark!
            _ = review.run(ws, _ns(subcommand="build-review-pkg", novel=nd.name, batch=bd.name,
                                   out_dir=str(bd / "staging" / "pkg1_dbg"), keep=str(keep_file),
                                   delta_from=None, debug_json=True, full_scenes=False, chapters=None, json=True))
            self.assertTrue((bd / "staging" / "pkg1_dbg" / "independent.json").is_file())
            self.assertEqual(cm.read_json_file(bd / "staging" / "W4.json")["review_mark"]["sha"], sha1)

            # Pass 2: insert a line in C2 (shifting KEEP from L6 -> L7!) + change first "Major" -> "Thiếu tá"
            draft = bd / "staging" / "W4.txt"
            d_txt = draft.read_bytes().decode("utf-8")
            d_txt = d_txt.replace("Major nói không được.\n", "Chèn dòng mới.\nThiếu tá nói không được.\n", 1)
            draft.write_bytes(d_txt.encode("utf-8"))

            # Delta review from sha1: only Pass 2 changes in delta items, KEEP auto-relocated to L7 (no duplicate!),
            # Earlier, untouched families stay in the full review only.
            # Relocated saved L6 and the explicit current L7 without text refer to the same KEEP.
            keep_file.write_text(json.dumps([{"chapter_id": 2, "line": 7}]), encoding="utf-8")
            pkg2 = review.run(ws, _ns(subcommand="build-review-pkg", novel=nd.name, batch=bd.name,
                                      out_dir=str(bd / "staging" / "pkg2_delta"), keep=str(keep_file),
                                      delta_from=sha1, debug_json=True, full_scenes=False, chapters=None, json=True))
            self.assertEqual(pkg2["delta_from"], sha1)
            self.assertEqual(pkg2["keep"], 1)
            pkt2 = cm.read_json_file(bd / "staging" / "pkg2_delta" / "independent.json")
            # Delta items only touch C2 (not Pass 1's C3!)
            self.assertEqual(sorted({x["chapter_id"] for x in pkt2["items"]}), [2])
            keep_item = [x for x in pkt2["items"] if "keep" in x][0]
            self.assertEqual(keep_item["line"], 7)
            # Earlier, untouched families stay in the full review only.
            rem2 = {tuple(pt) for h in pkt2["remaining_in_batch"] for pt in h["lines"]}
            self.assertNotIn((1, 2), rem2)
            self.assertIn((2, 8), rem2)
            self.assertIn((2, 9), rem2)
            # Final w4_diff_report compares original baseline -> final draft (includes BOTH C2 and C3!)
            rep_txt = Path(pkg2["diff_report"]).read_text(encoding="utf-8")
            self.assertIn("C3", rep_txt)
            self.assertIn("C2", rep_txt)
            self.assertIn("Khối sửa ròng · 2 · Số chương sửa · 2", rep_txt)

            # Negative: wrong delta-from SHA fails closed
            with self.assertRaises(cm.NWUError):
                review.run(ws, _ns(subcommand="build-review-pkg", novel=nd.name, batch=bd.name,
                                   out_dir=str(bd / "staging" / "pkg_bad_sha"), keep=None,
                                   delta_from="0" * 64, debug_json=False, full_scenes=False, chapters=None, json=True))

            # Negative: tampered checkpoint hunk bounds fail closed
            bad_info = {"review_mark": {"sha": sha1, "hunks": [{"before_line": 0, "before": "", "after": "X\n"}]}}
            with self.assertRaises(cm.NWUError):
                review._reconstruct(rdr.encode("utf-8"), bad_info, sha1, cm.load_novel_profile(ws, nd))

            # Negative: ambiguous KEEP fails closed
            dup_keep = bd / "staging" / "dup_keep.json"
            dup_keep.write_text(json.dumps([{"chapter_id": 2, "line": 6, "text": "Giữ nguyên dòng này."}]), encoding="utf-8")
            # Duplicate line in C2 specifically:
            draft.write_bytes(d_txt.replace("Major quay lại.\n", "Giữ nguyên dòng này.\nMajor quay lại.\n", 1).encode("utf-8"))
            with self.assertRaises(cm.NWUError):
                review.run(ws, _ns(subcommand="build-review-pkg", novel=nd.name, batch=bd.name,
                                   out_dir=str(bd / "staging" / "pkg_ambig"), keep=str(dup_keep),
                                   delta_from=None, debug_json=False, full_scenes=False, chapters=None, json=True))

            # Restore draft, tamper 1 byte -> accept-w4 with old SHA MUST fail!
            draft.write_bytes((d_txt + " ").encode("utf-8"))
            with self.assertRaises(cm.NWUError):
                review.run(ws, _ns(subcommand="accept-w4", novel=nd.name, batch=bd.name,
                                   accept=pkg2["candidate_sha"], reason=None))

            # Restore exact reviewed bytes -> accept-w4 succeeds!
            draft.write_bytes(d_txt.encode("utf-8"))
            acc = review.run(ws, _ns(subcommand="accept-w4", novel=nd.name, batch=bd.name,
                                     accept=pkg2["candidate_sha"], reason=None))
            self.assertEqual(Path(acc["reader"]).read_bytes().decode("utf-8"), d_txt)

    def test_patch_signals_boundaries_and_cast_distant_dialogue_and_mech_grouping(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            nd = _init_novel(ws)
            # Distant CAST dialogue: Haru & Helios at top of C1, Tajima & Helios 50 lines later!
            filler_src = "".join(f"旁白第{i}行。\n" for i in range(1, 51))
            filler_dst = "".join(f"Dòng dẫn thứ {i}.\n" for i in range(1, 51))
            src = f"第1章 远距\n田岛看向赫利俄斯。\n{filler_src}赫利俄斯说不行。\n"
            rdr = f"Chương 1: Xa\nTajima nhìn về phía Helios.\n{filler_dst}Helios nói không được.\n"
            bd = _init_batch(nd, "C1_1", [1], src, rdr, reader=rdr)
            cm.atomic_write_json(nd / "MASTER_GLOSSARY.json", {
                "schema_version": 2, "updated_at": "2026-01-01T00:00:00Z", "novel_id": nd.name,
                "terms": [
                    {"canonical_id": "T1", "source": "田岛", "target": "Tajima", "category": "entity.character", "decision_status": "approved"},
                    {"canonical_id": "T2", "source": "赫利俄斯", "target": "Helios", "category": "entity.character", "decision_status": "approved"},
                ],
            })
            edge = {"id": "e_th", "from": {"ids": ["T1"]}, "to": {"ids": ["T2"]}, "from_ch": 1, "through_ch": 1, "call": "Anh"}
            cm.atomic_write_json(nd / "CAST_RELATIONS.json", {"schema_version": 1, "novel_id": nd.name, "relations": [edge]})

            review.run(ws, _ns(subcommand="begin-w4", novel=nd.name, batch=bd.name, reopen=False, chapters=None))
            draft = bd / "staging" / "W4.txt"
            draft.write_bytes(rdr.replace("Helios nói không được.", "Helios nói được.").encode("utf-8"))
            pkg = review.run(ws, _ns(subcommand="build-review-pkg", novel=nd.name, batch=bd.name,
                                     out_dir=str(bd / "staging" / "pkg_cast"), keep=None,
                                     delta_from=None, debug_json=True, full_scenes=False, chapters=None, json=True))
            pkt = cm.read_json_file(bd / "staging" / "pkg_cast" / "independent.json")
            self.assertEqual(pkt["chapters"]["1"]["relations"], [edge])

            # patch_signals: deleted phrase (~20% drop), negation, numbers, quotes, new repetition, boundary check, expansion skip
            after_map = {
                1: SimpleNamespace(start_line=1, raw_bytes=(
                    "Chương 1: Test\nAlpha Squadron chạy đi.\nTiểu đội 1 sẵn sàng.\nAlpha Squad đứng yên.\n"
                ).encode("utf-8"))
            }
            items = [
                {"chapter_id": 1, "before_line": 2, "after_line": 2,
                 "before": "Alpha Squad chạy thật nhanh về phía trước 10 km nhưng không dừng lại \"được\".\n",
                 "after": "Beta Team chạy thật nhanh 20 km nhưng đã đã dừng lại được.\n"},
                {"chapter_id": 1, "before_line": 3, "after_line": 3,
                 "before": "Đội 1 sẵn sàng.\n",
                 "after": "Tiểu đội 1 sẵn sàng.\n"},
            ]
            sigs, rem = review.patch_signals(items, after_map)
            kinds = {s["check"] for s in sigs}
            for expected in ("numbers or units", "quotes or brackets", "negation", "deleted phrase", "new repetition"):
                self.assertIn(expected, kinds)
            # "Alpha Squad" matches L4 ("Alpha Squad đứng yên.") but NOT L2 ("Alpha Squadron")!
            alpha_hits = [h["lines"] for h in rem if h["before"] == "Alpha Squad"]
            self.assertEqual(alpha_hits, [[(1, 4)]])
            # Expansion "Đội" -> "Tiểu đội" does NOT falsely flag L3 ("Tiểu đội 1")!
            doi_hits = [h["lines"] for h in rem if h["before"].casefold() == "đội"]
            self.assertEqual(doi_hits, [])

            # >=5 identical mechanical edits grouped in review_text preserving all coordinates & source anchors
            mech_items = [{"chapter_id": 1, "before": "Old\n", "after": "New\n", "before_line": i, "after_line": i}
                          for i in range(2, 7)]
            mech_packet = {"items": mech_items, "chapters": {1: {"target_context": ["[L2] New"]}}, "shared_terms": []}
            mech_sources = [f"Source [L{i}]: 旧" for i in range(2, 7)]
            rendered = review.review_text(mech_packet, mech_sources)
            self.assertIn("[CHANGE x5 · C1 L2 -> L2, C1 L3 -> L3, C1 L4 -> L4, C1 L5 -> L5, C1 L6 -> L6]", rendered)
            self.assertIn("C1 L6 -> L6: Source [L6]: 旧", rendered)

            # _safe_snippet never cuts inside words, combining marks, or 《ruby》 blocks
            ruby_line = "prefix ｜聖遺物《いぶつ》 middle text e\u0301 endword"
            snip = review._safe_snippet(ruby_line, pos=13, before=3, after=3)
            self.assertIn("｜聖遺物《いぶつ》", snip)
            snip_comb = review._safe_snippet("ab e\u0301 cd", pos=3, before=0, after=1)
            self.assertIn("e\u0301", snip_comb)

    def test_w4_verify_and_radar_main_only_and_w3_quotes_and_cjk_exempt(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            nd = _init_novel(ws)
            src = "第1章 A\n“甲。”\n第一行。\n第二行。\n第三行。\n第四行。\n"
            rdr = "Chương 1: A\n“Giáp “\nDòng một.\nDòng hai.\nDòng ba.\nDòng bốn.\n"
            bd = _init_batch(nd, "C1_1", [1], src, rdr, reader=rdr)
            review.run(ws, _ns(subcommand="begin-w4", novel=nd.name, batch=bd.name, reopen=False, chapters=None))
            draft_sha = cm.sha256_file(bd / "staging" / "W4.txt")

            # w4-verify: default has NO window.json, out points to read_parts[0], ±2 aligned lines
            v_ok = batch.cmd_slice_window(ws, _ns(novel=nd.name, batch=bd.name, chapters="1", mode="w4-verify",
                                                  out_dir=str(bd / "staging" / "v_ok"), radar=None, lines="4",
                                                  draft_sha=draft_sha, debug_json=False))
            self.assertEqual(v_ok["json_bytes"], 0)
            self.assertEqual(v_ok["out"], v_ok["read_parts"][0])
            self.assertFalse((bd / "staging" / "v_ok" / "window.json").exists())
            v_txt = Path(v_ok["read_parts"][0]).read_text(encoding="utf-8")
            self.assertIn("Source [L2]", v_txt)
            self.assertIn("[L4] Dòng hai.", v_txt)

            # w4-verify rejects stale SHA
            with self.assertRaises(cm.NWUError):
                batch.cmd_slice_window(ws, _ns(novel=nd.name, batch=bd.name, chapters="1", mode="w4-verify",
                                               out_dir=str(bd / "staging" / "v_bad"), radar=None, lines="4",
                                               draft_sha="0" * 64, debug_json=False))

            # Misaligned draft -> [ESTIMATED SOURCE] with ±5 window
            (bd / "staging" / "W4.txt").write_bytes((rdr + "Dòng thêm.\n").encode("utf-8"))
            sha_shift = cm.sha256_file(bd / "staging" / "W4.txt")
            v_est = batch.cmd_slice_window(ws, _ns(novel=nd.name, batch=bd.name, chapters="1", mode="w4-verify",
                                                   out_dir=str(bd / "staging" / "v_est"), radar=None, lines="4",
                                                   draft_sha=sha_shift, debug_json=False))
            self.assertIn("[ESTIMATED SOURCE]", Path(v_est["read_parts"][0]).read_text(encoding="utf-8"))

            # Quote balance catches wrong closing quote (“Giáp “ -> ““) and crossed nested quotes (“‘”’)
            self.assertTrue(integrity._bad_quote_balance("““"))
            self.assertTrue(integrity._bad_quote_balance("“‘”’"))
            self.assertFalse(integrity._bad_quote_balance("“‘’”"))
            q_warns = integrity._intake_quote_warnings([(1, src, rdr)])
            self.assertTrue(any(w["check"] == "unbalanced quotes" and w["paragraphs"] == [2] for w in q_warns))

            # Radar scan: main_only carries chapter_id=None, slice-window does NOT duplicate global hits
            rad_file = bd / "staging" / "rad.jsonl"
            rad_file.write_text(
                json.dumps({"candidate_id": "R1", "chapter_id": 1, "type": "strays"}) + "\n"
                + json.dumps({"candidate_id": "RG", "chapter_id": None, "type": "global_alert"}) + "\n",
                encoding="utf-8",
            )
            w_sem = batch.cmd_slice_window(ws, _ns(novel=nd.name, batch=bd.name, chapters="1", mode="w4-semantic",
                                                   out_dir=str(bd / "staging" / "sem_rad"), radar=str(rad_file),
                                                   lines=None, draft_sha=None, debug_json=True))
            w_pack = cm.read_json_file(Path(w_sem["out"]))
            self.assertEqual([r["candidate_id"] for r in w_pack["radar"]], ["R1"])

    def test_export_a5_empty_prefix_pure_scene_break_custom_and_20_plus_1(self):
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            # 1. Standard hako_prefix="*** ": pure *** -> * * * in hako_txt derivative ONLY; ****! raises AMBIGUOUS_CHAPTER_PREFIX
            nd = _init_novel(ws, "EXP_HAKO", hako_prefix="*** ")
            body_sb = "Chương 1: Khởi đầu\n\nĐoạn một.\n\n***\n\nĐoạn hai.\n"
            bd = _init_batch(nd, "C1_1", [1], "第1章 开\n一\n二\n", body_sb, reader=body_sb)
            res = export.cmd_w5_export(ws, _ns(novel=nd.name, batch=bd.name, chapters="1", edition=None,
                                               out_dir=str(bd / "exports" / "h1"), out_zip=None, publish_only=True,
                                               reader_only=False, publish_format="hako_txt", note_mode="keep",
                                               author_notes="auto", custom_template=None, hako_split_chapters=None,
                                               hako_range=None))
            hako_txt = Path(res["publish_path"]).read_text(encoding="utf-8")
            self.assertIn("*** Chương 1: Khởi đầu", hako_txt)
            self.assertIn("* * *", hako_txt)
            self.assertNotIn("\n***\n", hako_txt)
            # Reader_CURRENT.txt itself MUST remain untouched!
            self.assertIn("\n***\n", (bd / "Reader_CURRENT.txt").read_bytes().decode("utf-8"))

            # 2. ****! kept verbatim and rejected for hako_txt & custom with *** header
            body_profane = "Chương 1: Khởi đầu\n\n****!\n"
            (bd / "Reader_CURRENT.txt").write_bytes(body_profane.encode("utf-8"))
            with self.assertRaises(cm.NWUError) as ctx:
                export.cmd_w5_export(ws, _ns(novel=nd.name, batch=bd.name, chapters="1", edition=None,
                                             out_dir=str(bd / "exports" / "h2"), out_zip=None, publish_only=True,
                                             reader_only=False, publish_format="hako_txt", note_mode="keep",
                                             author_notes="auto", custom_template=None, hako_split_chapters=None,
                                             hako_range=None))
            self.assertEqual(ctx.exception.code, "AMBIGUOUS_CHAPTER_PREFIX")

            # Custom template with *** header: rejects ****! and rejects mixed headers
            tpl = nd / "custom_hako.json"
            tpl.write_text(json.dumps({
                "split_mode": "single_file",
                "chapter_header_template": "*** Chương {chapter}: {title}",
                "chapter_header_no_title_template": "Chương {chapter}",
            }), encoding="utf-8")
            with self.assertRaises(cm.NWUError) as ctx_c:
                export.cmd_w5_export(ws, _ns(novel=nd.name, batch=bd.name, chapters="1", edition=None,
                                             out_dir=str(bd / "exports" / "c1"), out_zip=None, publish_only=True,
                                             reader_only=False, publish_format="custom", note_mode="keep",
                                             author_notes="auto", custom_template=str(tpl), hako_split_chapters=None,
                                             hako_range=None))
            self.assertEqual(ctx_c.exception.code, "AMBIGUOUS_CHAPTER_PREFIX")

            # Mixed custom headers (Ch 1 has title -> ***, Ch 2 no title -> no ***) raises AMBIGUOUS_CHAPTER_PREFIX
            (bd / "Reader_CURRENT.txt").write_bytes("Chương 1: Có tựa\n\nNội dung 1.\n\nChương 2\n\nNội dung 2.\n".encode("utf-8"))
            with self.assertRaises(cm.NWUError) as ctx_mix:
                export.cmd_w5_export(ws, _ns(novel=nd.name, batch=bd.name, chapters="1-2", edition=None,
                                             out_dir=str(bd / "exports" / "c2"), out_zip=None, publish_only=True,
                                             reader_only=False, publish_format="custom", note_mode="keep",
                                             author_notes="auto", custom_template=str(tpl), hako_split_chapters=None,
                                             hako_range=None))
            self.assertEqual(ctx_mix.exception.code, "AMBIGUOUS_CHAPTER_PREFIX")

            # 3. Explicit empty hako_prefix="" is respected (neither prepends nor strips ***, nor blocks ***)
            nd_empty = _init_novel(ws, "EXP_EMPTY", hako_prefix="")
            bd_e = _init_batch(nd_empty, "C1_1", [1], "第1章 开\n一\n", body_profane, reader=body_profane)
            res_e = export.cmd_w5_export(ws, _ns(novel=nd_empty.name, batch=bd_e.name, chapters="1", edition=None,
                                                 out_dir=str(bd_e / "exports" / "e1"), out_zip=None, publish_only=True,
                                                 reader_only=False, publish_format="hako_txt", note_mode="keep",
                                                 author_notes="auto", custom_template=None, hako_split_chapters=None,
                                                 hako_range=None))
            out_e = Path(res_e["publish_path"]).read_text(encoding="utf-8")
            self.assertTrue(out_e.startswith("Chương 1: Khởi đầu"))
            self.assertIn("****!", out_e)

            # 4. Hako 20+1 chapters splits cleanly into 2 parts
            nd_21 = _init_novel(ws, "EXP_21", hako_prefix="*** ")
            txt_21 = "".join(f"Chương {i}: Tựa {i}\n\nNội dung {i}.\n\n***\n\nHết {i}.\n\n" for i in range(1, 22))
            src_21 = "".join(f"第{i}章 {i}\n文\n" for i in range(1, 22))
            bd_21 = _init_batch(nd_21, "C1_21", list(range(1, 22)), src_21, txt_21, reader=txt_21)
            res_21 = export.cmd_w5_export(ws, _ns(novel=nd_21.name, batch=bd_21.name, chapters="1-21", edition=None,
                                                  out_dir=str(bd_21 / "exports" / "h21"), out_zip=None, publish_only=True,
                                                  reader_only=False, publish_format="hako_txt", note_mode="keep",
                                                  author_notes="auto", custom_template=None, hako_split_chapters=20,
                                                  hako_range=None))
            self.assertEqual(len(res_21["publish_paths"]), 2)
            tpl21 = nd_21 / "custom.json"
            tpl21.write_text(json.dumps({"split_mode": "every_n_chapters", "split_chapters": 20,
                                         "chapter_header_template": "*** Chương {chapter}: {title}",
                                         "chapter_header_no_title_template": "*** Chương {chapter}"}), encoding="utf-8")
            parts = export.cmd_w5_export(ws, _ns(novel=nd_21.name, batch=bd_21.name, chapters="1-21", edition=None,
                out_dir=str(bd_21 / "exports" / "custom21"), out_zip=None, publish_only=True, reader_only=False,
                publish_format="custom", note_mode="keep", author_notes="auto", custom_template=str(tpl21),
                hako_split_chapters=20, hako_range=None))["publish_paths"]
            self.assertEqual(len(parts), 2)
            first = Path(parts[0]).read_text(encoding="utf-8")
            self.assertEqual(first.count("\n\n*** Chương "), 19)
            self.assertNotIn("\n\n\n*** Chương ", first)

class TestUserReport(unittest.TestCase):
    def test_report_counts_text_only(self):
        from types import SimpleNamespace
        for ending in ("\n","\r\n"):
            for width in (119,120):
                def part(char):
                    return SimpleNamespace(raw_bytes=(char*width+ending).encode(),chapter_num=1,start_line=1)
                before,after=part("a"),part("b")
                report=review.diff_report(review.changes(before,after),[1])
                self.assertEqual("|---|" in report,width<120)
            for text in ("a"*59+ending+"a"*59,ending+"a"*119):
                entry=dict(chapter_id=1,before_line=2,after_line=2,before=text+ending,after="b"*119+ending)
                self.assertIn("|---|",review.diff_report([entry],[1]))

    def test_boundaries(self):
        rows={(n,2,2):dict(chapter_id=n,before_line=2,after_line=2,before="a|b",after="a|c") for n in range(1,27)}
        for size,width,short in [(25,119,True),(26,1,False),(1,120,False)]:
            report=review.diff_report([dict(row,before="q"*width) for row in list(rows.values())[:size]],range(1,27))
            self.assertEqual("|---|" in report,short)
            self.assertIn(r"\|",report)
        note=dict(group_notes=[dict(before="a|b",after="a|c",group="Case",reason="Standardize")])
        with self.assertRaises(cm.NWUError):
            review._reason_index(dict(list(rows.items())[:1]),note)
        pair = dict(list(rows.items())[:2])
        self.assertIn("× 2",review.diff_report(pair.values(),[1,2],review._reason_index(pair,note)))
        self.assertNotIn("|---|",review.diff_report([],[]))
        five=dict(list(rows.items())[:5])
        idx=review._reason_index(five,note)
        self.assertIn("× 5",review.diff_report(five.values(),range(1,6),idx))
        for n in [180,181]:
            a="x "+"a " * ((n-2)//2)+(" " if n%2 else "")
            old,new=review._display_pair(a,"z"+a[1:])
            self.assertEqual("..." in old,n>180)
        a="First "+"あ "*101+"｜森《もり》 a\u0301 "+"あ "*101+"last"
        old,new=review._display_pair(a,a.replace("First","Start").replace("last","end").replace("a\u0301","e"))
        for value in ("First","last","森《もり》","a\u0301"):
            self.assertIn(value,old)
        self.assertIn("<br>",review._display_pair("","a\nb")[1])

    def test_group_before_sampling(self):
        def family(word,target,n):
            return dict(first_chapter=1,before=word,after=target,lines=[[1,i] for i in range(n)])
        rows=[family("old","A",51),family("old","B",51),family("雪","Y",51),family("word","X",50),
              family("old","C",51),family("old","D",51)]
        rows[-1]["lines"][6]=[1,100]
        rows[-2]["first_chapter"]=2
        rows.extend([family("như","B",51), family("Nơi","C",51),family("nhu\u031b","E",51),family("một nơi","D",51)])
        packet=dict(items=[],chapters={},remaining_in_batch=rows)
        out=review.review_text(packet)
        self.assertIn('["A","B"]',out)
        self.assertEqual(out.count('"before":"old"'),3)
        self.assertLess(out.index("雪"),out.index("old"))
        self.assertLess(out.index("word"),out.index("old"))
        for word in ("như","Nơi","nhu\u031b"):
            self.assertLess(out.index("một nơi"),out.index(word))
        self.assertEqual(len(rows[0]["lines"]),51)
        import json
        def samples(word, n, *targets):
            pkt=dict(packet,remaining_in_batch=[family(word,t,n) for t in targets])
            line=next(x for x in review.review_text(pkt).splitlines() if x.startswith('{"before":'))
            return json.loads(line)
        self.assertEqual(samples("old",51,"A","B"),dict(before="old",after=["A","B"],total_hits=51,sample_lines=[[1,0]]))
        self.assertEqual(samples("nhu\u031b",51,"")["after"],"")
        self.assertEqual(len(samples("nhu\u031b",51,"")["sample_lines"]),1)
        self.assertEqual(len(samples("old",25,"a")["lines"]),25)
        for word,size in [("old",26),("old",50),("雪",51),("a b",51)]:
            self.assertEqual(len(samples(word,size,"Y")["sample_lines"]),10)
        for size in (26,51):
            sliced=rows[:2]
            sliced[0]=family("old","A",size)
            sliced[1]=family("old","B",size)
            sliced[1]["lines"][6]=[1,201]
            self.assertEqual(review.review_text(dict(packet,remaining_in_batch=sliced)).count('"before":"old"'),2)
        for size,width in [(251,5),(3,110000)]:
            packet=dict(items=[dict(chapter_id=i,line=1,keep="x"*width) for i in range(size)],
                        chapters={i:{} for i in range(size)})
            self.assertGreater(len(review._review_groups(packet,None)),1)

if __name__ == "__main__":
    unittest.main()
