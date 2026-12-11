---
name: nwu-terminology
description: "Executes NWU Stage W2 (JOB2_TERMINOLOGY) zero-omission term mining, 3-Branch Polysemy Routing, 4-field W4_WATCHLIST authoring, longest-match compound protection, single-key STYLE.yaml authoring, W2 Independent Pre-Gate + term-locus-delta, lineage binding, and W2 CEO Gate via grilling. Delegates source cleaning to nwu-source, delivery verification/commits to nwu-file-integrity, and prose QA to nwu-reader-qa."
---

# `nwu-terminology` (`W2` / `JOB2_TERMINOLOGY`)

Follow canonical contract [workflow/stages/W2_TERMINOLOGY.md](../../../workflow/stages/W2_TERMINOLOGY.md) and [CLI_INTERFACE.md](../../../workflow/helpers/CLI_INTERFACE.md):
1. **Boundary:** Owns `MASTER_GLOSSARY.json`, `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, and batch projections (`BATCH_GLOSSARY.json`, `STYLE.yaml`, `w4_watchlist[]`). Delegates commits & `verify-w2-delivery` to `nwu-file-integrity`.
2. **Zero-Omission Mining:** Reconcile all 4 inputs (`MASTER_GLOSSARY`, latest approved `Reader`, full `SOURCE_CLEAN` via `batch.py slice-window --mode w2-source [--shared-global] [--provisional]`, and `batch.py pending-terms`; Cold-Start skips empty Master/Reader). Check `nwu.py context-budget --json` for pipelined `Warm Reuse | Shrink Window | Handoff + Rotate | Parallel Cold` (3-Branch Post-Compaction Rule) and verify worker staging read-only via `reduce-staging --stage w2 --check-only`. Consult Cold-Shelf genre presets read-only; apply neutral research firewall + volatile-fact reverify on web/`nlm` lookups (`Data-Egress Gate` + `nlm auth refresh --http-only` on confirmed expiry only).
3. **Polysemy, Pipe Hygiene & Projections:** Separate `category` from `scope`, protect longest-match compounds, join `|` aliases strictly for the **same entity only** (never bundle distinct entities on one row), apply **3-Branch Polysemy** (`A` locked, `B` locked + 4-field `w4_watchlist`, `C` omitted from `BATCH_GLOSSARY` + `STYLE.yaml` + `w4_watchlist`), omit zero-hit terms from `BATCH_GLOSSARY.json`, and author single-key `STYLE.yaml` (`translation: |-`, `0` metadata bloat).
4. **Pre-Gate, `grilling` & Handoff:** Run compact W2 Independent Pre-Gate + `batch.py term-locus-delta` on high-risk/new-arc batches, invoke `grilling` (`render-gate-report --stage w2`), stage `staging/novel_deltas.jsonl`, bind `lineage_proven: true` + `master_sha256`, and hand off to `nwu-file-integrity` (`verify-w2-delivery`).

Detailed polysemy, taxonomy, and `STYLE.yaml` worked examples: [entity-resolution.md](./references/entity-resolution.md).
