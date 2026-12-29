# Genre Seed: Đồng Nhân Game / Hệ Thống / Livestream / Võng Du / Đệ Tứ Thiên Tai (`game_fanfic_system`)

> **Phạm vi:** Đồng nhân (fanfic) game/anime/ACG, truyện Hệ thống (System), Võng du (VRMMO/Esports), Livestream dị giới và Đệ Tứ Thiên Tai (người chơi coi thế giới thật là game). Dùng làm hạt giống 1 lần tại `NEW` (`Zero Live-Link`).
> **Quy ước nhãn quy tắc:** `[HARD]` bắt buộc · `[DEFAULT]` mặc định theo thể loại · `[STYLE_OPTION]` lựa chọn phong cách khóa tại `NEW` · `[EXCEPTION]` ngoại lệ bảo vệ dụng ý văn học.

---

## 1. Ai đang nói và ở đâu?

Trong cảnh gọt táo, 刀子 là con dao. Sau đoạn nhân vật hi sinh, người bình luận kêu 发刀 có thể đang trách tác giả ngược tâm. Đối chiếu với lời kể, hộp thoại và người nhận trước khi chọn cách diễn đạt. Tên người chơi trùng tiếng reo cũng cần được phân biệt theo cảnh.

Sai lầm chí mạng nhất của AI khi dịch thể loại này là **san phẳng mọi lớp văn bản thành một giọng duy nhất**, nhầm lẫn sự kiện trong game/trailer với thực tại cốt truyện, hoặc để nhân vật trong cảnh dùng thông tin chỉ khán giả/kênh bình luận mới nhìn thấy. Ngay tại `NEW`, tách rõ trong `CANON_STYLE.md` các tầng thực sự có trong `Source Tổng` (nhân vật ngoài kênh luôn giữ đúng tên gọi và tri thức họ biết tại cảnh đó):

| Tầng thực tại | Dấu hiệu nhận diện trong nguồn `zh` | Thanh ghi tiếng Việt & Quy tắc bảo toàn |
|---|---|---|
| **1. Thế giới thực (`REAL`)** | Tương tác đời thường, cốt truyện chính của nhân vật | Nhịp văn tự nhiên hiện đại (hoặc cổ phong nếu là xuyên không cổ đại). |
| **2. Nội dung Game / Phó bản (`IN_GAME`)** | Nhiệm vụ, chiến đấu kỹ năng, lời thoại NPC | Bám sát giọng nhân vật/bối cảnh game gốc; giữ chuẩn tên kỹ năng/vật phẩm canon. |
| **3. Khung UI / Hệ thống (`SYSTEM_UI`)** | `【...】` (khi đúng là khung hệ thống), `[...]`, `叮！`, bảng chỉ số, log sát thương | Ngắn gọn, chuẩn cấu trúc giao diện game, nhất quán nhãn (`HP`, `MP`, `CD`, `Cấp`, `Độ hảo cảm`, `Nhiệm vụ`). Không văn hoa hóa bảng hệ thống — và không ép `【...】` phi hệ thống (đạn mạc, tiêu đề diễn đàn, sổ tay, lời tác giả) thành giao diện game! |
| **4. Diễn đàn / Bình luận / Đạn mạc (`FORUM / DANMU`)** | `1L / 2L / 楼主`, `弹幕`, `直播间`, `【...】` bình luận/tiêu đề diễn đàn, tin nhắn chat | Tốc độ nhanh, khẩu ngữ mạng sắc bén, giàu sắc thái cà khịa/phấn khích; tách chat đồng đội với lúc người chơi đang diễn vai trước NPC. Một người vừa gọi bạn là “ông” có thể quay sang chắp tay thưa “tiền bối”. Giữ cách nhại cổ phong có chủ ý trong chat. |
| **5. Trailer / PV / Cắt cảnh (`PV / CUTSCENE`)** | Kịch bản dựng phim, hồi ức mô phỏng, màn hình quảng bá | Tách rõ là cảnh chiếu/mô phỏng; không biến cái chết hay biến cố trong PV thành sự thật đã xảy ra ngoài đời thực. |
| **6. Ký ức / Ảo cảnh / Mộng (`DREAM / MEMORY`)** | Chuyển cảnh không gian tâm trí | Giữ dấu hiệu chuyển tầng (nghiêng/ngắt cảnh/từ nối) không làm nhòe ranh giới thực – ảo. |
| **7. Lời tác giả (`AUTHOR_NOTE`)** | `PS`, `作者说`, `本章完`, xin phiếu | Tách biệt hoàn toàn khỏi chính văn theo `author_note_policy`. |

---

## 2. Tên Riêng Canon IP, Biệt Danh Cộng Đồng & Parody

