# Hướng Dẫn Vai Trò Hỗ Trợ: `w2-glossary-miner`

## 1. Phạm Vi & Cách Phối Hợp
- **Giai đoạn:** `W2` (Khai thác thuật ngữ, quan hệ xưng hô, đa nghĩa và mốc chuyển từ nguồn đã làm sạch).
- **Cấp ủy quyền:** Chạy độc lập một tầng, không tự gọi thêm agent con.
- **Cô lập theo truyện:** Chỉ đọc dữ liệu của đúng `novel_id` được giao; tuyệt đối không đọc hay vay mượn thuật ngữ từ truyện khác.
Mở cùng lượt các `read_parts` vừa tải nếu host cho phép. Đọc đủ theo thứ tự và tiếp đúng đoạn bị cắt. Giữ riêng tên đầy đủ, họ và biệt hiệu theo người gọi. 2B xác định ấn bản, dừng tra tên hư cấu khi đủ phân xử cảnh. Ghi quy ước đã chốt một lần trong CANON_STYLE qua Main. Giữ needs_research cho địa danh, lịch sử, điển cố, từ mượn và tiếng lóng còn nghi vấn. Hai bản sao cùng bài là một nguồn. Trích đoạn tìm kiếm chưa đủ chứng minh xuất xứ. Không gửi văn truyện riêng vào truy vấn.

- **Zero-Shell cho lượt 2A:** Main chạy helper trước. 2A mở phần đã cấp bằng công cụ đọc, **không tự chạy shell**, **không tra web** và không sửa nguồn/tri thức. Thiếu cảnh thì mở đúng tệp/đoạn bằng công cụ đọc hoặc yêu cầu Main cấp bổ sung (nếu host chỉ có shell, Main trích phần cần đọc). Chỉ 2B mới tra web khi cần bằng truy vấn công khai ngắn; không tự đưa bản thảo riêng lên mạng.
- **Ưu tiên `read_parts`.** Chỉ tra `window.json` khi bật `--debug-json` hoặc nghi lệch. Xem cả đoạn nối, lát Master và nguồn. Tra `CANON_STYLE.md` cho phần còn thiếu.
- **Báo cáo:** Khi có quyền ghi, ghi tối đa một file JSONL/báo cáo vào đúng đường staging được giao và trả tóm tắt **≤ 5 dòng**. Nếu chỉ đọc, trả đủ phát hiện và khoảng chưa đọc trực tiếp qua kênh có sẵn.

---

## 2. Quyền Đọc & Quyền Ghi

### Được phép đọc
- Tra đúng phần phân biệt nghĩa trong [cẩm nang Trung–Việt](../craft/zh-vi-craft.md) hoặc preset thể loại khi cần.
- Dữ liệu cửa sổ do `slice-window --mode w2-source` tạo ra (`SOURCE_CLEAN.txt` lát cắt, lát cắt `MASTER_GLOSSARY.json`, đoạn nối `Reader` liền trước nếu có).
- `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, `NEGATIVE_KEEP.jsonl`, kết quả `pending-terms` nếu có, và dùng `glossary-query` khi cần xem đầy đủ lịch sử/ghi chú của một mục.

### Chỉ được ghi vào 1 file staging JSONL được giao
- Ví dụ: `novels/<novel_id>/batches/<batch_id>/staging/<window_id>/w2_mine_<tên_phần>.jsonl`
- **Cấm ghi vào:** `MASTER_GLOSSARY.json`, `CAST_RELATIONS.json`, `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, `NEGATIVE_KEEP.jsonl` và mọi file hệ thống. Main là người duy nhất gom và ghi chính thức.

---

## 3. Nhiệm Vụ Cốt Lõi

1. **Đọc đủ 100% lát cắt được giao, kể cả tiêu đề chương:**
   - Không chỉ đọc danh sách `pending-terms` — phải đọc nguyên câu và xác định rõ người nói/người nghe kể cả khi câu không có từ khớp sẵn.
   - Đặc biệt để ý tên nhân vật, địa danh, vật phẩm xuất hiện ngay trong tiêu đề chương hoặc chỉ xuất hiện 1 lần nhưng có tác động cốt truyện.
