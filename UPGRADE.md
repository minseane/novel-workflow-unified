# Upgrade Guide — Novel Workflow Unified (NWU)

Nhắn “Nâng cấp NWU”. AI tự kiểm tra và áp dụng khi an toàn. Nếu chỉ muốn xem, nhắn “Kiểm tra bản mới, chưa nâng cấp”. Khi mẫu đổi, AI cập nhật Saved Skill nếu có công cụ hoặc gửi bạn mẫu thay thế. Xem [Gemini Tasks](docs/GEMINI_TASK_USER_SKILL.md).

> “Nâng cấp NWU lên 2.1.5, sao lưu rồi gỡ các hướng dẫn cũ đã được gộp mà tôi chưa sửa.”

## From 1.6.13 to 2.0.0

Before replacing Core, read this transition in the verified new release. Start with the installed 1.6.13 launcher. Pin the product, version and source ZIP SHA-256 to one official release. A preview or version request stays read-only. For a requested update pause active writers and check outstanding WAL and recovery journals. A cleanly paused batch may remain open.

1. Run `python -B nwu.py upgrade --zip "<ZIP>" --check-only --json`. Require exit 0, `status=OK`, `check_only=true` and the expected hash. Match `removed_files` against both manifests and the installed old hashes, including the unmodified guides merged into stages and roles. Do not infer safety from a missing conflicts field. Stop on `UPGRADE_LOCAL_CONFLICT` or any uncertain provenance. Never force an edited template.
2. The quoted request covers only unchanged superseded Core files. For a shorter request without this authority, ask once before retirement, including after `UPGRADE_RETIRE_CONFIRMATION`. “Bản mới đã gộp vài hướng dẫn cũ, bạn đồng ý để AI sao lưu rồi gỡ các bản cũ chưa chỉnh sửa không?” Never combine `--latest` and `--allow-retire`. If the temporary ZIP expired, reacquire the same release, recheck SHA-256 and preview the pinned ZIP again.
3. With authority, use `python -B nwu.py upgrade --zip "<ZIP>" --allow-retire --json` on that exact archive. The updater checks again under lock, backs up before swap and journals recovery. Do not delete folders by hand. Under `novels/` only `novels/_template/` changes. Preserve all user novels, private preferences, local customizations and the merged workspace marker.
4. Check the running version, manifest, `core_hydration_zip_refresh` and `saved_skill_changed`. When `post_check` is missing, run `python -B nwu.py --version` and `python -B nwu.py diagnose --json` once in the upgraded workspace. Keep warnings explicit. On Hybrid verify the PC cache and wait for Drive convergence. Check the current account’s saved Skill after any update. Do not run developer suites or load manuscripts to verify Core.

## Updates initiated from v2 (including v2.1.5)

For a requested update, `upgrade --latest` can retire a formerly managed file only when the verified release no longer contains it and its bytes match the previous manifest. Backups, lock, journal and conflict checks still apply. Leave untracked files alone. A manually supplied ZIP still needs explicit authority and the pinned path when retiring files (`--allow-retire`). Use `--check-only` for previews.

**Upgrading from v2.0.3 (legacy markers & retired config keys):** The v2.1.0 updater reads legacy markers containing retired `external_translation_lane` fields and emits a clean marker on valid upgrade (never rewriting the marker during `diagnose`). `_post_check` runs uniformly after lock release for `--latest`, `--zip`, and real `NOOP` (never for previews or check-reminder). If an older v2.0.3 updater lacks `post_check`, run `python -B nwu.py diagnose --json` once from the new launcher.

