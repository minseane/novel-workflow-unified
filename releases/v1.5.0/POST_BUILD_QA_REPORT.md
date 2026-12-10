# NWU v1.5.0 Post-BUILD QA Report (Final P0–P5 Audit & Release)

- **Version:** `v1.5.0`
- **Date:** `2026-12-11`
- **Audit Scope:** Full P0–P5 Pre-W4 Upgrade (`d8e261e -> v1.5.0`), surgical removal of `/wiki` (`glossary-export`) and `/compare` (`diff-view`), preservation of `first_use` / `MASTER_GLOSSARY.json` / `/save-edits` / surgical `POSTED` errata, bilingual Quick Start PDF refresh (`docs/QUICK_START_VI.pdf` & `docs/QUICK_START_EN.pdf`), and full Private→Public export parity.

## 1. Independent Cross-Model Blind QA Evidence (`CROSS_MODEL`)
- **Wave 4 Tier-1 (`gpt-6.2-sol high`, `--sandbox read-only`, session `01a25f80-d11b-7f13-becd-9a1e6adaa5a5`):** `0 P0`, `10 P1`, `8 P2` -> **18/18 remediated**.
- **Phase 5 Spot-Audit (`gpt-6.2-sol high`, `--sandbox read-only`, session `01a25fad-6dd4-79c2-8cc7-8d66be4cf20a`):** `0 P0`, `9 P1`, `4 P2` -> **13/13 remediated**.
- **Final Release Tier-2 Deep Structural/Logic Blind QA (`gpt-6.2-astra medium`, `--sandbox read-only`, session `01a26123-b051-7d90-80d0-414a04f4d35c`):** `0 P0`, `2 P1`, `5 P2` surfaced + independent audit findings (Tier-3 7-module staging suite, `releases/v1.4.0/` immutability restore, `C1` doc drift, `CLI_INTERFACE.md` / `SCHEMA_CONSUMER_MATRIX.md` sync, `diagnose` helper import coverage):
  - Fixed `EGRESS_BINDING_SCOPE_CONFLICT` guard & extension-key preservation in `integrity.py check-egress-consent --write-binding`.
  - Fixed policy-computed `effective_egress_tools` `primary_verified` enforcement in `tool_obligations.py`.
  - Preserved `selected_tools`, `tool_omission_rationale`, and `tool_receipts` across `batch.py reduce-staging`.
  - Required explicit `--chunk-id` or `--work-order-id` selector on `batch.py w3-next --attach-session` (`MISSING_ATTACH_SELECTOR`).
  - Clamped `context_budget.py` `tail_bytes` strictly at `max_tail_bytes`.
  - Optimized `batch.py term-locus-delta` overlap lookup to $O(N+M)$ by `(chapter, line)` index.
  - Expanded Tier-3 `integrity.py` staging runner to all **7** test modules (`+ test_wave1_foundation.py`, `test_wave2_qa_topology_and_dispatch.py`) and expanded `nwu.py diagnose` helper checks to include `context_budget` & `tool_obligations`.
  - Restored published `releases/v1.4.0/RELEASE_MANIFEST.json` byte-exact from `d8e261e`.

## 2. Deterministic Tier-0 & Real-Data Verification
- Full `unittest` suite across all 7 modules (`workflow/tests`) with `-W error::DeprecationWarning`: **PASS (0 warnings, 0 skips)**.
- `python -B nwu.py --version` (`nwu 1.5.0`), `python -B nwu.py diagnose --json` (`status: "OK"`, 7/7 helper imports OK), `python -B nwu.py context-budget --json`: **PASS**.
- Real-data safety across all 4 live operational novels (`Genshin`, `HSR`, `Nguoi_Choi`, `TCLT`): `3,021/3,021` files verified SHA-256 byte-exact (`modified=0, missing=0, added=0`), all 4 novels `diagnose OK`.
- Public export (`tools/export_public_nwu.py --dest ../Novel_Workflow_Unified_Public --verify-only`): **PASS (`0` leaks, `0` private novel files, `0` `user_config/` files)**.

## 3. Known Limitations (Honest Disclosures)
- External GUI translation apps other than `TBL` (`AiNiee`, `LinguaGacha`, `GalTransl`, `CSV/MD`, JSON `custom`) remain **file-contract & encoding verified only** (not tested against live third-party GUI binaries).
- `context_budget.py` reports observed input request tokens (`latest_request_tokens`) without speculating unverified retained Codex output tokens or fabricating unverified model context caps (`effective_cap: null` when unknown).
- `check-a51` re-reads compact JSONL wave packs per finding during gate checks (safe and fast on normal wave sizes; left unrefactored to avoid unnecessary control-flow churn).
