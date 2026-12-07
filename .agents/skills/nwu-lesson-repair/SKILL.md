---
name: nwu-lesson-repair
description: "Executes NWU Stage W4 pre-close root-cause improvement, WORKFLOW_FEEDBACK_QUEUE.jsonl Explicit Ack, and Stage W6 cross-JOB learning, including 5-class root-cause classification (missing rule, unloaded rule, translator ignores rule routed to W1/W4 radar instead of bloating STYLE.yaml, blind detector, wrong active file), Leaf & Tree proportionate scoping, NO_PROMOTION zero-work closure for isolated defects, Tier-2 7-file delta staging (staging/novel_deltas.jsonl -> guarded_patch.py commit-deltas), Tier-3 Core system patch staging and application (integrity.py system-stage, system-apply, system-recover) with allowlist, staging-candidate testing, and quiescent .system.lock boundary, plus Independent QA inside the same /w6 run. Does NOT execute chapter-by-chapter W4 prose QA or W5 user-feedback chapter sweeps (use nwu-reader-qa) and does NOT run RAW0 intake, Reader patching, or W5 loose/ZIP export (use nwu-file-integrity)."
---

# NWU Lesson Repair & System Promotion (`W4 Pre-Close` & `W6`)

Turn observed translation and workflow defects into proportionate, evidence-backed systemic preventions — without bloating `STYLE.yaml` or leaking novel-specific quirks into Core.

## Non-Overlap & Authority Boundaries
- **Owns:** Cross-JOB root-cause diagnosis (`W1–W4` pre-close summary and `W6` learning), `ISSUES_AND_LESSONS.csv` classification, Tier-2 lesson delta proposals, Tier-3 Core patch proposals, and same-run Independent QA of repairs.
- **Hard Prohibitions:**
  - Never force a fixed JOB owner when another JOB owns the real root cause.
  - Never stuff rules ignored by the external translator into `STYLE.yaml`.
  - Never promote single-novel rules into Core (`AGENTS.md`, `.agents/`, `capabilities/`, `workflow/`, `shared/`, `novels/_template/`).
  - Never edit `workflow/helpers/*.py` or `workflow/schemas/*.json` directly while any batch is `in_progress`.
- **Delegates to siblings:**
  - Chapter-by-chapter W4 QA & W5 feedback sweeps -> `nwu-reader-qa`
  - Tier-2 `guarded_patch.py commit-deltas`, `check-a51`, and W5 loose/ZIP export -> `nwu-file-integrity`
- **Companion global skills:** `problem-solver`, `poka-yoke`, `critical-thinking` *(Independent QA inside `/w6`)*, `documentation-and-adrs`, `verification-before-completion`. Invoke `grilling` before any Tier-3 shared Core change or `ceo_lock` update.

## Standard Root-Cause & Promotion Workflow

