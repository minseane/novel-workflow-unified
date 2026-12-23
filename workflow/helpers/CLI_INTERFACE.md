# NWU Python CLI Interface & Exit-Code Contract

batch probe-source --source FILE --novel ID --chapters 1,3 kiểm profile trước lô. check-source chỉ ghi với --build-map. radar sweep-family --side reader hỗ trợ --regex --limit --offset. W5 --use-publish-index chỉ đổi nhãn xuất local đã xác nhận. Hoàn tác từ xa thuộc manage op undo khi có quyền.

PowerShell 5.1 ưu tiên tệp UTF-8 và `--patch-file` nếu có, hoặc dùng here-string với `python -X utf8 -B -`. Nếu shell con chưa dùng UTF-8, đặt `$OutputEncoding = [Text.UTF8Encoding]::new($false)` trước khi truyền chữ và kiểm `$LASTEXITCODE` ngay sau mỗi lệnh ngoài.

Trong window.json, số trong terms là chỉ mục từ 0 vào shared_terms của cùng gói. Đọc cả mục dùng chung theo thứ tự của chương.


Chạy qua launcher gốc `python -B nwu.py <group> [args...]` (hoặc gọi trực tiếp `python -B workflow/helpers/<helper>.py --help`). Nhóm lệnh hỗ trợ: `batch`, `integrity`, `patch`, `export`, `radar`, `crawl`, `publish`, `upgrade` (gọi `integrity upgrade-zip`), `diagnose` (chỉ đọc, 0 ghi), `--version`.

## Quy ước chung

- **Cờ toàn cục:** Mọi helper nhận `--workspace <path>` (mặc định gốc NWU) và `--json` (xuất UTF-8 JSON ra stdout, chẩn đoán ra stderr).
- **Không truyền văn bản chương qua đối số CLI:** Đưa payload qua tệp UTF-8 (`--source`, `--patch-file`, `--pattern-file`, `--keep`, `--out`).
- **Khóa cục bộ & WAL phục hồi rõ ràng:** Khóa hệ thống/truyện nằm ở `%TEMP%/nwu_locks_<ws_hash>` (ngoài thư mục đồng bộ Google Drive). Giao dịch nhiều tệp ghi WAL intent trong `novels/<id>/history/intent_*.json` hoặc `batches/<id>/history/intent_*.json` trước lần `os.replace()` đầu tiên. **Lệnh chỉ đọc không tự chạy recovery**; khi có intent dang dở, lệnh ghi dừng với `WAL_PENDING` cho tới khi kiểm quyền ghi gốc và chạy `batch recover --novel <id> --intent <filename>`.
- **Mã thoát chuẩn:** `0` (`OK/PASS/NOOP`) · `2` (`USAGE/SCHEMA_ERROR`) · `3` (`GATE_BLOCKED`: `BODY_MISSING`, `RAW0` tiếng Trung/lệch chương, note hỏng) · `4` (`LOCK_BUSY` / pending upgrade swap journal) · `5` (`CONFLICT`: sai `before_sha`, `WAL_PENDING`, lệch nền W4, tràn phạm vi, đè tệp đã tồn tại) · `6` (`IO/ENCODING`: thiếu tệp, lỗi `GB18030 -> UTF-8`/`\ufffd`, sai readback SHA).

---

## 1. `batch` (`workflow/helpers/batch.py`) — Khởi tạo, nguồn, vòng đời lô, W3 Direct & W4

