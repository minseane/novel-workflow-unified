---
name: nwu-reader-qa
description: "Executes NWU Stage W4 and Stage W5 (JOB3_REVIEW_ONLY) Chinese-to-Vietnamese translation quality review, including 4-layer W4 QA (radar.py scan, 100% adaptive byte/CJK semantic read with batch.py slice-window, contextual web evidence verification, optional Blind Vietnamese Reader pass, radar.py sweep-family Single/Multi/Cross-family contextual adjudication with NO blind Replace All, Independent Blind-Context Review, Fix-loop cap = 2, BEFORE/AFTER Edit Traceability, queued W1/W2 feedback ack, and mandatory grilling at the W4 CEO Gate) plus W5 narrowed feedback diagnosis (full reported chapter + related family sweep, Export-only, Zero-ceremony, Non-blocking, POSTED awareness). Review-only — NEVER drafts raw translations from scratch; delegates file locks, RAW0 intake, guarded Reader patches, and W5 loose/ZIP exports to nwu-file-integrity, and delegates W4 pre-close and W6 systemic root-cause repairs to nwu-lesson-repair."
---

# NWU Reader Semantic QA (`W4` & `W5` / `JOB3_REVIEW_ONLY`)

Deliver 100% semantic verification of translated batches (`SOURCE_CLEAN <-> RAW0 <-> Reader_CURRENT`) anchored on the **5 Translation Quality Pillars (`NC-Q5`)** — Q1 Semantic Fidelity (meaning, causality, speakers, negation, numbers, scene layers), Q2 Natural Vietnamese Readability for non-Chinese readers (without dropping meaning), Q3 Text Integrity, Q4 Contextual Terminology, and Q5 Continuous Learning — with zero blind global replacements and verified independent review of every blocking fix. Apply **SOURCE-first + Reader-first** balance: keep `SOURCE`/`RAW0` immutable, and when raw source has an obvious OCR/author typo, distinguish witness-backed restoration (`JOB1`) from minimal-assumption contextual Reader rendering (`JOB3`) so Vietnamese readers do not suffer nonsense.

## Non-Overlap & Authority Boundaries
- **Owns (`JOB3_REVIEW_ONLY`):** Semantic review, contextual adjudication, family sweeps, blind-context review specifications, W5 targeted feedback diagnosis, and `BEFORE/AFTER` edit tables.
- **Hard Prohibitions:**
  - Never draft raw translations from scratch or wrap the external translation tool.
  - Never run blind `Replace All` or mutate canonical files directly.
  - Never equate `FORMAT_PASS` with `SEMANTIC_PASS` or `SELF_REVIEW` / `BLIND_VI_READER` with `INDEPENDENT`.
- **Delegates to siblings:**
  - `RAW0` intake bind, `guarded_patch.py apply-reader`, `check-a51`, and W5 `export.py w5-export` / `w5-zip` -> `nwu-file-integrity`
  - W4 pre-close root-cause summary & W6 rule/code promotion -> `nwu-lesson-repair`
- **Companion global skills:** `zh-vi-novel-translation`, `critical-thinking`, `grilling` *(mandatory at W4 Gate)*, `verification-before-completion`.

## W4 Core QA: 4-Layer Architecture

### Layer 1 — Deterministic Radar (`radar.py scan`)
```powershell
python workflow/helpers/radar.py scan --novel <id> --batch <batch_id> --out <staging/radar.jsonl> --json
```
- Collects mechanical candidates configured by `NOVEL_PROFILE.json`: chapter boundaries & `false_heading_guards[]`, leftover CJK, missing/extra huge paragraphs, broken placeholders, numbers/units, longest-match glossary misses, `NEGATIVE_KEEP.jsonl`, `W4_WATCHLIST` (branches B & C), `inconsistent`, `terms`, and `strays`.
- Respect `SequenceMatcher` safety: `MANUAL_ALIGN_REQUIRED` requires human/semantic inspection (**never auto-patch**). Exit `6` on silent I/O/empty input is a real failure, never "0 warnings".
- `radar_done` alone NEVER counts as `semantic_reviewed`.

