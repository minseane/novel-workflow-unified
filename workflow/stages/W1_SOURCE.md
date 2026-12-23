# Quy Trình Giai Đoạn `W1` — Làm Sạch, Kiểm Nguồn & Chốt Dải Chương

Kiểm đúng tập chương, cả dải không liền, thân, thứ tự và biên hai phía. check-source chỉ xem trước. Dùng --build-map để ghi lô thật, sau đó trình Gate W1 kể cả nguồn sạch. Không sửa nguồn đã gắn RAW0. Main kiểm lại dấu lỗi nguồn đã ghi trong DOMAIN_ERRORS_AND_LORE.md theo cảnh và ngoại lệ trước khi chốt, kể cả khi tự soát, để tránh xóa nhầm số liệu thật.


So hai phía đầu đề nghi ngờ, kiểm thân, VIP, ngắt cảnh, phần dẫn và lời tác giả. Chỉ dùng --title-only khi xác minh chương thật sự chỉ có tiêu đề. Báo cả nguồn sạch và đợi chốt W1 trước W2. --build-map ghi bản đồ cùng nguồn đã kiểm. Khi loại chương theo quyết định, so lại tập chương thực trong file, kể cả tiêu đề và đoạn cuối.

`python -B nwu.py batch check-source --novel demo --batch C1_2 --source novels/demo/SOURCE/ORIGINAL/book.txt --build-map`


`W1` nhận nguồn thô của bộ truyện đã khởi tạo, làm sạch trung thực thành `SOURCE_CLEAN.txt` đúng dải, cập nhật ánh xạ chương `CHAPTER_MAP.csv` và chốt dải trước khi sang `W2`. Nếu truyện chưa được khởi tạo hoặc chưa có `NOVEL_PROFILE.json` hợp lệ, chuyển sang [NEW.md](NEW.md) trước.

- **Kỹ năng gắn liền:** [.agents/skills/nwu-source/SKILL.md](../../.agents/skills/nwu-source/SKILL.md) (chi tiết tại [source-integrity.md](../../.agents/skills/nwu-source/references/source-integrity.md))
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
python -B nwu.py batch check-source --build-map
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
- Nói rõ chương nào chỉ có tiêu đề, chương nào thiếu nội dung và bản đối chiếu giúp được gì. Nêu hệ quả và đề xuất cách xử lý.
- Cho biết số chương, độ dài điển hình, chương dài bất thường và dự kiến chia phần tiếp theo bằng lời thường.

**Nguyên tắc chốt:**
- **Luôn chờ người dùng chốt `W1` ngay cả khi nguồn sạch.**
- Không biến việc kiểm kỹ thuật hay chọn nguồn phụ thành một điểm chốt thứ hai tách rời — gom gọn những quyết định thật vào điểm chốt `W1` này.
- Sau khi người dùng chốt, bàn giao `batch_id`, đường dẫn `SOURCE_CLEAN.txt`, phạm vi `CHAPTER_MAP.csv` và các ghi chú nguồn đã lưu sang [W2_TERMINOLOGY.md](W2_TERMINOLOGY.md).

Khi thực sự dùng bản phụ để bù hoặc phân xử, lưu bản đối chứng được phép một lần dưới tên mới trong SOURCE/WITNESSES/, dùng lại nếu đã có. Ghi rõ nguồn, ấn bản, chương và đoạn lấy vào ghi chú đang dùng. Không sửa bản đã lưu.
Ví dụ lấy chương 1 và 3 — batch start --novel ID --range 1-3 → batch check-source --novel ID --batch BID --source FILE --build-map --exclude-chapters 2 --reason "Outside requested scope".

Nguồn đã chốt. Chuyển sang rà tên và xưng hô nhé?

Rà watermark nghi vấn “[零一二三四五六七八九十百千万]{2,5}” và dấu hỏi ASCII xen giữa chữ Hán (?<=[一-鿿])\?(?=[一-鿿]). Đọc hai phía, giữ câu hỏi thật và nguyên bản.

Đối chiếu dải chương đã giao với nguồn thật và mốc hai đầu, kể cả khi nối lô.

Dùng probe-source --summary khi nguồn lớn. Nếu văn xuôi Hako mỗi dòng là một đoạn thụt hai khoảng rộng, chuẩn hóa ngay trên bản làm việc trước chốt hash. Giữ thơ, thư và bố cục đặc biệt, giữ nguyên ORIGINAL.