| Lệnh | Cờ chính (đúng theo parser hiện hành) | Hành vi & kiểm soát |
|---|---|---|
| `init-novel` | `--novel <id> [--title <str>] [--primary-genre <slug>] [--secondary-mixin <slug> ...] [--default-w3-lane <external_tbl\|external_adapter\|agent_direct>] [--default-w3-adapter <tbl\|ainiee\|linguagacha\|galtransl\|generic_csv_md\|custom\|agent_direct>] [--publish-format <hako_txt\|plain_txt\|markdown\|epub\|custom>] [--reader-format <txt\|markdown\|epub>] [--source-input-format <txt\|epub\|docx\|md\|pdf\|other>] [--pin-primary-source --primary-source-file <path>] [--check-only] [--register-local]` | Khởi tạo `novels/<id>/` một lần từ `_template` (từ chối ghi đè truyện đã có; `--check-only` chỉ đọc trả triage). `--pin-primary-source` sao chép vào SOURCE/ORIGINAL, so SHA-256 rồi ghim `PINNED_PRIMARY`. |
| `probe-source` | `--source <file> [--source-encoding <enc>] [--novel <id>] [--summary]` | Soi nguồn chỉ đọc (UTF-8/GB18030 không mất chữ, EOL, số chương, trùng số chương, dòng rác, mẫu 2-in-1, `volume_stats`). |
| `convert-source` | `--input <file> --out <txt_file> [--format <auto\|epub\|docx\|md\|txt>]` | Chuyển `.epub`/`.docx`/`.md`/`.txt` sang `.txt` UTF-8 LF trong `SOURCE/` hoặc `staging/`, không đè `SOURCE/ORIGINAL/` hay `SOURCE/WITNESSES/`. |
| `split-source` | `--source <file> [--novel <id>] [--source-encoding <enc>] (--range <expr> --out <file> \| --out-dir <dir> [--chapters-per-part 100] [--max-part-mb 8.0]) [--check-only]` | Tách nguồn ngoại tuyến không mở lô: trích đúng dải `--range --out` (tách riêng lời mở đầu trước tiêu đề đầu tiên, báo `excluded_preamble_bytes`) hoặc chia phần kèm `source_parts_manifest.json`. |
| `clean-source` | `--novel <id> --source <file> [--edition <id>] [--source-encoding <enc>] [--dry-run] [--apply --plan-sha <64-hex> --out <file>]` | Làm sạch dòng rác/watermark theo `effective_config`. `--dry-run` trả `plan_sha256` và danh sách dòng xóa; `--apply` bắt buộc khớp `--plan-sha` và ghi sang tệp mới trong `SOURCE/CORRECTED/`. |
| `scan-adoption-inputs` | `--paths <path ...>` | Quét chỉ đọc tài liệu có sẵn khi tiếp quản truyện, phân loại `ADOPT \| CONFLICT_REVIEW \| QUARANTINE_REFERENCE \| DISCARD_NOISE` (tách riêng bản nháp chưa đăng với chương đã đăng). |
| `preset-list` | *(chỉ cờ toàn cục)* | Liệt kê preset thể loại trong `presets/genres/`. |
| `parse-range` / `estimate` | `parse-range --expr <str>` · `estimate --novel <id> --source <file>` | Chuẩn hóa cú pháp dải chương -> `C<start>_<end>`; ước lượng heuristic ký tự/token nguồn (không phải số đo thanh toán). |
| `start` | `--novel ID --range 1-3 [--edition ID] [--w3-lane agent_direct]` | Tạo thư mục đợt mới. Đã có đợt thì mở bằng `resume`. |
| `resume` | `--novel <id> [--batch <id>] [--verbose]` | Chỉ đọc: báo tệp thành phẩm thật đang có (`SOURCE_CLEAN.txt`, `RAW0.txt`, `Reader_CURRENT.txt`, `staging/W4.txt`, ...), danh sách `w3_chunks` và `pending` WAL intents. Chỉ bỏ ID lô khi có đúng một lô mở rõ ràng. |
| `recover` | `--novel <id> --intent <filename>` | Phục hồi tường minh đúng 1 WAL intent đang treo sau khi đã xác minh quyền ghi gốc: hoàn tất nếu mọi đích khớp `after_sha`, hoặc hoàn nguyên về `before_sha` nếu ghi dở (chặn nếu tệp đã bị sửa ngoài luồng). |
| `close` | `--novel ID --batch ID [--completed preparation/draft/reader]` | Kết thúc phần đã làm. Giữ nguyên Reader và việc dở. |
| `check-source` | `--novel ID --batch ID --source FILE --build-map [--title-only 2] [--exclude-chapters 3 --reason TEXT]` | So đúng chương, chỉ xác nhận tiêu đề trống khi có căn cứ. Ghi bản đồ cùng nguồn sạch. |
| `pending-terms` | `--novel <id> --batch <id> --source-clean <file> --out <staging_json>` | Tìm ứng viên cụm CJK lặp chưa có trong `MASTER_GLOSSARY.json` (che longest-match + lọc stopword) kèm đoạn nối Reader liền trước. |
| `glossary-query` | `--novel <id> [--query <str>] [--category <str>] [--text-file <path>] [--expected-authority-sha <hex>] [--scope <all\|global\|contextual>] [--limit 50] [--cursor <token:offset>]` | Tra cứu chỉ đọc `MASTER_GLOSSARY.json` + `NEGATIVE_KEEP.jsonl` có phân trang cursor ghim theo SHA tri thức. |
| `term-locus-delta` | `--novel <id> --batch <id> --old-pattern <p> [...] --candidate-pattern <p> [...] [--max-evidence 50]` | So tập vị trí `(chapter, line, start_col, end_col)` trên `SOURCE_CLEAN.txt` khi gộp alias hoặc đổi gốc thuật ngữ (`safe_exact_equivalence`). |
| `slice-window` | `--novel <id> --batch <id> --chapters <expr> --mode <w2-source\|w4-semantic> --out-dir <new_dir_in_staging> [--radar <jsonl>]` | Tạo `window.json` trong thư mục mới thuộc `staging/`: nguồn, từ điển cửa sổ (gồm nhánh C + watchlist), đoạn nối, tài liệu tham chiếu. Chế độ `w4-semantic` lấy mục tiêu W4 (`staging/W4.txt` sau khi mở bằng `begin-w4`) kèm `protected` và lát `--radar` lọc theo chương. |
| `reduce-staging` | `--novel <id> --batch <id> --stage <w2\|w4\|w4-qa> --inputs <file ...> [--out <staging_jsonl>] [--check-only]` | Gom đầu ra JSONL từ các cửa sổ staging không làm rơi mục; ở `w2` đánh dấu mâu thuẫn đề xuất vào `resolve_first`. JSON Lines (.jsonl). W2 `research_groups` (1-based). |
| `switch-w3-lane` | `--novel <id> --batch <id> --lane <external_tbl\|external_adapter\|agent_direct> [--adapter <id>]` | Đổi nhánh dịch trước khi gắn `RAW0.txt` (bị khóa cứng exit `5` sau khi đã có `RAW0.txt`). |
| `w3-next` | `--novel <id> --batch <id> --chunk-id <id> --chapters <expr> [--lines <start> <end>] [--sample-guidance <file>] [--direct] [--check-only] [--reissue] [--same-worker-prev ID]` | Giao khối dịch Lane B (`W3_DIRECT`) vào danh sách `w3_chunks` duy nhất của `BATCH_STATE.json`. Yêu cầu hoàn tất mẫu 5 chương đầu hoặc truyền `--sample-guidance` / `--direct` (khi user yêu cầu bỏ mẫu). Sinh `staging/w3_chunks/brief_<sha16>.md` và `<chunk>_<hex>/input.md` kèm đoạn nối thật. `--lines` tính từ tiêu đề chương, bắt đầu ở dòng 1. `--reissue` tạo đích mới. Khi đã kiểm tra người dịch cũ dừng và khối chưa có tệp dịch, có thể thu hẹp khối rồi giao phần còn lại bằng ID khác. Khi đã có bản dịch, giữ phạm vi cũ để tránh bỏ sót. Chỉ nối khối liền kề cùng worker và phiên. Sau gián đoạn, dùng `--reissue` và bỏ cờ nối. |
| `w3-record` | `--novel <id> --batch <id> --chunk-id <id> --output <file> [--newterms <tsv>]` | Chạy kiểm khối dịch thật (`validate-w3-chunk`) và ghi nhận `status: "validated"` + `output_sha256` + `newterms`/`warnings` vào `BATCH_STATE.json`. |
| `begin-w4` | `--novel <id> --batch <id> [--chapters <expr>] [--reopen]` | Mở nháp `staging/W4.txt` + `staging/W4.json` từ nền thật (`Reader_CURRENT.txt` nếu đã có, hoặc `RAW0.txt` ở lần soát đầu — lần đầu buộc đủ toàn lô). Khi nền đã đổi giữa chừng, dùng `--reopen` để lưu cặp nháp cũ sang `staging/interrupted_<hex>/` và mở lại từ nền mới. |
| `build-review-pkg` | `--novel <id> --batch <id> [--chapters EXPR] --out-dir <new_dir_in_staging> [--keep <json_file>]` | So diff thực theo dòng giữa nền trước W4 và `staging/W4.txt` trên đúng phạm vi, cộng các dòng KEEP có hệ quả từ `--keep` (mảng JSON `{chapter_id, line}, có thể kèm text để đối chiếu`), xuất gói trung lập `independent.json` (lọc bỏ mọi nhận định/biện hộ của bên sửa). |
| `accept-w4` | `--novel ID --batch ID --accept SHA256` | Chỉ nhận đúng nháp đã được kiểm độc lập và người dùng chốt. |

