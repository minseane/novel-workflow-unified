---
name: nwu-file-integrity
description: "Executes NWU JOB4_FILE_OPS deterministic file operations across Stages W1-W6, including Tier-1 ACTIVE_BATCHES.json range and canonical path locking, W2 3-file folder/ZIP verification (integrity.py verify-w2-delivery / verify-w2-zip), zero-ceremony RAW0 Vietnamese/(Vietnamese) intake binding (intake-raw0), guarded atomic Reader patching (guarded_patch.py apply-reader) with msvcrt lock hygiene, write-ahead intent, coord_mode, and NEGATIVE_KEEP/ceo_lock/POSTED guards, mark-posted locking, W5 loose 2-TXT / optional ZIP export (export.py w5-export / w5-zip) with POSTED byte parity, Tier-2 7-file commit-deltas and delta_id rollback, diff-master selective stale invalidation, and Gate A51 (check-a51). Never makes semantic, literary, or terminology judgments (use nwu-terminology or nwu-reader-qa) and never performs root-cause diagnosis or rule authoring (use nwu-lesson-repair)."
---

# NWU File Integrity & Guarded Patching (`W1–W6` / `JOB4_FILE_OPS`)

Enforce deterministic locking, atomic writes, checksum verification, and code-gated transitions across all NWU stages using Python 3 stdlib helpers (`workflow/helpers/*.py`).

## Non-Overlap & Authority Boundaries
- **Owns (`JOB4_FILE_OPS`):** Paths, `ACTIVE_BATCHES.json`, lock hygiene, write-ahead intents, `RAW0` intake binding, `guarded_patch.py`, SHA-256 verification, ZIP packaging/export, `diff-master`, `check-a51`, and `delta_id` rollback.
- **Hard Prohibitions:**
  - Never make semantic, literary, or terminology judgments.
  - Never pass chapter text via CLI arguments (pass all payloads via UTF-8 files).
  - Never auto-set `GUI_IMPORTED = true`; never bypass exit codes `3/4/5/6`.
- **Delegates to siblings:**
  - Source edition/witness decisions -> `nwu-source`
  - Term/style authoring -> `nwu-terminology`
  - Prose QA & adjudication -> `nwu-reader-qa`
  - Root-cause repair & Tier-3 Core patch authoring -> `nwu-lesson-repair`
- **Companion global skill:** `verification-before-completion` (plus `grilling` whenever exit `4`/`5` surfaces a conflict or `--ceo-override-posted` is requested).

## Core Deterministic Operations by Stage

### 1. Tier-1 Batch Locking, Resume & Stale Detection (`W1–W6`)
- **Open batch (`batch.py start`):** Runs under the shared novel commit lock (recovering pending intents first), enforces Bridge Guard atomically (`--bridge-receipt`), rejects inclusive range overlaps for `(novel_id, edition_id)` in `ACTIVE_BATCHES.json` AND any already-existing `batches/<batch_id>/` directory on disk (active or closed), assigns `slot_generation` + `session_id`, tracks `reserved_range` / `active_chapters` / `releasable_chapters` / `last_diffed_authority_version`, and captures `deliveries/authority_snapshot_at_start.json` across all 7 Tier-2 files.
- **Crash-safe resume (`batch.py resume --session <id> [--from-session <prior_id>]`):** Verifies `session_id` ownership (rotating cleanly via `--from-session` for wave resets or `--ceo-force-session-takeover`), completes/rolls back pending multi-target write-ahead intents across `novels/<id>/history/` and `batches/*/history/`, truncates partial trailing crash lines in `QA_LEDGER.jsonl`, checks `seen_system_rules_version`, lists non-`verified`/`stale` chapters in `active_chapters`.
- **Selective stale invalidation & review state (`batch.py diff-master`, `mark-reviewed`, `mark-hold`):** `diff-master` inspects ONLY Tier-2 deltas since each chapter's `reviewed_authority_version`, flips ONLY affected `releasable_chapters` to `stale`, advances `reviewed_authority_version` on proven-unaffected non-`stale` chapters, and records `last_diffed_authority_version`. `mark-reviewed --chapters <expr> --input-sha <hex> [--authority-version <int>]` clears `stale` and pins `reviewed_authority_version` (default: live `authority_version`) under novel lock; `mark-hold --chapters <expr> --ceo-hold-receipt <file>` locks chapter `HOLD` and removes it from `releasable_chapters`.
- **Close batch (`batch.py close --session <id>`):** If `--slot-generation` is given, verifies `slot_generation` ownership first (exit `5` on mismatch); then verifies `session_id` ownership (or `--ceo-force-session-takeover <file>` receipt to override `session_id`, even on `--force-abandon`) and releases slot in `ACTIVE_BATCHES.json` (requires `A51` verified unless `--force-abandon`).

