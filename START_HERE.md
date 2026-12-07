# START HERE — Novel Workflow Unified (NWU)

**Tài liệu dành cho NGƯỜI DÙNG đọc & làm nguồn tóm tắt khi chat** *(AI đọc hợp đồng kỹ thuật tại [AGENTS.md](AGENTS.md), `.agents/rules/`, `workflow/stages/`).*

NWU là dây chuyền **dịch truyện Trung → Việt (`zh -> vi`)** chạy bằng **Python 3.11–3.15 chuẩn (`0` thư viện ngoài)** trên **Antigravity IDE** (hoặc bất kỳ AI coding IDE nào đọc `AGENTS.md`). Mô hình AI và mức reasoning do bạn tự chọn trong giao diện IDE.

---

## 1. Bảng Tra Cứu Nhanh Toàn Bộ Tính Năng

| Giai đoạn / Nhu cầu | Cách hoạt động thực tế | Ghi chú quan trọng |
|---|---|---|
| **Khởi tạo truyện mới (`/new` — Step 0 Triage)** | Phân loại ngay trước khi ghi đĩa: **Hỏi cách dùng (`Q&A`)** (`0` ghi file), **Gõ `/new` trần (`BARE_/NEW_STOP`)** (hỏi gọn 4 thông tin: `Tên truyện` + `Thể loại` + `Ngôn ngữ zh->vi` + `Source Tổng`), **Truyện đã có (`EXISTING_NOVEL_DISPATCH`)** (cấm ghi đè qua `batch.py init-novel`, tự chuyển sang: *(a)* dịch lô mới, *(b)* nạp nguồn tăng trưởng `> max_posted_ch`, hoặc *(c)* hậu kiểm `W5`), hoặc **Tạo mới (`NEW_NOVEL`)**. Hỗ trợ `.txt`, `.md`, `.epub` (giữ ngắt cảnh `<hr>` thành `***`), `.docx` qua `batch.py convert-source`; `.pdf` qua `markitdown-mcp`. | Hỗ trợ **lai thể loại có kiểm soát** (`1 primary_genre + tối đa 2 secondary_mixins` trong [presets/README.md](presets/README.md) — chỉ đọc **1 lần** làm khung mẫu, **văn bản thật trong `Source Tổng` luôn thắng preset** và `W2` chỉ giữ thuật ngữ thực sự xuất hiện để chống phình `STYLE.yaml`). |
| **Luồng 3 phiên mặc định (`Session / Wave / Stop`)** | **Phiên 1 (`W1 + W2`):** Sạch source + khóa từ điển + xuất 3 file rời (`SOURCE_CLEAN`, `BATCH_GLOSSARY`, `STYLE.yaml`).<br>**Ngoài luồng (`TBL`):** Bạn tự dịch lô bằng tool riêng để ra `RAW0`.<br>**Phiên 2 (`W4`):** QA 4 lớp -> sửa có khóa -> chốt `A51`.<br>**Phiên 3 (`W5 + W6`):** Sửa theo phản hồi + xuất file + rút kinh nghiệm gốc. | **Chung phiên vs Phiên mới:** Mọi state nằm trên đĩa (`BATCH_STATE.json`), nên bạn chạy gộp hay tách phiên đều được 100%. Trong từng phiên, mỗi **`Wave`** bao gồm trọn chuỗi hỏi đáp `grilling` tại điểm dừng **`Stop`** (luôn có nhãn **`[Mặc định khuyến nghị]`** để bạn chốt nhanh *"OK đồng ý hết"* an toàn); nếu context lên `60–70%` hệ thống chốt xuống đĩa rồi mời mở phiên mới. |
| **Cá nhân hóa trình độ (`/level`)** | Lưu gọn trong `user_config/USER_PREFERENCES.json` (git-ignored, không đụng tệp truyện): độ quen quy trình (`beginner \| standard \| veteran`) + độ biết ngôn ngữ nguồn (`language_proficiency`, hỏi `Delta-Only` tại `/new 2+` khi gặp ngôn ngữ mới; giữ nguyên `100%` nếu vẫn `zh -> vi`). | Mù chữ gốc (`none`) -> AI giải nghĩa kỹ từng từ/bối cảnh bằng tiếng Việt ở cổng `grilling`; rành chữ gốc (`strong`) -> trình bày nguyên văn song song phương án cho gọn. Đổi hoặc tắt bất kỳ lúc nào bằng **`/level <beginner\|standard\|veteran\|off\|on>`** (hoặc nói tự nhiên trong chat). |
| **Tra cứu `Source Tổng` siêu dài bằng `NotebookLM CLI` (`nlm` — Tùy chọn `Opt-in`)** | Công cụ ngoài **không bắt buộc** (`0` phụ thuộc Core): hỗ trợ hỏi xuyên hàng nghìn chương `Source Tổng` hoặc Wiki/Lore công khai ở `W1–W2` (nhân vật phụ rải rác, xưng hô đầu–cuối truyện) mà không làm phình context chat. | **Cổng `Data-Egress Gate` bắt buộc:** `SOURCE/` mặc định ở lại **100% offline**. AI cấm tự `nlm login` hay upload bản thảo truyện lên Cloud khi chưa được bạn cho phép rõ theo từng bộ truyện; truyện dài nhiều triệu chữ được cắt tạm theo khúc `~300–500` chương trong `staging/nlm_chunks/` trước khi nạp. |
| **Định dạng xuất linh hoạt (`W5`) & Bảo trì 3 mức** | Mặc định giao **2 file rời chuẩn** (`<novel_id>_<batch_id>_FULL_Reader.txt` + file đăng theo kênh) + tùy chọn **file thứ 3** (`<novel_id>_<batch_id>_FULL_Reader.md`/`.epub` có `style.css` dịu mắt cho Dark Mode, ngắt cảnh `<hr/>` & `toc.ncx`) cùng biên nhận `<novel_id>_<batch_id>_export_receipt.json` ngay trong `batches/<batch_id>/exports/<export_id>/` kèm link bấm mở và đường dẫn plain text (`--out-zip` tùy chọn đặt trong `exports/` ngoài thư mục `<export_id>/`). | Hỗ trợ chọn theo từng truyện trong `NOVEL_PROFILE.json#export_profile` (`hako_txt`, `plain_txt`, `markdown`, `epub`) + `author_note_policy`. Sau khi xuất, chia rõ **3 mức hậu kiểm**: **Mức 1 (`Micro-Fix`)** sửa lỗi vặt xuất lại ngay (`0` thủ tục thừa); **Mức 2 (`Batch Patch`)** quét đồng bộ cả lô; **Mức 3 (`Canon/Arc Revision`)** đóng băng bản xuất cũ (`export.py freeze-exports` / `--maintenance-tier canon_revision`), lập bảng delta ảnh hưởng trước khi xuất bản mới. |
| **Bật/Tắt `W5–W6` (`post_w4_mode`)** | Mặc định bật đầy đủ (`full_w5_w6`). Nếu muốn dịch nhanh đăng thẳng không cần đọc kiểm, bật **`fast_publish_after_w4`** ngay lúc `/new` hoặc bất kỳ lúc nào qua chat. | Ở chế độ nhanh: xong `W4` Gate `A51` -> hệ thống tự chạy 1 lệnh `export.py w5-export` (0 sửa văn) giao đủ 2 file thành phẩm, hỏi nhanh có khóa `POSTED` không, rồi tự đóng lô. |
| **Kết thúc sớm `W5` & Bỏ qua `W6`** | Bạn **không bị ép** phải đọc hết cả lô mới được đóng. Có thể nhắn *"đóng W5 / xuất chương X–Y rồi đóng"* bất kỳ lúc nào — và **có thể chọn bỏ qua `W6` kể cả khi `W5` vừa sửa lỗi** nếu muốn xong nhanh. | Mọi góp ý/lỗi hệ thống ghi giữa chừng vẫn được giữ an toàn trong `WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"` hoặc `"W6"`). |
| **Chốt an toàn dữ liệu** | Tự động khóa byte `chapter_byte_sha256` cho các chương đã đăng (`POSTED`), chống sửa/đăng đè nhầm trừ khi bạn cho phép `--ceo-override-posted` (nếu sửa nội dung `POSTED` trong `FULL Reader` cần thêm `--ceo-republish-receipt` theo đúng phạm vi, rồi `batch.py mark-posted --ceo-republish-receipt` để ghim lại SHA mới). | Dữ liệu truyện nằm trong `novels/<novel_id>/` và luôn bị `.gitignore` chặn đẩy lên GitHub. |
| **Tự độ chế cá nhân & Nâng cấp không mất truyện** | Người dùng tải repo từ GitHub có thể ghi quy tắc riêng cho máy mình vào `user_config/LOCAL_RULES.md` và danh sách truyện cục bộ vào `user_config/registered_novels.json` (nằm trong `.gitignore`). | Khi nâng cấp Core bằng `git pull` hoặc giải nén bản `.zip` mới sẽ **không mất truyện hay xung đột cấu hình cá nhân** — xem chi tiết 2 nhánh tại [UPGRADE.md](UPGRADE.md). |
| **Dọn gọn lịch sử dài hạn (`compact-history`)** | Sau nhiều năm dịch, dùng `guarded_patch.py compact-history --novel <id>` (mặc định chỉ chạy thử báo cáo, thêm `--apply` mới ghi đĩa). | Giữ nguyên 100% file nguồn/dịch/từ điển/bài học + `20` delta snapshot gần nhất để `rollback`, chỉ rút các bản chụp cũ cồng kềnh và giữ an toàn mọi bản export `POSTED`. |

