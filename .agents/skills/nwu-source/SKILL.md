---
name: nwu-source
description: "Executes NWU Stage W1 (JOB1_SOURCE) /new onboarding (Source Tổng batch.py probe-source, W1->/new redirect), source intake, edition pinning, Bridge Guard checks, lossless GB18030-to-UTF-8 transcoding, chapter-map construction (CHAPTER_MAP.csv), TITLE_ONLY vs BODY_MISSING hard gating, false_heading_guards[] verification, and late-witness proof rebinding. Use when onboarding or starting a novel batch, cleaning raw Chinese source files, resolving source witness authority, or running the W1 CEO Gate. Does NOT mine terminology or write STYLE.yaml (use nwu-terminology), does NOT review Vietnamese translations (use nwu-reader-qa), and does NOT apply Reader patches or deliver W2/W5 bundles (use nwu-file-integrity)."
---

# NWU Source Integrity (`W1` / `JOB1_SOURCE`)

Pin the authoritative Chinese source edition, produce an immutable clean batch input (`SOURCE_CLEAN.txt`), and pass the deterministic W1->W2 gate before any terminology work begins.

## Non-Overlap & Authority Boundaries
- **Owns (`JOB1_SOURCE`):** Edition pinning, Bridge Guard verification, `CHAPTER_MAP.csv`, `SOURCE/CORRECTED/` derivatives, and batch `SOURCE_CLEAN.txt`.
- **Never mutates:** `novels/<novel_id>/SOURCE/ORIGINAL/`, `SOURCE/WITNESSES/`, or any translation artifact (`RAW0.txt`, `Reader_CURRENT.txt`).
- **Delegates to siblings:**
  - Terminology mining & `STYLE.yaml` -> `nwu-terminology`
  - Translation prose QA & family sweeps -> `nwu-reader-qa`
  - File locking, Tier-2 atomic commits, and W2/W5 delivery verification -> `nwu-file-integrity`
- **Companion global skills:** `regex-vs-llm-structured-text`, `grilling` *(mandatory at W1 Gate)*, `verification-before-completion`.

## Standard W1 Workflow

### 1. Pre-Flight: `/new` Guard, Profile, Bridge Guard & Batch Slot
0. **`/new` Step 0 Triage & `EXISTING_NOVEL_DISPATCH` (`W1 -> /new`):** Before writing anything, classify the request in the operator's active chat language: `Q&A` (`0` disk writes), `BARE_/NEW_STOP` (ask plainly for missing core intake), `EXISTING_NOVEL_DISPATCH` (run `python workflow/helpers/batch.py init-novel --novel <id> --check-only --json` — if existing workspace detected, **refuse overwrite** and route to next batch, incremental source `> max_posted_chapter`, or `W5` 3-tier maintenance), or `NEW_NOVEL` (accept **Source Tổng**, preserve EPUB `<hr>` scene breaks via `batch.py convert-source`, run `python workflow/helpers/batch.py probe-source --source <file> [--source-encoding <enc>] --json` + adaptive stratified sampling across 1 or multiple adaptive recon Waves, confirm optional `primary_genre` + `<= 2 secondary_mixins` & Batch 1 bounds, initialize atomically via `batch.py init-novel`, configure `NOVEL_PROFILE.json` + starter `CANON_STYLE.md`, keep `MASTER_GLOSSARY.json` at `terms: []`, and share a concise 3-Session Quick-Start).
1. Read `novels/<novel_id>/NOVEL_PROFILE.json` and inspect:
   - `source_authority_state`, `primary_edition_id`, and `editions[]`
   - `source_encoding`, `source_eol`, `trailing_eol`, and `blank_line_policy`
   - `chapter_heading_regex` and `false_heading_guards[]`
2. Run Bridge Guard before opening any production batch (also enforced atomically inside `batch.py start`):
   ```powershell
   python workflow/helpers/integrity.py bridge-guard --novel <id> [--edition <edition_id>] [--range "<range>"] [--bridge-receipt <file>] --json
   ```
   - Exit `3` (`GATE_BLOCKED`) if `source_authority_state == "UNRESOLVED"` without a valid CEO bridge receipt matching `(novel_id, edition_id, range)`.
   - Never silently promote `SOURCE/WITNESSES/` to `PRIMARY`.
