# Stage Contract: W2 — Zero-Omission Terminology, Style Projection & 3-File Delivery

- **Primary Owner JOBs:** `JOB2_TERMINOLOGY` + `JOB4_FILE_OPS`
- **Session Cadence:** Session 1 (immediately following `W1`, ending with handoff to either **Lane A external TBL** or **Lane B `W3_DIRECT`**)
- **Mandatory NWU Skills:** `.agents/skills/nwu-terminology/SKILL.md`, `.agents/skills/nwu-file-integrity/SKILL.md`
- **Preferred-Host Global Skills *(Fallback: Core Contracts)*:** `glossary-forge`, `zh-vi-novel-translation`, `grilling` (mandatory at W2 CEO Gate), `verification-before-completion`
- **Core Helpers:** `workflow/helpers/batch.py`, `workflow/helpers/guarded_patch.py`, `workflow/helpers/integrity.py`

---

## 1. Purpose & Hard Prohibitions

**Purpose:** Produce a zero-omission, polysemy-safe `BATCH_GLOSSARY.json`, a clean single-key `STYLE.yaml`, a structured `W4_WATCHLIST`, verified Tier-2 authority lineage, and **an unwrapped folder containing exactly 3 verified files** (`deliveries/<delivery_id>/`; `--out-zip` optional) ready for the external TBL translation tool.

**Hard Prohibitions:**
- **NEVER** stall recurring batch terms in indefinite `HOLD` paralysis — route every polysemous term deterministically through the 3-Branch policy.
- **NEVER** inject SHA-256 digests, issue IDs, changelogs, file paths, or GUI/workflow metadata into `STYLE.yaml` or `BATCH_GLOSSARY.json`.
- **NEVER** violate or silently overwrite any `ceo_lock` term.
- **NEVER** auto-set `GUI_IMPORTED = true` (keep `FILE_READY`, `BATCH_EFFECTIVE`, and `GUI_IMPORTED` strictly distinct).
- **NEVER** draft raw translations, wrap the external TBL tool, or alter its configuration.

---

## 2. Entry Criteria

