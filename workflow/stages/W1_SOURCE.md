# Quy Trình Giai Đoạn `W1` — Làm Sạch, Kiểm Nguồn & Chốt Dải Chương

Ví dụ khi nhận cả quyển nhưng chỉ dịch chương 110–263, tách đúng dải bằng `split-source`, xem trước bằng `check-source` rồi dùng `--build-map` trên phần đó.

Kiểm đúng tập chương, cả dải không liền, thân, thứ tự và biên hai phía. check-source chỉ xem trước. Dùng --build-map để ghi lô thật, sau đó trình Gate W1 kể cả nguồn sạch. Không sửa nguồn đã gắn RAW0. Main kiểm lại dấu lỗi nguồn đã ghi trong DOMAIN_ERRORS_AND_LORE.md theo cảnh và ngoại lệ trước khi chốt, kể cả khi tự soát, để tránh xóa nhầm số liệu thật.

So hai phía đầu đề nghi ngờ, kiểm thân, VIP, ngắt cảnh, phần dẫn và lời tác giả. Chỉ dùng --title-only khi xác minh chương thật sự chỉ có tiêu đề. Báo cả nguồn sạch và đợi chốt W1 trước W2. --build-map ghi bản đồ cùng nguồn đã kiểm. Khi loại chương theo quyết định, so lại tập chương thực trong file, kể cả tiêu đề và đoạn cuối.

`python -B nwu.py batch check-source --novel demo --batch C1_2 --source novels/demo/SOURCE/ORIGINAL/book.txt --build-map`

`W1` nhận nguồn thô của bộ truyện đã khởi tạo, làm sạch trung thực thành `SOURCE_CLEAN.txt` đúng dải, cập nhật ánh xạ chương `CHAPTER_MAP.csv` và chốt dải trước khi sang `W2`. Nếu truyện chưa được khởi tạo hoặc chưa có `NOVEL_PROFILE.json` hợp lệ, chuyển sang [NEW.md](NEW.md) trước.

- **Vai trò hỗ trợ tùy chọn:** [w1-source-auditor.md](../subagents/w1-source-auditor.md)
- Dùng `batch start` cho đợt mới. So tệp bằng `check-source --build-map`. Không sửa bản gốc.

---

## 1. Mục Tiêu & Điều Cấm

**Mục tiêu:** Tạo bản `SOURCE_CLEAN.txt` chuẩn UTF-8 không mất chữ, đúng dải và đúng profile truyện; xác minh tiêu đề, biên chương và chỗ thiếu/lệch; ghi chú rõ mọi nghi vấn để chuyển sang `W2` và `W4`.

**Điều cấm tuyệt đối:**
- **Không** chỉnh sửa `novels/<novel_id>/SOURCE/ORIGINAL/` hoặc `novels/<novel_id>/SOURCE/WITNESSES/`.
- **Không** sửa chính văn, cắt gọt lời thoại hay đổi chữ trong thân truyện chỉ để chiều theo regex tiêu đề.
- **Không** xóa tiêu đề hoặc dòng nghi vấn theo tần suất xuất hiện.
- **Không** tự ý xóa nguồn phụ và **không** dịch song song hai bản nguồn dự phòng.
- **Không** dùng quy tắc/regex của truyện khác áp chéo sang truyện hiện tại.

---

## 2. Mở Lô & Tái Dùng Kết Quả Dò Nguồn

1. **Dùng lại kết quả dò nguồn còn đúng của `NEW`:** Không lặp lại các bước khảo sát đã xác minh nếu file nguồn và cấu hình không đổi.
2. **Mở lô mới và khóa dải chương:**
   ```text
   python -B nwu.py batch start --novel <novel_id> --range <dải_chương>
   ```
   Dải chương và ấn bản nằm trong BATCH_STATE.json. Nếu thư mục đã tồn tại, đọc lại bằng `batch resume` trước khi tiếp tục.
