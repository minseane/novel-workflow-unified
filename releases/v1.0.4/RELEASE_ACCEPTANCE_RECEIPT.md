# NWU v1.0.4 Release Acceptance Receipt (`A56`)

- **Release:** `v1.0.4`
- **Status:** `APPROVED_A56`
- **A55 Verdict:** `PASS`
- **Decision Date:** `2026-12-07`
- **Accepted Core Candidate Commit:** `38ff3a915ced62e6ccbb062b02893dbe03da6c1a`
- **Post-BUILD QA Report Ref:** `releases/v1.0.4/POST_BUILD_QA_REPORT.md`
- **License:** `AGPL-3.0-only` (with FSF-aligned `Output Ownership` notice in `NOTICE`)

## Verified Release Preconditions
1. `90/90` Core files match `shared/system_patches/SYSTEM_VERSIONS.json` (`rules_version = 10`) and `releases/v1.0.4/RELEASE_MANIFEST.json`.
2. Zero third-party runtime dependencies (`pyproject.toml` `dependencies = []`), `0` tracked private novel files (`novels/_template/` only), and `0` tracked `user_config/` files.
3. Full Clean Host-Free Env regression suite passes with `-W error::DeprecationWarning` across Python `3.12–3.15` locally; the 15-job cross-OS CI matrix (`ubuntu-latest`, `macos-latest`, `windows-latest` × Python `3.11–3.15`) is configured in `.github/workflows/ci.yml` and required to pass on GitHub Actions prior to tagging `v1.0.4`.
4. One-way allowlist public export verified idempotent, leak-free, and byte-identical in Core manifest via `tools/export_public_nwu.py`.
