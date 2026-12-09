---
name: nwu-terminology
description: "Executes NWU Stage W2 (JOB2_TERMINOLOGY) zero-omission term mining across MASTER_GLOSSARY, latest approved Reader, full SOURCE_CLEAN, and batch.py pending-terms; applies 3-Branch Polysemy Routing and 4-field W4_WATCHLIST authoring; separates contextual taxonomies; enforces longest-match compound protection; authors single-key STYLE.yaml (translation: |-) with concrete error examples and zero metadata bloat; prepares lineage fields (lineage_proven, master_sha256); and runs the mandatory W2 CEO Gate via grilling. Does NOT clean raw Chinese source or build CHAPTER_MAP (use nwu-source), does NOT execute 3-file folder/ZIP verification (verify-w2-delivery / verify-w2-zip) or atomic Tier-2 commits (delegate to nwu-file-integrity), and does NOT perform W4/W5 prose QA (use nwu-reader-qa)."
---

# NWU Terminology & Style (`W2` / `JOB2_TERMINOLOGY`)

Lock consistent Chinese-to-Vietnamese terminology and clean translator style guidance with **zero omissions** before external translation begins.

## Non-Overlap & Authority Boundaries
- **Owns (`JOB2_TERMINOLOGY`):** `MASTER_GLOSSARY.json`, `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, and immutable batch projections (`BATCH_GLOSSARY.json`, `STYLE.yaml`, `w4_watchlist[]`).
- **Delegates to siblings:**
  - Raw Chinese source cleaning & `CHAPTER_MAP.csv` -> `nwu-source`
  - Tier-2 `commit-deltas`, unwrapped 3-file folder (`verify-w2-delivery`; optional `--out-zip` / `verify-w2-zip`) -> `nwu-file-integrity`
  - W4/W5 prose QA & contextual sweeps -> `nwu-reader-qa`
- **Companion global skills:** `glossary-forge`, `zh-vi-novel-translation`, `grilling` *(mandatory at W2 Gate)*, `verification-before-completion`.
- **Optional web research:** Use `search_web` or `v8-playwright` to verify idioms, allusions, or foreign names using minimal disambiguating query terms + short generic context keywords (never paste raw private manuscript paragraphs into public search engines).

## Standard W2 Workflow

### 1. Zero-Omission Mining (4 Inputs + Cold-Start Branch)
Never mine from partial excerpts.
- **Cold-Start New Novel / Batch 1:** When `MASTER_GLOSSARY.json` has `terms: []` and no prior approved `Reader` exists, skip empty Master/previous-Reader scans cleanly and bootstrap terms directly from 100% `SOURCE_CLEAN.txt` + `batch.py pending-terms` (+ contextual web research) + W2 `grilling` gate.
- **Returning Novel (Reconcile All 4):**
1. `novels/<novel_id>/MASTER_GLOSSARY.json` — canonical terms, `ceo_lock`, aliases, and scopes.
2. Latest approved `Reader` file — lived Vietnamese pronouns, titles, and renderings already published.
3. Full batch `batches/<batch_id>/SOURCE_CLEAN.txt` — scan full text or adaptive `batch.py slice-window --mode w2-source [--shared-global] [--provisional <reduced.json>]` slices (`SOURCE_CLEAN` window + compact `MASTER_GLOSSARY_slice.json` + optional source-filtered `PROVISIONAL_WAVE_TERMS_slice.json` from Wave 1 `batch.py reduce-staging --stage w2` + previous `Reader` excerpt + `slice_manifest.json` SHA-256) to catch single-occurrence proper nouns and compound variants without duplicating costly web/canon lookups across parallel windows (use `"needs_research": true` for grouped resolution; keep `Coverage` != `Provisional` != `CEO Lock`).
4. Deterministic recurring CJK pre-scan:
   ```powershell
   python workflow/helpers/batch.py pending-terms --novel <id> --batch <batch_id> --source-clean <path> --out <staging/pending_terms.json> --json
   ```
- **Zero-stall rule & Hybrid Genre Mixins (`W2` Empirical Gate):** Never park recurring terms in endless `HOLD`. Resolve from context/evidence or present concrete options at the W2 `grilling` gate. When `NOVEL_PROFILE.json` sets optional `primary_genre` + `<= 2 secondary_mixins`, use mixins only as domain term/trap lenses and project a mixin rule/term into `BATCH_GLOSSARY.json` / `STYLE.yaml` ONLY when actually attested in `SOURCE_CLEAN.txt` (respect the Semantic Dependency Barrier: parallel `w2-glossary-miner` windows reconcile shared pronouns/polysemy in Main before locking `STYLE.yaml`).

### 2. Taxonomy Separation, Longest-Match & 3-Branch Polysemy Routing
1. **Contextual Taxonomy Separation:** Strictly separate semantic `category` (`<domain>.<type>`: `entity.*`, `lore.*`, `mechanic.*`, `object.*`, `media.*`, `language.*`, `ui.*`) from workflow merge `scope` (`global`, `arc`, `chapter`, `contextual`) in `MASTER_GLOSSARY.json` so terms merge deterministically by `(normalized_source, scope)` without conflating semantic taxonomy with lifecycle/scope.
2. **Longest-Match Compound Protection:** Explicitly register multi-character compounds alongside shorter stems (e.g., `青云剑宗` alongside `青云` and `剑宗`) so shorter substrings never fracture compound titles or artifact names. Verify zero global alias collisions.
3. **3-Branch Polysemy Routing:**
   - **Branch A (Unambiguous Proper/Domain Term):** Include in `MASTER_GLOSSARY.json` and `BATCH_GLOSSARY.json`. No watchlist entry needed.
   - **Branch B (Dominant Term with Rare Ordinary Sense):** Include in `BATCH_GLOSSARY.json` AND emit a **4-field `W4_WATCHLIST`** entry (`branch: "B"`) so W4 checks ordinary-sense over-application.
   - **Branch C (High-Collision Ordinary Word with Occasional Proper Sense):** **Omit** from `BATCH_GLOSSARY.json`, add contextual guidance in `STYLE.yaml`, AND emit a **4-field `W4_WATCHLIST`** entry (`branch: "C"`) so W4 catches missed proper-noun hits.
4. **Strict 4-Field `W4_WATCHLIST` Schema:** Every entry MUST provide exactly `term_cn`, `branch` (`"B"` or `"C"`), `expected_target`, and `ordinary_senses_note`.
5. **Zero-Hit & Gate `G5b` TBL v1.9.2 Projection Rules:**
   - Keep zero-hit terms preserved inside `MASTER_GLOSSARY.json` (never delete historical lore); omit zero-hit terms from `BATCH_GLOSSARY.json` to keep translator glossary noise-free.
   - Project `MASTER_GLOSSARY.category` (`<domain>.<type>`) into flat TBL semantic categories (`character`, `location`, `organization`, `item`, `skill`, `title`, `creature`, `event`, `term`, `other`), join same-identity active variants via native `SourceA|SourceB` pipe syntax (non-empty unique segments), and emit optional lowercase `gender` (`male|female|neutral` only; omit when `unknown`/`not_applicable`; never emit capitalized `Gender`).
   - Preserve every `ceo_lock` term's locked Vietnamese `target` value without leaking any `ceo_lock` metadata key into `BATCH_GLOSSARY.json`.

### 3. Single-Key `STYLE.yaml` Authoring
- `STYLE.yaml` MUST contain **exactly 1 top-level key**: `translation: |-` (**0 level-2 YAML keys**).
- Include concise tone/voice rules, pronoun/honorific conventions, Branch C disambiguation cues, and **concrete error examples** (`CN -> Avoid -> Use`).
- **Zero metadata bloat:** Never insert SHA hashes, issue IDs, changelogs, version headers, or NWU stage notes into `STYLE.yaml` or `BATCH_GLOSSARY.json` (`verify-w2-delivery` / `verify-w2-zip` fails with exit `3`).
- Never stuff rules that the external translator consistently ignores into `STYLE.yaml`; hand those to W1/W4 deterministic radar instead.

### 4. Lineage Fields, Mandatory W2 CEO Gate (`grilling`) & Exit Checklist
1. Stage all `MASTER_GLOSSARY.json`, `CANON_STYLE.md`, and `DOMAIN_ERRORS_AND_LORE.md` changes in `staging/novel_deltas.jsonl` for `nwu-file-integrity` (`guarded_patch.py commit-deltas`), and append any W2 operator feedback observations to `staging/WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"`).
2. Before final delivery verification, invoke **`grilling`** (mirroring the operator's active chat language) covering:
   - Ambiguous proper nouns, pronoun/title changes, and any `ceo_lock` edits.
   - Every Branch B / Branch C routing decision and `W4_WATCHLIST` entry.
   - Substantive `CANON_STYLE.md` / `STYLE.yaml` additions.
3. Populate delivery receipt lineage fields: `lineage_proven: true` and `master_sha256` matching live committed `MASTER_GLOSSARY.json`.
4. **W2 Exit Gate:** Hand the 3 root delivery files (`SOURCE_CLEAN.txt`, `BATCH_GLOSSARY.json`, `STYLE.yaml`), `--out-dir` (`deliveries/<delivery_id>/`), `--delivery-receipt`, and `--w2-decisions` (approved Branch A/B/C set) to `nwu-file-integrity` to pass `integrity.py verify-w2-delivery` (passing `--out-zip` ONLY if a ZIP archive is also requested; `verify-w2-zip` checks a pre-built ZIP only) with exit `0`, and present dual clickable `file://` IDE links + plain folder path.

## Detailed Reference
For worked generic polysemy routing tables, taxonomy guidelines, longest-match examples, `STYLE.yaml` formatting rules, and W2 gate checklists, read [entity-resolution.md](./references/entity-resolution.md).
