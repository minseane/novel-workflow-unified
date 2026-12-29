# NWU Python CLI Interface & Exit-Code Contract

`batch probe-source --source FILE --novel ID` kiểm profile trước lô (tóm tắt mặc định; thêm `--full` để xem đủ danh sách và mọi mẫu ranh giới). `check-source` chỉ ghi với `--build-map`. `radar sweep-family --side reader` hỗ trợ `--regex --limit --offset`. W5 `--use-publish-index` chỉ đổi nhãn xuất local đã xác nhận. Fast Hako dùng đúng 4 lệnh (`publish map`, `publish push`, `publish edit`, `publish admin`) và một sổ `publish/hako_ledger.json`.

PowerShell 5.1 ưu tiên tệp UTF-8 và `--patch-file` nếu có, hoặc dùng here-string với `python -X utf8 -B -`. Nếu shell con chưa dùng UTF-8, đặt `$OutputEncoding = [Text.UTF8Encoding]::new($false)` trước khi truyền chữ và kiểm `$LASTEXITCODE` ngay sau mỗi lệnh ngoài.
Đặt dấu đóng ở đầu dòng. Đừng dùng `>` để ghi JSON trong PowerShell 5.1 vì tạo UTF-16LE. Ghi bằng Python với `encoding="utf-8"`. Thấy `<truncated>` thì đọc nối đúng phần thiếu. Gộp báo tiến độ.
~~~powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
@'
print("UTF-8")
'@ | python -X utf8 -B -
~~~

Ưu tiên `read_parts`. Chỉ xuất/tra `window.json` hoặc `independent.json` đầy đủ khi bật `--debug-json` để chẩn đoán. Mở cùng lượt các `read_parts` vừa tải nếu host cho phép. Đọc đủ theo thứ tự và tiếp đúng đoạn bị cắt. Trong `window.json` (khi bật `--debug-json`), số trong `terms` là chỉ mục từ 0 vào `shared_terms` của cùng gói.

Chạy qua launcher gốc `python -B nwu.py <group> [args...]` (hoặc gọi trực tiếp `python -B workflow/helpers/<helper>.py --help`). Nhóm lệnh hỗ trợ: `batch`, `integrity`, `patch`, `export`, `radar`, `crawl`, `publish`, `hydrate`, `upgrade` (gọi `integrity upgrade-zip`), `diagnose` (chỉ đọc, 0 ghi), `--version`.

## Quy ước chung

- **Cờ toàn cục:** Mọi helper nhận `--workspace <path>` (mặc định gốc NWU) và `--json` (xuất UTF-8 JSON ra stdout, chẩn đoán ra stderr).
- **Không truyền văn bản chương lớn qua đối số CLI:** Đưa payload qua tệp UTF-8 (`--source`, `--patch-file`, `--pattern-file`, `--keep`, `--out`). Riêng `publish edit` hỗ trợ `--before TEXT --after TEXT` cho mảnh literal ngắn.
- **Khóa cục bộ & WAL phục hồi rõ ràng:** Khóa hệ thống/truyện nằm ở `%TEMP%/nwu_locks_<ws_hash>` (ngoài thư mục đồng bộ Google Drive). Giao dịch nhiều tệp ghi WAL intent trong `novels/<id>/history/intent_*.json` hoặc `batches/<id>/history/intent_*.json` trước lần `os.replace()` đầu tiên. **Lệnh chỉ đọc không tự chạy recovery**; khi có intent dang dở, lệnh ghi dừng với `WAL_PENDING` cho tới khi kiểm quyền ghi gốc và chạy `batch recover --novel <id> --intent <filename>`.
- **Cờ xem trước / dry-run theo đúng parser (không đoán chéo):**
  - `--dry-run`: **chỉ** có ở `batch clean-source` và `batch migrate-novel`.
  - `--check-only`: dùng cho `batch init-novel`, `batch split-source`, `batch reduce-staging`, `batch w3-next`, `patch term|relation|apply-reader|bulk-replace`, và `integrity upgrade-zip`.
  - **Xem trước mặc định, ghi cần `--apply`:** `publish map`, `publish push`, `publish edit`, `publish admin`. (Không có cờ `--dry-run` ở `publish`.)
  - **Chỉ đọc mặc định:** `batch probe-source`, `batch resume`, `batch glossary-query`, `batch term-locus-delta`, `integrity validate-w3-chunk`, `integrity sha256`, `diagnose`, `crawl doctor`, `publish admin doctor`.
- **Mã thoát chuẩn:** `0` (`OK/PASS/NOOP`) · `2` (`USAGE/SCHEMA_ERROR`) · `3` (`GATE_BLOCKED`: `BODY_MISSING`, `RAW0` tiếng Trung/lệch chương, note hỏng) · `4` (`LOCK_BUSY` / pending upgrade swap journal) · `5` (`CONFLICT`: sai `before_sha`, `WAL_PENDING`, lệch nền W4, tràn phạm vi, đè tệp đã tồn tại) · `6` (`IO/ENCODING`: thiếu tệp, lỗi `GB18030 -> UTF-8`/`\ufffd`, sai readback SHA).

---

## 1. `batch` (`workflow/helpers/batch.py`) — Khởi tạo, nguồn, vòng đời lô, W3 Direct & W4