### 1. Leaf & Tree Proportionate Triage (`NO_PROMOTION` Gate & 3-Tier Maintenance Alignment)
- Inspect each W4 defect pattern or W5 lesson candidate from `QA_LEDGER.jsonl` and `ISSUES_AND_LESSONS.csv` in alignment with `W5`'s **3-Tier Maintenance Model** (`Level 1 Micro-Fix` -> `NO_PROMOTION`; `Level 2 Batch Patch` -> Tier-2 targeted update; `Level 3 Canon/Arc Revision` -> freeze prior exports via `export.py freeze-exports`, present glossary/character impact delta table, and commit successor Tier-2 authority after CEO `grilling`).
- **Isolated Defect -> `NO_PROMOTION` (0 work):** When a defect is an isolated one-off slip with no recurring family or systemic gap, record `NO_PROMOTION` in the batch's `QA_LEDGER.jsonl` and W6 closeout summary — execute **zero** edits to Tier-2 authority files (including `ISSUES_AND_LESSONS.csv`) or Tier-3 Core files.
- **Scope Gate (Per-Novel vs Shared Core):** If a defect/improvement is observed in only a single novel without confirmed cross-novel generality (`>=2` novels or clearly novel-agnostic tooling/rules), keep every edit strictly inside `novels/<novel_id>/` (Tier 2) and never touch shared Core files.
- **Systemic Signal -> Trace Rule Lifecycle, Controlled Self-Pruning & Classify into 5 Root-Cause Classes:** Before adding any new rule, inspect `LOAD -> TRIGGER -> READ -> DETECT -> DECIDE -> PATCH -> REGRESS` (fix execution/loading gaps rather than stacking duplicate rules), periodically run **Controlled Self-Pruning** (`KEEP | MERGE | REPLACE | RETIRE`) on overgrown `DOMAIN_ERRORS_AND_LORE.md` / `CANON_STYLE.md` per `W6_LEARNING.md` (preserving the **No-Loss Invariant** and never touching `ceo_lock` / `NEGATIVE_KEEP` / `POSTED` guards without `grilling`), and keep unresolved/`PENDING` items pinned in live queues/ledgers during `compact-history` rollover (`> 100` rows/items; only terminal entries are archived):
  1. `MISSING_RULE`: Legitimate term, guard, or convention did not exist -> route to true owner JOB (`JOB1_SOURCE` / `JOB2_TERMINOLOGY` / `JOB3_REVIEW_ONLY` / `JOB4_FILE_OPS`).
  2. `UNLOADED_RULE`: Rule existed in authority files but failed to project or slice into batch/worker context -> repair projection/loading (`JOB2_TERMINOLOGY` / `JOB4_FILE_OPS`).
  3. `TRANSLATOR_IGNORES_RULE`: Rule was properly loaded in `STYLE.yaml` / `BATCH_GLOSSARY.json`, yet external translation ignored it -> **DO NOT bloat `STYLE.yaml`**; route deterministic detection to **W1 source guards or W4 `radar.py` / `W4_WATCHLIST`**.
  4. `BLIND_DETECTOR`: W1/W4 deterministic check missed a mechanically detectable error class -> add novel-scoped pattern in `NOVEL_PROFILE.json` (Tier 2) or generic Core detector enhancement (Tier 3).
  5. `WRONG_ACTIVE_FILE`: Stale snapshot, wrong edition, or wrong `RAW0`/`Reader` used -> strengthen provenance/check guard or run `batch.py diff-master`.

