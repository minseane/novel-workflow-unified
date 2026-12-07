# Stage Contract: W1 — Source Cleaning, Edition Pinning & Chapter Mapping

- **Primary Owner JOB:** `JOB1_SOURCE` (supported by `JOB4_FILE_OPS` for range locking, snapshots, and checksums)
- **Session Cadence:** Session 1 (paired directly with `W2` before external translation)
- **Mandatory NWU Skills:** `.agents/skills/nwu-source/SKILL.md`
- **Preferred-Host Global Skills *(Fallback: Core Contracts)*:** `regex-vs-llm-structured-text`, `grilling` (mandatory at W1 CEO Gate), `verification-before-completion`
- **Core Helpers:** `workflow/helpers/integrity.py`, `workflow/helpers/batch.py`, `workflow/helpers/guarded_patch.py`

---

## 1. Purpose & Hard Prohibitions

**Purpose:** Produce a verified, lossless UTF-8, profile-compliant `SOURCE_CLEAN.txt`, pin edition/witness provenance and chapter boundaries in `CHAPTER_MAP.csv`, classify every chapter (`NORMAL` / `TITLE_ONLY` / `BODY_MISSING`), and surface source anomalies for CEO resolution before terminology mining begins.

**Hard Prohibitions:**
- **NEVER** mutate `novels/<novel_id>/SOURCE/ORIGINAL/` or `novels/<novel_id>/SOURCE/WITNESSES/`.
- **NEVER** rewrite translation prose, paraphrase Chinese story text, or edit in-body sentences to satisfy a chapter regex.
- **NEVER** cross-apply another novel's `NOVEL_PROFILE.json`, regexes, or parser guards.
- **NEVER** open a production batch or promote a witness to `PRIMARY` when `source_authority_state == "UNRESOLVED"` without a valid CEO bridge receipt.

---

## 2. Entry Criteria & Pre-Flight Gates

