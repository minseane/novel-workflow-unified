# Genre Seed: Hình Sự / Pháp Y / Trinh Thám / Suy Luận (`mystery_forensic_crime`)

> **Phạm vi:** Trinh thám hình sự, phá án hiện đại, pháp y khám nghiệm, tâm lý học tội phạm, trinh thám cổ điển (bản cách / suy luận mật thất), và **Secondary Mixin phá án** (khi ghép với Đô thị hoặc Cổ trang). Dùng làm hạt giống 1 lần tại `NEW` (`Zero Live-Link`).
> **Quy ước nhãn quy tắc:** `[HARD]` bắt buộc · `[DEFAULT]` mặc định theo thể loại · `[STYLE_OPTION]` lựa chọn phong cách khóa tại `NEW` · `[EXCEPTION]` ngoại lệ bảo vệ dụng ý văn học.

---

## 1. Giọng Văn Lạnh Chính Xác & Nguyên Tắc Bảo Toàn Manh Mối (`Fair-Play Clues`)

Trong trinh thám và pháp y, **một lỗi nhỏ về giới từ chỉ hướng, thì động từ, số phút hay mức độ chắc chắn có thể phá hỏng hoàn toàn lời giải phá án sau đó hàng chục chương!**

1. **`[DEFAULT]` Giọng văn kỷ luật, sắc lạnh, tiết chế cảm xúc:**
   - Lời kể khách quan, câu văn gọn, logic mạch lạc; cảnh khám nghiệm tử thi, khám nghiệm hiện trường và thẩm vấn dùng giọng chuyên môn điềm tĩnh, **không** pha khẩu ngữ tấu hài lạc tông hoặc sến sẩm ngôn tình.
   - Tách rạch ròi giữa **lời khai chủ quan của nhân chứng** (có thể nói dối, nhớ nhầm, lấp lửng) và **kết luận giám định khoa học**.
2. **`[HARD]` Luật Chống Phá Manh Mối (`Anti-Disambiguation & Scene-Faithful Reveal`):**
   - **Cấm làm rõ điểm mờ cố ý:** Nếu nguyên tác dùng đại từ trung tính, lời khai lập lờ, câu đa nghĩa hoặc thứ tự hành động gây nhiễu để giấu hung thủ, bản Việt PHẢI giữ nguyên mức độ mơ hồ tương đương!
   - **Cấm hợp lý hóa mâu thuẫn:** Nếu nhân chứng nói lệch giờ (`8 giờ 15` ở chương 12 vs `8 giờ 20` ở chương 14) hoặc mô tả bất nhất — đó thường là **manh mối phá án**, tuyệt đối không tự "sửa cho khớp"!
   - **Cấm chêm chú thích hay lời giải thích tiết lộ hung thủ/động cơ vào chính văn** (trong hồ sơ/glossary nội bộ cho AI vẫn có thể ghi rõ mốc và điểm nhìn để dịch giữ đúng độ mơ hồ của từng cảnh).
3. **`[HARD]` Sai lệch định lượng là lỗi `Blocking`:**
   - Mọi chi tiết về **mốc giờ**, **khoảng cách**, **góc đâm / hướng lực**, **tay trái / tay phải**, **trình tự trước–sau** (`trước khi chết` vs `sau khi chết`, `nhiệt độ thi thể`, `thời gian tử vong ước tính`) phải khớp tuyệt đối 100% nguyên tác.

---

## 2. Xưng Hô Công Vụ vs Đời Thường (`A -> B` ≠ `B -> A`)

