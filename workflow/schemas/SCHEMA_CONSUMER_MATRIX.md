# NWU Schema & Authority Consumer Matrix (`WP_AUTHORITY`)

This matrix maps **100% of field groups** across all **11 JSON Schemas** plus **`STYLE.yaml`**, **`CHAPTER_MAP.csv`**, and **`ISSUES_AND_LESSONS.csv`** (14 structured artifacts total) to their exact NWU Stage(s), Owner JOB(s), Python Helper subcommand(s), Writer(s), and Reader/Gate Consumer(s). Every declared field has at least one active runtime or governance consumer (**zero orphan fields**).

---

## 1. `WORKSPACE.schema.json` -> `WORKSPACE.json` (Workspace Manifest)

| Field Group | Exact Fields | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Identity & Lifecycle | `schema_version`, `workspace_id`, `name`, `workspace_type`, `status`, `updated_date` | Core / Release / All | `JOB4_FILE_OPS` / Main | `integrity.py system-apply` (validation) | Main Orchestrator (under CEO gate) | `AGENTS.md` startup check, release tooling, host bootstrap |
| Core Architecture & Host Portability | `architecture` (`standalone_runtime`, `generic_multi_novel_core`, `public_repo_ready_core`, `external_cli_runtime_dependency`, `preferred_host`, `host_portable`, `host_runtime_verified`, `python_version_support`) | Core / Release | `JOB4_FILE_OPS` / Main | `integrity.py system-stage` (leakage & scope check) | Main Orchestrator / CEO gate | Host detection, `capabilities/SKILL_ROUTER.md`, Python compatibility matrix, release gate verification |
| Orchestration & Stage/JOB Registry | `orchestration` (`canonical_writer_model`, `max_delegation_depth`, `subagent_model_default`, `worker_count_policy`, `role_briefs_dir`, `work_order_template`, `session_cadence`), `stages` (`W1`, `W2`, `W3_DIRECT`, `W4`, `W5`, `W6`), `jobs`, `core_skills`, `core_helpers` | W1, W2, W3_DIRECT, W4, W5, W6 | All JOBs / Main | All 5 helpers (path/manifest validation) | Main Orchestrator (Tier-3 governed) | Main Orchestrator work-order builder (`WORK_ORDER_TEMPLATE.md`), `SKILL_ROUTER.md`, `batch.py slice-window`, `batch.py w3-next` |
| External Translation Lane Contract | `external_translation_lane` (`nwu_stage`, `operator`, `input_zip_members`, `glossary_member_name_tbl_verified`, `output_artifact`, `raw0_intake_policy`) | W2, W4 | `JOB2_TERMINOLOGY`, `JOB4_FILE_OPS` | `integrity.py verify-w2-delivery`, `integrity.py verify-w2-zip`, `integrity.py intake-raw0` | Main Orchestrator (updated on Gate `G5b`) | W2 3-file verifier (`input_zip_members`), W4 zero-ceremony `RAW0` intake |
| Direct Translation Lane Contract (`v1.1.0`) | `direct_translation_lane` (`nwu_stage`, `stage_id`, `skill_path`, `worker_brief`, `output_artifact`, `default_cjk_budget`, `w4_isolation_policy`) | W2, W3_DIRECT, W4 | `JOB2_TERMINOLOGY`, `JOB4_FILE_OPS`, Main | `batch.py w3-next`, `batch.py w3-record`, `batch.py switch-w3-lane`, `integrity.py validate-w3-chunk`, `integrity.py merge-w3-direct`, `integrity.py intake-raw0` | Main Orchestrator (Tier-3 governed) | `W3_DIRECT.md`, `.agents/skills/nwu-direct-translate/SKILL.md`, `w3-chunk-translator.md`, fresh-context W4 isolation |
| Concurrency & Novel Isolation | `concurrency_model` (`tier_1`, `tier_2`, `tier_3`), `novel_isolation` (`novels_root`, `template_path`, `registered_novels`) | W1–W6, Core | `JOB4_FILE_OPS` | `batch.py`, `guarded_patch.py`, `integrity.py` (path containment) | Main Orchestrator (novel onboarding) | Path-containment guard (exit `5`), Tier-3 quiescent scan across `novels/*/ACTIVE_BATCHES.json` |
| Release & Build Gates | `gates` (`build_wp_status`, `tbl_fixture_g5b_passed`, `product_root_e2e_g5d_passed`, `final_independent_qa_a55_passed`, `migration_allowed`, `runtime_release`, `runtime_activation_authorized`), `release` (`active_version`, `candidate_release`, `releases_dir`) | Release / Maintenance | Main / CEO | `integrity.py` (release gate checks) | Main Orchestrator after CEO sign-off | Release activation gate (`A57`), `RELEASE_MANIFEST.json` parity check |

---

## 2. `NOVEL_PROFILE.schema.json` -> `novels/<novel_id>/NOVEL_PROFILE.json` (Tier-2 Authority)

