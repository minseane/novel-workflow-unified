# Quy Trình Giai Đoạn `W3` — Dịch Theo Nhánh App Ngoài (Lane A) & Dịch Trực Tiếp (Lane B `W3_DIRECT`)

Chỉ dịch văn thì không gọi QA. Trước khi ghi tri thức dùng lại vào Master, CAST, CANON hoặc DOMAIN, kể cả trước khi dịch, áp QA tri thức theo `subagents/qa/w5-w6.md`. Nếu host chưa nạp đủ, Main giao đường dẫn thẻ vai và mục nghề còn thiếu. Xem cảnh báo spacing_review tại w3-record và intake-raw0, đối lại biên thật trước khi sửa.

Mở bản giao thật sau khi sửa mẫu. Đọc lore theo cảnh. So đề xuất tên với cảnh nguồn và mốc, giao nghi vấn còn lại sang W4.
Trước khi giao, so CAST theo mốc với gói thực nhận, cả người cũ vắng mặt ở mẫu. Nếu quy ước đổi, làm mới phần liên quan của bản giao theo luồng hiện có và mở lại đầu vào. Một dòng mới không tự xóa dòng cũ trong brief. Phân biệt lời kể, ý nghĩ và lời gọi trực tiếp ngay ở cảnh tái xuất.

App ngoài nhận đúng gói, kiểm file trả về và phạm vi. Direct dùng một người dịch đủ 5 chương đầu hoặc hết dải ngắn, trừ yêu cầu bỏ mẫu. Chốt giọng rồi chuyển đoạn đã sửa và hướng dẫn thật cho phần sau. Giao trước nhóm khối liền, dùng đuôi đích vừa dịch làm cảnh và chỉ ghi phần mới. Người tiếp quản lạnh nhận đủ cảnh, từ tạm và phần dở. w3-record đã kiểm khối. Giữ phần tốt, mở mối nối đáng ngờ. Trước khi giải thích cảnh báo, Main đối chiếu đúng đoạn nguồn và bản dịch. Nếu chỉ có số đếm, tìm chỗ lệch hoặc nói rõ phần chưa kiểm. Chỉ nhận RAW0 một lần.

`python -B nwu.py batch w3-next --novel demo --batch C1_2 --chunk-id a --chapters 1`

`W3` đưa bản nguồn sạch và nền thuật ngữ/giọng đã chốt ở `W2` thành bản dịch thô đầu tiên (`RAW0.txt`) mà vẫn giữ trọn giọng kể, nghĩa, quan hệ và mạch nối xuyên suốt bộ truyện dài. Hai nhánh dịch dùng chung đầu vào `W1`/`W2` và cùng bàn giao `RAW0.txt` sang `W4`.

- Người dịch đọc [cẩm nang Trung–Việt](../craft/zh-vi-craft.md). Mở đúng phiên bản gói, đối chiếu `pack_sha` trên đầu phần đọc và thứ tự trước khi dịch.
- **Vai trò hỗ trợ Lane B:** [w3-chunk-translator.md](../subagents/w3-chunk-translator.md)
- **Tiện ích cốt lõi:** `batch w3-next --chapters --chunk-id`, `w3-record`, `integrity merge-w3-direct`, `integrity intake-raw0`, `switch-w3-lane`

---

## 1. Lane A — Dịch Qua App Ngoài

