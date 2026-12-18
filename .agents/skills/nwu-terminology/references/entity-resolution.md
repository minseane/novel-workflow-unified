# Tài Liệu Giải Quyết Thực Thể & Soạn Hướng Dẫn Giọng (`nwu-terminology`)

Các quy tắc nghiệp vụ, ví dụ đối chiếu và danh mục kiểm tra chuyên sâu cho giai đoạn `W2`.

---

## 1. Đọc Cảnh Trước Khi Khóa Tên & Xưng Hô

1. **Không tách từ khỏi cảnh hội thoại:**
   - Đọc cả đoạn xung quanh trước khi chốt một thuật ngữ: kiểm tra cụm dài hơn, alias, cách dùng như từ phổ thông ở câu trước, và ai là người đầu tiên dùng cách gọi đó.
   - Ví dụ: cùng một từ chỉ ánh sáng/ngọn đèn có thể vừa là đèn hiệu bến cảng vừa là đèn lồng cầm tay; trong truyện hai anh em thay phiên gác đêm, cụm "giữ đèn" có thể mang nghĩa nhận ca trực gắn với lời hứa với mẹ — hãy đưa manh mối phân xử đó cho người dịch thay vì chỉ ghi một từ dịch trần trụi.
2. **Phân biệt hai chiều xưng hô và lời người kể:**
   - Quan hệ có thể ngang hàng nhưng đại từ xưng hô vẫn bất đối xứng (`A -> B` khác `B -> A`).
   - Phân biệt cách nhân vật gọi nhau nơi công khai với lời người kể: ghi rõ *"Tại nhà ga, Lâm gọi Trần là trưởng ga"* thay vì tự suy tuổi tác của Trần hay ép lời người kể gọi theo cách đó.
   - Khi gặp mốc thay vai, đổi danh tính hoặc người ngoài rời khỏi phòng khiến cách gọi chuyển từ công khai sang thân mật, ghi rõ **mốc chương và hoàn cảnh** vào `CANON_STYLE.md` / brief để người dịch `W3` nắm mạch và không để lộ bí mật trước cảnh.

---

## 2. Đối Chiếu Nguồn, IP & Kỷ Luật Đổi Gốc

| Nguồn đối chiếu | Vai trò | Lỗi thường chặn được |
|---|---|---|
| `MASTER_GLOSSARY.json` | Trí nhớ chuẩn về thực thể, alias, phạm vi, điều kiện và quyết định đã chốt. | Tự đổi tên nhân vật/địa danh đã ổn định ở các lô trước. |
| `Reader` đã duyệt gần nhất (đúng ấn bản) | Bằng chứng thực tế về cách gọi, biệt danh, xưng hô đã sửa trong quá trình biên tập. | Lệch giữa bản đã đọc và `MASTER` chưa đồng bộ. |
| Toàn bộ `SOURCE_CLEAN.txt` (kể cả tiêu đề) | Chính văn đầy đủ của lô, đọc qua `slice-window --mode w2-source`. | Bỏ sót tên trong tiêu đề chương (ví dụ tên kiểu `阿丑`), thực thể xuất hiện 1 lần nhưng quan trọng, cụm dài mới. |
| `pending-terms` & `glossary-query` | Quét cụm lặp và tra cứu đầy đủ lịch sử/ghi chú khi cần. | Bỏ sót tổ chức/địa danh lặp nhiều lần hoặc đổi phạm vi nhầm mục. |

**Kỷ luật tra cứu ngoài & giữ nguyên văn nguồn:**
- Với IP (game, anime, lịch sử, tác phẩm phái sinh): kiểm đúng tác phẩm, loại thực thể, phiên bản và ngôn ngữ đích. Phân biệt rõ tên ca khúc với tên tổ chức dù chuỗi chữ gần giống nhau. Canon tham chiếu không tự xóa trò nhại của tác giả hay lựa chọn đã chốt của người dùng. Nếu chưa kiểm được, ghi rõ là tạm đề xuất.
- Khi **đổi gốc** một mục cũ: tìm toàn bộ cụm dài chứa nó, alias, tên lồng trong tên, dạng phồn/giản và mọi quyết định còn hiệu lực liên quan; mở tiếp các trang kết quả tra cứu nếu còn khả năng trùng. Giữ nguyên `canonical_id` khi chỉ thu hẹp hoặc mở rộng phạm vi của cùng một thực thể.
- **Không chuẩn hóa thô bạo chuỗi nguồn:** Giữ nguyên hoa/thường, chữ gốc và khác biệt hệ chữ (script); không đồng loạt gộp hoa/thường, chuẩn hóa NFKC hay đưa từ về gốc. Chỉ dùng tìm gần đúng để gợi ý rồi mở cảnh kiểm tra.

