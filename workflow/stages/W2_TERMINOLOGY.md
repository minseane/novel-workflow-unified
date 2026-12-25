# Quy Trình Giai Đoạn `W2` — Từ Câu Nguồn Đến Quyết Định & Đầu Nhận Thực Tế

Independent QA · `workflow/subagents/independent-qa-reviewer.md` + `workflow/subagents/qa/w1-w2.md`. Trước chốt. Chỉ lưu remark nghiệp vụ trung lập. QA chính so cả tên trùng giữa các gói.

### Từ đề xuất tới bản giao
Từ cùng tập đã chốt, so ID, biến thể, đích và điều kiện với patch trước ghi rồi với `terms` đọc kiểm sau WAL. Xử lý `needs_research` trước khi duyệt. Nếu nhãn ghép bằng `/` vắng nhưng từng vế có trong nguồn, tách cách gọi khác nghĩa hoặc dùng biến thể khi cùng nghĩa. Trả nghi vấn nguồn về ghi chú W1 kèm vị trí trước khi dịch.

Master v2 giữ quyết định đang dùng. Dùng `approved` cho A, `branch_b_watchlist` cho B và `branch_c_watchlist` cho C. Đây là trạng thái mục. Lưu `usage_note` trọn nghĩa cho B/C, giữ `senses`, điều kiện và mốc. Ví dụ sửa mục Ảnh có sẵn bằng một dòng JSONL.
```json
{"op":"update","canonical_id":"EXAMPLE","source":"影","decision_status":"branch_c_watchlist","usage_note":"Ảnh khi gọi nhân vật, bóng khi chỉ bóng cây.","senses":[{"sense_id":"name","usage_type":"proper","meaning":"Ảnh"},{"sense_id":"shadow","usage_type":"ordinary","meaning":"bóng cây"}]}
```
Chỉ khi đọc lại v1, `w4_watchlist` vắng khác `[]` đã xóa. Giữ snapshot và mọi gói đã ghim. Với v2 bỏ qua watch của lô và staging/w2_decisions.json. Khi đổi trước RAW0, kiểm lại phần giao chịu tác động. `--style-file` thay toàn bộ nên giữ các quy ước còn hiệu lực.

Ưu tiên `read_parts`. Chỉ tra `window.json` khi thiếu hoặc nghi lệch. Mở cùng lượt các `read_parts` vừa tải nếu host cho phép. Đọc đủ theo thứ tự và tiếp đúng đoạn bị cắt. Nếu host chưa nạp đủ, Main giao đường dẫn thẻ vai và mục nghề còn thiếu.

Trong window.json, số trong terms là chỉ mục từ 0 vào shared_terms của cùng gói. Đọc cả mục dùng chung theo thứ tự của chương.

Đọc toàn dải kể cả tiêu đề. Miner tự xử lý ca rõ, gom câu khó theo người, nghĩa, ấn bản và câu hỏi. Một đầu tra sâu, Main mở cảnh còn tranh chấp. Chỉ kiểm chéo khi hai cách hiểu có bằng chứng và hệ quả khác nhau. Trình đủ thay đổi bằng bảng dễ tra, một mục thì nói thẳng. Đợi chốt. A ánh xạ rõ. B nêu tên chính và dặn nghĩa thường. C giữ điều kiện trong brief, tránh ép tên ngắn. Kiểm file app thật. Chỉ sửa một câu không đổi quyết định cả truyện.

`python -B nwu.py patch term --novel demo --add --source 阿宁 --target "A Ninh Nhi" --category entity.character`

Một mục, nhiều cách gọi. A Ninh Nhi → A Ninh

python -B nwu.py patch term --novel demo --update --source 阿宁 --target "A Ninh" --from-chapter 101

Giới hạn thêm bằng --through-chapter, --edition-id, --sense-id, --condition. “Từ nay” chỉ áp dụng lần dịch tiếp theo. Khi hai tên cùng hợp lệ trong gói phẳng, giữ trong brief và đối chiếu theo cảnh.

`W2` khai thác thuật ngữ, quan hệ xưng hô, giọng văn và ngoại lệ trực tiếp từ ngữ cảnh nguồn đã chốt ở `W1`, trình bày minh bạch để người dùng quyết định, rồi đưa đúng tri thức hiệu lực tới dự án, người dịch (`Lane A` app ngoài hoặc `Lane B` Direct) và người soát `W4`.

- **Vai trò hỗ trợ tùy chọn:** [w2-glossary-miner.md](../subagents/w2-glossary-miner.md)
- Mở `slice-window --mode w2-source`, dùng `glossary-query` tra nghĩa, `term-locus-delta` so biến thể và `reduce-staging` gộp đề xuất.

