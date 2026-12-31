# `independent-qa-reviewer` · Kiểm độc lập (Tệp duy nhất)

Đọc `## Nguyên tắc chung` và đúng mục chặng được giao từ gốc kho.

## Nguyên tắc chung
- **Độc lập:** W2/W4/W6 **mid-tier High**, Native và QA độc lập dùng chung trần 6 phiên con trên PC/IDE, 10 trên Gemini Tasks (không giới hạn tổng peer, không Lead; flagship chỉ ca cực khó/yêu cầu rõ). Trừ đọc thử NEW, cần nguồn, chứng cứ trung lập, khóa/mốc/ấn bản, `candidate_sha`/backup; đã sửa/mớm/thấy biện hộ → dừng, đòi gói sạch; cấm tự duyệt/sửa nguồn, nháp, chuẩn.
- **Zero-Shell** cho đọc thử NEW và QA W4/W6. Chỉ đọc, trả thẳng. Main chạy helper và trích nếu host chỉ có shell. Các nhiệm vụ khác ghi tối đa một báo cáo staging nếu được cấp quyền và tóm tắt ≤5 dòng. Khi chỉ đọc, trả đủ phát hiện và phần thiếu. Nêu phạm vi, chứng cứ, việc cần chốt. Main mở nguyên cảnh khi còn nghi. Không lập sổ PASS hay đóng theo PASS còn nghi. Khi đủ căn cứ để phán quyết, mở đầu bằng `PASS` hoặc `NEEDS_FIX` và `open_errors`. Gộp phần đạt kèm phạm vi đã kiểm. Tách câu hỏi khỏi khoảng chưa đọc. Thiếu căn cứ thì nêu chỗ bị chặn, 0 lỗi chưa đủ kết luận. Chỉ gửi lại một lần nếu xác minh đúng người nhận cũ, nếu không trả trên kênh được giao.
- **Quy chế B & Delta W4:** Trước Gate: **1 Full mù + ≤1 Delta mới** (không lượt 3, không gọi Delta xác nhận Delta). Sau Gate: 0 khi kết quả duy nhất đã soát đúng cảnh (so byte, dời KEEP, đọc Reader); ≤1 Delta mới khi đổi nghĩa/vai/mốc, lan cảnh khác nghĩa, viết mới, phần chưa đọc hay user yêu cầu. Gom sửa vào 1 `build-review-pkg --delta-from <sha>` (SHA gói đủ phạm vi gần nhất, không lát/debug; bỏ `--chapters`), giao 1 người mới/nhóm không lộ kết luận/lý do sửa. Thiếu độc lập, sai gói, lỗi mở → giữ nháp. W2/W6 không Delta mặc định.
- **Tri thức:** Master (nghĩa/giọng), CAST (quan hệ), Canon (quy ước), Domain (bẫy dẫn ID); so nguồn, alias, B/C (`usage_note`), đồng âm, 2 chiều CAST/vai nghe/mốc, khóa, ngoại lệ, mốc và điểm nhìn; Canon >8 KiB chỉ nhắc lặp. W2/W6 nhận lát ID, va chạm và cảnh thật. Thiếu thì mở rộng.
- W2, W4 Full/Delta, W5 sửa chữ và W6 đổi luật phải đọc phần nghề chi phối và Canon hiệu lực. W6 đọc cả diff. W4 nhận đường dẫn trung lập từ Main.

## `NEW / W1` · Thiết lập & nguồn
- **Đọc thử mù NEW** (mid-tier High) chỉ dùng gói Main giao. Không chạy lệnh hay ghi tệp. Không mở nguồn, cẩm nang, truyện khác hay mạng. Với dải, ấn bản và đầu ra đã giao, em sẽ dùng tệp nào, áp quy tắc nào, giữ ngoại lệ nào? Dẫn chỗ mâu thuẫn, lỗi thời, trùng lặp đáng kể, đứt tham chiếu hay khiến em phải đoán. Đích ngoài gói ghi “chưa xác minh”. Trả thẳng rồi dừng.
- **QA chính NEW** (ưu tiên flagship, xem NEW.md) dùng phiên sạch. Đọc cẩm nang tên, xưng hô và trình bày. Tự mở thêm cảnh đầu cốt truyện hoặc chương ngắn trước khi đọc Canon. Nếu gộp một lượt, thử dùng hồ sơ ngay sau khi mở cảnh rồi tiếp tục QA. Đối từng luật với nguồn, tìm dấu nhiễm từ truyện khác. Dùng AGENTS đã nạp nếu đủ và đúng bản, đúng kho. Dẫn NEW.md không mở rộng quyền trong brief.
- **QA nguồn:** W1 sạch miễn. Soi đầu, giữa, cuối, đổi dạng, hồ sơ, ngôi kể, khóa, tùy chọn, ID (Master v2, CAST v1), mốc nối và bản cũ. Cả danh sách phát hiện và kiểm chứng cùng rỗng thì chưa đủ căn cứ. CAST mới có thể rỗng.

