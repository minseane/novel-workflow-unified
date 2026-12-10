# NWU v1.5.0 Release Acceptance Receipt (`A56` — Authorized Public Release)

- **Release:** `v1.5.0`
- **Status:** `APPROVED_FOR_PUBLIC_RELEASE`
- **Decision Authority:** CEO explicit release authorization (`2026-12-11`)
- **A55 Verdict:** `PASS` *(Full Tier-0 deterministic suite across all 7 test modules with `-W error::DeprecationWarning` + 3-pass Cross-Model Blind QA: Wave 4 `gpt-6.2-sol high` 18/18 fixed + Phase 5 `gpt-6.2-sol high` 13/13 fixed + Final Tier-2 `gpt-6.2-astra medium` all verified P1/P2 remediated & regression-tested)*
- **Decision Date:** `2026-12-11`
- **Post-BUILD QA Report Ref:** `releases/v1.5.0/POST_BUILD_QA_REPORT.md`
- **License:** `AGPL-3.0-only` (with verbatim FSF-aligned `Output Ownership` notice in `NOTICE`, `README.md`, and `START_HERE.md`)

## Verified Release Preconditions
1. Tracked Core manifest synchronized with `shared/system_patches/SYSTEM_VERSIONS.json` (`rules_version: 19`, `0` mismatch) and `releases/v1.5.0/RELEASE_MANIFEST.json` (`0` drift); historical `releases/v1.4.0/` restored byte-exact to published `d8e261e`.
2. Zero third-party runtime dependencies (`pyproject.toml` `dependencies = []`), `0` tracked private novel files (`novels/_template/` only), `0` tracked `user_config/` files, `0` symlinks, `11` exact `.schema.json` schemas, `AGENTS.md <= 24,000 B`, and `0` private leaks verified by `tools/export_public_nwu.py --verify-only`.
3. Bilingual complete User Guide PDFs (`docs/QUICK_START_VI.pdf`, `docs/QUICK_START_EN.pdf`) visually verified page-by-page (4 pages each, zero `/wiki`/`/compare`/`Vela` references, excluded from wheel package-data & `SYSTEM_VERSIONS.json`).
4. Live operational novel data (`Genshin`, `HSR`, `Nguoi_Choi`, `TCLT`) verified `3,021/3,021` SHA-256 byte-exact untouched.
5. Cross-OS GitHub Actions CI matrix (`.github/workflows/ci.yml`: Ubuntu/macOS/Windows × Python `3.11–3.15`) verified GREEN prior to GitHub Release `v1.5.0` publication.
