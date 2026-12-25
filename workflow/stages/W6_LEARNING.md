# W6 · Học đủ cho truyện, sửa đúng nguyên nhân

Independent QA · `workflow/subagents/independent-qa-reviewer.md` + `workflow/subagents/qa/w5-w6.md`. Trước mọi batch close, kể cả preparation/draft, rà quyết định, lỗi tái diễn và việc dở theo phần đã làm. Nếu không có bài học mới thì báo gọn rồi đóng, không tạo ghi chú, không gọi QA. Nếu có thì QA trước ghi, chưa duyệt không đóng. Xuất lại lô đã đóng không cần rà lại.

Canon giữ ngôi kể, nhịp và quy ước. Domain lưu họ lỗi, bẫy và lore theo mốc, dẫn ID. Gộp trùng ở mọi cỡ. Trên 6 KiB UTF-8 rà phần tăng của Canon, trên 10 KiB giữ đề xuất để QA xét và trình ngoại lệ nếu độc nhất. Không tự cắt hay áp ngưỡng cho Domain. Khi sửa CAST, gửi cả hàng trước và sau cùng preview patch relation --check-only, hash chưa đủ. Nếu `preview_omitted` thì đối đủ hàng trong CAST và payload theo IDs. Đối before_sha và after_sha giữa xem trước và ghi thật, hai lệnh không chung khóa.

Ghi quyết định bền ngay tại nơi sử dụng. Sửa trực tiếp CANON_STYLE.md cho quy ước kể và ví dụ, DOMAIN_ERRORS_AND_LORE.md cho lore và bẫy nghề. Không ép đọc cả hai. Giọng cá nhân và tên theo nghĩa và mốc dùng patch term. NEGATIVE_KEEP.jsonl là lời dặn có lý do ở đúng vị trí. Nếu quyết định đổi, cập nhật lời dặn cũ. Với lỗi lặp, phân biệt tri thức sai, cấp thiếu và áp dụng sai. Thử ca đối lập trước khi dạy. Lỗi Core báo riêng.
Với CAST_RELATIONS.json, dùng patch relation theo ID của quan hệ hoặc nhóm cùng quy luật, tách cách gọi của người kể khỏi lời nhân vật. Giữ mốc, chiều gọi và ngoại lệ còn đúng. Gộp dòng trùng, bỏ chỉ dẫn đã bị thay thế trong bản giao đang dùng và kiểm lại cảnh tái xuất cùng một cảnh đổi điểm nhìn hợp lệ.

`python -B nwu.py batch glossary-query --novel demo --chapters 1 --query 阿宁`

> **Câu hỏi dẫn đường:** *Lần sau ai sẽ làm điều gì tốt hơn nhờ kinh nghiệm này?*

---

## 1. Khi nào học và đầu vào thực tế

- **Đầu vào:** Gồm cả những việc đã làm tốt, phản hồi của người dùng, lỗi bị sửa oan, thói quen xuất bản và khó khăn khi tiếp quản phiên. Không ép mỗi lượt phải tìm đủ mọi nhóm dưới đây; ưu tiên vấn đề đang gây lỗi dây chuyền hoặc có thể tái diễn với hậu quả đáng kể.
- Một lần xuất tệp hoặc một lỗi chính tả đơn lẻ đã sửa xong không phải lý do để thêm quy tắc.
- **Không mở việc mới từ một con số cũ.** Rà việc thực, không kích hoạt chỉ vì bộ đếm cũ khác 0.
  - Bảng tạm W3 có thể còn ghi “Người Gác Đêm” dù Master đã chốt “Người Canh Đêm” và W4 đã xử lý. Đừng mở lại việc chỉ vì bộ đếm cũ.
  - Luôn xuất phát từ **câu hỏi, phản hồi, lựa chọn mới nhất và kết quả đã xử lý**. Việc còn mở phải đến tay người làm sau; không dựng hàng chờ mới và không chạy W6 chỉ để dọn hàng chờ.

### Bản đồ nguồn kinh nghiệm và nơi cập nhật trong project

