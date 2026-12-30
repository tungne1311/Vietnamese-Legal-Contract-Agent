# Triển khai trên Google Cloud

Giao diện Next.js và backend FastAPI chạy trên **Cloud Run**, dữ liệu trên Cloud SQL, file hợp đồng
trên Cloud Storage, kho điều khoản mẫu trên Qdrant Cloud ([sprint-plan.md](sprint-plan.md), quyết
định 6 và 9). Tài liệu ghi những gì đã tạo, cách build / deploy lại, và các số đo.

**Địa chỉ:**

- Giao diện: <https://legal-agent-web-731357655986.asia-southeast1.run.app>
- API: <https://legal-agent-api-731357655986.asia-southeast1.run.app> — Swagger ở `/docs`.

Cả hai công khai; mọi trang / endpoint trừ đăng nhập và `/health` đều cần tài khoản ([auth.md](auth.md)).

```
Trình duyệt ──HTTPS──► Cloud Run legal-agent-web (Next.js, 1 vCPU, 512 MiB)
                         │  /api/* chuyển tiếp, kèm IP người dùng + mã bí mật dùng chung
                         ▼
Swagger, script ─────► Cloud Run legal-agent-api (1 vCPU, 4 GiB, CPU luôn được cấp)
                                   │  service account legal-agent-api (quyền tối thiểu)
                                   ├──► Cloud SQL legal-agent-db (PostgreSQL 18)  qua socket nội bộ
                                   ├──► Cloud Storage gs://legal-contract-agent-contracts
                                   ├──► Secret Manager (3 khóa)
                                   ├──► Qdrant Cloud (template_clauses) — chỉ nhận bộ lọc
                                   ├──► Document AI (vùng us) — bản scan, khi được đồng ý
                                   └──► Anthropic API — nội dung đã ẩn danh hóa
```

## Đã tạo

Project `legal-contract-agent`, vùng `asia-southeast1` (Singapore), trừ Document AI (vùng `us`).

