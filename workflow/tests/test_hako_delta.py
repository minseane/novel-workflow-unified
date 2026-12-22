"""Offline unit tests for Hako remote-delta, selective undo, temp cleanup, note anchor, and certification removal."""

from __future__ import annotations

import ast
import hashlib
import html
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest import mock
from urllib.parse import parse_qs

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from workflow.helpers import _common as cm  # noqa: E402
from workflow.publishers import base as pub_base  # noqa: E402
from workflow.publishers import hako as hako_pub  # noqa: E402


SITE = "https://docln.sbs"
SENTINEL = "UNTOUCHED_FULLTEXT_SENTINEL_PARAGRAPH_9f8e7d6c5b4a"
PAD = "<p>Đoạn đệm trung gian đủ dài để tách xa phần chưa sửa khỏi đoạn đang sửa trong cùng chương.</p>"


def _make_html_form(action: str, **fields: object) -> str:
    body = f'<form method="post" action="/action/{action}"><input name="_token" value="tok">'
    for key, value in fields.items():
        if key == "content":
            body += f'<textarea name="content">{html.escape(str(value))}</textarea>'
        else:
            seq = value if isinstance(value, list) else [value]
            for v in seq:
                body += f'<input name="{key}" value="{html.escape(str(v), quote=True)}">'
    return body + "</form>"


def _make_fake_hako_server(
    *,
    chapters: dict[str, list[str]],
    titles: dict[str, str],
    rows: dict[str, dict[str, str]],
    notes: dict[str, dict[str, str]],
    topic: list[str] | None = None,
    batch_create_map: list[tuple[str, str]] | None = None,
):
    topic_list = topic if topic is not None else []
    request = mock.Mock()

    def get(url: str, **kwargs):
        ident = url.split("/")[-2]
        if "/thao-luan/" in url:
            body = '<div id="navbar-user"><a href="/thanh-vien/6"></a></div><div id="ln-comment-1"></div>' + "".join(topic_list)
        elif "/index?" in url:
            body = "/action/series/2/manage"
        elif url.endswith("/manage"):
            parts = []
            for k, seq in chapters.items():
                parts.append(f'<h3 class="font-bold text-lg text-gray-800 dark:text-gray-100">{titles[k]}</h3>')
                for kind, x in [("book", k)] + [("chapter", i) for i in seq]:
                    parts.append(f"/action/{kind}/{x}/edit openModal('{SITE}/action/{kind}/{x}/delete'")
                    parts.append(f' href="/ai-dich/2-demo/c{x}-title"')
            body = "".join(parts)
        elif url.endswith("/order"):
            if ident == "2":
                body = _make_html_form("order/book", series_id="2", **{"order[]": list(chapters)})
            else:
                body = _make_html_form("order/chapter", book_id=ident, **{"order[]": chapters[ident]})
        elif url.endswith("/edit"):
            if "/book/" in url:
                if ident not in chapters:
                    return Obj(status=404)
                body = _make_html_form("book/update", book_id=ident, title=titles[ident], download="")
            elif ident not in rows:
                return Obj(status=404)
            else:
                ch_notes = notes.get(ident, {})
                body = _make_html_form("chapter/update", **rows[ident]) + "\nnotes: " + json.dumps(
                    [{"id": k, "content": v} for k, v in ch_notes.items()],
                    ensure_ascii=False,
                )
        elif url.endswith("/delete"):
            kind = url.split("/")[-3]
            body = _make_html_form(kind + "/destroy", delete_reason="", **{kind + "_id": ident})
        elif url.endswith("/move-chapters"):
            body = _make_html_form("book/move-chapters", book_id=ident)
        elif "book=" in url:
            body = _make_html_form(
                "chapter/" + ("batch-" if "batch-" in url else "") + "store",
                book_id=url.split("book=")[1],
                chapters_file="",
            )
        else:
            raise AssertionError(f"Unexpected GET URL: {url}")
        return Obj(status=200, text=lambda b=body: b, url=url)

    def post(url: str, **kw):
        fields = kw.get("form") or kw.get("multipart") or parse_qs(kw["data"])
        path = url.split("/action/")[1]
        location = "/action/series/2/manage"
        if path == "chapter/update":
            cid = fields["chapter_id"]
            rows[cid] = {k: fields[k] for k in rows[cid]}
        elif path == "chapter/store":
            bid = fields["book_id"]
            chapters[bid].append("99")
            rows["99"] = {
                "chapter_id": "99",
                "title": fields["title"],
                "complete": fields["complete"],
                "content": fields["content"],
            }
            location = "/action/chapter/99/edit"
        elif path == "chapter/batch-store":
            bid = fields["book_id"]
            to_make = batch_create_map if batch_create_map is not None else [("101", "Ch A"), ("102", "Ch B")]
            for new_cid, new_title in to_make:
                chapters[bid].append(new_cid)
                rows[new_cid] = {
                    "chapter_id": new_cid,
                    "title": new_title,
                    "complete": "1",
                    "content": f"<p>Body {new_title}</p>",
                }
            return Obj(status=200, text=lambda: "")
        elif path == "book/move-chapters":
            dest = fields["book_id"]
            link = fields["chapter_links"]
            cid = link.rsplit("/c", 1)[1].split("-", 1)[0]
            for seq in chapters.values():
                if cid in seq:
                    seq.remove(cid)
            chapters[dest].append(cid)
        elif path == "chapter/destroy":
            cid = fields["chapter_id"]
            for seq in chapters.values():
                if cid in seq:
                    seq.remove(cid)
            rows.pop(cid, None)
        elif path == "note/destroy":
            nid = fields["note_id"]
            for ch_notes in notes.values():
                ch_notes.pop(nid, None)
            return Obj(status=200, json=lambda: {"status": "success"})
        else:
            raise AssertionError(f"Unexpected POST path: {path}")
        return Obj(status=302, headers={"location": location})

    request.get.side_effect = get
    request.post.side_effect = post
    return request, get, post


