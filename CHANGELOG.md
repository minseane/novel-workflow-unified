# Changelog — Novel Workflow Unified (`NWU`)

## 2.1.11 (2026-12-31)

- W3 tự nhận `newterms.tsv` cạnh bản dịch đã cấp. Kết quả ghép ưu tiên cảnh báo hiếm và chỉ đường đến danh sách đầy đủ.
- W4 chỉ đúng cảnh cần soát tên, ký hiệu và ngoặc thoại. Gói QA rút mẫu từ lặp nhiều, vẫn giữ tọa độ thật. Xuất bản bỏ dòng trắng thừa sau lời tác giả.
- W6 đối căn cứ theo ID và cảnh. Trên Gemini Tasks, cập nhật Saved Skill để xử lý tác vụ thiếu phản hồi và vùng ghi riêng.

## 2.1.10 (2026-12-30)

- W2 rà cả nhánh A trên bản sắp ghi. Dùng `reduce-staging --stage w2-qa` cho bảng dài hoặc thưa và `web_root_count` để chia việc tra cứu. Tách hoặc loại biến thể mà vẫn giữ đề xuất gốc.
- W3–W4 báo khóa gây hiểu sai trong cảnh. W4 đối quan hệ theo cả hai bản. Nối đúng phần việc bị ngắt và giữ cảnh sau vạch ngang khi xuất. Chỉ cập nhật Core.

## 2.1.9 (2026-12-30)

- Bổ sung nhận diện đời hồ sơ truyện (`PROJECT_FOUNDATION_GEN = 1` và trường tùy chọn `foundation_gen` trên `NOVEL_PROFILE.json` v1/v2, chỉ ghi sau khi hoàn tất `NEW` hoặc làm mới nền `Part 2B`), mở rộng `diagnose` và `pending_upgrades` (`current_foundation_gen`, `foundation_review_novels`, `open_batches`, `master_version`, `foundation_gen`, `lifecycle_status`) với 1 lượt đọc dùng chung không đọc trùng và `_post_check` tính lười.
- Hoàn thiện quy trình nâng cấp project riêng trong `UPGRADE.md`: mở đọc lại `UPGRADE.md` cả khi nâng Core thật lẫn khi người dùng chủ động yêu cầu nâng cấp mà Core trả `NOOP` nhưng còn truyện cần rà; cập nhật chuẩn `Part 2B` (`v2.1.8/v2.1.9` lọc luật trùng Core, đại từ MC ngôi ba, bỏ tự cấm AI đọc cốt truyện, quyền chọn riêng sửa `CAST_RELATIONS.json` kèm cảnh báo `--id` chỉ lọc xem trước, miễn vòng QA nội dung khi `0` sửa nội dung chỉ ghi mốc, ghi tệp nội dung trước rồi ghi `NOVEL_PROFILE.json` sau cùng, nối `2A → 2B`, và hướng dẫn rollback trên bản sao `Part 2C`). Giữ nguyên kiểm độc lập sau `REVIEW` cho di cư `v1` và **trước khi ghi** khi sửa nội dung hồ sơ `v2`.

## 2.1.8 (2026-12-30)

- Dọn file nguồn trước khi tạo dự án. Trên PC, `publish pull` tải truyện của mình qua phiên Hako đã đăng nhập, thay cho tải công khai. Hỗ trợ nối khi gián đoạn, đăng kèm chú thích, sửa đúng lần xuất hiện và xuất EPUB có bìa, tác giả.
- Đồng bộ đề xuất W2, nối bản ghép W3, sửa cảnh báo W4 và gom sửa lặp. Giải mã ID cạnh CAST sang tên/giới tính hiện hành (ưu tiên khớp cảnh), khử lặp `CEO_LOCK`, hiện tên/giới tính/mẩu `remark` và cảnh báo rớt trường khi xem trước `patch relation`, bổ sung kỷ luật xưng hô tiếng Việt cho cẩm nang và các chặng. Chỉ nâng Core. Sau cập nhật, mở đọc lại `UPGRADE.md`. Chỉ di cư khi được giao, sau `REVIEW`. Rà hồ sơ cũ phải kiểm **trước khi ghi**.

## 2.1.7 (2026-12-29)

- W4 có thể ghép lý do sửa vào báo cáo cho người đọc sau QA mù bằng `batch render-report`. Gói soát gom lỗi lặp và giữ đủ vị trí.
- Cả bốn lệnh `patch` mặc định trả JSON gọn, kể cả khi thiếu `--json`. Dùng `--full-output` nếu cần đủ dữ liệu. `verify-w2-delivery` trả `OK_WITH_WARNINGS` khi có nợ mềm, vẫn mã 0.
- Hako nhận trang quản lý chưa có tập khi xác minh được và tự điều chỉnh nhịp tải. Cho xuất lô vào thư mục xuất của truyện. Bỏ vạch phân cảnh thừa ở cuối chương Hako và EPUB.
- Làm rõ cách tra cứu lời ngầm, nối phiên và chia việc soát. Chỉ cập nhật Core.
- Sau khi thay Core thành công, mở đọc lại `UPGRADE.md`. Nếu người dùng chọn nâng cấp truyện, kiểm độc lập sau `REVIEW` khi chuyển dữ liệu v1 có diễn giải, hoặc **trước khi ghi** khi sửa hồ sơ v2.

## 2.1.6 (2026-12-29)

- Bổ sung cách đọc phủ định, hướng tác động, lối nói cổ, chữ giản thể nhiều nghĩa và chữ né lọc. Giữ “vạn” khi tự nhiên.
- Sửa kiểm số đầu trăm/nghìn, số có dấu phân nhóm và quy đổi đơn vị. Giảm báo nhầm ở tỷ lệ và dấu ngắt lời. Bản này chỉ đổi Core.
- Sau khi thay Core thành công, mở đọc lại `UPGRADE.md`. Nếu người dùng chọn nâng cấp truyện, kiểm độc lập sau `REVIEW` khi chuyển dữ liệu v1 có diễn giải, hoặc **trước khi ghi** khi sửa hồ sơ v2.

## 2.1.5 (2026-12-29)

- Tách `UPGRADE.md` thành 2 phần: ghi chú riêng cho đợt nâng cấp mới nhất (`v2.1.2 → v2.1.3–2.1.5`) và hướng dẫn chung lâu dài cho chuyển đổi `v1 → v2` (kiểm độc lập sau `REVIEW` kèm hợp đồng `NO-LOSS` của `--patch-file` trong `CLI_INTERFACE.md`) lẫn rà soát nâng cấp hồ sơ `v2` tạo từ bản cũ (kiểm độc lập **trước khi ghi**, tham khảo `presets/genres/` đi kèm và đối chứng hai cảnh trong chính bộ truyện, giữ nguyên nguồn và bản dịch).
- Sau khi thay Core thành công, mở đọc lại `UPGRADE.md` (`## After the upgrade`, dùng bản mới trong sandbox đã kiểm trên Drive B) để hỏi người dùng đúng 1 lần cho phần chưa quyết định.
- Chưng cất và thống nhất hướng dẫn dịch thuật (`W2`–`W4`, `zh-vi-craft.md`, `RARE_CASE_INDEX.md`, `presets/genres/`): bổ sung cách phân xử lỗi nguồn với dụng ý nhân vật, thống nhất một hợp đồng đa nghĩa `senses[]` + `usage_note`, đọc chức năng trước khi chuẩn hóa dấu câu/ngoặc và tôn xưng theo ngữ cảnh, đồng thời dọn sạch ví dụ cũ nhận diện được sang tình huống tự tạo.

## 2.1.4 (2026-12-29)

- NEW thử dùng hồ sơ có lựa chọn riêng trước khi soát nguyên tác. Nếu chỉ có một tầng model hoặc một lượt, cùng một người kiểm độc lập làm cả hai việc.
- W6 so chéo Profile, Canon và Domain trong lượt QA hiện có khi sửa bất kỳ tệp nào trong ba tệp này.

## 2.1.3 (2026-12-28)

