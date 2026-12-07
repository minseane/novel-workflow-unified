# Changelog — Novel Workflow Unified (`NWU`)

## Versioning Policy (`Epoch-Locked Pragmatic SemVer`)
NWU follows **Epoch-Locked Pragmatic SemVer (`vX.Y.Z`)** to avoid artificial version inflation:
- **Default (`PATCH`, `Z`: `v1.0.1 -> v1.0.2 -> v1.0.3`):** All backward-compatible upgrades — bugfixes, reliability/security hardening, UX/documentation polish, Python version support, genre presets/mixins, and additive non-breaking CLI helpers.
- **Rare (`MINOR`, `Y`: `v1.1.0`):** Reserved strictly for intentional architectural era/generation shifts.
- **Strict (`MAJOR`, `X`: `v2.0.0`):** Reserved strictly for breaking schema or workspace migrations.

---

## [1.0.4] - 2026-12-07
### Added & Hardened
- **Public Legal & Packaging Alignment (`AGPL-3.0-only`):** Added full FSF `LICENSE`, unified FSF-aligned `Output Ownership` notice (`NOTICE`, `README.md`, `START_HERE.md`), `THIRD_PARTY_NOTICES.json`, `THIRD_PARTY_LICENSES.md`, `CONTRIBUTING.md`, PEP 517 `pyproject.toml` metadata (`license = "AGPL-3.0-only"`, `dependencies = []`), and 3-OS × Python `3.11–3.15` GitHub Actions CI (`.github/workflows/ci.yml`).
- **3-Layer Interrupted-Dispatch Reconciliation (`RESUME FIRST — RE-DISPATCH LAST`):** Anchored `(1) Native runtime sessions -> (2) Read-only subagent transcripts -> (3) Disk state & receipts` across `AGENTS.md`, `.agents/rules/nwu-safety-invariants.md`, `workflow/WORK_ORDER_TEMPLATE.md`, `TASK_RESULT.schema.json` (optional `session_handle`, `covered_scope`), `W2`/`W4` stages, subagent briefs, and `batch.py resume` (live-SHA `PASS`-only `ledger_coverage_by_review_mode`, per-`finding_id` open/closed tracking, and read-only `staging/` parseability inventory).
- **Cross-OS & Core Hardening:** Guarded Windows `wintypes` import inside `if os.name == "nt":`, added macOS `ps -p <pid> -o lstart=` liveness fallback, true zero-write `probe-source` & `init-novel --check-only` with before/after swap-journal check, case-insensitive `SOURCE/original|witnesses` write block, uninitialized-novel `convert-source` guard, first-`<mc:Choice>` DOCX extraction (inline & textbox), `apply-reader` `active_chapters` guard, `radar sweep-family` missing-chapter guard, atomic `os.link` `--out-zip` non-overwrite & rollback hardening in `verify-w2-delivery`, and one-way stdlib public exporter (`tools/export_public_nwu.py`).

---

## [1.0.3] - 2026-12-07
### Added & Hardened
- **`W6` Controlled Self-Pruning (`workflow/stages/W6_LEARNING.md`, `.agents/skills/nwu-lesson-repair/SKILL.md`):** Added periodic `KEEP | MERGE | REPLACE | RETIRE` rule hygiene to prevent subagent context bloat in long-running `DOMAIN_ERRORS_AND_LORE.md` and `CANON_STYLE.md`, preserving the **No-Loss Invariant** (explicit successor mapping or `RETIRED` rationale) while hard-forbidding auto-deletion or weakening of `ceo_lock`, `NEGATIVE_KEEP.jsonl`, or `POSTED` guards without CEO `grilling`.
- **`PENDING`-Safe `> 100` Rollover in `guarded_patch.py compact-history`:** Added WAL-atomic rollover when `ISSUES_AND_LESSONS.csv` exceeds `100` data rows (quiescent novels only -> `history/ISSUES_AND_LESSONS_ARCHIVE.csv`, pinning 100% of `OPEN`/`IN_PROGRESS`/`DEFERRED`/`ERRATA` and archiving only oldest terminal `CLOSED` rows with `rule_or_guard_ref`, rejecting destructive rollback via `ROLLOVER_NOT_ROLLBACKABLE`) and when `WORKFLOW_FEEDBACK_QUEUE.jsonl` exceeds `100` logical items (novel queue when quiescent + closed batch queues -> `history/WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl`, pinning 100% of `PENDING`/`DEFERRED` items and multi-stage shared ack chains, archiving only oldest `DONE`/`NO_PROMOTION` items, and failing closed untouched on corrupt JSONL).
- **Empirical CJK Punctuation & Empty-Parens Radar (`workflow/helpers/radar.py`):** Added `fullwidth_cjk_punct` (`？`/`！`) and `empty_parens_artifact` (`()`/`（）`) to Layer-1 `broken_placeholder` checks (validated across `>= 2` real 120-chapter batches with `0` false positives on `360` cleaned chapters; respects `NEGATIVE_KEEP.jsonl` and intentionally leaves `【】「」『』……` untouched).

