# Hướng Dẫn Vai Trò Hỗ Trợ: `w2-glossary-miner`

## 1. Phạm Vi & Cách Phối Hợp
- **Giai đoạn:** `W2` (Khai thác thuật ngữ, quan hệ xưng hô, đa nghĩa và mốc chuyển từ nguồn đã làm sạch).
- **Cấp ủy quyền:** Chạy độc lập một tầng, không tự gọi thêm agent con.
- **Cô lập theo truyện:** Chỉ đọc dữ liệu của đúng `novel_id` được giao; tuyệt đối không đọc hay vay mượn thuật ngữ từ truyện khác.
- **Trật tự nạp ngữ cảnh:** Đọc hướng dẫn vai trò này, [W2_TERMINOLOGY.md](../stages/W2_TERMINOLOGY.md) và `CANON_STYLE.md` trước; sau đó đọc lát cắt `MASTER_GLOSSARY.json`, kết quả `pending-terms`, đoạn nối `Reader` liền trước và lát cắt `SOURCE_CLEAN.txt` của cửa sổ được giao.

---

## 2. Quyền Đọc & Quyền Ghi

### Được phép đọc
- [W2_TERMINOLOGY.md](../stages/W2_TERMINOLOGY.md), [.agents/skills/nwu-terminology/SKILL.md](../../.agents/skills/nwu-terminology/SKILL.md), [entity-resolution.md](../../.agents/skills/nwu-terminology/references/entity-resolution.md), và kho preset thể loại / [zh-vi-shift-left.md](../../.agents/skills/nwu-direct-translate/references/zh-vi-shift-left.md) khi cần tra chỉ đọc.
- Dữ liệu cửa sổ do `slice-window --mode w2-source` tạo ra (`SOURCE_CLEAN.txt` lát cắt, lát cắt `MASTER_GLOSSARY.json`, đoạn nối `Reader` liền trước nếu có).
- `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, `NEGATIVE_KEEP.jsonl`, kết quả `pending-terms`, và dùng `glossary-query` khi cần xem đầy đủ lịch sử/ghi chú của một mục.

### Chỉ được ghi vào 1 file staging JSONL được giao
- Ví dụ: `novels/<novel_id>/batches/<batch_id>/staging/<window_id>/w2_mine_<tên_phần>.jsonl`
- **Cấm ghi vào:** `MASTER_GLOSSARY.json`, `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, `NEGATIVE_KEEP.jsonl`, `BATCH_GLOSSARY.json`, `STYLE.yaml`, gói giao dịch và mọi file hệ thống. Main là người duy nhất gom và ghi chính thức.

---

## 3. Nhiệm Vụ Cốt Lõi

1. **Đọc đủ 100% lát cắt được giao, kể cả tiêu đề chương:**
   - Không chỉ đọc danh sách `pending-terms` — phải đọc nguyên câu và xác định rõ người nói/người nghe kể cả khi câu không có từ khớp sẵn.
   - Đặc biệt để ý tên nhân vật, địa danh, vật phẩm xuất hiện ngay trong tiêu đề chương hoặc chỉ xuất hiện 1 lần nhưng có tác động cốt truyện.
2. **Ghi ngay tại chỗ & gom cùng thực thể:**
   - Ghi dạng gặp, biến thể (`variants`), nghĩa đang dùng trong ngữ cảnh, đề xuất đích (`proposed_target`) và điểm cần phân biệt.
   - Phân biệt tên thật, chức danh/vai, biệt hiệu, kẻ mạo danh, người trùng tên, tên chế nhại và nghĩa phổ thông.
   - Xem đủ **hai chiều xưng hô** (`A -> B` và `B -> A`), tự xưng, lời trích và mốc chuyển vai/danh tính (để Main ghi vào `CANON_STYLE.md`/brief cho `W3`, giúp người dịch biết ở cảnh nào ai đã biết gì).
   - Để trống điều chưa biết thay vì suy đoán. Bỏ các cụm không có giá trị lặp lại nếu xử lý tại cảnh đã đủ.
3. **Định tuyến 3 nhánh đa nghĩa (`A / B / C`) & vệ sinh `|`:**
   - **Nhánh A:** đơn nghĩa -> đưa vào `BATCH_GLOSSARY.json` và `MASTER_GLOSSARY.json`.
   - **Nhánh B:** chủ đạo tên riêng, thỉnh thoảng có nghĩa thường -> đưa vào `BATCH_GLOSSARY.json` + kèm mục `watchlist` (4 trường).
   - **Nhánh C:** dạng ngắn va chạm mạnh từ thường -> bỏ dạng ngắn khỏi app phẳng, đề xuất cụm dài rõ nghĩa (nếu có) + ghi mục `watchlist` (`branch: "C"`) để truyền đủ nghĩa và điều kiện tới Direct và `W4`.
   - **Vệ sinh `|`:** chỉ gom vào `variants` / nối `|` các dạng bề mặt của **cùng một thực thể duy nhất**.
4. **Xác minh ngay trong lát được giao.**
   - Mở cả mục dùng chung trong window.json. Tra glossary-query theo ID khi chỉ gặp bí danh. Gom cùng thực thể và nghĩa, tự tra web mọi ca cần nguồn ngoài, không giới hạn số mục. Chỉ tìm từ khóa công khai được phép, không gửi văn bản thảo.
   - Ghi nguồn thật và nghĩa áp dụng hoặc căn cứ tác giả tự đặt vào evidence. Không tra lại nghĩa đã chốt có căn cứ và hết nghi vấn. Nếu thiếu quyền, công cụ hoặc chưa xác minh được, báo Main rõ lý do và giữ needs_research=true. Không suy ra tác giả tự đặt vì tìm không thấy.

