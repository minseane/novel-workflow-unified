"""Exercise the real launcher, including an old Reader with no review metadata."""
import json
import unittest
import subprocess
import sys
from workflow.tests.test_helpers import HelperTestBase
from workflow.helpers import _common as cm


class TestReader(HelperTestBase):
    def test_export_keeps_projected_interval(self):
        from workflow.helpers import batch, terms
        term = dict(source="星",target="Star",remark="Migrated from historical milestones: C001_120_APPROVED_157: Star | title at school",
                    uses=[dict(from_chapter=2, condition="name",target="Hoshi")])
        def render(ch):
            return " ".join(batch._window_glossary(terms.project([term],chapters=[ch]), [], "星", compact=True)[0])
        self.assertNotIn("Hoshi",render(1))
        note = render(2)
        for k in ("Hoshi","name","title at school"):
            self.assertIn(k,note)
        self.assertNotIn("APPROVED_157",note)
        self.assertIn("APPROVED_157",term["remark"])

    def test_window_keeps_context(self):
        from workflow.helpers import batch
        term = dict(source="丘丘人",target="Folk",source_variants=["丘丘"],
                    remark="Migrated from historical milestones: C001_120_APPROVED_157: Folk | W2: at night")
        for fields in (dict(scope="local"), dict(decision_status="branch_b_watchlist"),
                       dict(decision_status="branch_c_watchlist"),dict(negative_guards=["enemy"])):
            note = batch._window_glossary([dict(term,**fields)], [], "丘丘",compact=True)[0][0]
            self.assertIn("丘丘",note)
            self.assertIn("at night",note)
            self.assertNotIn("milestones",note)

    def test_adjacent_boundaries(self):
        from workflow.helpers import guarded_patch as gp, _common
        from types import SimpleNamespace
        def check(old, new, near, distance=1):
            text = "Title\n" + new + "\n\n" + "Next\n"*(distance-1) + near
            part = SimpleNamespace(raw_bytes=text.encode(),start_line=1,end_line=3+distance,chapter_num=1)
            gp._check_adjacent({1:part},{2:old})
        for length in (12, 20):
            with self.assertRaises(_common.NWUError) as exc:
                check("b"*length,"a"*length,"a"*length,2)
            self.assertEqual(exc.exception.code,"ADJACENT_DUPLICATE")
        with self.assertRaises(_common.NWUError) as exc:
            check("b"*20,"a"*19+"x","a"*20)
        self.assertEqual(exc.exception.code,"ADJACENT_DUPLICATE")
        check("b"*11,"a"*11,"a"*11)
        check("b"*20,"a"*18+"xx","a"*20)
        check("a"*10+"b"*10,"a"*20,"a"*20)
        check("b"*20,"a"*20,"a"*20,3)

    def test_strict_watch_and_minimal_keep(self):
        from workflow.helpers import terms, _common
        from types import SimpleNamespace
        row = dict(branch="B", expected_target="Star", ordinary_senses_note="name")
        for key in ("source","term_cn","term_source"):
            watch = terms.normalize_watch([{key:"星", **row}], strict=True)
            self.assertEqual(watch[0]["term_cn"], "星")
        with self.assertRaisesRegex(ValueError, "Conflicting watch"):
            terms.normalize_watch([dict(row,source="星"),dict(row,term_cn="星",branch="C")], strict=True)
        part = SimpleNamespace(start_line=1,chapter_num=1,nonempty_before=0,raw_bytes=b"Title\nOK\n")
        keep = dict(chapter_id=1,scope="line",source_exact="OK",reason="intentional")
        self.assertEqual(_common.protected_spans([keep],part),[(2,"OK")])
        part.raw_bytes += b"OK\n"
        self.assertFalse(_common.protected_spans([keep],part))
        self.assertEqual(_common.protected_spans([dict(keep,coord_mode="absolute_line",anchor_ref="L3")],part),[(3,"OK")])

    def test_drive_and_adjacent_lines(self):
        reader = self.bd/"Reader_CURRENT.txt"
        tmp = self.bd/"Reader_CURRENT.txt__tmp_w5"
        original = "Chương 1: Stars\nPlease stay with me.\n\nIt was snowing.\nChương 2: Night\nNight.\n".encode()
        (self.bd/"RAW0.txt").write_bytes(original)
        reader.rename(tmp)
        self.cli("batch","begin-w4",error="Reader_CURRENT.txt")
        self.assertFalse((self.bd/"staging/W4.txt").exists())
        from workflow.helpers import _common
        self.assertTrue(_common.reader_interrupted(self.bd,{}))
        tmp.unlink()
        meta = self.bd/"staging/W4.json"
        meta.parent.mkdir(exist_ok=True)
        meta.write_bytes(b'{"base":"RAW0.txt"}')
        self.assertFalse(_common.reader_interrupted(self.bd,{"stage":"W4"}))
        meta.write_bytes(b'{"base":"Reader_CURRENT.txt"}')
        self.assertTrue(_common.reader_interrupted(self.bd,{"stage":"W4"}))
        self.cli("batch","begin-w4","--reopen",error="Reader_CURRENT.txt")
        meta.unlink()
        reader.write_bytes(original)
        self.assertFalse(_common.reader_interrupted(self.bd,{}))
        (self.bd/"staging").mkdir(exist_ok=True)
        patch = self.bd/"staging/edits.json"
        row = dict(line=4, before="It was snowing.", after="Please stay with me.")
        def run(**kw):
            patch.write_bytes(json.dumps([row]).encode())
            self.cli("patch","apply-reader","--patch-file",patch,**kw)
        run(error="ADJACENT_DUPLICATE")
        self.cli("patch","bulk-replace","--find",row["before"],"--replace",row["after"],"--check-only",error="ADJACENT_DUPLICATE")
        self.assertEqual(reader.read_bytes(),original)
        row["confirm_adjacent_duplicate"] = "true"
        run(error="INVALID_EDIT_ITEM")
        row["confirm_adjacent_duplicate"] = True
        other = dict(line=6, before="Night.", after=row["after"])
        patch.write_bytes(json.dumps([row,other]).encode())
        self.cli("patch","apply-reader","--check-only","--patch-file",patch)
        self.assertEqual(reader.read_bytes(),original)
        run()
        self.assertEqual(reader.read_bytes().count(b"Please stay with me."),2)

    def check_sizes(self, result, path):
        data = path.read_bytes()
        self.assertEqual((result["size_bytes"],result["text_chars"]),(len(data),len(data.decode())))

    def test_w2_missing_details_preserve_conflicts(self):
        stage = self.bd / "staging"
        stage.mkdir(exist_ok=True)
        src, dst = stage / "items.jsonl", stage / "merged.jsonl"
        rows = [
            dict(op="new_term", source="星", target="Star", branch="A", through_chapter=2),
            dict(op="watchlist", source="星", target="Hoshi", ordinary_senses_note="  ", from_chapter=2, through_chapter=4),
            dict(op="new_term", source="星", target="Sei", branch="C", from_chapter=5, through_chapter=6),
            dict(op="master_adjustment", branch="B", term=dict(source="影", target="Shadow", canonical_id=" ")),
            dict(op="adjust_master", canonical_id="T2", term=dict(source="月", target="Moon", branch="B", condition="name")),
            dict(op="watchlist", context_condition="title", term=dict(source="王", target="King")),
            dict(op="new_term", ordinary_senses_note="literal", term=dict(source="雪", target="Yuki", branch="C")),
            dict(op="update", source="空", target="Sky"),
        ]
        src.write_bytes("".join(json.dumps(row) + "\n" for row in rows).encode())
        args = ("batch", "reduce-staging", "--stage", "w2", "--inputs", src, "--out", dst)
        preview = self.cli(*args, "--check-only")
        self.assertFalse(preview["written"] or dst.exists())
        result = self.cli(*args)
        self.assertTrue(result["written"])
        self.assertEqual(result["status"], "REVIEW")
        issues = result["resolve_first"]
        self.assertEqual(issues, preview["resolve_first"])
        self.assertEqual([x["missing"] for x in issues if "missing" in x],
                         [["ordinary_senses_note"], ["ordinary_senses_note"],
                          ["ordinary_senses_note", "canonical_id"]])
        self.assertEqual([x["alternatives"] for x in issues if "alternatives" in x], [["Star", "Hoshi"]])
        rows[3]["op"] = "adjust_master"
        actual = [json.loads(line) for line in dst.read_bytes().splitlines()]
        self.assertEqual(len({r.pop("qa_id") for r in actual}),len(rows))
        self.assertEqual({r.pop("pack") for r in actual},{src.name})
        self.assertEqual(actual,rows)
        self.cli(*args, error="ATOMIC_WRITE_ERROR")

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




    def test_debt_in_windows_direct_and_target_changes(self):
        from types import SimpleNamespace
        from workflow.helpers.batch import _direct_pack
        source = "第1章 雨木\n雨木。\n第2章 雨木\n雨木。\n"
        self.nd = self.create_novel("Case", blank_line_policy="zero_blank_lines")
        self.bd = self.nd/"batches"/"C1_2"
        self.cli("batch", "start", "--range", "1-2")
        src = self.nd/"sample.txt"
        src.write_bytes(source.encode())
        self.cli("batch", "check-source", "--source", src, "--build-map")
        path = self.bd/"staging"/"terms.json"
        def patch(**row):
            path.write_text(json.dumps(row), encoding="utf8")
            return self.cli("patch", "term", "--patch-file", path)
        evidence = "C1 · cần xác minh"
        created = patch(op="add", source="雨木君", source_variants=["雨木"], target="Rain", remark=evidence)
        cid = created["terms"][0]["canonical_id"]
        def warns(reply):
            return any(cid in w and "remark" in w for w in reply["warnings"])
        self.assertTrue(warns(created))
        out = self.bd/"staging"/"debt"
        self.cli("batch", "slice-window","--debug-json", "--chapters", "1-2", "--mode", "w2-source", "--out-dir", out)
        pack = json.loads((out/"window.json").read_bytes())
        for chapter in ("1", "2"):
            ref = pack["chapters"][chapter]["terms"][0]
            self.assertIsInstance(ref, int)
            self.assertIn(cid, pack["shared_terms"][ref])
        profile = json.loads((self.nd/"NOVEL_PROFILE.json").read_bytes())
        state = json.loads((self.bd/"BATCH_STATE.json").read_bytes())
        direct = _direct_pack(self.nd, self.bd, profile, state,
                              {1: SimpleNamespace(raw_bytes="雨木".encode())}, {"chapters": [1]})
        self.assertIn(cid, direct["terms"][0])
        def update(**fields):
            return patch(op="update", canonical_id=cid, **fields)
        self.assertFalse(warns(update(target="Rain")))
        self.assertTrue(warns(update(target="Amaki")))
        interval = dict(from_chapter=2, through_chapter=2)
        self.assertTrue(warns(update(target="A", **interval)))
        self.assertFalse(warns(update(target="A", **interval)))
        self.assertTrue(warns(update(target="B", **interval)))
        clean = update(remark="C1 · Verified name", target="Awa")
        self.assertFalse(warns(clean))
        self.assertEqual(clean["terms"][0]["remark"], "C1 · Verified name")

    def test_unresolved_and_advisory_terms(self):
        folder = self.nd/"staging"
        folder.mkdir(exist_ok=True)
        path = folder/"approved.json"
        master = self.nd/"MASTER_GLOSSARY.json"
        def submit(row, *flags, **kw):
            path.write_text(json.dumps(row), encoding="utf8")
            return self.cli("patch","term", "--patch-file", path, *flags, **kw)
        initial = master.read_bytes()
        new = dict(source="雨木", target="Rain")
        for row in [dict(new, op="add", needs_research=True),
                    dict(op="add", needs_research=True, term=new),
                    dict(op="add", term=dict(new, decision_status="approved", needs_research=True))]:
            for flags in [(), ("--check-only",)]:
                submit(row, *flags, error="NEEDS_RESEARCH")
                self.assertEqual(master.read_bytes(), initial)
        preview = submit(dict(new, op="add", remark="verify official", target="Rain (nick)"), "--check-only")
        self.assertGreaterEqual(len(preview["warnings"]), 2)
        self.assertEqual(master.read_bytes(), initial)
        done = submit(dict(new, op="add", target="Misha (Mikhail-Char)", needs_research=False))
        term = done["terms"][0]
        self.assertFalse(done["warnings"])
        self.assertNotIn("needs_research", term)
        snapshot = master.read_bytes()
        submit(dict(op="update", canonical_id=term["canonical_id"], needs_research=True, target="Rain"),
               error="NEEDS_RESEARCH")
        self.assertEqual(master.read_bytes(), snapshot)
        senses = [dict(sense_id="S2", meaning="Other", usage_type="proper"),
                  dict(sense_id="S1", meaning="Rain", usage_type="proper")]
        update = dict(op="update", canonical_id=term["canonical_id"], target="Rain", senses=senses)
        self.assertEqual(submit(update)["terms"][0]["senses"], senses)
        self.assertEqual(json.loads(master.read_bytes())["terms"][-1]["senses"], senses)

    def test_dialogue_mix_is_advisory(self):
        from workflow.helpers.integrity import _quote_mix
        self.assertFalse(_quote_mix("「彼の『本』」 She's here."))
        self.assertFalse(_quote_mix('「A」 "B"'))
        self.assertTrue(_quote_mix('"A" “B”'))

    def test_release_alias_merge_replace_and_nested_update(self):
        
        stage=self.nd/"staging"
        stage.mkdir(exist_ok=True)
        file=stage/"terms.json"
        def submit(item,**kwargs):
            file.write_text(json.dumps(item),encoding="utf8")
            return self.cli("patch","term","--patch-file",file,**kwargs)
        result=submit(dict(op="add",source="雨木",target="Amaki",category="entity.character",source_variants=["あまき"],
                           senses=[dict(sense_id="S1",meaning="Amaki",usage_type="proper")]))
        self.assertEqual(result["terms"][0]["provenance"], "manual_patch")
        submit(dict(op="add",source="空雨",target="Rain",from_chapter=3),error="SCOPE_NOT_ALLOWED_ON_ADD")
        submit(dict(op="add",target="Rain"),error="MISSING_SOURCE")
        custom=submit(dict(op="add",source="空雨",target="Rain",provenance="reader_fix"))
        self.assertEqual(custom["terms"][0]["provenance"],"reader_fix")
        original=(self.nd/"MASTER_GLOSSARY.json").read_bytes()
        stream=stage/"edits.jsonl"
        stream.write_bytes(b"".join((json.dumps(dict(op="add",source=x,target="New"))+"\n").encode()
                                    for x in ["天空","雨木"]))
        self.cli("patch","term","--patch-file",stream,error="CHECK_NEW_TERM")
        self.assertEqual(original,(self.nd/"MASTER_GLOSSARY.json").read_bytes())
        cid=result["terms"][0]["canonical_id"]
        submit(dict(op="add",canonical_id="OTHER",source="雨木",target="Amaki",
                    senses=[dict(sense_id="S2",meaning="Amaki",usage_type="proper")]),error="CHECK_NEW_TERM")
        item=dict(op="update",term=dict(canonical_id=cid,target="A",source_variants=["雨木君","あまき"]))
        term=submit(item)["terms"][0]
        self.assertEqual(term["senses"][0]["meaning"],"A")
        self.assertEqual(term["source_variants"],["あまき","雨木君"])
        submit(dict(op="add",source="雨木君",target="Other"),error="CHECK_NEW_TERM")
        item["replace_source_variants"]=True
        item["term"]["source_variants"]=["雨木","雨木君"]
        self.assertEqual(submit(item)["terms"][0]["source_variants"],["雨木君"])
        opts=("--update","--canonical-id",cid,"--clear-source-variants")
        self.cli("patch","term",*opts,"--alias","a",error="INVALID_TERMS")
        self.assertEqual(self.cli("patch","term",*opts)["terms"][0]["source_variants"],[])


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
        run("batch","start","--range","1-3")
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
        preview = run("patch","term","--update","--source","阿宁","--target","Ninh mới","--from-chapter","3", "--check-only")
        self.assertFalse(preview["written"])
        self.assertIn("uses", next(iter(preview["before_diff"].values())))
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

    def test_spacing_and_dialogue_through_draft(self):
        from pathlib import Path
        from workflow.helpers import _common as common
        source = "第1章 A\n\n“甲说‘好’。\n\n乙。\n\n第2章 B\n\n“丙。”\n\n“丁‘好’。”\n"
        self.nd = self.create_novel("Space", blank_line_policy="single_blank_between_paragraphs")
        self.bd = self.nd/"batches"/"C1_2"
        self.cli("batch","start","--range","1-2")
        path = self.nd/"source.txt"
        path.write_bytes(source.encode())
        self.cli("batch","check-source","--source",path,"--build-map")
        stage = self.bd/"staging"
        def run(group, action, *args):
            return self.cli(group,action,*args)
        target = 'Chương 1: A\n\n“Anh nói ‘được’.\nTôi muốn về nhà.\n\nChương 2: B\n\n“Cô ấy đi về nhà.\n\n“Con nói ’được‘.”\n'
        key = ("--chunk-id", "scene")
        part = run("batch","w3-next",*key,"--chapters","1-2")
        dest = Path(part["output"])
        dest.write_bytes(target.encode())
        record = run("batch","w3-record",*key,"--output",dest)
        odd = [x for x in record["warnings"] if x["check"]=="unbalanced quotes"]
        self.assertEqual([(r["side"], r["paragraphs"]) for r in odd], [("target",[5])])
        self.assertIn("quote order",str(record["warnings"]))
        self.assertIn("spacing_review",str(record))
        merged = run("integrity","merge-w3-direct")
        self.assertIn("check",json.loads((stage/"w3_newterms_merged.json").read_bytes()))
        intake = run("integrity","intake-raw0","--raw0",next(stage.glob("merged*.txt")))
        run("batch","begin-w4")
        scan = run("radar","scan","--draft","--out",stage/"spots.jsonl")
        window = run("batch","slice-window","--mode","w4-semantic","--chapters","1-2","--out-dir",stage/"slice")
        self.assertEqual(next(iter(window)), "read_parts")
        self.assertIn("out",window)
        pkg = run("batch","build-review-pkg","--out-dir",stage/"review")
        self.assertEqual(pkg["changes"],0)
        for result in [intake,scan,pkg]:
            self.assertEqual(result["spacing_review"]["missing"],1)
        pairs = [(1,"A\nB","X\nY")]
        policy = dict(blank_line_policy="single_blank_between_paragraphs")
        self.assertFalse(common.paragraph_spacing(policy,pairs))
        self.assertEqual(common.paragraph_spacing(policy,[(1,"A\nB","X")])["spacing_review"]["unaligned"],1)
        for mode in ("compact","preserve","zero_blank_lines"):
            self.assertFalse(common.paragraph_spacing(dict(blank_line_policy=mode),[(1,"A\n\nB","X\nY")]))

    def test_relation_preview_and_literal_late_edit(self):
        from pathlib import Path
        import hashlib
        reader, stage = self.reader, self.draft.parent
        (self.bd/"SOURCE_CLEAN.txt").write_bytes("第1章 Book\n雪。\n昔。\n第2章 End\n雪。\n".encode())
        def batch(action, *args):
            return self.cli("batch", action, *args)
        text = "Chương 1: Book\nSnow.\nEarlier.\nChương 2: End\nSnow.\n"
        reader.write_bytes(text.encode())
        (self.bd/"RAW0.txt").write_bytes(text.replace("Earlier","RAW_DIFFERENT").encode())
        master = dict(schema_version=2, updated_at="2026-01-01T00:00:00Z", novel_id=self.nd.name, terms=[
            dict(canonical_id="A", source="雪", target="Snow", category="entity.character",
                 decision_status="branch_b_watchlist", voice="formal speech", usage_note="Name only", locked=True),
            dict(canonical_id="B", source="師", target="Teacher", category="entity.character",
                 decision_status="approved", voice="terse reply")])
        (self.nd/"MASTER_GLOSSARY.json").write_bytes(json.dumps(master).encode())
        edge = {"from":{"ids":["A"]},"to":{"ids":["B"]},"id":"e1","from_ch":1,"through_ch":1,"call":"Sir"}
        cast = self.nd/"CAST_RELATIONS.json"
        cast.write_bytes(json.dumps(dict(schema_version=1,novel_id=self.nd.name,relations=[edge])).encode())
        old = cast.read_bytes()
        change = dict(edge,call="Teacher")
        new = dict(edge,id="e2",from_ch=2,through_ch=2)
        def relation(rows, bad=False, commit=False, raw=False):
            args = [sys.executable,"-B","nwu.py","patch","relation","--novel",self.nd.name,"--stdin","--json"]
            if not commit:
                args.append("--check-only")
            proc = subprocess.run(args,cwd=self.ws,input=json.dumps(rows).encode(),capture_output=True)
            self.assertEqual(proc.returncode!=0,bad,proc.stderr+proc.stdout[:400])
            if not bad:
                return proc.stdout if raw else json.loads(proc.stdout)
        result = relation([change,new])
        self.assertEqual(result["preview"],[dict(id="e1",before=edge,after=change),dict(id="e2",before=None,after=new)])
        sample = relation([dict(new,note="界")],raw=True)
        at_limit = "界" + "x" * (32768 - len(sample))
        exact = relation([dict(new,note=at_limit)],raw=True)
        self.assertEqual(len(exact),32768)
        self.assertIn("preview",json.loads(exact))
        long = relation([dict(new,note=at_limit+"x")])
        self.assertTrue(long["preview_omitted"])
        self.assertNotIn("preview",long)
        self.assertEqual(long["preview_count"],1)
        relation([new,new],bad=True)
        self.assertEqual(cast.read_bytes(),old)
        self.assertEqual(relation([change,new],commit=True)["after_sha"],result["after_sha"])
        batch("begin-w4")
        previous = (stage/"W4.txt").read_bytes()
        approved = hashlib.sha256(previous).hexdigest()
        expected = previous.replace(b"Snow.",b"Snow!",1)
        payload = dict(expected_before_sha=approved,edits=[dict(chapter_id=1,line=2,before="Snow.",after="Snow!")])
        path = stage/"late.json"
        path.write_bytes(json.dumps(payload).encode())
        def apply(*flags):
            return self.cli("patch","apply-reader","--draft","--patch-file",path,*flags)
        preview = apply("--check-only")
        self.assertEqual(preview["after_sha"],hashlib.sha256(expected).hexdigest())
        apply()
        full=batch("build-review-pkg","--out-dir",stage/"firstQA")
        batch("build-review-pkg","--delta-from",full["candidate_sha"],"--out-dir",stage/"lastQA")
        doc=batch("render-report")
        row,=doc.pop("keys")
        reasons=stage/"reasons.json"
        reasons.write_text(json.dumps(dict(doc,notes=[dict(row,group="Tone",reason="Detail for reader")])),encoding="utf8")
        result=batch("render-report","--report-notes",reasons,"--out-dir",stage/"human")
        self.assertEqual(result["candidate_sha"],preview["after_sha"])
        link=Path(result["diff_report"])
        batch("accept-w4","--accept",preview["after_sha"])
        self.assertIn("Detail for reader",link.read_text("utf8"))
        actual = reader.read_bytes()
        self.assertEqual(actual,expected)
        self.assertNotEqual(actual.replace(b"Earlier.",b"Earlier!",1),expected)

    def test_v2_reader_basis_keep_cast_and_real_reading(self):
        reader, stage = self.reader, self.draft.parent
        (self.bd/"SOURCE_CLEAN.txt").write_bytes("第1章 Book\n雪与師。\n昔。\n第2章 End\n雪。\n".encode())
        def batch(action, *args):
            return self.cli("batch", action, *args)
        text = "Chương 1: Book\nSnow and Teacher.\nEarlier.\nChương 2: End\nSnow.\n"
        reader.write_bytes(text.encode())
        (self.bd/"RAW0.txt").write_bytes(text.replace("Earlier","RAW_DIFFERENT").encode())
        master = dict(schema_version=2, updated_at="2026-01-01T00:00:00Z", novel_id=self.nd.name, terms=[
            dict(canonical_id="A", source="雪", target="Snow", category="entity.character",
                 decision_status="branch_b_watchlist", voice="formal speech", usage_note="Name only", locked=True),
            dict(canonical_id="B", source="師", target="Teacher", category="entity.character",
                 decision_status="approved", voice="terse reply")])
        edge = {"from":{"ids":["A"]},"to":{"ids":["B"]},"id":"e1","from_ch":1,"through_ch":1,"call":"Sir"}
        (self.nd/"MASTER_GLOSSARY.json").write_bytes(json.dumps(master).encode())
        (self.nd/"CAST_RELATIONS.json").write_bytes(json.dumps(dict(schema_version=1, novel_id=self.nd.name,
                                                                  relations=[edge])).encode())
        batch("begin-w4")
        draft = stage/"W4.txt"
        self.assertEqual(draft.read_bytes(), reader.read_bytes())
        draft.write_bytes(text.replace("Earlier","Later").encode())
        keep = stage/"intent.json"
        keep.write_bytes(json.dumps([dict(chapter_id=2,line=5,text="Snow.",verdict="HIDDEN")]*2).encode())
        out = stage/"independent"
        report = batch("build-review-pkg","--debug-json", "--keep", keep, "--out-dir", out)
        packet = json.loads((out/"independent.json").read_bytes())
        flat = b"".join(Path(f).read_bytes().split(b"\n",1)[1] for f in report["read_parts"]).decode()
        self.assertEqual(report["required_chapters"], [1,2])
        self.assertEqual(report["changes"],1)
        self.assertEqual(report["keep"],2)
        self.assertEqual(flat.count("[KEEP C2 L5]"),2)
        self.assertIn("Before: Earlier.",flat)
        self.assertNotIn("RAW_DIFFERENT",flat)
        self.assertNotIn("HIDDEN",flat)
        self.assertTrue(any(p.endswith("CAST_RELATIONS.json") for p in packet["knowledge"]))
        self.assertEqual(packet["chapters"]["1"]["relations"], [edge])
        self.assertNotIn("relations", packet["chapters"]["2"])
        for value in ('"call":"Sir"', 'formal speech', 'terse reply', 'Name only', '"locked":true'):
            self.assertIn(value,flat)
        self.assertEqual(len(flat.encode()),report["review_groups"][0]["reading_bytes"])
        expanded = batch("build-review-pkg","--full-scenes","--keep",keep,"--out-dir",stage/"whole")
        whole = b"".join(Path(f).read_bytes() for f in expanded["read_parts"]).decode()
        self.assertIn("### source",whole)
        self.assertIn("### target",whole)
        self.assertIn("昔。",whole)
        # The stage's v1 decision file must never override v2 even on a hit.
        old = dict(term_source="雪", branch="B", expected_target="STALE", ordinary_senses_note="OLD")
        (stage/"w2_decisions.json").write_bytes(json.dumps(dict(w4_watchlist=[old])).encode())
        path = stage/"scan.jsonl"
        self.cli("radar","scan","--draft","--out",path)
        findings = path.read_text(encoding="utf8")
        self.assertNotIn("STALE",findings)
        self.assertIn("watchlist_hit",findings)
        self.assertIn("Snow",findings)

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
        self.cli("batch","build-review-pkg","--debug-json","--keep",keep,"--out-dir",out)
        pkt = cm.read_json_file(out/"independent.json")
        self.assertNotIn("LEAK",str(pkt))
        self.assertEqual(pkt["items"][0]["before_line"],4)
        self.assertEqual(pkt["items"][-1]["keep"],"Tôi giữ câu này.\n")
        digest = cm.sha256_file(self.draft)
        self.draft.write_bytes(self.draft.read_bytes().replace(b"B\n",b"BX\n"))
        self.cli("batch","accept-w4","--accept",digest,error="outside scope")
        self.draft.write_bytes(self.draft.read_bytes().replace(b"BX\n",b"B\n"))
        new = self.draft.read_bytes()
        exports = self.bd/"exports"
        exports.mkdir(exist_ok=True)
        (exports/"old.zip").write_bytes(b"old")
        accepted = self.cli("batch","accept-w4","--accept",digest)
        self.assertIn("C1", accepted["warnings"][0])
        self.assertEqual((exports/"old.zip").read_bytes(), b"old")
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
        cm.atomic_write_json(nd/"MASTER_GLOSSARY.json", dict(schema_version=2, novel_id=nd.name, updated_at="2026-12-01T00:00:00Z", terms=[]))
        cm.atomic_write_json(nd/"CAST_RELATIONS.json", dict(schema_version=1, novel_id=nd.name, relations=[]))
        self.nd = nd
        self.bd = bd = nd/"batches"/"C1_2"
        def batch(*args,**kw):
            return self.cli("batch",*args,**kw)
        def integrity(*args,**kw):
            return self.cli("integrity",*args,**kw)
        batch("start","--range","1-2")
        src = nd/"sample.txt"
        src.write_bytes("第1章 阿松\n火水是酒。\n第2章 牛\n另一种火水。\n".encode())
        batch("check-source","--source",src,"--build-map")
        stage = bd/"staging"
        term = _make_master_term("B01","阿松","A Tùng",variants=["松哥"])
        rule = _make_master_term("B02","火水","rượu lửa",decision_status="branch_c_watchlist",scope="contextual")
        rule["usage_note"] = "Giữ nghĩa thường khi đang nói về nước"
        rule["negative_guards"]=["Giữ nghĩa thường khi đang nói về nước"]
        file = stage/"input.jsonl"
        file.write_bytes(cm.dump_jsonl_bytes([dict(op="add",term=t,target="MASTER_GLOSSARY.json") for t in (term,rule)]))
        proposal = stage/"proposal.jsonl"
        batch("reduce-staging","--stage","w2","--inputs",file,"--out",proposal)
        self.cli("patch","term","--add","--patch-file",proposal)
        integrity("verify-w2-delivery")
        self.assertTrue(cm.read_json_file(bd/"BATCH_STATE.json").get("w2_verified"))
        keep = dict(type="approved_fix",chapter_id=1,scope="line",coord_mode="absolute_line",
                    anchor_ref="C1:L2",source_exact="rượu lửa",verdict_tag="KEEP_EXACT",reason="Chỉ trong quán rượu",
                    provenance="test")
        (nd/"NEGATIVE_KEEP.jsonl").write_bytes(cm.dump_jsonl_bytes([keep]))
        for key,n,translated in [("a",1,"Chương 1: A Tùng\n\"Đây\" là thứ rượu lửa rất ngon."),("b",2,"Chương 2: Bò\n“Một loại nước khác.”")]:
            part = batch("w3-next","--chapters",str(n),"--chunk-id",key)
            c = cm.read_json_file(bd/"BATCH_STATE.json")["w3_chunks"][-1]
            dest = bd/c["output_relpath"]
            assigned = cm.read_utf8_strict(dest.parent/"input.md")
            self.assertIn("Giữ nghĩa thường",assigned)
            self.assertEqual("Chỉ trong quán rượu" in assigned, n==1)
            self.check_sizes(part,dest.parent/"input.md")
            candidate = stage/"candidate.txt"
            candidate.write_bytes(translated.encode())
            state = bd/"BATCH_STATE.json"
            before = state.read_bytes()
            checked = integrity("validate-w3-chunk","--chunk-id",key,"--candidate-file",candidate)
            self.assertFalse(checked["recorded"] or dest.exists())
            self.assertEqual(before,state.read_bytes())
            self.assertIn("updated_at",json.loads(before))
            dest.write_bytes(translated.encode())
            if n == 1:
                sibling = dest.with_name("newterms.tsv")
                def invoke(record=False, *opts, **kw):
                    action = "batch w3-record" if record else "integrity validate-w3-chunk"
                    return self.cli(*action.split(), "--chunk-id", key, *opts, **kw)
                sibling.write_bytes(b"\tA\tB\tother\n")
                invoke(False, error="NEWTERMS_BAD_COLUMNS")
                self.assertEqual(invoke(False,"--candidate-file",candidate)["newterms"],[])
                sibling.write_bytes(b"\xff")
                invoke(True, error="NEWTERMS_INVALID_UTF8")
                self.assertEqual(state.read_bytes(),before)
                sibling.write_bytes(b"\n  \n")
                self.assertEqual(invoke()["newterms"],[])
                sibling.write_bytes("ALT\tTest\tother\n".encode())
                self.assertEqual(invoke()["newterms"][0]["source"],"ALT")
                self.assertEqual(state.read_bytes(),before)
                explicit = candidate.with_suffix(".tsv")
                explicit.write_bytes(b"Other\tHint\tother\n")
                self.assertEqual(invoke(False,"--newterms",explicit)["newterms"][0]["source"],"Other")
                self.assertEqual(invoke(True)["newterms"][0]["source"],"ALT")
                recorded=state.read_bytes()
                invoke(True)
                self.assertEqual(state.read_bytes(),recorded)
            batch("w3-record","--chunk-id",key,"--output",dest)
        report = integrity("merge-w3-direct")
        self.assertIn("mixed double quotes",str(report["check"]))
        self.assertEqual(report["newterms"][0]["source"],"ALT")
        self.assertEqual(report["check_summary"]["total"],sum(len(r["signals"]) for r in json.loads((stage/"w3_newterms_merged.json").read_bytes())["check"]))
        self.assertEqual(report["notes_path"],str(stage/"w3_newterms_merged.json"))
        merged = next(stage.glob("merged*.txt"))
        self.assertIn("ngon.\nChương 2",cm.read_utf8_strict(merged))
        integrity("intake-raw0","--raw0",merged)
        self.assertFalse((bd/"Reader_CURRENT.txt").exists())
        batch("begin-w4")
        semantic = batch("slice-window","--debug-json","--chapters","1-2","--mode","w4-semantic","--out-dir",stage/"semantic")
        native = batch("slice-window","--debug-json","--chapters","1-2","--mode","w4-native","--out-dir",stage/"native")
        self.assertEqual(next(iter(native)), "read_parts")
        self.assertEqual(semantic["draft_sha256"], cm.sha256_file(merged))
        self.assertEqual(native["draft_sha256"], semantic["draft_sha256"])
        self.check_sizes(native,stage/"native/window.json")
        pkg = batch("build-review-pkg","--debug-json","--out-dir",stage/"review")
        self.check_sizes(pkg,stage/"review/independent.json")
        batch("accept-w4","--accept",cm.sha256_file(merged))
        received = merged.read_bytes()
        batch("close")
        self.assertEqual((bd/"Reader_CURRENT.txt").read_bytes(),received)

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

