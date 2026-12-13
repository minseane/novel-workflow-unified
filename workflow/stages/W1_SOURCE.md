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
- **NEVER** open a production batch or promote a witness to `PRIMARY` when `source_authority_state == "UNRESOLVED"` without an explicit owner override (`--allow-unresolved-source --reason "..."`).

---

## 2. Entry Criteria & Pre-Flight Gates

0. **First-Time Novel Onboarding (`/new` Step 0 Triage & `W1 -> /new` Redirect Guard):**
   - **Step 0 Triage (`0` Disk Writes Before Gate 1):** Classify every `/new` or onboarding request first in the operator's active chat language:
     - **`Q&A`:** Operator is asking how NWU works -> summarize concisely from `START_HERE.md` (`0` disk writes).
     - **`BARE_/NEW_STOP`:** Bare `/new` or missing core intake (`Tên truyện`, `Thể loại` / optional mixins, `Ngôn ngữ`, or `Source Tổng`) -> stop and ask plainly for the missing facts before touching disk.
     - **`EXISTING_NOVEL_DISPATCH`:** Run `python workflow/helpers/batch.py init-novel --novel <novel_id> --check-only --json` (checks `novels/<novel_id>/`, `NOVEL_PROFILE.json`, `CANON_STYLE.md`, `WORKSPACE.json`, and `user_config/registered_novels.json`). If an existing novel workspace is detected, **OVERWRITE IS FORBIDDEN** (`batch.py init-novel` fails closed with exit `5`) — route immediately to: **(a)** start the next chapter batch (`W1/W2`), **(b)** ingest incremental grown source (`> max_posted_chapter`), or **(c)** enter `W5` 3-tier post-export correction/maintenance.
     - **`NEW_NOVEL`:** If `novels/<novel_id>/` does not exist yet, `NOVEL_PROFILE.json` still contains unconfigured placeholder defaults (`__NOVEL_ID__`), OR `SOURCE/ORIGINAL/` is empty/unconfigured when `W1` is called, pause `W1` lightly and run `/new` onboarding instead of guessing encoding, headings, pronouns, or W5 export format.
   - **Adaptive `/new` Onboarding (`2 Gates × 3 Tiers`, `<= 2` Normal Supplemental Turns & Environment-Aware Setup):**
     - **Universal `/new` Turn Optimization:** Turn 1 collects missing core novel facts (`Tên truyện`, `Cặp ngôn ngữ`, `Thể loại`, `Source Tổng`, adoption/options) without re-asking inherited preferences. After Turn 1, aim for **at most 2 normal supplemental turns** across ALL `/new` workflows (skip unnecessary turns when inputs are already sufficient; specialist research, source/adoption conflicts, real Gate/Stop questions, and real blockers sit outside this fast-turn ceiling; never guess mandatory fields or self-approve).
       - *Supplemental Turn 1:* Combine remaining novel intake, emerging follow-ups, and environment-appropriate workflow options. Ask IDE/environment ONLY when unknown using the phrase **"Antigravity và Gemini"** (without forcing both). Briefly explain practical benefits before asking (Gemini Tasks runs in the cloud even while PC is off and syncs back; Antigravity Remote Control controls an active PC directly, with quota governed by account rights without guaranteeing quota), then ask Gemini Tasks & Remote Control (when supported) in **1 combined turn**. **NEVER ask for Antigravity/Google account count or shared-workspace preference by default.** Ask Hako options **ONLY** if the user self-declares using Hako (for non-Hako users, only ask W5 local export / W6 convenience if unclear; W5 export and W6 remain independent of Hako and W5 closure).
       - *Supplemental Turn 2 (default when setup guidance is needed, or earlier if sufficient):* Deliver the complete tailored setup in one turn: Google Drive Desktop 2-way sync of the existing workspace folder (preserving PC path), folder naming conventions (`NWU`/`NWU_SHARED`, max 2 reminders if mismatched on Drive then accept real folder/ID), copy-paste **Variant A (PC Hybrid)** Native Skill prompt from `docs/GEMINI_TASK_USER_SKILL.md`, the standard 1-sentence optional sharing guidance for ALL Tasks setup users (*"Nếu hiện tại hoặc sau này muốn dùng thêm tài khoản Google trên Gemini Tasks, hãy chia sẻ thư mục dự án NWU đang dùng cho tài khoản đó với quyền chỉnh sửa, rồi sao chép prompt tạo Skill mẫu và gửi cho Gemini Tasks trên tài khoản đó để Gemini tạo Skill. Không cần tạo thêm thư mục hay sao chép dự án."* / EN equivalent), 3-step Antigravity Remote Control *(if chosen)*, **1 copy-paste prompt to open a separate support chat** to continue setup (no auto-egress, no extra rule/schema/Python), and ask whether to proceed with `/new` immediately. PC-only users without Tasks need no Drive/Tasks setup.
     - **Gate 1 (Intake & Discovery — `0` Disk Writes):** Classify the onboarding tier from the operator's inputs:
       1. *Tier 1 — Quick (`/new` clean single source):* 1 raw file, straightforward genre -> `probe-source` + stratified head/middle/tail sample -> present concise configuration card (`default_w3_lane`: `external_tbl` or `agent_direct`, `primary_genre` + optional `<= 2 secondary_mixins` resolved with `user_config/presets/genres/` > `presets/genres/`, W5 export format, Batch 1 range).
       2. *Tier 2 — Standard (Multi-witness / Hybrid / Custom Style):* Multiple witnesses, hybrid genres, or nuanced pronoun hierarchy -> stratified probe + `batch.py preset-list` (or `batch.py preset-scaffold --slug <slug> --scope user` for reusable personal style) -> single focused `grilling` gate.
       3. *Tier 3 — Complex / Project Adoption (Ongoing Translation Imported Mid-Way):* Operator already translated/published chapters outside NWU (existing source, old translations, old glossary/style/rules/skills, or arbitrary `.json`/`.xml` glossaries & continuity/character/pronoun/lore exports) -> run read-only `python workflow/helpers/batch.py scan-adoption-inputs --paths <path1> <path2> --json` to classify files into 4 buckets (`ADOPT`, `CONFLICT_REVIEW`, `QUARANTINE_REFERENCE`, `DISCARD_NOISE`) and emit `mapping_targets` routing legacy `.json`/`.xml` data strictly into existing `MASTER_GLOSSARY.json`, `CANON_STYLE.md` (`S01` `Chapter Range` matrix), and `DOMAIN_ERRORS_AND_LORE.md` (**zero parallel Character DB / Continuity Pack / RTAS**). **Distinguish translated-but-unpublished drafts (`translated_draft_candidate`) from truly published chapters (`posted_chapters_candidate`)** — NEVER default all old translations to `ADOPTED_EXTERNAL_POSTED`; lock `ADOPTED_EXTERNAL_POSTED` ONLY for chapters the operator confirms were already published externally, and emit a verified `adoption_manifest.json` receipt.
     - **Gate 2 (Atomic Initialization & Snapshot Seal):** After operator approval at Gate 1:
       - Run `python workflow/helpers/batch.py init-novel --novel <novel_id> --title "<display_title>" [--primary-genre <slug>] [--secondary-mixin <slug>] [--default-w3-lane <external_tbl|agent_direct>] [--post-w4-mode <mode>] [--publish-format <fmt>] [--reader-format <fmt>] [--source-input-format <fmt>] --json`. This automatically copies `novels/_template/` and seals a **reproducible preset snapshot** at `novels/<novel_id>/staging/seeded_preset_snapshot/` plus `preset_snapshot_sha256` inside `NOVEL_PROFILE.json` (`Zero Live-Link`).
       - For Tier 3 Project Adoption, commit the initial adopted chapters (`ADOPTED_EXTERNAL_POSTED`), seeded glossary, and style baseline once on the brand-new novel (`ACTIVE_BATCHES == []`, `authority_version == 1`, empty `history/deltas/`) via `python workflow/helpers/guarded_patch.py commit-deltas --novel <novel_id> --stage-context new-adoption --adoption-receipt <adoption_manifest.json> --deltas <staged_adoption_deltas.jsonl> --json` (idempotent on crash-retry via `history/adoption_consumed.json`; hard-blocked on any mature novel).
       - For standard new novels, keep `MASTER_GLOSSARY.json` at `terms: []` (glossary mining belongs strictly inside `W2`), configure `NOVEL_PROFILE.json` (`effective_config` hygiene rules enforce `<= 200` chars & non-dialogue opener guards), and share a concise Quick-Start.
   - Accept the operator's **Source Tổng** (whole current raw file, no manual pre-splitting; `.epub` `<hr>` scene breaks preserved as `***` via `batch.py convert-source`) inside `SOURCE/ORIGINAL/` (and optional comparison editions in `SOURCE/WITNESSES/`). Run `python workflow/helpers/batch.py probe-source --source <source_file> [--source-encoding <enc>] --json` (which also reports `zh_hygiene_noise_line_count` and `two_in_one_marker_count`) before Gate 1 approval. For Cloud/Hybrid workspaces after approved `/new` init (zero extra setup questions, zero bulk migration, keeping `SOURCE/ORIGINAL/` immutable), automatically prepare partitioned source parts (`100` chapters + `8 MB` cap per part) via `batch.py split-source --source <source_file> --novel <id> --out-dir novels/<id>/staging/source_parts --chapters-per-part 100 --max-part-mb 8 --json`; before `check-source` (PC-only or Cloud), extract exact batch slices via `batch.py split-source --source <source_file> --novel <id> --range "<expr>" --out novels/<id>/batches/<batch_id>/staging/batch_source.txt --json`. For rare single Drive files exceeding the `10 MB` connector cap, use the **Original Drive Link Fallback**: ask the user to download directly from the original Drive link (or split locally) and attach/upload the exact part instead of using external APIs.
   - **Adaptive Multi-Wave Scaling (No Rigid 1-Wave Box):** Standard short/clean novels run `W1 + W2` in 1 smooth Wave; multi-thousand-chapter, multi-witness (`WITNESSES`), or complex hybrid-genre novels MAY split `W1` recon across multiple Waves (`probe -> stratified sampling -> witness/false-heading audit -> Gate W1`) before advancing to `W2`.
   - **4-Layer Separation (`Q4` Zero Schema Expansion), Durable Tool Decisions & Cloud `Data-Egress Gate`:** Keep storage strictly separated across 4 layers: *(1) User Preferences* in git-ignored `user_config/USER_PREFERENCES.json` (`lang_proficiency`, `session_habit`, `host_environment` baseline, `external_ai_*`, `onboarding_env_captured`, `tool_decisions` via `batch.py prefs-set --tool-decision <tool>=<allow|global_never|project_only|defer>` including aliases `gemini-tasks` & `antigravity-remote-control` — **ZERO communication-level or account-count fields, ZERO new schema/prefs-set flags**, inherited 100% on `/new 2+` unless user initiates a change); *(2) Active Runtime Host* detected per session (never assume saved `host_environment` proves live PC vs Cloud runtime); *(3) Drive Ownership & Permissions* cached in-session from native metadata (`owner`, `capabilities.canEdit`/`canAddChildren`; **NEVER persist ACL in `USER_PREFERENCES.json`**, **NEVER trust `readOnly`**, never infer ACL from folder name or account count); *(4) Tool Choice vs Egress Consent* (`tool_decisions` != per-novel Group `D` `Data-Egress Gate` consent via `integrity.py check-egress-consent --write-binding` != Gemini UI tool approval). Keep `SOURCE/` **100% offline by default**; on confirmed `AUTH_EXPIRED` only, run `nlm auth refresh --http-only` once -> `nlm login --check` (zero keepalive).
