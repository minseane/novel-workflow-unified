# Stage Contract: W4 — Core 4-Layer Reader QA, Guarded Patching & W1–W4 Repair

- **Primary Owner JOBs:** `JOB3_REVIEW_ONLY` + `JOB4_FILE_OPS` + cross-JOB pragmatic `W1–W4` repair
- **Session Cadence:** Session 2 (default **1 continuous session**; wave reset via disk state ONLY when Main context pressure rises)
- **Mandatory NWU Skills:** `.agents/skills/nwu-reader-qa/SKILL.md`, `.agents/skills/nwu-file-integrity/SKILL.md`, `.agents/skills/nwu-lesson-repair/SKILL.md`
- **Preferred-Host Global Skills *(Fallback: Core Contracts)*:** `zh-vi-novel-translation`, `critical-thinking`, `grilling` (mandatory at W4 CEO Gate), `verification-before-completion`
- **Core Helpers:** `workflow/helpers/integrity.py`, `workflow/helpers/batch.py`, `workflow/helpers/radar.py`, `workflow/helpers/guarded_patch.py`

---

## 1. Purpose & Hard Prohibitions

**Purpose:** Intake and immutably bind `RAW0`, execute the **4-Layer QA Pipeline** across 100% of batch chapters against the **5 Translation Quality Pillars (`NC-Q5`)**, fix routine errors autonomously with guarded atomic patching and `BEFORE/AFTER` traceability, verify every `Blocking` finding via **Blind Context Independent Review**, resolve hard/lock disputes with the CEO via `grilling` (with Vietnamese explanations since the CEO does not read Chinese), apply pragmatic `W1–W4` root-cause improvements, and clear Gate `A51`.

**5 Translation Quality Pillars (`NC-Q5`) & `SOURCE-first + Reader-first` Balance:**
- **Q1 (Semantic Fidelity):** Preserve exact meaning, logic, causality, speaker, pronouns, negation, conditionals, numbers/units, idioms/slang/memes, and narrative layers (real world, game, flashback, livestream, UI, author note) with zero omission or hallucination.
- **Q2 (Vietnamese Readability):** Natural, fluent Vietnamese written for Vietnamese readers who do not know Chinese — preserve emotion and character voice, avoid stiff Hán-Việt calques and machine-ese, without dropping meaning for smoothness.
- **Q3 (Text Integrity):** Clean chapters, titles, paragraphs, dialogue punctuation, spelling, encoding, and zero unintended leftover CJK/OCR/foreign garbage while protecting intentional exceptions.
- **Q4 (Contextual Terminology):** Accurate, context-aware proper nouns, titles, skills, items, and aliases — never apply glossary or global replacements blindly across polysemous senses.
- **Q5 (Continuous Learning):** Confirmed Q1–Q4 errors drive upstream root-cause prevention (`W1–W4` repair), not passive reporting.
- **SOURCE-first + Reader-first:** `SOURCE` anchors meaning, but if raw source contains an obvious OCR/typo/author slip, do NOT force Vietnamese readers to suffer nonsense — keep `SOURCE`/`RAW0` immutable and clearly distinguish witness-backed source restoration (`JOB1`) from minimal-assumption contextual Reader rendering (`JOB3`).

**Universal Basic Translation & W4 QA Error Baseline (Multi-Genre Generic):**

| Pillar | Universal Error Families Checked Across Every Genre |
|---|---|
| **Q1 Semantic Fidelity** | Omissions / dropped clauses or sentences; hallucinated additions; reversed negation, conditionals, or causality; wrong speaker or broken dialogue attribution; subject, tense, or POV drift; number, unit, currency, or time slips; narrative-layer bleed (spoken dialogue vs inner thought vs system/UI vs flashback vs author note). |
| **Q2 Readability & Addressing** | Stiff MT/Hán-Việt calques and awkward passive/prepositional overuse; flattened idioms, slang, memes, or comedic/emotional tone; **pair-wise pronoun & honorific/register drift** (silent mid-scene/mid-chapter pronoun shifts for the same `speaker <-> listener` pair outside documented `CANON_STYLE.md#S01` `Chapter Range` milestones/triggers, or cross-interlocutor pronoun bleed). |
| **Q3 Text Integrity** | Leftover CJK/foreign strays; broken chapter or section headings; merged, split, or duplicated paragraphs; broken dialogue quotes, punctuation, placeholders, or HTML entities; spelling/diacritic typos; encoding corruption (`\ufffd`). |
| **Q4 Contextual Terminology** | Wrong proper nouns, titles, factions, ranks, skills, or items; `W4_WATCHLIST` Branch B ordinary-sense over-application or Branch C missed compound; half-translated/inconsistent variants (`inconsistent`); `ceo_lock` or `NEGATIVE_KEEP` violations. |