- NEW đọc cảnh đối chứng và kiểm độc lập một lượt trước W1. Dò nguồn báo đoạn lặp trong chương và chỉ đường tới chương ngắn.
- W2 phân biệt câu hỏi cần tra cứu và mục thiếu đích. W4 giữ ghi chú cách dùng. Xuất sách giữ nguyên chương nếu lọc lời tác giả có thể xóa hết thân bài.
- Fast Hako đối chiếu từng gói, chuyển nhiều chương và chèn nhiều ảnh vào một chương. Kiểm cấu hình bằng `publish admin doctor --json`.

## 2.1.2 (2026-12-27)

- **Dịch cả lô.** Sau khi kiểm nguồn và chốt thuật ngữ, AI dịch song song theo nguyên tác từng cảnh và giọng văn của truyện. Các lô đang làm tiếp tục dùng được.
- **Soát bản dịch.** Gói đọc gọn hơn, giữ mốc xưng hô và ngoại lệ. Khi vị trí nguồn chỉ là ước lượng, người kiểm độc lập có thêm câu kề để đối chiếu.
- **Sửa văn bản và thuật ngữ.** JSON mặc định tối đa 32 KiB, dùng `--full-output` khi cần kết quả đầy đủ. Báo rõ tiêu đề bỏ qua, ghi chú dài và Canon lớn. Trên Windows, chờ tối đa 15 giây khi tệp đang có thêm liên kết tạm thời.

Nếu dùng Gemini Tasks, hãy cập nhật Saved Skill NWU và dùng CORE_HYDRATION.zip cùng phiên bản.

## 2.1.1 (2026-12-27)

- **Soát bản đọc W4.** Mỗi nhóm lỗi lặp có một người phụ trách. Lượt kiểm sau sửa dùng mốc gần nhất và chỉ mở lại phần cần xét. Nếu bản đổi sau khi chốt, báo cáo đi cùng Reader phản ánh đúng bản nhận.
- **Thuật ngữ và bản dịch.** Cảnh báo ghi chú duyệt lẫn trong cách dùng, đối chiếu quan hệ theo vai và mốc chương. Chặn nhãn biên tập hoặc OCR rõ ràng khi giao bản. Bản nhập thủ công vẫn có thể đưa sang W4 để sửa.
- **Fast Hako.** Điều chỉnh nhịp gửi theo hạn mức máy chủ, cải thiện sửa nhiều chỗ và kiểm tra mục lục sau khi đăng.

Nếu dùng Gemini Tasks, hãy cập nhật Saved Skill NWU và dùng CORE_HYDRATION.zip cùng phiên bản.

## 2.1.0 (2026-12-26)

NWU 2.1.0 là bản đại tinh giản quy trình, nâng cấp mạnh tốc độ xuất bản Hako và cắt giảm đáng kể chi phí ngữ cảnh trong suốt W1–W6.

- **Quy trình dịch gọn một làn:** Bỏ hẳn làn dịch ứng dụng ngoài và các bộ chuyển đổi thừa; mặc định dịch trực tiếp kèm mẫu 5 chương khi cần, vẫn nhận bản dịch sẵn bạn gửi vào qua luồng tiêu chuẩn.
- **Đăng và sửa Hako tốc độ cao:** Tối ưu ghép gọi máy chủ, quản lý tập/chương qua bản đồ thống nhất, hỗ trợ tải ảnh minh họa tự động qua ImgBB miễn phí (khi chưa có khóa sẽ hướng dẫn lấy nhanh trong 2 bước), sửa gom nhiều chỗ/nhiều chương trong 1 phiên (`--replace-all`, `--edits-file`, chỉ `1 GET + 1 POST`/chương) và tự đợi ngắn khi trang mục lục công khai cập nhật chậm sau đăng lô.
- **Đọc nhẹ hơn, hậu kiểm gọn hơn:** Các bước chia chương và đóng gói soát lỗi chỉ tạo tệp đọc thực tế (giảm sâu dung lượng đọc lại); hạ mặc định lớp kiểm độc lập xuống cân bằng và gộp kiểm lại sau sửa gọn nhẹ; tự dọn tệp tạm thừa khi đóng lô.
- **Nâng cấp và quản lý truyện an toàn:** Thêm trạng thái vòng đời truyện (`active` / `completed` / `archived`) để không làm phiền nhắc nâng cấp với truyện đã hoàn thành, và dọn cấu hình cũ an toàn có sao lưu từng bộ. Cần cập nhật lại Saved Skill NWU nếu bạn dùng Gemini Tasks.

## 2.0.3 (2026-12-26)

Cảnh báo khi bản dịch bị dính đoạn, giảm báo nhầm với thoại lồng và cho xem quan hệ nhân vật trước khi ghi. Kiểm đúng thuật ngữ trên mọi gói thay đổi, giữ mạch dịch qua biên chương và phân biệt sửa cơ học theo yêu cầu với sửa nghĩa sau khi soát. Không cần chuyển đổi dữ liệu truyện.

## 2.0.2 (2026-12-25)

Tách kiểm độc lập theo nghiệp vụ, rà W6 trước khi đóng lô, giảm báo nhầm dấu ngoặc và cải thiện TXT, tải Hako và khôi phục phiên. Hãy cập nhật Saved Skill NWU.

## 2.0.1 (2026-12-25)

Bổ sung hướng dẫn dịch số, tên nhại, câu lặp và nguồn thiếu. Gemini Tasks phân biệt Skill từng dự án và theo dõi từng tệp thay trên Drive. Hãy cập nhật Saved Skill NWU.

## 2.0.0 (2026-12-24)

NWU 2.0.0 là bản đại cải tổ kiến trúc. Khi nâng cấp, AI sao lưu rồi gỡ các hướng dẫn cũ đã được gộp và cập nhật mẫu cho truyện mới. Các truyện của bạn giữ nguyên. Bạn vẫn có thể sửa nhẹ hoặc xuất lại truyện đã hoàn thành ngay. Sau khi nâng cấp, bạn có thể chọn truyện cần sắp gọn ngay hoặc để khi dịch tiếp mới làm. AI sao lưu và kiểm tra độc lập từng truyện bạn chọn, giữ nguyên tên nhân vật, cách xưng hô và bản dịch cũ.

> “Nâng cấp NWU lên 2.0.0, sao lưu rồi gỡ các hướng dẫn cũ đã được gộp mà tôi chưa sửa.”

Từ 1.6.13, AI đọc [hướng dẫn chuyển tiếp](UPGRADE.md) trong ZIP mới đã kiểm trước khi thay Core.

## 1.6.13 (2026-12-24)

Source-linked QA, pooled terminology research, dialogue checks, W6 review, verified one-step upgrade and weekly reminders.


## Quy ước phiên bản dự án

Mỗi bản cập nhật tương thích tăng Z trong X.Y.Z đến 10. Sau 2.0.9 là 2.0.10, rồi 2.1.0. Có thể tăng Y sớm khi chuyển thế hệ kiến trúc vẫn tương thích. Mỗi lần tăng Y, đặt Z về 0. Chỉ tăng X khi đại cải tổ phá tương thích hoặc bắt buộc chuyển dữ liệu, rồi đặt Y và Z về 0.

---

## [1.6.12] - 2026-12-23 — Candidate

- Read long assignments in verified parts, preserve older assignments and flag unresolved terms in the current window.
- Keep independent review anchors intact. Check exported chapter boundaries, delivery paths and leftover transaction stages.
- Add a one-page guide to choosing models, changing chats and resuming work.

## [1.6.11] - 2026-12-22 — Candidate

- Protect unresolved terms, identify W4 input snapshots and flag mixed quotation styles and potentially stale exports.
- Clarify W3 handoff, independent review, Google Docs previews and verified split-export ZIP delivery.

## [1.6.10] - 2026-12-21 — Candidate

- Handle read-only Windows staging folders and desktop.ini during cleanup. Wait for temporary upload links to clear before accepting a file.
- Recover using the journal name or its exact reported relative path. Keep unrelated files and ambiguous transactions on hold.
- Improve long W4 edit reports, handoff coverage and post-review corrections. Ignore raw_sources/ in Git.

## [1.6.9] - 2026-12-21 — Candidate