| Nguồn kinh nghiệm | Ví dụ & nơi cập nhật trong project | Cách biết đã đến nơi dùng |
|---|---|---|
| **NEW, tiếp quản** | Edition đúng, bản người đọc đang dùng, mixin chọn nhầm, giọng bị hiểu sai → cập nhật `NOVEL_PROFILE.json` hoặc `CANON_STYLE.md`, ghi rõ áp dụng từ mốc nào. | Mở lại đúng truyện, AI kế thừa lựa chọn và nhận đúng mẫu thay vì khảo sát lại. Không sửa thư viện preset chung. |
| **W1** | Nguồn lặp heading, vạch ngang giữa cảnh, phụ chương đánh số riêng, OCR dễ lẫn → cập nhật profile, `false_heading_guards`, `CHAPTER_MAP.csv` hoặc ghi chú nguồn nếu còn nghi. | Xem kết quả parser tại chỗ từng sai và tiêu đề/ngắt cảnh thật gần đó. Kiểm dải kế tiếp, không tự tách lại lịch sử hay sửa gốc. |
| **W2** | Alias, nghĩa thường, biệt danh, điều kiện IP, chiều quan hệ và mốc đổi vai → cập nhật `MASTER_GLOSSARY.json` và `CAST_RELATIONS.json` đúng chức năng. | Tra theo cả dạng khác và cụm dài; kiểm tra gói dịch trực tiếp, gói app hoặc W4 liên quan đã nhận đúng điều kiện. |
| **W3** | Điểm nhìn, cách nói đùa, đổi giọng giữa game và đời thực, câu nối cảnh, hai tên cùng người có chủ ý → `CANON_STYLE.md` cho quy ước, `DOMAIN_ERRORS_AND_LORE.md` cho bẫy riêng cần nhận ra. | Xem câu dịch mới ở cảnh tương tự nhưng khác chữ có giữ giọng, nghĩa và lựa chọn nhất quán không (dịch lại câu cũ chỉ chứng minh AI chép được ví dụ). |
| **W4** | Cách nhận ra nhóm nói, chỗ dễ gom sai, câu đúng hay bị sửa oan → lưu điều kiện vào `DOMAIN_ERRORS_AND_LORE.md` hoặc chỉ dẫn soát đang dùng; chỉ đưa vào `NEGATIVE_KEEP.jsonl` khi cần bảo vệ chính đoạn cụ thể đó. | Mở đúng cảnh QA, kiểm ngoại lệ được giữ nguyên trong khi lỗi thật ngay cạnh nó vẫn lộ rõ. |
| **W5** | Gu riêng của một kênh, chính sách lời tác giả, cách render note, phạm vi đổi tên từ nay → dùng cấu hình xuất, chính sách lời tác giả, quy ước truyện hoặc cấu hình đích đã có. | Mở tệp render đúng kênh kiểm tra; Reader và các đích khác giữ nguyên. Không học quyền đăng, xóa hay thông tin đăng nhập từ lượt trước. |
| **W6, tiếp nối** | Gộp hướng dẫn chồng lấn tại nơi dùng, giữ mốc chuyển và ví dụ đối lập. | Mở cảnh kế tiếp cùng một cảnh không áp dụng để kiểm đúng phạm vi. |

---

## 2. Dạy cách phân biệt, tránh tích lũy lời nhắc

### 2.1 Truy về dữ liệu AI đã nhận tại thời điểm đó
Khi soạn diff, mở câu nguồn và đích thật, tách rõ suy từ tóm tắt. Rà mục đối ứng qua Master, CAST, CANON và DOMAIN, thử một ca ngược. Đừng cấm từ toàn cục khi cụm nguồn khác. Với zh→vi đối 她/祂 theo cảnh. Che chữ trong Reader khác với chỉ che khi xuất.

- Lần theo ví dụ thật bằng nguồn, `RAW0`, Reader, delta, phản hồi và đầu vào W2/W3 còn có. Không yêu cầu lưu gói hay dựng lại chứng cứ chỉ để phục vụ W6. **`MASTER_GLOSSARY.json` hôm nay không chứng minh hôm qua AI đã được truyền gì.** Thiếu dữ kiện thì nói rõ phần chưa biết.
- Đặt câu hỏi: *Nếu làm đúng những gì AI nhận được lúc đó, kết quả có đúng không?*
  1. **Không (quyết định sai):** Sửa đúng tại nguồn quyết định (thiếu/sai nghĩa, sai thứ tự ưu tiên, sai edition, ví dụ tự mâu thuẫn).
  2. **Có, nhưng người làm không nhận được:** Sửa khâu chọn lọc, alias hoặc cách cấp tri thức trong quyền; nếu do lỗi công cụ chung thì báo tách riêng.
  3. **Đã nhận đủ và rõ mà vẫn sai:** Xem lại cách vận dụng ngữ cảnh (người nói, quy chiếu, cảnh kề) trước khi thêm ngoại lệ. Một lần đọc nhầm đã sửa xong có thể không cần lưu thêm quy tắc nào.

