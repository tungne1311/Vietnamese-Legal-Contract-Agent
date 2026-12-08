# Kiểu TypeScript sinh từ API

Việc 2.8 (Sprint 2, 30/11/2026). Giao diện Next.js (Sprint 3) dùng kiểu dữ liệu **sinh tự động** từ
OpenAPI của backend, không viết tay. Backend đổi tên một trường, bỏ một endpoint hay thêm một trạng
thái thì giao diện **báo lỗi lúc kiểm tra kiểu**, không đợi tới lúc người dùng bấm nút.

## Luồng

```
backend: model Pydantic, endpoint
   │  legal-agent openapi
   ▼
backend/openapi.json ── (commit) ── "hợp đồng" giữa backend và giao diện
   │  npm run gen:api            (openapi-typescript)
   ▼
frontend/src/lib/api/schema.d.ts ── SINH TỰ ĐỘNG, không sửa tay
   │
   ├─ client.ts         api.GET / api.POST… có kiểu (openapi-fetch), gửi kèm cookie
   ├─ errors.ts         ApiError, errorMessage() — câu báo lỗi tiếng Việt của backend
   ├─ review-stream.ts  streamReview(): đọc luồng SSE của rà soát, kiểu từng sự kiện
   ├─ sse.ts            tách luồng SSE thành sự kiện (có test)
   └─ labels.ts         nhãn tiếng Việt cho mọi trạng thái, đủ từng giá trị
```

Đổi API xong:

```powershell
cd backend
legal-agent openapi          # ghi lại backend/openapi.json
cd ..\frontend
npm run gen:api              # sinh lại schema.d.ts
npm run typecheck            # giao diện còn khớp với API không
```

Hai lưới an toàn khi quên một bước:

| Quên | Bị bắt bởi |
|---|---|
| Đổi backend mà không chạy `legal-agent openapi` | `pytest` — `test_openapi_file_is_up_to_date` so file đã commit với code |
| Đổi `openapi.json` mà không chạy `npm run gen:api` | `npm run check:api` — báo `schema.d.ts` đã cũ |

## Ví dụ

Gọi API — đường dẫn, tham số, thân yêu cầu và dữ liệu trả về đều có kiểu:

```ts
import { api } from "@/lib/api/client";

const { data, error } = await api.GET("/contracts/{contract_id}", {
  params: { path: { contract_id: 1 } },
});
if (data?.versions[0]?.read_status === "can_dong_y_ocr") {
  showConsent(data.versions[0].ocr_notice); // string | null
}
```

Đọc tiến độ rà soát — TypeScript biết sự kiện `done` có `findings`, sự kiện `step` có `label`:

```ts
import { streamReview } from "@/lib/api/review-stream";

for await (const event of streamReview(contractId, 1)) {
  switch (event.type) {
    case "step": setProgress(event.label, event.status); break;
    case "done": router.push(`/reviews/${event.run_id}`); break;
    case "error": toast(event.message); break;
  }
}
```

Lỗi trước khi luồng mở (404, 409 "đang được rà soát", 429, 503) ném `ApiError` kèm câu báo lỗi tiếng
Việt của backend.

Đã thử: viết sai giá trị trạng thái (`"khong_co"`), gọi đường dẫn không có, thiếu nhãn cho một trạng
thái, đọc trường không có trong sự kiện — cả bốn đều bị `npm run typecheck` báo lỗi.

## Backend đã sửa gì để OpenAPI mô tả đúng

| Sửa | Trước | Sau |
|---|---|---|
| Tên thao tác (`operationId`) = tên hàm | `upload_contract_contracts_post` | `upload_contract` |
| Trạng thái, vai trò, mức độ… là tập giá trị cố định (Literal) | `read_status: string` | `read_status: "da_doc" \| "can_dong_y_ocr" \| "dang_doc" \| "loi_doc"` |
| Sự kiện SSE là model, phân biệt bằng `type` | Chỉ biết "có trường data là chuỗi" | `RunEvent`, `StepEvent`, `DoneEvent`, `ErrorEvent` (oneOf + discriminator) |
| Trường có giá trị mặc định ghi là bắt buộc trong dữ liệu trả về | `type?: "run"` — không phân biệt được loại sự kiện | `type: "run"` |

Tập giá trị (vai trò, trạng thái hợp đồng, trạng thái đọc, mức độ…) khai báo **một lần** bằng kiểu
`Literal` trong `backend/src/legal_agent/db/models.py`: ràng buộc CHECK của cơ sở dữ liệu, model của
API và kiểu TypeScript đều suy ra từ đó.

Định dạng SSE đổi theo (30/11/2026): tên sự kiện chuyển từ dòng `event:` vào trường `type` của dữ
liệu — [review-api.md](review-api.md#sự-kiện-sse).

## Thư viện

| Gói | Phiên bản | Dùng cho |
|---|---|---|
| `openapi-typescript` | 7.13.0 | Sinh `schema.d.ts` từ OpenAPI 3.1. Chỉ sinh kiểu, không sinh mã chạy |
| `openapi-fetch` | 0.17.0 | Client mỏng bọc `fetch`, dùng kiểu trên |
| `typescript` | 5.9.3 | `openapi-typescript` chưa hỗ trợ TypeScript 7 (bản viết lại bằng Go) |
| `@types/node` | 24.19.4 | Kiểu cho `node:test` |

Phiên bản ghim chính xác trong `frontend/package.json`, khóa trong `package-lock.json`. Test của
`sse.ts` chạy bằng trình test có sẵn của Node 24 (`npm test`), không cần thêm thư viện.

## Dùng trong Next.js

Việc 3.1 (08/12/2026) dựng Next.js trong chính `frontend/` — [frontend.md](frontend.md).

| Gọi từ | Dùng | Đi đâu |
|---|---|---|
| Trình duyệt (Client Component) | `api` trong `client.ts` | `/api/*` → Route Handler `app/api/[...path]` chuyển tiếp tới backend; cookie phiên tự đi kèm |
| Server Component | `serverApi()` trong `src/lib/server/session.ts` | Thẳng tới `LCA_API_ORIGIN`, kèm token phiên của người đang xem trang (`Authorization: Bearer`) |

`ApiError` và `errorMessage` tách sang `errors.ts` để test được bằng `node --test` (Node chạy thẳng
TypeScript nhưng không hiểu cú pháp tham số-thuộc-tính `constructor(readonly status…)`);
`client.ts` xuất lại cả hai nên chỗ dùng cũ không đổi.
