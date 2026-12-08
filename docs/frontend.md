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

| Biến môi trường (đọc lúc chạy) | Mặc định | |
|---|---|---|
| `LCA_API_ORIGIN` | `http://127.0.0.1:8000` | Địa chỉ backend, không có `/` ở cuối. Trên Cloud Run: URL service API. Sai định dạng thì báo lỗi ngay |
| `LCA_TRUSTED_PROXY_HOPS` | `0` | Số proxy phía trước giao diện thêm IP vào `X-Forwarded-For`: 1 trên Cloud Run |
| `LCA_TRUSTED_PROXY_SECRET` | trống | Mã bí mật dùng chung với backend, để báo backend IP thật của người dùng ([auth.md](auth.md#theo-địa-chỉ-ip-việc-27-30112026)). Trên máy để trống |

Dùng `127.0.0.1` thay cho `localhost` khi giao diện gọi backend: trên Windows `localhost` thử IPv6
trước, chậm ~2 giây mỗi lần gọi.

## Cấu trúc

```text
frontend/
├── next.config.ts              # output "standalone" cho image Docker
├── Dockerfile · cloudbuild.yaml · .dockerignore · .gcloudignore   # image Cloud Run (docs/deploy.md)
├── src/
│   ├── proxy.ts                # chưa có cookie phiên → /login?next=…
│   ├── app/
│   │   ├── api/[...path]/      # chuyển tiếp /api/* tới backend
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
Trình duyệt ── POST /api/auth/login ──► Next.js (app/api/[...path]) ──► FastAPI /auth/login
           ◄── Set-Cookie: lca_session (HttpOnly, Secure, SameSite=Lax) ──────────────────┘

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

- **`/api/*` đi qua Route Handler `app/api/[...path]/route.ts`, không dùng `rewrites`** (đổi
  08/12/2026, khi đưa lên Cloud Run). `rewrites` của Next.js cắt request im lặng quá 30 giây (upload
  rồi chờ backend đọc file, lúc API vừa khởi động), đọc địa chỉ backend lúc build, và không báo được
  IP thật của người dùng cho backend. Route Handler chuyển thân request / phản hồi dạng luồng (upload
  20 MB, SSE của rà soát), giữ từng cookie, bỏ header tự điền của trình duyệt, chặn trước file lớn hơn
  20 MB (413 "File lớn hơn 20 MB"), backend không trả lời → 502 kèm câu tiếng Việt.
- **IP thật cho chặn đăng nhập sai:** giao diện gửi IP người dùng cho backend kèm mã bí mật dùng chung
  ([auth.md](auth.md)). Vì vậy form đăng nhập gửi từ trình duyệt qua `/api`, không qua Server Action
  (Server Action gọi backend bằng code riêng, không đi qua bước gắn IP này).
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
- **Màu:** giao diện sáng nền giấy hơi lạnh, chữ màu mực, màu chính xanh mực ký; giao diện tối nền
  xanh đen, màu chính xanh dương đậm (chữ trắng trên nút đủ tương phản), liên kết chữ dùng `--link`
  sáng hơn. Đỏ và xanh lá để dành cho track-changes (`--diff-delete`, `--diff-insert`, việc 3.4) và
  mức độ rủi ro, nên không dùng làm màu nhấn.
- **Sáng / tối** theo cài đặt của hệ điều hành; một vùng có thể ép giao diện tối bằng class `dark`.
  Bảng màu tối vì thế khai báo hai lần trong `globals.css`; test `src/app/theme.test.ts` canh hai khối
  luôn giống nhau.
- **Chữ:** Be Vietnam Pro cho giao diện (thiết kế cho tiếng Việt, dấu chồng rõ ở cỡ nhỏ), Noto Serif
  cho nguyên văn hợp đồng.
- **Trang đăng nhập** (thiết kế lại 08/12/2026 theo bản mẫu của nhóm): luôn tối; bên trái tiêu đề
  "Trợ lý rà soát hợp đồng" và hình minh họa trợ lý (`src/app/login/legal-assistant.webp`, nền trong
  suốt, 306 KB, Next.js tự thu nhỏ theo màn hình); bên phải thẻ đăng nhập có nút hiện / ẩn mật khẩu. Không
  có "Quên mật khẩu": tài khoản do quản trị cấp và đặt lại. Trên điện thoại: hình nhỏ ở trên, thẻ đăng
  nhập ở dưới.
- **Đánh thức API:** trang đăng nhập vừa mở là gọi `/api/health` một lần, không chờ kết quả. Trên
  Cloud Run, API tự tắt sau ~15 phút không dùng; lần đăng nhập đầu sau đó phải chờ máy khởi động (đo
  08/12/2026: 37 giây). Gọi sớm thì máy khởi động trong lúc người dùng gõ email, mật khẩu.
- Trang tiếng Việt viết hoa chữ đầu câu, không viết hoa mọi chữ đầu từ như tiếng Anh.

## Kiểm tra

```powershell
cd frontend
npm test            # 29 test: ?next= an toàn, bảng quyền, chuyển tiếp /api, bảng màu, câu báo lỗi, định dạng, cấu hình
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
- Test đầu-cuối tự động (Playwright): việc 3.7.

## Trên Cloud Run

Từ 08/12/2026 giao diện chạy ở <https://legal-agent-web-731357655986.asia-southeast1.run.app>
(service `legal-agent-web`, thay cho Vercel — quyết định 9 trong [sprint-plan.md](sprint-plan.md)).
Build, cấu hình, quyền, số đo: [deploy.md](deploy.md).
