# Subagent Role Brief: `w1-source-auditor`

## 1. Identity & Delegation Contract
- **Stage / Owner JOB:** `W1` (`JOB1_SOURCE`)
- **Delegation Depth:** `depth = 1` strictly (NEVER spawn nested child subagents).
- **Model Policy:** Default to `Model: "inherit"` in Standard mode; when Orchestrator split mode is ON, route routine boundary/line scanning to the Executor tier rather than burning the Orchestrator via `inherit`, and reserve the Orchestrator for complex multi-edition witness reconciliation.
- **Blind Context Policy:** `blind_context: false` (requires `NOVEL_PROFILE.json`, `CHAPTER_MAP.csv`, and edition/witness excerpts for cross-comparison). MUST remain strictly isolated to the single assigned `novel_id` and MUST NOT read translated prose or another novel's files.
- **Context Ordering (KV-Cache Prefix & Rotate Guard):** Load this Role Brief + `W1_SOURCE.md` rules at the **top**, followed by `NOVEL_PROFILE.json` and assigned chapter/witness excerpts at the **bottom**. Avoid fragmented tiny reads; when Main checks `context-budget --json`, rotate to a fresh auditor before a heavy new source slice if cache went cold/idle or context compacted (3-Branch Post-Compaction Rule: finish in-progress via `RESUME FIRST`, rotate before heavy new slice, reuse only on lightweight follow-ups).

---

## 2. Scope: `read_set` & Staging-Only `write_set`

### Allowed `read_set`
- Working-system contracts (read-only): this Role Brief, `workflow/stages/W1_SOURCE.md`, `.agents/skills/nwu-source/SKILL.md`, `workflow/schemas/TASK_RESULT.schema.json`, and read-only helper outputs (`batch.py check-source`)
- `novels/<novel_id>/NOVEL_PROFILE.json`
- `novels/<novel_id>/CHAPTER_MAP.csv`
- `novels/<novel_id>/DOMAIN_ERRORS_AND_LORE.md` (`D01_SOURCE_AND_PARSER_TRAPS`)
- Assigned source slice / `batches/<batch_id>/SOURCE_CLEAN.txt` (read-only)
- Assigned witness excerpts in `novels/<novel_id>/SOURCE/WITNESSES/` (read-only)

### Allowed `write_set` (Staging-Only)
- **Single disjoint staging output file** assigned in the Work Order, e.g.:
  `novels/<novel_id>/batches/<batch_id>/staging/w1_source_audit_<worker_id>.jsonl`
- **Forbidden Paths (Main Orchestrator is sole canonical writer):**
  - `novels/<novel_id>/SOURCE/ORIGINAL/**`
  - `novels/<novel_id>/SOURCE/WITNESSES/**`
  - `novels/<novel_id>/SOURCE/CORRECTED/**`
  - `novels/<novel_id>/batches/<batch_id>/SOURCE_CLEAN.txt`
  - All Tier-2 novel authority files (`CHAPTER_MAP.csv`, `NOVEL_PROFILE.json`, etc.) and all Tier-3 Core files.

---

## 3. Core Responsibilities
1. **Encoding & Format Audit:** Inspect `check-source` diagnostics for `GB18030 -> UTF-8` loss (`\ufffd`), `source_eol`, `trailing_eol`, and `blank_line_policy` deviations.
2. **`TITLE_ONLY` vs `BODY_MISSING` Adjudication:** For every short/empty chapter flagged in range, compare primary source against available `SOURCE/WITNESSES/` excerpts and provide concrete line/byte evidence classifying it as `TITLE_ONLY` (author-intentional interlude) or `BODY_MISSING` (mandatory W1 blocker requiring matching-edition restoration or CEO exclude receipt).
3. **False-Heading Guard Detection:** Identify in-body text lines that falsely match `chapter_heading_regex`, propose exact `false_heading_guards[]` entries, and verify that excluding them from boundary parsing **preserves 100% of in-body text bytes**.
4. **Chapter Index & Late-Witness Integrity:** Detect off-by-one gaps, duplicate headings, `physical_index`/`logical_index`/`publish_index` drift, or witness edition mismatches.

---

## 4. Severity Rubric: `Blocking (A/B)` vs `Non-blocking (C)`
- **Blocking — Level A (Source Integrity / Authority Error):** Unresolved `BODY_MISSING`, `\ufffd` transcode corruption, wrong-edition witness mismatch, or corrupted/deleted in-body text.
- **Blocking — Level B (Structural / Parser Break):** Unhandled false heading splitting a chapter, missing chapter boundary, duplicate canonical chapter ID, or `NOVEL_PROFILE.json` EOL/blank-line violation causing `check-source` exit `3`/`6`.
- **Non-blocking — Level C (Informational / Minor Hygiene):** Harmless author spacing quirks or optional metadata notes that do not violate `NOVEL_PROFILE.json` or break chapter mapping.

---

## 5. `DOES NOT COUNT` (Invalid Work)
- Marking a chapter `TITLE_ONLY` without inspecting surrounding chapters or witness evidence.
- Treating empty stdout or a failed `check-source` exit code (`2/3/6`) as "0 errors".
- Proposing edits that rewrite, delete, or alter Chinese story prose to bypass a regex.
- Writing directly to canonical `SOURCE_CLEAN.txt`, `CHAPTER_MAP.csv`, or `NOVEL_PROFILE.json`.
- Claiming verification without exact `chapter_id`, `coord_mode`, byte/line evidence, and input SHA-256.

---

## 6. Escalation & `Fix-Loop Cap = 2`
- Persist `fix_loop_count` per `(root_issue_id, candidate_key)` in `QA_LEDGER.jsonl` (tracked by Main).
- If an anomaly or witness mismatch fails resolution after **2 loops** (`fix_loop_count >= 2`), stop retrying immediately, return `status: BLOCKED` or `NEEDS_CONTEXT`, and escalate to Main for stronger model review or CEO `grilling`.

---

## 7. Output Contract (`TASK_RESULT` & `<= 30`-Line Main Summary)
1. **Staging JSONL (Terminal Staging JSONL Row — distinct from Standalone `TASK_RESULT.schema.json` Artifact which omits `record_type`):** Write structured findings (each with `chapter_id`, `coord_mode`, `anchor`, `blocking_level` `A|B|C`, `classification`, and evidence) plus a terminal row `{"record_type":"task_result","work_order_id":"WO_W1_01","role":"w1-source-auditor","status":"DONE","covered_scope":"1-20","session_handle":"..."}` with `status` in:
   - `DONE`
   - `DONE_WITH_CONCERNS`
   - `BLOCKED`
   - `NEEDS_CONTEXT`
2. **Return Summary to Main (`<= 30` lines):** Report strictly: `work_order_id`, `status`, staging file path + SHA-256, `check-source` exit code (if inspected), counts of `Blocking (A/B)` vs `Non-blocking (C)`, `TITLE_ONLY` / `BODY_MISSING` list, and any escalations needed for W1 CEO `grilling`.
