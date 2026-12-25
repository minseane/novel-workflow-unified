# W5 · Sửa qua nhiều lượt, xuất đúng bản và thao tác Hako

Independent QA · `workflow/subagents/independent-qa-reviewer.md` + `workflow/subagents/qa/w5-w6.md`. Trước khi ghi tri thức dùng lại, giao diff cho QA theo W6. Khi đã chốt W4, giao Reader và tệp yêu cầu. Lấy bản đọc không tự đóng lô. Nếu không còn góp ý hoặc xuất thêm, có thể bỏ W5. Luôn rà W6 trước đóng.

Sau sửa Reader, xuất lại phần bị ảnh hưởng từ bản hiện hành và kiểm dải, nội dung trước khi giao hoặc đăng. Giữ bản cũ riêng, không tự chuyển, xóa hay đồng bộ Hako.

Dò toàn dải Reader hiện làm, mở rộng khi có căn cứ cùng lỗi, chỉ sửa trong quyền. Đọc lại bản mới nhất sau ghi. Chỉ thêm --use-publish-index vào w5-export khi đã xác nhận số hiển thị theo edition, từng chương tương ứng, không gộp/tách. Reader gốc vẫn dùng số nguồn.


Main sửa trực tiếp. Lấy Reader_CURRENT của từng project chương đúng ấn bản trong phạm vi. Tìm câu duy nhất, nếu trùng thêm câu trước hoặc sau. So lại câu kề và ca không được sửa. Đổi văn bản không tự đổi canon. Quyết định bền ghi đúng phạm vi. Lần đọc, sửa và xuất tiếp dùng ngay bản mới. Giữ lịch sử và bản xuất cũ. Không tạo bản sao mỗi lượt, không tự đăng. Chỉ xuất thì dùng w5-export ngay, mở thành phẩm kiểm thứ tự và chính văn.

`python -B nwu.py patch apply-reader --novel demo --chapter 1 --before "Anh gật đầu." --after "Anh lắc đầu."`


> **Phạm vi:** Tiếp nhận phản hồi đọc/sửa theo từng lượt, xuất đúng chương và định dạng người dùng chọn, và thực hiện thao tác đăng/sửa/xóa trên Hako khi được giao quyền rõ ràng.
> **Phương pháp sửa nền:** Dùng chung quy trình đọc và sửa ở [W4_READER_QA.md](W4_READER_QA.md) (§2), nhưng giữ đúng phạm vi yêu cầu của W5 — không tự ý rà lại toàn lô hay gọi Independent QA phương án A như W4.

---

## 1. Hiểu đúng yêu cầu và giữ mạch qua nhiều lượt

1. **Phân biệt bốn loại yêu cầu trước khi chạm vào tệp:**
   - **Đổi câu này:** Sửa cục bộ đúng câu/cảnh được chỉ.
   - **Sửa cả họ trong lô:** Dò họ lỗi và mở từng cảnh trong phạm vi được phép.
   - **Đổi cách dịch từ đây:** Cập nhật quy ước lâu dài của truyện và rà tên ghép/chỗ chịu ảnh hưởng.
   - **Chỉ định dạng / xuất bản đăng:** Giữ nguyên Reader đã duyệt; nếu kênh đăng cần ngoặc kép hay ngắt cảnh khác, xử lý ở bước render.
2. **Giữ mạch hiểu người đọc qua nhiều lượt:**
   - Mỗi lượt luôn đọc từ **nội dung mới nhất trên đĩa**, không dùng lại bản đã nạp từ lượt đầu.
   - Khi đổi phiên, kế thừa các quyết định còn hiệu lực và phần việc đang làm dở.
   - Không bắt người đọc nhớ số chương: từ câu nhớ gần đúng, tự tìm đoạn đích và chương thật, sau đó đối chiếu nguyên tác, giọng điệu, người nghe, từ điển và ngoại lệ khi liên quan đến nghĩa.
   - Nếu nhiều chỗ tương tự có thể dẫn tới hai cách sửa khác nhau, hỏi làm rõ ngắn gọn. Nếu ý sửa của người dùng trái với canon đã chốt, giải thích ngắn điểm trái, đề nghị phương án hợp lý rồi tôn trọng lựa chọn có đủ thông tin của người dùng.
