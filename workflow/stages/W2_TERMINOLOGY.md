# Quy Trình Giai Đoạn `W2` — Từ Câu Nguồn Đến Quyết Định & Đầu Nhận Direct

Trước đề xuất đầu tiên, Main đọc Canon hiện hành và phần nghề về tên, đa nghĩa, Hán–Việt, xưng hô và ngoại lệ. Trước khi phân loại, 2A đọc mục tên, đa nghĩa và xưng hô. 2B thuần tra cứu được miễn. Khi đề xuất đích, 2B đọc mục liên quan và quy ước Main cấp.

Chỉ gắn `needs_research=true` khi nguồn công khai có thể đổi đích. Ghi rõ điểm chưa chắc về IP ngoài (Diablo, WoW), điển cố, tên ngoại lai có gốc thật, tiếng lóng, ẩn dụ có điển gốc, meme hay chơi chữ. Tên tác giả tự đặt thì giải từ cảnh. Dùng `senses[]` cho từng nghĩa riêng; ghi điều kiện và dấu hiệu phân biệt B/C trong `usage_note`. Không chép lặp vào `remark`.

Independent QA · `workflow/subagents/independent-qa-reviewer.md` (mục `W2`). Mặc định **mid-tier High**, một lượt theo rủi ro (chia theo tải trong trần AGENTS). Miễn lô không đổi không nợ và mục nhánh A mới thực sự đã xác minh, không va chạm, không chạm Master cũ hay CAST. Kiểm B/C, đổi mục cũ, mọi cạnh quan hệ mới/đổi, tên chưa chắc, `risky_old_hits` và mọi gói phụ. Không Delta mặc định. Lệch ID xử bằng máy; quyết định nghĩa còn tranh chấp phân xử trước chốt W2. Chỉ lưu remark nghiệp vụ trung lập (chặn ghi biên bản audit vào remark mới).

`python -B nwu.py patch term --novel demo --add --source 阿宁 --target "A Ninh Nhi" --category entity.character`

`W2` khai thác thuật ngữ, quan hệ xưng hô, giọng văn và ngoại lệ trực tiếp từ nguồn đã chốt ở `W1`, trình bày minh bạch để người dùng quyết định, rồi đưa đúng tri thức hiệu lực tới Project, Direct (`agent_direct`) và `W4` qua một phép chiếu dùng chung.

- **Vai trò & công cụ:** [w2-glossary-miner.md](../subagents/w2-glossary-miner.md); `slice-window --mode w2-source`, `glossary-query`, `term-locus-delta`, `reduce-staging --emit-2b-packs`, `patch term`, `patch relation`, `integrity verify-w2-delivery`.
- **Quy mô & Zero-Shell:** Main xử lý trực tiếp `<=30k` ký tự nguồn. Miner **2A** đọc độc lập `30–45k`/lát (**Zero-Shell**, không shell, không web, không sửa nguồn; Main bật ghi và giao riêng 1 tệp staging/người + tóm tắt `<=5` dòng để tránh cắt tin dài; nếu chỉ đọc, chia tin, nêu đủ phát hiện và khoảng chưa đọc). Gom qua `reduce-staging --emit-2b-packs` (~40 gốc / ~35 KB byte thực) rồi **2B** tra web công khai khi cần (`<=20` gốc Main, `21–65` một người, `>65` chia theo nhóm nghĩa; không nợ thì bỏ 2B). Mở phiên mới cho mỗi lát nặng 2A/2B và QA độc lập. Nếu host chưa nạp đủ role/craft, Main cấp đường dẫn thẻ vai và mục nghề cần dùng.
- **Đọc `read_parts`:** Ưu tiên `read_parts` (mặc định không xuất JSON toàn văn song song); mở cùng lượt các phần vừa tải nếu host cho phép, đọc đủ theo thứ tự và tiếp đúng đoạn bị cắt. Chỉ tra `window.json` khi bật `--debug-json` hoặc nghi lệch (trong đó số trong `terms` là chỉ mục từ 0 vào `shared_terms`).
- **Master v2 & nối từ v1:** Master v2 giữ quyết định đang dùng (`approved` cho A, `branch_b_watchlist` cho B, `branch_c_watchlist` cho C, kèm `usage_note` trọn nghĩa, `senses`, điều kiện và mốc). Chỉ khi đọc lại v1 mới có `w4_watchlist` (vắng khác `[]` đã xóa); với v2 bỏ qua watch của lô và `staging/w2_decisions.json`, giữ snapshot và mọi gói đã ghim. Tiếp tục W2 trên Master v1 xem [UPGRADE.md](../../UPGRADE.md) (chỉ hỏi 1 lần nếu chưa có lựa chọn); Master v2 thiếu `CAST_RELATIONS.json` phải dừng ghi.

