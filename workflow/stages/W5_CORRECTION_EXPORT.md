# W5 · Sửa qua nhiều lượt, xuất đúng bản và Fast Hako

Independent QA · `workflow/subagents/independent-qa-reviewer.md` (mid-tier High, mục W5/W6 khi cần). Trước khi ghi tri thức dùng lại có hệ quả, giao diff cho QA theo W6. Chốt W4 xong giao Reader và tệp yêu cầu; lấy bản đọc không tự đóng lô. Không còn góp ý/xuất thêm thì bỏ W5, luôn rà W6 trước đóng.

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

- **Dò họ lỗi hai chiều:** Dùng `radar.py sweep-family` (mẫu trực tiếp hoặc file) và `glossary-query` (parser thực, trả nguồn/đích, đoạn kề, tách số lần xuất hiện với số dòng, báo rõ khi cắt). Dò toàn dải Reader hiện làm, mở rộng khi có căn cứ cùng lỗi, chỉ sửa trong quyền; phân biệt cùng chữ với cùng nghĩa, giữ tên riêng/nghĩa khác, chỉ báo ngoài phạm vi khi thật sự là lỗi liên quan.
- **Áp sửa & hậu kiểm:**
  - `patch apply-reader` (hunk nhiều dòng, đích chỉ rõ; câu trùng kèm câu trước/sau). Preview và ghi dùng chung kết quả sau ghép (khóa trước ghi, đúng câu/biên, không chồng lấn, chương, thân, byte ngoài phạm vi, đọc lại) và báo tín hiệu có vị trí: cụm bị xóa ở hunk, lặp mới qua mối nối, hai biến thể còn sót, đổi số/đơn vị/phủ định khả nghi, lệch bố cục/ngoặc và `batch_remaining_hits`/`remaining_in_batch` (không tự sửa theo cảnh báo).
  - `patch bulk-replace` chỉ cho biến đổi rõ ràng, đơn nghĩa (tên riêng chắc chắn, lỗi chính tả xác nhận) sau preview và đối chiếu ngoại lệ.
  - **Thứ tự bắt buộc:** Áp sửa → mở lại tệp đọc đoạn sửa, câu kề, ca không được sửa, phạm vi và tác dụng thực → **rồi mới báo số chỗ đã sửa** (trình diff ròng khớp bản cuối cùng lý do thật).
- **QA preview ở W5:** Miễn cho xuất đơn thuần, sửa đúng chữ hẹp hoặc bulk đơn nghĩa (có radar ngữ cảnh, kiểm sau vá và mẫu dương/ngoại lệ). Sửa có lựa chọn nghĩa, phủ định hoặc vai vế chưa được duyệt chính xác cần **QA preview đúng chỗ** (một chữ cũng đảo nghĩa — không miễn theo mốc 15/20 dòng). Sửa cục bộ xong dừng ngay tại câu, không chép nhật ký từng lượt. Khi Reader đổi, xuất lại. Nếu cần JSON đủ, dùng `--full-output` ngay từ đầu.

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

## 4. Fast Hako (`publishers/hako.py`) — Bốn lệnh, một sổ

> **Tách quyền & link Hako:** Nội dung đã duyệt, lưu Drive và Hako là ba phạm vi riêng (một lệnh rõ có thể giao cả ba). Đích và dải đã rõ thì chạy thẳng với `--apply`; chỉ hỏi khi cần xem trước, chưa rõ sửa Hako hay cả Reader, hoặc neo/ID mơ hồ. Luôn nhắc gửi **link trang truyện Hako** (nhận cả `/truyen/...`, `/ai-dich/...`, `/sang-tac/...` và `/action/series/{id}/manage`, tự lấy series ID và suy phân mục từ link chương cùng ID trên trang đó, không thêm GET).

Dùng **4 lệnh** (`publish map`, `publish push`, `publish edit`, `publish admin`) và **1 sổ** `novels/<ID>/publish/hako_ledger.json` (đọc mềm sổ v1/khóa lạ/pending/deleted; ngừng ghi `last_remote_edits`, `admin_runs`, `remote_deltas`). Đã gỡ `manage`, `sync`, `inspect`, `plan-delete`, `undo`, `export-bundle`, `verify-bundle`.

