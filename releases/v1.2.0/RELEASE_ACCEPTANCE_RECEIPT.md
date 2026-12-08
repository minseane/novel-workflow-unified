# NWU v1.2.0 Release Acceptance Receipt (`A56`)

- **Release:** `v1.2.0`
- **Status:** `READY_FOR_CEO_SIGN_OFF` (`APPROVED_A56` candidate — awaiting operator sign-off before commit/sync/push/tag)
- **A55 Verdict:** `PASS`
- **Decision Date:** `2026-12-08`
- **Post-BUILD QA Report Ref:** `releases/v1.2.0/POST_BUILD_QA_REPORT.md`
- **License:** `AGPL-3.0-only` (with verbatim FSF-aligned `Output Ownership` notice in `NOTICE`, `README.md`, and `START_HERE.md`)

## Verified Release Preconditions
1. `107/107` Tracked Core files match `shared/system_patches/SYSTEM_VERSIONS.json` (`rules_version = 13`) and `releases/v1.2.0/RELEASE_MANIFEST.json`.
2. Zero third-party runtime dependencies (`pyproject.toml` `dependencies = []`), `0` tracked private novel files (`novels/_template/` only), `0` tracked `user_config/` files, `0` symlinks, `11` exact `.schema.json` schemas, and `AGENTS.md <= 23,000 B` (`21,535 B`).
3. Completed isolated Core-only Blind QA (`codex.cmd` `gpt-6.2-sol`, read-only sandbox, `Strict Data-Egress Gate`, 3 adversarial passes), remediated 100% of confirmed P0/P1 findings inside `TestV120G08AndG12`, verified `88/88 OK` (`1024.936s`, `-W error::DeprecationWarning`) + post-3-guard scoped Adaptive verification (`30/30 OK` in `45.046s`, `TestProductRootIDEDiscoveryAndParity`, `TestFullSyntheticE2EW1ToW6AndDiskResume`, `test_live_workspace_and_system_versions_valid`) and `tools/export_public_nwu.py` (`PASS`, `active_version: v1.2.0`, `138` exported files, `107/107` Core, `0` leaks/errors) on finalized `SYSTEM_VERSIONS.json` + `RELEASE_MANIFEST.json`.
4. Cross-OS CI matrix (`.github/workflows/ci.yml`) remains required on GitHub Actions prior to tagging `v1.2.0`.