3. **Tách hoặc làm sạch độc lập khi cần:** Khi nguồn tổng quá lớn hoặc cần xử lý trước theo phần/dải, dùng `split-source` hoặc `clean-source` độc lập trong khi vẫn giữ `SOURCE/ORIGINAL/` nguyên vẹn. Nếu có dùng crawler tùy chọn (như Hako theo yêu cầu người dùng), giữ thư mục crawl tách biệt khỏi nguồn chính thức và chạy kiểm nguồn trước khi dùng.

---

## 3. Quy Trình Làm Sạch & Kiểm Chứng Nguồn

### Bước 1 — Chạy kiểm nguồn & dựng ánh xạ chương
```text
python -B nwu.py batch check-source --novel N --batch B --source FILE --build-map
```
*(Chạy trong ngữ cảnh truyện/lô hiện hành.)*

Công cụ thực hiện và báo rõ:
- **Encoding & ký tự lỗi:** Chuyển `GB18030 -> UTF-8` không mất chữ (`0 \ufffd`), phát hiện lỗi giải mã, xuống dòng, ký tự hỏng.
- **Dòng thô trước chuẩn hóa:** Giữ lại dòng thô trước khi chuẩn hóa để người kiểm nhìn thấy rõ những chỗ bị thay đổi (dòng rác trang web, tiêu đề kiểu 69shuba, ruby, thụt dòng, ngoặc toàn độ rộng theo `NOVEL_PROFILE.json`), đồng thời **giữ các dòng trắng có dụng ý** khi làm sạch và ghép.
- **Xuất sản phẩm:** Ghi `batches/<batch_id>/SOURCE_CLEAN.txt` đúng dải và chuẩn bị cập nhật ánh xạ cho `CHAPTER_MAP.csv`.

### Bước 2 — Đọc hai phía chỗ cắt đáng ngờ & bảo vệ tiêu đề giả
Kiểm tra trực tiếp tiêu đề đầu, tiêu đề cuối, mọi khoảng trống đánh số và mọi vị trí khớp đáng ngờ:
- **Đọc cả hai phía của chỗ cắt:** Một mẫu regex có thể khớp 122 vị trí nhưng thực tế chỉ có 120 tiêu đề thật, và chính văn đôi khi có đoạn cố ý ngắt dòng (như ca ngắt dòng có chủ ý giữa chương). Chỉ đọc ngữ cảnh hai phía mới phân biệt đúng.
- **Phân biệt vết trang web với chính văn:**
  - Nếu dòng tiêu đề lặp ngay sau tiêu đề chính là vết trang web cào nguồn -> loại bỏ bản rác.
  - Nếu cùng chuỗi chữ đó nằm trong lời kể, lời thoại hoặc một phần tên chương -> giữ nguyên 100% nội dung thân truyện và chặn tách chương bằng `false_heading_guards[]` trong `NOVEL_PROFILE.json` (không xóa theo tần suất, không sửa câu nguồn).
- **Tránh bẫy strip trước guard:** Kiểm tra thứ tự xử lý để khoảng trắng, ký hiệu hay ngoặc của câu nguồn không bị cắt mất trước khi guard đối chiếu.

### Bước 3 — Phân loại `TITLE_ONLY` / `BODY_MISSING` & đối chiếu nguồn phụ
- **Phân biệt chương chỉ có tiêu đề thật với mất thân/trang chặn:**
  - `TITLE_ONLY`: chương phân quyển, lời nhắn tác giả hoặc ngắt mục cố ý có xác nhận từ ngữ cảnh, nguồn đối chiếu hoặc người dùng.
  - `BODY_MISSING`: mất thân chương, bị cắt cụt giữa câu, hoặc bị thay bằng đoạn chặn VIP/chống sao chép.
  - Dùng ngữ cảnh cảnh truyện, nguồn đối chiếu và ý người dùng khi chưa chắc — **không** dùng tỷ lệ chữ để tự kết luận hay tự cho qua.
