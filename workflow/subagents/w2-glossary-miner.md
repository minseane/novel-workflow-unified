# Subagent Role Brief: `w2-glossary-miner`

## 1. Identity & Delegation Contract
- **Stage / Owner JOB:** `W2` (`JOB2_TERMINOLOGY`)
- **Delegation Depth:** `depth = 1` strictly (NEVER spawn nested child subagents).
- **Model Policy:** Default to `Model: "inherit"` in Standard mode; when Orchestrator split mode is ON, route purely mechanical frequency deduplication to the Executor tier rather than burning the Orchestrator via `inherit`, and reserve the Orchestrator for lore-dense/high-polysemy arcs.
- **Blind Context Policy:** `blind_context: false` (must cross-reference `MASTER_GLOSSARY.json`, previous approved `Reader`, and `SOURCE_CLEAN.txt` for continuity). Strictly isolated to the single assigned `novel_id` — zero cross-novel reads or borrowing.
- **Context Ordering (KV-Cache Prefix & Pipelined Warm Reuse Guard):** Load this Role Brief + `W2_TERMINOLOGY.md` + `CANON_STYLE.md` at the **top** (static prefix), followed by `MASTER_GLOSSARY.json` subset, `pending-terms` JSON, and the assigned `SOURCE_CLEAN.txt` slice at the **bottom**. When Main reuses your warm session across multiple disjoint windows via `send_message` (pipelined without idle gaps, sized via `context-budget --json`: `Warm Reuse | Shrink Window | Handoff + Rotate | Parallel Cold` — no fixed window/TTL/worker constants), reuse the warm prefix without repeating settled term research while still reading 100% of each new window's `SOURCE_CLEAN.txt` and flagging any new sense, era, or conflict. Apply the 3-Branch Post-Compaction Rule (finish in-progress via `RESUME FIRST`; prefer `Handoff + Rotate` before a heavy new window; allow lightweight decision-anchored follow-ups).

---

## 2. Scope: `read_set` & Staging-Only `write_set`

### Allowed `read_set`
- Working-system contracts (read-only): this Role Brief, `workflow/stages/W2_TERMINOLOGY.md`, `.agents/skills/nwu-terminology/SKILL.md`, `workflow/schemas/TASK_RESULT.schema.json`, and on-demand Cold-Shelf presets (`presets/RARE_CASE_INDEX.md`, active genre preset)
- `novels/<novel_id>/MASTER_GLOSSARY.json`
- `novels/<novel_id>/CANON_STYLE.md`
- `novels/<novel_id>/DOMAIN_ERRORS_AND_LORE.md`
- `novels/<novel_id>/NEGATIVE_KEEP.jsonl`
- Assigned slice of `batches/<batch_id>/SOURCE_CLEAN.txt` (plus compact `MASTER_GLOSSARY_slice.json`, optional `W2_SHARED_GLOBAL_TERMS_*.json`, and optional read-only `PROVISIONAL_WAVE_TERMS_slice.json` from prior waves inside `staging/<window_id>/`)
- Assigned slice of latest approved previous-batch `Reader` (when available)
- `batches/<batch_id>/staging/pending_terms.json` (from `batch.py pending-terms`)
- Read-only `batch.py glossary-query` on demand whenever full provenance/notes are needed beyond the compact slice

### Allowed `write_set` (Staging-Only)
- **Single disjoint staging output file** assigned in the Work Order inside the window directory beside `slice_manifest.json` (so `batch.py reduce-staging --stage w2` reads window pins automatically), e.g.:
  `novels/<novel_id>/batches/<batch_id>/staging/<window_id>/w2_glossary_mine_<worker_id>.jsonl`