**Hard Prohibitions:**
- **NO blind `Replace All`:** Every radar/sweep hit is a candidate only — read 2–3 sentences of context per hit, apply longest-match before substrings, and respect `NEGATIVE_KEEP.jsonl` and `ceo_lock`.
- **NEVER** draft raw translations from scratch (`JOB3_REVIEW_ONLY` reviews and repairs `RAW0 -> Reader`).
- **NEVER** mutate `SOURCE_CLEAN.txt`, `BATCH_GLOSSARY.json`, `STYLE.yaml`, or `RAW0.txt` after `RAW0` is bound.
- **NEVER** equate `FORMAT_PASS` (clean radar) with `SEMANTIC_PASS` (`semantic_reviewed`).
- **NEVER** report `SELF_REVIEW` or `BLIND_VI_READER` as `INDEPENDENT` for Gate `A51`.
- **NEVER** bloat `STYLE.yaml` with rules the external translator repeatedly ignores — move detection to `DOMAIN_ERRORS_AND_LORE.md` and W1/W4 radar instead.

---

## 2. Zero-Ceremony `RAW0` Intake & Session 2 Cadence

### Step 0 — Session 2 Ownership Handover & `RAW0` Intake (`JOB4_FILE_OPS`, Exit `3` on Invalid File)
First rotate batch ownership from Session 1 into Session 2:
```bash
python workflow/helpers/batch.py resume \
  --novel <novel_id> --batch <batch_id> \
  --session <session2_id> --from-session <session1_id> --json
```
Then intake `RAW0` (either from Lane A external TBL OR from Lane B `integrity.py merge-w3-direct`):
```bash
python workflow/helpers/integrity.py intake-raw0 \
  --novel <novel_id> --batch <batch_id> \
  --raw0 <raw0_file_path> --delivery-id <delivery_id> [--origin <external_tbl|w3_direct>] [--session <w4_session_id>] --json
```
- Resolves `--delivery-id` against a **verified PASS W2 delivery receipt** for exact `(novel_id, edition_id, batch_id)` (exit `3` if missing/unverified).
- **Dual-Lane Entry & `CONTAMINATED` Guard:** For Lane A (`--origin external_tbl`, default), accepts external app output. For Lane B (`--origin w3_direct`), verifies incoming file SHA matches `w3_merged_raw0_sha`, leaves `gui_imported: false` (valid for Lane B without faking GUI import), and checks `--session` against `BATCH_STATE.json#w3_translator_sessions` — if the W4 session translated chunks in `W3_DIRECT`, `w3_contamination_flag` flips to `"CONTAMINATED"` and Gate `A51` requires a fresh independent session.
- Runs Vietnamese content detection (Chinese `SOURCE` content ALWAYS overrides filename suffix — a Chinese file named `*(Vietnamese).txt` is rejected with exit `3`).
- Validates UTF-8 encoding (exit `6` on decode error) and chapter parity against `active_chapters` (excluding W1 CEO-excluded `BODY_MISSING` chapters).
- Idempotent retry: re-running with identical `(raw0_sha, delivery_id)` returns `NOOP` (exit `0`); conflicting `RAW0` or delivery returns exit `5`.
- Copies immutably to `batches/<batch_id>/RAW0.txt`, initializes `batches/<batch_id>/Reader_CURRENT.txt` (if first intake), binds `raw0_sha` + `delivery_id` + `raw0_origin` into `BATCH_STATE.json` (permanently locking `batch.py switch-w3-lane`).
- **Orchestrator Step 0b (Intake Check — Enforced at Closeout by `check-a51`):** Read BOTH `batches/<batch_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (including any `W3_DIRECT` merged newterms `W3NT_*` and `parallel_frozen` seam items `W3SEAM_*`) AND novel-level `novels/<novel_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (if present) and load any pending `target_stage: "W4"` entries from Session 1 (`W1`/`W2`/`W3_DIRECT`) for W4 triage. On Lane B (`w3_direct`), inspect `staging/w3_newterms_merged.json#recurring_or_conflicting_newterms` upfront to seed early W4 `--wave-hints` triage for recurring multi-chunk terms and shared-target collisions. When an unusual rare-case trigger matches (`RC-01..RC-06`), consult [presets/RARE_CASE_INDEX.md](../../presets/RARE_CASE_INDEX.md) read-only (`NEVER_COLD_SHELF` safety rules remain always active).

### 3-Layer Authoritative Wave Reset & `RESUME FIRST — RE-DISPATCH LAST` (Quota/429 or Context Pressure)
- Default: finish W4 in **1 continuous Session 2**.
- If Main Orchestrator context pressure rises or quota/429/compaction interrupts multi-agent W4 QA (`w4-chunk-semantic-reviewer`, `w4-failure-family-hunter`, `BLIND_VI_READER`, `independent-qa-reviewer`, or external read-only CLI), flush verified progress and reconcile strictly in 3 layers before dispatching anything:
  1. **Native Runtime Sessions:** Check live/idle/paused subagent handles and recorded external CLI session handles (`session_handle`); resume existing sessions in-place instead of restarting from scratch.
  2. **Read-Only Subagent Transcripts:** Inspect transcript returns for read-only workers (`write_tools_enabled: false`) so valid intermediate/completed QA findings are preserved instead of mistaken for missing disk files.
  3. **Disk State & Receipts:** Run:
  ```bash
  python workflow/helpers/batch.py resume --novel <novel_id> --batch <batch_id> --session <new_session_id> --from-session <prior_session_id> --json
  ```
  `batch.py resume` verifies session ownership in `ACTIVE_BATCHES.json` (rotating `session_id` + incrementing `slot_generation` cleanly via `--from-session`, or `--ceo-force-session-takeover <file>`), reconciles pending write-ahead intents across `novels/<id>/history/` and `batches/*/history/`, truncates any partial trailing crash line in `QA_LEDGER.jsonl`, checks `seen_system_rules_version`, and returns remaining non-`verified`/`stale` chapters plus `reconciliation` (`completed_chapters`, `staging_artifacts`, and `ledger_coverage_by_review_mode`). **Anti-False-Coverage:** NEVER assume another QA stream (e.g., Radar or `BLIND_VI_READER`) already covered an interrupted Semantic QA or `INDEPENDENT` Blind QA slice; preserve exact `(work_order_id, role, covered_scope, session_handle)` across compaction and re-dispatch **only** unfinished remainders when native resume fails (`[RESUME_UNAVAILABLE]`).