---

## 1. Mục Tiêu & Điều Cấm

**Mục tiêu:** Đảm bảo mọi quyết định về tên riêng, đa nghĩa, xưng hô, giọng và ngoại lệ đều đi từ câu nguồn thật và thực sự đến tay đúng đầu nhận (Project, Lane A, Lane B Direct, W4).

**Điều cấm tuyệt đối:**
- **Không** giữ từ lặp trong lô kẹt vô hạn ở trạng thái pending — định tuyến rõ qua 3 nhánh đa nghĩa (`A / B / C`).
- **Không** chèn mã hash, mã lỗi, nhật ký thay đổi hay đường dẫn hệ thống vào `STYLE.yaml` hoặc `BATCH_GLOSSARY.json`.
- **Không** tự ý ghi đè mục người dùng đã chốt hoặc tự đổi nhánh `B` thành `C` chỉ để tắt cảnh báo.
- **Không** tạo hợp đồng trung gian riêng cho Direct, không sinh file manifest chỉ để xác nhận đã render Markdown, và không suy ra rằng gói hợp lệ đã được người dùng import vào app.
- **Không** gửi đoạn văn bản thảo riêng của truyện lên công cụ tìm kiếm công khai hoặc dịch vụ đám mây ngoài khi chưa được người dùng đồng ý rõ cho bộ truyện đó.

---

## 2. Nghiên Cứu Trước, Chuẩn Hóa Sau

2A đọc độc lập. Khi gộp, giữ nghĩa bất đồng và chọn câu neo phân biệt chúng. Với gói 2B hay QA lớn, mở theo khoảng dòng liên tiếp trọn hàng đến hết. Chỉ bổ sung CANON_STYLE khi gói thiếu quy ước cần dùng. Khi tiếp quản có xung đột, so vài cảnh cùng điều kiện, không lấy số đông quyết định.

### Bước 1 — Đọc đủ dải đã chốt, kể cả tiêu đề
- Mở đoạn nối của Reader đúng ấn bản, kể cả vai người nói vừa đổi. Kiểm cả tên chương và từ đã có cách dùng ở bản đích.
- Với truyện mới hoàn toàn (lô đầu, `MASTER_GLOSSARY.json` đang rỗng), đi thẳng từ `SOURCE_CLEAN.txt`.
- Dùng `slice-window --mode w2-source`, `glossary-query` và chỉ tạo `pending-terms` khi có người cần rà ứng viên để tìm ứng viên ngay trong cảnh. Mô hình **phải thấy nguyên câu và người nói** kể cả khi câu không có từ khớp sẵn trong glossary.
- Tiêu đề, regex và kết quả gom chỉ gợi ý ứng viên. Chưa đọc hết thì báo đúng phần còn thiếu và nối từ đó.
- Main dùng cửa sổ gốc và kết quả Miner để phân xử xung đột và kiểm mục rơi, không đọc lại cả lát. Khi tự đào, ở 2B Main cũng tự tra web mọi ca cần nguồn ngoài được phép. Báo người dùng phần chưa xác minh nếu cả nhóm thiếu công cụ hoặc quyền.
- Khi gặp tuyến mới, chỉ tra phần phân biệt nghĩa trong [cẩm nang Trung–Việt](../craft/zh-vi-craft.md) và preset thể loại liên quan. Kiểm điều kiện trên nguồn thật.

### Bước 2 — Ghi ngay tại chỗ & gom theo thực thể
- Với cụm ghép hay đề xuất sửa mục cũ, xem từ trong cửa sổ rồi tra **gốc tên hoặc bí danh** bằng `glossary-query` theo chương và ấn bản. Tra cả cụm có thể bỏ sót gốc. Đọc `remark`, `senses` và điều kiện của đúng mục, đối chiếu cảnh và `CANON_STYLE.md` trước khi quyết. Không gộp chỉ vì trùng chữ.
- Đọc tới đâu ghi ngay dạng gặp, biến thể (`variants`), nghĩa đang dùng, đề xuất (`proposed_target`) và chỗ cần phân biệt.
- Gom các dạng cùng một thực thể để tra một lần. Đối chiếu rạch ròi: tên thật, chức danh/vai, biệt hiệu, kẻ mạo danh, người/vật trùng tên, tên chế nhại và nghĩa phổ thông.
- Xem đầy đủ **hai chiều xưng hô** (`A gọi B` khác `B gọi A`), tự xưng, lời trích dẫn lại, điểm chuyển vai và mốc thời gian. So cùng chiều trước và sau điểm chuyển. Đổi giọng có thể chỉ cần đổi nhịp câu hay cách gọi. Nếu nhân vật thực sự đổi xưng hô, giữ đúng mốc đó. Để trống điều chưa biết thay vì đoán.
- Giữ những mục có ảnh hưởng tới cốt truyện hoặc nhân vật dù chỉ xuất hiện một lần; bỏ những mục không có giá trị lặp lại nếu xử lý ngay tại cảnh là đủ.

