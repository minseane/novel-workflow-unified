# Stage Contract: W6 — Cross-JOB Pragmatic Learning, Authority Evolution & Same-Run QA

- **Primary Owner JOB:** Cross-JOB (`JOB1_SOURCE`, `JOB2_TERMINOLOGY`, `JOB3_REVIEW_ONLY`, `JOB4_FILE_OPS` — routed by actual root cause, never forced into one fixed JOB)
- **Session Cadence (Flexible):** Same Session 3 immediately after a short `W5`, OR a fresh clean session when `W5` spanned multiple days / accumulated long context drift — disk state (`w6_lesson_candidates.jsonl`, `WORKFLOW_FEEDBACK_QUEUE.jsonl`) preserves 100% continuity. Operators may also skip `W6` explicitly via operator opt-out (preserving pending signals cleanly — distinct from verified `NO_PROMOTION` when zero recurring rules qualify).
- **Mandatory NWU Skills:** `.agents/skills/nwu-lesson-repair/SKILL.md`
- **Preferred-Host Global Skills *(Fallback: Core Contracts)*:** `problem-solver`, `poka-yoke`, `critical-thinking` (Independent QA inside `/w6`), `documentation-and-adrs`, `verification-before-completion` (plus `grilling` whenever touching `ceo_lock`, `NEGATIVE_KEEP`, Tier-2 `CONFLICT`, or Tier-3 shared rules)
- **Core Helpers:** `workflow/helpers/guarded_patch.py`, `workflow/helpers/integrity.py`, `workflow/helpers/batch.py`

---

## 1. Purpose & Hard Prohibitions

**Purpose:** Convert verified W5 lesson candidates into minimal, high-leverage root-cause fixes across `JOB1–JOB4` (or close cleanly with `NO_PROMOTION` when an error was an isolated one-off), commit Tier-2 and Tier-3 updates safely under concurrency locks, run **Independent QA inside the same `/w6` invocation**, and selectively invalidate only affected chapters in any concurrent batches.

**Hard Prohibitions:**
- **NEVER** invent busywork for isolated one-off mistakes — close with `NO_PROMOTION` (`0` mutations).
- **NEVER** force every lesson into a single fixed JOB owner.
- **NEVER** promote novel-specific lore, names, idioms, or parser quirks into Tier-3 Core files (`AGENTS.md`, `.agents/`, `capabilities/`, `workflow/`, `shared/`, `novels/_template/`).
- **NEVER** bloat `CANON_STYLE.md` / `STYLE.yaml` with rules the external translator repeatedly ignores — shift detection to `DOMAIN_ERRORS_AND_LORE.md` and W1/W4 radar instead.
- **NEVER** edit `workflow/helpers/*.py` or `workflow/schemas/*.json` directly while any batch is `in_progress`.
- **NEVER** auto-retranslate or mutate any closed/active batch's bound `RAW0.txt`, `SOURCE_CLEAN.txt`, `BATCH_GLOSSARY.json`, or `STYLE.yaml`.

---

## 2. Entry Criteria & `F06` Fast-Publish Continuity

1. `W5` completed (or explicit `/w6` maintenance run requested) with `batches/<batch_id>/staging/w6_lesson_candidates.jsonl`, `batches/<batch_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` / `novels/<novel_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W6"`), or explicit lesson inputs. `batch.py close` emits a non-blocking `w6_signals_summary` (`F06`) containing `w6_pending_count`, `w6_deferred_count`, `w6_pending_ids` / `w6_deferred_ids` (display capped at `25` IDs — always report full count), `w3_newterms_merged_count`, `has_actionable_w6_signals`, `malformed_lines`, `stats_complete`, `non_blocking`, and `explicit_opt_out_preserves_pending`. Never treat `stats_complete == false`, `malformed_lines > 0`, or `w6_deferred_count > 0` as "nothing to review" / `NO_PROMOTION`; skipping W6 explicitly requires operator opt-out (distinct from verified `NO_PROMOTION` when `stats_complete == true` and zero recurring rules qualify).
2. Read current canonical Tier-2 files (and Tier-3 targets if a cross-novel systemic gap is suspected) before staging any delta; accumulate newly encountered slang, homophones, safe compounds, or profanity policy refinements (`WP-4`) into `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, or `NOVEL_PROFILE.json#profanity_policy` so future batches inherit them shift-left.

