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
- Khi đã xác nhận lưu hoặc nâng cấp xong, bạn có thể dọn cả `_drive_superseded/` trên Drive, gồm các bản xem trước và bản đọc dài trong `_drive_superseded/previews/`, mà không ảnh hưởng đến truyện hay Core.
- **Lưu lên Drive:** Mặc định AI gom lưu một lần vào cuối phiên, hoặc lưu sớm khi bạn yêu cầu hay cần bảo toàn công việc đã làm. Nếu quyền ghi Drive cho phạm vi đó đã rõ, AI không hỏi lại chỉ vì tới cuối phiên, nhưng vẫn tôn trọng xác nhận bắt buộc của ứng dụng. Chốt nội dung bản dịch, cho phép ghi Drive và quyền đăng web là ba phạm vi riêng — duyệt bản dịch chưa tự cấp quyền ghi đè hay đăng web. Nếu chưa lưu lên Drive, hãy tải bản cục bộ trước khi đóng phiên vì vùng tạm có thể mất.
- Khi mẫu đổi, AI cập nhật Saved Skill nếu có công cụ hoặc gửi bạn mẫu thay thế.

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
Open AGENTS.md, the stage and relevant skill, role and preset. Verify the book, edition and batch against the active Drive files. After hydrate, restore the real WORKSPACE.json and project files, then diagnose. After compaction reuse a matching sandbox, rehydrating only if missing or stale. Reopen current state, drafts and relevant CANON_STYLE.md decisions from disk. Check sessions, transcripts and outputs before resuming only unfinished work. Never repeat a pending write blindly.
If a large Drive input fails, use a verified range already available. Otherwise confirm the folder, ID, version and access, then share its viewUrl if available and ask for the missing part as an attachment. Verify order and coverage. Do not force fixed splits for Cloud.
Give each worker its role, scope and absolute input paths. Read in place. For term details use `python3 -B <workspace>/nwu.py batch glossary-query --workspace <workspace> --novel <id> --query <name> --json`. If temporary locks are blocked, Main runs it and shares the result. For separate write areas, assign a private temporary counterpart of the staging output. The worker writes only there and returns its absolute path, actual coverage and gaps. Main promptly copies the regular file to the assigned destination in the active batch, never following links or overwriting.
For Direct the worker self-checks the text. Main copies to the exact output from the current w3-next, then runs w3-record once with the chunk ID and `--newterms <tsv>` if supplied. Reject superseded work. Use short replies for small findings. If cross-reading fails, send smaller slices through allowed channels and check for truncation.
About 10 new worker starts were observed per user turn, not per chat or guaranteed. Follow AGENTS loads. Never give a W3 worker a second heavy cluster. Reuse only for light continuity. Reserve independent review and deltas. If full, preserve progress, ask for “tiếp” and resume only missing work after checking capacity. Without independent review keep the draft and report the gap.
After compaction and just before a Gate or major handoff skim workflow/COMMUNICATION_PROTOCOL.md. Summarize decisions and uncertainty in chat. Keep the user’s chosen form of address. Give scope, results, open choices and a recommendation. Skip Canvas for W2 tables, samples, W4 diffs, long reports and reading copies. If a large input download fails, share its viewUrl and identify the missing part.
Automatically save complete review documents as Google Docs (text/markdown) in _drive_superseded/previews/ and send each confirmed viewUrl immediately. Create missing preview folders without asking separately. Never expand sharing. Respect required host prompts.
For previews aim for ≤ 5,000 rendered paragraphs AND ≤ 320,000 characters AND ≤ 420,000 UTF-8 bytes each, ≤ 4 concurrent. Count headings and blank paragraphs. Prefer whole chapters and tidy groups of 5 or 10 when they fit. Split oversized chapters at natural breaks without loss. Regenerate changed parts instead of patching with docs_agent or substituting EPUB.
Auto-preview the full W2 table, five-chapter W3 sample and W4 edit report at their Gates, one document each if it fits. Reuse identical verified copies. After W3 link RAW0 and offer a reading preview only on request. After W4 acceptance link Reader and offer the set now or at W5.
At W5 reading start create the set once if not already current. For identical fixes show one before/after plus count and all chapters. For related but different edits show each pair with chapter. Offer one requested range preview instead of refreshing the set mid-edit. At W5 end refresh only changed groups. Skip reading sets for immediate posting or export-only work.
Read-only or no-upload instructions override this rule. Share an existing verified link or show the material in chat without writing. If blocked, say so immediately and provide the full readable copy in chat or as a local attachment. Preview permission covers no main files, exports/, Core changes or publication.
Always use application/octet-stream for actual workspace files, including novels/ and Core. If transfer fails, preserve the local result and report what is missing. Confirm scope before finalizing. Respect protected edits, holds and settled choices.

