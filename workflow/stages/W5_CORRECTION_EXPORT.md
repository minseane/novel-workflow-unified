# W5 · Sửa qua nhiều lượt, xuất đúng bản và Fast Hako

Xuất hoặc đăng thuần được miễn. Trước khi sửa nghĩa, câu chữ, giọng hay danh xưng, Main và QA đọc phần nghề liên quan và Canon hiện hành.

Independent QA · `workflow/subagents/independent-qa-reviewer.md` (mid-tier High, mục W5/W6 khi cần). Trước khi ghi tri thức dùng lại có hệ quả, giao diff cho QA theo W6. Chốt W4 xong giao Reader và tệp yêu cầu; lấy bản đọc không tự đóng lô. Không còn góp ý/xuất thêm thì bỏ W5, luôn rà W6 trước đóng. Đọc `must_read` và phần `W3_HANDOFF.md` liên quan. Nếu lộ nghĩa mới, kiểm lại gốc trước khi sửa. Khi lỗi lặp hoặc đổi quy ước, chạy `radar sweep-family`, so ngoại lệ, các chương chưa sửa và bản xuất thật. Không suy đủ từ mẫu.

> **Phạm vi:** Sửa phản hồi nhiều lượt trên `Reader_CURRENT.txt` đúng ấn bản, xuất đúng chương/định dạng chọn (gồm Hako TXT chia 20 chương) và chạy **Fast Hako** khi được giao quyền rõ.
> **Phương pháp sửa nền:** Dùng chung quy trình ở [W4_READER_QA.md](W4_READER_QA.md), giữ đúng phạm vi W5 — không tự rà lại toàn lô như W4.

```text
python -B nwu.py patch apply-reader --novel demo --chapter 1 --before "Anh gật đầu." --after "Anh lắc đầu."
```

---

## 1. Hiểu đúng yêu cầu và giữ mạch qua nhiều lượt

1. **Phân biệt bốn loại yêu cầu trước khi chạm tệp:**
   - **Đổi câu này:** Sửa cục bộ đúng câu/cảnh (không tự đổi canon).
   - **Sửa cả họ trong lô:** Dò họ lỗi và mở từng cảnh trong phạm vi được phép.
   - **Đổi cách dịch từ đây:** Cập nhật quy ước lâu dài và rà tên ghép/chỗ chịu ảnh hưởng.
   - **Chỉ xuất / định dạng (`export-only`):** Giữ nguyên Reader đã duyệt; xử lý ngoặc kép/ngắt cảnh ở bước render; không ép W4/W6 hay tự chỉnh văn.
2. **Giữ mạch trên bản mới nhất:**
   - Main sửa trực tiếp `Reader_CURRENT.txt` đúng ấn bản; **mỗi lượt luôn đọc từ byte mới nhất trên đĩa**, không dùng bản nạp lượt đầu. Lần đọc/sửa/xuất kế dùng ngay bản mới; giữ lịch sử và bản xuất cũ, không tạo bản sao mỗi lượt, không tự xóa/di chuyển bản cũ hay tự đồng bộ Hako.
   - Đổi phiên thì kế thừa quyết định còn hiệu lực và việc dở. Không bắt người đọc nhớ số chương: từ câu nhớ gần đúng tìm đúng đoạn và chương thật, đối chiếu nguồn, giọng điệu, người nghe, từ điển và ngoại lệ khi chạm nghĩa.
   - Nhiều chỗ tương tự dẫn tới hai cách sửa khác nhau → hỏi ngắn gọn. Trái canon đã chốt → giải thích ngắn điểm trái, đề nghị phương án rồi tôn trọng lựa chọn có đủ thông tin của người dùng.
3. **Nghi ngờ bản gốc:** Không phỏng đoán hay sửa nguồn; mở nguồn đối chiếu để phân biệt lỗi dịch, gu, đổi canon và lỗi thật của nguyên tác.

---

## 2. Sửa tại chỗ chính xác (nghề Trung–Việt và thao tác công cụ)

