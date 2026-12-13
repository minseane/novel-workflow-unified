# START HERE — Novel Workflow Unified (NWU)

> 📘 **Hướng dẫn sử dụng đầy đủ (PDF):** [Tiếng Việt (`docs/QUICK_START_VI.pdf`)](docs/QUICK_START_VI.pdf) · [English (`docs/QUICK_START_EN.pdf`)](docs/QUICK_START_EN.pdf) — đọc trực tiếp hoặc tải về thả thẳng vào khung chat AI IDE để nắm trọn quy trình.

**Tài liệu dành cho NGƯỜI DÙNG đọc & làm nguồn tóm tắt khi chat** *(AI đọc hợp đồng kỹ thuật tại [AGENTS.md](AGENTS.md), `.agents/rules/`, `workflow/stages/`).*

NWU là dây chuyền **dịch truyện Trung → Việt (`zh -> vi`)** chạy bằng **Python 3.11–3.15 chuẩn (`0` thư viện ngoài)** trên **Antigravity IDE** (hoặc bất kỳ AI coding IDE nào đọc `AGENTS.md` / `CLAUDE.md`). Có bộ khởi chạy mỏng `python -B nwu.py` (giữ nguyên toàn bộ `workflow/helpers/*.py`). Toàn bộ bản thảo được **lưu trữ cục bộ trên máy (`Local-First Storage`)**; mô hình AI và mức suy luận do bạn tự chọn trong giao diện IDE.

---

## 1. Bảng Tra Cứu Nhanh Toàn Bộ Tính Năng

