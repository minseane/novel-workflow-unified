# Stage `W3_DIRECT` — Lane B Direct AI Translation (`zh -> vi`)

## 1. Purpose & Dual-Lane Position
`W3_DIRECT` is NWU's optional **Lane B (`agent_direct`)** translation stage that lets an operator translate a `W2`-verified batch directly inside their active AI IDE without requiring an external translation app (**Lane A `external_tbl`**). Both lanes share identical `W1`/`W2` inputs and feed identical `RAW0.txt` into `W4_READER_QA`, `W5_CORRECTION_EXPORT`, and `W6_LEARNING`.

- **Core Skill:** `.agents/skills/nwu-direct-translate/SKILL.md` (with `references/zh-vi-shift-left.md`)
- **Subagent Role Brief:** `workflow/subagents/w3-chunk-translator.md` (`depth = 1`, model-neutral)
- **Lane Choice Granularity:** Per-batch (`NOVEL_PROFILE.json#default_w3_lane` sets the novel default; `batch.py start --w3-lane` overrides at batch start; `batch.py switch-w3-lane` switches freely while `raw0_sha == None`).

---

## 2. Entry Gate & Hard Lane Lock
1. `W2` MUST have passed `integrity.py verify-w2-delivery` (or `verify-w2-zip`), locking `SOURCE_CLEAN.txt`, `BATCH_GLOSSARY.json`, `STYLE.yaml`, and `w4_watchlist`.
2. `BATCH_STATE.json#w3_lane` MUST equal `"agent_direct"`.
3. **Immutable `RAW0` Lane Lock:** Once `raw0_sha != None` (for either Lane A or Lane B, including legacy `v1.0.4` batches where `raw0_origin` is absent), `batch.py switch-w3-lane` fails closed (`exit 5`). To switch lanes before `RAW0` is bound:
   ```powershell
   python workflow/helpers/batch.py switch-w3-lane --novel <id> --batch <batch_id> --lane agent_direct --session <session_id> --json
   ```
   Every lane switch increments `w3_lane_generation` and invalidates prior generation workers.

---

## 3. Chunk Planning, Mega-Chapter Split & KV-Cache Input Pack
Dispatch chunks strictly through `batch.py w3-next` (never slice `SOURCE_CLEAN.txt` manually):
```powershell
# Recommended for multi-chunk batches (1 shared static prefix per Work Order + warm continuity):
python workflow/helpers/batch.py w3-next --novel <id> --batch <batch_id> --session <session_id> --mode continuous_work_order --max-chunks 5 --work-order-id WO_W3_01 --json
# Single-chunk sequential fallback:
python workflow/helpers/batch.py w3-next --novel <id> --batch <batch_id> --session <session_id> --mode sequential --json
```
1. **CJK Soft Budget (`3,800–4,500` CJK):** Packs contiguous `active_chapters` under `--soft-max-cjk` (default `4500`, soft floor `3800`) to maximize literary cohesion and keep context sharp.
2. **Mega-Chapter Multi-Piece Split (`> 7,500` CJK):** Any single chapter exceeding `--hard-split-cjk` (default `7500`) is split deterministically into `chunk_001a`, `chunk_001b`, `chunk_001c`, ... along scene breaks (`***`) or paragraph boundaries even when no `***` divider exists. Only subchunk `a` carries the chapter heading; subchunks `b/c...` omit duplicate headings and are stitched seamlessly by `merge-w3-direct`.
3. **KV-Cache Static-Top Pack (`staging/w3_chunks/packs/<chunk_id>_g<gen>_a<att>.pack.md`):**
   - **Static Top Prefix (supports BOTH `W3_DIRECT_BRIEF.md` adapter delivery and classic `STYLE.yaml` without duplicating `# CAST - CHARACTER GENDERS`):** Clean style rules + Pair-Wise Pronoun Matrix + Cast Gender table (strictly excluding Branch C ordinary words). In `--mode continuous_work_order`, written ONCE to `packs/<work_order_id>_static_prefix.md` and referenced by SHA across all chunks in the Work Order!
   - **Dynamic Bottom Payload:** Longest-match window `BATCH_GLOSSARY`, `w4_watchlist` (Branches B & C), window `NEGATIVE_KEEP`, relevant-filtered rolling `provisional_newterms` (retaining 100% SHA-bound `provisional_newterms_pins` while rendering terms matching current `source + next_head` plus the immediately preceding validated chunk for seam continuity), `prev_scene_v2` continuity tail (preferring prior Vietnamese output, including cross-batch `Reader_CURRENT` or adopted external `POSTED` tail on chunk 1), `next_head` lookahead from the next chapter in `active_chapters`, and the exact Chinese source slice.