---

## 3. Định Tuyến 3 Nhánh Đa Nghĩa & Tách Đích Đọc Với Đích Thay

Cần tách rõ hai mục đích chiếu từ cùng một `MASTER_GLOSSARY.json`:
- **Chọn để thay cứng (Lane A · App phẳng):** Chỉ đưa chuỗi ít va chạm; tránh đưa dạng ngắn đa nghĩa dễ phá hỏng câu thường.
- **Chọn để đọc theo cảnh (Lane B · Direct & `W4`):** Phải mang đủ cả **Nhánh C**, alias, nghĩa trái, ngoại lệ, quan hệ và điều kiện cảnh để người dịch/người soát thấy đúng ở vị trí cần dùng — nhưng không biến Nhánh C thành lệnh thay chữ cứng.

| Nhánh | Điều kiện | App phẳng (`BATCH_GLOSSARY.json`) | Direct & `W4_WATCHLIST` |
|---|---|---|---|
| **Nhánh A** | Tên riêng/thuật ngữ đơn nghĩa (ví dụ `青云剑宗` -> `Thanh Vân Kiếm Tông`). | Đưa vào bảng. | Áp chuẩn theo ngữ cảnh. |
| **Nhánh B** | Chủ đạo là tên riêng, thỉnh thoảng dùng theo nghĩa thường (ví dụ `赤霄` = thanh kiếm *Xích Tiêu*, hiếm khi là "trời đỏ"). | Đưa nghĩa tên chủ đạo vào bảng. | Ghi `w4_watchlist` (`branch: "B"`) kèm lưu ý nghĩa thường; không tự đổi sang C chỉ để tắt cảnh báo. |
| **Nhánh C** | Từ ngắn trùng từ phổ thông (ví dụ `银铃` thường là *chuông bạc*, chỉ vài cảnh là tên *Ngân Linh*). | **Bỏ dạng ngắn**, chỉ đưa cụm dài rõ nghĩa (nếu có). | **Truyền đủ dạng C + điều kiện** vào cửa sổ Direct, gợi ý ngắn trong `STYLE.yaml` nếu có ích, và ghi `w4_watchlist` (`branch: "C"`). |

**Cấu trúc 4 trường `w4_watchlist`:**
```json
{
  "term_cn": "银铃",
  "branch": "C",
  "expected_target": "Ngân Linh",
  "ordinary_senses_note": "Giữ nghĩa 'chuông bạc' khi chỉ đồ vật; chỉ dịch 'Ngân Linh' khi gọi hoặc nhắc tên nhân vật."
}
```

---

## 4. Cụm Dài Trước, Vệ Sinh `|` & Xuất `CAST` Đúng Nhân Vật Thật

1. **Cụm dài trước (`Longest-Match`):**
   - Ví dụ khi nguồn có cả `玄铁` (*Huyền Thiết*, vật liệu) và `玄铁重剑` (*Trọng Kiếm Huyền Thiết*, vũ khí): đăng ký cả hai mục rõ ràng để cụm dài được đối chiếu trước, tránh ghép máy móc ngược trật tự danh từ tiếng Việt.
   - Nhớ rằng longest-match giúp **tìm đúng chỗ cần xem**, không tự động phân xử nghĩa khi hai cụm cạnh tranh nhau về ngữ cảnh.
2. **Vệ sinh dấu `|` (Chỉ cùng một thực thể):**
   - Chỉ nối `DạngA|DạngB` cho các tên viết tắt/biến thể của **chính cùng một thực thể** (ví dụ họ tên đầy đủ và cách gọi tắt của đúng một người).
   - Tuyệt đối không gộp hai nhân vật, hai kỹ năng hay hai địa danh khác nhau vào một hàng nối `|`.