---

## 1. Mục Tiêu & Điều Cấm

**Mục tiêu:** Mọi quyết định về tên riêng, đa nghĩa, xưng hô, giọng và ngoại lệ đều đi từ câu nguồn thật và thực sự tới đúng đầu nhận (Project, Direct, W4).

**Điều cấm tuyệt đối:**
- **Không** để từ lặp kẹt vô hạn ở pending — định tuyến rõ qua 3 nhánh (`A / B / C`).
- **Không** ghi biên bản audit, mã hash, mã lỗi, nhật ký thay đổi hay đường dẫn hệ thống vào `remark` mới hoặc `CANON_STYLE.md`.
- **Không** tự ghi đè mục người dùng đã chốt, không tự đổi nhánh `B` thành `C` để tắt cảnh báo, không dựng nghĩa giả để điền đủ mảng, không lưu metadata QA vào Master, không tạo hợp đồng trung gian hay thư mục giao ngoài cho Direct.
- **Không** gửi đoạn văn bản thảo riêng của truyện lên công cụ tìm kiếm công khai hoặc dịch vụ ngoài khi chưa có đồng ý rõ cho bộ truyện đó.

---

## 2. Nghiên Cứu Trước, Chuẩn Hóa Sau

### Bước 1 — Đọc đủ dải đã chốt (kể cả tiêu đề)
- Mở đoạn nối của Reader đúng ấn bản (kể cả vai người nói vừa đổi); với truyện mới hoàn toàn (`MASTER_GLOSSARY.json` rỗng), đi thẳng từ `SOURCE_CLEAN.txt`.
- Dùng `slice-window --mode w2-source`, `glossary-query` và chỉ tạo `pending-terms` khi có người rà ứng viên. Mô hình **phải thấy nguyên câu và người nói** kể cả khi câu không khớp sẵn glossary; tiêu đề, regex và kết quả gom chỉ là gợi ý. Chưa đọc hết thì báo đúng phần thiếu và nối từ đó.
- 2A đọc độc lập trọn lát gồm tiêu đề và `legacy_verify_ids` (**Zero-Shell**, không web), ghi nghĩa, vị trí, biến thể và `needs_research` (`true` hoặc `false`) kể cả với tên hiếm có rủi ro. Main dùng cửa sổ gốc và kết quả Miner để phân xử xung đột và kiểm mục rơi (không đọc lại cả lát); tra phần phân biệt nghĩa trong [cẩm nang Trung–Việt](../craft/zh-vi-craft.md) và preset thể loại khi gặp tuyến mới, kiểm điều kiện trên nguồn thật. 2A chỉ mở `CANON_STYLE.md` khi gói thiếu quy ước cần dùng. Trả nghi vấn nguồn về ghi chú W1 kèm vị trí trước khi dịch. Nếu được ghi, mỗi 2A ghi một JSONL staging. Main đọc kết quả `reduce-staging` và đối chiếu nguồn trước khi lập các nghĩa trong Master. Chỉ chốt B/C khi có chứng cứ đa nghĩa. QA nhận lát theo ID và cảnh gồm hàng sắp ghi, va chạm, mốc, ngoại lệ và hai đầu CAST. Main chạy `glossary-query` theo nhóm, kiểm đúng ID cả khi khớp gần, theo cursor/SHA tới đủ. Main tra mục thiếu. Tách ví dụ đọc khỏi quyết định khóa. `risky_old_hits` là diện cần xem. Đối chiếu từng `legacy_verify_ids` còn nợ. Gói chỉ nhúng danh sách có mục, stdout có thể trả `[]`. Tìm cả biến thể không phân biệt hoa thường rồi kiểm mặt chữ, nghĩa và mốc.
- Trong mỗi gói `--emit-2b-packs`, `needs_research_rows` chỉ các dòng cần tra web. Các dòng còn lại chỉ thiếu đích. Tính tải 2B theo số gốc thực cần tra web. Cần tra khi dữ kiện công khai có thể đổi nghĩa, giọng, đích bị châm chọc hoặc câu đáp. Tận dụng căn cứ còn đúng ấn bản. Mỗi gốc một đầu tra. Chỉ dùng từ khóa công khai. Đọc bài gốc đúng thời, đối chiếu cả cảnh. Không gửi bản thảo riêng. Không dựa vào trích đoạn tìm kiếm. Nếu chưa xác minh được, nêu điều chưa rõ và ảnh hưởng.
- Tại Gate báo số mục QA đã kiểm, số gốc đã tra và chưa tra, kết luận thật của QA bằng lời thường. Sau `patch term`, đọc lại ID vừa đổi, cả `remark` và `usage_note`, hai đầu CAST. Quét không phân biệt hoa thường để tìm sót rồi so chính xác từng chữ hoa thường với đích đã chốt.