| Giai đoạn / Nhu cầu | Cách hoạt động thực tế | Ghi chú quan trọng |
|---|---|---|
| **Khởi tạo thông minh (`/new` — 2 Cổng × 3 Mức & Tiếp quản dự án)** | Phân loại ngay trước khi ghi đĩa: **Hỏi cách dùng (`Q&A`)** (`0` ghi file), **Gõ `/new` trần (`BARE_/NEW_STOP`)**, **Truyện đã có (`EXISTING_NOVEL_DISPATCH`)** (cấm ghi đè qua `batch.py init-novel`, tự chuyển sang lô mới / nguồn tăng trưởng / hậu kiểm `W5`), hoặc **Tạo mới theo 3 mức**: *(1) Nhanh* (1 file gốc gọn), *(2) Chuẩn* (nhiều bản chứng / lai thể loại / chọn làn dịch mặc định `external_tbl` hay `agent_direct` và adapter ngoài), *(3) Tiếp quản truyện đang dịch dở (`Project Adoption`)* tiếp nhận nguồn gốc + bản dịch cũ + từ điển/style/rules liên quan qua `batch.py scan-adoption-inputs` + `guarded_patch.py commit-deltas --stage-context new-adoption --adoption-receipt <file>`. Hỗ trợ `.txt`, `.md`, `.epub` (giữ `<hr>` thành `***`), `.docx` qua `batch.py convert-source`; `.pdf` qua `markitdown-mcp`. | Khi tiếp quản truyện cũ, hệ thống phân biệt rõ **bản đã dịch nhưng chưa đăng** với **bản thực sự đã đăng** — chỉ khóa **`ADOPTED_EXTERNAL_POSTED`** cho những chương bạn xác nhận đã đăng bên ngoài (không mặc định khóa toàn bộ bản dịch cũ). |
| **Kho 10 Thể Loại `zh -> vi` & Preset Cá Nhân (`Zero Live-Link`)** | Phối **1 thể loại chính + tối đa 2 thể loại phụ** trong [presets/README.md](presets/README.md) lúc `/new`. Hệ thống lưu **bản chụp đầy đủ** tại `novels/<id>/staging/seeded_preset_snapshot/` kèm `preset_snapshot_sha256` để cập nhật preset sau này **không bao giờ** tự ghi đè truyện đang dịch. Để tạo preset cá nhân không xung đột `git pull`, dùng `batch.py preset-list` và `batch.py preset-scaffold --slug <slug> --scope user` (lưu tại `user_config/presets/genres/`, ưu tiên `user > tracked`). | **Văn bản thật trong `Source Tổng` luôn thắng preset.** Gặp trường hợp hiếm (`RC-01..RC-06`), AI tra cứu chỉ-đọc [presets/RARE_CASE_INDEX.md](presets/RARE_CASE_INDEX.md) theo cơ chế **Cold-Shelf Trigger-Driven** ngay từ `W2`/`W3_DIRECT` (không bao giờ cất quy tắc an toàn `NEVER_COLD_SHELF` vào Cold-Shelf). Muốn kéo nâng cấp chọn lọc từ preset mới vào truyện cũ (khi không có lô mở), dùng `guarded_patch.py commit-deltas --stage-context preset-refresh` (xem [UPGRADE.md](UPGRADE.md)). |
| **Luồng 5 bước linh hoạt — 2 Chế Độ Dịch (6 Adapter ngoài + `W3_DIRECT`) & Soát Full/Gọn** | **Phiên 1 (`W1 + W2`):** Sạch source (`/clean-source` tùy chọn) + khóa từ điển (`--shared-global`, `glossary-query`, tái dùng worker ấm nhiều cửa sổ linh hoạt) + xuất bộ giao dịch chuẩn (`3` file rời cho `TBL`, hoặc bộ định dạng cho `AiNiee`, `LinguaGacha`, `GalTransl`, `CSV/MD`, JSON `custom` qua `project-w2-delivery`).<br>**Bước 03 (2 Làn tùy chọn theo từng lô):**<br>• *Làn A (`external_tbl` / `external_adapter`):* Bạn dịch lô bằng app ngoài (`TBL`, `AiNiee`, `LinguaGacha`, `GalTransl`, `CSV/MD`, `custom`) để ra `RAW0`. *(Lưu ý trung thực: các app GUI ngoài ngoài `TBL` mới kiểm chứng hợp đồng file, chưa chạy thử trên bản cài GUI thực tế.)*<br>• *Làn B (`agent_direct` — `W3_DIRECT`):* AI IDE dịch trực tiếp theo từng đoạn `3.800–4.500` chữ Hán (tự chia nhỏ chương siêu dài `> 7.500` chữ), hỗ trợ cả gói **Work Order liên tục (`--mode continuous_work_order`)** bên cạnh `sequential` và `parallel_frozen`, chốt liên mạch $O(1)$ `provisional_newterms_digest_sha256` rồi ghép `RAW0` liền mạch (xuất `recurring_or_conflicting_newterms` cho triage sớm ở W4).<br>**Phiên 2 (`W4`):** QA 4 lớp (mặc định **Full QA** với **1 Independent Blind QA** bật `ON` -> `INDEPENDENT_VERIFIED`, tùy chọn bật/tắt `--independent-qa off` -> `FULL_SEMANTIC_MAIN_ONLY`, hoặc **Light QA** `SPOT_CHECKED` >=10% buộc `OFF`; dùng phiên mới, nghiệm thu độc lập qua `build-review-pkg --authority-scope scene\|chapter` với tường lửa `Q2` cấm ghi đè lỗi khách quan `OBJECTIVE_DEFECT` -> sửa có khóa kể cả tách đoạn có chọn lọc `allow_paragraph_split` -> chốt `A51`).<br>**Phiên 3 (`W5 + W6`):** Sửa theo phản hồi (vá chọn lọc chương `POSTED` 2 phạm vi, kiểm cảnh báo từ thô tục đa ngôn ngữ `explicit_profanity_hits` trước khi xuất) + xuất file + đóng lô kèm `w6_signals_summary` + rút kinh nghiệm gốc (đóng gọn `NO_PROMOTION` khi lỗi đơn lẻ). | Có thể đổi làn/adapter bằng `batch.py switch-w3-lane --adapter <id>` **trước khi khóa `RAW0`**. Mọi trạng thái nằm trên đĩa (`BATCH_STATE.json`), nghỉ tay hay hết lượt chat đều nối tiếp chính xác (`RESUME FIRST`). |
| **Tiện ích theo yêu cầu (`/clean-source`, `/save-edits`)** | `clean-source` xem trước và dọn rác nguồn thô an toàn; `/save-edits` (`sync-manual-edit`) khóa bản tự sửa tay bằng `E_REVERTS_FIX` (đầu `/w5` tự kiểm tra và nhắc nếu có chỉnh tay chưa đồng bộ). | `0` chi phí cho tới khi bạn gọi; giữ nguyên dữ liệu từ điển cũ (`zero-migration`). |
| **Tùy chọn cá nhân, Mặc định theo truyện & Nhắc cập nhật ngoại tuyến** | Lưu gọn trong `user_config/USER_PREFERENCES.json` (git-ignored, không đụng tệp truyện): độ biết tiếng Trung (`lang_proficiency`), sở thích công cụ ngoài (`host_environment`, `external_ai_preference`, `tool_decisions`), làn/adapter mặc định, mặc định Independent QA theo workspace hoặc từng truyện (`prefs-set --scope workspace\|novel --default-independent-qa on\|off --no-ask-lane --no-ask-qa`), và bộ nhắc kiểm tra bản mới ngoại tuyến (`21` ngày, `0` gọi mạng ngầm). | Giao tiếp luôn rõ ràng, tự nhiên, tránh thuật ngữ kỹ thuật không cần thiết và tự điều chỉnh theo câu hỏi của bạn. Không biết tiếng Trung (`none`) -> AI giải nghĩa kỹ từng từ/bối cảnh bằng tiếng Việt ở cổng `grilling`; rành tiếng Trung (`strong`) -> trình bày nguyên văn song song phương án. Bật/tắt lời nhắc cập nhật qua chat hoặc `prefs-set --update-reminder off\|on`. |
| **Tra cứu `Source Tổng` siêu dài bằng `NotebookLM CLI` (`nlm` — Tùy chọn `Opt-in`)** | Công cụ ngoài **không bắt buộc** (`0` phụ thuộc Core): hỗ trợ hỏi xuyên hàng nghìn chương `Source Tổng` hoặc Wiki/Lore công khai ở `W1–W2`. | **Cổng `Data-Egress Gate` bắt buộc:** `SOURCE/` mặc định ở lại **100% cục bộ trên máy**. AI cấm tự `nlm login` hay upload bản thảo lên Cloud khi chưa được bạn cho phép rõ theo từng bộ truyện. |
| **Định dạng xuất linh hoạt (`W5`), Chia Phần Hako & Bảo trì 3 mức** | Giao **2 file rời chuẩn** (`<novel_id>_<batch_id>_FULL_Reader.txt` + file đăng `hako_txt`/`plain_txt`/`markdown`/`epub`, hỗ trợ `--hako-split-chapters <N>` để chia file đăng thành các phần `N` chương đều nhau mà vẫn giữ `1× FULL_Reader`) + tùy chọn **file thứ 3** (`FULL_Reader.md`/`.epub` tối ưu Dark Mode, ngắt cảnh `<hr/>` & mục lục `toc.ncx`) + biên nhận SHA-256 ngay trong `batches/<batch_id>/exports/<export_id>/` (`--out-zip` tùy chọn). | Hỗ trợ **3 mức hậu kiểm**: **Mức 1 (`Micro-Fix`)** sửa nhanh xuất lại ngay; **Mức 2 (`Batch Patch`)** quét đồng bộ cả lô (giữa các lô dùng `commit-deltas --stage-context maintenance` khi `ACTIVE_BATCHES == []`); **Mức 3 (`Canon/Arc Revision`)** đóng băng bản xuất cũ (`export.py freeze-exports` / `--maintenance-tier canon_revision`), lập bảng ảnh hưởng trước khi xuất bản mới. |
| **Bật/Tắt `W5–W6` (`post_w4_mode`) & Đóng sớm** | Mặc định bật đầy đủ (`full_w5_w6`). Nếu muốn dịch nhanh đăng thẳng không cần đọc kiểm, bật **`fast_publish_after_w4`** ngay lúc `/new` hoặc bất kỳ lúc nào qua chat; hoặc kết thúc sớm `W5` / bỏ qua `W6` tùy ý. | Mọi góp ý/lỗi hệ thống ghi giữa chừng vẫn được giữ an toàn trong `WORKFLOW_FEEDBACK_QUEUE.jsonl` (`target_stage: "W4"` hoặc `"W6"`). |
| **Chốt an toàn dữ liệu, Replace All có chủ đích, Vá chọn lọc `POSTED` & Nâng cấp không mất truyện** | Khóa AI tự ý sửa `POSTED`/`ADOPTED_EXTERNAL_POSTED`, `ceo_lock`, `NEGATIVE_KEEP`; chính chủ cập nhật/vá nhanh qua 1 cơ chế thống nhất `--ceo-override --reason "..."` (tự sao lưu vào `history/posted_readers/` và đồng bộ `CHAPTER_MAP.csv`). Sửa tên riêng/lỗi chính tả hàng loạt chạy Python trực tiếp qua `guarded_patch.py bulk-replace` (gọi bất cứ lúc nào, không khóa cứng ở W5); xuất chọn lọc `--publish-only --chapters` chỉ kiểm A51 đúng chương xuất. Dữ liệu truyện (`novels/<id>/`) và cấu hình cá nhân (`user_config/`) tách biệt khỏi Core; nâng cấp tại chỗ qua `python -B nwu.py upgrade --zip <file>` không sao chép `novels/`. | Khóa `.lock` đặt ngoài cây đồng bộ (OS-local `%TEMP%`), WAL `history/intents/` nằm trong thư mục truyện -> hỗ trợ đồng bộ trực tiếp 2 chiều qua Google Drive, chạy **PC-only**, **Cloud-only (điện thoại + Drive + Gemini Tasks, không cần PC)** hoặc **Hybrid**. Xem [UPGRADE.md](UPGRADE.md) và [docs/GEMINI_TASK_USER_SKILL.md](docs/GEMINI_TASK_USER_SKILL.md). |

