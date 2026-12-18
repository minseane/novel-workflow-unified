"""Exercise the real launcher, including an old Reader with no review metadata."""
import json
import subprocess
import sys
from workflow.tests.test_helpers import HelperTestBase
from workflow.helpers import _common as cm


class TestReader(HelperTestBase):
    def test_bulk_phrase_does_not_cascade(self):
        import re
        from workflow.helpers.guarded_patch import _bulk_line
        rules = [(re.compile("red"), "blue", False), (re.compile("red queen"), "queen in red", False),
                 (re.compile("blue"), "green", False), (re.compile(r"room (\d+)"), r"no. \1", True)]
        self.assertEqual(_bulk_line("red queen, red, blue, room 3", rules), "queen in red, blue, green, no. 3")
        with self.assertRaises(cm.NWUError) as err:
            _bulk_line("ba lượng bạch ngân", [(re.compile("bạch ngân"), "bạc", False),
                                             (re.compile("ba lượng bạc"), "ba lượng", False)])
        self.assertEqual(err.exception.code, "OVERLAPPING_EDITS")


    def setUp(self):
        super().setUp()
        self.nd = self.create_novel("Alice")
        self.bd = self.nd/"batches"/"C1_2"
        self.bd.mkdir(parents=True)
        self.reader = self.bd/"Reader_CURRENT.txt"
        self.draft = self.bd/"staging"/"W4.txt"
        self.raw = self.bd/"RAW0.txt"
        self.reader.write_bytes("Chương 1: A\nĐược.\nTôi giữ câu này.\nĐược.\n?\nChương 2: B\nKhác.\n".encode())
        self.raw.write_bytes(self.reader.read_bytes().replace(b"A",b"RAW"))
        (self.bd/"SOURCE_CLEAN.txt").write_bytes("第1章 A\n好。\n我保留这句。\n好。\n第2章 B\n不同。\n".encode())

    def cli(self, helper, action, *extra, error=None):
        proc = subprocess.run([sys.executable, "-B", "nwu.py",helper,action,"--json","--novel",self.nd.name,
                               *([] if action in ("start","term") else ["--batch",self.bd.name]),*map(str,extra)],cwd=self.ws, capture_output=True,encoding="utf8")
        log = proc.stderr + proc.stdout
        if error:
            self.assertNotEqual(proc.returncode,0,log)
            self.assertIn(error,log)
        else:
            self.assertEqual(proc.returncode,0,log)
            return json.loads(proc.stdout)




    def test_release_alias_merge_replace_and_nested_update(self):
        
        stage=self.nd/"staging"
        stage.mkdir(exist_ok=True)
        file=stage/"terms.json"
        def submit(item,**kwargs):
            file.write_text(json.dumps(item),encoding="utf8")
            return self.cli("patch","term","--patch-file",file,**kwargs)
        result=submit(dict(op="add",source="雨木",target="Amaki",category="entity.character",source_variants=["あまき"],
                           senses=[dict(sense_id="S1",meaning="Amaki",usage_type="proper")]))
        cid=result["terms"][0]["canonical_id"]
        submit(dict(op="add",canonical_id="OTHER",source="雨木",target="Amaki",
                    senses=[dict(sense_id="S2",meaning="Amaki",usage_type="proper")]),error="CHECK_NEW_TERM")
        item=dict(op="update",term=dict(canonical_id=cid,target="A",source_variants=["雨木君","あまき"]))
        term=submit(item)["terms"][0]
        self.assertEqual(term["senses"][0]["meaning"],"A")
        self.assertEqual(term["source_variants"],["あまき","雨木君"])
        submit(dict(op="add",source="雨木君",target="Other"),error="CHECK_NEW_TERM")
        item["replace_source_variants"]=True
        item["term"]["source_variants"]=["雨木君"]
        self.assertEqual(submit(item)["terms"][0]["source_variants"],["雨木君"])

    def test_mapped_history_is_explicit_and_read_only(self):
        import csv
        import hashlib
        import io
        from workflow.tests import validate_schemas as schema
        self.nd=self.create_novel("Earlier")
        profile=json.loads((self.nd/"NOVEL_PROFILE.json").read_bytes())
        past=self.nd/"exports"/"prior"/"errata.txt"
        past.parent.mkdir(exist_ok=True,parents=True)
        data="Chương 1: Đầu\nBản cũ.\n".encode()
        past.write_bytes(data)
        fields=schema.CHAPTER_MAP_HEADERS
        def write_map(path,digest):
            stream=io.StringIO(newline="")
            writer=csv.DictWriter(stream,fieldnames=fields)
            writer.writeheader()
            writer.writerow(dict(canonical_chapter=1,physical_index=1,logical_index=1,publish_index=1,
                            edition_id=profile["primary_edition_id"],title="Đầu",status="NORMAL",posted="true",
                            posted_reader_relpath=path,chapter_byte_sha256=digest,notes=""))
            (self.nd/"CHAPTER_MAP.csv").write_bytes(stream.getvalue().encode())
        def query(*args):
            return subprocess.run([sys.executable,"-B","nwu.py","batch","--json","glossary-query",
                "--novel",self.nd.name,"--history","--chapters","1","--query","Bản cũ",*args],
                cwd=self.ws,capture_output=True,encoding="utf8")
        rel=past.relative_to(self.nd).as_posix()
        sha=hashlib.sha256(data).hexdigest()
        write_map(rel,sha)
        r=query()
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(json.loads(r.stdout)["scenes"]["passages"][0]["file"],rel)
        self.assertNotEqual(query("--edition","other").returncode,0)
        write_map(rel,"0"*64)
        self.assertNotEqual(query().returncode,0)
        write_map("../"+rel,sha)
        self.assertNotEqual(query().returncode,0)
        self.assertEqual(past.read_bytes(),data)
        self.assertFalse(list((self.nd/"batches").glob("*/Reader_CURRENT.txt")))

    def test_latest_across_projects_during_review(self):
        from pathlib import Path
        self.nd = self.create_novel("River")
        def run(group,action,*args,fail=False):
            r = subprocess.run([sys.executable,"-B","nwu.py",group,action,"--novel",self.nd.name,"--json",*args],
                cwd=self.ws,capture_output=True,encoding="utf8")
            if fail:
                self.assertNotEqual(r.returncode,0)
                return r.stdout+r.stderr
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)
            return json.loads(r.stdout)
        readers=[]
        for i in (1,2):
            bd=self.nd/"batches"/f"C{i}_{i}"
            bd.mkdir(parents=True,exist_ok=True)
            (bd/"SOURCE_CLEAN.txt").write_bytes(f"第{i}章 船\n小舟。\n".encode())
            reader=bd/"Reader_CURRENT.txt"
            reader.write_bytes(f"Chương {i}: Sông\nThuyền nhỏ.\n".encode())
            readers.append(reader)
            self.assertEqual(run("batch","resume","--batch",bd.name)["chapters"],[i])
        run("batch","begin-w4","--batch","C2_2")
        draft=bd/"staging/W4.txt"
        old=draft.read_bytes()
        only=bd/"exports"/"second"
        run("export","w5-export","--batch","C2_2","--reader-only","--out-dir",str(only))
        exported=next(only.glob("*.txt"))
        previous=exported.read_bytes()
        self.assertIn("Chương 2",previous.decode())
        self.assertNotIn("Chương 1",previous.decode())
        result=run("patch","bulk-replace","--chapters","1-2","--find","Thuyền nhỏ","--replace","Con thuyền nhỏ")
        self.assertEqual(result["affected_chapters"],[1,2])
        self.assertEqual(draft.read_bytes(),old)
        self.assertEqual(exported.read_bytes(),previous)
        for reader in readers:
            self.assertIn("Con thuyền nhỏ.",reader.read_text("utf8"))
        self.assertIn("changed",run("batch","build-review-pkg","--batch","C2_2","--out-dir",str(draft.parent/"old"),fail=True))
        dest=self.nd/"exports"/"test"
        run("export","w5-export","--chapters","1-2","--reader-only","--out-dir",str(dest))
        self.assertEqual(next(dest.glob("*.txt")).read_text("utf8").count("Con thuyền nhỏ."),2)

    def test_noncontiguous_source_and_effective_names(self):
        import hashlib
        from pathlib import Path
        from workflow.helpers.terms import project, set_use
        self.nd = self.create_novel("Book",blank_line_policy="zero_blank_lines")
        def run(group, action, *args,**kw):
            return self.cli(group,action,*args,**kw)
        self.bd = self.nd/"batches"/"C1_3"
        run("batch","start","--range","1-3","--w3-lane","agent_direct")
        src = self.nd/"SOURCE"/"ORIGINAL"/"test.txt"
        src.parent.mkdir(exist_ok=True,parents=True)
        lines = [f"第{i}章 阿宁\n阿宁回家了。\n" for i in (1,2,3)]
        src.write_bytes("".join(lines).encode())
        state_before=(self.bd/"BATCH_STATE.json").read_bytes()
        for excluded in ("4","1-3"):
            run("batch","check-source","--source",src,"--build-map","--exclude-chapters",excluded,"--reason","Check bounds",error="INVALID" if excluded=="4" else "INVALID")
            self.assertEqual((self.bd/"BATCH_STATE.json").read_bytes(),state_before)
        run("batch","check-source","--source",src,"--build-map","--exclude-chapters","2","--reason","Read only 1 and 3")
        clean = (self.bd/"SOURCE_CLEAN.txt").read_bytes()
        state = json.loads((self.bd/"BATCH_STATE.json").read_bytes())
        self.assertEqual(state["active_chapters"],[1,3])
        self.assertEqual(clean,(lines[0]+lines[2]).encode())
        self.assertEqual(state["source_clean_sha"],hashlib.sha256(clean).hexdigest())
        run("patch","term","--add","--source","阿宁","--target","A Ninh Nhi","--alias","阿寧")
        run("patch","term","--update","--source","阿宁","--alias","宁儿")
        run("patch","term","--update","--source","阿宁","--target","Ninh mới","--from-chapter","3")
        term=json.loads((self.nd/"MASTER_GLOSSARY.json").read_bytes())["terms"][0]
        self.assertNotIn("senses",term)
        self.assertEqual(term["source_variants"],["阿寧","宁儿"])
        self.assertEqual(project([term],"base",[1])[0]["target"],"A Ninh Nhi")
        self.assertEqual(project([term],"base",[3])[0]["target"],"Ninh mới")
        self.assertEqual(project([term],"base",[1,3])[0]["decision_status"],"branch_c_watchlist")
        retired = dict(term, decision_status="deprecated")
        self.assertEqual(project([retired], "base", [1,3]), [])
        self.assertEqual(project([retired], "base", [1,3], include_deprecated=True), [retired])
        set_use(term,dict(target="Khác",from_chapter=4,through_chapter=5))
        set_use(term,dict(target="Dị bản",from_chapter=4,edition_id="alt"))
        self.assertEqual([project([term],"base",[i])[0]["target"] for i in (3,4,6)],["Ninh mới","Khác","Ninh mới"])
        self.assertEqual(project([term],"alt",[4])[0]["target"],"Dị bản")
        master = self.nd/"MASTER_GLOSSARY.json"
        doc = json.loads(master.read_bytes())
        doc["terms"][0].update(remark="Approved address in public",negative_guards=["Never use for a stranger"])
        master.write_text(json.dumps(doc,ensure_ascii=False),encoding="utf8")
        st=json.loads((self.bd/"BATCH_STATE.json").read_bytes())
        st["w4_watchlist"]=[dict(term_source="阿宁",term_cn="阿宁",branch="C",expected_target="A Ninh Nhi",
                                  ordinary_senses_note="Use only inside the family",condition="During the reunion",
                                  witness="阿宁 về nhà")]
        (self.bd/"BATCH_STATE.json").write_text(json.dumps(st,ensure_ascii=False),encoding="utf8")
        run("batch","w3-next","--chapters","1","--chunk-id","first")
        chunk=json.loads((self.bd/"BATCH_STATE.json").read_bytes())["w3_chunks"][-1]
        data=(self.bd/chunk["output_relpath"]).with_name("input.md").read_text("utf8")
        for cue in ("A Ninh Nhi","Approved address in public","Never use for a stranger",
                    "Use only inside the family","During the reunion","阿宁 về nhà"):
            self.assertIn(cue,data)
        self.assertNotIn("Ninh mới",data)

    def test_post_use_rendering_and_context(self):
        from workflow.helpers import inline_notes as notes, terms, export
        from workflow.helpers._common import active_style_lines
        self.assertEqual(notes._inline_md_to_xhtml("*word* & **name**"),"<em>word</em> &amp; <strong>name</strong>")
        for text in ("*", "* * *", "3 * 4 * 5", chr(96)+"*word*"+chr(96)):
            self.assertEqual(notes._inline_md_to_xhtml(text),text)
        example = "[[note: nguyên văn 中文]] [[broken"
        visible=notes.without_note_markup(example)
        self.assertIn("中文",visible)
        self.assertEqual(visible.index("[["),example.rindex("[["))
        self.assertEqual(notes.without_note_markup("[[note: broken"),"[[note: broken")
        style = chr(96)+"<!-- §1 -->"+chr(96)+" <!-- private -->"
        rendered = "".join(active_style_lines(style))
        self.assertIn("<!-- §1 -->",rendered)
        self.assertNotIn("private",rendered)
        term = dict(target="A Ninh",past_clues=["A","A Ninh Nhi"])
        self.assertEqual(list(terms.old_names(term,"A Ninh")),[])
        self.assertEqual(list(terms.old_names(term,"A Ninh Nhi")),["A Ninh Nhi"])
        self.assertEqual(list(terms.old_names(term,"A Ninh và A")),["A"])
        self.assertEqual(export._join_chapter_bytes([b"x\n",b"y"],gap=1),b"x\ny\n")
        self.assertEqual(export._join_chapter_bytes([b"x\n",b"y"],gap=2),b"x\n\ny\n")


    def test_inline_sweep_and_scene_lookup(self):
        self.reader.write_bytes(self.reader.read_bytes().replace("Được.".encode(),"Được. Được.".encode()))
        rows = self.cli("radar","sweep-family","--pattern","Được.","--limit",1)["scenes"]
        self.assertEqual((rows["occurrences"],rows["matching_lines"],rows["next_offset"]),(4,2,1))
        src = self.cli("radar","sweep-family","--pattern","好","--side","source")["scenes"]
        self.assertEqual(src["occurrences"],2)
        found = self.cli("batch","glossary-query","--query","Được.","--limit",1,"--offset",3)["scenes"]
        self.assertFalse(found["has_more"])
        self.assertEqual(found["passages"][0]["line"],4)
        self.assertIn("Tôi giữ câu này.",found["passages"][0]["context"])

    def test_scoped_draft_search_and_replacement(self):
        self.reader.write_bytes("Chương 1: A\nỪ. Đầu. Hai. Ba. Bốn. Ừ. Cuối.\nChương 2: B\nỪ.\n".encode())
        self.cli("batch","begin-w4","--chapters","1")
        res = self.cli("radar","sweep-family","--draft","--pattern","Ừ.")
        self.assertEqual(res["outside_scope_chapters"],[2])
        self.assertEqual(res["scenes"]["occurrences"],2)
        self.assertIn("Cuối.",res["scenes"]["passages"][1]["context"])
        self.assertEqual(self.cli("batch","glossary-query","--draft","--query","Ừ.")["scenes"]["occurrences"],2)
        self.cli("radar","sweep-family","--chapters","99","--pattern","Ừ.",error="SWEEP_CHAPTER_NOT_FOUND")
        self.cli("patch","bulk-replace","--draft","--find","Ừ.","--replace","Vâng.")
        self.assertTrue(self.draft.read_bytes().endswith("B\nỪ.\n".encode()))

    def test_split_uses_physical_source_lines(self):
        from workflow.helpers.batch import _chunk_source
        from types import SimpleNamespace
        data="第1章 A\r\n第一\u2028行\r\n第二行\r\n"
        parts={1:SimpleNamespace(raw_bytes=data.encode())}
        self.assertEqual(_chunk_source(parts,dict(chapters=[1],lines=[2,3])),data.split("\r\n",1)[1])

    def test_review(self):
        old = self.reader.read_bytes()
        raw = self.raw.read_bytes()
        self.cli("batch","begin-w4","--chapters","1")
        self.assertEqual(self.draft.read_bytes(),old)
        patch = self.bd/"staging"/"edits.json"
        cm.atomic_write_json(patch,dict(expected_before_sha=cm.sha256_bytes(old),edits=[
            dict(line=4,chapter_id=1,previous="Tôi giữ câu này.",expected_before="Được.",replacement="Vâng.\nBổ sung."),
            dict(line=5,expected_before="?",delete_line=True)]))
        self.cli("patch","apply-reader","--draft","--patch-file",patch)
        self.assertEqual(self.reader.read_bytes(),old)
        self.assertIn("Được.\nTôi giữ câu này.\nVâng.\nBổ sung.\nChương",self.draft.read_text(encoding="utf8"))
        keep = self.draft.parent/"keep.json"
        cm.atomic_write_json(keep,[dict(chapter_id=1,line=3,text="Tôi giữ câu này.",verdict="LEAK")])
        out = self.draft.parent/"pkg"
        self.cli("batch","build-review-pkg","--keep",keep,"--out-dir",out)
        pkt = cm.read_json_file(out/"independent.json")
        self.assertNotIn("LEAK",str(pkt))
        self.assertEqual(pkt["items"][0]["before_line"],4)
        self.assertEqual(pkt["items"][-1]["keep"],"Tôi giữ câu này.\n")
        digest = cm.sha256_file(self.draft)
        self.draft.write_bytes(self.draft.read_bytes().replace(b"B\n",b"BX\n"))
        self.cli("batch","accept-w4","--accept",digest,error="outside scope")
        self.draft.write_bytes(self.draft.read_bytes().replace(b"BX\n",b"B\n"))
        new = self.draft.read_bytes()
        self.cli("batch","accept-w4","--accept",digest)
        self.assertEqual(self.reader.read_bytes(),new)
        self.assertEqual(self.raw.read_bytes(),raw)
        self.assertFalse(self.draft.exists())
        self.cli("batch","begin-w4")
        self.reader.write_bytes(new+b"manual")
        self.cli("batch","accept-w4","--accept",digest,error="Reader or source changed")
        self.assertEqual(self.reader.read_bytes(),new+b"manual")
        self.assertTrue(self.draft.exists())

    def test_source_through_direct(self):
        from workflow.tests.test_helpers import _make_master_term
        nd = self.create_novel("B",blank_line_policy="zero_blank_lines")
        self.nd = nd
        self.bd = bd = nd/"batches"/"C1_2"
        def batch(*args,**kw):
            return self.cli("batch",*args,**kw)
        def integrity(*args,**kw):
            return self.cli("integrity",*args,**kw)
        batch("start","--range","1-2","--w3-lane","agent_direct")
        src = nd/"sample.txt"
        src.write_bytes("第1章 阿丑\n火水是酒。\n第2章 牛\n另一种火水。\n".encode())
        batch("check-source","--source",src,"--build-map")
        stage = bd/"staging"
        term = _make_master_term("B01","阿丑","Ushi",variants=["丑哥"])
        rule = _make_master_term("B02","火水","rượu lửa",decision_status="branch_c_watchlist",scope="contextual")
        rule["negative_guards"]=["Giữ nghĩa thường khi đang nói về nước"]
        file = stage/"input.jsonl"
        file.write_bytes(cm.dump_jsonl_bytes([dict(op="add",term=t,target="MASTER_GLOSSARY.json") for t in (term,rule)]))
        proposal = stage/"proposal.jsonl"
        batch("reduce-staging","--stage","w2","--inputs",file,"--out",proposal)
        self.cli("patch","term","--add","--patch-file",proposal)
        batch("switch-w3-lane","--lane","external_tbl")
        tbl = bd/"deliveries"/"tbl1"
        integrity("project-w2-delivery","--out-dir",tbl)
        self.assertNotIn("火水",cm.read_utf8_strict(tbl/"BATCH_GLOSSARY.json"))
        integrity("verify-w2-delivery","--out-dir",tbl,"--out-zip",bd/"deliveries"/"tbl1.zip")
        batch("switch-w3-lane","--lane","agent_direct")
        direct = bd/"deliveries"/"direct"
        integrity("project-w2-delivery","--out-dir",direct)
        self.assertEqual([p.name for p in direct.iterdir()],["W3_DIRECT_BRIEF.md"])
        integrity("verify-w2-delivery","--out-dir",direct)
        keep = dict(type="approved_fix",chapter_id=1,scope="line",coord_mode="absolute_line",
                    anchor_ref="C1:L2",source_exact="rượu lửa",verdict_tag="KEEP_EXACT",reason="Chỉ trong quán rượu",
                    provenance="test")
        (nd/"NEGATIVE_KEEP.jsonl").write_bytes(cm.dump_jsonl_bytes([keep]))
        for key,n,translated in [("a",1,"Chương 1: Ushi\nĐây là thứ rượu lửa rất ngon."),("b",2,"Chương 2: Bò\nMột loại nước khác.")]:
            batch("w3-next","--chapters",str(n),"--chunk-id",key)
            c = cm.read_json_file(bd/"BATCH_STATE.json")["w3_chunks"][-1]
            dest = bd/c["output_relpath"]
            assigned = cm.read_utf8_strict(dest.parent/"input.md")
            self.assertIn("Giữ nghĩa thường",assigned)
            self.assertEqual("Chỉ trong quán rượu" in assigned, n==1)
            dest.write_bytes(translated.encode())
            batch("w3-record","--chunk-id",key,"--output",dest)
        integrity("merge-w3-direct")
        merged = next(stage.glob("merged*.txt"))
        self.assertIn("ngon.\nChương 2",cm.read_utf8_strict(merged))
        integrity("intake-raw0","--delivery-id","other","--raw0",merged,error="WRONG_DELIVERY")
        integrity("intake-raw0","--raw0",merged)
        self.assertFalse((bd/"Reader_CURRENT.txt").exists())
        batch("begin-w4")
        batch("slice-window","--chapters","1-2","--mode","w4-semantic","--out-dir",stage/"semantic")
        batch("build-review-pkg","--out-dir",stage/"review")
        batch("accept-w4","--accept",cm.sha256_file(merged))
        batch("close")
        self.assertEqual((bd/"Reader_CURRENT.txt").read_bytes(),merged.read_bytes())

    def test_reopen_and_repeated_line_rollback(self):
        self.cli("batch","begin-w4")
        text = self.draft.read_bytes()
        self.reader.write_bytes(text+b"manual")
        self.cli("patch","bulk-replace","--draft","--find","?","--replace","!",error="W4_BASE_CHANGED")
        self.cli("batch","begin-w4","--reopen")
        self.assertEqual(next(self.draft.parent.glob("interrupted_*/W4.txt")).read_bytes(),text)
        self.assertEqual(self.draft.read_bytes(),self.reader.read_bytes())
        self.cli("batch","accept-w4","--accept",cm.sha256_file(self.draft))
        patch = self.bd/"staging"/"edit.json"
        cm.atomic_write_json(patch,dict(delta_id="ed",expected_before_sha=cm.sha256_file(self.reader),
            edits=[dict(line=2,expected_before="Được.",replacement="Ổn.")]))
        self.cli("patch","apply-reader","--patch-file",patch)
        changed = self.reader.read_bytes()
        self.assertEqual(changed.count("Ổn.".encode()),1)
        self.assertIn("Được.".encode(),changed)
        self.assertFalse(list((self.bd/"history").glob("deltas/*.json")))

    def test_hold_keep_and_other_clause(self):
        from workflow.tests.test_radar_scene import _make_nk_record
        nk=self.nd/"NEGATIVE_KEEP.jsonl"
        nk.write_bytes(cm.dump_jsonl_bytes([_make_nk_record("NK1",1,"C1:L3","Tôi giữ")]))
        self.cli("patch","bulk-replace","--find","câu này","--replace","câu ấy")
        self.assertIn("Tôi giữ câu ấy.",self.reader.read_bytes().decode())
        self.cli("batch","begin-w4")
        self.cli("patch","bulk-replace","--draft","--find","Tôi giữ","--replace","Tôi để")
        sha=cm.sha256_file(self.draft)
        self.cli("batch","accept-w4","--accept",sha)
        self.assertIn("Tôi để câu ấy.",self.reader.read_bytes().decode())

    def test_interrupted_write_needs_authorized_recovery(self):
        before = self.reader.read_bytes()
        rc,res,err = self.run_cli("guarded_patch.py",["bulk-replace","--novel","Alice","--batch","C1_2",
            "--find","Được.","--replace","Đúng."],env_extra={"NWU_TEST_MODE":"1","NWU_TEST_CRASH_AFTER_TARGET_INDEX":"0"})
        self.assertEqual(rc,99,(res,err))
        pending,=cm._iter_intent_files(self.nd)
        partial = self.reader.read_bytes()
        self.assertNotEqual(partial,before)
        self.cli("batch","begin-w4",error="WAL_PENDING")
        self.assertEqual(self.reader.read_bytes(),partial)
        for filename in ["wrong.json",pending.name]:
            rc,res,err=self.run_cli("batch.py",["recover","--novel","Alice","--intent",filename])
            if filename!=pending.name:
                self.assertEqual(rc,5,(res,err))
                self.assertEqual(self.reader.read_bytes(),partial)
            else:
                self.assertEqual(rc,0,(res,err))
        self.assertEqual(self.reader.read_bytes(),before.replace("Được.".encode(),"Đúng.".encode()))
        self.assertFalse(pending.exists())

    def test_first_accept_updates_legacy_status(self):
        st=self.bd/"BATCH_STATE.json"
        cm.atomic_write_json(st,dict(schema_version=2,stage="W4",reader_status="draft",edition_id="ed_main"))
        self.cli("batch","begin-w4")
        self.cli("batch","accept-w4","--accept",cm.sha256_file(self.draft))
        self.assertNotIn("reader_status",cm.read_json_file(st))
        self.cli("export","w5-export","--chapters","1","--out-dir",self.bd/"exports"/"first")
