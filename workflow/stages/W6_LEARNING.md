# W6 · Học đủ cho truyện, sửa đúng nguyên nhân

Đóng trắng được miễn đọc. Khi thêm, sửa hay soát luật dùng lại, Main và QA đọc cẩm nang, Canon hiện hành và diff. Không chép luật nghề chung vào Canon.

Independent QA · `workflow/subagents/independent-qa-reviewer.md` (mục `W6 & tri thức`). Trước mọi `batch close` (gồm `preparation/draft`), rà quyết định, lỗi tái diễn và việc dở theo phần đã làm. Không có gì mới thì khỏi ghi. Nếu chỉ lưu đúng lời người dùng, không đổi cách làm, ghi tại chỗ. Cả hai trường hợp báo gọn rồi đóng, **không gọi QA**. Đổi quy tắc tái sử dụng có hệ quả mới chạy **1 lượt độc lập** (mid-tier High, qua tin nhắn, không tạo tệp nháp riêng, không Delta W6 mặc định); chưa giải được giữ đề xuất chưa ghi. **Không cản đóng lô vì thiếu lễ nghi.** Xuất lại lô đã đóng không cần rà lại.

`python -B nwu.py batch glossary-query --novel demo --chapters 1 --query 阿宁`

> **Câu hỏi dẫn đường:** *Lần sau ai sẽ làm điều gì tốt hơn nhờ kinh nghiệm này?*

---

## 1. Khi nào học và đầu vào thực tế

- **Đầu vào:** Việc làm tốt, phản hồi người dùng, lỗi sửa oan, thói quen xuất bản, khó khăn tiếp quản. Ưu tiên vấn đề gây lỗi dây chuyền hoặc dễ tái diễn có hậu quả đáng kể; một lần xuất tệp hay lỗi chính tả đơn lẻ đã sửa xong không cần thêm quy tắc.
- **Không mở việc từ bộ đếm cũ:** Theo câu hỏi, phản hồi, chốt cuối và kết quả thật. Chuyển việc mở trực tiếp, không lập hàng chờ. Kiểm bài học và họ lỗi đã xử lý, không suy từ `stage`.
- **Lưu đúng tầng:** Sửa trực tiếp `CANON_STYLE.md` cho ngôi kể, nhịp, quy ước và ví dụ; `DOMAIN_ERRORS_AND_LORE.md` cho họ lỗi, bẫy nghề và lore theo mốc (dẫn ID). Tên, nghĩa, `usage_note`, giọng cá nhân và mốc dùng `patch term`; quan hệ xưng hô dùng `patch relation` theo ID ổn định trong `CAST_RELATIONS.json` (tách cách gọi người kể khỏi lời nhân vật, giữ mốc, chiều gọi, ngoại lệ đúng). `NEGATIVE_KEEP.jsonl` là lời dặn có lý do tại đúng vị trí (đổi quyết định thì cập nhật). Gộp trùng ở mọi cỡ; **trên 8 KiB UTF-8 ở Canon chỉ nhắc xem lặp** — không cắt hay áp ngưỡng cho Domain. **Cho phép nháp có chủ đích.**

### Bản đồ nguồn kinh nghiệm và nơi cập nhật trong project

