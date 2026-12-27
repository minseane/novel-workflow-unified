# Quy Trình Giai Đoạn `W3` — Dịch Trực Tiếp (`W3_DIRECT`) & Đầu Vào Dịch Sẵn (`manual`)

Chỉ dịch văn thì không gọi QA. Ghi đúng thay đổi nhỏ người dùng đã chỉ rõ thì kiểm ánh xạ bằng máy. Trước khi tự suy rộng thành luật dùng lại và ghi vào Master, CAST, CANON hoặc DOMAIN (kể cả trước khi dịch), áp mục `W6 & tri thức` trong [independent-qa-reviewer.md](../subagents/independent-qa-reviewer.md) (`workflow/subagents/independent-qa-reviewer.md`). Nếu host chưa nạp đủ, Main giao đường dẫn thẻ vai và mục nghề còn thiếu.

`python -B nwu.py batch w3-next --novel demo --batch C1_2 --chunk-id a --chapters 1`

`W3` đưa nguồn sạch và nền thuật ngữ/giọng đã chốt ở `W2` thành bản dịch thô đầu tiên (`RAW0.txt`) giữ trọn giọng kể, nghĩa, quan hệ và mạch nối — hoặc tiếp nhận hợp lệ bản dịch sẵn người dùng giao qua `integrity intake-raw0 --origin manual` — rồi bàn giao `RAW0.txt` bất biến sang phiên `W4` độc lập ([W4_READER_QA.md](W4_READER_QA.md)).

- **Vai trò & cẩm nang:** [w3-chunk-translator.md](../subagents/w3-chunk-translator.md) (vai trò duy nhất của Direct) · [cẩm nang Trung–Việt](../craft/zh-vi-craft.md).
- **Lệnh cốt lõi:** `batch w3-next`, `batch w3-record`, `integrity merge-w3-direct`, `integrity intake-raw0` (mặc định Direct hoặc `--origin manual`).
- **Quy mô & chia cụm:** `5–8k` ký tự nguồn/khối, `18–24k` ký tự nguồn/cụm (giảm xuống ~70% trên context 200k hoặc khi cắt cụt, nén sớm hay lỗi tăng). Các cụm độc lập chạy song song (`run_workflow` chỉ khi host có); dịch nối tiếp trong cùng cụm và dùng người dịch mới cho cụm mới.

---

## 1. Đầu Vào Dịch Sẵn (`integrity intake-raw0 --origin manual`)

- Nạp bản người dùng đã dịch qua:
  ```text
  python -B nwu.py integrity intake-raw0 --novel <id> --batch <batch> --raw0 <path> --origin manual
  ```
- **Không tạo lane, không giả delivery, không tự fallback** khi Direct sai `w3_merged_sha` (được công cụ tự đối chiếu). Nếu đang có giao dở, chunk hoặc bản ghép thật thì phân xử trước khi đổi nguồn.
- Mặc định Direct yêu cầu `w3_merged_sha` khớp; cả hai đường kiểm đúng lô/edition/nguồn, UTF-8, thứ tự, thân, `TITLE_ONLY` đã xác nhận, ngôn ngữ và spacing.
- Bản đã gắn cùng byte và đúng nguồn trả **NOOP trước điều kiện dành riêng cho ghi mới** (giữ nguyên xuất xứ); byte khác bị từ chối. Ghi lần đầu bằng transaction hiện có; chỉ nhận `RAW0` một lần.
- **Nhãn biên tập trên bản `manual`:** `intake-raw0 --origin manual` **vẫn cho nhập để sửa ở `W4`** khi phát hiện nhãn biên tập xác định (đọc tiêu đề và thân hiển thị trước bóc ngoặc), báo nổi bật số lượng và tọa độ ngay cả khi nạp lại cùng bản `NOOP`. Không thay `RAW0`, không miễn kiểm định dạng/ngôn ngữ/xuất xứ hay đổi nhãn Direct thành `manual`.
- Mở thẳng văn bản kiểm tên riêng, ký hiệu, chữ Hán cố ý giữ lại hoặc cặp ngôn ngữ chung hệ chữ khi có cảnh báo. Nếu thiếu chương, giữ phần tốt và xin đúng phần còn thiếu — không tự dịch đè.
- **Sang `W4`:** Lô `manual` không nhận nhầm thẻ mẫu hay `newterms` từ lần Direct cũ.