### Bước 2 — Ghi tại chỗ, gom thực thể & đối chiếu IP
- Với cụm ghép hay đề xuất sửa mục cũ, Main xem từ trong cửa sổ rồi tra **gốc tên/bí danh** bằng `glossary-query` theo chương và ấn bản (tra cả cụm có thể sót gốc). Đọc `remark`, `usage_note`, `senses` và điều kiện của đúng mục, đối chiếu cảnh và `CANON_STYLE.md`; không gộp chỉ vì trùng chữ. Khi tiếp quản có xung đột, so vài cảnh cùng điều kiện thay vì lấy số đông.
- Ghi ngay dạng gặp, biến thể (`variants`), nghĩa đang dùng, đề xuất (`proposed_target`) và điểm phân biệt; gom các dạng cùng một thực thể để tra một lần. Tách rạch ròi: tên thật, chức danh/vai, biệt hiệu, kẻ mạo danh, người/vật trùng tên, tên chế nhại và nghĩa phổ thông. Danh nhân chỉ được nhắc dùng `entity.historical_ref`, điển tích dùng `lore.culture`; giữ người thật sự tham gia cảnh trong dàn nhân vật.
- Theo dõi đầy đủ **hai chiều xưng hô** (`A -> B` ≠ `B -> A`), tự xưng, lời trích, điểm chuyển vai và mốc thời gian; so cùng chiều trước/sau điểm chuyển. Đổi giọng có thể chỉ cần đổi nhịp câu hay cách gọi; giữ đúng mốc khi nhân vật thật sự đổi xưng hô. Để trống điều chưa biết (như `gender` chưa có căn cứ) thay vì đoán. Giữ mục ảnh hưởng cốt truyện/nhân vật dù chỉ xuất hiện 1 lần; bỏ cụm không có giá trị lặp nếu xử lý tại cảnh là đủ.
- **Tra cứu 2B & IP:** Khi cần nguồn ngoài, 2B (hoặc Main) giao một đầu xác minh mỗi gốc bằng truy vấn công khai ngắn — **không xin phép từng từ**, không đưa bản thảo riêng lên mạng; ưu tiên cộng đồng đích rồi đối chiếu nguyên ngữ, nguồn chính thức và ngữ cảnh (xác định đúng tác phẩm, loại thực thể, phiên bản, ngôn ngữ đích; ví dụ tên ca khúc khác tên tổ chức dù gần giống nhau). Canon tham chiếu không tự xóa trò nhại có chủ đích hoặc lựa chọn đã chốt của người dùng. Trang chủ hay liên kết chuyển hướng chưa mở chưa đủ xác minh; thiếu căn cứ thì ghi rõ chưa kiểm/tạm đề xuất, không gán cờ xác minh giả. Báo người dùng phần chưa xác minh nếu thiếu công cụ/quyền.