class TestReviewSignals(unittest.TestCase):
    def test_merge_retains_rare_signals_in_mixed_rows(self):
        from workflow.helpers.integrity import _merge_checks
        seam = {"chapters":[2], "lines":[3,7], "signals":[{"check":"join"}]}
        rare = [{"check":"Occurrence unresolved"}, {"check":"unbalanced quotes","side":"target"},
                {"check":"unbalanced quotes"}, {"check":"unknown"}]
        mixed = {"chapters":[1],"signals":[{"check":"dialogue"},{"check":"dialogue by paragraph"},
                                         {"check":"unbalanced quotes","side":"source"}, *rare]}
        issues=[seam,mixed,{"signals":[{"check":"paragraphs"},{"check":"paragraph spacing"}]}]
        original=json.dumps(issues)
        check,summary=_merge_checks(issues,"join")
        self.assertEqual(check,[dict(mixed,signals=rare),seam])
        self.assertEqual((summary["total"],summary["shown"]),(10,5))
        self.assertEqual(sum(summary["by_check"].values()),10)
        self.assertEqual(json.dumps(issues),original)
        self.assertEqual(_merge_checks([],"join"),([] ,dict(total=0,shown=0,by_check={})))
        forms = [{"chapter":1, "paragraphs":{"joined dialogue":[2]}}]
        for noise in ({}, {"spacing_review":{"missing":1}}):
            signal = dict(check="paragraph spacing", form_review=forms, **noise)
            rows = [seam, dict(chapters=[1], signals=[signal])]
            before = json.dumps(rows)
            visible, counts = _merge_checks(rows,"join")
            self.assertEqual(visible, [dict(chapters=[1], signals=[dict(check="paragraph spacing", form_review=forms)]),seam])
            self.assertEqual((counts["total"],counts["shown"]),(2,2))
            self.assertEqual(json.dumps(rows),before)

    def test_slices_and_patterns(self):
        from workflow.helpers import review, radar
        self.assertEqual(review._sliced_chapters({1:{}, 2:dict(source_sliced=True),
                         3:dict(target_sliced=True), 4:dict(source_sliced=True,target_sliced=True)}),[2,3,4])
        self.assertEqual(review._sliced_chapters({5:{}}),[])
        for key in ("pattern","cn_pattern","target_pattern"):
            def compile_one(rx):
                return radar._compile_family([{**dict(pattern="word",mode="regex",cn_is_regex=True,target_is_regex=True),key:rx}])
            for bad in (" ", r"\s+", "(?=a)", "^$"):
                with self.assertRaises(cm.NWUError):
                    compile_one(bad)
            for good in (r"\s{2}", r"”\s+“", "a b"):
                compile_one(good)