### Bước 3 — Đối chiếu IP & nguồn ngoài có kỷ luật
- Với tác phẩm có IP gốc, xác định đúng tác phẩm, loại thực thể, phiên bản và ngôn ngữ đích.
- Tra nguồn chính thức phù hợp nếu truy cập được; đối chiếu thêm nguồn khác khi chứng cứ yếu hoặc mâu thuẫn (ví dụ: tên ca khúc khác tên tổ chức dù chuỗi chữ gần giống nhau).
- Canon tham chiếu **không tự xóa** trò nhại có chủ đích của tác giả hoặc lựa chọn riêng đã chốt của người dùng.
- Nếu chưa kiểm chứng được, ghi rõ là chưa kiểm được/tạm đề xuất — không gán cờ xác minh giả để lách lệnh.

### Bước 4 — Đổi gốc, tìm cụm liên quan & vệ sinh `|`
- Khi sửa hoặc đổi gốc một mục đã có, chủ động tìm toàn bộ cụm dài chứa nó, alias, tên lồng trong tên, dạng phồn/giản và các quyết định còn hiệu lực liên quan.
- Mở tiếp kết quả tìm kiếm nếu còn phần trùng có thể bị ảnh hưởng — **không lấy trang đầu của kết quả tra cứu làm tổng**.
- Quy tắc cụm dài trước (`longest-match`) dùng để tìm đúng chỗ cần xem xét, **không dùng máy móc để phân xử nghĩa**.
- Giữ nguyên `canonical_id` khi chỉ thay đổi phạm vi áp dụng của cùng một thực thể.
- **Chỉ nối nhiều dạng bằng `|` khi thực sự cùng một thực thể** theo hợp đồng adapter; không bao giờ gộp hai nhân vật, kỹ năng hay địa danh khác nhau vào cùng một hàng.

### Bước 5 — Kiểm độc lập trước Gate

Danh nhân chỉ được nhắc dùng `entity.historical_ref`, điển tích dùng `lore.culture` khi phù hợp. Giữ người thật sự tham gia cảnh trong dàn nhân vật.
Tách mục thêm và sửa, nêu cách đối chiếu, số gửi so với số cần kiểm và phần thực kiểm được xác nhận. Rà cùng họ khi đích thay đổi.
Khi giao W3, chuyển đúng khối các lời báo nghỉ ngoài truyện, câu neo ảnh, tên chuỗi nhiều phần và quy ước nhấn giọng cho bản chữ thuần.

Sau gom, kiểm độc lập cả khi Main tự đào. Chỉ miễn câu hỏi lẻ 1–2 từ ngoài lô hoặc lô không đổi, không còn nghi vấn tái xuất. Không có từ mới vẫn phải kiểm nếu còn nợ. Nếu cửa sổ cũ thiếu ID, tra theo dạng gặp hoặc tạo lại đúng lát. Giao cửa sổ w2-source gốc, CAST theo mốc, quyết định dự kiến theo ID, nghĩa và phạm vi, không kèm lời biện hộ. Independent đối chiếu cả shared_terms với đề xuất để bắt ID bị bỏ sót, tự mở cảnh, glossary-query và tra nguồn ngoài khi cần và được phép. Thiếu công cụ thì báo giới hạn, giữ nháp. Bỏ tra, bịa nguồn hoặc sai căn cứ thì trả NEEDS_FIX. Giữ cùng họ alias một người và chỉ kiểm lại họ đổi theo trần AGENTS.
- Ví dụ: đối chiếu chuỗi đa nghĩa như `火水` với cảnh mời rượu cụ thể, hoặc phân biệt hai tên cùng xuất hiện trong một cảnh với nghĩa phổ thông ở cảnh khác.
- Nếu hai phương án chỉ khác nhau về gu thẩm mỹ, **hỏi thẳng người dùng** thay vì gọi thêm AI.