### Layer 2 — 100% Adaptive Semantic Read & Optional Blind VI Reader
1. Partition chapters dynamically by **byte/CJK volume** (no fixed chapter-window counts) via:
   ```powershell
   python workflow/helpers/batch.py slice-window --novel <id> --batch <batch_id> --chapters <expr> --mode w4-semantic --out-dir <staging_dir> --json
   ```
   - Emits `SOURCE_CLEAN`, `RAW0`, `Reader_CURRENT`, sliced `BATCH_GLOSSARY`, sliced `NEGATIVE_KEEP`, and `slice_manifest.json` (SHA-256 + byte/CJK metrics + pinned `authority_version`). Keeps static Role Brief + stage rules at the KV-cache prefix and sliced payloads at the tail.
2. Perform a **100% semantic read** of every chapter in `active_chapters` comparing `SOURCE_CLEAN.txt <-> RAW0.txt <-> Reader_CURRENT.txt` across the universal multi-genre QA baseline (fidelity, omissions/hallucinations, reversed negation/causality, dialogue attribution, numbers/units, narrative-layer bleed, `Anti-Translationese` calques/pleonasms while preserving good Hán–Việt without `%` quotas, idioms/slang/memes, `W4_WATCHLIST` Branch B/C contexts) **and perform a mandatory Pair-Wise Pronoun Continuity Audit** (`speaker <-> listener` vs `CANON_STYLE.md` `S01-BASE-02..04` — flag any silent mid-scene/chapter drift or cross-interlocutor pronoun bleed as **Blocking (`B`, or `A` if breaking identity/canon)** and trigger a Layer-3 multi-family sweep across the batch; note boundary-dialogue state across window splits).
3. **Contextual Web Evidence:** When verifying obscure idioms, slang, Latin/foreign names, or lore via `search_web` / `v8-playwright`, use minimal disambiguating query terms + short generic context keywords (never paste raw private manuscript paragraphs into public search engines).
4. **Optional `Blind Vietnamese Reader` Pass:** Run `batch.py slice-window --mode w4-blind-vi` (emits ONLY `Reader_CURRENT.txt`, physically withholding `SOURCE`/`RAW0`) to surface stiff calques or readability friction. Record separately — `BLIND_VI_READER` NEVER satisfies `review_mode == "INDEPENDENT"`.

### Layer 3 — Contextual Family Sweeps (`radar.py sweep-family`, Zero Blind `Replace All`)
```powershell
python workflow/helpers/radar.py sweep-family --novel <id> --batch <batch_id> --pattern-file <json> --out <staging/family_hits.jsonl> --json
```
- Run **Single-family** (same term/typo), **Multi-family** (pronoun/morphological/alias variants), and **Cross-family** (`VI -> CN` reverse lookup) sweeps.
- **Mandatory Adjudication:** Read 2–3 sentences of context per hit, apply longest-match before substrings, honor `NEGATIVE_KEEP.jsonl` and `ceo_lock`, and classify each hit `FIX | KEEP | UNRESOLVED`.
- Send verified routine fix specs to `nwu-file-integrity` (`guarded_patch.py apply-reader`); escalate `ceo_lock`, `NEGATIVE_KEEP`, or ambiguity disputes to CEO.