4. **Ultra-Lean Main Orchestrator Default, Flexible Execution Modes, Sample-First Cadence & `context-budget` (`continuous_work_order` | `sequential` | `parallel_frozen`):**
   - **Ultra-Lean Main Orchestrator Default (`Q3` — Optimal Default, NOT a Primary-Evidence Ban):** During nominal `W3_DIRECT` execution, keep the Main orchestrator ultra-lean (orchestrate via `w3-next`, `validate-w3-chunk`, `w3-record`, and concise `TASK_RESULT`s without dumping full chapter prose into Main context). This is the optimal default — NEVER treat it as a prohibition against reading primary `SOURCE_CLEAN.txt` or chunk output whenever investigating a validation failure, continuity anomaly, or operator sample question.
   - **Sample-First 2-Option Cadence & Post-Pause Flexibility (`0` Hardcoded Chapter/TTL Limits):** Size `continuous_work_order` (`--max-chunks N`) dynamically from `volume_stats` + `nwu.py context-budget --json` (`0` hardcoded chapter counts or cache TTL thresholds). On new novels, voice shifts, or new arcs, offer 2 clear options in plain language (inspect Chunk 1 sample before scaling vs proceed directly to batch waves; **full bidirectional switch anytime** between Sample-First and Continuous Work Orders) leading with actual chapter counts/ranges from the real plan, validated-vs-durable status, and what happens after each choice (applying sample feedback to upcoming chunks / queuing W4 adjustments without promising mid-batch mutation of locked `STYLE.yaml` or direct overwrite of already-validated chunks, and never conflating a reporting pause with mandatory Drive sync). Check `python -B nwu.py context-budget --json` (`latest_request_tokens`, `idle_seconds`, `compactions_observed`, `pre_compaction_peak_tokens`, `projected_total_tokens`) before choosing `Warm Reuse | Shrink Window | Handoff + Rotate | Parallel Cold`. **Never default "cold cache -> rotate subagent":** when an operator pauses to read a Sample-First chunk before continuing, weigh (a) accumulated context size (small after Chunk 1), (b) re-prefill cost vs cold-start cost, (c) retained voice calibration & operator feedback from the sample session, and (d) next translation volume — reusing the calibrated translator (`Warm Reuse` or `Shrink Window`) whenever context is still light and feedback builds on the sample, or rotating (`Handoff + Rotate`) when accumulated history is heavy or the operator asks for a fresh direction (applying the 3-Branch Post-Compaction Rule and keeping `w3_translator_sessions` strictly isolated from `W4`). Follow `COMMUNICATION_PROTOCOL.md` (`F09`) when presenting samples and wave status in chat.
   - `--mode continuous_work_order --max-chunks <N> --work-order-id <id>` *(recommended for multi-chunk batches)*: claims a bounded contiguous frontier slice sharing 1 immutable static prefix file (`packs/<wo_id>_static_prefix.md`), preserving warm session continuity (`batch.py w3-next --attach-session` / `--session-ref` to reuse warm workers across contiguous chunks when headroom permits) and fail-closed `continuity_pin` / `W3_CONTINUITY_STALE` protection (see [BENCHMARK_PROTOCOL_G08.md](../BENCHMARK_PROTOCOL_G08.md)). Workers run `integrity.py validate-w3-chunk --check-only` read-only; Main validates & records chunks in order.
   - `--mode sequential`: claims 1 chunk at a time with inline static prefix and real translated Vietnamese `prev_scene_v2` from chunk `N-1`.
   - `--mode parallel_frozen --max-chunks N` (`<= 3`): dispatches up to `N` independent chunks concurrently with Chinese-tail frozen continuity (`prev_scene_mode: "frozen_source_tail"`), flagging inter-chunk seams (`W3SEAM_*`) for `W4` transition check.

---

## 4. `Cold-Shelf On-Demand Reference` (`W2 -> W3_DIRECT` Shift-Left)
- Full genre presets (`presets/genres/*.md`) are **NOT** stuffed into every chunk pack.
- Whenever a chunk enters an unexpected arc/register (e.g., sudden court etiquette, forensic scene, folk horror ritual, system UI rules) not yet covered in `STYLE.yaml`, the orchestrator or translator performs a **read-only Cold-Shelf lookup** against `user_config/presets/genres/<slug>.md` (if present), `presets/genres/<slug>.md`, and `.agents/skills/nwu-direct-translate/references/zh-vi-shift-left.md` **before finalizing that chunk** — shifting error prevention left into `W3_DIRECT` instead of waiting for `W4`.
- Mid-batch discoveries NEVER mutate locked `STYLE.yaml`; record candidate rules/terms in `newterms_<chunk_id>.tsv` or `staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"`).

---

## 5. Deterministic Validation, 3-Layer `RESUME FIRST` & Recording
1. **3-Layer Interrupted-Dispatch Reconciliation:**
   - Before re-translating any chunk after timeout, quota pause, or compaction, call `batch.py w3-next`.
   - If a chunk output already exists on disk (`CHUNK_OUTPUT_EXISTS_VALIDATE_FIRST`), validate and record it first.
   - If an active translator session handle exists (`CHUNK_HAS_RESUMABLE_SESSION`), resume that session in place via native runtime resume; only pass `--reclaim --attempt-id <new_id>` (or `--force-reclaim`) when the old session is confirmed unresumable.