1. **Novel Profile Exists:** `novels/<novel_id>/NOVEL_PROFILE.json` is populated for the target novel (`source_encoding`, `source_eol`, `trailing_eol`, `blank_line_policy`, `coord_mode`, `chapter_heading_regex`, `false_heading_guards[]`).
2. **Bridge Guard (Code-Gated, Exit `3`):**
   ```bash
   python workflow/helpers/integrity.py bridge-guard --novel <novel_id> [--edition <edition_id>] [--range "<raw_range>"] [--allow-unresolved-source --reason "<reason>"] --json
   ```
   - Standalone pre-check (also enforced atomically inside `batch.py start` under the shared novel lock): blocks batch initialization or `SOURCE/WITNESSES/` promotion if `source_authority_state == "UNRESOLVED"` and no explicit owner override (`--allow-unresolved-source --reason "..."`) is supplied.
3. **Flexible Range Normalization & Tier-1 Batch Lock:**
   ```bash
   python workflow/helpers/batch.py parse-range --expr "<raw_range>" --json
   python workflow/helpers/batch.py start --novel <novel_id> --range "<raw_range>" [--edition <edition_id>] [--w3-lane <external_tbl|agent_direct>] --session <session_id> [--allow-unresolved-source --reason "<reason>"] --json
   ```
   - Normalizes flexible inputs (`201-300`, `c201-300`, `chương 201-300`, `C201_300`) into canonical inclusive `C201_300` (`start <= end`).
   - Under the shared novel commit lock (recovering any pending multi-target write-ahead intent first, exit `4` if busy): enforces Bridge Guard atomically, checks the zero-network offline update reminder fail-open before opening when no other batch is active (if `update_reminder.should_remind == true`, append the 1-line non-blocking `/upgrade` suggestion at the end of the reply — NEVER remind during `/new` or `W2–W4`), derives canonical `batch_id` (`C201_300` or `<edition_id>__C201_300` when the novel tracks `> 1` edition), rejects **any** inclusive range overlap for `(novel_id, edition_id)` OR duplicate canonical directory `batches/<batch_id>/` in `ACTIVE_BATCHES.json`, assigns `slot_generation` + `session_id`, and transactionally creates the slot, `BATCH_STATE.json` (tracking `reserved_range`, `active_chapters`, `releasable_chapters`, `authority_version`, `seen_system_rules_version`), and `deliveries/authority_snapshot_at_start.json` (SHA-256 + composite `(edition_id, canonical_chapter)` and merge-key/chapter-link index across all 7 Tier-2 files).

