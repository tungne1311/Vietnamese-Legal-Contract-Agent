"""Upload hợp đồng (việc 2.3) — docs/upload.md.

Không gọi Google: OCR giả, lưu file vào thư mục tạm. Test có PostgreSQL dùng database tạm
(conftest.pg_engine); không có server thì tự bỏ qua.
"""

import hashlib
import io
import uuid
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import pypdfium2 as pdfium
import pytest
from docx_factory import docx_bytes
from fake_retrieval import FakeEmbedder
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update
from sqlmodel import Session, col, select

from legal_agent import auth, uploads
from legal_agent.api.main import create_app
from legal_agent.api.security import SERVER_ERROR
from legal_agent.config import Settings
from legal_agent.contract_reader import OcrText, ScannedDocumentError
from legal_agent.contract_reader.ocr import OcrError
from legal_agent.db.models import AuditLog, Contract, ContractVersion, Finding, ReviewRun
from legal_agent.storage import GcsStorage, LocalStorage, StorageError, new_contract_key

CONTRACT_LINES = [
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM",
    "Độc lập - Tự do - Hạnh phúc",
    "HỢP ĐỒNG MUA BÁN HÀNG HÓA",
    "Số: 01/2026/HĐMB",
    "BÊN A: CÔNG TY TNHH X LOGISTICS",
    "Mã số thuế: 0100000001",
    "BÊN B: CÔNG TY CỔ PHẦN BÌNH AN",
    "Mã số thuế: 0312345678",
    "Hai bên thỏa thuận như sau:",
    "Điều 1. Hàng hóa",
    "1.1. Bên B bán cho Bên A 100 tấn gạo.",
    "Điều 2. Giá và thanh toán",
    "2.1. Giá 1.000.000.000 đồng.",
    "2.2. Bên A thanh toán trong 30 ngày.",
]
DOCX_DATA = docx_bytes(CONTRACT_LINES)
FILE_NAME = "Hợp đồng Bình An.docx"
PASSWORD = "mat-khau-du-dai-123"


def blank_pdf(pages: int = 1) -> bytes:
    """PDF không có chữ — giống bản scan."""
    pdf = pdfium.PdfDocument.new()
    for _ in range(pages):
        pdf.new_page(595, 842)
    buffer = io.BytesIO()
    pdf.save(buffer)
    pdf.close()
    return buffer.getvalue()


class FakeOcr:
    """OCR giả: trả lại chữ của hợp đồng mẫu; đếm số lần bị gọi (= số lần gửi ra ngoài)."""

    def __init__(self) -> None:
        self.calls = 0
        self.fail = False

    def read(self, path: Path) -> OcrText:
        self.calls += 1
        if self.fail:
            raise OcrError("upload.pdf: Document AI báo lỗi: hết hạn mức")
        return OcrText(CONTRACT_LINES)


# --- Không cần PostgreSQL ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Hợp đồng.docx", "Hợp đồng.docx"),
        ("..\\..\\windows\\evil.docx", "evil.docx"),  # bỏ phần đường dẫn
        ("/etc/passwd.pdf", "passwd.pdf"),
        ("C:evil.pdf", "C_evil.pdf"),  # ký tự cấm trên Windows
        ("a\x00b\nc.pdf", "abc.pdf"),  # ký tự điều khiển
        ("", "hop-dong"),
        (None, "hop-dong"),
    ],
)
def test_clean_file_name(raw: str | None, expected: str) -> None:
    assert uploads.clean_file_name(raw) == expected


def test_clean_file_name_keeps_extension_when_truncating() -> None:
    name = uploads.clean_file_name("a" * 500 + ".docx")
    assert len(name) == uploads.MAX_FILE_NAME_LENGTH and name.endswith(".docx")


def test_check_upload_accepts_real_docx_and_pdf() -> None:
    assert uploads.check_upload("hd.docx", DOCX_DATA) == uploads.DOCX
    assert uploads.check_upload("HD.PDF", blank_pdf()) == uploads.PDF


