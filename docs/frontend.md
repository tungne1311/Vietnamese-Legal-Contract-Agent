# Giao diện web

Việc 3.1 (Sprint 3, 08/12/2026): khung Next.js, trang đăng nhập, chặn trang theo vai trò. Mã nguồn ở
[`frontend/`](../frontend/). Kiểu dữ liệu API sinh từ OpenAPI: [api-client.md](api-client.md).

## Chạy trên máy

```powershell
# Cửa sổ 1: backend
docker compose up -d                 # PostgreSQL + Qdrant
cd backend
fastapi dev                          # API ở http://127.0.0.1:8000

# Cửa sổ 2: giao diện
cd frontend
npm install
npm run dev                          # http://localhost:3000
```

- Mở bằng **`http://localhost:3000`**. Cookie phiên có cờ `Secure`; trình duyệt chỉ nhận cookie
  `Secure` qua `http` khi tên máy là `localhost`. Mở bằng địa chỉ khác (vd IP trong mạng LAN) thì
  đặt `LCA_SESSION_COOKIE_SECURE=false` cho backend.
- Tài khoản mẫu: `legal-agent users seed-demo` (trong `backend/`), mật khẩu ghi trong
  `backend/secrets/demo-accounts.txt` (không vào git).
- Chỉ đăng nhập, xem trang thì không cần mô hình hay khóa Anthropic: backend nạp mô hình ở luồng nền.

| Biến môi trường | Mặc định | |
|---|---|---|
| `LCA_API_ORIGIN` | `http://127.0.0.1:8000` | Địa chỉ backend, không có `/` ở cuối. Trên Vercel: URL Cloud Run. Sai định dạng thì báo lỗi ngay khi chạy |

Dùng `127.0.0.1` thay cho `localhost` khi giao diện gọi backend: trên Windows `localhost` thử IPv6
trước, chậm ~2 giây mỗi lần gọi.

## Cấu trúc

```text
frontend/
├── next.config.ts              # rewrites /api/* → backend
├── src/
│   ├── proxy.ts                # chưa có cookie phiên → /login?next=…
│   ├── app/
│   │   ├── layout.tsx          # font, màu, tiêu đề
│   │   ├── login/              # trang đăng nhập + form
│   │   ├── (app)/              # các trang sau đăng nhập: thanh trên cùng, loading, error
│   │   │   ├── contracts/      # danh sách hợp đồng (việc 3.2)
│   │   │   └── users/          # danh sách tài khoản (chỉ trưởng phòng)
│   │   └── globals.css         # bảng màu sáng / tối, màu track-changes
│   ├── components/
│   │   ├── ui/                 # component shadcn/ui (sinh bằng CLI, sửa được)
│   │   └── …                   # thanh trên cùng, menu tài khoản, "không có quyền"
│   └── lib/
│       ├── api/                # kiểu sinh từ OpenAPI, client, nhãn tiếng Việt (việc 2.8)
│       ├── auth/               # đường dẫn, bảng quyền theo vai trò, câu báo lỗi đăng nhập
│       └── server/session.ts   # kiểm tra đăng nhập, vai trò ở server
└── AGENTS.md                   # do `next dev` sinh: chỉ AI agent tới tài liệu Next.js trong node_modules
```

## Đăng nhập và phân quyền

Phiên đăng nhập vẫn do backend quản lý ([auth.md](auth.md)). Giao diện không giữ khóa bí mật nào và
không tự giải mã phiên: mọi câu hỏi "ai đang đăng nhập, vai trò gì" đều hỏi backend.

```text
Trình duyệt ── POST /api/auth/login ──► Next.js (rewrites) ──► FastAPI /auth/login
           ◄── Set-Cookie: lca_session (HttpOnly, Secure, SameSite=Lax) ──────────┘

Trình duyệt ── GET /users ──► proxy.ts: có cookie? ── không ──► 307 /login?next=%2Fusers
                                   │ có
                                   ▼
                         Server Component: GET {LCA_API_ORIGIN}/auth/me (Bearer <token>)
                           401 → /login?next=…   sai vai trò → "Không có quyền"   đúng → nội dung
```

Kiểm tra ba lớp:

| Lớp | Ở đâu | Làm gì |
|---|---|---|
| Proxy | `src/proxy.ts` | Chỉ xem **có** cookie hay không, chuyển ngay về trang đăng nhập. Không gọi backend (proxy chạy cả khi Next.js tải trước trang) |
| Trang | `src/lib/server/session.ts` | `requireUser()` hỏi backend phiên còn hiệu lực không; `requireAccess("/users")` so vai trò với bảng `src/lib/auth/roles.ts`. Gọi nhiều lần trong một lần dựng trang chỉ hỏi backend một lần |
| Backend | `api/deps.py` | Quyền thật: mọi endpoint tự kiểm tra, trả 401 / 403. Giao diện chỉ ẩn mục và giải thích |

Thanh điều hướng và việc chặn trang dùng **cùng một bảng** (`NAV_ITEMS` trong `roles.ts`): thêm
trang chỉ dành cho trưởng phòng thì sửa một chỗ.