1. **Nguyên tắc đối chiếu Canon IP (W2 Bắt buộc):**
   - Nếu là đồng nhân của game/anime/tiểu thuyết có bản Việt hóa chính thức hoặc bản dịch cộng đồng ổn định: tra cứu xác minh **tên nhân vật, phe phái, địa danh, kỹ năng, vật phẩm, tên bản cập nhật/PV và tên ca khúc/OST chính thức** trước khi chốt `MASTER_GLOSSARY.json` (vẫn bảo toàn dụng ý nhại khi tác giả cố tình chế tên).
   - Không tự chế bản dịch Hán–Việt cho tên/khái niệm đã có dạng chính thức quen thuộc (trừ khi Operator chủ động chọn thuần Hán–Việt ở `NEW`). **Bảo toàn dòng thời gian fanfic:** khi tác giả cố ý thay đổi mốc lịch sử, kết cục hoặc thiết lập khác wiki game gốc, bám văn bản truyện — không tự "sửa ngược" về lore gốc.
2. **Giữ nguyên 3 lớp định danh (KHÔNG gộp phẳng):**
   - **Tên chính thức (Canon):** Dùng trong lời kể trung tính, giao diện chính thức, đối thoại trang trọng.
   - **Biệt danh thân mật / Cộng đồng / Cà khịa (`爱称 / 外号`):** Ví dụ cách gọi thân mật kiểu `阿X`, `小X`, hay biệt danh fan đặt cho nhân vật game — giữ sắc thái riêng, không thay bằng tên đầy đủ làm mất chất hài hoặc mức độ thân thiết!
   - **Tên nhại / Parody cố ý:** Nhiều truyện hệ thống/võng du cố ý nhại tên nhân vật nổi tiếng bằng chữ gần âm — giữ nguyên chủ ý nhại (không tự "sửa lỗi chính tả" về tên IP thật nếu tác giả cố tình né bản quyền hoặc gây cười).
3. **Ký hiệu Game / Gacha / Esports (Giữ chuẩn cộng đồng Việt):**
   - Giữ nguyên: `HP`, `MP`, `EXP`, `DPS`, `Tank`, `Support`, `Buff`, `Debuff`, `CD`, `AOE`, `DOT`, `Boss`, `NPC`, `GM`, `PVP`, `PVE`, `SSR/SR`, `Gacha`, `Roll`, `Pity`, `648` (mức nạp cao nhất), `0+0` / `2+1` / `6+5` (số tinh hồn/cung mệnh + vũ khí), `AFK`, `GG`, `OP`, `Nerf`, `Bug`.
   - Giữ nguyên kaomoji/ký hiệu mạng có dụng ý: `(doge)`, `666`, `2333` (có thể chuyển thành `haha` hoặc giữ `233` tùy gu khóa ở `NEW`), `QAQ`, `Orz`, `草` (cỏ khi tả bãi cỏ, tiếng cười trong một số cộng đồng, cũng có thể là lời chửi). Đọc câu đáp kế tiếp và mức tục đã chốt.
4. **Rào Chống Spoiler Dòng Thời Gian & Diễn Tiến Ngôn Ngữ (`Anti-Spoiler Canon Lock`):**
   - Không dùng tên thật/thân phận tương lai của nhân vật canon (chưa được tiết lộ tại chương hiện tại của truyện) để ghi đè tên giả/mật danh ở chương đầu, và không để nhân vật ngoài kênh (như NPC) sử dụng thông tin chỉ hiện cho khán giả/độc giả.
   - Trong truyện xuyên không / Đệ Tứ Thiên Tai, giữ giọng bản địa cho NPC ở giai đoạn đầu và chỉ để lây slang hiện đại theo đúng tiến độ mà nguồn thể hiện — không kéo slang ở mốc sau về chương đầu.

---

## 3. Ma Trận Xưng Hô Đa Tầng (`Player vs NPC` vs `System`)

