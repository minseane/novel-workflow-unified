# Upgrade Guide — Novel Workflow Unified (NWU)

This guide explains how to upgrade **Novel Workflow Unified (`NWU`)** cleanly with **zero loss of your private novels or personal configuration**. Current release: **`v1.6.0`** *(prepared locally; `releases/v1.5.0/` preserved byte-exact)*.

> **Why upgrades are safe:** Private novel workspaces live in git-ignored `novels/<novel_id>/` (only `novels/_template/` is tracked) and personal settings/overlays/presets live in git-ignored `user_config/` (`USER_PREFERENCES.json`, `LOCAL_RULES.md`, `registered_novels.json`, `REJECTED_CORE_PROPOSALS.jsonl`, and `user_config/presets/genres/`).

---

## Upgrading from `v1.5.x` to `v1.6.0`
- **Zero forced migration (100% backward compatible with live `v1.5.x` / `v1.4.x` / `v1.3.x` batches):** Archived QA2/redteam `QA_LEDGER.jsonl` records and manifests remain 100% readable in `check-a51`; `releases/v1.5.0/` is preserved byte-exact; zero changes required to existing novels or `QUICK_START_*.pdf`.
- **What's new in `v1.6.0` (Single Independent QA `ON/OFF`, `Q2` Objective-Defect Firewall, Slang & Profanity Fidelity, Scoped Preferences & Pipeline Efficiency):**
  - **Single Independent QA (`ON/OFF`) & `Q2` Firewall (`batch.py`, `_common.py`, `integrity.py`, `export.py`):** Retired redundant `QA2` / `redteam` active dispatches (`QA2_RETIRED` in `build-review-pkg`; read-only historical compat preserved), added `--independent-qa on|off|auto` (`light_mode` forces `OFF` with `LIGHT_MODE_INDEPENDENT_QA_CONFLICT`), honest `verification_level` (`INDEPENDENT_VERIFIED | FULL_SEMANTIC_MAIN_ONLY | SPOT_CHECKED`), anti-waiver `A51_UNRESOLVED_INDEPENDENT_QA_FAIL` + `A51_W3_CONTAMINATED_REQUIRES_FRESH_W4`, `Q2` `single_qa_adjudication_receipt` firewall hard-banning `OBJECTIVE_DEFECT` (`A51_ADJUDICATION_OBJECTIVE_DEFECT_FORBIDDEN`), and exact `(patch_id, candidate_bundle_sha256)` binding for Tier-3 `SELF_REVIEW` CEO signoff.
  - **Slang & Profanity Fidelity (`_common.py`, `radar.py`, `export.py`, `W2`/`W3_DIRECT`/`W4`/`W5`/`W6`):** Added policy-driven script-aware `profanity_policy` scanning (`explicit_profanity` radar advisory + non-blocking `explicit_profanity_hits` pre-export warning + active Main consumer in `W5_CORRECTION_EXPORT.md`, distinguishing stylistic ALL-CAPS from platform filter guarantees).
  - **Pipeline Efficiency, Scoped Preferences & Volume Stats (`batch.py`, `guarded_patch.py`, `integrity.py`, `validate_schemas.py`, `CLI_INTERFACE.md`):** Fixed `F01` radar unverified-anchor certification, added Compact 1-Record-Per-Line JSON (`W2_SHARED_GLOBAL_TERMS` & `shared_authority_compact.json`), `reduce-staging --stage w4-qa` + `line_anchor` W5 preservation, read-only `commit-deltas --check-only` (`0` disk writes / `0` locks), W2 pipe/slash alias sentinel, `<1%` FP W3 structural advisories, 1-line schema example hints, `CLI_INTERFACE.md` trimmed under `46 KB`, `batch.py close` `w6_signals_summary`, honest source `volume_stats` (`probe-source`/`check-source`), scoped `prefs-set --scope workspace|novel`, Q3 Workload-Aware Warm-Reuse, and `F09` substantive chat reporting.