| Lệnh | Cờ chính | Hành vi & kiểm soát |
|---|---|---|
| `init-novel` | `--novel <id> [--title <str>] [--primary-genre <slug>] [--secondary-mixin <slug> ...] [--publish-format <hako_txt\|plain_txt\|markdown\|epub\|custom>] [--reader-format <txt\|markdown\|epub>] [--source-input-format <txt\|epub\|docx\|md\|pdf\|other>] [--pin-primary-source --primary-source-file <path>] [--check-only] [--register-local]` | Khởi tạo `novels/<id>/` một lần từ `_template` (từ chối ghi đè truyện đã có; `--check-only` chỉ đọc trả triage). Không còn cờ chọn app dịch ngoài. `--pin-primary-source` sao chép vào `SOURCE/ORIGINAL/`, so SHA-256 rồi ghim `PINNED_PRIMARY`. `NOVEL_PROFILE.json` hỗ trợ trường tùy chọn `lifecycle_status` (`active\|completed\|archived`). |
| `probe-source` | `--source <file> [--source-encoding <enc>] [--novel <id>] [--chapters <expr>] [--full \| --summary]` | Soi nguồn chỉ đọc (**tóm tắt mặc định**; thêm `--full` để in đủ danh sách chương >100 mục và mọi mẫu ranh quyển; `--summary` là cờ tương thích không đổi hành vi): UTF-8/GB18030 không mất chữ, EOL/CRLF/`trailing_eol`/`zero_blank_lines`/`compact`/`preserve`, số chương, trùng số chương, dòng rác, mẫu 2-in-1, `volume_stats`, ranh quyển nghi vấn (~5 dòng trước/sau). Tôn trọng `POSTED_CLEAN_GUARD` theo ấn bản. |
| `convert-source` | `--input <file> --out <txt_file> [--format <auto\|epub\|docx\|md\|txt>]` | Chuyển `.epub`/`.docx`/`.md`/`.txt` sang `.txt` UTF-8 LF trong `SOURCE/` hoặc `staging/`, không đè `SOURCE/ORIGINAL/` hay `SOURCE/WITNESSES/`. |
| `split-source` | `--source <file> [--novel <id>] [--source-encoding <enc>] (--range <expr> --out <file> \| --out-dir <dir> [--chapters-per-part 100] [--max-part-mb 8.0]) [--check-only]` | Tách nguồn ngoại tuyến không mở lô: trích đúng dải `--range --out` (tách riêng lời mở đầu trước tiêu đề đầu tiên, báo `excluded_preamble_bytes`) hoặc chia phần kèm `source_parts_manifest.json`. |
| `clean-source` | `--novel <id> --source <file> [--edition <id>] [--source-encoding <enc>] [--allow-above-posted-only] [--dry-run] [--apply --plan-sha <64-hex> --out <file>]` | Làm sạch dòng rác/watermark theo `effective_config`. `--dry-run` trả `plan_sha256` và danh sách dòng xóa; `--apply` bắt buộc khớp `--plan-sha` và ghi sang tệp mới trong `SOURCE/CORRECTED/`. |
| `scan-adoption-inputs` | `--paths <path ...>` | Quét chỉ đọc tài liệu có sẵn khi tiếp quản truyện, phân loại `ADOPT \| CONFLICT_REVIEW \| QUARANTINE_REFERENCE \| DISCARD_NOISE` (tách riêng bản nháp chưa đăng với chương đã đăng). |
| `preset-list` | *(chỉ cờ toàn cục)* | Liệt kê preset thể loại trong `presets/genres/`. |
| `parse-range` / `estimate` | `parse-range --expr <str>` · `estimate --novel <id> --source <file>` | Chuẩn hóa cú pháp dải chương -> `C<start>_<end>`; ước lượng heuristic ký tự/token nguồn (không phải số đo thanh toán). |
| `start` | `--novel ID --range 1-3 [--edition ID]` | Tạo thư mục đợt mới (không ghi `w3_lane`/`w3_adapter`). Đã có đợt thì mở bằng `resume`. |
| `resume` | `--novel ID [--batch BID] [--verbose]` | Xem tiến độ và nợ WAL, việc đã giao/dở, cảnh báo và tệp chưa record. Với `--json`, trả gọn `user_prefs` chỉ gồm `address_style` và `language_proficiency` (đọc được `lang_proficiency` cũ, không ghi lại cấu hình). `--verbose` để mở chi tiết mảng `chunks`. |
| `recover` | `--novel <id> --intent <filename>` | Phục hồi tường minh đúng 1 WAL intent đang treo sau khi đã xác minh quyền ghi gốc: hoàn tất nếu mọi đích khớp `after_sha`, hoặc hoàn nguyên về `before_sha` nếu ghi dở (chặn nếu tệp đã bị sửa ngoài luồng). |
| `close` | `--novel ID --batch ID [--completed preparation\|draft\|reader] [--keep-staging]` | Main rà W6 trước khi đóng. Sau khi commit và đọc lại thành công, tự dọn phần tạm tái tạo được của chính lô đó (trừ khi có `--keep-staging`, đóng lỗi, lô đã `CLOSED` hoặc `preparation`/`draft`). Giữ `*HANDOFF*`, `sample_guidance*`, `W1_NOTES.md`, báo cáo duy nhất, newterms chưa tiêu hóa, metadata Drive và tệp không nhận diện; không đi theo symlink/junction/hardlink. Trả `staging_cleaned_files` và `staging_cleaned_bytes`. |
| `check-source` | `--novel ID --batch ID --source FILE --build-map [--title-only 2] [--exclude-chapters 3 --reason TEXT]` | So đúng chương, giữ EOL/dòng trống theo hợp đồng, chỉ xác nhận tiêu đề trống khi có căn cứ. Ghi bản đồ cùng nguồn sạch. Nguồn sạch, khớp dải, không xóa và đã giao W1+W2 -> báo rồi đi tiếp; chỉ giao W1 -> dừng đúng đó. |
| `pending-terms` | `--novel <id> --batch <id> --source-clean <file> --out <staging_json>` | Tìm ứng viên cụm CJK lặp chưa có trong `MASTER_GLOSSARY.json` (che longest-match + lọc stopword) với số lần, số chương và tối đa năm chương ví dụ. |
| `glossary-query` | `--novel <id> [--batch B] [--chapters EXPR] [--edition E] [--draft] [--history] [--offset N] [--query <str>] [--category <str>] [--text-file <path>] [--expected-authority-sha <hex>] [--scope <all\|global\|contextual>] [--limit 50] [--cursor <token:offset>]` | Tra cứu chỉ đọc `MASTER_GLOSSARY.json` + `NEGATIVE_KEEP.jsonl` có phân trang cursor ghim theo SHA tri thức. Với `--batch` cần `--query TEXT`. Tra lịch sử dùng `--history --chapters RANGE --query TEXT`, bỏ `--batch` và `--draft`. |
| `term-locus-delta` | `--novel <id> --batch <id> --old-pattern <p> [...] --candidate-pattern <p> [...] [--max-evidence 50]` | So tập vị trí `(chapter, line, start_col, end_col)` trên `SOURCE_CLEAN.txt` khi gộp alias hoặc đổi gốc thuật ngữ (`safe_exact_equivalence`). |
| `slice-window` | `--novel <id> --batch <id> --chapters <expr> --mode <w2-source\|w4-semantic\|w4-native\|w4-verify> --out-dir <new_dir_in_staging> [--lines <expr>] [--draft-sha <sha>] [--radar <jsonl>] [--debug-json]` | Mặc định cấp `read_parts` (`out` trỏ tới phần đọc đầu tiên; bật `--debug-json` tùy chọn mới xuất `window.json` đầy đủ và `out` trỏ tới tệp JSON). `w4-semantic` lấy `staging/W4.txt` kèm `protected` và lát `--radar` lọc theo chương (tín hiệu toàn cục chỉ đưa Main một lần). `w4-native` chỉ đọc đích. `w4-verify` **bắt buộc** 1 chương (`--chapters N`), `--lines 101,120` (dòng vật lý trên nháp) và `--draft-sha <sha>` từ cửa sổ `w4-native` (±2 dòng khi khớp cấu trúc, ±5 khi lệch). |
| `reduce-staging` | `--novel <id> --batch <id> --stage <w2\|w4\|w4-qa> --inputs <file ...> [--out <staging_jsonl>] [--check-only] [--emit-2b-packs]` | Gom đầu ra JSONL không làm rơi mục; ở `w2` kiểm danh tính `(gói, qa_id, source)` theo hàng đề xuất gốc và đánh dấu mâu thuẫn vào `resolve_first`. `--emit-2b-packs` chia gói theo byte thực (~40 gốc trong 35 KB), giữ tên đã khóa và các nghĩa. `needs_research_rows` chỉ các dòng cần tra web. |
| `migrate-novel` | `--novel ID (--dry-run \| --apply) [--patch-file FILE] [--clean-config [--include-user-prefs]]` | Chỉ cho truyện v1 được chọn (hoặc dọn khóa cũ). `--patch-file` nhận khóa JSON `terms`, `relations`, `canon_style`, `domain_errors`, `profile_notes` — **3 khóa văn bản thay toàn bộ tệp/trường** (bỏ khóa không đổi; đối chiếu toàn văn cũ với bản dự kiến giữ ngoại lệ vì preview chỉ trả byte/issues; chỉ áp cùng tệp đã xem khi 0 lỗi). Trong `terms[]`, chọn mục bằng `canonical_id`. Bỏ khóa không đổi. Nếu sửa `uses` hoặc `senses`, gửi trọn danh sách sau sửa, kể cả ngoại lệ cũ. Gửi `[]` sẽ xóa danh sách. `--clean-config` chạy độc lập với đổi Master v2: so diff, sao lưu rồi gỡ khóa đã nghỉ (`default_w3_lane`, `default_w3_adapter`, `w3_lane`, `w3_adapter`, `no_ask_lane`) đúng cấp profile (`--include-user-prefs` thêm `user_config/USER_PREFERENCES.json`). `REVIEW` nghĩa là cần QA độc lập. |
| `w3-next` | `--novel <id> --batch <id> --chunk-id <id> --chapters <expr> [--lines <start> <end>] [--check-only] [--reissue] [--same-worker-prev ID]` | Khi đủ đầu vào, cấp trước 2–3 khối liền nhau, cùng người, phiên và brief. Dịch tuần tự. Khối đầu bỏ `--same-worker-prev`. Khối sau trỏ `--same-worker-prev ID` đến khối ngay trước đang giao. Nếu đã ghi nhận, dùng đuôi thật. Đổi người hoặc mất mạch thì cấp lại phần thiếu bằng `--reissue` (không kèm `--same-worker-prev`) rồi kiểm biên. Sinh `staging/w3_chunks/brief_<sha16>.md` và `<chunk>_<hex>/input.md` kèm đuôi, thẻ vai, điều kiện thuật ngữ và hướng quan hệ đúng chương. |
| `w3-record` | `--novel <id> --batch <id> --chunk-id <id> --output <file> [--newterms <tsv>]` | Chạy `validate-w3-chunk` (chặn nhãn biên tập xác định ở tiêu đề & thân hiển thị) và ghi nhận `status: "validated"` + `output_sha256` + `newterms`/`warnings` vào `BATCH_STATE.json`. |
| `begin-w4` | `--novel <id> --batch <id> [--chapters <expr>] [--reopen]` | Mở nháp `staging/W4.txt` + `staging/W4.json` từ nền thật (`Reader_CURRENT.txt` nếu có, hoặc `RAW0.txt` ở lần soát đầu). Trả luôn `handoff_files`, `w3_newterms_summary` theo loại và câu hỏi chưa chốt từ bàn giao. `--reopen` lưu nháp cũ sang `staging/interrupted_<hex>/` khi nền đổi. |
| `render-report` | `--json --novel N --batch B [--report-notes FILE --out-dir NEW_DIR]` | Sau QA, liệt kê khóa ròng hoặc truyền cả hai cờ cuối trong staging lô, ngoài gói QA. JSON gồm `basis_sha` + `candidate_sha`, `notes[]` (`chapter_id, before_line, after_line, group, reason`), `group_notes[]` (`before, after, group, reason`) cho ≥5 sửa cơ học y hệt cùng điều kiện. Không chồng khóa. Bổ sung `missing_keys` rồi xuất mới. Không đổi mốc hay nhận Reader. |
| `build-review-pkg` | `--novel <id> --batch <id> [--chapters EXPR] --out-dir <new_dir_in_staging> [--delta-from <sha>] [--full-scenes] [--keep <json_file>] [--debug-json]` | So diff thực giữa nền trước W4 và `staging/W4.txt` cộng `--keep` (`{chapter_id, line}`), xuất **`read_parts`** trung lập (render phẳng giữ ±2 dòng đích không trắng, bỏ lặp tọa độ đã hiện trong After/KEEP; term đơn nghĩa 1 dòng; mỗi họ 1 nhóm chủ theo chương đầu trong `pairs`, lát bỏ chủ trả `unassigned_remaining_in_batch`) + `w4_diff_report.md` (`--debug-json` tùy chọn). Một `review_mark` trượt trong `staging/W4.json` cho gói Full/Delta đủ phạm vi (không đổi khi `--chapters`/`--debug-json`). **`--delta-from <sha>` nhận SHA gói đủ phạm vi gần nhất, bắt buộc KHÔNG truyền `--chapters`**, chỉ phát lại họ đổi/chạm lại/mở lại/hoàn nguyên thành **1 gói** giao 1 người mới/nhóm; sai mốc/nền trả `REVIEW_CONFLICT`. |
| `accept-w4` | `--novel ID --batch ID --accept SHA256` | Nhận đúng SHA, nguồn, phạm vi sau QA và chốt. Chặn nhãn biên tập/OCR trên toàn bản trước WAL. Đổi sau mốc QA trả `diff_report` mới. |

