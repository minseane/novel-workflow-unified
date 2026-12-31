# W3 · Dịch truyện

Main thuần điều phối được miễn. Người dịch đọc đủ cẩm nang Trung–Việt. Dùng Canon trong `brief_<sha16>.md` một lần mỗi cụm. Chỉ mở lại khi thiếu hoặc đổi.

Chỉ dịch văn thì không gọi QA. Ghi đúng thay đổi nhỏ người dùng đã chỉ rõ thì kiểm ánh xạ bằng máy. Trước khi tự suy rộng thành luật dùng lại và ghi vào Master, CAST, CANON hoặc DOMAIN (kể cả trước khi dịch), áp mục `W6 & tri thức` trong [independent-qa-reviewer.md](../subagents/independent-qa-reviewer.md) (`workflow/subagents/independent-qa-reviewer.md`). Nếu host chưa nạp đủ, Main giao đường dẫn thẻ vai và mục nghề còn thiếu.

`python -B nwu.py batch w3-next --novel demo --batch C1_2 --chunk-id a --chapters 1`

Sau W1 và W2, dịch song song toàn bộ phạm vi đã chốt. Giữ nghĩa, giọng, quan hệ và mạch nối. Giao `RAW0.txt` bất biến sang phiên [W4](W4_READER_QA.md) mới.

- **Vai trò & cẩm nang:** [w3-chunk-translator.md](../subagents/w3-chunk-translator.md) (vai trò duy nhất của Direct) · [cẩm nang Trung–Việt](../craft/zh-vi-craft.md).
- **Lệnh cốt lõi:** `batch w3-next`, `batch w3-record`, `integrity merge-w3-direct`, `integrity intake-raw0`.
- **Quy mô & chia cụm:** `5–8k` ký tự nguồn/khối, `18–24k` ký tự nguồn/cụm (giảm xuống ~70% trên context 200k hoặc khi cắt cụt, nén sớm hay lỗi tăng). Các cụm độc lập chạy song song (`run_workflow` chỉ khi host có); dịch nối tiếp trong cùng cụm và dùng người dịch mới cho cụm mới.

---

## 1. Điều kiện dịch và nhận RAW0

- Chỉ dịch sau khi đã kiểm nguồn W1 và chốt thuật ngữ W2. Không đổi đường nhập để lách lỗi SHA hoặc thay công việc đang dở.
- Nếu người dùng giao bản dịch sẵn từ bên ngoài, dùng `integrity intake-raw0 --origin manual --raw0 <path>` (xem [CLI_INTERFACE.md](../helpers/CLI_INTERFACE.md)).
- Bản ghép W3 cần khớp `w3_merged_sha`. Kiểm đúng lô/edition/nguồn, UTF-8, thứ tự, thân, `TITLE_ONLY` đã xác nhận, ngôn ngữ và spacing.
- Bản đã gắn cùng byte và đúng nguồn trả **NOOP trước điều kiện dành riêng cho ghi mới** (giữ nguyên xuất xứ); byte khác bị từ chối. Ghi lần đầu bằng transaction hiện có; chỉ nhận `RAW0` một lần.
- Mở thẳng văn bản kiểm tên riêng, ký hiệu, chữ Hán cố ý giữ lại hoặc cặp ngôn ngữ chung hệ chữ khi có cảnh báo. Nếu thiếu chương, giữ phần tốt và xin đúng phần còn thiếu — không tự dịch đè.

---

## 2. Direct (`W3_DIRECT` / `agent_direct`) — Dịch Trực Tiếp Trong AI IDE

Lô mới không ghi/hiện `w3_lane` hay `w3_adapter`; dựa vào tình trạng thật của nguồn, giao dở, bản ghép và `RAW0`. Quản lý tiến độ qua **một danh sách khối duy nhất trong `BATCH_STATE.json`** — không tách vòng đời lập kế hoạch hay hợp đồng trung gian riêng, không thêm dây chuyền/vai trò đánh bóng riêng.