2. **Per-Chunk Gate (`integrity.py validate-w3-chunk`):**
   ```powershell
   python workflow/helpers/integrity.py validate-w3-chunk --novel <id> --batch <batch_id> --chunk-id <chunk_id> --output <vi_path> --lane-generation <gen> --attempt-id <attempt_id> --newterms <tsv_path> --json
   ```
- **Natural Vietnamese Cadence & Shift-Left Slang/Profanity Fidelity (`Anti-Translationese` — `zh-vi-shift-left.md` §7.1, `L3` #7 & `WP-4`):** Eliminate stiff CN calques and adverb+verb tautologies (*"gắt gao nhìn chằm chằm"*, *"sinh mệnh thể"*, *"câu thông với"*, *"lối tuyến đường"*, *"gà bay chó chạy"*, stacked *"của"*) while preserving evocative Hán–Việt (zero mechanical `%` quotas or blind word substitutions). Translate internet slang, censored homophones, and explicit profanity (`J8`/`jer`/`草`/`你M`-class slang) faithfully in register per `CANON_STYLE.md` / `profanity_policy` — never leave raw slang untranslated and distinguish stylistic ALL-CAPS from platform filter evasion.
- **Deterministic Per-Chunk Checks (`validate-w3-chunk`):** Enforce calibrated `vi_nonws / zh_cjk` ratio (`>= 300` CJK), **short-chapter completeness checks** (`20..299` CJK ratio + zero-output guard for `1..19` CJK, `W3_SHORT_CHAPTER_TRUNCATED`), **target-language Vietnamese density (`VI_PASS | NON_VI_FAIL | UNCERTAIN`)** preserving bilingual terms/songs, **strict per-chapter/line `NEGATIVE_KEEP` CJK scoping** (anchors resolved before scrubbing; failing closed when `scope="line"` anchor is unresolved), source-aware repetition guard, `< 1%` FP structural advisories (`W3_ODD_DOUBLE_QUOTE_ADVISORY`, `W3_TRAILING_BRACKET_TRUNCATION_ADVISORY`, `W3_LARGE_PARAGRAPH_DELTA_ADVISORY` when `abs(rdr_p - src_p) > max(3, 15%)`), `newterms_*.tsv` + `ceo_lock` guard, and strict re-verification of actual PASS W2 delivery receipts (all 3 member SHAs) inside `w3-next`.
3. **Attempt-Scoped Recording (`batch.py w3-record`):**
   ```powershell
   python workflow/helpers/batch.py w3-record --novel <id> --batch <batch_id> --chunk-id <chunk_id> --session <session_id> --lane-generation <gen> --attempt-id <attempt_id> --input-pack-sha <sha> --output-sha <sha> --status validated --task-result <json> --json
   ```
   Rejects stale `(w3_lane_generation, attempt_id, input_pack_sha256)` fail-closed (`STALE_ATTEMPT_REJECTED`, exit `5`), persists attempt-scoped `TASK_RESULT`, and tracks every translator session in `w3_translator_sessions`.

---

## 6. Seamless Merge & `W4` Intake Handoff (`CONTAMINATED` Guard)
1. After every planned chunk reaches `validated`, assemble the batch draft:
   ```powershell
   python workflow/helpers/integrity.py merge-w3-direct --novel <id> --batch <batch_id> --json
   ```
   - Re-hashes every chunk output and `newterms_*.tsv` under `.novel.lock` (closing TOCTOU drift).
   - Stitches mega-chapter subchunks (`a/b/c...`) seamlessly into canonical chapters (`staging/W3_DIRECT_MERGED_RAW0.txt`), verifies zero stale `continuity_pin` (`W3_CONTINUITY_STALE`), merges `staging/w3_newterms_merged.json`, idempotently enqueues `W3NT_*` and `parallel_frozen` `W3SEAM_*` items into `staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"`), and pins `w3_merged_raw0_sha` + `w3_merged_chunks_fingerprint` in `BATCH_STATE.json`.
2. Bind `RAW0.txt` and enter `W4_READER_QA` using a **fresh W4 session** (distinct from every ID in `w3_translator_sessions`):
   ```powershell
   python workflow/helpers/integrity.py intake-raw0 --novel <id> --batch <batch_id> --raw0 <staging/W3_DIRECT_MERGED_RAW0.txt> --delivery-id <delivery_id> --origin w3_direct --session <w4_fresh_session> --json
   ```
   - Sets `raw0_origin: "w3_direct"` and leaves `gui_imported: false` (valid for Lane B without faking GUI import!).
   - Verifies the incoming file SHA matches `w3_merged_raw0_sha`.
   - If `--session` matches any session in `w3_translator_sessions`, marks `w3_contamination_flag: "CONTAMINATED"` — `W4` MUST switch to a clean independent session before closing Gate `A51`.