---

## 2. Kịch Bản AI Tóm Tắt Nhanh Khi Bắt Đầu Chat (`/new` hoặc khi User hỏi cách dùng)

*(Khi chạy `/new` hoặc người dùng mới hỏi cách dùng dự án, AI đọc trang này rồi tóm tắt gọn **6–8 gạch đầu dòng bằng đúng ngôn ngữ người dùng**, không thả tường chữ dài dòng, và chốt bằng lời mời giải thích sâu bất kỳ mục nào user muốn hỏi thêm):*

1. **Cách vận hành 3 bước gọn:** `W1+W2` chuẩn bị nguồn & từ điển -> bạn dịch `RAW0` bằng tool ngoài -> `W4` rà lỗi 4 lớp -> `W5/W6` sửa theo phản hồi, xuất file đăng và rút kinh nghiệm gốc.
2. **Nhận mọi Source Tổng & đa định dạng:** Ném thẳng trọn file nguồn hiện có (`.txt`, `.md`, `.epub`, `.docx`) ngay tại `/new` — không cần tự cắt chương trước; đầu ra hỗ trợ cả TXT (Hako hoặc trơn), Markdown và EPUB.
3. **Khung thể loại thông minh (`presets/genres/`):** Tự gợi ý khung xưng hô & bẫy dịch theo thể loại bạn chọn lúc `/new`, nhưng **luôn ưu tiên thực tế trong truyện** nếu tác phẩm phá khuôn.
4. **Linh hoạt bật/tắt `W5–W6` & đóng sớm:** Mặc định kiểm kỹ `W5–W6`, nhưng bạn có thể chọn chế độ **dịch nhanh đăng luôn** (`fast_publish_after_w4`: xong `W4` tự xuất file sạch rồi đóng lô), hoặc **kết thúc sớm `W5` giữa chừng / bỏ qua `W6` tùy ý**.
5. **Chung phiên hay phiên mới đều chạy mượt:** Mọi trạng thái lưu chắc trên ổ cứng (`BATCH_STATE.json`); bạn tùy chọn gộp hay tách phiên (khuyến nghị tách `/w6` sang phiên mới nếu `W5` kéo dài nhiều ngày để AI tỉnh táo nhất).
6. **An toàn lâu dài & không lộ truyện:** Khóa byte chương `POSTED`, vùng `user_config/` cho phép tự thêm luật mà không đụng Git khi cập nhật repo, có sẵn công cụ `compact-history` nén lịch sử nặng mà không mất dữ liệu AI cần.

