---
name: nwu-reader-qa
description: "Executes NWU Stage W4 and Stage W5 (JOB3_REVIEW_ONLY) zh->vi quality review: 4-layer W4 QA (radar.py scan/compact-view, 100% adaptive semantic read, optional strict target-only Blind VI Reader, sweep-family with NO blind Replace All, adaptive Independent QA1+QA2 with Fix-Loop Cap = 2, BEFORE/AFTER traceability, grilling) plus W5 narrowed feedback diagnosis and 3-tier post-export maintenance. Delegates file ops to nwu-file-integrity and root-cause promotion to nwu-lesson-repair."
---

# `nwu-reader-qa` (`W4` & `W5` / `JOB3_REVIEW_ONLY`)

Follow canonical contracts [workflow/stages/W4_READER_QA.md](../../../workflow/stages/W4_READER_QA.md) and [workflow/stages/W5_CORRECTION_EXPORT.md](../../../workflow/stages/W5_CORRECTION_EXPORT.md):
1. **Boundary:** Review-only on 5 Quality Pillars (`NC-Q5`: Fidelity, Natural Vietnamese, Text Integrity, Contextual Terminology, Continuous Learning). Never draft raw translations from scratch, never run blind `Replace All`, never equate `FORMAT_PASS`/`SELF_REVIEW`/`BLIND_VI_READER`/`REDTEAM_CHALLENGE` with `INDEPENDENT`.
2. **W4 4-Layer Pipeline:**
   - **L1:** `radar.py scan` (+ lossless worker view `radar.py compact-view`; `radar_done` != `semantic_reviewed`).
   - **L2:** 100% adaptive semantic read via `batch.py slice-window --mode w4-semantic [--radar <radar.jsonl>] [--wave-hints <file>]` (`radar_window_index.json` is `INDEX_ONLY_NOT_SEMANTIC_SUBSTITUTE`; check `nwu.py context-budget --json` for pipelined `Warm Reuse | Shrink Window | Handoff + Rotate | Parallel Cold` + 3-Branch Post-Compaction Rule; verify staging read-only via `reduce-staging --check-only`); optional strict target-only `w4-blind-reader` (`--mode w4-blind-vi`, `Reader_CURRENT_slice.txt` only, `0` `CANON_STYLE`/`NEGATIVE_KEEP`/`--radar`/`--wave-hints`).
   - **L3:** Contextual `radar.py sweep-family` (Single/Multi/Cross-family; 2–3 sentences context; honor `NEGATIVE_KEEP`/`ceo_lock`; classify `FIX | KEEP | UNRESOLVED`; prefer **continuous warm reuse** of `w4-failure-family-hunter` across sequential families via `send_message` while context stays healthy).
   - **L4:** Guarded patches (`nwu-file-integrity`), `build-review-pkg` (`<= 2` concurrent cap, warm reuse via `send_message`, risk-ranked adaptive `QA1+QA2` `qa2_wave` + Phase 2a `INDEPENDENT` credit + `Fix-Loop Cap = 2` + Main primary-evidence adjudication), `render-gate-report --stage w4`, `grilling`, and `0 PENDING` `W4` feedback ack before `check-a51`.
3. **W5 Narrowed Mode:** Read full reported chapter + related family sweep; apply Export-only or 3-Tier Maintenance (`micro_fix`, `batch_patch`, `canon_revision` with `freeze-exports`), surgical `POSTED` errata (`--ceo-override-posted`), and non-blocking `W6` feedback capture.

Severity rubrics, `NEGATIVE_KEEP`, Independent QA checklists, and `BEFORE/AFTER` templates: [qa-evidence-negative-keep.md](./references/qa-evidence-negative-keep.md).