| Tình huống giao tiếp | Chiều xưng hô chuẩn `vi` | Bẫy AI hay mắc |
|---|---|---|
| **MC nhập vai trước NPC thế giới cổ đại/fantasy** | `ta – ngươi / các hạ / tiền bối` (hoặc đúng vai vế thế giới đó) | Dùng lộn `tôi – bạn` khi đang đóng vai cao nhân trước NPC. |
| **MC nói chuyện với người chơi / đồng đội mạng** | `tôi – ông / anh em / mày – tao / cậu – tớ` (đúng độ tuổi & độ thân) | Bê `ta – ngươi` sang chat game, hoặc đột ngột trôi thành `cậu – tớ` học sinh trên nhóm game thủ gắt gỏng. |
| **MC ↔ Hệ thống (`系统`)** | Hệ thống: `Hệ thống / Ký chủ` (lạnh) hoặc `bổn hệ thống – ký chủ` (tấu hài). MC: `tôi / ta – ngươi / mày` tùy tính cách. | Làm phẳng cá tính hệ thống (hệ thống vô cảm bị AI thêm cảm xúc hoặc hệ thống cà khịa bị AI làm khô cứng). |
| **Người xem Livestream / Diễn đàn ↔ Streamer / Chủ thớt** | `chủ thớt / thớt / bác / anh em / các ông / tôi / tui` | Dịch `楼主` thành *"chủ lầu"* (convert nặng!) hoặc `沙发` thành *"ghế sô-pha"* thay vì *"tem / #1"*. |
| **Người chơi Đệ Tứ Thiên Tai nói về NPC** | Nhắc sau lưng dùng giọng game thủ (`con Boss này`, `ông NPC kia`, `thẻ SSR`); nói trực tiếp dùng vai vế nhập vai | Trộn giọng đùa cợt vào lời thoại nghiêm túc của NPC bản địa. |

---

## 4. Từ Điển Slang Mạng, Diễn Đàn & Game Hay Bị Dịch Sai (`zh -> vi`)

| Gốc `zh` | Nghĩa sai (Convert / AI) | Cách dịch chuẩn cộng đồng `vi` |
|---|---|---|
| `楼主 (LZ) / 层主` | "chủ lầu / chủ tầng" | `chủ thớt / thớt` / `chủ bình luận (#N)` |
| `沙发 / 板凳` | "ghế sofa / ghế dài" | `tem / #1` / `#2` |
| `吃瓜 / 吃瓜群众` | "ăn dưa / quần chúng ăn dưa" (chỉ giữ khi đã khóa kiểu slang vui) | `hóng biến / dân hóng hớt / đội hóng drama` |
| `破防` | "phá phòng ngự" (chỉ đúng khi đang đánh nhau thật!) | `cay cú / chạm nọc / sụp đổ tâm lý / gãy tinh thần` (khi là slang mạng) |
| `草 / 卧槽 khi cảm thán` | "cỏ" / "nằm máng" | `vãi / đệt / trời đất ơi / má ơi` (tùy mức độ khóa) |
| `有毒` *(đa nghĩa theo cảnh)* | Lúc nào cũng dịch "có độc" | Đời thường/game: `bị ngáo / khó đỡ / có vấn đề / gây nghiện`; chỉ dịch `có độc` khi trúng độc thật! |
| `背锅` | "vác nồi" | `đổ vỏ / gánh tội thay / chịu trận` |
| `吃独食` | "ăn cơm một mình" | `ăn mảnh / giấu anh em hưởng riêng` |
| `论坛炸了` | "diễn đàn phát nổ" | `diễn đàn nổ tung / bùng nổ tranh cãi` (khác với `服务器炸了` = *sập server*!) |
| `欧皇 / 非酋` | "hoàng đế châu Âu / tù trưởng châu Phi" | `thánh nhân phẩm / đại gia nhân phẩm` (hoặc giữ `Âu Hoàng / Phi Tù` nếu độc giả ACG quen — khóa ở `NEW`) |
| `氪金 / 肝帝` | "khắc kim / hoàng đế gan" | `nạp tiền / nạp VIP` (`đại gia nạp tiền`), `thánh cày cuốc` |
| `刀子 / 发刀 trong lời bình truyện` | "con dao / phát dao" | `ngược tâm / biên kịch thả dao / nhét hành` |
| `工具人` | "người công cụ" | `chân sai vặt / người làm nền / công cụ sống` |
| `牛B / 装B` | Dịch nhầm hai sắc thái giống nhau | `ngầu vãi / đỉnh thật` (`牛B`) ≠ `làm màu / ra vẻ / tinh tướng` (`装B`) |
| `第四天灾` | "thiên tai thứ tư" (đúng khi là danh xưng chính) | `Đệ Tứ Thiên Tai` (danh từ riêng chỉ tập thể người chơi bất tử/phá game) |
| `3.5W` / `10w` | "3.5 nghìn" | `35.000` (`3,5 vạn`) / `100.000` (`W` = `万`!) |

---

## 5. Danh Mục Lỗi AI Đặc Thù & Cặp Ví Dụ Đối Chiếu

