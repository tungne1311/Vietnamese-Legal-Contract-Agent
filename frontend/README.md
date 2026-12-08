# Frontend — Legal Contract Agent

Giao diện web: Next.js 16 (App Router), shadcn/ui, Tailwind CSS 4. Gọi backend FastAPI qua `/api/*`
(`src/app/api/[...path]/route.ts` chuyển tiếp), kiểu dữ liệu sinh từ OpenAPI của backend. Chạy trên
Cloud Run — [docs/deploy.md](../docs/deploy.md).

```powershell
npm install
npm run dev          # http://localhost:3000 — backend phải chạy ở http://127.0.0.1:8000
```

Mở bằng `localhost` (cookie phiên có cờ `Secure`). Địa chỉ backend khác thì đặt `LCA_API_ORIGIN`
(xem `.env.example`).

```powershell
npm test             # test logic (node --test)
npm run typecheck    # kiểu, gồm kiểu sinh từ OpenAPI
npm run lint         # ESLint
npm run build        # build production
npm run gen:api      # sinh lại src/lib/api/schema.d.ts từ ../backend/openapi.json
npm run check:api    # schema.d.ts còn khớp với openapi.json không
```

- `src/lib/api/schema.d.ts` sinh tự động — không sửa tay. Đổi API ở backend thì chạy
  `legal-agent openapi` (trong `backend/`) rồi `npm run gen:api`.
- `src/components/ui/` là component shadcn/ui, thêm bằng `npx shadcn@4.24.1 add <tên>`.
- `AGENTS.md` do `next dev` sinh và cập nhật — commit cùng thay đổi.

Tài liệu: [docs/frontend.md](../docs/frontend.md) (cấu trúc, đăng nhập, phân quyền, giao diện),
[docs/api-client.md](../docs/api-client.md) (kiểu sinh từ OpenAPI).

Cần Node.js 20.9 trở lên (đã thử với Node 24).
