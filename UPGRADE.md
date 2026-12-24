# Upgrade Guide — Novel Workflow Unified (NWU)

Nhắn “Nâng cấp NWU”. AI tự kiểm tra và áp dụng khi an toàn. Nếu chỉ muốn xem, nhắn “Kiểm tra bản mới, chưa nâng cấp”. Khi mẫu đổi, AI cập nhật Saved Skill nếu có công cụ hoặc gửi bạn mẫu thay thế. Xem [Gemini Tasks](docs/GEMINI_TASK_USER_SKILL.md).

**PC · Run once in the installed workspace**

```text
python -B nwu.py upgrade --latest --json
```

The assistant handles these steps. Skip the separate reminder on upgrade turns. Use `upgrade --latest` for a requested upgrade or add `--check-only` for a preview. If the installed launcher predates this flag, use the verified release launcher and ZIP procedure below. On the first writable turn, `upgrade --check-reminder` checks at most once every seven days by default. Mention a newer version in one line at the end of the first reply. Never run this in read-only mode.

Use the returned `post_check` for both apply and NOOP. Only when absent, verify the version and run `diagnose --json` once in the target. No developer suites or manuscript inspection during a user update. A same-tag refresh needs an explicit upgrade request because the weekly reminder compares version numbers.

**Cloud.** Pin one official release, including same-tag updates. Fetch its `-source.zip` asset and `CORE_HYDRATION.zip` with `SHA256SUMS.txt` (prefer `curl -fsSL --retry 3` on Linux). Verify both SHA-256 values, the source manifest and release identity before use. Stop on mixed builds. Use the official cache directly in a fresh empty sandbox directory. Never rebuild it in the sandbox or clear an old directory. Use the verified ZIP procedure there. Before replacing full-tree files, check Drive against the opening baseline, hashing uncertain files even at equal size. Keep the merged WORKSPACE.json. Write only changes, with the cache after Core and SYSTEM_VERSIONS.json last. Follow the archive and recovery rules in [the Skill](docs/GEMINI_TASK_USER_SKILL.md). After readback, require hydrate MATCH against the independent live manifest, restore the live marker, check version and diagnose. Report Drive, PC sync and each account's Skill separately.

---

## 1. Official Release Source & Ownership Boundary

- **Configured official release source for NWU:** [NWU Public Releases](https://github.com/minseane/novel-workflow-unified/releases/latest) *(configured deployment target — never hardcode a specific version as "latest" and never pull an arbitrary Git `HEAD`)*.
- **No private or per-machine release feeds:** Both local installations and public distributions share the same official release source. Owning a local installation — or having an `external_translation_lane.operator` label in `WORKSPACE.json` — does not grant upstream repository authority.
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

*(Direct helper equivalent: `python -B nwu.py integrity upgrade-zip --workspace "<existing_folder>" --zip "<path_to_release.zip>" --check-only --json`. Pass `--workspace "<path>"` when running from a separate extracted launcher against an existing installation.)*

1. **Review the preview:** The updater validates archive root, product identity, version, required files, integrity, and managed Core scope against the manifest. It reports additions, replacements, any locally customized files, and obsolete distribution files eligible for cleanup.
2. **Preserve local customizations:** You do not need to keep a separate prior archive or download two ZIPs by default (an optional prior baseline may be used when already available and helpful). When a managed file was edited locally or its status is unclear, the updater stops the transaction and lists conflicts. The version merge preserves local workspace settings and a separate candidate choice.
3. **Never half-install:** If essential Core files are missing or the archive fails integrity checks, stop and use Path C (clean sibling installation) instead.
4. **Clean update requested:** Apply immediately without `--check-only`. Retirements require separate approval and a pinned ZIP with `--allow-retire`.
5. **If an upgrade is interrupted:** Keep both the original backup and any partially updated directory. If a swap journal is pending, use the verified new launcher with `integrity upgrade-recover --workspace "<existing_folder>" --patch-id "<id>" --json`. Otherwise inspect state read-only with `python -B nwu.py diagnose --json`, and restore cleanly from backup (or switch to a fresh sibling folder via Path C) before resuming novel work. Do not use `W6` for Core maintenance.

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
4. Use upgrade --latest with verified release metadata and SHA-256. For an explicit upgrade, preflight and apply in one turn if clean (no active write, pending WAL, local conflict or removal). A preview request stays read-only. Stop on ambiguity, preserve backups and book data. Use post_check from the installed launcher. If absent after apply or NOOP, run diagnose --json once at the target and verify its version. Report warnings or incomplete checks separately from the Core result. Always verify hydrate on Cloud. No developer suites or book inspection.
Hybrid uses the PC as authority, then waits for sync. In an established four-file Cloud workspace, replace only the launcher, workspace marker, Core cache and system manifest (last). Never reduce a full installation to four files. In a full Cloud installation, batch managed changes with the same ID, archive and rollback safeguards as normal saves. Keep old IDs until verified. Do not upload a sandbox workspace.
At final IDs verify every changed file's unique name, parent, size and raw non-Docs type. Compare all available SHA-256 or MD5 metadata to local bytes in batches. If some checksums are present, read back individual missing checksums. If the host exposes none at all, avoid bulk downloads over 20 files. Always read back SHA-256 for all four critical files and every suspect file. Any mismatch stops completion. Hydrate the downloaded cache into an empty folder against the independent live manifest and require MATCH. Report reduced coverage when checksums are unavailable.
Compare saved_skill_sha256 to the previous template. If changed, update this account's saved Skill automatically when supported, preserving A/B and user choices. Verify by reading it back. Otherwise supply the exact replacement if needed. Leave an unchanged Skill alone.

---

## References
- Human Quick-Start (Tiếng Việt): [START_HERE.md](START_HERE.md)
- Overview: [README.md](README.md)
- Agent Contract: [AGENTS.md](AGENTS.md)
- Gemini Tasks Guide & Saved Skill Templates: [docs/GEMINI_TASK_USER_SKILL.md](docs/GEMINI_TASK_USER_SKILL.md)
- CLI Reference: [workflow/helpers/CLI_INTERFACE.md](workflow/helpers/CLI_INTERFACE.md)