---

## 2. `integrity` (`workflow/helpers/integrity.py`) — Giao W2, nhận `RAW0`, ghép W3 & nâng cấp Core

| Lệnh | Cờ chính | Hành vi & kiểm soát |
|---|---|---|
| `project-w2-delivery` | `--novel <id> --batch <id> --out-dir <new_dir_in_deliveries> [--adapter <id>] [--adapter-config <json>] [--style-file <md>] [--w2-decisions FILE]` | Chiếu gói W2 cho adapter (`tbl`, `ainiee`, `linguagacha`, `galtransl`, `generic_csv_md`, `custom`, hoặc `agent_direct` sinh `W3_DIRECT_BRIEF.md`). Bị khóa sau khi có `RAW0.txt`. Custom mặc định dùng novels/<id>/custom_adapter.json, cờ --adapter-config ưu tiên. Cờ --w2-decisions chỉ dành cho Direct. |
| `verify-w2-delivery` | `--novel <id> --batch <id> --out-dir <delivery_dir> [--w2-decisions <json>] [--zip <path> \| --out-zip <path>] [--adapter <id>]` | Xác minh đầy đủ gói giao W2 theo hợp đồng adapter (không lộ metadata trong `BATCH_GLOSSARY.json`/`STYLE.yaml`, đủ ghi chú đa nghĩa cho `agent_direct`, khớp `SOURCE_CLEAN.txt`), tạo hoặc đối chiếu ZIP nếu dùng app ngoài, ghim `delivery_id`, `delivery_files`, `w4_watchlist` vào `BATCH_STATE.json`. Không bao giờ khẳng định app ngoài đã import. |
| `validate-w3-chunk` | `--novel <id> --batch <id> --chunk-id <id> (--output <file> or --candidate-file PATH/-) [--newterms <tsv>]` | Kiểm đọc-chỉ một khối `W3_DIRECT`: đầu vào chưa đổi, UTF-8 sạch, không phải nguồn Trung, đúng tiêu đề/thân chương, kiểm `newterms` (3 cột, báo mâu thuẫn để Main đối chiếu từng cảnh), trả tín hiệu cảnh báo (`dialogue`, `paragraphs`, `source script`, `length`, lặp câu) cho nháp hoặc stdin. Tệp cuối chỉ cần `batch w3-record` một lần. |
| `merge-w3-direct` | `--novel <id> --batch <id>` | Kiểm toàn bộ `w3_chunks` đã `validated`, phủ kín đúng thứ tự `active_chapters` (gồm cả phần tách dòng), ghép thành `staging/merged_<sha16>.txt`, gom `staging/w3_newterms_merged.json` (nếu có) và ghim `w3_merged_sha`. |
| `intake-raw0` | `--novel <id> --batch <id> --raw0 <file> [--delivery-id <id>] [--origin <external_tbl\|external_adapter\|w3_direct>]` | App ngoài cần `--delivery-id` khớp đúng gói đã giao. Direct dùng bản ghép đã kiểm. Kiểm, UTF-8 sạch, không lẫn chữ Trung/non-VI, khớp đúng dải `active_chapters` (bỏ qua thân chương `TITLE_ONLY`), khớp `w3_merged_sha` nếu là `agent_direct`, rồi gắn bất biến `RAW0.txt` (giữ nguyên `Reader_CURRENT.txt` không tự ghi đè). |
| `sha256` | `--file <path> [--expect <hex>]` | Tính hoặc đối chiếu SHA-256 tệp (exit `6` nếu sai). |
| `upgrade-zip` (`nwu.py upgrade`) | `--latest or --zip <path> [--base-dir <clean_dir>] [--allow-retire] [--check-only]` | Nâng cấp Core tại chỗ từ Release ZIP chính thức theo `SYSTEM_VERSIONS.json`, giữ nguyên `novels/` (trừ `_template`), `user_config/` và tùy biến cục bộ. Dùng `--latest` một lần khi được yêu cầu nâng. Thêm `--check-only` nếu chỉ xem trước. |
| `upgrade-recover` | `--patch-id <id>` | Hoàn tất hoặc hoàn nguyên swap journal nâng cấp bị ngắt. |
| `core-hydration-zip` | `--action <build\|extract\|check-live-manifest> [--zip <path>] [--target-dir <dir>] [--live-system-versions <path>]` | Đóng gói, giải nén vào thư mục trống sạch hoặc đối chiếu manifest với `SYSTEM_VERSIONS.json` sống (dùng cho luồng Gemini Tasks / Drive). |