### Bước 6 — Chống rơi kết quả ngay chỗ gom (`reduce-staging`) & giữ mạch cho `W3`
- Gom toàn bộ staging về một file đề xuất thống nhất bằng:
  ```text
  python -B nwu.py batch reduce-staging --novel demo --batch C1_5 --stage w2 --inputs <danh_sách_file_staging> --out <JSONL_trong_staging> --emit-2b-packs
  ```
  Đầu vào chuẩn thống nhất dùng các thao tác `op`: `new_term`, `adjust_master`, `watchlist`, cùng các trường `term_cn`, `proposed_target`, `variants`, `anchor_quote`, `chapters`, `evidence` và các điều kiện có ích (tool vẫn đọc được cách ghi cũ đã biết như `master_adjustment`, nhưng mọi vai trò mới đều dùng thống nhất `adjust_master`).
- **Dùng trực tiếp file JSONL đã gom làm đề xuất** — không tự dựng lại danh sách bằng tay. Xử lý cả trường thiếu và xung đột trong `resolve_first` trước khi trình. Ghi `canonical_id` cho `adjust_master` và `ordinary_senses_note` cho watchlist hoặc nhánh B/C. Đây là đề xuất. Sau khi duyệt, chuyển đủ ghi chú và điều kiện vào mục Master thích hợp.
- **Soát điểm có nguy cơ rơi trước khi trình chốt:** Đối chiếu tên xuất hiện ở **tiêu đề chương** (như `阿丑` ở tiêu đề chương hay tên đặc thù kiểu `玄冬林擒`), alias, tên lặp, cách gọi trái nhau và các ngoại lệ quan trọng với đầu ra. Không sinh sổ giải thích lý do cho mọi mục bị loại, và không coi mọi chuỗi vắng mặt là lỗi.
- **Giữ mạch cho W3.** Khi người cũ tái xuất, kể cả không có từ mới, đối chiếu CAST theo mốc và một cảnh tương đương trong Reader hiện hành đúng ấn bản nếu đoạn nối chưa đủ. Tách hai chiều xưng hô khỏi cách người kể gọi từng người. Ghi mốc đổi vai, ai đã biết bí mật, chuyển giọng công khai/riêng tư hoặc đổi tuyến ảnh hưởng chia khối ngay lúc đọc.
- Sau mỗi đợt miner, Main gộp ngay lưu ý có hệ quả vào mục **Quan hệ & ngôi kể đáng chú ý** trong nháp đề xuất W2 trên đĩa. Tiếp quản thì mở lại mục này. Giữ nguyên JSONL thuật ngữ, không thêm op hay tạo sổ riêng.
- Tại Gate W2 chỉ hiện bảng ngắn **Quan hệ | Cách dùng trong cảnh | Căn cứ/giới hạn** cho cặp mới, thiếu tiền lệ hoặc đổi mốc. Sau chốt, dùng `patch relation` cho từng chiều có căn cứ, giữ mốc cũ, nhóm chung điều kiện và phân biệt lời kể.

---

## 3. Ba nhánh nghĩa trong Master

| Nhánh | Tiêu chí | App phẳng (`BATCH_GLOSSARY.json`) | `MASTER_GLOSSARY.json` | Direct & W4 |
|---|---|---|---|---|
| **Nhánh A** *(Đơn nghĩa)* | Tên riêng, danh hiệu, thuật ngữ ít hoặc không va chạm từ thường. | Đưa ánh xạ rõ vào bảng. | Lưu tên chuẩn và phạm vi áp dụng. | Áp chuẩn theo ngữ cảnh. |
| **B** | `赤霄` thường là kiếm Xích Tiêu, đôi lúc là trời đỏ. | Chỉ đưa tên vào bảng khi ánh xạ dùng được trên đúng phạm vi, đưa điều kiện vào hướng dẫn. | Ghi nghĩa thường và dấu hiệu phân biệt trong `usage_note`. | Xét lại theo từng cảnh. |
| **C** | `银铃` thường là chuông bạc, đôi lúc là tên Ngân Linh. | Bỏ dạng ngắn, chỉ đưa cụm dài rõ nghĩa. | Giữ cả nghĩa và điều kiện trong `usage_note` cùng `senses`. | Gửi đủ các dạng kèm mốc. |

Mục riêng một chương chỉ có hiệu lực tại ấn bản và chương đã chốt. Với tên toàn truyện có ngoại lệ, giữ mặc định ở hai bên ngoại lệ. Khi hai tên cùng dùng trong dải, tách ghi chú có mốc khỏi bảng thay cứng. Giữ ID đồng âm riêng, kiểm `DUPLICATE_TARGET_WARNING` theo cảnh.