---

## 2. `integrity` (`workflow/helpers/integrity.py`) — Kiểm W2, nhận `RAW0`, ghép W3 & nâng cấp Core

| Lệnh | Cờ chính | Hành vi & kiểm soát |
|---|---|---|
| `verify-w2-delivery` | `--novel N --batch B` | Sạch trả `OK`. Có nợ mềm trả `OK_WITH_WARNINGS`, `warning_count` và `warnings` (vẫn rc 0, W3). Đọc cả cảnh báo từng patch. Xử lý hoặc báo nợ. Nếu sửa, kiểm lại trước khi giao khối. Kiểm đầu vào W2 cho Direct từ Master v2 (không đòi thư mục giao ngoài): kiểm nguồn, dải, edition, Master, CAST, CANON và nợ cũ; trả `w2_verified`, báo `expired_scope_hits` (từ terms và CAST gốc đúng edition/chương trước lọc) ngoài `w2_verified`. |
| `validate-w3-chunk` | `--novel <id> --batch <id> --chunk-id <id> (--output <file> or --candidate-file PATH/-) [--newterms <tsv>]` | Kiểm chỉ đọc một khối Direct: đầu vào chưa đổi, UTF-8 sạch, tiêu đề/thân, `newterms` (3 cột), **chặn nhãn biên tập xác định** (tiêu đề & thân trước bóc ngoặc), tín hiệu hình thức (khoảng đoạn, chấm kéo dài, ngoặc/thoại lồng, dấu câu treo, ký hiệu chen từ, hai lượt thoại dính). |
| `merge-w3-direct` | `--novel <id> --batch <id>` | Kiểm toàn bộ `w3_chunks` đã `validated`, phủ kín đúng thứ tự `active_chapters` (gồm phần tách dòng), ghép thành `staging/merged_<sha16>.txt`, giữ trường `check` của `staging/w3_newterms_merged.json` và ghim `w3_merged_sha`. |
| `intake-raw0` | `--novel <id> --batch <id> --raw0 <file> [--origin <w3_direct\|manual>]` | Nhận bản ghép W3 khớp `w3_merged_sha`, chặn nhãn biên tập xác định. Giữ nguyên xuất xứ. Với `manual`, báo rõ số nhãn và tọa độ kể cả khi `NOOP` để sửa ở W4. Kiểm lô/edition/nguồn, UTF-8, thứ tự, thân, `TITLE_ONLY`, ngôn ngữ và spacing. Cùng byte & đúng nguồn trả `NOOP`; khác byte bị từ chối. Gắn bất biến `RAW0.txt`, giữ nguyên `Reader_CURRENT.txt`. |
| `sha256` | `--file <path> [--expect <hex>]` | Tính hoặc đối chiếu SHA-256 tệp (exit `6` nếu sai). |
| `upgrade-zip` (`nwu.py upgrade`) | `--latest or --zip <path> [--base-dir <clean_dir>] [--allow-retire] [--check-only]` | Nâng cấp Core tại chỗ từ Release ZIP chính thức theo `SYSTEM_VERSIONS.json`, giữ nguyên `novels/` (trừ `_template`), `user_config/` và tùy biến cục bộ. Dùng chung `_post_check` sau nhả khóa cho `--latest`, `--zip` và `NOOP` thực (không chạy khi preview/check-reminder). Dọn metadata marker cũ trong lần nâng hợp lệ. |
| `upgrade-recover` | `--patch-id <id>` | Hoàn tất hoặc hoàn nguyên swap journal nâng cấp bị ngắt. |
| `core-hydration-zip` | `--action <build\|extract\|check-live-manifest> [--zip <path>] [--target-dir <dir>] [--live-system-versions <path>]` | Đóng gói, giải nén vào thư mục trống sạch hoặc đối chiếu manifest với `SYSTEM_VERSIONS.json` sống (dùng cho Gemini Tasks / Drive). |

