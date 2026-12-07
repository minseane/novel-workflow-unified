# Genre Seed: Truyện Lai Thể Loại / Phá Khuôn (`hybrid_rulebreaker`)

## Nguyên Tắc Tối Thượng: Văn Bản Thực Tế Thắng Nhãn Thể Loại
- Dành cho các bộ truyện pha trộn nhiều dòng (ví dụ: *tu tiên nhưng nhân vật mở diễn đàn livestream*, *đô thị nhưng lồng khung văn minh thần thoại*, hoặc tác phẩm chủ động bẻ ngược mô-típ quen thuộc).
- Tuyệt đối không áp đặt khuôn mẫu cứng chỉ vì tên thể loại; mọi quy tắc về giọng văn, đại từ và định dạng trong `CANON_STYLE.md` phải được chứng minh trực tiếp từ kết quả đọc mẫu phân tầng trên `Source Tổng`.

## Cách Thiết Kế Khung Ban Đầu Ở `/new`
- Tách `S01_VOICE_AND_PRONOUNS` thành từng thanh ghi rõ ràng cho mỗi tuyến/thế giới xuất hiện trong mẫu đọc (30% / 60% / 90%).
- Liệt kê ngay các điểm giao thoa dễ gây xung đột thuật ngữ hoặc lệch tông giọng vào `DOMAIN_ERRORS_AND_LORE.md` để `W2` và `W4` rà có mục tiêu.
- Với các truyện có yếu tố đặc thù cao hoặc cấu trúc chương bất thường, ưu tiên chạy `batch.py probe-source` kỹ hơn ở nhiều đoạn nguồn trước khi khóa `NOVEL_PROFILE.json`.
