# Entity Resolution & Style Authoring Reference (`nwu-terminology`)

Detailed decision rules, schemas, and generic examples for NWU Stage W2 (`JOB2_TERMINOLOGY`).

## 1. Four-Input Zero-Omission Mining Checklist
Mine systematically across all four sources before finalizing `BATCH_GLOSSARY.json`:

| Input | Purpose | Failure Caught |
|---|---|---|
| `MASTER_GLOSSARY.json` | Canonical memory of prior locked entities, aliases, `scope`, and `ceo_lock`. | Regressing an established character/place name in a new batch. |
| Latest approved `Reader` | Ground truth of how prior chapters rendered recurring pronouns, titles, and informal nicknames. | Glossary drift where `Reader` was fixed in W4/W5 before `MASTER` was synced. |
| Full `SOURCE_CLEAN.txt` | Complete CJK text of current batch (scan full text or adaptive `batch.py slice-window` chunks). | Single-occurrence proper nouns, newly introduced artifacts, chapter titles, and compound names. |
| `batch.py pending-terms` output | Deterministic high-frequency CJK n-gram pre-scan against `MASTER_GLOSSARY.json`. | Recurring unspoken entities or faction names missed during manual skimming. |

**External Evidence Verification:** When researching historical idioms, classical allusions, or technical/domain terms via `search_web` or `v8-playwright`, always inspect the term together with its surrounding Chinese sentence context from `SOURCE_CLEAN.txt` — never translate isolated strings without verifying contextual fit.

## 2. 3-Branch Polysemy Routing & 4-Field `W4_WATCHLIST`

| Branch | Condition | `BATCH_GLOSSARY.json` | `STYLE.yaml` | `W4_WATCHLIST` Entry |
|---|---|---|---|---|
| **Branch A** | Unambiguous proper noun, unique artifact, or fixed domain term (e.g., `青云剑宗` -> `Thanh Vân Kiếm Tông`). | **Include** | Not needed | None |
| **Branch B** | Dominant proper noun/term in this novel, but can occasionally appear in an ordinary literal sense (e.g., `赤霄` = named blade `Xích Tiêu`, rarely literal "crimson sky"). | **Include** | Brief note if helpful | Required (`branch: "B"`) |
| **Branch C** | Common everyday Chinese word that is also a codename, rank, or proper noun in specific scenes (e.g., `银铃` = ordinary "chuông bạc" in most scenes, but character name `Ngân Linh` in dialogue). | **Omit** *(prevents corrupting ordinary prose)* | Include concise contextual rule + example | Required (`branch: "C"`) |

**Strict 4-Field `W4_WATCHLIST` JSON Item Schema:**
```json
{
  "term_cn": "银铃",
  "branch": "C",
  "expected_target": "Ngân Linh",
  "ordinary_senses_note": "Keep literal 'chuông bạc' when referring to an actual silver bell; use 'Ngân Linh' only when addressing or naming the character."
}
```
Every item in `w4_watchlist[]` MUST have all 4 fields (`term_cn`, `branch` in `{"B", "C"}`, `expected_target`, `ordinary_senses_note`) or `integrity.py verify-w2-delivery` / `verify-w2-zip` fails with exit `3`.

## 3. Contextual Taxonomy & Longest-Match Compound Protection
1. **Semantic Category vs. Merge Scope:** In `MASTER_GLOSSARY.json`, strictly separate semantic `category` (`<domain>.<type>`: `entity.*`, `lore.*`, `mechanic.*`, `object.*`, `media.*`, `language.*`, `ui.*`) from merge `scope` (`global`, `arc`, `chapter`, `contextual`). Merge keys in Tier-2 commits use `(normalized_source, scope)` plus a global alias collision check.
2. **Compound Ordering & Isolation:**
   - Suppose a batch contains `玄铁` (`Huyền Thiết`, material) and `玄铁重剑` (`Trọng Kiếm Huyền Thiết`, named weapon).
   - Register **both** entries explicitly with semantic categories (`object.material` / `object.item`) and appropriate `scope` (`global` / `arc` / `chapter` / `contextual`) so longest-match matching selects `玄铁重剑` before `玄铁`.
   - Never rely on partial substring concatenation to produce Vietnamese word order (Chinese modifier-head order frequently inverts in natural Vietnamese).