### 2.1 Bẫy dịch Trung–Việt thường gặp khi sửa W5
- **Người nói, người nghe và chủ thể từng mệnh đề:** Trong `“他叫她慢一点”`, người bảo và người được bảo chậm lại là hai người khác nhau — không lấy danh xưng kính trọng của người trước thay tự động cho cả hai.
- **Tránh lặp danh xưng khi sửa tên (tra đủ hai trật tự):** Yêu cầu kiểu *"sửa tên thầy Lâm"* phải kiểm *"thầy"* là quan hệ, danh xưng đi kèm tên hay trích dẫn tên, và **tra đủ cả hai trật tự danh xưng** (trước tên *“thầy Lâm / Đại nhân X”* và sau tên *“Lâm tiên sinh / X đại nhân”*); đọc thành tiếng cả câu sau sửa.
- **Cùng gốc khác nhịp và chủ ý:** *"Thế này mẹ kiếp"* và *"cái này mẹ kiếp"* có thể chung câu Trung nhưng khác nhịp và sắc thái — không thay hàng loạt theo cụm.
- **Rà tên ghép khi đổi cách gọi lâu dài:** Chốt đổi tên/thuật ngữ (vd họ **Madara**) → rà ngay tên ghép và phần còn dùng, cập nhật thẳng tri thức project trong quyền thay vì chờ W6. Tên nhiều nghĩa tra [W2](W2_TERMINOLOGY.md) rồi trở lại câu đang sửa.

### 2.2 Dùng công cụ đúng thứ tự (xác minh rồi mới báo)

Yêu cầu soát toàn bộ theo quy ước → lấy các mục xuất hiện trong nguồn thuộc dải và quy ước văn phong liên quan, so biến thể hai chiều với từng Reader mới nhất (ví dụ người dùng nêu là điểm bắt đầu), xử lý theo W4, tách họ mới ngoài quyền để báo và nêu phần thiếu nguồn.

- **Dò họ lỗi hai chiều:** Dùng `radar.py sweep-family` (mẫu trực tiếp hoặc file) và `glossary-query` (parser thực, trả nguồn/đích, đoạn kề, tách số lần xuất hiện với số dòng, báo rõ khi cắt). Với lỗi lặp, dò toàn dải Reader hiện làm, mở rộng khi có căn cứ cùng lỗi, chỉ sửa trong quyền; phân biệt cùng chữ với cùng nghĩa, giữ tên riêng/nghĩa khác, chỉ báo ngoài phạm vi khi thật sự là lỗi liên quan.
- **Áp sửa & hậu kiểm:**
  - `patch apply-reader` (hunk nhiều dòng, đích chỉ rõ; câu trùng kèm câu trước/sau). Preview và ghi dùng chung kết quả sau ghép (khóa trước ghi, đúng câu/biên, không chồng lấn, chương, thân, byte ngoài phạm vi, đọc lại) và báo tín hiệu có vị trí: cụm bị xóa ở hunk, lặp mới qua mối nối, hai biến thể còn sót, đổi số/đơn vị/phủ định khả nghi, lệch bố cục/ngoặc và `batch_remaining_hits`/`remaining_in_batch` (không tự sửa theo cảnh báo).
  - `patch bulk-replace` chỉ cho biến đổi rõ ràng, đơn nghĩa (tên riêng chắc chắn, lỗi chính tả xác nhận) sau preview và đối chiếu ngoại lệ.
  - **Thứ tự bắt buộc:** Áp sửa → mở lại tệp đọc đoạn sửa, câu kề, ca không được sửa, phạm vi và tác dụng thực → **rồi mới báo số chỗ đã sửa** (trình diff ròng khớp bản cuối cùng lý do thật).
- **QA preview ở W5:** Miễn xuất hoặc đăng thuần, sửa đúng chữ hẹp hoặc bulk đơn nghĩa (có radar ngữ cảnh, kiểm sau vá và mẫu dương/ngoại lệ). Sửa có lựa chọn nghĩa, phủ định hoặc vai vế chưa được duyệt chính xác cần **QA preview đúng chỗ** (một chữ cũng đảo nghĩa — không miễn theo mốc 15/20 dòng). Sửa cục bộ xong dừng ngay tại câu, không chép nhật ký từng lượt. Khi Reader đổi, xuất lại. Nếu cần JSON đủ, dùng `--full-output` ngay từ đầu.

---

## 3. Xuất đúng bản được chọn (`w5-export --chapters`)

Soát nhãn biên tập trên chương xuất và sau sửa Reader, kể cả xem trước. Docs đủ thì khỏi thêm TXT.

```text
python -B nwu.py export w5-export --novel N --chapters 590-610 --reader-only --out-dir novels/N/exports/reader_590_610
```