### Bước 3 — Đổi gốc, soát `risky_old_hits` & vệ sinh biến thể
- Khi sửa/đổi gốc mục cũ, gom **`risky_old_hits`** từ mọi mục thực sự có hiệu lực: biến thể, nợ cũ, bí danh lẫn danh từ thường, mục con nuốt cụm dài, nghĩa theo mốc và hình thức tương đương chưa khớp (không phụ thuộc tổng số mục Master). Quy tắc biên từ/chữ/ruby theo cặp nằm ở craft/preset (không dùng `\b` hay so chuỗi con chung). Mở tiếp trang kết quả tìm kiếm nếu còn phần trùng — không lấy trang đầu làm tổng.
- `longest-match` chỉ định vị chỗ cần xem, **không tự phân xử nghĩa**. Giữ nguyên `canonical_id` khi chỉ đổi phạm vi cùng thực thể.
- **Chỉ gom vào `variants` những dạng thực sự thuộc cùng một thực thể** và cùng nghĩa/cách dịch; không bao giờ gộp hai nhân vật, kỹ năng hay địa danh khác nhau vào cùng một hàng. Chỉ giữ biến thể có thật ở nguồn; giữ biến thể cũ đúng dù vắng ở lô này; tách địa chỉ khỏi tên phố, kính ngữ, chức vụ, đời máy và tên rút gọn khi khác cách dùng.

### Bước 4 — Gom đề xuất (`reduce-staging`), giữ mạch `W3` & QA rủi ro
- Gom staging về một file JSONL đề xuất thống nhất:
  ```text
  python -B nwu.py batch reduce-staging --novel demo --batch C1_5 --stage w2 --inputs <danh_sách_file_staging> --out <JSONL_trong_staging> --emit-2b-packs
  ```
  Dùng `op`: `new_term`, `adjust_master`, `watchlist` (tool vẫn đọc `master_adjustment` cũ) cùng `term_cn`, `proposed_target`, `variants`, `anchor_quote`, `chapters`, `evidence`, `canonical_id` (cho `adjust_master`), `ordinary_senses_note` (cho B/C). Với `--emit-2b-packs`, gói chia theo byte thực (~40 gốc / ~35 KB; gốc dài có thể nhiều phần giữ đủ chứng cứ, mang tên khóa liên quan để khỏi tra lại); số hàng trong `rows_file` tính từ 1, `research_packs` tham chiếu hàng theo gốc; gom theo `(pack, qa_id)`, ID, nghĩa và ấn bản, không nhập hai người trùng tên. Với gói 2B hay QA lớn, mở theo khoảng dòng liên tiếp trọn hàng đến hết.
  `reduce-staging` chuẩn hóa `term_source/term_cn → source`, `proposed_target → target`, `variants → source_variants` và cấp `qa_id` còn thiếu. Nhận diện bằng `(pack, qa_id)`. Khi ghi, đối chiếu thêm `source` gốc. Không nhập khác nghĩa hoặc mốc. Chỉ Main chuyển đề xuất đã duyệt sang add/update. Không ghi `watchlist` vào Master.