3. **Zero-Hit & Gate `G5b` TBL v1.9.2 Projection Rules:**
   - If a `MASTER_GLOSSARY.json` entry has `0` occurrences in `SOURCE_CLEAN.txt`, **keep it in `MASTER_GLOSSARY.json`** and **omit it from `BATCH_GLOSSARY.json`**.
   - Project `MASTER_GLOSSARY.category` (`<domain>.<type>`) into flat TBL semantic dropdown values (`character`, `location`, `organization`, `item`, `skill`, `title`, `creature`, `event`, `term`, `other`), combine same-identity active variants with TBL-native `SourceA|SourceB` pipe syntax (non-empty unique segments), and emit optional lowercase `gender` (`male | female | neutral` only; omit when `unknown` or `not_applicable`; never emit capitalized `Gender` or extra keys).
   - Preserve the locked Vietnamese `target` of every `ceo_lock` term when projecting matching hits into `BATCH_GLOSSARY.json` (never emit a `ceo_lock` metadata key inside `BATCH_GLOSSARY.json`).

## 4. Single-Key `STYLE.yaml` Specification
`STYLE.yaml` is consumed directly by the external translation tool. It MUST have **exactly 1 top-level key (`translation: |-`)**, **0 level-2 YAML keys**, and **zero internal metadata**.

**Valid Generic Template:**
```yaml
translation: |-
  Tone & Voice:
  - Keep narration natural, idiomatic Vietnamese; avoid stiff word-for-word Sino-Vietnamese calques in everyday dialogue.
  - Preserve formal Sino-Vietnamese register for classical titles, techniques, and proclamations.

  Pronouns & Address:
  - Junior to elder or master: "đệ tử / vãn bối - sư phụ / tiền bối" in formal sects; "con - chú / bác" in village scenes.
  - Peers on friendly terms: "ta - ngươi" or "tôi - cậu" consistently per novel setting; do not switch mid-scene without emotional shift.

  Polysemy & Disambiguation (Branch C):
  - "银铃": translate as "Ngân Linh" when used as a person's name; translate as "chuông bạc" when describing an ordinary bell.

  Concrete Error Examples:
  - CN: "他眼中闪过一丝寒芒。" -> Avoid: "Trong mắt hắn lóe qua một sợi hàn mang." -> Use: "Ánh mắt hắn thoáng lóe lên tia lạnh lẽo."
  - CN: "青云剑宗长老" -> Avoid: "Trưởng lão tông kiếm mây xanh" -> Use: "Trưởng lão Thanh Vân Kiếm Tông"
```

**Forbidden in `STYLE.yaml` (causes exit `3` in `verify-w2-delivery` / `verify-w2-zip`):**
- Extra top-level keys (e.g., `version:`, `metadata:`, `novel_id:`, `changelog:`).
- Level-2 nested YAML mappings under `translation`.
- SHA-256 hashes, `ISS-` issue IDs, `W1/W2/W4` workflow chatter, or internal audit logs.

## 5. Delivery Receipt & Lineage Contract
Before calling `nwu-file-integrity` (`integrity.py verify-w2-delivery` or `verify-w2-zip`), prepare the delivery receipt JSON with:
- `delivery_id`, `batch_id`, `novel_id`, `edition_id`
- `lineage_proven: true` (proving `BATCH_GLOSSARY.json` was projected directly from the committed `MASTER_GLOSSARY.json`)
- `master_sha256` (64-hex SHA-256 of live committed `novels/<novel_id>/MASTER_GLOSSARY.json`)
- `source_clean_sha`, `batch_glossary_sha`, `style_yaml_sha`
- `w4_watchlist[]` (all Branch B & C entries conforming to the 4-field schema)
- `w2_ceo_gate_status: "APPROVED"` (recorded after mandatory `grilling`)

## 6. W2 Pre-Delivery Verification Checklist
- [ ] All 4 inputs (`MASTER_GLOSSARY.json`, latest approved `Reader`, full `SOURCE_CLEAN.txt`, `pending-terms`) audited with 0 unresolved recurring terms.
- [ ] Every polysemous term routed to Branch A, B, or C; all Branch B/C entries present in 4-field `w4_watchlist[]`.
- [ ] Zero-hit `MASTER` terms kept in `MASTER_GLOSSARY.json` and omitted from `BATCH_GLOSSARY.json`.
- [ ] Longest-match compounds explicitly registered; zero global alias collisions.
- [ ] `STYLE.yaml` has strictly 1 key (`translation: |-`) and zero metadata bloat.
- [ ] W2 CEO Gate completed via `grilling`; Tier-2 deltas committed by `nwu-file-integrity`; `lineage_proven == true` and `master_sha256` verified.