---

## 2. Kịch Bản AI Tóm Tắt Nhanh Khi Bắt Đầu Chat (`/new` hoặc khi User hỏi cách dùng)

*(Khi chạy `/new` hoặc người dùng mới hỏi cách dùng dự án, AI đọc trang này rồi tóm tắt gọn **6–8 gạch đầu dòng bằng đúng ngôn ngữ người dùng**, không thả tường chữ dài dòng, và chốt bằng lời mời giải thích sâu bất kỳ mục nào user muốn hỏi thêm):*

1. **Quy trình 6 bước, 2 chế độ dịch:** `W1+W2` chuẩn bị nguồn & khóa từ điển -> bước `03` bạn chọn **dịch bằng app ngoài (`TBL`, `AiNiee`, `LinguaGacha`, `GalTransl`, `CSV/MD`, JSON `custom`)** HOẶC **dịch trực tiếp ngay trong AI IDE (`W3_DIRECT`)** -> `W4` soát lỗi 4 lớp & kiểm định độc lập -> `W5/W6` sửa theo phản hồi, xuất file và tự học.
2. **Nhận mọi Source Tổng & Tiếp quản truyện đang dịch dở:** Ném thẳng file `.txt`, `.md`, `.epub`, `.docx` tại `/new`; nếu bạn đã dịch dở bên ngoài, NWU hỗ trợ quét tiếp quản và khóa ngay các chương đã đăng (`ADOPTED_EXTERNAL_POSTED`).
3. **10 kho thể loại `zh -> vi` + Preset cá nhân:** Phối tối đa 1 thể loại chính + 2 thể loại phụ (văn bản gốc luôn thắng preset), tạo preset riêng trong `user_config/presets/genres/` không xung đột `git pull`, và kéo nâng cấp chọn lọc bằng `preset-refresh` giữa các lô.
4. **Linh hoạt bật/tắt `W5–W6` & đa định dạng xuất:** Xuất TXT (Hako hoặc trơn), Markdown, EPUB 3 nền tối; có chế độ `fast_publish_after_w4` xuất nhanh ngay sau `W4`, hoặc đóng sớm `W5` / bỏ qua `W6` tùy ý.
5. **Nối phiên chuẩn xác (`RESUME FIRST`):** Mọi trạng thái và bản dịch từng đoạn lưu chắc trên ổ cứng; hết lượt chat hay đổi phiên đều nối lại đúng chỗ đang dở không phải dịch lại.
6. **Lưu trữ cục bộ & Khóa chống sửa đè:** Toàn bộ bản thảo ở nguyên trên máy tính của bạn; chương `POSTED` khóa bằng SHA-256, `user_config/` tách biệt khỏi Git để nâng cấp mượt mà.

