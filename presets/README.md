# NWU Genre Presets (`zh -> vi`, 1-Time `NEW` Knowledge Seed)

Kho `presets/` là **nền tảng tri thức nghiệp vụ dịch thuật Trung → Việt (`zh -> vi`)** của Novel Workflow Unified (`NWU`). Đây là cẩm nang thực chiến cô đọng kinh nghiệm dịch giả Việt, đặc thù thể loại truyện mạng Trung Quốc, bẫy văn phong convert và danh mục lỗi dịch AI thực tế.

## Bốn Nguyên Tắc Vận Hành (`Zero-Bloat ≠ Zero-Knowledge`)

1. **Tri thức sâu tại kho Preset, ngữ cảnh tinh gọn lúc chạy (`Zero Auto-Drift` + `Cold-Shelf Shift-Left` + `Opt-In Refresh`):**
   - Dùng cảnh thật khi mở truyện để chọn giọng kể, quy ước và ngoại lệ đáng giữ. Ghi phần đã xác nhận vào hồ sơ truyện. Bản chụp cũ cho biết từng tham khảo gì, không tự biến lời khuyên thành quyết định.
   - Preset **KHÔNG** bị nhồi nguyên văn vào mỗi chunk `W3_DIRECT` và mọi cập nhật sau này trong `presets/` **KHÔNG bao giờ** tự động ghi đè lên truyện cũ (`Zero Live-Link`).
   - Khi nhiều bản nguồn khác nhau, so cùng cảnh và ấn bản, giữ nguyên từng bản chứng. Khi giọng thể loại xung đột, chọn theo cảnh. Từ đa nghĩa cần đối chiếu cảnh cũ và mới, tách nghĩa theo mốc. Chương dài kiểm cả hai phía chỗ nối, không lặp tiêu đề. Bảng hệ thống giữ đúng số, cột và tầng chữ.
   - **RC-06 · Đổi quyết định sau giao:** Giữ bản đã giao và bằng chứng. Chốt ấn bản và mốc áp dụng nếu chưa rõ. So tên, bí danh, xưng hô trước và sau mốc với một ngoại lệ, tránh đổi cả tên thời thơ ấu trong hồi tưởng. Kiểm lại phần sửa, xuất bản mới khi được yêu cầu. Sửa trên web cần quyền riêng.
   - Khi cần thay đổi, đối chiếu với cảnh đang gây khó và một cảnh dễ dùng sai. Giữ lựa chọn có chủ ý, ghi phạm vi áp dụng, không thay các lô cũ chỉ vì thư viện đã đổi.
2. **Sự thật trong `Source Tổng` luôn thắng Preset:** Thứ tự thẩm quyền bất biến là **`Văn bản Source thực tế > Lựa chọn của Operator tại NEW > presets/genres/`**. Nếu mẫu đọc phân tầng (`đầu – giữa – cuối`) trên `Source Tổng` cho thấy giọng văn/xưng hô thực tế khác preset, bắt buộc bám văn bản gốc.
3. **Cơ chế Lai Thể Loại (`Hybrid Genre Mixins`: `1 Primary + <= 2 Secondary Mixins`):**
   - **`primary_genre` (chọn 1):** Đặt giọng văn nền, sắc thái Hán–Việt theo lớp câu và quy ước kể cho `CANON_STYLE.md`, cặp đã xác nhận ghi ở `CAST_RELATIONS.json`.
   - **`secondary_mixins` (tối đa `2`, khác `primary_genre`, không trùng lặp):** Chỉ mượn **bẫy thuật ngữ chuyên ngành, tầng thực tại phụ và bảng kiểm QA** để đưa vào `DOMAIN_ERRORS_AND_LORE.md`.
   - **Rào chống phình `CANON_STYLE.md` (`Anti-Frankenstein Guard`):** Cấm dán gộp toàn bộ 2–3 preset vào `CANON_STYLE.md`. Ở `W2`, mọi quy tắc hay thuật ngữ mượn từ `secondary_mixins` **chỉ được nạp vào `MASTER_GLOSSARY.json` / `CANON_STYLE.md` khi thực sự xuất hiện trong `SOURCE_CLEAN.txt` của lô đang dịch**.