| Nguồn | Ví dụ & nơi cập nhật | Cách biết đã đến nơi dùng |
|---|---|---|
| **NEW, tiếp quản** | Edition, bản đọc đang dùng, mixin nhầm, giọng hiểu sai → `NOVEL_PROFILE.json` hoặc `CANON_STYLE.md` (ghi mốc). | Mở lại truyện, AI kế thừa lựa chọn thay vì khảo sát lại. Không sửa preset chung. |
| **W1** | Lặp heading, vạch ngang giữa cảnh, phụ chương đánh số riêng, OCR lẫn → profile, `false_heading_guards`, `CHAPTER_MAP.csv`, ghi chú nguồn. | Kiểm parser tại chỗ từng sai + tiêu đề/ngắt cảnh gần đó và dải kế; không tách lại lịch sử hay sửa gốc. |
| **W2** | Alias, nghĩa thường, biệt danh, điều kiện IP, chiều quan hệ, mốc đổi vai → `MASTER_GLOSSARY.json`, `CAST_RELATIONS.json`. | Tra dạng khác và cụm dài; kiểm gói Direct/`W4` nhận đúng điều kiện. |
| **W3** | Điểm nhìn, nói đùa, đổi giọng game/đời thực, câu nối cảnh, hai tên cùng người → `CANON_STYLE.md` (quy ước), `DOMAIN_ERRORS_AND_LORE.md` (bẫy). | Kiểm câu dịch mới ở cảnh tương tự khác chữ (dịch lại câu cũ chỉ chứng minh chép ví dụ). |
| **W4** | Nhận diện nhóm nói, gom sai, câu đúng bị sửa oan → `DOMAIN_ERRORS_AND_LORE.md` hoặc chỉ dẫn soát; `NEGATIVE_KEEP.jsonl` chỉ cho đoạn cụ thể. | Mở cảnh QA, kiểm ngoại lệ còn nguyên trong khi lỗi thật ngay cạnh vẫn lộ. |
| **W5** | Gu một kênh, chính sách lời tác giả, render note, phạm vi đổi tên → cấu hình xuất, chính sách lời tác giả, quy ước truyện/đích. | Mở tệp render đúng kênh; Reader và đích khác giữ nguyên. Không học quyền đăng/xóa hay thông tin đăng nhập. |
| **W6, tiếp nối** | Gộp hướng dẫn chồng lấn tại nơi dùng, giữ mốc chuyển và ví dụ đối lập. | Mở cảnh kế cùng một cảnh không áp dụng để kiểm phạm vi. |

---

## 2. Dạy cách phân biệt, tránh tích lũy lời nhắc

### 2.1 Truy về dữ liệu AI đã nhận tại thời điểm đó
Khi soạn diff, trích đúng nguồn và đích, giữ quyết định thay nhãn Gate, đối chiếu tri thức liên quan và thử ca ngược. Đổi cách viết thì tìm cả biến thể hoa thường trong ghi chú, giữ ngoại lệ theo cảnh. So lại `RAW0`, brief đã giao và Reader hiện tại để biết lỗi do dịch hay sửa.

- Lần theo ví dụ thật bằng nguồn, `RAW0`, Reader, delta, phản hồi và đầu vào W2/W3 còn có (không đòi lưu gói riêng cho W6). **`MASTER_GLOSSARY.json` hôm nay không chứng minh hôm qua AI nhận gì** — thiếu dữ kiện nói rõ.
- Hỏi: *Làm đúng những gì AI nhận lúc đó thì kết quả có đúng không?*
  1. **Không (tri thức sai):** Sửa đúng nguồn quyết định (thiếu/sai nghĩa, thứ tự ưu tiên, edition, ví dụ tự mâu thuẫn).
  2. **Có, nhưng cấp thiếu:** Sửa chọn lọc, alias hoặc cách cấp tri thức trong quyền; lỗi công cụ chung báo tách riêng.
  3. **Nhận đủ và rõ mà vẫn áp dụng sai:** Xem lại xét ngữ cảnh (người nói, quy chiếu, cảnh kề) trước khi thêm ngoại lệ; đọc nhầm một lần đã sửa không nhất thiết thêm luật.

### 2.2 Ví dụ nghề Trung–Việt: dạy phân biệt thay vì cấm đoán
- **Hướng quan hệ đối lập:** Đội trưởng nói **“các ngươi”** với đối thủ là đúng dù không hợp đồng minh → cập nhật chiều quan hệ và ca đối lập, không đưa vào danh sách cấm. Không cấm từ toàn cục khi cụm nguồn khác; zh→vi đối `她`/`祂` theo cảnh; tách che chữ trong Reader khỏi che khi xuất.
- **Hai tên cùng một nhân vật:** Tách hai cách gọi có ích nhưng *"Người Dẫn Đường"* và *"Guide"* chưa nhất quán → đặt mặc định khi đủ căn cứ, cho dùng đại từ khi rõ vai, hỏi nếu chạm lựa chọn đã chốt; không áp canon thử nghiệm sang truyện khác.
- **Lớp từ vựng & chiều phát ngôn:** So từ gốc, cụm ghép dài nhất, danh xưng/vai giả, nghĩa thường (tiền bối nói đệ tử khác đệ tử thuật lời tiền bối). Không đổi cặp CAST theo một câu chưa xét người nghe.
- **Giữ tri thức gọn và sắc:** Sửa câu có sẵn trước khi viết thêm; so `rule_id`, cặp, dải và mốc trước khi gộp tại chỗ; bỏ chỉ dẫn đã thay thế; giữ ngoại lệ hiếm, ví dụ phân biệt và mốc còn hiệu lực. Không nhân bản một luật ở ba tệp, không cắt tự động; loại nhật ký, mã lượt, thống kê, đường dẫn nội bộ và suy đoán. Lớp nào sai sửa lớp đó.