- Keep rollback evidence on conflicts, tolerate transient extra links on Windows and handle ordinary desktop.ini files in owned transaction folders.
- Carry approved style, chapter anchors and term review coverage across handoffs. Dispatch related chunks together while retaining their individual records.
- Localize book and chapter artwork on demand. Preserve original files and check image placement before publication.

## [1.6.8] - 2026-12-20 — Candidate

- Preserve explicit glossary provenance, report sliced review scenes and reject bare-space sweeps.
- Clarify Direct handoff, seam review, context budgets and illustration placement.
- Hako can list volumes and reuse a session for approved packets in one volume. Stop on drift or uncertain writes.

## [1.6.7] - 2026-12-20 — Drive saves and Reader checks

- Gemini Tasks transfers changed files by URI and verifies all temporary copies before replacing originals. Update the saved Skill on each account.
- Detect interrupted Reader saves, accidental adjacent copies and ambiguous KEEP anchors. Review terminology independently and read the entire target in short slices.
- Preserve contextual guidance, clear aliases explicitly, check a W3 candidate without recording it and report actual package sizes.

## [1.6.6] - 2026-12-19 — Gemini Tasks and terminology review

- Resume from saved decisions, hand off work across separate sandboxes and deliver long reports without forcing Canvas.
- Revisit known source defects and check compound names in context. Flag missing sense notes and adjustment IDs without hiding conflicting translations.

## [1.6.5] - 2026-12-19 — External translation handoff

- Correct AiNiee exclusions and LinguaGacha literal preservation. Check missing entries, skip conflicting post-replacements and flag GalTransl syntax risks.
- Reuse per-book custom mappings at W2. Explain how to handle changed imports without modifying verified bundles.

## [1.6.4] - 2026-12-19 — Dialogue continuity and CLI usability

W2–W6 now carry forward address and narrative viewpoint when characters return. Read-only `publish inspect --novel` uses unambiguous Hako ledger values. Successful sync/manage operations remember the category. After RAW0 and full chunk validation, `batch resume --json` shows counts. Add `--verbose` for the original full response.

## [1.6.3] - 2026-12-19 — ZIP upgrade and Gemini Tasks

The ZIP updater now merges release versions into the local workspace and restores them with the Core after interruption. From 1.6.2 use the verified new launcher with `--workspace` pointing to the old installation. Verify from the upgraded folder. See [UPGRADE.md](UPGRADE.md) for the transition and Drive checks.

## [1.6.0] - 2026-12-11 — Single Independent QA (`ON/OFF`), `Q2` Objective-Defect Firewall, Slang & Profanity Fidelity, Scoped Preferences & Pipeline Efficiency

- Publish and maintain Hako chapters, volumes and notes on PC through native HTTP forms. Preview a selection once, verify the result by ID and stop on uncertain submissions.
- Transfer a verified publishing bundle from Gemini Tasks to PC, create up to 20 chapters per text upload and update selected mapped chapters without reposting the book.
- Improve scoped QA, terminology checks and the bilingual guides for phone, desktop and hybrid use.
### Added & Upgraded
- **Single Independent QA (`ON/OFF`) & `Q2` Firewall (`batch.py`, `_common.py`, `integrity.py`, `export.py`, `BATCH_STATE.schema.json`, `QA_LEDGER.schema.json`):** Retired active `QA2` / `redteam` dispatches (`QA2_RETIRED` on `build-review-pkg`; 100% read-only historical QA2 compat preserved in `check-a51`), added `--independent-qa on|off|auto` (`light_mode` forces `OFF` with fail-closed `LIGHT_MODE_INDEPENDENT_QA_CONFLICT`), propagated honest `verification_level` (`INDEPENDENT_VERIFIED | FULL_SEMANTIC_MAIN_ONLY | SPOT_CHECKED`), enforced anti-waiver `A51_UNRESOLVED_INDEPENDENT_QA_FAIL` and `A51_W3_CONTAMINATED_REQUIRES_FRESH_W4`, added `Q2` `single_qa_adjudication_receipt` allowing CEO adjudication ONLY for `CANON_OR_STYLE_JUDGMENT | SOURCE_AUTHOR_TYPO` (`1..2` rounds, preserving original QA `FAIL` verbatim, stamping `adjudicated_subjective_exception: true`) while hard-banning `OBJECTIVE_DEFECT` (`A51_ADJUDICATION_OBJECTIVE_DEFECT_FORBIDDEN`), honored explicit `line_anchor` during W5 micro-fixes, and required exact `(patch_id, candidate_bundle_sha256)` on W6 Tier-3 `SELF_REVIEW` CEO signoff when `signoff_reason == "independent_qa_off"`.
- **Slang & Profanity Fidelity (`_common.py`, `radar.py`, `export.py`, `NOVEL_PROFILE.schema.json`, `W2`/`W3_DIRECT`/`W4`/`W5`/`W6`):** Added policy-driven script-aware `profanity_policy` (`word_boundary` / `substring_with_exclusions`, `platform_filter_disclaimer` distinguishing stylistic ALL-CAPS from platform filter evasion), wired non-blocking `explicit_profanity` radar advisories (`0%` FP on safe Vietnamese compounds/interjections) and `explicit_profanity_hits` pre-export warnings with an active Main consumer in `W5_CORRECTION_EXPORT.md`, plus shift-left slang rules (`J8`/`jer`/`草`/`你M`).
- **Pipeline Efficiency, Scoped Preferences, Volume Stats & Substantive Reporting (`batch.py`, `guarded_patch.py`, `integrity.py`, `radar.py`, `validate_schemas.py`, `COMMUNICATION_PROTOCOL.md`, `CLI_INTERFACE.md`):** Added Compact 1-Record-Per-Line JSON for `W2_SHARED_GLOBAL_TERMS` and `shared_authority_compact.json`, `reduce-staging --stage w4-qa` (`MISSING_SESSION_ID` + `line_anchor`), read-only `commit-deltas --check-only` (`0` disk writes / `0` locks/leases), W2 pipe/slash alias advisory, `<1%` FP W3 advisories (`W3_ODD_DOUBLE_QUOTE_ADVISORY`, `W3_TRAILING_BRACKET_TRUNCATION_ADVISORY`, `W3_LARGE_PARAGRAPH_DELTA_ADVISORY`), calibrated radar paragraph delta `abs(rdr_n - src_n) > max(3, int(src_n * 0.15))`, 1-line schema example hints, `CLI_INTERFACE.md` trimmed `< 46 KB`, `batch.py close` `w6_signals_summary`, honest source `volume_stats` on `probe-source`/`check-source`, scoped `prefs-set --scope workspace|novel` (`--default-independent-qa`, `--no-ask-lane`, `--no-ask-qa`), Q3 Workload-Aware Warm-Reuse guidance, and `F09` Substantive Chat Reporting.

### Fixed & Hardened
- **`F01` Radar Window Anchor Safety (`workflow/helpers/batch.py`):** Separated file-level provenance SHA checks from per-row verification in `_build_radar_window_index` so legacy rows lacking both `detail.line_text` and verified provenance SHA fail closed on mismatched context and honestly emit `reader_slice_line: null, anchor_unverified: true` instead of certifying from neighboring `context_sentences`.
- **`F04` Release Immutability (`releases/v1.5.0/RELEASE_MANIFEST.json`):** Restored `releases/v1.5.0/` byte-exact to release commit `eae9586`.