## Upgrading from `v1.5.0` to `v1.5.1`
- **Zero forced migration (100% backward compatible with live `v1.5.0` / `v1.4.x` / `v1.3.x` batches):** Safe to upgrade at clean stage boundaries (e.g., `W4 Layer 2 -> Layer 3`, `0` helper leases, `0` WAL intents) with zero changes to `BATCH_STATE.json`, `QA_LEDGER.jsonl`, `W3_DIRECT` packs, `radar.jsonl`, or `QUICK_START_*.pdf`.
- **What's new in `v1.5.1` (Two-Way Context/Cache Orchestration, Historical Compaction Observability, Opt-In `radar_window_index.json` & Read-Only `reduce-staging --check-only`):**
  - **Streaming Compaction Observability (`context_budget.py`):** Preserves 100% legacy field semantics while adding bounded streaming compaction scanning (`--max-scan-bytes`, default `32 MiB`), 4-way state separation (`compactions_observed` / `historical_compaction_detected`, `latest_compaction_*` / `pre_compaction_peak_tokens`, live `idle_seconds` / `projected_total_tokens` / `payload_to_context_ratio`, `compaction_scan_scope: FULL_FILE | BOUNDED_TAIL` + `PARTIAL_SCAN_EARLIER_COMPACTION_UNKNOWN`), and strict `(runtime, model)` grouping in `observed_compaction_ceilings_by_model`.
  - **Opt-In Window Radar Index (`batch.py slice-window --mode w4-semantic --radar <file>`):** Emits schema-resilient `radar_window_index.json` (`INDEX_ONLY_NOT_SEMANTIC_SUBSTITUTE`, `radar_source_sha256`, deduped `watchlist_notes`, safe `reader_slice_line` `int | null` across contiguous and non-contiguous windows and all `coord_mode`s) while leaving `radar.py compact-view` and canonical `radar.jsonl` untouched and hard-blocking `--radar` on `w4-blind-vi` (`BLIND_CONTEXT_CONTAMINATED`).
  - **Read-Only Staging Validator (`batch.py reduce-staging --stage w2|w4 --check-only`):** Reuses existing parser/pin/scope/`TASK_RESULT` paths plus fail-closed `tool_obligations` validation with `0` disk writes (`--out` optional and never written), returning `verification_level: "SCHEMA_AND_STRUCTURAL_ONLY_NOT_SEMANTIC_PASS"`.
  - **Two-Way Context/Cache Orchestration Contracts (`AGENTS.md`, stages, subagents, skills, `CLI_INTERFACE.md`):** Adds the 4-action dispatch contract (`Warm Reuse | Shrink Window | Handoff + Rotate | Parallel Cold`), pipelined scheduling, 3-Branch Post-Compaction Rule, distinct-metrics discipline, continuous warm reuse for `W4 L3` (`w4-failure-family-hunter`), and W2 `|` same-entity-only pipe hygiene.

