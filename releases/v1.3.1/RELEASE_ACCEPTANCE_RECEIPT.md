# NWU v1.3.1 Release Acceptance Receipt (`A56`)

- **Release:** `v1.3.1`
- **Status:** `PASS_CEO_AUTHORIZED_FOR_RELEASE`
- **Candidate Code Commit:** `2c9bd3cb926beecd3d95ce908ba72fd3d7853460`
- **A55 Verdict:** `PASS` *(Tier-0 deterministic suites with `-W error::DeprecationWarning` + disposable-copy compatibility drills + 2-Tier Cross-Model Blind QA (`gpt-6.2-sol high` 15/15 fixed + `gpt-6.2-astra medium` 0 P0 / 9/9 P1-P2 fixed) all verified in `POST_BUILD_QA_REPORT.md`)*
- **Decision Date:** `2026-12-09`
- **Post-BUILD QA Report Ref:** `releases/v1.3.1/POST_BUILD_QA_REPORT.md`
- **License:** `AGPL-3.0-only` (with verbatim FSF-aligned `Output Ownership` notice in `NOTICE`, `README.md`, and `START_HERE.md`)

## Verified Release Preconditions
1. Tracked Core manifest synchronized with `shared/system_patches/SYSTEM_VERSIONS.json` (`121/121`, `rules_version: 16`, `0` mismatch) and `releases/v1.3.1/RELEASE_MANIFEST.json` (`0` drift).
2. Zero third-party runtime dependencies (`pyproject.toml` `dependencies = []`), `0` tracked private novel files (`novels/_template/` only), `0` tracked `user_config/` files, `0` symlinks, `11` exact `.schema.json` schemas, `AGENTS.md = 23,055 B <= 24,000 B`, and `0` private leaks verified by `tools/export_public_nwu.py --verify-only`.
3. Public export (`tools/export_public_nwu.py` + `--verify-only`) verified `PASS` and idempotent before remote push.
4. External GUI translator apps other than `TBL` remain honestly disclosed as `UNTESTED (file-contract verified only)`.
5. Cross-OS CI matrix (`.github/workflows/ci.yml`) runs on GitHub Actions on push/tag `v1.3.1`.
