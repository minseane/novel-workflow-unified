# Stage Contract: W5 — CEO Feedback Correction & 2-TXT Release Export

- **Primary Owner JOBs:** `JOB3_REVIEW_ONLY` + `JOB4_FILE_OPS`
- **Session Cadence:** Session 3 (paired with `W6`)
- **Mandatory NWU Skills:** `.agents/skills/nwu-reader-qa/SKILL.md` (W5 mode), `.agents/skills/nwu-file-integrity/SKILL.md`
- **Preferred-Host Global Skills *(Fallback: Core Contracts)*:** `zh-vi-novel-translation`, `verification-before-completion` (plus `grilling` when scope expands beyond CEO note or touches `ceo_lock` / `NEGATIVE_KEEP` / `POSTED`)
- **Core Helpers:** `workflow/helpers/radar.py`, `workflow/helpers/guarded_patch.py`, `workflow/helpers/export.py`, `workflow/helpers/batch.py`

---

## 1. Purpose & Hard Prohibitions

**Purpose:** Apply targeted post-review corrections from CEO feedback with full-chapter context and family sweep hygiene, record candidate lessons/feedback for `W6`, and export **canonical `FULL_Reader.txt` + publish output directly into `exports/<export_id>/`** (`hako_txt` default, or `plain_txt`/`markdown`/`epub` + optional 3rd companion `FULL_Reader.{md,epub}`; `--out-zip` optional) while preserving `POSTED` chapter bytes.

**Hard Prohibitions:**
- **NO blind `Replace All`** during W5 family sweeps.
- **NEVER** re-run full W4 or rewrite surrounding prose during an Export-only request.
- **NEVER** edit a `POSTED` chapter or re-export it inside `Hako` without explicit `--ceo-override-posted`.
- **NEVER** use `***` prefix alone to distinguish `Reader` vs `Hako`.
- **NEVER** auto-retranslate or mutate any batch that already has a bound `RAW0.txt`.

---

## 2. Entry Criteria

1. Target batch has cleared W4 Gate `A51` (`SEMANTIC_VERIFIED` or opt-in `SPOT_CHECKED`) with `Reader_CURRENT.txt` SHA-256 pinned in `BATCH_STATE.json`.
2. **Unsynced Manual Edit Check (`/save-edits`):** On W5 start, if `batch.py resume` emits `unsynced_manual_edit_warning` (or `Reader_CURRENT.txt` SHA differs from `BATCH_STATE.json#reader_current_sha`), ask 1 concise question and run `guarded_patch.py sync-manual-edit` (`/save-edits`) before patching or exporting.
3. On Session 3 entry, rotate batch ownership from Session 2 via `python workflow/helpers/batch.py resume --novel <novel_id> --batch <batch_id> --session <session3_id> --from-session <session2_id> --json` so Session 3 owns the slot for W5 and W6 `batch.py close`.
4. Requested export range (`--hako-range` or discrete `--chapters 102,107,144`) and/or CEO feedback notes are provided in natural language (zero intake form required).

---

## 3. Execution Procedure

### 3-Tier Post-Export Maintenance & Upgrade Model (`W5` / `W6`)
Classify post-export fixes cleanly into 3 proportional tiers so minor edits stay fast while canon-level changes never overwrite prior releases:

| Tier | Scope | Procedure & Safeguards |
|---|---|---|
| **Level 1 (`Micro-Fix`)** | 1–few isolated local typos or phrasing slips (`--maintenance-tier micro_fix`). | Patch via `guarded_patch.py apply-reader`, refresh patched chapters via `batch.py mark-reviewed`, and re-export immediately (`0` extra ceremony; close W6 as `NO_PROMOTION` if one-off). |
| **Level 2 (`Batch Patch`)** | Glossary, title, or pronoun update across 1 batch (`--maintenance-tier batch_patch`). | Run `radar.py sweep-family` across the batch, adjudicate every hit with 2–3 sentences of context (NO blind `Replace All`), patch via `guarded_patch.py apply-reader`, re-verify (`INDEPENDENT` if `Blocking`), commit Tier-2 deltas, and re-export. |
| **Level 3 (`Canon/Arc Revision`)** | Major convention shift affecting already-exported chapters (`--maintenance-tier canon_revision`). | **Freeze prior exports first** (`export.py freeze-exports --novel <id> --batch <batch_id> --json` or pass `--maintenance-tier canon_revision` on `export.py w5-export` — blocks overwriting frozen `exports/<old_export_id>/` or frozen `.zip` with exit `5` `FROZEN_EXPORT_IMMUTABLE`, and preserves them under `guarded_patch.py compact-history --prune-old-exports`). Present a **Glossary & Character Impact Delta Table** and obtain CEO approval via `grilling` BEFORE writing the new sibling export (`exports/<new_export_id>/`; any `POSTED` byte change requires `--ceo-override --reason "..."`). |

