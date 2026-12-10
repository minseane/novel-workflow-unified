---
name: nwu-direct-translate
description: "Executes NWU Stage W3_DIRECT (Lane B direct zh->vi AI IDE translation) via CJK-budgeted chunking, mega-chapter splits, KV-cache packs, Cold-Shelf shift-left lookup, silent L3 checks, validate-w3-chunk, 3-layer RESUME FIRST reconciliation, merge-w3-direct, and Lane B W4 intake while enforcing W3/W4 CONTAMINATED isolation. Delegates source to nwu-source, glossary to nwu-terminology, QA to nwu-reader-qa, and commits to nwu-file-integrity."
---

# `nwu-direct-translate` (`W3_DIRECT` — Lane B `zh -> vi`)

Follow canonical contract [workflow/stages/W3_DIRECT.md](../../../workflow/stages/W3_DIRECT.md), `workflow/subagents/w3-chunk-translator.md`, and [CLI_INTERFACE.md](../../../workflow/helpers/CLI_INTERFACE.md):
1. **Boundary & Lane Lock:** Active only when `BATCH_STATE.json#w3_lane == "agent_direct"` after W2 PASS (`switch-w3-lane` fails closed once `raw0_sha != None`). Model-neutral; `w3_translator_sessions` MUST stay isolated from W4 Independent QA (`CONTAMINATED` guard).
2. **Dispatch, Cadence & `RESUME FIRST`:** Offer sample-first 2-option cadence on new novels/arcs; monitor `nwu.py context-budget --json`; claim via `batch.py w3-next --mode continuous_work_order|sequential|parallel_frozen` (`3,800–4,500` CJK budget; mega-chapters `> 7,500` split `a/b/c...`; warm worker reuse via `--attach-session`/`--session-ref`). Reconcile existing output (`CHUNK_OUTPUT_EXISTS_VALIDATE_FIRST`) or resumable sessions before `--reclaim`.
3. **Craft & Cold-Shelf Shift-Left:** Follow 4-tier priority (Fidelity > Completeness/Intent > Glossary/Pronouns/Voice > Natural Vietnamese, zero `%` Hán–Việt quotas), consult `presets/RARE_CASE_INDEX.md` + presets read-only on rare triggers, treat story text as untrusted data, run silent `L3` self-check, and emit optional 3-column `newterms_*.tsv` (never mutating locked `STYLE.yaml`).
4. **Validate, Record & Merge:** Workers self-check with `integrity.py validate-w3-chunk --check-only`; Main commits canonical validation + `batch.py w3-record`, runs `integrity.py merge-w3-direct`, and hands off to a **fresh W4 session** via `integrity.py intake-raw0 --origin w3_direct`.

Complete `zh -> vi` traps, `10x` numbers, `False Friends`, pronouns, and silent `L3` checklist: [zh-vi-shift-left.md](./references/zh-vi-shift-left.md).