| Field Group | Exact Fields | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Novel Identity & Metadata | `schema_version`, `novel_id`, `display_title`, `notes` | W1–W6 | `JOB1_SOURCE` | `batch.py`, `guarded_patch.py`, `radar.py`, `export.py` | Main via `guarded_patch.py commit-deltas` | Identifier safety & novel isolation checks across all 5 helpers |
| Edition & Bridge Guard Authority | `source_authority_state`, `primary_edition_id`, `editions[]` (`edition_id`, `label`, `source_relpath`, `status`), `legacy_source_inventory_ref` | W1, W4, W5, W6 | `JOB1_SOURCE`, `JOB4_FILE_OPS` | `integrity.py bridge-guard`, `batch.py start`, `batch.py check-source`, `batch.py mark-posted` | Main via `guarded_patch.py commit-deltas` (CEO receipt on `UNRESOLVED -> PINNED_PRIMARY`) | Bridge Guard (exit `3`), `batch_id` edition disambiguation (`<edition>__C...`), witness proof rebinding |
| Source Encoding & Layout Rules | `source_encoding`, `source_eol`, `trailing_eol`, `blank_line_policy`, `coord_mode` | W1, W4, W5 | `JOB1_SOURCE`, `JOB4_FILE_OPS` | `batch.py start`, `batch.py check-source`, `radar.py scan`, `guarded_patch.py apply-reader` | Main via `guarded_patch.py commit-deltas` | Lossless `GB18030 -> UTF-8` check (exit `6`), EOL/blank-line validation, `BATCH_STATE.coord_mode` initialization |
| Chapter Parsing & False-Heading Guards | `chapter_heading_regex`, `false_heading_guards[]` (`guard_id`, `pattern`, `reason`) | W1, W4, W5, W6 | `JOB1_SOURCE` | `batch.py check-source`, `radar.py scan`, `batch.py mark-posted`, `export.py w5-export`, `export.py w5-zip` | Main via `guarded_patch.py commit-deltas` (W1/W4/W6 parser repairs) | Shared chapter-slice byte boundary parser, W1 `TITLE_ONLY`/`BODY_MISSING` classifier, W4 Layer-1 boundary check |
| Reader vs Hako Export Rules & Format Policy | `reader_prefix_rule` (`reader_has_triple_star_prefix`, `hako_prefix`, `distinguish_reader_vs_hako_by_prefix_alone`), `author_note_policy` (`strip_for_hako`, `separator_patterns`, `preserve_in_full_reader`), `export_profile` (`publish_format`, `full_reader_format`, `source_input_format`) | W1 (`/new`), W5, W6 | `JOB4_FILE_OPS`, `JOB1_SOURCE` | `batch.py convert-source`, `export.py w5-export`, `export.py w5-zip` | Main via `guarded_patch.py commit-deltas` | W5 `Hako`/`plain_txt`/`markdown`/`epub` export & author-note stripping, `FULL Reader` preservation, ban on `***`-only classification |
| Editorial & Post-W4 Workflow Mode | `q1_editorial_allowed`, `post_w4_mode` (`full_w5_w6` \| `fast_publish_after_w4`) | W1 (`/new`), W4, W5 | `JOB3_REVIEW_ONLY`, Main | `w4-chunk-semantic-reviewer` (read-only contract), Main W4/W5 triage, `export.py w5-export` | Main via `guarded_patch.py commit-deltas` (CEO policy) | Controls whether optional non-blocking editorial polish is permitted in W4/W5 and whether W4 auto-exports cleanly (`fast_publish_after_w4`) or enters `full_w5_w6` |
| Genre & Hybrid Mixins *(Optional, 100% Backward Compatible)* | `primary_genre`, `secondary_mixins[]` *(max `2`, unique, distinct from `primary_genre`)* | W1 (`/new`), W2, W6 | `JOB1_SOURCE`, `JOB2_TERMINOLOGY` | `batch.py init-novel`, `guarded_patch.py commit-deltas` | Main via `batch.py init-novel` / `guarded_patch.py commit-deltas` | 1-time `/new` genre seed (`primary_genre` sets base voice/pronoun frame; `<= 2` `secondary_mixins` lend only domain terminology & trap lenses); W2 empirical occurrence check prevents speculative `STYLE.yaml` bloat |
| Direct Translation Lane & Seeded Preset Lifecycle *(Optional `v1.1.0–v1.3.1`, 100% Backward Compatible)* | `default_w3_lane`, `default_w3_adapter`, `w3_chunk_config` (`soft_min_cjk`, `soft_max_cjk`, `hard_split_chapter_cjk`), `preset_snapshot_sha256`, `effective_config` (`seeded_from`, `zh_hygiene_max_line_chars`, `dialogue_openers`, `noise_line_patterns`, `future_batch_overrides`), `qa_mode`, `review_scope` | W1 (`/new`), W2, W3_DIRECT, W4, W6 | `JOB1_SOURCE`, `JOB2_TERMINOLOGY`, `JOB4_FILE_OPS` | `batch.py init-novel`, `batch.py init-preset-snapshot`, `batch.py start`, `batch.py w3-next`, `guarded_patch.py commit-deltas --stage-context preset-refresh`, `guarded_patch.py rollback` | Main via `batch.py init-novel`, `batch.py init-preset-snapshot`, `guarded_patch.py commit-deltas` | Defaults `w3_lane`/`w3_adapter`, `qa_mode`/`review_scope`, and CJK budget per novel; pins reproducible `staging/seeded_preset_snapshot/` SHA-256 baseline for lock-safe `preset-refresh` & `replace_future_config` |

---

## 3. `ACTIVE_BATCHES.schema.json` -> `novels/<novel_id>/ACTIVE_BATCHES.json` (Tier-1 Concurrency Locks)

