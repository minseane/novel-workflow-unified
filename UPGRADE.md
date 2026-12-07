# Upgrade Guide — Novel Workflow Unified (NWU)

This guide explains how to upgrade **Novel Workflow Unified (`NWU`)** cleanly with **zero loss of your private novels or personal configuration**.

> **Why upgrades are safe:** Private novel workspaces live in git-ignored `novels/<novel_id>/` (only `novels/_template/` is tracked) and personal settings/overlays live in git-ignored `user_config/` (`USER_PREFERENCES.json`, `LOCAL_RULES.md`, `registered_novels.json`, `REJECTED_CORE_PROPOSALS.jsonl`).

## Before You Upgrade
1. Confirm no batch helper command is mid-execution, check `novels/<novel_id>/ACTIVE_BATCHES.json` has no active `in_progress` batch if the release updates `workflow/helpers/*.py` or `workflow/schemas/*.json`, and verify `shared/system_patches/pending/` has no unapplied Tier-3 patches.
2. Ensure Python **`3.11–3.15`** is available on `PATH` (standard library only, `0` external packages required).

---

## Path A — `git clone` Users (Recommended)

1. From your NWU repository folder, verify `git ls-files -- novels/ user_config/` lists **only** `novels/_template/**` and zero files under `user_config/` (plus `git status` shows no unintended tracked personal files), switch to `main`, and only after `git checkout main` succeeds run fast-forward pull:
   ```powershell
   git ls-files -- novels/ user_config/
   git checkout main
   if ($LASTEXITCODE -eq 0) { git pull --ff-only }
   ```
   *(Untracked `novels/<novel_id>/` and `user_config/` files stay protected by `.gitignore` while Git updates tracked Core files.)*
2. Run the verification test suite:
   ```powershell
   $env:PYTHONDONTWRITEBYTECODE='1'
   python -B -m unittest discover -s workflow/tests -v
   ```
3. Confirm all tests exit `0` (`OK`) before resuming work.

---

## Path B — `.zip` Archive Users (No Git)

1. **Extract the new `.zip` into a NEW sibling folder** (for example `Novel_Workflow_Unified_new` alongside your existing folder). **Do NOT extract on top of your existing folder** — overwriting in place can leave stale deleted Core files behind.
2. Copy ONLY your personal data from the old folder into the new folder:
   - **`novels/<novel_id>/`** — copy each of your novel folders under `novels/` (**do NOT copy `novels/_template/`** so you keep the upgraded template from the new release).
   - **`user_config/`** — copy the entire folder (`USER_PREFERENCES.json`, `LOCAL_RULES.md`, `registered_novels.json`, and `REJECTED_CORE_PROPOSALS.jsonl` if present).
3. Inside the **new** folder, run the verification test suite:
   ```powershell
   $env:PYTHONDONTWRITEBYTECODE='1'
   python -B -m unittest discover -s workflow/tests -v
   ```
4. Before retiring the old folder, verify parity between old and new folders:
   - Confirm every `novels/<novel_id>/` directory (including `NOVEL_PROFILE.json`, `MASTER_GLOSSARY.json`, `CHAPTER_MAP.csv`, `SOURCE/`, and `batches/`) and every file under `user_config/` was copied intact with matching counts/sizes.
   - Check `shared/system_patches/{pending,backups,applied}/` in the old folder for any queued Tier-3 proposals or local audit history you want to preserve (**never overwrite the new folder's `SYSTEM_VERSIONS.json`**).
   - Once all tests pass (`exit 0`) and parity is confirmed, archive (or rename as backup before deleting) the old folder and open the new folder in your IDE.

---

## References
- Human Quick-Start (Tiếng Việt): [START_HERE.md](START_HERE.md)
- Overview & Architecture: [README.md](README.md)
- Agent Contract: [AGENTS.md](AGENTS.md)