4. **Giữ lựa chọn riêng của truyện.** Tra cứu bằng `batch.py preset-list`. Khi hai gợi ý xung đột, chọn theo người nói, người nghe và hoàn cảnh. Chẳng hạn thầy trò xưng hô trang trọng trước cả môn phái nhưng có thể đổi giọng khi chỉ còn hai người. Kiểm lời thoại thực tế trước khi áp dụng.

## Danh Mục Kho Preset `zh -> vi` (`presets/genres/`)

| Slug | Thể loại bao phủ | Trọng tâm dịch thuật `zh -> vi` |
|---|---|---|
| [`xianxia_cultivation`](genres/xianxia_cultivation.md) | Tiên Hiệp / Tu Chân / Huyền Huyễn / Võ Hiệp Giang Hồ | Phân tầng Hán–Việt (thuật ngữ tu luyện vs lời kể), phân biệt Tiên hiệp vs Võ hiệp, tôn ti sư môn & cổ phong |
| [`game_fanfic_system`](genres/game_fanfic_system.md) | Đồng Nhân Game / Hệ Thống / Livestream / Võng Du / Đệ Tứ Thiên Tai | Phân tách 7 tầng thực tại (`REAL/GAME/UI/FORUM/PV`), giữ canon IP song song biệt danh/parody, slang mạng & số gacha |
| [`urban_modern_romance`](genres/urban_modern_romance.md) | Đô Thị / Hiện Đại / Ngôn Tình / Công Sở / Học Đường / Giới Giải Trí | Diệt triệt để giọng convert cổ phong, nhịp thoại đời thực, nấc chuyển xưng hô tình cảm, chống suy đoán giới/vai theo tag |
| [`ancient_court_sliceoflife`](genres/ancient_court_sliceoflife.md) | Cổ Đại Ngôn Tình / Cung Đấu / Trạch Đấu / Điền Văn | Ma trận tôn ti hậu cung & phủ đệ (`Đích/Thứ`, `bản cung/thần thiếp/thiếp thân/nô tỳ`), ẩn ý lễ nghi, đời sống nông gia |
| [`apocalypse_infinite_flow`](genres/apocalypse_infinite_flow.md) | Mạt Thế / Vô Hạn Lưu / Sinh Tồn / Phó Bản Quy Tắc | Độ chính xác tuyệt đối của luật phó bản/quy tắc tử vong, tách UI hệ thống sinh tồn khỏi nhịp căng thẳng thực tế |
| [`supernatural_folk_horror`](genres/supernatural_folk_horror.md) | Linh Dị / Kinh Dị Dân Gian Trung Hoa / Phong Thủy / Đạo Thuật Trừ Tà | Hệ thống thuật ngữ âm dương/bùa chú/phong thủy/tục lệ dân gian, giữ chất rùng rợn đời thường không bịa cổ trang hóa |
| [`mythology_cthulhu`](genres/mythology_cthulhu.md) | Thần Thoại / Văn Minh / Quỷ Dị Cthulhu / Tây Huyễn Cổ Thần | Ranh giới thần tính `祂` (`Ngài`) vs phàm nhân `他/她`, kỷ nguyên văn minh, tiên tri vs thực tại, phiên âm Tây huyễn có căn cứ |
| [`mystery_forensic_crime`](genres/mystery_forensic_crime.md) | Hình Sự / Pháp Y / Trinh Thám / Suy Luận | Giọng lạnh chính xác, bảo toàn manh mối/độ mơ hồ cố ý, thời gian/vị trí vết thương, tách xưng hô công vụ vs đời tư |
| [`historical_scitech`](genres/historical_scitech.md) | Lịch Sử / Quân Sự / Quyền Mưu / Khoa Kỹ Xuyên Không | Chức quan/tước vị/đơn vị cổ, chống hiện đại hóa lời thoại cổ nhân, chuẩn thuật ngữ công nghiệp/hóa học/quân giới |
| [`hybrid_rulebreaker`](genres/hybrid_rulebreaker.md) | Truyện Lai Thể Loại / Phá Khuôn / Đa Tuyến / Phản Sáo Lộ | Phương pháp tách thanh ghi theo điểm chuyển cảnh/tuyến trong nguồn, giải xung đột giọng văn & thuật ngữ |