---

## 3. `patch` (`workflow/helpers/guarded_patch.py`)
JSON ≤32 KiB. Muốn đủ dùng `--full-output` ngay từ đầu, không ghi lại. Ghi chú term >300 ký tự chỉ cảnh báo. Áp dụng cả khi thiếu `--json`. `patch term --check-only` trả `before_diff` theo ID. `absent` khác `value: null`.

- **`term`:** `--novel ID (--add | --update) --source TEXT --target TEXT` (`--check-only` xem trước). `--canonical-id` chọn đồng hình; `--stdin` nhận object/array UTF-8; `--patch-file` nhận JSON/JSONL (`op`: `add`/`update`). Áp thứ tự trong RAM, loại biến thể trùng chính nó, kiểm chủ sở hữu active + alias + hai thứ tự gộp + khôi phục ID + đồng hình + `negative_guards` + nợ cũ + CAST (sai không ghi); cảnh báo đích cũ còn ở `usage_note`, `uses` và mọi đích cũ (phân biệt chỉ đổi hoa thường); nhắc nối khi `[]` thiếu `replace_source_variants`, không tự xóa `remark`. Với QA, lặp `--proposal FILE` cho từng gói gốc để khóa `(pack, qa_id, source)`. Hỗ trợ `--alias` (`--source-variants`), `--category`, `--gender`, `--remark`, `--witness`, `--decision-status`, `--from-chapter`, `--through-chapter`, `--edition-id`, `--sense-id`, `--condition`, `--replace-source-variants`, `--clear-source-variants`. Không yêu cầu `before_sha`/`after_sha`.
  - Ví dụ sửa nghĩa gốc (gửi toàn bộ mảng `senses` không kèm phạm vi):
    `{"op":"update","canonical_id":"T1","senses":[{"sense_id":"S1","meaning":"A Ninh","usage_type":"proper"}]}`