| Field Group | Exact Fields | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Lock Table Header | `schema_version`, `novel_id`, `updated_at` | W1, W4, W5, W6 | `JOB4_FILE_OPS` | `batch.py start`, `batch.py resume`, `batch.py close` | `batch.py` under shared novel commit lock + write-ahead intent | All novel-locked helper operations & schema validator |
| Range & Directory Isolation | `active_batches[].batch_id`, `edition_id`, `reserved_range` (`start`, `end`), `canonical_dir` | W1, W6, Tier-3 | `JOB4_FILE_OPS` | `batch.py start`, `batch.py diff-master`, `integrity.py system-apply` | `batch.py start` (add), `batch.py close` (remove) | Rejects overlapping `(novel_id, edition_id, reserved_range)` or duplicate `canonical_dir` (exit `5`); drives W6 `diff-master` across concurrent open batches |
| Session Ownership & Quiescent Status | `active_batches[].session_id`, `slot_generation`, `status`, `started_at` | W1, W4, W5, W6, Tier-3 | `JOB4_FILE_OPS` | `batch.py start`, `batch.py resume`, `batch.py close`, `integrity.py system-apply` | `batch.py start`, `batch.py resume` (rotates `session_id` + increments `slot_generation`), `batch.py close` | Enforces single-owner session handover (`--from-session` or `--ceo-force-session-takeover`); blocks Tier-3 `.py`/schema swap while any batch has `status == "in_progress"` (exit `3`) |

---

## 4. `BATCH_STATE.schema.json` -> `novels/<novel_id>/batches/<batch_id>/BATCH_STATE.json` (Batch State Machine)

| Field Group | Exact Fields | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Batch Coordinates & Scope | `schema_version`, `novel_id`, `batch_id`, `edition_id`, `reserved_range` (`start`, `end`), `coord_mode` | W1–W6 | `JOB4_FILE_OPS` | `batch.py start`, `check-source`, `slice-window`, `guarded_patch.py`, `export.py` | `batch.py start` (immutable coordinates) | All batch-scoped helpers & path/edition containment checks |
| Chapter Sets | `active_chapters`, `releasable_chapters`, `chapters_hold`, `chapters_posted` | W1, W4, W5, W6 | `JOB1_SOURCE`, `JOB4_FILE_OPS` | `batch.py start`, `check-source`, `mark-hold`, `mark-posted`, `integrity.py intake-raw0`, `check-a51`, `export.py w5-export`, `export.py w5-zip` | `batch.py` (`check-source` excludes CEO-excluded `BODY_MISSING`; `mark-hold` removes from `releasable_chapters`; `mark-posted` updates `chapters_posted`) | `intake-raw0` chapter parity against `active_chapters`; `check-a51` scope; `w5-export`/`w5-zip` blocks `HOLD`/excluded chapters in `Hako` (exit `3`) |
| Stage, Gate & 6-State Lifecycle | `stage`, `current_gate`, `lifecycle_flags` (`file_ready`, `batch_effective`, `gui_imported`, `semantic_verified`, `release_ready`, `posted`) | W1–W6 | `JOB4_FILE_OPS` | `batch.py`, `integrity.py`, `export.py` | Helpers & Main Orchestrator on gate clearance (never auto-sets `gui_imported: true`) | Disk-authoritative resume, stage entry preconditions, honest lifecycle reporting |
| Authority & Core Rule Versions | `authority_version`, `last_diffed_authority_version`, `seen_system_rules_version` | W1, W4, W6 | `JOB4_FILE_OPS` | `batch.py start`, `batch.py resume`, `batch.py diff-master`, `integrity.py check-a51` | `batch.py start` (initializes), `batch.py diff-master` (updates `last_diffed_authority_version`), `batch.py resume` (checks `seen_system_rules_version`) | Selective stale invalidation (`diff-master`), Gate `A51` requires `last_diffed_authority_version == live_authority_version`, alerts on Tier-3 `rules_version` bump |
| Cryptographic Lineage & Artifact Pins | `source_clean_sha`, `batch_glossary_sha`, `master_sha256`, `lineage_proven`, `delivery_id`, `style_yaml_sha`, `style_yaml_sha_at_raw0`, `raw0_sha`, `reader_current_sha` | W1, W2, W4, W5 | `JOB2_TERMINOLOGY`, `JOB4_FILE_OPS` | `batch.py check-source`, `integrity.py verify-w2-delivery`, `integrity.py verify-w2-zip`, `integrity.py intake-raw0`, `guarded_patch.py apply-reader`, `export.py w5-export`, `export.py w5-zip` | `check-source`, `verify-w2-delivery`, `verify-w2-zip`, `intake-raw0`, `apply-reader` | Immutability guard after `RAW0` bind, `verify-w2-delivery`/`verify-w2-zip` lineage check, `apply-reader` `expected_before_sha` guard, `w5-export`/`w5-zip` single-read `reader_current_sha` pin |
| W4 Polysemy Watchlist | `w4_watchlist[]` (`term_cn`, `branch`, `expected_target`, `ordinary_senses_note`) | W2, W4 | `JOB2_TERMINOLOGY`, `JOB3_REVIEW_ONLY` | `integrity.py verify-w2-delivery`, `integrity.py verify-w2-zip`, `radar.py scan`, `batch.py slice-window` | Main Orchestrator at W2 (validated against `--w2-decisions` by `verify-w2-delivery`/`verify-w2-zip`) | Layer-1 radar Branch B/C detection, Layer-2 `w4-chunk-semantic-reviewer`, Layer-3 `w4-failure-family-hunter` |
| Per-Chapter State & Authority Pin | `chapters.<id>` (`state`, `input_sha256`, `reviewed_authority_version`, `hold_receipt_ref`) | W1, W4, W5, W6 | `JOB3_REVIEW_ONLY`, `JOB4_FILE_OPS` | `batch.py resume`, `diff-master`, `mark-reviewed`, `mark-hold`, `release-hold`, `integrity.py check-a51` | `batch.py` (`start`, `diff-master`, `mark-reviewed`, `mark-hold`, `release-hold`), `guarded_patch.py apply-reader` | `batch.py resume` outputs remaining non-`verified`/`stale` chapters; `release-hold` sets stale when `reviewed_authority_version < live_authority_version`; `diff-master` delta window `(reviewed_authority_version, live_authority_version]`; `check-a51` verifies zero `stale` & valid `hold_receipt_ref` |
| Session Audit | `last_session_id`, `updated_at` | W1–W6 | `JOB4_FILE_OPS` | `batch.py start`, `resume`, `close`, `mark-*`, `guarded_patch.py` | Every transactional batch mutation | Session handover continuity & crash-recovery diagnostics |
| W3 Dual-Lane, Adapters, Light QA & Direct Chunk State *(Optional `v1.1.0–v1.3.1`, 100% Backward Compatible)* | `w3_lane`, `w3_adapter`, `w3_lane_generation`, `raw0_origin`, `w3_merged_raw0_sha`, `w3_chunks[]` (`execution_mode` incl. `continuous_work_order`, `metrics.continuity_pin`, `metrics.continuity_stale`), `w3_translator_sessions[]`, `w3_contamination_flag`, `qa_mode`, `review_scope`, `spot_checked`, `audited_chapters[]`, `delivery_dir_relpath`, `delivery_receipt_relpath`, `style_projection_filename`, `manual_edit_anchors[]` | W2, W3_DIRECT, W4, W5 | `JOB4_FILE_OPS`, `JOB3_REVIEW_ONLY`, Main | `batch.py start`, `batch.py switch-w3-lane`, `integrity.py project-w2-delivery`, `batch.py w3-next`, `batch.py w3-record`, `integrity.py validate-w3-chunk` (`--check-only`), `integrity.py merge-w3-direct`, `integrity.py intake-raw0`, `guarded_patch.py sync-manual-edit` | Transactional W3/W4 helpers on Main & `intake-raw0` (workers `--check-only` read-only) | Locks lane/adapter switching once `raw0_sha != null`, binds non-TBL adapter delivery paths, supports opt-in Light QA (`SPOT_CHECKED` >=10%), enforces `E_REVERTS_FIX` on `/save-edits`, enforces `continuity_pin` / `W3_CONTINUITY_STALE`, and isolates `w3_translator_sessions` for W4 Blind Review |

