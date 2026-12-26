# Upgrade Guide — Novel Workflow Unified (NWU)

Nhắn “Nâng cấp NWU”. AI tự kiểm tra và áp dụng khi an toàn. Nếu chỉ muốn xem, nhắn “Kiểm tra bản mới, chưa nâng cấp”. Khi mẫu đổi, AI cập nhật Saved Skill nếu có công cụ hoặc gửi bạn mẫu thay thế. Xem [Gemini Tasks](docs/GEMINI_TASK_USER_SKILL.md).

> “Nâng cấp NWU lên 2.1.0, sao lưu rồi gỡ các hướng dẫn cũ đã được gộp mà tôi chưa sửa.”

## From 1.6.13 to 2.0.0

Before replacing Core, read this transition in the verified new release. Start with the installed 1.6.13 launcher. Pin the product, version and source ZIP SHA-256 to one official release. A preview or version request stays read-only. For a requested update pause active writers and check outstanding WAL and recovery journals. A cleanly paused batch may remain open.

1. Run `python -B nwu.py upgrade --zip "<ZIP>" --check-only --json`. Require exit 0, `status=OK`, `check_only=true` and the expected hash. Match `removed_files` against both manifests and the installed old hashes, including the unmodified guides merged into stages and roles. Do not infer safety from a missing conflicts field. Stop on `UPGRADE_LOCAL_CONFLICT` or any uncertain provenance. Never force an edited template.
2. The quoted request covers only unchanged superseded Core files. For a shorter request without this authority, ask once before retirement, including after `UPGRADE_RETIRE_CONFIRMATION`. “Bản mới đã gộp vài hướng dẫn cũ, bạn đồng ý để AI sao lưu rồi gỡ các bản cũ chưa chỉnh sửa không?” Never combine `--latest` and `--allow-retire`. If the temporary ZIP expired, reacquire the same release, recheck SHA-256 and preview the pinned ZIP again.
3. With authority, use `python -B nwu.py upgrade --zip "<ZIP>" --allow-retire --json` on that exact archive. The updater checks again under lock, backs up before swap and journals recovery. Do not delete folders by hand. Under `novels/` only `novels/_template/` changes. Preserve all user novels, private preferences, local customizations and the merged workspace marker.
4. Check the running version, manifest, `core_hydration_zip_refresh` and `saved_skill_changed`. When `post_check` is missing, run `python -B nwu.py --version` and `python -B nwu.py diagnose --json` once in the upgraded workspace. Keep warnings explicit. On Hybrid verify the PC cache and wait for Drive convergence. Check the current account’s saved Skill after any update. Do not run developer suites or load manuscripts to verify Core.

## Updates initiated from v2 (including v2.1.0)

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

Use the returned `post_check` for both apply and NOOP. Only when absent, verify the version and run `diagnose --json` once in the target. No developer suites or manuscript inspection during a user update. A same-tag refresh needs an explicit upgrade request because the weekly reminder compares version numbers.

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

After Core, cache and Skill checks for this environment, use `legacy_novels` from post-check or diagnose. On B inspect the actual authorized Drive novel folders by ID and parent for profile display names and raw Master versions. An empty hydration folder says nothing about books. Missing CAST alone never identifies v1. Ask once only after a real upgrade and only for v1 books. A choice to defer or no reply ends the update with all novels intact. Follow the communication guide on later W1–W4 resumption. Small W5 edits and re-exports use v1 snapshots directly.

Sau khi nâng Core và kiểm xong môi trường, nếu còn truyện v1, dùng tên hiển thị và hỏi chung một lần ngay trong phiên. Ví dụ “Mùa gió và Đường về vẫn dùng cách lưu cũ, bạn muốn AI sao lưu, sắp gọn và kiểm tra độc lập truyện nào ngay, hay để khi dịch tiếp mới làm?” Nếu chưa trả lời, giữ nguyên. Chỉ hỏi lại đúng truyện v1 khi mở W1–W4 mà chưa có lựa chọn. Không hỏi khi NOOP, chỉ xem, không còn v1, sửa nhẹ W5 hoặc xuất lại. Báo kết quả nâng cấp và từng truyện riêng.

### Review by write scope

Core-only upgrades, mechanical `--clean-config` cleanup (with backup and exact diff), checks and no-ops with zero interpretive changes require technical checks only. Stop on unexpected private writes. For any authorized novel knowledge-structure migration with interpretive changes, back up first, then require read-only `workflow/subagents/independent-qa-reviewer.md` (mid-tier High, Upgrade section) on actual changes before handoff. Keep the backup until QA and user confirmation. Novel migration never grants configuration access.

### One selected novel at a time

The same assistant performs the approved work. Check edition, raw schema version, source hashes and unfinished packets. Finish or reconcile pending work first. Preserve historical W2 evidence including empty versus missing lists. Reconcile effective decisions with their contemporary choices, later authorized revisions, locks, actual occurrences and exceptions. Keep homonyms separate and check existing senses before merging. Never append obsolete instructions or promote an old single-chapter choice to a global rule.

1. Run `python -B nwu.py batch migrate-novel --novel ID --dry-run`. Prepare only supported adjustments in the optional JSON file described in [CLI_INTERFACE.md](workflow/helpers/CLI_INTERFACE.md). Separate individual voice, directed relationships, scoped B/C usage, narrative rules and lore. Compare any unresolved item with source evidence before applying.
2. Preview with the same `--patch-file FILE` if needed. Use `python -B nwu.py batch migrate-novel --novel ID --apply` with that same option when applicable. Keep the single verified pre-write backup, including previous history. The guarded write returns `REVIEW`. Check the actual diff and report the pending independent review. Do not touch other novels, sources, RAW0, prior Readers, posted files or closed batches.
3. Before handoff request one [independent reviewer](workflow/subagents/independent-qa-reviewer.md) (mid-tier High, Upgrade section) for the backup, exception, and real-packet comparison, with additional equal peers by load. Supply the original backup, actual results and relevant slices. Inspect `diagnose --novel ID --json`. For open work only, use a valid `w3-next --check-only` preview or appropriate `slice-window` in fresh staging (W4 requires an actual draft). Check actual projection and first issued Direct input separately. Never issue mock work or reopen a closed batch for proof. Resolve defects and report any open check clearly while preserving the backup.

Use `integrity upgrade-recover` only for a pending Core swap and `batch recover` for a verified pending novel intent under existing authority. To undo a completed update before migration, restore a matched Core, marker, cache and Skill. After a novel moved to v2, first reconcile subsequent edits against the verified backup and test coordinated restoration on a copy. Never open v2 data with v1 or overwrite later work.

## References
- Human Quick-Start (Tiếng Việt): [START_HERE.md](START_HERE.md)
- Overview: [README.md](README.md)
- Agent Contract: [AGENTS.md](AGENTS.md)
- Gemini Tasks Guide & Saved Skill Templates: [docs/GEMINI_TASK_USER_SKILL.md](docs/GEMINI_TASK_USER_SKILL.md)
- CLI Reference: [workflow/helpers/CLI_INTERFACE.md](workflow/helpers/CLI_INTERFACE.md)