- **Chính sách zero-hit:** Mục trong `MASTER_GLOSSARY.json` không xuất hiện trong `SOURCE_CLEAN.txt` của lô thì giữ nguyên trong `MASTER_GLOSSARY.json` và bỏ khỏi `BATCH_GLOSSARY.json` của lô.
- **Soạn `STYLE.yaml` gọn, sạch:** Đúng 1 khóa gốc `translation: |-`, không khóa cấp 2, không metadata kỹ thuật. Chỉ đưa giọng kể, xưng hô có hướng theo cặp (`A <-> B` kèm mốc chuyển), chính sách khẩu ngữ/chửi thề (không đóng băng tiếng lóng thô vào `NEGATIVE_KEEP.jsonl`), lưu ý nhánh C hữu ích và vài ví dụ Trước -> Sau có tác dụng thật.

---

## 4. Một Quyết Định, Nhiều Cách Trình Bày & Điểm Chốt `W2`

Chỉ gộp source_variants khi cùng nghĩa và cùng cách dịch. Tách danh xưng cần đích khác theo cảnh.
Mỗi nghĩa đã duyệt dùng một cách dịch. Giữ căn cứ cũ còn đúng. Hết lời nhắc chưa đủ chứng minh đã tra. Giữ dấu / thuộc tên thật. Trong remark, thay đúng lời nhắc đã xử lý bằng nguồn kiểm lại được cho nghĩa này, căn cứ tác giả tự đặt hoặc lựa chọn đích danh. Giữ lore, mốc chương, tiểu sử và điều kiện còn hiệu lực. Để chứng cứ dài riêng. Khi lập patch và đọc lại terms sau WAL, đối chiếu mọi lựa chọn gán cho người dùng với lời chốt đúng từ. “OK chốt bảng” không xác minh nguồn hay từng từ.
### Trình đề xuất & chốt tự nhiên với người dùng
1. **Giữ một nguồn sự thật trong staging:** Dùng chính file JSONL đề xuất đã đối chiếu (và phần người dùng sửa) để dựng báo cáo Markdown, cập nhật project và chiếu sang đầu nhận dịch:
   ```text
   python -B nwu.py patch term --novel demo --add --source 阿宁 --target "A Ninh Nhi" --category entity.character
   ```
   Khi áp góp ý, tra **qa_id và nguồn nguyên văn** trong đúng gói. Nếu lệch, giữ riêng và đối lại thực thể theo nguồn và cảnh. Với sửa/nhập, xem cả bản Master đích. So hai trường trước khi ghép usage_note, viết đủ ý, bỏ nhật ký và không cắt theo độ dài. Thử thay từng biến thể trong câu thật.

   Delta ≤ 1. Gửi QA độc lập đúng các hàng đổi đã chuyển sang payload sắp ghi của **mọi gói**, kèm hàng bỏ/nhập và căn cứ trung lập. Chia theo tải trong cùng vòng, kể cả gói phụ.

   Sau khi chốt nhiều mục, lọc trên dữ liệu đã gom. Chỉ đưa quyết định đã duyệt vào `patch term --novel demo --patch-file <tệp.jsonl>`. Mỗi dòng dùng `op` là `add` hoặc `update`, đổi `term_cn` thành `source`, `proposed_target` thành `target`. Ví dụ `{"op":"update","source":"阿宁","target":"A Ninh","from_chapter":101}`. Nếu ghi `source_variants`, giữ đủ cả biến thể cũ còn đúng. Không lấy chương tìm thấy làm mốc đổi tên. Giữ câu hỏi chưa rõ trong nháp.
2. **Trước khi chốt phải ghi rõ đây là đề xuất:**
   - Hiển thị đủ mọi mục mới — **kể cả nghĩa mới có điều kiện không thành hàng trong app phẳng** — mỗi mục một chỗ, gom theo nhóm dễ tra. Bảng dài gửi thành tệp có liên kết, trong chat tập trung vào thay đổi đáng kể và lựa chọn còn mở.
   - Tách riêng các thay đổi đối với mục cũ có hệ quả lớn và các mục đa nghĩa/khó quyết.
- Trong chat, nêu một câu thật theo cảnh cho mỗi lựa chọn còn mở, giải nghĩa ngắn và đề xuất cách dịch. Gọi tên sự khác biệt về nghĩa bằng lời thường, giữ nhãn nhánh và lệnh ở phần tự kiểm. Với thuật ngữ thế giới truyện còn lưỡng lự về sắc thái, đặt cách gọi Hán–Việt cạnh cách thuần Việt nếu cả hai đều khả thi, rồi giải thích ngắn vì sao chọn. Bỏ qua tên người, phiên âm Latin và tên đã chốt.
   - Mở kiểm bản Markdown đã xuất ở đúng nơi giao để chắc chắn không chép thiếu mục nguồn/biến thể/đích so với file đề xuất (tránh lỗi hàng chục mục có trong đề xuất nhưng mất dấu khi dựng Markdown). **Không** tạo file manifest kèm theo chỉ để xác nhận đã render.