- **Dùng trực tiếp JSONL đã gom làm đề xuất** — không dựng lại danh sách bằng tay. Xử lý trường thiếu, `resolve_first`, `needs_research` và đối chiếu từng `legacy_verify_ids` trước khi trình. Nếu nhãn ghép bằng `/` vắng nhưng từng vế có trong nguồn, tách cách gọi khác nghĩa hoặc dùng biến thể khi cùng nghĩa (giữ dấu `/` thuộc tên thật). Main có thể dùng script gom nhiều tệp trên đĩa. Giữ `--proposal`, ID và quyết định gộp/loại. Xét từng đề xuất.
- **Soát điểm dễ rơi:** Đối chiếu tên ở **tiêu đề chương**, alias, tên lặp, cách gọi trái nhau và ngoại lệ quan trọng với đầu ra (không lập sổ giải thích mọi mục bị loại, không coi mọi chuỗi vắng là lỗi).
- **Giữ mạch cho `W3`:** Khi người cũ tái xuất (kể cả không có từ mới), đối chiếu CAST theo mốc và một cảnh tương đương trong Reader hiện hành đúng ấn bản nếu đoạn nối chưa đủ. Tách hai chiều xưng hô khỏi cách người kể gọi; ghi mốc đổi vai, ai biết bí mật, chuyển giọng công khai/riêng tư hoặc đổi tuyến ngay lúc đọc. Sau mỗi đợt miner, Main gộp lưu ý có hệ quả vào mục **Quan hệ & ngôi kể đáng chú ý** trong nháp đề xuất W2 trên đĩa (tiếp quản mở lại mục này; giữ nguyên JSONL thuật ngữ, không thêm op/sổ riêng). Khi giao `W3`, chuyển đúng khối lời báo nghỉ ngoài truyện, câu neo ảnh, tên chuỗi nhiều phần và quy ước nhấn giọng chữ thuần.
- **Kiểm độc lập theo rủi ro trước Gate:** Giao các phần độc lập theo tải (mid-tier High, mục `W2` trong [independent-qa-reviewer.md](../subagents/independent-qa-reviewer.md)) cửa sổ `w2-source` gốc, CAST theo mốc, đề xuất theo `(pack, qa_id)`, ID, thẻ vai, tọa độ, nghĩa và phạm vi — không kèm biện hộ. Đối `shared_terms`, kiểm B/C có hệ quả, đổi cũ, nợ cũ, đích trái ghi chú, cạnh CAST mới/đổi và ID cũ tái dùng (tra tên hai đầu theo vai), tên chưa chắc, `risky_old_hits` và gói phụ; tách thêm/sửa, nêu cách đối chiếu, số gửi vs cần kiểm và phần thực kiểm; thiếu công cụ báo giới hạn, giữ nháp; bỏ tra/bịa nguồn/sai căn cứ trả `NEEDS_FIX`. Khác biệt thuần gu hỏi thẳng người dùng.

---

## 3. Ba Nhánh Nghĩa & Một Phép Chiếu Dùng Chung

| Nhánh | Tiêu chí | `MASTER_GLOSSARY.json` (Master v2) | Direct & W4 (phép chiếu dùng chung) |
|---|---|---|---|
| **Nhánh A** *(Đơn nghĩa)* | Tên riêng, danh hiệu, thuật ngữ ít/không va chạm từ thường (`approved`). | Lưu tên chuẩn và phạm vi áp dụng. | Áp chuẩn theo ngữ cảnh. |
| **Nhánh B** | `赤霄` thường là kiếm Xích Tiêu, đôi lúc là trời đỏ (`branch_b_watchlist`). | Ghi nghĩa thường và dấu hiệu phân biệt trong `usage_note`. | Cấp tên chính kèm điều kiện; xét lại theo cảnh. |
| **Nhánh C** | `银铃` thường là chuông bạc, đôi lúc là tên Ngân Linh (`branch_c_watchlist`). | Ghi từng nghĩa vào `senses[]`. Ghi cách phân biệt trong `usage_note`. | Gửi đủ các dạng kèm mốc, tránh ép dạng ngắn. |

Ví dụ cập nhật mục `Ảnh` bằng một dòng JSONL:
```json
{"op":"update","canonical_id":"EXAMPLE","source":"影","decision_status":"branch_c_watchlist","usage_note":"Ảnh khi gọi nhân vật, bóng khi chỉ bóng cây.","senses":[{"sense_id":"name","usage_type":"proper","meaning":"Ảnh"},{"sense_id":"shadow","usage_type":"ordinary","meaning":"bóng cây"}]}
```