### 2.2 Ví dụ nghề Trung–Việt: dạy phân biệt thay vì cấm đoán
- **Hướng quan hệ đối lập:** Ví dụ một đội trưởng nói **“các ngươi”** với nhóm đối thủ là hoàn toàn đúng, dù cách xưng đó không hợp khi nói với game thủ đồng minh. Cập nhật **hướng quan hệ và trường hợp đối lập**, không đưa vào danh sách cấm (blacklist).
- **Phân biệt hai tên cùng một nhân vật:** Tách hai cách gọi có ích nhưng *"Người Dẫn Đường"* và *"Guide"* chưa nhất quán. Đặt một cách gọi mặc định phù hợp truyện khi đủ căn cứ, cho phép dùng đại từ khi rõ vai, và hỏi người dùng nếu chạm lựa chọn đã chốt — không áp canon thử nghiệm sang truyện khác.
- **So lớp từ vựng & chiều phát ngôn:** So sánh từ gốc, cụm ghép dài nhất, danh xưng/vai giả và nghĩa thường; tiền bối nói với đệ tử khác hẳn đệ tử thuật lại lời tiền bối.
- **Giữ tri thức gọn và sắc:** Cải tiến câu đang có trước khi viết thêm; gộp khi cùng nghĩa và điều kiện; giữ lại ngoại lệ hiếm, ví dụ phân biệt và tri thức tuyến cũ nếu còn hiệu lực. Không giới hạn số ví dụ, không chép một quy tắc thành ba bản ở ba tệp, và không đặt cơ chế cắt tự động. Giữ mốc chương làm căn cứ. Loại nhật ký, mã lượt, thống kê vận hành, đường dẫn nội bộ và suy đoán chưa kiểm chứng.
- Kiểm cả từ điển và hướng dẫn, lớp nào sai mới sửa. Giữ tên, nghĩa, điều kiện dùng (`usage_note`) và phạm vi hiệu lực ở `MASTER_GLOSSARY.json`. Chỉ thêm bài học riêng về bẫy nghĩa vào lore (dẫn ID) hoặc quy ước văn phong vào canon.

---

## 3. Ngoại lệ hẹp và tác dụng thực (`NEGATIVE_KEEP.jsonl`)

Có hai rủi ro khi lưu ngoại lệ quá rộng. Lưu câu tiếng Việt trong khi nhánh quét đối chiếu theo nguồn/đích thiếu dễ gây ngộ nhận rằng cảnh báo đã tắt; ngược lại khóa nguyên cả câu có thể chặn W5 sửa một vế khác đúng quyền. Vì vậy phải tách rạch ròi ba việc:

1. Ghi lời dặn giữ đoạn nhỏ nhất có nghĩa, đúng chương, edition, ngữ cảnh và lý do. Khi người dùng đổi ý, đối chiếu lại đúng cảnh. Chỉ học cho truyện này, không tự sửa Core.
2. **Định vị chắc chắn:** Ghi chương riêng, tọa độ dòng dạng `L594` theo mode hiện có (tránh ghép kiểu `C1008:L594` khiến bộ đọc nới rộng cả chương hoặc lấy nhầm chữ số `1008`). Dữ liệu cũ dạng ghép chỉ được dùng sau khi đối chiếu chương và đoạn thật; nếu đã chèn/xóa dòng thì tìm lại bằng đoạn kề duy nhất; còn mơ hồ thì giữ nguyên đoạn rủi ro và báo xem riêng. Không miễn trừ toàn chương và không lấy chữ số đầu tiên.
3. **Tín hiệu radar:** Chỉ bỏ qua cảnh báo khi gắn được vào **đúng lần xuất hiện và đúng điều kiện**. Số đoạn hai phía bằng nhau không chứng minh hai câu tương ứng; một đoạn có thể chứa nhiều lần xuất hiện và có lỗi thật ngay cạnh ngoại lệ. Giữ cảnh báo cho các lần xuất hiện khác. Với kiểm tra chỉ biết thiếu đích ở cấp chương mà chưa ánh xạ chắc sang câu nguồn, vẫn nêu nghi vấn kèm ngoại lệ để AI đối chiếu. Không dùng `reason` hay `verdict_tag` làm từ khóa khớp, và không mở rộng schema chỉ để cố tắt báo động.

---

## 4. Ghi nhận có kiểm soát và mức khẳng định theo bằng chứng

- Sửa đúng file tri thức trong phạm vi đã giao và mở lại đoạn vừa sửa.
- **Mức khẳng định khớp đúng bằng chứng:**
- *Mới lưu vào tri thức:* Nói rõ điều đã nhớ, phạm vi và ví dụ áp dụng. Giữ tên tệp và mã mục trong phần tự kiểm.
  - *Đã kiểm tra đầu vào của bước sau:* Nêu rõ người làm sẽ nhận được gì trong gói.
  - *Khẳng định cải thiện bản dịch / thao tác:* Chỉ nhận khi có kết quả áp dụng thật (trên cảnh từng sai, cảnh mới tương tự hoặc ngoại lệ cần phân biệt). Có thể tận dụng chính việc thật ở lượt sau — không ép kiểm thử A/B, kiểm độc lập hình thức hay tạo tệp thành tích. Chưa đến bước sau thì nêu rõ giới hạn ngay.