---

## 3. Execution Procedure

### Step 1 — Profile-Driven Source Cleaning & Lossless Encoding Check
Run deterministic source verification and chapter map build:
```bash
python workflow/helpers/batch.py check-source \
  --novel <novel_id> --batch <batch_id> \
  --source <source_file_path> [--source-encoding <enc>] --build-map [--exclude-chapters "<expr>" --reason "<reason>"] --json
```
- **Lossless Transcode (`GB18030 -> UTF-8`):** Verifies zero replacement characters (`0 \ufffd`). Any I/O or decode/transcode loss fails closed with **exit `6`**; decoded data failing W1 format/map/`BODY_MISSING` gates fails with **exit `3`**.
- **Honest Source Volume Stats (`F07`):** Both `batch.py probe-source` and `batch.py check-source` emit `volume_stats` + `chapter_char_stats` (`total_chapters`, `min/median/p90/max` chars/chapter, `length_class`, `mixed_length_warning`, pure-stdlib char counts — never conflating Han/CJK chars with words or tokens) to size subsequent waves without hardcoded chapter-count guesses.
- **Profile Format Enforcement:** Validates `source_eol`, `trailing_eol`, `blank_line_policy`, `coord_mode`, and `chapter_heading_regex` strictly from `NOVEL_PROFILE.json`.
- **Staged Chapter Map Delta (No Direct Tier-2 Mutation):** When `--build-map` is set, emits a staged delta (`batches/<batch_id>/staging/chapter_map_delta.jsonl`, keyed by composite **`(edition_id, canonical_chapter)`**) for atomic commit via `guarded_patch.py commit-deltas` (use `--check-only` to dry-run validation read-only with `0` disk writes when needed), and writes derived clean output to `batches/<batch_id>/SOURCE_CLEAN.txt`. Updates `active_chapters` = `reserved_range` minus any chapters excluded via explicit `--exclude-chapters "<expr>" --reason "<reason>"`.