- **Chỉ đối chiếu nguồn phụ (`SOURCE/WITNESSES/`) khi có lý do cụ thể:** chỗ thiếu thân, nghi lỗi OCR, lệch số chương hoặc dị bản có hệ quả tới nội dung.
- **Xử lý chỗ chưa chắc:** Giữ nguyên chỗ còn nghi, nêu rõ ảnh hưởng tới dải dịch, và hỏi quyết định người dùng nếu cần đổi nguồn chính, lấy thân chương từ nguồn phụ đúng ấn bản, hoặc giữ/tạm bỏ chương chưa đủ.

### Bước 4 — Ghi chú cho `W2` / `W4`, kiểm sản phẩm & chia việc
1. **Chuyển nghi vấn.** Nêu chương, câu neo, cách hiểu còn mở và ảnh hưởng tới dịch. Chỉ chuyển nghi vấn thực sự còn tác dụng.
2. **Kiểm lại `SOURCE_CLEAN.txt` đã ghi:** Kiểm đúng thứ tự chương, toàn vẹn lời thoại, chính văn, dấu ngắt cảnh (`***`), lời tác giả và cấu trúc theo profile.
3. **Chia việc theo dữ liệu thực:** Dựa vào thống kê dung lượng thực, độ dài từng chương (ngắn/dài xen kẽ) và những chỗ khó thực sự gặp trong nguồn để chuẩn bị nhịp làm việc cho `W2` và `W3`.
4. Đối chiếu CHAPTER_MAP.csv với SOURCE_CLEAN.txt sau khi ghi, kể cả chương đã loại và phần đã đăng.
5. **Ủy quyền kiểm nguồn (tùy chọn):** Khi nguồn nhiều nhiễu hoặc cần đối chiếu nhiều mốc biên, giao lát cắt nguồn kèm tiêu đề liền kề cho [w1-source-auditor.md](../subagents/w1-source-auditor.md); Main tổng hợp và giữ quyền ghi chính thức duy nhất.

---

## 4. Điểm Chốt `W1` & Bàn Giao Sang `W2`

Trước khi chuyển sang `W2`, trình bày rõ trong chat để người dùng chốt tự nhiên:
- Đã kiểm nguồn nào và ấn bản nào.
- Đã sửa, loại bỏ hoặc giữ lại những gì (kèm ví dụ thực tế cụ thể trước/sau làm sạch).
- Nói rõ chương nào chỉ có tiêu đề, chương nào thiếu nội dung và bản đối chiếu giúp được gì. Nêu hệ quả và đề xuất cách xử lý. Khi nhờ tra hộ, nêu số hoặc tên chương, vị trí khoảng bao nhiêu % nếu ước được, trích chỗ nghi vấn cùng câu trước và sau nếu có, kèm nghĩa Việt ngắn. Chỉ xin đúng phần cần đối chiếu.
- Cho biết số chương, độ dài điển hình, chương dài bất thường và dự kiến chia phần tiếp theo bằng lời thường.

**Nguyên tắc chốt:**
- **Luôn chờ người dùng chốt `W1` ngay cả khi nguồn sạch.**
- Không biến việc kiểm kỹ thuật hay chọn nguồn phụ thành một điểm chốt thứ hai tách rời — gom gọn những quyết định thật vào điểm chốt `W1` này.
- Sau khi người dùng chốt, bàn giao `batch_id`, đường dẫn `SOURCE_CLEAN.txt`, phạm vi `CHAPTER_MAP.csv` và các ghi chú nguồn đã lưu sang [W2_TERMINOLOGY.md](W2_TERMINOLOGY.md).