---

## 3. `patch`

`term` · --novel ID (--add | --update) --source TEXT --target TEXT. --canonical-id selects a homonym. --stdin accepts a UTF-8 object or array. --patch-file accepts JSON or JSONL. Use --alias for an alternate spelling and --category for classification.

Một mục, nhiều cách gọi. A Ninh Nhi → A Ninh

python -B nwu.py patch term --novel demo --update --source 阿宁 --target "A Ninh" --from-chapter 101

Giới hạn thêm bằng --through-chapter, --edition-id, --sense-id, --condition. “Từ nay” chỉ áp dụng lần dịch tiếp theo. Khi hai tên cùng hợp lệ trong gói phẳng, giữ trong brief và đối chiếu theo cảnh.

`--sense-id` đặt đích theo phạm vi trong `uses[]`. Để sửa nghĩa gốc, đọc mục theo ID rồi gửi toàn bộ danh sách `senses` đã sửa bằng `patch term --patch-file` hoặc `--stdin`, không kèm phạm vi. Ví dụ cho mục chỉ có một nghĩa.
`{"op":"update","canonical_id":"T1","senses":[{"sense_id":"S1","meaning":"A Ninh","usage_type":"proper"}]}`

`apply-reader` · --novel ID --chapter N --before TEXT --after TEXT. Add --previous or --next for repeated lines. Use --batch ID --draft for W4. --stdin or --patch-file accepts {"chapter_id":1,"before":"…","after":"…"} or an array of original-coordinate edits. Use line (physical, from 1) for repeated text, LF for multiple lines and delete_line for full line deletion. A detached --reader needs a new --out.

