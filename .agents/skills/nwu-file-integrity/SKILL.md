---
name: nwu-file-integrity
description: "Thao tác tệp an toàn cho NWU: khởi tạo và giữ bản nháp W4, áp sửa có kiểm soát, gộp và hoàn tác tri thức truyện, xuất w5-export --chapters và thao tác Hako có xác minh."
---

# `nwu-file-integrity` (An toàn tệp, sửa có kiểm soát, xuất bản và Hako)

Làm theo [CLI_INTERFACE.md](../../../workflow/helpers/CLI_INTERFACE.md) và các tài liệu stage (`W4_READER_QA.md`, `W5_CORRECTION_EXPORT.md`, `W6_LEARNING.md`):

1. **Bảo vệ bản gốc và bản nháp W4:**
   - Giữ bất biến `SOURCE` và `RAW0`.
   - Trong W4, tạo bản làm việc bằng `nwu.py batch begin-w4 [--chapters]` (`staging/W4.txt`), mọi chỉnh sửa W4 áp bằng `patch apply-reader --draft`, giữ nguyên nháp cho tới khi người dùng chốt thật rồi mới chạy `batch accept-w4 --accept <candidate_sha>`.
2. **Sửa an toàn, khóa dùng chung và hoàn tác:**
   - Dưới khóa dùng chung, kiểm tra đúng `before`, đường dẫn hợp lệ, `NEGATIVE_KEEP.jsonl`, pending và sửa hợp lệ đã có; nếu có intent đang dở dang thì kiểm tra trước khi phục hồi, không tự replay khi chỉ đọc.
   - Dùng `guarded_patch.py apply-reader` cho sửa chính xác (hỗ trợ hunk nhiều dòng; câu lặp bắt buộc kèm đoạn kề). Chỉ dùng `bulk-replace` cho biến đổi rõ ràng sau khi xem trước và đối chiếu ngoại lệ.
- `python -B nwu.py patch apply-reader --novel demo --chapter 1 --before "Anh gật đầu." --after "Anh lắc đầu."`
3. **Xuất đúng phạm vi (`w5-export --chapters`):**
   - Chỉ tạo đúng chương, edition và định dạng người dùng yêu cầu; không ghi đè bản xuất cũ.
   - Xác minh bằng cách **mở lại tệp sau ghi** (thứ tự, ranh giới, encoding, lời tác giả, liên kết note, mục lục EPUB, thành phần trong ZIP, hướng chữ RTL khi áp dụng). Xuất cục bộ không đồng nghĩa đã đăng web hay đã lưu Drive.
4. **Thao tác Hako (`publishers/hako.py`):**
   - Tách khâu xem trước / lập kế hoạch (`inspect`, `export-bundle`, `manage` preview, `sync --packet`) với khâu ghi thật (`--apply` chỉ chạy khi người dùng đồng ý rõ đúng đích và phạm vi).
   - Khi sửa bài đã đăng (`sync --packet` hoặc `manage edit`), dựng từ **nền remote hiện thời**, giữ delta trước/sau của bản remote gần nhất để hoàn tác đúng phần AI sửa, tôn trọng chờ `429`, dùng `reconcile` khi kết quả chưa rõ và dọn toàn văn tạm sau khi xác minh xong.

Mã thoát chuẩn, giao thức khóa/intent, quy tắc gộp 7 tệp tri thức và danh mục kiểm tra sau xuất/remote: xem [patch-regression.md](./references/patch-regression.md).
