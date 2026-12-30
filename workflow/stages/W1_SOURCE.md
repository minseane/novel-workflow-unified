# Quy Trình Giai Đoạn `W1` — Làm Sạch, Kiểm Nguồn & Chốt Dải Chương

Quét cơ học không cần cẩm nang. Khi phân xử lời tác giả, ruby, chữ lỗi hoặc loại đoạn, đọc mục nghề liên quan và ngoại lệ nguồn trong Canon. Đối chiếu cảnh bị báo `internal_chapter_duplication` với nguồn. Không tự cắt đoạn hay chặn W1.

Nếu chỉ dọn file lẻ, làm theo mục dọn file bên dưới rồi dừng. Không cần NEW.

Trong dự án, `W1` nhận nguồn thô của bộ truyện đã khởi tạo, làm sạch trung thực thành `SOURCE_CLEAN.txt` đúng dải, cập nhật `CHAPTER_MAP.csv` và chốt dải trước khi sang [W2_TERMINOLOGY.md](W2_TERMINOLOGY.md). Nếu chưa có `NOVEL_PROFILE.json` hợp lệ, chuyển sang [NEW.md](NEW.md) trước.

- **Chính sách QA & chốt:** `W1` sạch không gọi QA (auditor cho nguồn khó không thay quyền chốt). **Nguồn sạch, khớp dải, không xóa và người dùng đã giao cả `W1+W2` thì báo kết quả gọn rồi đi tiếp thẳng sang `W2`; chỉ giao `W1` thì dừng đúng đó.**
- **Vai trò hỗ trợ tùy chọn:** [w1-source-auditor.md](../subagents/w1-source-auditor.md).
- **Lệnh chính:** `python -B nwu.py batch check-source --novel demo --batch C1_2 --source novels/demo/SOURCE/ORIGINAL/book.txt --build-map`
- **Tiếp nối Master v1→v2:** Trước khi nối `W1` trên Master v1, xem [UPGRADE.md](../../UPGRADE.md) (chỉ hỏi một lần nếu truyện chưa có lựa chọn); Master v2 thiếu `CAST_RELATIONS.json` phải dừng ghi.

---

## 1. Mục Tiêu, Cây Thư Mục Nguồn & Điều Cấm

**Mục tiêu:** Tạo `SOURCE_CLEAN.txt` chuẩn UTF-8 không mất chữ (`0 \ufffd`), đúng dải và đúng profile; xác minh tiêu đề, biên chương và chỗ thiếu/lệch; ghi chú rõ nghi vấn thực chất sang `W2`/`W4`.

**Cây thư mục nguồn bất biến & đa ấn bản:**
- `novels/<novel_id>/SOURCE/ORIGINAL/` — bản nguồn gốc ban đầu, chỉ đọc.
- `novels/<novel_id>/SOURCE/WITNESSES/` — các bản nguồn phụ để đối chiếu khi cần, chỉ đọc, không tự xóa.
- `novels/<novel_id>/SOURCE/CORRECTED/` — bản đã vá hoặc làm sạch có ghi chép rõ căn cứ (chỉ dùng khi người dùng đồng ý vá chương thiếu từ nguồn phụ đúng ấn bản hoặc xác nhận `clean-source`).
- `novels/<novel_id>/batches/<batch_id>/SOURCE_CLEAN.txt` — bản sạch đúng dải của lô, bất biến sau khi gắn `RAW0.txt`.
- Mỗi dòng trong `CHAPTER_MAP.csv` gắn `(edition_id, canonical_chapter)`; truyện đa ấn bản tách tên lô theo ấn bản để tránh đè chéo.

**Điều cấm tuyệt đối:**
- **Không** sửa `SOURCE/ORIGINAL/`, `SOURCE/WITNESSES/` hoặc nguồn của lô đã gắn `RAW0.txt`.
- **Không** sửa chính văn, cắt gọt lời thoại hay đổi chữ thân truyện để chiều theo regex tiêu đề.
- **Không** xóa tiêu đề/dòng nghi vấn theo tần suất xuất hiện; không dùng tỷ lệ chữ để tự kết luận `TITLE_ONLY`/`BODY_MISSING`.
- **Không** tự xóa nguồn phụ, không dịch song song hai bản nguồn dự phòng và không áp chéo regex của truyện khác.

---

## 2. Mở Lô, Giải Mã & Làm Sạch Theo Profile