3. **Nghi ngờ bản gốc:** Không tự ý phỏng đoán hay sửa nguồn gốc; luôn mở nguồn đối chiếu để phân biệt lỗi dịch, khác biệt gu, đổi canon và lỗi thật của nguyên tác.

---

## 2. Sửa tại chỗ chính xác (nghề Trung–Việt và thao tác công cụ)

### 2.1 Bẫy dịch Trung–Việt thường gặp khi sửa W5
- **Xác định lại người nói, người nghe và chủ thể ở từng mệnh đề:** Trong `“他叫她慢一点”`, người bảo và người được bảo chậm lại là hai người khác nhau — không thể lấy danh xưng kính trọng của người trước thay tự động cho cả hai đại từ.
- **Tránh lặp danh xưng khi sửa tên:** Với yêu cầu kiểu *"sửa tên thầy Lâm"*, phải kiểm tra chữ *"thầy"* đang chỉ quan hệ, thuộc danh xưng đi kèm tên, hay nằm trong đoạn trích dẫn tên; đọc thành tiếng cả câu sau sửa để chắc không bị lặp danh xưng.
- **Phân biệt cùng gốc nhưng khác nhịp và chủ ý:** *"Thế này mẹ kiếp"* và *"cái này mẹ kiếp"* có thể bắt nguồn từ cùng một câu Trung nhưng khác nhịp nói và sắc thái nhân vật — **không** thay hàng loạt theo cụm.
- **Rà cụm tên ghép khi đổi cách gọi lâu dài:** Khi người dùng chốt đổi một tên/thuật ngữ lâu dài (ví dụ họ **Madara**), phải rà luôn các tên ghép và chiếu lại phần còn dùng, cập nhật thẳng tri thức project trong quyền — không sửa `MASTER_GLOSSARY.json` và `BATCH_GLOSSARY.json` như hai sự thật độc lập, và không chờ đến W6 mới sửa để tiếp tục đẻ lỗi.

### 2.2 Dùng công cụ đúng thứ tự (xác minh rồi mới báo)

Nếu người dùng yêu cầu soát toàn bộ theo quy ước, lấy những mục thực sự xuất hiện trong nguồn thuộc dải đó và các quy ước văn phong liên quan làm phạm vi dò. So cả biến thể hai chiều với từng Reader mới nhất. Ví dụ người dùng nêu là điểm bắt đầu. Làm theo §2 W4 trên từng họ đã phát hiện. Tách họ mới ngoài quyền sửa để báo, nêu phần chưa đối chiếu được khi thiếu nguồn.
- **Dò họ lỗi hai chiều:** Dùng `radar.py sweep-family` (nhận mẫu trực tiếp hoặc đọc từ file, trả gọn ra màn hình và lưu khi cần) cùng `glossary-query` (dùng chung parser thực của chương, trả vị trí kèm nguồn/đích, đoạn kề, phân biệt số lần xuất hiện với số dòng, báo rõ nếu còn kết quả bị cắt và cách xem tiếp — không bỏ qua phần phía sau).
  - Phân biệt cùng chữ với cùng nghĩa. Giữ nguyên tên riêng và nghĩa khác nếu yêu cầu chỉ nhắm một nghĩa. Chỉ báo thêm khi thật sự có lỗi liên quan ngoài phạm vi, không bắt chốt lại những chỗ rõ ràng cần giữ.
- **Áp sửa chính xác:**
  - Dùng `guarded_patch.py apply-reader` (hỗ trợ hunk nhiều dòng và đích do người dùng chỉ rõ). Luôn nhớ các lần sửa trước đó trên chính dòng ấy, khớp đúng `before` hiện hành, giữ `NEGATIVE_KEEP.jsonl`, pending và sửa hợp lệ đã có.
  - Chỉ dùng `guarded_patch.py bulk-replace` cho biến đổi rõ ràng, không mơ hồ (tên riêng chắc chắn, lỗi chính tả xác nhận) sau khi xem trước và đối chiếu ngoại lệ.
  - **Thứ tự bắt buộc:** Áp sửa → mở lại tệp đọc đoạn đã sửa, câu kề, phạm vi và tác dụng thực → **rồi mới báo số chỗ đã sửa**.
- Sửa văn cục bộ hoàn tất có thể kết thúc ngay tại câu. Không cần chép nhật ký từng lượt chỉ để chứng minh đã lắng nghe.

---

## 3. Xuất đúng bản được chọn (`w5-export --chapters`)