---

## 3. Khởi Động Nhanh Lệnh Chính

> 📘 Muốn xem bản hướng dẫn trực quan đầy đủ dễ đọc/chia sẻ? Mở [Tiếng Việt (`docs/QUICK_START_VI.pdf`)](docs/QUICK_START_VI.pdf) hoặc [English (`docs/QUICK_START_EN.pdf`)](docs/QUICK_START_EN.pdf) (hoặc kéo thả file PDF vào khung chat AI IDE).

| Muốn làm gì | Nói tự nhiên với AI trong chat | Đầu ra chính |
|---|---|---|
| Tạo truyện mới / Tiếp quản truyện cũ | `Khởi tạo truyện mới <tên> (thể loại ...) từ <đường_dẫn_Source_Tổng>` *(hoặc "tiếp quản truyện đang dịch dở tại <thư_mục>")* | `novels/<id>/` đã chuẩn hóa `NOVEL_PROFILE.json`, bản chụp preset, phân biệt bản dịch nháp vs đã đăng, sẵn sàng `/w1` |
| Dọn rác nguồn thô trước khi chia lô | `/clean-source` *(hoặc "xem trước các dòng quảng cáo trong nguồn gốc")* | Xem trước thay đổi và làm sạch an toàn trước `W1` |
| Làm sạch nguồn & lập bản đồ | `Chạy W1 cho <novel_id> chương 1-120` | `SOURCE_CLEAN.txt`, `CHAPTER_MAP.csv`, Gate `W1` (`grilling`) |
| Chốt từ điển & xuất bộ dịch | `Chạy W2 cho <novel_id> C1_120` | `MASTER_GLOSSARY.json`, `deliveries/<id>/` (`3` file TBL hoặc bộ adapter tương ứng) |
| Dịch trực tiếp trong AI IDE (Làn B) | `Dịch trực tiếp W3_DIRECT cho <novel_id> C1_120` *(hoặc đổi làn/adapter trước khi có RAW0)* | Bản dịch từng đoạn đã kiểm duyệt + `W3_DIRECT_MERGED_RAW0.txt` ghép liền mạch vào `W4` |
| Kiểm lỗi 4 lớp `RAW0` (Full hoặc Gọn) | `Chạy W4 cho <novel_id> C1_120 với <đường_dẫn_RAW0>` | `Reader_CURRENT.txt`, `QA_LEDGER.jsonl`, bảng `BEFORE/AFTER`, Gate `A51` |
| Khóa bản tự sửa tay | `/save-edits` | Khóa `E_REVERTS_FIX` cho các chỉnh sửa thủ công |
| Sửa & Xuất thành phẩm / Vá `POSTED` | `Chạy W5 cho <novel_id> C1_120` *(hoặc "vá chọn lọc chương 102,107 đã đăng và xuất publish-only")* | `batches/<batch_id>/exports/<export_id>/` (sao lưu tự động khi vá `POSTED` + biên nhận SHA-256) |
| Đánh dấu chương đã đăng | `Khóa POSTED C1-20 cho <novel_id>` | Khóa SHA-256 từng chương trong `CHAPTER_MAP.csv` |
| Học cải tiến / Kéo nâng cấp Preset | `Chạy W6 cho <novel_id> C1_120` *(hoặc "kiểm tra preset-refresh" / "compact-history")* | Sửa tận gốc `JOB1–4` / `NO_PROMOTION` / nâng cấp chọn lọc quy tắc giữa 2 lô |
| Cắt nhỏ Source lớn / Chẩn đoán / Cập nhật | `batch.py split-source` · `python -B nwu.py diagnose --json` · `/upgrade` | Cắt nguồn lớn ngoại tuyến thành các phần `100` chương (`<= 8 MB`) cho Cloud, kiểm tra sức khỏe chỉ-đọc (`0` ghi file, tách bạch với phục hồi sự cố 5 lớp) hoặc nâng cấp NWU an toàn |