---

## 5. `SYSTEM_VERSIONS.schema.json` -> `shared/system_patches/SYSTEM_VERSIONS.json` (Tier-3 Core Manifest)

| Field Group | Exact Fields | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Core Version & Timestamp | `schema_version`, `rules_version`, `updated_at` | W1, W4, W6, Tier-3 | `JOB4_FILE_OPS` | `integrity.py system-apply`, `batch.py start`, `batch.py resume` | `integrity.py system-apply` (bumps `rules_version` on swap) | Copied into `BATCH_STATE.seen_system_rules_version` at `start`; checked by `batch.py resume` to surface rule changes |
| Tracked Core Manifest | `tracked_files.<relpath>` (`sha256`, `bytes`) | W6, Tier-3, Release | `JOB4_FILE_OPS` | `integrity.py system-stage`, `system-apply`, `system-recover` | `integrity.py system-apply` (after verified atomic swap) | TOCTOU guard (`pre_patch_manifest_sha256` & `post_patch_manifest_sha256` verification), Core integrity audit |

---

## 6. `RELEASE_MANIFEST.schema.json` -> `releases/<version>/RELEASE_MANIFEST.json` (Release Candidate `A57`)

| Field Group | Exact Fields | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Release Identity | `schema_version`, `version`, `candidate_commit`, `generated_at` | Release (`A57`) | Main / `JOB4_FILE_OPS` | Release packager / `integrity.py sha256` | Main Orchestrator when cutting a release candidate | CEO release acceptance (`A57`), `WORKSPACE.json -> release` parity |
| Core File Digests | `core_files.<relpath>` (`sha256`, `bytes`) | Release (`A57`) | `JOB4_FILE_OPS` | `integrity.py sha256` / manifest verifier | Release candidate builder | Verifies release snapshot matches `SYSTEM_VERSIONS.json` tracked Core bytes 100% |
| Gate & QA Evidence | `gates_verified` (`g5b_tbl_fixture`, `g5c_helpers_windows`, `g5d_product_root_e2e`, `a55_blind_context_qa`), `post_build_qa_report_sha256` | Release (`A57`) | `JOB3_REVIEW_ONLY`, Main | Independent QA / `integrity.py sha256` | Main Orchestrator after Gate `G5b`/`G5c`/`G5d`/`A55` completion | Blocks promotion until all required build/E2E/blind-context QA gates are `PASS` and QA report SHA is pinned |
| Authorization Flags & Acceptance Receipt | `acceptance_receipt_required`, `acceptance_receipt_ref`, `acceptance_receipt_sha256`, `migration_allowed`, `runtime_release`, `runtime_activation_authorized` | Release (`A57`) | CEO / Main | Release activation check (`validate_schemas.py` + `integrity.py sha256`) | Main Orchestrator strictly after CEO acceptance receipt | Hard gate preventing premature migration or runtime activation; verifies `acceptance_receipt_ref` file existence & exact `acceptance_receipt_sha256` |