---

## [1.0.2] - 2026-12-06
### Added
- **`/new` Step 0 Triage & `EXISTING_NOVEL_DISPATCH`:** Added deterministic `batch.py init-novel` (`--check-only`, `--primary-genre`, `--secondary-mixin`, `--register-local`) and Step 0 triage rules (`Q&A` | `BARE_/NEW_STOP` | `NEW_NOVEL` | `EXISTING_NOVEL_DISPATCH`) that refuse to overwrite existing novel workspaces and route operators directly to next batch, incremental source (`> max_posted_chapter`), or `W5` maintenance.
- **Hybrid Genre Mixins (`1 Primary + <= 2 Secondary Mixins`):** Added backward-compatible optional `primary_genre` and `secondary_mixins[]` (`<= 2`, unique, distinct from `primary_genre`) to `NOVEL_PROFILE.schema.json`, `validate_schemas.py`, `SCHEMA_CONSUMER_MATRIX.md`, `presets/README.md`, and `W2` empirical projection rules (`0`-hit mixin rules never bloat `STYLE.yaml`), plus 2 starter presets (`mystery_forensic_crime.md`, `historical_scitech.md`).
- **3-Tier Post-Export Maintenance (`W5`/`W6`) & Level-3 Frozen Export Guard:** Standardized **Level 1 (`Micro-Fix`)**, **Level 2 (`Batch Patch`)**, and **Level 3 (`Canon/Arc Revision`)** with `export.py freeze-exports`, `--maintenance-tier {micro_fix,batch_patch,canon_revision}`, fail-closed `FROZEN_EXPORT_IMMUTABLE` protection on frozen prior export folders/ZIPs, and preservation inside `guarded_patch.py compact-history --prune-old-exports`.
- **Lean Orchestration & Capability Borrowing Refinements:** Clarified `Adaptive Multi-Wave Scaling` + `Semantic Dependency Barrier` for complex `W1`/`W2` novels, explicit `Task-Scoped Capability Borrowing` (`0` lock-in) in `capabilities/SKILL_ROUTER.md`, `nlm` `source_sha256` idempotency, and root `pyproject.toml` + `CHANGELOG.md`.

### Improved
- **GitHub Hero Storefront & Light/Dark Pure-XML SVG (`assets/nwu-workflow-hero.svg`):** Replaced the plain ASCII workflow block in [README.md](README.md) with a hand-crafted pure-XML `.svg` (`viewBox="0 0 920 532"`, semantic stage colors, native Light/Dark `@media (prefers-color-scheme: dark)` support, zero bitmaps or external URLs), added fast + full verification commands, and codified the GitHub Storefront & Pure-SVG Diagram Rule in [AGENTS.md](AGENTS.md).
- **Stdlib EPUB Input & Output Polish (`0` external deps):** `batch.py convert-source` now preserves source EPUB `<hr>` scene breaks as `***`, and `export.py w5-export` generates reader-friendly EPUB 3 (`OEBPS/style.css` dark-mode-safe typography, `<hr class="scene-break" />`, live UTC `dcterms:modified`, and `OEBPS/toc.ncx` compatibility fallback) while keeping plain UTF-8 `SOURCE_CLEAN.txt` clean for external `TBL` translation.

---

## [1.0.1] - 2026-12-05
### Added & Hardened
- Windows bounded `4 x 25 ms` retry for transient `WinError 5`/`32` locks in `atomic_replace` (`_common.py`, `integrity.py` standalone emergency recovery, `export.py`), with fail-fast on permanent permission/read-only errors.
- Full verification across **Python `3.11–3.15`** (`3.13.14`, `3.14.10`, `3.15.2` Clean Host-Free Env, `0` deprecation warnings) and Tier-3 staging suite timeout raised to `360s`.
- Added [UPGRADE.md](UPGRADE.md) covering zero-data-loss `git pull --ff-only` and `.zip` sibling-folder upgrades with SHA-256 verification, plus first-read UX polish on [README.md](README.md) and [START_HERE.md](START_HERE.md).
- Added `Single-Agent First`, `Executor Micro-Brief Diet`, `Interrupted-Dispatch Reconciliation`, `Ambiguity Gate`, `user_config/REJECTED_CORE_PROPOSALS.jsonl` anti-repeat ledger, `slice-window`/`mark-reviewed` `authority_version` pinning, and deterministic `check-a51` W4 feedback queue enforcement (`0 PENDING`).

---

## [1.0.0] - 2026-12-02
### Added
- Initial standalone `NWU` release: 5-stage (`W1, W2, W4, W5, W6`) Chinese-to-Vietnamese novel translation QA workflow, 5 stdlib Python safety helpers (`batch`, `integrity`, `guarded_patch`, `export`, `radar`), 3-tier concurrency/atomic WAL guarantees, `POSTED` byte SHA-256 locking, PC-first loose delivery/export (`--out-zip` optional), multi-format input/output, `user_config/` isolation, and `presets/genres/`.
