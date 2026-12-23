---
name: nwu-reader-qa
description: "Thực thi biên tập song ngữ W4 (begin-w4, radar scan --draft, slice-window --mode w4-semantic tích hợp góc nhìn độc giả thuần Việt, sweep-family, patch apply-reader --draft, Independent QA phương án A với build-review-pkg và accept-w4) và sửa theo lượt W5 cho bản dịch Trung–Việt. Giao thao tác tệp cho nwu-file-integrity và học rút kinh nghiệm cho nwu-lesson-repair."
---

Trong window.json, số trong terms là chỉ mục từ 0 vào shared_terms của cùng gói. Đọc cả mục dùng chung theo thứ tự của chương. Cách tra này cũng áp dụng cho independent.json.

# `nwu-reader-qa` (W4 & W5 — Biên tập và kiểm chất lượng)

Sửa Reader đã chốt theo workflow/stages/W5_CORRECTION_EXPORT.md. Dùng cách đọc cảnh của W4 cho chỗ cần sửa, không tự mở lại cả W4.

Làm theo đúng hợp đồng chuẩn tại [W4_READER_QA.md](../../../workflow/stages/W4_READER_QA.md) và [W5_CORRECTION_EXPORT.md](../../../workflow/stages/W5_CORRECTION_EXPORT.md):

1. **Nguyên tắc nền:** Chỉ soát và sửa từ bản nền có sẵn — không dịch mới từ đầu, không sửa `SOURCE`/`RAW0`, không thay hàng loạt mù (`Replace All`), không suy radar sạch là đã soát, và không đổi tên tự kiểm thành kiểm độc lập.
2. **Luồng W4 (biên tập trên nháp + kiểm độc lập phương án A):**
   - Mở phiên mới sau W3, chạy `python -B nwu.py batch begin-w4 [--chapters]` tạo `staging/W4.txt` và giữ nguyên bản nháp đến khi chốt.
   - Quét tín hiệu bằng `radar scan --draft`; cắt cửa sổ đọc song ngữ đủ 100% phạm vi bằng `batch slice-window --mode w4-semantic` (mặc định đọc nháp), tích hợp trọn vẹn góc nhìn độc giả thuần Việt ngay trong lần đọc song ngữ (vẫn đọc w4-native toàn phạm vi sau đó).
   - Khi thấy lỗi lặp, dò hai chiều nguồn–đích bằng `radar.py sweep-family`; Main tổng hợp và áp sửa trên nháp qua `patch apply-reader --draft`.
   - Dựng gói kiểm độc lập phương án A bằng `batch build-review-pkg --json --novel N --batch B --out-dir D [--keep FILE]` (đọc `read_parts` trước), giao cho người kiểm thực sự tách khỏi người sửa.
   - Trình kết quả thực trong trao đổi để **người dùng chốt thật** theo phạm vi, rồi AI chạy guard kỹ thuật `batch accept-w4 --accept <candidate_sha của bản user nhận>`.
3. **Luồng W5 (sửa qua nhiều lượt & kiểm trước xuất):**
   - Áp dụng cùng phương pháp đọc–sửa của W4 nhưng giữ đúng phạm vi yêu cầu của W5; mỗi lượt đọc từ tệp mới nhất, không tự rà lại toàn lô và không gọi Independent QA như W4.
   - Với yêu cầu chỉ xuất (`export-only`), giữ nguyên Reader; kiểm tra lời tác giả, cảnh báo tục/nhạy cảm và thành phẩm sau khi xuất.
4. **Inline note `[[note: ...]]`:** Đối chiếu từng chú thích với nguyên tác và điểm neo trong ngữ cảnh; phát hiện neo thiếu/trùng hoặc dấu ngoặc hỏng; bảo toàn trích dẫn nguyên ngữ có chủ ý. Giao sửa tệp cho `nwu-file-integrity`; QA không tự gửi thay đổi lên trang đăng.

Phân loại lỗi, quy tắc `NEGATIVE_KEEP` hẹp, tiêu chí chọn `--keep`, trình bày trước/sau và ma trận W5: xem [qa-evidence-negative-keep.md](./references/qa-evidence-negative-keep.md).


Phiên mới, soát song ngữ toàn phạm vi. Đọc đích rồi nguồn ngay từng cảnh. Nếu mất ý hoặc đảo trật tự, dựng lại diễn tiến từ nguồn. Khi cuối chương đổi người nghe, mở tới lời đáp hoặc hành động. Người nghe có tham gia chính hành động này không? Cùng phe vẫn có thể phải dùng “chúng tôi”. So cả ca đối lập và các vị trí cùng họ. Bản đã chốt vẫn đọc và xuất được khi soát lại.

Independent đọc tuần tự đủ read_part_*.md, mở independent.json nếu thiếu hoặc nghi lệch. Kiểm từ nền thật đến nháp đã ghép, mọi sửa và ý giữ có hệ quả kể cả bên trong dòng sửa. --keep nhận đường dẫn tệp UTF-8 chứa [{"chapter_id":1,"line":4}], dòng vật lý toàn nháp từ 1. Máy lấy câu. Không đưa lời biện hộ. Sau kiểm, mọi sửa đáng kể của Main hay theo góp ý phải được người độc lập đọc lại đúng phần đổi cùng nguồn, cảnh, KEEP và họ liên quan. Không tự nghiệm thu, không lặp toàn lô. Chỉ thay Reader sau Gate trên đúng nháp. Thiếu độc lập giữ nháp và báo.

W4 dùng cửa sổ w4-native trước Independent theo stage. Main đọc stage một lần, người soát chỉ mở gói, role và ngữ cảnh cần đối chiếu.

Trước xuất sau sửa, kiểm phủ định cả họ theo W5.