- **Phạm vi, đồng âm & zero-hit:** Mục riêng một chương chỉ hiệu lực tại ấn bản và chương đó; tên toàn truyện có ngoại lệ giữ mặc định hai bên ngoại lệ; giữ ID đồng âm riêng và kiểm `DUPLICATE_TARGET_WARNING` theo cảnh. Mục 0-hit trong `SOURCE_CLEAN.txt` của lô giữ nguyên trong Master và không chiếu vào gói lô.
- **Một phép chiếu dùng chung (W2, Direct, W4):** Bỏ việc `linked` tự mang hết remark và bỏ ngưỡng `len(data)<=4096` tự cấp mọi cạnh hiệu lực. Chọn theo ấn bản/mốc, dấu hiệu cảnh, đuôi trước, hai đầu, narrator, pin còn hạn, aliases và `uses`; giữ nghĩa, cách dùng B/C, khóa, xưng hô, giọng, ngoại lệ, nợ chưa giải quyết và lịch sử tên. Lọc nhật ký thuần ở **bản cấp cho worker** (không sửa Master cũ; ghi chú trộn điều kiện nghề với nhật ký phải giữ điều kiện). Đọc Master/CAST một lần trong mỗi lệnh.

---

## 4. Điểm Chốt `W2`, Ghi Chuẩn & Chiếu Xuống 3 Đầu Nhận

### Trình đề xuất & chốt với người dùng
1. **Ghi rõ đây là đề xuất trước khi chốt:**
   - Theo cách xưng hô người dùng đã chọn. Trình mục cũ đổi trước, mỗi mục mới một lần. Một mục nói thẳng, bảng dài gửi link (cả tệp cũng bỏ mã nội bộ), chat nêu thay đổi lớn và câu hỏi. Bảng **Quan hệ | Cách dùng trong cảnh | Căn cứ/giới hạn** chỉ cho cặp mới, thiếu tiền lệ hoặc đổi mốc.
   - Trong chat, nêu một câu thật theo cảnh cho mỗi lựa chọn mở, giải nghĩa ngắn và đề xuất cách dịch bằng lời thường (giữ nhãn nhánh/lệnh ở phần tự kiểm). Với thuật ngữ thế giới còn lưỡng lự sắc thái, đặt cách gọi Hán–Việt cạnh thuần Việt nếu cả hai đều khả thi và giải thích ngắn (bỏ qua tên người, phiên âm Latin và tên đã chốt).
   - Mở kiểm bản Markdown đã xuất để chắc không rơi mục nguồn/biến thể/đích so với file đề xuất (không tạo file manifest kèm theo).