- **`relation`:** `python -B nwu.py patch relation --novel ID --patch-file FILE [--check-only [--id ID]…]`. Trả `before_sha`/`after_sha` (hai lần ghi có khóa riêng). Báo ID rơi/chuyển từng phía, soi `ID ↔ tên ↔ vai` kể cả thêm mới; preview hiện cả hai đầu `ID · nguồn → đích (loại)`, hướng, mốc, trước/sau; lọc bằng `--id`.
  ```json
  {"id":"mentor_1","from":{"triggers":["Ari"]},"to":{"triggers":["Mika"]},"from_ch":1,"through_ch":null,"call":"Captain","condition":"On duty"}
  ```
- **`apply-reader`:** `--novel ID --chapter N --before TEXT --after TEXT` (thêm `--previous`/`--next` cho câu lặp; `--batch ID --draft` trong W4; `--stdin`/`--patch-file` hỗ trợ hunk nhiều dòng, `line` vật lý từ 1, `delete_line`, `confirm_adjacent_duplicate`). Preview và ghi dùng chung kết quả sau ghép; **ghi trực tiếp Reader sau Gate chặn nhãn biên tập xác định trên kết quả sắp ghi ở chương đổi trước commit** (cùng phán quyết ở `--check-only`; cho phép xóa sạch nhãn cũ, không khóa `--draft`); báo tín hiệu có vị trí và `batch_remaining_hits`/`remaining_in_batch` (trên 25 vị trí/họ bản đọc in tổng + 10 mẫu; xem đủ qua `build-review-pkg --debug-json` hoặc quét đúng họ).
- **`bulk-replace`:** `--novel ID --chapters RANGE (--find TEXT --replace TEXT | --rules-file FILE) [--draft] [--regex] [--ignore-case] [--allow-heading-edit]` (`--check-only` xem trước; `--rules-file` khớp trái→phải, cụm dài ưu tiên cụm con, không nối dây chuyền). Dùng chung bộ tín hiệu và chặn nhãn biên tập sau Gate với `apply-reader`.

---

## 4. `radar` (`workflow/helpers/radar.py`) — Quét tín hiệu W4 & dò họ lỗi

| Lệnh | Cờ chính | Hành vi & kiểm soát |
|---|---|---|
| `scan` | `--novel <id> --batch <id> --out <staging_jsonl> [--draft] [--chapters <expr>]` | Quét cơ học lớp 1 trên `Reader_CURRENT.txt` (hoặc `staging/W4.txt` với `--draft`), dùng cùng bộ nhận diện nhãn biên tập xác định. Gom theo chương, thực thể, nghĩa, loại tín hiệu và tình trạng đích. Miễn trừ đúng cụm đích hợp lệ kể cả B/C và `uses[].target` theo cảnh; chặn pattern rỗng/zero-width. Radar sạch **không** thay soát ngữ nghĩa. |
| `sweep-family` | `--novel <id> --batch <id> (--pattern TEXT hoặc --pattern-file JSON) [--out NEW] [--draft] [--chapters <expr>] [--side reader\|source] [--regex] [--limit N] [--offset N]` | Dò họ lỗi hai chiều theo mẫu regex/chuỗi, trả ngữ cảnh và đối chiếu phía còn lại. Vị trí ngoài `--chapters` chỉ tóm tắt để báo, không tự sửa. Tạo tệp đầu ra mới, không ghi đè tệp cũ. |

Trang stdout dùng `text`/`parallel`, JSONL dùng `matched_text` và `source_context_sentences` hoặc `reader_context_sentences` theo chiều. Quét đầu W4 dùng `radar scan --draft`.

---

## 5. `export` (`workflow/helpers/export.py`) — Xuất đúng phạm vi & nhiều định dạng