---

## 2. Direct (`W3_DIRECT` / `agent_direct`) — Dịch Trực Tiếp Trong AI IDE

Lô mới không ghi/hiện `w3_lane` hay `w3_adapter`; dựa vào tình trạng thật của nguồn, giao dở, bản ghép và `RAW0`. Quản lý tiến độ qua **một danh sách khối duy nhất trong `BATCH_STATE.json`** — không tách vòng đời lập kế hoạch hay hợp đồng trung gian riêng, không thêm dây chuyền/vai trò đánh bóng riêng.

### Nghề dịch & tự đối chiếu ngay tại chỗ
- **Dấu câu, cảnh & tự sửa ngay** (chi tiết ở [w3-chunk-translator.md](../subagents/w3-chunk-translator.md) và [cẩm nang Trung–Việt](../craft/zh-vi-craft.md)): không tự thêm `—`/`——` chen ý (ưu tiên viết liền hoặc `, : ; . ... (...)`); tôn trọng quy ước thoại, thán từ, câu cửa miệng, lặp có dụng ý, nhịp gộp mẫu đầu, tên chuỗi, neo ảnh, lời nhắc nghỉ và chữ thuần tránh Markdown. Đọc đủ cảnh/lore biết ai nhìn/nói/biết gì ngay ở cảnh tái xuất; vừa dịch vừa tự đối chiếu với nguồn và sửa ngay lỗi đã biết.
- **Không nhét giải thích, nhãn biên tập & không đẩy lỗi đã biết sang `W4`:** Giải thích trò đùa/chơi chữ để ngoài truyện. **Nguồn vỡ/OCR hỏng:** phần còn đọc được thì dịch; chỗ vỡ thật ghi vị trí và câu kề vào `staging/W3_HANDOFF.md`, trong chính văn ưu tiên **nối mượt có căn cứ → để lửng tự nhiên → bỏ đúng phần vỡ** (không chèn nhãn biên tập xác định; không bắt chữ OCR trần hay thẻ hệ thống hợp lệ). Tự kiểm vị trí cùng nguyên nhân trước khi giao.

### Chốt mẫu đầu lô (`Sample Gate` — Bắt buộc trừ khi `--direct`)
- **Một người dịch mẫu 5 chương đầu** mỗi lô Direct (lô ngắn hơn thì dịch hết). Với chi tiết đã rõ trong nguồn, tự dịch trong phạm vi đã giao (thẻ hệ thống: dịch chữ, giữ khung), không xin duyệt trước mẫu. Chờ người dùng góp ý và **chốt mẫu** rồi mới dịch tiếp. Chỉ bỏ chốt khi người dùng yêu cầu dịch thẳng (`--direct`).
- Sau khi người dùng góp ý/chốt mẫu:
  1. Sửa lại chính các chương mẫu bị tác động.
  2. Ghi quyết định mới (gồm kiểu ngoặc thoại, quy ước hoa tiêu đề) và **một đoạn mẫu đã sửa** vào `sample_guidance.md`, truyền qua `--sample-guidance <file>` (giữ giọng cũ trong hướng dẫn chung; chỉ dùng `--sample-guidance` sau phản hồi trên mẫu đã dịch, hoặc kèm `--direct` khi được yêu cầu bỏ mẫu).
  3. So CAST theo mốc với gói thực nhận (cả người cũ vắng ở mẫu — một dòng mới không tự xóa dòng cũ trong brief), làm mới phần liên quan của bản giao và **mở lại đầu vào thực nhận** sau khi sửa mẫu.
  4. Giữ người dịch mẫu trong đúng một cụm (~18–24k ký tự nguồn); nếu riêng mẫu vượt mốc mềm, dịch xong mẫu rồi dừng, không nối sang cụm mới hay để ai dùng brief cũ.
- Cỡ mẫu không ấn định cỡ khối. Người dịch mới so mở đầu với mẫu thật. Main chỉ kiểm chỗ cần, không đọc lại mỗi người một chương hay hỏi chốt mẫu lần hai. Dịch tiếp liên tục.

