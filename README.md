<div align="center">

<p align="center">
  <img alt="Novel Workflow Unified (NWU) — Trung thành với nguyên tác, nhất quán thuật ngữ và đảm bảo chất lượng bản dịch" src="assets/nwu-cover-banner.png" width="100%" />
</p>

# Novel Workflow Unified (`NWU`)

**Dịch và biên tập truyện dài kỳ Trung → Việt (`100` đến `5.000+` chương) cùng AI — Trung thành với nguyên tác, nhất quán từng tên riêng và xưng hô từ chương đầu đến chương cuối.**

*Mã nguồn mở · Lưu 100% trên máy · Không cần cài thư viện ngoài · Dùng ngay trong AI IDE bạn đã quen.*

[![CI](https://img.shields.io/github/actions/workflow/status/minseane/novel-workflow-unified/ci.yml?style=flat-square&label=CI)](https://github.com/minseane/novel-workflow-unified/actions/workflows/ci.yml)
![Python 3.11–3.15](https://img.shields.io/badge/Python-3.11%E2%80%933.15%20stdlib-3776AB?style=flat-square&logo=python&logoColor=white)
![Zero Dependencies](https://img.shields.io/badge/Th%C6%B0%20vi%E1%BB%87n%20ngo%C3%A0i-Kh%C3%B4ng%20c%E1%BA%A7n%20c%C3%A0i-15803D?style=flat-square)
![OS: Windows · macOS · Linux](https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-555555?style=flat-square)
![License: AGPL-3.0-only](https://img.shields.io/badge/License-AGPL--3.0--only-blue?style=flat-square)

[Vì sao dùng NWU?](#-vì-sao-người-dịch-cần-nwu) · [Trước & Sau khi dùng](#-khác-biệt-nhìn-thấy-ngay-trên-câu-chữ) · [Bắt đầu 60s](#-bắt-đầu-trong-60-giây) · [Điểm nổi bật](#-điểm-khiến-người-dịch-dùng-là-mê) · [6 quy trình dịch thuật chuyên nghiệp](#-6-quy-trình-dịch-thuật-chuyên-nghiệp) · [Lệnh chat](#-lệnh-chat-hằng-ngày) · [10 bộ văn phong](#-10-bộ-văn-phong-mẫu-theo-thể-loại) · [FAQ](#-câu-hỏi-thường-gặp) · [Hướng dẫn (PDF VI)](docs/QUICK_START_VI.pdf) · [Guide (PDF EN)](docs/QUICK_START_EN.pdf) · [Hướng dẫn](START_HERE.md) · [Nâng cấp](UPGRADE.md)

> 📘 **Hướng dẫn sử dụng đầy đủ (PDF):** [Tiếng Việt (`docs/QUICK_START_VI.pdf`)](docs/QUICK_START_VI.pdf) · [English (`docs/QUICK_START_EN.pdf`)](docs/QUICK_START_EN.pdf) — đọc trực tiếp trên GitHub hoặc tải về thả thẳng vào khung chat của AI Agent để AI hướng dẫn từng bước.

</div>

---

## 💡 Vì sao người dịch cần NWU?

Dịch thử 5–10 chương bằng AI rất dễ. Nhưng bắt tay làm một bộ tiên hiệp, đô thị hay huyền huyễn dài hàng nghìn chương thì hầu hết người dịch đều vấp đúng những cái bẫy này:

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
| **Lệch nghĩa & dịch cứng:** *"Hắn gắt gao nhìn chằm chằm vào bóng lưng đang tiến hành di chuyển của đối phương, cả tòa đại điện nhất thời gà bay chó chạy."* | **Trung thành nguyên tác, mượt tiếng Việt:** *"Hắn nhìn chằm chằm bóng lưng đối phương đang khuất dần, cả tòa đại điện lập tức náo loạn."* — Giữ trọn Hán–Việt hay, bỏ hẳn văn sượng. |
| **Trôi tên & nhảy xưng hô:** Chương 12 *Huyền Âm Tông · ta – ngươi*, sang chương 310 thành *Tông Môn Âm U · tôi – anh*. | **Nhất quán thuật ngữ và xưng hô:** Khóa cứng tên riêng, chức vị, chiêu thức và cặp xưng hô theo từng quan hệ nhân vật — từ đa nghĩa được tách riêng theo ngữ cảnh thật. |
| **Bỏ sót hoặc sửa đè mất kiểm soát:** Rớt chữ Hán, thiếu câu giữa chương dài, hoặc sửa thuật ngữ mới làm xáo trộn những chương đã đăng. | **Đảm bảo chất lượng bản dịch từ A đến Z:** Đối chiếu 100% nguyên tác, kiểm định độc lập tách rời người dịch, và tự động khóa bảo vệ những chương bạn đã đánh dấu xuất bản. |

---

## ⚡ Bắt đầu trong 60 giây

> 📘 **Tài liệu Hướng dẫn đầy đủ (PDF):** [Tiếng Việt (`docs/QUICK_START_VI.pdf`)](docs/QUICK_START_VI.pdf) · [English (`docs/QUICK_START_EN.pdf`)](docs/QUICK_START_EN.pdf) — đọc trực tiếp ngay trên GitHub hoặc tải về thả vào khung chat của AI Agent bất cứ lúc nào.

### Dịch trên máy tính

**1. Nhờ AI tải bộ công cụ và kiểm tra Python**

Mở Antigravity, Codex hoặc ứng dụng AI bạn dùng rồi gửi nguyên câu này.

> Kiểm tra giúp mình máy đã có Python 3.11–3.15 chưa. Nếu thiếu thì cài giúp mình. Sau đó tải NWU từ <https://github.com/minseane/novel-workflow-unified>, giải nén và chỉ mình cách mở thư mục dự án.

<details>
<summary>Muốn tự tải bằng ZIP hoặc Git?</summary>

[Tải gói ZIP của bản phát hành](https://github.com/minseane/novel-workflow-unified/releases/latest), giải nén, rồi dùng **Mở thư mục** trong ứng dụng AI. Máy cần Python 3.11–3.15.

```bash
git clone https://github.com/minseane/novel-workflow-unified.git
cd novel-workflow-unified
python -B nwu.py --help
```

</details>

### 2. Dùng `/new` để tạo hoặc tiếp nhận truyện

**Dùng `/new` khi đưa một bộ truyện vào NWU lần đầu.** AI lập thư mục dự án, chốt nguồn, ngôn ngữ, văn phong và cách dịch. Nếu đang dịch dở, gửi thêm bản dịch, bảng thuật ngữ, quy tắc hoặc Skill đang dùng. Báo rõ đã đăng đến chương nào.

- **Thông tin cần có** gồm tên truyện, thể loại, ngôn ngữ nguồn, ngôn ngữ đích và tệp bản gốc.
- **Nếu đã có lựa chọn**, cho biết bạn dùng AI Agent nào, muốn dịch trực tiếp hay dùng ứng dụng ngoài, mức hiểu nguyên tác và giọng văn bản dịch mong muốn.

> /new [Tên truyện], tiên hiệp, Trung sang Việt. Gửi kèm bản gốc và bản dịch, bảng thuật ngữ, quy tắc hoặc Skill từ dự án cũ nếu có. Mình dùng Antigravity và TBL để dịch, đọc được ít tiếng Trung. Giữ giọng cổ phong, tự nhiên.

AI sẽ hỏi phần còn thiếu và cho xem thiết lập để bạn xác nhận. Với truyện mới, chọn công cụ dịch ngoài ngay ở `/new` để AI chuẩn bị đúng tệp cho quy trình dịch. Khi đã có dự án truyện, sang đợt sau chỉ cần nêu bước, tên truyện và khoảng chương.

### Gemini Tasks và Google Drive

**Dành cho người dùng tài khoản Google.**

### A. Dùng Antigravity trên máy tính và Gemini Tasks

1. Tải và mở [Google Drive cho máy tính](https://www.google.com/drive/download/). Đăng nhập tài khoản Google bạn sẽ dùng trong Gemini Tasks.
2. Vào **Home**, bấm **Add more folders to sync** rồi chọn thư mục dự án đã giải nén. Chờ Drive đồng bộ xong.
3. Mở Gemini Tasks bằng đúng tài khoản đó trên máy tính, hoặc điện thoại khi cần. Gửi câu dưới đây để tạo Skill một lần. Dùng tên thư mục thực tế của bạn, chẳng hạn **NWU** hoặc **UNTW**.

> Dùng thư mục Drive NWU. Đọc mẫu A trong docs/GEMINI_TASK_USER_SKILL.md và tạo Skill Gemini Tasks theo mẫu đó để mình làm tiếp quy trình dịch truyện này.

### B. Chỉ dùng điện thoại (không dùng máy tính)

1. Trên điện thoại, [tải tệp kết thúc bằng `-source.zip`](https://github.com/minseane/novel-workflow-unified/releases/latest) hoặc bấm **Code**, rồi **Download ZIP** trên trang GitHub.
2. Trong Google Drive, bấm **+** để tạo thư mục. Mở thư mục mới, chọn **Tải lên** và đưa tệp ZIP vào đó.
3. Mở Gemini Tasks trên điện thoại bằng cùng tài khoản Google. Gửi câu mẫu dưới đây và dùng tên thư mục đã tạo. Gemini giải nén gói ngay trong thư mục Drive rồi đọc mẫu tạo Skill.

> Mình chỉ dùng điện thoại. Mở thư mục Drive NWU, giải nén gói ZIP trong đó, rồi đọc mẫu B trong docs/GEMINI_TASK_USER_SKILL.md và tạo Skill Gemini Tasks theo mẫu đó.

**Dùng nhiều tài khoản Google để dịch truyện?**

1. Từ tài khoản đang sở hữu thư mục Drive, chọn **Chia sẻ** trên **thư mục chính của dự án**. Với mẫu A, đó là chính thư mục đang đồng bộ với máy tính.
2. Nhập địa chỉ Gmail hoặc địa chỉ đăng nhập tài khoản Google muốn dùng, chọn quyền **Chỉnh sửa** rồi bấm **Gửi**.
3. Mở Gemini Tasks bằng **từng tài khoản muốn dùng để dịch**. Mỗi tài khoản tạo Skill một lần bằng **mẫu A nếu dùng máy tính** hoặc **mẫu B nếu chỉ dùng điện thoại**. Gọi đúng **tên thư mục được chia sẻ (NWU hoặc UNTW)** để AI ở các tài khoản đều làm trên cùng một thư mục.

**Mỗi chat mới trong Gemini Tasks, áp dụng cho cả A và B.** Nêu tên Skill **NWU** hoặc **UNTW** cùng bước cần làm, tên truyện và khoảng chương để AI chạy đúng quy trình. Ví dụ

> NWU, chạy W1 cho truyện [tên truyện], chương 11–20.

AI đọc bản gốc và tiến độ đã lưu để làm đúng bước. Khi chạy trên Gemini Tasks, hệ thống tự dùng gói khởi động nhanh để tải bộ công cụ mượt hơn, hỗ trợ cắt sẵn bản gốc lớn thành các phần gọn và luôn tóm tắt để bạn duyệt trước khi đồng bộ bản cuối lên Drive. Khi dùng Antigravity, mở thư mục dự án rồi nói bước, tên truyện và khoảng chương như trên.

### Antigravity Remote Control

Bật **Remote Control** trong **Cài đặt** của Antigravity trên máy tính. Trên điện thoại, mở [Antigravity](https://antigravity.google.com), đăng nhập cùng tài khoản và chọn **Remote**. Giữ máy tính bật và có mạng. Để máy không tự ngủ và ngắt điều khiển từ xa, mở **Cài đặt Windows**, **Hệ thống**, **Nguồn và pin** rồi đặt **Sleep** thành **Never (Không bao giờ)** cho chế độ nguồn đang dùng. [Cài đặt chế độ ngủ trên Windows](https://support.microsoft.com/en-us/windows/experience/power-battery/power-settings-in-windows-11).

<!-- Mobile-Only / Gemini Tasks -->

---


## ✨ Điểm khiến người dịch dùng là mê

- **Tự do chọn 2 chế độ dịch phù hợp từng lô:** Muốn chạy tốc độ hàng trăm chương bằng app dịch ngoài (**TBL**, **AiNiee**, **LinguaGacha**, **GalTransl**, **CSV/Markdown** hoặc định dạng JSON tự cấu hình), hãy xuất bộ thuật ngữ chuẩn ra ngoài; muốn **AI IDE dịch trực tiếp** từng nhịp câu mượt mà cho các arc cao trào, bật thẳng chế độ dịch nội bộ — chuyển linh hoạt qua từng lô mà không cần dựng lại từ đầu.
- **Sạch văn dịch cứng mà không đánh mất chất Hán–Việt:** Không ép tỷ lệ Hán–Việt máy móc; NWU vừa loại bỏ lối nói sượng mặt chữ, lặp nghĩa, vừa bảo toàn những từ Hán–Việt đắt giá đúng sắc thái của từng dòng truyện.
- **Tiếp nhận gọn cả bộ truyện bạn đã dịch dở từ trước:** Bạn đã làm sẵn 200 chương kèm bảng từ riêng? NWU tiếp nhận nguyên tác, bản dịch cũ và từ điển hiện có, phân biệt rõ bản đã dịch (chưa đăng) với các chương thực sự đã đăng để khóa an toàn rồi chạy tiếp mượt mà.
- **Bảo vệ bản tự sửa tay & vá chọn lọc chương đã đăng:** Tự trau chuốt câu chữ rồi chốt bằng `/save-edits` để AI không bao giờ ghi đè lại; khi độc giả góp ý lỗi trên chương đã đăng, NWU tự sao lưu bản gốc trước khi vá đúng chương cần sửa và xuất riêng phần cập nhật mà không làm xáo trộn phần còn lại.
- **Nghỉ tay, tắt máy hay hết lượt AI vẫn nối lại đúng chỗ:** Tiến độ được giữ chắc chắn theo từng phần việc; khi quay lại phiên mới, trợ lý tự đối chiếu phần nào đã nghiệm thu xong để làm tiếp đúng phần còn thiếu, không dịch lại hay soát lại phần đã hoàn tất.
- **Chốt nhẹ nhàng, trao đổi tự nhiên, không thuật ngữ rườm rà:** AI luôn diễn đạt rõ ràng bằng tiếng Việt tự nhiên, tự điều chỉnh độ chi tiết theo câu hỏi thực tế của bạn và gom đúng những điểm thật sự cần quyết định kèm một phương án khuyên dùng có lý do cụ thể — bận rộn chỉ cần gõ đồng ý một câu là chạy tiếp.
- **Mỗi bộ truyện nằm gọn một ngăn — Không bao giờ nhiễm chéo:** Làm song song truyện tu tiên, trinh thám lẫn đô thị, tên riêng và luật văn phong của bộ nào chỉ áp dụng đúng cho bộ đó.
- **Xuất thẳng thành phẩm chuẩn đăng web & đọc sách nền tối:** Ra ngay bản đầy đủ toàn bộ truyện, bộ tệp `TXT` chia cụm theo số chương chuẩn đăng **Hako** (hoặc mẫu xuất tùy chỉnh), `Markdown` và `EPUB 3` nền tối.
- **Sửa đúng chỗ độc giả góp ý:** Xem câu gốc và câu đề xuất ngay cạnh nhau, tìm lỗi tương tự ở các chương khác rồi chọn những chỗ muốn sửa. Chẳng hạn, *“Sửa cách xưng hô ở chương 12 và 15, giữ nguyên những đoạn mình đã sửa tay, chỉ xuất lại hai chương này.”*
- **Chú thích ngay bên câu đang đọc:** Giải thích một điển tích, tên chiêu thức hay cách chơi chữ ngay tại chỗ. Khi xuất sách, bạn có thể giữ chú thích trong dòng, gom xuống cuối chương hoặc ẩn đi. Với EPUB, người đọc có thể bấm vào chú thích để xem.
- **Đăng và cập nhật trên Hako:** Từ máy tính, lấy bản sao truyện bạn quản lý, đăng từng chương hoặc đăng mới 1–20 chương văn bản mỗi lượt, tối đa 5 MB. So với bài đã đăng, xem trước rồi cập nhật riêng những chỗ bạn chọn.
- **Quản lý chương:** Sửa tên, nội dung hoặc trạng thái hoàn thành, chuyển chương sang tập khác, xếp lại thứ tự và xóa. Khi chọn nhiều chương trong cùng một tập để xóa, Hako xử lý từng chương. Chương cũ có thể chuyển sang chờ duyệt.
- **Quản lý tập và chú thích:** Tạo tập, đổi tên, xếp lại tập hoặc xóa tập trống. Thêm, sửa, chuyển vị trí hoặc gỡ chú thích ngay trong chương. Bạn có thể chuẩn bị bản đăng trong Gemini Tasks rồi tự đăng trên nền tảng truyện, hoặc chuyển sang máy tính và nhờ AI đăng chương trên Hako.

---

## 🔄 6 quy trình dịch thuật chuyên nghiệp

> **Mở đầu một lần (`/new`):** Dành cho khi bắt đầu một truyện mới (hoặc tiếp nhận bộ bạn đã dịch dở) từ `TXT`, `EPUB`, `DOCX` — chọn thể loại, định dạng xuất bản mong muốn và chốt khung làm việc chỉ trong một lượt hỏi đáp ngắn.

Sau khi mở truyện, mỗi lô chương đi qua **6 quy trình tách bạch** — bạn có thể đi trọn từ đầu đến cuối hoặc gọi riêng đúng bước mình cần:

<p align="center">
  <img alt="Sơ đồ 6 quy trình dịch thuật chuyên nghiệp của Novel Workflow Unified: Làm sạch nguồn, Nhất quán thuật ngữ và xưng hô, Dịch linh hoạt 2 chế độ, Soát 4 tầng và kiểm định độc lập, Hiệu đính và xuất bản, Đúc kết bài học" src="assets/nwu-workflow-hero.svg" width="100%" />
</p>

### 1. Làm sạch truyện gốc & Dựng bản đồ chương (`/w1`)
- **Mục đích:** Biến tệp truyện thô từ nhiều nguồn hoặc nhiều định dạng (`TXT`, `EPUB`, `DOCX`) thành bản gốc tiếng Trung sạch sẽ, tách chương và chia dòng chuẩn chỉnh.
- **Giá trị thực tế:** Chuyển đổi bảng mã không mất chữ, giữ trọn dấu ngắt cảnh, bắt sớm chương chỉ có tiêu đề/thiếu nội dung hoặc tiêu đề giả do trang truyện cào nhầm trước khi bạn mất công đưa vào dịch.

### 2. Nhất quán thuật ngữ, tên riêng & Xưng hô (`/w2`)
- **Mục đích:** Quét toàn bộ phạm vi chương sắp dịch, đối chiếu với bảng từ điển cũ và mạch truyện ngay trước đó để gom đủ tên nhân vật, địa danh, cảnh giới, chiêu thức, giới tính và cặp xưng hô mới phát sinh.
- **Giá trị thực tế:** Phân tách rõ từ nhiều nghĩa theo từng ngữ cảnh thay vì thay thế cứng nhắc, bảo vệ cụm từ dài để không bị chữ ngắn đè mất nghĩa, và xuất gọn bộ luật sẵn sàng dùng cho app ngoài hoặc bước dịch AI.

### 3. Dịch trực tiếp theo mạch văn cảnh (`/w3` — Tùy chọn)
- **Mục đích:** Dành cho những lô bạn muốn AI IDE dịch thẳng từ nguyên tác tiếng Trung sang tiếng Việt tự nhiên ngay tại chỗ *(nếu muốn chạy bằng app dịch ngoài như TBL giữa Bước 2 và Bước 4, bạn chỉ việc bỏ qua bước này)*.
- **Giá trị thực tế:** Tự điều tiết nhịp đọc vừa vặn kể cả với chương rất dài, bám sát bộ xưng hô và văn phong vừa chốt để ưu tiên câu chữ tự nhiên, trung thành với nguyên tác và cho phép nối tiếp mượt mà qua nhiều phiên.

### 4. Soát lỗi 4 tầng & Kiểm định độc lập (`/w4`)
- **Mục đích:** Đảm bảo chất lượng bản dịch trước khi phát hành bằng quy trình rà lỗi 4 tầng (hoặc chọn **chế độ soát gọn** cho lô lớn muốn đẩy nhanh tiến độ): quét máy tự động → đọc đối chiếu 100% giữa nguyên tác và bản Việt (kèm góc nhìn độc giả tự nhiên) → truy quét theo từng họ lỗi liên quan → kiểm định lại bằng một lượt đánh giá độc lập.
- **Giá trị thực tế:** Bắt sạch chữ Hán còn sót, lỗi thiếu câu, sai nghĩa, nhảy xưng hô, chữ Hán–Việt sượng khó hiểu và văn dịch cứng; đọc rõ 2–3 câu quanh từng vị trí trước khi sửa (tuyệt đối không thay mù hàng loạt) và luôn báo cáo rõ ràng từng chỗ trước/sau để bạn duyệt.

### 5. Hiệu đính theo góp ý & Xuất bản đa dạng (`/w5`)
- **Mục đích:** Chỉnh gọn các chương hoặc họ thuật ngữ phát sinh sau góp ý của bạn hoặc độc giả (kể cả vá chọn lọc chương đã đăng có sao lưu tự động), đồng thời đóng gói bản sạch ra các định dạng phát hành.
- **Giá trị thực tế:** Khoanh đúng phạm vi cần sửa (hỗ trợ danh sách chương rời rạc và xuất chỉ phần đăng) thay vì chạy lại cả bộ; tự động bảo vệ các chương đã đánh dấu xuất bản; xuất ra bản đầy đủ, tệp `TXT` chia cụm chuẩn đăng **Hako**, mẫu xuất tùy chỉnh, `Markdown` và `EPUB 3` nền tối.

### 6. Đúc kết bài học cho lô sau (`/w6`)
- **Mục đích:** Tổng hợp nguyên nhân gốc từ những lỗi thực tế đã gặp ở các bước trước để nâng cấp chính bộ quy tắc riêng của truyện (hoặc bộ văn phong mẫu khi bạn đồng ý).
- **Giá trị thực tế:** Chỉ giữ lại bài học cho những lỗi thật sự hay lặp, bỏ qua lỗi vặt cá biệt để hồ sơ luôn gọn nhẹ, giúp các lô chương tiếp theo dịch mượt và chính xác ngay từ nháp đầu tiên.

---

## 💬 Lệnh chat hằng ngày

Bạn luôn có thể trò chuyện bằng tiếng Việt tự nhiên, hoặc gõ nhanh các lệnh sau trong AI IDE:

| Lệnh | Công dụng chính |
|---|---|
| `/new` | Mở một bộ truyện mới hoặc tiếp nhận bộ truyện đã dịch dở từ trước |
| `/clean-source` | Xem trước và làm sạch rác webnovel (quảng cáo, thẻ thừa) an toàn trước khi dịch |
| `/w1` | Nạp, làm sạch nguồn thô và dựng bản đồ chương cho lô mới |
| `/w2` | Quét từ mới, khóa tên riêng, thuật ngữ và xưng hô từng cặp nhân vật |
| `/w3` | Dịch trực tiếp từ nguyên tác sang tiếng Việt ngay trong AI IDE *(tùy chọn)* |
| `/w4` | Soát lỗi 4 tầng đối chiếu nguyên tác và kiểm định độc lập bản sạch |
| `/w5` | Sửa hậu kiểm theo góp ý, khóa chương đã đăng và xuất `TXT Hako` / `MD` / `EPUB 3` |
| `/w6` | Đúc kết bài học từ lỗi hay lặp để nâng chất lượng cho các lô sau |
| `/save-edits` | Khóa các câu chữ bạn tự chỉnh tay trong file để AI soát lỗi không bao giờ ghi đè lại |
| `/upgrade` | Cập nhật NWU lên bản mới an toàn mà không đụng truyện hay cấu hình riêng ([UPGRADE.md](UPGRADE.md)) |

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
  Bạn chỉ cần nói rõ chương nào và chỗ cần sửa. Ví dụ, *“Cập nhật chương 23, giữ nguyên ảnh và chú thích, cho mình xem trước.”*

- **Tôi không biết lập trình có dùng được NWU không?**  
  Được. Bạn chỉ làm việc bằng tiếng Việt tự nhiên trong khung chat của AI IDE; mọi thao tác rà file, khóa an toàn và xuất bản đều chạy tự động phía sau.
- **NWU yêu cầu mô hình AI cụ thể nào?**  
  Không khóa mô hình hay nhà cung cấp nào. Bạn chọn trực tiếp mô hình mình muốn trong phần cài đặt của AI IDE.
- **Truyện thô và bản dịch của tôi có bị tải lên mạng hoặc đẩy nhầm lên GitHub không?**  
  Không. Mặc định 100% file truyện, bảng từ điển và bản dịch chỉ nằm trên ổ cứng của bạn. Mọi kết nối ra công cụ bên ngoài (nếu bạn muốn dùng thêm) đều phải được bạn đồng ý riêng cho từng bộ truyện.
- **Đứt quãng giữa lô dài hoặc hết lượt AI giữa chừng có bị làm lại từ đầu không?**  
  Không. Tiến độ được ghi lại theo từng phần việc dưới máy; khi bạn quay lại, hệ thống tự kiểm tra phần nào đã xong hoàn toàn để nối tiếp đúng phần còn thiếu.
- **Khi nào chọn NWU và khi nào dùng UNTW?**  
  **NWU** tập trung chuyên sâu và tối ưu từng ly cho dịch **Trung → Việt (`zh → vi`)**. Nếu bạn cần dịch nhiều cặp ngôn ngữ khác nhau (`ja/ko/en → en/vi/zh`…) cùng hàng loạt app ngoài khác, hãy xem **[Universal Novel Translation Workflow (UNTW)](https://github.com/minseane/universal-novel-translation-workflow)**.
- **Nâng cấp phiên bản NWU mới có làm mất truyện và luật riêng của tôi không?**  
  Không — xem hướng dẫn cập nhật an toàn tại [UPGRADE.md](UPGRADE.md). NWU cũng có lời nhắc ngoại tuyến nhẹ sau 21 ngày (100% không gọi mạng ngầm) giữa các lô để gợi ý chạy `/upgrade`, và bạn có thể tắt bất cứ lúc nào.

---

<details>
<summary><strong>🌐 English Overview (For International Users)</strong></summary>

**Novel Workflow Unified (`NWU`)** is a local-first, zero-dependency editorial and quality-assurance workflow package built specifically for long-running **Chinese-to-Vietnamese (`zh → vi`)** novel translation inside AI coding editors (Antigravity, Cursor, Claude Code, Codex, and compatible hosts).

- **Core Guarantees:** Faithful to the original Chinese source (*no dropped lines or hallucinated plot edits*), strict term & pair-wise pronoun consistency across thousands of chapters, natural Vietnamese prose without robotic calques, and byte-level protection for already published chapters.
- **6 Dedicated Workflows:**
  1. **`W1` (`/w1`) — Source Cleanup & Chapter Mapping:** Normalize `TXT`, `EPUB`, and `DOCX` raw files losslessly, preserve scene breaks, and flag empty/stub chapters early.
  2. **`W2` (`/w2`) — Terminology & Pronoun Locking:** Mine characters, skills, factions, ranks, and pair-wise pronouns with context-aware disambiguation and compound-term protection before drafting.
  3. **`W3` (`/w3`) — Flexible Translation (Direct AI or External App):** Translate chapter chunks cleanly right inside your AI IDE — or export `W2` packs to external bulk translators (`TBL`, `AiNiee`, `LinguaGacha`, `GalTransl`, `CSV/MD`, or declarative JSON `custom`).
  4. **`W4` (`/w4`) — 4-Layer Review & Independent Sign-Off:** Combine automated scans, 100% source-to-target reading, context-verified family sweeps, and fresh independent review before release.
  5. **`W5` (`/w5`) — Reader-Feedback Fixes & Multi-Format Publishing:** Apply targeted post-release fixes while locking published chapters, and export `FULL` text, split Hako `TXT` bundles, `Markdown`, or dark-mode-ready `EPUB 3`.
  6. **`W6` (`/w6`) — Cross-Batch Learning:** Promote recurring real root-cause defects into scoped novel rules without cross-contaminating other projects.

</details>

<details>
<summary><strong>🛠️ Tài liệu chuyên sâu &amp; Dành cho Nhà phát triển (Power Users &amp; Verification)</strong></summary>

- **Tài liệu vận hành & hướng dẫn:** [START_HERE.md](START_HERE.md) · [UPGRADE.md](UPGRADE.md) · [AGENTS.md](AGENTS.md) · [CONTRIBUTING.md](CONTRIBUTING.md)
- **6 đặc tả quy trình chuẩn:** [W1 Source](workflow/stages/W1_SOURCE.md) · [W2 Terminology](workflow/stages/W2_TERMINOLOGY.md) · [W3 Direct](workflow/stages/W3_DIRECT.md) · [W4 Reader QA](workflow/stages/W4_READER_QA.md) · [W5 Correction & Export](workflow/stages/W5_CORRECTION_EXPORT.md) · [W6 Learning](workflow/stages/W6_LEARNING.md)
- **Tham chiếu kỹ thuật:** [COMMUNICATION_PROTOCOL.md](workflow/COMMUNICATION_PROTOCOL.md) · [CLI_INTERFACE.md](workflow/helpers/CLI_INTERFACE.md) · [SCHEMA_CONSUMER_MATRIX.md](workflow/schemas/SCHEMA_CONSUMER_MATRIX.md) · [SKILL_ROUTER.md](capabilities/SKILL_ROUTER.md) · [CHANGELOG.md](CHANGELOG.md)

Chạy kiểm tra toàn bộ hệ thống (`Python 3.11–3.15`, `0` thư viện ngoài, `0` cảnh báo):

```bash
python -B nwu.py --version
python -B nwu.py diagnose --json
python -B tools/export_public_nwu.py --verify-only --dest .
python -B -W error::DeprecationWarning -m unittest discover -s workflow/tests -v
```

</details>

---

## 📄 Giấy phép & Quyền sở hữu nội dung

- **Giấy phép phần mềm:** GNU Affero General Public License v3.0 only (**`AGPL-3.0-only`**) — xem [LICENSE](LICENSE), [NOTICE](NOTICE), [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) và [CONTRIBUTING.md](CONTRIBUTING.md).
- **Output Ownership:** NWU claims no copyright or copyleft over user source texts, glossaries, style guides, or translated outputs solely because they were generated or processed with NWU. All rights and obligations in the underlying source works, third-party materials, and any output containing substantial portions of NWU program code remain governed by their respective terms.