3. **Chốt tự nhiên:** Khi người dùng chốt nguyên bảng đề xuất, dùng luôn bảng đó và xác nhận ngay trong trao đổi. Nếu người dùng sửa bất kỳ mục nào, cập nhật đầy đủ vào dữ liệu đã chốt và tính lại các phần phụ thuộc (cụm dài, alias, brief, điều kiện).

### Chiếu xuống 4 đầu nhận sau khi chốt

| Đầu nhận | Nội dung và cách cấp |
|---|---|
| **Project** | `MASTER_GLOSSARY.json` giữ tên, biến thể, mốc, nghĩa, khóa và `voice`. `CAST_RELATIONS.json` giữ chiều xưng gọi. `CANON_STYLE.md` giữ nguyên tắc và ví dụ. Lore dẫn ID. |
| **Lane A · App phẳng** | Dùng `integrity project-w2-delivery` và kiểm bằng `verify-w2-delivery` (gộp cả kiểm gói ZIP thật khi giao TBL dạng ZIP). A ánh xạ rõ; B chỉ dùng tên chính nếu an toàn, kèm điều kiện; C tránh thay dạng ngắn va chạm, ưu tiên cụm rõ; tận dụng kênh style app hiểu; chuyển phần không biểu diễn được kèm câu và điều kiện sang W4. **CAST** xuất đúng nhân vật thật trong cảnh — không dựng tên thừa từ chuỗi con (kiểu `Manmon` nằm trong `Akmanmon`), không loại nhân vật trùng nghĩa thường (kiểu `Tiêu`) hay thiếu giới tính, và không cắt mất người nói vì giới hạn số mục. |
| **Lane B · Direct** | Master v2 dùng `python -B nwu.py integrity verify-w2-delivery --novel N --batch B` sau khi người dùng chốt và Main ghi đúng quyết định. Kiểm nguồn, ấn bản, nợ và điều kiện trước W3, không tạo bản giao ngoài cho Direct. `batch w3-next` tạo `brief_<sha16>.md` từ canon và mẫu, đưa mục và cặp theo chương vào input. Mở gói thật để so nghĩa B/C, ngoại lệ và CAST. Khi chuyển máy chỉ giao phần nơi nhận còn thiếu. |
| **W4 (song ngữ & độc lập)** | Tìm theo cảnh nguồn và cả hai vế đích. Mang theo nghĩa trái, guard, ghi chú hữu ích, mốc chuyển, cảnh báo app và thuật ngữ tạm liên quan; thu gọn phần lặp khi hiển thị; cho phép tra sâu ngoài lát cắt. Không gửi lời biện hộ của người sửa cho người soát độc lập. |

### External apps

Mọi gói có SOURCE_CLEAN.txt. Ba app sau có TRANSLATOR_BRIEF.md để đọc, chỉ đưa giọng đã duyệt vào app. Bỏ qua bảng rỗng. Rà hậu thay toàn cục và dòng bị cảnh báo trước khi bật.
| App | Tệp và khóa | Giọng |
|---|---|---|
| TBL | BATCH_GLOSSARY.json: name, source_lang, target_lang, terms[] (category, source, target, gender?) | STYLE.yaml → translation |
| AiNiee | prompt_dictionary.json (src,dst,info), exclusion_list.json (markers,info), pre_translation.json & post_translation.json (src,dst,info?) | Writing Style |
| LinguaGacha | glossary.json (src,dst,info,regex=false,case_sensitive=true), text_preserve.json (src: JS regex giu,info) | Giữ chỉ dẫn nền khi bật prompt riêng. Bảo vệ chữ chọn custom trong app, không phân biệt hoa thường |
| GalTransl | gt_input: TXT. GPT字典.txt (source TAB target TAB note), preDict.txt & postDict.txt (source TAB target) | translation_guideline.md (dự án), giữ Basic.md |

Nếu app đổi hoặc nhập rỗng, kiểm đúng bảng đã bật và một hàng thật theo mẫu hoặc tài liệu đúng bản. Đúng định dạng thì sửa cách nạp. Nếu chỉ thiếu/đổi một tệp phụ nhập rời, giữ gói chính, giao riêng tệp đã so mẫu ngoài deliveries và ZIP, nói rõ ngoài verify. Nếu bắt buộc đóng chung mà chưa hỗ trợ, báo giới hạn. Không sửa Core.