### 2. W2 3-File Delivery Verification & W4 Zero-Ceremony `RAW0` Intake
```powershell
python workflow/helpers/integrity.py verify-w2-delivery --novel <id> --batch <id> --out-dir <dir> --delivery-receipt <json> --w2-decisions <json> [--out-zip <zip>] --json
python workflow/helpers/integrity.py intake-raw0 --novel <id> --batch <id> --raw0 <file> --delivery-id <id> --json
```
- **`verify-w2-delivery` *(backward-compatible: `verify-w2-zip`)* (exit `3`):** Checks single-key `STYLE.yaml` (`translation`, 0 level-2 keys, zero banned tokens), `BATCH_GLOSSARY.json` schema + `ceo_lock` + zero banned workflow/SHA metadata, `lineage_proven == true` + `master_sha256` inside **`--delivery-receipt`**, and set completeness against `--w2-decisions` (every Branch B/C term in 4-field `w4_watchlist[]`, zero Branch C short forms in `BATCH_GLOSSARY.json`). Writes the 3 unwrapped delivery files directly into `--out-dir` (`deliveries/<delivery_id>/`) with readback byte SHA-256 verification against pinned files & `--delivery-receipt` (plus optional CRC-verified `--out-zip` when passed).
- **`intake-raw0` (exit `3`/`5`/`6`):** Under the shared novel commit lock with multi-target write-ahead intent (`RAW0.txt` + `Reader_CURRENT.txt` + `BATCH_STATE.json`): resolves `--delivery-id` against a verified PASS W2 delivery receipt for exact `(novel_id, edition_id, batch_id)`. Runs Vietnamese content detection (Chinese `SOURCE` content overrides filename suffix — rejects Chinese files even if named `*(Vietnamese)`), validates UTF-8 (`exit 6`) + chapter parity against `active_chapters`, supports idempotent retry (`NOOP` exit `0` only if both `raw0_sha` and `delivery_id` match; else exit `5`), and binds `raw0_sha` + `delivery_id`.

### 3. Guarded Atomic Reader Patching (`apply-reader`)
```powershell
python workflow/helpers/guarded_patch.py apply-reader --novel <id> --batch <id> --patch-file <json> [--ceo-override-posted] --json
```
- Acquires shared novel commit lock (`msvcrt` non-blocking, bounded retries; recovers pending intents first) and **ALWAYS releases lock before returning `4` (`LOCK_BUSY`) or `5` (`CONFLICT`)** for `grilling`.
- Enforces path containment (`realpath()`, exit `5`), `expected_before_sha`, `coord_mode` (`absolute_line` / `nonempty_index` / `anchor_quote`), exact `expected_before` text, `NEGATIVE_KEEP.jsonl`, `ceo_lock`, and live `POSTED` protection for `(edition_id, canonical_chapter)`.
- Writes durable multi-target **write-ahead intent** (`operation_id`, `delta_id`, `targets[]`) to `batches/<id>/history/` **before** first `os.replace()`.
- Swaps via same-volume temp + flush + fsync + `os.replace()`, verifies readback SHA (exit `6` on mismatch), updates `BATCH_STATE.json`, and emits `BEFORE/AFTER` receipt JSON.