class TestHakoDeltaAndCleanup(unittest.TestCase):
    def test_inspect_infers_only_unambiguous_scope_and_never_adopts(self):
        parser = hako_pub.build_parser()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            def scope(*flags):
                return hako_pub._inspect_scope(root, parser.parse_args(["inspect", *flags]))
            expected = (SITE, "8", "9", "translation")
            self.assertEqual(scope("--site", SITE, "--series", "8", "--book", "9",
                                   "--category", "translation"), expected)
            path = root / "novels" / "demo" / "publish" / "hako_ledger.json"
            path.parent.mkdir(parents=True)
            ledger = dict(novel_id="demo", base_url=SITE, series_id=8, section="truyen",
                          chapters={"1": {"book_id": 9}})
            def check(*flags, missing=None):
                before = json.dumps(ledger).encode()
                path.write_bytes(before)
                if missing:
                    with self.assertRaisesRegex(hako_pub.HakoPublishError, missing):
                        scope("--novel", "demo", *flags)
                else:
                    self.assertEqual(scope("--novel", "demo", *flags), expected)
                self.assertEqual(path.read_bytes(), before)
            check(missing="--category")
            check("--category", "translation")
            ledger["category"] = "translation"
            check()
            ledger["book_id"] = "9"
            ledger["chapters"]["2"] = {"book_id": "10"}
            check(missing="--book")
            check("--book", "9")
            with self.assertRaises(hako_pub.HakoPublishError):
                scope("--novel", "demo", "--series", "7", "--book", "9")
            ledger.update(book_id=None, chapters={})
            check(missing="--book")

    def test_old_certifications_and_egress_receipt_removed(self) -> None:
        self.assertFalse(hasattr(hako_pub, "check_hako_egress_consent"))
        self.assertFalse(hasattr(hako_pub, "_reviewed_reader"))

        src = (_REPO_ROOT / "workflow" / "publishers" / "hako.py").read_text(encoding="utf-8")
        self.assertNotIn("verify_egress_consent_for_files", src)
        self.assertNotIn("egress_consent.json", src)
        self.assertNotIn("evaluate_review", src)
        self.assertNotIn("resolve_choice", src)
        self.assertNotIn("workflow.helpers.review", src)
        self.assertNotIn("canary-confirmed", src)
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                self.assertNotEqual(node.module, "workflow.helpers.review")

        with tempfile.TemporaryDirectory() as td:
            ws = Path(td).resolve()
            doc = hako_pub.HakoPublisherAdapter().doctor(ws)
            self.assertNotIn("egress_consent_contract", doc)
            self.assertIn("write_gate", doc)

            # Bare sync --apply still fails closed; removed --canary-confirmed flag fails usage.
            with self.assertRaises(hako_pub.HakoPublishError) as ctx:
                hako_pub._dispatch(["--workspace", str(ws), "sync", "--novel", "demo", "--apply"])
            self.assertEqual(ctx.exception.code, "HAKO_EXACT_PACKET_REQUIRED")

            with self.assertRaises(cm.NWUError) as uctx:
                hako_pub._dispatch(["--workspace", str(ws), "sync", "--novel", "demo", "--canary-confirmed"])
            self.assertEqual(uctx.exception.code, "CLI_USAGE_ERROR")

    def test_bundle_local_state_author_notes_kept_and_reader_compare(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td).resolve()
            nd = ws / "novels" / "demo"
            bd = nd / "batches" / "C1_1"
            bd.mkdir(parents=True)
            ch_text = (
                "Chương 1: Mở đầu\n\n"
                "Đoạn một[[note: Giải thích ngắn]].\n\n"
                "---\n\n"
                "Chính văn sau ngắt cảnh phải được giữ nguyên.\n\n"
                "Lời tác giả: Cảm ơn đã đọc.\n"
            )
            (bd / "Reader_CURRENT.txt").write_text(ch_text, encoding="utf-8")
            (bd / "BATCH_STATE.json").write_text(json.dumps({"chapters_hold": []}), encoding="utf-8")
            out_dir = ws / "bundle"
            profile = {"chapter_heading_regex": r"^Chương\s+(\d+)", "false_heading_guards": []}

            with mock.patch.object(cm, "load_novel_profile", return_value=profile), mock.patch.object(
                cm, "load_batch_state", return_value={"chapters_hold": []}
            ):
                res, _ = hako_pub._dispatch(
                    [
                        "--workspace", str(ws),
                        "export-bundle",
                        "--novel", "demo",
                        "--batch", "C1_1",
                        "--chapters", "1",
                        "--out-dir", str(out_dir),
                        "--note-mode", "keep",
                    ]
                )
            self.assertEqual(res["bundle_state"], "LOCAL_BUNDLE")
            self.assertFalse(res["remote_authorized"])
            bdoc = json.loads((out_dir / "publish_bundle.json").read_text(encoding="utf-8"))
            self.assertNotIn("review", bdoc)
            exported_ch = (out_dir / "ch_0001.txt").read_text(encoding="utf-8")
            self.assertIn("Chính văn sau ngắt cảnh phải được giữ nguyên.", exported_ch)
            self.assertIn("Lời tác giả: Cảm ơn đã đọc.", exported_ch)
            self.assertIn("[[note: Giải thích ngắn]]", exported_ch)

            v_bytes = hako_pub.verify_bundle(out_dir, res["bundle_sha256"])
            self.assertEqual(v_bytes["status"], "BYTES_VERIFIED")
            self.assertFalse(v_bytes["reader_matched"])
            self.assertFalse(v_bytes["remote_authorized"])
            self.assertNotIn("reader_review_verified", v_bytes)

            with mock.patch.object(cm, "load_novel_profile", return_value=profile):
                v_ok = hako_pub.verify_bundle(out_dir, res["bundle_sha256"], workspace=ws, compare_reader=True)
                self.assertEqual(v_ok["status"], "OK")
                self.assertTrue(v_ok["reader_matched"])
                self.assertFalse(v_ok["remote_authorized"])

                (bd / "Reader_CURRENT.txt").write_text(ch_text + "Dòng mới.\n", encoding="utf-8")
                with self.assertRaises(hako_pub.HakoPublishError) as dctx:
                    hako_pub.verify_bundle(out_dir, res["bundle_sha256"], workspace=ws, compare_reader=True)
                self.assertEqual(dctx.exception.code, "HAKO_READER_MISMATCH")

            # HOLD chapter is still blocked from export-bundle.
            with mock.patch.object(cm, "load_novel_profile", return_value=profile), mock.patch.object(
                cm, "load_batch_state", return_value={"chapters_hold": [1]}
            ):
                with self.assertRaises(hako_pub.HakoPublishError) as hctx:
                    hako_pub._load_reader_for_export(ws, "demo", "C1_1", "1")
                self.assertEqual(hctx.exception.code, "HAKO_SCOPE")

    def test_reader_chapters_hook_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td).resolve()
            nd = ws / "novels" / "demo"
            nd.mkdir(parents=True)
            raw = "Chương 2: Thứ hai\n\nNội dung.\n".encode("utf-8")
            sl = cm.ChapterSlice(
                chapter_num=2,
                heading_line="Chương 2: Thứ hai",
                start_byte=0,
                end_byte=len(raw),
                start_line=1,
                end_line=3,
                raw_bytes=raw,
                sha256=hashlib.sha256(raw).hexdigest(),
                body_text="\nNội dung.",
            )
            profile = {"chapter_heading_regex": r"^Chương\s+(\d+)", "false_heading_guards": []}
            reader_fn = mock.Mock(return_value=[sl])
            with mock.patch.object(cm, "load_novel_profile", return_value=profile), mock.patch.object(
                cm, "reader_chapters", reader_fn, create=True
            ):
                got = hako_pub._load_chapters_from_reader(ws, "demo", None, "2", edition_id="ed2")
            self.assertEqual(got[0]["chapter_num"], 2)
            self.assertEqual(got[0]["title"], "Chương 2: Thứ hai")
            reader_fn.assert_called_once_with(cm.resolve_real(nd), profile, [2], edition_id="ed2", batch_id=None)

            with mock.patch.object(cm, "load_novel_profile", return_value=profile), mock.patch.object(
                cm, "reader_chapters", reader_fn, create=True
            ):
                with self.assertRaises(hako_pub.HakoPublishError) as mctx:
                    hako_pub._load_chapters_from_reader(ws, "demo", None, "2,99", edition_id="ed2")
                self.assertEqual(mctx.exception.code, "HAKO_MISSING_REQUESTED_CHAPTERS")

    def test_sync_packet_delta_noop_cleanup_and_reconcile(self) -> None:
        before_html = f"<p>{SENTINEL}</p>{PAD}<p>Anh mở cửa[note7] và nhìn ra.</p><p>Hết chương.</p>"
        before_row = {"chapter_id": "42", "title": "Ch 42", "complete": "1", "content": before_html}
        item = hako_pub.build_http_update_item(42, before_row, [["mở cửa", "đóng cửa"]], reason="fix typo")
        after_row = item["after"]
        self.assertIn("[note7]", after_row["content"])
        order = (["9"], ["42"])
        packet = {
            "site": SITE,
            "novel": "demo",
            "batch": "C42_42",
            "series": "8",
            "book": "9",
            "category": "convert",
            "owner": "self",
            "purpose": "update",
            "expires": "2099-01-01T00:00:00Z",
            "order_sha256": hako_pub._digest(order),
            "items": [item],
        }
        with tempfile.TemporaryDirectory() as td:
            pkt_path = Path(td).resolve() / "update.json"
            pkt_path.write_text(json.dumps(packet, ensure_ascii=False), encoding="utf-8")
            ledger = {
                "novel_id": "demo",
                "base_url": SITE,
                "series_id": "8",
                "book_id": "9",
                "chapters": {
                    "42": {
                        "chapter_id": "42",
                        "book_id": "9",
                        "remote_backups": {"old": {"content": SENTINEL}},
                    }
                },
            }
            request = mock.Mock()
            request.post.return_value = Obj(status=302, headers={"location": "/action/series/8/manage"})
            persist = mock.Mock()

            # Dry-run leaves packet intact and marks preview_only / remote_authorized=False.
            with mock.patch.object(hako_pub, "_inventory", return_value=order), mock.patch.object(
                hako_pub, "_editor", return_value=(before_row, "tok")
            ):
                dry = hako_pub._http_updates(request, packet, ledger, persist, False, packet_path=pkt_path, run_id="r1")
            self.assertEqual(dry["status"], "DRY_RUN")
            self.assertNotIn("category", ledger)
            self.assertTrue(dry["preview_only"])
            self.assertFalse(dry["remote_authorized"])
            self.assertIn(SENTINEL, pkt_path.read_text(encoding="utf-8"))
            self.assertIsNone(hako_pub.get_last_remote_edit(ledger, "42"))

            # Apply succeeds -> delta saved, edited_segments returned, temp text & packet scrubbed.
            with mock.patch.object(hako_pub, "_inventory", return_value=order), mock.patch.object(
                hako_pub, "_editor", side_effect=[(before_row, "tok"), (after_row, "tok")]
            ):
                res = hako_pub._http_updates(request, packet, ledger, persist, True, packet_path=pkt_path, run_id="r1")
            self.assertEqual(res["status"], "OK")
            self.assertEqual(ledger["category"], packet["category"])
            self.assertTrue(res["packet_cleaned"])
            rec = res["results"][0]
            self.assertEqual(rec["action"], "UPDATED_READBACK_VERIFIED")
            self.assertTrue(rec["outside_unchanged"])
            self.assertEqual(len(rec["edited_segments"]), 1)
            self.assertIn("đóng cửa", rec["edited_segments"][0]["readback_excerpt"])
            self.assertNotIn(SENTINEL, rec["edited_segments"][0]["readback_excerpt"])

            entry = ledger["chapters"]["42"]
            self.assertEqual(entry["sync_status"], "remote_verified")
            self.assertNotIn("remote_before", entry)
            self.assertNotIn("remote_backups", entry)
            self.assertNotIn("intended_sha256", entry)
            self.assertNotIn("packet_sha256", entry)
            self.assertNotIn(SENTINEL, json.dumps(ledger, ensure_ascii=False))
            self.assertNotIn(SENTINEL, pkt_path.read_text(encoding="utf-8"))
            self.assertTrue(json.loads(pkt_path.read_text(encoding="utf-8"))["cleaned"])

            delta = hako_pub.get_last_remote_edit(ledger, "42")
            assert delta is not None
            self.assertEqual(delta["source"], "remote_editor")
            self.assertEqual(delta["operation"], "sync")
            self.assertEqual(delta["target"]["chapter_id"], "42")
            self.assertEqual(len(delta["hunks"]), 1)
            self.assertEqual(delta["hunks"][0]["before"], "mở cửa")
            self.assertEqual(delta["hunks"][0]["after"], "đóng cửa")
            self.assertNotIn(SENTINEL, delta["hunks"][0]["left_context"])

            # NOOP sync does NOT overwrite existing useful last_remote_edit.
            saved_delta = json.loads(json.dumps(delta))
            request.reset_mock()
            with mock.patch.object(hako_pub, "_inventory", return_value=order), mock.patch.object(
                hako_pub, "_editor", return_value=(after_row, "tok")
            ):
                noop_res = hako_pub._http_updates(request, packet, ledger, persist, True, run_id="r2")
            self.assertEqual(noop_res["results"][0]["action"], "NOOP")
            request.post.assert_not_called()
            self.assertEqual(hako_pub.get_last_remote_edit(ledger, "42"), saved_delta)

    def test_sync_packet_429_preserves_pending_until_reconciled(self) -> None:
        before_row = {"chapter_id": "42", "title": "Ch 42", "complete": "1", "content": f"<p>{SENTINEL}</p>{PAD}<p>cũ</p>"}
        item = hako_pub.build_http_update_item(42, before_row, [["cũ", "mới"]], reason="fix")
        after_row = item["after"]
        order = (["9"], ["42"])
        packet = {
            "site": SITE,
            "novel": "demo",
            "batch": "C42_42",
            "series": "8",
            "book": "9",
            "category": "convert",
            "owner": "self",
            "purpose": "update",
            "expires": "2099-01-01T00:00:00Z",
            "order_sha256": hako_pub._digest(order),
            "items": [item],
        }
        with tempfile.TemporaryDirectory() as td:
            pkt_path = Path(td).resolve() / "update.json"
            pkt_path.write_text(json.dumps(packet, ensure_ascii=False), encoding="utf-8")
            ledger = {"novel_id": "demo", "base_url": SITE, "series_id": "8", "book_id": "9", "chapters": {"42": {"chapter_id": "42"}}}
            request = mock.Mock()
            request.post.return_value = Obj(status=429, headers={"Retry-After": "45"})
            with mock.patch.object(hako_pub, "_inventory", return_value=order), mock.patch.object(
                hako_pub, "_editor", return_value=(before_row, "tok")
            ):
                with self.assertRaises(hako_pub.HakoPublishError) as rctx:
                    hako_pub._http_updates(request, packet, ledger, mock.Mock(), True, packet_path=pkt_path, run_id="r429")
            self.assertEqual(rctx.exception.code, "HAKO_RATE_LIMIT")
            self.assertNotIn("category", ledger)
            self.assertIsNotNone(rctx.exception.details.get("retry_after"))
            entry = ledger["chapters"]["42"]
            self.assertEqual(entry["sync_status"], "unknown_submit")
            self.assertEqual(entry["remote_before"], before_row)
            self.assertNotIn("remote_backups", entry)
            self.assertIn(SENTINEL, pkt_path.read_text(encoding="utf-8"))

            # Reconcile BEFORE_OBSERVED without confirmation keeps pending data intact.
            with mock.patch.object(hako_pub, "_inventory", return_value=order), mock.patch.object(
                hako_pub, "_editor", return_value=(before_row, "tok")
            ):
                r1 = hako_pub._http_updates(request, packet, ledger, mock.Mock(), False, reconcile=True, packet_path=pkt_path)
            self.assertEqual(r1["status"], "UNKNOWN_SUBMIT")
            self.assertIn("remote_before", entry)
            self.assertIn(SENTINEL, pkt_path.read_text(encoding="utf-8"))

            # Reconcile AFTER_VERIFIED saves delta, clears remote_before, scrubs packet.
            with mock.patch.object(hako_pub, "_inventory", return_value=order), mock.patch.object(
                hako_pub, "_editor", return_value=(after_row, "tok")
            ):
                r2 = hako_pub._http_updates(request, packet, ledger, mock.Mock(), False, reconcile=True, packet_path=pkt_path, run_id="r429")
            self.assertEqual(r2["status"], "RECONCILED")
            self.assertNotIn("remote_before", entry)
            self.assertNotIn(SENTINEL, pkt_path.read_text(encoding="utf-8"))
            self.assertEqual(hako_pub.get_last_remote_edit(ledger, "42")["hunks"][0]["after"], "mới")

    def test_editor_body_preserves_unrelated_markup_and_notes(self):
        before = "<p>First[note1]</p><p><em>Second</em></p>"
        good = before.replace("First", "Fixed")
        self.assertEqual(hako_pub._checked_editor_content(before, good), good)
        for bad in ("<p>Fixed</p>", good.replace("[note1]", ""), good.replace("Second", "Missing")):
            with self.assertRaises(hako_pub.HakoPublishError):
                hako_pub._checked_editor_content(before, bad)

    def test_manage_edit_undo_partial_noop_move_and_cleanup(self) -> None:
        chapters = {"3": ["7"], "4": []}
        titles = {"3": "Tập 1", "4": "Tập 2"}
        init_html = (
            f"<p>{SENTINEL}</p>{PAD}"
            "<p>Câu một sai_a cần sửa.</p>"
            "<p>Câu hai sai_b cần sửa.</p>"
            "<p>Câu ba giữ nguyên.</p>"
        )
        rows = {"7": {"chapter_id": "7", "title": "Ch 7", "complete": "1", "content": init_html}}
        notes = {"7": {"12": "Ghi chú gốc", "99": "Ghi chú người dùng"}}
        request, _get, post = _make_fake_hako_server(chapters=chapters, titles=titles, rows=rows, notes=notes)
        ledger: dict = {"novel_id": "demo", "base_url": SITE, "chapters": {"1": {"chapter_id": "7", "book_id": "3"}}}

        def run_manage(run_id: str, op: str, *, apply: bool = True, **kwargs):
            td = tempfile.TemporaryDirectory()
            self.addCleanup(td.cleanup)
            scope = Path(td.name).resolve()
            # Keep an unrelated file to verify cleanup does not delete real user files/permissions.
            keep_file = scope / "staging" / "egress_consent.json"
            keep_file.parent.mkdir(parents=True)
            keep_file.write_text('{"keep": true}', encoding="utf-8")
            job = {
                "run": run_id,
                "novel": "demo",
                "site": SITE,
                "series": "2",
                "category": "convert",
                "book": kwargs.pop("book", "3"),
                "op": op,
                "expires": "2099-01-01T00:00:00Z",
                **kwargs,
            }
            (scope / "request.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
            args = Obj(apply=False, reconcile=False, novel="demo", packet=run_id)
            preview = hako_pub._manage(request, scope, args, SITE, ledger, mock.Mock())
            self.assertEqual(preview["status"], "DRY_RUN")
            if not apply:
                return scope, preview, None
            args.apply = True
            res = hako_pub._manage(request, scope, args, SITE, ledger, mock.Mock())
            self.assertEqual(keep_file.read_text(encoding="utf-8"), '{"keep": true}')
            return scope, preview, res

        # 1. Tampered prepared.json is rejected on --apply even without egress receipt.
        with tempfile.TemporaryDirectory() as td:
            scope = Path(td).resolve()
            job = {
                "run": "tamper",
                "novel": "demo",
                "site": SITE,
                "series": "2",
                "category": "convert",
                "book": "3",
                "op": "edit",
                "id": "7",
                "reason": "test",
                "before_sha256": hako_pub._digest(rows["7"]),
                "edits": [["sai_a", "đúng_a"]],
                "expires": "2099-01-01T00:00:00Z",
            }
            (scope / "request.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
            args = Obj(apply=False, reconcile=False, novel="demo", packet="tamper")
            hako_pub._manage(request, scope, args, SITE, ledger, mock.Mock())
            prep = scope / "prepared.json"
            def flip_before_post():
                prep.write_bytes(prep.read_bytes() + b" ")
            args.apply = True
            orig_read = prep.read_bytes()
            # Tampering prepared.json between first read and pre-POST check via fake _admin_form hook.
            with mock.patch.object(hako_pub, "_admin_form", side_effect=lambda *a, **k: (flip_before_post() or (json.loads(orig_read)["plans"][0], "tok", None))):
                with self.assertRaises(hako_pub.HakoPublishError) as tctx:
                    hako_pub._manage(request, scope, args, SITE, ledger, mock.Mock())
            self.assertEqual(tctx.exception.code, "HAKO_PACKET_CHANGED")
            request.post.assert_not_called()
            ledger.get("admin_runs", {}).pop("tamper", None)

        # 2. Selective manage edit with 2 literal edits; verify cleanup & idempotent second apply.
        scope1, prev1, res1 = run_manage(
            "edit1",
            "edit",
            id="7",
            reason="fix two",
            before_sha256=hako_pub._digest(rows["7"]),
            edits=[["sai_a", "đúng_a"], ["sai_b", "đúng_b"]],
        )
        self.assertEqual(prev1["requests"], 1)
        self.assertEqual(res1["results"][0]["status"], "VERIFIED")
        self.assertEqual(ledger["category"], "convert")
        self.assertTrue(res1["results"][0]["outside_unchanged"])
        self.assertEqual(len(res1["results"][0]["edited_segments"]), 2)
        self.assertNotIn(SENTINEL, (scope1 / "prepared.json").read_text(encoding="utf-8"))
        self.assertNotIn(SENTINEL, (scope1 / "request.json").read_text(encoding="utf-8"))
        self.assertNotIn(SENTINEL, json.dumps(ledger, ensure_ascii=False))
        posts_before = request.post.call_count
        again = hako_pub._manage(request, scope1, Obj(apply=True, reconcile=False, novel="demo", packet="edit1"), SITE, ledger, mock.Mock())
        self.assertEqual(again, res1)
        self.assertEqual(request.post.call_count, posts_before)

        delta1 = hako_pub.get_last_remote_edit(ledger, "7")
        assert delta1 is not None
        self.assertEqual(delta1["operation"], "manage.edit")
        self.assertEqual(len(delta1["hunks"]), 2)

        # 3. NOOP manage edit posts 0 times and does NOT replace delta1.
        posts_before = request.post.call_count
        _, prev_noop, res_noop = run_manage(
            "edit_noop",
            "edit",
            id="7",
            reason="noop",
            before_sha256=hako_pub._digest(rows["7"]),
            content=rows["7"]["content"],
        )
        self.assertEqual(prev_noop["requests"], 0)
        self.assertEqual(request.post.call_count, posts_before)
        self.assertEqual(res_noop["results"][0]["status"], "NOOP")
        self.assertEqual(hako_pub.get_last_remote_edit(ledger, "7"), delta1)

        # 4. Simulate user editing paragraph 3, adding [note99], AND changing "đúng_b" -> "tự_sửa_b".
        rows["7"]["content"] = (
            f"<p>{SENTINEL}</p>{PAD}"
            "<p>Câu một đúng_a cần sửa.</p>"
            "<p>Câu hai tự_sửa_b cần sửa.</p>"
            "<p>Câu ba người dùng thêm[note99].</p>"
        )

        # 5. Partial undo via manage undo reverts ONLY hunk 0, keeps user edits & [note99], quotes hunk 1.
        scope_u, prev_u, res_u = run_manage("undo1", "undo", id="7", reason="revert AI edit")
        self.assertEqual(prev_u["undo_status"], "PARTIAL")
        self.assertEqual(len(prev_u["unresolved"]), 1)
        self.assertEqual(res_u["results"][0]["status"], "PARTIAL_VERIFIED")
        self.assertIn("Câu một sai_a cần sửa.", rows["7"]["content"])
        self.assertIn("Câu hai tự_sửa_b cần sửa.", rows["7"]["content"])
        self.assertIn("Câu ba người dùng thêm[note99].", rows["7"]["content"])
        self.assertIn("tự_sửa_b", res_u["results"][0]["unresolved"][0]["current_excerpt"])
        self.assertNotIn(SENTINEL, (scope_u / "prepared.json").read_text(encoding="utf-8"))

        # Remaining delta keeps ONLY the unresolved hunk 1.
        rem_delta = hako_pub.get_last_remote_edit(ledger, "7")
        assert rem_delta is not None
        self.assertEqual(len(rem_delta["hunks"]), 1)
        self.assertEqual(rem_delta["hunks"][0]["before"], "sai_b")

        # 6. Raw content edit overwrites last_remote_edit (no history list), move updates delta book_id.
        new_raw = rows["7"]["content"].replace("Câu một sai_a", "Câu một mới_a")
        run_manage("edit_raw", "edit", id="7", reason="raw", before_sha256=hako_pub._digest(rows["7"]), content=new_raw)
        delta_raw = hako_pub.get_last_remote_edit(ledger, "7")
        assert delta_raw is not None
        self.assertEqual(len(delta_raw["hunks"]), 1)
        self.assertEqual(delta_raw["hunks"][0]["before"], "sai_a")
        self.assertEqual(delta_raw["hunks"][0]["after"], "mới_a")

        run_manage("mv1", "move", id="7", destination="4")
        self.assertEqual(hako_pub.get_last_remote_edit(ledger, "7")["target"]["book_id"], "4")

        # 7. Full undo in new book clears last_remote_edit; delete clears delta on DELETED.
        run_manage("undo2", "undo", book="4", id="7", reason="revert latest")
        self.assertIn("Câu một sai_a", rows["7"]["content"])
        self.assertIsNone(hako_pub.get_last_remote_edit(ledger, "7"))

        # 8. Timeout + confirm_unapplied stores compact before_sha256 (no full text) and scrubs prepared.json.
        with tempfile.TemporaryDirectory() as td:
            scope = Path(td).resolve()
            job = {
                "run": "unapp",
                "novel": "demo",
                "site": SITE,
                "series": "2",
                "category": "convert",
                "book": "4",
                "op": "edit",
                "id": "7",
                "reason": "timeout",
                "before_sha256": hako_pub._digest(rows["7"]),
                "edits": [["sai_a", "tam_a"]],
                "expires": "2099-01-01T00:00:00Z",
            }
            (scope / "request.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
            prev = hako_pub._manage(request, scope, Obj(apply=False, reconcile=False, novel="demo", packet="unapp"), SITE, ledger, mock.Mock())
            request.post.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                hako_pub._manage(request, scope, Obj(apply=True, reconcile=False, novel="demo", packet="unapp"), SITE, ledger, mock.Mock())
            # While pending: ledger has before_sha256, NOT full chapter text; prepared.json stays for reconcile.
            self.assertNotIn(SENTINEL, json.dumps(ledger["admin_runs"]["unapp"], ensure_ascii=False))
            self.assertIn(SENTINEL, (scope / "prepared.json").read_text(encoding="utf-8"))
            request.post.side_effect = post
            closed = hako_pub._manage(
                request,
                scope,
                Obj(apply=False, reconcile=True, confirm_unapplied=prev["sha256"], novel="demo", packet="unapp"),
                SITE,
                ledger,
                mock.Mock(),
            )
            self.assertEqual(closed["status"], "CLOSED_UNAPPLIED")
            self.assertNotIn(SENTINEL, json.dumps(ledger, ensure_ascii=False))
            self.assertNotIn(SENTINEL, (scope / "prepared.json").read_text(encoding="utf-8"))

    def test_undo_edge_cases_reader_reject_ambiguous_missing_note_and_large_diff(self) -> None:
        base_row = {"chapter_id": "10", "title": "T1", "complete": "1", "content": "<p>Anh mở cửa.</p><p>Hết.</p>"}
        after_row = {"chapter_id": "10", "title": "T2", "complete": "1", "content": "<p>Anh đóng cửa.</p><p>Hết.</p>"}
        delta = hako_pub.build_remote_delta(
            base_row,
            after_row,
            target={"site": SITE, "series_id": "1", "book_id": "2", "chapter_id": "10"},
        )
        assert delta is not None

        # Reject Reader delta.
        with self.assertRaises(hako_pub.HakoPublishError) as rctx:
            hako_pub.plan_remote_undo({**delta, "source": "reader"}, after_row)
        self.assertEqual(rctx.exception.code, "HAKO_INVALID_REMOTE_DELTA")

        # Reject wrong target.
        with self.assertRaises(hako_pub.HakoPublishError) as tctx:
            hako_pub.plan_remote_undo(delta, {**after_row, "chapter_id": "11"})
        self.assertEqual(tctx.exception.code, "HAKO_DELTA_TARGET_MISMATCH")

        # Ambiguous duplicate added later + title conflict.
        dup_row = {
            "chapter_id": "10",
            "title": "T3",
            "complete": "1",
            "content": "<p>Anh đóng cửa.</p><p>Hết.</p><p>Anh đóng cửa.</p>",
        }
        up = hako_pub.plan_remote_undo(delta, dup_row)
        self.assertIsInstance(up, pub_base.RemoteUndoPlan)
        self.assertEqual(up.status, "NEEDS_USER_INPUT")
        reasons = {u["reason"] for u in up.unresolved}
        self.assertIn("ambiguous", reasons)
        self.assertIn("changed_after_edit", reasons)
        amb = next(u for u in up.unresolved if u["reason"] == "ambiguous")
        self.assertEqual(len(amb["candidates"]), 2)

        # Already reverted externally -> NOOP.
        up_noop = hako_pub.plan_remote_undo(delta, base_row)
        self.assertEqual(up_noop.status, "NOOP")

        # Missing note ID when undoing a note-anchor removal.
        nb = {"chapter_id": "10", "title": "T1", "complete": "1", "content": "<p>Câu[note12] này.</p>"}
        na = {"chapter_id": "10", "title": "T1", "complete": "1", "content": "<p>Câu này.</p>"}
        ndelta = hako_pub.build_remote_delta(nb, na, target={"chapter_id": "10"})
        assert ndelta is not None
        up_miss = hako_pub.plan_remote_undo(ndelta, na, existing_note_ids={"99"})
        self.assertEqual(up_miss.status, "NEEDS_USER_INPUT")
        self.assertEqual(up_miss.unresolved[0]["reason"], "missing_note_id")
        self.assertEqual(up_miss.unresolved[0]["missing_note_ids"], ["12"])

        # Large chapter (> 4096 chars) containing Unicode 'İ' stays exact and bounded.
        pad = ("<p>Đoạn đệm İ không đổi.</p>\n") * 220
        lb = {"chapter_id": "10", "title": "T1", "complete": "1", "content": pad + "<p>Từ cũ.</p>\n" + pad}
        la = {"chapter_id": "10", "title": "T1", "complete": "1", "content": pad + "<p>Từ mới.</p>\n" + pad}
        ld = hako_pub.build_remote_delta(lb, la, target={"chapter_id": "10"})
        assert ld is not None
        self.assertEqual(len(ld["hunks"]), 1)
        self.assertEqual(ld["hunks"][0]["before"], "cũ.")
        self.assertEqual(ld["hunks"][0]["after"], "mới.")
        self.assertLess(len(ld["hunks"][0]["left_context"]), 100)
        self.assertTrue(hako_pub.verify_outside_spans_unchanged(lb["content"], la["content"], ld["hunks"]))

    def test_delete_conflicts_partial_batch_and_note_anchor_attach(self) -> None:
        targets = [
            {"chapter_num": 1, "chapter_id": "101", "title": "Chương 1", "remote_title": "Chương 1", "age_hours": 1.0},
            {"chapter_num": 2, "chapter_id": "102", "title": "Chương 2", "remote_title": "Tên Khác", "age_hours": 1.0},
            {"chapter_num": 3, "chapter_id": "103", "title": "Chương 3", "expected_order": 2, "remote_order": 5, "age_hours": 1.0},
        ]
        plan = hako_pub.plan_smart_delete(targets, volume_chapter_ids={"101", "102", "103"}, volume_url=f"{SITE}/truyen/1/t1")
        self.assertEqual(plan.target_chapters, [1])
        self.assertFalse(plan.deletes_whole_volume)
        self.assertEqual(len(plan.conflicts), 2)
        prev = hako_pub.chapter_delete_preview(targets, plan, "dọn")
        self.assertTrue(prev["plan_only"])
        self.assertFalse(prev["remote_authorized"])
        self.assertEqual(len(prev["serial_forms"]), 1)
        self.assertEqual(len(prev["stopped_conflicts"]), 2)

        all_bad = hako_pub.plan_smart_delete(targets[1:])
        self.assertEqual(all_bad.action, "CONFLICT_STOPPED")
        self.assertEqual(all_bad.target_chapters, [])

        # manage delete rejects expected_titles mismatch; attach_note stops on ambiguous & succeeds on unique.
        chapters = {"3": ["7"]}
        titles = {"3": "Tập 1"}
        rows = {"7": {"chapter_id": "7", "title": "Tên Thật", "complete": "1", "content": "<p>Lặp lại. Lặp lại. Riêng biệt.</p>"}}
        notes = {"7": {"12": "Chú thích chuẩn"}}
        request, _get, _post = _make_fake_hako_server(
            chapters=chapters, titles=titles, rows=rows, notes=notes, batch_create_map=[("101", "Ch A")]
        )
        ledger: dict = {"novel_id": "demo", "base_url": SITE, "chapters": {"1": {"chapter_id": "7", "book_id": "3"}}}

        with tempfile.TemporaryDirectory() as td:
            scope = Path(td).resolve()
            (scope / "request.json").write_text(
                json.dumps(
                    {
                        "run": "del_bad",
                        "novel": "demo",
                        "site": SITE,
                        "series": "2",
                        "category": "convert",
                        "book": "3",
                        "op": "delete",
                        "ids": ["7"],
                        "expected_titles": {"7": "Tên Sai"},
                        "expires": "2099-01-01T00:00:00Z",
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(hako_pub.HakoPublishError) as dctx:
                hako_pub._manage(request, scope, Obj(apply=False, reconcile=False, novel="demo", packet="del_bad"), SITE, ledger, mock.Mock())
            self.assertEqual(dctx.exception.code, "HAKO_TITLE_MISMATCH")

        amb = hako_pub.plan_note_anchor_attach(rows["7"]["content"], note_id="note12", anchor_text="Lặp lại", existing_note_ids={"12"})
        self.assertEqual(amb["status"], "AMBIGUOUS")
        self.assertEqual(len(amb["matches"]), 2)

        with tempfile.TemporaryDirectory() as td:
            scope = Path(td).resolve()
            (scope / "request.json").write_text(
                json.dumps(
                    {
                        "run": "att1",
                        "novel": "demo",
                        "site": SITE,
                        "series": "2",
                        "category": "convert",
                        "book": "3",
                        "op": "edit",
                        "id": "7",
                        "reason": "attach note",
                        "before_sha256": hako_pub._digest(rows["7"]),
                        "attach_note": {"note_id": "12", "anchor_text": "Riêng biệt", "position": "after"},
                        "expires": "2099-01-01T00:00:00Z",
                    }
                ),
                encoding="utf-8",
            )
            hako_pub._manage(request, scope, Obj(apply=False, reconcile=False, novel="demo", packet="att1"), SITE, ledger, mock.Mock())
            res = hako_pub._manage(request, scope, Obj(apply=True, reconcile=False, novel="demo", packet="att1"), SITE, ledger, mock.Mock())
            self.assertIn("Riêng biệt[note12]", rows["7"]["content"])
            self.assertEqual(res["results"][0]["note_attachment"]["note_content"], "Chú thích chuẩn")

        # Partial batch creation (asked 2, created 1) fails closed with observed created_ids.
        with tempfile.TemporaryDirectory() as td:
            scope = Path(td).resolve()
            (scope / "request.json").write_text(
                json.dumps(
                    {
                        "run": "batch_part",
                        "novel": "demo",
                        "site": SITE,
                        "series": "2",
                        "category": "convert",
                        "book": "3",
                        "op": "batch",
                        "rows": [{"title": "Ch A", "text": "Body Ch A"}, {"title": "Ch B", "text": "Body Ch B"}],
                        "expires": "2099-01-01T00:00:00Z",
                    }
                ),
                encoding="utf-8",
            )
            hako_pub._manage(request, scope, Obj(apply=False, reconcile=False, novel="demo", packet="batch_part"), SITE, ledger, mock.Mock())
            with self.assertRaises(hako_pub.HakoPublishError) as bctx:
                hako_pub._manage(request, scope, Obj(apply=True, reconcile=False, novel="demo", packet="batch_part"), SITE, ledger, mock.Mock())
            self.assertEqual(bctx.exception.code, "HAKO_CREATION_CONFLICT")
            self.assertEqual(bctx.exception.details["expected_count"], 2)
            self.assertEqual(bctx.exception.details["observed_count"], 1)
            self.assertEqual(bctx.exception.details["created_ids"], ["101"])

    def test_cleanup_ledger_preserves_pending_and_strips_legacy_duplicates(self) -> None:
        ledger = {
            "chapters": {
                "1": {
                    "chapter_id": "11",
                    "book_id": "3",
                    "sync_status": "remote_verified",
                    "remote_before": {"content": SENTINEL},
                    "remote_backups": {"abc": {"content": SENTINEL}},
                    "last_remote_edit": {"source": "remote_editor", "hunks": []},
                },
                "2": {
                    "chapter_id": "12",
                    "book_id": "3",
                    "sync_status": "unknown_submit",
                    "remote_before": {"content": "KEEP_FOR_RECONCILE"},
                    "remote_backups": {"dup": {"content": "DROP_DUP"}},
                    "intended_sha256": "a" * 64,
                    "packet_sha256": "b" * 64,
                },
            },
            "admin_runs": {
                "legacy": {
                    "sha256": "c" * 64,
                    "pending": None,
                    "closed_unapplied": {"index": 0, "before": {"row": {"content": SENTINEL}}},
                    "results": [],
                }
            },
        }
        cleaned = hako_pub.cleanup_ledger_temp_text(ledger)
        self.assertEqual(cleaned, 3)
        self.assertNotIn("remote_before", ledger["chapters"]["1"])
        self.assertNotIn("remote_backups", ledger["chapters"]["1"])
        self.assertIn("last_remote_edit", ledger["chapters"]["1"])
        self.assertEqual(ledger["chapters"]["2"]["remote_before"], {"content": "KEEP_FOR_RECONCILE"})
        self.assertNotIn("remote_backups", ledger["chapters"]["2"])
        self.assertIn("before_sha256", ledger["admin_runs"]["legacy"]["closed_unapplied"])
        self.assertNotIn("before", ledger["admin_runs"]["legacy"]["closed_unapplied"])
        self.assertNotIn(SENTINEL, json.dumps(ledger, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()


class TestPacketChain(unittest.TestCase):
    def setUp(self):
        from unittest.mock import MagicMock, patch
        from contextlib import ExitStack
        h = hako_pub
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        nd = self.nd = self.root / "novels/demo"
        nd.mkdir(parents=True)
        self.jobs = dict(novel="demo", site=SITE, category="convert", series="2", book="3",
                         expires="2099-01-01T00:00:00+00:00")
        books, titles = {"3": ["7","8"], "4": []}, {"3":"One","4":"Two"}
        content = "<p>" + "A long opening paragraph. " * 10 + "</p><p>The old word stays here.</p>"
        rows = {cid:dict(chapter_id=cid,title="Title "+cid,content=content,complete="1") for cid in books["3"]}
        self.books,self.rows=books,rows
        request,old_get,old_post=_make_fake_hako_server(chapters=books,titles=titles,rows=rows,notes={})
        ledger = h.load_hako_ledger(nd, novel_id="demo", base_url=SITE)
        ledger.update(series_id="2", book_id="3", chapters={x:dict(chapter_id=x,book_id="3") for x in ("7","8")})
        h.save_hako_ledger(nd,ledger)
        self.request = request
        self.posts = []
        def get(*a,**kw):
            r=old_get(*a,**kw)
            if not hasattr(r,"headers"):
                r.headers={}
            return r
        def post(url,**kw):
            self.posts.append(url.split("/")[-1])
            if url.endswith("/store") or url.endswith("/batch-store"):
                cid = str(90+len(self.posts))
                self.books["3"].append(cid)
                if url.endswith("/batch-store"):
                    title, body = kw["multipart"]["chapters_file"]["buffer"].decode().strip().splitlines()
                    self.rows[cid] = dict(chapter_id=cid, title=title[4:], complete="1", content=f"<p>{body}</p>")
                    return Obj(status=200,headers={},text=lambda:"")
                fields=kw["form"]
                self.rows[cid] = dict(chapter_id=cid,title=fields["title"],complete="1",content=fields["content"])
                return Obj(status=302,headers={"location":f"/action/chapter/{cid}/edit"})
            return old_post(url,**kw)
        request.get.side_effect=get
        request.post.side_effect=post
        browser=MagicMock()
        self.launch=browser.chromium.launch_persistent_context
        self.launch.return_value.request=request
        module=MagicMock()
        module.sync_playwright.return_value.__enter__.return_value=browser
        stack.enter_context(patch.object(h,"importlib",Obj(import_module=lambda name: module)))
        stack.enter_context(patch.object(h,"require_playwright_or_fail"))
        stack.enter_context(patch.object(h,"load_hako_config",return_value=dict(
            base_url=SITE,browser_profile_dir=str(self.root),delay_min_sec=.001,delay_max_sec=.001)))
        self.sleep=stack.enter_context(patch.object(h.time,"sleep"))
        stack.enter_context(patch.object(h.cm,"get_novel_dir",return_value=nd))
        stack.enter_context(patch.object(h.cm,"NonBlockingFileLock",return_value=MagicMock()))
        stack.enter_context(patch.object(h,"_profile_lock",return_value=MagicMock()))

    def write(self,name,**kw):
        path=self.nd/"staging"/name/("update.json" if "items" in kw else "request.json")
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(json.dumps({**self.jobs,"run":name,**kw}).encode())
        return path

    def call(self,*names,apply=False,sync=False):
        flags=["sync" if sync else "manage","--novel","demo","--site",SITE]
        for name in names:
            flags.extend(["--packet",name])
        if apply:
            flags.append("--apply")
        return hako_pub._run_http(self.root,hako_pub.build_parser().parse_args(flags))

    def prepare(self):
        for name in ("a","b"):
            self.write(name,op="batch",rows=[dict(title=name,text="Body "+name)])
        self.write("c",op="create",title="c",content='<p>Text <img src="https://example.org/a.png"></p>')
        self.call("a","b","c")
        self.assertEqual(self.posts,[])
        self.launch.reset_mock()

    def test_append_chain_and_inspect(self):
        h=hako_pub
        args=h.build_parser().parse_args(["inspect","--site",SITE,"--series","2","--category","convert"])
        self.assertEqual(h._run_http(self.root,args),dict(status="OK",books=["3","4"]))
        self.prepare()
        result=self.call("a","b","c",apply=True)
        self.assertEqual(self.launch.call_count,1)
        self.assertEqual(self.posts,["batch-store","batch-store","store"])
        self.assertEqual([r["status"] for r in result["packets"]],["OK"]*3)
        self.assertEqual(self.books["3"],["7","8","91","92","93"])
        with self.assertRaises(h.HakoPublishError):
            self.call("a","b","c",apply=True)
        self.assertEqual(len(self.posts),3)

    def test_edit_chain(self):
        for cid,row in self.rows.items():
            self.write(cid,op="edit",id=cid,before_sha256=hako_pub._digest(row),
                       edits=[["old word","new word"]],reason="fix")
        self.call("7","8")
        self.launch.reset_mock()
        self.call("7","8",apply=True)
        self.assertEqual((self.launch.call_count,self.posts),(1,["update","update"]))

    def test_update_then_noop_rechecks_membership(self):
        from unittest.mock import patch
        items = []
        for cid in ("7", "8"):
            row = dict(self.rows[cid])
            after = dict(row, content=row["content"].replace("old word", "new word"))
            items.append(dict(chapter_num=int(cid), before=row, after=after, edits=[["old word","new word"]],
                              reason="fix", allow_title=False))
        self.rows["8"].update(items[1]["after"])
        self.write("mixed", items=items, purpose="update", owner="self",
                   order_sha256=hako_pub._digest([["3","4"],["7","8"]]))
        with patch.object(hako_pub, "_inventory", wraps=hako_pub._inventory) as inventory:
            self.call("mixed", sync=True, apply=True)
        self.assertEqual(self.posts, ["update"])
        self.assertGreaterEqual(inventory.call_count, 2)

    def test_sync_chain(self):
        for cid,row in self.rows.items():
            item=dict(chapter_num=int(cid),before=row,after=dict(row,content=row["content"].replace("old word","new word")),
                      edits=[["old word","new word"]],reason="fix",allow_title=False)
            self.write(cid,items=[item],purpose="update",owner="self",order_sha256=hako_pub._digest([["3","4"],["7","8"]]))
        self.call("7","8",sync=True,apply=True)
        self.assertEqual((self.launch.call_count,self.posts),(1,["update","update"]))

    def test_drift_and_preflight(self):
        self.prepare()
        path=self.nd/"staging/b/prepared.json"
        doc=json.loads(path.read_bytes())
        for key,value in [("book","4"),("expires","2000-01-01T00:00:00+00:00"),("op","delete")]:
            path.write_bytes(json.dumps(dict(doc,request={**doc["request"],key:value})).encode())
            with self.assertRaises(hako_pub.HakoPublishError):
                self.call("a","b",apply=True)
        path.write_bytes(json.dumps(doc).encode())
        self.books["3"].reverse()
        with self.assertRaises(hako_pub.HakoPublishError):
            self.call("a","b",apply=True)
        self.assertEqual(self.posts,[])

    def test_lagged_read_and_changed_next_packet(self):
        from unittest.mock import patch
        h=hako_pub
        self.prepare()
        original=h._admin_snapshot
        snapshots=[]
        def lag(*args):
            if self.posts and not snapshots:
                snapshots.append(True)
                path=self.nd/"staging/b/prepared.json"
                path.write_bytes(path.read_bytes()+b" ")
                return json.loads((self.nd/"staging/a/prepared.json").read_bytes())["state"],""
            return original(*args)
        with patch.object(h,"_admin_snapshot",lag), self.assertRaises(h.HakoPublishError) as caught:
            self.call("a","b","c",apply=True)
        self.sleep.assert_any_call(2)
        self.assertEqual(caught.exception.code,"HAKO_PACKET_CHANGED")
        self.assertEqual([p["status"] for p in caught.exception.details["packets"]],["OK","NOT_RUN","NOT_RUN"])
        self.assertEqual(self.posts,["batch-store"])

    def test_uncertain_write_stays_pending(self):
        self.prepare()
        original=self.request.post.side_effect
        def lost(*args,**kw):
            original(*args,**kw)
            raise TimeoutError()
        self.request.post.side_effect=lost
        for _ in range(2):
            with self.assertRaises(hako_pub.HakoPublishError):
                self.call("a","b",apply=True)
        self.assertTrue(hako_pub.load_hako_ledger(self.nd,novel_id="demo")["admin_runs"]["a"]["pending"])
        self.assertEqual(len(self.posts),1)

    def test_html_text_only_and_safe_paths(self):
        same=hako_pub._same_created_html
        self.assertTrue(same('<p id="1">&quot;don&#x27;t&quot;</p>',"""<p>"don&apos;t"</p>"""))
        for raw,expected in [("&amp;#x27;","'"),('<img alt="&apos;">',"""<img alt="'">"""),("a","b"),("<p>a</p>","a")]:
            self.assertFalse(same(raw,expected))
        for text in ("   *** Chapter","[note7]",'<img src="X">'):
            with self.assertRaises(hako_pub.HakoPublishError):
                hako_pub.batch_txt([("Title",text)])

    def test_cleanup_failure_never_replays(self):
        from unittest.mock import patch
        h=hako_pub
        self.prepare()
        with patch.object(h, "_scrub_manage_scope", side_effect=OSError()), self.assertRaises(h.HakoPublishError) as err:
            self.call("a","b",apply=True)
        self.assertTrue(err.exception.details["verified_saved"])
        self.assertEqual(err.exception.details["packets"][0]["status"],"VERIFIED_CLEANUP_FAILED")
        with self.assertRaises(h.HakoPublishError):
            self.call("a","b",apply=True)
        self.assertEqual(self.posts,["batch-store"])

    def test_outside_append_duplicate_and_no_replay(self):
        from unittest.mock import patch
        h=hako_pub
        self.write("first",op="create",title="same",content="<p>A</p>")
        self.write("second",op="create",title="same",content="<p>B</p>")
        with self.assertRaises(h.HakoPublishError):
            self.call("first","second")
        self.prepare()
        orig=h._verify_admin
        def outside(*a):
            result=orig(*a)
            self.books["3"].append("8877")
            return result
        with patch.object(h,"_verify_admin",outside), self.assertRaises(h.HakoPublishError) as caught:
            self.call("a","b",apply=True)
        self.assertEqual(caught.exception.code,"HAKO_ORDER_DRIFT")
        self.assertEqual(len(self.posts),1)

    def test_429_on_batch_stops(self):
        self.prepare()
        self.request.post.side_effect=lambda *a,**kw: Obj(status=429,headers={"retry-after":"120"})
        with self.assertRaises(hako_pub.HakoPublishError) as caught:
            self.call("a","b",apply=True)
        self.assertEqual(self.request.post.call_count,1)
        from datetime import datetime, timezone
        self.assertEqual(caught.exception.code,"HAKO_RATE_LIMIT")
        when=datetime.fromisoformat(caught.exception.details["retry_after"])
        self.assertAlmostEqual((when-datetime.now(timezone.utc)).total_seconds(),120,delta=5)
        self.assertIn("Retry-After",str(caught.exception))
