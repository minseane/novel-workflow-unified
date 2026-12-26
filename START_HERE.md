# Dịch truyện Trung sang Việt với NWU

[Hướng dẫn nhanh tiếng Việt](docs/QUICK_START_VI.pdf) · [English](docs/QUICK_START_EN.pdf) · [Dùng Gemini Tasks (Hybrid & Điện thoại)](docs/GEMINI_TASK_USER_SKILL.md)

## Tôi nên gửi gì trước?

Trên máy tính, dùng [câu mẫu cài NWU](README.md#dịch-trên-máy-tính), rồi mở thư mục chứa `nwu.py` trong ứng dụng AI có thể đọc tệp và chạy Python. Với Gemini Tasks, gửi một trong [hai câu mẫu A/B](docs/GEMINI_TASK_USER_SKILL.md).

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
| **Kiểm nguồn · `W1`** | Xác định edition, làm sạch nguồn, kiểm biên chương và chỗ thiếu thật. **Nguồn sạch, khớp dải, không xóa và đã giao W1+W2 thì báo rồi đi tiếp.** Nếu chỉ giao W1 hoặc có chỗ bẩn/mơ hồ/loại trừ thì chờ bạn chốt. | “So chương 701 với cuối chương 700. Giữ lời tác giả và cho mình xem phần nghi là quảng cáo.” |
| **Thuật ngữ & giọng · `W2`** | Đọc hết dải, gom tên riêng/xưng hô/đa nghĩa và tự kiểm. AI tự xử lý mục đủ căn cứ, trình lựa chọn kèm đề xuất và **chờ bạn chốt W2** rồi kiểm sẵn sàng trước W3. | “Đối chiếu tên và vai vế với bản cũ. Khi trực bến gọi đội trưởng, về nhà gọi chị. Hỏi mình nếu hai nguồn khác nhau.” |
| **Dịch · `W3`** | **Dịch trực tiếp:** một người dịch **mẫu 5 chương đầu** trong phạm vi (lô ngắn dùng hết lô), **chờ bạn góp ý/chốt mẫu** (trừ khi bạn bảo dịch thẳng), sửa mẫu và truyền thay đổi rồi dịch liền phần còn lại.<br>**Bản dịch sẵn:** nếu bạn tự dịch bên ngoài rồi gửi tệp, AI kiểm kỹ thuật và gắn nguyên bản để soát ở W4. | “Dịch trực tiếp chương 701–720, làm mẫu 5 chương đầu trước để mình duyệt giọng.” |
| **Biên tập & kiểm độc lập · `W4`** | Mở **phiên mới sau W3**, AI soát song ngữ toàn phạm vi (tích hợp góc nhìn độc giả thuần Việt) trên bản nháp, rồi cho người kiểm độc lập rà toàn bộ thay đổi thật cùng những chỗ giữ nguyên có hệ quả. **Luôn báo và chờ bạn chốt W4** kể cả khi không còn tranh chấp. Phản hồi trong lúc soát được sửa ngay trong W4. | “Soát song ngữ chương 701–720, xem rõ ai trả đèn cho ai, giữ câu đã đúng và cho mình xem chỗ cần chốt.” |
| **Sửa & xuất · `W5`** | Sửa đúng yêu cầu trên bản hiện hành (có thể kéo dài nhiều lượt trong phiên riêng) và/hoặc xuất đúng chương, định dạng hay thao tác Hako khi được giao. | “Mình vừa sửa đoạn cuối chương 701. Kiểm chỗ liên quan rồi chỉ xuất TXT chương 701 và 703, để 702 lại. Chưa đăng.” |
| **Ghi nhớ · `W6`** | Rà trước khi đóng lô, trong chat W5 hoặc ngay trong chat hiện tại nếu bỏ W5. Chỉ cập nhật tri thức trong phạm vi truyện. | “Lưu cách gọi lúc trực bến cho riêng truyện này, giữ ngoại lệ trong hồi tưởng.” |

Mở tệp đã xuất để kiểm tên chương, câu đầu/cuối, lời tác giả và chú thích. Sau khi bạn chốt W4, AI giao bản đọc đúng phạm vi. Nếu muốn đóng lô và không cần sửa hay xuất thêm, AI bỏ qua W5, rà W6 rồi đóng lô.

## Dừng, chuyển máy hoặc bị ngắt

> Tạm dừng Bến Đèn. Báo tệp nào đã lưu, chương cuối đã soát và việc đang chờ. Đừng chạy lại cả lô.

Khi mở lại ở phiên mới, nêu tên truyện, thư mục và việc muốn tiếp tục. AI kiểm phiên còn sống và tệp thật trên đĩa trước khi giao lại phần chưa xong. Nếu hai bản cùng tên khác nội dung, yêu cầu so chỗ khác nhau trước khi ghi.

**Mẫu A** dành cho người dùng Antigravity trên máy tính kết hợp Gemini Tasks, đồng bộ dự án qua Google Drive. **Mẫu B** dành cho người chỉ dùng điện thoại, làm việc trực tiếp với Gemini Tasks và Google Drive. Mặc định AI gom lưu Drive một lần cuối phiên (hoặc sớm hơn khi bạn yêu cầu/cần bảo toàn công việc); không hỏi lại quyền ghi đã rõ. Duyệt bản dịch chưa tự cấp quyền ghi đè Drive hay đăng web.

Từ tài khoản Google sở hữu thư mục NWU, chia sẻ cả thư mục cho tài khoản Google khác bạn muốn dùng với Gemini Tasks và cấp quyền **Chỉnh sửa**. Đăng nhập Gemini Tasks bằng tài khoản được chia sẻ. Nhờ Gemini tạo Saved Skill NWU theo mẫu A hoặc B mà tài khoản chủ thư mục đang dùng và chỉ rõ thư mục được chia sẻ. Tài khoản được chia sẻ dùng NEW và W1–W6 như bình thường trong thư mục chung. Có thể chạy nhiều truyện song song. **Tuyệt đối không chạy song song cùng một truyện.** Ví dụ, sau khi dịch trên điện thoại, hãy chờ Drive đồng bộ xong rồi mới mở lô tiếp theo trên máy tính.

Muốn đọc trên Google Docs, nhắn “Xuất bản đọc chương 11–50 thành Google Docs và gửi mình link.”

**Dịch chữ trên ảnh.** Gửi bìa hoặc thư mục ảnh và nhắn “Chuyển chữ sang tiếng Việt, giữ nét tranh và bản gốc.” Tùy công cụ sẵn có, AI lưu bản mới vào nơi bạn chọn hoặc thư mục ảnh của truyện và gửi liên kết.

**Vẽ minh họa.** Gửi đoạn truyện hoặc chỉ rõ cảnh bạn muốn vẽ. “Bà đưa thư mỉm cười, chìa lá thư có dấu sáp đỏ. Con rồng cúi đầu, nhẹ nhàng ngậm lấy mép thư. Vẽ bằng mực và màu nước, khung ngang 3:2.”

**Thiết kế bìa.** “Đọc chương 1–100 rồi làm bìa dọc. Gợi mâu thuẫn chính nhưng đừng tiết lộ kết cục. Chừa chỗ cho tên truyện và kiểm tra khi thu nhỏ.”

**Giữ đúng nhân vật.** “Giữ khuôn mặt và trang phục ở ảnh 1, dùng nét vẽ của ảnh 2. Đổi sang cảnh tựa lan can uống trà.” Nếu vẽ nhiều cảnh, bạn có thể yêu cầu bảng mẫu nhân vật từ nhiều góc.

Nếu phiên chat không có công cụ vẽ, hãy nhờ AI soạn câu lệnh kèm thứ tự ảnh mẫu để dùng ở công cụ khác. [Xem ví dụ ở trang 6](docs/QUICK_START_VI.pdf#page=6).

## Đưa bản đã duyệt lên trang truyện (Hako)

> “Đăng chương 150–169 vào tập 2 trên trang truyện Hako này. Chương 155 có hai ảnh đã lưu sẵn, đặt đúng chỗ rồi đối chiếu lại.”

Bạn chỉ cần **gửi link trang truyện trên Hako** (hệ thống nhận cả link trang truyện như `/truyen/...`, `/ai-dich/...`, `/sang-tac/...` lẫn link quản trị `/action/series/{id}/manage`, tự suy phân mục từ link chương cùng ID trên chính trang đó mà không thêm GET) cùng dải chương và việc cần làm. Khi đích và dải đã rõ, trợ lý thực hiện thẳng qua Fast Hako (chỉ còn 4 lệnh: `publish map`, `publish push`, `publish edit`, `publish admin` và một sổ `publish/hako_ledger.json`). Nếu bạn chỉ xin xem trước hoặc có chỗ mơ hồ, trợ lý sẽ dừng ở phần đó.

**Ảnh minh họa & ImgBB.** Khi bạn giao đăng chương kèm ảnh, trợ lý ưu tiên dùng link HTTPS trực tiếp bạn gửi (kể cả tệp `LINK_ANH_IMGBB*.txt` cũ) hoặc URL đã lưu trong sổ Hako. Chỉ khi cần tải tệp ảnh cục bộ chưa có link, trợ lý mới cần khóa ImgBB (`IMGBB_API_KEY` hoặc `user_config/hako_config.json["imgbb_api_key"]`). Truyện toàn chữ, link trực tiếp, xem trước hay chỉ sửa chữ đều không hỏi khóa. Nếu thiếu khóa, trợ lý sẽ hướng dẫn ngắn hai bước:
> “1. Đăng nhập [ImgBB](https://imgbb.com). 2. Vào [trang API](https://api.imgbb.com), bấm **Get API key**. Bạn có thể dán khóa vào cuộc trò chuyện riêng này để mình lưu giúp và đăng tiếp. Hoặc tự tải ảnh lên ImgBB rồi gửi link trực tiếp.”
Thành công chỉ báo “Đã lưu khóa ImgBB”, không in ngược khóa. Khi sửa chữ trên chương đã đăng, ảnh cũ được giữ nguyên; chỉ khi bạn yêu cầu rõ thêm/đổi ảnh thì trợ lý mới thay đúng vị trí (`--allow-image-change`). Bạn vẫn có thể tự tải ảnh lên ImgBB hoặc đổi ảnh trên web làm phương án dự phòng.

| Bạn cần | Trợ lý thực hiện |
| --- | --- |
| Lấy bản được phép sử dụng | Xem mục lục trước, chọn tập, khoảng hoặc từng chương; tiếp tục từ thư mục đã lưu hoặc dựng lại TXT, Markdown và EPUB 3 ngoại tuyến. |
| Giữ chú thích | Ghi `[[note: lời giải thích]]` ngay sau cụm từ. Khi xuất, giữ trong dòng, chuyển xuống cuối chương hoặc bỏ khỏi bản xuất theo yêu cầu (EPUB 3 hỗ trợ liên kết chú thích). |
| Ghép sổ và đăng (`map` / `push`) | Đối chiếu chương đang có với sổ Hako; đăng lô 1–20 chương chữ thuần (tối đa 5 MB) hoặc tạo lẻ chương có HTML, ảnh, chú thích hay dòng bắt đầu bằng `***`. |
| Sửa, quản trị và xóa (`edit` / `admin`) | Sửa đúng mảnh trên nền hiện hành của Hako (giữ nguyên ảnh và chú thích trừ khi được yêu cầu đổi), di chuyển, sắp thứ tự, tạo/đổi tên/xóa tập rỗng, gắn chú thích (≤500 ký tự) và xóa chương theo ID (phân biệt đang chờ điều hành viên với đã xóa). |

**Trên điện thoại**, bạn có thể xuất bộ tệp TXT chia 20 chương (`w5-export`) để tự đăng bằng trình duyệt. **Trên PC**, thao tác cần đăng nhập dùng Playwright và hồ sơ trình duyệt riêng bên ngoài thư mục đồng bộ (chẩn đoán nhanh bằng `publish admin doctor`, có `"imgbb_configured"`). Không gửi cookie hoặc mật khẩu qua chat. Nếu kết quả mạng chưa rõ, trợ lý đối chiếu lại bằng `publish map` thay vì gửi lặp. Xuất tệp không tự đánh dấu chương đã đăng.

---

## Khi muốn nâng cấp

> “Nâng cấp NWU lên bản mới nhất, sao lưu rồi gỡ các hướng dẫn cũ đã được gộp mà tôi chưa sửa.”

Khi nâng cấp, AI sao lưu rồi gỡ các hướng dẫn cũ đã được gộp và cập nhật mẫu cho truyện mới. Các truyện của bạn giữ nguyên. Bạn vẫn có thể sửa nhẹ hoặc xuất lại truyện đã hoàn thành ngay. Sau khi nâng cấp, bạn có thể chọn truyện cần sắp gọn hoặc dọn cấu hình cũ ngay hoặc để khi dịch tiếp mới làm. AI sao lưu và kiểm tra theo đúng phạm vi bạn chọn, giữ nguyên tên nhân vật, cách xưng hô và bản dịch cũ. Xem [hướng dẫn nâng cấp và khôi phục](UPGRADE.md).

## Giấy phép và quyền với thành phẩm

- **Giấy phép phần mềm:** GNU Affero General Public License v3.0 only (**`AGPL-3.0-only`**) — xem [LICENSE](LICENSE), [NOTICE](NOTICE) và [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
- **Output Ownership (theo chuẩn FSF):** NWU claims no copyright or copyleft over user source texts, glossaries, style guides, or translated outputs solely because they were generated or processed with NWU. All rights and obligations in the underlying source works, third-party materials, and any output containing substantial portions of NWU program code remain governed by their respective terms. *(Nói gọn: dùng NWU không làm áp copyleft AGPL-3.0 lên bản dịch hay từ điển bạn tạo ra, đồng thời NWU không tuyên bố quyền sở hữu bản dịch vượt quá quyền hợp pháp đối với tác phẩm nguồn.)*
