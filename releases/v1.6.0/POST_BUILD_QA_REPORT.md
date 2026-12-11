# NWU v1.6.0 Post-BUILD QA Report (W5 Pipeline Optimization, F06–F09 & Multilingual Profanity Fidelity)

- **Version:** `v1.6.0` (Local Pre-Push Release Candidate — pending CEO Q3 push/release authorization)
- **Date:** `2026-12-11`
- **Audit Scope:** Full W5 Locked BUILD (`WP-1` F01 L2 insertion regression + F04 byte-exact restore of `releases/v1.5.0/` to `eae9586` + 2026-12-09 parity + Track D Errata; `WP-2` F08 Single Independent QA ON/OFF + Retire QA2 + Q2 Subjective Adjudication Firewall + Compact 1-Record-Per-Line JSON + `reduce-staging --stage w4-qa` + `commit-deltas --check-only` + `CLI_INTERFACE.md < 46 KB` + 1-line schema hints + Workload-Aware Warm-Reuse; `WP-3` F06 Fast-Publish Continuity + F07 W1 Volume & Scoped Prefs + F09 Substantive Chat Reporting; `WP-4` True Multilingual Slang & Profanity Fidelity across W2/W3/W4/Pre-Export/W6).

## 1. Independent Cross-Model Blind QA Evidence (`CROSS_MODEL`)
- **Tier-1 Diff-Scoped Blind QA (`gpt-6.2-sol high`, `--sandbox read-only`, session `01a264d5-a058-7be1-854f-7f58386e744e`, `CROSS_MODEL`):**
  - Audited `core` (`b074a44`), `nwu` (`0cfbafb`), `untw` (`a5ed762`) via compact diff pack (`189 KB`).
  - Core: `0` defects (`0` domain leakage, Software Blind QA untouched).
  - NWU/UNTW: `0 P0`, `9 P1`, `10 P2` -> **ALL 9/9 P1 + 10/10 P2 remediated** (unconditional `SELF_REVIEW` bundle SHA binding, Q2 objective-defect cross-check & legacy Q1 restriction, OFF-mode `SELF_REVIEW` ordering & live SHA check, honest `INDEPENDENT_VERIFIED` evidence check, W3 contamination parity, `_extract_candidate_abs_line` conflict rejection, sticky prior-revision FAIL & verified `unresolved_receipted`, `--check-only` zero-`.pyc` & UNTW swap journal check, defensive `profanity_policy` validation, `w4-qa` strict `session_id`/`line_anchor`, compact JSON `allow_nan=False` & >1024 B safe wrap, `prefs-set --scope novel` flag isolation, per-line JSONL error resilience in `w6_signals_summary`, BCP-47 base language units, `polysemy_terms` tagging, post-strip publish profanity scan, and pre-write item byte budget check).
- **Tier-2 Deep Structural/Logic Blind QA (`gpt-6.2-astra medium`, `--sandbox read-only`, session `01a264e3-83ae-7040-82a5-2655c532a960`, `CROSS_MODEL`):**
  - Audited post-remediation commits `nwu` (`cfa7832`) & `untw` (`7403d04`) across A51 ON/OFF/light_mode/Q2/Tier-3/export seams (`99 KB` compact diff pack).
  - Surfaced `0 P0`, `8 P1`, `2 P2` -> **7/7 code-fixable P1 + 2/2 P2 remediated** (UNTW blocking `KEEP`-only closing guard, unconditional blocking of remaining `unresolved_fail_sessions`, contaminated W3_DIRECT ON-mode `INDEPENDENT PASS` + provenance guard, pre-branch objective-defect check for Q1/Q2, NWU Q2 reviewer-count fallthrough without early `continue`, forbidding Q2-only elevation to `INDEPENDENT_VERIFIED`, exact A51 `verification_level` propagation & `independent_verified` boolean consistency across A51 & `export.py`, UNTW `--check-only` swap journal check before `NOOP`, and UNTW `export.py` single-pass heading+body scan).
- **Tier-2 R2 Delta Verification (`gpt-6.2-astra medium`, `--sandbox read-only`, session `01a264ea-99fe-7542-84a6-a7cf2d5e8a15`, `CROSS_MODEL`):** `0 P0`, `4 P1`, `0 P2` -> **4/4 P1 remediated** (UNTW `KEEP+INFO` & anonymous `KEEP` blocking guard, dual `semantic_reviewed` + `INDEPENDENT PASS` check for contaminated `W3_DIRECT` ON mode, NWU `req_reviewers >= 2` evidence-bound adjudicated session check).
  - *Adjudicated architectural boundary (`Astra P1-5`):* Local JSON CEO receipt trust boundary (`ceo_approved: true` + exact scope/SHA/session binding) matches the workspace local-first stdlib architecture shared by hold/takeover/Tier-3 receipts (no external PKI/signing server by design).

## 2. Deterministic Tier-0 & Real-Data Verification
- NWU FULL `unittest discover -s workflow/tests -t . -W error::DeprecationWarning`: **141/141 PASS** (`0` failures, `0` errors, `0` skips, `0` warnings).
- `context_budget.py` 9-transcript real `Nguoi_Choi` replay (`AC-3`): `5/5` compacted sessions detected (`compaction_scan_scope="FULL_FILE"`, `idle_seconds` `9/9`, grouped per `(runtime, model)` -> `antigravity:gemini-4-hydrogen-high`, `52.1 ms`).
- Same-scope Compact 1-Record-Per-Line JSON empirical benchmark (`AC-4`): `shared_authority_compact.json` on real `Nguoi_Choi` reduced from `92,062 B` (`3,708` lines, `5` reads) to `62,218 B` (`225` lines, `1` read), `-32.4%` bytes, `max_line = 440` chars.
- Disposable-copy drill (`AC-2`) on isolated copy of `Nguoi_Choi`: **8/8 steps PASS (`rc=0`)** + fail-closed `STAGING_AUTHORITY_STALE` (`rc=5`) + temp dir deleted.
- Published `releases/v1.5.0/RELEASE_MANIFEST.json` verified byte-exact to `eae9586` (`F04`).
- Public export (`tools/export_public_nwu.py --verify-only`): **PASS (`0` leaks, `0` private novel files)**.

## 3. Known Limitations (Honest Disclosures — `F03`)
- `WP-1..WP-4` runtime improvements (W3 lean Main default, W1 single-turn Lane/QA grilling, F06 fast-publish continuity, F08 single-QA ON/OFF flow, WP-4 profanity pre-export warning) are verified by deterministic unit/integration tests, real-data replay, and disposable-copy drills — **not yet battle-tested on a live new translation batch**.
- `uppercase_explicit` is a stylistic convention and does NOT guarantee bypassing external publishing platform moderation filters (`platform_filter_disclaimer` surfaced on every pre-export hit).