Vài lựa chọn và lý do:

- **Form đăng nhập gửi thẳng từ trình duyệt**, không qua Server Action. Qua Server Action thì backend
  thấy mọi lần đăng nhập đến từ IP của máy chủ Next.js: chặn theo IP (20 lần sai / 15 phút) sẽ khóa
  nhầm tất cả mọi người.
- **Proxy không chạy cho `/api/*`.** Request `/api/*` đi thẳng tới backend. Nếu proxy chạy cho chúng,
  Next.js đệm thân request trong bộ nhớ và cắt ở 10 MB, làm hỏng upload hợp đồng 20 MB (việc 3.2).
- **Chống chuyển hướng ra ngoài:** `?next=` chỉ nhận đường dẫn trong trang (`/users`), bỏ
  `//trang-khac.example`, `https://…`, đường dẫn có ký tự điều khiển (`safeNextPath`, có test).
- **"Không có quyền" là một trang bình thường** (mã 200), không dùng `forbidden()` của Next.js vì hàm
  này còn ở dạng thử nghiệm. Dữ liệu vẫn được backend chặn bằng 403.
- **Đăng xuất phải thu hồi được phiên ở server.** Lỗi mạng thì menu báo lỗi và giữ nguyên trang,
  không giả vờ đã đăng xuất.
- Phiên hết hạn giữa chừng: trang đưa về đăng nhập kèm `?next=` trang đang mở; proxy gắn đường dẫn
  hiện tại vào header `x-lca-path` (luôn ghi đè, trình duyệt không tự đặt được).

## Giao diện

- **Bộ component:** shadcn/ui, kiểu `base-nova`, dựng trên Base UI; component nằm trong
  `src/components/ui/` dưới dạng mã nguồn (thêm bằng `npx shadcn@4.24.1 add <tên>`). Biểu tượng:
  `lucide-react`.
- **Màu:** nền giấy hơi lạnh, chữ màu mực, màu chính xanh mực ký. Đỏ và xanh lá để dành cho
  track-changes (`--diff-delete`, `--diff-insert`, dùng ở việc 3.4) và mức độ rủi ro, nên không dùng
  làm màu nhấn. Sáng / tối theo cài đặt của hệ điều hành.
- **Chữ:** Be Vietnam Pro cho giao diện (thiết kế cho tiếng Việt, dấu chồng rõ ở cỡ nhỏ), Noto Serif
  cho nguyên văn hợp đồng.
- **Trang đăng nhập** cho người mới thấy công cụ làm gì bằng một đề xuất thật: câu phạt vi phạm 12%
  sửa thành 8% theo Điều 301 Luật Thương mại 2005. Trên điện thoại chỉ còn form.
- Trang tiếng Việt viết hoa chữ đầu câu, không viết hoa mọi chữ đầu từ như tiếng Anh.

## Kiểm tra

```powershell
cd frontend
npm test            # 20 test: ?next= an toàn, bảng quyền, câu báo lỗi, định dạng ngày giờ, cấu hình
npm run typecheck   # kiểu (gồm kiểu sinh từ OpenAPI)
npm run lint        # ESLint của Next.js
npm run build       # build production
```

Đã thử ngày 08/12/2026 trên máy, backend và PostgreSQL thật, bằng `curl` và Chrome không giao diện:

| Trường hợp | Kết quả |
|---|---|
| Mở `/users` khi chưa đăng nhập | Chuyển tới `/login?next=%2Fusers`; đăng nhập xong quay lại `/users` |
| Sai mật khẩu | Báo lỗi kèm cách xử lý, giữ email đã nhập, con trỏ về ô mật khẩu |
| Chuyên viên | Không thấy mục "Tài khoản"; mở `/users` thấy "Không có quyền"; gọi thẳng `/api/users` → 403 |
| Trưởng phòng | Thấy bảng tài khoản, giờ đăng nhập theo giờ Việt Nam |
| Đăng xuất | Phiên bị thu hồi: cookie cũ mở `/contracts` → về trang đăng nhập |
| Cookie giả | Về trang đăng nhập |
| `/login?next=//trang-khac.example` khi đã đăng nhập | Chuyển tới `/contracts`, không ra ngoài |
| Màn hình 390 px, giao diện tối | Không tràn ngang; điều hướng xuống hàng riêng |

Các màn hình đã rà theo [Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines)
(skill `web-design-guidelines`) và sửa: đưa con trỏ về ô lỗi, câu báo lỗi có cách xử lý,
`theme-color`, `touch-action`, trạng thái hover. Chưa có test đầu-cuối tự động: việc 3.7.

## Chưa làm

- Danh sách hợp đồng, upload: việc 3.2. Màn rà soát, track-changes: 3.3–3.6.
- Đưa lên Vercel: đặt `LCA_API_ORIGIN` = URL Cloud Run và đổi backend sang
  `LCA_TRUSTED_PROXY_HOPS=2` ([auth.md](auth.md)). Cần kiểm trên Vercel: upload 20 MB và luồng SSE
  dài 2–3 phút khi đi qua rewrites.
