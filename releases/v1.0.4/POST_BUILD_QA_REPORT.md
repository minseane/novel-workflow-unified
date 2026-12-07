# Post-BUILD QA Report (`v1.0.4` Cross-OS Hardening, Resume-First Reconciliation, AGPL-3.0-only & 1-Way Public Export)

- **Accepted Core Candidate Commit:** `38ff3a915ced62e6ccbb062b02893dbe03da6c1a`
- **Versioning Policy:** **Epoch-Locked Pragmatic SemVer** (`v1.0.3 -> v1.0.4`, backward-compatible `PATCH` release)
- **Tracked Core Manifest:** `90/90` files in `shared/system_patches/SYSTEM_VERSIONS.json` (`rules_version = 10`, `updated_at = 2026-12-07`)
- **Zero-Touch Boundaries Preserved:** `0` external Python runtime dependencies (`pyproject.toml` `dependencies = []`), `0` private novel data in tracked files, `0` tracked `user_config/` files, prior local release manifests preserved intact.

## 1. Delivered Scope (`v1.0.4`)
1. **Legal, Licensing & Public Storefront (`AGPL-3.0-only`):** Added full GNU Affero General Public License v3.0 (`LICENSE`), FSF-aligned `Output Ownership` notice (`NOTICE`, `README.md`, `START_HERE.md`), `THIRD_PARTY_NOTICES.json`, `THIRD_PARTY_LICENSES.md`, `CONTRIBUTING.md`, PEP 517 `pyproject.toml` metadata, welcoming human-first `README.md`, and 3-OS × Python `3.11–3.15` GitHub Actions CI (`.github/workflows/ci.yml`).
2. **3-Layer Interrupted-Dispatch Reconciliation (`RESUME FIRST — RE-DISPATCH LAST`):** Anchored `(1) Native runtime sessions -> (2) Read-only subagent transcripts -> (3) Disk state & receipts` in `AGENTS.md`, `.agents/rules/nwu-safety-invariants.md`, `workflow/WORK_ORDER_TEMPLATE.md`, `TASK_RESULT.schema.json` (backward-compatible `session_handle`, `covered_scope`), `W2`/`W4` stage contracts, subagent briefs, and `batch.py resume` (live-SHA `PASS`-only `ledger_coverage_by_review_mode`, per-`finding_id` open/closed tracking, and read-only `staging/` parseability inventory).
3. **Cross-OS & Core Hardening:** Guarded Windows `wintypes` import inside `if os.name == "nt":`, added macOS `ps -p <pid> -o lstart=` liveness fallback, true zero-write `probe-source` & `init-novel --check-only` with before/after swap-journal check, case-insensitive `SOURCE/original|witnesses` write protection, uninitialized-novel `convert-source` guard, first-`<mc:Choice>` DOCX extraction (inline & textbox), `apply-reader` `active_chapters` guard, `radar sweep-family` missing-chapter guard, atomic `os.link` `--out-zip` non-overwrite & rollback hardening in `verify-w2-delivery`, and lightweight allowlist 1-way Public Exporter (`tools/export_public_nwu.py`).

## 2. Independent Verification Summary
1. **Independent Cross-Model Read-Only Audits:** Completed multi-round read-only blind audits covering public readiness, cross-OS safety, core edge cases, interrupted-dispatch reconciliation, and final diff confirmation; `100%` of substantiated findings remediated and locked with automated regression tests.
2. **Clean Host-Free Env Multi-Python Verification (`-W error::DeprecationWarning`):** Verified full unit and end-to-end suite (`0` deprecation warnings, `0` private leaks) across Python `3.12.16`, `3.13.14`, `3.14.10`, and `3.15.2`, plus live IDE discovery smoke (`2/2` rules, `5/5` `nwu-*` skills) and 3-OS × Python `3.11–3.15` GitHub Actions CI gating prior to release tagging.

## 3. Final Verdict
- **Release Gates:** `g5b_tbl_fixture = PASS`, `g5c_helpers_windows = PASS`, `g5d_product_root_e2e = PASS`, `a55_blind_context_qa = PASS`.
