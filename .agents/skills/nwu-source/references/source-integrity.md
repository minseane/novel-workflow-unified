# Source Integrity Reference (`nwu-source`)

Detailed protocols, verification checklists, and edge-case rules for NWU Stage W1 (`JOB1_SOURCE`).

## 1. Edition Pinning & Bridge Guard Protocol
1. **Immutable Source Tree:**
   - `novels/<novel_id>/SOURCE/ORIGINAL/` — raw acquired baseline; strictly read-only.
   - `novels/<novel_id>/SOURCE/WITNESSES/` — secondary or late-arriving witnesses; strictly read-only.
   - `novels/<novel_id>/SOURCE/CORRECTED/` — documented, lossless derivatives reconciled from verified witnesses.
   - `novels/<novel_id>/batches/<batch_id>/SOURCE_CLEAN.txt` — immutable batch slice frozen before W2 packaging.
2. **Bridge Guard States (`NOVEL_PROFILE.json` -> `source_authority_state`):**
   - `PINNED_PRIMARY`: `primary_edition_id` points to a verified entry in `editions[]` with `status == "PRIMARY"`. `integrity.py bridge-guard` exits `0`.
   - `UNRESOLVED`: Missing provenance, conflicting chapter numbering across witnesses, or unverified primary edition. `integrity.py bridge-guard` exits `3` (`GATE_BLOCKED`) until either:
     - Edition authority is pinned and committed via Tier-2 `NOVEL_PROFILE.json` delta, or
     - Owner explicitly authorizes proceeding via `--allow-unresolved-source --reason "<reason>"` (or pins primary source via `init-novel --pin-primary-source --primary-source-file <path>`).
3. **Multi-Edition Batch ID Rule:**
   - Single edition: canonical `batch_id` is `C<start>_<end>` (e.g., `C201_400`).
   - Multiple active editions in `NOVEL_PROFILE.json`: `batch.py start` namespaces canonical `batch_id` as `<edition_id>__C<start>_<end>` so two editions cannot collide in `ACTIVE_BATCHES.json` or `batches/`.

## 2. Lossless Encoding (`GB18030 -> UTF-8`) & Profile Format Checks
1. **Why `GB18030` over `GBK`/`GB2312`:** `GB18030` is a strict superset covering extended CJK ideographs and punctuation used in Chinese web fiction. Always decode legacy Chinese sources as `gb18030` (never `gbk` or `errors="ignore"` / `errors="replace"`).
2. **Zero-`\ufffd` Verification:**
   - `batch.py check-source --source-encoding <enc>` decodes strictly and scans output for `\ufffd` (U+FFFD).
   - If exit `6` occurs: inspect raw bytes around failing offset, test `utf-8-sig` vs `gb18030` vs `big5hkscs`, and verify against `SOURCE/WITNESSES/` if source bytes are genuinely corrupted. Never drop unmapped bytes silently.
3. **Profile Format Contract (`NOVEL_PROFILE.json`):**
   - `source_eol`: `LF` (default) or `CRLF` — enforced uniformly across `SOURCE_CLEAN.txt`.
   - `trailing_eol`: `true` ensures clean POSIX line termination and stable SHA-256 hashing.
   - `blank_line_policy`: e.g., `single_blank_between_paragraphs` — normalized cleanly without merging distinct paragraphs or altering dialogue punctuation.

## 3. `false_heading_guards[]` — Zero Body-Byte Loss Rule
False headings happen when in-body text matches `chapter_heading_regex` (for example, a character reading a scroll titled `"第3章 秘录"` or an in-world chronicle line inside a paragraph).

| Requirement | Pass Criterion | Failure Mode (Forbidden) |
|---|---|---|
| Guard matching | Pattern matches the false-positive line and suppresses chapter boundary split. | Removing or rewriting the line so it no longer matches the regex. |
| Byte preservation | Every UTF-8 byte of the guarded in-body line remains identical in `SOURCE_CLEAN.txt`. | Inserting fake prefixes/symbols into canonical Chinese source text. |
| Scope isolation | Guard stored strictly in `novels/<novel_id>/NOVEL_PROFILE.json` (`false_heading_guards[]`). | Hardcoding a novel's false heading rule inside `workflow/helpers/batch.py`. |
| Regression proof | Re-running `batch.py check-source` reports expected chapter count AND diff confirms 0 deleted body characters. | Assuming chapter count alone proves no text was dropped. |