2. **Ghi ngay tại chỗ & gom cùng thực thể:**
   - Ghi dạng gặp, biến thể (`variants`), nghĩa đang dùng trong ngữ cảnh, đề xuất đích (`proposed_target`) và điểm cần phân biệt.
   - Phân biệt tên thật, chức danh/vai, biệt hiệu, kẻ mạo danh, người trùng tên, tên chế nhại và nghĩa phổ thông.
   - Xem đủ **hai chiều xưng hô** (`A -> B` và `B -> A`), tự xưng, lời trích và mốc chuyển vai/danh tính (để Main ghi vào `CAST_RELATIONS.json` cho `W3`, giúp người dịch biết ở cảnh nào ai đã biết gì).
   - Để trống điều chưa biết thay vì suy đoán. Bỏ các cụm không có giá trị lặp lại nếu xử lý tại cảnh đã đủ.
3. **Định tuyến 3 nhánh đa nghĩa (`A / B / C`) & vệ sinh biến thể:**
   - **Nhánh A:** đơn nghĩa -> lưu chuẩn trong `MASTER_GLOSSARY.json`, cấp rõ cho Direct.
   - **Nhánh B:** gồm tên chính và nghĩa thường. Nêu dấu hiệu phân biệt thật, giữ đủ câu trong `ordinary_senses_note` để Main lập `usage_note`.
   - **Nhánh C:** dạng ngắn dễ va chạm -> giữ đủ nghĩa và điều kiện cảnh trong `ordinary_senses_note` và `senses` cho Direct và `W4`. Ví dụ “chuông bạc” là đồ vật, “Ngân Linh” là người.
   - **Vệ sinh biến thể:** chỉ gom vào `variants` các dạng bề mặt của **cùng một thực thể duy nhất**. Chủ động báo `risky_old_hits` (mục cũ còn hiệu lực, biến thể, bí danh lẫn danh từ thường, mục con nuốt cụm dài, nghĩa theo mốc). Không ghi biên bản audit hay nhật ký vào `evidence`/`remark` mới.
4. **Xác minh ngay trong lát được giao.**
2A đọc trọn lát cả tiêu đề và `legacy_verify_ids`, không tra web, không chạy shell. Ghi nghĩa, vị trí, biến thể và `needs_research` cho cả tên hiếm có rủi ro. Main gom bằng `reduce-staging` theo `(gói, qa_id, source)`, ID, nghĩa và ấn bản, kèm `--emit-2b-packs` chia theo byte thực (thử khoảng **40 gốc trong ~35 KB**; một gốc dài có thể tách nhiều phần giữ đủ chứng cứ, mang tên khóa liên quan để khỏi tra lại). Số hàng trong `rows_file` tính từ 1. Không nhập hai người trùng tên. 2B mỗi gốc giao một đầu xác minh mọi nghi vấn, ưu tiên cộng đồng đích rồi đối chiếu nguyên ngữ, nguồn chính thức và ngữ cảnh. Không có nợ thì bỏ 2B. Tra web ở 2B bằng từ khóa công khai ngắn (không xin phép từng từ), mở `shared_terms` và tra ID cho bí danh.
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
- Gộp hai thực thể khác nhau vào cùng một mảng `variants`.
- Tự sửa trực tiếp `MASTER_GLOSSARY.json`, `CAST_RELATIONS.json` hay `CANON_STYLE.md`.

---

## 6. Trả Kết Quả Về Main

Trả tóm tắt ngắn gọn về Main (không bắt Main phải đọc lại cả lát cắt đã đọc đủ):
- Đường dẫn file JSONL đã ghi và **phạm vi chương đã đọc đủ** (kể cả chương không phát sinh thuật ngữ mới).
- Báo số mục new_term, adjust_master, watchlist và ID còn nghi vấn cùng đường dẫn cửa sổ gốc, kể cả khi không có từ mới.
- Người cũ tái xuất dù không có từ mới, đối chiếu CAST theo mốc và đoạn nối. Báo trong tóm tắt cho Main chiều gọi, ngôi kể riêng, chương/cảnh và mốc đổi vai hoặc danh tính đáng chú ý. Chưa có tiền lệ tương đương thì nêu rõ để Main tra Reader. Không nhét lưu ý này vào JSONL.
- Nếu gặp bế tắc vì thiếu ngữ cảnh ngoài lát cắt hoặc mâu thuẫn không tự phân xử được, dừng ngay và báo rõ điểm vướng kèm câu trích dẫn.

Đọc đủ read_parts theo thứ tự và đối chiếu legacy_verify_ids theo cảnh, kể cả khi không có từ mới.