- **Phạm vi chương:** `w5-export --chapters` nhận dải/danh sách cấp truyện (vd **C590–610** ghép cuối C361–600 với đầu C601–700) và đường một batch cũ. Chỉ thêm `--use-publish-index` khi đã xác nhận số hiển thị 1–1 theo edition, không gộp/tách (Reader gốc giữ số nguồn).
- **Định dạng & Google Docs:** TXT, Hako TXT chia cụm (`--hako-split-chapters 20`, độc lập và không nhúng ảnh), Markdown, EPUB 3, custom, chương cắt, ZIP và note theo từng đích. Xuất Google Docs theo [Saved Skill](../../docs/GEMINI_TASK_USER_SKILL.md) đúng bản Reader, chương và chú thích; bỏ qua liên kết và `.gdoc` khi gom tệp.
- **Kiểm trước & sau xuất:** Đối chiếu edition, chương thiếu/trùng/pending và xung đột nội dung; chỉ sinh đích được yêu cầu (không ghi đè ZIP cũ). Sau sửa Reader, xuất lại phần ảnh hưởng từ bản hiện hành. Dùng verification từng tệp/ZIP, mở chỗ có cảnh báo và xem mẫu khi xuất lần đầu/đổi định dạng (tiêu đề, thứ tự, chỗ cắt, lời tác giả, chú thích, mục lục, chiều chữ). Chỉ gửi liên kết đã kiểm (đối ID Drive), nêu dải chương, phần thiếu và phần chưa đăng.
- **Lời tác giả, inline note & tục/nhạy cảm:** Reader giữ nguyên nội dung; xuất đăng **mặc định giữ lời tác giả**, chỉ lược khi có lựa chọn đã chốt. **Không** cắt mù từ dấu vạch ngang đầu tiên đến hết chương — nhận diện đúng khối lời tác giả thật, giữ ngắt cảnh và chính văn phía sau; vạch mơ hồ giữ và báo. Phân biệt với inline note `[[note: ...]]` theo từng đích. Xét cảnh báo tục/nhạy cảm theo ngữ cảnh, tôn trọng cường độ/cách che đã chọn, nêu rủi ro nếu còn — không tự kiểm duyệt khi chỉ xuất tệp.

---

## 4. Fast Hako (`publishers/hako.py`)

> **Tách quyền & link Hako:** Nội dung đã duyệt, lưu Drive và Hako là ba phạm vi riêng (một lệnh rõ có thể giao cả ba). Đích và dải đã rõ thì chạy thẳng với `--apply`; chỉ hỏi khi cần xem trước, chưa rõ sửa Hako hay cả Reader, hoặc neo/ID mơ hồ. Chỉ khi thiếu đích mới xin **link trang truyện Hako** (nhận cả `/truyen/...`, `/ai-dich/...`, `/sang-tac/...` và `/action/series/{id}/manage`, tự lấy series ID và suy phân mục từ link chương cùng ID trên trang đó, không thêm GET).

Trên PC, nếu thiếu phiên thì chạy `publish admin login` để người dùng đăng nhập. Chỉ hỏi link khi chưa rõ truyện. `publish pull` chỉ tải truyện của mình. Xem trước mặc định. `--apply` chỉ lưu tại máy, không POST hay sửa sổ. Nối bằng cùng lệnh. `--refresh` tải lại, `--rebuild` dựng ngoại tuyến. Kiểm chương và note thiếu trước khi giao.

Máy mới cần thư mục `novels/<ID>/` và link truyện nếu chưa có sổ. Dùng ID hoặc link tập cho `--book`. Nếu chỉ biết số thứ tự, xem `publish map` trước. Ảnh trong chương giữ dạng liên kết. EPUB của `pull` và `w5-export` nhận `--author NAME` và `--cover FILE` (PNG/JPEG trong `novels/<ID>/assets/`).

Trong thân chương, `push` tự gắn `[[note: …]]` (1–500 ký tự, không lồng). Sau gián đoạn, `publish map --apply` đối soát ID chương. Nối `publish push --apply` với cùng nội dung cho chương dở để kiểm và gắn `pending_notes`. Nếu còn `HAKO_PENDING`, giữ sổ, báo ID và kiểm trang sửa chương. Không phát lại POST chưa rõ kết quả.

`--occurrence N` chọn lần thứ N sau lọc neo. Xóa đúng đoạn biên bằng `--before TEXT --after "" --drop-paragraph --edge first|last`. Thêm `--if-present` nếu cho phép vắng.

