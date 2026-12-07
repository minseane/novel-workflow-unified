# Lesson Promotion & Tier-3 Patching Reference (`nwu-lesson-repair`)

Detailed diagnostic routing, scope boundaries, proposal schemas, and verification checklists for NWU W4 pre-close and Stage W6.

## 1. Five-Class Root-Cause Routing Matrix

| `root_cause_type` | Diagnostic Signal | Typical `owner_job` | Target Artifact / Fix | Forbidden Anti-Pattern |
|---|---|---|---|---|
| `MISSING_RULE` | Valid term, pronoun, heading guard, or convention was never recorded. | `JOB1_SOURCE` / `JOB2_TERMINOLOGY` / `JOB3_REVIEW_ONLY` | Add keyed entry to `MASTER_GLOSSARY.json`, `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, or `NOVEL_PROFILE.json` (`false_heading_guards[]`). | Writing vague prose advice without a concrete example or merge key. |
| `UNLOADED_RULE` | Rule existed in novel authority files, but never reached batch projection or worker context. | `JOB2_TERMINOLOGY` / `JOB4_FILE_OPS` | Fix `BATCH_GLOSSARY.json` projection, `batch.py slice-window` inclusion, or `diff-master` stale check. | Re-entering duplicate rules into `CANON_STYLE.md` without fixing loading. |
| `TRANSLATOR_IGNORES_RULE` | Rule was clearly present in `STYLE.yaml` / `BATCH_GLOSSARY.json`, yet external translation repeatedly violated it. | `JOB1_SOURCE` / `JOB3_REVIEW_ONLY` | Move deterministic detection to **W1 source check or W4 `radar.py` / `W4_WATCHLIST`** (`branch: B\|C` or profile pattern). | **Bloating `STYLE.yaml`** with uppercase warnings, longer lectures, or repeated rules. |
| `BLIND_DETECTOR` | Mechanical defect (leftover token, broken placeholder, boundary split, repeated typo family) slipped past W1/W4 scans. | `JOB1_SOURCE` / `JOB3_REVIEW_ONLY` / `JOB4_FILE_OPS` | Add novel-specific pattern to `NOVEL_PROFILE.json` (Tier 2) OR generic detector fix + regression test in `workflow/helpers/radar.py` / `batch.py` (Tier 3). | Hardcoding one novel's regex or term inside Core Python helpers. |
| `WRONG_ACTIVE_FILE` | Work ran against stale master, wrong witness/edition, or Chinese file mistaken for `RAW0`. | `JOB1_SOURCE` / `JOB4_FILE_OPS` | Enforce `bridge-guard`, `intake-raw0`, `diff-master`, or `expected_before_sha` gate; update runbook checklist if operator handoff was ambiguous. | Silently patching over stale output without verifying provenance SHA. |

## 2. Leaf & Tree Scope Decision Gate (Tier 0 vs Tier 2 vs Tier 3)

| Scope Level | Trigger Condition | Action | Verification Required |
|---|---|---|---|
| **Tier 0 (`NO_PROMOTION`)** | Isolated one-off translator slip; existing rules & detectors already work; no recurring pattern. | Record `NO_PROMOTION` in batch `QA_LEDGER.jsonl` + W6 summary; perform **0** Tier-2 (`ISSUES_AND_LESSONS.csv` etc.) or Tier-3 edits. | Confirm single-occurrence evidence in `QA_LEDGER.jsonl`. |
| **Tier 2 (Novel-Specific)** | Recurring pattern tied to one novel's lore, characters, formatting, false headings, or author-note style. | Stage keyed delta in `staging/novel_deltas.jsonl`; commit via `nwu-file-integrity` (`guarded_patch.py commit-deltas`). | Same-run Independent QA check confirming zero alias/key conflict and accurate consumer targeting. |
| **Tier 3 (Core System)** | Proven generic failure affecting `>= 2` novels or Core data-safety/helper logic, with **0 novel-specific leakage**. | Obtain CEO approval via `grilling`; stage via `integrity.py system-stage` (`QUEUED`); pass pre-promotion Independent QA (`--qa-receipt`, or CEO-signed single-context `SELF_REVIEW` fallback strictly when host constraints prevent a separate context); apply via `integrity.py system-apply` (`APPLIED_VERIFIED`, or leave `QUEUED` pending quiescence). | Isolated full-Core staging `test_helpers.py` PASS + pre-promotion Independent QA PASS (or CEO-signed Tier-3 `SELF_REVIEW` fallback with `ceo_fallback_signoff_ref`; never valid for Gate `A51`) + `pre_patch_manifest_sha256` / `post_patch_manifest_sha256` check under `.system.lock`. |

## 3. Tier-3 System Patch Proposal Schema (`integrity.py system-stage`)
Every Tier-3 proposal JSON staged in `shared/system_patches/pending/` MUST supply:
```json
{
  "patch_id": "SYS_20261201_001",
  "summary": "Brief novel-agnostic description of the Core fix",
  "change_kind": "code_or_schema | markdown_doc",
  "changes": [
    {
      "target_relpath": "workflow/helpers/radar.py",
      "base_sha256": "<64-hex SHA-256 of current live Core file>",
      "result_sha256": "<64-hex SHA-256 of candidate file>",
      "candidate_relpath": "shared/system_patches/pending/SYS_20261201_001_radar.candidate"
    },
    {
      "target_relpath": "workflow/tests/test_helpers.py",
      "base_sha256": "<64-hex SHA-256 of current live test file>",
      "result_sha256": "<64-hex SHA-256 of candidate test file>",
      "candidate_relpath": "shared/system_patches/pending/SYS_20261201_001_tests.candidate"
    }
  ],
  "novel_leakage_checked": true,
  "ceo_approval_ref": "<grilling decision ref>",
  "test_evidence_plan": "python -m unittest workflow/tests/test_helpers.py"
}
```
**Quiescent Boundary Enforcement (`integrity.py system-apply --patch-id <id> --qa-receipt <json>`):**
- `change_kind == "code_or_schema"` (`.py` helpers or `workflow/schemas/*.json`): **BLOCKED (exit `3`, remains `QUEUED`)** if ANY novel has an `in_progress` batch in `novels/*/ACTIVE_BATCHES.json` OR any live `role: "helper"` PID lease exists under `shared/system_patches/.system.lock` (stale dead-PID leases are reaped automatically; promoter never self-blocks).
- `change_kind == "markdown_doc"` (workflow docs, skills, templates): Allowed without closing active batches, while still requiring pre-promotion `--qa-receipt`, isolated manifest SHA recheck, allowlist, `base_sha256`, `CHANGELOG.jsonl`, and `SYSTEM_VERSIONS.json` under `.system.lock`.

## 4. `ISSUES_AND_LESSONS.csv` Recording Standard
Columns: `issue_id,stage,root_cause_type,owner_job,consumer,status,rule_or_guard_ref,summary,created_at,updated_at`.
- Set `consumer` to the concrete downstream step that actually executes the safeguard (e.g., `W1_check_source`, `W2_projection`, `W4_radar_scan`, `W4_watchlist`, `W5_export_guard`).
- Never mark a lesson `CLOSED` until its `rule_or_guard_ref` exists on disk AND same-run Independent QA passes (or, strictly for Tier-3 when host constraints force a single context, an honest CEO-signed `SELF_REVIEW` receipt; Gate `A51` never accepts fallback; isolated `NO_PROMOTION` slips are recorded in batch `QA_LEDGER.jsonl` + W6 summary without touching `ISSUES_AND_LESSONS.csv`).

## 5. Same-Run Independent QA Checklist (`/w6`)
- [ ] Every W5/W4 candidate triaged into `NO_PROMOTION` (batch ledger/summary only, 0 authority edits) or one of the 5 `root_cause_type` classes.
- [ ] Zero rules added to `STYLE.yaml` for `TRANSLATOR_IGNORES_RULE` findings (routed to W1/W4 deterministic radar or `W4_WATCHLIST` instead).
- [ ] Zero novel-specific terms, regexes, or lore leaked into Core files (`AGENTS.md`, `.agents/`, `capabilities/`, `workflow/`, `shared/`, `novels/_template/`).
- [ ] Tier-2 deltas committed cleanly through `guarded_patch.py commit-deltas` with `delta_id` recorded.
- [ ] Any Tier-3 patch passed pre-promotion Independent QA (`--qa-receipt`: `INDEPENDENT` + `PASS`, or — strictly when host single-context constraints prevent a separate context — CEO-signed `SELF_REVIEW` + `ceo_fallback_signoff_ref`; never valid for Gate `A51`) and isolated full-Core `test_helpers.py` before live swap, respected `.system.lock` quiescent boundary (`APPLIED_VERIFIED` or cleanly `QUEUED`), verified `pre_patch_manifest_sha256` & `post_patch_manifest_sha256`, and updated `CHANGELOG.jsonl` + `SYSTEM_VERSIONS.json` upon apply.
- [ ] Independent reviewer (`critical-thinking` / blind-context check) verified the repair addresses the true root cause without introducing regressions, inside the same `/w6` run.