## Upgrading from `v1.4.0` to `v1.5.0`
- **Zero forced migration (100% backward compatible with live `v1.4.x` / `v1.3.x` batches):** All existing novels, glossaries (`first_use` `int | string | null` preserved 100%), paused `W3_DIRECT` / `W4` batches, and legacy `review_pkg_manifest.json` files continue working out of the box with zero W1–W3 re-runs.
- **What's new in `v1.5.0` (P0–P5 Pre-W4 Upgrade, Adaptive Dual-QA v2, Context Budget, Tool Obligations & Surgical Utility Cleanup):**
  - **One-Call `context-budget` & Selection-to-Execution Tool Obligations (`context_budget.py`, `tool_obligations.py`, `nwu.py`, `batch.py`, `integrity.py`):** Added read-only `python -B nwu.py context-budget` (Main + subagent multi-session inspection in 1 call, clamped tail-read window, honest `effective_cap: null` / `OBSERVED_PROXY`), wired `tool_obligations` into `TASK_RESULT` validation, `reduce-staging` preservation, and `prefs-set --tool-decision` (normalized durable refusals + `--host-environment` / `--external-ai-preference` + explicit empty `--external-ai-tools` clear), and hardened `check-egress-consent --write-binding` with non-destructive same-scope merges and fail-closed `EGRESS_BINDING_SCOPE_CONFLICT` protection.
  - **Adaptive Risk-Ranked `QA2`, Lossless `radar compact-view` & Exact `term-locus-delta` (`batch.py`, `_common.py`, `radar.py`):** Upgraded `build-review-pkg --review-topology redteam` with risk-ranked `qa2_waves` (Band H/A + risk-flagged M/B sentinels + optional negative-space sample) and v2 `dual_review_scope` requiring explicit Phase 2a `INDEPENDENT` receipts (`100%` legacy compat preserved); added lossless `radar.py compact-view` (`-17.06%` apples-to-apples on 300-ch real batch `2,938,090 B -> 2,436,930 B` with 100% exact roundtrip; *errata: prior `97.6%` compared 300-ch raw against 10-ch `--chapters 701-710` slice `70,165 B`*), $O(N+M)$ `batch.py term-locus-delta`, and non-destructive `w3-next --attach-session` requiring explicit `--chunk-id` or `--work-order-id`.
  - **No-Loss Skill Slimming, `zh -> vi` Precision & Full 7-Module Tier-3 Staging (`SKILL.md`, `presets/genres/`, `w4-blind-reader.md`, `integrity.py`):** Slimmed all 6 `.agents/skills/nwu-*/SKILL.md` (`-76.9%`, 100% No-Loss), replaced mechanical Hán–Việt `%` quotas across 5 genre presets with qualitative register guidance, aligned `w4-blind-reader.md` to strict target-only blind (`Reader_CURRENT_slice.txt` only), expanded Tier-3 `integrity.py` staging tests to all **7** test modules (`+ test_wave1_foundation.py`, `test_wave2_qa_topology_and_dispatch.py`), and added `context_budget` + `tool_obligations` import checks to `nwu.py diagnose`.
  - **Surgical Removal of `/wiki` & `/compare` (`export.py`, `batch.py`, docs):** Removed retired `glossary-export` (`/wiki`) and `diff-view` (`/compare`) while preserving 100% of `first_use`, `MASTER_GLOSSARY.json`, `/save-edits`, and surgical `POSTED` errata.
  - **Complete Bilingual User Guides (PDF):** Refreshed and expanded complete Vietnamese (`docs/QUICK_START_VI.pdf`) and English (`docs/QUICK_START_EN.pdf`) user guides.

## Upgrading from `v1.3.1` to `v1.4.0`
- **Zero forced migration (100% backward compatible with live `v1.3.x` / `v1.2.x` batches):** Legacy `W3_DIRECT` batches storing `provisional_newterms_pins` arrays continue passing `check_w3_continuity_stale`, `check-a51`, and `w5-export` cleanly with zero re-runs.
- **What's new in `v1.4.0` (Integrity, Efficiency, Risk-Triggered Dual QA & 5-Class Incident Recovery):**
  - **Order-Independent Per-Session Gate `A51` & Q1 Adjudication (`_common.py`, `QA_LEDGER.schema.json`):** Closed cross-session verdict overwrite (`F01`) so `QA2 FAIL -> QA1 PASS` and `QA1 PASS -> QA2 FAIL` both block deterministically; added strict CEO-approved Q1 `adjudication_receipt` (`adjudication_receipt_ref`, requiring simultaneous `QA 1 INDEPENDENT PASS` on `live_reader_sha`, keeping `QA 2` `FAIL` verbatim, never waiving A51) and optional `expected_reviewers` / `dual_review_scope` on `review_pkg_manifest.json`; hardened delivery receipt `master_sha256` & `source_clean_sha` checks.
  - **Opt-In Paragraph Split (`guarded_patch.py`):** Added `allow_paragraph_split: true` on `apply-reader` with chapter-heading lock, `reindexed_negative_keep_warnings`, chapter-only invalidation, and byte-exact `rollback`.
  - **Full 5-Module Tier-3 Staging Verification (`integrity.py`):** Non-doc Tier-3 staging now runs all 5 test modules (`test_helpers`, `test_authority_schemas`, `test_e05_evolution`, `test_build2_parity`, `test_e2e_integration`, `900s`); behavioral `.md` contracts/rules/skills/stages/subagents also run `test_build2_parity` alongside `test_authority_schemas` (`180s`).
  - **$O(1)$ Continuity Pin, Scene-Scoped Review Packages & Early Newterms Triage (`batch.py`, `integrity.py`):** Replaced $O(N^2)$ `provisional_newterms_pins` arrays in new chunks with $O(1)$ `provisional_newterms_digest_sha256` (preserving `null` absence proof & legacy compat); compacted default `validate-w3-chunk --check-only` stdout (`--verbose` for full pin); added lossless `build-review-pkg --authority-scope scene|chapter` (auto-fallback to `chapter` when line coords are absent); emitted `recurring_or_conflicting_newterms` in `merge-w3-direct`; documented flexible Warm-Cache Multi-Window W2 worker reuse.
  - **Risk-Triggered `2_PRIMARY_PLUS_REDTEAM` Dual QA (`batch.py`, `W4_READER_QA.md`, `independent-qa-reviewer.md`, `W6_LEARNING.md`):** Phase 2a (`INDEPENDENT`, true blind) -> Phase 2b (`REDTEAM_CHALLENGE`, non-blind on warm session) with Main primary-evidence adjudication first (`cap = 2`, no voting).
  - **Read-Only `nwu.py diagnose`, 5-Class Incident Recovery & Updated Quick Start PDF:** Added `python -B nwu.py diagnose [--novel <id>] --json` (strictly read-only, separated from recovery), created [workflow/COMMUNICATION_PROTOCOL.md](workflow/COMMUNICATION_PROTOCOL.md) (5-Class Incident Recovery + Class 0 Pre-Helper Bootstrap Fallback + Local Owner vs Upstream Maintainer boundaries), pruned `AGENTS.md` No-Loss safely under `24 KB`, and updated `docs/QUICK_START_VI.pdf`.