3. **Xuất `CAST` theo nhân vật thật trong cảnh:**
   - Không tạo nhân vật ma từ chuỗi con nằm trong tên dài hơn (ví dụ không dựng ra `Manmon` chỉ vì chuỗi đó nằm bên trong `Akmanmon`).
   - Không loại bỏ một nhân vật thật (ví dụ nhân vật tên `Tiêu`) chỉ vì tên đó trùng từ phổ thông hoặc chưa xác định giới tính.
   - Không cắt mất người đang nói trong cảnh chỉ vì giới hạn số mục hiển thị; nếu app có giới hạn, đưa phần dư cần dùng tới đúng cảnh qua kênh style hoặc ghi chú cho `W4`.

---

## 5. Soạn `STYLE.yaml` (Lane A) & Brief Hiệu Lực (Lane B Direct)

### `STYLE.yaml` 1 khóa cho app ngoài
Đúng **1 khóa cấp 1 (`translation: |-`)**, **0 khóa cấp 2**, **không chứa** mã hash, mã lỗi nội bộ, nhật ký thay đổi hay đường dẫn file.

```yaml
translation: |-
  Giọng kể & sắc thái:
  - Giữ tiếng Việt tự nhiên, thoát cú pháp convert trong hội thoại đời thường.
  - Giữ sắc thái Hán–Việt trang trọng cho danh hiệu, chiêu thức, nghi thức cổ điển.

  Xưng hô có hướng:
  - Bối cảnh tông môn: hậu bối gọi "đệ tử / vãn bối - sư phụ / tiền bối"; đời thường trong làng: "con - chú / bác".
  - Nơi công khai dùng chức danh; khi chỉ còn người nhà mới chuyển sang cách gọi thân mật (không đổi sớm trước mốc cảnh).

  Khẩu ngữ & chửi thề:
  - Dịch đúng sắc thái và cường độ theo tông truyện; không để nguyên tiếng lóng/từ viết tắt tiếng Trung chưa dịch.

  Đa nghĩa cần chú ý (Nhánh C):
  - "银铃": dịch "Ngân Linh" khi là tên người; dịch "chuông bạc" khi chỉ đồ vật.

  Ví dụ Trước -> Sau:
  - Gốc: "他眼中闪过一丝寒芒。" -> Tránh: "Trong mắt hắn lóe qua một sợi hàn mang." -> Dùng: "Ánh mắt hắn thoáng lóe lên tia lạnh lẽo."
  - Gốc: "青云剑宗长老" -> Tránh: "Trưởng lão tông kiếm mây xanh" -> Dùng: "Trưởng lão Thanh Vân Kiếm Tông"
```

### Brief hiệu lực cho Direct (Lane B)
- Lấy đúng brief của lô hiện tại, ghép phần quy tắc mới đã chốt trong `CANON_STYLE.md` còn thiếu và loại bỏ đoạn trùng lặp thật sự.
- Không để một bản brief cũ có sẵn che mất thay đổi mới trong `CANON_STYLE.md`; nếu phát hiện hai bản trái nhau, xác định rõ bản đúng trước khi dịch phần bị ảnh hưởng.
- Kèm đoạn mẫu đã sửa (nếu vừa chốt giọng mẫu) để người dịch đối chiếu ngay.

---

## 6. Chuẩn JSONL `reduce-staging` & Danh Mục Soát Chống Rơi Trước Chốt

- Mọi đầu vào cho `reduce-staging --stage w2 --inputs ... --out <JSONL trong staging>` dùng thống nhất `op` thuộc `new_term | adjust_master | watchlist` và các trường `term_cn`, `proposed_target`, `variants`, `anchor_quote`, `chapters`, `evidence` (+ điều kiện có ích).
- **Danh mục soát trước khi trình điểm chốt `W2`:**
  - [ ] Đã đọc đủ 100% dải `SOURCE_CLEAN.txt` kể cả tiêu đề chương và đoạn nối liền trước.
  - [ ] So tên ở tiêu đề, biến thể trong thoại, trường hợp đồng tự khác người và đoạn nối.
  - [ ] Các thay đổi cũ có hệ quả và mục đa nghĩa khó được tách rõ trong trao đổi với người dùng; trước chốt ghi rõ là đề xuất.
  - [ ] Mọi mục Nhánh `B`/`C` đều có đủ 4 trường `w4_watchlist`; dạng `C` vẫn đi tới được cửa sổ Direct và `W4`.
  - [ ] Tra lại tên vừa cập nhật và mở đầu ra đúng chương, đúng ấn bản.