---

<a id="hako"></a>

### Dùng Hako khi bạn cần

> “Xem trước việc đăng chương 21–24 vào tập 2. Chương 22 có chú thích, giữ đúng vị trí. Chưa gửi gì lên Hako.”

Bạn chỉ cần nói rõ truyện và việc cần làm. Trợ lý tự chuẩn bị tệp, đối chiếu đúng tập và ID chương rồi báo phần sẽ thay đổi. Nếu một chương cần giữ định dạng hoặc chú thích, hãy tách chương đó khỏi lô TXT.

| Bạn cần | Trợ lý thực hiện |
| --- | --- |
| Lấy bản được phép sử dụng | Xem mục lục trước, chọn tập, khoảng hoặc từng chương. Tiếp tục từ thư mục đã lưu, lấy bản cập nhật hoặc dựng lại TXT, Markdown và EPUB 3 ngoại tuyến. |
| Giữ chú thích | Ghi `[[note: lời giải thích]]` ngay sau cụm từ. Khi xuất, giữ trong dòng, chuyển xuống cuối chương hoặc bỏ khỏi bản xuất theo yêu cầu. EPUB 3 hỗ trợ liên kết chú thích. |
| Đăng và sửa | Tạo một chương hoặc một lô TXT từ 1 đến 20 chương, tối đa 5 MB. Sửa nhiều chương đã có theo ID, di chuyển và sắp lại thứ tự. Tạo, sửa, dời điểm neo hoặc gỡ chú thích. |
| Quản lý tập và xóa | Tạo, đổi tên hoặc sắp lại tập. Chỉ xóa tập rỗng. Mỗi ID chương có một yêu cầu riêng. Phân biệt đã xóa với đang chờ điều hành viên xử lý. Không tự xóa bình luận. |

