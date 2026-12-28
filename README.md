<div align="center">

<p align="center">
  <img alt="Novel Workflow Unified (NWU) — Trung thành với nguyên tác, nhất quán thuật ngữ và đảm bảo chất lượng bản dịch" src="assets/nwu-cover-banner.png" width="100%" />
</p>

# Novel Workflow Unified (`NWU`)

**Dịch và biên tập truyện dài kỳ Trung → Việt (`100` đến `5.000+` chương) cùng AI — Trung thành với nguyên tác, nhất quán từng tên riêng và xưng hô từ chương đầu đến chương cuối.**

*Mã nguồn mở · Lưu trên máy · Phần dịch và biên tập không cần cài thư viện ngoài · Dùng ngay trong AI IDE bạn đã quen.*

[![CI](https://img.shields.io/github/actions/workflow/status/minseane/novel-workflow-unified/ci.yml?style=flat-square&label=CI)](https://github.com/minseane/novel-workflow-unified/actions/workflows/ci.yml)
![Python 3.11–3.15](https://img.shields.io/badge/Python-3.11%E2%80%933.15%20stdlib-3776AB?style=flat-square&logo=python&logoColor=white)
![Zero Dependencies](https://img.shields.io/badge/Th%C6%B0%20vi%E1%BB%87n%20ngo%C3%A0i-Kh%C3%B4ng%20c%E1%BA%A7n%20c%C3%A0i-15803D?style=flat-square)
![OS: Windows · macOS · Linux](https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-555555?style=flat-square)
![License: AGPL-3.0-only](https://img.shields.io/badge/License-AGPL--3.0--only-blue?style=flat-square)

[Vì sao dùng NWU?](#-vì-sao-người-dịch-cần-nwu) · [Trước & Sau khi dùng](#-khác-biệt-nhìn-thấy-ngay-trên-câu-chữ) · [Bắt đầu 60s](#-bắt-đầu-trong-60-giây) · [Điểm nổi bật](#-điểm-khiến-người-dịch-dùng-là-mê) · [6 quy trình dịch thuật chuyên nghiệp](#-6-quy-trình-dịch-thuật-chuyên-nghiệp) · [Chọn model AI](#chọn-model-ai-và-cách-chia-phiên-chat) · [Lệnh chat](#-lệnh-chat-hằng-ngày) · [10 bộ văn phong](#-10-bộ-văn-phong-mẫu-theo-thể-loại) · [FAQ](#-câu-hỏi-thường-gặp) · [Hướng dẫn (PDF VI)](docs/QUICK_START_VI.pdf) · [Guide (PDF EN)](docs/QUICK_START_EN.pdf) · [Hướng dẫn](START_HERE.md) · [Nâng cấp](UPGRADE.md)

> 📘 **Hướng dẫn sử dụng đầy đủ (PDF):** [Tiếng Việt (`docs/QUICK_START_VI.pdf`)](docs/QUICK_START_VI.pdf) · [English (`docs/QUICK_START_EN.pdf`)](docs/QUICK_START_EN.pdf) — đọc trực tiếp trên GitHub hoặc tải về thả thẳng vào khung chat của AI Agent để AI hướng dẫn từng bước.

</div>

---

## 💡 Vì sao người dịch cần NWU?

Khi dịch một bộ tiên hiệp, đô thị hay huyền huyễn dài hàng nghìn chương, người dịch thường gặp những khó khăn sau.

- **Tên riêng, cảnh giới và chiêu thức tự trôi:** Chương 15 gọi là *Thanh Vân Kiếm Quyết*, đến chương 240 lại nhảy thành *Kiếm pháp Mây Xanh*.
- **Xưng hô gãy mạch nhân vật:** Hai sư huynh đệ vừa vào sinh ra tử quay đi quay lại thành *cậu – tôi*, hoặc nhân vật nữ bị gọi nhầm đại từ giữa một đoạn đối thoại.
- **Câu văn dính khẩu khí Trung, đọc sượng tay:** Cụm như *"gắt gao nhìn chằm chằm"*, *"gà bay chó chạy"* hay cấu trúc bị nhồi định ngữ dài khiến độc giả tụt cảm xúc dù vẫn cần giữ nét Hán–Việt trang trọng.
- **File truyện thô lỗi chữ, rỗng ruột hoặc lệch chương:** Nguồn `TXT`, `EPUB`, `DOCX` tải từ nhiều nơi dễ lỗi font, trộn chương quảng cáo hoặc thiếu phần thân chương mà không kịp phát hiện trước lúc dịch.
- **Sửa hậu kiểm một chỗ sợ đụng nhầm công sức cũ:** Chỉnh lại một thuật ngữ hay góp ý của độc giả nhưng lại lo sửa đè lên những chương mình đã hoàn thiện hoặc đã đăng lên web.
- **Đứt mạch giữa chừng làm mất công, tốn tiền dịch lại:** Hết lượt AI hoặc nghỉ tay giữa lô dài, mở lại không biết chương nào đã kiểm sạch và chương nào còn sót.

**NWU** biến chính AI IDE bạn đang sử dụng (**Antigravity, Cursor, Claude Code, Codex…**) thành một quy trình biên tập truyện dài kỳ bài bản: giữ chặt nguyên tác, đồng bộ từ điển & xưng hô qua hàng nghìn chương và kiểm soát chất lượng bản dịch đến tận khâu xuất bản.

---

## ⚡ Khác biệt nhìn thấy ngay trên câu chữ

| ❌ Khi dịch rời rạc hoặc để AI tự chạy | ✅ Khi đi qua 6 quy trình của NWU |
| :--- | :--- |
| **Lệch nghĩa & dịch cứng:** *"Hắn gắt gao nhìn chằm chằm vào bóng lưng đang tiến hành di chuyển của đối phương, cả tòa đại điện nhất thời gà bay chó chạy."* | **Trung thành nguyên tác, mượt tiếng Việt:** *"Hắn nhìn chằm chằm bóng lưng đối phương đang bước đi, cả tòa đại điện lập tức náo loạn."* — Giữ trọn Hán–Việt hay, bỏ hẳn văn sượng. |
| **Trôi tên & nhảy xưng hô:** Chương 12 *Huyền Âm Tông · ta – ngươi*, sang chương 310 thành *Tông Môn Âm U · tôi – anh*. | **Nhất quán thuật ngữ và xưng hô:** Khóa cứng tên riêng, chức vị, chiêu thức và cặp xưng hô theo từng quan hệ nhân vật — từ đa nghĩa được tách riêng theo ngữ cảnh thật. |
| **Bỏ sót hoặc sửa đè mất kiểm soát:** Rớt chữ Hán, thiếu câu giữa chương dài, hoặc sửa thuật ngữ mới làm xáo trộn những chương đã đăng. | **Đảm bảo chất lượng bản dịch từ A đến Z:** Đối chiếu toàn bộ nguyên tác, kiểm định độc lập mọi chỗ đã sửa và những đoạn quan trọng cần giữ nguyên, sửa đúng phạm vi chương bạn chọn. |

---

## ⚡ Bắt đầu trong 60 giây

> 📘 **Tài liệu Hướng dẫn đầy đủ (PDF):** [Tiếng Việt (`docs/QUICK_START_VI.pdf`)](docs/QUICK_START_VI.pdf) · [English (`docs/QUICK_START_EN.pdf`)](docs/QUICK_START_EN.pdf) — đọc trực tiếp ngay trên GitHub hoặc tải về thả vào khung chat của AI Agent bất cứ lúc nào.

### Dịch trên máy tính

**1. Nhờ AI tải bộ công cụ và kiểm tra Python**

Mở Antigravity, Codex hoặc ứng dụng AI bạn dùng rồi gửi nguyên câu này.

> Kiểm tra Python 3.11–3.15 và cài nếu thiếu. Tải và kiểm tra bản phát hành NWU mới nhất từ https://github.com/minseane/novel-workflow-unified rồi giải nén vào thư mục NWU mới. Chỉ mình cách mở dự án và bắt đầu dùng.

<details>
<summary>Muốn tự tải bằng ZIP hoặc Git?</summary>

Mở [NWU trên GitHub](https://github.com/minseane/novel-workflow-unified), chọn bản mới nhất trong **Releases**, kéo xuống mục **Assets (Tệp tải xuống)**, tải tệp có tên kết thúc bằng `-source.zip`, giải nén vào thư mục đặt tên gọn như **NWU** rồi dùng **Mở thư mục** trong ứng dụng AI. Máy cần Python 3.11–3.15.

```bash
git clone https://github.com/minseane/novel-workflow-unified.git
cd novel-workflow-unified
python -B nwu.py --help
```

</details>

### 2. Dùng `NEW` để tạo hoặc tiếp nhận truyện

**Dùng `NEW` khi đưa một bộ truyện vào NWU lần đầu.** AI lập thư mục dự án, chốt nguồn, ngôn ngữ và văn phong. Nếu đang dịch dở, gửi kèm bản dịch, bảng thuật ngữ, quy tắc hoặc Skill đang dùng và báo rõ đã đăng đến chương nào.

- **Thông tin cần có** gồm tên truyện, thể loại, ngôn ngữ nguồn, ngôn ngữ đích và tệp bản gốc.
- **Nếu đã có lựa chọn**, cho biết bạn dùng AI Agent nào, mức hiểu nguyên tác và giọng văn bản dịch mong muốn.

**Bắt đầu nhanh**

> Hướng dẫn mình dùng NEW để tạo truyện từ tệp nguyên tác này và gợi ý cách dịch phù hợp.

**Khi đã có yêu cầu cụ thể**

> NEW Pháp Sư Cuối Cùng, kỳ ảo, Trung sang Việt. Mình dùng Antigravity, không biết ngoại ngữ. Dịch sát nghĩa, văn phong tự nhiên.

AI sẽ hỏi phần còn thiếu và cho xem thiết lập để bạn xác nhận trước khi tạo truyện. Khi đã có dự án truyện, sang đợt sau chỉ cần nêu bước, tên truyện và khoảng chương.

### Gemini Tasks và Google Drive

**Mẫu A** dành cho người dùng Antigravity trên máy tính kết hợp Gemini Tasks, đồng bộ dự án qua Google Drive. **Mẫu B** dành cho người chỉ dùng điện thoại, làm việc trực tiếp với Gemini Tasks và Google Drive.

### A. Antigravity trên máy tính + Gemini Tasks, đồng bộ qua Google Drive

1. Tải và cài [Google Drive cho máy tính (Google Drive for desktop)](https://www.google.com/drive/download/). Đăng nhập tài khoản Google bạn sẽ dùng trong Gemini Tasks.
2. Vào **Home**, bấm **Add more folders to sync** rồi chọn thư mục dự án đã giải nén. Chờ Drive đồng bộ xong.
3. Mở Gemini Tasks bằng tài khoản đó và gửi câu sau. Dùng tên thư mục thực tế nếu khác **NWU**.

> Đọc docs/GEMINI_TASK_USER_SKILL.md trong thư mục NWU trên Drive. Tạo hoặc cập nhật Saved Skill NWU cho tài khoản này bằng phần chung và mẫu A. Giữ nguyên mọi tệp trên Drive.

### B. Chỉ dùng điện thoại (Mobile-Only) · Cài trực tiếp trên Google Drive

Mở Gemini Tasks và gửi một tin nhắn. Gemini sẽ chuẩn bị thư mục và Saved Skill cho bạn.

> Cài bản phát hành NWU mới nhất trên Drive từ https://github.com/minseane/novel-workflow-unified theo docs/GEMINI_TASK_USER_SKILL.md trong gói nguồn. Dùng lại thư mục NWU hoặc tạo nếu thiếu. Tạo hoặc cập nhật Saved Skill NWU gồm phần chung và mẫu B rồi chỉ mình cách bắt đầu.

Xem [hướng dẫn Gemini Tasks](docs/GEMINI_TASK_USER_SKILL.md). Khi mẫu đổi, AI cập nhật Saved Skill nếu có công cụ hoặc gửi bạn mẫu thay thế. Nhắn “Nâng cấp NWU” để AI kiểm tra và áp dụng ngay khi an toàn. Mặc định AI kiểm tra bản mới mỗi 7 ngày.

> “Gemini, cập nhật Saved Skill NWU từ bản mới nhất trên GitHub. Giữ mẫu A hoặc B tôi đang dùng.”

**Dùng nhiều tài khoản Google để dịch truyện?**

1. Từ tài khoản Google sở hữu thư mục NWU, chia sẻ cả thư mục cho tài khoản Google khác bạn muốn dùng với Gemini Tasks và cấp quyền **Chỉnh sửa**.
2. Đăng nhập Gemini Tasks bằng tài khoản được chia sẻ. Nhờ Gemini tạo Saved Skill NWU theo mẫu A hoặc B mà tài khoản chủ thư mục đang dùng và chỉ rõ thư mục được chia sẻ.
3. Tài khoản được chia sẻ dùng NEW và W1–W6 như bình thường trong thư mục chung. Có thể chạy nhiều truyện song song. **Tuyệt đối không chạy song song cùng một truyện.**

**Mỗi chat mới trong Gemini Tasks, áp dụng cho cả A và B.** Chỉ cần gọi tên Skill và nói việc bạn muốn làm. Ví dụ:

> **NWU, W1 và W2 cho Pháp Sư Cuối Cùng, chương 11–50.**

AI sẽ đọc dữ liệu truyện và tiến độ trên Drive để tiếp tục công việc. Bạn có thể chuyển đổi giữa máy tính và điện thoại mà không cần thiết lập lại truyện. Ví dụ, sau khi dịch trên điện thoại, hãy chờ Drive đồng bộ xong rồi mới mở lô tiếp theo trên máy tính. Khi dùng Antigravity trên máy tính, mở thư mục dự án rồi nói bước, tên truyện và khoảng chương như trên.

### Antigravity Remote Control

Bật **Remote Control** trong **Cài đặt** của Antigravity trên máy tính. Trên điện thoại, mở [Antigravity](https://antigravity.google.com), đăng nhập cùng tài khoản và chọn **Remote**. Giữ máy tính bật và có mạng. Để máy không tự ngủ và ngắt điều khiển từ xa, mở **Cài đặt Windows**, **Hệ thống**, **Nguồn và pin** rồi đặt **Sleep** thành **Never** cho chế độ nguồn đang dùng. [Cài đặt chế độ ngủ trên Windows](https://support.microsoft.com/en-us/windows/experience/power-battery/power-settings-in-windows-11).

<!-- Mobile-Only / Gemini Tasks -->

---

## ✨ Điểm khiến người dịch dùng là mê

- **Dịch truyện:** AI dịch song song các chương bạn chọn theo từng cảnh, giữ đúng cách gọi và văn phong đã chốt.
- **Sạch văn dịch cứng mà không đánh mất chất Hán–Việt:** Không ép tỷ lệ Hán–Việt máy móc; NWU vừa loại bỏ lối nói sượng mặt chữ, lặp nghĩa, vừa bảo toàn những từ Hán–Việt đắt giá đúng sắc thái của từng dòng truyện.
- **Tiếp nhận gọn cả bộ truyện bạn đã dịch dở từ trước:** Bạn đã làm sẵn 200 chương kèm bảng từ riêng? NWU tiếp nhận nguyên tác, bản dịch cũ và từ điển hiện có, phân biệt rõ bản đã dịch (chưa đăng) với các chương thực sự đã đăng để bảo vệ và nối tiếp mượt mà.
- **Tôn trọng bản tự sửa tay & vá chọn lọc chương đã đăng:** Nếu bạn tự chỉnh câu chữ trong bản đọc rồi lưu lại, AI sẽ làm việc trực tiếp trên bản mới nhất đó (và báo rõ nếu có chỗ lệch nguyên tác); khi độc giả góp ý lỗi trên chương đã đăng, NWU vá đúng đoạn cần sửa và xuất riêng phần cập nhật mà không làm xáo trộn phần còn lại.
- **Nghỉ tay, tắt máy hay hết lượt AI vẫn nối lại đúng chỗ:** Tiến độ được giữ chắc chắn theo từng phần việc; khi sử dụng lại được, bạn chỉ cần nhắn AI làm tiếp để trợ lý kiểm tra phần đã lưu và nối tiếp đúng phần còn thiếu, không dịch lại hay soát lại phần đã xong.
- **Chốt nhẹ nhàng, trao đổi tự nhiên, không thuật ngữ rườm rà:** AI luôn diễn đạt rõ ràng bằng tiếng Việt tự nhiên, tự điều chỉnh độ chi tiết theo câu hỏi thực tế của bạn và gom đúng những điểm thật sự cần quyết định kèm một phương án khuyên dùng có lý do cụ thể — bận rộn chỉ cần gõ đồng ý một câu là chạy tiếp.
- **Mỗi bộ truyện nằm gọn một ngăn — Tách biệt từng dự án:** Làm song song truyện tu tiên, trinh thám lẫn đô thị trên các chat khác nhau, tên riêng và luật văn phong của bộ nào chỉ áp dụng đúng cho bộ đó.
- **Xuất thẳng thành phẩm chuẩn đăng web & đọc sách nền tối:** Xuất đúng chương hoặc khoảng bạn chọn thành tệp `TXT`, bộ tệp `TXT` chia cụm chuẩn đăng **Hako** (hoặc mẫu xuất tùy chỉnh), `Markdown` và `EPUB 3` nền tối. Mặc định giữ lời tác giả trừ khi bạn muốn ẩn.
- **Sửa đúng chỗ độc giả góp ý:** Xem câu gốc và câu đề xuất ngay cạnh nhau, tìm lỗi tương tự ở các chương khác rồi chọn những chỗ muốn sửa. Chẳng hạn, *“Chương 12 và 15, đổi ‘anh’ thành ‘thầy’ trong lớp. Giữ chỗ tôi sửa tay, chỉ xuất lại hai chương này.”*
- **Chú thích ngay bên câu đang đọc:** Giải thích một điển tích, tên chiêu thức hay cách chơi chữ ngay tại chỗ. Khi xuất sách, bạn có thể giữ chú thích trong dòng, gom xuống cuối chương hoặc ẩn đi. Với EPUB, người đọc có thể bấm vào chú thích để xem.
- **Dịch chữ trên ảnh.** “Việt hóa bìa và banner. Giữ kiểu chữ, màu và bố cục gốc. Chỉ thay chữ, không vẽ lại mặt hay làm mịn tranh.” Lưu bản mới riêng, giữ nguyên bản gốc.
- **Vẽ minh họa.** Gửi đoạn truyện hoặc chỉ rõ cảnh bạn muốn vẽ. “Bà đưa thư mỉm cười, chìa lá thư có dấu sáp đỏ. Con rồng cúi đầu, nhẹ nhàng ngậm lấy mép thư. Vẽ bằng mực và màu nước, khung ngang 3:2.”
- **Thiết kế bìa.** “Đọc chương 1–100 rồi làm bìa dọc. Gợi mâu thuẫn chính nhưng đừng tiết lộ kết cục. Chừa chỗ cho tên truyện và kiểm tra khi thu nhỏ.”
- **Giữ đúng nhân vật.** “Giữ mặt, tóc và trang phục của bà đưa thư ở ảnh 1. Lấy nét mực và màu nước từ ảnh 2. Vẽ bà ngồi đọc thư trên lưng rồng, nhìn từ bên cạnh.” Nếu vẽ nhiều cảnh, có thể xin bảng mẫu nhân vật ở vài góc nhìn.
- **Nếu phiên chat không có công cụ vẽ.** Nêu tên công cụ bạn sẽ dùng, chẳng hạn Google Flow, Nano Banana Web hoặc Midjourney. “Soạn prompt cho Google Flow để vẽ cảnh bà đưa thư và rồng. Ghi rõ tỉ lệ khung hình, thứ tự tải ảnh mẫu, mỗi ảnh dùng để làm gì và những chi tiết cần giữ.” [Xem ví dụ ở trang 6](docs/QUICK_START_VI.pdf#page=6).
- **Tải chương từ link Hako.** Gửi link để xem mục lục, chọn cả truyện, tập hoặc chương cần tải và định dạng TXT, Markdown hay EPUB. “Tải chương 10–25 thành EPUB, giữ chú thích.”
- **Đăng và cập nhật nhanh trên Hako (Fast Hako):** Chỉ cần **gửi link trang truyện trên Hako** (hệ thống nhận cả link trang truyện `/truyen/...`, `/ai-dich/...`, `/sang-tac/...` lẫn link quản trị `/action/series/{id}/manage`, tự suy phân mục từ link chương cùng ID trên chính trang đó mà không thêm GET) cùng dải chương. Bốn lệnh gọn (`publish map`, `publish push`, `publish edit`, `publish admin`) và một sổ duy nhất (`publish/hako_ledger.json`) hỗ trợ đăng lô 1–20 chương chữ thuần (tối đa 5 MB), tạo lẻ chương có HTML/ảnh/chú thích/`***`, và sửa đúng mảnh trên nền hiện hành mà không dội cả bản local lên web.
- **Ảnh minh họa & ImgBB:** Khi bạn giao đăng chương kèm ảnh, trợ lý ưu tiên link HTTPS trực tiếp bạn gửi (gồm cả tệp `LINK_ANH_IMGBB*.txt` cũ) hoặc URL đã lưu trong sổ Hako. Chỉ khi cần tải ảnh cục bộ chưa có link, trợ lý mới cần khóa ImgBB (`IMGBB_API_KEY` hoặc `user_config/hako_config.json["imgbb_api_key"]`). Truyện toàn chữ, link trực tiếp, xem trước hay chỉ sửa chữ đều không hỏi khóa. Nếu thiếu khóa, trợ lý hướng dẫn ngắn:
  > “1. Đăng nhập [ImgBB](https://imgbb.com). 2. Vào [trang API](https://api.imgbb.com), bấm **Get API key**. Bạn có thể dán khóa vào cuộc trò chuyện riêng này để mình lưu giúp và đăng tiếp. Hoặc tự tải ảnh lên ImgBB rồi gửi link trực tiếp.”
  Thành công chỉ báo “Đã lưu khóa ImgBB”, không in ngược khóa. Khi sửa chữ, ảnh cũ được giữ nguyên; chỉ đổi/thêm ảnh khi bạn yêu cầu rõ (`--allow-image-change`). Bạn vẫn có thể tự tải ảnh lên ImgBB hoặc đổi ảnh trên web làm phương án dự phòng.
- **Quản lý chương:** Sửa tên, nội dung hoặc trạng thái hoàn thành, chuyển chương sang tập khác, xếp lại thứ tự và xóa. Khi chọn nhiều chương trong cùng một tập để xóa, Hako xử lý từng chương. Chương cũ có thể chuyển sang chờ duyệt.
- **Quản lý tập và chú thích:** Tạo tập, đổi tên, xếp lại tập hoặc xóa tập trống. Thêm, sửa, chuyển vị trí hoặc gỡ chú thích ngay trong chương. Bạn có thể chuẩn bị bản đăng trong Gemini Tasks rồi tự đăng trên nền tảng truyện, hoặc chuyển sang máy tính và nhờ AI đăng chương trên Hako.

---

## 🔄 6 quy trình dịch thuật chuyên nghiệp

> **Mở đầu một lần (`NEW`):** Dành cho khi bắt đầu một truyện mới (hoặc tiếp nhận bộ bạn đã dịch dở) từ `TXT`, `EPUB`, `DOCX` — chọn thể loại, giọng văn và định dạng xuất bản mong muốn và chốt khung làm việc chỉ trong một lượt hỏi đáp ngắn.

Sau khi mở truyện, bạn có thể lấy bản đọc ngay sau W4. W5 dành cho góp ý hoặc xuất thêm. Trước khi đóng lô, AI luôn rà W6.

> **Mỗi truyện chỉ chạy một lô tại một thời điểm.** Ví dụ, đợi lô chương 101–200 xong rồi mới chạy lô 201–300. Các truyện khác nhau có thể chạy song song.

<p align="center">
  <img alt="Sơ đồ 6 quy trình dịch thuật chuyên nghiệp của Novel Workflow Unified: Làm sạch nguồn, Nhất quán thuật ngữ và xưng hô, Dịch linh hoạt 2 chế độ, Soát song ngữ và kiểm định độc lập, Sửa theo góp ý và xuất chương, Đúc kết bài học" src="assets/nwu-workflow-hero.svg" width="100%" />
</p>

### 1. Làm sạch truyện gốc & Dựng bản đồ chương (`W1`)
- **Mục đích:** Biến tệp truyện thô từ nhiều nguồn hoặc nhiều định dạng (`TXT`, `EPUB`, `DOCX`) thành bản gốc tiếng Trung sạch sẽ, tách chương và chia dòng chuẩn chỉnh.
- **Giá trị thực tế:** Chuyển đổi bảng mã không mất chữ, giữ trọn dấu ngắt cảnh, bắt sớm chương chỉ có tiêu đề/thiếu nội dung hoặc tiêu đề giả do trang truyện cào nhầm trước khi bạn mất công đưa vào dịch. Khi nguồn sạch, khớp dải, không có phần loại bỏ và bạn đã giao cả W1+W2, AI báo kết quả rồi đi tiếp sang W2; nếu chỉ giao W1 hoặc có điểm bẩn/mơ hồ/bị loại, AI dừng chờ bạn chốt. Bạn cũng có thể nhờ AI làm sạch quảng cáo, watermark và dòng rác cho toàn bộ tệp nguyên tác (tạo bản sạch riêng, giữ nguyên bản gốc) mà không cần bắt đầu W1 hay dịch truyện.

### 2. Nhất quán thuật ngữ, tên riêng & Xưng hô (`W2`)
- **Mục đích:** Quét toàn bộ phạm vi chương sắp dịch, đối chiếu với bảng từ điển cũ và mạch truyện ngay trước đó để gom đủ tên nhân vật, địa danh, cảnh giới, chiêu thức, giới tính và cặp xưng hô mới phát sinh.
- **Giá trị thực tế:** Phân tách rõ từ nhiều nghĩa theo từng ngữ cảnh thay vì thay thế cứng nhắc, bảo vệ cụm từ dài để không bị chữ ngắn đè mất nghĩa, trình bảng thuật ngữ dễ đọc để bạn chốt rồi kiểm sẵn sàng trước khi vào dịch.

### 3. Dịch theo mạch văn cảnh (`W3`)
- **Cách làm:** Mở chat mới, nêu tên truyện và dải chương. AI dịch từ nguyên tác tiếng Trung sang tiếng Việt.
- **Giọng văn:** AI bám nguyên tác từng cảnh và quy ước của truyện. Bạn góp ý khi đọc và sửa ở W4, W5.

### 4. Soát đối chiếu nguyên tác & Kiểm định độc lập (`W4`)
- **Mục đích:** Mở phiên chat mới sau W3 để AI đối chiếu toàn bộ phạm vi bản dịch với nguyên tác (gồm cả độ tự nhiên dưới góc nhìn độc giả), tự sửa các lỗi rõ cùng nguyên nhân, rồi chạy một lượt kiểm định độc lập trên toàn bộ chỗ đã sửa và những đoạn quan trọng cần giữ nguyên.
- **Giá trị thực tế:** Bắt sạch chữ Hán còn sót, lỗi thiếu câu, sai nghĩa, nhảy xưng hô, chữ Hán–Việt sượng khó hiểu và văn dịch cứng; đọc rõ ngữ cảnh trước khi sửa (tuyệt đối không thay mù hàng loạt), báo cáo ví dụ trước/sau để bạn góp ý ngay và chốt bản đọc (kể cả khi không có lỗi).

> **Lấy bản đọc sau W4, chạy W6 rồi đóng lô**
> “Chốt W4. Gửi mình bản đọc chương 11–50 kèm TXT cho Hako / EPUB. Kiểm tra đủ tệp. Nếu không cần sửa hay xuất thêm, bỏ qua W5. Chạy W6 rồi đóng lô.”
>
> Nếu không cần tệp, chỉ cần nhắn “Chốt W4, không cần xuất tệp. Bỏ qua W5, chạy W6 rồi đóng lô.”
> Nếu không có bài học mới, AI báo gọn rồi đóng lô.

### 5. Sửa theo góp ý và xuất chương (`W5`)
- **Mục đích:** Mở chat mới khi cần góp ý bản dịch. Bạn có thể gửi thêm ý kiến của độc giả qua nhiều lượt. Nếu chỉ cần đăng hoặc cập nhật trên Hako, cứ yêu cầu trong chat hiện tại.
- **Giá trị thực tế:** Khoanh đúng phạm vi cần sửa thay vì chạy lại cả bộ; giữ nguyên phần đang đúng và xuất ra tệp `TXT`, tệp `TXT` chia cụm chuẩn đăng **Hako**, mẫu xuất tùy chỉnh, `Markdown` và `EPUB 3` nền tối (mặc định giữ lời tác giả trừ khi bạn chọn ẩn).

### 6. Đúc kết bài học cho lô sau (`W6`)
- **Mục đích:** Tổng hợp nguyên nhân gốc từ những lỗi thực tế đã gặp ở các bước trước để nâng cấp bộ quy tắc **cho riêng truyện này** (không tự sửa bộ mẫu chung hay hệ thống lõi).
- **Giá trị thực tế:** Chỉ giữ lại bài học cho những lỗi thật sự hay lặp, bỏ qua lỗi vặt cá biệt để hồ sơ luôn gọn nhẹ, giúp các lô chương tiếp theo dịch mượt và chính xác ngay từ nháp đầu tiên. AI rà W6 ngay trong chat W5 hoặc chat hiện tại nếu bỏ qua W5.

---

## Chọn model AI và cách chia phiên chat

Bạn chỉ cần chọn model AI và Effort (mức suy luận) cho Main Agent (AI điều phối). Nếu ứng dụng hỗ trợ, Main Agent tự giao việc và chọn model cho từng Subagent (AI phụ trách một phần việc).

- **Mid-tier · Cân bằng** · Helium, Sonnet. Dùng cho **W1–W6**, lượt đọc thử mù ở NEW/Upgrade `v2` và **mặc định cho Independent QA ở W2/W4/W6 (1–3 người ngang hàng, effort High)**.
- **High-tier · Cao cấp** · Neon, Opus. **Ưu tiên cho Main và QA chính ở NEW** (và QA chính khi làm mới hồ sơ `v2` cũ ở Upgrade). Với W2/W4/W6, chỉ dùng khi cảnh cực khó hoặc bạn yêu cầu rõ.

Ở NEW và khi làm mới hồ sơ `v2` cũ ở Upgrade, khi truyện có lựa chọn riêng và đủ lượt cho cả hai tầng, một người tầm trung đọc thử hồ sơ mà chưa biết nhận định của Main. Main sửa lỗi đã kiểm chứng rồi giao người khác soát độc lập với nguyên tác. Nếu chỉ có một tầng hoặc một lượt, một người kiểm độc lập làm cả hai việc. Ở W6, nếu thay đổi Profile, Canon hoặc Domain, người kiểm đọc cả ba trong cùng lượt QA.

| Chặng | Model | Effort và việc cần làm |
|---|---|---|
| NEW | High-tier | High. Ưu tiên chốt nền, vai vế, xưng hô, giọng truyện và QA chính (đọc thử mù Mid-tier High; có thể dùng Mid-tier cho Main khi cần tiết kiệm hạn mức). |
| W1–W2 · Nguồn và thuật ngữ | Mid-tier | High. Làm sạch nguồn, thống nhất tên và thuật ngữ. |
| W3 · Dịch | Mid-tier | High. Dịch theo thuật ngữ và giọng văn đã chốt. |
| W4 · Soát bản dịch | Mid-tier | High. Đối chiếu bản dịch với nguyên tác; QA độc lập mặc định 1–3 người ngang hàng mid-tier High. |
| W5 · Sửa và xuất tệp | Mid-tier | High. Sửa theo góp ý, xuất chương theo định dạng bạn chọn hoặc chạy Fast Hako. |
| W6 · Rút kinh nghiệm | Mid-tier | High. Dùng High-tier ngoại lệ khi tìm nguyên nhân lỗi phức tạp lặp qua nhiều lô. |

**Ít khi cần XHigh. AI có thể suy luận lâu hơn, tốn thêm hạn mức mà bản dịch chưa chắc hay hơn.**

**Khi nào nên đổi model?**  
Hạn chế đổi model giữa chat vì AI có thể mất cache (bộ nhớ đệm) và tốn hạn mức để đọc lại lịch sử. Cache cũng có thể hết hạn sau khi nghỉ lâu. Chờ AI trả lời xong rồi hãy đổi model hoặc Effort.

**Đang làm dở và chat sắp đầy · Dùng /compact**  
Nếu ứng dụng hỗ trợ, gõ /compact khi đã dùng 65–75% context (ngữ cảnh). Đừng chờ tới 85–90%. Sau khi nén, nhờ AI đọc lại tiến độ đã lưu. Nhắc lại những gì bạn chỉ chốt trong chat.

> “Kiểm tra phần đã lưu rồi dịch tiếp.”

**Khi nào nên mở chat mới?**  
Mở chat mới ở W1, W3, W4 và W5. Làm W2 cùng chat với W1, W6 cùng chat với W5.  
Chờ AI lưu xong rồi chuyển chat. Nếu đổi thiết bị, hãy đợi Drive đồng bộ xong trước khi làm tiếp.

> “W1 Pháp Sư Cuối Cùng, chương 11–50.”

**Hết hạn mức (429) hoặc bị ngắt giữa chừng**  
Chờ có lại hạn mức hoặc kết nối rồi nhắn tiếp trong cùng chat. Bạn không cần làm lại từ đầu.

> “Làm tiếp nhé.”

**Bốn cách tiết kiệm hạn mức**  
1. Chọn model và Effort phù hợp với từng chặng theo bảng trên.  
2. Khi chỉ hỏi nhanh, giảm Effort và giữ nguyên model để tận dụng cache.  
3. Gom câu hỏi, lỗi và góp ý vào một tin nhắn. Ghi rõ chương và đoạn cần sửa.  
4. Mở chat mới như hướng dẫn ở trên. Để context quá đầy sẽ tốn hạn mức và khiến AI làm việc kém hiệu quả.  

---

## 💬 Lệnh chat hằng ngày

Bạn luôn có thể trò chuyện bằng tiếng Việt tự nhiên, hoặc gõ nhanh các lệnh sau trong AI IDE:

| Lệnh | Công dụng chính |
|---|---|
| `NEW` | Mở một bộ truyện mới hoặc tiếp nhận bộ truyện đã dịch dở từ trước |
| `W1` | Nạp, làm sạch nguồn thô và dựng bản đồ chương cho lô mới |
| `W2` | Quét từ mới, chốt tên riêng, thuật ngữ và xưng hô từng cặp nhân vật |
| `W3` | Dịch song song toàn bộ phạm vi đã chọn theo nguyên tác và thuật ngữ đã chốt. |
| `W4` | Mở chat mới để soát đối chiếu nguyên tác, kiểm định độc lập và chốt bản đọc |
| `W5` | Sửa hậu kiểm theo góp ý, xuất `TXT Hako` / `MD` / `EPUB 3` hoặc đăng Hako theo yêu cầu |
| `W6` | Rà trước khi đóng lô và lưu bài học mới cho riêng truyện này |
| `upgrade` | “Nâng cấp NWU lên bản mới nhất, sao lưu rồi gỡ các hướng dẫn cũ đã được gộp mà tôi chưa sửa.” [UPGRADE.md](UPGRADE.md) |

---

## 🎭 10 bộ văn phong mẫu theo thể loại

Khi mở truyện mới, bạn có thể chọn **1 thể loại chính** (và tối đa **2 màu sắc kết hợp**) để NWU dựng sẵn bộ khung xưng hô, nhịp văn và cảnh báo lỗi dịch đặc thù:

| Bộ mẫu có sẵn | Phù hợp với dòng truyện nào? |
|---|---|
| **Tiên hiệp / Tu chân** | Tu luyện, cảnh giới, tông môn, pháp bảo, đại chiến huyền huyễn |
| **Cổ đại / Triều đình / Điền văn** | Quan trường, cung đấu, gia đấu, sinh hoạt thường nhật cổ phong |
| **Đô thị / Hiện đại / Ngôn tình** | Tình cảm, công sở, giới giải trí, học đường, đời sống thành thị |
| **Võng du / Đồng nhân / Hệ thống** | Game thực tế ảo, bảng kỹ năng hệ thống, đồng nhân anime/manga/game |
| **Mạt thế / Vô hạn lưu** | Sinh tồn tận thế, phó bản luân hồi, dị năng, quy tắc sinh tử |
| **Trinh thám / Hình sự / Pháp y** | Phá án, điều tra hiện trường, suy luận logic, thuật ngữ giám định |
| **Thần thoại / Cthulhu** | Bí ẩn Tây phương, cổ thần, giáo phái, kinh dị siêu hình |
| **Linh dị / Kinh dị dân gian** | Ma quái, phong tục kỳ bí, trừ tà, không khí u ám Á Đông |
| **Lịch sử / Khoa kỹ / Cơ giáp** | Dã sử, cải cách kỹ thuật, quân sự, cơ giáp, khoa học viễn tưởng |
| **Đa thể loại / Phá cách** | Truyện pha trộn nhiều thế giới quan hoặc phá vỡ khuôn mẫu thông thường |

Chi tiết danh sách xem tại [presets/README.md](presets/README.md). Bộ mẫu chỉ tạo điểm xuất phát cho lô đầu tiên; mọi cách gọi và giọng văn rút ra từ chính nguyên tác truyện của bạn luôn được ưu tiên cao nhất và mẫu mới không bao giờ tự ghi đè truyện đang làm.

---

## ❓ Câu hỏi thường gặp

- **Muốn sửa chương đã đăng trên Hako thì có phải đăng lại cả tập không?**  
  Bạn chỉ cần gửi link trang truyện (hoặc link quản trị) và nêu rõ chương, chỗ cần sửa. Ví dụ, *“Chương 23, sửa tên An thành Anh. Giữ ảnh và chú thích.”* AI chỉ cập nhật đúng đoạn đã duyệt ngay trên bài hiện có.
- **Tôi không biết lập trình có dùng được NWU không?**  
  Được. Bạn chỉ làm việc bằng tiếng Việt tự nhiên trong khung chat của AI IDE; mọi thao tác rà file và xuất bản đều chạy tự động phía sau.
- **NWU yêu cầu mô hình AI cụ thể nào?**  
  Không khóa mô hình hay nhà cung cấp nào. Bạn chọn trực tiếp mô hình mình muốn trong phần cài đặt của AI IDE.
- **Truyện thô và bản dịch của tôi có bị tải lên mạng hoặc đẩy nhầm lên GitHub không?**  
  Không. Mặc định tệp truyện, bảng từ điển và bản dịch chỉ nằm trên ổ cứng của bạn và được Git bỏ qua. Ứng dụng AI, app ngoài hoặc Google Drive (nếu bạn sử dụng) tuân theo chính sách dữ liệu riêng của từng dịch vụ.
- **Đứt quãng giữa lô dài hoặc hết lượt AI giữa chừng có bị làm lại từ đầu không?**  
  Không. Tiến độ được ghi lại theo từng phần việc dưới máy; khi sử dụng lại được, bạn chỉ cần nhắn AI làm tiếp để hệ thống kiểm tra phần đã lưu và nối tiếp đúng phần còn thiếu. Nếu gặp lỗi hệ thống không thể khắc phục, bạn có thể nhờ AI tổng hợp thông tin lỗi để báo cáo qua GitHub hoặc thông báo cho nhà phát triển.
- **Khi nào chọn NWU và khi nào dùng UNTW?**  
  **NWU** tập trung chuyên sâu và tối ưu từng ly cho dịch **Trung → Việt (`zh → vi`)**. Nếu bạn cần dịch nhiều cặp ngôn ngữ khác nhau (`ja/ko/en → en/vi/zh`…) cùng hàng loạt app ngoài khác, hãy xem **[Universal Novel Translation Workflow (UNTW)](https://github.com/minseane/universal-novel-translation-workflow)**.
- **Nâng cấp phiên bản NWU mới có làm mất truyện và luật riêng của tôi không?**  
  Khi nâng, AI cập nhật hệ thống và mẫu cho truyện mới, giữ nguyên truyện cũ. Sau đó AI mở lại hướng dẫn nâng cấp mới và hỏi gọn một lần cho các bộ `v1` cần chuyển cấu trúc (sao lưu và kiểm độc lập sau khi ghi) lẫn các bộ `v2` tạo từ bản cũ cần làm mới hồ sơ (kiểm độc lập hai tầng trước khi ghi, tự hoãn bộ đang mở lô `W2–W5`). Bạn vẫn có thể sửa nhẹ và xuất lại ngay. Xem [cách nâng cấp](UPGRADE.md).

---

<details>
<summary><strong>🌐 English Overview (For International Users)</strong></summary>

**Novel Workflow Unified (`NWU`)** is a local-first, Python-stdlib editorial and quality-assurance workflow package built specifically for long-running **Chinese-to-Vietnamese (`zh → vi`)** novel translation inside AI coding editors (Antigravity, Cursor, Claude Code, Codex, and compatible hosts).

- **Core Focus:** Faithful to the original Chinese source, consistent term & pair-wise pronoun usage across thousands of chapters, natural Vietnamese prose without robotic calques, and targeted updates for already published chapters.
- **6 Dedicated Workflows:**
  1. **`W1` (`W1`) — Source Cleanup & Chapter Mapping:** Normalize `TXT`, `EPUB`, and `DOCX` raw files losslessly, preserve scene breaks, flag empty/stub chapters early, and confirm the source report before moving on.
  2. **`W2` (`W2`) — Terminology & Pronoun Locking:** Mine characters, skills, factions, ranks, and pair-wise pronouns in the same chat as `W1` with context-aware disambiguation and compound-term protection before drafting.
  3. **`W3` · Translate the story.** Translate the selected chapters in parallel, following the original scenes and approved terminology.
  4. **`W4` (`W4`) — Source Review & Independent QA:** In a fresh chat, check the full batch against the original, fix related errors, and run a genuine independent review on all edits and important passages that should stay unchanged before sign-off.
  5. **`W5` (`W5`) — Reader-Feedback Fixes & Multi-Format Publishing:** Apply targeted post-release fixes, export `TXT`, split Hako `TXT` bundles, `Markdown`, or dark-mode-ready `EPUB 3`, or publish/update on Hako on request.
  6. **`W6` (`W6`) — Cross-Batch Learning:** Promote recurring real root-cause lessons into scoped rules for this novel only.

</details>

<details>
<summary><strong>🛠️ Tài liệu chuyên sâu &amp; Dành cho Nhà phát triển (Power Users &amp; Verification)</strong></summary>

- **Tài liệu vận hành & hướng dẫn:** [START_HERE.md](START_HERE.md) · [UPGRADE.md](UPGRADE.md) · [AGENTS.md](AGENTS.md) · [CONTRIBUTING.md](CONTRIBUTING.md)
- **Đặc tả quy trình chuẩn:** [NEW](workflow/stages/NEW.md) · [W1 Source](workflow/stages/W1_SOURCE.md) · [W2 Terminology](workflow/stages/W2_TERMINOLOGY.md) · [W3 Direct](workflow/stages/W3_DIRECT.md) · [W4 Reader QA](workflow/stages/W4_READER_QA.md) · [W5 Correction & Export](workflow/stages/W5_CORRECTION_EXPORT.md) · [W6 Learning](workflow/stages/W6_LEARNING.md)
- **Tham chiếu kỹ thuật:** [COMMUNICATION_PROTOCOL.md](workflow/COMMUNICATION_PROTOCOL.md) · [CLI_INTERFACE.md](workflow/helpers/CLI_INTERFACE.md) · [SCHEMA_CONSUMER_MATRIX.md](workflow/schemas/SCHEMA_CONSUMER_MATRIX.md) · [CHANGELOG.md](CHANGELOG.md)

Chạy kiểm tra toàn bộ hệ thống (`Python 3.11–3.15`, thư viện chuẩn):

```bash
python -B nwu.py --version
python -B nwu.py diagnose --json
python -B tools/export_public_nwu.py --verify-only --source-only --dest .
python -B -W error::DeprecationWarning -m unittest discover -s workflow/tests -v
```

</details>

---

## 📄 Giấy phép & Quyền sở hữu nội dung

- **Giấy phép phần mềm:** GNU Affero General Public License v3.0 only (**`AGPL-3.0-only`**) — xem [LICENSE](LICENSE), [NOTICE](NOTICE), [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) và [CONTRIBUTING.md](CONTRIBUTING.md).
- **Output Ownership:** NWU claims no copyright or copyleft over user source texts, glossaries, style guides, or translated outputs solely because they were generated or processed with NWU. All rights and obligations in the underlying source works, third-party materials, and any output containing substantial portions of NWU program code remain governed by their respective terms.

W5 · Khi muốn tự đăng web trên điện thoại hoặc lưu bản đăng tay, nhắn “Xuất chương 150–169 thành TXT cho Hako (chia 20 chương mỗi tệp).” Khi đăng trực tiếp trên máy tính, chỉ cần gửi link trang truyện trên Hako (hoặc link quản trị) kèm dải chương để trợ lý chạy Fast Hako (`publish map`, `publish push`, `publish edit`, `publish admin`).