2. **Chốt tự nhiên & ghi ngắn gọn:**
   - Chốt bảng thì áp ngay, không hỏi lại. Sửa thì tính lại cụm dài, alias, brief, điều kiện. Khi lập patch và đọc lại `terms` sau WAL, so từng mục với lời chốt; thay lời chờ duyệt/nhãn 2B trong `remark`/`usage_note` bằng cách dùng đã chốt, giữ căn cứ và nghi vấn thật (duyệt chung không xác minh nguồn).
   - **Khóa thực thể tại chỗ chuyển đổi:** Dùng hàng đề xuất gốc của đúng gói làm bảng tra; đối chiếu `(pack, qa_id)` với nguyên văn, ID/đích cũ, nghĩa, thao tác và mốc trên **mọi gói chính lẫn phụ** so với bản trình người dùng và hàng sắp ghi (gồm sửa, gộp, loại, mục rơi). Lệch thì dừng và chỉ rõ hai hàng, không tự sinh lại hai vế từ hàng đã sửa. Lệnh sửa tay không bắt buộc `qa_id`. `patch term` — Với QA, dùng `--proposal FILE` với JSONL đã gom để khóa `(pack, qa_id)`. Với `merge`, trỏ `merged_into` tới ID Master hoặc `gói:qa_id` đã áp; kiểm dạng nguồn và mọi `source_variants` đã hứa thực sự nằm đúng mục sau vá.
   - **Trình tự ghi:** `patch term → patch relation → integrity verify-w2-delivery` (bỏ bước không đổi; hai khóa riêng — đứt giữa chừng thì nối phần thiếu). Dùng ID dò biến thể; ghi gọn tuổi/vai vào `remark` khi nguồn nêu; cấm gộp kính ngữ vào `source_variants` nếu làm mất vai/giọng; đối mốc đầu trên nguồn. Tách `self`/`call` từng chiều khi có chứng cứ (không suy ngược/bịa người nghe); ghi rõ mốc và điểm nhìn áp dụng để dịch đúng điều nguyên tác nêu ở từng cảnh.
   - Lọc trên dữ liệu đã gom sang `patch term --novel demo --patch-file <tệp.jsonl>`: đổi `new_term → add`, `adjust_master → update`;  giữ đủ `source_variants` cũ còn đúng; kiểm 0-hit với bí danh/ấn bản; tên IP chưa chắc để tra, chưa `approved`; không lấy chương tìm thấy làm mốc đổi tên. `category` bắt đầu bằng `entity.`, `lore.`, `mechanic.`, `object.`, `media.`, `language.` hoặc `ui.`. Chỉ bắt buộc `deprecated_targets` (`stale_target`, `replacement`) khi đích cũ hết hiệu lực; dùng `uses` cho mốc còn đúng; giữ 1 câu `remark` sạch (thay đúng lời nhắc đã xử lý bằng nguồn kiểm lại được, căn cứ tác giả tự đặt hoặc lựa chọn đích danh; giữ lore/mốc/tiểu sử/điều kiện; chứng cứ dài để riêng). Hết lời nhắc chưa đủ chứng minh đã tra.
  Khi đã được phép tra cứu, gom tra một lượt. Kiểm SHA, `warnings`, `related` và phần thực thay. Nếu `preview_omitted` hoặc còn nghi, mở đúng lát để đối chiếu.
     ```text
     python -B nwu.py patch term --novel demo --update --source 阿宁 --target "A Ninh" --from-chapter 101
     ```
     ```jsonl
     {"op":"add","source":"雨木","target":"Amaki","category":"entity.character"}
     {"op":"update","canonical_id":"T1","source_variants":["雨木君"]}
     ```
     Thu hẹp bằng `--through-chapter`, `--edition-id`, `--sense-id`, `--condition` (“Từ nay” chỉ áp lần dịch tiếp theo; khi hai tên cùng hợp lệ trong gói phẳng, giữ trong brief và đối chiếu theo cảnh). Lô lớn thu stdout `patch term` theo byte một lần, kiểm hết `warning_count` và related theo cặp ID, so `terms` đọc lại theo nhóm (không chạy lại lệnh ghi khi hiển thị bị cắt); rà cùng họ khi đích đổi. `patch term` áp thứ tự trong RAM, tự loại biến thể trùng chính nó, kiểm chủ sở hữu active trên trạng thái cuối với alias liên quan, hai thứ tự gộp, khôi phục ID, đồng hình, `negative_guards`, nợ cũ và CAST (sai không ghi); cảnh báo đích cũ còn trong cả `usage_note`, `uses` và mọi đích cũ trước ghi (phân biệt chỉ đổi hoa thường); nhắc nối khi mảng rỗng `[]` thiếu `replace_source_variants` và không tự xóa `remark`; chỉ chuẩn hóa trường phi nhân vật khi loại đã rõ; lấy ID thật sau ghi nếu cần.
   - `patch relation` cho từng chiều có căn cứ (giữ mốc cũ, nhóm chung điều kiện, phân biệt lời kể): báo ID rơi/chuyển từng phía, soi `ID ↔ tên ↔ vai` kể cả thêm mới; hiện cả hai đầu `ID · nguồn → đích (loại)`, hướng, mốc, trước/sau; cảnh báo sai loại để mở cảnh (giữ tổ chức/vật nhân cách hóa); `--id` chỉ lọc bản xem trước với `--check-only` (thêm `--full-output` nếu cần). Khi ghi, mọi dòng trong tệp đều được xử lý. `--style-file` thay toàn bộ nên phải giữ đủ quy ước còn hiệu lực. Khi đổi trước `RAW0`, kiểm lại phần giao chịu tác động.

### Chiếu xuống 3 đầu nhận & kiểm thực tế

