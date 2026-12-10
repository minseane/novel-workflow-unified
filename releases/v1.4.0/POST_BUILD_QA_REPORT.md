# Post-BUILD QA Report (`v1.4.0` — A51 Dual-QA Hardening, O(1) Continuity Digest, Scene-Scoped Authority, G09 Comms & Read-Only `diagnose`)

- **Versioning Policy:** **Epoch-Locked Pragmatic SemVer** (`v1.3.1 -> v1.4.0`, backward-compatible `MINOR` release; `rules_version: 17`)
- **Status:** `PASS_LOCAL_ONLY_STOP_BEFORE_PUSH_TAG_RELEASE` *(verified locally; awaiting CEO authorization before any public export, tag, or remote GitHub push)*
- **Candidate Code Commit:** `a1f5ab773d519d168b750e42e333f369851c13b9`
- **Zero-Touch Boundaries Preserved:** `0` external Python runtime dependencies (`pyproject.toml` `dependencies = []`), `0` tracked private novel files (`novels/_template/` only), `0` tracked `user_config/` files, `0` symlinks, `11` exact JSON Schemas preserved in count, `AGENTS.md = 19,522 B <= 24,000 B` (`4,478 B` headroom), and `docs/QUICK_START_VI.pdf` (`161,456 B`, SHA-256 `17511e0e12ac19929f2e2a13785500022188e22b9f11157b2c35a6b632ec76bc`) kept outside tracked Core manifest and wheel package-data.

## 1. Delivered Scope (`v1.4.0` — `WP-NWU1..4`)
1. **`WP-NWU1` — Hardening (`F01`/`S2`, `S3`, `S5`, `S7`):**
   - `workflow/schemas/QA_LEDGER.schema.json` & `workflow/helpers/_common.py` (`check_a51_gate`): closed order-dependent `F01` per-session (two-pass `blocking_level` upgrade capture + independent tracking of `INDEPENDENT` vs `REDTEAM_CHALLENGE` per `session_id`), enforced CEO-approved `Q1` `adjudication_receipt` with live-SHA `INDEPENDENT PASS` anti-waiver, prevented `REDTEAM_CHALLENGE` closing substitution, enforced fail-closed `review_pkg_manifest.json` `expected_reviewers`/`dual_review_scope` with evidence-bound `session_id` credit for `expected_reviewers >= 2`, and hardened delivery receipt `master_sha256` / `source_clean_sha` parity.
   - `workflow/helpers/guarded_patch.py`: added opt-in `allow_paragraph_split: true` (`S5`) with chapter/heading-set lock, EOF trailing-newline rejection, `line_count_changed`, accurate cross-chapter `absolute_line` & chapter-local `nonempty_index` `reindexed_negative_keep_warnings`, line-shift-aware `_chapter_unchanged_since_reader_sha`, and unconditional line-preserving delta-chain verification on intervening `_rollback_reader_delta`.
   - `workflow/helpers/integrity.py` & `workflow/stages/W6_LEARNING.md`: expanded `_run_staging_test_suite` non-doc verification to all 5 test modules (`900s` timeout) with per-module missing/0-test fail-closed guards, added behavioral `.md` parity verification (`test_authority_schemas.py` + `test_build2_parity.py`, `180s`, covering `AGENTS.md`, `workflow/COMMUNICATION_PROTOCOL.md`, rules/skills/stages/subagents), and added `docs/` to `_copy_core_to_staging`.
2. **`WP-NWU2` — Scale & Context Efficiency (`S1`, `S4`, `S8`):**
   - `S1`: Replaced quadratic `provisional_newterms_pins` array growth with O(1) `provisional_newterms_digest_sha256`, `provisional_newterms_pinned_up_to`, `provisional_newterms_count`, `null` absence proof, and O(N) incremental prefix digest verification in `merge-w3-direct`, keeping 100% backward compatibility with legacy `provisional_newterms_pins` batches; added compact default `--check-only` output + `--verbose` flag in `validate-w3-chunk`.
   - `S4`: Added `--authority-scope scene|chapter` (default `scene`) to `batch.py build-review-pkg`, using paragraph-index + cumulative character-position ratio mapping with automatic fail-safe fallback to `chapter` (missing slices / out-of-range lines / diverged paragraph counts) and full-chapter `SOURCE_CLEAN` retention for `ceo_lock` terms.
   - `S8`: Added `recurring_or_conflicting_newterms` output to `merge-w3-direct` and documented flexible Warm-Cache Multi-Window W2 reuse in `W2_TERMINOLOGY.md` and `w2-glossary-miner.md`.