`bulk-replace` · --novel ID --chapters RANGE --find TEXT --replace TEXT. Use --check-only for a broad preview, then examine ambiguous matches before writing. --rules-file matches the original line from left to right. A whole phrase takes priority over its components. Resolve partial overlaps or conflicting edits to the same text before writing. No chaining. Preview a separate pass for deliberate follow-up edits. Reader edits preserve other chapters and exports.

## 4. `radar` (`workflow/helpers/radar.py`) — Quét tín hiệu W4 & dò họ lỗi

| Lệnh | Cờ chính | Hành vi & kiểm soát |
|---|---|---|
| `scan` | `--novel <id> --batch <id> --out <staging_jsonl> [--draft] [--chapters <expr>]` | Quét cơ học lớp 1 trên `Reader_CURRENT.txt` (hoặc `staging/W4.txt` khi có `--draft`): biên chương, sót CJK, lệch số đoạn, placeholder, số/đơn vị (`亿/億 -> tỷ`), dấu câu/ngoặc, đoạn trùng, lỗi OCR, `longest-match` glossary, `NEGATIVE_KEEP`, `w4_watchlist`, cảnh báo tục theo `profanity_policy`. Radar sạch **không** thay cho soát ngữ nghĩa. JSON Lines (.jsonl). |
| `sweep-family` | `--novel <id> --batch <id> (--pattern TEXT hoặc --pattern-file JSON) [--out NEW] [--draft] [--chapters <expr>]` | Dò họ lỗi hai chiều (nguồn hoặc đích) theo mẫu regex/chuỗi trong `--pattern-file`, trả kèm câu ngữ cảnh và đối chiếu phía còn lại. Các vị trí ngoài `--chapters` chỉ tóm tắt số lượng + mẫu để báo người dùng, không tự sửa. Tạo tệp đầu ra mới, không ghi đè tệp cũ. |

