# Đăng nhập và phân quyền

Việc 2.2 (Sprint 2, 24/11/2026). Mã nguồn:
[auth.py](../backend/src/legal_agent/auth.py) (xử lý, không phụ thuộc FastAPI),
[api/deps.py](../backend/src/legal_agent/api/deps.py) (kiểm tra đăng nhập, vai trò),
[api/auth.py](../backend/src/legal_agent/api/auth.py) (endpoint),
[cli_users.py](../backend/src/legal_agent/cli_users.py) (lệnh tạo tài khoản).

## Hai vai trò

| Vai trò | Mã | Làm được |
|---|---|---|
| Chuyên viên pháp chế | `chuyen_vien` | Tải hợp đồng, chạy rà soát, Chấp nhận / Từ chối / Sửa trên hợp đồng **của mình**, trình duyệt (Sprint 4). Không thấy hợp đồng của người khác |
| Trưởng phòng | `truong_phong` | Xem mọi hợp đồng, kết quả rà soát và quyết định của chuyên viên kèm lý do; xem danh sách tài khoản (`GET /users`); duyệt / trả lại cả hợp đồng (Sprint 4). **Không** quyết định thay từng đề xuất trên hợp đồng của chuyên viên ([decisions.md](decisions.md)) |

Không có trang đăng ký: tài khoản do quản trị tạo bằng CLI.

## Endpoint

| Endpoint | Cần đăng nhập | Dùng cho |
|---|---|---|
| `POST /auth/login` (JSON email + mật khẩu) | Không | Trình duyệt: đặt cookie phiên đăng nhập |
| `POST /auth/token` (form `username` = email, `password`) | Không | Swagger (nút **Authorize**), script: trả token để gửi trong header `Authorization: Bearer …` |
| `POST /auth/logout` | Không bắt buộc | Thu hồi phiên ở server, xóa cookie. Phiên đã hết hạn gọi vẫn không lỗi |
| `GET /auth/me` | Có | Người đang đăng nhập |
| `GET /users` | Có, chỉ trưởng phòng | Danh sách tài khoản (không có mã băm mật khẩu) |
| `GET /health` | Không | Kiểm tra máy chủ còn sống |
| `GET /health/embedding` | Có | Nhúng thử một câu (tốn CPU nên không để công khai) |

Mã lỗi: chưa đăng nhập / phiên hết hạn → **401**; sai vai trò → **403**; tài khoản đang khóa tạm →
**429** kèm header `Retry-After` (số giây phải chờ).

## Mật khẩu

- Băm bằng **argon2id** (thư viện `argon2-cffi`, tham số mặc định theo RFC 9106: 64 MiB bộ nhớ,
  3 vòng). Mỗi lần băm có muối ngẫu nhiên, nên cùng một mật khẩu cho ra mã băm khác nhau. Khi đăng
  nhập đúng mà tham số đã được nâng thì băm lại.
- Dài ít nhất 12, tối đa 128 ký tự; không bắt buộc ký tự đặc biệt (theo NIST SP 800-63B: độ dài quan
  trọng hơn). Giới hạn 128 để không ai gửi mật khẩu hàng MB bắt server băm.
- Email không có tài khoản vẫn băm thử một lần, và trả về **cùng một câu** "Email hoặc mật khẩu
  không đúng" như khi sai mật khẩu → không dò được email nào có tài khoản qua câu trả lời hay thời
  gian trả lời.

## Phiên đăng nhập

Chọn **phiên lưu ở server** thay cho JWT:

| | Phiên lưu ở server (đã chọn) | JWT |
|---|---|---|
| Đăng xuất | Thu hồi ngay: token cũ vô hiệu kể cả khi ai đó đã chép được | Token còn dùng được tới khi hết hạn |
| Khóa tài khoản, đổi mật khẩu | Mọi phiên đang mở mất hiệu lực ngay | Như trên |
| Khóa bí mật cần giữ | Không có | Khóa ký token (thêm một secret phải quản lý, lộ là giả được phiên của bất kỳ ai) |
| Chi phí | Đọc một dòng PostgreSQL mỗi request | Không cần đọc cơ sở dữ liệu |

Chi phí đọc thêm không đáng kể: request nào cũng đọc cơ sở dữ liệu để kiểm tra tài khoản còn hoạt
động. Cách làm:

1. Đăng nhập đúng → server sinh token ngẫu nhiên 256 bit, chỉ lưu **mã băm SHA-256** của token vào
   bảng `user_sessions`. Lộ bảng này cũng không dùng được phiên nào.
2. Phiên hết hạn khi **không thao tác 30 phút** hoặc **quá 8 giờ** kể từ lúc đăng nhập (một ngày làm
   việc), dù có thao tác. Mỗi request gia hạn mốc "thao tác gần nhất" (ghi tối đa mỗi phút một lần).