---

## 3. The 4-Layer QA Pipeline (Acceptance-Driven)

### Layer 1 — Deterministic Radar (`radar.py scan`)
```bash
python workflow/helpers/radar.py scan \
  --novel <novel_id> --batch <batch_id> \
  --out novels/<novel_id>/batches/<batch_id>/staging/radar.jsonl --json
```
- Configured strictly by `novels/<novel_id>/NOVEL_PROFILE.json` (never cross-novel).
- Detects: chapter boundary & `false_heading_guards[]`, leftover CJK, missing/extra huge paragraphs (`abs(rdr_n - src_n) > max(3, int(src_n * 0.15))`), broken placeholders/markers, numbers & units, `longest-match` glossary terms, `NEGATIVE_KEEP.jsonl` guards, `W4_WATCHLIST` (Branches B & C), **`inconsistent`** (half-translated same paragraph), **`terms`** (reverse leak vs `BATCH_GLOSSARY`), **`strays`** (unexplained foreign/novel tokens absent from `SOURCE`), and policy-driven **`explicit_profanity`** advisory (`NOVEL_PROFILE.json#profanity_policy` — distinguishing stylistic ALL-CAPS from platform filter evasion).
- **`SequenceMatcher` Safety Guard:** Separates cross-lingual `SOURCE <-> RAW0` chapter/quote alignment from intra-lingual `RAW0 <-> Reader` alignment. When anchor confidence fails, emits `MANUAL_ALIGN_REQUIRED` — **never auto-patches**.
- Silent I/O or empty input fails closed with exit `6`.
- Record `radar_done` in `QA_LEDGER.jsonl`. **Clean radar (`0 warnings`) NEVER counts as `semantic_reviewed`.**

### Layer 2 — Adaptive 100% Semantic Read (`SOURCE <-> RAW0 <-> Reader`) + Optional Blind Vietnamese Reader
1. **Adaptive Window Slicing, Poka-Yoke `RAW0 == Reader` Dedup & Pre-Dispatch Wave Diagnosis Handoff (`E05`):** Partition chapters dynamically by byte/CJK volume (no fixed chapter-window quota; small/tightly-coupled batches may run Main-only or 1 continuous semantic reviewer; large multi-window batches prefer Adaptive Waves):
   ```bash
   python workflow/helpers/batch.py slice-window \
     --novel <novel_id> --batch <batch_id> \
     --chapters <window_expr> --mode w4-semantic \
     [--radar novels/<novel_id>/batches/<batch_id>/staging/radar.jsonl] \
     [--wave-hints novels/<novel_id>/batches/<batch_id>/staging/w4_wave1_reduced.json] \
     --out-dir novels/<novel_id>/batches/<batch_id>/staging/<window_id> --json
   ```
   - **Poka-Yoke `RAW0 == Reader` Dedup & Opt-In `radar_window_index.json`:** Whenever `RAW0` and `Reader_CURRENT` are byte-identical in the window (always true on initial Layer-2 passes), `slice-window` records `"raw0_identical_to_reader": true` in `slice_manifest.json` and **omits duplicate `RAW0_slice.txt`** (emitting `RAW0_slice.txt` automatically whenever `RAW0 != Reader`). Passing `--radar <radar.jsonl>` emits a compact, schema-resilient `radar_window_index.json` (`INDEX_ONLY_NOT_SEMANTIC_SUBSTITUTE`, preserving `candidate_id`, `radar_source_sha256`, deduped `watchlist_notes`, honest `reader_slice_line` `int|null` + `anchor_unverified` across all `coord_mode`s, and priority triage order; canonical `radar.jsonl` stays untouched and `--radar` is hard-blocked `BLIND_CONTEXT_CONTAMINATED` on `w4-blind-vi`). **`radar_window_index.json` NEVER substitutes for 100% semantic reading.**
   - **Q3 Workload-Aware Warm-Reuse & Context-Budget Dispatch (`Warm Reuse | Shrink Window | Handoff + Rotate | Parallel Cold`):** Check `python -B nwu.py context-budget --sessions ... --json` before allocating Layer-2 workers (`0` hardcoded chapter counts or cache TTL thresholds). Under **Q3 Workload-Aware Warm-Reuse**, prefer **medium cold windows** as the default for independent Layer-2 semantic sweeps (preventing prior-window full prose from bloating re-prefill), while preferring **continuous warm reuse** on decision-anchored Layer-3 sweeps and Layer-4 single QA fix rounds. Apply the **3-Branch Post-Compaction Rule** (finish in-progress via `RESUME FIRST`; prefer `Handoff + Rotate` before a heavy new full-text window; allow reuse on lightweight decision-anchored follow-ups), never conflate `cache_hit %` with total tokens or opaque provider quota, and verify worker staging read-only via `batch.py reduce-staging --stage w4 --inputs <jsonl ...> --check-only --json` (`SCHEMA_AND_STRUCTURAL_ONLY_NOT_SEMANTIC_PASS`) or normalize QA verdicts via `batch.py reduce-staging --stage w4-qa` (`session_id` and `line_anchor >= 1` required).
   - **Adaptive Wave Diagnosis Reuse (STRICTLY Non-Blind Only):** After Wave 1 completes, Main runs deterministic `batch.py reduce-staging --stage w4 --inputs ... --out staging/w4_wave1_reduced.json --json` (and may run early Layer-3 `radar.py sweep-family` ONCE across the batch if a systemic family emerges) to pass compact `WAVE_DIAGNOSIS_HINTS.json` via `--wave-hints` into Wave 2..N `w4-chunk-semantic-reviewer` slices. This prevents redundant policy re-research and conflicting family labels (`PRONOUN_GAMEL_*`) while preserving **100% of chapters read, 100% of distinct loci, directional pronoun pairs (`A->B` != `B->A`), and contextual exceptions**. **HARD ISOLATION:** `--wave-hints` is code-blocked (`BLIND_CONTEXT_CONTAMINATED`) on `--mode w4-blind-vi` and MUST NEVER be passed to `independent-qa-reviewer`.
   - **Radar Triage Order:** When filtering `radar.jsonl` for a window, triage high-signal structural/accuracy hits (`leftover_cjk`, `inconsistent`, `terms`, `strays`, `paragraph_mismatch`, `number_mismatch`, `MANUAL_ALIGN_REQUIRED`) before routine `watchlist_hit` entries.
   - For the optional `Blind Vietnamese Reader` pass, run `--mode w4-blind-vi` (emits ONLY `Reader_CURRENT_slice.txt`, physically withholding `SOURCE`, `RAW0`, and all wave hints).