## [1.5.1] - 2026-12-11 — Two-Way Context/Cache Orchestration, Historical Compaction Observability, Opt-In `radar_window_index.json` & Read-Only `reduce-staging --check-only`
### Added & Upgraded
- **Historical Compaction & Idle Observability (`workflow/helpers/context_budget.py`):** Added streaming bounded compaction scan (`--max-scan-bytes`, default `32 MiB`) preserving 100% legacy field semantics while adding 4-way state separation (`compactions_observed` / `historical_compaction_detected`, `latest_compaction_*` / `pre_compaction_peak_tokens`, live `idle_seconds` / `projected_total_tokens` / `payload_to_context_ratio`, `compaction_scan_scope: FULL_FILE | BOUNDED_TAIL` + `PARTIAL_SCAN_EARLIER_COMPACTION_UNKNOWN`), plus strict `(runtime, model)` grouping in `observed_compaction_ceilings_by_model` (excluding `model=None` and `MODEL_SWITCHED` ambiguity).
- **Opt-In Window Radar Index (`workflow/helpers/batch.py`):** Added `slice-window --mode w4-semantic --radar <radar.jsonl>` emitting schema-resilient `radar_window_index.json` (`INDEX_ONLY_NOT_SEMANTIC_SUBSTITUTE`, `radar_source_sha256`, deduped `watchlist_notes`, safe `reader_slice_line` `int | null` across contiguous and non-contiguous windows and all `coord_mode`s, snippets `<= 100` chars, priority triage order). Preserves canonical `radar.jsonl` and lossless `radar.py compact-view` untouched; fails closed `BLIND_CONTEXT_CONTAMINATED` on `w4-blind-vi`.
- **Read-Only Staging Validator (`workflow/helpers/batch.py`):** Added `reduce-staging --stage w2|w4 --check-only` reusing existing parser/pin/scope/`TASK_RESULT` validation plus fail-closed `tool_obligations` verification with `0` disk writes (`--out` optional and never written), returning `verification_level: "SCHEMA_AND_STRUCTURAL_ONLY_NOT_SEMANTIC_PASS"` and `input_sha256s`.
- **Two-Way Context/Cache Orchestration Contracts (`AGENTS.md`, `W1`/`W2`/`W3_DIRECT`/`W4`, 6 subagents, `WORK_ORDER_TEMPLATE.md`, 3 `SKILL.md`s, `CLI_INTERFACE.md`):** Codified 4-action dispatch (`Warm Reuse | Shrink Window | Handoff + Rotate | Parallel Cold`), pipelined scheduling, 3-Branch Post-Compaction Rule, distinct-metrics discipline, continuous warm reuse for `W4 L3` (`w4-failure-family-hunter`), and W2 `|` same-entity-only pipe hygiene without hardcoding runtime TTL/compaction/window/worker constants.

### Fixed
- **Quantitative Errata (`UPGRADE.md`):** Corrected the `v1.5.0` `radar compact-view` payload reduction claim to apples-to-apples `-17.06%` on 300 chapters (`2,938,090 B -> 2,436,930 B`, clarifying `70,165 B` was a 10-chapter `--chapters 701-710` slice).

## [1.5.0] - 2026-12-11 — P0–P5 Pre-W4 Upgrade: `context-budget`, Tool Obligations, Adaptive `QA2` v2, Lossless `radar compact-view`, No-Loss Slimming & Surgical `/wiki`+`/compare` Removal
### Added & Upgraded
- **One-Call `context-budget` CLI (`workflow/helpers/context_budget.py`, `nwu.py`):** Pure-stdlib read-only occupancy & workload estimator (`python -B nwu.py context-budget`) supporting Main + subagents in one call via bounded tail reads (clamped strictly at `max_tail_bytes`), explicit `disjoint`/`subset` cache semantics, honest `effective_cap: null` (`OBSERVED_PROXY`), and zero mtime guessing or network calls.
- **Selection-to-Execution Tool Obligations & Preference Hardening (`workflow/helpers/tool_obligations.py`, `batch.py`, `validate_schemas.py`, `TASK_RESULT.schema.json`):** Added fail-closed `selected_tools` / `tool_omission_rationale` / `tool_receipts` validation (rejecting `--version`/list/self-authored `"USED"`, enforcing verified local/connector artifacts and trusted `EGRESS_REQUIRED_TOOLS` `primary_verified`), preserved tool-obligation fields through `batch.py reduce-staging`, and resolved `C1`/`F12-01` across `prefs-set` (`--host-environment`, `--external-ai-preference`, explicit empty `--external-ai-tools` clear, alias-normalized `--tool-decision` durable refusals) and docs (`lang_proficiency`, `adaptive_level`/`guidance_level`).
- **Adaptive Risk-Ranked `QA2` (`2_PRIMARY_PLUS_REDTEAM` v2), `radar compact-view`, `term-locus-delta` & `w3-next --attach-session` (`batch.py`, `_common.py`, `radar.py`, `BATCH_STATE.schema.json`):** Added risk-ranked `qa2_waves` + optional neutral negative-space sampling + v2 `dual_review_scope` (`require_phase2a_independent: true`, preserving 100% legacy compat), lossless `_radar_compact_v: 1` `radar.py compact-view` (`--chapters`, `--expand`, in-place overwrite guard), $O(N+M)$ line-indexed `batch.py term-locus-delta`, and non-destructive `w3-next --attach-session` (persisting `work_order_id` and requiring explicit `--chunk-id` or `--work-order-id`).
- **Complete Bilingual User Guide PDFs (`docs/QUICK_START_VI.pdf`, `docs/QUICK_START_EN.pdf`):** Delivered refreshed, complete Vietnamese and English user guides inheriting all prior guidance and aligned with `v1.5.0`.

### Changed & Hardened
- **No-Loss Skill Slimming & `zh -> vi` Precision (`SKILL.md`, `presets/genres/`, `zh-vi-shift-left.md`, `w4-blind-reader.md`):** Slimmed all 6 `.agents/skills/nwu-*/SKILL.md` (`59.3 KB -> 13.7 KB`, `-76.9%` No-Loss), replaced mechanical Hán–Việt `%` quotas in 5 genre presets with qualitative register guidance, refined `L03–L05` caveats + 3 generic Vietnamese-explained examples, and aligned `w4-blind-reader.md` to strict target-only blind (`Reader_CURRENT_slice.txt` only).
- **Non-Destructive `check-egress-consent --write-binding`, 7-Module Tier-3 Staging & `diagnose` Import Parity (`integrity.py`, `nwu.py`):** Preserved `remote_sources`, `query_receipts`, `archived_bindings`, and extension keys across same-scope re-bindings while failing closed (`EGRESS_BINDING_SCOPE_CONFLICT`, exit `5`) on cross-scope overwrites; expanded Tier-3 `integrity.py` staging runner to all **7** test modules (`+ test_wave1_foundation.py`, `test_wave2_qa_topology_and_dispatch.py`); added `context_budget` and `tool_obligations` checks to `nwu.py diagnose`.

### Removed
- **Surgical Removal of `/wiki` (`export.py glossary-export`) and `/compare` (`batch.py diff-view`):** Removed retired utilities and synced all active docs/CLI/tests while preserving 100% of `first_use` (`int | string | null`), `MASTER_GLOSSARY.json`, `/save-edits`, surgical `POSTED` errata, and immutable release history (`releases/v1.4.0/` preserved untouched).