1. **Tái dùng kết quả dò nguồn còn đúng của `NEW`:** Không lặp khảo sát đã xác minh nếu file nguồn và cấu hình không đổi. Dùng `probe-source` (mặc định tóm tắt; thêm `--full` để xem đủ danh sách và mọi mẫu ranh quyển) khi nguồn lớn.
2. **Mở lô & cắt dải khi cần:**
   ```text
   python -B nwu.py batch start --novel <novel_id> --range <dải_chương>
   ```
   Dải và ấn bản lưu trong `BATCH_STATE.json`; nếu thư mục lô đã tồn tại, chạy `batch resume` trước khi tiếp tục. Đối chiếu dải chương đã giao với nguồn thật và mốc hai đầu kể cả khi nối lô.
   - Nguồn tổng lớn: tách đúng dải bằng `split-source` trước khi kiểm (ví dụ nhận cả quyển nhưng chỉ dịch chương 110–263 -> tách dải bằng `split-source`, xem trước bằng `check-source`, rồi chạy `--build-map` trên phần đó).
   - Dải không liền (ví dụ chỉ lấy chương 1 và 3): `batch start --novel ID --range 1-3` -> `batch check-source --novel ID --batch BID --source FILE --build-map --exclude-chapters 2 --reason "Outside requested scope"`.
   - Dọn file lẻ bằng `batch clean-source --source FILE --dry-run`, thêm `--heading-regex` nếu cần. File lẻ giữ lời dẫn, ghi tệp mới cạnh nguồn hoặc nơi được giao ngoài Core và `novels/`. Trong dự án kiểm riêng lời dẫn trước khi chia chương, thêm `--novel ID`, dùng luật của dự án và chỉ xuất vào `SOURCE/CORRECTED/`.
   - So `removed_preview` với nguồn. Giữ thoại, hậu ký có nội dung và chương gộp. Nếu `removed_preview_truncated`, rà theo mẫu trên cả nguồn và kiểm `watermarks_to_check` khi có. Hỏi đúng chỗ còn nghi, trùng hoặc có `removals_to_check`. Nếu chỉ có rác đã giao, thay `--dry-run` bằng `--apply --plan-sha SHA --out FILE_MỚI` rồi kiểm lại. Đổi đầu vào thì xem trước lại. Sạch sẵn thì khỏi sao thêm.
   - Khi nhập lại, chạy `check-source` trên bản làm việc. Nếu `zh_hygiene_noise_line_count` bằng 0 và không có luật riêng bắt thêm, bỏ lượt dọn. Vẫn kiểm mã hóa, lời dẫn, tiêu đề, thiếu/trùng và thứ tự.
3. **Giải mã không mất chữ (`GB18030 -> UTF-8`) & giữ dòng thô:**
   - Chạy một lệnh `python -B nwu.py batch check-source --novel N --batch B --source FILE --build-map` khi đủ điều kiện.
   - Ưu tiên `GB18030` thay `GBK`/`GB2312`; kiểm `0 \ufffd`, không bỏ qua hay thay mù ký tự lỗi (mở đúng byte lỗi thử `utf-8-sig`, `gb18030`, `big5hkscs` hoặc đối chiếu nguồn phụ).
   - Giữ dòng thô trước chuẩn hóa để kiểm rõ mọi chỗ đổi (rác web, tiêu đề kiểu 69shuba, ruby, thụt dòng, ngoặc toàn độ rộng theo `NOVEL_PROFILE.json`), giữ đúng `CRLF`/`LF`, `trailing_eol`, `zero_blank_lines`, `compact`, `preserve` và **bảo toàn dòng trắng có dụng ý** khi làm sạch và ghép.
   - Nếu văn xuôi Hako mỗi dòng là một đoạn thụt hai khoảng rộng, chuẩn hóa trên bản làm việc nhưng giữ thơ, thư, bố cục đặc biệt và giữ nguyên `ORIGINAL`.
   - **Rà lỗi nguồn dù giải mã sạch:** Kiểm watermark nghi vấn `“[零一二三四五六七八九十百千万]{2,5}”`, dấu hỏi ASCII xen chữ Hán `(?<=[一-鿿])\?(?=[一-鿿])`, số hoặc gạch xen từ (`景553元`, `游-戏`), nghi rơi đơn vị/ký hiệu (`4 16秒`, mất `@`), dấu `?` trong biểu cảm, tên gãy dòng hoặc rác cuối chương. Main kiểm lại dấu lỗi nguồn đã ghi trong `DOMAIN_ERRORS_AND_LORE.md` theo cảnh và ngoại lệ trước khi chốt (kể cả khi tự soát) để tránh xóa nhầm số liệu thật. Giữ nguyên bản gốc, câu hỏi, mã, số phiên bản, meme (`648`, `233`), biểu cảm, dấu che từ và chơi chữ có chủ ý.

---

