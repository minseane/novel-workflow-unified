---
name: nwu-lesson-repair
description: "Executes NWU Stage W4 pre-close root-cause improvement, WORKFLOW_FEEDBACK_QUEUE.jsonl Explicit Ack, and Stage W6 cross-JOB learning: 5-class root-cause triage, Leaf & Tree scoping, NO_PROMOTION fast path, Controlled Self-Pruning, Tier-2 commit-deltas, Tier-3 system-stage/system-apply/system-recover under quiescent OS-local system lock, and Single Independent QA ON/OFF inside /w6. Delegates prose QA to nwu-reader-qa and file ops to nwu-file-integrity."
---

# `nwu-lesson-repair` (`W4 Pre-Close` & `W6`)

Follow canonical contract [workflow/stages/W6_LEARNING.md](../../../workflow/stages/W6_LEARNING.md) and [W4_READER_QA.md](../../../workflow/stages/W4_READER_QA.md):
1. **Boundary:** Owns `W1–W4` root-cause summaries, `ISSUES_AND_LESSONS.csv` classification, Tier-2 lesson deltas, Tier-3 Core proposals, and same-run W6 QA routing. Never force a fixed JOB owner, never bloat `STYLE.yaml` on `TRANSLATOR_IGNORES_RULE`, never promote single-novel quirks into Core, and never edit live `.py`/schemas while any batch is `in_progress`.
2. **Triage, Self-Pruning & 5 Root-Cause Classes:** Isolated slips -> **`NO_PROMOTION`** (`0` Tier-2/Tier-3 mutations, `0` QA). Systemic signals -> trace `LOAD -> TRIGGER -> READ -> DETECT -> DECIDE -> PATCH -> REGRESS`, run Controlled Self-Pruning (`KEEP | MERGE | REPLACE | RETIRE`, preserving `NON_PRUNABLE` locks) & `compact-history` (`> 100` rollover), and classify into `MISSING_RULE | UNLOADED_RULE | TRANSLATOR_IGNORES_RULE | BLIND_DETECTOR | WRONG_ACTIVE_FILE`.
3. **Tier-2 & Tier-3 Promotion:** Stage novel-only fixes via `staging/novel_deltas.jsonl` -> `nwu-file-integrity` (`commit-deltas`). For cross-novel Core fixes, check `user_config/REJECTED_CORE_PROPOSALS.jsonl` first, then run `integrity.py system-stage` -> pre-promotion Independent QA (`--qa-receipt`) -> `system-apply` (isolated staging suite + quiescent `.system.lock` + manifest SHA TOCTOU; `system-recover` on crash) -> `batch.py diff-master` + `close`.
4. **W4 Pre-Close & W6 QA:** Close every `WORKFLOW_FEEDBACK_QUEUE.jsonl` item with Explicit Ack (`DONE | DEFERRED | NO_PROMOTION`); follow `W6_LEARNING.md` **Single Independent QA (`ON/OFF`)** for non-trivial Tier-2 / all Tier-3 promotions (`NO_PROMOTION = 0`, Main owns A–Z, Controlled Ideation `Gate I1–I3`, verified `tool_receipts`).

5-class routing table, Tier-2 vs Tier-3 rubric, and `/w6` QA checklist: [lesson-promotion.md](./references/lesson-promotion.md).