Khi một bảng phẳng là đủ, trước RAW0 giữ phần đã dịch, nếu cần chuyển thì chạy batch switch-w3-lane --novel ID --batch B --lane external_adapter --adapter custom. Lệnh chỉ đổi lô này. W2 tạo hoặc dùng lại novels/<id>/custom_adapter.json theo mẫu (format csv/tsv/json_array, filename, columns gồm header và field ánh xạ đủ source,target, giữ include_style_md=true). Xuất vào thư mục mới, so tên, UTF-8, cột, dấu phân cách, một hàng khó và giọng trước verify. Trên Drive đồng bộ cấu hình riêng cùng truyện theo quyền. Đã gắn RAW0 thì giữ nguyên, chỉ áp cho lô sau.

### Kiểm tra thực tế tại đầu nhận
- Ở lần cấp đầu tiên của truyện, khi đổi lựa chọn hoặc khi đổi lane dịch, **mở thẳng đầu ra liên quan để nhìn bằng mắt thứ người dịch/người soát thực sự nhận được** — kiểm tra nghĩa và điều kiện (kể cả dạng C, alias, thay đổi mới trong `CANON_STYLE.md`) đã thực sự đi tới câu dịch hoặc điểm soát hay chưa, thay vì suy đoán từ số lượng mục.
- Giữ nguyên văn dạng chữ nguồn (không đồng loạt gộp hoa/thường, không tự chuẩn hóa NFKC hay đưa từ về gốc); chỉ dùng tìm gần đúng để gợi ý và mở cảnh khi nhập nhằng.
- Bàn giao sang [W3_DIRECT.md](W3_DIRECT.md) (cho cả hướng dẫn giao app ngoài Lane A và dịch trực tiếp Lane B), giữ trạng thái rõ ràng: gói đã sẵn sàng chưa có nghĩa là đã import vào app ngoài.

Main chuyển đề xuất phẳng new_term → add, adjust_master → update sau khi đối chiếu nguồn. Kiểm lại 0-hit với bí danh và ấn bản, tên IP chưa chắc thì để tra, chưa approved. category bắt đầu bằng entity., lore., mechanic., object., media., language. hoặc ui. Ghi gender theo căn cứ, chưa biết thì bỏ trường. 
`patch term --patch-file` (JSONL)
```jsonl
{"op":"add","source":"雨木","target":"Amaki","category":"entity.character"}
{"op":"update","canonical_id":"T1","source_variants":["雨木君"]}
```

Chốt ở Gate W2 cách dịch tiếp theo, dịch trực tiếp hay qua ứng dụng ngoài. Nhắc lựa chọn hiện hành và chỉ hỏi nếu chưa rõ.

Alias mới phải có hit thật, đồng nghĩa và cùng cách dịch. Giữ biến thể cũ đúng dù vắng ở lô này. Tách kính ngữ, chức vụ, đời máy và tên rút gọn khi khác cách dùng. Trình mục cũ thay đổi trước. Chỉ khi đích cũ hết hiệu lực mới bắt buộc deprecated_targets (stale_target, replacement). Dùng uses cho mốc còn đúng. Remark một câu sạch. Chốt rồi mới ghi add/update. Kết thúc W2, khuyên mở phiên W3 mới, không chạy batch close.

Trước khi giao Lane A, kiểm `# CAST & RELATIONS` theo cảnh và file ứng dụng thực nhận, gồm giới tính, giọng, biệt danh và cặp còn thiếu. Kiểm cột info của custom, chỉ bỏ phần lặp thật. Giữ điều kiện, người vắng tên và vai đang có hiệu lực, không kể trước mốc sau.

Trước khi nén ngữ cảnh, ghi câu hỏi mở theo chương, cảnh, lựa chọn và trạng thái vào nháp hiện có hoặc một ghi chú staging nếu thiếu. Khi tiếp quản, đối chiếu từng mục đến khi giải quyết hoặc hỏi.

Khi chuyển giữ mốc, trích dẫn và nợ có bằng chứng. Kiểm warning_count và liên đới. Đối chiếu từng legacy_verify_ids trước khi chốt.