from pathlib import Path
import tempfile
import unittest
from workflow.helpers import _common as cm, batch, review


class ReadDeliveryTests(unittest.TestCase):
    def test_whole_chapter_groups_include_utf8_shared_and_keep(self):
        items = [dict(chapter_id=n, line=2, keep="雪"*30000+"\n") for n in (1,2,3)]
        packet = dict(items=items, chapters={n:dict(terms=[0]) for n in (1,2,3)},
                      shared_terms=[dict(usage_note="名"*30000)])
        sources = ["anchor-%d"%n for n in (1,2,3)]
        with tempfile.TemporaryDirectory() as temp:
            paths, groups = review._write_review(Path(temp),packet,sources)
            self.assertEqual([g["chapters"] for g in groups],[[1,2],[3]])
            self.assertEqual(paths,[p for g in groups for p in g["read_parts"]])
            for group in groups:
                body = b"".join(Path(p).read_bytes().split(b"\n",1)[1] for p in group["read_parts"])
                self.assertEqual(len(body),group["reading_bytes"])
                self.assertIn("名".encode()*30000, body)
                for n in (1,2,3):
                    self.assertEqual(f"anchor-{n}".encode() in body, n in group["chapters"])
        packet["items"] = [dict(chapter_id=n, line=3, keep="\r\n") for n in (1,2,3) for _ in range(126)]
        packs = review._review_groups(packet,None)
        self.assertEqual([len(p["items"]) for p,_ in packs],[126,126,126])

    def test_source_evidence_old_label_and_scope(self):
        from types import SimpleNamespace
        scene = dict(source="雪\n",target="Dawn\n",source_line=1,target_line=2)
        evidence = {4:["月"]}
        changes = [dict(chapter_id=4,before="Earlier\n",after="Dawn\n",before_line=2,after_line=2)]
        terms = [dict(canonical_id="one", source="月", target="Moon", decision_status="approved"),
                 dict(canonical_id="two", source="夜", target="Dark", decision_status="approved",
                      uses=[dict(from_chapter=1,through_chapter=3,target="Earlier"),
                            dict(from_chapter=6,target="Future")]),
                 dict(canonical_id="three", source="雪", target="Snow", decision_status="approved",
                      scope="chapter",uses=[dict(from_chapter=5,through_chapter=5,target="Name")])]
        result = review._prepare_scenes(None,dict(terms=terms),{}, {},changes,{4:scene},
                                        {4:SimpleNamespace(start_line=1)},[],evidence)
        self.assertEqual([r["canonical_id"] for r in result],["one","two"])
        self.assertEqual(result[1]["past_clues"],["Earlier"])

    def test_guard_after_reader_prefix_and_term_boundaries(self):
        from workflow.helpers import radar
        profile = dict(chapter_heading_regex=r"^第[0-9]+章.*", false_heading_guards=[{"pattern":r"^Chương 9: Fake"}])
        body = "*** Chương 1: One\nA\n*** Chương 9: Fake\nB\n*** Chương 2: Two\n"
        parts = radar._parse_chapters_for_radar(body.encode(),profile,"reader")
        self.assertEqual([p.chapter_num for p in parts],[1,2])
        self.assertIn("Fake",parts[0].body_text)
        for label,text in [("Hà","Hàng"),("É","Étude"),("Art","AI_Art"),("Art","Artist")]:
            self.assertFalse(radar._compile_term_rx(label).search(text))
        self.assertTrue(radar._compile_term_rx("中").search("他中語"))

    def test_verified_read_parts(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d).resolve()
            for content in ("a"*36000, "x\n"*750):
                self.assertEqual(cm.read_parts(folder, content.encode(), direct=True), [])
            data = ("🌸"*12000 + "\r\n" + "x\n"*751).encode()
            parts = cm.read_parts(folder, data, direct=True)
            self.assertGreater(len(parts), 2)
            for path in map(Path,parts):
                raw = path.read_bytes()
                self.assertLessEqual(len(raw), 36000)
                self.assertLessEqual(len(raw.decode().splitlines()), 750)
            Path(parts[-1]).write_bytes(b"changed")
            with self.assertRaises(cm.NWUError):
                cm.read_parts(folder, data, direct=True, verify=True)

    def test_shared_index_zero_and_short_stale_part(self):
        packet = dict(shared_terms=["Shared zero"], chapters={1:dict(terms=[0,"Unique"]),2:dict(terms=[0])})
        flat = cm.scene_text(packet)
        self.assertEqual(flat.count("Shared zero"),1)
        self.assertIn("C1,2",flat)
        self.assertIn("Unique",flat)
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d).resolve()
            (folder/"read_part_01.md").write_bytes(b"stale")
            with self.assertRaises(cm.NWUError):
                cm.read_parts(folder,b"short",direct=True,verify=True)

    def test_keep_order_and_deletion(self):
        items = [dict(chapter_id=7,line=n,keep="\r\n" if n==8 else "echo\n") for n in range(44)]
        items.append(dict(chapter_id=7,before_line=50,after_line=49,before="bye\n",after=""))
        text = review.review_text(dict(items=items, chapters={}, shared_terms=[]))
        self.assertEqual(text.count("[KEEP "),44)
        self.assertIn("[EMPTY LINE]",text)
        self.assertIn("[DELETED]",text)
        with self.assertRaises(cm.NWUError):
            review.review_text(dict(items=[dict(chapter_id=7,line=2)], chapters={}, shared_terms=[]))

    def test_compact_scope_and_debt(self):
        t = dict(source="River",target="Water",canonical_id="E1",decision_status="approved",
                 remark="Migrated from historical milestones: obsolete | verify this | keep",
                 target_lock="ceo_lock",source_context_short="past")
        ids = set()
        old = batch._window_glossary([t],[],"River")[0][0]
        new = batch._window_glossary([t],[],"River",compact=True,debt=ids)[0][0]
        self.assertIn("obsolete",old)
        self.assertNotIn("obsolete",new)
        self.assertIn("verify this | keep",new)
        self.assertIn("CEO_LOCK",new)
        self.assertEqual(ids,{"E1"})
        self.assertFalse(batch._compact_mode({}))
        self.assertTrue(batch._compact_mode({"pack_mode":"compact_v1"}))
        for value in (None, False, True, "future"):
            with self.assertRaises(cm.NWUError):
                batch._compact_mode({"pack_mode":value})

