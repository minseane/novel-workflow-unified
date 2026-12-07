# QA Evidence, `NEGATIVE_KEEP` & Independent Review Reference (`nwu-reader-qa`)

Detailed rubrics, schemas, and adjudication protocols for NWU Stages W4 and W5 (`JOB3_REVIEW_ONLY`).

## 1. Severity Classification & Autonomy Matrix

| Level | Category | Examples (Generic) | Autonomy & Gate Rule |
|---|---|---|---|
| **A (Blocking)** | Fidelity, Integrity & Lock Safety | Missing/duplicated paragraph, hallucination, reversed negation/causality, wrong speaker/character identity, narrative-layer bleed, leftover CJK, broken chapter heading, corrupted number/unit, violated `ceo_lock` term. | Routine clear-cut fixes applied via `nwu-file-integrity`; MUST pass `review_mode == "INDEPENDENT"` matching `finding_id` + `input_sha256` before `A51`. |
| **B (Blocking)** | Terminology, Polysemy, Pronouns & Basic Prose Integrity | Branch B over-applied on an ordinary noun; Branch C proper noun translated literally; half-translated term in same paragraph (`inconsistent`); **silent pair-wise pronoun/register drift** (`speaker <-> listener` shifting mid-scene/chapter or bleeding across interlocutors without a source shift trigger); stiff MT calque distorting tone or dialogue flow. | Fix via contextual adjudication (never blind `Replace All`); silent pronoun drift MUST also trigger a Layer-3 multi-family sweep across the batch; MUST pass `review_mode == "INDEPENDENT"` before `A51`. |
| **C (Non-blocking)** | Style Polish & Optional Flow | Minor rhythm tweak, optional synonym preference where meaning and tone are already accurate and natural. | Apply only if clearly improving readability without altering locked meaning; never churn clean prose or inflate fix loops. |

## 2. Contextual Adjudication & `NEGATIVE_KEEP.jsonl` Protocol
Every `radar.py scan` or `radar.py sweep-family` hit MUST pass a 4-step contextual check:
1. **Read 2–3 full sentences** of both `SOURCE_CLEAN.txt` and `Reader_CURRENT.txt` around the hit.
2. **Apply longest-match first:** Check whether the hit is a substring of a longer compound term or idiomatic phrase before evaluating the shorter stem.
3. **Check locks & keep records:**
   - If the target matches a `ceo_lock` entry: do NOT alter without CEO approval via `grilling`.
   - If the occurrence is a **legitimate exception** (e.g., Branch B term used in its literal ordinary sense, or intentional dialogue quirk): classify as `KEEP` and stage a `NEGATIVE_KEEP.jsonl` record keyed by `(chapter_id, source_exact)` with a crisp `reason` so future scans/patches do not regress it.
4. **Emit terminal status:** Every radar warning MUST close in `QA_LEDGER.jsonl` as `FIX` (with applied patch `readback_sha`), `KEEP` (with evidence/keep entry), or `UNRESOLVED` (with signed CEO receipt). Zero open warnings may remain at `check-a51`.

## 3. Three Family-Sweep Modes (`radar.py sweep-family`)
1. **Single-Family Sweep:** Locate all occurrences of one confirmed defect pattern (e.g., a mistranslated sect title or misrendered foreign loanword) across the batch.
2. **Multi-Family Sweep:** Bundle morphological, capitalization, hyphenation, or pronoun variants of the same root issue in `--pattern-file <json>` so partial fixes do not leave sibling variants behind.
3. **Cross-Family Sweep (`VI -> CN` Reverse Lookup):** When a Vietnamese prose error appears (e.g., an unnatural calque or wrong rank), map it back to candidate Chinese expressions and sweep `SOURCE_CLEAN.txt` + `Reader_CURRENT.txt` to catch alternate Vietnamese renderings of the same Chinese phrase.

## 4. Independent Blind-Context Review & `Fix-Loop Cap = 2`
- **What qualifies as `INDEPENDENT`:**
  - Invoked with `blind_context: true` using `workflow/WORK_ORDER_TEMPLATE.md` and `workflow/subagents/independent-qa-reviewer.md`.
  - Receives only the exact `SOURCE_CLEAN` excerpt, `RAW0` excerpt, `Reader_CURRENT` before/after excerpts, `finding_id`, `input_sha256`, and relevant sliced glossary/keep rules — **zero** author/fixer persuasion chat history.
  - Emits `TASK_RESULT` (`DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT`) with explicit `review_mode: "INDEPENDENT"`, `finding_id`, and `input_sha256`.
- **What NEVER qualifies as `INDEPENDENT`:**
  - `SELF_REVIEW` (the same agent/context that drafted the fix).
  - `BLIND_VI_READER` (Vietnamese-only readability pass without source verification).
  - Unverified clean `radar.py scan` (`FORMAT_PASS != SEMANTIC_PASS`).
- **Fix-Loop Cap = 2 Escalation:**
  - Increment `fix_loop_count` in `QA_LEDGER.jsonl` keyed by `(root_issue_id, candidate_key)` on every rejected fix.
  - At `fix_loop_count == 2` without pass: stop immediately, set `status: "BLOCKED"`, and escalate to Main Orchestrator review or CEO `grilling`. Never burn turn loops on a stuck disagreement.

## 5. Mandatory `BEFORE/AFTER` Edit Traceability Format
Every report of canonical Reader or Glossary modifications MUST include this exact 5-column table:

| Location | BEFORE (full sentence) | AFTER (full sentence) | Reason + Evidence | Status |
|---|---|---|---|---|
| `C214:L048` (`absolute_line`) | `<full sentence before edit>` | `<full sentence after edit>` | `<CN source quote + rule/glossary/evidence ref>` | `APPLIED + VERIFIED` (`sha256:<8-hex>`) / `PROPOSED` / `HOLD` |

**Viewer/PDF Quirk Rule:** Never silently warp canonical UTF-8 `Reader_CURRENT.txt` spacing, punctuation, or line breaks to work around a downstream viewer or PDF renderer quirk. Log rendering issues separately.

## 6. W5 Narrowed Mode Decision Matrix

| CEO Request Type | Required Reading Scope | Family Sweep? | Patch & Export Behavior |
|---|---|---|---|
| **Export-only** ("export current batch") | Verify `BATCH_STATE.json` + `CHAPTER_MAP.csv` `POSTED` status only. | No | Delegate immediately to `nwu-file-integrity` (`export.py w5-export` / `w5-zip`). Zero prose edits. |
| **Targeted W5 defect** (user flags chapter/line) | Read **100% of reported chapter** (`SOURCE_CLEAN` + `Reader_CURRENT`). | Yes — sweep related family across unposted batch chapters (no blind `Replace All`). | Patch via `nwu-file-integrity`, log W6 lesson/feedback candidate non-blockingly, export 2 loose TXTs (`--out-zip` optional). |
| **Defect inside `POSTED` chapter** | Read full chapter + check `CHAPTER_MAP.csv` `posted=true` and `chapter_byte_sha256`. | Sweep unposted chapters normally; flag `POSTED` hit separately. | **STOP** before mutating `POSTED` chapter; invoke `grilling` to confirm `--ceo-override-posted` or defer. |
| **Scope expands to `ceo_lock` or novel-wide convention** | Read reported chapter + affected family hits. | Yes | Invoke `grilling` before modifying locked term; log lesson for W6. |