## [1.4.0] - 2026-12-10 — Integrity Hardening (`F01`/Q1), $O(1)$ Continuity Digest, Scene-Scoped Dual QA & 5-Class Incident Recovery
### Fixed & Hardened
- **Order-Independent Per-Session Gate `A51` (`F01`) & Q1 `adjudication_receipt` (`_common.py`, `QA_LEDGER.schema.json`):** Tracked reviewer verdicts per `(chapter_id, finding_id, session_id)` so `QA2 FAIL -> QA1 PASS` and `QA1 PASS -> QA2 FAIL` both block deterministically; added strict CEO-approved Q1 `adjudication_receipt` (`adjudication_receipt_ref`, requiring simultaneous `QA 1 INDEPENDENT PASS` on `live_reader_sha`, keeping `QA 2`'s `FAIL` verbatim, never waiving A51), prevented `REDTEAM_CHALLENGE` from substituting for `INDEPENDENT PASS`, and added optional `expected_reviewers` / `dual_review_scope` distinct-session checks on `review_pkg_manifest.json`.
- **Delivery Receipt Parity (`_common.py`):** Hardened `check_a51_gate` to also verify delivery receipt `master_sha256` and `source_clean_sha` against `BATCH_STATE.json` alongside projected `file_shas`, backed by a full `W2 -> W5` end-to-end test + tamper controls.
- **Full 5-Module Tier-3 Staging Suite & Behavioral Doc Parity (`integrity.py`, `W6_LEARNING.md`):** Expanded non-doc Tier-3 staging tests from 2 to all 5 test modules (`test_helpers`, `test_authority_schemas`, `test_e05_evolution`, `test_build2_parity`, `test_e2e_integration`, `900s`), added `docs/` to read-only staging companions, and routed behavioral `.md` changes (`AGENTS.md`, `.agents/rules/`, `.agents/skills/`, `workflow/stages/`, `workflow/subagents/`) to run `test_build2_parity.py` alongside `test_authority_schemas.py` (`180s`).

### Added & Optimized
- **Opt-In Multiline Paragraph Split (`guarded_patch.py`):** Added `allow_paragraph_split: true` on `apply-reader` edits (default `False` stays fail-closed), preserving chapter heading/sequence locks, emitting `reindexed_negative_keep_warnings` for chapter-scoped numeric `NEGATIVE_KEEP` entries after the split line, isolating invalidation to the split chapter, and supporting 100% byte-exact `rollback`.
- **$O(1)$ `continuity_pin` Digest & Compact `--check-only` (`_common.py`, `batch.py`, `integrity.py`, `validate_schemas.py`):** Replaced $O(N^2)$ `provisional_newterms_pins` arrays in new chunks with $O(1)$ `provisional_newterms_digest_sha256` + `provisional_newterms_pinned_up_to` + `provisional_newterms_count` (preserving `null` absence proof, `W3_CONTINUITY_STALE` fail-closed drift detection, and 100% backward compatibility with legacy batches); compacted default `validate-w3-chunk --check-only` stdout (`--verbose` restores full pin dump).
- **Lossless Scene-Scoped `build-review-pkg`, Pre-W4 Newterms & Flexible W2 Warm-Cache (`batch.py`, `integrity.py`, `W2`/`W4` contracts):** Added `--authority-scope scene|chapter` (default `scene`, extracting `±scene_radius` paragraphs from `SOURCE_CLEAN.txt` + `Reader_CURRENT.txt` + item fields, matching `source`/`source_variants` + case-insensitive `target`, matching `w4_watchlist` & `NEGATIVE_KEEP`, with auto-fallback to `chapter` when line coordinates are absent and `glossary-query` escape hatch); emitted `recurring_or_conflicting_newterms` in `merge-w3-direct`; documented flexible Warm-Cache Multi-Window W2 worker reuse.
- **Risk-Triggered `2_PRIMARY_PLUS_REDTEAM` Dual QA (`batch.py`, `W4_READER_QA.md`, `independent-qa-reviewer.md`, `W6_LEARNING.md`):** Added `--review-topology redteam` / `--expected-reviewers 1|2` and 2-phase protocol (Phase 2a `INDEPENDENT` blind -> Phase 2b `REDTEAM_CHALLENGE` non-blind on warm session, Main primary-evidence adjudication first, `cap = 2`, no voting), validated via controlled offline synthetic gold-set A/B pilot.
- **Read-Only `nwu.py diagnose`, 5-Class Incident Recovery, No-Loss `AGENTS.md` Pruning & Updated Quick Start PDF:** Added `python -B nwu.py diagnose [--novel <id>] --json` (strictly read-only, zero writes/locks), added [workflow/COMMUNICATION_PROTOCOL.md](workflow/COMMUNICATION_PROTOCOL.md) (`G09` clean-front, 5-Class Incident Recovery + Class 0 Bootstrap Fallback, local owner vs upstream maintainer clarity), pruned `AGENTS.md` No-Loss safely under `24 KB`, updated `docs/QUICK_START_VI.pdf`, and expanded equivalence-verified in-process `HelperTestBase.run_cli()` in `test_helpers.py` (preserving real `subprocess.run` for crash/lock/staging/smoke).

## [1.3.1] - 2026-12-09 — `W3_DIRECT` `agent_direct` P0 Fix & `E05` Pre-Dispatch Anti-Duplication (`W2/W3/W4`)
### Fixed
- **P0 `W3_DIRECT` `agent_direct` Delivery Crash (`batch.py`, `workflow/adapters/agent_direct.py`):** Fixed `batch.py w3-next` (`sequential` and `continuous_work_order`) passing verified `W3_DIRECT_BRIEF.md` deliveries into `extract_clean_style_yaml_body()`, which previously crashed with `STYLE_INVALID_TOP_LINE:2` and duplicated `# CAST - CHARACTER GENDERS`. `_build_w3_static_prefix_text` now reads verified `W3_DIRECT_BRIEF.md` directly (normalizing EOL in memory without touching delivery bytes on disk and avoiding duplicate Cast Gender injection); `AgentDirectAdapter.serialize_delivery` normalizes `style_text` EOL to LF on future briefs.
- **`W2` `pending-terms` Ghost Fragments & Traditional Chinese Stopwords (`batch.py`):** Masked known `MASTER_GLOSSARY.json` terms longest-match first before n-gram extraction so existing Master terms no longer leak 2-char sub-fragments, and expanded `_CJK_STOPWORDS` with Traditional Chinese equivalents.

### Added & Optimized
- **Pre-Dispatch `W2`/`W4` Adaptive Wave Handoff & Deterministic `reduce-staging` (`batch.py`, `W2`/`W4` contracts & briefs):** Added read-only `batch.py reduce-staging --stage w2|w4` (100% lossless witnesses, competing proposals, `covered_scope`, distinct loci, and advisory-only `possible_family_alias_clusters` with zero auto-merge or majority vote); added source-filtered `--provisional <json>` on `slice-window --mode w2-source` (`PROVISIONAL_READ_ONLY_NOT_CEO_LOCK`, scope + `authority_sha256` validated) and non-blind `--wave-hints <json>` on `slice-window --mode w4-semantic` (hard-blocked `BLIND_CONTEXT_CONTAMINATED` on `w4-blind-vi`); documented Adaptive Waves + grouped `needs_research: true` resolution in `W2_TERMINOLOGY.md`/`w2-glossary-miner.md` and non-blind diagnosis reuse + early `sweep-family` shift-left in `W4_READER_QA.md`/`w4-chunk-semantic-reviewer.md` while keeping `W1`/`W5`/`W6` as `REUSE`.
- **Poka-Yoke `W4` `RAW0 == Reader` Dedup & Compact `W2` Slicing (`batch.py`):** `slice-window --mode w4-semantic` now stamps `raw0_identical_to_reader` + `raw0_slice_sha256` in `slice_manifest.json` and omits duplicate `RAW0_slice.txt` whenever `RAW0` and `Reader_CURRENT` are byte-identical (eliminating ~35–40% redundant Layer-2 input); `slice-window --mode w2-source` projects compact high-signal Master fields (~80–85% smaller; full records remain on-demand via `glossary-query`).
- **`W3_DIRECT` Relevant `provisional_newterms` Projection & `continuous_work_order` Docs (`batch.py`, `W3_DIRECT.md`):** Filtered rendered `provisional_newterms` in W3 packs to terms matching `source_slice + next_head` plus the immediately preceding validated chunk (keeping 100% of `continuity_pin.provisional_newterms_pins` SHA-bound), and documented `--mode continuous_work_order` in `W3_DIRECT.md`.
- **Upgrade Governance Clarity (`nwu-safety-invariants.md`, `UPGRADE.md`):** Preserved strict `ACTIVE_BATCHES == []` quiescence inside runtime `W6` `integrity.py system-apply` while clarifying safe clean-stage-boundary upstream/owner Git upgrades (`0` live helper leases, `0` pending WAL intents).

## [1.3.0] - 2026-12-09 — Parallel Parity with UNTW (`v1.2.0`), 6 External Adapters, On-Demand Utilities, 2-Scope `POSTED` Errata & `nwu.py` Launcher
### Added
- **Thin Root Launcher (`nwu.py`) & `CLAUDE.md` Bridge:** Added lightweight root CLI dispatcher `python -B nwu.py` (`batch`, `integrity`, `patch`, `export`, `radar`, `--version`, `--help`) modeled on `untw.py`, blocking false `site-packages`/`dist-packages` workspaces (`SITE_PACKAGES_WORKSPACE_FORBIDDEN`, exit `2`) while keeping `workflow/helpers/*.py` 100% intact; added thin root `CLAUDE.md` bridge without generating redundant per-IDE wrapper files; hardened `batch.py preset-list` to fail closed (`MISSING_PRESETS_DIR`/`EMPTY_PRESETS_DIR`).
- **6 External W3 Adapters + Shared Semantic Verification (`workflow/adapters/`):** Ported declarative adapters (`tbl`, `ainiee`, `linguagacha`, `galtransl`, `generic_csv_md`, pure declarative JSON `custom` with 0 RCE) alongside `agent_direct` and unified `verify_projected_glossary_semantics` across all adapters; prioritized batch-present characters in `# CAST - CHARACTER GENDERS` instead of blind `[:80]` truncation; kept `external_tbl` 3-file delivery (`SOURCE_CLEAN.txt`, `BATCH_GLOSSARY.json`, `STYLE.yaml`) 100% backward compatible and added `integrity.py project-w2-delivery`, `batch.py switch-w3-lane --adapter <id>`, and `intake-raw0 --origin external_adapter`. *(Honest disclosure: external GUI apps other than `TBL` are **`UNTESTED (file-contract verified only)`** — verified strictly on disk schemas and encoding contracts, not live third-party GUI installs.)*
- **On-Demand Utilities & Opt-In Light QA:** Added `batch.py clean-source`, `batch.py diff-view` (`/compare` with `stacked`/`table`/`html` layouts), `batch.py estimate`, `batch.py prefs-get` / `prefs-set`, `guarded_patch.py sync-manual-edit` (`/save-edits` with `E_REVERTS_FIX` protection + `UNSYNCED_MANUAL_EDIT` drift guard + `W5` entry check), `export.py glossary-export` (`/wiki` with hybrid zero-migration `first_use`, `--edition`, `--omit-summaries`, `--include-legacy-unnumbered`, safe Markdown escaping), opt-in `light_mode` (`SPOT_CHECKED` >=10% floor + watchlist enforcement, keeping `full_mode` as default), declarative custom export templates (`string.Formatter` strict `{chapter}`/`{title}` + `split_mode: "every_n_chapters"`), and optional reader-perspective subagent brief `workflow/subagents/w4-blind-reader.md`.
- **Two-Scope Surgical `POSTED` Errata & Opt-In Browser Publish Docs (`W5`):** Added read-only `radar.py sweep-posted` & `sweep-family --posted-history` for Scope-2 historical checks; added automatic pre-edit snapshots under `history/posted_readers/`, `--ceo-override-posted --reason "..."` atomic WAL patching updating `CHAPTER_MAP.csv` (keeping `--ceo-republish-receipt` intact for scripted audits), discrete `--chapters 102,107,144` selection, and `--publish-only` export (omitting redundant `FULL_Reader.txt`); added docs-only opt-in browser publishing guidance in `W5_CORRECTION_EXPORT.md` (`0` Playwright/browser runtime dependencies).
- **Radar Parity, Colloquial CJK Numerals & Adoption Accuracy:** Synced advisory radar checks (`亿/億 -> tỷ`, `em_dash_overuse`, `fullwidth_ellipsis`, `bracket_spacing`, `duplicate_paragraph >= 60`, optional OCR noise); enabled `colloquial_shorthand=True` strictly for prose numeral verification in `radar.py` (`三百五 -> 350`, `两千五 -> 2500`, `一万五 -> 15000`) while keeping chapter-header parsing strict (`False`); upgraded `scan-adoption-inputs` so `NEW` adoption explicitly distinguishes unpublished translated drafts from truly `POSTED` chapters.
- **Zero-Network Offline Update Reminder & Visual Quick Start PDF:** Added workspace-locked 21-day offline update reminder stored in git-ignored `user_config/USER_PREFERENCES.json` (`0` network calls, checked only at `W1` start and after `W5`/`W6` close, never at `NEW` or `W2–W4`, reset via `prefs-set --mark-update-checked` after `upgrade`); bundled unmodified Vietnamese Quick Start Guide at `docs/QUICK_START_VI.pdf` (intentionally excluded from `SYSTEM_VERSIONS.json` and wheel package data for seamless future updates).

### Hardened (Inherited from BUILD 1 `WP0–WP2`)
- **Cross-Platform Locks, Hardened IO & Security Invariants:** Aligned Windows/POSIX locking, fail-closed `check_input_path` containment, strict `encoding="utf-8"` I/O, explicit `Data-Egress Gate` (`check-egress-consent`), and parity fixes for `A51` latest-verdict evaluation, `NEGATIVE_KEEP` locus precision, and `apply-reader` heading protection.

## [1.2.0] - 2026-12-08 — Bounded Continuous Execution (`G08`) & Trigger-Driven Cold-Shelf (`G12`)
### Added
- **`G08` Bounded Continuous Execution (`ADOPT_EXPERIMENTAL`, Single Canonical Writer):** Added `--mode continuous_work_order` and `--work-order-id` to `batch.py w3-next` (removing the `parallel_frozen` 3-chunk cap while claiming contiguous frontier slices under `.novel.lock`, enforcing prior `claimed` chunk `RESUME FIRST`, and emitting a shared Work Order static prefix `packs/<work_order_id>_static_prefix.md` referenced per pack to eliminate duplicate prompt overhead).
- **Read-Only Worker Gate & Fail-Closed Continuity (`W3_CONTINUITY_STALE`):** Added `--check-only` to `integrity.py validate-w3-chunk` (zero lock / zero state mutation for `w3-chunk-translator` workers); added `_common.check_w3_continuity_stale` and per-chunk `continuity_pin` (`seam_mode`, `w4_seam_check_required`, `prev_chunk_output_sha256`, `provisional_newterms_pins`) enforced across `validate-w3-chunk`, `w3-record`, and `merge-w3-direct` so upstream failures, reclaims, or changed outputs/provisional newterms fail closed downstream; added idempotent `W3SEAM_<batch_id>_g<gen>` queue items to `WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"`) for `parallel_frozen` seams.
- **`G12` Trigger-Driven Cold-Shelf & `G08` Benchmark Spec:** Added `presets/RARE_CASE_INDEX.md` (`RC-01`..`RC-06` lookup matrix + explicit `NEVER_COLD_SHELF` safety boundary) and `workflow/BENCHMARK_PROTOCOL_G08.md` (6 execution units + 3-tier end-to-end benchmark protocol through accepted `W4` Reader with zero arbitrary unmeasured thresholds).