# Release 13 cases
import unittest

class TestRevision13(unittest.TestCase):
    def test_watch_identity_across_delivery_and_windows(self):
        from workflow.helpers import batch, terms
        term = dict(canonical_id="T1", source="Rose", target="R", decision_status="branch_b_watchlist")
        for name, aliases, wid, valid in [("Rose", [], "T1", True), ("Rosa", ["Rose"], "T1", True),
                                          ("Rosa", [], "T1", False), ("Rose", [], "T2", False),
                                          ("Rose", [], None, True)]:
            row = dict(term_source=name, branch="B", source_variants=aliases,
                       expected_target="R", ordinary_senses_note="CHECK_FLOWER")
            if wid:
                row["canonical_id"] = wid
            watch = terms.normalize_watch([row], strict=True)
            self.assertEqual(terms.watch_matches_term(watch[0], term), valid)
            rows, _, _ = batch._window_glossary([term], watch, "Rose", compact=True)
            self.assertEqual("CHECK_FLOWER" in rows[0], valid)

    def test_estimates_keep_and_numbering(self):
        from types import SimpleNamespace
        from workflow.helpers import review, _common as c, batch
        scene = dict(source="a\nb\nc",target="A\nB\nC",source_line=7,target_line=21)
        keep = dict(chapter_id=1,keep="B",line=22)
        packet = dict(chapters={1:scene},items=[keep,keep])
        base = {1:SimpleNamespace(raw_bytes=b"A\nB\nC",start_line=21)}
        snippets = review._reading_sources(packet["items"],packet["chapters"],base)
        self.assertEqual(snippets, ["Source [L8]: b"]*2)
        flat = review.review_text(packet,snippets)
        self.assertEqual(flat.count("[KEEP C1 L22]\nB\nSource [L8]: b"),2)
        self.assertIn("[L22] B",c.scene_text(packet,numbered=True))
        changes = [dict(chapter_id=1,before="A",after="",before_line=21,after_line=21),
                   dict(chapter_id=1,before="",after="C",before_line=23,after_line=23)]
        projected = review._reading_sources([keep,*changes],packet["chapters"],base)
        self.assertTrue(all("ESTIMATED" in row for row in projected))
        scene["source"]="a\n\nc"
        self.assertIn("ESTIMATED",review._reading_sources([keep],packet["chapters"],base)[0])
        prefix = "brief_"+c.sha256_bytes(b"x")[:16]+".md"
        prev = dict(status="assigned",chapter_id=1,chapters=[1],chunk_id="A",prefix=prefix)
        def context(cid):
            ch = dict(chapters=[2],chunk_id="B")
            batch._context(base,None,None,None,dict(w3_chunks=[prev]),ch,cid,"x")
            return ch.get("check_seam",False)
        self.assertFalse(context("A"))
        self.assertTrue(context("X"))


