# Dịch truyện Trung sang Việt với NWU

[Hướng dẫn nhanh tiếng Việt](docs/QUICK_START_VI.pdf) · [English](docs/QUICK_START_EN.pdf) · [Dùng Gemini Tasks (Hybrid & Điện thoại)](docs/GEMINI_TASK_USER_SKILL.md)

## Tôi nên gửi gì trước?

Mở thư mục chứa `nwu.py` trong ứng dụng AI có thể đọc tệp và chạy Python. Nếu bạn dùng Gemini Tasks trên máy tính hoặc điện thoại, xem hướng dẫn và mẫu Skill A/B tại [docs/GEMINI_TASK_USER_SKILL.md](docs/GEMINI_TASK_USER_SKILL.md).

Gửi một yêu cầu tự nhiên như sau:

> NEW Bến Đèn. Mình đã dịch đến chương 700. Đây là đoạn kết bản Việt, bảng tên và bản gốc mới. Hãy tìm chỗ nối, giữ cách gọi của hai chị em và chuẩn bị thiết lập truyện.

- **Với truyện mới:** Chỉ cần tên truyện, nguồn gốc và giọng văn bạn muốn. AI sẽ đọc dữ liệu thật qua 2 lượt nghiên cứu, **trình thiết lập để bạn chốt một lần trước khi khởi tạo**, rồi chạy kiểm tra parser ngay trên nguồn thật trước khi vào `W1`.
- **Với truyện đang làm trong NWU:** Nêu tên thư mục và việc hoặc dải chương muốn làm tiếp.
- **Nếu chỉ cần làm một việc lẻ** (làm sạch nguồn, tách tệp, đọc một đoạn, sửa bản cũ, xuất lại vài chương hoặc ghi một bài học): Nói thẳng việc cần làm, AI đi thẳng vào việc đó.

Nếu máy chưa chạy được, nhờ AI kiểm tra Python từ 3.11 đến 3.15 và chạy `python -B nwu.py diagnose` trong thư mục đã giải nén. Giữ nguyên bản gốc khi thử.

## Đường đi mặc định & các điểm bạn quyết định

| Chặng | Việc AI làm và điểm bạn chốt | Ví dụ có thể gửi ngay |
| --- | --- | --- |
| **Khởi tạo · `NEW`** | Hai lượt nghiên cứu trên dữ liệu thật, **chốt thiết lập một lần trước khi khởi tạo**, rồi kiểm parser thật. | “NEW Bến Đèn, đô thị, Trung sang Việt. Đây là file nguồn, mình muốn giọng tự nhiên.” |
| **Kiểm nguồn · `W1`** | Xác định edition, làm sạch nguồn, kiểm biên chương và chỗ thiếu thật. **Luôn báo và chờ bạn chốt W1**, kể cả khi nguồn sạch. Nếu bạn giao chung W1+W2 thì chạy tiếp W2 ngay trong cùng phiên sau chốt. | “So chương 701 với cuối chương 700. Giữ lời tác giả và cho mình xem phần nghi là quảng cáo.” |
| **Thuật ngữ & giọng · `W2`** | Đọc hết dải, gom tên riêng/xưng hô/đa nghĩa và tự kiểm. AI tự xử lý mục đủ căn cứ, trình lựa chọn kèm đề xuất và **chờ bạn chốt W2** rồi xuất đúng đầu vào cho W3. | “Đối chiếu tên và vai vế với bản cũ. Khi trực bến gọi đội trưởng, về nhà gọi chị. Hỏi mình nếu hai nguồn khác nhau.” |
| **Dịch · `W3`** | **App ngoài (TBL, AiNiee, LinguaGacha, GalTransl…):** nhận gói chuẩn, chờ bạn trả bản dịch thật rồi kiểm kỹ thuật và giữ `RAW0` bất biến.<br>**Dịch trực tiếp (Direct):** một người dịch **mẫu 5 chương đầu** trong phạm vi (lô ngắn dùng hết lô), **chờ bạn góp ý/chốt mẫu** (trừ khi bạn bảo dịch thẳng), sửa mẫu và truyền thay đổi rồi dịch liền phần còn lại. | “Dịch trực tiếp chương 701–720, làm mẫu 5 chương đầu trước để mình duyệt giọng.” |
| **Biên tập & kiểm độc lập · `W4`** | Mở **phiên mới sau W3**, AI soát song ngữ toàn phạm vi (tích hợp góc nhìn độc giả thuần Việt) trên bản nháp, rồi cho người kiểm độc lập rà toàn bộ thay đổi thật cùng những chỗ giữ nguyên có hệ quả. **Luôn báo và chờ bạn chốt W4** kể cả khi không còn tranh chấp. Phản hồi trong lúc soát được sửa ngay trong W4. | “Soát song ngữ chương 701–720, xem rõ ai trả đèn cho ai, giữ câu đã đúng và cho mình xem chỗ cần chốt.” |
| **Sửa & xuất · `W5`** | Sửa đúng yêu cầu trên bản hiện hành (có thể kéo dài nhiều lượt trong phiên riêng) và/hoặc xuất đúng chương, định dạng hay thao tác Hako khi được giao. | “Mình vừa sửa đoạn cuối chương 701. Kiểm chỗ liên quan rồi chỉ xuất TXT chương 701 và 703, để 702 lại. Chưa đăng.” |
| **Ghi nhớ · `W6`** | Phiên riêng cho học đầy đủ hoặc lưu bài học nhỏ tại chỗ — không bắt buộc chạy sau mỗi lần xuất. Chỉ cập nhật tri thức trong phạm vi truyện. | “Lưu cách gọi lúc trực bến cho riêng truyện này, giữ ngoại lệ trong hồi tưởng.” |