---

## 7. `MASTER_GLOSSARY.schema.json` -> `novels/<novel_id>/MASTER_GLOSSARY.json` (Tier-2 Authority)

| Field Group | Exact Fields | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Document Header | `schema_version`, `novel_id`, `updated_at`, `terms[]` | W2, W4, W6 | `JOB2_TERMINOLOGY`, `JOB4_FILE_OPS` | `guarded_patch.py commit-deltas`, `batch.py diff-master`, `integrity.py verify-w2-delivery`, `integrity.py verify-w2-zip` | Main via `guarded_patch.py commit-deltas` | Schema validation, `master_sha256` lineage binding in W2 delivery receipt, `authority_snapshot_at_start.json` |
| Canonical Identity & Alias Mapping | `canonical_id`, `source`, `source_variants[]`, `target` | W2, W4, W5, W6 | `JOB2_TERMINOLOGY` | `batch.py pending-terms`, `batch.py slice-window`, `guarded_patch.py commit-deltas`, `radar.py scan` | Main via `guarded_patch.py commit-deltas` (merge key `(normalized_source, scope)` + global alias collision check) | W2 projection into `BATCH_GLOSSARY.json`, `pending-terms` dedup, `diff-master` affected-chapter scan, W4/W5 glossary consistency checks |
| Polysemy & Semantic Taxonomy | `senses[]` (`sense_id`, `meaning`, `usage_type`), `category`, `subcategory`, `gender` | W2, W4, W6 | `JOB2_TERMINOLOGY` | `integrity.py verify-w2-delivery`, `integrity.py verify-w2-zip`, `batch.py slice-window`, `radar.py scan` | Main via `guarded_patch.py commit-deltas` | Strict semantic-only `category` (`<domain>.<type>`) projected into TBL flat semantic category in `BATCH_GLOSSARY.json`; `senses[]` drives 3-Branch Polysemy Routing (A/B/C) & W4 contextual disambiguation; `gender` informs pronoun QA and projects as optional lowercase `gender` (`male`/`female`/`neutral`) into `BATCH_GLOSSARY.json` (Gate `G5b` verified on TBL v1.9.2) |
| Scope, Authority Tier & Lock Policy | `scope`, `authority_tier`, `target_lock`, `decision_status`, `owner` | W2, W4, W5, W6 | `JOB2_TERMINOLOGY`, CEO | `guarded_patch.py apply-reader`, `guarded_patch.py commit-deltas`, `integrity.py verify-w2-delivery`, `integrity.py verify-w2-zip`, `radar.py scan` | Main via `guarded_patch.py commit-deltas` (CEO `grilling` required for `ceo_lock` / `authority_tier: "ceo_locked"`) | `target_lock == "ceo_lock"` hard-blocks silent overwrites (exit `5`); `decision_status` routes `approved` / `branch_b_watchlist` / `branch_c_watchlist` / `deprecated`; `scope` forms Tier-2 merge key `(normalized_source, scope)` |
| Usage, Guards & Evidence | `first_use` *(hybrid zero-migration `int \| string \| null`)*, `occurrences_by_batch.<batch_id>[]`, `witness`, `source_context_short`, `negative_guards[]`, `source_version`, `provenance` | W2, W4, W5 (`/wiki`), W6 | `JOB2_TERMINOLOGY`, `JOB1_SOURCE` | `batch.py diff-master`, `batch.py pending-terms`, `radar.py scan`, `export.py glossary-export` | Main via `guarded_patch.py commit-deltas` | `occurrences_by_batch` feeds `authority_snapshot_at_start.json` chapter-link index for selective stale invalidation (`diff-master`) and zero-hit omission; `negative_guards[]` prevents substring/homograph misfires; `first_use` drives spoiler-free `/wiki` cutoff (`end <= cutoff`) while preserving legacy string formats (`zero-migration`) |
| Term Versioning & Audit Trail | `version`, `change_history[]` (`version`, `timestamp`, `actor`, `delta_id`, `summary`), `remark` | W2, W4, W6 | `JOB2_TERMINOLOGY`, `JOB4_FILE_OPS` | `guarded_patch.py commit-deltas`, `guarded_patch.py rollback` | Main / `guarded_patch.py commit-deltas` | `BEFORE/AFTER` traceability at W2/W6 gates, `delta_id` rollback correlation, human/reviewer disambiguation notes (`remark`) |

---

## 8. `BATCH_GLOSSARY.schema.json` -> `novels/<novel_id>/batches/<batch_id>/BATCH_GLOSSARY.json` (W2 Projection)