| Lệnh | Cờ chính | Hành vi & kiểm soát |
|---|---|---|
| `w5-export` | `--novel <id> [--batch <id>] [--edition <id>] [--chapters <expr> \| --hako-range <expr>] [--reader-only \| --publish-only] [--hako-split-chapters <N>] [--use-publish-index] [--publish-format <hako_txt\|plain_txt\|markdown\|epub\|custom>] [--custom-template <json>] [--reader-format <txt\|markdown\|epub>] [--note-mode <keep\|endnotes\|strip>] [--author-notes <auto\|keep\|strip>] [--lang <bcp47>] [--direction <auto\|ltr\|rtl>] [--rtl] --out-dir <new_dir_in_exports> [--out-zip <new_zip_in_exports>]` | Có lô, mỗi đích chọn thư mục con của `exports/` truyện hoặc của đúng lô. Có thể chỉ xuất ZIP mới. Xuất Reader và/hoặc bản đăng vào thư mục trống/mới trong `exports/` (không ghi đè bản cũ). Giữ trọn `hako_txt` chia 20 chương cho người đăng tay. Tôn trọng prefix rỗng, xử lý ngắt cảnh thuần `***` -> `* * *` ở bản xuất được chọn (giữ nguyên văn `****!`). Không nhúng ảnh (chỉ publisher chèn `<img>`). Kiểm `[[note: ...]]` và đọc lại sau ghi. |

---

## 6. `crawl` & Fast Hako (`publish`)

### 6.1 Crawler (`workflow/crawlers/hako.py`)
- `python -B nwu.py crawl doctor --json` — kiểm môi trường trình duyệt tùy chọn (chỉ đọc).
- `python -B nwu.py crawl hako --url <url> --dir <out_dir> [--plan] [--all \| --volumes <expr> \| --range <expr> \| --chapters <expr>] [--update] [--rebuild] [--format <txt\|md\|epub\|all>] [--note-mode <inline\|endnotes\|strip>] [--for-adoption] [--mode <adaptive\|slow\|normal>]` — kéo 3 mirror có resume `crawl_state.json`, không ghi vào nguồn gốc truyện. Mặc định `adaptive` chờ 0,8–1,5 giây khi thiếu header hoặc còn >5. Còn ≤5 hoặc vừa thử lại 429 thì 2,5–4,5 giây. Hết thì chờ theo máy chủ hoặc dừng. Chỉ thử lại một GET khi `Retry-After` hợp lệ ≤120 giây. Dừng khi bị chặn.

### 6.2 Fast Hako (`workflow/publishers/hako.py`) — 4 lệnh, 1 sổ
Chỉ còn **4 lệnh** (`publish map`, `publish push`, `publish edit`, `publish admin`) và **1 sổ** `novels/<ID>/publish/hako_ledger.json` (đọc mềm sổ v1/khóa lạ/pending/deleted; ngừng sinh `last_remote_edits`, `admin_runs`, `remote_deltas`). Các lệnh cũ (`manage`, `sync`, `inspect`, `plan-delete`, `undo`, `export-bundle`, `verify-bundle`) đã gỡ bỏ, không giữ alias. Chạy thẳng khi đích và dải đã rõ (bỏ vòng duyệt `prepared.json`).

**UX URL:** Khi sổ chưa có ID, cần `--series`. Hướng dẫn người dùng **“gửi link trang truyện trên Hako”**. Cờ `--series URL` nhận cả link trang truyện (`/truyen/...`, `/ai-dich/...`, `/sang-tac/...`) lẫn `/action/series/{id}/manage` (tự lấy ID trực tiếp và suy phân mục công khai từ link chương cùng ID trên chính trang đó, không thêm GET).

| Lệnh | Cú pháp | Hành vi |
|---|---|---|
| `publish map` | `python -B nwu.py publish map --novel N [--series URL] [--site URL] [--release-missing EXPR \| [--category convert\|translation\|original] [--chapters EXPR] [--book ID]] [--apply]` | Xem trước mặc định; `--apply` mới ghi mapping chắc chắn vào `hako_ledger.json`. Ghép theo site/series/category/book/ID/số xuất bản/tên NFC/thứ tự; khoanh đúng mục trùng tên, số đặt lại, ngoại truyện hoặc ID xung đột. Giữ đúng host & phân mục URL. Chỉ map và tạo tập đầu nhận trang trống có neo tạo đúng truyện. Không đoán chuyên mục. |
| `publish push` | `python -B nwu.py publish push --novel N [--series URL] --chapters EXPR [--book ID] [--books MAP \| --books-file FILE] [--file PATH \| --batch BID] [--edition E] [--images FILE] [--repost] [--apply]` | Chỉ định tập mặc định bằng `--book` hoặc ánh xạ đủ các chương. Xem trước mặc định; `--apply` mới đăng. Nhận Reader/PUBLISH hoặc tệp Hako TXT (`*** ` theo định dạng xuất). Xếp liên tục từng tập, gom 1–20 chương chữ thuần `<=5.000.000` B (tính cả đầu đề, separator, LF). Đóng cụm trước HTML, ảnh, note hoặc dòng thân bắt đầu `***`, tạo lẻ tại `/action/chapter/store` rồi gom tiếp. Tự giải quyết ảnh được phép trước khi dựng HTML. Không tự tạo tập thiếu. |
| `publish edit` | `python -B nwu.py publish edit --novel N [--series URL] (--id ID [--before TEXT --after TEXT [--replace-all]] [--left TEXT] [--right TEXT] [--title STR] [--note-id ID (--attach TEXT \| --detach)] [--image SRC] [--replace-url URL] [--allow-image-change] \| --id ID --images-file FILE --allow-image-change \| --edits-file FILE) [--reason STR] [--apply]` | Xem trước mặc định; `--apply` mới ghi. Đọc editor trước khi sửa. Giữ nguyên phần ngoài phạm vi. Không đổi thì không POST. `--replace-all` thay mọi lần xuất hiện trong chương trong 1 lượt (không dùng chung `--left`/`--right`). `--edits-file` nhận mảng JSON nhiều chương (`[{"chapter":156,"edits":[{"before":"...","after":"...","replace_all":true,"if_present":true}]}]` hoặc `"id"`): chạy gọn 1 phiên trình duyệt, mỗi chương tối đa `1 GET + 1 POST` (không gộp đổi ảnh/note, cấm trùng ID). Khóa dãy `<img>` và neo note mặc định; chèn ảnh đầu/cuối dùng `--left=""` hoặc `--right=""`. Preview từ span thật (kể cả chuỗi sửa), có mẫu ngữ cảnh, tiếng lặp và số hit ẩn, không thêm HTTP. Chặn nhãn biên tập trong tiêu đề, thân và note sắp gửi. |
| `publish admin` | `python -B nwu.py publish admin <op> [--novel N] [--series URL] [--id ID \| --ids ID,ID,... \| --chapters EXPR] [--book ID] [--title STR] [--content TEXT] [--note-id ID] [--order LIST] [--destination ID] [--reason STR] [--apply] [--json]` | `op` gồm: `doctor`, `delete`, `create-book`, `rename-book`, `delete-book`, `note-create`, `note-edit`, `note-delete`, `order-books`, `order-chapters`, `move`. Chỉ `move` nhận `--ids` hoặc `--chapters`. `doctor --json` kiểm cục bộ Playwright, hồ sơ trình duyệt, máy chủ, nhịp gửi và trạng thái ImgBB. Không gọi mạng hay in khóa (xem §6.3). `delete` phân biệt yêu cầu đang chờ điều hành viên với đã xóa. Rename giữ nguyên giá trị trường `download`. Note cần `chapter_id` và gắn đúng `note_id` (gỡ neo trước xóa note). |

