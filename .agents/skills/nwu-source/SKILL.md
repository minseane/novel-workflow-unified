---
name: nwu-source
description: "Executes NWU Stage W1 (JOB1_SOURCE) /new onboarding, Source Tổng probing, edition pinning, Bridge Guard checks, lossless GB18030-to-UTF-8 transcoding, CHAPTER_MAP.csv delta staging, TITLE_ONLY vs BODY_MISSING hard gating, false_heading_guards[] verification, and late-witness proof rebinding. Does NOT mine terminology (nwu-terminology), review Vietnamese prose (nwu-reader-qa), or commit/deliver files (nwu-file-integrity)."
---

# `nwu-source` (`W1` / `JOB1_SOURCE`)

Follow canonical contract [workflow/stages/W1_SOURCE.md](../../../workflow/stages/W1_SOURCE.md) and [CLI_INTERFACE.md](../../../workflow/helpers/CLI_INTERFACE.md):
1. **Boundary:** Owns `/new` Step 0 Triage (`Q&A | BARE_/NEW_STOP | EXISTING_NOVEL_DISPATCH | NEW_NOVEL`, `<= 2` normal supplemental turns, IDE wording "Antigravity và Gemini", no default account-count/shared-workspace question, same optional sharing guidance + Variant A/support prompt for Tasks setup, Hako opt-in only for self-declared Hako users), `Source Tổng` probe/convert, edition pinning, `CHAPTER_MAP.csv` deltas, `SOURCE/CORRECTED/`, and `SOURCE_CLEAN.txt`. Never mutates `SOURCE/ORIGINAL/`, `SOURCE/WITNESSES/`, `RAW0.txt`, or `Reader_CURRENT.txt`.
2. **Pre-Flight & Slot:** Run `integrity.py bridge-guard`, `batch.py parse-range`, and `batch.py start` (atomic lock + Bridge Guard + range/dir uniqueness + Tier-2 snapshot). Enforce 4-layer storage separation: persist operator preferences (`lang_proficiency`, `session_habit`, `tool_decisions` incl. `gemini-tasks`/`antigravity-remote-control`) strictly in `user_config/USER_PREFERENCES.json` (zero communication-level fields, zero schema expansion, never store Drive ACL or account counts).
3. **Lossless Clean & Gates:** Run `batch.py check-source --build-map` (`0 \ufffd`, lossless `GB18030 -> UTF-8`, exact byte preservation under `false_heading_guards[]`, hard gate on unclassified or unresolved `BODY_MISSING` without restored body or `--exclude-chapters --reason`). Before reusing `w1-source-auditor` across multiple heavy source slices, check `nwu.py context-budget --json` (`Warm Reuse | Handoff + Rotate`). Stage `chapter_map_delta.jsonl` for `nwu-file-integrity`.
4. **Closeout:** Run mandatory W1 CEO Gate via `grilling` (with `[Recommended Default]`), queue any mid-run notes in `staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"`), verify `SOURCE_CLEAN.txt` SHA-256, and hand off to `nwu-terminology`.

Detailed transcode, `TITLE_ONLY`/`BODY_MISSING`, guard, and late-witness rules: [source-integrity.md](./references/source-integrity.md).

**Optional Hako retrieval.** Only on request, preview the authorized series with `--plan` and choose volumes, a range or individual chapters. Keep the saved crawl separate from canonical source files. Reuse the matching crawl directory for resume, `--update` or offline `--rebuild`. Treat `--for-adoption` output as a candidate mapping. Verify IDs and chapter coverage before adoption. Respect access denials and stop on rate limits.
