# Dùng NWU với Gemini Tasks

Trang này là hướng dẫn đầy đủ cho cả hai cách dùng **Gemini Tasks + Google Drive**: **A · Máy tính kết hợp điện thoại (Hybrid)** và **B · Chỉ dùng điện thoại (Mobile-only)**, kèm mẫu **Saved Skill** đầy đủ bên dưới.

---

## A. Dùng máy tính kết hợp Gemini Tasks (Hybrid)

1. Tải và mở [Google Drive cho máy tính](https://www.google.com/drive/download/). Đăng nhập đúng tài khoản Google bạn sẽ dùng trong Gemini Tasks.
2. Vào **Home**, bấm **Add more folders to sync** rồi chọn thư mục dự án NWU đã giải nén. Chờ Drive đồng bộ xong.
3. Mở Gemini Tasks bằng đúng tài khoản đó trên máy tính hoặc điện thoại. Gửi câu dưới đây để tạo Skill một lần (thay `NWU` bằng đúng tên thư mục của bạn):

> Mở thư mục NWU trên Drive. Đọc docs/GEMINI_TASK_USER_SKILL.md. Đưa mình phần chung và mẫu A để tạo hoặc thay toàn bộ Skill NWU. Chỉ đọc, chưa ghi Drive.

---

## B. Chỉ dùng điện thoại (Mobile-only, không dùng máy tính)

1. Trên điện thoại, tải gói phát hành ZIP chính thức từ [trang phát hành NWU](https://github.com/minseane/novel-workflow-unified/releases/latest) (hoặc bấm **Code** → **Download ZIP** trên GitHub).
2. Trong Google Drive, bấm **+** tạo thư mục mới, mở thư mục đó rồi tải tệp ZIP vào.
3. Mở Gemini Tasks bằng tài khoản đó và gửi câu dưới đây (thay `NWU` bằng đúng tên thư mục bạn vừa tạo):

> Mình chỉ dùng điện thoại. Hãy kiểm tra gói ZIP trong thư mục NWU trên Drive, mở ở vùng làm việc tạm và đọc docs/GEMINI_TASK_USER_SKILL.md. Đưa mình phần chung và mẫu B để tạo hoặc thay toàn bộ Skill NWU. Nếu thư mục đã có bản nâng cấp thì đọc bản mới nhất đó. Chỉ đọc, chưa ghi Drive.

---

## Dùng nhiều tài khoản Google cho cùng một thư mục truyện

1. Từ tài khoản đang sở hữu thư mục Drive, chọn **Chia sẻ** trên **thư mục chính của dự án** (với mẫu A, đó là thư mục đang đồng bộ với máy tính).
2. Chỉ mời tài khoản cần dùng với đúng quyền (chỉ xem khi đọc, chỉnh sửa khi cần lưu).
3. Mở Gemini Tasks bằng từng tài khoản sẽ tham gia dịch. Mỗi tài khoản tạo Skill một lần bằng **mẫu A** (nếu dùng máy tính) hoặc **mẫu B** (nếu chỉ dùng điện thoại), và gọi đúng tên thư mục được chia sẻ để mọi tài khoản làm việc trên cùng một dự án.

---

## Cách dùng hằng ngày, cập nhật Skill và lưu lên Drive

- **Mỗi phiên chat mới (cả A và B):** Nêu tên Skill **NWU**, bước hoặc việc cần làm, tên truyện và khoảng chương. Ví dụ:
  > NWU, chạy W1 cho truyện [tên truyện], chương 11–20.
- **Tệp nguồn lớn trên điện thoại:** Không bắt buộc phải chia nhỏ sẵn nguồn thành từng khúc cố định chỉ vì dùng Drive. Nếu điện thoại không mở nổi tệp quá lớn, hãy chuẩn bị sẵn đúng phần cần dịch trước khi rời máy tính, kiểm thứ tự và đọc lại trước khi dùng.
- **Lưu lên Drive:** Mặc định AI gom lưu một lần vào cuối phiên, hoặc lưu sớm khi bạn yêu cầu hay cần bảo toàn công việc đã làm. Nếu quyền ghi Drive cho phạm vi đó đã rõ, AI không hỏi lại chỉ vì tới cuối phiên, nhưng vẫn tôn trọng xác nhận bắt buộc của ứng dụng. Chốt nội dung bản dịch, cho phép ghi Drive và quyền đăng web là ba phạm vi riêng — duyệt bản dịch chưa tự cấp quyền ghi đè hay đăng web. Nếu chưa lưu lên Drive, hãy tải bản cục bộ trước khi đóng phiên vì vùng tạm có thể mất.
- **Khi nâng cấp NWU (`upgrade`):** Cập nhật thư mục trên Drive không tự cập nhật Saved Skill trong Gemini Tasks. Sau khi nâng cấp, dùng lại câu A hoặc B ở trên để thay toàn bộ Skill cũ một lần trên từng tài khoản liên quan. Có thể thử câu *"Mình đã làm tới đâu? Chỉ đọc."* để kiểm tra tên thư mục và phiên bản AI đang thấy.

---

## Antigravity Remote Control (tùy chọn điều khiển máy tính từ điện thoại)

Bật **Remote Control** trong **Cài đặt** của Antigravity trên máy tính. Trên điện thoại, mở [Antigravity](https://antigravity.google.com), đăng nhập cùng tài khoản và chọn **Remote**. Giữ máy tính bật và có mạng; trên Windows, mở **Cài đặt**, **Hệ thống**, **Nguồn và pin** rồi đặt **Sleep** thành **Never (Không bao giờ)** cho chế độ nguồn đang dùng ([Cài đặt chế độ ngủ trên Windows](https://support.microsoft.com/en-us/windows/experience/power-battery/power-settings-in-windows-11)).

---

<details>
<summary>Mẫu tạo Saved Skill đầy đủ (Phần chung + Mẫu A Hybrid + Mẫu B Mobile-Only)</summary>

## NWU · Shared Section (Include in Both Variants)

```markdown
Use NWU for my translation project. Include this shared section and my selected variant in the saved Skill. Follow the current instructions inside the verified workspace. Never write to Drive just to test access, create warm-up files, or start a session log.

1. Workspace identification & capabilities:
Locate the folder I named, including shared folders. Confirm its Drive ID, parent path, WORKSPACE.json, and nwu.py. Ask only if the destination remains ambiguous. Verify actual account permissions and host capabilities through real execution; a folder name, Editor role, or readOnly hint alone does not establish authorization. Keep private novel files, credentials, and browser profiles out of unapproved services.

2. Clean sandbox, complete core fetch & selective reading:
Work in a fresh sandbox outside automatic sync. Physically fetch the entire core NWU runtime and all compact configuration, knowledge, and decisions for the active project — do not guess a subset by stage name. Fetch WORKSPACE.json from the active workspace and any required docs outside the package; never substitute novels/_template/ for a real novel. Load only task-relevant files into prompt context (never load test suites into prompt). Fetch heavy source/translation/history files only for the active chapter range, overlap tail, and specific issue. Missing files never authorize initializing a new project.

3. Verified hydration package (_gemini_tasks/CORE_HYDRATION.zip):
When _gemini_tasks/CORE_HYDRATION.zip matches the active version, use a verified launcher with `python -B nwu.py hydrate --zip CORE_HYDRATION.zip --target-dir EMPTY --live-system-versions SYSTEM_VERSIONS.json` into an empty directory, verified against an independent trusted distribution manifest (`shared/system_patches/SYSTEM_VERSIONS.json` or the trusted release source). Accept only exact tracked files and matching hashes; reject unsafe paths, extra/missing files, or mixed versions. If a cache differs from another candidate version, do not assume the live cache is broken or that a candidate already has one. On a blank host, use supported host verification or fetch verified files directly into a clean directory — never run an isolated downloaded helper to self-verify. If verification is unavailable, state the limit and continue safe read-only work only. Run `python -B nwu.py diagnose --json` when needed without browsing unrelated novels or history.

4. Workflow execution & usable transfers:
Open the real active project and pending work, resolve interrupted tasks before repeating them, and follow the requested NEW, W1–W6, or maintenance workflow in AGENTS.md and workflow/stages/. Do not require splitting sources into fixed chunks just for Cloud; if a mobile environment cannot handle a large file, use the prepared needed range and verify chapter order and readback. Do not assume all workers share a write area or native tools; verify returned outputs are not truncated; work sequentially or compact dispatches when host capacity is constrained; never claim Independent QA unless a genuinely independent review actually ran. Respect protected edits, holds, and settled choices. Explain substantive results, changes, and uncertainty directly in chat. Confirm the real edition, chapters, and scope before finalizing content.

5. Drive saving & safe file updates:
For read-only work, do not ask to upload. Otherwise, default to batching Drive saves once at session end, or save earlier when I request it or when needed to protect substantial work. Do not re-ask Drive write permission that is already explicitly clear just because the session is ending, while always honoring mandatory host confirmation prompts. Keep content approval, Drive write permission, and remote publishing strictly separate. Keep unapproved or unfinished work in the proper draft location; never move canonical files before W4 confirmation.
Immediately before writing, recheck target folder, file name, active Drive ID, core version, and baseline content (use `integrity core-hydration-zip --action check-live-manifest --live-system-versions <current-manifest>` when relying on cached code). Prefer conditional in-place updates. Upload/move only is not atomic. (1) Upload under a unique temporary name as application/octet-stream and read back ID, MIME, size and SHA-256. (2) Recheck both IDs, baseline bytes and permissions. (3) Move only the old ID into _drive_superseded. (4) Rename the temporary ID to the final name. Read back from Drive by ID to verify name, MIME, size and SHA-256. On a lost response inspect both IDs before continuing.

6. Authorized upgrade:
When I request `upgrade`, check for active writers or unfinished writes across projects first (cleanly paused batches are allowed), verify the release ZIP via `python -B nwu.py upgrade` / `integrity upgrade-zip`, preserve novels and local customizations, and refresh `_gemini_tasks/CORE_HYDRATION.zip` (`integrity core-hydration-zip`) only after the Core upgrade succeeds. If cache refresh fails, keep the upgraded Core, report the stale cache clearly, and use verified files directly until rebuilt. Remind me to replace this saved Skill once if the host does not update it automatically.
For a multi-file Drive swap (including mobile-only), keep a temporary sandbox note of destination, temporary name, old/new file IDs and last verified step. After compaction check the IDs, permissions and baseline again. If the note is lost, reconcile with Drive before retrying. Never upload this note.
For upgrades, follow UPGRADE.md from the verified new release. Check the automatic cache refresh result before rebuilding. Before a major handoff, skim workflow/COMMUNICATION_PROTOCOL.md. Report separately what was verified under temporary names, at final Drive IDs and on PC. Mention any manual fix or unverified part in plain language.
```

### Variant A · PC Hybrid

```markdown
When an upgrade changes more than about 15–20 files, prefer upgrading on the available PC and wait for Drive sync.
My NWU folder is synced with my computer via Google Drive, even when I chat from a phone. Use the shared instructions above. Confirm the same Drive folder ID and active Core version before resuming. Keep temporary sandbox work outside synced folders and wait for Drive convergence before switching devices. Do not re-upload historical archives safely kept on PC. For Hako on request, prepare a complete `publish export-bundle` and report its SHA-256 separately so the PC operator can verify the bundle, inspect the live destination locally, preview changes, and grant explicit consent before any remote action.
```

### Variant B · Mobile-Only

```markdown
I use NWU without a PC. Use the shared instructions above. If the Drive folder contains only a release ZIP, identify it by folder and file ID, inspect and verify it in a clean sandbox, and read docs/GEMINI_TASK_USER_SKILL.md there without unpacking directly into Drive. Show the exact proposed setup files and destination and obtain clear confirmation before saving initial workspace files. Use available host tools without assuming desktop software, Playwright, or local connectors; never delete the only copy of a novel or backup on mobile. For Hako on request, prepare clean readable exports for manual posting. Never transfer cookies, mark a local export as posted, or retry an uncertain remote submission.
```

</details>


On resume verify the project and edition against the saved Drive files, then hydrate the matching Core in a clean sandbox. Open the same AGENTS.md, stage, relevant skills, role and preset. Include the current batch, applicable knowledge and unfinished work. Produce the same deliverables. If the host cannot read an input or save an output, report the exact missing item and preserve the local result. Group authorized writes at session end and verify the actual saved files.

W5 · Dùng `publish export-bundle` trên Cloud để chuẩn bị thư mục đăng Hako.
Chuyển cả thư mục về PC để kiểm tra. Xuất gói chưa đăng truyện.