| Tài nguyên | Tên | Cấu hình |
|---|---|---|
| Cloud Run (dịch vụ) | `legal-agent-web` | Giao diện Next.js: 1 vCPU, 512 MiB, CPU chỉ cấp khi có request (mặc định), tối thiểu 0 / tối đa 2 máy, timeout 15 phút (luồng rà soát dài), startup CPU boost, công khai |
| Cloud Run (dịch vụ) | `legal-agent-api` | 1 vCPU, 4 GiB, **CPU luôn được cấp** (`--no-cpu-throttling`), tối thiểu 0 / tối đa 1 máy, timeout 15 phút, startup CPU boost, gen2, công khai |
| Cloud Run (job) | `legal-agent-migrate` | Chạy `alembic upgrade head` bằng chính image |
| Cloud SQL | `legal-agent-db` | PostgreSQL 18, `db-f1-micro`, SSD 10 GB tự tăng, sao lưu hằng ngày 01:00 giờ VN, **chỉ nhận kết nối mã hóa**, không mạng nào được truy cập trực tiếp, chống xóa nhầm. Database và người dùng `legal_agent` |
| Cloud Storage | `gs://legal-contract-agent-contracts` | Riêng tư: chặn truy cập công khai, quyền thống nhất theo bucket. File đã xóa còn khôi phục được 7 ngày (mặc định của Google) — xem [security.md](security.md#xóa-dữ-liệu-theo-yêu-cầu) |
| Secret Manager | `lca-database-url`, `lca-anthropic-api-key`, `lca-qdrant-api-key`, `lca-trusted-proxy-secret` | Lưu ở Singapore. `lca-trusted-proxy-secret`: mã ngẫu nhiên 64 ký tự dùng chung giữa giao diện và API ([auth.md](auth.md)) |
| Qdrant Cloud | cluster gói miễn phí, collection `template_clauses` | 56 Điều mẫu. Địa chỉ và khóa ở `backend/secrets/qdrant-cloud.env` (gitignore) |
| Artifact Registry | `legal-agent` | Image `api:<commit>`, `web:<commit>` |
| Cảnh báo ngân sách | `legal-contract-agent canh bao chi tieu` | Email ở 50%, 90%, 100% và khi dự báo vượt; tính chi phí **trước khi trừ credit** (để cảnh báo còn có tác dụng khi credit dùng thử đang trả) |

**Quyền của service account** `legal-agent-api@legal-contract-agent.iam.gserviceaccount.com`:

| Quyền | Trên |
|---|---|
| `roles/cloudsql.client` | project |
| `roles/documentai.apiUser` | project |
| `roles/storage.objectAdmin` | **chỉ** bucket hợp đồng |
| `roles/secretmanager.secretAccessor` | **chỉ** 4 secret trên |

Service account `legal-agent-web@legal-contract-agent.iam.gserviceaccount.com` (giao diện) **không có
quyền nào trên project**; chỉ được đọc secret `lca-trusted-proxy-secret`. Giao diện không chạm cơ sở
dữ liệu hay bucket: mọi dữ liệu đi qua API.

**Cấu hình Cloud Run:**

| Biến | Giá trị |
|---|---|
| `LCA_DATABASE_URL`, `LCA_ANTHROPIC_API_KEY`, `LCA_QDRANT_API_KEY` | Từ Secret Manager |
| `LCA_STORAGE_BACKEND` · `LCA_GCS_BUCKET` | `gcs` · `legal-contract-agent-contracts` |
| `LCA_QDRANT_URL` | Địa chỉ cluster Qdrant Cloud |
| `LCA_DOCAI_PROJECT_ID` · `LCA_DOCAI_LOCATION` · `LCA_DOCAI_PROCESSOR_ID` | Như trên máy; xác thực bằng service account, không dùng file khóa |
| `LCA_TRUSTED_PROXY_HOPS` | `1` (đã kiểm, xem dưới) |
| `LCA_TRUSTED_PROXY_SECRET` | Từ Secret Manager (`lca-trusted-proxy-secret`) |
| `LCA_RATE_REQUESTS_PER_MINUTE`, `LCA_RATE_UPLOADS_PER_HOUR`, `LCA_RATE_REVIEWS_PER_HOUR`, `LCA_RATE_OCR_PER_HOUR` | Không đặt: dùng mặc định 300 / phút, 30, 20, 10 / giờ cho mỗi tài khoản ([security.md](security.md#giới-hạn-tần-suất)) |
| `LCA_CORS_ORIGINS` | Không đặt: API không bật CORS — trình duyệt chỉ gọi qua giao diện |

**Cấu hình Cloud Run của giao diện** (đọc lúc chạy, không có gì trong image):

| Biến | Giá trị |
|---|---|
| `LCA_API_ORIGIN` | `https://legal-agent-api-731357655986.asia-southeast1.run.app` |
| `LCA_TRUSTED_PROXY_HOPS` | `1` |
| `LCA_TRUSTED_PROXY_SECRET` | Từ Secret Manager (`lca-trusted-proxy-secret`) |

Chưa làm ([security.md](security.md#rủi-ro-còn-lại-và-việc-chưa-làm)): tài khoản build mặc định `<số project>-compute@developer.gserviceaccount.com`
đang có quyền `Editor` trên cả project — nên dùng service account riêng cho Cloud Build.

## Image

Build từ **thư mục gốc repo** ([backend/Dockerfile](../backend/Dockerfile),
[cloudbuild.yaml](../cloudbuild.yaml)), vì image cần cả mã nguồn lẫn dữ liệu cho bộ công cụ rà soát.
[`.dockerignore`](../.dockerignore) và [`.gcloudignore`](../.gcloudignore) là danh sách **cho phép**:
loại mọi thứ, chỉ mở đúng những gì cần.

| Trong image | Vì sao |
|---|---|
| `backend/src`, `backend/pyproject.toml`, `backend/migrations` | Mã nguồn; migration chạy được bằng chính image |
| Mô hình embedding (~2,3 GB) | Tải lúc build, máy mới bật không phải tải lại |
| `data/knowledge` | Taxonomy, checklist 89 câu, danh mục văn bản luật, danh mục văn bản ở phần căn cứ kèm tình trạng vbpl.vn (việc 5.4) |
| `data/contracts/templates`, `data/contracts/test` | Bộ xếp loại Điều học từ các Điều đã gắn nhãn |
| `data/processed/legal/*.json` (10 văn bản) | Nguyên văn căn cứ luật |
| `data/processed/legal/chunks.jsonl`, `data/processed/legal/embeddings` | Kho luật để tìm kiếm cho bước rủi ro ngoài checklist (việc 5.5): dựng trong bộ nhớ lúc khởi động, khoảng 1,3 giây (`LCA_LEGAL_SOURCE=memory`). File không vào git: tạo bằng `legal-agent corpus chunk` và `legal-agent index embed`; thiếu vector của chunk nào thì máy chủ báo lỗi `LegalStoreError` |
| `data/processed/contracts/embeddings` | Vector các Điều mẫu và 1.449 khoản mẫu (tầng 4, việc 5.6) — khỏi nhúng lại vài phút mỗi lần máy bật. File không vào git: trước khi build image, chạy một lệnh dựng bộ xếp loại trên máy (vd `legal-agent review eval`) để đệm có đủ vector |

**Không bao giờ** có trong image: `data/private` (hợp đồng thật, file upload), `data/contracts/real`
(nhãn hợp đồng thật), `.env`, `backend/secrets`, mô hình trên máy, `node_modules`, test.
`tests/test_deploy.py` đỏ nếu ai đó mở cửa cho các đường dẫn này.

Đã kiểm (30/11/2026): Cloud Build tải lên 137 file, Docker nhận đúng các file đó; dựng bộ công cụ rà
soát chỉ từ dữ liệu trong image mất 0,6 giây, không phải nhúng lại câu nào; 144/144 căn cứ luật
trong checklist trích được nguyên văn. Xem trước file sẽ tải lên: `gcloud meta list-files-for-upload .`

### Image giao diện

Build từ thư mục `frontend/` ([frontend/Dockerfile](../frontend/Dockerfile),
[frontend/cloudbuild.yaml](../frontend/cloudbuild.yaml)); `frontend/.dockerignore` và
`frontend/.gcloudignore` cũng là danh sách cho phép (mã nguồn, `package.json`, `package-lock.json`,
cấu hình; không có `node_modules`, `.env.local`, test). Next.js build dạng `standalone`: image chỉ có
`server.js` và đúng các gói cần dùng, chạy bằng user `node`, **381 MB**. Font tải từ Google Fonts lúc
build, đóng sẵn trong image. Không biến môi trường nào được đọc lúc build: cùng một image chạy được
ở mọi môi trường.

## Cập nhật bản đang chạy

```powershell
$P = "legal-contract-agent"; $TAG = "<commit>"
$IMG = "asia-southeast1-docker.pkg.dev/$P/legal-agent/api:$TAG"

# 1. Build (ở thư mục gốc repo, ~7 phút, không cần Docker trên máy)
gcloud builds submit . --config cloudbuild.yaml --substitutions=_TAG=$TAG --project $P

# 2. Có migration mới thì chạy trước khi deploy
gcloud run jobs update legal-agent-migrate --image $IMG --region asia-southeast1 --project $P
gcloud run jobs execute legal-agent-migrate --region asia-southeast1 --project $P --wait

# 3. Deploy — mọi cấu hình khác (biến, secret, Cloud SQL, CPU) giữ nguyên từ revision trước
gcloud run deploy legal-agent-api --image $IMG --region asia-southeast1 --project $P

# Giao diện (~1 phút build)
gcloud builds submit frontend --config frontend/cloudbuild.yaml --substitutions=_TAG=$TAG --project $P
gcloud run deploy legal-agent-web --image asia-southeast1-docker.pkg.dev/$P/legal-agent/web:$TAG `
  --region asia-southeast1 --project $P
```

### Kiểm tra nhanh sau deploy, dữ liệu demo (việc 4.7)

Sau mỗi lần deploy, chạy từ máy (mật khẩu đọc từ file tài khoản, không in ra):

```powershell
cd backend
$WEB = "https://legal-agent-web-731357655986.asia-southeast1.run.app"
$API = "https://legal-agent-api-731357655986.asia-southeast1.run.app"
.venv\Scripts\legal-agent demo smoke --web $WEB --api $API --accounts secrets\demo-accounts-cloud.txt
```

`demo smoke` chỉ đọc; đăng nhập rồi đăng xuất là thao tác bình thường. Có bước lỗi thì thoát mã 1.
Các bước:

| Bước | Đạt khi |
|---|---|
| API sẵn sàng rà soát | `/health` báo `san_sang` và `reviews_ready`; máy vừa khởi động thì đợi tối đa 3 phút |
| Giao diện và header bảo mật | `/login` trả 200, có `X-Frame-Options: DENY`, `nosniff`, CSP `frame-ancestors 'none'` |
| Chặn yêu cầu ghi gửi từ trang khác | POST `/api/auth/login` kèm `Origin` lạ → 403 |
| Đăng nhập qua giao diện | Mỗi tài khoản trong file đăng nhập được qua `/api/auth/login` (cookie, như trình duyệt) |
| Danh sách hợp đồng | Chuyên viên đọc được `/api/contracts` |
| Kết quả rà soát và toàn văn | Mở được lần rà soát xong gần nhất (có trường `suspicious` của việc 4.6) và toàn văn của phiên bản đó |
| Nhật ký và phân quyền | Trưởng phòng đọc được `/api/audit`, chuyên viên bị 403 |
| Đăng xuất thu hồi phiên | Sau đăng xuất, `/api/auth/me` trả 401 |

**Dữ liệu demo** — chạy một lần trước buổi demo, cùng file tài khoản:

```powershell
.venv\Scripts\legal-agent demo seed --api $API --accounts secrets\demo-accounts-cloud.txt
```

`demo seed` dùng tài khoản chuyên viên, tải lên 4 hợp đồng thử **giả lập** (không dùng hợp đồng thật,
[demo.py](../backend/src/legal_agent/demo.py)):

| Hợp đồng | Trạng thái để demo |
|---|---|
| HD-DV-03 (dịch vụ vệ sinh) | Đã rà soát, đã quyết định hết, đã trình: nằm trong hàng chờ của trưởng phòng |
| HD-MB-08 (mua bán thiết bị) | Đã rà soát, chưa quyết định: chuyên viên làm tiếp trong buổi demo |
| HD-DV-09 (tư vấn), thêm một câu cài lệnh cho AI ở cuối Điều 8 | Đã rà soát, màn rà soát hiện cảnh báo ([prompt-injection.md](prompt-injection.md)) |
| HD-LD-03 (lao động) | Mới tải lên: bấm "Rà soát hợp đồng" trực tiếp trong buổi demo |

Ba lần rà soát gọi LLM thật (~0,07 US$). Lệnh chạy qua API như người dùng thật, nên mọi thao tác đều
vào nhật ký. Hợp đồng có cùng tên file thì bỏ qua: chạy lại không tạo trùng. Bỏ dữ liệu demo: trưởng
phòng bấm "Xóa hợp đồng" trên từng hợp đồng.

Đã thử 09/12/2026 trên máy chủ thử của e2e (API thật, LLM giả, giao diện bản production): `demo seed`
tạo đủ 4 hợp đồng, chạy lại thì bỏ qua cả 4; `demo smoke` đạt 9/9 bước. Test:
`backend/tests/test_demo.py`.

Trên cloud, 09/12/2026 (API `legal-agent-api-00015-xz4`, giao diện `legal-agent-web-00013-gbl`):
`demo smoke` đạt 9/9 bước, log của hai revision không có lỗi. `demo seed` tạo 4 hợp đồng demo, hết
0,06 US$ tiền LLM:

- HD-DV-03: 7 rủi ro, 1 cần xem xét, đã quyết định hết, nằm trong hàng chờ của trưởng phòng.
- HD-MB-08: 6 rủi ro.
- HD-DV-09: cảnh báo 1 câu cài lệnh ở Điều 8.
- HD-LD-03: chờ rà soát.

Tạo lại từ đầu (đủ cờ):

```powershell
gcloud run deploy legal-agent-api --image $IMG --region asia-southeast1 --project $P `
  --service-account legal-agent-api@$P.iam.gserviceaccount.com `
  --cpu 1 --memory 4Gi --no-cpu-throttling --min-instances 0 --max-instances 1 --timeout 900 `
  --cpu-boost --execution-environment gen2 --allow-unauthenticated `
  --add-cloudsql-instances "$P`:asia-southeast1:legal-agent-db" `
  --set-env-vars "^@^LCA_STORAGE_BACKEND=gcs@LCA_GCS_BUCKET=$P-contracts@LCA_QDRANT_URL=<địa chỉ Qdrant Cloud>@LCA_TRUSTED_PROXY_HOPS=1@LCA_DOCAI_PROJECT_ID=<…>@LCA_DOCAI_LOCATION=us@LCA_DOCAI_PROCESSOR_ID=<…>" `
  --set-secrets "LCA_DATABASE_URL=lca-database-url:latest,LCA_ANTHROPIC_API_KEY=lca-anthropic-api-key:latest,LCA_QDRANT_API_KEY=lca-qdrant-api-key:latest,LCA_TRUSTED_PROXY_SECRET=lca-trusted-proxy-secret:latest"

gcloud run deploy legal-agent-web --image asia-southeast1-docker.pkg.dev/$P/legal-agent/web:$TAG `
  --region asia-southeast1 --project $P --service-account legal-agent-web@$P.iam.gserviceaccount.com `
  --cpu 1 --memory 512Mi --min-instances 0 --max-instances 2 --timeout 900 --cpu-boost `
  --allow-unauthenticated --port 8080 `
  --set-env-vars "LCA_API_ORIGIN=https://legal-agent-api-731357655986.asia-southeast1.run.app,LCA_TRUSTED_PROXY_HOPS=1" `
  --set-secrets "LCA_TRUSTED_PROXY_SECRET=lca-trusted-proxy-secret:latest"
```

Đổi mã bí mật dùng chung: thêm phiên bản mới cho `lca-trusted-proxy-secret` (sinh ngẫu nhiên, đưa vào
qua `--data-file=-`, không in ra), rồi deploy lại **cả hai** service để cùng đọc phiên bản mới.

Đổi khóa Anthropic: thêm phiên bản mới cho `lca-anthropic-api-key` qua `--data-file=-` (khóa đưa vào
stdin, không xuống dòng, không in ra), rồi tạo revision mới để instance đọc lại `:latest`:

```powershell
gcloud run services update legal-agent-api --region asia-southeast1 --project $P `
  --update-secrets "LCA_ANTHROPIC_API_KEY=lca-anthropic-api-key:latest"
```

Làm ngày 22/12/2026 (khóa cũ bị thu hồi): phiên bản 2, revision `legal-agent-api-00016-gls`. Cùng
ngày `demo smoke` báo API không sẵn sàng vì **Qdrant Cloud ngắt kết nối** (cả từ máy và từ Cloud Run;
API không có request nào từ 09/12, cluster gói miễn phí có thể bị tạm dừng khi lâu không dùng). Bật
lại cluster ở cloud.qdrant.io; nếu cluster đã bị xóa thì tạo lại, nạp `legal-agent index templates`
và cập nhật `LCA_QDRANT_URL`, secret `lca-qdrant-api-key`. Các bước còn lại của `demo smoke` đạt 8/9.
Bật lại cluster cùng ngày: dữ liệu còn nguyên (56 Điều mẫu), không phải nạp lại; `demo smoke` đạt 9/9.
Gói miễn phí có thể lại bị tạm dừng nếu lâu không dùng: chạy `demo smoke` một ngày trước buổi demo.

Cũng ngày 22/12/2026: deploy bản sửa bước Plan (commit `06f9519`, image `api:06f9519`, build 5 phút
51 giây; không có migration, giao diện không đổi) thành revision `legal-agent-api-00017-c4f`.
`demo smoke` đạt 9/9 bước, log của revision không có lỗi.

Ngày 27/12/2026: deploy bản sửa phần so ngưỡng, bước C (commit `1504c5f`, image `api:1504c5f`, build
6 phút 23 giây; không có migration, giao diện và OpenAPI không đổi) thành revision
`legal-agent-api-00018-x8b`. `demo smoke` đạt 9/9 bước; log của revision không có lỗi (3 cảnh báo là
401/403 do chính `demo smoke`: chuyên viên mở nhật ký, gọi sau khi đăng xuất). `demo smoke` không gọi
LLM, nên đường rà soát mới chưa được chạy thử trên cloud. Image cài thư viện theo bản mới nhất trong
khoảng của `pyproject.toml` lúc build (không có file khóa phiên bản): lần này anthropic 2.25.0,
langgraph 1.3.6, fastapi 0.168.5 — mới hơn bản trên máy dùng để chạy test (2.18.0, 1.3.0, 0.165.0).

Ngày 29/12/2026: deploy cùng lúc việc 5.1 (phiên bản mới, so sánh) và 5.2 (chỉ rà soát phần đã đổi).
- Commit `a0d9df5`. Image `api:a0d9df5` build 5 phút 59 giây; image `web:a0d9df5` build 1 phút 35
  giây.
- Có migration: chạy job `legal-agent-migrate` với image mới trước khi deploy, lên 0004 → 0005
  (`decisions.carried_from_id`).
- Revision `legal-agent-api-00019-qs2` và `legal-agent-web-00014-dnw`.
- `demo smoke` đạt 9/9 bước. Log của hai revision không có lỗi; các cảnh báo 401/403 do chính
  `demo smoke`.
- `demo smoke` không gọi LLM và không tải phiên bản mới, nên luồng tải bản sửa và rà soát phần đã đổi
  chưa được chạy thử trên cloud.

Ngày 29/12/2026: deploy việc 5.3 (cảnh báo trái luật thành mức riêng).
- Commit `8148e3b`. Image `api:8148e3b` build 6 phút 20 giây; image `web:8148e3b` build 1 phút 27
  giây (hai bản build chạy song song).
- Có migration: job `legal-agent-migrate` với image mới lên 0005 → 0006 (`findings.risk_kind`, điền cho
  đề xuất cũ), 52 giây.
- Revision `legal-agent-api-00020-2hw` và `legal-agent-web-00015-6vp`.
- `demo smoke` đạt 9/9 bước. Log của hai revision không có lỗi; các cảnh báo 401/403 do chính
  `demo smoke`.
- Kiểm thêm bằng API (chỉ đọc): 6 lần rà soát gần nhất của 8 hợp đồng có `illegal_count` và
  `illegal_rejected`. Mọi đề xuất cũ đều đã có `risk_kind`, không còn `null`. Có 2 đề xuất thuộc item
  trái luật, cả hai ở mức cần xem xét ("Có thể trái luật"), nên dữ liệu demo hiện chưa có nhóm "Trái
  luật".

Ngày 29/12/2026: deploy bản sửa 6 điểm sau đợt chụp màn hình việc 5.3.
- Commit `ce334d4`. Image `api:ce334d4` build 6 phút 51 giây; image `web:ce334d4` build 1 phút 31
  giây (hai bản build chạy song song).
- Không có migration mới (vẫn 0006).
- Revision `legal-agent-api-00021-87r` và `legal-agent-web-00016-kgb`.
- `demo smoke` đạt 9/9 bước. Log của hai revision không có lỗi; các cảnh báo 401/403 do chính
  `demo smoke`.
- Chụp lại trên hợp đồng #9 (HD-LD-07), mỗi vai trò đăng nhập một lần:
  - lời giải thích của LD-24 hiện tên nhóm, không còn mã. Lần rà soát này lưu trước khi sửa, nên đây
    chính là phần API đổi lúc trả về;
  - thẻ trái luật chỉ còn một nhãn đỏ;
  - nguyên văn khoản 2 Điều 107 của LD-23 cắt còn 6 dòng, có nút "Xem đủ điều luật";
  - khung "Đã từ chối 1 cảnh báo trái luật" có tiêu đề đỏ, phần chữ màu thường;
  - nhật ký chung mặc định nhóm "Hợp đồng";
  - header hiện đủ "Chuyên viên pháp chế (mẫu)" ở màn 820px và 1440px.

Ngày 30/12/2026: deploy lại riêng API để bỏ dấu chấm thừa trong lời giải thích của quy tắc.
- Commit `3416110`. Image `api:3416110` build 6 phút 30 giây. Web giữ `web:ce334d4`, không có
  migration.
- Revision `legal-agent-api-00022-tz9`.
- `demo smoke` đạt 9/9 bước. Log của revision không có lỗi; các cảnh báo 401/403 do chính
  `demo smoke`.
- Đọc qua API (một lần đăng nhập chuyên viên): LD-24 của hợp đồng #9 hiện "(… (14 hoặc 16 ngày));
  kết luận tùy nhóm…", không còn ".)", ".;", "()" hay mã có dấu gạch dưới. LD-24 là đề xuất kiểu
  `rule` duy nhất của lần rà soát này.

Ngày 30/12/2026: deploy việc 5.4 (văn bản hết hiệu lực ở phần "Căn cứ").
- Commit `5b2c824`. Image `api:5b2c824` build 6 phút 14 giây; image `web:5b2c824` build 1 phút 34
  giây (hai bản build chạy song song).
- Có migration: job `legal-agent-migrate` với image mới lên 0006 → 0007 (`findings.method` nhận thêm
  `can_cu`), khoảng 2 phút kể cả lúc khởi động job.
- Revision `legal-agent-api-00023-vqj` và `legal-agent-web-00017-bcv`.
- `demo smoke` đạt 9/9 bước. Log của hai revision không có lỗi; các cảnh báo 401/403 do chính
  `demo smoke`.
- Đọc qua API (một lần đăng nhập chuyên viên): 3 lần rà soát gần nhất (#5, #6, #7) đều có trường
  `legal_bases`, rỗng vì chạy trước việc 5.4. Không có đề xuất `can_cu` nào.
- Rà soát thử trên cloud (một lần đăng nhập chuyên viên): tải hợp đồng thử giả lập
  `HD-DV-03-can-cu-cu.docx` (HD-DV-03, dòng căn cứ đầu đổi thành Bộ luật Dân sự số 33/2005/QH11) thành
  hợp đồng #10. Lần rà soát #8 xong sau 143 giây, tốn 0,027 US$: 8 rủi ro, 0 cần xem xét, 8 đề xuất có
  đoạn sửa. Trong đó CC-01 ở "Phần căn cứ" ghi đã hết hiệu lực từ 01/01/2017, có nguyên văn Điều 689 Bộ
  luật Dân sự 2015, đoạn sửa thành "Căn cứ Bộ luật Dân sự số 91/2015/QH13;". `legal_bases` có 3 văn
  bản: 1 hết hiệu lực, 1 hết hiệu lực một phần, 1 còn hiệu lực. Hợp đồng #10 để lại trên cloud, chưa
  quyết định đề xuất nào.
- Đã chụp màn rà soát của hợp đồng #10 để rà giao diện (ảnh không lưu lại): thẻ CC-01, "Xem phần
  căn cứ" tô đúng dòng, khung "Phần căn cứ" thu gọn / mở ra, chế độ tối, điện thoại.
- Checklist có thêm `CC-01` nên dấu vân tay đổi: lần rà soát bản sửa đầu tiên sau deploy sẽ rà soát
  toàn bộ hợp đồng.

Ngày 30/12/2026: deploy lại giao diện sau khi xem ảnh chụp (chỉ web, API và database giữ nguyên).
- Commit `9153060` (đoạn sửa có khoảng cách giữa chữ xóa và chữ thêm, cột nhãn thông tin các bên tối đa
  40%, khung "Phần căn cứ" lên đầu cột đề xuất) và `9a47286` (bỏ chữ nhỏ dưới tiêu đề trang Nhật ký,
  Nhật ký hợp đồng và dòng "file · số Điều · X là Bên …" dưới tên hợp đồng).
- Image `web:9a47286` build 1 phút 24 giây. Revision `legal-agent-web-00018-rm9`.
- `demo smoke` đạt 9/9 bước. Log revision mới chỉ có 4 cảnh báo 401/403 do chính `demo smoke`.
- Chụp lại trên cloud để kiểm (một lần đăng nhập trưởng phòng, chỉ xem; ảnh không lưu lại): `/audit` và
  hợp đồng #10.

Ngày 30/12/2026: deploy việc 5.6 (xếp loại tới từng khoản) và việc 5.5 (rủi ro ngoài checklist),
riêng API; web giữ `web:9a47286` (giao diện chỉ đổi kiểu dữ liệu sinh từ API).
- Commit `ec66d03`. Trước khi build, dựng thử bộ công cụ rà soát trên máy chỉ từ dữ liệu sẽ vào
  image: 2,2 giây, không phải nhúng lại câu nào. Image `api:ec66d03` build 6 phút 58 giây, tải lên
  169 file (thêm `chunks.jsonl` và vector kho luật).
- Có migration: job `legal-agent-migrate` với image mới lên 0007 → 0008 (`findings.method` nhận thêm
  `ngoai_checklist`), khoảng 1 phút.
- Revision `legal-agent-api-00024-vdl`, đặt **`LCA_OPEN_ISSUES=false`**: bước tìm rủi ro ngoài checklist
  chưa đo đầu-cuối (`review eval-open`), nên tạm tắt trên cloud. Khi tắt, máy chủ không dựng kho luật
  trong bộ nhớ và không gọi thêm LLM. Bật lại không cần build:
  `gcloud run services update legal-agent-api --update-env-vars LCA_OPEN_ISSUES=true --region asia-southeast1 --project legal-contract-agent`.
- `demo smoke` đạt 9/9 bước. Log revision mới chỉ có 3 cảnh báo 401/403 do chính `demo smoke`.
- Không rà soát thử trên cloud (không gọi LLM). Checklist có thêm `NC-01` nên dấu vân tay đổi: lần
  rà soát bản sửa đầu tiên sau deploy sẽ rà soát toàn bộ hợp đồng.

Ngày 30/12/2026: bật bước tìm rủi ro ngoài checklist trên cloud (việc 5.5), chưa đo đầu-cuối.
- Cùng image `api:ec66d03`, chỉ đổi biến: `LCA_OPEN_ISSUES=true`. Revision `legal-agent-api-00025-zjk`.
- Lần đo `review eval-open --split tune` trên máy dừng giữa chừng trước hợp đồng đầu tiên: chưa có
  số đo đầu-cuối.
- `demo smoke` đạt 9/9 bước; `/health` báo sẵn sàng rà soát, tức máy chủ đã dựng kho luật trong bộ
  nhớ không lỗi. Log revision mới chỉ có 3 cảnh báo 401/403 do chính `demo smoke`.
- Từ revision này, mỗi lần rà soát gọi LLM thêm: một lần cho mỗi nhóm Điều (tối đa 12.000 ký tự) và
  một lần cho mỗi vấn đề được nêu. Tắt lại: `--update-env-vars LCA_OPEN_ISSUES=false`.

Ngày 30/12/2026: deploy việc 6.1 (kho điều khoản ưa dùng), cả API và web.
- Commit `7c10780`. Image `api:7c10780` build 6 phút 53 giây; image `web:7c10780` build 1 phút 34 giây
  (hai bản build chạy song song).
- Có migration: job `legal-agent-migrate` với image mới lên 0008 → 0009 (bảng `preferred_clauses`),
  lần chạy `legal-agent-migrate-8trc6`. Chạy migration trước, rồi deploy API, rồi mới deploy web (trang
  "Kho điều khoản" gọi endpoint mới của API).
- Revision `legal-agent-api-00026-8k9` (vẫn `LCA_OPEN_ISSUES=true`) và `legal-agent-web-00019-wd6`.
- `demo smoke` đạt 9/9 bước.
- Kiểm thử thêm, chỉ đọc (mỗi vai trò đăng nhập một lần qua giao diện): `GET /preferred-clauses` 200
  với cả hai vai trò, kho rỗng. Trang `/preferred-clauses` mở được, thanh điều hướng có "Kho điều
  khoản". `/audit?group=kho_dieu_khoan` 200 (trưởng phòng), trang nhật ký có nhóm mới. Quyết định
  trong kết quả rà soát hợp đồng #9 có trường `preferred_clause`. Chuyên viên gọi duyệt → 403.
- Log hai revision mới chỉ có các cảnh báo 401/403 do `demo smoke` và lần kiểm thử trên gây ra.
- Không rà soát thử trên cloud (không gọi LLM). Lời dặn của bước đề xuất sửa có thêm quy tắc về điều
  khoản ưa dùng nên dấu vân tay đổi: lần rà soát bản sửa đầu tiên sau deploy sẽ rà soát toàn bộ hợp
  đồng.

Ngày 30/12/2026: deploy việc 6.2 (học từ quyết định: ghi chú áp dụng của checklist), cả API và web.
- Commit `253b4f5`. Image `api:253b4f5` build 6 phút 11 giây; image `web:253b4f5` build 1 phút 39 giây
  (hai bản build chạy song song).
- Có migration: job `legal-agent-migrate` với image mới lên 0009 → 0010 (bảng `item_notes`), lần chạy
  `legal-agent-migrate-vj8c9`. Chạy migration trước, rồi deploy API, rồi mới deploy web.
- Revision `legal-agent-api-00027-s6p` (vẫn `LCA_OPEN_ISSUES=true`) và `legal-agent-web-00020-mjk`.
- `demo smoke` đạt 9/9 bước.
- Kiểm thử thêm, chỉ đọc (mỗi vai trò đăng nhập qua giao diện; không in lý do từ chối hay câu ghi
  chú, chỉ in số đếm):
  - `GET /checklist-feedback` (trưởng phòng) 200: 90 item, 2 item có đề xuất bị từ chối, chưa item
    nào có ghi chú, 24 item không ghi chú được. Ví dụ DV-01: 1 từ chối kèm lý do, tỷ lệ chấp nhận
    chưa có ghi chú 0/1.
  - Chuyên viên gọi `GET /checklist-feedback` → 403; gọi viết / bỏ ghi chú → 403, không ghi gì.
  - `GET /item-notes` 200 với cả hai vai trò, chưa có ghi chú.
  - Trang `/checklist-notes` mở được với trưởng phòng; thanh điều hướng của trưởng phòng có "Ghi chú
    checklist", của chuyên viên thì không. Chuyên viên mở thẳng trang thì thấy "Không có quyền xem
    ghi chú checklist".
  - `/audit?group=ghi_chu_checklist` 200, trang nhật ký có nhóm mới.
- Log hai revision mới chỉ có các cảnh báo 401/403 do `demo smoke` và lần kiểm thử trên gây ra.
- Không rà soát thử trên cloud (không gọi LLM). Lời dặn của bước hỏi và bước đề xuất sửa có thêm phần
  về ghi chú nên dấu vân tay đổi: lần rà soát bản sửa đầu tiên sau deploy sẽ rà soát toàn bộ hợp
  đồng. Từ nay, mỗi lần thêm, sửa hay bỏ một ghi chú cũng vậy.

Ngày 30/12/2026: deploy việc 6.3 (quy ước văn phong: cách gọi các bên, đánh số khoản), chỉ API.
- Commit `ddf4e78`. Image `api:ddf4e78` build 7 phút 34 giây. Giao diện và OpenAPI không đổi nên web
  giữ revision `legal-agent-web-00020-mjk`.
- Không có migration (vẫn 0010).
- Revision `legal-agent-api-00028-c2j` (vẫn `LCA_OPEN_ISSUES=true`). `GET /health` sau khi khởi động:
  `reviews_ready: true`, bộ công cụ rà soát nạp trong 7,2 giây. Bộ công cụ đọc cả
  `data/knowledge/style.yaml`, nên nạp được nghĩa là file đó có trong image và đọc đúng.
- `demo smoke` đạt 9/9 bước.
- Log revision mới chỉ có 3 cảnh báo 401/403 do `demo smoke` gây ra.
- Không rà soát thử trên cloud (không gọi LLM), nên chưa thấy khối quy ước và bước chia dòng chạy trên
  cloud. Lời dặn của bước đề xuất sửa đổi, và quy ước của X vào dấu vân tay, nên lần rà soát bản sửa
  đầu tiên sau deploy sẽ rà soát toàn bộ hợp đồng. Đề xuất chèn đã lưu trên cloud được chia dòng khi
  trưởng phòng duyệt.

Ngày 30/12/2026: deploy việc 6.4 (soạn dự thảo từ mẫu của X), cả API và web.
- Commit `79c099d`. Image `api:79c099d` build 6 phút 30 giây; image `web:79c099d` build 1 phút 26 giây
  (hai bản build chạy song song). Image API có `data/knowledge/drafting.yaml` (cả thư mục
  `data/knowledge`) và 3 hợp đồng mẫu.
- Có migration: job `legal-agent-migrate` với image mới lên 0010 → 0011 (`origin = du_thao`, cột
  `draft`), lần chạy `legal-agent-migrate-tlmtx`. Chạy migration trước, rồi deploy API, rồi mới
  deploy web.
- Revision `legal-agent-api-00029-m8w` (vẫn `LCA_OPEN_ISSUES=true`) và `legal-agent-web-00021-c4d`.
  `GET /health`: `reviews_ready: true`, bộ công cụ rà soát nạp trong 7,2 giây.
- `demo smoke` đạt 9/9 bước.
- Kiểm thử thêm, không gọi LLM, không tạo dữ liệu (mỗi vai trò đăng nhập qua giao diện; chỉ in mã
  trạng thái và số đếm):
  - `GET /drafts/forms` 200 với cả hai vai trò: 3 phiếu, MAU-DV 17 thông tin (3 bắt buộc) / 39 ô
    trống, MAU-MB 16 (3) / 36, MAU-LD 21 (4) / 24, khớp số đo trên máy; `intake_enabled: true`.
    Kho điều khoản ưa dùng trên cloud chưa có điều khoản nào đã duyệt nên chưa có điều khoản để chọn.
  - Trang `/drafts` 200 với cả hai vai trò.
  - `POST /drafts` phiếu trống → 422 "Còn thiếu…" (bước hỏi lại); loại hợp đồng không có mẫu → 422.
    Danh sách vẫn 10 hợp đồng.
- Log hai revision mới chỉ có các cảnh báo 401/403 do `demo smoke` và 4 lần 422 do lần kiểm thử trên.
- Chưa soạn dự thảo thật trên cloud (sẽ thêm một hợp đồng vào dữ liệu demo), chưa thử đọc mô tả bằng
  LLM (tốn tiền API).

Ngày 30/12/2026: deploy việc 6.5 (bộ nhớ tổ chức, quản lý kho điều khoản, soạn tiếp dự thảo), cả
API và web.
- Commit `27591f8`. Image `api:27591f8` build 6 phút 40 giây; image `web:27591f8` build 1 phút 30 giây
  (hai bản build chạy song song).
- Có migration: job `legal-agent-migrate` với image mới lên 0011 → 0012 (`replaces_id`,
  `merged_into_id` của kho điều khoản), lần chạy `legal-agent-migrate-jz2hs`. Chạy migration trước,
  rồi deploy API, rồi mới deploy web.
- Revision `legal-agent-api-00030-n7c` (vẫn `LCA_OPEN_ISSUES=true`) và `legal-agent-web-00022-m6z`.
  `GET /health`: `reviews_ready: true`, bộ công cụ rà soát nạp trong 7,0 giây.
- `demo smoke` đạt 9/9 bước.
- Kiểm thử thêm, không gọi LLM, không tạo dữ liệu (mỗi vai trò đăng nhập qua giao diện; chỉ in mã
  trạng thái và số đếm):
  - `GET /style` 200 và `GET /clause-types` 200 với cả hai vai trò: 34 loại điều khoản (dịch vụ 23,
    lao động 19, mua bán hàng hóa 22).
  - `GET /preferred-clauses` 200 khi lọc theo trạng thái, khi không lọc, và khi tìm không dấu
    (`q=cham dut`). Kho trên cloud chưa có điều khoản nào nên đều 0.
  - `GET /preferred-clauses/similar`: trưởng phòng 200 (0 cặp), chuyên viên 403.
  - Sửa / gộp một mã không có: chuyên viên 403, trưởng phòng 404.
  - Soạn tiếp hợp đồng #8 (bản tải lên, không phải dự thảo): chuyên viên (chủ hợp đồng) 409,
    trưởng phòng 403. Soạn tiếp mã không có: 404. Vẫn 10 hợp đồng, số phiên bản không đổi, 0 dự
    thảo từ mẫu.
  - Các trang `/memory`, `/preferred-clauses?status=tat_ca&q=…`, `/drafts?soan_tiep=8`, `/contracts`
    đều 200 với cả hai vai trò.
- Log hai revision mới chỉ có các cảnh báo 401/403 do `demo smoke` và các mã 403/404/409 do lần kiểm
  thử trên. Có thêm 4 lần 422 do script kiểm thử gửi nhầm `status=tat_ca` cho API: "Tất cả" chỉ có ở
  giao diện, giao diện không gửi `status` khi chọn tất cả.
- Chưa sửa / gộp điều khoản và chưa soạn tiếp dự thảo thật trên cloud: kho và dự thảo trên cloud
  đang trống.

Ngày 30/12/2026: deploy việc 7.3 (hợp đồng dài, bản scan mờ, trạng thái trống trên giao diện), cả API
và web.
- Commit `5daf4a3`. Image `api:5daf4a3` build 6 phút 27 giây; image `web:5daf4a3` build 1 phút 37 giây
  (hai bản build chạy song song).
- Có migration: job `legal-agent-migrate` với image mới lên 0012 → 0013 (`review_runs.heartbeat_at`,
  nhịp tim của lần rà soát), lần chạy `legal-agent-migrate-bcmpr`. Chạy migration trước, rồi deploy
  API, rồi mới deploy web.
- Revision `legal-agent-api-00031-w94` (vẫn `LCA_OPEN_ISSUES=true`, timeout 900 giây, CPU luôn được
  cấp) và `legal-agent-web-00023-zps`. `GET /health`: `reviews_ready: true`, bộ công cụ rà soát nạp
  trong 7,2 giây.
- `demo smoke` đạt 9/9 bước.
- Kiểm thử thêm, không gọi LLM, không tạo dữ liệu (mỗi vai trò đăng nhập qua giao diện; chỉ in mã
  trạng thái và số đếm):
  - `/contracts/999999` và `/contracts/999999/compare?phien_ban=2` hiện "Không tìm thấy hợp đồng" kèm
    nút "Về danh sách hợp đồng" với cả hai vai trò. Mã trả về là 200 chứ không phải 404: nhóm trang
    có `loading.tsx` nên Next.js gửi trang từng phần trước khi biết hợp đồng không có (API vẫn 404).
  - 10 trang hợp đồng đều 200; không hợp đồng nào có khung "Lưu ý khi đọc file" (dữ liệu demo không có
    bản scan mờ); cả 10 đều dưới 25 Điều + phụ lục nên báo "2–3 phút" như trước.
  - `/audit?group=kho_dieu_khoan` và `?group=ghi_chu_checklist` (trưởng phòng) hiện câu trống theo
    nhóm; nhóm hợp đồng và "Tất cả" có dữ liệu.
  - `/memory` có gợi ý cách đưa điều khoản vào kho (kho trên cloud đang trống). Vẫn 10 hợp đồng.
- Log hai revision mới chỉ có các cảnh báo 401/403 do `demo smoke` và 404 do lần kiểm thử trên.
- Chưa tải hợp đồng dài và bản scan mờ lên cloud, chưa rà soát hợp đồng dài trên cloud (tốn tiền API):
  thời gian 6–9 phút vẫn là ước lượng.

Ngày 30/12/2026: deploy lại API sau việc 7.4 (tài liệu), chỉ API.
- Commit `4b54f71`. Thay đổi chạy được duy nhất: câu nhật ký khi lần rà soát bị kẹt ghi "chạy quá 60
  phút" thay cho "15 phút" (quy tắc mới từ việc 7.3). Giao diện chỉ đổi chú thích trong code nên giữ
  revision `legal-agent-web-00023-zps`. Không có migration.
- Image `api:4b54f71` build 5 phút 55 giây. Revision `legal-agent-api-00032-77x`. `GET /health`:
  `reviews_ready: true`, sẵn sàng sau 44,9 giây.
- `demo smoke` đạt 9/9 bước. Log revision mới chỉ có các cảnh báo 401/403 do `demo smoke`.

**Kho điều khoản mẫu trên Qdrant Cloud** (nạp lại khi sửa hợp đồng mẫu): đặt `LCA_QDRANT_URL`,
`LCA_QDRANT_API_KEY` theo `backend/secrets/qdrant-cloud.env` cho riêng lệnh
`legal-agent index templates`. Không ghi vào `backend/.env` — trên máy vẫn dùng Qdrant trong Docker.

**Tài khoản trên Cloud SQL** — qua Cloud SQL Auth Proxy, từ máy (mật khẩu không vào log của Google):

```powershell
gcloud components install cloud-sql-proxy        # một lần
cloud-sql-proxy --gcloud-auth --address 127.0.0.1 --port 5433 legal-contract-agent:asia-southeast1:legal-agent-db
# cửa sổ khác: LCA_DATABASE_URL = địa chỉ trong secret lca-database-url, đổi host thành 127.0.0.1:5433
legal-agent users list
```

Hai tài khoản mẫu trên cloud tạo ngày 30/11/2026, mật khẩu ở `backend/secrets/demo-accounts-cloud.txt`
(khác mật khẩu bản trên máy).

## Số đo

### Giao diện trên Cloud Run (08/12/2026)

Revision `legal-agent-web-00001`, API `legal-agent-api-00005` (image `7c0d410`). Chạy thử trọn luồng
**qua giao diện** bằng script và Chrome không giao diện, hợp đồng thử HD-DV-01:

| Bước | Kết quả |
|---|---|
| Build image giao diện trên Cloud Build | 1 phút 9 giây; image 381 MB |
| Mở `/contracts` chưa đăng nhập | Chuyển tới `/login`; font, CSS, JS tải đủ, không request lỗi |
| Đăng nhập chuyên viên / trưởng phòng | 200, cookie phiên đặt trên tên miền giao diện |
| Chuyên viên mở `/users` | Trang "Không có quyền"; `/api/users` → 403 |
| Upload `.docx` qua `/api/contracts` | 201 trong 0,6 giây; tải lại file gốc khớp từng byte |
| Rà soát qua `/api/…/reviews` (SSE) | 164 giây, 8 đề xuất, 0,027 USD. Sự kiện tới **ngay từng bước** (ping mỗi 15 giây), phản hồi không bị nén (`Cache-Control: no-cache, no-transform`) |
| Quyết định | Chuyên viên chấp nhận → 201; trưởng phòng quyết định thay → 403; trưởng phòng xem quyết định → 200 |
| Đăng xuất | 204; gọi lại `/api/auth/me` → 401 |
| Chặn đăng nhập sai theo IP, qua giao diện | 20 lần sai → lần 21 trả 429. Gọi thẳng API từ cùng máy cũng 429 (giao diện báo đúng IP thật, không phải IP của giao diện). Tự điền `X-Forwarded-For`, `x-lca-client-ip`, mã giả — qua giao diện hay gọi thẳng — vẫn 429 |

Sau bài thử, API được khởi động lại (revision mới) để xóa bộ đếm IP trong bộ nhớ.

### Bản đầy đủ (việc 2.7, 30/11–01/12/2026)

Chạy thử trọn luồng trên Cloud Run bằng hợp đồng thử HD-DV-01 (PDF có chữ, 23 Điều), Claude Haiku 5.5:

| Bước | Kết quả |
|---|---|
| Build image (Cloud Build) | 6 phút 38 giây; image 2,42 GB |
| Job migration (0001 → 0003) | 75 giây |
| Deploy / cập nhật revision | ~34 giây |
| Đăng nhập, upload (đọc 21 Điều, nhận ra X là Bên A) | ~1 giây mỗi bước |
| **Một lần rà soát** | **150 giây**: plan 83 giây, tóm tắt 13, hỏi LLM 41, đề xuất sửa 13 — 7 rủi ro, 4 cần xem xét, 6 đoạn sửa riêng, 0 lỗi |
| Chấp nhận đề xuất / trưởng phòng quyết định thay | 201 / **403** (đúng) |
| Tải lại file gốc từ Cloud Storage | Khớp từng byte |
| RAM đỉnh sau lần rà soát | 2.240 MB — 4 GiB đủ |

**Máy mới bật — vì sao cần "CPU luôn được cấp":**

| | CPU chỉ cấp khi có request (mặc định) | CPU luôn được cấp |
|---|---|---|
| `/health` đầu tiên trả lời | ~1 giây | 2 giây |
| Nạp mô hình (luồng nền) | **292,8 giây** | **48,5 giây** |
| Sẵn sàng rà soát kể từ lúc máy bật | ~296 giây | **52 giây** |

Mặc định Cloud Run chỉ cấp CPU khi đang xử lý request. Mô hình nạp ở luồng nền (để đăng nhập không
phải chờ — [review-api.md](review-api.md)), nên giữa các request gần như không chạy được. Bật CPU
luôn được cấp thì luồng nền chạy bình thường; lần rà soát bị ngắt kết nối giữa chừng cũng chạy nốt
với đủ CPU. Đổi lại Cloud Run tính CPU cho cả thời gian máy còn bật (máy tự tắt sau ~15 phút không
dùng).

**Bước plan chậm trên 1 vCPU** (83 giây so với 9 giây trên máy phát triển): bước này nhúng từng đoạn
của hợp đồng. Cả lần rà soát vẫn trong timeout 15 phút; nếu cần nhanh hơn thì tăng lên 2 vCPU.

**Hợp đồng dài (việc 7.3):** hợp đồng 31 Điều + 8 phụ lục ước lượng 6–9 phút, vẫn dưới timeout. Không
tăng timeout: timeout chỉ cắt kết nối xem tiến độ, còn lần rà soát chạy nốt vì CPU luôn được cấp, và
có nhịp tim mỗi phút nên không bị coi là kẹt (chỉ khi mất nhịp tim 5 phút, hoặc chạy quá 60 phút —
[review-api.md](review-api.md)). Khi kết nối bị cắt, giao diện báo lần rà soát vẫn chạy tiếp, và trang
hợp đồng tự làm mới khi lần rà soát mới nhất còn "đang chạy".

**Giới hạn đăng nhập theo IP đã kiểm trên Cloud Run:** 20 lần sai → lần 21 trả 429; gửi kèm tiêu đề
giả `X-Forwarded-For: 1.2.3.4` vẫn 429 — Cloud Run thêm IP thật vào cuối tiêu đề, `LCA_TRUSTED_PROXY_HOPS=1`
lấy đúng IP đó. Sau bài thử đã tạo revision mới để xóa bộ đếm.

Dữ liệu thử còn trên Cloud SQL: hợp đồng thử HD-DV-01, một lần rà soát, một quyết định, khoảng 20 dòng
nhật ký "đăng nhập sai" của bài thử giới hạn IP.

### Bản thử đầu (việc 2.0, 23/11/2026)

| Chỉ số | Cloud Run (1 vCPU, 4 GiB) | Máy phát triển |
|---|---|---|
| Kích thước image (nén) | 2,4 GB | — |
| Thời gian build trên Cloud Build | 6 phút 34 giây | — |
| Nạp mô hình khi khởi động (chặn request, có startup CPU boost) | 30,2 giây | 25,2 giây |
| RAM đỉnh sau khi nạp mô hình | 2.009 MB | — |
| Nhúng một câu (mô hình đã nạp) | 0,6–0,85 giây | 0,22 giây |
| Lần gọi nguội (máy đã tắt) | 43,8 giây | — |
| Máy tự tắt khi không ai gọi | sau ~15 phút | — |

## Việc để sau

- Service account riêng cho Cloud Build.
- Xóa bớt image cũ trong Artifact Registry (mỗi bản API ~2,4 GB).
- API vẫn công khai (Swagger, script). Khi không cần nữa: chuyển API sang chỉ nhận request có xác thực
  của Google (IAM) và để giao diện gọi bằng token của service account `legal-agent-web`.
- Gói miễn phí của Qdrant Cloud có thể bị tạm dừng khi lâu không dùng — kiểm tra trên trang Qdrant
  trước buổi demo.
- Tài khoản Google Cloud dùng thử hết hạn 21/01/2027 ([sprint-plan.md](sprint-plan.md), mục rủi ro).
- Khóa phiên bản thư viện cho image (file khóa, vd `uv.lock` hoặc `pip-compile`): hiện mỗi lần build
  lấy bản mới nhất trong khoảng của `pyproject.toml`, nên image trên cloud có thể chạy bản khác với
  bản đã chạy test trên máy.