### Mode A — CEO Feedback Correction + Export
1. **Read the Full Reported Chapter:** Load the entire CEO-reported chapter (`SOURCE_CLEAN.txt` + `RAW0.txt` + `Reader_CURRENT.txt`) to understand full narrative context — never patch from an isolated quote alone.
2. **Sweep Related Failure Family in Batch:** Treat CEO feedback as a diagnostic signal. Collect related occurrences across the active batch:
   ```bash
   python workflow/helpers/radar.py sweep-family \
     --novel <novel_id> --batch <batch_id> \
     --pattern-file novels/<novel_id>/batches/<batch_id>/staging/w5_family_pattern.json \
     --out novels/<novel_id>/batches/<batch_id>/staging/w5_family_hits.jsonl --json
   ```
   - Adjudicate **every hit with 2–3 sentences of context** (**NO blind `Replace All`**).
   - Apply **longest-match before substrings** and respect `NEGATIVE_KEEP.jsonl`, `ceo_lock`, and `POSTED` chapter markers.
   - If the error scope expands meaningfully beyond CEO's note or touches a `ceo_lock`, `NEGATIVE_KEEP`, or `POSTED` chapter, invoke **`grilling`** with concrete options + one reader-oriented recommendation.
3. **Guarded Patch to `Reader_CURRENT.txt` (`JOB4_FILE_OPS`):**
   ```bash
   python workflow/helpers/guarded_patch.py apply-reader \
     --novel <novel_id> --batch <batch_id> \
     --patch-file novels/<novel_id>/batches/<batch_id>/staging/w5_patch.json [--ceo-override-posted] --json
   ```
   - Enforces non-blocking `msvcrt` lock, `expected_before_sha`, write-ahead intent in `history/`, atomic swap, and readback SHA verification.
   - Report every edit using the mandatory **`BEFORE/AFTER` Edit Traceability Table** (`Location | BEFORE (full sentence) | AFTER (full sentence) | Reason + Evidence | Status`).
4. **Refresh Verification State on Patched Chapters (`JOB3_REVIEW_ONLY`):**
   - For any patched chapter, refresh chapter state from `patched` back to `verified` (and attach independent verification if any `Blocking` fix touched that chapter):
     ```bash
     python workflow/helpers/batch.py mark-reviewed \
       --novel <novel_id> --batch <batch_id> \
       --chapters "<patched_chapters>" --input-sha <raw0_sha> --json
     ```
5. **Record W6 Lesson Candidates & Feedback Queue (Non-Blocking):**
   - Append concise lesson candidates (symptom, suspected root cause, `family_id`, affected chapters, isolated vs systemic hint) to `batches/<batch_id>/staging/w6_lesson_candidates.jsonl`, and queue any mid-run W5 workflow observations to `batches/<batch_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W6"`, `status: "PENDING"`), for Session 3 `W6` triage. Do not stall export to finish W6 analysis.
6. **Export 2 Loose TXT Files (Optional ZIP)** (Step below).

### Mode B — Export-Only & Loose Release Export (`export.py w5-export` / optional `w5-zip`)
```bash
python workflow/helpers/export.py w5-export \
  --novel <novel_id> --batch <batch_id> \
  --hako-range "<range_expr>" \
  [--hako-split-chapters <N>] \
  --out-dir novels/<novel_id>/batches/<batch_id>/exports/<export_id> [--out-zip <output_zip_path>] [--publish-format <fmt>] [--reader-format <fmt>] [--maintenance-tier <micro_fix|batch_patch|canon_revision>] [--ceo-override --reason "<reason>"] --json
```
- Optional `--hako-split-chapters <N>` partitions `Publish` (`Hako_*.txt`, `Plain_*.txt`, or `Publish_*.{md,epub}`) into `N`-chapter parts (`C<a>_<b>`, or `C<a>_to_C<b>_n<k>` if gapped) while keeping **`1× FULL_Reader.txt`** canonical and tracking `hako_parts` in `export_receipt.json` and optional flat `--out-zip`.
- For between-batch novel-level authority maintenance when `ACTIVE_BATCHES == []`, use `guarded_patch.py commit-deltas --novel <novel_id> --stage-context maintenance --deltas <file>`.
- Supports flexible output formats via `NOVEL_PROFILE.json#export_profile` or explicit flags (`--publish-format` `hako_txt|plain_txt|markdown|epub`, `--reader-format` `txt|markdown|epub`; defaults remain 2 loose `.txt` files) while always enforcing canonical `POSTED` byte SHA-256 verification on `Reader_CURRENT.txt` first. Stdlib EPUB outputs ship with dark-mode-friendly `OEBPS/style.css`, `<hr class="scene-break" />` scene breaks, and `OEBPS/toc.ncx` alongside `nav.xhtml` (plain UTF-8 `SOURCE_CLEAN.txt` intentionally strips raw source inline HTML/color spans so external `TBL` translation, glossary matching, and `POSTED` byte locks remain reliable).