2. **KV-Cache Ordered Delegation:** Dispatch `workflow/subagents/w4-chunk-semantic-reviewer.md` (`depth = 1`, `Model: "inherit"` in Standard mode; when Orchestrator split mode is ON, assign routine mechanical sweeps to the Executor tier while keeping complex semantic/pronoun adjudication on the Orchestrator/`inherit` tier) with static Role Brief + stage rules + style at the **top** (KV-cache prefix) and dynamic sliced glossary/keep + chapter window at the **bottom**.
3. **100% Semantic Coverage, Mandatory Pair-Wise Pronoun Continuity Audit & Boundary-Dialogue Handoff:** Every chapter in range MUST be read against `SOURCE <-> RAW0 <-> Reader` checking the full Universal Basic Error Baseline above (meaning fidelity, omissions/hallucinations, dialogue attribution, idioms/slang/memes, numbers/units, `W4_WATCHLIST` Branches B & C, `MANUAL_ALIGN_REQUIRED` entries) **AND explicitly auditing pair-wise pronouns (`speaker <-> listener`)** across turns, scenes, and chapters against `CANON_STYLE.md` (`S01-BASE-02..04`). When adaptive `slice-window` splits fall mid-dialogue or across a scene transition at a chapter boundary, record the active `speaker <-> listener` pair and trailing context in the window summary for seamless handoff to the adjacent window. Confirm zero silent mid-scene/chapter pronoun drift and zero cross-interlocutor pronoun bleed; classify silent pair-wise pronoun drift as **Blocking (`B`, or `A` if it breaks character identity/canon)** and trigger a Layer-3 multi-family sweep across the batch for every affected character pair.
4. **Conditional Evidence Research:** When official lore/IP names, slang, memes, or Latin borrowings are uncertain, run web search (`search_web` or browser tool) using minimal disambiguating query terms + short generic context keywords (never paste raw private manuscript paragraphs into public search engines).
5. **Optional `Blind Vietnamese Reader` Pass (`workflow/subagents/w4-blind-reader.md`):** Optionally run a reader-perspective Vietnamese-only pass (`--mode w4-blind-vi`) on dense/dialogue-heavy chapters to flag opaque unglossed Hán–Việt / literal loanwords and self-contradictory compound phrases alongside natural flow. Strictly tag findings into **Blocking (`A`: meaning/entity/canon error; `B`: omission/structural/corrupt text)** vs **Non-blocking (`C`: stylistic polish)**. `BLIND_VI_READER` NEVER satisfies `A51` `INDEPENDENT` review.
   - **Opt-In Light QA (`qa_mode: "light_mode"`, `review_scope: "flagged_only"`):** Default remains **Full QA (`all`)**. When a batch explicitly opts into Light QA, radar + watchlist chapters are verified in full and remaining chapters require `>= 10%` audited spot-checking (`batch.py mark-reviewed --spot-checked`), honestly labeled `SPOT_CHECKED` in receipts and exports.
