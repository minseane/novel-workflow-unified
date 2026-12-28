# Dùng NWU với Gemini Tasks

**Mẫu A** dành cho người dùng Antigravity trên máy tính kết hợp Gemini Tasks, đồng bộ dự án qua Google Drive. **Mẫu B** dành cho người chỉ dùng điện thoại, làm việc trực tiếp với Gemini Tasks và Google Drive.

---

## A. Antigravity trên máy tính + Gemini Tasks, đồng bộ qua Google Drive

1. Tải và cài [Google Drive cho máy tính (Google Drive for desktop)](https://www.google.com/drive/download/). Đăng nhập đúng tài khoản Google bạn sẽ dùng trong Gemini Tasks.
2. Vào **Home**, bấm **Add more folders to sync** rồi chọn thư mục dự án NWU đã giải nén. Chờ Drive đồng bộ xong.
3. Mở Gemini Tasks bằng tài khoản đó và gửi câu sau. Dùng tên thư mục thực tế nếu khác **NWU**.

> Đọc docs/GEMINI_TASK_USER_SKILL.md trong thư mục NWU trên Drive. Tạo hoặc cập nhật Saved Skill NWU cho tài khoản này bằng phần chung và mẫu A. Giữ nguyên mọi tệp trên Drive.

---

## B. Chỉ dùng điện thoại (Mobile-Only) · Cài trực tiếp trên Google Drive

Mở Gemini Tasks và gửi một tin nhắn. Gemini sẽ chuẩn bị thư mục và Saved Skill cho bạn.

> Cài bản phát hành NWU mới nhất trên Drive từ https://github.com/minseane/novel-workflow-unified theo docs/GEMINI_TASK_USER_SKILL.md trong gói nguồn. Dùng lại thư mục NWU hoặc tạo nếu thiếu. Tạo hoặc cập nhật Saved Skill NWU gồm phần chung và mẫu B rồi chỉ mình cách bắt đầu.

---

## Dùng nhiều tài khoản Google cho cùng một thư mục truyện

1. Từ tài khoản Google sở hữu thư mục NWU, chia sẻ cả thư mục cho tài khoản Google khác bạn muốn dùng với Gemini Tasks và cấp quyền **Chỉnh sửa**.
2. Đăng nhập Gemini Tasks bằng tài khoản được chia sẻ. Nhờ Gemini tạo Saved Skill NWU theo mẫu A hoặc B mà tài khoản chủ thư mục đang dùng và chỉ rõ thư mục được chia sẻ.
3. Tài khoản được chia sẻ dùng NEW và W1–W6 như bình thường trong thư mục chung. Có thể chạy nhiều truyện song song. **Tuyệt đối không chạy song song cùng một truyện.**

---

## Cách dùng hằng ngày, cập nhật Skill và lưu lên Drive

- **Mỗi phiên chat mới (cả A và B):** Nêu tên Skill **NWU**, bước hoặc việc cần làm, tên truyện và khoảng chương. Ví dụ:
  > NWU, chạy W1 cho truyện [tên truyện], chương 11–20.
- **Tệp nguồn lớn trên điện thoại:** Không bắt buộc phải chia nhỏ sẵn nguồn thành từng khúc cố định chỉ vì dùng Drive. Nếu điện thoại không mở nổi tệp quá lớn, hãy chuẩn bị sẵn đúng phần cần dịch trước khi rời máy tính, kiểm thứ tự và đọc lại trước khi dùng.
- **Khi đổi thiết bị.** Ví dụ, sau khi dịch trên điện thoại, hãy chờ Drive đồng bộ xong rồi mới mở lô tiếp theo trên máy tính.
- Khi đã xác nhận lưu hoặc nâng cấp xong, bạn có thể dọn các tệp tạm trong `_drive_superseded/` và `_drive_superseded/previews/` trên Drive (nên giữ lại thư mục `previews/` sẵn có) mà không ảnh hưởng đến truyện hay Core.
- **Lưu lên Drive:** Mặc định AI gom lưu một lần vào cuối phiên, hoặc lưu sớm khi bạn yêu cầu hay cần bảo toàn công việc đã làm. Nếu quyền ghi Drive cho phạm vi đó đã rõ, AI không hỏi lại chỉ vì tới cuối phiên. Chốt nội dung bản dịch, cho phép ghi Drive và quyền đăng web là ba phạm vi riêng — duyệt bản dịch chưa tự cấp quyền ghi đè hay đăng web. Nếu chưa lưu lên Drive, hãy tải bản cục bộ trước khi đóng phiên vì vùng tạm có thể mất.
- Khi mẫu đổi, AI cập nhật Saved Skill nếu có công cụ hoặc gửi bạn mẫu thay thế.

---

## Antigravity Remote Control (tùy chọn điều khiển máy tính từ điện thoại)

Bật **Remote Control** trong **Cài đặt** của Antigravity trên máy tính. Trên điện thoại, mở [Antigravity](https://antigravity.google.com), đăng nhập cùng tài khoản và chọn **Remote**. Giữ máy tính bật và có mạng; trên Windows, mở **Cài đặt**, **Hệ thống**, **Nguồn và pin** rồi đặt **Sleep** thành **Never (Không bao giờ)** cho chế độ nguồn đang dùng ([Cài đặt chế độ ngủ trên Windows](https://support.microsoft.com/en-us/windows/experience/power-battery/power-settings-in-windows-11)).

---

<details>
<summary>Mẫu tạo Saved Skill đầy đủ (Phần chung + Mẫu A Hybrid + Mẫu B Mobile-Only)</summary>

## NWU · Shared Section (Include in Both Variants)

```markdown
Use NWU for my translation project. After compaction or interruption, recover the runtime, inspect existing transcripts, then verify current files on disk. Reopen AGENTS.md, safety, USER_PREFERENCES.json if present, the active stage and workflow/COMMUNICATION_PROTOCOL.md. Resume only missing work. Include this shared section and my selected variant in the saved Skill. Follow the current instructions inside the verified workspace. Never write to Drive just to test access, create warm-up files, or start a session log.

If the requested project differs from the actual Drive workspace, open your first reply with a short explanation and confirm the intended project before writing. For setup and upgrades, find this account's NWU Skill. Never overwrite the UNTW Skill.

Only on a setup request, before normal session checks. A Skill-only request never writes Drive. Search My Drive and Shared for the intended project, deduplicate by ID and verify the parent. If multiple distinct folders match, ask for the ID. Reuse one. Create a folder only for an explicit B install if none exists. Choose by contents even on shared accounts. AGENTS.md plus workflow/ means A. Explain and link A even on a B request, leaving the full tree intact. A setup never writes Drive. The four Core files below identify B. Stop on mixed or unclear layouts. On a complete installation bind its verified version without upgrading. For B read the matching Skill template in the verified package.
For new or interrupted B setup (including an empty or ZIP-only folder), pin the official NWU release and verify both ZIPs as below. Verify any existing distribution ZIP by ID in the sandbox. Work without unpacking directly into Drive. Create missing folders including novels/, user_config/ and _drive_superseded/previews/ directly, without empty placeholders. Install only nwu.py, WORKSPACE.json, _gemini_tasks/CORE_HYDRATION.zip and finally shared/system_patches/SYSTEM_VERSIONS.json. For all four paths preflight duplicates before any write. Before each creation check the exact name under parentId, including folders. Stop on duplicates. Read a single existing file by ID and compare SHA-256. Skip matches. For known installation files in an interrupted B setup, archive mismatches by ID as below before replacing. Preserve local changes and unknown files. Reconcile lost replies before retrying. Require final four-file readback and hydration as below.
Create the NWU Skill if missing or update it in place, saving this shared block plus exactly one variant and preserving personal settings and W5 notes. Use system:skill-updater if required. Verify by reading back. If unavailable supply the exact missing text and report partial setup. Retry only the unfinished step, even after Core NOOP. Show how to start with NEW or resume an existing book.

1. Workspace identification & capabilities:
Locate the folder I named, including shared folders. Confirm its Drive ID, parent path, WORKSPACE.json, and nwu.py. Ask only if the destination remains ambiguous. Verify actual account permissions and host capabilities through real execution; a folder name, Editor role, or readOnly hint alone does not establish authorization. Keep private novel files, credentials, and browser profiles out of unapproved services.

2. Clean sandbox, complete core fetch & selective reading:
Work in a fresh sandbox outside automatic sync. Physically fetch the entire core NWU runtime and all compact configuration, knowledge, and decisions for the active project — do not guess a subset by stage name. Fetch WORKSPACE.json from the active workspace and any required docs outside the package; never substitute novels/_template/ for a real novel. Load only task-relevant files into prompt context (never load test suites into prompt). Fetch heavy source/translation/history files only for the active chapter range, overlap tail, and specific issue. Missing files never authorize initializing a new project.

3. Verified hydration package (_gemini_tasks/CORE_HYDRATION.zip):
When _gemini_tasks/CORE_HYDRATION.zip matches the active version, use a verified launcher with `python -B nwu.py hydrate --zip CORE_HYDRATION.zip --target-dir EMPTY --live-system-versions SYSTEM_VERSIONS.json` into an empty directory, verified against an independent trusted distribution manifest (`shared/system_patches/SYSTEM_VERSIONS.json` or the trusted release source). Accept only exact tracked files and matching hashes; reject unsafe paths, extra/missing files, or mixed versions. If a cache differs from another candidate version, do not assume the live cache is broken or that a candidate already has one. On a blank host, use supported host verification or fetch verified files directly into a clean directory — never run an isolated downloaded helper to self-verify. If verification is unavailable, state the limit and continue safe read-only work only. Run `python -B nwu.py diagnose --json` when needed without browsing unrelated novels or history.

4. Workflow execution & usable transfers:
Open AGENTS.md, safety, the relevant stage and assigned role. Consult craft or presets as needed. Load artwork skills only for images. Verify the book, edition and batch against the active Drive files. After hydrate, restore the real WORKSPACE.json and project files, then diagnose. After compaction reuse a matching sandbox, rehydrating only if missing or stale. Reopen current state, drafts and relevant canon, Master and directed CAST decisions from disk. Check sessions, transcripts and outputs before resuming only unfinished work. Never repeat a pending write blindly.
If a large Drive input fails, use a verified range already available. Otherwise confirm the folder, ID, version and access, then share its viewUrl if available and ask for the missing part as an attachment. Verify order and coverage. Do not force fixed splits for Cloud.
Give each worker its role (`workflow/subagents/independent-qa-reviewer.md`, W2/W4/W6 mid-tier High, 1–3 concurrent equal peers, no total peer cap, no Lead), scope and absolute paths. Zero-Shell: Main runs helpers first. Enable writes to one unique staging file per `w1-source-auditor`, 2A or Semantic worker. Return the path and a summary per card (≤5 lines for 2A and Semantic). If writes are unavailable, return full findings and gaps. The NEW blind reader, Native and W4/W6 QA read only and reply directly. None run shell or edit originals. Follow NEW.md after parser checks. For book-specific choices with both tiers and enough calls, use a mid-tier High blind read. Main verifies and fixes before fresh flagship QA. With one tier or call combine both tasks in one independent review. Review hard-to-reverse imports before writing. For W6 changes to Profile, Canon or Domain send all three current files plus the diff to the same reviewer. W4 QA: pre-Gate 1 blind Full + ≤1 fresh Delta (no 3rd pre-Gate); post-Gate 0 for verified unambiguous edits, ≤1 fresh Delta for meaning/role/milestone/multi-scene/new text/unread/user-requested; never call Delta to confirm Delta. Bundle post-QA changes into one `build-review-pkg --delta-from <sha>` (latest full-scope SHA, never partial/debug; omit `--chapters`) for one fresh blind peer/group with zero prior verdicts/rationale. Term lookups use `python3 -B <workspace>/nwu.py batch glossary-query --workspace <workspace> --novel <id> --query <name> --json` (Main runs it if locks are blocked). For separate write areas, assign a private temp counterpart, write only there, return absolute path/coverage/gaps; Main copies the regular file to the batch destination without following links or overwriting.
Direct: self-check text and send chunk notes to Main. Only Main writes `staging/W3_HANDOFF.md` and keeps notes across breaks. Translate the batch in parallel. Target 18–24k source chars/W3 cluster and 240–280 KB (~7–8 `read_parts`)/W4 Semantic or Native slice (no forced double pass). Main copies to the current `w3-next` output and runs `w3-record` once with `--newterms <tsv>` if supplied. Reject superseded work; keep small findings brief; send smaller slices on cross-read failure and check truncation.
~10 new worker starts observed per user turn (not guaranteed). Follow AGENTS loads (`run_workflow` only if supported). Never give a W3 worker a second heavy cluster; reuse only for light continuity. Reserve independent review/deltas. If full, save progress, ask for “tiếp”, resume only missing work. Without independent review keep the draft and report the gap.
- After compaction, before each Gate/handoff, skim workflow/COMMUNICATION_PROTOCOL.md. Group updates by decision in plain language; share hashes/bytes/flags only when asked or debugging.
- Summarize decisions/uncertainty in chat in the user’s address style (scope, results, choices, recommendation). Skip Canvas for W2 tables, W4 diffs, long reports and reading copies. On large download failure share `viewUrl` and name the missing part.
Save automatic previews as Google Docs in `_drive_superseded/previews/` (fallback `_drive_superseded/` if subfolder creation is blocked) and send each verified `viewUrl`; never expand sharing; use `text/markdown` for reports/tables. Run ≤4 concurrent transfers. Markdown target: ≤5,000 rendered paragraphs, ≤320,000 chars and ≤420,000 UTF-8 bytes (prefer whole chapters/groups of 5–10; split oversized chapters naturally; regenerate changed parts rather than patching with docs_agent or substituting EPUB).
Auto-preview W2 table and W4 diff report at Gates (1 doc each if it fits; reuse only for identical content/destination). After W3 link `RAW0` (reading preview on request); after W4 acceptance link Reader (offer set now or at W5). At W5 reading start create the set once if stale; refresh only changed groups at W5 end; skip reading sets for export-only or immediate posting. Read-only/no-upload overrides: share existing link or show in chat without writing. Preview permission never authorizes main files, `exports/`, Core or publishing.
When a verified Google Docs preview already covers the review/reading delivery cleanly, do not force a duplicate TXT copy unless TXT is requested, Docs preview is blocked, or final file delivery requires it. Before `accept-w4` verify `staging/W4.txt` bytes against `candidate_sha` (stop on mismatch; never substitute `Reader_CURRENT.txt` or `RAW0.txt`). Label drafts and attach in chat first (or `_drive_superseded/previews/` if allowed). Reuse Drive TXT links only for verified final deliveries (`RAW0.txt`, `Reader_CURRENT.txt`, `exports/`).
For reading previews and requested Google Docs reading exports use UTF-8 HTML. Only an explicit Google Docs reading export request authorizes that copy in exports/. Respect read-only or no-upload instructions. Use the selected Reader, range, edits, extra chapters, notes and true chapter boundaries for exports. Escape once. Use p{margin:0 0 10pt 0}. Use one <h1> for title and range only, <h2> per chapter and <p> per paragraph including scene breaks. Keep chapters together where possible, split at natural breaks if needed.
Use drive:create_file with base64_content: "file:///absolute/path/reader.html" and mime_type: "text/html". For this Gemini Tasks tool require the returned mimeType == "application/vnd.google-apps.document" (never send that as the input type), ID, parent and link. If a reply is lost, check the destination by ID, name and content before retrying. Read text/plain once by ID before sending the verified link. Check the added H1 separately, then compare ordered lists of nonempty paragraphs including every heading, scene break and last paragraph to the selected source. Normalize only initial BOM and line endings. Never flatten paragraphs. Report the first mismatch. HTML can collapse repeated ASCII spaces. Plain text cannot verify heading levels. Avoid full HTML readback on large copies.
Always use application/octet-stream for actual workspace files, including novels/ and Core. If transfer fails, preserve the local result and report what is missing. Confirm scope before finalizing. Respect protected edits, holds and settled choices.

5. Drive saving & safe file updates:
For read-only work, do not ask to upload. For authorized workspace saves, default to batching Drive saves once at session end, or save earlier when I request it or when needed to protect substantial work. Do not re-ask Drive write permission that is already explicitly clear just because the session is ending, while always honoring mandatory host confirmation prompts. Keep content approval, Drive write permission, and remote publishing strictly separate. Keep unapproved or unfinished work in the proper draft location; never move canonical files before W4 confirmation.
Immediately before writing, recheck target folder, file name, active Drive ID, core version, and baseline content (use `integrity core-hydration-zip --action check-live-manifest --live-system-versions <current-manifest>` when relying on cached code). Transfer only new or changed files. Compare against opening SHA-256 (mtime is only a hint). Stop on remote drift. For drive:create_file pass a sandbox URI directly as base64_content: "file:///absolute/path/to/file", mime_type: "application/octet-stream" for actual files. Despite the field name, never encode or inline Base64.
Exclude Docs links and .gdoc shortcuts from archives. For a multi-part file export verify unique names, complete ordered ranges and each member’s bytes against the local export. Save only one ZIP to Drive, no loose parts. Apply full readback below to that ZIP and every changed primary file. If interrupted, report what was written, verified or still pending. Mention MIME normalization only for anomalies, errors or a requested technical check. Do not guess the cause.
Process authorized changes one file at a time. Before moving anything, ensure the new local file is ready, the destination is usable and replacements can be archived and the target matches the opening ID and SHA-256. Stop on duplicates, drift or uncertainty.
1. For a replacement, prefer one drive:update_file on the old ID to move it to _drive_superseded/ and append a unique timestamp before the extension (e.g. MASTER_GLOSSARY__20261221_194412_381.json, add a suffix on collision). Only if the host cannot combine both fields, rename the old ID with that timestamp first, then move the same ID to _drive_superseded/. Confirm the same ID, new parent and new name before step 2. If blocked, failed or uncertain at any point, stop before uploading. Skip this step for a new file.
2. Only if the final name is free, use drive:create_file once in the original folder under the final name. Read back from Drive by ID and verify the sole matching name, parent, raw non-Docs file, byte count and SHA-256 before continuing.
On failure stop the batch. If a response was lost, reconcile IDs, names and hashes before any retry. Never create blindly. Keep the old copy wherever it is and preserve all local results. Warn on the FIRST line if a main file is missing, wrong or unverified. Identify the archived copy and distinguish verified from unsaved or uncertain files. Return one emergency ZIP in chat with the entire intended batch at its relative paths.
Keep previews separate. For W5 preserve the export paths in `CLI_INTERFACE.md` (including `w5-export` Hako TXT 20-chapter split for manual web posting). Never upload credentials or ImgBB API keys to Drive.

6. Authorized upgrade:
Check writers and unfinished writes across projects, including WAL. Cleanly paused batches are allowed. Use integrity upgrade-zip / upgrade-recover for verified pinned ZIPs. Preserve novels and customizations. On PC only, check automatic refresh before using integrity core-hydration-zip to restore a stale cache.
- For a multi-file Drive swap (including mobile-only), keep destination, archive name, old/new file IDs and last verified step in sandbox-only swap_note.txt.
- Immediately after each replacement record new_id and status in swap_note.txt. Mark verified only after readback checks pass. Record failures or uncertainty before stopping. Never leave a completed swap pending.
- After compaction check the IDs, permissions and baseline again. If the note is lost, reconcile with Drive before retrying. Never upload this note.
For new B installs or authorized upgrades pin one release from https://github.com/minseane/novel-workflow-unified/releases/latest. Verify both the -source.zip asset and CORE_HYDRATION.zip against its SHA256SUMS.txt (prefer curl -fsSL --retry 3). Check the source manifest independently of the cache. Stop on mixed releases. For upgrades follow the verified UPGRADE.md. On Cloud use the official cache directly, never rebuild it. Apply only a clean upgrade with no active writers, pending WAL, local conflicts or unauthorized removals. A check-only request never writes. Compare uncertain Drive baselines by hash before replacement. Preserve the merged WORKSPACE.json. Hydrate in a new empty folder, never delete old work. Report Drive verification and PC sync separately.
Follow UPGRADE.md for the installed version. From 1.6.13 verify and preview the pinned source ZIP with upgrade --zip ZIP --check-only --json. Compare removed_files against both manifests and prior bytes. Ask once only if permission to retire unchanged superseded files is missing. With permission apply the same ZIP using --allow-retire. From v2, authorized upgrade --latest handles verified unchanged retirements internally. Never pass --allow-retire with --latest. No writes for preview. Check post_check or run diagnose --json once with the new launcher and verify version. Separate warnings from Core status.
On B hydrate the installed version in an isolated sandbox and use the verified pinned path there to merge the marker and retire old package members. Compare with a fresh hydrate of the official cache against its separate source manifest. Do not remove individual guides from Drive, pass retirement options to Drive or upload the sandbox. Under normal archive and ID safeguards replace only the launcher, merged marker, official cache and finally the manifest. Read all four back by ID, verify SHA-256 and require a clean hydrate MATCH. Preserve old IDs until verified. A full A workspace stays full, with PC authoritative on Hybrid.
At final IDs verify every changed file's unique name, parent, size and raw non-Docs type. Compare all available SHA-256 or MD5 metadata to local bytes in batches. Where some checksums exist, read back individual missing checksums. If the host exposes none at all, avoid bulk downloads over 20 files. Always read back SHA-256 for all four critical files and every suspect file. Any mismatch stops completion. Hydrate the downloaded cache into an empty folder against the independent live manifest and require MATCH. Report reduced coverage when checksums are unavailable.
Compare saved_skill_sha256 to the previous template. If changed, update this account's saved Skill automatically when supported, preserving A/B and user choices. Verify by reading it back. Otherwise supply the exact replacement if needed. Leave an unchanged Skill alone.
After Core, cache and Skill checks for this environment, use `legacy_novels` from post-check or diagnose. On B inspect the actual authorized Drive novel folders by ID and parent for profile display names and raw Master versions. An empty hydration folder says nothing about books. Missing CAST alone never identifies v1. Ask once only after a real upgrade and only for v1 books. A choice to defer or no reply ends the update with all novels intact. Follow the communication guide on later W1–W4 resumption. Small W5 edits and re-exports use v1 snapshots directly.
For each selected book follow UPGRADE.md including `batch migrate-novel --dry-run` (or `--clean-config` for retired lane keys only), checked backup, `--apply` and independent review when interpretive knowledge structure changes. Core alone and mechanical `--clean-config` require technical checks only. Keep `CAST_RELATIONS.json` with its v2 novel, never as a fifth Core object. Stop book writes on missing v2 CAST. Confirm final upload separately from content approval. Verify actual parent, ID and bytes before retry or completion.
```

### Variant A · PC Hybrid

```markdown
When an upgrade changes more than about 15–20 files, prefer upgrading on the available PC and wait for Drive sync.
My NWU folder is synced with my computer via Google Drive, even when I chat from a phone. Use the shared instructions above. Confirm the same Drive folder ID and active Core version before resuming. Keep temporary sandbox work outside synced folders and wait for Drive convergence before switching devices. Do not re-upload historical archives safely kept on PC. For manual Hako posting on mobile, export 20-chapter Hako TXT splits (`w5-export`); for direct publishing on PC, use Fast Hako (`publish map`, `publish push`, `publish edit`, `publish admin`) with the Hako story page link (or `/action/series/{id}/manage`) and local Playwright auth.
```

### Variant B · Mobile-Only

```markdown
Use the shared B setup. Use available host tools without assuming desktop software, Playwright, or local connectors; never delete the only copy of a novel or backup on mobile. For Hako on request, prepare clean readable exports for manual posting. Never transfer cookies, mark a local export as posted, or retry an uncertain remote submission.
```

</details>


W5 · Khi cần tự đăng web trên điện thoại hoặc lưu bản đăng tay, nhắn “Xuất chương 150–169 thành TXT cho Hako (chia 20 chương mỗi tệp).” Trên máy tính, chỉ cần gửi link trang truyện trên Hako (hoặc link quản trị `/action/series/{id}/manage`) kèm dải chương để trợ lý chạy Fast Hako (`publish map`, `publish push`, `publish edit`, `publish admin`).
