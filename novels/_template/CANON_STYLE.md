# CANON_STYLE — `__NOVEL_ID__`

> **Authority File · Novel style.** Edit the relevant passage directly. Keep the speaker, addressee and scene that explain a change. Keep administrative notes out of the translation brief.

## Section `S01_VOICE_AND_PRONOUNS` — Voice, Register & Pair-Wise Pronouns
Record what each person actually says in context. Keep an uncertain identity or relationship open. Use a neutral rendering where the source leaves it unstated.
- Preserve exact source meaning (causality, negation, conditionals, numbers/units, speaker attribution) without omitting clauses or inventing plot details, while phrasing narrative and dialogue in natural, fluent Vietnamese cadence rather than stiff word-for-word calques.
- **Pair-Wise Pronouns & Forms of Address (`speaker <-> listener`):** Record supported choices in each direction for a specific pair (`ta/ngươi`, `tôi/cô`, `tôi/anh`, `cậu/tớ`, `huynh/đệ`, `hắn/nàng`, etc.) based on relationship, age, hierarchy, intimacy, and setting; maintain strict continuity across dialogue turns, scenes, and chapters.
- **Voice and address:** Compare the same speaker addressing the same listener across scenes. A warmer line may keep the pronoun and change the title, phrasing or rhythm. Record a genuine change of address with its cue.
- **Explicit Shift-Trigger Rule (Zero Silent Drift):** A locked character pair's pronouns may shift ONLY when the source text depicts an explicit relationship change, emotional escalation/sarcasm, disguise/identity reveal, or public-vs-private register switch; never silently drift mid-scene or mid-chapter.
- **Multi-Interlocutor Isolation:** Keep asymmetric pairs distinct — when one character speaks to Interlocutor A vs Interlocutor B with different intimacy or social status, never let Pair A's pronouns bleed into Pair B.
- **Anti-Translationese & Hán–Việt Conservation:** Eliminate stiff CN calques and pleonasms (adverb+verb tautologies, literal compound calques, stacked possessives, rigid `CN` clause order) in favor of natural Vietnamese rhythm while **preserving evocative Hán–Việt** suited to the genre — never impose numeric `%` Hán–Việt quotas or mechanically replace Hán–Việt terms.

| Speaker | Addressee | Chapter Range | Self-Reference | Address Form | Shift Trigger / Context |
|---|---|---|---|---|---|
| *(Narrator)* | *(Reader)* | `C1+` | — | — | Giọng kể nền & ngôi kể (tùy chỉnh theo truyện; ghi rõ mốc chương như `C1–C120` -> `C121+` khi quan hệ đổi) |

## Section `S02_TERMINOLOGY_AND_NAMING` — Sino-Vietnamese, Native Vietnamese & Latin Naming
- Use natural Sino-Vietnamese for proper names, titles, realms, factions, and formal techniques, while choosing clear native Vietnamese for everyday actions, descriptive prose, and idioms; use the agreed rendering for the active edition, chapter and sense. For an ordinary use of the same word, follow the scene.
- Do not translate ordinary single-character words into specialized proper nouns when context clearly signals literal everyday usage.

## Section `S03_SLANG_MEME_AND_TONE` — Slang, Memes, Parody & Scene Registers
- Render internet slang, idioms, humor, and dialogue banter for Vietnamese reader comprehension and emotional tone rather than literal character-by-character glosses, preserving comedic timing and character voice.
- Không tự thêm `—` hay cặp `— ... —` để chen ý. Chỉ giữ khi nguyên tác thật sự ngắt mạch và cách ngắt ấy tự nhiên trong ngôn ngữ đích. Tôn trọng quy ước thoại đã chọn. Tiếng Việt không dùng `——`, rất hạn chế `—` đơn. Ưu tiên viết liền mạch hoặc dùng `, : ; . ... (...)`.
- Chọn thán từ theo người nói và sắc thái của cảnh. Giữ câu cửa miệng và lặp có dụng ý, sửa chỗ lặp do quán tính.

## Section `S04_CONCRETE_ERROR_EXAMPLES` — Good vs Bad Translation Examples
- Eliminate stiff machine-translation calques (`BEFORE (wrong) -> AFTER (right)`): `"hắn tiến hành một phen quan sát đối với hoàn cảnh xung quanh" -> "hắn quét mắt quan sát xung quanh"`; `"nói không ra lời tới" -> "cứng họng chẳng nói nên lời"`.
- Avoid universal basic translation pitfalls across genres: awkward passive/prepositional overuse (`đối với/bị/được` where active Vietnamese is natural), dropped clauses or reversed negation, broken dialogue attribution or silent pronoun drift, flat literal idiom glosses, and inconsistent numbers/units or dialogue punctuation. Add novel-specific BEFORE/AFTER examples here only when the external translator actually improves from them; move stubborn repetitive patterns to `DOMAIN_ERRORS_AND_LORE.md` for W4 radar instead of bloating `STYLE.yaml`.

## Section `S05_EXCEPTIONS` — Style exceptions
<!-- Keep the actual wording, speaker, audience and situation where this exception applies. -->