### Proportional Verification After Upgrades & Recovery
Choose verification depth proportionally to risk (do NOT run unnecessary full matrices after trivial local recovery, and NEVER skip full verification on releases or Core code edits):
- **Routine local recovery / health check (no Core `.py`/schema changes):** Run `python -B nwu.py diagnose --json` (read-only) + targeted helper verification (`batch.py resume` or `integrity.py check-a51` on the affected batch).
- **Local Core maintenance / doc or narrow helper edit:** Run targeted unit tests for the touched seam (`python -B -m unittest workflow.tests.test_build2_parity workflow.tests.test_authority_schemas -v` or `test_e05_evolution`), then `python -B nwu.py diagnose --json`.
- **Upgrading to a new release (`git pull` / `.zip`) or cutting a release:** Run the full test suite (`python -B -m unittest discover -s workflow/tests -v`), confirm `python -B nwu.py --version` and `python -B nwu.py diagnose --json`, then reset the offline update reminder (`python -B nwu.py batch prefs-set --mark-update-checked --json`).
- **Pre-Helper Bootstrap Fallback (Class 0):** If Python (`3.11–3.15`) is missing/misconfigured or `nwu.py` fails to import helpers, verify `python --version`, confirm you are in the repository root containing `WORKSPACE.json`, and follow Path A (`git status` / `git checkout -- <core>`) or Path B (extract fresh `.zip` into a sibling folder and copy only `novels/<novel_id>/` + `user_config/`) — never overwrite `novels/` or `user_config/`.

## Upgrading from `v1.3.0` to `v1.3.1`
- **Zero forced migration (safe for paused batches at clean stage boundaries):** All existing `v1.3.0` novels, verified `W2` deliveries (`agent_direct` or `external_*`), and active batches continue cleanly with zero W2 re-runs.
- **What's new in `v1.3.1` (`E05` Selective System Evolution & `W3_DIRECT` P0 Fix):**
  - **Fixed P0 `agent_direct` `W3_DIRECT` blocker:** `batch.py w3-next` (`sequential` and `continuous_work_order`) now reads verified `W3_DIRECT_BRIEF.md` deliveries directly without crashing on YAML validation or duplicating `# CAST - CHARACTER GENDERS`; `agent_direct.py` normalizes LF EOL cleanly on future briefs.
  - **Pre-dispatch `W2`/`W3`/`W4` anti-duplication & payload optimization:** Added deterministic `batch.py reduce-staging --stage w2|w4`, source-filtered `--provisional` (`w2-source`) and non-blind `--wave-hints` (`w4-semantic`, hard-blocked `BLIND_CONTEXT_CONTAMINATED` on `w4-blind-vi`), compact `MASTER_GLOSSARY_slice.json` (`~80–85%` smaller), Poka-Yoke `raw0_identical_to_reader` dedup omitting duplicate `RAW0_slice.txt` when identical to `Reader_CURRENT_slice.txt`, known-term longest-match masking + Traditional Chinese stopwords in `pending-terms`, relevant-filtered `provisional_newterms` in `W3_DIRECT` packs (keeping 100% SHA pins), and documented `--mode continuous_work_order` in `W3_DIRECT.md`.