### Changed
- Removed unmeasured context-percentage heuristics (`60–70%`) from `WORKSPACE.json` and `workflow/stages/W4_READER_QA.md` in favor of observable context-pressure triggers, and synchronized contracts (`AGENTS.md`, `WORK_ORDER_TEMPLATE.md`, `W1`/`W3_DIRECT`/`W4`/`W6`, `CLI_INTERFACE.md`, `SCHEMA_CONSUMER_MATRIX.md`, `nwu-direct-translate`, `START_HERE.md`, `UPGRADE.md`).

## [1.1.1] - 2026-12-08
### Fixed & Hardened (`R15` Quality, Concurrency, Gate Transparency & `zh -> vi` Anti-Translationese)
- **W1–W4 Bug-Class & Safety Fixes (`G01`, `G03–G05`, `G07`):**
  - `G01` (`batch.py check-source`): Classified short unquoted CN VIP/anti-piracy paywall stubs as `BODY_MISSING` **before** `NORMAL` and **before** `prior_excluded` auto-restore while keeping character dialogue mentioning `"VIP"` and legitimate short chapters untouched (`R13-05`).
  - `G03` (`guarded_patch.py`): Added unified `scope in {"line", "chapter"}` `NEGATIVE_KEEP` resolution across `L<n>`, `P<n>:<prefix>`, and `anchor_quote`; enforced scoped `ceo_lock_receipt` binding `(edition_id, target_locus_or_key, op, expected_before_sha -> expected_after_sha)`; keyed `NEGATIVE_KEEP` by 5-tuple locus with fail-closed ambiguous delete checks; blocked `ceo_lock` `scope`/`authority_tier` downgrades and polysemous alias collisions.
  - `G04` (`_common.py`, `batch.py`, `guarded_patch.py`): Fixed `check_a51_gate` to evaluate the **latest effective** `INDEPENDENT` verdict per `(chapter_id, input_sha256, finding_id)` and `pkg_recs` (closing `PASS -> FAIL/REJECT`), added `batch.py release-hold` marking released `HOLD` chapters `stale` whenever `reviewed_authority_version < live_authority_version`, and locked `apply-reader` chapter heading text unless `allow_heading_edit: true` is set.
  - `G05` (`batch.py`): Replaced silent predecessor error swallowing with fail-closed `INVALID_PREDECESSOR_STATE`, forced real `deliveries/*.json` PASS receipt verification in `w3-next` even with `delivery_id` pinned, embedded `source_start_abs_line`/`reader_start_abs_line` in `slice_manifest.json`, added `--shared-global` (`W2_SHARED_GLOBAL_TERMS.json`), and added safe `batch.py glossary-query` (`check_input_path`, `--expected-authority-sha`, `NO_HIT`/`STALE`/`PARTIAL_CURSOR`).
  - `G07` (`integrity.py`): Scoped `NEGATIVE_KEEP` CJK allowlists strictly per chapter/line in `validate-w3-chunk` (resolving anchors before scrubbing and failing closed on unresolved `line`-scoped anchors), replaced zero-diacritic checks with `_assess_vietnamese_density` (`VI_PASS` | `NON_VI_FAIL` | `UNCERTAIN` preserving bilingual code-switching and flagging numeric-only walls), and enforced short-chapter completeness checks (`20–299` CJK ratio + zero-output guard for `1–19` CJK).
