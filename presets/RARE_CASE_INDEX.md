# NWU Rare Case Index (`G12` Trigger-Driven Cold-Shelf)

> **Purpose:** Keep baseline NWU stage instructions and `CANON_STYLE.md` lean for standard batches while giving agents deterministic **on-demand lookup triggers** (`RC-01` through `RC-06`) when real novel artifacts exhibit rare, high-risk edge cases.
> **Load Rule:** Do NOT pre-load Cold-Shelf modules unless an observed `Trigger` matches active source or QA evidence. Never invent rare problems that do not exist in the current batch.

---

## 1. Trigger Matrix (`RC-01` .. `RC-06`)

### `RC-01` — Multi-Witness / Divergent Edition Source Anomaly
- **Trigger:** Two or more candidate raw files in `SOURCE/` differ in chapter numbering, total chapter count, missing body paragraphs (`BODY_MISSING` vs `TITLE_ONLY`), or broken witness encoding.
- **Evidence Required:** `batch.py probe-source` output naming affected chapters/editions + concrete byte/chapter diff across `SOURCE/WITNESSES/`.
- **Method.** Compare the primary edition with a witness only at disputed passages. Keep each edition separate and continue from the last aligned event.
- **Negative Example:** Silently concatenating two editions without `CHAPTER_MAP.csv` pinning, or patching a missing chapter from memory without witness evidence.
- **Active Consumer:** [workflow/stages/W1_SOURCE.md](../workflow/stages/W1_SOURCE.md)

### `RC-02` — Hybrid-Genre Tone / Register Clash
- **Trigger:** Active chapters blend incompatible narrative registers (e.g., Xuanhuan/Xianxia archaic dialogue abruptly switching to modern workplace slang, sci-fi tech specs, or fourth-wall system humor) in ways that single-genre defaults flatten.
- **Evidence Required:** Direct Chinese passages from `SOURCE_CLEAN.txt` showing the tonal shift + active `primary_genre` / `secondary_mixins` in `NOVEL_PROFILE.json`.
- Decide how the same speaker addresses each listener. Keep approved directed switches in CAST_RELATIONS.json and narrative counterexamples in CANON_STYLE.md. Check the current Direct brief or external style file, and carry later corrections to affected scenes.
- **Negative Example:** Auto-overwriting a novel's existing `CANON_STYLE.md` or forcing uniform modern slang over classical sect dialogue (`Zero Live-Link`).
- **Active Consumer:** [presets/README.md](README.md), [workflow/stages/W2_TERMINOLOGY.md](../workflow/stages/W2_TERMINOLOGY.md), [workflow/stages/W3_DIRECT.md](../workflow/stages/W3_DIRECT.md)

### `RC-03` — Cross-Batch Polysemy Drift & Late Proper-Noun Collision
- **Trigger:** An established term in `MASTER_GLOSSARY.json` or an approved prior `Reader` acquires a distinct contextual meaning, homograph collision, or faction-specific alias inside a newly onboarded batch.
- **Evidence Required:** Matching context excerpts from prior canon (`Reader` / `MASTER_GLOSSARY.json`) alongside the colliding passage in `SOURCE_CLEAN.txt`.
- **Handling Protocol:** Compare prior and new scenes separately and resolve under [W2_TERMINOLOGY.md](../workflow/stages/W2_TERMINOLOGY.md): keep entity renames (`adjust_master` preserving `canonical_id`) distinct from genuine multi-sense entries (`senses[]` + distinguishing cues in `usage_note`, verified in emitted W3/W4 packets). If meaning remains unclear, raise an open question at the W2 gate instead of defaulting to Branch C; use longest-match to locate overlapping entries, never to adjudicate sense blindly.
- **Negative Example:** Running blind `Replace All` in `W4`/`W5` across all occurrences of an ambiguous root word, or forcing a work title and an ordinary verb sharing the same root into one rigid string.
- **Active Consumer:** [workflow/stages/W2_TERMINOLOGY.md](../workflow/stages/W2_TERMINOLOGY.md), [workflow/stages/W3_DIRECT.md](../workflow/stages/W3_DIRECT.md), [workflow/stages/W4_READER_QA.md](../workflow/stages/W4_READER_QA.md)

