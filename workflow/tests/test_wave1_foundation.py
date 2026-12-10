"""NWU Wave 1 Foundation tests: context-budget CLI, F12-01 prefs, egress merge, TASK_RESULT tool obligations."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflow.helpers import batch, integrity  # noqa: E402
from workflow.tests import validate_schemas as vs  # noqa: E402


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class NWUWave1FoundationTests(unittest.TestCase):
    def _make_ws(self, td: str) -> Path:
        ws = Path(os.path.realpath(td)) / "ws"
        ws.mkdir()
        (ws / "WORKSPACE.json").write_text(json.dumps({"schema_version": 1, "workspace_id": "test-nwu"}), encoding="utf-8")
        (ws / "novels").mkdir()
        shutil.copytree(REPO_ROOT / "novels" / "_template", ws / "novels" / "_template")
        shutil.copytree(REPO_ROOT / "presets", ws / "presets")
        return ws

    def test_nwu_context_budget_cli_replay(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "t.jsonl"
            log.write_text(
                json.dumps({
                    "step_index": 5, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
                    "created_at": "2026-12-10T11:55:00Z", "model": "gemini-4-neon-high",
                    "input_tokens": 3000, "cache_read_tokens": 57000, "output_tokens": 400,
                }) + "\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, "-B", str(REPO_ROOT / "nwu.py"), "context-budget",
                 "--log-file", str(log), "--effective-cap", "200000", "--next-units", "5", "--unit-tokens", "10000",
                 "--now", "2026-12-10T12:00:00Z", "--json"],
                capture_output=True, text=True, check=True,
            )
            data = json.loads(proc.stdout)
            self.assertEqual(data["status"], "MEASURED_WITH_CAP")
            self.assertEqual(data["latest_request_tokens"], 60000)
            self.assertEqual(data["action"], "CONTINUE")

    def test_f12_01_nwu_prefs_host_tools_clear_and_durable_refusal(self):
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_ws(td)
            # Read on fresh ws creates zero files
            res_get, _ = batch._dispatch(["--workspace", str(ws), "prefs-get"])
            self.assertFalse((ws / "user_config").exists())
            self.assertIsNone(res_get["preferences"]["host_environment"])

            # Set host + external AI tools + durable refusal alias (nlm -> notebooklm)
            res_set, _ = batch._dispatch([
                "--workspace", str(ws), "prefs-set",
                "--host-environment", "antigravity",
                "--external-ai-assist", "on",
                "--external-ai-tools", "codex", "nlm",
                "--external-ai-preference", "preferred_when_authorized",
                "--onboarding-env-captured",
                "--tool-decision", "nlm=global_never",
                "--tool-decision", "v8-playwright=project_only:DemoNovel",
            ])
            p = res_set["preferences"]
            self.assertEqual(p["host_environment"], "antigravity")
            self.assertTrue(p["external_ai_assist"])
            self.assertEqual(p["external_ai_tools"], ["codex", "nlm"])
            self.assertEqual(p["tool_decisions"]["notebooklm"]["decision"], "global_never")
            self.assertEqual(p["tool_decisions"]["playwright"]["scope_id"], "DemoNovel")

            # Explicit empty --external-ai-tools clears list (unlike omission!)
            res_omitted, _ = batch._dispatch(["--workspace", str(ws), "prefs-set", "--language", "vi"])
            self.assertEqual(res_omitted["preferences"]["external_ai_tools"], ["codex", "nlm"])

            res_cleared, _ = batch._dispatch(["--workspace", str(ws), "prefs-set", "--external-ai-tools"])
            self.assertEqual(res_cleared["preferences"]["external_ai_tools"], [])

    def test_egress_write_binding_non_destructive_merge(self):
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_ws(td)
            nd = ws / "novels" / "N1"
            (nd / "SOURCE" / "ORIGINAL").mkdir(parents=True)
            (nd / "staging").mkdir(parents=True)
            src = nd / "SOURCE" / "ORIGINAL" / "ch1.txt"
            src_bytes = b"chapter 1 content\n"
            src.write_bytes(src_bytes)
            src_sha = _sha(src_bytes)
            consent_p = nd / "staging" / "egress_consent.json"
            consent_p.write_text(json.dumps({
                "schema_version": 1,
                "novel_id": "N1",
                "service": "nlm",
                "approved": True,
                "approved_at": "2026-12-10T00:00:00Z",
                "purpose": "test",
                "allowed_files": [{"relpath": "SOURCE/ORIGINAL/ch1.txt", "sha256": src_sha}],
            }), encoding="utf-8")
            bind_p = nd / "staging" / "nlm_binding.json"

            # First write
            r1 = integrity.main([
                "--workspace", str(ws), "check-egress-consent",
                "--novel", "N1", "--service", "nlm", "--notebook-id", "nb-123",
                "--files", str(src), "--write-binding", str(bind_p),
            ])
            self.assertEqual(r1, 0)
            # Simulate recorded remote_sources + query_receipts
            bdoc = json.loads(bind_p.read_text(encoding="utf-8"))
            bdoc["remote_sources"][src_sha] = {"source_id": "src-999", "ready_status": "READY"}
            bdoc["query_receipts"].append({"query_id": "q-1", "locator": "nb-123:src-999"})
            bind_p.write_text(json.dumps(bdoc), encoding="utf-8")

            # Repeat --write-binding (even omitting --notebook-id) MUST preserve remote_sources + query_receipts!
            r2 = integrity.main([
                "--workspace", str(ws), "check-egress-consent",
                "--novel", "N1", "--service", "nlm",
                "--files", str(src), "--write-binding", str(bind_p),
            ])
            self.assertEqual(r2, 0)
            bdoc2 = json.loads(bind_p.read_text(encoding="utf-8"))
            self.assertEqual(bdoc2["notebook_id"], "nb-123")
            self.assertEqual(bdoc2["remote_sources"][src_sha]["source_id"], "src-999")
            self.assertEqual(len(bdoc2["query_receipts"]), 1)

    def test_task_result_tool_obligations_validation(self):
        schema = vs.load_schema(REPO_ROOT / "workflow" / "schemas", "TASK_RESULT.schema.json")
        base = {
            "schema_version": 1,
            "work_order_id": "WO_1",
            "role": "w2-glossary-miner",
            "status": "DONE",
            "staging_outputs": [{"path": "staging/out.jsonl", "sha256": "a" * 64}],
            "summary_lines": 5,
            "blocking_count": 0,
            "non_blocking_count": 0,
            "escalate_reason": None,
            "selected_tools": [{"tool_id": "nlm", "capability": "research", "scope": "nb1", "expected_evidence": "source_id"}],
            "tool_receipts": [{"tool_id": "nlm", "status": "EXECUTED", "locator": "nb1:src1", "command_preview": "nlm --version", "exit_code": 0, "output_sha256": "b" * 64}],
        }
        self.assertEqual(vs.validate_json_schema(base, schema), [])
        errs = vs.validate_task_result_invariants(base)
        self.assertTrue(any("NON_EXECUTION_PROBE_REJECTED" in e for e in errs))

        # Tier-2 Astra P1/P2 regressions:
        # 1. Policy-required egress tool (nlm) with requires_egress=False MUST still require primary_verified=True
        from workflow.helpers import tool_obligations as to
        res_ev = to.validate_tool_obligations(
            selected_tools=[{"tool_id": "nlm", "capability": "research", "scope": "nb1", "expected_evidence": "source_id", "consent_ref": "c1", "requires_egress": False}],
            tool_receipts=[{"tool_id": "nlm", "status": "EXECUTED", "locator": "nb1:src1", "exit_code": 0, "output_sha256": "b" * 64, "primary_verified": False}],
            egress_approved_tools={"notebooklm"},
            verified_connector_receipts={"nb1:src1": "b" * 64},
        )
        self.assertFalse(res_ev["ok"])
        self.assertTrue(any("EXTERNAL_CLAIM_NOT_PRIMARY_VERIFIED" in e for e in res_ev["errors"]))

        # 2. --write-binding rejects overwriting an existing binding from a different service (EGRESS_BINDING_SCOPE_CONFLICT)
        with tempfile.TemporaryDirectory() as td:
            ws = self._make_ws(td)
            nd = ws / "novels" / "N2"
            (nd / "SOURCE" / "ORIGINAL").mkdir(parents=True)
            (nd / "staging").mkdir(parents=True)
            src = nd / "SOURCE" / "ORIGINAL" / "ch1.txt"
            src_bytes = b"chapter 1 content\n"
            src.write_bytes(src_bytes)
            src_sha = _sha(src_bytes)
            (nd / "staging" / "egress_consent.json").write_text(json.dumps({
                "schema_version": 1, "novel_id": "N2", "service": "web_ai", "approved": True,
                "approved_at": "2026-12-10T00:00:00Z", "purpose": "test",
                "allowed_files": [{"relpath": "SOURCE/ORIGINAL/ch1.txt", "sha256": src_sha}],
            }), encoding="utf-8")
            bind_p = nd / "staging" / "shared_binding.json"
            bind_p.write_text(json.dumps({
                "schema_version": 1, "novel_id": "N2", "service": "nlm",
                "remote_sources": {src_sha: {"source_id": "keep-me"}}, "query_receipts": [{"q": 1}],
            }), encoding="utf-8")
            rc_conflict = integrity.main([
                "--workspace", str(ws), "check-egress-consent",
                "--novel", "N2", "--service", "web_ai", "--files", str(src), "--write-binding", str(bind_p),
            ])
            self.assertEqual(rc_conflict, 5)
            self.assertEqual(json.loads(bind_p.read_text(encoding="utf-8"))["service"], "nlm")

        # 3. context_budget clamps tail_bytes to max_tail_bytes
        from workflow.helpers import context_budget as cb
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "t2.jsonl"
            log.write_text((" " * 4096) + "\n" + json.dumps({
                "step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
                "created_at": "2026-12-10T11:55:00Z", "model": "gemini-4-neon-high",
                "input_tokens": 1000, "cache_read_tokens": 1000, "output_tokens": 100,
            }) + "\n", encoding="utf-8")
            rep = cb.analyze_session(
                log_file=log,
                tail_bytes=65536,
                max_tail_bytes=2048,
                now_utc=cb._parse_iso_utc("2026-12-10T12:00:00Z"),
            )
            self.assertEqual(rep["latest_request_tokens"], 2000)


if __name__ == "__main__":
    unittest.main()