0. **First-Time Novel Onboarding (`/new` Step 0 Triage & `W1 -> /new` Redirect Guard):**
   - **Step 0 Triage (`0` Disk Writes Before Gate 1):** Classify every `/new` or onboarding request first in the operator's active chat language:
     - **`Q&A`:** Operator is asking how NWU works -> summarize concisely from `START_HERE.md` (`0` disk writes).
     - **`BARE_/NEW_STOP`:** Bare `/new` or missing core intake (`Tên truyện`, `Thể loại` / optional mixins, `Ngôn ngữ`, or `Source Tổng`) -> stop and ask plainly for the missing facts before touching disk.
     - **`EXISTING_NOVEL_DISPATCH`:** Run `python workflow/helpers/batch.py init-novel --novel <novel_id> --check-only --json` (checks `novels/<novel_id>/`, `NOVEL_PROFILE.json`, `CANON_STYLE.md`, `WORKSPACE.json`, and `user_config/registered_novels.json`). If an existing novel workspace is detected, **OVERWRITE IS FORBIDDEN** (`batch.py init-novel` fails closed with exit `5`) — route immediately to: **(a)** start the next chapter batch (`W1/W2`), **(b)** ingest incremental grown source (`> max_posted_chapter`), or **(c)** enter `W5` 3-tier post-export correction/maintenance.
     - **`NEW_NOVEL`:** If `novels/<novel_id>/` does not exist yet, `NOVEL_PROFILE.json` still contains unconfigured placeholder defaults (`__NOVEL_ID__`), OR `SOURCE/ORIGINAL/` is empty/unconfigured when `W1` is called, pause `W1` lightly and run `/new` onboarding instead of guessing encoding, headings, pronouns, or W5 export format.
   - Accept the operator's **Source Tổng** (whole current raw file, no manual pre-splitting; `.epub` `<hr>` scene breaks preserved as `***` via `batch.py convert-source`) inside `SOURCE/ORIGINAL/` (and optional comparison editions in `SOURCE/WITNESSES/`).
   - Run `python workflow/helpers/batch.py probe-source --source <source_file> [--source-encoding <enc>] --json` plus adaptive stratified sampling across head/middle/tail chapters to inspect encoding, EOL, heading patterns, and narrative voice, recommend clean Batch 1 chapter bounds + optional `primary_genre` & `<= 2 secondary_mixins` (`presets/README.md`), and obtain operator confirmation BEFORE writing to disk.
   - Initialize cleanly via `python workflow/helpers/batch.py init-novel --novel <novel_id> --title "<display_title>" [--primary-genre <slug>] [--secondary-mixin <slug>] [--post-w4-mode <mode>] [--publish-format <fmt>] [--reader-format <fmt>] [--source-input-format <fmt>] --json`, then configure `NOVEL_PROFILE.json` (encoding, EOL, blank-line policy, chapter heading regex, initial `false_heading_guards[]`, W5 `author_note_policy` / format lock), tailor starter `CANON_STYLE.md` (recording any `D01` traps in `DOMAIN_ERRORS_AND_LORE.md`), keep `MASTER_GLOSSARY.json` at `terms: []` (glossary mining belongs strictly inside `W2`), and share a concise 3-Session Quick-Start.
   - **Adaptive Multi-Wave Scaling (No Rigid 1-Wave Box):** Standard short/clean novels run `W1 + W2` in 1 smooth Wave; multi-thousand-chapter, multi-witness (`WITNESSES`), or complex hybrid-genre novels MAY split `W1` recon across multiple Waves (`probe -> stratified sampling -> witness/false-heading audit -> Gate W1`) before advancing to `W2`.
   - **2-Dimensional User Preferences & Cloud `Data-Egress Gate`:** Store operator-level settings strictly in git-ignored `user_config/USER_PREFERENCES.json` (`adaptive_level_enabled`, `guidance_level: beginner|standard|veteran`, `language_proficiency` e.g. `{"zh":"none|basic|strong","vi":"strong"}`, `level_nudge_shown` — never inside `NOVEL_PROFILE.json` so `/level` changes never bump `authority_version`). On `/new 2+`, inherit `100%` for the same language pair (`zh -> vi`) with a 1-line non-blocking reminder and ask `Delta-Only` if an unseen language appears. Keep `SOURCE/` **100% offline by default**: only ask explicitly whether the operator wants to opt into `NotebookLM CLI` (`nlm`) for long-range per-novel `Source Tổng` / approved public Wiki lookup (`Data-Egress Gate` — per novel, never auto-login or silent upload).
1. **Novel Profile Exists:** `novels/<novel_id>/NOVEL_PROFILE.json` is populated for the target novel (`source_encoding`, `source_eol`, `trailing_eol`, `blank_line_policy`, `coord_mode`, `chapter_heading_regex`, `false_heading_guards[]`).
2. **Bridge Guard (Code-Gated, Exit `3`):**
   ```bash
   python workflow/helpers/integrity.py bridge-guard --novel <novel_id> [--edition <edition_id>] [--range "<raw_range>"] [--bridge-receipt <path>] --json
   ```
   - Standalone pre-check (also enforced atomically inside `batch.py start` under the shared novel lock): blocks batch initialization or `SOURCE/WITNESSES/` promotion if `source_authority_state == "UNRESOLVED"` and no valid CEO bridge receipt matching `(novel_id, edition_id, range)` is supplied.