### Nghề dịch & tự đối chiếu ngay tại chỗ
- **Dấu câu, cảnh & tự sửa ngay** (chi tiết ở [w3-chunk-translator.md](../subagents/w3-chunk-translator.md) và [cẩm nang Trung–Việt](../craft/zh-vi-craft.md)): không tự thêm `—`/`——` chen ý (ưu tiên viết liền hoặc `, : ; . ... (...)`); tôn trọng quy ước thoại, thán từ, câu cửa miệng, lặp có dụng ý, nhịp gộp theo cảnh, tên chuỗi, neo ảnh, lời nhắc nghỉ và chữ thuần tránh Markdown. Đọc đủ cảnh/lore biết ai nhìn/nói/biết gì ngay ở cảnh tái xuất; vừa dịch vừa tự đối chiếu với nguồn và sửa ngay lỗi đã biết. Viết lại ý chen giữa câu cả khi chỉ có một gạch dài. Giữ ngắt lời, tiếng hét và dấu mở thoại. Theo chính sách giữ lời tác giả, chỉ với nội dung nguồn hoặc được duyệt, dùng `Lời tác giả:` hoặc nhãn đã chốt như `PS:` cho lời nhắn và `Chú thích:` cho chú giải. Không chêm chú thích dịch giả.
- **Không nhét giải thích, nhãn biên tập & không đẩy lỗi đã biết sang `W4`:** Giải thích trò đùa/chơi chữ để ngoài truyện. **Nguồn vỡ/OCR hỏng:** đọc được thì dịch; vỡ thật thì gửi Main vị trí và câu kề, chính văn ưu tiên **nối mượt có căn cứ → để lửng tự nhiên → bỏ đúng phần vỡ** (không chèn nhãn biên tập xác định). Tự kiểm chỗ cùng nguyên nhân trước khi giao. Nếu lóng/điển tích chưa rõ có thể đổi nghĩa, đọc câu đáp rồi chỉ tra từ khóa công khai trong quyền (không gửi bản thảo riêng). Nếu cảnh nguồn trái trực tiếp cạnh CAST, kiểm chiều/mốc, chọn cách ít suy diễn nhất và báo Main ID cạnh, chương, câu nguồn khi giao khối (không tự sửa tệp CAST/Master hay dừng giữa khối). Nếu còn nghi khác, dịch ít suy diễn, không gắn nhãn tạm, gửi Main câu hỏi, chương và vị trí lúc giao khối.

### Dịch song song toàn lô
- Chia cụm theo mật độ ngay từ đầu. Dịch chữ trong thẻ hệ thống, giữ khung. Giọng theo cảnh và `CANON_STYLE.md`. Phản hồi W4/W5 chỉ thành quy ước dùng lại khi được chốt qua W6.
- Khi giao vai và giao việc, dùng Canon đủ và đúng mốc trong brief một lần. Mở lại nếu thiếu, đổi mốc/người hoặc mất ngữ cảnh. So CAST có hiệu lực với đầu vào thực nhận. Khi đổi metadata, làm mới và mở lại phần bị ảnh hưởng.
Kiểm đầu, cuối, từng mối nối, xưng hô và thuật ngữ. Đã đọc đúng SHA thì đổi tên không cần đọc lại. Riêng SHA không chứng minh đã đọc.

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
   - Giao trọn cụm cùng mạch một lần cho một người dịch nối tiếp trong phiên; chỉ ghi phần mới. Giao `brief` và `read_parts` theo thứ tự nếu có (nếu rỗng dùng `input.md`/pack); mở cùng lượt các `read_parts` vừa tải nếu host cho phép, đọc đủ theo thứ tự và tiếp đúng đoạn bị cắt. Giao kèm guidance, relations, exceptions theo lát.
   - Chương quá dài tách tự nhiên theo `***` hoặc ranh đoạn bằng `--lines START END`: chỉ phần đầu mang tiêu đề chương, các phần nối tiếp không lặp tiêu đề và giao **cùng một người dịch** nối tiếp. Nếu chỉ thấy đại từ thì đối chiếu người nói và mốc, báo Main khi thiếu căn cứ.
   - Khi đủ đầu vào, cấp trước 2–3 khối liền nhau, cùng người, phiên và brief. Dịch tuần tự. Khối đầu bỏ `--same-worker-prev`. Khối sau trỏ `--same-worker-prev ID` đến khối ngay trước đang giao. Nếu đã ghi nhận, dùng đuôi thật. Đổi người hoặc mất mạch thì cấp lại phần thiếu bằng `--reissue` (không kèm `--same-worker-prev`) rồi kiểm biên. Dừng cấp trước quyết định mới, kiểm Canon, giữ brief đã ghim.
2. **Gián đoạn (`RESUME FIRST — RE-DISPATCH LAST`) & `W3_HANDOFF.md`:** Sau 429, timeout hoặc nén, kiểm phiên còn sống, transcript và bản dịch trên đĩa (`unrecorded_on_disk`, `batch resume`) rồi so tuyến dịch và Canon theo mốc trước khi giao phần thiếu; byte đổi thì xem diff trước khi cấp lại. **Chỉ Main ghi `staging/W3_HANDOFF.md` theo khối.** Giữ ghi chú qua ngắt phiên và chỉ loại bản trùng khớp hoàn toàn để người tiếp quản lạnh và `W4` nhận đủ cảnh, từ tạm và phần dở. Theo AGENTS §4, dừng mở phiên cùng mô hình bị giới hạn. Khi làm tiếp, thử nối một ID cũ còn việc. Dừng nếu lại gặp 429. Không cấp lại gói chỉ vì hết hạn mức. `errored` chưa chắc mất phiên. Kiểm `batch resume`, chỉ `w3-record` tệp đủ khi chắc chắn không còn người ghi.
3. **Kiểm cơ học & ghi nhận (`w3-record`):**
   - Main chạy `w3-record` theo thứ tự khi có bản thật. `validate-w3-chunk` chặn nhãn biên tập rõ ở tiêu đề/thân, so đoạn và ngoặc theo cảnh (trích dẫn nhiều đoạn, thơ, danh sách), lọc ghi chú và ngoặc hợp lệ trước khi báo sót chữ nguồn. Cả hai tự đọc `newterms.tsv` cạnh bản đã cấp nếu thiếu `--newterms`. Chỉ lệnh kiểm có `--candidate-file`, bỏ tự dò khi thử. Không ép ID, TSV rỗng. Đối cảnh trước khi giải thích.
