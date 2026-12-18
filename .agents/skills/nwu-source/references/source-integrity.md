# Tài Liệu Kỹ Thuật Nguồn (`nwu-source`)

Quy chuẩn thực hành chi tiết cho `NEW` và `W1` về bảo toàn nguồn gốc, xử lý encoding, chặn tiêu đề giả, phân loại chương thiếu thân và đối chiếu nguồn phụ.

---

## 1. Cây Thư Mục Nguồn Bất Biến & Quản Lý Ấn Bản

1. **Nguyên tắc bất biến:**
   - `novels/<novel_id>/SOURCE/ORIGINAL/` — bản nguồn gốc ban đầu, chỉ đọc.
   - `novels/<novel_id>/SOURCE/WITNESSES/` — các bản nguồn phụ để đối chiếu khi cần, chỉ đọc, không tự ý xóa.
   - `novels/<novel_id>/SOURCE/CORRECTED/` — bản đã vá có ghi chép rõ nguồn gốc đối chiếu (chỉ dùng khi người dùng đồng ý vá chương thiếu từ nguồn phụ đúng ấn bản).
   - `novels/<novel_id>/batches/<batch_id>/SOURCE_CLEAN.txt` — bản sạch đúng dải của lô, khóa bất biến sau khi chốt nguồn vào dịch.
2. **Đa ấn bản (`edition`):**
   - Mỗi dòng trong `CHAPTER_MAP.csv` gắn với cặp `(edition_id, canonical_chapter)`.
   - Khi truyện có nhiều ấn bản, tách tên lô theo ấn bản để không đè chéo dải chương hay lẫn phiên bản giữa các lô.

---

## 2. Giải Mã Không Mất Chữ (`GB18030 -> UTF-8`) & Chuẩn Hóa Theo Profile

1. **Ưu tiên `GB18030` thay vì `GBK`/`GB2312`:** `GB18030` bao trùm bộ chữ Hán mở rộng và dấu câu thường gặp trong tiểu thuyết mạng Trung Quốc. Không dùng chế độ bỏ qua ký tự lỗi hoặc thay thế mù.
2. **Kiểm `0 \ufffd`:** Khi gặp lỗi giải mã, mở đúng vị trí byte lỗi, thử đối chiếu `utf-8-sig`, `gb18030`, `big5hkscs` hoặc so với nguồn phụ — không âm thầm cắt bỏ ký tự hỏng.
3. **Giữ dòng thô trước chuẩn hóa và kiểm theo `NOVEL_PROFILE.json`:**
   - Luôn cho thấy dòng thô trước khi chuẩn hóa để kiểm chứng mọi điểm bị lọc hoặc sửa.
   - Kiểm cụ thể các đặc thù nguồn truyện mạng: tiêu đề lặp kiểu 69shuba, ký hiệu ruby, thụt dòng đầu đoạn, ngoặc toàn độ rộng, quy ước xuống dòng (`LF`/`CRLF`).
   - **Bảo toàn dòng trắng có dụng ý:** Phân biệt khoảng cách giữa các đoạn trong chương với dòng trống phân cảnh/chuyển chương; giữ lại dòng trắng có dụng ý khi chạy `clean-source` và khi ghép, không nén mất dấu ngắt cảnh của tác giả.
   - **Tránh strip trước guard:** Đảm bảo bước lọc tiêu đề giả chạy trên đúng dạng dòng cần khớp trước khi xóa khoảng trắng hoặc dấu câu làm mất dấu hiệu nhận diện.

---

## 3. Đọc Hai Phía & Bảo Vệ Tiêu Đề Giả (`false_heading_guards[]`)

Tiêu đề giả xảy ra khi một dòng trong chính văn vô tình khớp với `chapter_heading_regex` (ví dụ nhân vật đọc một quyển bí lục ghi `"第3章 秘录"`, lời dẫn nhắc lại số chương, hoặc một dòng cố ý ngắt nhịp giữa cảnh).

| Yêu cầu | Tiêu chuẩn đạt | Cách làm sai (cấm) |
|---|---|---|
| Đọc ngữ cảnh hai phía | Mở các dòng trước và sau chỗ khớp để xác định là tiêu đề chương, vết web lặp hay chính văn. | Chỉ nhìn số lượng khớp regex hoặc xóa theo tần suất xuất hiện. |
| Phân biệt vết web với chính văn | Vết trang web lặp ngay sau tiêu đề -> bỏ bản rác; câu trong lời thuật/tên chương -> giữ nguyên 100% chữ gốc. | Gọt bỏ hoặc viết lại câu tiếng Trung để hết khớp regex. |
| Cô lập cấu hình | Ghi quy tắc chặn vào `NOVEL_PROFILE.json -> false_heading_guards[]` và ghi chú bẫy parser vào `DOMAIN_ERRORS_AND_LORE.md`. | Sửa cứng ngoại lệ của một bộ truyện vào mã nguồn helper dùng chung. |
| Kiểm lại sau khi thêm guard | Chạy lại `check-source --build-map`, xác minh số chương đúng và đối chiếu không mất ký tự thân truyện nào. | Tin rằng tổng số chương khớp nghĩa là không mất chữ. |