### Step 2 — Mandatory `TITLE_ONLY` vs `BODY_MISSING` Classification
Every low-content or empty chapter detected by `check-source` MUST be classified with witness/source evidence (when multi-witness anomalies trigger `RC-01`, consult [presets/RARE_CASE_INDEX.md](../../presets/RARE_CASE_INDEX.md)):
- **`TITLE_ONLY`:** Confirmed author-intentional interlude, part divider, or title-only chapter in the primary edition (corroborated by witness/context). Record classification and rationale in the staged `CHAPTER_MAP.csv` delta `status`/`notes`.
- **`BODY_MISSING`:** Missing, truncated, scraper-corrupted chapter body, or **short unquoted CN VIP/anti-piracy paywall stub** (`batch.py check-source` auto-classifies unquoted `<= 200`-CJK stubs matching VIP paywall boilerplate as `BODY_MISSING` **before** `NORMAL` and **before** `prior_excluded` restore, while preserving character dialogue mentioning `"VIP"` and legitimate short chapters; never write paywall-bypass or crawling code — process only legal operator-supplied witnesses `R13-05`).
  - **Hard Blocker (Exit `3`):** `batch.py check-source` blocks `W1 -> W2` transition if **any** `BODY_MISSING` chapter in `active_chapters` remains unaddressed.
  - **Only 2 Valid Resolutions:**
    1. Restore the missing body from a verified **matching edition** (stored immutably in `SOURCE/WITNESSES/`, merged into `SOURCE/CORRECTED/`, re-projected into `SOURCE_CLEAN.txt`), then re-run `check-source` to confirm exit `0`.
    2. Obtain an explicit owner exclusion decision and pass `--exclude-chapters "<expr>" --reason "<reason>"` (removing those chapters from `active_chapters` and `releasable_chapters` while preserving `reserved_range`).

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
For large batches or noisy source scans, Main Orchestrator may dispatch `workflow/subagents/w1-source-auditor.md` (`depth = 1`, `Model: "inherit"`) using `workflow/WORK_ORDER_TEMPLATE.md` to inspect anomalies, `TITLE_ONLY` vs `BODY_MISSING` evidence, and false-heading candidates in staging JSONL. Before reusing an active auditor across multiple source slices, check `python -B nwu.py context-budget --json` (`Warm Reuse | Shrink Window | Handoff + Rotate | Parallel Cold`, avoiding idle-cache decay or post-compaction thrash on heavy new slices). Main remains the sole canonical writer.