- **`lifecycle_status` (optional):** On `NOVEL_PROFILE.json`, set `active`, `completed`, or `archived` only when requested by the user. Missing keeps existing behavior. `completed`/`archived` suppresses periodic upgrade reminders while keeping read/export open.
- **Cleaning retired config keys (`--clean-config`):** Run `python -B nwu.py batch migrate-novel --novel ID --clean-config --dry-run` (then `--apply` when authorized). Runs independently of Master v2 status, backs up first, diffs, and removes only retired keys (`default_w3_lane`, `default_w3_adapter`, `w3_lane`, `w3_adapter`, `no_ask_lane`) at the authorized profile/prefs scope — never touching history or global prefs when authorized for one book only.
- **Breaking change for helpers reading `slice-window` / `build-review-pkg` `out`:** By default these commands now emit `read_parts` (no full parallel JSON); `out` points to the first reading part. Pass `--debug-json` when a diagnostic script expects the full JSON path.


**PC · Installed v2 launcher**

```text
python -B nwu.py upgrade --latest --json
```

The assistant handles these steps. Skip the separate reminder on upgrade turns. Use `upgrade --latest` for a requested upgrade or add `--check-only` for a preview. If the installed launcher predates this flag, use the verified release launcher and ZIP procedure below. On the first writable turn, `upgrade --check-reminder` checks at most once every seven days by default. Mention a newer version in one line at the end of the first reply. Never run this in read-only mode.

Use the returned `post_check` for both apply and NOOP. Only when absent, verify the version and run `diagnose --json` once in the target. No developer suites or manuscript inspection to verify Core. After a real Core upgrade succeeds, reopen the updated `UPGRADE.md` (`## After the upgrade`; on Drive B read it from the verified hydrated sandbox) before replying so current post-upgrade guidance applies. A same-tag refresh needs an explicit upgrade request because the weekly reminder compares version numbers.

**Cloud.** Pin one official release, including same-tag updates. Fetch its `-source.zip` asset and `CORE_HYDRATION.zip` with `SHA256SUMS.txt` (prefer `curl -fsSL --retry 3` on Linux). Verify both SHA-256 values, the source manifest and release identity before use. Stop on mixed builds. Use the official cache directly in a fresh empty sandbox directory. Never rebuild it in the sandbox or clear an old directory. Use the verified ZIP procedure there. Before replacing full-tree files, check Drive against the opening baseline, hashing uncertain files even at equal size. Keep the merged WORKSPACE.json. Write only changes, with the cache after Core and SYSTEM_VERSIONS.json last. Follow the archive and recovery rules in [the Skill](docs/GEMINI_TASK_USER_SKILL.md). After readback, require hydrate MATCH against the independent live manifest, restore the live marker, check version and diagnose. Report Drive, PC sync and each account's Skill separately.

---

## 1. Official Release Source & Ownership Boundary