---

## 3. Execution Procedure

### Step 1 — Root-Cause Classification, 3-Tier Maintenance Alignment, Rule Lifecycle & `NO_PROMOTION` Fast Path
Evaluate each W5 lesson candidate and any pending `target_stage: "W6"` item in `batches/<batch_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` or `novels/<novel_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` across all four JOBs (`JOB1_SOURCE`, `JOB2_TERMINOLOGY`, `JOB3_REVIEW_ONLY`, `JOB4_FILE_OPS`), aligned with `W5`'s **3-Tier Post-Export Maintenance Model**:
- **Level 1 (`Micro-Fix`) -> `NO_PROMOTION`:** Isolated one-off slips fixed locally in `W5` close with `NO_PROMOTION` (`0` Tier-2/Tier-3 churn).
- **Level 2 (`Batch Patch`) -> Tier-2 Targeted Rule Update:** Batch-wide glossary/pronoun/radar gaps promote cleanly to the novel's 7 Tier-2 files (never bloating `STYLE.yaml` for rules the external translator ignores).
- **Level 3 (`Canon/Arc Revision`) -> Frozen-Export Delta & Successor Authority:** Major canon/arc revisions (`RC-06` in [presets/RARE_CASE_INDEX.md](../../presets/RARE_CASE_INDEX.md)) keep prior exports frozen (`export.py freeze-exports` / `--maintenance-tier canon_revision`), record the glossary/character impact delta table, commit Tier-2 authority updates after CEO `grilling`, and run `batch.py diff-master` on any open batches — never overwriting frozen exports or mutating bound `RAW0.txt`.
Before adding any new rule when an existing rule appears to have failed, trace the **Rule Lifecycle** (`LOAD -> TRIGGER -> READ -> DETECT -> DECIDE -> PATCH -> REGRESS`) — never pile on duplicate rules when the defect is in loading, triggering, or detection. When consolidating or refactoring rules/files, enforce the **No-Loss Invariant** (`old obligation -> active consumer -> new mechanism or explicit RETIRED reason`).
- **Controlled Self-Pruning (Periodic Canon/Domain Hygiene):** Periodically during `/w6`, when `DOMAIN_ERRORS_AND_LORE.md` or `CANON_STYLE.md` grows long, repetitive, or overlapping (risking subagent context bloat), adjudicate candidate rules into one of **`KEEP | MERGE | REPLACE | RETIRE`**:
  - `KEEP`: Active, distinct, empirically valuable rule with a clear consumer.
  - `MERGE`: Combine redundant/overlapping rules into one sharper `rule_id` without losing edge cases.
  - `REPLACE`: Supersede an ineffective prose rule (e.g., `TRANSLATOR_IGNORES_RULE`) with a deterministic glossary/radar guard.
  - `RETIRE`: Retire obsolete/temporary rules **only** with an explicit `RETIRED` rationale recorded in the Tier-2 delta summary (`No-Loss` preserved; every `MERGE`/`REPLACE` maps old obligation -> active successor `rule_id`/consumer).
  - **Hard Safety Lock (`NON_PRUNABLE`):** All safety invariants (`POSTED` / `ADOPTED_EXTERNAL_POSTED`, `NEGATIVE_KEEP.jsonl`, `ceo_lock`, `A51` Independent Gate, Tier-3 quiescence) are **`NON_PRUNABLE`** — NEVER auto-delete, weaken, compress away, or retire them without explicit owner instruction via **`--ceo-override --reason "..."`** (and `grilling` when tradeoffs/scope are open).
  - **Between-Batch Tier-2 Maintenance:** When cleaning Tier-2 authority files cleanly between batches (`ACTIVE_BATCHES == []`), use `guarded_patch.py commit-deltas --novel <id> --stage-context maintenance --deltas <file>`.
