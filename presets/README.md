# NWU Genre Presets (`zh -> vi`, 1-Time `/new` Seed)

Kho `presets/` cung cấp **mảnh khởi tạo văn phong & bẫy dịch thuật theo thể loại truyện Trung -> Việt** cho lệnh `/new`.

## Ba Nguyên Tắc Bất Biến
1. **Đọc 1 lần làm điểm tựa lúc `/new` (Zero Live-Link):** Agent chỉ đọc preset phù hợp **một lần** để định hình cấu trúc ban đầu cho `novels/<novel_id>/CANON_STYLE.md` và `DOMAIN_ERRORS_AND_LORE.md`. Mọi cập nhật tương lai của `presets/` trên GitHub **không bao giờ** tự động ghi đè lên các truyện đã khởi tạo trước đó.
2. **Sự thật trong `Source Tổng` luôn thắng Preset:** Nhiều truyện Trung Quốc cố tình phá thể loại hoặc pha trộn nhiều dòng truyện. Nếu đọc mẫu phân tầng trên `Source Tổng` thấy văn phong/xưng hô thực tế khác preset, bắt buộc bám sát văn bản thật.
3. **Thuần thể loại — Cấm rò truyện riêng & PII:** Mọi file trong `presets/genres/` tuyệt đối chỉ chứa quy chuẩn chung của thể loại, **không** đưa tên riêng nhân vật/địa danh của bất kỳ bộ truyện cụ thể nào, tên tác giả cá nhân hay đường dẫn máy riêng. Cộng đồng có thể đóng góp thêm thể loại mới via PR sạch theo khung này.

## Cơ Chế Lai Thể Loại (`Hybrid Genre Mixins`: `1 Primary + <= 2 Secondary Mixins`)
Các bộ truyện dài thường kết hợp 2–3 dòng thể loại (ví dụ: *Tiên hiệp + Hệ thống* = `xianxia_cultivation` + `game_fanfic_system`, *Đô thị + Pháp y/Hình sự* = `urban_modern_romance` + `mystery_forensic_crime`, *Lịch sử + Khoa kỹ* = `historical_scitech` + mixin chuyên ngành). Thay vì gộp cơ học nhiều bộ preset gây phình `STYLE.yaml`, NWU hỗ trợ khai báo tùy chọn trong `NOVEL_PROFILE.json` (`100%` tương thích ngược với hồ sơ cũ không có 2 trường này):

- **`primary_genre` (chọn 1):** Đặt giọng văn nền, nhịp câu và khung đại từ mặc định trong `CANON_STYLE.md`.
- **`secondary_mixins` (tối đa `2`, khác `primary_genre`, không trùng lặp):** Chỉ mượn **bẫy lỗi đặc thù & bộ lọc thuật ngữ chuyên ngành** (ví dụ: khung thông báo hệ thống, thuật ngữ pháp y/điều tra, đơn vị đo & thuật ngữ khoa kỹ) để lưu vào `DOMAIN_ERRORS_AND_LORE.md` và đối chiếu ở `W2`.
- **Chống phình `STYLE.yaml` (`Anti-Frankenstein Guard`):** Cấm dán gộp toàn bộ nội dung 2–3 preset vào `STYLE.yaml`. Ở `W2`, mọi thuật ngữ hay ghi chú mượn từ `secondary_mixins` **chỉ được đưa vào `BATCH_GLOSSARY.json` / `STYLE.yaml` khi thực sự xuất hiện trong `SOURCE_CLEAN.txt` của lô đang dịch**.

### Danh Mục Preset Hiện Có (`presets/genres/`)
- [xianxia_cultivation.md](genres/xianxia_cultivation.md) (`xianxia_cultivation`) — Tiên hiệp / Tu chân / Huyền huyễn
- [game_fanfic_system.md](genres/game_fanfic_system.md) (`game_fanfic_system`) — Hệ thống / Đồng nhân Game / Võng du
- [urban_modern_romance.md](genres/urban_modern_romance.md) (`urban_modern_romance`) — Đô thị / Hiện đại / Ngôn tình
- [mythology_cthulhu.md](genres/mythology_cthulhu.md) (`mythology_cthulhu`) — Thần thoại / Cthulhu / Quỷ dị
- [mystery_forensic_crime.md](genres/mystery_forensic_crime.md) (`mystery_forensic_crime`) — Hình sự / Pháp y / Trinh thám
- [historical_scitech.md](genres/historical_scitech.md) (`historical_scitech`) — Lịch sử / Quân sự / Khoa kỹ
- [hybrid_rulebreaker.md](genres/hybrid_rulebreaker.md) (`hybrid_rulebreaker`) — Lai thể loại sâu / Phá khuôn
