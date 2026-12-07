# Patch Safety, Locking & Regression Reference (`nwu-file-integrity`)

Detailed operational contracts, exit-code actions, merge semantics, and recovery protocols for NWU `JOB4_FILE_OPS`.

## 1. Standard Exit-Code Action Matrix

| Exit Code | Meaning | Required Orchestrator Action |
|---|---|---|
| `0` | `PASS / OK` | Parse stdout JSON receipt, record SHA-256/metrics in ledger, continue workflow. |
| `2` | `USAGE / SCHEMA_ERROR` | Fix malformed JSON/CSV/YAML or CLI flags; never retry blindly. |
| `3` | `GATE_BLOCKED` | Inspect blocking reason (`BODY_MISSING`, invalid W2 ZIP, Chinese `RAW0`, `Bridge Guard`, `A51` unmet, active batch blocking Tier-3 `.py` apply). Resolve upstream cause before re-running. |
| `4` | `LOCK_BUSY` | Helper already released any held lock before exiting. Inspect active session in `ACTIVE_BATCHES.json`; retry once idle or consult CEO if stale lock persists. |
| `5` | `CONFLICT_OR_GUARD_VIOLATION` | Helper already released `msvcrt` lock. Inspect `expected_before_sha`, `NEGATIVE_KEEP`, `ceo_lock`, `POSTED`, alias collision, or Tier-2 conflict; run `batch.py diff-master` or invoke `grilling` before re-staging. |
| `6` | `IO_OR_ENCODING_ERROR` | Hard failure (missing file, `\ufffd` decode error, readback SHA mismatch, silent empty stream). Halt immediately and diagnose root I/O cause. |

## 2. Shared Novel Commit Lock & Multi-Target Write-Ahead Intent Protocol
All novel-level mutators and lock-bound readers — `batch.py start/resume/close/mark-posted/diff-master`, `integrity.py intake-raw0/check-a51`, `guarded_patch.py apply-reader/commit-deltas/rollback`, and `export.py w5-export` / `w5-zip` — serialize on the **same shared novel commit lock** (`msvcrt` non-blocking with bounded retries):
1. **Acquire lock non-blocking & recover pending intents first:** Never hold a lock across interactive prompts, LLM reasoning, or `grilling`. On `BUSY` (`4`) or `CONFLICT` (`5`), release lock immediately before returning. **Before taking any snapshot or starting any new write**, scan BOTH `novels/<id>/history/` and `batches/*/history/` for any unclosed `INTENT_WRITTEN` journal under this novel lock and reconcile all listed targets cleanly.
2. **Pre-write verification:** Enforce `realpath()` path containment (exit `5` on boundary/junction/alias violations), `expected_before_sha`, target coordinates (`coord_mode`), `expected_before` exact text, `NEGATIVE_KEEP.jsonl`, `ceo_lock`, and live `POSTED` status keyed by `(edition_id, canonical_chapter)`.
3. **Multi-target write-ahead intent (BEFORE first `os.replace()`):**
   Write JSON intent record to `batches/<batch_id>/history/<operation_id>.intent.json` (or `novels/<novel_id>/history/<operation_id>.intent.json` for novel-level operations such as `rollback` without `--batch`) covering **every target file** modified in the transaction (e.g., `CHAPTER_MAP.csv` + `BATCH_STATE.json` for `mark-posted`, `RAW0.txt` + `Reader_CURRENT.txt` + `BATCH_STATE.json` for `intake-raw0`, or all Tier-2 targets for `commit-deltas`):
   ```json
   {
     "operation_id": "OP_20261201_001",
     "delta_id": "DLT_20261201_001",
     "targets": [
       {
         "relpath": "batches/C201_400/Reader_CURRENT.txt",
         "before_sha": "<64-hex>",
         "after_sha": "<64-hex>",
         "inverse_delta": { "coord_mode": "absolute_line", "anchor": "...", "restore_text": "..." }
       }
     ],
     "status": "INTENT_WRITTEN"
   }
   ```
4. **Atomic swap & readback proof:** For each target, write to a temp file on the **same volume**, `flush()` + `os.fsync()`, execute `os.replace()`, re-read target file from disk, and verify `sha256(disk) == after_sha` (exit `6` on mismatch). Mark intent `COMMITTED` only after ALL targets verify.
5. **Pre-operation crash reconciliation:** If a process crashes mid-transaction between two `os.replace()` calls, the very next novel-locked command detects `INTENT_WRITTEN`, restores any partially swapped target back to `before_sha` (or completes commit if all `after_sha` payloads are staged and verified), and never lets another batch observe half-committed state.

## 3. Tier-2 Seven-File Merge & `delta_id` Rollback Matrix

| Tier-2 File | Category | Deterministic Merge Rule |
|---|---|---|
| `MASTER_GLOSSARY.json` | Structured | Keyed by `(normalized_source, scope)` + global alias collision check -> `MERGE` / `NOOP` / `CONFLICT` (exit `5`). |
| `NEGATIVE_KEEP.jsonl` | Structured | Keyed by `(chapter_id, source_exact)` -> `MERGE` / `NOOP` / `CONFLICT` (exit `5`). |
| `ISSUES_AND_LESSONS.csv` | Structured | Keyed by `issue_id` -> `MERGE` / `NOOP` / `CONFLICT` (exit `5`). |
| `CHAPTER_MAP.csv` | Structured | Keyed by composite **`(edition_id, canonical_chapter)`** (blocks mutating `posted`, `posted_reader_relpath`, or `chapter_byte_sha256` on a `POSTED` row without `--ceo-override-posted`) -> `MERGE` / `NOOP` / `CONFLICT` (exit `5`). |
| `CANON_STYLE.md` | Markdown | Strict `base_sha256` match OR unique `(section_id, rule_id)` append — **NEVER** free-prose auto-merge. |
| `DOMAIN_ERRORS_AND_LORE.md` | Markdown | Strict `base_sha256` match OR unique `(section_id, rule_id)` append — **NEVER** free-prose auto-merge. |
| `NOVEL_PROFILE.json` | JSON Profile | Strict `base_sha256` match OR explicit JSON key-path merge — **NEVER** blind overwrite. |