- **Long-Run Ledger Rollover (`> 100` rows/items, `PENDING`-Safe):** When `ISSUES_AND_LESSONS.csv` exceeds `100` data rows or `WORKFLOW_FEEDBACK_QUEUE.jsonl` exceeds `100` logical items, `guarded_patch.py compact-history` rolls over **only** the oldest terminal resolved entries (`CLOSED` with non-empty `rule_or_guard_ref` -> `history/ISSUES_AND_LESSONS_ARCHIVE.csv`; `DONE`/`NO_PROMOTION` -> `history/WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl`) and **never** rolls over, archives, or hides `OPEN`, `IN_PROGRESS`, `DEFERRED`, `ERRATA`, or `PENDING` entries (nor malformed JSONL queues, which fail closed untouched).
- **Isolated One-Off Error -> `NO_PROMOTION`:** If the error was a random single-occurrence slip with no systemic prevention value, record `NO_PROMOTION` in the batch's `QA_LEDGER.jsonl` and W6 closeout summary — execute **zero** Tier-2 (`ISSUES_AND_LESSONS.csv` etc.) or Tier-3 edits.
- **Systemic / Repeatable Error -> Pragmatic Routing (Shared Core vs Per-Novel Gate vs Downstream Overlay):** If a pattern has only single-novel evidence and has not been proven across `>=2` novels or cleanly novel-agnostic mechanics, keep ALL edits strictly inside `novels/<novel_id>/` (Tier 2 — specifically `CANON_STYLE.md` & `DOMAIN_ERRORS_AND_LORE.md`; never create a redundant per-novel `SKILL.md` file or modify Tier-3 Core files). Downstream GitHub users who want cross-novel personal style/rule customizations on their own machine without touching tracked Core (avoiding Git merge conflicts on `git pull` / `/upgrade`) may record them in git-ignored `user_config/LOCAL_RULES.md` or scaffold a personal preset via `batch.py preset-scaffold --scope user` (precedence: `Safety Invariants > novels/<id>/ > user_config/LOCAL_RULES.md > Core defaults`). When `guarded_patch.py commit-deltas` updates an active root term in `MASTER_GLOSSARY.json`, inspect any advisory `related_compound_review_candidates[]` it surfaces (longest-match protects longer compounds from auto-overwriting). After batch close or long-term maintenance, operators can inspect/reclaim delta snapshot and closed staging storage safely via `guarded_patch.py compact-history --novel <id>` (dry-run by default; pass `--apply` to execute).
  - `JOB1_SOURCE`: Update `NOVEL_PROFILE.json` (`false_heading_guards[]`, format/author-note policies), `CHAPTER_MAP.csv`, or `DOMAIN_ERRORS_AND_LORE.md` (`D01`).
  - `JOB2_TERMINOLOGY`: Update `MASTER_GLOSSARY.json` (`senses[]`, compounds, aliases), `NEGATIVE_KEEP.jsonl`, or `CANON_STYLE.md` (only when the external translator actually responds to style examples).
  - `JOB3_REVIEW_ONLY`: Move stubborn translator errors (rules ignored in `STYLE.yaml`) into `DOMAIN_ERRORS_AND_LORE.md` (`D02`/`D03`) and W1/W4 radar patterns; log `ISSUES_AND_LESSONS.csv` with clear `consumer` follow-through.
  - `JOB4_FILE_OPS` / Core: Route genuinely novel-agnostic helper, schema, skill, or contract improvements through Tier-3 patching.

### Step 2 — Mandatory `grilling` Before High-Impact Commits & Declined Tier-3 Ledger
Invoke **`grilling`** with concrete options + one justified recommendation whenever a W6 proposal:
- Creates, modifies, or removes any `ceo_lock` or `NEGATIVE_KEEP.jsonl` entry.
- Touches any **Tier-3 shared Core file** (contracts, skills, helpers, schemas).
- Encounters a Tier-2 merge `CONFLICT` (exit `5`) after lock release.
- **Anti-Repeat Declined Tier-3 Ledger (`user_config/REJECTED_CORE_PROPOSALS.jsonl`):** Before pitching any Tier-3 Core upgrade, check git-ignored `user_config/REJECTED_CORE_PROPOSALS.jsonl` (if present). Whenever the CEO declines a Tier-3 Core proposal, append one compact JSONL line `{"slug": "<short-id>", "rejected_at": "<YYYY-MM-DD>", "reason": "<concise CEO rationale>", "reconsider_only_if": "<explicit objective trigger>"}` so future batches and novels never re-pitch the same declined upgrade unless `reconsider_only_if` is newly satisfied by fresh cross-novel evidence.

