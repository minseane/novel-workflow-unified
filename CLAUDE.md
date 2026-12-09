# Claude Code Bridge — NWU (`zh -> vi`)

Read `AGENTS.md` and `.agents/rules/nwu-safety-invariants.md` in full before executing any workflow command (`/new`, `/clean-source`, `/w1`..`/w6`, `/compare`, `/save-edits`, `/wiki`, `/level`, `/upgrade`).

- Canonical contract & routing: `@AGENTS.md`
- Safety invariants: `@.agents/rules/nwu-safety-invariants.md`
- Skills: `.agents/skills/nwu-*/SKILL.md`
- Thin CLI launcher: `python -B nwu.py <batch|integrity|patch|export|radar> ...` (direct `python workflow/helpers/*.py` calls remain 100% supported)
- Interrupted-dispatch rule: **RESUME FIRST — RE-DISPATCH LAST** (`runtime sessions -> read-only transcripts -> disk receipts`; never restart resumable sessions or assume peer QA covered an interrupted stream).