Khi chẩn đoán mới kiểm cấu hình bằng `publish admin doctor --json`. Khi đó mới so `browser_profile_id` giữa hai kho. Cấm mở, in hoặc giao `user_config/hako_config.json` cho worker.

Đăng Reader hiện tại bằng `publish push --batch BID`. Chỉ dùng `--file` khi người dùng chỉ định. Báo nếu bản xuất cũ lệch Reader. Kiểm ID và tập ở `/action/series/{id}/manage`. Kiểm nội dung trong `<textarea>` editor, giải mã `html.unescape` đúng một lần. Trang công khai có thể ẩn hoặc lưu đệm.
- Xem [CLI_INTERFACE.md](../helpers/CLI_INTERFACE.md) để chọn lệnh, chuyển chương hàng loạt và đối chiếu gói treo. Không phát lại POST khi chưa rõ kết quả. Chỉ dùng `publish map --release-missing` cho gói mất đã xác nhận vắng hoàn toàn.
- Sửa đúng đoạn trên bản web hiện tại. Giữ nguyên mọi phần ngoài yêu cầu, kể cả ảnh và note. Đọc ví dụ, kiểm chỗ lặp và số hit ẩn trong preview. Đổi tên qua `--edits-file` với `[{"id":"123","title":"Tên chương đã sửa"}]`.

### 4.1 HTTP, nhịp gửi và lỗi thực tế
Sau khi gửi, kiểm kết quả từng chương và đối soát sổ trước khi báo xong.
- **Nhịp gửi & `Retry-After`:** Mặc định `pacing: adaptive` dùng đồng hồ đơn điệu (`monotonic`), tái neo khi hết hạn, `remaining` tăng hoặc `limit` đổi, ưu tiên `reset` thật, bảo toàn `fixed`. **GET 429 thử lại tối đa 1 lần** với `Retry-After` hợp lệ `<=120`s (`>120`s báo mốc nối lại, không cắt xuống 120, không giữ khóa ghi truyện khi chờ).
- **Chống ghi trùng & an toàn:** Đánh dấu nguyên tử trong sổ trước POST; timeout/đứt mạng **không phát lại POST mù** — đối chiếu qua `publish map`/đọc đích rồi nối phần thiếu. Tách rõ: đã gửi, đã xác nhận thao tác, đã ghép ID, đã đối nội dung; chỉ đăng lại sau khi xác minh đã xóa và có yêu cầu rõ. Bắt redirect đăng nhập cùng site (`HAKO_AUTH`) trước kiểm 200; escape văn bản mới 1 lần (giữ entity/thẻ cũ, cho phép `A & B`, `[Hệ thống]`); kiểm đủ dãy note và ảnh trên mọi nhánh sửa.
- **Dán tay 1 chương vào ô Hako:** Chỉ khi được xin, bỏ tựa và xuống dòng 1 lần giữa đoạn văn xuôi (không dòng trống thừa), giữ bố cục có dụng ý và giữ nguyên định dạng xuất hàng loạt.

### 4.2 Ảnh minh họa & ImgBB trong `push` và `edit`

Khi yêu cầu đăng kèm ảnh, `publish push` tự giải quyết URL theo thứ tự (không hỏi lại từng ảnh; chỉ làm ảnh hoặc xem trước không tải lên, không ghi sổ):