3. **Flexible Range Normalization & Tier-1 Batch Lock:**
   ```bash
   python workflow/helpers/batch.py parse-range --expr "<raw_range>" --json
   python workflow/helpers/batch.py start --novel <novel_id> --range "<raw_range>" [--edition <edition_id>] --session <session_id> [--bridge-receipt <path>] --json
   ```
   - Normalizes flexible inputs (`201-300`, `c201-300`, `chương 201-300`, `C201_300`) into canonical inclusive `C201_300` (`start <= end`).
   - Under the shared novel commit lock (recovering any pending multi-target write-ahead intent first, exit `4` if busy): enforces Bridge Guard atomically, derives canonical `batch_id` (`C201_300` or `<edition_id>__C201_300` when the novel tracks `> 1` edition), rejects **any** inclusive range overlap for `(novel_id, edition_id)` OR duplicate canonical directory `batches/<batch_id>/` in `ACTIVE_BATCHES.json`, assigns `slot_generation` + `session_id`, and transactionally creates the slot, `BATCH_STATE.json` (tracking `reserved_range`, `active_chapters`, `releasable_chapters`, `authority_version`, `seen_system_rules_version`), and `deliveries/authority_snapshot_at_start.json` (SHA-256 + composite `(edition_id, canonical_chapter)` and merge-key/chapter-link index across all 7 Tier-2 files).

---

## 3. Execution Procedure

### Step 1 — Profile-Driven Source Cleaning & Lossless Encoding Check
Run deterministic source verification and chapter map build:
```bash
python workflow/helpers/batch.py check-source \
  --novel <novel_id> --batch <batch_id> \
  --source <source_file_path> [--source-encoding <enc>] --build-map [--ceo-exclude-receipt <file>] --json
```
- **Lossless Transcode (`GB18030 -> UTF-8`):** Verifies zero replacement characters (`0 \ufffd`). Any I/O or decode/transcode loss fails closed with **exit `6`**; decoded data failing W1 format/map/`BODY_MISSING` gates fails with **exit `3`**.
- **Profile Format Enforcement:** Validates `source_eol`, `trailing_eol`, `blank_line_policy`, `coord_mode`, and `chapter_heading_regex` strictly from `NOVEL_PROFILE.json`.
- **Staged Chapter Map Delta (No Direct Tier-2 Mutation):** When `--build-map` is set, emits a staged delta (`batches/<batch_id>/staging/chapter_map_delta.jsonl`, keyed by composite **`(edition_id, canonical_chapter)`**) for atomic commit via `guarded_patch.py commit-deltas`, and writes derived clean output to `batches/<batch_id>/SOURCE_CLEAN.txt`. Updates `active_chapters` = `reserved_range` minus any chapters covered by verified `--ceo-exclude-receipt`.

### Step 2 — Mandatory `TITLE_ONLY` vs `BODY_MISSING` Classification
Every low-content or empty chapter detected by `check-source` MUST be classified with witness/source evidence:
- **`TITLE_ONLY`:** Confirmed author-intentional interlude, part divider, or title-only chapter in the primary edition (corroborated by witness/context). Record classification and rationale in the staged `CHAPTER_MAP.csv` delta `status`/`notes`.
- **`BODY_MISSING`:** Missing, truncated, or scraper-corrupted chapter body.
  - **Hard Blocker (Exit `3`):** `batch.py check-source` blocks `W1 -> W2` transition if **any** `BODY_MISSING` chapter in `active_chapters` remains unaddressed.
  - **Only 2 Valid Resolutions:**
    1. Restore the missing body from a verified **matching edition** (stored immutably in `SOURCE/WITNESSES/`, merged into `SOURCE/CORRECTED/`, re-projected into `SOURCE_CLEAN.txt`), then re-run `check-source` to confirm exit `0`.
    2. Obtain an explicit CEO exclusion decision recorded in a signed/dated receipt and pass `--ceo-exclude-receipt <file>` (removing that chapter from `active_chapters` and `releasable_chapters` while preserving `reserved_range`).

### Step 3 — False-Heading Guard Separation
When an in-body sentence (e.g., quoted text, dialogue, or an in-story document line) accidentally matches `chapter_heading_regex`:
- Add a precise guard pattern to `NOVEL_PROFILE.json -> false_heading_guards[]` (and document the parser trap under `D01_SOURCE_AND_PARSER_TRAPS` in `DOMAIN_ERRORS_AND_LORE.md` with a unique `(section_id, rule_id)`).
- **Separation Invariant:** Exclude the line from the chapter boundary parser **while preserving 100% of the exact decoded UTF-8 line-text bytes** in `SOURCE_CLEAN.txt` (with EOL checked separately per profile). Never alter or delete story prose to avoid a regex match.