### Đoạn nối thực chất
- **Trong cùng lô:** Lấy đuôi bản dịch ngay trước phần sắp dịch (gồm phần trước của chương dài bị tách). Chỉ khối liền trước đã ghi nhận hợp lệ mới cấp đuôi đích; dùng đuôi đích nối lời, đuôi nguồn chọn CAST.
- **Giữa các lô:** Lấy đúng `Reader` chứa chương liền trước của đúng truyện và ấn bản (không lấy khối gần nhất ở xa, không cắt ngắn máy móc, không chèn dòng kỹ thuật thừa).
- **Khi phần trước chưa dịch/đang giữ:** Dùng nguồn liền kề và đầu cảnh kế (nếu có), ghi rõ ngữ cảnh tham chiếu và đánh dấu rà mạch nối khi cả hai phía đã có bản dịch.

---

## 3. Chia Khối, Giao Việc, Nhận Kết Quả & Phạm Vi Làm Lại

1. **Giao khối (`w3-next`):**
   ```text
   python -B nwu.py batch w3-next --novel N --batch B --chapters 1-2 --chunk-id a
   ```
   - Preview cách chia không ghi đè phần đã xong và linh hoạt theo mật độ ngôn ngữ/độ dài cảnh (`--check-only` chỉ xem cách chia, chưa chứng minh brief, `read_parts` hay CAST).
   - Giao trọn cụm cùng mạch một lần cho một người dịch nối tiếp trong phiên; chỉ ghi phần mới. Giao `brief` và `read_parts` theo thứ tự nếu có (nếu rỗng dùng `input.md`/pack; **không đọc lại tệp mẫu đã nhúng sẵn trong `brief`**); mở cùng lượt các `read_parts` vừa tải nếu host cho phép, đọc đủ theo thứ tự và tiếp đúng đoạn bị cắt. Giao kèm guidance, relations, exceptions và delta mẫu theo lát.
   - Chương quá dài tách tự nhiên theo `***` hoặc ranh đoạn bằng `--lines START END`: chỉ phần đầu mang tiêu đề chương, các phần nối tiếp không lặp tiêu đề và giao **cùng một người dịch** nối tiếp. Nếu chỉ thấy đại từ thì đối chiếu người nói và mốc, báo Main khi thiếu căn cứ.
   - Gói cấp sẵn không tự nhận thuật ngữ vừa đổi: tách lượt ở chỗ phụ thuộc, chuyển lựa chọn mới và mối nối trước khi dịch tiếp. Chỉ dùng `--same-worker-prev ID` khi giao trước khối liền kề cho cùng người, cùng phiên và cùng brief; đổi người, nén mất mạch hoặc bị ngắt thì dùng `--reissue` không cờ và kiểm biên.
2. **Gián đoạn (`RESUME FIRST — RE-DISPATCH LAST`) & `W3_HANDOFF.md`:** Sau 429, timeout hoặc nén, kiểm phiên còn sống, transcript và bản dịch trên đĩa (`unrecorded_on_disk`, `batch resume`) rồi so tuyến dịch và mẫu đã chốt trước khi giao phần thiếu; byte đổi thì xem diff trước khi cấp lại. **Giữ ghi chú `staging/W3_HANDOFF.md` theo khối qua ngắt phiên, khử trùng chính xác** để người tiếp quản lạnh và `W4` nhận đủ cảnh, từ tạm và phần dở.
3. **Kiểm cơ học & ghi nhận (`w3-record`):**
   - Main ghi từng khối theo thứ tự qua `w3-record` (chạy `validate-w3-chunk`, **chặn nhãn biên tập xác định** cả tiêu đề và thân hiển thị; dùng lại kiểm spacing/ngoặc v2.0.3 phân biệt trích dẫn nhiều đoạn, thơ, danh sách hai phía và lọc markup ghi chú/ngoặc hợp lệ trước báo tồn chữ nguồn). Không ghi trước khi có file; không ép ID người dịch, TSV rỗng hay thủ tục thừa; đối chiếu đúng đoạn nguồn/đích trước khi giải thích cảnh báo.
4. **Phạm vi làm lại:** Không đánh hỏng dây chuyền theo metadata: sửa dấu câu ở C365 ngoài đoạn nối → giữ C366–600; đổi quan hệ xưng hô từ mốc C365 → rà đúng cảnh nối và chỗ gọi bị ảnh hưởng (kể cả tuyến xa hơn). Chặn ghi đè từ lần giao cũ vào khối vừa đổi.

---

## 4. Ghép Bản Dịch, Phân Xử Xung Đột & Bàn Giao Sang `W4`