### Early-Close W5 & Optional W6 Skip
- Operators are NEVER forced to read 100% of a batch before closing W5. If the operator asks to close W5 early (or only export selected chapters and finish), export the requested range cleanly, log any queued `target_stage: "W6"` lessons on disk, and ask concisely whether to run `/w6` now (or in a fresh `/w6` session) or skip `W6` — allowing an explicit skip even when W5 applied chapter fixes if the operator wants immediate batch close via `batch.py close`.
- Acquires the **shared novel commit lock** (shared with `batch.py mark-posted` and `guarded_patch.py`; recovers any pending write-ahead intent first; enforces `--out-dir` and optional `--out-zip` inside `batches/<batch_id>/exports/`).
- Reads `Reader_CURRENT.txt` once and pins `reader_current_sha`.
- Validates every requested `Hako` chapter is in `releasable_chapters` — rejects exporting any `HOLD` or W1-excluded chapter in `Hako` (exit `3`).
- Uses the shared canonical chapter-slice byte boundary to verify **100% byte and `chapter_byte_sha256` preservation** of every `POSTED` `(edition_id, canonical_chapter)` in `FULL Reader` (exit `5` on drift; exporting modified `POSTED` bytes requires explicit `--ceo-override --reason "..."`, while still guarding every other `POSTED` chapter). For `--publish-only --chapters`, runs scoped `check_a51_gate(scope_chapters=...)` (`export_scope: "SCOPED_PUBLISH_ONLY"`, `unrelated_batch_warnings`) without letting unrelated unverified chapters block clean chapters and without falsely promoting batch-wide `release_ready`. Records explicit representation of any excluded/`HOLD` chapters in `FULL Reader` inside the export receipt.
- Rejects re-exporting any `POSTED` chapter inside `Hako` (exit `5`) unless `--ceo-override-posted` is passed explicitly.
- Strips author notes and separators for `Hako` strictly per `NOVEL_PROFILE.json -> author_note_policy` (`strip_for_hako`, `separator_patterns`, `preserve_in_full_reader`). Never distinguishes Reader vs Hako by `***` prefix alone (`distinguish_reader_vs_hako_by_prefix_alone: false`).
- Writes canonical loose output files directly inside `batches/<batch_id>/exports/<export_id>/` (plus optional CRC-verified `--out-zip` ONLY when requested; legacy `w5-zip` remains supported):
  1. `FULL_Reader.txt` *(canonical `POSTED`-guarded TXT)* + optional companion `FULL_Reader.md` / `FULL_Reader.epub` when `--reader-format` is `markdown` or `epub`
  2. `Hako` / publish output (`Hako_<range>.txt` default, or `Plain_<range>.txt` / `Publish_<range>.{md,epub}`)
  plus an export receipt JSON recording `reader_current_sha`, exported file SHAs (and optional ZIP SHA-256), honest `verification_level` (`INDEPENDENT_VERIFIED | FULL_SEMANTIC_MAIN_ONLY | SPOT_CHECKED`), `adjudicated_subjective_exception`, `explicit_profanity_hits`, `releasable_chapters`, and excluded/`HOLD` representation.
- **Active Main Consumer for Pre-Export `explicit_profanity_hits` (`WP-4`, Non-Blocking — 0 Hard Gate / 0 Extra Subsystem):** Whenever `export.py w5-export` returns `explicit_profanity_hits.total_hits > 0`, Main MUST inspect the flagged hits BEFORE handing over the publish files: either apply the novel's chosen profanity strategy (`uppercase_explicit`, `euphemism_or_pun`, `masked_asterisk`, or `equivalent_intensity` — keeping the stylistic ALL-CAPS convention strictly distinct from platform censorship-filter evasion, which ALL-CAPS does NOT guarantee) OR explicitly report the remaining exceptions directly in chat alongside the substantive W5 delivery summary (`COMMUNICATION_PROTOCOL.md` `F09`: changes made, scope, affected posted, export/posted status; never force full-batch reading or create a new gate).