```text
python -B nwu.py export w5-export --novel N --chapters 590-610 --reader-only --out-dir novels/N/exports/reader_590_610
```
- **Chọn chương linh hoạt ở cấp truyện hoặc một batch:** `w5-export --chapters` nhận dải hoặc danh sách chương ở cấp truyện (đồng thời giữ đường xuất một batch cũ). Ví dụ yêu cầu **C590–610** sẽ lấy phần cuối đợt C361–600 ghép cùng phần đầu đợt C601–700 ngay trong một lần render.

Khi người dùng yêu cầu xuất Google Docs, làm theo [Saved Skill](../../docs/GEMINI_TASK_USER_SKILL.md) với đúng bản Reader, chương và chú thích đã chọn. Gửi link đã kiểm. Bỏ qua liên kết và `.gdoc` khi gom tệp xuất.

- **Kiểm tra trước khi xuất:** Đối chiếu đúng edition, chương thiếu, chương trùng, chương đang pending và bản khác nội dung. Không tự ý gửi cả bộ; chỉ sinh đúng đích người dùng yêu cầu (không tạo bản đăng khi chỉ lấy Reader, không ghi đè ZIP cũ).
- **Định dạng & tính năng:** Hỗ trợ TXT, Markdown, EPUB, custom, chương cắt, ZIP và note theo khả năng từng định dạng. Với yêu cầu chỉ xuất (export-only), **không** ép chạy lại W4/W6 và **không** tự chỉnh văn.
- **Lời tác giả, inline note và cảnh báo tục/nhạy cảm:**
  - Reader luôn giữ nguyên nội dung. Khi xuất đăng, **mặc định giữ lời tác giả**, chỉ lược bỏ khi truyện hoặc kênh có lựa chọn riêng đã chốt.
  - **Không** cắt mù từ dấu vạch ngang đầu tiên đến hết chương: phải nhận diện đúng khối lời tác giả thật, giữ nguyên ngắt cảnh và phần chính văn đứng sau nó; dấu vạch mơ hồ thì giữ lại và báo người dùng.
  - Phân biệt lời tác giả với inline note `[[note: ...]]` của người dịch, giữ đúng kiểu hiển thị từng đích.
  - Kiểm tra cảnh báo tục/nhạy cảm trong ngữ cảnh, tôn trọng cường độ/cách che đã chọn của truyện, nêu rủi ro nếu còn — không tự ý kiểm duyệt khi chỉ được giao xuất tệp.
- **Kiểm sau xuất.** Dùng kết quả verification của từng tệp và ZIP. Mở đúng phần có cảnh báo và xem mẫu khi xuất lần đầu hoặc đổi định dạng để soát tiêu đề, chỗ cắt, lời tác giả, chú thích, mục lục và chiều chữ. Chỉ gửi liên kết đã kiểm, nêu dải chương, phần thiếu và phần chưa đăng.

---

## 4. Thao tác Hako (`publishers/hako.py`)

Với bản đã đăng, nói ngay bản nào sẽ được sửa, khác biệt có chủ ý giữa hai bản và lý do có lúc phải chờ. Dùng một luồng theo từng tập. Kiểm nội dung trước khi gửi, rồi đối chiếu câu đã đọc lại trên Hako với câu đã duyệt, kể cả tiêu đề, ảnh và chú thích. Báo riêng số chương đã đối soát, các nhóm đã kiểm nghĩa, ca còn treo và phần local khác bản đăng.