| Cặp giao tiếp | Xưng hô chuẩn `vi` | Bẫy AI hay mắc |
|---|---|---|
| **Đội trưởng hình sự ↔ Cảnh sát viên / Cấp dưới** | Đội trưởng: `tôi – cậu / cô / <Họ>`. Cấp dưới: `tôi / em – đội trưởng / sếp / anh <Họ>` | Trôi sang `mày – tao` suồng sã trong cuộc họp án hoặc `anh – em` sến sẩm khi chưa thân. |
| **Điều tra viên ↔ Nghi phạm / Nhân chứng** | `tôi – anh / chị / ông / bà / cô` (lạnh, giữ khoảng cách chuyên nghiệp); khi thẩm vấn gắt có thể hạ xuống `anh / anh ta / ngươi` tùy sắc thái | AI dịch `你` của điều tra viên thành `cậu` (quá thân) hoặc `bạn` (như chăm sóc khách hàng!). |
| **Pháp y ↔ Đội hình sự** | `tôi – bác sĩ <Họ> / pháp y <Họ> / đội trưởng` | Nhầm vai cấp bậc; dịch `法医` thành *"bác sĩ luật"* (lỗi AI kinh điển!). |
| **Cơ quan tố tụng / Tòa án** | `công tố viên`, `kiểm sát viên`, `thẩm phán`, `luật sư bào chữa`, `bị cáo`, `người làm chứng` | Nhầm `检察官` (kiểm sát viên/công tố viên) với `警官` (cảnh sát) hoặc `法官` (thẩm phán). |
| **Cổ trang phá án (khi dùng làm Secondary Mixin)** | Giữ khung xưng hô theo `primary_genre` (`bổn quan`, `đại nhân`, `ngỗ tác`, `bộ khoái`, `thảo dân`) | Bê `đội trưởng / cảnh sát` hiện đại vào cổ trang! |

---

## 3. Khung Thuật Ngữ Pháp Y, Dấu Vết Học & Tố Tụng Chuẩn Việt (`W2`)

Chỉ khóa vào `MASTER_GLOSSARY.json` những thuật ngữ **thực sự xuất hiện trong `Source Tổng`**, đảm bảo chuẩn y–pháp Việt Nam:

- **Pháp y khám nghiệm (`法医学`):** `第一现场 / 第二现场` (*hiện trường thứ nhất / hiện trường thứ hai* — nơi gây án vs nơi phi tang!), `抛尸现场` (*hiện trường phi tang xác*), `尸斑` (*vết hoen tử thi*), `尸僵` (*cứng tử thi / co cứng tử thi*), `尸冷` (*lạnh tử thi*), `角膜混浊` (*đục giác mạc*), `机械性窒息` (*ngạt cơ học*), `生前伤 / 死后伤` (*vết thương trước khi chết / sau khi chết*), `抵抗伤` (*vết thương phòng vệ / chống cự*), `创口 / 创缘` (*miệng vết thương / bờ vết thương*), `锐器伤 / 钝器伤` (*vết thương do vật sắc nhọn / vật tày*), `勒痕 / 索沟` (*vết hằn siết cổ / rãnh dây*), `毒理检测` (*xét nghiệm độc chất*), `尸检报告` (*biên bản khám nghiệm tử thi*).
- **Hình sự & Tố tụng (`刑侦`):** `刑警队 / 刑侦支队` (*Đội Cảnh sát Hình sự / Chi đội Điều tra Hình sự*), `重案组` (*Đội Trọng án*), `痕迹检验 / 痕检` (*giám định dấu vết*), `物证` (*vật chứng*), `不在场证明` (*chứng cứ ngoại phạm*), `作案动机` (*động cơ gây án*), `作案手法 (MO)` (*thủ đoạn gây án*), `犯罪心理画像` (*phác họa tâm lý tội phạm*), `笔录` (*biên bản lấy lời khai*), `立案` (*khởi tố vụ án / lập án*), `批捕` (*phê chuẩn lệnh bắt*), `嫌疑人` (*nghi phạm* — **KHÔNG** gọi sớm là *hung thủ* `凶手` trước khi kết luận!).
- **Phân nhánh Cổ trang phá án (Mixin):** `仵作` (*ngỗ tác*), `验尸` (*nghiệm thi*), `捕快` (*bộ khoái*), `衙门` (*nha môn*), `状纸` (*đơn kiện / trạng từ*), `供词` (*lời cung*), `画押` (*điểm chỉ ký cung*).

