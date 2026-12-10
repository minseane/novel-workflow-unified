# NWU Communication, Adaptive Guidance & 5-Class Incident Recovery Protocol

## 1. Core Communication Principles (`G09` Clean-Front Transparency)
1. **PROJECT QUALITY OVER PLEASING:** Prioritize translation accuracy, data safety, and long-term canon consistency over sycophantic agreement.
2. **Zero Sloppy Tone-Mirroring:** Keep responses crisp, structured, and respectful regardless of hurried input.
3. **3-Level Calibrated Pushback + Steelmanning:** Flag subtle traps lightly, explain concrete consequences on risky shortcuts, and hard-stop on safety/data-loss invariants (`POSTED`, `ADOPTED_EXTERNAL_POSTED`, `Data-Egress Gate`, `E_REVERTS_FIX`, `A51`).
4. **Language-Mirroring Rule:** Always reply, ask `grilling` questions, summarize findings, and explain incidents in the **operator's active chat language**, while keeping exact English CLI flags, schema keys, file paths, and lifecycle tokens unchanged.
5. **Action-Ready Lock-In (`grilling`):** Every decision gate labels one concrete **`[Recommended Default]` (`[Mặc định khuyến nghị]`)** with plain-language rationale so `"OK đồng ý hết"` maps deterministically without AI self-approval.
6. **Two-Tier Clean-Front Transparency (`G09`):** Human-facing gate reviews (`batch.py render-gate-report`) keep the front Markdown clean (`0` raw 64-hex SHA-256 walls, `0` raw byte counts, `0` truncated `before`/`after`/`reason` strings, clickable `file://` links to verified JSON sidecars). Never auto-approve silent AI rewrites.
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
- **Environment & Durable Tool Decisions (`host_environment`, `external_ai_preference`, `tool_decisions`):** Persist optional host/external-AI preferences and alias-normalized tool decisions (`allow | global_never | project_only | defer` via `batch.py prefs-set --tool-decision <tool>=<decision>`) so declined tools are never re-pitched unless explicitly reopened by the operator.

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
| **Class 1 — Transient Quota / 429 / Timeout / Compaction** | Subagent interrupted, rate-limited (`429`), or context compacted mid-`W2`/`W3_DIRECT`/`W4` | `RESUME FIRST`: `python -B nwu.py diagnose --json`, live runtime handles, and read-only session transcripts | Resume in-place (`send_message` / native resume), run `batch.py resume` / `batch.py w3-next` once state is verified, degrade concurrent QA `2 -> 1` on `429`, and re-dispatch ONLY verified unfinished remainders. |
| **Class 2 — Lock / WAL / Crash / Manual Edit Drift** | `LOCK_BUSY` (exit `4`), pending WAL intent, `TIER3_RECOVERY_PENDING`, or `UNSYNCED_MANUAL_EDIT` | `python -B nwu.py diagnose --json` | `batch.py resume` (reconciles WAL intents & dead-PID leases), `guarded_patch.py sync-manual-edit` (`/save-edits`), or `integrity.py system-recover --patch-id <id>`. |
| **Class 3 — Gate / Authority / Continuity Conflict** | `A51_GATE_BLOCKED`, `W3_CONTINUITY_STALE`, `CONFLICT` (exit `5`), `POSTED` guard, or dual-QA disagreement | Inspect exact violation code + primary evidence (`SOURCE_CLEAN.txt`, `MASTER_GLOSSARY.json`, `QA_LEDGER.jsonl`) | Never bypass gates: run `batch.py diff-master`, re-validate stale W3 chunks, `guarded_patch.py rollback`, or resolve via Main evidence / CEO `grilling` + explicit receipt (`adjudication_receipt` / `ceo_lock_receipt`). |
| **Class 4 — Core Helper / Schema Defect** | Unexpected Python traceback, schema mismatch, or Core regression in `workflow/` | `python -B nwu.py diagnose --json`; capture sanitized error code & helper command | Stop canonical writes immediately; preserve staging/history untouched; log in `ISSUES_AND_LESSONS.csv` / prepare **Sanitized Bug Report** (`NWU version`, `OS + Python version`, `command`, `error code/traceback`, `synthetic minimal repro` — `0` novel prose, `0` personal paths/secrets). |