3. **`WP-NWU3` — Dual QA Adaptive Topology & Empirical Pilot:**
   - Added `--review-topology auto|single|serial|disjoint|redteam` and `--expected-reviewers 1|2` (rejecting contradictory `--review-topology redteam --expected-reviewers 1`) to `batch.py build-review-pkg`; updated `W4_READER_QA.md`, `independent-qa-reviewer.md`, and `W6_LEARNING.md`.
   - Controlled offline synthetic gold-set A/B pilot (`2_PRIMARY_PLUS_REDTEAM`): `S4` cut `shared_authority_compact.json` by `-62.4%` (`10,923 B -> 4,103 B`, `24 -> 8` terms, `100%` recall); Phase 2b Red-Team caught `2/2` injected `QA 1` errors (missed omission + false positive) with `0` false positives.
4. **`WP-NWU4` — `S6` No-Loss `AGENTS.md` Pruning, `G09` Comms, Read-Only `diagnose`, `Q3` Test Speedup & Docs Sync:**
   - Pruned `AGENTS.md` No-Loss from `23,055 B` to `19,522 B` (`4,478 B` under cap); created `workflow/COMMUNICATION_PROTOCOL.md` (`G09`, `/level`, 5-Class Incident Recovery + Class 0 Pre-Helper Bootstrap Fallback).
   - Added read-only `python -B nwu.py diagnose [--novel <id>] [--json]` (zero writes, zero locks, WAL `intent_*.json` detection, strict `ACTIVE_BATCHES.json` schema check).
   - Updated `docs/QUICK_START_VI.pdf`, `START_HERE.md`, `UPGRADE.md`, `README.md`, `CHANGELOG.md`, `CLI_INTERFACE.md`, `SCHEMA_CONSUMER_MATRIX.md`, `pyproject.toml` (`1.4.0`), and `WORKSPACE.json` (`v1.4.0`).
   - `Q3` Equivalence Pilot: `13` representative helper tests + `8` cross-helper CLI pairs verified `100%` equivalent with `4.96x` speedup (`69.181s` subprocess vs `13.958s` in-process), plus `test_q3_real_subprocess_cli_smoke_all_5_helpers` preserving cold-subprocess verification and shared-dependency byte-parity fallback.

## 2. Verification & Independent 2-Tier Cross-Model Blind QA Summary
- **Tier-0 Deterministic Tests (clean stdlib-only env with `-W error::DeprecationWarning`):**
  - Full `unittest discover -s workflow/tests -v`: **`127/127 OK` in `137.060s`** (`0` failures, `0` errors, `0` skips, `0` deprecation warnings; down from `500–768s` prior to `Q3`).
  - `python -B nwu.py diagnose --json`: `status=OK`, `read_only=true`, `nwu_version=1.4.0`, `issues=[]`.
  - **Manifest & Public Export Idempotency:** `shared/system_patches/SYSTEM_VERSIONS.json` `122/122` tracked Core files (`0` mismatch); `tools/export_public_nwu.py` + `--verify-only` verified `PASS` (`files=154`, `core=122`, `0` private leaks).
- **Disposable-Copy Real-Batch Compatibility Drill (zero writes to live workspaces):**
  - Verified legacy `provisional_newterms_pins` compatibility (`120/120` chunks, `0` stale), `check-a51 PASS` (`240` releasable chapters), `w5-export OK`, `resume OK`, `diagnose OK`, and bit-for-bit preservation of all live novel files (`added=0, removed=0, changed=0`).
- **Independent 2-Tier Cross-Model Blind QA (`CROSS_MODEL`, read-only Codex CLI sandbox):**
  - **Tier-1 Broad Sweep (`gpt-6.2-sol high`):** `15` findings (`0 P0`, `9 P1`, `6 P2`) — **15/15 remediated** and regression-tested (`TestNWUv140Tier1BlindQARegressions`).
  - **Tier-2 Deep Structural/Logic Audit (`gpt-6.2-astra medium`):** `6` findings (`0 P0`, `4 P1`, `2 P2`) — **6/6 remediated** and regression-tested (`test_tier2_astra_v140_regressions`).
- **Explicit Disclosed Untested Items:**
  - External third-party GUI translator apps other than `TBL`: `UNTESTED (file-contract verified only)`.
  - Cross-OS CI matrix (`.github/workflows/ci.yml`): runs on GitHub Actions upon future authorized push/tag.