---

## 5. `export` (`workflow/helpers/export.py`) — Xuất đúng phạm vi & nhiều định dạng

| Lệnh | Cờ chính | Hành vi & kiểm soát |
|---|---|---|
| `w5-export` | `--novel <id> [--batch <id>] [--edition <id>] [--chapters <expr> \| --hako-range <expr>] [--reader-only \| --publish-only] [--hako-split-chapters <N>] [--publish-format <hako_txt\|plain_txt\|markdown\|epub\|custom>] [--custom-template <json>] [--reader-format <txt\|markdown\|epub>] [--note-mode <keep\|endnotes\|strip>] [--author-notes <auto\|keep\|strip>] [--lang <bcp47>] [--direction <auto\|ltr\|rtl>] [--rtl] --out-dir <new_dir_in_exports> [--out-zip <new_zip_in_exports>]` | Xuất bản Reader và/hoặc bản đăng vào thư mục trống/mới trong `exports/` (không ghi đè bản cũ). Bỏ `--batch` để ghép liên lô theo `--chapters`/`--hako-range` ở cấp truyện (dùng đúng `Reader_CURRENT.txt` hiện hành của từng project chương, chặn chương thiếu/pending/bản nháp chưa chốt). Kiểm tra `[[note: ...]]` (EPUB 3 hỗ trợ footnote) và xác minh lại toàn bộ tệp sau khi ghi. |

---

## 6. `crawl` & `publish` (Hako)

- **Crawler (`workflow/crawlers/hako.py`):**
  - `python -B nwu.py crawl doctor --json` — kiểm tra môi trường trình duyệt tùy chọn (chỉ đọc).
  - `python -B nwu.py crawl hako --url <url> --dir <out_dir> [--plan] [--all \| --volumes <expr> \| --range <expr> \| --chapters <expr>] [--update] [--rebuild] [--format <txt\|md\|epub\|all>] [--note-mode <inline\|endnotes\|strip>] [--for-adoption] [--mode <slow\|normal>]` — kéo 3 mirror có resume `crawl_state.json`, không ghi vào nguồn gốc truyện.
