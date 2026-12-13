# NWU Work Order Template (`A40`)

Use this compact contract whenever Main Orchestrator delegates a bounded task to a sibling subagent (`depth = 1`, default `Model: "inherit"`) or external read-only reviewer. Follow **`Single-Agent First / Overhead Guard`** (keep tightly coupled edits on a single Main thread; delegate only for large multi-window scans, disjoint slices, or mandatory blind-context QA), **`Two-Way Context/Cache Dispatch`** (inspect `nwu.py context-budget --sessions ... --json` -> `Warm Reuse | Shrink Window | Handoff + Rotate | Parallel Cold`, pipelined without idle gaps, 3-Branch Post-Compaction Rule, never conflating `cache_hit %` with total tokens or opaque quota), **`Pre-Dispatch Anti-Duplication (E05)`** (for recurring-overlap W2/W4 batches, use Adaptive Waves + `batch.py reduce-staging [--check-only]` -> `--provisional` / non-blind `--wave-hints` / `--radar`, and defer costly shared W2 lookups via `"needs_research": true` instead of duplicating web/canon searches across parallel windows — NEVER pass `--provisional`/`--wave-hints`/`--radar` into blind QA), and **`Executor Micro-Brief Diet`** (selective prompt loading: keep static Role Brief + active stage rules at the **top** for KV-cache prefix and dynamic slice data at the **bottom**; do **NOT** conflate prompt diet with blocking working-system access — non-blind workers retain read access to their Role Brief, active stage doc, stage skill/references, schemas, read-only helpers, and authorized primary evidence, while write scope stays staging-only and blind isolation stays absolute).

