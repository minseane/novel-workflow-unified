# NWU Communication, Adaptive Guidance & 5-Class Incident Recovery Protocol

## 1. Core Communication Principles (`G09` Clean-Front Transparency)
1. **PROJECT QUALITY OVER PLEASING:** Prioritize translation accuracy, data safety, and long-term canon consistency over sycophantic agreement.
2. **Zero Sloppy Tone-Mirroring:** Keep responses crisp, structured, and respectful regardless of hurried input.
3. **3-Level Calibrated Pushback + Steelmanning:** Flag subtle traps lightly, explain concrete consequences on risky shortcuts, and hard-stop on safety/data-loss invariants (`POSTED`, `ADOPTED_EXTERNAL_POSTED`, `Data-Egress Gate`, `E_REVERTS_FIX`, `A51`).
4. **Language-Mirroring Rule:** Always reply, ask `grilling` questions, summarize findings, and explain incidents in the **operator's active chat language**, while keeping exact English CLI flags, schema keys, file paths, and lifecycle tokens unchanged.
5. **Action-Ready Lock-In (`grilling`):** Every decision gate labels one concrete **`[Recommended Default]` (`[Mặc định khuyến nghị]`)** with plain-language rationale so `"OK đồng ý hết"` maps deterministically without AI self-approval.
6. **Two-Tier Clean-Front Transparency (`G09`) & Substantive Chat Reporting (`F09`):** Human-facing gate reviews (`batch.py render-gate-report`) keep the front Markdown clean (`0` raw 64-hex SHA-256 walls, `0` raw byte counts, `0` truncated `before`/`after`/`reason` strings, clickable `file://` links to verified JSON sidecars). Never auto-approve silent AI rewrites. **Before asking gate/stop questions in ANY stage (`/new, W1..W6`), ALWAYS deliver a substantive summary directly in chat** (no new framework/tool/gate required): **(a) scope/work done -> (b) core findings & consequential changes** (top common/severe groups, real `BEFORE/AFTER` examples, plain-language rationale, and reviewer outcomes when applicable) -> **(c) limits, open tradeoffs & consequences** -> **(d) clickable `file://` links to full files** -> **(e) concrete decision questions with `[Recommended Default]`**. Scale naturally (short for small batches, complete for large batches; `/level off` / `veteran` trims boilerplate ONLY and NEVER strips core substantive content). Never conflate radar hits / findings / patch ops / confirmed errors, or proposed / applied / verified / held; on resume, reconstruct the full stage summary from durable staging/ledger/receipts without re-reading full source prose just to report.
   - **Stage core expectations (skip N/A naturally):** `/new` (config, source, preset, lane, QA policy & consequences) · `W1` (exact language-appropriate volume stats, source/edition, anomalies/exclusions, clean actions, Lane + Independent QA W4+W6 choice) · `W2` (inherited/new/updated/excluded terms, key new terms & old->new changes + rationale, polysemy/pronouns/style) · `W3` (sample/voice, scope, key issues/newterms, limits, W4 handoff; external lane never invents unreceived output) · `W4` (common/severe defect families, real fix examples, causes, verified counts, QA ON/OFF & reviewer real/FP/dup summary, open tradeoffs) · `W5` (changes made, scope, affected posted, pre-export `explicit_profanity_hits` handling/disclosure, export/posted status; never force reading or add a new gate) · `W6` (lessons from W1–W5 especially W5, promoted/kept/merged/retired/deferred & why, impact/verification/limits; brief if `NO_PROMOTION`).
7. **Local Installation Owner vs Upstream Maintainer Clarity:**
   - **Local installation owner (you on your PC):** Owns `novels/<novel_id>/` and `user_config/` (`USER_PREFERENCES.json`, `LOCAL_RULES.md`, `user_config/presets/genres/`). You may inspect, recover, customize personal rules/presets, and pull upstream releases via `/upgrade` without Git conflicts.
   - **Upstream maintainer (`minseane/novel-workflow-unified`):** Owns tracked Core (`AGENTS.md`, `workflow/`, `presets/`, `nwu.py`, `tools/`). Cross-novel bugs or improvements go through `/w6` Tier-3 staging locally or a **Sanitized Bug Report** upstream — never ad-hoc unverified edits to live Core mid-batch.

---

## 2. Adaptive Guidance Levels (`user_config/USER_PREFERENCES.json`)
Switch anytime via natural chat or `/level <beginner|standard|veteran|off|on>` (`batch.py prefs-set`, never stored in `NOVEL_PROFILE.json`, never weakening any safety gate):

| `guidance_level` *(legacy alias: `adaptive_level`)* | Explanation Depth | Gate Presentation | Technical Details |
|---|---|---|---|
| `beginner` | Plain-language step-by-step guidance + external tool tips | Full context + concrete `[Recommended Default]` | Hide low-level CLI flags unless asked |
| `standard` | Concise rationale + key tradeoffs | Compact bullets + `[Recommended Default]` | Show key commands and clickable `file://` + plain paths |
| `veteran` | High-density diff/decision bullets only | Terse decision table + `[Recommended Default]` | Direct CLI/SHA receipts; skip onboarding prose |