Mở tệp đã xuất để kiểm tên chương, câu đầu/cuối, lời tác giả và chú thích. Nếu đợt làm kết thúc ở W4, sau khi bạn chốt, AI xuất Reader đúng dải bạn giao và đóng đợt gọn — không tự đăng web và không ép mở W5/W6.

## Dừng, chuyển máy hoặc bị ngắt

> Tạm dừng Bến Đèn. Báo tệp nào đã lưu, chương cuối đã soát và việc đang chờ. Đừng chạy lại cả lô.

Khi mở lại ở phiên mới, nêu tên truyện, thư mục và việc muốn tiếp tục. AI kiểm phiên còn sống và tệp thật trên đĩa trước khi giao lại phần chưa xong. Nếu hai bản cùng tên khác nội dung, yêu cầu so chỗ khác nhau trước khi ghi.

Khi dùng **Gemini Tasks + Google Drive**, xem đầy đủ mẫu A (Hybrid) và mẫu B (chỉ điện thoại) tại [docs/GEMINI_TASK_USER_SKILL.md](docs/GEMINI_TASK_USER_SKILL.md). Mặc định AI gom lưu Drive một lần cuối phiên (hoặc sớm hơn khi bạn yêu cầu/cần bảo toàn công việc); không hỏi lại quyền ghi đã rõ nhưng vẫn tôn trọng xác nhận bắt buộc của ứng dụng. Duyệt bản dịch chưa tự cấp quyền ghi đè Drive hay đăng web.

**Dịch chữ trên ảnh.** Gửi bìa hoặc thư mục ảnh và nhắn “Chuyển chữ sang tiếng Việt, giữ nét tranh và bản gốc.” Tùy công cụ sẵn có, AI lưu bản mới vào nơi bạn chọn hoặc thư mục ảnh của truyện và gửi liên kết.

**Vẽ minh họa.** Gửi đoạn truyện hoặc chỉ rõ cảnh bạn muốn vẽ. “Bà đưa thư mỉm cười, chìa lá thư có dấu sáp đỏ. Con rồng cúi đầu, nhẹ nhàng ngậm lấy mép thư. Vẽ bằng mực và màu nước, khung ngang 3:2.”

**Thiết kế bìa.** “Đọc chương 1–100 rồi làm bìa dọc. Gợi mâu thuẫn chính nhưng đừng tiết lộ kết cục. Chừa chỗ cho tên truyện và kiểm tra khi thu nhỏ.”

**Giữ đúng nhân vật.** “Giữ khuôn mặt và trang phục ở ảnh 1, dùng nét vẽ của ảnh 2. Đổi sang cảnh tựa lan can uống trà.” Nếu vẽ nhiều cảnh, bạn có thể yêu cầu bảng mẫu nhân vật từ nhiều góc.

