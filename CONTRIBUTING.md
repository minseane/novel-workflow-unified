# Contributing to Novel Workflow Unified (`NWU`)

Contributions to genre presets (`presets/genres/`), language/punctuation radar rules, export improvements, documentation, bug fixes, and cross-OS regression tests are warmly welcome under **`AGPL-3.0-only`**.

## Mandatory Pull Request Gates

Every pull request must pass `.github/workflows/ci.yml` on **Ubuntu and Windows** with Python 3.11 and 3.15 and on **macOS** with Python 3.15:

1. **Zero Private Data & Zero Core Leakage:**
   - Never commit private novel folders (`novels/<novel_id>/` — only `novels/_template/` is tracked) or personal config (`user_config/`).
   - Keep Shared Core (`AGENTS.md`, `.agents/`, `capabilities/`, `workflow/`, `presets/`, `novels/_template/`) 100% novel-agnostic and model/host-neutral.
2. **Zero Third-Party Runtime Dependencies (`Python 3.11–3.15` Stdlib Only):**
   - Keep `pyproject.toml#dependencies = []` and avoid APIs deprecated in Python `3.12+` (CI runs with `-W error::DeprecationWarning`).
3. **Core Manifest & Schema Parity:**
   - If you update any tracked Core file listed in `shared/system_patches/SYSTEM_VERSIONS.json`, keep `SYSTEM_VERSIONS.json`, `workflow/schemas/SCHEMA_CONSUMER_MATRIX.md`, and `workflow/helpers/CLI_INTERFACE.md` synchronized.
4. **Full Verification Suite (`0` Warnings):**
   ```bash
   python -B -W error::DeprecationWarning -m unittest discover -s workflow/tests -v
   ```

## License & Output Ownership

By contributing to NWU, you agree that your contributions will be licensed under **`AGPL-3.0-only`** (`LICENSE`). See [`NOTICE`](NOTICE) for the FSF-aligned Output Ownership statement.