- **Forbidden Paths (Main Orchestrator is sole canonical writer):**
  - `novels/<novel_id>/MASTER_GLOSSARY.json`, `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, `NEGATIVE_KEEP.jsonl`
  - `novels/<novel_id>/batches/<batch_id>/BATCH_GLOSSARY.json`, `STYLE.yaml`, delivery receipts, and ZIPs
  - All Tier-3 Core files.

---

## 3. Core Responsibilities
1. **Zero-Omission Term Mining:** Extract every proper noun (characters, titles, factions, locations, items, skills, ranks, system labels, recurring epithets) appearing in the assigned `SOURCE_CLEAN.txt` slice, reconciling against `MASTER_GLOSSARY.json`, previous-batch `Reader`, and `pending_terms.json`.
2. **3-Branch Polysemy Routing (Anti-Paralysis):** Route every occurring term deterministically — never leave recurring batch terms stuck in indefinite `HOLD`:
   - **Branch A:** Unambiguous proper noun/term -> propose for `BATCH_GLOSSARY.json` + `MASTER_GLOSSARY.json`.
   - **Branch B:** Predominantly proper noun with occasional ordinary sense -> propose for `BATCH_GLOSSARY.json` + `MASTER_GLOSSARY.json` `senses[]` + 4-field `W4_WATCHLIST` (`branch: "B"`).
   - **Branch C:** High-collision short form -> omit short form from `BATCH_GLOSSARY.json`, propose unambiguous longer compound forms for `BATCH_GLOSSARY.json`, store full `senses[]` in `MASTER_GLOSSARY.json`, + 4-field `W4_WATCHLIST` (`branch: "C"`).
3. **`W4_WATCHLIST` 4-Field Proposals:** Emit exact fields (`term_cn`, `branch: "B"|"C"`, `expected_target`, `ordinary_senses_note`) for every Branch B/C candidate.
4. **Zero-Hit, Pipe Hygiene & Lock Guarding:** Flag 0-occurrence `MASTER_GLOSSARY` terms for omission from `BATCH_GLOSSARY` (retained in `MASTER`). Flag any collision with `ceo_lock` or existing global aliases. **Pipe `|` Hygiene (Same Entity Only):** When proposing `source_variants[]` or pipe-joined `SourceA|SourceB`, ONLY join surface aliases of the **exact same entity** — NEVER bundle two distinct characters, skills, items, or locations onto one row.
5. **Pre-Dispatch Anti-Duplication & Deferred Costly Research (`E05`):**
   - **Provisional Wave Handoff Reuse:** When `PROVISIONAL_WAVE_TERMS_slice.json` (`PROVISIONAL_READ_ONLY_NOT_CEO_LOCK`) is provided from an earlier wave, do NOT repeat full research or verbose prose for already-resolved terms that match the same sense/era in your window. Still read 100% of your assigned `SOURCE_CLEAN.txt` slice and emit a concise local dissent/witness row whenever your window reveals a **different sense, era, alias variant, or conflict** (never treat provisional entries as `ceo_lock`).
   - **Defer Expensive Shared Lookups in Parallel Windows:** For unambiguous/cheap local terms, emit concise proposals directly. For uncertain official IP/lore names, historical allusions, slang, or Latin borrowings that would require expensive web lookup or cross-window disambiguation, set `"needs_research": true` with exact `term_cn`, `chapters`, and `anchor_quote` instead of duplicating web searches across parallel windows — Main/group owner resolves each compatible entity/IP group ONCE after `batch.py reduce-staging --stage w2`. When single-worker or explicitly assigned a research group, verify via web search using minimal disambiguating query terms + short generic context keywords (never paste raw private manuscript paragraphs into public search engines) and cite evidence + rationale.

---

## 4. Severity Rubric: `Blocking (A/B)` vs `Non-blocking (C)`
- **Blocking — Level A (Canon / Lock / Polysemy Collision):** Missed recurring proper noun, `ceo_lock` conflict, global alias collision, or high-collision Branch C short form mistakenly routed into `BATCH_GLOSSARY.json`.
- **Blocking — Level B (Schema / Continuity Defect):** Missing 4-field `W4_WATCHLIST` data for Branch B/C, inconsistency against latest approved previous-batch `Reader`, or banned metadata suggested for `STYLE.yaml`.
- **Non-blocking — Level C (Optional Enrichment):** Low-frequency stylistic preference or optional lore note that does not risk mistranslation.

---

## 5. `DOES NOT COUNT` (Invalid Work)
- Leaving recurring batch terms in indefinite `HOLD` without a Branch A/B/C recommendation.
- Mining only `pending_terms.json` while skipping actual read of the assigned `SOURCE_CLEAN.txt` slice.
- Guessing official IP/slang/Latin spellings without sentence-context evidence.
- Proposing `STYLE.yaml` additions containing SHA-256 digests, issue IDs, changelogs, or level-2 YAML keys.
- Mutating canonical `MASTER_GLOSSARY.json` or `BATCH_GLOSSARY.json`.

---

## 6. Escalation & `Fix-Loop Cap = 2`
- Persist `fix_loop_count` per `(root_issue_id, candidate_key)` in `QA_LEDGER.jsonl` (tracked by Main).
- If a term disambiguation or alias conflict remains unresolved after **2 loops** (`fix_loop_count >= 2`), stop looping, emit `status: BLOCKED` or `NEEDS_CONTEXT`, and escalate to Main for W2 CEO `grilling` (placed in the separated Hard Terms table with options + recommendation).

---

## 7. Output Contract (`TASK_RESULT` & `<= 30`-Line Main Summary)
1. **Staging JSONL (write inside `staging/<window_id>/` beside `slice_manifest.json`; Terminal Staging JSONL Row is distinct from Standalone `TASK_RESULT.schema.json` Artifact which omits `record_type`):** Emit canonical 1-line JSON records — NEVER invent non-canonical target keys (`target_vi`, `target_en`, `translation`, `vi_target`, `proposed_vi`, `proposed_translation`; use `proposed_target` or `target`; `HOLD` or `needs_research: true` may omit target; `variants`/`source_variants` MUST be JSON arrays of strings, `needs_research` MUST be boolean):
   - Per-term proposal: `{"op":"new_term","term_cn":"...","proposed_target":"...","branch":"A","category":"character.name","chapters":[1,2],"variants":[],"needs_research":false,"anchor_quote":"...","evidence":"..."}` (include `w4_watchlist_entry` for Branch `B`/`C`)
   - Terminal row (even on zero-term windows): `{"record_type":"task_result","work_order_id":"WO_W2_01","role":"w2-glossary-miner","status":"DONE","covered_scope":"1-10","session_handle":"..."}` listing every chapter read in the window (including 0-candidate chapters) with `status` in:
   - `DONE`
   - `DONE_WITH_CONCERNS`
   - `BLOCKED`
   - `NEEDS_CONTEXT`
2. **Return Summary to Main (`<= 30` lines):** Report `work_order_id`, `status`, `session_handle` (if available), explicit `covered_scope` (all chapter numbers read, including 0-candidate chapters, preserved in transcript even when read-only), staging file path + SHA-256 (when write-enabled), counts of Branch A / B / C terms, zero-hit omissions, `Blocking (A/B)` vs `Non-blocking (C)` conflicts, and Hard Terms requiring W2 CEO `grilling`. On interruption, Main reconciles via `RESUME FIRST — RE-DISPATCH LAST`.
