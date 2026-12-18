# Tài liệu tra cứu khóa an toàn, áp sửa, gộp tri thức và xác minh xuất (`nwu-file-integrity`)

Tài liệu kỹ thuật chi tiết đi kèm [SKILL.md](../SKILL.md) và các stage [W4_READER_QA.md](../../../../workflow/stages/W4_READER_QA.md), [W5_CORRECTION_EXPORT.md](../../../../workflow/stages/W5_CORRECTION_EXPORT.md).

---

## 1. Bảng mã thoát chuẩn của các helper Python

| Mã thoát | Ý nghĩa | Hành động bắt buộc |
|---|---|---|
| `0` | Thành công | Đọc kết quả JSON/thông điệp trả ra và kiểm tra tệp thực tế khi có ghi. |
| `2` | Sai cú pháp / tham số / schema | Sửa đúng cờ lệnh hoặc cấu trúc JSON/CSV/YAML; không chạy lại mù. |
| `3` | Bị chặn bởi điều kiện nghiệp vụ | Đọc rõ nguyên nhân chặn (thiếu nội dung, sai ngôn ngữ `RAW0`, sai trạng thái chốt/phạm vi) và xử lý đúng gốc trước khi thử lại. |
| `4` | Đang bận khóa (`LOCK_BUSY`) | Helper đã nhả khóa trước khi thoát. Kiểm tra phiên khác đang giữ khóa; chờ rảnh rồi thử lại hoặc hỏi người dùng nếu khóa bị treo. |
| `5` | Xung đột (`CONFLICT`) | So sánh lại nền hiện hành trên đĩa (`before`), khóa `NEGATIVE_KEEP`, trùng alias hoặc thay đổi xen giữa trước khi thử lại. |
| `6` | Lỗi I/O hoặc encoding | Dừng ngay và xử lý lỗi gốc (thiếu tệp, lỗi giải mã `\ufffd`, lệch SHA đọc lại, luồng rỗng). |

---

## 2. Khóa dùng chung, write-ahead intent và khớp hunk chính xác

1. **Khóa dùng chung & kiểm tra intent dở dang:**
   - Không giữ khóa trong lúc chờ người dùng trả lời hoặc đang suy luận. Khi gặp `4` hoặc `5`, khóa phải được nhả ngay.
   - Trước khi bắt đầu ghi mới, kiểm tra các tệp intent còn mở trong lịch sử thao tác của truyện và batch. **Không bao giờ** tự replay intent khi chỉ đang đọc; trước khi phục hồi phải kiểm đồng bộ mọi đích, nội dung trước/sau và dừng ngay nếu có đích mơ hồ.
2. **An toàn khi áp sửa bằng `apply-reader` (và `apply-reader --draft` trong W4):**
   - Kiểm tra đúng đường dẫn trong phạm vi repo (chặn symlink/junction thoát vùng), khớp chính xác `before` hiện hành và xác minh đọc lại sau ghi.
   - **Câu lặp bắt buộc kèm đoạn kề:** Ví dụ hai dòng `“...”` giống nhau ở **C869** là hai vị trí khác nhau — không bao giờ nhận diện chỉ bằng nội dung một dòng.
   - **Sửa nhiều dòng & khoảng trắng:** Giữ nguyên dòng trống có dụng ý; khi cần xóa dòng rác thì xóa đúng theo chính sách cảnh thay vì thay bằng chuỗi rỗng rồi để thừa khoảng trắng.
   - **Không áp tọa độ `RAW0` lên Reader:** Một đoạn được phục hồi hoặc chèn/xóa có thể làm dời toàn bộ chỉ số dòng phía sau.
   - Đọc lại đoạn vừa sửa cùng câu trước và câu sau rồi mới báo kết quả.

---

- So lại bản hiện hành sau khi sửa. Giữ bản xuất cũ. Muốn đổi lại thì sửa trên nền mới nhất.


Main sửa trực tiếp. Lấy Reader_CURRENT của từng project chương đúng ấn bản trong phạm vi. Tìm câu duy nhất, nếu trùng thêm câu trước hoặc sau. So lại câu kề và ca không được sửa. Đổi văn bản không tự đổi canon. Quyết định bền ghi đúng phạm vi. Lần đọc, sửa và xuất tiếp dùng ngay bản mới. Giữ lịch sử và bản xuất cũ. Không tạo bản sao mỗi lượt, không tự đăng. Chỉ xuất thì dùng w5-export ngay, mở thành phẩm kiểm thứ tự và chính văn.

Ghi quyết định bền ngay tại nơi sử dụng. Sửa trực tiếp CANON_STYLE.md cho giọng và xưng hô, DOMAIN_ERRORS_AND_LORE.md cho lore và bẫy nghề. Không ép đọc cả hai. Tên theo nghĩa và mốc dùng patch term. NEGATIVE_KEEP.jsonl là lời dặn có lý do ở đúng vị trí. Nếu quyết định đổi, cập nhật lời dặn cũ. Với lỗi lặp, phân biệt tri thức sai, cấp thiếu và áp dụng sai. Thử ca đối lập trước khi dạy. Lỗi Core báo riêng.
