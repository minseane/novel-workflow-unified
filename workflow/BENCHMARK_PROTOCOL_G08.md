# NWU `G08` Bounded Continuous Execution & Benchmark Protocol (`ADOPT_EXPERIMENTAL`)

> **Status:** `ADOPT_EXPERIMENTAL` (`NWU v1.2.0`) — Bounded multi-chunk Work Orders (`--mode continuous_work_order`) are structurally enabled and deterministically fail-closed inside `batch.py` and `integrity.py`, pending empirical end-to-end measurement through accepted `W4` Reader across real operator batches before removing experimental status.

---

## 1. Six Execution Units (`G08` Architectural Separation)

NWU deliberately separates six concerns so efficiency gains in `W3_DIRECT` never collapse auditability or write safety:

1. **Batch (`BATCH_STATE.json` / `ACTIVE_BATCHES.json`):** Tier-1 chapter range and canonical directory lock `(novel_id, edition, chapter_range)`.
2. **Work Order (`--work-order-id`, `WORK_ORDER_TEMPLATE.md`):** Bounded contiguous chunk slice claimed atomically via `batch.py w3-next --mode continuous_work_order --max-chunks <N>`, sharing one immutable static prefix (`packs/<work_order_id>_static_prefix.md`) referenced per chunk pack to eliminate repeated prompt bloat.
3. **Agent Session (`worker_session_ref`, `TASK_RESULT.session_handle`):** Resumable AI worker identity recorded in `w3_translator_sessions` for 3-layer `RESUME FIRST` reconciliation and strict `W4` `w3_contamination_flag` isolation.
4. **Model Generation (Chunk Translation + Silent `L3` + `--check-only`):** In-session sequential translation of each Work Order chunk followed by read-only mechanical self-verification (`integrity.py validate-w3-chunk --check-only`).
5. **Persistence Unit (`staging/w3_chunks/` + Single Canonical Writer):** Workers write **only** their assigned chunk output (`.txt`), optional `newterms` (`.tsv`), and attempt-scoped `TASK_RESULT` JSON. Only Main runs mutating `integrity.py validate-w3-chunk` and `batch.py w3-record` sequentially under `novel_commit_lock`.
6. **Canonical Acceptance (`merge-w3-direct` -> `W4` Independent Blind QA -> `A51`):** `W3_DIRECT` chunk validation proves format/ratio/0-CJK/continuity hygiene only; release acceptance always passes clean-session `W4` semantic QA (`review_mode: INDEPENDENT`) and `integrity.py check-a51`.

---

## 2. Single Canonical Writer & Fail-Closed Continuity Invariants

- **Worker Read-Only Gate (`--check-only`):** `w3-chunk-translator` subagents inspect mechanical validity with `integrity.py validate-w3-chunk --check-only`, which checks ratio, headings, 0 leftover CJK, repetition, and TSV syntax without acquiring `novel_commit_lock` or mutating `BATCH_STATE.json` / `W3_MANIFEST.json`.
- **Canonical State Transitions (Main Only):** When the Work Order completes (or pauses cleanly on interruption), Main validates (`validate-w3-chunk`) and records (`w3-record`) each contiguous chunk in index order. Predecessor validation is mandatory: validating `continuous_session_in_order` chunk `k` before chunk `k-1` fails closed with `W3_CONTINUITY_PREREQ_UNVALIDATED`.
- **Fail-Closed Stale Invalidation (`continuity_pin` / `W3_CONTINUITY_STALE`):**
  - Every chunk pack embeds `continuity_pin` (`seam_mode`, `w4_seam_check_required`, `prev_chunk_output_sha256`, `provisional_newterms_pins`).
  - Once chunk `k-1` validates, its `output_sha256` and cumulative `provisional_newterms_pins` are pinned onto chunk `k`.
  - Any subsequent upstream failure (`w3-record --status failed`), reclaim (`w3-next --reclaim`), or re-validation changing `output_sha256` or `newterms_sha256` marks downstream chunks `continuity_stale: true`, causing `validate-w3-chunk`, `w3-record --status validated`, and `merge-w3-direct` to reject downstream reuse with `W3_CONTINUITY_STALE` until re-claimed cleanly.
- **Parallel Seam Queue (`W3SEAM_*`):** When `--mode parallel_frozen` merges chunks with `seam_mode == "parallel_frozen_source_tail"` (`w4_seam_check_required: true`), `merge-w3-direct` emits an idempotent `W3SEAM_<batch_id>_g<gen>` item (`target_stage: "W4"`) into `staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` so `A51` (`0 PENDING`) requires explicit `W4` boundary adjudication.

---

## 3. Three-Tier End-to-End Benchmark Protocol (Accepted `W4` Reader)

Compare **Baseline (`--mode sequential`, 1 chunk/call)** vs **Candidate (`--mode continuous_work_order`, bounded multi-chunk Work Orders with shared static prefix)** strictly through **accepted `W4` `Reader_CURRENT.txt`** on paired equivalent chapter slices:

| Tier | Workload Slice | Required Measured Signals |
|---|---|---|
| **Tier 1 (Baseline Clean)** | Standard contiguous narrative batch without `> 7,500` CJK splits | Wall-clock duration, input/output token spend, W3 retry count, and `W4` accepted `Blocking` + `HOLD` defect rate |
| **Tier 2 (Stress & Rare Case)** | Batch with `RC-04` mega-chapter splits (`a/b/c`) + `RC-03`/`RC-05` polysemy or LitRPG blocks | Seam heading/pronoun defect rate across chunk boundaries, `W3SEAM_*`/`W3NT_*` resolution overhead, and `W4` defect rate |
| **Tier 3 (Interrupt & Retry)** | Deliberate mid-Work-Order worker interrupt + upstream chunk retry/invalidated output | `RESUME FIRST` recovery fidelity (`0` lost validated chunks, `W3_CONTINUITY_STALE` fail-closed catch), wasted token overhead |

### Promotion / Calibration Gate (`No Unmeasured Thresholds`)
- Core intentionally defines **no hardcoded percentage speedup, arbitrary chunk count ceiling, or fixed defect-ratio cutoff**.
- Operators tune Work Order batching span (`--max-chunks`) against their own observed Tier 1–3 measurements; `ADOPT_EXPERIMENTAL` upgrades only after operator sign-off confirms lower token/latency overhead without elevating accepted `W4` semantic defects.
