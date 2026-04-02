# Tài Liệu Hướng Dẫn Sử Dụng — Project Brain

> **Phiên bản:** 1.0
> **Ngày cập nhật:** 02/04/2026
> **Dành cho:** Project Manager, Team Lead, Thành viên nhóm dự án

---

## Mục Lục

1. [Giới Thiệu](#1-giới-thiệu)
2. [Đăng Nhập Hệ Thống](#2-đăng-nhập-hệ-thống)
3. [Quản Lý Dự Án](#3-quản-lý-dự-án)
4. [Kết Nối Nguồn Dữ Liệu](#4-kết-nối-nguồn-dữ-liệu)
5. [Đồng Bộ Dữ Liệu](#5-đồng-bộ-dữ-liệu)
6. [Báo Cáo Tổng Quan Dự Án](#6-báo-cáo-tổng-quan-dự-án)
7. [Hỏi Đáp AI (Chat)](#7-hỏi-đáp-ai-chat)
8. [Xem Dữ Liệu Thô](#8-xem-dữ-liệu-thô)
9. [Câu Hỏi Thường Gặp](#9-câu-hỏi-thường-gặp)
10. [Telegram Bot](#10-telegram-bot)

---

## 1. Giới Thiệu

### Project Brain là gì?

**Project Brain** là trợ lý AI cho dự án phần mềm. Hệ thống tự động thu thập dữ liệu từ các công cụ nhóm bạn đang dùng — Jira, Telegram, Google Docs, Slack — và cho phép bạn đặt câu hỏi bằng ngôn ngữ tự nhiên để nhận câu trả lời chính xác, có dẫn chứng.

### Bạn có thể làm gì với Project Brain?

| Nhu cầu | Ví dụ câu hỏi |
|---------|---------------|
| Kiểm tra tiến độ | *"Sprint hiện tại đang ở đâu? Còn bao nhiêu task chưa xong?"* |
| Tìm task quá hạn | *"Task nào đang overdue?"* |
| Tra cứu quyết định | *"Nhóm đã quyết định gì về kiến trúc database tuần trước?"* |
| Xem blockers | *"Anh Phong đang bị block ở đâu?"* |
| Tóm tắt hoạt động | *"Tuần này có gì mới không?"* |
| Tìm tài liệu | *"API spec cho module authentication ở đâu?"* |

### Ngôn ngữ hỗ trợ

Project Brain hiểu và trả lời cả **tiếng Việt** và **tiếng Anh**. Bạn hỏi bằng ngôn ngữ nào, hệ thống trả lời bằng ngôn ngữ đó.

---

## 2. Đăng Nhập Hệ Thống

### Truy cập

Mở trình duyệt và vào địa chỉ: **http://localhost:8000**

### Màn hình đăng nhập

![Login Screen](login-screen)

Bạn sẽ thấy màn hình đăng nhập với logo 🧠 và hai trường:

1. **Email address** — Nhập địa chỉ email
2. **Password** — Nhập mật khẩu (có thể click icon 👁 để hiện/ẩn mật khẩu)

**Thông tin đăng nhập:**
```
Email:    quynx@twendeesoft.com
Password: 123456
```

Nhấn nút **Sign in** hoặc phím **Enter** để đăng nhập.

> **Lưu ý:** Phiên đăng nhập được lưu trong trình duyệt. Khi refresh trang, bạn không cần đăng nhập lại (trừ khi đóng tab).

### Đăng Xuất

Nhấn icon mũi tên ← ở góc dưới bên trái thanh sidebar (hover sẽ đổi màu đỏ) để đăng xuất.

---

## 3. Quản Lý Dự Án

### 3.1 Tạo Dự Án Mới

1. Nhấn nút **+ New Project** ở góc dưới thanh sidebar bên trái
2. Nhập thông tin:
   - **Project Name** *(bắt buộc)*: Tên dự án, ví dụ: `Project Shiru`
   - **Description** *(tùy chọn)*: Mô tả ngắn về dự án
3. Nhấn **Create Project**

Sau khi tạo, dự án xuất hiện trong danh sách bên trái và tự động được chọn.

### 3.2 Chọn Dự Án

Click vào tên dự án trong thanh sidebar. Hệ thống sẽ:
- Hiển thị skeleton loading (animation shimmer) trong khi tải
- Tự động chuyển sang tab **Overview**
- Pre-load dữ liệu overview và lịch sử chat ở nền

### 3.3 Xóa Dự Án

1. Chọn dự án cần xóa
2. Nhấn icon thùng rác 🗑 ở góc trên bên phải
3. Xác nhận trong hộp thoại

> ⚠️ **Cảnh báo:** Xóa dự án sẽ xóa toàn bộ cấu hình nguồn dữ liệu, lịch sử chat và overviews của dự án đó. Dữ liệu trong ChromaDB cũng bị xóa.

---

## 4. Kết Nối Nguồn Dữ Liệu

Tab **Sources** hiển thị các nguồn dữ liệu đã kết nối. Nhấn **+ Add Source** để thêm mới.

### 4.1 Jira

Kết nối Jira để đồng bộ toàn bộ issues, sprints, comments, và trạng thái công việc.

**Thông tin cần cung cấp:**

| Trường | Ví dụ | Mô tả |
|--------|-------|-------|
| Jira Server URL | `https://twendeesoft.atlassian.net` | URL Jira Cloud hoặc Server |
| Email / Username | `quynx@twendeesoft.com` | Email đăng nhập Jira |
| API Token | `ATATT3xFfGF0...` | Token từ Atlassian Account |
| Project Keys | `SHIR` | Danh sách key dự án, phân cách bởi dấu phẩy |

**Cách lấy Jira API Token:**
1. Truy cập [https://id.atlassian.com/manage-profile/security/api-tokens](https://id.atlassian.com/manage-profile/security/api-tokens)
2. Nhấn **Create API Token**
3. Đặt tên (ví dụ: `project-brain`) → **Create**
4. Copy token (chỉ hiển thị 1 lần)

**Cài đặt nâng cao:**
- **Incremental sync**: Nếu bật, chỉ đồng bộ issues được cập nhật kể từ lần sync cuối. Nên bật để tiết kiệm thời gian.

---

### 4.2 Telegram

Kết nối Telegram để đưa lịch sử thảo luận của nhóm vào knowledge base.

**Thông tin cần cung cấp:**

| Trường | Ví dụ | Mô tả |
|--------|-------|-------|
| Bot Token | `123456:ABC-DEF...` | Token từ @BotFather |
| Monitored Chat IDs | `-1001234567890` | ID nhóm/kênh cần giám sát |

**Cách lấy Chat ID:**
1. Thêm bot `@userinfobot` vào nhóm Telegram của bạn
2. Gửi bất kỳ tin nhắn nào trong nhóm
3. `@userinfobot` sẽ reply với thông tin, bao gồm `chat_id`

> **Lưu ý:** Chat ID của nhóm thường bắt đầu bằng dấu `-` (âm), ví dụ: `-1001234567890`.

---

### 4.3 Google Docs

Kết nối để đồng bộ tài liệu kỹ thuật, spec, meeting notes từ Google Drive.

**Thông tin cần cung cấp:**

| Trường | Ví dụ | Mô tả |
|--------|-------|-------|
| Google Doc IDs | `1BxiMVs0XRA...` | ID tài liệu từ URL |
| OAuth2 Credentials | *(upload file JSON)* | File credentials từ Google Cloud Console |

**Cách lấy Google Doc ID:**

URL của một Google Doc trông như sau:
```
https://docs.google.com/document/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms/edit
```
Phần **`1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms`** chính là Doc ID.

**Xác thực Google lần đầu:**
Lần đầu sync Google Docs, server cần xác thực OAuth2:
1. Chạy lệnh trên server: `python3 -m scripts.ingest_google_docs`
2. Trình duyệt mở tự động → Đăng nhập Google → Cấp quyền
3. Token được lưu lại, các lần sau tự động refresh

---

### 4.4 Slack

Kết nối Slack để đồng bộ thảo luận từ các kênh quan trọng.

**Thông tin cần cung cấp:**

| Trường | Ví dụ | Mô tả |
|--------|-------|-------|
| Bot Token | `xoxb-...` | Token từ Slack App |
| Channel IDs | `C0123456789` | ID các kênh cần theo dõi |

**Cách lấy Slack Bot Token:**
1. Tạo Slack App tại [api.slack.com/apps](https://api.slack.com/apps)
2. Thêm OAuth Scopes: `channels:history`, `channels:read`
3. Install App vào workspace
4. Copy **Bot User OAuth Token** (bắt đầu bằng `xoxb-`)

---

### 4.5 Google Sheets

Kết nối để đồng bộ dữ liệu từ bảng tính Google Sheets (theo dõi KPIs, bug tracker, v.v.).

| Trường | Ví dụ | Mô tả |
|--------|-------|-------|
| Spreadsheet IDs | `1abc2def3ghi...` | ID spreadsheet từ URL |
| Sheet Names | `Sheet1,Tasks` | Tên các sheet cần đọc |

---

### 4.6 Google Drive Folder

Đồng bộ toàn bộ tài liệu trong một folder Google Drive.

| Trường | Ví dụ | Mô tả |
|--------|-------|-------|
| Folder ID | `1abc2def3ghi...` | ID folder từ URL Drive |

> Hệ thống sẽ đệ quy qua tất cả sub-folders và đọc Docs, Sheets trong đó.

---

## 5. Đồng Bộ Dữ Liệu

### 5.1 Sync Tất Cả Nguồn

Nhấn nút **Sync All** ở góc trên bên phải (icon ↺ xoay vòng):

- Hệ thống chạy song song tất cả connectors đã cấu hình
- Thanh progress hiển thị trong quá trình sync
- Kết quả hiện ra: số documents đã nhập (`ingested`) và số bị bỏ qua (`skipped`)

**Thời gian sync ước tính:**

| Nguồn | Lần đầu | Lần sau (incremental) |
|-------|---------|----------------------|
| Jira (100 issues) | ~20–30 giây | ~5–10 giây |
| Google Docs (10 tài liệu) | ~30–60 giây | ~10–20 giây |
| Telegram (1000 tin nhắn) | ~60–120 giây | ~10–30 giây |
| Slack (500 messages) | ~30–60 giây | ~10 giây |

### 5.2 Sync Từng Nguồn

Trong tab **Sources**, mỗi source card có nút **Sync** riêng. Click để chỉ sync nguồn đó.

### 5.3 Trạng Thái Sync

| Badge | Màu | Ý nghĩa |
|-------|-----|---------|
| **Connected** | Xanh lá 🟢 | Sync thành công lần cuối |
| **Error** | Đỏ 🔴 | Lỗi lần sync vừa rồi |
| **Never synced** | Xám ⚪ | Chưa từng sync |
| **Syncing...** | Vàng 🟡 | Đang chạy |

### 5.4 Tab Sync Data

Tab **Sync Data** cho phép xem:
- **Telegram Messages**: Danh sách tin nhắn đã được index, phân trang
- **Jira Issues**: Danh sách issues đã được index với status, assignee, priority
- Ô tìm kiếm để lọc nhanh

---

## 6. Báo Cáo Tổng Quan Dự Án

Tab **Overview** là tính năng nổi bật nhất — tạo báo cáo executive status report tự động bằng AI.

### 6.1 Tạo Overview

1. Chọn dự án → Click tab **Overview**
2. Nhấn nút **⚡ Generate Overview**
3. Đợi 15–30 giây (AI đang phân tích dữ liệu từ nhiều nguồn)
4. Báo cáo hiện ra với đầy đủ 7 mục

### 6.2 Nội Dung Báo Cáo

Mỗi overview bao gồm các mục:

#### 📊 Progress & Current Phase
- Dự án đang ở giai đoạn nào
- Tỷ lệ hoàn thành (% issues Done)
- Tổng quan: bao nhiêu Done / In Progress / To Do / Blocked

#### 🗂 Sprint Status
- Tất cả issues trong sprint hiện tại, nhóm theo trạng thái
- Mỗi issue: key (ví dụ SHIR-6), tóm tắt, người phụ trách

#### 📅 Milestones & Deadlines
- Các issue có due date, sắp xếp theo thời hạn
- Phân nhóm: **Overdue** (quá hạn) | **Due this week** | **Due this month** | **Future**
- ⚠️ Issues overdue = còn đang In Progress/To Do mà đã qua due date

#### 🚧 Blockers & Risks
- Issues đang bị block và lý do
- Rủi ro được nhắc đến trong Telegram/Docs
- Mức độ: 🔴 Cao / 🟡 Trung bình / 🟢 Thấp

#### 📝 Decision Logs & Changes
- Quyết định quan trọng được đưa ra gần đây
- Thay đổi scope, hướng kỹ thuật
- Trích dẫn từ Telegram hoặc Google Docs

#### 👥 Team Workload
- Mỗi thành viên đang làm gì
- Ai đang overload (nhiều task in progress)
- Ai có thể nhận thêm việc

#### ✅ Next Steps & Recommendations
- 3–5 hành động cần làm ngay
- Được sắp xếp theo mức độ ưu tiên

### 6.3 Xem Lịch Sử Overview

- Hệ thống lưu 10 overviews gần nhất
- Pill **⚡ Latest** + các pills "X days ago" / "X hours ago" xuất hiện bên trên
- Click vào pill để xem lại overview đã tạo trước đó

### 6.4 Báo Cáo Trông Như Thế Nào?

```
┌─────────────────────────────────────────────────────────┐
│ 📊  Project Shiru — Status Report                       │
│     Generated April 2, 2026, 10:30 AM                   │
│  [Sprint Status] [Milestones] [Blockers] [Decisions]    │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  📊 Progress & Current Phase                            │
│  ─────────────────────────────────────────────          │
│  Dự án đang ở giai đoạn Beta Testing.                  │
│  Hoàn thành: 45% (18/40 issues Done)                   │
│  • In Progress: 8 issues                               │
│  • To Do: 14 issues                                    │
│  • Blocked: 1 issue                                    │
│                                                         │
│  🚧 Blockers & Risks                                    │
│  ─────────────────────────────────────────────          │
│  🔴 [SHIR-6] User Analytics — In Progress, quá hạn     │
│     từ 19/03. Assignee: Trần Phong                      │
│     → Cần unblock ngay, ảnh hưởng đến demo Sprint 3.   │
│                                                         │
│  ...                                                    │
└─────────────────────────────────────────────────────────┘
```

---

## 7. Hỏi Đáp AI (Chat)

Tab **Chat** cho phép đặt câu hỏi tự do bằng ngôn ngữ tự nhiên.

### 7.1 Cách Đặt Câu Hỏi

1. Click vào tab **Chat**
2. Gõ câu hỏi vào ô nhập liệu ở cuối màn hình
3. Nhấn **Enter** hoặc click nút gửi ➤
4. Chờ khoảng 5–15 giây để AI xử lý

### 7.2 Ví Dụ Câu Hỏi

**Về tiến độ:**
```
Sprint này còn bao nhiêu task chưa xong?
Tiến độ tổng thể dự án đang như thế nào?
Task nào đang bị quá hạn?
```

**Về team:**
```
Anh Phong đang làm gì?
Ai đang phụ trách phần authentication?
Task của chị Hoan tuần này là gì?
```

**Về blockers:**
```
Có blockers nào cần giải quyết không?
SHIR-6 đang bị block vì lý do gì?
Những issue nào đang có status Blocked?
```

**Về quyết định:**
```
Nhóm đã quyết định dùng database gì?
Có thay đổi gì về scope tuần trước không?
Meeting ngày 28/3 quyết định gì?
```

**Về tài liệu:**
```
API spec cho tính năng Risk Alert ở đâu?
Thiết kế database được mô tả trong tài liệu nào?
```

**Về hoạt động gần đây:**
```
Tuần này có gì mới không?
Hôm qua nhóm thảo luận về vấn đề gì?
Issues nào được cập nhật trong 3 ngày gần nhất?
```

### 7.3 Hiểu Câu Trả Lời AI

- AI **chỉ trả lời dựa trên dữ liệu đã đồng bộ** — không bịa đặt
- Câu trả lời thường trích dẫn: **key Jira** (`SHIR-6`), tên người, ngày tháng
- Nếu không có dữ liệu, AI sẽ nói rõ: *"Tôi không tìm thấy thông tin liên quan"*
- Câu trả lời được format **Markdown**: in đậm, bullet points, bảng

### 7.4 Lịch Sử Hội Thoại

- Hệ thống nhớ context trong cùng một session
- Bạn có thể hỏi tiếp theo về nội dung câu trả lời trước:
  ```
  > "Task nào đang overdue?"
  AI: SHIR-6 User Analytics, SHIR-12 API Performance...

  > "SHIR-6 được giao cho ai và khi nào cần xong?"
  AI: SHIR-6 được giao cho Trần Phong, due date 19/03/2026...
  ```

### 7.5 Xóa Lịch Sử

Nhấn nút **+ New Chat** ở góc trên tab Chat để bắt đầu cuộc hội thoại mới (xóa context cũ).

---

## 8. Xem Dữ Liệu Thô

Tab **Stats** và **Sync Data** cho phép xem dữ liệu đã được index.

### 8.1 Tab Stats

Hiển thị tổng quan knowledge base:

| Metric | Ý nghĩa |
|--------|---------|
| Telegram Messages | Tổng số tin nhắn đã index |
| Jira Issues | Tổng số issues đã index |
| Google Docs Chunks | Tổng số đoạn văn bản từ Docs |

Nhấn **Refresh** để cập nhật số liệu mới nhất.

### 8.2 Tab Sync Data

**Telegram Messages:**
- Hiển thị 20 tin nhắn/trang
- Mỗi dòng: tên người gửi, nội dung (120 ký tự đầu), thời gian
- Ô tìm kiếm: lọc theo từ khóa
- Phân trang: **← Previous / Next →**

**Jira Issues:**
- Hiển thị 20 issues/trang
- Mỗi dòng: key, tiêu đề, status badge (màu), assignee, priority
- Ô tìm kiếm: lọc theo từ khóa trong key hoặc tiêu đề

---

## 9. Câu Hỏi Thường Gặp

### ❓ AI trả lời sai hoặc thiếu thông tin?

**Nguyên nhân có thể:**
1. Dữ liệu chưa được đồng bộ — Kiểm tra tab Sources xem nguồn có badge **Connected** không. Nếu chưa, nhấn **Sync All**.
2. Dữ liệu quá cũ — Sync lại để cập nhật.
3. Câu hỏi quá chung chung — Hỏi cụ thể hơn (thêm tên người, mã issue, khoảng thời gian).

**Thử lại với câu hỏi cụ thể hơn:**
```
❌ "Dự án thế nào?"
✅ "Sprint 3 có bao nhiêu issue Done, In Progress, và Blocked?"

❌ "Anh Phong có vấn đề gì không?"
✅ "Các issues đang In Progress được giao cho Trần Phong là gì?"
```

---

### ❓ Sync bị lỗi — báo "Error"?

1. Kiểm tra API token còn hiệu lực không (Jira token hết hạn sau 1 năm)
2. Kiểm tra URL server đúng chưa (ví dụ: `https://company.atlassian.net` không thiếu `https://`)
3. Kiểm tra Project Key đúng chưa (ví dụ: `SHIR` không phải `shir`)
4. Click **Edit** trên source card để kiểm tra lại thông tin

---

### ❓ Tạo Overview mất quá lâu?

Thời gian tạo overview phụ thuộc vào:
- Số lượng dữ liệu đã index
- Tốc độ phản hồi của AI provider
- Thường: **15–45 giây**

Nếu sau 2 phút vẫn chưa xong, kiểm tra kết nối internet và API key còn quota không.

---

### ❓ AI nói "không tìm thấy dữ liệu" nhưng dữ liệu rõ ràng có?

Kiểm tra:
1. Dữ liệu đã được sync vào **đúng dự án** đang xem chưa? (mỗi dự án có data riêng)
2. Sync có thành công không (badge màu xanh)?
3. Thử hỏi trực tiếp hơn: `"SHIR-6 là issue gì?"` thay vì tìm kiếm chung

---

### ❓ Làm thế nào để cập nhật dữ liệu mới nhất?

Nhấn **Sync All** hoặc sync từng source. Nên sync định kỳ mỗi buổi sáng hoặc trước khi tạo Overview.

---

### ❓ Có thể xem lại overview của tuần trước không?

Có. Trong tab Overview, nếu đã có nhiều overviews, sẽ hiện các pill lịch sử. Click vào "3 days ago", "1 week ago"... để xem lại.

---

### ❓ Chat có nhớ ngữ cảnh giữa các lần không?

- **Trong cùng session (tab không đóng):** Có, AI nhớ hội thoại trước trong cùng tab
- **Sau khi refresh trang:** Có, lịch sử được lưu trong database
- **Sau khi nhấn "New Chat":** Không, context bị xóa và bắt đầu mới

---

## 10. Telegram Bot

Nếu nhóm bạn dùng Telegram, Project Brain cũng có thể trả lời trực tiếp trong nhóm Telegram.

### 10.1 Cách Sử Dụng

**Trong nhóm Telegram:**
- **Mention bot:** `@TenBot [câu hỏi]`
  ```
  @ProjectBrainBot Sprint này còn bao nhiêu task chưa xong?
  ```
- **Reply vào tin nhắn của bot:** Gõ câu hỏi tiếp theo trong thread

**Trong DM với bot:**
- Gửi tin nhắn trực tiếp — bot luôn trả lời trong DM

### 10.2 Lệnh Hỗ Trợ

| Lệnh | Mô tả |
|------|-------|
| `/start` | Giới thiệu bot |
| `/help` | Danh sách lệnh và hướng dẫn |

### 10.3 Lưu Ý

- Bot **không trả lời** các tin nhắn thông thường trong nhóm (không bị mention)
- Bot chỉ theo dõi các nhóm đã được cấu hình trong **Monitored Chat IDs**
- Câu trả lời trong Telegram ngắn hơn Web UI (do giới hạn format)

---

## Hỗ Trợ

Nếu gặp vấn đề kỹ thuật, vui lòng liên hệ nhóm phát triển Twendee Software.

---

*Tài liệu này được soạn thảo bởi nhóm phát triển Twendee Software — Project Brain v1.0*
