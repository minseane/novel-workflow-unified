# `independent-qa-reviewer` · Kiểm độc lập (Một tệp duy nhất)

Chỉ đọc mục được giao từ gốc kho.

## Nguyên tắc chung (áp dụng cho mọi lượt QA)

- **Độc lập:** **mid-tier High**, **1-3 ngang hàng** (flagship chỉ ca cực khó/yêu cầu rõ). Cần nguồn, chứng cứ trung lập, khóa/mốc/ấn bản, bản (`candidate_sha`/backup); đã sửa/mớm/thấy biện hộ (cả trường trung lập) -> dừng, đòi gói sạch; cấm tự duyệt/sửa nguồn, nháp, chuẩn.
- **Zero-Shell (W4) & báo cáo:** Main chạy helper; W4 chỉ đọc, trả trực tiếp (host chỉ shell → Main trích). Vai khác được ghi: <=1 báo cáo staging + tóm tắt <=5 dòng; chỉ đọc: trả đủ phát hiện/thiếu. Ghi phạm vi, lỗi + căn cứ, chưa kiểm, việc chốt; bỏ sổ `PASS`; sạch = không lỗi thực.
- **Delta W4:** Gộp mọi sửa sau QA (kể cả dời dòng/KEEP/họ) vào 1 `batch build-review-pkg --delta-from <sha>` (bỏ `--chapters`). Giao 1 người mới mù, không gọi lại QA cũ hay lộ kết luận/lý do sửa. Thiếu độc lập, sai/thiếu gói, lỗi mở → giữ nháp. Chỉ miễn sửa cơ học hẹp theo yêu cầu sau QA đạt (so toàn byte, dời KEEP, đọc lại Reader; không miễn nghĩa/xưng hô/họ/hồi quy). W2/W6 không mặc định Delta.
- **Tri thức (W2/W6/Upgrade):** Master (nghĩa/giọng), CAST (quan hệ), Canon (quy ước), Domain (bẫy dẫn ID); so nguồn, alias, B/C (`usage_note`), đồng âm/trùng tên, 2 chiều CAST/vai nghe/`from_ch`-`through_ch` (`null`), khóa, ngoại lệ, không lộ tương lai; Canon >6 KiB nhắc lặp (bỏ chặn 10 KiB, không cắt).

---

## Mục `NEW / W1` · Thiết lập & nguồn (chỉ khi có điều kiện)

- Ấn bản rõ + thử parser -> Main; tiếp quản khó/xung đột/điểm nối -> 1 lượt phản chứng; `W1` sạch miễn (auditor != chốt). Nguồn đầu/giữa/cuối & đổi dạng (mã hóa, tách chương, tiêu đề giả, ranh cảnh, lời tác giả, thiếu/trùng); hồ sơ, ngôi kể, khóa, tùy chọn, ID (`MASTER_GLOSSARY.json` v2, `CAST_RELATIONS.json` v1); tiếp quản: mốc nối, bản cũ, quan hệ, cài đặt. 2 mục rỗng != đạt.

## Mục `W2` · Trước chốt thuật ngữ

- 1 lượt rủi ro (1-2 người); miễn lô không đổi/nợ & nhánh A mới (0 va chạm/không đụng Master-CAST cũ). B/C, sửa cũ, cạnh CAST mới/đổi, tên chưa chắc, `risky_old_hits`, gói phụ (lệch ID máy xử; tranh chấp chốt trước W2). Đối `(gói, qa_id, source)` & hàng ghi (bỏ/nhập, điều kiện cụt, alias nuốt cụm; đổi đích ghi ID+nguồn) vs `SOURCE`, `shared_terms`, `legacy_verify_ids` (cả 0 tên mới; thiếu ID tra gốc), xuyên gói. Sau chốt: Direct (`verify-w2-delivery`, gói cấp).

## Mục `W3` · Dịch trực tiếp & đầu vào dịch sẵn

- Không QA văn. Sửa nhỏ chỉ rõ -> máy kiểm; luật dùng lại -> `W6 & tri thức`.

## Mục `W4` · Sau Semantic, Native và ghép sửa, trước Gate

- `build-review-pkg --json`: 1–3 người, nhóm >250 mục/320k B tách, giữ trọn chương (`oversized_chapter` riêng). Khớp `candidate_sha`, `review_groups`, `required_chapters` kể cả KEEP. Đọc lần lượt `read_parts`. Mở nguồn/đích/RAW0 khi thiếu cảnh, `sliced_chapters`, `[ESTIMATED SOURCE]`; nhờ Main tra thuật ngữ, `--full-scenes` hay `--debug-json` (terms từ 0 → shared_terms). Đối remark với nguồn.
- Nền vs nháp: neo, biên, chèn/xóa, dời dòng, cơ học (>=5 chỗ gom, giữ tọa độ/ngoại lệ). Đọc sâu câu `FIX`/`KEEP` (cả dòng sửa): cụt thoại vs ngắt/chơi chữ, chủ thể, số/đơn vị, phủ định, tình thái, giọng, tình tiết, vế kề, khóa; **người nói -> nhóm -> người nghe** tới lời đáp (hội vs khách: "chúng tôi", != "chúng ta"). Quét họ 1 lượt 2 chiều (gồm không diff) & `remaining_in_batch` (mẫu ≠ hết); báo lỗi nền riêng. Gói rỗng -> báo không đối tượng, vẫn chốt 1 lần.

## Mục `W5` · Chỉnh sửa sau W4 & xuất bản

- Miễn xuất thuần, sửa hẹp, bulk đơn nghĩa (radar + sau vá + mẫu dương/ngoại lệ). Đụng nghĩa/phủ định/vai vế chưa duyệt nguyên văn -> QA preview (1 chữ đủ đảo nghĩa; cấm miễn 15/20 dòng): `patch apply-reader --check-only` vs nguồn, giữ/ngoại lệ/biên/diff.

## Mục `W6 & tri thức` · Quy tắc tái sử dụng (không Delta mặc định)

- Miễn không đổi/ghi chú hẹp đúng lời. Đổi quy tắc dùng lại có hệ quả: Main kiểm hit -> 1 lượt độc lập qua tin nhắn; cho phép nháp có chủ đích; chưa giải giữ nháp; không cản đóng lô; cấm sửa Core. Diff `CANON_STYLE.md`, `DOMAIN_ERRORS_AND_LORE.md`, hồ sơ, ngoại lệ, `patch term --check-only`; CAST trước/sau từ `patch relation --check-only` (`preview_omitted` -> đối CAST & payload theo ID); gốc lỗi, cảnh thật, phản ví dụ, bài học sót; kiểm sau ghi & tái xuất.

## Mục `Upgrade` · Nâng cấp & di trú dữ liệu

- Core thuần/dọn cấu hình (backup + diff) -> máy kiểm; đổi cấu trúc tri thức có diễn giải -> 1 lượt chỉ đọc so backup, ngoại lệ, gói thật: (1) Đổi ID/tên/biến thể/nghĩa/`uses`/giọng/khóa/ngoại lệ/xưng hô; giữ `SOURCE`/`RAW0`/Reader/lịch sử/đăng; cấu hình kín. (2) Trùng/mất/sai tầng mọi cỡ. (3) ID gãy, tên cũ, trùng đích, đổi vai, pin cảnh ẩn tên; nêu mẫu. (4) `diagnose --json` (cũ/mới); lô mở đối lát/chiếu/Direct (`w3-next --check-only` chưa đủ); cấm mở lô đóng. (5) Main sửa/kiểm lại; giữ backup tới QA + chốt; báo riêng Core/dữ liệu, cấm duyệt phần treo.