- **2-Tier Gate Transparency, Genre Traceability, W5/W6 Proportionality & `<= 2` Blind QA Cap (`G09–G11`, `Q4`):**
  - Added deterministic `batch.py render-gate-report --stage w2|w4` with status/ID index, dynamic backtick-fence verbatim blocks preserving `|`/newlines, zero fake `BEFORE/AFTER` on `UNCHANGED`, built-in post-render 100% verifier, SHA manifest, and `ack_snapshot_sha256`.
  - Added `batch.py build-review-pkg` enforcing CEO cap **`--max-concurrent` in `{1, 2}`** (`1_SINGLE` / `1_SERIAL_WAVES` default, staggered `2_CONCURRENT_STAGGERED` operator policy with `degrade_2_to_1` label on HTTP 429, `PROVISIONAL_EMPIRICAL_BASELINE`), strictly allowlisted blind item fields, deduplicated identical `raw0`, scene-clustered whole chapters, and bound `shared_authority_compact_sha256` per wave.
  - Projected seeded genre rules into `CANON_STYLE.md` (`init-novel`), removed numeric `%` Hán–Việt quotas from `presets/genres/mythology_cthulhu.md`, added universal `Anti-Translationese` guidance in Core (`zh-vi-shift-left.md` §7.1 + `L3` #7) preserving natural Hán–Việt, documented `NO_PROMOTION` / skip redundant `RAW0` reread / `NON_PRUNABLE` safety rules (`W5`/`W6`), added `--stage-context maintenance` (`ACTIVE_BATCHES == []`), and added optional `--hako-split-chapters <N>` multi-part publish splitting (`export.py`).

## [1.1.0] - 2026-12-07
### Added (Intentional `MINOR` Era Shift: Dual-Lane `W3_DIRECT` + 10 Flagship `zh -> vi` Presets + Adaptive `NEW` & Executable Preset Lifecycle)
- **Dual-Lane Translation (`W3_DIRECT` Lane B `zh -> vi`):** Added full direct in-IDE translation alongside external `TBL` (`Lane A`), including `.agents/skills/nwu-direct-translate/{SKILL.md,references/zh-vi-shift-left.md}`, `workflow/stages/W3_DIRECT.md`, `workflow/subagents/w3-chunk-translator.md`, and stdlib runtime commands `batch.py switch-w3-lane` (hard-locked once `raw0_sha != None`, including legacy `v1.0.4` batches), `batch.py w3-next` (soft `3,800–4,500` CJK budget, `> 7,500` CJK mega-chapter multi-piece `chunk_001a/b/c...` splitting, KV-cache static-top packs, longest-match window glossary, `w4_watchlist`, `NEGATIVE_KEEP`, rolling `provisional_newterms`, cross-batch/adopted `prev_scene_v2`, active-chapter `next_head`, `sequential` vs `parallel_frozen`, 3-layer `RESUME FIRST`), `batch.py w3-record` (attempt-scoped `(w3_lane_generation, attempt_id, input_pack_sha256)` + `TASK_RESULT`), `integrity.py validate-w3-chunk` (calibrated `vi_nonws / zh_cjk` ratio `<2.15/>4.90` hard-fail & `<2.55/>4.15` warn, `0` leftover CJK, source-aware repetition `warn 2x / fail >= 3x`, strict 3-col `newterms_*.tsv` + `ceo_lock` guard), `integrity.py merge-w3-direct` (TOCTOU re-hash, seamless subchunk stitching, idempotent `WORKFLOW_FEEDBACK_QUEUE`), and Lane B `intake-raw0 --origin w3_direct` (`gui_imported: false` valid + `w3_contamination_flag` W4 session isolation guard).
- **10 Flagship `zh -> vi` Genre Presets, Personal Presets & Executable `preset-refresh`:** Shipped 10 deeply researched `zh -> vi` genre presets (`7` deeply upgraded + `3` new: `ancient_court_sliceoflife`, `apocalypse_infinite_flow`, `supernatural_folk_horror`) under tracked `presets/genres/`, `Cold-Shelf On-Demand Reference` serving `W2 -> W3_DIRECT` shift-left, personal git-ignored `user_config/presets/genres/` (`user > tracked`, `batch.py preset-list` / `preset-scaffold --scope user`), reproducible `staging/seeded_preset_snapshot/` + `preset_snapshot_sha256` at `init-novel`, one-time legacy baseline sealer `batch.py init-preset-snapshot`, and rollback-safe quiescent `guarded_patch.py commit-deltas --stage-context preset-refresh` (hard-blocking `CHAPTER_MAP.csv` / `MASTER_GLOSSARY.json` / `NEGATIVE_KEEP.jsonl`), plus Tier-3 `--human-review-receipt` enforcement for `presets/**` and `<= 200`-char non-dialogue-opener `zh` hygiene guards.
- **Adaptive `NEW` (`2 Gates × 3 Tiers`) & Project Adoption:** Added read-only `batch.py scan-adoption-inputs` (4-bucket triage), strict one-time `guarded_patch.py commit-deltas --stage-context new-adoption --adoption-receipt <adoption_manifest.json>` (idempotent crash-retry via `history/adoption_consumed.json`), and `ADOPTED_EXTERNAL_POSTED` chapter protection (empty `chapter_byte_sha256`, guarded identically to `POSTED`).
- **Storefront Overhaul & Dual-Mode `Concept C` Bento SVG:** Replaced `assets/nwu-workflow-hero.svg` with Pure-XML Light/Dark `Concept C` (3×2 Stepped Bento showcasing Step `03` 2-mode translation and truthful NWU locks) and overhauled `README.md` / `START_HERE.md` / `UPGRADE.md` for human-first Vietnamese onboarding with `Local-First Storage` clarity and collapsible English & developer sections.

---

## [1.0.4] - 2026-12-07
### Added & Hardened
- **Public Legal & Packaging Alignment (`AGPL-3.0-only`):** Added full FSF `LICENSE`, unified FSF-aligned `Output Ownership` notice (`NOTICE`, `README.md`, `START_HERE.md`), `THIRD_PARTY_NOTICES.json`, `THIRD_PARTY_LICENSES.md`, `CONTRIBUTING.md`, PEP 517 `pyproject.toml` metadata (`license = "AGPL-3.0-only"`, `dependencies = []`), and 3-OS × Python `3.11–3.15` GitHub Actions CI (`.github/workflows/ci.yml`).
- **3-Layer Interrupted-Dispatch Reconciliation (`RESUME FIRST — RE-DISPATCH LAST`):** Anchored `(1) Native runtime sessions -> (2) Read-only subagent transcripts -> (3) Disk state & receipts` across `AGENTS.md`, `.agents/rules/nwu-safety-invariants.md`, `workflow/WORK_ORDER_TEMPLATE.md`, `TASK_RESULT.schema.json` (optional `session_handle`, `covered_scope`), `W2`/`W4` stages, subagent briefs, and `batch.py resume` (live-SHA `PASS`-only `ledger_coverage_by_review_mode`, per-`finding_id` open/closed tracking, and read-only `staging/` parseability inventory).
- **Cross-OS & Core Hardening:** Guarded Windows `wintypes` import inside `if os.name == "nt":`, added macOS `ps -p <pid> -o lstart=` liveness fallback, true zero-write `probe-source` & `init-novel --check-only` with before/after swap-journal check, case-insensitive `SOURCE/original|witnesses` write block, uninitialized-novel `convert-source` guard, first-`<mc:Choice>` DOCX extraction (inline & textbox), `apply-reader` `active_chapters` guard, `radar sweep-family` missing-chapter guard, atomic `os.link` `--out-zip` non-overwrite & rollback hardening in `verify-w2-delivery`, and one-way stdlib public exporter (`tools/export_public_nwu.py`).

---

## [1.0.3] - 2026-12-07
### Added & Hardened
- **`W6` Controlled Self-Pruning (`workflow/stages/W6_LEARNING.md`, `.agents/skills/nwu-lesson-repair/SKILL.md`):** Added periodic `KEEP | MERGE | REPLACE | RETIRE` rule hygiene to prevent subagent context bloat in long-running `DOMAIN_ERRORS_AND_LORE.md` and `CANON_STYLE.md`, preserving the **No-Loss Invariant** (explicit successor mapping or `RETIRED` rationale) while hard-forbidding auto-deletion or weakening of `ceo_lock`, `NEGATIVE_KEEP.jsonl`, or `POSTED` guards without CEO `grilling`.
- **`PENDING`-Safe `> 100` Rollover in `guarded_patch.py compact-history`:** Added WAL-atomic rollover when `ISSUES_AND_LESSONS.csv` exceeds `100` data rows (quiescent novels only -> `history/ISSUES_AND_LESSONS_ARCHIVE.csv`, pinning 100% of `OPEN`/`IN_PROGRESS`/`DEFERRED`/`ERRATA` and archiving only oldest terminal `CLOSED` rows with `rule_or_guard_ref`, rejecting destructive rollback via `ROLLOVER_NOT_ROLLBACKABLE`) and when `WORKFLOW_FEEDBACK_QUEUE.jsonl` exceeds `100` logical items (novel queue when quiescent + closed batch queues -> `history/WORKFLOW_FEEDBACK_QUEUE_ARCHIVE.jsonl`, pinning 100% of `PENDING`/`DEFERRED` items and multi-stage shared ack chains, archiving only oldest `DONE`/`NO_PROMOTION` items, and failing closed untouched on corrupt JSONL).
- **Empirical CJK Punctuation & Empty-Parens Radar (`workflow/helpers/radar.py`):** Added `fullwidth_cjk_punct` (`？`/`！`) and `empty_parens_artifact` (`()`/`（）`) to Layer-1 `broken_placeholder` checks (validated across `>= 2` real 120-chapter batches with `0` false positives on `360` cleaned chapters; respects `NEGATIVE_KEEP.jsonl` and intentionally leaves `【】「」『』……` untouched).

---

## [1.0.2] - 2026-12-06
### Added
- **`NEW` Step 0 Triage & `EXISTING_NOVEL_DISPATCH`:** Added deterministic `batch.py init-novel` (`--check-only`, `--primary-genre`, `--secondary-mixin`, `--register-local`) and Step 0 triage rules (`Q&A` | `BARE_/NEW_STOP` | `NEW_NOVEL` | `EXISTING_NOVEL_DISPATCH`) that refuse to overwrite existing novel workspaces and route operators directly to next batch, incremental source (`> max_posted_chapter`), or `W5` maintenance.
- **Hybrid Genre Mixins (`1 Primary + <= 2 Secondary Mixins`):** Added backward-compatible optional `primary_genre` and `secondary_mixins[]` (`<= 2`, unique, distinct from `primary_genre`) to `NOVEL_PROFILE.schema.json`, `validate_schemas.py`, `SCHEMA_CONSUMER_MATRIX.md`, `presets/README.md`, and `W2` empirical projection rules (`0`-hit mixin rules never bloat `STYLE.yaml`), plus 2 starter presets (`mystery_forensic_crime.md`, `historical_scitech.md`).
- **3-Tier Post-Export Maintenance (`W5`/`W6`) & Level-3 Frozen Export Guard:** Standardized **Level 1 (`Micro-Fix`)**, **Level 2 (`Batch Patch`)**, and **Level 3 (`Canon/Arc Revision`)** with `export.py freeze-exports`, `--maintenance-tier {micro_fix,batch_patch,canon_revision}`, fail-closed `FROZEN_EXPORT_IMMUTABLE` protection on frozen prior export folders/ZIPs, and preservation inside `guarded_patch.py compact-history --prune-old-exports`.
- **Lean Orchestration & Capability Borrowing Refinements:** Clarified `Adaptive Multi-Wave Scaling` + `Semantic Dependency Barrier` for complex `W1`/`W2` novels, explicit `Task-Scoped Capability Borrowing` (`0` lock-in) in `capabilities/SKILL_ROUTER.md`, `nlm` `source_sha256` idempotency, and root `pyproject.toml` + `CHANGELOG.md`.

### Improved
- **GitHub Hero Storefront & Light/Dark Pure-XML SVG (`assets/nwu-workflow-hero.svg`):** Replaced the plain ASCII workflow block in [README.md](README.md) with a hand-crafted pure-XML `.svg` (`viewBox="0 0 920 532"`, semantic stage colors, native Light/Dark `@media (prefers-color-scheme: dark)` support, zero bitmaps or external URLs), added fast + full verification commands, and codified the GitHub Storefront & Pure-SVG Diagram Rule in [AGENTS.md](AGENTS.md).
- **Stdlib EPUB Input & Output Polish (`0` external deps):** `batch.py convert-source` now preserves source EPUB `<hr>` scene breaks as `***`, and `export.py w5-export` generates reader-friendly EPUB 3 (`OEBPS/style.css` dark-mode-safe typography, `<hr class="scene-break" />`, live UTC `dcterms:modified`, and `OEBPS/toc.ncx` compatibility fallback) while keeping plain UTF-8 `SOURCE_CLEAN.txt` clean for external `TBL` translation.

---

## [1.0.1] - 2026-12-05
### Added & Hardened
- Windows bounded `4 x 25 ms` retry for transient `WinError 5`/`32` locks in `atomic_replace` (`_common.py`, `integrity.py` standalone emergency recovery, `export.py`), with fail-fast on permanent permission/read-only errors.
- Full verification across **Python `3.11–3.15`** (`3.13.14`, `3.14.10`, `3.15.2` Clean Host-Free Env, `0` deprecation warnings) and Tier-3 staging suite timeout raised to `360s`.
- Added [UPGRADE.md](UPGRADE.md) covering zero-data-loss `git pull --ff-only` and `.zip` sibling-folder upgrades with SHA-256 verification, plus first-read UX polish on [README.md](README.md) and [START_HERE.md](START_HERE.md).
- Added `Single-Agent First`, `Executor Micro-Brief Diet`, `Interrupted-Dispatch Reconciliation`, `Ambiguity Gate`, `user_config/REJECTED_CORE_PROPOSALS.jsonl` anti-repeat ledger, `slice-window`/`mark-reviewed` `authority_version` pinning, and deterministic `check-a51` W4 feedback queue enforcement (`0 PENDING`).

---

## [1.0.0] - 2026-12-02
### Added
- Initial standalone `NWU` release: 5-stage (`W1, W2, W4, W5, W6`) Chinese-to-Vietnamese novel translation QA workflow, 5 stdlib Python safety helpers (`batch`, `integrity`, `guarded_patch`, `export`, `radar`), 3-tier concurrency/atomic WAL guarantees, `POSTED` byte SHA-256 locking, PC-first loose delivery/export (`--out-zip` optional), multi-format input/output, `user_config/` isolation, and `presets/genres/`.