| Lệnh | Cú pháp chuẩn | Hành vi chính |
|---|---|---|
| **`publish map`** | `python -B nwu.py publish map --novel N --series URL [--chapters EXPR] [--apply]` | Đọc tập/chương (giữ host, phân mục công khai vs category quản trị), khớp sổ theo site/series/category/book/ID/số xuất bản/tên NFC/thứ tự. Mặc định xem trước; `--apply` ghi mapping (`--chapters` gắn ánh xạ). Khoanh trùng tên, số đặt lại, ngoại truyện, xung đột ID. |
| **`publish push`** | `python -B nwu.py publish push --novel N --series URL --chapters 150-169 --book ID --file PATH [--apply]` | Nhận Reader/PUBLISH hoặc Hako TXT (`*** `). **Chặn nhãn biên tập xác định cả dải trước POST đầu tiên hoặc tải ảnh.** Gom **1–20 chương chữ thuần**, `<=5.000.000` B theo tập (`--books '{"151":"82"}'` nếu ngoại lệ). Đóng cụm trước HTML, ảnh, note hoặc dòng thân bắt đầu `***`, tạo lẻ tại `/action/chapter/store` rồi gom tiếp. Tự xử lý ảnh theo §4.2. Không tự tạo tập hay sửa văn để ép batch. |
| **`publish edit`** | `python -B nwu.py publish edit --novel N --series URL (--id ID --before TEXT --after TEXT [--replace-all] \| --edits-file JSON) [--apply]` | Đọc editor 1 lần/chương, sửa trên **nền remote hiện thời**, giữ nguyên byte khác; NOOP không POST. **Kiểm nhãn biên tập xác định trên kết quả sau sửa (cho phép sửa sạch nhãn cũ), gồm tiêu đề và nội dung note.** Preview lấy mẫu từ spans đã bảo vệ (đơn/lô/nhiều sửa nối tiếp), hiện ngữ cảnh khác nhau & tiếng lặp, đếm hit ẩn, không lộ HTML/khóa, 0 HTTP thêm. Dùng `--replace-all` hoặc `--edits-file` (`1 GET + 1 POST`/chương). Khóa `<img>` và neo note mặc định (`--allow-image-change` khi đổi ảnh). |
| **`publish admin`** | `python -B nwu.py publish admin doctor` · `python -B nwu.py publish admin delete --novel N --series URL --id ID [--apply]` *(cùng tạo/đổi tên/xóa tập rỗng, di chuyển, sắp thứ tự, note ≤500 ký tự)* | `doctor` chẩn đoán cục bộ (`"imgbb_configured": true/false`, không mạng). Kiểm ID & hoán vị khi sắp thứ tự; giữ `download` không rỗng khi đổi tên tập; note cần `chapter_id` và `note_id` (gỡ neo trước xóa note). Phân biệt xóa chờ điều hành viên với đã xóa thật. |

### 4.1 HTTP, nhịp gửi và lỗi thực tế
- **Số lượt chuẩn & hậu kiểm `push`:** `push` thuận lợi dùng `2(B+C)+2` lượt (`1` GET manage đầu + `1` GET form/`1` POST mỗi cụm hay tạo lẻ + `1` GET manage cuối); `edit` `n` chương biết ID là `2n`. **Hậu kiểm `push`:** đọc `manage` ngay rồi chờ **2/3/5 giây** chỉ khi thiếu tương thích (tối đa 1 lần đọc mục lục mỗi lượt), đối đủ nhóm trên cùng `pending` và `prior_ids` trước kết sổ; xung đột dừng, thiếu giữ `pending` để `publish map` đối chiếu — không phát lại POST.
- **Nhịp gửi & `Retry-After`:** Mặc định `pacing: adaptive` dùng đồng hồ đơn điệu (`monotonic`), tái neo khi hết hạn, `remaining` tăng hoặc `limit` đổi, ưu tiên `reset` thật, bảo toàn `fixed`. **GET 429 thử lại tối đa 1 lần** với `Retry-After` hợp lệ `<=120`s (`>120`s báo mốc nối lại, không cắt xuống 120, không giữ khóa ghi truyện khi chờ).
- **Chống ghi trùng & an toàn:** Đánh dấu nguyên tử trong sổ trước POST; timeout/đứt mạng **không phát lại POST mù** — đối chiếu qua `publish map`/đọc đích rồi nối phần thiếu. Tách rõ: đã gửi, đã xác nhận thao tác, đã ghép ID, đã đối nội dung; chỉ đăng lại sau khi xác minh đã xóa và có yêu cầu rõ. Bắt redirect đăng nhập cùng site (`HAKO_AUTH`) trước kiểm 200; escape văn bản mới 1 lần (giữ entity/thẻ cũ, cho phép `A & B`, `[Hệ thống]`); kiểm đủ dãy note và ảnh trên mọi nhánh sửa.
- **Dán tay 1 chương vào ô Hako:** Chỉ khi được xin, bỏ tựa và xuống dòng 1 lần giữa đoạn văn xuôi (không dòng trống thừa), giữ bố cục có dụng ý và giữ nguyên định dạng xuất hàng loạt.

### 4.2 Ảnh minh họa & ImgBB trong `push` và `edit`

Khi yêu cầu đăng kèm ảnh, `publish push` tự giải quyết URL theo thứ tự (không hỏi lại từng ảnh; chỉ làm ảnh hoặc xem trước không tải lên, không ghi sổ):