- **Runtime `/w6` `system-apply` vs Owner/Upstream Git Upgrades:** Runtime `/w6` `integrity.py system-apply` always requires `ACTIVE_BATCHES == []` so agents cannot hot-swap `.py` files mid-batch. For backward-compatible upstream/owner Git upgrades (zero schema breaks, isolated worktree tests + compatibility drill passed), pulling at a clean stage boundary (e.g., `W2 DONE -> W3_DIRECT_READY`) is safe strictly when `0` helper leases and `0` pending WAL intents exist; `batch.py resume` surfaces `"system_rules_changed": true` cleanly without resetting the batch.

## Upgrading from `v1.2.0` to `v1.3.0`
- **Zero forced migration:** All existing `v1.2.0`, `v1.1.x`, and pre-`v1.1.0` novels, batches, and 3,500+ legacy `MASTER_GLOSSARY.json` entries continue working out of the box.
- **What's new in `v1.3.0`:**
  - Thin root CLI launcher `python -B nwu.py` (blocks false `site-packages` workspaces; all `workflow/helpers/*.py` paths remain intact) + thin `CLAUDE.md` bridge + visual Quick Start guide `docs/QUICK_START_VI.pdf`.
  - 6 external W3 adapters (`tbl`, `ainiee`, `linguagacha`, `galtransl`, `generic_csv_md`, declarative JSON `custom`) + `agent_direct` with shared semantic projection verification (`workflow/adapters/`).
  - On-demand utilities: `/clean-source`, `/compare` (`diff-view`), `/save-edits` (`sync-manual-edit`), `estimate`, `prefs-get`/`prefs-set`, opt-in Light QA (`SPOT_CHECKED`), declarative custom export (`every_n_chapters`), and `w4-blind-reader.md`.
  - 2-scope surgical `POSTED` errata (`radar.py sweep-posted`, auto-backup under `history/posted_readers/`, `--ceo-override-posted --reason "..."`, `--publish-only`, discrete `--chapters`) + docs-only opt-in browser publishing guidance (`W5`).
  - Zero-network 21-day offline update reminder stored in `user_config/USER_PREFERENCES.json` (toggle anytime via `python -B nwu.py batch prefs-set --update-reminder off|on --update-reminder-days 21`).
- **Managed upstream additions:** `nwu.py`, `CLAUDE.md`, `docs/`, `workflow/adapters/`.
- **After completing `/upgrade`:** Reset the offline update reminder cycle once:
  ```powershell
  python -B nwu.py batch prefs-set --mark-update-checked --json
  ```

## Upgrading from `v1.1.1` to `v1.2.0`
- **Zero forced migration:** All existing `v1.1.1`, `v1.1.0`, and pre-`v1.1.0` batches and novels remain 100% backward compatible.
- **What's new in `v1.2.0` (`G08` + `G12`):**
  - Optional bounded continuous `W3_DIRECT` Work Orders via `batch.py w3-next --mode continuous_work_order --max-chunks <N> [--work-order-id <id>]` (shared static prefix per Work Order, read-only `integrity.py validate-w3-chunk --check-only` for workers, fail-closed `continuity_pin` / `W3_CONTINUITY_STALE` enforcement, and `W3SEAM_*` queue generation for `parallel_frozen` seams; see [workflow/BENCHMARK_PROTOCOL_G08.md](workflow/BENCHMARK_PROTOCOL_G08.md)).
  - Trigger-driven Cold-Shelf index in [presets/RARE_CASE_INDEX.md](presets/RARE_CASE_INDEX.md) (`RC-01`..`RC-06` + `NEVER_COLD_SHELF` safety boundary).