---

## 3. Khởi Động Nhanh Lệnh Chính

| Muốn làm gì | Nói tự nhiên với AI trong chat | Đầu ra chính |
|---|---|---|
| Tạo truyện mới | `Khởi tạo truyện mới <tên> (thể loại ...) từ <đường_dẫn_Source_Tổng>` | `novels/<id>/` đã chuẩn hóa `NOVEL_PROFILE.json`, `CANON_STYLE.md`, sẵn sàng `/w1` |
| Làm sạch nguồn & lập bản đồ | `Chạy W1 cho <novel_id> chương 1-120` | `SOURCE_CLEAN.txt`, `CHAPTER_MAP.csv`, Gate `W1` (`grilling`) |
| Chốt từ điển & xuất bộ dịch | `Chạy W2 cho <novel_id> C1_120` | `MASTER_GLOSSARY.json`, `deliveries/<id>/` (`3` file rời, `--out-zip` tùy chọn) |
| Kiểm lỗi 4 lớp `RAW0` | `Chạy W4 cho <novel_id> C1_120 với <đường_dẫn_RAW0>` | `Reader_CURRENT.txt`, `QA_LEDGER.jsonl`, bảng `BEFORE/AFTER`, Gate `A51` |
| Sửa & Xuất thành phẩm | `Chạy W5 cho <novel_id> C1_120` *(hoặc "xuất định dạng epub/markdown/txt" / "đóng W5")* | `batches/<batch_id>/exports/<export_id>/` (`2` file rời chuẩn `<novel_id>_<batch_id>_FULL_Reader.txt` + file đăng, companion `<novel_id>_<batch_id>_FULL_Reader.{md,epub}` tùy chọn, và `<novel_id>_<batch_id>_export_receipt.json` trong cùng thư mục; `--out-zip` tùy chọn đặt trong `exports/` ngoài `<export_id>/`) |
| Đánh dấu chương đã đăng | `Khóa POSTED C1-20 cho <novel_id>` | Khóa SHA-256 từng chương trong `CHAPTER_MAP.csv` |
| Học cải tiến hoặc dọn nhẹ | `Chạy W6 cho <novel_id> C1_120` *(hoặc "kiểm tra compact-history")* | Sửa tận gốc `JOB1–4` / `NO_PROMOTION` / báo cáo dọn dung lượng lịch sử |
| Đổi mức giải thích / tắt thích nghi | `/level standard` *(hoặc `/level veteran`, `/level off`, hoặc nói "từ giờ báo cáo ngắn gọn thôi")* | Cập nhật `user_config/USER_PREFERENCES.json` (`0` ảnh hưởng dữ liệu truyện) |

