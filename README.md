<div align="center">

# Novel Workflow Unified (`NWU`)

**Translate long-running Chinese-to-Vietnamese (`zh → vi`) webnovels (`100` to `5,000+` chapters) with AI — keeping character names, pair-wise pronouns, literary tone, and published chapters 100% consistent.**

*Dịch truyện dài kỳ Trung → Việt cùng AI — giữ trọn tên nhân vật, xưng hô theo từng cặp, văn phong theo thể loại và khóa an toàn các chương đã đăng. Thuần Python `3.11–3.15` (`0` thư viện ngoài), không khóa nhà cung cấp AI.*

[![CI](https://img.shields.io/github/actions/workflow/status/minseane/novel-workflow-unified/ci.yml?style=flat-square&label=CI)](https://github.com/minseane/novel-workflow-unified/actions/workflows/ci.yml)
![Python 3.11–3.15](https://img.shields.io/badge/Python-3.11%E2%80%933.15%20stdlib-3776AB?style=flat-square&logo=python&logoColor=white)
![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero-2EA44F?style=flat-square)
![OS: Windows · macOS · Linux](https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-555555?style=flat-square)
![License: AGPL-3.0-only](https://img.shields.io/badge/License-AGPL--3.0--only-blue?style=flat-square)

[Why NWU?](#-why-nwu) · [How It Works](#-how-it-works-3-simple-sessions) · [Key Features](#-key-features) · [Quick Start](#-quick-start-60-seconds) · [FAQ](#-faq) · [Hướng Dẫn Tiếng Việt](START_HERE.md) · [Upgrade](UPGRADE.md)

</div>

<p align="center">
  <img alt="NWU 3-Session Architecture and Self-Evolving Quality Assurance Workflow for Chinese-to-Vietnamese Novel Translation" src="assets/nwu-workflow-hero.svg" width="100%" />
</p>

> **Người dùng tiếng Việt:** Đọc ngay **[START_HERE.md — Hướng Dẫn Sử Dụng Tiếng Việt Chi Tiết](START_HERE.md)** để xem bảng tra cứu tính năng và câu lệnh chat copy-paste trong 2 phút. *(Đang nâng cấp từ bản cũ? Xem **[UPGRADE.md](UPGRADE.md)** · Lịch sử phiên bản: **[CHANGELOG.md](CHANGELOG.md)**.)*

---

## 💡 Why NWU?

Translating a 1,000-chapter Chinese webnovel into natural Vietnamese is far harder than running text through an AI translator once. Without guardrails, every long series runs into the same headaches:

- **Pronouns break Vietnamese voice:** One chapter has two friends call each other *huynh – đệ* or *cậu – tớ*, and three chapters later the AI silently flips them to *anh – tôi* or *ngươi – ta*.
- **Names and lore drift across arcs:** Sects, skills, titles, and honorifics slowly mutate after chapter 100.
- **Raw Chinese files are messy:** Legacy `GB18030` encodings, `.epub` / `.docx` wrappers, glued chapter titles, or empty placeholder chapters silently drop text.
- **AI edits break published chapters:** Fixing a typo in Chapter 250 accidentally touches Chapter 240 that readers already saw on your site.
- **The same translation mistakes repeat forever:** You correct a recurring mistranslation in Batch 1, and it comes right back in Batch 2.

**Novel Workflow Unified (`NWU`)** is a specialized, standalone **Chinese-to-Vietnamese (`zh → vi`) translation quality-engineering workflow** built purely on **Python `3.11–3.15` standard library (`0` external packages)** for **Antigravity IDE** (or any AI coding editor that reads `AGENTS.md`). You chat naturally in Vietnamese or English; NWU's Python safety layer quietly protects your glossary, files, and published chapters.

| Everyday Chinese → Vietnamese Translation Pain | How NWU Solves It |
| :--- | :--- |
| Character names, titles, and pronouns drift after 100+ chapters | Locks canonical terms, aliases, gender, and **pair-wise pronoun rules** (who speaks to whom) for each novel separately. |
| Messy `.txt`, `.epub`, or `.docx` source files garble text or miss chapters | Lossless conversion (`GB18030 → UTF-8` with zero garbled characters), preserves scene breaks (`***`), and flags title-only or missing-body chapters before translation. |
| AI "fixes" alter chapters you already published | Locks every published chapter using a cryptographic **SHA-256 fingerprint**, uses crash-safe **Write-Ahead Logging** (incomplete writes recover cleanly after crashes), and supports rollback. |
| Same translation errors come back batch after batch | **Self-evolving learning loop** captures verified root causes into per-novel style & lore rules — and automatically trims old clutter without losing safety locks. |
| AI rate limits or context resets lose progress mid-review | **Resume-First Recovery** checks active sessions, transcripts, and verified review records before re-running anything — never duplicating finished review passes. |
| Personal rules or private novels get wiped when updating | Private novels stay in git-ignored `novels/` and your personal rules/preferences stay in git-ignored `user_config/`, so `git pull` upgrades cleanly with zero conflicts. |

---

## 🔄 How It Works (3 Simple Sessions)

NWU splits long-novel translation into clean, stress-free stages — and stores all progress safely on disk so you can pause or switch chat sessions anytime:

| Stage | Plain-Language Goal | What You Get |
| :--- | :--- | :--- |
| **Session 1 — Source & Glossary** (`/new`, `W1 + W2`) | Inspect your full raw book (`.txt`, `.md`, `.epub`, `.docx`), clean chapter boundaries, scan for new characters/terms, and confirm choices with you. | Clean source text (`SOURCE_CLEAN.txt`), locked glossary (`BATCH_GLOSSARY.json`), and style guide (`STYLE.yaml`) — delivered as 3 ready-to-use files (optional `.zip`). |
| **External Batch Translation** (`TBL` — *TranslateBooksWithLLMs*) | Run bulk translation cheaply in your external **TranslateBooksWithLLMs** app using your own API key and model (*operator tip: `~2,000` tokens/chunk with external post-refine off preserves fine detail*). | Raw Vietnamese draft chapters ready for systematic quality review. |
| **Session 2 — 4-Layer Quality Review** (`W4`) | Automated radar catches leftover Chinese characters, inconsistent terms, and broken punctuation; AI reviewers check meaning, natural Vietnamese flow, and pair-wise pronouns; an independent reviewer verifies critical fixes. | Polished reader text + clear before/after change summary + automated pre-export safety gate. |
| **Session 3 — Polish, Export & Learn** (`W5 + W6`) | Apply your final reading feedback, lock published chapters, export **TXT (Hako or Plain), Markdown, or dark-mode-friendly EPUB 3**, and save lasting lessons for future batches. *(Want faster publishing? Enable fast-publish mode to export right after Session 2!)* | Publication-ready files + cryptographic export receipt + smarter rules for your next batch. |

---

## ✨ Key Features

- **🎭 Hybrid Genre Presets (`presets/genres/`):** Combine `1` primary genre plus up to `2` secondary genre mixins (e.g., *Xianxia + Mystery*) once during `/new` — while always letting the real text of your novel override generic templates.
- **🎚️ Adaptive Explanations (`/level`):** Set your preferred explanation depth (`beginner`, `standard`, or `veteran`) and Chinese-reading familiarity in git-ignored `user_config/USER_PREFERENCES.json` — beginners get clear Vietnamese explanations of tricky Chinese idioms, while veterans get concise side-by-side tables.
- **📦 Flexible Exports & 3-Level Maintenance:** Export loose files or optional `.zip` archives in **TXT, Markdown, or EPUB 3** (with clean CSS, `<hr>` scene breaks, and table of contents), plus quick micro-fixes, batch patches, or frozen archive snapshots for major arc revisions.
- **🔒 Offline-First Privacy:** Your manuscripts stay **100% offline on your computer** by default. Optional long-book research via `NotebookLM CLI` stays locked behind an explicit per-novel upload approval gate.
- **🌱 Self-Evolving & Community-Ready:** Built to grow from real translation experience — contributions of new genre presets, punctuation radar checks, and export improvements are warmly welcome (see [CONTRIBUTING.md](CONTRIBUTING.md)).

---

## ⚡ Quick Start (60 Seconds)

**Requirement:** Python `3.11–3.15` (standard library only — **zero third-party packages to install**).

```bash
git clone https://github.com/minseane/novel-workflow-unified.git
cd novel-workflow-unified
python -B -m unittest workflow.tests.test_authority_schemas workflow.tests.test_e2e_integration.TestProductRootIDEDiscoveryAndParity -v
```

Open this folder in **Antigravity IDE** (or any AI coding editor reading `AGENTS.md`) and type:

```text
/new
```

Or in natural Vietnamese: *"Khởi tạo truyện mới `<tên truyện>` từ `<đường dẫn file raw>`"*. Your assistant guides you step by step with clear recommended defaults at every checkpoint.

---

## ❓ FAQ

- **What is the difference between `NWU` and `UNTW`?**
  **NWU** is a focused, battle-tested **Chinese → Vietnamese (`zh → vi`)** workflow tailored for operators pairing an AI coding IDE with **TranslateBooksWithLLMs (`TBL`)**. If you translate other language pairs (`ja/ko/en → en/vi/zh`), use other external translators (`AiNiee`, `LinguaGacha`, `GalTransl`), or want built-in direct AI translation across 5 editors, check out **[Universal Novel Translation Workflow (UNTW)](https://github.com/minseane/universal-novel-translation-workflow)**.
- **Which AI model do I have to use?**
  None is locked in. You pick whichever model and reasoning level you prefer directly in your IDE settings.
- **Will updating NWU overwrite my novels or custom rules?**
  Never. Private novels live in git-ignored `novels/<your_novel>/` and personal overrides live in git-ignored `user_config/`. See [UPGRADE.md](UPGRADE.md) for safe `git pull` and `.zip` upgrade steps.
- **Does the `AGPL-3.0-only` software license apply to my translated novel?**
  Not solely because NWU processed it — see [License & Output Ownership](#-license--output-ownership) below (underlying source works remain governed by their own terms, and any output containing substantial portions of NWU program code or other licensed materials remains governed by the applicable terms).

---

<details>
<summary><strong>🛠️ For Developers & Power Users (5 Python Safety Helpers, Output Layout & Full Test Suite)</strong></summary>

You never need to run these manually during normal work — your AI assistant invokes them automatically:

- **`workflow/helpers/batch.py`** — Safe novel setup (`init-novel`), encoding/chapter probing (`probe-source`), `.epub`/`.docx`/`.md` conversion (`convert-source`), lossless verification (`check-source`), batch locking, resume reconciliation, and published-chapter locking (`mark-posted`).
- **`workflow/helpers/integrity.py`** — Glossary delivery verification (`verify-w2-delivery`), raw translation intake (`intake-raw0`), pre-export quality gate (`check-a51`), and isolated Core patch staging/recovery.
- **`workflow/helpers/guarded_patch.py`** — Cross-OS file locks, Write-Ahead Logging (`WAL`) crash recovery, atomic writes with SHA-256 readback, rollback, and safe history compaction (`compact-history`).
- **`workflow/helpers/export.py`** — Multi-format publishing (`w5-export`: TXT, Markdown, EPUB 3, optional `--out-zip`), frozen archive snapshots (`freeze-exports`), and published-chapter byte verification.
- **`workflow/helpers/radar.py`** — Deterministic anomaly scanner (leftover Chinese characters, inconsistent terms, punctuation/placeholder traps) and contextual family sweeper.

**Sample Export Folder:**
```text
novels/<novel_id>/batches/<batch_id>/exports/<export_id>/
├── <novel_id>_<batch_id>_FULL_Reader.txt          # Canonical full reader (published-byte verified)
├── <novel_id>_<batch_id>_Hako_<range>.txt         # Publish release (.txt, .md, or .epub)
├── <novel_id>_<batch_id>_FULL_Reader.md           # Optional companion (.md or .epub)
└── <novel_id>_<batch_id>_export_receipt.json      # Cryptographic SHA-256 export receipt
```

**Full Verification Commands (`Python 3.11–3.15`, `0` warnings):**
```bash
python -B tools/export_public_nwu.py --verify-only --dest .
python -B -W error::DeprecationWarning -m unittest discover -s workflow/tests -v
```

**Technical Documentation:** [AGENTS.md](AGENTS.md) · [workflow/helpers/CLI_INTERFACE.md](workflow/helpers/CLI_INTERFACE.md) · [workflow/schemas/SCHEMA_CONSUMER_MATRIX.md](workflow/schemas/SCHEMA_CONSUMER_MATRIX.md) · [CONTRIBUTING.md](CONTRIBUTING.md)

</details>

---

## 📄 License & Output Ownership

- **Software License:** GNU Affero General Public License v3.0 only (**`AGPL-3.0-only`**) — see [LICENSE](LICENSE), [NOTICE](NOTICE), [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md), and [CONTRIBUTING.md](CONTRIBUTING.md).
- **Output Ownership:** NWU claims no copyright or copyleft over user source texts, glossaries, style guides, or translated outputs solely because they were generated or processed with NWU. All rights and obligations in the underlying source works, third-party materials, and any output containing substantial portions of NWU program code remain governed by their respective terms.