---

## 4. Mandatory `grilling` at W1 CEO Gate (`F07` Single-Turn Setup & `F09` Substantive Chat Report)

Before advancing from `W1` to `W2`, Main Orchestrator MUST invoke **`grilling`** with the CEO whenever any anomaly, edition/witness question, `TITLE_ONLY` vs `BODY_MISSING` call, false-heading guard, or chapter-index offset exists (and to confirm the final clean batch scope, W3 lane, and Independent QA toggle in one concise turn):
- Present exact chapter IDs, `volume_stats` (`min/median/p90/max` chars/chapter, `length_class`, `mixed_length_warning`), byte/line counts, `SOURCE/WITNESSES/` comparisons, and `check-source` exit status directly in chat (`COMMUNICATION_PROTOCOL.md` `F09`).
- Confirm **W3 lane** (`external_tbl` vs `agent_direct`) and **Independent QA W4+W6 (`--independent-qa on|off|auto`, `ON` default in `full_mode`, forced `OFF` in `light_mode` with fail-closed `LIGHT_MODE_INDEPENDENT_QA_CONFLICT` if paired with `--independent-qa on`)** in the same turn, offering optional scoped defaults via `batch.py prefs-set --scope workspace|novel [--novel <id>] --default-independent-qa on|off --no-ask-lane on|off --no-ask-qa on|off` (`0` `authority_version` bump).
- For every decision item, follow `COMMUNICATION_PROTOCOL.md` (clear human-first explanation in the operator's active chat language; calibrate CJK source glossing to `lang_proficiency` without reducing business rationale; preserve `PROJECT QUALITY OVER PLEASING`) and present **concrete options** plus one labeled **`[Recommended Default]` (`[Mặc định khuyến nghị]`)** grounded in reader experience and source fidelity.
- If a Tier-2 delta commit returns `CONFLICT` (exit `5`) or `LOCK_BUSY` (exit `4`), confirm the `msvcrt` lock is already released before running `grilling`.

---

## 5. Exit Criteria & Session 1 Handoff to W2

`W1` is complete ONLY when ALL conditions pass:
1. `integrity.py bridge-guard` exits `0`.
2. `batch.py check-source` exits `0` (`0 \ufffd`, profile format compliant, 0 unclassified chapters, 0 unresolved `BODY_MISSING` without restored matching-edition body or `--exclude-chapters --reason`).
3. `batches/<batch_id>/SOURCE_CLEAN.txt` exists and its SHA-256 is recorded in `BATCH_STATE.json` (`integrity.py sha256`).
4. Any Tier-2 updates (`CHAPTER_MAP.csv`, `NOVEL_PROFILE.json`, `DOMAIN_ERRORS_AND_LORE.md`) are committed atomically via `guarded_patch.py commit-deltas`.
5. W1 CEO Gate approved via `grilling` (in the operator's active chat language).
6. Any mid-run operator workflow/source observations raised during `W1` are appended to `batches/<batch_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"`, `status: "PENDING"`).
7. **Handoff to W2 (same Session 1):** Pass `batch_id`, `SOURCE_CLEAN.txt` clickable `file://` link + plain path + SHA-256, `CHAPTER_MAP.csv` range summary, and any new parser/lore notes directly into `workflow/stages/W2_TERMINOLOGY.md`.