5. Drive saving & safe file updates:
For read-only work, do not ask to upload. For authorized workspace saves, default to batching Drive saves once at session end, or save earlier when I request it or when needed to protect substantial work. Do not re-ask Drive write permission that is already explicitly clear just because the session is ending, while always honoring mandatory host confirmation prompts. Keep content approval, Drive write permission, and remote publishing strictly separate. Keep unapproved or unfinished work in the proper draft location; never move canonical files before W4 confirmation.
Immediately before writing, recheck target folder, file name, active Drive ID, core version, and baseline content (use `integrity core-hydration-zip --action check-live-manifest --live-system-versions <current-manifest>` when relying on cached code). Transfer only new or changed files. Compare against opening SHA-256 (mtime is only a hint). Stop on remote drift. For drive:create_file pass a sandbox URI directly as base64_content: "file:///absolute/path/to/file", mime_type: "application/octet-stream" for actual files. Despite the field name, never encode or inline Base64.
For a multi-part export verify unique names, complete ordered ranges and each member’s bytes against the local export. Save only one ZIP to Drive, no loose parts. Apply full readback below to that ZIP and every changed primary file. If interrupted, report what was written, verified or still pending. Report observed MIME normalization without inventing causes.
Process authorized changes one file at a time. Before moving anything, ensure the new local file is ready, the destination is usable and replacements can be archived and the target matches the opening ID and SHA-256. Stop on duplicates, drift or uncertainty.
1. For a replacement, prefer one drive:update_file on the old ID to move it to _drive_superseded/ and append a unique timestamp before the extension (e.g. MASTER_GLOSSARY__20261221_194412_381.json, add a suffix on collision). Only if the host cannot combine both fields, rename the old ID with that timestamp first, then move the same ID to _drive_superseded/. Confirm the same ID, new parent and new name before step 2. If blocked, failed or uncertain at any point, stop before uploading. Skip this step for a new file.
2. Only if the final name is free, use drive:create_file once in the original folder under the final name. Read back from Drive by ID and verify the sole matching name, parent, raw non-Docs file, byte count and SHA-256 before continuing.
On failure stop the batch. If a response was lost, reconcile IDs, names and hashes before any retry. Never create blindly. Keep the old copy wherever it is and preserve all local results. Warn on the FIRST line if a main file is missing, wrong or unverified. Identify the archived copy and distinguish verified from unsaved or uncertain files. Return one emergency ZIP in chat with the entire intended batch at its relative paths.
Keep previews separate. For W5 preserve the export paths in CLI_INTERFACE.md and give bundle_sha256 for Hako handoff to PC.

6. Authorized upgrade:
When I request `upgrade`, check for active writers or unfinished writes across projects first (cleanly paused batches are allowed), verify the release ZIP via `python -B nwu.py upgrade` / `integrity upgrade-zip`, preserve novels and local customizations, and refresh `_gemini_tasks/CORE_HYDRATION.zip` (`integrity core-hydration-zip`) only after the Core upgrade succeeds. If cache refresh fails, keep the upgraded Core, report the stale cache clearly, and use verified files directly until rebuilt.
For a multi-file Drive swap (including mobile-only), keep a temporary sandbox note of destination, archive name, old/new file IDs and last verified step. After compaction check the IDs, permissions and baseline again. If the note is lost, reconcile with Drive before retrying. Never upload this note.
For upgrades, follow UPGRADE.md from the verified new release. Check the automatic cache refresh result before rebuilding. Report separately what was verified at final Drive IDs and on PC. Mention any manual fix or unverified part in plain language.
Use upgrade --latest with verified release metadata and SHA-256. For an explicit upgrade, preflight and apply in one turn if clean (no active write, pending WAL, local conflict or removal). A preview request stays read-only. Stop on ambiguity, preserve backups and book data. Use post_check from the installed launcher. If absent after apply or NOOP, run diagnose --json once at the target and verify its version. Report warnings or incomplete checks separately from the Core result. Always verify hydrate on Cloud. No developer suites or book inspection.
Hybrid uses the PC as authority, then waits for sync. In an established four-file Cloud workspace, replace only the launcher, workspace marker, Core cache and system manifest (last). Never reduce a full installation to four files. In a full Cloud installation, batch managed changes with the same ID, archive and rollback safeguards as normal saves. Keep old IDs until verified. Do not upload a sandbox workspace.
At final IDs verify every changed file's unique name, parent, size and raw non-Docs type. Compare all available SHA-256 or MD5 metadata to local bytes in batches. Read back individual missing checksums. If the host exposes none at all, avoid bulk downloads over 20 files. Always read back SHA-256 for all four critical files and every suspect file. Any mismatch stops completion. Hydrate the downloaded cache into an empty folder against the independent live manifest and require MATCH. Report reduced coverage when checksums are unavailable.
Compare saved_skill_sha256 to the previous template. If changed, update this account's saved Skill automatically when supported, preserving A/B and user choices. Verify by reading it back. Otherwise supply the exact replacement if needed. Leave an unchanged Skill alone.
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


W5 · Dùng `publish export-bundle` trên Cloud để chuẩn bị thư mục đăng Hako.
Chuyển cả thư mục về PC để kiểm tra. Xuất gói chưa đăng truyện.
