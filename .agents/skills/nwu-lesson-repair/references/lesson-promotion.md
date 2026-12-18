# Chẩn đoán nguyên nhân và đặt bài học đúng chỗ (`nwu-lesson-repair`)

Tài liệu tra cứu đi kèm [W6_LEARNING.md](../../../../workflow/stages/W6_LEARNING.md) và [SKILL.md](../SKILL.md).

---

## 1. Bảng chẩn đoán nhanh: lỗi xảy ra → đối chiếu gì → hành động nhỏ nhất hữu ích

| Tình huống thực tế | Cần đối chiếu | Hành động nhỏ nhất hữu ích |
|---|---|---|
| **Dịch sai tên riêng / danh hiệu** | Nguồn, edition, lựa chọn đã chốt của người dùng và danh sách alias. | Sửa đúng nghĩa trong `MASTER_GLOSSARY.json` và rà các cụm ghép dài nhất liên quan (như họ *Madara*). |
| **Ngoại lệ đã có nhưng người dịch không thấy** | Gói W2 / cửa sổ W3 thực sự đã truyền lúc đó (không suy từ `MASTER` hôm nay). | Sửa khâu chọn lọc, alias hoặc cách cấp tri thức trong quyền; tránh chép cùng một câu thành ba bản ở ba tệp. |
| **Đầu vào đã rõ nhưng câu dịch trượt xưng hô / chủ thể** | Lượt thoại, người nói, nhóm đại diện, người nghe và câu kề. | Sửa cục bộ câu dịch; chỉ bổ sung ví dụ đối lập ngắn vào `CANON_STYLE.md` hoặc `DOMAIN_ERRORS_AND_LORE.md` nếu lỗi có khả năng lặp. |
| **Câu đúng bị cảnh báo hoặc bị sửa oan** | Vị trí dòng thật, đoạn đích nhỏ nhất và điều kiện cảnh báo của radar. | Bổ sung `NEGATIVE_KEEP.jsonl` hẹp đúng vị trí/đoạn nhỏ nhất (tách riêng chương và `L<n>`); không khóa cả câu hay miễn trừ cả chương. |
| **Bộ quét bỏ sót lỗi dấu/placeholder hoặc lỗi parser chung** | Chuỗi gốc, tệp sau xử lý và hành vi helper. | Sửa văn bản trong phạm vi truyện; lập báo cáo lỗi công cụ chung tách riêng (không dính văn bản truyện), **không** tự sửa mã Core từ W6. |
| **Nhầm edition / nguồn lặp heading / vạch ngang giữa cảnh** | Nguồn gốc, `CHAPTER_MAP.csv` và `NOVEL_PROFILE.json`. | Bảo toàn cả hai bản, chốt lại định danh và cập nhật `NOVEL_PROFILE.json` / `false_heading_guards` cho các dải kế tiếp (không tự tách lại lịch sử). |

---

## 2. Bốn ví dụ chuẩn để phân biệt đúng cách học

1. **Dạy hướng quan hệ, không cấm đoán (*Mì Bò — C1002*):** Mì Bò gọi nhóm đối thủ là **“các ngươi”** ở C1002 là đúng, dù cách xưng đó sai khi nói với game thủ đồng minh → ghi rõ **hướng quan hệ và trường hợp đối lập** trong `CANON_STYLE.md`, không thêm vào blacklist.
2. **Chốt mặc định có điều kiện (*Genshin C483 & C816*):** Tách hai tên có ích nhưng *"Tán Binh"* và *"Balladeer"* chưa nhất quán → chốt một cách gọi mặc định phù hợp truyện khi đủ căn cứ, cho phép đại từ khi rõ vai, hỏi người dùng nếu chạm khóa đã chốt; không áp canon thử nghiệm sang truyện khác.
3. **Không mở việc từ con số cũ (*Genshin C361–600 — 深淵司鐸*):** Bảng W3 cũ từng còn 42 mục tạm dù 26 việc chuyển W4 đã xong, trong đó `深淵司鐸` vẫn ghi *"Tư Tế Vực Sâu"* dù `MASTER_GLOSSARY.json` đã chốt *"Linh Mục Vực Sâu"* → chỉ mở việc từ phản hồi, câu hỏi và kết quả hiện hành, không chạy theo số đếm tồn đọng.
4. **Ngoại lệ hẹp đúng tác dụng (*NC — NK-NC-001 / NK-NC-003*):** Lưu nguyên câu Việt vừa có thể che lầm hay làm tưởng cảnh báo đã tắt, vừa cản W5 sửa vế khác đúng quyền → tách 3 việc: khóa đoạn đích nhỏ nhất có nghĩa, định vị riêng chương + `L<n>`, và chỉ bỏ qua tín hiệu radar khớp đúng lần xuất hiện cùng điều kiện.

---


Ghi quyết định bền ngay tại nơi sử dụng. Sửa trực tiếp CANON_STYLE.md cho giọng và xưng hô, DOMAIN_ERRORS_AND_LORE.md cho lore và bẫy nghề. Không ép đọc cả hai. Tên theo nghĩa và mốc dùng patch term. NEGATIVE_KEEP.jsonl là lời dặn có lý do ở đúng vị trí. Nếu quyết định đổi, cập nhật lời dặn cũ. Với lỗi lặp, phân biệt tri thức sai, cấp thiếu và áp dụng sai. Thử ca đối lập trước khi dạy. Lỗi Core báo riêng.