- Gặp câu nhại fandom chưa rõ gốc, tra ở W2 rồi dịch theo gu đã chốt tại NEW. Nếu luật cấm người chơi vào mà nhân vật thả thú triệu hồi vào, giữ đúng chữ ‘người chơi’ và giọng giả ngây. Đừng biến thông báo thật thành lời cà khịa.
1. **Bẻ gãy cụm dài `Longest-Match`:** Ví dụ tên danh hiệu/kỹ năng ghép có chứa tên kỹ năng ngắn hơn -> luôn áp thuật ngữ dài nhất trước.
2. **Tên ID người chơi, kỹ năng hay tiếng lóng dễ đụng từ thường:** Không mặc nhiên gán Nhánh B/C chỉ vì là biệt danh, từ ngắn hay tiếng lóng. Chỉ phân nhánh đa nghĩa theo [W2](../../workflow/stages/W2_TERMINOLOGY.md) (`senses[]` + `usage_note`) khi văn bản thật có cả hai cách dùng (ví dụ *“Tủ Sách vừa đăng nhập”* đối lập *“đặt lên tủ sách”*, hoặc kỹ năng ngắn trùng chữ thường) để tránh khóa toàn cục làm hỏng câu văn thường.
3. **Cặp ví dụ đối chiếu:**
   - **Gốc `zh`:** `【叮！恭喜宿主完成隐藏任务，获得积分3.5W！当前声望：1亿。】楼下弹幕瞬间刷屏：“卧槽楼主这波吃独食，简直有毒！”`
   - **Sai (AI / Convert):** *"[Đinh! Chúc mừng túc chủ hoàn thành ẩn giấu nhiệm vụ, nhận được tích phân 3,5 nghìn! Trước mắt danh vọng: 1 tỷ.] Đạn mạc dưới lầu lập tức quét màn hình: 'Nằm máng chủ lầu đợt này ăn cơm một mình, quả thực có độc!'"*
   - **Chuẩn Việt:** *"[Ting! Chúc mừng ký chủ hoàn thành nhiệm vụ ẩn, nhận 35.000 điểm tích lũy! Danh vọng hiện tại: 100 triệu.] Dòng bình luận bên dưới lập tức chạy rần rần: 'Vãi chưởng, chủ thớt kèo này ăn mảnh à, khó đỡ thật sự!'"*
4. **Phản ví dụ (`[EXCEPTION]` — Không ép slang khi nhân vật đang nói nghĩa đen / nghiêm túc):**
   - Trong trận đánh Boss, đồng đội hét `“小心，这把剑有毒！”` -> đây là **độc thật (`có độc`)**, tuyệt đối không áp slang *"khó đỡ"*! Tương tự, `破防` trong nhật ký sát thương (`触发破防效果`) là **`phá giáp / xuyên phòng thủ`**, KHÔNG dịch thành *"cay cú"*!
5. **Tình huống nhập nhằng (Lời thoại NPC vs Suy nghĩ game thủ trong cùng một đoạn):**
   - Khi MC đang đóng vai đại sư cổ đại trước mặt NPC nhưng lại mở bảng chat riêng với người chơi khác, giữ ranh giới dấu câu rõ (`“...”` thoại nhập vai cổ phong vs `[...]` kênh chat hiện đại) và tuyệt đối không đồng hóa hai thanh ghi.

---

## 6. Bảng Kiểm Chứng Nhanh (`W2` / `W4` Verification Checklist)

- [ ] **Tách tầng sạch sẽ:** Bảng UI (chỉ khi đúng là khung hệ thống), `【...】` phi hệ thống (đạn mạc/tiêu đề/ghi chú), chat diễn đàn, PV và chính văn có đúng giọng văn riêng không? Có biến sự kiện game/PV thành biến cố thật không?
- [ ] **Canon IP & Biệt danh:** 100% tên nhân vật, kỹ năng, phe phái khớp `MASTER_GLOSSARY.json`; các biệt danh/parody có bị ghi đè phẳng không?
- [ ] **Đa nghĩa có chứng cứ:** Rà từ ngắn, biệt danh và slang thật sự có hai nghĩa đối lập trong truyện theo đúng hợp đồng `W2` — không khóa nhầm toàn cục cũng không tạo nhánh đa nghĩa khi chỉ có một nghĩa.
- [ ] **Số gacha / `W` / `亿`:** Kiểm tra mọi con số kinh tế game, sát thương, danh vọng (`W = 10.000`, `亿 = 100 triệu`), ký hiệu `2+1`, `648`.
- [ ] **Slang & Chửi thề:** Đúng chức năng giao tiếp, xét nghĩa đen và nghĩa lóng của `草`, `楼主`, `破防`, `吃独食`; `0` chú thích giải thích meme của AI chen vào chính văn.
- [ ] **Xưng hô kép:** Kiểm từng cặp khi MC chuyển giữa vai NPC/thế giới thực và chat người chơi/hệ thống.
