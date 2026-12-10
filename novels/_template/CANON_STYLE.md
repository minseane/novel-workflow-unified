# CANON_STYLE — `__NOVEL_ID__`

> **Authority File (Tier 2 — Universal Starter Baseline).** Keep rules concise, concrete, and directly tied to translation decisions. Every rule MUST carry a unique `(section_id, rule_id)` and lifecycle status (`active` | `candidate` | `imported`). Never place raw issue IDs, SHA-256 digests, file paths, or changelogs inside projected `STYLE.yaml`. Tailor these starter rules to the novel's genre and pronoun hierarchy as batches progress through W1–W6.

## Section `S01_VOICE_AND_PRONOUNS` — Voice, Register & Pair-Wise Pronouns
- `[rule_id: S01-BASE-01]` `[status: active]` `[scope: global]` Preserve exact source meaning (causality, negation, conditionals, numbers/units, speaker attribution) without omitting clauses or inventing plot details, while phrasing narrative and dialogue in natural, fluent Vietnamese cadence rather than stiff word-for-word calques.
- `[rule_id: S01-BASE-02]` `[status: active]` `[scope: global]` **Pair-Wise Pronoun & Addressing Lock (`speaker <-> listener`):** Define and lock pronouns per specific character pair (`ta/ngươi`, `tôi/cô`, `tôi/anh`, `cậu/tớ`, `huynh/đệ`, `hắn/nàng`, etc.) based on relationship, age, hierarchy, intimacy, and setting; maintain strict continuity across dialogue turns, scenes, and chapters.
- `[rule_id: S01-BASE-03]` `[status: active]` `[scope: global]` **Explicit Shift-Trigger Rule (Zero Silent Drift):** A locked character pair's pronouns may shift ONLY when the source text depicts an explicit relationship change, emotional escalation/sarcasm, disguise/identity reveal, or public-vs-private register switch; never silently drift mid-scene or mid-chapter.
- `[rule_id: S01-BASE-04]` `[status: active]` `[scope: global]` **Multi-Interlocutor Isolation:** Keep asymmetric pairs distinct — when one character speaks to Interlocutor A vs Interlocutor B with different intimacy or social status, never let Pair A's pronouns bleed into Pair B.
- `[rule_id: S01-BASE-05]` `[status: active]` `[scope: global]` **Anti-Translationese & Hán–Việt Conservation:** Eliminate stiff CN calques and pleonasms (adverb+verb tautologies, literal compound calques, stacked possessives, rigid `CN` clause order) in favor of natural Vietnamese rhythm while **preserving evocative Hán–Việt** suited to the genre — never impose numeric `%` Hán–Việt quotas or mechanically replace Hán–Việt terms.

| Speaker | Addressee | Chapter Range | Self-Reference | Address Form | Shift Trigger / Context |
|---|---|---|---|---|---|
| *(Narrator)* | *(Reader)* | `C1+` | — | — | Giọng kể nền & ngôi kể (tùy chỉnh theo truyện; ghi rõ mốc chương như `C1–C120` -> `C121+` khi quan hệ đổi) |

## Section `S02_TERMINOLOGY_AND_NAMING` — Sino-Vietnamese, Native Vietnamese & Latin Naming
- `[rule_id: S02-BASE-01]` `[status: active]` `[scope: global]` Use natural Sino-Vietnamese for proper names, titles, realms, factions, and formal techniques, while choosing clear native Vietnamese for everyday actions, descriptive prose, and idioms; follow `BATCH_GLOSSARY.json` verbatim whenever a canonical term is provided.
- `[rule_id: S02-BASE-02]` `[status: active]` `[scope: global]` Do not translate ordinary single-character words into specialized proper nouns when context clearly signals literal everyday usage.

## Section `S03_SLANG_MEME_AND_TONE` — Slang, Memes, Parody & Scene Registers
- `[rule_id: S03-BASE-01]` `[status: active]` `[scope: global]` Render internet slang, idioms, humor, and dialogue banter for Vietnamese reader comprehension and emotional tone rather than literal character-by-character glosses, preserving comedic timing and character voice.

## Section `S04_CONCRETE_ERROR_EXAMPLES` — Good vs Bad Translation Examples
- `[rule_id: S04-BASE-01]` `[status: active]` `[scope: global]` Eliminate stiff machine-translation calques (`BEFORE (wrong) -> AFTER (right)`): `"hắn tiến hành một phen quan sát đối với hoàn cảnh xung quanh" -> "hắn quét mắt quan sát xung quanh"`; `"nói không ra lời tới" -> "cứng họng chẳng nói nên lời"`.
- `[rule_id: S04-BASE-02]` `[status: active]` `[scope: global]` Avoid universal basic translation pitfalls across genres: awkward passive/prepositional overuse (`đối với/bị/được` where active Vietnamese is natural), dropped clauses or reversed negation, broken dialogue attribution or silent pronoun drift, flat literal idiom glosses, and inconsistent numbers/units or dialogue punctuation. Add novel-specific BEFORE/AFTER examples here only when the external translator actually improves from them; move stubborn repetitive patterns to `DOMAIN_ERRORS_AND_LORE.md` for W4 radar instead of bloating `STYLE.yaml`.

## Section `S05_CEO_LOCKS_AND_EXCEPTIONS` — Locked Exceptions
<!-- Record CEO-locked stylistic exceptions specific to this novel with explicit scope and approval evidence. -->