1. **Ghép toàn bộ khối đã hoàn thành:**
   ```text
   python -B nwu.py integrity merge-w3-direct --novel N --batch B
   ```
   Kiểm thứ tự chương, nối liền các phần chương dài, biên chương và đầu/cuối lời thoại.
2. **Kiểm cứng vs tín hiệu ngữ cảnh & đa nghĩa hợp lệ:**
   - Giữ kiểm cứng cho thiếu dữ liệu, sai dải hay nhầm đầu vào. Coi cảnh báo gộp đoạn, sót chữ nguồn, lặp câu, lệch ngoặc hay tỷ lệ độ dài là **tín hiệu mở đúng đoạn đó lên đọc** — không chặn cứng chỉ vì số đoạn, kiểu ngoặc, tỷ lệ hay một ký tự đơn lẻ. *Ví dụ:* C478 có tiếng chửi bị che ký hiệu xen chữ nguồn -> xét chủ ý tác giả để chuyển tự nhiên thay vì để nguyên ký hiệu cụt hay tạo ngoại lệ vĩnh viễn để vượt lệnh.
   - Không ép mọi dòng thuật ngữ tạm giống hệt nhau mới cho ghép: mở cảnh phân xử, giữ đa nghĩa có căn cứ (ví dụ *“Thơ Hoàn Hồn”* tên tác phẩm vs *“hoàn hồn”* động từ thường trong cùng chương), thống nhất chỗ gọi lệch và tôn trọng mục đã khóa.
   - *Bài học thực tế:* Trong một lô 240 file hoàn chỉnh hình thức, từng có 6 chương gộp lượt thoại, C460 mất ranh ngoặc kép dù đủ 2 đoạn, và C483 người dịch tự bịa *“Kẻ Lang Thang”* vào hai tên gọi liền nhau để “tránh lặp”. Luôn đọc câu để giữ đúng hai sắc thái riêng, giữ đối lập tên riêng/danh từ thường và không bịa danh tính để tránh lặp.
3. **Soát trước `intake-raw0` & chốt `RAW0.txt`:**
   - Trước khi nạp, đọc **hai dòng không trống mỗi bên từng mối nối** (mở rộng khi đổi vai nói); rà bản ghép, `\n{3,}`, ngoặc thẳng, `——` và cả dấu mở/đóng theo chương với quy ước (kể cả khung khớp nguồn, cho cả Direct và `manual`). Sửa khối lỗi rồi `w3-record` và ghép lại.
   - Chốt `RAW0.txt` bất biến (`intake-raw0` Direct chặn nhãn biên tập xác định):
     ```text
     python -B nwu.py integrity intake-raw0 --novel <id> --batch <batch> --raw0 <path>
     ```
   - Đọc lại đầu, cuối, mối nối `RAW0.txt` và `staging/w3_newterms_merged.json` nếu có (giữ đường Drive khi có `terms` hoặc `check`). Trích tiêu đề từ bản ghép. So cách gọi cùng vai xuyên cụm. Ghi cả hai dạng lệch trong `staging/W3_HANDOFF.md` cho W4 cùng mọi `check_seam` kể cả giữa chương, từ tạm, xung đột, ngoại lệ và neo nghi vấn, mỗi mục kèm chương, câu và điều kiện. Không thay theo số đếm.
   - Kiểm `temp_merged_files` trước bàn giao; chỉ dọn bản sao tạm hết tham chiếu của lượt này khi có quyền (giữ nguồn, `RAW0.txt`, gói/bản dịch/brief còn dùng, sản phẩm người dùng yêu cầu và bàn giao `W4`).
4. **Bàn giao sang phiên `W4` độc lập:**
   - `begin-w4` trả sẵn `handoff_files`, tóm tắt `w3_newterms_summary` theo loại (giữ trường `check` của `w3_newterms_merged.json`) và câu hỏi chưa chốt — không scan lại sách hay mở sổ câu hỏi mới.
   - Người trực tiếp dịch `W3_DIRECT` **không** đảm nhiệm soát độc lập `W4` cho cùng lô đó. Khi giao bản dịch/nháp, nêu phần thực kiểm, trích **1–2 đoạn ngắn tiêu biểu từ phần mới dịch sau mẫu** (không gửi nhật ký chia việc) và nhắc **mở phiên `W4` mới** để soát song ngữ và gọt văn.
