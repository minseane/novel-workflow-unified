# Post-BUILD QA Report (`v1.3.1` — W3 `agent_direct` P0 Fix, Pre-Dispatch Anti-Duplication & Deterministic `reduce-staging`)

- **Versioning Policy:** **Epoch-Locked Pragmatic SemVer** (`v1.3.0 -> v1.3.1`, backward-compatible `PATCH` release; `rules_version: 16`)
- **Status:** `PASS` *(CEO-authorized for local integration, public export, tagging, and GitHub release push after full verification)*
- **Candidate Code Commit:** `2c9bd3cb926beecd3d95ce908ba72fd3d7853460`
- **Zero-Touch Boundaries Preserved:** `0` external Python runtime dependencies (`pyproject.toml` `dependencies = []`), `0` tracked private novel files (`novels/_template/` only), `0` tracked `user_config/` files, `0` symlinks, `11` exact JSON Schemas preserved in count, `AGENTS.md = 23,055 B <= 24,000 B`, and `docs/QUICK_START_VI.pdf` kept cleanly outside tracked manifest and wheel package-data.

## 1. Delivered Scope (`v1.3.1` — E05 Selective System Evolution + W3 P0 Fix)
1. **W3 `agent_direct` Delivery Brief CRLF / Cast P0 Fix & Relevance-Filtered Provisional Newterms:**
   - Fixed `_build_w3_static_prefix_text` and `AgentDirectAdapter` to normalize CRLF/CR in memory without mutating verified delivery bytes on disk, detect real Markdown ATX `# CAST - CHARACTER GENDERS` headings (`0..3` leading spaces, ignoring fenced/indented code blocks), and avoid duplicate Cast blocks.
   - Added relevance-based filtering for rolling `provisional_newterms` in `w3-next` (forwarding source-matched + immediately preceding validated seam terms) while preserving 100% SHA-256 continuity pins (`provisional_newterms_pins`).
   - Updated W3 stage/subagent/Work Order documentation for `--mode continuous_work_order` and `--shared-global`.
2. **W2 Pre-Dispatch Anti-Duplication & Compact Projection (`pending-terms` & `slice-window`):**
   - Enhanced `pending-terms` with Traditional Chinese stopwords and single-match longest-match span masking of known `MASTER_GLOSSARY` terms (suppressing interior sub-grams while preserving longer/boundary-spanning new compounds).
   - Compactified `slice-window --mode w2-source` (`MASTER_GLOSSARY_slice.json` compact projection; `--shared-global` excludes global terms from per-window slice to eliminate duplication) and added fail-closed `--provisional` read-only handoff validation (`PROVISIONAL_READ_ONLY_NOT_CEO_LOCK`, element-level & outer/inner envelope checks before any writes).
3. **W4 Poka-Yoke `RAW0` Dedup & Non-Blind `--wave-hints` Isolation:**
   - Added `raw0_identical_to_reader` dedup in `slice-window --mode w4-semantic` (omitting duplicate `RAW0_slice.txt` when byte-identical to `Reader_CURRENT_slice.txt` and cleaning stale copies safely).
   - Added fail-closed `--wave-hints` support in `w4-semantic` (binding `novel_id`, `batch_id`, `authority_version`, and single-read `reader_sha256` before any writes) and strict `BLIND_CONTEXT_CONTAMINATED` / `BLIND_DIR_NOT_EMPTY` / `BLIND_DIR_PROTECTED` guards under `novel_commit_lock` (including fail-closed handling of corrupt/invalid `slice_manifest.json`).
4. **Deterministic `batch.py reduce-staging --stage w2|w4`:**
   - Added lossless deterministic grouping of W2/W4 staging JSONL files (`task_result`, `chapter_done`, `radar_keep`, `finding`), preserving 100% witnesses (`source_file`, `source_line`, per-proposal `chapters`/`variants`, W4 `before`/`after`/`reason`/coords, `covered_scope`), physical hardlink dedup, logical window-ID counting, advisory-only family alias clustering (`advisory_only_never_auto_merge: true`, supporting 2-char CJK entity tokens), staging-relative POSIX `out` paths, reserved `slice_manifest.json` & blind-dir write protection, and per-input required-field authority/Reader pin verification.

## 2. Verification & Independent 2-Tier Cross-Model Blind QA Summary
- **Tier-0 Deterministic Tests (clean stdlib-only env with `-W error::DeprecationWarning`):**
  - `workflow.tests.test_e05_evolution`: `7/7 OK` (covering E05 core behavior + Tier-1 & Tier-2 Blind QA regressions).
  - `workflow.tests.test_build2_parity`: `11/11 OK`.
  - `workflow.tests.test_helpers`: `58/58 OK` (full post-Tier-1 verification + targeted post-Tier-2 re-verification of modified seams).
  - `workflow.tests.test_authority_schemas` (`27/27`) & `workflow.tests.test_e2e_integration` (`6/6`): verified GREEN against synchronized `releases/v1.3.1/` manifest.
  - **Manifest & Public Export Idempotency:** `shared/system_patches/SYSTEM_VERSIONS.json` `121/121` tracked Core files (`0` mismatch); `tools/export_public_nwu.py` + `--verify-only` verified `PASS` and idempotent (`0` private leaks).
- **Disposable-Copy Real-Batch Compatibility Drills (zero writes to live workspaces):**
  - Verified `resume` rule-change detection (`seen=15 -> live=16`), `w3-next --mode continuous_work_order` static prefix & delivery brief SHA-256 preservation, W2 `reduce-staging` + compact `--shared-global` (`-69.2%` per-window glossary slice, `-53.3%` shared global projection), and W4 `reduce-staging` fail-closed `STAGING_AUTHORITY_STALE` guard + full 900-finding replay + `BLIND_CONTEXT_CONTAMINATED` guard.
- **Independent 2-Tier Cross-Model Blind QA (`CROSS_MODEL`, read-only Codex CLI sandbox):**
  - **Tier-1 Broad Sweep (`gpt-6.2-sol high`):** 15 findings across NWU/UNTW (`2 P0`, `7 P1`, `6 P2`, `0 NIT`) — **15/15 remediated** symmetrically and regression-tested.
  - **Tier-2 Deep Structural/Logic Audit (`gpt-6.2-astra medium`):** 9 findings across NWU/UNTW (`0 P0`, `6 P1`, `3 P2`, `0 NIT`) — **9/9 remediated** symmetrically and regression-tested.
- **Explicit Disclosed Untested Items:**
  - External third-party GUI translator apps other than `TBL`: `UNTESTED (file-contract verified only)`.
  - Cross-OS CI matrix (`.github/workflows/ci.yml`): runs on GitHub Actions upon release push.