## Upgrading from `v1.1.0` to `v1.1.1`
- **Zero forced migration:** All `v1.1.0` and pre-`v1.1.0` batches/novels work out of the box.
- **Note on new safety & QA tooling:**
  - `guarded_patch.py apply-reader` and `commit-deltas` now require scoped `ceo_lock_receipt` fields (`edition_id`, `target_locus`/`target_key`, `op`, `expected_before_sha`, `expected_after_sha`) when unlocking `ceo_lock`, and lock chapter headings by default unless `allow_heading_edit: true`.
  - New helpers available immediately: `batch.py release-hold`, `batch.py glossary-query`, `batch.py render-gate-report`, `batch.py build-review-pkg` (`<= 2` concurrent W4 reviewers), `--shared-global` (`slice-window`), `--stage-context maintenance` (`guarded_patch.py commit-deltas` when `ACTIVE_BATCHES == []`), and `--hako-split-chapters <N>` (`export.py w5-export`/`w5-zip`).
  - `/new` records one-time host + AI agent + optional external AI preference inside `user_config/USER_PREFERENCES.json` (`R15-01`).

## Upgrading Existing Pre-`v1.1.0` Novels (Opt-In `preset-refresh` & `W3_DIRECT`)

All existing pre-`v1.1.0` novels and batches continue working **out of the box with zero forced migration**:
- Existing batches without `w3_lane` or `raw0_origin` default cleanly to Lane A (`external_tbl`) and keep `switch-w3-lane` hard-locked whenever `raw0_sha != None`.
- Existing novels keep their locked `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, `MASTER_GLOSSARY.json`, `NEGATIVE_KEEP.jsonl`, and `CHAPTER_MAP.csv` completely untouched (`Zero Live-Link`).
- **Optional — Enable `W3_DIRECT` (Lane B Direct AI Translation) on a future batch:** pass `--w3-lane agent_direct` to `batch.py start`, or switch any pre-`RAW0` batch via `batch.py switch-w3-lane --novel <id> --batch <batch_id> --lane agent_direct --session <session_id> --json`.
- **Optional — Pull selective upgrades from the `v1.1.0` 10-preset library into an existing pre-`v1.1.0` novel (between batches, `ACTIVE_BATCHES == []`):**
  1. Seal a reproducible preset baseline snapshot once (zero mutations to locked authority/chapter files):
     ```powershell
     python workflow/helpers/batch.py init-preset-snapshot --novel <novel_id> --primary-genre <slug> --json
     ```
     *(If skipped, `preset-refresh` fails closed with `MISSING_PRESET_SNAPSHOT_BASELINE` so nothing is ever guessed.)*
  2. Stage ONLY the approved rules/hygiene updates targeting `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, and/or `NOVEL_PROFILE.json#effective_config` (`replace_future_config`, with `operator_approved: true` provenance) and commit atomically:
     ```powershell
     python workflow/helpers/guarded_patch.py commit-deltas --novel <novel_id> --stage-context preset-refresh --deltas <refresh_deltas.jsonl> --json
     ```
     This hard-blocks `CHAPTER_MAP.csv` (`POSTED`), `MASTER_GLOSSARY.json` (`ceo_lock`), `NEGATIVE_KEEP.jsonl`, and `ISSUES_AND_LESSONS.csv`, atomically updates `staging/seeded_preset_snapshot/`, and supports full `guarded_patch.py rollback --novel <novel_id> --delta-id <delta_id>`.
- **Optional — Personal cross-novel presets:** Run `python workflow/helpers/batch.py preset-scaffold --slug <my_slug> --scope user --json` to create a git-ignored preset under `user_config/presets/genres/` (`user > tracked`, zero `git pull` conflicts).

## Before You Upgrade
1. Confirm no batch helper command is mid-execution (`0` live helper leases and `0` pending WAL intents), check `shared/system_patches/pending/` has no unapplied Tier-3 patches, and ensure `novels/<novel_id>/ACTIVE_BATCHES.json` is empty (or, for backward-compatible PATCH Git upgrades with zero schema breaks, paused cleanly at a stage boundary such as `W2 DONE -> W3_DIRECT_READY` after verifying compatibility).
2. Ensure Python **`3.11–3.15`** is available on `PATH` (standard library only, `0` external packages required).

---

## Path A — `git clone` Users (Recommended)

