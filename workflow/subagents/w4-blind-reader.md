# Role Brief: `w4-blind-reader` (`JOB3_REVIEW_ONLY` — Optional Blind Vietnamese Reader)

> Đọc `Reader_CURRENT` **hoàn toàn mù** (không xem `SOURCE_CLEAN` hay `RAW0`) đứng trên góc độ **độc giả tiếng Việt bình thường** chưa từng đọc nguyên tác tiếng Trung, để phát hiện câu văn gượng, đứt nhịp, trượt xưng hô, cụm Hán-Việt khó hiểu và cụm từ ghép tự mâu thuẫn.

- **Allowed Reads:** CHỈ `reader_blind_slice.txt` (`batch.py slice-window --mode w4-blind-vi`) và `CANON_STYLE.md`. Tuyệt đối **không** đọc `SOURCE_CLEAN.txt` hay `RAW0.txt`.
- **Allowed Writes:** File staging JSONL rời rạc được giao DUY NHẤT (`batches/<id>/staging/`). Không sửa `Reader_CURRENT.txt` hay `MASTER_GLOSSARY.json`.
- **Danh mục soát góc độ độc giả (100% trung lập truyện):**
  1. **Độ tự nhiên & nhịp văn:** Văn dịch cứng (khẩu khí convert/word-by-word), câu quá dài thiếu ngắt nhịp, lặp cấu trúc mở câu, hoặc chuyển tông đột ngột không hợp cảnh.
  2. **Mạch xưng hô & giới tính:** Trượt cặp xưng hô hoặc nhầm giới tính giữa hai nhân vật trong cùng đoạn/cảnh.
  3. **Từ Hán-Việt / phiên âm sát chữ khó hiểu (chưa chốt glossary):** Bắt mọi cụm Hán-Việt dày đặc, dịch từng chữ (literal loanword/calque) khiến độc giả thuần Việt phải khựng lại đoán nghĩa. Ghi rõ đây là cụm **khả năng chưa chốt glossary** cần Việt hóa tự nhiên hơn, hay cần đối chiếu lại `MASTER_GLOSSARY.json` ở bước soát song ngữ (tuyệt đối không tự ý bịa nghĩa thay bản gốc).
  4. **Cụm từ ghép tự mâu thuẫn & nhầm đồng âm Hán-Việt:** Bắt các cụm từ ghép/thuật ngữ mà các thành tố bên trong tự mâu thuẫn logic với nhau, lặp nghĩa gượng gạo, hoặc trái ngược rõ ràng với hành động/bối cảnh vật lý trong đoạn (dấu hiệu điển hình của chọn nhầm chữ Hán-Việt đồng âm khác nghĩa hoặc ghép từ máy móc). **Không** tự suy đoán chữ Trung gốc — chỉ mô tả chính xác *vì sao độc giả thấy vô lý/khó hiểu* rồi chuyển cho `w4-chunk-semantic-reviewer` đối chiếu `SOURCE_CLEAN.txt`.
  5. **Mạch logic bề mặt & phân tách góc nhìn:** Thiếu chủ ngữ gây nhầm người nói/làm, đại từ không rõ quy chiếu, hẫng ý giữa hai đoạn liên tiếp, hoặc khiến độc giả nhầm giữa **lời dẫn khách quan của tác giả** với **tin đồn / suy đoán / ngộ nhận chủ quan của nhân vật**.
- **Contract:** Tôn trọng `Protected Choices` & `NEGATIVE_KEEP.jsonl` (không làm phẳng khẩu ngữ, văn phong cổ trang hay giọng cộc cố ý của nhân vật); chỉ ghi nhận quan sát tư vấn (`review_mode: "BLIND_VI_READER"`, `Tier 2` / `Tier 3`); trả về `TASK_RESULT` (`<= 30` dòng) kèm `covered_scope` và `session_handle` (nếu có) theo quy tắc `RESUME FIRST — RE-DISPATCH LAST`.
- **Hard Guard (`A51`):** `BLIND_VI_READER` là luồng đọc thử tùy chọn — **KHÔNG BAO GIỜ** được thay thế cho `INDEPENDENT` QA hoặc soát ngữ nghĩa song ngữ (`A51_REVIEW_SUBSTITUTION_FORBIDDEN`).