1. **Đúng hợp đồng từng app:**
   - Xem [bảng W2 và cách xử lý khi app đổi hoặc nhập lỗi](W2_TERMINOLOGY.md#external-apps). Không ép Direct đóng ZIP.
   - Khi người dùng tự chạy app ngoài, nói rõ file nào cần đưa vào, hạn chế đã biết của app và cần trả về file nào. **Không** suy ra rằng app đã import thành công chỉ vì gói kiểm hợp lệ.
2. **Nhận bản dịch trả về từ app ngoài (`integrity intake-raw0`):**
   - Giữ nguyên nhánh đã xác minh của lô và nạp file trả về thật bằng `integrity intake-raw0` — **không dịch lại bằng Direct**.
   - Kiểm kỹ dữ liệu trả về: đúng dải chương, **trật tự gốc trước khi sắp xếp**, encoding, tiêu đề, chương mất/trùng, nguy cơ lẫn file hoặc lẫn ấn bản, ngôn ngữ đích và toàn vẹn thân bài.
   - Cẩn thận với tên riêng, ký hiệu, chữ Hán được cố ý giữ lại, chữ Kanji trong nguồn tiếng Nhật hoặc hai ngôn ngữ dùng chung hệ chữ — gặp chỗ nghi phải **mở thẳng văn bản để đọc**.
   - Nếu app trả thiếu chương: giữ nguyên phần tốt và xin đúng phần còn thiếu, không tự ý đổi nhánh.
   - Giữ `RAW0.txt` bất biến theo lần nhận đúng; không ghi đè bản đã qua chỉnh sửa.
   - Chuyển cho người dịch câu neo, vấn đề chưa chắc và đoạn nối liền trước. Để nguyên nghi vấn chưa đủ căn cứ cho W4 đối chiếu.

---

## 2. Lane B (`W3_DIRECT`) — Dịch Trực Tiếp Trong AI IDE

### Điều kiện vào nhánh & cấu trúc trạng thái
- Chỉ chạy khi lô chọn nhánh dịch trực tiếp (có thể đổi nhánh bằng `switch-w3-lane` trước khi `RAW0.txt` bị khóa; một khi `RAW0.txt` đã gắn thì nhánh dịch của lô được khóa bất biến).
- Quản lý tiến độ khối dịch qua **một danh sách khối duy nhất trong `BATCH_STATE.json`** — không tách vòng đời lập kế hoạch riêng và không tạo hợp đồng trung gian riêng cho Direct.

### Nghề dịch & tự đối chiếu ngay tại chỗ

Không tự thêm `—` hay cặp `— ... —` để chen ý. Chỉ giữ khi nguyên tác thật sự ngắt mạch và cách ngắt ấy tự nhiên trong ngôn ngữ đích. Tôn trọng quy ước thoại đã chọn. Tiếng Việt không dùng `——`, rất hạn chế `—` đơn. Ưu tiên viết liền mạch hoặc dùng `, : ; . ... (...)`.
Chọn thán từ theo người nói và sắc thái của cảnh. Giữ câu cửa miệng và lặp có dụng ý, sửa chỗ lặp do quán tính.
1. **Đọc đủ ngữ cảnh trước khi đặt bút:** Đọc đoạn dẫn và cảnh đủ để biết ai đang nhìn, ai đang nói, ai biết sự thật gì. Giữ nguyên hàm ý, phủ định, mức độ chắc chắn, sắc thái giễu nhại, nhịp hành động và ranh giới lời kể.
2. **Đọc lại trong mạch tiếng Việt & tự sửa ngay:** Vừa dịch vừa đọc lại câu trong dòng chảy tiếng Việt; phát hiện lỗi thì tự sửa ngay. Được phép tra cứu thuật ngữ/preset (Cold-Shelf chỉ đọc `presets/genres/` và [cẩm nang Trung–Việt](../craft/zh-vi-craft.md)) và quay lại chỉnh câu trước — **không** thêm dây chuyền đánh bóng hay vai trò đánh bóng riêng.
3. **Không nhét giải thích vào truyện & không đẩy lỗi đã biết sang `W4`:**
   - Lời giải thích trò đùa hoặc chơi chữ để ngoài văn truyện nếu cần trao đổi.
   - Đoạn thực sự thiếu cứ liệu chuyển sang `W4` qua hàng đợi ghi chú kèm câu, chương và vấn đề cụ thể.
   - Trước khi ghi nhận, người dịch **tự đối chiếu khối thật vừa dịch với nguồn gốc**: kiểm đủ ý, đủ lượt thoại, đúng giọng, đúng trật tự và mượt mạch nối. Sửa ngay lỗi đã biết, tìm các biểu hiện cùng nguyên nhân trong phần đã dịch và báo cho người phụ trách tuyến liên quan.

### Mẫu giọng thực sự thay đổi phần sau
- Mỗi lô Direct, một người dịch mẫu 5 chương đầu trong phạm vi, lô ngắn hơn thì dịch hết lô. Chờ người dùng góp ý và chốt mẫu trước khi dịch tiếp, trừ khi người dùng chủ động yêu cầu dịch thẳng.
- Sau khi người dùng chọn hoặc sửa giọng trên mẫu:
  1. Sửa lại chính các chương mẫu bị tác động.
  2. Đưa quyết định mới và **một đoạn mẫu đã sửa** vào hướng dẫn dùng tiếp, đồng thời cập nhật đúng các phần chiếu bị ảnh hưởng.
   3. Giữ người dịch mẫu trong đúng cụm đó. Nếu riêng mẫu vượt mốc mềm, dịch xong mẫu rồi dừng. Không nối sang cụm mới hoặc để ai dùng brief cũ.
- Không coi số chương mẫu là kích thước khối dịch cố định. Khi mở luồng dịch mới, người dịch tự đối chiếu giọng ở phần mở đầu với mẫu thật. Main chỉ xem các điểm có ích — không mặc định đọc lại mỗi người 1 chương hay mở lại điểm chốt mẫu lần nữa.

### Đoạn nối thực chất
- **Trong cùng lô:** Lấy đuôi bản dịch ngay trước phần sắp dịch, bao gồm cả phần trước của cùng một chương dài bị tách.
- **Giữa các lô:** Lấy đúng `Reader` chứa chương liền trước của đúng truyện và ấn bản, không âm thầm lấy khối hoàn tất gần nhất ở xa, không cắt ngắn máy móc và không chèn dòng kỹ thuật thừa vào vùng đọc của người dịch.
- **Khi phần trước chưa dịch hoặc đang tạm giữ lại:** Dùng đoạn nguồn liền kề và phần đầu cảnh tiếp theo (nếu có), ghi chú rõ đâu là ngữ cảnh tham chiếu, và đánh dấu rà lại mạch nối ngay khi cả hai phía đã có bản dịch.

---

## 3. Chia Khối, Giao Việc, Nhận Kết Quả & Xử Lý Gián Đoạn

1. **Giao khối dịch tiếp theo:**
   ```text
   python -B nwu.py batch w3-next --novel N --batch B --chapters 1-2 --chunk-id a
   ```
   - Có thể xem trước cách chia khối, không ghi đè phần đã hoàn thành và linh hoạt điều chỉnh phần chưa giao theo mật độ ngôn ngữ, độ dài cảnh. `--check-only` xem cách chia, chưa chứng minh brief, read_parts hoặc CAST.
   - Với chương quá dài, tách tự nhiên theo dấu ngắt cảnh (`***`) hoặc ranh giới đoạn văn; chỉ phần đầu mang tiêu đề chương, các phần nối tiếp không lặp lại tiêu đề chương.
   - Đọc brief dùng chung, rồi gói theo chương kèm giọng cá nhân, cặp, điều kiện B/C, NEGATIVE_KEEP, đoạn nối thật và phần nguồn. Các lát `--lines` liên tiếp của một chương giao cùng người. Dùng đuôi đích thật để nối lời, dùng đuôi nguồn để chọn CAST. Nếu chỉ thấy đại từ thì đối chiếu người nói và mốc, báo Main khi thiếu căn cứ.
2. **Xử lý khi gián đoạn (hết hạn mức, nghẽn mạng, nén ngữ cảnh):**
   - Kiểm tra bản dịch đã nằm trên đĩa và phiên làm việc còn sống trước khi giao lại.
   - Giữ lại lần giao cũ nếu chưa có thay đổi; chỉ mở lượt dịch mới cho phần thực sự chưa hoàn thành.
3. **Xem trước & ghi nhận khối thật:**
   - Người dịch tự đối chiếu định dạng, đủ dòng, biên chương, số liệu và chữ nguồn sót. Main kiểm khi ghi bằng `w3-record`.
   - Main ghi nhận từng khối thật đã hoàn thành bằng `w3-record` (lưu đúng đường dẫn, dải và đầu vào thật, tránh trùng, sai thứ tự hay trộn hai lần dịch).
   - **Không** ghi nhận trước khi có file bản dịch; **không** ép phải có ID người dịch, dấu nhiễm chéo, file TSV thuật ngữ mới rỗng hay file chứng minh thủ tục.
   - Nếu đổi nhánh giữa chừng trước khi khóa `RAW0.txt`, giữ lại phần đã dịch tốt và xác định rõ phần còn phải giao.

---

## 4. Phạm Vi Làm Lại — Không Vô Hiệu Hóa Dây Chuyền Theo Metadata

Không bao giờ tự động đánh dấu hỏng hàng loạt chương phía sau chỉ vì metadata của một khối phía trước thay đổi:
- **Sửa nhỏ ngoài đoạn nối** (ví dụ chỉnh dấu câu ở C365 không ảnh hưởng tới đầu C366): giữ nguyên toàn bộ các chương C366–600.
- **Sửa đổi có tác động ngữ nghĩa/quan hệ** (ví dụ đổi quan hệ xưng hô từ mốc C365): rà lại đúng cảnh nối và các vị trí gọi tên/xưng hô bị ảnh hưởng, kể cả ở các tuyến xa hơn.
- Chặn nhập nhầm kết quả từ lần giao cũ vào đúng khối vừa thay đổi — không cần dựng đồ thị phụ thuộc phức tạp.

---

## 5. Ghép Bản Dịch, Phân Xử Xung Đột Thật & Bàn Giao Sang `W4`

1. **Ghép toàn bộ khối đã hoàn thành:**
   ```text
   python -B nwu.py integrity merge-w3-direct --novel N --batch B
   ```
   Ghép đúng thứ tự chương, nối liền các phần của chương dài, kiểm biên chương và phần đầu/cuối lời thoại.
2. **Dùng kiểm cơ học đúng chỗ, đọc ngữ cảnh để phân xử tín hiệu:**
   - Giữ kiểm cơ học để chặn thiếu dữ liệu, sai dải chương hoặc nhầm đầu vào.
   - Coi các cảnh báo gộp đoạn, sót chữ nguồn, lặp câu, lệch dấu ngoặc hoặc lệch tỷ lệ độ dài là **tín hiệu để mở đúng đoạn đó lên đọc** — không chặn cứng chỉ vì số đoạn, kiểu ngoặc, tỷ lệ hay một ký tự đơn lẻ.
   - *Ví dụ thực chiến:* Ở cảnh có tiếng chửi bị che bằng ký hiệu xen chữ nguồn (như trường hợp C478), cần xét chủ ý biểu đạt của tác giả để chuyển tự nhiên sang tiếng Việt thay vì để nguyên ký hiệu cụt hoặc ghi một ngoại lệ vĩnh viễn chỉ để vượt lệnh.
3. **Phân biệt xung đột thuật ngữ thật với đa nghĩa hợp lệ:**
   - Không ép mọi dòng thuật ngữ tạm phải giống hệt nhau mới cho ghép. Cho AI thấy đủ các bản dịch đích kèm cảnh xuất hiện để phân xử: giữ các nghĩa khác nhau khi có căn cứ ngữ cảnh (ví dụ *“Thơ Hoàn Hồn”* là tên bài thơ/tác phẩm đối lập với *“hoàn hồn”* là động từ thường trong cùng chương), thống nhất lại những chỗ gọi bị lệch và tôn trọng các mục đã khóa.
   - Chuyển các thuật ngữ mới, mâu thuẫn chưa chốt và chỗ nối còn nghi sang `W4` kèm **vị trí, nguyên văn câu và điều kiện** — không biến mọi từ xuất hiện mới thành một việc bắt buộc phải đóng ngay tại `W3`.
4. **Vì sao vẫn phải đọc bằng nghề (bài học thực tế):**
   - Trong một lô đủ 240 file hoàn chỉnh về mặt hình thức, vẫn từng xuất hiện 6 chương bị gộp lượt thoại, một chương (C460) mất ranh giới ngoặc kép dù tổng số đoạn văn vẫn đủ hai đoạn, hay một chương (C483) người dịch tự đưa thêm danh hiệu (*“Kẻ Lang Thang”*) vào chỗ hai tên gọi đi liền nhau để “tránh lặp”.
   - Chênh lệch dấu câu hay số đoạn chỉ là tín hiệu ban đầu — luôn đọc câu để chắc chắn hai cách gọi cùng một người giữ đúng hai sắc thái riêng, giữ đối lập giữa tên riêng và danh từ thường, và tuyệt đối không bịa thêm danh tính chỉ để tránh lặp chữ.
5. **Chốt `RAW0.txt` và bàn giao sang `W4` độc lập:**
   ```text
   python -B nwu.py integrity intake-raw0 --novel <id> --batch <batch> --raw0 <path>
   ```
   Mở lại RAW0, kiểm phần đầu, cuối và các chỗ nối. Chuyển thuật ngữ tạm, ngoại lệ và điểm còn nghi cho W4 trước khi dọn trong quyền cho phép. Chỉ dọn gói giao, lát nguồn và bản ghép phụ đã dùng xong của lượt này. Giữ nguồn, RAW0, sản phẩm người dùng yêu cầu và mọi phần chưa nhận hoặc còn cần để nối việc.

   Bản `RAW0.txt` sau khi nạp là bất biến. Người trực tiếp dịch các khối ở `W3_DIRECT` **không** đảm nhiệm vai trò soát độc lập của `W4` cho cùng lô đó — cần một người đọc/phiên `W4` mới đọc độc lập từ nguồn và `RAW0.txt`.

Giữ giọng cũ trong hướng dẫn chung. Chỉ gửi --sample-guidance sau phản hồi trên mẫu đã dịch, chỉ kèm quyết định và đoạn mẫu được chọn. Dùng --direct khi người dùng yêu cầu dịch thẳng. Khi giao lô, trích 1–2 đoạn tiêu biểu từ phần mới dịch sau mẫu. Không gửi nhật ký chia việc.

Mở phiên mới để soát song ngữ từ bản dịch vừa nhận.

Ghi kiểu ngoặc thoại, quy ước hoa tiêu đề và ví dụ trong sample_guidance.md sau chốt mẫu, nạp qua --sample-guidance. Trước intake, đọc hai dòng không trống mỗi bên từng mối nối, mở rộng khi đổi vai nói. Rà bản ghép, \n{3,}, ngoặc thẳng và —— theo văn phong. Sửa khối lỗi rồi ghi nhận và ghép lại. Đọc staging/w3_newterms_merged.json nếu có. Khi terms hoặc check có nội dung, giữ đúng đường trên Drive và chuyển W4. Không sửa RAW0 đã nhận.

Các cụm độc lập chạy song song, dịch nối tiếp trong cụm. Giới hạn một cụm cho mỗi người dịch. Giao trọn cụm cùng mạch một lần cho một người dịch nối tiếp trong phiên. Main ghi từng khối xong theo thứ tự trước lượt phụ thuộc. Chỉ khối liền trước đã ghi nhận hợp lệ mới cấp đuôi đích. Nếu byte đã đổi, xem diff trước khi cấp lại. Chuyển mọi check_seam sang W4, kể cả giữa chương. Chỉ dùng --same-worker-prev ID khi giao trước khối liền kề cho cùng người, cùng phiên và brief. Đổi người, nén mất mạch hoặc bị ngắt thì --reissue không cờ và kiểm biên.

Giữ nhịp gộp cử chỉ và thoại của chương ưng ý ngay từ mẫu đầu, tách đúng người nói. Giữ tên chung của chuỗi, neo ảnh và lời thoại nhắc nghỉ. Xử lý lời nhắn ngoài truyện theo phạm vi đã duyệt. Với chữ thuần, tránh dấu định dạng.
Gói cấp sẵn không tự nhận thuật ngữ vừa đổi. Tách lượt ở chỗ phụ thuộc, chuyển lựa chọn mới và mối nối trước khi dịch tiếp. Main gộp tiến độ, chỉ mở lại phần cần đối chiếu.
Sau khi nhập bản thô, chỉ dọn bản sao tạm hết tham chiếu trong quyền đã có. Giữ gói, bản dịch, brief còn dùng và bàn giao W4.
Khi giao nháp, nêu phần thực kiểm và nhắc mở phiên W4 mới để soát nghĩa, gọt văn.

Mở cùng lượt các `read_parts` vừa tải nếu host cho phép. Đọc đủ theo thứ tự và tiếp đúng đoạn bị cắt.

Giao brief và read_parts theo thứ tự nếu có, nếu không dùng pack. Kiểm temp_merged_files trước khi bàn giao, chỉ dọn khi có quyền.

Khi nối, so tuyến dịch và mẫu đã chốt với unrecorded_on_disk trước khi giao phần thiếu.

Giao guidance, relations, exceptions và delta mẫu theo lát. Khi ghép, so cả dấu mở/đóng theo chương với quy ước, kể cả khung khớp nguồn. Chuyển đủ neo còn nghi sang W4, không tự thay theo số đếm.