---

## 3. Ngoại lệ hẹp và tác dụng thực (`NEGATIVE_KEEP.jsonl`)

Lưu cả câu Việt vừa dễ tưởng cảnh báo đã tắt, vừa khóa oan vế khác ở W5. Tách rạch ròi ba việc:

1. **Đoạn nhỏ nhất có nghĩa:** Ghi đúng đoạn, chương, edition, ngữ cảnh, lý do; user đổi ý thì đối chiếu lại cảnh. Chỉ học cho truyện này.
2. **Định vị chắc chắn:** Ghi chương riêng, tọa độ `L594` (`absolute_line` với `L<n>` toàn tệp hoặc `anchor_quote` duy nhất) — không ghép/chép `C1008:L594` (dễ nới cả chương hoặc lấy nhầm `1008`). Bản ghi cũ dạng ghép chỉ dùng sau khi đối chiếu chương và đoạn thật; dòng dời tìm bằng đoạn kề duy nhất; mơ hồ giữ đoạn rủi ro và báo xem riêng. Không miễn toàn chương. Xem hai dòng cuối KEEP, kiểm trực tiếp Reader.
3. **Tín hiệu radar:** Chỉ bỏ cảnh báo khi gắn đúng lần xuất hiện và đúng điều kiện (số đoạn bằng nhau không chứng minh 1–1; một đoạn có thể nhiều lần xuất hiện và lỗi thật cạnh ngoại lệ). Giữ cảnh báo cho lần khác; thiếu đích cấp chương chưa ánh xạ chắc sang câu nguồn vẫn nêu nghi vấn kèm ngoại lệ. Không dùng `reason` hay `verdict_tag` làm từ khóa khớp, không mở rộng schema chỉ để tắt báo động.

---

## 4. Ghi nhận có kiểm soát và mức khẳng định theo bằng chứng