- **Publisher (`workflow/publishers/hako.py`):** hỗ trợ tiền tố tùy chọn `publish hako ...` hoặc `publish ...`. Luôn tách quyền nội dung khỏi quyền thao tác từ xa; preview không cấp quyền ghi; chỉ dùng `--apply` sau khi người dùng duyệt đúng mục tiêu và phạm vi.
  - `publish doctor` — kiểm tra cấu hình/trình duyệt cục bộ.
  - `publish inspect --series <id> --book <id> --category <convert\|translation\|original> [--owner <self\|shared>] [--id <ch_id> ...] [--site <url>] --json` — đọc thứ tự và hash trình soạn thảo hiện tại (chỉ đọc).
  - `publish inspect --novel <id> --json` chỉ đọc sổ Hako. Bổ sung cờ được báo thiếu, nhất là `--category` cho sổ cũ và `--book` khi có nhiều quyển. Chỉ sync/manage thành công mới lưu loại truyện.
  - Dùng crawl cho bản công khai đọc được. Nếu bị bảo vệ thì dừng. Với truyện có quyền quản trị, dùng publish inspect --id ID --with-content theo nhóm nhỏ để đọc bản gốc trong editors[].before. Giữ riêng trên máy, không sao chép token. Không đổi mirror giữa lượt ghi. Công cụ tự giãn nhịp theo delay_min_sec, delay_max_sec và hạn mức còn lại. Gặp 429 thì chờ theo Retry-After và đối soát thao tác treo trước khi tiếp tục. Không chạy song song để lách giới hạn. Nếu reconcile trả remaining_ids, mới đối soát được mục treo. Giữ gói, kiểm phần còn lại trước khi tiếp tục trong quyền, không gửi lại mục đã đóng.
  - Trong edits của sync hoặc manage edit, đoạn lặp dùng {"old":"Mưa","new":"Tuyết","right":"[note7]"} với left hoặc right liền kề từ bản vừa đọc. Chỉ old được sửa. Nếu vẫn trùng, mở rộng ngữ cảnh thật. Không đổi cả HTML để ép khớp.
  - `publish export-bundle --novel <id> [--batch <id>] [--edition <id>] [--chapters <expr>] --out-dir <dir> [--note-mode <keep\|endnotes\|strip>]` — đóng gói bundle cục bộ.
  - `publish verify-bundle --folder <dir> --sha256 <hex> [--check-reader]` — kiểm digest, manifest và đối chiếu Reader hiện hành.
  - `publish sync --novel <id> [--batch <id>] [--edition <id>] [--chapters <expr>] [--allow-title-change] [--max-note-chars <n>] [--site <url>] [--packet <run>] [--apply \| --reconcile [--confirm-unapplied <sha256>]]` — không có `--packet`: chỉ preview diff với ledger; có `--packet` (thư mục `novels/<id>/staging/<run>/update.json` + consent riêng): preview trước, chỉ `--apply` sau khi được duyệt; nếu trạng thái gửi không chắc chắn, dùng `--reconcile` (đọc lại không POST lại) và chỉ đóng bằng `--confirm-unapplied <sha256>` sau khi chủ truyện xác nhận chưa áp.
  - `publish manage --novel <id> --packet <run> [--site <url>] [--apply \| --reconcile [--confirm-unapplied <sha256>]]` — thao tác quản trị chương/tập/note (`create-book`, `rename-book`, `order-books`, `order-chapters`, `create`, `batch`, `move`, `edit`, `note-create`, `note-edit`, `note-delete`, `delete`, `delete-book`) từ `novels/<id>/staging/<run>/request.json`; luôn preview ra `prepared.json` trước khi `--apply`.
  - Khi sửa chữ bằng `manage edit`, lấy `before_sha256` của bản đăng vừa kiểm tra và truyền `edits` gồm các cặp `[đoạn cũ, đoạn mới]`. Từng đoạn phải xác định được duy nhất. Giữ nguyên HTML và ghi chú. Dùng `content` của trình soạn thảo khi cần gắn hoặc tháo ghi chú riêng.
  - `publish plan-delete --novel <id> --chapters <expr> [--volume-total-chapters <n>] [--volume-url <url>] [--reason <str>]` — chỉ lập kế hoạch xóa để rà soát, không gửi yêu cầu.

---


## Lệnh theo tình huống

- `python -B nwu.py batch init-novel --novel demo --title Demo`
- `python -B nwu.py batch check-source --novel demo --batch C1_2 --source novels/demo/SOURCE/ORIGINAL/book.txt --build-map`
- `python -B nwu.py patch term --novel demo --add --source 阿宁 --target "A Ninh Nhi" --category entity.character`
- `python -B nwu.py batch w3-next --novel demo --batch C1_2 --chunk-id a --chapters 1`
- `python -B nwu.py batch build-review-pkg --novel demo --batch C1_2 --out-dir novels/demo/batches/C1_2/staging/review1`
- `python -B nwu.py patch apply-reader --novel demo --chapter 1 --before "Anh gật đầu." --after "Anh lắc đầu."`
- `python -B nwu.py batch glossary-query --novel demo --chapters 1 --query 阿宁`
- `python -B nwu.py batch start --novel demo --range 1-2`
- `python -B nwu.py batch resume --novel demo --batch C1_2` — Với `--json`, khi đã có RAW0 và mọi khối đều validated, xem số khối và số việc treo. Thêm `--verbose` để lấy lại mảng `chunks`.
- `python -B nwu.py batch begin-w4 --novel demo --batch C1_2`
- `python -B nwu.py export w5-export --novel demo --chapters 1-2 --reader-only --out-dir novels/demo/exports/book`

Tra riêng bản lịch sử được ghi trong bản đồ chương. Không dùng bản này thay Reader hiện hành.

`python -B nwu.py batch glossary-query --novel demo --history --chapters 1-3 --query Rin`

Main chuyển đề xuất phẳng new_term → add, adjust_master → update sau khi đối chiếu nguồn. Kiểm lại 0-hit với bí danh và ấn bản, tên IP chưa chắc thì để tra, chưa approved. category bắt đầu bằng entity., lore., mechanic., object., media., language. hoặc ui. Ghi gender theo căn cứ, chưa biết dùng unknown. 
`patch term --patch-file` (JSONL)
```jsonl
{"op":"add","source":"雨木","target":"Amaki","category":"entity.character","gender":"unknown"}
{"op":"update","canonical_id":"T1","source_variants":["雨木君"]}
```