### Step 4 — Late-Witness Proof Rebinding & Selective Stale Invalidation
If a superior/missing witness arrives after initial mapping (or during an active batch before `RAW0` is bound):
1. Store the raw witness immutably under `novels/<novel_id>/SOURCE/WITNESSES/` and record its SHA-256 (`integrity.py sha256`).
2. Verify edition authority via `integrity.py bridge-guard` (if primary authority changes).
3. Stage `CHAPTER_MAP.csv` / `NOVEL_PROFILE.json` updates in `batches/<batch_id>/staging/novel_deltas.jsonl` and commit via `guarded_patch.py commit-deltas`.
4. Rebind witness provenance + regenerated `SOURCE_CLEAN.txt` SHA-256 in `BATCH_STATE.json`.
5. Run selective stale invalidation:
   ```bash
   python workflow/helpers/batch.py diff-master --novel <novel_id> --batch <batch_id> --json
   ```
   Only chapters affected by the rebound map/witness/profile change are flagged `stale` for re-check; unaffected chapters remain valid.

### Step 5 — Optional Subagent Audit (`depth = 1`)
For large batches or noisy source scans, Main Orchestrator may dispatch `workflow/subagents/w1-source-auditor.md` (`depth = 1`, `Model: "inherit"`) using `workflow/WORK_ORDER_TEMPLATE.md` to inspect anomalies, `TITLE_ONLY` vs `BODY_MISSING` evidence, and false-heading candidates in staging JSONL. Main remains the sole canonical writer.

---

## 4. Mandatory `grilling` at W1 CEO Gate

Before advancing from `W1` to `W2`, Main Orchestrator MUST invoke **`grilling`** with the CEO whenever any anomaly, edition/witness question, `TITLE_ONLY` vs `BODY_MISSING` call, false-heading guard, or chapter-index offset exists (and to confirm the final clean batch scope):
- Present exact chapter IDs, byte/line counts, `SOURCE/WITNESSES/` comparisons, and `check-source` exit status.
- For every decision item, adapt explanation depth to `user_config/USER_PREFERENCES.json` (`guidance_level` & `language_proficiency`, preserving `Language-Mirroring` and `PROJECT QUALITY OVER PLEASING`) and present **concrete options** plus one labeled **`[Recommended Default]` (`[Mặc định khuyến nghị]`)** grounded in reader experience and source fidelity.
- If a Tier-2 delta commit returns `CONFLICT` (exit `5`) or `LOCK_BUSY` (exit `4`), confirm the `msvcrt` lock is already released before running `grilling`.

---

## 5. Exit Criteria & Session 1 Handoff to W2

`W1` is complete ONLY when ALL conditions pass:
1. `integrity.py bridge-guard` exits `0`.
2. `batch.py check-source` exits `0` (`0 \ufffd`, profile format compliant, 0 unclassified chapters, 0 unresolved `BODY_MISSING` without restored matching-edition body or `--ceo-exclude-receipt`).
3. `batches/<batch_id>/SOURCE_CLEAN.txt` exists and its SHA-256 is recorded in `BATCH_STATE.json` (`integrity.py sha256`).
4. Any Tier-2 updates (`CHAPTER_MAP.csv`, `NOVEL_PROFILE.json`, `DOMAIN_ERRORS_AND_LORE.md`) are committed atomically via `guarded_patch.py commit-deltas`.
5. W1 CEO Gate approved via `grilling` (in the operator's active chat language).
6. Any mid-run operator workflow/source observations raised during `W1` are appended to `batches/<batch_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"`, `status: "PENDING"`).
7. **Handoff to W2 (same Session 1):** Pass `batch_id`, `SOURCE_CLEAN.txt` clickable `file://` link + plain path + SHA-256, `CHAPTER_MAP.csv` range summary, and any new parser/lore notes directly into `workflow/stages/W2_TERMINOLOGY.md`.