### 2-Scope Surgical `POSTED` Errata (`P21` — Zero Manual Receipt Ceremony)
- **Auto-Backup, Unified Direct Override & Intentional Bulk Replace:** Whenever `guarded_patch.py apply-reader`, `bulk-replace`, or `sync-manual-edit` runs with `--ceo-override --reason "<concise reason>"` on a `POSTED` chapter, NWU automatically saves the untouched pre-edit snapshot into `novels/<novel_id>/history/posted_readers/`, syncs `CHAPTER_MAP.csv#chapter_byte_sha256`, and promotes `ADOPTED_EXTERNAL_POSTED -> NORMAL` while preserving the `adopted_external:` prefix in `notes` (NO manual JSON chat-consent receipt required). For unambiguous proper nouns/typos/fixed terms, run `guarded_patch.py bulk-replace` directly in Python (callable anytime, not locked strictly to W5); for potentially ambiguous terms, reuse existing W2/W4 classifications first before re-reading context.
- **Scope 1 (Within Active / Authorized Range):** Apply surgical line edits (`apply-reader`) or bulk replacements (`bulk-replace`) atomically via `--ceo-override --reason "..."`, refresh patched chapters (`batch.py mark-reviewed`), and export only the affected discrete chapters via `export.py w5-export --chapters 102,107,144 --publish-only --ceo-override --reason "..."` (`export_scope: "SCOPED_PUBLISH_ONLY"`, skipping redundant `FULL_Reader.txt` while preserving canonical `reader_current_sha` in `export_receipt.json`).
- **Scope 2 (Older Out-of-Range `POSTED` Chapters):** Run read-only `radar.py sweep-posted --novel <id> --pattern-file <file> [--edition <ed>] [--chapters <sel>]` (or `radar.py sweep-family --posted-history ...`) FIRST (`0` file mutations). Show the hit list and ask explicit CEO confirmation BEFORE expanding any edits into historical batches so subagents never burn tokens scanning history blindly.

### Opt-In Browser-Assisted Publishing (`P22` — Docs-Only, 0 Runtime Browser Deps)
- **Single Non-Blocking Offer:** Right after `export.py w5-export` succeeds, you may append **at most 1 short question** asking whether the user wants to use their IDE/agent's own browser tool to help publish the exported chapters.
- **If No:** User copies/pastes manually as usual (`0` extra friction).
- **If Yes (Mandatory Safeguards):**
  1. **Zero Auto-Login / Zero Credentials / Zero CAPTCHA Bypass:** User MUST log into their publishing site manually in the browser pane. NEVER ask for passwords, save credentials, or attempt to bypass CAPTCHAs/anti-bot checks.
  2. **1-Chapter Pilot First:** Upload & verify **1 chapter** first before batching remaining chapters.
  3. **Anti-Duplicate Check:** Verify the target chapter number and title do not already exist on the site before submitting (unless explicitly performing an errata edit on that chapter).
  4. **Live Verification Before `mark-posted`:** Only run `batch.py mark-posted` after verifying the published chapter is live (or confirmed by user). On any UI error, timeout, or HTTP 429 rate-limit, stop cleanly and fall back to manual copy-paste.

### Marking Chapters `POSTED` (Explicit Post-Publication Only)
After the operator/CEO confirms publication of exported chapters (never auto-inferred at export time):
```bash
python workflow/helpers/batch.py mark-posted \
  --novel <novel_id> --batch <batch_id> \
  [--range "<posted_range>" | --chapters "102,107,144"] \
  --reader <exported_reader_file> [--ceo-override --reason "<reason>"] --json
```
Under the shared novel commit lock with multi-target write-ahead intent covering `CHAPTER_MAP.csv` + `BATCH_STATE.json`: records `posted=true`, `edition_id`, `posted_reader_relpath`, and per-chapter `chapter_byte_sha256` keyed by composite **`(edition_id, canonical_chapter)`**. Re-marking an already-`POSTED` chapter with identical SHA is `NOOP` (exit `0`); differing SHA exits `5` (`CONFLICT`) unless `--ceo-override --reason "..."` is passed (archiving prior SHA evidence in `history/` and promoting `ADOPTED_EXTERNAL_POSTED -> NORMAL` while preserving `adopted_external:` in `notes`).

