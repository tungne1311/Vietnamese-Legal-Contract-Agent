# Triển khai backend trên Google Cloud

Quyết định 23/11/2026 (xem [sprint-plan.md](sprint-plan.md), quyết định 6): backend FastAPI chạy trên
**Cloud Run**, cùng project với Document AI. Tài liệu này ghi những gì đã tạo, cách build và
deploy lại, và các số đo.

## Đã tạo (việc 2.0, 23/11/2026)

Project `legal-contract-agent`, vùng `asia-southeast1` (Singapore).

| Tài nguyên | Tên | Ghi chú |
|---|---|---|
| API đã bật | Cloud Run, Cloud Build, Artifact Registry | Document AI bật từ trước |
| Kho image | `legal-agent` (Artifact Registry, Docker) | |
| Service account chạy API | `legal-agent-api@legal-contract-agent.iam.gserviceaccount.com` | **Chưa có quyền nào**; cấp dần khi thêm Cloud SQL, Cloud Storage, Secret Manager (việc 2.7) |
| Dịch vụ Cloud Run | `legal-agent-api` | 1 vCPU, 4 GiB, tối thiểu 0 / tối đa 1 instance, timeout 15 phút, startup CPU boost, **không công khai** |

Việc cần làm sau (Sprint 4, bảo mật): tài khoản build mặc định
`<số project>-compute@developer.gserviceaccount.com` đang có quyền `Editor` trên cả project — nên
dùng service account riêng cho Cloud Build với quyền tối thiểu.

## Build và deploy

### Image chứa gì (cập nhật 30/11/2026, việc 2.7)

Build từ **thư mục gốc repo** ([backend/Dockerfile](../backend/Dockerfile),
[cloudbuild.yaml](../cloudbuild.yaml)), vì image cần cả mã nguồn lẫn dữ liệu cho bộ công cụ rà soát.
[`.dockerignore`](../.dockerignore) và [`.gcloudignore`](../.gcloudignore) là danh sách **cho phép**:
loại mọi thứ, chỉ mở đúng những gì cần.

| Trong image | Vì sao |
|---|---|
| `backend/src`, `backend/pyproject.toml`, `backend/migrations` | Mã nguồn; `alembic upgrade head` chạy được bằng chính image |
| Mô hình embedding (~2,3 GB) | Tải lúc build, máy mới bật không phải tải lại |
| `data/knowledge` | Taxonomy, checklist 88 câu, danh mục văn bản luật |
| `data/contracts/templates`, `data/contracts/test` | Bộ xếp loại Điều học từ các Điều đã gắn nhãn |
| `data/processed/legal/*.json` (10 văn bản) | Nguyên văn căn cứ luật |
| `data/processed/contracts/embeddings` | Vector các Điều mẫu — khỏi nhúng lại vài phút mỗi lần máy bật |

**Không bao giờ** có trong image: `data/private` (hợp đồng thật, file upload), `data/contracts/real`
(nhãn hợp đồng thật), `.env`, `backend/secrets`, mô hình trên máy, `node_modules`, test.
`tests/test_deploy.py` đỏ nếu ai đó mở cửa cho các đường dẫn này.

Đã kiểm (30/11/2026): Cloud Build tải lên 137 file, Docker nhận đúng các file đó; dựng bộ công cụ rà
soát chỉ từ dữ liệu trong image mất 0,6 giây, không phải nhúng lại câu nào; 144/144 căn cứ luật
trong checklist trích được nguyên văn.

Xem trước chính xác file nào được tải lên Cloud Build:

```powershell
gcloud meta list-files-for-upload .     # ở thư mục gốc repo
```

### Build và deploy

Build trên Cloud Build (không cần Docker trên máy), rồi deploy:

```powershell
$P = "legal-contract-agent"
$TAG = "<phiên bản>"
gcloud builds submit . --config cloudbuild.yaml --substitutions=_TAG=$TAG --project $P
$IMG = "asia-southeast1-docker.pkg.dev/$P/legal-agent/api:$TAG"
gcloud run deploy legal-agent-api --image $IMG --region asia-southeast1 `
  --service-account legal-agent-api@$P.iam.gserviceaccount.com `
  --cpu 1 --memory 4Gi --min-instances 0 --max-instances 1 --timeout 900 `
  --cpu-boost --execution-environment gen2 --no-allow-unauthenticated --project $P
```

Dịch vụ không công khai: gọi kèm token của tài khoản Google đang đăng nhập.

```powershell
$URL = "https://legal-agent-api-731357655986.asia-southeast1.run.app"
curl.exe -H "Authorization: Bearer $(gcloud auth print-identity-token)" "$URL/health"
```

Hoặc mở cổng trên máy rồi dùng trình duyệt (Swagger ở `/docs`):
`gcloud run services proxy legal-agent-api --region asia-southeast1 --project legal-contract-agent`.

## Số đo (việc 2.0, 23/11/2026)

| Chỉ số | Cloud Run (1 vCPU, 4 GiB) | Máy phát triển |
|---|---|---|
| Kích thước image (nén) | 2,4 GB | — |
| Thời gian build trên Cloud Build | 6 phút 34 giây | — |
| Deploy bản đầu (tạo revision, nhập image) | ~2,5 phút | — |
| Nạp mô hình khi khởi động | 30,2 giây | 25,2 giây |
| RAM đỉnh sau khi nạp mô hình | **2.009 MB** | — |
| Nhúng một câu (mô hình đã nạp) | 0,6–0,85 giây | 0,22 giây |
| Gọi `/health` khi máy đang chạy | 0,3 giây | — |
| Máy tự tắt khi không ai gọi | sau ~15 phút | — |
| **Lần gọi nguội** (máy đã tắt, phải khởi động lại) | **43,8 giây** = ~8 giây bật container + 36 giây nạp mô hình | — |
| Gọi không có token | HTTP 403 (đúng) | — |

Đánh giá:

- **4 GiB đủ**: RAM đỉnh ~2 GB lúc chỉ nạp mô hình. Giữ 4 GiB cho tới khi đo được một lần rà soát
  thật (việc 2.4) — đọc hợp đồng, LangGraph, nhúng từng đoạn sẽ dùng thêm RAM. 2 GiB thì quá sát.
- **Cập nhật việc 2.4:** mô hình giờ nạp ở luồng nền — đăng nhập, upload trả lời ngay khi máy vừa
  bật; chỉ rà soát chờ mô hình (sự kiện `nap_mo_hinh`). Image phải thêm dữ liệu cho bộ công cụ rà
  soát — xem [review-api.md](review-api.md), mục "Việc cho 2.7".
- **Lần gọi nguội mất ~44 giây**, gần như toàn bộ là nạp mô hình. Hướng xử lý: (1) nạp mô hình
  chạy song song sau khi máy đã nhận request, để đăng nhập, xem danh sách hợp đồng trả lời ngay,
  chỉ bước rà soát phải chờ mô hình — làm ở việc 2.4; (2) trước buổi demo gọi trước một lần, hoặc
  đặt tối thiểu 1 instance trong thời gian demo.
- **Nhúng chậm hơn máy phát triển ~3 lần** vì chỉ có 1 vCPU. Bước nhận chủ đề theo từng đoạn nhúng
  mọi đoạn của hợp đồng, nên cần đo thời gian một lần rà soát thật ở việc 2.4; nếu quá chậm thì
  tăng lên 2 vCPU.
