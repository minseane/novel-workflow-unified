# Tài liệu tra cứu QA, `NEGATIVE_KEEP` hẹp và bàn giao KEEP (`nwu-reader-qa`)

Tài liệu tra cứu nhanh đi kèm [W4_READER_QA.md](../../../../workflow/stages/W4_READER_QA.md) và [W5_CORRECTION_EXPORT.md](../../../../workflow/stages/W5_CORRECTION_EXPORT.md).

---

## 1. Phân loại mức ảnh hưởng khi biên tập

| Mức | Nhóm vấn đề | Ví dụ điển hình | Cách xử lý |
|---|---|---|---|
| **Nặng (sai nghĩa / toàn vẹn / khóa)** | Đổi nghĩa, bỏ/thêm đoạn, sai nhân vật hoặc phe, đảo phủ định/nhân quả, nhầm lớp tường thuật, sót CJK, hỏng tiêu đề/số/đơn vị, phá quyết định đã chốt hoặc `NEGATIVE_KEEP`. | Đổi *"Hội Đấu Giá Stars chúng tôi"* thành *"chúng ta"* kéo khách ngoài hội vào trong hội; bỏ sót lời thoại sau câu dẫn (như C840); nhầm chủ thể của `自己`. | Sửa ngay trên bản nháp theo ngữ cảnh; nếu đụng quyết định đã chốt hoặc hai cách hiểu ngang nhau thì nêu rõ để người dùng quyết. |
| **Trung bình (thuật ngữ / xưng hô / văn cứng rõ)** | Áp sai thuật ngữ đa nghĩa sang nghĩa thường; dịch nửa vời; trượt cặp xưng hô hoặc giới tính trong cảnh; cụm Hán–Việt dày đặc hoặc cụm ghép tự mâu thuẫn / nhầm đồng âm; văn dịch sát gây cứng, đứt nhịp rõ. | Lọt 7 dòng xưng hô không có tên nhân vật; dịch cứng *"gắt gao nhìn chằm chằm"*, *"sinh mệnh thể"*, *"lối tuyến đường"*; lỗi lặp theo họ kiểu `何止百倍`. | Mở từng cảnh phân xử `SỬA` / `GIỮ`, dò họ lỗi hai chiều khi có dấu hiệu lặp; không thay hàng loạt mù. |
| **Thuần gu (không ép sửa)** | Hai cách diễn đạt đều đúng nghĩa, đúng giọng nhân vật và tự nhiên với độc giả Việt. | Đổi từ đồng nghĩa theo sở thích cá nhân hoặc tìm cách xóa từ theo mật độ. | **Giữ nguyên** để tránh nhiễu diff và tránh sửa oan cách nói có chủ ý. |

---

## 2. Quy tắc `NEGATIVE_KEEP` hẹp (tách 3 việc)

Tránh lặp lại ca thực tế **NC (`NK-NC-001 / NK-NC-003`)** (lưu nguyên câu Việt vừa dễ làm tưởng nhầm cảnh báo đã tắt, vừa khóa oan vế khác khi W5 cần sửa đúng quyền):

1. **Bảo vệ đúng đoạn nhỏ nhất có nghĩa:** Ghi đúng đoạn đích cần bảo vệ kèm chương, bản, phạm vi và ngữ cảnh; chỉ khóa cả câu khi chính cả câu đó phải giữ nguyên. Đối chiếu lý do giữ với câu hiện tại. Làm theo yêu cầu mới đã rõ, chỉ hỏi nếu còn hai cách hiểu dẫn tới kết quả khác nhau.
2. **Định vị tách riêng chương và dòng:** Ghi chương tách riêng, tọa độ dòng dạng `L594` theo mode hiện có — không ghép kiểu `C1008:L594` dễ khiến bộ đọc nới sang cả chương hoặc lấy nhầm chữ số `1008`. Khi gặp bản ghi cũ dạng ghép, phải đối chiếu chương và đoạn thật; nếu đã chèn/xóa dòng thì tìm lại bằng đoạn kề duy nhất; còn mơ hồ thì giữ nguyên đoạn rủi ro và báo xem riêng.
3. **Khớp tín hiệu radar đúng lần xuất hiện & đúng điều kiện:** Một đoạn có thể chứa nhiều lần xuất hiện và có lỗi thật ngay cạnh ngoại lệ; số đoạn hai phía bằng nhau cũng không chứng minh hai câu tương ứng. Chỉ bỏ qua cảnh báo gắn chắc vào đúng lần xuất hiện được miễn, giữ cảnh báo ở các lần khác. Với cảnh báo thiếu đích ở cấp chương chưa ánh xạ chắc sang câu nguồn, giữ nghi vấn kèm ngoại lệ để AI tự đối chiếu. Không dùng `reason` hay `verdict_tag` làm từ khóa khớp.