---

## 4. Bản Đồ Tài Liệu Kỹ Thuật (Chủ Yếu Cho AI & Dev)

- Tổng quan Repo: [README.md](README.md) · Lịch sử phiên bản (`Epoch-Locked Pragmatic SemVer`): [CHANGELOG.md](CHANGELOG.md)
- Hướng dẫn nâng cấp không mất dữ liệu (`git pull` & `.zip`): [UPGRADE.md](UPGRADE.md)
- Hiến pháp Agent & Quy tắc An toàn: [AGENTS.md](AGENTS.md), [.agents/rules/nwu-safety-invariants.md](.agents/rules/nwu-safety-invariants.md)
- Hợp đồng từng Stage: `workflow/stages/{W1_SOURCE,W2_TERMINOLOGY,W4_READER_QA,W5_CORRECTION_EXPORT,W6_LEARNING}.md`
- Hợp đồng 5 Helper CLI & Exit Code: [workflow/helpers/CLI_INTERFACE.md](workflow/helpers/CLI_INTERFACE.md)
- Đóng góp & Tiêu chuẩn PR: [CONTRIBUTING.md](CONTRIBUTING.md)
- Trạng thái Workspace: [WORKSPACE.json](WORKSPACE.json)

---

## 5. Giấy phép & Quyền đối với Đầu ra (Output Ownership)

- **Giấy phép phần mềm:** GNU Affero General Public License v3.0 only (**`AGPL-3.0-only`**) — xem [LICENSE](LICENSE), [NOTICE](NOTICE) và [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
- **Output Ownership (theo chuẩn FSF):** NWU claims no copyright or copyleft over user source texts, glossaries, style guides, or translated outputs solely because they were generated or processed with NWU. All rights and obligations in the underlying source works, third-party materials, and any output containing substantial portions of NWU program code remain governed by their respective terms. *(Nói gọn: dùng NWU không làm áp copyleft AGPL-3.0 lên bản dịch hay từ điển bạn tạo ra, đồng thời NWU không tuyên bố quyền sở hữu bản dịch vượt quá quyền hợp pháp đối với tác phẩm nguồn.)*