Khi thực sự dùng bản phụ để bù hoặc phân xử, lưu bản đối chứng được phép một lần dưới tên mới trong SOURCE/WITNESSES/, dùng lại nếu đã có. Ghi rõ nguồn, ấn bản, chương và đoạn lấy vào ghi chú đang dùng. Không sửa bản đã lưu.
Ví dụ lấy chương 1 và 3 — batch start --novel ID --range 1-3 → batch check-source --novel ID --batch BID --source FILE --build-map --exclude-chapters 2 --reason "Outside requested scope".

Nguồn đã chốt. Chuyển sang rà tên và xưng hô nhé?

Rà watermark nghi vấn “[零一二三四五六七八九十百千万]{2,5}” và dấu hỏi ASCII xen giữa chữ Hán (?<=[一-鿿])\?(?=[一-鿿]). Dù giải mã sạch, đọc hai phía khi gặp số hoặc gạch xen từ (景553元, 游-戏), nghi rơi đơn vị hay ký hiệu (4 16秒, mất @), dấu ? trong biểu cảm, tên gãy dòng hoặc rác cuối chương. Giữ nguyên bản gốc, câu hỏi, mã, số phiên bản, meme (648, 233), biểu cảm, dấu che từ và chơi chữ có chủ ý.

Đối chiếu dải chương đã giao với nguồn thật và mốc hai đầu, kể cả khi nối lô.

Dùng probe-source --summary khi nguồn lớn. Nếu văn xuôi Hako mỗi dòng là một đoạn thụt hai khoảng rộng, chuẩn hóa ngay trên bản làm việc trước chốt hash. Giữ thơ, thư và bố cục đặc biệt, giữ nguyên ORIGINAL.

## Tra cứu kỹ thuật theo tình huống

### 1. Cây Thư Mục Nguồn Bất Biến & Quản Lý Ấn Bản

1. **Nguyên tắc bất biến:**
   - `novels/<novel_id>/SOURCE/ORIGINAL/` — bản nguồn gốc ban đầu, chỉ đọc.
   - `novels/<novel_id>/SOURCE/WITNESSES/` — các bản nguồn phụ để đối chiếu khi cần, chỉ đọc, không tự ý xóa.
   - `novels/<novel_id>/SOURCE/CORRECTED/` — bản đã vá có ghi chép rõ nguồn gốc đối chiếu (chỉ dùng khi người dùng đồng ý vá chương thiếu từ nguồn phụ đúng ấn bản).
   - `novels/<novel_id>/batches/<batch_id>/SOURCE_CLEAN.txt` — bản sạch đúng dải của lô, khóa bất biến sau khi chốt nguồn vào dịch.
2. **Đa ấn bản (`edition`):**
   - Mỗi dòng trong `CHAPTER_MAP.csv` gắn với cặp `(edition_id, canonical_chapter)`.
   - Khi truyện có nhiều ấn bản, tách tên lô theo ấn bản để không đè chéo dải chương hay lẫn phiên bản giữa các lô.

---

### 2. Giải Mã Không Mất Chữ (`GB18030 -> UTF-8`) & Chuẩn Hóa Theo Profile

1. **Ưu tiên `GB18030` thay vì `GBK`/`GB2312`:** `GB18030` bao trùm bộ chữ Hán mở rộng và dấu câu thường gặp trong tiểu thuyết mạng Trung Quốc. Không dùng chế độ bỏ qua ký tự lỗi hoặc thay thế mù.
2. **Kiểm `0 \ufffd`:** Khi gặp lỗi giải mã, mở đúng vị trí byte lỗi, thử đối chiếu `utf-8-sig`, `gb18030`, `big5hkscs` hoặc so với nguồn phụ — không âm thầm cắt bỏ ký tự hỏng.
3. **Giữ dòng thô trước chuẩn hóa và kiểm theo `NOVEL_PROFILE.json`:**
   - Luôn cho thấy dòng thô trước khi chuẩn hóa để kiểm chứng mọi điểm bị lọc hoặc sửa.
   - Kiểm cụ thể các đặc thù nguồn truyện mạng: tiêu đề lặp kiểu 69shuba, ký hiệu ruby, thụt dòng đầu đoạn, ngoặc toàn độ rộng, quy ước xuống dòng (`LF`/`CRLF`).
   - **Bảo toàn dòng trắng có dụng ý:** Phân biệt khoảng cách giữa các đoạn trong chương với dòng trống phân cảnh/chuyển chương; giữ lại dòng trắng có dụng ý khi chạy `clean-source` và khi ghép, không nén mất dấu ngắt cảnh của tác giả.
   - **Tránh strip trước guard:** Đảm bảo bước lọc tiêu đề giả chạy trên đúng dạng dòng cần khớp trước khi xóa khoảng trắng hoặc dấu câu làm mất dấu hiệu nhận diện.