---

## 4. Lỗi AI Đặc Thù, Ví Dụ Đúng/Sai & Phản Ví Dụ (`[EXCEPTION]`)

| Loại tình huống | Gốc `zh` | Bản Sai (AI / Convert) | Bản Chuẩn Việt |
|---|---|---|---|
| **Mất phân biệt `生前伤 / 死后伤` & hướng** | `死者左颈动脉处的切口边缘整齐，无生活反应，属死后伤。` | *"Vết cắt ở động mạch cổ phải nạn nhân khá gọn, không có phản ứng sống, là vết thương khi chết."* (Sai trái->phải + mơ hồ thời điểm!) | *"Vết cắt tại động mạch cảnh trái của nạn nhân có bờ vết thương sắc gọn, không có phản ứng sống, là vết thương hình thành sau khi chết."* |
| **Gán sớm `嫌疑人 -> hung thủ`** | `目前他仍是头号嫌疑人，但尚未排除不在场证明。` | *"Hiện tại hắn vẫn là hung thủ số một, nhưng chưa loại trừ được chứng cứ vắng mặt."* | *"Hiện tại anh ta vẫn là nghi phạm số một, nhưng chứng cứ ngoại phạm vẫn chưa bị bác bỏ."* |
| **Chặn lỗi làm rõ điểm mờ (`[EXCEPTION]`)** | `“那个人穿着深色雨衣，声音沙哑，根本分不清男女。”` | *"Gã đàn ông đó mặc áo mưa tối màu, giọng khàn đặc, không rõ là nam hay nữ."* (AI tự điền *"gã đàn ông"* phá tung bí ẩn!) | *"“Người đó mặc áo mưa tối màu, giọng khàn đặc, hoàn toàn không phân biệt được là nam hay nữ.”"* |
| **Tình huống nhập nhằng (Lời khai lấp lửng)** | `“我大概十点离开，也许十点十分吧，记不清了。”` | *"Tôi rời đi lúc mười giờ mười phút."* (AI cắt mất `大概 / 也许 / 记不清`!) | *"“Tôi rời đi tầm mười giờ, có khi mười giờ mười cũng nên, không nhớ rõ nữa.”"* |
| **Phản ví dụ (`[EXCEPTION]` — giữ khẩu ngữ thô của nhân chứng dân dã)** | Nhân chứng chợ cá khai báo lộn xộn, nói lắp, dùng tiếng lóng | AI chỉnh lời khai thành câu văn hành chính trơn tru như báo cáo cảnh sát! | Giữ nguyên độ lộn xộn, ngập ngừng trong lời khai trực tiếp; chỉ dùng giọng hành chính trong bản ghi biên bản chính thức. |

---

## 5. Bảng Kiểm Chứng Nhanh (`W2` / `W4` Verification Checklist)

- [ ] **Toàn vẹn manh mối vật lý:** Rà soát từng con số giờ, phút, cm, trái/phải, hướng đông/tây, vết thương trước/sau khi chết (`0` sai lệch).
- [ ] **Chính xác thuật ngữ y–pháp:** Không dịch thô `尸斑/尸僵/不在场证明/法医/物证/第一现场`.
- [ ] **Chống lộ & chống "sửa hộ" tác giả:** Không biến `嫌疑人` thành *hung thủ*, không tự làm khớp lời khai mâu thuẫn, không thêm giới tính cho nhân vật bí ẩn.
- [ ] **Ranh giới xưng hô:** Công vụ lạnh/rõ vai vế vs đời thường tách biệt; khi làm Secondary Mixin, tôn trọng tuyệt đối giọng và thời đại của `primary_genre`.
- [ ] **Độ rào đón lời khai:** Bảo toàn 100% `大概`, `好像`, `大概吧`, `不敢确定`, `未必`.