**Trên điện thoại**, bạn có thể chuẩn bị bản xuất và tự đăng bằng trình duyệt. Với **Hybrid**, chuyển gói đã xuất sang PC và kiểm tra mã SHA-256 trước khi dùng. **Trên PC**, thao tác cần đăng nhập dùng Playwright và hồ sơ trình duyệt riêng bên ngoài thư mục đồng bộ. Không gửi cookie hoặc mật khẩu qua chat.

**Trước khi gửi**, trợ lý kiểm tra đúng nơi đăng và trình bày thay đổi. Nếu kết quả chưa rõ, trợ lý dừng để đối chiếu, không gửi lại. Xuất tệp không tự đánh dấu chương đã đăng.

<details>
<summary>Lệnh xem trước dành cho người muốn kiểm tra</summary>

Trước hết, kiểm tra `publish --help`. Nếu chưa có `manage`, dừng ở bước xuất tệp. Với mã truyện `N` và mã lượt mới `RUN`, trợ lý soạn `novels/<novel_id>/staging/RUN/request.json`, rồi chạy `python -B nwu.py publish manage --novel N --packet RUN` để tạo `prepared.json`. Chỉ thêm `--apply` khi đã có quyền gửi đúng dữ liệu và thao tác đó. Sửa hàng loạt theo ID dùng gói `update.json` riêng với `publish sync --novel N --batch B --packet RUN`.

</details>

---

## 3.5. Dùng Trên Điện Thoại: Antigravity Remote Control & Cloud-Only (Gemini Tasks + Google Drive)