def _zip_without_document() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("hello.txt", "không phải Word")
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("name", "data", "reason"),
    [
        ("hd.docx", b"", "rong"),
        ("hd.doc", b"\xd0\xcf\x11\xe0 word cu", "dinh_dang"),
        ("hd.pdf", b"<html>khong phai pdf</html>", "dinh_dang"),
        ("hd.docx", b"%PDF-1.7 doi duoi", "dinh_dang"),
        ("hd.docx", _zip_without_document(), "dinh_dang"),
        ("hd.txt", b"van ban", "dinh_dang"),
        ("hd.exe", b"MZ", "dinh_dang"),
    ],
)
def test_check_upload_rejects(name: str, data: bytes, reason: str) -> None:
    with pytest.raises(uploads.UploadRejected) as exc:
        uploads.check_upload(name, data)
    assert exc.value.reason == reason


def test_check_upload_rejects_too_large_and_zip_bomb(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(uploads.UploadRejected) as exc:
        uploads.check_upload("hd.pdf", b"%PDF-" + b"0" * uploads.MAX_UPLOAD_BYTES)
    assert exc.value.reason == "qua_lon"
    # .docx giải nén ra lớn bất thường (hạ ngưỡng để không phải tạo file 200 MB)
    monkeypatch.setattr(uploads, "MAX_DOCX_UNCOMPRESSED_BYTES", 1000)
    with pytest.raises(uploads.UploadRejected) as exc:
        uploads.check_upload("hd.docx", DOCX_DATA)
    assert exc.value.reason == "hong"


def test_parse_upload_never_calls_ocr_without_it() -> None:
    parsed = uploads.parse_upload(DOCX_DATA, uploads.DOCX, FILE_NAME, Settings())
    assert parsed.source == FILE_NAME and parsed.source_format == "docx"
    assert [a.number for a in parsed.articles] == ["1", "2"] and parsed.x_party == "A"
    with pytest.raises(ScannedDocumentError):
        uploads.parse_upload(blank_pdf(), uploads.PDF, "scan.pdf", Settings())
    ocr = FakeOcr()
    scanned = uploads.parse_upload(blank_pdf(), uploads.PDF, "scan.pdf", Settings(), ocr=ocr)
    assert scanned.source_format == "ocr" and ocr.calls == 1


def test_contract_title() -> None:
    parsed = uploads.parse_upload(DOCX_DATA, uploads.DOCX, FILE_NAME, Settings())
    assert uploads.contract_title("  Tên  tự đặt ", parsed, FILE_NAME) == "Tên tự đặt"
    assert uploads.contract_title(None, parsed, FILE_NAME) == (
        "HỢP ĐỒNG MUA BÁN HÀNG HÓA số 01/2026/HĐMB"
    )
    assert uploads.contract_title("", None, "Hợp đồng ABC.pdf") == "Hợp đồng ABC"


def test_local_storage(tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path)
    key = new_contract_key("docx")
    assert key.startswith("contracts/") and key.endswith(".docx")
    storage.save(key, b"abc", "application/octet-stream")
    assert storage.load(key) == b"abc"
    with pytest.raises(StorageError):  # không ghi đè
        storage.save(key, b"khac", "application/octet-stream")
    storage.delete(key)
    storage.delete(key)  # xóa lần nữa không lỗi
    with pytest.raises(StorageError):
        storage.load(key)
    for bad in (
        "../ngoai.pdf",
        "contracts/../../ngoai.pdf",
        "/tuyet-doi.pdf",
        "C:/x.pdf",
        "a.pdf/",
    ):
        with pytest.raises(StorageError):
            storage.save(bad, b"x", "application/pdf")
    assert [p.name for p in tmp_path.rglob("*") if p.is_file()] == []


def test_gcs_storage_never_overwrites() -> None:
    calls: list[tuple] = []

    class NotFound(Exception):
        pass

    class Blob:
        def __init__(self, name: str) -> None:
            self.name = name

        def upload_from_string(self, data, content_type, if_generation_match):
            calls.append(("upload", self.name, data, content_type, if_generation_match))

        def download_as_bytes(self):
            return b"noi dung"

        def delete(self):
            raise NotFound()

    class Bucket:
        def blob(self, name: str) -> Blob:
            return Blob(name)

    class Client:
        def bucket(self, name: str) -> Bucket:
            assert name == "legal-agent-contracts"
            return Bucket()

    storage = GcsStorage("legal-agent-contracts", client=Client())
    storage.save("contracts/abc.pdf", b"x", "application/pdf")
    assert calls == [("upload", "contracts/abc.pdf", b"x", "application/pdf", 0)]
    assert storage.load("contracts/abc.pdf") == b"noi dung"
    storage.delete("contracts/abc.pdf")  # NotFound → bỏ qua


# --- Có PostgreSQL ---------------------------------------------------------------------

SETTINGS = Settings(session_cookie_secure=False, ocr_max_pages=3, docai_location="us")


def _token(client: TestClient, engine: Engine, role: str = "chuyen_vien") -> str:
    email = f"{role}-{uuid.uuid4().hex[:8]}@x.example"
    with Session(engine) as session:
        auth.create_user(session, email=email, full_name="Người thử", role=role, password=PASSWORD)
        session.commit()
    response = client.post("/auth/token", data={"username": email, "password": PASSWORD})
    return response.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _upload(client: TestClient, token: str, name: str, data: bytes, **form: str):
    return client.post(
        "/contracts", headers=_auth(token), files={"file": (name, data)}, data=form or None
    )


class Env:
    def __init__(self, client: TestClient, engine: Engine, storage_dir: Path, ocr: FakeOcr):
        self.client = client
        self.engine = engine
        self.storage_dir = storage_dir
        self.ocr = ocr
        self.ocr_enabled = True

    def stored_files(self) -> list[Path]:
        return [p for p in self.storage_dir.rglob("*") if p.is_file()]

    def audit(self, contract_id: int) -> list[AuditLog]:
        with Session(self.engine) as session:
            return list(
                session.exec(
                    select(AuditLog)
                    .where(AuditLog.entity_type == "contract", AuditLog.entity_id == contract_id)
                    .order_by(col(AuditLog.id))
                ).all()
            )


@pytest.fixture
def env(pg_engine: Engine, tmp_path: Path) -> Iterator[Env]:
    ocr = FakeOcr()
    holder: dict[str, Env] = {}
    app = create_app(
        FakeEmbedder,
        settings=SETTINGS,
        engine=pg_engine,
        storage=LocalStorage(tmp_path),
        ocr_factory=lambda: ocr if holder["env"].ocr_enabled else None,
    )
    with TestClient(app) as client:
        holder["env"] = Env(client, pg_engine, tmp_path, ocr)
        yield holder["env"]


def test_upload_docx_is_read_and_stored(env: Env) -> None:
    token = _token(env.client, env.engine)
    response = _upload(env.client, token, FILE_NAME, DOCX_DATA)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["title"] == "HỢP ĐỒNG MUA BÁN HÀNG HÓA số 01/2026/HĐMB"
    assert body["status"] == "dang_ra_soat"
    [version] = body["versions"]
    assert version | {"created_at": None} == {
        "version_no": 1,
        "origin": "upload",
        "file_name": FILE_NAME,
        "mime_type": uploads.DOCX_MIME,
        "size_bytes": len(DOCX_DATA),
        "read_status": "da_doc",
        "source_format": "docx",
        "read_error": None,
        "ocr_notice": None,
        "uploaded_by": version["uploaded_by"],
        "ocr_consent_at": None,
        "created_at": None,
        "parsed_title": "HỢP ĐỒNG MUA BÁN HÀNG HÓA",
        "article_count": 2,
        "x_party": "A",
        "warnings": [],
        "parent_version_no": None,
        "applied_changes": None,
        "review_base_version_no": None,  # bản đầu tiên: rà soát toàn bộ
        "draft": None,  # chỉ có ở dự thảo soạn từ mẫu (việc 6.4)
    }
    assert env.ocr.calls == 0

    # File gốc được lưu nguyên vẹn, dưới tên do server sinh (không phải tên người dùng gửi)
    [stored] = env.stored_files()
    assert stored.read_bytes() == DOCX_DATA and stored.suffix == ".docx"
    assert "Bình An" not in str(stored)
    with Session(env.engine) as session:
        row = session.exec(
            select(ContractVersion).where(ContractVersion.contract_id == body["id"])
        ).one()
    assert row.sha256 == hashlib.sha256(DOCX_DATA).hexdigest()

    contract_id = body["id"]
    content = env.client.get(f"/contracts/{contract_id}/versions/1/content", headers=_auth(token))
    assert [a["number"] for a in content.json()["articles"]] == ["1", "2"]
    download = env.client.get(f"/contracts/{contract_id}/versions/1/file", headers=_auth(token))
    assert download.content == DOCX_DATA
    assert download.headers["content-type"] == uploads.DOCX_MIME
    assert quote(FILE_NAME) in download.headers["content-disposition"]

    # Nhật ký không có tên file, tiêu đề hay nội dung hợp đồng
    [log] = env.audit(contract_id)
    assert log.action == "upload" and log.details["read_status"] == "da_doc"
    assert "Bình An" not in repr(log.details) and "HỢP ĐỒNG" not in repr(log.details)


def test_title_from_form(env: Env) -> None:
    token = _token(env.client, env.engine)
    response = _upload(env.client, token, FILE_NAME, DOCX_DATA, title="HĐ gạo quý 1")
    assert response.json()["title"] == "HĐ gạo quý 1"


def test_scan_waits_for_consent_then_ocr(env: Env) -> None:
    token = _token(env.client, env.engine)
    response = _upload(env.client, token, "scan.pdf", blank_pdf(2))
    assert response.status_code == 201, response.text
    contract_id = response.json()["id"]
    [version] = response.json()["versions"]
    assert version["read_status"] == "can_dong_y_ocr"
    assert "Google Document AI" in version["ocr_notice"] and "'us'" in version["ocr_notice"]
    assert response.json()["title"] == "scan"
    assert env.ocr.calls == 0  # chưa đồng ý thì chưa gửi gì đi
    content_url = f"/contracts/{contract_id}/versions/1/content"
    assert env.client.get(content_url, headers=_auth(token)).status_code == 409

    ocr_url = f"/contracts/{contract_id}/versions/1/ocr"
    done = env.client.post(ocr_url, headers=_auth(token))
    assert done.status_code == 200, done.text
    assert done.json()["read_status"] == "da_doc" and done.json()["source_format"] == "ocr"
    assert done.json()["ocr_consent_at"] is not None and done.json()["article_count"] == 2
    assert env.ocr.calls == 1
    assert env.client.get(content_url, headers=_auth(token)).status_code == 200

    again = env.client.post(ocr_url, headers=_auth(token))
    assert again.status_code == 409 and env.ocr.calls == 1  # không gửi lần hai
    # đọc xong: tên hợp đồng lấy theo tiêu đề trong file thay cho tên file
    detail = env.client.get(f"/contracts/{contract_id}", headers=_auth(token)).json()
    assert detail["title"] == "HỢP ĐỒNG MUA BÁN HÀNG HÓA số 01/2026/HĐMB"

    logs = env.audit(contract_id)
    assert [log.action for log in logs] == ["upload", "dong_y_ocr", "doc_ocr"]
    assert logs[1].details == {"version_no": 1, "so_trang": 2, "gui_toi": "Google Document AI (us)"}


def test_scan_keeps_the_title_the_user_gave(env: Env) -> None:
    token = _token(env.client, env.engine)
    response = _upload(env.client, token, "scan.pdf", blank_pdf(1), title="HĐ gạo bản scan")
    contract_id = response.json()["id"]
    assert env.client.post(
        f"/contracts/{contract_id}/versions/1/ocr", headers=_auth(token)
    ).is_success
    detail = env.client.get(f"/contracts/{contract_id}", headers=_auth(token)).json()
    assert detail["title"] == "HĐ gạo bản scan"


def test_ocr_not_configured(env: Env) -> None:
    token = _token(env.client, env.engine)
    contract_id = _upload(env.client, token, "scan.pdf", blank_pdf()).json()["id"]
    env.ocr_enabled = False
    response = env.client.post(f"/contracts/{contract_id}/versions/1/ocr", headers=_auth(token))
    assert response.status_code == 503
    detail = env.client.get(f"/contracts/{contract_id}", headers=_auth(token)).json()
    assert detail["versions"][0]["read_status"] == "can_dong_y_ocr"
    assert detail["versions"][0]["ocr_consent_at"] is None  # không ghi nhận đồng ý khi không gửi


def test_ocr_failure_can_be_retried(env: Env) -> None:
    token = _token(env.client, env.engine)
    contract_id = _upload(env.client, token, "scan.pdf", blank_pdf()).json()["id"]
    url = f"/contracts/{contract_id}/versions/1/ocr"
    env.ocr.fail = True
    failed = env.client.post(url, headers=_auth(token))
    assert failed.status_code == 502
    version = env.client.get(f"/contracts/{contract_id}", headers=_auth(token)).json()["versions"][
        0
    ]
    assert version["read_status"] == "loi_doc" and "thử lại" in version["read_error"]
    env.ocr.fail = False
    retried = env.client.post(url, headers=_auth(token))
    assert retried.status_code == 200 and retried.json()["read_status"] == "da_doc"
    actions = [log.action for log in env.audit(contract_id)]
    assert actions == ["upload", "dong_y_ocr", "loi_ocr", "dong_y_ocr", "doc_ocr"]


def test_ocr_in_progress_is_not_sent_twice(env: Env) -> None:
    token = _token(env.client, env.engine)
    contract_id = _upload(env.client, token, "scan.pdf", blank_pdf()).json()["id"]
    url = f"/contracts/{contract_id}/versions/1/ocr"

    def set_in_progress(since: datetime) -> None:
        with Session(env.engine) as session:
            session.exec(
                update(ContractVersion)
                .where(col(ContractVersion.contract_id) == contract_id)
                .values(
                    read_status="dang_doc",
                    ocr_consent_by=col(ContractVersion.uploaded_by),
                    ocr_consent_at=since,
                )
            )
            session.commit()

    set_in_progress(datetime.now(UTC))  # một request khác đang gửi OCR
    assert env.client.post(url, headers=_auth(token)).status_code == 409
    assert env.ocr.calls == 0
    set_in_progress(datetime.now(UTC) - timedelta(minutes=16))  # máy chủ tắt giữa chừng
    assert env.client.post(url, headers=_auth(token)).status_code == 200
    assert env.ocr.calls == 1


def test_scan_too_long_is_not_sent(env: Env) -> None:
    token = _token(env.client, env.engine)
    contract_id = _upload(env.client, token, "scan.pdf", blank_pdf(4)).json()["id"]
    response = env.client.post(f"/contracts/{contract_id}/versions/1/ocr", headers=_auth(token))
    assert response.status_code == 422 and "4 trang" in response.json()["detail"]
    assert env.ocr.calls == 0


@pytest.mark.parametrize(
    ("name", "data", "status_code"),
    [
        ("hd.doc", b"\xd0\xcf\x11\xe0", 415),
        ("hd.pdf", b"<html></html>", 415),
        ("hd.txt", b"abc", 415),
        ("hd.docx", b"", 422),
        ("hd.docx", b"PK\x03\x04 hong", 415),
    ],
)
def test_upload_rejects_bad_files(env: Env, name: str, data: bytes, status_code: int) -> None:
    token = _token(env.client, env.engine)
    assert _upload(env.client, token, name, data).status_code == status_code
    assert env.stored_files() == []


def test_upload_size_limits(env: Env) -> None:
    token = _token(env.client, env.engine)
    too_big = b"%PDF-" + b"0" * (uploads.MAX_UPLOAD_BYTES + 100 * 1024)
    assert _upload(env.client, token, "lon.pdf", too_big).status_code == 413
    assert env.stored_files() == []
    # Các endpoint khác giới hạn 1 MiB
    huge_login = {"email": "a@x.example", "password": "x" * (2 * 1024 * 1024)}
    assert env.client.post("/auth/login", json=huge_login).status_code == 413


def test_unreadable_pdf_is_rejected(env: Env) -> None:
    token = _token(env.client, env.engine)
    response = _upload(env.client, token, "hong.pdf", b"%PDF-1.7 khong phai pdf that")
    assert response.status_code == 422
    assert env.stored_files() == []


def test_file_is_removed_when_database_write_fails(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _token(env.client, env.engine)
    monkeypatch.setattr(uploads, "contract_title", lambda *args: "   ")  # vi phạm CHECK title
    response = _upload(env.client, token, FILE_NAME, DOCX_DATA)
    assert response.status_code == 500
    assert response.json() == {"detail": SERVER_ERROR}
    assert env.stored_files() == []  # không để lại file mồ côi


def test_staff_only_see_their_own_contracts(env: Env) -> None:
    alice = _token(env.client, env.engine)
    bob = _token(env.client, env.engine)
    manager = _token(env.client, env.engine, "truong_phong")
    alice_id = _upload(env.client, alice, FILE_NAME, DOCX_DATA).json()["id"]
    bob_id = _upload(env.client, bob, "scan.pdf", blank_pdf()).json()["id"]

    for url in (
        f"/contracts/{alice_id}",
        f"/contracts/{alice_id}/versions/1/content",
        f"/contracts/{alice_id}/versions/1/file",
    ):
        response = env.client.get(url, headers=_auth(bob))
        assert response.status_code == 404, url  # không lộ ra là hợp đồng có tồn tại
    assert (
        env.client.post(f"/contracts/{alice_id}/versions/1/ocr", headers=_auth(bob)).status_code
        == 404
    )
    assert env.client.get("/contracts/999999", headers=_auth(alice)).status_code == 404

    def listed(token: str, **params: str) -> list[int]:
        response = env.client.get("/contracts", headers=_auth(token), params=params)
        assert response.status_code == 200, response.text
        return [c["id"] for c in response.json()]

    assert alice_id in listed(alice) and bob_id not in listed(alice)
    assert bob_id in listed(bob) and alice_id not in listed(bob)
    assert {alice_id, bob_id} <= set(listed(manager))
    assert listed(manager)[:2] == [bob_id, alice_id]  # mới nhất trước
    assert env.client.get(f"/contracts/{alice_id}", headers=_auth(manager)).status_code == 200
    assert listed(alice, status="da_duyet") == []
    bad = env.client.get("/contracts", headers=_auth(alice), params={"status": "khong_co"})
    assert bad.status_code == 422

    summary = env.client.get("/contracts", headers=_auth(bob)).json()[0]
    assert summary["latest_version"]["read_status"] == "can_dong_y_ocr"
    assert "article_count" not in summary["latest_version"]  # danh sách không tải toàn văn


def test_list_shows_owner_and_latest_review(env: Env) -> None:
    """Danh sách cho biết ai tải lên và lần rà soát gần nhất (giao diện việc 3.2)."""
    alice = _token(env.client, env.engine)
    manager = _token(env.client, env.engine, "truong_phong")
    contract_id = _upload(env.client, alice, FILE_NAME, DOCX_DATA).json()["id"]

    def summary(token: str) -> dict:
        rows = env.client.get("/contracts", headers=_auth(token)).json()
        return next(row for row in rows if row["id"] == contract_id)

    first = summary(alice)
    assert first["owner_name"] == "Người thử"
    assert first["latest_review"] is None  # chưa rà soát lần nào

    with Session(env.engine) as session:
        version = session.exec(
            select(ContractVersion).where(ContractVersion.contract_id == contract_id)
        ).one()
        assert version.id is not None
        done = datetime.now(UTC)
        older = ReviewRun(
            version_id=version.id, started_by=version.uploaded_by, status="loi", finished_at=done
        )
        session.add(older)
        session.flush()
        newer = ReviewRun(
            version_id=version.id, started_by=version.uploaded_by, status="xong", finished_at=done
        )
        session.add(newer)
        session.flush()
        assert newer.id is not None
        for position, outcome in enumerate(["finding", "finding", "needs_review"]):
            session.add(
                Finding(
                    run_id=newer.id,
                    position=position,
                    item="DV-01",
                    outcome=outcome,
                    method="llm",
                    explanation="Thử",
                )
            )
        session.commit()
        newer_id = newer.id

    for token in (alice, manager):
        review = summary(token)["latest_review"]
        assert review["id"] == newer_id and review["status"] == "xong"  # lần mới nhất
        assert (review["finding_count"], review["needs_review_count"]) == (2, 1)
        assert review["decided_count"] == 0
    assert summary(manager)["owner_name"] == "Người thử"


def test_contract_rows_survive_restart(env: Env) -> None:
    """Đọc lại bằng phiên cơ sở dữ liệu mới: hợp đồng, phiên bản lưu đủ."""
    token = _token(env.client, env.engine)
    contract_id = _upload(env.client, token, FILE_NAME, DOCX_DATA).json()["id"]
    with Session(env.engine) as session:
        contract = session.get_one(Contract, contract_id)
        version = session.exec(
            select(ContractVersion).where(ContractVersion.contract_id == contract_id)
        ).one()
    assert contract.status == "dang_ra_soat"
    assert version.parsed is not None and version.parsed["source"] == FILE_NAME
    assert version.storage_key.startswith("contracts/")