3. Đăng xuất, đổi mật khẩu → `revoked_at`; tài khoản bị ngừng (`is_active = false`) → mọi phiên bị
   từ chối.

**Cookie** (`lca_session`): `HttpOnly` (JavaScript không đọc được → lỗi XSS cũng không lấy được
phiên), `Secure` (chỉ gửi qua HTTPS), `SameSite=Lax` (trang web khác không gửi kèm cookie khi gọi
`POST` tới API → chống CSRF), sống tối đa 8 giờ.

**Hệ quả cho giao diện** (đã làm ở việc 3.1, 08/12/2026 — [frontend.md](frontend.md#đăng-nhập-và-phân-quyền)):
trình duyệt gọi API qua cùng tên miền với giao diện (`/api/*` của giao diện chuyển tiếp tới API),
không gọi thẳng địa chỉ `run.app` của API. Gọi thẳng khác tên miền thì cookie thành cookie bên thứ
ba, bị Safari / Chrome chặn và `SameSite=Lax` không còn tác dụng.

## Đăng nhập sai nhiều lần

- Sai **5 lần liên tiếp** → khóa tạm **15 phút** (`LCA_LOGIN_MAX_FAILURES`, `LCA_LOGIN_LOCK_MINUTES`).
  Bộ đếm tăng ngay trong câu `UPDATE` nên hai lần thử cùng lúc không bị đếm thiếu.
- Đang khóa thì không kiểm tra mật khẩu (kể cả đúng) và không đếm thêm. Đăng nhập đúng → bộ đếm về 0.
- Quản trị mở khóa sớm: `legal-agent users unlock <email>`.
- Đánh đổi: trả 429 "tài khoản tạm khóa" cho người dùng biết phải chờ, nhưng cũng lộ ra email đó có
  tài khoản. Chấp nhận được với ứng dụng nội bộ vài chục tài khoản. Người cố tình khóa tài khoản của
  người khác chỉ làm được trong 15 phút mỗi lần, và để lại dấu vết trong nhật ký.
### Theo địa chỉ IP (việc 2.7, 30/11/2026)

Khóa theo tài khoản không chặn được người thử **một** mật khẩu trên **nhiều** email, hay gửi liên tục
để bắt máy chủ băm mật khẩu (argon2 tốn CPU) và ghi nhật ký không bao giờ xóa. Vì vậy thêm:

- Một địa chỉ IP sai **20 lần trong 15 phút** → chặn đăng nhập từ IP đó (mọi tài khoản), trả 429
  "Đăng nhập sai quá nhiều lần từ địa chỉ này" kèm `Retry-After`
  (`LCA_LOGIN_IP_MAX_FAILURES`, `LCA_LOGIN_IP_WINDOW_MINUTES`).
- Kiểm tra **trước** khi chạm cơ sở dữ liệu: lần bị chặn không băm mật khẩu, không ghi nhật ký.
- Đăng nhập đúng không bị tính. IP khác không bị ảnh hưởng.
- Đếm trong bộ nhớ của từng máy chủ (Cloud Run tối đa 1–2 máy); máy khởi động lại thì đếm lại từ 0.

**Lấy đúng IP khi chạy sau proxy** (`LCA_TRUSTED_PROXY_HOPS`): sau Cloud Run, địa chỉ kết nối là của
Google chứ không phải của người dùng; IP thật nằm trong tiêu đề `X-Forwarded-For`. Mỗi proxy thêm một
IP vào **cuối** tiêu đề; phần bên trái do người gửi tự điền được nên không tin.

| Chạy | `LCA_TRUSTED_PROXY_HOPS` | IP người dùng là |
|---|---|---|
| Trên máy | `0` | Địa chỉ kết nối |
| Cloud Run, gọi thẳng API (Swagger, script) | `1` | Phần tử cuối của `X-Forwarded-For` |

Đặt sai số này thì mọi người dùng chung một bộ đếm (chặn nhầm) hoặc kẻ tấn công tự đổi được IP.
Đã kiểm trên Cloud Run (01/12/2026, `LCA_TRUSTED_PROXY_HOPS=1`): 20 lần sai → lần 21 trả 429; gửi
kèm tiêu đề giả `X-Forwarded-For: 1.2.3.4` vẫn 429 — Cloud Run thêm IP thật vào cuối tiêu đề, ứng
dụng lấy đúng IP đó.

**Qua giao diện** (`LCA_TRUSTED_PROXY_SECRET`, 08/12/2026): giao diện Next.js đứng giữa trình duyệt và
API, nên API chỉ thấy IP của giao diện ở cuối `X-Forwarded-For` — mọi người dùng chung một bộ đếm.
Không thể chỉ đổi số proxy thành 2: API vẫn công khai, ai gọi thẳng API kèm tiêu đề giả sẽ được tính
theo IP tự điền. Cách làm:

1. Giao diện lấy IP người dùng từ `X-Forwarded-For` của chính nó (Cloud Run thêm vào cuối) và gửi
   cho API trong header `x-lca-client-ip`, kèm `x-lca-proxy-secret` = mã bí mật dùng chung (secret
   `lca-trusted-proxy-secret`, chỉ 2 service account đọc được). Header cùng tên do trình duyệt gửi bị
   giao diện bỏ đi.
2. API chỉ tin `x-lca-client-ip` khi mã khớp (so sánh thời gian hằng) và giá trị là một địa chỉ IP.
   Còn lại tính như bảng trên.

Mã ngắn hơn 32 ký tự thì backend không khởi động. Trên máy để trống: không tin header của giao diện.
Có test cho cả hai phía (`backend/tests/test_ratelimit.py`, `frontend/src/lib/api/forwarding.test.ts`).

Giới hạn tần suất cho các API khác (theo tài khoản, việc 4.5): [security.md](security.md#giới-hạn-tần-suất).

## Nhật ký

Mỗi lần đăng nhập, đăng nhập sai, bị chặn vì đang khóa, khóa tài khoản, đăng xuất, tạo tài khoản, đổi
mật khẩu, mở khóa đều ghi vào `audit_log` (chỉ thêm, xem [database.md](database.md)). Nhật ký **không
bao giờ** chứa mật khẩu, token hay mã băm — có test kiểm tra. Việc quản trị làm qua CLI ghi người
thực hiện là trống (hệ thống). Trưởng phòng xem các dòng này ở màn `/audit` — [audit.md](audit.md).

## Kiểm quyền ở server cho mọi endpoint

- Mọi endpoint dùng dependency `CurrentUserDep` (đã đăng nhập) hoặc `require_role("truong_phong")`.
- Endpoint không cần đăng nhập liệt kê trong `PUBLIC_PATHS` (`api/deps.py`); thêm vào đó phải có lý do.
- Test `test_every_endpoint_requires_login` gọi **mọi** endpoint (lấy từ OpenAPI) không kèm phiên và
  đòi 401: thêm endpoint mới mà quên kiểm quyền thì test đỏ.
- Quyền theo dữ liệu (chuyên viên chỉ thấy hợp đồng của mình…) làm cùng các endpoint ở việc 2.3–2.5.

## Tài khoản

```powershell
cd backend
legal-agent users seed-demo                    # 2 tài khoản mẫu, mật khẩu ngẫu nhiên in ra MỘT LẦN
legal-agent users create ten@x.example --name "Họ tên" --role chuyen_vien   # mật khẩu nhập ẩn
legal-agent users list                         # tài khoản, trạng thái khóa, lần đăng nhập gần nhất
legal-agent users set-password ten@x.example   # đổi mật khẩu + đăng xuất mọi phiên
legal-agent users unlock ten@x.example         # mở khóa tạm
```

Tài khoản mẫu: `chuyenvien@x.example` (chuyên viên), `truongphong@x.example` (trưởng phòng); đuôi
`.example` là tên miền dành riêng cho ví dụ, không trùng email thật. Mật khẩu không nằm trong mã
nguồn; quên thì đặt lại bằng `set-password`.

Thử bằng Swagger: `fastapi dev` → mở `http://127.0.0.1:8000/docs` → **Authorize** → nhập email vào ô
`username` cùng mật khẩu → gọi `GET /auth/me`.

## Cấu hình

| Biến | Mặc định | |
|---|---|---|
| `LCA_SESSION_IDLE_MINUTES` | 30 | Không thao tác quá lâu thì phải đăng nhập lại |
| `LCA_SESSION_MAX_HOURS` | 8 | Phiên dài nhất |
| `LCA_SESSION_COOKIE_SECURE` | true | Trên máy chạy `http` mà trình duyệt không nhận cookie thì đặt false (Swagger dùng Bearer nên không cần) |
| `LCA_LOGIN_MAX_FAILURES` | 5 | |
| `LCA_LOGIN_LOCK_MINUTES` | 15 | |
| `LCA_LOGIN_IP_MAX_FAILURES` | 20 | Số lần sai từ một IP trong cửa sổ thì chặn IP đó |
| `LCA_LOGIN_IP_WINDOW_MINUTES` | 15 | |
| `LCA_TRUSTED_PROXY_HOPS` | 0 | Số proxy phía trước: 1 trên Cloud Run |
| `LCA_TRUSTED_PROXY_SECRET` | trống | Mã bí mật dùng chung với giao diện (≥ 32 ký tự) để tin IP người dùng do giao diện gửi |
