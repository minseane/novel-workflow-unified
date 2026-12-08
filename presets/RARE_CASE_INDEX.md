# NWU Rare Case Index (`G12` Trigger-Driven Cold-Shelf)

> **Purpose:** Keep baseline NWU stage instructions and `STYLE.yaml` lean for standard batches while giving agents deterministic **on-demand lookup triggers** (`RC-01` through `RC-06`) when real novel artifacts exhibit rare, high-risk edge cases.
> **Load Rule:** Do NOT pre-load Cold-Shelf modules unless an observed `Trigger` matches active source or QA evidence. Never invent rare problems that do not exist in the current batch.

---

## 1. Trigger Matrix (`RC-01` .. `RC-06`)

### `RC-01` — Multi-Witness / Divergent Edition Source Anomaly
- **Trigger:** Two or more candidate raw files in `SOURCE/` differ in chapter numbering, total chapter count, missing body paragraphs (`BODY_MISSING` vs `TITLE_ONLY`), or broken witness encoding.
- **Evidence Required:** `batch.py probe-source` or `integrity.py bridge-guard` output naming affected chapters/editions + concrete byte/chapter diff across `SOURCE/WITNESSES/`.
- **Handling Protocol:** Pin authoritative primary edition and supplement rules in `CHAPTER_MAP.csv`, log witness evidence in `W1`, record any follow-up `W4` inspection item in `WORKFLOW_FEEDBACK_QUEUE.jsonl`, and resolve via `W1` CEO Gate (`grilling`) before entering `W2`.
- **Negative Example:** Silently concatenating two editions without `CHAPTER_MAP.csv` pinning, or patching a missing chapter from memory without witness evidence.
- **Active Consumer:** [workflow/stages/W1_SOURCE.md](../workflow/stages/W1_SOURCE.md), [.agents/skills/nwu-source/SKILL.md](../.agents/skills/nwu-source/SKILL.md)

### `RC-02` — Hybrid-Genre Tone / Register Clash
- **Trigger:** Active chapters blend incompatible narrative registers (e.g., Xuanhuan/Xianxia archaic dialogue abruptly switching to modern workplace slang, sci-fi tech specs, or fourth-wall system humor) in ways that single-genre defaults flatten.
- **Evidence Required:** Direct Chinese passages from `SOURCE_CLEAN.txt` showing the tonal shift + active `primary_genre` / `secondary_mixins` in `NOVEL_PROFILE.json`.
- **Handling Protocol:** Consult Cold-Shelf `presets/genres/*.md` read-only (`<= 2` secondary mixins) during `W2`/`W3_DIRECT`. During `W2` (before delivery lock), encode concrete character/context switching rules and counter-examples inside `STYLE.yaml` (`translation: |-`) rather than adding abstract adjectives. During `W3_DIRECT` (after `W2` lock), NEVER mutate locked `STYLE.yaml` (which triggers `W3_W2_ARTIFACT_DRIFT`); apply the read-only preset guidance directly to the chunk and log candidate rules/terms in `staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"`) or `newterms_*.tsv`.
- **Negative Example:** Auto-overwriting a novel's existing `CANON_STYLE.md` or forcing uniform modern slang over classical sect dialogue (`Zero Live-Link`).
- **Active Consumer:** [presets/README.md](README.md), [workflow/stages/W2_TERMINOLOGY.md](../workflow/stages/W2_TERMINOLOGY.md), [workflow/stages/W3_DIRECT.md](../workflow/stages/W3_DIRECT.md)

### `RC-03` — Cross-Batch Polysemy Drift & Late Proper-Noun Collision
- **Trigger:** An established term in `MASTER_GLOSSARY.json` or an approved prior `Reader` acquires a distinct contextual meaning, homograph collision, or faction-specific alias inside a newly onboarded batch.
- **Evidence Required:** Matching context excerpts from prior canon (`Reader` / `MASTER_GLOSSARY.json`) alongside the colliding passage in `SOURCE_CLEAN.txt`.
- **Handling Protocol:** Apply the **3-Branch Polysemy Routing** in `W2`: unambiguous global rename (`update`), strictly context-scoped entry (`W4_WATCHLIST` + disambiguation note), or unresolved semantic split escalated to `grilling` at W2 CEO Gate; protect compound longest-match precedence over short substrings.
- **Negative Example:** Running blind `Replace All` in `W4`/`W5` across all occurrences of the ambiguous root word.
- **Active Consumer:** [workflow/stages/W2_TERMINOLOGY.md](../workflow/stages/W2_TERMINOLOGY.md), [.agents/skills/nwu-terminology/SKILL.md](../.agents/skills/nwu-terminology/SKILL.md), [workflow/stages/W4_READER_QA.md](../workflow/stages/W4_READER_QA.md)