**Ví dụ thực chiến cần nhớ:**
- Một file nguồn có 122 vị trí khớp regex tiêu đề nhưng thực tế chỉ có 120 tiêu đề thật, còn lại là vết lặp hoặc đoạn tác giả cố ý ngắt dòng giữa chương. Chỉ khi đọc cả hai phía dòng khớp mới tách đúng bản rác mà không làm mất đoạn ngắt có chủ ý của tác giả.
- Tiêu đề có thể bắt đầu ngay sau chữ `章`, nhưng một câu tường thuật bắt đầu bằng cụm nhắc số chương không phải là tiêu đề.

---

## 4. Ma Trận Phân Loại `TITLE_ONLY` & `BODY_MISSING`

Không dựa vào tỷ lệ chữ để tự đóng kết luận. Luôn kết hợp ngữ cảnh chương, nguồn đối chiếu và quyết định người dùng:

| Dấu hiệu quan sát | Phân loại | Hướng xử lý |
|---|---|---|
| Chương phân quyển, lời xin nghỉ của tác giả, hoặc tiêu đề ngắt phần cố ý (được xác nhận qua mạch truyện, nguồn phụ hoặc người dùng). | `TITLE_ONLY` | Ghi rõ phân loại và lý do trong `CHAPTER_MAP.csv`; báo tại điểm chốt `W1`. |
| Có tiêu đề nhưng thân trống, đứt cụt giữa câu, hoặc bị thay bằng dòng thông báo VIP / chống sao chép / văn bản nhiễu. | `BODY_MISSING` | **Chặn tiến sang `W2`** cho tới khi vá được thân chương từ nguồn phụ đúng ấn bản (lưu vào `SOURCE/CORRECTED/`) hoặc người dùng xác nhận loại/giữ lại chương đó trong dải. |
| Chương ngắn bất thường chưa rõ là cố ý hay bị cắt cụt. | Chưa phân loại | Mở đọc nội dung chương, hai chương kề và nguồn phụ (nếu có); nếu vẫn chưa chắc, giữ nguyên và hỏi người dùng tại điểm chốt `W1`. |

---

## 5. Đối Chiếu Nguồn Phụ Có Chọn Lọc & Kiểm Chứng Sau `NEW`

1. **Khi nào mở nguồn phụ (`SOURCE/WITNESSES/`):**
   - Chỉ đối chiếu khi có chỗ thiếu thân, nghi lỗi OCR, số chương lệch hoặc dị bản có hệ quả đến cốt truyện/lời thoại.
   - Không tự xóa nguồn phụ sau khi xem, và không dịch song song hai bản dự phòng.
2. **Khi có nguồn mới tốt hơn đến muộn:**
   - Lưu nguyên bản vào `SOURCE/WITNESSES/`, đối chiếu biên đầu/giữa/cuối với ấn bản đang dùng.
   - Không chạm vào `SOURCE_CLEAN.txt` của lô đã khóa `RAW0.txt` và không tự đổi dấu vết các chương đã đăng (`POSTED`) khi chưa có quyết định người dùng.
   - Trình rõ khác biệt và các lựa chọn (gắn ấn bản mới cho lô sau, vá riêng chương `BODY_MISSING`, hay giữ nguyên nguồn hiện tại) để người dùng chốt.
3. **Kiểm chứng parser ngay sau khi tạo project (`NEW`):**
   - Chạy công cụ parser trên toàn bộ nguồn hiện có và soi thẳng vào **dải chương mục tiêu**.
   - Một parser khớp hàng trăm tiêu đề trên toàn file nhưng trượt dải 10 chương cần dịch là chưa đạt — phải sửa cấu hình `NOVEL_PROFILE.json` và chạy lại đúng phần bị ảnh hưởng trước khi vào `W1`.

---

## 6. Danh Mục Tự Kiểm Trước Điểm Chốt `W1`
- [ ] `nwu.py batch start --novel --range` mở đúng dải, không đụng lô khác.
- [ ] `check-source --build-map` sạch lỗi giải mã (`0 \ufffd`), giữ đủ lời thoại, chính văn, dấu ngắt cảnh, dòng trắng có dụng ý và lời tác giả.
- [ ] Mọi chỗ cắt đáng ngờ đã đọc hai phía; mọi `false_heading_guards[]` không làm mất byte thân truyện.
- [ ] Mọi chương ngắn/trống đã phân loại `TITLE_ONLY` hoặc `BODY_MISSING` bằng ngữ cảnh/nguồn đối chiếu (không dùng tỷ lệ chữ).
- [ ] Kiểm bản đồ sau khi ghi. Ghi nhận nghi vấn còn ảnh hưởng theo chương, vị trí, câu neo và cách đọc.
- `python -B nwu.py patch apply-reader --novel demo --chapter 1 --before "Anh gật đầu." --after "Anh lắc đầu."`
