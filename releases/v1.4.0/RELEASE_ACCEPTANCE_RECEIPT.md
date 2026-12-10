# NWU v1.4.0 Release Acceptance Receipt (`A56` — Local Candidate)

- **Release:** `v1.4.0`
- **Status:** `PASS_LOCAL_ONLY_STOP_BEFORE_PUSH_TAG_RELEASE`
- **Candidate Code Commit:** `a1f5ab773d519d168b750e42e333f369851c13b9`
- **A55 Verdict:** `PASS` *(Full Tier-0 deterministic suite `127/127 OK` in `137.060s` with `-W error::DeprecationWarning` + disposable-copy legacy compatibility drill + controlled Dual QA & Q3 equivalence pilots + 2-Tier Cross-Model Blind QA (`gpt-6.2-sol high` 15/15 fixed + `gpt-6.2-astra medium` 0 P0 / 6/6 P1-P2 fixed) all verified in `POST_BUILD_QA_REPORT.md`)*
- **Decision Date:** `2026-12-10`
- **Post-BUILD QA Report Ref:** `releases/v1.4.0/POST_BUILD_QA_REPORT.md`
- **License:** `AGPL-3.0-only` (with verbatim FSF-aligned `Output Ownership` notice in `NOTICE`, `README.md`, and `START_HERE.md`)

## Verified Release Preconditions
1. Tracked Core manifest synchronized with `shared/system_patches/SYSTEM_VERSIONS.json` (`122/122`, `rules_version: 17`, `0` mismatch) and `releases/v1.4.0/RELEASE_MANIFEST.json` (`0` drift).
2. Zero third-party runtime dependencies (`pyproject.toml` `dependencies = []`), `0` tracked private novel files (`novels/_template/` only), `0` tracked `user_config/` files, `0` symlinks, `11` exact `.schema.json` schemas, `AGENTS.md = 19,522 B <= 24,000 B`, and `0` private leaks verified by `tools/export_public_nwu.py --verify-only`.
3. Public export (`tools/export_public_nwu.py` + `--verify-only`) verified `PASS` and idempotent (`files=154`, `core=122`, `0` leaks); held strictly local per `LOCAL_ONLY_STOP_BEFORE_PUSH_TAG_RELEASE` (no `git push`, no GitHub tag, no GitHub release publish).
4. External GUI translator apps other than `TBL` remain honestly disclosed as `UNTESTED (file-contract verified only)`.
5. Cross-OS CI matrix (`.github/workflows/ci.yml`) runs on GitHub Actions upon future CEO-authorized push/tag `v1.4.0`.