- Chia tập bằng `--books 249=49794,250-252=49795` hoặc `--books-file FILE` (JSON UTF-8). Chỉ ánh xạ chương trong `--chapters` của lần gửi này, không chồng dải. Gửi bù riêng 33–34 cùng tập thì dùng `--chapters 33-34 --book ID`. Trên Hako, riêng dòng toàn dấu sao thành `* * *`. Tách ngoặc cong dính trong thân bài.
- `batch_queue` cần đối chiếu ngay rồi chờ 2/3/5 giây nếu thiếu trước khi gửi tiếp. `map --apply` chốt riêng từng gói đủ. Chỉ khi đã xác nhận mất job, xem trước `publish map --novel N --release-missing 21-40`. Thêm `--apply` để gỡ trọn gói vắng hoàn toàn. Không POST. Job có thể đến muộn nên kiểm lại trước khi đăng bù.
- `publish admin move --novel N --destination BOOK --ids 101,102` nhận 1–500 ID khác nhau, hoặc dùng riêng `--id` hay `--chapters EXPR` nếu sổ khớp web. Kiểm đủ mọi ID đã tới đích.
- `publish edit --id ID --images-file FILE --allow-image-change` nhận bản đồ ảnh của đúng một số chương theo thứ tự neo. Không ghép sửa chữ. Đọc lại editor sau POST. Đổi tên qua `--edits-file` với `[{"id":"123","title":"Tên chương đã sửa"}]`.

- **HTTP, hậu kiểm & nhịp gửi:** Push đồng bộ chuẩn `2(B+C)+2` lượt; sửa chữ ở `n` chương đã khớp ID dùng `2n` lượt nếu đều có thay đổi. Với `--images-file`, đọc lại editor thêm 1 GET sau POST. **Hậu kiểm `push`:** đọc `manage` ngay rồi chờ **2/3/5s** chỉ khi thiếu tương thích (tối đa 1 lần đọc mục lục/lượt), đối đủ trên cùng `pending`/`prior_ids` trước kết sổ; xung đột dừng, thiếu giữ `pending` để `publish map` đối chiếu — không phát lại POST. `pacing: adaptive` mặc định dùng `monotonic`, tái neo khi hết hạn, `remaining` tăng hoặc `limit` đổi, ưu tiên `reset` thật, bảo toàn `fixed`; **GET 429 thử lại tối đa 1 lần** với `Retry-After <= 120`s (`>120`s báo mốc nối, không cắt xuống 120, không giữ khóa khi chờ).
- **Lỗi & bảo mật:** Nhận redirect login cùng site (`HAKO_AUTH`) trước kiểm 200; escape text mới một lần (`A & B`, `[Hệ thống]`); kiểm đủ dãy note & ảnh khi sửa; chỉ đăng lại sau xác minh xóa và có yêu cầu đăng lại rõ.

### 6.3 Ảnh minh họa & ImgBB (§5.4)
- **Thứ tự lấy link trong `publish push` / `publish edit --allow-image-change`:**
  1. URL HTTPS trực tiếp đã dán, HTML hoặc tệp được giao (gồm `LINK_ANH_IMGBB*.txt`, R2, host khác) — không cần khóa.
  2. Nhánh `"image_urls"` trong `novels/<ID>/publish/hako_ledger.json` tra theo SHA-256 đúng byte ảnh (`{ "<sha256>": { "url": "https://i.ibb.co/...", "file": "assets/...", "uploaded_at": "..." } }`).
  3. Tệp đã chọn trong `novels/<ID>/assets/` tải lên riêng qua stdlib `urllib.request` + `base64` (`POST https://api.imgbb.com/1/upload`, `key` + `image` trong **thân POST**, tuyệt đối không gắn vào URL, CLI, stdout/stderr, traceback, log, sổ hoặc bản phát hành). Ghi URL hợp lệ ngay từng ảnh dưới khóa ghi.