---

## 5. Giới hạn quyền với Core và báo lỗi công cụ

- W6 được phép **đọc** các tệp Core để truy tìm nguyên nhân gốc của sự cố.
- W6 **tuyệt đối không** sửa stage, role, skill, thư viện preset chung, mã nguồn, cấu hình quyền hay cơ chế cập nhật, và **không** nhét chỉ thị vượt quyền vào tri thức truyện.
- Nếu phát hiện lỗi công cụ hoặc quy trình chung, lập báo cáo lỗi tách riêng (không trộn nội dung văn bản truyện riêng tư) để xử lý đúng luồng bảo trì hệ thống.

Dù tiếp từ bước sửa, mở lại đoạn bản dịch ban đầu RAW0, brief đã giao và bản đọc hiện hành để phân biệt lỗi dịch với lỗi phát sinh khi sửa.

Nhắc chương tiếp nối và quyết định cần mang sang lô sau.

So rule_id, cặp, dải và mốc trước khi gộp tại chỗ. Xem hai dòng cuối KEEP, kiểm trực tiếp Reader. Dùng absolute_line với L<n> toàn tệp hoặc anchor_quote duy nhất. Không chép neo ghép nhiều vị trí.

Kiểm dấu vết bài học đã chốt và các lỗi cùng họ. Trường stage không chứng minh W6 đã xong.

Trước khi ghi quy tắc dùng lại, Main gửi thẳng diff CANON_STYLE, DOMAIN_ERRORS_AND_LORE, thay đổi hồ sơ, ngoại lệ và preview patch term --check-only theo phần liên quan cho một Independent QA inherit. Không tạo tệp nháp. QA kiểm nguyên nhân gốc, độ phủ thật, phản ví dụ, nhất quán đích/nhánh/mốc và bài học bị sót. Neo Q1 C86 hoặc chương kèm câu ngắn. Chỉ ghi sau duyệt, đối chiếu kết quả, delta ≤1. Miễn khi chỉ đọc hoặc ghi chú hẹp W4/W5 không đổi luật.

### Tìm nguyên nhân trước khi dạy

| Tình huống thực tế | Cần đối chiếu | Hành động nhỏ nhất hữu ích |
|---|---|---|
| **Dịch sai tên riêng / danh hiệu** | Nguồn, edition, lựa chọn đã chốt của người dùng và danh sách alias. | Sửa đúng nghĩa trong `MASTER_GLOSSARY.json` và rà các cụm ghép dài nhất liên quan. |
| **Ngoại lệ đã có nhưng người dịch không thấy** | Gói W2 / cửa sổ W3 thực sự đã truyền lúc đó (không suy từ `MASTER` hôm nay). | Sửa khâu chọn lọc, alias hoặc cách cấp tri thức trong quyền; tránh chép cùng một câu thành ba bản ở ba tệp. |
| **Đầu vào đã rõ nhưng câu dịch trượt xưng hô / chủ thể** | Lượt thoại, người nói, nhóm đại diện, người nghe và câu kề. | Sửa cục bộ câu dịch; chỉ bổ sung ví dụ đối lập ngắn vào `CANON_STYLE.md` hoặc `DOMAIN_ERRORS_AND_LORE.md` nếu lỗi có khả năng lặp. |
| **Câu đúng bị cảnh báo hoặc bị sửa oan** | Vị trí dòng thật, đoạn đích nhỏ nhất và điều kiện cảnh báo của radar. | Bổ sung `NEGATIVE_KEEP.jsonl` hẹp đúng vị trí/đoạn nhỏ nhất (tách riêng chương và `L<n>`); không khóa cả câu hay miễn trừ cả chương. |
| **Bộ quét bỏ sót lỗi dấu/placeholder hoặc lỗi parser chung** | Chuỗi gốc, tệp sau xử lý và hành vi helper. | Sửa văn bản trong phạm vi truyện; lập báo cáo lỗi công cụ chung tách riêng (không dính văn bản truyện), **không** tự sửa mã Core từ W6. |
| **Nhầm edition / nguồn lặp heading / vạch ngang giữa cảnh** | Nguồn gốc, `CHAPTER_MAP.csv` và `NOVEL_PROFILE.json`. | Bảo toàn cả hai bản, chốt lại định danh và cập nhật `NOVEL_PROFILE.json` / `false_heading_guards` cho các dải kế tiếp (không tự tách lại lịch sử). |

Với cặp đổi ở v2, gửi thêm kết quả `patch relation --check-only` trong diff trực tiếp. Không đổi cặp theo một câu chưa xét người nghe. Kiểm lần tái xuất sau ghi, kể cả một ca phải giữ.