### 2. Tier-2 Novel-Level Promotion (7 Shared Files)
- For novel-specific repairs touching any of the 7 Tier-2 files (`MASTER_GLOSSARY.json`, `NEGATIVE_KEEP.jsonl`, `ISSUES_AND_LESSONS.csv`, `CHAPTER_MAP.csv`, `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, `NOVEL_PROFILE.json`):
  1. Author minimal, keyed delta entries in `batches/<batch_id>/staging/novel_deltas.jsonl`.
  2. Hand off to `nwu-file-integrity` to execute `guarded_patch.py commit-deltas` (never mutate historical immutable `STYLE.yaml` batch snapshots).

### 3. Tier-3 Core System Promotion (Cross-Novel Only)
Promote to Core (`shared/system_patches/`) ONLY when the fix is 100% novel-agnostic, passes allowlist validation, passes pre-promotion Independent QA, and has CEO approval via `grilling`:
```powershell
python workflow/helpers/integrity.py system-stage --proposal <proposal.json> --json
python workflow/helpers/integrity.py system-apply --patch-id <patch_id> --qa-receipt <qa_receipt.json> --json
python workflow/helpers/integrity.py system-recover --patch-id <patch_id> --json
```
1. **`system-stage` (`status: QUEUED`):** Before pitching any Tier-3 Core upgrade, check git-ignored `user_config/REJECTED_CORE_PROPOSALS.jsonl` (`slug`, `rejected_at`, `reason`, `reconsider_only_if`, per `W6_LEARNING.md`) so CEO-declined proposals are never repeated unless `reconsider_only_if` is newly met (append declined proposals on rejection). Stage validated proposals in `shared/system_patches/pending/` (path containment, allowlisted Core paths, `base_sha256`, `patch_id`, zero novel-specific leakage).
2. **Pre-Promotion Independent QA:** Run Independent QA on the staged candidate & isolated test output BEFORE calling `system-apply`, producing `--qa-receipt <json>` (`review_mode == "INDEPENDENT"` & `verdict == "PASS"`, or — strictly when host constraints make a separate context impossible — an honest CEO-signed single-context fallback receipt with `review_mode == "SELF_REVIEW"` + `ceo_fallback_signoff_ref`, per `W6_LEARNING.md` & `CLI_INTERFACE.md`).
3. **`system-apply` (`status: APPLIED_VERIFIED` or `QUEUED` if blocked):** Copies **all tracked Core paths** (`AGENTS.md`, `.agents/`, `capabilities/`, `workflow/`, `novels/_template/`) into an isolated staging root, records `pre_patch_manifest_sha256` of live Core, applies the patch in staging, computes `post_patch_manifest_sha256`, and runs the fixed stdlib runner (`python -m unittest workflow/tests/test_helpers.py workflow/tests/test_authority_schemas.py`, `timeout=360s`) verifying imported module `__file__` paths reside inside staging. Then acquires `shared/system_patches/.system.lock` (`role: "promoter"`): reaps dead-PID helper leases, re-verifies live Core manifest SHA still equals **`pre_patch_manifest_sha256`** & target `base_sha256`, enforces **quiescent boundary** (blocks `.py`/schema changes with exit `3` if ANY batch is `in_progress` across `novels/*/ACTIVE_BATCHES.json` or any live `role: "helper"` lease exists; Markdown docs allowed without closing batches), writes crash journal, backs up originals to `backups/`, swaps atomically, verifies post-swap manifest equals **`post_patch_manifest_sha256`**, and updates `CHANGELOG.jsonl` + `SYSTEM_VERSIONS.json`.
4. **`system-recover`:** Runs under `.system.lock` (`role: "promoter"`) to idempotently recover an interrupted Tier-3 swap and unblock normal helpers (which fail closed with exit `4` while recovery is pending).

### 4. W4 Pre-Close Summary & Same-Run Independent QA (`/w6`)
- **W4 Pre-Close:** Append a concise `W1–W4` root-cause summary entry to `QA_LEDGER.jsonl` (`action: "SUMMARY"`, `action_status: "summary_recorded"`, which also records any `DEFERRED` queue mapping) and record **Explicit Ack** on every `WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"`) item (`DONE` / `DEFERRED` / `NO_PROMOTION` + rationale, with `Signal Gate` `[Fix | Block | Defer]` for high-impact items) across both `batches/<batch_id>/staging/` and `novels/<novel_id>/staging/` — `0 PENDING` is Python-enforced inside `integrity.py check-a51`.
- **Same-Run Independent QA (`/w6`):** Every non-`NO_PROMOTION` W6 repair MUST pass an independent check inside the **same `/w6` run** (for Tier-3 patches, STRICTLY BEFORE `system-apply` promotes live Core; if host constraints force a single context, label it honestly as `SELF_REVIEW`, disclose the limitation, and obtain CEO sign-off via `grilling` with `ceo_fallback_signoff_ref` for any Tier-3 or `ceo_lock` change).
- **W6 Exit Gate:**
  - Every candidate & queued `WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W6"`) item triaged with **Explicit Ack**: **`NO_PROMOTION`** (feedback queue + batch `QA_LEDGER.jsonl` `action: "NO_PROMOTION"` / `action_status: "no_promotion"` + W6 summary; 0 authority mutations), **`DEFERRED`** (feedback queue + batch `QA_LEDGER.jsonl` `action: "SUMMARY"` / `action_status: "summary_recorded"` + W6 summary; 0 authority mutations), OR **`DONE`** under 1 of 5 root causes with named `owner_job` + `consumer`.
  - Zero `STYLE.yaml` bloat for `TRANSLATOR_IGNORES_RULE`; zero novel leakage into Core.
  - All Tier-2 deltas committed (`delta_id` recorded); every Tier-3 patch is either **`APPLIED_VERIFIED`** or explicitly **`QUEUED`** pending quiescent boundary (both permit closing the current batch cleanly via `batch.py close --session <id>`).

## Detailed Reference
For the 5-class routing table, `STYLE.yaml` anti-bloat rule, Tier-2 vs Tier-3 boundary rubric, `system-stage` proposal schema, and `/w6` Independent QA checklist, read [lesson-promotion.md](./references/lesson-promotion.md).