4. **Phạm vi làm lại:** Không đánh hỏng dây chuyền theo metadata: sửa dấu câu ở C365 ngoài đoạn nối → giữ C366–600; đổi quan hệ xưng hô từ mốc C365 → rà đúng cảnh nối và chỗ gọi bị ảnh hưởng (kể cả tuyến xa hơn). Chặn ghi đè từ lần giao cũ vào khối vừa đổi.

---

## 4. Ghép Bản Dịch, Phân Xử Xung Đột & Bàn Giao Sang `W4`

1. **Ghép toàn bộ khối đã hoàn thành:**
   ```text
   python -B nwu.py integrity merge-w3-direct --novel N --batch B --json
   ```
   Xem `check_summary`. `check` rút gọn. Nếu có `notes_path`, lọc bản đủ theo chương kể cả khi màn hình bị cắt. Kiểm thứ tự, phần tách và biên thoại.
2. **Kiểm cứng vs tín hiệu ngữ cảnh & đa nghĩa hợp lệ:**
   - Giữ kiểm cứng cho thiếu dữ liệu, sai dải hay nhầm đầu vào. Coi cảnh báo gộp đoạn, sót chữ nguồn, lặp câu, lệch ngoặc hay tỷ lệ độ dài là **tín hiệu mở đúng đoạn đó lên đọc** — không chặn cứng chỉ vì số đoạn, kiểu ngoặc, tỷ lệ hay một ký tự đơn lẻ. Với tiếng chửi che ký hiệu xen chữ nguồn, xét chủ ý tác giả để chuyển tự nhiên thay vì để ký hiệu cụt hay tạo ngoại lệ vĩnh viễn để vượt lệnh.
   - Không ép mọi dòng thuật ngữ tạm giống hệt nhau mới cho ghép: mở cảnh phân xử, giữ đa nghĩa có căn cứ (ví dụ tên bài thơ *“Thơ Hoàn Hồn”* vs động từ thường *“hoàn hồn”* trong cùng chương), thống nhất chỗ gọi lệch và tôn trọng mục đã khóa.
   - Đủ đoạn vẫn có thể gộp thoại hoặc mất ranh ngoặc kép; luôn đọc câu để giữ hai cách gọi khác sắc thái và không tự bịa danh hiệu thứ ba để “tránh lặp”.
3. **Soát trước `intake-raw0` & chốt `RAW0.txt`:**
   - Trước khi nạp, đọc **hai dòng không trống mỗi bên từng mối nối** (mở rộng khi đổi vai nói); rà bản ghép, `\n{3,}`, ngoặc thẳng, `——` và cả dấu mở/đóng theo chương với quy ước (kể cả khung khớp nguồn). Sửa khối lỗi rồi `w3-record` và ghép lại.
   - Chốt `RAW0.txt` bất biến (`intake-raw0` Direct chặn nhãn biên tập xác định):
     ```text
     python -B nwu.py integrity intake-raw0 --novel <id> --batch <batch>
     ```
   - Đọc đầu, cuối, mối nối `RAW0.txt` và `staging/w3_newterms_merged.json` nếu có (giữ đường Drive khi có `terms`/`check`). Trích tiêu đề từ bản ghép; so cách gọi cùng vai xuyên cụm. Main ghi cả hai dạng lệch vào `staging/W3_HANDOFF.md` cùng mọi `check_seam`, từ tạm, xung đột, ngoại lệ và neo nghi vấn (chương, câu, điều kiện); không thay theo số đếm.
   - Kiểm `temp_merged_files` trước bàn giao; chỉ dọn bản sao tạm hết tham chiếu của lượt này khi có quyền (giữ nguồn, `RAW0.txt`, gói/bản dịch/brief còn dùng, sản phẩm người dùng yêu cầu và bàn giao `W4`).
4. **Bàn giao sang phiên `W4` độc lập:**
   - `begin-w4` trả sẵn `handoff_files`, tóm tắt `w3_newterms_summary` theo loại (giữ trường `check` của `w3_newterms_merged.json`) và câu hỏi chưa chốt — không scan lại sách hay mở sổ câu hỏi mới.
   - Người trực tiếp dịch `W3_DIRECT` **không** đảm nhiệm soát độc lập `W4` cho cùng lô đó. Khi giao bản dịch/nháp, nêu phần thực kiểm, trích **1–2 đoạn ngắn tiêu biểu từ phần mới dịch** (không gửi nhật ký chia việc) và nhắc **mở phiên `W4` mới** để soát song ngữ và gọt văn.