Ưu tiên link đã có, rồi cache SHA-256 trong sổ. Chỉ tải ảnh cục bộ còn thiếu theo quyền đã giao. Xem thứ tự chọn link, bảo mật và cách lưu khóa trong [CLI_INTERFACE.md](../helpers/CLI_INTERFACE.md).

   - Khi `IMGBB_KEY_MISSING`:
     > “1. Đăng nhập [ImgBB](https://imgbb.com). 2. Vào [trang API](https://api.imgbb.com), bấm **Get API key**. Bạn có thể dán khóa vào cuộc trò chuyện riêng này để mình lưu giúp và đăng tiếp. Hoặc tự tải ảnh lên ImgBB rồi gửi link trực tiếp.”
   - Dùng `save_imgbb_key` khi được nhờ. Chỉ xác nhận đã lưu, không lặp lại khóa.
**Neo ảnh và lỗi tải**
   - `push --images`: `{"150":[{"source":"assets/page.jpg","after":"Câu kết.","before":"Câu mở"}]}`. `edit` thêm ảnh: `--image SOURCE --left "Câu kết." --right "Câu mở"` (thay ảnh: `--replace-url URL_CŨ`).
   - Để chèn nhiều ảnh, dùng `edit --id ID --images-file JSON`. Khóa JSON là số chương như ở `push --images`. ID trên web chỉ dùng cho `--id`. Kiểm lại editor trước khi báo thành công.
   - **Giữa hai đoạn:** `after`/`--left` khớp cuối đoạn trước và `before`/`--right` khớp đầu đoạn sau. **Đầu chương (trước đoạn đầu):** để rỗng `after` (`""` / `--left=""`) và `before`/`--right` khớp chính xác biên đoạn đầu. **Cuối chương (sau đoạn cuối):** `after`/`--left` khớp chính xác biên đoạn cuối và để rỗng `before` (`""` / `--right=""`). Không để rỗng cả hai; kiểm đủ số ảnh, thứ tự và cặp neo trước khi gửi, mơ hồ chỉ hỏi phần chưa rõ.
   - Khi `IMGBB_UPLOAD_FAILED`, nêu đúng chương và ảnh thiếu, gợi ý gửi link tay — không nhầm lỗi mạng thành thiếu khóa, không đăng thiếu ảnh. `/action/chapter/batch-store` cấm `<img>` (endpoint nội bộ); chương có ảnh tạo lẻ tại `/action/chapter/store`, escape `<img src="...">` một lần.
**Ranh giới W5 & dự phòng:** Chỉ publisher chèn `<img>`; `export.py`, `Reader_CURRENT.txt` và `w5-export` (EPUB, TXT, Hako TXT 20 chương) không nhúng minh họa trong thân chương. Dịch/vẽ ảnh dùng [nwu-asset-localization](../../.agents/skills/nwu-asset-localization/SKILL.md) hoặc [nwu-scene-illustrator](../../.agents/skills/nwu-scene-illustrator/SKILL.md). Giữ tải tay ImgBB và đổi ảnh trên web làm dự phòng. Phân biệt người dùng báo đã sửa với chính AI đọc lại từ Hako.

---

## 5. Tra nhanh theo yêu cầu W5

| Yêu cầu | Phạm vi đọc | Dò họ lỗi? | Hành động |
|---|---|---|---|
| **Chỉ xuất** (`export-only`) | Reader hiện hành, edition, pending, dải chương. | Không | Chạy thẳng `w5-export --chapters`; không sửa văn. |
| **Đổi câu này** | Chương báo + nguồn + cảnh kề (bản mới nhất). | Khi thấy dấu hiệu lặp | Sửa bằng `apply-reader`, đọc lại đoạn sửa và biên rồi báo. |
| **Sửa cả họ trong lô** | Chương báo + từng cảnh từ `sweep-family` hai chiều. | Có (nguồn + đích + biến thể) | Phân xử `SỬA`/`GIỮ` từng cảnh; ngoài phạm vi chỉ báo. |
| **Đổi cách dịch từ đây** | Quy ước hiện tại, tên ghép và chương trong phạm vi. | Có (cụm ghép dài nhất) | Cập nhật tri thức project trong quyền, áp sửa phần liên quan. |
| **Lỗi bản giao / đã đăng** | Đúng edition và bản giao/remote thật. | So không sửa lịch sử | Sửa Reader trước trong quyền; chỉ chạm Hako khi được giao rõ (`publish edit` trên nền remote). |
| **Đăng chương / ảnh Hako** | Link truyện (hoặc `/action/series/{id}/manage`), tập/dải/file/neo ảnh. | Không | Chạy thẳng `publish map`/`publish push` (§4.2) rồi đối soát thực tế. |

Chỉ xuất thì kiểm bản, ấn bản, dải và tệp giao. Sửa hẹp thì kiểm cảnh và biên. Lỗi lặp hoặc đổi quy ước mới chạy `radar sweep-family` hai chiều. `--pattern` mặc định là chuỗi nguyên văn, thêm `--regex` khi cần. Giữ `exports_dir` theo [CLI_INTERFACE.md](../helpers/CLI_INTERFACE.md). Sửa nhẹ hoặc xuất lại TXT/Hako/EPUB từ v1 dùng ngay dữ liệu đã chốt, không hỏi chuyển truyện hay tạo CAST. Có bài học dùng lại được thì đề nghị lưu W6. Khi giao TXT để dán, so các dòng còn dấu sao, dấu trích dẫn hoặc mã với Reader và giữ ký hiệu có nghĩa.