class TestIndependentInputs(unittest.TestCase):

    def test_large_cast_narration_and_group_triggers(self):
        from workflow.helpers.terms import relations_for

        def edge(key, speaker):
            return {"id": key, "from": speaker, "to": {"ids": ["T"]},
                    "from_ch": 2, "through_ch": 4}

        label = {"triggers": ["Narrator"]}
        rows = [edge("Narrator_to_T", label), edge("narration_to_T", label),
                edge("viewpoint", {}), edge("players_to_T", {"triggers": ["Players"]}),
                edge("narrator_with_id", {"ids": ["S"]})]
        terms = [dict(canonical_id="T", source="Robin", target="Robin"),
                 dict(canonical_id="S", source="Alex", target="Alex")]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = dict(schema_version=1, novel_id=root.name, relations=rows)
            (root / "CAST_RELATIONS.json").write_bytes(json.dumps(doc).encode().ljust(4097))

            def selected(text, tail="", chapter=2):
                return [r["id"] for r in relations_for(root, terms, "main", [chapter], text, tail)]

            voices = [r["id"] for r in rows[:3]]
            self.assertEqual(selected("Robin"), voices)
            self.assertEqual(selected("Robin", "Players"), voices + ["players_to_T"])
            self.assertEqual(selected("Alex and Robin"), voices + ["narrator_with_id"])
            self.assertEqual(selected("Players and Alex"), [])
            self.assertEqual(selected("Robin", chapter=5), [])

    def test_neutral_projection_keeps_evidence(self):
        row = dict(canonical_id="A", target="A", locked=True, usage_note="winter only",
                   remark="C12 | [Deep QA] This must be correct. | C15 only")
        clean = review.qa_term(row)
        self.assertEqual(clean["usage_note"], "winter only")
        self.assertTrue(clean["locked"])
        self.assertIn("C12",clean["remark"])
        self.assertIn("C15 only",clean["remark"])
        self.assertNotIn("correct",clean["remark"])
        self.assertIn("correct",row["remark"])
        self.assertEqual(review.qa_term({"remark":"field note"})["remark"],"field note")

    def test_paired_marks_by_paragraph(self):
        from workflow.helpers.integrity import _target_bracket_alerts
        self.assertEqual(_target_bracket_alerts("【A】\nB", ["【X】","Y"]), [])
        self.assertEqual(_target_bracket_alerts("【A】", ["【X】","Y"]), [1])
        self.assertEqual(_target_bracket_alerts("【A】\nB\nC", ["【X","Y】","《Z》"]), [1,2,3])
        self.assertEqual(_target_bracket_alerts("A\n"*37, ["【X】"]*37), list(range(1,38)))

        self.assertEqual(_target_bracket_alerts("【A\nB】", ["【X","Y】"]), [])
        self.assertEqual(_target_bracket_alerts("【A\nB", ["【X","Y"]), [1])
        self.assertEqual(_target_bracket_alerts("【A\nB】\nC", ["【X","Y","Z】"]), [1,3])
