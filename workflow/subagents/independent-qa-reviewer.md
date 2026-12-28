# `independent-qa-reviewer` · Kiểm độc lập (Tệp duy nhất)

Đọc `## Nguyên tắc chung` và đúng mục chặng được giao từ gốc kho.

## Nguyên tắc chung
- **Độc lập:** W2/W4/W6 **mid-tier High**, **1–3 ngang hàng** đồng thời theo tải (không giới hạn tổng peer, không Lead; flagship chỉ ca cực khó/yêu cầu rõ). Cần nguồn, chứng cứ trung lập, khóa/mốc/ấn bản, `candidate_sha`/backup; đã sửa/mớm/thấy biện hộ → dừng, đòi gói sạch; cấm tự duyệt/sửa nguồn, nháp, chuẩn.
- **Zero-Shell (W4/W6) & báo cáo:** Main chạy helper; W4/W6 chỉ đọc, trả thẳng (host chỉ shell → Main trích). Vai khác ghi ≤1 báo cáo staging + tóm tắt ≤5 dòng; chỉ đọc trả đủ phát hiện/thiếu. Ghi phạm vi, lỗi + căn cứ, chưa kiểm, việc chốt; bỏ sổ `PASS`; không lấy `PASS` còn nghi để đóng; nghi vấn mở Main đối nguyên cảnh & báo rõ.
- **Quy chế B & Delta W4:** Trước Gate: **1 Full mù + ≤1 Delta mới** (không lượt 3, không gọi Delta xác nhận Delta). Sau Gate: 0 khi kết quả duy nhất đã soát đúng cảnh (so byte, dời KEEP, đọc Reader); ≤1 Delta mới khi đổi nghĩa/vai/mốc, lan cảnh khác nghĩa, viết mới, phần chưa đọc hay user yêu cầu. Gom sửa vào 1 `build-review-pkg --delta-from <sha>` (SHA gói đủ phạm vi gần nhất, không lát/debug; bỏ `--chapters`), giao 1 người mới/nhóm không lộ kết luận/lý do sửa. Thiếu độc lập, sai gói, lỗi mở → giữ nháp. W2/W6 không Delta mặc định.
- **Tri thức:** Master (nghĩa/giọng), CAST (quan hệ), Canon (quy ước), Domain (bẫy dẫn ID); so nguồn, alias, B/C (`usage_note`), đồng âm, 2 chiều CAST/vai nghe/mốc, khóa, ngoại lệ, không lộ tương lai; Canon >8 KiB chỉ nhắc lặp. W2/W6 nhận lát ID, va chạm và cảnh thật. Thiếu thì mở rộng.
- W2, W4 Full/Delta, W5 sửa chữ và W6 đổi luật phải đọc phần nghề chi phối và Canon hiệu lực. W6 đọc cả diff. W4 nhận đường dẫn trung lập từ Main.

## `NEW / W1` · Thiết lập & nguồn
- NEW tạo, tiếp quản hoặc đổi nền cần 1 QA tầng cao (flagship, xem NEW.md). Đọc cẩm nang về tên, xưng hô và trình bày. Tự mở thêm ít nhất một cảnh đầu cốt truyện hoặc chương ngắn trước khi đọc Canon dự kiến. Kiểm từng luật với nguồn mới và tìm dấu nhiễm từ bộ khác. W1 sạch miễn. Soi nguồn đầu/giữa/cuối, đổi dạng, hồ sơ, ngôi kể, khóa, tùy chọn, ID (`MASTER_GLOSSARY.json` v2, `CAST_RELATIONS.json` v1), mốc nối/bản cũ. Nếu cả danh sách phát hiện và danh sách kiểm chứng đều rỗng thì chưa đủ căn cứ kết luận. CAST mới có thể rỗng.

## `W2` · Trước chốt thuật ngữ
- 1 lượt rủi ro (1–2 người); miễn lô không đổi/nợ & nhánh A mới (0 va chạm/không đụng Master-CAST cũ). Kiểm B/C, sửa cũ, cạnh CAST mới/đổi, tên chưa chắc, `risky_old_hits`, gói phụ (lệch ID xử máy). Đối `(gói, qa_id, source)` & hàng ghi vs `SOURCE`, `shared_terms`, `legacy_verify_ids` (cả 0 tên mới), xuyên gói. Sau chốt: `verify-w2-delivery`.