Bạn có 2 cách điều khiển hoặc chạy trọn vòng đời NWU từ điện thoại:

1. **Antigravity Remote Control (Khi chạy trên PC Antigravity — Thiết lập 1 lần):**
   - **Bước 1:** Bật **Remote Control** trong *Settings* của Antigravity trên PC.
   - **Bước 2:** Mở `https://antigravity.google.com` trên điện thoại, đăng nhập cùng tài khoản và kết nối tới PC.
   - **Bước 3:** Mở tab **Remote** để tiếp tục giao tiếp và điều khiển agent từ xa.
   - *(Lưu ý: PC vẫn cần bật để chạy workflow bình thường; điện thoại chỉ thay thế giao diện trò chuyện với agent.)*
2. **Hybrid (PC + Google Drive Desktop + Gemini Tasks) & Mobile-Only (Điện thoại + Google Drive + Gemini Tasks, không cần PC):**
   - **Mobile-Only (không có PC):** Tải Release ZIP từ GitHub (`/releases/latest`) vào 1 thư mục Drive (`NWU` hoặc `NWU_SHARED`) -> dán 1 lần **Variant B (Mobile-Only)** tại [docs/GEMINI_TASK_USER_SKILL.md](docs/GEMINI_TASK_USER_SKILL.md) vào Gemini Tasks -> để AI giải nén và chạy trọn vòng đời `/new -> W1..W6 -> /upgrade` (dùng `python -B nwu.py upgrade --zip <release.zip>` có journal chống crash, nâng cấp Core tại chỗ không copy `novels/`).
   - **Hybrid PC ↔ Cloud:** Đồng bộ trực tiếp 2 chiều toàn thư mục NWU hiện có bằng Google Drive Desktop (giữ nguyên đường dẫn PC; khóa `.lock` ở OS-local `%TEMP%` ngoài Drive; tùy chọn `--separate-git-dir` nếu PC dùng Git; giữ bí mật/profile trình duyệt ngoài Drive) và dùng **Variant A (PC Hybrid)** tại [docs/GEMINI_TASK_USER_SKILL.md](docs/GEMINI_TASK_USER_SKILL.md). Điện thoại trong luồng này là Hybrid gắn với PC đã có, không phải Mobile-only.
   - **Tải đầy đủ hệ thống làm việc nhẹ (ưu tiên gói ZIP Core), sau đó tải chọn lọc dữ liệu truyện nặng:** Đầu mỗi phiên trên Gemini Tasks (cả PC Hybrid lẫn Mobile-Only, Main và Subagent), AI **bắt buộc tải đầy đủ toàn bộ hệ thống/công cụ làm việc nhẹ hiện hành** — ưu tiên giải nén gói nội bộ `_gemini_tasks/CORE_HYDRATION.zip` (sau khi đối chiếu `2` điểm với `SYSTEM_VERSIONS.json` sống trên Drive để chống lệch đời; nếu chưa có hoặc lệch thì tải trực tiếp rồi tự làm mới gói ZIP) — bảo toàn đúng cấu trúc đường dẫn tương đối, thư mục chấm `.agents/`, file 0-byte khi Drive xác nhận kích thước 0, kiểm chứng `diagnose OK` (`9/9`) và tải bộ tệp thẩm quyền nhẹ của truyện đang làm (tải vào sandbox không đồng nghĩa đọc hết vào prompt context; lệnh nói tự nhiên áp dụng đúng quy tắc stage như slash command). Với `Source Tổng` lớn trên Cloud, dùng sẵn bản cắt `source_parts/` (tạo bởi `batch.py split-source`) hoặc fallback tải trực tiếp `SOURCE/ORIGINAL/` qua link/ID Drive nếu phân đoạn chưa đủ. Trình tự chốt cổng: tóm tắt rõ cho bạn xem -> bạn duyệt -> mới đồng bộ gói đầu ra lên Drive. Sau khi xác định `NOVEL_PROFILE.json`, chỉ tải chọn lọc dữ liệu truyện nặng (`novels/` có thể `600+ MiB`, `PINNED_PRIMARY` chỉ tải nguồn chuẩn đã chốt + phân đoạn cần dùng; loại trừ truyện khác, `.git/`, cache, `_drive_superseded/`, `_gemini_tasks/`, lịch sử và exports cũ). *Lưu ý runtime:* Gemini Tasks chặn kết nối mạng trực tiếp tới Hako (`POLICY_DECISION_DENY`) — không bypass policy; hãy chạy `crawl/publish hako` trên PC hoặc xuất gói `publish_bundle.json` từ Cloud về PC để đăng.
   - **Dùng thêm tài khoản Google (tùy chọn chung cho mọi người thiết lập Tasks):** Nếu hiện tại hoặc sau này muốn dùng thêm tài khoản Google trên Gemini Tasks, hãy chia sẻ thư mục dự án NWU đang dùng cho tài khoản đó với quyền chỉnh sửa, rồi sao chép prompt tạo Skill mẫu và gửi cho Gemini Tasks trên tài khoản đó để Gemini tạo Skill. Không cần tạo thêm thư mục hay sao chép dự án.

