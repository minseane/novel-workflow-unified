---
name: nwu-source
description: "Thực thi khởi tạo/tiếp quản truyện (NEW) và làm sạch, kiểm nguồn, chốt dải chương giai đoạn W1. Bao gồm 2 lượt nghiên cứu mở dữ liệu thật, kiểm chứng parser sau tạo, tiếp quản linh hoạt, mở lô, check-source --build-map, đọc 2 phía tiêu đề giả, phân biệt TITLE_ONLY/BODY_MISSING không dùng tỷ lệ chữ và chốt W1 tự nhiên. Không khai thác thuật ngữ (nwu-terminology), không biên tập bản dịch (nwu-reader-qa) và không thay quyền ghi chính thức của nwu-file-integrity."
---

# `nwu-source` (`NEW` & `W1` — Khởi Tạo & Kiểm Nguồn)

Tuân thủ hợp đồng giai đoạn:
- Khởi tạo truyện mới hoặc tiếp quản truyện dịch dở: [workflow/stages/NEW.md](../../../workflow/stages/NEW.md)
- Làm sạch và kiểm nguồn cho truyện đã có: [workflow/stages/W1_SOURCE.md](../../../workflow/stages/W1_SOURCE.md)
- Tài liệu kỹ thuật nguồn chi tiết: [source-integrity.md](./references/source-integrity.md)

## Quy Tắc Cốt Lõi

1. **Tách bạch `NEW` và `W1`:**
   - Truyện chưa cấu hình đi qua `NEW.md`: **Lượt 1** mở dữ liệu thật (`probe-source`), phân biệt gu lâu dài / thiết lập truyện / lựa chọn lô / khả năng host, tách phần giới thiệu tính năng hữu ích cho người mới, không tự bật no-ask và không ghi tên suy đoán vào `MASTER_GLOSSARY.json`. **Lượt 2** tự phản biện giả định có hệ quả trên đoạn phân biệt (đầu/giữa/cuối/chỗ chuyển định dạng), chọn mixin có tác dụng thật, tách bản gốc / nháp / bản đang đọc / bản đã đăng / tri thức kế thừa khi tiếp quản, rồi chốt một lần.
   - Sau khi khởi tạo, mở lại hồ sơ, kiểm thử tách chương tại cả tiêu đề thật và tiêu đề giả.
   - Truyện đã có đi thẳng vào `W1_SOURCE.md`.
2. **Mở lô & làm sạch trung thực:**
   - Mở lô bằng `nwu.py batch start --novel --range`.
   - Kiểm và dựng ánh xạ bằng `check-source --build-map` (dùng `clean-source` / `split-source` độc lập khi cần). Bảo toàn `SOURCE/ORIGINAL/` và `SOURCE/WITNESSES/` bất biến; giải mã `GB18030 -> UTF-8` không mất chữ (`0 \ufffd`); giữ dòng thô trước chuẩn hóa để thấy rõ chỗ bị thay; giữ dòng trắng có dụng ý; kiểm heading 69shuba, ruby, thụt dòng và ngoặc toàn độ rộng theo `NOVEL_PROFILE.json`.
3. **Đọc hai phía & phân loại bằng ngữ cảnh:**
   - So sánh mẫu tiêu đề rộng của `probe-source` với `chapter_heading_regex` trên chính văn thật của truyện.
   - Đọc cả hai phía chỗ cắt đáng ngờ: vết trang web lặp thì bỏ, lời thuật hoặc một phần tên chương thì giữ nguyên 100% nội dung và chặn bằng `false_heading_guards[]` — không xóa theo tần suất.
   - Phân biệt `TITLE_ONLY` với `BODY_MISSING` bằng cảnh truyện, nguồn đối chiếu và ý người dùng (không dựa vào tỷ lệ chữ). Chỉ đối chiếu nguồn phụ khi có chỗ thiếu, nghi OCR, lệch số hoặc dị bản có hệ quả.
   - Nêu nghi vấn còn ảnh hưởng ở đúng chương, kèm câu nguồn và bước cần đối chiếu.
4. **Điểm chốt `W1` & tiện ích crawler tùy chọn:**
   - Nếu gọi [w1-source-auditor.md](../../../workflow/subagents/w1-source-auditor.md), luôn gửi kèm tiêu đề liền kề hai phía.
   - Báo rõ đã kiểm nguồn nào, đã sửa/bỏ/giữ gì kèm ví dụ và chỗ còn nghi; **chờ người dùng chốt `W1` dù nguồn sạch**, không tách bước kiểm kỹ thuật thành điểm chốt thứ hai.
   - **Lấy nguồn Hako (tùy chọn khi người dùng yêu cầu):** xem trước kế hoạch lấy nguồn trước khi tải, giữ thư mục crawl tách biệt khỏi nguồn chính thức, dùng lại đúng thư mục crawl khi tiếp tục/cập nhật, coi dữ liệu tiếp quản là ứng viên cần kiểm mã và độ phủ chương trước khi nhận, tôn trọng giới hạn truy cập và dừng ngay khi gặp giới hạn tốc độ.