Nếu phiên chat không có công cụ vẽ, hãy nhờ AI soạn câu lệnh kèm thứ tự ảnh mẫu để dùng ở công cụ khác. [Xem ví dụ ở trang 6](docs/QUICK_START_VI.pdf#page=6).

## Đưa bản đã duyệt lên trang truyện (Hako)

> “Xem trước việc đăng chương 21–24 vào tập 2. Chương 22 có chú thích, giữ đúng vị trí. Chưa gửi gì lên Hako.”

Bạn chỉ cần nói rõ truyện và việc cần làm. Trợ lý chuẩn bị tệp, đối chiếu đúng tập và ID chương rồi trình phần sẽ thay đổi trước khi gửi. Nếu một chương cần giữ định dạng hoặc chú thích, tách chương đó khỏi lô TXT tạo mới.

Tải ảnh lên [ImgBB](https://imgbb.com) hoặc trang lưu ảnh có link trực tiếp. Gom mã HTML hoặc link ảnh vào một tệp, ghi rõ đoạn cần chèn rồi gửi AI. “Chèn ảnh vào đúng đoạn trong chương, đăng lên Hako và kiểm lại vị trí.”

| Bạn cần | Trợ lý thực hiện |
| --- | --- |
| Lấy bản được phép sử dụng | Xem mục lục trước, chọn tập, khoảng hoặc từng chương; tiếp tục từ thư mục đã lưu hoặc dựng lại TXT, Markdown và EPUB 3 ngoại tuyến. |
| Giữ chú thích | Ghi `[[note: lời giải thích]]` ngay sau cụm từ. Khi xuất, giữ trong dòng, chuyển xuống cuối chương hoặc bỏ khỏi bản xuất theo yêu cầu (EPUB 3 hỗ trợ liên kết chú thích). |
| Đăng và sửa | Tạo một chương hoặc một lô TXT từ 1 đến 20 chương, tối đa 5 MB. Sửa theo ID trên nền hiện hành của Hako, di chuyển, sắp thứ tự, thêm/sửa/dời neo hoặc gỡ chú thích. |
| Quản lý tập và xóa | Tạo, đổi tên, sắp xếp tập; chỉ xóa tập rỗng. Xóa chương theo từng ID đã đối chiếu, phân biệt đã xóa với đang chờ điều hành viên xử lý, không tự xóa bình luận. |

**Trên điện thoại**, bạn có thể chuẩn bị bản xuất để tự đăng bằng trình duyệt. Với **Hybrid**, chuyển gói đã xuất sang PC và kiểm SHA-256 trước khi chạy. **Trên PC**, thao tác cần đăng nhập dùng Playwright và hồ sơ trình duyệt riêng bên ngoài thư mục đồng bộ. Không gửi cookie hoặc mật khẩu qua chat. Trước khi gửi, trợ lý luôn xem trước (`publish manage` hoặc `publish sync --packet`) và chỉ chạy `--apply` khi có xác nhận rõ đúng đích và thao tác. Nếu kết quả mạng chưa rõ, trợ lý đối chiếu lại thay vì gửi lặp. Xuất tệp không tự đánh dấu chương đã đăng.

---

## Khi muốn nâng cấp

Gửi `upgrade` để kiểm tra bản phát hành mới, xem trước các tệp Core sẽ đổi và giữ nguyên toàn bộ truyện, bảng tên và tùy chỉnh riêng. Xem chi tiết cách nâng cấp và khôi phục tại [UPGRADE.md](UPGRADE.md).

## Giấy phép và quyền với thành phẩm

- **Giấy phép phần mềm:** GNU Affero General Public License v3.0 only (**`AGPL-3.0-only`**) — xem [LICENSE](LICENSE), [NOTICE](NOTICE) và [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
- **Output Ownership (theo chuẩn FSF):** NWU claims no copyright or copyleft over user source texts, glossaries, style guides, or translated outputs solely because they were generated or processed with NWU. All rights and obligations in the underlying source works, third-party materials, and any output containing substantial portions of NWU program code remain governed by their respective terms. *(Nói gọn: dùng NWU không làm áp copyleft AGPL-3.0 lên bản dịch hay từ điển bạn tạo ra, đồng thời NWU không tuyên bố quyền sở hữu bản dịch vượt quá quyền hợp pháp đối với tác phẩm nguồn.)*