1. **Ưu tiên link có sẵn:**
   - (a) URL HTTPS trực tiếp đã dán, trong HTML hoặc tệp giao (gồm `LINK_ANH_IMGBB*.txt`, R2, host khác) — dùng thẳng, không tải lại, không cần khóa.
   - (b) `"image_urls"` trong `novels/<ID>/publish/hako_ledger.json` tra theo **SHA-256** đúng byte ảnh (`{ "<sha256>": { "url": "https://i.ibb.co/...", "file": "assets/...", "uploaded_at": "..." } }`): đổi tên cùng byte dùng lại, cùng tên khác byte tra lại.
   - (c) Tệp ảnh cục bộ trong `novels/<ID>/assets/` chưa có link tải qua `urllib.request` + `base64` (`POST https://api.imgbb.com/1/upload`, tách phiên/cookie Hako; `key` và `image` trong **thân POST**, cấm đưa khóa vào URL, CLI, stdout/stderr, traceback, log, sổ hay bản phát hành). Ghi URL hợp lệ vào sổ ngay dưới khóa.
2. **Khóa ImgBB & hướng dẫn 2 bước:** Tra `IMGBB_API_KEY`, rồi `user_config/hako_config.json["imgbb_api_key"]`; giữ `_FORBIDDEN_SECRET_KEYS` cho đăng nhập Hako. Truyện toàn chữ, link trực tiếp, URL có sẵn, xem trước hay chỉ sửa chữ không hỏi khóa.
   - Khi `IMGBB_KEY_MISSING`:
     > “1. Đăng nhập [ImgBB](https://imgbb.com). 2. Vào [trang API](https://api.imgbb.com), bấm **Get API key**. Bạn có thể dán khóa vào cuộc trò chuyện riêng này để mình lưu giúp và đăng tiếp. Hoặc tự tải ảnh lên ImgBB rồi gửi link trực tiếp.”
   - Ưu tiên ô nhập bí mật nếu host hỗ trợ; không ép sửa JSON tay hay gửi lại khóa đã có. Khi được nhờ lưu, đọc JSON gốc, ghép riêng `imgbb_api_key`, ghi nguyên tử bằng `_common.atomic_write_json` và kiểm đọc kín (lỗi giữ bản cũ); thành công chỉ báo **“Đã lưu khóa ImgBB”**, không in ngược khóa hay cấu hình.
3. **Neo ảnh (gồm chèn đầu/cuối chương) & lỗi tải:**
   - `push --images`: `{"150":[{"source":"assets/page.jpg","after":"Câu kết.","before":"Câu mở"}]}`. `edit` thêm ảnh: `--allow-image-change --image SOURCE --left "Câu kết." --right "Câu mở"` (thay ảnh: `--replace-url URL_CŨ`).
   - **Giữa hai đoạn:** `after`/`--left` khớp cuối đoạn trước và `before`/`--right` khớp đầu đoạn sau. **Đầu chương (trước đoạn đầu):** để rỗng `after` (`""` / `--left=""`) và `before`/`--right` khớp chính xác biên đoạn đầu. **Cuối chương (sau đoạn cuối):** `after`/`--left` khớp chính xác biên đoạn cuối và để rỗng `before` (`""` / `--right=""`). Không để rỗng cả hai; kiểm đủ số ảnh, thứ tự và cặp neo trước khi gửi, mơ hồ chỉ hỏi phần chưa rõ.
   - Khi `IMGBB_UPLOAD_FAILED`, nêu đúng chương và ảnh thiếu, gợi ý gửi link tay — không nhầm lỗi mạng thành thiếu khóa, không đăng thiếu ảnh. `/action/chapter/batch-store` cấm `<img>` (endpoint nội bộ); chương có ảnh tạo lẻ tại `/action/chapter/store`, escape `<img src="...">` một lần.
4. **Ranh giới W5 & dự phòng:** Chỉ publisher chèn `<img>`; `export.py`, `Reader_CURRENT.txt` và `w5-export` (EPUB, TXT, Hako TXT 20 chương) không nhúng ảnh. Dịch/vẽ ảnh dùng [nwu-asset-localization](../../.agents/skills/nwu-asset-localization/SKILL.md) hoặc [nwu-scene-illustrator](../../.agents/skills/nwu-scene-illustrator/SKILL.md). Giữ tải tay ImgBB và đổi ảnh trên web làm dự phòng. Phân biệt người dùng báo đã sửa với chính AI đọc lại từ Hako.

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

Sau vá, trước `w5-export`, chạy một lượt `radar sweep-family` mỗi lô với `--regex` và `--pattern` phù hợp họ thực tế (`--out` mới trong staging để xét đủ hit kể cả đầu câu); kiểm ngoại lệ trong cảnh, ngoài phạm vi chỉ báo. Giữ `exports_dir` theo [CLI_INTERFACE.md](../helpers/CLI_INTERFACE.md). Sửa nhẹ hoặc xuất lại TXT/Hako/EPUB từ v1 dùng ngay dữ liệu đã chốt, không hỏi chuyển truyện hay tạo CAST. Có bài học dùng lại được thì đề nghị lưu W6. Khi giao TXT để dán, so các dòng còn dấu sao, dấu trích dẫn hoặc mã với Reader và giữ ký hiệu có nghĩa.