**`delta_id` Rollback Behavior (`guarded_patch.py rollback --delta-id <id> [--ceo-override-posted]`):**
- **Live `POSTED` Guard First:** Checks live `POSTED` status for `(edition_id, canonical_chapter)` under the shared novel lock; rejects rolling back any edit on a now-`POSTED` chapter with exit `5` unless `--ceo-override-posted`.
- **Case 1 (No intervening commit):** Restores target file and verifies 100% byte equality with pre-delta `before_sha`.
- **Case 2 (Intervening commit B touched unrelated key `Y`):** Preserves `Y` intact and reverts only A's key/hunk `X`.
- **Case 3 (Intervening commit B touched same key/span `X`):** Rejects rollback with exit `5` (`CONFLICT`) so B's approved change is never silently clobbered.

## 4. `diff-master` Selective Stale Invalidation
When parallel disjoint batches (e.g., `C201_400` and `C401_600`) run concurrently, batch 1 may commit new glossary terms, deleted `NEGATIVE_KEEP` rows, or style updates while batch 2 is mid-W4:
1. Run `batch.py diff-master --novel <id> --batch <batch_id> --json`.
2. Helper diffs `deliveries/authority_snapshot_at_start.json` AND each chapter's `reviewed_authority_version` against all 7 live Tier-2 files, computing affected chapters from **BOTH** old snapshot links (for edits/deletions) **AND** newly added keys/terms/rules scanned against chapter text (for additions).
3. Only affected chapters whose `reviewed_authority_version < live_authority_version` are flipped to `stale` in `BATCH_STATE.json`; **proven-unaffected non-`stale` chapters have `reviewed_authority_version` advanced to `live_authority_version`**, and `last_diffed_authority_version = live_authority_version` is recorded (preventing both false deadlocks on unaffected chapters and repeated re-staling).

## 5. W5 Export, `POSTED` Byte Guard & Lifecycle Truth
1. **Six Distinct Lifecycle States:** `FILE_READY` -> `BATCH_EFFECTIVE` -> `GUI_IMPORTED` *(manual confirmation only; never auto-set `true`)* -> `SEMANTIC_VERIFIED` -> `RELEASE_READY` -> `POSTED`.
2. **W5 Loose 2-TXT Export Contract (`export.py w5-export`; optional `w5-zip`):**
   - Reads `Reader_CURRENT.txt` once under shared novel commit lock and pins `reader_current_sha`.
   - Validates every requested `Hako` chapter is in `releasable_chapters` (exit `3` on any `HOLD` or W1-excluded chapter); records explicit `FULL Reader` representation of excluded/`HOLD` chapters in the export receipt.
   - Uses the shared canonical chapter-slice byte boundary to verify exact `chapter_byte_sha256` equality for every `posted=true` `(edition_id, canonical_chapter)` inside `FULL Reader` (exit `5` on any byte drift; modified `POSTED` bytes in `FULL Reader` require **BOTH** explicit `--ceo-override-posted` **AND** a scoped `--ceo-republish-receipt <file>` naming the overridden chapter + expected new SHA, while still guarding all other `POSTED` chapters).
   - Blocks exporting any `posted=true` chapter inside the `Hako` range file (exit `5`) unless explicit `--ceo-override-posted` is passed.
   - Strips author notes/separators for `Hako` strictly according to `NOVEL_PROFILE.json` (`author_note_policy`); never uses `***` prefix alone to tell `Reader` vs `Hako` apart.
   - Writes 2 loose TXT files directly into `batches/<id>/exports/<export_id>/` with readback SHA-256 verification (or CRC-verified 2-member ZIP when `--out-zip` / `w5-zip` is requested) before writing the export receipt.

## 6. Gate `A51` Pre-Close Checklist (`integrity.py check-a51`)
- [ ] Every chapter in `active_chapters` has both `radar_done` AND `semantic_reviewed` for current `input_sha256` (or is marked `hold` via `batch.py mark-hold --ceo-hold-receipt` binding any unresolved `Blocking` finding IDs, excluded from `releasable_chapters`).
- [ ] Zero `stale` chapters remain in `releasable_chapters`, `last_diffed_authority_version == live_authority_version`, and every chapter in `releasable_chapters` has `reviewed_authority_version == live_authority_version`.
- [ ] Zero open radar/QA warnings on `releasable_chapters` without terminal status (`FIX` / `KEEP` / `UNRESOLVED` + receipt).
- [ ] Every `Blocking` (Level A/B) finding on `releasable_chapters` has `review_mode == "INDEPENDENT"` **AND `verdict == "PASS"`** bound to the current candidate (`finding_id`, `review_package_sha256`, `input_sha256`, `reader_readback_sha`) — zero `FAIL`/`BLOCKED`/contamination/`SELF_REVIEW`/`BLIND_VI_READER` bypasses.
- [ ] Every applied patch has verified `readback_sha`.
- [ ] `W1–W4` root-cause summary entry exists in `QA_LEDGER.jsonl`.