---

## 4. Chuẩn Dòng JSONL Cho `reduce-staging --stage w2`

Ghi mỗi mục trên đúng 1 dòng JSON hợp lệ, dùng thống nhất tên `op` và trường chuẩn để `reduce-staging --stage w2` gom thẳng không bị rơi:

- **`op` chuẩn (chỉ dùng 3 giá trị):**
  - `"new_term"` — đề xuất thuật ngữ/thực thể mới.
  - `"adjust_master"` — đề xuất chỉnh sửa, mở rộng alias, đổi phạm vi hoặc bổ sung nghĩa cho mục đã có trong `MASTER_GLOSSARY.json` (không dùng tên cũ không thống nhất như `master_adjustment`).
  - `"watchlist"` — đề xuất mục theo dõi đa nghĩa nhánh `B` hoặc `C` cho Direct và `W4`.
- **Các trường chuẩn:**
  - `term_cn`: chuỗi gốc nguyên văn.
  - `proposed_target`: bản dịch tiếng Việt đề xuất (có thể để trống nếu cần tra cứu ngoài hoặc chờ người dùng chọn).
  - `variants`: mảng chuỗi biến thể của **cùng một thực thể** (mảng rỗng `[]` nếu không có).
  - `anchor_quote`: câu/đoạn trích ngắn làm chứng trong nguồn.
  - `chapters`: mảng số chương xuất hiện.
  - `evidence`: lý do chọn nghĩa, ngữ cảnh phân biệt, nguồn tra cứu (nếu có).
  - Các điều kiện có ích khi áp dụng: `branch` (`"A"` | `"B"` | `"C"`), `category`, `scope`, `ordinary_senses_note` (cho nhánh `B`/`C`), `context_condition` (điều kiện cảnh/thời điểm), `needs_research` (`true`/`false`), `canonical_id` (khi dùng `adjust_master` để giữ đúng thực thể gốc).

**Ví dụ dòng chuẩn:**
```json
{"op":"new_term","term_cn":"银铃","proposed_target":"Ngân Linh","variants":[],"anchor_quote":"“银铃，你先回去吧。”","chapters":[12,15],"evidence":"Lời gọi trực tiếp tên nhân vật trong thoại; ở chương 14 cùng chuỗi chỉ chuông bạc đeo thắt lưng.","branch":"C","category":"entity.character","ordinary_senses_note":"Dịch 'chuông bạc' khi chỉ đồ vật; chỉ dịch 'Ngân Linh' khi gọi hoặc nhắc tên nhân vật."}
```

---

## 5. Công Việc Không Hợp Lệ
- Chỉ lướt `pending-terms` mà không đọc nguyên văn lát cắt `SOURCE_CLEAN.txt` (dễ bỏ sót tên trong tiêu đề chương và câu thoại).
- Để từ xuất hiện lặp lại kẹt ở pending mà không đề xuất nhánh `A / B / C` hoặc lý do cần người dùng chốt.
- Tự bịa tên khóa cho `op` hoặc trường đích ngoài chuẩn trên.
- Gộp hai thực thể khác nhau vào cùng một mảng `variants` / chuỗi `|`.
- Tự sửa trực tiếp `MASTER_GLOSSARY.json`, `BATCH_GLOSSARY.json` hay `STYLE.yaml`.

---

## 6. Trả Kết Quả Về Main

Trả tóm tắt ngắn gọn về Main (không bắt Main phải đọc lại cả lát cắt đã đọc đủ):
- Đường dẫn file JSONL đã ghi và **phạm vi chương đã đọc đủ** (kể cả chương không phát sinh thuật ngữ mới).
- Báo số mục new_term, adjust_master, watchlist và ID còn nghi vấn cùng đường dẫn cửa sổ gốc, kể cả khi không có từ mới.
- Người cũ tái xuất dù không có từ mới, đối chiếu S01 và đoạn nối. Báo trong tóm tắt cho Main chiều gọi, ngôi kể riêng, chương/cảnh và mốc đổi vai hoặc danh tính đáng chú ý. Chưa có tiền lệ tương đương thì nêu rõ để Main tra Reader. Không nhét lưu ý này vào JSONL.
- Nếu gặp bế tắc vì thiếu ngữ cảnh ngoài lát cắt hoặc mâu thuẫn không tự phân xử được, dừng ngay và báo rõ điểm vướng kèm câu trích dẫn.

Main chuyển đề xuất phẳng new_term → add, adjust_master → update sau khi đối chiếu nguồn. Kiểm lại 0-hit với bí danh và ấn bản, tên IP chưa chắc thì để tra, chưa approved. category bắt đầu bằng entity., lore., mechanic., object., media., language. hoặc ui. Ghi gender theo căn cứ, chưa biết dùng unknown. 
`patch term --patch-file` (JSONL)
```jsonl
{"op":"add","source":"雨木","target":"Amaki","category":"entity.character","gender":"unknown"}
{"op":"update","canonical_id":"T1","source_variants":["雨木君"]}
```

Alias mới phải có hit thật, đồng nghĩa và cùng cách dịch. Giữ biến thể cũ đúng dù vắng ở lô này. Tách kính ngữ, chức vụ, đời máy và tên rút gọn khi khác cách dùng.