| Field Group | Exact Fields | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Payload Header | `name`, `source_lang`, `target_lang`, `terms[]` | W2, (External TBL), W4 | `JOB2_TERMINOLOGY`, `JOB4_FILE_OPS` | `integrity.py verify-w2-delivery`, `integrity.py verify-w2-zip`, `batch.py slice-window`, `radar.py scan` | Main Orchestrator during W2 (immutable once `RAW0` is bound) | External TBL translator import, `verify-w2-delivery`/`verify-w2-zip` strict zero-metadata validation (exit `3`), `BATCH_STATE.batch_glossary_sha` pin |
| Projected Term Entries | `terms[].category`, `terms[].source`, `terms[].target`, optional `terms[].gender` *(Gate `G5b` verified on TBL v1.9.2: flat TBL semantic `category`, native `SourceA\|SourceB` pipe aliases, optional lowercase `gender` in `male\|female\|neutral` omitted when `unknown`/`not_applicable`)* | W2, (External TBL), W4 | `JOB2_TERMINOLOGY`, `JOB3_REVIEW_ONLY` | `integrity.py verify-w2-delivery`, `integrity.py verify-w2-zip`, `batch.py slice-window --mode w4-semantic`, `radar.py scan` | Main Orchestrator projected from active non-zero-hit `MASTER_GLOSSARY.json` terms (omitting Branch C short forms) | External TBL translator, `verify-w2-delivery`/`verify-w2-zip` (`ceo_lock` target value + Branch C absence + pipe-alias + zero-metadata check), `radar.py scan` (`longest-match` & reverse `terms` leak detector), `w4-chunk-semantic-reviewer` & `independent-qa-reviewer` sliced glossary |

---

## 9. `NEGATIVE_KEEP.schema.json` -> `novels/<novel_id>/NEGATIVE_KEEP.jsonl` (Tier-2 Authority, JSONL)

| Field Group | Exact Fields | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Guard Identity & Classification | `keep_id`, `type`, `scope` | W2, W4, W5, W6 | `JOB2_TERMINOLOGY`, `JOB3_REVIEW_ONLY` | `guarded_patch.py commit-deltas`, `guarded_patch.py apply-reader`, `radar.py scan`, `batch.py slice-window` | Main via `guarded_patch.py commit-deltas` (CEO `grilling` on create/edit/delete) | Distinguishes `usage_correct`, `ceo_lock`, `approved_fix`, and `intentional_fragment` guards across `line`/`chapter`/`batch`/`global` scopes |
| Exact Target Location | `chapter_id`, `source_exact`, `coord_mode`, `anchor_ref` | W4, W5, W6 | `JOB3_REVIEW_ONLY`, `JOB4_FILE_OPS` | `guarded_patch.py commit-deltas`, `guarded_patch.py apply-reader`, `radar.py scan`, `batch.py diff-master` | Main via `guarded_patch.py commit-deltas` (merge key `(chapter_id, source_exact)`) | `apply-reader` hard-blocks edits violating protected spans (exit `5`); `radar.py scan` suppresses known false positives while verifying preservation; `diff-master` links edits to `chapter_id` |
| Verdict, Provenance & Negative Regression | `verdict_tag`, `reason`, `provenance`, `unchanged_verified` | W4, W5, W6 | `JOB3_REVIEW_ONLY` | `radar.py scan`, `independent-qa-reviewer`, W4 Layer-4 regression check | Main via `guarded_patch.py commit-deltas` | Negative regression confirmation (`unchanged_verified`), W4/W5/W6 reviewer evidence explaining why the span must remain intact |

---

## 10. `QA_LEDGER.schema.json` -> `novels/<novel_id>/batches/<batch_id>/QA_LEDGER.jsonl` (Append-Only Batch Ledger)

| Field Group | Exact Fields | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Operation & Chapter State | `operation_id`, `pass_id`, `chapter_id`, `state`, `input_sha256`, `coord_mode` | W4, W5, W6 | `JOB3_REVIEW_ONLY`, `JOB4_FILE_OPS` | `batch.py resume`, `integrity.py check-a51`, `guarded_patch.py apply-reader` | Main Orchestrator / helpers (append-only; `batch.py resume` truncates partial trailing crash line) | Gate `A51` verifies every active chapter has `radar_done` + `semantic_reviewed` for live `input_sha256`; `chapter_id: null` carries batch-level `W1-W4` `summary` / `NO_PROMOTION` records |
| Action & Issue-to-Consumer Routing | `action`, `family_id`, `finding_id`, `root_issue_id`, `candidate_key`, `owner_job`, `consumer`, `action_status` | W4, W5, W6 | All JOBs (`JOB1`–`JOB4`) | `integrity.py check-a51`, `radar.py sweep-family` (family binding) | Main Orchestrator after worker staging triage & W4/W6 actions | Gate `A51` requires zero open warnings lacking terminal status (`FIX`/`KEEP`/`UNRESOLVED`+receipt), binds `finding_id` to independent verification, persists `fix_loop_count` per `(root_issue_id, candidate_key)` across wave resets, tracks `W1-W4` `SUMMARY` & W6 `NO_PROMOTION`, enforces Issue-to-Consumer follow-through |
| Independent Review & Gate `A51` Proof | `review_mode`, `verdict`, `review_package_sha256`, `reader_readback_sha`, `blocking_level`, `fix_loop_count` | W4, W6 | `JOB3_REVIEW_ONLY` | `integrity.py check-a51`, `batch.py build-review-pkg`, `independent-qa-reviewer` | Main Orchestrator from verified `independent-qa-reviewer` staging output | Gate `A51` evaluates **latest effective** verdict requiring `review_mode == "INDEPENDENT"` AND `verdict == "PASS"` on every `Blocking` (`A`/`B`) finding bound to current candidate (`finding_id`, `review_package_sha256`, `input_sha256`, `reader_readback_sha`, `session_id`); rejects `SELF_REVIEW`/`BLIND_VI_READER`/`BLIND_CONTEXT_CONTAMINATED`; `build-review-pkg` enforces `<= 2` concurrent reviewers (`1` continuous default); enforces persistent `fix_loop_count` cap = 2 |
| Traceability, Readback & Session Audit | `scope_expansion_reason`, `evidence_ref`, `readback_sha`, `session_id`, `timestamp` | W4, W5, W6 | `JOB4_FILE_OPS`, `JOB3_REVIEW_ONLY` | `integrity.py check-a51`, `guarded_patch.py apply-reader` | Main Orchestrator / `guarded_patch.py` | Gate `A51` requires verified `readback_sha` on all applied patches; links `evidence_ref` to `BEFORE/AFTER` receipts or `hold_receipt_ref`; documents justified scope expansion and session lineage |

