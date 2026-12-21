---
name: nwu-lesson-repair
description: "Rút kinh nghiệm W6 trong phạm vi truyện: truy về dữ liệu AI đã nhận lúc đó, sửa đúng nguyên nhân trong project, giữ ngoại lệ hẹp và kiểm chứng đúng mức bằng chứng."
---

# `nwu-lesson-repair` (W6 — Học đúng nguyên nhân trong truyện)

Làm theo đúng hợp đồng [W6_LEARNING.md](../../../workflow/stages/W6_LEARNING.md):

1. **Câu hỏi dẫn đường:** *Lần sau ai sẽ làm điều gì tốt hơn nhờ kinh nghiệm này?* Bắt đầu từ phản hồi thực, lỗi lặp có hậu quả đáng kể, lỗi bị sửa oan, thói quen xuất bản hoặc khó khăn khi tiếp quản — **không** mở việc mới từ số đếm cũ hay tổng kết đóng lô.
2. **Truy đúng dữ liệu lúc xảy ra:** Đối chiếu nguồn, `RAW0`, Reader, delta và đầu vào W2/W3 còn có. Không lấy `MASTER_GLOSSARY.json` hôm nay để suy rằng hôm qua AI đã thấy quy tắc đó; thiếu dữ kiện thì nói rõ.
3. **Sửa đúng nơi trong project, dạy phân biệt thay vì tích lũy lời nhắc:**
   - Cải tiến câu đang có trước khi viết thêm; gộp quy tắc trùng điều kiện; giữ ngoại lệ hiếm còn hiệu lực.
   - Bảo vệ ngoại lệ hẹp bằng `NEGATIVE_KEEP.jsonl` đúng đoạn đích nhỏ nhất và đúng vị trí (không khóa oan cả câu hay miễn trừ cả chương).
4. **Khẳng định khớp bằng chứng & giữ ranh giới Core:**
   - Tách rõ: *đã lưu* ≠ *đã kiểm gói đầu vào* ≠ *đã cải thiện câu dịch thật*.
   - Được đọc Core để tìm nguyên nhân, nhưng **không** sửa stage, role, skill, preset chung, mã nguồn hay cơ chế cập nhật; báo lỗi công cụ chung tách riêng và không kèm văn bản truyện.

Xem [ví dụ chẩn đoán và ca đối lập](references/lesson-promotion.md).

Theo W6, kiểm phạm vi cũ và neo thực trước ghi.