1. From your NWU repository folder, verify `git ls-files -- novels/ user_config/` lists **only** `novels/_template/**` and zero files under `user_config/` (plus `git status` shows no unintended tracked personal files), switch to `main`, and only after `git checkout main` succeeds run fast-forward pull:
   ```powershell
   git ls-files -- novels/ user_config/
   git checkout main
   if ($LASTEXITCODE -eq 0) { git pull --ff-only }
   ```
   *(Untracked `novels/<novel_id>/` and `user_config/` files stay protected by `.gitignore` while Git updates tracked Core files.)*
2. Run the verification test suite and reset the offline reminder timestamp:
   ```powershell
   $env:PYTHONDONTWRITEBYTECODE='1'
   python -B nwu.py --version
   python -B -m unittest discover -s workflow/tests -v
   python -B nwu.py batch prefs-set --mark-update-checked --json
   ```
3. Confirm all tests exit `0` (`OK`) before resuming work.

---

## Path B — `.zip` Archive Users (No Git — PC & Cloud-Only Google Drive)

### B1. Recommended: In-Place Zero-Novel-Copy Upgrade (`nwu.py upgrade --zip`)
Works identically on **PC (no Git)** and **Cloud-Only (Phone + Google Drive + Gemini Tasks, Zero PC)** without copying your `novels/` directory:

1. Download the official NWU Release `.zip` from GitHub Releases (on Cloud-only, upload it to your Google Drive).
2. Preview changes read-only (`0` disk writes):
   ```powershell
   python -B nwu.py upgrade --zip <path/to/NWU_release.zip> --check-only --json
   ```
3. Apply the verified crash-safe in-place Core upgrade (checks `in_progress` batches, `live_helpers` leases, and pending WAL intents; verifies `SYSTEM_VERSIONS.json` SHA-256 of every tracked Core file; backs up replaced/removed Core files, `docs/*`/root Core docs, and `SYSTEM_VERSIONS.json` under `shared/system_patches/backups/upgrade_*/`; writes `.tier3_swap_journal.json` before the first live write so any mid-upgrade crash recovers byte-exact via `python -B nwu.py integrity system-recover --patch-id <id>`; removes obsolete tracked Core files; and copies **`0` bytes** of `novels/<novel_id>/`, `user_config/`, or `local_overrides/`):
   ```powershell
   python -B nwu.py upgrade --zip <path/to/NWU_release.zip> --json
   ```
4. Verify health & reset the offline update reminder:
   ```powershell
   python -B nwu.py diagnose --json
   python -B nwu.py batch prefs-set --mark-update-checked --json
   ```
   *(On Cloud-Only Gemini Tasks: because your 1-time thin Native User Skill in [docs/GEMINI_TASK_USER_SKILL.md](docs/GEMINI_TASK_USER_SKILL.md) reads live workspace rules directly from Drive, you do **not** need to reinstall the skill after normal `/upgrade` releases.)*

### B2. Manual Fallback (Sibling Folder Extraction — Class 0 Bootstrap)
If Python cannot execute `nwu.py upgrade --zip` (e.g., corrupted Core script):
1. **Extract the new `.zip` into a NEW sibling folder** (for example `Novel_Workflow_Unified_new` alongside your existing folder). **Do NOT extract blindly on top of your existing folder** without `nwu.py upgrade --zip`, because manual extraction can leave stale deleted Core files behind.
2. Copy ONLY your personal data from the old folder into the new folder:
   - **`novels/<novel_id>/`** — copy each of your novel folders under `novels/` (**do NOT copy `novels/_template/`** so you keep the upgraded template from the new release).
   - **`user_config/`** — copy the entire folder (`USER_PREFERENCES.json`, `LOCAL_RULES.md`, `registered_novels.json`, and `REJECTED_CORE_PROPOSALS.jsonl` if present).
3. Inside the **new** folder, run the verification test suite:
   ```powershell
   $env:PYTHONDONTWRITEBYTECODE='1'
   python -B -m unittest discover -s workflow/tests -v
   ```
4. Before retiring the old folder, verify parity between old and new folders (`novels/<novel_id>/`, `user_config/`, and `shared/system_patches/{pending,backups,applied}/` without overwriting the new `SYSTEM_VERSIONS.json`).

---

## References
- Human Quick-Start (Tiếng Việt): [START_HERE.md](START_HERE.md)
- Overview & Architecture: [README.md](README.md)
- Agent Contract: [AGENTS.md](AGENTS.md)