---

### 3. Đọc Hai Phía & Bảo Vệ Tiêu Đề Giả (`false_heading_guards[]`)

Tiêu đề giả xảy ra khi một dòng trong chính văn vô tình khớp với `chapter_heading_regex` (ví dụ nhân vật đọc một quyển bí lục ghi `"第3章 秘录"`, lời dẫn nhắc lại số chương, hoặc một dòng cố ý ngắt nhịp giữa cảnh).

| Yêu cầu | Tiêu chuẩn đạt | Cách làm sai (cấm) |
|---|---|---|
| Đọc ngữ cảnh hai phía | Mở các dòng trước và sau chỗ khớp để xác định là tiêu đề chương, vết web lặp hay chính văn. | Chỉ nhìn số lượng khớp regex hoặc xóa theo tần suất xuất hiện. |
| Phân biệt vết web với chính văn | Vết trang web lặp ngay sau tiêu đề -> bỏ bản rác; câu trong lời thuật/tên chương -> giữ nguyên 100% chữ gốc. | Gọt bỏ hoặc viết lại câu tiếng Trung để hết khớp regex. |
| Cô lập cấu hình | Ghi quy tắc chặn vào `NOVEL_PROFILE.json -> false_heading_guards[]` và ghi chú bẫy parser vào `DOMAIN_ERRORS_AND_LORE.md`. | Sửa cứng ngoại lệ của một bộ truyện vào mã nguồn helper dùng chung. |
| Kiểm lại sau khi thêm guard | Chạy lại `check-source --build-map`, xác minh số chương đúng và đối chiếu không mất ký tự thân truyện nào. | Tin rằng tổng số chương khớp nghĩa là không mất chữ. |

**Ví dụ thực chiến cần nhớ:**
- Một file nguồn có 122 vị trí khớp regex tiêu đề nhưng thực tế chỉ có 120 tiêu đề thật, còn lại là vết lặp hoặc đoạn tác giả cố ý ngắt dòng giữa chương. Chỉ khi đọc cả hai phía dòng khớp mới tách đúng bản rác mà không làm mất đoạn ngắt có chủ ý của tác giả.
- Tiêu đề có thể bắt đầu ngay sau chữ `章`, nhưng một câu tường thuật bắt đầu bằng cụm nhắc số chương không phải là tiêu đề.

---

### 4. Ma Trận Phân Loại `TITLE_ONLY` & `BODY_MISSING`

Không dựa vào tỷ lệ chữ để tự đóng kết luận. Luôn kết hợp ngữ cảnh chương, nguồn đối chiếu và quyết định người dùng:

Thân đủ nhưng tựa thiếu, dính tiền tố, sai hoặc trùng số thì tách số in khỏi khóa chương. Đối chiếu đúng truyện, tác giả, ấn bản và chương kề. Mục lục chỉ xác nhận tựa. Giữ bản gốc, chỉ xử lý khóa trùng trên bản làm việc khi đủ căn cứ rồi dựng lại bản đồ chương. Không sửa ép CSV hay đánh lại số cho đều.