2A đọc trọn lát cả tiêu đề và legacy_verify_ids, không tra web. Ghi nghĩa, vị trí, biến thể và needs_research cho cả tên hiếm có rủi ro. Main gom bằng reduce-staging theo ID, nghĩa và ấn bản, số hàng trong rows_file tính từ 1, research_packs chỉ tham chiếu hàng theo gốc. Không nhập hai người trùng tên. 2B mỗi gốc giao một đầu xác minh mọi nghi vấn, ưu tiên cộng đồng đích rồi đối chiếu nguyên ngữ, nguồn chính thức và ngữ cảnh. Không có nợ thì bỏ 2B. Dùng `reduce-staging --emit-2b-packs` với đường dẫn đích trong staging, mỗi gói tối đa 65 gốc. Dò từng tham chiếu về cảnh gốc. QA nhắm 120, tối đa 150 mục trung lập mỗi gói, giảm khi dài. Giữ nguồn và điều kiện, bỏ lời bênh vực. Trong variants chỉ giữ biến thể có thật ở nguồn. Trang chủ hoặc liên kết chuyển hướng chưa mở chưa đủ xác minh tên. Đối chiếu đúng mục hoặc giữ nghi vấn.
QA chính chia theo tải, kiểm cả nợ cũ, đích trái ghi chú và mọi B/C có hiệu lực trước bàn giao. Lô lớn thu stdout patch term theo byte một lần, xem hết warnings và related theo cặp ID, so terms đọc lại theo nhóm. Không chạy lại lệnh ghi khi hiển thị bị cắt.

### Ví dụ phân biệt trong cảnh

1. **Không tách từ khỏi cảnh hội thoại:**
   - Đọc cả đoạn xung quanh trước khi chốt một thuật ngữ: kiểm tra cụm dài hơn, alias, cách dùng như từ phổ thông ở câu trước, và ai là người đầu tiên dùng cách gọi đó.
   - Ví dụ: cùng một từ chỉ ánh sáng/ngọn đèn có thể vừa là đèn hiệu bến cảng vừa là đèn lồng cầm tay; trong truyện hai anh em thay phiên gác đêm, cụm "giữ đèn" có thể mang nghĩa nhận ca trực gắn với lời hứa với mẹ — hãy đưa manh mối phân xử đó cho người dịch thay vì chỉ ghi một từ dịch trần trụi.
2. **Phân biệt hai chiều xưng hô và lời người kể:**
   - Quan hệ có thể ngang hàng nhưng đại từ xưng hô vẫn bất đối xứng (`A -> B` khác `B -> A`).
   - Phân biệt cách nhân vật gọi nhau nơi công khai với lời người kể: ghi rõ *"Tại nhà ga, Lâm gọi Trần là trưởng ga"* thay vì tự suy tuổi tác của Trần hay ép lời người kể gọi theo cách đó.
   - Khi gặp mốc thay vai, đổi danh tính hoặc người ngoài rời khỏi phòng khiến cách gọi chuyển từ công khai sang thân mật, ghi rõ **mốc chương và hoàn cảnh** vào `CAST_RELATIONS.json` để người dịch `W3` nắm mạch và không để lộ bí mật trước cảnh.

- Ví dụ khi nguồn có cả `玄铁` (*Huyền Thiết*, vật liệu) và `玄铁重剑` (*Trọng Kiếm Huyền Thiết*, vũ khí): đăng ký cả hai mục rõ ràng để cụm dài được đối chiếu trước, tránh ghép máy móc ngược trật tự danh từ tiếng Việt.

### `STYLE.yaml` 1 khóa cho TBL
Đúng **1 khóa cấp 1 (`translation: |-`)**, **0 khóa cấp 2**, **không chứa** mã hash, mã lỗi nội bộ, nhật ký thay đổi hay đường dẫn file.

```yaml
translation: |-
  Giọng kể & sắc thái:
  - Giữ tiếng Việt tự nhiên, thoát cú pháp convert trong hội thoại đời thường.
  - Giữ sắc thái Hán–Việt trang trọng cho danh hiệu, chiêu thức, nghi thức cổ điển.

  Xưng hô có hướng:
  - Bối cảnh tông môn: hậu bối gọi "đệ tử / vãn bối - sư phụ / tiền bối"; đời thường trong làng: "con - chú / bác".
  - Nơi công khai dùng chức danh; khi chỉ còn người nhà mới chuyển sang cách gọi thân mật (không đổi sớm trước mốc cảnh).

  Khẩu ngữ & chửi thề:
  - Dịch đúng sắc thái và cường độ theo tông truyện; không để nguyên tiếng lóng/từ viết tắt tiếng Trung chưa dịch.

  Đa nghĩa cần chú ý (Nhánh C):
  - "银铃": dịch "Ngân Linh" khi là tên người; dịch "chuông bạc" khi chỉ đồ vật.

  Ví dụ Trước -> Sau:
  - Gốc: "他眼中闪过一丝寒芒。" -> Tránh: "Trong mắt hắn lóe qua một sợi hàn mang." -> Dùng: "Ánh mắt hắn thoáng lóe lên tia lạnh lẽo."
  - Gốc: "青云剑宗长老" -> Tránh: "Trưởng lão tông kiếm mây xanh" -> Dùng: "Trưởng lão Thanh Vân Kiếm Tông"
```