---

## 4. Four Mandatory W5 Safeguards

1. **Export-Only Exception (`G11`):** When CEO requests an export without content fixes, execute **zero prose edits, zero rewrites, and zero full-W4 re-scans**. Run integrity/SHA checks and `export.py w5-export` (or `w5-zip` when ZIP is requested) directly, and **do NOT re-read `RAW0.txt` when `sha256(RAW0) == sha256(Reader_CURRENT.txt)`**. When no Tier-2 rule/glossary update is warranted, close cleanly as **`NO_PROMOTION`** (`0` authority mutations, `0` redundant Independent QA calls).
2. **Zero-Ceremony & Non-Blocking:** Accept free-form CEO feedback with zero mandatory forms, zero user-supplied ticket IDs, and zero turn quotas. Running W5 or recording W6 lesson candidates / `WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W6"`) items NEVER blocks opening or progressing the next disjoint batch.
3. **`POSTED` Protection (`batch.py mark-posted` — Keyed by `(edition_id, canonical_chapter)`):**
   - `FULL Reader` exports MUST verify exact `chapter_byte_sha256` preservation for every `POSTED` chapter; exporting modified `POSTED` bytes requires explicit `--ceo-override --reason "..."`, while every non-overridden `POSTED` chapter remains byte-locked.
   - Editing (`guarded_patch.py apply-reader` / `bulk-replace` / `sync-manual-edit`), rolling back (`guarded_patch.py rollback`), mutating `POSTED` map rows (`guarded_patch.py commit-deltas`), or re-exporting a `POSTED` chapter inside `Hako` (`export.py w5-export` / `w5-zip`) is **hard-blocked (exit `5`)** unless `--ceo-override --reason "..."` is explicitly authorized by the owner.
   - If a defect is discovered in an already-`POSTED` chapter and the CEO declines override, log an errata entry in `ISSUES_AND_LESSONS.csv` and apply the correction strictly to unposted and future chapters. When the CEO authorizes fixing or exporting old `POSTED` errata, **patch/export surgically ONLY the confirmed lines and chapters** — NEVER open wide multi-chapter batches or fan out subagents to broadly re-scan old published chapters.
4. **Multi-Batch Blast Radius:** Authority improvements triggered by W5 findings (glossary, style, lore, profile) produce **successor projections for future batches only**. NWU NEVER auto-retranslates a batch that already has a bound `RAW0.txt` and NEVER mutates its frozen `SOURCE_CLEAN.txt`, `BATCH_GLOSSARY.json`, or `STYLE.yaml`.

---

## 5. Exit Criteria & Session 3 Handoff to W6

`W5` is complete ONLY when ALL conditions pass:
1. All requested CEO corrections (if any) are applied via `guarded_patch.py apply-reader` with verified `readback_sha` and reported in a `BEFORE/AFTER` Edit Traceability table.
2. `export.py w5-export` exits `0`, delivering canonical `FULL_Reader.txt` + publish output (`hako_txt` default, or `plain_txt`/`markdown`/`epub`) plus optional companion `FULL_Reader.md`/`.epub` directly into `exports/<export_id>/` via BOTH clickable `file://` IDE links AND the plain folder path (`exports/<export_id>/`), plus export receipt (`RELEASE_READY`; `POSTED` only after explicit `batch.py mark-posted`). *(Add `--out-zip` to `w5-export` if a ZIP archive is also wanted; legacy `w5-zip` writes a 2-TXT ZIP-only archive with zero loose files.)*
3. W6 lesson candidates & any queued `target_stage: "W6"` feedback items (or explicit note of zero candidates) are staged and handed off in the same **Session 3** to `workflow/stages/W6_LEARNING.md`.
4. **Max-Once `/level` Transition Nudge & Offline Update Reminder:** On the first completed batch's `W5` closeout, if `user_config/USER_PREFERENCES.json` has `adaptive_level: "beginner"` (or `guidance_level: "beginner"`), append at most 1 non-blocking line offering to switch to `standard` (or `/level off`) without mutating `NOVEL_PROFILE.json`. Similarly, when closing a batch (`batch.py close`, e.g., under `fast_publish_after_w4` or at end of W6) returns `update_reminder.should_remind == true`, append that single offline reminder line at the end of your reply (`0` network calls; never shown during `/new` or `/w2`–`/w4`).