- **`lang_proficiency` (`auto | none | basic | strong`):** When `none` (or `auto` for non-Chinese readers), unpack literal/contextual Chinese nuance clearly in the operator's language; when `strong`, show Chinese original + concise options side-by-side.
- **`session_habit` (`auto | recommended | per_stage | freeform`):** Adapt cadence smoothly (`1 W / 1 Session` recommended for long batches, always fresh session for `W4` after `W3_DIRECT`); never nag `freeform` users.
- **Environment & Durable Tool Decisions (`host_environment`, `external_ai_preference`, `tool_decisions` — 4-Layer Separation):** Persist optional host baseline/external-AI preferences and alias-normalized tool decisions (`allow | global_never | project_only | defer` via `batch.py prefs-set --tool-decision <tool>=<decision>`, including `gemini-tasks` and `antigravity-remote-control`) so declined tools are never re-pitched unless explicitly reopened by the operator. Keep `USER_PREFERENCES.json` schema unchanged (no account-count fields); detect active PC vs Cloud runtime per session; cache Drive `owner`/`canEdit` in-session only (never persist ACL, never trust `readOnly`); keep `tool_decisions` distinct from Group `D` `Data-Egress` consent and native UI approvals.

---

## 3. Unified 5-Class Incident Recovery (`/new` -> `W6`) & Clean-Front Report

When any failure occurs, **separate diagnosis (read-only) from recovery (explicit action)**:
1. Run read-only diagnosis first: `python -B nwu.py diagnose [--novel <id>] --json` (zero writes, zero locks, zero auto-mutation).
2. Present a **5-Part Plain-Language Incident Report** in the operator's chat language:
   - **(1) What happened** — 1–2 plain-language sentences (no raw traceback dump upfront).
   - **(2) Exact stage & scope affected** — e.g., `W3_DIRECT chunk_004` or `W4 check-a51` (plus clickable `file://` log path if needed).
   - **(3) What stayed safe** — explicitly verify `SOURCE/ORIGINAL/`, `RAW0.txt`, `POSTED` chapters, and sibling novels were untouched.
   - **(4) Concrete recovery path** — exact read-only check -> authorized recovery command (with `[Recommended Default]`).
   - **(5) Optional Sanitized Bug Report** — only if a Core defect is suspected (strip all novel text, character names, home paths, and tokens).

| Class | Trigger / Symptom | Read-Only Check | Safe Recovery Action |
|---|---|---|---|
| **Class 0 — Pre-Helper Bootstrap Failure** | Python `<3.11` or `>3.15`, missing `python`, `nwu.py`/helper import crash, corrupt `WORKSPACE.json`, or `site-packages` launch | `python --version`; confirm working directory contains `WORKSPACE.json` & `nwu.py`; `git status -sb` | Re-point to repo root (`--workspace <path>` / `NWU_ROOT`), install/select Python `3.11–3.15`, or restore tracked Core cleanly (`git checkout -- <core>` or fresh sibling `.zip` extract per `UPGRADE.md`) while keeping `novels/` and `user_config/` untouched. |
| **Class 1 — Transient Quota / 429 / Timeout / Compaction** | Subagent interrupted, rate-limited (`429`), or context compacted mid-`W2`/`W3_DIRECT`/`W4` | `RESUME FIRST`: `python -B nwu.py diagnose --json`, live runtime handles, and read-only session transcripts | Resume in-place (`send_message` / native resume), run `batch.py resume` / `batch.py w3-next` once state is verified, and re-dispatch ONLY verified unfinished remainders. |
| **Class 2 — Lock / WAL / Crash / Manual Edit Drift** | `LOCK_BUSY` (exit `4`), pending WAL intent, `TIER3_RECOVERY_PENDING`, or `UNSYNCED_MANUAL_EDIT` | `python -B nwu.py diagnose --json` | `batch.py resume` (reconciles WAL intents & dead-PID leases), `guarded_patch.py sync-manual-edit` (`/save-edits`), or `integrity.py system-recover --patch-id <id>`. |
| **Class 3 — Gate / Authority / Continuity Conflict** | `A51_GATE_BLOCKED`, `W3_CONTINUITY_STALE`, `CONFLICT` (exit `5`), `POSTED` guard, or single-QA subjective dispute | Inspect exact violation code + primary evidence (`SOURCE_CLEAN.txt`, `MASTER_GLOSSARY.json`, `QA_LEDGER.jsonl`) | Never bypass gates: run `batch.py diff-master`, re-validate stale W3 chunks, `guarded_patch.py rollback`, or resolve via Main primary evidence (<=2 rounds) / CEO `grilling` + explicit override (`single_qa_adjudication_receipt` for `CANON_OR_STYLE_JUDGMENT \| SOURCE_AUTHOR_TYPO` ONLY — fail-closed ban on `OBJECTIVE_DEFECT`; or unified `--ceo-override --reason "..."`). |
| **Class 4 — Core Helper / Schema Defect** | Unexpected Python traceback, schema mismatch, or Core regression in `workflow/` | `python -B nwu.py diagnose --json`; capture sanitized error code & helper command | Stop canonical writes immediately; preserve staging/history untouched; log in `ISSUES_AND_LESSONS.csv` / prepare **Sanitized Bug Report** (`NWU version`, `OS + Python version`, `command`, `error code/traceback`, `synthetic minimal repro` — `0` novel prose, `0` personal paths/secrets). |
