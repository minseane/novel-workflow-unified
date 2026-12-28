# Genre Seed: Truyện Lai Thể Loại / Phá Khuôn / Đa Tuyến / Phản Sáo Lộ (`hybrid_rulebreaker`)

> **Phạm vi:** Các bộ tiểu thuyết cố tình pha trộn nhiều dòng thể loại đối nghịch (ví dụ: *Tu tiên + Livestream diễn đàn*, *Cổ đại cung đình + Kinh dị quy tắc*, *Đô thị hiện đại + Thần thoại Cthulhu*, *Khoái xuyên qua nhiều thế giới khác biệt hoàn toàn*), hoặc tác phẩm chủ động bẻ ngược sáo lộ (phản sáo lộ / giải cấu trúc / meta-fiction / người kể chuyện không đáng tin cậy). Dùng làm hạt giống 1 lần tại `NEW` (`Zero Live-Link`).
> **Quy ước nhãn quy tắc:** `[HARD]` bắt buộc · `[DEFAULT]` mặc định · `[STYLE_OPTION]` lựa chọn phong cách · `[EXCEPTION]` ngoại lệ bảo vệ dụng ý văn học.

---

## 1. Nguyên Tắc Tối Thượng: Thực Chứng Từ `Source Tổng` Thắng Mọi Nhãn Thể Loại

Khi chọn `hybrid_rulebreaker` (hoặc ghép `1 Primary + <= 2 Secondary Mixins`), sai lầm lớn nhất của AI là **áp một giọng văn "trung bình cộng" nhạt nhẽo cho toàn bộ truyện**, hoặc để giọng của tuyến này tràn sang phá hỏng tuyến kia.

1. **`[HARD]` Lấy Mẫu Theo Điểm Chuyển Tại `NEW`:**
   - Mở cảnh thật ở đầu truyện, giữa truyện, các điểm chuyển tập/chuyển giọng và cuối truyện (đọc hết nếu nguồn ngắn vừa sức theo `NEW.md`) để xác định bộ truyện đổi giọng **xen kẽ trong cùng một cảnh** hay đổi theo **từng đại thế giới / tuyến (`快穿 / 诸天流`)**.
2. **`[HARD]` Tách Thanh Ghi Đúng Nơi Lưu (`Register Partitioning`):**
   - Trong `CANON_STYLE.md`, ghi rõ **dấu hiệu nhận diện đổi giọng** của từng tuyến và ranh giới giao thoa (`Seam / Bleed-Through`: điều gì được phép tràn qua tạo tương phản và điều gì **CẤM** tràn qua — không ép kẻ bảng cứng hay nhồi danh sách tên/xưng hô vào Canon). Tên riêng lưu tại `MASTER_GLOSSARY.json`, cặp xưng hô có hướng lưu tại `CAST_RELATIONS.json`, bẫy và phản ví dụ lưu tại `DOMAIN_ERRORS_AND_LORE.md`; không sinh thêm tệp mới theo từng thế giới.
3. **`[HARD]` Quản Trị Xung Đột Giữa Các Chiều (`Conflict Precedence`):**
   - Khi quy tắc của hai thể loại đụng nhau trong cùng một câu, giải quyết theo thứ tự bất biến:
     1. **Đúng nghĩa & dụng ý nghệ thuật của cảnh hiện tại** (hài châm biếm, bất an, trang nghiêm, hay phá bức tường thứ tư).
     2. **Bản sắc của người nói / nguồn phát ngôn** (khung hệ thống nói giọng hệ thống; cổ nhân nói giọng cổ nhân; nhân vật xuyên không giữ nét riêng của mình).
     3. **Khóa `MASTER_GLOSSARY.json` & `NEGATIVE_KEEP.jsonl`** (tên riêng và ngoại lệ ưu tiên trên quy tắc chung).
     4. **`Primary Genre`** đặt nền lời kể; **`Secondary Mixin`** chỉ cung cấp từ điển chuyên ngành và bẫy QA cho đúng phân đoạn có mặt.

---

## 2. Xử Lý 4 Kiểu Phá Khuôn Khó Nhất Đối Với AI

