---
name: nwu-terminology
description: "W2, tên riêng, thuật ngữ, xưng hô. Resolve entities and senses and deliver project knowledge to translation and review."
---

# `nwu-terminology` (`W2` — Thuật Ngữ, Xưng Hô & Chiếu Đầu Nhận)

Tuân thủ hợp đồng giai đoạn [workflow/stages/W2_TERMINOLOGY.md](../../../workflow/stages/W2_TERMINOLOGY.md) và hướng dẫn chi tiết [entity-resolution.md](./references/entity-resolution.md).

## Quy Tắc Cốt Lõi

1. **Nghiên cứu trước, chuẩn hóa sau:**
   - Đọc đủ dải chương đã chốt kể cả tiêu đề, mở đoạn nối `Reader` liền trước đúng truyện/ấn bản, các quyết định cũ và ghi chú từ `W1`.
   - Dùng `slice-window --mode w2-source`, `glossary-query`, `pending-terms`. Đảm bảo mô hình thấy nguyên câu và người nói kể cả khi câu không có hit; không bắt Main đọc lại phần [w2-glossary-miner.md](../../../workflow/subagents/w2-glossary-miner.md) đã đọc đủ.
   - Ghi dạng gặp, biến thể, nghĩa, đề xuất và chỗ phân biệt. Người cũ tái xuất dù không có từ mới, so S01 với cảnh tương đương đúng ấn bản. Tách hai chiều gọi, tự xưng, lời trích, ngôi kể và mốc đổi vai.
   - Sau mỗi đợt miner, Main gộp lưu ý vào mục **Quan hệ & ngôi kể đáng chú ý** trong nháp W2 trên đĩa. Khi nối việc, đọc lại mục này. Chỉ trình bảng ba cột theo W2 nếu có cặp mới, thiếu tiền lệ hoặc đổi mốc.
   - Tra IP/nguồn ngoài cẩn trọng (canon tham chiếu không tự xóa trò nhại hay lựa chọn người dùng); khi đổi gốc phải tìm cụm dài, alias, tên lồng tên, phồn/giản và mở tiếp trang kết quả nếu còn phần trùng.
   - Chỉ gọi phản biện độc lập khi còn hai cách hiểu làm đổi nghĩa có bằng chứng phân xử (không mớm đáp án, không biến thành vòng duyệt mặc định); nếu chỉ còn gu, hỏi thẳng người dùng.
2. **Gom chống rơi bằng `reduce-staging`:**
   - Chạy `reduce-staging --stage w2 --inputs ... --out <JSONL trong staging>` với chuẩn `op` (`new_term` / `adjust_master` / `watchlist`), `term_cn`, `proposed_target`, `variants`, `anchor_quote`, `chapters`, `evidence` và điều kiện có ích.
   - Dùng trực tiếp file đã gom làm đề xuất; rà điểm dễ rơi (tên trong tiêu đề chương, alias, tên lặp, cách gọi trái nhau, ngoại lệ) mà không sinh sổ lý do cho mọi mục loại.
3. **Định tuyến 3 nhánh, vệ sinh `|` & CAST chuẩn:**
   - Phân nhánh `A` (đơn nghĩa), `B` (tên riêng chủ đạo + `w4_watchlist` 4 trường), `C` (bỏ dạng ngắn ở app phẳng, ưu tiên cụm dài rõ, nhưng giữ đủ dạng `C` + điều kiện để tới Direct và `W4`).
   - Chỉ nối `|` cho cùng một thực thể; giữ nguyên `canonical_id` khi chỉ đổi phạm vi; CAST xuất đúng nhân vật thật trong cảnh (không tạo tên thừa từ chuỗi con, không loại nhân vật trùng từ thường hay thiếu giới tính).
   - Soạn `STYLE.yaml` đúng 1 khóa `translation: |-`, sạch metadata, đưa chính sách khẩu ngữ/chửi thề vào style thay vì đóng băng tiếng lóng thô vào `NEGATIVE_KEEP.jsonl`.
4. **Một quyết định, nhiều đầu nhận:**
   - Trình cách dịch theo cảnh, lý do, phương án còn tranh chấp và hệ quả. Một tên đơn có thể chốt ngay trong hội thoại.
   - Chốt tự nhiên với người dùng; nếu đổi thì tính lại phần phụ thuộc.
   - Sau chốt dùng `patch term`, mở lại đầu ra và kiểm phần giao app hoặc Direct.