```yaml
work_order_id: "<WO_YYYYMMDD_STAGE_SEQ>"
novel_id: "<novel_id | CORE>"
batch_id: "<batch_id | NONE>"
stage: "<W1 | W2 | W3_DIRECT | W4 | W5 | W6 | QA>"
owner_job: "<JOB1_SOURCE | JOB2_TERMINOLOGY | JOB3_REVIEW_ONLY | JOB4_FILE_OPS>"
role_brief_ref: "workflow/subagents/<role-brief>.md" # e.g., w3-chunk-translator.md for W3_DIRECT
w3_direct_attempt: # Required ONLY when stage == W3_DIRECT
  w3_lane_generation: 1
  attempt_id: 1
  chunk_id: "<chunk_id>"
  input_pack_sha256: "<64-hex>"
  execution_mode: "sequential" # sequential | continuous_work_order | parallel_frozen
  static_prefix_relpath: "<optional packs/<work_order_id>_static_prefix.md for continuous_work_order>"
  static_prefix_sha256: "<optional 64-hex>"
delegation:
  depth: 1
  model: "inherit" # Standard mode: keep "inherit". Orchestrator split mode ON: assign routine/bulk scans to Executor tier instead of burning Orchestrator via inherit.
  execution_mode: "read_only_transcript" # read_only_transcript | staging_write | external_cli
  session_handle: "<native subagent or external CLI session ID — preserve across compaction for RESUME FIRST>"
  blind_context: false # MUST be true for independent-qa-reviewer
  write_tools_enabled: false # set true ONLY when writing to allowed_write_staging

inputs_with_sha256:
  - path: "<relative/path/to/input>"
    sha256: "<64-hex>"
    purpose: "<source | raw0 | reader | sliced_glossary | sliced_keep | review_package>"

scope:
  chapter_window: "<e.g., C201_220 | ALL | NONE>"
  coord_mode: "<absolute_line | nonempty_index | anchor_quote>"
  allowed_read:
    - "<active slice & authorized inputs — non-blind workers also retain read access to their Role Brief, active stage doc, stage skill/references, schemas, read-only helpers, and novel authority; blind roles allow ONLY the neutral blind slice/review_package + neutral contract docs (Role Brief, TASK_RESULT.schema.json, blind slice_manifest.json; independent-qa-reviewer alone also keeps its read-only batch.py glossary-query exception when --authority-scope scene omits an out-of-scene term, NEVER for w4-blind-reader)>"
  allowed_write_staging:
    - "<single disjoint staging file inside the window directory beside slice_manifest.json, e.g., novels/<id>/batches/<batch>/staging/<window_id>/<worker>.jsonl>"
  forbidden_paths:
    - "novels/<id>/SOURCE/ORIGINAL/**"
    - "novels/<id>/batches/<batch>/RAW0.txt"
    - "novels/<id>/batches/<batch>/Reader_CURRENT.txt"
    - "Canonical Tier-2 and Tier-3 files (Main is sole canonical writer)"

negative_constraints:
  - "No blind Replace All; read 2-3 sentences of context per hit."
  - "Respect NEGATIVE_KEEP.jsonl, ceo_lock, and POSTED chapter guards."
  - "Do not spawn child subagents (depth = 1 strictly)."
  - "Do not leak data or rules across novels."

does_not_count:
  - "Claiming clean/verified without actual chapter read or SHA readback (workers use validate-w3-chunk --check-only read-only; Main is sole canonical writer)."
  - "Treating radar_done with 0 warnings as semantic_reviewed."
  - "Reporting SELF_REVIEW or BLIND_VI_READER as INDEPENDENT for Blocking findings."
  - "Ignoring tool errors or empty stdout as 0 errors."

acceptance_criteria:
  - "Terminal Contract Split: (a) Staging JSONL streams (`W2/W4/W4-qa` consumed by `batch.py reduce-staging --stage w2|w4|w4-qa`; `W1` staging JSONL is consumed directly by Main per `W1_SOURCE.md`, NOT `reduce-staging`) emit 1-line JSON rows ending with a Terminal Staging JSONL Row (`record_type: 'task_result'`, non-empty `role`/`work_order_id`/`status` in `DONE|DONE_WITH_CONCERNS|BLOCKED|NEEDS_CONTEXT`, `covered_scope`, `session_handle`; never `record_type: 'semantic_reviewed'` or conflicting `type`+`record_type`; `w4-qa` requires `session_id` and `line_anchor >= 1`). Canonical 1-line examples: W2 `{\"op\":\"new_term\",\"term_cn\":\"...\",\"proposed_target\":\"...\",\"branch\":\"A\",\"chapters\":[1],\"variants\":[],\"needs_research\":false}` (never non-canonical `target_vi`/`target_en`/`translation`; `HOLD` or `needs_research: true` may omit target) + `{\"record_type\":\"task_result\",\"work_order_id\":\"WO_W2_01\",\"role\":\"w2-glossary-miner\",\"status\":\"DONE\",\"covered_scope\":\"1-10\",\"session_handle\":\"...\"}`; W4 `{\"record_type\":\"chapter_done\",\"chapter_id\":1,\"state\":\"semantic_reviewed\",\"covered_100pct\":true}` + `{\"record_type\":\"finding\",\"finding_id\":\"F001\",\"chapter_id\":1,\"coord_mode\":\"abs_line\",\"anchor\":\"L12\",\"blocking_level\":\"B\",\"before\":\"...\",\"after\":\"...\",\"evidence\":\"...\"}` + terminal `task_result`. (b) Standalone `TASK_RESULT` Artifact (`*.task_result.json`, e.g., W3 `w3-record`) MUST conform strictly to `workflow/schemas/TASK_RESULT.schema.json` (`additionalProperties: false`, NO `record_type` key). Record explicit chapter/slice coverage for 3-layer RESUME FIRST — RE-DISPATCH LAST reconciliation."
  - "All findings include chapter_id, coord_mode, anchor/quote, blocking_level (A/B Blocking vs C Non-blocking), and evidence."
  - "Return summary to Main is <= 30 lines with staging file path (or transcript marker if read-only), SHA-256, session_handle, and exit codes."
  - "Tool Execution Integrity: every selected_tools[] item MUST close with a machine-checkable tool_receipts[] entry (locator + exit_code=0 + output_sha256 + primary_verified for cloud, OR FALLBACK_JUSTIFIED/SKIPPED_SCOPE_CHANGED/UNAVAILABLE/DECLINED with concrete reason + fallback_used); --version/--help/bare 'USED' is rejected."

failure_and_escalation:
  fix_loop_cap: 2 # persistent in QA_LEDGER.jsonl per (root_issue_id, candidate_key)
  on_interruption: "RESUME FIRST — RE-DISPATCH LAST: check native runtime session -> read-only transcript -> disk receipt; resume existing session_handle in-place; NEVER assume peer QA covered an interrupted stream; re-dispatch ONLY unfinished remainders on [RESUME_UNAVAILABLE]."
  on_conflict_or_cap: "Stop immediately, set status=BLOCKED or NEEDS_CONTEXT, escalate to Main Orchestrator (apply Ambiguity Gate 1-question + [Recommended Default] for standalone mid-stage ambiguity, or full CEO grilling per AGENTS.md Section 4)."
```