6. Record `semantic_reviewed` per chapter in `QA_LEDGER.jsonl` keyed to current `input_sha256` and commit the reviewed authority version pinned at `slice-window` time via locked `batch.py mark-reviewed --novel <id> --batch <id> --chapters <window_expr> --input-sha <hex> --authority-version <pinned_ver> --json` (using the exact `authority_version` from `slice_manifest.json` so concurrent Tier-2 deltas during a window review are caught accurately by `diff-master`; omitting `--authority-version` is reserved only for legacy manifests lacking the pin; for any chapter placed on owner-approved `HOLD`, run `batch.py mark-hold --novel <id> --batch <id> --chapters <expr> --reason "<reason>" --json`).

### Layer 3 — Failure-Family Sweeps & Contextual Adjudication (`radar.py sweep-family`)
Whenever Layer 1 or Layer 2 identifies a recurring or systemic error pattern, execute single-family, multi-family, and cross-family sweeps (including `VI -> CN` reverse lookups):
```bash
python workflow/helpers/radar.py sweep-family \
  --novel <novel_id> --batch <batch_id> \
  --pattern-file novels/<novel_id>/batches/<batch_id>/staging/pattern.json \
  --out novels/<novel_id>/batches/<batch_id>/staging/family_hits.jsonl --json
```
- Optionally delegate hit triage to `workflow/subagents/w4-failure-family-hunter.md` (`depth = 1`, `Model: "inherit"`). **Continuous Warm Reuse Enabled for Layer 3:** Because Layer-3 family sweeps are compact, decision-anchored hit adjudications (not heavy full-chapter prose windows), prefer keeping **1 continuous warm `w4-failure-family-hunter`** across sequential family sweeps via `send_message` (pipelined without idle gaps), checking `nwu.py context-budget --json` and rotating ONLY if context pressure approaches the observed `(runtime, model)` compaction ceiling or idle cache has gone cold.
- **Mandatory Adjudication Rules:**
  - Read **2–3 surrounding sentences** per hit — **NO blind `Replace All`**.
  - Adjudicate **longest-match compounds before shorter substrings**.
  - Respect `NEGATIVE_KEEP.jsonl` and `ceo_lock` (exit `5` on violation).
  - Bind every related finding to a persistent `family_id`.
  - Complete **Issue-to-Consumer follow-through**: confirm every affected chapter and downstream rule consumer is reconciled.

### Layer 4 — Autonomous Routine Fix, Blind-Context Independent Review, Guarded Patching & Pragmatic `W1–W4` Repair

1. **Autonomous Fix of Routine Errors:** Apply clear, unambiguous fixes (typos, leftover CJK, obvious mistranslations violating active canon, numeric/punctuation slips) directly without pausing for CEO ceremony.
2. **Guarded Reader Patching (`JOB4_FILE_OPS`):**
   ```bash
   python workflow/helpers/guarded_patch.py apply-reader \
     --novel <novel_id> --batch <batch_id> \
     --patch-file novels/<novel_id>/batches/<batch_id>/staging/patch.json --json
   ```
   - Enforces non-blocking `msvcrt` lock (released before returning `4`/`5`), `expected_before_sha`, `coord_mode`, exact `expected_before` text, `NEGATIVE_KEEP`, `ceo_lock`, and `POSTED` guards.
   - Writes durable **write-ahead intent** (`operation_id`, `delta_id`, `before_sha`, `after_sha`, `inverse_delta`) into `batches/<batch_id>/history/` **before** first `os.replace()`, performs atomic swap, and verifies readback SHA.
   - Lock chapter heading text in `apply-reader` by default unless `allow_heading_edit: true` is explicitly supplied, and use `batch.py release-hold` when moving held chapters back to `releasable_chapters` (auto-marks `stale` when `reviewed_authority_version < live_authority_version`).
   - Emit mandatory **`BEFORE/AFTER` Edit Traceability Table** (`Location | BEFORE | AFTER | Reason + Evidence | Status`) and use `batch.py render-gate-report --stage w4` for deterministic 2-tier gate transparency (`100%` ID coverage, verbatim `|` / newline fidelity, zero fake `BEFORE/AFTER` on `UNCHANGED`, SHA manifest + `ack_snapshot_sha256`).
