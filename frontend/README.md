# Frontend — Legal Contract Agent

Giao diện web (Next.js, Sprint 3). Hiện có phần gọi API với kiểu TypeScript sinh tự động từ OpenAPI
của backend — xem [docs/api-client.md](../docs/api-client.md).

```powershell
npm install
npm run gen:api      # sinh src/lib/api/schema.d.ts từ ../backend/openapi.json
npm run check:api    # schema.d.ts còn khớp với openapi.json không
npm run typecheck    # kiểm tra kiểu
npm test             # test (node --test)
```

`src/lib/api/schema.d.ts` là file sinh tự động — không sửa tay. Đổi API ở backend thì chạy
`legal-agent openapi` (trong `backend/`) rồi `npm run gen:api`.

Cần Node.js 20 trở lên (đã thử với Node 24).