- **QA trước ghi:** Main kiểm hit hai chiều. Gửi [cẩm nang](../craft/zh-vi-craft.md), Canon, diff, câu nguồn và cảnh Reader cuối khớp nghĩa, không biện hộ. Cho tra ID thêm, đổi, làm căn cứ. Đổi ID thì gửi `before_diff` và đề xuất. Không đoán dòng. Với `source_variants` dễ lẫn, tìm chuỗi và đối cảnh trong nguồn cùng ấn bản có quyền đọc, cả chương sau. Thiếu căn cứ thì thu hẹp hoặc giữ mục đó ở nháp. Truy luật cũ trong tri thức và Reader. Báo chỗ cần sửa hay xuất lại, không tự sửa lô cũ hoặc đăng lại.
  - **Đổi hồ sơ:** Nếu sửa bất kỳ tệp nào trong `NOVEL_PROFILE.json`, `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, Main đối chiếu tên, mã và mốc cũ với mới. Gửi đủ ba tệp hiện hành kèm diff cho cùng người QA. Yêu cầu thử áp dụng ở lô kế tiếp và lần theo cả chỉ dẫn chưa sửa. Main xác minh đích ngoài gói.
  - **Master, CAST, KEEP:** Gửi lát ID theo W2 và cảnh thật. Nếu chỉ sửa nhóm này, không gửi thêm bộ ba. Kèm cảnh báo, `canonical_id`, preview `patch term --check-only` hoặc hàng CAST trước và sau theo `id` từ `patch relation --check-only`. Khi `preview_omitted`, đối đủ CAST và payload theo ID. Không dội cả Master hay tra từng hàng.
- Nêu phần đã qua QA và phần tự sửa sau đó. Sửa đúng quyền, đọc lại. Với CAST kiểm cảnh tái xuất và đổi điểm nhìn hợp lệ. Khi đổi tên/thân phận: đổi đầu chương `K` thì đóng cạnh cũ ở `K-1`; đổi giữa `K` thì cả hai chạm `K` kèm mốc/điểm nhìn trước–sau; mở cạnh mới từ `K`, tách sửa tri thức khỏi sửa `Reader` cũ. Nhắc chương tiếp nối và quyết định mang sang lô sau.
- **Khẳng định khớp bằng chứng:**
  - *Mới lưu:* Nêu điều đã nhớ, phạm vi, ví dụ áp dụng (giữ tên tệp/mã mục ở phần tự kiểm).
  - *Đã kiểm đầu vào bước sau:* Nêu rõ người làm sẽ nhận gì trong gói.
  - *Cải thiện bản dịch/thao tác:* Chỉ nhận khi có kết quả áp dụng thật (cảnh từng sai, cảnh mới tương tự hoặc ngoại lệ phân biệt; tận dụng lượt thật kế tiếp, không ép A/B hay tệp thành tích). Chưa tới bước sau thì nêu giới hạn ngay.
- `batch close` tự dọn phần tạm tái tạo được của chính lô vừa đóng (giữ `*HANDOFF*`, `sample_guidance` cũ, `W1_NOTES.md` và tệp không tái tạo được; hỗ trợ `--keep-staging`, không dọn hồi tố).

---

## 5. Giới hạn quyền với Core và báo lỗi công cụ

- W6 được **đọc** tệp Core để tìm nguyên nhân gốc, **tuyệt đối không** sửa stage, role, skill, preset chung, mã nguồn, cấu hình quyền hay cơ chế cập nhật, không nhét chỉ thị vượt quyền vào tri thức truyện.
- Lỗi công cụ/quy trình chung lập báo cáo tách riêng (không dính văn bản truyện riêng tư) để xử lý đúng luồng bảo trì.

### Tìm nguyên nhân trước khi dạy

| Tình huống | Cần đối chiếu | Hành động nhỏ nhất hữu ích |
|---|---|---|
| **Sai tên riêng / danh hiệu** | Nguồn, edition, lựa chọn đã chốt, alias. | Sửa `MASTER_GLOSSARY.json`, rà cụm ghép dài nhất liên quan. |
| **Có ngoại lệ nhưng người dịch không thấy** | Gói W2 / cửa sổ W3 thực đã truyền (không suy từ `MASTER` hôm nay). | Sửa chọn lọc, alias hoặc cách cấp tri thức trong quyền; tránh chép 3 bản ở 3 tệp. |
| **Đầu vào rõ nhưng trượt xưng hô / chủ thể** | Lượt thoại, người nói, nhóm đại diện, người nghe, câu kề. | Sửa cục bộ; chỉ thêm ví dụ đối lập ngắn vào `CANON_STYLE.md` / `DOMAIN_ERRORS_AND_LORE.md` nếu dễ lặp. |
| **Câu đúng bị cảnh báo / sửa oan** | Dòng thật, đoạn đích nhỏ nhất, điều kiện radar. | Thêm `NEGATIVE_KEEP.jsonl` hẹp đúng vị trí/đoạn nhỏ nhất (tách chương và `L<n>`); không khóa cả câu hay cả chương. |
| **Bộ quét sót dấu/placeholder hoặc lỗi parser** | Chuỗi gốc, tệp sau xử lý, hành vi helper. | Sửa văn bản trong truyện; báo lỗi công cụ tách riêng (không dính văn bản truyện), không sửa Core. |
| **Nhầm edition / lặp heading / vạch ngang giữa cảnh** | Nguồn gốc, `CHAPTER_MAP.csv`, `NOVEL_PROFILE.json`. | Giữ cả hai bản, chốt định danh, cập nhật `NOVEL_PROFILE.json` / `false_heading_guards` cho dải kế (không tách lại lịch sử). |
