# Claude Code Bridge — NWU (`zh -> vi`)

Read `AGENTS.md` and `.agents/rules/nwu-safety-invariants.md` in full before executing any workflow task (`NEW`, `clean-source`, `W1`–`W6`, `upgrade`, or natural-language translation/editing requests).

- Canonical contract & stage routing: `@AGENTS.md`
- Always-on safety invariants: `@.agents/rules/nwu-safety-invariants.md`
- Stage guides: `workflow/stages/{NEW,W1_SOURCE,W2_TERMINOLOGY,W3_DIRECT,W4_READER_QA,W5_CORRECTION_EXPORT,W6_LEARNING}.md`
- Follow the requested stage in `workflow/stages/`, including W1 for `/clean-source`. Delegate using `workflow/subagents/`. Load the two artwork skills only for still images. See `UPGRADE.md` before an update or v1 resumption.
- Root CLI launcher: `python -B nwu.py <batch|integrity|patch|export|radar|crawl|publish|upgrade|diagnose> ...` (direct `python -B workflow/helpers/*.py` calls remain supported; see `workflow/helpers/CLI_INTERFACE.md`)
- Interruption recovery rule: **Resume first, re-dispatch last** — inspect live runtime sessions, read-only transcripts, and on-disk state (`BATCH_STATE.json`, `staging/`, file hashes) before reissuing; never restart resumable sessions or assume another reviewer covered an interrupted slice.