| Đầu nhận | Nội dung và cách cấp |
|---|---|
| **Project** | `MASTER_GLOSSARY.json` giữ tên, biến thể, mốc, nghĩa, khóa, `voice`; `CAST_RELATIONS.json` giữ chiều xưng gọi; `CANON_STYLE.md` giữ nguyên tắc & ví dụ; Lore dẫn ID. |
| **Direct (`agent_direct`)** | Sạch trả `OK`. Có nợ mềm trả `OK_WITH_WARNINGS`, `warning_count` và `warnings` (vẫn rc 0, W3). Đọc cả cảnh báo từng patch. Xử lý hoặc báo nợ. Nếu sửa, kiểm lại trước khi giao khối. Chạy `python -B nwu.py integrity verify-w2-delivery --novel N --batch B` sau khi chốt và ghi đúng: kiểm nguồn, dải, edition, Master, CAST, CANON và nợ cũ — trả `w2_verified`, báo `expired_scope_hits` (từ terms và CAST gốc đúng edition/chương trước lọc) ngoài `w2_verified`, không đòi thư mục giao ngoài. `batch w3-next` tạo `brief_<sha16>.md` từ Canon, chiếu mục & cặp theo chương qua phép chiếu dùng chung. Khi chuyển máy chỉ giao phần nơi nhận còn thiếu. |
| **W4 (song ngữ & độc lập)** | Dùng chung phép chiếu theo cảnh nguồn và hai vế đích; mang nghĩa trái, guard, ghi chú hữu ích, mốc chuyển và thuật ngữ tạm; thu gọn lặp khi hiển thị; cho tra sâu ngoài lát cắt; không gửi lời biện hộ của người sửa cho người soát độc lập. |

   - **Kiểm thực tế tại đầu nhận:** Lần đầu hoặc sau đổi quyết định, mở brief/gói thật xem B/C, alias, CAST và `CANON_STYLE.md` (chưa có gói không suy từ số mục hay `--check-only`). Giữ chữ nguồn, không gộp hoa/thường, NFKC hay lấy gốc; khớp gần chỉ gợi mở cảnh.
- **Giữ câu hỏi mở & phục hồi:** Lưu câu hỏi chưa rõ trong nháp đề xuất; trước khi nén ngữ cảnh, ghi chương, cảnh, lựa chọn và trạng thái vào nháp hoặc 1 ghi chú staging để đối chiếu khi tiếp quản. Sau gián đoạn (429/timeout/nén), kiểm **(1) phiên đang chạy -> (2) transcript worker -> (3) JSONL staging trên đĩa** trước khi giao lại. Sau thời gian chờ hoặc khi xác nhận phục hồi hạn mức (AGENTS §4), thử nối một ID còn việc; dừng nếu 429 lặp lại.
- **Chuyển sang [W3](W3_DIRECT.md)** sau khi chốt W2. Mở phiên mới, không chạy `batch close`.

---

### Ví dụ phân biệt trong cảnh
1. **Không tách từ khỏi cảnh hội thoại:** Đọc cả đoạn, cụm dài hơn, alias, nghĩa thường câu trước và ai gọi đầu tiên. Ví dụ: từ chỉ đèn có thể là đèn bến cảng hay đèn lồng cầm tay; khi hai anh em thay phiên gác đêm, *"giữ đèn"* là nhận ca trực gắn lời hứa với mẹ — cấp manh mối đó thay vì một từ trần.
2. **Hai chiều xưng hô & lời người kể:** Quan hệ ngang hàng vẫn có thể bất đối xứng (`A -> B` ≠ `B -> A`). Ghi rõ *"Tại nhà ga, Lâm gọi Trần là trưởng ga"* thay vì suy tuổi hay ép lời kể gọi theo. Khi đổi vai/danh tính hoặc người ngoài rời phòng, ghi **mốc chương và hoàn cảnh** vào `CAST_RELATIONS.json` để `W3` chọn đúng cách gọi theo từng cảnh.
3. **Cụm dài & giọng văn sạch:** Khi có cả `玄铁` (*Huyền Thiết*, vật liệu) và `玄铁重剑` (*Trọng Kiếm Huyền Thiết*, vũ khí), đăng ký cả hai để khớp cụm dài trước. `CANON_STYLE.md` luôn sạch (không hash, mã lỗi, nhật ký, đường dẫn), nêu giọng kể, xưng hô có hướng, khẩu ngữ/chửi thề, lưu ý nhánh C và ví dụ Trước → Sau.