| Kiểu phá khuôn | Dấu hiệu trong nguồn `zh` | Lỗi AI hay mắc nhất | Chiến lược xử lý chuẩn `vi` |
|---|---|---|---|
| **1. Khoái xuyên / Chư thiên lưu (`快穿 / 诸天`)** | Mỗi arc 30–100 chương nhảy sang 1 thế giới hoàn toàn khác (cổ đại -> tinh tế -> mạt thế -> vườn trường) | Kéo xưng hô và thuật ngữ của thế giới trước sang thế giới sau! | `[HARD]` Gắn phạm vi chương/mốc cho tên riêng trong `MASTER_GLOSSARY.json` và cặp xưng hô trong `CAST_RELATIONS.json`, ghi dấu hiệu đổi giọng ở `CANON_STYLE.md`; tra đọc preset thể loại tương ứng ở `W2` trước khi dịch arc mới (không sinh tệp riêng theo thế giới). |
| **2. Phản sáo lộ / Tự giễu / Meta-fiction (`反套路 / 吐槽`)** | Nhân vật cố ý chế giễu mô-típ tu tiên, tổng tài, hệ thống hoặc phá bức tường thứ tư nói với độc giả | AI dịch nghiêm túc quá mức làm chết sạch lớp hài châm biếm, hoặc biến giọng mỉa mai thành khen thật! | `[DEFAULT]` Giữ nguyên sự khập khiễng cố ý giữa "ngôn từ sáo lộ được nhại" và "phản ứng tỉnh táo của nhân vật"; không tự làm văn hay hóa câu tấu hài. |
| **3. Người kể chuyện không đáng tin cậy (`不可靠叙述者`)** | Nhân vật tự kể khác với sự thật, cố ý dùng từ né tránh, tự lừa dối mình hoặc lẫn lộn thực – ảo | AI tự ý "sửa logic" câu kể cho hợp lý hoặc diễn giải rõ sự thật sớm hơn tác giả! | `[EXCEPTION]` Giữ nguyên mọi câu nói vòng vo, tự mâu thuẫn, rào đón (`似乎`, `大概`, `我确定`); ghi nhận vào `DOMAIN_ERRORS_AND_LORE.md` để `W4` không sửa nhầm thành lỗi dịch! |
| **4. Chuyển tông đột ngột (`Tone Whiplash`)** | Đang hài hước nhẹ nhàng bỗng cắt cái rụp sang kinh dị lạnh gáy hoặc bi kịch tàn khốc | AI làm mềm cú chuyển tông bằng từ nối êm ái hoặc vẫn giữ giọng bông đùa ở câu rợn người! | `[HARD]` Tôn trọng tuyệt đối điểm ngắt nhịp (câu ngắn, đoạn 1 dòng, ngắt cảnh `***`), chuyển thanh ghi dứt khoát ngay đúng câu đổi tông của nguyên tác. |

---

## 3. Rào Chống Phình `CANON_STYLE.md` (`Anti-Frankenstein Guard`) & Khai Thác Tri Thức Đường Dài

- **`[HARD]` Không nhồi 3 preset vào 1 file:** Khi khởi tạo `NEW`, chỉ trích lọc đúng các quy tắc đã được chứng minh xuất hiện trong giai đoạn hiện tại vào `CANON_STYLE.md`.
- **`[DEFAULT]` Truy xuất tri thức theo chặng (`Cold-Shelf Reference` tại `W2`):** Nếu truyện dài 1.500 chương đến chương 500 mới mở một tuyến thể loại hoàn toàn mới (ví dụ đang Đô thị bỗng mở arc Cung đấu hoặc Pháp y), ở bước `W2` của lô mới, Agent chủ động tra cứu chỉ-đọc preset thể loại tương ứng trong `presets/genres/` để rút đúng bộ thuật ngữ/xưng hô cần thiết cho lô mới mà **không** phải nhồi toàn bộ từ chương 1!

---

## 4. Ví Dụ Đúng/Sai & Phản Ví Dụ (`[EXCEPTION]`)