Khi cần dịch chữ trên ảnh, mở [kỹ năng ảnh](../../.agents/skills/nwu-asset-localization/SKILL.md). Nếu thiếu link trực tiếp, gợi ý [ImgBB](https://imgbb.com) hoặc nơi lưu ảnh tương đương.
Trước khi tạo chương có ảnh, mở tệp link được giao hoặc dùng đủ link đã dán, đối chiếu số ảnh, thứ tự, URL HTTPS và từng câu neo. Chỉ hỏi phần thiếu hay mâu thuẫn.
Giữ bố cục khi sửa chữ. Nếu cần đổi ảnh ở bài đã đăng, hướng dẫn chỉnh trên web. Phân biệt người dùng báo đã sửa với chính mình đã đọc lại từ Hako và xác nhận vị trí.

Chỉ khi người dùng xin bản dán tay một chương vào ô nội dung trên Hako, bỏ tựa và xuống dòng một lần giữa các đoạn văn xuôi, không chèn dòng trống thừa. Giữ bố cục có dụng ý và giữ nguyên định dạng xuất hàng loạt.


Ưu tiên ngang nhau cho **xóa chương**, **đăng một/nhiều chương** và **sửa lỗi đã đăng**; tiếp đến là **di chuyển** và **gắn note đúng vị trí**. Luôn tách bạch khâu chuẩn bị/xem trước (`sync --packet`, `manage` preview) với khâu ghi thật (`--apply` chỉ chạy khi người dùng đồng ý rõ đúng đích và phạm vi).

| Yêu cầu | Cách thực hiện trên `publishers/hako.py` |
|---|---|
| **Đăng** | Lấy đúng bản người dùng giao, đúng truyện, tập, thứ tự và chương. Dùng `inspect`, `export-bundle` khi cần, `manage create` / `batch` theo quyền. Phân biệt gói local, yêu cầu đã gửi và chương đã xuất hiện thật trên trang. Đối chiếu ID và kết quả từng phần; không đăng lại chỉ vì thiếu hồi đáp. |
| **Sửa lỗi đã đăng** | Sửa Reader trước trong phạm vi. Chỉ khi được giao sửa remote mới lấy nội dung editor thật trên Hako và tìm đúng lỗi. Nếu remote đã đúng thì báo không cần sửa. Nếu khác, chỉ thay đoạn sai trên **nền remote hiện thời**, giữ nguyên note, định dạng và phần còn lại. Kể cả khi API đòi gửi cả body, dựng từ bản remote, so phần ngoài đoạn sửa bằng tool và đọc lại **đoạn vừa sửa** — không dùng toàn Reader ghi đè và không bắt AI QA lại cả chương. |
| **Xóa** | Phải rõ quyền và đúng truyện, tập, ID chương. Dùng preview / kế hoạch xóa để khớp đích trước khi chạy `manage delete` thật. Nếu lệch thứ tự hoặc tên chương, dừng phần mâu thuẫn. Xác minh đúng chương đã biến mất, giữ nguyên Reader và các chương khác. |
| **Di chuyển, ghi chú** | Dùng `move` hoặc thao tác note sẵn có. Gắn đúng câu được chỉ; hỏi lại nếu có nhiều vị trí giống nhau. Kiểm tra lại vị trí và nội dung sau thao tác. |

### Sửa trên Hako, hoàn tác đúng phần AI sửa và dọn dữ liệu tạm
- Áp dụng cho cả `sync --packet` và `manage edit` khi sửa nội dung: có thể dùng toàn văn editor tạm thời để thực hiện và xác minh, nhưng chỉ giữ **delta trước/sau của chính bản remote** ở lần sửa gần nhất kèm đúng đích và ngữ cảnh nhận diện từng đoạn đã sửa (không dùng delta của Reader thay thế).
- **Khi được giao hoàn tác:** Đọc bản đăng hiện tại trên remote, chỉ đảo những phần còn xác định chắc chắn, giữ nguyên note và các chỉnh sửa khác. Câu đã bị đổi tiếp hoặc trùng lặp không phân biệt được thì hỏi người dùng bằng đoạn trích thật. Lượt NOOP không được ghi đè delta hữu ích trước đó.
- **Xử lý lỗi mạng / 429 / trạng thái mơ hồ:** Tôn trọng thời gian chờ hợp lệ khi gặp `429`. Không gửi lại mù thao tác đăng, sửa hay xóa. Khi chưa rõ kết quả, giữ đúng dữ liệu cần cho `reconcile`, đối chiếu remote trước khi thử lại và xử lý từng phần đã rõ.
- **Dọn sạch sau xác minh:** Xác minh xong thì dọn toàn văn tạm, kể cả trong gói gửi và các bản trùng ở `remote_before`, `remote_backups` hay lượt quản trị đã hoàn tất. Không xây kho lịch sử hay nhận cứu chương đã xóa mất. Giữ ánh xạ đích, phiên đăng nhập cục bộ, quyền truyền dữ liệu thật và phần còn treo.
- **Ràng buộc môi trường:** Nếu host hiện tại thiếu công cụ, phiên đăng nhập hoặc bị chặn, chuyển sang PC / Remote Control được phép hoặc chuẩn bị bản sẵn đăng thủ công cho Mobile-only. **Không** truyền cookie, **không** lách giới hạn và **không** báo đã đăng khi mới tạo tệp local.

Khi có bài học dùng lại được, đề nghị lưu cho lô sau. Trước khi gửi liên kết hiện hành, kiểm lại ID Drive.

Sau vá, trước w5-export, chạy một lượt radar --json sweep-family mỗi lô với --regex và --pattern "(?i)\bông\b" --pattern "(?i)\bcô ta\b" (thay bằng họ thực tế). Dùng --out mới trong staging để xét hết hit kể cả đầu câu. Kiểm ngoại lệ trong cảnh, ngoài phạm vi chỉ báo. Giữ exports_dir theo CLI_INTERFACE.md.

`publish inspect --series S --category C` chỉ liệt kê tập. Chỉ rõ `--book` để đọc chương. Với một truyện, host và tập đã có, lặp `--packet A --packet B` theo thứ tự trong `publish manage` (create/batch hoặc riêng edit) hay `publish sync` (update). Xem trước cả chuỗi, chỉ `--apply` sau khi duyệt đúng nội dung. Nếu dở, kiểm sổ, reconcile từng gói nghi vấn, xem trước lại phần còn lại. Không gửi lại mù. Batch từ chối HTML kể cả ảnh, ghi chú và dòng bắt đầu bằng `***` sau bỏ trắng trái. Chương mới có cấu trúc dùng create HTML, chỉ escape phần chữ với `quote=False` và kiểm đọc lại neo. Chương đã đăng sửa tại chỗ.

Lấy đường dẫn đã kiểm từ kết quả xuất, đối chiếu link và ZIP. Xuất xong chưa có quyền đăng.

Đối chiếu đúng chương và Reader với mục xuất hoặc đăng trong CLI_INTERFACE.md trước khi thao tác.

Chỉ xuất và sửa cơ học hẹp đúng chữ miễn QA văn bản. Đổi nghĩa, xưng hô có hệ quả hoặc sửa theo họ cần QA preview trước áp, so mẫu sửa và mẫu giữ, kiểm diff thực.

W5 sửa nhẹ hoặc xuất lại TXT/Hako/EPUB từ v1 dùng đúng dữ liệu đã chốt, không hỏi chuyển truyện hay tạo CAST. Khi sửa một tên có nhiều nghĩa, tra [W2](W2_TERMINOLOGY.md) rồi trở lại câu đang sửa. Với thay đổi nghĩa diện rộng, giao QA độc lập đúng phạm vi.

### Tra nhanh theo yêu cầu W5

| Yêu cầu của người dùng | Phạm vi đọc bắt buộc | Dò họ lỗi? | Hành động sửa & xuất |
|---|---|---|---|
| **Chỉ xuất bản** (`export-only`) | Kiểm bản Reader hiện hành, edition, pending và phạm vi chương. | Không | Chạy thẳng `w5-export --chapters` đúng định dạng yêu cầu; không sửa văn. |
| **Đổi câu này** | Mở đủ chương được báo + nguồn + cảnh kề (từ bản mới nhất). | Chỉ khi thấy dấu hiệu lặp rõ | Sửa cục bộ bằng `apply-reader`, đọc lại đoạn sửa và biên rồi mới báo. |
| **Sửa cả họ trong lô** | Mở chương báo + từng cảnh khớp từ `sweep-family` hai chiều. | Có (nguồn + đích + biến thể) | Phân xử từng cảnh (`SỬA`/`GIỮ`); chỗ ngoài phạm vi chỉ báo, không tự sửa. |
| **Đổi cách dịch từ đây** | Rà quy ước hiện tại, tên ghép và chương trong phạm vi. | Có (kèm cụm ghép dài nhất) | Cập nhật tri thức project ngay trong quyền, áp sửa phần liên quan; tránh lệch giữa `MASTER` và `BATCH`. |
| **Lỗi ở bản đã giao / đã đăng trước đó** | Mở đúng edition và bản đã giao/remote thật. | So sánh không sửa lịch sử | Sửa Reader trước trong phạm vi; chỉ chạm bản đăng khi được giao rõ remote, dựng sửa trên nền remote hiện thời. |

Khi giao TXT để dán, so những dòng còn dấu sao, dấu trích dẫn hoặc mã với Reader. Giữ ký hiệu có nghĩa. Nếu cần nguyên văn từng ký tự, lấy bản đọc gốc đã kiểm đúng phạm vi.