---

## 11. `TASK_RESULT.schema.json` -> Subagent Staging Terminal Record

| Field Group | Exact Fields | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Work Order & Role Binding | `schema_version`, `work_order_id`, `role`, `status` | W1, W2, W3_DIRECT, W4, W5, W6 | Assigned worker JOB (`JOB1`–`JOB3`) / Main | Main Orchestrator work-order validator, `batch.py w3-record` | All 6 `depth=1` subagent roles (`w1-source-auditor`, `w2-glossary-miner`, `w3-chunk-translator`, `w4-chunk-semantic-reviewer`, `w4-failure-family-hunter`, `independent-qa-reviewer`) | Main Orchestrator validates 4-state termination (`DONE`, `DONE_WITH_CONCERNS`, `BLOCKED`, `NEEDS_CONTEXT`) before integrating staging data |
| Staging Output Integrity | `staging_outputs[]` (`path`, `sha256`) | W1, W2, W3_DIRECT, W4, W5, W6 | `JOB4_FILE_OPS` / Main | `integrity.py sha256`, `batch.py w3-record` | Subagent worker (strictly inside assigned disjoint staging path) | Main verifies staging path containment & exact SHA-256 readback prior to canonical commit |
| Summary, Session Resume & W3 Attempt Pinning | `summary_lines`, `blocking_count`, `non_blocking_count`, `escalate_reason`, `session_handle`, `covered_scope`, `w3_lane_generation`, `attempt_id`, `chunk_id`, `input_pack_sha256` | W1, W2, W3_DIRECT, W4, W5, W6 | `JOB3_REVIEW_ONLY` / Main | Main Orchestrator triage, `batch.py w3-record` | Subagent worker | Enforces `<= 30`-line return summary budget (`1..30`), drives `RESUME FIRST` session reconciliation, and binds W3 attempt-scoped receipts (`<chunk_id>.<attempt_id>.task_result.json`) against stale lane/attempt writes |

---

## 12. `STYLE.yaml` -> `novels/<novel_id>/batches/<batch_id>/STYLE.yaml` (W2 Single-Key YAML Projection)

| Field Group | Exact Keys / Rules | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Single Top-Level Translation Block | `translation: \|-` *(exact 1 top-level key, 0 level-2 YAML keys, 0 banned SHA/issue/changelog/workflow tokens)* | W2, (External TBL), W4 | `JOB2_TERMINOLOGY`, `JOB4_FILE_OPS` | `integrity.py verify-w2-delivery`, `integrity.py verify-w2-zip`, `integrity.py intake-raw0` | Main Orchestrator projected from `CANON_STYLE.md` at W2 (frozen once `RAW0` is bound) | External TBL translator style prompt; `verify-w2-delivery`/`verify-w2-zip` structural & banned-token gate (exit `3`); `BATCH_STATE.style_yaml_sha` & `style_yaml_sha_at_raw0` immutability check |

---

## 13. `CHAPTER_MAP.csv` -> `novels/<novel_id>/CHAPTER_MAP.csv` (Tier-2 Authority, CSV)

| Field Group | Exact Columns | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Composite Key & Index Mapping | `canonical_chapter`, `physical_index`, `logical_index`, `publish_index`, `edition_id` | W1, W4, W5, W6 | `JOB1_SOURCE`, `JOB4_FILE_OPS` | `batch.py check-source --build-map`, `guarded_patch.py commit-deltas`, `batch.py diff-master`, `batch.py mark-posted`, `export.py w5-export`, `export.py w5-zip` | `batch.py check-source` (emits staged delta) -> `guarded_patch.py commit-deltas` (composite merge key `(edition_id, canonical_chapter)`) | Resolves physical vs logical vs publish numbering across editions; keys `authority_snapshot_at_start.json` & `diff-master` chapter invalidation |
| Classification & Source Status | `title`, `status`, `notes` | W1, W4, W5 | `JOB1_SOURCE` | `batch.py check-source`, `w1-source-auditor`, `radar.py scan`, `guarded_patch.py commit-deltas --stage-context new-adoption` | `batch.py check-source` / Main via `guarded_patch.py commit-deltas` | Enforces W1 `NORMAL` / `TITLE_ONLY` / `BODY_MISSING` (including short unquoted VIP paywall stubs classified before `NORMAL`) / `ADOPTED_EXTERNAL_POSTED` (`posted=true`, empty relpath & empty SHA, `notes="adopted_external:<proof>"`) classification; records witness/exclusion/adoption rationale |
| `POSTED` Immutability Guard | `posted`, `posted_reader_relpath`, `chapter_byte_sha256` | W4, W5, W6 | `JOB4_FILE_OPS` | `batch.py mark-posted`, `guarded_patch.py apply-reader`, `guarded_patch.py commit-deltas`, `guarded_patch.py rollback`, `export.py w5-export`, `export.py w5-zip` | `batch.py mark-posted` (atomic multi-target intent with `BATCH_STATE.json`; `commit-deltas` blocks mutating these columns on `POSTED` rows without `--ceo-override-posted`, exit `5`) | `apply-reader` & `rollback` block mutating `POSTED` chapters (exit `5`); `w5-export`/`w5-zip` enforces 100% `chapter_byte_sha256` preservation in `FULL Reader` (bypassed ONLY by BOTH `--ceo-override-posted` AND scoped `--ceo-republish-receipt`) and blocks `POSTED` re-export in `Hako` |