- **Tình huống Lai (Tu tiên + Diễn đàn người chơi):**
  - **Gốc `zh`:** `清微真人拂袖冷哼：“尔等宵小，也敢觊觎本座洞府？”弹幕瞬间炸锅：【笑死，老登急了】【前排兜售瓜子，坐等大佬把这波装逼怪打成表情包！】`
  - **Sai (AI đồng hóa 1 giọng):** *"Thanh Vi Chân Nhân phất tay áo hừ lạnh: 'Các ngươi tiểu nhân mà cũng dám nhòm ngó động phủ của tôi à?' Đạn mạc lập tức sôi trào: [Thật nực cười, tiền bối đã nổi giận] [Hàng đầu bán hạt dưa, ngồi đợi cao nhân đánh kẻ khoe khoang này]."* (Phá sạch cả 2 giọng!)
  - **Chuẩn Việt:** *"Thanh Vi Chân Nhân phất tay áo hừ lạnh: “Lũ tiểu nhân các ngươi mà cũng dám nhòm ngó động phủ của bản tọa?” Dòng bình luận lập tức bùng nổ: [Cười chết mất, lão già cay cú rồi kìa] [Hàng đầu bán hạt dưa đây, ngồi hóng cao thủ đập gã thích làm màu này thành ảnh chế!]"*
- **Phản ví dụ (`[EXCEPTION]` — Không tự chữa lỗi văn có dụng ý):** Nếu tác giả cố ý viết một đoạn báo cáo giả cổ trộn từ hiện đại để tạo hiệu ứng hài hước (như *"Thánh chỉ ban rằng: tên này hôm nay lại cúp làm"*), **giữ nguyên độ lệch giọng đó** thay vì sửa cho chuẩn cổ trang!
- **Tình huống nhập nhằng (Ambiguous — Giao thoa thuật ngữ và xưng hô liên tuyến):** Cùng một thuật ngữ như `深渊` (*Thâm Uyên* thực thể thần thoại ở Tuyến A vs tên hầm ngục game ở Tuyến B vs vực sâu vật lý) phải tách nghĩa và điều kiện áp dụng theo [W2](../../workflow/stages/W2_TERMINOLOGY.md) (`senses[]` + `usage_note` trong `MASTER_GLOSSARY.json`) thay vì áp 1 nghĩa toàn cục; còn chuyển sắc thái đại từ như `您` (kính trọng thật ở thế giới cổ đại vs mỉa mai trêu chọc trên diễn đàn) ghi ở `CAST_RELATIONS.json` và dấu hiệu đổi giọng ở `CANON_STYLE.md` (không đẩy đại từ thường vào Master).

---

## 5. Bảng Kiểm Chứng Nhanh (`W2` / `W4` Verification Checklist)

- [ ] **Phân vùng thanh ghi rõ ràng:** Mỗi tuyến/thế giới/tầng thực tại có đúng giọng kể trong `CANON_STYLE.md` và cặp trong `CAST_RELATIONS.json` không? Có bị "tràn giọng" trái phép không?
- [ ] **Bảo toàn độ lệch có chủ đích:** Các cú chuyển tông đột ngột, đoạn nhại sáo lộ và điểm tương phản xuyên không có còn sắc bén như nguyên tác không?
- [ ] **Kiểm xung đột thuật ngữ & đại từ liên tuyến:** Thuật ngữ đa nghĩa liên tuyến (`深渊`, `灵气`, `boss`...) đã ghi rõ `senses[]` + `usage_note` theo `W2` trong `MASTER_GLOSSARY.json`, và chuyển xưng hô/tôn xưng (`您`, `đại nhân`) đã khóa đúng ở `CAST_RELATIONS.json` / `CANON_STYLE.md` chưa?
- [ ] **Đúng ranh giới Arc (với truyện Khoái xuyên / Chư thiên):** Đổi thế giới mới đã cập nhật lại bảng xưng hô và glossary phạm vi arc mới chưa?
- [ ] **Không làm phẳng `Unreliable Narrator`:** Các chi tiết mâu thuẫn cố ý trong lời kể vẫn còn nguyên vẹn, không bị AI "hợp lý hóa".