### `RC-04` — Mega-Chapter (`> 7,500` CJK) Subchunk Seam & Continuation Drift
- **Trigger:** `batch.py w3-next` splits a long chapter into `is_subchunk: true` segments (`chunk_XXXa`, `chunk_XXXb`, ...) or executes in `parallel_frozen` across non-validated chunk boundaries (`w4_seam_check_required: true`).
- **Evidence Required:** `BATCH_STATE.json#w3_chunks` showing `is_subchunk: true` OR queued `W3SEAM_*` items in `staging/WORKFLOW_FEEDBACK_QUEUE.jsonl`.
- **Handling Protocol:** Continuation sub-chunks (`subchunk_index > 0`) MUST suppress duplicate `Chương X` headings and continue pronoun/tense register from the immediately preceding validated chunk (`continuous_session_in_order` or sequential `validated_vi_tail`); in `W4`, inspect every flagged boundary and `W3SEAM_*` queue entry explicitly before acknowledging `0 PENDING`.
- **Negative Example:** Emitting a second `Chương X` heading in subchunk `b`, translating subchunk `b` with shifted pronouns, or closing `W4` while `W3SEAM_*` remains `PENDING`.
- **Active Consumer:** [workflow/stages/W3_DIRECT.md](../workflow/stages/W3_DIRECT.md), [workflow/subagents/w3-chunk-translator.md](../workflow/subagents/w3-chunk-translator.md), [workflow/stages/W4_READER_QA.md](../workflow/stages/W4_READER_QA.md)

### `RC-05` — High-Density LitRPG / System UI / Stat-Table Formatting
- **Trigger:** Source chapters contain bracketed system prompts, skill trees, attribute tables, numeric progression blocks, or embedded status panels where punctuation, indentation, or nested labels frequently corrupt during translation.
- **Evidence Required:** Literal Chinese system-block samples from `SOURCE_CLEAN.txt` (verified `batch.py slice-window` excerpt).
- **Handling Protocol:** Load read-only Cold-Shelf `presets/genres/game_fanfic_system.md` or `presets/genres/apocalypse_infinite_flow.md` (plus the active novel's `DOMAIN_ERRORS_AND_LORE.md`), preserve structural delimiters (`[ ]`, line breaks, stat labels) consistently with `NEGATIVE_KEEP.jsonl`, and audit converted Vietnamese system blocks for calqued stat names and dropped rows during `W4`.
- **Negative Example:** Paraphrasing structured stat blocks into run-on prose or silently fixing viewer line-wrap quirks inside canonical `Reader_CURRENT.txt`.
- **Active Consumer:** [presets/genres/game_fanfic_system.md](genres/game_fanfic_system.md), [workflow/stages/W3_DIRECT.md](../workflow/stages/W3_DIRECT.md), [workflow/stages/W4_READER_QA.md](../workflow/stages/W4_READER_QA.md)

### `RC-06` — Post-Export Canon / Arc Revision (Level 3 Maintenance)
- **Trigger:** An operator requests a retrospective canon change affecting already-exported batches, approved lore/glossary terms, or chapters near `POSTED` / `ADOPTED_EXTERNAL_POSTED` boundaries.
- **Evidence Required:** User maintenance request in `W5`/`W6` naming canonical term/event changes + active `exports/` history and `CHAPTER_MAP.csv` `posted` flags.
- **Handling Protocol:** Classify explicitly under **Level 3 (`Canon / Arc Revision`)**, freeze prior export lineage via `export.py freeze-exports`, apply Tier-2 authority deltas through `guarded_patch.py commit-deltas` (`--stage-context maintenance`), enforce `POSTED` / `--ceo-override-posted` + `--ceo-republish-receipt` locks without rewriting historical exports in place, and close cross-JOB root causes via `/w6` if recurring.
- **Negative Example:** Editing `FULL_Reader.txt` inside a previously shipped export directory or silently overwriting `POSTED` chapters without CEO lock overrides.
- **Active Consumer:** [workflow/stages/W5_CORRECTION_EXPORT.md](../workflow/stages/W5_CORRECTION_EXPORT.md), [workflow/stages/W6_LEARNING.md](../workflow/stages/W6_LEARNING.md)

---

## 2. `NEVER_COLD_SHELF` Safety Boundary (Always-On Core)

The following invariants are **hard always-on governance** enforced by Python helpers and [the safety invariants rule](../.agents/rules/nwu-safety-invariants.md). They MUST **never** be demoted to optional or trigger-only Cold-Shelf docs:
1. Immutable `SOURCE/ORIGINAL/`, `SOURCE/WITNESSES/`, and post-`RAW0` bound batch artifacts (`W3` Lane Lock once `raw0_sha != None`).
2. Strict novel isolation (zero cross-novel or novel-to-Core leakage).
3. Zero blind `Replace All` (`2–3` sentences context required; respect `NEGATIVE_KEEP.jsonl` & `ceo_lock`).
4. No fake passing states (`FORMAT_PASS != SEMANTIC_PASS`, `SELF_REVIEW != INDEPENDENT`, strict `A51` `INDEPENDENT` blind QA with `w3_contamination_flag` isolation).
5. `POSTED` and `ADOPTED_EXTERNAL_POSTED` chapter protection (`chapter_byte_sha256`, `--ceo-override-posted`, `--ceo-republish-receipt`).
6. Guarded atomic writes (`guarded_patch.py`, WAL intent recovery, `realpath()` containment, lock hygiene).
7. Tier-3 quiescent Core patching (`system-stage` -> staging candidate tests + QA -> `system-apply`).
8. Transparent `BEFORE/AFTER` traceability on every canonical Reader/Glossary edit.
9. `Fix-Loop Cap = 2` and mandatory `grilling` at `W1`/`W2`/`W4` CEO gates (with labeled `[Recommended Default]`).
10. `0 PENDING` on `WORKFLOW_FEEDBACK_QUEUE.jsonl`, local-first `Data-Egress Gate`, and 3-layer `RESUME FIRST — RE-DISPATCH LAST`.