## 3. Đọc Hai Phía, Bảo Vệ Tiêu Đề Giả & Phân Loại Chương

### Đọc hai phía & `false_heading_guards[]`
Kiểm tập chương (cả dải không liền), ID, thân, tiêu đề giả/trùng, thứ tự, đường dẫn gốc lặp (tương đương `_common.py`, giữ đường dẫn tương đối hợp lệ), và `POSTED_CLEAN_GUARD` theo đúng edition (chỉ loại chương đã đăng khỏi phạm vi khi người dùng yêu cầu). Hiển thị khoảng **5 dòng cuối trước ranh quyển nghi vấn** và phần nối kế để Main đọc mẫu phân biệt lời tác giả với chính văn theo chính sách truyện — không giả định regex tự quyết và không tự xén.

| Yêu cầu | Tiêu chuẩn đạt | Cách làm sai (cấm) |
|---|---|---|
| Đọc ngữ cảnh hai phía | Mở các dòng trước và sau chỗ khớp (đầu, cuối, khoảng trống số, vị trí nghi vấn) để phân biệt tiêu đề thật, vết web lặp hay chính văn. | Chỉ nhìn số lượng khớp regex hoặc xóa theo tần suất. |
| Phân biệt vết web với chính văn | Vết web lặp ngay sau tiêu đề -> bỏ bản rác; cùng chuỗi trong lời thuật/thoại/tên chương -> giữ 100% chữ gốc. | Gọt bỏ hoặc viết lại câu tiếng Trung để hết khớp regex. |
| Cô lập cấu hình & thứ tự guard | Chặn bằng `NOVEL_PROFILE.json -> false_heading_guards[]` (ghi bẫy vào `DOMAIN_ERRORS_AND_LORE.md`), kiểm không bị strip khoảng trắng/dấu câu trước khi guard đối chiếu. | Sửa cứng ngoại lệ một bộ truyện vào helper dùng chung. |
| Kiểm lại sau khi thêm guard | Chạy lại `check-source --build-map`, xác minh đúng số chương và không mất ký tự thân truyện. | Tin rằng tổng số chương khớp nghĩa là không mất chữ. |

- **Ví dụ thực chiến:** Một file có 122 vị trí khớp regex nhưng chỉ có 120 tiêu đề thật, còn lại là vết lặp hoặc đoạn tác giả cố ý ngắt dòng giữa chương; chỉ đọc hai phía mới tách đúng bản rác mà không làm mất đoạn ngắt có chủ ý. Tiêu đề có thể bắt đầu ngay sau `章`, nhưng câu tường thuật nhắc số chương (như `"第3章 秘录"`) không phải tiêu đề.
- **Lệch tiêu đề nhưng thân đủ:** Khi tựa thiếu, dính tiền tố, sai hoặc trùng số, tách số in khỏi khóa chương; đối chiếu đúng truyện, tác giả, ấn bản và chương kề (mục lục chỉ xác nhận tựa). Giữ bản gốc, xử lý khóa trùng trên bản làm việc khi đủ căn cứ rồi dựng lại bản đồ — không sửa ép CSV hay đánh lại số cho đều.

### Ma trận phân loại `TITLE_ONLY` & `BODY_MISSING`
Chỉ dùng `--title-only` khi xác minh chương thật sự chỉ có tiêu đề; không dùng tỷ lệ chữ để kết luận.

| Dấu hiệu quan sát | Phân loại | Hướng xử lý |
|---|---|---|
| Chương phân quyển, lời xin nghỉ tác giả hoặc ngắt mục cố ý (xác nhận qua mạch truyện, nguồn phụ hoặc người dùng). | `TITLE_ONLY` | Ghi phân loại và lý do vào `CHAPTER_MAP.csv`; báo tại điểm chốt `W1`. |
| Có tiêu đề nhưng thân trống, đứt cụt giữa câu hoặc bị thay bằng trang chặn VIP/chống sao chép/nhiễu. | `BODY_MISSING` | **Chặn sang `W2`** tới khi vá thân từ nguồn phụ đúng ấn bản (lưu `SOURCE/CORRECTED/`) hoặc người dùng xác nhận loại/giữ. |
| Chương ngắn bất thường chưa rõ cố ý hay cắt cụt. | Chưa phân loại | Mở đọc chương, hai chương kề và nguồn phụ (nếu có); vẫn chưa chắc thì giữ nguyên và hỏi tại điểm chốt `W1`. |

---

## 4. Nguồn Phụ, Kiểm Sản Phẩm & Điểm Chốt `W1`