### RC-04 · Long chapter and continuity across scenes
- **Trigger:** A chapter is split by line range or adjacent passages are translated independently.
- **Check.** Compare the last translated line with the next source fragment. Preserve the speaker and avoid duplicated joins or skipped dialogue.
- Continue from the previous translation. Keep the chapter title only at the start. Compare both sides of the seam, including punctuation, speaker and intentional breaks. Check affected neighbours after changes.
- **Negative Example:** Duplicating the chapter heading or changing pronouns halfway through a scene without checking the join.
- **Active Consumer:** [workflow/stages/W3_DIRECT.md](../workflow/stages/W3_DIRECT.md), [workflow/subagents/w3-chunk-translator.md](../workflow/subagents/w3-chunk-translator.md), [workflow/stages/W4_READER_QA.md](../workflow/stages/W4_READER_QA.md)

### `RC-05` — High-Density LitRPG / System UI / Stat-Table Formatting
- **Trigger:** Source chapters contain bracketed system prompts, skill trees, attribute tables, numeric progression blocks, or embedded status panels where punctuation, indentation, or nested labels frequently corrupt during translation.
- **Evidence Required:** Literal Chinese system-block samples from `SOURCE_CLEAN.txt` (verified `batch.py slice-window` excerpt).
- **Handling Protocol:** Load read-only Cold-Shelf `presets/genres/game_fanfic_system.md` or `presets/genres/apocalypse_infinite_flow.md` (plus the active novel's `DOMAIN_ERRORS_AND_LORE.md`), preserve structural delimiters (`[ ]`, line breaks, stat labels) consistently with `NEGATIVE_KEEP.jsonl`, and audit converted Vietnamese system blocks for calqued stat names and dropped rows during `W4`.
- **Negative Example:** Paraphrasing structured stat blocks into run-on prose or silently fixing viewer line-wrap quirks inside canonical `Reader_CURRENT.txt`.
- **Active Consumer:** [presets/genres/game_fanfic_system.md](genres/game_fanfic_system.md), [workflow/stages/W3_DIRECT.md](../workflow/stages/W3_DIRECT.md), [workflow/stages/W4_READER_QA.md](../workflow/stages/W4_READER_QA.md)

### RC-06 · A decision changes after delivery
- **Trigger:** The reader changes a name or a relationship after earlier chapters have circulated.
- **Evidence Required:** Compare the original instruction, edition, text sent, chapter range and revised request. Ask whether it applies going forward, to the current batch or retrospectively if this changes the work.
- **Handling Protocol:** Keep the prior copy and its provenance. Compare earlier and current passages separately. Keep original exports unchanged. Preview affected titles, aliases and inflections alongside an unaffected use. Review the changed scope and deliver a new version only when requested.
- **Negative Example:** A nickname in a flashback can remain correct after a coronation. Updating every occurrence would erase the chronology.
- **Active Consumer:** W2 resolves scope, W4 checks meaning, W5 delivers and W6 retains the decision and exceptions. Website changes require separate authorization.

---

## 2. `NEVER_COLD_SHELF` Safety Boundary (Always-On Core)

Keep these protections in view even when no rare case applies.
1. Immutable `SOURCE/ORIGINAL/`, `SOURCE/WITNESSES/`, and post-`RAW0` bound batch artifacts (`W3` Lane Lock once `raw0_sha != None`).
2. Strict novel isolation. Only Main at NEW may consult general methods under NEW.md. Never transfer story data or open another novel’s Master, CAST, SOURCE or batches.
3. Check each occurrence in context and respect scoped exceptions. Avoid blind replacement.
4. Review in a fresh bilingual context. Independent A examines actual changes and consequential KEEP against the original. Obtain the reader’s decision before replacing the current text.
5. Preserve earlier deliveries, legacy posted evidence and settled choices. Check the live destination independently.
6. Guard file writes, verify paths and compare before and after. Reconcile interrupted transactions before retrying.
7. Keep project decisions local. Share only a sanitized reproduction of a general tool defect.