W4 · batch slice-window --mode w4-native · independent --full-scenes for complete text.
W5 · export w5-export requires --out-dir or --out-zip.
Hako · publish manage · request.json — combine one operation below with site, novel, series, book, category, run and expires (timezone included). Preview before approval. Keep the approved host. On HAKO_BUSY resume after the other operation finishes.
```jsonl
{"op":"create","chapter_num":1,"title":"C1","content":"<p>Rain.</p>"}
{"op":"batch","rows":[{"chapter_num":2,"title":"C2","text":"Wind."}]}
{"op":"edit","id":"71","before_sha256":"<editor digest>","reason":"Typo","content":"<p>Rain.</p>"}
{"op":"edit","id":"71","before_sha256":"<editor digest>","reason":"Typo","edits":[["old","new"]]}
{"op":"delete","ids":["71","72"],"expected_order":["71","72","73"],"expected_titles":{"71":"C1","72":"C2"},"reason":"Duplicates"}
```

- patch term --update --clear-source-variants clears all aliases on one term. Never combine with alias, scope, file or stdin.
- An adjacent duplicate stops the edit. Inspect --check-only and SOURCE. For intentional repetition use "confirm_adjacent_duplicate": true only on that single apply-reader edit.
- validate-w3-chunk accepts a candidate inside this batch’s staging directory or stdin (-). w3-record requires the assigned output.
- exports_dir with --batch is batches/<id>/exports/<fresh-name>/ under the novel. Across batches use novels/<id>/exports/<fresh-name>/. Keep the same relative paths on Drive.

### Direct · W2 → W3

Sau chốt, dùng `integrity project-w2-delivery --adapter agent_direct --w2-decisions FILE` ở thư mục giao mới để dựng, kiểm và ghim brief trong một lượt. Bỏ cờ quyết định để chỉ dựng. Kiểm lại thư mục có sẵn bằng `integrity verify-w2-delivery --w2-decisions FILE` đúng truyện và lô. Chỉ khi kiểm đạt mới ghim `delivery_id` và chuyển W3. Đối chiếu B/C, CAST và gói W3 thực sau mỗi thay đổi.

`integrity project-w2-delivery --novel N --batch B --out-dir D --adapter agent_direct --w2-decisions decisions.json`

### Hako

`publish inspect --series S --category C` chỉ liệt kê tập. Chỉ rõ `--book` để đọc chương. Với một truyện, host và tập đã có, lặp `--packet A --packet B` theo thứ tự trong `publish manage` (create/batch hoặc riêng edit) hay `publish sync` (update). Xem trước cả chuỗi, chỉ `--apply` sau khi duyệt đúng nội dung. Nếu dở, kiểm sổ, reconcile từng gói nghi vấn, xem trước lại phần còn lại. Không gửi lại mù. Batch từ chối HTML kể cả ảnh, ghi chú và dòng bắt đầu bằng `***` sau bỏ trắng trái. Chương mới có cấu trúc dùng create HTML, chỉ escape phần chữ với `quote=False` và kiểm đọc lại neo. Chương đã đăng sửa tại chỗ.

Dùng sync khi sửa chương đã ánh xạ. Khi đăng nối cùng quyển đã duyệt, lặp --packet trong cùng một lần manage. Nếu bị ngắt hãy đối soát trước. Muốn xóa alias cũ cần replace_source_variants: true và danh sách thay thế rõ ràng.

Đọc theo thứ tự read_parts khi có, nếu không dùng pack và brief của khối. resume trả must_read cùng ID unrecorded_on_disk khi có bài chưa ghi nhận. W2 kiểm legacy_verify_ids và warning_count. QA dùng candidate_sha hiện hành. Chỉ gửi link đã kiểm trong exported_files hoặc out_zip. publish_authorized luôn false khi chỉ xuất.

Run `upgrade --check-reminder --json` once at writable session start unless upgrading. `hydrate --json` verifies against a separate live manifest.