### Step 3 — Tier-2 Novel Delta Commit (7 Novel-Level Files)
1. Stage all novel-level updates (`MASTER_GLOSSARY.json`, `NEGATIVE_KEEP.jsonl`, `ISSUES_AND_LESSONS.csv`, `CHAPTER_MAP.csv`, `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, `NOVEL_PROFILE.json`) into `batches/<batch_id>/staging/novel_deltas.jsonl`.
2. Preview multi-file commits read-only via `--check-only` (`0` disk writes / `0` locks/leases) when helpful, then commit atomically via `guarded_patch.py`:
   ```bash
   python workflow/helpers/guarded_patch.py commit-deltas \
     --novel <novel_id> --batch <batch_id> \
     --deltas novels/<novel_id>/batches/<batch_id>/staging/novel_deltas.jsonl --json
   ```
   - **4 structured files** merge deterministically by key (`MERGE` / `NOOP` / `CONFLICT`): `MASTER_GLOSSARY.json` by `(normalized_source, scope)` + global alias collision check; `NEGATIVE_KEEP.jsonl` by `(chapter_id, source_exact)`; `ISSUES_AND_LESSONS.csv` by `issue_id`; `CHAPTER_MAP.csv` by composite **`(edition_id, canonical_chapter)`** (blocks mutating `posted`, `posted_reader_relpath`, or `chapter_byte_sha256` on `POSTED` rows without `--ceo-override-posted`).
   - **3 Markdown/profile files:** `CANON_STYLE.md` & `DOMAIN_ERRORS_AND_LORE.md` require strict `base_sha256` match or unique `(section_id, rule_id)` append — **never** free-prose auto-merge; `NOVEL_PROFILE.json` requires strict `base_sha256` match or explicit JSON key-path merge.
   - **Lock Hygiene:** On `LOCK_BUSY` (exit `4`) or `CONFLICT` (exit `5`), `guarded_patch.py` **releases the `msvcrt` lock before returning** so Main can run `grilling` without holding a live lock.
   - **Rollback:** If a committed delta must be undone, run `guarded_patch.py rollback --novel <id> [--batch <id>] --delta-id <id> [--ceo-override-posted]` (checks live `POSTED` status, preserves unrelated intervening commits on distinct keys, rejects with exit `5` if an intervening commit modified the same key/span).
   - **Selective Opt-In Preset Refresh (`preset-refresh` — Zero Live-Link, Quiescent Only):** When `presets/genres/` or `user_config/presets/genres/` improves after a novel was initialized and the operator explicitly chooses to pull selected rules into an ongoing novel (between batches, `ACTIVE_BATCHES == []`):
     1. *Legacy pre-`v1.1.0` novels (one-time baseline seal):* If `novels/<id>/staging/seeded_preset_snapshot/` does not exist yet, `preset-refresh` fails closed (`MISSING_PRESET_SNAPSHOT_BASELINE`, exit `3`). Run once between batches: `python workflow/helpers/batch.py init-preset-snapshot --novel <id> [--primary-genre <slug>] [--secondary-mixin <slug>] --json` (creates the reproducible snapshot under `.novel.lock` with `0` mutations to locked files).
     2. *Selective Refresh Commit:* Stage ONLY approved `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, and/or `NOVEL_PROFILE.json#effective_config` (`replace_future_config` for future batches) deltas carrying `preset_refresh` provenance and `operator_approved: true`, then commit via `python workflow/helpers/guarded_patch.py commit-deltas --novel <id> --stage-context preset-refresh --deltas <refresh_deltas.jsonl> --json`. Under `.novel.lock`, this re-verifies `ACTIVE_BATCHES == []` and on-disk snapshot SHA parity, **hard-blocks** `CHAPTER_MAP.csv` (`POSTED`), `MASTER_GLOSSARY.json` (`ceo_lock`), `NEGATIVE_KEEP.jsonl`, and `ISSUES_AND_LESSONS.csv` (exit `3`), atomically updates `staging/seeded_preset_snapshot/` + `preset_snapshot_sha256`, and supports full `guarded_patch.py rollback --novel <id> --delta-id <id>`.
     3. *Personal Reusable Presets:* Store personal cross-novel preset overrides in git-ignored `user_config/presets/genres/<slug>.md` via `batch.py preset-scaffold --slug <slug> --scope user` (`user > tracked`, zero `git pull` conflicts).

### Step 4 — Pre-Promotion Independent QA (Inside the Same `/w6` Invocation)
Every Tier-2 change (post-commit diff or pre-commit staging) and **EVERY Tier-3 Core patch (STRICTLY BEFORE `system-apply` promotes live Core!)** MUST pass Independent QA within the same `/w6` invocation:
1. **Preferred Path (Native Subagents Available):** Build a neutral `review_package` (exact staged/committed before/after diffs, affected schemas/rules, isolated candidate `test_helpers.py` outputs, zero builder rationale) and dispatch `workflow/subagents/independent-qa-reviewer.md` (`depth = 1`, `blind_context: true`, `Model: "inherit"`).
2. **Host Fallback (No Native Subagent Support):** Execute a **separate fresh review session/context** receiving only the same blind `review_package` (zero builder conversation history).
3. **Independent QA `OFF` / Single-Context Fallback (Honesty Rule — `F08`):** When `independent_qa_enabled == false` (or host constraints prevent a separate blind context), execute a critical self-audit, label it honestly as **`SELF_REVIEW`** (NEVER claim `INDEPENDENT`), disclose the limitation in closeout, and require CEO sign-off (`ceo_approved: true`, `signoff_reason: "independent_qa_off"`) bound to **exact `(patch_id, candidate_bundle_sha256)`** for any Tier-3 Core patch (or `grilling` for `ceo_lock` changes).
4. **Anti-Spin Fix-Loop Discipline:** If Independent QA finds a `Blocking` (`A`/`B`) defect, avoid blind retry loops — escalate to Main Orchestrator review or `grilling` when consecutive attempts make no real progress (rather than imposing a rigid 2-loop limit while actively converging).
5. **Single Independent QA (`ON/OFF` — `F08`), `NO_PROMOTION = 0`, Main A–Z Ownership & Evidence Inheritance:** NWU uses Single Independent QA (`ON/OFF`) per `F08` (legacy multi-tier QA2 is retired). (a) **`NO_PROMOTION` = `0` mutations & `0` QA** — stop once acceptance evidence suffices and never manufacture optional-polish (`C`) nitpicks; (b) for non-trivial Tier-2 rule promotions or ANY Tier-3 Core patch when `independent_qa_enabled == true`, run **1 Independent Blind QA** (`review_mode: "INDEPENDENT"`, genuine T11 falsification, zero builder rationale), with Main owning A–Z integration, Selection-to-Execution `tool_receipts`, `F09` substantive chat reporting, and Controlled Ideation (`Gate I1–I3`); (c) after localized fixes, re-verify ONLY the changed scope + affected consumers while inheriting still-valid test/QA evidence on untouched modules.

### Step 5 — Tier-3 Shared Core System Patching (Cross-Novel Only)
Only when a fix is 100% novel-agnostic (zero novel-specific leakage):
1. Stage proposal into `shared/system_patches/pending/`:
   ```bash
   python workflow/helpers/integrity.py system-stage --proposal <proposal_json_path> --json
   ```
   Validates path containment, Core path allowlist, `base_sha256`, `patch_id`, and zero novel-specific leakage (`status: QUEUED`).
2. Complete Step 4 **Pre-Promotion Independent QA** on the staged candidate & isolated test output, producing verified `--qa-receipt <json>` (`review_mode == "INDEPENDENT"` & `verdict == "PASS"`, or explicit CEO-signed single-context fallback with `review_mode == "SELF_REVIEW"` + `ceo_fallback_signoff_ref`).
3. Promote safely under 3-level capability-based quiescent boundary & OS-local system lock (include `--approve-presets --reason "<reason>"` whenever any `changes[]` entry touches `presets/**`):
   ```bash
   python workflow/helpers/integrity.py system-apply --patch-id <patch_id> --qa-receipt <qa_receipt_json> [--approve-presets --reason "<reason>"] --json
   ```
   - Copies **all tracked Core paths** (`AGENTS.md`, `CLAUDE.md`, `nwu.py`, `.agents/`, `capabilities/`, `presets/`, `workflow/`, `novels/_template/`) plus read-only companions (`docs/`, `assets/`, `releases/`) into an isolated staging root, records `pre_patch_manifest_sha256` of live Core, applies the patch in staging, computes `post_patch_manifest_sha256`, and runs the fixed stdlib runner verifying imported module `__file__` paths reside inside staging: full suite (`7` test modules, `timeout=900s`) for `.py`/schema/preset/template patches; doc invariants + `test_authority_schemas.py` (`+ test_build2_parity.py` for behavioral `.md` contracts/rules/skills/stages/subagents, `timeout=180s`) for pure doc patches.
   - Acquires the OS-local system lock (`get_os_lock_dir()/system.lock` outside synced Drive trees, `role: "promoter"`): reaps dead-PID helper leases, re-verifies live Core manifest SHA still equals **`pre_patch_manifest_sha256`** & target `base_sha256` (closing TOCTOU), enforces **3-Level Capability-Based Quiescence** (`LEVEL_1_NON_BLOCKING`: pure descriptive docs or `presets/genres/<slug>.md` unused by any active batch in both top-level `NOVEL_PROFILE.json` and `effective_config.seeded_from`; `LEVEL_2_BEHAVIORAL_DOC`: behavioral `.md` contracts/rules/skills/stages/subagents checked against affected active batches, live helper leases, and pending WAL intents; `LEVEL_3_CODE_OR_ACTIVE_CONTRACT`: `.py`/schema/template/actively-used preset requiring scoped quiescence), writes `.tier3_swap_journal.json`, backs up originals to `shared/system_patches/backups/`, swaps atomically by `patch_id`, verifies post-swap Core manifest equals **`post_patch_manifest_sha256`**, appends `CHANGELOG.jsonl`, updates `SYSTEM_VERSIONS.json`, clears journal, and releases the OS-local system lock (`status: APPLIED_VERIFIED`).
   - If blocked by active batches (`exit 3`), leave the patch cleanly in `QUEUED` state (`shared/system_patches/pending/`) for promotion once batches close.
   - If interrupted mid-swap, normal helpers fail closed (exit `4`) until recovery completes via `integrity.py system-recover --patch-id <patch_id>`.

### Step 6 — Selective Stale Invalidation & Batch Close
1. For any active/concurrent batch of the same novel, run:
   ```bash
   python workflow/helpers/batch.py diff-master --novel <novel_id> --batch <other_batch_id> --json
   ```
   Marks ONLY chapters affected by live Tier-2 additions, edits, or deletions (whose `reviewed_authority_version < current_authority_version`) as `stale` in that batch's `BATCH_STATE.json`.
2. When the current batch has completed `W4` (`A51` verified), `W5`, and `W6`, release its Tier-1 slot cleanly (bound to `session_id` ownership):
   ```bash
   python workflow/helpers/batch.py close --novel <novel_id> --batch <batch_id> --session <session_id> --json
   ```

---

## 4. Exit Criteria

`W6` is complete ONLY when ALL conditions pass:
1. Every W5 lesson candidate and every pending `target_stage: "W6"` item (batch or novel `WORKFLOW_FEEDBACK_QUEUE.jsonl`) is resolved with **Explicit Ack** in the feedback queue and batch `QA_LEDGER.jsonl` + W6 summary: **`NO_PROMOTION`** (`action: "NO_PROMOTION"`, `action_status: "no_promotion"`, 0 authority mutations), **`DEFERRED`** (`action: "SUMMARY"`, `action_status: "summary_recorded"`, 0 authority mutations), or **`DONE`** via a root-cause fix routed across `JOB1–JOB4`.
2. All Tier-2 deltas committed cleanly via `guarded_patch.py commit-deltas` (with `BEFORE/AFTER` traceability for modified canon entries); every Tier-3 patch is either **`APPLIED_VERIFIED`** (passed pre-promotion Independent QA + `integrity.py system-apply`) OR explicitly **`QUEUED`** in `shared/system_patches/pending/` awaiting quiescent boundary (both `APPLIED_VERIFIED` and `QUEUED` allow the current batch to close cleanly!).
3. Same-run Independent QA completed (`review_mode == "INDEPENDENT"` + `verdict == "PASS"` preferred; honest `SELF_REVIEW` disclosure + CEO sign-off if single-context fallback forced) with zero unresolved `Blocking` findings.
4. `batch.py diff-master` executed for any concurrent open batches of the same novel, and `batch.py close --session <session_id>` executed for the finished batch.
5. Closeout reported with `DONE / UNTESTED / NEEDS INPUT`.