---

## 3. Tiêu chí chọn KEEP có hệ quả cho `build-review-pkg --keep`

Truyền mảng JSON `[{"chapter_id": ..., "line": ..., "text": "..."}]` vào `batch build-review-pkg --keep ... --out-dir <mới trong staging>`:

| Nên đưa vào `--keep` | Không đổ vào `--keep` |
|---|---|
| Câu bị đề nghị khôi phục/sửa lời thoại sau câu dẫn nhưng bên biên tập quyết giữ (như nghi cụt thoại kiểu **C840**). | Mọi dòng không chỉnh sửa trong chương. |
| Dấu câu, chơi chữ hoặc cách gọi hai vai cùng một người có chủ ý nhưng dễ bị hiểu nhầm là lỗi (như dấu nháy chơi chữ **C949**). | Mọi cảnh báo máy vô hại đã rõ ràng (không ảnh hưởng cách hiểu). |
| Ngoại lệ giữ nguyên một cụm/câu có nguy cơ đổi sắc thái, người nói hoặc quan hệ nhân vật. | Nhận định, phán quyết hay lý lẽ biện hộ của bên sửa (tuyệt đối không nhét vào gói trung lập). |

*Lưu ý:* Giữ nguyên một thuật ngữ không bảo chứng phần còn lại của câu đó đã đúng; luôn để nguyên câu thật để người kiểm tự đối chiếu nguồn và cảnh.

---

## 4. Quy tắc trình bày thay đổi trước/sau

- Khi nêu ví dụ trong chat hoặc kiểm `independent.json`:
  - Trình bày **đủ câu** (`before` và `after`), kèm vị trí chương/dòng và lý do ngắn gắn với `SOURCE`/tri thức.
  - Giữ nguyên ký tự `|`, xuống dòng và câu trích; đặt các điểm cần người dùng chốt lên đầu.
  - **Không** gán cặp trước/sau giả cho câu giữ nguyên.
  - **Không** bóp méo khoảng trắng, dấu câu hay xuống dòng của `Reader_CURRENT.txt` chỉ để né lỗi hiển thị của một trình đọc hoặc trình xuất PDF riêng lẻ — xử lý riêng ở khâu render.

---

## 5. Ma trận xử lý nhanh các yêu cầu W5

| Yêu cầu của người dùng | Phạm vi đọc bắt buộc | Dò họ lỗi? | Hành động sửa & xuất |
|---|---|---|---|
| **Chỉ xuất bản** (`export-only`) | Kiểm bản Reader hiện hành, edition, pending và phạm vi chương. | Không | Chạy thẳng `w5-export --chapters` đúng định dạng yêu cầu; không sửa văn. |
| **Đổi câu này** | Mở đủ chương được báo + nguồn + cảnh kề (từ bản mới nhất). | Chỉ khi thấy dấu hiệu lặp rõ | Sửa cục bộ bằng `apply-reader`, đọc lại đoạn sửa và biên rồi mới báo. |
| **Sửa cả họ trong lô** | Mở chương báo + từng cảnh khớp từ `sweep-family` hai chiều. | Có (nguồn + đích + biến thể) | Phân xử từng cảnh (`SỬA`/`GIỮ`); chỗ ngoài phạm vi chỉ báo, không tự sửa. |
| **Đổi cách dịch từ đây** | Rà quy ước hiện tại, tên ghép (như họ *Madara*) và chương trong phạm vi. | Có (kèm cụm ghép dài nhất) | Cập nhật tri thức project ngay trong quyền, áp sửa phần liên quan; tránh lệch giữa `MASTER` và `BATCH`. |
| **Lỗi ở bản đã giao / đã đăng trước đó** | Mở đúng edition và bản đã giao/remote thật. | So sánh không sửa lịch sử | Sửa Reader trước trong phạm vi; chỉ chạm bản đăng khi được giao rõ remote, dựng sửa trên nền remote hiện thời. |