1. `W1` exit gate passed (`batch.py check-source` exit `0`) and `batches/<batch_id>/SOURCE_CLEAN.txt` SHA-256 is pinned in `BATCH_STATE.json`.
2. Tier-2 authority files are readable (`MASTER_GLOSSARY.json`, `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, `NEGATIVE_KEEP.jsonl`).
3. Latest approved previous-batch `Reader` for the same novel/edition (if one exists) is located for continuity mining.

---

## 3. Execution Procedure

### Step 1 — Zero-Omission Term Mining (4 Mandatory Inputs + Cold-Start Path)
Mine every character name, faction, location, title, item, skill, system label, and recurring proper noun across all applicable sources:
- **Cold-Start Branch (New Novel / Batch 1):** When `MASTER_GLOSSARY.json` has `terms: []` and no prior approved `Reader` exists for the novel, skip empty Master/previous-Reader lookups without blocking and bootstrap `MASTER_GLOSSARY.json` + `BATCH_GLOSSARY.json` directly from `100% SOURCE_CLEAN.txt` + `batch.py pending-terms` (+ contextual web verification when needed) and the W2 CEO Gate.
- **Returning Novel Inputs (All 4):**
  1. `novels/<novel_id>/MASTER_GLOSSARY.json` (all existing locked/active terms & aliases).
  2. Latest approved previous-batch `Reader` (continuity names, locked **pair-wise pronoun matrices `speaker <-> listener`**, and previously normalized terms not yet synced).
  3. **100% of the new `batches/<batch_id>/SOURCE_CLEAN.txt`** (full batch range, zero skipped chapters).
  4. Deterministic recurring-term pre-scan:
   ```bash
   python workflow/helpers/batch.py pending-terms \
     --novel <novel_id> --batch <batch_id> \
     --source-clean novels/<novel_id>/batches/<batch_id>/SOURCE_CLEAN.txt \
     --out novels/<novel_id>/batches/<batch_id>/staging/pending_terms.json --json
   ```
- **Adaptive Pre-Dispatch Allocation, Wave Handoff & Grouped Costly Research (`E05` — Avoid Duplicate Work BEFORE Dispatch):**
  - Choose the cheapest adequate topology (no fixed worker count or rigid quorum; adapt flexibly to runtime, context budget, volume, and risk):
    1. *Small / low-quota batch:* Run **Main-only** or **1 continuous worker** across windows (zero inter-agent duplication).
    2. *Q3 Workload-Aware Warm-Reuse & Context-Budget Guard (Flexible, Compact JSON):* Instead of spawning a cold `w2-glossary-miner` per window blindly, weigh prompt composition using `python -B nwu.py context-budget --sessions ... --json` (`Warm Reuse | Shrink Window | Handoff + Rotate | Parallel Cold`, never hardcoding fixed chapter counts, worker counts, or cache TTL constants): prefer warm reuse via `send_message` (pipelined without idle gaps) when the shared static prefix (`Role Brief + W2_TERMINOLOGY.md + CANON_STYLE.md + W2_SHARED_GLOBAL_TERMS_<sha12>.json`, serialized as **Compact 1-Record-Per-Line JSON** with `maxLine < 1 KB`) dominates prompt volume and context stays healthy, while preferring **medium cold windows** for independent source scans when prior-window prose would bloat re-prefill. Apply the **3-Branch Post-Compaction Rule** (finish in-progress via `RESUME FIRST`; prefer `Handoff + Rotate` before a heavy new full-text window; allow reuse on lightweight decision-anchored follow-ups) and never conflate `cache_hit %` with total tokens or opaque provider quota. Run read-only `batch.py reduce-staging --stage w2 --inputs <file> --check-only --json` (`SCHEMA_AND_STRUCTURAL_ONLY_NOT_SEMANTIC_PASS`) to verify staging schema/pins/`TASK_RESULT`/`tool_obligations` (write worker JSONL inside `staging/<window_id>/` beside `slice_manifest.json` with canonical 1-line JSON `{"record_type":"task_result","work_order_id":"WO_...","role":"w2-glossary-miner","status":"DONE","covered_scope":"..."}`) and inspect any emitted `w2_pipe_slash_alias_warnings` before reducing.
    3. *Recurring-overlap batch:* Run **Adaptive Waves** — dispatch Wave 1 -> run deterministic `batch.py reduce-staging --stage w2 --inputs ... --out staging/w2_wave1_reduced.json --json` -> pass `--provisional staging/w2_wave1_reduced.json` into subsequent waves via `batch.py slice-window --mode w2-source [--shared-global] --provisional <file>`. Later waves receive ONLY source-matched compact provisional entries (`PROVISIONAL_WAVE_TERMS_slice.json`, tagged `PROVISIONAL_READ_ONLY_NOT_CEO_LOCK`), skipping redundant research on unchanged terms while STILL reading 100% of their chapters and flagging any new sense, era, alias conflict, or exception!
    4. *Discovery-First + Grouped Resolution (even within parallel windows):* Parallel `w2-glossary-miner` workers emit compact local witnesses (`term_cn`, `chapters`, `anchor_quote`, cheap obvious proposal) and mark expensive/uncertain web or IP canon lookups `"needs_research": true` instead of duplicating web searches across windows. After `batch.py reduce-staging --stage w2` buckets all `needs_research` items into unique entity/IP groups preserving every window witness, Main (or disjoint group owners) resolves each compatible group **ONCE**.
  - **Compact Slicing & Strict 3-State Separation:** `batch.py slice-window --mode w2-source [--shared-global] [--provisional <file>]` emits compact high-signal `MASTER_GLOSSARY_slice.json` (`glossary-query` serves full notes/witness on demand), previous `Reader` excerpt (`NO_APPROVED_PREDECESSOR` | `APPROVED_EXCERPT` | fail-closed `INVALID_PREDECESSOR_STATE`), and `slice_manifest.json` SHA-256. Keep **(a) Coverage (`covered_scope[]`)**, **(b) Provisional Wave Handoff (`PROVISIONAL_READ_ONLY_NOT_CEO_LOCK`)**, and **(c) Canonical Approval (`W2 CEO Gate`)** strictly distinct. Confirmation discipline: 1 authoritative witness suffices for routine terms, 2 independent checks on ambiguity, 3+ only on real conflict/high stakes — NEVER majority-vote over canon or `ceo_lock`.
  - **`RESUME FIRST — RE-DISPATCH LAST`:** Reconcile shared pronouns, polysemy branches, and `STYLE.yaml` / `BATCH_GLOSSARY.json` on Main (Semantic Dependency Barrier). If quota/429 or compaction interrupts W2 workers or external CLIs, reconcile **(1) native runtime sessions -> (2) read-only transcripts -> (3) valid staging JSONL** and resume existing handles in-place — never re-mine already-covered windows.
- **Hybrid Genre Mixins Empirical Gate & `Cold-Shelf On-Demand Reference` (`W2 -> W3_DIRECT` Shift-Left):** When `NOVEL_PROFILE.json` declares optional `secondary_mixins[]` (e.g., *Tiên hiệp + Hệ thống*, *Đô thị + Pháp y/Hình sự*, *Lịch sử + Khoa kỹ*), or when a new batch arc enters an unfamiliar genre/etiquette/technical register at chapter 400+, perform a **read-only Cold-Shelf lookup** in `user_config/presets/genres/` (if present), `presets/genres/`, and `.agents/skills/nwu-direct-translate/references/zh-vi-shift-left.md` right inside **`W2`** (so traps are prevented upfront before translation in Lane A or `W3_DIRECT` instead of waiting for `W4`!). Still obey the **Empirical Gate**: **never** project speculative or zero-hit preset/mixin rules into `BATCH_GLOSSARY.json` or `STYLE.yaml` unless attested in the active batch's `SOURCE_CLEAN.txt`.
- **Conditional Web Verification & Opt-in `NotebookLM CLI` (`nlm`) Per-Novel Source Tổng & Public Wiki Query:** For official IP/lore names, historical allusions, internet slang, or Latin/foreign borrowings where canon rendering is uncertain, run web search (`search_web` or browser tool) using minimal disambiguating query terms + short generic context keywords (never paste raw private manuscript paragraphs into public web search engines). When `nlm` is installed AND the operator explicitly approved per-novel Cloud upload via the **`Data-Egress Gate`** (never auto-login or silently upload `SOURCE/`), you may query a dedicated novel notebook (`nlm query notebook <nb_id> "<question>" --json`) to look up scattered minor characters, pronouns, or worldbuilding across multi-thousand-chapter `Source Tổng` + approved public Wiki URLs without bloating ADE context; for `Source Tổng` exceeding NotebookLM's `~500k`-word per-source limit, split clean source into `~300–500`-chapter temporary files under `novels/<novel_id>/staging/nlm_chunks/` before `nlm source add --wait`, verify `source_sha256` against cached entries in git-ignored `novels/<novel_id>/staging/nlm_binding.json` so identical chunks are never uploaded twice (idempotency guard), and proceed cleanly with Python stdlib + `search_web` if `nlm` is absent, unauthenticated, or declined.

### Step 2 — W2 Anti-Paralysis & 3-Branch Polysemy Routing
Every term occurring in `SOURCE_CLEAN.txt` MUST be routed decisively — never leave recurring batch terms trapped in endless `HOLD`:

| Branch | Criteria | `BATCH_GLOSSARY.json` | `MASTER_GLOSSARY.json` | `STYLE.yaml` & `W4_WATCHLIST` |
|---|---|---|---|---|
| **Branch A** *(Unambiguous)* | Single-sense proper noun, unique title, or technical term with negligible collision with ordinary vocabulary. | **Include** exact mapping. | **Store** canonical entry + scope/lock. | No `W4_WATCHLIST` entry required. |
| **Branch B** *(Predominantly Proper Noun)* | Primarily a proper noun in this batch, with occasional ordinary-word occurrences. | **Include** proper-noun mapping. | **Store** full `senses[]` (proper + ordinary). | **Add to `W4_WATCHLIST` (`branch: "B"`)** so W4 catches any over-applied ordinary-sense hits. |
| **Branch C** *(High-Collision Short Form)* | Short form frequently collides with common everyday words (forcing a global mapping would corrupt prose). | **Omit short form**; **include unambiguous longer compound forms** (longest-match safety). | **Store** full `senses[]` (short form + compounds + ordinary meanings). | Add concise disambiguation note in `STYLE.yaml` if effective **AND add to `W4_WATCHLIST` (`branch: "C"`)** so W4 catches missed proper-noun contexts. |

#### `W4_WATCHLIST` 4-Field Schema (Mandatory & Code-Validated)
Every `W4_WATCHLIST` entry recorded in the delivery receipt MUST contain exactly these 4 fields:
```json
{
  "term_cn": "<exact source CJK term>",
  "branch": "B",
  "expected_target": "<canonical Vietnamese target for proper/special sense>",
  "ordinary_senses_note": "<concise note on competing ordinary senses to verify in W4>"
}
```
*(Valid `branch` values: `"B"` or `"C"` only.)*

### Step 3 — Zero-Hit Policy & TBL-Verified `BATCH_GLOSSARY.json` Projection (Gate `G5b`)
- Any term in `MASTER_GLOSSARY.json` with **0 occurrences** in the batch's `SOURCE_CLEAN.txt` MUST be **omitted** from `BATCH_GLOSSARY.json` (keeps translator prompt compact and reduces false-positive interference).
- Zero-hit terms MUST remain **retained intact** in `MASTER_GLOSSARY.json` for future batches.
- **Gate `G5b` TBL v1.9.2 Projection Rules (`BATCH_GLOSSARY.schema.json`):**
  - Keep filename `BATCH_GLOSSARY.json` and strict zero-metadata root/entry objects (`additionalProperties: false`).
  - Project `MASTER_GLOSSARY.category` (`<domain>.<type>`) cleanly into TBL's flat semantic dropdown (`character`, `location`, `organization`, `item`, `skill`, `title`, `creature`, `event`, `term`, `other`) — never emit workflow/scope/lock tags.
  - Project same-identity active `source_variants[]` using TBL-native pipe syntax (`SourceA|SourceB`, non-empty unique segments; reject cross-entry duplicate source variants). **Pipe Hygiene (`Same Entity Only`):** `|` MUST join surface aliases/abbreviations of the **exact same canonical entity** — NEVER bundle two distinct characters, items, skills, or locations onto a single pipe-joined row.
  - Emit optional lowercase `"gender"` (`"male" | "female" | "neutral"`) ONLY when `MASTER_GLOSSARY.gender` is known; omit `"gender"` when `"unknown"` or `"not_applicable"` (never emit capitalized `"Gender"` or `"Male"`).
  - Preserve every `ceo_lock` term's locked Vietnamese `target` value without emitting any `ceo_lock` metadata field.

### Step 4 — Single-Key `STYLE.yaml` Projection
Project active rules from `CANON_STYLE.md` into `batches/<batch_id>/STYLE.yaml`:
- **Exact Structure:** Exactly **1 top-level key** (`translation: |-`) and **0 level-2 YAML keys**.
- **High-Signal Content Only:** Narrator voice, **explicit pair-wise pronoun locks (`speaker <-> listener` + `Chapter Range` milestones + allowed shift triggers from `CANON_STYLE.md#S01`)**, naming register, **Slang & Profanity Fidelity policy (`WP-4`: project `profanity_policy` from `NOVEL_PROFILE.json` / `CANON_STYLE.md`, specifying `natural_strong | euphemized | uppercase_explicit | raw_faithful`, clearly distinguishing Vietnamese stylistic ALL-CAPS convention from any platform-filter guarantee, and ensuring raw internet slang/homophones like `J8`/`jer`/`草`/`你M` are translated contextually in register rather than frozen blindly inside `NEGATIVE_KEEP.jsonl`)**, and concrete **`BEFORE (wrong) -> AFTER (right)`** examples that genuinely reduce translator mistakes.
- **Prohibited Tokens:** Zero SHA-256 digests, zero issue IDs, zero changelogs, zero file paths, zero GUI/workflow instructions.
- **Anti-Bloat Rule:** Do not keep expanding `STYLE.yaml` for rules the external translator repeatedly ignores; log those patterns in `DOMAIN_ERRORS_AND_LORE.md` for W4 radar instead.

### Step 5 — W2 Independent Pre-Gate, LinguaGacha `term-locus-delta` & Mandatory `grilling` at W2 CEO Gate
- **W2 Independent Pre-Gate & Exact Locus Delta:** For high-risk, new-arc, or heavy-terminology batches, run a compact fresh-context **W2 Independent Pre-Gate** spot-checking `BATCH_GLOSSARY.json`, `STYLE.yaml`, and `batch.py term-locus-delta` (exact LinguaGacha/adapter term-locus delta & alias parity) before locking. Enforce neutral research firewall + volatile-fact reverify on external web/lore lookups and Selection-to-Execution `tool_obligations` / `tool_receipts` inside `WORK_ORDER` / `TASK_RESULT`.
- Before committing Tier-2 deltas or running delivery verification, invoke **`grilling`** with the operator, calibrating CJK explanation depth to `user_config/USER_PREFERENCES.json#lang_proficiency` (`auto`/`none` -> unpack literal/contextual Chinese meaning clearly in the operator's active chat language; `strong` -> present original + concise options side-by-side; always preserving `Language-Mirroring` and `PROJECT QUALITY OVER PLEASING`) and presenting **two clearly separated views**:
1. **Full Proposed Glossary & Style Delta Table (`render-gate-report --stage w2`):** Use `batch.py render-gate-report` when presenting large W2 delta reports (`100%` ID coverage, verbatim `|` / newline fidelity, zero fake `BEFORE/AFTER` on `UNCHANGED`, SHA manifest + `ack_snapshot_sha256`). All new/modified terms show `term_cn`, proposed Vietnamese target, `Branch (A/B/C)`, occurrence count, and `BEFORE/AFTER` traceability for any changed canon entry.
2. **Hard / Ambiguous / Lock-Adjacent Terms (Separated):** All Branch B & C polysemy calls, `ceo_lock` candidates, multi-sense lore/slang terms, and alias conflicts — each with concrete options and one labeled **`[Recommended Default]` (`[Mặc định khuyến nghị]`)** grounded in reader experience.

### Step 6 — Tier-2 Commit, Lineage Binding & 3-File Delivery Verification (`JOB4_FILE_OPS`)
1. Stage approved `MASTER_GLOSSARY.json`, `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, and `NEGATIVE_KEEP.jsonl` updates into `batches/<batch_id>/staging/novel_deltas.jsonl`, optionally preview read-only via `--check-only` (`0` disk writes / `0` locks), and commit atomically:
   ```bash
   python workflow/helpers/guarded_patch.py commit-deltas \
     --novel <novel_id> --batch <batch_id> \
     --deltas novels/<novel_id>/batches/<batch_id>/staging/novel_deltas.jsonl --json
   ```
   *(If exit `4` `LOCK_BUSY` or exit `5` `CONFLICT`, lock is already released — resolve via `grilling` before retrying.)*
2. Queue any mid-run operator workflow/style/raw-source notes raised during `W2` into `batches/<batch_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"`, `status: "PENDING"`).
3. Write `batches/<batch_id>/deliveries/<delivery_id>_receipt.json` binding complete lineage:
   - `lineage_proven: true`
   - `master_version`
   - `master_sha256`
   - `projection_version`
   - `export_mapping` (exact mapping of projected files and counts)
   - `w4_watchlist[]` (conforming to the 4-field schema)
4. Verify and write the **3 unwrapped delivery files** (`SOURCE_CLEAN.txt`, `BATCH_GLOSSARY.json`, `STYLE.yaml`) directly inside `batches/<batch_id>/deliveries/<delivery_id>/` (pass `--out-zip <w2_zip_path>` ONLY when a ZIP archive is explicitly requested; `verify-w2-zip` remains supported for pre-built ZIP verification):
   ```bash
   python workflow/helpers/integrity.py verify-w2-delivery \
     --novel <novel_id> --batch <batch_id> \
     --out-dir novels/<novel_id>/batches/<batch_id>/deliveries/<delivery_id> \
     --delivery-receipt novels/<novel_id>/batches/<batch_id>/deliveries/<delivery_id>_receipt.json \
     --w2-decisions novels/<novel_id>/batches/<batch_id>/staging/w2_decisions.json --json
   ```
   Verifies single-key `STYLE.yaml` (`translation` only, 0 level-2 keys, 0 banned tokens), `BATCH_GLOSSARY.json` schema + `ceo_lock` + zero banned workflow/SHA metadata, **`lineage_proven == true` + live `master_sha256` inside `--delivery-receipt`**, and **set completeness** against `--w2-decisions` (all approved Branch B/C terms present in 4-field `w4_watchlist[]`; all Branch C short forms absent from `BATCH_GLOSSARY.json`), writes exact byte-verified copies into `--out-dir` (plus optional CRC-verified `--out-zip`), and marks receipt `verified_pass: true`.

---

## 4. Exit Criteria & Dual-Lane Handoff (`Lane A External TBL` OR `Lane B W3_DIRECT`)

`W2` is complete ONLY when ALL conditions pass:
1. W2 CEO Gate approved via `grilling`.
2. Tier-2 deltas committed cleanly (`guarded_patch.py commit-deltas` exit `0`).
3. `integrity.py verify-w2-delivery` exits `0` (add `--out-zip <w2_zip_path>` if the operator also requests a ZIP archive; `verify-w2-zip` checks a pre-built ZIP only and does not create loose delivery files).
4. Batch status recorded honestly as `FILE_READY` / `BATCH_EFFECTIVE` (NEVER `GUI_IMPORTED = true`).
5. **Dual-Lane Session 1 Close & Handoff:**
   - **Lane A (`external_tbl`):** Deliver the verified 3-file folder produced by `verify-w2-delivery` using BOTH clickable `file://` IDE links (`SOURCE_CLEAN.txt`, `BATCH_GLOSSARY.json`, `STYLE.yaml`) AND the plain folder path (`deliveries/<delivery_id>/`), along with SHA-256, `delivery_id`, and `session_id` (for Session 2 `batch.py resume --from-session`) so the operator can load the files directly into the external TBL tool and generate `RAW0` for Session 2 (`W4`).
   - **Lane B (`agent_direct` -> `W3_DIRECT`):** Hand `batch_id`, `delivery_id`, and verified `SOURCE_CLEAN.txt` / `BATCH_GLOSSARY.json` / `STYLE.yaml` directly into `workflow/stages/W3_DIRECT.md` (`batch.py w3-next`). To switch lanes before `RAW0` is bound, run `batch.py switch-w3-lane --novel <id> --batch <batch_id> --lane <external_tbl|agent_direct> --session <session_id> --json`.