### Layer 4 — Independent Blind-Context Review, `Fix-Loop Cap = 2` & W4 CEO Gate
1. **Independent Verification (`<= 2` Concurrent Reviewer Cap, `build-review-pkg`):** Package findings via `batch.py build-review-pkg --max-concurrent 1|2` (hard-capped at `<= 2`, default `1` continuous blind reviewer across cohesive whole-chapter waves, `2 -> 1` circuit breaker on HTTP 429; `PROVISIONAL_EMPIRICAL_BASELINE`). Reuse the same **1** (or at most **2** on large waves) active reviewer handle(s) via `send_message` across fix rounds (`R2/R3...`) rather than spawning a fresh reviewer per round. Every `Blocking` (Level A/B) finding MUST be reviewed by a `blind_context: true` reviewer whose **latest effective** verdict is `review_mode == "INDEPENDENT"` AND `verdict == "PASS"` tied to the current candidate (`finding_id`, `review_package_sha256`, `input_sha256`, `reader_readback_sha`), plus explicit closing evidence for `REJECT` and `KEEP` dispositions. When releasing a held chapter (`batch.py release-hold`), re-run `diff-master`/`mark-reviewed` if `reviewed_authority_version < live_authority_version`.
2. **Fix-Loop Cap = 2:** Persist `fix_loop_count` per `(root_issue_id, candidate_key)` in `QA_LEDGER.jsonl`. After 2 failed fix-review loops, stop looping and escalate to Main Orchestrator review or `grilling`.
3. **Edit Traceability (`BEFORE/AFTER`) & Gate Transparency (`render-gate-report --stage w4`):** Render deterministic gate reports via `batch.py render-gate-report` (`100%` ID coverage, verbatim pipe/newline fidelity, zero fake `BEFORE/AFTER` on `UNCHANGED`, post-render verification PASS, SHA manifest + `ack_snapshot_sha256`) and report every canonical Reader/Glossary edit with `Location | BEFORE | AFTER | Reason + Evidence | Status`.
4. **Mandatory W4 CEO Gate (`grilling`):** Invoke `grilling` on unresolved items, lock conflicts, and batch approval; hand W1–W4 root causes to `nwu-lesson-repair` and ensure every `target_stage: "W4"` entry in both `batches/<batch_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` and `novels/<novel_id>/staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` has Explicit Ack (`DONE` / `DEFERRED` / `NO_PROMOTION`; `0 PENDING` is Python-enforced) before `nwu-file-integrity` runs `check-a51`.

## W5 Narrowed Mode (CEO Feedback & Fast Release)
- **Targeted Scope:** Read the **full user-reported chapter** (not only the quoted line) and run `radar.py sweep-family` on the related family across the batch (still **NO blind `Replace All`**).
- **Operational Modes & 3-Tier Post-Export Maintenance:**
  - **Export-only:** Zero prose edits, zero W4 re-runs; hand directly to `nwu-file-integrity` (`export.py w5-export`; `--out-zip` optional).
  - **Level 1 (`Micro-Fix`, `--maintenance-tier micro_fix`):** 1–few local slips -> patch, refresh chapter state, re-export immediately (`0` extra ceremony).
  - **Level 2 (`Batch Patch`, `--maintenance-tier batch_patch`):** Batch-wide glossary/pronoun fix -> `radar.py sweep-family`, contextual patch, re-verify (`INDEPENDENT` if `Blocking`), re-export.
  - **Level 3 (`Canon/Arc Revision`, `--maintenance-tier canon_revision` / `export.py freeze-exports`):** Major convention shift across exported chapters -> **freeze prior exports** (never overwrite frozen `exports/<export_id>/` or `.zip`), present glossary/character impact delta table, obtain CEO `grilling` approval before writing a fresh sibling export.
  - **Zero-ceremony & Non-blocking:** Apply requested fixes via `nwu-file-integrity` and log W6 lesson/feedback candidates (`w6_lesson_candidates.jsonl` / `WORKFLOW_FEEDBACK_QUEUE.jsonl`) without blocking release.
  - **`POSTED` Awareness & Surgical Errata:** Inspect `CHAPTER_MAP.csv` first; never edit or queue re-export of `posted=true` chapters without explicit `--ceo-override-posted` confirmed via `grilling`. For errata on previously `POSTED` chapters, patch/export **surgically ONLY the confirmed lines and chapters** — NEVER fan out subagents to broadly re-scan old published chapters.

## Detailed Reference
For severity rubrics (A/B Blocking vs C Non-blocking), `NEGATIVE_KEEP` adjudication rules, family-sweep schemas, Independent Review checklists, and `BEFORE/AFTER` formatting templates, read [qa-evidence-negative-keep.md](./references/qa-evidence-negative-keep.md).