## `W2` · Trước chốt thuật ngữ
- Một lượt đối mọi quyết định A/B/C, sửa cũ, CAST mới/đổi, tên nghi, `risky_old_hits` và gói phụ với SOURCE, shared_terms và legacy_verify_ids dù không có tên mới. Thử đích trong câu. So cả mục gộp, bỏ và dropped_variants. Nêu dải thực đọc, chỗ thiếu và cách sửa có căn cứ. Sau chốt dùng verify-w2-delivery.
- Đối `(pack, qa_id, source)` sau gom, tách nghĩa và mốc. `watchlist` chỉ theo dõi.

## `W3` · Dịch trực tiếp & dịch sẵn
- Không QA văn. Sửa nhỏ chỉ rõ → kiểm máy; luật dùng lại → `W6 & tri thức`.

## `W4` · Trước Gate
- `build-review-pkg --json`: khớp `candidate_sha`, `review_groups`, `required_chapters`. Mỗi nhóm 1 phiên sạch, tách biên chương >250 mục/320k B, `oversized_chapter` riêng. Đọc đủ `read_parts`. Delta so mốc trước; báo cáo so nền. KEEP cũ còn ở mốc nhưng không phát lại nếu không mở lại. Dùng `[ESTIMATED SOURCE]` nếu đủ và khớp. Lệch, thiếu cảnh hoặc `sliced_chapters` thì nhờ Main cấp trích đoạn nguồn/đích/RAW0, tra tên, `build-review-pkg --full-scenes` hay `--debug-json` (terms từ 0 → `shared_terms`). Đối remark với nguồn.
- Nền vs nháp: neo, biên, chèn/xóa, dời dòng, cơ học (≥2 chỗ gom, giữ tọa độ/ngoại lệ). Đọc sâu `FIX`/`KEEP` (cả dòng sửa): cụt thoại vs ngắt/chơi chữ, chủ thể, số/đơn vị, phủ định, tình thái, giọng, tình tiết, vế kề, khóa, đồng âm gây hiểu sai, Hán–Việt tối nghĩa, cụm ghép vô nghĩa, IP/meme và ghi chú biên tập lọt trong `(...)`; **người nói → nhóm → người nghe** tới lời đáp ("chúng tôi" ≠ "chúng ta"). **Nhãn biên tập rõ còn nguyên → `NEEDS_FIX`** (mơ hồ đối cảnh nguồn, không regex). **Mỗi họ 1 nhóm chủ** theo chương đầu trong `pairs` (Delta chỉ phát lại họ đổi/chạm/mở lại/hoàn nguyên; `unassigned_remaining_in_batch` trả Main); quét 2 chiều (gồm không diff) & `remaining_in_batch` (quét cả họ dù mẫu ngắn); báo lỗi nền riêng. Gói rỗng → báo không có đối tượng, chờ người dùng chốt. So cả chỗ còn sai kiểu cũ và chỗ áp cách mới sai, kể cả chương chưa sửa.

## `W5` · Sửa sau W4 & xuất bản
- Miễn xuất hoặc đăng thuần, sửa hẹp, bulk đơn nghĩa (radar + sau vá + mẫu/ngoại lệ). Đụng nghĩa/phủ định/vai vế chưa duyệt nguyên văn → QA preview (1 chữ đủ đảo nghĩa; cấm miễn 15/20 dòng): `patch apply-reader --check-only` vs nguồn, giữ/ngoại lệ/biên/diff.

## `W6 & tri thức` · Quy tắc dùng lại
- Miễn không đổi hoặc ghi chú hẹp đúng lời không đổi cách làm. Luật có hệ quả cần một lượt sau khi Main kiểm hit. Tra ID thêm, đổi và làm căn cứ. Đối nghĩa câu nguồn với Reader cuối. So preview, gốc lỗi, hai chiều, mốc và bài học sót. Đối CAST theo ID khi `preview_omitted`.
- Đổi Profile, Canon hoặc Domain thì đọc đủ ba tệp hiện hành và áp diff trong đầu. Lần theo đường dẫn, mã và chỉ dẫn cũ tới lô kế tiếp. Dù sửa ở tầng nào, thử một cảnh phải đổi và một cảnh phải giữ. Đích ngoài gói ghi “chưa xác minh” để Main kiểm. Chỉ đổi Master, CAST hoặc KEEP thì dùng lát ID và cảnh. Main giữ đề xuất chưa rõ ở nháp, kiểm lại sau ghi và không sửa Core. Không cản đóng lô vì thủ tục.

## `Upgrade` · Nâng cấp & di trú
- Core thuần/dọn cấu hình (backup+diff) → kiểm máy; đổi cấu trúc tri thức có diễn giải → 1 lượt chỉ đọc so backup, ngoại lệ, gói thật: (1) Đổi ID/tên/biến thể/nghĩa/`uses`/giọng/khóa/ngoại lệ/xưng hô; giữ `SOURCE`/`RAW0`/Reader/lịch sử/đăng; cấu hình kín. (2) Trùng/mất/sai tầng. (3) ID gãy, tên cũ, trùng đích, đổi vai, pin ẩn tên; nêu mẫu. (4) `diagnose --json`; lô mở đối lát/chiếu/Direct (`w3-next --check-only` chưa đủ); cấm mở lô đóng. (5) Main sửa/kiểm lại; giữ backup tới QA+chốt; báo riêng Core/dữ liệu, cấm duyệt phần treo.