1. **Đối chiếu nguồn phụ (`SOURCE/WITNESSES/`) có chọn lọc:**
   - Chỉ mở khi thiếu thân, nghi lỗi OCR, lệch số chương hoặc dị bản có hệ quả. Khớp ít nhất hai dấu mốc độc lập trong cảnh (nhân vật, hành động, lời thoại), không dựa vào số dòng hay thứ tự tệp cào. Hai bản cùng lỗi chưa chứng minh tác giả viết sai; tránh chép cả câu từ trang chèn nhiễu chống sao chép.
   - Khi thực sự dùng bản phụ để bù hoặc phân xử, lưu bản được phép một lần dưới tên mới trong `SOURCE/WITNESSES/` (dùng lại nếu đã có), ghi nguồn, ấn bản, chương và đoạn lấy vào ghi chú đang dùng; không sửa bản đã lưu.
   - **Nguồn mới tốt hơn đến muộn:** Lưu nguyên bản vào `SOURCE/WITNESSES/`, đối chiếu biên đầu/giữa/cuối; không chạm `SOURCE_CLEAN.txt` của lô đã khóa `RAW0.txt` hay đổi dấu vết `POSTED` khi chưa có quyết định; trình rõ lựa chọn (ấn bản mới cho lô sau, vá `BODY_MISSING` hay giữ nguyên).
2. **Kiểm sản phẩm, ghi chú & chia việc:**
   - Chuyển nghi vấn còn tác dụng sang `W2`/`W4` kèm chương, câu neo, cách hiểu còn mở và ảnh hưởng tới dịch. Khi nhờ người dùng tra hộ, nêu số/tên chương, vị trí khoảng bao nhiêu %, trích chỗ nghi kèm câu trước/sau và nghĩa Việt ngắn — chỉ xin đúng phần cần đối chiếu.
   - Sau ghi, đối chiếu `SOURCE_CLEAN.txt` với `CHAPTER_MAP.csv` (kể cả chương đã loại và phần đã đăng): kiểm đúng tập chương thực (gồm tiêu đề và đoạn cuối), thứ tự, lời thoại, chính văn, dấu ngắt cảnh (`***`), dòng trắng có dụng ý và lời tác giả.
   - Chia nhịp `W2`/`W3` theo dung lượng thực, độ dài từng chương (ngắn/dài xen kẽ) và chỗ khó. Khi nguồn nhiều nhiễu hoặc cần đối chiếu nhiều mốc biên, giao lát cắt kèm tiêu đề liền kề cho [w1-source-auditor.md](../subagents/w1-source-auditor.md); Main tổng hợp và giữ quyền ghi chính thức duy nhất.
3. **Điểm chốt `W1` & bàn giao sang `W2`:**
   - Trình rõ trong chat: nguồn/ấn bản đã kiểm; phần đã sửa/loại/giữ kèm ví dụ trước/sau; số chương, độ dài điển hình, chương dài bất thường, `TITLE_ONLY`/`BODY_MISSING`, đề xuất xử lý và dự kiến chia phần tiếp theo bằng lời thường.
   - **Nguồn sạch, khớp dải, không xóa và đã giao `W1+W2`:** báo kết quả gọn và đi tiếp thẳng sang [W2_TERMINOLOGY.md](W2_TERMINOLOGY.md). **Chỉ giao `W1`:** dừng đúng tại đó và hỏi có chuyển sang rà tên và xưng hô không.
   - **Có phần loại bỏ chưa chốt, `BODY_MISSING`, sai biên, trùng hoặc xung đột ấn bản:** dừng chờ người dùng chốt đúng các điểm đó (gom gọn vào điểm chốt `W1` này, không tách điểm chốt thứ hai).
   - Bàn giao `batch_id`, đường dẫn `SOURCE_CLEAN.txt`, phạm vi `CHAPTER_MAP.csv` và ghi chú nguồn sang [W2_TERMINOLOGY.md](W2_TERMINOLOGY.md).

### Danh mục tự kiểm nhanh trước chốt `W1`
- [ ] `python -B nwu.py batch start --novel N --range 1-5` mở đúng dải, không đụng lô khác.
- [ ] `check-source --build-map` sạch lỗi giải mã (`0 \ufffd`), giữ đủ lời thoại, chính văn, dấu ngắt cảnh, dòng trắng có dụng ý và lời tác giả.
- [ ] Mọi chỗ cắt đáng ngờ đã đọc hai phía; mọi `false_heading_guards[]` không làm mất byte thân truyện.
- [ ] Đã kiểm chương ngắn hoặc trống theo ngữ cảnh và nguồn đối chiếu. Giữ chương ngắn đủ nội dung như chương thường. Chỉ dùng `TITLE_ONLY` hoặc `BODY_MISSING` khi có căn cứ ở bảng trên.