- **Configured official release source for NWU:** [NWU Public Releases](https://github.com/minseane/novel-workflow-unified/releases/latest) *(configured deployment target — never hardcode a specific version as "latest" and never pull an arbitrary Git `HEAD`)*.
- **No private or per-machine release feeds:** Both local installations and public distributions share the same official release source. Owning a local installation does not grant upstream repository authority.
- **Offline / restricted network fallback:** When you ask for `upgrade`, the AI identifies the active product (NWU) and fetches the matching official release ZIP if network access is available. If it cannot download the ZIP, it reports the exact obstacle and accepts a verified release ZIP you provide.

---

## 2. Before You Upgrade

1. **Backup:** The assistant verifies the backup before applying.
2. **Pause active writes cleanly:** Upgrading is allowed when batches are cleanly paused — distinguish a paused batch from an active writer process, unfinished write, or unresolved WAL intent. Stop active writes first; never mark unfinished work approved just to upgrade.
3. **Verify Python:** Confirm Python **3.11–3.15** is available on `PATH` (standard library only, `0` external dependencies).
4. **Your books stay untouched:** Upgrading updates local release metadata and managed Core files (`SYSTEM_VERSIONS.json` / `RELEASE_MANIFEST`). Existing novels (`novels/<novel_id>/`), `user_config/`, locked glossaries, custom style rules, chosen presets, and historical snapshots are preserved without forced migration.

---

## 3. Path A — Pinned ZIP, offline or legacy launcher

**From 1.6.2.** Extract the verified new release separately. Run the commands below from that new folder with `--workspace` pointing to your existing installation. The old launcher cannot merge the workspace version. Run the final checks from the upgraded folder itself.

Use the verified launcher (`python -B nwu.py upgrade`, which invokes `integrity upgrade-zip`) to inspect the release ZIP first before changing anything on disk:

```text
python -B nwu.py upgrade --workspace "<existing_folder>" --zip "<path_to_release.zip>" --check-only --json
```

*(Direct helper equivalent: `python -B nwu.py integrity --workspace "<existing_folder>" --json upgrade-zip --zip "<path_to_release.zip>" --check-only`. Pass `--workspace "<path>"` when running from a separate extracted launcher against an existing installation.)*

1. **Review the preview:** The updater validates archive root, product identity, version, required files, integrity, and managed Core scope against the manifest. It reports additions, replacements, any locally customized files, and obsolete distribution files eligible for cleanup.
2. **Preserve local customizations:** You do not need to keep a separate prior archive or download two ZIPs by default (an optional prior baseline may be used when already available and helpful). When a managed file was edited locally or its status is unclear, the updater stops the transaction and lists conflicts. The version merge preserves local workspace settings and a separate candidate choice.
3. **Never half-install:** If essential Core files are missing or the archive fails integrity checks, stop and use Path C (clean sibling installation) instead.
4. Apply a clean, authorized update without `--check-only`. Use the pinned procedure above when retirements are needed.
5. **If an upgrade is interrupted:** Keep both the original backup and any partially updated directory. If a swap journal is pending, use the verified new launcher with `integrity --workspace "<existing_folder>" --json upgrade-recover --patch-id "<id>"`. Otherwise inspect state read-only with `python -B nwu.py diagnose --json`, and restore cleanly from backup (or switch to a fresh sibling folder via Path C) before resuming novel work. Do not use `W6` for Core maintenance.

---

## 4. Path B — Git Checkout (Developers)

1. Back up the full installation, including untracked `novels/` and `user_config/`. Check `git status --short` and `git diff` to confirm private novel data stays outside tracked files.
2. Fetch or test the verified target revision in a separate clean checkout before switching your working copy. Never point two writers at the same novel folder.
3. Review any local modifications individually before switching.

---

## 5. Path C — Clean Sibling Folder Fallback (Corrupted Core or Pre-Helper)

If `nwu.py` cannot run (for example, missing Python setup or a damaged Core script):

1. Extract the verified release `.zip` into a **new sibling folder** (for example `NWU_new` alongside your existing folder). Do not extract directly on top of your old folder, which can leave deleted Core files behind.
2. Copy **only** your personal data from the old folder into the new folder:
   - `novels/<novel_id>/` for each of your novels (**do not copy `novels/_template/`**, so you keep the upgraded template).
   - `user_config/` (your local settings and rules).
3. Verify the new installation before retiring the old backup folder.

---

## 6. After Upgrading — Verify, Refresh Hydration Cache & Update Saved Skill

For Gemini Tasks, prefer PC and Drive sync for larger upgrades (roughly 15–20 files or more) when available. For multi-file Cloud swaps keep temporary ID notes in the sandbox and recheck Drive after compaction. Before reporting, revisit `workflow/COMMUNICATION_PROTOCOL.md` and distinguish temporary readback, final Drive verification and PC sync.

1. **Only if the installed launcher did not return post_check**, run in the updated folder.
   ```powershell
   $env:PYTHONDONTWRITEBYTECODE='1'
   python -B nwu.py --version
   python -B nwu.py diagnose --json
   ```
2. Report the verified version and any unresolved issues.
3. **Refresh the Gemini Tasks hydration package (PC only):** Check the automatic refresh result first. Only if missing or stale after a successful Core upgrade, rebuild `_gemini_tasks/CORE_HYDRATION.zip` from the upgraded distribution using `python -B nwu.py integrity core-hydration-zip --action build`. If cache refresh fails, keep the successful Core upgrade, report clearly that the cached ZIP is stale, and rely on verified Core files directly until the cache is rebuilt.
4. On B hydrate the installed version in an isolated sandbox and use the verified pinned path there to merge the marker and retire old package members. Compare with a fresh hydrate of the official cache against its separate source manifest. Do not remove individual guides from Drive, pass retirement options to Drive or upload the sandbox. Under normal archive and ID safeguards replace only the launcher, merged marker, official cache and finally the manifest. Read all four back by ID, verify SHA-256 and require a clean hydrate MATCH. Preserve old IDs until verified. A full A workspace stays full, with PC authoritative on Hybrid.
At final IDs verify every changed file's unique name, parent, size and raw non-Docs type. Compare all available SHA-256 or MD5 metadata to local bytes in batches. If some checksums are present, read back individual missing checksums. If the host exposes none at all, avoid bulk downloads over 20 files. Always read back SHA-256 for all four critical files and every suspect file. Any mismatch stops completion. Hydrate the downloaded cache into an empty folder against the independent live manifest and require MATCH. Report reduced coverage when checksums are unavailable.
Compare saved_skill_sha256 to the previous template. If changed, update this account's saved Skill automatically when supported, preserving A/B and user choices. Verify by reading it back. Otherwise supply the exact replacement if needed. Leave an unchanged Skill alone.

---

## After the upgrade

After Core, cache and Skill checks for this environment (and after reopening the updated `UPGRADE.md` on a real Core upgrade; on Drive B read it from the hydrated verified sandbox), check `legacy_novels` from `post_check` or `diagnose` AND check whether an active **Latest-Release Project Delta** applies below. On Drive B inspect only the relevant authorized Drive novel folders by ID/parent for display names and raw Master version when needed; an empty hydration folder says nothing about books, and missing CAST alone never identifies v1.

- **Single combined question for undecided books (never two separate prompts):** Only after a real Core upgrade — skip on NOOP, preview, check-reminder, minor W5 edits, re-export, or when only `completed`/`archived` `v1` books remain (`completed` `v2` books may still be refreshed if chosen). Inventory lightly from existing metadata/files (`BATCH_STATE.json` → `stage`) without deep-scanning sources or manually reloading every `MASTER_GLOSSARY.json` after machine checks. Distinguish: (a) confirmed `v1` books, (b) eligible `v2` books between batches or completed, and (c) books with any open `W2–W5` batch (even cleanly paused) or unclear status (report as deferred; never auto-close batches). Ask **once in plain language** for undecided choices, e.g.:
  > “Bộ A còn dùng cách lưu cũ, em có thể sao lưu rồi chuyển sang cách mới. Bộ B cần rà lại hồ sơ, em sẽ kiểm độc lập trước khi ghi. Bộ C đang dịch dở nên em giữ nguyên. Anh muốn làm A, B, cả hai hay để sau?”
  Drop inapplicable clauses; if no book is eligible right now, report only what is deferred. Silence or deferral ends the update with all novels untouched. Keep Drive write consent separate (do not re-ask if already clearly granted).
- **Explicit user requests & multi-generation jumps:** If the user already named the target books/scope (or explicitly requests a `v1` migration or older `v2` profile refresh across multiple versions), execute **Part 2** directly within that exact scope without re-asking.

### Part 1 — Latest-Release Project Delta (`v2.1.2 → v2.1.3–2.1.5`)

*(Maintainer rule: keep this short section ONLY when the newest release vs. the immediately preceding latest release meaningfully impacts or recommends refreshing existing novel projects. Delete this block cleanly on the next Core-only release; always keep Part 2 below permanently.)*

- **Who this applies to (evidence-based, never guess age):** Do not equate the installed Core version with when a book's profile was created or refreshed (schemas have no refresh timestamp). Identify older `v2` candidates from observable evidence only: missing `primary_genre`, thin or oversized `CANON_STYLE.md` (`> 8 KiB` reminds dedup; `> 10 KiB` mixed legacy files are skipped when `NEW` cross-references style), or stale progress/source notes. If evidence is unclear, do not claim the book predates `v2.1.3` and do not write. Exclude books already created or refreshed on `v2.1.3+`, and defer any book with an unclosed `W2–W5` batch or unclear status.
- Include eligible books in the single combined post-upgrade question above; once approved, run **Part 2B** without asking piecemeal per novel.

---

### Part 2 — Permanent General Guide for Existing Novels (Multi-Generation Upgrades)

#### A. `v1 → v2` Structure Migration (`legacy_novels`)

When undecided `v1` books remain after a Core upgrade (included in the single combined question above; e.g. the `v1` clause: *“Mùa gió và Đường về vẫn dùng cách lưu cũ, bạn muốn AI sao lưu, sắp gọn và kiểm tra độc lập truyện nào ngay, hay để khi dịch tiếp mới làm?”*), or before resuming `W1–W4` on an undecided `v1` book (skip `completed`/`archived` `v1` reminders; use `v1` snapshots directly for minor W5 edits or re-exports):

- **Review by write scope:** Core-only upgrades, mechanical `--clean-config` cleanup (a separate authorized command — never a Master migration; backup + diff), checks and no-ops with zero interpretive changes require technical checks only. Stop on unexpected private writes. For any authorized `v1 → v2` knowledge-structure migration with interpretive changes, back up first, then require read-only `workflow/subagents/independent-qa-reviewer.md` (mid-tier High, `Upgrade` section) on actual results after `REVIEW` before handoff (do not apply two-pass `NEW` review to mechanical conversions). Keep the backup until QA and user confirmation. Novel migration never grants configuration access.
- **One selected `v1` novel at a time:** Check edition, raw schema version, source hashes and unfinished packets. Finish or reconcile pending work first. Preserve historical W2 evidence including empty versus missing lists. Reconcile effective decisions with their contemporary choices, later authorized revisions, locks, actual occurrences and exceptions. Keep homonyms separate and check existing senses before merging. Never append obsolete instructions or promote an old single-chapter choice to a global rule.
  1. Run `python -B nwu.py batch migrate-novel --novel ID --dry-run`. If using `--patch-file FILE`, follow the full-replacement `NO-LOSS` contract in [CLI_INTERFACE.md](workflow/helpers/CLI_INTERFACE.md): omit unchanged keys, compare full old vs. proposed text when supplying `canon_style`, `domain_errors` or `profile_notes` (which replace the whole file/field), preserve exceptions, and check interpretive profile proposals before writing. Separate individual voice, directed relationships, scoped B/C usage, narrative rules and lore; verify unresolved items against source evidence.
  2. Preview with the exact `--patch-file FILE` and require 0 issues before applying `python -B nwu.py batch migrate-novel --novel ID --apply` with that same file. Keep the single verified pre-write backup, including previous history. The guarded write returns `REVIEW`. Check the actual diff and report the pending independent review. Do not touch other novels, sources, RAW0, prior Readers, posted files or closed batches.
  3. Before handoff request one [independent reviewer](workflow/subagents/independent-qa-reviewer.md) (mid-tier High, `Upgrade` section) for the backup, exception, and real-packet comparison, with additional equal peers by load. Supply the original backup, actual results and relevant slices. Inspect `diagnose --novel ID --json`. For open work only, use a valid `w3-next --check-only` preview or appropriate `slice-window` in fresh staging (W4 requires an actual draft). Check actual projection and first issued Direct input separately. Never issue mock work or reopen a closed batch for proof. Resolve defects and report any open check clearly while preserving the backup.

#### B. Older `v2` Foundation Profile Refresh (`NO-LOSS`, One Novel at a Time)

Use this workflow when refreshing older `v2` novel foundations (`NOVEL_PROFILE.json`, `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`) after multi-generation upgrades or an approved Latest-Release Delta. Prioritize active books between batches first, then completed books.

1. **Strict isolation, read/write scope & open batches:** Never open `user_config/`, Hako config, or any other novel's files (cross-novel craft consultation is restricted exclusively to Main in `NEW` under `NEW.md` — never in Upgrade). Read only the necessary evidence of the selected book, keeping `SOURCE/ORIGINAL/`, `SOURCE/CORRECTED/`, `WITNESSES/`, `RAW0.txt`, `Reader_CURRENT.txt`, `CHAPTER_MAP.csv`, history and `publish/hako_ledger.json` strictly **read-only**. Write ONLY `NOVEL_PROFILE.json`, `CANON_STYLE.md` and `DOMAIN_ERRORS_AND_LORE.md` of approved novels — **discovering a defect outside these 3 files never grants write permission** (only report its exact location). Defer any novel with an unclosed `W2–W5` batch (even cleanly paused) or unclear status without closing the batch; continue other eligible books. Route ongoing `v1` novels to Part 2A (keep completed `v1` books on `v1` without creating `CAST_RELATIONS.json`). Stop writes and report if a `v2` novel is missing `CAST_RELATIONS.json`.
2. **Real progress, source & deep reading (no skimming):** Distinguish translated (`Reader_CURRENT.txt`) vs. posted (`POSTED`) milestones; record unknown status plainly. Follow the exact edition, working source path (`ORIGINAL` vs. `CORRECTED`), encoding and EOL. A file absent from a sandbox or blocked by permissions is not proof of deletion — keep unverified parts intact and ask for the file if needed. Read `workflow/craft/zh-vi-craft.md` and all 3 current foundation files completely; when stuck on a genre convention, consult the relevant section of the matching bundled `presets/genres/*.md` and verify against this book (never guess a genre if unclear). Run `probe-source` when source is available and read real scenes with `read_file`:
   - For active books: one small recent translated sample for continuity (plus opening scene if old Canon is sparse), and deep reads on the untranslated range (next chapter, 1–2 arc/register shifts, final chapter if present), plus targeted script scans on the untranslated range.
   - For completed books: inspect real available scenes as needed and skip looking for untranslated chapters.
   - If a rule is unclear, compare a scene where it applies with one where it might fail in this book. If evidence is missing, keep the existing choice and say what remains unverified. Report clearly which range scripts scanned, which scenes were deep-read, and any missing source or `DOMAIN_ERRORS_AND_LORE.md` as unverified — never claim word-by-word full-book reading or 100% OCR detection.
3. **Update only the 3 foundation files with strict `NO-LOSS`:**
   - **`NOVEL_PROFILE.json`:** Add valid `primary_genre` (and up to 2 non-duplicate `secondary_mixins` when justified by evidence or user confirmation — never guess). Preserve historical notes when updating progress/working source path in `notes`. Set `lifecycle_status` **only when explicitly requested by the user** (never infer permission from seeing a book ended). Clear `legacy_source_inventory_ref` to `null` only after verifying on disk that the target file is actually gone. Keep `schema_version`, `editions`, matching regexes and historical flags intact.
   - **`CANON_STYLE.md` & `DOMAIN_ERRORS_AND_LORE.md`:** Make rules clear, unambiguous and free of Core/craft duplication. Impose **no minimum byte floor** and **no fixed example count** (`> 8 KiB` is a dedup reminder only). Never delete a rule merely because a term appears in `MASTER_GLOSSARY.json` — preserve conditions, counterexamples, milestones, voice nuances and pointers when moving arc/chapter specifics into `DOMAIN_ERRORS_AND_LORE.md`. Fix stale operational notes contradicted by current Core, but never copy general CLI or Fast Hako manuals into novel profiles.
   - **Out-of-scope `MASTER_GLOSSARY.json`:** Part 2B does NOT clean `MASTER_GLOSSARY.json` by default and never treats English or historical notes as junk (`terms.py` filters only pure admin/migration fragments in reading views, not all remarks). Only report suspected system junk leaking into `usage_note`; modify `MASTER_GLOSSARY.json` only under an explicit separate user request via standard `patch term --check-only` (checking `uses[]`, preserving locks, pending/conditional remarks, and non-empty meaningful `usage_note` ≥ 1 char on all `B`/`C` entries).
4. **Pre-write independent review (per novel, before overwriting):** Isolate packets per novel (never mix multiple books). Prepare the proposed files and diff against the untouched original (or recoverable backup) **before overwriting**. Keep roles strictly distinct (no third pass):
   - **Two-tier path (when both tiers and enough calls are available):** First run **1 read-only `mid-tier High` blind read** (`NEW / W1` blind-read task ONLY — never hand the full `Upgrade` card; receives `AGENTS.md` + proposed 3 files + compact Master/CAST or changed slice for large tables; no shell/source/guides; marks external targets `chưa xác minh`) → Main verifies external targets and fixes confirmed errors on the proposal → **1 fresh `flagship` primary QA** (`inherit` only when Main is also `flagship`; applies `NEW / W1` primary QA + `Upgrade` `NO-LOSS` criteria on the revised proposal; receives craft guide, diff vs. original, milestones/locks and live source paths; opens independent source scenes before reading Canon to check `NO-LOSS`, real scenes, cross-file consistency, zero bloat and scope).
   - **One-tier / one-call collapse:** Combine both tasks into **1 single independent review pass** per the `NEW` card and `Upgrade` `NO-LOSS` criteria (never run two same-tier passes).
   - **Missing independence, unresolved disagreement, or primary QA `NEEDS_FIX`:** Keep changes unwritten as a draft when independence is missing or material findings remain unresolved. If primary QA returns `NEEDS_FIX`, correct and verify the draft, summarize the material changes and obtain one confirmation for the corrected drafts before writing (do not add a third pass; never self-approve; do not re-ask for blind-read fixes resolved before primary QA; do not treat content confirmation as Drive write consent). Clean proposals cleared by primary QA under an approved request write directly.
5. **Safe write, readback & scoped `diagnose`:** Confirm the originals did not change concurrently and that the files to write match the exact version cleared by QA or explicitly approved by the user after correction, write only the approved files, read back edited sections, then run **`python -B nwu.py diagnose --novel ID --json`** (always pass `--novel ID` per book so unrelated books' Master files are not reloaded). Treat `diagnose` as structural verification only — never proof of translation or craft quality. Fix only structural errors introduced by your approved diff within scope, report size warnings or out-of-scope issues without touching them, and summarize per book what changed, what stayed untouched, what remains unverified/deferred, and how many review passes actually ran.

#### C. Recovery & Rollback

Use `integrity upgrade-recover` only for a pending Core swap and `batch recover` for a verified pending novel intent under existing authority. To undo a completed update before migration, restore a matched Core, marker, cache and Skill. After a novel moved to v2, first reconcile subsequent edits against the verified backup and test coordinated restoration on a copy. Never open v2 data with v1 or overwrite later work.

## References
- Human Quick-Start (Tiếng Việt): [START_HERE.md](START_HERE.md)
- Overview: [README.md](README.md)
- Agent Contract: [AGENTS.md](AGENTS.md)
- Gemini Tasks Guide & Saved Skill Templates: [docs/GEMINI_TASK_USER_SKILL.md](docs/GEMINI_TASK_USER_SKILL.md)
- CLI Reference: [workflow/helpers/CLI_INTERFACE.md](workflow/helpers/CLI_INTERFACE.md)