---

## 14. `ISSUES_AND_LESSONS.csv` -> `novels/<novel_id>/ISSUES_AND_LESSONS.csv` (Tier-2 Authority, CSV)

| Field Group | Exact Columns | Stage(s) | Owner JOB(s) | Helper(s) | Writer(s) | Reader / Gate Consumer(s) |
|---|---|---|---|---|---|---|
| Issue Key & Root-Cause Classification | `issue_id`, `stage`, `root_cause_type`, `owner_job` | W4, W5, W6 | Cross-JOB (`JOB1`–`JOB4`) | `guarded_patch.py commit-deltas`, `batch.py diff-master` | Main via `guarded_patch.py commit-deltas` (merge key `issue_id`; zero mutations on W6 `NO_PROMOTION`) | Classifies systemic defects across the 5 root-cause classes and routes ownership across `JOB1`–`JOB4` without forcing one fixed owner |
| Consumer Follow-Through & Guard Link | `consumer`, `status`, `rule_or_guard_ref`, `summary` | W4, W5, W6 | Cross-JOB (`JOB1`–`JOB4`), `JOB3_REVIEW_ONLY` | `independent-qa-reviewer` (W6 QA), `radar.py` / `DOMAIN_ERRORS_AND_LORE.md` linkage | Main via `guarded_patch.py commit-deltas` | Verifies Issue-to-Consumer closure (including `POSTED` errata when CEO declines override), links directly to the enforcing `NOVEL_PROFILE` guard / `DOMAIN_ERRORS` rule / `MASTER_GLOSSARY` term / Tier-3 `patch_id` |
| Lifecycle Timestamps | `created_at`, `updated_at` | W4, W5, W6 | `JOB4_FILE_OPS` | `guarded_patch.py commit-deltas` | Main / `guarded_patch.py commit-deltas` | Chronological audit of lesson promotion and closure |

---

## 15. Field Coverage Audit Summary (Zero Orphan Fields)

| # | Schema / Format | Total Top-Level Fields / Columns | Mapped to Consumer(s) | Orphan Fields |
|---|---|---:|---:|---:|
| 1 | `WORKSPACE.schema.json` | 18 | 18 | 0 |
| 2 | `NOVEL_PROFILE.schema.json` | 29 *(17 req + opt `primary_genre`, `secondary_mixins`, `post_w4_mode`, `default_w3_lane`, `default_w3_adapter`, `w3_chunk_config`, `preset_snapshot_sha256`, `effective_config`, `export_profile`, `qa_mode`, `review_scope`, `notes`)* | 29 | 0 |
| 3 | `ACTIVE_BATCHES.schema.json` | 4 *(+ 8 slot fields)* | 4 *(+ 8)* | 0 |
| 4 | `BATCH_STATE.schema.json` | 45 *(29 req + opt `w3_lane`, `w3_adapter`, `w3_lane_generation`, `raw0_origin`, `w3_merged_raw0_sha`, `w3_chunks`, `w3_translator_sessions`, `w3_contamination_flag`, `qa_mode`, `review_scope`, `spot_checked`, `audited_chapters`, `delivery_dir_relpath`, `delivery_receipt_relpath`, `style_projection_filename`, `manual_edit_anchors`)* | 45 | 0 |
| 5 | `SYSTEM_VERSIONS.schema.json` | 4 | 4 | 0 |
| 6 | `RELEASE_MANIFEST.schema.json` | 13 *(11 req + opt `acceptance_receipt_ref`, `acceptance_receipt_sha256`)* | 13 | 0 |
| 7 | `MASTER_GLOSSARY.schema.json` | 4 *(+ 23 term fields)* | 4 *(+ 23)* | 0 |
| 8 | `BATCH_GLOSSARY.schema.json` | 4 *(+ 4 term fields: 3 req + opt `gender`)* | 4 *(+ 4)* | 0 |
| 9 | `NEGATIVE_KEEP.schema.json` | 11 | 11 | 0 |
| 10 | `QA_LEDGER.schema.json` | 25 | 25 | 0 |
| 11 | `TASK_RESULT.schema.json` | 15 *(9 req + opt `session_handle`, `covered_scope`, `w3_lane_generation`, `attempt_id`, `chunk_id`, `input_pack_sha256`)* | 15 | 0 |
| 12 | `STYLE.yaml` | 1 (`translation`) | 1 | 0 |
| 13 | `CHAPTER_MAP.csv` | 11 | 11 | 0 |
| 14 | `ISSUES_AND_LESSONS.csv` | 10 | 10 | 0 |
| **Total** | **14 Structured Contracts** | **100% Covered** | **100% Mapped** | **0** |
