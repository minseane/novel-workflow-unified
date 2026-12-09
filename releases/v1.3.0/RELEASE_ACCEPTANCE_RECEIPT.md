# NWU v1.3.0 Release Acceptance Receipt (`A56`)

- **Release:** `v1.3.0`
- **Status:** `PASS_LOCAL_AWAITING_CEO_RELEASE_APPROVAL` *(LOCAL ONLY — stopped strictly before `git push` / `git tag` / GitHub Release)*
- **Candidate Code Commit:** `e24523ba8b25a21c47ef0ae21ddfac50122a0f65`
- **A55 Verdict:** `PASS` *(BUILD 1 inherited + BUILD 2 Tier-0 5-Python matrix + Cross-Model Tier-1 & Tier-2 Blind QA all remediated and verified in `POST_BUILD_QA_REPORT.md`)*
- **Decision Date:** `2026-12-09`
- **Post-BUILD QA Report Ref:** `releases/v1.3.0/POST_BUILD_QA_REPORT.md`
- **License:** `AGPL-3.0-only` (with verbatim FSF-aligned `Output Ownership` notice in `NOTICE`, `README.md`, and `START_HERE.md`)

## Verified Release Preconditions
1. Tracked Core manifest synchronized with `shared/system_patches/SYSTEM_VERSIONS.json` (`120/120`, `0` mismatch) and `releases/v1.3.0/RELEASE_MANIFEST.json` (`0` drift).
2. Zero third-party runtime dependencies (`pyproject.toml` `dependencies = []`), `0` tracked private novel files (`novels/_template/` only), `0` tracked `user_config/` files, `0` symlinks, `11` exact `.schema.json` schemas, `AGENTS.md <= 24,000 B`, `0` private leaks across `173` tracked files, and `docs/QUICK_START_VI.pdf` kept cleanly outside tracked manifest and wheel package-data.
3. Public export (`tools/export_public_nwu.py` + `--verify-only`) verified `PASS` and idempotent (`152` exported files, `120` Core tracked, `0` errors).
4. External GUI translator apps other than `TBL` are honestly disclosed as `UNTESTED (file-contract verified only)`.
5. Cross-OS CI matrix (`.github/workflows/ci.yml`) remains required on GitHub Actions prior to tagging `v1.3.0`.