3. **Single Independent Blind QA (`F08`: QA2 Retired; `ON`/`OFF` Toggle; `Q2 = A` Adjudication Firewall):**
   - **Mode Matrix & Honest `verification_level`:**
     - `full_mode` + `independent_qa_enabled: true` (default): mandatory Single Independent Blind QA (`verification_level: "INDEPENDENT_VERIFIED"`).
     - `full_mode` + `independent_qa_enabled: false` (`--independent-qa off`): L1 Radar + 100% L2 Semantic Read + L3 Family Sweeps (`verification_level: "FULL_SEMANTIC_MAIN_ONLY"`). **Anti-Waiver & Contamination Guard:** `OFF` NEVER clears any unresolved `INDEPENDENT` (or archived `REDTEAM_CHALLENGE`) `FAIL` (`A51_UNRESOLVED_INDEPENDENT_QA_FAIL`), and if W3 translated in the same context (`CONTAMINATED`), `OFF` still requires fresh non-translator W4 `semantic_reviewed` PASS per releasable chapter (`A51_W3_CONTAMINATED_REQUIRES_FRESH_W4`).
     - `light_mode + all` (forces `independent_qa_enabled: false`; `--independent-qa on` fails closed `LIGHT_MODE_INDEPENDENT_QA_CONFLICT`): `verification_level: "FULL_SEMANTIC_MAIN_ONLY"`.
     - `light_mode + flagged_only` (forces `independent_qa_enabled: false`): `verification_level: "SPOT_CHECKED"`.
   - **Packaging (`batch.py build-review-pkg --authority-scope scene|chapter --review-topology auto|single|serial`):** **QA2 / Red-Team is retired in NWU (`F08`)**: active concurrency is hard-capped to **`1`** continuous blind reviewer (`1_SINGLE | 1_SERIAL_WAVES`); passing `--review-topology redteam|disjoint`, `--expected-reviewers 2`, or `--max-concurrent >= 2` fails closed with `QA2_RETIRED`, and calling `build-review-pkg` when `independent_qa_enabled == false` fails closed with `INDEPENDENT_QA_DISABLED`. Read-only historical compatibility for archived QA2/redteam `QA_LEDGER.jsonl` records and manifests is preserved in `check-a51`. Emits 1× `shared_authority_compact.json` serialized as **Compact 1-Record-Per-Line JSON** (matching `source`/`source_variants` + case-insensitive `target` + matching `w4_watchlist` + `NEGATIVE_KEEP`, bound via `shared_authority_compact_sha256` per wave), deduplicates `raw0 == reader`, restricts items to blind-safe allowlisted fields, and preserves 100% `Band H|M` item coverage.
   - **Genuine Independent Falsification (`T11`) & `Q2 = A` Adjudication Firewall (No Objective-Defect Override):**
     - Dispatch `workflow/subagents/independent-qa-reviewer.md` (`depth = 1`, `blind_context: true`, `Model: "inherit"` — do NOT downgrade independent QA to a lightweight executor tier). The reviewer exercises genuine independent falsification authority (`T11`: actively hunt mistranslations, omissions, pronoun flips, `ceo_lock` regressions, and unflagged defects — never rubber-stamp Main). Tag findings with required `line_anchor >= 1` and `session_id` (validated via `batch.py reduce-staging --stage w4-qa`) so later W5 micro-fixes on unrelated lines do not invalidate settled findings.
      - **Host-Neutral 2-Tier Native QA Identity Binding (`C-03`, 0 schema expansion):** *(a)* When the host runtime returns a native session handle (Antigravity `conversationId`, Gemini `c_...`, Codex `session_id`), Main MUST bind that exact handle into `TASK_RESULT.session_handle`, the verdict artifact, and `QA_LEDGER.jsonl` before commit. *(b)* When the host lacks native handle telemetry, assign an explicit non-colliding session token distinct from `w3_translator_sessions`/`self_review_sessions` and disclose `native_handle_unavailable_on_host` honestly — **a self-assigned session token is ONLY a disambiguating identifier and NEVER proves QA independence** (true independence still requires an actual blind review pass plus a separate verified verdict artifact; never fabricate IDs or infer misconduct without evidence). Keep the two existing SHA meanings distinct: `review_package_sha256` hashes the input review package, while the verdict artifact is referenced and verified via `evidence_ref`.
     - **Continuous Single-Reviewer Reuse (`send_message` Across Fix Rounds):** Reuse the **same 1** active `independent-qa-reviewer` handle via `send_message` across fix-review rounds (`R2/R3...`, passing ONLY the fresh neutral `review_pkg_r*` path/SHA — zero builder rationale). NEVER spawn a new reviewer per fix round unless `nwu.py context-budget --json` shows context approaching compaction or idle cache decay (`Handoff + Rotate` onto a fresh blind reviewer, still passing ONLY the neutral `review_package`).
     - **Counter-Evidence & `Q2 = A` Firewall:** Main adjudicates maximally via primary evidence (`SOURCE_CLEAN.txt`, `MASTER_GLOSSARY.json`, `CANON_STYLE.md`, exact diff) — returning compact counter-evidence to the same QA reviewer (`1..2` rounds) for disprovable false positives so QA closes under its own `session_id`. Escalate to CEO Gate (`grilling`) ONLY on genuine subjective ambiguity or source-author typos after `1..2` rounds: a CEO-signed `single_qa_adjudication_receipt` (`ceo_approved: true`, bound to `novel_id`, `batch_id`, `chapter_id`, `finding_id`, `live_reader_sha`, `disputing_sessions`, `counter_evidence_rounds` in `1..2`, `dispute_category`, `primary_evidence_summary`, `decision_basis`) is permitted **ONLY** for `CANON_OR_STYLE_JUDGMENT` or `SOURCE_AUTHOR_TYPO` (stamping `adjudicated_subjective_exception: true` and preserving QA's original `FAIL` verbatim in `QA_LEDGER.jsonl`). **`dispute_category: "OBJECTIVE_DEFECT"` is HARD-BANNED (`A51_ADJUDICATION_OBJECTIVE_DEFECT_FORBIDDEN`)** — real mistranslations, omissions, hallucinations, or `ceo_lock` violations MUST be fixed and re-verified by QA.
   - Record verdict in `QA_LEDGER.jsonl` with `review_mode: "INDEPENDENT"`, **`verdict: "PASS" | "FAIL"`**, exact `finding_id`, `line_anchor`, `review_package_sha256`, `input_sha256`, `session_id`, and verified `reader_readback_sha` (standardize explicit closing evidence for `REJECT` and `KEEP` dispositions too).
   - `integrity.py check-a51` evaluates **per-session** verdicts (`(chapter_id, finding_id, session_id)`), enforces honest `verification_level`, preserves 100% read-only historical QA2 compat, and fails with exit `3` on any unresolved `FAIL`/`BLOCKED`, `A51_UNRESOLVED_INDEPENDENT_QA_FAIL`, `A51_W3_CONTAMINATED_REQUIRES_FRESH_W4`, `A51_ADJUDICATION_OBJECTIVE_DEFECT_FORBIDDEN`, `BLIND_CONTEXT_CONTAMINATED`, unresolved `fix_loop_count >= 2`, or `SELF_REVIEW`/`BLIND_VI_READER`/`REDTEAM_CHALLENGE` closing substitution.
4. **Anti-Spin Fix-Loop Discipline (Distinct from Gate `A51`) & `[TRIED & FAILED]` Guard:**
   - Increment `fix_loop_count` per `(root_issue_id, candidate_key)` in `QA_LEDGER.jsonl`.
   - After **2 failed fix-review loops**, stop looping immediately, log a concise 1-line `[TRIED & FAILED]` summary (what approach failed and why) into `QA_LEDGER.jsonl` / staging so successor sessions do not repeat dead ends, and escalate to Main Orchestrator review or `grilling` with the CEO.
5. **Positive & Negative Regression Check (`Proportional Re-Verification & Stopping Rule`):**
   - Re-run targeted `radar.py` / `sweep-family` checks confirming repaired defects are gone (**positive regression**) and previously valid passages, `NEGATIVE_KEEP` lines, and compound terms remain intact (**negative regression**).
   - **Proportional Re-Verification & Stopping Rule:** Fix and re-verify ONLY affected lines, chapters, and families (pairing with `batch.py diff-master`), inherit still-valid chapter/test evidence on unmodified scopes, strictly separate substantive `Blocking (A/B)` defects from optional `Non-blocking (C)` polish, and stop once acceptance evidence suffices rather than opening extra QA rounds or re-running full W4 for localized edits.
6. **Mandatory `grilling` at W4 CEO Gate (`Wave <-> Stop` Discipline):**
   - Treat the full `grilling` discussion at this `Stop` as part of the current `Wave` (if Main context pressure rises per `nwu.py context-budget --json`, lock confirmed decisions to disk and open a fresh session before starting the next `Wave`). Follow `COMMUNICATION_PROTOCOL.md` (calibrating CJK source gloss depth to `user_config/USER_PREFERENCES.json#lang_proficiency` without reducing business rationale), and escalate hard semantic disputes, `ceo_lock` additions/edits, `NEGATIVE_KEEP` changes, Tier-2 authority changes, `fix_loop_count >= 2` items, and any `HOLD` chapters with concrete options + one labeled **`[Recommended Default]` (`[Mặc định khuyến nghị]`)**.
7. **Pragmatic `W1–W4` Root-Cause Repair (5 Root-Cause Classes):**
   Classify recurring defects observed in W4 and apply targeted upstream prevention (recording a `W1–W4` root-cause summary entry in `QA_LEDGER.jsonl`):

   | Root-Cause Class | Primary Target | Pragmatic Action |
   |---|---|---|
   | **1. Source / Parser Trap** (`JOB1_SOURCE`) | `NOVEL_PROFILE.json`, `DOMAIN_ERRORS_AND_LORE.md` (`D01`) | Add `false_heading_guards[]` or format/boundary rules for future W1 runs. |
   | **2. Glossary / Polysemy Gap** (`JOB2_TERMINOLOGY`) | `MASTER_GLOSSARY.json`, `W4_WATCHLIST` | Add missing terms, `senses[]`, or unambiguous compound forms for successor batches. |
   | **3. Style Guidance Gap** (`JOB2_TERMINOLOGY`) | `CANON_STYLE.md` | Add sharp `BEFORE -> AFTER` example ONLY when the external translator responds to style rules. |
   | **4. Stubborn Translator Rule-Ignore** (`JOB3_REVIEW_ONLY`) | `DOMAIN_ERRORS_AND_LORE.md` (`D02`), W1/W4 `radar.py` patterns | **Do NOT bloat `STYLE.yaml`** when the translator ignores a clear rule — shift detection to radar/DOMAIN_ERRORS instead. |
   | **5. File / Integrity / Core Tooling Gap** (`JOB4_FILE_OPS`) | `ISSUES_AND_LESSONS.csv` / Tier-3 proposal (if cross-novel) | Log deterministic guard improvement without polluting novel-specific files. |

   - Commit Tier-2 updates via `staging/novel_deltas.jsonl` + `guarded_patch.py commit-deltas`.
   - **Queued `W1`/`W2` Feedback Signal Gate & Explicit Ack (Python-Gated at `check-a51`):** Check BOTH `batches/<batch_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` and `novels/<novel_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` for pending `target_stage: "W4"` items. High-impact `raw_source` / `STYLE` / glossary signals MUST trigger an explicit `Fix | Block | Defer` disposition via `grilling` when ambiguous, and EVERY queued item MUST receive an Explicit Ack entry (`DONE` / `DEFERRED` / `NO_PROMOTION` + rationale; when mapping `DEFERRED` items into `QA_LEDGER.jsonl`, record `action: "SUMMARY"` with `action_status: "summary_recorded"`) before `integrity.py check-a51` can pass.
   - Run **selective stale invalidation**:
     ```bash
     python workflow/helpers/batch.py diff-master --novel <novel_id> --batch <batch_id> --json
     ```
     Inspects ONLY Tier-2 deltas committed **since each chapter's `reviewed_authority_version`** (using `authority_snapshot_at_start.json` + committed delta records in `novels/<id>/history/`), marking ONLY affected chapters in `releasable_chapters` as `stale` in `BATCH_STATE.json`, advancing `reviewed_authority_version = live_authority_version` on proven-unaffected non-`stale` chapters, and recording `last_diffed_authority_version = live_authority_version`. Re-verify any `stale` chapters and call `batch.py mark-reviewed` before Gate `A51`.

---

## 4. Exit Criteria — Gate `A51` Close

Run the mandatory W4 close gate (exit `3` on any missing condition):
```bash
python workflow/helpers/integrity.py check-a51 --novel <novel_id> --batch <batch_id> --json
```
Passes ONLY when ALL hold across `active_chapters` (checked under the shared novel lock):
1. Every chapter has both `radar_done` AND `semantic_reviewed` in `QA_LEDGER.jsonl` matching current `input_sha256` (or is marked `hold` via `batch.py mark-hold --chapters <expr> --reason "<reason>"`, automatically recording any unresolved `Blocking` finding IDs and excluding that chapter from `releasable_chapters`).
2. Zero `stale` chapters remain in `releasable_chapters`, `last_diffed_authority_version == live_authority_version`, and every chapter in `releasable_chapters` has `reviewed_authority_version == live_authority_version`.
3. Zero open warnings in `releasable_chapters` lack a terminal status (`FIX` / `KEEP` / `UNRESOLVED` + receipt).
4. When `independent_qa_enabled == true`, every `Blocking` finding on `releasable_chapters` has `review_mode == "INDEPENDENT"` **AND `verdict == "PASS"`** bound to the current candidate (`finding_id`, `review_package_sha256`, `input_sha256`, `reader_readback_sha`), or a valid `Q2 = A` `single_qa_adjudication_receipt` strictly for `CANON_OR_STYLE_JUDGMENT | SOURCE_AUTHOR_TYPO` (never `OBJECTIVE_DEFECT`); when `independent_qa_enabled == false`, zero unresolved `INDEPENDENT`/`REDTEAM_CHALLENGE` `FAIL`s may exist and `W3 CONTAMINATED` batches require fresh non-translator W4 `semantic_reviewed` PASS per releasable chapter. Any `FAIL`, `BLOCKED`, or unresolved `fix_loop_count >= 2` on `releasable_chapters`, OR any `BLIND_CONTEXT_CONTAMINATED`, `SELF_REVIEW`, or `BLIND_VI_READER` substitution anywhere fails with exit `3`.
5. Every applied patch carries verified `readback_sha`.
6. `W1–W4` root-cause summary entry exists in `QA_LEDGER.jsonl`.
7. Zero unresolved `PENDING` `target_stage: "W4"` entries remain across BOTH `batches/<batch_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` and `novels/<novel_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (only terminal `DONE` / `DEFERRED` / `NO_PROMOTION` allowed; corrupt or non-dict JSONL lines fail closed).

Mark batch `SEMANTIC_VERIFIED` (recording honest `verification_level`: `INDEPENDENT_VERIFIED | FULL_SEMANTIC_MAIN_ONLY | SPOT_CHECKED`, distinct from `RELEASE_READY` and `POSTED`) and enforce the **CEO Gate Ordering Invariant (`F09 -> F06 -> Downstream Action / Canonical Sync`)**: ALWAYS deliver the full substantive `F09` W4 summary in chat and present the crisp **2-path W4 closeout notice (`F06` — 0 extra gate)**: **(A) Fast-Publish to W5 (`Reader_CURRENT.txt` + SHA-256 + `session_id`) -> `batch.py close` (`w6_signals_summary`) -> W6** vs **(B) Additional W4 refinement** if substantive concerns remain, and wait for explicit CEO confirmation BEFORE running `export.py w5-export` or moving/replacing canonical stage files on Drive.
- **Fast Publish Mode (`post_w4_mode: "fast_publish_after_w4"`):** Even when the novel profile or operator sets `fast_publish_after_w4`, **NEVER** skip the W4 `F09` substantive chat summary or CEO confirmation (`F06`) before exporting or syncing canonical W4 outputs. Once the operator confirms fast-publish, run one Export-only `export.py w5-export` immediately (zero prose edits; still inspect any non-blocking `explicit_profanity_hits`), ask briefly whether to `batch.py mark-posted`, inspect `batch.py close` `w6_signals_summary` (distinguishing explicit opt-out from verified `NO_PROMOTION`), and close the batch cleanly.
