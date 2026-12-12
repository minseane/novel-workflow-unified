---
name: nwu-file-integrity
description: "Executes NWU JOB4_FILE_OPS deterministic operations across W1-W6: Tier-1 ACTIVE_BATCHES.json locks, W2 verify-w2-delivery, RAW0 intake-raw0, guarded atomic apply-reader with msvcrt/WAL/NEGATIVE_KEEP/ceo_lock/POSTED guards, mark-posted, W5 export, Tier-2 7-file commit-deltas and delta_id rollback, diff-master stale invalidation, and Gate check-a51. Never makes semantic judgments (nwu-terminology/nwu-reader-qa) or root-cause authoring (nwu-lesson-repair)."
---

# `nwu-file-integrity` (`W1–W6` / `JOB4_FILE_OPS`)

Follow canonical [workflow/helpers/CLI_INTERFACE.md](../../../workflow/helpers/CLI_INTERFACE.md) and stage contracts (`W1..W6.md`):
1. **Boundary:** Pure deterministic file ops (`workflow/helpers/{batch,integrity,guarded_patch,export,radar}.py`). Never make semantic/literary calls, never pass chapter text via CLI args (UTF-8 files only), never auto-set `GUI_IMPORTED = true`, and never bypass exit codes `3/4/5/6`.
2. **Tier-1 Locks & Lifecycle:** Enforce `batch.py start`, crash-safe `resume` (WAL recovery + partial JSONL truncation), `diff-master` selective stale invalidation, `mark-reviewed`, `mark-hold`/`release-hold`, and `close --session` ownership.
3. **Deliveries, Intake & Guarded Writes:** Execute `integrity.py verify-w2-delivery` (`lineage_proven`, `w4_watchlist` completeness, 3 unwrapped files + optional `--out-zip`), `intake-raw0` (Vietnamese check + WAL bind), `guarded_patch.py apply-reader` (non-blocking `msvcrt` lock released before returning `4`/`5`, WAL intent, readback SHA, `NEGATIVE_KEEP`/`ceo_lock`/`POSTED` guards), `commit-deltas` (7 Tier-2 files), and byte-exact `delta_id` `rollback`.
4. **Gate `A51` & W5 Export:** Enforce `integrity.py check-a51` (`0` stale/open warnings, per-session `INDEPENDENT PASS` + Q2 Phase 2a credit on new `redteam` manifests, `0 PENDING` `W4` feedback across batch & novel queues), `batch.py mark-posted`, and `export.py w5-export` (proving 100% `POSTED` byte parity, filtering `HOLD`, loose 2-file export + optional `--out-zip`).

Exit codes, WAL schemas, Tier-2 merge matrices, and rollback procedures: [patch-regression.md](./references/patch-regression.md).

**Optional Hako handoff.** Preserve approved note placement and check export mode. Keep `publish export-bundle` and `publish verify-bundle` separate from remote submission. Follow the Hako section of [AGENTS.md](../../../AGENTS.md) for ID checks, `publish manage` preview and the separate `publish sync --packet` path. Require exact consent before `--apply`. Stop on drift or an uncertain response and reconcile with server readback before any further submission. Never infer `POSTED` from a prepared file.