3. Normalize range syntax and acquire the Tier-1 batch slot:
   ```powershell
   python workflow/helpers/batch.py parse-range --expr "<range>" --json
   python workflow/helpers/batch.py start --novel <id> --range "<range>" [--edition <edition_id>] --session <session_id> [--bridge-receipt <file>] --json
   ```
   - `batch.py start` runs under the shared novel commit lock (recovering any pending write-ahead intent first), enforces Bridge Guard atomically, blocks inclusive range overlap for `(novel_id, edition_id)` or duplicate canonical `batches/<batch_id>/`, initializes `reserved_range` / `active_chapters` / `releasable_chapters` in `BATCH_STATE.json`, and snapshots all 7 Tier-2 files (keyed by `(edition_id, canonical_chapter)` for `CHAPTER_MAP.csv`) into `deliveries/authority_snapshot_at_start.json`.

### 2. Lossless Transcode, Heading Verification & Chapter Map
1. Run deterministic source validation and staged chapter-map delta generation:
   ```powershell
   python workflow/helpers/batch.py check-source --novel <id> --batch <batch_id> --source <source_file> [--source-encoding gb18030] --build-map [--ceo-exclude-receipt <file>] --json
   ```
2. Verify **zero-loss `GB18030 -> UTF-8` transcoding**:
   - Any I/O or decode/`\ufffd` replacement error fails with exit `6` (`IO_OR_ENCODING_ERROR`); decoded data failing W1 format/map/`BODY_MISSING` gates fails with exit `3` (`GATE_BLOCKED`).
   - Resolve encoding mismatches against raw bytes or `SOURCE/WITNESSES/`; never strip unreadable characters silently.
3. Verify `chapter_heading_regex` and `false_heading_guards[]`:
   - Guards suppress false chapter splits **while preserving 100% of exact decoded UTF-8 line-text bytes** (with EOL checked separately per profile).
   - Never delete, truncate, or alter narrative lines to bypass a heading regex.
4. Commit the staged `batches/<batch_id>/staging/chapter_map_delta.jsonl` (keyed by composite `(edition_id, canonical_chapter)`) via `nwu-file-integrity` (`guarded_patch.py commit-deltas`) — never mutate canonical `CHAPTER_MAP.csv` directly.

### 3. Hard Gate: `TITLE_ONLY` vs `BODY_MISSING`
- Classify every empty or abnormally short chapter explicitly:
  - **`TITLE_ONLY`**: Intentional author divider, volume header, or notice chapter confirmed in the authoritative witness.
  - **`BODY_MISSING`**: Truncated scrape, anti-crawl stub, or missing body relative to the pinned edition.
- **Hard Gate (`W1 -> W2`, exit `3`):** `batch.py check-source` blocks if any chapter remains unclassified OR if any `BODY_MISSING` chapter lacks either:
  - Restored body matching the pinned edition in `SOURCE/CORRECTED/` -> `SOURCE_CLEAN.txt`, or
  - An explicit `--ceo-exclude-receipt <file>`.

### 4. Late-Witness Proof Rebinding
- Stage late-arriving witnesses untouched under `SOURCE/WITNESSES/`, compute SHA-256 (`integrity.py sha256`), prove chapter alignment, obtain CEO approval via `grilling`, and rebind via documented witness receipt + `edition_id` update.
- Never overwrite a bound batch's `SOURCE_CLEAN.txt` after `RAW0.txt` exists; rebinding applies to successor batches or explicitly reopened clean batches only.

### 5. Mandatory W1 CEO Gate (`grilling`) & Exit Checklist
- Invoke **`grilling`** with concrete options and one justified recommendation for:
  - Edition/witness authority or Bridge Guard resolution (including any late-witness rebinding).
  - Every `TITLE_ONLY` vs `BODY_MISSING` disposition and any `--ceo-exclude-receipt`.
  - Any new `false_heading_guards[]` rule or `NOVEL_PROFILE.json` adjustment.
- **W1 Exit Gate:**
  - `integrity.py bridge-guard` exits `0`.
  - `batch.py start` and `batch.py check-source --build-map` exit `0` (`0 \ufffd`, 0 unclassified, 0 unresolved `BODY_MISSING`).
  - Any mid-run operator workflow/raw-source notes raised during `W1` are appended to `batches/<batch_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"`, `status: "PENDING"`).
  - `SOURCE_CLEAN.txt` SHA-256 verified via `integrity.py sha256` and recorded (dual clickable `file://` link + plain path) before handing off to `nwu-terminology`.

## Detailed Reference
For transcode checks, `TITLE_ONLY` vs `BODY_MISSING` decision trees, `false_heading_guards[]` byte-preservation tests, and late-witness rebinding protocols, read [source-integrity.md](./references/source-integrity.md).