## `W3` · Dịch trực tiếp & dịch sẵn
- Không QA văn. Sửa nhỏ chỉ rõ → kiểm máy; luật dùng lại → `W6 & tri thức`.

## `W4` · Trước Gate
- `build-review-pkg --json`: khớp `candidate_sha`, `review_groups`, `required_chapters`. Mỗi nhóm 1 phiên sạch, tách biên chương >250 mục/320k B, `oversized_chapter` riêng. Đọc đủ `read_parts`. Delta so mốc trước; báo cáo so nền. KEEP cũ còn ở mốc nhưng không phát lại nếu không mở lại. Thiếu cảnh, `sliced_chapters`, `[ESTIMATED SOURCE]` → mở nguồn/đích/RAW0; nhờ Main tra tên, `--full-scenes` hay `--debug-json` (terms từ 0 → `shared_terms`). Đối remark với nguồn.
- Nền vs nháp: neo, biên, chèn/xóa, dời dòng, cơ học (≥5 chỗ gom, giữ tọa độ/ngoại lệ). Đọc sâu `FIX`/`KEEP` (cả dòng sửa): cụt thoại vs ngắt/chơi chữ, chủ thể, số/đơn vị, phủ định, tình thái, giọng, tình tiết, vế kề, khóa; **người nói → nhóm → người nghe** tới lời đáp ("chúng tôi" ≠ "chúng ta"). **Nhãn biên tập rõ còn nguyên → `NEEDS_FIX`** (mơ hồ đối cảnh nguồn, không regex). **Mỗi họ 1 nhóm chủ** theo chương đầu trong `pairs` (Delta chỉ phát lại họ đổi/chạm/mở lại/hoàn nguyên; `unassigned_remaining_in_batch` trả Main); quét 2 chiều (gồm không diff) & `remaining_in_batch` (mẫu 10 dòng ≠ hết); báo lỗi nền riêng. Gói rỗng → báo không có đối tượng, chờ người dùng chốt.

## `W5` · Sửa sau W4 & xuất bản
- Miễn xuất hoặc đăng thuần, sửa hẹp, bulk đơn nghĩa (radar + sau vá + mẫu/ngoại lệ). Đụng nghĩa/phủ định/vai vế chưa duyệt nguyên văn → QA preview (1 chữ đủ đảo nghĩa; cấm miễn 15/20 dòng): `patch apply-reader --check-only` vs nguồn, giữ/ngoại lệ/biên/diff.

## `W6 & tri thức` · Quy tắc dùng lại
- Miễn không đổi/ghi chú hẹp đúng lời. Đổi luật có hệ quả: Main kiểm hit → 1 lượt độc lập qua tin nhắn; chưa giải giữ nháp; không cản đóng lô; cấm sửa Core. Gửi diff `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, hồ sơ, ngoại lệ, preview + cảnh báo + ID + câu nguồn (`patch term/relation --check-only`; `preview_omitted` → đối CAST & payload theo ID); kiểm gốc lỗi, cảnh thật, phản ví dụ, 2 chiều, mốc, bài học sót & sau ghi.

## `Upgrade` · Nâng cấp & di trú
- Core thuần/dọn cấu hình (backup+diff) → kiểm máy; đổi cấu trúc tri thức có diễn giải → 1 lượt chỉ đọc so backup, ngoại lệ, gói thật: (1) Đổi ID/tên/biến thể/nghĩa/`uses`/giọng/khóa/ngoại lệ/xưng hô; giữ `SOURCE`/`RAW0`/Reader/lịch sử/đăng; cấu hình kín. (2) Trùng/mất/sai tầng. (3) ID gãy, tên cũ, trùng đích, đổi vai, pin ẩn tên; nêu mẫu. (4) `diagnose --json`; lô mở đối lát/chiếu/Direct (`w3-next --check-only` chưa đủ); cấm mở lô đóng. (5) Main sửa/kiểm lại; giữ backup tới QA+chốt; báo riêng Core/dữ liệu, cấm duyệt phần treo.