---

## 4. Bản Đồ Tài Liệu Kỹ Thuật (Chủ Yếu Cho AI & Dev)

- Tổng quan Repo: [README.md](README.md) · Lịch sử phiên bản (`Epoch-Locked Pragmatic SemVer`): [CHANGELOG.md](CHANGELOG.md)
- Kho 10 thể loại `zh -> vi`: [presets/README.md](presets/README.md) · Chỉ mục tình huống hiếm (`Cold-Shelf`): [presets/RARE_CASE_INDEX.md](presets/RARE_CASE_INDEX.md)
- Chuẩn Benchmark thực thi liên tục `G08`: [workflow/BENCHMARK_PROTOCOL_G08.md](workflow/BENCHMARK_PROTOCOL_G08.md)
- Hướng dẫn nâng cấp & `preset-refresh` cho truyện cũ: [UPGRADE.md](UPGRADE.md)
- Hiến pháp Agent, Giao tiếp & Phục hồi Sự cố 5 lớp: [AGENTS.md](AGENTS.md), [workflow/COMMUNICATION_PROTOCOL.md](workflow/COMMUNICATION_PROTOCOL.md), [.agents/rules/nwu-safety-invariants.md](.agents/rules/nwu-safety-invariants.md)
- Hợp đồng từng Stage: `workflow/stages/{W1_SOURCE,W2_TERMINOLOGY,W3_DIRECT,W4_READER_QA,W5_CORRECTION_EXPORT,W6_LEARNING}.md`
- Hợp đồng Helper CLI & Exit Code (`batch`, `integrity`, `guarded_patch`, `export`, `radar`, `context_budget`, `tool_obligations`): [workflow/helpers/CLI_INTERFACE.md](workflow/helpers/CLI_INTERFACE.md)
- Đóng góp & Tiêu chuẩn PR: [CONTRIBUTING.md](CONTRIBUTING.md)
- Trạng thái Workspace: [WORKSPACE.json](WORKSPACE.json)

---

## 5. Giấy phép & Quyền đối với Đầu ra (Output Ownership)

- **Giấy phép phần mềm:** GNU Affero General Public License v3.0 only (**`AGPL-3.0-only`**) — xem [LICENSE](LICENSE), [NOTICE](NOTICE) và [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
- **Output Ownership (theo chuẩn FSF):** NWU claims no copyright or copyleft over user source texts, glossaries, style guides, or translated outputs solely because they were generated or processed with NWU. All rights and obligations in the underlying source works, third-party materials, and any output containing substantial portions of NWU program code remain governed by their respective terms. *(Nói gọn: dùng NWU không làm áp copyleft AGPL-3.0 lên bản dịch hay từ điển bạn tạo ra, đồng thời NWU không tuyên bố quyền sở hữu bản dịch vượt quá quyền hợp pháp đối với tác phẩm nguồn.)*