| Dấu hiệu quan sát | Phân loại | Hướng xử lý |
|---|---|---|
| Chương phân quyển, lời xin nghỉ của tác giả, hoặc tiêu đề ngắt phần cố ý (được xác nhận qua mạch truyện, nguồn phụ hoặc người dùng). | `TITLE_ONLY` | Ghi rõ phân loại và lý do trong `CHAPTER_MAP.csv`; báo tại điểm chốt `W1`. |
| Có tiêu đề nhưng thân trống, đứt cụt giữa câu, hoặc bị thay bằng dòng thông báo VIP / chống sao chép / văn bản nhiễu. | `BODY_MISSING` | **Chặn tiến sang `W2`** cho tới khi vá được thân chương từ nguồn phụ đúng ấn bản (lưu vào `SOURCE/CORRECTED/`) hoặc người dùng xác nhận loại/giữ lại chương đó trong dải. |
| Chương ngắn bất thường chưa rõ là cố ý hay bị cắt cụt. | Chưa phân loại | Mở đọc nội dung chương, hai chương kề và nguồn phụ (nếu có); nếu vẫn chưa chắc, giữ nguyên và hỏi người dùng tại điểm chốt `W1`. |

---

### 5. Đối Chiếu Nguồn Phụ Có Chọn Lọc & Kiểm Chứng Sau `NEW`

1. **Khi nào mở nguồn phụ (`SOURCE/WITNESSES/`):**
   - Chỉ đối chiếu khi có chỗ thiếu thân, nghi lỗi OCR, số chương lệch hoặc dị bản có hệ quả đến cốt truyện/lời thoại. Khớp ít nhất hai dấu mốc độc lập trong cảnh (nhân vật, hành động, lời thoại), đừng dựa vào số dòng hay thứ tự tệp cào. Hai bản cùng lỗi chưa chứng minh tác giả viết sai. Chỉ vá phần đã xác minh đúng ấn bản, tránh chép cả câu từ trang chèn nhiễu chống sao chép.
   - Không tự xóa nguồn phụ sau khi xem, và không dịch song song hai bản dự phòng.
2. **Khi có nguồn mới tốt hơn đến muộn:**
   - Lưu nguyên bản vào `SOURCE/WITNESSES/`, đối chiếu biên đầu/giữa/cuối với ấn bản đang dùng.
   - Không chạm vào `SOURCE_CLEAN.txt` của lô đã khóa `RAW0.txt` và không tự đổi dấu vết các chương đã đăng (`POSTED`) khi chưa có quyết định người dùng.
   - Trình rõ khác biệt và các lựa chọn (gắn ấn bản mới cho lô sau, vá riêng chương `BODY_MISSING`, hay giữ nguyên nguồn hiện tại) để người dùng chốt.
3. **Kiểm chứng parser ngay sau khi tạo project (`NEW`):**
   - Chạy công cụ parser trên toàn bộ nguồn hiện có và soi thẳng vào **dải chương mục tiêu**.
   - Một parser khớp hàng trăm tiêu đề trên toàn file nhưng trượt dải 10 chương cần dịch là chưa đạt — phải sửa cấu hình `NOVEL_PROFILE.json` và chạy lại đúng phần bị ảnh hưởng trước khi vào `W1`.

---

### 6. Danh Mục Tự Kiểm Trước Điểm Chốt `W1`
- [ ] `python -B nwu.py batch start --novel N --range 1-5` mở đúng dải, không đụng lô khác.
- [ ] `check-source --build-map` sạch lỗi giải mã (`0 \ufffd`), giữ đủ lời thoại, chính văn, dấu ngắt cảnh, dòng trắng có dụng ý và lời tác giả.
- [ ] Mọi chỗ cắt đáng ngờ đã đọc hai phía; mọi `false_heading_guards[]` không làm mất byte thân truyện.
- [ ] Mọi chương ngắn/trống đã phân loại `TITLE_ONLY` hoặc `BODY_MISSING` bằng ngữ cảnh/nguồn đối chiếu (không dùng tỷ lệ chữ).