- **Khóa ImgBB:** Tra biến môi trường `IMGBB_API_KEY` trước, sau đó `user_config/hako_config.json["imgbb_api_key"]`. Giữ `_FORBIDDEN_SECRET_KEYS` cho thông tin đăng nhập Hako. Kiểm cấu hình bằng `publish admin doctor --json`. So `browser_profile_id` giữa hai kho. Cấm mở, in hoặc giao `user_config/hako_config.json` cho worker. Chỉ đọc các trường chẩn đoán như `base_url`, `pacing` và `imgbb_configured`.
- **Khi `IMGBB_KEY_MISSING`:** chỉ hỏi khi cần tải ảnh cục bộ chưa có link:
  > “1. Đăng nhập [ImgBB](https://imgbb.com). 2. Vào [trang API](https://api.imgbb.com), bấm **Get API key**. Bạn có thể dán khóa vào cuộc trò chuyện riêng này để mình lưu giúp và đăng tiếp. Hoặc tự tải ảnh lên ImgBB rồi gửi link trực tiếp.”
  Ưu tiên ô nhập bí mật khi host hỗ trợ. Khi được nhờ lưu, dùng helper ghép kín `imgbb_api_key` qua `_common.atomic_write_json` và kiểm lại bằng doctor; hỏng JSON/lỗi ghi thì giữ bản cũ. Thành công chỉ báo **“Đã lưu khóa ImgBB”**, không in ngược khóa hay cấu hình.
- **Khi `IMGBB_UPLOAD_FAILED`:** nêu rõ chương/ảnh còn thiếu và đề xuất link tay; không coi lỗi mạng là thiếu khóa, không đăng thiếu ảnh. Endpoint nội bộ `/action/chapter/batch-store` cấm `<img>` (không phải lệnh CLI); chương có ảnh tạo lẻ tại `/action/chapter/store`, chèn `<img src="...">` đúng neo **Sau đoạn → Trước đoạn**.
- **Ranh giới W5:** `export.py`, `Reader_CURRENT.txt` và `w5-export` không nhúng ảnh.

---

## Lệnh theo tình huống

- `python -B nwu.py batch init-novel --novel demo --title Demo`
- `python -B nwu.py batch probe-source --novel demo --source novels/demo/SOURCE/ORIGINAL/book.txt --full`
- `python -B nwu.py batch clean-source --novel demo --source novels/demo/SOURCE/ORIGINAL/book.txt --dry-run`
- `python -B nwu.py batch check-source --novel demo --batch C1_2 --source novels/demo/SOURCE/ORIGINAL/book.txt --build-map`
- `python -B nwu.py patch term --novel demo --add --source 阿宁 --target "A Ninh Nhi" --category entity.character --check-only`
- `python -B nwu.py integrity verify-w2-delivery --novel demo --batch C1_2`
- `python -B nwu.py batch w3-next --novel demo --batch C1_2 --chunk-id a --chapters 1`
- `python -B nwu.py integrity intake-raw0 --novel demo --batch C1_2 --raw0 <merged-path>`
- `python -B nwu.py batch slice-window --novel demo --batch C1_2 --mode w4-verify --chapters 1 --lines 101,120 --draft-sha <sha> --out-dir novels/demo/batches/C1_2/staging/verify1` *(thêm `--debug-json` nếu cần `window.json`)*
- `python -B nwu.py batch build-review-pkg --novel demo --batch C1_2 --out-dir novels/demo/batches/C1_2/staging/review1`
- `python -B nwu.py batch build-review-pkg --novel demo --batch C1_2 --delta-from <sha> --out-dir novels/demo/batches/C1_2/staging/delta1` *(không truyền `--chapters` khi dùng `--delta-from`)*
- `python -B nwu.py patch apply-reader --novel demo --chapter 1 --before "Anh gật đầu." --after "Anh lắc đầu." --check-only`
- `python -B nwu.py export w5-export --novel demo --chapters 1-2 --reader-only --out-dir novels/demo/exports/book`
- `python -B nwu.py publish map --novel demo --series https://docln.sbs/ai-dich/12345-demo` *(cũng nhận `/truyen/...`, `/sang-tac/...`, hoặc `/action/series/12345/manage`)*
- `python -B nwu.py publish push --novel demo --series https://docln.sbs/truyen/12345-demo --chapters 150-169 --book 6789 --file novels/demo/exports/hako/part1.txt --apply`
- `python -B nwu.py publish edit --novel demo --series https://docln.sbs/truyen/12345-demo --id 71 --before "cũ" --after "mới" --apply`
- `python -B nwu.py publish admin doctor`
- `python -B nwu.py publish admin delete --novel demo --series 12345 --id 71 --apply`

### Phép chiếu Master v2 & kiểm sau W4

- **Một phép chiếu dùng chung** (`workflow/helpers/terms.py`) cho W2, Direct và W4: chọn theo ấn bản/mốc, dấu hiệu cảnh, đuôi trước, hai đầu, narrator, pin (còn hạn), aliases và `uses`. Không còn cơ chế `linked` tự mang hết remark hay `len(data)<=4096` tự cấp mọi cạnh. Lọc nhật ký thuần ở bản cấp worker, giữ điều kiện nghề, không sửa Master cũ.
- Main giao từng `review_groups` theo `chapters` và `read_parts` cùng `candidate_sha` (mỗi nhóm một người mới trong trần AGENTS, không giới hạn tổng, không Lead; `oversized_chapter` riêng). Mốc gói không chứng minh đã đọc. Sai SHA: báo lý do, dựng Full.
- Đầu phiên có quyền ghi, chạy `upgrade --check-reminder --json` một lần trừ khi đang nâng cấp. `hydrate --json` đối chiếu manifest sống độc lập.