**Checklist when adding a guard:**
1. Capture exact raw line + 2 surrounding lines from `SOURCE/ORIGINAL/`.
2. Add minimal anchored regex or exact-line guard to `NOVEL_PROFILE.json` via Tier-2 delta (`staging/novel_deltas.jsonl`).
3. Re-run `batch.py check-source --build-map` and verify `physical_index`, `logical_index`, and `canonical_chapter` stay contiguous with zero byte loss.

## 4. `TITLE_ONLY` vs `BODY_MISSING` Classification Matrix

| Signal | Classification | Required Action to Pass Gate W1->W2 |
|---|---|---|
| Volume divider, author leave-of-absence notice, or intentional stub verified identical in >= 2 witnesses (or confirmed by CEO). | `TITLE_ONLY` | Record `status=TITLE_ONLY` and evidence in `CHAPTER_MAP.csv` `notes`; present at W1 CEO Gate. |
| Heading exists but body is empty, truncated mid-sentence, or replaced by anti-scrape placeholder (`VIP`, `防盗`, garbled filler) compared to witness/typical chapter length. | `BODY_MISSING` | **BLOCKED (exit `3`)** until restored from verified witness into `SOURCE/CORRECTED/` -> `SOURCE_CLEAN.txt` (matching pinned edition) OR excluded via `--exclude-chapters "<expr>" --reason "<reason>"`. |
| Chapter body length below heuristic threshold (e.g., < 300 CJK chars) without witness confirmation. | `UNCLASSIFIED` | **BLOCKED (exit `3`)** until manually inspected and classified as `OK`, `TITLE_ONLY`, or `BODY_MISSING`. |

## 5. Late-Witness Proof Rebinding Protocol
Follow this exact sequence whenever a higher-quality or more complete source witness arrives after initial onboarding:
1. **Stage untouched witness:** Copy raw file into `novels/<novel_id>/SOURCE/WITNESSES/<witness_id>/` and compute SHA-256 (`integrity.py sha256`).
2. **Prove alignment & diff:** Compare chapter titles, numbering (`physical_index` vs `logical_index` vs `publish_index`), and body deltas against the current primary edition across boundary chapters (start, middle, end of the range).
3. **Protect past `POSTED` and in-flight batches:**
   - Never mutate `SOURCE_CLEAN.txt` of an active batch that already has a bound `RAW0.txt`.
   - Never invalidate `chapter_byte_sha256` of `POSTED` chapters in `CHAPTER_MAP.csv` without an explicit CEO decision.
4. **CEO Gate (`grilling`):** Present witness diff summary, affected chapter range, and options (Option A: pin new witness as new `edition_id` for upcoming batches; Option B: patch specific `BODY_MISSING` chapters in `SOURCE/CORRECTED/` while preserving current `edition_id`; Option C: keep existing primary edition).
5. **Commit proof receipt:** Record witness SHA-256, alignment proof, and updated `editions[]` / `source_authority_state` via Tier-2 delta (`guarded_patch.py commit-deltas`), then re-run `integrity.py bridge-guard` and `batch.py check-source`.

## 6. W1 Exit & Verification Checklist
- [ ] `integrity.py bridge-guard` exits `0`.
- [ ] `batch.py start` exits `0` with no range/path conflict in `ACTIVE_BATCHES.json`.
- [ ] `batch.py check-source --build-map` exits `0` (`0 \ufffd`, 0 unclassified chapters, 0 unresolved `BODY_MISSING`).
- [ ] All `false_heading_guards[]` verified with 0 lost body bytes.
- [ ] `SOURCE_CLEAN.txt` SHA-256 recorded via `integrity.py sha256`.
- [ ] W1 CEO Gate completed via `grilling` with recorded dispositions for every open item.