### 4. Tier-2 7-File `commit-deltas` & `delta_id` Rollback
```powershell
python workflow/helpers/guarded_patch.py commit-deltas --novel <id> --batch <id> --deltas <staging/novel_deltas.jsonl> [--ceo-override-posted] --json
python workflow/helpers/guarded_patch.py rollback --novel <id> [--batch <id>] --delta-id <id> [--ceo-override-posted] --json
```
- **7-File Merge:** 4 structured files (`MASTER_GLOSSARY.json`, `NEGATIVE_KEEP.jsonl`, `ISSUES_AND_LESSONS.csv`, `CHAPTER_MAP.csv` keyed by composite `(edition_id, canonical_chapter)` guarding `posted`, `posted_reader_relpath`, and `chapter_byte_sha256`) use exact merge keys + global alias collision checks; `CANON_STYLE.md` and `DOMAIN_ERRORS_AND_LORE.md` use strict `base_sha256` or unique `(section_id, rule_id)` append — **never** free-prose auto-merge; `NOVEL_PROFILE.json` uses strict `base_sha256` or explicit JSON key-path merge.
- **`delta_id` Rollback:** Checks live `POSTED` status for `(edition_id, canonical_chapter)` (exit `5` unless `--ceo-override-posted`), reverts target key/hunk while **preserving unrelated intervening commits**, and rejects exit `5` if an intervening commit modified the same key/span.

### 5. Gate `A51`, `POSTED` Marking & W5 Loose 2-File Export (Optional ZIP)
```powershell
python workflow/helpers/integrity.py check-a51 --novel <id> --batch <id> --json
python workflow/helpers/export.py w5-export --novel <id> --batch <id> --hako-range <expr> --out-dir <dir> [--out-zip <zip>] [--ceo-override-posted] [--ceo-republish-receipt <file>] --json
python workflow/helpers/batch.py mark-posted --novel <id> --batch <id> --range <expr> --reader <file> [--ceo-republish-receipt <file>] --json
```
- **`check-a51` (exit `3`):** Under novel lock, verifies across `active_chapters`: 100% `radar_done` + `semantic_reviewed` (or chapter marked `hold` via `batch.py mark-hold --ceo-hold-receipt` binding any unresolved `Blocking` IDs, excluded from `releasable_chapters`), 0 `stale` chapters in `releasable_chapters` + `last_diffed_authority_version == live_authority_version` + up-to-date `reviewed_authority_version` on `releasable_chapters`, 0 open warnings on `releasable_chapters`, `review_mode == "INDEPENDENT"` **AND `verdict == "PASS"`** bound to current candidate (`finding_id`, `review_package_sha256`, `input_sha256`, `reader_readback_sha`) on every `Blocking` finding in `releasable_chapters`, `readback_sha` on all patches, `W1–W4` root-cause summary, and **zero unresolved `PENDING` `target_stage: "W4"` items** across both `batches/<batch_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` and `novels/<novel_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl`.
- **`export.py w5-export` *(backward-compatible: `w5-zip`)* & `batch.py mark-posted`:** Serialize on the **shared novel commit lock** using the shared canonical chapter-slice byte boundary keyed by `(edition_id, canonical_chapter)`. `mark-posted` requires `--reader` inside the target batch directory and wraps `CHAPTER_MAP.csv` + `BATCH_STATE.json` in a multi-target write-ahead intent (`NOOP` on identical SHA; exit `5` on differing SHA unless `--ceo-republish-receipt`). `w5-export` enforces W5 entry (`verified` + `check-a51` PASS), validates `Hako` against `releasable_chapters` (blocks `HOLD`/excluded chapters with exit `3`), proves 100% `POSTED` `chapter_byte_sha256` parity in `FULL Reader` (requiring **BOTH** explicit `--ceo-override-posted` **AND** a scoped `--ceo-republish-receipt` to allow `FULL Reader` drift for receipted chapters), blocks `POSTED` chapters in `Hako` unless explicit `--ceo-override-posted` is passed, applies `author_note_policy`, and writes **2 loose files** (`FULL Reader` + configured publish format: `hako_txt`, `plain_txt`, `markdown`, or `epub`) directly inside `batches/<id>/exports/<export_id>/` with readback SHA-256 verification (plus optional CRC-verified `--out-zip` when passed).

## Detailed Reference
For exit-code handling tables, write-ahead intent schemas, Tier-2 7-file merge rules, `delta_id` rollback matrices, and `POSTED` byte-parity verification procedures, read [patch-regression.md](./references/patch-regression.md).
